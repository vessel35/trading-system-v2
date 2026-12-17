"""Verify deterministic matching, lifecycle consumption, books, and accounting."""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from core_lib.costs import SlippageParams, effective_slippage_rate
from core_lib.execution import (
    PositionBook,
    assert_identity,
    can_transition,
    liquidation_fill,
    match,
    normalize_order,
    order_lifecycle,
    recompute,
    resolve_triggers,
    to_decimal,
)
from core_lib.ports import CostModel
from core_lib.types import (
    Candle,
    ExitReason,
    Fill,
    MarginType,
    MarketType,
    Order,
    OrderRequest,
    OrderSide,
    OrderStatus,
    OrderType,
    Position,
    PositionSide,
)
from core_lib.types.money import quantize_amount


class FakeCostModel(CostModel):
    """Value-only M5 stand-in for the M6 CostModel port."""

    def __init__(
        self,
        *,
        fee_rate: Decimal = Decimal("0"),
        fixed_slippage: Decimal = Decimal("0"),
        gap_multiplier: Decimal = Decimal("1"),
        mmr: Decimal = Decimal("0.004"),
    ) -> None:
        self._fee_rate = fee_rate
        self._fixed_slippage = fixed_slippage
        self._gap_multiplier = gap_multiplier
        self._mmr = mmr

    def fee(self, symbol: str, notional: Decimal) -> Decimal:
        del symbol, notional
        return self._fee_rate

    def slippage(
        self,
        order: Order,
        context: dict[str, object],
    ) -> Decimal:
        return effective_slippage_rate(
            SlippageParams(
                fixed_rate=self._fixed_slippage,
                gap_multiplier=self._gap_multiplier,
            ),
            order=order,
            context=context,
        )

    def funding_rate(self, at: datetime) -> Decimal:
        del at
        return Decimal("0")

    def liq_params(self) -> dict[str, object]:
        return {"maintenance_margin_rate": self._mmr}


def make_candle(
    hour: int,
    *,
    open_price: float = 100.0,
    high: float = 105.0,
    low: float = 95.0,
    close: float = 101.0,
) -> Candle:
    open_time = datetime(2026, 1, 1, hour, tzinfo=UTC)
    return Candle(
        symbol="BTCUSDT",
        exchange="BINANCE",
        timeframe="1h",
        open_time=open_time,
        close_time=open_time + timedelta(hours=1),
        open=open_price,
        high=high,
        low=low,
        close=close,
        volume=10.0,
        quote_volume=None,
        trade_count=None,
    )


def make_request(
    *,
    quantity: float = 1.0,
    price: float | None = None,
    stop_price: float | None = None,
    order_type: OrderType = OrderType.MARKET,
    side: OrderSide = OrderSide.BUY,
    position_side: PositionSide = PositionSide.LONG,
) -> OrderRequest:
    return OrderRequest(
        symbol="BTCUSDT",
        side=side,
        order_type=order_type,
        quantity=quantity,
        price=price,
        stop_price=stop_price,
        market_type=MarketType.FUTURES,
        position_side=position_side,
        reduce_only=False,
        close_position=False,
        time_in_force="GTC",
    )


def make_position(
    *,
    side: PositionSide = PositionSide.LONG,
    liquidation_price: Decimal = Decimal("90.4"),
) -> Position:
    return Position(
        wallet_id=None,
        symbol="BTCUSDT",
        quantity=Decimal("2"),
        average_price=Decimal("100"),
        total_cost=Decimal("200"),
        current_price=Decimal("100"),
        unrealized_pnl=Decimal("0"),
        side=side,
        market_type=MarketType.FUTURES,
        leverage=10,
        margin_type=MarginType.ISOLATED,
        margin=Decimal("20"),
        entry_price=Decimal("100"),
        mark_price=Decimal("100"),
        liquidation_price=liquidation_price,
        funding_fee_total=Decimal("0"),
    )


def make_fill(
    *,
    price: Decimal,
    quantity: Decimal,
    reduce_only: bool = False,
) -> Fill:
    return Fill(
        order_id=f"fill-{price}-{quantity}-{reduce_only}",
        symbol="BTCUSDT",
        side=OrderSide.SELL if reduce_only else OrderSide.BUY,
        position_side=PositionSide.LONG,
        reference_price=price,
        price=price,
        quantity=quantity,
        fee=Decimal("0"),
        slippage=Decimal("0"),
        liquidity="taker",
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
        reduce_only=reduce_only,
        exit_reason=ExitReason.SIGNAL_EXIT if reduce_only else None,
    )


