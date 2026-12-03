# 이슈 #61 인수 시험 기록: 의도적 파괴와 그것을 잡는 시험

이 문서는 이슈 #61(mypy 2.4와 pydantic 2.14에서 실패하는 시험 3건)의 7단계 인수 시험 기록이다.
설계 문서 `docs/design-issue-61-mypy-pydantic.md`의 8.2절에 적힌 파괴 M1~M5를 하나씩 작업 트리에 적용하고,
그 파괴를 잡아야 하는 시험을 돌려 실제로 실패하는지 확인한 뒤, 파일을 커밋된 텍스트로 되돌렸다.

## 1. 기준

| 항목 | 값 |
|---|---|
| 브랜치 | `fix/61-pin-mypy-pydantic` |
| 기준 커밋(HEAD) | `e020245` (코드 리뷰를 마친 스냅샷) |
| 시작 시 `git status --porcelain --untracked-files=all` | `?? .env.bak-m4pro` 한 줄(기준선) |
| 실행 환경 | 세션 scratch 디렉터리에 새로 만든 venv(`$SCRATCH/venv/bin`). 저장소의 `.venv`는 쓰지 않았다. |
| 판 | mypy 2.4.1, pydantic 2.14.4, pydantic_core 2.50.5, fastapi 0.165.0, pytest 9.2.0 |
| pytest 실행 위치 | 저장소 루트, `-p no:cacheprovider`(캐시 디렉터리를 남기지 않기 위해) |
| mypy 실행 위치 | 각 서비스 디렉터리 안(`services/backtest-service`, `services/web-api`) |

파괴 전 세 파일의 sha256은 다음과 같았고, 마지막 파괴를 되돌린 뒤에도 같았다.

| 파일 | sha256 |
|---|---|
| `services/backtest-service/backtest_service/config/run_config.py` | `f6ea5cbe638bbd2ffd7abbdc203da96b626e3d10c988d742efcc3090bc32a902` |
| `apps/web/src/api/openapi.json` | `14cf3fc71d75c109ba8315dc61e95ff97eb4c7047c95d9d5a572791c4c96c3e6` |
| `services/backtest-service/tests/test_run_config.py` | `fbdbd056b53aa1718b60671517159054444dd0cf6a06278e3269e9d86e5f4ee9` (파괴 대상이 아니며 바뀌지 않았다) |

## 2. 결과 표

| # | 파괴(편집) | 돌린 시험 | 잡은 시험과 출력 | 결과 |
|---|---|---|---|---|
| M1 | `run_config.py`의 `_money_management_adapter`에서 `union_form: Any = Annotated[`를 `union_form = Annotated[`로 바꿨다(`: Any` 제거). | `test_run_config.py`의 T1·T2 두 시험, backtest-service mypy(T12), web-api mypy(T13) | T1 `test_the_checked_union_allows_comparing_any_deployed_mode_name`과 T2 `test_the_checked_union_allows_built_in_fields_after_type_narrowing`이 실패했다(`2 failed`). 두 서비스 mypy가 모두 exit 1이었고 출력은 `run_config.py:133: error: Invalid type alias: expression is not a valid type  [valid-type]`, `run_config.py:137: error: Argument 1 to "TypeAdapter" has incompatible type "<typing special form>"; expected "TypeForm[Any]"  [arg-type]`, 그리고 각각 `Found 2 errors in 1 file (checked 43 source files)`, `Found 2 errors in 1 file (checked 28 source files)`이었다. | 잡혔다. |
| M2 | `apps/web/src/api/openapi.json`의 첫 번째 위치(`paths./api/v1/run-config:validate`의 `initial_capital.anyOf[1]`, 96행)에 `"pattern": "^(?!^[-+.]*$)[+-]?0*\\d*\\.?\\d*$"` 한 줄을 되살리고 앞 줄 `"type": "string"` 끝에 쉼표를 붙였다. 결과 파일은 유효한 JSON이었다. | `services/web-api/tests/test_openapi.py`(T4) | `test_openapi.py::test_committed_openapi_matches_application_schema`가 `AssertionError: apps/web/src/api/openapi.json is stale; regenerate it with services/web-api/scripts/export_openapi.py`로 실패했다(`1 failed`, exit 1). | 잡혔다. |
| M3 | 같은 함수 안 한 곳에서 `Field(discriminator="mode")`를 `Field(discriminator="kind")`로 바꿨다. | `python -m pytest services -q` | 모듈 import 단계에서 `pydantic.errors.PydanticUserError: Model 'ManualMoneyManagementConfig' needs a discriminator field for key 'kind'`가 나서 수집이 중단됐다. 마지막 줄은 `1 warning, 16 errors in 1.61s`, exit 2였다. | 잡혔다. |
| M4 | `Union[tuple(models)]`를 `Union[tuple(models[:1])]`로 바꿨다. | `python -m pytest services -q` | 마지막 줄 `24 failed, 2447 passed, 64 skipped, 17 deselected, 1 warning, 69 errors in 68.44s`, exit 1. 실패와 오류 목록은 3절에 있다. | 잡혔다. |
| M5 | `Annotated[..., Field(discriminator="mode")]`를 벗기고 `union_form: Any = Union[tuple(models)]`만 남겼다. | `test_run_config.py::test_the_runtime_adapter_refuses_a_mode_outside_the_union`(T10) | T10이 `AssertionError: assert ['literal_err...iteral_error'] == ['union_tag_invalid']`로 실패했다(`1 failed`, exit 1). 판별자가 없으므로 각 arm이 자기 `mode` 리터럴로 거부해 `literal_error`가 arm 수만큼 나왔다. | 잡혔다. |

