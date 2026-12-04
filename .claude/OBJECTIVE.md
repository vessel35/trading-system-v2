# Current Objective

**Goal:** GitHub issue #70 을 닫는다. 정책(Turtle, signal-exit-atr)은 판단 봉의 종가로 청산가를 계산해 손절보다 먼저 닿는 계획을
거부하지만, 체결은 다음 봉의 다른 가격에서 일어난다. `services/backtest-service/backtest_service/engine/engine.py`의 진입 체결 처리
(1297행 부근)는 `fill.price`로 청산가를 다시 계산해 포지션에 저장하면서 손절은 다시 견주지 않는다. 체결가, 반올림, 증거금을 적용한
뒤 청산가와 손절을 다시 견주고, 지킬 수 없는 손절이면 설계가 정한 처리(진입 거부 또는 손절을 청산가 안쪽으로 당김)를 하고
Evidence에 그 사실을 남긴다. issue 예시(5배 롱, 100에서 계획해 손절 85·청산가 80.4로 통과, 110에 체결되면 청산가 88.44)가 회귀
시험으로 재현된다.

**Classification (stage 1): money-path change** (관리자 지정, 코드로 확인). 엔진 진입 체결 뒤 처리와 Evidence 기록이 바뀐다.
단계별 모델·effort: 설계 Opus 5.5 xhigh, Codex(`gpt-6.2-sol`) 설계 검토와 코드 리뷰 xhigh, 구현 Opus 5.5 high(stage agent),
QA Haiku 5.5 low, 인수 시험 Opus 5.5 high, 시작·커밋·PR은 이 세션 Sonnet 5.5. 기계적 changeset 아님. 처리 방식은 설계가 두 안의
영향 비교표와 함께 제안하고, 2단계 뒤 Codex 검토 전에 관리자가 고른다. 고르기 전에는 3단계로 가지 않는다.

**Decision (2026-12-04, human):** 처리 방식은 안 A(진입 거부). 데이터베이스 층 시험 5건을 개발 `backtest_db`에서 실행하는 것을 승인했고, 범위는 그 5건이 남기는 카탈로그 행에 한한다(남은 run 식별자를 기록한다).

**In scope:** 엔진(실행 계층)의 체결 뒤 청산 안전성 검사와 처리, Evidence 기록, 회귀 시험, 설계 문서
(`docs/design-issue-70-post-fill-liquidation-safety.md`, mermaid UML과 pseudo code), 인수 시험 기록
(`docs/acceptance-issue-70.md`). 기존 시험·Evidence 골든 값이 바뀌면 바뀐 것마다 이유를 설계 예상과 대조해 기록한다.
**Out of scope:** 자금관리 정책의 계획 단계 거부 로직, 라이브 경로, 강제청산 수신, 1분 집행 피드, 의존성 변경, 시험 fixture
예외 밖의 개발 DB 쓰기. 설계가 예상하지 않은 결과 변화는 2단계로 돌아간다.

**Done when (transcript-verifiable, turn-capped):**

- issue 예시가 회귀 시험으로 재현되고, 고른 처리가 일어나며, Evidence에 그 사실(필드 이름과 값은 설계가 못박는다)이 기록된다.
  롱과 숏, 같은 값일 때의 경계 시험이 있다.
- 저장소 루트 `.venv/bin/python -m pytest services -q`가 개발 DB(127.0.0.1:55432)를 켠 채 exit 0이고, backtest-service 안
  `../../.venv/bin/mypy`, 루트 `ruff check services`, `ruff format --check services`가 exit 0이다. 웹이 바뀌면 `npm test`와
  `npm run typecheck`도 exit 0이다.
- Codex 설계 검토와 코드 리뷰가 Blocking 0이다.
- 인수 시험에서 새 검사 삭제, 비교 방향 뒤집기, Evidence 기록 제거를 각각 시험이 잡았고 모든 파괴가 되돌려졌다.
- PR이 열려 있고 병합은 하지 않는다.
- Turn budget: ≤ 80 worker turns. 초과하면 중단하고 보고한다.

**Register with /goal:**

```
/goal Close GitHub issue #70: after an entry fill, the engine (services/backtest-service/backtest_service/engine/engine.py) re-checks the stop against the liquidation price recomputed from the actual fill price, applies the chosen handling (reject entry or pull stop inside liquidation) and records it in Evidence; the 5x long example (plan at 100, stop 85; fill at 110 gives liquidation 88.44) is a regression test, with long, short and equal-value boundary tests. DONE iff, in this transcript: repository-root pytest services -q, mypy inside services/backtest-service, ruff check services and ruff format --check services exit 0; Codex design review and code review each return zero Blocking findings; acceptance mutations (delete the check, invert the comparison, drop the Evidence record) are each caught by a test and reverted; every changed existing test or golden value is explained against the design; a PR is open and not merged. Hard stop at 80 turns; report and wait.
```
