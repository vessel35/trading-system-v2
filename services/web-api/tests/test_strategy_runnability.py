"""Prove the additive strategy-runnability response contract."""

from __future__ import annotations

import importlib
import json
import logging
import re
import sys
import textwrap
import uuid
from collections.abc import Callable, Iterator, Mapping
from dataclasses import asdict, dataclass, fields, replace
from enum import Enum
from pathlib import Path
from types import ModuleType
from typing import Any, ClassVar, cast

import pytest
import web_api.repository as repository_module
from core_lib.ports import StrategyRegistry
from core_lib.strategy import (
    AdapterManager,
    FieldSpec,
    InProcessStrategyRegistry,
    ParameterSchema,
    ResolvedConfig,
    StrategyMetadata,
    StrategyProfile,
    StrategyReconciliationState,
    reconcile_strategy_entry,
)
from core_lib.types import Position, TradingSignal
from fastapi.testclient import TestClient
from pydantic import BaseModel, ValidationError
from trading_plugins import discover_strategies
from web_api.database import SignalConnection
from web_api.main import app, strategy_repository
from web_api.models import StrategyListResponse, StrategyOption, StrategyProfileResponse
from web_api.repository import StrategyRepository


class _FixtureStrategy:
    """Small generic strategy whose declaration reads can be counted or failed."""

    VERSION = "9.9.9"
    metadata_calls: ClassVar[int] = 0
    schema_calls: ClassVar[int] = 0
    metadata_failure: ClassVar[BaseException | None] = None
    schema_failure: ClassVar[BaseException | None] = None

    def __init__(self, config: ResolvedConfig) -> None:
        self.config = config

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        cls.metadata_calls += 1
        if cls.metadata_failure is not None:
            raise cls.metadata_failure
        return StrategyMetadata(
            required_indicators=[{"name": "EMA", "params": {"period": 55}}],
            min_history=77,
            supported_timeframes=["4h"],
            profile=StrategyProfile(
                id="runnability-fixture-v1",
                family="trend",
                bar="4h",
                expected_win_rate=(0.0, 0.6),
                expected_payoff=(0.0, 3.0),
                tail_shape="right_fat",
                holding_horizon="",
                primary_metric="calmar",
                risk_adjusted_pref="sortino",
                profit_structure_to_preserve="test-edge",
                envelope_tolerance=0.0,
                envelope_status="provisional",
            ),
        )

    @classmethod
    def get_parameter_schema(cls) -> ParameterSchema:
        cls.schema_calls += 1
        if cls.schema_failure is not None:
            raise cls.schema_failure
        return ParameterSchema(fields={"edge": FieldSpec(type="number", default=3.5)})

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> TradingSignal | None:
        del market_data, current_position
        return None


class _RuntimeReadFailure(_FixtureStrategy):
    pass


class _SystemExitReadFailure(_FixtureStrategy):
    pass


class _RowsCursor:
    def __init__(
        self,
        *,
        one: dict[str, object] | None = None,
        many: list[dict[str, object]] | None = None,
    ) -> None:
        self._one = one
        self._many = [] if many is None else many

    def fetchone(self) -> dict[str, object] | None:
        return self._one

    def fetchall(self) -> list[dict[str, object]]:
        return self._many


class _RowsConnection:
    def __init__(self, rows: list[dict[str, object]], *, table_exists: bool = True) -> None:
        self.rows = rows
        self.table_exists = table_exists

    def execute(self, query: str) -> _RowsCursor:
        if "to_regclass" in query:
            relation = "strategy_registry" if self.table_exists else None
            return _RowsCursor(one={"relation": relation})
        assert "class_name, module_path" in query
        return _RowsCursor(many=self.rows)


class _Catalog(StrategyRegistry):
    def __init__(self, rows: list[dict[str, object]]) -> None:
        self.rows = {str(row["strategy_id"]): dict(row) for row in rows}

    def get(self, strategy_id: str) -> dict[str, object]:
        try:
            return dict(self.rows[strategy_id])
        except KeyError as error:
            raise KeyError(strategy_id) from error

    def list(self) -> list[dict[str, object]]:
        return [dict(row) for row in self.rows.values()]

    def register(self, strategy_id: str, meta: dict[str, object]) -> None:
        self.rows[strategy_id] = {"strategy_id": strategy_id, **meta}


def _row(
    strategy_id: str,
    *,
    adaptee_class: type[_FixtureStrategy] = _FixtureStrategy,
    **overrides: object,
) -> dict[str, object]:
    return {
        "strategy_id": strategy_id,
        "display_name": f"Row {strategy_id}",
        "strategy_version": "row-version",
        "supported_timeframes": ["4h"],
        "required_indicators_json": [{"name": "EMA", "params": {"period": 55}}],
        "min_history": 77,
        "default_params_json": {"row": True},
        "is_active": True,
        "is_deprecated": False,
        "class_name": adaptee_class.__name__,
        "module_path": adaptee_class.__module__,
        **overrides,
    }


def _repository(
    rows: list[dict[str, object]],
    registry: InProcessStrategyRegistry,
    *,
    table_exists: bool = True,
) -> StrategyRepository:
    connection = cast(
        SignalConnection,
        _RowsConnection(rows, table_exists=table_exists),
    )
    return StrategyRepository(connection, registry)


def _register(
    *entries: tuple[str, type[_FixtureStrategy]],
) -> InProcessStrategyRegistry:
    registry = InProcessStrategyRegistry()
    for strategy_id, strategy_class in entries:
        strategy_class.metadata_failure = None
        strategy_class.schema_failure = None
        registry.register(strategy_id, strategy_class)
    return registry


def _assert_bidirectional_pair(option: StrategyOption) -> None:
    assert option.runnable is (option.unrunnable_reason is None)
    assert (option.unrunnable_reason is not None) is (not option.runnable)


def _assert_profile_pair(option: StrategyOption) -> None:
    assert (option.profile is None) is (option.profile_id is None)
    if option.profile is not None:
        assert option.profile.id == option.profile_id


def _profile_payload(profile_id: str) -> StrategyProfileResponse:
    return StrategyProfileResponse(
        id=profile_id,
        family="trend",
        bar="4h",
        expected_win_rate=(0.0, 0.6),
        expected_payoff=(0.0, 3.0),
        tail_shape="right_fat",
        holding_horizon="",
        primary_metric="calmar",
        risk_adjusted_pref="sortino",
        profit_structure_to_preserve="test-edge",
        envelope_tolerance=0.0,
        envelope_status="provisional",
    )


def test_normal_and_all_seven_reasons_are_projected_without_unioning_membership() -> None:
    registry = _register(
        ("healthy", _FixtureStrategy),
        ("identity", _FixtureStrategy),
        ("declaration", _FixtureStrategy),
        ("deprecated", _FixtureStrategy),
        ("inactive", _FixtureStrategy),
        ("read-failed", _RuntimeReadFailure),
        ("not-in-catalog", _FixtureStrategy),
    )
    _RuntimeReadFailure.metadata_failure = RuntimeError("broken declaration")
    rows = [
        _row("healthy"),
        _row("catalog-only"),
        _row("identity", module_path="strategies.stale"),
        _row("declaration", min_history=1),
        _row("deprecated", is_deprecated=True),
        _row("inactive", is_active=False),
        _row("read-failed", adaptee_class=_RuntimeReadFailure),
    ]

    options = _repository(rows, registry).list().data

    assert [option.strategy_id for option in options] == [
        "healthy",
        "catalog-only",
        "identity",
        "declaration",
        "deprecated",
        "inactive",
        "read-failed",
    ]
    assert {option.strategy_id: option.unrunnable_reason for option in options} == {
        "healthy": None,
        "catalog-only": StrategyReconciliationState.CATALOG_ONLY,
        "identity": StrategyReconciliationState.IDENTITY_MISMATCH,
        "declaration": StrategyReconciliationState.DECLARATION_MISMATCH,
        "deprecated": StrategyReconciliationState.DEPRECATED,
        "inactive": StrategyReconciliationState.INACTIVE,
        "read-failed": StrategyReconciliationState.DECLARATION_READ_FAILED,
    }
    assert {option.strategy_id: option.profile_id for option in options} == {
        "healthy": "runnability-fixture-v1",
        "catalog-only": None,
        "identity": None,
        "declaration": None,
        "deprecated": None,
        "inactive": None,
        "read-failed": None,
    }
    assert options[0].profile is not None
    assert options[0].profile.model_dump() == asdict(_FixtureStrategy.get_metadata().profile)
    assert all(option.profile is None for option in options[1:])
    for option in options:
        _assert_bidirectional_pair(option)
        _assert_profile_pair(option)

    fallback = (
        _repository(
            [],
            _register(("allowlist-only", _FixtureStrategy)),
            table_exists=False,
        )
        .list()
        .data
    )
    assert len(fallback) == 1
    assert fallback[0].unrunnable_reason is StrategyReconciliationState.ALLOWLIST_ONLY
    assert fallback[0].profile_id is None
    assert fallback[0].profile is None
    _assert_bidirectional_pair(fallback[0])
    _assert_profile_pair(fallback[0])


