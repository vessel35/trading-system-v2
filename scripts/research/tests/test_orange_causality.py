"""Causality: truncating the future never changes features, signals or earlier trades (plan 11)."""

from __future__ import annotations

import random

import pytest

from orange.bars import Bar, MinuteRow, aggregate
from orange.config import CostParams, Window
from orange.features import build_features
from orange.signals import SignalParams, d1_signals, d2_signals
from orange.simulator import Kind, SimParams, simulate

H4 = 14_400_000
COSTS = CostParams(0.0005, 0.0005, 0.0001, 2.0)


def minute_rows(n: int, seed: int) -> list[MinuteRow]:
    rng = random.Random(seed)
    px = 100.0
    out = []
    for i in range(n):
        o = px
        c = o * (1 + rng.gauss(0, 0.0015))
        out.append(MinuteRow(i * 60_000, o, max(o, c) * 1.0004, min(o, c) * 0.9996, c, 1.0))
        px = c
    return out


@pytest.mark.parametrize("cut_minutes", [4 * 60 * 90 + 1, 4 * 60 * 90 + 137, 4 * 60 * 90 + 239])
@pytest.mark.parametrize("family", ["A", "B"])
def test_cut_inside_a_four_hour_bucket(cut_minutes: int, family: str) -> None:
    total = 4 * 60 * 140  # 140 four-hour bars
    rows = minute_rows(total, seed=7)
    full_bars = aggregate(rows, 0, total * 60_000, H4)
    part_rows = rows[:cut_minutes]
    # the cut leaves a partial last bucket, which aggregate drops
    part_bars = aggregate(part_rows, 0, cut_minutes * 60_000, H4)
    k = len(part_bars)
    assert k == cut_minutes // 240 and part_bars == full_bars[:k]
    ff = build_features(full_bars, "S", "4h", H4, family, 20)
    fp = build_features(part_bars, "S", "4h", H4, family, 20)
    for a, b in zip(
        (ff.center, ff.u1, ff.l1, ff.u2, ff.l2, ff.atr, ff.rsi),
        (fp.center, fp.u1, fp.l1, fp.u2, fp.l2, fp.atr, fp.rsi),
        strict=True,
    ):
        assert repr(a[:k]) == repr(b)  # repr so that nan equals nan
    assert ff.trend[:k] == fp.trend and ff.gauge_g2[:k] == fp.gauge_g2
    for gauge in ("G1", "G2"):
        sp = SignalParams(gauge=gauge)
        assert d1_signals(full_bars, ff, sp)[:k] == d1_signals(part_bars, fp, sp)
        assert d2_signals(full_bars, ff, sp)[:k] == d2_signals(part_bars, fp, sp)


def test_trades_before_the_cut_do_not_change() -> None:
    total = 4 * 60 * 200
    rows = minute_rows(total, seed=11)
    bars: list[Bar] = aggregate(rows, 0, total * 60_000, H4)
    f = build_features(bars, "S", "4h", H4, "A", 20)
    sp = SignalParams(gauge="G1")
    sig = d1_signals(bars, f, sp)
    win_full = Window("W", 30 * H4, len(bars) * H4)
    full = simulate(bars, H4, f, sig, SimParams("X3"), win_full, [], COSTS, "S")
    cut = 150
    win_cut = Window("W", 30 * H4, cut * H4)
    part = simulate(bars[:cut], H4, f, sig[:cut], SimParams("X3"), win_cut, [], COSTS, "S")
    # compare against the truncated features too, to prove they are the same inputs
    fp = build_features(bars[:cut], "S", "4h", H4, "A", 20)
    assert d1_signals(bars[:cut], fp, sp) == sig[:cut]
    done = [t for t in part.trades if t.exit_kind is not Kind.WINDOW_END]
    assert done, "need at least one closed trade before the cut"
    by_entry = {t.entry_ms: t for t in full.trades}
    for t in done:
        assert by_entry[t.entry_ms] == t
