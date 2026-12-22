"""Verify the preload split, the history windows, and the value rule both services share."""

from __future__ import annotations

import math
from collections import OrderedDict
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta

import pytest
from core_lib.series import (
    SeriesHistoryWindows,
    SeriesValue,
    capture_series_value,
    check_series_value,
    seed_and_buffer,
)
from core_lib.types import Candle

_BASE = datetime(2026, 1, 1, tzinfo=UTC)


def _candles(count: int) -> list[Candle]:
    return [
        Candle(
            symbol="BTCUSDT",
            exchange="binance",
            timeframe="1h",
            open_time=_BASE + timedelta(hours=index),
            close_time=_BASE + timedelta(hours=index + 1),
            open=100.0 + index,
            high=101.0 + index,
            low=99.0 + index,
            close=100.0 + index,
            volume=1.0,
            quote_volume=None,
            trade_count=None,
        )
        for index in range(count)
    ]


class _RecordingState:
    """Count seeded and updated bars and record every call, including warmed_up reads."""

    def __init__(self, *, warm_at: int = 1) -> None:
        self.calls: list[tuple[object, ...]] = []
        self.seen = 0
        self.warm_at = warm_at

    @property
    def warmed_up(self) -> bool:
        self.calls.append(("warmed_up",))
        return self.seen >= self.warm_at

    def seed(self, candles: Sequence[Candle]) -> None:
        self.calls.append(("seed", candles))
        self.seen = len(candles)

    def update(self, candle: Candle) -> SeriesValue:
        self.calls.append(("update", candle.close_time))
        self.seen += 1
        return float(self.seen)


def _recording_check(calls: list[tuple[object, ...]]) -> Callable[[SeriesValue], None]:
    def check(value: SeriesValue) -> None:
        calls.append(("check", value))

    return check


def test_seed_and_buffer_reproduces_the_baseline_calls_for_zero_and_one_update() -> None:
    candles = _candles(5)

    state = _RecordingState()
    assert seed_and_buffer(state, candles, 0, _recording_check(state.calls), windowed=False) == []
    assert state.calls == [("seed", candles), ("warmed_up",)]
    assert state.calls[0][1] is candles

    state = _RecordingState()
    buffered = seed_and_buffer(state, candles, 1, _recording_check(state.calls), windowed=False)
    assert state.calls == [
        ("seed", candles[:4]),
        ("update", candles[4].close_time),
        ("check", 5.0),
        ("warmed_up",),
    ]
    assert buffered == [(candles[4], 5.0)]


def test_seed_and_buffer_checks_each_update_and_rejects_a_bad_split() -> None:
    candles = _candles(6)
    state = _RecordingState()
    buffered = seed_and_buffer(state, candles, 3, _recording_check(state.calls), windowed=True)
    assert state.calls == [
        ("seed", candles[:3]),
        ("update", candles[3].close_time),
        ("check", 4.0),
        ("warmed_up",),
        ("update", candles[4].close_time),
        ("check", 5.0),
        ("warmed_up",),
        ("update", candles[5].close_time),
        ("check", 6.0),
        ("warmed_up",),
    ]
    assert buffered == [(candles[3], 4.0), (candles[4], 5.0), (candles[5], 6.0)]

    state = _RecordingState()

    def failing(value: SeriesValue) -> None:
        state.calls.append(("check", value))
        if value == 5.0:
            raise ValueError("indicator X emitted a non-finite value")

    with pytest.raises(ValueError, match="non-finite"):
        seed_and_buffer(state, candles, 3, failing, windowed=True)
    assert [call[0] for call in state.calls].count("update") == 2

    with pytest.raises(ValueError, match="did not warm up"):
        seed_and_buffer(_RecordingState(warm_at=10), candles, 2, lambda value: None, windowed=True)
    with pytest.raises(ValueError, match="did not warm up"):
        seed_and_buffer(_RecordingState(warm_at=10), candles, 0, lambda value: None, windowed=False)
    for wrong in (-1, len(candles) + 1):
        with pytest.raises(ValueError, match="must fit inside the preload"):
            seed_and_buffer(_RecordingState(), candles, wrong, lambda value: None, windowed=True)


class _ReusingState(_RecordingState):
    """Return the same dictionary from every update, as a valid ``SeriesState`` may."""

    def __init__(self) -> None:
        super().__init__()
        self.value: dict[str, float] = {}

    def update(self, candle: Candle) -> SeriesValue:
        super().update(candle)
        self.value["seen"] = float(self.seen)
        return self.value


def test_seed_and_buffer_keeps_each_value_when_a_state_reuses_its_dictionary() -> None:
    candles = _candles(6)
    state = _ReusingState()
    buffered = seed_and_buffer(state, candles, 3, lambda value: None, windowed=True)
    assert [value for _, value in buffered] == [{"seen": 4.0}, {"seen": 5.0}, {"seen": 6.0}]
    assert all(value is not state.value for _, value in buffered)


class _OrderedState(_RecordingState):
    """Return a new ``OrderedDict`` from every update and keep each one it returned."""

    def __init__(self) -> None:
        super().__init__()
        self.returned: list[OrderedDict[str, float]] = []

    def update(self, candle: Candle) -> SeriesValue:
        super().update(candle)
        value = OrderedDict(seen=float(self.seen))
        self.returned.append(value)
        return value


