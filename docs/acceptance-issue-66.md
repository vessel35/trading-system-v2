# 이슈 #66 인수 시험 기록: 선언한 series의 이전 봉 값 창(`history_depth`)

- 브랜치: `feat/issue-66-series-history-depth`, 시험 대상 커밋: `6718593`(로컬, push 전)
- 설계 문서: `docs/design-issue-66-series-history-depth.md`(2절, 5절, 6절, 7절, 11절을 기준으로 삼았다)
- 수행: stage 7 인수 시험 agent(Opus 5.5, effort high), 2026-12-21
- 기준선: 시작할 때 `git status --porcelain --untracked-files=all`의 출력은 `?? .env.bak-m4pro` 한 줄이었다.

## 1. 방법

production 코드(시험 파일이 아닌 파일)에 결함을 하나씩 일부러 넣고, 그 결함을 잡아야 하는 시험과 설계 7절의 시험 계획 표가
그 경로에 지정한 시험을 돌렸다. 시험이 하나라도 실패하면 "잡힘", 모두 통과하면 "잡히지 않음"으로 적었다. 잡히지 않은 변이는
시험이 빠진 것인지, 변이가 동작을 바꾸지 않아 무효인 것인지를 코드와 시험을 읽어 판정했다. 시험은 추가하지 않았다.

- 변이는 Edit 도구로 넣고 같은 도구로 원래 문자열로 되돌렸다. 되돌릴 때마다 `git diff --stat`의 출력이 비어 있는 것을 확인했다.
  아래 표의 "되돌림" 열의 "확인"은 이 확인을 뜻한다.
- 오래된 bytecode가 변이를 가리지 않도록 변이마다 다른 `PYTHONPYCACHEPREFIX`를 썼다.
- 모든 명령은 저장소 루트(`/Users/vincent/Projects/trading-system-v2`)에서 다음 형식으로 돌렸다. `<n>`은 표의 번호이고 `<경로>`는 표의
  "시험 명령의 경로" 열이다.

  ```
  PYTHONPYCACHEPREFIX=/private/tmp/claude-501/s/857413370181/scratchpad/pyc_mut_<n> \
    .venv/bin/python -m pytest <경로> -q -p no:cacheprovider --tb=line -rf
  ```

  지시받은 형식은 `-q -x`였지만, `-x`는 첫 실패에서 멈추어 잡은 시험의 이름을 하나만 남기므로 `-x`를 빼고 돌렸다. 대신 경로를
  그 변이에 관계된 시험 파일로 좁혔다. `-p no:cacheprovider`는 `.pytest_cache`를 쓰지 않으려고, `--tb=line -rf`는 실패한 시험의
  이름을 남기려고 더했다. mypy는 돌리지 않았다(시험 파일 안에서 mypy를 부르는 `test_run_config.py`의 두 시험은 예외이며 12a에 적었다).
- backtest-service 시험을 `-m integration`이나 `-m acceptance`로 돌리지 않았고, DB에 쓰지 않았고, docker를 쓰지 않았고, 배포된 여덟
  전략 모듈과 서버를 건드리지 않았다.
- 시험 출력의 일부 노드 ID가 `services/core-lib::<시험 이름>`처럼 찍힌 것은 여러 서비스의 시험 파일을 한 번에 넘길 때 pytest가
  rootdir 기준으로 줄여 쓴 표시다. 아래 표에는 그 시험이 들어 있는 파일 이름을 붙여 적는다.

시험 파일의 경로는 다음과 같다. 표에는 경로 전체를 적는다.

| 파일 이름 | 경로 |
|---|---|
| `test_engine_and_harness.py` | `services/backtest-service/tests/test_engine_and_harness.py` |
| `test_synthetic_dry_run.py` | `services/backtest-service/tests/test_synthetic_dry_run.py` |
| `test_run_config.py` | `services/backtest-service/tests/test_run_config.py` |
| `test_strategy_contract_engine_layer.py` | `services/backtest-service/tests/test_strategy_contract_engine_layer.py` |
| `test_signal_generation.py` | `services/signal-service/tests/test_signal_generation.py` |
| `test_series_history.py` | `services/core-lib/tests/test_series_history.py` |
| `test_series_resolution.py` | `services/core-lib/tests/test_series_resolution.py` |
| `test_core_lib_capabilities.py` | `services/core-lib/tests/test_core_lib_capabilities.py` |
| `test_strategy_manager.py` | `services/core-lib/tests/test_strategy_manager.py` |
| `test_strategy_base.py` | `services/core-lib/tests/test_strategy_base.py` |
| `test_author_check_stages.py` | `services/trading-plugins/tests/test_author_check_stages.py` |
| `test_scaffold.py` | `services/trading-plugins/tests/test_scaffold.py` |
| `test_strategy_contract_suite.py` | `services/trading-plugins/tests/test_strategy_contract_suite.py` |
| `test_strategy_runnability.py` | `services/web-api/tests/test_strategy_runnability.py` |

production 파일의 경로는 다음과 같다. 줄 번호는 커밋 `6718593`의 줄이다.

| 파일 이름 | 경로 |
|---|---|
| `engine.py` | `services/backtest-service/backtest_service/engine/engine.py` |
| `run_config.py` | `services/backtest-service/backtest_service/config/run_config.py` |
| `service.py` | `services/signal-service/signal_service/application/service.py` |
| `history.py` | `services/core-lib/core_lib/series/history.py` |
| `series/__init__.py` | `services/core-lib/core_lib/series/__init__.py` |
| `series_resolution.py` | `services/core-lib/core_lib/series_resolution.py` |
| `reconciliation.py` | `services/core-lib/core_lib/strategy/reconciliation.py` |
| `base.py` | `services/core-lib/core_lib/strategy/base.py` |
| `author_check.py` | `services/trading-plugins/trading_plugins/author_check.py` |
| `scaffold.py` | `services/trading-plugins/trading_plugins/scaffold.py` |
| `repository.py` | `services/web-api/web_api/repository.py` |

## 2. 결과 요약

변이는 모두 57개다. 54개는 시험이 잡았고 3개(9f, 9g, 16c)는 잡히지 않았다. 잡히지 않은 셋은 모두 변이가 실제 동작을 바꾸므로
무효가 아니며, 시험이 빠진 경우다(4절). 지시받은 필수 변이 18종은 모두 수행했고, 그 가운데 9번과 16번 항목의 일부 변형이 잡히지
않았다. 모든 변이는 되돌렸고 마지막 확인은 5절에 적었다.

## 3. 변이 표

### 3.1 지시받은 변이 (1–18)

