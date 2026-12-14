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

## 6. 둘째 인수 시험(이번 회차에 더하거나 바꾼 시험)

- 기준 스냅숏: HEAD `ac00107`(11.6절과 11.7절의 필수 계획 시험, 후속 조치의 T18과 T19를 더하고 문서를 고친 커밋)
- 수행: 7단계 stage agent(Opus 5.5, effort high), 2026-12-14
- 대상 시험: 첫 인수 시험(HEAD `e364b41`) 뒤에 더하거나 바뀐 시험. `services/backtest-service/tests/test_engine_and_harness.py`의 E2(`overflow` 경우가 더해졌다),
  E3 `test_all_mode_determinism_history_in_one_catalog`, E4 `test_all_mode_strategy_input_and_broker_requests_match_with_costs`,
  E5 `test_explicit_selection_without_the_new_entry_is_unchanged`, E6 `test_auto_declaration_resolves_and_records_the_new_entry`,
  E7 `test_all_mode_full_registry_with_reference_symbol_keeps_fills_and_costs`, E8 `test_a_run_without_a_trade_records_the_new_entry_without_trade_features`,
  `services/signal-service/tests/test_signal_generation.py`의 G1(`retry_after_nan` 경우가 더해지고 `unchanged` 경우가 발행 목록까지 비교하도록 바뀌었다),
  `services/core-lib/tests/test_indicator_bollinger_breakout.py`의 T11d `test_the_registered_batch_checks_finality_for_a_supplied_or_fallback_decision_time`,
  T18 `test_the_state_applies_the_multiplier_exactly_as_the_batch_does`(배수 0.5와 2.0), T19 `test_the_state_defaults_match_the_batch_function_defaults`.
  E1은 `e364b41` 뒤에 바뀌지 않았다(`git diff e364b41 HEAD`로 확인).

### 6.1 방법

| 항목 | 값 |
|---|---|
| 시작 시 `git status --porcelain --untracked-files=all` | `?? .env.bak-m4pro` 한 줄. 세션 scratch 디렉터리의 `accept2/baseline.txt`에 저장했다. |
| 파괴 적용 | 세션 scratch 디렉터리의 `accept2/mutate.py`가 파괴 하나마다 대상 파일이 HEAD blob과 같음을 확인하고, 파일을 `accept2/backup/`에 `shutil.copy2`로 복사한 뒤, 정확한 문자열 치환(치환마다 일치 1회를 단언)으로 파괴를 넣었다. |
| 파괴마다 돌린 시험(저장소 루트) | 위 대상 시험 24개 node만: E2 넷, E3~E8, G1 열, T11d, T18 둘, T19. `.venv/bin/python -m pytest <node ids> -q -p no:cacheprovider --tb=line -rfE`. N10, N13, N14에는 설계 8.3절이 이름을 댄 `test_hashed_evidence_content_is_pinned_to_its_schema_version`(아래 PIN)을 더했다. 실패한 단계를 확인할 때는 G1 `retry_after_nan` 하나만 `--tb=short`로 다시 돌렸다. `-m integration`과 `-m acceptance`는 쓰지 않았다. |
| bytecode | 모든 실행에 `PYTHONDONTWRITEBYTECODE=1`을 주었다. 크기가 같은 파괴를 같은 초 안에 되돌릴 때 파괴한 판의 `.pyc`가 원래 소스의 것으로 잘못 쓰이는 일을 막기 위해서다. |
| 되돌리기 | `accept2/backup/`의 사본을 `shutil.copy2`로 원래 자리에 되돌리고, 파괴마다 `git hash-object`가 `git rev-parse HEAD:<파일>`과 같음을 단언했다(49번의 적용 모두 같음, 6.4절). `git checkout`, `git reset --hard`, `git stash`는 쓰지 않았다. |
| 데이터베이스 | 쓰지 않았다. 대상 시험은 데이터베이스에 닿지 않는다(E 시험은 임시 디렉터리의 SQLite Evidence와 메모리 안 `_Catalog`를 쓴다). |

