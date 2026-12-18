# Current Objective

**Goal:** GitHub issue #106 [34]: 백테스트의 1분봉 조회가 DB 잠금 한도(`max_locks_per_transaction` 64)를 넘지 않게 한다.
종료일이 2026년인 실행이 `out of shared memory`로 실패하지 않아야 하고, 결과(Evidence 해시, 골든 값, 기존 시험)는 그대로여야 한다.
브랜치 `fix/issue-106-candle-read-lock-limit`.

**Classification:** money-path (runner와 data feed가 Engine이 읽는 캔들과 시계의 일정을 정한다). 설계 Opus 5.5 xhigh(stage agent),
Codex(`gpt-6.2-sol`) 설계 검토와 코드 리뷰 xhigh, 구현 Opus 5.5 high, QA Haiku 5.5 low, 인수 시험 Opus 5.5 high.

**확인한 사실(이슈 본문, 설계 단계에서 코드로 재확인한다):**
`runner._engine`이 `feed.candles(symbol, timeframe, config.end)`로 시계를 만들 때 하한이 없어 `_CANDLES_SQL`이 저장된 가장 오래된 날부터
읽는다. 하루 단위 chunk 1,982개를 한 조회가 닿으면 잠금이 약 12,700개가 되어 실패한다. 하한이 있어도 긴 구간이면 같은 오류가
난다. 해당 조회는 셋이다: `_CANDLES_SINCE_SQL`, warm-up 부족 시 `limit_history(None)` 재조회, `source_candles`의 `_SOURCE_CANDLES_SQL`.

**바꿀 것:** (1) runner가 시계에 필요한 기간만 읽는다. (2) `BacktestDataFeed`의 `ohlcv_futures` 조회 셋은 구간이 길면 여러 조회로
나누어 읽는다(나누는 크기는 설계가 측정으로 정한다). (3) 결과는 안 바뀐다: 나눈 행은 한 번에 읽은 행과 순서까지 같고, Engine이 읽는
구간 규칙(`config.start - _warmup_span()`, 모자라면 하한 해제)과 `SOURCE_DATA_SNAPSHOT`(`range_start`, `row_count`, `content_hash`)은
그대로다. DB 설정은 바꾸지 않는다.

**Out of scope:** `signal_service/infrastructure/data_feed.py`(같은 문제 가능성만 설계에 적고 고치지 않는다), 실행 화면 버튼 문제,
#69의 작업과 그 브랜치(`feat/round-8-bollinger-breakout`)와 그 워커·#104 워커의 터미널.

**Fixed conditions:** DB 쓰기 없음(저장소 루트 pytest의 시험 fixture만 예외, `runner.run_backtest`·web-api 실행 금지).
`docker` 미사용, DB 설정·컨테이너 변경 없음. `ohlcv_futures` 전체에 `count(*)`·`group by` 금지(종목과 시간 조건이 있는 조회만).
`services/backtest-service/tests`를 `-m integration`·`-m acceptance`로 실행하지 않는다. 설계에 없는 골든 값, Evidence 해시, 기존 시험
결과가 바뀌면 멈추고 `ask`한다. 인수 시험은 파괴마다 다른 `PYTHONPYCACHEPREFIX`를 쓴다. push는 권한 창으로 청하고 PR은
`Closes #106`으로 열되 병합하지 않는다. `ask`에 대한 자동 답("직접 결정하라")은 승인이 아니다.

**Done when (transcript-verifiable, 이슈 전체 90 turn end 상한):**

- 종료일 2026-12-04 실행(BTC/USDT 4시간봉, 2025-01-01~2026-12-04, main의 전략)이 개발 DB를 읽어 `passed`로 끝난다(DB 쓰기 없음).
- 전체 기간을 요구하는 세 조회가 실패하지 않고, 조회 하나의 잠금 최댓값 실측이 설계의 상한 아래다.
- main과 변경 후의 Evidence 해시가 같다(전략 둘 이상, 하나는 `turtle` 자금 관리).
- 나누는 규칙의 단위 시험(겹침 없음, 빠짐없음, 길이 상한, 합친 행 동일)과 runner 시계 조회의 하한 시험이 있다.
- `.venv/bin/python -m pytest services -q`, `pytest scripts/research/tests -q`, ruff check·format, 바뀐 서비스 mypy가 exit 0이다.
- Codex 설계 검토와 코드 리뷰가 Blocking 0이고, 인수 시험에서 일부러 넣은 파괴가 모두 잡히고 되돌려졌으며 그 기록이 `docs/acceptance-issue-106.md`에 있고, PR이 `Closes #106`으로 열려 있다.

## Register with /goal

/goal Issue #106: backtest 1m candle reads stay under the DB lock limit. Design (mermaid UML, pseudo code, test plan), Codex gpt-6.2-sol xhigh design review Blocking 0; implement; BTC/USDT 4h 2025-01-01~2026-12-04 run with a strategy on main ends passed, no DB write; the three full-history reads succeed with measured peak locks per statement under the design bound; Evidence hash equal to main for 2+ strategies incl. turtle; unit tests for the split rule and the runner clock floor; root pytest services -q, pytest scripts/research/tests -q, ruff check and format --check, mypy exit 0; Codex code review Blocking 0; every acceptance mutation caught and reverted, recorded in docs/acceptance-issue-106.md; PR with Closes #106 open, not merged. Stop and ask if an unplanned golden value, Evidence hash or existing test result changes. Hard stop at 90 turn ends for the issue.