def test_strategy_option_rejects_both_invalid_runnability_pairs() -> None:
    def option(
        *,
        runnable: bool,
        reason: StrategyReconciliationState | None,
    ) -> StrategyOption:
        return StrategyOption(
            strategy_id="fixture",
            display_name="Fixture",
            strategy_version="1.0.0",
            profile_id="declared-profile-unlike-fixture-v1",
            profile=_profile_payload("declared-profile-unlike-fixture-v1"),
            supported_timeframes=["1h"],
            required_indicators=[],
            min_history=1,
            default_params={},
            supported_money_management=[],
            money_management_availability=[],
            default_money_management={},
            is_active=True,
            is_deprecated=False,
            runnable=runnable,
            unrunnable_reason=reason,
            source="strategy_registry",
        )

    with pytest.raises(ValidationError, match="runnable must be true exactly"):
        option(
            runnable=True,
            reason=StrategyReconciliationState.INACTIVE,
        )
    with pytest.raises(ValidationError, match="runnable must be true exactly"):
        option(runnable=False, reason=None)


def test_strategy_option_rejects_profile_presence_and_identity_mismatches() -> None:
    values = {
        "strategy_id": "fixture",
        "display_name": "Fixture",
        "strategy_version": "1.0.0",
        "supported_timeframes": ["1h"],
        "required_indicators": [],
        "min_history": 1,
        "default_params": {},
        "supported_money_management": [],
        "money_management_availability": [],
        "default_money_management": {},
        "is_active": True,
        "is_deprecated": False,
        "runnable": True,
        "unrunnable_reason": None,
        "source": "strategy_registry",
    }

    with pytest.raises(ValidationError, match="both be present or both be null"):
        StrategyOption(
            **values,  # type: ignore[arg-type]
            profile_id="declared-profile",
            profile=None,
        )
    with pytest.raises(ValidationError, match="profile.id must equal profile_id"):
        StrategyOption(
            **values,  # type: ignore[arg-type]
            profile_id="declared-profile",
            profile=_profile_payload("different-profile"),
        )


def test_openapi_model_requires_exactly_the_closed_additive_runnability_contract() -> None:
    schema = StrategyOption.model_json_schema()

    assert {"runnable", "unrunnable_reason"} <= set(schema["required"])
    reason_schema = schema["properties"]["unrunnable_reason"]
    assert reason_schema["anyOf"] == [
        {
            "enum": [
                "catalog_only",
                "allowlist_only",
                "identity_mismatch",
                "inactive",
                "deprecated",
                "declaration_mismatch",
                "declaration_read_failed",
            ],
            "type": "string",
        },
        {"type": "null"},
    ]
    assert schema["properties"]["profile_id"]["anyOf"] == [
        {"type": "string"},
        {"type": "null"},
    ]
    assert "profile_id" in schema["required"]
    assert schema["properties"]["profile"]["anyOf"] == [
        {"$ref": "#/$defs/StrategyProfileResponse"},
        {"type": "null"},
    ]
    assert "profile" in schema["required"]

    profile_schema = schema["$defs"]["StrategyProfileResponse"]
    assert set(profile_schema["properties"]) == {field.name for field in fields(StrategyProfile)}
    assert set(profile_schema["required"]) == {field.name for field in fields(StrategyProfile)}
    for name in ("expected_win_rate", "expected_payoff"):
        assert profile_schema["properties"][name] == {
            "maxItems": 2,
            "minItems": 2,
            "prefixItems": [{"type": "number"}, {"type": "number"}],
            "title": name.replace("_", " ").title(),
            "type": "array",
        }


def test_profile_response_matches_dataclass_and_evidence_json_shape() -> None:
    declared = _FixtureStrategy.get_metadata().profile
    option = (
        _repository(
            [_row("fixture")],
            _register(("fixture", _FixtureStrategy)),
        )
        .list()
        .data[0]
    )

    assert set(StrategyProfileResponse.model_fields) == {
        field.name for field in fields(StrategyProfile)
    }
    assert option.profile is not None
    assert option.profile.model_dump() == asdict(declared)
    assert option.profile.model_dump(mode="json") == json.loads(json.dumps(asdict(declared)))
    assert option.profile.model_dump(mode="json")["expected_win_rate"] == [0.0, 0.6]
    assert option.profile.model_dump(mode="json")["expected_payoff"] == [0.0, 3.0]
    assert option.profile.holding_horizon == ""
    assert option.profile.envelope_tolerance == 0.0


def test_code_registry_profile_uses_the_same_present_and_null_conditions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = _register(("fixture", _FixtureStrategy))
    null_option = _repository([], registry, table_exists=False).list().data[0]
    assert null_option.profile_id is None
    assert null_option.profile is None
    _assert_profile_pair(null_option)

    def no_finding(*args: object, **kwargs: object) -> None:
        del args, kwargs

    monkeypatch.setattr(repository_module, "reconcile_strategy_entry", no_finding)
    present_option = _repository([], registry, table_exists=False).list().data[0]
    declared = _FixtureStrategy.get_metadata().profile
    assert present_option.profile_id == declared.id
    assert present_option.profile is not None
    assert present_option.profile.model_dump() == asdict(declared)
    _assert_profile_pair(present_option)


def test_committed_frontend_type_keeps_profile_ranges_as_two_number_tuples() -> None:
    repository_root = Path(__file__).parents[3]
    generated = (repository_root / "apps/web/src/api/schema.d.ts").read_text(encoding="utf-8")

    assert 'profile: components["schemas"]["StrategyProfileResponse"] | null;' in generated
    assert re.search(r"expected_win_rate:\s*\[\s*number,\s*number\s*\];", generated)
    assert re.search(r"expected_payoff:\s*\[\s*number,\s*number\s*\];", generated)


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"min_history": 1}, StrategyReconciliationState.DECLARATION_MISMATCH),
        (
            {"supported_timeframes": ["5m"]},
            StrategyReconciliationState.DECLARATION_MISMATCH,
        ),
        (
            {"required_indicators_json": [{"name": "RSI", "params": {"period": 14}}]},
            StrategyReconciliationState.DECLARATION_MISMATCH,
        ),
    ],
)
def test_each_registered_declaration_drift_is_unrunnable(
    overrides: dict[str, object],
    expected: StrategyReconciliationState,
) -> None:
    registry = _register(("fixture", _FixtureStrategy))
    row = _row("fixture")
    row.update(overrides)

    option = _repository([row], registry).list().data[0]

    assert option.unrunnable_reason is expected
    assert option.runnable is False


