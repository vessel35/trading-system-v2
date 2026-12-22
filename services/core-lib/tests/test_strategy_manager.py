"""Verify fake-Adaptee registration, creation sequence, and lifecycle."""

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import ClassVar, cast

import core_lib.strategy.manager as strategy_manager_module
import core_lib.strategy.reconciliation as strategy_reconciliation_module
import pytest
from core_lib.money_management import (
    AccountRiskSnapshot,
    MarketSnapshot,
    MoneyManagementBase,
    MoneyManagementPlan,
    PolicyIndicatorRequirement,
    RiskLimits,
    policy_settings,
)
from core_lib.ports import StrategyRegistry
from core_lib.strategy import (
    AdapterManager,
    FieldSpec,
    InProcessStrategyRegistry,
    MoneyManagementSupport,
    ParameterSchema,
    ResolvedConfig,
    StrategyAdapter,
    StrategyDecisionContract,
    StrategyImplementationIdentity,
    StrategyMetadata,
    StrategyProfile,
    StrategyReconciliationState,
)
from core_lib.types import DecisionIntent, Position, TradingSignal


@dataclass(frozen=True, slots=True)
class _ManualFixturePolicy(MoneyManagementBase):
    leverage: int = 1

    id: ClassVar[str] = "manual"
    version: ClassVar[str] = "test"

    def required_indicators(self) -> tuple[PolicyIndicatorRequirement, ...]:
        return ()

    def resolved_config(self) -> Mapping[str, object]:
        return {"mode": self.id, "leverage": self.leverage}

    def plan_entry(
        self,
        decision: DecisionIntent,
        market: MarketSnapshot,
        account: AccountRiskSnapshot,
        global_limits: RiskLimits,
    ) -> MoneyManagementPlan:
        del decision, market, account, global_limits
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class _TurtleFixturePolicy(_ManualFixturePolicy):
    id: ClassVar[str] = "turtle"
    requires_signal_exit: ClassVar[bool] = True


_POLICIES = {"manual": _ManualFixturePolicy, "turtle": _TurtleFixturePolicy}


class FakeAdaptee:
    """Minimal stateless Adaptee used to verify platform orchestration only."""

    events: ClassVar[list[str]] = []

    def __init__(self, config: ResolvedConfig) -> None:
        self.events.append("init")
        self.config = config

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        cls.events.append("metadata")
        return StrategyMetadata(
            required_indicators=[{"name": "EMA", "params": {"period": 21}}],
            min_history=55,
            supported_timeframes=["1h"],
            profile=StrategyProfile(
                id="fake-profile",
                family="breakout",
                bar="1h",
                expected_win_rate=(0.3, 0.6),
                expected_payoff=(1.5, 3.0),
                tail_shape="right_fat",
                holding_horizon="multi_day",
                primary_metric="calmar",
                risk_adjusted_pref="sortino",
                profit_structure_to_preserve="large_winners",
                envelope_tolerance=0.1,
                envelope_status="provisional",
            ),
        )

    @classmethod
    def get_parameter_schema(cls) -> ParameterSchema:
        cls.events.append("schema")
        return ParameterSchema(
            fields={
                "fast": FieldSpec(type="integer", range=(1, 20), required=True),
                "slow": FieldSpec(type="integer", default=30, range=(2, 100)),
            },
            cross_validators=(cls._validate_periods,),
        )

    @classmethod
    def _validate_periods(cls, params: Mapping[str, object]) -> None:
        cls.events.append("cross")
        fast = params["fast"]
        slow = params["slow"]
        if not isinstance(fast, int) or not isinstance(slow, int):
            raise TypeError("periods must be integers")
        if fast >= slow:
            raise ValueError("fast must be less than slow")

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> TradingSignal | None:
        del market_data, current_position
        return None


class FakeCatalog(StrategyRegistry):
    """In-memory stand-in for the injected external StrategyRegistry port."""

    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.rows: dict[str, dict[str, object]] = {}

    def add_active_fake(self, strategy_id: str = "fake-breakout") -> None:
        self.rows[strategy_id] = {
            "strategy_id": strategy_id,
            "class_name": FakeAdaptee.__name__,
            "module_path": FakeAdaptee.__module__,
            "is_active": True,
            "is_deprecated": False,
        }

    def get(self, strategy_id: str) -> dict[str, object]:
        self.events.append("catalog_get")
        try:
            return dict(self.rows[strategy_id])
        except KeyError as error:
            raise KeyError(strategy_id) from error

    def list(self) -> list[dict[str, object]]:
        return [dict(row) for row in self.rows.values()]

    def register(self, strategy_id: str, meta: dict[str, object]) -> None:
        self.events.append("catalog_register")
        self.rows[strategy_id] = {"strategy_id": strategy_id, **meta}