| 번호 | 파일과 줄, 넣은 결함 | 시험 명령의 경로 | 실패한 시험 | 판정 | 되돌림 |
|---|---|---|---|---|---|
| 1 | `engine.py` 2349행 `_update_indicators`. 창을 가진 실행 timeframe key는 판단 봉 대신 `self._evaluation`의 다음 봉으로 `update`한다. 판단 봉 t에서 t+1 봉의 값이 창과 현재 값에 들어간다(미래 참조, 한 봉 늦은 창) | `services/backtest-service/tests/test_engine_and_harness.py services/backtest-service/tests/test_synthetic_dry_run.py` | 8 실패, 215 통과. `test_engine_and_harness.py`의 `test_a_declared_history_depth_passes_earlier_values_aligned_with_candles`, `test_a_strategy_warmup_larger_than_the_window_keeps_the_window_full`, `test_a_policy_warmup_larger_than_the_window_keeps_the_window_full`, `test_a_history_depth_widens_the_bounded_read_and_its_retry`, `test_a_window_differs_from_signal_generation_when_a_parity_condition_breaks`, `test_an_earlier_value_is_the_value_its_bar_produced`, `test_an_execution_gap_keeps_the_window_aligned_with_candles`, `test_the_document_07_retest_rule_is_expressible_within_a_history_depth` | 잡힘 | 확인 |
| 2 | `history.py` 148–150행 `SeriesHistoryWindows.strategy_indicators`. 창을 `(w[0],) + w[:-1]`로 내보낸다. 길이 D는 그대로이고 판단 봉 값이 빠지며 모든 원소가 한 봉 이르다 | `services/core-lib/tests/test_series_history.py services/backtest-service/tests/test_engine_and_harness.py services/signal-service/tests/test_signal_generation.py` | 25 실패, 232 통과. `test_series_history.py`: `test_series_history_windows_assemble_a_fresh_tuple_per_call`, `test_series_history_windows_refuse_a_window_out_of_step`. `test_engine_and_harness.py`: `test_a_declared_history_depth_passes_earlier_values_aligned_with_candles`, `test_a_strategy_warmup_larger_than_the_window_keeps_the_window_full`, `test_a_policy_warmup_larger_than_the_window_keeps_the_window_full`, `test_a_history_depth_widens_the_bounded_read_and_its_retry`, `test_a_window_differs_from_signal_generation_when_a_parity_condition_breaks`, `test_a_longer_timeframe_history_holds_only_closed_bars`, `test_an_execution_gap_keeps_the_window_aligned_with_candles`, `test_a_state_that_reuses_its_dictionary_cannot_change_earlier_window_values`의 세 경우(`preload`, `execution-gap`, `crowded-upper`), `test_more_upper_bars_than_the_depth_close_inside_one_decision`, `test_several_windowed_series_of_different_shapes_and_depths`, `test_a_policy_reads_the_deciding_value_of_a_series_the_strategy_reads_as_a_window`, `test_history_windows_are_reconstructible_from_indicator_snapshots`, `test_a_flat_band_is_accepted_in_a_window_and_decoded_from_evidence`, `test_the_document_07_retest_rule_is_expressible_within_a_history_depth`. `test_signal_generation.py`: `test_signal_generation_passes_the_backtest_history_window_on_the_run_timeframe`, `test_signal_generation_rebuilds_the_window_after_a_gap_or_backlog`, `test_a_state_that_reuses_its_dictionary_cannot_change_earlier_signal_window_values`, `test_the_runner_rewarms_a_windowed_session_after_each_recovery_exception`, `test_a_failed_poll_cannot_advance_a_window_twice`, `test_a_failed_rewarm_of_a_windowed_session_can_be_retried`, `test_a_flat_band_in_a_signal_window_is_accepted_like_the_engine` | 잡힘 | 확인 |
| 2b | `engine.py` 2358행 `_update_indicators`. 창에 새 값 대신 직전 현재 값을 붙인다(Engine 쪽에서 판단 봉 값이 빠짐) | `services/backtest-service/tests/test_engine_and_harness.py` | 22 실패, 173 통과. 창 끝이 현재 값과 다른 객체라서 `strategy_indicators`의 "out of step" 검사가 전략 호출 전에 멈춘다. 예: `test_the_engine_stops_when_a_history_window_is_out_of_step`, `test_a_declared_history_depth_passes_earlier_values_aligned_with_candles`, `test_a_legacy_trading_signal_strategy_receives_its_window`, `test_a_declared_history_depth_is_recorded_in_resolved_indicators`, `test_history_windows_are_reconstructible_from_indicator_snapshots`, `test_the_document_07_retest_rule_is_expressible_within_a_history_depth` 외 창을 쓰는 Engine 시험 전부 | 잡힘(실행 중 검사) | 확인 |
| 3a | `history.py` 54행 `seed_and_buffer`. 시드 구간을 `candles[: len − k + 1]`로 늘려 첫 update 봉이 시드에도 들어가고 다시 `update`된다 | `services/core-lib/tests/test_series_history.py services/backtest-service/tests/test_engine_and_harness.py services/signal-service/tests/test_signal_generation.py` | 23 실패, 234 통과. `test_series_history.py`: `test_seed_and_buffer_reproduces_the_baseline_calls_for_zero_and_one_update`, `test_seed_and_buffer_checks_each_update_and_rejects_a_bad_split`, `test_seed_and_buffer_keeps_each_value_when_a_state_reuses_its_dictionary`, `test_seed_and_buffer_returns_the_very_value_of_a_series_without_a_window`. `test_engine_and_harness.py`: `test_an_undeclared_run_keeps_the_baseline_series_call_trace`, `test_a_declared_history_depth_passes_earlier_values_aligned_with_candles`, `test_a_strategy_warmup_larger_than_the_window_keeps_the_window_full`, `test_a_policy_warmup_larger_than_the_window_keeps_the_window_full`, `test_a_history_depth_widens_the_bounded_read_and_its_retry`, `test_a_window_differs_from_signal_generation_when_a_parity_condition_breaks`, `test_a_longer_timeframe_history_holds_only_closed_bars`, `test_an_earlier_value_is_the_value_its_bar_produced`, `test_an_execution_gap_keeps_the_window_aligned_with_candles`, `test_more_upper_bars_than_the_depth_close_inside_one_decision`. `test_signal_generation.py`: `test_live_bollinger_breakout_start_and_poll_paths[other_old_nan]`, `test_an_undeclared_session_keeps_the_baseline_series_call_trace`, `test_signal_generation_passes_the_backtest_history_window_on_the_run_timeframe`, `test_signal_generation_rebuilds_the_window_after_a_gap_or_backlog`, `test_a_state_that_reuses_its_dictionary_cannot_change_earlier_signal_window_values`, `test_the_runner_rewarms_a_windowed_session_after_each_recovery_exception`, `test_a_failed_poll_cannot_advance_a_window_twice`, `test_a_failed_rewarm_of_a_windowed_session_can_be_retried`, `test_a_longer_timeframe_depth_one_start_keeps_its_seed_slice` | 잡힘 | 확인 |
| 3b | `history.py` 54행. 시드 구간을 `candles[: len − k − 1]`로 줄여 봉 하나가 시드에도 update에도 들어가지 않는다 | 3a와 같다 | 34 실패, 223 통과. 3a의 시험에 더해 기존 시험 `test_engine_and_harness.py`의 `test_multi_timeframe_series_aligns_without_future_values_and_records_its_source`, `test_engine_passes_exactly_the_six_declared_inputs`, `test_a_strategy_receives_one_value_per_resolved_series_at_each_bar`와 `test_signal_generation.py`의 `test_live_multi_timeframe_alignment_uses_the_same_resolved_key`, 신규 `test_history_depth_extends_the_warmup_of_its_stream`, `test_a_series_without_a_window_passes_the_very_object_its_state_returned`, `test_a_series_without_a_finalized_value_stops_the_decision`, `test_a_declared_history_depth_is_recorded_in_resolved_indicators`, `test_history_windows_are_reconstructible_from_indicator_snapshots`, `test_signal_generation_refuses_a_history_depth_on_another_timeframe` 등 | 잡힘 | 확인 |
| 3c | `series_resolution.py` 103행 `ResolvedSeriesSpec.preload_updates`. 실행 timeframe에서 D가 2 이상이면 k를 D − 1 대신 D로 준다(시드가 한 봉 짧고 update가 한 번 많다) | `services/core-lib/tests/test_series_resolution.py services/core-lib/tests/test_series_history.py services/backtest-service/tests/test_engine_and_harness.py services/signal-service/tests/test_signal_generation.py` | 4 실패, 269 통과. `test_series_resolution.py::test_required_bars_and_preload_updates_follow_the_declared_depth`, `test_engine_and_harness.py`의 `test_a_declared_history_depth_is_recorded_in_resolved_indicators`, `test_history_windows_are_reconstructible_from_indicator_snapshots`, `test_a_flat_band_is_accepted_in_a_window_and_decoded_from_evidence` | 잡힘. 이 변이는 창의 tuple을 바꾸지 않는다(시드 뒤의 봉 수가 같아 probe의 `seen`도 같고, deque가 넘친 원소를 버린다). 바뀌는 것은 preload의 `is_warmup` 1 행 수(D − 1개가 D개)뿐이므로 Evidence 시험과 단위 시험이 잡고, signal 시험이 통과하는 것은 예상과 같다 | 확인 |
| 4 | `engine.py` 2349행. 창을 가진 실행 timeframe key의 값을 판단마다 새 상태로 다시 만든다. 새 상태는 읽은 실행 흐름 이력에서 원천 봉 이전의 모든 봉(preload보다 긴 구간)으로 시드한 뒤 원천 봉을 `update`한다 | `services/backtest-service/tests/test_engine_and_harness.py` | 7 실패, 188 통과. `test_a_declared_history_depth_passes_earlier_values_aligned_with_candles`, `test_a_strategy_warmup_larger_than_the_window_keeps_the_window_full`, `test_a_policy_warmup_larger_than_the_window_keeps_the_window_full`, `test_a_history_depth_widens_the_bounded_read_and_its_retry`, `test_a_window_differs_from_signal_generation_when_a_parity_condition_breaks`, `test_an_earlier_value_is_the_value_its_bar_produced`, `test_an_execution_gap_keeps_the_window_aligned_with_candles` | 잡힘 | 확인 |
| 5 | `engine.py` 2335행. 창을 가진 key가 있는 다른 timeframe 흐름에서 상위 봉을 `close_time ≤ 판단 봉 마감` 대신 `open_time < 판단 봉 마감`으로 고른다. 아직 마감되지 않은 상위 봉의 값이 창에 들어간다 | `services/backtest-service/tests/test_engine_and_harness.py` | 3 실패, 192 통과. `test_a_longer_timeframe_history_holds_only_closed_bars`, `test_more_upper_bars_than_the_depth_close_inside_one_decision`, `test_history_windows_are_reconstructible_from_indicator_snapshots` | 잡힘 | 확인 |
| 6a | `engine.py` 1971행 `_warmups_by_stream`. `resolved.required_bars` 대신 `resolved.min_history`를 쓴다(warm-up이 D − 1봉 늘지 않음) | `services/backtest-service/tests/test_engine_and_harness.py` | 22 실패, 173 통과. `test_history_depth_extends_the_warmup_of_its_stream`, `test_a_history_depth_widens_the_bounded_read_and_its_retry`, `test_a_declared_history_depth_passes_earlier_values_aligned_with_candles`, `test_a_policy_warmup_larger_than_the_window_keeps_the_window_full`, `test_a_window_differs_from_signal_generation_when_a_parity_condition_breaks`, `test_a_declared_depth_reseeds_the_other_series_of_its_stream`, `test_a_longer_timeframe_history_holds_only_closed_bars`, `test_an_earlier_value_is_the_value_its_bar_produced`, `test_an_execution_gap_keeps_the_window_aligned_with_candles`, `test_a_state_that_reuses_its_dictionary_cannot_change_earlier_window_values`의 세 경우, `test_more_upper_bars_than_the_depth_close_inside_one_decision`, `test_several_windowed_series_of_different_shapes_and_depths`, `test_a_legacy_trading_signal_strategy_receives_its_window`, `test_a_policy_reads_the_deciding_value_of_a_series_the_strategy_reads_as_a_window`, `test_the_engine_stops_when_a_history_window_is_out_of_step`, `test_a_series_without_a_finalized_value_stops_the_decision`, `test_a_declared_history_depth_is_recorded_in_resolved_indicators`, `test_history_windows_are_reconstructible_from_indicator_snapshots`, `test_a_flat_band_is_accepted_in_a_window_and_decoded_from_evidence`, `test_the_document_07_retest_rule_is_expressible_within_a_history_depth`. `test_a_strategy_warmup_larger_than_the_window_keeps_the_window_full`이 통과한 것은 그 시험에서 전략 `min_history` 20이 R을 정하기 때문이며 예상과 같다 | 잡힘 | 확인 |
| 6b | `service.py` 183행 `start`. `required_warmups`에 `spec.required_bars` 대신 `spec.min_history`를 쓴다 | `services/signal-service/tests/test_signal_generation.py` | 8 실패, 38 통과. `test_signal_generation_passes_the_backtest_history_window_on_the_run_timeframe`, `test_signal_generation_rebuilds_the_window_after_a_gap_or_backlog`, `test_a_state_that_reuses_its_dictionary_cannot_change_earlier_signal_window_values`, `test_the_runner_rewarms_a_windowed_session_after_each_recovery_exception`, `test_a_failed_poll_cannot_advance_a_window_twice`, `test_a_failed_rewarm_of_a_windowed_session_can_be_retried`, `test_the_signal_window_guard_stops_before_the_strategy`, `test_a_flat_band_in_a_signal_window_is_accepted_like_the_engine` | 잡힘 | 확인 |
| 6c | `series_resolution.py` 88행 `required_bars`. `W + D − 1` 대신 `W + D`(한 봉 많음, D 1에도 영향) | `services/core-lib/tests/test_series_resolution.py services/backtest-service/tests/test_engine_and_harness.py services/signal-service/tests/test_signal_generation.py` | 154 실패, 103 통과. 예: `test_history_depth_extends_the_warmup_of_its_stream`, `test_a_declared_history_depth_is_recorded_in_resolved_indicators`, 기존 `test_finalized_candle_uses_core_incremental_state_and_adaptee_contract`, `test_live_bollinger_breakout_start_and_poll_paths`의 여러 경우, `test_an_undeclared_session_keeps_the_baseline_series_call_trace`, `test_signal_generation_passes_the_backtest_history_window_on_the_run_timeframe` | 잡힘 | 확인 |
| 7a | `series_resolution.py` 226행 `series_specs_from_descriptors`. 같은 series의 D를 최댓값 대신 첫 선언의 값으로 합친다(`deepest.setdefault`) | `services/core-lib/tests/test_series_resolution.py services/core-lib/tests/test_strategy_manager.py services/backtest-service/tests/test_engine_and_harness.py services/signal-service/tests/test_signal_generation.py services/trading-plugins/tests/test_strategy_contract_suite.py` | 1 실패, 429 통과. `test_series_resolution.py::test_duplicate_declarations_keep_the_deepest_history` | 잡힘. 잡는 시험은 단위 시험 하나다(6절 관찰 1) | 확인 |
| 7b | `reconciliation.py` 203행 `_indicator_identities`. 등록 행 비교에서 같은 identity의 D를 최댓값 대신 첫 값으로 둔다 | `services/core-lib/tests/test_strategy_manager.py services/web-api/tests/test_strategy_runnability.py` | 2 실패, 56 통과. `test_strategy_manager.py::test_catalog_comparison_uses_the_effective_history_depth`, `test_strategy_runnability.py::test_a_registered_depth_that_differs_from_the_code_is_unrunnable_and_refused_by_the_manager[code-3-and-5-row-5]` | 잡힘 | 확인 |
| 8 | `history.py` 138행 `strategy_indicators`. 창이 없는 key의 값을 `(value,)` 한 원소 tuple로 넘긴다(선언하지 않은 series의 모양이 바뀜) | `services/core-lib/tests/test_series_history.py services/backtest-service/tests/test_engine_and_harness.py services/signal-service/tests/test_signal_generation.py services/core-lib/tests/test_core_lib_capabilities.py` | 28 실패, 247 통과. `test_series_history.py::test_series_history_windows_assemble_a_fresh_tuple_per_call`. 기존 Engine 시험 `test_vessel_reference_end_to_end_dry_run_is_complete_and_deterministic`, `test_vessel_legacy_money_fields_move_before_backtest_execution`, `test_vessel_reference_entry_and_exit_timing_and_direction_are_characterized`, `test_vessel_hold_decision_is_recorded_in_evidence`, `test_vessel_turtle_uses_only_prior_finalized_daily_n_and_records_plan`, `test_resolved_manual_policy_has_stable_config_and_evidence_hash`, `test_declared_pattern_reaches_backtest_strategy_and_evidence`, `test_a_strategy_receives_one_value_per_resolved_series_at_each_bar`, `test_paired_series_waits_for_a_close_without_future_reference_values_and_records_source`, `test_paired_series_does_not_advance_when_only_the_primary_bar_closes`, `test_auto_declaration_resolves_and_records_the_new_entry`, `test_a_run_without_a_trade_records_the_new_entry_without_trade_features`, `test_series_are_seeded_from_the_longest_warmup_on_their_stream`, 신규 `test_a_declared_depth_reseeds_the_other_series_of_its_stream`, `test_a_series_without_a_window_passes_the_very_object_its_state_returned`, `test_several_windowed_series_of_different_shapes_and_depths`. signal 시험 `test_finalized_candle_uses_core_incremental_state_and_adaptee_contract`, `test_live_vessel_legacy_money_fields_move_before_strategy_resolution`, `test_live_paired_series_matches_backtest_alignment_and_never_reuses_a_reference_bar`, `test_declared_pattern_reaches_signal_strategy_input`, `test_live_bollinger_breakout_start_and_poll_paths`의 `ok`, `poll_nan`, `aged_nan`, `crossing`, `test_a_signal_series_without_a_window_passes_the_very_object_its_state_returned`, `test_signal_generation_refuses_a_history_depth_on_another_timeframe`, `test_a_longer_timeframe_depth_one_start_keeps_its_seed_slice` | 잡힘 | 확인 |
| 9a | `engine.py` 2353–2354행. 창을 가진 key의 `capture_series_value` 복사를 뺀다(상태가 다시 쓰는 dict가 이전 창 원소와 같은 객체가 됨) | `services/backtest-service/tests/test_engine_and_harness.py` | 3 실패, 192 통과. `test_a_state_that_reuses_its_dictionary_cannot_change_earlier_window_values[preload]`, `[execution-gap]`, `[crowded-upper]` | 잡힘 | 확인 |
| 9b | `history.py` 61행 `seed_and_buffer`. `windowed`가 참이어도 preload 값을 복사하지 않는다 | `services/core-lib/tests/test_series_history.py services/backtest-service/tests/test_engine_and_harness.py services/signal-service/tests/test_signal_generation.py` | 6 실패, 251 통과. `test_series_history.py`의 `test_seed_and_buffer_keeps_each_value_when_a_state_reuses_its_dictionary`, `test_seed_and_buffer_returns_the_very_value_of_a_series_without_a_window`, Engine의 `test_a_state_that_reuses_its_dictionary_cannot_change_earlier_window_values`의 세 경우, signal의 `test_a_state_that_reuses_its_dictionary_cannot_change_earlier_signal_window_values` | 잡힘 | 확인 |
| 9c | `service.py` 515–516행 `_process`. 창을 가진 key의 복사를 뺀다 | `services/signal-service/tests/test_signal_generation.py` | 1 실패, 45 통과. `test_a_state_that_reuses_its_dictionary_cannot_change_earlier_signal_window_values` | 잡힘 | 확인 |
| 9d | `engine.py` 2353–2354행. 복사를 모든 key에 한다(깊이 1 series의 `OrderedDict` 형식과 객체 동일성이 바뀜) | `services/backtest-service/tests/test_engine_and_harness.py` | 1 실패, 194 통과. `test_a_series_without_a_window_passes_the_very_object_its_state_returned` | 잡힘 | 확인 |
| 9e | `history.py` 61행. preload의 모든 값을 복사한다(깊이 1 series도) | `services/core-lib/tests/test_series_history.py services/backtest-service/tests/test_engine_and_harness.py services/signal-service/tests/test_signal_generation.py` | 3 실패, 254 통과. `test_seed_and_buffer_returns_the_very_value_of_a_series_without_a_window`, `test_a_series_without_a_window_passes_the_very_object_its_state_returned`, `test_a_signal_series_without_a_window_passes_the_very_object_its_state_returned` | 잡힘 | 확인 |
| 9f | `service.py` 515–516행 `_process`. 복사를 모든 key에 한다. 실행 timeframe과 paired의 깊이 1 값이 상태가 돌려준 객체 대신 새 `dict`가 된다 | `services/signal-service/tests/test_signal_generation.py` | 없음. 46 통과 | **잡히지 않음. 시험이 빠졌다**(4절) | 확인 |
| 9g | `engine.py` 2353행. 복사 조건을 `key in self._history_windows or timeframe == execution_timeframe`으로 넓힌다(실행 timeframe의 깊이 1 값만 복사됨) | `services/backtest-service/tests/test_engine_and_harness.py` | 없음. 195 통과 | **잡히지 않음. 시험이 빠졌다**(4절) | 확인 |
| 9h | `history.py` 148–150행 `strategy_indicators`. 창의 dict 원소를 복사하지 않고 넘긴다(전략이 받은 dict를 고치면 창이 오염됨) | `services/core-lib/tests/test_series_history.py services/backtest-service/tests/test_engine_and_harness.py services/signal-service/tests/test_signal_generation.py` | 2 실패, 255 통과. `test_series_history_windows_assemble_a_fresh_tuple_per_call`, `test_several_windowed_series_of_different_shapes_and_depths` | 잡힘 | 확인 |
| 10 | `service.py` 168행 `start`. 다른 timeframe의 D 2 이상 거부 조건을 끈다(`if False and ...`) | `services/signal-service/tests/test_signal_generation.py` | 1 실패, 45 통과. `test_signal_generation_refuses_a_history_depth_on_another_timeframe` | 잡힘 | 확인 |
| 11 | `series_resolution.py` 50행 `ResolvedSeriesSpec.__post_init__`. paired series의 D 2 이상 거부를 끈다 | `services/core-lib/tests/test_series_resolution.py services/signal-service/tests/test_signal_generation.py services/trading-plugins/tests/test_author_check_stages.py services/backtest-service/tests/test_engine_and_harness.py` | 3 실패, 281 통과. `test_series_resolution.py::test_a_paired_series_refuses_a_history_depth`, `test_signal_generation.py::test_signal_generation_refuses_a_paired_history_depth`, `test_author_check_stages.py::test_stage_two_reports_each_history_depth_refusal_by_rule` | 잡힘 | 확인 |
| 12a | `run_config.py` 483행 `_validate_explicit_indicators`. `history_depth` key 거부를 끈다(검사하는 key 이름을 `history_depth_disabled`로 바꿈). 첫 시도는 `if False and ...`였는데, `test_run_config.py`의 두 시험이 이 파일에 mypy를 돌려 "unreachable" 오류로 함께 실패했으므로 그 시도는 버리고 mypy에 중립인 형태로 다시 돌렸다 | `services/backtest-service/tests/test_run_config.py` | 1 실패, 32 통과. `test_explicit_indicators_refuse_a_history_depth` | 잡힘 | 확인 |
| 12b | `series_resolution.py` 275행 `resolve_series_specs`. `explicit` 항목의 `history_depth` 거부를 끈다 | `services/core-lib/tests/test_series_resolution.py services/backtest-service/tests/test_engine_and_harness.py` | 1 실패, 210 통과. `test_every_mode_must_compute_a_series_declared_with_a_depth` | 잡힘 | 확인 |
| 13 | `reconciliation.py` 200행 `_indicator_identities`. 형식은 검사하되 비교에 쓰는 D를 언제나 1로 둔다(등록 행 비교가 `history_depth`를 무시함) | `services/core-lib/tests/test_strategy_manager.py services/web-api/tests/test_strategy_runnability.py` | 3 실패, 55 통과. `test_catalog_comparison_uses_the_effective_history_depth`, `test_a_registered_depth_that_differs_from_the_code_is_unrunnable_and_refused_by_the_manager[row-without-depth]`, `[row-depth-3]` | 잡힘 | 확인 |
| 13b | `reconciliation.py` 171–172행 `catalog_declaration_mismatch`. 형식이 틀린 등록 행을 불일치 문구로 바꾸는 `except (TypeError, ValueError)`를 `except (KeyboardInterrupt,)`로 좁혀 예외가 그대로 나간다 | 13과 같다 | 2 실패, 56 통과. `test_strategy_manager.py::test_a_malformed_declared_depth_is_a_declaration_mismatch`, `test_strategy_runnability.py::test_a_malformed_registered_depth_leaves_the_listing_and_other_rows_intact` | 잡힘 | 확인 |
| 14 | `series_resolution.py` 305행 `resolve_series_specs`. `mode`가 `all`이면 계산하지 않는 깊은 선언(`EMA@4h` D 3)을 거부하지 않고 넘어간다 | `services/core-lib/tests/test_series_resolution.py services/backtest-service/tests/test_engine_and_harness.py` | 1 실패, 210 통과. `test_every_mode_must_compute_a_series_declared_with_a_depth` | 잡힘 | 확인 |
| 14b | `series_resolution.py` 313행. `all` mode에서 고른 spec에 선언의 D를 붙이지 않는다(창이 말없이 사라짐) | 14와 같다 | 1 실패, 210 통과. 같은 시험 | 잡힘 | 확인 |
| 15a | `engine.py` 648–649행 `preload`. 버퍼한 preload 값의 `is_warmup` 1 행을 쓰지 않는다 | `services/backtest-service/tests/test_engine_and_harness.py services/backtest-service/tests/test_synthetic_dry_run.py` | 5 실패, 218 통과. `test_more_upper_bars_than_the_depth_close_inside_one_decision`, `test_a_declared_history_depth_is_recorded_in_resolved_indicators`, `test_history_windows_are_reconstructible_from_indicator_snapshots`, `test_a_flat_band_is_accepted_in_a_window_and_decoded_from_evidence`, `test_the_document_07_retest_rule_is_expressible_within_a_history_depth` | 잡힘 | 확인 |
| 15b | `engine.py` 2383–2384행 `_update_indicators`. 한 판단 봉에 들어온 값 가운데 마지막을 뺀 값의 `is_warmup` 1 행을 쓰지 않는다 | `services/backtest-service/tests/test_engine_and_harness.py` | 2 실패, 193 통과. `test_more_upper_bars_than_the_depth_close_inside_one_decision`, `test_history_windows_are_reconstructible_from_indicator_snapshots` | 잡힘 | 확인 |
| 15c | `engine.py` 649행. preload 행을 `is_warmup` False로 쓴다 | `services/backtest-service/tests/test_engine_and_harness.py services/backtest-service/tests/test_strategy_contract_engine_layer.py` | 6 실패, 283 통과, 2 건너뜀. `test_a_declared_history_depth_passes_earlier_values_aligned_with_candles`와 `test_a_longer_timeframe_history_holds_only_closed_bars`(감사 결과가 `passed`가 아니라 `diagnostic_only`), `test_more_upper_bars_than_the_depth_close_inside_one_decision`, `test_a_declared_history_depth_is_recorded_in_resolved_indicators`, `test_history_windows_are_reconstructible_from_indicator_snapshots`, `test_a_flat_band_is_accepted_in_a_window_and_decoded_from_evidence` | 잡힘 | 확인 |
| 15d | `engine.py` 542행. `resolved_indicators_json`에 `history_depth`를 쓰지 않는다(조건을 `> 1000`으로 바꿈) | `services/backtest-service/tests/test_engine_and_harness.py services/backtest-service/tests/test_synthetic_dry_run.py` | 5 실패, 218 통과. `test_a_window_differs_from_signal_generation_when_a_parity_condition_breaks`, `test_a_policy_reads_the_deciding_value_of_a_series_the_strategy_reads_as_a_window`, `test_a_declared_history_depth_is_recorded_in_resolved_indicators`, `test_history_windows_are_reconstructible_from_indicator_snapshots`, `test_a_flat_band_is_accepted_in_a_window_and_decoded_from_evidence` | 잡힘 | 확인 |
| 15e | `engine.py` 542행. D 1에도 `history_depth`를 쓴다(조건을 `> 0`으로 바꿈, 모든 기존 Evidence 해시가 바뀜) | `services/backtest-service/tests/test_engine_and_harness.py` | 8 실패, 187 통과. 기존 `test_hashed_evidence_content_is_pinned_to_its_schema_version`, `test_vessel_turtle_uses_only_prior_finalized_daily_n_and_records_plan`, `test_indicator_mode_changes_selection_and_longest_history_owns_warmup`, `test_patternless_strategy_keeps_resolved_indicators_and_values_unchanged`, `test_declared_pattern_reaches_backtest_strategy_and_evidence`, `test_registering_an_indicator_changes_only_all_mode_series_records`, 신규 `test_a_declared_history_depth_is_recorded_in_resolved_indicators`, `test_history_windows_are_reconstructible_from_indicator_snapshots`. `test_a_depth_one_declaration_keeps_the_undeclared_evidence_hash`는 통과했는데, 두 실행이 똑같이 바뀌기 때문이며 고정 해시 시험이 잡는다 | 잡힘 | 확인 |
| 16a | `engine.py` 1291행(정책의 변동성 읽기). 정책이 `strategy_indicators(...)`의 결과를 읽고 tuple이면 첫 원소(가장 오래된 값)를 쓴다 | `services/backtest-service/tests/test_engine_and_harness.py` | 1 실패, 194 통과. `test_a_policy_reads_the_deciding_value_of_a_series_the_strategy_reads_as_a_window` | 잡힘 | 확인 |
| 16b | `engine.py` 1465행 `entry_features`. 진입의 trade feature를 `strategy_indicators(...)`에서 만들고 tuple이면 첫 원소를 쓴다 | `services/backtest-service/tests/test_engine_and_harness.py` | 1 실패, 194 통과. 같은 시험(`TRADE_FEATURE_SNAPSHOT` 단언) | 잡힘 | 확인 |
| 16c | `service.py` 548행 `_process`. `_materialize_decision`에 `indicator_values` 대신 창을 조립한 결과를 넘기고 tuple이면 첫 원소를 쓴다(manual 정책이 판단 봉이 아닌 가장 오래된 값으로 크기를 정함) | `services/signal-service/tests/test_signal_generation.py` | 없음. 46 통과 | **잡히지 않음. 시험이 빠졌다**(4절) | 확인 |
| 16d | `base.py` 248행 `StrategyBase.series`. tuple의 `[-1]` 대신 `[0]`을 돌려준다 | `services/core-lib/tests/test_strategy_base.py services/trading-plugins/tests/test_scaffold.py services/backtest-service/tests/test_engine_and_harness.py` | 1 실패, 219 통과. `test_strategy_base.py::test_series_reads_the_deciding_value_and_series_history_reads_the_window` | 잡힘 | 확인 |
| 16e | `base.py` 263–264행 `series_history`. 값 하나를 `TypeError` 대신 `(value,)`로 돌려준다 | `services/core-lib/tests/test_strategy_base.py services/trading-plugins/tests/test_scaffold.py` | 1 실패, 24 통과. 같은 시험 | 잡힘 | 확인 |
| 17a | `service.py` 482–483행 `_process`. 캔들을 붙이기 전에 복구 표시를 두지 않는다(실패한 poll 복구 제거, 다시 돈 poll이 창을 두 번 전진시킬 수 있음) | `services/signal-service/tests/test_signal_generation.py` | 3 실패, 43 통과. `test_the_runner_rewarms_a_windowed_session_after_each_recovery_exception`, `test_a_failed_poll_cannot_advance_a_window_twice`, `test_the_signal_window_guard_stops_before_the_strategy` | 잡힘 | 확인 |
| 17b | `service.py` 356행 `poll`. 표시 검사를 끈다(`and False`) | 17a와 같다 | 3 실패, 43 통과. `test_the_runner_rewarms_a_windowed_session_after_each_recovery_exception`, `test_a_failed_poll_cannot_advance_a_window_twice`, `test_a_failed_rewarm_of_a_windowed_session_can_be_retried` | 잡힘 | 확인 |
| 17c | `service.py` 332행 `rewarm`. `retry = False`로 두어 실패한 rewarm 뒤에 표시와 설정이 남지 않는다 | 17a와 같다 | 2 실패, 44 통과. `test_the_runner_rewarms_a_windowed_session_after_each_recovery_exception`, `test_a_failed_rewarm_of_a_windowed_session_can_be_retried` | 잡힘 | 확인 |
| 17d | `service.py` 522행 앞. 표시를 `_last_close`를 옮긴 뒤(534행)가 아니라 `analyze` 호출 앞에서 지운다 | 17a와 같다 | 4 실패, 42 통과. `test_the_runner_rewarms_a_windowed_session_after_each_recovery_exception`, `test_a_failed_poll_cannot_advance_a_window_twice`, `test_a_failed_rewarm_of_a_windowed_session_can_be_retried`, `test_the_signal_window_guard_stops_before_the_strategy` | 잡힘 | 확인 |
| 18 | `author_check.py` 255행 `stage_declaration`. `resolved = True`로 두어, 잘 된 timeframe이 하나도 없어도 depth 규칙을 돌린다. 형식이 틀린 depth는 `series_history_depth`에서 예외가 나 단계 2가 finding 대신 예외를 낸다 | `services/trading-plugins/tests/test_author_check_stages.py` | 3 실패, 24 통과. `test_stage_two_reports_only_the_timeframe_when_no_supported_timeframe_is_valid[malformed-depth]`, `[other-timeframe-depth]`, `[missing-params]` | 잡힘 | 확인 |
| 18b | `author_check.py` 272행. `series-unregistered` finding 뒤의 `resolved = False`를 뺀다(해석에 실패한 선언에도 depth 규칙을 돌림) | 18과 같다 | 1 실패, 26 통과. `test_stage_two_reports_each_history_depth_refusal_by_rule` | 잡힘 | 확인 |

