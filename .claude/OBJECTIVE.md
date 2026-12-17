# Current Objective

**Goal:** GitHub issue #104 [33]: 체결에 기록하는 슬리피지와 `cost_once` 무결성 검사가 다시 구하는 슬리피지의 계산 방식을 맞춘다.
수량이 큰 체결이 있는 정상 실행이 `passed`가 되어야 하고, 실제로 틀린 슬리피지는 계속 잡혀야 한다. 브랜치
`fix/issue-104-slippage-record-and-audit`.

**Classification:** money-path (체결 기록 또는 Evidence 검사를 바꾼다). 설계 Opus 5.5 xhigh(stage agent), Codex(`gpt-6.2-sol`) 설계
검토와 코드 리뷰 xhigh, 구현 Opus 5.5 high, QA Haiku 5.5 low, 인수 시험 Opus 5.5 high.

**확인한 사실(2026-12-17, 코드에서 재확인):** `core_lib/costs/slippage.py`의 `apply`는 `거래 금액 × 비율`을 소수 8자리로 반올림하고,
`core_lib/execution/matcher.py`의 `_execution_price`는 `기준가 + 슬리피지 ÷ 수량`을 소수 8자리로 반올림해 체결가를 만든다.
`backtest_service/adapters/evidence_sink.py`의 `_slippage_failures`는 그 체결가에서 `|체결가 − 기준가| × 수량`을 구해 1단위
(0.00000001) 넘게 다르면 실패로 센다. 두 설계서(`backtest_v2_detailed_design.md`의 `Fill.reference_price`,
`backtest_v2_detailed_design_database.md`의 `cost_once`)의 정의는 체결가 기준이고 허용 오차는 적혀 있지 않다.

**방식:** 구간 1에서 (1) 기록을 정의에 맞추는 안과 (2) 허용 오차를 수량에 맞추는 안을 실험으로 비교하고, 사용자가 고른다.
`ask`에 대한 자동 답("직접 결정하라")은 선택도 승인도 아니다.

**Decisions (user, 2026-12-17, 구간 2):**

1. 방식 1. `Fill.slippage = quantize_amount(abs(price - reference_price) * quantity)`, `_slippage_failures`의 허용치는 0(정확히 일치).
   `EVIDENCE_SCHEMA_VERSION`을 1.13.0으로 올리고 새 판의 고정 해시 네 개를 더한다(계획된 변경). paper 지갑의 슬리피지 기록이 같은
   식으로 바뀌는 것은 사용자에게 알렸다. 그 밖의 골든 값이나 기존 시험 결과가 바뀌면 멈추고 보고한다.
2. 지원 대상에서 빼는 종목을 두 설계서에 적는다(한 곳에 전체, 다른 곳은 참조 가능). (a) 실행 구간 1분봉 저가의 최솟값이 0.001 USDT
   이하인 종목, (b) 체결 하나의 수량이 67,108,864개(2^26)를 넘는 실행. 근거를 함께 적고, 프로그램이 자동으로 막지 않는다고 적는다.
   코드 장치와 새 이슈는 만들지 않는다.

push는 코드 리뷰와 인수 시험 뒤 push 승인 요청 단계에서 멈춘다.

**Fixed conditions:** 설계에 없는 골든 값이나 기존 시험 결과가 바뀌면 멈추고 `ask`한다. 기존 시험
`test_integrity_audit_is_fail_closed_for_grid_indicator_source_and_slippage`는 약하게 바꾸지 않는다. DB 쓰기는 없다(저장소 루트
pytest의 시험 fixture만 예외). `ohlcv_futures`에 `count(*)`·`group by`를 쓰지 않고, backtest-service 시험을 `-m integration`이나
`-m acceptance`로 실행하지 않는다. `feat/round-8-bollinger-breakout`과 그 워커의 터미널은 건드리지 않는다.

**Out of scope:** 손절 기준점(#93), 호가 단위 반올림, #69의 작업.

**Done when (transcript-verifiable, turn-capped, 이슈 전체 100 turn):**

- 구간 1: `docs/design-issue-104-slippage-record-and-audit.md`가 mermaid UML과 pseudo code로 두 방식을 같은 기준으로 실측 비교하고,
  추천과 함께 `ask`가 보내졌으며, 실험용 제품 코드 변경은 모두 되돌려졌고 설계 문서가 커밋되어 작업 트리가 깨끗하다.
- 구간 2: 고른 방식으로 설계와 시험 계획 표가 확정되고 Codex 설계 검토가 Blocking 0이다. 실제 Engine으로 SOL·XRP·BTC·ETH 가격대의
  손절·익절 실행이 `passed`이고, 새 규칙 경계 안팎의 시험이 있다. 두 설계서에 규칙이 적혀 있다. 루트 `pytest services -q`,
  `pytest scripts/research/tests -q`, `ruff check`·`ruff format --check`(`services scripts/research`), 바뀐 서비스의 mypy가 exit 0이다.
  Codex 코드 리뷰가 Blocking 0이고, `docs/acceptance-issue-104.md`의 모든 파괴가 잡히고 되돌려졌다. `Closes #104` PR이 열려 있고
  병합하지 않는다.

**Register with /goal (구간 1):**

```
/goal Segment 1 of issue #104: write docs/design-issue-104-slippage-record-and-audit.md (mermaid UML, pseudo code) comparing record-to-definition vs quantity-scaled tolerance on the same criteria, measured by scratch experiments, all product-code edits reverted, design doc committed, tree clean apart from .env.bak-m4pro; send a recommendation and plain-language table to the coordinator with orca orchestration ask and end the turn. An automatic "decide yourself" reply is not a choice. No implementation, DB write or push. Hard stop at 100 turns for the whole issue.
```

**Register with /goal (구간 2):**

```
/goal Segment 2 of issue #104, the user's chosen method: design with test plan, Codex gpt-6.2-sol xhigh design review Blocking 0; implement; real-Engine SOL/XRP/BTC/ETH stop and take-profit runs passed, inside/outside-bound tests; both fullspec docs updated; root pytest services -q, pytest scripts/research/tests -q, ruff check/format --check on services scripts/research, mypy exit 0; Codex code review Blocking 0; acceptance mutations caught and reverted; PR with Closes #104 open, not merged. No DB write. Stop and ask if an unplanned golden value or existing result changes. Hard stop at 100 turns for the issue.
```
