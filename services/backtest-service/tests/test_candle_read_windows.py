"""Verify that long 1m reads are split into windows of at most seven UTC dates.

Design: ``docs/design-issue-106-candle-read-lock-limit.md`` sections 3.3, 3.5, and 8.1.
No test here connects to PostgreSQL: an in-memory minute table answers every statement and
records it. New names are reached as module attributes inside the tests, and every expected
window is written out as a literal datetime, so the file is collected on the previous
revision and each test fails there at the assertion its design row names.
"""

from __future__ import annotations

import logging
import operator
import re
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from backtest_service.adapters import data_feed
from backtest_service.adapters.data_feed import BacktestDataFeed
from core_lib.candles import resample_confirmed_ohlcv
from core_lib.types import Candle

_SYMBOL = "BTCUSDT"
_EXCHANGE = "binance"
_CHUNKS = "timescaledb_information.chunks"
_MINUTE = timedelta(minutes=1)
_WEEK = timedelta(days=7)

_W20_FIRST = datetime(2026, 1, 1, tzinfo=UTC)
_L = datetime(2026, 1, 1, 5, 30, tzinfo=UTC)
_U = datetime(2026, 1, 21, tzinfo=UTC)
_W20 = (
    (datetime(2026, 1, 1, 5, 30, tzinfo=UTC), datetime(2026, 1, 8, tzinfo=UTC)),
    (datetime(2026, 1, 8, tzinfo=UTC), datetime(2026, 1, 15, tzinfo=UTC)),
    (datetime(2026, 1, 15, tzinfo=UTC), datetime(2026, 1, 21, tzinfo=UTC)),
)
_W20_ALL = (
    (datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 1, 8, tzinfo=UTC)),
    (datetime(2026, 1, 8, tzinfo=UTC), datetime(2026, 1, 15, tzinfo=UTC)),
    (datetime(2026, 1, 15, tzinfo=UTC), datetime(2026, 1, 21, tzinfo=UTC)),
)

_Row = tuple[object, ...]


class _Result:
    def __init__(self, rows: Sequence[Sequence[object]]) -> None:
        self._rows = list(rows)

    def fetchall(self) -> list[Sequence[object]]:
        return list(self._rows)

    def fetchone(self) -> Sequence[object] | None:
        return self._rows[0] if self._rows else None


_TIME_PREDICATE = re.compile(r"\btime\s*(>=|<=|>|<)\s*%s")
_ORDER_BY_TIME = re.compile(r"\bORDER\s+BY\s+time\s*$")
_COMPARE: dict[str, Callable[[datetime, datetime], bool]] = {
    ">=": operator.ge,
    ">": operator.gt,
    "<=": operator.le,
    "<": operator.lt,
}
_Predicate = tuple[str, datetime]


class MinuteTable:
    """Answer the feed's statements from in-memory 1m rows and record each one.

    The chunk-list query returns the UTC midnight of the first row's date. A 1m statement
    is answered from its own SQL text: each ``time <op> %s`` predicate is applied with its
    parameter, in the order the predicates appear, and rows come back in time order only
    when the statement ends in ``ORDER BY time`` (otherwise newest first, an order the
    database may also choose). The bounded form ``time >= %s AND time < %s`` and the older
    unbounded form ``time < %s`` are both answered, so the same test also runs on the
    previous revision.
    """

    def __init__(
        self,
        rows: Sequence[_Row],
        *,
        chunk_rows: Sequence[Sequence[object]] | None = None,
    ) -> None:
        self.rows = sorted(rows, key=_row_time)
        self.calls: list[tuple[str, tuple[object, ...]]] = []
        self._chunk_rows = chunk_rows

    def execute(self, query: str, params: tuple[object, ...]) -> _Result:
        self.calls.append((query, params))
        if _CHUNKS in query:
            return _Result(self._chunks())
        if "public.ohlcv_futures" not in query:
            raise AssertionError(f"unexpected statement: {query}")
        operators = _TIME_PREDICATE.findall(query)
        if len(operators) != len(params) - 2:
            raise AssertionError(f"{len(operators)} time predicates for {len(params)} params")
        predicates = tuple(zip(operators, map(_param_time, params[2:]), strict=True))
        if params[0] != _SYMBOL:
            rows: list[Sequence[object]] = []
        elif len(predicates) == 2:
            rows = self._bounded(predicates)
        else:
            rows = self._unbounded(predicates)
        if _ORDER_BY_TIME.search(query.strip()) is None:
            rows = rows[::-1]
        return _Result(rows)

    def _chunks(self) -> list[Sequence[object]]:
        if self._chunk_rows is not None:
            return list(self._chunk_rows)
        if not self.rows:
            return [(None,)]
        first = _row_time(self.rows[0])
        return [(datetime(first.year, first.month, first.day, tzinfo=UTC),)]

    def _matching(self, predicates: Sequence[_Predicate]) -> list[Sequence[object]]:
        return [
            row
            for row in self.rows
            if all(_COMPARE[op](_row_time(row), value) for op, value in predicates)
        ]

    def _bounded(self, predicates: Sequence[_Predicate]) -> list[Sequence[object]]:
        return self._matching(predicates)

    def _unbounded(self, predicates: Sequence[_Predicate]) -> list[Sequence[object]]:
        return self._matching(predicates)


