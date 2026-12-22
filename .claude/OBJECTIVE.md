# Current Objective

**Goal:** GitHub issue #66 [05]: add a platform capability so a strategy that declares it receives, for each registered series, the values at the deciding bar and up to N earlier confirmed bars (first option in the issue body; the strategy stays stateless). Branch `feat/issue-66-series-history-depth`. Design file `docs/design-issue-66-series-history-depth.md`; acceptance record `docs/acceptance-issue-66.md`.

**Scope (user sees this at approval):**

1. The deliverable is a platform capability: a strategy that declares a depth receives the deciding-bar value and earlier values of a registered series, up to N. The second option (a state store for strategies) is touched only if the design shows the first cannot work; then stop and `ask`.
2. The eight deployed strategies (modules, documents, registration rows) are not changed. Restoring their crossing conditions to the source text changes their results and versions, so it is a different deliverable and is not in this issue. If the user thinks this judgment is wrong, say so at approval.
3. A strategy that does not declare a depth is passed exactly what it gets now: the shape of `indicators` values, the Evidence hashes of existing runs, golden values, and existing test results are unchanged.
4. Document 07's strategy is not built. The issue's closing condition (the two retest rows of the record table may become "no difference") is met by a capability test that expresses document 07's retest rule ("after crossing the band, at least one bar touched that line") inside a depth of N; any part that cannot be expressed is written in the design.

**Classification (worker, stage 1): money-path.** Verified in code: the Engine assembles the `indicators` input passed to `analyze` (`services/backtest-service/backtest_service/engine/engine.py`, `_update_indicators`, `_indicator_values`, `step_close`), and core-lib resolves series declarations (`services/core-lib/core_lib/series_resolution.py`, `series_specs_from_descriptors`; `StrategyBase.series` in `core_lib/strategy/base.py`). What a strategy receives decides which orders it places, and the Evidence indicator records are involved. Therefore: design Opus 5.5 xhigh; Codex (`gpt-6.2-sol`, `~/.codex/config.toml` first line confirmed) design review and code review at xhigh; implementation Opus 5.5 high; QA Haiku 5.5 low; acceptance test Opus 5.5 high. The signal-service path (`signal_service/application/service.py`, `_series_history`) must pass the same values for the same declaration, or reject the declaration; the design decides.

**Fixed conditions:**

- Design settles the ten points in the assignment (declaration shape, value shape, no look-ahead, warm-up, multi-timeframe and multi-value series, Evidence, backtest and signal parity, capability entry and tests, contract and skill wording, API and web schema impact).
- No DB writes (test fixtures and `author_check` stage 9 excepted), no `docker`, no `count(*)` or `group by` on `ohlcv_futures`, no `-m integration` or `-m acceptance` runs of backtest-service tests, no edits to deployed strategy modules or their documents.
- Evidence hash identity before and after is shown for at least two strategies (one with `turtle` money management) via an in-memory `runner._engine(...)` run with a temporary evidence folder, removed afterwards.
- If a golden value, Evidence hash, or existing test result changes outside the design, stop and `ask`.

**Done when (transcript-verifiable):**

- Capability test shows a declared depth N delivers N earlier values without look-ahead, and shows document 07's retest rule expressed within N; `series.history_depth` entry updated with its test.
- Root `pytest services -q`, `pytest scripts/research/tests -q`, `ruff check` and `ruff format --check` on `services scripts/research`, mypy in each changed service, and (if web changes) `npm test` and `npm run typecheck` exit 0; all eight deployed strategies pass `python -m backtest_service.author_check <id>` with stage 9 run.
- Evidence hashes identical before and after for two or more strategies.
- Codex design review and code review each end with Blocking count 0; acceptance record `docs/acceptance-issue-66.md` exists with every mutation caught and reverted.
- PR opened with `Closes #66` (Blocking counts per round in the body), not merged.
- Hard stop at 120 total turn ends for the whole issue.

**Proposed `/goal` line (<=700 chars):** Issue #66 on branch feat/issue-66-series-history-depth: a strategy declaring a series depth N receives N earlier series values without look-ahead, identically in backtest and signal paths; undeclared strategies and existing Evidence hashes unchanged; QA green (pytest, ruff, mypy, author_check for 8 strategies); Codex design and code review Blocking 0; docs/acceptance-issue-66.md written; PR with Closes #66 opened, not merged. Stop at 120 turn ends.
