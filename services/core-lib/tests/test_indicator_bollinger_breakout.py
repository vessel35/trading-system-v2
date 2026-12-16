"""Hold §3.13's Bollinger Breakout to hand-computed values on both execution paths.

The registered combination is (period 50, multiplier 1.0), but the decision rules do
not depend on the period, so most tables below run at period 3, where every band can
be worked out by hand. Each table is checked on the batch function and on the state
fed one candle at a time, and the two paths must also agree with each other exactly,
NaN included: the backtest engine and the live service read the state, research reads
the batch, and a decision that differed between them would be a parity failure.

Candles are built with `open = close`, `high = close + 1.0` and `low = close - 1.0`, and
a NaN close uses `open = 10.0, high = 14.0, low = 9.0`. Every price is a float, because
`Candle.validate` refuses an integer price.
"""

import dataclasses
import inspect
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from math import inf, isfinite, isnan, sqrt
from types import MappingProxyType
from typing import cast

import pytest
from core_lib.indicators import specs as indicator_specs
from core_lib.indicators import volatility
from core_lib.indicators.contracts import UnfinalizedCandleError
from core_lib.indicators.registry import DEFAULT_REGISTRY, IndicatorSpec
from core_lib.series import series_key
from core_lib.types import Candle

from indicator_reference import random_candles

NAN = float("nan")
START = datetime(2025, 1, 1, tzinfo=UTC)
IDENTIFIER = "Bollinger Breakout(multiplier=1.0,period=50)"
OUTPUT_KEYS = ["middle", "upper", "lower", "trend", "breakout"]
ROOT_2 = sqrt(2.0)
ROOT_6 = sqrt(6.0)

T2_CLOSES = [10.0, 10.0, 10.0, 10.0, 13.0, 13.0, 10.0, 7.0, 10.0, 10.0]
T3_CLOSES = [10.0, 10.0, 10.0, 10.0, 7.0, 7.0, 10.0, 13.0, 10.0, 10.0]


def _candle(
    index: int,
    close: float,
    *,
    open_price: float | None = None,
    high: float | None = None,
    low: float | None = None,
) -> Candle:
    if isnan(close):
        default_open, default_high, default_low = 10.0, 14.0, 9.0
    else:
        default_open, default_high, default_low = close, close + 1.0, close - 1.0
    return Candle(
        symbol="BTCUSDT",
        exchange="BINANCE",
        timeframe="1h",
        open_time=START + timedelta(hours=index),
        close_time=START + timedelta(hours=index + 1),
        open=default_open if open_price is None else open_price,
        high=default_high if high is None else high,
        low=default_low if low is None else low,
        close=close,
        volume=1.0,
        quote_volume=None,
        trade_count=None,
    )


def _candles(closes: Sequence[float], *, first_index: int = 0) -> list[Candle]:
    return [_candle(first_index + offset, close) for offset, close in enumerate(closes)]


def _registered() -> IndicatorSpec:
    return DEFAULT_REGISTRY.get("Bollinger Breakout", {"period": 50, "multiplier": 1.0})


def _same(left: float, right: float) -> bool:
    return (isnan(left) and isnan(right)) or left == right


def _assert_same_value(
    actual: dict[str, float], expected: dict[str, float], where: str = ""
) -> None:
    assert list(actual) == list(expected), where
    for key in expected:
        assert _same(actual[key], expected[key]), (where, key, actual[key], expected[key])


def _both_paths(
    candles: Sequence[Candle],
    *,
    period: int,
    multiplier: float = 1.0,
) -> tuple[list[dict[str, float]], list[bool]]:
    """Run the batch and the state, require exact agreement, and return the series."""
    batch = volatility.bollinger_breakout(candles, period, multiplier)
    state = volatility.BollingerBreakoutState(period, multiplier)
    readiness: list[bool] = []
    for index, candle in enumerate(candles):
        streamed = state.update(candle)
        _assert_same_value(streamed, batch[index], f"index {index}")
        _assert_same_value(state.current(), batch[index], f"current at {index}")
        readiness.append(state.warmed_up)
    assert len(batch) == len(candles)
    for value in batch:
        assert list(value) == OUTPUT_KEYS
    return batch, readiness


