# 이슈 #65 인수 시험(7단계) 기록: 볼린저 밴드 돌파 지표의 의도적 파괴와 그것을 잡는 시험

- 브랜치: `feat/issue-65-bollinger-breakout-indicator`
- 기준 스냅숏: HEAD `e364b41`(코드 리뷰를 마친 diff를 작업 세션이 로컬에 커밋한 것)
- 설계: `docs/design-issue-65-bollinger-breakout-indicator.md` 8.1절(경로와 분기별 시험), 8.3절(파괴 M1~M21과 제외 불변식 I1, I2), 11.5절(코드 리뷰 뒤 더한 T15, R1 `constant`, G1 `crossing`)
- 수행: 7단계 stage agent(Opus 5.5, effort high), 2026-12-08

## 1. 방법

| 항목 | 값 |
|---|---|
| 시작 시 `git status --porcelain --untracked-files=all` | `?? .env.bak-m4pro` 한 줄. 세션 scratch 디렉터리의 `accept-logs/baseline.txt`에 저장했다. |
| 파괴 적용 | 세션 scratch 디렉터리의 `accept-logs/mutate.py`가 파괴 하나마다 대상 파일이 HEAD blob과 같음을 확인하고, 파일을 `accept-backup/`에 복사한 뒤, 정확한 문자열 치환(일치 1회를 단언)으로 파괴를 넣었다. |
| 파괴마다 돌린 시험(저장소 루트) | ① `.venv/bin/python -m pytest services/core-lib/tests` 전체(기준 1663 passed), ② `scripts/research/tests/test_bollinger_breakout_parity.py`(기준 8 passed), ③ `services/backtest-service/tests/test_engine_and_harness.py -k "bollinger or registering_an_indicator"`(기준 4 passed), ④ `services/signal-service/tests/test_signal_generation.py -k bollinger`(기준 9 passed), ⑤ `services/trading-plugins/tests/test_facts.py`(기준 27 passed). 모두 `-q -p no:cacheprovider --tb=line -rfE`. |
| 되돌리기 | `accept-backup/`의 사본을 원래 자리로 복사했다. 복사 직후 `git hash-object`가 `git rev-parse HEAD:<파일>`과 같음을 파괴마다 단언했다(51건 모두 같음). `git checkout`과 `git reset --hard`는 쓰지 않았다. |
| 데이터베이스 | 쓰지 않았다. 위 시험 묶음은 데이터베이스에 닿지 않는다. |

파괴 번호는 설계 8.3절의 M1~M21(M10은 a~d)을 그대로 쓰고, 설계 표에 없는 추가 파괴는 X로 시작한다. I1a, I1b, I2는 설계 8.3절이 "잡히지 않는 것이 맞는 불변식"으로 제외한 항목을 기록용으로 넣은 것이다.
줄 번호는 HEAD 파일 기준이다. `V`는 `services/core-lib/core_lib/indicators/volatility.py`, `S`는 `services/core-lib/core_lib/indicators/specs/volatility.py`, `R`은 `services/core-lib/tests/indicator_reference/volatility.py`다.