### 3.2 더한 변이 (약한 자리 확인)

| 번호 | 파일과 줄, 넣은 결함 | 시험 명령의 경로 | 실패한 시험 | 판정 | 되돌림 |
|---|---|---|---|---|---|
| A1 | `series/__init__.py` 98행 `check_history_window_timeframe`. 조건이 언제나 거짓이 되게 바꿔 짧은 timeframe의 창을 받는다 | `services/core-lib/tests services/signal-service/tests/test_signal_generation.py services/trading-plugins/tests/test_author_check_stages.py services/trading-plugins/tests/test_scaffold.py` | 4 실패, 1791 통과. `test_core_lib_capabilities.py::test_history_depth_is_bounded_and_refused_on_a_shorter_timeframe`, `test_signal_generation.py::test_signal_generation_refuses_a_history_depth_on_another_timeframe`(15분 경우), `test_author_check_stages.py::test_stage_two_reports_each_history_depth_refusal_by_rule`, `test_scaffold.py::test_a_series_declared_with_history_depth_is_scaffolded_with_a_window` | 잡힘 | 확인 |
| A2 | `series/__init__.py` 98행. `<`를 `<=`로 바꿔 길이가 같은 timeframe(실행 timeframe 자체)의 창도 거부한다 | `services/core-lib/tests/test_core_lib_capabilities.py services/core-lib/tests/test_series_resolution.py services/signal-service/tests/test_signal_generation.py services/backtest-service/tests/test_engine_and_harness.py` | 34 실패, 241 통과. 능력 시험, 해석 시험 넷, 창을 쓰는 Engine과 signal 시험 거의 전부 | 잡힘 | 확인 |
| A3 | `series/__init__.py` 70행 `checked_history_depth`. 상한을 101로 늘린다 | `services/core-lib/tests/test_core_lib_capabilities.py services/core-lib/tests/test_series_resolution.py services/core-lib/tests/test_strategy_manager.py services/trading-plugins/tests/test_author_check_stages.py` | 5 실패, 87 통과. `test_history_depth_is_bounded_and_refused_on_a_shorter_timeframe`, `test_a_history_depth_declaration_is_checked_with_the_descriptor`, `test_a_paired_series_refuses_a_history_depth`, `test_a_malformed_declared_depth_is_a_declaration_mismatch`, `test_stage_two_reports_each_history_depth_refusal_by_rule` | 잡힘 | 확인 |
| A3b | `series/__init__.py` 68행. `bool`을 정수로 받는다 | A3의 경로와 `services/web-api/tests/test_strategy_runnability.py` | 3 실패, 116 통과. `test_a_history_depth_declaration_is_checked_with_the_descriptor`, `test_a_malformed_declared_depth_is_a_declaration_mismatch`, `test_stage_two_reports_each_history_depth_refusal_by_rule` | 잡힘 | 확인 |
| A4 | `history.py` 121행 `append`. 순서 검사 `<=`를 `<`로 약하게 해 같은 원천 봉을 두 번 받는다 | `services/core-lib/tests/test_series_history.py services/backtest-service/tests/test_engine_and_harness.py services/signal-service/tests/test_signal_generation.py` | 3 실패, 254 통과. `test_series_history_windows_refuse_a_window_out_of_step`, `test_the_engine_stops_when_a_history_window_is_out_of_step`, `test_the_signal_window_guard_stops_before_the_strategy` | 잡힘 | 확인 |
| A5 | `history.py` 143행 `strategy_indicators`. 객체 동일성 검사 `is not`을 값 비교 `!=`로 약하게 한다 | A4와 같다 | 2 실패, 255 통과. `test_series_history_windows_refuse_a_window_out_of_step`, `test_the_signal_window_guard_stops_before_the_strategy` | 잡힘 | 확인 |
| A6 | `service.py` 894행 `_check`. 창을 가진 key에도 모든 비유한 값을 거부하는 깊이 1의 검사를 쓴다 | `services/signal-service/tests/test_signal_generation.py` | 1 실패, 45 통과. `test_a_flat_band_in_a_signal_window_is_accepted_like_the_engine` | 잡힘 | 확인 |
| A6b | `service.py` 894행. 깊이 1 key에도 Engine의 규칙(정의되지 않은 출력의 NaN 통과)을 쓴다 | A6과 같다 | 1 실패, 45 통과. `test_an_undeclared_session_keeps_the_baseline_series_call_trace` | 잡힘(6절 관찰 2) | 확인 |
| A7 | `author_check.py` 301행 `history_window_refusal`. 언제나 `None`을 돌려준다(`4h`, `1d`, `60m`의 깊은 선언이 단계 2와 scaffold를 지남) | `services/trading-plugins/tests/test_author_check_stages.py services/trading-plugins/tests/test_scaffold.py` | 2 실패, 35 통과. `test_stage_two_reports_each_history_depth_refusal_by_rule`, `test_a_series_declared_with_history_depth_is_scaffolded_with_a_window` | 잡힘 | 확인 |
| A8 | `repository.py` 275–276행 `_registered_declarations`. 응답 모델과 같은 검사와 직렬화를 빼고 `list(cast(...))`로 그대로 넘긴다 | `services/web-api/tests/test_strategy_runnability.py` | 2 실패, 25 통과. `test_a_row_without_a_readable_declaration_and_malformed_entries_stays_in_the_listing`, `test_a_catalog_only_row_with_a_deeply_nested_parameter_stays_in_the_http_listing` | 잡힘 | 확인 |
| A9 | `scaffold.py` 400행. 깊이 2 이상인 series를 생성된 모듈이 `series_history` 대신 `series`로 읽는다 | `services/trading-plugins/tests/test_scaffold.py` | 1 실패, 9 통과. `test_a_series_declared_with_history_depth_is_scaffolded_with_a_window` | 잡힘 | 확인 |

