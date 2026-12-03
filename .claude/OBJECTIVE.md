# Current Objective

**Goal:** GitHub issue #88 을 닫는다. `services/backtest-service/backtest_service/config/run_config.py`의
`_accept_config_model` 안 어댑터 비교 거부 두 분기(202행 `does not point to its own schema arm`,
206행 `changed while adding another policy`)를 각각 지나는 시험을 `services/backtest-service/tests/test_run_config.py`에
더한다. 분기 로직은 바꾸지 않고, 시험을 위해 제품 코드에 훅이나 매개변수를 더하지도 않는다. 이름 충돌 검사(189행)가 정상 입력을
먼저 걸러 내므로, 두 분기에 닿는 입력(`_money_management_adapter`를 monkeypatch한 가짜 어댑터)을 만드는 방식이 설계 결정이다.

**Classification (stage 1): not a money-path change.** 시험 파일만 바뀌고 제품 코드, 주문, 체결, 사이징, 가격, 비용, Evidence
어느 것도 바뀌지 않는다. 대상이 자금관리 설정의 받아들이기 단계이지만 그 동작은 그대로다. 기계적 changeset 표시는 없으므로
설계는 Opus 5.5 effort high, 구현은 이 세션 Sonnet 5.5 effort high, QA는 Haiku 5.5 effort low, 인수 시험은 Opus 5.5 effort high,
Codex(`gpt-6.2-sol`) 설계 검토와 코드 리뷰는 effort high이다. 제품 코드 변경이 필요하다고 판명되면 멈추고 관리자에게 묻는다.
money-path로 판명되면 재분류한다.

**In scope:** 짧은 설계 문서(`docs/design-issue-88-accept-config-branch-tests.md`, mermaid UML과 pseudo code),
`test_run_config.py`의 시험 추가, 인수 시험 기록(`docs/acceptance-issue-88.md`).
**Out of scope:** `run_config.py`를 비롯한 제품 코드 변경, 다른 시험 파일, 의존성 변경, 시험 fixture 예외 밖의 개발 DB 쓰기.

**Done when (transcript-verifiable, turn-capped):**

- 202행과 206행의 `raise` 각각을 지나는 시험이 있고, 각 시험이 예외 형식(`ValueError`)과 메시지를 확인한다.
- 저장소 루트 `.venv/bin/python -m pytest services -q`가 개발 DB(127.0.0.1:55432)를 켠 채 exit 0이다(fixture 예외는 상시 허용).
- backtest-service 디렉터리 안 `../../.venv/bin/mypy`, 저장소 루트 `ruff check services`, `ruff format --check services`가 exit 0이다.
- Codex 설계 검토와 코드 리뷰가 Blocking 0이다.
- 인수 시험에서 202행과 206행의 `raise`를 각각 지우거나 조건을 뒤집은 파괴를 새 시험이 잡았고, 모든 파괴가 되돌려졌다.
- PR이 열려 있고 병합은 하지 않는다.
- Turn budget: ≤ 40 worker turns. 초과하면 중단하고 보고한다.

**Register with /goal:**

```
/goal Close GitHub issue #88: add tests in services/backtest-service/tests/test_run_config.py that reach both adapter-comparison refusals in _accept_config_model (run_config.py: "does not point to its own schema arm" and "changed while adding another policy") with no product-code change. DONE iff, in this transcript, each new test asserts its ValueError message; repository-root pytest services -q, mypy inside services/backtest-service, ruff check services and ruff format --check services all exit 0; Codex design review and code review each return zero Blocking findings; acceptance mutations (deleting or inverting each of the two raises) are each caught by a new test and reverted; a PR is open and not merged. Hard stop at 40 turns; report and wait.
```