파일 약어: `V`는 `services/core-lib/core_lib/indicators/volatility.py`, `S`는 `services/core-lib/core_lib/indicators/specs/volatility.py`, `REG`는 `services/core-lib/core_lib/indicators/registry.py`,
`SER`는 `services/core-lib/core_lib/series_resolution.py`, `ENG`는 `services/backtest-service/backtest_service/engine/engine.py`, `CAT`는 `services/backtest-service/backtest_service/adapters/catalog_store.py`,
`SIG`는 `services/signal-service/signal_service/application/service.py`, `GT`는 `services/signal-service/tests/test_signal_generation.py`다. 줄 번호는 HEAD `ac00107` 기준이다.
M과 X는 1~3절의 같은 번호를 다시 적용한 것이고(같은 치환을 새로 구현했다), N은 이번 회차의 새 파괴, F는 시험 fixture에 넣은 파괴다.

### 6.2 다시 적용한 첫 회차의 파괴(잡는 시험에 이번에 바뀐 E2나 G1이 들어 있던 행, 그리고 T18과 T19가 닫은 X22와 X30)

"이번 대상에서 실패한 시험" 열은 24개 대상 node 가운데 실패한 것만 적는다. 첫 회차에 이 파괴를 잡은 core-lib 시험(T2 등)은 이번 대상이 아니라서 돌리지 않았다.

| id | 파일과 줄 | 파괴 | 이번 대상에서 실패한 시험 | 결과 | 유효성 | 비고 |
|---|---|---|---|---|---|---|
| M1 | V 1103 | `previous_close <= previous_upper`를 `<`로 | G1[crossing] | 잡힘 | 유효 | 첫 회차의 G1 몫과 같다. |
| M8 | V 1186, S 238 | 상태 `min_history = period`, spec `min_history=50` | E2[ok, short, overflow], E6, E8, G1[ok, poll_nan, short, crossing, retry_after_nan], T19 | 잡힘 | 유효 | 새로 E2[overflow], E6, E8, G1[retry_after_nan], T19가 잡는다. G1[retry_after_nan]은 시작(`GT` 1410행)에서 `did not warm up`으로 실패하며 103번 경계 단계까지 가지 않는다. |
| M9 | S 238 | spec의 `min_history`만 50으로 | E2[ok, short, overflow], E6, E8, G1[ok, poll_nan, short, crossing, retry_after_nan] | 잡힘 | 유효 | M8과 같고 T19만 빠진다(T19는 상태의 `min_history`를 본다). |
| M11 | V 1213~1214 | NaN 창에서 이 봉의 밴드 대신 앞 값의 밴드를 유지(`BollingerBandsState`를 감쌀 때의 동작) | G1[seed_nan, poll_nan, other_nan, retry_after_nan] | 잡힘 | 유효 | **설계 8.3절과 11.7절의 예상을 확인했다.** G1[retry_after_nan]은 단계 (1)(`GT` 1414행)에서 실패하고 실제 메시지는 `indicator EMA(period=9) emitted a non-finite value`다. 밴드가 유한하게 남아 EMA의 메시지가 나온다는 설계의 서술과 같다. |
| M12 | S 227, 241, 242 | spec의 `params`와 두 `partial`의 multiplier를 2.0으로 | E2 넷, E3, E4, E5, E6, E7, E8, G1 열 모두, T11d | 잡힘 | 유효 | 대부분 `DEFAULT_REGISTRY.get("Bollinger Breakout", {"period": 50, "multiplier": 1.0})`의 `KeyError`다. T18과 T19는 `volatility` 함수를 직접 부르므로 통과한다. |
| M14 | S 239 | 새 spec의 `category`를 `"systems"`로 | 수집 단계 오류(종료 코드 4) | 잡힘 | 유효 | `core_lib.indicators` import가 `ValueError: Bollinger Breakout(multiplier=1.0,period=50) declares 'systems' but lives in 'volatility'`로 실패해 backtest-service 수집이 깨지고, 나머지 11개 node 경로는 "found no collectors"가 된다. 첫 회차와 같다. |
| M19 | V 1167, 1206~1207, 1228 | populated `seed` 뒤 첫 `update`의 두 판정을 0.0으로 강제(`_after_seed` 필드를 더해 구현) | E2[ok], E6, E8, G1[ok, poll_nan, aged_nan, crossing] | 잡힘 | 유효 | 새로 E6, E8이 잡는다. |
| M21 | S 238 | spec의 `min_history`를 201로 | E2 넷, E3, E4, E6, E7, E8, G1 아홉(`unchanged` 제외), T11d | 잡힘 | 유효 | E5는 EMA만 고르는 explicit run이라 통과한다. G1[retry_after_nan]은 시작에서 `insufficient finalized history: requires 202, got 52`다. |
| X4 | V 1104 | 위쪽 돌파가 −1.0을 돌려줌 | G1[crossing], T18[0.5], T18[2.0] | 잡힘 | 유효 | 새로 T18이 잡는다. |
| X5 | V 1221 | 상태가 앞 종가 대신 이 봉 종가를 앞 봉 조건에 씀 | E2[ok], E6, E8, G1[crossing], T18 둘 | 잡힘 | 유효 | 새로 E6, E8, T18이 잡는다. |
| X6 | V 1131 | 배치가 앞 종가 대신 이 봉 종가를 앞 봉 조건에 씀 | E2[ok], E6, E8, G1[crossing], T18 둘 | 잡힘 | 유효 | E6, E8의 기대값이 배치로 계산되므로 배치 쪽 파괴도 잡는다. |
| X7 | V 1229 | 상태가 `_last_close`를 갱신하지 않음 | E2[ok], E6, E8, G1[crossing], T18 둘 | 잡힘 | 유효 | |
| X8 | V 1192 | `warmed_up`이 이 봉 middle만 봄 | G1[other_old_nan, retry_after_nan] | 잡힘 | 유효 | G1[retry_after_nan]은 단계 (3)의 103번 경계 `rewarm`(`GT` 1435행)에서 "DID NOT RAISE"로 실패한다. 단계 (3)이 51봉 창에 달려 있음을 이 파괴가 보인다. |
| X10 | V 1228 | 상태가 `_prior_middle`에 이 봉 middle을 넣음 | G1[other_old_nan, retry_after_nan] | 잡힘 | 유효 | X8과 같은 자리(`GT` 1435행)에서 실패한다. |
| X14 | S 225~243 | 새 registry 항목 전체를 지움 | E2 넷, E3, E4, E5, E6, E7, E8, G1 열 모두, T11d | 잡힘 | 유효 | **설계 8.3절의 예상(E3~E8은 X14에서 실패한다)을 확인했다.** G1[retry_after_nan]은 단계 (1)이 아니라 시작에서 `KeyError: series is not registered`로 실패한다(fixture 전략이 새 항목을 선언하므로). |
| X22 | V 1216~1217 | 상태가 밴드 폭에서 multiplier를 빼먹음 | T18[0.5], T18[2.0] | 잡힘 | 유효 | 첫 회차의 살아남은 유효 파괴. 후속 조치의 T18이 잡는 것을 7단계가 다시 확인했다. |
| X30 | V 1161 | 상태 dataclass의 기본 period를 20으로 | T19 | 잡힘 | 유효 | 첫 회차의 살아남은 유효 파괴. 후속 조치의 T19가 잡는 것을 7단계가 다시 확인했다. |

