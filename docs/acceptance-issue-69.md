# 이슈 #69 인수 시험 기록: 인공 경로 실행의 선언 시간대와 능력 항목 셋에 대한 의도적 파괴와 그것을 잡는 시험

이 문서는 이슈 #69(인공 경로 실행을 전략이 선언한 시간대로 돌리고, 능력 목록에 세 항목을 더한다)의 7단계 인수 시험 기록이다.
설계 문서 `docs/design-issue-69-dry-run-declared-timeframe.md` 8.2절의 파괴 M1~M28c를 제품 코드에 하나씩 실제로 넣고, 8.2절이
지목한 시험만 돌려 그 파괴가 잡히는지 확인한 뒤, 원래 텍스트로 되돌렸다. 8.2절은 M1~M27과 M28a, M28b, M28c로 모두 서른 개의
파괴를 적고 있으며, 이 기록은 그 전부를 다룬다. M28a는 능력 항목 셋의 값을 각각 틀리게 하는 세 변형(M28a-1~M28a-3)으로 나눠 돌렸다.

## 1. 기준

| 항목 | 값 |
|---|---|
| 브랜치 | `feat/round-8-bollinger-breakout` |
| 기준 커밋(HEAD) | `0ed5c54` (코드 리뷰를 마친 스냅샷) |
| 시작 시 `git status --porcelain --untracked-files=all` | `?? .env.bak-m4pro` 한 줄. 워커 세션이 scratch 디렉터리의 `baseline.txt`에 저장한 기준선과 같았다. |
| 실행 환경 | 저장소 루트의 `.venv`(Python 3.12.16, pytest 9.2.0) |
| 파괴 전 기준 실행 | `test_synthetic_dry_run.py`, `test_author_check_command.py`, `test_engine_and_harness.py`의 T11~T13, `test_core_lib_capabilities.py`를 함께 돌려 `61 passed`, exit 0 |
| 파괴한 파일 | `services/backtest-service/backtest_service/diagnostics/synthetic_dry_run.py`(아래 표의 SD), `services/backtest-service/backtest_service/engine/engine.py`(EN), `services/backtest-service/backtest_service/adapters/cost_model.py`(CM), `services/core-lib/core_lib/capabilities.py`(CAP). 시험 파일과 fixture는 바꾸지 않았다. |
| 파괴와 되돌리기 방법 | 세션 scratch 디렉터리의 도우미 스크립트가 파괴마다 정해 둔 원문을 정확히 한 곳에서 찾아 바꾸고, 시험을 돌린 뒤 같은 치환을 거꾸로 적용해 원문을 되살렸다. 원문이 정확히 한 번 나오지 않으면 스크립트가 멈춘다. `git checkout`, `git reset --hard`, `git stash`, `git add`는 쓰지 않았다. |
| 되돌린 뒤 확인 | 파괴마다 네 파일 각각의 `git hash-object`가 `git rev-parse HEAD:<파일>`과 같은지 비교했고, `git diff --stat`이 빈 출력임을 확인했다. |
| 시험 명령 | 저장소 루트에서 `PYTHONPYCACHEPREFIX=<scratch>/pyc/<파괴 id> .venv/bin/python -m pytest <파일>::<시험> -q -p no:cacheprovider`. `integration`과 `acceptance` 표시는 쓰지 않았다. 데이터베이스에는 접속하지 않았다. |

아래 표에서 시험 이름은 설계 6.3절의 번호로 부른다. T1~T8과 T14는 `services/backtest-service/tests/test_synthetic_dry_run.py`,
T9, T10, T15는 `services/backtest-service/tests/test_author_check_command.py`, T11~T13은
`services/backtest-service/tests/test_engine_and_harness.py`에 있다. 정식 이름은 다음과 같다.