class MoneyManagedAdaptee(FakeAdaptee):
    """Declare a bounded policy surface for runtime-composition tests."""

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.decision_contract = StrategyDecisionContract.DECISION_INTENT
        metadata.money_management = MoneyManagementSupport(
            supported=("manual",),
            default="manual",
            supports_external_stop=True,
            supports_external_take_profit=True,
            supports_signal_exit=True,
        )
        return metadata


class TargetUnmanagedAdaptee(FakeAdaptee):
    """Declare the target decision contract without attaching a policy."""

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.decision_contract = StrategyDecisionContract.DECISION_INTENT
        return metadata


class LegacyMoneyManagedAdaptee(FakeAdaptee):
    """Try to attach a policy after constructing default legacy metadata."""

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.money_management = MoneyManagementSupport(
            supported=("manual",),
            default="manual",
            supports_external_stop=True,
            supports_external_take_profit=True,
            supports_signal_exit=True,
        )
        return metadata


class ReconciliationReadProbe(FakeAdaptee):
    """Allow registration, then count or fail the request-time metadata read."""

    metadata_calls: ClassVar[int] = 0
    failure: ClassVar[BaseException | None] = None

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        cls.metadata_calls += 1
        if cls.failure is not None:
            raise cls.failure
        return super().get_metadata()


def make_manager() -> tuple[AdapterManager, InProcessStrategyRegistry, FakeCatalog]:
    plugins = InProcessStrategyRegistry()
    plugins.register("fake-breakout", FakeAdaptee)
    FakeAdaptee.events.clear()
    catalog = FakeCatalog(FakeAdaptee.events)
    catalog.add_active_fake()
    return AdapterManager(catalog, plugins, money_management_policies=_POLICIES), plugins, catalog


def test_adapter_manager_requires_an_explicit_policy_mapping() -> None:
    plugins = InProcessStrategyRegistry()
    with pytest.raises(TypeError):
        AdapterManager(FakeCatalog([]), plugins)  # type: ignore[call-arg]


def _manager_for(adaptee: type[FakeAdaptee]) -> AdapterManager:
    strategy_id = "contract-fixture"
    plugins = InProcessStrategyRegistry()
    plugins.register(strategy_id, adaptee)
    catalog = FakeCatalog([])
    catalog.rows[strategy_id] = {
        "strategy_id": strategy_id,
        "class_name": adaptee.__name__,
        "module_path": adaptee.__module__,
        "is_active": True,
        "is_deprecated": False,
    }
    return AdapterManager(catalog, plugins, money_management_policies=_POLICIES)


def _policy_registration(
    policy: type[MoneyManagementBase],
    *,
    is_active: bool = True,
) -> dict[str, object]:
    return {
        "mode": policy.id,
        "class_name": policy.__name__,
        "module_path": policy.__module__,
        "settings_names": sorted(policy_settings(policy)),
        "is_active": is_active,
        "is_deprecated": False,
    }


def test_strategy_metadata_defaults_to_the_legacy_decision_contract() -> None:
    assert FakeAdaptee.get_metadata().decision_contract is StrategyDecisionContract.TRADING_SIGNAL


@pytest.mark.parametrize(
    ("adaptee", "has_policy"),
    [
        (FakeAdaptee, False),
        (TargetUnmanagedAdaptee, False),
        (MoneyManagedAdaptee, True),
    ],
)
def test_runtime_accepts_the_three_valid_decision_contract_policy_pairs(
    adaptee: type[FakeAdaptee],
    has_policy: bool,
) -> None:
    runtime = _manager_for(adaptee).create_runtime(
        "contract-fixture",
        {"strategy_id": "contract-fixture", "params": {"fast": 10}},
        {"mode": "manual"},
    )

    assert (runtime.money_management is not None) is has_policy


def test_policy_attachment_rejects_mutated_legacy_metadata() -> None:
    with pytest.raises(ValueError, match="declares TradingSignal"):
        _manager_for(LegacyMoneyManagedAdaptee).create_runtime(
            "contract-fixture",
            {"strategy_id": "contract-fixture", "params": {"fast": 10}},
            {"mode": "manual"},
        )