### 6.3 이번 회차의 새 파괴

| id | 파일과 줄 | 파괴 | 실행한 시험 | 실패한 시험 | 결과 | 유효성 | 비고 |
|---|---|---|---|---|---|---|---|
| N1 | REG 214 | `compute_batch`의 대체 시각 검사를 끔(`if effective_decision_time is None and candles:`를 `if False:`로) | 대상 24 | T11d | 잡힘 | 유효 | **설계 8.3절의 예상(T11d는 대체 시각 확정 검사를 지우는 파괴를 잡는다)을 확인했다.** |
| N2 | REG 213 | 넘겨받은 `decision_time`을 버림(늘 대체 시각을 씀) | 대상 24 | T11d | 잡힘 | 유효 | 순서를 바꾼 목록에 `candles[51].close_time`을 넘긴 마지막 단언이 거부로 실패한다. |
| N3 | REG 215 | 대체 시각을 마지막이 아닌 첫 원소의 종가로 | 대상 24 | T11d | 잡힘 | 유효 | |
| N4 | ENG 2313~2316 | 실행 시간대 갱신 뒤의 `_assert_finite_indicator` 호출을 지움 | 대상 24 | E2[overflow] | 잡힘 | 유효 | 실제 메시지는 `canonical JSON does not support non-finite numbers`다. 시험 주석이 말한 "다른 메시지로 snapshot 기록에서 실패한다"와 같다. |
| N5 | ENG 2389 | 허용 목록 검사를 넓힘(`if key is not None and key in undefined_outputs:`를 `if key is not None:`으로, 이름 있는 출력의 비유한 값을 모두 통과시킴) | 대상 24 | E2[overflow] | 잡힘 | 유효 | N4와 같은 메시지다. |
| N18 | V 6, 1213 | 상태가 비유한 middle이나 deviation을 정의되지 않은 값으로 다룸(`isnan`을 `not isfinite`로) | 대상 24 | E2[overflow] | 잡힘 | 유효 | 실제 메시지는 `indicator state did not warm up after required preload`다. preload 끝에서 이미 넘쳐 상태가 준비되지 않는다. |
| N6 | CAT 25 | `_CONFIG_HASH_FIELDS`에서 `resolved_indicators_json`을 뺌 | 대상 24 | E3 | 잡힘 | 유효 | 셋째 run이 옛 hash의 run과 비교되어 `deterministic` 행의 `passed`가 0이 된다(`assert passed == 1`). |
| N7 | ENG 699 | 전략에 넘기는 mapping에서 Mapping 값을 뺌 | 대상 24 | E4, E6, E8 | 잡힘 | 유효 | |
| N8 | ENG 703 | 새 항목의 값이 mapping에 있으면 전략의 신호를 버림(거부된 진입) | 대상 24 | E4, E7 | 잡힘 | 유효 | E4는 새 항목이 있는 run의 요청 목록이 비어 `repr` 비교에서, E7은 같은 이유로 `assert with_broker.requests`에서 실패한다. 새 항목이 있을 때만 바뀌도록 겨냥한 파괴다. |
| N9 | ENG 1156 | 새 항목의 값이 mapping에 있으면 `_size`의 수량을 절반으로(크기 입력) | 대상 24 | E4, E7 | 잡힘 | 유효 | 두 시험 모두 `OrderRequest`의 `repr` 비교에서 실패한다. 새 항목이 있을 때만 바뀌도록 겨냥한 파괴다. |
| N10 | ENG 690~691 | `_mark_grid`를 `_update_indicators`보다 먼저 부름 | 대상 24와 PIN | PIN | 잡힘 | 유효 | **설계 8.3절과 11.8절 지적 b(V48)를 확인했다.** E2[overflow]를 포함한 대상 24개는 모두 통과하고 PIN만 실패한다. 새 항목과 무관한 순서 변경이라 두 run에 똑같이 들어가므로 보존 비교(E3~E5, E7)는 볼 수 없다. |
| N11 | REG 242 | `IndicatorRegistry.resolve_enabled`의 explicit 갈래가 새 항목을 늘 더함 | 대상 24 | 없음 | 살아남음 | **무효** | 시험이 지나는 경로 밖의 파괴다. Engine과 signal-service는 `core_lib.series_resolution.resolve_series_specs`로 해석하고 그 explicit 갈래는 `series_specs_from_descriptors`를 부른다. 제품 코드에서 `IndicatorRegistry.resolve_enabled`를 부르는 곳은 같은 클래스의 `resolve_specs`뿐이고 `resolve_specs`를 부르는 제품 코드는 없다(`grep`으로 확인). 같은 의도의 파괴를 실제 경로에 넣은 것이 N11b다. |
| N11b | SER 232~238 | `resolve_series_specs`의 explicit 갈래가 새 항목을 늘 더함 | 대상 24 | E5, E2[ok, nan, overflow] | 잡힘 | 유효 | E5는 `evidence_hash` 비교에서 실패한다. E2 셋은 새 항목이 두 번 해석되어 `UNIQUE constraint failed: INDICATOR_DEFINITION.indicator_key`로 실패한다. |
| N12 | ENG 2275 | `INDICATOR_DEFINITION.enabled_reason`을 늘 `"explicit"`로 | 대상 24 | E6, E7 | 잡힘 | 유효 | E6은 `auto`, E7은 `all` 94개를 단언한다. E8은 `enabled_reason`을 보지 않는다. |
| N13 | ENG 2352 | `snapshot_seq`를 늘 1로 | 대상 24와 PIN | E2[ok], E3, E4, E5, E6, E7, E8, PIN | 잡힘 | 유효 | 두 번째 snapshot에서 `UNIQUE constraint failed: INDICATOR_SNAPSHOT.snapshot_seq`로 run이 멈춘다. |
| N14 | ENG 2352 | `snapshot_seq`를 1씩 밀어 씀(`+ 1`) | 대상 24와 PIN | PIN | 잡힘(대상 밖의 기존 시험) | 유효 | 대상 24개는 모두 통과한다. 새 항목과 무관하게 모든 run에 똑같이 들어가는 변경이라 보존 비교는 볼 수 없고, E8과 E6은 `value_json`만 읽는다. 해시를 고정한 PIN이 잡는다. 설계 8.3절이 "snapshot_seq처럼 새 항목이 들어가는 기록을 바꾸는 파괴"로 E3~E8을 확인하라고 적은 것과 다른 관찰이다(아래 6.5). |
| N15 | SIG 463 | `_process`의 갱신 뒤 `_assert_finite_indicator` 호출을 지움 | 대상 24 | G1[poll_nan, retry_after_nan] | 잡힘 | 유효 | G1[retry_after_nan]은 단계 (1)(`GT` 1414행)에서 "DID NOT RAISE"다. |
| N16 | SIG 499 | `self._queue.publish(persisted)`를 지움 | 대상 24 | G1[unchanged, retry_after_nan] | 잡힘 | 유효 | G1[unchanged]는 `assert len(published) == 2`(`GT` 1386행)에서 실패한다. 이번에 바뀌기 전의 `_persisted_signals`는 queue를 넘기지 않아 발행을 볼 수 없었다(`git diff e364b41 HEAD`). |
| N17 | SIG 498 | registry에 새 항목이 있으면 발행하지 않음(저장은 그대로) | 대상 24 | G1[unchanged, retry_after_nan] | 잡힘 | 유효 | **바뀐 G1[unchanged]의 발행 비교가 하는 일을 보이는 파괴다.** 저장 목록은 두 registry에서 같고 발행 목록만 다르다. 바뀌기 전의 G1[unchanged]은 저장 목록만 비교했으므로 이 파괴를 볼 수 없었다. 새 항목이 있을 때만 바뀌도록 겨냥한 파괴다. |
| F1 | GT 1339 | 시험 fixture `_EmittingBreakoutProbeStrategy`의 선언에서 새 항목을 지움(EMA(9)만 남김) | G1[retry_after_nan] | G1[retry_after_nan] | 잡힘 | 유효(시험 fixture 파괴) | **설계 8.3절과 11.7절 지적 5의 예상을 확인했다.** 단계 (1)(`GT` 1413~1414행)에서 실제 메시지가 `indicator EMA(period=9) emitted a non-finite value`라 실패한다. 11.7절 전의 단언(`match="non-finite"`)이었다면 통과했을 자리다. 제품 코드가 아니라 시험 파일에 넣은 파괴이며 같은 방법으로 되돌렸다. |

