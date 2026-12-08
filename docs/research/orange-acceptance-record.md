# Orange approximation research: acceptance test record (issue #64, stage 7)

- Branch: `research/issue-64-orange-approximation`
- Snapshot under test: commit `51a5229` ("[DOCS] 오렌지 근사안 비교 연구 보고서를 쓴다 (#64)")
- Baseline of `git status --porcelain --untracked-files=all` before the test: `?? .env.bak-m4pro`
- Test command for every run: `cd scripts/research && ../../.venv/bin/python -m pytest tests -q -x`
- Baseline suite result: `62 passed`

## Method

Each mutation was applied with an exact text edit to one file under `scripts/research/orange/`,
the suite was run once, and the first failing test was recorded (the `-x` flag stops at the first
failure, so a mutation may also be caught by later tests that are not listed). The original text
was then restored with an exact text edit, and the suite was run again and returned `62 passed`
before the next mutation was applied. No `git checkout`, `git reset` or `git stash` was used. The
study command (`python -m orange`) was never run, and no database, cache under `var/`, or
out-of-sample result file was read or touched.

"Valid" means the mutation changes behaviour on inputs the study can reach, so a passing suite
means a test is missing. "Invalid" means the mutation is equivalent, or still rejects the same
inputs, on every input the study can reach.

## Results

Line numbers refer to the files at commit `51a5229`.

| # | Mutation | File and line | Caught by | Result | Valid or invalid | Reverted |
|---|---|---|---|---|---|---|
| 1 | D1 emits the signal for decision bar k at bar k-1 (`out[k - 1]`) | `orange/signals.py` lines 84 and 86 | `test_orange_core.py::test_d1_breakout_and_equality_not_breakout` | caught | valid | yes |
| 1b | D2 emits the confirmed signal one bar early (`out[k - 1] = side`) | `orange/signals.py` line 109 | `test_orange_core.py::test_d2_requires_close_above_band_and_touch_high` | caught | valid | yes |
| 2a | `CostParams.from_platform` returns zero fee and zero slippage | `orange/config.py` lines 114 to 119 | `test_orange_config.py::test_costs_come_from_the_platform_cost_model` | caught | valid | yes |
| 2b | The simulator ignores fees and slippage (`fee_pu` and `slip_pu` multiplied by zero) | `orange/simulator.py` lines 191 and 192 | `test_orange_core.py::test_simulator_stop_first_and_cost` | caught | valid | yes |
| 3 | Same-bar target priority: the stop branch runs only when the target was not touched | `orange/simulator.py` line 218 | `test_orange_core.py::test_simulator_stop_first_and_cost` | caught | valid | yes |
| 4a | Sample boundary: `IS_END_MS` moved one day later | `orange/config.py` line 14 | `test_orange_config.py::test_windows_follow_the_assignment` | caught | valid | yes |
| 4b | Sample boundary: the in-sample window in `WINDOWS` starts one day later | `orange/config.py` line 31 | `test_orange_config.py::test_windows_follow_the_assignment` | caught | valid | yes |
| 5 | D1 long breakout counts equality (`>=` instead of `>`) | `orange/signals.py` line 59 | `test_orange_core.py::test_d1_breakout_and_equality_not_breakout` | caught | valid | yes |
| 6 | D2 long confirmation ignores the touch high (`b.close > max(t)` removed) | `orange/signals.py` line 74 | `test_orange_core.py::test_d2_requires_close_above_band_and_touch_high` | caught | valid | yes |
| 7a | A bar that opens through the stop fills at the stop level instead of the worse open (`ref = sl`) | `orange/simulator.py` line 220 | none (62 passed) | not caught | valid; **missing test** | yes |
| 7b | The gap flag is forced off, so the gap slippage multiplier is never applied | `orange/simulator.py` line 221 | none (62 passed) | not caught | valid; **missing test** | yes |
| 8 | Funding sign flipped (`c = -s * rate * price`) | `orange/simulator.py` line 134 | none (62 passed) | not caught | valid; **missing test** | yes |
| 9 | Funding events before entry included (search starts at index 0) | `orange/simulator.py` line 131 | none (62 passed) | not caught | valid; **missing test** | yes |
| 10 | `leverage_walk` drops the exits-before-entries rank (every exit ranked 2) | `orange/metrics.py` line 179 | `test_orange_account.py::test_acc5_exits_before_entries` | caught | valid | yes |
| 11 | `leverage_walk` keeps a running sum instead of `math.fsum` over open multiples | `orange/metrics.py` lines 183 to 191 | `test_orange_account.py::test_acc6_sum_is_recomputed_not_accumulated` | caught | valid | yes |
| 12 | `account_returns` drops the 0.01 risk factor | `orange/metrics.py` line 152 | `test_orange_account.py::test_acc1_daily_return_scaling` | caught | valid | yes |
| 13a | Sharpe special case for a constant daily series removed | `orange/metrics.py` lines 133 and 134 | `test_orange_strong.py::test_constant_daily_returns_give_zero_sharpe` | caught | valid | yes |
| 13b | Sharpe `sd == 0` guard removed (the constant-series check kept) | `orange/metrics.py` line 137 | none (62 passed) | not caught | **invalid** (equivalent on reachable inputs; see note) | yes |
| 14 | Tie margin changed from 0.05 to 0.06 | `orange/config.py` line 48 | none (62 passed) | not caught | valid; **missing test** | yes |
| 15 | `selection.choose` prefers the complex level on ties (`reversed(pref)`) | `orange/selection.py` line 32 | `test_orange_strong.py::test_tie_prefers_the_simpler_level` | caught | valid | yes |
| 16 | `oos_gate.already_opened` ignores git history | `orange/oos_gate.py` line 99 | `test_orange_gate.py::test_committed_then_deleted_record_still_counts` | caught | valid | yes |
| 17 | `oos_gate._complete` accepts a missing verdict (returns instead of raising) | `orange/oos_gate.py` lines 239 and 240 | `test_orange_gate.py::test_rerun_paths` | caught | valid | yes |
| 18 | `CacheReader` constructor opens the out-of-sample cache without the token | `orange/cache_read.py` line 20 | `test_orange_cache.py::test_oos_cache_has_no_public_constructor` | caught | valid | yes |
| 19a | `bars.aggregate` per-row timestamp check removed (row-count check kept) | `orange/bars.py` lines 66 to 68 | none (62 passed) | not caught | valid; **missing test** | yes |
| 19b | `bars.aggregate` row-count check removed (per-row check kept) | `orange/bars.py` lines 64 and 65 | none (62 passed) | not caught | **invalid** (gap still rejected; see note) | yes |
| 19c | `bars.aggregate` accepts a gap (both checks removed, `strict=False`) | `orange/bars.py` lines 64 to 68 | `test_orange_core.py::test_aggregate_rejects_gaps_and_misaligned_start` | caught | valid | yes |
| 20 | D1 short breakout counts equality (`<=` instead of `<`) | `orange/signals.py` line 60 | none (62 passed) | not caught | valid; **missing test** | yes |
| 21 | Tie boundary inclusive (`<=` instead of `<`), so a difference of exactly 0.05 is a tie | `orange/selection.py` line 31 | none (62 passed) | not caught | valid; **missing test** | yes |
| 22 | The simulator reads the next bar's signal (`signals[j + 1]`), so entry fills at the open of the signal bar | `orange/simulator.py` lines 370 to 374 | none (62 passed) | not caught | valid; **missing test** | yes |