| 번호 | 시험 |
|---|---|
| T1 | `test_the_synthetic_timeframe_prefers_1h_then_the_shortest_producible` |
| T2 | `test_an_unproducible_declaration_is_refused_before_any_run` |
| T3 | `test_the_1h_inputs_are_the_pre_change_inputs` |
| T4 | `test_the_baseline_1h_strategies_keep_their_pre_change_dry_run_results`(표 G의 12쌍) |
| T5 | `test_a_4h_only_strategy_runs_on_the_utc_4h_grid_over_the_same_prices` |
| T6 | `test_the_daily_series_reaches_the_end_of_a_longer_window` |
| T7 | `test_a_path_one_day_wide_is_its_own_daily_series` |
| T8 | `test_the_feed_serves_its_path_minutes_and_daily_only` |
| T9 | `test_stage_6_reports_an_unproducible_timeframe_as_failed` |
| T10 | `test_stage_6_reports_the_timeframe_that_ran` |
| T11 | `test_protection_is_planned_at_the_decision_price_and_kept_after_the_fill`(세 경우) |
| T12 | `test_funding_settles_only_at_utc_boundaries_with_measured_or_fallback_rates` |
| T13 | `test_end_of_data_and_a_data_gap_close_at_the_last_confirmed_close` |
| T14 | `test_a_1m_only_strategy_runs_on_its_minute_path` |

## 2. 파괴와 결과

판정의 뜻은 다음과 같다. "잡힘"은 지목한 시험 가운데 적어도 하나가 실패했다는 뜻이다. "못 잡음(시험 없음)"은 파괴가 유효한데
어떤 시험도 실패하지 않았다는 뜻이다. "무효"는 파괴 자체가 동작을 바꾸지 못했거나 다른 이유로 실패해 판정할 수 없다는 뜻이다.

