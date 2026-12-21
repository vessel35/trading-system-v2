"""Run one deployed strategy on a fixed synthetic candle path, twice, with no database.

Design: ``docs/fullspec/author_check_and_scaffold_design.md`` section 3.4.1. This is step 6 of
the pre-deployment check: the strategy, composed with one money-management mode, goes through
the real ``Engine`` on a fixed regime path (320 warm-up bars, 240 evaluated bars, one seed),
and the report says whether the run completed, whether Evidence integrity passed, how many
trades it made and how they ended, the warm-up the Engine reported, the timeframe that ran, and
whether two runs of the same configuration hashed the same. Zero trades is a warning, not a
failure: the rule did not fire on this path, which the path does not promise.

The run uses a timeframe the strategy declares. It is 1h when 1h is declared, so the path every
1h strategy was judged on stays the same; otherwise it is the shortest declared timeframe the
path can produce, the first declared one when two are equally wide. The path can produce a
timeframe that is a whole number of minutes, hours, or days no wider than one day and dividing
one day evenly. A strategy that declares none of those is refused with
``UnsupportedSyntheticTimeframe`` before any run; it is never run at another timeframe.

The number of bars, the seed, and the order of random draws are the same at every timeframe;
only the bar width changes, so ``WARMUP_HOURS`` and ``EVALUATION_HOURS`` count bars, which are
hours on the 1h path. The path starts on the UTC epoch grid of its timeframe, as operational
candles do: at ``BASE`` (01:00 UTC) for 1h and for widths that divide one hour, and at 00:00
UTC of the same day for every width wider than one hour, such as 4h. The separate daily series
a policy reads reaches the end of the path. A path one day wide is its own daily series: the
daily candles are the path's bars labelled ``1d``.

The feed, the catalog, and the registration rows are stand-ins for the operational adapters in
``backtest_service.adapters``. They share no name or place with them, and the registration rows
are made from what ``trading_plugins`` discovers, so every deployed strategy and every strategy
added later is reachable by id. The number of bars is fixed on purpose: changing it per
strategy would change the random sequence and with it every judgment the acceptance tests make
on it.

Evidence files are written to a temporary directory and removed when the report is built.
"""

from __future__ import annotations

import json
import math
import random
import sqlite3
import sys
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Final

from core_lib.candles import timeframe_duration
from core_lib.ports import CatalogStore, DataFeed, StrategyRegistry
from core_lib.strategy import AdapterClass, AdapterManager, InProcessStrategyRegistry
from core_lib.types import Candle
from trading_plugins import discover_strategies, registered_money_management

from backtest_service.adapters.broker import BacktestBroker
from backtest_service.adapters.catalog_store import DeterminismReference
from backtest_service.adapters.clock import BacktestClock
from backtest_service.adapters.cost_model import BacktestCostModel
from backtest_service.adapters.evidence_sink import BacktestEvidenceSink
from backtest_service.config import RunConfig
from backtest_service.engine import Engine, RunResult

__all__ = [
    "BASE",
    "EVALUATION_HOURS",
    "SEED",
    "SYMBOL",
    "WARMUP_HOURS",
    "DiscoveredRows",
    "DryRunReport",
    "MemoryCatalog",
    "SyntheticFeed",
    "UnsupportedSyntheticTimeframe",
    "dry_run",
    "main",
    "manager",
    "minute_candles",
    "path_base",
    "producible_width",
    "run_config",
    "run_strategy",
    "synthetic_candles",
    "synthetic_daily_candles",
    "synthetic_hourly_candles",
    "synthetic_timeframe",
]

SYMBOL = "BTCUSDT"
EXCHANGE = "binance"
TIMEFRAME = "1h"
"""The preferred timeframe: a strategy that declares it always runs at it."""
BASE = datetime(2026, 1, 1, 1, tzinfo=UTC)
WARMUP_HOURS = 320
"""Warm-up bars before ``BASE``; hours on the 1h path."""
EVALUATION_HOURS = 240
"""Evaluated bars from the path start; hours on the 1h path."""
SEED = 20260923
DAILY_SEED = 20260927
DAILY_HISTORY_DAYS = 60
DATA_SOURCE = "synthetic-regime-fixture"

_DAY: Final = timedelta(days=1)
_EPOCH: Final = datetime(1970, 1, 1, tzinfo=UTC)


class UnsupportedSyntheticTimeframe(ValueError):
    """The strategy declares no timeframe the synthetic path can produce."""