All four mandatory mutations (signal one bar early, zero cost, same-bar target priority, sample
boundary shift) were caught, each in every variant tried. The table has 29 rows: 18 were caught
by a test and 11 passed. Of the 11 that passed, 9 are valid mutations with a missing test (six
kinds of missing test: gap through the stop, funding, tie margin, aggregate grid check, short
breakout equality, entry on the signal bar) and 2 are invalid.

## Notes on the mutations that passed

**7a and 7b, gap through the stop.** Every synthetic bar in the tests opens at the previous
close, so no fixture has a bar that opens beyond the stop. The gap branch (fill at the worse open,
`gap_filled`, the gap slippage multiplier) is never executed. Suggested test: a long position with
the stop at 96 and a following bar with open 94 and low 93. Assert `exit_ref == 94.0`,
`gap_filled` is true, `exit_kind is Kind.OPEN_FILL`, and that `slippage_per_unit` equals
`0.0005 * 100 + 0.0001 * 2.0 * 94`.

**8 and 9, funding.** Every call to `simulate` in the tests passes an empty funding list, and no
test calls `included_funding`. Neither the sign of the funding charge nor the rule that only
events after entry count is checked. Suggested test: call `included_funding` directly with a long
position, a positive rate, one event before the entry time and one between entry and exit. Assert
that only the second event is returned and that its charge is positive (a long pays a positive
rate). Repeat for a short and assert a negative charge. A second case should cover the
`INTRABAR` rule: an event inside the exit bar is kept only when its charge is positive.

**13b, Sharpe `sd == 0` guard (invalid mutation).** The constant-series check above it returns
0.0 whenever all daily sums are equal. After that check at least one daily sum differs, so
`sd` can be exactly zero only when every squared deviation underflows, which needs daily sums of
about 1e-200. Daily R sums are never that small and non-zero, so the guard is defensive and the
mutation is equivalent on every input the study can reach. No test is required. A test with sums
such as `[0.0] * 1095 + [1e-200]` would exercise the guard if a test is wanted anyway.