def test_overlapping_reasons_follow_the_canonical_precedence() -> None:
    identity_registry = _register(("identity", _FixtureStrategy))
    identity = (
        _repository(
            [_row("identity", module_path="strategies.stale", is_active=False)],
            identity_registry,
        )
        .list()
        .data[0]
    )
    assert identity.unrunnable_reason is StrategyReconciliationState.IDENTITY_MISMATCH

    declaration_registry = _register(("declaration", _FixtureStrategy))
    declaration = (
        _repository(
            [_row("declaration", min_history=1, is_deprecated=True)],
            declaration_registry,
        )
        .list()
        .data[0]
    )
    assert declaration.unrunnable_reason is StrategyReconciliationState.DECLARATION_MISMATCH

    read_registry = _register(("read", _RuntimeReadFailure))
    _RuntimeReadFailure.metadata_failure = RuntimeError("broken declaration")
    read_failed = (
        _repository(
            [_row("read", adaptee_class=_RuntimeReadFailure, is_active=False)],
            read_registry,
        )
        .list()
        .data[0]
    )
    assert read_failed.unrunnable_reason is StrategyReconciliationState.DECLARATION_READ_FAILED


def test_declaration_errors_and_system_exit_are_isolated_from_other_rows(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.ERROR, logger="web_api.repository")
    registry = _register(
        ("healthy", _FixtureStrategy),
        ("runtime", _RuntimeReadFailure),
        ("system-exit", _SystemExitReadFailure),
    )
    _RuntimeReadFailure.metadata_failure = RuntimeError("ordinary failure")
    _SystemExitReadFailure.schema_failure = SystemExit(19)

    options = (
        _repository(
            [
                _row("runtime", adaptee_class=_RuntimeReadFailure),
                _row("healthy"),
                _row("system-exit", adaptee_class=_SystemExitReadFailure),
            ],
            registry,
        )
        .list()
        .data
    )

    assert {option.strategy_id: option.unrunnable_reason for option in options} == {
        "runtime": StrategyReconciliationState.DECLARATION_READ_FAILED,
        "healthy": None,
        "system-exit": StrategyReconciliationState.DECLARATION_READ_FAILED,
    }
    messages = [record.getMessage() for record in caplog.records]
    assert any("runtime" in message for message in messages)
    assert any("system-exit" in message for message in messages)
    assert any(
        record.exc_info is not None and "ordinary failure" in str(record.exc_info[1])
        for record in caplog.records
    )
    assert any(
        record.exc_info is not None and "19" in str(record.exc_info[1]) for record in caplog.records
    )


def test_code_registry_isolates_and_logs_each_declaration_failure(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.ERROR, logger="web_api.repository")
    registry = _register(
        ("healthy", _FixtureStrategy),
        ("runtime-failure", _RuntimeReadFailure),
        ("system-exit-failure", _SystemExitReadFailure),
    )
    _RuntimeReadFailure.metadata_failure = RuntimeError("ordinary code-registry failure")
    _SystemExitReadFailure.schema_failure = SystemExit(23)

    options = _repository([], registry, table_exists=False).list().data

    assert [option.strategy_id for option in options] == [
        "healthy",
        "runtime-failure",
        "system-exit-failure",
    ]
    healthy, runtime_failure, system_exit_failure = options
    assert healthy.model_dump(exclude={"money_management_availability"}) == {
        "strategy_id": "healthy",
        "display_name": "Healthy",
        "strategy_version": "9.9.9",
        "profile_id": None,
        "profile": None,
        "supported_timeframes": ["4h"],
        "required_indicators": [{"name": "EMA", "params": {"period": 55}}],
        "min_history": 77,
        "default_params": {"edge": 3.5},
        "supported_money_management": [],
        "default_money_management": {},
        "is_active": True,
        "is_deprecated": False,
        "runnable": False,
        "unrunnable_reason": StrategyReconciliationState.ALLOWLIST_ONLY,
        "source": "code_registry",
    }
    for option in (runtime_failure, system_exit_failure):
        assert option.model_dump(exclude={"money_management_availability"}) == {
            "strategy_id": option.strategy_id,
            "display_name": option.strategy_id.replace("-", " ").title(),
            "strategy_version": "9.9.9",
            "profile_id": None,
            "profile": None,
            "supported_timeframes": [],
            "required_indicators": [],
            "min_history": 0,
            "default_params": {},
            "supported_money_management": [],
            "default_money_management": {},
            "is_active": True,
            "is_deprecated": False,
            "runnable": False,
            "unrunnable_reason": StrategyReconciliationState.ALLOWLIST_ONLY,
            "source": "code_registry",
        }

    messages = [record.getMessage() for record in caplog.records]
    assert any("runtime-failure" in message for message in messages)
    assert any("system-exit-failure" in message for message in messages)
    assert any(
        record.exc_info is not None and "ordinary code-registry failure" in str(record.exc_info[1])
        for record in caplog.records
    )
    assert any(
        record.exc_info is not None and "23" in str(record.exc_info[1]) for record in caplog.records
    )


def test_each_declaration_is_read_once_and_one_snapshot_fills_existing_fields() -> None:
    registry = _register(("fixture", _FixtureStrategy))
    _FixtureStrategy.metadata_calls = 0
    _FixtureStrategy.schema_calls = 0

    option = _repository([_row("fixture")], registry).list().data[0]

    assert (_FixtureStrategy.metadata_calls, _FixtureStrategy.schema_calls) == (1, 1)
    assert option.profile_id == "runnability-fixture-v1"
    assert option.model_dump(
        exclude={
            "runnable",
            "unrunnable_reason",
            "profile_id",
            "profile",
            "money_management_availability",
        }
    ) == {
        "strategy_id": "fixture",
        "display_name": "Row fixture",
        "strategy_version": "9.9.9",
        "supported_timeframes": ["4h"],
        "required_indicators": [{"name": "EMA", "params": {"period": 55}}],
        "min_history": 77,
        "default_params": {"edge": 3.5},
        "supported_money_management": [],
        "default_money_management": {},
        "is_active": True,
        "is_deprecated": False,
        "source": "strategy_registry",
    }

    _FixtureStrategy.metadata_calls = 0
    _FixtureStrategy.schema_calls = 0
    _repository([], registry, table_exists=False).list()
    assert (_FixtureStrategy.metadata_calls, _FixtureStrategy.schema_calls) == (1, 1)


@pytest.mark.parametrize(
    ("overrides", "runnable"),
    [
        ({}, True),
        ({"module_path": "strategies.stale"}, False),
        ({"min_history": 1}, False),
        ({"is_deprecated": True}, False),
        ({"is_active": False}, False),
    ],
)
def test_list_runnability_matches_adapter_manager_creation(
    overrides: dict[str, object],
    runnable: bool,
) -> None:
    row = _row("fixture")
    row.update(overrides)
    registry = _register(("fixture", _FixtureStrategy))
    option = _repository([row], registry).list().data[0]
    manager = AdapterManager(_Catalog([row]), registry, money_management_policies={})

    assert option.runnable is runnable
    if runnable:
        manager.create("fixture", {"strategy_id": "fixture", "params": {}})
    else:
        with pytest.raises((KeyError, ValueError, RuntimeError)):
            manager.create("fixture", {"strategy_id": "fixture", "params": {}})


def test_read_failure_and_membership_findings_are_also_rejected_by_manager() -> None:
    read_registry = _register(("read", _RuntimeReadFailure))
    read_row = _row("read", adaptee_class=_RuntimeReadFailure)
    _RuntimeReadFailure.metadata_failure = RuntimeError("broken declaration")
    option = _repository([read_row], read_registry).list().data[0]
    assert option.runnable is False
    with pytest.raises(RuntimeError, match="broken declaration"):
        AdapterManager(_Catalog([read_row]), read_registry, money_management_policies={}).create(
            "read", {"strategy_id": "read", "params": {}}
        )

    catalog_only = (
        _repository(
            [_row("catalog-only")],
            InProcessStrategyRegistry(),
        )
        .list()
        .data[0]
    )
    assert catalog_only.runnable is False
    with pytest.raises(KeyError, match="not registered"):
        AdapterManager(
            _Catalog([_row("catalog-only")]),
            InProcessStrategyRegistry(),
            money_management_policies={},
        ).create("catalog-only", {"strategy_id": "catalog-only", "params": {}})

    allowlist_registry = _register(("allowlist-only", _FixtureStrategy))
    allowlist_only = (
        _repository(
            [],
            allowlist_registry,
            table_exists=False,
        )
        .list()
        .data[0]
    )
    assert allowlist_only.runnable is False
    with pytest.raises(KeyError, match="allowlist-only"):
        AdapterManager(_Catalog([]), allowlist_registry, money_management_policies={}).create(
            "allowlist-only", {"strategy_id": "allowlist-only", "params": {}}
        )


