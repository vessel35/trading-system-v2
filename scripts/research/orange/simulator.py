"""Fill, exit, cost and funding simulation for one symbol and one window (plan 6.6 to 6.8, 8)."""

from __future__ import annotations

import bisect
from dataclasses import dataclass, field
from enum import Enum
from math import isfinite

from .bars import Bar, FundingEvent
from .config import ATR_STOP_MULT, REWARD_RISK, CostParams, Window
from .features import SeriesFeatures
from .signals import active_bounds


class BarGapError(Exception):
    pass


class Kind(Enum):
    OPEN_FILL = 1
    INTRABAR = 2
    WINDOW_END = 3


@dataclass(frozen=True)
class SimParams:
    exit_rule: str = "X1"  # X1 target, X2 band2 signal exit, X3 center cross
    atr_mult: float = ATR_STOP_MULT
    reward_risk: float = REWARD_RISK
    stop_mode: str = "ATR"  # ATR or CENTER
    partial: bool = False


@dataclass
class Leg:
    role: str
    weight: float
    target: float | None
    closed: bool = False
    reason: str = ""
    kind: Kind = Kind.OPEN_FILL
    exit_ms: int = 0
    exit_bar_open_ms: int = 0
    exit_ref: float = 0.0
    gap: bool = False
    fee_pu: float = 0.0
    slip_pu: float = 0.0
    funding: list[tuple[int, float]] = field(default_factory=list)


@dataclass
class OpenPosition:
    side: int
    signal_idx: int
    signal_close: float
    entry_idx: int
    entry_ms: int
    entry_ref: float
    stop_distance: float
    stop_level: float
    legs: list[Leg]
    runner_from: int | None = None
    mae_frac: float = 0.0

    def open_legs(self) -> list[Leg]:
        return [leg for leg in self.legs if not leg.closed]

    def open_target_leg(self) -> Leg | None:
        for leg in self.legs:
            if not leg.closed and leg.target is not None:
                return leg
        return None

    def flat(self) -> bool:
        return all(leg.closed for leg in self.legs)


@dataclass(frozen=True)
class Trade:
    symbol: str
    side: int
    signal_open_ms: int
    signal_close: float
    entry_ms: int
    entry_ref: float
    stop_distance: float
    exit_ms: int
    exit_bar_open_ms: int
    exit_reason: str
    exit_kind: Kind
    exit_ref: float
    gap_filled: bool
    fee_per_unit: float
    slippage_per_unit: float
    funding_per_unit: float
    funding_n: int
    mae_frac: float
    legs: tuple[Leg, ...]
    r_gross: float
    cost_r: float
    r_net: float
    holding_hours: float


@dataclass(frozen=True)
class SimResult:
    trades: list[Trade]
    rejected_invalid_stop: int
    ignored_while_holding: int


@dataclass
class PendingExit:
    legs: list[Leg]
    reason: str


def included_funding(
    events: list[FundingEvent],
    s: int,
    entry_ms: int,
    kind: Kind,
    exit_ms: int,
    bar_open_ms: int,
    tf_ms: int,
    win: Window,
) -> list[tuple[int, float]]:
    out: list[tuple[int, float]] = []
    keys = [e.t_set_ms for e in events]
    start = bisect.bisect_right(keys, entry_ms)
    for ev in events[start:]:
        t = ev.t_set_ms
        c = s * ev.rate * ev.price
        if t >= win.end_ms:
            break
        if kind is Kind.OPEN_FILL:
            ok = t <= exit_ms
        elif kind is Kind.INTRABAR:
            ok = t <= bar_open_ms or (t < bar_open_ms + tf_ms and c > 0)
        else:
            ok = True
        if ok:
            out.append((t, c))
        elif kind is not Kind.INTRABAR or t >= bar_open_ms + tf_ms:
            break
    return out


def adverse_frac(pos: OpenPosition, b: Bar) -> float:
    pe = pos.entry_ref
    v = (pe - b.low) / pe if pos.side == 1 else (b.high - pe) / pe
    return max(0.0, v)


