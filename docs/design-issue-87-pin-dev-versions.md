# 이슈 #87 설계: mypy·pydantic·fastapi 판 고정과 mypy 하한 2.2

- 이슈: GitHub issue #87 `[01] QA: mypy·pydantic·fastapi 판을 고정하고 mypy 하한을 2.2로 올린다`
- 브랜치: `chore/issue-87-pin-dev-versions`
- 단계: 2(설계). 작성 2026-12-03. 같은 날 3단계 Codex 검토와 사용자 결정(8절), Codex 재검토를 반영해 개정했다(9절).
- 근거 설계: `docs/design-issue-61-mypy-pydantic.md`(이하 "#61 설계")의 사실 V14·V24, 7절, 11절 Q1~Q3.
- 이 문서의 수치와 출력은 2절의 명령으로 직접 얻었다. 예외는 5.3의 pytest 기대값으로, 5단계에서 실제 실행으로 확인한다.
  `<S>`는 이 단계의 scratch 디렉터리
  `/private/tmp/claude-501/-Users-vincent-Projects-trading-system-v2/97dab1d9-15b0-4e2a-82b1-95fb58ab79c2/scratchpad`다.
  "사본"은 `git archive HEAD`(e33d037)를 `<S>/repo87`에 풀고 3절의 변경을 사본에만 적용한 것이다. 사본에는 `.env`가 없고
  셸에도 `PG*`·`DATABASE*` 환경 변수가 없어 어떤 시험도 데이터베이스에 연결하지 않았다. 저장소 작업 트리와 `.venv`는 읽기만 했다.

## 0. 분류

| 항목 | 판정 | 근거 |
|---|---|---|
| money-path | 아님 | 바뀌는 것은 의존성 선언 두 종류와 core-lib 시험 파일 하나(3.3)다. engine, execution, money-management, Evidence 모듈의 코드는 바뀌지 않는다. |
| 다이어그램 | 생략 | **no type, call flow or decision changes; class, sequence and flowchart diagrams not needed.** 제품 코드의 타입, 호출 흐름, 분기는 하나도 바뀌지 않는다. 3.3의 시험 변경도 시험 함수 안의 단언만 바꾸거나 더한다. |
| 범위 | 결정 D1·D2(8절) | 선언 파일만 바꾸면 저장소 루트 pytest가 exit 1이다(V8). 사용자가 3.3의 시험 변경을 범위에 넣었고, 기계적 changeset 표시는 유지된다. |

## 1. 지금 잘못된 것

| # | 내용 | 근거 |
|---|---|---|
| P1 | `services/requirements-dev.txt`에 판 고정이 없어, 새 가상환경의 결과가 그날 해석된 판에 달려 있다. `services/web-api/tests/test_openapi.py`의 `openapi.json` 비교는 pydantic 2.12·2.13에서 실패한다. | #61 설계 V15, V24 |
| P2 | 여덟 서비스가 선언한 dev 하한 `mypy>=1.14`는 지켜지지 않는다. `services/backtest-service`에서 pydantic 2.13.5로 잰 결과, mypy 1.14.1~2.1.0은 `core_lib/strategy/base.py`, `backtest_service/engine/engine.py` 등에 오류를 내고 2.2.0·2.3.0·2.3.1·2.4.1은 깨끗했다. 다른 일곱 서비스는 2.4.1에서만 깨끗함을 확인했다(V10, V18). | #61 설계 V14 |

## 2. 확인한 사실