# --- issue #66: a declared history_depth in the registered row ------------------------------

_EMA_55: dict[str, object] = {"name": "EMA", "params": {"period": 55}}


class _DepthFourStrategy(_FixtureStrategy):
    """The fixture strategy with its one series declared at ``history_depth`` 4."""

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.required_indicators = [{**_EMA_55, "history_depth": 4}]
        return metadata


class _DepthThreeAndFiveStrategy(_FixtureStrategy):
    """The same series declared twice, at 3 and at 5; its effective depth is 5."""

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.required_indicators = [
            {**_EMA_55, "history_depth": 3},
            {**_EMA_55, "history_depth": 5},
        ]
        return metadata


def test_a_malformed_registered_depth_leaves_the_listing_and_other_rows_intact() -> None:
    malformed: list[object] = ["4", 0, 101, True, 4.0, None]
    entries = [("healthy", _FixtureStrategy), ("deep", _DepthFourStrategy)]
    entries += [(f"malformed-{index}", _DepthFourStrategy) for index in range(len(malformed))]
    registry = _register(*entries)
    rows = [
        _row("healthy"),
        _row(
            "deep",
            adaptee_class=_DepthFourStrategy,
            required_indicators_json=[{**_EMA_55, "history_depth": 4}],
        ),
        *(
            _row(
                f"malformed-{index}",
                adaptee_class=_DepthFourStrategy,
                required_indicators_json=[{**_EMA_55, "history_depth": depth}],
            )
            for index, depth in enumerate(malformed)
        ),
    ]

    options = {option.strategy_id: option for option in _repository(rows, registry).list().data}

    assert options["healthy"].runnable is True
    assert options["healthy"].unrunnable_reason is None
    assert options["deep"].runnable is True
    assert options["deep"].required_indicators == [{**_EMA_55, "history_depth": 4}]
    for index in range(len(malformed)):
        option = options[f"malformed-{index}"]
        assert option.unrunnable_reason is StrategyReconciliationState.DECLARATION_MISMATCH
        assert option.runnable is False
        _assert_bidirectional_pair(option)


@pytest.mark.parametrize(
    ("adaptee_class", "registered", "runnable"),
    [
        (_DepthFourStrategy, [dict(_EMA_55)], False),
        (_DepthFourStrategy, [{**_EMA_55, "history_depth": 3}], False),
        (_DepthFourStrategy, [{**_EMA_55, "history_depth": 4}], True),
        (_DepthThreeAndFiveStrategy, [{**_EMA_55, "history_depth": 5}], True),
    ],
    ids=["row-without-depth", "row-depth-3", "row-depth-4", "code-3-and-5-row-5"],
)
def test_a_registered_depth_that_differs_from_the_code_is_unrunnable_and_refused_by_the_manager(
    adaptee_class: type[_FixtureStrategy],
    registered: list[dict[str, object]],
    runnable: bool,
) -> None:
    registry = _register(("healthy", _FixtureStrategy), ("deep", adaptee_class))
    row = _row("deep", adaptee_class=adaptee_class, required_indicators_json=registered)
    options = {
        option.strategy_id: option
        for option in _repository([_row("healthy"), row], registry).list().data
    }
    manager = AdapterManager(_Catalog([row]), registry, money_management_policies={})

    assert options["healthy"].runnable is True
    assert options["deep"].runnable is runnable
    if runnable:
        assert options["deep"].unrunnable_reason is None
        manager.create("deep", {"strategy_id": "deep", "params": {}})
    else:
        assert options["deep"].unrunnable_reason is StrategyReconciliationState.DECLARATION_MISMATCH
        with pytest.raises(ValueError):
            manager.create("deep", {"strategy_id": "deep", "params": {}})


def test_a_row_without_a_readable_declaration_and_malformed_entries_stays_in_the_listing() -> None:
    """A row the response cannot carry is listed as a minimal row rather than breaking the list."""
    registry = _register(("healthy", _FixtureStrategy), ("read-failed", _RuntimeReadFailure))
    _RuntimeReadFailure.metadata_failure = RuntimeError("broken declaration")
    malformed: list[object] = [42, {**_EMA_55, "history_depth": 4}]
    rows = [
        _row("healthy"),
        _row("catalog-only", required_indicators_json=malformed),
        _row(
            "read-failed",
            adaptee_class=_RuntimeReadFailure,
            required_indicators_json=malformed,
        ),
        _row("catalog-only-deep", required_indicators_json=[{**_EMA_55, "history_depth": 4}]),
    ]

    options = {option.strategy_id: option for option in _repository(rows, registry).list().data}

    assert list(options) == ["healthy", "catalog-only", "read-failed", "catalog-only-deep"]
    assert options["healthy"].runnable is True
    assert (
        options["catalog-only"].unrunnable_reason
        is StrategyReconciliationState.DECLARATION_READ_FAILED
    )
    assert options["catalog-only"].required_indicators == []
    assert (
        options["read-failed"].unrunnable_reason
        is StrategyReconciliationState.DECLARATION_READ_FAILED
    )
    assert options["read-failed"].required_indicators == []
    assert (
        options["catalog-only-deep"].unrunnable_reason is StrategyReconciliationState.CATALOG_ONLY
    )
    assert options["catalog-only-deep"].required_indicators == [{**_EMA_55, "history_depth": 4}]
    for option in options.values():
        _assert_bidirectional_pair(option)


def _nested_parameter(depth: int) -> object:
    nested: object = 55
    for _ in range(depth):
        nested = {"inner": nested}
    return nested


def test_a_catalog_only_row_with_a_deeply_nested_parameter_stays_in_the_http_listing() -> None:
    """A declaration the response cannot serialize is a minimal row, not HTTP 500."""
    registry = _register(("healthy", _FixtureStrategy), ("read-failed", _RuntimeReadFailure))
    _RuntimeReadFailure.metadata_failure = RuntimeError("broken declaration")
    deep = [{"name": "EMA", "params": {"period": _nested_parameter(1000)}}]
    shallow = [{"name": "EMA", "params": {"period": _nested_parameter(20)}}]
    rows = [
        _row("healthy"),
        _row("catalog-only-nested", required_indicators_json=deep),
        _row("read-failed", adaptee_class=_RuntimeReadFailure, required_indicators_json=deep),
        _row("catalog-only-shallow", required_indicators_json=shallow),
    ]
    options = _http_strategy_listing(_repository(rows, registry))

    assert list(options) == [
        "healthy",
        "catalog-only-nested",
        "read-failed",
        "catalog-only-shallow",
    ]
    assert options["healthy"]["runnable"] is True
    assert options["catalog-only-nested"]["unrunnable_reason"] == "declaration_read_failed"
    assert options["catalog-only-nested"]["required_indicators"] == []
    assert options["read-failed"]["unrunnable_reason"] == "declaration_read_failed"
    assert options["read-failed"]["required_indicators"] == []
    assert options["catalog-only-shallow"]["unrunnable_reason"] == "catalog_only"
    assert options["catalog-only-shallow"]["required_indicators"] == shallow


class _UnserializableDepthStrategy(_FixtureStrategy):
    """Deployed code whose one declaration carries a depth no JSON response can hold."""

    bad_depth: ClassVar[object] = object()

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.required_indicators = [{**_EMA_55, "history_depth": cls.bad_depth}]
        return metadata


class _SurrogateDepthStrategy(_UnserializableDepthStrategy):
    """A depth that is a string holding a lone surrogate: valid Python, not valid UTF-8."""

    bad_depth: ClassVar[object] = "\ud800"


_BAD_DEPTH_CLASSES = pytest.mark.parametrize(
    "bad_class",
    [_UnserializableDepthStrategy, _SurrogateDepthStrategy],
    ids=["object", "lone-surrogate"],
)


