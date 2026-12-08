"""Fixed protocol constants: windows, data range, costs read from the platform (plan 4.1, 6.12)."""

from __future__ import annotations

from datetime import UTC, datetime

from orange.config import (
    DATA_END_MS,
    DATA_START_MS,
    IS_END_MS,
    IS_START_MS,
    SYMBOLS,
    TIMEFRAMES,
    WINDOWS,
    CostParams,
    enumerate_combos,
)


def ms(y: int, m: int, d: int) -> int:
    return int(datetime(y, m, d, tzinfo=UTC).timestamp() * 1000)


def test_windows_follow_the_assignment() -> None:
    assert DATA_START_MS == ms(2021, 7, 1)
    assert IS_START_MS == ms(2022, 1, 1) and IS_END_MS == ms(2025, 1, 1)
    assert DATA_END_MS == ms(2026, 12, 4)
    is_w, oos_w = WINDOWS["IS"], WINDOWS["OOS"]
    assert (is_w.start_ms, is_w.end_ms, is_w.days) == (IS_START_MS, IS_END_MS, 1096)
    assert (oos_w.start_ms, oos_w.end_ms, oos_w.days) == (IS_END_MS, DATA_END_MS, 702)
    assert is_w.end_ms == oos_w.start_ms  # no gap and no overlap between the windows


def test_symbols_timeframes_and_combination_ids() -> None:
    assert SYMBOLS == ("BTC/USDT:USDT", "ETH/USDT:USDT", "SOL/USDT:USDT", "XRP/USDT:USDT")
    assert TIMEFRAMES == {"15m": 900_000, "1h": 3_600_000, "4h": 14_400_000}
    combos = enumerate_combos()
    assert [c.combo_id for c in combos] == list(range(144))
    assert combos[110].label == "4h-A-50-G1-D1-X3" and combos[0].label == "15m-A-20-G1-D1-X1"
    assert len({c.label for c in combos}) == 144


def test_costs_come_from_the_platform_cost_model() -> None:
    p = CostParams.from_platform()
    assert (p.fee_rate, p.entry_slip, p.exit_slip, p.gap_mult) == (0.0005, 0.0005, 0.0001, 2.0)