**14 and 21, tie margin and tie boundary.** `test_tie_prefers_the_simpler_level` uses differences
of 0.03 and 0.10, which fall on the same side of 0.05 and 0.06, and
`test_enumeration_and_tie_rule` checks `q(0.30) - q(0.25) == Decimal("0.05")` without passing that
case through `choose`. Suggested test: `choose({"4h": 0.25, "1h": 0.30}, ("4h", "1h"))` must pick
`"1h"` (exactly 0.05 is not a tie), `choose({"4h": 0.255, "1h": 0.30}, ...)` must pick `"4h"`
(0.045 is a tie), and `choose({"4h": 0.245, "1h": 0.30}, ...)` must pick `"1h"` (0.055 is not a
tie, which catches a margin of 0.06). Add `assert TIE_MARGIN == Decimal("0.05")` to
`test_orange_config.py`.

**19a, aggregate with a missing minute and an extra row.** The only gap test removes one row,
which the row-count check alone rejects. A missing minute together with a duplicated timestamp
keeps the count equal and passes when the per-row check is removed. Suggested test: 30 rows where
row 5 repeats the timestamp of row 4 (so minute 5 is missing) must raise
`MinuteContiguityError`.

**19b, aggregate without the row-count check (invalid mutation).** The per-row loop still raises
`MinuteContiguityError` at the first wrong timestamp, and `zip(..., strict=True)` raises
`ValueError` when only the length differs. Every gap is still rejected; only the exception class
changes for a list that is too short or too long but otherwise in order. The mutation is invalid
as a test of "accepting a gap". If the exception class matters to callers, a test that passes the
first 29 of 30 rows and expects `MinuteContiguityError` would pin it.

**20, short breakout equality.** `test_d1_breakout_and_equality_not_breakout` checks equality only
on the long side. Suggested test: the mirror case with the previous close at or above L1 (90) and
the current close exactly 90 must give signal 0, and a close of 89 must give -1 (with trend and
gauge set to purple).

**22, entry on the signal bar.** In `test_simulator_stop_first_and_cost` the signal bar and the
following bar both open at 100 and the same stop is hit, so entering one bar early gives the same
trade, and no test asserts the entry time. The causality tests compare truncated and full runs,
which a uniform shift does not change. Suggested test: in the existing simulator test, assert
`t.entry_ms == 2 * TF` and `t.signal_open_ms == TF` (entry at the open of the bar after the
signal bar), and give bar 1 a different open from bar 2 so the entry price also differs.

## Final state

Final `git status --porcelain --untracked-files=all`, taken after the last revert and after this
record was written. It matches the baseline except for this record:

```
?? .env.bak-m4pro
?? docs/research/orange-acceptance-record.md
```

`git diff --stat HEAD` after the last revert was empty.

Final pytest line:

```
62 passed in 9.07s
```

## 후속 조치: 빠진 시험 보강 (작업자, 4단계로 복귀)

인수 시험이 찾은 빠진 시험 여섯 가지를 `scripts/research/tests/test_orange_acceptance_gaps.py`에 시험 7개로 더했다(제품 코드와 `orange/*.py`는 바꾸지 않았다). 시험은 69개가 통과한다.

| 빠졌던 것 | 더한 시험 |
|---|---|
| 신호 봉에서 진입(미래 참조) | `test_entry_is_the_next_bar_open_not_the_signal_bar` |
| 갭으로 손절선을 넘음 | `test_gap_through_the_stop_fills_at_the_open_with_doubled_slippage` |
| funding 부호와 포함 경계 | `test_funding_sign_and_boundaries`, `test_funding_enters_the_trade_cost` |
| 동률 경계 0.05 | `test_tie_boundary_is_exactly_the_margin` |
| 격자가 어긋난 분 자료(행 수는 맞음) | `test_aggregate_rejects_a_missing_minute_next_to_a_duplicate` |
| 숏 돌파의 같음 | `test_short_breakout_needs_a_close_strictly_below_the_band` |

보강 뒤 세 가지(funding 부호 반전, 동률 경계 0.06, 숏 돌파 등호)를 다시 파괴해 새 시험이 각각 실패함을 확인하고 되돌렸다(`git status`에 `orange/*.py` 변경 없음).

보강 뒤 Codex가 기록된 파괴 9개를 다시 적용해 새 시험이 모두 실패함을 확인했다(Codex 확인 출력 `codex_code4.txt`, 스크래치 디렉터리).