| # | 파괴(편집) | 파일 | 돌린 시험 | 결과 | 판정 |
|---|---|---|---|---|---|
| M1 | `synthetic_timeframe`의 `if TIMEFRAME in declared: return TIMEFRAME` 두 줄을 지워 가장 짧은 것만 고르게 했다. | SD | T1 | T1 실패: `["15m","1h"]`에서 `assert '15m' == '1h'`. `1 failed` | 잡힘 |
| M2 | `width < best[0]`을 `width > best[0]`으로 바꿔 가장 긴 것을 고르게 했다. | SD | T1, T5 | T1 실패: `('4h', '15m')`에서 `assert '4h' == '15m'`. T5는 통과했다. `1 failed, 1 passed` | 잡힘. T5가 통과한 것은 설계대로다(후보가 `["4h"]` 하나라 이 파괴를 가르지 못한다). |
| M3 | `width < best[0]`을 `width <= best[0]`으로 바꿔 같은 길이에서 뒤의 것을 고르게 했다. | SD | T1 | T1 실패: `["2h","120m"]`에서 `assert '120m' == '2h'`. `1 failed` | 잡힘 |
| M4 | 만들 수 있는 후보가 없을 때 `UnsupportedSyntheticTimeframe`을 내는 대신 `return TIMEFRAME`(`"1h"`)으로 바꿨다. | SD | T2, T9 | T2 실패: `DID NOT RAISE UnsupportedSyntheticTimeframe`. T9 실패: 발견의 `detail`이 `ValueError: strategy does not support the configured timeframe`이라 `UnsupportedSyntheticTimeframe: `으로 시작하지 않는다. `2 failed` | 잡힘 |
| M5 | `producible_width`의 조건을 `if width > _DAY:`만 남겨 "하루를 나눔" 조건을 지웠다. | SD | T1 | T1 실패: `producible_width('7h')`가 `None`이 아니라 7시간이다. `1 failed` | 잡힘 |
| M6 | `path_base`가 시간대 검사만 하고 언제나 `BASE`(01:00 UTC)를 돌려주게 했다. | SD | T1, T5 | T1 실패: `path_base('4h')`가 2026-01-01 01:00이다. T5 실패: 4h 경로의 `open_time`이 14,400초의 배수가 아니다. `2 failed` | 잡힘 |
| M7 | `path_base`가 시간대 검사만 하고 언제나 그날 00:00(`BASE.replace(hour=0)`)을 돌려주게 했다. | SD | T1, T3, T4 | T1 실패: `path_base('1h')`가 00:00이다. T3 실패: 1h 경로 해시가 `c9861110…`이고 기대값 `76097e98…`과 다르다. T4의 12쌍 모두 실패(`evidence_hash`가 표 G와 다름). `14 failed` | 잡힘 |
| M8 | 경로의 봉 시각을 `first_open + width * index`에서 `first_open + timedelta(hours=index)`로 바꿨다. | SD | T5 | T5 실패: 4h 변형의 `dry_run`에서 Engine이 `ValueError: evaluation period contains no confirmed candles`를 냈다. `1 failed` | 잡힘. 격자 단언에 닿기 전에 실행 자체가 실패해서 잡혔다. |
| M9 | 경로의 난수 뽑기 순서를 바꿔 low를 high보다 먼저 뽑게 했다. | SD | T3, T4 | T3 실패: 1h 경로 해시가 `49d00d1d…`다. T4의 12쌍 모두 실패. `13 failed` | 잡힘 |
| M10 | 하루 길이가 아닌 경로의 일봉을 `synthetic_daily_candles(last_close=path[-1].close_time)`에서 `synthetic_daily_candles()`로 바꿔 일봉 끝을 1h 경로 끝에 고정했다(D5 되돌림). | SD | T6 | T6 실패: 4h 경로 feed의 일봉이 `assert 70 == 100`. `1 failed` | 잡힘 |
| M11 | 하루 길이 경로의 일봉을 경로 자체(`replace(candle, timeframe="1d")`) 대신 별도 seed 계열 `synthetic_daily_candles(last_close=...)`로 바꿨다(D6 되돌림). | SD | T7 | T7 실패: `"24h"` 경로에서 `candles(SYMBOL, "1d", 끝)`의 첫 봉이 2025-11-02의 별도 계열 봉이고 기대한 경로 봉이 아니다. `1 failed` | 잡힘 |
| M12 | `SyntheticFeed.candles`의 경로 분기를 `tf == self._timeframe`에서 `tf == TIMEFRAME`(`"1h"`)으로 바꿨다. | SD | T5, T8 | T5 실패: 4h 실행에서 `LookupError: the synthetic feed serves 4h, 1m, and 1d only`. T8 실패: `feed.candles(SYMBOL, "4h", end)`가 같은 `LookupError`. `2 failed` | 잡힘 |
| M13 | `_read_report`가 `timeframe`을 Evidence 값 대신 상수 `"1h"`로 채우게 했다. | SD | T5, T14, T10 | T5 실패: `assert '1h' == '4h'`. T14 실패: `assert '1h' == '1m'`. T10은 통과했다. `2 failed, 1 passed` | 잡힘. T10이 통과한 것은 설계대로다(T10은 스크립트가 만든 보고를 쓰므로 `_read_report`를 거치지 않는다). |
| M14 | `_apply_fill`이 `_stop_price`를 `fill.reference_price - (signal.price - signal.stop_loss)`로, 곧 체결 기준가에서 계획 거리만큼으로 다시 계산하게 했다. | EN | T11 | T11의 (가) `signal-exit-atr-stop`과 (나) `manual-stop` 실패: 손절 청산의 `execution_ts`가 1767240000000으로 기대한 1767243600000보다 한 시간 이르다(저가 93 봉에서 닫힘). (다) `manual-target`은 통과했다. `2 failed, 1 passed` | 잡힘 |
| M15 | `_apply_fill`이 `_take_profit_price`만 `fill.reference_price + (signal.take_profit - signal.price)`로 다시 계산하게 했다. | EN | T11 | T11의 (다) `manual-target` 실패: 기대한 `TAKE_PROFIT` 대신 `END_OF_DATA`로 닫혔다(목표가가 124가 되어 닿지 않음). (가)와 (나)는 통과했다. `1 failed, 2 passed` | 잡힘 |
| M16 | `step_open`에서 `(open, close]` 경계 정산 반복을 손절과 익절 감시 블록 **뒤로** 옮겼다. | EN | T12 | T12 실패: (나)의 정산이 `[]`이고 기대한 `[(2026-01-01 08:00, 0.0001, "fallback")]`가 없다. `1 failed` | 잡힘 |
| M17 | `_close_at_data_gap`의 가상 봉 시가, 고가, 저가, 종가 넷 모두를 다음 평가 봉의 시가로 바꿨다(`self._evaluation`에서 다음 봉을 찾음). | EN | T13 | T13 실패: (나)의 `DATA_GAP` 체결이 기준가 103, 체결가 102.9897, 수수료 0.2059794로 기대한 101.25, 101.239875, 0.20247975와 다르다. `1 failed` | 잡힘 |
| M18 | `BacktestCostModel`의 `funding_fallback_rate` 기본값을 `Decimal("0.0001")`에서 `Decimal("0")`으로 바꿨다. | CM | T12 | T12 실패: (가)의 2026-01-02 00:00 정산이 `0.0` fallback이고 기대한 0.0001과 다르다. `1 failed` | 잡힘 |
| M19 | `_prepare_funding_sources`가 `LookupError`에서 비용 모형 대신 상수 `Decimal("0.0001")`을 쓰게 했다. | EN | T12 | T12 실패: (라)의 2026-01-02 00:00 정산이 0.0001이고 기대한 0.0002와 다르다. `1 failed` | 잡힘 |
| M20 | `_settle_at_boundary`의 선물 검사를 지워 `if not is_funding_boundary(boundary):`만 남겼다. | EN | T12 | T12 실패: (다) spot 실행에서 `ValueError: funding applies to futures positions only`. `1 failed` | 잡힘. 정산 행 수 단언에 닿기 전에 장부(`apply_funding`)의 선물 검사가 예외를 내서 잡혔다. |
| M21 | `finalize`의 가상 봉 시가, 고가, 저가, 종가 넷 모두를 마지막 봉의 시가(`last.open`)로 바꿨다. | EN | T13 | T13 실패: (가)의 `END_OF_DATA` 체결이 기준가 103, 체결가 102.9897로 기대한 103.5, 103.48965와 다르다. `1 failed` | 잡힘 |
| M22 | `producible_width`가 `except (ValueError, OverflowError)` 대신 `except ValueError`만 받게 했다. | SD | T1 | T1 실패: `"1000000000d"`에서 `OverflowError: days=1000000000; must have magnitude <= 999999999`. `1 failed` | 잡힘 |
| M23 | `SyntheticFeed.candles`의 자르기를 `candle.close_time <= up_to`에서 `candle.close_time < up_to`로 바꿨다. | SD | T8 | T8 실패: `feed.candles(SYMBOL, "4h", end)`에서 마지막 봉(2026-02-09 20:00 시작)이 빠졌다. `1 failed` | 잡힘. 안쪽 시각 단언보다 앞의 경로 끝 단언에서 먼저 잡혔다. |
| M24 | `SyntheticFeed`의 하루 길이 판단을 `path[0].close_time - path[0].open_time == _DAY`에서 `self._timeframe == "1d"`로 바꿨다(첫 판의 규칙). | SD | T7 | T7 실패: `"24h"` 경로의 일봉이 별도 계열이다(M11과 같은 지점). `1 failed` | 잡힘 |
| M25 | `SyntheticFeed.candles`에서 경로 분기(`tf == self._timeframe`)를 `"1m"` 분기보다 앞으로 옮겼다. | SD | T8 | T8 실패: `"1m"` 경로에서 `"1m"` 요청이 `minute_candles(경로)`가 아니라 경로 자체다(첫 봉의 `quote_volume`이 10000.0). `1 failed` | 잡힘 |
| M26 | `run_strategy`가 `run_name`이 `again-`으로 시작하는 둘째 실행에서 경로 앞에 봉 하나를 더 붙여 feed에 주게 했다. | SD | T4 | T4의 12쌍 모두 실패: Engine 경계에서 기록한 feed의 `candles(SYMBOL, "1h", 먼 미래)` 해시가 `a5bfd93c…`이고 기대값 `76097e98…`과 다르다. 첫째 실행의 feed는 이 파괴로 바뀌지 않으므로 실패한 것은 둘째 실행의 비교다. `12 failed` | 잡힘 |
| M27 | `run_strategy`가 둘째 실행의 설정을 `config.model_copy(update={"seed": 8})`로 바꾸게 했다. | SD | T4 | T4의 12쌍 모두 실패: `hashes_match`가 거짓이다(예: `bollinger-band-bounce`/`manual`). `12 failed` | 잡힘. 설계가 지목한 둘째 실행의 설정 비교보다 앞의 `hashes_match` 단언에서 먼저 잡혔다. |
| M28a-1 | `money_management.protection_anchored_at_decision_price`의 값을 `"decision_reference_price"`에서 `"fill_reference_price"`로 바꿨다. | CAP | T11 | T11의 세 경우 모두 끝의 능력 단언에서 실패: `assert 'fill_reference_price' == 'decision_reference_price'`. `3 failed` | 잡힘 |
| M28a-2 | `costs.funding_settlement`의 값을 `("00:00", "08:00", "16:00")`에서 `("00:00", "08:00")`로 바꿨다. | CAP | T12 | T12 실패: `assert ('00:00', '08:00') == ('00:00', '08:00', '16:00')`. `1 failed` | 잡힘 |
| M28a-3 | `exit.forced_close_at_last_close`의 값을 `("END_OF_DATA", "DATA_GAP")`에서 `("END_OF_DATA",)`로 바꿨다. | CAP | T13 | T13 실패: `assert ('END_OF_DATA',) == ('END_OF_DATA', 'DATA_GAP')`. `1 failed` | 잡힘 |
| M28b | `costs.funding_settlement`의 `verified_by` 첫 항목을 없는 시험 이름 `::test_funding_settles_at_a_name_no_test_has`로 바꿨다. | CAP | `services/core-lib/tests/test_core_lib_capabilities.py::test_every_capability_names_a_test_that_exists` | 실패: 없는 참조 목록에 `costs.funding_settlement -> …::test_funding_settles_at_a_name_no_test_has`가 있다. `1 failed` | 잡힘 |
| M28c | `costs.funding_settlement`의 `verified_by` 첫 항목을 있지만 관련 없는 시험 `::test_hold_leaves_its_reason_in_evidence_and_none_leaves_nothing`(같은 시험 파일에 있음)으로 바꿨다. | CAP | `services/core-lib/tests/test_core_lib_capabilities.py` 전체, `services/trading-plugins/tests/test_facts.py` 전체, T12 | 모두 통과. `45 passed` | 못 잡음(시험 없음). 아래 3절의 발견 F1. 설계 8.2절이 예상한 결과다. |