## 4. 잡히지 않은 변이의 판정

세 변이 모두 동작을 실제로 바꾸므로 변이가 무효인 경우가 아니다. 시험이 빠진 경우다. 지시대로 시험은 더하지 않았다.

**9f(`service.py` 515–516행)와 9g(`engine.py` 2353행): 실행 timeframe의 깊이 1 값을 복사함.**

- 바뀌는 동작: 상태가 `OrderedDict`나 다시 쓰는 dict를 돌려주는 깊이 1 series를 실행 timeframe에 선언하면, 전략이 받는 값이 상태가
  돌려준 객체가 아니라 새 `dict`가 된다. 형식이 `OrderedDict`에서 `dict`로 바뀌고 객체 동일성이 깨진다. 설계 11.1절 1항은 "깊이를
  선언하지 않았거나 1인 series는 지금처럼 상태가 돌려준 객체를 그대로 받는다(`OrderedDict`의 형식도 바뀌지 않는다)"고 적는다.
- 잡히지 않은 이유: 이 성질을 고정하는 두 시험(`test_engine_and_harness.py::test_a_series_without_a_window_passes_the_very_object_its_state_returned`,
  `test_signal_generation.py::test_a_signal_series_without_a_window_passes_the_very_object_its_state_returned`)이 probe를 `4h`에만 선언한다.
  signal-service에서 `4h` series는 `_process`의 갱신 고리가 아니라 바뀌지 않은 `_advance_non_execution_series`가 전진시키므로 9f가 닿지
  않는다. Engine에서는 같은 고리가 두 흐름을 모두 처리하므로 모든 key를 복사하는 9d는 잡혔지만, 실행 timeframe만 복사하는 9g는 잡히지
  않았다.