다섯 파괴 모두 시험이 잡았다. 통과한 파괴는 없으므로 "시험이 없다"거나 "파괴가 무효였다"고 판정할 항목도 없다.

## 3. 파괴별 세부와 설계 기대와의 차이

**M1.** 설계 8.2절은 M1이 바뀌기 전 상태와 같은 정적 타입을 만든다고 적었다(V1). 실제 출력에는 바뀌기 전 상태의
`[arg-type]` 오류 외에 `[valid-type]` 오류가 하나 더 있었다. 주석 없이 `Annotated[...]`를 변수에 대입하면 mypy가 그
변수를 암시적 타입 별칭으로 읽으려 하기 때문이다. 바뀌기 전 코드는 `TypeAdapter(Annotated[...])`로 바로 넘겼으므로
별칭 판정이 없었다. 따라서 M1은 바뀌기 전 상태와 정확히 같지는 않지만, `[arg-type]` 오류가 그대로 다시 나오므로
`: Any` 주석이 그 오류를 막는다는 것을 보이는 파괴로서 유효하다. 네 시험(T1, T2, T12, T13) 모두가 잡았다.

**M3.** 설계는 "`services` 아래 16개 시험 모듈 수집 오류"라고 적었다. 실제 수집 오류 16건은 backtest-service의 시험
모듈 15개(`test_acceptance_e2e.py`, `test_author_check_command.py`, `test_backtest_service_capabilities.py`,
`test_bollinger_band_bounce_engine.py`, `test_declared_money_management.py`, `test_deployed_policy_validation.py`,
`test_document_sourced_strategies_engine.py`, `test_engine_and_harness.py`, `test_integration_postgres_adapters.py`,
`test_output_adapters.py`, `test_run_config.py`, `test_strategy_contract_engine_layer.py`, `test_synthetic_dry_run.py`,
`test_three_bar_reversion_engine.py`, `test_trade_money_golden.py`)와 `services/web-api/tests` 디렉터리 하나(그 conftest가
같은 모듈을 import한다)였다. 개수와 exit 2는 설계 기대와 같고, 16건 중 하나가 모듈이 아니라 디렉터리라는 점만 설계의
표현과 다르다.

**M4.** 합계(24 failed, 69 errors)는 설계의 V21 기대와 같다. 실패 24건은 다음과 같다.

| 시험 파일 | 실패한 시험(매개변수화 건수) |
|---|---|
| `services/backtest-service/tests/test_run_config.py` | `test_a_factory_default_stays_optional_in_the_generated_model`, `test_a_generated_arm_name_collision_skips_only_the_later_policy`, `test_a_nested_schema_name_collision_skips_only_the_later_policy`, `test_a_policy_with_no_expressible_schema_is_skipped_not_raised` (각 1) |
| `services/backtest-service/tests/test_deployed_policy_validation.py` | `test_a_deployed_policy_default_configuration_validates`(1), `test_a_value_the_policy_refuses_is_refused_at_validation`(4) |
| `services/backtest-service/tests/test_document_sourced_strategies_engine.py` | `test_document_sourced_strategy_runs_end_to_end_with_complete_evidence`(2), `test_the_three_strategies_trade_differently_on_the_same_path`(1) |
| `services/backtest-service/tests/test_strategy_contract_engine_layer.py` | `test_an_undeclared_policy_is_refused_before_registration`(5), `test_an_undeclared_timeframe_is_refused_before_registration`(2) |
| `services/web-api/tests/test_deployed_policy_ranges.py` | `test_a_deployed_policy_default_is_accepted`(1) |
| `services/web-api/tests/test_openapi.py` | `test_committed_openapi_matches_application_schema`(1) |
| `services/web-api/tests/test_policy_default_freeze.py` | `test_fixed_policy_hooks_run_during_freeze_and_not_during_two_responses`(1), `test_only_the_web_api_cold_import_builds_form_defaults`(1) |
| `services/web-api/tests/test_runs_api.py` | `test_a_mode_default_comes_from_the_policy_rather_than_a_manual_shaped_dict`(1) |