### 6.4 집계

표의 행은 37개다. 다시 적용한 첫 회차의 파괴 17개(6.2절)는 모두 잡혔다. 새 파괴 20개(6.3절: N1~N18 열여덟과 N11b, F1)는 19개가 잡히고 1개(N11)가 살아남았다.
합하면 잡힘 36개, 살아남음 1개다(17 + 20 = 37, 36 + 1 = 37; 표의 "결과" 열을 다시 세어 확인했다). 잡힌 36개 가운데 N10과 N14는 이번 대상 24개가 아니라
기존 시험 PIN(`test_hashed_evidence_content_is_pinned_to_its_schema_version`, `services/backtest-service/tests/test_engine_and_harness.py` 3889행)이 잡았다.
F1은 시험 fixture에 넣은 파괴다. 파괴 적용은 모두 49번이다. 37개 행에 한 번씩, 첫 실행에서 M14의 결과를 출력하던 실행 스크립트 오류(되돌리기와 blob 확인은 끝난 뒤였다)로 M14를 한 번 더, G1 `retry_after_nan`의 실패 단계를 보려고 11개 파괴(M8, M9, M11, M12, M21, X8, X10, X14, N15, N16, N17)를 한 번씩 더 적용했다. 재적용은 행으로 세지 않았다.