class BoundedOnlyTable(MinuteTable):
    """Refuse the unbounded statement, so a bounded read cannot fall back to it."""

    def _unbounded(self, predicates: Sequence[_Predicate]) -> list[Sequence[object]]:
        raise AssertionError(f"unbounded statement issued with {predicates!r}")


class ClosedRangeTable(MinuteTable):
    """Return both end minutes of every statement, repeating each cut minute twice."""

    def _bounded(self, predicates: Sequence[_Predicate]) -> list[Sequence[object]]:
        lower, upper = (value for _, value in predicates)
        return [row for row in self.rows if lower <= _row_time(row) <= upper]


class _WindowReadError(RuntimeError):
    """The failure one window statement raises once."""


class FailingTable(MinuteTable):
    """Raise once, on the second bounded 1m statement received."""

    def __init__(self, rows: Sequence[_Row]) -> None:
        super().__init__(rows)
        self._windows_seen = 0
        self.failed = False

    def _bounded(self, predicates: Sequence[_Predicate]) -> list[Sequence[object]]:
        self._windows_seen += 1
        if self._windows_seen == 2 and not self.failed:
            self.failed = True
            raise _WindowReadError("window read failed")
        return super()._bounded(predicates)


class MalformedTable(MinuteTable):
    """Return one minute as a seven-column row."""

    def __init__(self, rows: Sequence[_Row], *, malformed_at: datetime) -> None:
        super().__init__(rows)
        self._malformed_at = malformed_at

    def _bounded(self, predicates: Sequence[_Predicate]) -> list[Sequence[object]]:
        return [
            row[:7] if _row_time(row) == self._malformed_at else row
            for row in super()._bounded(predicates)
        ]


def _row_time(row: Sequence[object]) -> datetime:
    value = row[0]
    assert isinstance(value, datetime)
    return value


def _param_time(value: object) -> datetime:
    assert isinstance(value, datetime)
    return value


def _minute_row(at: datetime, index: int) -> _Row:
    price = Decimal(100) + Decimal(index % 97) / Decimal(10)
    return (at, price, price + 2, price - 1, price + 1, Decimal("1"), Decimal("10"), 2)


def _w20_rows(*, without: frozenset[datetime] = frozenset()) -> list[_Row]:
    rows: list[_Row] = []
    at = _W20_FIRST
    index = 0
    while at < _U:
        if at not in without:
            rows.append(_minute_row(at, index))
        at += _MINUTE
        index += 1
    return rows


def _windows(calls: Sequence[tuple[str, tuple[object, ...]]]) -> tuple[tuple[object, ...], ...]:
    """Collect the bounds of every bounded 1m statement, as a tuple like the expectations."""
    return tuple(
        params[2:]
        for query, params in calls
        if "public.ohlcv_futures" in query and len(params) == 4
    )


def _statement_marks(calls: Sequence[tuple[str, tuple[object, ...]]]) -> tuple[object, ...]:
    """Name each statement by its parameters, and the chunk-list query by a marker."""
    marks: list[object] = []
    for query, params in calls:
        if _CHUNKS in query:
            assert params == ()
            marks.append("chunks")
        else:
            marks.append(params)
    return tuple(marks)