def test_in_process_registration_is_deterministic_and_rejects_duplicates() -> None:
    _, plugins, _ = make_manager()
    assert plugins.list() == ["fake-breakout"]
    assert plugins.get("fake-breakout") is FakeAdaptee
    with pytest.raises(ValueError, match="already registered"):
        plugins.register("fake-breakout", FakeAdaptee)


def test_create_sequence_is_catalog_schema_resolve_then_constructor() -> None:
    manager, _, _ = make_manager()
    adapter = manager.create(
        "fake-breakout",
        {"strategy_id": "fake-breakout", "params": {"fast": 10}},
    )
    assert isinstance(adapter, StrategyAdapter)
    assert isinstance(adapter, FakeAdaptee)
    assert adapter.config.params == {"fast": 10, "slow": 30}
    # The Adaptee metadata is read right after the catalog lookup so a registration
    # that disagrees with the class it names is refused before any work is done.
    assert FakeAdaptee.events == ["catalog_get", "metadata", "schema", "cross", "init"]
    assert adapter.analyze({}, None) is None


def test_create_rejects_argument_and_raw_config_strategy_id_mismatch() -> None:
    manager, _, _ = make_manager()
    with pytest.raises(ValueError, match="does not match"):
        manager.create(
            "fake-breakout",
            {"strategy_id": "another-strategy", "params": {"fast": 10}},
        )


def test_lifecycle_activates_and_deactivates_only_created_adaptees() -> None:
    manager, _, _ = make_manager()
    manager.create(
        "fake-breakout",
        {"strategy_id": "fake-breakout", "params": {"fast": 10}},
    )
    assert manager.is_active("fake-breakout") is False
    manager.activate("fake-breakout")
    assert manager.is_active("fake-breakout") is True
    manager.deactivate("fake-breakout")
    assert manager.is_active("fake-breakout") is False
    with pytest.raises(KeyError, match="has not been created"):
        manager.activate("missing")


def test_catalog_access_is_delegated_and_inactive_rows_cannot_execute() -> None:
    manager, _, catalog = make_manager()
    assert manager.list_registered() == ["fake-breakout"]
    manager.register("fake-breakout", {"class_name": FakeAdaptee.__name__})
    assert FakeAdaptee.events == ["catalog_register"]

    catalog.rows["fake-breakout"]["is_active"] = False
    with pytest.raises(ValueError, match="inactive"):
        manager.create(
            "fake-breakout",
            {"strategy_id": "fake-breakout", "params": {"fast": 10}},
        )


def test_runtime_composes_only_a_strategy_supported_money_policy() -> None:
    events: list[str] = []
    plugins = InProcessStrategyRegistry()
    plugins.register("money-breakout", MoneyManagedAdaptee)
    catalog = FakeCatalog(events)
    catalog.rows["money-breakout"] = {
        "strategy_id": "money-breakout",
        "class_name": MoneyManagedAdaptee.__name__,
        "module_path": MoneyManagedAdaptee.__module__,
        "is_active": True,
        "is_deprecated": False,
    }
    manager = AdapterManager(catalog, plugins, money_management_policies=_POLICIES)
    runtime = manager.create_runtime(
        "money-breakout",
        {"strategy_id": "money-breakout", "params": {"fast": 10}},
        {"mode": "manual", "leverage": 3},
    )
    assert isinstance(runtime.strategy, MoneyManagedAdaptee)
    assert runtime.money_management is not None
    assert runtime.money_management.id == "manual"

    with pytest.raises(ValueError, match="does not support"):
        manager.create_runtime(
            "money-breakout",
            {"strategy_id": "money-breakout", "params": {"fast": 10}},
            {"mode": "turtle"},
        )


def test_runtime_refuses_an_inactive_registered_money_management_mode() -> None:
    strategy_id = "money-breakout"
    plugins = InProcessStrategyRegistry()
    plugins.register(strategy_id, MoneyManagedAdaptee)
    catalog = FakeCatalog([])
    catalog.rows[strategy_id] = {
        "strategy_id": strategy_id,
        "class_name": MoneyManagedAdaptee.__name__,
        "module_path": MoneyManagedAdaptee.__module__,
        "is_active": True,
        "is_deprecated": False,
    }
    manager = AdapterManager(
        catalog,
        plugins,
        money_management_policies=_POLICIES,
        money_management_registrations=[
            _policy_registration(_ManualFixturePolicy, is_active=False)
        ],
    )

    with pytest.raises(ValueError, match="money-management mode 'manual'.*inactive"):
        manager.create_runtime(
            strategy_id,
            {"strategy_id": strategy_id, "params": {"fast": 10}},
            {"mode": "manual"},
        )