오류 69건은 모두 `services/backtest-service/tests/test_strategy_contract_engine_layer.py`의 fixture 단계 오류다.
`test_every_decision_precedes_its_execution`, `test_series_values_were_finalized_before_each_decision`,
`test_the_combination_entered_at_least_once`, `test_the_run_passed_the_evidence_audit`,
`test_the_strategy_received_only_finalized_inputs`가 각 13건, `test_turtle_sized_from_the_last_daily_bar_closed_by_the_decision`이
3건, `test_both_execution_kinds_were_exercised_across_the_combinations`가 1건이다.

설계 8.2절의 목록에 이름이 없던 `test_document_sourced_strategies_engine.py`(3건), `test_openapi.py`(1건),
`test_policy_default_freeze.py::test_only_the_web_api_cold_import_builds_form_defaults`(1건)도 이 파괴를 잡았다. 설계 목록은
대표 시험을 적은 것이고 합계는 설계와 같으므로 모순은 아니다. 설계가 "잡지 못한다"고 적은
`test_the_selectable_modes_are_the_ones_the_union_accepts`와 Turtle 판별 시험(`test_turtle_policy_is_discriminated_and_requires_global_risk_sizing`)은
실제로 실패 목록에 없었다(통과했다). 이 두 시험은 어댑터가 아니라 `RunConfig.money_management` 경로를 보므로(T11) 예상대로다.

**M5.** 설계 기대(V25)와 같다. 판별자를 벗기면 pydantic이 각 arm을 차례로 시도하고 모든 arm이 `mode` 리터럴에서 거부하므로
오류 유형이 `union_tag_invalid` 하나가 아니라 `literal_error` 여러 개가 된다. T10의 단언이 그 차이를 잡는다.

## 4. 되돌림과 깨끗한 작업 트리 증거

각 파괴는 같은 파일을 커밋된 텍스트로 다시 편집해 되돌렸다. 각 되돌림 직후 `git status --porcelain --untracked-files=all`의
출력은 `?? .env.bak-m4pro` 한 줄이었고 `git diff --stat`의 출력은 비어 있었다. M2 뒤의 `openapi.json` sha256과 M3·M4 뒤의
`run_config.py` sha256은 1절의 값과 같았다.

마지막 파괴(M5)를 되돌린 뒤의 확인:

```text
$ git status --porcelain --untracked-files=all
?? .env.bak-m4pro
$ git diff --stat
(출력 없음)
$ git diff HEAD | wc -c
       0
$ shasum -a 256 services/backtest-service/backtest_service/config/run_config.py apps/web/src/api/openapi.json services/backtest-service/tests/test_run_config.py
f6ea5cbe638bbd2ffd7abbdc203da96b626e3d10c988d742efcc3090bc32a902  services/backtest-service/backtest_service/config/run_config.py
14cf3fc71d75c109ba8315dc61e95ff97eb4c7047c95d9d5a572791c4c96c3e6  apps/web/src/api/openapi.json
fbdbd056b53aa1718b60671517159054444dd0cf6a06278e3269e9d86e5f4ee9  services/backtest-service/tests/test_run_config.py
```

되돌린 트리에서 대상 시험을 저장소 루트에서 다시 돌렸다.

```text
$ $SCRATCH/venv/bin/python -m pytest -q -p no:cacheprovider services/backtest-service/tests/test_run_config.py services/web-api/tests/test_openapi.py
30 passed, 1 warning in 0.58s        (exit 0)

services/backtest-service/tests/test_run_config.py::test_the_checked_union_allows_comparing_any_deployed_mode_name PASSED
services/backtest-service/tests/test_run_config.py::test_the_checked_union_allows_built_in_fields_after_type_narrowing PASSED
services/backtest-service/tests/test_run_config.py::test_the_runtime_adapter_refuses_a_mode_outside_the_union PASSED
services/web-api/tests/test_openapi.py::test_committed_openapi_matches_application_schema PASSED

$ (cd services/backtest-service && $SCRATCH/venv/bin/mypy)
Success: no issues found in 43 source files        (exit 0)
```

(앞의 출력에서 넷째 시험의 노드 ID가 `services/backtest-service::`로 적혀 있던 것은 기록 작성 때의 오기였고, 워커가 `-v`로 다시 돌려 위의 올바른 노드 ID로 고쳤다.)

이 기록을 쓴 뒤 작업 트리에 기준선 밖으로 남는 항목은 이 파일 `docs/acceptance-issue-61.md` 하나뿐이다.
M3와 M4의 전체 pytest 출력은 세션 scratch 디렉터리의 `m3.log`, `m4.log`에 있으며 저장소에는 넣지 않았다.
