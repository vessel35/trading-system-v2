"""ACC tests: fixed-risk account analysis (plan 6.19)."""

from __future__ import annotations

import math

import pytest

from orange.config import SYMBOLS, Window
from orange.metrics import (
    AccountInputError,
    account_returns,
    entry_multiple,
    leverage_stats,
    leverage_walk,
)
from orange.simulator import Kind, Trade


def tr(sym: str, entry: int, exit_: int, m: float, r: float = 0.0, side: int = 1) -> Trade:
    # entry_ref = 100 * m and stop_distance = 1 give the multiple m exactly (0.01 * 100m / 1)
    return Trade(sym, side, entry, 100.0, entry, 100.0 * m, 1.0, exit_, exit_, "x", Kind.OPEN_FILL,
                 100.0, False, 0.0, 0.0, 0.0, 0, 0.0, (), r, 0.0, r, 0.0)  # fmt: skip


BTC, ETH, SOL, XRP = SYMBOLS
W100 = Window("T", 0, 100)


def test_acc1_daily_return_scaling() -> None:
    ann, _ = account_returns([2.0, -1.0, 0.5], 3)
    assert ann == pytest.approx(1.825)
    assert ann != pytest.approx(182.5)


def test_acc2_drawdown() -> None:
    assert account_returns([1.0, -3.0, 2.0, -1.0, 0.0], 5)[1] == pytest.approx(0.03)
    assert account_returns([0.0] * 5, 5)[1] == 0.0
    assert account_returns([-1.0, -1.0], 2)[1] == pytest.approx(0.02)


def test_acc3_entry_multiple_and_nan() -> None:
    long = Trade(BTC, 1, 0, 100.0, 0, 100.0, 0.5, 1, 1, "x", Kind.OPEN_FILL, 1.0, False, 0.0, 0.0,
                 0.0, 0, 0.0, (), 0.0, 0.0, 0.0, 0.0)  # fmt: skip
    assert entry_multiple(long) == pytest.approx(2.0)
    short = Trade(BTC, -1, 0, 2.0, 0, 2.0, 0.001, 1, 1, "x", Kind.OPEN_FILL, 1.0, False, 0.0, 0.0,
                  0.0, 0, 0.0, (), 0.0, 0.0, 0.0, 0.0)  # fmt: skip
    assert entry_multiple(short) == pytest.approx(20.0)
    bad = Trade(BTC, 1, 0, 100.0, 0, 100.0, math.nan, 1, 1, "x", Kind.OPEN_FILL, 1.0, False, 0.0,
                0.0, 0.0, 0, 0.0, (), 0.0, 0.0, 0.0, 0.0)  # fmt: skip
    with pytest.raises(AccountInputError):
        entry_multiple(bad)


def test_acc4_stats_and_nearest_rank() -> None:
    n, med, p95, mx, over = leverage_stats(
        [tr(BTC, i, i + 1, m) for i, m in enumerate([9, 1, 5, 2, 5.000000000000001])]
    )
    assert (n, med, p95, mx, over) == (5, 5.0, 9.0, 9.0, 2)
    n0, a, b, c, o = leverage_stats([])
    assert n0 == 0 and o == 0 and math.isnan(a) and math.isnan(b) and math.isnan(c)
    assert leverage_stats([tr(BTC, i, i + 1, m) for i, m in enumerate([4, 1, 3, 2])])[1:3] == (
        2.5,
        4.0,
    )
    ms = list(range(20, 0, -1))
    ms = ms[::2] + ms[1::2]
    n, med, p95, mx, over = leverage_stats([tr(BTC, i, i + 1, float(m)) for i, m in enumerate(ms)])
    assert (n, med, p95, mx, over) == (20, 10.5, 19.0, 20.0, 15)


def test_acc5_exits_before_entries() -> None:
    a = [tr(BTC, 0, 40, 3), tr(XRP, 10, 20, 2.5), tr(ETH, 40, 70, 3), tr(SOL, 50, 60, 3)]
    s, frac = leverage_walk(a, W100)
    assert s == 6.0 and frac == pytest.approx(0.2)
    b = [tr(BTC, 0, 40, 3), tr(ETH, 40, 70, 3), tr(XRP, 40, 50, 2.5)]
    s, frac = leverage_walk(b, W100)
    assert s == 5.5 and frac == pytest.approx(0.1)


def test_acc6_sum_is_recomputed_not_accumulated() -> None:
    t = [tr(BTC, 0, 10, 0.1), tr(ETH, 1, 10, 0.3), tr(SOL, 2, 10, 4.9), tr(XRP, 20, 60, 5.0)]
    s, frac = leverage_walk(t, W100)
    assert s == math.fsum([0.1, 0.3, 4.9])
    assert frac == pytest.approx(0.08)
    # same-date sum, not an average
    day = [1.0, 0.5, 0.0, 0.0]
    ann, _ = account_returns([sum(day)], 3)
    assert ann == pytest.approx(0.015 * 365 / 3)


def test_acc8_zero_length_trade() -> None:
    t = [tr(BTC, 0, 40, 3), tr(ETH, 40, 40, 6, r=-1.1), tr(SOL, 40, 50, 3)]
    s, frac = leverage_walk(t, W100)
    assert s == 9.0
    assert frac == 0.0
    assert leverage_stats(t)[4] == 1