def test_runtime_preserves_deployed_modes_while_the_registry_table_is_absent() -> None:
    runtime = _manager_for(MoneyManagedAdaptee).create_runtime(
        "contract-fixture",
        {"strategy_id": "contract-fixture", "params": {"fast": 10}},
        {"mode": "manual"},
    )

    assert runtime.money_management is not None
    assert runtime.money_management.id == "manual"


def test_registration_that_disagrees_with_the_adaptee_is_refused() -> None:
    """How much history a run reads follows these declarations, so drift is refused.

    The catalog carries the same facts as the Adaptee so operators and the console can
    read them without importing code. Nothing reconciled the two, so a registration
    could describe a run that never happens. Either side could be the stale one, so a
    disagreement is refused rather than silently resolved.
    """
    for field, value, expected in (
        ("min_history", 21, "min_history"),
        ("supported_timeframes", ["4h"], "supported_timeframes"),
        (
            "required_indicators_json",
            [{"name": "EMA", "params": {"period": 200}}],
            "required_indicators",
        ),
    ):
        manager, _, catalog = make_manager()
        catalog.rows["fake-breakout"][field] = value
        with pytest.raises(ValueError, match=expected):
            manager.create(
                "fake-breakout",
                {"strategy_id": "fake-breakout", "params": {"fast": 10}},
            )


def test_manager_and_reconciliation_share_one_declaration_comparator() -> None:
    assert (
        vars(strategy_manager_module)["catalog_declaration_mismatch"]
        is strategy_reconciliation_module.catalog_declaration_mismatch
    )


def test_a_registration_that_agrees_with_the_adaptee_is_accepted() -> None:
    manager, _, catalog = make_manager()
    catalog.rows["fake-breakout"].update(
        {
            "min_history": 55,
            "supported_timeframes": ["1h"],
            # Key order and list order must not matter; only the identities do.
            "required_indicators_json": [{"params": {"period": 21}, "name": "EMA"}],
        }
    )

    adapter = manager.create(
        "fake-breakout",
        {"strategy_id": "fake-breakout", "params": {"fast": 10}},
    )

    assert adapter.get_metadata().min_history == 55


def test_catalog_declaration_identity_includes_the_defaulted_timeframe() -> None:
    manager, _, catalog = make_manager()
    catalog.rows["fake-breakout"].update(
        {
            "min_history": 55,
            "supported_timeframes": ["1h"],
            "required_indicators_json": [
                {"name": "EMA", "params": {"period": 21}, "timeframe": "4h"}
            ],
        }
    )

    with pytest.raises(ValueError, match="required_indicators"):
        manager.create(
            "fake-breakout",
            {"strategy_id": "fake-breakout", "params": {"fast": 10}},
        )

    catalog.rows["fake-breakout"]["required_indicators_json"] = [
        {"name": "EMA", "params": {"period": 21}},
        {"name": "EMA", "params": {"period": 21}, "timeframe": "strategy"},
    ]
    assert manager.create(
        "fake-breakout",
        {"strategy_id": "fake-breakout", "params": {"fast": 10}},
    ).get_metadata().required_indicators == [{"name": "EMA", "params": {"period": 21}}]


def test_catalog_reconciliation_returns_five_distinct_states() -> None:
    plugins = InProcessStrategyRegistry()
    for strategy_id in (
        "allowlist-only",
        "deprecated",
        "healthy",
        "identity-mismatch",
        "inactive",
    ):
        plugins.register(strategy_id, FakeAdaptee)

    catalog = FakeCatalog([])
    for strategy_id in (
        "catalog-only",
        "deprecated",
        "healthy",
        "identity-mismatch",
        "inactive",
    ):
        catalog.rows[strategy_id] = {
            "strategy_id": strategy_id,
            "class_name": FakeAdaptee.__name__,
            "module_path": FakeAdaptee.__module__,
            "is_active": True,
            "is_deprecated": False,
        }
    catalog.rows["catalog-only"].update(
        {"class_name": "CatalogOnly", "module_path": "strategies.catalog_only"}
    )
    catalog.rows["identity-mismatch"]["module_path"] = "strategies.stale"
    catalog.rows["inactive"]["is_active"] = False
    catalog.rows["deprecated"].update({"is_active": False, "is_deprecated": True})

    findings = AdapterManager(
        catalog, plugins, money_management_policies=_POLICIES
    ).reconcile_catalog()

    assert [finding.strategy_id for finding in findings] == [
        "allowlist-only",
        "catalog-only",
        "deprecated",
        "identity-mismatch",
        "inactive",
    ]
    assert {finding.strategy_id: finding.state for finding in findings} == {
        "allowlist-only": StrategyReconciliationState.ALLOWLIST_ONLY,
        "catalog-only": StrategyReconciliationState.CATALOG_ONLY,
        "deprecated": StrategyReconciliationState.DEPRECATED,
        "identity-mismatch": StrategyReconciliationState.IDENTITY_MISMATCH,
        "inactive": StrategyReconciliationState.INACTIVE,
    }
    assert "healthy" not in {finding.strategy_id for finding in findings}

    mismatch = next(finding for finding in findings if finding.strategy_id == "identity-mismatch")
    assert mismatch.catalog_identity == StrategyImplementationIdentity(
        class_name=FakeAdaptee.__name__,
        module_path="strategies.stale",
    )
    assert mismatch.allowlist_identity == StrategyImplementationIdentity(
        class_name=FakeAdaptee.__name__,
        module_path=FakeAdaptee.__module__,
    )


