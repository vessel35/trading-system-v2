"""Entry signals: D1 breakout, D2 breakout-retest state machine, random baseline (plan 6.5)."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from math import isfinite

from .bars import Bar
from .config import RETEST_MIN_TOUCHES, RETEST_WINDOW, Window
from .features import Color, SeriesFeatures


@dataclass(frozen=True)
class SignalParams:
    gauge: str = "G1"
    use_trend: bool = True
    use_gauge: bool = True
    retest_window: int = RETEST_WINDOW
    min_touches: int = RETEST_MIN_TOUCHES


@dataclass
class D2Pattern:
    side: int
    breakout_index: int
    touch_extremes: list[float] = field(default_factory=list)


def _gauge(f: SeriesFeatures, sp: SignalParams) -> list[Color]:
    return f.gauge_g1 if sp.gauge == "G1" else f.gauge_g2


def match(side: int, k: int, f: SeriesFeatures, sp: SignalParams) -> bool:
    want = Color.GREEN if side == 1 else Color.PURPLE
    ok = True
    if sp.use_trend:
        ok = ok and f.trend[k] == want
    if sp.use_gauge:
        ok = ok and _gauge(f, sp)[k] == want
    return ok


def finite(f: SeriesFeatures, bars: list[Bar], k: int) -> bool:
    vals = (
        bars[k - 1].close,
        bars[k].close,
        f.u1[k - 1],
        f.u1[k],
        f.l1[k - 1],
        f.l1[k],
        f.center[k],
    )
    return all(isfinite(v) for v in vals)


def breakout(side: int, k: int, bars: list[Bar], f: SeriesFeatures) -> bool:
    if side == 1:
        return bars[k - 1].close <= f.u1[k - 1] and bars[k].close > f.u1[k]
    return bars[k - 1].close >= f.l1[k - 1] and bars[k].close < f.l1[k]


def touched(side: int, k: int, bars: list[Bar], f: SeriesFeatures) -> bool:
    return bars[k].low <= f.u1[k] if side == 1 else bars[k].high >= f.l1[k]


def cancel(side: int, k: int, bars: list[Bar], f: SeriesFeatures) -> bool:
    return bars[k].close < f.center[k] if side == 1 else bars[k].close > f.center[k]


def confirm(side: int, k: int, t: list[float], bars: list[Bar], f: SeriesFeatures) -> bool:
    b = bars[k]
    if side == 1:
        return b.close > b.open and b.close > f.u1[k] and b.close > max(t)
    return b.close < b.open and b.close < f.l1[k] and b.close < min(t)


def d1_signals(bars: list[Bar], f: SeriesFeatures, sp: SignalParams) -> list[int]:
    out = [0] * len(bars)
    for k in range(1, len(bars)):
        if not finite(f, bars, k):
            continue
        if breakout(1, k, bars, f) and match(1, k, f, sp):
            out[k] = 1
        elif breakout(-1, k, bars, f) and match(-1, k, f, sp):
            out[k] = -1
    return out


def d2_signals(bars: list[Bar], f: SeriesFeatures, sp: SignalParams) -> list[int]:
    out = [0] * len(bars)
    for side in (1, -1):
        state: D2Pattern | None = None
        for k in range(1, len(bars)):
            if not finite(f, bars, k):
                state = None
                continue
            if state is None:
                if breakout(side, k, bars, f):
                    state = D2Pattern(side, k, [])
                continue
            if cancel(side, k, bars, f):
                state = None
                continue
            if len(state.touch_extremes) >= sp.min_touches and confirm(
                side, k, state.touch_extremes, bars, f
            ):
                if match(side, k, f, sp):
                    out[k] = side
                state = None
                continue
            if touched(side, k, bars, f) and (
                k <= state.breakout_index + sp.retest_window or state.touch_extremes
            ):
                state.touch_extremes.append(bars[k].high if side == 1 else bars[k].low)
            if not state.touch_extremes and k >= state.breakout_index + sp.retest_window:
                state = None
    return out


def active_bounds(bars: list[Bar], win: Window, tf_ms: int) -> tuple[int, int]:
    idx = [
        i
        for i, b in enumerate(bars)
        if win.start_ms <= b.open_ms and b.open_ms + tf_ms <= win.end_ms
    ]
    return idx[0], idx[-1]


def random_signals(bars: list[Bar], win: Window, tf_ms: int, key: str, prob: float) -> list[int]:
    rng = random.Random(key)
    out = [0] * len(bars)
    i0, i_last = active_bounds(bars, win, tf_ms)
    for j in range(i0, i_last + 1):
        u = rng.random()
        v = rng.random()
        if j < i_last and u < prob:
            out[j] = 1 if v < 0.5 else -1
    return out