시험 이름은 설계 6.2절의 번호로 줄여 쓴다. T1 `test_the_registered_combination_is_pinned_to_section_3_13`, T2 `test_hand_computed_values_on_a_rising_then_falling_window`,
T3 `test_the_mirrored_window_breaks_out_downward`, T4 `test_the_registered_combination_breaks_out_after_a_flat_window`, T5 `test_a_nan_close_keeps_the_trend_and_withholds_the_breakout`,
T6a `test_reseeding_drops_a_carried_trend`, T6b `test_reseeding_matches_a_fresh_state_at_every_replay_length`, T6c `test_reseeding_leaves_no_residue_from_a_different_price_scale`,
T7a `test_invalid_parameters_are_refused_by_both_paths`, T8a `test_the_first_update_after_a_populated_seed_continues_the_batch`, T8b `test_period_one_has_bands_on_the_first_candle_but_no_decision`,
T9 `test_returned_values_are_independent_copies`, T10 `test_service_call_shapes_reach_the_documented_outcomes`, T11a `test_the_registered_batch_enforces_the_51_candle_minimum`,
T11c `test_the_registered_batch_selects_by_name_or_identifier`, T12 `test_a_flat_window_after_a_move_keeps_a_rounding_residue_and_the_trend`, T13 `test_a_misfiled_registration_is_refused_with_its_identifier`,
T14 `test_an_infinite_close_is_warm_but_not_finite_and_poisons_the_window`, T15 `test_a_constant_series_can_still_turn_and_break_out_on_rounding_residue`
(모두 `services/core-lib/tests/test_indicator_bollinger_breakout.py`). R1 `test_the_registered_combination_reproduces_the_research_code`(`scripts/research/tests/test_bollinger_breakout_parity.py`),
E1 `test_registering_an_indicator_changes_only_all_mode_series_records`, E2 `test_explicit_bollinger_breakout_runs_and_bad_input_is_refused`(`test_engine_and_harness.py`),
G1 `test_live_bollinger_breakout_start_and_poll_paths`(`test_signal_generation.py`), K1 `test_series_lookup_is_exact_and_an_unknown_name_is_one_json_error`(`test_facts.py`).
`parity random`은 `test_indicator_parity.py::test_all_registered_indicators_match_on_long_seeded_random_streams`의 새 항목 네 seed, `parity warm-up`은 같은 파일의 `test_min_history_and_seed_warmup`의 새 항목이다.

## 2. 파괴별 결과

