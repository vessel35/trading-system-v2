"""Tests for the Bollinger band breakout strategy: declaration, registration, and every branch.

The decision cases follow section 2 of the source document
(docs/samples_for_strategy_agent/08.Bollinger_Band_Breakout_4h.md): a fresh breakout with the
trend and RSI on the same side enters, a close back across the middle line exits, and every
other case holds with its own reason.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from core_lib.money_management import MoneyManagementFactory
from core_lib.series import series_key_of
from core_lib.strategy import (
    StrategyConfig,
    StrategyDecisionContract,
    catalog_declaration_mismatch,
)
from core_lib.types import (
    Candle,
    DecisionAction,
    DecisionIntent,
    MarginType,
    MarketType,
    Position,
    PositionSide,
)
from trading_plugins import registered_money_management
from trading_plugins.strategies.bollinger_band_breakout import STRATEGY_ID, BollingerBandBreakout

_REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
_REGISTRATION_FILE = (
    _REPOSITORY_ROOT
    / "init-scripts/signal-service/20261216/01-register-bollinger-band-breakout.sql"
)
_INIT_SCRIPT = _REPOSITORY_ROOT / "init-scripts/06-init-signal-registry.sql"
_TIMEFRAME = "4h"
_START = datetime(2026, 1, 1, tzinfo=UTC)
_BREAKOUT_PARAMS = {"period": 50, "multiplier": 1.0}
_RSI_PARAMS = {"period": 14}


def _strategy() -> BollingerBandBreakout:
    resolved = StrategyConfig.resolve(
        BollingerBandBreakout.get_parameter_schema(), {"strategy_id": STRATEGY_ID, "params": {}}
    )
    return BollingerBandBreakout(resolved)


def _candle(close: float) -> Candle:
    opened = _START
    return Candle(
        symbol="BTCUSDT",
        exchange="binance",
        timeframe=_TIMEFRAME,
        open_time=opened,
        close_time=opened + timedelta(hours=4),
        open=close,
        high=close + 1.0,
        low=close - 1.0,
        close=close,
        volume=100.0,
        quote_volume=10_000.0,
        trade_count=100,
    )


def _band(*, breakout: float, trend: float, middle: float = 100.0) -> dict[str, float]:
    return {
        "middle": middle,
        "upper": middle + 4.0,
        "lower": middle - 4.0,
        "trend": trend,
        "breakout": breakout,
    }


def _market_data(
    close: float,
    band: dict[str, float],
    rsi: float,
    *,
    market_type: str = "futures",
    timeframe: str = _TIMEFRAME,
) -> dict[str, object]:
    candle = _candle(close)
    return {
        "candles": [candle],
        "candle": candle,
        "symbol": candle.symbol,
        "timeframe": timeframe,
        "market_type": market_type,
        "indicators": {
            series_key_of("Bollinger Breakout", _BREAKOUT_PARAMS, timeframe): band,
            series_key_of("RSI", _RSI_PARAMS, timeframe): rsi,
        },
    }


def _position(side: PositionSide) -> Position:
    return Position(
        wallet_id=None,
        symbol="BTCUSDT",
        quantity=Decimal("1"),
        average_price=Decimal("100"),
        total_cost=Decimal("100"),
        current_price=Decimal("100"),
        unrealized_pnl=Decimal("0"),
        side=side,
        market_type=MarketType.FUTURES,
        leverage=1,
        margin_type=MarginType.ISOLATED,
        margin=Decimal("100"),
        entry_price=Decimal("100"),
        mark_price=Decimal("100"),
        liquidation_price=Decimal("0"),
        funding_fee_total=Decimal("0"),
    )


def _decide(market_data: dict[str, object], position: Position | None = None) -> DecisionIntent:
    decision = _strategy().analyze(market_data, position)
    assert isinstance(decision, DecisionIntent)
    return decision


# --- declaration and registration ------------------------------------------------------------


def test_the_declaration_carries_the_document_values() -> None:
    metadata = BollingerBandBreakout.get_metadata()
    assert BollingerBandBreakout.STRATEGY_ID == STRATEGY_ID == "bollinger-band-breakout"
    assert metadata.supported_timeframes == ["4h"]
    assert metadata.min_history == 1
    assert metadata.decision_contract is StrategyDecisionContract.DECISION_INTENT
    assert [dict(item) for item in metadata.required_indicators] == [
        {"name": "Bollinger Breakout", "params": {"period": 50, "multiplier": 1.0}},
        {"name": "RSI", "params": {"period": 14}},
    ]
    support = metadata.money_management
    assert support.supported == ("signal-exit-atr",)
    assert support.default == "signal-exit-atr"
    assert {mode: dict(values) for mode, values in support.default_settings.items()} == {
        "signal-exit-atr": {"atr_period": 14, "atr_stop_multiple": 2.0}
    }
    assert support.supports_external_stop is True
    assert support.supports_external_take_profit is False
    assert support.supports_signal_exit is True
    assert support.supports_pyramiding is False
    assert BollingerBandBreakout.get_parameter_schema().fields == {}


def test_the_profile_values_are_the_ones_section_6_2_records() -> None:
    profile = BollingerBandBreakout.get_metadata().profile
    assert profile.id == "bollinger-band-breakout-v1"
    assert profile.family == "trend"
    assert profile.bar == "4h"
    assert profile.expected_win_rate == (0.24, 0.36)
    assert profile.expected_payoff == (2.6, 5.1)
    assert profile.tail_shape == "right_fat"
    assert profile.holding_horizon == "multi_day"
    assert profile.primary_metric == "pf"
    assert profile.risk_adjusted_pref == "calmar"
    assert profile.profit_structure_to_preserve == "band-breakout-trend-with-middle-exit"
    assert profile.envelope_tolerance == 0.2
    assert profile.envelope_status == "provisional"


def test_the_declared_policy_settings_build_the_document_stop_without_a_target() -> None:
    declared = BollingerBandBreakout.get_metadata().money_management.default_settings
    policy = MoneyManagementFactory.create(
        {"mode": "signal-exit-atr", **declared["signal-exit-atr"]},
        registered_money_management(),
    )
    resolved = dict(policy.resolved_config())
    assert resolved["atr_period"] == 14
    assert resolved["atr_stop_multiple"] == 2.0
    # The document leaves the leverage cap open; the policy's own default stands.
    assert resolved["leverage_cap"] == 5
    assert policy.requires_signal_exit is True


def test_registration_script_matches_the_code_declaration() -> None:
    sql = _REGISTRATION_FILE.read_text()
    values = re.search(
        r"'(?P<version>\d+\.\d+\.\d+)',\s*"
        r"ARRAY\[(?P<timeframes>[^\]]+)\]::text\[\],\s*"
        r"'(?P<indicators>\[.*?\])'::jsonb,\s*"
        r"(?P<min_history>\d+),\s*"
        r"'(?P<defaults>\{.*?\})'::jsonb,",
        sql,
        re.DOTALL,
    )
    assert values is not None
    row = {
        "min_history": int(values["min_history"]),
        "supported_timeframes": [
            item.strip().strip("'") for item in values["timeframes"].split(",")
        ],
        "required_indicators_json": json.loads(values["indicators"]),
    }
    assert values["version"] == BollingerBandBreakout.VERSION
    assert json.loads(values["defaults"]) == {}
    assert "'BollingerBandBreakout'" in sql
    assert "'trading_plugins.strategies.bollinger_band_breakout'" in sql
    assert catalog_declaration_mismatch(row, BollingerBandBreakout.get_metadata()) is None


def test_the_init_script_includes_the_registration_once() -> None:
    line = "\\ir signal-service/20261216/01-register-bollinger-band-breakout.sql"
    assert _INIT_SCRIPT.read_text().splitlines().count(line) == 1


# --- entries ---------------------------------------------------------------------------------


def test_a_fresh_upper_breakout_with_a_rising_trend_and_rsi_at_50_enters_long() -> None:
    # RSI exactly 50 qualifies: the document's long condition is "50 이상".
    decision = _decide(_market_data(105.0, _band(breakout=1.0, trend=1.0), 50.0))
    assert decision.action is DecisionAction.ENTER_LONG
    assert decision.reason == "bb-breakout-up-long"
    assert decision.reference_price == 105.0
    assert decision.timestamp == _START + timedelta(hours=4)
    assert decision.metadata["adaptee"] == STRATEGY_ID


def test_a_fresh_lower_breakout_with_a_falling_trend_and_rsi_below_50_enters_short() -> None:
    decision = _decide(_market_data(95.0, _band(breakout=-1.0, trend=-1.0), 49.99))
    assert decision.action is DecisionAction.ENTER_SHORT
    assert decision.reason == "bb-breakout-down-short"


@pytest.mark.parametrize("trend", [-1.0, 0.0])
def test_an_upper_breakout_without_a_rising_trend_holds(trend: float) -> None:
    decision = _decide(_market_data(105.0, _band(breakout=1.0, trend=trend), 60.0))
    assert decision.action is DecisionAction.HOLD
    assert decision.reason == "bb-breakout-up-trend-not-rising"


def test_an_upper_breakout_with_rsi_below_50_holds() -> None:
    decision = _decide(_market_data(105.0, _band(breakout=1.0, trend=1.0), 49.99))
    assert decision.action is DecisionAction.HOLD
    assert decision.reason == "bb-breakout-up-rsi-below-50"


@pytest.mark.parametrize("trend", [1.0, 0.0])
def test_a_lower_breakout_without_a_falling_trend_holds(trend: float) -> None:
    decision = _decide(_market_data(95.0, _band(breakout=-1.0, trend=trend), 40.0))
    assert decision.action is DecisionAction.HOLD
    assert decision.reason == "bb-breakout-down-trend-not-falling"


def test_a_lower_breakout_with_rsi_at_50_holds() -> None:
    # The short condition is "50 미만", so exactly 50 does not qualify.
    decision = _decide(_market_data(95.0, _band(breakout=-1.0, trend=-1.0), 50.0))
    assert decision.action is DecisionAction.HOLD
    assert decision.reason == "bb-breakout-down-rsi-not-below-50"


def test_no_fresh_breakout_holds_even_outside_the_band() -> None:
    # A close above the upper band whose previous close was also above it is breakout 0.
    decision = _decide(_market_data(106.0, _band(breakout=0.0, trend=1.0), 70.0))
    assert decision.action is DecisionAction.HOLD
    assert decision.reason == "bb-breakout-none"


@pytest.mark.parametrize(
    ("close", "breakout", "trend", "rsi"),
    [(105.0, 1.0, 1.0, 60.0), (95.0, -1.0, -1.0, 40.0)],
)
def test_a_spot_run_holds_every_entry(
    close: float, breakout: float, trend: float, rsi: float
) -> None:
    decision = _decide(
        _market_data(close, _band(breakout=breakout, trend=trend), rsi, market_type="spot")
    )
    assert decision.action is DecisionAction.HOLD
    assert decision.reason == "bb-breakout-spot-not-in-scope"


# --- exits and holding -----------------------------------------------------------------------


def test_a_long_exits_when_the_close_is_below_the_middle_line() -> None:
    decision = _decide(
        _market_data(99.99, _band(breakout=0.0, trend=1.0), 45.0), _position(PositionSide.LONG)
    )
    assert decision.action is DecisionAction.EXIT
    assert decision.reason == "bb-breakout-long-below-middle"


def test_a_long_holds_when_the_close_equals_the_middle_line() -> None:
    # The exit is "중심선보다 낮으면", strictly below.
    decision = _decide(
        _market_data(100.0, _band(breakout=0.0, trend=1.0), 45.0), _position(PositionSide.LONG)
    )
    assert decision.action is DecisionAction.HOLD
    assert decision.reason == "bb-breakout-long-holding"


def test_a_short_exits_when_the_close_is_above_the_middle_line() -> None:
    decision = _decide(
        _market_data(100.01, _band(breakout=0.0, trend=-1.0), 55.0), _position(PositionSide.SHORT)
    )
    assert decision.action is DecisionAction.EXIT
    assert decision.reason == "bb-breakout-short-above-middle"


def test_a_short_holds_when_the_close_equals_the_middle_line() -> None:
    decision = _decide(
        _market_data(100.0, _band(breakout=0.0, trend=-1.0), 55.0), _position(PositionSide.SHORT)
    )
    assert decision.action is DecisionAction.HOLD
    assert decision.reason == "bb-breakout-short-holding"


def test_an_entry_signal_while_holding_is_discarded() -> None:
    long_signal = _market_data(105.0, _band(breakout=1.0, trend=1.0), 60.0)
    assert _decide(long_signal, _position(PositionSide.LONG)).action is DecisionAction.HOLD


def test_an_opposite_signal_on_a_signal_exit_bar_only_exits() -> None:
    # A lower breakout bar closes below the middle line, so a held long exits on it; the
    # short signal on the same bar is discarded rather than reversed (document 2.2).
    short_signal = _market_data(95.0, _band(breakout=-1.0, trend=-1.0), 40.0)
    decision = _decide(short_signal, _position(PositionSide.LONG))
    assert decision.action is DecisionAction.EXIT
    assert decision.reason == "bb-breakout-long-below-middle"


def test_the_keys_follow_the_run_timeframe() -> None:
    # The strategy builds keys with series_key_of, so the same rule reads 1h keys on 1h input.
    decision = _decide(_market_data(105.0, _band(breakout=1.0, trend=1.0), 60.0, timeframe="1h"))
    assert decision.action is DecisionAction.ENTER_LONG


def test_a_missing_declared_series_is_an_error() -> None:
    market_data = _market_data(105.0, _band(breakout=1.0, trend=1.0), 60.0)
    market_data["indicators"] = {}
    with pytest.raises(KeyError):
        _strategy().analyze(market_data, None)


def test_a_config_for_another_strategy_is_refused() -> None:
    resolved = StrategyConfig.resolve(
        BollingerBandBreakout.get_parameter_schema(), {"strategy_id": "other", "params": {}}
    )
    with pytest.raises(ValueError, match="not 'bollinger-band-breakout'"):
        BollingerBandBreakout(resolved)
