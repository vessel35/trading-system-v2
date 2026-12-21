"""Hold the earlier values of a series that a strategy declared with ``history_depth``.

A strategy stays stateless: it does not keep earlier series values itself. When a
declaration sets ``history_depth`` D above 1, the platform keeps that series' last D
values, each the value the series produced when its own bar closed, and passes them as
one tuple ending at the deciding bar. Both services call the functions here so a
backtest and a signal session split the preload, keep the window, and accept values by
one rule.
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime

from core_lib.types import Candle

from .contracts import SeriesState, SeriesValue


def capture_series_value(value: SeriesValue) -> SeriesValue:
    """Return a value a later ``update`` cannot change: a dictionary is copied.

    A state may return the same dictionary from every ``update``. A window keeps a value
    for D bars and Evidence records it after later updates, so both keep this copy.
    """
    return dict(value) if isinstance(value, Mapping) else value


def seed_and_buffer(
    state: SeriesState,
    candles: Sequence[Candle],
    updates: int,
    check: Callable[[SeriesValue], None],
    *,
    windowed: bool,
) -> list[tuple[Candle, SeriesValue]]:
    """Seed from the first ``len(candles) - updates`` candles, then update through the rest.

    With ``updates`` 0 the state is seeded from the very sequence passed in and
    ``warmed_up`` is read once, which is the call a series without a window has always
    received. Otherwise each update is checked and followed by one ``warmed_up`` read,
    and the candles and values of those updates are returned in time order.

    ``windowed`` says whether the series keeps a window (``history_depth`` 2 or more).
    Only then is each value passed through ``capture_series_value``, because the window
    keeps it across later updates. A series without a window gets the very object its
    state returned, as it always has.
    """
    if updates < 0 or updates > len(candles):
        raise ValueError("preload updates must fit inside the preload")
    state.seed(candles if updates == 0 else candles[: len(candles) - updates])
    buffered: list[tuple[Candle, SeriesValue]] = []
    for candle in candles[len(candles) - updates :]:
        value = state.update(candle)
        check(value)
        if not state.warmed_up:
            raise ValueError("indicator state did not warm up after required preload")
        buffered.append((candle, capture_series_value(value) if windowed else value))
    if updates == 0 and not state.warmed_up:
        raise ValueError("indicator state did not warm up after required preload")
    return buffered


def check_series_value(
    value: object,
    identifier: str,
    undefined_outputs: tuple[str, ...] = (),
) -> None:
    """Reject a non-finite series value the standard does not leave undefined.

    Most outputs must be finite once warm-up is over; a NaN there means a calculation
    went wrong and the run should stop rather than trade on it. A few outputs are
    undefined by the standard itself for degenerate windows (Bollinger %B when the band
    collapses), and the registry names those. Forcing a number into them would put an
    invented value where the standard refuses to define one, so they pass as NaN.
    """
    named = value.items() if isinstance(value, Mapping) else ((None, value),)
    for key, item in named:
        if isinstance(item, bool) or not isinstance(item, float | int):
            raise ValueError(f"indicator {identifier} emitted a non-numeric value")
        if math.isfinite(float(item)):
            continue
        if key is not None and key in undefined_outputs:
            continue
        raise ValueError(f"indicator {identifier} emitted a non-finite value")


class SeriesHistoryWindows:
    """Keep the last D values of every series key declared with a depth above 1."""

    def __init__(self, depths: Mapping[str, int]) -> None:
        self._depths = {key: depth for key, depth in depths.items() if depth > 1}
        self._windows: dict[str, deque[tuple[datetime, SeriesValue]]] = {
            key: deque(maxlen=depth) for key, depth in self._depths.items()
        }

    @property
    def has_windows(self) -> bool:
        """Return whether any key keeps earlier values."""
        return bool(self._windows)

    def __contains__(self, key: object) -> bool:
        return key in self._windows

    def depth(self, key: str) -> int:
        """Return the number of values the key passes, 1 for a key without a window."""
        return self._depths.get(key, 1)

    def append(self, key: str, source_close: datetime, value: SeriesValue) -> None:
        """Add the value a source bar produced; a key without a window ignores it.

        The caller passes a value from ``capture_series_value`` and keeps that same object
        as the key's current value, which ``strategy_indicators`` checks by identity.
        """
        window = self._windows.get(key)
        if window is None:
            return
        if window and source_close <= window[-1][0]:
            raise RuntimeError(
                f"series history window for {key} received a bar that does not follow its last bar"
            )
        window.append((source_close, value))

    def extend(self, key: str, items: Sequence[tuple[datetime, SeriesValue]]) -> None:
        """Append several source bars in time order."""
        for source_close, value in items:
            self.append(key, source_close, value)

    def strategy_indicators(self, current: Mapping[str, object]) -> dict[str, object]:
        """Return the strategy's ``indicators`` input: windows as tuples, others unchanged.

        Without a window this is ``dict(current)``. A window must be full and end at the
        very object the key holds now, or the strategy is not called.
        """
        result = dict(current)
        for key, window in self._windows.items():
            if (
                len(window) != self._depths[key]
                or key not in current
                or window[-1][1] is not current[key]
            ):
                raise RuntimeError(
                    f"series history window for {key} is out of step with its current value"
                )
            result[key] = tuple(
                dict(value) if isinstance(value, Mapping) else value for _, value in window
            )
        return result
