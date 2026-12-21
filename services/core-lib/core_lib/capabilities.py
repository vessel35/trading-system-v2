"""Record what this platform can express, so a strategy author never has to guess.

A strategy document is judged against two different kinds of fact, and confusing
them is what this module exists to prevent.

**Inventory** is what happens to be deployed right now: which indicator/parameter
combinations and candlestick patterns are registered, and which money-management
modes are deployed. Inventory is queried, from ``core_lib.indicators.registry``,
``core_lib.patterns``, and ``trading_plugins.discovery``.

**No ``value`` here may be inventory**, and a test enforces it. Values are what
the drift tests assert equality on, so a value listing today's policy modes would
have to be edited, inside ``core_lib``, before a third policy could ship - which
is exactly the rule that adding a strategy or a policy is a file plus a
registration row (contract section 6.1). A ``statement`` may name a deployed
thing as an example, because prose is read rather than asserted on; naming an
example goes stale visibly, while a pinned value goes stale by blocking someone.

**Capability** is what the platform can express at all: how many symbols one run
trades, when a fill happens, whether a position can be exited in part, whether a
protection price can move after entry. These change only when platform code
changes, so they are recorded here and pinned by tests.

Nothing imports this module at runtime. It is read by the strategy-authoring
procedure and by the tests that keep it honest. Because ``core_lib`` cannot see
``backtest_service`` or ``trading_plugins``, each entry names the test that
checks it, and those tests live in the service where the truth is visible.

What the tests prove, and what they do not: a ``STRUCTURE`` check reads a type,
its fields, or its annotations; a ``BEHAVIOR`` check calls the real code and
observes the value or the refusal. Neither proves that a *second* path will not
appear later. A partial-exit path added beside the one this module describes
would leave every test passing. Catching that is a review responsibility, not a
test's.

Read the path each statement is about. Several capabilities differ between a
backtest and paper execution - risk limits especially - and a statement that did
not say which one it meant would be false half the time.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from core_lib.candles import TIMEFRAME_PATTERN
from core_lib.identifiers import PLUGIN_IDENTIFIER_PATTERN
from core_lib.series import MAX_SERIES_HISTORY_DEPTH

__all__ = [
    "PLATFORM_CAPABILITIES",
    "Capability",
    "CapabilityProof",
    "capability",
]


class CapabilityProof(StrEnum):
    """How the named test establishes one capability."""

    STRUCTURE = "structure"
    """It reads a type, its fields, or its annotations."""

    BEHAVIOR = "behavior"
    """It calls the real code and observes the value or the refusal."""


@dataclass(frozen=True, slots=True)
class Capability:
    """One thing the platform can or cannot express."""

    id: str
    statement: str
    value: object
    proof: CapabilityProof
    """The strongest kind of check among ``verified_by``."""

    verified_by: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("capability id must not be empty")
        if not self.statement.strip():
            raise ValueError(f"capability {self.id!r} must carry a statement")
        if not self.verified_by:
            raise ValueError(f"capability {self.id!r} must name at least one test")
        for reference in self.verified_by:
            path, separator, function = reference.partition("::")
            if not path.endswith(".py") or not separator or not function:
                raise ValueError(
                    f"capability {self.id!r} names {reference!r}, "
                    "which is not a 'path/to/test.py::function' reference"
                )


def _entries(*items: Capability) -> Mapping[str, Capability]:
    listed: dict[str, Capability] = {}
    for item in items:
        if item.id in listed:
            raise ValueError(f"duplicate capability id: {item.id}")
        listed[item.id] = item
    return MappingProxyType(listed)


_CORE_TESTS: Final = "services/core-lib/tests/test_core_lib_capabilities.py"
_BACKTEST_TESTS: Final = "services/backtest-service/tests/test_backtest_service_capabilities.py"
_PLUGIN_TESTS: Final = "services/trading-plugins/tests/test_trading_plugins_capabilities.py"
_SIGNAL_TESTS: Final = "services/signal-service/tests/test_signal_generation.py"
_ENGINE_TESTS: Final = "services/backtest-service/tests/test_engine_and_harness.py"
_MANAGER_TESTS: Final = "services/core-lib/tests/test_strategy_manager.py"
_EXECUTION_TESTS: Final = "services/core-lib/tests/test_execution.py"
_COST_TESTS: Final = "services/core-lib/tests/test_costs_and_sizing.py"
_IDENTIFIER_TESTS: Final = "services/core-lib/tests/test_identifiers.py"
_RUN_CONFIG_TESTS: Final = "services/backtest-service/tests/test_run_config.py"
_DISCOVERY_TESTS: Final = "services/trading-plugins/tests/test_discovery.py"
_RESAMPLE_TESTS: Final = "services/core-lib/tests/test_candle_resampling.py"
_ADAPTER_TESTS: Final = "services/backtest-service/tests/test_input_execution_adapters.py"
_WALLET_TESTS: Final = "services/wallet-service/tests/test_wallet_service.py"


PLATFORM_CAPABILITIES: Final[Mapping[str, Capability]] = _entries(
    # ----- what one run covers -------------------------------------------------
    Capability(
        id="run.traded_symbols",
        statement=(
            "One run trades exactly one symbol. A second instrument reaches the strategy "
            "only through a registered paired series, which is named by reference_symbol "
            "and computed from both instruments; its raw candles never arrive and it is "
            "never traded. So a rule may compare two instruments if a registered series "
            "does the comparing, but a rule that positions in both cannot be expressed."
        ),
        value=1,
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(
            f"{_BACKTEST_TESTS}::test_run_config_names_one_traded_symbol",
            f"{_ENGINE_TESTS}"
            "::test_paired_series_waits_for_a_close_without_future_reference_values_and_records_source",
        ),
    ),
    Capability(
        id="run.decision_timeframes",
        statement=(
            "One run makes decisions on exactly one timeframe. Series may name other "
            "timeframes (see series.multi_timeframe), but the bar that calls the strategy "
            "is always the run's own timeframe."
        ),
        value=1,
        proof=CapabilityProof.STRUCTURE,
        verified_by=(f"{_BACKTEST_TESTS}::test_run_config_names_one_decision_timeframe",),
    ),
    Capability(
        id="run.fill_timing",
        statement=(
            "A decision made on a closed bar fills on the next bar. The run configuration "
            "refuses any other timing, because filling at the deciding bar's own close is "
            "the same-bar execution the authoring contract forbids."
        ),
        value=("next_bar",),
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(f"{_BACKTEST_TESTS}::test_run_config_accepts_next_bar_fills_only",),
    ),
    Capability(
        id="run.decision_trigger",
        statement=(
            "The strategy is called once per confirmed bar of the run's timeframe. The "
            "one-minute sub-candle trigger feed is a reserved name and is refused."
        ),
        value=("tf_candle",),
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(
            f"{_BACKTEST_TESTS}::test_run_config_accepts_the_timeframe_candle_trigger_only",
        ),
    ),
    Capability(
        id="run.concurrent_directional_positions",
        statement=(
            "A run holds at most one directional position. A long and a short at once is "
            "a runtime error, and a second entry on the side already held is skipped and "
            "recorded as pyramiding_disabled."
        ),
        value=1,
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(f"{_BACKTEST_TESTS}::test_engine_refuses_two_directional_positions",),
    ),
    Capability(
        id="run.strategy_inputs",
        statement=(
            "A strategy is called with two things: a mapping holding exactly these six "
            "keys, and the position it currently holds, which is None when flat. The "
            "position describes the open trade - its quantity, entry price, leverage, and "
            "liquidation price - and nothing else arrives. There is no equity, no cash, and "
            "no record of any closed trade, so a strategy cannot count its own wins, "
            "losses, or trades per day."
        ),
        value=("candles", "candle", "symbol", "timeframe", "market_type", "indicators"),
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(
            f"{_ENGINE_TESTS}::test_engine_passes_exactly_the_six_declared_inputs",
            f"{_CORE_TESTS}::test_a_strategy_is_called_with_market_data_and_its_open_position",
        ),
    ),
    # ----- series and candles --------------------------------------------------
    Capability(
        id="series.sources",
        statement=(
            "A series is a registered indicator or a registered candlestick pattern, and "
            "nothing else. The two name spaces are disjoint, so a declaration is routed to "
            "one registry or the other by name alone."
        ),
        value=("indicator registry", "pattern registry"),
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(f"{_CORE_TESTS}::test_series_come_from_two_disjoint_registries",),
    ),
    Capability(
        id="series.multi_timeframe",
        statement=(
            "A strategy may declare a series on a timeframe other than the one it runs on, "
            "and the value it reads is taken from the last higher bar that had closed at "
            "decision time. The run's own timeframe is named 'strategy'; naming it "
            "concretely is refused so two declarations cannot collide on one execution key."
        ),
        value=True,
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(
            f"{_CORE_TESTS}::test_a_series_may_name_another_timeframe_but_not_the_running_one",
            f"{_ENGINE_TESTS}"
            "::test_multi_timeframe_series_aligns_without_future_values_and_records_its_source",
        ),
    ),
    Capability(
        id="series.raw_candle_streams",
        statement=(
            "Only one raw candle stream reaches the strategy: the run's own timeframe. A "
            "rule that must walk the highs and lows of a higher timeframe bar by bar cannot "
            "be expressed unless that reading is itself a registered series."
        ),
        value=1,
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(
            f"{_ENGINE_TESTS}"
            "::test_multi_timeframe_series_aligns_without_future_values_and_records_its_source",
        ),
    ),
    Capability(
        id="series.registration_unit",
        statement=(
            "An indicator is registered as a name together with one parameter combination, "
            "so a combination that is not registered cannot be declared. Patterns are "
            "registered by name and take no parameters."
        ),
        value="name and parameter combination",
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(f"{_CORE_TESTS}::test_an_unregistered_parameter_combination_is_refused",),
    ),
    Capability(
        id="series.value_shapes",
        statement=(
            "One bar of a series is either a single number or a mapping of named outputs. "
            "Candlestick patterns are always the second shape."
        ),
        value=("float", "dict[str, float]"),
        proof=CapabilityProof.STRUCTURE,
        verified_by=(f"{_CORE_TESTS}::test_a_series_value_is_a_number_or_named_numbers",),
    ),
    Capability(
        id="series.history_depth",
        statement=(
            "A strategy receives one value per registered series, the value at the deciding bar, "
            "unless its declaration sets history_depth above 1; history_depth 1 is the same as "
            "leaving it out. A series whose declarations on one timeframe set a largest "
            "history_depth D of 2 or more arrives as a tuple of D values in time order: the "
            "last is the deciding bar's value and each earlier one is the value the series "
            "produced when that earlier bar of its own timeframe closed. "
            "D runs up to the value recorded here. The series then needs its registered warm-up "
            "plus D - 1 bars, which raises its stream's warm-up when that is the largest "
            "requirement there, so the tuple is full from the first evaluated bar. A longer "
            "warm-up seeds every other single-symbol series on that stream, indicator or "
            "pattern and including one a policy reads, from more bars, so the declaring "
            "strategy's other values can differ from a run without the depth. A paired series "
            "is still seeded from its last matched bar pairs, as many as its registered warm-up, "
            "and is unaffected, as is every series of a strategy that declares no depth. "
            "A depth above 1 is refused "
            "for a paired series, on a timeframe shorter than the run's, in an explicit series "
            "selection, and when the run's indicator mode would not compute that series. Signal "
            "generation passes a tuple only for a series on the run's own timeframe and refuses a "
            "depth above 1 on any other timeframe; author_check refuses that declaration as well, "
            "so a window on another timeframe is for direct backtests only. "
            "Signal generation's policy below is the policy of the runtime it builds in manual "
            "mode: the manual policy when the strategy supports money management (signal "
            "generation does not start when manual is not among the supported modes or the "
            "strategy declares the TradingSignal decision contract), and no policy when the "
            "strategy does not. Signal generation passes the same tuple as a backtest at a "
            "decision when all five of these hold: (1) the same strategy class and version, "
            "params, symbol, run timeframe and registry; (2) the backtest's selection adds no "
            "series on the run's timeframe, meaning its indicator mode is auto, or explicit "
            "with a list that picks there only the strategy's declarations and the series the "
            "backtest's money-management policy requires on the strategy timeframe (indicator "
            "mode all adds every registered indicator there and breaks this), and with that "
            "selection the backtest computes on the run's timeframe the same series that "
            "signal generation resolves there, which are the strategy's declarations and the "
            "series its policy requires on the strategy timeframe, resolved in indicator mode "
            "auto, or the strategy's declarations alone when it has no policy; (3) the "
            "backtest's money-management policy requires the same warm-up on the run's "
            "timeframe as signal generation's policy, a side without a policy requiring none, "
            "so with (1) and (2) both seed from the same number of bars; (4) the backtest "
            "starts at the open time of the bar the session decided when it last started or "
            "rewarmed, so both seed from the same bars; (5) both receive the same candles from "
            "the first seed bar to the decision, and the decision comes before the session's "
            "next rewarm. A run that breaks any of these can pass different values, as it "
            "already can for the deciding value. "
            "The tuple holds only that series' last D values; the strategy still keeps no state, "
            "and every confirmed candle remains in its candles input. The shape of each element "
            "is what series.value_shapes states."
        ),
        value=MAX_SERIES_HISTORY_DEPTH,
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(
            f"{_ENGINE_TESTS}::test_a_strategy_receives_one_value_per_resolved_series_at_each_bar",
            f"{_ENGINE_TESTS}"
            "::test_a_declared_history_depth_passes_earlier_values_aligned_with_candles",
            f"{_ENGINE_TESTS}::test_a_longer_timeframe_history_holds_only_closed_bars",
            f"{_ENGINE_TESTS}::test_an_earlier_value_is_the_value_its_bar_produced",
            f"{_ENGINE_TESTS}"
            "::test_the_document_07_retest_rule_is_expressible_within_a_history_depth",
            f"{_ENGINE_TESTS}"
            "::test_a_window_differs_from_signal_generation_when_a_parity_condition_breaks",
            f"{_ENGINE_TESTS}::test_a_declared_depth_reseeds_the_other_series_of_its_stream",
            f"{_CORE_TESTS}::test_history_depth_is_bounded_and_refused_on_a_shorter_timeframe",
            f"{_SIGNAL_TESTS}"
            "::test_signal_generation_passes_the_backtest_history_window_on_the_run_timeframe",
            f"{_SIGNAL_TESTS}::test_signal_generation_refuses_a_history_depth_on_another_timeframe",
        ),
    ),
    Capability(
        id="series.warmup_is_the_longest_requirement",
        statement=(
            "In a backtest the Engine keeps as warm-up for the run's own timeframe only the "
            "last bars that closed at or before the run start. How many is the largest of the "
            "strategy's min_history, the registered warm-up of each series resolved on that "
            "timeframe plus its declared history depth minus one, including one a policy reads "
            "there such as the ATR behind an ATR "
            "stop, and the min_history of each policy requirement on that timeframe. Every "
            "series on the run's timeframe other than a paired series, which is computed from "
            "two symbols, is computed from those bars, and the strategy's "
            "candle list starts with them; neither those series nor that list uses an earlier "
            "bar, even when the data feed holds one. Neither a series declaration nor the run "
            "configuration has a warm-up setting. A series that carries state forward, such "
            "as Wilder-smoothed RSI and ATR or an output that keeps its previous value, can "
            "therefore differ from the value a longer continuous history gives. Evidence "
            "records each series' registered warm-up, and the number of bars kept as "
            "warmup_candles. The Turtle daily N is not one of these series: it is computed "
            "over every daily bar the data feed returned for the run."
        ),
        value="longest_requirement_per_stream",
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(
            f"{_ENGINE_TESTS}::test_series_are_seeded_from_the_longest_warmup_on_their_stream",
            f"{_ENGINE_TESTS}::test_warmup_counts_are_kept_per_timeframe_and_policy_minimum_wins",
            f"{_ENGINE_TESTS}"
            "::test_indicator_mode_changes_selection_and_longest_history_owns_warmup",
        ),
    ),
    Capability(
        id="candles.kinds",
        statement=(
            "Candles are exchange-confirmed OHLCV, optionally regrouped into a longer "
            "timeframe. There is no derived candle type such as Heikin-Ashi or Renko, and "
            "no place in the run configuration to select one."
        ),
        value=("exchange_confirmed_ohlcv", "resampled"),
        proof=CapabilityProof.STRUCTURE,
        verified_by=(
            f"{_CORE_TESTS}::test_a_candle_does_not_carry_a_kind",
            f"{_BACKTEST_TESTS}::test_run_config_cannot_select_a_candle_kind",
        ),
    ),
    Capability(
        id="candles.resampled_timeframes",
        statement=(
            "A run may use any timeframe that is a whole number of minutes, hours, or days "
            "(the value is the accepted form): the data feed regroups confirmed 1m rows into "
            "that timeframe, so a 5m run needs no 5m table. Which symbols and dates have 1m "
            "rows is inventory, read from the data rather than from this list."
        ),
        value=TIMEFRAME_PATTERN.pattern,
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(
            f"{_RESAMPLE_TESTS}::test_any_whole_minute_timeframe_is_built_from_1m_rows",
            f"{_ADAPTER_TESTS}::test_data_feed_resamples_complete_1m_rows_and_enforces_up_to",
        ),
    ),
    # ----- what a decision is --------------------------------------------------
    Capability(
        id="decision.intent_fields",
        statement=(
            "A decision carries exactly these seven fields. Stop price, target price, "
            "quantity, and leverage are not among them: they belong to money management."
        ),
        value=(
            "action",
            "symbol",
            "timestamp",
            "reference_price",
            "confidence",
            "reason",
            "metadata",
        ),
        proof=CapabilityProof.STRUCTURE,
        verified_by=(f"{_CORE_TESTS}::test_a_decision_carries_no_sizing_or_protection",),
    ),
    Capability(
        id="decision.money_management_needs_decision_intent",
        statement=(
            "A policy attaches only to a strategy that declares the DecisionIntent "
            "contract. A strategy still declaring the legacy TradingSignal contract is "
            "refused a policy outright."
        ),
        value=True,
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(f"{_MANAGER_TESTS}::test_policy_attachment_rejects_mutated_legacy_metadata",),
    ),
    # ----- money management ----------------------------------------------------
    Capability(
        id="money_management.volatility_inputs_per_policy",
        statement=(
            "A policy must declare exactly one volatility input. Declaring none or two is "
            "refused at entry, so a policy whose protection needs no market input - a fixed "
            "percentage stop, for instance - cannot run without changing the runtime."
        ),
        value=1,
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(
            f"{_BACKTEST_TESTS}::test_a_policy_must_declare_exactly_one_volatility_input",
        ),
    ),
    Capability(
        id="money_management.prepared_requirement_timeframes",
        statement=(
            "Values are prepared for a policy requirement on the run's own timeframe and, "
            "through the Turtle daily-N path, on 1d. The annotation names those two, but "
            "the constructor does not enforce them, so a requirement naming any other "
            "timeframe is built happily and then finds no value at run time."
        ),
        value=("strategy", "1d"),
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(f"{_CORE_TESTS}::test_a_policy_requirement_timeframe_is_not_validated",),
    ),
    Capability(
        id="money_management.protection_fixed_at_entry",
        statement=(
            "A policy plans once, at entry. Its protection prices are fixed from that "
            "moment: there is no method by which a policy revises a stop, moves it to break "
            "even, or trails it."
        ),
        value=True,
        proof=CapabilityProof.STRUCTURE,
        verified_by=(f"{_CORE_TESTS}::test_a_policy_plans_once_and_cannot_revise_protection",),
    ),
    Capability(
        id="money_management.protection_anchored_at_decision_price",
        statement=(
            "A policy plans its stop, and its target when it plans one, once, at the close of "
            "the bar that decided, from the decision's reference_price. StrategyBase.decide "
            "sets that price to the deciding bar's close, which the authoring contract names as "
            "the usual value, but a strategy may give another price; the Engine gives the "
            "policy no other price. The entry then fills on the next bar: the fill's reference "
            "price is that bar's open, entry slippage is applied to it, and it executes at "
            "least one millisecond after the deciding close. Under risk_based sizing the "
            "requested quantity is the plan's; under pct sizing, which turtle does not accept, "
            "the Engine computes it from cash, position_size_pct, and the signal price instead. "
            "The fill may still reduce it to fit the available margin in either mode, and, "
            "under risk_based sizing only, to fit the risk budget: equity times "
            "risk_per_trade divided by the distance from the decision's reference_price to the "
            "planned stop, a distance that is not measured from the fill. An entry that would "
            "be liquidated before its stop at the fill price is refused. Once filled, "
            "the Engine keeps the planned stop and target, rounded to the price tick, as the "
            "position's protection; they are not re-derived from the fill, and a stop the "
            "execution layer recomputes for its own quantity check does not replace them. So "
            "when the next bar opens away from the reference price, the stop and target sit at "
            "their planned distance from that price, not from the fill; an entry that fills "
            "farther from its stop than the reference price can lose more than the risk "
            "budget when the stop is hit, and a document that measures the stop and target "
            "from the entry price is only approximated."
        ),
        value="decision_reference_price",
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(
            f"{_ENGINE_TESTS}"
            "::test_protection_is_planned_at_the_decision_price_and_kept_after_the_fill",
        ),
    ),
    Capability(
        id="money_management.live_signal_requirements",
        statement=(
            "Running under signal generation asks more of a policy than backtesting does: "
            "it must declare that protection prices and leverage ignore account state, and "
            "its single input must be on the strategy timeframe. A policy that backtests "
            "may still be refused there."
        ),
        value=("protection_and_leverage_ignore_account_state", "one strategy-timeframe input"),
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(
            f"{_SIGNAL_TESTS}::test_signal_service_rejects_policy_without_signal_account_state_capability",
            f"{_SIGNAL_TESTS}::test_signal_generation_refuses_an_account_dependent_policy",
        ),
    ),
    # ----- execution -----------------------------------------------------------
    Capability(
        id="execution.protection_checked_from_bar_after_fill",
        statement=(
            "A stop, a target, and a forced liquidation are not checked on the bar that "
            "filled the entry; the trigger walk starts at the next bar. A level touched "
            "inside the fill bar does not close the position on that bar, and no run "
            "configuration or API turns this off."
        ),
        value=True,
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(
            f"{_EXECUTION_TESTS}::test_trigger_gap_uses_unfavorable_open_and_skips_the_fill_candle",
            f"{_EXECUTION_TESTS}::test_take_profit_and_liquidation_are_not_checked_on_the_fill_candle",
        ),
    ),
    Capability(
        id="execution.simultaneous_stop_and_target",
        statement=(
            "When one bar touches both the stop and the target, the position closes at the "
            "stop. The conservative reading is fixed; a bar cannot be read as reaching the "
            "target first."
        ),
        value="stop_loss",
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(
            f"{_EXECUTION_TESTS}::test_simultaneous_stop_and_take_profit_resolves_to_stop_loss",
        ),
    ),
    # ----- costs ---------------------------------------------------------------
    Capability(
        id="costs.funding_settlement",
        statement=(
            "A futures position settles funding, paying or receiving it, only at the UTC "
            "00:00, 08:00, and 16:00 boundaries, at most once per boundary; a spot position "
            "never settles funding. A boundary inside a bar or at its close is settled at the "
            "start of that bar, after orders fill at that bar's open and before its stop and "
            "target are checked, so a position stopped inside that bar still settles it. An "
            "entry that fills at or after a boundary does not settle that boundary. Each "
            "boundary uses the rate the data feed measured for it; when the feed has none, the "
            "run's funding_fallback_rate in cost_values is used, which is 0.0001 (0.01 percent) "
            "unless the run sets another value. Every settlement is recorded as measured or "
            "fallback, and a settlement that exhausts the position's margin liquidates the "
            "position one millisecond after that boundary."
        ),
        value=("00:00", "08:00", "16:00"),
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(
            f"{_ENGINE_TESTS}"
            "::test_funding_settles_only_at_utc_boundaries_with_measured_or_fallback_rates",
            f"{_ENGINE_TESTS}::test_funding_margin_exhaustion_liquidates_without_negative_cash",
            f"{_COST_TESTS}::test_funding_is_discrete_at_utc_boundaries_and_directional",
            f"{_COST_TESTS}"
            "::test_funding_boundaries_cover_coarse_intervals_without_double_charging",
        ),
    ),
    # ----- exits ---------------------------------------------------------------
    Capability(
        id="exit.partial",
        statement=(
            "An exit closes the whole position. Taking half off at a target and letting the "
            "rest run cannot be expressed."
        ),
        value=False,
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(f"{_BACKTEST_TESTS}::test_an_exit_request_closes_the_whole_position",),
    ),
    Capability(
        id="exit.trailing_stop",
        statement=(
            "There is no trailing stop. The order type exists in the enumeration, but "
            "matching one is refused as reserved."
        ),
        value=False,
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(f"{_CORE_TESTS}::test_matching_a_trailing_stop_is_refused",),
    ),
    Capability(
        id="exit.forced_close_at_last_close",
        statement=(
            "A position still open after the last bar of a run is closed by the Engine with "
            "reason END_OF_DATA. When a later bar follows whose open_time is not a bar's "
            "close_time, a position still open after that bar is processed, its stop, target, "
            "and liquidation checks included, is closed with reason DATA_GAP; a position that "
            "bar's protection already closed keeps that exit. Bars missing "
            "at the very end are not a gap: the run ends at the last bar it has. Both exits use "
            "the close of the last confirmed bar as the reference price and execute one "
            "millisecond after that bar closes; exit slippage and fee apply as for any exit, "
            "and the Engine sets the reason on the fill. The open of the bar after a gap is "
            "never used. A decision on that last bar, or on the bar before a gap, that would "
            "need the next bar to fill an order is recorded as a skip (end_of_data or "
            "next_candle_gap) instead of being filled."
        ),
        value=("END_OF_DATA", "DATA_GAP"),
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(
            f"{_ENGINE_TESTS}::test_end_of_data_and_a_data_gap_close_at_the_last_confirmed_close",
        ),
    ),
    # ----- risk ----------------------------------------------------------------
    Capability(
        id="risk.account_limits",
        statement=(
            "In a backtest these three are the whole of what a policy is told about the "
            "account's limits, and it receives them as an argument rather than being "
            "checked against them afterwards. Paper execution adds its own limits on top "
            "(see risk.paper_execution_guard); a backtest does not apply those."
        ),
        value=("risk_per_trade", "maintenance_margin_rate", "max_leverage"),
        proof=CapabilityProof.STRUCTURE,
        verified_by=(f"{_CORE_TESTS}::test_the_account_wide_limits_are_exactly_three",),
    ),
    Capability(
        id="risk.max_risk_per_trade",
        statement=(
            "Risk per trade is capped at one percent of equity and a larger value is "
            "refused, so a document asking for two percent cannot be honoured."
        ),
        value=0.01,
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(f"{_CORE_TESTS}::test_risk_per_trade_above_one_percent_is_refused",),
    ),
    Capability(
        id="risk.between_trade_rules",
        statement=(
            "A backtest applies no rule that reads earlier trades: no daily or weekly loss "
            "limit, no consecutive-loss halt, no cap on trades per day. The three functions "
            "in core_lib.sizing.exposure_limit read like such rules, and paper execution "
            "does aggregate through them, but the backtest engine calls each with one "
            "element under a fixed one-percent limit, so in a backtest nothing is summed. "
            "A document asking for any of these is asking for something a backtest result "
            "will not contain."
        ),
        value=(),
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(
            f"{_CORE_TESTS}::test_the_account_wide_limits_are_exactly_three",
            f"{_CORE_TESTS}::test_the_three_exposure_limits_share_one_body",
            f"{_ENGINE_TESTS}::test_engine_passes_exactly_the_six_declared_inputs",
        ),
    ),
    Capability(
        id="risk.independent_governor",
        statement=(
            "A backtest has no layer between the policy and execution that could refuse a "
            "trade on account-wide grounds: the policy keeps the limits itself and nothing "
            "rechecks it. This is the layer the authoring contract calls a target state, "
            "and it does not exist on the backtest path."
        ),
        value=False,
        proof=CapabilityProof.STRUCTURE,
        verified_by=(f"{_CORE_TESTS}::test_no_independent_risk_governor_stands_between_layers",),
    ),
    Capability(
        id="risk.paper_execution_guard",
        statement=(
            "Paper execution does have such a layer, and it is not the backtest's. Before "
            "any fill the wallet service refuses a signal on a kill switch, an allowed "
            "symbol list, order quantity and notional caps, a one-R limit, and per-market, "
            "per-correlation-group, and per-direction limits. Those last three see the "
            "candidate trade only: the wallet holds one position at a time and refuses a "
            "second entry, so it never has an earlier trade to add. A strategy whose "
            "backtest passes can still be refused here, and a backtest result never "
            "reflects these refusals."
        ),
        value=True,
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(
            f"{_WALLET_TESTS}::test_risk_guards_reject_before_fill_or_write",
            f"{_WALLET_TESTS}::test_kill_switch_is_one_way_and_blocks_before_sizing",
            f"{_WALLET_TESTS}::test_one_r_tolerance_remains_fail_closed_for_material_overshoot",
            f"{_WALLET_TESTS}::test_a_second_entry_is_refused_while_a_paper_position_is_open",
        ),
    ),
    # ----- deployment ----------------------------------------------------------
    Capability(
        id="deployment.packages",
        statement=(
            "A strategy is found in trading_plugins.strategies and a policy in "
            "trading_plugins.money_management. Those two paths are fixed in code; a "
            "registration row is compared against what was found and is never imported."
        ),
        value=("trading_plugins.strategies", "trading_plugins.money_management"),
        proof=CapabilityProof.STRUCTURE,
        verified_by=(f"{_PLUGIN_TESTS}::test_deployment_scans_exactly_two_packages",),
    ),
    Capability(
        id="plugin.identifier_format",
        statement=(
            "A strategy id and a policy mode are kebab-case: groups of lowercase letters and "
            "digits joined by single hyphens. Discovery, the run configuration, and the "
            "registration tables' check constraints refuse anything else by this same "
            "expression, which core_lib.identifiers owns; a file with another id is a "
            "discovery fault and is not deployed."
        ),
        value=PLUGIN_IDENTIFIER_PATTERN.pattern,
        # Behavior for discovery and the run configuration; the tables' expression is
        # compared as text, never executed here.
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(
            f"{_DISCOVERY_TESTS}::test_an_id_that_is_not_kebab_case_is_a_discovery_fault",
            f"{_IDENTIFIER_TESTS}"
            "::test_the_code_expression_matches_the_ddl_check_character_for_character",
            f"{_RUN_CONFIG_TESTS}::test_strategy_id_is_checked_by_the_shared_plugin_identifier_rule",
        ),
    ),
    Capability(
        id="registry.name_does_not_fix_definition",
        statement=(
            "A registered name says which implementation was adopted, not that it computes "
            "what a strategy document means by that word. An indicator pins the standard "
            "section it was ported from, and every pattern is a port of TA-Lib 0.7.1, whose "
            "definitions differ from the informal ones documents usually give."
        ),
        value=True,
        proof=CapabilityProof.STRUCTURE,
        verified_by=(
            f"{_CORE_TESTS}::test_every_registered_series_names_the_source_of_its_definition",
        ),
    ),
)
"""Every capability, keyed by id."""


def capability(identifier: str) -> Capability:
    """Return one capability, refusing an unknown id by name."""
    try:
        return PLATFORM_CAPABILITIES[identifier]
    except KeyError as error:
        raise KeyError(f"unknown capability: {identifier}") from error