## 3. 발견

**F1. 능력 항목의 `verified_by`가 관련 없는 실제 시험을 가리켜도 잡는 자동 시험이 없다(M28c).** 이 파괴는 유효하다. 능력
항목이 증거로 내세우는 시험이 그 항목의 주장을 전혀 보지 않게 되었는데도, `test_every_capability_names_a_test_that_exists`는 이름이
존재하는지만 보고, `test_capabilities_match_the_source_entry_for_entry`는 facts 명령의 출력이 원천과 같은지만 보며, T12는 능력 항목의
값을 볼 뿐 `verified_by`를 보지 않는다. 그래서 무효한 파괴가 아니라 시험이 없는 경우다. 설계 8.2절 M28c와 설계 검토 NB4는 이 한계를
이미 적었고 "참조 검사의 한계, 6단계 코드 리뷰가 보는 자리"로 정했다. 이번 변경의 세 항목에 대해서는 6단계 코드 리뷰가 그 자리이며,
이 기록은 새 시험을 요구하지 않는다. 다만 이 한계는 세 항목만이 아니라 `PLATFORM_CAPABILITIES`의 모든 항목에 같이 걸린다.

M28c 말고는 못 잡은 유효 파괴가 없고, 무효로 판정한 파괴도 없다.

## 4. 진행 중의 사고와 처리