- 영향의 범위: 값의 내용은 같으므로 Evidence 해시와 숫자 결과는 바뀌지 않는다. 바뀌는 것은 객체 동일성과 형식이다. 오늘 등록된 series가
  `OrderedDict`나 재사용 dict를 돌려주는지는 이 단계에서 확인하지 않았다.
- 빠진 시험: 두 very-object 시험에 실행 timeframe(`"strategy"`)에 선언한 깊이 1 probe(선언하지 않은 경우와 `history_depth: 1`인 경우)를
  더해, `_process`와 Engine의 실행 흐름 갱신을 거친 값이 상태가 돌려준 객체 그대로인지 확인하는 단언.

**16c(`service.py` 548행): signal 생성의 정책이 창을 가진 series의 판단 봉 값이 아닌 값을 읽음.**

- 바뀌는 동작: 전략이 정책도 요구하는 series(예: `ATR(period=14)`)를 `history_depth` 2 이상으로 선언하고 manual 정책이 붙은 signal
  세션이 진입을 내면, `_materialize_decision`이 판단 봉의 ATR 대신 창의 가장 오래된 ATR로 변동성을 정한다. 손절가와 크기가 바뀌는
  money-path 결함이다.
- 잡히지 않은 이유: signal 쪽의 정책 입력 시험(`test_signal_generation.py::test_signal_generation_passes_the_backtest_history_window_on_the_run_timeframe`의
  ENTER_LONG 단언)은 probe를 D 4로, `ATR(period=14)`는 깊이 1로 선언한다. 정책이 읽는 ATR에 창이 없으므로 이 변이가 그 값을 바꾸지
  못한다. 같은 경우를 Engine에서 고정하는 `test_engine_and_harness.py::test_a_policy_reads_the_deciding_value_of_a_series_the_strategy_reads_as_a_window`
  (ATR을 D 3으로 선언)는 16a와 16b를 잡았지만 signal 쪽에는 대응하는 시험이 없다. 설계 7절의 시험 계획 표도 signal 쪽 행에 이 경우를
  두지 않았다.
- 빠진 시험: signal 생성에서 전략이 `{"name": "ATR", "params": {"period": 14}, "history_depth": 3}`을 선언하고 manual 정책이 붙은 세션이
  ENTER_LONG을 낼 때, `_materialize_decision`이 받은 ATR이 판단 봉의 값(float)이고 전략은 길이 3 tuple을 받는지 확인하는 시험.

## 5. 되돌림의 마지막 확인

- 매 변이 뒤 `git diff --stat`의 출력이 비어 있었다.
- 모든 변이를 마친 뒤, 이 기록 파일을 쓰기 전에 `git diff HEAD --stat`의 출력이 비어 있었고
  `git status --porcelain --untracked-files=all`의 출력은 기준선과 같은 `?? .env.bak-m4pro` 한 줄이었다.
- 이 기록 파일을 쓴 뒤의 확인은 작업 세션에 보낸 마지막 보고에 적는다(기대값: `?? .env.bak-m4pro`와
  `?? docs/acceptance-issue-66.md` 두 줄, `git diff HEAD` 빈 출력).

## 6. 관찰 (잡혔지만 기록해 둘 것)

1. **7a는 단위 시험 하나만 잡는다.** 같은 series를 두 번 선언하면서 첫 선언이 더 얕은 경우를 끝까지 돌리는 Engine이나 signal 시험이
   없다. 기존 끝까지 도는 시험(`test_a_policy_reads_the_deciding_value_of_a_series_the_strategy_reads_as_a_window`)은 전략의 D 3 선언이
   정책의 D 1 요구보다 먼저 오므로 첫 값이 곧 최댓값이다. 단위 시험 `test_duplicate_declarations_keep_the_deepest_history`가 합치기
   함수를 직접 고정하므로 결함은 잡힌다.
2. **A6b는 호출 순서 시험만 잡는다.** signal-service에서 깊이 1 key에 Engine의 관대한 규칙을 쓰면, 정의되지 않은 출력(Bollinger의
   `percent_b`)이 NaN인 평평한 밴드를 깊이 1에서도 받게 된다. 설계 7절은 "D 1의 기존 거부는 `test_live_bollinger_breakout_start_and_poll_paths`가
   고치지 않고 통과"라고 적지만, 그 시험의 NaN 경우는 `undefined_outputs`를 선언하지 않은 probe series를 쓰므로(`test_signal_generation.py`에
   `undefined_outputs`가 한 번도 나오지 않는다) 이 변이에도 통과했다. 이 변이를 잡은 것은 검사 함수의 호출을 기록하는
   `test_an_undeclared_session_keeps_the_baseline_series_call_trace`다. 동작 수준에서 깊이 1의 평평한 밴드 거부를 고정하는 signal 시험은 없다.
3. **3c는 창의 값을 바꾸지 않는 변이다.** preload의 k를 일관되게 하나 늘리면 시드 뒤의 봉 수가 같아 창의 tuple은 같고, Evidence의
   `is_warmup` 1 행 수만 바뀐다. 따라서 창 값을 보는 시험은 통과하고 Evidence와 단위 시험이 잡는 것이 맞다.
4. **2b는 값 시험이 아니라 실행 중 검사가 잡는다.** 창 끝과 현재 값의 객체 동일성 검사(`strategy_indicators`)가 전략 호출 전에 멈추게
   하므로, 22개 Engine 시험이 실행 실패로 잡았다.

## 7. Evidence 해시 비교 (작업 세션이 측정)

작업 세션이 stage 7 전에 측정한 결과를 옮긴다. 이 단계에서 다시 돌리지 않았다.

- 조건: `BTC/USDT:USDT`, binance futures, 2025-03-01부터 2025-03-21까지. in-memory catalog로 `runner._engine(...)`을 돌렸고 데이터베이스는
  읽기만 했다. 같은 다섯 실행을 `main`(`ab9eafc`)과 브랜치 HEAD에서 돌려 Evidence 해시를 비교했다.
- 결과: 다섯 실행 모두 두 쪽의 해시가 같았다.

| 전략 | timeframe | 자금관리 | 해시(앞과 끝) | `main`과 HEAD |
|---|---|---|---|---|
| `supertrend-ema200-flip` | 1h | `turtle` | `7c9e3497…0b09c4` | 같음 |
| `bollinger-rsi-reversion` | 4h | `manual` | `145b8ce3…728521` | 같음 |
| `bollinger-band-breakout` | 4h | `signal-exit-atr` | `8e903914…febde` | 같음 |
| `macd-ema200-zero-line` | 1h | `manual` | `1d0e4a00…d1fa0` | 같음 |
| `vessel-reference` | 1h | `turtle` | `57dffa55…3ef7` | 같음 |

## 8. QA 결과 (작업 세션이 측정)

작업 세션이 stage 5와 stage 6 뒤에 측정한 결과를 옮긴다. 이 단계에서 다시 돌리지 않았다.

- 저장소 루트의 `.venv/bin/python -m pytest services -q`: 3018 통과.
- `ruff check`와 `ruff format --check`: 통과.
- 바뀐 각 서비스 디렉터리 안에서 돌린 mypy: 통과.
- 배포된 여덟 전략의 `python -m backtest_service.author_check <id>`: 단계 9를 포함해 모두 통과.

## 9. 잡히지 않은 변이의 처리와 확인

