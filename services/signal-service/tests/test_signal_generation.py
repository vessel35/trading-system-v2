"""Verify the finalized-candle vertical slice with core-lib implementations."""

from __future__ import annotations

import inspect
import math
from collections import OrderedDict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from threading import Event
from typing import Any, ClassVar, cast

import pytest
from core_lib.capabilities import capability
from core_lib.indicators import DEFAULT_REGISTRY, IndicatorRegistry, IndicatorSpec
from core_lib.money_management import (
    AccountRiskSnapshot,
    MarketSnapshot,
    MoneyManagementBase,
    MoneyManagementPlan,
    PolicyIndicatorRequirement,
    RiskLimits,
)
from core_lib.ports import StrategyRegistry
from core_lib.strategy import (
    AdapterManager,
    InProcessStrategyRegistry,
    MoneyManagementSupport,
    ParameterSchema,
    ResolvedConfig,
    StrategyDecisionContract,
    StrategyMetadata,
    StrategyProfile,
)
from core_lib.types import (
    Candle,
    DecisionAction,
    DecisionIntent,
    MarketType,
    Position,
    TradingSignal,
)
from signal_service.application import (
    SignalDataFeed,
    SignalGenerationService,
    SignalPollingRunner,
    SignalQueue,
    SignalSink,
    SignalStateRecoveryRequired,
)
from signal_service.core import SignalGenerationConfig
from signal_service.domain import PersistedSignal, SignalIntent, SignalMode
from trading_plugins import registered_money_management
from trading_plugins.money_management.manual import ManualMoneyManagement
from trading_plugins.strategies.vessel_reference import STRATEGY_ID as VESSEL_STRATEGY_ID
from trading_plugins.strategies.vessel_reference import VesselReference

_BASE = datetime(2026, 1, 1, tzinfo=UTC)
_STRATEGY_ID = "probe"
_PATTERN_STRATEGY_ID = "pattern-probe"


