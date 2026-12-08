"""Hold the registered Bollinger Breakout to the research code it was adopted from.

Issue #64 chose the definition its research code computes: family A bands at period
50 and `BAND1_K`, `trend_colors` over the centre line, and the raw `breakout` rule.
The core-lib registry entry is checked here, on both its batch and its state path,
against exactly that, at every index and on all five outputs, with no tolerance and
NaN counted equal to NaN. Only synthetic bars are used and nothing reads a database.

What is compared is the raw `breakout` function, not `d1_signals`, which adds the
finiteness and trend or gauge filters a strategy applies on top of it. Exact equality
holds because both sides compute the same input from the same first bar; a different
starting bar leaves the bands equal only to rounding (§3.13 of the indicator
standard).
"""

from __future__ import annotations

from math import isnan
from typing import cast

import pytest
from core_lib.indicators.registry import DEFAULT_REGISTRY, IndicatorSpec

from orange.bars import Bar
from orange.config import BAND1_K
from orange.features import Color, SeriesFeatures, build_features, to_candles
from orange.signals import breakout

from .helpers import mk_bars

SYMBOL = "BTC/USDT:USDT"
TF = "4h"
TF_MS = 14_400_000
PERIOD = 50
KEYS = ("middle", "upper", "lower", "trend", "breakout")
TREND_SIGN = {Color.GREEN: 1.0, Color.PURPLE: -1.0, Color.NONE: 0.0}
RANDOM_SEEDS = {"random-1": 1, "random-2": 2, "random-3": 3, "random-2026": 2026}


def _integer_ties() -> list[Bar]:
    """Whole-number closes whose rolling sums are exact, so the centre line repeats.

    The closes are whole numbers stored as floats; `Candle.validate` refuses an int.
    """
    closes = [100.0 + i for i in range(60)]
    for i in range(60, 160):
        closes.append(closes[i - 50])
    for _ in range(160, 220):
        closes.append(closes[-1] - 2.0)
    for i in range(220, 320):
        closes.append(closes[i - 50])
    return [Bar(i * TF_MS, c, c + 1.0, c - 1.0, c, 1.0) for i, c in enumerate(closes)]


def _constant() -> list[Bar]:
    """Closes that never change; rounding alone turns the trend and breaks out at 50."""
    return [Bar(i * TF_MS, 5.119, 6.119, 4.119, 5.119, 1.0) for i in range(60)]


def _nan_close() -> list[Bar]:
    bars = mk_bars(300, 11, tf=TF_MS)
    bar = bars[150]
    bars[150] = Bar(bar.open_ms, bar.open, bar.open * 1.002, bar.open * 0.998, float("nan"), 1.0)
    return bars


def _bars(name: str) -> list[Bar]:
    if name in RANDOM_SEEDS:
        return mk_bars(600, RANDOM_SEEDS[name], tf=TF_MS)
    if name == "integer-ties":
        return _integer_ties()
    if name == "constant":
        return _constant()
    return _nan_close()


INPUTS = [*RANDOM_SEEDS, "integer-ties", "nan-close", "constant"]


def _features(bars: list[Bar]) -> SeriesFeatures:
    return build_features(bars, SYMBOL, TF, TF_MS, "A", PERIOD)


def _research(bars: list[Bar]) -> list[dict[str, float]]:
    features = _features(bars)
    expected: list[dict[str, float]] = []
    for k in range(len(bars)):
        if k == 0:
            direction = 0.0
        elif breakout(1, k, bars, features):
            direction = 1.0
        elif breakout(-1, k, bars, features):
            direction = -1.0
        else:
            direction = 0.0
        expected.append(
            {
                "middle": features.center[k],
                "upper": features.u1[k],
                "lower": features.l1[k],
                "trend": TREND_SIGN[features.trend[k]],
                "breakout": direction,
            }
        )
    return expected


def _registered() -> IndicatorSpec:
    return DEFAULT_REGISTRY.get("Bollinger Breakout", {"period": PERIOD, "multiplier": 1.0})


def _same(left: float, right: float) -> bool:
    return (isnan(left) and isnan(right)) or left == right


@pytest.mark.parametrize("name", INPUTS)
def test_the_registered_combination_reproduces_the_research_code(name: str) -> None:
    assert BAND1_K == 1.0
    bars = _bars(name)
    expected = _research(bars)
    candles = to_candles(bars, SYMBOL, TF, TF_MS)
    spec = _registered()
    batch = cast(list[dict[str, float]], spec.compute_vectorized(candles))
    state = spec.make_state()
    streamed = [cast(dict[str, float], state.update(candle)) for candle in candles]

    mismatches: list[str] = []
    for path, actual in (("batch", batch), ("state", streamed)):
        assert len(actual) == len(expected), path
        for index, (got, want) in enumerate(zip(actual, expected, strict=True)):
            assert tuple(got) == KEYS, (path, index)
            for key in KEYS:
                if not _same(got[key], want[key]):
                    mismatches.append(
                        f"{name} {path} index {index} {key}: "
                        f"expected {want[key]!r}, got {got[key]!r}"
                    )
    assert not mismatches, "\n".join(mismatches[:10])


def test_the_parity_inputs_contain_breakouts_ties_and_a_nan_window() -> None:
    directions: set[float] = set()
    for name in RANDOM_SEEDS:
        directions.update(row["breakout"] for row in _research(_bars(name)))
    assert {1.0, -1.0} <= directions

    ties = _features(_integer_ties())
    held = {
        ties.trend[t]
        for t in range(1, len(ties.center))
        if not isnan(ties.center[t]) and ties.center[t] == ties.center[t - 1]
    }
    assert {Color.GREEN, Color.PURPLE} <= held

    gap = _features(_nan_close())
    undefined = [t for t in range(50, len(gap.center)) if isnan(gap.center[t])]
    assert undefined
    assert all(gap.trend[t] is not Color.NONE for t in undefined)

    constant = _research(_constant())
    assert constant[50]["trend"] == -1.0
    assert constant[50]["breakout"] == 1.0
