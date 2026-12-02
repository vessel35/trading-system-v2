# 이슈 #61 설계: 새 mypy·pydantic에서 실패하는 시험 3건

- 이슈: GitHub issue #61 `[01] QA: mypy와 pydantic 버전이 고정되지 않아 저장소 루트 시험 3건이 실패한다`
- 브랜치: `fix/61-pin-mypy-pydantic`
- 단계: 2(설계). 작성 2026-12-02. 같은 날 Codex 설계 검토(12절)를 반영해 개정했다.
- 이 문서의 모든 수치와 출력은 아래 "확인한 사실" 표의 명령으로 직접 얻었다. 검증용 환경은 모두
  세션 scratch 디렉터리에 새로 만들었고 저장소의 `.venv`와 작업 트리는 읽기만 했다.

## 0. 분류

| 항목 | 판정 | 근거 |
|---|---|---|
| 이 브랜치가 바꾸는 코드 | money-path 아님 | 바뀌는 제품 코드는 `services/backtest-service/backtest_service/config/run_config.py`의 함수 `_money_management_adapter` 본문 하나다. 이 파일은 config 모듈이며 engine, execution, money-management(`core_lib.money_management`), Evidence 모듈 밑에 있지 않다. 나머지 변경은 생성물 `openapi.json`과 시험 하나(6.6)다. |
| 실행 시 동작 | 같다고 판단(검사로) | 바뀐 본문은 같은 `models` 인자로 같은 식 `Annotated[Union[tuple(models)], Field(discriminator="mode")]`을 평가하고, 그 결과를 같은 생성자 `TypeAdapter(...)`에 넘긴다. 다른 점은 결과를 `Any`로 표기한 지역 변수에 한 번 담는 것뿐이고, 함수 안 지역 변수의 표기는 실행 시 평가되지 않는다. 이 동등성은 코드를 읽어 얻은 판단이다. 시험(8.1의 T6, T8~T11)은 그 fixture에서 관측되는 동작이 같음을 보일 뿐이고, 빌드 사이의 객체 동일성이나 모든 의존성 판에서의 동등성을 증명하지는 않는다. |
| 인접성 | 명시 | `_money_management_adapter`는 배포된 정책을 실행 설정에 받아들일지 정하는 경계(4.3의 경로 A)와 기본값 투영(경로 C)에 쓰인다. 바뀌는 것이 정적 표기 하나뿐이므로 money-path로 보지 않는다. Codex 설계 검토도 이 판정을 받아들였다(12절 8번). |
| 고치지 않는 money-path 발견 | 기록만 | mypy 2.2.0 미만에서는 `backtest_service/engine/engine.py` 1449·2275·2282행에 오류가 난다(사실 V14). 이 오류는 이 이슈의 실패 3건과 무관하고, 고치면 engine 모듈을 건드리므로 money-path가 된다. 이 브랜치는 engine을 건드리지 않는다. |

## 1. 지금 잘못된 것

| # | 시험 | 실패 원인(정확한 출력) |
|---|---|---|
| F1 | `services/backtest-service/tests/test_run_config.py::test_the_checked_union_allows_comparing_any_deployed_mode_name` | 시험이 subprocess로 돌린 mypy 출력이 `backtest_service/config/run_config.py:131: error: Argument 1 to "TypeAdapter" has incompatible type "<typing special form>"; expected "TypeForm[Any]"  [arg-type]`이라 `"no issues found"`가 없다. |
| F2 | `services/backtest-service/tests/test_run_config.py::test_the_checked_union_allows_built_in_fields_after_type_narrowing` | F1과 같은 mypy 오류. |
| F3 | `services/web-api/tests/test_openapi.py::test_committed_openapi_matches_application_schema` | `app.openapi()`를 직렬화한 문자열이 커밋된 `apps/web/src/api/openapi.json`과 다르다. 차이는 `Decimal` 문자열 스키마의 `"pattern": "^(?!^[-+.]*$)[+-]?0*\\d*\\.?\\d*$"` 여덟 곳이 새 출력에서 빠진 것뿐이다. |

같은 원인의 부수 증상: 서비스 디렉터리 안의 mypy도 실패한다. `services/backtest-service`에서
`Found 1 error in 1 file (checked 43 source files)`, `services/web-api`에서도 같은 run_config.py:131
오류로 `Found 1 error in 1 file (checked 28 source files)`이다(web-api의 `mypy_path`가
backtest-service를 포함하므로 import를 따라가 같은 줄을 검사한다). 나머지 여섯 서비스의 mypy는 통과한다.

## 2. 확인한 사실

`<S>`는 이 단계의 scratch 디렉터리
`/private/tmp/claude-501/-Users-vincent-Projects-trading-system-v2/e0a15ae4-2164-4502-8f17-b9200471c245/scratchpad`다.
"사본"은 `git archive HEAD`를 `<S>/repo`에 풀고 자체 venv(`<S>/repo/.venv`, 사본에 editable 설치)를 둔 것이다.
V20 이후의 사본 실행은 저장소 `.env`를 파일로 복사하지 않고 `set -a; . /Users/vincent/Projects/trading-system-v2/.env; set +a`로
그 프로세스의 환경 변수에만 올렸다. `web_api/database.py`의 `_repository_env`는 `.env` 파일이 없으면 `os.environ`을 쓴다.

