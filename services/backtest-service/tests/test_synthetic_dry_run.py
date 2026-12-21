"""The synthetic dry run reaches every discovered strategy and stays out of operational code.

Design: ``docs/fullspec/author_check_and_scaffold_design.md`` section 3.4.1.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Final, cast

import pytest
from backtest_service.adapters.clock import BacktestClock
from backtest_service.adapters.evidence_schema import EVIDENCE_SCHEMA_VERSION
from backtest_service.config import RunConfig
from backtest_service.diagnostics import synthetic_dry_run
from backtest_service.diagnostics.synthetic_dry_run import (
    BASE,
    SYMBOL,
    DiscoveredRows,
    DryRunReport,
    SyntheticFeed,
    UnsupportedSyntheticTimeframe,
    dry_run,
    main,
    minute_candles,
    path_base,
    producible_width,
    run_config,
    run_strategy,
    synthetic_candles,
    synthetic_daily_candles,
    synthetic_hourly_candles,
    synthetic_timeframe,
)
from backtest_service.engine import Engine, RunResult
from core_lib.money_management import turtle_n_series
from core_lib.ports import DataFeed
from core_lib.strategy import AdapterClass, ParameterSchema, StrategyMetadata
from core_lib.types import Candle
from trading_plugins import discover_money_management, discover_strategies
from trading_plugins.author_check import representative_settings

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
_BACKTEST_PACKAGE = REPOSITORY_ROOT / "services" / "backtest-service" / "backtest_service"
_WEB_API_PACKAGE = REPOSITORY_ROOT / "services" / "web-api" / "web_api"
_DIAGNOSTICS_IMPORT = re.compile(r"^\s*(from|import)\s+backtest_service\.diagnostics\b", re.M)


def test_the_rows_come_from_discovery_and_cover_every_deployed_strategy() -> None:
    found, faults = discover_strategies()
    assert faults == ()
    rows = DiscoveredRows(found)

    listed = {str(row["strategy_id"]) for row in rows.list()}
    assert listed == set(found)
    for strategy_id, adaptee in found.items():
        row = rows.get(strategy_id)
        assert row["class_name"] == adaptee.__name__
        assert row["module_path"] == adaptee.__module__
        assert row["is_active"] is True and row["is_deprecated"] is False
    with pytest.raises(KeyError):
        rows.get("not-deployed")


def test_two_runs_of_vessel_reference_hash_the_same_and_the_evidence_is_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The closing criterion names ``vessel-reference``, which the old fixture left out."""
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    report = dry_run("vessel-reference", "manual")

    assert isinstance(report, DryRunReport)
    assert report.strategy_id == "vessel-reference" and report.mode == "manual"
    assert report.integrity_status == "passed"
    assert report.hashes_match is True
    assert len(report.evidence_hash) == 64
    assert report.warmup_candles >= 1
    assert sum(report.exit_reasons.values()) == report.trade_count
    assert (report.warning is None) == (report.trade_count > 0)
    assert list(tmp_path.glob("synthetic-dry-run-*")) == []


def test_an_unknown_strategy_or_mode_is_a_reported_error_not_a_crash(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["not-deployed", "manual"]) == 1
    error = json.loads(capsys.readouterr().out)
    assert "unknown strategy" in error["error"]

    assert main(["vessel-reference", "not-a-mode"]) == 1
    error = json.loads(capsys.readouterr().out)
    assert error["error"]

    assert main(["only-one-argument"]) == 1
    assert "usage" in json.loads(capsys.readouterr().out)["error"]


def test_settings_cannot_select_another_mode_than_the_one_reported(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """A ``mode`` inside the settings would run one policy under another's label."""
    with pytest.raises(ValueError, match="must not carry 'mode'"):
        dry_run("vessel-reference", "manual", {"mode": "turtle"})
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"mode": "turtle"}))
    assert main(["vessel-reference", "manual", str(settings)]) == 1
    assert "must not carry 'mode'" in json.loads(capsys.readouterr().out)["error"]


def test_the_command_line_prints_the_report_as_json(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"reward_risk": 1.5}))

    assert main(["vessel-reference", "manual", str(settings)]) == 0

    report = json.loads(capsys.readouterr().out)
    assert set(report) == {
        "strategy_id",
        "mode",
        "integrity_status",
        "trade_count",
        "exit_reasons",
        "warmup_candles",
        "evidence_hash",
        "hashes_match",
        "warning",
        "timeframe",
    }
    assert report["hashes_match"] is True
    assert report["timeframe"] == "1h"