def _unsupported_message(declared: Sequence[str]) -> str:
    return (
        f"the synthetic dry run cannot produce any declared timeframe {list(declared)!r}: "
        "it runs at 1h when 1h is declared, otherwise at the shortest declared timeframe "
        "that is a whole number of minutes, hours, or days dividing one day"
    )


def producible_width(timeframe: str) -> timedelta | None:
    """The bar width of ``timeframe`` when the synthetic path can produce it, else ``None``.

    The path can produce a timeframe ``core_lib.candles.timeframe_duration`` accepts that is no
    wider than one day and divides one day evenly, so every UTC midnight lies on its epoch
    grid. Text the pattern refuses and counts too large for ``timedelta`` are ``None`` rather
    than an exception, so choosing among several declared timeframes never stops on one.
    """
    try:
        width = timeframe_duration(timeframe)
    except (ValueError, OverflowError):
        return None
    if width > _DAY or _DAY % width != timedelta(0):
        return None
    return width


def synthetic_timeframe(declared: Sequence[str]) -> str:
    """The timeframe the dry run uses for a strategy declaring ``declared``.

    ``"1h"`` when declared. Otherwise the narrowest producible declared timeframe, the first
    declared one when two are equally wide; timeframes the path cannot produce are skipped.
    Raises ``UnsupportedSyntheticTimeframe`` when none is producible.
    """
    if TIMEFRAME in declared:
        return TIMEFRAME
    best: tuple[timedelta, str] | None = None
    for timeframe in declared:
        width = producible_width(timeframe)
        if width is not None and (best is None or width < best[0]):
            best = (width, timeframe)
    if best is None:
        raise UnsupportedSyntheticTimeframe(_unsupported_message(declared))
    return best[1]


def _required_width(timeframe: str) -> timedelta:
    width = producible_width(timeframe)
    if width is None:
        raise UnsupportedSyntheticTimeframe(_unsupported_message([timeframe]))
    return width


def path_base(timeframe: str) -> datetime:
    """The first evaluated bar's open: ``BASE`` moved back onto the timeframe's epoch grid.

    ``BASE`` itself for 1h and for widths that divide one hour; 2026-01-01 00:00 UTC for every
    width wider than one hour, such as 4h, 12h, and one day.
    """
    return BASE - (BASE - _EPOCH) % _required_width(timeframe)


def synthetic_candles(timeframe: str = TIMEFRAME, seed: int = SEED) -> list[Candle]:
    """Return a deterministic path with alternating regimes and volatility shocks.

    ``WARMUP_HOURS + EVALUATION_HOURS`` bars of ``timeframe``, starting ``WARMUP_HOURS`` bars
    before ``path_base(timeframe)``. The prices depend only on the seed and the bar index, so
    every timeframe carries the same price sequence.
    """
    width = _required_width(timeframe)
    rng = random.Random(seed)
    first_open = path_base(timeframe) - width * WARMUP_HOURS
    candles: list[Candle] = []
    price = 100.0
    for index in range(WARMUP_HOURS + EVALUATION_HOURS):
        drift = 0.0012 * math.sin(2.0 * math.pi * index / 160.0)
        shock = rng.gauss(0.0, 0.008)
        open_price = price
        price = price * math.exp(drift + shock)
        high = max(open_price, price) * (1.0 + abs(rng.gauss(0.0, 0.002)))
        low = min(open_price, price) * (1.0 - abs(rng.gauss(0.0, 0.002)))
        opened = first_open + width * index
        candles.append(
            Candle(
                symbol=SYMBOL,
                exchange=EXCHANGE,
                timeframe=timeframe,
                open_time=opened,
                close_time=opened + width,
                open=open_price,
                high=high,
                low=low,
                close=price,
                volume=100.0,
                quote_volume=10_000.0,
                trade_count=100,
            )
        )
    return candles


def synthetic_hourly_candles(seed: int = SEED) -> list[Candle]:
    """Return the 1h path, the one every 1h strategy is judged on."""
    return synthetic_candles(TIMEFRAME, seed)


