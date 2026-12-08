"""Evaluation pipeline shared by is, oos, explore, verify (plan 5.2, 5.3, 6.9 to 6.18)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from math import isnan
from typing import Any

from . import metrics as mt
from .artifacts import gz, tsv
from .bars import Bar, FundingEvent, MinuteRow, aggregate, funding_events
from .cache_read import CacheReader
from .config import (
    BOOT_B,
    BOOT_B_PVAL,
    BOOT_B_VERDICT,
    BOOT_SEED_PREFIX,
    DATA_END_MS,
    DATA_START_MS,
    EXPLORE_TIMEFRAMES,
    IS_END_MS,
    MIN_TRADES_IS,
    RANDOM_ENTRY_PROB,
    SYMBOLS,
    TIMEFRAMES,
    UNDERPOWERED_TRADES,
    WINDOWS,
    Combo,
    CostParams,
    Window,
    enumerate_combos,
)
from .features import Color, SeriesFeatures, build_features, check_active_window
from .signals import SignalParams, active_bounds, d1_signals, d2_signals, random_signals
from .simulator import SimParams, SimResult, Trade, simulate

SIDES = ("both", "long", "short")
COINS = tuple(s.split("/")[0] for s in SYMBOLS) + ("ALL",)


@dataclass
class SymbolData:
    bars: dict[str, list[Bar]]
    funding: list[FundingEvent]


def load_symbols(
    is_reader: CacheReader, oos_reader: CacheReader | None, tfs: dict[str, int]
) -> dict[str, SymbolData]:
    out: dict[str, SymbolData] = {}
    end = IS_END_MS if oos_reader is None else DATA_END_MS
    for sym in SYMBOLS:
        rows: list[MinuteRow] = is_reader.minutes(sym)
        raw = is_reader.funding(sym)
        if oos_reader is not None:
            rows = rows + oos_reader.minutes(sym)
            raw = raw + oos_reader.funding(sym)
        opens = {r.open_ms: r.open for r in rows}
        events = funding_events(sym, raw, opens.__getitem__)
        bars = {tf: aggregate(rows, DATA_START_MS, end, ms) for tf, ms in tfs.items()}
        out[sym] = SymbolData(bars, events)
    return out


def d_signals(bars: list[Bar], f: SeriesFeatures, entry: str, sp: SignalParams) -> list[int]:
    return d1_signals(bars, f, sp) if entry == "D1" else d2_signals(bars, f, sp)


def run_trades(
    data: dict[str, SymbolData],
    win: Window,
    combos: list[Combo],
    costs: CostParams,
    tfs: dict[str, int],
    sim_over: dict[str, Any] | None = None,
    sig_over: dict[str, Any] | None = None,
) -> tuple[dict[tuple[int, str], SimResult], dict[tuple[str, str, str, int], tuple[int, int, int]]]:
    """Trades per (combo_id, symbol); feature NONE counts per (symbol, tf, family, n)."""
    res: dict[tuple[int, str], SimResult] = {}
    none_counts: dict[tuple[str, str, str, int], tuple[int, int, int]] = {}
    groups: dict[tuple[str, str, int], list[Combo]] = {}
    for c in combos:
        groups.setdefault((c.tf, c.family, c.n), []).append(c)
    for sym in SYMBOLS:
        for (tf, fam, n), cs in groups.items():
            bars = data[sym].bars[tf]
            ms = tfs[tf]
            f = build_features(bars, sym, tf, ms, fam, n)
            check_active_window(f, bars, win, ms)
            i0, il = active_bounds(bars, win, ms)
            span = range(i0, il + 1)
            none_counts[(sym, tf, fam, n)] = (
                len(span),
                sum(f.trend[i] is Color.NONE for i in span),
                sum(f.gauge_g1[i] is Color.NONE for i in span),
            )
            sig_cache: dict[tuple[str, str], list[int]] = {}
            for c in cs:
                key = (c.gauge, c.entry)
                if key not in sig_cache:
                    sp = SignalParams(gauge=c.gauge, **(sig_over or {}))
                    sig_cache[key] = d_signals(bars, f, c.entry, sp)
                sp_ = SimParams(exit_rule=c.exit_rule, **(sim_over or {}))
                res[(c.combo_id, sym)] = simulate(
                    bars, ms, f, sig_cache[key], sp_, win, data[sym].funding, costs, sym
                )
    return res, none_counts


def all_trades(res: dict[tuple[int, str], SimResult], cid: int) -> list[Trade]:
    out: list[Trade] = []
    for s in SYMBOLS:
        out.extend(res[(cid, s)].trades)
    return out


def side_filter(trades: list[Trade], side: str) -> list[Trade]:
    if side == "both":
        return trades
    want = 1 if side == "long" else -1
    return [t for t in trades if t.side == want]


def symbol_slices(res: dict[tuple[int, str], SimResult], cid: int) -> dict[str, list[Trade]]:
    d = {c: res[(cid, s)].trades for c, s in zip(COINS[:4], SYMBOLS, strict=True)}
    d["ALL"] = all_trades(res, cid)
    return d


def ci_for(trades: list[Trade], win: Window, key: str, b: int = BOOT_B) -> tuple[float, float]:
    sums, counts = mt.daily_sums(trades, win)
    return mt.bootstrap_ci(sums, counts, key, b)


METRIC_HEADER = [
    "tag", "combo_id", "label", "symbol", "window", "side", "n", "win_rate", "mean_r_gross",
    "mean_r_net", "mean_cost_r", "profit_factor", "cum_r", "annual_r", "max_dd_r", "mean_hold_h",
    "ci_lo", "ci_hi", "sharpe",
]  # fmt: skip


def metric_rows(
    res: dict[tuple[int, str], SimResult], combos: list[Combo], win: Window, tag: str = ""
) -> list[list[object]]:
    rows: list[list[object]] = []
    for c in combos:
        sl = symbol_slices(res, c.combo_id)
        for coin in COINS:
            for side in SIDES:
                tr = side_filter(sl[coin], side)
                st = mt.trade_stats(tr, win)
                lo = hi = float("nan")
                sh = float("nan")
                if side == "both":
                    lo, hi = ci_for(
                        tr, win, f"{BOOT_SEED_PREFIX}|ci|{win.name}|{c.label}|{coin}|{side}"
                    )
                    if coin != "ALL":
                        sh = mt.sharpe(tr, win)
                rows.append(
                    [tag, c.combo_id, c.label, coin, win.name, side, st.n, st.win_rate,
                     st.mean_r_gross, st.mean_r_net, st.mean_cost_r, st.profit_factor, st.cum_r,
                     st.annual_r, st.max_dd_r, st.mean_hold_h, lo, hi, sh]
                )  # fmt: skip
    return rows


SCORE_HEADER = ["combo_id", "label", *[f"sharpe_{c}" for c in COINS[:4]],
                *[f"n_{c}" for c in COINS[:4]], "score", "eligible"]  # fmt: skip


def scores(
    res: dict[tuple[int, str], SimResult], combos: list[Combo], win: Window
) -> tuple[list[list[object]], dict[int, float], set[int]]:
    rows: list[list[object]] = []
    sc: dict[int, float] = {}
    elig: set[int] = set()
    for c in combos:
        sh = [mt.sharpe(res[(c.combo_id, s)].trades, win) for s in SYMBOLS]
        ns = [len(res[(c.combo_id, s)].trades) for s in SYMBOLS]
        score = sum(sh) / 4
        ok = all(n >= MIN_TRADES_IS for n in ns)
        sc[c.combo_id] = score
        if ok:
            elig.add(c.combo_id)
        rows.append([c.combo_id, c.label, *sh, *ns, score, ok])
    return rows, sc, elig


TRADE_HEADER = [
    "combo_id", "label", "symbol", "side", "signal_open_ms", "signal_close", "entry_ms",
    "entry_ref", "stop_distance", "exit_ms", "exit_bar_open_ms", "exit_reason", "exit_kind",
    "exit_ref", "gap_filled", "fee_per_unit", "slippage_per_unit", "funding_per_unit",
    "funding_n", "mae_frac", "r_gross", "cost_r", "r_net", "holding_hours", "legs",
]  # fmt: skip


def leg_text(t: Trade) -> str:
    if len(t.legs) <= 1:
        return ""
    from .artifacts import fmt

    parts = []
    for lg in t.legs:
        parts.append(
            ":".join(
                fmt(v)
                for v in (
                    lg.role,
                    lg.reason,
                    lg.kind,
                    lg.exit_ms,
                    lg.exit_bar_open_ms,
                    lg.exit_ref,
                    lg.gap,
                    lg.fee_pu,
                    lg.slip_pu,
                    math.fsum(c for _, c in lg.funding),
                    len(lg.funding),
                    lg.weight
                    * (
                        t.side * (lg.exit_ref - t.entry_ref)
                        - lg.fee_pu
                        - lg.slip_pu
                        - math.fsum(c for _, c in lg.funding)
                    )
                    / t.stop_distance,
                )
            )  # fmt: skip
        )
    return "|".join(parts)


def trade_files(res: dict[tuple[int, str], SimResult], combos: list[Combo]) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    for tf in TIMEFRAMES:
        rows: list[list[object]] = []
        for c in [c for c in combos if c.tf == tf]:
            for s in SYMBOLS:
                for t in sorted(res[(c.combo_id, s)].trades, key=lambda x: x.entry_ms):
                    rows.append(
                        [c.combo_id, c.label, t.symbol, t.side, t.signal_open_ms, t.signal_close,
                         t.entry_ms, t.entry_ref, t.stop_distance, t.exit_ms, t.exit_bar_open_ms,
                         t.exit_reason, t.exit_kind, t.exit_ref, t.gap_filled, t.fee_per_unit,
                         t.slippage_per_unit, t.funding_per_unit, t.funding_n, t.mae_frac,
                         t.r_gross, t.cost_r, t.r_net, t.holding_hours, leg_text(t)]
                    )  # fmt: skip
        out[tf] = gz(tsv(TRADE_HEADER, rows))
    return out


def funding_file(data: dict[str, SymbolData], win: Window) -> bytes:
    rows: list[list[object]] = []
    for s in SYMBOLS:
        for e in data[s].funding:
            if win.start_ms <= e.t_set_ms < win.end_ms:
                rows.append([s, e.t_raw_ms, e.t_set_ms, e.rate_text, e.price])
    return tsv(["symbol", "t_raw_ms", "t_set_ms", "rate_text", "price"], rows)


def features_file(counts: dict[tuple[str, str, str, int], tuple[int, int, int]]) -> bytes:
    rows = [[s, tf, fam, n, *v] for (s, tf, fam, n), v in sorted(counts.items())]
    return tsv(["symbol", "tf", "family", "n", "active_bars", "trend_none", "g1_none"], rows)


def baseline_rows(
    data: dict[str, SymbolData], win: Window, costs: CostParams, tfs: dict[str, int]
) -> list[list[object]]:
    rows: list[list[object]] = []
    for s in SYMBOLS:
        for tf in TIMEFRAMES:
            bars = data[s].bars[tf]
            ms = tfs[tf]
            f = build_features(bars, s, tf, ms, "A", 20)
            check_active_window(f, bars, win, ms)
            for ex in ("X1", "X2", "X3"):
                sig = random_signals(
                    bars, win, ms, f"{BOOT_SEED_PREFIX}|baseline|{s}|{tf}|{ex}", RANDOM_ENTRY_PROB
                )
                r = simulate(
                    bars, ms, f, sig, SimParams(exit_rule=ex), win, data[s].funding, costs, s
                )
                tr = r.trades
                st = mt.trade_stats(tr, win)
                lo, hi = ci_for(tr, win, f"{BOOT_SEED_PREFIX}|baseline|{s}|{tf}|{ex}|ci")
                rows.append(
                    [s, tf, ex, st.n, st.mean_r_gross, st.mean_cost_r, st.mean_r_net, lo, hi]
                )
    return rows


BASELINE_HEADER = ["symbol", "tf", "exit", "n", "mean_r_gross", "mean_cost_r", "mean_r_net",
                   "ci_lo", "ci_hi"]  # fmt: skip


def combo_dict(c: Combo | None) -> dict[str, Any] | None:
    if c is None:
        return None
    return {"combo_id": c.combo_id, "label": c.label, "tf": c.tf, "family": c.family, "n": c.n,
            "gauge": c.gauge, "entry": c.entry, "exit": c.exit_rule}  # fmt: skip


def combo_from(d: dict[str, Any]) -> Combo:
    c: Combo = enumerate_combos()[d["combo_id"]]
    return c


def verdict(
    selected: Combo | None,
    res: dict[tuple[int, str], SimResult],
    sc: dict[int, float],
    win: Window,
) -> dict[str, Any]:
    nan = float("nan")
    if selected is None:
        return {"label": "효과 없음(선택 불가)", "selected": None, "pooled_mean_r_net": nan,
                "ci_lo": nan, "ci_hi": nan, "positive_symbols": 0, "n_trades": 0,
                "underpowered": False, "oos_rank": None}  # fmt: skip
    tr = all_trades(res, selected.combo_id)
    n = len(tr)
    pooled = sum(t.r_net for t in tr) / n if n else nan
    lo, hi = ci_for(tr, win, f"{BOOT_SEED_PREFIX}|verdict|{selected.label}", BOOT_B_VERDICT)
    pos = 0
    for s in SYMBOLS:
        st = res[(selected.combo_id, s)].trades
        if st and sum(t.r_net for t in st) / len(st) > 0:
            pos += 1
    if n and pooled > 0 and lo > 0 and pos >= 3:
        label = "효과 있음"
    elif n and pooled > 0:
        label = "양수이나 불확실"
    else:
        label = "효과 없음"
    under = n < UNDERPOWERED_TRADES
    rank = 1 + sum(1 for v in sc.values() if v > sc[selected.combo_id])
    return {"label": label + (" [underpowered]" if under else ""), "selected": combo_dict(selected),
            "pooled_mean_r_net": pooled, "ci_lo": lo, "ci_hi": hi, "positive_symbols": pos,
            "n_trades": n, "underpowered": under, "oos_rank": rank}  # fmt: skip


DIST_HEADER = [
    "combo_id", "label", "score", "n_all", "mean_r_net_all", "mean_daily_r", "profit_factor",
    "p_value", "p_status", "p_bonferroni",
]  # fmt: skip
FAMILY_SIZE = 144


def distribution_rows(
    res: dict[tuple[int, str], SimResult], combos: list[Combo], sc: dict[int, float], win: Window
) -> list[list[object]]:
    rows: list[list[object]] = []
    for c in combos:
        tr = all_trades(res, c.combo_id)
        sums, _ = mt.daily_sums(tr, win)
        p, status = mt.block_pvalue(
            sums, len(tr), f"{BOOT_SEED_PREFIX}|pval|OOS|{c.label}", BOOT_B_PVAL
        )
        mean = sum(t.r_net for t in tr) / len(tr) if tr else float("nan")
        pb = float("nan") if isnan(p) else min(1.0, FAMILY_SIZE * p)
        mean_daily = sum(sums) / win.days
        pf = mt.trade_stats(tr, win).profit_factor
        rows.append(
            [c.combo_id, c.label, sc[c.combo_id], len(tr), mean, mean_daily, pf, p, status, pb]
        )
    return rows


def window_of(name: str) -> Window:
    return WINDOWS[name]


_ = EXPLORE_TIMEFRAMES