def _rows_between(rows: Sequence[_Row], lower: datetime, upper: datetime) -> list[_Row]:
    return [row for row in rows if lower <= _row_time(row) < upper]


def _expected_source(rows: Sequence[_Row]) -> tuple[Candle, ...]:
    """Build the 1m Candle each stub row becomes, written out by hand."""
    expected: list[Candle] = []
    for row in rows:
        opened = _row_time(row)
        open_, high, low, close, volume, quote_volume = (
            row[1],
            row[2],
            row[3],
            row[4],
            row[5],
            row[6],
        )
        trade_count = row[7]
        assert isinstance(open_, Decimal) and isinstance(high, Decimal)
        assert isinstance(low, Decimal) and isinstance(close, Decimal)
        assert isinstance(volume, Decimal) and isinstance(quote_volume, Decimal)
        assert isinstance(trade_count, int)
        expected.append(
            Candle(
                symbol=_SYMBOL,
                exchange=_EXCHANGE,
                timeframe="1m",
                open_time=opened,
                close_time=opened + _MINUTE,
                open=float(open_),
                high=float(high),
                low=float(low),
                close=float(close),
                volume=float(volume),
                quote_volume=float(quote_volume),
                trade_count=trade_count,
            )
        )
    return tuple(expected)


def _exact(message: str) -> str:
    return rf"^{re.escape(message)}$"


_LOWER_TIMES = ((0, 0), (0, 1), (12, 0), (23, 59))
_LENGTHS = (
    _MINUTE,
    timedelta(days=1),
    _WEEK - _MINUTE,
    _WEEK,
    _WEEK + _MINUTE,
    timedelta(days=20),
    timedelta(days=1982),
)
_COMBINATIONS = [
    (datetime(2026, 1, 1, hour, minute, tzinfo=UTC), length)
    for hour, minute in _LOWER_TIMES
    for length in _LENGTHS
]


@pytest.mark.parametrize(("lower", "length"), _COMBINATIONS)
def test_read_windows_cover_the_range_without_gap_or_overlap(
    lower: datetime, length: timedelta
) -> None:
    upper = lower + length

    windows = data_feed.read_windows(lower, upper)

    assert windows[0][0] == lower
    assert windows[-1][1] == upper
    for (_, end), (start, _) in zip(windows, windows[1:], strict=False):
        assert end == start
    assert all(start < end for start, end in windows)