def synthetic_daily_candles(
    seed: int = DAILY_SEED, *, last_close: datetime | None = None
) -> list[Candle]:
    """A separate finalized daily series on UTC day boundaries, for policies that read one.

    Turtle's daily N is prepared outside the bar loop from this series. It is generated on its
    own seed rather than aggregated from the path, because the 1h path covers only thirteen
    days of warm-up and the policy asks for twenty daily bars before the first evaluated bar.
    It starts ``DAILY_HISTORY_DAYS`` days before ``BASE``'s day and holds every day that closes
    by ``last_close``, which defaults to the end of the 1h path. Days are drawn in order, so a
    later ``last_close`` only adds days after the default series.
    """
    rng = random.Random(seed)
    first_open = BASE.replace(hour=0) - timedelta(days=DAILY_HISTORY_DAYS)
    end = BASE + timedelta(hours=EVALUATION_HOURS) if last_close is None else last_close
    candles: list[Candle] = []
    opened = first_open
    while opened + timedelta(days=1) <= end:
        open_price = 100.0 + rng.uniform(-3.0, 3.0)
        close = open_price + rng.uniform(-2.0, 2.0)
        candles.append(
            Candle(
                symbol=SYMBOL,
                exchange=EXCHANGE,
                timeframe="1d",
                open_time=opened,
                close_time=opened + timedelta(days=1),
                open=open_price,
                high=max(open_price, close) + rng.uniform(1.0, 4.0),
                low=min(open_price, close) - rng.uniform(1.0, 4.0),
                close=close,
                volume=1000.0,
                quote_volume=None,
                trade_count=None,
            )
        )
        opened += timedelta(days=1)
    return candles


def minute_candles(candles: Sequence[Candle]) -> list[Candle]:
    """Split each bar into flat minutes, the 1m origin the Engine validates against."""
    result: list[Candle] = []
    for candle in candles:
        minute_count = int((candle.close_time - candle.open_time) / timedelta(minutes=1))
        for index in range(minute_count):
            opened = candle.open_time + timedelta(minutes=index)
            result.append(
                Candle(
                    symbol=candle.symbol,
                    exchange=candle.exchange,
                    timeframe="1m",
                    open_time=opened,
                    close_time=opened + timedelta(minutes=1),
                    open=candle.open if index == 0 else candle.close,
                    high=candle.high,
                    low=candle.low,
                    close=candle.close,
                    volume=candle.volume / minute_count,
                    quote_volume=None,
                    trade_count=None,
                )
            )
    return result


class SyntheticFeed(DataFeed):
    """Serve the path, its minutes, the daily series, and the last close as mark price.

    The daily series is ``daily`` when given; otherwise the separate seeded series through the
    path's last close. A path one day wide, however its timeframe is spelled, is its own daily
    series: the daily candles are its bars labelled ``1d``, and a separate ``daily`` is refused.
    """

    def __init__(self, candles: Sequence[Candle], daily: Sequence[Candle] | None = None) -> None:
        path = list(candles)
        if not path or len({candle.timeframe for candle in path}) != 1:
            raise ValueError("the synthetic feed needs a non-empty path on one timeframe")
        self._timeframe = path[0].timeframe
        self._candles = path
        self._minutes = minute_candles(path)
        if path[0].close_time - path[0].open_time == _DAY:
            if daily is not None:
                raise ValueError("a path one day wide is its own daily series")
            self._daily = [replace(candle, timeframe="1d") for candle in path]
        elif daily is None:
            self._daily = synthetic_daily_candles(last_close=path[-1].close_time)
        else:
            self._daily = list(daily)

    def candles(self, symbol: str, tf: str, up_to: datetime) -> list[Candle]:
        if symbol != SYMBOL:
            raise LookupError(f"the synthetic feed serves {SYMBOL} only")
        if tf == "1m":
            source = self._minutes
        elif tf == self._timeframe:
            source = self._candles
        elif tf == "1d":
            source = self._daily
        else:
            raise LookupError(f"the synthetic feed serves {self._timeframe}, 1m, and 1d only")
        return [candle for candle in source if candle.close_time <= up_to]

    def source_candles(
        self, symbol: str, range_start: datetime, range_end: datetime
    ) -> tuple[Candle, ...]:
        if symbol != SYMBOL:
            raise LookupError(f"the synthetic feed serves {SYMBOL} only")
        return tuple(
            candle
            for candle in self._minutes
            if range_start <= candle.open_time and candle.close_time <= range_end
        )

    def funding(self, symbol: str, at: datetime) -> Decimal:
        del symbol, at
        raise LookupError("no boundary funding on the synthetic path")

    def mark_price(self, symbol: str, at: datetime) -> Decimal:
        if symbol != SYMBOL:
            raise LookupError(f"the synthetic feed serves {SYMBOL} only")
        closed = [candle for candle in self._candles if candle.close_time <= at]
        last = closed[-1] if closed else self._candles[0]
        return Decimal(str(last.close))


