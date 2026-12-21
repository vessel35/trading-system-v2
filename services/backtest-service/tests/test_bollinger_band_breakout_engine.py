"""Run the Bollinger band breakout strategy through the Engine on a synthetic 4h feed.

This is the acceptance regression for the eighth document-sourced strategy
(docs/samples_for_strategy_agent/08.Bollinger_Band_Breakout_4h.md): the file placed under
``trading_plugins.strategies``, with the ``signal-exit-atr`` policy it declares and the stop its
source fixes (2 x ATR(14), no target) carried in its own ``default_settings``, must load through
the deployed registry, fill a run submitted with only the mode from that declaration, enter on
fresh band breakouts, leave only by its middle-line exit or the stop, and leave complete
Evidence without touching a database.

The synthetic path opens every bar away from the previous close, so the deciding close and the
next open differ and some stops are passed at the open. The run charges the source's fee and
slippage and settles funding from a feed that measures some boundaries and leaves the rest to
the fallback rate. The strategy is loaded by discovery and checked against a catalog row that
carries the registration script's timeframe, history, and series declarations.

The fixture is self-contained. This service runs pytest with ``--import-mode=importlib``,
under which test modules cannot import each other, so the synthetic path and the in-memory
ports are written here rather than shared with the earlier acceptance modules.
"""

from __future__ import annotations

import json
import math
import random
import sqlite3
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from itertools import pairwise
from pathlib import Path

from backtest_service.adapters.broker import BacktestBroker
from backtest_service.adapters.catalog_store import DeterminismReference
from backtest_service.adapters.clock import BacktestClock
from backtest_service.adapters.cost_model import BacktestCostModel
from backtest_service.adapters.evidence_schema import restore_decimal
from backtest_service.adapters.evidence_sink import BacktestEvidenceSink
from backtest_service.config import RunConfig
from backtest_service.engine import Engine, RunResult
from core_lib.costs import funding_boundaries_between
from core_lib.ports import CatalogStore, DataFeed, StrategyRegistry
from core_lib.strategy import AdapterManager
from core_lib.types import Candle, quantize_amount, quantize_price
from trading_plugins import build_strategy_registry, registered_money_management
from trading_plugins.strategies.bollinger_band_breakout import STRATEGY_ID, BollingerBandBreakout

_BAR = timedelta(hours=4)
_BASE = datetime(2026, 1, 1, tzinfo=UTC)
_WARMUP_BARS = 60
_EVALUATION_BARS = 300
_SYMBOL = "BTCUSDT"
_BREAKOUT_KEY = "bollinger_breakout:multiplier=1,period=50@4h"
_RSI_KEY = "rsi:period=14@4h"
_ATR_KEY = "atr:period=14@4h"
# The Bollinger Breakout series needs 51 bars (its trend and breakout read the previous bar),
# RSI(14) fifteen and the policy's ATR(14) fourteen; the engine must prepare the largest.
_EXPECTED_WARMUP = 51
# The submission names only the mode. The ATR period and multiple the source fixes must come
# from the strategy's own declaration, not from this test.
_SUBMITTED_MONEY_MANAGEMENT: dict[str, object] = {"mode": "signal-exit-atr"}
_ENTRY_REASONS = {"bb-breakout-up-long": "LONG", "bb-breakout-down-short": "SHORT"}
# The source's costs (section 3): fee 0.05 percent each way, entry slippage 0.05 percent, exit
# slippage 0.01 percent, doubled when a stop fills at an open that already passed it.
_FEE = Decimal("0.0005")
_ENTRY_SLIPPAGE = Decimal("0.0005")
_EXIT_SLIPPAGE = Decimal("0.0001")
_GAP_MULTIPLIER = Decimal("2")
# The feed measures the 08:00 boundary at a negative rate; every other boundary has no
# measurement and settles at the run's fallback rate.
_MEASURED_FUNDING = Decimal("-0.0002")
_FALLBACK_FUNDING = Decimal("0.0001")
_ONE_MS = timedelta(milliseconds=1)


