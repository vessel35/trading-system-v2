---
name: author-strategy
description: Turn a written strategy document into a deployed, registered, runnable strategy in trading-system-v2, or into a report of exactly what blocks it. Use when someone hands over a strategy description, a trading-idea write-up, a video transcript summary, or a research design and asks to implement, backtest, or assess whether it can be built here.
---

# Author a Strategy from a Document

The input is a document a person wrote. The output is either a strategy that runs and
appears on the screen, or a report saying what blocks it and what would unblock it.

**Never invent a value the document did not give, and never work around a capability the
platform does not have.** Both produce a backtest that answers a different question than the
one that was asked, and nothing in the result says so.

## 1. Read these before judging anything

1. `docs/strategy-authoring-contract.md`, completely. It owns the rules a strategy must
   follow and it is the only document that overrides this one.
2. The recorded platform capability list. Query it with the command below, and read the
   statements, not just the values.
3. The `develop-trading-strategies` skill, for the ownership boundary between a strategy, a
   money-management policy, and execution.

These commands are the interface this procedure relies on. They call the facts module
directly, and no long-running server is required.

```console
.venv/bin/python -m trading_plugins.facts capabilities
```

**Query inventory; do not read it out of a list.** What is registered or deployed right now
changes without any platform change, so ask the code:

```console
.venv/bin/python -m trading_plugins.facts series
.venv/bin/python -m trading_plugins.facts deployed strategy
.venv/bin/python -m trading_plugins.facts deployed money_management
.venv/bin/python -m trading_plugins.facts declaration strategy <deployed-strategy-identifier>
.venv/bin/python -m trading_plugins.facts declaration money_management <deployed-money-management-identifier>
```

Use the identifier returned by the matching `deployed` lookup when reading a declaration.
The final two commands use identifiers from the current deployed inventory.

**Do not infer a capability by reading runtime code.** `core_lib/sizing/exposure_limit.py`
offers `single_market`, `correlation_group`, and `single_direction`, which read like
per-market, per-correlation-group, and per-direction limits. They share one body and the
engine calls each with a single element, so nothing is ever aggregated. That is the kind of
mistake the capability list exists to prevent.

## 2. Turn the document into a structure

Write down, from the document alone: direction rule, entry conditions, exit rules, risk
rules, timeframes, symbol scope, and every series it needs. Record where each came from:
the page and the sentence. A sentence that belongs to a study-wide description or to another
page of the same source is not a statement of this strategy's page; mark it as such rather
than presenting it as the page's own claim.

Then write down two more things the document never states but the implementation will carry:

- **Profile values.** `StrategyProfile` has twelve fields (expected win rate, expected payoff,
  tail shape, holding horizon, primary metric, and the rest). Every one of them is a blank the
  author fills. Take what the source's reported results support (a reported win rate and
  profit factor bound the expected win rate and payoff) and say which values were chosen
  without support. Record each in the difference table.
- **Platform-fixed rules.** Read the capability list for every rule that changes what the
  backtest measures: when a decision fills (`run.fill_timing`), from which bar protection is
  checked (`execution.protection_checked_from_bar_after_fill`), what happens when stop and
  target are touched in one bar (`execution.simultaneous_stop_and_target`), how many positions
  a run holds (`run.concurrent_directional_positions`), and how much series history a strategy
  can declare (`series.history_depth`: a series entry may set `history_depth` from 2 up to the
  recorded value and then arrives as a tuple ending at the deciding bar; 1 or nothing gives one
  value, and several entries for the same series on one timeframe use the largest). Record
  each with its capability id under the kind "플랫폼 고정". Where the source fixes the same thing differently, it is not a platform detail
  but a difference of the kind "능력 부재로 강제됨".

Then find the two kinds of hole:

- **Blank values.** Anything marked `TODO`, or a rule stated in words with no number.
- **Contradictions.** A document that says "1:2 reward" in one place and "1:3" in another,
  or that filters on a closing price and enters on a pullback without defining the distance.

## 3. Classify what blocks it