| id | 파괴 | 파일과 줄 | 잡은 시험(실패한 것) | 결과 | 비고 |
|---|---|---|---|---|---|
| M1 | 앞 봉 조건 `previous_close <= previous_upper`를 `<`로 | V 1103 | T2, T4, T5, T15, R1[constant], G1[crossing] | 잡힘 | 설계 예측의 T12는 실패하지 않았다. R1과 G1이 잡는 것은 11.5절에서 더한 입력 덕분이다. |
| M2 | 앞 봉 조건 `previous_close >= previous_lower`를 `>`로 | V 1105 | T3, T5 | 잡힘 | 설계와 같다. |
| M3 | 판단 봉 `close > upper`를 `>=`로 | V 1103 | T2, T3, T6a, T8b | 잡힘 | 설계 예측에 T6a가 더해졌다. |
| M4 | 판단 봉 `close < lower`를 `<=`로 | V 1105 | T2, T3, T6a, T8b | 잡힘 | 같음. |
| M5 | `_bollinger_trend`가 같은 middle에서 0.0을 돌려줌 | V 1086 | T2, T3, T6a, T12, T15, R1[integer-ties], R1[constant] | 잡힘 | 설계의 지정 파괴(R1 `integer-ties`)도 실패했다. |
| M6 | `_bollinger_trend`의 NaN 분기가 0.0을 돌려줌 | V 1081 | T5, R1[nan-close] | 잡힘 | 설계와 같다. |
| M7 | 배치 경로가 앞 봉 대신 이 봉의 밴드로 돌파를 판정 | V 1132~1133 | T2, T3, T14, T15, parity random(4), R1 여섯(random 넷, nan-close, constant) | 잡힘 | T4는 설계 예측대로 통과했다. |
| M8 | 상태 `min_history = period`와 spec `min_history=50` | V 1186, S 238 | T1, T11a[0], T11a[50], parity warm-up, `test_warmed_up_state_agrees_with_declared_min_history`, E2[ok, short], G1[ok, poll_nan, short, crossing], K1 | 잡힘 | |
| M9 | spec의 `min_history`만 50으로 | S 238 | T1, T11a[0], T11a[50], parity warm-up, `test_every_spec_min_history_matches_its_state_min_history`, `test_warmed_up_state_agrees_with_declared_min_history`, E2[ok, short], G1 넷, K1 | 잡힘 | |
| M10a | `seed`가 `_value`를 되돌리지 않음 | V 1199~1205 | T6a, T6b[0~4], T6c | 잡힘 | 설계와 같다. |
| M10b | `seed`가 두 primitive를 모두 되돌리지 않음 | V 1195~1196 | T6b[1, 2, 3], T6c | 잡힘 | 설계와 같다. |
| M10c | `seed`가 `SmaState`만 되돌리지 않음 | V 1195 | T6c | 잡힘 | 설계와 같다. |
| M10d | `seed`가 `StdevState`만 되돌리지 않음 | V 1196 | T6c | 잡힘 | 설계 예측의 T6b는 통과했다. T6c 하나만 잡는다. |
| M11 | 상태가 `BollingerBandsState`를 감싸 밴드를 받음 | V 1165, 1188, 1197, 1211~1217 | T5, T10[c], T14, R1[nan-close], G1[seed_nan, poll_nan, other_nan] | 잡힘 | |
| M12 | spec의 `params`와 두 `partial`의 multiplier를 2.0으로 | S 227, 241, 242 | core 25건(T1, T4, T6c, T10 일곱, T11a[51], T11c, T12, T13, 외부 대조 등), R1 일곱, E1, E2 셋, G1 아홉 | 잡힘 | |
| M13 | 시험 기준표 `IDENTIFIERS`에서 새 identifier를 지움 | R 12 | `test_registry_contains_required_coverage_and_pinned_authority`, `test_each_category_registers_exactly_what_its_own_module_expects`, `test_the_registry_is_exactly_the_eight_category_modules_gathered`, `test_resolve_enabled_supports_auto_explicit_and_all`, `test_resolve_specs_is_the_single_descriptor_and_mode_interpreter` | 잡힘 | 시험 기준 데이터에 넣은 파괴이며 설계 표의 항목이다. |
| M14 | 새 spec의 `category`를 `"systems"`로 | S 239 | 다섯 묶음 모두 수집 단계 오류(core 12개 모듈, research, backtest, signal, facts) | 잡힘 | `core_lib.indicators` import가 `ValueError`로 실패한다. 문구는 T13이 따로 고정한다. |
| M15 | 위쪽 돌파의 앞 봉 조건을 지움 | V 1103 | T3, T4, T15, R1 일곱 | 잡힘 | 설계 예측의 T12는 통과했다. |
| M16 | 아래쪽 돌파의 앞 봉 조건을 지움 | V 1105 | T2, T8a[51], R1 여섯(constant 제외) | 잡힘 | |
| M17 | `update`가 `_value` 자체를 돌려줌 | V 1237 | T9 | 잡힘 | |
| M18 | `current`가 `_value` 자체를 돌려줌 | V 1240 | T9 | 잡힘 | |
| M19 | populated `seed` 뒤 첫 `update`의 두 판정을 0.0으로 강제 | V 1167, 1206~1207, 1228 | T8a[51, 58, 76], parity warm-up, E1, E2[ok], G1[ok, poll_nan, aged_nan, crossing] | 잡힘 | 설계 예측의 T6a~T6c는 통과했다. T6은 `seed` 직후의 `current()`를 비교하고 다음 `update`를 부르지 않으므로 이 파괴를 볼 수 없다. |
| M20 | 배치 경로가 index 0에서도 `[t − 1]`을 읽음(`if index == 0`을 `if False`로) | V 1125 | T8b | 잡힘 | |
| M21 | spec의 `min_history`를 201로 | S 238 | T1, T11a 셋, T11c, parity warm-up, min_history 일치 시험 둘, E1, E2 셋, G1 여덟, K1 | 잡힘 | |
| X1 | 추세 `middle > previous_middle`을 `>=`로 | V 1082 | T2, T3, T6a, T15, R1[integer-ties, constant] | 잡힘 | |
| X2 | 추세 `middle < previous_middle`을 `<=`로 | V 1084 | T2, T3, T6a, T12, R1[integer-ties] | 잡힘 | |
| X3 | 추세 부호를 서로 바꿈 | V 1082~1085 | core 11건(T2~T6a, T8a 셋, T8b, T12, T15), R1 일곱 | 잡힘 | |
| X4 | 위쪽 돌파가 −1.0을 돌려줌(돌파 부호 뒤집기) | V 1104 | T2~T5, T8a[76], T15, R1 일곱, G1[crossing] | 잡힘 | |
| X5 | 상태가 앞 종가 대신 이 봉 종가를 앞 봉 조건에 씀 | V 1221 | core 12건(T2~T5, T8a[58, 76], T12, T14, parity random 넷), R1 여섯, E1, E2[ok], G1[crossing] | 잡힘 | |
| X6 | 배치가 앞 종가 대신 이 봉 종가를 앞 봉 조건에 씀 | V 1131 | X5와 같은 core 12건, R1 여섯, E1, E2[ok], G1[crossing] | 잡힘 | |
| X7 | 상태가 `_last_close`를 갱신하지 않음 | V 1229 | core 13건(X5의 것과 T15), R1 일곱, E1, E2[ok], G1[crossing] | 잡힘 | |
| X8 | `warmed_up`이 이 봉 middle만 봄 | V 1192 | T2~T5, T8b, T10[b, d, g], parity warm-up, `test_warmed_up_state_agrees_with_declared_min_history`, G1[other_old_nan] | 잡힘 | |
| X9 | `warmed_up`이 앞 봉 middle만 봄 | V 1192 | T5, T10[c], G1[seed_nan] | 잡힘 | |
| X10 | 상태가 `_prior_middle`에 이 봉 middle을 넣음 | V 1228 | X8과 같은 core 10건, G1[other_old_nan] | 잡힘 | |
| X11 | 상태의 multiplier 가드 `<= 0.0`을 `< 0.0`으로 | V 1182 | T7a | 잡힘 | |
| X12 | 상태의 period 가드 `<= 0`을 `< 0`으로 | V 1180 | 없음 | 살아남음 | 무효한 파괴(아래 3절). |
| X13a | 기존 `Bollinger Bands` 항목의 version `1.0.1`을 `1.0.2`로 | S 23 | `test_registry_contains_required_coverage_and_pinned_authority` | 잡힘 | |
| X13b | 기존 `Bollinger Bands` 항목의 multiplier를 2.5로(`params`와 두 `partial`) | S 22, 34, 39 | core 14건(외부 대조, registry identity 시험들, `test_bollinger_leaves_percent_b_undefined_on_a_flat_window` 등) | 잡힘 | |
| X14 | 새 registry 항목 전체를 지움 | S 225~243 | core 29건, R1 일곱, E1, E2 셋, G1 아홉, K1 | 잡힘 | |
| X15 | 새 항목의 version을 `1.0.1`로 | S 228 | T1, `test_registry_contains_required_coverage_and_pinned_authority`, E1 | 잡힘 | |
| X16 | `pinned_impl`이 `§3.10`으로 시작하도록 순서를 바꿈 | S 230 | T1 | 잡힘 | |
| X18 | 배치 출력 키 순서를 `upper`, `middle` 순으로 | V 1140~1141 | core 12건(T1~T5, T8a 셋, T8b, T12, T14, T15), R1 일곱 | 잡힘 | |
| X19 | 배치 추세의 시작값을 +1.0으로 | V 1123 | core 13건(T2~T5, T8b, T12, T14, T15, parity random 넷, 평탄 parity), R1 일곱 | 잡힘 | |
| X22 | 상태가 밴드 폭에서 multiplier를 빼먹음(`middle ± deviation`) | V 1216~1217 | 없음 | 살아남음 | 유효한 파괴, 시험이 없다(아래 3절). |
| X23 | 배치가 `bollinger_bands`에 multiplier 대신 1.0을 넘김 | V 1121 | T7a | 잡힘 | multiplier 0.0 거부 경로로만 잡힌다. 1.0이 아닌 양수 multiplier의 값은 X22와 같은 이유로 보지 않는다. |
| X25 | 상태의 NaN 검사에서 `or isnan(deviation)`을 지움 | V 1213 | 없음 | 살아남음 | 무효한 파괴(아래 3절). |
| X29 | 배치 함수의 기본 period를 20으로 | V 1112 | T8a[51, 58, 76] | 잡힘 | |
| X30 | 상태 dataclass의 기본 period를 20으로 | V 1161 | 없음 | 살아남음 | 유효한 파괴, 시험이 없다(아래 3절). |
| I1a | `seed`가 `_last_close`를 되돌리지 않음 | V 1197 | 없음 | 살아남음(제외 불변식) | 설계 8.3절 I1. 공개 API로 관찰할 수 없다. |
| I1b | `seed`가 `_prior_middle`을 되돌리지 않음 | V 1198 | 없음 | 살아남음(제외 불변식) | 설계 8.3절 I1. |
| I2 | 배치 index 0에서 돌파를 index −1과 함께 판정 | V 1125~1126 | 없음 | 살아남음(제외 불변식) | 설계 8.3절 I2. 추세 쪽은 M20으로 잡힌다. |