def test_catalog_reconciliation_adds_declaration_mismatch_and_isolates_read_failure() -> None:
    plugins = InProcessStrategyRegistry()
    ReconciliationReadProbe.failure = None
    plugins.register("declaration-mismatch", FakeAdaptee)
    plugins.register("read-failed", ReconciliationReadProbe)
    ReconciliationReadProbe.metadata_calls = 0
    ReconciliationReadProbe.failure = SystemExit(17)
    catalog = FakeCatalog([])
    catalog.rows["declaration-mismatch"] = {
        "strategy_id": "declaration-mismatch",
        "class_name": FakeAdaptee.__name__,
        "module_path": FakeAdaptee.__module__,
        "min_history": 1,
        "supported_timeframes": ["1h"],
        "required_indicators_json": [{"name": "EMA", "params": {"period": 21}}],
        "is_active": True,
        "is_deprecated": False,
    }
    catalog.rows["read-failed"] = {
        "strategy_id": "read-failed",
        "class_name": ReconciliationReadProbe.__name__,
        "module_path": ReconciliationReadProbe.__module__,
        "min_history": 55,
        "supported_timeframes": ["1h"],
        "required_indicators_json": [{"name": "EMA", "params": {"period": 21}}],
        "is_active": False,
        "is_deprecated": False,
    }

    findings = AdapterManager(
        catalog, plugins, money_management_policies=_POLICIES
    ).reconcile_catalog()

    assert {finding.strategy_id: finding.state for finding in findings} == {
        "declaration-mismatch": StrategyReconciliationState.DECLARATION_MISMATCH,
        "read-failed": StrategyReconciliationState.DECLARATION_READ_FAILED,
    }
    assert ReconciliationReadProbe.metadata_calls == 1


class DeclaringAdaptee(MoneyManagedAdaptee):
    """Declare the document's manual settings so a bare submission runs them."""

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.money_management = MoneyManagementSupport(
            supported=("manual",),
            default="manual",
            default_settings={"manual": {"leverage": 4}},
            supports_external_stop=True,
            supports_external_take_profit=True,
            supports_signal_exit=True,
        )
        return metadata


class MisdeclaringAdaptee(MoneyManagedAdaptee):
    """Declare a setting name the manual policy does not have."""

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.money_management = MoneyManagementSupport(
            supported=("manual",),
            default="manual",
            default_settings={"manual": {"not_a_setting": 1}},
            supports_external_stop=True,
            supports_external_take_profit=True,
            supports_signal_exit=True,
        )
        return metadata


@pytest.mark.parametrize(
    ("declared", "message"),
    [
        ({"turtle": {"leverage": 2}}, "unsupported money-management mode"),
        ({"manual": {"mode": "manual"}}, "may not set 'mode'"),
        ({"manual": {"leverage": float("nan")}}, "finite number"),
        ({"manual": {"leverage": [1]}}, "number, text, or boolean"),
        ({"manual": 1.5}, "mapping of setting values"),
    ],
)
def test_default_settings_are_checked_for_structure_at_declaration(
    declared: object, message: str
) -> None:
    with pytest.raises((ValueError, TypeError), match=message):
        MoneyManagementSupport(
            supported=("manual",),
            default="manual",
            default_settings=declared,  # type: ignore[arg-type]
        )