Sort every blocked requirement into exactly one of three kinds, and report all of them, not
just the first.

| Kind | How to tell | What to do |
|---|---|---|
| Blank value | The document has no number, or says `TODO`. | Ask. Do not choose a value yourself, and do not silently take a "typical" one. |
| Missing material | A needed indicator/parameter combination or pattern is not registered, or is registered under a name whose definition differs. | Report what has to be built first. This is platform work, not strategy work. |
| Missing capability | The document needs something `capabilities.py` records as unsupported. | Report it. Do not route around it. |

**A rule that compares a registered series across bars is not a missing capability.** A crossing
of two series, or a break of a band followed by a retest, is expressed by declaring a
`history_depth` of 2 or more on each series it reads. The window length is a blank value unless
the document bounds how many bars the pattern may take; record it under `빈 값을 정함`. A rule is
`능력 부재로 강제됨` when it needs a window the platform does not pass, which is any of four: one
longer than the recorded maximum, one on a paired series (a depth above 1 is refused there), one
on a series of another timeframe that is not shorter than the strategy's own, such as a 4h
series in a 1h run (author_check refuses it as
`series-history-unsupported` because neither the synthetic dry run nor signal generation can
pass that window, although a direct backtest can), or one on a series of a timeframe shorter
than the strategy's own (the declaration fails resolution, so author_check reports it as
`series-unregistered`; `series-history-unsupported` is kept for declarations that resolve). A
depth that lengthens its stream's warm-up
also seeds the other single-symbol
series of that stream, indicators and patterns and a policy's ATR included, from more bars, so
those values can move for this strategy; record that when the strategy also reads them. A paired
series is still seeded from its last matched bar pairs, as many as its registered warm-up, and
does not move. Under the turtle policy, the daily N is computed from the start of the daily candle
list a backtest loads before the run starts, and a `history_depth` can change how many daily
candles before the start that list holds, so do not assume the same N, or the same stop distance
and quantity that follow it, across runs whose declarations differ; the N formula and the rule
that a decision uses only the N of daily candles closed by that decision are unchanged. When the
strategy's signals are to be compared with a backtest, these are the
conditions under which the window is the same: Signal generation's policy below is the policy of
the runtime it builds in manual mode: the manual policy when the strategy supports money
management (signal generation does not start when manual is not among the supported modes or the
strategy declares the TradingSignal decision contract), and no policy when the strategy does
not. Signal generation passes the same tuple as a backtest at a decision when all five of these
hold: (1) the same strategy class and version, params, symbol, run timeframe and registry; (2)
the backtest's selection adds no series on the run's timeframe, meaning its indicator mode is
auto, or explicit with a list that picks there only the strategy's declarations and the series
the backtest's money-management policy requires on the strategy timeframe (indicator mode all
adds every registered indicator there and breaks this), and with that selection the backtest
computes on the run's timeframe the same series that signal generation resolves there, which are
the strategy's declarations and the series its policy requires on the strategy timeframe,
resolved in indicator mode auto, or the strategy's declarations alone when it has no policy; (3)
the backtest's money-management policy requires the same warm-up on the run's timeframe as
signal generation's policy, a side without a policy requiring none, so with (1) and (2) both
seed from the same number of bars; (4) the backtest starts at the open time of the bar the
session decided when it last started or rewarmed, so both seed from the same bars; (5) both
receive the same candles from the first seed bar to the decision, and the decision comes before
the session's next rewarm. A run that breaks any of these can pass different values, as it
already can for the deciding value.

**A constraint the capability list does not record yet is platform work done in the same
changeset.** When the document runs into a rule the platform fixes but `capabilities.py` does not
state, add the entry and the test that proves it in the same changeset as the strategy work, and
cite the new id in the difference table. Leaving it in a design note means the next author hits
the same wall.

