# Current Objective

> Edit this each sprint. `guardrails.sh` injects it at SessionStart.
> After editing, register the Done-when block as a `/goal` so each turn is auto-evaluated.

**Goal:** GitHub issue #61 을 닫는다. 새로 설치한 환경(mypy 2.4.1, pydantic 2.14.3)에서 저장소 루트
`pytest services -q`가 시험 3건(`test_run_config.py` 둘, `test_openapi.py` 하나)으로 실패한다. 이
실패를 없애되, 의존성 버전을 고정하는 changeset과 새 버전에 맞게 코드와 `openapi.json`을 고치는
changeset을 섞지 않는다. 둘 중 무엇을 할지는 설계(2단계)가 정하고 Codex 설계 검토(3단계)를 거친다.

**Classification (stage 1): not a money-path change.** 대상은 의존성 버전 선언, 타입 검사 오류 한 곳
(`services/backtest-service/backtest_service/config/run_config.py`의 `TypeAdapter`), 생성된 OpenAPI
산출물(`apps/web/src/api/openapi.json`)이다. 주문·체결·사이징·가격·비용·Evidence 어느 것도 바꾸지 않는다.
설계가 엔진·실행·자금관리·Evidence 모듈을 건드려야 한다고 판명하면 재분류하고 design을 xhigh로
다시 돌린다. 관리자는 기계적 changeset 표시를 하지 않았으므로 구현은 Sonnet 5.5, effort high이다.

**In scope:**

- 이전에 통과하던 버전의 근거를 git 이력, 공개일, 잠금 파일 부재 같은 사실로 설계에서 판단하고 적는다.
- 설계가 정한 방식(고정, 또는 코드와 `openapi.json` 갱신, 또는 둘을 별도 changeset으로)의 구현.

**Out of scope:**

- 시험 3건 밖의 기능 변경, 서비스 로직 변경, 기존 `.venv` 덮어쓰기(검증용 환경은 scratch 디렉터리에 새로 만든다).
- 개발 DB 쓰기(읽기 전용).

**Done when (transcript-verifiable, turn-capped):**

- scratch에 새로 만든 가상환경의 python(`<scratch>/venv/bin/python`)으로 저장소 루트에서
  `python -m pytest services -q`가 exit 0이다. 기존 `.venv`로 돌린 결과는 완료 증거가 아니다.
- 바뀐 서비스마다 서비스 디렉터리 안에서 mypy, 그리고 `ruff check`와 `ruff format --check`가 exit 0이며,
  같은 새 가상환경으로 돌린다.
- 설계 문서(2단계)는 문장을 최소화하고 mermaid UML과 pseudo code로 쓴다. 바뀌는 파일·줄, 고정할 버전
  문자열, 바뀌기 전후 타입 표현, `openapi.json` 재생성 절차, 검증 명령과 기대 출력을 못박는다.
  구현은 Sonnet 5.5로 진행한다(분류 그대로).
- Codex 설계 검토와 코드 리뷰가 Blocking 0으로 끝난다.
- 인수 시험에서 일부러 깨뜨린 변경마다 시험이 실패로 잡았고, 모든 변경이 되돌려졌다
  (`git status --porcelain --untracked-files=all`이 기준선과 인수 기록만 다르다).
- PR이 열려 있고 병합은 하지 않는다.
- Turn budget: ≤ 60 worker turns. 초과하면 중단하고 보고한다.

**Register with /goal:**

```
/goal Close GitHub issue #61: make repository-root `.venv/bin/python -m pytest services -q` exit 0
  in a freshly created virtual environment (mypy 2.4.1, pydantic 2.14.3 era), fixing the three
  failing tests without mixing a version pin and a code change in one changeset. DONE iff the
  fresh-venv pytest, per-changed-service mypy, ruff check, and ruff format --check all exit 0 in
  this transcript; Codex design review and code review each return zero Blocking findings;
  acceptance-test mutations were each caught by a test and reverted; a PR is open and not merged.
  Hard stop at 60 turns; report and wait.
```
