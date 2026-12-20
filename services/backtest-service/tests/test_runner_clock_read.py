"""Verify that the runner builds the clock from config.start and releases the bound after.

Design: ``docs/design-issue-106-candle-read-lock-limit.md`` sections 3.1, 3.2, 3.4, and 8.1.
No test here connects to PostgreSQL: an in-memory minute table stands in for crypto_data and
records every statement. New names are reached as module attributes inside the tests and
expected statements are written out as literal datetimes, so the file is collected on the
previous revision and each test fails there at the assertion its design row names.
"""

from __future__ import annotations

import contextlib
import functools
import hashlib
import re
import sqlite3
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import ClassVar, cast

import backtest_service.adapters.evidence_sink as evidence_sink_module
import backtest_service.engine.engine as engine_module
import pytest
from backtest_service import runner
from backtest_service.adapters.broker import BacktestBroker
from backtest_service.adapters.catalog_store import BacktestCatalogStore
from backtest_service.adapters.clock import BacktestClock
from backtest_service.adapters.cost_model import BacktestCostModel
from backtest_service.adapters.data_feed import BacktestDataFeed
from backtest_service.adapters.evidence_schema import canonical_json
from backtest_service.adapters.evidence_sink import BacktestEvidenceSink
from backtest_service.adapters.ohlcv_gaps import decode_ohlcv_gap_contract
from backtest_service.config import RunConfig
from backtest_service.diagnostics.synthetic_dry_run import (
    BASE,
    MemoryCatalog,
    manager,
    minute_candles,
    run_config,
    synthetic_hourly_candles,
)
from backtest_service.engine import Engine, RunResult
from backtest_service.harness import Harness
from core_lib.indicators import DEFAULT_REGISTRY, IndicatorRegistry, IndicatorSpec
from core_lib.ports import CatalogStore, DataFeed, StrategyRegistry
from core_lib.strategy import (
    AdapterClass,
    AdapterManager,
    InProcessStrategyRegistry,
    ParameterSchema,
    ResolvedConfig,
    StrategyMetadata,
    StrategyProfile,
)
from core_lib.types import Candle, MarketType, Position, TradingSignal
from trading_plugins import registered_money_management

_SYMBOL = "BTCUSDT"
_REFERENCE = "ETHUSDT"
_EXCHANGE = "binance"
_CHUNKS = "timescaledb_information.chunks"
_MINUTE = timedelta(minutes=1)
_STRATEGY = "vessel-reference"
_MANUAL: Mapping[str, object] = {"mode": "manual"}
# vessel-reference resolves a 21-bar 1h warm-up on the synthetic path, so the Engine sets
# its floor 4 x 21 hours before config.start; R10 confirms it on the recorded statements.
_ENGINE_FLOOR_SPAN = timedelta(hours=84)
_SYNTHETIC_END = datetime(2026, 1, 11, 1, tzinfo=UTC)

_Row = tuple[object, ...]
_Calls = list[tuple[str, tuple[object, ...]]]


def _utc(year: int, month: int, day: int, hour: int = 0) -> datetime:
    return datetime(year, month, day, hour, tzinfo=UTC)


class _Result:
    def __init__(self, rows: Sequence[Sequence[object]]) -> None:
        self._rows = list(rows)

    def fetchall(self) -> list[Sequence[object]]:
        return list(self._rows)

    def fetchone(self) -> Sequence[object] | None:
        return self._rows[0] if self._rows else None


class MinuteTable:
    """Answer crypto_data statements from in-memory 1m rows and record each one.

    The chunk-list query returns the UTC midnight of the first row's date, a bounded 1m
    statement the rows with ``start <= time < end``, the older unbounded form the rows with
    ``time < end``, funding nothing, and mark price the last close at or before ``at``.
    """

    def __init__(self, rows: Mapping[str, Sequence[_Row]]) -> None:
        self.rows = {symbol: sorted(values, key=_row_time) for symbol, values in rows.items()}
        self.calls: _Calls = []

    def execute(self, query: str, params: tuple[object, ...]) -> _Result:
        self.calls.append((query, params))
        if _CHUNKS in query:
            starts = [_row_time(values[0]) for values in self.rows.values() if values]
            if not starts:
                return _Result([(None,)])
            first = min(starts)
            return _Result([(datetime(first.year, first.month, first.day, tzinfo=UTC),)])
        symbol = params[0]
        assert isinstance(symbol, str)
        stored = self.rows.get(symbol, ())
        if "public.funding_rates" in query:
            if "mark_price" not in query:
                return _Result([])
            at = _param_time(params[2])
            closed = [row for row in stored if _row_time(row) <= at]
            return _Result([(at, closed[-1][4])] if closed else [])
        if "public.ohlcv_futures" not in query:
            raise AssertionError(f"unexpected statement: {query}")
        if len(params) == 4:
            lower, upper = _param_time(params[2]), _param_time(params[3])
            return _Result([row for row in stored if lower <= _row_time(row) < upper])
        upper = _param_time(params[2])
        return _Result([row for row in stored if _row_time(row) < upper])


