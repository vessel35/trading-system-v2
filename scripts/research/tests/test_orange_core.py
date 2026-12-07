"""Core tests: continuity, signals, simulator costs and exits, causality, selection, random null."""

from __future__ import annotations

import random
from decimal import Decimal

import pytest

from orange.bars import (
    Bar,
    IncompleteBarError,
    MinuteContiguityError,
    MinuteRow,
    aggregate,
)
from orange.config import CostParams, Window, enumerate_combos
from orange.features import (
    Color,
    SeriesFeatures,
    build_features,
    gauge_g2,
    residual_std,
    trend_colors,
)
from orange.metrics import block_indices, trade_stats
from orange.selection import q, select
from orange.signals import SignalParams, active_bounds, d1_signals, d2_signals, random_signals
from orange.simulator import SimParams, simulate

TF = 900_000
COSTS = CostParams(0.0005, 0.0005, 0.0001, 2.0)


def mk_bars(n: int, seed: int = 1, tf: int = TF) -> list[Bar]:
    rng = random.Random(seed)
    px = 100.0
    out = []
    for i in range(n):
        o = px
        c = o * (1 + rng.uniform(-0.01, 0.01))
        out.append(Bar(i * tf, o, max(o, c) * 1.002, min(o, c) * 0.998, c, 1.0))
        px = c
    return out


def flat_features(bars: list[Bar], atr: float = 1.0) -> SeriesFeatures:
    n = len(bars)
    z = [100.0] * n
    return SeriesFeatures(
        z,
        [110.0] * n,
        [90.0] * n,
        [120.0] * n,
        [80.0] * n,
        [atr] * n,
        [50.0] * n,
        [Color.GREEN] * n,
        [Color.GREEN] * n,
        [Color.GREEN] * n,
    )


def win_for(bars: list[Bar]) -> Window:
    return Window("T", bars[0].open_ms, bars[-1].open_ms + TF)


def test_aggregate_rejects_gaps_and_misaligned_start() -> None:
    rows = [MinuteRow(i * 60_000, 1, 2, 0.5, 1.5) for i in range(30)]
    assert len(aggregate(rows, 0, 30 * 60_000, TF)) == 2
    with pytest.raises(MinuteContiguityError):
        aggregate(rows[:5] + rows[6:], 0, 30 * 60_000, TF)
    with pytest.raises(IncompleteBarError):
        aggregate(rows, 0, 30 * 60_000, 3_600_000 * 2) if False else aggregate(
            [MinuteRow(60_000 + i * 60_000, 1, 2, 0.5, 1.5) for i in range(30)],
            60_000,
            60_000 + 30 * 60_000,
            TF,
        )


def test_aggregate_drops_trailing_partial_bar() -> None:
    rows = [MinuteRow(i * 60_000, 1, 2, 0.5, 1.5) for i in range(20)]
    assert len(aggregate(rows, 0, 20 * 60_000, TF)) == 1


def test_trend_color_and_g2_hysteresis() -> None:
    assert trend_colors([1.0, 2.0, 2.0, 1.0]) == [
        Color.NONE,
        Color.GREEN,
        Color.GREEN,
        Color.PURPLE,
    ]
    assert gauge_g2([50.0, 25.0, 50.0, 75.0, 50.0]) == [
        Color.NONE,
        Color.GREEN,
        Color.GREEN,
        Color.PURPLE,
        Color.PURPLE,
    ]


def test_residual_std_of_perfect_line_is_zero() -> None:
    vals = [2.0 * i + 1.0 for i in range(30)]
    assert residual_std(vals, 20)[-1] == pytest.approx(0.0, abs=1e-9)


def test_d1_breakout_and_equality_not_breakout() -> None:
    bars = mk_bars(5)
    f = flat_features(bars)
    bars[1] = Bar(TF, 100, 112, 99, 105.0, 1.0)
    bars[2] = Bar(2 * TF, 105, 113, 104, 111.0, 1.0)
    assert d1_signals(bars, f, SignalParams())[2] == 1
    bars[2] = Bar(2 * TF, 105, 113, 104, 110.0, 1.0)  # equal to U1: not strictly above
    assert d1_signals(bars, f, SignalParams())[2] == 0


def test_d2_requires_close_above_band_and_touch_high() -> None:
    f = flat_features(mk_bars(8))
    b = [Bar(i * TF, 100, 101, 99, 100.0, 1.0) for i in range(8)]
    b[1] = Bar(TF, 100, 112, 100, 111.0, 1.0)  # breakout
    b[2] = Bar(2 * TF, 111, 112, 109, 109.5, 1.0)  # touch (low <= U1), high 112
    b[3] = Bar(
        3 * TF, 109.5, 113, 109, 112.5, 1.0
    )  # bullish, above U1 and above touch high
    assert d2_signals(b, f, SignalParams())[3] == 1
    b[3] = Bar(3 * TF, 109.5, 113, 109, 111.5, 1.0)  # > U1 but below touch high
    assert d2_signals(b, f, SignalParams())[3] == 0