위 표에서 잡히지 않은 변이는 16c, 9f, 9g였고 모두 동작을 바꾸는 유효한 변이였으므로 시험이 빠진 것이었다. 작업 규칙에 따라 stage 4로
돌아가 시험만 추가하고(production 코드는 바꾸지 않았다), stage 5 QA와 Codex 확인을 거쳐 로컬 커밋에 포함했다. 추가한 시험은 다음과
같고, 각 시험은 해당 변이를 임시로 넣었을 때 실패하고 실제 코드에서는 통과하는 것을 확인했다.

| 변이 | 추가한 시험 | 변이 아래의 결과 |
|---|---|---|
| 16c, signal 정책이 창의 가장 오래된 값을 읽음 | `test_signal_generation.py`의 `test_a_signal_policy_reads_the_deciding_value_of_a_series_the_strategy_reads_as_a_window` | 실패. 기대 ATR은 Wilder 평활을 시험 안에서 직접 계산한 값이고, 정책이 실제로 받은 입력과 그에서 나온 stop을 검사한다 |
| 9f, signal의 깊이 1 값이 복사됨 | `test_a_run_timeframe_signal_series_without_a_window_passes_the_very_object_its_state_returned` | 실패(`is`와 정확한 형식 `OrderedDict` 검사) |
| 9g, Engine의 깊이 1 값이 복사됨 | `test_a_run_timeframe_series_without_a_window_passes_the_very_object_its_state_returned` | 실패 |
| 7a, 중복 선언의 합치기가 첫 깊이를 취함 | `test_engine_and_harness.py`의 `test_duplicate_declarations_reach_the_strategy_with_the_deepest_window` | 실패(얕은 선언이 먼저일 때 길이 2의 창을 받음) |
| A6b, 깊이 1의 signal 검사가 느슨해짐 | `test_a_depth_one_signal_series_keeps_refusing_an_undefined_output` | 실패(예외가 나지 않음) |

Codex(`gpt-6.2-sol`, xhigh)는 추가한 시험만 세 번 검토했다. 첫 회차는 16c의 기대값이 production의 같은 ATR 상태에서 나온다는 이유로
Blocking 1, 둘째 회차는 정책이 받는 입력을 검사하지 않는다는 이유로 Blocking 1, 셋째 회차는 Blocking 0이었다. 나머지 네 시험은 첫
회차에서 이미 해결됨이었다.

추가 시험 뒤의 QA(stage 5, Haiku 5.5): 저장소 루트 `pytest services -q` 3023 통과, `pytest scripts/research/tests -q` 77 통과,
`ruff check`와 `ruff format --check`와 바뀐 다섯 서비스의 mypy가 모두 0으로 끝났다. 그 뒤 16c 시험을 다시 쓴 뒤에는 signal-service의
시험, 저장소 전체의 ruff, signal-service의 mypy를 다시 돌려 통과했다.

## 10. 2026-12-22 수정 회차

- 시험 대상: 커밋 `4251d0b`부터 `6b9cc2a`(HEAD, 로컬, push 전)까지의 diff(`git diff 4251d0b..HEAD`). 바뀐 production 파일은
  `services/web-api/web_api/repository.py`, `services/core-lib/core_lib/strategy/reconciliation.py`,
  `services/trading-plugins/trading_plugins/discovery.py` 셋이고, 시험 파일과 문서가 함께 바뀌었다.
- 기준 문서: 설계 문서 2.1절(등록 행 비교, 목록의 행 경계, discovery의 id), 7절의 목록 경계 행과 공통 검사 회귀 행,
  11.2절(2026-12-21과 2026-12-22 사람의 결정, 결정 1의 변경).
- 수행: stage 7 인수 시험 agent(Opus 5.5, effort high), 2026-12-22.
- 기준선: 시작할 때 `git status --porcelain --untracked-files=all`의 출력은 `?? .env.bak-m4pro` 한 줄이었고,
  `git diff --stat`의 출력은 비어 있었다.

### 10.1 방법

1절과 같다. 변이는 Edit 도구로 하나씩 넣고 같은 도구로 원래 문자열로 되돌렸으며, 되돌릴 때마다 `git diff --stat`의 출력이
비어 있는 것을 확인했다(표의 "되돌림" 열의 "확인"). 변이마다 다른 `PYTHONPYCACHEPREFIX`를 썼고, 명령의 형식은 1절과 같다
(`-q -p no:cacheprovider --tb=line -rf`, `-x` 없음). 시험은 더하지 않았다. 줄 번호는 커밋 `6b9cc2a`의 줄이다.

이 회차에서 처음 쓰는 파일 이름은 다음과 같다. `repository.py`, `reconciliation.py`, `test_strategy_runnability.py`,
`test_strategy_manager.py`, `test_strategy_contract_suite.py`의 경로는 1절의 표와 같다.

| 파일 이름 | 경로 |
|---|---|
| `test_discovery.py` | `services/trading-plugins/tests/test_discovery.py` |
| `discovery.py` | `services/trading-plugins/trading_plugins/discovery.py` |

변이를 넣은 방식은 다음과 같다.

- 지시 하나가 두 경로(카탈로그 경로 `_database_option`, 코드 경로 `_code_option`)에 걸치면 경로마다 따로 넣었다.
- "바깥 처리기를 없앤다"는 처리기가 아무것도 잡지 않도록 `except ()`로 바꾸어 넣었다. 처리기를 지운 것과 동작이 같고,
  들여쓰기가 바뀌지 않아 되돌림을 확인하기 쉽다.
- 지시받은 변이에 더해, 같은 자리를 약하게 바꾼 변이(`SystemExit`을 빼고 `Exception`만 잡기, 클래스 이름의 기본 `str`
  변환 빼기 등)를 몇 개 더했다. 번호 끝에 `b`나 `c`를 붙였다.
- 공통 검사 회귀(d)의 변이는 시험 파일 자신을 바꾼다. 그래서 잡히지 않은 경우에는, 배포된 전략이 창을 쓰기 시작한 상황을
  scratch script로 흉내 내어 변이가 결과를 바꾸는지(변이가 유효한지)를 따로 확인했다(10.4절).

### 10.2 결과 요약

변이는 모두 27개다. production 코드의 변이 23개 가운데 22개를 시험이 잡았다. 잡히지 않은 하나(a11, 카탈로그 경로의 id를
`str`로 바꾸는 식을 뺌)는 저장소가 만들 수 있는 모든 입력에서 동작이 같은 무효 변이다. 시험 파일의 변이 4개 가운데 2개(d1,
d3)는 시험이 잡았다. 나머지 2개(d2, d4)는 유효한 변이이지만 시험 파일 자신의 결함이라서 시험 실행으로는 잡히지 않는다
(10.4절). (e)의 turtle 문장은 변이 없이 확인했고, 규범 문서와 두 skill의 문장이 같은 뜻이다(10.5절). 배포된 여덟 전략의
`author_check`는 단계 9를 포함해 모두 통과했다(10.6절). 모든 변이를 되돌렸다(10.7절).

### 10.3 변이 표

**(a) `repository.py`, 목록의 행 경계.** 시험 명령의 경로는 모두 `services/web-api/tests/test_strategy_runnability.py`다.
`test_a_failure_at_each_listing_step_is_contained_to_its_row`의 경우 이름은 `<경로>-<자리>-<예외>`이고, 자리는 `lookup`,
`read`, `reconcile`, `row`, `plain` 다섯, 예외는 `RuntimeError`, `BrokenErrorText`, `BrokenNameError` 셋이다(코드 경로에는
`lookup-KeyError`가 하나 더 있다).