def test_default_settings_are_frozen_and_resolve_under_the_submission() -> None:
    support = MoneyManagementSupport(
        supported=("manual", "turtle"),
        default="manual",
        default_settings={"manual": {"leverage": 4, "reward_risk": 1.5}},
    )

    with pytest.raises(TypeError):
        support.default_settings["manual"]["leverage"] = 9  # type: ignore[index]
    assert support.resolve_settings({"mode": "manual"}) == {
        "mode": "manual",
        "leverage": 4,
        "reward_risk": 1.5,
    }
    assert support.resolve_settings({"mode": "manual", "leverage": 2}) == {
        "mode": "manual",
        "leverage": 2,
        "reward_risk": 1.5,
    }
    resolved = support.resolve_settings({"mode": "manual", "leverage": 2})
    assert support.resolve_settings(resolved) == resolved
    assert support.resolve_settings({"mode": "turtle"}) == {"mode": "turtle"}
    assert support.resolve_settings({"leverage": 2}) == {"leverage": 2}


def test_runtime_fills_a_bare_submission_from_the_strategy_declaration() -> None:
    manager = _manager_for(DeclaringAdaptee)
    raw = {"strategy_id": "contract-fixture", "params": {"fast": 10}}

    declared = manager.create_runtime("contract-fixture", raw, {"mode": "manual"})
    explicit = manager.create_runtime("contract-fixture", raw, {"mode": "manual", "leverage": 3})

    assert declared.money_management is not None
    assert declared.money_management.resolved_config()["leverage"] == 4
    assert explicit.money_management is not None
    assert explicit.money_management.resolved_config()["leverage"] == 3


def test_runtime_refuses_a_declaration_the_policy_does_not_accept() -> None:
    manager = _manager_for(MisdeclaringAdaptee)

    with pytest.raises(ValueError, match="unexpected money-management parameters"):
        manager.create_runtime(
            "contract-fixture",
            {"strategy_id": "contract-fixture", "params": {"fast": 10}},
            {"mode": "manual"},
        )


# --- issue #66: history_depth in the catalog comparison ---------------------------------------


def _declaring(declarations: Sequence[Mapping[str, object]]) -> type[FakeAdaptee]:
    class DepthDeclaringAdaptee(FakeAdaptee):
        @classmethod
        def get_metadata(cls) -> StrategyMetadata:
            metadata = super().get_metadata()
            metadata.required_indicators = [dict(item) for item in declarations]
            return metadata

    return DepthDeclaringAdaptee


def _depth_manager(
    declarations: Sequence[Mapping[str, object]],
    registered: object,
) -> AdapterManager:
    adaptee = _declaring(declarations)
    plugins = InProcessStrategyRegistry()
    plugins.register("depth-fixture", adaptee)
    catalog = FakeCatalog([])
    catalog.rows["depth-fixture"] = {
        "strategy_id": "depth-fixture",
        "class_name": adaptee.__name__,
        "module_path": adaptee.__module__,
        "required_indicators_json": registered,
        "is_active": True,
        "is_deprecated": False,
    }
    return AdapterManager(catalog, plugins, money_management_policies=_POLICIES)


def _create(manager: AdapterManager) -> StrategyAdapter:
    return manager.create("depth-fixture", {"strategy_id": "depth-fixture", "params": {"fast": 10}})


_EMA: dict[str, object] = {"name": "EMA", "params": {"period": 9}}


def test_catalog_comparison_uses_the_effective_history_depth() -> None:
    mismatches: list[tuple[list[dict[str, object]], list[dict[str, object]]]] = [
        ([{**_EMA, "history_depth": 4}], [_EMA]),
        ([{**_EMA, "history_depth": 4}], [{**_EMA, "history_depth": 3}]),
    ]
    matches: list[tuple[list[dict[str, object]], list[dict[str, object]]]] = [
        ([{**_EMA, "history_depth": 4}], [{**_EMA, "history_depth": 4}]),
        ([_EMA], [{**_EMA, "history_depth": 1}]),
        (
            [{**_EMA, "history_depth": 3}, {**_EMA, "history_depth": 5}],
            [{**_EMA, "history_depth": 5}],
        ),
    ]
    for code, row in mismatches:
        metadata = _declaring(code).get_metadata()
        message = strategy_reconciliation_module.catalog_declaration_mismatch(
            {"required_indicators_json": row}, metadata
        )
        assert message is not None and "do not match the Adaptee" in message
        manager = _depth_manager(code, row)
        with pytest.raises(
            ValueError, match="catalog required_indicators do not match the Adaptee"
        ):
            _create(manager)
        assert [finding.state for finding in manager.reconcile_catalog()] == [
            StrategyReconciliationState.DECLARATION_MISMATCH
        ]
    for code, row in matches:
        metadata = _declaring(code).get_metadata()
        assert (
            strategy_reconciliation_module.catalog_declaration_mismatch(
                {"required_indicators_json": row}, metadata
            )
            is None
        )
        manager = _depth_manager(code, row)
        _create(manager)
        assert manager.reconcile_catalog() == ()