def test_normalizer_is_the_only_float_to_decimal_cast_gateway() -> None:
    order = normalize_order(
        make_request(quantity=1.000000015, price=100.125, stop_price=95.25),
        order_id="normalized-order",
    )
    assert to_decimal(1.000000015) == Decimal("1.00000002")
    assert order.quantity == Decimal("1.00000002")
    assert order.price == Decimal("100.12500000")
    assert order.status is OrderStatus.NEW

    package_root = Path(__file__).parents[1] / "core_lib"
    cast_sites = [
        path.relative_to(package_root).as_posix()
        for package in ("execution", "costs", "sizing")
        for path in (package_root / package).glob("*.py")
        if "Decimal(str(" in path.read_text()
    ]
    assert cast_sites == ["execution/normalizer.py"]


def test_execution_lifecycle_consumes_the_order_owned_transition_table() -> None:
    assert can_transition(OrderStatus.NEW, OrderStatus.FILLED)
    assert not can_transition(OrderStatus.FILLED, OrderStatus.NEW)
    assert not hasattr(order_lifecycle, "VALID_TRANSITIONS")


def test_next_bar_open_gap_reanchors_stop_and_truncates_quantity() -> None:
    decision = make_candle(0, close=101.0)
    next_bar = make_candle(1, open_price=110.0, high=112.0, low=108.0, close=111.0)
    order = normalize_order(
        make_request(quantity=2.0, price=100.0, stop_price=90.0),
        order_id="gap-entry",
    )
    fill = match(
        order,
        decision,
        [decision, next_bar],
        FakeCostModel(),
        "next_bar",
        available_margin=Decimal("40"),
        leverage=5,
    )
    assert fill.reference_price == Decimal("110.00000000")
    assert fill.timestamp == next_bar.open_time + timedelta(milliseconds=1)
    assert fill.timestamp > decision.close_time
    assert fill.quantity == Decimal("1.81818181")
    assert fill.qty_truncated is True
    assert order.stop_price == Decimal("100.00000000")
    assert order.status is OrderStatus.FILLED


@pytest.mark.parametrize(
    ("fee_rate", "expected_quantity"),
    [
        (Decimal("0"), Decimal("0.09317241")),
        (Decimal("0.0004"), Decimal("0.09309794")),
    ],
)
def test_margin_cap_truncates_down_and_leaves_one_forced_exit_fee(
    fee_rate: Decimal,
    expected_quantity: Decimal,
) -> None:
    """Keep margin, entry fee, and one known liquidation fee within cash."""
    decision = make_candle(
        0,
        open_price=106_500.0,
        high=107_500.0,
        low=106_000.0,
        close=107_000.0,
    )
    next_bar = make_candle(
        1,
        open_price=107_327.9,
        high=108_000.0,
        low=106_000.0,
        close=107_500.0,
    )
    order = normalize_order(
        make_request(
            quantity=1.0,
            side=OrderSide.SELL,
            position_side=PositionSide.SHORT,
        ),
        order_id=f"real-scale-margin-{fee_rate}",
    )
    fill = match(
        order,
        decision,
        [decision, next_bar],
        FakeCostModel(fee_rate=fee_rate),
        "next_bar",
        available_margin=Decimal("10000"),
        leverage=1,
    )
    margin = (fill.price * fill.quantity).quantize(Decimal("0.00000001"))

    assert fill.quantity == expected_quantity
    assert margin + fill.fee * 2 <= Decimal("10000")
    assert fill.qty_truncated is True


def test_isolated_funding_updates_margin_liquidation_price_and_caps_payment() -> None:
    position = make_position()
    book = PositionBook([position])

    receipt = book.apply_funding(
        position,
        Decimal("-5"),
        maintenance_margin_rate=Decimal("0.004"),
    )

    assert receipt.applied_cost == Decimal("-5.00000000")
    assert receipt.exhausted is False
    assert position.margin == Decimal("25.00000000")
    assert position.liquidation_price == Decimal("87.90000000")
    assert book.check_liquidation(position, Decimal("89")) is False

    payment = book.apply_funding(
        position,
        Decimal("30"),
        maintenance_margin_rate=Decimal("0.004"),
    )

    assert payment.theoretical_cost == Decimal("30.00000000")
    assert payment.applied_cost == Decimal("25.00000000")
    assert payment.exhausted is True
    assert position.margin == Decimal("0E-8")
    assert position.liquidation_price == Decimal("100.40000000")


