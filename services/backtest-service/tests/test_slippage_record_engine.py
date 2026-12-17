"""Verify that every fill records the slippage its settled price implies, end to end.

The real Engine, BacktestBroker, BacktestCostModel, and BacktestEvidenceSink run on the synthetic
path of ``backtest_service.diagnostics.synthetic_dry_run``, scaled to four price levels and
rounded to each level's tick. Nothing connects to PostgreSQL: the feed and the catalog live in
memory, and each run writes a disposable SQLite Evidence file under ``tmp_path``.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import replace
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path
from typing import Any, NamedTuple, cast

import core_lib.execution.matcher as matcher_module
import pytest
from backtest_service.adapters.broker import BacktestBroker
from backtest_service.adapters.clock import BacktestClock
from backtest_service.adapters.cost_model import BacktestCostModel
from backtest_service.adapters.evidence_sink import BacktestEvidenceSink
from backtest_service.config import RunConfig
from backtest_service.diagnostics.synthetic_dry_run import (
    MemoryCatalog,
    SyntheticFeed,
    manager,
    run_config,
    synthetic_daily_candles,
    synthetic_hourly_candles,
)
from backtest_service.engine import Engine, RunResult
from core_lib.types import Candle, Fill

_SCALE = 10**8
_STRATEGIES = ("donchian-breakout-atr", "supertrend-ema200-flip")
_MONEY_MANAGEMENT: Mapping[str, object] = {
    "mode": "manual",
    "leverage": 1,
    "reward_risk": 2.0,
    "atr_stop_multiple": 1.5,
}
_COSTS: Mapping[str, Decimal] = {
    "futures_taker_fee_rate": Decimal("0.0005"),
    "futures_entry_slippage_rate": Decimal("0.0005"),
    "exit_slippage_rate": Decimal("0.0001"),
    "funding_fallback_rate": Decimal("0"),
}
# Rates with more decimal places, so that a fill at an on-tick open also settles at a price
# whose implied amount differs from the model's: signal and end-of-data exits fill at the next
# open, which is on the tick, and the default rates keep both amounts equal there.
_OFF_GRID_COSTS: Mapping[str, Decimal] = {
    **_COSTS,
    "futures_entry_slippage_rate": Decimal("0.000512345678"),
    "exit_slippage_rate": Decimal("0.000123456789"),
}
# The synthetic path opens at 100. The factor moves it to the level; the tick is the exchange's.
_LEVELS: Mapping[str, tuple[float, Decimal]] = {
    "BTC": (950.0, Decimal("0.1")),
    "ETH": (33.0, Decimal("0.01")),
    "SOL": (1.8, Decimal("0.01")),
    "XRP": (0.023, Decimal("0.0001")),
}
_REASONS: Mapping[str, frozenset[str]] = {
    "donchian-breakout-atr": frozenset({"STOP_LOSS", "TAKE_PROFIT"}),
    "supertrend-ema200-flip": frozenset({"STOP_LOSS", "TAKE_PROFIT", "SIGNAL_EXIT", "END_OF_DATA"}),
}


class _Execution(NamedTuple):
    """One EXECUTION row in stored scaled integers."""

    execution_id: int
    reference_price: int
    price: int
    quantity: int
    slippage: int
    reduce_only: int
    gap_filled: int
    exit_reason: str | None


def _on_tick(value: float, factor: float, tick: Decimal) -> float:
    return float(Decimal(repr(value * factor)).quantize(tick, rounding=ROUND_HALF_EVEN))


def _level_candles(candles: Sequence[Candle], level: str) -> list[Candle]:
    """Scale each candle to the level and round it to the tick, keeping high and low outermost."""
    factor, tick = _LEVELS[level]
    shaped: list[Candle] = []
    for candle in candles:
        opened, high, low, closed = (
            _on_tick(value, factor, tick)
            for value in (candle.open, candle.high, candle.low, candle.close)
        )
        shaped.append(
            replace(
                candle,
                open=opened,
                high=max(opened, high, low, closed),
                low=min(opened, high, low, closed),
                close=closed,
            )
        )
    return shaped


def _run(
    level: str,
    root: Path,
    *,
    strategy: str = "donchian-breakout-atr",
    cost_values: Mapping[str, Decimal] = _COSTS,
) -> tuple[RunResult, BacktestEvidenceSink]:
    candles = _level_candles(synthetic_hourly_candles(), level)
    daily = _level_candles(synthetic_daily_candles(), level)
    base = run_config(strategy, _MONEY_MANAGEMENT, run_name=f"slippage-{strategy}-{level.lower()}")
    config = RunConfig.model_validate({**base.model_dump(), "cost_values": dict(cost_values)})
    cost_model = BacktestCostModel(config.cost_values)
    sink = BacktestEvidenceSink(root)
    result = Engine(
        SyntheticFeed(candles, daily),
        BacktestBroker(cost_model),
        BacktestClock.from_candles(candles),
        cost_model,
        sink,
        MemoryCatalog(),
        manager(),
        prereg={
            "hypothesis": "fills record the slippage their price implies",
            "primary_metric": "pf",
            "success_threshold": 1.3,
            "failure_threshold": 1.0,
            "edge_distinguishable": True,
            "higher_is_better": True,
        },
    ).run(config)
    return result, sink


def _price_implied(reference_price: int, price: int, quantity: int) -> int:
    """The audit's formula on scaled integers: abs(price - reference) * quantity, half-even."""
    exact = Decimal(abs(price - reference_price)) * Decimal(quantity) / Decimal(_SCALE)
    return int(exact.quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))