def _assert_row(
    value: dict[str, float],
    *,
    middle: float,
    width: float,
    trend: float,
    breakout: float,
    index: int,
) -> None:
    """Hold one candle to a hand-computed middle, half-width, trend and breakout.

    `width` is `k·σ`. When the middle and `width` are both whole numbers the bands are
    whole numbers too and are compared with `==`; a band with an irrational square root
    in it is compared to twelve significant digits.
    """
    if isnan(middle):
        assert isnan(value["middle"]), index
        assert isnan(value["upper"]), index
        assert isnan(value["lower"]), index
    else:
        assert value["middle"] == middle, index
        if width.is_integer():
            assert value["upper"] == middle + width, index
            assert value["lower"] == middle - width, index
        else:
            assert value["upper"] == pytest.approx(middle + width, rel=1e-12), index
            assert value["lower"] == pytest.approx(middle - width, rel=1e-12), index
    assert value["trend"] == trend, index
    assert value["breakout"] == breakout, index


def _seeded(candles: Sequence[Candle], *, period: int = 50) -> volatility.BollingerBreakoutState:
    state = volatility.BollingerBreakoutState(period, 1.0)
    state.seed(candles)
    return state


def test_the_registered_combination_is_pinned_to_section_3_13() -> None:
    spec = _registered()

    assert spec.identifier == IDENTIFIER
    assert spec.version == "1.0.0"
    assert spec.min_history == 51
    assert spec.make_state().min_history == 51
    assert spec.category == "volatility"
    assert spec.required_inputs == ()
    assert spec.undefined_outputs == ()
    assert spec.needs_reference_series is False
    assert spec.pinned_impl.startswith("technical_indicators_calc_spec.md §3.13")
    value = spec.compute_vectorized(random_candles(0)[:60])[-1]
    assert isinstance(value, dict)
    assert list(value) == OUTPUT_KEYS
    assert series_key(spec, "4h") == "bollinger_breakout:multiplier=1,period=50@4h"


# Table A: period 3, multiplier 1.0. Each row is (middle, k·σ, trend, breakout,
# warmed_up after this candle).
_TABLE_A = [
    (NAN, NAN, 0.0, 0.0, False),
    (NAN, NAN, 0.0, 0.0, False),
    (10.0, 0.0, 0.0, 0.0, False),
    (10.0, 0.0, 0.0, 0.0, True),
    (11.0, ROOT_2, 1.0, 1.0, True),
    (12.0, ROOT_2, 1.0, 0.0, True),
    (12.0, ROOT_2, 1.0, -1.0, True),
    (10.0, ROOT_6, -1.0, 0.0, True),
    (9.0, ROOT_2, -1.0, 0.0, True),
    (9.0, ROOT_2, -1.0, 0.0, True),
]

# Table A': the mirror of table A.
_TABLE_A_MIRRORED = [
    (NAN, NAN, 0.0, 0.0, False),
    (NAN, NAN, 0.0, 0.0, False),
    (10.0, 0.0, 0.0, 0.0, False),
    (10.0, 0.0, 0.0, 0.0, True),
    (9.0, ROOT_2, -1.0, -1.0, True),
    (8.0, ROOT_2, -1.0, 0.0, True),
    (8.0, ROOT_2, -1.0, 1.0, True),
    (10.0, ROOT_6, 1.0, 0.0, True),
    (11.0, ROOT_2, 1.0, 0.0, True),
    (11.0, ROOT_2, 1.0, 0.0, True),
]

# Table C: period 3, a NaN close at index 4.
_TABLE_C = [
    (NAN, NAN, 0.0, 0.0, False),
    (NAN, NAN, 0.0, 0.0, False),
    (10.0, 0.0, 0.0, 0.0, False),
    (11.0, ROOT_2, 1.0, 1.0, True),
    (NAN, NAN, 1.0, 0.0, False),
    (NAN, NAN, 1.0, 0.0, False),
    (NAN, NAN, 1.0, 0.0, False),
    (13.0, 0.0, 1.0, 0.0, False),
    (12.0, ROOT_2, -1.0, -1.0, True),
]


def _assert_table(
    closes: Sequence[float],
    table: Sequence[tuple[float, float, float, float, bool]],
) -> None:
    batch, readiness = _both_paths(_candles(closes), period=3)
    assert len(table) == len(closes)
    for index, (middle, width, trend, breakout, warmed) in enumerate(table):
        _assert_row(
            batch[index],
            middle=middle,
            width=width,
            trend=trend,
            breakout=breakout,
            index=index,
        )
        assert readiness[index] is warmed, index