def test_funding_exhaustion_liquidation_fill_is_deterministic() -> None:
    position = make_position()
    boundary = datetime(2026, 1, 1, 8, tzinfo=UTC)

    fill = liquidation_fill(
        position,
        Decimal("100"),
        boundary + timedelta(milliseconds=1),
        FakeCostModel(fee_rate=Decimal("0.0004")),
    )

    assert fill.reference_price == Decimal("100.00000000")
    assert fill.timestamp == boundary + timedelta(milliseconds=1)
    assert fill.exit_reason is ExitReason.LIQUIDATION
    assert fill.reduce_only is True
    assert fill.fee == Decimal("0.08000000")


def test_fill_timing_immediate_uses_decision_close_and_unknown_values_fail() -> None:
    decision = make_candle(0, close=101.0)
    immediate_order = normalize_order(make_request(), order_id="immediate-entry")
    fill = match(
        immediate_order,
        decision,
        [],
        FakeCostModel(),
        "immediate",
    )
    assert fill.reference_price == Decimal("101.00000000")
    assert fill.timestamp == decision.close_time

    with pytest.raises(ValueError, match="fill_timing"):
        match(
            normalize_order(make_request(), order_id="invalid-timing"),
            decision,
            [],
            FakeCostModel(),
            "unknown",
        )


def test_simultaneous_stop_and_take_profit_resolves_to_stop_loss() -> None:
    candle = make_candle(1, open_price=100.0, high=106.0, low=94.0, close=101.0)
    fill = resolve_triggers(
        make_position(),
        [candle],
        FakeCostModel(),
        stop_price=Decimal("95"),
        take_profit_price=Decimal("105"),
        entry_time=datetime(2026, 1, 1, tzinfo=UTC),
    )
    assert fill is not None
    assert fill.exit_reason is ExitReason.STOP_LOSS
    assert fill.reference_price == Decimal("95.00000000")


def test_trigger_gap_uses_unfavorable_open_and_skips_the_fill_candle() -> None:
    fill_candle = make_candle(1, open_price=100.0, high=102.0, low=90.0, close=91.0)
    later_candle = make_candle(2, open_price=90.0, high=92.0, low=89.0, close=91.0)
    entry_time = fill_candle.open_time
    fill = resolve_triggers(
        make_position(liquidation_price=Decimal("80")),
        [fill_candle, later_candle],
        FakeCostModel(),
        stop_price=Decimal("95"),
        entry_time=entry_time,
    )
    assert fill is not None
    assert fill.timestamp == later_candle.close_time
    assert fill.reference_price == Decimal("90.00000000")
    assert fill.gap_filled is True


def test_take_profit_and_liquidation_are_not_checked_on_the_fill_candle() -> None:
    """The fill candle is skipped for every trigger, not only for the stop.

    Each scenario touches its level inside the fill candle and again in the next
    candle. The exit lands in the next candle both times, which is what the
    capability list states for the target and the forced liquidation.
    """
    fill_candle = make_candle(1, open_price=100.0, high=112.0, low=99.0, close=101.0)
    later_candle = make_candle(2, open_price=101.0, high=106.0, low=100.0, close=102.0)
    target = resolve_triggers(
        make_position(liquidation_price=Decimal("80")),
        [fill_candle, later_candle],
        FakeCostModel(),
        take_profit_price=Decimal("105"),
        entry_time=fill_candle.open_time,
    )
    assert target is not None
    assert target.exit_reason is ExitReason.TAKE_PROFIT
    assert target.timestamp == later_candle.close_time
    assert target.reference_price == Decimal("105.00000000")

    crash_candle = make_candle(1, open_price=100.0, high=101.0, low=70.0, close=95.0)
    next_candle = make_candle(2, open_price=95.0, high=96.0, low=79.0, close=90.0)
    liquidated = resolve_triggers(
        make_position(liquidation_price=Decimal("80")),
        [crash_candle, next_candle],
        FakeCostModel(),
        entry_time=crash_candle.open_time,
    )
    assert liquidated is not None
    assert liquidated.exit_reason is ExitReason.LIQUIDATION
    assert liquidated.timestamp == next_candle.close_time
    assert liquidated.reference_price == Decimal("80.00000000")