**A name in the registry is not a definition.** Read a deployed plugin's `declaration` to find
the registry names it declares, then query each name with `series <name>`. The series lookup
carries the pinned adoption record for an indicator. For a pattern, it says that the
candlestick calculation standard still has to be read. Indicators pin the standard section
they were ported from and every pattern is a port of TA-Lib 0.7.1, whose rules are stricter
and different from the informal ones documents usually give. `pat_hammer` is not "lower wick
at least twice the body"; it is TA-Lib's `CDLHAMMER`. Check the definition against
`docs/references/technical_indicators_calc_spec.md` and
`docs/references/candlestick_pattern_calc_spec.md` before treating a name as a match.

**A candle is not a series, but this is a narrow allowance.** A comparison of raw candle
values - this bar's body against its wicks, the highest high of the last ten bars, the gap
between two closes - is written in the strategy and needs no registration; declare
`min_history` large enough to look that far back. **Never recompute a registered indicator or
pattern inside a strategy.** If the rule is an EMA, an ATR, a Stochastic RSI, or a named
candlestick pattern, declare it and read it, even when the formula looks short enough to
inline. Reimplementing one puts a second definition of the same thing in the repository, and
the two drift without anything failing. When the document's rule resembles a registered
series but is not identical, say so and let the user choose which one is being measured.

**A new money-management policy is usually not a blockage.** Deploying a policy file is the
normal way to express a protection rule the shipped policies cannot. But the engine requires
every policy to declare exactly one volatility input, so a rule that needs no market input at
all - a fixed-percentage stop, for instance - is a missing capability, not a new file.

## 4. Report a partial answer when there is one

If the document sets out an experiment order, say how far it can be taken today.

**Write the difference table before implementing, and get the kinds that need approval
approved.** The table is a required section of the strategy document ("원문 대비 차이 기록표",
contract section 6.6) with four columns: the source rule, the platform expression, the kind of
difference, and the reason. The kind is one of seven: `능력 부재로 강제됨` (a capability entry
makes the source rule inexpressible and another rule stands in; cite the id), `근사함` (a
slightly different rule stands in), `빈 값을 정함` (a number or definition the source never
gave), `값은 원문대로이나 정의는 채움` (the source's value is kept but a calculation basis it
never fixed is chosen, such as the ATR period or reading "touch" as the close), `플랫폼 고정` (a
capability entry decides something the source never mentions; cite the id), `차이 없음`
(kept for rules that carry over, with the expression noted), and `재료 부재` (the rule needs a
series the registry does not have, so it cannot be expressed at all; registering an indicator
is platform work, and standing in a similarly named registered series is not this kind but an
approval-required `근사함`). The first two kinds change what the backtest measures, so a person
approves them before implementation; the other kinds proceed with the reason recorded. When
nothing can be built faithfully, the report still states the approval-required approximation
as a distinct scope with its own rows (section 4 asks for the partial answer), and none of it
is implemented until a person approves those rows. A step that is feasible "except that fills
land on the next bar" is a
row of the table, not a footnote: silent substitution produces a number that answers a question
nobody asked. Copy the finished table into the strategy module's docstring, so the code carries
its own differences. When told not to ask, proceed with the approval kinds too, write "승인
대기(지시에 따라 진행)" in those rows, and lead the report with them.

## 5. Ask once

When answers are needed, gather them: what has been settled, what is still unbuilt, and every
question, in one message. Finish everything that does not depend on an answer first.

## 6. Implement

Only with no blockages left, or with the deviations approved.

- Place the strategy in `services/trading-plugins/trading_plugins/strategies/`, and any new
  policy in `.../money_management/`. Declare `STRATEGY_ID` on the class itself. Start from the
  scaffold: write the declaration (id, class name, series, timeframes, `min_history`, policies,
  the four capabilities, parameters, the twelve profile values, display name and description)
  as one JSON file and run `.venv/bin/python -m trading_plugins.scaffold <input.json>`. It
  writes the strategy module (declaration filled, `analyze` reading every declared series
  through the `StrategyBase` helpers and holding at the marked place), the test module, the
  registration SQL, and the `\ir` line; what is left to write is the decision and its tests.
  Put a `history_depth` of 2 or more into the series entry of the scaffold input when the rule
  needs earlier values. The generated `analyze` reads that series with
  `self.series_history(...)`, which returns the whole tuple; `self.series(...)` still returns
  the deciding value. The generated test gives that series a placeholder tuple of its length and
  as many candles; replace the placeholders with real values. A series whose largest
  `history_depth` is 1, written or left out, is generated with one value, as before.