def test_the_synthetic_path_is_the_one_the_acceptance_tests_were_written_on() -> None:
    """The length and seed are fixed; changing them changes every judgment made on the path."""
    assert (synthetic_dry_run.WARMUP_HOURS, synthetic_dry_run.EVALUATION_HOURS) == (320, 240)
    assert synthetic_dry_run.SEED == 20260923
    candles = synthetic_dry_run.synthetic_hourly_candles()
    assert len(candles) == 560
    assert candles[-1].close_time == synthetic_dry_run.BASE + timedelta(
        hours=synthetic_dry_run.EVALUATION_HOURS
    )


def test_no_operational_module_imports_the_diagnostics_package() -> None:
    """The stand-ins stay in ``diagnostics``; the service and web-api never import them."""
    # The pre-deployment command is the one module allowed to import the diagnostics: it is
    # a command, and the web-api must not import it either (checked below).
    allowed = {_BACKTEST_PACKAGE / "author_check.py"}
    offenders: list[str] = []
    for package in (_BACKTEST_PACKAGE, _WEB_API_PACKAGE):
        for path in sorted(package.rglob("*.py")):
            if "diagnostics" in path.parts or path in allowed:
                continue
            if _DIAGNOSTICS_IMPORT.search(path.read_text()):
                offenders.append(str(path.relative_to(REPOSITORY_ROOT)))
    assert offenders == []
    command_import = re.compile(r"^\s*(from|import)\s+backtest_service\.author_check\b", re.M)
    assert not any(
        command_import.search(path.read_text()) for path in _WEB_API_PACKAGE.rglob("*.py")
    )


# --- the declared timeframe (issue #69, docs/design-issue-69-dry-run-declared-timeframe.md) ---

_VESSEL = "vessel-reference"
_DAY = timedelta(days=1)
_MIDNIGHT = datetime(2026, 1, 1, tzinfo=UTC)
_FAR_PAST = datetime(2000, 1, 1, tzinfo=UTC)
_FAR_FUTURE = datetime(2100, 1, 1, tzinfo=UTC)

# Captured at HEAD 86fe3c4, before the timeframe change, with the serialization of _digest.
_PATH_1H_SHA256: Final = "76097e983db1623e629ad5f3be6b6345a3979ee3180634005c39f89d2e210c82"
_MINUTES_1H_SHA256: Final = "f8e1597c8614719380ea5bae1d91afe144eeebe05395c487b90e38fee45792c8"
_DAILY_SHA256: Final = "01e25f7745b116027cc0dc6af80c2abbd34b8615099751389a416b0b99f738c7"

_EngineRuns = list[tuple[RunConfig, DataFeed]]


def _digest(candles: Iterable[Candle]) -> str:
    """SHA-256 of the JSON list of every bar's fields, in the order captured before the change."""
    rows = [
        [
            candle.symbol,
            candle.exchange,
            candle.timeframe,
            candle.open_time.isoformat(),
            candle.close_time.isoformat(),
            candle.open,
            candle.high,
            candle.low,
            candle.close,
            candle.volume,
            candle.quote_volume,
            candle.trade_count,
        ]
        for candle in candles
    ]
    return hashlib.sha256(json.dumps(rows).encode("utf-8")).hexdigest()


def _declaring(
    strategy_id: str,
    timeframes: Sequence[str],
    *,
    extra_indicator: Mapping[str, object] | None = None,
) -> AdapterClass:
    """A deployed strategy class whose declaration differs only in its timeframes.

    It keeps the base class's id, name, and module, because the strategy checks its own id.
    """
    base = discover_strategies()[0][strategy_id]

    def get_metadata(cls: type) -> StrategyMetadata:
        del cls
        metadata = base.get_metadata()
        indicators = list(metadata.required_indicators)
        if extra_indicator is not None:
            indicators.append(dict(extra_indicator))
        return replace(
            metadata, supported_timeframes=list(timeframes), required_indicators=indicators
        )

    variant = type(
        base.__name__,
        (base,),
        {"get_metadata": classmethod(get_metadata), "__module__": base.__module__},
    )
    return cast(AdapterClass, variant)


def _install(monkeypatch: pytest.MonkeyPatch, variant: AdapterClass) -> dict[str, AdapterClass]:
    found = dict(discover_strategies()[0])
    found[_VESSEL] = variant
    monkeypatch.setattr(synthetic_dry_run, "_discovered", lambda: found)
    return found


