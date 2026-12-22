"""Provide the execution contract shared by indicators and candlestick patterns."""

import re
from collections.abc import Mapping
from typing import Final

from core_lib.candles import _TIMEFRAME_PATTERN, timeframe_duration

from .contracts import PairedSeriesState, SeriesParam, SeriesSpec, SeriesState, SeriesValue
from .history import (
    SeriesHistoryWindows,
    capture_series_value,
    check_series_value,
    seed_and_buffer,
)

_SERIES_NAME_KEY = re.compile(r"[^a-z0-9]+")

DEFAULT_SERIES_HISTORY_DEPTH: Final = 1
"""The number of values a series passes when its declaration sets no ``history_depth``."""

MAX_SERIES_HISTORY_DEPTH: Final = 100
"""The largest ``history_depth`` a declaration may set."""

_REQUIRED_KEYS: Final = frozenset({"name", "params"})
_OPTIONAL_KEYS: Final = frozenset({"timeframe", "history_depth"})


def normalize_series_name(name: str) -> str:
    """Return the execution-key name prefix shared by both services."""
    return _SERIES_NAME_KEY.sub("_", name.casefold()).strip("_")


def series_descriptor_parts(
    descriptor: Mapping[str, object],
) -> tuple[str, Mapping[str, object], str]:
    """Validate and split a strategy or run-config series declaration.

    ``history_depth`` is checked here but not returned; ``series_history_depth`` reads it.
    """
    keys = set(descriptor)
    if not _REQUIRED_KEYS <= keys or not keys <= _REQUIRED_KEYS | _OPTIONAL_KEYS:
        raise ValueError(
            "series descriptor must contain exactly name, params, and optional timeframe"
            " and history_depth"
        )
    name = descriptor["name"]
    params = descriptor["params"]
    timeframe = descriptor.get("timeframe", "strategy")
    if not isinstance(name, str) or not name:
        raise TypeError("series descriptor name must be a non-empty string")
    if not isinstance(params, Mapping) or any(not isinstance(key, str) for key in params):
        raise TypeError("series descriptor params must be a string-keyed mapping")
    if not isinstance(timeframe, str) or (
        timeframe != "strategy" and _TIMEFRAME_PATTERN.fullmatch(timeframe) is None
    ):
        raise ValueError(
            "series descriptor timeframe must be strategy or a positive "
            "minute, hour, or day interval"
        )
    if "history_depth" in descriptor:
        checked_history_depth(descriptor["history_depth"])
    return name, params, timeframe


def checked_history_depth(value: object) -> int:
    """Return a declared ``history_depth`` once it is an integer from 1 to the maximum."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError("series descriptor history_depth must be an integer")
    if not DEFAULT_SERIES_HISTORY_DEPTH <= value <= MAX_SERIES_HISTORY_DEPTH:
        raise ValueError(
            f"series descriptor history_depth must be between 1 and {MAX_SERIES_HISTORY_DEPTH}"
        )
    return value


def series_history_depth(descriptor: Mapping[str, object]) -> int:
    """Return how many values of the series the declaration asks for, 1 when unset."""
    series_descriptor_parts(descriptor)
    if "history_depth" not in descriptor:
        return DEFAULT_SERIES_HISTORY_DEPTH
    return checked_history_depth(descriptor["history_depth"])


def check_history_window_timeframe(
    name: str,
    depth: int,
    timeframe: str,
    execution_timeframe: str,
) -> None:
    """Refuse a window on a timeframe shorter than the run's.

    A window on a shorter timeframe would hold values from inside the deciding bar,
    which are not earlier bars. A depth of 1 reads no duration at all.
    """
    if depth == DEFAULT_SERIES_HISTORY_DEPTH:
        return
    if timeframe_duration(timeframe) < timeframe_duration(execution_timeframe):
        raise ValueError(
            f"series {name} on {timeframe} cannot declare history_depth {depth}: "
            f"a history window needs a timeframe at least as long as {execution_timeframe}"
        )


def resolve_series_timeframe(declared: str, execution: str) -> str:
    """Resolve a declaration to the concrete candle timeframe it names."""
    if _TIMEFRAME_PATTERN.fullmatch(execution) is None:
        raise ValueError("execution timeframe must be a positive minute, hour, or day interval")
    if declared == "strategy":
        return execution
    if declared == execution:
        raise ValueError("execution timeframe must be declared as 'strategy'")
    return declared


def series_key(spec: SeriesSpec, timeframe: str) -> str:
    """Return the stable key used in indicator snapshots and strategy inputs."""
    return series_key_of(spec.name, spec.params, timeframe)


def series_key_of(name: str, params: Mapping[str, object], timeframe: str) -> str:
    """Build the same key from a name and parameters alone.

    Evidence stores the declaration, not the spec, so a reader that reconstructs
    a key has no spec to pass. Both callers go through this one function so the
    rule cannot drift between writing a key and reading it back.
    """
    if _TIMEFRAME_PATTERN.fullmatch(timeframe) is None:
        raise ValueError("series key timeframe must be a positive minute, hour, or day interval")
    rendered = ",".join(f"{key}={_series_param(value)}" for key, value in sorted(params.items()))
    normalized = normalize_series_name(name)
    identity = normalized if not rendered else f"{normalized}:{rendered}"
    return f"{identity}@{timeframe}"


def _series_param(value: object) -> str:
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


__all__ = [
    "DEFAULT_SERIES_HISTORY_DEPTH",
    "MAX_SERIES_HISTORY_DEPTH",
    "SeriesHistoryWindows",
    "SeriesParam",
    "PairedSeriesState",
    "SeriesSpec",
    "SeriesState",
    "SeriesValue",
    "capture_series_value",
    "check_history_window_timeframe",
    "check_series_value",
    "checked_history_depth",
    "normalize_series_name",
    "resolve_series_timeframe",
    "seed_and_buffer",
    "series_descriptor_parts",
    "series_history_depth",
    "series_key",
    "series_key_of",
]