@dataclass(frozen=True, slots=True)
class _AccountStateSensitivePolicy(MoneyManagementBase):
    leverage: int = 1
    reward_risk: float = 2.0
    atr_stop_multiple: float = 2.0

    id: ClassVar[str] = "manual"
    version: ClassVar[str] = "test"

    def required_indicators(self) -> tuple[PolicyIndicatorRequirement, ...]:
        return (
            PolicyIndicatorRequirement(
                name="ATR",
                params={"period": 14},
                timeframe="strategy",
                min_history=14,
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
        return MoneyManagementPlan(
            stop_loss=market.reference_price - 1.0,
            take_profit=market.reference_price + 2.0,
            requested_quantity=account.equity,
            requested_leverage=2 if account.available_cash <= 1.0 else 3,
            initial_risk_amount=account.equity * global_limits.risk_per_trade,
            diagnostics={"decision": decision.action.value},
        )


@dataclass(frozen=True, slots=True)
class _SignalSafePolicy(_AccountStateSensitivePolicy):
    protection_and_leverage_ignore_account_state: ClassVar[bool] = True

    def plan_entry(
        self,
        decision: DecisionIntent,
        market: MarketSnapshot,
        account: AccountRiskSnapshot,
        global_limits: RiskLimits,
    ) -> MoneyManagementPlan:
        return MoneyManagementPlan(
            stop_loss=market.reference_price - 1.0,
            take_profit=market.reference_price + 2.0,
            requested_quantity=account.equity,
            requested_leverage=3,
            initial_risk_amount=account.equity * global_limits.risk_per_trade,
            diagnostics={"decision": decision.action.value},
        )


@dataclass(frozen=True, slots=True)
class _DailyInputSignalPolicy(_SignalSafePolicy):
    """Ignore account state, but ask for a value only the backtest engine prepares."""

    def required_indicators(self) -> tuple[PolicyIndicatorRequirement, ...]:
        return (
            PolicyIndicatorRequirement(
                name="TURTLE_N",
                params={"period": 20},
                timeframe="1d",
                min_history=20,
            ),
        )


def _candles(count: int) -> list[Candle]:
    result: list[Candle] = []
    for index in range(count):
        price = 100.0 + index
        result.append(
            Candle(
                symbol="BTCUSDT",
                exchange="binance",
                timeframe="1h",
                open_time=_BASE + timedelta(hours=index),
                close_time=_BASE + timedelta(hours=index + 1),
                open=price,
                high=price + 2.0,
                low=price - 1.0,
                close=price + 1.0,
                volume=10.0,
                quote_volume=1_000.0,
                trade_count=5,
            )
        )
    return result


class _Feed(SignalDataFeed):
    def __init__(self, candles: list[Candle], *, enforce_boundary: bool = True) -> None:
        self.values = list(candles)
        self.enforce_boundary = enforce_boundary
        self.calls: list[datetime] = []
        self.incremental_calls: list[tuple[datetime, datetime]] = []

    def candles(self, symbol: str, tf: str, up_to: datetime) -> list[Candle]:
        assert symbol == "BTCUSDT"
        assert tf == "1h"
        self.calls.append(up_to)
        if not self.enforce_boundary:
            return list(self.values)
        return [candle for candle in self.values if candle.close_time <= up_to]

    def candles_after(
        self,
        symbol: str,
        tf: str,
        after: datetime,
        up_to: datetime,
    ) -> list[Candle]:
        assert symbol == "BTCUSDT"
        assert tf == "1h"
        self.incremental_calls.append((after, up_to))
        if not self.enforce_boundary:
            return list(self.values)
        return [
            candle
            for candle in self.values
            if candle.open_time >= after and candle.close_time <= up_to
        ]

    def funding(self, symbol: str, at: datetime) -> Decimal:
        del symbol, at
        raise LookupError

    def mark_price(self, symbol: str, at: datetime) -> Decimal:
        del symbol, at
        raise LookupError


class _Catalog(StrategyRegistry):
    def __init__(self, class_name: str = "_ProbeStrategy") -> None:
        self._class_name = class_name

    def get(self, strategy_id: str) -> dict[str, object]:
        if strategy_id != _STRATEGY_ID:
            raise KeyError(strategy_id)
        return {
            "strategy_id": _STRATEGY_ID,
            "class_name": self._class_name,
            "module_path": __name__,
            "is_active": True,
            "is_deprecated": False,
        }

    def list(self) -> list[dict[str, object]]:
        return [self.get(_STRATEGY_ID)]

    def register(self, strategy_id: str, meta: dict[str, object]) -> None:
        del strategy_id, meta
        raise PermissionError


class _PatternCatalog(StrategyRegistry):
    def get(self, strategy_id: str) -> dict[str, object]:
        if strategy_id != _PATTERN_STRATEGY_ID:
            raise KeyError(strategy_id)
        return {
            "strategy_id": _PATTERN_STRATEGY_ID,
            "class_name": "_PatternProbeStrategy",
            "module_path": __name__,
            "is_active": True,
            "is_deprecated": False,
        }

    def list(self) -> list[dict[str, object]]:
        return [self.get(_PATTERN_STRATEGY_ID)]

    def register(self, strategy_id: str, meta: dict[str, object]) -> None:
        del strategy_id, meta
        raise PermissionError


class _VesselCatalog(StrategyRegistry):
    def get(self, strategy_id: str) -> dict[str, object]:
        if strategy_id != VESSEL_STRATEGY_ID:
            raise KeyError(strategy_id)
        return {
            "strategy_id": VESSEL_STRATEGY_ID,
            "class_name": VesselReference.__name__,
            "module_path": VesselReference.__module__,
            "supported_timeframes": ["1h"],
            "required_indicators_json": [
                {"name": "EMA", "params": {"period": 9}},
                {"name": "EMA", "params": {"period": 21}},
            ],
            "min_history": 1,
            "is_active": True,
            "is_deprecated": False,
        }

    def list(self) -> list[dict[str, object]]:
        return [self.get(VESSEL_STRATEGY_ID)]

    def register(self, strategy_id: str, meta: dict[str, object]) -> None:
        del strategy_id, meta
        raise PermissionError


class _ProbeStrategy:
    calls: ClassVar[list[tuple[dict[str, object], Position | None]]] = []

    def __init__(self, config: ResolvedConfig) -> None:
        self.config = config

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        return StrategyMetadata(
            required_indicators=[{"name": "EMA", "params": {"period": 9}}],
            min_history=9,
            supported_timeframes=["1h"],
            profile=StrategyProfile(
                id="probe-v1",
                family="test",
                bar="1h",
                expected_win_rate=(0.0, 1.0),
                expected_payoff=(0.0, 10.0),
                tail_shape="symmetric",
                holding_horizon="intraday",
                primary_metric="calmar",
                risk_adjusted_pref="sortino",
                profit_structure_to_preserve="contract",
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
    ) -> TradingSignal | DecisionIntent | None:
        self.calls.append((dict(market_data), current_position))
        candle = market_data["candle"]
        indicators = market_data["indicators"]
        assert isinstance(candle, Candle)
        assert isinstance(indicators, Mapping)
        assert "ema:period=9@1h" in indicators
        return TradingSignal(
            symbol=candle.symbol,
            timestamp=candle.close_time,
            confidence=0.8,
            price=candle.close,
            stop_loss=candle.close - 5.0,
            take_profit=candle.close + 10.0,
            market_type=MarketType.FUTURES,
            leverage=2,
            reason="probe-entry",
            metadata={"fixture": True},
        )


class _PatternProbeStrategy(_ProbeStrategy):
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
    ) -> TradingSignal | DecisionIntent | None:
        indicators = market_data["indicators"]
        assert isinstance(indicators, Mapping)
        type(self).observed_indicators.append(dict(indicators))
        return super().analyze(market_data, current_position)


class _MultiTimeframeProbeStrategy(_ProbeStrategy):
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


class _MultiTimeframeFeed(_Feed):
    def __init__(self, candles: list[Candle], upper: list[Candle]) -> None:
        super().__init__(candles)
        self.upper = upper

    def candles(self, symbol: str, tf: str, up_to: datetime) -> list[Candle]:
        if tf == "4h":
            assert symbol == "BTCUSDT"
            return [candle for candle in self.upper if candle.close_time <= up_to]
        return super().candles(symbol, tf, up_to)

    def candles_after(
        self,
        symbol: str,
        tf: str,
        after: datetime,
        up_to: datetime,
    ) -> list[Candle]:
        if tf == "4h":
            assert symbol == "BTCUSDT"
            return [
                candle
                for candle in self.upper
                if candle.open_time >= after and candle.close_time <= up_to
            ]
        return super().candles_after(symbol, tf, after, up_to)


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


class _PairedProbeStrategy(_ProbeStrategy):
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


class _PairedFeed(_MultiTimeframeFeed):
    def __init__(
        self,
        candles: list[Candle],
        primary: list[Candle],
        reference: list[Candle],
    ) -> None:
        super().__init__(candles, primary)
        self.reference = reference

    def candles(self, symbol: str, tf: str, up_to: datetime) -> list[Candle]:
        if symbol == "ETHUSDT":
            assert tf == "4h"
            return [candle for candle in self.reference if candle.close_time <= up_to]
        return super().candles(symbol, tf, up_to)

    def candles_after(
        self,
        symbol: str,
        tf: str,
        after: datetime,
        up_to: datetime,
    ) -> list[Candle]:
        if symbol == "ETHUSDT":
            assert tf == "4h"
            return [
                candle
                for candle in self.reference
                if candle.open_time >= after and candle.close_time <= up_to
            ]
        return super().candles_after(symbol, tf, after, up_to)


class _TargetLegacyProbeStrategy(_ProbeStrategy):
    """Break a target declaration by returning the legacy value."""

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.decision_contract = StrategyDecisionContract.DECISION_INTENT
        return metadata


class _TargetNoneProbeStrategy(_TargetLegacyProbeStrategy):
    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> None:
        del market_data, current_position
        return None


class _TargetEntryProbeStrategy(_TargetLegacyProbeStrategy):
    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.money_management = MoneyManagementSupport(
            supported=("manual",),
            default="manual",
            supports_external_stop=True,
            supports_external_take_profit=True,
        )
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
            reference_price=candle.close,
            confidence=1.0,
            reason="target-entry",
            metadata={},
        )


class _InvalidProbeStrategy(_TargetLegacyProbeStrategy):
    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> TradingSignal:
        del market_data, current_position
        return cast(TradingSignal, object())


class _Sink(SignalSink):
    def __init__(self, *, inserted: bool = True) -> None:
        self.inserted = inserted
        self.values: list[PersistedSignal] = []

    def store(self, signal: PersistedSignal) -> bool:
        self.values.append(signal)
        return self.inserted


class _Queue(SignalQueue):
    def __init__(self) -> None:
        self.values: list[PersistedSignal] = []

    def publish(self, signal: PersistedSignal) -> None:
        self.values.append(signal)


def _manager(
    adaptee: type[_ProbeStrategy] = _ProbeStrategy,
    *,
    money_management_policies: Mapping[str, type[MoneyManagementBase]] | None = None,
) -> AdapterManager:
    plugins = InProcessStrategyRegistry()
    plugins.register(_STRATEGY_ID, adaptee)
    return AdapterManager(
        _Catalog(adaptee.__name__),
        plugins,
        money_management_policies=(
            registered_money_management()
            if money_management_policies is None
            else money_management_policies
        ),
    )


def _pattern_manager() -> AdapterManager:
    plugins = InProcessStrategyRegistry()
    plugins.register(_PATTERN_STRATEGY_ID, _PatternProbeStrategy)
    return AdapterManager(
        _PatternCatalog(), plugins, money_management_policies=registered_money_management()
    )


def _vessel_manager() -> AdapterManager:
    plugins = InProcessStrategyRegistry()
    plugins.register(VESSEL_STRATEGY_ID, VesselReference)
    return AdapterManager(
        _VesselCatalog(), plugins, money_management_policies=registered_money_management()
    )


def _config() -> SignalGenerationConfig:
    return SignalGenerationConfig(
        strategy_id=_STRATEGY_ID,
        symbol="BTCUSDT",
        timeframe="1h",
        market_type=MarketType.FUTURES,
        mode=SignalMode.PAPER,
    )


def _pattern_config() -> SignalGenerationConfig:
    return SignalGenerationConfig(
        strategy_id=_PATTERN_STRATEGY_ID,
        symbol="BTCUSDT",
        timeframe="1h",
        market_type=MarketType.FUTURES,
        mode=SignalMode.PAPER,
    )


def test_finalized_candle_uses_core_incremental_state_and_adaptee_contract() -> None:
    values = _candles(10)
    feed = _Feed(values)
    sink = _Sink()
    queue = _Queue()
    _ProbeStrategy.calls.clear()
    service = SignalGenerationService(feed, _manager(), sink, queue=queue)

    cycle = service.start(_config(), values[-1].close_time)
    persisted = cycle.signal

    assert persisted is not None
    assert cycle.gaps == ()
    assert dict(persisted.params) == {}
    assert persisted.intent is SignalIntent.ENTER
    assert persisted.signal_type.value == "BUY"
    assert persisted.side is not None and persisted.side.value == "long"
    assert sink.values == [persisted]
    assert queue.values == [persisted]
    market_data, observed_position = _ProbeStrategy.calls[0]
    assert observed_position is None
    assert set(market_data) == {
        "candles",
        "candle",
        "symbol",
        "timeframe",
        "market_type",
        "indicators",
    }
    observed_indicators = market_data["indicators"]
    assert isinstance(observed_indicators, dict)
    spec = DEFAULT_REGISTRY.get("EMA", {"period": 9})
    state = spec.make_state()
    state.seed(values[:9])
    expected = state.update(values[9])
    assert observed_indicators == {"ema:period=9@1h": expected}

    feed.values.extend(_candles(11)[10:])
    next_cycle = service.poll(feed.values[-1].close_time)
    next_persisted = next_cycle.signal
    assert next_persisted is not None
    assert next_cycle.gaps == ()
    assert feed.incremental_calls == [(values[-1].close_time, feed.values[-1].close_time)]
    assert len(_ProbeStrategy.calls) == 2
    next_market_data, _ = _ProbeStrategy.calls[-1]
    assert isinstance(next_market_data["candles"], list)
    assert len(next_market_data["candles"]) == 11


def test_live_vessel_legacy_money_fields_move_before_strategy_resolution() -> None:
    values = _candles(22)
    service = SignalGenerationService(_Feed(values), _vessel_manager(), _Sink())
    config = SignalGenerationConfig(
        strategy_id=VESSEL_STRATEGY_ID,
        params={
            "leverage": 3,
            "reward_risk": 2.5,
            "atr_stop_multiple": 1.5,
        },
        symbol="BTCUSDT",
        timeframe="1h",
        market_type=MarketType.FUTURES,
        mode=SignalMode.PAPER,
    )

    cycle = service.start(config, values[-1].close_time)

    assert cycle.signal is not None
    assert service._resolved_params == {}
    assert dict(cycle.signal.params) == {}
    assert service._money_management is not None
    assert dict(service._money_management.resolved_config()) == {
        "mode": "manual",
        "leverage": 3,
        "reward_risk": 2.5,
        "atr_stop_multiple": 1.5,
    }


def test_live_multi_timeframe_alignment_uses_the_same_resolved_key() -> None:
    execution = _candles(40)
    upper = [
        Candle(
            symbol="BTCUSDT",
            exchange="binance",
            timeframe="4h",
            open_time=_BASE + timedelta(hours=4 * index),
            close_time=_BASE + timedelta(hours=4 * (index + 1)),
            open=200.0 + index,
            high=201.0 + index,
            low=199.0 + index,
            close=200.5 + index,
            volume=40.0,
            quote_volume=None,
            trade_count=None,
        )
        for index in range(10)
    ]
    feed = _MultiTimeframeFeed(execution, upper)
    _MultiTimeframeProbeStrategy.observed_market_data.clear()
    service = SignalGenerationService(
        feed,
        _manager(_MultiTimeframeProbeStrategy),
        _Sink(),
    )

    assert service.start(_config(), execution[36].close_time).signal is None
    assert service.poll(execution[37].close_time).signal is None
    assert service.poll(execution[38].close_time).signal is None
    assert service.poll(execution[39].close_time).signal is None

    observed = _MultiTimeframeProbeStrategy.observed_market_data
    values = [
        cast(Mapping[str, object], item["indicators"])["ema:period=9@4h"] for item in observed
    ]
    assert values[:3] == [values[0]] * 3
    assert values[3] != values[2]
    assert all(
        set(cast(Mapping[str, object], item["indicators"])) == {"ema:period=9@4h"}
        for item in observed
    )
    assert all(
        all(candle.timeframe == "1h" for candle in cast(list[Candle], item["candles"]))
        for item in observed
    )


def _live_paired_values(
    *,
    changed_unfinished_tail: bool,
    missing_tail: bool = False,
) -> list[dict[str, float]]:
    execution = _candles(40)
    primary = [
        Candle(
            symbol="BTCUSDT",
            exchange="binance",
            timeframe="4h",
            open_time=_BASE + timedelta(hours=4 * index),
            close_time=_BASE + timedelta(hours=4 * (index + 1)),
            open=200.0 + index,
            high=201.0 + index,
            low=199.0 + index,
            close=200.5 + index,
            volume=40.0,
            quote_volume=None,
            trade_count=None,
        )
        for index in range(10)
    ]
    reference = []
    for index, candle in enumerate(primary):
        close = 300.0 + index
        if changed_unfinished_tail and index == 9:
            close += 100.0
        reference.append(
            Candle(
                symbol="ETHUSDT",
                exchange=candle.exchange,
                timeframe=candle.timeframe,
                open_time=candle.open_time,
                close_time=candle.close_time,
                open=300.0 + index,
                high=max(301.0 + index, close),
                low=299.0 + index,
                close=close,
                volume=candle.volume,
                quote_volume=None,
                trade_count=None,
            )
        )
    if missing_tail:
        reference = reference[:-1]
    _PairedProbeStrategy.observed_market_data.clear()
    service = SignalGenerationService(
        _PairedFeed(execution, primary, reference),
        _manager(_PairedProbeStrategy),
        _Sink(),
        indicators=_paired_registry(),
    )
    config = SignalGenerationConfig(
        strategy_id=_STRATEGY_ID,
        symbol="BTCUSDT",
        reference_symbol="ETHUSDT",
        timeframe="1h",
        market_type=MarketType.FUTURES,
        mode=SignalMode.PAPER,
    )
    assert service.start(config, execution[36].close_time).signal is None
    assert service.poll(execution[37].close_time).signal is None
    assert service.poll(execution[38].close_time).signal is None
    assert service.poll(execution[39].close_time).signal is None
    return [
        cast(
            dict[str, float],
            cast(Mapping[str, object], item["indicators"])["paired_probe@4h"],
        )
        for item in _PairedProbeStrategy.observed_market_data
    ]


def test_live_paired_series_matches_backtest_alignment_and_never_reuses_a_reference_bar() -> None:
    unchanged = _live_paired_values(changed_unfinished_tail=False)
    changed = _live_paired_values(changed_unfinished_tail=True)
    missing = _live_paired_values(
        changed_unfinished_tail=False,
        missing_tail=True,
    )

    assert unchanged[:3] == changed[:3]
    assert unchanged[3] != changed[3]
    assert [value["samples"] for value in changed] == [2.0, 2.0, 2.0, 3.0]
    assert [value["reference_close"] for value in unchanged[:3]] == [308.0] * 3
    assert unchanged[3]["reference_close"] == 309.0
    assert changed[3]["reference_close"] == 409.0
    assert [value["samples"] for value in missing] == [2.0] * 4
    assert [value["reference_close"] for value in missing] == [308.0] * 4


def test_live_reference_symbol_is_required_only_by_a_paired_series() -> None:
    values = _candles(10)
    paired_service = SignalGenerationService(
        _Feed(values),
        _manager(_PairedProbeStrategy),
        _Sink(),
        indicators=_paired_registry(),
    )
    with pytest.raises(ValueError, match="reference_symbol is required"):
        paired_service.start(_config(), values[-1].close_time)

    unpaired_service = SignalGenerationService(_Feed(values), _manager(), _Sink())
    with pytest.raises(ValueError, match="no paired series requires it"):
        unpaired_service.start(
            SignalGenerationConfig(
                strategy_id=_STRATEGY_ID,
                symbol="BTCUSDT",
                reference_symbol="ETHUSDT",
                timeframe="1h",
                market_type=MarketType.FUTURES,
                mode=SignalMode.PAPER,
            ),
            values[-1].close_time,
        )


def test_live_config_rejects_the_primary_symbol_as_its_reference() -> None:
    with pytest.raises(ValueError, match="reference_symbol must differ"):
        SignalGenerationConfig(
            strategy_id=_STRATEGY_ID,
            symbol="BTCUSDT",
            reference_symbol="BTCUSDT",
            timeframe="1h",
            market_type=MarketType.FUTURES,
        )


def test_target_contract_rejects_a_legacy_signal_before_signal_service_uses_it() -> None:
    values = _candles(10)
    service = SignalGenerationService(_Feed(values), _manager(_TargetLegacyProbeStrategy), _Sink())

    with pytest.raises(TypeError, match="declared DecisionIntent but returned TradingSignal"):
        service.start(_config(), values[-1].close_time)


def test_signal_service_accepts_none_from_a_target_contract_strategy() -> None:
    values = _candles(10)
    service = SignalGenerationService(_Feed(values), _manager(_TargetNoneProbeStrategy), _Sink())

    assert service.start(_config(), values[-1].close_time).signal is None


def test_signal_service_rejects_policy_without_signal_account_state_capability() -> None:
    values = _candles(15)
    service = SignalGenerationService(
        _Feed(values),
        _manager(
            _TargetEntryProbeStrategy,
            money_management_policies={"manual": _AccountStateSensitivePolicy},
        ),
        _Sink(),
    )

    with pytest.raises(
        ValueError,
        match="account-independent protection prices and leverage",
    ):
        service.start(_config(), values[-1].close_time)


def test_signal_generation_refuses_an_account_dependent_policy() -> None:
    """Pin the second half of what live signal generation asks of a policy.

    ``core_lib.capabilities`` records that a policy which backtests may still be
    refused here: it must ignore account state, and its one input must be on the
    strategy timeframe. The refusal above covers the first half; a daily input
    fails on the second even though the engine prepares exactly that for Turtle.
    """
    values = _candles(15)
    service = SignalGenerationService(
        _Feed(values),
        _manager(
            _TargetEntryProbeStrategy,
            money_management_policies={"manual": _DailyInputSignalPolicy},
        ),
        _Sink(),
    )

    with pytest.raises(ValueError, match="one strategy-timeframe policy input"):
        service.start(_config(), values[-1].close_time)
    assert capability("money_management.live_signal_requirements").value == (
        "protection_and_leverage_ignore_account_state",
        "one strategy-timeframe input",
    )


def test_signal_service_accepts_declared_signal_account_state_capability() -> None:
    values = _candles(15)
    service = SignalGenerationService(
        _Feed(values),
        _manager(
            _TargetEntryProbeStrategy,
            money_management_policies={"manual": _SignalSafePolicy},
        ),
        _Sink(),
    )

    signal = service.start(_config(), values[-1].close_time).signal

    assert signal is not None
    assert signal.signal.stop_loss == values[-1].close - 1.0
    assert signal.signal.take_profit == values[-1].close + 2.0
    assert signal.signal.leverage == 3


def test_signal_service_does_not_import_deployed_policy_classes() -> None:
    package = Path(__file__).parents[1] / "signal_service"
    sources = "\n".join(path.read_text() for path in package.rglob("*.py"))

    assert "ManualMoneyManagement" not in sources
    assert "TurtleMoneyManagement" not in sources


def test_signal_service_rejects_a_third_return_type_before_using_it() -> None:
    values = _candles(10)
    service = SignalGenerationService(_Feed(values), _manager(_InvalidProbeStrategy), _Sink())

    with pytest.raises(TypeError, match="must return DecisionIntent, TradingSignal, or None"):
        service.start(_config(), values[-1].close_time)


def test_declared_pattern_reaches_signal_strategy_input() -> None:
    values = _candles(12)
    feed = _Feed(values)
    sink = _Sink()
    _PatternProbeStrategy.observed_indicators.clear()
    service = SignalGenerationService(feed, _pattern_manager(), sink)

    cycle = service.start(_pattern_config(), values[-1].close_time)

    assert cycle.signal is not None
    pattern_spec = next(spec for spec in service._specs if spec.name == "pat_doji")
    assert pattern_spec.min_history == 11
    assert pattern_spec.version == "2.0.0+talib.0.7.1"
    assert _PatternProbeStrategy.observed_indicators
    observed = _PatternProbeStrategy.observed_indicators[0]
    assert set(observed) == {"ema:period=9@1h", "pat_doji@1h"}
    pattern_value = observed["pat_doji@1h"]
    assert isinstance(pattern_value, dict)
    assert set(pattern_value) == {
        "occurred",
        "direction",
        "strength",
        "confirmed",
    }


def test_unfinalized_mock_candle_is_rejected_before_indicator_update() -> None:
    values = _candles(11)
    feed = _Feed(values, enforce_boundary=False)
    service = SignalGenerationService(feed, _manager(), _Sink())

    with pytest.raises(ValueError, match="after decision time"):
        service.start(_config(), values[-2].close_time)


def test_poll_marks_multi_candle_backlog_as_recoverable_state() -> None:
    values = _candles(10)
    feed = _Feed(values)
    service = SignalGenerationService(feed, _manager(), _Sink())
    service.start(_config(), values[-1].close_time)
    feed.values.extend(_candles(12)[10:])

    with pytest.raises(SignalStateRecoveryRequired, match="state recovery"):
        service.poll(feed.values[-1].close_time)


def test_runner_rewarms_multi_candle_backlog_and_resumes_signals(
    caplog: pytest.LogCaptureFixture,
) -> None:
    initial = _candles(10)
    available = _candles(13)
    feed = _Feed(initial)
    stop_event = Event()

    class _StoppingSink(_Sink):
        def store(self, signal: PersistedSignal) -> bool:
            inserted = super().store(signal)
            if signal.candle.close_time == available[-1].close_time:
                stop_event.set()
            return inserted

    class _LagClock:
        def __init__(self) -> None:
            self.now = initial[-1].close_time.timestamp()
            self.batches = [available[10:12], available[12:]]
            self.sleeps: list[float] = []

        def __call__(self) -> float:
            return self.now

        def sleep(self, delay: float) -> None:
            self.sleeps.append(delay)
            if not self.batches:
                stop_event.set()
                return
            batch = self.batches.pop(0)
            feed.values.extend(batch)
            self.now = batch[-1].close_time.timestamp()

    sink = _StoppingSink()
    clock = _LagClock()
    service = SignalGenerationService(feed, _manager(), sink)
    runner = SignalPollingRunner(
        service,
        _config(),
        wall_clock=clock,
        sleep=clock.sleep,
        stop_event=stop_event,
    )

    with caplog.at_level("WARNING"):
        runner.run()

    assert [signal.candle.close_time for signal in sink.values] == [
        initial[-1].close_time,
        available[11].close_time,
        available[12].close_time,
    ]
    assert feed.calls == [
        initial[-1].close_time,
        available[11].close_time,
    ]
    assert feed.incremental_calls == [
        (initial[-1].close_time, available[11].close_time),
        (available[11].close_time, available[12].close_time),
    ]
    assert clock.sleeps == [2.0, 2.0]
    assert "signal_poll_rewarmed" in caplog.text


def test_duplicate_sink_result_does_not_publish_to_queue() -> None:
    values = _candles(10)
    sink = _Sink(inserted=False)
    queue = _Queue()
    service = SignalGenerationService(_Feed(values), _manager(), sink, queue=queue)

    persisted = service.start(_config(), values[-1].close_time).signal

    assert persisted is not None
    assert sink.values == [persisted]
    assert queue.values == []


def test_missing_candle_is_reported_in_result_and_log(
    caplog: pytest.LogCaptureFixture,
) -> None:
    values = _candles(11)
    del values[9]
    service = SignalGenerationService(_Feed(values), _manager(), _Sink())

    with caplog.at_level("WARNING"):
        cycle = service.start(_config(), values[-1].close_time)

    assert cycle.signal is not None
    assert len(cycle.gaps) == 1
    assert cycle.gaps[0].missing_candles == 1
    assert service.gap_reports == cycle.gaps
    assert "detected 1 missing finalized candle" in caplog.text


def test_poll_reports_missing_expected_candle_without_filling_it(
    caplog: pytest.LogCaptureFixture,
) -> None:
    values = _candles(10)
    feed = _Feed(values)
    service = SignalGenerationService(feed, _manager(), _Sink())
    service.start(_config(), values[-1].close_time)

    with caplog.at_level("WARNING"):
        cycle = service.poll(values[-1].close_time + timedelta(hours=1))

    assert cycle.signal is None
    assert len(cycle.gaps) == 1
    assert cycle.gaps[0].next_open is None
    assert cycle.gaps[0].missing_candles == 1
    assert feed.values == values
    assert "missing finalized candle" in caplog.text


def test_slice_has_no_order_exchange_or_wallet_database_surface() -> None:
    package = Path(__file__).resolve().parents[1] / "signal_service"
    source = "\n".join(path.read_text() for path in package.rglob("*.py"))

    assert inspect.isabstract(SignalQueue)
    assert "OrderRequest" not in source
    assert "Broker" not in source
    assert "wallet_db" not in source


class _DeclaringEntryProbeStrategy(_TargetEntryProbeStrategy):
    """Declare the document's stop multiple so a session without params runs it."""

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.money_management = MoneyManagementSupport(
            supported=("manual",),
            default="manual",
            default_settings={"manual": {"atr_stop_multiple": 1.5}},
            supports_external_stop=True,
            supports_external_take_profit=True,
        )
        return metadata


def test_live_session_fills_omitted_protection_from_the_strategy_declaration() -> None:
    values = _candles(22)
    service = SignalGenerationService(
        _Feed(values), _manager(_DeclaringEntryProbeStrategy), _Sink()
    )

    service.start(_config(), values[-1].close_time)

    assert service._money_management is not None
    assert dict(service._money_management.resolved_config()) == {
        "mode": "manual",
        "leverage": 1,
        "reward_risk": 2.0,
        "atr_stop_multiple": 1.5,
    }


def test_live_session_keeps_a_caller_supplied_protection_over_the_declaration() -> None:
    values = _candles(22)
    service = SignalGenerationService(
        _Feed(values), _manager(_DeclaringEntryProbeStrategy), _Sink()
    )
    config = SignalGenerationConfig(
        strategy_id=_STRATEGY_ID,
        params={"atr_stop_multiple": 2.5},
        symbol="BTCUSDT",
        timeframe="1h",
        market_type=MarketType.FUTURES,
        mode=SignalMode.PAPER,
    )

    service.start(config, values[-1].close_time)

    assert service._money_management is not None
    assert service._money_management.resolved_config()["atr_stop_multiple"] == 2.5


# Issue #65 registers Bollinger Breakout(multiplier=1.0,period=50). The live service
# always resolves in `auto` mode, so the entry reaches it only through a strategy that
# declares it. The probes below declare it and record what they receive; nothing in
# them decides anything.
_BREAKOUT_DESCRIPTOR: dict[str, object] = {
    "name": "Bollinger Breakout",
    "params": {"period": 50, "multiplier": 1.0},
}
_BREAKOUT_KEY_1H = "bollinger_breakout:multiplier=1,period=50@1h"


class _BreakoutProbeStrategy(_ProbeStrategy):
    observed_indicators: ClassVar[list[dict[str, object]]] = []
    DECLARED_TIMEFRAME: ClassVar[str | None] = None
    MIN_HISTORY: ClassVar[int] = 1

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        descriptor = dict(_BREAKOUT_DESCRIPTOR)
        if cls.DECLARED_TIMEFRAME is not None:
            descriptor["timeframe"] = cls.DECLARED_TIMEFRAME
        metadata.required_indicators = [descriptor]
        metadata.min_history = cls.MIN_HISTORY
        return metadata

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> None:
        del current_position
        indicators = market_data["indicators"]
        assert isinstance(indicators, Mapping)
        type(self).observed_indicators.append(dict(indicators))
        return None


class _AgedBreakoutProbeStrategy(_BreakoutProbeStrategy):
    observed_indicators: ClassVar[list[dict[str, object]]] = []
    MIN_HISTORY: ClassVar[int] = 60


class _UpperBreakoutProbeStrategy(_BreakoutProbeStrategy):
    observed_indicators: ClassVar[list[dict[str, object]]] = []
    DECLARED_TIMEFRAME: ClassVar[str | None] = "4h"


def _breakout_batch(candles: list[Candle]) -> dict[str, float]:
    spec = DEFAULT_REGISTRY.get("Bollinger Breakout", {"period": 50, "multiplier": 1.0})
    return cast(list[dict[str, float]], spec.compute_vectorized(candles))[-1]


def _with_nan_close(candles: list[Candle], index: int) -> list[Candle]:
    changed = list(candles)
    original = changed[index]
    changed[index] = Candle(
        symbol=original.symbol,
        exchange=original.exchange,
        timeframe=original.timeframe,
        open_time=original.open_time,
        close_time=original.close_time,
        open=original.open,
        high=original.high,
        low=original.low,
        close=float("nan"),
        volume=original.volume,
        quote_volume=original.quote_volume,
        trade_count=original.trade_count,
    )
    return changed


def _upper_breakout_candles(nan_index: int | None) -> list[Candle]:
    upper = [
        Candle(
            symbol="BTCUSDT",
            exchange="binance",
            timeframe="4h",
            open_time=_BASE + timedelta(hours=4 * index),
            close_time=_BASE + timedelta(hours=4 * (index + 1)),
            open=200.5 + (index % 7),
            high=210.5 + (index % 7),
            low=190.5 + (index % 7),
            close=200.5 + (index % 7),
            volume=40.0,
            quote_volume=None,
            trade_count=None,
        )
        for index in range(60)
    ]
    return upper if nan_index is None else _with_nan_close(upper, nan_index)


def _crossing_candles() -> list[Candle]:
    """Fifty-one closes of 100.0, then 200.0 and 50.0: an upward then a downward break."""
    closes = [100.0] * 51 + [200.0, 50.0]
    return [
        Candle(
            symbol="BTCUSDT",
            exchange="binance",
            timeframe="1h",
            open_time=_BASE + timedelta(hours=index),
            close_time=_BASE + timedelta(hours=index + 1),
            open=close,
            high=close + 1.0,
            low=close - 1.0,
            close=close,
            volume=10.0,
            quote_volume=1_000.0,
            trade_count=5,
        )
        for index, close in enumerate(closes)
    ]


class _EmittingBreakoutProbeStrategy(_ProbeStrategy):
    """Declare EMA(9) and the new entry, and emit a signal at every decision."""

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.required_indicators = [
            {"name": "EMA", "params": {"period": 9}},
            dict(_BREAKOUT_DESCRIPTOR),
        ]
        return metadata


def _persisted_signals(
    indicators: IndicatorRegistry,
) -> tuple[list[PersistedSignal], list[PersistedSignal]]:
    """Return what one start and one poll stored and what they published."""
    values = _candles(11)
    feed = _Feed(values[:10])
    sink = _Sink()
    queue = _Queue()
    service = SignalGenerationService(feed, _manager(), sink, indicators=indicators, queue=queue)
    service.start(_config(), values[9].close_time)
    feed.values.append(values[10])
    service.poll(values[10].close_time)
    return list(sink.values), list(queue.values)


@pytest.mark.parametrize(
    "case",
    [
        "ok",
        "seed_nan",
        "poll_nan",
        "other_nan",
        "other_old_nan",
        "short",
        "aged_nan",
        "unchanged",
        "crossing",
        "retry_after_nan",
    ],
)
def test_live_bollinger_breakout_start_and_poll_paths(case: str) -> None:
    for probe in (_BreakoutProbeStrategy, _AgedBreakoutProbeStrategy, _UpperBreakoutProbeStrategy):
        probe.observed_indicators.clear()

    if case == "unchanged":
        breakout = DEFAULT_REGISTRY.get("Bollinger Breakout", {"period": 50, "multiplier": 1.0})
        without_entry = IndicatorRegistry()
        for spec in DEFAULT_REGISTRY.list():
            if spec.identifier != breakout.identifier:
                without_entry.register(spec)
        stored, published = _persisted_signals(DEFAULT_REGISTRY)
        assert len(stored) == 2
        assert len(published) == 2
        assert (stored, published) == _persisted_signals(without_entry)
        return

    if case == "retry_after_nan":
        # A failed poll leaves the service retrying the same candle and failing again,
        # and the next candle asks for a rewarm; nothing is stored or published in
        # between. A rewarm whose 51 seeded candles still hold the NaN candle fails, and
        # the first explicit rewarm whose seed has left it behind succeeds. A feed that
        # corrects the bad candle in place, and the runner that stops rewarming after a
        # failed rewarm, are service defects recorded separately and are not pinned here.
        #
        # Two steps depend on the new entry. `auto` resolves it before EMA(period=9), so
        # the poll message names it; with EMA(9) alone the message names EMA(period=9).
        # And EMA(9) alone warms up again at the 103rd candle boundary, so that rewarm
        # would already succeed instead of failing.
        values = _candles(105)
        bad = _with_nan_close(values, 52)
        feed = _Feed(values[:52])
        sink = _Sink()
        queue = _Queue()
        service = SignalGenerationService(
            feed, _manager(_EmittingBreakoutProbeStrategy), sink, queue=queue
        )
        service.start(_config(), values[51].close_time)
        assert (len(sink.values), len(queue.values)) == (1, 1)
        feed.values.append(bad[52])
        for _ in range(2):
            with pytest.raises(
                ValueError,
                match=(
                    r"indicator Bollinger Breakout\(multiplier=1\.0,period=50\) "
                    r"emitted a non-finite value"
                ),
            ):
                service.poll(values[52].close_time)
            assert (len(sink.values), len(queue.values)) == (1, 1)
        feed.values.append(values[53])
        with pytest.raises(SignalStateRecoveryRequired):
            service.poll(values[53].close_time)
        assert (len(sink.values), len(queue.values)) == (1, 1)

        with pytest.raises(ValueError, match="did not warm up"):
            service.rewarm(values[53].close_time)
        assert (len(sink.values), len(queue.values)) == (1, 1)

        feed.values.extend(values[54:105])
        # At the 103rd candle boundary the NaN candle sits 51 candles before the last
        # seeded candle, so the middle band before it is still NaN.
        with pytest.raises(ValueError, match="did not warm up"):
            service.rewarm(values[103].close_time)
        assert (len(sink.values), len(queue.values)) == (1, 1)
        service.rewarm(values[104].close_time)
        assert (len(sink.values), len(queue.values)) == (2, 2)
        return

    if case in {"other_nan", "other_old_nan"}:
        execution = _candles(240)
        upper = _upper_breakout_candles(59 if case == "other_nan" else 9)
        service = SignalGenerationService(
            _MultiTimeframeFeed(execution, upper),
            _manager(_UpperBreakoutProbeStrategy),
            _Sink(),
        )
        message = "non-finite" if case == "other_nan" else "did not warm up"
        with pytest.raises(ValueError, match=message):
            service.start(_config(), execution[-1].close_time)
        return

    if case == "aged_nan":
        values = _with_nan_close(_candles(61), 0)
        service = SignalGenerationService(
            _Feed(values), _manager(_AgedBreakoutProbeStrategy), _Sink()
        )
        service.start(_config(), values[-1].close_time)
        received = _AgedBreakoutProbeStrategy.observed_indicators[-1][_BREAKOUT_KEY_1H]
        assert received == _breakout_batch(values)
        return

    if case == "crossing":
        # The start decides index 51, whose close 200 breaks above the upper band
        # (the previous 50 closes were flat at 100), and the poll decides index 52,
        # whose close 50 breaks below the lower band of the window that holds the 200.
        values = _crossing_candles()
        feed = _Feed(values[:52])
        service = SignalGenerationService(feed, _manager(_BreakoutProbeStrategy), _Sink())
        service.start(_config(), values[51].close_time)
        started = _BreakoutProbeStrategy.observed_indicators[-1][_BREAKOUT_KEY_1H]
        assert started == _breakout_batch(values[:52])
        assert cast(dict[str, float], started)["breakout"] == 1.0
        feed.values.append(values[52])
        service.poll(values[52].close_time)
        polled = _BreakoutProbeStrategy.observed_indicators[-1][_BREAKOUT_KEY_1H]
        assert polled == _breakout_batch(values)
        assert cast(dict[str, float], polled)["breakout"] == -1.0
        return

    values = _candles(53)
    history = values[:51] if case == "short" else values[:52]
    if case == "seed_nan":
        history = _with_nan_close(history, 50)
    feed = _Feed(history)
    service = SignalGenerationService(feed, _manager(_BreakoutProbeStrategy), _Sink())

    if case == "short":
        with pytest.raises(
            ValueError,
            match=r"insufficient finalized history: requires 52, got 51",
        ):
            service.start(_config(), history[-1].close_time)
        return
    if case == "seed_nan":
        with pytest.raises(ValueError, match="did not warm up"):
            service.start(_config(), history[-1].close_time)
        return

    service.start(_config(), history[-1].close_time)
    started = _BreakoutProbeStrategy.observed_indicators[-1][_BREAKOUT_KEY_1H]
    assert started == _breakout_batch(history)
    if case == "poll_nan":
        feed.values.extend(_with_nan_close(values, 52)[52:])
        with pytest.raises(ValueError, match="non-finite"):
            service.poll(values[52].close_time)
        return

    feed.values.append(values[52])
    service.poll(values[52].close_time)
    polled = _BreakoutProbeStrategy.observed_indicators[-1][_BREAKOUT_KEY_1H]
    assert polled == _breakout_batch(values)


# --- issue #66: series history windows --------------------------------------------------------


class _StreamFeed(SignalDataFeed):
    """Serve any (symbol, timeframe) stream, and fail on demand for recovery tests."""

    def __init__(self, streams: Mapping[tuple[str, str], list[Candle]]) -> None:
        self.streams = {stream: list(candles) for stream, candles in streams.items()}
        self.fail_next: dict[tuple[str, str], int] = {}
        self.fail_history: dict[tuple[str, str], int] = {}

    def _maybe_fail(self, symbol: str, tf: str) -> None:
        remaining = self.fail_next.get((symbol, tf), 0)
        if remaining:
            self.fail_next[(symbol, tf)] = remaining - 1
            raise ConnectionError(f"transient read failure for {symbol} {tf}")

    def candles(self, symbol: str, tf: str, up_to: datetime) -> list[Candle]:
        self._maybe_fail(symbol, tf)
        remaining = self.fail_history.get((symbol, tf), 0)
        if remaining:
            self.fail_history[(symbol, tf)] = remaining - 1
            raise ConnectionError(f"transient history read failure for {symbol} {tf}")
        return [candle for candle in self.streams[(symbol, tf)] if candle.close_time <= up_to]

    def candles_after(
        self,
        symbol: str,
        tf: str,
        after: datetime,
        up_to: datetime,
    ) -> list[Candle]:
        self._maybe_fail(symbol, tf)
        return [
            candle
            for candle in self.streams[(symbol, tf)]
            if candle.open_time >= after and candle.close_time <= up_to
        ]

    def funding(self, symbol: str, at: datetime) -> Decimal:
        del symbol, at
        raise LookupError

    def mark_price(self, symbol: str, at: datetime) -> Decimal:
        del symbol, at
        raise LookupError


def _upper_candles(count: int, *, symbol: str = "BTCUSDT") -> list[Candle]:
    return [
        Candle(
            symbol=symbol,
            exchange="binance",
            timeframe="4h",
            open_time=_BASE + timedelta(hours=4 * index),
            close_time=_BASE + timedelta(hours=4 * (index + 1)),
            open=200.0 + index,
            high=201.0 + index,
            low=199.0 + index,
            close=200.5 + index,
            volume=40.0,
            quote_volume=None,
            trade_count=None,
        )
        for index in range(count)
    ]


class _TraceState:
    """Record every call the service makes on one series state, then delegate it."""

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
    from core_lib.series_resolution import ResolvedSeriesSpec, series_key

    original_state = ResolvedSeriesSpec.make_state
    original_paired = ResolvedSeriesSpec.make_paired_state
    original_check = SignalGenerationService._assert_finite_indicator

    def make_state(self: ResolvedSeriesSpec) -> object:
        return _TraceState(series_key(self.spec, self.timeframe), original_state(self), trace)

    def make_paired_state(self: ResolvedSeriesSpec) -> object:
        return _TraceState(series_key(self.spec, self.timeframe), original_paired(self), trace)

    def check(value: object, identifier: str) -> None:
        trace.append(("check", identifier))
        original_check(value, identifier)

    monkeypatch.setattr(ResolvedSeriesSpec, "make_state", make_state)
    monkeypatch.setattr(ResolvedSeriesSpec, "make_paired_state", make_paired_state)
    monkeypatch.setattr(SignalGenerationService, "_assert_finite_indicator", staticmethod(check))


class _TraceProbeStrategy(_ProbeStrategy):
    """Declare an execution, a 4h, and a paired series; record the keys received."""

    trace: ClassVar[list[tuple[object, ...]]] = []

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.required_indicators = [
            {"name": "EMA", "params": {"period": 9}},
            {"name": "EMA", "params": {"period": 9}, "timeframe": "4h"},
            {"name": "PAIRED_PROBE", "params": {}},
        ]
        metadata.min_history = 1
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


def _trace_streams(count: int) -> dict[tuple[str, str], list[Candle]]:
    execution = _candles(count)
    return {
        ("BTCUSDT", "1h"): execution,
        ("ETHUSDT", "1h"): [
            Candle(
                symbol="ETHUSDT",
                exchange=candle.exchange,
                timeframe="1h",
                open_time=candle.open_time,
                close_time=candle.close_time,
                open=candle.open + 200.0,
                high=candle.high + 200.0,
                low=candle.low + 200.0,
                close=candle.close + 200.0,
                volume=candle.volume,
                quote_volume=None,
                trade_count=None,
            )
            for candle in execution
        ],
        ("BTCUSDT", "4h"): _upper_candles(count // 4),
    }


def test_an_undeclared_session_keeps_the_baseline_series_call_trace(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pin every series call of a session that declares no history depth.

    The list was written by hand from the service as it stood before series history
    windows existed, and this test passed against that code unchanged.
    """
    trace: list[tuple[object, ...]] = []
    _trace_series_calls(monkeypatch, trace)
    _TraceProbeStrategy.trace = trace
    feed = _StreamFeed(_trace_streams(44))
    service = SignalGenerationService(
        feed,
        _manager(_TraceProbeStrategy),
        _Sink(),
        indicators=_paired_registry(),
    )
    config = SignalGenerationConfig(
        strategy_id=_STRATEGY_ID,
        symbol="BTCUSDT",
        reference_symbol="ETHUSDT",
        timeframe="1h",
        market_type=MarketType.FUTURES,
        mode=SignalMode.PAPER,
    )

    def hour(offset: int) -> datetime:
        return _BASE + timedelta(hours=offset)

    service.start(config, hour(42))
    service.poll(hour(43))
    service.poll(hour(44))

    ema_1h = "ema:period=9@1h"
    ema_4h = "ema:period=9@4h"
    paired = "paired_probe@1h"
    keys = (ema_4h, paired, ema_1h)
    assert trace == [
        ("seed", ema_1h, 9, hour(33), hour(41)),
        ("warmed_up", ema_1h),
        ("seed", ema_4h, 9, hour(4), hour(36)),
        ("update", ema_4h, hour(40)),
        ("check", "EMA(period=9)"),
        ("warmed_up", ema_4h),
        ("seed", paired, 1, hour(40), hour(40)),
        ("update", paired, hour(41)),
        ("check", "PAIRED_PROBE"),
        ("warmed_up", paired),
        ("update", ema_1h, hour(42)),
        ("check", "EMA(period=9)"),
        ("update", paired, hour(42)),
        ("check", "PAIRED_PROBE"),
        ("analyze", keys),
        ("update", ema_1h, hour(43)),
        ("check", "EMA(period=9)"),
        ("update", paired, hour(43)),
        ("check", "PAIRED_PROBE"),
        ("analyze", keys),
        ("update", ema_4h, hour(44)),
        ("check", "EMA(period=9)"),
        ("update", ema_1h, hour(44)),
        ("check", "EMA(period=9)"),
        ("update", paired, hour(44)),
        ("check", "PAIRED_PROBE"),
        ("analyze", keys),
    ]


# --- issue #66: series history windows in signal generation -----------------------------------


_PROBE = "history_probe@1h"
_BANDS = "bollinger_bands:multiplier=2,period=20@1h"


class _HistoryProbeState:
    """Count the bars a state has seen so a window shows how it was seeded and updated."""

    min_history = 3

    def __init__(self) -> None:
        self.seen = 0
        self.last: dict[str, float] = {}

    @property
    def warmed_up(self) -> bool:
        return self.seen >= 3

    def seed(self, candles: Sequence[Candle]) -> None:
        self.seen = len(candles)

    def update(self, candle: Candle) -> dict[str, float]:
        self.seen += 1
        self.last = {"close": candle.close, "seen": float(self.seen)}
        return self.last

    def current(self) -> dict[str, float]:
        return self.last


class _SpikeProbeState(_HistoryProbeState):
    """Leave the defined ``upper`` output undefined on a bar whose close is 500 or more."""

    def update(self, candle: Candle) -> dict[str, float]:
        super().update(candle)
        upper = candle.close if candle.close < 500.0 else math.nan
        self.last = {"upper": upper, "lower": candle.close}
        return self.last


class _NanProbeState(_HistoryProbeState):
    def update(self, candle: Candle) -> dict[str, float]:
        super().update(candle)
        self.last = {"upper": math.nan, "lower": candle.close}
        return self.last


def _probe_spec(name: str, state: type[_HistoryProbeState]) -> IndicatorSpec:
    return IndicatorSpec(
        name=name,
        params={},
        version="1.0.0",
        pinned_impl=f"test-only {name.lower()} state",
        min_history=3,
        category="statistics",
        required_inputs=(),
        _vectorized=lambda candles: [{"close": candle.close} for candle in candles],
        _state_factory=state,
    )


def _probe_registry() -> IndicatorRegistry:
    registry = _paired_registry()
    registry.register(_probe_spec("HISTORY_PROBE", _HistoryProbeState))
    registry.register(_probe_spec("SPIKE_PROBE", _SpikeProbeState))
    registry.register(_probe_spec("NAN_PROBE", _NanProbeState))
    return registry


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
            open_time=_BASE + timedelta(hours=index),
            close_time=_BASE + timedelta(hours=index + 1),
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


def _hour(offset: int) -> datetime:
    return _BASE + timedelta(hours=offset)


class _WindowProbeStrategy(_ProbeStrategy):
    """Declare ``DECLARATIONS``, record every input it receives, and stay silent.

    ``FAIL_AT`` names decision close times at which ``analyze`` raises once.
    """

    DECLARATIONS: ClassVar[list[dict[str, object]]] = []
    MIN_HISTORY: ClassVar[int] = 1
    FAIL_AT: ClassVar[list[datetime]] = []
    observed: ClassVar[list[dict[str, object]]] = []

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = _ProbeStrategy.get_metadata()
        metadata.required_indicators = [dict(item) for item in cls.DECLARATIONS]
        metadata.min_history = cls.MIN_HISTORY
        return metadata

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> TradingSignal | DecisionIntent | None:
        candle = market_data["candle"]
        assert isinstance(candle, Candle)
        if candle.close_time in type(self).FAIL_AT:
            type(self).FAIL_AT.remove(candle.close_time)
            raise RuntimeError(f"strategy failed at {candle.close_time.isoformat()}")
        type(self).observed.append(dict(market_data))
        return self.decide(candle, current_position)

    def decide(
        self, candle: Candle, current_position: Position | None
    ) -> TradingSignal | DecisionIntent | None:
        del candle, current_position
        return None


class _EmittingWindowProbeStrategy(_WindowProbeStrategy):
    """Return an old TradingSignal on every bar so each decision reaches the sink."""

    def decide(
        self, candle: Candle, current_position: Position | None
    ) -> TradingSignal | DecisionIntent | None:
        del current_position
        return TradingSignal(
            symbol=candle.symbol,
            timestamp=candle.close_time,
            confidence=0.8,
            price=candle.close,
            stop_loss=candle.close - 5.0,
            take_profit=candle.close + 10.0,
            market_type=MarketType.FUTURES,
            leverage=1,
            reason="probe-entry",
            metadata={},
        )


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
        self, candle: Candle, current_position: Position | None
    ) -> TradingSignal | DecisionIntent | None:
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
                "FAIL_AT": [],
                "observed": [],
                **attributes,
            },
        ),
    )


_PROBE_DECLARATION: dict[str, object] = {"name": "HISTORY_PROBE", "params": {}}


def _probe_session(
    adaptee: type[_WindowProbeStrategy],
    streams: Mapping[tuple[str, str], list[Candle]],
    *,
    sink: SignalSink | None = None,
) -> tuple[SignalGenerationService, _StreamFeed]:
    feed = _StreamFeed(streams)
    service = SignalGenerationService(
        feed,
        _manager(adaptee),
        _Sink() if sink is None else sink,
        indicators=_probe_registry(),
    )
    return service, feed


def _index_of(item: Mapping[str, object]) -> int:
    """Return the hourly index of the bar an input decided."""
    return (cast(Candle, item["candle"]).open_time - _BASE) // timedelta(hours=1)


def _window_of(item: Mapping[str, object], key: str = _PROBE) -> list[tuple[float, float]]:
    indicators = item["indicators"]
    assert isinstance(indicators, Mapping)
    window = indicators[key]
    assert isinstance(window, tuple)
    return [(float(element["close"]), float(element["seen"])) for element in window]


def _current_window(service: SignalGenerationService) -> list[tuple[float, float]]:
    """Read the window the session would pass now, without deciding a bar."""
    assembled = service._history_windows.strategy_indicators(service._series_values)
    return _window_of({"indicators": assembled})


def _basis(started: int, decided: int, *, skip: Sequence[int] = ()) -> list[tuple[float, float]]:
    """The probe window of depth 4 at bar ``decided`` of a session (re)started at ``started``.

    The session seeds three bars and updates three more before its first decision, so the
    bar it decided at start was the state's seventh.
    """
    bars = [index for index in range(decided + 1) if index not in skip]
    position = bars.index(started)
    seen = {index: 7 + offset - position for offset, index in enumerate(bars)}
    window = bars[-4:]
    return [(100.0 + index, float(seen[index])) for index in window]


def test_signal_generation_passes_the_backtest_history_window_on_the_run_timeframe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    declared = [{**_PROBE_DECLARATION, "history_depth": 4}]
    strategy = _window_strategy(declared)
    service, feed = _probe_session(strategy, {("BTCUSDT", "1h"): _probe_hours(16)})
    service.start(_config(), _hour(11))
    service.poll(_hour(12))
    service.poll(_hour(13))
    assert [_window_of(item) for item in strategy.observed] == [
        [(107.0, 4.0), (108.0, 5.0), (109.0, 6.0), (110.0, 7.0)],
        [(108.0, 5.0), (109.0, 6.0), (110.0, 7.0), (111.0, 8.0)],
        [(109.0, 6.0), (110.0, 7.0), (111.0, 8.0), (112.0, 9.0)],
    ]

    later = _window_strategy(declared)
    service, _ = _probe_session(later, {("BTCUSDT", "1h"): _probe_hours(30)})
    service.start(_config(), _hour(26))
    assert _window_of(later.observed[0]) == [
        (122.0, 4.0),
        (123.0, 5.0),
        (124.0, 6.0),
        (125.0, 7.0),
    ]

    short, _ = _probe_session(_window_strategy(declared), {("BTCUSDT", "1h"): _probe_hours(16)})
    with pytest.raises(ValueError, match="insufficient finalized history: requires 7, got 6"):
        short.start(_config(), _hour(6))

    manual = _window_strategy(declared, base=_ManualWindowProbeStrategy)
    service, _ = _probe_session(manual, {("BTCUSDT", "1h"): _probe_hours(40)})
    service.start(_config(), _hour(36))
    service.poll(_hour(37))
    assert isinstance(service._money_management, ManualMoneyManagement)
    assert sorted(spec.identifier for spec in service._specs) == [
        "ATR(period=14)",
        "HISTORY_PROBE",
    ]
    assert [_window_of(item) for item in manual.observed] == [
        [(132.0, 12.0), (133.0, 13.0), (134.0, 14.0), (135.0, 15.0)],
        [(133.0, 13.0), (134.0, 14.0), (135.0, 15.0), (136.0, 16.0)],
    ]
    short_manual, _ = _probe_session(
        _window_strategy(declared, base=_ManualWindowProbeStrategy),
        {("BTCUSDT", "1h"): _probe_hours(40)},
    )
    with pytest.raises(ValueError, match="insufficient finalized history: requires 15, got 14"):
        short_manual.start(_config(), _hour(14))

    volatilities: list[object] = []
    original = SignalGenerationService._materialize_decision

    def materialize(
        self: SignalGenerationService,
        decision: DecisionIntent,
        candle: Candle,
        indicators: Mapping[str, object],
    ) -> TradingSignal:
        volatilities.append(indicators["atr:period=14@1h"])
        return original(self, decision, candle, indicators)

    monkeypatch.setattr(SignalGenerationService, "_materialize_decision", materialize)
    # Closes move by 3 in absolute value every bar and each wick is 1, so the first true
    # range of a seed is 2 and every later one is 4: the ATR changes from bar to bar, and
    # the deciding ATR differs from every older warmed ATR.
    candles = _probe_hours(40, close=lambda index: 100.0 + index + 2.0 * (index % 3))
    entering = _window_strategy(declared, base=_ManualWindowProbeStrategy, ENTER_AT=_hour(36))
    service, _ = _probe_session(entering, {("BTCUSDT", "1h"): candles})
    cycle = service.start(_config(), _hour(36))
    assert cycle.signal is not None and cycle.signal.intent is SignalIntent.ENTER
    # The policy's ATR is seeded on indices 21 to 34 and updated once with the decision
    # bar, index 35. By hand: the seed mean is (2 + 13 * 4) / 14 = 27/7, and one update
    # with a true range of 4 gives 27/7 + (4 - 27/7) / 14 = 4 - 13/98.
    seeded, deciding = _hand_wilder_atr(candles[21:36], 14)
    assert (seeded, deciding) == pytest.approx((27 / 7, 4 - 13 / 98), rel=1e-12)
    assert seeded != deciding
    assert len(volatilities) == 1 and isinstance(volatilities[0], float)
    assert volatilities[0] == pytest.approx(deciding, rel=1e-12)
    assert volatilities[0] != pytest.approx(seeded, rel=1e-9)
    assert len(_window_of(entering.observed[0])) == 4

    legacy = _window_strategy(declared, base=_EmittingWindowProbeStrategy)
    service, _ = _probe_session(legacy, {("BTCUSDT", "1h"): _probe_hours(16)})
    assert service.start(_config(), _hour(11)).signal is not None
    assert _window_of(legacy.observed[0]) == _basis(10, 10)


def test_signal_generation_rebuilds_the_window_after_a_gap_or_backlog() -> None:
    declared = [{**_PROBE_DECLARATION, "history_depth": 4}]
    stream = ("BTCUSDT", "1h")

    strategy = _window_strategy(declared)
    service, feed = _probe_session(strategy, {stream: _probe_hours(11)})
    service.start(_config(), _hour(11))
    before = _current_window(service)
    assert before == _basis(10, 10)
    assert service.poll(_hour(11)).signal is None
    assert _current_window(service) == before and len(strategy.observed) == 1

    gap_cycle = service.poll(_hour(12))
    assert gap_cycle.signal is None and gap_cycle.gaps
    assert _current_window(service) == before and len(strategy.observed) == 1

    feed.streams[stream] = _probe_hours(13, skip=(11,))
    with pytest.raises(SignalStateRecoveryRequired):
        service.poll(_hour(13))
    service.rewarm(_hour(13))
    assert _window_of(strategy.observed[-1]) == [
        (108.0, 4.0),
        (109.0, 5.0),
        (110.0, 6.0),
        (112.0, 7.0),
    ]
    assert _current_window(service) == _basis(12, 12, skip=(11,))

    backlog = _window_strategy(declared)
    service, feed = _probe_session(backlog, {stream: _probe_hours(11)})
    service.start(_config(), _hour(11))
    feed.streams[stream] = _probe_hours(13)
    with pytest.raises(SignalStateRecoveryRequired, match="multiple unprocessed candles"):
        service.poll(_hour(13))
    service.rewarm(_hour(13))
    assert _window_of(backlog.observed[-1]) == _basis(12, 12)
    assert len(_window_of(backlog.observed[-1])) == 4


def _reuse_one_dictionary(self: _HistoryProbeState, candle: Candle) -> dict[str, float]:
    """Update like the probe but write into, and return, one dictionary per state."""
    self.seen += 1
    self.last.update({"close": candle.close, "seen": float(self.seen)})
    return self.last


def test_a_state_that_reuses_its_dictionary_cannot_change_earlier_signal_window_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(_HistoryProbeState, "update", _reuse_one_dictionary)
    strategy = _window_strategy([{**_PROBE_DECLARATION, "history_depth": 4}])
    service, _ = _probe_session(strategy, {("BTCUSDT", "1h"): _probe_hours(16)})
    service.start(_config(), _hour(11))
    service.poll(_hour(12))
    service.poll(_hour(13))
    assert [_window_of(item) for item in strategy.observed] == [
        [(107.0, 4.0), (108.0, 5.0), (109.0, 6.0), (110.0, 7.0)],
        [(108.0, 5.0), (109.0, 6.0), (110.0, 7.0), (111.0, 8.0)],
        [(109.0, 6.0), (110.0, 7.0), (111.0, 8.0), (112.0, 9.0)],
    ]


def test_a_signal_series_without_a_window_passes_the_very_object_its_state_returned(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An undeclared or depth-1 series on another timeframe keeps main's object rule."""
    returned: list[OrderedDict[str, float]] = []

    def ordered_update(self: _HistoryProbeState, candle: Candle) -> OrderedDict[str, float]:
        self.seen += 1
        value = OrderedDict(close=candle.close, seen=float(self.seen))
        returned.append(value)
        return value

    monkeypatch.setattr(_HistoryProbeState, "update", ordered_update)
    upper = "history_probe@4h"
    for declaration in (
        {**_PROBE_DECLARATION, "timeframe": "4h"},
        {**_PROBE_DECLARATION, "timeframe": "4h", "history_depth": 1},
    ):
        returned.clear()
        strategy = _window_strategy([declaration])
        service, feed = _probe_session(
            strategy,
            {("BTCUSDT", "1h"): _probe_hours(37), ("BTCUSDT", "4h"): _upper_candles(9)},
        )
        service.start(_config(), _hour(37))
        for count in (38, 39, 40, 41):
            feed.streams[("BTCUSDT", "1h")] = _probe_hours(count)
            feed.streams[("BTCUSDT", "4h")] = _upper_candles(count // 4)
            service.poll(_hour(count))
        received = [
            cast(Mapping[str, object], item["indicators"])[upper] for item in strategy.observed
        ]
        # Decisions closing at 37 to 39 read the start's update of the 4h bar closing at
        # 36; decisions closing at 40 and 41 read the update of the 4h bar closing at 40.
        assert len(returned) == 2 and len(received) == 5
        assert all(value is returned[0] for value in received[:3]), declaration
        assert all(value is returned[1] for value in received[3:]), declaration


class _FailOnceSink(_Sink):
    """Fail one store when armed; the decision before it has already moved the cursor."""

    def __init__(self) -> None:
        super().__init__()
        self.fail_at: set[datetime] = set()

    def store(self, signal: PersistedSignal) -> bool:
        if signal.candle.close_time in self.fail_at:
            self.fail_at.discard(signal.candle.close_time)
            raise ConnectionError("transient sink failure")
        return super().store(signal)


def _no_repeated_bar(window: list[tuple[float, float]]) -> bool:
    closes = [close for close, _ in window]
    return all(right > left for left, right in zip(closes, closes[1:], strict=False))


def test_the_runner_rewarms_a_windowed_session_after_each_recovery_exception(
    caplog: pytest.LogCaptureFixture,
) -> None:
    stream = ("BTCUSDT", "1h")
    strategy = _window_strategy(
        [{**_PROBE_DECLARATION, "history_depth": 4}], base=_EmittingWindowProbeStrategy
    )
    sink = _FailOnceSink()
    service, feed = _probe_session(strategy, {stream: _probe_hours(11)}, sink=sink)
    stop_event = Event()

    def serve(count: int, *, skip: Sequence[int] = ()) -> Callable[[], int]:
        def step() -> int:
            feed.streams[stream] = _probe_hours(count, skip=skip)
            return count

        return step

    def fail_analyze_at(index: int, count: int) -> Callable[[], int]:
        def step() -> int:
            strategy.FAIL_AT.append(_hour(index + 1))
            return serve(count)()

        return step

    def fail_history_read(count: int) -> Callable[[], int]:
        def step() -> int:
            feed.fail_history[stream] = 1
            return serve(count)()

        return step

    def fail_store_at(index: int, count: int) -> Callable[[], int]:
        def step() -> int:
            sink.fail_at.add(_hour(index + 1))
            return serve(count)()

        return step

    steps: list[Callable[[], int]] = [
        serve(13, skip=(11,)),  # a gap, then bar 12: recovery, rewarm at 12
        serve(15),  # bars 13 and 14 at once: recovery, rewarm at 14
        fail_analyze_at(15, 16),  # analyze fails at 15: the poll fails and leaves the mark
        serve(16),  # the mark asks for recovery: rewarm at 15
        serve(17),  # bar 16 is processed normally
        fail_history_read(19),  # backlog of 17 and 18; the rewarm's history read fails
        serve(19),  # the mark asks for recovery again: rewarm at 18
        fail_store_at(20, 21),  # backlog of 19 and 20; the rewarm stores 20 and fails after
        serve(22),  # one new bar, 21, is processed without a rewarm
        fail_store_at(23, 24),  # backlog of 22 and 23; the rewarm fails after its cursor moved
        serve(26),  # bars 24 and 25 at once: the old check asks for recovery, rewarm at 25
    ]

    class _Clock:
        def __init__(self) -> None:
            self.now = _hour(11).timestamp()

        def __call__(self) -> float:
            return self.now

        def sleep(self, delay: float) -> None:
            del delay
            if not steps:
                stop_event.set()
                return
            self.now = _hour(steps.pop(0)()).timestamp()

    clock = _Clock()
    runner = SignalPollingRunner(
        service, _config(), wall_clock=clock, sleep=clock.sleep, stop_event=stop_event
    )
    with caplog.at_level("INFO"):
        runner.run()

    decided = [_index_of(item) for item in strategy.observed]
    assert decided == [10, 12, 14, 15, 16, 18, 20, 21, 23, 25]
    starts = {10: 10, 12: 12, 14: 14, 15: 15, 16: 15, 18: 18, 20: 20, 21: 20, 23: 23, 25: 25}
    for item, index in zip(strategy.observed, decided, strict=True):
        skip = (11,) if index == 12 else ()
        assert _window_of(item) == _basis(starts[index], index, skip=skip), index
        assert _no_repeated_bar(_window_of(item))
    events = [record.getMessage() for record in caplog.records]
    assert events.count("signal_rewarm_failed") == 3
    assert events.count("signal_poll_rewarmed") == 5
    assert events.count("signal_poll_failed") == 1
    assert runner.metrics_snapshot().counters["gap_rewarmups"] == 8


def test_a_failed_poll_cannot_advance_a_window_twice() -> None:
    declared = [{**_PROBE_DECLARATION, "history_depth": 4}]
    stream = ("BTCUSDT", "1h")

    strategy = _window_strategy(declared, FAIL_AT=[_hour(12)])
    service, feed = _probe_session(strategy, {stream: _probe_hours(12)})
    service.start(_config(), _hour(11))
    with pytest.raises(RuntimeError, match="strategy failed"):
        service.poll(_hour(12))
    assert service._last_close == _hour(11)
    with pytest.raises(SignalStateRecoveryRequired, match="must be rewarmed before it can poll"):
        service.poll(_hour(12))
    service.rewarm(_hour(12))
    assert _window_of(strategy.observed[-1]) == _basis(11, 11)

    spiking = _window_strategy([*declared, {"name": "SPIKE_PROBE", "params": {}}])
    spike_path = _probe_hours(12, close=lambda index: 600.0 if index == 11 else 100.0 + index)
    service, _ = _probe_session(spiking, {stream: spike_path})
    service.start(_config(), _hour(11))
    with pytest.raises(ValueError, match="SPIKE_PROBE emitted a non-finite value"):
        service.poll(_hour(12))
    with pytest.raises(SignalStateRecoveryRequired, match="must be rewarmed before it can poll"):
        service.poll(_hour(12))

    sink = _FailOnceSink()
    emitting = _window_strategy(declared, base=_EmittingWindowProbeStrategy)
    service, feed = _probe_session(emitting, {stream: _probe_hours(12)}, sink=sink)
    service.start(_config(), _hour(11))
    sink.fail_at.add(_hour(12))
    with pytest.raises(ConnectionError, match="transient sink failure"):
        service.poll(_hour(12))
    assert service._window_recovery is None and service._last_close == _hour(12)
    feed.streams[stream] = _probe_hours(13)
    assert service.poll(_hour(13)).signal is not None
    assert _window_of(emitting.observed[-1]) == _basis(10, 12)
    sink.fail_at.add(_hour(14))
    feed.streams[stream] = _probe_hours(14)
    with pytest.raises(ConnectionError):
        service.poll(_hour(14))
    feed.streams[stream] = _probe_hours(16)
    with pytest.raises(SignalStateRecoveryRequired, match="multiple unprocessed candles"):
        service.poll(_hour(16))


def _retry_session(
    depth: int, *, sink: _FailOnceSink | None = None
) -> tuple[SignalGenerationService, _StreamFeed, type[_WindowProbeStrategy]]:
    strategy = _window_strategy(
        [
            {**_PROBE_DECLARATION, "history_depth": depth},
            {"name": "EMA", "params": {"period": 9}, "timeframe": "4h"},
        ],
        base=_EmittingWindowProbeStrategy,
    )
    service, feed = _probe_session(
        strategy,
        {("BTCUSDT", "1h"): _probe_hours(40), ("BTCUSDT", "4h"): _upper_candles(10)},
        sink=sink,
    )
    service.start(_config(), _hour(37))
    return service, feed, strategy


def test_a_failed_rewarm_of_a_windowed_session_can_be_retried() -> None:
    execution = ("BTCUSDT", "1h")
    upper = ("BTCUSDT", "4h")

    def windowed_after_failed_poll() -> tuple[
        SignalGenerationService, _StreamFeed, type[_WindowProbeStrategy], _FailOnceSink
    ]:
        sink = _FailOnceSink()
        service, feed, strategy = _retry_session(4, sink=sink)
        strategy.FAIL_AT.append(_hour(38))
        feed.streams[execution] = _probe_hours(41)
        with pytest.raises(RuntimeError, match="strategy failed"):
            service.poll(_hour(38))
        return service, feed, strategy, sink

    for failing_stream in (execution, upper):
        service, feed, strategy, _ = windowed_after_failed_poll()
        feed.fail_history[failing_stream] = 1
        with pytest.raises(ConnectionError):
            service.rewarm(_hour(38))
        if failing_stream == execution:
            assert service._config is None
        else:
            assert service._config is not None and service._last_close is None
        with pytest.raises(SignalStateRecoveryRequired, match="must be rewarmed"):
            service.poll(_hour(38))
        service.rewarm(_hour(38))
        assert _window_of(strategy.observed[-1]) == _basis(37, 37)

    service, feed, strategy, _ = windowed_after_failed_poll()
    strategy.FAIL_AT.append(_hour(38))
    with pytest.raises(RuntimeError, match="strategy failed"):
        service.rewarm(_hour(38))
    with pytest.raises(SignalStateRecoveryRequired, match="must be rewarmed"):
        service.poll(_hour(38))
    service.rewarm(_hour(38))
    assert _window_of(strategy.observed[-1]) == _basis(37, 37)

    for new_bars in (1, 2, 0):
        service, feed, strategy, sink = windowed_after_failed_poll()
        sink.fail_at.add(_hour(38))
        with pytest.raises(ConnectionError, match="transient sink failure"):
            service.rewarm(_hour(38))
        assert service._window_recovery is None and service._last_close == _hour(38)
        feed.streams[execution] = _probe_hours(38 + new_bars)
        boundary = _hour(38 + new_bars)
        if new_bars == 1:
            assert service.poll(boundary).signal is not None
            assert _window_of(strategy.observed[-1]) == _basis(37, 38)
        elif new_bars == 2:
            with pytest.raises(SignalStateRecoveryRequired, match="multiple unprocessed"):
                service.poll(boundary)
            service.rewarm(boundary)
            assert _window_of(strategy.observed[-1]) == _basis(39, 39)
        else:
            before = _current_window(service)
            assert service.poll(boundary).signal is None
            assert _current_window(service) == before

    # A session without a window keeps today's behavior after the same failures.
    for failing_stream, message in (
        (execution, "signal generation session is not started"),
        (upper, "signal generation session has no processed candle"),
    ):
        service, feed, _ = _retry_session(1)
        feed.fail_history[failing_stream] = 1
        with pytest.raises(ConnectionError):
            service.rewarm(_hour(37))
        assert service._window_recovery is None
        with pytest.raises(RuntimeError, match=message):
            service.poll(_hour(38))
    for new_bars in (1, 2):
        sink = _FailOnceSink()
        service, feed, _ = _retry_session(1, sink=sink)
        sink.fail_at.add(_hour(37))
        with pytest.raises(ConnectionError):
            service.rewarm(_hour(37))
        feed.streams[execution] = _probe_hours(37 + new_bars)
        if new_bars == 1:
            assert service.poll(_hour(38)).signal is not None
        else:
            with pytest.raises(SignalStateRecoveryRequired, match="multiple unprocessed"):
                service.poll(_hour(39))


def test_signal_generation_refuses_a_history_depth_on_another_timeframe() -> None:
    streams = {("BTCUSDT", "1h"): _probe_hours(40), ("BTCUSDT", "4h"): _upper_candles(10)}
    ema = {"name": "EMA", "params": {"period": 9}}
    for timeframe in ("4h", "60m"):
        service, _ = _probe_session(
            _window_strategy([{**ema, "timeframe": timeframe, "history_depth": 2}]), streams
        )
        with pytest.raises(
            ValueError, match="signal generation passes a history window only for series on 1h"
        ):
            service.start(_config(), _hour(37))
        assert service._config is None
    service, _ = _probe_session(
        _window_strategy([{**ema, "timeframe": "15m", "history_depth": 2}]), streams
    )
    with pytest.raises(ValueError, match="at least as long as 1h"):
        service.start(_config(), _hour(37))
    upper = _window_strategy([{**ema, "timeframe": "4h"}])
    service, _ = _probe_session(upper, streams)
    service.start(_config(), _hour(37))
    indicators = cast(Mapping[str, object], upper.observed[0]["indicators"])
    assert isinstance(indicators["ema:period=9@4h"], float)


def test_signal_generation_refuses_a_paired_history_depth() -> None:
    service, _ = _probe_session(
        _window_strategy([{"name": "PAIRED_PROBE", "params": {}, "history_depth": 2}]),
        _trace_streams(44),
    )
    config = SignalGenerationConfig(
        strategy_id=_STRATEGY_ID,
        symbol="BTCUSDT",
        reference_symbol="ETHUSDT",
        timeframe="1h",
        market_type=MarketType.FUTURES,
        mode=SignalMode.PAPER,
    )
    with pytest.raises(ValueError, match="two symbols"):
        service.start(config, _hour(42))


def test_a_longer_timeframe_depth_one_start_keeps_its_seed_slice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    trace: list[tuple[object, ...]] = []
    _trace_series_calls(monkeypatch, trace)
    upper = _upper_candles(10)
    strategy = _window_strategy([{"name": "EMA", "params": {"period": 9}, "timeframe": "4h"}])
    service, _ = _probe_session(
        strategy, {("BTCUSDT", "1h"): _probe_hours(40), ("BTCUSDT", "4h"): upper}
    )
    service.start(_config(), _hour(38))
    closed = [candle for candle in upper if candle.close_time <= _hour(38)]
    key = "ema:period=9@4h"
    assert trace[:2] == [
        ("seed", key, len(closed) - 1, closed[0].close_time, closed[-2].close_time),
        ("update", key, closed[-1].close_time),
    ]
    batch = DEFAULT_REGISTRY.get("EMA", {"period": 9}).compute_vectorized(closed)
    indicators = cast(Mapping[str, object], strategy.observed[0]["indicators"])
    assert indicators[key] == batch[-1]


def test_the_signal_window_guard_stops_before_the_strategy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from core_lib.series import SeriesHistoryWindows

    original = SeriesHistoryWindows.append
    for fault, message in (
        ("skip", "out of step"),
        ("copy", "out of step"),
        ("twice", "does not follow"),
    ):
        armed = {"on": False}

        def append(
            self: SeriesHistoryWindows,
            key: str,
            source_close: datetime,
            value: object,
            fault: str = fault,
            armed: dict[str, bool] = armed,
        ) -> None:
            if not armed["on"] or key != _PROBE:
                original(self, key, source_close, value)  # type: ignore[arg-type]
                return
            if fault == "skip":
                return
            if fault == "copy":
                original(self, key, source_close, dict(cast(Mapping[str, float], value)))
                return
            original(self, key, source_close, value)  # type: ignore[arg-type]
            original(self, key, source_close, value)  # type: ignore[arg-type]

        monkeypatch.setattr(SeriesHistoryWindows, "append", append)
        strategy = _window_strategy([{**_PROBE_DECLARATION, "history_depth": 4}])
        service, _ = _probe_session(strategy, {("BTCUSDT", "1h"): _probe_hours(12)})
        service.start(_config(), _hour(11))
        armed["on"] = True
        with pytest.raises(RuntimeError, match=message):
            service.poll(_hour(12))
        assert len(strategy.observed) == 1
        assert service._last_close == _hour(11)
        assert service._window_recovery is not None
        monkeypatch.undo()


def test_a_flat_band_in_a_signal_window_is_accepted_like_the_engine() -> None:
    bands = _window_strategy(
        [
            {
                "name": "Bollinger Bands",
                "params": {"period": 20, "multiplier": 2.0},
                "history_depth": 3,
            }
        ]
    )
    flat_then_moving = _probe_hours(32, close=lambda index: 100.0 if index < 30 else 71.0 + index)
    service, _ = _probe_session(bands, {("BTCUSDT", "1h"): flat_then_moving})
    service.start(_config(), _hour(31))
    window = cast(Mapping[str, tuple[Mapping[str, float], ...]], bands.observed[0]["indicators"])[
        _BANDS
    ]
    assert [math.isnan(element["percent_b"]) for element in window] == [True, True, False]

    nan = _window_strategy([{"name": "NAN_PROBE", "params": {}, "history_depth": 3}])
    service, _ = _probe_session(nan, {("BTCUSDT", "1h"): _probe_hours(16)})
    with pytest.raises(ValueError, match="NAN_PROBE emitted a non-finite value"):
        service.start(_config(), _hour(11))


def _hand_wilder_atr(candles: Sequence[Candle], period: int) -> list[float]:
    """Return Wilder ATR written out by hand, without core_lib's ATR state.

    True Range is high minus low on the first candle; after it, the largest of high minus
    low and the absolute distances of the high and the low from the previous close. The
    first ATR is the plain mean of the first ``period`` true ranges, and each later ATR
    moves one ``period``-th of the way from the previous ATR to the new true range. One
    value is returned for each candle from the ``period``-th on.
    """
    true_ranges: list[float] = []
    previous_close: float | None = None
    for candle in candles:
        if previous_close is None:
            true_ranges.append(candle.high - candle.low)
        else:
            true_ranges.append(
                max(
                    candle.high - candle.low,
                    abs(candle.high - previous_close),
                    abs(candle.low - previous_close),
                )
            )
        previous_close = candle.close
    average = sum(true_ranges[:period]) / period
    values = [average]
    for true_range in true_ranges[period:]:
        average = average + (true_range - average) / period
        values.append(average)
    return values


def test_a_signal_policy_reads_the_deciding_value_of_a_series_the_strategy_reads_as_a_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Signal generation's counterpart of the Engine test of the same rule.

    The strategy declares the manual policy's ATR at depth 3. The strategy receives the
    window, and the policy sizes and protects the entry from the deciding bar's ATR.
    """
    atr_key = "atr:period=14@1h"
    volatilities: list[object] = []
    original = SignalGenerationService._materialize_decision

    def materialize(
        self: SignalGenerationService,
        decision: DecisionIntent,
        candle: Candle,
        indicators: Mapping[str, object],
    ) -> TradingSignal:
        volatilities.append(indicators[atr_key])
        return original(self, decision, candle, indicators)

    monkeypatch.setattr(SignalGenerationService, "_materialize_decision", materialize)
    # Record what the policy itself is handed and what it returns, so the test sees the
    # ATR that sets the stop rather than only the value offered to the handoff.
    markets: list[MarketSnapshot] = []
    plans: list[MoneyManagementPlan] = []
    original_plan_entry = ManualMoneyManagement.plan_entry

    def plan_entry(
        self: ManualMoneyManagement,
        decision: DecisionIntent,
        market: MarketSnapshot,
        account: AccountRiskSnapshot,
        global_limits: RiskLimits,
    ) -> MoneyManagementPlan:
        markets.append(market)
        plan = original_plan_entry(self, decision, market, account, global_limits)
        plans.append(plan)
        return plan

    monkeypatch.setattr(ManualMoneyManagement, "plan_entry", plan_entry)
    candles = _probe_hours(40, close=lambda index: 100.0 + index + 2.0 * (index % 3))
    strategy = _window_strategy(
        [{"name": "ATR", "params": {"period": 14}, "history_depth": 3}],
        base=_ManualWindowProbeStrategy,
        ENTER_AT=_hour(36),
    )
    service, _ = _probe_session(strategy, {("BTCUSDT", "1h"): candles})
    cycle = service.start(_config(), _hour(36))
    assert isinstance(service._money_management, ManualMoneyManagement)
    assert [(spec.identifier, spec.history_depth) for spec in service._specs] == [
        ("ATR(period=14)", 3)
    ]
    assert cycle.signal is not None and cycle.signal.intent is SignalIntent.ENTER

    # The session seeds 14 bars (indices 19 to 32) and updates bars 33 and 34 before the
    # decision bar, index 35. The expected ATRs are computed by hand, not by core_lib.
    expected = tuple(_hand_wilder_atr(candles[19:36], 14)[1:])
    # Cross-check of the hand arithmetic: closes move by 3 every bar and each wick is 1,
    # so the first seed true range is 2 and every later one is 4. The seed mean is
    # 54/14 = 27/7, and n bars later the ATR is 4 - (1/7) * (13/14) ** n.
    assert expected == pytest.approx((4 - 13 / 98, 4 - 169 / 1372, 4 - 2197 / 19208), rel=1e-12)
    assert len(set(expected)) == 3
    window = cast(Mapping[str, object], strategy.observed[0]["indicators"])[atr_key]
    assert isinstance(window, tuple)
    assert window == pytest.approx(expected, rel=1e-12)
    assert len(volatilities) == 1 and isinstance(volatilities[0], float)
    assert volatilities[0] == pytest.approx(expected[-1], rel=1e-12)
    assert volatilities[0] == window[-1]
    money = cast(Mapping[str, object], cycle.signal.signal.metadata["money_management"])
    assert money["volatility"] == pytest.approx(expected[-1], rel=1e-12)

    # The policy itself must be handed the deciding bar's ATR, not an older window element.
    assert len(markets) == 1 and len(plans) == 1
    market = markets[0]
    assert market.volatility == pytest.approx(expected[-1], rel=1e-12)
    assert market.volatility_name == atr_key
    assert market.volatility_timestamp == _hour(36)
    # The deciding bar is index 35: close 100 + 35 + 2 * (35 % 3) = 139.
    assert candles[35].close_time == _hour(36) and candles[35].close == 139.0
    assert market.reference_price == 139.0
    # With the manual defaults (ATR stop multiple 2, reward-to-risk 2) a long entry's stop
    # sits 2 ATR below the close and its target 4 ATR above it, from the deciding ATR.
    assert money["resolved_config"] == {
        "mode": "manual",
        "leverage": 1,
        "reward_risk": 2.0,
        "atr_stop_multiple": 2.0,
    }
    hand_stop = 139.0 - 2.0 * expected[-1]
    hand_target = 139.0 + 4.0 * expected[-1]
    assert plans[0].stop_loss == pytest.approx(hand_stop, rel=1e-12)
    assert plans[0].take_profit == pytest.approx(hand_target, rel=1e-12)
    assert cycle.signal.signal.stop_loss == pytest.approx(hand_stop, rel=1e-12)
    assert cycle.signal.signal.take_profit == pytest.approx(hand_target, rel=1e-12)


def test_a_run_timeframe_signal_series_without_a_window_passes_the_very_object_its_state_returned(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An undeclared or depth-1 series on the run timeframe keeps main's object rule."""
    returned: list[OrderedDict[str, float]] = []

    def ordered_update(self: _HistoryProbeState, candle: Candle) -> OrderedDict[str, float]:
        self.seen += 1
        value = OrderedDict(close=candle.close, seen=float(self.seen))
        returned.append(value)
        return value

    monkeypatch.setattr(_HistoryProbeState, "update", ordered_update)
    stream = ("BTCUSDT", "1h")
    for declaration in (_PROBE_DECLARATION, {**_PROBE_DECLARATION, "history_depth": 1}):
        returned.clear()
        strategy = _window_strategy([declaration])
        service, feed = _probe_session(strategy, {stream: _probe_hours(11)})
        service.start(_config(), _hour(11))
        for count in (12, 13):
            feed.streams[stream] = _probe_hours(count)
            service.poll(_hour(count))
        received = [
            cast(Mapping[str, object], item["indicators"])[_PROBE] for item in strategy.observed
        ]
        # The start only seeds this series, so the three updates are the decisions' bars.
        assert len(returned) == 3 and len(received) == 3, declaration
        assert all(type(value) is OrderedDict for value in received), declaration
        assert all(
            value is state_value for value, state_value in zip(received, returned, strict=True)
        ), declaration
        assert [cast(Mapping[str, float], value)["close"] for value in received] == [
            110.0,
            111.0,
            112.0,
        ], declaration


def test_a_depth_one_signal_series_keeps_refusing_an_undefined_output() -> None:
    """Only a windowed series takes the Engine's rule for an output the registry leaves undefined.

    A flat Bollinger band leaves ``percent_b`` undefined. At depth 1 signal generation keeps
    its stricter check and refuses the bar; at depth 2 the window accepts it as a backtest does.
    """
    flat = _probe_hours(32, close=lambda index: 100.0)
    declaration: dict[str, object] = {
        "name": "Bollinger Bands",
        "params": {"period": 20, "multiplier": 2.0},
    }

    for depth_one in (declaration, {**declaration, "history_depth": 1}):
        strategy = _window_strategy([depth_one])
        service, _ = _probe_session(strategy, {("BTCUSDT", "1h"): flat})
        with pytest.raises(ValueError, match="emitted a non-finite value"):
            service.start(_config(), _hour(30))
        assert strategy.observed == []

    windowed = _window_strategy([{**declaration, "history_depth": 2}])
    service, _ = _probe_session(windowed, {("BTCUSDT", "1h"): flat})
    service.start(_config(), _hour(30))
    window = cast(
        Mapping[str, tuple[Mapping[str, float], ...]], windowed.observed[0]["indicators"]
    )[_BANDS]
    assert len(window) == 2
    assert all(math.isnan(element["percent_b"]) for element in window)