class MemoryCatalog(CatalogStore):
    """Hold run registrations in memory and never claim a determinism reference."""

    def __init__(self) -> None:
        self.next_sequence = 1
        self.runs: dict[str, Mapping[str, object]] = {}
        self.summaries: list[object] = []
        self.preregs: list[object] = []

    def register(self, run: object) -> str:
        if not isinstance(run, Mapping):
            raise TypeError("a run registration must be a mapping")
        sequence = self.next_sequence
        self.next_sequence += 1
        run_id = f"BT_20260923_{sequence:06d}_{run['run_name']}"
        self.runs[run_id] = dict(run)
        return run_id

    def save_prereg(self, prereg: object) -> None:
        self.preregs.append(prereg)

    def upsert_summary(self, summary: object) -> None:
        self.summaries.append(summary)

    def record_harness_aggregate(
        self,
        run_id: str,
        *,
        oos_degradation: float | None,
        psr: float | None,
        harness_json: object,
    ) -> None:
        del run_id, oos_degradation, psr, harness_json

    def reconcile_orphaned(self) -> int:
        return 0

    def determinism_reference(
        self,
        run_id: str,
        config_hash: str,
        source_data_hash: str,
        evidence_schema_version: str,
    ) -> DeterminismReference:
        del source_data_hash, evidence_schema_version
        matches = self.runs[run_id]["config_hash"] == config_hash
        return DeterminismReference(matches, True, False, False, None, None)


class DiscoveredRows(StrategyRegistry):
    """The registration row each discovered class would carry, minus lifecycle.

    Made from discovery rather than written per strategy, so the same diagnostic reaches every
    deployed strategy and any added later.
    """

    def __init__(self, strategies: Mapping[str, AdapterClass]) -> None:
        self._strategies = dict(strategies)

    def get(self, strategy_id: str) -> dict[str, object]:
        adaptee = self._strategies[strategy_id]
        return {
            "strategy_id": strategy_id,
            "class_name": adaptee.__name__,
            "module_path": adaptee.__module__,
            "is_active": True,
            "is_deprecated": False,
        }

    def list(self) -> list[dict[str, object]]:
        return [self.get(strategy_id) for strategy_id in self._strategies]

    def register(self, strategy_id: str, meta: dict[str, object]) -> None:
        del strategy_id, meta
        raise PermissionError("the diagnostic rows are read-only")


def _discovered() -> Mapping[str, AdapterClass]:
    found, _ = discover_strategies()
    return found


def _strategy_class(strategy_id: str, strategies: Mapping[str, AdapterClass]) -> AdapterClass:
    try:
        return strategies[strategy_id]
    except KeyError as error:
        raise LookupError(f"unknown strategy: {strategy_id}") from error


def manager(strategies: Mapping[str, AdapterClass] | None = None) -> AdapterManager:
    """Compose every discovered strategy with the deployed policies, on diagnostic rows."""
    found = _discovered() if strategies is None else strategies
    plugins = InProcessStrategyRegistry()
    for strategy_id, adaptee in found.items():
        plugins.register(strategy_id, adaptee)
    return AdapterManager(
        DiscoveredRows(found), plugins, money_management_policies=registered_money_management()
    )


def run_config(
    strategy_id: str,
    money_management: Mapping[str, object],
    *,
    run_name: str | None = None,
    strategies: Mapping[str, AdapterClass] | None = None,
) -> RunConfig:
    """The fixed run configuration: the chosen timeframe, the evaluation window, one seed.

    The timeframe is ``synthetic_timeframe`` of the strategy's declaration, which raises
    ``UnsupportedSyntheticTimeframe`` before any Engine exists when none is producible. The
    window is ``EVALUATION_HOURS`` bars from ``path_base`` of that timeframe.
    """
    found = _discovered() if strategies is None else strategies
    adaptee = _strategy_class(strategy_id, found)
    timeframe = synthetic_timeframe(adaptee.get_metadata().supported_timeframes)
    start = path_base(timeframe)
    width = _required_width(timeframe)
    return RunConfig.model_validate(
        {
            "run_name": run_name or f"acceptance-{strategy_id}",
            "strategy_id": strategy_id,
            "params": {},
            "symbol": SYMBOL,
            "exchange": EXCHANGE,
            "timeframe": timeframe,
            "market_type": "futures",
            "data_source": DATA_SOURCE,
            "start": start,
            "end": start + width * EVALUATION_HOURS,
            "initial_capital": Decimal("10000"),
            "risk_per_trade": 0.01,
            "money_management": dict(money_management),
            "cost_values": {
                "futures_taker_fee_rate": Decimal("0.0004"),
                "futures_entry_slippage_rate": Decimal("0"),
                "exit_slippage_rate": Decimal("0"),
                "funding_fallback_rate": Decimal("0"),
            },
            "profile_ref": adaptee.get_metadata().profile.id,
            "seed": 7,
        }
    )