- **Declare no more than the document states.** `supported_timeframes` holds the timeframes
  the document tested, symbol and market scope follow the document, and a parameter exists
  only where the document names a value. Advertising a timeframe or a market the document
  never mentions is a second strategy nobody asked for.
- **Put the document's protection values into `default_settings`.** When the document fixes a
  policy setting - a stop multiple, a reward-to-risk ratio, a leverage - declare it in
  `MoneyManagementSupport.default_settings` under the supported mode, so a run submitted
  without settings and the screen's prefilled values reproduce the document instead of the
  policy's own defaults. The run's Evidence records what the strategy declared.
- Keep entry and exit decisions in the strategy. Protection prices, quantity, and leverage
  belong to the policy; rounding, margin, and liquidation belong to execution.
- Put the code, the registration SQL, and the tests in one changeset. The contract's section
  9 lists the tests. **Saying the implementation is done takes three things.** First,
  `.venv/bin/python -m backtest_service.author_check <id>` exits 0 and its stage 9 is not
  skipped (it runs the nine pre-deployment stages: discovery, declaration, money-management
  composition for every declared mode, parameters, registration precheck, the Engine on the
  synthetic path, static QA, the unit tests that import the class, and the disposable-database
  integration tests). Second, the `verify-strategy` procedure has confirmed every row of the
  difference table against the source. Third, a person reads the checklist items no program
  sees: that the strategy owns only the decision edge, that it reads no future value, and that
  each direction has its own entry and exit evidence. Stages 1 to 5 alone are also reachable
  as the `author_check` MCP tool and as `python -m trading_plugins.author_check <id>`.
- **Add the strategy's rows to the two common-check case tables**, in the same changeset:
  `_CASES` in `services/trading-plugins/tests/test_strategy_contract_suite.py` (a deterministic
  entry and exit scenario per direction, with the series values the document's rule needs) and
  `_ENGINE_CASES` in `services/backtest-service/tests/test_strategy_contract_engine_layer.py`
  (the representative parameters). Then run the repository-root `pytest`. A strategy without
  its rows fails the first test of each suite, and that failure is yours to resolve, not a
  platform defect to report.
  In the `_CASES` row of `test_strategy_contract_suite.py`, the value of each series key follows
  its effective depth: the largest `history_depth` among the declarations of that key, where a
  declaration that leaves `history_depth` out counts as 1 and a declaration that writes
  `timeframe` `"strategy"` names the same key as one that leaves `timeframe` out. A key whose
  effective depth is 2 or more supplies one tuple of that many values ending at the deciding
  bar. A key whose effective depth is 1 supplies one value, not a tuple, even when a declaration
  writes `history_depth: 1`. Declaring the same series with 3 and 5 therefore needs one tuple of
  5 values. A key that a supported policy also requires on the strategy timeframe (the ATR of
  `manual`, for one) keeps the row's value under every policy mode, as a run passes that series
  to the strategy in the shape of its effective depth; the suite adds a policy's placeholder
  value only for a key the strategy does not declare. The suite checks both shapes, on the row
  and on the input each `analyze` call receives after the policy's keys are added.
- Restart the services. A changed file that is already imported keeps its old body.

## 7. Finish at the screen

A strategy that only runs from code is not done. Select it in the interface, run it, and read
its result there. If a parameter needs a screen change, ask whether to fix the value inside
the strategy or widen the screen, and raise the screen work separately.

**Restarting a service and driving the screen need authority you may not have.** Both touch
running processes outside the repository, so ask before doing either, and if you cannot,
report the strategy as unfinished with the step that is left rather than as done.

Then hand the result to `verify-strategy`. Performance never substitutes for verification.