def test_seed_and_buffer_returns_the_very_value_of_a_series_without_a_window() -> None:
    """A series without a window gets the object its state returned, as it does on main."""
    candles = _candles(5)
    state = _OrderedState()
    buffered = seed_and_buffer(state, candles, 1, lambda value: None, windowed=False)
    assert buffered == [(candles[4], OrderedDict(seen=5.0))]
    assert buffered[0][1] is state.returned[0]
    assert type(buffered[0][1]) is OrderedDict

    windowed = _OrderedState()
    kept = seed_and_buffer(windowed, candles, 2, lambda value: None, windowed=True)
    assert [value for _, value in kept] == [{"seen": 4.0}, {"seen": 5.0}]
    assert all(
        value is not returned for (_, value), returned in zip(kept, windowed.returned, strict=True)
    )


def _at(hour: int) -> datetime:
    return _BASE + timedelta(hours=hour)


def test_series_history_windows_assemble_a_fresh_tuple_per_call() -> None:
    plain = SeriesHistoryWindows({"rsi": 1})
    current: dict[str, object] = {"b": 2.0, "rsi": 50.0, "a": 1.0}
    assembled = plain.strategy_indicators(current)
    assert assembled == current and list(assembled) == list(current)
    assert assembled is not current
    assert not plain.has_windows and "rsi" not in plain and plain.depth("rsi") == 1

    windows = SeriesHistoryWindows({"bands": 3, "ema": 2, "rsi": 1})
    assert windows.has_windows and "bands" in windows and windows.depth("bands") == 3
    values = [{"upper": float(index)} for index in range(4)]
    for hour, value in enumerate(values):
        windows.append("bands", _at(hour), value)
    windows.extend("ema", [(_at(2), 20.0), (_at(3), 30.0)])
    current = {"ema": 30.0, "bands": values[-1], "rsi": 55.0}
    first = windows.strategy_indicators(current)
    assert list(first) == ["ema", "bands", "rsi"]
    assert first["ema"] == (20.0, 30.0)
    assert first["bands"] == ({"upper": 1.0}, {"upper": 2.0}, {"upper": 3.0})
    assert first["rsi"] == 55.0
    bands = first["bands"]
    assert isinstance(bands, tuple)
    assert all(element is not value for element, value in zip(bands, values[1:], strict=True))

    bands[0]["upper"] = 99.0
    first["ema"] = (0.0, 0.0)
    second = windows.strategy_indicators(current)
    assert second["bands"] == ({"upper": 1.0}, {"upper": 2.0}, {"upper": 3.0})
    assert second["ema"] == (20.0, 30.0)
    assert second["bands"] is not bands


def test_capture_series_value_copies_a_dictionary_and_keeps_a_number() -> None:
    reused = {"upper": 1.0}
    captured = capture_series_value(reused)
    reused["upper"] = 2.0
    assert captured == {"upper": 1.0} and captured is not reused
    assert capture_series_value(1.5) == 1.5


def test_series_history_windows_refuse_a_window_out_of_step() -> None:
    short = SeriesHistoryWindows({"ema": 3})
    short.extend("ema", [(_at(0), 1.0), (_at(1), 2.0)])
    with pytest.raises(RuntimeError, match="out of step"):
        short.strategy_indicators({"ema": 2.0})

    windows = SeriesHistoryWindows({"bands": 2})
    last = {"upper": 2.0}
    windows.extend("bands", [(_at(0), {"upper": 1.0}), (_at(1), last)])
    with pytest.raises(RuntimeError, match="out of step"):
        windows.strategy_indicators({"bands": dict(last)})
    with pytest.raises(RuntimeError, match="out of step"):
        windows.strategy_indicators({})
    assert windows.strategy_indicators({"bands": last})["bands"] == ({"upper": 1.0}, last)

    with pytest.raises(RuntimeError, match="does not follow"):
        windows.append("bands", _at(1), {"upper": 3.0})
    with pytest.raises(RuntimeError, match="does not follow"):
        windows.append("bands", _at(0), {"upper": 3.0})
    with pytest.raises(RuntimeError, match="does not follow"):
        SeriesHistoryWindows({"ema": 3}).extend("ema", [(_at(0), 1.0), (_at(0), 2.0)])

    windows.append("rsi", _at(0), 1.0)
    windows.append("rsi", _at(0), 1.0)
    assert "rsi" not in windows


_CHECK_CASES: list[tuple[object, tuple[str, ...], str | None]] = [
    (1.5, (), None),
    ({"upper": 1.0, "lower": 0.5}, (), None),
    (float("nan"), (), "non-finite"),
    (True, (), "non-numeric"),
    ({"upper": True}, (), "non-numeric"),
    ({"percent_b": float("nan"), "middle": 1.0}, ("percent_b",), None),
    ({"percent_b": math.inf, "middle": 1.0}, ("percent_b",), None),
    ({"percent_b": 0.5, "middle": float("nan")}, ("percent_b",), "non-finite"),
    (float("nan"), ("percent_b",), "non-finite"),
]
"""Values, outputs the registry leaves undefined, and the expected refusal, if any."""


@pytest.mark.parametrize(("value", "undefined", "message"), _CHECK_CASES)
def test_check_series_value_accepts_and_refuses_by_rule(
    value: object, undefined: tuple[str, ...], message: str | None
) -> None:
    identifier = "Bollinger Bands(multiplier=2.0,period=20)"
    if message is None:
        check_series_value(value, identifier, undefined)
        return
    with pytest.raises(ValueError, match=message) as raised:
        check_series_value(value, identifier, undefined)
    assert str(raised.value) == f"indicator {identifier} emitted a {message} value"