def test_catalog_comparison_does_not_hash_parameter_values() -> None:
    from core_lib.indicators import DEFAULT_REGISTRY
    from core_lib.patterns import DEFAULT_PATTERN_REGISTRY
    from core_lib.series_resolution import resolve_series_specs

    listed = {"name": "EMA", "params": {"period": [9]}}
    for declared in ([listed], [{**listed, "history_depth": 3}]):
        metadata = _declaring(declared).get_metadata()
        assert (
            strategy_reconciliation_module.catalog_declaration_mismatch(
                {"required_indicators_json": declared}, metadata
            )
            is None
        )
    manager = _depth_manager([listed], [listed])
    _create(manager)
    assert manager.reconcile_catalog() == ()
    # Checked against the code before history_depth existed: the same result.
    selected = resolve_series_specs(
        "all",
        [listed],
        (),
        DEFAULT_REGISTRY,
        DEFAULT_PATTERN_REGISTRY,
        execution_timeframe="1h",
    )
    assert [spec.identifier for spec in selected] == [
        spec.identifier for spec in DEFAULT_REGISTRY.list()
    ]
    message = strategy_reconciliation_module.catalog_declaration_mismatch(
        {"required_indicators_json": [{"name": "EMA", "params": {"period": [10]}}]},
        _declaring([listed]).get_metadata(),
    )
    assert message is not None and "do not match the Adaptee" in message


def test_a_malformed_declared_depth_is_a_declaration_mismatch() -> None:
    for depth in (True, "2", 0, 101):
        manager = _depth_manager([_EMA], [{**_EMA, "history_depth": depth}])
        with pytest.raises(ValueError, match="catalog required_indicators are malformed"):
            _create(manager)
        assert [finding.state for finding in manager.reconcile_catalog()] == [
            StrategyReconciliationState.DECLARATION_MISMATCH
        ]
    manager = _depth_manager([{**_EMA, "history_depth": 0}], [_EMA])
    with pytest.raises(ValueError, match="Adaptee required_indicators are malformed"):
        _create(manager)
    assert [finding.state for finding in manager.reconcile_catalog()] == [
        StrategyReconciliationState.DECLARATION_MISMATCH
    ]


class BrokenErrorText(SystemExit):
    """A ``SystemExit`` whose text, representation, and formatting raise another of itself."""

    calls: ClassVar[dict[str, int]] = {"__str__": 0, "__repr__": 0, "__format__": 0}

    def __str__(self) -> str:
        BrokenErrorText.calls["__str__"] += 1
        raise BrokenErrorText()

    def __repr__(self) -> str:
        BrokenErrorText.calls["__repr__"] += 1
        raise BrokenErrorText()

    def __format__(self, format_spec: str) -> str:
        BrokenErrorText.calls["__format__"] += 1
        raise BrokenErrorText()


class RaisingDepth(int):
    """A depth that passes the type check and raises while its bounds are compared."""

    raised: ClassVar[Callable[[], BaseException]] = BrokenErrorText

    def __ge__(self, other: object) -> bool:
        del other
        raise type(self).raised()


class _UnprintableTen(int):
    """A parameter value that compares as 10 and raises when the mismatch text is built."""

    def __repr__(self) -> str:
        raise BrokenErrorText()


class _LoudText(str):
    """Text whose formatting exits: an f-string that formats it raises ``SystemExit``."""

    def __format__(self, format_spec: str) -> str:
        raise SystemExit("formatted the error text")


class _LoudTextError(Exception):
    def __str__(self) -> str:
        return _LoudText("the error text, as a str subclass")


class _LoudTextDepth(RaisingDepth):
    raised: ClassVar[Callable[[], BaseException]] = _LoudTextError


class _NameExit(SystemExit):
    pass