def test_position_book_owns_open_increase_reduce_close_and_accounting_identity() -> None:
    book = PositionBook()
    book.apply(
        make_fill(price=Decimal("100"), quantity=Decimal("2")),
        leverage=10,
        margin_type=MarginType.ISOLATED,
        liquidation_price=Decimal("90.4"),
    )
    book.apply(make_fill(price=Decimal("130"), quantity=Decimal("1")))
    position = book.get("BTCUSDT", PositionSide.LONG)
    assert position is not None
    assert position.quantity == Decimal("3.00000000")
    assert position.average_price == Decimal("110.00000000")
    assert position.margin == Decimal("33.00000000")
    position.update_price(Decimal("120"))
    equity = recompute(Decimal("1000"), position)
    assert equity == Decimal("1063.00000000")
    assert_identity(Decimal("1000"), Decimal("63"), equity)

    book.apply(
        make_fill(
            price=Decimal("120"),
            quantity=Decimal("3"),
            reduce_only=True,
        )
    )
    assert book.get("BTCUSDT", PositionSide.LONG) is None


def test_opening_a_position_requires_the_keyword_only_book_context() -> None:
    with pytest.raises(ValueError, match="leverage and margin_type"):
        PositionBook().apply(make_fill(price=Decimal("100"), quantity=Decimal("1")))


_SLIPPAGE_COSTS = FakeCostModel(
    fee_rate=Decimal("0.0004"),
    fixed_slippage=Decimal("0.0005"),
    gap_multiplier=Decimal("2"),
)
_SLIPPAGE_QUANTITY = Decimal("4040.69")
_SLIPPAGE_ENTRY_PRICE = Decimal("2.3457")
_SLIPPAGE_ENTRY_TIME = datetime(2026, 1, 1, tzinfo=UTC)
_SLIPPAGE_DECISION = make_candle(0, open_price=2.3, high=2.4, low=2.2, close=2.35)
_SLIPPAGE_NEXT = make_candle(1, open_price=2.34567891, high=2.41, low=2.29, close=2.38)
_SLIPPAGE_TRIGGER = make_candle(1, open_price=2.3457, high=2.4012, low=2.2873, close=2.36)
_SLIPPAGE_GAP_DOWN = make_candle(1, open_price=2.28734567, high=2.30, low=2.25, close=2.27)
_SLIPPAGE_GAP_UP = make_candle(1, open_price=2.40123457, high=2.45, low=2.39, close=2.42)


def _slippage_position(side: PositionSide, liquidation_price: str) -> Position:
    """Return a 4040.69-unit position whose fills settle off the price grid."""
    total_cost = quantize_amount(_SLIPPAGE_QUANTITY * _SLIPPAGE_ENTRY_PRICE)
    return replace(
        make_position(side=side, liquidation_price=Decimal(liquidation_price)),
        quantity=_SLIPPAGE_QUANTITY,
        average_price=_SLIPPAGE_ENTRY_PRICE,
        total_cost=total_cost,
        current_price=_SLIPPAGE_ENTRY_PRICE,
        leverage=5,
        margin=quantize_amount(total_cost / 5),
        entry_price=_SLIPPAGE_ENTRY_PRICE,
        mark_price=_SLIPPAGE_ENTRY_PRICE,
    )


def _entry_fill(
    *,
    side: OrderSide = OrderSide.BUY,
    position_side: PositionSide = PositionSide.LONG,
    order_type: OrderType = OrderType.MARKET,
    stop_price: float | None = None,
    market_type: MarketType = MarketType.FUTURES,
    available_margin: Decimal | None = None,
    leverage: int = 1,
) -> Callable[[], Fill]:
    def fill() -> Fill:
        request = replace(
            make_request(
                quantity=float(_SLIPPAGE_QUANTITY),
                stop_price=stop_price,
                order_type=order_type,
                side=side,
                position_side=position_side,
            ),
            market_type=market_type,
        )
        return match(
            normalize_order(request, order_id="slippage-entry"),
            _SLIPPAGE_DECISION,
            [_SLIPPAGE_DECISION, _SLIPPAGE_NEXT],
            _SLIPPAGE_COSTS,
            "next_bar",
            available_margin=available_margin,
            leverage=leverage,
        )

    return fill