표의 행은 51개다. 설계 8.3절의 파괴(M1~M21, M10은 a~d로 나누어 24개)는 24개 모두 잡혔다. 추가 파괴 X는 24개를 넣어 20개가 잡히고
4개(X12, X22, X25, X30)가 살아남았다. 제외 불변식 3개(I1a, I1b, I2)는 설계대로 살아남았다. 합하면 잡힘 44개, 살아남음 7개다
(24 + 24 + 3 = 51, 44 + 7 = 51; 표의 "결과" 열을 다시 세어 확인했다).

표준 문서(`docs/references/technical_indicators_calc_spec.md`)에는 파괴를 넣지 않았다. 본문을 읽는 시험이 없고, 시험이 보는 것은 등록 항목의
`pinned_impl` 문자열뿐이며 그것은 X16이 확인한다.

## 3. 살아남은 파괴의 판정

| id | 판정 | 근거 |
|---|---|---|
| X12 | 무효한 파괴(동작이 같다) | 상태가 곧이어 만드는 `SmaState(period)`가 `_validate_period`로 period 0과 음수에 같은 `ValueError("period must be positive")`를, 정수가 아니거나 `bool`이면 같은 `TypeError`를 낸다(`primitives.py` 14~18행). 원래 함수와 파괴한 함수를 메모리 안에서 나란히 돌린 확인(`accept-logs/probe_survivors.py`)에서 period 0, −1, 1.5, `True` 네 입력의 예외 종류와 문구가 모두 같았다. |
| X25 | 무효한 파괴(동작이 같다) | `StdevState`(`_RollingPopulationStdev`)의 `warmed_up`은 창이 가득 차고 NaN이 없을 때 참이며(`primitives.py` 113~115행) 이것은 `SmaState`의 조건(`primitives.py` 351행)과 같다. 준비된 뒤의 값은 `sqrt(max(0.0, m2) / period)`(`primitives.py` 122행)라 NaN이 될 수 없다(무한대 입력의 NaN `m2`도 `max`가 0.0으로 바꾼다). 따라서 deviation이 NaN이면 middle도 NaN이다. 메모리 안 확인에서 seed 7개, 입력 3종(그대로, NaN 종가 섞음, 무한대 종가 하나), 기간 1, 3, 50의 63개 흐름에서 다른 봉이 0개였다. |
| X22 | **유효한 파괴, 시험 없음** | 메모리 안 확인에서 multiplier 2.0, `random_candles(0)` 80봉의 마지막 봉 upper가 배치와 원래 상태는 101.53265597651759, 파괴한 상태는 98.68729264994322였다. 새 시험은 상태를 multiplier 1.0으로만 값까지 확인하고(T7a는 0.0의 거부만 본다), registry에는 multiplier 1.0 조합만 있어 parity 시험도 1.0만 돈다. 등록된 조합의 출력에는 영향이 없지만 `BollingerBreakoutState(period, multiplier)`의 공개 매개변수가 배치와 갈라져도 잡히지 않는다. 빠진 시험: 1.0이 아닌 multiplier(예 2.0)에서 배치와 상태의 정확한 일치를 보는 시험. |
| X30 | **유효한 파괴, 시험 없음** | 메모리 안 확인에서 `BollingerBreakoutState().min_history`가 51에서 21로 바뀌었다. 저장소의 제품 코드는 인자 없는 생성자를 부르지 않고(시험 밖 호출 0건) registry는 `partial`로 period 50을 넘기므로 등록된 조합에는 영향이 없다. 배치 함수의 기본값은 T8a가 고정하지만(X29) 상태의 기본값을 고정하는 시험은 없다. 빠진 시험: 상태의 기본 매개변수가 배치 함수의 기본값(50, 1.0)과 같음을 보는 시험. 영향은 작다. |
| I1a, I1b, I2 | 제외 불변식(설계 8.3절) | 설계가 관찰할 수 없는 이유를 적고 "모든 파괴가 잡힌다"는 요구에서 뺀 항목이며, 결과도 설계대로였다. |

