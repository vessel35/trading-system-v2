"""Verify the deterministic Engine loop, timing Evidence, hash parity, and Harness."""

from __future__ import annotations

import copy
import json
import math
import sqlite3
from collections import OrderedDict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_EVEN, Decimal
from importlib.metadata import version
from pathlib import Path
from types import MappingProxyType
from typing import Any, ClassVar, cast

import backtest_service.adapters.evidence_sink as evidence_sink_module
import backtest_service.engine.engine as engine_module
import pytest
from backtest_service.adapters.broker import BacktestBroker
from backtest_service.adapters.catalog_store import DeterminismReference
from backtest_service.adapters.clock import BacktestClock
from backtest_service.adapters.cost_model import BacktestCostModel
from backtest_service.adapters.evidence_schema import (
    EVIDENCE_SCHEMA_VERSION,
    HASH_TABLES,
    canonical_json,
    restore_decimal,
)
from backtest_service.adapters.evidence_sink import BacktestEvidenceSink, epoch_milliseconds
from backtest_service.config import RunConfig
from backtest_service.config import declarations as declarations_module
from backtest_service.engine import Engine, RunResult
from backtest_service.harness import Harness
from core_lib.capabilities import capability
from core_lib.costs import is_liquidation_triggered
from core_lib.eval import MetricSet
from core_lib.eval import thresholds as evaluation_thresholds
from core_lib.execution import PositionBook, resolve_triggers
from core_lib.indicators import DEFAULT_REGISTRY, IndicatorRegistry, IndicatorSpec
from core_lib.money_management import (
    AccountRiskSnapshot,
    MarketSnapshot,
    MoneyManagementBase,
    MoneyManagementError,
    MoneyManagementFactory,
    MoneyManagementPlan,
    PolicyIndicatorRequirement,
    RiskLimits,
    turtle_n_series,
)
from core_lib.patterns import TALIB_FUNCTIONS, TALIB_SOURCE_VERSION
from core_lib.ports import CatalogStore, DataFeed, StrategyRegistry
from core_lib.series import check_series_value, series_descriptor_parts
from core_lib.series_resolution import ResolvedSeriesSpec
from core_lib.strategy import (
    AdapterManager,
    InProcessStrategyRegistry,
    MoneyManagementSupport,
    ParameterSchema,
    ResolvedConfig,
    StrategyBase,
    StrategyDecisionContract,
    StrategyMetadata,
    StrategyProfile,
)
from core_lib.types import (
    Candle,
    DecisionAction,
    DecisionIntent,
    ExitReason,
    Fill,
    MarginType,
    MarketType,
    OrderRequest,
    OrderSide,
    Position,
    PositionSide,
    TradingSignal,
)
from pydantic import ValidationError
from trading_plugins import registered_money_management
from trading_plugins.money_management.manual import ManualMoneyManagement
from trading_plugins.strategies.vessel_reference import STRATEGY_ID as VESSEL_STRATEGY_ID
from trading_plugins.strategies.vessel_reference import VesselReference

_BASE = datetime(2026, 1, 1, 1, tzinfo=UTC)


def _candles() -> list[Candle]:
    preload = tuple((100.0, 101.0, 99.0, 100.0) for _ in range(9))
    evaluation = (
        (100.0, 102.0, 99.0, 100.0),
        (101.0, 104.0, 95.0, 103.0),
        (104.0, 106.0, 96.0, 105.0),
        (106.0, 108.0, 97.0, 107.0),
    )
    prices = preload + evaluation
    return [
        Candle(
            symbol="BTCUSDT",
            exchange="binance",
            timeframe="1h",
            open_time=_BASE - timedelta(hours=9) + timedelta(hours=index),
            close_time=_BASE - timedelta(hours=9) + timedelta(hours=index + 1),
            open=open_price,
            high=high,
            low=low,
            close=close,
            volume=100.0,
            quote_volume=10_000.0,
            trade_count=10,
        )
        for index, (open_price, high, low, close) in enumerate(prices)
    ]


def _minute_candles(candles: list[Candle]) -> list[Candle]:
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


class _Feed(DataFeed):
    def __init__(self, candles: list[Candle]) -> None:
        self._candles = list(candles)
        self._minute_candles = _minute_candles(candles)
        self.candle_calls = 0

    def candles(self, symbol: str, tf: str, up_to: datetime) -> list[Candle]:
        assert symbol == "BTCUSDT"
        self.candle_calls += 1
        if tf == "1m":
            return [candle for candle in self._minute_candles if candle.close_time <= up_to]
        assert tf == "1h"
        return [candle for candle in self._candles if candle.close_time <= up_to]

    def source_candles(
        self,
        symbol: str,
        range_start: datetime,
        range_end: datetime,
    ) -> tuple[Candle, ...]:
        assert symbol == "BTCUSDT"
        return tuple(
            candle
            for candle in self._minute_candles
            if range_start <= candle.open_time and candle.close_time <= range_end
        )

    def funding(self, symbol: str, at: datetime) -> Decimal:
        del symbol, at
        raise LookupError("no boundary funding in this fixture")

    def mark_price(self, symbol: str, at: datetime) -> Decimal:
        del symbol, at
        return Decimal("100")


class _TurtleDailyFeed(_Feed):
    """Expose separate finalized daily candles for Turtle N."""

    def __init__(self, candles: list[Candle], daily: list[Candle]) -> None:
        super().__init__(candles)
        self._daily = daily

    def candles(self, symbol: str, tf: str, up_to: datetime) -> list[Candle]:
        if tf == "1d":
            assert symbol == "BTCUSDT"
            self.candle_calls += 1
            return [candle for candle in self._daily if candle.close_time <= up_to]
        return super().candles(symbol, tf, up_to)


class _OriginMismatchFeed(_Feed):
    def source_candles(
        self,
        symbol: str,
        range_start: datetime,
        range_end: datetime,
    ) -> tuple[Candle, ...]:
        observed = list(super().source_candles(symbol, range_start, range_end))
        observed[0] = replace(observed[0], close=observed[0].close + 0.25)
        return tuple(observed)


class _DailyFeed(DataFeed):
    def __init__(
        self,
        candles: list[Candle],
        *,
        funding_rate: Decimal = Decimal("0.001"),
    ) -> None:
        self._candles = candles
        self._minute_candles = _minute_candles(candles)
        self._funding_rate = funding_rate

    def candles(self, symbol: str, tf: str, up_to: datetime) -> list[Candle]:
        assert symbol == "BTCUSDT"
        if tf == "1m":
            return [candle for candle in self._minute_candles if candle.close_time <= up_to]
        assert tf == "1d"
        return [candle for candle in self._candles if candle.close_time <= up_to]

    def source_candles(
        self,
        symbol: str,
        range_start: datetime,
        range_end: datetime,
    ) -> tuple[Candle, ...]:
        assert symbol == "BTCUSDT"
        return tuple(
            candle
            for candle in self._minute_candles
            if range_start <= candle.open_time and candle.close_time <= range_end
        )

    def funding(self, symbol: str, at: datetime) -> Decimal:
        assert symbol == "BTCUSDT"
        assert at.hour in {0, 8, 16}
        return self._funding_rate

    def mark_price(self, symbol: str, at: datetime) -> Decimal:
        del symbol, at
        return Decimal("100")


class _Strategy:
    VERSION: ClassVar[str] = "1.0.0"

    def __init__(self, config: ResolvedConfig) -> None:
        self.config = config

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        return StrategyMetadata(
            required_indicators=[{"name": "EMA", "params": {"period": 9}}],
            min_history=1,
            supported_timeframes=["1h"],
            profile=StrategyProfile(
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
            ),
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
        candles = market_data["candles"]
        assert isinstance(candle, Candle)
        assert isinstance(candles, list)
        if candle.open_time == _BASE and current_position is None:
            return TradingSignal(
                symbol=candle.symbol,
                timestamp=candle.close_time,
                confidence=0.8,
                price=candle.close,
                stop_loss=90.0,
                take_profit=120.0,
                market_type=MarketType.FUTURES,
                leverage=1,
                reason="fixture-entry",
                metadata={"fixture": True},
            )
        if candle.open_time == _BASE + timedelta(hours=2) and current_position is not None:
            return TradingSignal(
                symbol=candle.symbol,
                timestamp=candle.close_time,
                confidence=0.8,
                price=candle.close,
                stop_loss=None,
                take_profit=None,
                market_type=MarketType.FUTURES,
                leverage=1,
                reason="fixture-exit",
                metadata={"fixture": True},
            )
        return None


class _ManagedPinStrategy:
    """Own the managed Evidence pin without coupling it to a deployed strategy."""

    VERSION: ClassVar[str] = "1.0.0"

    def __init__(self, config: ResolvedConfig) -> None:
        self.config = config

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = _Strategy.get_metadata()
        metadata.required_indicators = [
            {"name": "EMA", "params": {"period": 9}},
            {"name": "EMA", "params": {"period": 21}},
        ]
        metadata.min_history = 21
        metadata.money_management = MoneyManagementSupport(
            supported=("turtle",),
            default="turtle",
            supports_external_stop=True,
            supports_external_take_profit=True,
            supports_signal_exit=True,
        )
        metadata.decision_contract = StrategyDecisionContract.DECISION_INTENT
        return metadata

    @classmethod
    def get_parameter_schema(cls) -> ParameterSchema:
        return ParameterSchema(fields={})

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> DecisionIntent | None:
        candle = market_data["candle"]
        assert isinstance(candle, Candle)
        if candle.open_time != _BASE or current_position is not None:
            return None
        return DecisionIntent(
            action=DecisionAction.ENTER_LONG,
            symbol=candle.symbol,
            timestamp=candle.close_time,
            reference_price=float(candle.close),
            confidence=0.8,
            reason="managed-pin-entry",
            metadata={"fixture": True},
        )


class _PatternStrategy(_Strategy):
    observed_indicators: ClassVar[list[dict[str, object]]] = []

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.required_indicators = [
            {"name": "EMA", "params": {"period": 9}},
            {"name": "pat_doji", "params": {}},
        ]
        return metadata

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> TradingSignal | None:
        indicators = market_data["indicators"]
        assert isinstance(indicators, Mapping)
        type(self).observed_indicators.append(dict(indicators))
        return super().analyze(market_data, current_position)


class _MultiTimeframeStrategy(_Strategy):
    observed_market_data: ClassVar[list[dict[str, object]]] = []

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.required_indicators = [{"name": "EMA", "params": {"period": 9}, "timeframe": "4h"}]
        return metadata

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> None:
        del current_position
        type(self).observed_market_data.append(dict(market_data))
        return None


class _MultiTimeframeStrategyCatalog(StrategyRegistry):
    def get(self, strategy_id: str) -> dict[str, object]:
        assert strategy_id == "multi-timeframe-fixture"
        return {
            "strategy_id": strategy_id,
            "class_name": _MultiTimeframeStrategy.__name__,
            "module_path": _MultiTimeframeStrategy.__module__,
            "is_active": True,
            "is_deprecated": False,
        }

    def list(self) -> list[dict[str, object]]:
        return [self.get("multi-timeframe-fixture")]

    def register(self, strategy_id: str, meta: dict[str, object]) -> None:
        del strategy_id, meta
        raise PermissionError("read-only fixture")


class _MultiTimeframeFeed(_Feed):
    def __init__(self, execution: list[Candle], upper: list[Candle]) -> None:
        super().__init__(execution)
        self._upper = upper

    def candles(self, symbol: str, tf: str, up_to: datetime) -> list[Candle]:
        if tf == "4h":
            assert symbol == "BTCUSDT"
            self.candle_calls += 1
            return [candle for candle in self._upper if candle.close_time <= up_to]
        return super().candles(symbol, tf, up_to)


class _PairedProbeState:
    def __init__(self) -> None:
        self.samples = 0
        self.reference_close = 0.0

    @property
    def warmed_up(self) -> bool:
        return self.samples >= 2

    def seed(
        self,
        candles: Sequence[Candle],
        reference_candles: Sequence[Candle],
    ) -> None:
        assert len(candles) == len(reference_candles)
        assert all(
            candle.close_time == reference.close_time
            for candle, reference in zip(candles, reference_candles, strict=True)
        )
        self.samples = len(candles)
        if reference_candles:
            self.reference_close = reference_candles[-1].close

    def update(self, candle: Candle, reference_candle: Candle) -> dict[str, float]:
        assert candle.close_time == reference_candle.close_time
        self.samples += 1
        self.reference_close = reference_candle.close
        return {
            "reference_close": self.reference_close,
            "samples": float(self.samples),
        }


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


class _PairedStrategy(_Strategy):
    observed_market_data: ClassVar[list[dict[str, object]]] = []

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.required_indicators = [{"name": "PAIRED_PROBE", "params": {}, "timeframe": "4h"}]
        metadata.min_history = 1
        return metadata

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> None:
        del current_position
        type(self).observed_market_data.append(dict(market_data))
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


class _PairedFeed(_MultiTimeframeFeed):
    def __init__(
        self,
        execution: list[Candle],
        primary: list[Candle],
        reference: list[Candle],
    ) -> None:
        super().__init__(execution, primary)
        self._reference = reference
        self._reference_minutes = _minute_candles(reference)

    def candles(self, symbol: str, tf: str, up_to: datetime) -> list[Candle]:
        if symbol == "ETHUSDT":
            assert tf == "4h"
            return [candle for candle in self._reference if candle.close_time <= up_to]
        return super().candles(symbol, tf, up_to)

    def source_candles(
        self,
        symbol: str,
        range_start: datetime,
        range_end: datetime,
    ) -> tuple[Candle, ...]:
        if symbol == "ETHUSDT":
            return tuple(
                candle
                for candle in self._reference_minutes
                if range_start <= candle.open_time and candle.close_time <= range_end
            )
        return super().source_candles(symbol, range_start, range_end)


class _StrategyCatalog(StrategyRegistry):
    def get(self, strategy_id: str) -> dict[str, object]:
        assert strategy_id == "engine-fixture"
        return {
            "strategy_id": strategy_id,
            "class_name": _Strategy.__name__,
            "module_path": _Strategy.__module__,
            "is_active": True,
            "is_deprecated": False,
        }

    def list(self) -> list[dict[str, object]]:
        return [self.get("engine-fixture")]

    def register(self, strategy_id: str, meta: dict[str, object]) -> None:
        del strategy_id, meta
        raise PermissionError("read-only fixture")


class _ManagedPinStrategyCatalog(StrategyRegistry):
    def get(self, strategy_id: str) -> dict[str, object]:
        assert strategy_id == "managed-pin-fixture"
        return {
            "strategy_id": strategy_id,
            "class_name": _ManagedPinStrategy.__name__,
            "module_path": _ManagedPinStrategy.__module__,
            "is_active": True,
            "is_deprecated": False,
        }

    def list(self) -> list[dict[str, object]]:
        return [self.get("managed-pin-fixture")]

    def register(self, strategy_id: str, meta: dict[str, object]) -> None:
        del strategy_id, meta
        raise PermissionError("read-only fixture")


class _PatternStrategyCatalog(StrategyRegistry):
    def get(self, strategy_id: str) -> dict[str, object]:
        assert strategy_id == "pattern-fixture"
        return {
            "strategy_id": strategy_id,
            "class_name": _PatternStrategy.__name__,
            "module_path": _PatternStrategy.__module__,
            "is_active": True,
            "is_deprecated": False,
        }

    def list(self) -> list[dict[str, object]]:
        return [self.get("pattern-fixture")]

    def register(self, strategy_id: str, meta: dict[str, object]) -> None:
        del strategy_id, meta
        raise PermissionError("read-only fixture")


class _ReversalStrategy(_Strategy):
    """Exercise the §4.2 opposite-protection reversal contract."""

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> TradingSignal | None:
        candle = market_data["candle"]
        assert isinstance(candle, Candle)
        if candle.open_time == _BASE and current_position is None:
            return TradingSignal(
                symbol=candle.symbol,
                timestamp=candle.close_time,
                confidence=0.8,
                price=candle.close,
                stop_loss=candle.close - 1.0,
                take_profit=candle.close + 50.0,
                market_type=MarketType.FUTURES,
                leverage=1,
                reason="reversal-fixture-long",
                metadata={"fixture": True},
            )
        if (
            candle.open_time == _BASE + timedelta(hours=2)
            and current_position is not None
            and current_position.side is PositionSide.LONG
        ):
            return TradingSignal(
                symbol=candle.symbol,
                timestamp=candle.close_time,
                confidence=0.8,
                price=candle.close,
                stop_loss=candle.close + 1.0,
                take_profit=candle.close - 50.0,
                market_type=MarketType.FUTURES,
                leverage=1,
                reason="reversal-fixture-short",
                metadata={"fixture": True},
            )
        return None


class _ReversalStrategyCatalog(StrategyRegistry):
    def get(self, strategy_id: str) -> dict[str, object]:
        assert strategy_id == "reversal-fixture"
        return {
            "strategy_id": strategy_id,
            "class_name": _ReversalStrategy.__name__,
            "module_path": _ReversalStrategy.__module__,
            "is_active": True,
            "is_deprecated": False,
        }

    def list(self) -> list[dict[str, object]]:
        return [self.get("reversal-fixture")]

    def register(self, strategy_id: str, meta: dict[str, object]) -> None:
        del strategy_id, meta
        raise PermissionError("read-only fixture")


class _DailyStrategy(_Strategy):
    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.supported_timeframes = ["1d"]
        return metadata

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> TradingSignal | None:
        candle = market_data["candle"]
        assert isinstance(candle, Candle)
        evaluation_start = datetime(2026, 1, 1, tzinfo=UTC)
        if candle.open_time == evaluation_start and current_position is None:
            return TradingSignal(
                symbol=candle.symbol,
                timestamp=candle.close_time,
                confidence=0.8,
                price=candle.close,
                stop_loss=90.0,
                take_profit=130.0,
                market_type=MarketType.FUTURES,
                leverage=1,
                reason="daily-entry",
                metadata={"fixture": True},
            )
        if (
            candle.open_time == evaluation_start + timedelta(days=1)
            and current_position is not None
        ):
            return TradingSignal(
                symbol=candle.symbol,
                timestamp=candle.close_time,
                confidence=0.8,
                price=candle.close,
                stop_loss=None,
                take_profit=None,
                market_type=MarketType.FUTURES,
                leverage=1,
                reason="daily-exit",
                metadata={"fixture": True},
            )
        return None


class _DailyStrategyCatalog(StrategyRegistry):
    def get(self, strategy_id: str) -> dict[str, object]:
        assert strategy_id == "daily-fixture"
        return {
            "strategy_id": strategy_id,
            "class_name": _DailyStrategy.__name__,
            "module_path": _DailyStrategy.__module__,
            "is_active": True,
            "is_deprecated": False,
        }

    def list(self) -> list[dict[str, object]]:
        return [self.get("daily-fixture")]

    def register(self, strategy_id: str, meta: dict[str, object]) -> None:
        del strategy_id, meta
        raise PermissionError("read-only fixture")


def _manager() -> AdapterManager:
    plugins = InProcessStrategyRegistry()
    plugins.register("engine-fixture", _Strategy)
    return AdapterManager(
        _StrategyCatalog(), plugins, money_management_policies=registered_money_management()
    )


def _managed_pin_manager() -> AdapterManager:
    plugins = InProcessStrategyRegistry()
    plugins.register("managed-pin-fixture", _ManagedPinStrategy)
    return AdapterManager(
        _ManagedPinStrategyCatalog(),
        plugins,
        money_management_policies=registered_money_management(),
    )


def _pattern_manager() -> AdapterManager:
    plugins = InProcessStrategyRegistry()
    plugins.register("pattern-fixture", _PatternStrategy)
    return AdapterManager(
        _PatternStrategyCatalog(),
        plugins,
        money_management_policies=registered_money_management(),
    )


def _multi_timeframe_manager() -> AdapterManager:
    plugins = InProcessStrategyRegistry()
    plugins.register("multi-timeframe-fixture", _MultiTimeframeStrategy)
    return AdapterManager(
        _MultiTimeframeStrategyCatalog(),
        plugins,
        money_management_policies=registered_money_management(),
    )


def _paired_manager() -> AdapterManager:
    plugins = InProcessStrategyRegistry()
    plugins.register("paired-fixture", _PairedStrategy)
    return AdapterManager(
        _PairedStrategyCatalog(),
        plugins,
        money_management_policies=registered_money_management(),
    )


def _reversal_manager() -> AdapterManager:
    plugins = InProcessStrategyRegistry()
    plugins.register("reversal-fixture", _ReversalStrategy)
    return AdapterManager(
        _ReversalStrategyCatalog(),
        plugins,
        money_management_policies=registered_money_management(),
    )


def _daily_manager() -> AdapterManager:
    plugins = InProcessStrategyRegistry()
    plugins.register("daily-fixture", _DailyStrategy)
    return AdapterManager(
        _DailyStrategyCatalog(), plugins, money_management_policies=registered_money_management()
    )


class _VesselCatalog(StrategyRegistry):
    def get(self, strategy_id: str) -> dict[str, object]:
        assert strategy_id == VESSEL_STRATEGY_ID
        return {
            "strategy_id": strategy_id,
            "class_name": VesselReference.__name__,
            "module_path": VesselReference.__module__,
            "is_active": True,
            "is_deprecated": False,
        }

    def list(self) -> list[dict[str, object]]:
        return [self.get(VESSEL_STRATEGY_ID)]

    def register(self, strategy_id: str, meta: dict[str, object]) -> None:
        del strategy_id, meta
        raise PermissionError("read-only fixture")


class _LegacyModulePathVesselCatalog(_VesselCatalog):
    def get(self, strategy_id: str) -> dict[str, object]:
        return {
            **super().get(strategy_id),
            "module_path": "core_lib.strategy.adaptees.vessel_reference",
        }


def _vessel_manager() -> AdapterManager:
    plugins = InProcessStrategyRegistry()
    plugins.register(VESSEL_STRATEGY_ID, VesselReference)
    return AdapterManager(
        _VesselCatalog(), plugins, money_management_policies=registered_money_management()
    )


def test_vessel_registration_with_the_old_module_path_is_rejected() -> None:
    plugins = InProcessStrategyRegistry()
    plugins.register(VESSEL_STRATEGY_ID, VesselReference)
    manager = AdapterManager(
        _LegacyModulePathVesselCatalog(),
        plugins,
        money_management_policies=registered_money_management(),
    )

    with pytest.raises(
        ValueError,
        match="external catalog module_path does not match in-process Adaptee",
    ):
        manager.create(
            VESSEL_STRATEGY_ID,
            {"strategy_id": VESSEL_STRATEGY_ID, "params": {}},
        )


def _vessel_candles() -> list[Candle]:
    """Return 21 warm-up plus six gap-free hourly evaluation candles."""
    first = _BASE - timedelta(hours=21)
    candles = []
    for index in range(27):
        opened = first + timedelta(hours=index)
        open_price = 100.0 + index
        close = open_price + 0.5
        candles.append(
            Candle(
                symbol="BTCUSDT",
                exchange="binance",
                timeframe="1h",
                open_time=opened,
                close_time=opened + timedelta(hours=1),
                open=open_price,
                high=close + 0.25,
                low=open_price - 0.25,
                close=close,
                volume=100.0,
                quote_volume=10_000.0,
                trade_count=100,
            )
        )
    assert all(
        left.close_time == right.open_time
        for left, right in zip(candles, candles[1:], strict=False)
    )
    return candles


def _vessel_config(*, run_name: str = "vessel-dry-run") -> RunConfig:
    return RunConfig(
        run_name=run_name,
        strategy_id=VESSEL_STRATEGY_ID,
        params={},
        symbol="BTCUSDT",
        exchange="binance",
        timeframe="1h",
        market_type="futures",
        data_source="gap-free-fixture",
        start=_BASE,
        end=_BASE + timedelta(hours=6),
        initial_capital=Decimal("10000"),
        risk_per_trade=0.01,
        cost_values={
            "futures_taker_fee_rate": Decimal("0"),
            "futures_entry_slippage_rate": Decimal("0"),
            "exit_slippage_rate": Decimal("0"),
            "funding_fallback_rate": Decimal("0"),
        },
        profile_ref="vessel-reference-v1",
        seed=17,
    )


def _managed_pin_config() -> RunConfig:
    return RunConfig.model_validate(
        {
            "run_name": "managed-pin",
            "strategy_id": "managed-pin-fixture",
            "params": {},
            "symbol": "BTCUSDT",
            "exchange": "binance",
            "timeframe": "1h",
            "market_type": "futures",
            "data_source": "managed-pin-fixture",
            "start": _BASE,
            "end": _BASE + timedelta(hours=6),
            "initial_capital": Decimal("10000"),
            "risk_per_trade": 0.01,
            "cost_values": {
                "futures_taker_fee_rate": Decimal("0"),
                "futures_entry_slippage_rate": Decimal("0"),
                "exit_slippage_rate": Decimal("0"),
                "funding_fallback_rate": Decimal("0"),
            },
            "profile_ref": "engine-profile",
            "seed": 17,
            "money_management": {
                "mode": "turtle",
                "n_period": 20,
                "n_timeframe": "1d",
                "stop_n_multiple": 2.0,
                "leverage_cap": 10,
            },
        }
    )


def _managed_pin_candles() -> list[Candle]:
    """Return a fixed rising stream owned only by the managed Evidence pin."""
    first = _BASE - timedelta(hours=21)
    return [
        Candle(
            symbol="BTCUSDT",
            exchange="binance",
            timeframe="1h",
            open_time=first + timedelta(hours=index),
            close_time=first + timedelta(hours=index + 1),
            open=100.0 + index,
            high=100.75 + index,
            low=99.75 + index,
            close=100.5 + index,
            volume=100.0,
            quote_volume=10_000.0,
            trade_count=100,
        )
        for index in range(27)
    ]


def _turtle_daily_candles() -> list[Candle]:
    first = datetime(2025, 12, 11, tzinfo=UTC)
    candles = [
        Candle(
            symbol="BTCUSDT",
            exchange="binance",
            timeframe="1d",
            open_time=first + timedelta(days=index),
            close_time=first + timedelta(days=index + 1),
            open=100.0,
            high=101.0,
            low=99.0,
            close=100.0,
            volume=100.0,
            quote_volume=None,
            trade_count=None,
        )
        for index in range(21)
    ]
    candles.append(
        Candle(
            symbol="BTCUSDT",
            exchange="binance",
            timeframe="1d",
            open_time=datetime(2026, 1, 1, tzinfo=UTC),
            close_time=datetime(2026, 1, 2, tzinfo=UTC),
            open=100.0,
            high=1_000.0,
            low=1.0,
            close=500.0,
            volume=100.0,
            quote_volume=None,
            trade_count=None,
        )
    )
    return candles


def _vessel_engine(
    root: Path,
    catalog: _Catalog,
    *,
    prereg: Mapping[str, object] | None = None,
) -> Engine:
    candles = _vessel_candles()
    config = _vessel_config()
    costs = BacktestCostModel(config.cost_values)
    return Engine(
        _Feed(candles),
        BacktestBroker(costs),
        BacktestClock.from_candles(candles),
        costs,
        BacktestEvidenceSink(root),
        catalog,
        _vessel_manager(),
        prereg=_prereg() if prereg is None else prereg,
    )


class _Catalog(CatalogStore):
    def __init__(self) -> None:
        self.next_sequence = 1
        self.events: list[str] = []
        self.preregs: list[object] = []
        self.summaries: list[object] = []
        self.aggregates: dict[str, dict[str, object]] = {}
        self.runs: dict[str, Mapping[str, object]] = {}
        self.force_config_mismatch = False
        self.comparison_hash_override: str | None = None

    def register(self, run: object) -> str:
        assert isinstance(run, Mapping)
        self.events.append("register")
        sequence = self.next_sequence
        self.next_sequence += 1
        run_id = f"BT_20260101_{sequence:06d}_{run['run_name']}"
        self.runs[run_id] = dict(run)
        return run_id

    def save_prereg(self, prereg: object) -> None:
        self.events.append("prereg")
        self.preregs.append(prereg)

    def upsert_summary(self, summary: object) -> None:
        self.events.append("summary")
        self.summaries.append(summary)

    def record_harness_aggregate(
        self,
        run_id: str,
        *,
        oos_degradation: float | None,
        psr: float | None,
        harness_json: object,
    ) -> None:
        self.aggregates[run_id] = {
            "oos_degradation": oos_degradation,
            "psr": psr,
            "harness_json": harness_json,
        }

    def reconcile_orphaned(self) -> int:
        self.events.append("reconcile")
        return 0

    def determinism_reference(
        self,
        run_id: str,
        config_hash: str,
        source_data_hash: str,
        evidence_schema_version: str,
    ) -> DeterminismReference:
        current_matches = (
            self.runs[run_id]["config_hash"] == config_hash and not self.force_config_mismatch
        )
        self.runs[run_id] = {
            **self.runs[run_id],
            "source_data_hash": source_data_hash,
        }
        for summary in reversed(self.summaries):
            assert isinstance(summary, Mapping)
            previous_id = summary["run_id"]
            if (
                previous_id != run_id
                and self.runs[str(previous_id)]["config_hash"] == config_hash
                and self.runs[str(previous_id)].get("source_data_hash") == source_data_hash
                and self.runs[str(previous_id)]["evidence_schema_version"]
                == evidence_schema_version
            ):
                return DeterminismReference(
                    current_matches,
                    True,
                    True,
                    True,
                    str(previous_id),
                    self.comparison_hash_override or str(summary["evidence_hash"]),
                )
        same_config_run_exists = any(
            previous_id != run_id and self.runs[str(previous_id)]["config_hash"] == config_hash
            for summary in self.summaries
            if isinstance(summary, Mapping)
            for previous_id in (summary["run_id"],)
        )
        same_schema_run_exists = any(
            previous_id != run_id
            and self.runs[str(previous_id)]["config_hash"] == config_hash
            and self.runs[str(previous_id)]["evidence_schema_version"] == evidence_schema_version
            for summary in self.summaries
            if isinstance(summary, Mapping)
            for previous_id in (summary["run_id"],)
        )
        return DeterminismReference(
            current_matches,
            True,
            same_config_run_exists,
            same_schema_run_exists,
            None,
            None,
        )


class _Broker(BacktestBroker):
    def __init__(self, cost_model: BacktestCostModel) -> None:
        super().__init__(cost_model)
        self.call_order: list[str] = []
        self.fills: list[Fill] = []
        self.available_margins: list[Decimal | None] = []

    def configure_execution(
        self,
        decision_candle: Candle,
        history: list[Candle],
        *,
        fill_timing: str = "next_bar",
        risk_budget: Decimal | None = None,
        available_margin: Decimal | None = None,
        leverage: int = 1,
    ) -> None:
        self.call_order.append("configure")
        self.available_margins.append(available_margin)
        super().configure_execution(
            decision_candle,
            history,
            fill_timing=fill_timing,
            risk_budget=risk_budget,
            available_margin=available_margin,
            leverage=leverage,
        )

    def submit(self, request: OrderRequest) -> Fill:
        self.call_order.append("submit")
        fill = super().submit(request)
        self.fills.append(fill)
        return fill


def _config(*, run_name: str = "engine") -> RunConfig:
    return RunConfig(
        run_name=run_name,
        strategy_id="engine-fixture",
        params={},
        symbol="BTCUSDT",
        exchange="binance",
        timeframe="1h",
        market_type="futures",
        data_source="fixture",
        start=_BASE,
        end=_BASE + timedelta(hours=4),
        initial_capital=Decimal("10000"),
        risk_per_trade=0.01,
        cost_values={
            "futures_taker_fee_rate": Decimal("0"),
            "futures_entry_slippage_rate": Decimal("0"),
            "exit_slippage_rate": Decimal("0"),
            "funding_fallback_rate": Decimal("0"),
        },
        profile_ref="engine-profile",
    )


def _prereg() -> dict[str, object]:
    return {
        "hypothesis": "fixture should trade deterministically",
        "primary_metric": "pf",
        "success_threshold": 1.3,
        "failure_threshold": 1.0,
        "edge_distinguishable": True,
        "higher_is_better": True,
    }


def _engine(
    root: Path,
    catalog: _Catalog,
    brokers: list[_Broker],
    feeds: list[_Feed] | None = None,
    sinks: list[BacktestEvidenceSink] | None = None,
    *,
    candles: list[Candle] | None = None,
) -> Engine:
    history = _candles() if candles is None else candles
    costs = BacktestCostModel(_config().cost_values)
    broker = _Broker(costs)
    brokers.append(broker)
    feed = _Feed(history)
    if feeds is not None:
        feeds.append(feed)
    sink = BacktestEvidenceSink(root)
    if sinks is not None:
        sinks.append(sink)
    return Engine(
        feed,
        broker,
        BacktestClock.from_candles(history),
        costs,
        sink,
        catalog,
        _manager(),
        prereg=_prereg(),
    )


def _daily_engine(
    root: Path,
    catalog: _Catalog,
    sinks: list[BacktestEvidenceSink],
    *,
    funding_rate: Decimal = Decimal("0.001"),
    fee_rate: Decimal = Decimal("0"),
    cost_update: Mapping[str, Decimal] | None = None,
) -> tuple[Engine, RunConfig]:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    history_start = start - timedelta(days=9)
    candles = [
        Candle(
            symbol="BTCUSDT",
            exchange="binance",
            timeframe="1d",
            open_time=history_start + timedelta(days=index),
            close_time=history_start + timedelta(days=index + 1),
            open=100.0,
            high=105.0,
            low=95.0,
            close=100.0,
            volume=100.0,
            quote_volume=10_000.0,
            trade_count=10,
        )
        for index in range(12)
    ]
    config = RunConfig(
        run_name="daily",
        strategy_id="daily-fixture",
        params={},
        symbol="BTCUSDT",
        exchange="binance",
        timeframe="1d",
        market_type="futures",
        data_source="fixture",
        start=start,
        end=start + timedelta(days=3),
        initial_capital=Decimal("10000"),
        risk_per_trade=0.01,
        cost_values={
            "futures_taker_fee_rate": fee_rate,
            "futures_entry_slippage_rate": Decimal("0"),
            "exit_slippage_rate": Decimal("0"),
            "funding_fallback_rate": Decimal("0"),
            **(cost_update or {}),
        },
        profile_ref="engine-profile",
    )
    costs = BacktestCostModel(config.cost_values)
    sink = BacktestEvidenceSink(root)
    sinks.append(sink)
    return (
        Engine(
            _DailyFeed(candles, funding_rate=funding_rate),
            _Broker(costs),
            BacktestClock.from_candles(candles),
            costs,
            sink,
            catalog,
            _daily_manager(),
            prereg=_prereg(),
        ),
        config,
    )


def _reversal_candles() -> list[Candle]:
    prices = [
        *((100.0, 100.5, 99.5, 100.0) for _ in range(9)),
        (100.0, 100.5, 99.5, 100.0),
        (101.0, 102.0, 100.5, 101.5),
        (102.0, 103.0, 101.0, 102.5),
        (103.0, 103.8, 102.5, 103.5),
    ]
    return [
        Candle(
            symbol="BTCUSDT",
            exchange="binance",
            timeframe="1h",
            open_time=_BASE - timedelta(hours=9) + timedelta(hours=index),
            close_time=_BASE - timedelta(hours=8) + timedelta(hours=index),
            open=open_price,
            high=high,
            low=low,
            close=close,
            volume=100.0,
            quote_volume=10_000.0,
            trade_count=10,
        )
        for index, (open_price, high, low, close) in enumerate(prices)
    ]


def test_reversal_closes_then_enters_with_separate_once_only_costs_and_margin(
    tmp_path: Path,
) -> None:
    candles = _reversal_candles()
    config = RunConfig(
        run_name="reversal",
        strategy_id="reversal-fixture",
        params={},
        symbol="BTCUSDT",
        exchange="binance",
        timeframe="1h",
        market_type="futures",
        data_source="fixture",
        start=_BASE,
        end=_BASE + timedelta(hours=4),
        initial_capital=Decimal("10000"),
        risk_per_trade=0.01,
        cost_values={
            "futures_taker_fee_rate": Decimal("0.0004"),
            "futures_entry_slippage_rate": Decimal("0"),
            "exit_slippage_rate": Decimal("0"),
            "funding_fallback_rate": Decimal("0"),
        },
        profile_ref="engine-profile",
    )
    costs = BacktestCostModel(config.cost_values)
    broker = _Broker(costs)
    result = Engine(
        _Feed(candles),
        broker,
        BacktestClock.from_candles(candles),
        costs,
        BacktestEvidenceSink(tmp_path),
        _Catalog(),
        _reversal_manager(),
        prereg=_prereg(),
    ).run(config)

    assert result.integrity_status == "passed"
    assert len(broker.fills) == 4
    assert broker.fills[2].qty_truncated is True
    cash_before_exit = broker.available_margins[1]
    cash_after_exit = broker.available_margins[2]
    assert cash_before_exit is not None
    assert cash_after_exit is not None
    assert cash_after_exit > cash_before_exit
    reverse_entry = broker.fills[2]
    amount_quantum = Decimal("0.00000001")
    reverse_notional = (reverse_entry.price * reverse_entry.quantity).quantize(amount_quantum)
    reverse_requirement = (reverse_notional + reverse_entry.fee * 2).quantize(amount_quantum)
    next_notional = (reverse_entry.price * (reverse_entry.quantity + amount_quantum)).quantize(
        amount_quantum
    )
    next_fee = (next_notional * Decimal("0.0004")).quantize(amount_quantum)
    next_requirement = (next_notional + next_fee * 2).quantize(amount_quantum)
    assert reverse_requirement <= cash_after_exit < next_requirement

    with sqlite3.connect(result.evidence_path) as connection:
        assert connection.execute(
            """
            SELECT action, intended_side
            FROM DECISION
            WHERE action IN ('enter', 'reverse')
            ORDER BY decision_id
            """
        ).fetchall() == [("enter", "LONG"), ("reverse", "SHORT")]
        reversal = connection.execute(
            """
            SELECT decision_id, decision_ts
            FROM DECISION
            WHERE action = 'reverse'
            """
        ).fetchone()
        assert reversal is not None
        reversal_id, decision_ts = reversal
        reversal_fills = connection.execute(
            """
            SELECT execution_ts, reduce_only, position_side, exit_reason
            FROM EXECUTION
            WHERE decision_id = ?
            ORDER BY execution_id
            """,
            (reversal_id,),
        ).fetchall()
        assert len(reversal_fills) == 2
        execution_ts = reversal_fills[0][0]
        assert reversal_fills == [
            (execution_ts, 1, "LONG", "REVERSAL"),
            (execution_ts, 0, "SHORT", None),
        ]
        assert decision_ts < execution_ts

        trades = connection.execute(
            """
            SELECT t.exit_reason, t.total_fee, entry.fee + exit.fee,
                   t.net_pnl,
                   t.gross_pnl - t.total_fee - t.slippage
                       - t.funding_cost - t.liquidation_penalty
            FROM TRADE AS t
            JOIN EXECUTION AS entry ON entry.execution_id = t.entry_execution_id
            JOIN EXECUTION AS exit ON exit.execution_id = t.exit_execution_id
            ORDER BY t.trade_id
            """
        ).fetchall()
        assert [row[0] for row in trades] == ["REVERSAL", "END_OF_DATA"]
        assert all(total_fee == execution_fees for _, total_fee, execution_fees, _, _ in trades)
        assert all(net_pnl == recomputed_net for *_, net_pnl, recomputed_net in trades)
        assert connection.execute(
            "SELECT min(cash_balance) >= 0 FROM PORTFOLIO_PNL"
        ).fetchone() == (1,)
        assert dict(
            connection.execute("SELECT check_name, passed FROM INTEGRITY_CHECK").fetchall()
        ) == {
            "accounting_identity": 1,
            "timestamp_order": 1,
            "cost_once": 1,
            "net_of_cost": 1,
            "deterministic": 1,
            "evidence_complete": 1,
        }


def test_engine_defaults_come_from_installed_package_metadata(tmp_path: Path) -> None:
    engine = _engine(tmp_path, _Catalog(), [])

    assert engine.engine_version == version("backtest-service")
    assert engine.core_lib_version == version("core-lib")


def test_engine_evidence_profile_ref_matches_declared_strategy_profile_id(
    tmp_path: Path,
) -> None:
    declared_profile_id = _Strategy.get_metadata().profile.id
    config = _config()
    assert config.profile_ref == declared_profile_id

    result = _engine(tmp_path, _Catalog(), []).run(config)

    with sqlite3.connect(result.evidence_path) as connection:
        profile_ref, profile_json = connection.execute(
            "SELECT profile_ref, strategy_profile_json FROM BACKTEST_RUN_LOCAL"
        ).fetchone()
    assert profile_ref == declared_profile_id
    assert json.loads(profile_json)["id"] == declared_profile_id


def test_engine_orders_configure_before_submit_and_persists_timing(
    tmp_path: Path,
) -> None:
    catalog = _Catalog()
    brokers: list[_Broker] = []
    feeds: list[_Feed] = []
    result = _engine(tmp_path, catalog, brokers, feeds).run(_config())

    broker = brokers[0]
    assert broker.call_order == ["configure", "submit", "configure", "submit"]
    assert [fill.timestamp for fill in broker.fills] == [
        _BASE + timedelta(hours=1, milliseconds=1),
        _BASE + timedelta(hours=3, milliseconds=1),
    ]
    with sqlite3.connect(result.evidence_path) as connection:
        order_rows = connection.execute(
            """
            SELECT s.feature_ts, d.decision_ts, e.execution_ts
            FROM SIGNAL AS s
            JOIN DECISION AS d ON d.signal_id = s.signal_id
            JOIN EXECUTION AS e ON e.decision_id = d.decision_id
            ORDER BY e.execution_id
            """
        ).fetchall()
        assert order_rows
        assert all(feature <= decision < execution for feature, decision, execution in order_rows)
        checks = dict(
            connection.execute("SELECT check_name, passed FROM INTEGRITY_CHECK").fetchall()
        )
        assert checks == {
            "accounting_identity": 1,
            "timestamp_order": 1,
            "cost_once": 1,
            "net_of_cost": 1,
            "deterministic": 1,
            "evidence_complete": 1,
        }
        assert connection.execute("SELECT COUNT(*) FROM DRAWDOWN_RUNUP_EPISODE").fetchone()[0] >= 1
        assert connection.execute("SELECT COUNT(*) FROM INDICATOR_DEFINITION").fetchone() == (1,)
        assert connection.execute("SELECT COUNT(*) FROM INDICATOR_SNAPSHOT").fetchone() == (4,)
        assert connection.execute(
            """
            SELECT COUNT(*)
            FROM TRADE_FEATURE_SNAPSHOT
            WHERE features_json <> '{}'
            """
        ).fetchone() == (4,)
        assert connection.execute(
            """
            SELECT COUNT(*)
            FROM SOURCE_DATA_SNAPSHOT
            WHERE source_kind = 'funding'
            """
        ).fetchone() == (1,)
        prereg = json.loads(
            connection.execute("SELECT prereg_json FROM BACKTEST_RUN_LOCAL").fetchone()[0]
        )
        assert "data_quality_criteria" not in prereg
        criteria = json.loads(
            connection.execute(
                "SELECT data_quality_criteria_json FROM BACKTEST_RUN_LOCAL"
            ).fetchone()[0]
        )
        assert criteria == {
            "min_coverage_ratio": 0.95,
            "max_consecutive_gap_seconds": 86_400,
        }
    assert result.integrity_status == "passed"
    assert feeds[0].candle_calls == 2
    assert catalog.events == ["reconcile", "register", "prereg", "summary"]


def test_declared_source_gap_passes_but_an_evidence_record_gap_fails(
    tmp_path: Path,
) -> None:
    history = [candle for candle in _candles() if candle.open_time != _BASE + timedelta(hours=1)]
    catalog = _Catalog()
    brokers: list[_Broker] = []
    sinks: list[BacktestEvidenceSink] = []

    result = _engine(
        tmp_path,
        catalog,
        brokers,
        sinks=sinks,
        candles=history,
    ).run(_config())

    assert result.integrity_status == "passed"
    sink = sinks[0]
    gap_count, note = sink.connection.execute(
        """
        SELECT gap_count, note
        FROM SOURCE_DATA_SNAPSHOT
        WHERE source_kind = 'ohlcv' AND timeframe = '1h'
        """
    ).fetchone()
    gap_evidence = json.loads(note)
    assert gap_count == 1
    assert gap_evidence["normal_gap_count"] == 1
    assert gap_evidence["evaluation_grid_gap_count"] == 1
    # Three evaluated bars plus the terminal row that carries the equity remaining
    # after the run closes what it still held.
    assert sink.connection.execute("SELECT COUNT(*) FROM PORTFOLIO_PNL").fetchone() == (4,)
    assert sink.connection.execute(
        "SELECT action, skip_reason FROM DECISION ORDER BY decision_id"
    ).fetchall() == [("skip", "next_candle_gap")]
    assert sink.connection.execute("SELECT COUNT(*) FROM EXECUTION").fetchone() == (0,)
    summary = cast(Mapping[str, object], catalog.summaries[-1])
    assert summary["data_coverage_ratio"] == 0.75
    assert summary["max_consecutive_gap_seconds"] == 3600
    assert summary["data_coverage_passed"] is False
    assert result.decision.route == "retest"

    sink.connection.execute(
        "DELETE FROM PORTFOLIO_PNL WHERE ts = ?",
        (int((_BASE + timedelta(hours=3)).timestamp() * 1_000),),
    )
    sink.connection.commit()
    audit = sink.audit(require_eval_decision=True)

    assert audit["evidence_complete"] is False
    assert sink.integrity_details["evidence_complete"]["grid_failures"] == [
        "portfolio_grid_mismatch:expected=3:actual=2:declared_gaps=1"
    ]


def test_execution_lag_over_one_timeframe_fails_timestamp_integrity(
    tmp_path: Path,
) -> None:
    catalog = _Catalog()
    sinks: list[BacktestEvidenceSink] = []
    _engine(tmp_path, catalog, [], sinks=sinks).run(_config())
    sink = sinks[0]
    sink.connection.execute(
        "UPDATE EXECUTION SET execution_ts = execution_ts + ? WHERE execution_id = 1",
        (2 * 60 * 60 * 1_000,),
    )
    sink.connection.commit()

    assert sink.audit()["timestamp_order"] is False
    failures = cast(
        Sequence[Sequence[object]],
        sink.integrity_details["timestamp_order"]["failures"],
    )
    assert any(failure[0] == "execution_lag" for failure in failures)


def test_open_position_is_closed_before_unobservable_gap_boundaries(
    tmp_path: Path,
) -> None:
    history = [candle for candle in _candles() if candle.open_time != _BASE + timedelta(hours=2)]
    sinks: list[BacktestEvidenceSink] = []
    result = _engine(
        tmp_path,
        _Catalog(),
        [],
        sinks=sinks,
        candles=history,
    ).run(_config())

    assert result.integrity_status == "passed"
    sink = sinks[0]
    assert sink.connection.execute(
        """
        SELECT exit_reason, execution_ts - decision_ts
        FROM EXECUTION
        JOIN DECISION USING (decision_id)
        WHERE exit_reason = 'DATA_GAP'
        """
    ).fetchone() == ("DATA_GAP", 1)
    assert sink.connection.execute("SELECT COUNT(*) FROM FUNDING_SETTLEMENT").fetchone() == (0,)


def test_crypto_data_snapshot_rejects_origin_query_divergence(tmp_path: Path) -> None:
    config = _config().model_copy(update={"data_source": "crypto_data.ohlcv_futures"})
    costs = BacktestCostModel(config.cost_values)
    history = _candles()
    engine = Engine(
        _OriginMismatchFeed(history),
        _Broker(costs),
        BacktestClock.from_candles(history),
        costs,
        BacktestEvidenceSink(tmp_path),
        _Catalog(),
        _manager(),
        prereg=_prereg(),
    )

    with pytest.raises(
        ValueError,
        match="1m OHLCV Evidence diverges from independent origin query",
    ):
        engine.run(config)


def test_engine_hash_parity_uses_different_catalog_run_ids(tmp_path: Path) -> None:
    catalog = _Catalog()
    brokers: list[_Broker] = []

    first = _engine(tmp_path / "one", catalog, brokers).run(_config())
    second = _engine(tmp_path / "two", catalog, brokers).run(_config())

    assert first.run_id != second.run_id
    assert Path(first.evidence_path).name == f"{first.run_id}.sqlite"
    assert Path(second.evidence_path).name == f"{second.run_id}.sqlite"
    with sqlite3.connect(first.evidence_path) as connection:
        assert connection.execute("SELECT run_id FROM BACKTEST_RUN_LOCAL").fetchone() == (
            first.run_id,
        )
    assert first.evidence_hash == second.evidence_hash
    with sqlite3.connect(first.evidence_path) as connection:
        detail = connection.execute(
            """
            SELECT detail_json
            FROM INTEGRITY_CHECK
            WHERE check_name = 'deterministic'
            """
        ).fetchone()[0]
        assert '"status":"no_prior_config_run"' in detail
    with sqlite3.connect(second.evidence_path) as connection:
        detail = connection.execute(
            """
            SELECT detail_json
            FROM INTEGRITY_CHECK
            WHERE check_name = 'deterministic'
            """
        ).fetchone()[0]
        assert '"status":"matched"' in detail


def test_same_config_with_different_source_is_not_a_determinism_target(
    tmp_path: Path,
) -> None:
    catalog = _Catalog()
    brokers: list[_Broker] = []
    first = _engine(tmp_path / "one", catalog, brokers).run(_config())
    changed = _candles()
    original = changed[0]
    changed[0] = replace(
        original,
        open=original.open + 0.25,
        high=original.high + 0.25,
        low=original.low + 0.25,
        close=original.close + 0.25,
    )

    second = _engine(
        tmp_path / "two",
        catalog,
        brokers,
        candles=changed,
    ).run(_config())

    assert first.evidence_hash != second.evidence_hash
    assert first.integrity_status == second.integrity_status == "passed"
    assert (
        catalog.runs[first.run_id]["source_data_hash"]
        != catalog.runs[second.run_id]["source_data_hash"]
    )
    with sqlite3.connect(second.evidence_path) as connection:
        passed, detail = connection.execute(
            """
            SELECT passed, detail_json
            FROM INTEGRITY_CHECK
            WHERE check_name = 'deterministic'
            """
        ).fetchone()
    assert passed == 1
    assert '"status":"source_changed"' in detail


def test_different_evidence_schema_is_not_a_determinism_target(
    tmp_path: Path,
) -> None:
    catalog = _Catalog()
    brokers: list[_Broker] = []
    first = _engine(tmp_path / "one", catalog, brokers).run(_config())
    catalog.runs[first.run_id] = {
        **catalog.runs[first.run_id],
        "evidence_schema_version": "1.4.0",
    }

    second = _engine(tmp_path / "two", catalog, brokers).run(_config())

    assert second.integrity_status == "passed"
    with sqlite3.connect(second.evidence_path) as connection:
        passed, detail_json = connection.execute(
            """
            SELECT passed, detail_json
            FROM INTEGRITY_CHECK
            WHERE check_name = 'deterministic'
            """
        ).fetchone()
    detail = json.loads(detail_json)
    assert passed == 1
    assert detail["status"] == "evidence_schema_changed"
    assert detail["comparison_hash"] is None
    assert detail["same_config_run_exists"] is True
    assert detail["same_schema_run_exists"] is False


def test_vessel_reference_end_to_end_dry_run_is_complete_and_deterministic(
    tmp_path: Path,
) -> None:
    """Exercise the first real Adaptee over an explicitly gap-free fixture."""
    assert VesselReference.get_metadata().min_history == 1
    catalog = _Catalog()
    first_prereg = _prereg()
    second_prereg = {
        **first_prereg,
        "hypothesis": "same criteria, independently reworded declaration",
    }
    first = _vessel_engine(
        tmp_path / "first",
        catalog,
        prereg=first_prereg,
    ).run(_vessel_config())
    second = _vessel_engine(
        tmp_path / "second",
        catalog,
        prereg=second_prereg,
    ).run(_vessel_config())

    assert first.run_id != second.run_id
    assert first.evidence_hash == second.evidence_hash
    assert first.integrity_status == second.integrity_status == "passed"
    with sqlite3.connect(first.evidence_path) as connection:
        local = connection.execute(
            """
            SELECT resolved_indicators_json, warmup_candles
            FROM BACKTEST_RUN_LOCAL
            """
        ).fetchone()
        assert local is not None
        assert local[1] == 21
        assert '"ATR"' in local[0]
        assert connection.execute("SELECT COUNT(*) FROM TRADE").fetchone() == (1,)
        assert connection.execute("SELECT COUNT(*) FROM INDICATOR_SNAPSHOT").fetchone() == (18,)
        # Six evaluated bars plus the terminal equity row.
        assert connection.execute("SELECT COUNT(*) FROM PORTFOLIO_PNL").fetchone() == (7,)
        snapshots = connection.execute(
            """
            SELECT indicator_key, value
            FROM INDICATOR_SNAPSHOT
            ORDER BY snapshot_seq
            """
        ).fetchall()
        assert [key for key, _ in snapshots] == [
            key
            for _ in range(6)
            for key in ("atr:period=14@1h", "ema:period=21@1h", "ema:period=9@1h")
        ]
        assert [value for _, value in snapshots] == pytest.approx(
            [
                1.2401296056108868,
                111.5,
                117.5,
                1.2408346337815377,
                112.5,
                118.5,
                1.241489302797142,
                113.5,
                119.5,
                1.2420972097402034,
                114.5,
                120.5,
                1.2426616947587603,
                115.5,
                121.5,
                1.243185859418849,
                116.5,
                122.5,
            ]
        )
        assert connection.execute(
            "SELECT DISTINCT computation_mode FROM INDICATOR_DEFINITION"
        ).fetchall() == [("incremental",)]
    with sqlite3.connect(second.evidence_path) as connection:
        detail = json.loads(
            connection.execute(
                """
                SELECT detail_json
                FROM INTEGRITY_CHECK
                WHERE check_name = 'deterministic'
                """
            ).fetchone()[0]
        )
        assert detail["status"] == "matched"
        assert detail["comparison_run_id"] == first.run_id


def test_vessel_legacy_money_fields_move_before_backtest_execution(
    tmp_path: Path,
) -> None:
    raw = _vessel_config(run_name="vessel-legacy-manual").model_dump()
    raw.pop("money_management")
    raw["params"] = {
        "leverage": 3,
        "reward_risk": 2.5,
        "atr_stop_multiple": 1.5,
    }
    config = RunConfig.model_validate(raw)

    assert config.params == {}
    assert config.money_management.model_dump() == {
        "mode": "manual",
        "leverage": 3,
        "reward_risk": 2.5,
        "atr_stop_multiple": 1.5,
    }

    result = _vessel_engine(tmp_path, _Catalog()).run(config)

    with sqlite3.connect(result.evidence_path) as connection:
        params_json, submitted_json, warmup_candles = connection.execute(
            """
            SELECT params_json, submitted_money_management_json, warmup_candles
            FROM BACKTEST_RUN_LOCAL
            """
        ).fetchone()
    params = json.loads(params_json)
    assert set(params) == {"_money_management"}
    assert json.loads(submitted_json) == {
        "mode": "manual",
        "leverage": 3,
        "reward_risk": 2.5,
        "atr_stop_multiple": 1.5,
    }
    assert warmup_candles == 21


def test_vessel_reference_entry_and_exit_timing_and_direction_are_characterized(
    tmp_path: Path,
) -> None:
    result = _vessel_engine(tmp_path, _Catalog()).run(_vessel_config())

    with sqlite3.connect(result.evidence_path) as connection:
        decisions = connection.execute(
            """
            SELECT decision_ts, action, intended_side, planned_execution_ts, skip_reason
            FROM DECISION
            ORDER BY decision_id
            """
        ).fetchall()
        executions = connection.execute(
            """
            SELECT execution_ts, side, position_side, reduce_only, exit_reason
            FROM EXECUTION
            ORDER BY execution_id
            """
        ).fetchall()

    assert decisions == [
        (1767232800000, "enter", "LONG", 1767232800001, None),
        (1767236400000, "skip", None, None, "vessel-ema-regime-intact"),
        (1767240000000, "skip", None, None, "vessel-ema-regime-intact"),
        (1767243600000, "skip", None, None, "vessel-ema-regime-intact"),
        (1767247200000, "skip", None, None, "vessel-ema-regime-intact"),
        (1767247200000, "exit", "LONG", 1767250800000, None),
        (1767250800000, "skip", None, None, "end_of_data"),
    ]
    assert executions == [
        (1767232800001, "BUY", "LONG", 0, None),
        (1767250800000, "SELL", "LONG", 1, "TAKE_PROFIT"),
    ]


def test_vessel_hold_decision_is_recorded_in_evidence(tmp_path: Path) -> None:
    result = _vessel_engine(tmp_path, _Catalog()).run(_vessel_config())

    with sqlite3.connect(result.evidence_path) as connection:
        holds = connection.execute(
            """
            SELECT decision_ts, action, skip_reason, signal_id
            FROM DECISION
            WHERE skip_reason = 'vessel-ema-regime-intact'
            ORDER BY decision_id
            """
        ).fetchall()

    assert holds == [
        (1767236400000, "skip", "vessel-ema-regime-intact", None),
        (1767240000000, "skip", "vessel-ema-regime-intact", None),
        (1767243600000, "skip", "vessel-ema-regime-intact", None),
        (1767247200000, "skip", "vessel-ema-regime-intact", None),
    ]


def test_vessel_turtle_uses_only_prior_finalized_daily_n_and_records_plan(
    tmp_path: Path,
) -> None:
    """Keep the current incomplete daily candle out of Turtle sizing Evidence."""
    config = RunConfig.model_validate(
        {
            **_vessel_config(run_name="vessel-turtle").model_dump(),
            "money_management": {
                "mode": "turtle",
                "n_period": 20,
                "n_timeframe": "1d",
                "stop_n_multiple": 2.0,
                "leverage_cap": 10,
            },
        }
    )
    candles = _vessel_candles()
    costs = BacktestCostModel(config.cost_values)
    result = Engine(
        _TurtleDailyFeed(candles, _turtle_daily_candles()),
        BacktestBroker(costs),
        BacktestClock.from_candles(candles),
        costs,
        BacktestEvidenceSink(tmp_path),
        _Catalog(),
        _vessel_manager(),
        prereg=_prereg(),
    ).run(config)

    with sqlite3.connect(result.evidence_path) as connection:
        (
            params_json,
            submitted_money_management_json,
            money_management_json,
            indicators_json,
        ) = connection.execute(
            """
            SELECT params_json, submitted_money_management_json,
                   money_management_json, resolved_indicators_json
            FROM BACKTEST_RUN_LOCAL
            """
        ).fetchone()
        params = json.loads(params_json)
        assert params["_money_management"]["policy_id"] == "turtle"
        assert params["_money_management"]["policy_version"] == "1.0.0"
        assert json.loads(submitted_money_management_json)["mode"] == "turtle"
        assert json.loads(money_management_json) == params["_money_management"]
        assert json.loads(indicators_json) == [
            {
                "name": "EMA",
                "params": {"period": 21},
                "timeframe": "1h",
                "version": "1.0.0",
            },
            {
                "name": "EMA",
                "params": {"period": 9},
                "timeframe": "1h",
                "version": "1.0.0",
            },
            {
                "name": "TURTLE_N",
                "params": {"period": 20},
                "timeframe": "1d",
                "version": "1.0.0",
            },
        ]
        signal = connection.execute(
            """
            SELECT decision_ts, stop_loss, take_profit, leverage, metadata_json
            FROM SIGNAL
            WHERE derived_intent = 'enter'
            """
        ).fetchone()
        assert signal is not None
        decision_ts, stop_loss, take_profit, leverage, metadata_json = signal
        metadata = json.loads(metadata_json)["money_management"]
        expected_timestamp, expected_n = max(
            item
            for item in turtle_n_series(_turtle_daily_candles(), period=20)
            if int(item[0].timestamp() * 1_000) <= decision_ts
        )
        assert stop_loss == pytest.approx(117.5)
        assert take_profit is None
        assert leverage == 1
        assert metadata["volatility"] == expected_n == 2.0
        assert metadata["stop_distance"] == 4.0
        assert metadata["requested_quantity"] == 25.0
        assert metadata["initial_risk_amount"] == 100.0
        assert datetime.fromisoformat(metadata["volatility_timestamp"]) == expected_timestamp
        assert connection.execute("SELECT COUNT(*) FROM INDICATOR_SNAPSHOT").fetchone() == (12,)


def test_resolved_manual_policy_has_stable_config_and_evidence_hash(
    tmp_path: Path,
) -> None:
    """Keep omitted defaults and explicit defaults reproducibly equivalent."""
    base = _vessel_config().model_dump()
    compact = RunConfig.model_validate(
        {
            **base,
            "run_name": "manual-compact",
            "money_management": {"mode": "manual"},
        }
    )
    explicit = RunConfig.model_validate(
        {
            **base,
            "run_name": "manual-explicit",
            "money_management": {
                "mode": "manual",
                "leverage": 1,
                "reward_risk": 2.0,
                "atr_stop_multiple": 2.0,
            },
        }
    )
    catalog = _Catalog()
    first = _vessel_engine(tmp_path / "compact", catalog).run(compact)
    second = _vessel_engine(tmp_path / "explicit", catalog).run(explicit)

    assert catalog.runs[first.run_id]["config_hash"] == catalog.runs[second.run_id]["config_hash"]
    assert first.evidence_hash == second.evidence_hash
    with sqlite3.connect(first.evidence_path) as connection:
        submitted = json.loads(
            connection.execute(
                "SELECT submitted_money_management_json FROM BACKTEST_RUN_LOCAL"
            ).fetchone()[0]
        )
    with sqlite3.connect(second.evidence_path) as connection:
        explicit_submitted = json.loads(
            connection.execute(
                "SELECT submitted_money_management_json FROM BACKTEST_RUN_LOCAL"
            ).fetchone()[0]
        )
    assert submitted == {"mode": "manual"}
    assert explicit_submitted == {
        "mode": "manual",
        "leverage": 1,
        "reward_risk": 2.0,
        "atr_stop_multiple": 2.0,
    }


def test_deterministic_check_fails_on_catalog_config_or_previous_hash_mismatch(
    tmp_path: Path,
) -> None:
    catalog = _Catalog()
    brokers: list[_Broker] = []
    first = _engine(tmp_path / "one", catalog, brokers).run(_config())
    assert first.integrity_status == "passed"

    catalog.comparison_hash_override = "f" * 64
    second = _engine(tmp_path / "two", catalog, brokers).run(_config())
    assert second.integrity_status == "diagnostic_only"
    assert (
        catalog.runs[first.run_id]["source_data_hash"]
        == catalog.runs[second.run_id]["source_data_hash"]
    )
    with sqlite3.connect(second.evidence_path) as connection:
        passed, detail = connection.execute(
            """
            SELECT passed, detail_json
            FROM INTEGRITY_CHECK
            WHERE check_name = 'deterministic'
            """
        ).fetchone()
        assert passed == 0
        assert '"status":"mismatched"' in detail

    catalog.comparison_hash_override = None
    catalog.force_config_mismatch = True
    third = _engine(tmp_path / "three", catalog, brokers).run(_config())
    assert third.integrity_status == "diagnostic_only"
    with sqlite3.connect(third.evidence_path) as connection:
        detail = connection.execute(
            """
            SELECT detail_json
            FROM INTEGRITY_CHECK
            WHERE check_name = 'deterministic'
            """
        ).fetchone()[0]
        assert '"catalog_config_matches":false' in detail


def test_missing_minute_source_snapshot_fails_evidence_completeness(
    tmp_path: Path,
) -> None:
    sinks: list[BacktestEvidenceSink] = []
    _engine(tmp_path, _Catalog(), [], sinks=sinks).run(_config())
    sink = sinks[0]
    sink.connection.execute("DELETE FROM SOURCE_DATA_SNAPSHOT WHERE timeframe = '1m'")
    sink.connection.commit()

    assert sink.audit(require_eval_decision=True)["evidence_complete"] is False
    source_failures = cast(
        Sequence[str],
        sink.integrity_details["evidence_complete"]["source_failures"],
    )
    assert "minute_ohlcv_snapshot_count" in source_failures


def test_missing_ohlcv_origin_contract_fails_evidence_completeness(
    tmp_path: Path,
) -> None:
    sinks: list[BacktestEvidenceSink] = []
    _engine(tmp_path, _Catalog(), [], sinks=sinks).run(_config())
    sink = sinks[0]
    sink.connection.execute("UPDATE SOURCE_DATA_SNAPSHOT SET note = NULL WHERE timeframe = '1m'")
    sink.connection.commit()

    assert sink.audit(require_eval_decision=True)["evidence_complete"] is False
    source_failures = cast(
        Sequence[str],
        sink.integrity_details["evidence_complete"]["source_failures"],
    )
    assert any(failure.startswith("ohlcv_gap_contract_missing:") for failure in source_failures)


def test_integrity_audit_is_fail_closed_for_grid_indicator_source_and_slippage(
    tmp_path: Path,
) -> None:
    catalog = _Catalog()
    brokers: list[_Broker] = []
    sinks: list[BacktestEvidenceSink] = []
    _engine(tmp_path, catalog, brokers, sinks=sinks).run(_config())
    sink = sinks[0]

    sink.connection.execute("UPDATE EXECUTION SET slippage = 100 WHERE execution_id = 1")
    sink.connection.execute(
        """
        UPDATE TRADE
        SET slippage = 100, net_pnl = net_pnl - 100
        WHERE trade_id = 1
        """
    )
    sink.connection.execute(
        """
        DELETE FROM INDICATOR_SNAPSHOT
        WHERE snapshot_seq = (SELECT min(snapshot_seq) FROM INDICATOR_SNAPSHOT)
        """
    )
    sink.connection.execute("DELETE FROM SOURCE_DATA_SNAPSHOT WHERE source_kind = 'funding'")
    # Remove an evaluated bar's equity row rather than the terminal one: the terminal
    # row sits outside the bar grid, so dropping it would leave the grid intact and the
    # check would have nothing to catch.
    sink.connection.execute(
        """
        DELETE FROM PORTFOLIO_PNL
        WHERE equity_seq = (SELECT max(equity_seq) - 1 FROM PORTFOLIO_PNL)
        """
    )
    sink.connection.commit()

    audit = sink.audit(require_eval_decision=True)
    assert audit["cost_once"] is False
    assert audit["evidence_complete"] is False
    details = sink.integrity_details
    assert details["cost_once"]["slippage_failure_count"] == 1
    complete = details["evidence_complete"]
    assert complete["grid_failures"]
    assert complete["indicator_failures"]
    assert complete["source_failures"]


def test_indicator_mode_changes_selection_and_longest_history_owns_warmup(
    tmp_path: Path,
) -> None:
    catalog = _Catalog()
    brokers: list[_Broker] = []
    oldest = _candles()[0]
    extended_history = [
        replace(
            oldest,
            open_time=oldest.open_time - timedelta(hours=offset),
            close_time=oldest.close_time - timedelta(hours=offset),
        )
        for offset in range(12, 0, -1)
    ] + _candles()
    explicit = RunConfig.model_validate(
        {
            **_config().model_dump(),
            "indicator_mode": "explicit",
            "explicit_indicators": [
                {"name": "EMA", "params": {"period": 9}},
                {"name": "EMA", "params": {"period": 21}},
            ],
        }
    )
    result = _engine(
        tmp_path / "explicit",
        catalog,
        brokers,
        candles=extended_history,
    ).run(explicit)
    with sqlite3.connect(result.evidence_path) as connection:
        resolved_json, warmup_candles = connection.execute(
            """
            SELECT resolved_indicators_json, warmup_candles
            FROM BACKTEST_RUN_LOCAL
            """
        ).fetchone()
        assert json.loads(resolved_json) == [
            {"name": "EMA", "params": {"period": 21}, "timeframe": "1h", "version": "1.0.0"},
            {"name": "EMA", "params": {"period": 9}, "timeframe": "1h", "version": "1.0.0"},
        ]
        assert warmup_candles == 21

    insufficient = RunConfig.model_validate(
        {
            **_config().model_dump(),
            "indicator_mode": "explicit",
            "explicit_indicators": [
                {"name": "EMA", "params": {"period": 9}},
                {"name": "EMA", "params": {"period": 21}},
            ],
        }
    )
    with pytest.raises(ValueError, match="requires 21"):
        _engine(tmp_path / "insufficient", catalog, brokers).run(insufficient)

    all_indicators = RunConfig.model_validate({**_config().model_dump(), "indicator_mode": "all"})
    with pytest.raises(ValueError, match="reference_symbol is required"):
        _engine(tmp_path / "all", catalog, brokers).run(all_indicators)


def test_patternless_strategy_keeps_resolved_indicators_and_values_unchanged(
    tmp_path: Path,
) -> None:
    catalog = _Catalog()
    brokers: list[_Broker] = []
    values = _candles()

    result = _engine(tmp_path, catalog, brokers, candles=values).run(
        _config(run_name="patternless-regression")
    )

    spec = DEFAULT_REGISTRY.get("EMA", {"period": 9})
    state = spec.make_state()
    state.seed(values[:9])
    expected_values = [state.update(candle) for candle in values[9:]]
    with sqlite3.connect(result.evidence_path) as connection:
        (resolved_indicators_json,) = connection.execute(
            "SELECT resolved_indicators_json FROM BACKTEST_RUN_LOCAL"
        ).fetchone()
        assert (
            resolved_indicators_json
            == '[{"name":"EMA","params":{"period":9},"timeframe":"1h","version":"1.0.0"}]'
        )
        definitions = connection.execute(
            """
            SELECT indicator_key, indicator_name, params_json, impl_version
            FROM INDICATOR_DEFINITION
            ORDER BY indicator_key
            """
        ).fetchall()
        assert definitions == [
            ("ema:period=9@1h", "EMA", '{"period":9}', "1.0.0"),
        ]
        snapshots = connection.execute(
            """
            SELECT indicator_key, value, value_json
            FROM INDICATOR_SNAPSHOT
            ORDER BY snapshot_seq
            """
        ).fetchall()
        assert snapshots == [("ema:period=9@1h", expected, None) for expected in expected_values]


def test_declared_pattern_reaches_backtest_strategy_and_evidence(
    tmp_path: Path,
) -> None:
    catalog = _Catalog()
    brokers: list[_Broker] = []
    base_history = _candles()
    oldest = base_history[0]
    history = [
        replace(
            oldest,
            open_time=oldest.open_time - timedelta(hours=offset),
            close_time=oldest.close_time - timedelta(hours=offset),
        )
        for offset in range(2, 0, -1)
    ] + base_history
    config = RunConfig.model_validate(
        {
            **_config(run_name="pattern-series").model_dump(),
            "strategy_id": "pattern-fixture",
        }
    )
    costs = BacktestCostModel(config.cost_values)
    broker = _Broker(costs)
    brokers.append(broker)
    sink = BacktestEvidenceSink(tmp_path)
    _PatternStrategy.observed_indicators.clear()
    engine = Engine(
        _Feed(history),
        broker,
        BacktestClock.from_candles(history),
        costs,
        sink,
        catalog,
        _pattern_manager(),
        prereg=_prereg(),
    )

    result = engine.run(config)

    assert _PatternStrategy.observed_indicators
    first_indicators = _PatternStrategy.observed_indicators[0]
    assert set(first_indicators) == {"ema:period=9@1h", "pat_doji@1h"}
    pattern_value = first_indicators["pat_doji@1h"]
    assert isinstance(pattern_value, dict)
    assert set(pattern_value) == {
        "occurred",
        "direction",
        "strength",
        "confirmed",
    }
    with sqlite3.connect(result.evidence_path) as connection:
        resolved_json, warmup_candles = connection.execute(
            "SELECT resolved_indicators_json, warmup_candles FROM BACKTEST_RUN_LOCAL"
        ).fetchone()
        assert warmup_candles == 11
        assert json.loads(resolved_json) == [
            {
                "name": "EMA",
                "params": {"period": 9},
                "timeframe": "1h",
                "version": "1.0.0",
            },
            {
                "name": "pat_doji",
                "params": {},
                "timeframe": "1h",
                "version": "2.0.0+talib.0.7.1",
            },
        ]
        definitions = connection.execute(
            """
            SELECT indicator_key, series_kind, category, impl_note
            FROM INDICATOR_DEFINITION
            ORDER BY indicator_key
            """
        ).fetchall()
        assert definitions == [
            (
                "ema:period=9@1h",
                "indicator",
                "trend",
                "technical_indicators_calc_spec.md §0.3 (SMA seed, recursive)",
            ),
            (
                "pat_doji@1h",
                "pattern",
                "candlestick",
                f"TA-Lib v{TALIB_SOURCE_VERSION} {TALIB_FUNCTIONS['pat_doji']}",
            ),
        ]
        pattern_snapshot = connection.execute(
            """
            SELECT value, value_json
            FROM INDICATOR_SNAPSHOT
            WHERE indicator_key = 'pat_doji@1h'
            ORDER BY snapshot_seq
            LIMIT 1
            """
        ).fetchone()
        assert pattern_snapshot is not None
        value, value_json = pattern_snapshot
        assert value is None
        assert isinstance(value_json, str)
        assert set(json.loads(value_json)) == {
            "occurred",
            "direction",
            "strength",
            "confirmed",
        }


def test_explicit_indicator_mode_rejects_missing_strategy_requirement(
    tmp_path: Path,
) -> None:
    catalog = _Catalog()
    brokers: list[_Broker] = []
    oldest = _candles()[0]
    extended_history = [
        replace(
            oldest,
            open_time=oldest.open_time - timedelta(hours=offset),
            close_time=oldest.close_time - timedelta(hours=offset),
        )
        for offset in range(12, 0, -1)
    ] + _candles()
    missing_required = RunConfig.model_validate(
        {
            **_config().model_dump(),
            "indicator_mode": "explicit",
            "explicit_indicators": [
                {"name": "EMA", "params": {"period": 21}},
            ],
        }
    )

    with pytest.raises(
        ValueError,
        match=r"missing strategy-required indicators: EMA\(period=9\)",
    ):
        _engine(
            tmp_path,
            catalog,
            brokers,
            candles=extended_history,
        ).run(missing_required)


def test_coarse_candle_funding_charges_every_crossed_boundary_with_payment_sign(
    tmp_path: Path,
) -> None:
    catalog = _Catalog()
    sinks: list[BacktestEvidenceSink] = []
    engine, config = _daily_engine(tmp_path, catalog, sinks)

    result = engine.run(config)

    with sqlite3.connect(result.evidence_path) as connection:
        settlements = connection.execute(
            """
            SELECT settled_at, payment_amount, settle_price_source
            FROM FUNDING_SETTLEMENT
            ORDER BY settled_at
            """
        ).fetchall()
        funding_cost = connection.execute("SELECT funding_cost FROM TRADE").fetchone()[0]
        assert len(settlements) == 3
        assert all(payment < 0 for _, payment, _ in settlements)
        assert -sum(payment for _, payment, _ in settlements) == funding_cost
        assert {source for _, _, source in settlements} == {"boundary_open"}
        assert connection.execute(
            """
            SELECT passed
            FROM INTEGRITY_CHECK
            WHERE check_name = 'cost_once'
            """
        ).fetchone() == (1,)

    sink = sinks[0]
    sink.connection.execute(
        """
        DELETE FROM FUNDING_SETTLEMENT
        WHERE settlement_id = (SELECT min(settlement_id) FROM FUNDING_SETTLEMENT)
        """
    )
    sink.connection.commit()
    assert sink.audit(require_eval_decision=True)["cost_once"] is False
    assert sink.integrity_details["cost_once"]["funding_failure_count"] == 1


def test_funding_margin_exhaustion_liquidates_without_negative_cash(
    tmp_path: Path,
) -> None:
    catalog = _Catalog()
    sinks: list[BacktestEvidenceSink] = []
    engine, config = _daily_engine(
        tmp_path,
        catalog,
        sinks,
        funding_rate=Decimal("2"),
        fee_rate=Decimal("0.0004"),
    )

    result = engine.run(config)

    assert result.integrity_status == "passed"
    with sqlite3.connect(result.evidence_path) as connection:
        trade = connection.execute(
            """
            SELECT exit_reason, liquidated, funding_cost, total_fee,
                   liquidation_penalty, net_pnl
            FROM TRADE
            """
        ).fetchone()
        assert trade == (
            "LIQUIDATION",
            1,
            100_000_000_000,
            80_000_000,
            0,
            -100_080_000_000,
        )
        settlement = connection.execute(
            """
            SELECT payment_amount, theoretical_payment_amount
            FROM FUNDING_SETTLEMENT
            """
        ).fetchone()
        assert settlement == (-100_000_000_000, -200_000_000_000)
        execution = connection.execute(
            """
            SELECT d.decision_ts, e.execution_ts, e.reference_price,
                   e.exit_reason, e.reduce_only
            FROM EXECUTION AS e
            JOIN DECISION AS d USING (decision_id)
            WHERE e.exit_reason = 'LIQUIDATION'
            """
        ).fetchone()
        boundary_ms = int(datetime(2026, 1, 2, 8, tzinfo=UTC).timestamp() * 1_000)
        assert execution == (
            boundary_ms,
            boundary_ms + 1,
            10_000_000_000,
            "LIQUIDATION",
            1,
        )
        assert connection.execute(
            "SELECT min(cash_balance), min(position_value), min(total_equity) FROM PORTFOLIO_PNL"
        ).fetchone() == (
            899_920_000_000,
            0,
            899_920_000_000,
        )
        assert set(
            connection.execute("SELECT check_name FROM INTEGRITY_CHECK WHERE passed = 1").fetchall()
        ) == {
            ("accounting_identity",),
            ("timestamp_order",),
            ("cost_once",),
            ("net_of_cost",),
            ("deterministic",),
            ("evidence_complete",),
        }


def _metrics(pf: float) -> MetricSet:
    return MetricSet(
        pf=pf,
        sortino=1.0,
        calmar_or_mar=1.0,
        sqn=2.0,
        mdd=-0.1,
        ror=0.0,
        sharpe=1.0,
        win_rate=0.5,
        payoff=2.0,
        expectancy_r=0.2,
        ulcer=1.0,
        kelly=0.2,
        trade_count=30,
    )


class _HarnessEngine:
    def __init__(self, results: list[RunResult]) -> None:
        self._results = results

    def run(self, config: RunConfig) -> RunResult:
        del config
        return self._results.pop(0)


def _run_result(run_id: str, pf: float) -> RunResult:
    from core_lib.eval import DecisionResult

    return RunResult(
        run_id=run_id,
        evidence_path=f"{run_id}.sqlite",
        evidence_hash="a" * 64,
        integrity_status="passed",
        metrics=_metrics(pf),
        decision=DecisionResult(route="promote", rationale="fixture"),
        r_multiples=(1.0, -0.5, 0.75),
        period_returns=(0.03, 0.02, -0.01, 0.025),
    )


def test_harness_is_fixed_seed_and_applies_cross_run_boundaries() -> None:
    results = [_run_result("is", 2.0), _run_result("oos", 1.2)]
    engine = _HarnessEngine(results)
    catalog = _Catalog()
    harness = Harness(catalog, lambda: cast(Engine, engine))

    oos = harness.is_oos(_config(run_name="validation"), 0.5)
    first = harness.monte_carlo([1.0, -1.0, 2.0], 100)
    second = harness.monte_carlo([1.0, -1.0, 2.0], 100)

    assert oos["oos_degradation"] == pytest.approx(0.4)
    assert oos["passed"] is True
    assert catalog.aggregates["oos"] == {
        "oos_degradation": pytest.approx(0.4),
        "psr": None,
        "harness_json": {
            "workflow": "is_oos",
            "metric": "pf",
            "split": 0.5,
            "boundary": (_BASE + timedelta(hours=2)).isoformat(),
            "in_sample_run_id": "is",
            "out_of_sample_run_id": "oos",
            "in_sample_value": 2.0,
            "out_of_sample_value": 1.2,
            "oos_degradation": pytest.approx(0.4),
            "passed": True,
        },
    }
    assert catalog.events == ["reconcile"]
    assert (
        first
        == second
        == {
            "iterations": 100,
            "seed": 0,
            "terminal_r_p05": -1.0,
            "terminal_r_p95": 5.0,
            "ruin_probability": 0.0,
            "passed": True,
        }
    )
    assert harness.overfit_gate(degradation=0.499, psr=0.95)["passed"] is True
    failed = harness.overfit_gate(degradation=0.5, psr=0.949)
    assert failed["failed"] == ["oos_degradation", "psr"]
    assert harness.psr([0.01, 0.02, -0.005, 0.03, 0.015]) == pytest.approx(0.9345141116427946)

    walk_engine = _HarnessEngine(
        [
            _run_result("wf-1", 2.0),
            _run_result("wf-2", 1.2),
            _run_result("wf-3", 1.0),
        ]
    )
    walk_catalog = _Catalog()
    walk_harness = Harness(walk_catalog, lambda: cast(Engine, walk_engine))
    walk = walk_harness.walk_forward(
        _config(run_name="walk"),
        3,
    )
    assert walk["degradations"] == pytest.approx([0.4, 1.0 / 6.0])
    assert walk["maximum_degradation"] == pytest.approx(0.4)
    assert walk["passed"] is True
    assert walk_catalog.aggregates["wf-3"]["oos_degradation"] == pytest.approx(0.4)
    assert walk_catalog.aggregates["wf-3"]["psr"] is None

    bundle_engine = _HarnessEngine(
        [
            _run_result("bundle-1", 2.0),
            _run_result("bundle-2", 1.2),
            _run_result("bundle-3", 1.0),
        ]
    )
    bundle_catalog = _Catalog()
    bundle_harness = Harness(bundle_catalog, lambda: cast(Engine, bundle_engine), seed=7)
    bundle = bundle_harness.evaluate_overfit_defense(
        _config(run_name="bundle"),
        folds=3,
        mc_iters=50,
    )
    aggregate = bundle_catalog.aggregates["bundle-3"]
    assert bundle["representative_run_id"] == "bundle-3"
    assert aggregate["oos_degradation"] == pytest.approx(0.4)
    assert aggregate["psr"] == bundle["psr"]
    assert cast(dict[str, object], aggregate["harness_json"])["monte_carlo"] is not None


def test_harness_reads_every_overfit_limit_from_shared_eval_thresholds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert evaluation_thresholds.overfit() == {
        "oos_degradation_limit": 0.50,
        "psr_minimum": 0.95,
        "ruin_drawdown": 0.60,
        "risk_fraction": 0.01,
    }

    class TrackingLimits(dict[str, float]):
        def __init__(self) -> None:
            super().__init__(
                oos_degradation_limit=0.25,
                psr_minimum=0.90,
                ruin_drawdown=0.60,
                risk_fraction=0.01,
            )
            self.accessed: set[str] = set()

        def __getitem__(self, key: str) -> float:
            self.accessed.add(key)
            return super().__getitem__(key)

    limits = TrackingLimits()
    monkeypatch.setattr(evaluation_thresholds, "overfit", lambda: limits)
    harness = Harness(_Catalog(), lambda: cast(Engine, _HarnessEngine([])))

    gate = harness.overfit_gate(degradation=0.40, psr=0.91)
    monte_carlo = harness.monte_carlo([1.0, -1.0, 2.0], 10)

    assert gate == {
        "passed": False,
        "failed": ["oos_degradation"],
        "oos_degradation_limit": 0.25,
        "psr_minimum": 0.90,
    }
    assert monte_carlo["passed"] is True
    assert {
        "oos_degradation_limit",
        "psr_minimum",
        "ruin_drawdown",
        "risk_fraction",
    } <= limits.accessed


def test_engine_accepts_a_standard_undefined_indicator_output_and_records_null() -> None:
    """A NaN is refused unless the registry says the standard leaves it undefined.

    The engine stops a run when an indicator turns non-finite after warm-up,
    because a NaN there usually means the calculation broke. Bollinger %B is the
    exception the standard itself creates (§3.10, "분모 0 → 미정의"): a flat window
    collapses the band and there is no relative position to report. The value
    reaches the strategy as NaN and reaches Evidence as JSON null, since canonical
    JSON has no NaN.
    """

    Engine._assert_finite_indicator(
        {"middle": 100.0, "percent_b": float("nan")},
        "Bollinger Bands(multiplier=2.0,period=20)",
        ("percent_b",),
    )

    with pytest.raises(ValueError, match="non-finite"):
        Engine._assert_finite_indicator(
            {"middle": float("nan"), "percent_b": 0.5},
            "Bollinger Bands(multiplier=2.0,period=20)",
            ("percent_b",),
        )

    with pytest.raises(ValueError, match="non-finite"):
        Engine._assert_finite_indicator(float("nan"), "EMA(period=9)", ())

    recordable = Engine._recordable_indicator_value({"middle": 100.0, "percent_b": float("nan")})
    assert recordable == {"middle": 100.0, "percent_b": None}
    assert canonical_json(recordable) == '{"middle":100,"percent_b":null}'


class _HoldStrategy:
    """Say why on even bars, stay silent on odd ones.

    The two answers are what the norm distinguishes: ``HOLD`` means the strategy
    evaluated and declined, ``None`` means it had nothing to say. Alternating
    them in one run shows that only the first leaves a trace.
    """

    VERSION: ClassVar[str] = "1.0.0"

    def __init__(self, config: ResolvedConfig) -> None:
        self.config = config

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        return _Strategy.get_metadata()

    @classmethod
    def get_parameter_schema(cls) -> ParameterSchema:
        return ParameterSchema(fields={})

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> DecisionIntent | TradingSignal | None:
        del current_position
        candle = market_data["candle"]
        assert isinstance(candle, Candle)
        if candle.open_time.hour % 2:
            return None
        return DecisionIntent(
            action=DecisionAction.HOLD,
            symbol=candle.symbol,
            timestamp=candle.close_time,
            reference_price=float(candle.close),
            confidence=0.8,
            reason=f"no-setup-{candle.open_time.hour}",
            metadata={"fixture": True},
        )


class _HoldStrategyCatalog(StrategyRegistry):
    def __init__(self, adaptee: type = _HoldStrategy) -> None:
        self._adaptee = adaptee

    def get(self, strategy_id: str) -> dict[str, object]:
        assert strategy_id == "hold-fixture"
        return {
            "strategy_id": strategy_id,
            "class_name": self._adaptee.__name__,
            "module_path": self._adaptee.__module__,
            "is_active": True,
            "is_deprecated": False,
        }

    def list(self) -> list[dict[str, object]]:
        return [self.get("hold-fixture")]

    def register(self, strategy_id: str, meta: dict[str, object]) -> None:
        del strategy_id, meta
        raise PermissionError("read-only fixture")


class _NoPolicyEntryStrategy(_HoldStrategy):
    """Emit a target-contract entry while declaring no supported policy."""

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.decision_contract = StrategyDecisionContract.DECISION_INTENT
        return metadata

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> DecisionIntent:
        del current_position
        candle = market_data["candle"]
        assert isinstance(candle, Candle)
        return DecisionIntent(
            action=DecisionAction.ENTER_LONG,
            symbol=candle.symbol,
            timestamp=candle.close_time,
            reference_price=float(candle.close),
            confidence=0.8,
            reason="entry-without-policy",
            metadata={"fixture": True},
        )


class _TargetLegacySignalStrategy(_HoldStrategy):
    """Break a target declaration by returning the legacy value."""

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.decision_contract = StrategyDecisionContract.DECISION_INTENT
        return metadata

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> TradingSignal:
        del current_position
        candle = market_data["candle"]
        assert isinstance(candle, Candle)
        return TradingSignal(
            symbol=candle.symbol,
            timestamp=candle.close_time,
            confidence=0.8,
            price=float(candle.close),
            stop_loss=90.0,
            take_profit=120.0,
            market_type=MarketType.FUTURES,
            leverage=1,
            reason="legacy-result",
            metadata={"fixture": True},
        )


class _TargetNoneStrategy(_HoldStrategy):
    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.decision_contract = StrategyDecisionContract.DECISION_INTENT
        return metadata

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> None:
        del market_data, current_position
        return None


class _InvalidResultStrategy(_TargetLegacySignalStrategy):
    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> TradingSignal:
        del market_data, current_position
        return cast(TradingSignal, object())


def _contract_engine(tmp_path: Path, adaptee: type) -> Engine:
    candles = _candles()
    costs = BacktestCostModel(_config().cost_values)
    plugins = InProcessStrategyRegistry()
    plugins.register("hold-fixture", adaptee)
    return Engine(
        _Feed(candles),
        _Broker(costs),
        BacktestClock.from_candles(candles),
        costs,
        BacktestEvidenceSink(tmp_path),
        _Catalog(),
        AdapterManager(
            _HoldStrategyCatalog(adaptee),
            plugins,
            money_management_policies=registered_money_management(),
        ),
        prereg=_prereg(),
    )


def test_target_contract_rejects_a_legacy_signal_before_backtest_uses_it(
    tmp_path: Path,
) -> None:
    with pytest.raises(TypeError, match="declared DecisionIntent but returned TradingSignal"):
        _contract_engine(tmp_path, _TargetLegacySignalStrategy).run(
            _config().model_copy(update={"strategy_id": "hold-fixture"})
        )


def test_backtest_accepts_none_from_a_target_contract_strategy(tmp_path: Path) -> None:
    result = _contract_engine(tmp_path, _TargetNoneStrategy).run(
        _config().model_copy(update={"strategy_id": "hold-fixture"})
    )

    assert result.integrity_status == "passed"


def test_backtest_rejects_a_third_return_type_before_using_it(tmp_path: Path) -> None:
    with pytest.raises(TypeError, match="must return DecisionIntent, TradingSignal, or None"):
        _contract_engine(tmp_path, _InvalidResultStrategy).run(
            _config().model_copy(update={"strategy_id": "hold-fixture"})
        )


def test_a_decision_entry_without_a_policy_fails_the_backtest(tmp_path: Path) -> None:
    candles = _candles()
    costs = BacktestCostModel(_config().cost_values)
    plugins = InProcessStrategyRegistry()
    plugins.register("hold-fixture", _NoPolicyEntryStrategy)
    engine = Engine(
        _Feed(candles),
        _Broker(costs),
        BacktestClock.from_candles(candles),
        costs,
        BacktestEvidenceSink(tmp_path),
        _Catalog(),
        AdapterManager(
            _HoldStrategyCatalog(_NoPolicyEntryStrategy),
            plugins,
            money_management_policies=registered_money_management(),
        ),
        prereg=_prereg(),
    )

    with pytest.raises(
        MoneyManagementError,
        match="strategy entry requires a money-management policy",
    ):
        engine.run(_config().model_copy(update={"strategy_id": "hold-fixture"}))


def test_a_policy_rejection_still_blocks_only_that_entry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = _engine(tmp_path, _Catalog(), [])
    engine._money_management = MoneyManagementFactory.create(  # noqa: SLF001
        {"mode": "manual"}, registered_money_management()
    )
    recorded: list[tuple[PositionSide, str]] = []
    monkeypatch.setattr(
        engine,
        "_record_blocked_candidate",
        lambda _candle, side, reason: recorded.append((side, reason)),
    )
    candle = _candles()[-1]
    decision = DecisionIntent(
        action=DecisionAction.ENTER_SHORT,
        symbol=candle.symbol,
        timestamp=candle.close_time,
        reference_price=float(candle.close),
        confidence=0.8,
        reason="policy-rejects",
        metadata={},
    )

    engine._handle_money_management_error(  # noqa: SLF001
        candle,
        decision,
        MoneyManagementError("planned entry rejected"),
    )

    assert recorded == [(PositionSide.SHORT, "money_management_rejected")]


def test_hold_leaves_its_reason_in_evidence_and_none_leaves_nothing(tmp_path: Path) -> None:
    candles = _candles()
    costs = BacktestCostModel(_config().cost_values)
    plugins = InProcessStrategyRegistry()
    plugins.register("hold-fixture", _HoldStrategy)
    result = Engine(
        _Feed(candles),
        _Broker(costs),
        BacktestClock.from_candles(candles),
        costs,
        BacktestEvidenceSink(tmp_path),
        _Catalog(),
        AdapterManager(
            _HoldStrategyCatalog(),
            plugins,
            money_management_policies=registered_money_management(),
        ),
        prereg=_prereg(),
    ).run(_config().model_copy(update={"strategy_id": "hold-fixture"}))

    assert result.integrity_status == "passed"
    evaluated = [candle for candle in candles if _BASE <= candle.open_time]
    expected = sorted(
        f"no-setup-{candle.open_time.hour}" for candle in evaluated if not candle.open_time.hour % 2
    )
    with sqlite3.connect(result.evidence_path) as connection:
        rows = connection.execute(
            "SELECT skip_reason, signal_id FROM DECISION WHERE action = 'skip' ORDER BY decision_id"
        ).fetchall()

    assert sorted(reason for reason, _ in rows) == expected
    assert all(signal_id is None for _, signal_id in rows)


class _CandleOnlyStrategy:
    """Read candles, declare no series, and never trade.

    Nothing in the registry gives this strategy what it needs, so its declaration
    is empty. Demanding one series it never reads would put a false requirement in
    the registration and in the warm-up span.
    """

    VERSION: ClassVar[str] = "1.0.0"
    observed_bars: ClassVar[list[int]] = []

    def __init__(self, config: ResolvedConfig) -> None:
        self.config = config

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = _Strategy.get_metadata()
        metadata.required_indicators = []
        metadata.min_history = 3
        return metadata

    @classmethod
    def get_parameter_schema(cls) -> ParameterSchema:
        return ParameterSchema(fields={})

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> DecisionIntent | None:
        del current_position
        candles = market_data["candles"]
        indicators = market_data["indicators"]
        assert isinstance(candles, list)
        assert isinstance(indicators, Mapping)
        assert not indicators, "nothing was declared, so nothing should arrive"
        type(self).observed_bars.append(len(candles))
        return None


class _CandleOnlyCatalog(StrategyRegistry):
    def get(self, strategy_id: str) -> dict[str, object]:
        assert strategy_id == "candle-only-fixture"
        return {
            "strategy_id": strategy_id,
            "class_name": _CandleOnlyStrategy.__name__,
            "module_path": _CandleOnlyStrategy.__module__,
            "is_active": True,
            "is_deprecated": False,
        }

    def list(self) -> list[dict[str, object]]:
        return [self.get("candle-only-fixture")]

    def register(self, strategy_id: str, meta: dict[str, object]) -> None:
        del strategy_id, meta
        raise PermissionError("read-only fixture")


def test_a_strategy_that_declares_no_series_runs_and_passes_integrity(tmp_path: Path) -> None:
    _CandleOnlyStrategy.observed_bars.clear()
    candles = _candles()
    costs = BacktestCostModel(_config().cost_values)
    plugins = InProcessStrategyRegistry()
    plugins.register("candle-only-fixture", _CandleOnlyStrategy)
    result = Engine(
        _Feed(candles),
        _Broker(costs),
        BacktestClock.from_candles(candles),
        costs,
        BacktestEvidenceSink(tmp_path),
        _Catalog(),
        AdapterManager(
            _CandleOnlyCatalog(),
            plugins,
            money_management_policies=registered_money_management(),
        ),
        prereg=_prereg(),
    ).run(_config().model_copy(update={"strategy_id": "candle-only-fixture"}))

    assert result.integrity_status == "passed"
    # min_history alone decided the warm-up, so the first judged bar already has it.
    assert _CandleOnlyStrategy.observed_bars
    assert min(_CandleOnlyStrategy.observed_bars) >= 3
    with sqlite3.connect(result.evidence_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM INDICATOR_DEFINITION").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM INDICATOR_SNAPSHOT").fetchone()[0] == 0


class _FutureHoldStrategy(_HoldStrategy):
    """Claim a HOLD about a bar that has not closed yet."""

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> DecisionIntent | None:
        del current_position
        candle = market_data["candle"]
        assert isinstance(candle, Candle)
        return DecisionIntent(
            action=DecisionAction.HOLD,
            symbol=candle.symbol,
            timestamp=candle.close_time + timedelta(hours=1),
            reference_price=float(candle.close),
            confidence=0.8,
            reason="from-the-future",
            metadata={},
        )


def test_a_hold_about_a_future_bar_is_refused_like_any_other_decision(tmp_path: Path) -> None:
    candles = _candles()
    costs = BacktestCostModel(_config().cost_values)
    plugins = InProcessStrategyRegistry()
    plugins.register("hold-fixture", _FutureHoldStrategy)
    engine = Engine(
        _Feed(candles),
        _Broker(costs),
        BacktestClock.from_candles(candles),
        costs,
        BacktestEvidenceSink(tmp_path),
        _Catalog(),
        AdapterManager(
            _HoldStrategyCatalog(_FutureHoldStrategy),
            plugins,
            money_management_policies=registered_money_management(),
        ),
        prereg=_prereg(),
    )
    with pytest.raises(ValueError, match="later than the confirmed candle"):
        engine.run(_config().model_copy(update={"strategy_id": "hold-fixture"}))


def test_declared_series_whose_definition_is_missing_fails_completeness(tmp_path: Path) -> None:
    """Allowing zero rows must not also excuse losing rows that were declared."""
    candles = _candles()
    result = _engine(tmp_path, _Catalog(), [], candles=candles).run(_config())
    assert result.integrity_status == "passed"

    with sqlite3.connect(result.evidence_path) as connection:
        declared = connection.execute(
            "SELECT resolved_indicators_json FROM BACKTEST_RUN_LOCAL"
        ).fetchone()[0]
        assert "EMA" in declared
        connection.execute("PRAGMA foreign_keys = OFF")
        connection.execute("DELETE FROM INDICATOR_SNAPSHOT")
        connection.execute("DELETE FROM INDICATOR_DEFINITION")
        connection.commit()

    sink = BacktestEvidenceSink(tmp_path)
    sink._connection = sqlite3.connect(result.evidence_path)  # noqa: SLF001
    sink._run_id = Path(result.evidence_path).stem  # noqa: SLF001
    assert sink._indicator_failures() == [  # noqa: SLF001
        "indicator_definition_mismatch:missing=ema:period=9@1h:extra=-"
    ]


class _EmaVolatilityPolicy(MoneyManagementBase):
    """A third policy the engine has never heard of, declaring its own input."""

    id: ClassVar[str] = "ema-volatility"
    version: ClassVar[str] = "1.0.0"

    def required_indicators(self) -> tuple[PolicyIndicatorRequirement, ...]:
        return (
            PolicyIndicatorRequirement(
                name="EMA",
                params={"period": 9},
                timeframe="strategy",
                min_history=9,
            ),
        )

    def resolved_config(self) -> Mapping[str, object]:
        return {"mode": self.id}

    def plan_entry(
        self,
        decision: DecisionIntent,
        market: MarketSnapshot,
        account: AccountRiskSnapshot,
        global_limits: RiskLimits,
    ) -> MoneyManagementPlan:
        raise NotImplementedError("this fixture only exercises the volatility lookup")


def test_policy_volatility_comes_from_the_declaration_not_the_policy_id(tmp_path: Path) -> None:
    engine = _engine(tmp_path, _Catalog(), [])
    engine.config = _config()
    engine._indicator_values = {"ema:period=9@1h": 12.5}  # noqa: SLF001
    candle = _candles()[-1]

    value, label, when = engine._money_management_volatility(  # noqa: SLF001
        candle, _EmaVolatilityPolicy()
    )

    assert (value, label, when) == (12.5, "ema:period=9@1h", candle.close_time)


def test_a_declared_policy_input_that_is_missing_is_refused_by_name(tmp_path: Path) -> None:
    engine = _engine(tmp_path, _Catalog(), [])
    engine.config = _config()
    engine._indicator_values = {}  # noqa: SLF001

    with pytest.raises(MoneyManagementError, match="requires current ema:period=9@1h"):
        engine._money_management_volatility(  # noqa: SLF001
            _candles()[-1], _EmaVolatilityPolicy()
        )


# Keyed by EVIDENCE_SCHEMA_VERSION and append-only. Editing an existing version's
# entry is how the guard gets defeated: a writer changes hashed content, swaps the
# four strings, and leaves the version alone. Add a new key instead, so the diff
# shows the version moving with the content it names.
def _multi_timeframe_candles(*, changed_tail: bool) -> tuple[list[Candle], list[Candle]]:
    start = datetime(2026, 1, 3, tzinfo=UTC)
    history_start = start - timedelta(hours=36)
    execution = [
        Candle(
            symbol="BTCUSDT",
            exchange="binance",
            timeframe="1h",
            open_time=history_start + timedelta(hours=index),
            close_time=history_start + timedelta(hours=index + 1),
            open=100.0 + index,
            high=101.0 + index,
            low=99.0 + index,
            close=100.5 + index,
            volume=100.0,
            quote_volume=None,
            trade_count=None,
        )
        for index in range(44)
    ]
    upper = []
    for index in range(11):
        opened = history_start + timedelta(hours=4 * index)
        close = 200.0 + index
        if changed_tail and index == 9:
            close += 80.0
        upper.append(
            Candle(
                symbol="BTCUSDT",
                exchange="binance",
                timeframe="4h",
                open_time=opened,
                close_time=opened + timedelta(hours=4),
                open=200.0 + index,
                high=max(201.0 + index, close),
                low=199.0 + index,
                close=close,
                volume=400.0,
                quote_volume=None,
                trade_count=None,
            )
        )
    return execution, upper


def _run_multi_timeframe_fixture(tmp_path: Path, *, changed_tail: bool) -> RunResult:
    execution, upper = _multi_timeframe_candles(changed_tail=changed_tail)
    start = datetime(2026, 1, 3, tzinfo=UTC)
    config = _config(run_name="multi-changed" if changed_tail else "multi-base").model_copy(
        update={
            "strategy_id": "multi-timeframe-fixture",
            "start": start,
            "end": start + timedelta(hours=8),
        }
    )
    costs = BacktestCostModel(config.cost_values)
    _MultiTimeframeStrategy.observed_market_data.clear()
    return Engine(
        _MultiTimeframeFeed(execution, upper),
        _Broker(costs),
        BacktestClock.from_candles(execution),
        costs,
        BacktestEvidenceSink(tmp_path),
        _Catalog(),
        _multi_timeframe_manager(),
        prereg=_prereg(),
    ).run(config)


def test_multi_timeframe_series_aligns_without_future_values_and_records_its_source(
    tmp_path: Path,
) -> None:
    unchanged = _run_multi_timeframe_fixture(tmp_path / "unchanged", changed_tail=False)
    first_values = [
        cast(Mapping[str, object], item["indicators"])["ema:period=9@4h"]
        for item in _MultiTimeframeStrategy.observed_market_data
    ]
    first_market_data = list(_MultiTimeframeStrategy.observed_market_data)

    changed = _run_multi_timeframe_fixture(tmp_path / "changed", changed_tail=True)
    second_values = [
        cast(Mapping[str, object], item["indicators"])["ema:period=9@4h"]
        for item in _MultiTimeframeStrategy.observed_market_data
    ]

    assert first_values[:3] == second_values[:3]
    assert first_values[3] != second_values[3]
    assert first_values[:3] == [first_values[0]] * 3
    assert all(item["timeframe"] == "1h" for item in first_market_data)
    assert all(
        all(candle.timeframe == "1h" for candle in cast(list[Candle], item["candles"]))
        for item in first_market_data
    )
    assert unchanged.integrity_status == changed.integrity_status == "passed"
    with sqlite3.connect(unchanged.evidence_path) as connection:
        unchanged_source_hash = connection.execute(
            """
            SELECT content_hash
            FROM SOURCE_DATA_SNAPSHOT
            WHERE source_kind = 'ohlcv' AND timeframe = '4h'
            """
        ).fetchone()[0]

    start = datetime(2026, 1, 3, tzinfo=UTC)
    with sqlite3.connect(changed.evidence_path) as connection:
        assert connection.execute(
            """
            SELECT feature_ts, candle_open_time, candle_close_time
            FROM INDICATOR_SNAPSHOT
            WHERE indicator_key = 'ema:period=9@4h'
            ORDER BY snapshot_seq
            LIMIT 4
            """
        ).fetchall() == [
            (
                int(start.timestamp() * 1_000),
                int((start - timedelta(hours=4)).timestamp() * 1_000),
                int(start.timestamp() * 1_000),
            ),
            (
                int(start.timestamp() * 1_000),
                int((start - timedelta(hours=4)).timestamp() * 1_000),
                int(start.timestamp() * 1_000),
            ),
            (
                int(start.timestamp() * 1_000),
                int((start - timedelta(hours=4)).timestamp() * 1_000),
                int(start.timestamp() * 1_000),
            ),
            (
                int((start + timedelta(hours=4)).timestamp() * 1_000),
                int(start.timestamp() * 1_000),
                int((start + timedelta(hours=4)).timestamp() * 1_000),
            ),
        ]
        source = connection.execute(
            """
            SELECT range_start, range_end, gap_count, content_hash
            FROM SOURCE_DATA_SNAPSHOT
            WHERE source_kind = 'ohlcv' AND timeframe = '4h'
            """
        ).fetchone()
        assert source is not None
        assert source[0] < source[1]
        assert source[2] == 0
        assert isinstance(source[3], str) and len(source[3]) == 64
        assert source[3] != unchanged_source_hash


def test_engine_passes_exactly_the_six_declared_inputs(tmp_path: Path) -> None:
    """Pin what a strategy is given, which is also what it can never see.

    ``core_lib.capabilities`` records these six as the whole of a strategy's
    input. There is no account state here and no record of earlier trades, which
    is why a rule such as "at most five trades a day" cannot be written inside a
    strategy.
    """
    _run_multi_timeframe_fixture(tmp_path / "inputs", changed_tail=False)
    observed = list(_MultiTimeframeStrategy.observed_market_data)

    assert observed
    assert all(
        set(item) == set(cast(tuple[str, ...], capability("run.strategy_inputs").value))
        for item in observed
    )


def test_a_strategy_receives_one_value_per_resolved_series_at_each_bar(tmp_path: Path) -> None:
    """Pin what an undeclared series passes: the deciding bar's value and nothing earlier.

    ``core_lib.capabilities`` records this as ``series.history_depth``. The keys the strategy
    received are exactly the run's resolved series, and each value is the one the Engine
    snapshotted for that bar, so a crossing of two series cannot be judged from the inputs
    alone. The shape of a value is ``series.value_shapes``'s check and is not repeated here.
    """
    result = _run_multi_timeframe_fixture(tmp_path / "depth", changed_tail=False)
    observed = list(_MultiTimeframeStrategy.observed_market_data)
    assert observed
    assert all(
        "history_depth" not in item
        for item in _MultiTimeframeStrategy.get_metadata().required_indicators
    )
    with sqlite3.connect(result.evidence_path) as connection:
        defined = [
            str(row[0])
            for row in connection.execute(
                "SELECT indicator_key FROM INDICATOR_DEFINITION ORDER BY indicator_key"
            )
        ]
        rows = connection.execute(
            "SELECT indicator_key, value, value_json FROM INDICATOR_SNAPSHOT ORDER BY snapshot_seq"
        ).fetchall()
    assert defined
    width = len(defined)
    assert len(rows) == width * len(observed)
    for index, item in enumerate(observed):
        indicators = cast(Mapping[str, object], item["indicators"])
        assert set(indicators) == set(defined)
        snapshot = {
            str(key): (value if value_json is None else json.loads(value_json))
            for key, value, value_json in rows[index * width : (index + 1) * width]
        }
        for key, value in indicators.items():
            assert not isinstance(value, list | tuple), f"{key} carried a history, not a value"
            assert value == snapshot[key]


def _paired_candles(
    *, changed_unfinished_tail: bool
) -> tuple[list[Candle], list[Candle], list[Candle]]:
    execution, primary = _multi_timeframe_candles(changed_tail=False)
    reference = []
    for index, candle in enumerate(primary):
        close = 300.0 + index
        if changed_unfinished_tail and index == 9:
            close += 100.0
        reference.append(
            replace(
                candle,
                symbol="ETHUSDT",
                open=300.0 + index,
                high=max(301.0 + index, close),
                low=299.0 + index,
                close=close,
            )
        )
    return execution, primary, reference


def _run_paired_fixture(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    changed_unfinished_tail: bool,
    reference: list[Candle] | None = None,
) -> tuple[RunResult, BacktestEvidenceSink, _Catalog]:
    registry = _paired_registry()
    monkeypatch.setattr(engine_module, "DEFAULT_REGISTRY", registry)
    monkeypatch.setattr(evidence_sink_module, "DEFAULT_REGISTRY", registry)
    execution, primary, default_reference = _paired_candles(
        changed_unfinished_tail=changed_unfinished_tail
    )
    reference = default_reference if reference is None else reference
    start = datetime(2026, 1, 3, tzinfo=UTC)
    config = _config(run_name="paired-changed" if changed_unfinished_tail else "paired-base")
    config = config.model_copy(
        update={
            "strategy_id": "paired-fixture",
            "reference_symbol": "ETHUSDT",
            "start": start,
            "end": start + timedelta(hours=8),
        }
    )
    costs = BacktestCostModel(config.cost_values)
    sink = BacktestEvidenceSink(tmp_path)
    catalog = _Catalog()
    _PairedStrategy.observed_market_data.clear()
    result = Engine(
        _PairedFeed(execution, primary, reference),
        _Broker(costs),
        BacktestClock.from_candles(execution),
        costs,
        sink,
        catalog,
        _paired_manager(),
        prereg=_prereg(),
    ).run(config)
    return result, sink, catalog


def test_paired_series_waits_for_a_close_without_future_reference_values_and_records_source(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    unchanged, _, _ = _run_paired_fixture(
        tmp_path / "unchanged",
        monkeypatch,
        changed_unfinished_tail=False,
    )
    first_values = [
        cast(Mapping[str, object], item["indicators"])["paired_probe@4h"]
        for item in _PairedStrategy.observed_market_data
    ]
    changed, sink, catalog = _run_paired_fixture(
        tmp_path / "changed",
        monkeypatch,
        changed_unfinished_tail=True,
    )
    second_values = [
        cast(Mapping[str, object], item["indicators"])["paired_probe@4h"]
        for item in _PairedStrategy.observed_market_data
    ]

    assert first_values[:3] == second_values[:3]
    assert first_values[3] != second_values[3]
    assert [cast(Mapping[str, float], value)["samples"] for value in second_values[:4]] == [
        2.0,
        2.0,
        2.0,
        3.0,
    ]
    assert [cast(Mapping[str, float], value)["reference_close"] for value in first_values[:3]] == [
        308.0
    ] * 3
    assert cast(Mapping[str, float], first_values[3])["reference_close"] == 309.0
    assert cast(Mapping[str, float], second_values[3])["reference_close"] == 409.0
    assert unchanged.integrity_status == changed.integrity_status == "passed"
    assert catalog.runs[changed.run_id]["reference_symbol"] == "ETHUSDT"
    with sqlite3.connect(changed.evidence_path) as connection:
        reference_row = connection.execute(
            """
            SELECT range_start, range_end, row_count, gap_count, content_hash, note
            FROM SOURCE_DATA_SNAPSHOT
            WHERE source_kind = 'ohlcv' AND symbol = 'ETHUSDT' AND timeframe = '4h'
            """
        ).fetchone()
        assert reference_row is not None
        assert reference_row[0] < reference_row[1]
        assert reference_row[2] > 0
        assert reference_row[3] == 0
        assert isinstance(reference_row[4], str) and len(reference_row[4]) == 64
        assert reference_row[5] is not None
        start = datetime(2026, 1, 3, tzinfo=UTC)
        assert connection.execute(
            """
            SELECT feature_ts, candle_open_time, candle_close_time
            FROM INDICATOR_SNAPSHOT
            WHERE indicator_key = 'paired_probe@4h'
            ORDER BY snapshot_seq
            LIMIT 4
            """
        ).fetchall() == [
            (
                int(start.timestamp() * 1_000),
                int((start - timedelta(hours=4)).timestamp() * 1_000),
                int(start.timestamp() * 1_000),
            ),
            (
                int(start.timestamp() * 1_000),
                int((start - timedelta(hours=4)).timestamp() * 1_000),
                int(start.timestamp() * 1_000),
            ),
            (
                int(start.timestamp() * 1_000),
                int((start - timedelta(hours=4)).timestamp() * 1_000),
                int(start.timestamp() * 1_000),
            ),
            (
                int((start + timedelta(hours=4)).timestamp() * 1_000),
                int(start.timestamp() * 1_000),
                int((start + timedelta(hours=4)).timestamp() * 1_000),
            ),
        ]

    sink.connection.execute(
        """
        UPDATE SOURCE_DATA_SNAPSHOT
        SET note = NULL
        WHERE source_kind = 'ohlcv' AND symbol = 'ETHUSDT' AND timeframe = '4h'
        """
    )
    sink.connection.commit()
    assert sink.audit(require_eval_decision=True)["evidence_complete"] is False
    source_failures = cast(
        Sequence[str],
        sink.integrity_details["evidence_complete"]["source_failures"],
    )
    assert any(failure.startswith("ohlcv_gap_contract_missing:") for failure in source_failures)


def test_paired_series_requires_exactly_one_different_reference_symbol(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = _paired_registry()
    monkeypatch.setattr(engine_module, "DEFAULT_REGISTRY", registry)
    monkeypatch.setattr(evidence_sink_module, "DEFAULT_REGISTRY", registry)
    execution, primary, reference = _paired_candles(changed_unfinished_tail=False)
    costs = BacktestCostModel(_config().cost_values)
    paired_engine = Engine(
        _PairedFeed(execution, primary, reference),
        _Broker(costs),
        BacktestClock.from_candles(execution),
        costs,
        BacktestEvidenceSink(tmp_path / "missing"),
        _Catalog(),
        _paired_manager(),
        prereg=_prereg(),
    )
    with pytest.raises(ValueError, match="reference_symbol is required"):
        paired_engine.run(_config().model_copy(update={"strategy_id": "paired-fixture"}))

    with pytest.raises(ValueError, match="no paired series requires it"):
        _engine(tmp_path / "unused", _Catalog(), []).run(
            _config().model_copy(update={"reference_symbol": "ETHUSDT"})
        )


def test_paired_series_does_not_advance_when_only_the_primary_bar_closes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, _, reference = _paired_candles(changed_unfinished_tail=False)
    start = datetime(2026, 1, 3, tzinfo=UTC)
    reference = [candle for candle in reference if candle.close_time != start + timedelta(hours=4)]
    result, _, _ = _run_paired_fixture(
        tmp_path,
        monkeypatch,
        changed_unfinished_tail=False,
        reference=reference,
    )
    values = [
        cast(
            Mapping[str, float],
            cast(Mapping[str, object], item["indicators"])["paired_probe@4h"],
        )
        for item in _PairedStrategy.observed_market_data
    ]

    assert [value["samples"] for value in values] == [
        2.0,
        2.0,
        2.0,
        2.0,
        2.0,
        2.0,
        2.0,
        3.0,
    ]
    assert [value["reference_close"] for value in values[:7]] == [308.0] * 7
    assert values[7]["reference_close"] == 310.0
    assert result.integrity_status == "passed"


def test_paired_warmups_are_counted_per_symbol_and_timeframe_and_report_short_reference(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = Engine.__new__(Engine)
    config = _config().model_copy(update={"reference_symbol": "ETHUSDT", "timeframe": "1h"})
    engine.config = config
    engine._indicator_specs = [ResolvedSeriesSpec(_PAIRED_PROBE_SPEC, "4h")]
    engine._money_management = None

    assert Engine._warmups_by_stream(engine, strategy_min_history=1) == {
        ("BTCUSDT", "1h"): 1,
        ("BTCUSDT", "4h"): 2,
        ("ETHUSDT", "4h"): 2,
    }

    _, _, reference = _paired_candles(changed_unfinished_tail=False)
    start = datetime(2026, 1, 3, tzinfo=UTC)
    short_reference = [
        candle for candle in reference if candle.close_time > start - timedelta(hours=4)
    ]
    with pytest.raises(
        ValueError,
        match=r"ETHUSDT 4h requires 2, got 1",
    ):
        _run_paired_fixture(
            tmp_path,
            monkeypatch,
            changed_unfinished_tail=False,
            reference=short_reference,
        )


def test_warmup_counts_are_kept_per_timeframe_and_policy_minimum_wins() -> None:
    engine = Engine.__new__(Engine)
    config = _config().model_copy(update={"timeframe": "5m"})
    engine.config = config

    class _LongerPolicy:
        def required_indicators(self) -> tuple[PolicyIndicatorRequirement, ...]:
            return (
                PolicyIndicatorRequirement(
                    name="ATR",
                    params={"period": 14},
                    timeframe="strategy",
                    min_history=50,
                ),
            )

    engine._indicator_specs = [
        ResolvedSeriesSpec(DEFAULT_REGISTRY.get("ATR", {"period": 14}), "5m"),
        ResolvedSeriesSpec(DEFAULT_REGISTRY.get("EMA", {"period": 55}), "4h"),
    ]
    engine._money_management = cast(MoneyManagementBase, _LongerPolicy())
    engine._required_warmups = Engine._warmups_by_stream(engine, strategy_min_history=1)

    assert engine._required_warmups == {
        (config.symbol, "5m"): 50,
        (config.symbol, "4h"): 55,
    }
    assert Engine._warmup_span(engine) == timedelta(hours=4 * 55 * 4)


_EVIDENCE_GOLDEN_HASHES: dict[str, dict[str, str]] = {
    "1.6.0": {
        "legacy": "8e27b6e3c54acf76243a47ec429ee50a14878f1fe02982c714b65ecd764bded0",
        "managed": "967207d158ab562e1698467b08d2bc49f1e0b8041f3d70c83e02db76abafa694",
        "funding": "65c94c17c7fadaddf0d703bf42ec805e49c1b1cfcf08a99e91b88b97b77efcc6",
        "hold": "c72de5733f10a67d39e6d218e18bd59cddb2db5e6ba9aaf048968dba39fb4bd5",
    },
    "1.7.0": {
        "legacy": "bc352a0c9a5114afef289bfc9b8d95459513a126b9bab58c7a50d5f740421076",
        "managed": "6ab74dd73a3d6851f9c7a76f4954c84e1c4ac9c9843e890c5a171ff914d178c7",
        "funding": "7d17836164997c3a29c2fd390913c58f62c53633ff538f40735f69bbc739b623",
        "hold": "fe14ed3c9ef32aec81df3c7217ee4705b9d188347ed680d625d8561c72a4c270",
    },
    "1.8.0": {
        "legacy": "ddd7d94555ff568899694cc6cac6a35e115ffe75b6b19c87226d1b518e3d253d",
        "managed": "3f0c6545855f6969d7e8b767efb6b5a4a9db390f47b333fae3d110d6ff73358e",
        "funding": "f2fa379ac2f11a31aa6ae1b3caf69354e2fb660c95c04b35023293930e76dbb7",
        "hold": "dcac83232b4ec8d9b3599dc093b947b3b405283a461589516adb9e10e2fb1eab",
    },
    "1.9.0": {
        "legacy": "ef98eef15c6cd237603fc1882409a7a08f63dfb3b89883696e656cc0cb7a2707",
        "managed": "f1ad06c2fcf3f8c50c3035a375155ed3e8329aaa3128a92046a08501835bde5f",
        "funding": "d75151dc7f9ea2846bc46fb686efef370c92e30cd647e88481b6f27567f143a3",
        "hold": "d74b5d474a0d1398cc2eef215a297dbd32cf4003c5ee775484075d17b427f6c8",
    },
    "1.10.0": {
        "legacy": "fa74b48d3f6d486c4b20b9bac6e7179be310145f1309a9f61d42f06e21eb6805",
        "managed": "73afd32de18d290d6114d9eb1af635008c250c872770a09d075fd7d32d47dbc5",
        "funding": "56dbfe6a1f745d86586bd7ef60d2fc4ec3b42e442e7f72e072e9d3fd8e82c742",
        "hold": "3fb4f8bb25892388724a5f174aa2ba5ad1a84501bd256a97d5247d64e465439a",
    },
    "1.11.0": {
        "legacy": "4e247ec3bc7ddc5c8ebd5644c865ee795e5ac4154383e011288bc634644c5cac",
        "managed": "4f4b38effdb96c5da5877e068cd28b071b832528f54f0198b2bba4a837844181",
        "funding": "5466bd3e3269cfa187ab7944098c5b8788e4dc7bc0ae3b1c8a8e26a034d61440",
        "hold": "3a231324393829fa486facddb0e5a7bda8a36eb0a8b56267cab155ddc0e85635",
    },
    "1.12.0": {
        "legacy": "3ccb37bf43690d48dcec249e7749ea221479634256317d31b0c48dc85da87f10",
        "managed": "e426890943ac4fa65e26ead3ff4ca006a547b023bc420048c85c962cd8b05c5e",
        "funding": "f528b7e5cd4f0c9c616dcc1dd2a504c084dfd0a0eb6aaf23c1ac61217cacbaa7",
        "hold": "82ee5438dd564cd5b74ce508da152b1b9713efa7ede279bad97241d5e4db6d18",
    },
    "1.13.0": {
        "legacy": "df382e3f12f5b84da6a96c0f34d1ad06250ad14bc2ba2702f7f18e6e28d7b5b9",
        "managed": "917c2d91e2031325b5ce480b6776db60f66d34f83fa0a5bf0e75e3687838dd68",
        "funding": "e970af88f4bf52ef2bfb971a21a71257b872443b9452b9806f97d439b0898f43",
        "hold": "37925ced47938498e27680c1d1e89c168f3f8b3bdf8d02f602e15cdbcab23f21",
    },
}

# The three analysis extension tables stay empty because the engine does not write
# them yet; nothing can pin what nothing produces. Shrink this set as they fill.
_EVIDENCE_PINS_DO_NOT_REACH = frozenset(
    {"CONDITION_SIGNATURE", "CONDITIONAL_EXPECTANCY", "MISSED_OPPORTUNITY"}
)


def test_previous_evidence_schema_hashes_remain_pinned() -> None:
    assert _EVIDENCE_GOLDEN_HASHES["1.6.0"] == {
        "legacy": "8e27b6e3c54acf76243a47ec429ee50a14878f1fe02982c714b65ecd764bded0",
        "managed": "967207d158ab562e1698467b08d2bc49f1e0b8041f3d70c83e02db76abafa694",
        "funding": "65c94c17c7fadaddf0d703bf42ec805e49c1b1cfcf08a99e91b88b97b77efcc6",
        "hold": "c72de5733f10a67d39e6d218e18bd59cddb2db5e6ba9aaf048968dba39fb4bd5",
    }
    assert _EVIDENCE_GOLDEN_HASHES["1.7.0"] == {
        "legacy": "bc352a0c9a5114afef289bfc9b8d95459513a126b9bab58c7a50d5f740421076",
        "managed": "6ab74dd73a3d6851f9c7a76f4954c84e1c4ac9c9843e890c5a171ff914d178c7",
        "funding": "7d17836164997c3a29c2fd390913c58f62c53633ff538f40735f69bbc739b623",
        "hold": "fe14ed3c9ef32aec81df3c7217ee4705b9d188347ed680d625d8561c72a4c270",
    }
    assert _EVIDENCE_GOLDEN_HASHES["1.8.0"] == {
        "legacy": "ddd7d94555ff568899694cc6cac6a35e115ffe75b6b19c87226d1b518e3d253d",
        "managed": "3f0c6545855f6969d7e8b767efb6b5a4a9db390f47b333fae3d110d6ff73358e",
        "funding": "f2fa379ac2f11a31aa6ae1b3caf69354e2fb660c95c04b35023293930e76dbb7",
        "hold": "dcac83232b4ec8d9b3599dc093b947b3b405283a461589516adb9e10e2fb1eab",
    }
    assert _EVIDENCE_GOLDEN_HASHES["1.9.0"] == {
        "legacy": "ef98eef15c6cd237603fc1882409a7a08f63dfb3b89883696e656cc0cb7a2707",
        "managed": "f1ad06c2fcf3f8c50c3035a375155ed3e8329aaa3128a92046a08501835bde5f",
        "funding": "d75151dc7f9ea2846bc46fb686efef370c92e30cd647e88481b6f27567f143a3",
        "hold": "d74b5d474a0d1398cc2eef215a297dbd32cf4003c5ee775484075d17b427f6c8",
    }


def test_hashed_evidence_content_is_pinned_to_its_schema_version(tmp_path: Path) -> None:
    """Fail when hashed Evidence changes, so the version cannot silently lag it.

    Runs recorded under one ``evidence_schema_version`` are compared against each
    other for determinism. If two commits under the same version write different
    hashed content, a rerun of an older run reports a mismatch that looks like
    nondeterminism but is really a contract change. Changing either hash below
    therefore requires bumping ``EVIDENCE_SCHEMA_VERSION`` in the same change.

    Two fixtures are pinned because one run does not touch everything hashed. The
    legacy-signal run never builds a money-management plan, the managed run does
    not decline a bar, and neither covers what the other writes. Version 1.9.0
    separates the managed pin from the deployed Vessel strategy; the fixture change,
    not an Evidence format change, raises the version once so later strategy changes
    cannot drag the Evidence pin forward. Version 1.10.0 records the money-management
    interpretation version changing to 1.1.0. The Evidence format is unchanged, but
    the recorded value is hashed and therefore requires a new pin. Version 1.11.0
    records the settings the strategy declared for the policy mode that ran
    (``declared_by_strategy`` inside ``money_management_json``) and the interpretation
    version changing to 1.2.0, which fills an omitted setting from that declaration.
    Version 1.12.0 adds ENTRY_LIQUIDATION_CHECK, one row per opening futures fill that
    carries a stop. Version 1.13.0 records each fill's slippage from its settled price and
    audits it exactly; the pinned fixtures charge no slippage, so only the recorded version
    string moves these pins.
    """
    legacy = _engine(tmp_path, _Catalog(), []).run(_config())

    managed_config = _managed_pin_config()
    candles = _managed_pin_candles()
    costs = BacktestCostModel(managed_config.cost_values)
    managed = Engine(
        _TurtleDailyFeed(candles, _turtle_daily_candles()),
        BacktestBroker(costs),
        BacktestClock.from_candles(candles),
        costs,
        BacktestEvidenceSink(tmp_path),
        _Catalog(),
        _managed_pin_manager(),
        prereg=_prereg(),
    ).run(managed_config)

    with sqlite3.connect(managed.evidence_path) as connection:
        assert connection.execute(
            "SELECT strategy_id, strategy_name FROM BACKTEST_RUN_LOCAL"
        ).fetchone() == ("managed-pin-fixture", "_ManagedPinStrategy")
        assert connection.execute("SELECT COUNT(*) FROM SIGNAL").fetchone() == (1,)
        assert connection.execute("SELECT COUNT(DISTINCT trade_id) FROM POSITION").fetchone() == (
            1,
        )

    funding_sinks: list[BacktestEvidenceSink] = []
    funding_engine, funding_config = _daily_engine(tmp_path, _Catalog(), funding_sinks)
    funded = funding_engine.run(funding_config)

    hold_plugins = InProcessStrategyRegistry()
    hold_plugins.register("hold-fixture", _HoldStrategy)
    held = Engine(
        _Feed(_candles()),
        _Broker(BacktestCostModel(_config().cost_values)),
        BacktestClock.from_candles(_candles()),
        BacktestCostModel(_config().cost_values),
        BacktestEvidenceSink(tmp_path),
        _Catalog(),
        AdapterManager(
            _HoldStrategyCatalog(),
            hold_plugins,
            money_management_policies=registered_money_management(),
        ),
        prereg=_prereg(),
    ).run(_config().model_copy(update={"strategy_id": "hold-fixture", "run_name": "hold-pin"}))

    expected = _EVIDENCE_GOLDEN_HASHES.get(EVIDENCE_SCHEMA_VERSION)
    assert expected is not None, (
        f"no pinned hashes for EVIDENCE_SCHEMA_VERSION {EVIDENCE_SCHEMA_VERSION}; "
        "add a new entry rather than editing an existing one"
    )
    hint = (
        "hashed Evidence content changed; bump EVIDENCE_SCHEMA_VERSION "
        f"(now {EVIDENCE_SCHEMA_VERSION}) and add a new pin entry for it"
    )
    assert {
        "legacy": legacy.evidence_hash,
        "managed": managed.evidence_hash,
        "funding": funded.evidence_hash,
        "hold": held.evidence_hash,
    } == expected, hint

    # A pin only guards a table it actually writes to. Name the tables no fixture
    # reaches so the gap is a recorded decision rather than an accident.
    reached: set[str] = set()
    for run in (legacy, managed, funded, held):
        with sqlite3.connect(run.evidence_path) as connection:
            for table in HASH_TABLES:
                if connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]:
                    reached.add(table)
    assert set(HASH_TABLES) - reached == _EVIDENCE_PINS_DO_NOT_REACH


def test_recorded_config_schema_version_comes_from_the_resolver(tmp_path: Path) -> None:
    """The recorded version must move with the factory, not be written twice.

    A literal in the engine would keep saying 1.0.0 after the factory changed how
    a stored configuration is read, and a replay would then be interpreted under
    rules the original run never used.
    """
    result = _engine(tmp_path, _Catalog(), []).run(_config())

    with sqlite3.connect(result.evidence_path) as connection:
        recorded = json.loads(
            connection.execute("SELECT money_management_json FROM BACKTEST_RUN_LOCAL").fetchone()[0]
        )

    assert recorded["config_schema_version"] == MoneyManagementFactory.version() == "1.2.0"


class _DeclaringPinStrategy(_ManagedPinStrategy):
    """Declare the document's manual protection so a bare submission runs it."""

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.money_management = MoneyManagementSupport(
            supported=("manual",),
            default="manual",
            default_settings={"manual": {"atr_stop_multiple": 1.5, "reward_risk": 1.5}},
            supports_external_stop=True,
            supports_external_take_profit=True,
            supports_signal_exit=True,
        )
        return metadata


class _DeclaringPinCatalog(StrategyRegistry):
    def get(self, strategy_id: str) -> dict[str, object]:
        assert strategy_id == "declaring-pin-fixture"
        return {
            "strategy_id": strategy_id,
            "class_name": _DeclaringPinStrategy.__name__,
            "module_path": _DeclaringPinStrategy.__module__,
            "is_active": True,
            "is_deprecated": False,
        }

    def list(self) -> list[dict[str, object]]:
        return [self.get("declaring-pin-fixture")]

    def register(self, strategy_id: str, meta: dict[str, object]) -> None:
        del strategy_id, meta
        raise PermissionError("read-only fixture")


def test_a_bare_submission_runs_the_declared_settings_and_records_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A run submitted without settings uses the strategy's declaration end to end.

    The Evidence must let a later reader tell the three sources apart: what the
    caller sent, what the strategy declared, and what the policy finally ran with.
    """
    monkeypatch.setattr(
        declarations_module,
        "_declarations",
        lambda: MappingProxyType(
            {"declaring-pin-fixture": _DeclaringPinStrategy.get_metadata().money_management}
        ),
    )
    payload = _managed_pin_config().model_dump()
    payload.update({"run_name": "declaring-pin", "strategy_id": "declaring-pin-fixture"})
    del payload["money_management"]
    config = RunConfig.model_validate(payload)
    candles = _managed_pin_candles()
    costs = BacktestCostModel(config.cost_values)
    plugins = InProcessStrategyRegistry()
    plugins.register("declaring-pin-fixture", _DeclaringPinStrategy)

    result = Engine(
        _Feed(candles),
        _Broker(costs),
        BacktestClock.from_candles(candles),
        costs,
        BacktestEvidenceSink(tmp_path),
        _Catalog(),
        AdapterManager(
            _DeclaringPinCatalog(),
            plugins,
            money_management_policies=registered_money_management(),
        ),
        prereg=_prereg(),
    ).run(config)

    with sqlite3.connect(result.evidence_path) as connection:
        submitted_json, recorded_json = connection.execute(
            "SELECT submitted_money_management_json, money_management_json FROM BACKTEST_RUN_LOCAL"
        ).fetchone()
    recorded = json.loads(recorded_json)
    assert json.loads(submitted_json) == {"mode": "manual"}
    assert recorded["resolved_config"] == {
        "mode": "manual",
        "leverage": 1,
        "reward_risk": 1.5,
        "atr_stop_multiple": 1.5,
    }
    assert recorded["declared_by_strategy"] == {"atr_stop_multiple": 1.5, "reward_risk": 1.5}
    assert recorded["config_schema_version"] == "1.2.0"


class _CandlesOnlyTurtleStrategy(_ManagedPinStrategy):
    """Declare no series at all, so only Turtle's daily N reaches the run.

    Turtle needs the strategy's own exit, so this fixture enters on the first bar
    of the period and leaves two bars later, reading nothing but the candle.
    """

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.required_indicators = []
        metadata.min_history = 3
        return metadata

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> DecisionIntent | None:
        candle = market_data["candle"]
        assert isinstance(candle, Candle)
        assert "indicators" in market_data and market_data["indicators"] == {}
        if current_position is None:
            if candle.open_time != _BASE:
                return None
            action = DecisionAction.ENTER_LONG
            reason = "candles-only-entry"
        else:
            if candle.open_time < _BASE + timedelta(hours=2):
                return None
            action = DecisionAction.EXIT
            reason = "candles-only-exit"
        return DecisionIntent(
            action=action,
            symbol=candle.symbol,
            timestamp=candle.close_time,
            reference_price=float(candle.close),
            confidence=0.8,
            reason=reason,
            metadata={"fixture": True},
        )


class _CandlesOnlyTurtleCatalog(StrategyRegistry):
    def get(self, strategy_id: str) -> dict[str, object]:
        assert strategy_id == "candles-only-turtle-fixture"
        return {
            "strategy_id": strategy_id,
            "class_name": _CandlesOnlyTurtleStrategy.__name__,
            "module_path": _CandlesOnlyTurtleStrategy.__module__,
            "is_active": True,
            "is_deprecated": False,
        }

    def list(self) -> list[dict[str, object]]:
        return [self.get("candles-only-turtle-fixture")]

    def register(self, strategy_id: str, meta: dict[str, object]) -> None:
        del strategy_id, meta
        raise PermissionError("read-only fixture")


def test_a_strategy_without_series_runs_under_the_turtle_policy(tmp_path: Path) -> None:
    """A candles-only strategy paired with Turtle leaves the strategy-timeframe series list empty.

    Roadmap 3-1 plan chapter 5 recorded that the engine could not run this pairing.
    The run must warm up, complete one trade closed by the strategy's own exit (which
    Turtle requires), and record only the policy's daily N as a resolved series.
    """
    payload = _managed_pin_config().model_dump()
    payload.update(
        {"run_name": "candles-only-turtle", "strategy_id": "candles-only-turtle-fixture"}
    )
    config = RunConfig.model_validate(payload)
    candles = _managed_pin_candles()
    costs = BacktestCostModel(config.cost_values)
    plugins = InProcessStrategyRegistry()
    plugins.register("candles-only-turtle-fixture", _CandlesOnlyTurtleStrategy)

    result = Engine(
        _TurtleDailyFeed(candles, _turtle_daily_candles()),
        BacktestBroker(costs),
        BacktestClock.from_candles(candles),
        costs,
        BacktestEvidenceSink(tmp_path),
        _Catalog(),
        AdapterManager(
            _CandlesOnlyTurtleCatalog(),
            plugins,
            money_management_policies=registered_money_management(),
        ),
        prereg=_prereg(),
    ).run(config)

    with sqlite3.connect(result.evidence_path) as connection:
        warmup, resolved_json, money_json = connection.execute(
            "SELECT warmup_candles, resolved_indicators_json, money_management_json "
            "FROM BACKTEST_RUN_LOCAL"
        ).fetchone()
        signals = connection.execute("SELECT COUNT(*) FROM SIGNAL").fetchone()[0]
        trades = connection.execute(
            "SELECT side, exit_reason, reason FROM TRADE ORDER BY trade_id"
        ).fetchall()
        definitions = [
            row[0]
            for row in connection.execute(
                "SELECT indicator_key FROM INDICATOR_DEFINITION ORDER BY indicator_key"
            )
        ]
    resolved = json.loads(resolved_json)
    assert signals == 2  # the entry and the strategy's own exit
    assert len(trades) == 1
    assert trades[0][0] == "LONG"
    assert trades[0][1] == "SIGNAL_EXIT"
    assert warmup == 3
    assert [item["timeframe"] for item in resolved] == ["1d"]
    assert json.loads(money_json)["policy_id"] == "turtle"
    assert definitions == [key for key in definitions if key.endswith("@1d")]


# Issue 70: the engine compares an opening futures fill's stop and fill price with the
# liquidation price recomputed from that fill, and refuses the entry when liquidation
# would come first. The tests below follow the design's test plan (T-S, T-A).

_ISSUE_70_REASON = "issue-70-example"
_FLAT_ROW = (100.0, 100.5, 99.5, 100.0)
_PROBE_ROWS: Mapping[PositionSide, tuple[tuple[float, float, float, float], ...]] = {
    PositionSide.LONG: (
        (100.0, 100.5, 99.5, 100.0),
        (110.0, 111.0, 109.0, 110.0),
        (110.0, 110.5, 86.0, 87.0),
        (87.0, 88.0, 86.5, 87.5),
    ),
    PositionSide.SHORT: (
        (100.0, 100.5, 99.5, 100.0),
        (90.0, 91.0, 89.0, 90.0),
        (90.0, 109.0, 89.5, 108.0),
        (108.0, 108.5, 107.0, 108.0),
    ),
}
_GAP_ROWS: Mapping[PositionSide, tuple[tuple[float, float, float, float], ...]] = {
    PositionSide.LONG: (
        (100.0, 100.5, 99.5, 100.0),
        (80.0, 81.0, 60.0, 80.0),
        (80.0, 86.0, 79.0, 85.5),
        (85.5, 86.0, 85.0, 85.5),
    ),
    PositionSide.SHORT: (
        (100.0, 100.5, 99.5, 100.0),
        (120.0, 121.0, 119.0, 120.0),
        (120.0, 121.0, 114.0, 114.5),
        (114.5, 115.0, 114.0, 114.5),
    ),
}
_REVERSAL_ROWS = (_FLAT_ROW, _FLAT_ROW, _FLAT_ROW, (90.0, 91.0, 89.0, 90.0))
_SEQUENCE_ROWS = (
    (100.0, 100.5, 99.5, 100.0),
    (110.0, 111.0, 109.0, 110.0),
    (110.0, 110.5, 108.0, 109.0),
    (109.0, 110.0, 108.0, 109.0),
)
_WITH_COSTS = {
    "futures_taker_fee_rate": Decimal("0.0005"),
    "futures_entry_slippage_rate": Decimal("0.0005"),
    "exit_slippage_rate": Decimal("0.0001"),
}
_SIX_CHECKS_PASSED = {
    "accounting_identity": 1,
    "timestamp_order": 1,
    "cost_once": 1,
    "net_of_cost": 1,
    "deterministic": 1,
    "evidence_complete": 1,
}


def _probe_candles(
    rows: Sequence[tuple[float, float, float, float]],
    *,
    preload_row: tuple[float, float, float, float] = (100.0, 101.0, 99.0, 100.0),
    preload: int = 9,
) -> list[Candle]:
    prices = [preload_row] * preload + list(rows)
    return [
        Candle(
            symbol="BTCUSDT",
            exchange="binance",
            timeframe="1h",
            open_time=_BASE - timedelta(hours=preload) + timedelta(hours=index),
            close_time=_BASE - timedelta(hours=preload - 1) + timedelta(hours=index),
            open=open_price,
            high=high,
            low=low,
            close=close,
            volume=100.0,
            quote_volume=10_000.0,
            trade_count=10,
        )
        for index, (open_price, high, low, close) in enumerate(prices)
    ]


def _liquidation_probe_candles(side: PositionSide, *, flat_before: int = 0) -> list[Candle]:
    """Nine preload bars (100, 101, 99, 100), flat_before bars (100, 100.5, 99.5, 100), then:

    long: (100, 100.5, 99.5, 100), (110, 111, 109, 110), (110, 110.5, 86, 87),
    (87, 88, 86.5, 87.5); short: (100, 100.5, 99.5, 100), (90, 91, 89, 90),
    (90, 109, 89.5, 108), (108, 108.5, 107, 108).
    """
    return _probe_candles([_FLAT_ROW] * flat_before + list(_PROBE_ROWS[side]))


def _gap_probe_candles(side: PositionSide) -> list[Candle]:
    """Nine preload bars, then:

    long: (100, 100.5, 99.5, 100), (80, 81, 60, 80), (80, 86, 79, 85.5), (85.5, 86, 85, 85.5);
    short: (100, 100.5, 99.5, 100), (120, 121, 119, 120), (120, 121, 114, 114.5),
    (114.5, 115, 114, 114.5).
    """
    return _probe_candles(_GAP_ROWS[side])


def _flat_candles() -> list[Candle]:
    """Nine preload bars and four evaluation bars, all (100, 100.5, 99.5, 100)."""
    return _probe_candles([_FLAT_ROW] * 4, preload_row=_FLAT_ROW)


def _liquidation_probe(
    signals: Mapping[int, tuple[float | None, float | None, int]],
    *,
    market_type: MarketType = MarketType.FUTURES,
    price: float | None = None,
) -> type:
    """A _HoldStrategy subclass emitting one TradingSignal per hour offset from _BASE:
    (stop, target, leverage), price = close unless price is given, reason "issue-70-example"."""

    class _LiquidationProbeStrategy(_HoldStrategy):
        def analyze(
            self,
            market_data: dict[str, object],
            current_position: Position | None,
        ) -> TradingSignal | None:
            del current_position
            candle = market_data["candle"]
            assert isinstance(candle, Candle)
            offset = int((candle.open_time - _BASE) / timedelta(hours=1))
            if offset not in signals:
                return None
            stop, target, leverage = signals[offset]
            return TradingSignal(
                symbol=candle.symbol,
                timestamp=candle.close_time,
                confidence=0.8,
                price=candle.close if price is None else price,
                stop_loss=stop,
                take_profit=target,
                market_type=market_type,
                leverage=leverage,
                reason=_ISSUE_70_REASON,
                metadata={"fixture": True},
            )

    return _LiquidationProbeStrategy


class _ManagedLiquidationStrategy:
    """DecisionIntent ENTER_LONG at _BASE with reason "issue-70-managed"; supports only the
    manual policy (MoneyManagementSupport(supported=("manual",), default="manual", ...))."""

    VERSION: ClassVar[str] = "1.0.0"

    def __init__(self, config: ResolvedConfig) -> None:
        self.config = config

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = _Strategy.get_metadata()
        metadata.required_indicators = []
        metadata.min_history = 1
        metadata.money_management = MoneyManagementSupport(
            supported=("manual",),
            default="manual",
            supports_external_stop=True,
            supports_external_take_profit=True,
            supports_signal_exit=True,
        )
        metadata.decision_contract = StrategyDecisionContract.DECISION_INTENT
        return metadata

    @classmethod
    def get_parameter_schema(cls) -> ParameterSchema:
        return ParameterSchema(fields={})

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> DecisionIntent | None:
        candle = market_data["candle"]
        assert isinstance(candle, Candle)
        if candle.open_time != _BASE or current_position is not None:
            return None
        return DecisionIntent(
            action=DecisionAction.ENTER_LONG,
            symbol=candle.symbol,
            timestamp=candle.close_time,
            reference_price=float(candle.close),
            confidence=0.8,
            reason="issue-70-managed",
            metadata={"fixture": True},
        )


def _liquidation_probe_engine(
    root: Path, adaptee: type, candles: list[Candle], **config_update: object
) -> tuple[Engine, RunConfig, _Broker, BacktestEvidenceSink]:
    base = _config(run_name="issue-seventy")
    cost_update = cast(Mapping[str, Decimal], config_update.pop("cost_values", {}))
    config = base.model_copy(
        update={
            "strategy_id": "hold-fixture",
            **config_update,
            "cost_values": {**base.cost_values, **cost_update},
        }
    )
    costs = BacktestCostModel(config.cost_values)
    plugins = InProcessStrategyRegistry()
    plugins.register("hold-fixture", adaptee)
    broker = _Broker(costs)
    sink = BacktestEvidenceSink(root)
    engine = Engine(
        _Feed(candles),
        broker,
        BacktestClock.from_candles(candles),
        costs,
        sink,
        _Catalog(),
        AdapterManager(
            _HoldStrategyCatalog(adaptee),
            plugins,
            money_management_policies=registered_money_management(),
        ),
        prereg=_prereg(),
    )
    return engine, config, broker, sink


def _run_liquidation_probe(
    tmp_path: Path, adaptee: type, candles: list[Candle], **config_update: object
) -> tuple[RunResult, _Broker, BacktestEvidenceSink]:
    """Run like _contract_engine with _config() costs updated by config_update
    (cost_values are merged into _config().cost_values) and strategy_id "hold-fixture"."""
    engine, config, broker, sink = _liquidation_probe_engine(
        tmp_path, adaptee, candles, **config_update
    )
    return engine.run(config), broker, sink


def _entry_fill(stop: float, *, price: str = "110") -> tuple[Fill, TradingSignal]:
    """A LONG opening Fill (order bt-order-00000001, quantity 6.66666667, zero fee and
    slippage, timestamp _BASE + 1h + 1ms) and its 5x TradingSignal at price 100."""
    fill = Fill(
        order_id="bt-order-00000001",
        symbol="BTCUSDT",
        side=OrderSide.BUY,
        position_side=PositionSide.LONG,
        reference_price=Decimal(price),
        price=Decimal(price),
        quantity=Decimal("6.66666667"),
        fee=Decimal("0"),
        slippage=Decimal("0"),
        liquidity="taker",
        timestamp=_BASE + timedelta(hours=1, milliseconds=1),
        reduce_only=False,
        exit_reason=None,
    )
    signal = TradingSignal(
        symbol="BTCUSDT",
        timestamp=_BASE + timedelta(hours=1),
        confidence=0.8,
        price=100.0,
        stop_loss=stop,
        take_profit=None,
        market_type=MarketType.FUTURES,
        leverage=5,
        reason=_ISSUE_70_REASON,
        metadata={},
    )
    return fill, signal


def _direct_check_engine(tmp_path: Path) -> Engine:
    engine = _engine(tmp_path, _Catalog(), [])
    engine.config = _config()
    engine._cash = Decimal("10000")  # noqa: SLF001
    return engine


def _ms(value: datetime) -> int:
    return int(value.timestamp() * 1_000)


def _decimal(value: int | None) -> Decimal | None:
    return None if value is None else restore_decimal(value)


def _entry_check_rows(connection: sqlite3.Connection) -> list[tuple[object, ...]]:
    """Return check rows with scaled prices restored to Decimal (run_id left out)."""
    rows = connection.execute(
        """
        SELECT entry_check_id, decision_id, candidate_id, checked_at, position_side,
               leverage, maintenance_margin_rate, reference_price, fill_price,
               fill_quantity, liquidation_price, stop_price, outcome
        FROM ENTRY_LIQUIDATION_CHECK
        ORDER BY entry_check_id
        """
    ).fetchall()
    return [(*row[:7], *(_decimal(value) for value in row[7:12]), row[12]) for row in rows]


def _candidate_rows(connection: sqlite3.Connection) -> list[tuple[object, ...]]:
    rows = connection.execute(
        """
        SELECT candidate_id, ts, trigger_rule, passed_filters_json, blocked_by,
               would_be_side, would_be_qty, realized, linked_trade_id
        FROM CANDIDATE_EVENT
        ORDER BY candidate_id
        """
    ).fetchall()
    return [(*row[:6], _decimal(row[6]), *row[7:]) for row in rows]


def _assert_six_checks_pass(result: RunResult) -> None:
    assert result.integrity_status == "passed"
    with sqlite3.connect(result.evidence_path) as connection:
        assert (
            dict(connection.execute("SELECT check_name, passed FROM INTEGRITY_CHECK").fetchall())
            == _SIX_CHECKS_PASSED
        )


def _count(connection: sqlite3.Connection, table: str) -> int:
    return int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])


def _cash_balances(connection: sqlite3.Connection) -> set[Decimal | None]:
    return {
        _decimal(row[0])
        for row in connection.execute("SELECT cash_balance FROM PORTFOLIO_PNL").fetchall()
    }


def _opening_position(side: PositionSide, entry: str, liquidation: str) -> Position:
    book = PositionBook()
    book.apply(
        Fill(
            order_id="bt-order-00000001",
            symbol="BTCUSDT",
            side=OrderSide.BUY if side is PositionSide.LONG else OrderSide.SELL,
            position_side=side,
            reference_price=Decimal(entry),
            price=Decimal(entry),
            quantity=Decimal("6.66666667"),
            fee=Decimal("0"),
            slippage=Decimal("0"),
            liquidity="taker",
            timestamp=_BASE + timedelta(hours=1, milliseconds=1),
            reduce_only=False,
            exit_reason=None,
        ),
        leverage=5,
        margin_type=MarginType.ISOLATED,
        liquidation_price=Decimal(liquidation),
    )
    position = book.get("BTCUSDT", side)
    assert position is not None
    return position


_TICK = Decimal("0.00000001")
_LIQUIDATION_AT = {PositionSide.LONG: ("110", "88.44"), PositionSide.SHORT: ("90", "107.64")}


@pytest.mark.parametrize(
    ("side", "stop_offset", "expected_reason"),
    [
        (PositionSide.LONG, -_TICK, ExitReason.LIQUIDATION),
        (PositionSide.LONG, Decimal("0"), ExitReason.STOP_LOSS),
        (PositionSide.LONG, _TICK, ExitReason.STOP_LOSS),
        (PositionSide.SHORT, _TICK, ExitReason.LIQUIDATION),
        (PositionSide.SHORT, Decimal("0"), ExitReason.STOP_LOSS),
        (PositionSide.SHORT, -_TICK, ExitReason.STOP_LOSS),
    ],
    ids=["long-beyond", "long-equal", "long-inside", "short-beyond", "short-equal", "short-inside"],
)
def test_entry_check_stop_rule_mirrors_the_trigger_resolver(
    side: PositionSide, stop_offset: Decimal, expected_reason: ExitReason
) -> None:
    entry, liquidation = _LIQUIDATION_AT[side]
    position = _opening_position(side, entry, liquidation)
    stop = Decimal(liquidation) + stop_offset
    both_touched = Candle(
        symbol="BTCUSDT",
        exchange="binance",
        timeframe="1h",
        open_time=_BASE + timedelta(hours=2),
        close_time=_BASE + timedelta(hours=3),
        open=100.0,
        high=100.5 if side is PositionSide.LONG else 120.0,
        low=80.0 if side is PositionSide.LONG else 99.5,
        close=100.0,
        volume=100.0,
        quote_volume=10_000.0,
        trade_count=10,
    )
    exit_fill = resolve_triggers(
        position,
        [both_touched],
        BacktestCostModel(_config().cost_values),
        stop_price=stop,
        entry_time=None,
    )

    assert exit_fill is not None
    assert exit_fill.exit_reason is expected_reason
    kept = engine_module._stop_survives_liquidation(side, Decimal(liquidation), stop)  # noqa: SLF001
    assert kept is (expected_reason is ExitReason.STOP_LOSS)


@pytest.mark.parametrize(
    ("side", "price_offset"),
    [
        (PositionSide.LONG, -_TICK),
        (PositionSide.LONG, Decimal("0")),
        (PositionSide.LONG, _TICK),
        (PositionSide.SHORT, -_TICK),
        (PositionSide.SHORT, Decimal("0")),
        (PositionSide.SHORT, _TICK),
    ],
    ids=["long-below", "long-equal", "long-above", "short-below", "short-equal", "short-above"],
)
def test_entry_check_fill_rule_mirrors_the_liquidation_trigger(
    side: PositionSide, price_offset: Decimal
) -> None:
    entry, liquidation = _LIQUIDATION_AT[side]
    position = _opening_position(side, entry, liquidation)
    market_price = Decimal(liquidation) + price_offset

    clears = engine_module._fill_clears_liquidation(  # noqa: SLF001
        side, market_price, Decimal(liquidation)
    )

    assert clears is not is_liquidation_triggered(position, market_price)
    if price_offset == 0:
        assert clears is False


def test_entry_check_rules_reject_an_ambiguous_side() -> None:
    with pytest.raises(ValueError, match="entry direction is ambiguous for PositionSide.BOTH"):
        engine_module._stop_survives_liquidation(  # noqa: SLF001
            PositionSide.BOTH, Decimal("88.44"), Decimal("85")
        )
    with pytest.raises(ValueError, match="entry direction is ambiguous for PositionSide.BOTH"):
        engine_module._fill_clears_liquidation(  # noqa: SLF001
            PositionSide.BOTH, Decimal("110"), Decimal("88.44")
        )


@pytest.mark.parametrize(
    "case",
    ["reduce_only", "active_trade", "spot", "no_signal", "no_stop"],
)
def test_entry_check_is_skipped_when_it_does_not_apply(tmp_path: Path, case: str) -> None:
    engine = _direct_check_engine(tmp_path)
    fill, signal = _entry_fill(85.0)
    checked_fill: Fill = fill
    checked_signal: TradingSignal | None = signal
    if case == "reduce_only":
        checked_fill = replace(fill, reduce_only=True)
    elif case == "active_trade":
        engine._active_trade = engine_module._ActiveTrade(  # noqa: SLF001
            trade_id=1,
            entry_execution_id=1,
            entry_fill=fill,
            signal=signal,
            r0=None,
            candidate_id=None,
            total_fee=Decimal("0"),
            slippage=Decimal("0"),
        )
    elif case == "spot":
        engine.config = _config().model_copy(update={"market_type": "spot"})
    elif case == "no_signal":
        checked_signal = None
    else:
        checked_signal = replace(signal, stop_loss=None)

    assert engine._entry_liquidation_check(checked_fill, checked_signal) is None  # noqa: SLF001


def test_entry_check_is_absent_for_a_take_profit_only_entry_that_still_liquidates(
    tmp_path: Path,
) -> None:
    result, _, _ = _run_liquidation_probe(
        tmp_path,
        _liquidation_probe({0: (None, 200.0, 5)}),
        _liquidation_probe_candles(PositionSide.LONG),
        sizing_method="pct",
        position_size_pct=0.2,
        risk_per_trade=None,
    )

    with sqlite3.connect(result.evidence_path) as connection:
        assert _count(connection, "ENTRY_LIQUIDATION_CHECK") == 0
        trades = connection.execute("SELECT exit_reason, exit_price, r0 FROM TRADE").fetchall()
    assert [(reason, _decimal(price), r0) for reason, price, r0 in trades] == [
        ("LIQUIDATION", Decimal("88.44"), None)
    ]
    _assert_six_checks_pass(result)


def test_entry_check_is_absent_for_a_spot_entry(tmp_path: Path) -> None:
    result, _, _ = _run_liquidation_probe(
        tmp_path,
        _liquidation_probe({0: (85.0, None, 1)}, market_type=MarketType.SPOT),
        _liquidation_probe_candles(PositionSide.LONG),
        market_type="spot",
    )

    with sqlite3.connect(result.evidence_path) as connection:
        assert _count(connection, "ENTRY_LIQUIDATION_CHECK") == 0
        assert connection.execute("SELECT exit_reason, liquidated FROM TRADE").fetchall() == [
            ("END_OF_DATA", 0)
        ]
    _assert_six_checks_pass(result)


@pytest.mark.parametrize(
    ("side", "stop", "boundary", "r0"),
    [
        (PositionSide.LONG, 88.44, "88.44", "186.50519029"),
        (PositionSide.SHORT, 107.64, "107.64", "230.89005243"),
        (PositionSide.LONG, 88.439999995, "88.44", "186.50519029"),
        (PositionSide.SHORT, 107.640000005, "107.64", "230.89005226"),
    ],
    ids=["long-equal", "short-equal", "long-half-even", "short-half-even"],
)
def test_entry_check_records_one_safe_row_for_a_kept_stop(
    tmp_path: Path, side: PositionSide, stop: float, boundary: str, r0: str
) -> None:
    # The entry bar is 02:00 to 03:00, so no funding boundary moves the liquidation
    # price before the first POSITION row.
    result, _, _ = _run_liquidation_probe(
        tmp_path,
        _liquidation_probe({0: (stop, None, 5)}),
        _liquidation_probe_candles(side),
    )

    with sqlite3.connect(result.evidence_path) as connection:
        rows = _entry_check_rows(connection)
        first_position_liquidation = connection.execute(
            """
            SELECT liquidation_price
            FROM POSITION
            WHERE trade_id IS NOT NULL
            ORDER BY position_seq
            LIMIT 1
            """
        ).fetchone()[0]
        trades = connection.execute("SELECT exit_reason, exit_price, r0 FROM TRADE").fetchall()
    assert len(rows) == 1
    (row,) = rows
    assert row[2] is None
    assert row[4] == side.name
    assert row[10] == Decimal(boundary)
    assert row[11] == Decimal(boundary)
    assert row[12] == "safe"
    assert _decimal(first_position_liquidation) == row[10]
    assert [(reason, _decimal(price), _decimal(risk)) for reason, price, risk in trades] == [
        ("STOP_LOSS", Decimal(boundary), Decimal(r0))
    ]
    _assert_six_checks_pass(result)


@pytest.mark.parametrize("stop", [88.44, 85.0], ids=["kept-stop", "stop-beyond"])
def test_entry_check_without_a_decision_is_an_invariant_error(tmp_path: Path, stop: float) -> None:
    engine = _direct_check_engine(tmp_path)
    fill, signal = _entry_fill(stop)

    with pytest.raises(ValueError, match="an entry liquidation check requires its decision"):
        engine._apply_fill(fill, decision_id=None, signal=signal, candidate_id=1)  # noqa: SLF001

    assert engine._sequence["entry_check"] == 0  # noqa: SLF001
    assert engine._sequence["execution"] == 0  # noqa: SLF001
    assert engine._cash == Decimal("10000")  # noqa: SLF001
    assert engine._current_position() is None  # noqa: SLF001


def _assert_refused_issue_example(
    result: RunResult,
    broker: _Broker,
    sink: BacktestEvidenceSink,
    *,
    side: PositionSide,
    fill_price: str,
    liquidation: str,
    stop: str,
) -> None:
    assert len(broker.fills) == 1
    discarded = broker.fills[0]
    assert discarded.reduce_only is False
    assert discarded.price == Decimal(fill_price)
    assert discarded.quantity == Decimal("6.66666667")
    with sqlite3.connect(result.evidence_path) as connection:
        assert _count(connection, "EXECUTION") == 0
        assert _count(connection, "TRADE") == 0
        assert _entry_check_rows(connection) == [
            (
                1,
                1,
                1,
                _ms(_BASE + timedelta(hours=1, milliseconds=1)),
                side.name,
                5,
                "0.004",
                Decimal(fill_price),
                Decimal(fill_price),
                Decimal("6.66666667"),
                Decimal(liquidation),
                Decimal(stop),
                "entry_rejected",
            )
        ]
        assert _candidate_rows(connection) == [
            (
                1,
                _ms(_BASE + timedelta(hours=1)),
                _ISSUE_70_REASON,
                '["exposure_limit"]',
                "liquidation_before_stop",
                side.name,
                Decimal("6.66666667"),
                0,
                None,
            )
        ]
        assert _cash_balances(connection) == {Decimal("10000")}
    _assert_six_checks_pass(result)
    complete = sink.integrity_details["evidence_complete"]
    assert complete["missing_executions"] == []
    assert complete["entry_check_failures"] == []


def test_entry_check_refuses_the_issue_70_long_example(tmp_path: Path) -> None:
    # Issue 70: 5x long planned at 100 with stop 85 passes the plan-time check (liquidation
    # 80.4), but the next bar fills at 110, whose liquidation price 88.44 lies above 85.
    result, broker, sink = _run_liquidation_probe(
        tmp_path,
        _liquidation_probe({0: (85.0, None, 5)}),
        _liquidation_probe_candles(PositionSide.LONG),
    )

    _assert_refused_issue_example(
        result,
        broker,
        sink,
        side=PositionSide.LONG,
        fill_price="110",
        liquidation="88.44",
        stop="85",
    )


def test_entry_check_refuses_the_mirrored_short(tmp_path: Path) -> None:
    result, broker, sink = _run_liquidation_probe(
        tmp_path,
        _liquidation_probe({0: (115.0, None, 5)}),
        _liquidation_probe_candles(PositionSide.SHORT),
    )

    _assert_refused_issue_example(
        result,
        broker,
        sink,
        side=PositionSide.SHORT,
        fill_price="90",
        liquidation="107.64",
        stop="115",
    )


@pytest.mark.parametrize(
    ("side", "stop", "recorded_stop", "would_be_qty"),
    [
        (PositionSide.LONG, 88.43, "88.43", "8.64304235"),
        (PositionSide.SHORT, 107.65, "107.65", "13.07189542"),
        (PositionSide.LONG, 88.43999999, "88.43999999", "8.65051902"),
        (PositionSide.SHORT, 107.64000001, "107.64000001", "13.08900522"),
        (PositionSide.LONG, 88.439999985, "88.43999998", "8.65051902"),
        (PositionSide.SHORT, 107.640000015, "107.64000002", "13.08900520"),
    ],
    ids=[
        "long-cent",
        "short-cent",
        "long-tick",
        "short-tick",
        "long-half-even",
        "short-half-even",
    ],
)
def test_entry_check_refuses_a_stop_just_beyond_liquidation(
    tmp_path: Path, side: PositionSide, stop: float, recorded_stop: str, would_be_qty: str
) -> None:
    result, _, _ = _run_liquidation_probe(
        tmp_path,
        _liquidation_probe({0: (stop, None, 5)}),
        _liquidation_probe_candles(side),
    )

    with sqlite3.connect(result.evidence_path) as connection:
        rows = _entry_check_rows(connection)
        candidates = _candidate_rows(connection)
        assert _count(connection, "TRADE") == 0
    assert [(row[11], row[12]) for row in rows] == [(Decimal(recorded_stop), "entry_rejected")]
    assert [(row[4], row[6]) for row in candidates] == [
        ("liquidation_before_stop", Decimal(would_be_qty))
    ]


def _reversal_probe(
    tmp_path: Path, **config_update: object
) -> tuple[RunResult, _Broker, BacktestEvidenceSink]:
    return _run_liquidation_probe(
        tmp_path,
        _liquidation_probe({0: (50.0, None, 1), 2: (115.0, None, 5)}),
        _probe_candles(_REVERSAL_ROWS),
        **config_update,
    )


def test_entry_check_refuses_a_reversal_entry_and_leaves_the_position_flat(
    tmp_path: Path,
) -> None:
    result, _, _ = _reversal_probe(tmp_path)

    with sqlite3.connect(result.evidence_path) as connection:
        executions = connection.execute(
            "SELECT reduce_only, position_side, exit_reason FROM EXECUTION ORDER BY execution_id"
        ).fetchall()
        trades = connection.execute("SELECT exit_reason FROM TRADE").fetchall()
        rows = _entry_check_rows(connection)
        candidates = _candidate_rows(connection)
        open_positions = connection.execute(
            "SELECT open_positions FROM PORTFOLIO_PNL ORDER BY equity_seq DESC LIMIT 1"
        ).fetchone()
    assert executions == [(0, "LONG", None), (1, "LONG", "REVERSAL")]
    assert trades == [("REVERSAL",)]
    assert [(row[4], row[5], row[10], row[11], row[2], row[12]) for row in rows] == [
        ("LONG", 1, Decimal("0.4"), Decimal("50"), None, "safe"),
        ("SHORT", 5, Decimal("107.64"), Decimal("115"), 2, "entry_rejected"),
    ]
    assert candidates[1][0] == 2
    assert candidates[1][4] == "liquidation_before_stop"
    assert candidates[1][6] == Decimal("6.65333333")
    assert open_positions == (0,)
    _assert_six_checks_pass(result)


def _insert_decision(
    connection: sqlite3.Connection,
    run_id: str,
    decision_id: int,
    action: str,
    *,
    side: str = "LONG",
    ts: int,
) -> None:
    connection.execute(
        """
        INSERT INTO DECISION (
            decision_id, run_id, signal_id, decision_ts, action, intended_side,
            framework_compliant
        ) VALUES (?, ?, 1, ?, ?, ?, 1)
        """,
        (decision_id, run_id, ts, action, side),
    )


def _insert_skip(connection: sqlite3.Connection, run_id: str, decision_id: int, ts: int) -> None:
    connection.execute(
        """
        INSERT INTO DECISION (
            decision_id, run_id, decision_ts, action, skip_reason, framework_compliant
        ) VALUES (?, ?, ?, 'skip', 'no_position', 1)
        """,
        (decision_id, run_id, ts),
    )


def _insert_candidate(
    connection: sqlite3.Connection,
    run_id: str,
    candidate_id: int,
    *,
    ts: int,
    symbol: str = "BTCUSDT",
    trigger: str = _ISSUE_70_REASON,
    qty: int | None = 666_666_667,
) -> None:
    connection.execute(
        """
        INSERT INTO CANDIDATE_EVENT (
            candidate_id, run_id, ts, symbol, trigger_rule, blocked_by,
            would_be_side, would_be_qty, realized
        ) VALUES (?, ?, ?, ?, ?, 'liquidation_before_stop', 'LONG', ?, 0)
        """,
        (candidate_id, run_id, ts, symbol, trigger, qty),
    )


def _insert_check(
    connection: sqlite3.Connection,
    run_id: str,
    entry_check_id: int,
    decision_id: int,
    *,
    outcome: str,
    checked_at: int,
    candidate_id: int | None = None,
    stop: int = 9_000_000_000,
) -> None:
    connection.execute(
        """
        INSERT INTO ENTRY_LIQUIDATION_CHECK VALUES (
            ?, ?, ?, ?, ?, 'LONG', 5, '0.004', 11000000000, 11000000000,
            666666667, 8844000000, ?, ?
        )
        """,
        (entry_check_id, run_id, decision_id, candidate_id, checked_at, stop, outcome),
    )


def _insert_execution(
    connection: sqlite3.Connection,
    run_id: str,
    execution_id: int,
    decision_id: int,
    *,
    reduce_only: int,
    side: str,
    reason: str | None,
    ts: int,
) -> None:
    connection.execute(
        """
        INSERT INTO EXECUTION (
            execution_id, run_id, decision_id, order_id, execution_ts, symbol, side,
            position_side, reference_price, price, quantity, notional, reduce_only,
            exit_reason
        ) VALUES (?, ?, ?, 'x', ?, 'BTCUSDT', 'SELL', ?, 9000000000, 9000000000,
                  200000000, 18000000000, ?, ?)
        """,
        (execution_id, run_id, decision_id, ts, side, reduce_only, reason),
    )


def _decision_ts(connection: sqlite3.Connection, decision_id: int) -> int:
    return int(
        connection.execute(
            "SELECT decision_ts FROM DECISION WHERE decision_id = ?", (decision_id,)
        ).fetchone()[0]
    )


_REFUSAL_DECISION_TS = _ms(_BASE + timedelta(hours=1))


def _tamper_drop_check_one(connection: sqlite3.Connection, run_id: str) -> None:
    del run_id
    connection.execute("DELETE FROM ENTRY_LIQUIDATION_CHECK WHERE entry_check_id = 1")


def _tamper_safe_row_without_fill(connection: sqlite3.Connection, run_id: str) -> None:
    _insert_decision(connection, run_id, 99, "enter", ts=_REFUSAL_DECISION_TS)
    _insert_check(connection, run_id, 2, 99, outcome="safe", checked_at=_REFUSAL_DECISION_TS + 1)


def _tamper_refusal_on_exit(connection: sqlite3.Connection, run_id: str) -> None:
    _insert_decision(connection, run_id, 98, "exit", ts=_REFUSAL_DECISION_TS)
    _insert_candidate(connection, run_id, 98, ts=_REFUSAL_DECISION_TS)
    _insert_check(
        connection,
        run_id,
        2,
        98,
        outcome="entry_rejected",
        checked_at=_REFUSAL_DECISION_TS + 1,
        candidate_id=98,
        stop=8_500_000_000,
    )


def _tamper_reverse_without_exit_leg(connection: sqlite3.Connection, run_id: str) -> None:
    _insert_decision(connection, run_id, 97, "reverse", ts=_REFUSAL_DECISION_TS)
    _insert_candidate(connection, run_id, 97, ts=_REFUSAL_DECISION_TS)
    _insert_check(
        connection,
        run_id,
        2,
        97,
        outcome="entry_rejected",
        checked_at=_REFUSAL_DECISION_TS + 1,
        candidate_id=97,
        stop=8_500_000_000,
    )


def _tamper_reverse_with_only_exit_leg(connection: sqlite3.Connection, run_id: str) -> None:
    _insert_decision(connection, run_id, 96, "reverse", side="SHORT", ts=_REFUSAL_DECISION_TS)
    _insert_execution(
        connection,
        run_id,
        90,
        96,
        reduce_only=1,
        side="LONG",
        reason="REVERSAL",
        ts=_REFUSAL_DECISION_TS + 1,
    )


def _tamper_candidate_blocked_by_other(connection: sqlite3.Connection, run_id: str) -> None:
    del run_id
    connection.execute(
        "UPDATE CANDIDATE_EVENT SET blocked_by = 'exposure_limit' WHERE candidate_id = 1"
    )


def _tamper_candidate_repointed(connection: sqlite3.Connection, run_id: str) -> None:
    _insert_candidate(
        connection,
        run_id,
        42,
        ts=_REFUSAL_DECISION_TS + 2 * 60 * 60 * 1_000,
        symbol="ETHUSDT",
        trigger="unrelated",
        qty=None,
    )
    connection.execute(
        "UPDATE ENTRY_LIQUIDATION_CHECK SET candidate_id = 42 WHERE entry_check_id = 1"
    )
    connection.execute("DELETE FROM CANDIDATE_EVENT WHERE candidate_id = 1")


def _tamper_checked_at_decision(connection: sqlite3.Connection, run_id: str) -> None:
    del run_id
    connection.execute(
        "UPDATE ENTRY_LIQUIDATION_CHECK SET checked_at = ? WHERE entry_check_id = 1",
        (_REFUSAL_DECISION_TS,),
    )


def _tamper_checked_at_too_late(connection: sqlite3.Connection, run_id: str) -> None:
    del run_id
    connection.execute(
        "UPDATE ENTRY_LIQUIDATION_CHECK SET checked_at = checked_at + ? WHERE entry_check_id = 1",
        (2 * 60 * 60 * 1_000,),
    )


def _tamper_refusal_beside_opening_fill(connection: sqlite3.Connection, run_id: str) -> None:
    _insert_execution(
        connection,
        run_id,
        90,
        1,
        reduce_only=0,
        side="LONG",
        reason=None,
        ts=_decision_ts(connection, 1) + 1,
    )


def _tamper_reversal_exit_side(side: str) -> Callable[[sqlite3.Connection, str], None]:
    def tamper(connection: sqlite3.Connection, run_id: str) -> None:
        del run_id
        connection.execute("UPDATE EXECUTION SET position_side = ? WHERE execution_id = 2", (side,))

    return tamper


def _tamper_duplicate_reversal_exit(connection: sqlite3.Connection, run_id: str) -> None:
    _insert_execution(
        connection,
        run_id,
        90,
        2,
        reduce_only=1,
        side="LONG",
        reason="REVERSAL",
        ts=_decision_ts(connection, 2) + 1,
    )


def _tamper_candidate_column(
    column: str, value_sql: str
) -> Callable[[sqlite3.Connection, str], None]:
    """Break exactly one candidate predicate of the refused row's candidate."""

    def tamper(connection: sqlite3.Connection, run_id: str) -> None:
        del run_id
        connection.execute(
            f"UPDATE CANDIDATE_EVENT SET {column} = {value_sql} WHERE candidate_id = 1"
        )

    return tamper


def _tamper_sql(*statements: str) -> Callable[[sqlite3.Connection, str], None]:
    """Apply fixed UPDATE statements that each change one recorded value."""

    def tamper(connection: sqlite3.Connection, run_id: str) -> None:
        del run_id
        for statement in statements:
            connection.execute(statement)

    return tamper


def _tamper_decision_stop_null(connection: sqlite3.Connection, run_id: str) -> None:
    del run_id
    connection.execute("UPDATE DECISION SET stop_price = NULL WHERE decision_id = 1")


def _tamper_safe_stop_null(connection: sqlite3.Connection, run_id: str) -> None:
    del run_id
    connection.execute(
        "UPDATE ENTRY_LIQUIDATION_CHECK SET stop_price = NULL WHERE entry_check_id = 1"
    )


def _tamper_opening_fill_on_skip(connection: sqlite3.Connection, run_id: str) -> None:
    _insert_skip(connection, run_id, 94, _REFUSAL_DECISION_TS)
    _insert_execution(
        connection,
        run_id,
        90,
        94,
        reduce_only=0,
        side="LONG",
        reason=None,
        ts=_REFUSAL_DECISION_TS + 1,
    )


def _tamper_end_of_data_close_on_skip(connection: sqlite3.Connection, run_id: str) -> None:
    end_of_data_ts = int(
        connection.execute(
            "SELECT execution_ts FROM EXECUTION WHERE exit_reason = 'END_OF_DATA'"
        ).fetchone()[0]
    )
    _insert_skip(connection, run_id, 93, end_of_data_ts - 1)
    connection.execute("UPDATE EXECUTION SET decision_id = 93 WHERE exit_reason = 'END_OF_DATA'")


def _sequence_probe(root: Path) -> tuple[Engine, RunResult, _Broker, BacktestEvidenceSink]:
    engine, config, broker, sink = _liquidation_probe_engine(
        root,
        _liquidation_probe({0: (85.0, None, 5), 1: (50.0, None, 1)}),
        _probe_candles(_SEQUENCE_ROWS),
    )
    return engine, engine.run(config), broker, sink


_AUDIT_TAMPER_CASES = {
    "a_drop_refusal_row": ("refusal", _tamper_drop_check_one, (False, True, [1], [], [])),
    "b_safe_row_on_unexecuted_enter": (
        "refusal",
        _tamper_safe_row_without_fill,
        (False, True, [99], [2], []),
    ),
    "c_refusal_on_exit": ("refusal", _tamper_refusal_on_exit, (False, True, [98], [2], [])),
    "d_reverse_without_exit_leg": (
        "refusal",
        _tamper_reverse_without_exit_leg,
        (False, True, [97], [], []),
    ),
    "e_reverse_with_only_exit_leg": (
        "refusal",
        _tamper_reverse_with_only_exit_leg,
        (False, True, [96], [], []),
    ),
    "f_candidate_blocked_by_other": (
        "refusal",
        _tamper_candidate_blocked_by_other,
        (False, True, [], [1], []),
    ),
    "f2_candidate_repointed": (
        "refusal",
        _tamper_candidate_repointed,
        (False, True, [], [1], []),
    ),
    "g_checked_at_decision": ("refusal", _tamper_checked_at_decision, (True, False, [], [], [])),
    "g2_checked_at_too_late": ("refusal", _tamper_checked_at_too_late, (True, False, [], [], [])),
    "d2_refusal_beside_opening_fill": (
        "refusal",
        _tamper_refusal_beside_opening_fill,
        (False, True, [1], [1], []),
    ),
    "a2_drop_safe_row": ("reversal", _tamper_drop_check_one, (False, True, [], [], [1])),
    "r1_reversal_exit_short": (
        "reversal",
        _tamper_reversal_exit_side("SHORT"),
        (False, True, [2], [], []),
    ),
    "r2_duplicate_reversal_exit": (
        "reversal",
        _tamper_duplicate_reversal_exit,
        (False, True, [2], [], []),
    ),
    "r3_reversal_exit_both": (
        "reversal",
        _tamper_reversal_exit_side("BOTH"),
        (False, True, [2], [], []),
    ),
    "n1_safe_stop_null": ("reversal", _tamper_safe_stop_null, (False, True, [], [1], [])),
    "n2_refused_null_stop_without_decision_stop": (
        "big_stop_refusal",
        _tamper_decision_stop_null,
        (False, True, [], [1], []),
    ),
    "n3_safe_null_stop_without_decision_stop": (
        "big_stop_safe",
        _tamper_decision_stop_null,
        (False, True, [], [1], []),
    ),
    "f3_candidate_quantity_only": (
        "refusal",
        _tamper_candidate_column("would_be_qty", "would_be_qty + 1"),
        (False, True, [], [1], []),
    ),
    "f4_candidate_symbol_only": (
        "refusal",
        _tamper_candidate_column("symbol", "'ETHUSDT'"),
        (False, True, [], [1], []),
    ),
    "f5_candidate_reason_only": (
        "refusal",
        _tamper_candidate_column("trigger_rule", "'unrelated'"),
        (False, True, [], [1], []),
    ),
    "f6_candidate_after_decision_only": (
        "refusal",
        _tamper_candidate_column("ts", str(_REFUSAL_DECISION_TS + 1)),
        (False, True, [], [1], []),
    ),
    # Only the refused candidate's side differs from the check row.
    "f7_candidate_side_only": (
        "refusal",
        _tamper_candidate_column("would_be_side", "'SHORT'"),
        (False, True, [], [1], []),
    ),
    # The refused row and its candidate both flipped to SHORT: the table CHECK still
    # accepts it (a 110 fill above an 88.44 liquidation price is refused for a short), so
    # only the comparison with the decision's intended side catches it.
    "f8_refusal_and_candidate_side_flipped": (
        "refusal",
        _tamper_sql(
            "UPDATE ENTRY_LIQUIDATION_CHECK SET position_side = 'SHORT' WHERE entry_check_id = 1",
            "UPDATE CANDIDATE_EVENT SET would_be_side = 'SHORT' WHERE candidate_id = 1",
        ),
        (False, True, [], [1], []),
    ),
    # A safe row must match the opening fill it checked, one column at a time. The safe
    # long row checked a fill at 100 against a 0.4 liquidation price, so a one-unit change
    # keeps the table CHECK and the one-timeframe lag satisfied.
    "m1_safe_row_fill_price_only": (
        "reversal",
        _tamper_sql(
            "UPDATE ENTRY_LIQUIDATION_CHECK SET fill_price = fill_price + 1"
            " WHERE entry_check_id = 1"
        ),
        (False, True, [], [1], []),
    ),
    "m2_safe_row_checked_at_only": (
        "reversal",
        _tamper_sql(
            "UPDATE ENTRY_LIQUIDATION_CHECK SET checked_at = checked_at + 1"
            " WHERE entry_check_id = 1"
        ),
        (False, True, [], [1], []),
    ),
    "m3_safe_row_reference_price_only": (
        "reversal",
        _tamper_sql(
            "UPDATE ENTRY_LIQUIDATION_CHECK SET reference_price = reference_price + 1"
            " WHERE entry_check_id = 1"
        ),
        (False, True, [], [1], []),
    ),
    "m4_safe_row_quantity_only": (
        "reversal",
        _tamper_sql(
            "UPDATE ENTRY_LIQUIDATION_CHECK SET fill_quantity = fill_quantity + 1"
            " WHERE entry_check_id = 1"
        ),
        (False, True, [], [1], []),
    ),
    # An unchecked (target-only) entry fill on the side opposite its decision: no check
    # row binds the side, so only the entry-leg side rule catches it.
    "o1_opening_fill_opposite_side": (
        "take_profit_only",
        _tamper_sql("UPDATE EXECUTION SET position_side = 'SHORT' WHERE execution_id = 1"),
        (False, True, [1], [], []),
    ),
    "s2_opening_fill_on_skip": (
        "refusal",
        _tamper_opening_fill_on_skip,
        (False, True, [94], [], []),
    ),
    "s1_end_of_data_close_on_skip": (
        "sequence",
        _tamper_end_of_data_close_on_skip,
        (False, True, [93], [], []),
    ),
}
_TIMESTAMP_FAILURE = {
    "g_checked_at_decision": ["entry_liquidation_check", 1],
    "g2_checked_at_too_late": ["entry_check_lag", 1, 1, 7_200_001],
}


def _audit_facts(sink: BacktestEvidenceSink) -> tuple[object, ...]:
    results = sink.audit(require_eval_decision=True)
    complete = sink.integrity_details["evidence_complete"]
    return (
        results["evidence_complete"],
        results["timestamp_order"],
        complete["missing_executions"],
        complete["entry_check_failures"],
        complete["unchecked_entry_executions"],
    )


@pytest.mark.parametrize(
    ("base", "tamper", "expected"),
    list(_AUDIT_TAMPER_CASES.values()),
    ids=list(_AUDIT_TAMPER_CASES),
)
def test_entry_check_audit_flags_tampered_refusal_evidence(
    request: pytest.FixtureRequest,
    tmp_path: Path,
    base: str,
    tamper: object,
    expected: tuple[object, ...],
) -> None:
    if base == "refusal":
        result, _, sink = _run_liquidation_probe(
            tmp_path,
            _liquidation_probe({0: (85.0, None, 5)}),
            _liquidation_probe_candles(PositionSide.LONG),
        )
    elif base == "reversal":
        result, _, sink = _reversal_probe(tmp_path)
    elif base == "big_stop_refusal":
        # T-A16: the refused short's stop exceeds the integer range, so its row stop is NULL.
        result, _, sink = _run_liquidation_probe(
            tmp_path,
            _liquidation_probe({0: (100000000000.0, None, 1)}),
            _flat_candles(),
            sizing_method="pct",
            position_size_pct=0.001,
            risk_per_trade=None,
        )
    elif base == "take_profit_only":
        # T-S3: an entry without a stop has no check row.
        result, _, sink = _run_liquidation_probe(
            tmp_path,
            _liquidation_probe({0: (None, 200.0, 5)}),
            _liquidation_probe_candles(PositionSide.LONG),
            sizing_method="pct",
            position_size_pct=0.2,
            risk_per_trade=None,
        )
    elif base == "big_stop_safe":
        # T-A17: the safe long's stop exceeds the integer range, so its row stop is NULL.
        result, _, sink = _run_liquidation_probe(
            tmp_path,
            _liquidation_probe({0: (150000000000.0, None, 5)}, price=200000000000.0),
            _liquidation_probe_candles(PositionSide.LONG),
            sizing_method="pct",
            position_size_pct=0.2,
            risk_per_trade=None,
        )
    else:
        _, result, _, sink = _sequence_probe(tmp_path)
    assert _audit_facts(sink) == (True, True, [], [], [])

    assert callable(tamper)
    tamper(sink.connection, result.run_id)
    sink.connection.commit()

    # Exact lists, not only the verdict: an audit that misses one case can still
    # fail evidence_complete through another list.
    assert _audit_facts(sink) == expected
    case = request.node.callspec.id
    if case in _TIMESTAMP_FAILURE:
        failures = cast(
            Sequence[Sequence[object]], sink.integrity_details["timestamp_order"]["failures"]
        )
        assert _TIMESTAMP_FAILURE[case] in [list(failure) for failure in failures]


def test_entry_check_refusal_with_costs_charges_nothing(tmp_path: Path) -> None:
    result, broker, _ = _run_liquidation_probe(
        tmp_path,
        _liquidation_probe({0: (85.0, None, 5)}),
        _liquidation_probe_candles(PositionSide.LONG),
        cost_values=_WITH_COSTS,
    )

    (discarded,) = broker.fills
    assert (discarded.price, discarded.fee, discarded.slippage) == (
        Decimal("110.055"),
        Decimal("0.36685"),
        Decimal("0.36666667"),
    )
    with sqlite3.connect(result.evidence_path) as connection:
        rows = _entry_check_rows(connection)
        assert _count(connection, "EXECUTION") == 0
        assert _cash_balances(connection) == {Decimal("10000")}
    assert [
        (row[4], row[5], row[6], row[7], row[8], row[10], row[11], row[12]) for row in rows
    ] == [
        (
            "LONG",
            5,
            "0.004",
            Decimal("110"),
            Decimal("110.055"),
            Decimal("88.48422"),
            Decimal("85"),
            "entry_rejected",
        )
    ]
    assert rows[0][9] == discarded.quantity
    _assert_six_checks_pass(result)


def test_entry_check_refused_reversal_with_costs_charges_only_the_close(tmp_path: Path) -> None:
    result, broker, _ = _reversal_probe(tmp_path, cost_values=_WITH_COSTS)

    discarded = broker.fills[2]
    assert discarded.reduce_only is False
    assert (discarded.fee, discarded.slippage) == (Decimal("0.29924106"), Decimal("0.29939076"))
    with sqlite3.connect(result.evidence_path) as connection:
        executions = [
            (*(_decimal(value) for value in row[:4]), row[4])
            for row in connection.execute(
                """
                SELECT reference_price, price, fee, slippage, exit_reason
                FROM EXECUTION
                ORDER BY execution_id
                """
            ).fetchall()
        ]
        trade = connection.execute(
            "SELECT total_fee, slippage, gross_pnl, net_pnl FROM TRADE"
        ).fetchone()
        rows = _entry_check_rows(connection)
        candidates = _candidate_rows(connection)
        last_cash = connection.execute(
            "SELECT cash_balance FROM PORTFOLIO_PNL ORDER BY equity_seq DESC LIMIT 1"
        ).fetchone()[0]
    assert executions == [
        (Decimal("100"), Decimal("100.05"), Decimal("0.10005"), Decimal("0.1"), None),
        (Decimal("90"), Decimal("89.991"), Decimal("0.089991"), Decimal("0.018"), "REVERSAL"),
    ]
    assert tuple(_decimal(value) for value in trade) == (
        Decimal("0.190041"),
        Decimal("0.118"),
        Decimal("-20"),
        Decimal("-20.308041"),
    )
    assert [
        (row[4], row[5], row[6], row[7], row[8], row[10], row[11], row[12], row[2])
        for row in rows[1:]
    ] == [
        (
            "SHORT",
            5,
            "0.004",
            Decimal("90"),
            Decimal("89.955"),
            Decimal("107.58618"),
            Decimal("115"),
            "entry_rejected",
            2,
        )
    ]
    assert candidates[1][6] == Decimal("6.65312797")
    assert _decimal(last_cash) == Decimal("9979.691959")
    _assert_six_checks_pass(result)


def test_entry_check_refuses_a_managed_plan_at_the_fill_price_not_the_reference(
    tmp_path: Path,
) -> None:
    # The manual policy plans from the decision price 100, whose liquidation price 80.40
    # lies below the stop 80.42, so a plan-time check would pass this entry. The fill
    # at 100.05 after slippage moves the liquidation price to 80.4402, above the stop.
    true_range_bar = (100.0, 100.0 + 9.79 / 2, 100.0 - 9.79 / 2, 100.0)
    candles = _probe_candles(
        [
            true_range_bar,
            (100.0, 100.5, 99.5, 100.0),
            (100.0, 100.2, 80.43, 80.5),
            (80.5, 81.0, 80.0, 80.5),
        ],
        preload_row=true_range_bar,
        preload=20,
    )
    money_management = RunConfig.model_validate(
        {**_config().model_dump(), "money_management": {"mode": "manual", "leverage": 5}}
    ).money_management

    result, _, _ = _run_liquidation_probe(
        tmp_path,
        _ManagedLiquidationStrategy,
        candles,
        money_management=money_management,
        cost_values={"futures_entry_slippage_rate": Decimal("0.0005")},
    )

    with sqlite3.connect(result.evidence_path) as connection:
        assert connection.execute("SELECT stop_price FROM DECISION").fetchall() == [
            (80.42000000000002,)
        ]
        rows = _entry_check_rows(connection)
        candidates = _candidate_rows(connection)
        assert _count(connection, "EXECUTION") == 0
        assert _count(connection, "TRADE") == 0
    assert [
        (row[4], row[5], row[6], row[7], row[8], row[10], row[11], row[12], row[2]) for row in rows
    ] == [
        (
            "LONG",
            5,
            "0.004",
            Decimal("100"),
            Decimal("100.05"),
            Decimal("80.4402"),
            Decimal("80.42"),
            "entry_rejected",
            1,
        )
    ]
    assert [(row[2], row[6]) for row in candidates] == [("issue-70-managed", Decimal("5.10725230"))]
    _assert_six_checks_pass(result)


def test_entry_check_refusal_then_valid_entry_is_deterministic(tmp_path: Path) -> None:
    hashes = []
    for name in ("first", "second"):
        engine, result, _, _ = _sequence_probe(tmp_path / name)
        hashes.append(result.evidence_hash)
        with sqlite3.connect(result.evidence_path) as connection:
            rows = _entry_check_rows(connection)
            executions = connection.execute(
                """
                SELECT execution_id, decision_id, order_id, reduce_only, exit_reason
                FROM EXECUTION
                ORDER BY execution_id
                """
            ).fetchall()
            candidates = connection.execute(
                """
                SELECT candidate_id, blocked_by, realized, linked_trade_id
                FROM CANDIDATE_EVENT
                ORDER BY candidate_id
                """
            ).fetchall()
            early_cash = {
                _decimal(row[0])
                for row in connection.execute(
                    "SELECT cash_balance FROM PORTFOLIO_PNL WHERE ts <= ?",
                    (_ms(_BASE + timedelta(hours=2)),),
                ).fetchall()
            }
        assert [(row[0], row[1], row[2], row[12], row[11], row[10]) for row in rows] == [
            (1, 1, 1, "entry_rejected", Decimal("85"), Decimal("88.44")),
            (2, 2, None, "safe", Decimal("50"), Decimal("0.44")),
        ]
        assert executions == [
            (1, 2, "bt-order-00000002", 0, None),
            (2, None, "bt-order-00000003", 1, "END_OF_DATA"),
        ]
        assert candidates == [
            (1, "liquidation_before_stop", 0, None),
            (2, None, 1, 1),
        ]
        assert engine._sequence["candidate"] == 2  # noqa: SLF001
        assert early_cash == {Decimal("10000")}
        _assert_six_checks_pass(result)
    assert hashes[0] == hashes[1]


@pytest.mark.parametrize(
    ("side", "leverage", "liquidation", "outcome"),
    [
        (PositionSide.LONG, 300, "80.05333333", "entry_rejected"),
        (PositionSide.LONG, 250, "80", "entry_rejected"),
        (PositionSide.LONG, 249, "79.99871486", "safe"),
        (PositionSide.SHORT, 300, "119.92", "entry_rejected"),
        (PositionSide.SHORT, 250, "120", "entry_rejected"),
        (PositionSide.SHORT, 249, "120.00192771", "safe"),
    ],
    ids=["long-300", "long-250", "long-249", "short-300", "short-250", "short-249"],
)
def test_entry_check_refuses_a_fill_at_or_beyond_its_liquidation_price(
    tmp_path: Path, side: PositionSide, leverage: int, liquidation: str, outcome: str
) -> None:
    stop = 85.0 if side is PositionSide.LONG else 115.0
    result, _, _ = _run_liquidation_probe(
        tmp_path,
        _liquidation_probe({0: (stop, None, leverage)}),
        _gap_probe_candles(side),
    )

    with sqlite3.connect(result.evidence_path) as connection:
        rows = _entry_check_rows(connection)
        trades = connection.execute("SELECT exit_reason, exit_price, net_pnl FROM TRADE").fetchall()
    assert [(row[10], row[12]) for row in rows] == [(Decimal(liquidation), outcome)]
    (row,) = rows
    stop_price, liquidation_price = row[11], row[10]
    assert isinstance(stop_price, Decimal)
    assert isinstance(liquidation_price, Decimal)
    # The stop rule alone holds in every case; only the fill rule refuses.
    assert engine_module._stop_survives_liquidation(  # noqa: SLF001
        side, liquidation_price, stop_price
    )
    if outcome == "safe":
        fill_open = "80" if side is PositionSide.LONG else "120"
        assert [(reason, _decimal(price), _decimal(net)) for reason, price, net in trades] == [
            ("STOP_LOSS", Decimal(fill_open), Decimal("0"))
        ]
    else:
        assert trades == []


def test_entry_check_refuses_and_records_a_stop_that_quantizes_to_zero(tmp_path: Path) -> None:
    result, _, _ = _run_liquidation_probe(
        tmp_path,
        _liquidation_probe({0: (0.000000004, None, 5)}),
        _liquidation_probe_candles(PositionSide.LONG),
    )

    with sqlite3.connect(result.evidence_path) as connection:
        rows = _entry_check_rows(connection)
        candidates = _candidate_rows(connection)
    assert [(row[8], row[10], row[11], row[12]) for row in rows] == [
        (Decimal("110"), Decimal("88.44"), Decimal("0"), "entry_rejected")
    ]
    assert [row[6] for row in candidates] == [Decimal("1.00000000")]
    _assert_six_checks_pass(result)


def test_entry_check_records_an_exact_maintenance_margin_rate(tmp_path: Path) -> None:
    rate = Decimal("0.99999999999999999")
    result, _, _ = _run_liquidation_probe(
        tmp_path,
        _liquidation_probe({0: (85.0, None, 5)}),
        _liquidation_probe_candles(PositionSide.LONG),
        cost_values={"maintenance_margin_rate": rate},
    )

    with sqlite3.connect(result.evidence_path) as connection:
        rows = _entry_check_rows(connection)
    assert [(row[6], row[8], row[10], row[12]) for row in rows] == [
        ("0.99999999999999999", Decimal("110"), Decimal("198"), "entry_rejected")
    ]
    assert Decimal(cast(str, rows[0][6])) == rate
    _assert_six_checks_pass(result)


def test_entry_check_refusal_without_its_candidate_is_an_invariant_error(
    tmp_path: Path,
) -> None:
    engine = _direct_check_engine(tmp_path)
    fill, signal = _entry_fill(85.0)

    with pytest.raises(
        RuntimeError, match="a refused entry requires the candidate its decision opened"
    ):
        engine._apply_fill(fill, decision_id=1, signal=signal, candidate_id=None)  # noqa: SLF001

    assert engine._sequence["entry_check"] == 0  # noqa: SLF001
    assert engine._sequence["execution"] == 0  # noqa: SLF001
    assert engine._cash == Decimal("10000")  # noqa: SLF001
    assert engine._current_position() is None  # noqa: SLF001


def test_entry_check_refusal_at_a_funding_boundary_charges_no_funding(tmp_path: Path) -> None:
    result, broker, _ = _run_liquidation_probe(
        tmp_path,
        _liquidation_probe({5: (85.0, None, 5)}),
        _liquidation_probe_candles(PositionSide.LONG, flat_before=5),
        cost_values={"funding_fallback_rate": Decimal("0.001")},
        end=_BASE + timedelta(hours=9),
    )

    assert [fill.timestamp for fill in broker.fills] == [_BASE + timedelta(hours=6, milliseconds=1)]
    with sqlite3.connect(result.evidence_path) as connection:
        assert [row[12] for row in _entry_check_rows(connection)] == ["entry_rejected"]
        assert _count(connection, "FUNDING_SETTLEMENT") == 0
        assert _count(connection, "TRADE") == 0
        assert _cash_balances(connection) == {Decimal("10000")}
    _assert_six_checks_pass(result)


def test_entry_check_keeps_a_one_x_long_whose_stop_and_liquidation_round_to_zero(
    tmp_path: Path,
) -> None:
    result, _, _ = _run_liquidation_probe(
        tmp_path,
        _liquidation_probe({0: (0.000000004, None, 1)}),
        _liquidation_probe_candles(PositionSide.LONG),
        cost_values={"maintenance_margin_rate": Decimal("0")},
    )

    with sqlite3.connect(result.evidence_path) as connection:
        rows = _entry_check_rows(connection)
        trades = connection.execute("SELECT exit_reason, exit_price, r0 FROM TRADE").fetchall()
        position_liquidations = connection.execute(
            "SELECT DISTINCT liquidation_price FROM POSITION"
        ).fetchall()
    assert [row[4:] for row in rows] == [
        (
            "LONG",
            1,
            "0",
            Decimal("110"),
            Decimal("110"),
            Decimal("1"),
            Decimal("0"),
            Decimal("0"),
            "safe",
        )
    ]
    assert [(reason, _decimal(price), _decimal(r0)) for reason, price, r0 in trades] == [
        ("END_OF_DATA", Decimal("87.5"), Decimal("110"))
    ]
    # A zero liquidation price is stored as NULL in POSITION.
    assert position_liquidations == [(None,)]
    _assert_six_checks_pass(result)


def test_entry_check_refuses_and_records_a_stop_beyond_the_evidence_integer_range(
    tmp_path: Path,
) -> None:
    result, _, _ = _run_liquidation_probe(
        tmp_path,
        _liquidation_probe({0: (100000000000.0, None, 1)}),
        _flat_candles(),
        sizing_method="pct",
        position_size_pct=0.001,
        risk_per_trade=None,
    )

    with sqlite3.connect(result.evidence_path) as connection:
        rows = _entry_check_rows(connection)
        candidates = _candidate_rows(connection)
        assert connection.execute("SELECT stop_price FROM DECISION").fetchall() == [(1e11,)]
    assert [row[4:] for row in rows] == [
        (
            "SHORT",
            1,
            "0.004",
            Decimal("100"),
            Decimal("100"),
            Decimal("0.1"),
            Decimal("199.6"),
            None,
            "entry_rejected",
        )
    ]
    assert rows[0][2] == 1
    assert [row[6] for row in candidates] == [Decimal("0.1")]
    _assert_six_checks_pass(result)


def test_entry_check_records_a_price_exactly_at_the_evidence_integer_limit() -> None:
    # The limit itself still fits the scaled integer; one tick above it is recorded as NULL.
    limit = Decimal("92233720368.54775807")
    within = engine_module._within_evidence_range  # noqa: SLF001

    assert within(limit) == limit
    assert within(limit + _TICK) is None


def test_entry_check_records_a_safe_stop_beyond_the_evidence_integer_range(
    tmp_path: Path,
) -> None:
    result, _, _ = _run_liquidation_probe(
        tmp_path,
        _liquidation_probe({0: (150000000000.0, None, 5)}, price=200000000000.0),
        _liquidation_probe_candles(PositionSide.LONG),
        sizing_method="pct",
        position_size_pct=0.2,
        risk_per_trade=None,
    )

    with sqlite3.connect(result.evidence_path) as connection:
        rows = _entry_check_rows(connection)
        trades = connection.execute("SELECT exit_reason, r0 FROM TRADE").fetchall()
    assert [row[4:] for row in rows] == [
        (
            "LONG",
            5,
            "0.004",
            Decimal("110"),
            Decimal("110"),
            Decimal("0.00000001"),
            Decimal("88.44"),
            None,
            "safe",
        )
    ]
    assert [(reason, _decimal(r0)) for reason, r0 in trades] == [
        ("STOP_LOSS", Decimal("1499.9999989"))
    ]
    _assert_six_checks_pass(result)


# Issue #65 registers Bollinger Breakout(multiplier=1.0,period=50). The two tests below
# hold what that registration may and may not change in a backtest: an `all` run gains
# exactly the series records of one more indicator, a run that never resolves it is
# byte-for-byte what it was, and an explicit selection runs it through the engine's
# preload, update and refusal paths like any other series.
_BREAKOUT_DESCRIPTOR = {"name": "Bollinger Breakout", "params": {"period": 50, "multiplier": 1.0}}
_BREAKOUT_KEY = "bollinger_breakout:multiplier=1,period=50@1h"
_BREAKOUT_RESOLVED = {
    "name": "Bollinger Breakout",
    "params": {"period": 50, "multiplier": 1.0},
    "timeframe": "1h",
    "version": "1.0.0",
}
_SERIES_RECORD_TABLES = frozenset(
    {
        "BACKTEST_RUN_LOCAL",
        "INDICATOR_DEFINITION",
        "INDICATOR_SNAPSHOT",
        "TRADE_FEATURE_SNAPSHOT",
        "INTEGRITY_CHECK",
    }
)


def _breakout_registry(*specs: IndicatorSpec) -> IndicatorRegistry:
    registry = IndicatorRegistry()
    for spec in specs:
        registry.register(spec)
    return registry


def _breakout_history(preload: int, hours: int) -> list[Candle]:
    """Build `preload` hourly candles before `_BASE` and `hours` from it, all finite."""
    template = _candles()[0]
    history: list[Candle] = []
    for index in range(-preload, hours):
        close = 100.0 + ((index * 3) % 11) * 0.5 + (3.0 if 0 <= index < 3 else 0.0)
        history.append(
            replace(
                template,
                open_time=_BASE + timedelta(hours=index),
                close_time=_BASE + timedelta(hours=index + 1),
                open=close,
                high=close + 4.0,
                low=close - 4.0,
                close=close,
            )
        )
    return history


def _run_with_registry(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    registry: IndicatorRegistry,
    *,
    mode: str,
    history: list[Candle],
    hours: int,
) -> tuple[RunResult, BacktestEvidenceSink, Mapping[str, object], dict[str, object]]:
    monkeypatch.setattr(engine_module, "DEFAULT_REGISTRY", registry)
    monkeypatch.setattr(evidence_sink_module, "DEFAULT_REGISTRY", registry)
    catalog = _Catalog()
    sinks: list[BacktestEvidenceSink] = []
    config = RunConfig.model_validate(
        {
            **_config().model_dump(),
            "indicator_mode": mode,
            "end": _BASE + timedelta(hours=hours),
        }
    )
    result = _engine(root, catalog, [], sinks=sinks, candles=history).run(config)
    (run_meta,) = catalog.runs.values()
    (summary,) = catalog.summaries
    assert isinstance(summary, Mapping)
    summary_without_id = {key: value for key, value in summary.items() if key != "run_id"}
    return result, sinks[0], run_meta, summary_without_id


def _table_rows(
    path: str,
    table: str,
    *,
    excluded: frozenset[str] = frozenset({"run_id", "backtest_run_id"}),
) -> list[dict[str, object]]:
    with sqlite3.connect(path) as connection:
        columns = [row[1] for row in connection.execute(f"PRAGMA table_info({table})")]
        kept = [column for column in columns if column not in excluded]
        rows = connection.execute(f"SELECT {', '.join(kept)} FROM {table}").fetchall()
    return sorted((dict(zip(kept, row, strict=True)) for row in rows), key=repr)


def _differing_keys(left: Mapping[str, object], right: Mapping[str, object]) -> set[str]:
    return {key for key in set(left) | set(right) if repr(left.get(key)) != repr(right.get(key))}


def _as_json_list(value: object) -> list[object]:
    loaded = json.loads(value) if isinstance(value, str) else value
    assert isinstance(loaded, list)
    return loaded


def test_registering_an_indicator_changes_only_all_mode_series_records(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    hours = 72
    history = _breakout_history(60, hours)
    breakout = DEFAULT_REGISTRY.get("Bollinger Breakout", {"period": 50, "multiplier": 1.0})
    ema_9 = DEFAULT_REGISTRY.get("EMA", {"period": 9})
    ema_55 = DEFAULT_REGISTRY.get("EMA", {"period": 55})

    # First part: an `all` run over a small registry, without and with the entry.
    before, _, before_meta, before_summary = _run_with_registry(
        tmp_path / "all-without",
        monkeypatch,
        _breakout_registry(ema_9, ema_55),
        mode="all",
        history=history,
        hours=hours,
    )
    after, _, after_meta, after_summary = _run_with_registry(
        tmp_path / "all-with",
        monkeypatch,
        _breakout_registry(ema_9, ema_55, breakout),
        mode="all",
        history=history,
        hours=hours,
    )

    # (1) and (2): the catalog run meta.
    assert _differing_keys(before_meta, after_meta) == {"config_hash", "resolved_indicators_json"}
    assert before_meta["warmup_candles"] == after_meta["warmup_candles"] == 55
    assert _as_json_list(after_meta["resolved_indicators_json"]) == [
        _BREAKOUT_RESOLVED,
        *_as_json_list(before_meta["resolved_indicators_json"]),
    ]

    # (3): the summary payload differs only by the Evidence hash, which every place
    # that carries it agrees on.
    assert _differing_keys(before_summary, after_summary) == {"evidence_hash"}
    assert before.evidence_hash != after.evidence_hash
    for result, summary in ((before, before_summary), (after, after_summary)):
        with sqlite3.connect(result.evidence_path) as connection:
            (detail,) = connection.execute(
                "SELECT detail_json FROM INTEGRITY_CHECK WHERE check_name = 'deterministic'"
            ).fetchone()
        assert summary["evidence_hash"] == result.evidence_hash
        assert json.loads(detail)["current_evidence_hash"] == result.evidence_hash

    # (4): every hashed table outside the series records is unchanged.
    for table in HASH_TABLES:
        if table in _SERIES_RECORD_TABLES:
            continue
        assert _table_rows(before.evidence_path, table) == _table_rows(
            after.evidence_path, table
        ), table

    # (5): BACKTEST_RUN_LOCAL.
    (before_local,) = _table_rows(before.evidence_path, "BACKTEST_RUN_LOCAL")
    (after_local,) = _table_rows(after.evidence_path, "BACKTEST_RUN_LOCAL")
    assert _differing_keys(before_local, after_local) == {
        "config_hash",
        "resolved_indicators_json",
        "created_at",
    }

    # (6): INDICATOR_DEFINITION gains exactly one row.
    before_definitions = _table_rows(before.evidence_path, "INDICATOR_DEFINITION")
    after_definitions = _table_rows(after.evidence_path, "INDICATOR_DEFINITION")
    added = [row for row in after_definitions if row not in before_definitions]
    assert len(after_definitions) == len(before_definitions) + 1
    assert [row for row in after_definitions if row in before_definitions] == before_definitions
    assert [(row["indicator_key"], row["enabled_reason"]) for row in added] == [
        (_BREAKOUT_KEY, "all")
    ]

    # (7): INDICATOR_SNAPSHOT numbering and values.
    def snapshots(path: str) -> list[dict[str, object]]:
        rows = _table_rows(path, "INDICATOR_SNAPSHOT")
        return sorted(rows, key=lambda row: cast(int, row["snapshot_seq"]))

    before_snapshots = snapshots(before.evidence_path)
    after_snapshots = snapshots(after.evidence_path)
    assert len(before_snapshots) == 144
    assert len(after_snapshots) == 216
    for rows in (before_snapshots, after_snapshots):
        assert [row["snapshot_seq"] for row in rows] == list(range(1, len(rows) + 1))
    feature_times = sorted({cast(int, row["feature_ts"]) for row in before_snapshots})
    assert len(feature_times) == hours
    for bar, feature_ts in enumerate(feature_times):
        assert {
            row["indicator_key"]: row["snapshot_seq"]
            for row in before_snapshots
            if row["feature_ts"] == feature_ts
        } == {"ema:period=55@1h": 2 * bar + 1, "ema:period=9@1h": 2 * bar + 2}
        assert {
            row["indicator_key"]: row["snapshot_seq"]
            for row in after_snapshots
            if row["feature_ts"] == feature_ts
        } == {
            _BREAKOUT_KEY: 3 * bar + 1,
            "ema:period=55@1h": 3 * bar + 2,
            "ema:period=9@1h": 3 * bar + 3,
        }

    def without_sequence(rows: list[dict[str, object]]) -> dict[tuple[object, object], object]:
        return {
            (row["indicator_key"], row["feature_ts"]): {
                key: value for key, value in row.items() if key != "snapshot_seq"
            }
            for row in rows
        }

    after_existing = {
        key: value
        for key, value in without_sequence(after_snapshots).items()
        if key[0] != _BREAKOUT_KEY
    }
    assert after_existing == without_sequence(before_snapshots)

    # (8): TRADE_FEATURE_SNAPSHOT gains the new key and nothing else.
    before_features = _table_rows(before.evidence_path, "TRADE_FEATURE_SNAPSHOT")
    after_features = _table_rows(after.evidence_path, "TRADE_FEATURE_SNAPSHOT")
    assert before_features
    assert len(before_features) == len(after_features)
    for before_row, after_row in zip(before_features, after_features, strict=True):
        assert _differing_keys(before_row, after_row) == {"features_json"}
        before_json = json.loads(cast(str, before_row["features_json"]))
        after_json = json.loads(cast(str, after_row["features_json"]))
        assert _BREAKOUT_KEY in after_json
        assert {key: value for key, value in after_json.items() if key != _BREAKOUT_KEY} == (
            before_json
        )

    # The recorded values of the new key are the batch values over the same candles the
    # engine seeded: the preload trimmed to the 55-candle warm-up, then the evaluation.
    expected_by_ts = dict(
        zip(
            feature_times,
            cast(list[dict[str, float]], breakout.compute_vectorized(history[60 - 55 :]))[55:],
            strict=True,
        )
    )
    breakout_snapshots = {
        cast(int, row["feature_ts"]): json.loads(cast(str, row["value_json"]))
        for row in after_snapshots
        if row["indicator_key"] == _BREAKOUT_KEY
    }
    assert breakout_snapshots == expected_by_ts
    ema_by_ts = {
        feature_ts: {
            cast(str, row["indicator_key"]): row["value"]
            for row in after_snapshots
            if row["feature_ts"] == feature_ts and row["indicator_key"] != _BREAKOUT_KEY
        }
        for feature_ts in feature_times
    }
    # Each trade feature row carries the values of the bar the engine had last updated.
    # The two EMA values name that bar, and the new key must hold a real five-output
    # value equal to the expected one at the same bar.
    for after_row in after_features:
        after_json = json.loads(cast(str, after_row["features_json"]))
        recorded = after_json[_BREAKOUT_KEY]
        assert isinstance(recorded, dict)
        assert set(recorded) == {"middle", "upper", "lower", "trend", "breakout"}
        # Canonical JSON writes a whole float such as 1.0 as `1`, so an int is a number
        # here too; a null or a non-number is not.
        assert all(
            isinstance(number, int | float)
            and not isinstance(number, bool)
            and math.isfinite(number)
            for number in recorded.values()
        )
        emas = {key: value for key, value in after_json.items() if key != _BREAKOUT_KEY}
        (bar_ts,) = [feature_ts for feature_ts, values in ema_by_ts.items() if values == emas]
        assert recorded == expected_by_ts[bar_ts], after_row["phase"]

    # (9): INTEGRITY_CHECK.
    before_checks = {
        row["check_name"]: row for row in _table_rows(before.evidence_path, "INTEGRITY_CHECK")
    }
    after_checks = {
        row["check_name"]: row for row in _table_rows(after.evidence_path, "INTEGRITY_CHECK")
    }
    assert set(before_checks) == set(after_checks)
    for name, before_check in before_checks.items():
        assert before_check["passed"] == after_checks[name]["passed"], name
    assert {
        name
        for name, before_check in before_checks.items()
        if before_check["detail_json"] != after_checks[name]["detail_json"]
    } == {"deterministic"}

    # (10): the run's outcome.
    assert before.integrity_status == after.integrity_status
    assert repr(before.metrics) == repr(after.metrics)
    assert repr(before.decision) == repr(after.decision)
    assert before.r_multiples == after.r_multiples
    assert before.period_returns == after.period_returns
    assert before.period_returns

    # Second part: an `auto` run whose strategy does not declare the entry is the same
    # whether or not the registry holds it.
    without_entry = _breakout_registry(
        *(spec for spec in DEFAULT_REGISTRY.list() if spec.identifier != breakout.identifier)
    )
    assert len(without_entry.list()) == len(DEFAULT_REGISTRY.list()) - 1
    unresolved, unresolved_sink, unresolved_meta, unresolved_summary = _run_with_registry(
        tmp_path / "auto-without",
        monkeypatch,
        without_entry,
        mode="auto",
        history=history,
        hours=hours,
    )
    registered, registered_sink, registered_meta, registered_summary = _run_with_registry(
        tmp_path / "auto-with",
        monkeypatch,
        DEFAULT_REGISTRY,
        mode="auto",
        history=history,
        hours=hours,
    )
    assert registered_sink.normalized_bytes() == unresolved_sink.normalized_bytes()
    assert registered.evidence_hash == unresolved.evidence_hash
    assert repr(registered_meta) == repr(unresolved_meta)
    assert repr(registered_summary) == repr(unresolved_summary)
    assert repr(registered.metrics) == repr(unresolved.metrics)
    assert repr(registered.decision) == repr(unresolved.decision)
    assert registered.r_multiples == unresolved.r_multiples
    assert registered.period_returns == unresolved.period_returns
    assert registered.integrity_status == unresolved.integrity_status


@pytest.mark.parametrize("case", ["ok", "nan", "short", "overflow"])
def test_explicit_bollinger_breakout_runs_and_bad_input_is_refused(
    tmp_path: Path,
    case: str,
) -> None:
    preload_count = 50 if case == "short" else 55
    template = _candles()[0]
    preload = [
        replace(
            template,
            open_time=_BASE - timedelta(hours=preload_count - index),
            close_time=_BASE - timedelta(hours=preload_count - index - 1),
            open=100.0,
            high=106.0,
            low=94.0,
            close=100.0 + ((index * 3) % 11) * 0.5,
        )
        for index in range(preload_count)
    ]
    if case == "overflow":
        # Finite closes far outside the supported range: every price passes the source
        # record and the preload only seeds the state, but the band arithmetic overflows,
        # so the first evaluation bar computes a non-finite Upper.
        preload = [
            replace(
                candle,
                open=close,
                high=close * 1.5,
                low=close * 0.5,
                close=close,
            )
            for index, candle in enumerate(preload)
            for close in (5e306 * (1.0, 1.5, 2.0)[index % 3],)
        ]
    if case == "nan":
        preload[-1] = replace(preload[-1], close=float("nan"))
    evaluation = _candles()[9:]
    config = RunConfig.model_validate(
        {
            **_config().model_dump(),
            "indicator_mode": "explicit",
            "explicit_indicators": [
                {"name": "EMA", "params": {"period": 9}},
                _BREAKOUT_DESCRIPTOR,
            ],
        }
    )
    engine = _engine(tmp_path, _Catalog(), [], candles=preload + evaluation)

    if case == "nan":
        with pytest.raises(ValueError, match="canonical JSON does not support non-finite numbers"):
            engine.run(config)
        return
    if case == "short":
        with pytest.raises(
            ValueError,
            match=r"insufficient warm-up history: BTCUSDT 1h requires 51, got 50",
        ):
            engine.run(config)
        return
    if case == "overflow":
        # EMA(9) over the same seeded candles and the first evaluation bar stays finite,
        # so the refusal below can only come from the new entry. Dropping the engine's
        # finite check after an update would let the value reach the snapshot writer and
        # fail there with a different message.
        ema_9 = DEFAULT_REGISTRY.get("EMA", {"period": 9})
        first_ema = ema_9.compute_vectorized(preload[-51:] + evaluation[:1])[-1]
        assert isinstance(first_ema, float) and math.isfinite(first_ema)
        with pytest.raises(
            ValueError,
            match=(
                r"indicator Bollinger Breakout\(multiplier=1\.0,period=50\) "
                r"emitted a non-finite value"
            ),
        ):
            engine.run(config)
        return

    result = engine.run(config)
    spec = DEFAULT_REGISTRY.get("Bollinger Breakout", {"period": 50, "multiplier": 1.0})
    # The engine trims the preload to the warm-up count before seeding, so the batch
    # has to start from the same candle for the values to be exactly equal.
    expected = cast(
        list[dict[str, float]],
        spec.compute_vectorized(preload[-51:] + evaluation),
    )[51:]
    with sqlite3.connect(result.evidence_path) as connection:
        reasons = connection.execute(
            "SELECT enabled_reason FROM INDICATOR_DEFINITION WHERE indicator_key = ?",
            (_BREAKOUT_KEY,),
        ).fetchall()
        rows = connection.execute(
            """
            SELECT value_json
            FROM INDICATOR_SNAPSHOT
            WHERE indicator_key = ?
            ORDER BY feature_ts
            """,
            (_BREAKOUT_KEY,),
        ).fetchall()
    assert reasons == [("explicit",)]
    assert len(rows) == len(evaluation) == 4
    assert [json.loads(value_json) for (value_json,) in rows] == expected


class _BreakoutRecordingStrategy(_Strategy):
    """Trade like `_Strategy` and record the indicator mapping of every bar."""

    observed_indicators: ClassVar[list[dict[str, object]]] = []

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> TradingSignal | None:
        indicators = market_data["indicators"]
        assert isinstance(indicators, Mapping)
        type(self).observed_indicators.append(dict(indicators))
        return super().analyze(market_data, current_position)


class _BreakoutDeclaringStrategy(_BreakoutRecordingStrategy):
    """Declare EMA(9) and Bollinger Breakout(50, 1.0), so `auto` resolves both."""

    observed_indicators: ClassVar[list[dict[str, object]]] = []

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.required_indicators = [
            {"name": "EMA", "params": {"period": 9}},
            dict(_BREAKOUT_DESCRIPTOR),
        ]
        return metadata


class _BreakoutStrategyCatalog(StrategyRegistry):
    def __init__(self, strategy: type[_Strategy] | type[_ManagedPinStrategy]) -> None:
        self._strategy = strategy

    def get(self, strategy_id: str) -> dict[str, object]:
        assert strategy_id == "breakout-fixture"
        return {
            "strategy_id": strategy_id,
            "class_name": self._strategy.__name__,
            "module_path": self._strategy.__module__,
            "is_active": True,
            "is_deprecated": False,
        }

    def list(self) -> list[dict[str, object]]:
        return [self.get("breakout-fixture")]

    def register(self, strategy_id: str, meta: dict[str, object]) -> None:
        del strategy_id, meta
        raise PermissionError("read-only fixture")


def _breakout_manager(
    strategy: type[_Strategy] | type[_ManagedPinStrategy],
) -> AdapterManager:
    plugins = InProcessStrategyRegistry()
    plugins.register("breakout-fixture", strategy)
    return AdapterManager(
        _BreakoutStrategyCatalog(strategy),
        plugins,
        money_management_policies=registered_money_management(),
    )


class _RequestRecordingBroker(_Broker):
    def __init__(self, cost_model: BacktestCostModel) -> None:
        super().__init__(cost_model)
        self.requests: list[OrderRequest] = []

    def submit(self, request: OrderRequest) -> Fill:
        self.requests.append(request)
        return super().submit(request)


def _small_all_mode_registries() -> tuple[IndicatorRegistry, IndicatorRegistry]:
    breakout = DEFAULT_REGISTRY.get("Bollinger Breakout", {"period": 50, "multiplier": 1.0})
    ema_9 = DEFAULT_REGISTRY.get("EMA", {"period": 9})
    ema_55 = DEFAULT_REGISTRY.get("EMA", {"period": 55})
    return (
        _breakout_registry(ema_9, ema_55),
        _breakout_registry(ema_9, ema_55, breakout),
    )


def _default_registry_without_breakout() -> IndicatorRegistry:
    breakout = DEFAULT_REGISTRY.get("Bollinger Breakout", {"period": 50, "multiplier": 1.0})
    registry = _breakout_registry(
        *(spec for spec in DEFAULT_REGISTRY.list() if spec.identifier != breakout.identifier)
    )
    assert len(registry.list()) == len(DEFAULT_REGISTRY.list()) - 1
    return registry


def test_all_mode_determinism_history_in_one_catalog(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    hours = 72
    history = _breakout_history(60, hours)
    without_entry, with_entry = _small_all_mode_registries()
    catalog = _Catalog()
    config = RunConfig.model_validate(
        {
            **_config().model_dump(),
            "indicator_mode": "all",
            "end": _BASE + timedelta(hours=hours),
        }
    )

    results: list[RunResult] = []
    for index, registry in enumerate((without_entry, without_entry, with_entry, with_entry)):
        monkeypatch.setattr(engine_module, "DEFAULT_REGISTRY", registry)
        monkeypatch.setattr(evidence_sink_module, "DEFAULT_REGISTRY", registry)
        results.append(_engine(tmp_path / str(index), catalog, [], candles=history).run(config))

    details: list[dict[str, object]] = []
    for result in results:
        with sqlite3.connect(result.evidence_path) as connection:
            passed, detail = connection.execute(
                """
                SELECT passed, detail_json
                FROM INTEGRITY_CHECK
                WHERE check_name = 'deterministic'
                """
            ).fetchone()
        assert passed == 1
        details.append(json.loads(detail))
        assert result.integrity_status == "passed"

    # The registration gives the `all` setting a new config hash, so the first run
    # under it has no earlier run to compare with, and the run after it matches it.
    assert [detail["status"] for detail in details] == [
        "no_prior_config_run",
        "matched",
        "no_prior_config_run",
        "matched",
    ]
    assert details[1]["comparison_run_id"] == results[0].run_id
    assert details[2]["comparison_run_id"] is None
    assert details[3]["comparison_run_id"] == results[2].run_id
    assert results[0].evidence_hash == results[1].evidence_hash
    assert results[2].evidence_hash == results[3].evidence_hash
    assert results[0].evidence_hash != results[2].evidence_hash


def test_all_mode_strategy_input_and_broker_requests_match_with_costs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    hours = 72
    history = _breakout_history(60, hours)
    config = RunConfig.model_validate(
        {
            **_config().model_dump(),
            "strategy_id": "breakout-fixture",
            "indicator_mode": "all",
            "end": _BASE + timedelta(hours=hours),
            "cost_values": {
                "futures_taker_fee_rate": Decimal("0.0004"),
                "futures_entry_slippage_rate": Decimal("0.0005"),
                "exit_slippage_rate": Decimal("0.0005"),
                "funding_fallback_rate": Decimal("0.0001"),
            },
        }
    )

    def run(
        root: Path, registry: IndicatorRegistry
    ) -> tuple[RunResult, _RequestRecordingBroker, list[dict[str, object]]]:
        monkeypatch.setattr(engine_module, "DEFAULT_REGISTRY", registry)
        monkeypatch.setattr(evidence_sink_module, "DEFAULT_REGISTRY", registry)
        _BreakoutRecordingStrategy.observed_indicators.clear()
        costs = BacktestCostModel(config.cost_values)
        broker = _RequestRecordingBroker(costs)
        result = Engine(
            _Feed(history),
            broker,
            BacktestClock.from_candles(history),
            costs,
            BacktestEvidenceSink(root),
            _Catalog(),
            _breakout_manager(_BreakoutRecordingStrategy),
            prereg=_prereg(),
        ).run(config)
        return result, broker, list(_BreakoutRecordingStrategy.observed_indicators)

    without_entry, with_entry = _small_all_mode_registries()
    before, before_broker, before_inputs = run(tmp_path / "without", without_entry)
    after, after_broker, after_inputs = run(tmp_path / "with", with_entry)

    assert before_broker.requests
    assert repr(before_broker.requests) == repr(after_broker.requests)
    assert repr(before_broker.fills) == repr(after_broker.fills)
    assert all(fill.fee != 0 for fill in before_broker.fills)
    assert len(before_inputs) == len(after_inputs) == hours
    for before_bar, after_bar in zip(before_inputs, after_inputs, strict=True):
        assert _BREAKOUT_KEY in after_bar
        assert {key: value for key, value in after_bar.items() if key != _BREAKOUT_KEY} == (
            before_bar
        )
    assert before.r_multiples == after.r_multiples


def test_explicit_selection_without_the_new_entry_is_unchanged(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    hours = 72
    history = _breakout_history(60, hours)

    def run(
        root: Path, registry: IndicatorRegistry
    ) -> tuple[RunResult, Mapping[str, object], dict[str, object]]:
        monkeypatch.setattr(engine_module, "DEFAULT_REGISTRY", registry)
        monkeypatch.setattr(evidence_sink_module, "DEFAULT_REGISTRY", registry)
        catalog = _Catalog()
        config = RunConfig.model_validate(
            {
                **_config().model_dump(),
                "indicator_mode": "explicit",
                "explicit_indicators": [
                    {"name": "EMA", "params": {"period": 9}},
                    {"name": "EMA", "params": {"period": 55}},
                ],
                "end": _BASE + timedelta(hours=hours),
            }
        )
        result = _engine(root, catalog, [], candles=history).run(config)
        (run_meta,) = catalog.runs.values()
        (summary,) = catalog.summaries
        assert isinstance(summary, Mapping)
        return result, run_meta, {key: value for key, value in summary.items() if key != "run_id"}

    registered, registered_meta, registered_summary = run(tmp_path / "with", DEFAULT_REGISTRY)
    unresolved, unresolved_meta, unresolved_summary = run(
        tmp_path / "without", _default_registry_without_breakout()
    )

    assert registered.evidence_hash == unresolved.evidence_hash
    assert repr(registered_meta) == repr(unresolved_meta)
    assert repr(registered_summary) == repr(unresolved_summary)
    assert repr(registered.metrics) == repr(unresolved.metrics)
    assert repr(registered.decision) == repr(unresolved.decision)
    assert registered.r_multiples == unresolved.r_multiples
    assert registered.period_returns == unresolved.period_returns
    assert registered.integrity_status == unresolved.integrity_status


def test_auto_declaration_resolves_and_records_the_new_entry(tmp_path: Path) -> None:
    history = _breakout_history(55, 4)
    preload, evaluation = history[:55], history[55:]
    config = RunConfig.model_validate(
        {**_config().model_dump(), "strategy_id": "breakout-fixture", "indicator_mode": "auto"}
    )
    costs = BacktestCostModel(config.cost_values)
    _BreakoutDeclaringStrategy.observed_indicators.clear()

    result = Engine(
        _Feed(history),
        _Broker(costs),
        BacktestClock.from_candles(history),
        costs,
        BacktestEvidenceSink(tmp_path),
        _Catalog(),
        _breakout_manager(_BreakoutDeclaringStrategy),
        prereg=_prereg(),
    ).run(config)

    spec = DEFAULT_REGISTRY.get("Bollinger Breakout", {"period": 50, "multiplier": 1.0})
    expected = cast(
        list[dict[str, float]],
        spec.compute_vectorized(preload[-51:] + evaluation),
    )[51:]
    with sqlite3.connect(result.evidence_path) as connection:
        reasons = connection.execute(
            "SELECT enabled_reason FROM INDICATOR_DEFINITION WHERE indicator_key = ?",
            (_BREAKOUT_KEY,),
        ).fetchall()
        rows = connection.execute(
            """
            SELECT value_json
            FROM INDICATOR_SNAPSHOT
            WHERE indicator_key = ?
            ORDER BY feature_ts
            """,
            (_BREAKOUT_KEY,),
        ).fetchall()
    assert reasons == [("auto",)]
    assert [json.loads(value_json) for (value_json,) in rows] == expected
    observed = _BreakoutDeclaringStrategy.observed_indicators
    assert len(observed) == len(evaluation) == 4
    assert all(_BREAKOUT_KEY in indicators for indicators in observed)
    assert [indicators[_BREAKOUT_KEY] for indicators in observed] == expected


class _FullRegistryManagedStrategy(_DeclaringPinStrategy):
    """Enter long at `_BASE` and exit eight hours later under the manual policy.

    The position stays open across the 08:00 UTC funding boundary of 2026-01-01.
    """

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> DecisionIntent | None:
        candle = market_data["candle"]
        assert isinstance(candle, Candle)
        if candle.open_time == _BASE and current_position is None:
            action, reason = DecisionAction.ENTER_LONG, "full-registry-entry"
        elif candle.open_time == _BASE + timedelta(hours=8) and current_position is not None:
            action, reason = DecisionAction.EXIT, "full-registry-exit"
        else:
            return None
        return DecisionIntent(
            action=action,
            symbol=candle.symbol,
            timestamp=candle.close_time,
            reference_price=float(candle.close),
            confidence=0.8,
            reason=reason,
            metadata={},
        )


class _ReferenceFeed(_Feed):
    """Serve `ETHUSDT` hourly candles and their minutes beside the `BTCUSDT` ones."""

    def __init__(self, candles: list[Candle], reference: list[Candle]) -> None:
        super().__init__(candles)
        self._reference = list(reference)
        self._reference_minutes = _minute_candles(reference)

    def candles(self, symbol: str, tf: str, up_to: datetime) -> list[Candle]:
        if symbol == "ETHUSDT":
            assert tf == "1h"
            return [candle for candle in self._reference if candle.close_time <= up_to]
        return super().candles(symbol, tf, up_to)

    def source_candles(
        self,
        symbol: str,
        range_start: datetime,
        range_end: datetime,
    ) -> tuple[Candle, ...]:
        if symbol == "ETHUSDT":
            return tuple(
                candle
                for candle in self._reference_minutes
                if range_start <= candle.open_time and candle.close_time <= range_end
            )
        return super().source_candles(symbol, range_start, range_end)


def test_all_mode_full_registry_with_reference_symbol_keeps_fills_and_costs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    hours = 24
    # 210 preload candles fill the 200-candle warm-up of EMA(period=200).
    history = _breakout_history(210, hours)
    reference = [
        replace(
            candle,
            symbol="ETHUSDT",
            open=candle.open * 3 + index % 5,
            close=candle.close * 3 + (index * 7) % 5,
            high=candle.high * 3 + 5,
            low=candle.low * 3 - 5,
        )
        for index, candle in enumerate(history)
    ]
    config = RunConfig.model_validate(
        {
            **_config().model_dump(),
            "strategy_id": "breakout-fixture",
            "indicator_mode": "all",
            "reference_symbol": "ETHUSDT",
            "end": _BASE + timedelta(hours=hours),
            "money_management": {"mode": "manual"},
            "cost_values": {
                "futures_taker_fee_rate": Decimal("0.0004"),
                "futures_entry_slippage_rate": Decimal("0.0005"),
                "exit_slippage_rate": Decimal("0.0005"),
                "funding_fallback_rate": Decimal("0.0001"),
            },
        }
    )

    def run(root: Path, registry: IndicatorRegistry) -> tuple[RunResult, _RequestRecordingBroker]:
        monkeypatch.setattr(engine_module, "DEFAULT_REGISTRY", registry)
        monkeypatch.setattr(evidence_sink_module, "DEFAULT_REGISTRY", registry)
        costs = BacktestCostModel(config.cost_values)
        broker = _RequestRecordingBroker(costs)
        result = Engine(
            _ReferenceFeed(history, reference),
            broker,
            BacktestClock.from_candles(history),
            costs,
            BacktestEvidenceSink(root),
            _Catalog(),
            _breakout_manager(_FullRegistryManagedStrategy),
            prereg=_prereg(),
        ).run(config)
        return result, broker

    with_entry, with_broker = run(tmp_path / "with", DEFAULT_REGISTRY)
    without_entry, without_broker = run(tmp_path / "without", _default_registry_without_breakout())

    # A mutation that lets the new entry touch the order path (a sizing input, the
    # order of engine events, or a rejected entry) changes one of the comparisons below.
    # (1) The definitions are the full registry, with the new key only where it is held.
    with_definitions = _table_rows(with_entry.evidence_path, "INDICATOR_DEFINITION")
    without_definitions = _table_rows(without_entry.evidence_path, "INDICATOR_DEFINITION")
    assert (len(with_definitions), len(without_definitions)) == (94, 93)
    assert len(with_definitions) == len(DEFAULT_REGISTRY.list())
    assert [row["enabled_reason"] for row in with_definitions] == ["all"] * 94
    assert [row for row in with_definitions if row["indicator_key"] == _BREAKOUT_KEY]
    assert not [row for row in without_definitions if row["indicator_key"] == _BREAKOUT_KEY]
    assert [row for row in with_definitions if row["indicator_key"] != _BREAKOUT_KEY] == (
        without_definitions
    )

    # (2) and (3): the broker sees the same requests and returns the same fills, with
    # real fees.
    assert with_broker.requests
    assert repr(with_broker.requests) == repr(without_broker.requests)
    assert len(with_broker.fills) == 2
    assert repr(with_broker.fills) == repr(without_broker.fills)
    assert all(fill.fee > 0 for fill in with_broker.fills)

    # (4): the trade, with slippage and a funding charge.
    (trade,) = _table_rows(with_entry.evidence_path, "TRADE")
    assert _table_rows(without_entry.evidence_path, "TRADE") == [trade]
    assert cast(int, trade["slippage"]) > 0
    assert trade["funding_cost"] != 0

    # (5): one funding settlement at the fallback rate.
    (settlement,) = _table_rows(with_entry.evidence_path, "FUNDING_SETTLEMENT")
    assert settlement["rate_source"] == "fallback"
    assert _table_rows(without_entry.evidence_path, "FUNDING_SETTLEMENT") == [settlement]

    # (6): every hashed table outside the series records is unchanged.
    for table in HASH_TABLES:
        if table in _SERIES_RECORD_TABLES:
            continue
        assert _table_rows(with_entry.evidence_path, table) == _table_rows(
            without_entry.evidence_path, table
        ), table

    # (7) and (8): the outcome. The existing source contract check groups OHLCV source
    # rows by timeframe only, so a reference symbol on the strategy timeframe leaves both
    # runs `diagnostic_only`; only their agreement is required here.
    assert with_entry.r_multiples == without_entry.r_multiples
    assert with_entry.integrity_status == without_entry.integrity_status

    def passed_by_check(path: str) -> dict[object, object]:
        return {row["check_name"]: row["passed"] for row in _table_rows(path, "INTEGRITY_CHECK")}

    assert passed_by_check(with_entry.evidence_path) == passed_by_check(without_entry.evidence_path)


class _SilentBreakoutStrategy(_BreakoutDeclaringStrategy):
    """Declare EMA(9) and the new entry, record each bar's mapping, and never trade."""

    observed_indicators: ClassVar[list[dict[str, object]]] = []

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> None:
        del current_position
        indicators = market_data["indicators"]
        assert isinstance(indicators, Mapping)
        type(self).observed_indicators.append(dict(indicators))


def test_a_run_without_a_trade_records_the_new_entry_without_trade_features(
    tmp_path: Path,
) -> None:
    history = _breakout_history(55, 4)
    preload, evaluation = history[:55], history[55:]
    config = RunConfig.model_validate(
        {**_config().model_dump(), "strategy_id": "breakout-fixture", "indicator_mode": "auto"}
    )
    costs = BacktestCostModel(config.cost_values)
    _SilentBreakoutStrategy.observed_indicators.clear()

    result = Engine(
        _Feed(history),
        _Broker(costs),
        BacktestClock.from_candles(history),
        costs,
        BacktestEvidenceSink(tmp_path),
        _Catalog(),
        _breakout_manager(_SilentBreakoutStrategy),
        prereg=_prereg(),
    ).run(config)

    spec = DEFAULT_REGISTRY.get("Bollinger Breakout", {"period": 50, "multiplier": 1.0})
    expected = cast(
        list[dict[str, float]],
        spec.compute_vectorized(preload[-51:] + evaluation),
    )[51:]
    # A mutation that writes trade feature rows without a trade, or that drops the new
    # entry from the snapshots or from the strategy's mapping, fails here.
    with sqlite3.connect(result.evidence_path) as connection:
        assert _count(connection, "TRADE") == 0
        assert _count(connection, "TRADE_FEATURE_SNAPSHOT") == 0
        rows = connection.execute(
            """
            SELECT value_json
            FROM INDICATOR_SNAPSHOT
            WHERE indicator_key = ?
            ORDER BY feature_ts
            """,
            (_BREAKOUT_KEY,),
        ).fetchall()
    assert len(rows) == len(evaluation) == 4
    assert [json.loads(value_json) for (value_json,) in rows] == expected
    observed = _SilentBreakoutStrategy.observed_indicators
    assert len(observed) == 4
    assert [indicators[_BREAKOUT_KEY] for indicators in observed] == expected
    assert result.integrity_status == "passed"


# Issue 69: three capability entries record behavior the Engine already has. The tests below
# follow docs/design-issue-69-dry-run-declared-timeframe.md, tests T11 to T13.

_TRUE_RANGE_FIVE = (100.0, 102.5, 97.5, 100.0)
_DECISION_REFERENCE = 102.0


def _managed_entry_for(mode: str) -> type:
    """DecisionIntent ENTER_LONG at _BASE with reference_price _DECISION_REFERENCE (102), which
    is neither the deciding close nor the next open, declaring ``mode`` as its only policy."""

    class _ManagedEntry(_ManagedLiquidationStrategy):
        @classmethod
        def get_metadata(cls) -> StrategyMetadata:
            metadata = _ManagedLiquidationStrategy.get_metadata()
            metadata.money_management = MoneyManagementSupport(
                supported=(mode,),
                default=mode,
                supports_external_stop=True,
                supports_external_take_profit=True,
                supports_signal_exit=True,
            )
            return metadata

        def analyze(
            self,
            market_data: dict[str, object],
            current_position: Position | None,
        ) -> DecisionIntent | None:
            decision = super().analyze(market_data, current_position)
            if decision is None:
                return None
            return replace(decision, reference_price=_DECISION_REFERENCE)

    return _ManagedEntry


_PROTECTION_STOP_ROWS = (
    _TRUE_RANGE_FIVE,
    (104.0, 105.0, 103.0, 104.0),
    (104.0, 104.5, 93.0, 93.5),
    (93.5, 94.0, 91.0, 91.5),
)
_PROTECTION_TARGET_ROWS = (
    _TRUE_RANGE_FIVE,
    (104.0, 105.0, 103.0, 104.0),
    (104.0, 122.5, 103.5, 122.0),
    (122.0, 122.5, 121.5, 122.0),
)


@pytest.mark.parametrize(
    ("mode", "settings", "rows", "take_profit"),
    [
        pytest.param(
            "signal-exit-atr",
            {"atr_period": 14, "atr_stop_multiple": 2.0},
            _PROTECTION_STOP_ROWS,
            None,
            id="signal-exit-atr-stop",
        ),
        pytest.param(
            "manual",
            {"atr_stop_multiple": 2.0, "reward_risk": 10.0},
            _PROTECTION_STOP_ROWS,
            202.0,
            id="manual-stop",
        ),
        pytest.param(
            "manual",
            {"atr_stop_multiple": 2.0, "reward_risk": 2.0},
            _PROTECTION_TARGET_ROWS,
            122.0,
            id="manual-target",
        ),
    ],
)
def test_protection_is_planned_at_the_decision_price_and_kept_after_the_fill(
    tmp_path: Path,
    mode: str,
    settings: Mapping[str, object],
    rows: Sequence[tuple[float, float, float, float]],
    take_profit: float | None,
) -> None:
    # Every bar has a true range of 5, so ATR(14) is 5 and the planned stop distance is 10.
    # The decision's reference price is 102, the deciding close 100, and the next open 104.
    # Planned from the reference: stop 92, targets 122 and 202. Planned from the close: stop
    # 90, which the bar reaching 91 never touches, and target 120. Planned from the fill: stop
    # 94, which the bar reaching 93 would touch, and target 124, which no bar reaches.
    candles = _probe_candles(rows, preload_row=_TRUE_RANGE_FIVE, preload=20)
    money_management = RunConfig.model_validate(
        {**_config().model_dump(), "money_management": {"mode": mode, **settings}}
    ).money_management

    result, _, _ = _run_liquidation_probe(
        tmp_path, _managed_entry_for(mode), candles, money_management=money_management
    )

    with sqlite3.connect(result.evidence_path) as connection:
        assert connection.execute(
            "SELECT stop_price, take_profit_price FROM DECISION WHERE action = 'enter'"
        ).fetchall() == [(92.0, take_profit)]
        assert connection.execute(
            "SELECT price, stop_loss, take_profit FROM SIGNAL"
        ).fetchall() == [(102.0, 92.0, take_profit)]
        executions = connection.execute(
            """
            SELECT execution_ts, reference_price, quantity, exit_reason
            FROM EXECUTION
            ORDER BY execution_id
            """
        ).fetchall()
        trades = connection.execute("SELECT exit_reason, gross_pnl FROM TRADE").fetchall()
    entry, exit_ = executions
    # The risk budget is 100 and the quantity is the budget over the reference-to-stop
    # distance 10, not over the fill-to-stop distance 12.
    assert (entry[0], _decimal(entry[1]), _decimal(entry[2]), entry[3]) == (
        _ms(_BASE + timedelta(hours=1)) + 1,
        Decimal("104"),
        Decimal("10"),
        None,
    )
    if take_profit == 122.0:
        # The target 122 is touched inside the bar that opens at _BASE + 2h.
        assert (exit_[0], _decimal(exit_[1]), exit_[3]) == (
            _ms(_BASE + timedelta(hours=3)),
            Decimal("122"),
            "TAKE_PROFIT",
        )
        assert [reason for reason, _ in trades] == ["TAKE_PROFIT"]
    else:
        # Nothing closes on the bar at _BASE + 2h (low 93); the stop 92 closes the position
        # inside the bar that opens at _BASE + 3h (low 91). The loss, 10 x (104 - 92) = 120
        # before costs, exceeds the risk budget of 100 in this fixture.
        assert (exit_[0], _decimal(exit_[1]), exit_[3]) == (
            _ms(_BASE + timedelta(hours=4)),
            Decimal("92"),
            "STOP_LOSS",
        )
        assert [(reason, _decimal(gross)) for reason, gross in trades] == [
            ("STOP_LOSS", Decimal("-120"))
        ]
    _assert_six_checks_pass(result)
    assert (
        capability("money_management.protection_anchored_at_decision_price").value
        == "decision_reference_price"
    )


class _FundingMeasuredAt16Feed(_Feed):
    """Measures funding 0.0003 at the 16:00 UTC boundary only; other boundaries have none."""

    def funding(self, symbol: str, at: datetime) -> Decimal:
        del symbol
        if at.hour == 16:
            return Decimal("0.0003")
        raise LookupError("no measured funding at this boundary")


def _run_funding_probe(
    root: Path,
    signals: Mapping[int, tuple[float | None, float | None, int]],
    rows: Sequence[tuple[float, float, float, float]],
    *,
    hours: int,
    market_type: MarketType = MarketType.FUTURES,
    fallback_rate: Decimal | None = None,
) -> RunResult:
    """Run _liquidation_probe(signals) on _FLAT_ROW preload and ``rows`` with zero fees and
    _FundingMeasuredAt16Feed; funding_fallback_rate is left out of cost_values unless given."""
    candles = _probe_candles(rows, preload_row=_FLAT_ROW)
    base = _config(run_name="funding-probe")
    cost_values = {
        name: value for name, value in base.cost_values.items() if name != "funding_fallback_rate"
    }
    if fallback_rate is not None:
        cost_values["funding_fallback_rate"] = fallback_rate
    config = base.model_copy(
        update={
            "strategy_id": "hold-fixture",
            "cost_values": cost_values,
            "end": _BASE + timedelta(hours=hours),
            "market_type": market_type.value,
        }
    )
    adaptee = _liquidation_probe(signals, market_type=market_type)
    costs = BacktestCostModel(config.cost_values)
    plugins = InProcessStrategyRegistry()
    plugins.register("hold-fixture", adaptee)
    root.mkdir(parents=True, exist_ok=True)
    return Engine(
        _FundingMeasuredAt16Feed(candles),
        _Broker(costs),
        BacktestClock.from_candles(candles),
        costs,
        BacktestEvidenceSink(root),
        _Catalog(),
        AdapterManager(
            _HoldStrategyCatalog(adaptee),
            plugins,
            money_management_policies=registered_money_management(),
        ),
        prereg=_prereg(),
    ).run(config)


def _settlements(result: RunResult) -> list[tuple[datetime, float, str]]:
    with sqlite3.connect(result.evidence_path) as connection:
        rows = connection.execute(
            """
            SELECT settled_at, funding_rate, rate_source
            FROM FUNDING_SETTLEMENT
            ORDER BY settled_at
            """
        ).fetchall()
    return [
        (datetime.fromtimestamp(settled_at / 1000, tz=UTC), float(rate), str(source))
        for settled_at, rate, source in rows
    ]


def _trade_exits(result: RunResult) -> list[str]:
    with sqlite3.connect(result.evidence_path) as connection:
        return [str(row[0]) for row in connection.execute("SELECT exit_reason FROM TRADE")]


def test_funding_settles_only_at_utc_boundaries_with_measured_or_fallback_rates(
    tmp_path: Path,
) -> None:
    flat_day = [_FLAT_ROW] * 24
    sixteen = datetime(2026, 1, 1, 16, tzinfo=UTC)
    midnight = datetime(2026, 1, 2, tzinfo=UTC)

    # The entry decided on the bar closing at 08:00 fills at 08:00:00.001, after that boundary.
    entered_at_eight = _run_funding_probe(
        tmp_path / "after-eight", {6: (80.0, None, 1)}, flat_day, hours=24
    )
    assert _settlements(entered_at_eight) == [
        (sixteen, 0.0003, "measured"),
        (midnight, 0.0001, "fallback"),
    ]
    assert _trade_exits(entered_at_eight) == ["END_OF_DATA"]

    # The 08:00 boundary is the close of the bar that stops the position: it settles first.
    stopped = _run_funding_probe(
        tmp_path / "stopped",
        {0: (80.0, None, 1)},
        [_FLAT_ROW] * 6 + [(100.0, 100.5, 79.0, 79.5)] + [_FLAT_ROW] * 2,
        hours=9,
    )
    assert _settlements(stopped) == [(datetime(2026, 1, 1, 8, tzinfo=UTC), 0.0001, "fallback")]
    assert _trade_exits(stopped) == ["STOP_LOSS"]

    spot = _run_funding_probe(
        tmp_path / "spot",
        {6: (80.0, None, 1)},
        flat_day,
        hours=24,
        market_type=MarketType.SPOT,
    )
    assert _settlements(spot) == []
    assert _trade_exits(spot) == ["END_OF_DATA"]

    other_fallback = _run_funding_probe(
        tmp_path / "other-fallback",
        {6: (80.0, None, 1)},
        flat_day,
        hours=24,
        fallback_rate=Decimal("0.0002"),
    )
    assert _settlements(other_fallback) == [
        (sixteen, 0.0003, "measured"),
        (midnight, 0.0002, "fallback"),
    ]

    for result in (entered_at_eight, stopped, spot, other_fallback):
        assert result.integrity_status == "passed"
        for settled_at, _, _ in _settlements(result):
            assert settled_at.hour in {0, 8, 16}
            assert (settled_at.minute, settled_at.second, settled_at.microsecond) == (0, 0, 0)
    assert BacktestCostModel().funding_rate(datetime(2026, 1, 1, 8, tzinfo=UTC)) == Decimal(
        "0.0001"
    )
    assert capability("costs.funding_settlement").value == ("00:00", "08:00", "16:00")


_FORCED_CLOSE_ROWS = (
    (100.0, 100.5, 99.5, 100.0),
    (101.0, 101.5, 100.5, 101.25),
    (102.0, 103.0, 101.5, 102.75),
    (103.0, 104.0, 102.5, 103.5),
)
_FORCED_CLOSE_COSTS = {
    "futures_taker_fee_rate": Decimal("0.0004"),
    "exit_slippage_rate": Decimal("0.0001"),
}


def _forced_close_run(
    root: Path,
    signals: Mapping[int, tuple[float | None, float | None, int]],
    *,
    missing_hour: int | None = None,
    rows: Sequence[tuple[float, float, float, float]] = _FORCED_CLOSE_ROWS,
) -> tuple[RunResult, list[tuple[object, ...]], list[tuple[object, ...]]]:
    """Run ``rows`` (the four _FORCED_CLOSE_ROWS unless given, without the bar at _BASE +
    missing_hour, ending at _BASE + len(rows) hours) with a 0.0004 fee and 0.0001 exit
    slippage; return the result, the executions with prices restored, and the decisions."""
    candles = _probe_candles(rows, preload_row=_FLAT_ROW)
    if missing_hour is not None:
        missing = _BASE + timedelta(hours=missing_hour)
        candles = [candle for candle in candles if candle.open_time != missing]
    root.mkdir(parents=True, exist_ok=True)
    result, _, _ = _run_liquidation_probe(
        root,
        _liquidation_probe(signals),
        candles,
        cost_values=_FORCED_CLOSE_COSTS,
        end=_BASE + timedelta(hours=len(rows)),
    )
    with sqlite3.connect(result.evidence_path) as connection:
        executions = [
            (
                row[0],
                row[1],
                *(_decimal(value) for value in row[2:7]),
                row[7],
            )
            for row in connection.execute(
                """
                SELECT decision_id, execution_ts, reference_price, price, quantity, fee,
                       slippage, exit_reason
                FROM EXECUTION
                ORDER BY execution_id
                """
            )
        ]
        decisions = connection.execute(
            """
            SELECT decision_id, decision_ts, action, skip_reason
            FROM DECISION
            ORDER BY decision_id
            """
        ).fetchall()
    return result, executions, decisions


def test_end_of_data_and_a_data_gap_close_at_the_last_confirmed_close(tmp_path: Path) -> None:
    entry = (
        1,
        _ms(_BASE + timedelta(hours=1)) + 1,
        Decimal("101"),
        Decimal("101"),
        Decimal("5"),
        Decimal("0.202"),
        Decimal("0"),
        None,
    )

    result, executions, _ = _forced_close_run(tmp_path / "end", {0: (80.0, None, 1)})
    assert executions == [
        entry,
        (
            None,
            _ms(_BASE + timedelta(hours=4)) + 1,
            Decimal("103.5"),
            Decimal("103.48965"),
            Decimal("5"),
            Decimal("0.2069793"),
            Decimal("0.05175"),
            "END_OF_DATA",
        ),
    ]
    _assert_six_checks_pass(result)

    result, executions, decisions = _forced_close_run(
        tmp_path / "gap", {0: (80.0, None, 1)}, missing_hour=2
    )
    gap_exit = (
        2,
        _ms(_BASE + timedelta(hours=2)) + 1,
        Decimal("101.25"),
        Decimal("101.239875"),
        Decimal("5"),
        Decimal("0.20247975"),
        Decimal("0.050625"),
        "DATA_GAP",
    )
    assert executions == [entry, gap_exit]
    assert decisions[1] == (2, _ms(_BASE + timedelta(hours=2)), "exit", None)
    _assert_six_checks_pass(result)

    # An exit decided on the bar before the gap needs the missing bar: it is a skip, and the
    # Engine's own DATA_GAP exit still closes the position.
    result, executions, decisions = _forced_close_run(
        tmp_path / "gap-exit-signal", {0: (80.0, None, 1), 1: (None, None, 1)}, missing_hour=2
    )
    assert decisions[1:] == [
        (2, _ms(_BASE + timedelta(hours=2)), "skip", "next_candle_gap"),
        (3, _ms(_BASE + timedelta(hours=2)), "exit", None),
    ]
    assert [row[-1] for row in executions] == [None, "DATA_GAP"]
    assert executions[1][1:] == gap_exit[1:]
    _assert_six_checks_pass(result)

    result, executions, decisions = _forced_close_run(
        tmp_path / "end-exit-signal", {0: (80.0, None, 1), 3: (None, None, 1)}
    )
    assert decisions[1:] == [(2, _ms(_BASE + timedelta(hours=4)), "skip", "end_of_data")]
    assert [row[-1] for row in executions] == [None, "END_OF_DATA"]
    _assert_six_checks_pass(result)

    # Bars missing at the very end are not a gap: the run ends at the last bar it has.
    result, executions, _ = _forced_close_run(
        tmp_path / "tail", {0: (80.0, None, 1)}, missing_hour=3
    )
    assert executions == [
        entry,
        (
            None,
            _ms(_BASE + timedelta(hours=3)) + 1,
            Decimal("102.75"),
            Decimal("102.739725"),
            Decimal("5"),
            Decimal("0.20547945"),
            Decimal("0.051375"),
            "END_OF_DATA",
        ),
    ]
    _assert_six_checks_pass(result)

    # The bar before a gap is processed first: its stop closes the position, so no DATA_GAP.
    result, executions, _ = _forced_close_run(
        tmp_path / "stopped-before-gap",
        {0: (80.0, None, 1)},
        missing_hour=3,
        rows=(
            *_FORCED_CLOSE_ROWS[:2],
            (102.0, 103.0, 79.0, 79.5),
            _FORCED_CLOSE_ROWS[3],
            _FORCED_CLOSE_ROWS[3],
        ),
    )
    assert [row[-1] for row in executions] == [None, "STOP_LOSS"]
    _assert_six_checks_pass(result)
    assert capability("exit.forced_close_at_last_close").value == ("END_OF_DATA", "DATA_GAP")


# Issue 69: the capability entry series.warmup_is_the_longest_requirement records how the
# Engine warms series on the run's timeframe. The test below follows section 11 of
# docs/design-issue-69-dry-run-declared-timeframe.md, test T16.

_WARMUP_PRELOAD = 120
_WARMUP_EVALUATION = 6
_WARMUP_RSI = "rsi:period=14@1h"
_WARMUP_ATR = "atr:period=14@1h"
_WARMUP_RSI_DESCRIPTOR = {"name": "RSI", "params": {"period": 14}}

_PriceRow = tuple[float, float, float, float]


def _warmup_wave_rows() -> list[_PriceRow]:
    """120 warm-up candidates and six evaluation bars on a wave whose closes never repeat."""
    rows: list[_PriceRow] = []
    previous: float | None = None
    for index in range(_WARMUP_PRELOAD + _WARMUP_EVALUATION):
        close = round(100 + 8 * math.sin(index / 6) + 3 * math.sin(index / 2.3), 4)
        open_price = close if previous is None else previous
        high = round(max(open_price, close) + 0.5 + (index % 4) * 0.25, 4)
        low = round(min(open_price, close) - 0.5 - (index % 3) * 0.25, 4)
        rows.append((open_price, high, low, close))
        previous = close
    return rows


def _warmup_trend_rows() -> list[_PriceRow]:
    """60 rising bars, then 60 flat warm-up candidates and four flat evaluation bars."""
    rising = [(100.0 + index, 101.0 + index, 99.0 + index, 100.5 + index) for index in range(60)]
    return rising + [(159.5, 160.0, 159.0, 159.5)] * 64


def _warmup_candles(rows: Sequence[_PriceRow]) -> list[Candle]:
    """Hourly BTCUSDT candles whose bar 120 opens at _BASE."""
    first = _BASE - timedelta(hours=_WARMUP_PRELOAD)
    return [
        Candle(
            symbol="BTCUSDT",
            exchange="binance",
            timeframe="1h",
            open_time=first + timedelta(hours=index),
            close_time=first + timedelta(hours=index + 1),
            open=open_price,
            high=high,
            low=low,
            close=close,
            volume=100.0,
            quote_volume=10_000.0,
            trade_count=10,
        )
        for index, (open_price, high, low, close) in enumerate(rows)
    ]


class _WarmupRecordingStrategy(_ManagedLiquidationStrategy):
    observed_open_times: ClassVar[list[list[datetime]]] = []
    observed_indicators: ClassVar[list[dict[str, object]]] = []


def _warmup_strategy(
    series: Sequence[Mapping[str, object]], min_history: int
) -> type[_WarmupRecordingStrategy]:
    """Declare ``series`` and ``min_history`` under signal-exit-atr only; record the open
    times of the candles and the indicator mapping received at every bar, and never trade."""

    class _WarmupStrategy(_WarmupRecordingStrategy):
        observed_open_times: ClassVar[list[list[datetime]]] = []
        observed_indicators: ClassVar[list[dict[str, object]]] = []

        @classmethod
        def get_metadata(cls) -> StrategyMetadata:
            metadata = _ManagedLiquidationStrategy.get_metadata()
            metadata.required_indicators = [dict(item) for item in series]
            metadata.min_history = min_history
            metadata.money_management = MoneyManagementSupport(
                supported=("signal-exit-atr",),
                default="signal-exit-atr",
                supports_external_stop=True,
                supports_external_take_profit=True,
                supports_signal_exit=True,
            )
            return metadata

        def analyze(
            self,
            market_data: dict[str, object],
            current_position: Position | None,
        ) -> DecisionIntent | None:
            del current_position
            candles = market_data["candles"]
            indicators = market_data["indicators"]
            assert isinstance(candles, list)
            assert isinstance(indicators, Mapping)
            type(self).observed_open_times.append([candle.open_time for candle in candles])
            type(self).observed_indicators.append(dict(indicators))
            return None

    return _WarmupStrategy


def _warmup_run(
    root: Path, strategy: type[_WarmupRecordingStrategy], candles: list[Candle]
) -> tuple[RunResult, int, int, list[tuple[str, int]]]:
    """Run under signal-exit-atr through the last bar; return the result, warmup_candles,
    warmup_start, and the INDICATOR_DEFINITION (indicator_key, min_history) rows by key."""
    money_management = RunConfig.model_validate(
        {**_config().model_dump(), "money_management": {"mode": "signal-exit-atr"}}
    ).money_management
    result, _, _ = _run_liquidation_probe(
        root,
        strategy,
        candles,
        money_management=money_management,
        end=_BASE + timedelta(hours=len(candles) - _WARMUP_PRELOAD),
    )
    with sqlite3.connect(result.evidence_path) as connection:
        warmup_candles, warmup_start = connection.execute(
            "SELECT warmup_candles, warmup_start FROM BACKTEST_RUN_LOCAL"
        ).fetchone()
        definitions = connection.execute(
            "SELECT indicator_key, min_history FROM INDICATOR_DEFINITION ORDER BY indicator_key"
        ).fetchall()
    _assert_six_checks_pass(result)
    return result, warmup_candles, warmup_start, definitions


def _seeded(
    name: str, params: Mapping[str, float], candles: Sequence[Candle], kept: int, through: int
) -> object:
    """The registered state seeded with the last ``kept`` warm-up candidates and then updated
    with candles 120 to ``through``: the value the Engine passes at bar ``through``."""
    state = DEFAULT_REGISTRY.get(name, params).make_state()
    state.seed(candles[_WARMUP_PRELOAD - kept : _WARMUP_PRELOAD])
    value: object = None
    for candle in candles[_WARMUP_PRELOAD : through + 1]:
        value = state.update(candle)
    return value


def _number(value: object) -> float:
    assert isinstance(value, float)
    return value


def test_series_are_seeded_from_the_longest_warmup_on_their_stream(tmp_path: Path) -> None:
    wave = _warmup_candles(_warmup_wave_rows())
    rsi_params = {"period": 14}
    atr_params = {"period": 14}
    declared = [_BREAKOUT_DESCRIPTOR, _WARMUP_RSI_DESCRIPTOR]

    # (a) The longest registered warm-up, Bollinger Breakout(50) at 51 bars, sets the count.
    # The policy's ATR(14) is seeded from the same 51 bars, not from its own 14.
    strategy = _warmup_strategy(declared, 1)
    _, warmup_candles, warmup_start, definitions = _warmup_run(tmp_path / "longest", strategy, wave)
    assert (warmup_candles, warmup_start) == (51, _ms(_BASE - timedelta(hours=51)))
    assert definitions == [(_WARMUP_ATR, 14), (_BREAKOUT_KEY, 51), (_WARMUP_RSI, 15)]
    assert len(strategy.observed_open_times) == _WARMUP_EVALUATION
    for bar in range(_WARMUP_EVALUATION):
        through = _WARMUP_PRELOAD + bar
        assert strategy.observed_open_times[bar] == [
            candle.open_time for candle in wave[_WARMUP_PRELOAD - 51 : through + 1]
        ]
        indicators = strategy.observed_indicators[bar]
        assert indicators[_WARMUP_RSI] == _seeded("RSI", rsi_params, wave, 51, through)
        assert indicators[_WARMUP_ATR] == _seeded("ATR", atr_params, wave, 51, through)
    first = strategy.observed_indicators[0]
    # Observed: RSI 82.0589 against 80.4829 and ATR 2.826423 against 2.816755 from 120 bars.
    longer_rsi = _seeded("RSI", rsi_params, wave, 120, _WARMUP_PRELOAD)
    longer_atr = _seeded("ATR", atr_params, wave, 120, _WARMUP_PRELOAD)
    assert abs(_number(first[_WARMUP_RSI]) - _number(longer_rsi)) > 1.0
    assert abs(_number(first[_WARMUP_ATR]) - _number(longer_atr)) > 0.005

    # (b) The strategy's min_history lengthens the warm-up of every series on the stream.
    strategy = _warmup_strategy(declared, 120)
    _, warmup_candles, warmup_start, _ = _warmup_run(tmp_path / "min-history", strategy, wave)
    assert (warmup_candles, warmup_start) == (120, _ms(_BASE - timedelta(hours=120)))
    for bar in range(_WARMUP_EVALUATION):
        through = _WARMUP_PRELOAD + bar
        assert strategy.observed_open_times[bar] == [
            candle.open_time for candle in wave[: through + 1]
        ]
        indicators = strategy.observed_indicators[bar]
        assert indicators[_WARMUP_RSI] == _seeded("RSI", rsi_params, wave, 120, through)
        assert indicators[_WARMUP_ATR] == _seeded("ATR", atr_params, wave, 120, through)

    # (c) A shorter requirement follows the largest: RSI(14) needs 15, so ATR(14) gets 15 too.
    strategy = _warmup_strategy([_WARMUP_RSI_DESCRIPTOR], 1)
    _, warmup_candles, _, _ = _warmup_run(tmp_path / "rsi-only", strategy, wave)
    assert warmup_candles == 15
    for bar in range(_WARMUP_EVALUATION):
        through = _WARMUP_PRELOAD + bar
        indicators = strategy.observed_indicators[bar]
        assert indicators[_WARMUP_RSI] == _seeded("RSI", rsi_params, wave, 15, through)
        assert indicators[_WARMUP_ATR] == _seeded("ATR", atr_params, wave, 15, through)
    # Observed: ATR 2.690117 from 15 bars against 2.765944 from 14.
    own_atr = _seeded("ATR", atr_params, wave, 14, _WARMUP_PRELOAD)
    assert abs(_number(strategy.observed_indicators[0][_WARMUP_ATR]) - _number(own_atr)) > 0.05

    # (d) An output that keeps its previous value depends on how far back the seed starts: 51
    # flat bars leave the breakout trend at 0.0, 120 bars carry the rise forward as 1.0.
    trend = _warmup_candles(_warmup_trend_rows())
    for min_history, expected in ((1, 0.0), (120, 1.0)):
        strategy = _warmup_strategy(declared, min_history)
        _warmup_run(tmp_path / f"trend-{min_history}", strategy, trend)
        trends = []
        for indicators in strategy.observed_indicators:
            breakout = indicators[_BREAKOUT_KEY]
            assert isinstance(breakout, dict)
            trends.append(breakout["trend"])
        assert trends == [expected] * 4

    # (f) The Turtle daily N is computed over every daily bar the feed returned, not only the
    # last 20 before the start.
    first_day = datetime(2025, 11, 22, tzinfo=UTC)
    daily = []
    for index in range(40):
        width = 1.0 + (index % 7) * 1.5 if index < 20 else 2.0
        daily.append(
            Candle(
                symbol="BTCUSDT",
                exchange="binance",
                timeframe="1d",
                open_time=first_day + timedelta(days=index),
                close_time=first_day + timedelta(days=index + 1),
                open=100.0,
                high=100.0 + width / 2,
                low=100.0 - width / 2,
                close=100.0,
                volume=100.0,
                quote_volume=None,
                trade_count=None,
            )
        )
    n_at = datetime(2026, 1, 1, tzinfo=UTC)
    assert daily[-1].close_time == n_at
    config = RunConfig.model_validate(
        {
            **_vessel_config(run_name="vessel-turtle").model_dump(),
            "money_management": {
                "mode": "turtle",
                "n_period": 20,
                "n_timeframe": "1d",
                "stop_n_multiple": 2.0,
                "leverage_cap": 10,
            },
        }
    )
    candles = _vessel_candles()
    costs = BacktestCostModel(config.cost_values)
    result = Engine(
        _TurtleDailyFeed(candles, daily),
        BacktestBroker(costs),
        BacktestClock.from_candles(candles),
        costs,
        BacktestEvidenceSink(tmp_path / "turtle"),
        _Catalog(),
        _vessel_manager(),
        prereg=_prereg(),
    ).run(config)
    with sqlite3.connect(result.evidence_path) as connection:
        signals = connection.execute(
            "SELECT metadata_json FROM SIGNAL WHERE derived_intent = 'enter'"
        ).fetchall()
    assert len(signals) == 1
    plan = json.loads(signals[0][0])["money_management"]
    every_day_n = dict(turtle_n_series(daily, period=20))[n_at]
    last_twenty = [candle for candle in daily if candle.close_time <= config.start][-20:]
    last_twenty_n = turtle_n_series(last_twenty, period=20)[-1][1]
    # Observed: 3.174041395887976 over every daily bar, 2.0 over the last 20.
    assert plan["volatility"] == every_day_n
    assert datetime.fromisoformat(plan["volatility_timestamp"]) == n_at
    assert plan["volatility"] != last_twenty_n
    assert result.integrity_status == "passed"

    # (g) Neither a series declaration nor the run configuration has a warm-up setting.
    with pytest.raises(
        ValueError,
        match="series descriptor must contain exactly name, params, and optional timeframe",
    ):
        series_descriptor_parts({"name": "RSI", "params": {"period": 14}, "min_history": 120})
    assert [name for name in RunConfig.model_fields if "warm" in name or "history" in name] == []
    with pytest.raises(ValidationError):
        RunConfig.model_validate({**_config().model_dump(), "warmup_candles": 120})

    assert capability("series.warmup_is_the_longest_requirement").value == (
        "longest_requirement_per_stream"
    )


# Rates whose product with a whole price is off the 8-place grid. This file's fixture prices
# are whole numbers, so with the default rates the settled price implies the model's amount
# exactly; these rates make the two differ on every fill of a few units or more.
_OFF_GRID_SLIPPAGE: Mapping[str, Decimal] = {
    "futures_entry_slippage_rate": Decimal("0.000512345678"),
    "exit_slippage_rate": Decimal("0.000123456789"),
}


def _model_slippage(reference_price: int, quantity: int, rate: Decimal) -> int:
    """The slippage model's amount on scaled integers, before the price settles."""
    unit = Decimal(1) / Decimal(10**8)
    notional = (Decimal(reference_price) * unit * Decimal(quantity) * unit).quantize(
        unit, rounding=ROUND_HALF_EVEN
    )
    return int((notional * rate).quantize(unit, rounding=ROUND_HALF_EVEN) * 10**8)


def _run_exit_path(path: str, root: Path) -> RunResult:
    if path == "reversal":
        return _run_liquidation_probe(
            root, _ReversalStrategy, _reversal_candles(), cost_values=_OFF_GRID_SLIPPAGE
        )[0]
    if path == "data-gap":
        candles = [
            candle for candle in _candles() if candle.open_time != _BASE + timedelta(hours=2)
        ]
        return _run_liquidation_probe(root, _Strategy, candles, cost_values=_OFF_GRID_SLIPPAGE)[0]
    if path == "intrabar-liquidation":
        return _run_liquidation_probe(
            root,
            _liquidation_probe({0: (None, 200.0, 5)}),
            _liquidation_probe_candles(PositionSide.LONG),
            sizing_method="pct",
            position_size_pct=0.2,
            risk_per_trade=None,
            cost_values=_OFF_GRID_SLIPPAGE,
        )[0]
    if path == "funding-liquidation":
        engine, config = _daily_engine(
            root, _Catalog(), [], funding_rate=Decimal("2"), cost_update=_OFF_GRID_SLIPPAGE
        )
        return engine.run(config)
    raise ValueError(f"unknown exit path: {path}")


def _liquidation_source(connection: sqlite3.Connection) -> str:
    """Name what produced the run's one LIQUIDATION fill.

    A funding liquidation is decided at a settlement whose payment was clipped and fills at
    that boundary + 1ms. An intrabar liquidation is decided at the open of the bar that
    reached the level and fills at its close, with no clipped settlement in the run.
    """
    liquidations = connection.execute(
        "SELECT e.execution_ts, d.decision_ts FROM EXECUTION AS e"
        " JOIN DECISION AS d ON d.decision_id = e.decision_id"
        " WHERE e.exit_reason = 'LIQUIDATION'"
    ).fetchall()
    assert len(liquidations) == 1, liquidations
    ((execution_ts, decision_ts),) = liquidations
    clipped_at = [
        settled_at
        for (settled_at,) in connection.execute(
            "SELECT settled_at FROM FUNDING_SETTLEMENT"
            " WHERE payment_amount <> theoretical_payment_amount"
        )
    ]
    if clipped_at == [decision_ts] and execution_ts == decision_ts + 1:
        return "funding"
    if not clipped_at and execution_ts > decision_ts + 1:
        return "intrabar"
    return "unidentified"


@pytest.mark.parametrize(
    ("path", "separating", "liquidation_source"),
    [
        pytest.param(
            "reversal", ("REVERSAL", "reversal entry", "END_OF_DATA"), None, id="reversal"
        ),
        pytest.param("data-gap", ("DATA_GAP",), None, id="data-gap"),
        pytest.param(
            "intrabar-liquidation", ("LIQUIDATION",), "intrabar", id="intrabar-liquidation"
        ),
        pytest.param("funding-liquidation", ("LIQUIDATION",), "funding", id="funding-liquidation"),
    ],
)
def test_engine_exit_paths_record_the_slippage_their_price_implies(
    tmp_path: Path,
    path: str,
    separating: tuple[str, ...],
    liquidation_source: str | None,
) -> None:
    """Each Engine exit path records the amount its settled price implies, not the model's."""
    result = _run_exit_path(path, tmp_path)

    assert result.integrity_status == "passed"
    with sqlite3.connect(result.evidence_path) as connection:
        rows: list[tuple[int, int, int, int, int, int, str]] = connection.execute(
            "SELECT reference_price, price, quantity, slippage, reduce_only, gap_filled,"
            " coalesce(exit_reason, '') FROM EXECUTION ORDER BY execution_id"
        ).fetchall()
        if liquidation_source is not None:
            # Both liquidation cases separate the same exit reason, so each must show that
            # its fill came from its own Engine path.
            assert _liquidation_source(connection) == liquidation_source
    for reference_price, price, quantity, slippage, *_ in rows:
        exact = Decimal(abs(price - reference_price)) * Decimal(quantity) / Decimal(10**8)
        implied = int(exact.quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))
        assert slippage == implied, (reference_price, price, quantity)
    entries = [row for row in rows if not row[4]]
    for reason in separating:
        row = (
            entries[1]
            if reason == "reversal entry"
            else next(row for row in rows if row[6] == reason)
        )
        reference_price, _, quantity, slippage, reduce_only, gap_filled, _ = row
        key = "exit_slippage_rate" if reduce_only else "futures_entry_slippage_rate"
        rate = _OFF_GRID_SLIPPAGE[key] * (2 if gap_filled else 1)
        assert slippage != _model_slippage(reference_price, quantity, rate), reason


# --- issue #66: series history windows --------------------------------------------------------


class _TraceState:
    """Record every call a service makes on one series state, then delegate it."""

    def __init__(self, key: str, inner: Any, trace: list[tuple[object, ...]]) -> None:
        self._key = key
        self._inner = inner
        self._trace = trace

    @property
    def warmed_up(self) -> bool:
        self._trace.append(("warmed_up", self._key))
        return bool(self._inner.warmed_up)

    def seed(self, candles: Sequence[Candle], *reference: Sequence[Candle]) -> None:
        self._trace.append(
            (
                "seed",
                self._key,
                len(candles),
                candles[0].close_time if candles else None,
                candles[-1].close_time if candles else None,
            )
        )
        self._inner.seed(candles, *reference)

    def update(self, candle: Candle, *reference: Candle) -> object:
        self._trace.append(("update", self._key, candle.close_time))
        return self._inner.update(candle, *reference)


def _trace_series_calls(
    monkeypatch: pytest.MonkeyPatch,
    trace: list[tuple[object, ...]],
) -> None:
    """Route state creation, finiteness checks, and snapshot records into one trace."""
    from core_lib.series_resolution import series_key as resolved_key

    original_state = ResolvedSeriesSpec.make_state
    original_paired = ResolvedSeriesSpec.make_paired_state
    original_check = Engine._assert_finite_indicator
    original_record = BacktestEvidenceSink.record

    def make_state(self: ResolvedSeriesSpec) -> object:
        return _TraceState(resolved_key(self.spec, self.timeframe), original_state(self), trace)

    def make_paired_state(self: ResolvedSeriesSpec) -> object:
        return _TraceState(resolved_key(self.spec, self.timeframe), original_paired(self), trace)

    def check(value: object, identifier: str, undefined_outputs: tuple[str, ...] = ()) -> None:
        trace.append(("check", identifier))
        original_check(value, identifier, undefined_outputs)

    def record(self: BacktestEvidenceSink, entity: object) -> None:
        values = getattr(entity, "values", {})
        if getattr(entity, "table", None) == "INDICATOR_SNAPSHOT":
            trace.append(("snapshot", values["indicator_key"], bool(values["is_warmup"])))
        original_record(self, entity)

    monkeypatch.setattr(ResolvedSeriesSpec, "make_state", make_state)
    monkeypatch.setattr(ResolvedSeriesSpec, "make_paired_state", make_paired_state)
    monkeypatch.setattr(Engine, "_assert_finite_indicator", staticmethod(check))
    monkeypatch.setattr(BacktestEvidenceSink, "record", record)


class _TraceStrategy(_HoldStrategy):
    """Declare one execution-timeframe and one 4h series, and record the keys received."""

    trace: ClassVar[list[tuple[object, ...]]] = []

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.required_indicators = [
            {"name": "EMA", "params": {"period": 9}},
            {"name": "EMA", "params": {"period": 9}, "timeframe": "4h"},
        ]
        return metadata

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> None:
        del current_position
        indicators = market_data["indicators"]
        assert isinstance(indicators, Mapping)
        type(self).trace.append(("analyze", tuple(indicators)))
        return None


class _PairedTraceStrategy(_PairedStrategy):
    trace: ClassVar[list[tuple[object, ...]]] = []

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> None:
        del current_position
        indicators = market_data["indicators"]
        assert isinstance(indicators, Mapping)
        type(self).trace.append(("analyze", tuple(indicators)))
        return None


def _fixture_engine(
    root: Path,
    adaptee: type,
    feed: DataFeed,
    candles: list[Candle],
    *,
    policies: Mapping[str, type[MoneyManagementBase]] | None = None,
    sink: BacktestEvidenceSink | None = None,
) -> Engine:
    """Build an Engine around one test-only strategy registered as ``hold-fixture``."""
    costs = BacktestCostModel(_config().cost_values)
    plugins = InProcessStrategyRegistry()
    plugins.register("hold-fixture", adaptee)
    return Engine(
        feed,
        _Broker(costs),
        BacktestClock.from_candles(candles),
        costs,
        BacktestEvidenceSink(root) if sink is None else sink,
        _Catalog(),
        AdapterManager(
            _HoldStrategyCatalog(adaptee),
            plugins,
            money_management_policies=(
                registered_money_management() if policies is None else policies
            ),
        ),
        prereg=_prereg(),
    )


def test_an_undeclared_run_keeps_the_baseline_series_call_trace(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pin every series call of a run that declares no history depth.

    The list was written by hand from the Engine as it stood before series history
    windows existed, and this test passed against that code unchanged. A run that
    declares no depth must keep calling its states, checks, and Evidence records in
    exactly this order.
    """
    trace: list[tuple[object, ...]] = []
    _trace_series_calls(monkeypatch, trace)
    _TraceStrategy.trace = trace
    execution, upper = _multi_timeframe_candles(changed_tail=False)
    start = datetime(2026, 1, 3, tzinfo=UTC)
    config = _config(run_name="trace").model_copy(
        update={"strategy_id": "hold-fixture", "start": start, "end": start + timedelta(hours=8)}
    )
    _fixture_engine(
        tmp_path / "single",
        _TraceStrategy,
        _MultiTimeframeFeed(execution, upper),
        execution,
    ).run(config)

    def hour(offset: int) -> datetime:
        return start + timedelta(hours=offset)

    ema_1h = "ema:period=9@1h"
    ema_4h = "ema:period=9@4h"
    expected: list[tuple[object, ...]] = [
        ("seed", ema_1h, 9, hour(-8), hour(0)),
        ("warmed_up", ema_1h),
        ("seed", ema_4h, 8, hour(-32), hour(-4)),
        ("update", ema_4h, hour(0)),
        ("check", "EMA(period=9)"),
        ("warmed_up", ema_4h),
    ]
    for bar in range(1, 9):
        expected += [("update", ema_1h, hour(bar)), ("check", "EMA(period=9)")]
        if bar in (4, 8):
            expected += [("update", ema_4h, hour(bar)), ("check", "EMA(period=9)")]
        expected += [
            ("snapshot", ema_1h, False),
            ("snapshot", ema_4h, False),
            ("analyze", (ema_1h, ema_4h)),
        ]
    assert trace == expected

    paired_trace: list[tuple[object, ...]] = []
    monkeypatch.undo()
    _trace_series_calls(monkeypatch, paired_trace)
    registry = _paired_registry()
    monkeypatch.setattr(engine_module, "DEFAULT_REGISTRY", registry)
    monkeypatch.setattr(evidence_sink_module, "DEFAULT_REGISTRY", registry)
    _PairedTraceStrategy.trace = paired_trace
    execution, primary, reference = _paired_candles(changed_unfinished_tail=False)
    paired_config = config.model_copy(update={"reference_symbol": "ETHUSDT"})
    _fixture_engine(
        tmp_path / "paired",
        _PairedTraceStrategy,
        _PairedFeed(execution, primary, reference),
        execution,
    ).run(paired_config)

    paired = "paired_probe@4h"
    paired_expected: list[tuple[object, ...]] = [
        ("seed", paired, 1, hour(-4), hour(-4)),
        ("update", paired, hour(0)),
        ("check", "PAIRED_PROBE"),
        ("warmed_up", paired),
    ]
    for bar in range(1, 9):
        if bar in (4, 8):
            paired_expected += [("update", paired, hour(bar)), ("check", "PAIRED_PROBE")]
        paired_expected += [("snapshot", paired, False), ("analyze", (paired,))]
    assert paired_trace == paired_expected


_PROBE_ORIGIN = datetime(2026, 1, 1, tzinfo=UTC)
_PROBE = "history_probe@1h"
_PROBE_4H = "history_probe@4h"


class _HistoryProbeState:
    """Count the bars a state has seen so a window shows how it was seeded and updated."""

    min_history = 3

    def __init__(self) -> None:
        self.seen = 0
        self.last: dict[str, float] = {}

    def current(self) -> dict[str, float]:
        return self.last

    @property
    def warmed_up(self) -> bool:
        return self.seen >= 3

    def seed(self, candles: Sequence[Candle]) -> None:
        self.seen = len(candles)

    def update(self, candle: Candle) -> dict[str, float]:
        self.seen += 1
        self.last = {"close": candle.close, "seen": float(self.seen)}
        return self.last


_HISTORY_PROBE_SPEC = IndicatorSpec(
    name="HISTORY_PROBE",
    params={},
    version="1.0.0",
    pinned_impl="test-only history window probe",
    min_history=3,
    category="statistics",
    required_inputs=(),
    _vectorized=lambda candles: [
        {"close": candle.close, "seen": float(index + 1)} for index, candle in enumerate(candles)
    ],
    _state_factory=_HistoryProbeState,
)


class _NanProbeState(_HistoryProbeState):
    def update(self, candle: Candle) -> dict[str, float]:
        super().update(candle)
        return {"upper": math.nan, "lower": candle.close}


_NAN_PROBE_SPEC = IndicatorSpec(
    name="NAN_PROBE",
    params={},
    version="1.0.0",
    pinned_impl="test-only probe that leaves a defined output undefined",
    min_history=3,
    category="statistics",
    required_inputs=(),
    _vectorized=lambda candles: [{"upper": math.nan, "lower": candle.close} for candle in candles],
    _state_factory=_NanProbeState,
)


def _probe_registry() -> IndicatorRegistry:
    registry = _paired_registry()
    registry.register(_HISTORY_PROBE_SPEC)
    registry.register(_NAN_PROBE_SPEC)
    return registry


def _use_probe_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    registry = _probe_registry()
    monkeypatch.setattr(engine_module, "DEFAULT_REGISTRY", registry)
    monkeypatch.setattr(evidence_sink_module, "DEFAULT_REGISTRY", registry)


def _probe_hours(
    count: int,
    *,
    close: Callable[[int], float] = lambda index: 100.0 + index,
    symbol: str = "BTCUSDT",
    skip: Sequence[int] = (),
) -> list[Candle]:
    """Return 1h candles whose index 0 opens at 2026-01-01T00:00Z, leaving out ``skip``."""
    return [
        Candle(
            symbol=symbol,
            exchange="binance",
            timeframe="1h",
            open_time=_PROBE_ORIGIN + timedelta(hours=index),
            close_time=_PROBE_ORIGIN + timedelta(hours=index + 1),
            open=close(index),
            high=close(index) + 1.0,
            low=close(index) - 1.0,
            close=close(index),
            volume=100.0,
            quote_volume=None,
            trade_count=None,
        )
        for index in range(count)
        if index not in skip
    ]


def _probe_four_hours(
    count: int,
    *,
    close: Callable[[int], float] = lambda index: 200.0 + index,
) -> list[Candle]:
    return [
        Candle(
            symbol="BTCUSDT",
            exchange="binance",
            timeframe="4h",
            open_time=_PROBE_ORIGIN + timedelta(hours=4 * index),
            close_time=_PROBE_ORIGIN + timedelta(hours=4 * index + 4),
            open=close(index),
            high=close(index) + 1.0,
            low=close(index) - 1.0,
            close=close(index),
            volume=400.0,
            quote_volume=None,
            trade_count=None,
        )
        for index in range(count)
    ]


class _ProbeFeed(_Feed):
    """Serve 1h candles, optional 4h candles, and an optional 1h reference symbol."""

    def __init__(
        self,
        execution: list[Candle],
        *,
        upper: list[Candle] | None = None,
        reference: list[Candle] | None = None,
    ) -> None:
        super().__init__(execution)
        self._upper = [] if upper is None else upper
        self._reference = [] if reference is None else reference
        self._reference_minutes = _minute_candles(self._reference)

    def candles(self, symbol: str, tf: str, up_to: datetime) -> list[Candle]:
        if symbol == "ETHUSDT":
            assert tf == "1h"
            self.candle_calls += 1
            return [candle for candle in self._reference if candle.close_time <= up_to]
        if tf == "4h":
            assert symbol == "BTCUSDT"
            self.candle_calls += 1
            return [candle for candle in self._upper if candle.close_time <= up_to]
        return super().candles(symbol, tf, up_to)

    def source_candles(
        self,
        symbol: str,
        range_start: datetime,
        range_end: datetime,
    ) -> tuple[Candle, ...]:
        if symbol == "ETHUSDT":
            return tuple(
                candle
                for candle in self._reference_minutes
                if range_start <= candle.open_time and candle.close_time <= range_end
            )
        return super().source_candles(symbol, range_start, range_end)


class _WindowProbeStrategy(_HoldStrategy):
    """Declare ``DECLARATIONS``, record every input it receives, and stay silent."""

    DECLARATIONS: ClassVar[list[dict[str, object]]] = []
    MIN_HISTORY: ClassVar[int] = 1
    observed: ClassVar[list[dict[str, object]]] = []

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = _Strategy.get_metadata()
        metadata.required_indicators = [dict(item) for item in cls.DECLARATIONS]
        metadata.min_history = cls.MIN_HISTORY
        return metadata

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> DecisionIntent | TradingSignal | None:
        type(self).observed.append({**market_data, "position": current_position})
        return self.decide(market_data, current_position)

    def decide(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> DecisionIntent | TradingSignal | None:
        del market_data, current_position
        return None


class _ManualWindowProbeStrategy(_WindowProbeStrategy):
    """Attach manual money management and answer every bar with a complete DecisionIntent."""

    ENTER_AT: ClassVar[datetime | None] = None

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.decision_contract = StrategyDecisionContract.DECISION_INTENT
        metadata.money_management = MoneyManagementSupport(
            supported=("manual",),
            default="manual",
            supports_external_stop=True,
            supports_external_take_profit=True,
        )
        return metadata

    def decide(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> DecisionIntent | TradingSignal | None:
        candle = market_data["candle"]
        assert isinstance(candle, Candle)
        enter = current_position is None and candle.close_time == type(self).ENTER_AT
        return DecisionIntent(
            action=DecisionAction.ENTER_LONG if enter else DecisionAction.HOLD,
            symbol=candle.symbol,
            timestamp=candle.close_time,
            reference_price=float(candle.close),
            confidence=1.0,
            reason="probe-entry" if enter else "probe-hold",
            metadata={},
        )


def _window_strategy(
    declarations: list[dict[str, object]],
    *,
    min_history: int = 1,
    base: type[_WindowProbeStrategy] = _WindowProbeStrategy,
    **attributes: object,
) -> type[_WindowProbeStrategy]:
    """Return a fresh test-only strategy class with its own record of inputs."""
    return cast(
        type[_WindowProbeStrategy],
        type(
            base.__name__,
            (base,),
            {
                "__module__": __name__,
                "DECLARATIONS": declarations,
                "MIN_HISTORY": min_history,
                "observed": [],
                **attributes,
            },
        ),
    )


def _probe_run(
    root: Path,
    adaptee: type[_WindowProbeStrategy],
    candles: list[Candle],
    *,
    start_index: int,
    last_index: int,
    feed: DataFeed | None = None,
    policies: Mapping[str, type[MoneyManagementBase]] | None = None,
    sink: BacktestEvidenceSink | None = None,
    **update: object,
) -> RunResult:
    """Run ``adaptee`` deciding the 1h bars from ``start_index`` to ``last_index``."""
    config = _config(run_name="probe").model_copy(
        update={
            "strategy_id": "hold-fixture",
            "start": _PROBE_ORIGIN + timedelta(hours=start_index),
            "end": _PROBE_ORIGIN + timedelta(hours=last_index + 1),
            **update,
        }
    )
    return _fixture_engine(
        root,
        adaptee,
        _ProbeFeed(candles) if feed is None else feed,
        candles,
        policies=policies,
        sink=sink,
    ).run(config)


def _probe_window(item: Mapping[str, object], key: str = _PROBE) -> list[tuple[float, float]]:
    indicators = item["indicators"]
    assert isinstance(indicators, Mapping)
    window = indicators[key]
    assert isinstance(window, tuple)
    return [(float(element["close"]), float(element["seen"])) for element in window]


def _closes_and_seen(closes: Sequence[float], seen: Sequence[float]) -> list[tuple[float, float]]:
    return [(float(close), float(count)) for close, count in zip(closes, seen, strict=True)]


def _evidence_rows(result: RunResult, sql: str) -> list[tuple[object, ...]]:
    with sqlite3.connect(result.evidence_path) as connection:
        return [tuple(row) for row in connection.execute(sql).fetchall()]


def _run_local(result: RunResult, column: str) -> object:
    return _evidence_rows(result, f"SELECT {column} FROM BACKTEST_RUN_LOCAL")[0][0]


_PROBE_DECLARATION: dict[str, object] = {"name": "HISTORY_PROBE", "params": {}}


def test_a_depth_one_declaration_keeps_the_undeclared_evidence_hash(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _use_probe_registry(monkeypatch)
    candles = _probe_hours(16)
    sinks: list[BacktestEvidenceSink] = []
    results: list[RunResult] = []
    for name, declaration in (
        ("undeclared", _PROBE_DECLARATION),
        ("depth-one", {**_PROBE_DECLARATION, "history_depth": 1}),
    ):
        sink = BacktestEvidenceSink(tmp_path / name)
        sinks.append(sink)
        results.append(
            _probe_run(
                tmp_path / name,
                _window_strategy([declaration, {"name": "EMA", "params": {"period": 9}}]),
                candles,
                start_index=10,
                last_index=14,
                sink=sink,
            )
        )
    assert sinks[0].normalized_bytes() == sinks[1].normalized_bytes()
    assert results[0].evidence_hash == results[1].evidence_hash
    assert all(result.integrity_status == "passed" for result in results)


def test_a_declared_history_depth_passes_earlier_values_aligned_with_candles(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _use_probe_registry(monkeypatch)
    declared = [{**_PROBE_DECLARATION, "history_depth": 4}]

    def run(name: str, candles: list[Candle]) -> list[dict[str, object]]:
        strategy = _window_strategy(declared)
        result = _probe_run(tmp_path / name, strategy, candles, start_index=10, last_index=12)
        assert result.integrity_status == "passed"
        return list(strategy.observed)

    observed = run("base", _probe_hours(14))
    assert [_probe_window(item) for item in observed] == [
        _closes_and_seen((107, 108, 109, 110), (4, 5, 6, 7)),
        _closes_and_seen((108, 109, 110, 111), (5, 6, 7, 8)),
        _closes_and_seen((109, 110, 111, 112), (6, 7, 8, 9)),
    ]
    for earlier, later in zip(observed, observed[1:], strict=False):
        earlier_window = cast(Mapping[str, tuple[object, ...]], earlier["indicators"])[_PROBE]
        later_window = cast(Mapping[str, tuple[object, ...]], later["indicators"])[_PROBE]
        assert later_window[:-1] == earlier_window[1:]
    for item in observed:
        candles = cast(list[Candle], item["candles"])
        assert [close for close, _ in _probe_window(item)] == [
            candle.close for candle in candles[-4:]
        ]

    changed_preload = run(
        "changed-preload", _probe_hours(14, close=lambda i: 100.0 + i + (50 if i == 9 else 0))
    )
    for base, changed in zip(observed, changed_preload, strict=True):
        base_window, changed_window = _probe_window(base), _probe_window(changed)
        differing = [
            index
            for index, (left, right) in enumerate(zip(base_window, changed_window, strict=True))
            if left != right
        ]
        holds_bar_nine = [index for index, (close, _) in enumerate(base_window) if close == 109]
        assert differing == holds_bar_nine
        assert all(changed_window[index][0] == 159 for index in differing)

    changed_tail = run(
        "changed-tail", _probe_hours(14, close=lambda i: 100.0 + i + (50 if i == 12 else 0))
    )
    assert [_probe_window(item) for item in changed_tail[:2]] == [
        _probe_window(item) for item in observed[:2]
    ]
    assert _probe_window(changed_tail[2])[-1] == (162.0, 9.0)


def test_a_strategy_warmup_larger_than_the_window_keeps_the_window_full(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _use_probe_registry(monkeypatch)
    strategy = _window_strategy([{**_PROBE_DECLARATION, "history_depth": 4}], min_history=20)
    result = _probe_run(tmp_path, strategy, _probe_hours(28), start_index=25, last_index=26)
    assert _run_local(result, "warmup_candles") == 20
    assert _probe_window(strategy.observed[0]) == _closes_and_seen(
        (122, 123, 124, 125), (18, 19, 20, 21)
    )


class _LongerManualPolicy(ManualMoneyManagement):
    """Manual money management asking for 30 bars of its ATR instead of 14."""

    def required_indicators(self) -> tuple[PolicyIndicatorRequirement, ...]:
        return (
            PolicyIndicatorRequirement(
                name="ATR",
                params={"period": 14},
                timeframe="strategy",
                min_history=30,
            ),
        )


def _longer_manual_policies() -> Mapping[str, type[MoneyManagementBase]]:
    return {**registered_money_management(), "manual": _LongerManualPolicy}


def test_a_policy_warmup_larger_than_the_window_keeps_the_window_full(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = Engine.__new__(Engine)
    config = _config().model_copy(update={"timeframe": "5m"})
    engine.config = config

    class _LongerPolicy:
        def required_indicators(self) -> tuple[PolicyIndicatorRequirement, ...]:
            return (
                PolicyIndicatorRequirement(
                    name="ATR",
                    params={"period": 14},
                    timeframe="strategy",
                    min_history=50,
                ),
            )

    atr = DEFAULT_REGISTRY.get("ATR", {"period": 14})
    ema = DEFAULT_REGISTRY.get("EMA", {"period": 55})
    assert (atr.min_history, ema.min_history) == (14, 55)
    engine._money_management = cast(MoneyManagementBase, _LongerPolicy())
    engine._indicator_specs = [
        ResolvedSeriesSpec(atr, "5m", 4),
        ResolvedSeriesSpec(ema, "4h", 3),
    ]
    assert Engine._warmups_by_stream(engine, strategy_min_history=1) == {
        (config.symbol, "5m"): 50,
        (config.symbol, "4h"): 57,
    }
    engine._indicator_specs = [
        ResolvedSeriesSpec(atr, "5m", 40),
        ResolvedSeriesSpec(ema, "4h", 3),
    ]
    assert Engine._warmups_by_stream(engine, strategy_min_history=1) == {
        (config.symbol, "5m"): 53,
        (config.symbol, "4h"): 57,
    }

    _use_probe_registry(monkeypatch)
    strategy = _window_strategy(
        [{**_PROBE_DECLARATION, "history_depth": 4}], base=_ManualWindowProbeStrategy
    )
    result = _probe_run(
        tmp_path,
        strategy,
        _probe_hours(38),
        start_index=35,
        last_index=36,
        policies=_longer_manual_policies(),
    )
    assert _run_local(result, "warmup_candles") == 30
    assert _probe_window(strategy.observed[0]) == _closes_and_seen(
        (132, 133, 134, 135), (28, 29, 30, 31)
    )


def test_history_depth_extends_the_warmup_of_its_stream(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _use_probe_registry(monkeypatch)
    strategy = _window_strategy([{**_PROBE_DECLARATION, "history_depth": 4}])
    result = _probe_run(tmp_path / "enough", strategy, _probe_hours(9), start_index=6, last_index=7)
    assert _run_local(result, "warmup_candles") == 6
    with pytest.raises(
        ValueError, match="insufficient warm-up history: BTCUSDT 1h requires 6, got 5"
    ):
        _probe_run(tmp_path / "short", strategy, _probe_hours(9), start_index=5, last_index=6)

    upper = _window_strategy([{**_PROBE_DECLARATION, "timeframe": "4h", "history_depth": 3}])
    # Starting at 20:00 leaves five closed 4h bars (00:00 to 20:00) before the run.
    candles = _probe_hours(24)
    _probe_run(
        tmp_path / "upper-enough",
        upper,
        candles,
        start_index=20,
        last_index=21,
        feed=_ProbeFeed(candles, upper=_probe_four_hours(6)),
    )
    with pytest.raises(
        ValueError, match="insufficient warm-up history: BTCUSDT 4h requires 5, got 4"
    ):
        _probe_run(
            tmp_path / "upper-short",
            upper,
            candles,
            start_index=19,
            last_index=21,
            feed=_ProbeFeed(candles, upper=_probe_four_hours(6)),
        )


class _BoundedProbeFeed(_ProbeFeed):
    """Hold back all but the last three closed bars before the run while a bound is set."""

    def __init__(self, execution: list[Candle], run_start: datetime) -> None:
        super().__init__(execution)
        self.floors: list[datetime | None] = []
        self._floor: datetime | None = None
        self._run_start = run_start

    def limit_history(self, floor: datetime | None) -> None:
        self.floors.append(floor)
        self._floor = floor

    def candles(self, symbol: str, tf: str, up_to: datetime) -> list[Candle]:
        history = super().candles(symbol, tf, up_to)
        if self._floor is None or tf != "1h":
            return history
        before = [candle for candle in history if candle.close_time <= self._run_start]
        return before[-3:] + [candle for candle in history if candle.close_time > self._run_start]


def test_a_history_depth_widens_the_bounded_read_and_its_retry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _use_probe_registry(monkeypatch)
    strategy = _window_strategy([{**_PROBE_DECLARATION, "history_depth": 4}])
    candles = _probe_hours(14)
    start = _PROBE_ORIGIN + timedelta(hours=10)
    feed = _BoundedProbeFeed(candles, start)
    _probe_run(tmp_path / "retry", strategy, candles, start_index=10, last_index=11, feed=feed)
    # R = W + D - 1 = 6 hourly bars, widened by the Engine's span factor of four.
    assert feed.floors == [start - timedelta(hours=6 * 4), None]
    assert _probe_window(strategy.observed[0]) == _closes_and_seen(
        (107, 108, 109, 110), (4, 5, 6, 7)
    )

    short = _BoundedProbeFeed(candles, _PROBE_ORIGIN + timedelta(hours=5))
    with pytest.raises(
        ValueError, match="insufficient warm-up history: BTCUSDT 1h requires 6, got 5"
    ):
        _probe_run(tmp_path / "short", strategy, candles, start_index=5, last_index=6, feed=short)
    assert short.floors == [_PROBE_ORIGIN + timedelta(hours=5) - timedelta(hours=24), None]


def _execution_entries(result: RunResult) -> list[dict[str, object]]:
    """Return the run's resolved execution-timeframe series without policy ``1d`` entries."""
    entries = json.loads(str(_run_local(result, "resolved_indicators_json")))
    return [entry for entry in entries if entry["timeframe"] == "1h"]


def _entry_names(result: RunResult) -> list[tuple[str, dict[str, object], int]]:
    return [
        (
            str(entry["name"]),
            dict(cast(Mapping[str, object], entry["params"])),
            int(cast(int, entry.get("history_depth", 1))),
        )
        for entry in _execution_entries(result)
    ]


def _seed_length_from_evidence(result: RunResult, depth: int) -> int:
    return int(cast(int, _run_local(result, "warmup_candles"))) - (depth - 1)


def test_a_window_differs_from_signal_generation_when_a_parity_condition_breaks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pin the windows of runs that keep Definition P and of runs that break one condition.

    The signal tests start sessions at the same bars and expect the same windows as the
    two runs that keep it. Every other run here is a documented limit, not a refusal.
    """
    _use_probe_registry(monkeypatch)
    declared: list[dict[str, object]] = [{**_PROBE_DECLARATION, "history_depth": 4}]
    candles = _probe_hours(40)
    probe: tuple[str, dict[str, object], int] = ("HISTORY_PROBE", {}, 4)
    atr: tuple[str, dict[str, object], int] = ("ATR", {"period": 14}, 1)
    seed_lengths: list[int] = []

    def run(
        name: str,
        *,
        manual: bool,
        start_index: int,
        last_index: int,
        policies: Mapping[str, type[MoneyManagementBase]] | None = None,
        explicit: list[dict[str, object]] | None = None,
    ) -> tuple[RunResult, list[dict[str, object]]]:
        strategy = _window_strategy(
            declared, base=_ManualWindowProbeStrategy if manual else _WindowProbeStrategy
        )
        if explicit is None:
            result = _probe_run(
                tmp_path / name,
                strategy,
                candles,
                start_index=start_index,
                last_index=last_index,
                policies=policies,
            )
        else:
            result = _probe_run(
                tmp_path / name,
                strategy,
                candles,
                start_index=start_index,
                last_index=last_index,
                policies=policies,
                indicator_mode="explicit",
                explicit_indicators=explicit,
            )
        first_seen = _probe_window(strategy.observed[0])[0][1]
        seed_lengths.append(int(first_seen) - 1)
        assert int(first_seen) - 1 == _seed_length_from_evidence(result, 4)
        return result, list(strategy.observed)

    keeps, observed = run("keeps", manual=False, start_index=25, last_index=25)
    assert _entry_names(keeps) == [probe]
    assert _run_local(keeps, "warmup_candles") == 6
    assert _run_local(keeps, "period_start") == epoch_milliseconds(
        _PROBE_ORIGIN + timedelta(hours=25)
    )
    assert _probe_window(observed[0]) == _closes_and_seen((122, 123, 124, 125), (4, 5, 6, 7))

    manual, observed = run("manual", manual=True, start_index=35, last_index=36)
    assert sorted(_entry_names(manual)) == sorted([probe, atr])
    assert _run_local(manual, "warmup_candles") == 14
    manual_windows = [_probe_window(item) for item in observed]
    assert manual_windows == [
        _closes_and_seen((132, 133, 134, 135), (12, 13, 14, 15)),
        _closes_and_seen((133, 134, 135, 136), (13, 14, 15, 16)),
    ]

    ema_21: dict[str, object] = {"name": "EMA", "params": {"period": 21}}
    probe_item: dict[str, object] = {"name": "HISTORY_PROBE", "params": {}}
    atr_item: dict[str, object] = {"name": "ATR", "params": {"period": 14}}
    ema_9: dict[str, object] = {"name": "EMA", "params": {"period": 9}}
    adds, observed = run(
        "adds-no-policy",
        manual=False,
        start_index=25,
        last_index=25,
        explicit=[probe_item, ema_21],
    )
    assert sorted(_entry_names(adds)) == sorted([probe, ("EMA", {"period": 21}, 1)])
    assert _run_local(adds, "warmup_candles") == 21
    assert _probe_window(observed[0]) == _closes_and_seen((122, 123, 124, 125), (19, 20, 21, 22))

    adds_manual, observed = run(
        "adds-manual",
        manual=True,
        start_index=35,
        last_index=35,
        explicit=[probe_item, atr_item, ema_21],
    )
    assert sorted(_entry_names(adds_manual)) == sorted([probe, atr, ("EMA", {"period": 21}, 1)])
    assert _run_local(adds_manual, "warmup_candles") == 21
    assert _probe_window(observed[0]) == _closes_and_seen((132, 133, 134, 135), (19, 20, 21, 22))

    same_manual, observed = run(
        "explicit-same",
        manual=True,
        start_index=35,
        last_index=36,
        explicit=[probe_item, atr_item],
    )
    assert _run_local(same_manual, "resolved_indicators_json") == _run_local(
        manual, "resolved_indicators_json"
    )
    assert _run_local(same_manual, "warmup_candles") == 14
    assert [_probe_window(item) for item in observed] == manual_windows

    adds_short, observed = run(
        "adds-short",
        manual=True,
        start_index=35,
        last_index=35,
        explicit=[probe_item, atr_item, ema_9],
    )
    assert sorted(_entry_names(adds_short)) == sorted([probe, atr, ("EMA", {"period": 9}, 1)])
    assert _run_local(adds_short, "warmup_candles") == 14
    assert _probe_window(observed[0]) == manual_windows[0]

    longer, observed = run(
        "longer-policy",
        manual=True,
        start_index=35,
        last_index=35,
        policies=_longer_manual_policies(),
    )
    assert _run_local(longer, "resolved_indicators_json") == _run_local(
        manual, "resolved_indicators_json"
    )
    assert _run_local(longer, "warmup_candles") == 30
    assert _probe_window(observed[0]) == _closes_and_seen((132, 133, 134, 135), (28, 29, 30, 31))

    earlier, observed = run("earlier-start", manual=False, start_index=20, last_index=25)
    assert _run_local(earlier, "warmup_candles") == 6
    assert _run_local(earlier, "period_start") == epoch_milliseconds(
        _PROBE_ORIGIN + timedelta(hours=20)
    )
    assert _probe_window(observed[5]) == _closes_and_seen((122, 123, 124, 125), (9, 10, 11, 12))
    assert seed_lengths == [3, 11, 18, 18, 11, 11, 27, 3]


def test_a_declared_depth_reseeds_the_other_series_of_its_stream(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _use_probe_registry(monkeypatch)

    def close(index: int) -> float:
        return 100.0 + index + 5.0 * (index % 3)

    candles = _probe_hours(30, close=close)
    reference = _probe_hours(30, close=lambda index: 300.0 + index, symbol="ETHUSDT")
    ema_key = "ema:period=9@1h"
    ema_values: list[float] = []
    for depth, warmup in ((1, 9), (10, 12)):
        strategy = _window_strategy(
            [
                {**_PROBE_DECLARATION, "history_depth": depth},
                {"name": "EMA", "params": {"period": 9}},
                {"name": "PAIRED_PROBE", "params": {}},
            ]
        )
        result = _probe_run(
            tmp_path / f"depth-{depth}",
            strategy,
            candles,
            start_index=25,
            last_index=26,
            feed=_ProbeFeed(candles, reference=reference),
            reference_symbol="ETHUSDT",
        )
        assert _run_local(result, "warmup_candles") == warmup
        indicators = cast(Mapping[str, object], strategy.observed[0]["indicators"])
        value = indicators[ema_key]
        assert isinstance(value, float)
        fresh = DEFAULT_REGISTRY.get("EMA", {"period": 9}).make_state()
        fresh.seed(candles[25 - warmup : 25])
        assert value == fresh.update(candles[25])
        ema_values.append(value)
        paired = indicators["paired_probe@1h"]
        assert isinstance(paired, Mapping)
        assert paired["samples"] == 3.0
    assert ema_values[0] != ema_values[1]


def _upper_window_run(
    root: Path,
    *,
    changed_upper: bool = False,
) -> tuple[RunResult, list[dict[str, object]], list[Candle]]:
    candles = _probe_hours(30)
    upper = _probe_four_hours(
        8, close=lambda index: 200.0 + index + (80.0 if changed_upper and index == 6 else 0.0)
    )
    strategy = _window_strategy([{**_PROBE_DECLARATION, "timeframe": "4h", "history_depth": 3}])
    result = _probe_run(
        root,
        strategy,
        candles,
        start_index=24,
        last_index=28,
        feed=_ProbeFeed(candles, upper=upper),
    )
    return result, list(strategy.observed), upper


def test_a_longer_timeframe_history_holds_only_closed_bars(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _use_probe_registry(monkeypatch)
    result, observed, upper = _upper_window_run(tmp_path / "base")
    windows = [_probe_window(item, _PROBE_4H) for item in observed]
    before = _closes_and_seen((203, 204, 205), (3, 4, 5))
    after = _closes_and_seen((204, 205, 206), (4, 5, 6))
    # Decisions close at 01:00 to 05:00 on 2 January; the 4h bar index 6 closes at 04:00.
    assert windows == [before, before, before, after, after]
    for item, window in zip(observed, windows, strict=True):
        decided = cast(Candle, item["candle"]).close_time
        closed = [candle for candle in upper if candle.close_time <= decided]
        assert [close for close, _ in window] == [candle.close for candle in closed[-3:]]
    deciding_rows = _evidence_rows(
        result,
        f"""
        SELECT s.candle_close_time, s.feature_ts
        FROM INDICATOR_SNAPSHOT AS s
        WHERE s.indicator_key = '{_PROBE_4H}' AND s.is_warmup = 0
        ORDER BY s.snapshot_seq
        """,
    )
    for (source_close, _), item in zip(deciding_rows, observed, strict=True):
        assert int(cast(int, source_close)) <= epoch_milliseconds(
            cast(Candle, item["candle"]).close_time
        )

    _, changed, _ = _upper_window_run(tmp_path / "changed", changed_upper=True)
    changed_windows = [_probe_window(item, _PROBE_4H) for item in changed]
    assert changed_windows[:3] == windows[:3]
    for base_window, changed_window in zip(windows[3:], changed_windows[3:], strict=True):
        assert changed_window[:-1] == base_window[:-1]
        assert changed_window[-1] == (286.0, 6.0)


def test_an_earlier_value_is_the_value_its_bar_produced(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each element keeps the ``seen`` count its own bar produced; nothing is reseeded."""
    _use_probe_registry(monkeypatch)
    strategy = _window_strategy([{**_PROBE_DECLARATION, "history_depth": 4}])
    _probe_run(tmp_path / "hourly", strategy, _probe_hours(16), start_index=10, last_index=14)
    # Bar index i is the (i - 3)-th bar the hourly state saw: seeded with bars 4 to 6.
    for item in strategy.observed:
        assert all(seen == close - 103 for close, seen in _probe_window(item))
    assert [_probe_window(item)[0][1] for item in strategy.observed] == [4, 5, 6, 7, 8]

    _, observed, _ = _upper_window_run(tmp_path / "upper")
    # 4h bar index j is the j-th bar the 4h state saw: seeded with 4h bars 1 and 2.
    for item in observed:
        assert all(seen == close - 200 for close, seen in _probe_window(item, _PROBE_4H))


def test_an_execution_gap_keeps_the_window_aligned_with_candles(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _use_probe_registry(monkeypatch)
    strategy = _window_strategy([{**_PROBE_DECLARATION, "history_depth": 3}])
    candles = _probe_hours(16, skip=(12,))
    _probe_run(tmp_path, strategy, candles, start_index=10, last_index=14)
    decided = [cast(Candle, item["candle"]).open_time.hour for item in strategy.observed]
    assert decided == [10, 11, 13, 14]
    after_gap = strategy.observed[2]
    assert _probe_window(after_gap) == _closes_and_seen((110, 111, 113), (6, 7, 8))
    assert [close for close, _ in _probe_window(after_gap)] == [
        candle.close for candle in cast(list[Candle], after_gap["candles"])[-3:]
    ]


def _reuse_one_dictionary(self: _HistoryProbeState, candle: Candle) -> dict[str, float]:
    """Update like the probe but write into, and return, one dictionary per state."""
    self.seen += 1
    self.last.update({"close": candle.close, "seen": float(self.seen)})
    return self.last


def _snapshot_rows(result: RunResult) -> list[tuple[object, ...]]:
    return _evidence_rows(
        result,
        """
        SELECT indicator_key, candle_close_time, is_warmup, value, value_json
        FROM INDICATOR_SNAPSHOT
        ORDER BY snapshot_seq
        """,
    )


@pytest.mark.parametrize("scenario", ["preload", "execution-gap", "crowded-upper"])
def test_a_state_that_reuses_its_dictionary_cannot_change_earlier_window_values(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    scenario: str,
) -> None:
    """A window and its Evidence keep each bar's value even when the state reuses one dict."""
    _use_probe_registry(monkeypatch)

    def run(root: Path) -> tuple[RunResult, list[list[tuple[float, float]]]]:
        if scenario == "crowded-upper":
            result, observed = _crowded_upper_run(root)
            return result, [_probe_window(item, _PROBE_4H) for item in observed]
        strategy = _window_strategy([{**_PROBE_DECLARATION, "history_depth": 4}])
        skip = (12,) if scenario == "execution-gap" else ()
        candles = _probe_hours(16, skip=skip)
        result = _probe_run(root, strategy, candles, start_index=10, last_index=14)
        return result, [_probe_window(item) for item in strategy.observed]

    fresh_result, fresh_windows = run(tmp_path / "fresh")
    with monkeypatch.context() as patch:
        patch.setattr(_HistoryProbeState, "update", _reuse_one_dictionary)
        reused_result, reused_windows = run(tmp_path / "reused")
    assert reused_windows == fresh_windows
    assert all(len(set(window)) == len(window) for window in reused_windows)
    assert _snapshot_rows(reused_result) == _snapshot_rows(fresh_result)


class _TypeNamingStrategy(_WindowProbeStrategy):
    """Enter at the first decision and name, in the signal's reason, the 4h value's type."""

    def decide(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> DecisionIntent | TradingSignal | None:
        candle = market_data["candle"]
        assert isinstance(candle, Candle)
        if current_position is not None:
            return None
        value = cast(Mapping[str, object], market_data["indicators"])[_PROBE_4H]
        return TradingSignal(
            symbol=candle.symbol,
            timestamp=candle.close_time,
            confidence=0.8,
            price=candle.close,
            stop_loss=candle.close - 50.0,
            take_profit=candle.close + 50.0,
            market_type=MarketType.FUTURES,
            leverage=1,
            reason=f"probe-entry-{type(value).__name__}",
            metadata={},
        )


def test_a_series_without_a_window_passes_the_very_object_its_state_returned(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An undeclared or depth-1 series on another timeframe keeps main's object rule.

    The state returns a new ``OrderedDict`` per update, which a ``SeriesState`` may. Every
    decision must receive that very object, including the decisions that read the value
    the preload produced, and Evidence must record the same decisions either way.
    """
    _use_probe_registry(monkeypatch)
    returned: list[OrderedDict[str, float]] = []

    def ordered_update(self: _HistoryProbeState, candle: Candle) -> OrderedDict[str, float]:
        self.seen += 1
        value = OrderedDict(close=candle.close, seen=float(self.seen))
        returned.append(value)
        return value

    monkeypatch.setattr(_HistoryProbeState, "update", ordered_update)
    candles = _probe_hours(28)
    sinks: list[BacktestEvidenceSink] = []
    for name, declaration in (
        ("undeclared", {**_PROBE_DECLARATION, "timeframe": "4h"}),
        ("depth-one", {**_PROBE_DECLARATION, "timeframe": "4h", "history_depth": 1}),
    ):
        returned.clear()
        sink = BacktestEvidenceSink(tmp_path / name)
        sinks.append(sink)
        strategy = _window_strategy([declaration], base=_TypeNamingStrategy)
        result = _probe_run(
            tmp_path / name,
            strategy,
            candles,
            start_index=20,
            last_index=26,
            feed=_ProbeFeed(candles, upper=_probe_four_hours(7)),
            sink=sink,
        )
        received = [
            cast(Mapping[str, object], item["indicators"])[_PROBE_4H] for item in strategy.observed
        ]
        # Decisions closing at 21 to 23 read the preload's update of the 4h bar closing at
        # 20; decisions closing at 24 to 27 read the update of the 4h bar closing at 24.
        assert len(returned) == 2 and len(received) == 7
        assert all(value is returned[0] for value in received[:3]), name
        assert all(value is returned[1] for value in received[3:]), name
        reasons = _evidence_rows(result, "SELECT reason FROM SIGNAL ORDER BY signal_id")
        assert reasons == [("probe-entry-OrderedDict",)], name
        assert result.integrity_status == "passed"
    assert sinks[0].normalized_bytes() == sinks[1].normalized_bytes()


def _crowded_upper_run(root: Path) -> tuple[RunResult, list[dict[str, object]]]:
    """Run a 4h window of depth 2 across an execution gap in which three 4h bars close."""
    candles = _probe_hours(36, skip=range(21, 33))
    strategy = _window_strategy([{**_PROBE_DECLARATION, "timeframe": "4h", "history_depth": 2}])
    result = _probe_run(
        root,
        strategy,
        candles,
        start_index=20,
        last_index=34,
        feed=_ProbeFeed(candles, upper=_probe_four_hours(9)),
    )
    return result, list(strategy.observed)


def test_more_upper_bars_than_the_depth_close_inside_one_decision(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _use_probe_registry(monkeypatch)
    result, observed = _crowded_upper_run(tmp_path)
    assert [cast(Candle, item["candle"]).open_time.hour for item in observed] == [20, 9, 10]
    assert _probe_window(observed[0], _PROBE_4H) == _closes_and_seen((203, 204), (3, 4))
    assert _probe_window(observed[1], _PROBE_4H) == _closes_and_seen((206, 207), (6, 7))

    def hour(offset: int) -> int:
        return epoch_milliseconds(_PROBE_ORIGIN + timedelta(hours=offset))

    rows = _evidence_rows(
        result,
        f"""
        SELECT candle_close_time, is_warmup, value_json
        FROM INDICATOR_SNAPSHOT
        WHERE indicator_key = '{_PROBE_4H}'
        ORDER BY snapshot_seq
        """,
    )
    assert [(row[0], row[1]) for row in rows] == [
        (hour(16), 1),
        (hour(20), 1),
        (hour(20), 0),
        (hour(24), 1),
        (hour(28), 1),
        (hour(32), 0),
        (hour(32), 0),
    ]
    assert json.loads(str(rows[3][2])) == {"close": 205.0, "seen": 5.0}


_EMA_9 = "ema:period=9@1h"
_BANDS = "bollinger_bands:multiplier=2,period=20@1h"
_ENGULFING = "pat_engulfing@1h"
_RSI_14 = "rsi:period=14@1h"


class _MutatingWindowProbeStrategy(_WindowProbeStrategy):
    """Keep a copy of each input, then overwrite every dictionary element it was passed."""

    received: ClassVar[list[dict[str, object]]] = []

    def decide(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> DecisionIntent | TradingSignal | None:
        indicators = cast(dict[str, object], market_data["indicators"])
        type(self).received.append(copy.deepcopy(indicators))
        for value in indicators.values():
            for element in value if isinstance(value, tuple) else (value,):
                if isinstance(element, dict):
                    for name in element:
                        element[name] = -1.0
        return super().decide(market_data, current_position)


def _several_windows_strategy(*, mutate: bool = False) -> type[_WindowProbeStrategy]:
    return _window_strategy(
        [
            {"name": "EMA", "params": {"period": 9}, "history_depth": 3},
            {
                "name": "Bollinger Bands",
                "params": {"period": 20, "multiplier": 2.0},
                "history_depth": 5,
            },
            {"name": "pat_engulfing", "params": {}, "history_depth": 2},
            {"name": "RSI", "params": {"period": 14}},
        ],
        base=_MutatingWindowProbeStrategy if mutate else _WindowProbeStrategy,
        received=[],
    )


def test_several_windowed_series_of_different_shapes_and_depths(
    tmp_path: Path,
) -> None:
    strategy = _several_windows_strategy()
    candles = _probe_hours(40, close=lambda index: 100.0 + index + 3.0 * (index % 2))
    result = _probe_run(tmp_path, strategy, candles, start_index=30, last_index=32)
    by_name = {
        "EMA": _EMA_9,
        "Bollinger Bands": _BANDS,
        "pat_engulfing": _ENGULFING,
        "RSI": _RSI_14,
    }
    spec_order = [by_name[str(entry["name"])] for entry in _execution_entries(result)]
    assert sorted(spec_order) == sorted(by_name.values())
    for item in strategy.observed:
        indicators = cast(Mapping[str, object], item["indicators"])
        assert list(indicators) == spec_order
        for key, depth in ((_EMA_9, 3), (_BANDS, 5), (_ENGULFING, 2)):
            window = indicators[key]
            assert isinstance(window, tuple) and len(window) == depth
        assert all(
            isinstance(value, float) for value in cast(tuple[object, ...], indicators[_EMA_9])
        )
        assert all(
            isinstance(value, dict) for value in cast(tuple[object, ...], indicators[_BANDS])
        )
        assert isinstance(indicators[_RSI_14], float)
    first, second = (
        cast(Mapping[str, tuple[dict[str, float], ...]], item["indicators"])
        for item in strategy.observed[:2]
    )
    assert second[_BANDS][:-1] == first[_BANDS][1:]
    assert second[_BANDS][0] is not first[_BANDS][1]

    # A strategy that overwrites every dictionary it is passed, during the run, does not
    # change any later window or any Evidence value: its inputs match the clean run's.
    clean = [
        copy.deepcopy(cast(dict[str, object], item["indicators"])) for item in strategy.observed
    ]
    mutating = _several_windows_strategy(mutate=True)
    mutated_result = _probe_run(
        tmp_path / "mutating", mutating, candles, start_index=30, last_index=32
    )
    received = cast(type[_MutatingWindowProbeStrategy], mutating).received
    assert len(received) == 3
    assert received == clean
    assert cast(tuple[dict[str, float], ...], clean[1][_BANDS])[0]["upper"] != -1.0
    assert _snapshot_rows(mutated_result) == _snapshot_rows(result)


class _LegacyWindowStrategy(_WindowProbeStrategy):
    """Return an old TradingSignal entry at the second bar, without money management."""

    def decide(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> DecisionIntent | TradingSignal | None:
        candle = market_data["candle"]
        assert isinstance(candle, Candle)
        if current_position is not None or len(type(self).observed) != 2:
            return None
        return TradingSignal(
            symbol=candle.symbol,
            timestamp=candle.close_time,
            confidence=0.8,
            price=candle.close,
            stop_loss=candle.close - 5.0,
            take_profit=candle.close + 10.0,
            market_type=MarketType.FUTURES,
            leverage=1,
            reason="probe-legacy-entry",
            metadata={},
        )


def test_a_legacy_trading_signal_strategy_receives_its_window(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _use_probe_registry(monkeypatch)
    handled: list[TradingSignal] = []
    original = Engine._handle_signal

    def handle(self: Engine, candle: Candle, signal: TradingSignal) -> None:
        handled.append(signal)
        original(self, candle, signal)

    monkeypatch.setattr(Engine, "_handle_signal", handle)
    strategy = _window_strategy(
        [{**_PROBE_DECLARATION, "history_depth": 3}], base=_LegacyWindowStrategy
    )
    _probe_run(tmp_path, strategy, _probe_hours(16), start_index=10, last_index=13)
    assert all(len(_probe_window(item)) == 3 for item in strategy.observed)
    assert [signal.reason for signal in handled] == ["probe-legacy-entry"]


def test_a_policy_reads_the_deciding_value_of_a_series_the_strategy_reads_as_a_window(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    managed: list[DecisionIntent] = []
    original = Engine._managed_signal

    def managed_signal(self: Engine, candle: Candle, decision: DecisionIntent) -> TradingSignal:
        managed.append(decision)
        return original(self, candle, decision)

    monkeypatch.setattr(Engine, "_managed_signal", managed_signal)
    atr = "atr:period=14@1h"
    candles = _probe_hours(40, close=lambda index: 100.0 + index + 2.0 * (index % 3))
    strategy = _window_strategy(
        [{"name": "ATR", "params": {"period": 14}, "history_depth": 3}],
        base=_ManualWindowProbeStrategy,
        ENTER_AT=_PROBE_ORIGIN + timedelta(hours=31),
    )
    result = _probe_run(tmp_path, strategy, candles, start_index=28, last_index=34)
    assert _entry_names(result) == [("ATR", {"period": 14}, 3)]
    assert [decision.action for decision in managed] == [DecisionAction.ENTER_LONG]
    entry_item = next(
        item
        for item in strategy.observed
        if cast(Candle, item["candle"]).close_time == _PROBE_ORIGIN + timedelta(hours=31)
    )
    window = cast(Mapping[str, tuple[float, ...]], entry_item["indicators"])[atr]
    assert len(window) == 3
    metadata_json = _evidence_rows(
        result, "SELECT metadata_json FROM SIGNAL WHERE derived_intent = 'enter'"
    )[0][0]
    volatility = json.loads(str(metadata_json))["money_management"]["volatility"]
    assert volatility == window[-1]
    features = _evidence_rows(
        result, "SELECT features_json FROM TRADE_FEATURE_SNAPSHOT WHERE phase = 'entry'"
    )
    assert features
    assert json.loads(str(features[0][0]))[atr] == window[-1]


def test_a_run_timeframe_series_without_a_window_passes_the_very_object_its_state_returned(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An undeclared or depth-1 series on the run timeframe keeps main's object rule.

    The state returns a new ``OrderedDict`` per update. Each decision must receive the
    very object the state returned for its bar, not a copy and not a plain ``dict``.
    """
    _use_probe_registry(monkeypatch)
    returned: list[OrderedDict[str, float]] = []

    def ordered_update(self: _HistoryProbeState, candle: Candle) -> OrderedDict[str, float]:
        self.seen += 1
        value = OrderedDict(close=candle.close, seen=float(self.seen))
        returned.append(value)
        return value

    monkeypatch.setattr(_HistoryProbeState, "update", ordered_update)
    candles = _probe_hours(16)
    for name, declaration in (
        ("undeclared", _PROBE_DECLARATION),
        ("depth-one", {**_PROBE_DECLARATION, "history_depth": 1}),
    ):
        returned.clear()
        strategy = _window_strategy([declaration])
        result = _probe_run(tmp_path / name, strategy, candles, start_index=10, last_index=14)
        received = [
            cast(Mapping[str, object], item["indicators"])[_PROBE] for item in strategy.observed
        ]
        assert len(received) == 5, name
        assert all(type(value) is OrderedDict for value in received), name
        # The preload only seeds this series, so the five updates are the decisions' bars.
        assert len(returned) == 5, name
        assert all(
            value is state_value for value, state_value in zip(received, returned, strict=True)
        ), name
        assert [cast(Mapping[str, float], value)["close"] for value in received] == [
            candle.close for candle in candles[10:15]
        ], name
        assert result.integrity_status == "passed"


def test_duplicate_declarations_reach_the_strategy_with_the_deepest_window(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The deepest of two declarations of one series wins whichever comes first."""
    _use_probe_registry(monkeypatch)
    for name, depths in (("shallow-first", (2, 4)), ("deep-first", (4, 2))):
        strategy = _window_strategy(
            [{**_PROBE_DECLARATION, "history_depth": depth} for depth in depths]
        )
        result = _probe_run(
            tmp_path / name, strategy, _probe_hours(14), start_index=10, last_index=12
        )
        assert [_probe_window(item) for item in strategy.observed] == [
            _closes_and_seen((107, 108, 109, 110), (4, 5, 6, 7)),
            _closes_and_seen((108, 109, 110, 111), (5, 6, 7, 8)),
            _closes_and_seen((109, 110, 111, 112), (6, 7, 8, 9)),
        ], name
        assert _entry_names(result) == [("HISTORY_PROBE", {}, 4)], name


def test_the_engine_stops_when_a_history_window_is_out_of_step(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _use_probe_registry(monkeypatch)
    original = Engine._update_indicators

    for name, fault, message in (
        ("later-object", "later", "out of step"),
        ("same-bar", "same", "does not follow"),
    ):
        strategy = _window_strategy([{**_PROBE_DECLARATION, "history_depth": 3}])

        def update(self: Engine, candle: Candle, fault: str = fault) -> None:
            original(self, candle)
            if candle.open_time != _PROBE_ORIGIN + timedelta(hours=12):
                return
            windows = self._history_windows
            if fault == "later":
                windows.append(_PROBE, candle.close_time + timedelta(hours=1), {"close": 0.0})
            else:
                current = cast(dict[str, float], self._indicator_values[_PROBE])
                windows.append(_PROBE, candle.close_time, current)

        monkeypatch.setattr(Engine, "_update_indicators", update)
        with pytest.raises(RuntimeError, match=message):
            _probe_run(tmp_path / name, strategy, _probe_hours(16), start_index=10, last_index=14)
        assert len(strategy.observed) == 2


def test_a_series_without_a_finalized_value_stops_the_decision(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _use_probe_registry(monkeypatch)
    original = Engine._update_indicators

    def update(self: Engine, candle: Candle) -> None:
        if candle.open_time == _PROBE_ORIGIN + timedelta(hours=25):
            del self._indicator_source_candles[_PROBE_4H]
        original(self, candle)

    monkeypatch.setattr(Engine, "_update_indicators", update)
    candles = _probe_hours(30)
    strategy = _window_strategy([{**_PROBE_DECLARATION, "timeframe": "4h", "history_depth": 2}])
    with pytest.raises(ValueError, match=f"series {_PROBE_4H} has no finalized value"):
        _probe_run(
            tmp_path,
            strategy,
            candles,
            start_index=24,
            last_index=27,
            feed=_ProbeFeed(candles, upper=_probe_four_hours(8)),
        )
    assert len(strategy.observed) == 1


def test_a_declared_history_depth_is_recorded_in_resolved_indicators(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _use_probe_registry(monkeypatch)
    candles = _probe_hours(30)
    strategy = _window_strategy(
        [
            {**_PROBE_DECLARATION, "history_depth": 4},
            {**_PROBE_DECLARATION, "timeframe": "4h", "history_depth": 3},
            {"name": "EMA", "params": {"period": 9}},
        ]
    )
    result = _probe_run(
        tmp_path,
        strategy,
        candles,
        start_index=24,
        last_index=26,
        feed=_ProbeFeed(candles, upper=_probe_four_hours(8)),
    )
    assert result.integrity_status == "passed"
    entries = sorted(
        json.loads(str(_run_local(result, "resolved_indicators_json"))),
        key=lambda entry: (entry["name"] != "HISTORY_PROBE", entry["timeframe"]),
    )
    assert entries == [
        {
            "name": "HISTORY_PROBE",
            "params": {},
            "timeframe": "1h",
            "version": "1.0.0",
            "history_depth": 4,
        },
        {
            "name": "HISTORY_PROBE",
            "params": {},
            "timeframe": "4h",
            "version": "1.0.0",
            "history_depth": 3,
        },
        {
            "name": "EMA",
            "params": {"period": 9},
            "timeframe": "1h",
            "version": entries[2]["version"],
        },
    ]

    def hour(offset: int) -> int:
        return epoch_milliseconds(_PROBE_ORIGIN + timedelta(hours=offset))

    for key, closes in ((_PROBE, (22, 23, 24)), (_PROBE_4H, (16, 20, 24))):
        rows = _evidence_rows(
            result,
            f"""
            SELECT feature_ts, candle_open_time, candle_close_time
            FROM INDICATOR_SNAPSHOT
            WHERE indicator_key = '{key}' AND is_warmup = 1
            ORDER BY snapshot_seq
            """,
        )
        width = 1 if key == _PROBE else 4
        assert rows == [(hour(close), hour(close - width), hour(close)) for close in closes]
    assert _evidence_rows(
        result,
        "SELECT COUNT(*) FROM INDICATOR_SNAPSHOT WHERE indicator_key = 'ema:period=9@1h'"
        " AND is_warmup = 1",
    ) == [(0,)]
    assert dict(
        cast(
            list[tuple[str, int]],
            _evidence_rows(result, "SELECT indicator_key, min_history FROM INDICATOR_DEFINITION"),
        )
    ) == {_PROBE: 3, _PROBE_4H: 3, "ema:period=9@1h": 9}
    assert _run_local(result, "warmup_candles") == 9


def _decoded_snapshot(value: object, value_json: object) -> object:
    """Read an INDICATOR_SNAPSHOT value: the number, or the JSON with null read as NaN."""
    if value is not None:
        return float(cast(float, value))
    decoded = json.loads(str(value_json))
    assert isinstance(decoded, dict)
    return {name: math.nan if item is None else float(item) for name, item in decoded.items()}


def _same_series_value(left: object, right: object) -> bool:
    """Compare per output: both finite and equal, or both not finite."""
    if isinstance(left, Mapping) and isinstance(right, Mapping):
        return set(left) == set(right) and all(
            _same_series_value(left[name], right[name]) for name in left
        )
    if isinstance(left, float | int) and isinstance(right, float | int):
        if math.isfinite(left) or math.isfinite(right):
            return float(left) == float(right)
        return True
    return False


def _rebuilt_window(path: str, key: str, depth: int, decided: datetime) -> tuple[object, ...]:
    """Rebuild one window from INDICATOR_SNAPSHOT by the design's rule.

    The rows of ``key`` (``is_warmup`` 0 and 1) closed at or before the decision, one per
    source close, in time order; the last ``depth`` of them. Fewer rows fail.
    """
    with sqlite3.connect(path) as connection:
        rows = connection.execute(
            """
            SELECT candle_close_time, value, value_json
            FROM INDICATOR_SNAPSHOT
            WHERE indicator_key = ? AND candle_close_time <= ?
            ORDER BY candle_close_time, snapshot_seq
            """,
            (key, epoch_milliseconds(decided)),
        ).fetchall()
    by_close: dict[int, object] = {}
    for close, value, value_json in rows:
        by_close.setdefault(int(close), _decoded_snapshot(value, value_json))
    values = [by_close[close] for close in sorted(by_close)]
    if len(values) < depth:
        raise AssertionError(f"{key} has {len(values)} rows at {decided}, needs {depth}")
    return tuple(values[-depth:])


def _same_close_same_value_violations(path: str) -> list[tuple[str, int]]:
    with sqlite3.connect(path) as connection:
        rows = connection.execute(
            "SELECT indicator_key, candle_close_time, value, value_json FROM INDICATOR_SNAPSHOT"
        ).fetchall()
    seen: dict[tuple[str, int], tuple[object, object]] = {}
    violations: list[tuple[str, int]] = []
    for key, close, value, value_json in rows:
        previous = seen.setdefault((str(key), int(close)), (value, value_json))
        if previous != (value, value_json):
            violations.append((str(key), int(close)))
    return violations


def _depths(result: RunResult) -> dict[str, int]:
    """Return each windowed key's depth from the run's resolved_indicators_json."""
    from core_lib.series import series_key_of

    entries = json.loads(str(_run_local(result, "resolved_indicators_json")))
    return {
        series_key_of(
            str(entry["name"]),
            cast(Mapping[str, object], entry["params"]),
            str(entry["timeframe"]),
        ): int(entry["history_depth"])
        for entry in entries
        if "history_depth" in entry
    }


def _assert_windows_rebuild(result: RunResult, observed: list[dict[str, object]]) -> None:
    depths = _depths(result)
    assert depths
    for item in observed:
        indicators = cast(Mapping[str, object], item["indicators"])
        decided = cast(Candle, item["candle"]).close_time
        for key, depth in depths.items():
            received = indicators[key]
            assert isinstance(received, tuple)
            rebuilt = _rebuilt_window(result.evidence_path, key, depth, decided)
            assert len(rebuilt) == len(received)
            assert all(
                _same_series_value(left, right)
                for left, right in zip(rebuilt, received, strict=True)
            ), (key, decided)
    assert _same_close_same_value_violations(result.evidence_path) == []
    with sqlite3.connect(result.evidence_path) as connection:
        from backtest_service.adapters.evidence_schema import TIMESTAMP_ORDER_AUDIT_SQL

        assert connection.execute(TIMESTAMP_ORDER_AUDIT_SQL).fetchall() == []


def test_history_windows_are_reconstructible_from_indicator_snapshots(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import shutil

    _use_probe_registry(monkeypatch)
    sink = BacktestEvidenceSink(tmp_path / "hourly")
    hourly = _window_strategy([{**_PROBE_DECLARATION, "history_depth": 4}])
    hourly_result = _probe_run(
        tmp_path / "hourly", hourly, _probe_hours(16), start_index=10, last_index=14, sink=sink
    )
    _assert_windows_rebuild(hourly_result, list(hourly.observed))
    assert sink._indicator_failures() == []

    upper_result, upper_observed, _ = _upper_window_run(tmp_path / "upper")
    _assert_windows_rebuild(upper_result, upper_observed)

    crowded_result, crowded_observed = _crowded_upper_run(tmp_path / "crowded")
    _assert_windows_rebuild(crowded_result, crowded_observed)

    gap = _window_strategy([{**_PROBE_DECLARATION, "history_depth": 3}])
    gap_result = _probe_run(
        tmp_path / "gap", gap, _probe_hours(16, skip=(12,)), start_index=10, last_index=14
    )
    _assert_windows_rebuild(gap_result, list(gap.observed))

    monkeypatch.undo()
    several = _several_windows_strategy()
    several_result = _probe_run(
        tmp_path / "several",
        several,
        _probe_hours(40, close=lambda index: 100.0 + index + 3.0 * (index % 2)),
        start_index=30,
        last_index=32,
    )
    _assert_windows_rebuild(several_result, list(several.observed))

    first_decision = cast(Candle, hourly.observed[0]["candle"]).close_time
    missing = str(tmp_path / "missing.sqlite")
    shutil.copy(hourly_result.evidence_path, missing)
    with sqlite3.connect(missing) as connection:
        connection.execute(
            "DELETE FROM INDICATOR_SNAPSHOT WHERE indicator_key = ? AND is_warmup = 1"
            " AND candle_close_time = ?",
            (_PROBE, epoch_milliseconds(_PROBE_ORIGIN + timedelta(hours=8))),
        )
    with pytest.raises(AssertionError, match="needs 4"):
        _rebuilt_window(missing, _PROBE, 4, first_decision)
    assert len(_rebuilt_window(missing, _PROBE, 4, first_decision + timedelta(hours=1))) == 4

    conflicting = str(tmp_path / "conflicting.sqlite")
    shutil.copy(hourly_result.evidence_path, conflicting)
    with sqlite3.connect(conflicting) as connection:
        run_id = connection.execute("SELECT run_id FROM BACKTEST_RUN_LOCAL").fetchone()[0]
        close = epoch_milliseconds(_PROBE_ORIGIN + timedelta(hours=9))
        connection.execute(
            """
            INSERT INTO INDICATOR_SNAPSHOT (
                snapshot_seq, run_id, indicator_key, feature_ts, candle_open_time,
                candle_close_time, value, value_json, is_warmup
            ) VALUES (10000, ?, ?, ?, ?, ?, NULL, '{"close":0,"seen":0}', 1)
            """,
            (run_id, _PROBE, close, close - 3_600_000, close),
        )
    assert _same_close_same_value_violations(conflicting) == [(_PROBE, close)]


@pytest.mark.parametrize(
    ("value", "undefined"),
    [
        (1.5, ()),
        ({"upper": 1.0, "lower": 0.5}, ()),
        (float("nan"), ()),
        (True, ()),
        ({"upper": True}, ()),
        ({"percent_b": float("nan"), "middle": 1.0}, ("percent_b",)),
        ({"percent_b": math.inf, "middle": 1.0}, ("percent_b",)),
        ({"percent_b": 0.5, "middle": float("nan")}, ("percent_b",)),
        (float("nan"), ("percent_b",)),
    ],
)
def test_the_engine_finiteness_check_is_the_core_lib_rule(
    value: object, undefined: tuple[str, ...]
) -> None:
    """The Engine's check gives the outcome and message of ``check_series_value``."""
    outcomes: list[str | None] = []
    for check in (check_series_value, Engine._assert_finite_indicator):
        try:
            check(value, "Bollinger Bands(multiplier=2.0,period=20)", undefined)
        except ValueError as error:
            outcomes.append(str(error))
        else:
            outcomes.append(None)
    assert outcomes[0] == outcomes[1]


def test_a_flat_band_is_accepted_in_a_window_and_decoded_from_evidence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    strategy = _window_strategy(
        [
            {
                "name": "Bollinger Bands",
                "params": {"period": 20, "multiplier": 2.0},
                "history_depth": 3,
            }
        ]
    )
    candles = _probe_hours(34, close=lambda index: 100.0 if index < 30 else 71.0 + index)
    result = _probe_run(tmp_path / "flat", strategy, candles, start_index=30, last_index=31)
    window = cast(
        Mapping[str, tuple[Mapping[str, float], ...]], strategy.observed[0]["indicators"]
    )[_BANDS]
    assert [math.isnan(element["percent_b"]) for element in window] == [True, True, False]
    assert all(math.isfinite(element["upper"]) for element in window)
    rows = _evidence_rows(
        result,
        f"""
        SELECT value_json FROM INDICATOR_SNAPSHOT
        WHERE indicator_key = '{_BANDS}' AND is_warmup = 1 ORDER BY snapshot_seq
        """,
    )
    assert [json.loads(str(row[0]))["percent_b"] for row in rows] == [None, None]
    _assert_windows_rebuild(result, list(strategy.observed))

    _use_probe_registry(monkeypatch)
    nan_strategy = _window_strategy([{"name": "NAN_PROBE", "params": {}, "history_depth": 3}])
    with pytest.raises(ValueError, match="NAN_PROBE emitted a non-finite value"):
        _probe_run(tmp_path / "nan", nan_strategy, _probe_hours(16), start_index=10, last_index=11)
    assert nan_strategy.observed == []


# --- document 07's retest rule inside a window ------------------------------------------------


def _retest_action(
    window: Sequence[Mapping[str, float]],
    candles: Sequence[Candle],
    *,
    min_tests: int = 1,
) -> DecisionAction:
    """Read document 07's break-and-retest rule inside one band window (design 3.2).

    ``window`` and ``candles`` are aligned and end at the deciding bar. A cross or reach
    reads the bar before it, so it is found only from index 1; the latest one starts the
    count of supports or resistances, which must lie strictly between it and the deciding bar.
    """
    depth = len(window)
    assert len(candles) == depth
    upper = [element["upper"] for element in window]
    lower = [element["lower"] for element in window]
    last = candles[-1]

    def latest(event: Callable[[int], bool]) -> int | None:
        found = [index for index in range(1, depth - 1) if event(index)]
        return found[-1] if found else None

    if last.close > upper[-1] and last.close > last.open:
        crossed = latest(
            lambda m: candles[m - 1].close <= upper[m - 1] and candles[m].close > upper[m]
        )
        if crossed is not None:
            supports = sum(
                1
                for j in range(crossed + 1, depth - 1)
                if candles[j].low <= upper[j] <= candles[j].close
            )
            if supports >= min_tests:
                return DecisionAction.ENTER_LONG
    if last.close < lower[-1] and last.close < last.open:
        reached = latest(lambda m: candles[m - 1].low > lower[m - 1] and candles[m].low <= lower[m])
        if reached is not None:
            resists = sum(
                1
                for j in range(reached + 1, depth - 1)
                if candles[j].close <= lower[j] <= candles[j].high
            )
            if resists >= min_tests:
                return DecisionAction.ENTER_SHORT
    return DecisionAction.HOLD


def _bar(open_price: float, high: float, low: float, close: float, index: int = 0) -> Candle:
    return Candle(
        symbol="BTCUSDT",
        exchange="binance",
        timeframe="1h",
        open_time=_PROBE_ORIGIN + timedelta(hours=index),
        close_time=_PROBE_ORIGIN + timedelta(hours=index + 1),
        open=open_price,
        high=high,
        low=low,
        close=close,
        volume=1.0,
        quote_volume=None,
        trade_count=None,
    )


_BAND = {"upper": 100.0, "lower": 80.0, "middle": 90.0}
# Long bars against an upper line of 100 and short bars against a lower line of 80.
_LONG = {
    "below": (96.0, 98.0, 95.0, 97.0),
    "cross": (98.0, 102.0, 97.5, 101.0),
    "support": (100.8, 101.5, 99.5, 100.5),
    "rebreak": (100.6, 103.0, 100.4, 102.0),
    "bearish_above": (103.0, 103.5, 101.0, 101.5),
    "dip": (100.4, 100.6, 98.0, 99.0),
}
_SHORT = {
    "above": (84.0, 85.0, 83.0, 84.0),
    "reach": (83.0, 83.5, 79.5, 81.0),
    "resist": (79.5, 80.5, 79.0, 79.8),
    "rebreak": (79.5, 79.6, 77.0, 78.0),
    "bullish_below": (77.0, 79.5, 76.5, 79.0),
    "lift": (80.5, 83.0, 80.5, 82.5),
}


def _pattern(
    table: Mapping[str, tuple[float, float, float, float]], names: Sequence[str]
) -> tuple[list[Mapping[str, float]], list[Candle]]:
    candles = [_bar(*table[name], index=index) for index, name in enumerate(names)]
    return [dict(_BAND) for _ in names], candles


def test_the_document_07_retest_predicate_follows_each_direction_s_minimum_depth() -> None:
    import itertools

    for table, event, test, enter, action in (
        (_LONG, "cross", "support", "rebreak", DecisionAction.ENTER_LONG),
        (_SHORT, "reach", "resist", "rebreak", DecisionAction.ENTER_SHORT),
    ):
        start = "below" if table is _LONG else "above"
        wrong_close = "support" if table is _LONG else "resist"
        wrong_colour = "bearish_above" if table is _LONG else "bullish_below"
        back = "dip" if table is _LONG else "lift"
        cases: list[tuple[list[str], int, DecisionAction]] = [
            ([start, event, test, enter], 1, action),
            ([start, event, test, enter], 2, DecisionAction.HOLD),
            ([start, event, test, test, enter], 2, action),
            ([start, event, test, wrong_close], 1, DecisionAction.HOLD),
            ([start, event, test, wrong_colour], 1, DecisionAction.HOLD),
            ([event, test, test, enter], 1, DecisionAction.HOLD),
            ([start, event, test, back, event, enter], 1, DecisionAction.HOLD),
            ([start, event, back, event, test, enter], 1, action),
        ]
        for names, min_tests, expected in cases:
            window, candles = _pattern(table, names)
            assert _retest_action(window, candles, min_tests=min_tests) is expected, names
        for triple in itertools.product(table, repeat=3):
            window, candles = _pattern(table, triple)
            assert _retest_action(window, candles) is DecisionAction.HOLD, triple
    window, candles = _pattern(_LONG, ["below", "cross", "support", "rebreak"])
    assert candles[1].close > _BAND["upper"] >= candles[0].close
    assert candles[2].low <= _BAND["upper"] <= candles[2].close


class _RetestStrategy(_ManualWindowProbeStrategy):
    """Enter when document 07's retest rule holds inside a Bollinger window of depth 6."""

    actions: ClassVar[list[tuple[datetime, DecisionAction, bool]]] = []

    def decide(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> DecisionIntent | TradingSignal | None:
        candle = market_data["candle"]
        assert isinstance(candle, Candle)
        window = StrategyBase.series_history(
            StrategyBase.read_inputs(market_data),
            "Bollinger Bands",
            {"period": 20, "multiplier": 2.0},
        )
        candles = cast(list[Candle], market_data["candles"])[-len(window) :]
        action = _retest_action(cast(Sequence[Mapping[str, float]], window), candles)
        type(self).actions.append((candle.close_time, action, current_position is None))
        if current_position is not None:
            action = DecisionAction.HOLD
        return DecisionIntent(
            action=action,
            symbol=candle.symbol,
            timestamp=candle.close_time,
            reference_price=float(candle.close),
            confidence=1.0,
            reason="retest" if action is not DecisionAction.HOLD else "no-retest",
            metadata={},
        )


def _retest_path(direction: str, *, with_test: bool) -> list[Candle]:
    """Build a quiet band, then an event, a test of the line (or not), and a rebreak.

    The band is computed from closes only, so the closes are fixed first and the highs
    and lows are then placed against the computed line of each bar.
    """
    closes = [100.0 + (1.0 if index % 2 else -1.0) for index in range(40)]
    sign = 1.0 if direction == "long" else -1.0
    closes += [100.0 + sign * 6.0, 100.0 + sign * 7.5, 100.0 + sign * 9.0, 100.0 + sign * 9.5]
    probe = [_bar(close, close, close, close, index) for index, close in enumerate(closes)]
    bands = cast(
        list[Mapping[str, float]],
        DEFAULT_REGISTRY.get(
            "Bollinger Bands", {"period": 20, "multiplier": 2.0}
        ).compute_vectorized(probe),
    )
    line = [band["upper" if direction == "long" else "lower"] for band in bands]
    candles: list[Candle] = []
    for index, close in enumerate(closes):
        open_price = closes[index - 1] if index else close
        if index == 42:
            open_price = close - sign * 1.0
        high, low = max(open_price, close) + 0.5, min(open_price, close) - 0.5
        if index == 40:
            # The event bar: the long close crosses the line, the short low reaches it.
            assert sign * (closes[39] - line[39]) < 0
            if direction == "short":
                low = min(low, line[40] - 0.5)
        if index == 41:
            assert sign * (close - line[41]) > 0
            if with_test and direction == "long":
                low = line[41] - 0.5
            elif with_test:
                high = line[41] + 0.5
            elif direction == "long":
                low = max(line[41] + 0.2, low) if open_price > line[41] else low
        candles.append(_bar(open_price, high, low, close, index))
    return candles


# Bars 30 to 39 close at 99 or 101 inside a band of 98 to 102, so no bar decides an entry.
# Bands of bars 40 to 43 (period 20, multiplier 2), upper for long and lower for short:
#   long:  103.592, 105.172, 106.878, 108.357; closes 106, 107.5, 109, 109.5, all rising.
#   short:  96.471,  94.828,  93.143,  91.643; closes  94,  92.5,  91,  90.5, all falling.
# Bar 40 is the event (long close 101 then 106 over 103.592; short low 98.5 then 93.5 under
# 96.471). It is the deciding bar at 40 and has no later bar at 41, so both hold. At 42 the
# window holds the event and bar 41: with a test, bar 41's low 104.672 <= 105.172 <= 107.5
# (long) or its close 92.5 <= 94.828 <= high 95.328 (short), so it enters. At 43 bar 41 is
# still the one test (bar 42's low 107.5 is above 106.878; its high 92.5 is below 93.143) and
# it enters again. Without a test bar 41's low is 105.5 (above 105.172) or its high 94.5
# (below 94.828), and every decision holds.
_RETEST_ENTRY_BARS = frozenset({42, 43})


def test_the_document_07_retest_rule_is_expressible_within_a_history_depth(
    tmp_path: Path,
) -> None:
    for direction, action in (
        ("long", DecisionAction.ENTER_LONG),
        ("short", DecisionAction.ENTER_SHORT),
    ):
        for with_test in (True, False):
            strategy = _window_strategy(
                [
                    {
                        "name": "Bollinger Bands",
                        "params": {"period": 20, "multiplier": 2.0},
                        "history_depth": 6,
                    }
                ],
                base=_RetestStrategy,
                actions=[],
            )
            candles = _retest_path(direction, with_test=with_test)
            result = _probe_run(
                tmp_path / f"{direction}-{with_test}",
                strategy,
                candles,
                start_index=30,
                last_index=43,
            )
            actions = cast(type[_RetestStrategy], strategy).actions
            # Worked by hand from the bars and bands in the comment above
            # ``_RETEST_ENTRY_BARS``: the rule holds at bars 42 and 43 only when bar 41
            # tests the line, and nowhere else.
            entering = _RETEST_ENTRY_BARS if with_test else frozenset()
            assert [(decided, received_action) for decided, received_action, _ in actions] == [
                (
                    _PROBE_ORIGIN + timedelta(hours=bar + 1),
                    action if bar in entering else DecisionAction.HOLD,
                )
                for bar in range(30, 44)
            ]
            # The window the strategy received and the window rebuilt from Evidence give
            # the same action at every decision.
            for decided, received_action, _ in actions:
                rebuilt = _rebuilt_window(result.evidence_path, _BANDS, 6, decided)
                bars = [candle for candle in candles if candle.close_time <= decided][-6:]
                expected = _retest_action(cast(Sequence[Mapping[str, float]], rebuilt), bars)
                assert received_action is expected, decided
            entries = [
                (decided, received_action)
                for decided, received_action, flat in actions
                if flat and received_action is not DecisionAction.HOLD
            ]
            signals = _evidence_rows(
                result,
                "SELECT decision_ts, derived_side FROM SIGNAL WHERE derived_intent = 'enter'",
            )
            if with_test:
                decided_at = _PROBE_ORIGIN + timedelta(hours=43)
                assert entries == [(decided_at, action)]
                assert signals == [
                    (
                        epoch_milliseconds(decided_at),
                        "LONG" if direction == "long" else "SHORT",
                    )
                ]
            else:
                assert entries == []
                assert signals == []