def _model_amount(row: _Execution, cost_values: Mapping[str, Decimal] = _COSTS) -> int:
    """The amount the slippage model asked for before the price settled (the old record)."""
    rate = (
        cost_values["exit_slippage_rate"]
        if row.reduce_only
        else cost_values["futures_entry_slippage_rate"]
    )
    if row.gap_filled:
        rate *= 2
    unit = Decimal(1) / Decimal(_SCALE)
    reference_price = Decimal(row.reference_price) * unit
    quantity = Decimal(row.quantity) * unit
    notional = (reference_price * quantity).quantize(unit, rounding=ROUND_HALF_EVEN)
    return int((notional * rate).quantize(unit, rounding=ROUND_HALF_EVEN) * _SCALE)


_LEVEL_CASES = [
    *(
        pytest.param(strategy, level, _COSTS, id=f"{strategy}-{level}")
        for strategy in _STRATEGIES
        for level in _LEVELS
    ),
    pytest.param(
        "supertrend-ema200-flip", "XRP", _OFF_GRID_COSTS, id="supertrend-ema200-flip-XRP-off-grid"
    ),
]


@pytest.mark.parametrize(("strategy", "level", "cost_values"), _LEVEL_CASES)
def test_fills_at_four_price_levels_record_the_slippage_their_price_implies(
    tmp_path: Path,
    strategy: str,
    level: str,
    cost_values: Mapping[str, Decimal],
) -> None:
    result, _ = _run(level, tmp_path, strategy=strategy, cost_values=cost_values)

    assert result.integrity_status == "passed"
    with sqlite3.connect(result.evidence_path) as connection:
        rows = [
            _Execution(*row)
            for row in connection.execute(
                "SELECT execution_id, reference_price, price, quantity, slippage, reduce_only,"
                " gap_filled, exit_reason FROM EXECUTION ORDER BY execution_id"
            ).fetchall()
        ]
        net_pnls = [net for (net,) in connection.execute("SELECT net_pnl FROM TRADE")]
        (initial_capital,) = connection.execute(
            "SELECT initial_capital FROM BACKTEST_RUN_LOCAL"
        ).fetchone()
        (final_equity,) = connection.execute(
            "SELECT total_equity FROM PORTFOLIO_PNL ORDER BY ts DESC, equity_seq DESC LIMIT 1"
        ).fetchone()
        (detail,) = connection.execute(
            "SELECT detail_json FROM INTEGRITY_CHECK WHERE check_name = 'cost_once'"
        ).fetchone()
    assert json.loads(detail)["slippage_failures"] == []
    assert _REASONS[strategy] <= {row.exit_reason for row in rows}
    for row in rows:
        assert row.slippage == _price_implied(row.reference_price, row.price, row.quantity), row
    # Cash moves by the settled price and net PnL subtracts the recorded slippage, so the two
    # stay within one rounding per amount: at most two units a trade.
    assert abs(final_equity - (initial_capital + sum(net_pnls))) <= 2 * len(net_pnls)

    if cost_values is _OFF_GRID_COSTS:
        separating = _REASONS[strategy]
    elif level in {"SOL", "XRP"}:
        separating = frozenset({"STOP_LOSS", "TAKE_PROFIT"})
        assert any(abs(_model_amount(row) - row.slippage) > 1 for row in rows)
    else:
        separating = frozenset()
    for reason in separating:
        assert any(
            _model_amount(row, cost_values) != row.slippage
            for row in rows
            if row.exit_reason == reason
        ), reason