def open_position(
    bars: list[Bar], f: SeriesFeatures, s_idx: int, side: int, j: int, p: SimParams
) -> OpenPosition | None:
    pe = bars[j].open
    d = p.atr_mult * f.atr[s_idx] if p.stop_mode == "ATR" else side * (pe - f.center[s_idx])
    sl = pe - side * d
    has_tp = p.exit_rule == "X1" or p.partial
    tp = pe + side * p.reward_risk * d if has_tp else None
    if not (isfinite(d) and d > 0 and sl > 0 and (tp is None or tp > 0)):
        return None
    legs = [Leg("FULL", 1.0, tp)] if not p.partial else [Leg("A", 0.5, tp), Leg("B", 0.5, None)]
    return OpenPosition(
        side, s_idx, bars[s_idx].close, j, bars[j].open_ms, pe, d, sl, legs, None, 0.0
    )


def close_leg(
    pos: OpenPosition,
    leg: Leg,
    px: float,
    gap: bool,
    reason: str,
    kind: Kind,
    exit_ms: int,
    bar_open_ms: int,
    funding: list[FundingEvent],
    costs: CostParams,
    win: Window,
    tf_ms: int,
) -> None:
    s = pos.side
    pe = pos.entry_ref
    sx = costs.exit_slip * (costs.gap_mult if gap else 1.0)
    fe = pe * (1 + s * costs.entry_slip)
    fx = px * (1 - s * sx)
    leg.fee_pu = costs.fee_rate * fe + costs.fee_rate * fx
    leg.slip_pu = costs.entry_slip * pe + sx * px
    leg.funding = included_funding(funding, s, pos.entry_ms, kind, exit_ms, bar_open_ms, tf_ms, win)
    leg.closed = True
    leg.reason, leg.kind, leg.exit_ms = reason, kind, exit_ms
    leg.exit_bar_open_ms, leg.exit_ref, leg.gap = bar_open_ms, px, gap


def protect(
    pos: OpenPosition,
    b: Bar,
    j: int,
    tf_ms: int,
    p: SimParams,
    funding: list[FundingEvent],
    costs: CostParams,
    win: Window,
) -> None:
    s = pos.side
    sl = pos.stop_level
    tgt = pos.open_target_leg()
    stop_hit = b.low <= sl if s == 1 else b.high >= sl
    take_hit = (
        tgt is not None
        and tgt.target is not None
        and (b.high >= tgt.target if s == 1 else b.low <= tgt.target)
    )
    if stop_hit:
        at_open = b.open <= sl if s == 1 else b.open >= sl
        ref = min(sl, b.open) if s == 1 else max(sl, b.open)
        gap = b.open < sl if s == 1 else b.open > sl
        legs, reason = pos.open_legs(), "STOP"
    elif take_hit and tgt is not None and tgt.target is not None:
        tp = tgt.target
        at_open = b.open >= tp if s == 1 else b.open <= tp
        ref = max(tp, b.open) if s == 1 else min(tp, b.open)
        gap = b.open > tp if s == 1 else b.open < tp
        legs, reason = [tgt], "TARGET"
        if p.partial:
            pos.runner_from = j + 1
    else:
        return
    kind, exit_ms = (Kind.OPEN_FILL, b.open_ms) if at_open else (Kind.INTRABAR, b.open_ms + tf_ms)
    for leg in legs:
        close_leg(pos, leg, ref, gap, reason, kind, exit_ms, b.open_ms, funding, costs, win, tf_ms)


def signal_exit_legs(
    pos: OpenPosition, p: SimParams, f: SeriesFeatures, b: Bar, j: int
) -> list[Leg]:
    rule = "X2" if p.partial else p.exit_rule
    if rule == "X1":
        return []
    if p.partial and (
        pos.open_target_leg() is not None or pos.runner_from is None or j < pos.runner_from
    ):
        return []
    s = pos.side
    if rule == "X2":
        hit = b.high >= f.u2[j] if s == 1 else b.low <= f.l2[j]
    else:
        hit = b.close < f.center[j] if s == 1 else b.close > f.center[j]
    return pos.open_legs() if hit else []