- **오래된 바이트코드로 M15의 첫 실행이 M14의 코드를 돌렸다.** 처음에는 `PYTHONPYCACHEPREFIX` 없이 저장소의 `__pycache__`를 같이
  썼다. M14와 M15는 `engine.py`의 크기를 같은 바이트 수만큼 바꾸고 1초 안에 이어서 적용되어, Python이 원본의 수정 시각(초 단위)과
  크기로 판단하는 `.pyc`의 유효성 검사를 통과했고 M15의 첫 실행이 M14의 결과(손절 두 경우 실패)를 그대로 냈다. M15만으로는 (가)와
  (나)의 손절이 바뀔 수 없어서 알아챘다. 이후 모든 실행은 파괴마다 다른 `PYTHONPYCACHEPREFIX`를 써서 바이트코드를 새로 만들었고,
  공유 캐시로 돌렸던 M1~M14와 M22를 모두 다시 돌렸다. 다시 돌린 결과는 첫 실행과 같았다. 위 표는 다시 돌린 결과다. M15의 첫 실행은
  버렸다.
- **M11의 첫 되돌리기가 멈췄다.** 파괴한 줄이 바로 아래 분기의 줄과 같은 텍스트가 되어 거꾸로 치환할 곳이 두 군데였고, 도우미
  스크립트가 "한 곳이 아님"으로 멈췄다. 그 줄을 Edit 도구로 손으로 되돌린 뒤 `synthetic_dry_run.py`의 blob이 HEAD의 blob
  `dffa0c9099b414aa4bdfa9893202eff822ab2c6e`와 같음을 확인했다. 치환 원문에 앞 줄을 더해 유일하게 만든 뒤 M11을 다시 돌렸고, 그 결과가
  위 표의 것이다. 이때부터 도우미 스크립트는 되돌린 뒤 네 파일의 blob을 HEAD와 비교했다.
