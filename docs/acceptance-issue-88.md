# 이슈 #88 인수 시험 기록: 어댑터 비교 거부 두 분기의 의도적 파괴와 그것을 잡는 시험

이 문서는 이슈 #88(run_config 받아들이기 단계의 어댑터 비교 거부 두 분기에 시험을 더한다)의 7단계 인수 시험 기록이다.
설계 문서 `docs/design-issue-88-accept-config-branch-tests.md` 8.2절의 파괴 M1~M4를
`services/backtest-service/backtest_service/config/run_config.py`의 `_accept_config_model`에 하나씩 실제로 적용하고,
새 시험이 각 파괴를 잡는지 확인한 뒤, Edit 도구로 원래 텍스트를 되살려 되돌렸다. 이어서 설계 8.3절이 의도한 비목표(N6)로
적은 하위 경우 파괴 K2~K4를 같은 방식으로 적용해, 새 시험이 이들을 잡지 않음을 기록했다. 설계 8.3절의 K1(이름 충돌
`raise`)도 같은 표에 있으므로 함께 돌렸다.

## 1. 기준

| 항목 | 값 |
|---|---|
| 브랜치 | `test/issue-88-accept-config-adapter-branches` |
| 기준 커밋(HEAD) | `13e08ce` (코드 리뷰를 마친 스냅샷) |
| 시작 시 `git status --porcelain --untracked-files=all` | `?? .env.bak-m4pro` 한 줄. 세션 scratch 디렉터리의 `stage7-88/baseline.txt`에 저장했다. |
| 실행 환경 | 저장소 루트의 `.venv`(Python 3.12.16, pydantic 2.14.4, pytest 9.2.0) |
| 파괴마다 돌린 검사 | 저장소 루트에서 `.venv/bin/python -m pytest services/backtest-service/tests/test_run_config.py -q` |
| 파괴 전 기준 실행 | `32 passed`, exit 0 |
| 되돌리기 방법 | 바꾼 줄을 Edit 도구로 원래 텍스트로 되돌렸다. `git checkout`과 `git reset --hard`는 쓰지 않았다. |
| 되돌린 뒤 확인 | 파괴마다 `git diff HEAD --stat`이 빈 출력이고, `git hash-object`로 본 `run_config.py`의 blob이 HEAD의 blob `db2e97a3f8bf9671adb094741a1b0aafb52a9caf`와 같음을 확인했다. M1~M4와 K1은 되돌린 직후 같은 시험 파일을 다시 돌려 `32 passed`를 확인했다. K2~K4는 되돌린 뒤 blob 비교로 확인했고, K1을 되돌린 뒤의 재실행(`32 passed`)이 마지막 확인이다. |

줄 번호는 HEAD의 파일 기준이다. `run_config.py`에서 201행은 `if after_mapping.get(mode) != expected:`,
202행은 `raise ValueError(f"money-management mode {mode!r} does not point to its own schema arm")`,
205행은 `if _referenced_schema(before, mode) != _referenced_schema(after, mode):`,
206행은 `raise ValueError(f"money-management mode {mode!r} changed while adding another policy")`이다.
`test_run_config.py`에서 535행은 대조 시험의 `_accept_config_model` 호출, 549행과 565행은 두 거부 시험의 `pytest.raises` 블록이다.

새 시험 셋은 세 개다. 대조 시험은 `test_an_unedited_schema_lets_a_distinct_arm_join`, 202행 시험은
`test_a_mode_mapped_to_another_arm_is_refused`, 206행 시험은 `test_an_accepted_arm_whose_schema_moves_is_refused`이다.
아래 표에서는 각각 대조 시험, 202행 시험, 206행 시험이라고 부른다.

## 2. 잡혀야 하는 파괴(M1~M4)