OBJECTIVE의 닫는 조건("잡지 못한 유효한 파괴는 시험을 더한 뒤 재확인한다")에 따라 X22와 X30은 시험 추가 대상이다. 시험 추가는 코드 변경이므로 이 단계에서
하지 않았다. 4단계로 돌릴지는 작업 세션이 판단한다.

## 4. 설계 예측과 다른 관측

- M1과 M15: 설계가 적은 T12는 실패하지 않았다. 두 파괴는 다른 시험(M1은 T2, T4, T5, T15, R1[constant], G1[crossing], M15는 T3, T4, T15, R1 일곱)이 잡는다.
- M10d: 설계는 T6b와 T6c를 적었지만 T6c만 실패했다. 잡히는 것은 같다.
- M19: 설계는 T6a~T6c와 T8a를 적었지만 T6 셋은 통과했다. 이 기록의 구현은 `seed` 뒤 첫 `update`에서 판정을 0으로 만들고, T6 셋은 `seed` 직후의 값만 비교한다. T8a, parity warm-up, E1, E2, G1이 잡는다.
- M1: 설계는 "R1은 잡지 못한다"고 적었으나 11.5절에서 더한 R1 `constant`가 잡는다. 같은 절의 G1 `crossing`도 M1을 잡는다.

## 5. 끝난 뒤의 작업 트리