class _CountingCatalog(MemoryCatalog):
    """Count the catalog calls Engine.run makes before and after it loads histories."""

    def __init__(self) -> None:
        super().__init__()
        self.reconciled = 0
        self.registered = 0

    def reconcile_orphaned(self) -> int:
        self.reconciled += 1
        return super().reconcile_orphaned()

    def register(self, run: object) -> str:
        self.registered += 1
        return super().register(run)


class _UnboundedFeed:
    """Record the candle reads the clock read makes, and answer them in order."""

    def __init__(self, replies: Sequence[list[Candle] | Exception]) -> None:
        self._replies = list(replies)
        self.calls: list[tuple[object, ...]] = []

    def candles(self, symbol: str, tf: str, up_to: datetime) -> list[Candle]:
        self.calls.append(("candles", symbol, tf, up_to))
        reply = self._replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def funding(self, symbol: str, at: datetime) -> Decimal:
        raise AssertionError("the clock read never asks for funding")

    def mark_price(self, symbol: str, at: datetime) -> Decimal:
        raise AssertionError("the clock read never asks for a mark price")


class _BoundedFeed(_UnboundedFeed):
    """Also record the floor calls; it does not inherit the new Protocol."""

    def limit_history(self, floor: datetime | None) -> None:
        self.calls.append(("limit_history", floor))


class _ConnectionSpy:
    """Stand in for a psycopg connection, which starts with a prepare threshold of five."""

    def __init__(self, kwargs: Mapping[str, object]) -> None:
        self.kwargs = dict(kwargs)
        self.prepare_threshold: int | None = 5


def _row_time(row: Sequence[object]) -> datetime:
    value = row[0]
    assert isinstance(value, datetime)
    return value


def _param_time(value: object) -> datetime:
    assert isinstance(value, datetime)
    return value


def _decimal(value: float) -> Decimal:
    return Decimal(str(value))


def _candle_row(candle: Candle, *, volume: Decimal | None = None) -> _Row:
    return (
        candle.open_time,
        _decimal(candle.open),
        _decimal(candle.high),
        _decimal(candle.low),
        _decimal(candle.close),
        _decimal(candle.volume) if volume is None else volume,
        None,
        None,
    )


@functools.cache
def _synthetic_rows() -> tuple[_Row, ...]:
    """The synthetic dry-run path as 1m rows, 2025-12-18 17:00 to 2026-01-11 01:00 UTC."""
    return tuple(_candle_row(candle) for candle in minute_candles(synthetic_hourly_candles()))


def _null_volume_row(at: datetime) -> _Row:
    return (at, Decimal("100"), Decimal("101"), Decimal("99"), Decimal("100"), None, None, None)


def _table(rows: Sequence[_Row] | None = None) -> MinuteTable:
    return MinuteTable({_SYMBOL: list(_synthetic_rows() if rows is None else rows)})


def _config(**update: object) -> RunConfig:
    base = run_config(_STRATEGY, _MANUAL, run_name="clock-read")
    return RunConfig.model_validate({**base.model_dump(), **update})


def _manager_factory(
    strategies: Mapping[str, AdapterClass] | None = None,
) -> Callable[[object], AdapterManager]:
    return lambda _: manager(strategies)


def _runner_engine(
    config: RunConfig,
    table: MinuteTable,
    root: Path,
    *,
    catalog: CatalogStore | None = None,
    manager_factory: Callable[[object], AdapterManager] | None = None,
    feed_decorator: Callable[[DataFeed], DataFeed] | None = None,
) -> Engine:
    return runner._engine(
        config,
        {},
        evidence=BacktestEvidenceSink(root),
        crypto_connection=table,
        signal_connection=table,
        catalog=cast(BacktestCatalogStore, MemoryCatalog() if catalog is None else catalog),
        manager_factory=_manager_factory() if manager_factory is None else manager_factory,
        feed_decorator=feed_decorator,
    )