| 번호 | 파일과 줄, 넣은 결함 | 실패한 시험 | 판정 | 되돌림 |
|---|---|---|---|---|
| a1 | `repository.py` 782행 `_database_option`. 행 경계의 처리기 `except (Exception, SystemExit)`를 `except ()`로 바꾼다(카탈로그 경로의 경계 제거) | 28 실패, 72 통과. `test_a_row_without_a_readable_declaration_and_malformed_entries_stays_in_the_listing`, `test_a_catalog_only_row_with_a_deeply_nested_parameter_stays_in_the_http_listing`, `test_a_discovered_strategy_whose_depth_cannot_be_serialized_stays_in_the_http_listing`의 네 경우(`object-`와 `lone-surrogate-`의 `row-declares-indicators`, `row-without-indicators`), `test_a_catalog_only_row_whose_depth_is_a_lone_surrogate_stays_in_the_http_listing`, `test_each_reviewed_declaration_fault_keeps_the_http_listing[strategy_registry-depth-raises-from-the-first-read]`, `[strategy_registry-supported-timeframes-3]`, `[strategy_registry-min-history-1.5]`, `test_a_failure_at_each_listing_step_is_contained_to_its_row`의 `strategy_registry` 15경우 전부, `test_a_declaration_read_failure_keeps_its_main_row_in_the_http_listing[catalog-same-identity-notes-exit-get_metadata]`, `[catalog-other-class-notes-exit-get_metadata]`, `test_a_profile_that_cannot_be_read_back_is_contained_to_its_row[strategy_registry]` | 잡힘 | 확인 |
| a2 | `repository.py` 808행 `_code_option`. 같은 처리기를 `except ()`로 바꾼다(코드 경로의 경계 제거) | 22 실패, 78 통과. `test_a_code_registry_strategy_whose_depth_cannot_be_serialized_stays_in_the_http_listing[object]`, `[lone-surrogate]`, `test_each_reviewed_declaration_fault_keeps_the_http_listing[code_registry-depth-raises-from-the-first-read]`, `[code_registry-supported-timeframes-3]`, `[code_registry-min-history-1.5]`, `test_a_failure_at_each_listing_step_is_contained_to_its_row`의 `code_registry` 16경우 전부, `test_a_declaration_read_failure_keeps_its_main_row_in_the_http_listing[code-notes-exit-get_metadata]` | 잡힘 | 확인 |
| a1b | `repository.py` 782행. 처리기를 `except Exception`으로 좁힌다(`SystemExit`이 경계를 지남) | 12 실패, 88 통과. `test_a_failure_at_each_listing_step_is_contained_to_its_row`의 `strategy_registry` 경우 가운데 `BrokenErrorText`와 `BrokenNameError`(둘 다 `SystemExit` 하위 클래스) 10경우, `test_a_declaration_read_failure_keeps_its_main_row_in_the_http_listing[catalog-same-identity-notes-exit-get_metadata]`, `[catalog-other-class-notes-exit-get_metadata]` | 잡힘 | 확인 |
| a2b | `repository.py` 808행. 같은 변이를 코드 경로에 | 11 실패, 89 통과. `test_a_failure_at_each_listing_step_is_contained_to_its_row`의 `code_registry` 경우 가운데 `BrokenErrorText`와 `BrokenNameError` 10경우, `test_a_declaration_read_failure_keeps_its_main_row_in_the_http_listing[code-notes-exit-get_metadata]` | 잡힘 | 확인 |
| a3 | `repository.py` 786행. 경계 처리기의 log 인자를 `_error_class_name(error)` 대신 `str(error)`로 바꾼다 | 18 실패, 82 통과. `test_a_failure_at_each_listing_step_is_contained_to_its_row`의 `strategy_registry` 15경우 전부(실패 원인은 경우마다 보조 함수 `_assert_one_boundary_record`의 예외 클래스 이름 단언이거나 `str(error)`가 처리기 안에서 낸 예외다. `RuntimeError` 경우는 log에 "(injected)"가 적혀 클래스 이름 단언이 실패했다), `test_a_declaration_read_failure_keeps_its_main_row_in_the_http_listing`의 `catalog-` 두 경우, `test_a_profile_that_cannot_be_read_back_is_contained_to_its_row[strategy_registry]` | 잡힘 | 확인 |
| a4 | `repository.py` 812행. 같은 변이를 코드 경로에 | 17 실패, 83 통과. `test_a_failure_at_each_listing_step_is_contained_to_its_row`의 `code_registry` 16경우 전부, `test_a_declaration_read_failure_keeps_its_main_row_in_the_http_listing[code-notes-exit-get_metadata]` | 잡힘 | 확인 |
| a5 | `repository.py` 783–787행. 경계 처리기의 log에 `exc_info=error`를 더한다 | 26 실패, 74 통과. a1의 실패 가운데 `test_a_row_without_a_readable_declaration_and_malformed_entries_stays_in_the_listing`과 `test_a_catalog_only_row_with_a_deeply_nested_parameter_stays_in_the_http_listing`을 뺀 26개. 경계의 기록을 보는 보조 함수 `_assert_one_boundary_record`(`test_strategy_runnability.py` 1220행)의 `record.exc_info is None` 단언이 이 시험들에 공통으로 있다 | 잡힘 | 확인 |
| a6 | `repository.py` 809–813행. 같은 변이를 코드 경로에 | 22 실패, 78 통과. a2와 같은 22개 | 잡힘 | 확인 |
| a7 | `repository.py` 781행. `_plain_option(...)`을 빼고 `_database_row(...)`가 전략 객체로 만든 모델을 그대로 돌려준다 | 12 실패, 88 통과. `test_a_catalog_only_row_with_a_deeply_nested_parameter_stays_in_the_http_listing`, `test_a_discovered_strategy_whose_depth_cannot_be_serialized_stays_in_the_http_listing`의 네 경우, `test_a_catalog_only_row_whose_depth_is_a_lone_surrogate_stays_in_the_http_listing`, `test_each_reviewed_declaration_fault_keeps_the_http_listing[strategy_registry-depth-raises-from-the-first-read]`, `test_a_failure_at_each_listing_step_is_contained_to_its_row`의 `strategy_registry-plain-` 세 경우, `test_the_http_response_reads_no_strategy_value_after_the_listing[strategy_registry]`, `test_a_profile_that_cannot_be_read_back_is_contained_to_its_row[strategy_registry]` | 잡힘 | 확인 |
| a8 | `repository.py` 807행. 같은 변이를 코드 경로에(`_code_row(...)`를 그대로 돌려줌) | 7 실패, 93 통과. `test_a_code_registry_strategy_whose_depth_cannot_be_serialized_stays_in_the_http_listing[object]`, `[lone-surrogate]`, `test_each_reviewed_declaration_fault_keeps_the_http_listing[code_registry-depth-raises-from-the-first-read]`, `test_a_failure_at_each_listing_step_is_contained_to_its_row`의 `code_registry-plain-` 세 경우, `test_the_http_response_reads_no_strategy_value_after_the_listing[code_registry]` | 잡힘 | 확인 |
| a9 | `repository.py` 768–772행. registry 조회(`KeyError`면 `None`)를 경계의 `try` 앞으로 옮긴다 | 3 실패, 97 통과. `test_a_failure_at_each_listing_step_is_contained_to_its_row[strategy_registry-lookup-RuntimeError]`, `[strategy_registry-lookup-BrokenErrorText]`, `[strategy_registry-lookup-BrokenNameError]` | 잡힘 | 확인 |
| a10 | `repository.py` 798행. 코드 경로의 registry 조회를 경계의 `try` 앞으로 옮긴다 | 4 실패, 96 통과. `test_a_failure_at_each_listing_step_is_contained_to_its_row[code_registry-lookup-RuntimeError]`, `[code_registry-lookup-BrokenErrorText]`, `[code_registry-lookup-BrokenNameError]`, `[code_registry-lookup-KeyError]` | 잡힘 | 확인 |
| a11 | `repository.py` 766행. 카탈로그 경로의 id 정규화 `str(row["strategy_id"])`를 `cast(str, row["strategy_id"])`로 바꾼다 | 없음. 100 통과 | **잡히지 않음. 변이가 무효다**(10.4절) | 확인 |
| a12 | `repository.py` 327행 `_error_class_name`. `str.__str__(type(error).__name__)` 대신 `type(error).__name__`을 돌려준다(최소 행으로 가는 처리기의 log 인자가 `str` 하위 클래스인 이름을 그대로 넘김, 두 경로 모두) | 10 실패, 90 통과. `test_a_failure_at_each_listing_step_is_contained_to_its_row`의 `BrokenNameError` 경우 10개(두 경로 × 자리 다섯) | 잡힘 | 확인 |

**(b) `reconciliation.py`, 등록 행 비교의 오류 문구와 log.** 시험 명령의 경로는
`services/core-lib/tests/test_strategy_manager.py services/web-api/tests/test_strategy_runnability.py`다.

| 번호 | 파일과 줄, 넣은 결함 | 실패한 시험 | 판정 | 되돌림 |
|---|---|---|---|---|
| b1 | `reconciliation.py` 233–236행 `_error_text`. `try`와 처리기를 빼고 `str.__str__(str(error))`를 그대로 돌려준다 | 3 실패, 129 통과. `test_strategy_manager.py::test_a_declaration_error_whose_text_raises_system_exit_is_a_mismatch`, `test_strategy_runnability.py::test_each_reviewed_declaration_fault_keeps_the_http_listing[strategy_registry-int-depth-raises-broken-error-text]`, `[code_registry-int-depth-raises-broken-error-text]` | 잡힘 | 확인 |
| b2 | `reconciliation.py` 234행. `str.__str__(str(error))` 대신 `str(error)`를 돌려준다(`__str__`이 돌려준 `str` 하위 클래스가 그대로 나감) | 1 실패, 131 통과. `test_a_declaration_error_whose_text_raises_system_exit_is_a_mismatch` | 잡힘 | 확인 |
| b3 | `reconciliation.py` 235행. `_error_text`의 처리기를 `except Exception`으로 좁힌다 | 3 실패, 129 통과. b1과 같은 셋 | 잡힘 | 확인 |
| b3b | `reconciliation.py` 160행 `catalog_declaration_mismatch`. 비교 전체를 감싼 처리기를 `except Exception`으로 좁힌다 | 1 실패, 131 통과. `test_a_declaration_error_whose_text_raises_system_exit_is_a_mismatch` | 잡힘 | 확인 |
| b3c | `reconciliation.py` 196행 `_declaration_mismatch`. Adaptee 쪽 처리기를 `except Exception`으로 좁힌다(`SystemExit`이 바깥 처리기로 가서 문구가 "catalog and Adaptee declarations cannot be compared"로 바뀜) | 3 실패, 129 통과. b1과 같은 셋 | 잡힘 | 확인 |
| b4 | `reconciliation.py` 218–223행 `_malformed`. log에 `exc_info=error`를 다시 넣는다 | 1 실패, 131 통과. `test_a_declaration_error_whose_text_raises_system_exit_is_a_mismatch` | 잡힘 | 확인 |
| b5 | `reconciliation.py` 241행 `_error_class_name`. `type(error).__name__`을 그대로 돌려준다 | 1 실패, 131 통과. `test_a_declaration_error_whose_text_raises_system_exit_is_a_mismatch` | 잡힘 | 확인 |

**(c) `discovery.py`, id의 기본 `str` 변환.** 시험 명령의 경로는
`services/trading-plugins/tests/test_discovery.py services/web-api/tests/test_strategy_runnability.py`다.

| 번호 | 파일과 줄, 넣은 결함 | 실패한 시험 | 판정 | 되돌림 |
|---|---|---|---|---|
| c1 | `discovery.py` 97–100행 `discover_strategies`. `str` 하위 클래스인 `STRATEGY_ID`를 기본 `str`로 바꾸는 네 줄을 뺀다 | 5 실패, 117 통과. `test_discovery.py::test_a_strategy_id_that_is_a_str_subclass_is_registered_as_a_plain_str[FaultyId]`, `[OrderingId]`, `test_discovery.py::test_a_strategy_id_whose_hash_raises_is_registered_as_a_plain_str`, `test_strategy_runnability.py::test_a_discovered_strategy_id_that_is_a_str_subclass_keeps_the_http_listing[FaultyId]`, `[OrderingId]` | 잡힘 | 확인 |
| c2 | `discovery.py` 100행. `str.__str__(strategy_id)` 대신 `str(strategy_id)`로 바꾼다(재정의된 `__str__`이 불림) | 2 실패, 120 통과. `test_a_strategy_id_that_is_a_str_subclass_is_registered_as_a_plain_str[FaultyId]`, `test_a_discovered_strategy_id_that_is_a_str_subclass_keeps_the_http_listing[FaultyId]`. `OrderingId`와 `HashingId`는 `__str__`을 재정의하지 않으므로 통과하는 것이 맞다 | 잡힘 | 확인 |

**(d) `test_strategy_contract_suite.py`, 공통 검사의 회귀.** 시험 명령의 경로는
`services/trading-plugins/tests/test_strategy_contract_suite.py`다.

| 번호 | 파일과 줄, 넣은 결함 | 실패한 시험 | 판정 | 되돌림 |
|---|---|---|---|---|
| d1 | `test_strategy_contract_suite.py` 1967–1977행 `_assert_rows_follow_effective_depth`. key마다 유효 깊이와 비교하던 단언을 옛 고정 검사("어느 값도 tuple이 아니다")로 되돌린다 | 2 실패, 142 통과. `test_a_new_row_with_a_window_passes_the_effective_depth_check`, `test_an_existing_strategy_that_adopts_a_window_passes_every_value_check` | 잡힘 | 확인 |
| d2 | `test_strategy_contract_suite.py` 1987–1989행 `test_each_declared_series_has_the_shape_of_its_effective_depth_in_every_case`. 첫 단언을 커밋 `4251d0b`의 옛 모양(배포된 경우 표의 값이 정확히 44개이고 tuple이 없다, 그리고 `_CASE_IDS`마다 `check_declared_series_are_registered`)으로 되돌린다 | 없음. 144 통과 | **잡히지 않음. 변이는 유효하고, 시험 파일 자신의 결함이라 시험 실행으로는 잡을 수 없다**(10.4절) | 확인 |
| d3 | `test_strategy_contract_suite.py` 675–679행 `_assert_series_shapes`. 값 모양 판정을 유효 깊이와 상관없이 "tuple이 아니다"로 고정한다 | 4 실패, 140 통과. `test_each_declared_series_has_the_shape_of_its_effective_depth_in_every_case`, `test_a_new_row_with_a_window_passes_the_effective_depth_check`, `test_an_existing_strategy_that_adopts_a_window_passes_every_value_check`, `test_a_series_the_strategy_and_its_policy_both_declare_keeps_the_strategy_shape` | 잡힘 | 확인 |
| d4 | `test_strategy_contract_suite.py` 2059–2062행 `_WindowedFault.get_metadata`. 시험 전용 fixture의 depth를 배포된 전략(`sorted(_CASES)`의 첫째, `bollinger-band-bounce`) 선언의 최대 depth + 1로 정한다(오늘은 2로 같다) | 없음. 144 통과 | **잡히지 않음. 변이는 유효하고, 시험 파일 자신의 결함이라 시험 실행으로는 잡을 수 없다**(10.4절) | 확인 |