def finish(pos: OpenPosition, symbol: str, bars: list[Bar]) -> Trade:
    s, pe, d = pos.side, pos.entry_ref, pos.stop_distance
    legs = pos.legs
    last = max(legs, key=lambda leg: (leg.exit_ms, leg.role))
    r_gross = sum(leg.weight * s * (leg.exit_ref - pe) / d for leg in legs)
    fee = sum(leg.weight * leg.fee_pu for leg in legs)
    slip = sum(leg.weight * leg.slip_pu for leg in legs)
    fund = sum(leg.weight * c for leg in legs for _, c in leg.funding)
    cost_r = (fee + slip + fund) / d
    return Trade(
        symbol,
        s,
        bars[pos.signal_idx].open_ms,
        pos.signal_close,
        pos.entry_ms,
        pe,
        d,
        last.exit_ms,
        last.exit_bar_open_ms,
        last.reason,
        last.kind,
        last.exit_ref,
        any(leg.gap for leg in legs),
        fee,
        slip,
        fund,
        sum(len(leg.funding) for leg in legs),
        pos.mae_frac,
        tuple(legs),
        r_gross,
        cost_r,
        r_gross - cost_r,
        (last.exit_ms - pos.entry_ms) / 3_600_000,
    )


def simulate(
    bars: list[Bar],
    tf_ms: int,
    f: SeriesFeatures,
    signals: list[int],
    p: SimParams,
    win: Window,
    funding: list[FundingEvent],
    costs: CostParams,
    symbol: str,
) -> SimResult:
    i0, i_last = active_bounds(bars, win, tf_ms)
    pos: OpenPosition | None = None
    pend_exit: PendingExit | None = None
    pend_entry: tuple[int, int] | None = None
    trades: list[Trade] = []
    rej = ign = 0
    for j in range(i0, i_last + 1):
        b = bars[j]
        if j > i0 and b.open_ms != bars[j - 1].open_ms + tf_ms:
            raise BarGapError(j)
        if pend_exit is not None and pos is not None:
            for leg in pend_exit.legs:
                close_leg(
                    pos,
                    leg,
                    b.open,
                    False,
                    pend_exit.reason,
                    Kind.OPEN_FILL,
                    b.open_ms,
                    b.open_ms,
                    funding,
                    costs,
                    win,
                    tf_ms,
                )
            pend_exit = None
            if pos.flat():
                trades.append(finish(pos, symbol, bars))
                pos = None
        if pend_entry is not None:
            s_idx, side = pend_entry
            pend_entry = None
            pos = open_position(bars, f, s_idx, side, j, p)
            if pos is None:
                rej += 1
        if pos is not None:
            pos.mae_frac = max(pos.mae_frac, adverse_frac(pos, b))
            protect(pos, b, j, tf_ms, p, funding, costs, win)
            if pos.flat():
                trades.append(finish(pos, symbol, bars))
                pos = None
        if j == i_last:
            if pos is not None:
                for leg in pos.open_legs():
                    close_leg(
                        pos,
                        leg,
                        b.close,
                        False,
                        "END_OF_WINDOW",
                        Kind.WINDOW_END,
                        b.open_ms + tf_ms,
                        b.open_ms,
                        funding,
                        costs,
                        win,
                        tf_ms,
                    )
                trades.append(finish(pos, symbol, bars))
            break
        if pos is not None:
            legs = signal_exit_legs(pos, p, f, b, j)
            if legs:
                pend_exit = PendingExit(
                    legs, "BAND2" if (p.partial or p.exit_rule == "X2") else "CENTER"
                )
        if signals[j] != 0:
            if pos is not None:
                ign += 1
            else:
                pend_entry = (j, signals[j])
    return SimResult(trades, rej, ign)