def test_hand_computed_values_on_a_rising_then_falling_window() -> None:
    _assert_table(T2_CLOSES, _TABLE_A)


def test_the_mirrored_window_breaks_out_downward() -> None:
    _assert_table(T3_CLOSES, _TABLE_A_MIRRORED)


def test_the_registered_combination_breaks_out_after_a_flat_window() -> None:
    spec = _registered()
    candles = _candles([100.0] * 50 + [200.0, 200.0])
    batch = cast(list[dict[str, float]], spec.compute_vectorized(candles))
    state = spec.make_state()
    for index, candle in enumerate(candles):
        streamed = cast(dict[str, float], state.update(candle))
        _assert_same_value(streamed, batch[index], f"index {index}")
        if index == 49:
            assert state.warmed_up is False
        if index == 50:
            assert state.warmed_up is True

    for index in range(49):
        _assert_row(batch[index], middle=NAN, width=NAN, trend=0.0, breakout=0.0, index=index)
    for index in range(50):
        assert batch[index]["trend"] == 0.0
        assert batch[index]["breakout"] == 0.0
    _assert_row(batch[49], middle=100.0, width=0.0, trend=0.0, breakout=0.0, index=49)
    # Variance (49·2² + 98²)/50 = 196, and the previous close 100 equals the previous
    # upper 100, so the at-or-below condition holds with equality.
    _assert_row(batch[50], middle=102.0, width=14.0, trend=1.0, breakout=1.0, index=50)
    # Variance (48·4² + 2·96²)/50 = 384. The previous close 200 is already above the
    # previous upper 116, so this candle is no breakout even though it closes above
    # its own upper band too.
    _assert_row(batch[51], middle=104.0, width=sqrt(384.0), trend=1.0, breakout=0.0, index=51)


def test_a_nan_close_keeps_the_trend_and_withholds_the_breakout() -> None:
    _assert_table([10.0, 10.0, 10.0, 13.0, NAN, 13.0, 13.0, 13.0, 10.0], _TABLE_C)


def test_reseeding_drops_a_carried_trend() -> None:
    reseeded = _seeded(_candles(T2_CLOSES), period=3)
    assert reseeded.current()["trend"] == -1.0
    reseeded.seed(_candles(T3_CLOSES[:4]))
    fresh = _seeded(_candles(T3_CLOSES[:4]), period=3)

    _assert_same_value(reseeded.current(), fresh.current())
    assert reseeded.warmed_up is fresh.warmed_up is True
    assert reseeded.current() == {
        "middle": 10.0,
        "upper": 10.0,
        "lower": 10.0,
        "trend": 0.0,
        "breakout": 0.0,
    }


@pytest.mark.parametrize("length", [0, 1, 2, 3, 4])
def test_reseeding_matches_a_fresh_state_at_every_replay_length(length: int) -> None:
    replay = _candles(T3_CLOSES[:length])
    reseeded = _seeded(_candles(T2_CLOSES), period=3)
    reseeded.seed(replay)
    fresh = _seeded(replay, period=3)

    _assert_same_value(reseeded.current(), fresh.current())
    assert reseeded.warmed_up is fresh.warmed_up
    if length == 0:
        _assert_same_value(
            reseeded.current(),
            {"middle": NAN, "upper": NAN, "lower": NAN, "trend": 0.0, "breakout": 0.0},
        )
        assert reseeded.warmed_up is False


def test_reseeding_leaves_no_residue_from_a_different_price_scale() -> None:
    def scaled(closes: Sequence[float]) -> list[Candle]:
        return [
            _candle(index, close, open_price=close, high=close + 1.0, low=close * 0.5)
            for index, close in enumerate(closes)
        ]

    large = scaled([1_000_000.1 + 0.37 * (index % 7) for index in range(60)])
    small = scaled([1.1 + 0.013 * (index % 5) for index in range(51)])
    reseeded = _registered().make_state()
    reseeded.seed(large)
    reseeded.seed(small)
    fresh = _registered().make_state()
    fresh.seed(small)

    assert reseeded.current() == fresh.current()
    assert reseeded.warmed_up is fresh.warmed_up is True