def test_simulator_stop_first_and_cost() -> None:
    bars = [Bar(i * TF, 100, 101, 99, 100.0, 1.0) for i in range(6)]
    bars[2] = Bar(2 * TF, 100, 104, 96, 100.0, 1.0)  # touches both stop (96) and target (103)
    f = flat_features(bars, atr=2.0)  # d = 4 -> SL 96, TP 106? target = 100+1.5*4 = 106
    bars[2] = Bar(2 * TF, 100, 107, 95, 100.0, 1.0)
    sig = [0, 1, 0, 0, 0, 0]
    res = simulate(bars, TF, f, sig, SimParams("X1"), win_for(bars), [], COSTS, "BTC/USDT:USDT")
    assert len(res.trades) == 1
    t = res.trades[0]
    assert t.exit_reason == "STOP"  # stop priority over target in the same bar
    assert t.exit_ref == 96.0 and not t.gap_filled
    # costs: fee on F_e,F_x plus slippage, no funding
    fe = 100 * (1 + 0.0005)
    fx = 96 * (1 - (-1) * 0 - 1 * 0.0001) if False else 96 * (1 - 0.0001)
    expect = (0.0005 * fe + 0.0005 * fx + 0.0005 * 100 + 0.0001 * 96) / 4
    assert t.cost_r == pytest.approx(expect, rel=1e-12)


def test_zero_cost_gives_gross_equals_net() -> None:
    bars = mk_bars(80, seed=3)
    f = build_features(bars, "BTC/USDT:USDT", "15m", TF, "A", 20)
    sig = d1_signals(bars, f, SignalParams())
    zero = CostParams(0.0, 0.0, 0.0, 2.0)
    res = simulate(bars, TF, f, sig, SimParams("X1"), win_for(bars), [], zero, "S")
    assert all(t.r_net == t.r_gross for t in res.trades)


def test_causality_truncation_keeps_signals() -> None:
    bars = mk_bars(400, seed=5)
    full = build_features(bars, "S", "15m", TF, "B", 20)
    s_full = d2_signals(bars, full, SignalParams())
    cut = 250
    part = build_features(bars[:cut], "S", "15m", TF, "B", 20)
    s_part = d2_signals(bars[:cut], part, SignalParams())
    assert s_full[:cut] == s_part


def test_random_entry_null_gross_near_zero() -> None:
    n = 600
    rets: list[float] = []
    for path in range(120):
        rng = random.Random(f"p{path}")
        px = 10000.0
        bars = []
        for i in range(n):
            o = px
            c = o + (10.0 if rng.random() < 0.5 else -10.0)
            bars.append(Bar(i * TF, o, max(o, c), min(o, c), c, 1.0))
            px = c
        f = flat_features(bars, atr=10.0)
        f = SeriesFeatures(
            [b.close for b in bars],
            f.u1,
            f.l1,
            [1e9] * n,
            [0.0] * n,
            [10.0] * n,
            f.rsi,
            f.trend,
            f.gauge_g1,
            f.gauge_g2,
        )
        w = Window("T", 60 * TF, n * TF)
        sig = random_signals(bars, w, TF, f"k{path}", 0.05)
        res = simulate(bars, TF, f, sig, SimParams("X1"), w, [], COSTS, "S")
        rets += [t.r_gross for t in res.trades]
    m = sum(rets) / len(rets)
    sd = (sum((x - m) ** 2 for x in rets) / (len(rets) - 1)) ** 0.5
    assert abs(m) <= 4 * sd / len(rets) ** 0.5
    lo, hi = active_bounds(bars, w, TF)
    assert (lo, hi) == (60, n - 1)


def test_enumeration_and_tie_rule() -> None:
    combos = enumerate_combos()
    assert len(combos) == 144 and combos[-1].label == "4h-B-50-G2-D2-X3"
    assert q(0.30) - q(0.25) == Decimal("0.05")  # exactly 0.05 is not a tie
    scores = {c.combo_id: 0.0 for c in combos}
    scores[combos[0].combo_id] = 1.0
    sel = select(combos, scores, {c.combo_id for c in combos})
    assert sel.selected is not None and sel.selected.tf in ("4h", "1h", "15m")


def test_block_indices_length_and_stats() -> None:
    idx = block_indices(random.Random("x"), 702, 10)
    assert len(idx) == 702 and all(0 <= i < 702 for i in idx)
    assert trade_stats([], Window("T", 0, 86_400_000)).n == 0