- **M28c의 첫 실행은 없는 시험 파일 경로를 넣어 pytest가 수집 오류로 끝났다.** 판정에 쓰지 않았고, 올바른 경로
  (`services/trading-plugins/tests/test_facts.py`)로 다시 돌렸다.

## 5. 끝난 뒤의 상태

- 마지막 파괴를 되돌린 뒤 네 파일의 `git hash-object`가 모두 HEAD와 같았다: `synthetic_dry_run.py`
  `dffa0c9099b414aa4bdfa9893202eff822ab2c6e`, `engine.py` `fac6443c390ff8b0a7a9d518bd2342de95a135c0`, `cost_model.py`
  `c8cde808a7e40a492e8b5507e383eeeb492e89fc`, `capabilities.py` `6a8ddb5cc68c25826e90dc3ee53031cd00b579ed`. `git diff --stat`은 빈 출력이었다.
- 되돌린 트리에서 기준 실행의 시험 묶음에 `services/trading-plugins/tests/test_facts.py`를 더해 다시 돌렸고 `88 passed`, exit 0이었다.
- 이 기록을 쓰기 전 `git status --porcelain --untracked-files=all`은 기준선(`?? .env.bak-m4pro`)과 같았다. 이 기록을 쓴 뒤에는
  `?? docs/acceptance-issue-69.md` 한 줄만 기준선에 더해진다.

## 6. 요약

8.2절의 파괴 서른 개(M28a는 세 변형) 가운데 스물아홉 개가 지목한 시험에서 잡혔다. 못 잡은 것은 M28c 하나이고, 유효한 파괴이며
설계가 예상한 참조 검사의 한계다(F1). 무효로 판정한 파괴는 없다. M8, M20, M23, M27은 설계가 지목한 단언보다 앞의 단언이나
실행 중 예외에서 잡혔고, M2의 T5와 M13의 T10이 통과한 것은 설계가 적은 대로다.

## 7. 추가 능력 항목 `series.warmup_is_the_longest_requirement`의 파괴(설계 11.9절 M29~M38)

설계 문서 `docs/design-issue-69-dry-run-declared-timeframe.md` 11절의 능력 항목과 시험 T16
(`services/backtest-service/tests/test_engine_and_harness.py::test_series_are_seeded_from_the_longest_warmup_on_their_stream`)을 구현한
작업 트리에서, 11.9절의 파괴를 하나씩 넣고 지목한 시험을 돌린 뒤 Edit 도구로 손으로 되돌렸다.

### 7.1 기준

| 항목 | 값 |
|---|---|
| 브랜치 | `feat/round-8-bollinger-breakout` |
| 기준 커밋(HEAD) | `35bfe92`. 11절의 구현(C9, C10)은 아직 커밋되지 않은 작업 트리 변경이다. 이 회차는 구현 단계 agent가 구현과 파괴를 함께 맡았으므로, 파괴는 코드 리뷰 전의 작업 트리에 대해 측정했다. |
| 시작 시 `git status --porcelain --untracked-files=all` | ` M services/backtest-service/tests/test_engine_and_harness.py`, ` M services/core-lib/core_lib/capabilities.py`, `?? .env.bak-m4pro`. scratch 디렉터리의 `t16-baseline.txt`에 저장했다. |
| 실행 환경 | 저장소 루트의 `.venv`(Python 3.12.16, pytest 9.2.0) |
| 파괴 전 기준 실행 | T16과 기존 warm-up 시험 셋을 함께 돌려 `4 passed` |
| 파괴한 파일 | `services/backtest-service/backtest_service/engine/engine.py`(EN), `services/core-lib/core_lib/series/__init__.py`(SER), `services/core-lib/core_lib/capabilities.py`(CAP). 시험 파일은 바꾸지 않았다. |
| 파괴와 되돌리기 방법 | Edit 도구로 한 곳을 바꾸고, 시험을 돌린 뒤 Edit 도구로 원문을 되살렸다. 파괴마다 `git diff -U0`로 그 파괴 하나만 들어 있음을 확인했다. `git checkout`, `git reset`, `git stash`, `git add`는 쓰지 않았다. |
| 시험 명령 | 저장소 루트에서 `.venv/bin/python -m pytest <파일>::<시험> -q -p no:cacheprovider`. 4절의 오래된 바이트코드 사고를 고려해, 시험이 통과한 두 파괴(M32의 T16, M37c)는 파괴마다 다른 `PYTHONPYCACHEPREFIX`로 다시 돌려 같은 결과를 확인했다. 실패한 파괴는 모두 그 파괴에서만 나올 수 있는 값으로 실패했으므로 오래된 코드가 돌았을 가능성이 없다. `integration`과 `acceptance` 표시는 쓰지 않았고 데이터베이스에는 접속하지 않았다. |