@pytest.mark.parametrize(
    ("period", "multiplier", "error", "message"),
    [
        (0, 1.0, ValueError, "period must be positive"),
        (50, 0.0, ValueError, "multiplier must be positive"),
        (1.5, 1.0, TypeError, "period must be int"),
        (True, 1.0, TypeError, "period must be int"),
    ],
)
def test_invalid_parameters_are_refused_by_both_paths(
    period: object,
    multiplier: float,
    error: type[Exception],
    message: str,
) -> None:
    with pytest.raises(error, match=message):
        volatility.bollinger_breakout(_candles([10.0]), cast(int, period), multiplier)
    with pytest.raises(error, match=message):
        volatility.BollingerBreakoutState(cast(int, period), multiplier)


def test_an_empty_direct_batch_is_empty() -> None:
    assert volatility.bollinger_breakout([]) == []


@pytest.mark.parametrize("seeded", [51, 58, 76])
def test_the_first_update_after_a_populated_seed_continues_the_batch(seeded: int) -> None:
    candles = random_candles(0)
    batch = volatility.bollinger_breakout(candles)
    state = _seeded(candles[:seeded])

    continued = state.update(candles[seeded])

    _assert_same_value(continued, batch[seeded])
    # 51 is the first warm position, 58 a downward and 76 an upward breakout, all
    # three inside a falling trend.
    assert batch[seeded]["trend"] == -1.0
    assert batch[seeded]["breakout"] == {51: 0.0, 58: -1.0, 76: 1.0}[seeded]


def test_period_one_has_bands_on_the_first_candle_but_no_decision() -> None:
    batch, readiness = _both_paths(_candles([10.0, 12.0, 11.0]), period=1)

    _assert_row(batch[0], middle=10.0, width=0.0, trend=0.0, breakout=0.0, index=0)
    _assert_row(batch[1], middle=12.0, width=0.0, trend=1.0, breakout=0.0, index=1)
    _assert_row(batch[2], middle=11.0, width=0.0, trend=-1.0, breakout=0.0, index=2)
    assert readiness == [False, True, True]


def test_returned_values_are_independent_copies() -> None:
    state = volatility.BollingerBreakoutState(3, 1.0)
    candles = _candles(T2_CLOSES)
    kept: list[tuple[dict[str, float], dict[str, float]]] = []
    for candle in candles:
        returned = state.update(candle)
        snapshot = dict(returned)
        returned["middle"] = -1.0
        returned["trend"] = 99.0
        _assert_same_value(state.current(), snapshot)

        current = state.current()
        current["breakout"] = 42.0
        _assert_same_value(state.current(), snapshot)

        kept.append((state.current(), dict(snapshot)))

    for held, expected in kept:
        _assert_same_value(held, expected)


def _with_nan_close(candles: Sequence[Candle], index: int) -> list[Candle]:
    changed = list(candles)
    changed[index] = dataclasses.replace(changed[index], close=NAN)
    return changed


def _all_finite(value: dict[str, float]) -> bool:
    return all(isfinite(number) for number in value.values())


@pytest.mark.parametrize("case", ["a", "b", "c", "d", "e", "f", "g"])
def test_service_call_shapes_reach_the_documented_outcomes(case: str) -> None:
    base = random_candles(0)[:60]
    state = _registered().make_state()
    if case == "a":
        state.seed(base)
        assert state.warmed_up is True
        assert _all_finite(cast(dict[str, float], state.current()))
    elif case == "b":
        state.seed(base[:50])
        assert state.warmed_up is False
    elif case == "c":
        state.seed(_with_nan_close(base, 59))
        assert isnan(cast(dict[str, float], state.current())["middle"])
        assert state.warmed_up is False
    elif case == "d":
        state.seed(_with_nan_close(base, 9))
        assert cast(dict[str, float], state.current())["middle"] == 97.41890242806515
        assert state.warmed_up is False
    elif case == "e":
        state.seed(_with_nan_close(base, 8))
        assert state.warmed_up is True
        assert _all_finite(cast(dict[str, float], state.current()))
    elif case == "f":
        candles = _with_nan_close(base, 30)
        state.seed(candles[:59])
        value = cast(dict[str, float], state.update(candles[59]))
        assert isnan(value["middle"])
        assert isnan(value["upper"])
        assert isnan(value["lower"])
        assert state.warmed_up is False
    else:
        candles = _with_nan_close(base, 9)
        state.seed(candles[:59])
        value = cast(dict[str, float], state.update(candles[59]))
        assert _all_finite(value)
        assert state.warmed_up is False


