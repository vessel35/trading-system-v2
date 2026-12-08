"""1-minute continuity check, timeframe aggregation and funding events (plan 6.1, 6.7, 8)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .config import FUNDING_MAX_OFFSET_MS, MINUTE_MS


class MinuteContiguityError(Exception):
    pass


class IncompleteBarError(Exception):
    pass


class FundingTimestampError(Exception):
    pass


class FundingDuplicateError(Exception):
    pass


class MissingMinuteError(Exception):
    pass


@dataclass(frozen=True)
class MinuteRow:
    open_ms: int
    open: float
    high: float
    low: float
    close: float
    volume: float | None = 0.0


@dataclass(frozen=True)
class Bar:
    open_ms: int
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(frozen=True)
class FundingEvent:
    symbol: str
    t_raw_ms: int
    t_set_ms: int
    rate_text: str
    rate: float
    price: float


def aggregate(rows: list[MinuteRow], start_ms: int, end_ms: int, tf_ms: int) -> list[Bar]:
    """Aggregate contiguous 1m rows into complete UTC-aligned bars; drop a trailing partial bar."""
    expected = range(start_ms, end_ms, MINUTE_MS)
    if len(rows) != len(expected):
        raise MinuteContiguityError(f"row count {len(rows)} != {len(expected)}")
    for r, t in zip(rows, expected, strict=True):
        if r.open_ms != t:
            raise MinuteContiguityError(f"expected {t} got {r.open_ms}")
    if start_ms % tf_ms != 0:
        raise IncompleteBarError(start_ms)
    per = tf_ms // MINUTE_MS
    out: list[Bar] = []
    for k in range(0, len(rows), per):
        g = rows[k : k + per]
        if len(g) < per:
            break
        out.append(
            Bar(
                g[0].open_ms,
                g[0].open,
                max(r.high for r in g),
                min(r.low for r in g),
                g[-1].close,
                sum(r.volume or 0.0 for r in g),
            )
        )
    return out


def funding_events(
    symbol: str, raw: list[tuple[int, str]], minute_open: Callable[[int], float]
) -> list[FundingEvent]:
    events: list[FundingEvent] = []
    for t_raw, rate_text in raw:
        t_set = t_raw // MINUTE_MS * MINUTE_MS
        if t_raw - t_set >= FUNDING_MAX_OFFSET_MS:
            raise FundingTimestampError(t_raw)
        if events and events[-1].t_set_ms == t_set:
            raise FundingDuplicateError(t_set)
        events.append(
            FundingEvent(symbol, t_raw, t_set, rate_text, float(rate_text), minute_open(t_set))
        )
    return events