def _record_engine_runs(monkeypatch: pytest.MonkeyPatch) -> tuple[_EngineRuns, list[str]]:
    """Record the configuration and the feed of every Engine run the module starts, and the
    Evidence hash each run returns."""
    runs: _EngineRuns = []
    evidence_hashes: list[str] = []

    class _RecordingEngine(Engine):
        def __init__(self, feed: DataFeed, *args: Any, **kwargs: Any) -> None:
            super().__init__(feed, *args, **kwargs)
            self._recorded_feed = feed

        def run(self, config: RunConfig) -> RunResult:
            runs.append((config, self._recorded_feed))
            result = super().run(config)
            evidence_hashes.append(result.evidence_hash)
            return result

    monkeypatch.setattr(synthetic_dry_run, "Engine", _RecordingEngine)
    return runs, evidence_hashes


def _record_clock_inputs(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Record the digest of the bars every clock is built from."""
    digests: list[str] = []
    original = BacktestClock.from_candles

    def recording(candles: Iterable[Candle]) -> BacktestClock:
        listed = list(candles)
        digests.append(_digest(listed))
        return original(listed)

    monkeypatch.setattr(BacktestClock, "from_candles", staticmethod(recording))
    return digests


def _evidence_rows(result: RunResult, query: str) -> list[tuple[Any, ...]]:
    with sqlite3.connect(result.evidence_path) as connection:
        return connection.execute(query).fetchall()


def _entry_volatility(result: RunResult) -> list[tuple[datetime, datetime, float]]:
    """(decision time, volatility_timestamp, volatility) of every entry SIGNAL."""
    entries: list[tuple[datetime, datetime, float]] = []
    for decision_ms, metadata_json in _evidence_rows(
        result,
        "SELECT decision_ts, metadata_json FROM SIGNAL WHERE stop_loss IS NOT NULL "
        "ORDER BY decision_ts",
    ):
        money = json.loads(metadata_json)["money_management"]
        entries.append(
            (
                datetime.fromtimestamp(decision_ms / 1000, tz=UTC),
                datetime.fromisoformat(money["volatility_timestamp"]),
                float(money["volatility"]),
            )
        )
    return entries


def test_the_synthetic_timeframe_prefers_1h_then_the_shortest_producible() -> None:
    for declared in (["1h"], ["1h", "4h"], ["4h", "1h"], ["15m", "1h"]):
        assert synthetic_timeframe(declared) == "1h", declared
    expected = {
        ("4h",): "4h",
        ("4h", "15m"): "15m",
        ("15m", "4h"): "15m",
        ("1d", "4h"): "4h",
        ("1d",): "1d",
        ("2h", "120m"): "2h",
        ("120m", "2h"): "120m",
        ("1d", "24h"): "1d",
        ("24h", "1d"): "24h",
        ("60m",): "60m",
        ("1m",): "1m",
        # Unproducible entries are skipped, never raised on.
        ("1000000000d", "4h"): "4h",
        ("7h", "4h"): "4h",
        ("1w", "2d", "15m"): "15m",
        ("4h", "99999999999999999999m"): "4h",
    }
    for declared_tuple, chosen in expected.items():
        assert synthetic_timeframe(list(declared_tuple)) == chosen, declared_tuple

    for refused in ("7h", "5h", "2d", "1w", "90s", "", "1000000000d", "99999999999999999999m"):
        assert producible_width(refused) is None, refused
    for one_day in ("1d", "24h", "1440m"):
        assert producible_width(one_day) == _DAY
    assert producible_width("12h") == timedelta(hours=12)

    assert path_base("1h") == BASE and path_base("15m") == BASE
    for wide in ("4h", "12h", "1d", "24h"):
        assert path_base(wide) == _MIDNIGHT, wide


def test_an_unproducible_declaration_is_refused_before_any_run(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for declared in (["2d"], ["7h"], ["1w"], ["1000000000d"], []):
        with pytest.raises(UnsupportedSyntheticTimeframe) as caught:
            synthetic_timeframe(declared)
        assert repr(declared) in str(caught.value)
        assert isinstance(caught.value, ValueError)

    _install(monkeypatch, _declaring(_VESSEL, ["2d"]))
    made: list[str] = []

    class _RecordingDirectory(tempfile.TemporaryDirectory[str]):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            made.append(self.name)

    # The module calls tempfile.TemporaryDirectory through the shared tempfile module.
    monkeypatch.setattr(tempfile, "TemporaryDirectory", _RecordingDirectory)
    constructed: list[object] = []

    class _CountingEngine(Engine):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            constructed.append(self)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(synthetic_dry_run, "Engine", _CountingEngine)

    with pytest.raises(UnsupportedSyntheticTimeframe, match=re.escape("['2d']")):
        dry_run(_VESSEL, "manual")
    assert len(made) == 1
    assert not Path(made[0]).exists()
    assert constructed == []

    assert main([_VESSEL, "manual"]) == 1
    error = json.loads(capsys.readouterr().out)["error"]
    assert error.startswith(
        "UnsupportedSyntheticTimeframe: the synthetic dry run cannot produce any declared "
        "timeframe ['2d']"
    )
    assert constructed == []


def test_the_1h_inputs_are_the_pre_change_inputs() -> None:
    path = synthetic_hourly_candles()
    assert len(path) == 560
    assert _digest(path) == _PATH_1H_SHA256
    minutes = minute_candles(path)
    assert len(minutes) == 33_600
    assert _digest(minutes) == _MINUTES_1H_SHA256
    daily = synthetic_daily_candles()
    assert len(daily) == 70
    assert _digest(daily) == _DAILY_SHA256

    assert synthetic_candles("1h") == path
    assert SyntheticFeed(path).candles(SYMBOL, "1d", path[-1].close_time) == daily


# The seven strategies that declared 1h at HEAD 86fe3c4 and their twelve deployed modes, with
# the stage 6 results captured there (design table G). A strategy deployed later is not added.
_BASELINE_1H_PAIRS: Final = (
    ("bollinger-band-bounce", "manual"),
    ("bollinger-rsi-reversion", "manual"),
    ("bollinger-rsi-reversion", "signal-exit-atr"),
    ("bollinger-rsi-reversion", "turtle"),
    ("donchian-breakout-atr", "manual"),
    ("macd-ema200-zero-line", "manual"),
    ("supertrend-ema200-flip", "manual"),
    ("supertrend-ema200-flip", "signal-exit-atr"),
    ("supertrend-ema200-flip", "turtle"),
    ("three-bar-reversion", "manual"),
    ("vessel-reference", "manual"),
    ("vessel-reference", "turtle"),
)

# Keyed by Evidence schema version: a new schema version gets a new key, the old one stays.
_BASELINE_1H_RESULTS: Final[
    Mapping[str, Mapping[tuple[str, str], tuple[str, int, Mapping[str, int], int]]]
] = {
    "1.12.0": {
        ("bollinger-band-bounce", "manual"): (
            "1df12ce8ef549dc6d75e2a743064ec6f677ed8476c0e831739e1ae7f03502ca8",
            10,
            {"STOP_LOSS": 5, "TAKE_PROFIT": 5},
            20,
        ),
        ("bollinger-rsi-reversion", "manual"): (
            "7787bc139bf354eb578555301951122836f0ab396f8156fd3d850072e8bc27a3",
            5,
            {"SIGNAL_EXIT": 5},
            20,
        ),
        ("bollinger-rsi-reversion", "signal-exit-atr"): (
            "0c791bcb2d596587800305f434d6781f783fe811d87e6f7d570405e86450d237",
            5,
            {"SIGNAL_EXIT": 5},
            20,
        ),
        ("bollinger-rsi-reversion", "turtle"): (
            "819a487e2d39dcb49077bf177f971f4c33e72ec80f3176ad6f0cc43158708aa1",
            5,
            {"SIGNAL_EXIT": 5},
            20,
        ),
        ("donchian-breakout-atr", "manual"): (
            "2e7aaa64b7915b4fc9939c0731cc8e216b0d4da1c4259d14e9b4028a418cacb7",
            14,
            {"STOP_LOSS": 9, "TAKE_PROFIT": 5},
            21,
        ),
        ("macd-ema200-zero-line", "manual"): (
            "1163e0b4586770ce660bc7488d41f6718f18636ce0dbab1a848071f89e8cf4b5",
            2,
            {"STOP_LOSS": 2},
            200,
        ),
        ("supertrend-ema200-flip", "manual"): (
            "2e16a366fdec0f0b0d61410a88007b9b150b020b25dc15bfb9a2cb24f023a003",
            14,
            {"END_OF_DATA": 1, "SIGNAL_EXIT": 4, "STOP_LOSS": 5, "TAKE_PROFIT": 4},
            200,
        ),
        ("supertrend-ema200-flip", "signal-exit-atr"): (
            "e9149f3fb578070c6586d75fd8e0be14ebd5707f3da78926ca237319e0a9c4a7",
            9,
            {"END_OF_DATA": 1, "SIGNAL_EXIT": 5, "STOP_LOSS": 3},
            200,
        ),
        ("supertrend-ema200-flip", "turtle"): (
            "96d893f05aec570655ccced0aa12e55d5d3dd2149d55d1abaa3bd8bf4c765274",
            8,
            {"END_OF_DATA": 1, "SIGNAL_EXIT": 7},
            200,
        ),
        ("three-bar-reversion", "manual"): (
            "6a7edd922136675cd63b647bdef24a6543ef63bacc9eab01dd378894e469242f",
            13,
            {"END_OF_DATA": 1, "STOP_LOSS": 9, "TAKE_PROFIT": 3},
            14,
        ),
        ("vessel-reference", "manual"): (
            "fc1b22274ba5df84601b9cc2a820821c17159dccdb777ea93d76fd589bdad0ac",
            26,
            {"END_OF_DATA": 1, "SIGNAL_EXIT": 8, "STOP_LOSS": 9, "TAKE_PROFIT": 8},
            21,
        ),
        ("vessel-reference", "turtle"): (
            "ebf33a7629282834a575bd5e548c40a80b763272288ac033621707905052bd92",
            11,
            {"END_OF_DATA": 1, "SIGNAL_EXIT": 10},
            21,
        ),
    },
    # Captured from main 54f86cf, which has #104 and not the #69 change.
    "1.13.0": {
        ("bollinger-band-bounce", "manual"): (
            "b395e265ffbdde33e8a17ca185176945aa682d12093f59cc6edeb4e5adfe950c",
            10,
            {"STOP_LOSS": 5, "TAKE_PROFIT": 5},
            20,
        ),
        ("bollinger-rsi-reversion", "manual"): (
            "4a734e2fd9ce58dfc0cadc147a30b85830fc3135ca5a7b43808189d24c4bfcfa",
            5,
            {"SIGNAL_EXIT": 5},
            20,
        ),
        ("bollinger-rsi-reversion", "signal-exit-atr"): (
            "0224715895ff90a36567d090bd2bf7a29d1e6eb5ae79710826bb4f848a5f183f",
            5,
            {"SIGNAL_EXIT": 5},
            20,
        ),
        ("bollinger-rsi-reversion", "turtle"): (
            "668eadfc3320e04b45638d668c88374ec11b7964c8290d0e2dc0c2f9685bc12a",
            5,
            {"SIGNAL_EXIT": 5},
            20,
        ),
        ("donchian-breakout-atr", "manual"): (
            "4efaae1c36cb0ad10fba41406c6393e4bdca9d223c3c342f1c8b7d7046c30a25",
            14,
            {"STOP_LOSS": 9, "TAKE_PROFIT": 5},
            21,
        ),
        ("macd-ema200-zero-line", "manual"): (
            "6e3cb2357de5540191a47e046cb1f58fa331c79ad48cb0cd8c2e78a6ecfd28f0",
            2,
            {"STOP_LOSS": 2},
            200,
        ),
        ("supertrend-ema200-flip", "manual"): (
            "8ed4a6e53369c34f8acdaea723368c121069b19456c09237899c8fd1ac0defe0",
            14,
            {"END_OF_DATA": 1, "SIGNAL_EXIT": 4, "STOP_LOSS": 5, "TAKE_PROFIT": 4},
            200,
        ),
        ("supertrend-ema200-flip", "signal-exit-atr"): (
            "80ce3a1aaa94117414db3207a50a552e7f00d8c8321ce996614786d5e5eaa9d3",
            9,
            {"END_OF_DATA": 1, "SIGNAL_EXIT": 5, "STOP_LOSS": 3},
            200,
        ),
        ("supertrend-ema200-flip", "turtle"): (
            "fb616f4aa4c658c8031dd596246d294f2f326dc4419b71222dd3878434116db8",
            8,
            {"END_OF_DATA": 1, "SIGNAL_EXIT": 7},
            200,
        ),
        ("three-bar-reversion", "manual"): (
            "cb71262bbfbb2caf84bf6ab11cbdec13c45afc1f6acae1c15665e8b94a616f5e",
            13,
            {"END_OF_DATA": 1, "STOP_LOSS": 9, "TAKE_PROFIT": 3},
            14,
        ),
        ("vessel-reference", "manual"): (
            "9038a1a753ea3e297673e0b5968eb7cd6e4d5bcea3a9e02274028968bc8e214f",
            26,
            {"END_OF_DATA": 1, "SIGNAL_EXIT": 8, "STOP_LOSS": 9, "TAKE_PROFIT": 8},
            21,
        ),
        ("vessel-reference", "turtle"): (
            "1aab893524bb0e6e78bd4d68ee7499c4591a78480de6215d57a208a89c06e5a9",
            11,
            {"END_OF_DATA": 1, "SIGNAL_EXIT": 10},
            21,
        ),
    },
}


def _pre_change_config(
    strategy_id: str, run_name: str, money_management: Mapping[str, object], profile_ref: str
) -> RunConfig:
    """The configuration ``run_config`` built at HEAD 86fe3c4, written out field by field."""
    return RunConfig.model_validate(
        {
            "run_name": run_name,
            "strategy_id": strategy_id,
            "params": {},
            "symbol": "BTCUSDT",
            "exchange": "binance",
            "timeframe": "1h",
            "market_type": "futures",
            "data_source": "synthetic-regime-fixture",
            "start": datetime(2026, 1, 1, 1, tzinfo=UTC),
            "end": datetime(2026, 1, 11, 1, tzinfo=UTC),
            "initial_capital": Decimal("10000"),
            "risk_per_trade": 0.01,
            "money_management": dict(money_management),
            "cost_values": {
                "futures_taker_fee_rate": Decimal("0.0004"),
                "futures_entry_slippage_rate": Decimal("0"),
                "exit_slippage_rate": Decimal("0"),
                "funding_fallback_rate": Decimal("0"),
            },
            "profile_ref": profile_ref,
            "seed": 7,
        }
    )


@pytest.mark.parametrize(("strategy_id", "mode"), _BASELINE_1H_PAIRS)
def test_the_baseline_1h_strategies_keep_their_pre_change_dry_run_results(
    strategy_id: str, mode: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    results = _BASELINE_1H_RESULTS.get(EVIDENCE_SCHEMA_VERSION)
    if results is None:
        pytest.fail(
            f"Evidence schema {EVIDENCE_SCHEMA_VERSION} has no 1h baseline: add a new key with "
            "the values captured before the change that moved the schema; keep the old key"
        )
    found = discover_strategies()[0]
    cls = found.get(strategy_id)
    if cls is None or "1h" not in cls.get_metadata().supported_timeframes:
        pytest.fail(
            f"baseline strategy {strategy_id} is no longer deployed with 1h; the baseline "
            "changed, so correct this table in the same changeset and say why"
        )
    settings, missing = representative_settings(
        cls, mode, discover_money_management()[0][mode], None
    )
    assert missing == frozenset()
    runs, evidence_hashes = _record_engine_runs(monkeypatch)
    clock_inputs = _record_clock_inputs(monkeypatch)

    report = dry_run(strategy_id, mode, settings)

    evidence_hash, trade_count, exit_reasons, warmup_candles = results[(strategy_id, mode)]
    assert report.evidence_hash == evidence_hash
    assert report.trade_count == trade_count
    assert dict(report.exit_reasons) == exit_reasons
    assert report.warmup_candles == warmup_candles
    assert report.integrity_status == "passed"
    assert report.hashes_match is True
    assert report.timeframe == "1h"
    # Each run's own hash, read where the Engine returns it rather than through the report.
    assert evidence_hashes == [evidence_hash, evidence_hash]

    assert [config.run_name for config, _ in runs] == [
        f"acceptance-{strategy_id}",
        f"again-{strategy_id}",
    ]
    profile_ref = cls.get_metadata().profile.id
    for config, feed in runs:
        assert config == _pre_change_config(
            strategy_id, config.run_name, {"mode": mode, **settings}, profile_ref
        )
        assert isinstance(feed, SyntheticFeed)
        assert _digest(feed.candles(SYMBOL, "1h", _FAR_FUTURE)) == _PATH_1H_SHA256
        assert _digest(feed.candles(SYMBOL, "1m", _FAR_FUTURE)) == _MINUTES_1H_SHA256
        assert _digest(feed.candles(SYMBOL, "1d", _FAR_FUTURE)) == _DAILY_SHA256
        assert _digest(feed.source_candles(SYMBOL, _FAR_PAST, _FAR_FUTURE)) == _MINUTES_1H_SHA256
    assert clock_inputs == [_PATH_1H_SHA256, _PATH_1H_SHA256]


def test_a_4h_only_strategy_runs_on_the_utc_4h_grid_over_the_same_prices(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    found = _install(monkeypatch, _declaring(_VESSEL, ["4h"]))

    report = dry_run(_VESSEL, "manual")
    assert report.timeframe == "4h"
    assert report.integrity_status == "passed"
    assert report.hashes_match is True

    path = synthetic_candles("4h")
    assert len(path) == 560
    assert all(int(candle.open_time.timestamp()) % 14_400 == 0 for candle in path)
    assert path[0].open_time == datetime(2025, 11, 8, 16, tzinfo=UTC)
    assert path[320].open_time == _MIDNIGHT
    assert path[-1].close_time == datetime(2026, 2, 10, tzinfo=UTC)
    assert [candle.close for candle in path] == [
        candle.close for candle in synthetic_hourly_candles()
    ]
    assert len(minute_candles(path)) == 134_400

    config = run_config(_VESSEL, {"mode": "manual"}, strategies=found)
    assert config.timeframe == "4h"
    assert config.start == _MIDNIGHT
    assert config.end - config.start == timedelta(hours=960)


def test_the_daily_series_reaches_the_end_of_a_longer_window(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = synthetic_candles("4h")
    daily = SyntheticFeed(path).candles(SYMBOL, "1d", path[-1].close_time)
    assert len(daily) == 100
    assert daily[-1].close_time == datetime(2026, 2, 10, tzinfo=UTC)
    assert daily[:70] == synthetic_daily_candles()

    _install(monkeypatch, _declaring(_VESSEL, ["4h"]))
    result = run_strategy(_VESSEL, {"mode": "turtle"}, tmp_path)
    assert result.integrity_status == "passed"
    entries = _entry_volatility(result)
    assert entries
    for decided, volatility_at, _ in entries:
        assert volatility_at == decided.replace(hour=0, minute=0, second=0, microsecond=0)
    # A daily series that stopped at 2026-01-11 would hold every later N at that day.
    assert any(volatility_at > datetime(2026, 1, 11, tzinfo=UTC) for _, volatility_at, _ in entries)


def test_a_path_one_day_wide_is_its_own_daily_series(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    day_path = synthetic_candles("1d")
    end = day_path[-1].close_time
    assert SyntheticFeed(day_path).candles(SYMBOL, "1d", end) == day_path
    for spelling in ("24h", "1440m"):
        path = synthetic_candles(spelling)
        feed = SyntheticFeed(path)
        assert feed.candles(SYMBOL, "1d", end) == [
            replace(candle, timeframe="1d") for candle in path
        ]
        assert feed.candles(SYMBOL, spelling, end) == path
    for spelling in ("1d", "24h", "1440m"):
        with pytest.raises(ValueError, match="a path one day wide is its own daily series"):
            SyntheticFeed(synthetic_candles(spelling), daily=synthetic_daily_candles())

    _install(monkeypatch, _declaring(_VESSEL, ["1d"]))
    result = run_strategy(_VESSEL, {"mode": "turtle"}, tmp_path)
    assert result.integrity_status == "passed"
    assert _evidence_rows(result, "SELECT timeframe FROM BACKTEST_RUN_LOCAL") == [("1d",)]
    path_n = dict(turtle_n_series(day_path, period=20))
    entries = _entry_volatility(result)
    assert entries
    for _, volatility_at, volatility in entries:
        assert volatility == path_n[volatility_at]


def test_the_feed_serves_its_path_minutes_and_daily_only() -> None:
    path = synthetic_candles("4h")
    feed = SyntheticFeed(path)
    end = path[-1].close_time
    assert feed.candles(SYMBOL, "4h", end) == path
    assert feed.candles(SYMBOL, "1m", end) == minute_candles(path)
    assert feed.candles(SYMBOL, "1d", end) == synthetic_daily_candles(last_close=end)
    with pytest.raises(
        LookupError, match=re.escape("the synthetic feed serves 4h, 1m, and 1d only")
    ):
        feed.candles(SYMBOL, "1h", end)
    with pytest.raises(LookupError):
        feed.candles("ETHUSDT", "4h", end)

    cut = path[400].close_time
    assert cut == datetime(2026, 1, 14, 12, tzinfo=UTC)
    assert feed.candles(SYMBOL, "4h", cut) == path[:401]
    assert feed.candles(SYMBOL, "4h", cut + timedelta(minutes=1)) == path[:401]
    minutes = feed.candles(SYMBOL, "1m", cut)
    assert len(minutes) == 96_240 and minutes[-1].close_time == cut
    days = feed.candles(SYMBOL, "1d", cut)
    assert len(days) == 73 and days[-1].close_time == datetime(2026, 1, 14, tzinfo=UTC)

    hourly = synthetic_hourly_candles()
    with pytest.raises(
        LookupError, match=re.escape("the synthetic feed serves 1h, 1m, and 1d only")
    ):
        SyntheticFeed(hourly).candles(SYMBOL, "4h", hourly[-1].close_time)
    given = synthetic_daily_candles()[:5]
    assert SyntheticFeed(hourly, daily=given).candles(SYMBOL, "1d", hourly[-1].close_time) == given

    minute_path = synthetic_candles("1m")
    served = SyntheticFeed(minute_path).candles(SYMBOL, "1m", minute_path[-1].close_time)
    assert served == minute_candles(minute_path)
    assert served != minute_path
    assert served[0].quote_volume is None

    with pytest.raises(ValueError, match="non-empty path on one timeframe"):
        SyntheticFeed([])
    with pytest.raises(ValueError, match="non-empty path on one timeframe"):
        SyntheticFeed([*hourly[:2], path[0]])


def test_a_1m_only_strategy_runs_on_its_minute_path(monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, _declaring(_VESSEL, ["1m"]))
    runs, _ = _record_engine_runs(monkeypatch)
    requests: list[list[str]] = []

    class _CountingFeed(SyntheticFeed):
        def __init__(
            self, candles: Sequence[Candle], daily: Sequence[Candle] | None = None
        ) -> None:
            super().__init__(candles, daily)
            self.requested: list[str] = []
            requests.append(self.requested)

        def candles(self, symbol: str, tf: str, up_to: datetime) -> list[Candle]:
            self.requested.append(tf)
            return super().candles(symbol, tf, up_to)

    monkeypatch.setattr(synthetic_dry_run, "SyntheticFeed", _CountingFeed)

    report = dry_run(_VESSEL, "manual")
    assert report.timeframe == "1m"
    assert report.integrity_status == "passed"
    assert report.hashes_match is True
    assert requests == [["1m"], ["1m"]]
    assert len(runs) == 2
    for config, _ in runs:
        assert config.start == BASE
        assert config.end == BASE + timedelta(minutes=240)


class _HistoryDepthProbe:
    """A test-only strategy declaring two history windows; it never decides anything."""

    VERSION = "1.0.0"

    def __init__(self, config: object) -> None:
        self.config = config

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        base = discover_strategies()[0][_VESSEL].get_metadata()
        return StrategyMetadata(
            required_indicators=[
                {"name": "EMA", "params": {"period": 200}, "history_depth": 100},
                {
                    "name": "Bollinger Bands",
                    "params": {"period": 20, "multiplier": 2.0},
                    "history_depth": 6,
                },
            ],
            min_history=1,
            supported_timeframes=["1h"],
            profile=base.profile,
        )

    @classmethod
    def get_parameter_schema(cls) -> ParameterSchema:
        return ParameterSchema(fields={})

    def analyze(self, market_data: dict[str, object], current_position: object) -> None:
        indicators = market_data["indicators"]
        assert isinstance(indicators, Mapping)
        assert len(indicators["ema:period=200@1h"]) == 100
        assert len(indicators["bollinger_bands:multiplier=2,period=20@1h"]) == 6
        del current_position
        return None


def test_a_strategy_declaring_a_history_depth_dry_runs_with_matching_hashes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    found = dict(discover_strategies()[0])
    found["history-depth-probe"] = cast(AdapterClass, _HistoryDepthProbe)
    monkeypatch.setattr(synthetic_dry_run, "_discovered", lambda: found)

    report = dry_run("history-depth-probe", "manual")

    assert report.integrity_status == "passed"
    assert report.warmup_candles == 299
    assert report.hashes_match is True
    assert report.trade_count == 0
    assert list(tmp_path.glob("synthetic-dry-run-*")) == []
