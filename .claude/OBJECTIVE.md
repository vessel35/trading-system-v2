# Current Objective

**Goal:** GitHub issue #87 을 닫는다. `services/requirements-dev.txt`에 `mypy==2.4.1`, `pydantic==2.14.4`,
`fastapi==0.165.0` 세 줄을 추가하고, 여덟 서비스 `pyproject.toml`의 dev 하한 `mypy>=1.14`를 `mypy>=2.2`로 올린다.
그 밖은 바꾸지 않는다. mypy 2.2 미만의 기존 오류(설계 `docs/design-issue-61-mypy-pydantic.md` 사실 V14)는 고치지 않는다.

**Classification (stage 1): not a money-path change.** 의존성 선언 파일과 시험 파일
`services/core-lib/tests/test_no_reduplication.py`(사용자 결정 2026-12-03)만 바뀌며 제품 코드, 주문, 체결, 사이징, 가격,
비용, Evidence 어느 것도 바뀌지 않는다. 관리자가 기계적 changeset으로 표시했으므로 구현(4단계)은 Haiku 5.5,
effort medium이다. money-path로 판명되면 표시는 무효가 되고 재분류한다. 설계는 Opus 5.5, effort high이다.

**In scope:** 위 두 종류의 선언 변경, 짧은 설계 기록(`docs/design-issue-87-pin-dev-versions.md`), 그리고
시험 파일 `services/core-lib/tests/test_no_reduplication.py`의 변경(사용자 결정 2026-12-03, 설계 3.3절 문구 그대로):
기존 단언이 `-e` 여덟 줄과 고정 세 줄을 정확히 기대하게 고치고, 모든 서비스 dev extra가 `mypy>=2.2`를 선언하는지
보는 시험 하나를 더한다. 기계적 changeset 표시는 유지한다.
**Out of scope:** 제품 코드 변경, constraints 파일이나 uv 잠금, V14 오류 수정, 기존 `.venv` 변경, 시험 fixture
예외(HARNESS.md Hard rules의 일회용 행·스키마 fixture) 밖의 개발 DB 쓰기.

**Done when (transcript-verifiable, turn-capped):**

- scratch의 새 가상환경에 저장소 루트에서 `services/requirements-dev.txt`를 설치하면 세 패키지가 정확히
  mypy 2.4.1, pydantic 2.14.4, fastapi 0.165.0이다(`pip list` 출력).
- 그 가상환경으로 개발 DB(127.0.0.1:55432)를 켠 채 저장소 루트 `python -m pytest services -q`가 exit 0이다(fixture
  예외는 상시 허용). 기대 `2541 passed`는 실제 실행으로 확인한다.
- 그 가상환경으로 바뀐 서비스마다 서비스 디렉터리 안에서 mypy, 저장소 루트에서 `ruff check services`와
  `ruff format --check services`가 exit 0이다.
- Codex 설계 검토와 코드 리뷰가 Blocking 0이다.
- 인수 시험에서 일부러 깨뜨린 변경마다 시험이나 검사가 실패로 잡았고 모두 되돌려졌다.
- PR이 열려 있고 병합은 하지 않는다.
- Turn budget: ≤ 40 worker turns. 초과하면 중단하고 보고한다.

**Register with /goal:**

```
/goal Close GitHub issue #87: pin mypy==2.4.1, pydantic==2.14.4, fastapi==0.165.0 in services/requirements-dev.txt, raise mypy>=1.14 to mypy>=2.2 in all eight service pyproject.toml files, and update services/core-lib/tests/test_no_reduplication.py (exact eight -e lines plus the three pins, plus one test that every service dev extra declares mypy>=2.2). DONE iff, in a freshly created scratch virtual environment installed from services/requirements-dev.txt, pip shows exactly those three versions and repository-root pytest services -q (dev database up, test-fixture exception allowed), per-changed-service mypy, ruff check services, and ruff format --check services all exit 0 in this transcript; Codex design review and code review each return zero Blocking findings; acceptance mutations were each caught and reverted; a PR is open and not merged. Hard stop at 40 turns; report and wait.
```