**살아남은 파괴.**

| id | 판정 | 근거 |
|---|---|---|
| N11 | 무효한 파괴(시험이 지나는 경로 밖) | 위 표의 비고와 같다. 같은 의도를 실제 해석 경로(`series_resolution.py`)에 넣은 N11b는 E5가 잡았다. |

**살아남은 유효한 파괴는 없다.** 따라서 이번 회차에 더할 시험은 없다.

### 6.5 설계 예상과 다른 관측, 그리고 파괴로 확인하지 못한 단언

- G1 `retry_after_nan`의 실패 자리: 설계 8.3절은 새 항목을 registry에서 빼는 파괴와 M11에서 실패할 것으로 예상했다. M11은 예상대로 단계 (1)에서 EMA의 메시지로 실패했다. registry에서 빼는 X14와 M12는 단계 (1)이 아니라 시작에서 `KeyError`로 실패한다. fixture 전략이 새 항목을 선언하기 때문이며, 잡힌다는 결론은 같다. 단계 (3)(103번 실패, 104번 성공)에 달린 파괴로는 X8과 X10이 1435행에서 실패해, 단계 (3)이 51봉 창의 `warmed_up` 조건을 본다는 것을 확인했다. M8과 M9는 단계 (3)까지 가지 않고 시작에서 실패한다.
- `snapshot_seq`: 설계 8.3절은 E3~E8을 "`snapshot_seq`나 `enabled_reason`처럼 새 항목이 들어가는 기록을 바꾸는 파괴"로 확인하라고 적었다. `enabled_reason`(N12)은 E6과 E7이 잡았다. `snapshot_seq`를 상수로 만든 N13은 UNIQUE 제약으로 거의 모든 E 시험이 잡았지만, 1씩 밀어 쓴 N14는 E3~E8이 잡지 못했다. N14는 새 항목과 무관하게 모든 run에 똑같이 들어가는 변경이고, E3~E8은 새 항목이 있는 run과 없는 run을 비교하거나 `value_json`만 읽기 때문이다. 기존 PIN이 잡으므로 빠진 시험은 아니다.
- E8의 `TRADE_FEATURE_SNAPSHOT` 0행 단언: 이 단언을 깨는 제품 파괴는 넣지 않았다. `TRADE_FEATURE_SNAPSHOT`은 `_complete_trade`(`engine.py` 1692행)에서만 기록되고 거래 없는 run은 그 함수에 닿지 않으므로, 이 단언을 깨려면 쓰기 자체를 새로 끼워 넣어야 한다. E8이 잡은 파괴(M8, M9, M12, M19, M21, X5~X7, X14, N7, N13)는 모두 E6도 잡았다.
- E4와 E7의 "새 항목이 주문 경로에 닿는" 파괴(N8, N9): Engine에는 새 항목의 값을 주문 경로로 넘기는 일반 코드가 없어, 새 항목의 값이 mapping에 있을 때만 바뀌도록 겨냥해 넣었다. 두 시험 모두 잡았다. 새 항목과 무관한 순서 변경(N10)은 두 run에 똑같이 들어가 이 비교들로는 볼 수 없고, PIN이 잡는다(설계 V48과 같다).

### 6.6 끝난 뒤의 작업 트리

| 확인 | 결과 |
|---|---|
| 마지막 파괴(N18)를 되돌린 뒤 대상 24개와 PIN | 25 passed |
| 이 절을 쓰기 전 `git status --porcelain --untracked-files=all` | `?? .env.bak-m4pro` 한 줄(기준선과 같다) |
| 이 절을 쓰기 전 `git diff --stat` | 빈 출력 |
| 파괴마다 되돌린 뒤의 blob 비교 | 49번의 적용 모두 HEAD blob과 같다 |

이 절을 쓴 뒤의 `git status --porcelain --untracked-files=all`은 기준선에 ` M docs/acceptance-issue-65.md` 한 줄만 더해진 것이어야 한다.
파괴마다의 pytest 출력 전문(`logs/<id>.log`, G1 `retry_after_nan`만 다시 돌린 것은 `logs/<id>.retry.log`), 결과 JSON(`summary.json`, `summary.retry.json`),
실행 기록(`run-all.out`)은 세션 scratch 디렉터리의 `accept2/` 아래에 있으며 커밋 대상이 아니다.