### 10.4 잡히지 않은 변이의 판정

**a11(`repository.py` 766행): 무효 변이.** `strategy_registry.strategy_id`는 `VARCHAR(80) PRIMARY KEY`이다
(`init-scripts/signal-service/20260724/01-redefine-strategy-registry.sql` 143행). psycopg는 이 열을 언제나 기본 `str`로 읽고,
기본 `str`에 `str(...)`을 부르면 같은 객체가 돌아온다. 그래서 저장소가 만들 수 있는 모든 카탈로그 행에서 이 변이는 동작을
바꾸지 않는다. 시험의 카탈로그 행도 모두 기본 `str` id를 쓴다. 설계 2.1절도 카탈로그 경로의 id를 "DB의 text 열을 `str`로
읽은 값"으로 적고 `str` 하위 클래스 id의 방어는 코드 경로(discovery, 변이 c1과 c2)에만 둔다. 시험이 빠진 것이 아니다.

**d2와 d4(공통 검사의 회귀 시험): 유효한 변이, 시험 실행으로는 잡을 수 없는 자리.**

- 무엇이 바뀌는가: d2는 배포된 전략의 시험을 오늘의 배포 상태(값 44개, tuple 없음)에 다시 고정한다. d4는 "이미 있는 전략이
  창을 쓰기 시작한다" 시험의 fixture가 배포된 전략의 선언에 기대게 한다. 둘 다 2026-12-22 사람의 결정 3(설계 11.2.2절)과
  7절의 행("배포된 전략에 기대지 않도록", "`_DISCOVERED`, `_CASES`, `_DISCOVERY_FAULTS`를 바꾸거나 읽지 않는다")이 금지한
  모양이다.
- 변이가 유효하다는 확인: scratch script(`/private/tmp/claude-501/s/857413370181/scratchpad/sim_d2.py`,
  `sim_d4.py`, 저장소 밖)로 배포된 전략 하나가 창을 선언한 상황을 흉내 냈다. d2 아래에서 `_CASES`와 `_cls`를
  `_WINDOWED_FAULT_CASE`와 `_WindowedFault`로 바꾸어 시험 함수를 직접 부르면 `AssertionError`이고, 변이를 되돌린 파일에서는
  같은 흉내가 통과한다. d4 아래에서 `_DISCOVERED["bollinger-band-bounce"]`의 첫 선언에 `history_depth` 3을 붙이면
  `test_an_existing_strategy_that_adopts_a_window_passes_every_value_check`가 "series ema:period=9@1h has effective
  history_depth 4 but the input carries a tuple of 2" `AssertionError`이고, 되돌린 파일에서는 같은 흉내가 통과한다. 따라서 두
  변이는 배포된 전략이 창을 쓰기 시작하는 순간 회귀 시험을 실패시키는 실제 결함이다.
- 잡히지 않는 이유: 두 변이는 시험 파일 자신을 바꾸고, 오늘 배포된 여덟 전략은 모두 유효 깊이 1이므로 그 파일을 돌리면
  결과가 같다. 이것을 시험으로 잡으려면 배포된 전략의 시험 함수를 흉내 낸 배포 상태로 다시 부르는 시험이 필요한데, 설계 7절의
  "새 행의 창" 행은 "배포된 전략의 시험 함수를 부르지 않는다"고 정했다. 그래서 이 자리는 시험이 빠진 것이 아니라 설계가 리뷰에
  맡긴 자리다. 작업 세션에 넘길 일: 시험을 더할 필요는 없다고 판단한다. 다만 이 파일의 다음 변경을 리뷰할 때 "회귀 시험이
  배포된 선언이나 배포된 경우 표의 값 개수를 읽는가"를 확인 항목으로 둔다.

### 10.5 (e) turtle 문장의 확인 (변이 없음)

- 위치: `docs/strategy-authoring-contract.md` 287–290행(4.1절 "전략은 판단 전용이어야 한다"),
  `.claude/skills/author-strategy/SKILL.md` 111–116행("3. Classify what blocks it"),
  `.claude/skills/verify-strategy/SKILL.md` 87–92행("3. Evidence arithmetic"의 끝, 다음 절 "4. Timing integrity"는 94행).
  설계 2.11절이 정한 세 자리와 같다.
- 글자: 공백을 하나로 모아 비교하면 두 skill의 문장은 서로 같고 설계 2.11절의 영어 문장과 같다. 규범 문서의 문장은 설계 2.11절의
  한국어 문장과 같다.
- 뜻: 두 문장은 같은 네 부분으로 되어 있다. (1) 일간 N은 실행이 시작되기 전에 backtest가 읽어 둔 일봉 목록의 처음부터
  계산된다("computed from the start of the daily candle list a backtest loads before the run starts"). (2) `history_depth`
  선언이 그 목록에 실행 시작 전의 일봉이 몇 개 들어가는지를 바꿀 수 있다("can change how many daily candles before the start
  that list holds"). (3) 선언이 다른 실행 사이에서 N과 그것을 따르는 손절 거리와 수량이 같다고 가정하지 않는다("do not assume
  the same N, or the same stop distance and quantity that follow it, across runs whose declarations differ"). (4) N의 식과,
  판단 봉 마감 시각까지 마감된 일봉의 N만 쓰는 규칙은 그대로다("the N formula and the rule that a decision uses only the N of
  daily candles closed by that decision are unchanged"). 설계 2.6절의 문단과도 뜻이 같다. 2.6절은 "Engine이 읽어 둔"이라고
  적고 세 문서는 "backtest가 읽어 둔"이라고 적는데, 같은 대상이다. 어느 문장도 N이 바뀌는 경우를 열거하거나 한정하지 않아
  11.2.3절과 맞는다.
- 근거 시험(고치지 않고 통과): 11.2.3절이 든 다섯 시험을 돌려 7 통과(매개변수 경우 포함)였다.
  `test_money_management.py::test_turtle_n_uses_only_finalized_candle_values_and_wilder_update`,
  `test_series_resolution.py::test_required_bars_and_preload_updates_follow_the_declared_depth`,
  `test_strategy_contract_engine_layer.py::test_turtle_sized_from_the_last_daily_bar_closed_by_the_decision`,
  `test_engine_and_harness.py::test_vessel_turtle_uses_only_prior_finalized_daily_n_and_records_plan`,
  `test_engine_and_harness.py::test_history_depth_extends_the_warmup_of_its_stream`
  (`test_money_management.py`는 `services/core-lib/tests/test_money_management.py`).

### 10.6 배포된 여덟 전략의 `author_check` (변이 없음)

변이를 모두 되돌린 뒤, `services/backtest-service`에서 `../../.venv/bin/python -m backtest_service.author_check <id>`를 한
전략씩 돌렸다. id는 `services/trading-plugins/trading_plugins/strategies/`의 `STRATEGY_ID`이고 모두 `-v1`이 붙지 않는다.
단계 9의 통합 시험은 일회용 schema를 만들고 지운다.

| 전략 | 판정 | 단계 1–9 | 건너뛴 단계 | 단계 8 통과 수 | 단계 9 통과 수 |
|---|---|---|---|---|---|
| `vessel-reference` | passed | 모두 passed | 없음 | 36 | 1 |
| `three-bar-reversion` | passed | 모두 passed | 없음 | 24 | 1 |
| `bollinger-band-bounce` | passed | 모두 passed | 없음 | 25 | 1 |
| `supertrend-ema200-flip` | passed | 모두 passed | 없음 | 36 | 1 |
| `macd-ema200-zero-line` | passed | 모두 passed | 없음 | 36 | 1 |
| `bollinger-band-breakout` | passed | 모두 passed | 없음 | 25 | 1 |
| `bollinger-rsi-reversion` | passed | 모두 passed | 없음 | 36 | 1 |
| `donchian-breakout-atr` | passed | 모두 passed | 없음 | 14 | 1 |

여덟 모두 종료 코드 0이었다. `author_check`를 돌린 뒤의 `git status --porcelain --untracked-files=all`은 기준선과 같은
`?? .env.bak-m4pro` 한 줄이었다.

### 10.7 되돌림의 확인

- 매 변이 뒤 `git diff --stat`의 출력이 비어 있었다(`wc -l` 0).
- 모든 변이를 마치고 이 절을 쓰기 전에 `git diff --stat`의 출력이 비어 있었고, `git status --porcelain --untracked-files=all`의
  출력은 기준선과 같은 `?? .env.bak-m4pro` 한 줄이었다.
- 이 절을 쓴 뒤의 확인은 작업 세션에 보낸 보고에 적는다(기대값: `?? .env.bak-m4pro`와 ` M docs/acceptance-issue-66.md` 두 줄,
  `git diff --stat`에는 `docs/acceptance-issue-66.md` 한 파일).

### 10.8 관찰 (잡혔지만 기록해 둘 것)

1. **카탈로그 경로의 조회 실패에 `KeyError` 경우가 없는 것은 맞다.** a9가 잡힌 경우는 `RuntimeError`, `BrokenErrorText`,
   `BrokenNameError` 셋이고, 코드 경로(a10)에는 `KeyError`가 하나 더 있다. 카탈로그 경로의 `KeyError`는 설계 2.1절대로 경계가
   아니라 클래스 없음(`CATALOG_ONLY`)으로 읽으므로 그 경우를 두지 않는 것이 설계와 맞다.
2. **b2, b3b, b4, b5는 core-lib의 시험 하나만 잡는다.** 잡는 시험은 `test_a_declaration_error_whose_text_raises_system_exit_is_a_mismatch`
   이고, web-api 목록 시험은 이 네 변이에 통과했다. 그 시험이 `_error_text`, 바깥 처리기, `_malformed`의 log 기록, 클래스
   이름의 변환을 직접 단언하므로 결함은 잡힌다. 목록 경계가 같은 예외를 다시 가두므로 web-api 쪽이 통과하는 것은 예상과 같다.
3. **c2는 `FaultyId` 경우만 잡는다.** `str(strategy_id)`가 문제가 되는 것은 `__str__`을 재정의한 id뿐이고, 시험의 세 id
   클래스 가운데 `FaultyId`만 그렇다. 예상과 같다.
4. **a5와 a6에서 잡힌 수가 a1, a2와 거의 같다.** 경계가 가둔 행을 보는 시험은 모두 `_assert_one_boundary_record`로 기록이
   하나이고 `exc_info`가 없으며 인자가 모두 기본 `str`임을 단언하므로, 경계의 log를 바꾸는 변이는 경계를 지나는 거의 모든
   경우에서 잡힌다. a1에서만 실패한 두 시험(`test_a_row_without_a_readable_declaration_and_malformed_entries_stays_in_the_listing`,
   `test_a_catalog_only_row_with_a_deeply_nested_parameter_stays_in_the_http_listing`)은 기록을 이 보조 함수로 보지 않는다.
5. **이 회차에서 시험이 빠진 자리는 없다.** 작업 세션에 시험 추가를 요청할 항목은 없다. d2와 d4는 10.4절대로 리뷰의 확인
   항목으로 넘긴다.
