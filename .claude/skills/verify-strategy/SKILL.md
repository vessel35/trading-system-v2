---
name: verify-strategy
description: Independently check that an implemented strategy computes what its source document says, by recomputing series, hand-checking decisions, and reconciling Evidence. Use before adopting a strategy, after a backtest has run, or whenever a result needs to be trusted rather than admired.
---

# Verify a Strategy's Calculations

This is a read-only pass. **Do not edit the implementation.** What you find goes back to
`author-strategy` as work, and the verification is redone afterwards.

**Recompute from the document and the contract, never from the implementation.** Reading the
strategy's code and confirming it does what it does proves nothing: the misreading that put a
wrong rule into the code will put the same wrong rule into the check. Take the rule from the
source document, take the definitions from the calculation standards, and derive the expected
number yourself.

**Know the limit of this pass when one session does both jobs.** Deriving values independently
narrows the shared-misreading problem but does not remove it. The independent gate is the
cross-model code review; this procedure does not replace it. Say so in the report rather than
implying more assurance than the pass gives.

## What to check

### 1. The series the strategy consumed

For a handful of bars, recompute each declared series from the candles and the standard that
owns it - `docs/references/technical_indicators_calc_spec.md` for indicators,
`docs/references/candlestick_pattern_calc_spec.md` for patterns - and compare against
`INDICATOR_SNAPSHOT` in the run's Evidence. Check the execution key too: a key carries the
timeframe it was computed on, so `ema:period=200@4h` and `ema:period=200@15m` are different
series and a strategy reading the wrong one still runs.

For a series that passes a window, also check the window at a few decisions. Take its length D
from the run's Evidence, not from the strategy's declarations: the series' entry in
`BACKTEST_RUN_LOCAL.resolved_indicators_json` records the effective `history_depth` the run used,
which is the largest of every declaration of that series on that timeframe, the money-management
policy's included, and an entry without `history_depth` passes one value. The window is the
values of the last D distinct `candle_close_time` rows of that key at or before the decision, counting the rows marked `is_warmup`, with each `null` output read as an
undefined value. Before comparing such a window with signal generation's output, check the
conditions under which the two are the same: Signal generation's policy below is the policy of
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
already can for the deciding value. In Evidence, check (2) against the run-timeframe entries of
`resolved_indicators_json`, leaving out the entries the Engine appends at the end of that list
for the money-management policy's requirements on `1d` (one per such requirement, today only
turtle's `TURTLE_N`), because on a daily run their timeframe is the run's as well. That
comparison is a necessary test: entries that differ from what signal generation resolves show
(2) broken, but a match does not by itself show (2) holds, because the backtest's
money-management policy and signal generation's policy can bring different series to the run's
timeframe, so a series an explicit list adds can coincide with one signal generation's policy
brings (an explicit `ATR` with period 14 on a daily turtle run, for one). (2) holds when the
entries match and the run's `indicator_mode` is auto, or it is explicit and the remaining
entries are only the strategy's declarations on the run's timeframe and the series that the
policy recorded under `_money_management` in `params_json` requires on the strategy timeframe.
Check the warm-up that (1) to (3) fix against `warmup_candles`, and (4) against `period_start`.
A run that breaks a condition can pass different values, so a difference there is not by itself
a finding against the strategy.

### 2. Representative decisions

Take one entry and one exit and work them by hand from the document's rule. Confirm the bar
that triggered, the direction, and that a bar the rule excludes did not trigger. A strategy
that enters on every bar its filter allows is easy to confuse with one whose filter never
binds; find a bar where the filter should have blocked an entry and confirm it did.

### 3. Evidence arithmetic

Reconcile, per trade: entry and exit price against the fill records, fees, slippage, funding
settlements, the protection prices the policy produced, and the realized profit. Then check
the run total against the equity curve's last value. A trade that closed on a stop should
show that stop as its exit reference, not a price the rule never named. Under the turtle policy,
the daily N is computed from the start of the daily candle list a backtest loads before the run
starts, and a `history_depth` can change how many daily candles before the start that list holds,
so do not assume the same N, or the same stop distance and quantity that follow it, across runs
whose declarations differ; the N formula and the rule that a decision uses only the N of daily
candles closed by that decision are unchanged.

### 4. Timing integrity

Confirm the decision timestamp is not later than the deciding bar's close - the engine refuses
a later one, and an earlier one is allowed - that the fill is on the following bar, and that
no value used at a decision was finalized after it, especially for a series on a higher
timeframe, where only the last fully closed higher bar may be used. Run the same configuration
twice and confirm the run hash and results are identical.

### 5. Declaration against reality

Confirm that what the class declares, what the registration row says, and what actually ran
agree: the series list, warm-up, supported timeframes, the policy that was attached, and the
policy version recorded in Evidence. Confirm the strategy read every series it declared and
declared every series it read.

### 6. The difference table, row by row

Take the strategy document's "원문 대비 차이 기록표" (contract section 6.6) and, for every row,
confirm that the implementation does what the platform-expression column says, with a check
that fits the kind of difference:

- `능력 부재로 강제됨` and `근사함`: show the stand-in rule at work where it differs from the
  source. A cross read as a state must show the re-entries the cross rule would not have made
  (count the entries that followed a stop-out without a new flip); a zero-line condition read on
  the deciding bar must show a bar where the previous-bar reading would have differed, or say
  that none occurred. Confirm the row was approved, or is marked "승인 대기".
- `빈 값을 정함` and `값은 원문대로이나 정의는 채움`: confirm the chosen value or definition is
  the one the code and the Evidence actually used (the period in the series key, the price the
  rule compares, the settings recorded under `money_management_json`).
- `플랫폼 고정`: confirm the capability id exists in `facts capabilities` and that the Evidence
  shows that behavior (the fill on the next bar, protection checked from the bar after the
  fill).
- `차이 없음`: confirm the rule carried over in the representative decisions of check 2.
- `재료 부재`: confirm with `facts series` that no registered series computes what the row
  names, by definition and not by name alone, and that the implementation reads no stand-in
  series for it; a stand-in needs its own `근사함` row with approval. When the strategy was not
  built, confirm the row quotes the source quantity and that every capability id it cites is in
  `facts capabilities`.

A row the table lacks for a difference you found is a failure of the table, and a row whose
check cannot be run is reported as not run, never as passed. Confirm the same table is in the
strategy module's docstring.

## Reporting

State each check as passed or failed with the numbers that show it, and list the difference
table's rows with each row's verdict. A failed check blocks adoption regardless of the
strategy's performance. If a check could not be run, say which and why; do not report it as
passed.