@pytest.mark.parametrize("count", [0, 50, 51])
def test_the_registered_batch_enforces_the_51_candle_minimum(count: int) -> None:
    candles = random_candles(0)[:count]
    if count < 51:
        with pytest.raises(ValueError, match=f"requires 51 candles, got {count}"):
            DEFAULT_REGISTRY.compute_batch(candles, {"Bollinger Breakout"})
        return
    result = DEFAULT_REGISTRY.compute_batch(candles, {"Bollinger Breakout"})
    assert list(result) == [IDENTIFIER]
    expected = cast(list[dict[str, float]], _registered().compute_vectorized(candles))
    actual = cast(list[dict[str, float]], result[IDENTIFIER])
    assert len(actual) == len(expected)
    for index, (left, right) in enumerate(zip(actual, expected, strict=True)):
        _assert_same_value(left, right, f"index {index}")


def test_the_registered_batch_refuses_an_unfinalized_tail() -> None:
    candles = random_candles(0)[:51]
    with pytest.raises(UnfinalizedCandleError):
        DEFAULT_REGISTRY.compute_batch(
            candles,
            {"Bollinger Breakout"},
            decision_time=candles[49].close_time,
        )


def test_the_registered_batch_selects_by_name_or_identifier() -> None:
    candles = random_candles(0)[:60]
    by_identifier = cast(
        list[dict[str, float]],
        DEFAULT_REGISTRY.compute_batch(candles, {IDENTIFIER})[IDENTIFIER],
    )
    by_name = cast(
        list[dict[str, float]],
        DEFAULT_REGISTRY.compute_batch(candles, {"Bollinger Breakout"})[IDENTIFIER],
    )
    for index, (left, right) in enumerate(zip(by_identifier, by_name, strict=True)):
        _assert_same_value(left, right, f"index {index}")

    with pytest.raises(KeyError, match="not registered"):
        DEFAULT_REGISTRY.compute_batch(candles, {"Bollinger breakout"})

    resolved = DEFAULT_REGISTRY.resolve_specs(
        "explicit",
        (),
        [{"name": "bollinger breakout", "params": {"period": 50, "multiplier": 1.0}}],
    )
    assert [spec.identifier for spec in resolved] == [IDENTIFIER]


def test_a_flat_window_after_a_move_keeps_a_rounding_residue_and_the_trend() -> None:
    spec = _registered()
    closes = [99.0] * 50 + [100.0] * 120
    candles = _candles(closes)
    full = cast(list[dict[str, float]], spec.compute_vectorized(candles))
    state = spec.make_state()
    streamed = [cast(dict[str, float], state.update(candle)) for candle in candles]
    for index, (left, right) in enumerate(zip(streamed, full, strict=True)):
        _assert_same_value(left, right, f"index {index}")

    assert full[130] == {
        "middle": 100.0,
        "upper": 100.00000031449571,
        "lower": 99.99999968550429,
        "trend": 1.0,
        "breakout": 0.0,
    }
    for index in range(99, 170):
        width = full[index]["upper"] - full[index]["lower"]
        assert width > 0.0, index
        assert width == pytest.approx(6.289914153967402e-07, rel=1e-6), index
        assert full[index]["breakout"] == 0.0, index

    # The same candle computed from the start of the flat run: the window is the
    # same fifty closes, but nothing earlier left a residue, so the band collapses
    # and the middle never moved, so the trend was never set.
    fresh_candles = _candles(closes[81:], first_index=81)
    fresh, _ = _both_paths(fresh_candles, period=50)
    assert fresh[49] == {
        "middle": 100.0,
        "upper": 100.0,
        "lower": 100.0,
        "trend": 0.0,
        "breakout": 0.0,
    }


def test_a_misfiled_registration_is_refused_with_its_identifier(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        indicator_specs,
        "CATEGORY_SPECS",
        MappingProxyType({"trend": (_registered(),)}),
    )
    with pytest.raises(ValueError) as refused:
        indicator_specs._reject_misfiled_specs()
    assert str(refused.value) == f"{IDENTIFIER} declares 'volatility' but lives in 'trend'"