@pytest.mark.parametrize("delta", [1, -1])
def test_a_one_unit_fill_slippage_error_fails_the_persisted_check_and_the_run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    delta: int,
) -> None:
    original = matcher_module._fill
    shifted: list[Fill] = []

    def shift_first(*args: Any, **kwargs: Any) -> Fill:
        fill = original(*args, **kwargs)
        if shifted:
            return fill
        fill = replace(fill, slippage=fill.slippage + Decimal(delta) / _SCALE)
        shifted.append(fill)
        return fill

    monkeypatch.setattr(matcher_module, "_fill", shift_first)

    result, _ = _run("BTC", tmp_path)

    # The preliminary audit, before the Hard Gate, must already stop the run on this check.
    # The clean run is also routed to retest, but by its metrics, so the rationale tells
    # the two apart.
    assert result.decision.route == "retest"
    assert result.decision.rationale == "hard gate failed: cost_once"
    # The final audit then records the same failure and sets the run status.
    assert result.integrity_status == "diagnostic_only"
    with sqlite3.connect(result.evidence_path) as connection:
        failed = {
            name
            for name, passed in connection.execute(
                "SELECT check_name, passed FROM INTEGRITY_CHECK"
            ).fetchall()
            if not passed
        }
        (detail,) = connection.execute(
            "SELECT detail_json FROM INTEGRITY_CHECK WHERE check_name = 'cost_once'"
        ).fetchone()
        (stored,) = connection.execute(
            "SELECT slippage FROM EXECUTION WHERE execution_id = 1"
        ).fetchone()
    assert failed == {"cost_once"}
    assert json.loads(detail)["slippage_failures"] == [
        {
            "execution_id": 1,
            "stored": stored,
            "expected": stored - delta,
            "scaled_unit_delta": 1,
        }
    ]


@pytest.mark.parametrize("delta", [1, -1])
def test_a_one_unit_error_on_a_multi_unit_exit_fill_fails_cost_once(
    tmp_path: Path,
    delta: int,
) -> None:
    """The per-fill check covers exit fills and allows no error, whatever the quantity.

    The fill is an exit of at least one unit, so a tolerance scaled to quantity and a check
    that reads entry fills only would both let the one-unit error through and fail this
    test. The trade that closes on it carries the same change, so only the per-fill check
    can reject it.
    """
    _, sink = _run("XRP", tmp_path)
    (execution_id, quantity, recorded) = sink.connection.execute(
        "SELECT execution_id, quantity, slippage FROM EXECUTION"
        " WHERE reduce_only = 1 ORDER BY execution_id LIMIT 1"
    ).fetchone()
    assert quantity >= _SCALE
    sink.connection.execute(
        "UPDATE EXECUTION SET slippage = slippage + ? WHERE execution_id = ?",
        (delta, execution_id),
    )
    sink.connection.execute(
        "UPDATE TRADE SET slippage = slippage + ?, net_pnl = net_pnl - ?"
        " WHERE exit_execution_id = ?",
        (delta, delta, execution_id),
    )
    sink.connection.commit()

    audit = sink.audit(require_eval_decision=True)

    assert audit["cost_once"] is False
    assert audit["net_of_cost"] is True
    details = sink.integrity_details["cost_once"]
    assert details["execution_total_failure_count"] == 0
    assert details["slippage_failures"] == [
        {
            "execution_id": execution_id,
            "stored": recorded + delta,
            "expected": recorded,
            "scaled_unit_delta": 1,
        }
    ]


def test_cost_once_fails_a_trade_slippage_total_one_unit_off(tmp_path: Path) -> None:
    _, sink = _run("BTC", tmp_path)
    sink.connection.execute(
        "UPDATE TRADE SET slippage = slippage + 1, net_pnl = net_pnl - 1"
        " WHERE trade_id = (SELECT min(trade_id) FROM TRADE)"
    )
    sink.connection.commit()

    audit = sink.audit(require_eval_decision=True)

    assert audit["cost_once"] is False
    assert audit["net_of_cost"] is True
    details = sink.integrity_details["cost_once"]
    assert details["execution_total_failure_count"] == 1
    assert details["slippage_failure_count"] == 0
    assert details["funding_failure_count"] == 0


def test_the_audit_rounds_a_half_unit_to_even(tmp_path: Path) -> None:
    _, sink = _run("BTC", tmp_path)

    # A one-unit price gap on 2.5 units of quantity is exactly 2.5 scaled units, which
    # half-even rounding takes to 2. The second case checks the rounding, not the tolerance.
    for stored, expected_failures in ((2, []), (100, [(1, 2)])):
        sink.connection.execute(
            "UPDATE EXECUTION SET reference_price = 10000, price = 9999, quantity = 250000000,"
            " slippage = ? WHERE execution_id = 1",
            (stored,),
        )
        sink.connection.commit()
        sink.audit(require_eval_decision=True)
        failures = cast(
            list[dict[str, int]], sink.integrity_details["cost_once"]["slippage_failures"]
        )
        assert [
            (failure["execution_id"], failure["expected"]) for failure in failures
        ] == expected_failures
