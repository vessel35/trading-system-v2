"""Verify that placing a file is enough to deploy, and that a bad file is refused."""

from __future__ import annotations

import importlib
import sys
import textwrap
import uuid
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import core_lib.money_management as money_management
import pytest
import trading_plugins
from core_lib.identifiers import is_plugin_identifier
from core_lib.money_management import (
    MoneyManagementFactory,
    money_management_modes,
    policy_settings,
)
from core_lib.strategy import InProcessStrategyRegistry, StrategyDecisionContract
from trading_plugins import discovery
from trading_plugins.money_management.manual import ManualMoneyManagement


@pytest.fixture
def plugin_dir(tmp_path: Path) -> Iterator[ModuleType]:
    """Give each test its own throwaway package to deploy into.

    Writing into the real plugin directory would let a crashed run leave files
    behind, and a fixture name that later matches a real strategy would delete
    that strategy's file on teardown.
    """
    name = f"_plugin_fixture_{uuid.uuid4().hex}"
    root = tmp_path / name
    root.mkdir()
    (root / "__init__.py").write_text('"""Throwaway plugin package."""\n')
    sys.path.insert(0, str(tmp_path))
    try:
        yield importlib.import_module(name)
    finally:
        sys.path.remove(str(tmp_path))
        for module in [key for key in sys.modules if key == name or key.startswith(f"{name}.")]:
            sys.modules.pop(module, None)


def _write(package: ModuleType, name: str, body: str) -> Path:
    path = Path(package.__path__[0]) / f"{name}.py"
    path.write_text(textwrap.dedent(body))
    return path


_STRATEGY_BODY = """
    from collections.abc import Mapping
    from typing import ClassVar

    from core_lib.strategy import (
        MoneyManagementSupport,
        ParameterSchema,
        StrategyBase,
        StrategyDecisionContract,
        StrategyMetadata,
        StrategyProfile,
    )
    from core_lib.types import DecisionIntent, Position


    class {class_name}(StrategyBase):
        STRATEGY_ID: ClassVar[str] = "{strategy_id}"
        VERSION: ClassVar[str] = "1.0.0"

        @classmethod
        def get_metadata(cls) -> StrategyMetadata:
            return StrategyMetadata(
                required_indicators=[{{"name": "EMA", "params": {{"period": 9}}}}],
                min_history=1,
                supported_timeframes=["1h"],
                profile=StrategyProfile(
                    id="{strategy_id}-profile",
                    family="trend",
                    bar="1h",
                    expected_win_rate=(0.3, 0.6),
                    expected_payoff=(1.0, 3.0),
                    tail_shape="right_fat",
                    holding_horizon="intraday",
                    primary_metric="calmar",
                    risk_adjusted_pref="sortino",
                    profit_structure_to_preserve="trend",
                    envelope_tolerance=0.2,
                    envelope_status="provisional",
                ),
                money_management=MoneyManagementSupport(
                    supported=("manual",), default="manual"
                ),
                decision_contract=StrategyDecisionContract.DECISION_INTENT,
            )

        @classmethod
        def get_parameter_schema(cls) -> ParameterSchema:
            return ParameterSchema(fields={{}})

        def analyze(
            self,
            market_data: dict[str, object],
            current_position: Position | None,
        ) -> DecisionIntent | None:
            del market_data, current_position
            return None
"""


def test_placing_a_strategy_file_is_enough_to_deploy_it(plugin_dir: ModuleType) -> None:
    _write(
        plugin_dir,
        "dropped_trend",
        _STRATEGY_BODY.format(class_name="DroppedTrend", strategy_id="dropped-trend"),
    )

    found, faults = discovery.discover_strategies(plugin_dir)

    assert faults == ()
    assert found["dropped-trend"].__name__ == "DroppedTrend"
    assert (
        found["dropped-trend"].get_metadata().decision_contract
        is StrategyDecisionContract.DECISION_INTENT
    )


def test_strategy_package_contents_are_registered_without_a_built_in_registry() -> None:
    found, faults = discovery.discover_strategies()

    assert faults == ()
    assert discovery.build_strategy_registry().list() == sorted(found)
    assert "vessel-reference" in found


def test_an_id_that_is_only_inherited_does_not_count_as_declared(
    plugin_dir: ModuleType,
) -> None:
    """A file must claim its own name; inheriting one is not claiming it."""
    # The template is indented so ``_write`` can dedent it; the extra class has to
    # match that indentation or the whole module fails to parse.
    _write(
        plugin_dir,
        "inherited",
        _STRATEGY_BODY.format(class_name="Parent", strategy_id="parent-id")
        + "\n\n    class Child(Parent):\n        pass\n",
    )

    found, faults = discovery.discover_strategies(plugin_dir)

    assert "parent-id" in found and found["parent-id"].__name__ == "Parent"
    assert any("must declare its own" in fault.reason for fault in faults)