def _reference_engine(
    config: RunConfig,
    table: MinuteTable,
    root: Path,
    *,
    manager_factory: Callable[[object], AdapterManager] | None = None,
    feed_decorator: Callable[[DataFeed], DataFeed] | None = None,
) -> Engine:
    """Build an Engine on a clock read without any floor, as the runner did before."""
    feed: DataFeed = BacktestDataFeed(table, exchange=config.exchange)
    if feed_decorator is not None:
        feed = feed_decorator(feed)
    history = feed.candles(config.symbol, config.timeframe, config.end)
    costs = BacktestCostModel(config.cost_values, market_type=MarketType(config.market_type))
    factory = _manager_factory() if manager_factory is None else manager_factory
    return Engine(
        feed,
        BacktestBroker(costs),
        BacktestClock.from_candles(history),
        costs,
        BacktestEvidenceSink(root),
        MemoryCatalog(),
        factory(table),
        prereg={},
    )


def _schedule(engine: Engine) -> tuple[datetime, ...]:
    return cast(BacktestClock, engine.clock)._schedule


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


def _minute_statements(
    calls: Sequence[tuple[str, tuple[object, ...]]],
) -> list[tuple[object, ...]]:
    return [params for query, params in calls if "public.ohlcv_futures" in query]


def _evaluation(feed: BacktestDataFeed, config: RunConfig) -> list[Candle]:
    return [
        candle
        for candle in feed.candles(config.symbol, config.timeframe, config.end)
        if candle.open_time >= config.start and candle.close_time <= config.end
    ]


def _exact(message: str) -> str:
    return rf"^{re.escape(message)}$"


def _one_hour(start: datetime) -> frozenset[datetime]:
    return frozenset(start + offset * _MINUTE for offset in range(60))


def test_clock_history_reads_from_start_then_releases() -> None:
    config = _config(timeframe="4h", start=_utc(2025, 1, 1), end=_utc(2025, 2, 1))
    candles = [_hour_candle(_utc(2025, 1, 1), hours=4)]
    feed = _BoundedFeed([candles])

    history = runner._clock_history(cast(DataFeed, feed), config)

    assert history == candles
    assert feed.calls == [
        ("limit_history", config.start),
        ("candles", config.symbol, "4h", config.end),
        ("limit_history", None),
    ]


def test_clock_history_releases_the_floor_when_the_read_fails() -> None:
    config = _config()
    failure = RuntimeError("read failed")
    feed = _BoundedFeed([failure])

    with pytest.raises(RuntimeError, match=_exact("read failed")) as raised:
        runner._clock_history(cast(DataFeed, feed), config)

    assert raised.value is failure
    assert feed.calls == [
        ("limit_history", config.start),
        ("candles", config.symbol, config.timeframe, config.end),
        ("limit_history", None),
    ]


def test_clock_history_reads_without_a_floor_when_the_period_has_no_candle() -> None:
    config = _config()
    older = [_hour_candle(BASE - timedelta(hours=1), hours=1)]
    feed = _BoundedFeed([[], older])

    assert runner._clock_history(cast(DataFeed, feed), config) == older
    assert feed.calls == [
        ("limit_history", config.start),
        ("candles", config.symbol, config.timeframe, config.end),
        ("limit_history", None),
        ("candles", config.symbol, config.timeframe, config.end),
    ]

    empty = _BoundedFeed([[], []])
    assert runner._clock_history(cast(DataFeed, empty), config) == []


def test_clock_history_reads_once_without_a_floor_for_an_unbounded_feed() -> None:
    config = _config()
    candles = [_hour_candle(BASE, hours=1)]
    feed = _UnboundedFeed([candles])

    assert runner._clock_history(cast(DataFeed, feed), config) == candles
    assert feed.calls == [("candles", config.symbol, config.timeframe, config.end)]


def _hour_candle(opened: datetime, *, hours: int) -> Candle:
    return Candle(
        symbol=_SYMBOL,
        exchange=_EXCHANGE,
        timeframe=f"{hours}h",
        open_time=opened,
        close_time=opened + timedelta(hours=hours),
        open=100.0,
        high=101.0,
        low=99.0,
        close=100.0,
        volume=1.0,
        quote_volume=None,
        trade_count=None,
    )


_FIRST_HOUR = _one_hour(BASE)
_CLOCK_CASES = {
    "on-the-hour": (BASE, None, frozenset[datetime]()),
    "off-the-hour": (BASE + timedelta(minutes=30), None, frozenset[datetime]()),
    "first-bar-missing": (BASE, None, _FIRST_HOUR),
    "harness-sub-period": (BASE, BASE + timedelta(hours=120), frozenset[datetime]()),
}