T16은 단언을 (가), (나), (다), (라), (바), (사)의 순서로 이어 가는 시험 하나이므로, 아래 결과는 처음 실패한 단언을 적는다.

### 7.2 파괴와 결과

판정의 뜻은 2절과 같다.

| # | 파괴(편집) | 파일 | 돌린 시험 | 결과 | 판정 |
|---|---|---|---|---|---|
| M29 | `Engine.run`의 `_series_preloads`를 `preload[-self._required_warmups[stream] :]`에서 `preload`로 바꿔 후보 전체를 남겼다. | EN | T16 | (가)의 `(warmup_candles, warmup_start)`에서 `assert (120, 1766797200000) == (51, 1767045600000)`. `1 failed` | 잡힘. (라)는 그 앞의 (가)에서 멈췄으므로 이 실행에서 닿지 않았다. |
| M30 | `preload`의 실행 시간대 분기를 `single_state.seed(preload)`에서 `single_state.seed(preload[-resolved.min_history :])`로 바꿨다. | EN | T16 | (가)의 첫 평가 봉 RSI에서 `assert 93.77051374710219 == 82.0588951570698`(15봉 seed 값 대 51봉 seed 값). `1 failed` | 잡힘. (다)의 ATR 단언은 (가)에서 멈춰 닿지 않았다. |
| M31 | `_warmups_by_stream`의 실행 계열 초기값을 `strategy_min_history`에서 `1`로 바꿔 전략의 `min_history`를 무시했다. | EN | T16 | (가)는 통과하고 (나)에서 `assert (51, 1767045600000) == (120, 1766797200000)`. `1 failed` | 잡힘 |
| M32 | `_warmups_by_stream`의 정책 요구 줄을 `max(warmups.get(stream, 0), requirement.min_history)`에서 `max(warmups.get(stream, 0), 0)`으로 바꿔 정책 요구의 수를 무시했다(계열 키는 남김). | EN | T16, `test_warmup_counts_are_kept_per_timeframe_and_policy_minimum_wins` | T16 통과. 기존 시험 실패: `{('BTCUSDT', '5m'): 14} != {('BTCUSDT', '5m'): 50}`. `1 failed, 1 passed`(새 바이트코드 캐시로 다시 돌려 같음) | 잡힘. T16이 통과한 것은 설계대로다(T16의 정책 요구 ATR(14)는 어느 실행에서도 가장 긴 요구가 아니다). |
| M33 | 적용하지 않았다. | — | — | — | 무효(설계가 뺀 파괴). 줄인 능력 항목은 paired series와 다른 시간대 series의 seed 길이를 주장하지 않으므로(설계 D15, N13), 그 파괴를 잡을 시험이 없는 것이 이 항목에 대해 결함이 아니다. |
| M34 | `_turtle_n_from_daily`가 `_series_histories`의 일봉 가운데 `_series_preloads[(symbol, "1d")]`의 첫 봉 이후만 쓰게 했다. | EN | T16 | (바)에서 `assert 2 == 3.174041395887976`(잘라낸 일봉의 N 2.0 대 모든 일봉의 N). `1 failed` | 잡힘 |
| M35 | `preload`의 `self._confirmed = list(self._preload)`를 잘라내지 않은 후보 전체(`close_time <= start`인 모든 봉)로 바꿨다. | EN | T16 | (가)의 첫 평가 봉 `candles` `open_time` 목록 실패: 첫 항목이 2025-12-27 01:00(기대 2025-12-29 22:00)이고 69개가 더 많다(길이 121). `1 failed` | 잡힘 |
| M38 | `self._confirmed`를 후보의 가장 오래된 `len(self._preload)`개(51봉)로 바꿨다. 길이, 지표 값, warm-up 기록은 그대로다. | EN | T16 | (가)의 `candles` `open_time` 목록 실패: 첫 항목이 2025-12-27 01:00(기대 2025-12-29 22:00), 길이는 같다. `1 failed` | 잡힘 |
| M36 | `series_descriptor_parts`의 키 검사를 `set(descriptor) - {"min_history"}`로 바꿔 `min_history` 키를 받아 들이게 했다. | SER | T16 | (가)~(바)는 통과하고 (사)에서 `Failed: DID NOT RAISE ValueError`. `1 failed` | 잡힘 |
| M37a | 능력 항목의 값을 `longest_requirement_per_stream`에서 `longest_requirement_per_series`로 바꿨다. | CAP | T16 | 끝의 값 단언에서 `'longest_requirement_per_series' == 'longest_requirement_per_stream'` 실패. `1 failed` | 잡힘 |
| M37b | `verified_by`의 첫 시험 이름을 없는 이름(`..._on_their_streams`)으로 바꿨다. | CAP | `test_every_capability_names_a_test_that_exists` | `series.warmup_is_the_longest_requirement -> ...::test_series_are_seeded_from_the_longest_warmup_on_their_streams`가 없는 시험으로 보고됐다. `1 failed` | 잡힘 |
| M37c | `verified_by`의 첫 시험을 있지만 관련 없는 `test_engine_defaults_come_from_installed_package_metadata`로 바꿨다. | CAP | `services/core-lib/tests/test_core_lib_capabilities.py`, `services/trading-plugins/tests/test_facts.py` | `44 passed`(새 바이트코드 캐시로 다시 돌려 같음) | 못 잡음(시험 없음). 유효한 파괴이며 3절 F1과 같은 참조 검사의 한계다. 설계 11.9절이 이 결과를 예상했다. |

