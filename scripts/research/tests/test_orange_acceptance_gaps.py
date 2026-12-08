"""Tests added after the stage 7 acceptance run found mutations that no test caught."""

from __future__ import annotations

from dataclasses import replace

import pytest

from orange.bars import Bar, FundingEvent, MinuteContiguityError, MinuteRow, aggregate
from orange.config import Window
from orange.features import Color
from orange.selection import choose
from orange.signals import SignalParams, d1_signals
from orange.simulator import Kind, SimParams, included_funding, simulate

from .helpers import COSTS, TF, flat_features, win_for

SYM = "BTC/USDT:USDT"


def flat(n: int = 6) -> list[Bar]:
    return [Bar(i * TF, 100, 101, 99, 100.0, 1.0) for i in range(n)]


def test_entry_is_the_next_bar_open_not_the_signal_bar() -> None:
    bars = flat()
    bars[2] = Bar(2 * TF, 105, 106, 104, 105.0, 1.0)  # distinct open: 105, signal bar closes 100
    f = flat_features(bars, atr=2.0)
    res = simulate(bars, TF, f, [0, 1, 0, 0, 0, 0], SimParams("X1"), win_for(bars), [], COSTS, SYM)
    t = res.trades[0]
    assert t.signal_open_ms == TF and t.entry_ms == 2 * TF and t.entry_ref == 105.0


def test_gap_through_the_stop_fills_at_the_open_with_doubled_slippage() -> None:
    bars = flat()
    bars[3] = Bar(3 * TF, 90, 91, 89, 90.0, 1.0)  # opens below the stop 96
    f = flat_features(bars, atr=2.0)
    res = simulate(bars, TF, f, [0, 1, 0, 0, 0, 0], SimParams("X1"), win_for(bars), [], COSTS, SYM)
    t = res.trades[0]
    assert t.exit_reason == "STOP" and t.gap_filled and t.exit_ref == 90.0
    assert t.slippage_per_unit == pytest.approx(0.0005 * 100 + 0.0001 * 2.0 * 90.0)


def ev(t: int, rate: float, price: float = 100.0) -> FundingEvent:
    return FundingEvent(SYM, t, t, repr(rate), rate, price)


def test_funding_sign_and_boundaries() -> None:
    win = Window("T", 0, 10 * TF)
    events = [ev(TF, 0.001), ev(2 * TF, 0.001), ev(3 * TF, 0.001), ev(9 * TF, 0.001)]
    entry = 2 * TF
    long = included_funding(events, 1, entry, Kind.OPEN_FILL, 5 * TF, 5 * TF, TF, win)
    assert [t for t, _ in long] == [3 * TF]  # the event at the entry minute is excluded
    assert long[0][1] == pytest.approx(0.1)
    short = included_funding(events, -1, entry, Kind.OPEN_FILL, 5 * TF, 5 * TF, TF, win)
    assert short[0][1] == pytest.approx(-0.1)
    late = included_funding(events, 1, entry, Kind.OPEN_FILL, 9 * TF, 9 * TF, TF, win)
    assert [t for t, _ in late] == [3 * TF, 9 * TF]


def test_funding_enters_the_trade_cost() -> None:
    bars = flat()
    f = flat_features(bars, atr=2.0)
    base = simulate(bars, TF, f, [0, 1, 0, 0, 0, 0], SimParams("X1"), win_for(bars), [], COSTS, SYM)
    funded = simulate(
        bars, TF, f, [0, 1, 0, 0, 0, 0], SimParams("X1"), win_for(bars), [ev(3 * TF, 0.001)],
        COSTS, SYM,
    )  # fmt: skip
    t0, t1 = base.trades[0], funded.trades[0]
    assert t1.funding_n == 1 and t1.funding_per_unit == pytest.approx(0.1)
    assert t1.cost_r - t0.cost_r == pytest.approx(0.1 / 4)  # d = 4
    neg = simulate(
        bars, TF, f, [0, 1, 0, 0, 0, 0], SimParams("X1"), win_for(bars), [ev(3 * TF, -0.001)],
        COSTS, SYM,
    )  # fmt: skip
    assert neg.trades[0].cost_r < t0.cost_r  # a received payment lowers the cost


def test_tie_boundary_is_exactly_the_margin() -> None:
    pref = ("b", "a")
    assert choose({"a": 0.30, "b": 0.25}, pref)[0] == "a"  # a difference of 0.05 is not a tie
    assert choose({"a": 0.30, "b": 0.251}, pref)[0] == "b"
    assert choose({"a": 0.305, "b": 0.25}, pref)[0] == "a"  # 0.055 is not a tie either


def test_aggregate_rejects_a_missing_minute_next_to_a_duplicate() -> None:
    rows = [MinuteRow(t * 60_000, 1, 1, 1, 1, 0) for t in (0, 1, 1, 3)]  # right count, wrong grid
    with pytest.raises(MinuteContiguityError):
        aggregate(rows, 0, 4 * 60_000, 60_000)


def test_short_breakout_needs_a_close_strictly_below_the_band() -> None:
    bars = flat(5)
    f = flat_features(bars)
    f = replace(
        f, trend=[Color.PURPLE] * 5, gauge_g1=[Color.PURPLE] * 5, gauge_g2=[Color.PURPLE] * 5
    )
    bars[1] = Bar(TF, 100, 101, 88, 90.0, 1.0)  # close equal to L1 = 90
    assert d1_signals(bars, f, SignalParams())[1] == 0
    bars[1] = Bar(TF, 100, 101, 88, 89.9, 1.0)
    assert d1_signals(bars, f, SignalParams())[1] == -1