def _trigger_fill(
    position: Position,
    candle: Candle,
    *,
    stop_price: str | None = None,
    take_profit_price: str | None = None,
) -> Callable[[], Fill]:
    def fill() -> Fill:
        resolved = resolve_triggers(
            position,
            [candle],
            _SLIPPAGE_COSTS,
            stop_price=None if stop_price is None else Decimal(stop_price),
            take_profit_price=None if take_profit_price is None else Decimal(take_profit_price),
            entry_time=_SLIPPAGE_ENTRY_TIME,
        )
        assert resolved is not None
        return resolved

    return fill


def _funding_liquidation_fill() -> Fill:
    return liquidation_fill(
        _slippage_position(PositionSide.LONG, "2.1"),
        Decimal("2.10987654"),
        datetime(2026, 1, 1, 8, tzinfo=UTC) + timedelta(milliseconds=1),
        _SLIPPAGE_COSTS,
    )


_LONG = _slippage_position(PositionSide.LONG, "1.9")
_SHORT = _slippage_position(PositionSide.SHORT, "2.8")

# Each row records the amount its settled price implies. The model's amount, which the
# record held before issue #104, is in the comment and differs on every row.
_FILL_PATH_CASES = [
    pytest.param(
        _entry_fill(), "2.34685175", "4040.69", "4.73908286", id="market buy"
    ),  # model 4.73908066
    pytest.param(
        _entry_fill(side=OrderSide.SELL, position_side=PositionSide.SHORT),
        "2.34450607",
        "4040.69",
        "4.73908286",
        id="market sell",
    ),  # model 4.73908066
    pytest.param(
        _entry_fill(available_margin=Decimal("5000"), leverage=1),
        "2.34685175",
        "2128.81073439",
        "2.49675438",
        id="margin-truncated buy",
    ),  # model 2.49675322
    pytest.param(
        _entry_fill(market_type=MarketType.SPOT),
        "2.34685175",
        "4040.69",
        "4.73908286",
        id="spot buy",
    ),  # model 4.73908066
    pytest.param(
        _entry_fill(order_type=OrderType.STOP_MARKET, stop_price=2.3311),
        "2.34802459",
        "4040.69",
        "9.47816572",
        id="stop-market buy, gap",
    ),  # model 9.47816131
    pytest.param(
        _trigger_fill(_LONG, _SLIPPAGE_TRIGGER, stop_price="2.29876543"),
        "2.29761605",
        "4040.69",
        "4.64428827",
        id="long stop, in bar",
    ),  # model 4.64429924
    pytest.param(
        _trigger_fill(_SHORT, _SLIPPAGE_TRIGGER, stop_price="2.39876543"),
        "2.39996481",
        "4040.69",
        "4.84632277",
        id="short stop, in bar",
    ),  # model 4.84633374
    pytest.param(
        _trigger_fill(_LONG, _SLIPPAGE_GAP_DOWN, stop_price="2.29876543"),
        "2.28505832",
        "4040.69",
        "9.24247227",
        id="long stop, gap",
    ),  # model 9.24245478
    pytest.param(
        _trigger_fill(_LONG, _SLIPPAGE_TRIGGER, take_profit_price="2.39876543"),
        "2.39756605",
        "4040.69",
        "4.84632277",
        id="long target, in bar",
    ),  # model 4.84633374
    pytest.param(
        _trigger_fill(_LONG, _SLIPPAGE_GAP_UP, take_profit_price="2.39876543"),
        "2.39883334",
        "4040.69",
        "9.70262605",
        id="long target, gap",
    ),  # model 9.70264451
    pytest.param(
        _trigger_fill(_SHORT, _SLIPPAGE_TRIGGER, take_profit_price="2.29876543"),
        "2.29991481",
        "4040.69",
        "4.64428827",
        id="short target, in bar",
    ),  # model 4.64429924
    pytest.param(
        _trigger_fill(_slippage_position(PositionSide.LONG, "2.29012345"), _SLIPPAGE_TRIGGER),
        "2.28897839",
        "4040.69",
        "4.62683249",
        id="liquidation, in bar",
    ),  # model 4.62683946
    pytest.param(
        _funding_liquidation_fill,
        "2.10882160",
        "4040.69",
        "4.26268551",
        id="funding liquidation",
    ),  # model 4.26267852
]