### 7.3 끝난 뒤의 상태

- 마지막 파괴를 되돌린 뒤 `engine.py`의 `git hash-object`는 `fac6443c390ff8b0a7a9d518bd2342de95a135c0`, `series/__init__.py`는
  `7dc67f5f32c1b4027eafb10fe42e3526556ed251`로 둘 다 HEAD와 같았다. `capabilities.py`는 11절의 항목만 더한 구현본
  `089fb7a83f82d3e24077c797586f99a440af4075`, 시험 파일은 `1395f59d666a75a2a401018f4b84caa303ca9a11`이다. `git diff --numstat`은 두 파일의
  추가 줄(292, 28)만 보이고 삭제 줄은 0이다.
- `git status --porcelain --untracked-files=all`은 7.1절의 시작 상태와 같았다. 이 기록을 쓴 뒤에는 ` M docs/acceptance-issue-69.md`만
  더해진다.
- 되돌린 트리에서 T16, `test_core_lib_capabilities.py`, `test_facts.py`를 새 바이트코드 캐시로 함께 돌려 `45 passed`였다.

### 7.4 요약

11.9절의 파괴 열둘(M29~M38과 M37a~M37c) 가운데 실제로 넣은 것은 열하나이고, 그 가운데 열이 지목한 시험에서 잡혔다. 못 잡은 것은
M37c 하나이며, 유효한 파괴이고 설계가 예상한 참조 검사의 한계다. M33은 설계가 뺀 파괴라 넣지 않았고 무효로 기록한다. M32에서 T16이
통과한 것은 설계가 적은 대로이며 기존 시험이 잡았다. M29와 M30은 설계가 함께 지목한 뒷부분의 단언((라), (다))에 닿기 전에 (가)에서
잡혔다.

## 8. main 54f86cf를 합친 뒤의 T4 재확인

#104가 `EVIDENCE_SCHEMA_VERSION`을 "1.13.0"으로 올려 T4의 표에 "1.13.0" 키를 더했다(설계 문서의 표 G). 합친 트리에서 M7(`path_base`가
시간대 검사만 하고 언제나 그날 00:00을 돌려줌)을 다시 넣고 T4만 돌렸다. 12쌍이 모두 실패했다(`12 failed, 15 deselected`). 파괴는 원래 내용을
다시 써서 되돌렸고 `synthetic_dry_run.py`는 HEAD와 같다.
