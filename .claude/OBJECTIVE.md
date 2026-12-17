# Current Objective

**Goal:** GitHub issue #69 [09]: run the eighth author-strategy round with input document 08 (`docs/samples_for_strategy_agent/08.Bollinger_Band_Breakout_4h.md`, Bollinger band breakout 50 periods, 1 sigma, 4h). The purpose is not profitability but to confirm that the authoring procedure and tools close from one document to a runnable strategy. Branch `feat/round-8-bollinger-breakout`.

**Classification:** not a platform money-path change by the worker. The strategy is written by a fresh Opus 5.5 agent (effort high) following `author-strategy`; the worker never edits the agent's output. Any platform change that a missing capability requires goes through HARNESS stages 2 to 7 separately, after `ask`.

**Fixed conditions:** Document 08 sections 1 to 5 equal the approved text (sha256 `4f129c9c13ca4ed9ab33e370f49223083bbe88ac3acf859acad7406c4f95598a`). The agent file scope is limited to the strategy module, its tests, two common-policy case tables, registration SQL plus one include line, pinned deployment counts in existing tests, and sections 6 and 7 of document 08. DB writes are limited to: dev `signal_db` registration SQL (after steps 1 to 4 of the brief) and dev `backtest_db` rows from nine runs (symbols BTC, ETH, SOL, XRP USDT perpetual, 4h; periods 2022-01-01..2024-12-31 and 2025-01-01..2026-12-03; capital 10,000; risk 1%; fee 0.05% one way; platform default futures slippage; measured funding; one configuration repeated for determinism). No parameter, symbol, or period changes after seeing results. No `count(*)` or `group by` on `ohlcv_futures`; no integration or acceptance marker runs of backtest-service tests.

**Done when (transcript-verifiable, turn-capped):**

- Document 08 sections 1 to 5 equal the approved text and the agent output has no worker edits.
- `python -m backtest_service.author_check <id>` exits 0 with verdict passed and stage 9 actually run; both case tables have rows; root `pytest services -q`, `pytest scripts/research/tests -q`, `ruff check` and `ruff format --check` on `services scripts/research`, and mypy of changed services exit 0, with the seven existing strategies' tests and Evidence golden values unchanged.
- Approval rows are marked per the user's decision; nine runs and the screen run exist; verify-strategy finished every record-table row; Codex (gpt-6.2-sol, xhigh) returns Blocking count 0.
- Comparison with research trades (`4h-A-50-G1-D1-X3`) and section 5.10 of `docs/fullspec/stage_3_1_acceptance_three_strategies.md` exist; PR opened with `Closes #69`, not merged.
- Hard stop at 140 total turns.

**Decisions (user, 2026-12-17, option A):**

1. Fix the synthetic dry run (`services/backtest-service/backtest_service/diagnostics/synthetic_dry_run.py`) so it runs at the timeframe the strategy declares. The seven existing 1h strategies keep their candle path, random order, settings, results and hashes unchanged (tests confirm; if not, stop and ask). The design decides which timeframe a strategy without 1h runs at (including several declared) and what happens when the synthetic feed cannot produce the declared timeframe; no silent fallback. The design also checks the BASE of 01:00 UTC against the 4h grid, the evaluation window length versus daily series coverage, the added one-minute bar count and run time, and overlap of execution bars with policy daily bars for daily-only strategies.
2. Add three capability entries to `services/core-lib/core_lib/capabilities.py` with tests that run the behavior: protective price anchored at the deciding bar close; funding settled only at UTC 00, 08, 16 boundaries with a fallback value when no measurement exists; closing at the previous close at data end and at data gaps.
3. The three approval rows (stop anchor, stop check on fill bar, funding settlement) are approved for this round. Platform behavior is not changed; whether to change the stop anchor is handled in the existing issue #93.
4. Turn cap is 140 total, including turns already used.

**Platform change classification (worker, stage 1):** `synthetic_dry_run.py` is a diagnostics harness and `capabilities.py` is a descriptive list; neither is under the engine, execution, money-management, or Evidence modules and neither changes which orders are placed in a real run, so the change is classified **not money-path**: design at Opus 5.5 high, Codex design and code review at high. If the design finds that engine, fill, money-management, or Evidence product code must change, stop and ask; reclassify to money-path if the diagnostics change alters any existing strategy's run.

**Order:** (1) commit the agent output unedited, separate from OBJECTIVE; (2) platform change through HARNESS stages 2 to 7 with a new design file under `docs/` (UML and pseudo code), committed apart from the agent output; (3) rerun the author-strategy agent with only the findings (counts as run 1 of at most 2); (4) QA, Codex fidelity review, registration, screen run, verify-strategy, comparison, section 5.10, PR.

**Decisions (user, 2026-12-17, after rerun 2):**

1. Approval rows ROW A (funding boundaries after a stop and at run end) and ROW B (indicator warm-up of 51 bars) are approved for this round. Platform behavior is not changed.
2. The author agent is rerun exactly one last time for the 5 findings in the second fidelity confirmation. If Blocking findings remain afterwards, do not rerun; summarize them for section 5.10 and ask.
3. Add a capability entry, with a behavior test, stating that indicator series are warmed only for the longest warm-up (HARNESS stages 2 to 7; no engine, fill, money-management, or Evidence product code change).
4. The slippage check mismatch is not fixed on this branch: issue #104 and a separate PR handle it. Design documents (backtest_v2_detailed_design.md line 1367, backtest_v2_detailed_design_database.md line 2108) define slippage as (fill minus reference price) times quantity, so it is a mismatch between recording and checking, not only a checker fault. Section 5.10 and agent text point to #104 without asserting the cause is the check. Registration SQL, backtest runs, and verification happen only after #104 is merged into main and merged into this branch.
5. Turn cap stays 140 total.

**Order of segment 1:** (1) capability entry through stages 2 to 7, design as a new section in `docs/design-issue-69-dry-run-declared-timeframe.md`; (2) last author rerun; (3) commit unedited and run QA; (4) Codex xhigh confirmation of the 5 findings only; (5) ask the manager and end the turn with a clean tree.

**Register with /goal:**

```
/goal Finish segment 1 of round 8 (issue #69): capability entry for indicator warm-up length added with a behavior test, design and code reviewed by Codex (Blocking 0); author agent rerun one last time for the 5 findings in codex-fid2.txt only, output committed unedited by worker; author_check exit 0 passed with stage 9 run; root pytest services -q, pytest scripts/research/tests -q, ruff check/format --check on services scripts/research, mypy exit 0; Codex xhigh confirmation of those 5 findings returned and its Blocking count reported; result sent to the manager by ask. No registration SQL, no backtest runs, no push in this segment. Hard stop at 140 total turns for the issue.
```