@pytest.mark.parametrize(("fill_of", "price", "quantity", "slippage"), _FILL_PATH_CASES)
def test_every_fill_path_records_the_slippage_its_price_implies(
    fill_of: Callable[[], Fill],
    price: str,
    quantity: str,
    slippage: str,
) -> None:
    fill = fill_of()

    assert fill.price == Decimal(price)
    assert fill.quantity == Decimal(quantity)
    assert fill.slippage == Decimal(slippage)
    assert fill.slippage == quantize_amount(abs(fill.price - fill.reference_price) * fill.quantity)


def test_a_price_too_low_to_move_records_no_slippage() -> None:
    decision = make_candle(
        0, open_price=0.00000894, high=0.0000091, low=0.0000088, close=0.00000894
    )
    next_bar = make_candle(
        1, open_price=0.00000894, high=0.0000091, low=0.0000088, close=0.00000894
    )
    order = normalize_order(make_request(quantity=100_000_000.0), order_id="tiny-price")

    fill = match(order, decision, [decision, next_bar], _SLIPPAGE_COSTS, "next_bar")

    # The model asks for 0.447 here, but 0.00000894 * 0.0005 per unit is below half of the
    # last price digit, so the price cannot move and nothing is charged.
    assert fill.price == fill.reference_price == Decimal("0.00000894")
    assert fill.slippage == Decimal("0")


def test_a_half_unit_record_rounds_to_even() -> None:
    price, quantity = Decimal("0.0001"), Decimal("2.5")
    position = replace(
        make_position(liquidation_price=Decimal("0.00005")),
        quantity=quantity,
        average_price=price,
        total_cost=quantize_amount(quantity * price),
        current_price=price,
        leverage=1,
        margin=quantize_amount(quantity * price),
        entry_price=price,
        mark_price=price,
    )

    fill = liquidation_fill(
        position,
        price,
        datetime(2026, 1, 1, 8, tzinfo=UTC) + timedelta(milliseconds=1),
        FakeCostModel(fixed_slippage=Decimal("0.0001")),
    )

    # One price unit on 2.5 units is 0.000000025, exactly half a unit; half-even rounding
    # records 2 units.
    assert fill.price == Decimal("0.00009999")
    assert fill.slippage == Decimal("0.00000002")


def test_an_off_grid_reference_records_from_the_stored_reference() -> None:
    position = replace(
        make_position(),
        quantity=Decimal("4"),
        total_cost=Decimal("400"),
        margin=Decimal("40"),
    )

    fill = liquidation_fill(
        position,
        Decimal("1.000000004"),
        datetime(2026, 1, 1, 8, tzinfo=UTC) + timedelta(milliseconds=1),
        FakeCostModel(fixed_slippage=Decimal("0.0001")),
    )

    # Fill stores the reference on the 8-place grid, and the record uses that stored value:
    # the unstored reference would record 0.00040002.
    assert fill.reference_price == Decimal("1.00000000")
    assert fill.price == Decimal("0.99990000")
    assert fill.slippage == Decimal("0.00040000")


def test_an_off_grid_reference_that_rounds_up_records_from_the_stored_reference() -> None:
    position = replace(
        make_position(),
        quantity=Decimal("4"),
        total_cost=Decimal("400"),
        margin=Decimal("40"),
    )

    fill = liquidation_fill(
        position,
        Decimal("1.000000006"),
        datetime(2026, 1, 1, 8, tzinfo=UTC) + timedelta(milliseconds=1),
        FakeCostModel(fixed_slippage=Decimal("0.0001")),
    )

    # The ninth digit rounds the stored reference up, so the record must use the rounded
    # value: a reference truncated to 1.00000000 would record 0.00039996.
    assert fill.reference_price == Decimal("1.00000001")
    assert fill.price == Decimal("0.99990001")
    assert fill.slippage == Decimal("0.00040000")