@pytest.mark.parametrize(("lower", "length"), _COMBINATIONS)
def test_read_windows_touch_at_most_seven_utc_days_and_cut_at_midnight(
    lower: datetime, length: timedelta
) -> None:
    upper = lower + length
    first_midnight = lower.replace(hour=0, minute=0, second=0, microsecond=0)
    # ceil((upper - d0) / 7 days), counted here without read_windows: one window when
    # upper falls within seven days of d0, so Jan 1 00:01 to Jan 8 00:01 expects two.
    expected_count = -(-(upper - first_midnight) // _WEEK)
    assert expected_count >= 1

    windows = data_feed.read_windows(lower, upper)

    for start, end in windows:
        assert start.utcoffset() == end.utcoffset() == timedelta(0)
        touched = (end - timedelta(microseconds=1)).date() - start.date()
        assert touched.days + 1 <= 7
    for _, cut in windows[:-1]:
        assert (cut.hour, cut.minute, cut.second, cut.microsecond) == (0, 0, 0, 0)
    assert len(windows) == expected_count
    if expected_count == 1:
        assert windows == ((lower, upper),)


def test_read_windows_are_empty_for_an_empty_range_and_safe_near_the_maximum() -> None:
    moment = datetime(2026, 1, 1, 5, 30, tzinfo=UTC)
    assert data_feed.read_windows(moment, moment) == ()
    assert data_feed.read_windows(moment, moment - _MINUTE) == ()

    upper = datetime.max.replace(tzinfo=UTC)
    near = upper - timedelta(days=3)
    assert data_feed.read_windows(near, upper) == ((near, upper),)

    farther = upper - timedelta(days=30)
    windows = data_feed.read_windows(farther, upper)
    assert len(windows) == 5
    assert windows[-1][1] == upper


def test_read_windows_cut_at_utc_midnight_for_other_offsets() -> None:
    seoul = timezone(timedelta(hours=9))
    lower = datetime(2026, 1, 1, 5, tzinfo=seoul)
    upper = lower + timedelta(days=20)

    windows = data_feed.read_windows(lower, upper)

    assert windows == (
        (datetime(2025, 12, 31, 20, tzinfo=UTC), datetime(2026, 1, 7, tzinfo=UTC)),
        (datetime(2026, 1, 7, tzinfo=UTC), datetime(2026, 1, 14, tzinfo=UTC)),
        (datetime(2026, 1, 14, tzinfo=UTC), datetime(2026, 1, 20, 20, tzinfo=UTC)),
    )
    naive = datetime(2026, 1, 1)
    with pytest.raises(ValueError, match=_exact("lower must be timezone-aware")):
        data_feed.read_windows(naive, upper)
    with pytest.raises(ValueError, match=_exact("upper must be timezone-aware")):
        data_feed.read_windows(lower, naive + timedelta(days=1))


def test_split_floored_read_equals_one_read(caplog: pytest.LogCaptureFixture) -> None:
    withheld = frozenset(
        {
            datetime(2026, 1, 7, 23, 59, tzinfo=UTC),
            datetime(2026, 1, 8, tzinfo=UTC),
            datetime(2026, 1, 15, tzinfo=UTC),
            datetime(2026, 1, 15, 0, 1, tzinfo=UTC),
        }
    )
    stored = _w20_rows(without=withheld)
    table = BoundedOnlyTable(stored)
    feed = BacktestDataFeed(table, exchange=_EXCHANGE)
    rows = _rows_between(stored, _L, _U)
    expected = {
        timeframe: resample_confirmed_ohlcv(
            rows, symbol=_SYMBOL, exchange=_EXCHANGE, timeframe=timeframe, boundary=_U
        )
        for timeframe in ("1m", "4h")
    }

    feed.limit_history(_L)
    with caplog.at_level(logging.WARNING, logger=data_feed.__name__):
        minutes = feed.candles(_SYMBOL, "1m", _U)
        hours = feed.candles(_SYMBOL, "4h", _U)

    assert minutes == list(expected["1m"].candles)
    assert hours == list(expected["4h"].candles)
    assert feed._source_cache[(_SYMBOL, _U, _L)] == tuple(rows)
    assert feed.dropped_bucket_count == sum(
        resampled.dropped_bucket_count for resampled in expected.values()
    )
    assert [message for message in caplog.messages if message.startswith("discarded")] == [
        f"discarded {resampled.dropped_bucket_count} incomplete OHLCV bucket(s) for "
        f"{_SYMBOL} {timeframe} through {_U.isoformat()}"
        for timeframe, resampled in expected.items()
        if resampled.dropped_bucket_count
    ]
    assert _windows(table.calls) == _W20


def test_unbounded_read_starts_at_the_earliest_chunk() -> None:
    stored = _w20_rows()
    table = MinuteTable(stored)
    feed = BacktestDataFeed(table, exchange=_EXCHANGE)
    expected = resample_confirmed_ohlcv(
        [row for row in stored if _row_time(row) < _U],
        symbol=_SYMBOL,
        exchange=_EXCHANGE,
        timeframe="4h",
        boundary=_U,
    )

    candles = feed.candles(_SYMBOL, "4h", _U)

    assert candles == list(expected.candles)
    first_query, first_params = table.calls[0]
    assert _CHUNKS in first_query
    assert first_params == ()
    assert _windows(table.calls[1:]) == _W20_ALL


@pytest.mark.parametrize("chunk_rows", [[(None,)], []], ids=["null-start", "no-row"])
def test_unbounded_read_without_chunks_returns_nothing(
    chunk_rows: list[Sequence[object]],
) -> None:
    table = MinuteTable([], chunk_rows=chunk_rows)
    feed = BacktestDataFeed(table, exchange=_EXCHANGE)

    assert feed.candles(_SYMBOL, "4h", _U) == []
    assert _statement_marks(table.calls) == ("chunks",)


def test_earliest_stored_rejects_a_non_datetime() -> None:
    table = MinuteTable(_w20_rows(), chunk_rows=[("x",)])
    feed = BacktestDataFeed(table, exchange=_EXCHANGE)

    with pytest.raises(
        TypeError,
        match=_exact("timescaledb_information.chunks.range_start must be datetime"),
    ):
        feed.candles(_SYMBOL, "4h", _U)


def test_split_source_candles_equal_one_read() -> None:
    stored = _w20_rows()
    table = MinuteTable(stored)
    feed = BacktestDataFeed(table, exchange=_EXCHANGE)

    source = feed.source_candles(_SYMBOL, _L, _U)

    assert source == _expected_source(_rows_between(stored, _L, _U))
    assert _windows(table.calls) == _W20


def test_source_candles_reject_a_minute_repeated_across_windows() -> None:
    feed = BacktestDataFeed(ClosedRangeTable(_w20_rows()), exchange=_EXCHANGE)

    with pytest.raises(
        ValueError, match=_exact("1m origin timestamps must be strictly increasing")
    ):
        feed.source_candles(_SYMBOL, _L, _U)


def test_cached_series_issue_no_statement_and_a_new_floor_reads_again() -> None:
    table = MinuteTable(_w20_rows())
    feed = BacktestDataFeed(table, exchange=_EXCHANGE)

    feed.limit_history(_L)
    first = feed.candles(_SYMBOL, "4h", _U)
    issued = len(table.calls)
    assert issued > 0

    assert feed.candles(_SYMBOL, "4h", _U) == first
    feed.candles(_SYMBOL, "1h", _U)
    assert len(table.calls) == issued

    feed.limit_history(_L + timedelta(days=1))
    feed.candles(_SYMBOL, "4h", _U)
    assert len(table.calls) > issued


def test_a_failed_window_caches_nothing_and_a_retry_reads_every_window() -> None:
    stored = _w20_rows()
    rows = _rows_between(stored, _L, _U)
    expected_hours = resample_confirmed_ohlcv(
        rows, symbol=_SYMBOL, exchange=_EXCHANGE, timeframe="4h", boundary=_U
    )

    table = FailingTable(stored)
    feed = BacktestDataFeed(table, exchange=_EXCHANGE)
    feed.limit_history(_L)
    with pytest.raises(_WindowReadError, match=_exact("window read failed")):
        feed.candles(_SYMBOL, "4h", _U)
    retried_from = len(table.calls)
    hours = feed.candles(_SYMBOL, "4h", _U)
    assert _windows(table.calls[retried_from:]) == _W20
    assert hours == list(expected_hours.candles)

    origin_table = FailingTable(stored)
    origin_feed = BacktestDataFeed(origin_table, exchange=_EXCHANGE)
    with pytest.raises(_WindowReadError, match=_exact("window read failed")):
        origin_feed.source_candles(_SYMBOL, _L, _U)
    retried_from = len(origin_table.calls)
    source = origin_feed.source_candles(_SYMBOL, _L, _U)
    assert _windows(origin_table.calls[retried_from:]) == _W20
    assert source == _expected_source(rows)


def test_source_candles_reject_a_non_positive_range_without_a_statement() -> None:
    table = MinuteTable(_w20_rows())
    feed = BacktestDataFeed(table, exchange=_EXCHANGE)

    with pytest.raises(ValueError, match=_exact("source validation range must be positive")):
        feed.source_candles(_SYMBOL, _L, _L)
    with pytest.raises(ValueError, match=_exact("source validation range must be positive")):
        feed.source_candles(_SYMBOL, _U, _L)
    assert table.calls == []


def test_source_candles_reject_an_invalid_row_from_a_later_window() -> None:
    table = MalformedTable(_w20_rows(), malformed_at=datetime(2026, 1, 10, 12, tzinfo=UTC))
    feed = BacktestDataFeed(table, exchange=_EXCHANGE)

    with pytest.raises(
        TypeError, match=_exact("ohlcv_futures source value query returned invalid rows")
    ):
        feed.source_candles(_SYMBOL, _L, _U)