| # | 확인 내용 | 명령(요지) | 결과 |
|---|---|---|---|
| V1 | 현재 `services/requirements-dev.txt` | `cat -n` | 11줄. 1~3행은 주석, 4~11행은 editable 여덟 줄(`-e ./services/core-lib[dev]`부터 `-e ./services/web-api[dev]`까지). 판 고정 없음. 마지막 변경은 `4ccb423`. |
| V2 | 여덟 서비스의 mypy 하한 | `git grep -n 'mypy>=\|mypy==\|pydantic==\|fastapi=='` | `"mypy>=1.14",`가 3.1 표의 여덟 위치에 하나씩 있다. 추적되는 파일 중 다른 고정은 `.claude/OBJECTIVE.md`와 #61 설계의 서술뿐이다. 잠금 파일이나 constraints 파일은 없다(`apps/web/package-lock.json`만 있다). |
| V3 | 요구 Python | 각 `pyproject.toml`의 `requires-python`, 해석기 판 | 여덟 서비스 모두 `>=3.12`. `/Users/vincent/.local/bin/python3.12 --version`은 `Python 3.12.16`. |
| V4 | 선언된 범위와 고정의 충돌 여부 | V5의 `--report` JSON에서 `requires_dist` 추출 | 직접 선언: backtest-service `pydantic>=2.10`, web-api `pydantic>=2.10`·`fastapi>=0.115`, collector `pydantic-settings>=2.10`. 간접 선언: fastapi 0.165.0 `pydantic>=2.9.0`·`starlette>=1.6.0`; mcp 1.30.0 `pydantic<3.0.0,>=2.11.0`(Python 3.14 미만); pydantic-settings 2.16.3 `pydantic>=2.7.0`; pydantic 2.14.4 `pydantic-core==2.50.5`. 세 고정은 모든 범위 안에 있어 충돌이 없다. 3.1 P1~P8 뒤의 dev 하한 `mypy>=2.2`도 `mypy==2.4.1`을 허용한다. 이 결과는 Python 3.12.16에서 2026-12-03의 package index로 해석한 관측이다. |
| V5 | editable 줄과 고정 줄이 한 트랜잭션으로 해석되는가 | 새 venv(pip 26.2.2)로 사본 루트에서 `pip install --dry-run --quiet --report <S>/dryrun87.json -r services/requirements-dev.txt` | exit 0. 해석 결과: mypy 2.4.1, pydantic 2.14.4, fastapi 0.165.0, starlette 1.10.0, mcp 1.30.0, pydantic-settings 2.16.3, ruff 0.17.6, pytest 9.2.0. |
| V6 | 잘못된 고정을 pip가 거부하는가 | V5와 같은 dry-run, 고정 한 줄만 바꾼 사본 파일 | `mypy==2.1.0`: `ERROR: Cannot install backtest-service[dev]==1.5.0 and mypy==2.1.0 because these package versions have conflicting dependencies.`, exit 1(3.1 P1~P8의 하한 때문에 거부된다). `pydantic==2.9.2`, `fastapi==0.114.2`: `ResolutionImpossible`. `fastapi==0.165.9`: `ERROR: No matching distribution found for fastapi==0.165.9`(그날 index에 없는 판이라는 관측이다). |
| V7 | 실제 설치 | `<S>/venv87`에 `pip install -r services/requirements-dev.txt` 후 `pip list` | 설치 exit 0. `fastapi 0.165.0`, `mypy 2.4.1`, `pydantic 2.14.4`, `pydantic_core 2.50.5`, `starlette 1.10.0`, `ruff 0.17.6`, `pytest 9.2.0`. |
| V8 | **선언만 바꾸면 기존 시험이 실패한다** | 3.1 R1~R4·P1~P8만 적용한 사본에서 `python -m pytest services -q` | `24 failed, 2505 passed, 75 skipped, 17 deselected`, exit 1. V9의 23건에 `services/core-lib/tests/test_no_reduplication.py::test_pip_bootstrap_resolves_workspace_projects_together`가 더해진다. 메시지 `Extra items in the left set: 'pydantic==2.14.4' 'mypy==2.4.1' 'fastapi==0.165.0'`. 원인은 `test_no_reduplication.py` 229~241행이 주석이 아닌 모든 줄의 집합을 editable 여덟 줄과 같다고 단언하는 것이다. |
| V9 | 사본의 기준선(`.env` 없음) | 사본의 `requirements-dev.txt`만 HEAD 것으로 되돌려 같은 pytest | `23 failed, 2506 passed, 75 skipped, 17 deselected`, exit 1. 23건 모두 `services/web-api/tests/` 아래이고, 원인은 데이터베이스 설정이 없어서 생긴 HTTP 503과 `web_api.database.CatalogConfigurationError: PostgreSQL connection settings are incomplete`다(#61 설계 V3와 같은 원인). V8의 23건과 목록이 같다. 이 23건은 사본에 데이터베이스 설정이 없다는 사실에서만 생기며 이 변경과 무관하다. |
| V10 | 3.3의 시험 변경을 더한 사본 | 사본에 3.1·3.2·3.3 적용 | pytest `23 failed, 2507 passed, 75 skipped, 17 deselected`, exit 1. 실패 23건은 V9와 같은 목록이고 원인도 사본의 데이터베이스 설정 부재뿐이다. 통과는 새 시험 하나만큼 늘었다. `ruff check services` `All checks passed!`, `ruff format --check services` `354 files already formatted`. mypy는 여덟 서비스 디렉터리 안에서 모두 exit 0이다(파일 수는 5.4). |
| V11 | 3.3 시험의 검출력 | 사본에서 한 곳씩 바꾸고 `test_no_reduplication.py`를 실행한 뒤 되돌림 | 6.2의 M1~M7, M9~M12 결과 열과 같다. 되돌린 뒤 `9 passed`. M8은 pytest가 아니라 pip 해석으로 확인했다(V6). |
| V12 | 경로 없는 ruff | 사본 루트에서 `ruff check`, `ruff format --check` | 둘 다 실패한다. lint 6건은 모두 `scripts/` 아래 기존 파일이고, format 대상 12파일은 `services` 밖(markdown 코드 블록 포함)이다. 이 변경과 무관하므로 검증은 `services` 경로를 준다(결정 D3). |
| V13 | 저장소 `.venv`의 판(읽기만) | `.venv/bin/python -m pip list` | mypy 2.4.1, pydantic 2.14.3, fastapi 0.163.2. 이 변경은 `.venv`를 다시 설치하지 않는다. 3.3의 시험은 설치된 판이 아니라 파일 내용만 읽는다. `openapi.json` 출력은 pydantic 2.14.3·fastapi 0.163.2와 2.14.4·0.165.0에서 바이트 단위로 같다(#61 설계 V10). |
| V14 | 설치 부산물 | `git check-ignore -v services/core-lib/core_lib.egg-info` | `.gitignore:13:*.egg-info/`. 저장소 루트에서 editable 설치를 해도 `git status`가 바뀌지 않는다. |
| V15 | 같은 고정 줄의 중복 | 사본의 `requirements-dev.txt` 끝에 `mypy==2.4.1`을 한 번 더 붙임 | `test_no_reduplication.py`는 `9 passed`(집합 비교라 잡지 않는다). 같은 파일로 `pip install --dry-run`은 exit 0이고 해석 결과가 같다. 되돌린 뒤 `9 passed`. |
| V16 | 아홉째 프로젝트의 세 경우 | 사본에 `services/extra-svc/pyproject.toml`을 만들고 `test_no_reduplication.py` 실행, 매번 지움 | dev extra가 `mypy>=2.2`: `1 failed, 8 passed`(이름 집합이 다름). dev extra가 빈 목록: `1 failed, 8 passed`, `AssertionError`(`'extra-svc': []`). `[project.optional-dependencies]` 없음: `1 failed, 8 passed`, `KeyError: 'optional-dependencies'`. 지운 뒤 `9 passed`. |
| V17 | 5.4의 mypy 반복문이 실패를 전달하는가 | 사본에서 5.4의 반복문을 `sh`와 `zsh`로, 각각 `set -e` 없이 한 번과 `set -e`로 한 번 실행. 한 번은 `service_commons/zz_mutation.py`(`wrong: int = "not an int"`)를 더하고, 한 번은 지운 뒤. 따로 mypy 경로가 없는 경우를 `set -e`로 | 오류를 넣으면 네 조합 모두 여덟 서비스를 다 돌고 `service-commons exit 1`, `mypy overall exit 1`, 반복문 전체 exit 1이다. 지우면 네 조합 모두 여덟 곳 exit 0, 전체 exit 0이다. mypy가 없으면 각 서비스가 0이 아닌 값(sh 1, zsh 127)으로 기록되고 전체 exit 1이다. 서브셸 뒤에 `rc=$?`를 두던 이전 반복문은 `set -e`에서 두 셸 모두 `trading-plugins exit 0` 뒤에 멈춰 나머지 서비스와 요약을 건너뛰었다. 변수 이름을 `status`로 쓰면 zsh에서 `read-only variable: status`로 실패하므로 `rc`를 쓴다. |
| V18 | mypy 2.2 하한의 근거 범위 | `pip index versions mypy` | 공개된 판 순서에서 2.1.0 바로 다음이 2.2.0이다. #61 설계 V14는 `services/backtest-service`에서 2.1.0이 오류(`core_lib/strategy/base.py`, `engine/engine.py`), 2.2.0이 `Success`임을 측정했다. 다른 일곱 서비스를 정확히 mypy 2.2.0으로 돌린 측정은 없다. 5단계는 고정된 2.4.1로만 돌린다. |
| V19 | 경로 없는 `git diff --stat`이 4단계 변경만 보여 주는가 | 지금의 작업 트리에서 `git diff --stat`, `git status --porcelain --untracked-files=all` | 아니다. `.claude/OBJECTIVE.md`가 이미 수정된 상태라 `git diff --stat`에 나온다. `git status`에는 그 밖에 추적되지 않는 `.env.bak-m4pro`와 이 문서가 있다. 그래서 5.1 step 4는 4단계 직전의 기준선과 비교하고, `git diff --stat`에는 3.1 표의 경로를 준다. |

## 3. 바뀌는 것

### 3.1 파일별 전후(줄 번호는 HEAD e33d037 기준)

| # | 파일 | 줄 | 전 | 후 |
|---|---|---|---|---|
| R1 | `services/requirements-dev.txt` | 12(새 줄) | 없음(파일은 11행 `-e ./services/web-api[dev]`로 끝난다) | `# Exact versions that the committed openapi.json and the per-service mypy runs depend on.` |
| R2 | `services/requirements-dev.txt` | 13(새 줄) | 없음 | `mypy==2.4.1` |
| R3 | `services/requirements-dev.txt` | 14(새 줄) | 없음 | `pydantic==2.14.4` |
| R4 | `services/requirements-dev.txt` | 15(새 줄) | 없음 | `fastapi==0.165.0` |
| P1 | `services/backtest-service/pyproject.toml` | 19 | `    "mypy>=1.14",` | `    "mypy>=2.2",` |
| P2 | `services/collector/pyproject.toml` | 19 | `    "mypy>=1.14",` | `    "mypy>=2.2",` |
| P3 | `services/core-lib/pyproject.toml` | 14 | `    "mypy>=1.14",` | `    "mypy>=2.2",` |
| P4 | `services/service-commons/pyproject.toml` | 14 | `    "mypy>=1.14",` | `    "mypy>=2.2",` |
| P5 | `services/signal-service/pyproject.toml` | 19 | `    "mypy>=1.14",` | `    "mypy>=2.2",` |
| P6 | `services/trading-plugins/pyproject.toml` | 17 | `    "mypy>=1.14",` | `    "mypy>=2.2",` |
| P7 | `services/wallet-service/pyproject.toml` | 18 | `    "mypy>=1.14",` | `    "mypy>=2.2",` |
| P8 | `services/web-api/pyproject.toml` | 24 | `    "mypy>=1.14",` | `    "mypy>=2.2",` |
| T1 | `services/core-lib/tests/test_no_reduplication.py` | 229 | `    editable = {` | `    entries = {` |
| T2 | `services/core-lib/tests/test_no_reduplication.py` | 232~233(새 줄, 231행 뒤) | 없음 | 3.3의 두 줄 |
| T3 | `services/core-lib/tests/test_no_reduplication.py` | 256~277(새 줄, 253행 뒤) | 없음 | 3.3의 새 시험 함수와 앞의 빈 줄 둘 |

T1~T3은 결정 D1(8절)로 범위에 들어왔다. 이 표 밖의 파일과 줄은 바뀌지 않는다.

배치 규칙(R1~R4):

- 고정 줄은 editable 줄 뒤에 둔다. pip는 파일 전체를 한 트랜잭션으로 해석하므로 순서는 결과를 바꾸지 않는다(V5). 1~3행 주석이 설명하는 editable 묶음을 끊지 않기 위한 배치다.
- 주석은 반드시 자기 줄에 둔다. 고정 줄 끝에 인라인 주석을 붙이면 3.3의 시험이 그 줄 전체를 문자열로 비교하므로 실패한다.
- 고정은 `==`로 쓴다. 범위(`>=`)나 와일드카드(`==2.14.*`)는 쓰지 않는다.

### 3.2 바뀐 뒤 `services/requirements-dev.txt` 전체

```text
# Install from the repository root. Listing the editable projects in one pip
# transaction guarantees that backtest-service resolves core-lib from this
# workspace rather than from a package index.
-e ./services/core-lib[dev]
-e ./services/trading-plugins[dev]
-e ./services/service-commons[dev]
-e ./services/collector[dev]
-e ./services/backtest-service[dev]
-e ./services/signal-service[dev]
-e ./services/wallet-service[dev]
-e ./services/web-api[dev]
# Exact versions that the committed openapi.json and the per-service mypy runs depend on.
mypy==2.4.1
pydantic==2.14.4
fastapi==0.165.0
```

### 3.3 시험 변경(결정 D1, 사본에서 V10·V11·V16으로 확인한 정확한 텍스트)

4단계는 아래 diff를 한 글자도 바꾸지 않고 적용한다.

```diff
--- a/services/core-lib/tests/test_no_reduplication.py
+++ b/services/core-lib/tests/test_no_reduplication.py
@@ -226,9 +226,11 @@
     """Keep pip from resolving the sibling core-lib name through an index."""
     repository_root = Path(__file__).resolve().parents[3]
     requirements = (repository_root / "services" / "requirements-dev.txt").read_text().splitlines()
-    editable = {
+    entries = {
         line for raw_line in requirements if (line := raw_line.strip()) and not line.startswith("#")
     }
+    editable = {line for line in entries if line.startswith("-e ")}
+    assert entries - editable == {"mypy==2.4.1", "pydantic==2.14.4", "fastapi==0.165.0"}
     assert editable == {
         "-e ./services/core-lib[dev]",
         "-e ./services/trading-plugins[dev]",
@@ -251,6 +253,28 @@
         (repository_root / "services" / "wallet-service" / "pyproject.toml").read_text()
     )["project"]
     assert "core-lib==0.2.0" in wallet_project["dependencies"]
+
+
+def test_every_service_dev_extra_declares_the_mypy_floor_the_code_needs() -> None:
+    """Keep the declared mypy floor at 2.2, the oldest release that type-checks this code."""
+    services_root = Path(__file__).resolve().parents[3] / "services"
+    floors: dict[str, list[str]] = {}
+    for path in services_root.glob("*/pyproject.toml"):
+        dev_extra = tomllib.loads(path.read_text())["project"]["optional-dependencies"]["dev"]
+        floors[path.parent.name] = [item for item in dev_extra if item.startswith("mypy")]
+    assert floors == {
+        name: ["mypy>=2.2"]
+        for name in (
+            "backtest-service",
+            "collector",
+            "core-lib",
+            "service-commons",
+            "signal-service",
+            "trading-plugins",
+            "wallet-service",
+            "web-api",
+        )
+    }
 
 
 def _core_lib_import_components(path: Path) -> set[str]:
```

두 시험의 정의:

| 시험 | 단언 | 기존 의도와의 관계 |
|---|---|---|
| `test_pip_bootstrap_resolves_workspace_projects_together`(바뀜) | 주석이 아닌 줄 가운데 `-e `로 시작하지 않는 줄의 집합이 정확히 세 고정 줄이고, `-e ` 줄의 집합이 정확히 editable 여덟 줄이다. | 원래 단언은 "editable 여덟 줄 외의 줄이 없다"였다. 바뀐 단언도 세 고정 줄 외의 줄(`--extra-index-url`, `-c` 등)을 거부하므로 index 혼동 방지라는 원래 목적은 그대로 지킨다. 집합 비교이므로 똑같은 줄의 중복은 잡지 않는다. 그 중복은 pip 해석 결과를 바꾸지 않는다(V15). |
| `test_every_service_dev_extra_declares_the_mypy_floor_the_code_needs`(새) | `services/*/pyproject.toml` 전부에서 dev extra의 `mypy`로 시작하는 항목이 정확히 `["mypy>=2.2"]` 하나이고, 서비스 디렉터리 집합이 정확히 여덟 개다. dev extra가 없는 프로젝트는 `KeyError`로 시험이 실패한다(V16). | 없음(새 단언). P1~P8을 자동 시험이 잡게 한다. 이 시험이 없으면 하한 하나가 되돌아가도 어떤 자동 검사도 실패하지 않는다. |

## 4. 하지 않는 것

| # | 항목 | 이유 |
|---|---|---|
| N1 | mypy 2.2.0 미만에서 나는 기존 오류(#61 설계 V14) 수정 | engine 모듈을 건드리는 money-path 변경이다. 이슈 #87의 범위 밖. |
| N2 | constraints 파일, `pip freeze` 전체 고정 | 이슈 #87 결정 Q2. |
| N3 | uv 잠금(`uv.lock`) 도입 | 이슈 #87 결정 Q2. |
| N4 | 제품 코드 변경 | 3.3의 시험 파일 외에는 `.py` 파일을 바꾸지 않는다. |
| N5 | 다른 의존성의 범위 변경(`pydantic>=2.10`, `fastapi>=0.115`, `pytest>=8.3`, `ruff>=0.9` 등) | 이슈 #87 결정에 없다. pydantic 하한은 #61 설계 Q3 근거대로 run_config.py 기준으로 지켜진다. |
| N6 | 저장소 `.venv` 재설치 | `.claude/OBJECTIVE.md`의 범위 밖. 결과가 같다(V13). |
| N7 | `services/README.md` 등 문서 갱신 | `services/README.md` 13행의 "`requirements-dev.txt` contains editable paths relative to the repository root"는 바뀐 뒤에도 사실이다. |
| N8 | `apps/web` 변경 | 웹 파일은 바뀌지 않으므로 `npm test`·`npm run typecheck`는 이 변경의 검증 대상이 아니다. 웹 쪽 증거는 pytest 안의 `services/web-api/tests/test_openapi.py`다. |
| N9 | 일곱 서비스를 mypy 2.2.0 정확한 판으로 측정 | 하한의 근거는 V18의 범위까지다. 고정된 판은 2.4.1이고 5단계는 그 판으로 여덟 서비스를 모두 돌린다. |

## 5. 구현과 검증

### 5.1 의사 코드(구현 전체)

```text
precondition: worker가 이 문서를 커밋한 뒤(.claude/OBJECTIVE.md는 함께 커밋해도 되고 수정된 채 두어도 된다)
              기준선 B0를 저장한다. B0에 있는 파일은 4단계가 건드리지 않는다.
              git status --porcelain --untracked-files=all | sort > "$SCRATCH/baseline87-stage4.txt"
1. services/requirements-dev.txt 끝에 3.2의 12~15행 네 줄을 덧붙인다
2. 3.1 P1~P8의 여덟 줄에서 "mypy>=1.14" 를 "mypy>=2.2" 로 바꾼다(각 파일 한 곳)
3. 3.3의 diff를 그대로 적용한다
4. 기준선과 비교한다(V19)
   git status --porcelain --untracked-files=all | sort > "$SCRATCH/status87-after-impl.txt"
   comm -23 "$SCRATCH/baseline87-stage4.txt" "$SCRATCH/status87-after-impl.txt"
     -> 빈 출력(B0의 항목이 그대로 남아 있다)
   comm -13 "$SCRATCH/baseline87-stage4.txt" "$SCRATCH/status87-after-impl.txt"
     -> 정확히 3.1 표의 열 파일, 각각 " M <경로>"
   git diff --stat -- services/requirements-dev.txt 'services/*/pyproject.toml' services/core-lib/tests/test_no_reduplication.py
     -> requirements-dev.txt 4 insertions, pyproject.toml 여덟 개 각 1 insertion 1 deletion,
        test_no_reduplication.py 25 insertions 1 deletion
5. 5.2 ~ 5.5를 실행한다. 하나라도 기대와 다르면 멈추고 출력을 보고한다
```

### 5.2 새 가상환경 만들기와 판 확인

`$SCRATCH`는 worker의 scratch 디렉터리다. `venv87`은 새로 만든다. 이미 있으면 지우거나 다른 이름을 쓴다.

```sh
cd /Users/vincent/Projects/trading-system-v2
/Users/vincent/.local/bin/python3.12 -m venv "$SCRATCH/venv87"
"$SCRATCH/venv87/bin/pip" install -r services/requirements-dev.txt
"$SCRATCH/venv87/bin/pip" list --disable-pip-version-check | grep -iE '^(mypy|pydantic|pydantic_core|fastapi) '
git status --porcelain --untracked-files=all
```

기대: 설치 exit 0. `pip list` 출력은 정확히 아래 네 줄이다(V7).

```text
fastapi                   0.165.0
mypy                      2.4.1
pydantic                  2.14.4
pydantic_core             2.50.5
```

`git status`의 항목은 5.1 step 4의 `status87-after-impl.txt`와 같다. 설치 부산물은 무시된다(V14).

### 5.3 pytest(저장소 루트, 개발 데이터베이스를 켠 상태)

전제: 개발 데이터베이스(127.0.0.1:55432)가 떠 있고, 저장소 루트의 `.env`가 그 연결 설정을 준다(결정 D4).

```sh
"$SCRATCH/venv87/bin/python" -m pytest services -q
```

5단계 기대: `2541 passed, 64 skipped, 17 deselected, 1 warning in ...`, exit 0.

| 항목 | 내용 |
|---|---|
| 상태 | 이 단계에서 관측한 값이 아니라 5단계에서 실제 실행으로 확인할 기대값이다. 이 단계는 데이터베이스에 연결하지 않았다. |
| 계산 근거 | 사본의 기준선 합계 23 + 2506 + 75 = 2604는 #61 설계 V25의 저장소 루트 결과 2540 + 64 = 2604와 같다. 3.3이 시험 하나를 더한다(V10의 2507). |
| 사본과의 차이 | V8~V10의 실패 23건은 사본에 데이터베이스 설정이 없어서만 생긴다. 데이터베이스를 켠 저장소 루트에서는 이 23건이 통과하거나 skip으로 바뀌어야 한다. |
| 데이터베이스 쓰기 | `services/web-api/tests/conftest.py`의 `disposable_run` fixture가 자기 행을 만들고 지운다. 이는 `.claude/HARNESS.md` Hard rules의 상시 예외이며 별도 승인이 필요 없다. 데이터를 남기는 쓰기는 예외가 아니다. |
| 기대와 다를 때 | 멈추고 출력을 보고한다. 기대값을 고쳐 맞추지 않는다. |

`test_openapi.py`의 `openapi.json` 비교가 이 실행 안에서 통과하는 것이 웹 쪽의 증거다(N8).

### 5.4 mypy(바뀐 서비스마다 그 디렉터리 안에서)

여덟 서비스의 `pyproject.toml`이 모두 바뀌므로 여덟 곳 모두 돌린다. 각 서비스의 exit 상태를 모으고, 하나라도 0이 아니면 전체가
exit 1로 끝난다(V17). 서브셸은 `if`의 조건 자리에 두어 `set -e`가 켜져 있어도 나머지 서비스와 요약을 건너뛰지 않는다.
변수 이름 `status`는 zsh에서 읽기 전용이므로 쓰지 않는다.

```sh
cd /Users/vincent/Projects/trading-system-v2
failed=0
for d in core-lib trading-plugins service-commons collector backtest-service signal-service wallet-service web-api; do
  if (cd "services/$d" && "$SCRATCH/venv87/bin/mypy"); then rc=0; else rc=$?; fi
  echo "$d exit $rc"
  if [ "$rc" -ne 0 ]; then failed=1; fi
done
echo "mypy overall exit $failed"
[ "$failed" -eq 0 ]
```

기대(V10, 각각 exit 0, 마지막 줄 `mypy overall exit 0`, 반복문 전체 exit 0):

| 서비스 | 마지막 줄 |
|---|---|
| core-lib | `Success: no issues found in 166 source files` |
| trading-plugins | `Success: no issues found in 37 source files` |
| service-commons | `Success: no issues found in 5 source files` |
| collector | `Success: no issues found in 24 source files` |
| backtest-service | `Success: no issues found in 43 source files` |
| signal-service | `Success: no issues found in 19 source files` |
| wallet-service | `Success: no issues found in 25 source files` |
| web-api | `Success: no issues found in 28 source files` |

### 5.5 ruff(저장소 루트, `services` 경로)

```sh
"$SCRATCH/venv87/bin/ruff" check services
"$SCRATCH/venv87/bin/ruff" format --check services
```

기대: `All checks passed!`, `354 files already formatted`, 각각 exit 0(V10). 경로를 빼면 `services` 밖 기존 파일 때문에 실패한다(V12).
명령은 결정 D3과 `.claude/OBJECTIVE.md`의 완료 조건과 같다.

## 6. 시험 계획

### 6.1 바뀐 줄과 그 줄이 틀렸을 때 잡는 검사

| 바뀐 줄 | 잘못된 값의 예 | 잡는 검사 | 기대 결과 |
|---|---|---|---|
| R1(주석) | 주석 기호 누락 | `test_pip_bootstrap_resolves_workspace_projects_together` | 비주석 줄이 하나 늘어 실패 |
| R2 `mypy==2.4.1` | 2.2 이상의 다른 판(예 2.3.1) | 5.2의 `pip list`, `test_pip_bootstrap_resolves_workspace_projects_together` | `pip list`가 2.4.1이 아님; 시험 실패(M1). 5.4의 mypy 실행이 이 경우를 잡는다고 기대하지 않는다. #61 설계 V14는 backtest-service에서 pydantic 2.13.5로 2.2.0·2.3.0·2.3.1이 깨끗함을 쟀고, 다른 서비스는 2.4.1 밖의 판으로 재지 않았다(V18). |
| R2 `mypy==2.4.1` | 2.2 미만(예 2.1.0) | pip 해석, `test_pip_bootstrap_resolves_workspace_projects_together` | pip가 P1~P8의 하한과 충돌해 설치 거부, exit 1(V6, M8); 시험 실패 |
| R3 `pydantic==2.14.4` | 2.12·2.13(예 2.13.5) | 5.2의 `pip list`, `test_pip_bootstrap_resolves_workspace_projects_together`, 설치한 환경의 `test_openapi.py` | 시험 실패(M2); `openapi.json is stale`로 실패(#61 설계 V24) |
| R3 `pydantic==2.14.4` | 2.10 미만(예 2.9.2) | pip 해석 | `ResolutionImpossible`, 설치 거부(V6) |
| R4 `fastapi==0.165.0` | 범위 안의 다른 판(예 0.163.2) | 5.2의 `pip list`, `test_pip_bootstrap_resolves_workspace_projects_together` | 시험 실패(M3). 0.163.2는 같은 `openapi.json`을 내므로(#61 설계 V10) `test_openapi.py`는 잡지 못한다. |
| R4 `fastapi==0.165.0` | 0.115 미만, 없는 판(예 0.165.9), 줄 삭제, `>=` 사용 | pip 해석, `test_pip_bootstrap_resolves_workspace_projects_together` | 범위 밖과 없는 판은 pip 거부(V6); 삭제와 `>=`는 시험 실패(M4, M5) |
| R2~R4 | 같은 고정 줄을 한 번 더 씀 | 없음 | 잡지 않는다. pip 해석 결과가 같으므로 영향이 없다(V15, 9절 F6). |
| P1~P8 `mypy>=2.2` | `mypy>=1.14`로 되돌림, 줄 삭제 | `test_every_service_dev_extra_declares_the_mypy_floor_the_code_needs` | 실패(M6, M7) |
| P1~P8 전체 | 아홉째 프로젝트 추가: dev extra에 `mypy>=2.2`가 있음, dev extra가 빈 목록, dev extra가 없음 | `test_every_service_dev_extra_declares_the_mypy_floor_the_code_needs` | 세 경우 모두 실패한다. 앞의 둘은 `AssertionError`, 셋째는 `KeyError`다(M9, M10, M11, V16). |
| T1~T3 | 시험 자체의 회귀 | 5.3의 pytest, 5.4의 core-lib mypy, 5.5의 ruff | 개발 데이터베이스를 켠 저장소 루트 pytest는 5단계에서 exit 0이어야 한다(5.3). 사본에서는 V10대로 `23 failed`, exit 1이며, 23건은 사본의 데이터베이스 설정 부재 때문이고 T1~T3과 무관하다. core-lib mypy와 ruff 둘은 사본에서 exit 0이었다(V10). |
| T1의 기존 단언 | editable 줄 하나 삭제(예 `-e ./services/core-lib[dev]`) | `test_pip_bootstrap_resolves_workspace_projects_together` | 실패(M12). 바뀐 시험이 editable 여덟 줄의 단언을 그대로 지킨다. |
| 모든 줄 | 해석 충돌(예 2.2 미만의 mypy 고정) | 5.2의 설치 | pip가 설치를 거부하고 exit 1(V6, M8). 3.2의 내용 그대로는 충돌이 없고 exit 0이다(V5, V7). |
| 5.4 반복문 | 한 서비스의 mypy 실패가 가려지거나, `set -e`로 반복문이 중간에 멈춤 | `if` 조건 자리의 서브셸과 반복문 끝의 `[ "$failed" -eq 0 ]` | 여덟 서비스를 모두 돌고, 실패한 서비스가 있으면 전체 exit 1(V17) |

### 6.2 7단계(인수 시험)에 쓸 의도적 파괴

모두 사본에서 실제로 돌려 확인했다(V11, V16). 실행 명령은
`"$SCRATCH/venv87/bin/python" -m pytest services/core-lib/tests/test_no_reduplication.py -q`이고, M8만 5.2의 설치 명령이다.
각 파괴 뒤 원래 내용으로 되돌리고 `9 passed`를 다시 확인한다. M9~M11은 추적되지 않는 디렉터리를 만들므로 반드시 지운다.

| # | 파괴 | 잡는 검사 | 사본에서 관측한 결과 |
|---|---|---|---|
| M1 | R2를 `mypy==2.3.1`로 | `test_pip_bootstrap_resolves_workspace_projects_together` | `1 failed` |
| M2 | R3을 `pydantic==2.13.5`로 | 같은 시험 | `1 failed` |
| M3 | R4를 `fastapi==0.163.2`로 | 같은 시험 | `1 failed` |
| M4 | R4 줄 삭제 | 같은 시험 | `1 failed` |
| M5 | R4를 `fastapi>=0.165.0`으로 | 같은 시험 | `1 failed` |
| M6 | P8(web-api)을 `mypy>=1.14`로 되돌림. P7(wallet-service)에도 같은 결과 | `test_every_service_dev_extra_declares_the_mypy_floor_the_code_needs` | `1 failed, 8 passed` |
| M7 | P8의 mypy 줄 삭제 | 같은 시험 | `1 failed, 8 passed` |
| M8 | R2를 `mypy==2.1.0`으로 하고 새 가상환경에 설치(`--dry-run`으로 충분) | pip 해석 | `ERROR: Cannot install backtest-service[dev]==1.5.0 and mypy==2.1.0 ...`, exit 1 |
| M9 | `services/extra-svc/pyproject.toml`(dev extra `mypy>=2.2`)을 새로 만듦 | `test_every_service_dev_extra_declares_the_mypy_floor_the_code_needs` | `1 failed, 8 passed`, `AssertionError` |
| M10 | `services/extra-svc/pyproject.toml`(dev extra `dev = []`)을 새로 만듦 | 같은 시험 | `1 failed, 8 passed`, `AssertionError` |
| M11 | `services/extra-svc/pyproject.toml`(`[project.optional-dependencies]` 없음)을 새로 만듦 | 같은 시험 | `1 failed, 8 passed`, `KeyError: 'optional-dependencies'` |
| M12 | `services/requirements-dev.txt`에서 `-e ./services/core-lib[dev]` 줄 삭제 | `test_pip_bootstrap_resolves_workspace_projects_together` | `1 failed, 8 passed`, `test_no_reduplication.py:234`(`assert editable == {`)의 `AssertionError` |

## 7. 종료 조건

| # | 조건 | 증거 |
|---|---|---|
| C1 | `git diff --name-only main...`이 이 문서, 3.1 표의 파일, 인수 기록, 그리고 커밋했다면 `.claude/OBJECTIVE.md`뿐이다. | git 출력 |
| C2 | 5.2의 `pip list`가 네 줄 그대로다. | 새 venv 출력 |
| C3 | 개발 데이터베이스를 켠 저장소 루트에서 5.3이 exit 0이고 마지막 줄이 기대와 같다. | 새 venv 출력 |
| C4 | 5.4의 반복문이 `mypy overall exit 0`으로 끝나고 exit 0이며, 5.5의 ruff 둘이 exit 0이다. | 새 venv 출력 |
| C5 | Codex 설계 검토와 코드 리뷰가 Blocking 0이다. | 이 문서 9절, PR 본문 |
| C6 | 6.2의 각 파괴가 표의 검사에 잡혔고 모두 되돌려졌다. | 인수 기록 |

## 8. 결정 사항(사용자 결정 2026-12-03)

| # | 질문 | 결정 | 따르는 것 |
|---|---|---|---|
| D1 | 선언만 바꾸면 `test_pip_bootstrap_resolves_workspace_projects_together`가 실패한다(V8). 시험 파일을 바꿀 것인가 | 3.3 전체를 범위에 넣는다. 기존 시험의 단언 수정과 새 하한 시험 하나다. | 3.1 T1~T3이 구현 대상이다. `.claude/OBJECTIVE.md`의 In scope에 반영되었다. |
| D2 | 범위가 넓어져도 관리자의 기계적 changeset 표시를 유지하는가 | 유지한다. | 4단계는 Haiku 5.5가 3.3의 텍스트를 그대로 옮긴다. 구현 단계에 남는 설계 결정은 없다. |
| D3 | ruff 명령의 범위 | `ruff check services`와 `ruff format --check services`. | 5.5와 `.claude/OBJECTIVE.md`의 완료 조건이 같은 명령을 쓴다. |
| D4 | 저장소 루트 pytest의 데이터베이스 | 새 가상환경으로 개발 데이터베이스(127.0.0.1:55432)를 켠 채 돌린다. 일회용 행 fixture는 `.claude/HARNESS.md` Hard rules의 상시 예외다. | 5.3의 기대값은 5단계에서 실제 실행으로 확인한다. |

## 9. Codex 설계 검토 결과와 조정

검토: `codex exec --sandbox read-only`, 출력 머리글 `model: gpt-6.2-sol`, `reasoning effort: high`. 판정은
"Request changes. 3 Blocking findings."다. 원문은 `<S>/codex-design-review.txt`에 있다.
각 지적은 이 단계에서 코드와 사본으로 직접 확인한 뒤 받거나 거절했다.

| # | 분류 | 지적 요지 | 조치 | 이유 |
|---|---|---|---|---|
| F1 | Blocking | 6.1의 T1~T3 행이 모든 검사가 exit 0이라고 썼지만 V10은 23건 실패다. 개발 데이터베이스로 돌리면 fixture가 행을 쓰고 지운다. 기대값 2541은 검증되지 않았다. | 일부 받음 | T1~T3 행의 서술은 이 설계의 사실 오류였고 내 잘못이다. 행을 고쳐 사본의 23건 실패와 그 원인을 적었다. 데이터베이스 쓰기는 `services/web-api/tests/conftest.py`의 `disposable_run` fixture가 자기 행을 만들고 지우는 것으로 확인했고, 이는 HARNESS.md Hard rules의 상시 예외이므로 일회용 데이터베이스로 옮기라는 제안은 받지 않았다(D4). 기대값이 미검증이라는 점은 받아 5.3에 5단계 기대값으로 명시했다. |
| F2 | Blocking | 5.5의 `services` 경로 ruff가 목표 문서의 경로 없는 명령과 어긋난다. | 결정으로 해소 | 사용자가 `services` 경로를 정했고(D3) `.claude/OBJECTIVE.md`가 같은 명령으로 고쳐졌다. 경로 없는 명령이 `services` 밖 기존 파일로 실패한다는 사실(V12)은 지적과 같다. |
| F3 | Blocking | B1은 범위 결정이 필요하다. 목표 문서가 시험 파일 변경을 범위 밖에 둔다. | 결정으로 해소 | 사용자가 3.3 전체를 승인했고(D1) 기계적 표시를 유지했다(D2). `.claude/OBJECTIVE.md`의 In scope에 시험 파일이 들어갔다. |
| F4 | Non-blocking | M9는 `mypy>=2.2`가 있는 아홉째 프로젝트만 시험한다. 빈 dev extra와 dev extra 없음의 경우가 빠졌다. B1 (나)의 대체 확인은 아홉째 프로젝트를 놓친다. | 받음 | 사본에서 두 경우를 재현했다(V16). 빈 목록은 `AssertionError`, dev extra 없음은 `KeyError`로 둘 다 시험 실패다. 6.1 행과 6.2의 M10·M11로 더했다. D1로 (나)가 선택되지 않아 대체 확인 문단은 지웠다. |
| F5 | Non-blocking | 5.4 반복문 끝의 `echo`가 mypy 실패를 가린다. 2.2가 가장 오래된 작동 판이라는 주장은 #61의 표본 측정에 기댄다. | 받음 | 반복문 서술은 내 잘못이었다. exit 상태를 모아 전달하도록 고쳤고, 사본에 일부러 넣은 오류로 `sh`와 `zsh` 둘 다 exit 1을 확인했다(V17). 검증 중에 zsh에서 `status`가 읽기 전용이라는 문제를 찾아 변수 이름을 `rc`로 정했다. 하한 근거의 범위는 V18과 N9에 적었다. 2.1.0 바로 다음 공개판이 2.2.0이고, 2.1.0 실패와 2.2.0 성공은 backtest-service에서만 측정되었다. 3.3의 docstring은 그 측정에 맞으므로 바꾸지 않았다. |
| F6 | Non-blocking | 3.3의 집합 비교는 같은 고정 줄의 중복을 잡지 않는다. 일부 근거는 측정한 환경에 한정된다. V4와 V6이 mypy 하한을 3.2에 있다고 가리키지만 실제로는 3.1 P1~P8이다. | 일부 받음 | V4·V6의 참조는 내 잘못이었고 3.1 P1~P8로 고쳤다. 환경 한정성은 V4와 V6에 관측 조건으로 적었다. 중복은 거절했다. 다른 판의 중복 줄은 이미 집합에 새 원소로 들어가 실패하고, 똑같은 줄의 중복만 통과하는데, 그 경우 pip 해석 결과가 같고 시험도 통과함을 사본에서 확인했다(V15). 리스트 비교로 바꾸면 줄 순서까지 고정되어 기존 시험의 집합 비교 방식과 어긋나므로 3.3의 텍스트는 그대로 둔다. 이 경우는 6.1에 "잡지 않음"으로 기록했다. |

### 9.1 Codex 재검토

검토: `codex exec --sandbox read-only`, 출력 머리글 `model: gpt-6.2-sol`, `reasoning effort: high`. 판정은
"Request changes. 1 Blocking finding."이다. 원문은 `<S>/codex-design-review-2.txt`에 있다. 여섯 지적을 모두 코드와 사본으로
확인했고 모두 받았다.

| # | 분류 | 지적 요지 | 조치 | 이유 |
|---|---|---|---|---|
| G1 | Blocking | 5.1 step 4의 `git diff --stat`은 이미 수정된 `.claude/OBJECTIVE.md`도 보여 주므로, 3.1 표의 열 파일만 나온다는 기대가 처음부터 틀린다. | 받음 | 내 잘못이다. 지금의 작업 트리에서 `git diff --stat`이 `.claude/OBJECTIVE.md`를 보여 줌을 확인했다(V19). 5.1을 고쳐 worker가 이 문서를 커밋한 뒤 `git status --porcelain --untracked-files=all` 기준선을 저장하고, step 4가 그 기준선과 비교하며, `git diff --stat`에는 3.1 표의 경로를 주게 했다. 5.2의 `git status` 기대도 같은 기준으로 고쳤다. |
| G2 | Non-blocking | 6.1의 해석 충돌 행이 충돌에 exit 0을 기대한다. V11이 M8을 pytest 실행에 넣는다. | 받음 | 둘 다 내 잘못이다. 충돌은 exit 1이고 exit 0은 3.2 내용 그대로의 설치다(V5, V6, V7). 6.1 행을 고쳤고 V11은 M8을 pip 해석(V6)으로 분리했다. |
| G3 | Non-blocking | 5.4 반복문은 `set -e`가 켜져 있으면 첫 실패에서 멈춘다. | 받음 | 이전 반복문이 `set -e`에서 두 셸 모두 `trading-plugins exit 0` 뒤에 멈춤을 사본에서 재현했다. 서브셸을 `if`의 조건 자리에 두도록 고쳤고, `sh`와 `zsh`에서 `set -e`가 있을 때와 없을 때 모두 오류를 넣으면 여덟 서비스를 다 돌고 exit 1, 지우면 exit 0임을 확인했다(V17). |
| G4 | Non-blocking | `.claude/OBJECTIVE.md`의 분류 문단이 의존성 선언만 바뀐다고 쓴다. | 받음 | In scope에 시험 파일 변경이 있으므로 분류 문단에 시험 파일을 더했다. 판정(money-path 아님)은 그대로다. |
| G5 | Non-blocking | P2와 6.1 R2의 mypy 하한 주장이 측정한 범위를 넘는다. | 받음 | #61 설계 V14는 backtest-service 한 곳에서 pydantic 2.13.5로 잰 것이다. P2와 6.1 R2를 그 서비스와 판으로 한정했다. |
| G6 | Non-blocking | 바뀐 시험이 editable 여덟 줄의 단언을 지키는지 보여 주는 파괴가 없다. | 받음 | 사본에서 `-e ./services/core-lib[dev]` 줄을 지우자 `1 failed, 8 passed`(234행 `AssertionError`)였고, 되돌린 뒤 `9 passed`였다. 6.1 행과 6.2 M12로 더했다. |

Codex 세 번째 확인(gpt-6.2-sol, reasoning effort high, 5.1의 기준선 절차에 한정): 차단 사항 G1이 해소되었고 수정이 새 차단 사항을 만들지 않았다. 판정 승인, Blocking 0건.