| # | 확인 내용 | 명령(요지) | 결과 |
|---|---|---|---|
| V1 | 기존 `.venv`에서 재현 | `.venv/bin/python -m pytest <F1> <F2> <F3> -q` | `3 failed`. 버전: Python 3.12.16, mypy 2.4.1, pydantic 2.14.3, pydantic_core 2.50.4, fastapi 0.163.2, starlette 1.10.0, typing_extensions 4.16.0. |
| V2 | 새 venv에서 재현(저장소 루트, editable 설치) | `python3.12 -m venv <S>/venv-fresh`; 저장소 루트에서 `<S>/venv-fresh/bin/pip install -r services/requirements-dev.txt`; `<S>/venv-fresh/bin/python -m pytest services -q` | `3 failed, 2536 passed, 64 skipped, 17 deselected`. 실패는 F1·F2·F3뿐. 오늘 해석된 버전: mypy 2.4.1, pydantic 2.14.4, pydantic_core 2.50.5, fastapi 0.165.0, starlette 1.10.0, ruff 0.17.6, pytest 9.2.0. 설치 뒤 `git status --porcelain`는 설치 전과 같다(`*.egg-info`는 ignore 대상). |
| V3 | 사본에서 `.env`도 환경 변수도 없으면 시험 23건이 따로 실패 | 사본에서 같은 방식으로 실행 | `26 failed`. 추가 23건은 `PostgreSQL connection settings are incomplete` 계열이다. |
| V4 | `TypeAdapter.__init__` 서명이 바뀐 판 | `pip download --no-deps pydantic==<v>` 후 `pydantic/type_adapter.py`의 `type:` 줄 비교 | 2.10.6, 2.11.10, 2.12.5, 2.13.5: overload 셋(`type: type[T]`, `type: Any`, `type: Any`). 2.14.0, 2.14.3: overload 없이 `type: TypeForm[T]` 하나(`from typing_extensions import TypeForm`). |
| V5 | mypy 오류가 나는 조합(원래 코드 모양의 probe) | `<S>/mprobe/probe_adapter.py`를 `mypy --strict --warn-unreachable` | pydantic 2.14.3과 mypy 1.14.1·1.15.0·1.16.1·1.17.1·1.18.2: 오류 없음. pydantic 2.14.3과 mypy 1.19.0·1.19.1·1.20.2·2.0.0: `[maybe-unrecognized-str-typeform]`과 `[arg-type]` 두 오류. pydantic 2.14.3·2.14.0과 mypy 2.4.1: `[arg-type]` 한 오류. pydantic 2.13.5와 mypy 1.14.1·2.4.1, pydantic 2.10.6과 mypy 1.14.1: 오류 없음. mypy 2.1.0~2.3.1은 pydantic 2.14와 짝지어 probe하지 않았다. |
| V6 | 같은 probe의 수정 후 모양(`union_form: Any`) | V5와 같은 실행, 같은 파일의 두 번째 함수 | V5의 모든 조합에서 오류 없음. |
| V7 | `Decimal` 스키마의 `pattern`이 나오는 판 | `<S>/probe_decimal.py`(필드 `d: Decimal`의 validation·serialization 스키마) | 2.10.6·2.11.10: pattern 없음. 2.12.5·2.13.0·2.13.5: pattern 있음. 2.14.0·2.14.3: pattern 없음. |
| V8 | 실행 시 `Decimal` 검증은 판과 무관 | V7 probe에서 `TypeAdapter(Decimal).validate_python` | 모든 판에서 `"1e3"` 수용, `" 1.5 "` 수용, `"1_000"` 수용, `"NaN"` 거부, `"+."` 거부. pattern은 문서용이었고 실행 검증과 일치하지도 않았다(pattern은 `1e3`을 거부하지만 검증기는 수용). |
| V9 | openapi.json 차이의 정확한 모양 | 새 스키마를 `<S>`에 쓰고 `diff -u` | 8 hunk, `7 insertions(+), 15 deletions(-)`. pattern이 빠지는 여덟 위치는 6.3에 적었다. 그 밖의 차이는 없다. |
| V10 | 새 스키마는 pydantic 2.14 패치판·fastapi 판과 무관하게 같다 | pydantic 2.14.3·fastapi 0.163.2(`.venv`) 출력과 pydantic 2.14.4·fastapi 0.165.0(`venv-fresh`) 출력 `cmp` | 바이트 단위로 같다. sha256 `14cf3fc71d75c109ba8315dc61e95ff97eb4c7047c95d9d5a572791c4c96c3e6`. 커밋된 파일은 `a20ae715a2a0c38b78047c362388eaae3ddb121089970b0db83531112b7e04bd`. |
| V11 | 커밋된 파일은 pydantic 2.13.5로 바이트 단위 재현된다 | 사본 venv를 pydantic 2.13.5·fastapi 0.165.0으로 바꿔 export 후 `cmp` | 같다. |
| V12 | 생성된 TypeScript 타입은 바뀌지 않는다 | `apps/web/node_modules/.bin/openapi-typescript`(v7.13.0)로 새 openapi.json을 `<S>`에 변환해 `apps/web/src/api/schema.d.ts`와 `cmp` | 같다. 커밋된 openapi.json으로 다시 만든 것도 같다. |
| V13 | openapi.json을 만드는 것 | 파일 읽기 | 생성기는 `services/web-api/scripts/export_openapi.py`(`json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n"`, `--output` 필수). `apps/web/package.json`의 `generate:api`는 `../../.venv/bin/python ../../services/web-api/scripts/export_openapi.py --output src/api/openapi.json && openapi-typescript src/api/openapi.json -o src/api/schema.d.ts`이다. 검사는 `services/web-api/tests/test_openapi.py`가 같은 직렬화로 비교한다. 다른 파일(`vite.config.ts`, `playwright.config.ts`, `test_runs_api.py`, `test_catalog_api.py`)은 실행 중 서버의 `/openapi.json` 엔드포인트를 쓰고 커밋된 파일을 읽지 않는다. |
| V14 | 낮은 mypy에서는 바뀌지 않는 코드에도 오류가 있다 | 원래 코드를 pydantic 2.13.5와 mypy 각 판으로 `services/backtest-service`에서 mypy | mypy 1.20.2·2.0.0·2.1.0: `core_lib/strategy/base.py:245 [arg-type]`, `engine/engine.py:1449·2275·2282 [operator]`로 `Found 4 errors in 2 files`. mypy 1.14.1·1.19.x는 여기에 `tests/test_engine_and_harness.py:2802 [arg-type]`가 더해진다. mypy 2.2.0·2.3.0·2.3.1·2.4.1: `Success`. 결론: 현재 코드는 선언된 하한 `mypy>=1.14`를 지키지 못하고 mypy 2.2.0 이상에서만 깨끗하다. |
| V15 | 의존성 선언 | `git ls-files`, 각 `pyproject.toml` | 잠금 파일이나 constraints 파일이 없다(`apps/web/package-lock.json`만 있다). `services/requirements-dev.txt`는 editable 프로젝트 여덟 줄뿐이고 버전 고정이 없다. 범위 선언: 모든 서비스 `mypy>=1.14`; backtest-service·web-api `pydantic>=2.10`; web-api `fastapi>=0.115`; collector `pydantic-settings>=2.10`. `[tool.uv.sources]`는 있지만 `uv.lock`은 없다. |
| V16 | git 이력 | `git log -S'"pattern": "^(?!' -- apps/web/src/api/openapi.json`, `git log -- apps/web/src/api/openapi.json`, `git log -L127,136:...run_config.py` | pattern은 `125d56c`(2026-07-25)부터 커밋된 openapi.json에 있었다. openapi.json의 마지막 갱신은 `1fbf088`(2026-09-25, PR #47). `_money_management_adapter` 본문은 `bf11154`(2026-08-09) 이후 바뀌지 않았다. `services/requirements-dev.txt`의 마지막 변경은 `4ccb423`(2026-08-08). |
| V17 | 공개일 | `curl https://pypi.org/pypi/<pkg>/json` | 권한 거부로 얻지 못했다. `pip index versions`는 판 목록만 준다(pydantic 최신 2.14.4, mypy 최신 2.4.1). 공개일은 이 설계의 판단 근거로 쓰지 않는다. |
| V18 | 후보 수정의 QA(사본, `.env` 없음) | 사본에 6.2 수정 적용, export로 openapi.json 재생성, 전체 pytest, 서비스별 mypy, ruff | 실패 집합이 V3의 26건에서 F1·F2·F3 셋만 빠진 23건이다. 재생성 결과는 V10의 sha256과 같다. mypy: backtest-service `Success: no issues found in 43 source files`, web-api `Success: no issues found in 28 source files`. `ruff check services` `All checks passed!`, `ruff format --check services` `354 files already formatted`(ruff 0.17.6; 저장소 HEAD에서도 같은 두 출력). |
| V19 | 후보 수정의 판 행렬(사본, 시험 3파일) | `test_run_config.py`, `test_policy_default_freeze.py`, `test_openapi.py` | pydantic 2.14.4·mypy 2.4.1: 49 passed. pydantic 2.14.4·mypy 2.2.0: mypy Success, 49 passed. pydantic 2.13.5·mypy 2.4.1: mypy Success, F3만 실패(재생성한 파일은 pattern이 없으므로 예상대로). pydantic 2.14.0·mypy 1.19.0, pydantic 2.13.5·mypy 1.19.1, pydantic 2.10.6·mypy 1.14.1: mypy가 V14의 기존 오류로 실패하므로 F1·F2가 실패하고, run_config.py에는 오류가 없다. |
| V20 | 후보 수정의 전체 pytest(사본, 환경 변수로 DB 설정, pydantic 2.14.4·mypy 2.4.1·fastapi 0.165.0) | `.venv/bin/python -m pytest services -q` | `2539 passed, 64 skipped, 17 deselected`, exit 0. 사본이 저장소 루트 실행과 같은 결과를 낸다. |
| V21 | 파괴 M4(`Union[tuple(models[:1])]`)의 실제 검출 | V20에 M4만 더해 전체 pytest | `24 failed, 2446 passed, 64 skipped, 17 deselected, 69 errors`, exit 1. 검출 시험은 8.2 M4 행에 적었다. `test_the_selectable_modes_are_the_ones_the_union_accepts`와 `test_turtle_policy_is_discriminated_and_requires_global_risk_sizing`은 통과한다(Codex 관측과 같다). 실행 뒤 run_config.py를 V20 상태로 되돌리고 `cmp`로 확인했다. |
| V22 | 파괴 M3(6.2 본문의 `discriminator="mode"`를 `"kind"`로, 그 한 곳만) | V20에 M3만 더해 전체 pytest | 모듈 import 때 250행 `_MONEY_MANAGEMENT_ADAPTER` 생성이 실패해 `16 errors`(수집 오류), exit 2. 되돌리고 `cmp`로 확인. |
| V23 | 어떤 기존 시험이 어댑터의 거부 분기를 지나는가 | 사본 run_config.py의 295·316·333행 `validate_python` 호출과 187·200·204행 `raise`에 기록 코드를 임시로 넣고 전체 pytest 후 되돌림 | 어댑터가 `ValidationError`를 낸 시험은 `test_runs_api.py::test_a_policy_default_with_the_wrong_mode_or_shape_is_not_projected[resolved1]`(`extra_forbidden`)과 `test_runs_api.py::test_a_declaration_the_policy_refuses_falls_back_to_its_defaults`(`less_than_equal`) 둘뿐이다. `union_tag_invalid`(모르는 mode)는 어느 시험에서도 나지 않았다. 받아들이기 단계의 `raise`는 187행(이름 충돌, 어댑터 호출 전)만 두 충돌 시험에서 났고, 어댑터 비교에 따른 200·204행은 어느 시험에서도 나지 않았다. |
| V24 | 낮은 pydantic에서 재생성된 openapi.json | 사본(재생성 파일) venv를 `pydantic==2.13.5`로 바꿔 `pytest services/web-api/tests/test_openapi.py -q` 후 2.14.4로 복귀 | 2.13.5: `1 failed`, `AssertionError: apps/web/src/api/openapi.json is stale; regenerate it with services/web-api/scripts/export_openapi.py`, exit 1. 2.14.4로 복귀 뒤 `1 passed`. |
| V25 | 계획 시험 T10(6.6) | 사본 `test_run_config.py`에 6.6 텍스트를 넣고 실행 후 되돌림 | 수정된 run_config.py에서 통과. `Field(discriminator=...)`를 뺀 본문에서는 `assert ['literal_err...iteral_error'] == ['union_tag_invalid']`로 실패. T10을 넣은 전체 pytest `2540 passed, 64 skipped, 17 deselected`; ruff check·format 통과(`354 files already formatted`); 두 서비스 mypy `Success`. |
| V26 | 6.4 검사 줄의 exit status | 사본의 openapi.json과 HEAD 파일의 `diff -u` 출력에 6.4의 줄들을 적용 | `grep -c '^-.*"pattern"'`은 `8`, exit 0. 개정 전 마지막 줄 `... \| grep -vc '"type": "string"$'`은 `0`을 출력하고 exit 1. `test "$(...)" = 0` 형태는 exit 0. |

### 2.1 이전에 통과하던 버전: 아는 것과 추론한 것

| 구분 | 내용 | 근거 |
|---|---|---|
| 아는 것 | 2026-09-29 main에서 2,539 passed였다. | 이슈 #61 본문 |
| 아는 것 | 그 환경의 정확한 판은 어디에도 기록되지 않았다. | V15(잠금 파일 없음), 백업 디스크 `/Volumes/BackupDisk`는 이 기계(orca-m1)에 연결돼 있지 않다 |
| 추론 | pydantic은 2.12.0 이상 2.13.5 이하였다. | 커밋된 openapi.json에 pattern이 있다(V16). pattern은 2.12·2.13에서만 나온다(V7). 2.13.5가 파일을 바이트 단위로 재현한다(V11). |
| 추론 | mypy는 2.2.0 이상이었다. | 현재 코드는 mypy 2.2.0 미만에서 V14의 오류를 낸다. 2026-09-29에 2,539건이 통과했다면 F1·F2의 mypy 출력이 `no issues found`였어야 한다. |
| 모름 | mypy의 정확한 판, fastapi의 정확한 판 | pydantic 2.14 미만에서는 mypy 2.2.0 이상 어느 판이든 결과가 같다(V5, V14). |

## 3. 방식 결정

### 3.1 선택지

| 선택지 | 내용 | 새 venv에서 F1·F2·F3 | 장점 | 약점(증거) |
|---|---|---|---|---|
| (a) 고정만 | `pydantic<2.14`(예: `==2.13.5`)를 고정. 코드와 openapi.json은 그대로 | 통과(V5, V11) | 코드 변경 없음 | "이전 판"이 기록이 없어 범위로만 추론된다(2.1). pydantic 2.14의 `TypeForm[T]` 문제를 숨길 뿐 고치지 않으므로 고정을 푸는 순간 같은 실패가 돌아온다. 현재 최신에서 뒤로 물러난다. |
| (b) 코드 수정만 | run_config.py 표기 수정과 openapi.json 재생성 | 통과(V18, V20) | 수정이 pydantic 2.10.6부터 2.14.4까지, mypy 2.2.0부터 2.4.1까지 run_config.py에 오류를 내지 않는다(V6, V19) | openapi.json 비교 시험은 본질적으로 pydantic 판에 매여 있다. 재생성한 파일은 pydantic 2.12·2.13에서 다시 F3로 실패하고(V24), 다음 pydantic·fastapi 판이 출력을 바꾸면 또 실패한다. 고정이 없는 한 새 venv의 녹색은 그날의 해석 결과에 달려 있다. |
| (c) 둘 다, 별도 changeset | changeset A = (b). changeset B = 검증된 판으로 고정 | A만으로 통과, B가 재현성을 더함 | 코드는 새 판에 맞게 옳고, 고정은 "기록된 녹색 판"을 가리킨다 | changeset이 둘이므로 순서와 B의 범위를 정해야 한다(열린 질문). |

### 3.2 결정

**(c)를 권한다. 이 브랜치와 PR은 changeset A만 담는다.** changeset B(고정)는 A가 병합된 뒤 별도
브랜치·PR로 분리한다. 이슈는 고정과 코드 수정을 한 changeset에 섞지 말라고 한다.

| changeset | 담는 것 | 이 브랜치 | 이유 |
|---|---|---|---|
| A | `run_config.py` 표기 수정 1곳, `apps/web/src/api/openapi.json` 재생성, 계획 시험 T10 추가(6.6) | **예** | 새 venv의 녹색에 필요한 최소 변경이다(V20). T10은 4.3의 "모르는 mode" 분기를 지나는 시험이 없어서(V23) 더한다. 고정할 판(2.14 계열)이 녹색이려면 A가 먼저 있어야 한다. |
| B | `services/requirements-dev.txt`에 판 고정 줄 추가(7절) | 아니오, 분리 | 무엇을 어디에 얼마나 고정할지는 사용자 결정이다(열린 질문 Q1~Q3). |

### 3.3 하지 않는 것

| # | 하지 않는 것 | 이유 |
|---|---|---|
| N1 | `# type: ignore[arg-type]` | mypy 1.19 미만이나 pydantic 2.14 미만에서는 오류가 없어 `strict`의 `warn_unused_ignores`가 `unused "type: ignore"`로 실패한다. 판과 무관하게 옳은 수정이 아니다. |
| N2 | `typing_extensions.TypeForm(...)`으로 감싸기 | mypy 1.19 미만은 `TypeForm`을 모르고, 실행 시 런타임 tuple로 만든 union은 여전히 타입 식이 아니다. |
| N3 | `Decimal` 필드에 `WithJsonSchema`나 `json_schema_extra`로 스키마를 직접 박아 pydantic 판과 무관하게 만들기 | `RunConfig.initial_capital`, `RunConfig.cost_values`(run_config.py 379·384행)의 선언을 바꾸게 되어 범위가 넓어지고, fastapi·다른 타입의 출력 변화는 여전히 막지 못한다. |
| N4 | `engine/engine.py`, `core_lib/strategy/base.py`, `tests/test_engine_and_harness.py`의 낮은 mypy 오류(V14) 수정 | 실패 3건과 무관하고 engine은 money-path다. |
| N5 | `pyproject.toml`의 범위 선언 변경 | 하한 조정은 고정과 같은 종류의 결정이라 changeset B의 열린 질문으로 넘긴다(Q3). |
| N6 | 기존 `.venv`에 설치·업그레이드 | OBJECTIVE의 범위 밖. |
| N7 | `npm run generate:api` 실행 | 이 스크립트는 기존 `../../.venv`를 쓴다. 재생성은 새 venv로 export 스크립트를 직접 부른다(6.4). `schema.d.ts`는 바뀌지 않는다(V12). |
| N8 | `apps/web/src/api/schema.d.ts`, `client.ts` 수정 | V12. |
| N9 | 받아들이기 단계의 어댑터 비교 거부(run_config.py 199~204행)에 시험 추가 | 기존 시험이 없는 분기다(V23). 이 변경은 그 비교 로직을 바꾸지 않고, 이름 충돌 검사(184~187행)가 먼저 걸러 내므로 정상 입력으로는 닿기 어렵다. 열린 질문 Q5로 넘긴다. |

## 4. 다이어그램

범례: `<<existing>>` 그대로, `<<changed>>` 이 changeset이 바꿈, `<<new>>` 이 changeset이 더함,
`<<external>>` 서드파티(판에 따라 다름). 이 changeset은 새 타입을 추가하지 않는다. 줄 번호는 HEAD 기준이다.

### 4.1 클래스 다이어그램

```mermaid
classDiagram
    direction LR
    class TypeAdapter~T~ {
        <<external pydantic>>
        +__init__(type: type[T]) pydantic 2.10 to 2.13 overload 1
        +__init__(type: Any) pydantic 2.10 to 2.13 overload 2 and 3
        +__init__(type: TypeForm[T]) pydantic 2.14.0 and later
        +validate_python(object) T
        +json_schema() dict
    }
    class run_config {
        <<module backtest_service.config.run_config>>
        +_money_management_adapter(models: Sequence[type[BaseModel]]) TypeAdapter[Any]  <<changed body, same signature>>
        +_accept_config_model(candidate, accepted) None  <<existing>>
        +_MONEY_MANAGEMENT_ADAPTER: Final  <<existing, line 250>>
        +MoneyManagementConfig  <<existing, lines 270-278, not built by the adapter>>
        +validate_money_management_config(value) dict  <<existing, line 293>>
        +freeze_money_management_config(value, expected_mode) str  <<existing, line 301>>
        +RunConfig.money_management: MoneyManagementConfig  <<existing, line 390>>
        +RunConfig.initial_capital: Decimal  <<existing>>
        +RunConfig.cost_values: dict[str, Decimal]  <<existing>>
    }
    class repository {
        <<existing module web_api.repository>>
        +_freeze_money_management_defaults(policies, modes) Mapping[str, str]
        +_declared_money_management_json(mode, declared_json) str or None
    }
    class DeployedMoneyManagementConfig {
        <<existing, TYPE_CHECKING only>>
        +mode: str
    }
    class export_openapi {
        <<existing script services/web-api/scripts/export_openapi.py>>
        +main() None
    }
    class openapi_json {
        <<changed artifact apps/web/src/api/openapi.json>>
        Decimal string schema without pattern (8 places)
    }
    class test_run_config {
        <<existing services/backtest-service/tests/test_run_config.py>>
        +test_the_runtime_adapter_refuses_a_mode_outside_the_union()  <<new, T10>>
    }
    run_config ..> TypeAdapter : constructs
    run_config ..> DeployedMoneyManagementConfig : checker stand-in, unchanged
    repository ..> run_config : freeze_money_management_config
    test_run_config ..> run_config : validate_money_management_config
    export_openapi ..> openapi_json : writes
```

### 4.2 시퀀스 다이어그램: mypy 시험 경로(F1, F2와 서비스 mypy)

```mermaid
sequenceDiagram
    autonumber
    participant T as test_run_config.py::_check_with_mypy <<existing>>
    participant M as mypy subprocess, sys.executable -m mypy <<external>>
    participant RC as run_config.py::_money_management_adapter <<changed>>
    participant PT as pydantic TypeAdapter.__init__ signature <<external>>
    T->>T: write probe_name.py into tmp_path
    T->>M: --config-file services/backtest-service/pyproject.toml probe
    M->>RC: follow import backtest_service.config
    alt before change, pydantic 2.14.0 or later, mypy 1.19.0 to 2.0.0 (V5)
        RC->>PT: argument type is typing special form
        PT-->>M: parameter TypeForm[T]
        M-->>T: two diagnostics at run_config.py, maybe-unrecognized-str-typeform and arg-type
        T-->>T: assert no issues found fails (F1, F2)
    else before change, pydantic 2.14.0 or later, mypy 2.4.1 (V1, V5)
        RC->>PT: argument type is typing special form
        PT-->>M: parameter TypeForm[T]
        M-->>T: run_config.py:131 arg-type, Found 1 error
        T-->>T: assert no issues found fails (F1, F2)
    else after change, mypy 2.2.0 or later (V19)
        RC->>PT: argument type Any (union_form: Any)
        PT-->>M: Any is compatible with TypeForm[T] and with the overloads
        M-->>T: no error in any file
        T-->>T: F1, F2 pass
    else after change, mypy below 2.2.0 (V14, V19)
        RC->>PT: argument type Any
        M-->>T: no error in run_config.py, but V14 errors in engine.py and base.py
        T-->>T: F1, F2 still fail for reasons outside this change
    end
    Note over T,M: T3 asserts only that stdout contains has no attribute, so it passes with or without other diagnostics
```

### 4.3 시퀀스 다이어그램: 어댑터를 실제로 쓰는 경로(실행 시 동작이 같음을 보이기 위한 경로)

`RunConfig.money_management`(390행)는 별도의 `MoneyManagementConfig`(275~278행,
`Annotated[Union[_MONEY_MANAGEMENT_MODELS], Field(discriminator="mode")]`)로 pydantic 모델 검증을 거치며,
`_money_management_adapter`를 부르지 않는다. 이 changeset은 그 경로를 건드리지 않는다. 어댑터의 호출자는 아래 세 경로뿐이다.

```mermaid
sequenceDiagram
    autonumber
    participant IMP as import run_config <<existing>>
    participant DEP as _deployed_money_management_models <<existing>>
    participant ACC as _accept_config_model <<existing>>
    participant RC as _money_management_adapter <<changed, static type only>>
    participant TA as pydantic TypeAdapter <<external>>
    participant REPO as web_api.repository <<existing>>
    participant FZ as freeze_money_management_config <<existing>>
    Note over IMP,TA: Path A, schema admission, run_config.py lines 189 and 191
    IMP->>DEP: build _MONEY_MANAGEMENT_MODELS (line 248)
    loop each registered mode except manual and turtle
        DEP->>ACC: _accept_config_model(candidate, accepted)
        ACC->>ACC: component name collision check (lines 184-187, before the adapter)
        ACC->>RC: _money_management_adapter(accepted) and (complete)
        RC->>TA: TypeAdapter(union_form)
        TA-->>ACC: json_schema() before and after
        alt every mode maps to its own arm and accepted arms are unchanged
            ACC-->>DEP: return, candidate appended
        else mapping or accepted arm differs (lines 199-204)
            ACC-->>DEP: ValueError, mode logged and skipped (line 233)
        end
    end
    Note over IMP,TA: Path B, module adapter, line 250
    IMP->>RC: _MONEY_MANAGEMENT_ADAPTER = _money_management_adapter(_MONEY_MANAGEMENT_MODELS)
    RC->>TA: TypeAdapter(union_form)
    Note over REPO,TA: Path C, default projection, lines 295, 316 and 333
    REPO->>FZ: from _freeze_money_management_defaults (repository.py line 203) or _declared_money_management_json (line 251)
    FZ->>TA: _MONEY_MANAGEMENT_ADAPTER.validate_python(dict(value))
    alt known tag with valid fields
        TA-->>FZ: config model, then mode check, JSON round trip, second validate_python (line 333)
        FZ-->>REPO: strict JSON text
    else unknown tag
        TA-->>FZ: ValidationError union_tag_invalid
        FZ-->>REPO: raised, caller logs it and keeps no default or the base default
    else known tag with an invalid field
        TA-->>FZ: ValidationError such as extra_forbidden or less_than_equal
        FZ-->>REPO: raised, caller logs it and keeps no default or the base default
    end
    Note over FZ,TA: validate_money_management_config (line 295) runs the same validate_python and is called only by tests
```

### 4.4 시퀀스 다이어그램: openapi.json 재생성과 비교(F3)

```mermaid
sequenceDiagram
    autonumber
    participant W as worker shell (repository root)
    participant P as SCRATCH/venv/bin/python (new environment)
    participant E as export_openapi.py <<existing>>
    participant APP as web_api.main.app.openapi() <<existing>>
    participant F as apps/web/src/api/openapi.json <<changed>>
    participant TO as test_openapi.py <<existing>>
    W->>P: services/web-api/scripts/export_openapi.py --output apps/web/src/api/openapi.json
    P->>E: main()
    E->>APP: openapi()
    APP-->>E: dict (pydantic 2.14: Decimal string has no pattern)
    E->>F: json.dumps(..., ensure_ascii=False, indent=2) + newline
    W->>TO: pytest
    TO->>APP: openapi()
    TO->>F: read_text
    alt same pydantic schema generation as export
        TO-->>W: pass
    else pydantic 2.12 or 2.13 installed
        TO-->>W: fail, apps/web/src/api/openapi.json is stale (expected, V24, see Q1)
    end
```

### 4.5 흐름도

코드에 새 분기나 결정이 없다. **no new decision; 코드 흐름도는 필요 없다.** 아래는 구현자(4단계)가
따를 절차의 activity 흐름도다. 코드가 아니라 작업 순서와 중단 조건을 고정하려고 둔다. 각 중단점의 확인 명령은 8.3에 있다.

```mermaid
flowchart TD
    A["Start stage 4 on fix/61-pin-mypy-pydantic after the design commit"] --> A1["Save git status --porcelain --untracked-files=all as B0"]
    A1 --> B["Create SCRATCH/venv with python3.12 and install services/requirements-dev.txt from repository root"]
    B --> C["Record pip freeze --exclude-editable to SCRATCH/venv-freeze.txt"]
    C --> D{"pydantic 2.14.0 or later and mypy 2.2.0 or later resolved?"}
    D -- no --> STOP1[Stop and report: resolution differs from design assumption]
    D -- yes --> E[Baseline pytest services -q with SCRATCH/venv]
    E --> F{exactly F1, F2, F3 fail?}
    F -- no --> STOP2[Stop and report the different failure set]
    F -- yes --> G[Edit run_config.py lines 130-135 as in 6.2]
    G --> G2[Add planned test T10 to test_run_config.py as in 6.6]
    G2 --> H[Run export_openapi.py with SCRATCH/venv into apps/web/src/api/openapi.json]
    H --> I{openapi.json diff is only the 8 pattern removals of 6.3?}
    I -- no --> STOP3[Stop: schema drift beyond the design, return to stage 2]
    I -- yes --> J[QA commands of section 9 with SCRATCH/venv]
    J --> K{all expected outputs match?}
    K -- no --> STOP4[Stop and report, escalation rule of HARNESS applies]
    K -- yes --> L[Hand over to stage 5]
```

## 5. 불변식

| # | 불변식 | 확인 방법 |
|---|---|---|
| I1 | `TypeAdapter`에 넘기는 실행 시 객체는 바뀌기 전과 같은 식과 같은 인자로 만든다. | 6.2의 전후 비교(식 텍스트 동일, 변수에 담는 것만 다름) |
| I2 | `_money_management_adapter`의 서명과 반환 타입 `TypeAdapter[Any]`는 그대로다. | 6.2 |
| I3 | `TYPE_CHECKING` 아래의 `DeployedMoneyManagementConfig`와 두 `MoneyManagementConfig` 정의는 바뀌지 않는다. | run_config.py의 `git diff`가 HEAD 130~135행 밖을 건드리지 않음 |
| I4 | openapi.json의 차이는 6.3의 여덟 줄 삭제와 일곱 줄 쉼표 변경뿐이다. | 6.4의 검사 |
| I5 | `apps/web/src/api/schema.d.ts`는 바뀌지 않는다. | 9.4 |

## 6. changeset A 상세

### 6.1 바뀌는 파일

| 파일 | 바뀌는 줄(HEAD 기준) | 종류 | 바뀐 뒤 줄 |
|---|---|---|---|
| `services/backtest-service/backtest_service/config/run_config.py` | 130~135(함수 `_money_management_adapter` 본문 여섯 줄) | 손으로 수정 | 130~137(여덟 줄) |
| `services/backtest-service/tests/test_run_config.py` | 19행 뒤에 import 한 줄, 497행(파일 끝) 뒤에 시험 하나 | 손으로 추가(6.6) | 20행, 499~505행(앞의 빈 줄 둘 포함) |
| `apps/web/src/api/openapi.json` | 96·97, 145·146, 7110, 7151·7152, 8049·8050, 8098·8099, 9400·9401, 9449·9450 | 생성(6.4) | 같은 위치에서 `pattern` 줄 삭제 |

그 밖의 파일은 바뀌지 않는다. **이 설계 문서는 worker가 4단계 시작 전에 자기만의 커밋으로 먼저 커밋한다.**
코드 changeset의 커밋에는 넣지 않는다(`docs/design-revision-log.md`의 "설계 문서 개정은 코드 변경과 같은 커밋에 담지 않는다"와 같은 취지).

### 6.2 run_config.py 전후

HEAD(`services/backtest-service/backtest_service/config/run_config.py` 128~135행):

```python
def _money_management_adapter(models: Sequence[type[BaseModel]]) -> TypeAdapter[Any]:
    """Build the runtime discriminated union for exactly these models."""
    return TypeAdapter(
        Annotated[
            Union[tuple(models)],  # noqa: UP007 - assembled from a runtime tuple
            Field(discriminator="mode"),
        ]
    )
```

바뀐 뒤(128~137행). V18~V20에서 이 텍스트 그대로 검증했다:

```python
def _money_management_adapter(models: Sequence[type[BaseModel]]) -> TypeAdapter[Any]:
    """Build the runtime discriminated union for exactly these models."""
    # The union is assembled from a runtime tuple, so no type checker can read it
    # as a type expression. Typing the value as ``Any`` keeps TypeAdapter's
    # ``TypeForm[T]`` parameter (pydantic 2.14) from refusing it.
    union_form: Any = Annotated[
        Union[tuple(models)],  # noqa: UP007 - assembled from a runtime tuple
        Field(discriminator="mode"),
    ]
    return TypeAdapter(union_form)
```

import 변경 없음(`Any`, `Annotated`, `Union`, `Field`, `TypeAdapter`는 이미 14·24·27행에서 import).

### 6.3 타입 식 전후

| 판 조합 | 바뀌기 전 인자의 정적 타입 | 매개변수 | mypy 결과(전) | 바뀐 뒤 인자의 정적 타입 | mypy 결과(후) |
|---|---|---|---|---|---|
| pydantic 2.10~2.13, 모든 mypy | `<typing special form>` | overload `type[T]` 불일치, `Any` 일치 | 오류 없음 | `Any` | 오류 없음(V6, V19) |
| pydantic ≥2.14.0, mypy 1.14~1.18 | `<typing special form>` | `TypeForm[T]`(mypy가 TypeForm을 특별 취급하지 않음) | 오류 없음 | `Any` | 오류 없음(V6) |
| pydantic ≥2.14.0, mypy 1.19.0~2.0.0 | `<typing special form>` | `TypeForm[T]` | `[maybe-unrecognized-str-typeform]`와 `[arg-type]` | `Any` | 오류 없음(V6) |
| pydantic ≥2.14.0, mypy 2.4.1 | `<typing special form>` | `TypeForm[T]` | `[arg-type]` | `Any` | 오류 없음(V6, V18) |

규칙: `Any`는 모든 매개변수 타입과 호환되므로 `T`는 `Any`로 추론되고, 반환 선언 `TypeAdapter[Any]`와 맞는다.
`cast`를 쓰지 않으므로 `warn_redundant_casts`와 무관하다. 두 서비스의 mypy 설정은 `disallow_any_explicit`를 켜지 않는다(12절 9번).

openapi.json에서 pattern이 빠지는 여덟 위치(JSON 경로):

| # | 경로 |
|---|---|
| 1 | `paths./api/v1/run-config:validate.post.requestBody.content.application/json.schema.properties.initial_capital.anyOf[1]` |
| 2 | `paths./api/v1/run-config:validate.post.requestBody.content.application/json.schema.properties.cost_values.additionalProperties.anyOf[1]` |
| 3 | `components.schemas.RunConfig.properties.initial_capital` |
| 4 | `components.schemas.RunConfig.properties.cost_values.additionalProperties` |
| 5 | `components.schemas.RunSubmission.properties.config.properties.initial_capital.anyOf[1]` |
| 6 | `components.schemas.RunSubmission.properties.config.properties.cost_values.additionalProperties.anyOf[1]` |
| 7 | `components.schemas.SweepSubmission.properties.config.properties.initial_capital.anyOf[1]` |
| 8 | `components.schemas.SweepSubmission.properties.config.properties.cost_values.additionalProperties.anyOf[1]` |

여덟 곳 모두 삭제되는 줄은 `"pattern": "^(?!^[-+.]*$)[+-]?0*\\d*\\.?\\d*$"`이고, 그중 일곱 곳은 앞 줄
`"type": "string",`의 끝 쉼표가 없어진다(3번은 `"title"`이 뒤에 남아 쉼표가 유지된다).

### 6.4 openapi.json 재생성 절차(정확한 명령)

각 줄은 성공일 때 exit 0이다(V26).

```sh
# 저장소 루트에서. SCRATCH는 worker 세션의 scratch 디렉터리.
cd /Users/vincent/Projects/trading-system-v2
"$SCRATCH/venv/bin/python" services/web-api/scripts/export_openapi.py --output apps/web/src/api/openapi.json
test "$(git diff --numstat -- apps/web/src/api/openapi.json)" = "$(printf '7\t15\tapps/web/src/api/openapi.json')"
test "$(git diff -- apps/web/src/api/openapi.json | grep -c '^-.*"pattern"')" = 8
test "$(git diff -- apps/web/src/api/openapi.json | grep '^+' | grep -v '^+++' | grep -vc '"type": "string"$')" = 0
test "$(shasum -a 256 apps/web/src/api/openapi.json | cut -d' ' -f1)" = 14cf3fc71d75c109ba8315dc61e95ff97eb4c7047c95d9d5a572791c4c96c3e6
```

sha256은 결과 파일이 V10과 바이트 단위로 같은지만 알려 주고, 어떤 의존성이나 입력이 달라졌는지는 알려 주지 않는다.
sha256이 다르면 위의 세 diff 검사가 차이의 위치를 보여 준다. diff가 6.3의 여덟 위치뿐이 아니면 4.5의 STOP3으로 멈추고,
어느 판이 달랐는지는 `$SCRATCH/venv-freeze.txt`와 V2의 판 목록을 비교해 보고에 적는다.

### 6.5 의사 코드(구현 전체)

```text
precondition: branch == fix/61-pin-mypy-pydantic
precondition: this design document is already committed in its own commit
precondition: B0 = output of git status --porcelain --untracked-files=all
              B0 has no entry under services/, apps/ or docs/ (expected today: " M .claude/OBJECTIVE.md" and "?? .env.bak-m4pro")
step 1: replace run_config.py lines 130..135 with the 8 body lines of 6.2 (lines 130..137 after)
step 2: add the import line and the test of 6.6 to services/backtest-service/tests/test_run_config.py
step 3: run 6.4 export and checks with SCRATCH/venv
step 4: assert git status --porcelain --untracked-files=all == B0 plus exactly
        " M apps/web/src/api/openapi.json"
        " M services/backtest-service/backtest_service/config/run_config.py"
        " M services/backtest-service/tests/test_run_config.py"
step 5: run section 9 commands, every expected output must match
postcondition: no other file changed, no install into .venv
```

### 6.6 계획 시험 T10

`services/backtest-service/tests/test_run_config.py`의 `from backtest_service.config.run_config import (...)`
목록(17~20행)에 `validate_money_management_config,`를 `_deployed_money_management_models,` 다음 줄로 더하고,
파일 끝에 아래 시험을 더한다. V25에서 이 텍스트 그대로 검증했다.

```python
def test_the_runtime_adapter_refuses_a_mode_outside_the_union() -> None:
    """A tag no arm carries is refused by the discriminator, not by an arm's own fields."""
    with pytest.raises(ValidationError) as caught:
        validate_money_management_config({"mode": "not-in-the-run-union"})
    assert [error["type"] for error in caught.value.errors()] == ["union_tag_invalid"]
```

## 7. changeset B(분리, 이 브랜치에 넣지 않음, 사용자 결정 대기)

A가 병합된 뒤의 제안. 판 문자열은 V2·V20에서 녹색을 확인한 오늘의 해석 결과다.

| 파일 | 추가할 줄(제안) | 근거 |
|---|---|---|
| `services/requirements-dev.txt` | `mypy==2.4.1` | F1·F2의 결과와 서비스 mypy가 mypy 판에 매여 있다(V5, V14). |
| `services/requirements-dev.txt` | `pydantic==2.14.4` | F3가 pydantic 판에 매여 있다(V7, V24). pydantic 2.14.4는 `pydantic-core==2.50.5`를 스스로 고정한다(`importlib.metadata.requires('pydantic')`). |
| `services/requirements-dev.txt` | `fastapi==0.165.0` | openapi.json은 fastapi도 만든다. 이번 차이에는 관여하지 않았지만(V10) 같은 위험이 있다. |

B의 범위(세 패키지만인지, 전체 `pip freeze` constraints 파일인지), 위치, 하한 조정은 열린 질문이다.

## 8. 시험 계획

### 8.1 경로·분기와 시험

| # | 경로·분기 | 시험(또는 명령) | 바뀌기 전(새 venv) | 바뀐 뒤 기대 |
|---|---|---|---|---|
| T1 | 4.2 `after change, mypy 2.2.0 or later`, 문자열 비교 | `test_run_config.py::test_the_checked_union_allows_comparing_any_deployed_mode_name` | FAIL | PASS |
| T2 | 4.2 `after change, mypy 2.2.0 or later`, isinstance 좁히기 | `test_run_config.py::test_the_checked_union_allows_built_in_fields_after_type_narrowing` | FAIL | PASS |
| T3 | 4.2 Note, stand-in이 여전히 위험한 접근을 거부 | `test_run_config.py::test_the_checked_union_refuses_an_unconditional_built_in_field_access` | PASS(`has no attribute`가 `[arg-type]`과 함께 나옴) | PASS(`has no attribute`만) |
| T4 | 4.4 `same pydantic` 분기 | `test_openapi.py::test_committed_openapi_matches_application_schema` | FAIL | PASS |
| T5 | 4.4 `pydantic 2.12 or 2.13 installed` 분기. **절차 확인(수동)**, 9절 QA에는 넣지 않는다 | 8.4의 명령 | — | `1 failed`, `apps/web/src/api/openapi.json is stale; regenerate it with services/web-api/scripts/export_openapi.py`, exit 1(V24) |
| T6 | 4.3 경로 A, 받아들임 | `test_run_config.py`의 `test_a_generated_arm_name_collision_skips_only_the_later_policy`, `test_a_nested_schema_name_collision_skips_only_the_later_policy`(첫 정책이 어댑터 비교를 통과해 남아야 한다) | PASS | PASS |
| T7 | 4.3 경로 A, 어댑터 비교에 따른 거부(199~204행) | 기존 시험 없음(V23). 이 변경이 바꾸지 않는 분기라 시험을 더하지 않는다(N9, Q5) | — | — |
| T8 | 4.3 경로 B와 경로 C의 `known tag with valid fields` | `services/web-api/tests/test_policy_default_freeze.py` 여섯 함수(수집 20건). 그중 넷(`test_fixed_policy_hooks_run_during_freeze_and_not_during_two_responses`, `test_each_default_phase_fault_removes_only_that_default`, `test_required_setting_without_a_default_leaves_the_mode_without_a_default`, `test_non_finite_json_is_rejected_without_removing_the_selectable_mode`)은 `_adapter_for`(91행)로 `_money_management_adapter`를 직접 부른다. 또 `test_runs_api.py::test_a_mode_default_comes_from_the_policy_rather_than_a_manual_shaped_dict`(521행)는 실제 `_MONEY_MANAGEMENT_ADAPTER`로 turtle 기본값을 얼린다 | PASS | PASS |
| T9 | 4.3 경로 C, `known tag with an invalid field` | `test_runs_api.py::test_a_policy_default_with_the_wrong_mode_or_shape_is_not_projected[resolved1]`(646행, `extra_forbidden`), `test_runs_api.py::test_a_declaration_the_policy_refuses_falls_back_to_its_defaults`(602행, `less_than_equal`) | PASS | PASS |
| T10 | 4.3 경로 C, `unknown tag` | **계획 시험** `test_run_config.py::test_the_runtime_adapter_refuses_a_mode_outside_the_union`(6.6) | 없음 | PASS |
| T11 | 4.3 머리말, 어댑터를 쓰지 않는 `RunConfig.money_management` 경로(바뀌지 않음) | `test_run_config.py`의 `test_turtle_policy_is_discriminated_and_requires_global_risk_sizing`, `test_vessel_legacy_money_fields_normalize_to_manual_policy`, `test_the_selectable_modes_are_the_ones_the_union_accepts` | PASS | PASS |
| T12 | 서비스 mypy(backtest-service) | 9.2 | `Found 1 error in 1 file (checked 43 source files)` | `Success: no issues found in 43 source files` |
| T13 | 서비스 mypy(web-api, import로 run_config.py 검사) | 9.2 | `Found 1 error in 1 file (checked 28 source files)` | `Success: no issues found in 28 source files` |
| T14 | 전체 회귀 | 9.1 | `3 failed, 2536 passed, 64 skipped, 17 deselected` | `2540 passed, 64 skipped, 17 deselected`, exit 0(V25) |
| T15 | lint·format | 9.3 | 통과 | `All checks passed!`, `354 files already formatted` |
| T16 | 생성 TypeScript 불변(I5) | 9.4 | — | `cmp` 출력 없음, exit 0 |
| T17 | 웹 시험·타입 검사(openapi.json이 apps/web 아래에서 바뀜) | 9.5 | — | 둘 다 exit 0 |

### 8.2 7단계(인수 시험)에 쓸 의도적 파괴

| # | 파괴(6.2의 바뀐 본문에서) | 잡는 시험 | 근거 |
|---|---|---|---|
| M1 | `union_form: Any`에서 `: Any` 제거 | T1, T2, T12, T13 | 바뀌기 전 상태와 같은 정적 타입(V1) |
| M2 | openapi.json에 pattern 한 줄을 되살림 | T4 | `generated == committed` 비교 |
| M3 | `Field(discriminator="mode")`를 `Field(discriminator="kind")`로(이 함수 안 한 곳만) | 모듈 import 실패로 `services` 아래 16개 시험 모듈 수집 오류, pytest exit 2 | V22 |
| M4 | `Union[tuple(models)]`를 `Union[tuple(models[:1])]`로 | `test_run_config.py`의 두 충돌 시험(T6)과 `test_a_factory_default_stays_optional_in_the_generated_model`, `test_a_policy_with_no_expressible_schema_is_skipped_not_raised`; `test_policy_default_freeze.py::test_fixed_policy_hooks_run_during_freeze_and_not_during_two_responses`; `test_runs_api.py::test_a_mode_default_comes_from_the_policy_rather_than_a_manual_shaped_dict`(T8); `test_deployed_policy_validation.py`, `test_deployed_policy_ranges.py`, `test_strategy_contract_engine_layer.py`의 시험들. 모두 24 failed, 69 errors. `test_the_selectable_modes_are_the_ones_the_union_accepts`와 Turtle 판별 시험은 잡지 못한다 | V21 |
| M5 | `Annotated[..., Field(discriminator="mode")]`를 벗기고 `Union[tuple(models)]`만 넘김 | T10(`literal_error`가 나와 `union_tag_invalid` 단언 실패) | V25 |

### 8.3 절차 확인: 흐름도 중단점

아래는 자동 시험이 아니라 구현자가 실행하고 출력으로 판단하는 **절차 확인**이다.

| 중단점 | 확인 명령 | 통과 조건 | 통과하지 못하면 |
|---|---|---|---|
| STOP1 | `grep -iE '^(mypy\|pydantic)==' "$SCRATCH/venv-freeze.txt"` | pydantic이 2.14.0 이상이고 mypy가 2.2.0 이상이다 | 코드를 건드리지 않고 멈춘다. 해석된 판 목록을 worker에 보고하고, worker는 2단계로 돌아가 설계 가정을 고친다. |
| STOP2 | `"$SCRATCH/venv/bin/python" -m pytest services -q -p no:cacheprovider \| grep '^FAILED'` | 정확히 F1·F2·F3 세 줄이다 | 코드를 건드리지 않고 멈춘다. 실패 목록을 그대로 보고한다. |
| STOP3 | 6.4의 `test` 줄 넷 | 넷 모두 exit 0 | 생성된 openapi.json을 커밋하지 않고 멈춘다. diff와 `venv-freeze.txt`를 보고하고 2단계로 돌아간다. |
| STOP4 | 9.1~9.5의 명령 | 9절의 기대 출력과 모두 같다 | 멈추고 다른 출력을 보고한다. HARNESS의 상향 규칙(결과가 예상과 다르면 한 단계 위 모델)을 따른다. |

### 8.4 T5의 명령(절차 확인)

```sh
cd /Users/vincent/Projects/trading-system-v2
/Users/vincent/.local/bin/python3.12 -m venv "$SCRATCH/venv-old"
"$SCRATCH/venv-old/bin/pip" install -r services/requirements-dev.txt "pydantic==2.13.5"
"$SCRATCH/venv-old/bin/python" -m pytest services/web-api/tests/test_openapi.py -q -p no:cacheprovider
```

기대: 재생성한 openapi.json이 있는 작업 트리에서 `1 failed`, 메시지
`AssertionError: apps/web/src/api/openapi.json is stale; regenerate it with services/web-api/scripts/export_openapi.py`, exit 1.
이 결과는 4.4의 낮은 pydantic 분기가 설계대로 실패함을 보이는 기록이며 녹색 조건이 아니다(Q1).

## 9. 검증 명령과 기대 출력

모든 명령은 worker의 scratch 디렉터리 `$SCRATCH`에 새로 만든 `$SCRATCH/venv`로 저장소 루트에서 돌린다.
기존 `.venv`의 결과는 완료 증거가 아니다.

### 9.0 환경 만들기

```sh
cd /Users/vincent/Projects/trading-system-v2
/Users/vincent/.local/bin/python3.12 -m venv "$SCRATCH/venv"
"$SCRATCH/venv/bin/pip" install -r services/requirements-dev.txt
"$SCRATCH/venv/bin/pip" freeze --exclude-editable > "$SCRATCH/venv-freeze.txt"
grep -iE '^(mypy|pydantic|pydantic_core|fastapi|ruff|pytest)==' "$SCRATCH/venv-freeze.txt"
git status --porcelain --untracked-files=all
```

기대: 설치 exit 0. 판은 mypy 2.4.1, pydantic 2.14.4, pydantic_core 2.50.5, fastapi 0.165.0, ruff 0.17.6,
pytest 9.2.0(2026-12-02 해석 기준; 다르면 기록하고 8.3의 STOP1 판단을 따른다). `git status`는 B0와 같다.
저장소 루트에서 editable 설치를 하므로 `web_api/database.py`가 저장소의 `.env`를 읽는다(V3).

### 9.1 pytest

```sh
"$SCRATCH/venv/bin/python" -m pytest services -q
```

| 시점 | 기대 마지막 줄 | exit |
|---|---|---|
| 바뀌기 전 | `3 failed, 2536 passed, 64 skipped, 17 deselected, 1 warning in ...` | 1 |
| 바뀐 뒤(T10 포함) | `2540 passed, 64 skipped, 17 deselected, 1 warning in ...` | 0 |

### 9.2 mypy(서비스 디렉터리 안에서)

```sh
(cd services/backtest-service && "$SCRATCH/venv/bin/mypy")
(cd services/web-api && "$SCRATCH/venv/bin/mypy")
```

기대(바뀐 뒤): `Success: no issues found in 43 source files`, `Success: no issues found in 28 source files`, 각각 exit 0.

### 9.3 ruff

```sh
"$SCRATCH/venv/bin/ruff" check services
"$SCRATCH/venv/bin/ruff" format --check services
```

기대: `All checks passed!`, `354 files already formatted`, 각각 exit 0.

### 9.4 생성 TypeScript 불변

```sh
(cd apps/web && node_modules/.bin/openapi-typescript src/api/openapi.json -o "$SCRATCH/schema.check.d.ts" && cmp "$SCRATCH/schema.check.d.ts" src/api/schema.d.ts)
```

기대: `cmp` 출력 없음, exit 0.

### 9.5 웹

```sh
(cd apps/web && npm test && npm run typecheck)
```

기대: 둘 다 exit 0. 이 단계에서 실행하지 않았다. openapi.json을 읽는 웹 코드가 없고(V13)
`schema.d.ts`가 같으므로(V12) 결과가 바뀔 이유가 없지만, 하네스 규칙상 웹 아래 파일이 바뀌므로 돌린다.

## 10. 종료 조건

| # | 조건 | 증거 |
|---|---|---|
| C1 | 4단계가 끝났을 때 `git status --porcelain --untracked-files=all`이 B0에 6.5 step 4의 세 줄을 더한 것과 같다. 커밋 뒤에는 `git diff --name-only main...`이 이 문서(자기 커밋), `run_config.py`, `test_run_config.py`, `openapi.json`, 인수 기록, 그리고 OBJECTIVE.md를 커밋했다면 그것뿐이다. | git 출력 |
| C2 | 9.1 바뀐 뒤 기대와 같다(exit 0). | 새 venv 출력 |
| C3 | 9.2·9.3·9.4·9.5가 기대와 같다. | 새 venv 출력 |
| C4 | 6.4의 `test` 줄 넷이 모두 exit 0이다. | 셸 출력 |
| C5 | Codex 설계 검토와 코드 리뷰가 Blocking 0. | 이 문서 12절, PR 본문 |
| C6 | 인수 시험의 각 파괴(M1~M5 등)가 8.2의 시험에 잡혔고 모두 되돌려졌다. | 인수 기록 |

## 11. 열린 질문(사용자 결정)

| # | 질문 | 선택지 | 이 설계의 권고 |
|---|---|---|---|
| Q1 | changeset B(판 고정)를 할 것인가 | (가) 한다 (나) 하지 않는다 | (가). 고정이 없으면 F3는 다음 pydantic·fastapi 판에서 다시 실패할 수 있다(V7, V24). |
| Q2 | B의 범위와 위치 | (가) `services/requirements-dev.txt`에 mypy·pydantic·fastapi 세 줄 (나) 전체 `pip freeze`를 담은 constraints 파일을 새로 두고 requirements-dev.txt에서 `-c`로 참조 (다) uv로 옮겨 `uv.lock` | (가)가 가장 작다. (나)·(다)는 재현성이 높지만 범위가 크다. |
| Q3 | 선언된 하한 `mypy>=1.14`를 고칠 것인가 | (가) 모든 서비스 `pyproject.toml`의 dev 하한을 `mypy>=2.2`로 (나) 그대로 | 현재 코드는 mypy 2.2.0 미만에서 깨끗하지 않다(V14). 고친다면 B에 넣고, A에는 넣지 않는다. pydantic 하한 `>=2.10`은 A 뒤에도 run_config.py 기준으로 지켜진다(V19). 다만 F3는 2.12·2.13에서 실패한다. |
| Q4 | 이슈 #61을 A의 병합으로 닫을 것인가 | (가) A로 닫고 B는 새 이슈 (나) B까지 열어 둔다 | 이슈의 완료 조건(새 venv pytest exit 0, 바뀐 서비스의 mypy·ruff exit 0)은 A로 충족된다(12절 10번). 제목은 고정을 말하므로 사용자가 정한다. |
| Q5 | 받아들이기 단계의 어댑터 비교 거부(run_config.py 199~204행)에 시험을 더할 것인가 | (가) 별도 이슈로 더한다 (나) 그대로 둔다 | (가). 기존 시험이 없는 방어 분기다(V23). 이 이슈의 변경과 무관하므로 A에는 넣지 않는다. |

## 12. Codex 설계 검토 결과와 조정

검토는 `codex exec --sandbox read-only`로 받았고 출력 머리말은 `model: gpt-6.2-sol`, `reasoning effort: high`였다.
판정은 Blocking 3건, Non-blocking 7건이었다. 각 지적은 이 설계 단계가 저장소에서 다시 확인한 뒤 받아들이거나 거절했다.
받아들인 사실 오류는 모두 이 설계 문서의 오류였다.

| # | 지적(등급) | 판정 | 확인과 조정 |
|---|---|---|---|
| 1 | 4.3이 실제와 다른 호출자를 그렸고, T6가 모르는 mode 분기를 덮지 못한다(Blocking) | 받아들임 | 개정 전 4.3은 `RunConfig`의 money_management 검증기가 `_MONEY_MANAGEMENT_ADAPTER.validate_python`을 부른다고 그렸다. 이것은 이 설계의 사실 오류였다. 코드를 다시 읽어 보니 어댑터를 쓰는 곳은 run_config.py 189·191행(받아들이기 단계의 `json_schema()`), 250행(모듈 어댑터), 295·316·333행(기본값 검증과 동결)뿐이고, `RunConfig.money_management`(390행)는 275~278행의 별도 `MoneyManagementConfig`로 검증된다. 4.3을 세 경로로 다시 그렸고, 개정 전 T6가 어댑터 경로를 시험한다고 한 주장을 고쳐 T6·T8·T9·T11로 나눴다. 기록 코드를 넣어 확인해 보니(V23) 모르는 mode를 어댑터에 넣는 기존 시험은 없었으므로 계획 시험 T10(6.6)을 더했다. 알려진 mode의 잘못된 필드는 Codex가 가리킨 646행 시험과 602행 시험이 실제 어댑터를 지난다(T9). |
| 2 | M4가 잡는다고 한 두 시험이 실제로는 통과한다(Blocking) | 받아들임 | 이 설계가 M4를 돌려 보지 않고 검출 시험을 적은 것이 잘못이었다. scratch 사본에서 M4를 전체 pytest로 돌린 결과(V21) Codex 관측대로 선택 가능 mode 시험과 Turtle 판별 시험은 통과했고, 24 failed와 69 errors를 낸 실제 검출 시험을 8.2에 적었다. 검출 시험이 이미 충분하므로 특정 갈래가 남는지를 보는 직접 단언은 더하지 않았다. |
| 3 | 줄 번호(Non-blocking) | 받아들임 | 함수 서명은 128행, 바꿀 본문은 HEAD 130~135행이고, 6.2의 새 본문은 여덟 줄이라 130~137행이 된다. 개정 전 문서의 "128~138", "130~138", "9 lines"는 틀렸다. 6.1, 6.2, 6.5, 4.5의 G를 고쳤다. |
| 4 | 4.2가 판 조합별 결과를 과장한다(Non-blocking) | 받아들임 | mypy 1.19.0~2.0.0은 두 진단, mypy 2.4.1은 `[arg-type]` 하나를 낸다(V5). 수정 뒤에도 mypy 2.2.0 미만에서는 V14의 다른 오류로 F1·F2가 실패한다(V19). 4.2를 네 갈래로 나눠 각 갈래에 근거 사실을 붙였고, T3가 `has no attribute`만 확인한다는 점을 Note로 적었다. |
| 5 | 6.4의 마지막 줄이 성공일 때 exit 1이고, sha256 불일치는 원인을 진단하지 못한다(Non-blocking) | 받아들임 | `grep -vc`는 `0`을 출력할 때 exit 1이다(V26). 6.4의 검사를 모두 `test "$(...)" = 기대값` 형태로 바꿔 성공일 때 exit 0이 되게 했다. sha256은 동일성만 알려 주고, 차이의 위치는 diff 검사가, 판의 차이는 `venv-freeze.txt` 비교가 알려 준다고 적었다. |
| 6 | 작업 트리 전제에 추적되지 않은 설계 문서가 빠졌다(Non-blocking) | 받아들임 | 이 문서를 4단계 전에 자기만의 커밋으로 먼저 커밋한다고 6.1에 적었다. 6.5의 전제와 step 4, 10절 C1을 `git status --porcelain --untracked-files=all` 기준(B0)으로 바꿨다. |
| 7 | 4.4의 낮은 pydantic 분기와 흐름도 중단점이 시험 계획에 없다(Blocking) | 받아들임 | 이 설계가 V19에서 이미 결과를 얻고도 표에 넣지 않은 누락이었다. T5(8.4의 명령, V24에서 다시 확인한 기대 출력)를 수동 절차 확인으로 더했고, STOP1~STOP4의 확인 명령과 조치를 8.3에 절차 확인으로 적었다. |
| 8 | 분류는 옹호할 수 있으나 0절의 증명이 틀렸다(Non-blocking) | 받아들임 | 개정 전 0절은 바뀐 뒤에도 "같은 객체"이고 T5·T6가 그것을 증명한다고 썼다. 이것은 과장이었다. 0절을 "같은 식을 같은 생성자에 넘긴다는 검사에 따른 동등성 판단과, 관측 가능한 동작에 대한 시험"으로 고쳤고, money-path가 아니라는 판정은 그대로 명시했다. |
| 9 | `union_form: Any`는 두 서비스 설정에서 허용된다(Non-blocking) | 받아들임(변경 없음) | 설계를 확인해 준 지적이다. 6.3의 규칙 문단에 설정 근거를 한 줄 더했다. |
| 10 | A만으로 이슈 #61을 충족할 수 있다(Non-blocking) | 받아들임(변경 없음) | 3.2의 결정과 Q4의 근거로 참조했다. A의 녹색은 시험한 해석 결과에만 해당하고 앞으로의 고정 없는 설치를 보장하지 않는다는 점은 Q1이 이미 다룬다. |

거절한 지적은 없다.