def test_an_infinite_close_is_warm_but_not_finite_and_poisons_the_window() -> None:
    candles = _candles([100.0 + (index % 5) for index in range(60)])
    candles[55] = _candle(55, inf, open_price=100.0, high=inf, low=99.0)
    candles += _candles([100.0] * 60, first_index=60)
    spec = _registered()
    batch = cast(list[dict[str, float]], spec.compute_vectorized(candles))
    state = spec.make_state()

    for index, candle in enumerate(candles):
        streamed = cast(dict[str, float], state.update(candle))
        _assert_same_value(streamed, batch[index], f"index {index}")
        if index == 55:
            assert state.warmed_up is True
            assert streamed["middle"] == inf
            assert streamed["upper"] == inf
            assert streamed["lower"] == inf

    assert isnan(batch[-1]["middle"])
    assert state.warmed_up is False


def test_a_constant_series_can_still_turn_and_break_out_on_rounding_residue() -> None:
    """Pin §3.13's constant-series case: rounding alone produces a trend and a breakout.

    Every close is 5.119 from the first candle, so mathematically the band never moves
    and has zero width. The rolling sum's rounding moves the middle down by one ulp at
    index 50, which sets the trend to -1, and the unchanged close is then above the
    lowered upper band while the previous close was equal to the previous upper band, so
    the breakout is +1. The research code computes the same values, and §3.13 keeps
    them for that parity.
    """
    spec = _registered()
    candles = _candles([5.119] * 60)
    batch = cast(list[dict[str, float]], spec.compute_vectorized(candles))
    state = spec.make_state()
    for index, candle in enumerate(candles):
        streamed = cast(dict[str, float], state.update(candle))
        _assert_same_value(streamed, batch[index], f"index {index}")

    assert batch[49] == {
        "middle": 5.119,
        "upper": 5.119,
        "lower": 5.119,
        "trend": 0.0,
        "breakout": 0.0,
    }
    assert batch[50] == {
        "middle": 5.118999999999999,
        "upper": 5.118999999999999,
        "lower": 5.118999999999999,
        "trend": -1.0,
        "breakout": 1.0,
    }
    for index in range(51, 60):
        assert batch[index]["upper"] == batch[index]["lower"] == 5.118999999999999, index
        assert batch[index]["trend"] == -1.0, index
        assert batch[index]["breakout"] == 0.0, index


@pytest.mark.parametrize("multiplier", [0.5, 2.0])
def test_the_state_applies_the_multiplier_exactly_as_the_batch_does(multiplier: float) -> None:
    """Hold both paths together at a multiplier the registered entry does not use.

    The registry carries multiplier 1.0 only, where a band width that forgot the
    multiplier would look the same, so the two public signatures are compared here at
    a narrower and a wider band on a stream that breaks out both ways.
    """
    batch, _ = _both_paths(random_candles(0), period=50, multiplier=multiplier)
    directions = {value["breakout"] for value in batch}
    assert {1.0, -1.0} <= directions


def test_the_state_defaults_match_the_batch_function_defaults() -> None:
    defaults = {
        name: parameter.default
        for name, parameter in inspect.signature(volatility.bollinger_breakout).parameters.items()
        if parameter.default is not inspect.Parameter.empty
    }
    assert defaults == {"period": 50, "multiplier": 1.0}
    state = volatility.BollingerBreakoutState()
    assert state.period == defaults["period"]
    assert state.multiplier == defaults["multiplier"]
    assert state.min_history == 51


def test_the_registered_batch_checks_finality_for_a_supplied_or_fallback_decision_time() -> None:
    candles = random_candles(0)[:52]

    supplied = DEFAULT_REGISTRY.compute_batch(
        candles[:51],
        {"Bollinger Breakout"},
        decision_time=candles[50].close_time,
    )
    expected = cast(list[dict[str, float]], _registered().compute_vectorized(candles[:51]))
    actual = cast(list[dict[str, float]], supplied[IDENTIFIER])
    for index, (left, right) in enumerate(zip(actual, expected, strict=True)):
        _assert_same_value(left, right, f"index {index}")

    # With no decision time the batch falls back to the close of the last element.
    # Putting the latest candle first leaves it closing after that fallback time, so
    # the fallback check must refuse the list rather than skip it.
    reordered = [candles[51], *candles[:51]]
    with pytest.raises(UnfinalizedCandleError):
        DEFAULT_REGISTRY.compute_batch(reordered, {"Bollinger Breakout"})

    accepted = DEFAULT_REGISTRY.compute_batch(
        reordered,
        {"Bollinger Breakout"},
        decision_time=candles[51].close_time,
    )
    assert len(accepted[IDENTIFIER]) == 52
