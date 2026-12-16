"""Verify the finalized-candle vertical slice with core-lib implementations."""

from __future__ import annotations

import inspect
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from threading import Event
from typing import ClassVar, cast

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