| # | 파괴(편집) | 실패한 시험 | 관측한 메시지 | 마지막 줄 | 판정 | 되돌림 |
|---|---|---|---|---|---|---|
| M1 | 202행 `raise`를 `pass`로 바꿨다. | 202행 시험 | `test_run_config.py:549: Failed`, `Failed: DID NOT RAISE ValueError` | `1 failed, 31 passed` | 잡힘 | 예 |
| M2 | 201행 `!=`를 `==`로 바꿨다. | 202행 시험, 206행 시험, 대조 시험, 그리고 기존 시험 넷(아래) | 202행 시험과 206행 시험: `Regex pattern did not match`, 실제 메시지 `money-management mode 'manual' does not point to its own schema arm`. 대조 시험: 535행에서 `run_config.py:202`의 `ValueError: money-management mode 'manual' does not point to its own schema arm` | `7 failed, 25 passed` | 잡힘 | 예 |
| M3 | 206행 `raise`를 `pass`로 바꿨다. | 206행 시험 | `test_run_config.py:565: Failed`, `Failed: DID NOT RAISE ValueError` | `1 failed, 31 passed` | 잡힘 | 예 |
| M4 | 205행 `!=`를 `==`로 바꿨다. | 206행 시험, 대조 시험, 그리고 기존 시험 넷(아래) | 206행 시험: `Regex pattern did not match`, 실제 메시지 `money-management mode 'turtle' changed while adding another policy`. 대조 시험: `ValueError: money-management mode 'manual' changed while adding another policy` | `6 failed, 26 passed` | 잡힘 | 예 |

M2와 M4에서 함께 실패한 기존 시험 넷은 `test_a_factory_default_stays_optional_in_the_generated_model`(265행,
`ValueError: not enough values to unpack (expected 1, got 0)`), `test_a_policy_with_no_expressible_schema_is_skipped_not_raised`(278행,
`assert [] == ['factory-default']`), `test_a_generated_arm_name_collision_skips_only_the_later_policy`(451행,
`assert [] == ['alpha']`), `test_a_nested_schema_name_collision_skips_only_the_later_policy`(476행, `assert [] == ['alpha-nested']`)다.
조건을 뒤집으면 정상 arm까지 모두 거부되므로 생성 모델 목록이 비고, 이 기존 시험들도 실패한다.
M2에서 202행 시험은 실패했지만 M4에서는 통과했다. M4는 첫 반복문(198~202행)을 바꾸지 않으므로, 202행 시험이 원래대로
`adapter-probe` 메시지로 거부되기 때문이다.