def test_two_files_claiming_one_strategy_id_keep_the_first_and_report_the_second(
    plugin_dir: ModuleType,
) -> None:
    for name, class_name in (("first_claim", "FirstClaim"), ("second_claim", "SecondClaim")):
        _write(
            plugin_dir, name, _STRATEGY_BODY.format(class_name=class_name, strategy_id="contested")
        )

    found, faults = discovery.discover_strategies(plugin_dir)

    assert len(found) == 1
    assert any("already claimed by" in fault.reason for fault in faults)


def test_one_unloadable_file_does_not_hide_the_others(plugin_dir: ModuleType) -> None:
    """A broken deployment must not take working strategies down with it."""
    _write(plugin_dir, "explodes", "raise RuntimeError('deployed badly')\n")
    _write(
        plugin_dir, "healthy", _STRATEGY_BODY.format(class_name="Healthy", strategy_id="healthy")
    )

    found, faults = discovery.discover_strategies(plugin_dir)

    assert "healthy" in found
    assert [fault.module for fault in faults] == [f"{plugin_dir.__name__}.explodes"]


def test_a_broken_file_does_not_hide_other_discovered_strategies(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    found, faults = discovery.discover_strategies()
    monkeypatch.setattr(
        discovery,
        "discover_strategies",
        lambda: (found, (*faults, discovery.PluginFault("broken", "failed"))),
    )

    assert discovery.build_strategy_registry().list() == sorted(found)
    assert "deployed strategy was not loaded: broken (failed)" in caplog.text


_POLICY_BODY = """
    from collections.abc import Mapping
    from dataclasses import dataclass
    from typing import ClassVar

    from core_lib.money_management import (
        AccountRiskSnapshot,
        MarketSnapshot,
        MoneyManagementBase,
        MoneyManagementPlan,
        PolicyIndicatorRequirement,
        RiskLimits,
    )
    from core_lib.types import DecisionIntent, MarketType


    @dataclass(frozen=True, slots=True)
    class {class_name}(MoneyManagementBase):
        atr_stop_multiple: float = 2.0

        id: ClassVar[str] = "{mode}"
        version: ClassVar[str] = "1.0.0"
        # This policy never sets take_profit, so the strategy has to close the
        # position. Inheriting the false default would have claimed otherwise.
        requires_signal_exit: ClassVar[bool] = True

        def required_indicators(self) -> tuple[PolicyIndicatorRequirement, ...]:
            return (
                PolicyIndicatorRequirement(
                    name="ATR", params={{"period": 14}}, timeframe="strategy", min_history=14
                ),
            )

        def resolved_config(self) -> Mapping[str, object]:
            return {{"mode": self.id}}

        def plan_entry(
            self,
            decision: DecisionIntent,
            market: MarketSnapshot,
            account: AccountRiskSnapshot,
            global_limits: RiskLimits,
        ) -> MoneyManagementPlan:
            side = self.entry_side(decision)
            stop_distance = market.volatility * float(self.atr_stop_multiple)
            budget, quantity = self.risk_inputs(market, account, global_limits, stop_distance)
            return MoneyManagementPlan(
                stop_loss=market.reference_price - side * stop_distance,
                take_profit=None,
                requested_quantity=quantity,
                requested_leverage=1 if account.market_type is MarketType.SPOT else 2,
                initial_risk_amount=budget,
                diagnostics={{"policy_id": self.id}},
            )
"""


def test_placing_a_policy_file_is_enough_to_deploy_it(plugin_dir: ModuleType) -> None:
    _write(
        plugin_dir, "dropped_atr", _POLICY_BODY.format(class_name="DroppedAtr", mode="dropped-atr")
    )

    found, faults = discovery.discover_money_management(plugin_dir)

    assert faults == ()
    assert found["dropped-atr"].__name__ == "DroppedAtr"


def test_two_files_claiming_one_policy_mode_keep_the_first_and_report_the_second(
    plugin_dir: ModuleType,
) -> None:
    for name, class_name in (("mode_one", "ModeOne"), ("mode_two", "ModeTwo")):
        _write(plugin_dir, name, _POLICY_BODY.format(class_name=class_name, mode="contested-mode"))

    found, faults = discovery.discover_money_management(plugin_dir)

    assert len(found) == 1
    assert any("already claimed by" in fault.reason for fault in faults)


def test_a_duplicate_policy_fault_is_logged_without_hiding_the_first(
    plugin_dir: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    for name, class_name in (("mode_one", "ModeOne"), ("mode_two", "ModeTwo")):
        _write(plugin_dir, name, _POLICY_BODY.format(class_name=class_name, mode="contested-mode"))
    found, faults = discovery.discover_money_management(plugin_dir)
    monkeypatch.setattr(discovery, "discover_money_management", lambda: (found, faults))

    registered = discovery.registered_money_management()

    assert registered["contested-mode"] is found["contested-mode"]
    assert "deployed policy was not loaded" in caplog.text
    assert "already claimed by" in caplog.text


def test_the_package_exposes_only_the_discovery_surface() -> None:
    assert set(trading_plugins.__all__) == {
        "build_strategy_registry",
        "discover_money_management",
        "discover_strategies",
        "registered_money_management",
    }


def test_a_deployed_policy_becomes_configurable_without_touching_the_factory(
    plugin_dir: ModuleType,
) -> None:
    """The factory reads the policy's own fields, so no branch is added for it."""
    _write(plugin_dir, "atr_only", _POLICY_BODY.format(class_name="AtrOnly", mode="atr-only"))
    found, faults = discovery.discover_money_management(plugin_dir)
    assert faults == ()

    registered = {**dict(discovery.registered_money_management()), **dict(found)}
    policy = MoneyManagementFactory.create({"mode": "atr-only"}, registered)

    assert policy.id == "atr-only"
    assert money_management_modes(registered) == (
        "atr-only",
        "manual",
        "signal-exit-atr",
        "turtle",
    )


def test_money_management_package_contents_are_the_only_registered_policies() -> None:
    found, faults = discovery.discover_money_management()

    assert faults == ()
    assert set(found) == {"manual", "signal-exit-atr", "turtle"}
    assert discovery.registered_money_management() == found
    assert not hasattr(money_management, "BUILTIN_POLICIES")
    assert not hasattr(money_management, "MONEY_MANAGEMENT_MODES")


def test_an_unknown_mode_is_refused_by_name() -> None:
    with pytest.raises(ValueError, match="unsupported money-management mode: 'nope'"):
        MoneyManagementFactory.create({"mode": "nope"}, discovery.registered_money_management())


def test_a_setting_the_policy_does_not_declare_is_refused() -> None:
    with pytest.raises(ValueError, match="unexpected money-management parameters"):
        MoneyManagementFactory.create(
            {"mode": "manual", "invented": 1}, discovery.registered_money_management()
        )


def test_a_policy_that_is_not_a_dataclass_is_refused_at_discovery(
    plugin_dir: ModuleType,
) -> None:
    """A broken deployment must surface on deploy, not on the first request."""
    _write(
        plugin_dir,
        "plain",
        _POLICY_BODY.format(class_name="Plain", mode="plain").replace(
            "    @dataclass(frozen=True, slots=True)\n", ""
        ),
    )

    found, faults = discovery.discover_money_management(plugin_dir)

    assert found == {}
    assert any("must be a dataclass" in fault.reason for fault in faults)


def test_naming_fields_are_not_treated_as_settings() -> None:
    """``id`` and ``version`` name a policy; they do not configure it."""
    assert policy_settings(ManualMoneyManagement) == {
        "leverage",
        "reward_risk",
        "atr_stop_multiple",
    }

    with pytest.raises(ValueError, match="unexpected money-management parameters"):
        MoneyManagementFactory.create(
            {"mode": "manual", "id": "spoofed"}, discovery.registered_money_management()
        )


def test_a_file_that_exits_at_import_does_not_end_the_process(plugin_dir: ModuleType) -> None:
    """``except Exception`` did not cover ``SystemExit``, so one file ended the service."""
    _write(plugin_dir, "quits", "import sys\n\nsys.exit(3)\n")
    _write(plugin_dir, "sound", _POLICY_BODY.format(class_name="Sound", mode="sound"))

    found, faults = discovery.discover_money_management(plugin_dir)

    assert "sound" in found
    assert [fault.reason for fault in faults] == ["SystemExit: 3"]


def test_a_policy_that_does_not_declare_its_exit_need_is_refused_at_deploy(
    plugin_dir: ModuleType,
) -> None:
    """The declaration decides whether a strategy must be able to close the trade."""
    _write(
        plugin_dir,
        "silent",
        _POLICY_BODY.format(class_name="Silent", mode="silent").replace(
            "        requires_signal_exit: ClassVar[bool] = True\n",
            "        requires_signal_exit = None  # type: ignore[assignment]\n",
        ),
    )

    found, faults = discovery.discover_money_management(plugin_dir)

    assert found == {}
    assert any("must declare requires_signal_exit" in fault.reason for fault in faults)


def test_an_id_that_is_not_kebab_case_is_a_discovery_fault(plugin_dir: ModuleType) -> None:
    """The registration tables refuse such an id, so discovery refuses it first, with a reason.

    ``core_lib.capabilities`` records the rule as ``plugin.identifier_format``.
    """
    _write(
        plugin_dir,
        "under_score",
        _STRATEGY_BODY.format(class_name="UnderScore", strategy_id="under_score"),
    )
    _write(plugin_dir, "upper_mode", _POLICY_BODY.format(class_name="UpperMode", mode="Upper-Mode"))

    strategies, strategy_faults = discovery.discover_strategies(plugin_dir)
    policies, policy_faults = discovery.discover_money_management(plugin_dir)

    assert strategies == {} and policies == {}
    assert [fault.module for fault in strategy_faults] == [f"{plugin_dir.__name__}.under_score"]
    assert "not kebab-case" in strategy_faults[0].reason
    assert "'under_score'" in strategy_faults[0].reason
    assert [fault.module for fault in policy_faults] == [f"{plugin_dir.__name__}.upper_mode"]
    assert "not kebab-case" in policy_faults[0].reason
    assert "'Upper-Mode'" in policy_faults[0].reason


# --- issue #66: a STRATEGY_ID that is a str subclass ------------------------------------------

_ID_CLASS_SOURCE = """
    from typing import ClassVar

    CALLS: dict[str, int] = {{}}


    class _IdExit(SystemExit):
        pass


    def _raising(name):
        def method(self, *args, **kwargs):
            CALLS[name] = CALLS.get(name, 0) + 1
            raise _IdExit(name)

        return method


    class {id_class}(str):
        pass


    for _name in {methods!r}:
        setattr({id_class}, _name, _raising(_name))
"""

_ID_CLASS_METHODS: dict[str, tuple[str, ...]] = {
    "FaultyId": (
        "__eq__",
        "__ne__",
        "__lt__",
        "__le__",
        "__gt__",
        "__ge__",
        "__hash__",
        "__str__",
        "__repr__",
        "__format__",
        "__len__",
        "__bool__",
        "replace",
        "title",
    ),
    "OrderingId": ("__lt__", "__le__", "__gt__", "__ge__"),
    "HashingId": ("__hash__",),
}


def _strategy_source_with_id_class(id_class: str, strategy_id: str, class_name: str) -> str:
    """A strategy module whose ``STRATEGY_ID`` is ``strategy_id`` as an instance of ``id_class``.

    Each method the id class overrides counts its calls in the module's ``CALLS`` and raises
    a ``SystemExit`` subclass.
    """
    head = _ID_CLASS_SOURCE.format(id_class=id_class, methods=_ID_CLASS_METHODS[id_class])
    body = _STRATEGY_BODY.format(class_name=class_name, strategy_id=strategy_id).replace(
        f'STRATEGY_ID: ClassVar[str] = "{strategy_id}"',
        f'STRATEGY_ID: ClassVar[str] = {id_class}("{strategy_id}")',
    )
    return head + body


@pytest.mark.parametrize("id_class", ["FaultyId", "OrderingId"])
def test_a_strategy_id_that_is_a_str_subclass_is_registered_as_a_plain_str(
    plugin_dir: ModuleType, id_class: str
) -> None:
    _write(plugin_dir, "faulty", _strategy_source_with_id_class(id_class, "faulty-id", "Faulty"))
    module = importlib.import_module(f"{plugin_dir.__name__}.faulty")

    found, faults = discovery.discover_strategies(plugin_dir)

    assert faults == ()
    [key] = list(found)
    assert key == "faulty-id"
    assert type(key) is str
    registry = InProcessStrategyRegistry()
    for strategy_id, adaptee_class in found.items():
        registry.register(strategy_id, adaptee_class)
    assert registry.list() == ["faulty-id"]
    assert module.CALLS == {}


def test_a_strategy_id_whose_hash_raises_is_registered_as_a_plain_str(
    plugin_dir: ModuleType,
) -> None:
    _write(
        plugin_dir, "hashing", _strategy_source_with_id_class("HashingId", "hashing-id", "Hashing")
    )
    module = importlib.import_module(f"{plugin_dir.__name__}.hashing")
    strategy_id = vars(module.Hashing)["STRATEGY_ID"]
    # The truth test and the kebab-case check do not hash the id.
    assert (not strategy_id) is False
    assert is_plugin_identifier(strategy_id) is True
    assert module.CALLS == {}

    found, faults = discovery.discover_strategies(plugin_dir)

    assert faults == ()
    [key] = list(found)
    assert key == "hashing-id"
    assert type(key) is str
    registry = InProcessStrategyRegistry()
    for registered_id, adaptee_class in found.items():
        registry.register(registered_id, adaptee_class)
    assert registry.list() == ["hashing-id"]
    assert registry.get("hashing-id") is module.Hashing
    assert module.CALLS == {}