def run_strategy(
    strategy_id: str,
    money_management: Mapping[str, object],
    root: Path,
    *,
    run_name: str | None = None,
) -> RunResult:
    """Run one strategy under one policy configuration on the synthetic path."""
    found = _discovered()
    config = run_config(strategy_id, money_management, run_name=run_name, strategies=found)
    candles = synthetic_candles(config.timeframe)
    costs = BacktestCostModel(config.cost_values)
    engine = Engine(
        SyntheticFeed(candles),
        BacktestBroker(costs),
        BacktestClock.from_candles(candles),
        costs,
        BacktestEvidenceSink(root),
        MemoryCatalog(),
        manager(found),
        prereg={
            "hypothesis": f"{strategy_id} trades its document rules on the synthetic path",
            "primary_metric": "pf",
            "success_threshold": 1.3,
            "failure_threshold": 1.0,
            "edge_distinguishable": True,
            "higher_is_better": True,
        },
    )
    return engine.run(config)


@dataclass(frozen=True)
class DryRunReport:
    """What step 6 of the pre-deployment check reports for one strategy and mode."""

    strategy_id: str
    mode: str
    integrity_status: str
    trade_count: int
    exit_reasons: Mapping[str, int]
    warmup_candles: int
    evidence_hash: str
    hashes_match: bool
    warning: str | None
    timeframe: str
    """The timeframe the Engine recorded for the first run."""


def _read_report(strategy_id: str, mode: str, first: RunResult, second: RunResult) -> DryRunReport:
    with sqlite3.connect(first.evidence_path) as connection:
        warmup_candles, timeframe = connection.execute(
            "SELECT warmup_candles, timeframe FROM BACKTEST_RUN_LOCAL"
        ).fetchone()
        exit_rows = connection.execute(
            "SELECT exit_reason, COUNT(*) FROM TRADE GROUP BY exit_reason ORDER BY exit_reason"
        ).fetchall()
    exit_reasons = {str(reason): int(count) for reason, count in exit_rows}
    trade_count = sum(exit_reasons.values())
    return DryRunReport(
        strategy_id=strategy_id,
        mode=mode,
        integrity_status=first.integrity_status,
        trade_count=trade_count,
        exit_reasons=exit_reasons,
        warmup_candles=int(warmup_candles),
        evidence_hash=first.evidence_hash,
        hashes_match=first.evidence_hash == second.evidence_hash,
        warning=None if trade_count else "no trade on the synthetic path",
        timeframe=str(timeframe),
    )


def dry_run(
    strategy_id: str,
    mode: str,
    settings: Mapping[str, object] | None = None,
) -> DryRunReport:
    """Run the strategy twice under ``mode`` and report; Evidence files are removed.

    The mode given here is the mode that runs. A ``mode`` inside ``settings`` is refused
    rather than allowed to select another policy behind the report's label.
    """
    extra = dict(settings or {})
    if "mode" in extra:
        raise ValueError("settings must not carry 'mode'; the mode is given separately")
    money_management = {"mode": mode, **extra}
    with tempfile.TemporaryDirectory(prefix="synthetic-dry-run-") as directory:
        root = Path(directory)
        first = run_strategy(strategy_id, money_management, root / "first")
        second = run_strategy(
            strategy_id, money_management, root / "second", run_name=f"again-{strategy_id}"
        )
        return _read_report(strategy_id, mode, first, second)


_USAGE = (
    "usage: python -m backtest_service.diagnostics.synthetic_dry_run "
    "<strategy-id> <mode> [<settings.json>]"
)


def main(argv: Sequence[str] | None = None) -> int:
    """Print one JSON report, or one JSON error with exit code 1."""
    arguments = list(sys.argv[1:] if argv is None else argv)
    if len(arguments) not in {2, 3}:
        print(json.dumps({"error": _USAGE}))
        return 1
    strategy_id, mode, *rest = arguments
    try:
        settings: Mapping[str, object] | None = None
        if rest:
            loaded = json.loads(Path(rest[0]).read_text())
            if not isinstance(loaded, dict):
                raise ValueError("settings file must hold a JSON object")
            settings = loaded
        report = dry_run(strategy_id, mode, settings)
    except (Exception, SystemExit) as error:  # noqa: BLE001 - a diagnostic reports, never raises
        print(json.dumps({"error": f"{type(error).__name__}: {error}"}))
        return 1
    print(json.dumps(asdict(report), sort_keys=True))
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised through main() in tests
    sys.exit(main())