M1과 M3는 기존 시험으로는 잡히지 않는 파괴다(#61 설계 V23). 이번 실행에서도 두 파괴 모두 실패한 시험은 새 시험 하나뿐이었고,
기존 29개 시험과 다른 새 시험 둘은 통과했다. 즉 202행과 206행의 `raise`를 지우는 결함은 이제 각각 새 시험 하나가 잡는다.

네 파괴의 결과는 설계 8.2절 표(시제품에서 관찰한 결과)와 시험별로 일치한다. 설계 표는 새 시험 셋만 적었으므로, M2와 M4에서
기존 시험 넷이 함께 실패한 것은 이 기록에서 더한 관측이다.

## 3. 잡히지 않는 것이 예상된 하위 경우 파괴(K1~K4, 비목표 N6과 N2)

설계 7절 N6은 두 분기 안의 하위 경우(mapping 키가 없음, 이미 받아들인 arm의 mapping이 틀림, 나중 accepted arm의 스키마가
바뀜)를 의도적으로 시험하지 않는다고 정했다. N2는 이름 충돌 `raise`(189행)의 메시지 단언을 이 이슈의 범위 밖으로 두었다.
아래 파괴는 **설계상 잡히지 않는 것이 예상된 결과**이며, 통과는 결함이 아니라 정해진 비목표를 확인한 것이다.

| # | 하위 경우 | 파괴(편집) | 실패한 시험 | 마지막 줄 | 판정 | 되돌림 |
|---|---|---|---|---|---|---|
| K4 | mapping에 어떤 mode의 키가 없음 | 201행을 `if mode in after_mapping and after_mapping[mode] != expected:`로 바꿨다. | 없음 | `32 passed`, exit 0 | 잡히지 않음(설계상 의도, N6) | 예 |
| K2 | 이미 받아들인 arm의 mapping이 틀림 | 198행 `for model in complete:`를 `for model in (candidate,):`로 바꿨다. | 없음 | `32 passed`, exit 0 | 잡히지 않음(설계상 의도, N6) | 예 |
| K3 | 나중 accepted arm(turtle)의 스키마가 바뀜 | 203행 `for model in accepted:`를 `for model in accepted[:1]:`로 바꿨다. | 없음 | `32 passed`, exit 0 | 잡히지 않음(설계상 의도, N6) | 예 |
| K1 | 이름 충돌 `raise` 자체 | 189행 `raise`를 `pass`로 바꿨다. | 없음 | `32 passed`, exit 0 | 잡히지 않음(설계상 의도, N2) | 예 |

K2~K4가 통과한 이유가 "파괴가 무효였다"(원래 코드와 동작이 같은 파괴)가 아니라 "그 경우를 고정하는 시험이 없다"임을 보이려고,
저장소 파일을 건드리지 않는 확인을 따로 했다. 세션 scratch 디렉터리의 `stage7-88/probe_k_nonequiv.py`는 `_accept_config_model`의
소스를 메모리 안에서만 바꿔 다시 컴파일하고, 새 시험과 같은 방식으로 어댑터 스키마를 고친 입력을 원래 함수와 파괴한 함수에 넣는다.

| # | 입력 | 원래 함수 | 파괴한 함수 |
|---|---|---|---|
| K2 | `manual`의 mapping을 `before`와 `after` 모두에서 `#/$defs/TurtleMoneyManagementConfig`로 바꿈 | `ValueError: money-management mode 'manual' does not point to its own schema arm` | `None`(받아들임) |
| K3 | `after`에서만 Turtle의 `leverage_cap` 기본값을 10에서 11로 바꿈 | `ValueError: money-management mode 'turtle' changed while adding another policy` | `None`(받아들임) |
| K4 | `after` mapping에서 `adapter-probe` 키를 지움 | `ValueError: money-management mode 'adapter-probe' does not point to its own schema arm` | `None`(받아들임) |

세 파괴 모두 원래 코드가 거부하는 입력을 받아들이므로 유효한 파괴다. 따라서 통과의 원인은 해당 하위 경우를 고정하는 시험이 없다는 것이고,
이것은 설계 N6이 의도적으로 목표에서 뺀 부분이다. 이 이슈의 닫는 조건(설계 10절)은 K1~K4가 잡히지 않는 것을 예상 결과로 둔다.
K1은 설계 V16에서 기존 이름 충돌 시험 둘이 202행과 206행에서 대신 거부되어 통과함을 이미 보였으므로, 이번에는 메모리 확인을 하지 않았다.

## 4. 설계와의 차이

- 206행 시험의 수정 함수는 설계 5절의 `manual["properties"]["leverage"]["default"] = 2`가 아니라 HEAD에서
  `manual["properties"]["leverage"]["default"] += 1`이다(`test_run_config.py` 561행). 기본값이 1이므로 결과 값은 2로 같고,
  M3와 M4의 결과도 설계 8.2절과 같았다. 판정에 영향이 없다.
- 그 밖에 설계 8.2절과 8.3절의 예상과 다른 결과는 없었다.

## 5. 끝난 뒤의 작업 트리

마지막 파괴(K1)를 되돌린 뒤 이 기록을 쓰기 전의 상태는 다음과 같았다.

| 확인 | 결과 |
|---|---|
| `git diff HEAD` | 빈 출력(0줄) |
| `git status --porcelain --untracked-files=all` | `?? .env.bak-m4pro` 한 줄(기준선과 같다) |
| `run_config.py`의 `git hash-object` | `db2e97a3f8bf9671adb094741a1b0aafb52a9caf`, `git rev-parse HEAD:services/backtest-service/backtest_service/config/run_config.py`와 같다. |
| 마지막 재실행 | `32 passed`, exit 0 |

이 기록을 쓴 뒤의 `git status --porcelain --untracked-files=all`은 기준선의 `?? .env.bak-m4pro`에 `?? docs/acceptance-issue-88.md`
한 줄만 더해진 것이어야 한다.

파괴마다 남긴 pytest 출력 전문은 세션 scratch 디렉터리의 `stage7-88/` 아래(`M1.log`~`M4.log`, `K1.log`~`K4.log`, 되돌림 뒤의
`M1-revert.log`~`M4-revert.log`와 `K-final-revert.log`, 비동등 확인 `probe_k_nonequiv.py`와 `probe_k_nonequiv.log`)에 있다.
이 파일들은 저장소 밖에 있으며 커밋 대상이 아니다.