@pytest.mark.parametrize("case", list(_CLOCK_CASES))
def test_engine_clock_contains_every_evaluation_instant(case: str, tmp_path: Path) -> None:
    start, run_start, withheld = _CLOCK_CASES[case]
    rows = [row for row in _synthetic_rows() if _row_time(row) not in withheld]
    config = _config(start=start)
    run = config if run_start is None else _config(start=run_start)
    table = _table(rows)

    engine = runner._engine(
        config,
        {},
        evidence=BacktestEvidenceSink(tmp_path),
        crypto_connection=table,
        signal_connection=table,
        catalog=cast(BacktestCatalogStore, MemoryCatalog()),
        manager_factory=lambda _: manager(),
    )
    issued = len(table.calls)

    # (b) The bound the clock read set is released before the Engine sets its own.
    assert cast(BacktestDataFeed, engine.feed)._history_floor is None
    # (c) Every evaluation instant, under the Engine's floor and under none, is scheduled.
    schedule = _schedule(engine)
    for floor in (run.start - _ENGINE_FLOOR_SPAN, None):
        probe = BacktestDataFeed(_table(rows), exchange=_EXCHANGE)
        probe.limit_history(floor)
        evaluation = _evaluation(probe, run)
        assert evaluation
        instants = {at for candle in evaluation for at in (candle.open_time, candle.close_time)}
        assert instants <= set(schedule)
        assert schedule[0] <= evaluation[0].open_time
    # (a) The clock read is bounded below by config.start.
    clock_read = table.calls[:issued]
    assert all(len(params) != 3 for _, params in clock_read)
    assert _minute_statements(clock_read)[0][2] == config.start