def _http_strategy_listing(repository: StrategyRepository) -> dict[str, dict[str, object]]:
    """``GET /api/v1/strategies`` answered by ``repository``, keyed by strategy id.

    The client is not entered with ``with``: Starlette runs the app's lifespan only then, so
    the deployed strategy registry is never built and no deployed declaration is read. The
    overridden dependency takes no arguments, so its database dependencies are not resolved.
    """
    app.dependency_overrides[strategy_repository] = lambda: repository
    try:
        response = TestClient(app).get("/api/v1/strategies")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200, response.text
    return {item["strategy_id"]: item for item in response.json()["data"]}


@pytest.mark.parametrize(
    ("registered", "reason"),
    [
        ([{**_EMA_55, "history_depth": 4}], "declaration_read_failed"),
        (None, "declaration_read_failed"),
    ],
    ids=["row-declares-indicators", "row-without-indicators"],
)
@_BAD_DEPTH_CLASSES
def test_a_discovered_strategy_whose_depth_cannot_be_serialized_stays_in_the_http_listing(
    registered: object,
    reason: str,
    bad_class: type[_UnserializableDepthStrategy],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Deployed code with a depth the response cannot carry is one minimal row, not HTTP 500."""
    registry = _register(("healthy", _FixtureStrategy), ("bad-depth", bad_class))
    rows = [
        _row("healthy"),
        _row("bad-depth", adaptee_class=bad_class, required_indicators_json=registered),
    ]

    with caplog.at_level(logging.WARNING, logger=repository_module.__name__):
        options = _http_strategy_listing(_repository(rows, registry))

    assert list(options) == ["healthy", "bad-depth"]
    assert options["healthy"]["runnable"] is True
    assert options["healthy"]["required_indicators"] == [_EMA_55]
    assert options["bad-depth"]["runnable"] is False
    assert options["bad-depth"]["unrunnable_reason"] == reason
    assert options["bad-depth"]["required_indicators"] == []
    assert options["bad-depth"]["profile"] is None
    _assert_one_boundary_record(caplog, "bad-depth")


@_BAD_DEPTH_CLASSES
def test_a_code_registry_strategy_whose_depth_cannot_be_serialized_stays_in_the_http_listing(
    bad_class: type[_UnserializableDepthStrategy],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Without a registry table the same code row is a minimal row."""
    registry = _register(("healthy", _FixtureStrategy), ("bad-depth", bad_class))

    with caplog.at_level(logging.WARNING, logger=repository_module.__name__):
        options = _http_strategy_listing(_repository([], registry, table_exists=False))

    assert set(options) == {"healthy", "bad-depth"}
    assert options["healthy"]["required_indicators"] == [_EMA_55]
    assert options["bad-depth"]["unrunnable_reason"] == "declaration_read_failed"
    assert options["bad-depth"]["required_indicators"] == []
    _assert_one_boundary_record(caplog, "bad-depth")


def test_a_catalog_only_row_whose_depth_is_a_lone_surrogate_stays_in_the_http_listing(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A row the JSON column carries as ``"\\ud800"`` cannot be encoded as UTF-8 in the response.

    It is listed as a minimal row next to a healthy row, not as HTTP 500.
    """
    registry = _register(("healthy", _FixtureStrategy))
    rows = [
        _row("healthy"),
        _row(
            "catalog-only-surrogate",
            required_indicators_json=[{**_EMA_55, "history_depth": "\ud800"}],
        ),
    ]

    with caplog.at_level(logging.WARNING, logger=repository_module.__name__):
        options = _http_strategy_listing(_repository(rows, registry))

    assert list(options) == ["healthy", "catalog-only-surrogate"]
    assert options["healthy"]["runnable"] is True
    assert options["healthy"]["required_indicators"] == [_EMA_55]
    assert options["catalog-only-surrogate"]["runnable"] is False
    assert options["catalog-only-surrogate"]["unrunnable_reason"] == "declaration_read_failed"
    assert options["catalog-only-surrogate"]["required_indicators"] == []
    _assert_one_boundary_record(caplog, "catalog-only-surrogate")


class _ExplodingDepth(int):
    """An ``int`` whose comparisons and ``__index__`` raise, as hostile code could declare."""

    failure: ClassVar[type[BaseException]] = RuntimeError

    def _explode(self, *args: object) -> bool:
        del args
        raise self.failure("history_depth cannot be compared")

    __index__ = _explode
    __lt__ = _explode
    __le__ = _explode
    __gt__ = _explode
    __ge__ = _explode
    __eq__ = _explode
    __ne__ = _explode
    __hash__ = int.__hash__


class _EqualityOnlyExplodingDepth(int):
    """An ``int`` that passes the bounds check and raises only when compared for equality."""

    def __eq__(self, other: object) -> bool:
        del other
        raise RuntimeError("history_depth cannot be compared for equality")

    def __ne__(self, other: object) -> bool:
        del other
        raise RuntimeError("history_depth cannot be compared for equality")

    __hash__ = int.__hash__


class _ExplodingDescriptor(Mapping[str, object]):
    """A declaration mapping that lists its keys but raises from ``get``."""

    def __init__(self) -> None:
        self._items: dict[str, object] = {**_EMA_55, "history_depth": 4}

    def __getitem__(self, key: str) -> object:
        return self._items[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._items)

    def __len__(self) -> int:
        return len(self._items)

    def get(self, key: str, default: object = None) -> object:
        del key, default
        raise LookupError("declaration cannot be read")


class _HostileDeclarationStrategy(_FixtureStrategy):
    """Deployed code whose one declaration raises while reconciliation reads or checks it."""

    declaration: ClassVar[Callable[[], object]] = staticmethod(
        lambda: {**_EMA_55, "history_depth": _ExplodingDepth(4)}
    )

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.required_indicators = [cast(dict[str, object], cls.declaration())]
        return metadata


class _ExplodingDepthStrategy(_HostileDeclarationStrategy):
    pass


class _EqualityOnlyDepthStrategy(_HostileDeclarationStrategy):
    declaration: ClassVar[Callable[[], object]] = staticmethod(
        lambda: {**_EMA_55, "history_depth": _EqualityOnlyExplodingDepth(4)}
    )


class _ExplodingDescriptorStrategy(_HostileDeclarationStrategy):
    declaration: ClassVar[Callable[[], object]] = staticmethod(_ExplodingDescriptor)


class _EqualityExplodingTimeframe(str):
    """A timeframe string that raises when compared for equality."""

    def __eq__(self, other: object) -> bool:
        del other
        raise RuntimeError("timeframe cannot be compared")

    def __ne__(self, other: object) -> bool:
        del other
        raise RuntimeError("timeframe cannot be compared")

    __hash__ = str.__hash__


class _ExplodingMinHistoryStrategy(_FixtureStrategy):
    """Well-formed series declarations, but a ``min_history`` whose equality raises."""

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.min_history = _EqualityOnlyExplodingDepth(77)
        return metadata


class _ExplodingTimeframeStrategy(_FixtureStrategy):
    """Well-formed series declarations, but a supported timeframe whose equality raises."""

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.supported_timeframes = [_EqualityExplodingTimeframe("4h")]
        return metadata


@pytest.mark.parametrize(
    ("hostile_class", "refusal"),
    [
        (_ExplodingDepthStrategy, "Adaptee required_indicators are malformed"),
        (_EqualityOnlyDepthStrategy, "Adaptee required_indicators are malformed"),
        (_ExplodingDescriptorStrategy, "Adaptee required_indicators are malformed"),
        (_ExplodingMinHistoryStrategy, "catalog and Adaptee declarations cannot be compared"),
        (_ExplodingTimeframeStrategy, "catalog and Adaptee declarations cannot be compared"),
    ],
    ids=[
        "int-subclass-raises",
        "int-subclass-equality-raises",
        "mapping-get-raises",
        "min-history-equality-raises",
        "timeframe-equality-raises",
    ],
)
def test_a_declaration_that_raises_during_reconciliation_stays_in_the_http_listing(
    hostile_class: type[_FixtureStrategy],
    refusal: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Any exception while one row's declarations are checked makes that row unrunnable.

    The row is listed as a declaration mismatch next to a healthy row, a warning names it,
    and the Manager still refuses to create it.
    """
    registry = _register(("healthy", _FixtureStrategy), ("hostile", hostile_class))
    hostile_row = _row(
        "hostile",
        adaptee_class=hostile_class,
        required_indicators_json=[{**_EMA_55, "history_depth": 4}],
    )
    rows = [_row("healthy"), hostile_row]

    with caplog.at_level(logging.WARNING):
        options = _http_strategy_listing(_repository(rows, registry))

    assert list(options) == ["healthy", "hostile"]
    assert options["healthy"]["runnable"] is True
    assert options["healthy"]["unrunnable_reason"] is None
    assert options["healthy"]["required_indicators"] == [_EMA_55]
    assert options["hostile"]["runnable"] is False
    assert options["hostile"]["unrunnable_reason"] == "declaration_mismatch"
    assert options["hostile"]["profile"] is None
    assert any(
        "hostile" in record.getMessage() and record.levelno == logging.WARNING
        for record in caplog.records
    )
    manager = AdapterManager(_Catalog([hostile_row]), registry, money_management_policies={})
    with pytest.raises(ValueError, match=refusal):
        manager.create("hostile", {"strategy_id": "hostile", "params": {}})


# --- issue #66: one boundary per listed row (design 2.1, 5.8, 6.15) ---------------------------

_CATALOG = "strategy_registry"
_CODE = "code_registry"
_PATHS = pytest.mark.parametrize("path", [_CATALOG, _CODE])
_FAULT_ID = "faulty"


def _assert_one_boundary_record(
    caplog: pytest.LogCaptureFixture, strategy_id: str, class_name: str | None = None
) -> None:
    """Exactly one row-boundary ERROR names the strategy and the exception class, plainly."""
    records = [
        record
        for record in caplog.records
        if record.name == repository_module.__name__
        and isinstance(record.msg, str)
        and "could not be listed" in record.msg
    ]
    assert len(records) == 1, [record.msg for record in records]
    [record] = records
    assert record.levelno == logging.ERROR
    assert record.exc_info is None
    arguments = cast(tuple[object, ...], record.args)
    assert all(type(argument) is str for argument in arguments)
    message = record.getMessage()
    assert strategy_id in message
    if class_name is not None:
        assert f"({class_name})" in message


def _assert_no_boundary_record(caplog: pytest.LogCaptureFixture) -> None:
    assert not any(
        isinstance(record.msg, str) and "could not be listed" in record.msg
        for record in caplog.records
    )


def _minimal_row(path: str, strategy_id: str) -> dict[str, object]:
    """The row ``_unlisted_option`` builds from plain values only (design 2.1)."""
    catalog = path == _CATALOG
    return {
        "strategy_id": strategy_id,
        "display_name": f"Row {strategy_id}" if catalog else strategy_id.replace("-", " ").title(),
        "strategy_version": "row-version" if catalog else "",
        "profile_id": None,
        "profile": None,
        "supported_timeframes": [],
        "required_indicators": [],
        "min_history": 0,
        "default_params": {},
        "supported_money_management": [],
        "money_management_availability": [],
        "default_money_management": {},
        "is_active": True,
        "is_deprecated": False,
        "runnable": False,
        "unrunnable_reason": "declaration_read_failed",
        "source": path,
    }


def _listing_repository(
    path: str,
    fault_class: type[_FixtureStrategy] | None,
    **row_overrides: object,
) -> tuple[StrategyRepository, InProcessStrategyRegistry]:
    """The healthy fixture strategy, and the faulty one when given, listed on ``path``."""
    entries: list[tuple[str, type[_FixtureStrategy]]] = [("healthy", _FixtureStrategy)]
    rows = [_row("healthy")]
    if fault_class is not None:
        entries.append((_FAULT_ID, fault_class))
        rows.append(_row(_FAULT_ID, adaptee_class=fault_class, **row_overrides))
    registry = _register(*entries)
    if path == _CATALOG:
        return _repository(rows, registry), registry
    return _repository([], registry, table_exists=False), registry


def _healthy_row(path: str) -> dict[str, object]:
    """The healthy row of the same listing without the faulty strategy."""
    repository, _registry = _listing_repository(path, None)
    return _http_strategy_listing(repository)["healthy"]


class _HealthyClient(_FixtureStrategy):
    pass


def test_the_http_listing_helper_does_not_build_the_deployed_registry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import web_api.main as main_module

    built: list[str] = []

    def refuse() -> InProcessStrategyRegistry:
        built.append("build_strategy_registry")
        raise RuntimeError("the deployed registry was built")

    monkeypatch.setattr(main_module, "build_strategy_registry", refuse)
    repository = _repository([], _register(("healthy", _HealthyClient)), table_exists=False)

    options = _http_strategy_listing(repository)

    assert list(options) == ["healthy"]
    assert options["healthy"]["unrunnable_reason"] == "allowlist_only"
    assert built == []
    # The contrast: entering the client runs the lifespan, which builds the registry.
    with pytest.raises(RuntimeError, match="the deployed registry was built"):
        with TestClient(app):
            pass
    assert built == ["build_strategy_registry"]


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


def _reset_counts() -> None:
    for counts in (BrokenErrorText.calls, BrokenName.calls):
        for name in counts:
            counts[name] = 0


def _assert_nothing_was_evaluated() -> None:
    assert BrokenErrorText.calls == {"__str__": 0, "__repr__": 0, "__format__": 0}
    assert BrokenName.calls == {"__str__": 0, "__repr__": 0, "__format__": 0}


@dataclass
class _CountedDepth:
    """A ``history_depth`` whose one field counts its reads and raises from read ``fails_from``."""

    level: int = 4
    fails_from: ClassVar[int] = 3
    instances: ClassVar[list[_CountedDepth]] = []

    def __post_init__(self) -> None:
        object.__setattr__(self, "reads", 0)
        type(self).instances.append(self)

    def __getattribute__(self, name: str) -> object:
        if name == "level":
            reads = cast(int, object.__getattribute__(self, "reads")) + 1
            object.__setattr__(self, "reads", reads)
            if reads >= type(self).fails_from:
                raise RuntimeError(f"history_depth was read {reads} times")
        return object.__getattribute__(self, name)


class _FirstReadRaisingDepth(_CountedDepth):
    fails_from: ClassVar[int] = 1
    instances: ClassVar[list[_CountedDepth]] = []


class _NeverRaisingDepth(_CountedDepth):
    fails_from: ClassVar[int] = 1_000_000
    instances: ClassVar[list[_CountedDepth]] = []


class _CountedDepthStrategy(_FixtureStrategy):
    """Declares its one series with a ``history_depth`` built fresh by each metadata read."""

    depth_class: ClassVar[type[_CountedDepth]] = _CountedDepth

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.required_indicators = [{**_EMA_55, "history_depth": cls.depth_class()}]
        return metadata


class _FirstReadRaisingStrategy(_CountedDepthStrategy):
    depth_class: ClassVar[type[_CountedDepth]] = _FirstReadRaisingDepth


class _CountingStrategy(_CountedDepthStrategy):
    depth_class: ClassVar[type[_CountedDepth]] = _NeverRaisingDepth


class _RaisingDepth(int):
    """A depth that passes the type check and raises ``BrokenErrorText`` on its bounds check."""

    def __ge__(self, other: object) -> bool:
        del other
        raise BrokenErrorText()


class _RaisingDepthStrategy(_FixtureStrategy):
    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        metadata.required_indicators = [{**_EMA_55, "history_depth": _RaisingDepth(4)}]
        return metadata


class _IntegerTimeframeStrategy(_FixtureStrategy):
    """``supported_timeframes=[3]``, which ``StrategyMetadata`` accepts."""

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        return replace(super().get_metadata(), supported_timeframes=cast(list[str], [3]))


class _FractionalHistoryStrategy(_FixtureStrategy):
    """``min_history=1.5``, which ``StrategyMetadata`` accepts."""

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        return replace(super().get_metadata(), min_history=cast(int, 1.5))


_REGISTERED_DEPTH_4 = [{**_EMA_55, "history_depth": 4}]


@pytest.mark.parametrize(
    ("fault_class", "outcome"),
    [
        (_CountedDepthStrategy, "listed"),
        (_FirstReadRaisingStrategy, "minimal"),
        (_RaisingDepthStrategy, "listed"),
        (_IntegerTimeframeStrategy, "minimal"),
        (_FractionalHistoryStrategy, "minimal"),
    ],
    ids=[
        "depth-raises-from-the-third-read",
        "depth-raises-from-the-first-read",
        "int-depth-raises-broken-error-text",
        "supported-timeframes-3",
        "min-history-1.5",
    ],
)
@_PATHS
def test_each_reviewed_declaration_fault_keeps_the_http_listing(
    path: str,
    fault_class: type[_FixtureStrategy],
    outcome: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.WARNING)
    _reset_counts()
    repository, registry = _listing_repository(
        path, fault_class, required_indicators_json=_REGISTERED_DEPTH_4
    )

    options = _http_strategy_listing(repository)

    assert sorted(options) == [_FAULT_ID, "healthy"]
    assert options["healthy"] == _healthy_row(path)
    fault = options[_FAULT_ID]
    assert fault["runnable"] is False
    if outcome == "minimal":
        assert fault == _minimal_row(path, _FAULT_ID)
        _assert_one_boundary_record(caplog, _FAULT_ID)
        return
    _assert_no_boundary_record(caplog)
    assert fault["unrunnable_reason"] == (
        "declaration_mismatch" if path == _CATALOG else "allowlist_only"
    )
    if fault_class is _CountedDepthStrategy:
        # The field is read once, inside the boundary; the response never reads it again.
        assert fault["required_indicators"] == [{**_EMA_55, "history_depth": {"level": 4}}]
    else:
        assert fault["required_indicators"] == _REGISTERED_DEPTH_4
        row = _row(
            _FAULT_ID, adaptee_class=fault_class, required_indicators_json=_REGISTERED_DEPTH_4
        )
        manager = AdapterManager(_Catalog([row]), registry, money_management_policies={})
        with pytest.raises(
            ValueError, match="Adaptee required_indicators are malformed: BrokenErrorText"
        ):
            manager.create(_FAULT_ID, {"strategy_id": _FAULT_ID, "params": {}})


class _InjectedFault(_FixtureStrategy):
    pass


_STEPS = ("lookup", "read", "reconcile", "row", "plain")
_INJECTED_ERRORS: dict[str, Callable[[], BaseException]] = {
    "RuntimeError": lambda: RuntimeError("injected"),
    "BrokenErrorText": BrokenErrorText,
    "BrokenNameError": _BrokenNameError,
    "KeyError": lambda: KeyError(_FAULT_ID),
}
_INJECTIONS = [
    (step, error)
    for step in _STEPS
    for error in _INJECTED_ERRORS
    if error != "KeyError" or step == "lookup"
]


def _inject(
    monkeypatch: pytest.MonkeyPatch,
    registry: InProcessStrategyRegistry,
    step: str,
    path: str,
    error: Callable[[], BaseException],
) -> None:
    """Make one listing step raise for the faulty strategy only."""

    def fails(strategy_id: object) -> bool:
        return strategy_id == _FAULT_ID

    if step == "lookup":
        original_get = registry.get

        def get(strategy_id: str) -> type[_FixtureStrategy]:
            if fails(strategy_id):
                raise error()
            return cast(type[_FixtureStrategy], original_get(strategy_id))

        monkeypatch.setattr(registry, "get", get)
    elif step == "read":
        original_read = StrategyRepository._read_declaration

        def read(self: StrategyRepository, strategy_id: str, strategy_class: object) -> object:
            if fails(strategy_id):
                raise error()
            return original_read(self, strategy_id, cast(Any, strategy_class))

        monkeypatch.setattr(StrategyRepository, "_read_declaration", read)
    elif step == "reconcile":
        original_reconcile = reconcile_strategy_entry

        def reconcile(strategy_id: str, *args: Any, **kwargs: Any) -> object:
            if fails(strategy_id):
                raise error()
            return original_reconcile(strategy_id, *args, **kwargs)

        monkeypatch.setattr(repository_module, "reconcile_strategy_entry", reconcile)
    elif step == "row" and path == _CATALOG:
        original_database_row = StrategyRepository._database_row

        def database_row(self: StrategyRepository, row: Mapping[str, object], *args: Any) -> object:
            if fails(row["strategy_id"]):
                raise error()
            return original_database_row(self, row, *args)

        monkeypatch.setattr(StrategyRepository, "_database_row", database_row)
    elif step == "row":
        original_code_row = StrategyRepository._code_row

        def code_row(self: StrategyRepository, strategy_id: str, *args: Any) -> object:
            if fails(strategy_id):
                raise error()
            return original_code_row(self, strategy_id, *args)

        monkeypatch.setattr(StrategyRepository, "_code_row", code_row)
    else:
        original_plain = repository_module._plain_option

        def plain(option: StrategyOption) -> StrategyOption:
            if fails(option.strategy_id):
                raise error()
            return original_plain(option)

        monkeypatch.setattr(repository_module, "_plain_option", plain)


@pytest.mark.parametrize(("step", "error"), _INJECTIONS, ids=[f"{s}-{e}" for s, e in _INJECTIONS])
@_PATHS
def test_a_failure_at_each_listing_step_is_contained_to_its_row(
    path: str,
    step: str,
    error: str,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.WARNING)
    healthy = _healthy_row(path)
    repository, registry = _listing_repository(path, _InjectedFault)
    _inject(monkeypatch, registry, step, path, _INJECTED_ERRORS[error])
    _reset_counts()

    options = _http_strategy_listing(repository)

    assert sorted(options) == [_FAULT_ID, "healthy"]
    assert options["healthy"] == healthy
    _assert_nothing_was_evaluated()
    if (step, error, path) == ("lookup", "KeyError", _CATALOG):
        # A catalog row whose class is not registered stays a catalog-only row.
        assert options[_FAULT_ID]["unrunnable_reason"] == "catalog_only"
        assert options[_FAULT_ID]["required_indicators"] == [_EMA_55]
        _assert_no_boundary_record(caplog)
        return
    assert options[_FAULT_ID] == _minimal_row(path, _FAULT_ID)
    _assert_one_boundary_record(caplog, _FAULT_ID, error)
    _assert_nothing_was_evaluated()


class _ExitingNotes(list[str]):
    """``__notes__`` whose iteration exits, as writing a traceback iterates them."""

    def __iter__(self) -> Iterator[str]:
        raise _NameExit()


def _noted_error() -> BaseException:
    error = RuntimeError("noted failure")
    error.__notes__ = _ExitingNotes(["a note"])
    return error


class _MetadataReadFailure(_FixtureStrategy):
    pass


@pytest.mark.parametrize(
    ("failure", "reader"),
    [
        ("runtime", "get_metadata"),
        ("broken-error-text", "get_metadata"),
        ("broken-error-text", "get_parameter_schema"),
        ("notes-exit", "get_metadata"),
    ],
)
@pytest.mark.parametrize(
    ("path", "identity"),
    [(_CATALOG, "same"), (_CATALOG, "different"), (_CODE, "same")],
    ids=["catalog-same-identity", "catalog-other-class", "code"],
)
def test_a_declaration_read_failure_keeps_its_main_row_in_the_http_listing(
    path: str,
    identity: str,
    failure: str,
    reader: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A real read failure is caught by the read handler and keeps the row main lists.

    Only when that handler's own log raises does the failure reach the row boundary.
    """
    caplog.set_level(logging.ERROR, logger=repository_module.__name__)
    healthy = _healthy_row(path)
    overrides: dict[str, object] = {} if identity == "same" else {"class_name": "Elsewhere"}
    repository, _registry = _listing_repository(path, _MetadataReadFailure, **overrides)
    failures: dict[str, Callable[[], BaseException]] = {
        "runtime": lambda: RuntimeError("ordinary failure"),
        "broken-error-text": BrokenErrorText,
        "notes-exit": _noted_error,
    }
    raised = failures[failure]()
    if reader == "get_metadata":
        _MetadataReadFailure.metadata_failure = raised
    else:
        _MetadataReadFailure.schema_failure = raised

    try:
        options = _http_strategy_listing(repository)
    finally:
        _MetadataReadFailure.metadata_failure = None
        _MetadataReadFailure.schema_failure = None

    assert sorted(options) == [_FAULT_ID, "healthy"]
    assert options["healthy"] == healthy
    row = options[_FAULT_ID]
    assert row["runnable"] is False
    if failure == "notes-exit":
        # The read handler's own log raised while writing the traceback: the boundary holds.
        assert row == _minimal_row(path, _FAULT_ID)
        _assert_one_boundary_record(caplog, _FAULT_ID, "_NameExit")
        return
    _assert_no_boundary_record(caplog)
    assert any(
        record.exc_info is not None
        and _FAULT_ID in record.getMessage()
        and "declaration could not be read" in record.getMessage()
        for record in caplog.records
    )
    common: dict[str, object] = {
        "strategy_id": _FAULT_ID,
        "strategy_version": "9.9.9",
        "profile_id": None,
        "profile": None,
        "supported_money_management": [],
        "default_money_management": {},
        "is_active": True,
        "is_deprecated": False,
        "runnable": False,
        "source": path,
    }
    shown = {key: row[key] for key in row if key != "money_management_availability"}
    if path == _CODE:
        assert shown == {
            **common,
            "display_name": "Faulty",
            "supported_timeframes": [],
            "required_indicators": [],
            "min_history": 0,
            "default_params": {},
            "unrunnable_reason": "allowlist_only",
        }
        return
    assert shown == {
        **common,
        "display_name": f"Row {_FAULT_ID}",
        "supported_timeframes": ["4h"],
        "required_indicators": [_EMA_55],
        "min_history": 77,
        "default_params": {"row": True},
        "unrunnable_reason": (
            "declaration_read_failed" if identity == "same" else "identity_mismatch"
        ),
    }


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
}

_STRATEGY_SOURCE = """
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
        STRATEGY_ID: ClassVar[str] = {strategy_id}
        VERSION: ClassVar[str] = "1.0.0"

        @classmethod
        def get_metadata(cls) -> StrategyMetadata:
            return StrategyMetadata(
                required_indicators=[{{"name": "EMA", "params": {{"period": 9}}}}],
                min_history=1,
                supported_timeframes=["1h"],
                profile=StrategyProfile(
                    id="{class_name}-profile",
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


@pytest.fixture
def plugin_package(tmp_path: Path) -> Iterator[ModuleType]:
    """A throwaway strategy package, so no deployed strategy file is touched."""
    name = f"_listing_fixture_{uuid.uuid4().hex}"
    root = tmp_path / name
    root.mkdir()
    (root / "__init__.py").write_text('"""Throwaway strategy package."""\n')
    sys.path.insert(0, str(tmp_path))
    try:
        yield importlib.import_module(name)
    finally:
        sys.path.remove(str(tmp_path))
        for module in [key for key in sys.modules if key == name or key.startswith(f"{name}.")]:
            sys.modules.pop(module, None)


def _write_module(package: ModuleType, name: str, source: str) -> ModuleType:
    (Path(package.__path__[0]) / f"{name}.py").write_text(textwrap.dedent(source))
    return importlib.import_module(f"{package.__name__}.{name}")


@pytest.mark.parametrize("id_class", ["FaultyId", "OrderingId"])
def test_a_discovered_strategy_id_that_is_a_str_subclass_keeps_the_http_listing(
    plugin_package: ModuleType, id_class: str
) -> None:
    _write_module(
        plugin_package,
        "healthy",
        _STRATEGY_SOURCE.format(class_name="Healthy", strategy_id='"aaa-healthy"'),
    )
    faulty = _write_module(
        plugin_package,
        "faulty",
        _ID_CLASS_SOURCE.format(id_class=id_class, methods=_ID_CLASS_METHODS[id_class])
        + _STRATEGY_SOURCE.format(class_name="Faulty", strategy_id=f'{id_class}("faulty-id")'),
    )
    found, faults = discover_strategies(plugin_package)
    assert faults == ()
    registry = InProcessStrategyRegistry()
    for strategy_id, adaptee_class in found.items():
        registry.register(strategy_id, adaptee_class)

    options = _http_strategy_listing(_repository([], registry, table_exists=False))

    assert list(options) == ["aaa-healthy", "faulty-id"]
    assert options["faulty-id"]["strategy_id"] == "faulty-id"
    assert options["faulty-id"]["display_name"] == "Faulty Id"
    assert options["faulty-id"]["unrunnable_reason"] == "allowlist_only"
    assert options["aaa-healthy"]["unrunnable_reason"] == "allowlist_only"
    assert faulty.CALLS == {}


def _assert_plain(value: object) -> None:
    """Every value is a Python built-in value, a response model, or an enum member."""
    if isinstance(value, BaseModel):
        for name in type(value).model_fields:
            _assert_plain(getattr(value, name))
        return
    if isinstance(value, Enum):
        return
    assert type(value) in {str, int, float, bool, type(None), list, dict, tuple}, type(value)
    if isinstance(value, list | tuple):
        for item in value:
            _assert_plain(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            assert type(key) is str
            _assert_plain(item)


@_PATHS
def test_the_http_response_reads_no_strategy_value_after_the_listing(
    path: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository, _registry = _listing_repository(
        path, _CountingStrategy, required_indicators_json=_REGISTERED_DEPTH_4
    )
    _NeverRaisingDepth.instances.clear()
    returned: list[tuple[int, StrategyListResponse]] = []
    original_list = StrategyRepository.list

    def counted_list(self: StrategyRepository) -> StrategyListResponse:
        response = original_list(self)
        returned.append((_reads(), response))
        return response

    monkeypatch.setattr(StrategyRepository, "list", counted_list)

    options = _http_strategy_listing(repository)

    [(reads_at_return, response)] = returned
    assert reads_at_return >= 1
    assert _reads() == reads_at_return
    listed = {option.strategy_id: option for option in response.data}
    assert options[_FAULT_ID] == listed[_FAULT_ID].model_dump(mode="json")
    assert options[_FAULT_ID]["required_indicators"] == [{**_EMA_55, "history_depth": {"level": 4}}]
    for option in response.data:
        _assert_plain(option)


def _reads() -> int:
    return sum(
        cast(int, object.__getattribute__(instance, "reads"))
        for instance in _NeverRaisingDepth.instances
    )


class _InfiniteToleranceStrategy(_FixtureStrategy):
    """A profile whose ``envelope_tolerance`` is infinite, which the profile types accept."""

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        metadata = super().get_metadata()
        return replace(metadata, profile=replace(metadata.profile, envelope_tolerance=float("inf")))


@_PATHS
def test_a_profile_that_cannot_be_read_back_is_contained_to_its_row(
    path: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.WARNING)
    healthy = _healthy_row(path)
    profile = _InfiniteToleranceStrategy.get_metadata().profile
    StrategyProfileResponse.model_validate(asdict(profile))
    repository, _registry = _listing_repository(path, _InfiniteToleranceStrategy)

    options = _http_strategy_listing(repository)

    assert sorted(options) == [_FAULT_ID, "healthy"]
    assert options["healthy"] == healthy
    if path == _CATALOG:
        assert options[_FAULT_ID] == _minimal_row(path, _FAULT_ID)
        _assert_one_boundary_record(caplog, _FAULT_ID, "ValidationError")
        return
    assert options[_FAULT_ID]["unrunnable_reason"] == "allowlist_only"
    assert options[_FAULT_ID]["profile"] is None
    _assert_no_boundary_record(caplog)