마지막 파괴(I2)를 되돌린 뒤 이 기록을 쓰기 전의 상태는 다음과 같았다.

| 확인 | 결과 |
|---|---|
| `git status --porcelain --untracked-files=all` | `?? .env.bak-m4pro` 한 줄(기준선과 같다) |
| `git diff HEAD --stat` | 빈 출력 |
| 파괴마다 되돌린 뒤의 blob 비교 | 51건 모두 HEAD blob과 같다 |

이 기록을 쓴 뒤의 `git status --porcelain --untracked-files=all`은 기준선에 `?? docs/acceptance-issue-65.md` 한 줄만 더해진 것이어야 한다.
파괴마다의 pytest 출력 전문(`<id>.<묶음>.log`), 결과 JSON(`summary.json`), 실행 기록(`run-all.out`), 살아남은 파괴의 확인(`probe_survivors.py`, `probe_survivors.log`)은
세션 scratch 디렉터리의 `accept-logs/` 아래에 있으며 커밋 대상이 아니다.

## 후속 조치(4단계 복귀)

유효한 파괴 X22와 X30은 시험이 없어 살아남았다. 시험 둘을 `services/core-lib/tests/test_indicator_bollinger_breakout.py`에 더했다:
`test_the_state_applies_the_multiplier_exactly_as_the_batch_does`(배수 0.5와 2.0, 배치와 상태가 모든 index에서 같아야 한다)와
`test_the_state_defaults_match_the_batch_function_defaults`(상태와 배치 함수의 기본값이 같아야 한다). 더한 뒤 같은 파괴를 다시 적용해
둘 다 실패함을 확인했고(X22는 상태 밴드를 `middle ± deviation`으로, X30은 상태의 기본 기간을 21로), 파일은 원래 내용 그대로 되돌렸다.
무효로 판정한 X12와 X25는 동작이 같아 시험을 더하지 않았다. 제외 불변식 I1a, I1b, I2는 설계 8.3절대로 잡히지 않는 것이 맞다.
따라서 유효한 파괴 중 시험이 잡지 못하는 것은 남지 않았다. 위 표의 집계(51건 중 44건 잡힘, 7건 살아남음)는 후속 조치 이전 상태이며
표의 행을 다시 세어 맞췄다.