def test_read_only_connections_disable_prepared_statements(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    opened: list[_ConnectionSpy] = []

    def connect(**kwargs: object) -> _ConnectionSpy:
        spy = _ConnectionSpy(kwargs)
        opened.append(spy)
        return spy

    monkeypatch.setattr("backtest_service.runner.psycopg.connect", connect)
    env = {"PGHOST": "localhost", "PGPORT": "5432", "PGUSER": "reader", "PGPASSWORD": "secret"}

    with pytest.raises(ValueError, match=r"^env is missing PostgreSQL connection keys"):
        runner._connection({"PGHOST": "localhost"}, "crypto_data", read_only=True)
    with pytest.raises(ValueError, match=_exact("env.PGPORT must be an integer")):
        runner._connection({**env, "PGPORT": "port"}, "crypto_data", read_only=True)
    assert opened == []

    writer = cast(_ConnectionSpy, runner._connection(env, "backtest_db", read_only=False))
    assert writer.kwargs["autocommit"] is False
    assert writer.prepare_threshold == 5

    reader = cast(_ConnectionSpy, runner._connection(env, "crypto_data", read_only=True))
    assert reader.kwargs["autocommit"] is True
    assert reader.kwargs["options"] == "-c default_transaction_read_only=on"
    assert reader.prepare_threshold is None


def test_engine_without_stored_rows_reports_an_empty_schedule(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match=_exact("simulation schedule must not be empty")):
        _runner_engine(_config(), _table([]), tmp_path)


def test_engine_rejects_a_run_that_starts_before_the_clock(tmp_path: Path) -> None:
    base_config = _config(start=BASE + timedelta(hours=1))
    engine = _runner_engine(base_config, _table(), tmp_path)

    with pytest.raises(
        ValueError, match=_exact("Clock schedule does not contain the required candle instant")
    ):
        engine.run(_config())


def _with_null_volume_at(at: datetime) -> MinuteTable:
    """The synthetic path with the row at ``at`` replaced, or added, as a NULL volume row."""
    synthetic = [row for row in _synthetic_rows() if _row_time(row) != at]
    return _table(sorted([_null_volume_row(at), *synthetic], key=_row_time))


@pytest.mark.parametrize("case", ["before-the-engine-floor", "in-warm-up", "in-period"])
def test_runner_floor_validates_only_rows_the_engine_reads(case: str, tmp_path: Path) -> None:
    config = _config()
    volume_error = _exact("volume must be returned as Decimal")

    if case == "before-the-engine-floor":
        # (1) Older than any Engine floor: neither _engine nor the run reads it.
        older = _with_null_volume_at(_utc(2020, 1, 1))
        engine = _runner_engine(config, older, tmp_path)
        issued = len(older.calls)
        engine.run(config)
        assert all(_CHUNKS not in query for query, _ in older.calls[issued:])
    elif case == "in-warm-up":
        # (2) Between the Engine floor and config.start: only the run reads it.
        in_warmup = _with_null_volume_at(config.start - timedelta(hours=1))
        catalog = _CountingCatalog()
        engine = _runner_engine(config, in_warmup, tmp_path, catalog=catalog)
        with pytest.raises(TypeError, match=volume_error):
            engine.run(config)
        assert (catalog.reconciled, catalog.registered) == (1, 0)
    else:
        # (3) Inside the evaluation period: the clock read itself rejects it.
        in_period = _with_null_volume_at(config.start + timedelta(hours=1))
        with pytest.raises(TypeError, match=volume_error):
            _runner_engine(config, in_period, tmp_path)


class _MinuteStrategy:
    """The Engine fixture strategy, declared for 1m bars."""

    VERSION: ClassVar[str] = "1.0.0"

    def __init__(self, config: ResolvedConfig) -> None:
        self.config = config

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        return StrategyMetadata(
            required_indicators=[{"name": "EMA", "params": {"period": 9}}],
            min_history=1,
            supported_timeframes=["1m"],
            profile=_profile(),
        )

    @classmethod
    def get_parameter_schema(cls) -> ParameterSchema:
        return ParameterSchema(fields={})

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> TradingSignal | None:
        candle = market_data["candle"]
        assert isinstance(candle, Candle)
        if candle.open_time == BASE and current_position is None:
            return _signal(candle, stop_loss=90.0, take_profit=120.0, reason="fixture-entry")
        if candle.open_time == BASE + timedelta(hours=2) and current_position is not None:
            return _signal(candle, stop_loss=None, take_profit=None, reason="fixture-exit")
        return None


def _profile() -> StrategyProfile:
    return StrategyProfile(
        id="engine-profile",
        family="breakout",
        bar="1h",
        expected_win_rate=(0.0, 1.0),
        expected_payoff=(0.0, 100.0),
        tail_shape="right_fat",
        holding_horizon="intraday",
        primary_metric="calmar",
        risk_adjusted_pref="sortino",
        profit_structure_to_preserve="net-profit",
        envelope_tolerance=1.0,
        envelope_status="provisional",
    )


def _signal(
    candle: Candle,
    *,
    stop_loss: float | None,
    take_profit: float | None,
    reason: str,
) -> TradingSignal:
    return TradingSignal(
        symbol=candle.symbol,
        timestamp=candle.close_time,
        confidence=0.8,
        price=candle.close,
        stop_loss=stop_loss,
        take_profit=take_profit,
        market_type=MarketType.FUTURES,
        leverage=1,
        reason=reason,
        metadata={"fixture": True},
    )


def _minute_case() -> tuple[RunConfig, Callable[[object], AdapterManager]]:
    strategies: dict[str, AdapterClass] = {"clock-minute-fixture": _MinuteStrategy}
    base = run_config("clock-minute-fixture", _MANUAL, run_name="clock-1m", strategies=strategies)
    config = RunConfig.model_validate(
        {**base.model_dump(), "timeframe": "1m", "end": BASE + timedelta(hours=6)}
    )
    return config, _manager_factory(strategies)


@pytest.mark.parametrize("timeframe", ["1h", "1m"])
def test_runner_built_engine_runs_to_completion_with_the_bounded_clock(
    timeframe: str, tmp_path: Path
) -> None:
    if timeframe == "1h":
        config, factory = _config(), _manager_factory()
    else:
        config, factory = _minute_case()
    table = _table()

    engine = _runner_engine(config, table, tmp_path / "runner", manager_factory=factory)
    issued = len(table.calls)
    result = engine.run(config)
    reference = _reference_engine(
        config, _table(), tmp_path / "reference", manager_factory=factory
    ).run(config)

    assert result.integrity_status == "passed"
    assert result.evidence_hash == reference.evidence_hash
    if timeframe == "1h":
        # The floor R5 uses for the Engine is the one this Engine actually set.
        engine_reads = _minute_statements(table.calls[issued:])
        assert engine_reads[0][2] == config.start - _ENGINE_FLOOR_SPAN


def test_runner_built_engine_runs_a_declared_gap_feed_to_completion(
    tmp_path: Path,
    declared_gap_decorator: Callable[[frozenset[datetime]], Callable[[DataFeed], DataFeed]],
) -> None:
    config = _config()
    # Two consecutive declared hours, so the instant between them is neither the close of
    # a walked bar nor the open of one, and must be left out of the schedule.
    gap_start = BASE + timedelta(hours=100)
    interior = gap_start + timedelta(hours=1)
    gap_end = gap_start + timedelta(hours=2)
    decorator = declared_gap_decorator(_one_hour(gap_start) | _one_hour(interior))
    table = _table()

    engine = _runner_engine(config, table, tmp_path / "runner", feed_decorator=decorator)
    clock_read = list(table.calls)
    schedule = _schedule(engine)
    result = engine.run(config)
    reference = _reference_engine(
        config, _table(), tmp_path / "reference", feed_decorator=decorator
    ).run(config)

    # (1) The decorated run passes and matches the reference Evidence.
    assert result.integrity_status == "passed"
    assert result.evidence_hash == reference.evidence_hash
    # (2) The clock was built from the decorated series: the interior instant is omitted.
    assert gap_start in schedule
    assert gap_end in schedule
    assert interior not in schedule
    # (3) The Engine's floor reached the table through the decorator.
    engine_reads = _minute_statements(table.calls[len(clock_read) :])
    assert engine_reads[0][2] == config.start - _ENGINE_FLOOR_SPAN
    # (4) The runner's clock read reached the table through the decorator, bounded below
    # by config.start.
    assert all(len(params) != 3 for _, params in clock_read)
    assert _minute_statements(clock_read)[0][2] == config.start


def test_engine_reports_an_exhausted_schedule_for_a_later_end(tmp_path: Path) -> None:
    assert _row_time(_synthetic_rows()[-1]) == _SYNTHETIC_END - _MINUTE
    assert _config().end == _SYNTHETIC_END
    base_config = _config(end=_SYNTHETIC_END - timedelta(hours=1))
    engine = _runner_engine(base_config, _table(), tmp_path)

    with pytest.raises(StopIteration, match=_exact("simulation schedule is exhausted")):
        engine.run(_config())


def test_empty_bounded_read_reaches_the_engine_error_with_older_history(
    tmp_path: Path,
) -> None:
    config = _config()
    assert (config.start, config.end) == (_utc(2026, 1, 1, 1), _utc(2026, 1, 11, 1))
    table = _table([row for row in _synthetic_rows() if _row_time(row) < BASE])
    catalog = _CountingCatalog()

    engine = _runner_engine(config, table, tmp_path, catalog=catalog)
    issued = len(table.calls)

    with pytest.raises(ValueError, match=_exact("evaluation period contains no confirmed candles")):
        engine.run(config)
    assert (catalog.reconciled, catalog.registered) == (1, 0)
    assert _statement_marks(table.calls[:issued]) == (
        (_SYMBOL, _EXCHANGE, _utc(2026, 1, 1, 1), _utc(2026, 1, 8)),
        (_SYMBOL, _EXCHANGE, _utc(2026, 1, 8), _utc(2026, 1, 11, 1)),
        "chunks",
        (_SYMBOL, _EXCHANGE, _utc(2025, 12, 18), _utc(2025, 12, 25)),
        (_SYMBOL, _EXCHANGE, _utc(2025, 12, 25), _utc(2026, 1, 1)),
        (_SYMBOL, _EXCHANGE, _utc(2026, 1, 1), _utc(2026, 1, 8)),
        (_SYMBOL, _EXCHANGE, _utc(2026, 1, 8), _utc(2026, 1, 11, 1)),
    )


class _PairedProbeState:
    def __init__(self) -> None:
        self.samples = 0
        self.reference_close = 0.0

    @property
    def warmed_up(self) -> bool:
        return self.samples >= 2

    def seed(self, candles: Sequence[Candle], reference_candles: Sequence[Candle]) -> None:
        assert len(candles) == len(reference_candles)
        self.samples = len(candles)
        if reference_candles:
            self.reference_close = reference_candles[-1].close

    def update(self, candle: Candle, reference_candle: Candle) -> dict[str, float]:
        assert candle.close_time == reference_candle.close_time
        self.samples += 1
        self.reference_close = reference_candle.close
        return {"reference_close": self.reference_close, "samples": float(self.samples)}


_PAIRED_PROBE_SPEC = IndicatorSpec(
    name="PAIRED_PROBE",
    params={},
    version="1.0.0",
    pinned_impl="test-only paired input contract probe",
    min_history=2,
    category="statistics",
    required_inputs=(),
    _vectorized=lambda candles: [
        {"reference_close": candle.close, "samples": float(index + 1)}
        for index, candle in enumerate(candles)
    ],
    _state_factory=_PairedProbeState,
    needs_reference_series=True,
)


def _paired_registry() -> IndicatorRegistry:
    registry = IndicatorRegistry()
    for spec in DEFAULT_REGISTRY.list():
        registry.register(spec)
    registry.register(_PAIRED_PROBE_SPEC)
    return registry


class _PairedStrategy:
    """Ask for the paired 4h probe with a 20-bar 1h warm-up and never signal."""

    VERSION: ClassVar[str] = "1.0.0"

    def __init__(self, config: ResolvedConfig) -> None:
        self.config = config

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        return StrategyMetadata(
            required_indicators=[{"name": "PAIRED_PROBE", "params": {}, "timeframe": "4h"}],
            min_history=20,
            supported_timeframes=["1h"],
            profile=_profile(),
        )

    @classmethod
    def get_parameter_schema(cls) -> ParameterSchema:
        return ParameterSchema(fields={})

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> None:
        del market_data, current_position
        return None


class _PairedStrategyCatalog(StrategyRegistry):
    def get(self, strategy_id: str) -> dict[str, object]:
        assert strategy_id == "paired-fixture"
        return {
            "strategy_id": strategy_id,
            "class_name": _PairedStrategy.__name__,
            "module_path": _PairedStrategy.__module__,
            "is_active": True,
            "is_deprecated": False,
        }

    def list(self) -> list[dict[str, object]]:
        return [self.get("paired-fixture")]

    def register(self, strategy_id: str, meta: dict[str, object]) -> None:
        del strategy_id, meta
        raise PermissionError("read-only fixture")


def _paired_manager() -> AdapterManager:
    plugins = InProcessStrategyRegistry()
    plugins.register("paired-fixture", _PairedStrategy)
    return AdapterManager(
        _PairedStrategyCatalog(),
        plugins,
        money_management_policies=registered_money_management(),
    )


def _paired_config() -> RunConfig:
    return RunConfig(
        run_name="paired-origin",
        strategy_id="paired-fixture",
        params={},
        symbol=_SYMBOL,
        exchange=_EXCHANGE,
        timeframe="1h",
        market_type="futures",
        data_source="fixture",
        start=_utc(2026, 1, 10),
        end=_utc(2026, 1, 18),
        initial_capital=Decimal("10000"),
        risk_per_trade=0.01,
        cost_values={
            "futures_taker_fee_rate": Decimal("0"),
            "futures_entry_slippage_rate": Decimal("0"),
            "exit_slippage_rate": Decimal("0"),
            "funding_fallback_rate": Decimal("0"),
        },
        profile_ref="engine-profile",
        reference_symbol=_REFERENCE,
    )


def _paired_rows(base_price: int) -> list[_Row]:
    rows: list[_Row] = []
    at = _utc(2026, 1, 6)
    index = 0
    while at < _utc(2026, 1, 18):
        price = Decimal(base_price) + Decimal(index % 50) / Decimal(10)
        rows.append((at, price, price + 1, price - 1, price, Decimal("10"), Decimal("1000"), 5))
        at += _MINUTE
        index += 1
    return rows


def _timestamp_hash(rows: Sequence[_Row], lower: datetime, upper: datetime) -> tuple[int, str]:
    opened = [_row_time(row) for row in rows if lower <= _row_time(row) < upper]
    stamps = [int(at.timestamp() * 1_000) for at in opened]
    return len(stamps), hashlib.sha256(canonical_json(stamps).encode()).hexdigest()


def test_split_reads_pass_primary_and_reference_origin_validation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = _paired_registry()
    monkeypatch.setattr(engine_module, "DEFAULT_REGISTRY", registry)
    monkeypatch.setattr(evidence_sink_module, "DEFAULT_REGISTRY", registry)
    primary_rows, reference_rows = _paired_rows(100), _paired_rows(300)
    assert len(primary_rows) == len(reference_rows) == 17_280
    table = MinuteTable({_SYMBOL: primary_rows, _REFERENCE: reference_rows})
    recorded: list[tuple[str, datetime, datetime, list[tuple[object, ...]]]] = []
    original = BacktestDataFeed.source_candles

    def recording_source_candles(
        self: BacktestDataFeed,
        symbol: str,
        range_start: datetime,
        range_end: datetime,
    ) -> tuple[Candle, ...]:
        before = len(table.calls)
        result = original(self, symbol, range_start, range_end)
        recorded.append(
            (symbol, range_start, range_end, [params for _, params in table.calls[before:]])
        )
        return result

    monkeypatch.setattr(BacktestDataFeed, "source_candles", recording_source_candles)
    config = _paired_config()

    result = _runner_engine(
        config, table, tmp_path, manager_factory=lambda _: _paired_manager()
    ).run(config)

    # (1) and (2): the run passes and records the origin counted from the stub rows.
    assert result.integrity_status == "passed"
    origin = {
        _SYMBOL: _timestamp_hash(primary_rows, _utc(2026, 1, 9, 4), _utc(2026, 1, 18)),
        _REFERENCE: _timestamp_hash(reference_rows, _utc(2026, 1, 9, 16), _utc(2026, 1, 18)),
    }
    with sqlite3.connect(result.evidence_path) as evidence:
        snapshots = evidence.execute(
            "SELECT symbol, note FROM SOURCE_DATA_SNAPSHOT WHERE source_kind = 'ohlcv'"
        ).fetchall()
    assert {symbol for symbol, _ in snapshots} == {_SYMBOL, _REFERENCE}
    for symbol, note in snapshots:
        contract = decode_ohlcv_gap_contract(note)
        assert (contract.origin_minute_row_count, contract.origin_timestamp_hash) == origin[symbol]
    # (3) and (4): the two origin queries, each wider than one seven-day window.
    assert tuple((symbol, lower, upper) for symbol, lower, upper, _ in recorded) == (
        (_SYMBOL, _utc(2026, 1, 9, 4), _utc(2026, 1, 18)),
        (_REFERENCE, _utc(2026, 1, 9, 16), _utc(2026, 1, 18)),
    )
    for _, lower, upper, _ in recorded:
        assert upper - lower.replace(hour=0, minute=0) > timedelta(days=7)
    # (5) and (6): each origin query is read in more than one bounded statement.
    assert all(len(statements) > 1 for *_, statements in recorded)
    assert [tuple(statements) for *_, statements in recorded] == [
        (
            (_SYMBOL, _EXCHANGE, _utc(2026, 1, 9, 4), _utc(2026, 1, 16)),
            (_SYMBOL, _EXCHANGE, _utc(2026, 1, 16), _utc(2026, 1, 18)),
        ),
        (
            (_REFERENCE, _EXCHANGE, _utc(2026, 1, 9, 16), _utc(2026, 1, 16)),
            (_REFERENCE, _EXCHANGE, _utc(2026, 1, 16), _utc(2026, 1, 18)),
        ),
    ]


class RecordingHarness(Harness):
    """Keep every run result, which walk_forward and is_oos only summarize."""

    def __init__(
        self,
        catalog: CatalogStore,
        engine_factory: Callable[[], Engine],
        *,
        seed: int = 0,
    ) -> None:
        super().__init__(catalog, engine_factory, seed=seed)
        self.results: list[RunResult] = []

    def sweep(self, configs: list[RunConfig]) -> list[RunResult]:
        results = super().sweep(configs)
        self.results.extend(results)
        return results


_RUN_ID_KEYS = frozenset(
    {"representative_run_id", "in_sample_run_id", "out_of_sample_run_id", "run_id"}
)


def _without_run_ids(value: object) -> object:
    if isinstance(value, Mapping):
        return {
            key: _without_run_ids(item) for key, item in value.items() if key not in _RUN_ID_KEYS
        }
    if isinstance(value, list):
        return [_without_run_ids(item) for item in value]
    if isinstance(value, RunResult):
        return repr(replace(value, run_id="", evidence_path=""))
    return value


def _harness_calls(harness: Harness, config: RunConfig) -> list[object]:
    cells = [
        RunConfig.model_validate(
            {
                **config.model_dump(),
                "run_name": f"clock-grid-{index}",
                "sweep": {"sweep_id": "S-clock", "fold_label": f"grid-{index}"},
            }
        )
        for index in (1, 2)
    ]
    return [
        harness.sweep(cells),
        harness.walk_forward(config, 2),
        harness.is_oos(config, 0.5),
    ]


def test_build_harness_runs_grid_walk_forward_and_is_oos_on_the_bounded_clock(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
    table = _table()

    def connection(
        env: Mapping[str, str], database: str, *, read_only: bool
    ) -> contextlib.AbstractContextManager[MinuteTable]:
        del env, database, read_only
        return contextlib.nullcontext(table)

    monkeypatch.setattr(runner, "_connection", connection)
    monkeypatch.setattr(runner, "BacktestCatalogStore", lambda _: MemoryCatalog())
    monkeypatch.setattr(runner, "Harness", RecordingHarness)

    with runner.build_harness(
        config,
        {},
        evidence_root=tmp_path / "runner",
        env={},
        seed=7,
        manager_factory=lambda _: manager(),
    ) as built:
        harness = cast(RecordingHarness, built)
        returned = _harness_calls(harness, config)

    reference_root = tmp_path / "reference"
    reference_table = _table()
    reference = RecordingHarness(
        MemoryCatalog(),
        lambda: _reference_engine(config, reference_table, reference_root),
        seed=7,
    )
    expected = _harness_calls(reference, config)

    assert len(harness.results) == len(reference.results) > 0
    for ours, theirs in zip(harness.results, reference.results, strict=True):
        assert ours.integrity_status == theirs.integrity_status == "passed"
        assert ours.evidence_hash == theirs.evidence_hash
        assert ours.metrics.trade_count == theirs.metrics.trade_count
    assert _without_run_ids(returned) == _without_run_ids(expected)