class BrokenName(str):
    """A class name whose text, representation, and formatting raise ``SystemExit``."""

    calls: ClassVar[dict[str, int]] = {"__str__": 0, "__repr__": 0, "__format__": 0}

    def __str__(self) -> str:
        BrokenName.calls["__str__"] += 1
        raise _NameExit()

    def __repr__(self) -> str:
        BrokenName.calls["__repr__"] += 1
        raise _NameExit()

    def __format__(self, format_spec: str) -> str:
        BrokenName.calls["__format__"] += 1
        raise _NameExit()


def _exits_on_str(self: BaseException) -> str:
    del self
    raise _NameExit()


_BrokenNameError: type[SystemExit] = type(
    BrokenName("BrokenNameError"), (SystemExit,), {"__str__": _exits_on_str}
)


class _BrokenNameDepth(RaisingDepth):
    raised: ClassVar[Callable[[], BaseException]] = _BrokenNameError


def _reset_counts() -> None:
    for counts in (BrokenErrorText.calls, BrokenName.calls):
        for name in counts:
            counts[name] = 0


def _depth_row(registered: object) -> dict[str, object]:
    return {"strategy_id": "depth-fixture", "required_indicators_json": registered}


def test_a_declaration_error_whose_text_raises_system_exit_is_a_mismatch(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.WARNING, logger=strategy_reconciliation_module.__name__)
    malformed = "Adaptee required_indicators are malformed: BrokenErrorText"

    code = [{**_EMA, "history_depth": RaisingDepth(4)}]
    row = [{**_EMA, "history_depth": 4}]
    metadata = _declaring(code).get_metadata()
    _reset_counts()
    caplog.clear()
    message = strategy_reconciliation_module.catalog_declaration_mismatch(_depth_row(row), metadata)
    assert message == malformed
    assert BrokenErrorText.calls == {"__str__": 1, "__repr__": 0, "__format__": 0}
    [record] = caplog.records
    assert record.levelno == logging.WARNING and record.exc_info is None
    assert "depth-fixture" in record.getMessage() and "BrokenErrorText" in record.getMessage()
    manager = _depth_manager(code, row)
    with pytest.raises(ValueError, match=malformed):
        _create(manager)
    assert [finding.state for finding in manager.reconcile_catalog()] == [
        StrategyReconciliationState.DECLARATION_MISMATCH
    ]

    # The comparison finds a mismatch and building its text raises: the outer boundary.
    unprintable = [{"name": "EMA", "params": {"period": _UnprintableTen(10)}}]
    metadata = _declaring(unprintable).get_metadata()
    _reset_counts()
    caplog.clear()
    message = strategy_reconciliation_module.catalog_declaration_mismatch(
        _depth_row([_EMA]), metadata
    )
    compared = "catalog and Adaptee declarations cannot be compared: BrokenErrorText"
    assert message == compared
    assert BrokenErrorText.calls == {"__str__": 1, "__repr__": 0, "__format__": 0}
    [record] = caplog.records
    assert record.exc_info is None and "BrokenErrorText" in record.getMessage()
    with pytest.raises(ValueError, match=compared):
        _create(_depth_manager(unprintable, [_EMA]))

    # An error text that is a str subclass is returned as a plain str.
    loud = _declaring([{**_EMA, "history_depth": _LoudTextDepth(4)}]).get_metadata()
    message = strategy_reconciliation_module.catalog_declaration_mismatch(_depth_row(row), loud)
    assert message == (
        "Adaptee required_indicators are malformed: the error text, as a str subclass"
    )
    assert type(message) is str

    # An exception class whose name is a str subclass is named as a plain str.
    assert type(_BrokenNameError.__name__) is BrokenName
    assert type(_BrokenNameError.__qualname__) is BrokenName
    named = [{**_EMA, "history_depth": _BrokenNameDepth(4)}]
    metadata = _declaring(named).get_metadata()
    _reset_counts()
    caplog.clear()
    message = strategy_reconciliation_module.catalog_declaration_mismatch(_depth_row(row), metadata)
    assert message == "Adaptee required_indicators are malformed: BrokenNameError"
    assert type(message) is str
    [record] = caplog.records
    assert record.getMessage()  # formatted, as the capturing handler already did
    assert record.args is not None
    assert all(type(argument) is str for argument in cast(tuple[object, ...], record.args))
    assert BrokenName.calls == {"__str__": 0, "__repr__": 0, "__format__": 0}
    with pytest.raises(
        ValueError, match="Adaptee required_indicators are malformed: BrokenNameError"
    ):
        _create(_depth_manager(named, row))
    assert BrokenName.calls == {"__str__": 0, "__repr__": 0, "__format__": 0}