def synthetic_candles(seed: int = 20261308) -> list[Candle]:
    """Return a deterministic 4h path with trend regimes, volatility shocks, and open gaps.

    Every bar opens away from the previous close, and about one bar in twenty opens with a
    two percent jump, so a stop can be passed at the open. The default seed gives a run with
    both directions, middle-line exits, a stop passed at the open, a stop on a bar that closes
    on a funding boundary, and an entry decided on the bar a stop closed.

    The price level is a Bitcoin-like one, which keeps every quantity below one unit. The
    Evidence audit recomputes slippage as the eight-decimal execution price difference times
    the quantity and allows one scaled unit, so a quantity of several units fails the audit
    on rounding alone.
    """
    rng = random.Random(seed)
    first_open = _BASE - _WARMUP_BARS * _BAR
    candles: list[Candle] = []
    price = 20_000.0
    for index in range(_WARMUP_BARS + _EVALUATION_BARS):
        drift = 0.006 * math.sin(2.0 * math.pi * index / 90.0)
        shock = rng.gauss(0.0, 0.015)
        gap = rng.gauss(0.0, 0.003)
        if rng.random() < 0.05:
            gap += rng.choice((-0.02, 0.02))
        open_price = price * math.exp(gap)
        price = open_price * math.exp(drift + shock)
        high = max(open_price, price) * (1.0 + abs(rng.gauss(0.0, 0.004)))
        low = min(open_price, price) * (1.0 - abs(rng.gauss(0.0, 0.004)))
        opened = first_open + index * _BAR
        candles.append(
            Candle(
                symbol=_SYMBOL,
                exchange="binance",
                timeframe="4h",
                open_time=opened,
                close_time=opened + _BAR,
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


class SyntheticFeed(DataFeed):
    """Serve the 4h path, its synthesized minutes, and a mark price from the last close."""

    def __init__(self, candles: list[Candle]) -> None:
        self._candles = list(candles)
        self._minutes = _minute_candles(candles)

    def candles(self, symbol: str, tf: str, up_to: datetime) -> list[Candle]:
        assert symbol == _SYMBOL
        assert tf in {"1m", "4h"}
        source = self._minutes if tf == "1m" else self._candles
        return [candle for candle in source if candle.close_time <= up_to]

    def source_candles(
        self, symbol: str, range_start: datetime, range_end: datetime
    ) -> tuple[Candle, ...]:
        assert symbol == _SYMBOL
        return tuple(
            candle
            for candle in self._minutes
            if range_start <= candle.open_time and candle.close_time <= range_end
        )

    def funding(self, symbol: str, at: datetime) -> Decimal:
        assert symbol == _SYMBOL
        if at.hour == 8:
            return _MEASURED_FUNDING
        raise LookupError("this fixture measures only the 08:00 boundary")

    def mark_price(self, symbol: str, at: datetime) -> Decimal:
        assert symbol == _SYMBOL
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
        assert isinstance(run, Mapping)
        sequence = self.next_sequence
        self.next_sequence += 1
        run_id = f"BT_20261216_{sequence:06d}_{run['run_name']}"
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


class DeployedRow(StrategyRegistry):
    """Return the registration row the 20261216/01 script would insert, minus lifecycle.

    The timeframe, history, and series columns carry the script's values, so the Manager's
    comparison of the catalog row with the class declaration runs in this Engine test.
    """

    def get(self, strategy_id: str) -> dict[str, object]:
        if strategy_id != STRATEGY_ID:
            raise KeyError(strategy_id)
        return {
            "strategy_id": STRATEGY_ID,
            "class_name": "BollingerBandBreakout",
            "module_path": "trading_plugins.strategies.bollinger_band_breakout",
            "supported_timeframes": ["4h"],
            "required_indicators_json": [
                {"name": "Bollinger Breakout", "params": {"multiplier": 1.0, "period": 50}},
                {"name": "RSI", "params": {"period": 14}},
            ],
            "min_history": 1,
            "default_params_json": {},
            "is_active": True,
            "is_deprecated": False,
        }

    def list(self) -> list[dict[str, object]]:
        return [self.get(STRATEGY_ID)]

    def register(self, strategy_id: str, meta: dict[str, object]) -> None:
        del strategy_id, meta
        raise PermissionError("read-only fixture")


def _manager() -> AdapterManager:
    # Discovery, not a hand registration: the class must load from the deployment package.
    plugins = build_strategy_registry()
    return AdapterManager(
        DeployedRow(), plugins, money_management_policies=registered_money_management()
    )


def run_config(*, run_name: str) -> RunConfig:
    return RunConfig.model_validate(
        {
            "run_name": run_name,
            "strategy_id": STRATEGY_ID,
            "params": {},
            "symbol": _SYMBOL,
            "exchange": "binance",
            "timeframe": "4h",
            "market_type": "futures",
            "data_source": "synthetic-regime-fixture",
            "start": _BASE,
            "end": _BASE + _EVALUATION_BARS * _BAR,
            "initial_capital": Decimal("10000"),
            "risk_per_trade": 0.01,
            "money_management": _SUBMITTED_MONEY_MANAGEMENT,
            "cost_values": {
                "futures_taker_fee_rate": _FEE,
                "futures_entry_slippage_rate": _ENTRY_SLIPPAGE,
                "exit_slippage_rate": _EXIT_SLIPPAGE,
                "gap_multiplier": _GAP_MULTIPLIER,
                "funding_fallback_rate": _FALLBACK_FUNDING,
            },
            "profile_ref": BollingerBandBreakout.get_metadata().profile.id,
            "seed": 7,
        }
    )


def run_strategy(root: Path, *, run_name: str, seed: int | None = None) -> RunResult:
    candles = synthetic_candles() if seed is None else synthetic_candles(seed)
    config = run_config(run_name=run_name)
    costs = BacktestCostModel(config.cost_values)
    engine = Engine(
        SyntheticFeed(candles),
        BacktestBroker(costs),
        BacktestClock.from_candles(candles),
        costs,
        BacktestEvidenceSink(root),
        MemoryCatalog(),
        _manager(),
        prereg={
            "hypothesis": f"{STRATEGY_ID} trades its document rule on the synthetic path",
            "primary_metric": "pf",
            "success_threshold": 1.3,
            "failure_threshold": 1.0,
            "edge_distinguishable": True,
            "higher_is_better": True,
        },
    )
    return engine.run(config)


def _rows(path: str, query: str) -> list[tuple[object, ...]]:
    with sqlite3.connect(path) as connection:
        return connection.execute(query).fetchall()


def _epoch_ms_to_datetime(raw: object) -> datetime:
    # The sink stores every datetime as epoch milliseconds.
    assert isinstance(raw, int)
    return datetime.fromtimestamp(raw / 1_000, tz=UTC)


def _snapshots(path: str) -> dict[tuple[object, object], object]:
    return {
        (row[0], row[1]): row[2]
        for row in _rows(
            path,
            "SELECT indicator_key, feature_ts, COALESCE(value_json, value) "
            "FROM INDICATOR_SNAPSHOT WHERE is_warmup = 0",
        )
    }


def test_a_run_submitted_with_only_the_mode_reproduces_the_source_stop() -> None:
    config = run_config(run_name="declared-settings")
    assert config.money_management.model_dump() == {
        "mode": "signal-exit-atr",
        "atr_period": 14,
        "atr_stop_multiple": 2.0,
        "leverage_cap": 5,
    }
    assert dict(config.money_management_submitted) == {"mode": "signal-exit-atr"}


def test_bollinger_band_breakout_runs_end_to_end_with_complete_evidence(tmp_path: Path) -> None:
    result = run_strategy(tmp_path / "first", run_name="acceptance-bollinger-band-breakout")
    assert result.integrity_status == "passed"

    # The strategy's two series and the policy's ATR(14) are the whole series union.
    definitions = _rows(result.evidence_path, "SELECT indicator_key FROM INDICATOR_DEFINITION")
    assert {row[0] for row in definitions} == {_BREAKOUT_KEY, _RSI_KEY, _ATR_KEY}

    (local,) = _rows(
        result.evidence_path,
        "SELECT strategy_id, money_management_json, submitted_money_management_json, "
        "warmup_candles FROM BACKTEST_RUN_LOCAL",
    )
    assert local[0] == STRATEGY_ID
    money_management = json.loads(str(local[1]))
    assert money_management["policy_id"] == "signal-exit-atr"
    assert money_management["resolved_config"] == {
        "mode": "signal-exit-atr",
        "atr_period": 14,
        "atr_stop_multiple": 2.0,
        "leverage_cap": 5,
    }
    assert money_management["declared_by_strategy"] == {"atr_period": 14, "atr_stop_multiple": 2.0}
    assert json.loads(str(local[2])) == {"mode": "signal-exit-atr"}
    assert local[3] == _EXPECTED_WARMUP

    trades = _rows(
        result.evidence_path,
        "SELECT side, exit_reason FROM TRADE ORDER BY entry_time",
    )
    assert trades, "the synthetic path must produce at least one trade"
    assert {row[0] for row in trades} == {"LONG", "SHORT"}, "both directions must trade"
    exit_reasons = {row[1] for row in trades}
    # No target exists, so a trade leaves only by the middle-line exit, the stop, or data end.
    assert exit_reasons <= {"SIGNAL_EXIT", "STOP_LOSS", "END_OF_DATA"}
    assert "SIGNAL_EXIT" in exit_reasons

    skip_reasons = {
        row[0]
        for row in _rows(
            result.evidence_path,
            "SELECT DISTINCT skip_reason FROM DECISION WHERE action = 'skip'",
        )
    }
    assert "bb-breakout-none" in skip_reasons
    assert skip_reasons & {"bb-breakout-long-holding", "bb-breakout-short-holding"}

    again = run_strategy(tmp_path / "second", run_name="again-bollinger-band-breakout")
    assert again.evidence_hash == result.evidence_hash
    assert again.integrity_status == "passed"


def test_every_entry_follows_a_fresh_breakout_with_the_trend_and_rsi(tmp_path: Path) -> None:
    """Reconcile each recorded entry with the series values and the candle it was decided on."""
    result = run_strategy(tmp_path / "reconcile", run_name="reconcile-bollinger-band-breakout")
    by_close_time = {candle.close_time: candle for candle in synthetic_candles()}
    snapshots = _snapshots(result.evidence_path)
    entries = _rows(
        result.evidence_path,
        "SELECT decision_ts, reason, price, derived_side FROM SIGNAL WHERE reason IN "
        "('bb-breakout-up-long', 'bb-breakout-down-short') ORDER BY decision_ts",
    )
    assert entries
    for raw_ts, reason, price, side in entries:
        assert isinstance(reason, str) and isinstance(price, float)
        assert side == _ENTRY_REASONS[reason]
        decided = _epoch_ms_to_datetime(raw_ts)
        assert math.isclose(price, by_close_time[decided].close, rel_tol=1e-12)
        band = json.loads(str(snapshots[(_BREAKOUT_KEY, raw_ts)]))
        rsi = snapshots[(_RSI_KEY, raw_ts)]
        assert isinstance(rsi, float)
        if side == "LONG":
            assert band["breakout"] == 1.0 and band["trend"] == 1.0 and rsi >= 50.0
            assert price > band["upper"]
        else:
            assert band["breakout"] == -1.0 and band["trend"] == -1.0 and rsi < 50.0
            assert price < band["lower"]


def test_every_signal_exit_follows_a_close_across_the_middle_line(tmp_path: Path) -> None:
    result = run_strategy(tmp_path / "exits", run_name="exits-bollinger-band-breakout")
    by_close_time = {candle.close_time: candle for candle in synthetic_candles()}
    snapshots = _snapshots(result.evidence_path)
    exits = _rows(
        result.evidence_path,
        "SELECT decision_ts, reason FROM SIGNAL WHERE reason IN "
        "('bb-breakout-long-below-middle', 'bb-breakout-short-above-middle')",
    )
    assert exits
    for raw_ts, reason in exits:
        close = by_close_time[_epoch_ms_to_datetime(raw_ts)].close
        middle = json.loads(str(snapshots[(_BREAKOUT_KEY, raw_ts)]))["middle"]
        if reason == "bb-breakout-long-below-middle":
            assert close < middle
        else:
            assert close > middle


def test_every_entry_carries_a_two_atr_stop_from_the_deciding_close(tmp_path: Path) -> None:
    """The stop sits 2 ATR(14) from the deciding close, and there is no target.

    The source anchors the stop at the next bar's open; the platform's policy plans at the
    decision and anchors it at the deciding close. This pins the platform side of that
    difference (row 16 of the source document's section 7).
    """
    result = run_strategy(tmp_path / "protection", run_name="protection-bollinger-band-breakout")
    snapshots = _snapshots(result.evidence_path)
    entries = _rows(
        result.evidence_path,
        "SELECT decision_ts, price, stop_loss, take_profit, derived_side FROM SIGNAL "
        "WHERE derived_intent = 'enter' ORDER BY decision_ts",
    )
    assert entries
    for raw_ts, price, stop_loss, take_profit, side in entries:
        assert isinstance(price, float) and isinstance(stop_loss, float)
        assert take_profit is None
        atr = snapshots[(_ATR_KEY, raw_ts)]
        assert isinstance(atr, float)
        direction = 1.0 if side == "LONG" else -1.0
        assert math.isclose(stop_loss, price - direction * 2.0 * atr, rel_tol=1e-9)


def _price(value: float) -> Decimal:
    return quantize_price(Decimal(str(value)))


def _touches(side: str, candle: Candle, stop: Decimal) -> bool:
    return _price(candle.low) <= stop if side == "LONG" else _price(candle.high) >= stop


def _scaled(value: object) -> Decimal:
    # The sink stores prices, quantities, and amounts as integers scaled by 10**8.
    assert isinstance(value, int)
    return restore_decimal(value)


def _settlements(path: str) -> dict[int, list[tuple[datetime, float, str, int]]]:
    by_trade: dict[int, list[tuple[datetime, float, str, int]]] = {}
    for trade_id, settled_at, rate, source, payment in _rows(
        path,
        "SELECT trade_id, settled_at, funding_rate, rate_source, payment_amount "
        "FROM FUNDING_SETTLEMENT ORDER BY settled_at",
    ):
        assert isinstance(trade_id, int) and isinstance(rate, float)
        assert isinstance(source, str) and isinstance(payment, int)
        by_trade.setdefault(trade_id, []).append(
            (_epoch_ms_to_datetime(settled_at), rate, source, payment)
        )
    return by_trade


# A second seed whose path fills an entry on a bar that already touches the planned stop and
# still holds a position when the run ends on a funding boundary; the default seed has
# neither.
_FILL_BAR_TOUCH_SEED = 20261316


def _expected_payment(
    side: str, quantity: Decimal, rate: Decimal, boundary: datetime, candles: list[Candle]
) -> Decimal:
    """Return the recorded payment one settlement must carry, rebuilt from the candles.

    The settlement price is the open of the bar that starts at the boundary, or the last close
    when no bar starts there (the run's final boundary). A long pays a positive rate and a
    short receives it; the record stores the payment as the negative of that cost.
    """
    by_open = {candle.open_time: candle for candle in candles}
    if boundary in by_open:
        price = _price(by_open[boundary].open)
    else:
        price = _price(next(c for c in candles if c.close_time == boundary).close)
    direction = Decimal("1") if side == "LONG" else Decimal("-1")
    return quantize_amount(-quantize_amount(quantity * price * rate * direction))


def _reconcile_gapped_run(result: RunResult, candles: list[Candle]) -> dict[str, int]:
    """Check every trade of one run against its candles and count the cases it reached."""
    assert all(previous.close != current.open for previous, current in pairwise(candles))
    by_open = {candle.open_time: candle for candle in candles}
    assert result.integrity_status == "passed"

    trades = _rows(
        result.evidence_path,
        """
        SELECT t.trade_id, t.side, t.entry_time, t.exit_time, t.exit_reason, t.funding_cost,
               s.decision_ts, s.price, s.stop_loss,
               en.reference_price, en.quantity, en.slippage,
               ex.reference_price, ex.slippage, ex.gap_filled
        FROM TRADE t
        JOIN EXECUTION en ON en.execution_id = t.entry_execution_id
        JOIN EXECUTION ex ON ex.execution_id = t.exit_execution_id
        JOIN DECISION d ON d.decision_id = en.decision_id
        JOIN SIGNAL s ON s.signal_id = d.signal_id
        ORDER BY t.entry_time
        """,
    )
    settlements = _settlements(result.evidence_path)
    entry_decisions = {
        _epoch_ms_to_datetime(row[0])
        for row in _rows(
            result.evidence_path,
            "SELECT decision_ts FROM SIGNAL WHERE derived_intent = 'enter' AND is_warmup = 0",
        )
    }
    entries_filled = {_epoch_ms_to_datetime(row[2]) - _ONE_MS for row in trades}
    # Every entry decision fills at the next open, the bar a stop closed included; only a
    # decision on the last bar has no next bar.
    assert entry_decisions - entries_filled <= {candles[-1].close_time}

    counts = dict.fromkeys(
        (
            "stop_exits",
            "gap_stops",
            "stop_bar_reentries",
            "stop_bar_boundaries",
            "gapped_fills",
            "fill_bar_touches",
            "final_boundaries",
        ),
        0,
    )
    for row in trades:
        (trade_id, side, entry_raw, exit_raw, exit_reason, funding_cost) = row[:6]
        (decision_raw, decision_price, planned_stop) = row[6:9]
        (entry_reference, quantity, entry_slippage) = row[9:12]
        (exit_reference, exit_slippage, gap_filled) = row[12:]
        assert isinstance(side, str) and isinstance(planned_stop, float)
        assert isinstance(decision_price, float) and isinstance(funding_cost, int)
        assert isinstance(trade_id, int)
        decided = _epoch_ms_to_datetime(decision_raw)
        entered = _epoch_ms_to_datetime(entry_raw)
        exited = _epoch_ms_to_datetime(exit_raw)
        fill_bar = by_open[decided]
        qty = _scaled(quantity)

        # The entry fills at the next bar's open plus entry slippage, 1 ms after the decision.
        assert entered == decided + _ONE_MS
        assert _scaled(entry_reference) == _price(fill_bar.open)
        expected_entry_slippage = _scaled(entry_reference) * qty * _ENTRY_SLIPPAGE
        assert abs(_scaled(entry_slippage) - expected_entry_slippage) <= Decimal("1e-8")
        if _price(fill_bar.open) != _price(decision_price):
            counts["gapped_fills"] += 1

        # The stop planned from the deciding close is the protection after the fill, and the
        # first bar checked against it is the one after the fill bar.
        # A fill bar that already touches the stop is what makes this check bite: it must not
        # close the position.
        stop = _price(planned_stop)
        counts["fill_bar_touches"] += int(_touches(side, fill_bar, stop))
        later = [candle for candle in candles if candle.open_time >= fill_bar.close_time]
        first_touch = next((candle for candle in later if _touches(side, candle, stop)), None)
        if exit_reason == "STOP_LOSS":
            counts["stop_exits"] += 1
            assert first_touch is not None
            assert exited == first_touch.close_time
            opened = _price(first_touch.open)
            passed_at_open = opened < stop if side == "LONG" else opened > stop
            assert _scaled(exit_reference) == (opened if passed_at_open else stop)
            assert gap_filled == int(passed_at_open)
            counts["gap_stops"] += int(passed_at_open)
            rate = _EXIT_SLIPPAGE * (_GAP_MULTIPLIER if passed_at_open else Decimal("1"))
            expected_exit_slippage = _scaled(exit_reference) * qty * rate
            assert abs(_scaled(exit_slippage) - expected_exit_slippage) <= Decimal("1e-8")
            counts["stop_bar_reentries"] += int(exited in entry_decisions)
        elif exit_reason == "SIGNAL_EXIT":
            exit_bar = by_open[exited - _ONE_MS]
            assert first_touch is None or first_touch.open_time >= exit_bar.open_time
            assert _scaled(exit_reference) == _price(exit_bar.open)
        else:
            assert exit_reason == "END_OF_DATA"
            assert first_touch is None
            assert exited == candles[-1].close_time + _ONE_MS

        # Funding settles each UTC boundary after the entry fill up to the exit fill: the
        # measured 08:00 rate, the fallback elsewhere, the stop bar's closing boundary, and the
        # run's final boundary. Each payment is rebuilt from the quantity, the rate, and the
        # candle price, so a zero payment fails here.
        recorded = settlements.get(trade_id, [])
        assert [entry[0] for entry in recorded] == list(funding_boundaries_between(entered, exited))
        for settled_at, rate_value, source, payment in recorded:
            if settled_at.hour == 8:
                assert (source, Decimal(str(rate_value))) == ("measured", _MEASURED_FUNDING)
            else:
                assert (source, Decimal(str(rate_value))) == ("fallback", _FALLBACK_FUNDING)
            expected = _expected_payment(side, qty, Decimal(str(rate_value)), settled_at, candles)
            assert expected != 0
            assert _scaled(payment) == expected
        assert funding_cost == -sum(entry[3] for entry in recorded)
        settled = {entry[0] for entry in recorded}
        if exit_reason == "STOP_LOSS" and exited in settled:
            counts["stop_bar_boundaries"] += 1
        if exit_reason == "END_OF_DATA" and candles[-1].close_time in settled:
            counts["final_boundaries"] += 1

    counts["long"] = int(any(row[1] == "LONG" for row in trades))
    counts["short"] = int(any(row[1] == "SHORT" for row in trades))
    counts["measured"] = int(any(e[2] == "measured" for r in settlements.values() for e in r))
    counts["fallback"] = int(any(e[2] == "fallback" for r in settlements.values() for e in r))
    return counts


def test_stops_costs_and_funding_follow_the_recorded_rules_on_a_gapped_path(
    tmp_path: Path,
) -> None:
    """Reconcile every trade with the candles: fills, retained stop, slippage, and funding.

    This pins the rows of the source document's sections 6.3 and 7 that a flat synthetic path
    cannot reach: the stop planned from the deciding close is kept after a fill at a different
    open and is checked from the bar after the fill, even when the fill bar touches it; a stop
    passed at the open fills at the open with doubled exit slippage; a bar a stop closed can
    decide a new entry; and funding settles every UTC boundary after the entry fill up to the
    exit, including the close of the bar a stop closed and the run's final boundary, each at
    the amount its rate, quantity, and price give. Two seeds are needed to reach every case.
    """
    totals: dict[str, int] = {}
    for seed in (None, _FILL_BAR_TOUCH_SEED):
        candles = synthetic_candles() if seed is None else synthetic_candles(seed)
        result = run_strategy(
            tmp_path / f"gapped-{seed}", run_name="gapped-bollinger-band-breakout", seed=seed
        )
        for key, value in _reconcile_gapped_run(result, candles).items():
            totals[key] = totals.get(key, 0) + value

    assert totals["long"] > 0 and totals["short"] > 0
    assert totals["stop_exits"] > 0, "a path must close a trade at its stop"
    assert totals["gap_stops"] > 0, "a path must pass a stop at the open"
    assert totals["stop_bar_reentries"] > 0, "a path must decide an entry on a bar a stop closed"
    assert totals["stop_bar_boundaries"] > 0, "a stop bar must close on a funding boundary"
    assert totals["gapped_fills"] > 0, "an entry must fill at an open away from the deciding close"
    assert totals["fill_bar_touches"] > 0, "a fill bar must touch the stop it does not check"
    assert totals["final_boundaries"] > 0, "a position must settle the run's final boundary"
    assert totals["measured"] > 0 and totals["fallback"] > 0
