# 이슈 #106 설계: 1분봉 조회를 7일 이하의 읽기 구간으로 나누고 runner의 시계 조회에 하한을 둔다

- 이슈: GitHub issue #106 `[34] 백테스트의 1분봉 조회가 DB 잠금 한도를 넘지 않게 한다`
- 브랜치: `fix/issue-106-candle-read-lock-limit`(main `54f86cf`에서 갈라졌다). 줄 번호는 모두 `54f86cf` 기준이다.
- 단계: 2(설계), 2026-12-18. Codex 설계 검토 1회차(`gpt-6.2-sol`, xhigh, Blocking 6), 2회차 확인(같은 모델과 수준, Blocking 6:
  1회차 B3, B5, B6이 풀리지 않았고 새 결함이 셋), 3회차 확인(같은 모델과 수준, Blocking 3: B6과 M15가 풀리지 않았고 새 결함이 하나),
  4회차 확인(같은 모델과 수준, Blocking 1: B6의 R14가 남았다)을 조정한 판이다. 지적마다 무엇을 코드로 확인했고 무엇을 바꾸었는지는
  13절(1회차), 14절(2회차), 15절(3회차), 16절(4회차)에 있다. 네 절이 어긋나면 뒤의 절과 본문이 맞다.
- 분류: **money-path**(`.claude/OBJECTIVE.md`). runner와 data feed는 Engine이 읽는 캔들과 시계의 일정을 정한다. 결과가 그대로여야
  하는 변경이지만 그것은 시험과 측정으로만 보일 수 있다.
- scratch 디렉터리: `<S>`는 `/private/tmp/claude-501/s/732617561823/scratchpad`다. 측정 스크립트와 출력은 모두 여기에 있다(12절).
- 데이터베이스: 개발 DB(`127.0.0.1:55432`)의 `crypto_data`와 `signal_db`를 읽기 전용 연결로만 읽었다. catalog는 메모리
  (`backtest_service.diagnostics.synthetic_dry_run.MemoryCatalog`), Evidence는 `<S>` 아래 임시 폴더에 쓰고 실행마다 지웠다.
  `runner.run_backtest`와 web-api는 부르지 않았고 `backtest_db`에는 연결하지 않았다. `ohlcv_futures`에는 종목과 시간 조건이 있는
  조회만 냈다. docker는 쓰지 않았고 DB 설정은 바꾸지 않았다. `-m integration`이나 `-m acceptance`로 돌린 시험은 없다. 제품 코드와
  시험 코드는 고치지 않았다. 설계의 효과는 `<S>`의 원형(연결을 감싸 같은 규칙으로 나누는 코드)으로 쟀다. 1회차 조정에서 `<S>`의 측정
  스크립트 둘을 고치고, main 코드의 사본(`<S>/main-54f86cf`, `git archive`로 꺼냈고 저장소의 git 상태는 바꾸지 않았다)과 데이터 상태
  기록 스크립트(`<S>/r1/data_state.py`)를 더했다(8.4절, 12절). 2회차 조정에서는 `data_state.py`의 docstring만 고쳤다(동작은 그대로,
  14절 B3). 3회차 조정에서는 `<S>/run_measure.py`와 `<S>/feed_equivalence.py`의 잠금 집계를 고치고(표본이 붙지 않은 문장은 최댓값이
  없다, 15절) 그 집계를 DB 없이 확인하는 `<S>/r1/check_lock_gate.py`를 더했다. 4회차 조정에서는 `check_lock_gate.py`가 거부 경우마다
  단언하게 고치고, R14의 호출 범위와 HEAD 실패 지점을 HEAD 코드와 메모리 표로 확인하는 `<S>/r1/check_r14_head.py`를 더했다(16절).
  3회차와 4회차 조정에서는 DB에 연결하지 않았다.

낱말

| 낱말 | 뜻 |
|---|---|
| chunk | TimescaleDB hypertable의 시간 분할 단위다. `public.ohlcv_futures`의 chunk는 UTC 자정에서 다음 UTC 자정까지의 하루다(2절의 F2). |
| 읽기 구간 | 조회 문장 하나가 읽는 반열린 시간 범위 `[시작, 끝)`이다. 이 설계가 긴 범위를 나누는 단위다. |
| 하한 | `BacktestDataFeed._history_floor`(`services/backtest-service/backtest_service/adapters/data_feed.py` 140행)다. `limit_history`로 정하고 `None`이면 하한이 없다. |
| 시계 일정 | `BacktestClock`이 가진 시각의 목록(`services/backtest-service/backtest_service/adapters/clock.py` `BacktestClock.__init__` 35행의 `_schedule`)이다. |
| 잠금 수 | `pg_locks`에서 한 backend(pid)가 가진 행의 수다. fast-path 잠금과 그 트랜잭션의 가상 트랜잭션 ID 잠금 1개를 포함한다. |
| 문장 잠금 최댓값 | 조회 문장 하나가 실행되는 동안 그 backend의 잠금 수가 가장 컸을 때의 값이다. autocommit 연결에서는 문장마다 트랜잭션이 끝나므로 이 값이 그 트랜잭션의 최댓값이다. |
| 평가 봉 | `Engine.run`의 `self._evaluation`(`services/backtest-service/backtest_service/engine/engine.py` 501~505행), 곧 `open_time ≥ config.start`이고 `close_time ≤ config.end`인 전략 시간봉이다. |

## 0. 분류와 범위

| 항목 | 내용 |
|---|---|
| 바꾸는 파일 | `services/backtest-service/backtest_service/runner.py`, `services/backtest-service/backtest_service/adapters/data_feed.py`, 새 시험 파일 둘과 바뀌는 기존 시험(8절), 시험 쪽 연결 도우미 둘(`tests/test_acceptance_e2e.py` `_connect`, `tests/test_integration_postgres_adapters.py` `_connect`, 6.1절과 F25). Engine(`engine.py`), `BacktestClock`, core-lib는 바꾸지 않는다. |
| 범위 밖 | `services/signal-service/signal_service/infrastructure/data_feed.py`(같은 문제가 있는지만 6.4절에 적는다), 실행 화면 버튼 문제(`apps/web/src/pages/run-management-page.tsx`), #69의 작업과 그 브랜치 `feat/round-8-bollinger-breakout`, DB 설정 |
| 바꾸지 않는 규칙 | Engine이 읽는 구간의 규칙: `limit_history(config.start - self._warmup_span())`(`engine.py` `Engine._load_histories` 1967행), 모자라면 `limit_history(None)`으로 풀고 다시 읽는다(1971행, `Engine._prepare_money_management_sources` 2143행). |
| 데이터베이스 | PostgreSQL 쓰기 없음. 새 시험은 PostgreSQL에 연결하지 않는다. |

## 1. 지금 잘못된 것

`ohlcv_futures`를 읽는 문장 하나는 닿는 chunk마다 잠금을 잡고(2절 F6), PostgreSQL은 그 잠금을 공유 잠금 테이블에 둔다. 이 테이블이
차면 그 문장이 `out of shared memory`로 실패한다. 지금 코드에는 닿는 chunk 수에 상한이 없는 문장이 넷 있다.

| # | 자리 | 문장 | 읽는 범위 |
|---|---|---|---|
| 1 | `runner.py` `_engine` 88행 `feed.candles(config.symbol, config.timeframe, config.end)` | `_CANDLES_SQL`(`data_feed.py` 25~33행). runner가 만든 feed에는 하한이 없다. | 저장된 가장 오래된 1분봉부터 `config.end`까지. 오늘은 1,982일이다. |
| 2 | `Engine._read_histories` 2025행(`_load_histories` 1967행이 하한을 둔 뒤) | `_CANDLES_SINCE_SQL`(`data_feed.py` 34~43행) | `config.start - _warmup_span()`부터 `config.end`까지. 실행 기간이 길면 길어진다. |
| 3 | `Engine._load_histories` 1971행과 `Engine._prepare_money_management_sources` 2143행의 `limit_history(None)` 뒤 재조회 | `_CANDLES_SQL` | 저장된 처음부터 `config.end`까지 |
| 4 | `BacktestDataFeed.source_candles` 238~241행(`Engine._validate_minute_origin` 2789행, `Engine._origin_facts` 2759행) | `_SOURCE_CANDLES_SQL`(`data_feed.py` 44~53행) | Evidence 기록 범위의 시작(가장 이른 warm-up 봉)부터 `config.end`까지 |

1번의 결과는 `BacktestClock.from_candles`(`runner.py` 96행)로 시계를 만드는 데에만 쓰인다. Engine은 `_load_histories`에서 하한을
바꾸고, 하한이 바뀌면 `limit_history`(`data_feed.py` 149~162행)가 두 캐시를 비우므로 1번이 읽은 행은 다시 쓰이지 않는다.
종료일이 2026-12-04인 실행은 1번에서 6.8초 뒤 실패한다(2절 F12). 1번을 고쳐도 2~4번은 실행 기간이나 저장 기간이 길어지면 같은
오류를 낸다.

이 설계가 찾은 다섯째 원인이 있다. psycopg는 같은 SQL 문장을 한 연결에서 준비 없이 다섯 번 실행한 뒤 여섯 번째 실행에서 서버 쪽
prepared statement로 바꾸고(F9), PostgreSQL은 그 prepared statement의 처음 다섯 번(여섯~열 번째 실행)을 custom plan으로 실행한 다음
여섯 번째(열한 번째 실행)에서 generic plan을 만들어 비용을 견준다. 시간 조건이 매개변수인 generic
plan은 chunk를 계획 단계에서 거를 수 없어서 모든 chunk를 잠근다(2절 F9). 그래서 범위를 나누어 같은 문장을 여러 번 내면 열한 번째
문장이 모든 chunk를 잠글 수 있다(30일 구간 원형에서 실제로 11,941개를 잡았다, F9). generic plan을 고를지는 비용 비교에 달려 있다. 지금
코드에서도 펀딩 조회(`_FUNDING_SQL`)는 열한 번째가 1,709개를 잡고, PostgreSQL이 generic plan을 고른 뒤로는 조회마다 571개를 잡는다(F9).
`build_harness`가 한 연결로 Engine 여럿을 돌리면 `_CANDLES_SINCE_SQL`도 열한 번째 실행에서 같은 일을 겪을 수 있다.

## 2. 확인한 사실

| # | 사실 | 근거 |
|---|---|---|
| F1 | PostgreSQL 16.11, TimescaleDB 2.25.1. `max_locks_per_transaction` 64, `max_connections` 100, `max_prepared_transactions` 0, `autovacuum_max_workers` 3, `max_worker_processes` 8, `max_wal_senders` 10. | `SHOW`, `<S>/probe_objects.out` |
| F2 | `ohlcv_futures`는 hypertable이고 chunk가 1,982개(2021-07-01부터 2026-12-04 전까지)다. `timescaledb_information.dimensions`의 `time_interval`은 1일이다. 모든 chunk의 `range_start`가 UTC 자정이고 길이가 정확히 1일이다(어긋난 chunk 0개). 모든 chunk가 압축되어 있고 segmentby는 `symbol, exchange, timeframe`, orderby는 `time DESC`다. `funding_rates`는 chunk 284개, 7일 간격이다. | `timescaledb_information.chunks`, `dimensions`, `compression_settings` 조회 |
| F3 | 인덱스는 셋이다. `pk_ohlcv_futures`는 `UNIQUE (time, symbol, exchange, timeframe)`, 나머지는 `ohlcv_futures_time_idx (time DESC)`, `ix_ohlcv_futures_symbol_time (symbol, exchange, time DESC)`다. 그러므로 한 종목, 한 거래소, `'1m'` 안에서 `time`은 겹치지 않는다. | `pg_indexes` |
| F4 | `BTC/USDT:USDT` 1분봉은 2021-07-01 00:00부터 2026-12-03 23:59까지 2,854,080행(= 1,982 × 1,440)으로 빠짐이 없다. 2021-07-01 전의 행은 없다(`EXISTS`가 거짓). 이 DB의 종목 표기는 `BTC/USDT:USDT`이고 `BTC/USDT`와 `BTCUSDT`로는 행이 없다. | `<S>/probe_full_history.out`, 조회 기록 |
| F5 | `timescaledb_information.chunks`의 `min(range_start)`는 2021-07-01 00:00 UTC다. `trader` 역할에 이 view의 SELECT 권한이 있다. 이 조회는 실행 중 잠금 32개(가상 트랜잭션 ID 포함)를 잡고 0.034초 걸린다. chunk 수와 무관한 상수다. | `<S>/probe_locks.out`, `<S>/probe_locks2.out` |
| F6 | `ohlcv_futures`의 한 종목 범위 조회가 chunk `c`개에 닿으면 그 backend의 잠금 수는 실행 중 `8c + 5`, 문장 실행이 끝난 뒤 트랜잭션이 끝나기 전까지 `6c + 5`다. `c` = 1, 2, 7, 14, 30, 31, 45, 60, 90, 180 열 경우 모두 식과 정확히 맞았다. 상수 5는 hypertable 본체와 그 인덱스 셋(4개)과 가상 트랜잭션 ID(1개)다. chunk 하나의 8개는 chunk 표, 그 인덱스 셋(chunk의 기본 키, `symbol, exchange, time`, `time`), 압축 chunk 표와 그 인덱스, TOAST 표와 그 인덱스다. 실행이 끝나면 그 가운데 둘이 풀린다. | `<S>/probe_locks2.out`, `<S>/probe_objects.out`(하루 범위의 잠금 대상 목록) |
| F7 | UTC 자정에 맞춘 7일 범위는 chunk 7개에 닿아 잠금 61개다. 같은 길이를 07:00에서 시작하면 chunk 8개에 닿는다(30일 범위로 잰 값: 자정 시작 245, 07:00 시작 253, 차이 8). | `<S>/probe_locks2.out` |
| F8 | `runner._connection(env, "crypto_data", read_only=True)`의 연결은 `autocommit`이 참이다(`runner.py` 61행 `autocommit=read_only`). 7일 범위를 읽은 직후 다른 연결에서 보면 그 backend의 `pg_stat_activity.state`는 `idle`이고 잡힌 잠금은 0개다. 문장 하나가 끝나면 잠금이 모두 풀린다. | `<S>/probe_locks.out` |
| F9 | psycopg 3.3.9의 `prepare_threshold` 기본값은 5다. `PrepareManager.get`(`psycopg/_preparing.py` 58~80행)은 같은 문장의 준비 없는 실행 수가 기준값 이상일 때 준비를 정하고, 그 수는 실행이 끝난 뒤 `maybe_add_to_cache`(128~158행)가 1씩 더한다. 그러므로 기준값 5에서는 처음 다섯 번이 준비 없이 돌고 여섯 번째 실행이 준비된다. `None`이면 준비하지 않는다(64행). 30일 단위로 나눈 원형을 기본값으로 돌리면 `_CANDLES_SINCE_SQL`의 열한 번째 실행(30일 범위)이 6.287초 걸리고 잠금 11,941개를 잡았다. 그 앞뒤의 같은 길이 문장은 0.1초 안팎, 표본 잠금 235개 이하였다. 펀딩 조회에서는 더 나쁘다. autocommit 연결에서 `_FUNDING_SQL`과 같은 문장을 14번 내고 매번 트랜잭션 안의 잠금을 세면 기본값에서 1~10번째 11개, 11번째 1,709개, 12~14번째 571개씩이고, `pg_prepared_statements`가 그 문장에 `generic_plans` 4, `custom_plans` 5를 보인다. PostgreSQL이 generic plan을 고른 뒤로는 조회마다 `funding_rates`의 chunk 284개와 그 인덱스를 모두 잠근다는 뜻이다. `prepare_threshold=None`이면 14번 모두 11개다. main 실행의 `_FUNDING_SQL` 문장 잠금 최댓값은 1,617~1,709이고, 원형(`prepare_threshold=None`)은 14 이하다. | `<S>/short_proto30.json` 11번 문장, `<S>/probe_peak.out`, `<S>/base_main_*.json`, `<S>/proto7_*.json` |
| F10 | `_SOURCE_CANDLES_SQL`과 `_CANDLES_SINCE_SQL`은 글자가 같고, Python이 같은 상수를 한 객체로 두므로 `data_feed._SOURCE_CANDLES_SQL is data_feed._CANDLES_SINCE_SQL`이 참이다. | `<S>` 확인 출력 |
| F11 | Engine이 시계를 쓰는 곳은 `Engine._move_clock`(3104~3108행), `step_open`의 검사(627~628행), `step_close`의 검사(685~688행) 셋뿐이다. `_move_clock`은 `run`의 루프(576, 578, 584행)에서 평가 봉의 `open_time`과 `close_time`으로만 불린다. 시계 일정은 Evidence에 기록되지 않는다. | `grep clock` |
| F12 | main에 있는 전략으로 이슈의 실패가 재현된다. `supertrend-ema200-flip`, `turtle`, BTC/USDT:USDT 4시간봉, 2025-01-01~2026-12-04를 main의 `runner._engine`으로 만들면 runner의 첫 조회(1번)가 6.368초 뒤 `OutOfMemory: out of shared memory`(HINT: `You might need to increase max_locks_per_transaction.`)로 실패한다. 그때 잠금 수는 12,661이다. | `<S>/fail_main_st_turtle.json` |
| F13 | 같은 실행을 설계 원형(7일 읽기 구간, runner 하한, `prepare_threshold=None`)으로 돌리면 `passed`로 끝난다. 거래 83건, 74.1초, 문장 잠금 최댓값 61이다. | `<S>/proto7_st_turtle_2526.json` |
| F14 | main과 원형의 Evidence 해시가 실행 네 쌍(`supertrend-ema200-flip` `turtle` 3년, `macd-ema200-zero-line` 3년, `vessel-reference` 1h 1년, `macd-ema200-zero-line` 2개월 30일 구간)에서 모두 같고 내보낸 스냅숏 필드(3.7절)도 같다. 시작이 봉 경계가 아닌 두 쌍은 main과 원형이 같은 오류로 끝났다(7.3절). | `<S>/base_main_*.json`, `<S>/proto7_*.json` |
| F15 | 저장된 전체 기간을 요구하는 세 조회를 원형으로 돌리면 모두 끝나고 표본 문장 잠금 최댓값은 62, 61, 61이다(7.4절). 2025-01-01까지 한 번에 읽은 결과와 나누어 읽은 결과는 1분 행 1,843,200개, 하한 없는 4시간봉, `dropped_bucket_count`(0과 0), 원본 대조 1분봉 1,843,200개가 모두 같다. 한 번에 읽은 그 문장은 잠금 10,173개를 잡았다. | `<S>/feed_equivalence.json` |
| F16 | `dropped_bucket_count`는 Evidence와 catalog 어디에도 기록되지 않는다. 읽는 곳은 `BacktestDataFeed.dropped_bucket_count`(`data_feed.py` 164~167행)와 시험(`test_input_execution_adapters.py` 135, 177, 265행)뿐이다. | `grep dropped_bucket_count` |
| F17 | `resample_confirmed_ohlcv`(`services/core-lib/core_lib/candles.py` 40~104행)는 봉 하나를 그 봉의 `[open_time, close_time)`에 든 1분 행만으로 판정한다(84~90행). 봉의 시작은 UTC epoch의 배수다(`_bucket_start` 113~116행). 행이 있는 첫 봉부터 `boundary - duration`이 든 봉까지 돌며, 1분이 하나라도 빠진 봉은 버리고 센다. | 코드 |
| F18 | `build_harness`(`runner.py` 138~175행)의 `engine_factory`는 언제나 `build_harness`에 넘어온 설정으로 `_engine`을 부른다(161~169행). Harness의 run 설정은 그 설정의 기간 안에 있다. `Harness.is_oos`(63행~)와 `Harness._run_walk_forward`(131행~)는 `Harness._segment_config`(326행~)로 기간을 안에서 나누고(그때 `run_name`과 `sweep.fold_label`도 바꾼다), web-api의 격자 sweep(`services/web-api/web_api/main.py` `_prepare_sweep` 543~590행)은 칸마다 `params`와 `money_management`(`_assign_sweep_axis` 485~507행), `run_name`(579행), `sweep.fold_label`(580~583행)을 바꾸고 `start`, `end`, `symbol`, `exchange`, `timeframe`은 그대로 둔다. 저장소 안에 `build_harness`를 부르는 곳은 `services/web-api/web_api/jobs.py` `_run_sweep_job` 255행과 acceptance 시험(`test_acceptance_e2e.py` 719, 1058, 1141행)이다. | 코드 |
| F19 | web-api는 실행 작업을 `ThreadPoolExecutor(max_workers=1)`(`jobs.py` 190행)로 하나씩 돌린다. | 코드 |
| F20 | `BacktestDataFeed`를 연결 없이 쓰는 시험 stub은 모든 문장에 같은 행을 돌려준다(`test_input_execution_adapters.py` `StubConnection` 50~62행). 계획한 변경을 메모리에서만 덮어씌운 채 그 파일을 돌리면 13건 중 12건이 통과하고, 첫 문장의 매개변수를 단언하는 `test_data_feed_resamples_complete_1m_rows_and_enforces_up_to` 하나만 실패한다(8.2절). HEAD에서는 13건 모두 통과한다. | `<S>/plan_plugin.py`, 실행 출력 |
| F21 | F6의 식은 문장이 실행되는 동안 머무는 잠금이다. backend가 처음 여는 chunk의 relation 정보를 읽는 동안에는 시스템 catalog 표 하나와 그 인덱스 하나(`pg_class`, `pg_attribute`, `pg_index`와 그 인덱스, fast-path 아님)가 잠깐 더해진다. 새 연결로 7일 구간 284개를 읽으며 다른 연결에서 쉬지 않고 6,062번 세면 최댓값은 63이었다(62가 10번, 63이 8번). 같은 연결로 한 번 더 읽으면 3,197번 가운데 최댓값 61이었다. | `<S>/probe_peak.out` |
| F22 | 실행이 기록 단계까지 가려면 `config.start`와 `config.end`가 **밀리초 단위로** 전략 시간봉의 epoch 격자 위에 있어야 한다. `Engine._record_source_snapshots`는 전략 시간봉 스냅숏을 `range_start = 전략 시간봉 warm-up 첫 봉의 open_time`(2531~2533행, 1m 전략이면 2506~2509행의 1분봉 시작)으로 기록하고, `Engine._record_ohlcv_snapshot`(2710~2719행)은 그때 `range_end = config.end`, `evaluation_start = config.start`, `evaluation_end = config.end`로 `build_ohlcv_gap_contract`(`adapters/ohlcv_gaps.py` 137~161행)를 부른다. 그 함수는 네 시각을 `_epoch_milliseconds`(43~46행, `int(timestamp × 1000)`이라 밀리초 아래를 버린다)로 바꾼 뒤 `range_end − range_start`와 `evaluation_end − evaluation_start`가 시간봉 길이의 배수가 아니면 `ValueError`를 낸다. `range_start`는 봉의 시작이라 격자 위에 있으므로(F17), 두 검사를 지나면 `config.end`와 `config.start`는 밀리초 아래를 버린 값이 격자 위에 있다. `RunConfig._normalize_utc`(`config/run_config.py` 462~466행)는 마이크로초를 그대로 받으므로 `00:00:00.000100Z` 같은 시작은 두 검사를 지난다. 그런 실행에서 Engine의 평가 봉 비교(`open_time ≥ config.start`, `datetime` 비교)는 `00:00`에 열리는 봉을 평가에서 뺀다. 정각에서 분 단위 이상 어긋난 시작으로 잰 두 설정은 main과 원형 모두 같은 오류("OHLCV evaluation range must align to its timeframe", "OHLCV snapshot range must align to its timeframe")로 끝났다. | 코드, `<S>/base_main_macd_unaligned*.json`, `<S>/proto7_macd_unaligned*.json` |
| F23 | 저장된 과거 행은 바뀔 수 있다. collector의 `PostgresOhlcvRepository.upsert_batch`(`services/collector/collector_service/infrastructure/postgres.py` 195~240행)는 `ON CONFLICT (time, symbol, exchange, timeframe) DO UPDATE`로 이미 있는 분의 값을 고쳐 쓴다. `init-scripts/02-init-crypto-data.sql`(227~247행)은 압축 정책(7일 뒤)과 보존 정책(2,000일 뒤 chunk 삭제)을 둔다. 개발 DB에는 두 작업이 실제로 예약되어 있다: `policy_compression` job 1005(12시간마다), `policy_retention` job 1007(하루마다, 다음 실행 2026-12-18 11:30 UTC, 마지막 성공 2026-12-17). 2021-07-01 chunk는 2026-12-23 00:00 UTC 뒤의 첫 보존 작업에서 지워지고, 그 뒤로 하루에 chunk 하나씩 지워진다. BTC 1분봉의 마지막 행은 2026-12-03 23:59이고 마지막 `ingest_time`은 2026-12-04 09:56 UTC라서 지금 collector는 이 DB에 쓰고 있지 않다. 2026-12-18 01:55 UTC의 상태는 chunk 1,982개, `min(range_start)` 2021-07-01, `max(range_end)` 2026-12-04, 압축되지 않은 chunk 0개, UTC 자정에서 어긋나거나 길이가 1일이 아닌 chunk 0개, 인덱스 3개, chunk 표들의 `n_tup_ins + n_tup_upd + n_tup_del` 합 0이다. | `timescaledb_information.jobs`, `job_stats`, `chunks` 조회, `<S>/r1/probe_jobs.out`, `<S>/r1/data_state_1.json` |
| F24 | `ohlcv_futures.volume`은 `NULL`을 허용한다(`init-scripts/02-init-crypto-data.sql` 16행, `ck_ohlcv_futures_volume`). `resample_confirmed_ohlcv`는 받은 모든 행의 `open`~`volume`이 `Decimal`인지 봉을 고르기 전에 검사하므로(`core_lib/candles.py` 55~68행) 읽은 범위 안의 `NULL` 거래량 행 하나가 `TypeError("volume must be returned as Decimal")`를 낸다. 기존 시험 `test_data_feed_rejects_present_but_incomplete_source_rows`(`test_input_execution_adapters.py` 254~264행)가 이 동작을 지킨다. 스키마의 다른 제약(가격 `NOT NULL`, 기본 키, `timestamptz`) 때문에 스키마를 지킨 행이 재표본 검사에 걸리는 경우는 `NULL` 거래량뿐이다. 이 DB의 BTC 1분봉에는 `NULL` 거래량 행이 없다: 7.4절 A2가 저장된 전체 기간을 하한 없이 재표본했고 오류가 없었다. | 코드, `<S>/feed_equivalence.json`, `<S>/r1/feed_equivalence_r1.json` |
| F25 | 저장소에서 실제 연결로 `BacktestDataFeed`를 만드는 곳은 `runner._engine`(85행), `test_acceptance_e2e.py` `_prepare_route_directions`(339~364행, 345행), `test_integration_postgres_adapters.py`의 303, 325, 336, 1158, 1338, 1475, 1592, 1768행뿐이다(`scripts`와 다른 서비스에는 없다). 두 시험 파일의 연결은 각 파일의 `_connect`(acceptance 74~84행, integration 262~271행)로 만들고, 둘 다 `options="-c default_transaction_read_only=on"`만 주어 autocommit이 아니고 `prepare_threshold`가 기본값 5다. 두 `_connect`로 만든 연결은 모두 읽기만 한다. 쓰기와 `commit()`은 integration의 `_connect_writer`(274~282행)만 하고, 두 파일에 `SET LOCAL`, 임시 표, 격리 수준 지정은 없다. `_prepare_route_directions`는 하한 없이 `candles(_SYMBOL, "1h", 2026-02-20)`을 읽는다. 저장된 처음(2021-07-01)부터 1,695일이므로 지금 코드에서 이 한 문장은 F6 식으로 약 `8 × 1,695 + 5 = 13,565`개를 잡아야 하고, F12의 실패 지점(12,661)을 넘는다(돌려 보지 않았다). | `grep BacktestDataFeed`, 코드 |
| F26 | `runner._engine`의 `catalog` 매개변수는 `BacktestCatalogStore`로 적혀 있고(81행), `MemoryCatalog`(`diagnostics/synthetic_dry_run.py` 219행)는 `CatalogStore` port를 구현할 뿐 `BacktestCatalogStore`가 아니다. `services/backtest-service/pyproject.toml`의 mypy 설정은 `files = ["backtest_service", "tests"]`, `strict = true`라서 시험 파일도 검사한다. `_engine`은 `catalog`를 Engine 생성자(`catalog: CatalogStore`, `engine.py` 340행)에 넘기기만 한다. | 코드 |
| F27 | `Engine._warmups_by_stream`(1930~1952행)은 자금 관리 정책이 요구하는 지표의 stream도 등록하므로 `turtle`의 일봉 stream `(symbol, "1d")`은 `_read_histories`가 하한을 둔 채 읽어 `_series_histories`에 둔다. `_prepare_money_management_sources`가 하한을 풀어도(2143행) `_turtle_n_from_daily`는 먼저 `_series_histories`의 일봉을 쓰므로(2149행) 일봉을 다시 읽지 않는다. 하한을 풀면 두 캐시가 비므로(`limit_history`), 그 뒤 `_prepare_funding_sources`(2201~2211행)가 1m가 아닌 전략에서 부르는 `candles(symbol, "1m", end)`가 하한 없는 조회가 된다. 1m 전략은 `_minute_history = list(self._history)`(2203행)로 복사하고 이 호출을 하지 않는다. `Engine.run`은 `reconcile_orphaned`(428행), `_load_histories`(487행), 평가 봉 검사(505~507행), `catalog.register`(566행) 순서로 부른다. | 코드 |

## 3. 결정

### 3.1 시계 일정을 만드는 곳

| 안 | 내용 | 판단 |
|---|---|---|
| (a) runner가 하한을 두고 읽는다 | `_engine`이 feed에 하한 `config.start`를 두고 읽은 뒤 하한을 푼다. 시계는 지금처럼 `BacktestClock.from_candles`로 만든다. | **고른다.** 바뀌는 곳이 `runner.py` 한 함수다. Engine, `Clock` port, Engine을 직접 만드는 시험 60여 곳(`BacktestClock.from_candles` 호출)이 그대로다. 평가 봉의 시각이 모두 일정에 든다는 것을 3.2절이 보인다. |
| (b) Engine이 이미 읽은 캔들로 시계를 만든다 | Engine 생성자에서 `clock`을 빼거나 `None`을 받아 `self._evaluation`으로 만든다. | 버린다. Engine의 생성자와 `Clock` port의 쓰임이 바뀌고, Engine을 만드는 시험과 진단(`diagnostics/synthetic_dry_run.py` 371행)이 모두 바뀐다. money-path의 중심 파일에 구조 변경이 생긴다. Engine이 adapter인 `BacktestClock`을 알아야 한다. |
| (c) 처음 쓰일 때 읽는 시계 | runner가 넘긴 시계가 첫 `now()`에서 feed를 읽어 일정을 만든다. | 버린다. 읽는 시점이 Engine 안의 하한 상태(`_prepare_money_management_sources`가 풀었는지)에 따라 달라진다. 숨은 결합이다. |
| (a′) (a)와 같되 하한을 `config.start`가 든 전략 시간봉의 시작으로 내린다 | `config.start − (epoch_milliseconds(config.start) mod timeframe_milliseconds(timeframe))` | 버린다. 기록 단계까지 가는 실행은 `config.start`를 밀리초 아래에서 버린 값이 봉 경계라(F22) 두 하한의 차이는 1밀리초보다 작다. 차이가 있는 실행은 시작이 경계가 아닌 실행이고, 그 가운데 분 단위 이상 어긋난 것은 어차피 기록 단계에서 오류로 끝난다. 밀리초 아래만 어긋난 시작은 기록 단계를 지나지만, 그때 `B(S)`(시작이 든 봉)는 `open_time < S`라 평가 봉이 아니고 Engine은 그 `open_time`으로 시계를 옮기지 않는다. 그러므로 두 안의 차이는 runner 조회에서 `B(S)`를 버리며 남기는 경고 한 줄과 `dropped_bucket_count` 많아야 1(3.6절)뿐이고, 둘 다 기록되지 않는다(F16). 산술과 import 둘, 시험 하나가 는다. |
| (d) 읽지 않고 시간 격자로 만든다 | `config.start`가 든 봉의 시작부터 `config.end`까지 전략 시간봉 길이마다 시각을 둔다. | 버린다. 지금은 성립하지만(F17: 봉 시작이 epoch 배수) 봉 정렬 규칙을 runner가 따로 가진다. 결측 봉의 시각까지 일정에 들어가 일정의 뜻이 바뀐다. DB를 읽지 않는 장점은 있으나 (a)의 조회도 7일 구간으로 나뉘어 상한이 있다. |

runner의 하한은 `config.start`다. 3.2절의 증명은 하한이 `config.start` 이하라는 것만 쓴다. `config.start`가 봉 경계가 아니면 그 시각이 든
봉 `B(S)`는 runner 조회에서 `S` 앞의 분이 빠진다. 재표본은 돌려받은 행이 든 첫 봉부터 돌므로(F17, `core_lib/candles.py` 75행),
`[S, B(S) + 봉 길이)`에 돌려받은 행이 하나라도 있을 때에만 `B(S)`가 버려지며 경고 한 줄과 `dropped_bucket_count` 1이 더해진다. 그 구간에
행이 없으면(예: 4시간봉에서 `S`가 03:59:30이고 첫 행이 04:00) 아무것도 더해지지 않는다. `B(S)`는 평가 봉이 아니므로 시계에는 영향이
없다. 분 단위 이상 어긋난 시작은 F22에 따라 기록 단계에서 오류로 끝나고, 밀리초 아래만 어긋난 시작은 기록 단계를 지나지만 결과는 Engine이
정하므로 지금과 같다.

**runner의 하한이 좁히는 행 검사(받아들인 동작 변경, 11절 O7).** 지금 runner의 시계 조회는 저장된 처음부터 `config.end`까지의 모든
1분 행을 재표본하므로, 그 범위의 어디에든 `NULL` 거래량 행(스키마가 허용한다, F24)이 있으면 `_engine`이 `TypeError("volume must be
returned as Decimal")`로 실패한다. 이 실패는 시계를 만들려고 읽은 부수 효과이고, 그 행은 실행 결과에 쓰이지 않는다. 바뀐 뒤 행의 위치에
따라 다음과 같이 된다.

| `NULL` 거래량 행의 위치 | 지금 | 바뀐 뒤 |
|---|---|---|
| `[config.start, config.end)` | `_engine`(runner 조회)에서 `TypeError` | 같다 |
| `[Engine 하한, config.start)`, Engine 하한은 `config.start − _warmup_span()` | `_engine`(runner 조회)에서 `TypeError`. `Engine.run`은 불리지 않는다. | `Engine.run`의 `_load_histories`(487행)에서 같은 `TypeError`. 그 앞에서 `reconcile_orphaned`(428행)가 불리고, `catalog.register`(566행)는 불리지 않는다. |
| Engine 하한보다 이른 곳, Engine이 하한 없이 다시 읽지 않는 실행 | `_engine`에서 `TypeError` | **검사하지 않는다.** 실행은 그 행을 읽지 않고 끝까지 돈다. |
| Engine 하한보다 이른 곳, Engine이 하한을 풀고 하한 없이 다시 읽는 실행(warm-up 부족의 재조회, 또는 `turtle` N 때문에 푼 뒤 1m가 아닌 전략의 펀딩 준비 조회, F27) | `_engine`에서 `TypeError` | 그 하한 없는 조회에서 같은 `TypeError` |

이 설계는 셋째 줄의 검사 축소를 받아들인다. Engine은 이미 자기 하한보다 이른 행을 읽지 않았고(`_load_histories` 1967행), Evidence와
결과는 Engine이 읽은 행만으로 정해진다. 실행이 쓰지 않는 저장 행의 품질을 실행마다 검사하는 것은 runner의 일이 아니다. R9가 세 줄을
고정한다. 둘째 줄은 실패하는 자리와 `reconcile_orphaned` 호출만 바뀌고 오류의 종류와 문구는 같다.
`reconcile_orphaned`는 끝나지 않은 run을 `ORPHANED`로 표시하는 정리 작업이고, 지금도 다음 실행이 같은 일을 한다.

runner는 읽은 뒤 `limit_history(None)`으로 하한을 푼다(`finally`). 그러면 Engine이 받는 feed는 지금과 같이 하한이 없고, 캐시는
비어 있다. Engine은 `_load_histories`에서 자기 하한을 두므로 Engine이 내는 DB 문장의 순서와 범위는 지금과 같다.

하한 조회가 빈 목록이면(기간 안에 닫힌 봉이 하나도 없으면) runner는 하한 없이 한 번 더 읽는다. 지금 코드와 같은 목록으로 시계를
만들어 Engine이 지금과 같은 오류("evaluation period contains no confirmed candles", 또는 그보다 먼저 나는 "insufficient warm-up
history")를 내게 하기 위해서다. 하한 없는 조회도 7일 구간으로 나뉘므로 실패하지 않는다. 저장된 행이 아예 없으면 지금처럼
`BacktestClock`이 "simulation schedule must not be empty"를 낸다. 이 분기는 반드시 오류로 끝나는 실행에만 쓰인다(3.2절 정리 3).
다른 처리는 11절 O1에 적는다.

feed가 `limit_history`를 갖지 않으면(Engine의 `_BoundedHistory` 검사가 거짓인 feed) runner는 지금처럼 하한 없이 한 번 읽는다.
Engine도 그런 feed에는 하한을 두지 않으므로 두 쪽의 판단이 같다.

### 3.2 평가 봉의 시각이 시계 일정에 모두 든다

이 절의 정리는 실행 하나가 읽는 동안 저장된 행이 바뀌지 않는다는 전제 D(3.9절) 위에서 성립한다. runner의 조회와 Engine의 조회는
서로 다른 문장이라서, D가 깨지면 두 조회가 다른 행을 볼 수 있다(그때의 동작은 3.9절).

기호: `S = config.start`, `U = config.end`, `B(t)`는 시각 `t`가 든 전략 시간봉의 시작, `R(F, U)`는 `F ≤ time < U`인 1분 행(하한이
없으면 `U` 전의 모든 행), `C(F, U)`는 `R(F, U)`를 `boundary = U`로 재표본한 봉의 집합이다. decorator(`DeclaredGapFeed`)가 있으면
`C`에 같은 `open_time` 걸러내기가 더해진다.

- 정리 1(봉의 국소성). 봉 `b`가 `F ≤ b.open_time`이고 `b.close_time ≤ U`이면, `b ∈ C(F, U)`인 것과 `b`의 1분 행이 모두 저장되어
  있는 것은 같다. 근거: `b`의 행은 모두 `R(F, U)` 안에 있고(F3에 따라 겹침 없음), 재표본은 그 행만으로 판정한다(F17). `b`가
  온전하면 행이 있으므로 첫 봉은 `b`보다 늦지 않고, `b.close_time ≤ U`이므로 `b`는 마지막 판정 봉보다 늦지 않다.
- 정리 2(포함). Engine의 이력은 `C(F_E, U)`다. `F_E`는 `S − _warmup_span()`이거나 하한 없음이고 어느 쪽이든 `F_E ≤ S`다. 평가 봉
  `E = {c ∈ C(F_E, U) : c.open_time ≥ S, c.close_time ≤ U}`의 모든 `c`는 `S ≤ c.open_time`이므로 정리 1에 따라 runner의 목록
  `K = C(S, U)`에도 든다. 거꾸로 `K`의 봉은 모두 `close_time ≤ U`이고, `open_time < S`인 봉(`S`가 경계가 아닐 때의 `B(S)`)은 `S` 앞의
  1분 행이 `R(S, U)`에 없어 버려지므로 `K`에 없다. 그러므로 `K = E`이고, decorator가 있어도 두 쪽이 같은 걸러내기를 거치므로 같다.
- 정리 3(빈 목록). `K`가 비면 `E`도 비므로 Engine은 반드시 오류로 끝난다. 3.1절의 재조회는 그 오류를 지금과 같게 만들 뿐이다.
- 정리 4(시계 걸음). 시계 일정 `T`는 `K`의 모든 `open_time`과 `close_time`을 정렬한 것이다(`clock.py` 17~23행). `_move_clock`의
  목표는 `E[0].open_time, E[0].close_time, E[1].open_time, …, E[-1].close_time` 순이고 줄지 않는다(평가 봉은 `open_time`이 엄격히
  늘고 `close_time ≤ 다음 open_time`). 모든 목표가 `T`에 들고 `T[0] ≤ E[0].open_time`이므로, 첫 봉에서 `now()`가 목표를 넘지 않고,
  각 목표에서 `now() == target`으로 멈추며, 마지막 목표 `E[-1].close_time ∈ T`라서 `advance`가 일정 끝을 넘지 않는다.
- 하한이 일정을 자르는 경우. `T`에는 `S`보다 이른 시각이 없다. 단일 실행의 목표는 모두 `S` 이후이므로 잘린 시각을 찾지 않는다.
  Harness의 run 설정이 `build_harness`에 넘긴 설정보다 이른 `start`를 가지면 첫 목표가 `T[0]`보다 이르고 `_move_clock`이
  "Clock schedule does not contain the required candle instant"를 낸다. 지금도 `end`가 더 늦은 run 설정은 일정 끝을 넘어
  `StopIteration("simulation schedule is exhausted")`로 끝난다. 저장소의
  호출자는 모두 기간 안의 설정만 넘긴다(F18). 이 조건은 6.3절과 11절 O3에 적는다.

### 3.3 긴 범위를 나누는 규칙과 문장 하나의 잠금 상한

함수 `read_windows(lower, upper)`(신규, `data_feed.py` 모듈 함수)의 정의:

- `lower`와 `upper`를 UTC로 바꾼다. `lower ≥ upper`이면 빈 튜플이다.
- `d0`은 `lower`의 UTC 날짜의 자정이다. 자르는 시각은 `d0 + 7일 × k`(`k = 1, 2, …`)이고 `upper`보다 이른 것만 쓴다. 자르는 시각은
  `upper`보다 이를 때에만 계산하므로 `upper`가 `datetime.max` 근처여도 넘치지 않는다(5.1절).
- 읽기 구간은 `[lower, 첫 자르는 시각)`, 이어서 자르는 시각 사이, 마지막은 `[마지막 자르는 시각, upper)`다. 첫 구간과 마지막
  구간은 자르는 시각이나 `upper`에서 잘린다. 구간 수는 `ceil((upper − d0) / 7일)`이다. 구간이 하나뿐이면 그 구간은 `[lower, upper)`이고
  어느 끝도 자정일 필요가 없다.
- 성질 P1: 첫 구간은 `lower`에서 시작하고 마지막 구간은 `upper`에서 끝난다. P2: 각 구간의 끝은 다음 구간의 시작과 같다(빈틈도 겹침도
  없다). 구간 사이의 경계(앞 구간의 끝이자 다음 구간의 시작)는 모두 UTC 자정이다. P3: 구간 `k`는 `[d0 + 7k일, d0 + 7(k+1)일)` 안에
  있어 UTC 날짜 7개 이하에 닿는다. P4: 구간은 시간 순이다.
- P3이 chunk 수로 바뀌려면 chunk 경계가 모두 UTC 자정이어야 한다(기하 전제 G). 그러면 chunk 하나는 UTC 날짜 하나 이상을 통째로
  덮으므로 UTC 날짜 7개에 닿는 구간은 chunk 7개 이하에 닿는다. 길이가 1일이어도 경계가 UTC 자정이 아니면(예: 07:00에서 자르는 1일 chunk)
  자정에서 시작하는 7일 구간은 chunk 8개에 닿는다. G는 지금 이 DB에서 성립한다(F2, F23: 어긋난 chunk 0개, `by_range('time', INTERVAL
  '1 day')`). 코드는 G를 읽지 않는다(11절 O2).

합친 행이 한 번에 읽은 행과 같은 근거: 각 구간의 문장은 `time >= 시작 AND time < 끝 ORDER BY time`이다. P1과 P2에 따라 구간들의
합집합은 `[lower, upper)`이고 서로 겹치지 않는다. F3에 따라 한 종목 안에서 `time`이 겹치지 않으므로, 구간 `k`의 모든 행은 구간
`k+1`의 모든 행보다 이르다. 그러므로 **읽는 동안 저장된 행이 바뀌지 않으면(전제 D, 3.9절)** 구간 순서대로 이어 붙인 행은
`[lower, upper)`를 한 문장으로 `ORDER BY time` 한 행과 내용과 순서가 같다. 지금 코드의 한 문장은 범위 전체를 한 스냅숏으로 읽었고,
나누면 구간마다 스냅숏이 다르다. 이 차이는 D가 깨질 때에만 결과에 나타난다. 그때의 동작은 3.9절에 정한다.

문장 하나의 잠금 수. 세 값을 따로 적는다. 앞의 둘은 이 표의 지금 구성(전제 G, 모든 chunk 압축, 인덱스 셋, custom plan의 chunk 제외,
F2, F3, F6, F23)에서만 성립하고, 셋째는 표본 관측이다.

```text
(1) chunk 수의 상한       c ≤ 7                    read_windows의 P3과 전제 G로 보장된다
(2) 머무는 잠금           8 × c + 5 ≤ 61           8과 5는 이 구성에서 잰 관계다(F6, 7.1절의 열 경우가 식과 정확히 맞았다)
(3) 표본 최댓값           63                       일시적인 catalog 잠금(F21) 때문에 61을 넘은 관측값. 쉬지 않는 표본에서 잰 값이라
                                                   놓친 순간이 있을 수 있고, 보장이 아니다
인수 기준                 표본이 붙은 1분봉 문장이 1개 이상이고 그 표본 최댓값 ≤ 64 (= max_locks_per_transaction),
                          그리고 측정 직전과 직후의 data_state가 G와 이 구성을 보인다(8.4절)
```

(2)의 `8`은 압축된 chunk 하나가 여는 관계 수다(chunk 표, 그 인덱스 셋, 압축 chunk 표와 그 인덱스, TOAST 표와 그 인덱스, F6). 압축되지
않은 chunk(최근 7일, collector가 다시 쓰기 시작하면 생긴다)와 인덱스를 더한 표는 재지 않았다. 계획이 chunk를 계획 단계에서 거르지
못하면(generic plan, 3.4절) `c`는 그 표의 chunk 전체가 된다. 61개 가운데 17개는 fast-path(관계 잠금 16칸과 가상 트랜잭션 ID)라 공유
잠금 테이블에 들어가지 않는다. 원형 실행에서 표본으로 잰 공유 테이블 몫의 최댓값은 44다(7.3절의 `max_worker_shared`. 어느 문장에도
붙이지 않은 표본까지 넣은, 그 backend의 전체 표본 최댓값이다).

7일을 고른 근거(7.2절의 표): 전제 G 아래 `8D + 5 + 2 ≤ max_locks_per_transaction = 64`를 만족하는 가장 큰 정수 `D`가 7이다(`+ 2`는 F21의
관측). 저장된 전체 1,982일을 읽는 시간은 `D = 7`에서 7.2초, `D = 14`, 30, 60에서 7.2~7.4초로 차이가 없고, `D = 1`에서만 12.5초로 늘었다.
행 수가 시간을 정하고 문장 수는 거의 영향이 없다. 공유 잠금 테이블 전체의 여유는 이 설계가 정하지 못한다(3.8절).

### 3.4 prepared statement를 끈다

`runner._connection`은 `read_only=True`인 연결의 `prepare_threshold`를 `None`으로 둔다. `runner`가 읽기 전용으로 여는 연결은
`crypto_data`와 `signal_db` 둘이다(`run_backtest` 118~119행, `build_harness` 151~152행). 그러면 psycopg가 두 연결의 어느 문장도 서버에
준비하지 않는다(`PrepareManager.get`이 `Prepare.NO`를 돌려준다, F9). 문장은 매개변수가 있느냐에 따라 두 길로 나간다(`psycopg/_cursor_base.py`
`_execute_send` 448~459행).

- 매개변수가 있는 문장(1분봉 구간 조회, 펀딩, mark price)은 확장 질의 프로토콜의 이름 없는 문장으로 나간다. 이름 없는 문장은 실행마다
  새로 만들어지므로 PostgreSQL은 그 실행의 매개변수 값으로 custom plan을 만들어 chunk를 계획 단계에서 거르고, generic plan과 견주는 단계에
  이르지 않는다. 그래서 F9의 11,941개 문장과 조회마다 571개를 잡는 펀딩 조회가 생기지 않는다(F9: 14번 모두 11개).
- 매개변수가 없는 chunk 목록 조회(`_EARLIEST_CHUNK_SQL`, 매개변수 `()`)는 psycopg가 simple query 프로토콜로 보낸다. 매개변수가 없으므로
  custom plan과 generic plan의 구별이 없고, 이 문장은 hypertable의 chunk를 읽지 않는다(잠금 32개, F5).
- `signal_db` 연결의 문장(전략과 자금 관리 등록을 읽는 `_manager`의 조회)도 준비되지 않는다. 같은 문장과 같은 매개변수의 결과는 준비
  여부와 상관없이 같다. 이 연결의 잠금은 재지 않았다(3.8절).

이것은 psycopg 연결 객체의 속성이고 서버 설정(`postgresql.conf`, `ALTER SYSTEM`, 세션 GUC)은 건드리지 않는다. 쓰기 연결(`backtest_db`)은
그대로 둔다.

`plan_cache_mode = force_custom_plan`을 연결 옵션으로 주는 방법도 같은 효과를 내지만 세션 GUC를 바꾸므로 고르지 않는다. 문장마다
`prepare=False`를 넘기는 방법은 `ReadConnection.execute(query, params)` Protocol(`data_feed.py` 86~94행)과 모든 시험 stub을
바꿔야 하므로 고르지 않는다.

이 변경은 성공하는 문장의 결과를 바꾸지 않는다. 같은 문장, 같은 매개변수, `ORDER BY time`(펀딩은 `ORDER BY time LIMIT 1`, 기본 키
`(time, symbol, exchange)`가 순서를 하나로 정한다)이므로 돌려받는 행과 순서가 같다. 7.3절의 해시 비교가 `crypto_data` 쪽을 포함한다(원형은
`crypto_data` 연결에만 이 설정을 두고 돌았다, `<S>/run_measure.py`의 `--no-prepare`). `signal_db` 연결은 원형에서 기본값 5였으므로 그
연결의 준비 끄기는 7.3절 비교에 들지 않는다. 그 연결에는 같은 문장과 같은 매개변수라는 근거만 있고, 8.4절 2의 브랜치 실행(브랜치의
`runner._connection`으로 두 연결을 연다)이 처음으로 덮는다. 바뀌는 것은 지금 generic plan 때문에 잠금이 넘쳐 실패할 수 있던 문장이 성공하게 되는 것이고, 이것이 의도한 차이다.

### 3.5 하한이 없는 조회의 시작점

하한이 없으면 feed는 먼저 `_EARLIEST_CHUNK_SQL`(신규)로 `timescaledb_information.chunks`에서 `public.ohlcv_futures`의
`min(range_start)`를 읽고, 그 시각부터 `upper`까지를 3.3절의 규칙으로 나누어 읽는다.

- 같은 행인 근거: hypertable의 모든 행은 자기 `time`을 범위에 품은 chunk에 저장되므로 `min(range_start)`보다 이른 행은 없다. 그러므로
  `time < upper`인 행 전체는 `min(range_start) ≤ time < upper`인 행과 같다. F4가 이 DB에서 그것을 확인한다. 이 근거는 chunk 목록 조회와
  첫 구간 조회 사이에 chunk가 생기거나 지워지지 않는다는 것(전제 D)을 쓴다. 그 사이에 더 이른 chunk가 생기면(backfill) 그 chunk의 행은
  읽히지 않고, 첫 chunk가 지워지면(보존 정책) 첫 구간이 그만큼 비어 돌아온다(3.9절).
- chunk가 없으면 `NULL`이 오고 feed는 행이 없는 것으로 다룬다. `_CANDLES_SQL`이 행을 돌려주지 않는 것과 같다.
- 이 조회는 hypertable 전체의 첫 chunk를 준다. 그 종목이 나중에 상장되었으면 그 사이의 구간은 행 없이 끝난다. 7일 구간 하나가 chunk
  7개에 닿으므로 잠금 상한은 같다.
- 버린 안: 종목의 첫 행을 `min(time)`이나 `ORDER BY time LIMIT 1`로 찾으면 그 문장이 모든 chunk를 잠근다. 고정된 날짜를 시작점으로
  두면 그 날 이전에 행이 채워질 때 조용히 행을 빠뜨린다.
- 하한 없는 조회는 `_CANDLES_SQL` 대신 `_CANDLES_SINCE_SQL`을 구간마다 낸다. `_CANDLES_SQL`은 더 쓰이지 않으므로 지운다.

### 3.6 캐시, `dropped_bucket_count`, 경고 로그

| 대상 | 바뀌는가 | 근거 |
|---|---|---|
| `_source_cache`(`data_feed.py` 141~144행) | 키 `(symbol, boundary, floor)`와 뜻이 같다. 값은 구간별 행을 이어 붙인 튜플이고 전제 D 아래에서 내용과 순서가 한 번에 읽은 것과 같다(3.3절). 구간 문장 하나라도 예외를 내면 값을 넣지 않는다(4.7절, N12). | 키를 만드는 187행과 저장하는 198행은 그대로다. 조회 부분만 바뀐다. |
| `_candle_cache`(147행) | 바뀌지 않는다. | 재표본 입력이 같다. |
| `limit_history`(149~162행) | 바뀌지 않는다. | 하한이 바뀔 때 두 캐시를 비우는 규칙이 그대로다. runner가 `limit_history(config.start)`와 `limit_history(None)`을 부르므로 Engine이 feed를 받을 때 캐시는 비어 있거나(보통) 하한 없는 runner 재조회의 값만 있다(하한 조회가 빈 경우). 어느 쪽이든 Engine의 `limit_history(start − span)`이 다시 비운다. |
| Engine이 내는 조회의 `dropped_bucket_count`와 경고 | 바뀌지 않는다. | 재표본 입력 행이 같으므로 버리는 봉의 수와 경고 문구(`"discarded %d incomplete OHLCV bucket(s) for %s %s through %s"`, 215~221행)가 같다. 측정에서 세 쌍 모두 같았다(7.3절: 1과 1, 0과 0, 0과 0). |
| runner의 시계 조회가 더하는 `dropped_bucket_count`와 경고 | 바뀐다. | 지금은 저장된 처음부터 `U`까지의 결측 봉을 세고 경고하고, 바뀐 뒤에는 `[config.start, U)` 안의 결측 봉만 센다. `config.start`가 봉 경계가 아니면 그 시각이 든 봉 `B(S)`가 잘린다. `[S, B(S) + 봉 길이)`에 돌려받은 행이 있으면 1이 더해지고 경고 한 줄이 남으며, 없으면 더해지지 않는다(3.1절, 많아야 1). 이 값은 기록되지 않으므로(F16) Evidence와 catalog에는 영향이 없다. 하한 조회가 비어 재조회하는 경우에는 두 조회의 수가 더해진다. |

### 3.7 `SOURCE_DATA_SNAPSHOT`과 Evidence 해시가 바뀌지 않는 근거와 보이는 방법

이 절의 "같다"는 모두 전제 D(3.9절) 아래에서의 주장이다. D가 깨지면 main도 실행 시각에 따라 다른 해시를 낸다.

- 1분봉 스냅숏의 `range_start`는 기록하는 시간봉(전략 시간봉과 지표의 시간봉) 각각의 `self._series_preloads` 첫 봉 `open_time` 가운데
  가장 이른 것이다(`Engine._record_source_snapshots` 2502~2509행). 전략 시간봉 스냅숏은 그 시간봉 preload의 첫 봉을 쓴다(2531~2533행).
  이 목록들은 Engine의 조회 결과이고, Engine의 하한 규칙은 바뀌지 않으며, 조회 결과는 3.3절과 3.5절에 따라 같다.
- `row_count`와 `content_hash`는 Engine의 캔들 목록(`_record_ohlcv_snapshot` 2697~2709, 2739, 2741행)에서 온다. 같은 이유로 같다.
- 원본 대조(`_validate_minute_origin` 2795행의 `observed != expected`)와 `_origin_facts`의 타임스탬프 해시(2765~2767행)는
  `source_candles`의 결과로 만든다. 나누어 읽어도 같은 튜플이다.
- 시계 일정은 Evidence에 들지 않는다(F11). runner의 조회는 시계에만 쓰인다.
- 보이는 방법: main 코드의 사본과 바뀐 브랜치를 같은 설정으로 잇달아 돌려 Evidence 해시를 견준다(8.4절 2). Evidence 해시는
  `FINDING_CLAIM`을 뺀 모든 Evidence 표를 덮으므로(`adapters/evidence_schema.py`의 `HASH_TABLES`, `HASH_EXCLUDED_TABLES =
  {"FINDING_CLAIM"}`, `BacktestEvidenceSink.normalized_bytes`) `SOURCE_DATA_SNAPSHOT`의 행도 `run_id`를 뺀 모든 열이 해시에 든다
  (`HASH_GLOBAL_EXCLUDED_COLUMNS`, `evidence_schema.py` 78행). 그 행은 실행이 쓴 1분봉, 전략 시간봉, 펀딩의 `row_count`와 `content_hash`
  등이다(`_record_ohlcv_snapshot`, `_record_funding_snapshot` 2630~2678행). 그러므로 두 해시가 같으면 두 실행이 같은 입력을 기록하고 같은
  결과를 냈다는 뜻이고, 그 사이 DB가 그대로였다는 주장은 따로 필요 없다. 기록되지 않는 입력(예: `turtle` 일봉 가운데 1분 스냅숏 범위보다
  이른 봉)이 달랐다면 그런데도 결과가 같았다는 뜻이므로 "결과가 같다"는 결론은 그대로다. 해시가 다르면 브랜치 뒤에 main을 한 번 더 돌려
  브랜치가 그때의 main과 같은지를 본다(8.4절 2). 이 재실행은 원인을 가르지 않는다: 두 main 실행의 내보낸 스냅숏 필드가 다르면 어느 행의
  어느 필드가 다른지 적을 수 있을 뿐 입력이 언제 바뀌었는지 정하지 못하고, 내보낸 스냅숏 필드가 모두 같은데 해시가 다르면 원인은 정해지지
  않은 채로 남는다. 이 설계는 원형으로 네 쌍을 미리 견주었고 모두 같았다.
- 내보낸 스냅숏 필드(이 문서에서 쓰는 이름): 측정 보고서가 담는 `SOURCE_DATA_SNAPSHOT`의 일부 열이다. `<S>/run_measure.py`의
  `snapshots()`(314~323행)는 `snapshot_id`, `source_kind`, `symbol`, `timeframe`, `range_start`, `range_end`, `row_count`, `content_hash`
  여덟 열만 내보내고, `source_ref`, `exchange`, `resampled_from`, `gap_count`, `fallback_used`, `fallback_count`, `note`는 내보내지 않는다
  (`evidence_schema.py` 226~254행의 표 정의). 해시는 내보내지 않는 열도 덮는다. 그러므로 같은 입력의 근거는 언제나 Evidence 해시이고,
  내보낸 스냅숏 필드는 해시가 다를 때 관찰한 차이를 적는 데에만 쓴다. 내보낸 필드가 모두 같아도 내보내지 않은 열이 다를 수 있다.

### 3.8 공유 잠금 테이블과 동시 실행(보장이 아니라 계산 예시)

PostgreSQL의 공유 잠금 테이블은 서버 하나에 하나이고 모든 데이터베이스와 클라이언트가 나누어 쓴다. 크기는
`max_locks_per_transaction × (MaxBackends + max_prepared_transactions)`개를 기준으로 잡히고,
`MaxBackends = max_connections + autovacuum_max_workers + 1 + max_worker_processes + max_wal_senders`다. F1의 설정으로 셈한 값은
`64 × (100 + 3 + 1 + 8 + 10 + 0) = 7,808`이고, 조정자가 준 보수적인 값은 `64 × 100 = 6,400`이다. 실제 실패는 한 backend의 잠금
12,661개(F12)와 12,683개(이슈 본문)에서 났다. 공유 메모리의 여유분까지 쓰기 때문이다.

이 설계가 코드로 정하는 것, 전제 아래에서 잰 것, 정하지 못하는 것을 나누어 적는다. 잰 값은 보장이 아니다.

| 구분 | 내용 |
|---|---|
| 코드로 정한다 | 실행 하나가 `crypto_data` 연결로 내는 문장은 한 번에 하나이고, 문장이 끝나면 그 잠금이 모두 풀린다(연결 하나, 차례로, autocommit, F8). 1분봉 문장 하나는 UTC 날짜 7개 이하를 읽는다(3.3절 P3). 읽기 전용 연결 둘(`crypto_data`, `signal_db`)은 문장을 서버에 준비하지 않는다(`prepare_threshold=None`, 3.4절). 그래서 `crypto_data`의 매개변수 있는 문장(1분봉, 펀딩, mark price)은 이름 없는 문장으로 그 실행의 값에 맞춘 custom plan을 받고, 매개변수 없는 chunk 목록 조회는 simple query로 나가 custom과 generic의 구별이 없다. |
| 전제 G와 3.3절의 구성 아래에서 잰 관계 | G가 성립하면 1분봉 문장 하나는 chunk 7개 이하에 닿는다. 그때 머무는 잠금 `8c + 5 ≤ 61`은 이 구성(모든 chunk 압축, 인덱스 셋)에서 열 경우로 잰 관계다(F6). chunk 목록 조회는 32, 펀딩 조회는 custom plan에서 11~14로 쟀다(F5, F9). |
| 전제 G와 구성 아래, 저장 상태가 그대로인 동안(전제 D) 잰 표본 | 1분봉 문장 하나의 표본 최댓값 63(F21, 쉬지 않는 표본), 원형 실행의 공유 테이블 몫 표본 최댓값 44(7.3절). 표본은 다른 연결에서 띄엄띄엄 센 값이라 순간 최댓값을 놓쳤을 수 있다. `<S>/run_measure.py`의 값은 두 종류다. 문장별 최댓값은 표본을 세기 전과 뒤에 같은 문장이 실행 중이던 표본만 그 문장에 붙인 값이고, 표본이 하나도 붙지 않은 문장은 최댓값이 없다(3회차에 고친 집계, 8.4절). 전체 최댓값(`locks.max_worker`, `max_worker_shared`)은 어느 문장에도 붙지 않은 표본까지 모두 넣은 그 backend의 값이다. |
| 정하지 못한다 | 백테스트의 `crypto_data` 연결이 어느 순간에도 64개를 넘지 않는다는 것(위의 값은 잰 관계와 표본이고, 압축되지 않은 chunk나 다른 chunk 경계에서는 재지 않았다). 같은 실행의 `signal_db`와 `backtest_db` 연결의 잠금(재지 않았다. `signal_db`의 준비를 끄는 변경도 그 잠금을 재지 않았다). 다른 클라이언트(collector, TimescaleDB 압축과 보존 작업, 다른 worker, 사람이 연 세션, signal-service)의 잠금. 공유 테이블의 실제 여유. 그러므로 몇 개의 실행이 함께 돌 수 있는지는 이 설계가 보장하지 않는다. |

용량 산술은 위의 측정과 따로 읽는다. 공유 잠금 테이블의 기준 크기는 설정에서 셈한 7,808이고 조정자가 쓰는 보수적인 값은 6,400이다.
이 크기를 동시 실행 수로 바꾸려면 연결마다 한 순간에 잡는 잠금 수의 상한이 있어야 한다. 예를 들어 모든 연결이 언제나 64개 이하를
잡는다면 연결 수 한도 100 안의 어떤 조합도 `64 × 100 = 6,400`을 넘지 못한다. 이 설계는 그런 상한을 어느 연결에 대해서도 보장하지 않는다.
백테스트의 `crypto_data` 연결에 대해 이 설계가 가진 것은 전제 G와 D 아래에서 잰 표본 최댓값 63이다. 나머지 연결 가운데 이 설계가
바꾸는 것은 같은 실행의 `signal_db` 연결이 문장을 서버에 준비하지 않게 하는 것 하나이고(3.4절), 그 연결의 잠금은 재지 않았다.
`backtest_db` 연결과 다른 클라이언트의 연결은 바꾸지 않는다. 이 설계가 없애는 것은 문장 하나가 저장 일수나 실행 기간에 비례해 잠금을
잡는 경우다. 지금 코드는 실행 하나의 runner 조회가 저장 일수의 약 8배를 잡고(1,982일에서 12,661), 하한 있는 3년 실행도 Engine 조회에서
9,757개를 잡는다(7.3절). 이런 문장 하나만으로 공유 테이블이 찰 수 있었다. 바뀐 뒤 백테스트의 1분봉 문장 하나가 닿는 chunk 수는 실행 기간과 저장 기간에 상관없이 G 아래에서 7개 이하다.

web-api는 실행을 하나씩 돌린다(F19). 여럿이 겹치는 것은 web-api 밖의 실행(스크립트, 다른 worker, 시험)이 함께 돌 때다.

### 3.9 전제 D: 실행 하나가 읽는 동안 저장된 행이 바뀌지 않는다

전제 D: runner의 시계 조회가 시작될 때부터 Engine의 마지막 원본 대조 조회가 끝날 때까지, 그 실행이 읽는 종목의 `ohlcv_futures` 1분 행은
더해지거나 고쳐지거나 지워지지 않고, `ohlcv_futures`의 chunk는 생기거나 지워지지 않는다.

D를 깰 수 있는 것은 저장소 안에 셋이 있다(F23). collector의 `upsert_batch`는 이미 있는 분의 값을 고쳐 쓰고 새 분을 더한다. backfill은
더 이른 행을 더할 수 있다. 보존 정책(job 1007)은 하루에 한 번 가장 오래된 chunk를 지우고, 이 DB에서는 2026-12-23 00:00 UTC 뒤의 첫 실행부터
지우기 시작한다. 압축 정책은 저장 방식만 바꾸고 값은 바꾸지 않으므로 D를 깨지 않지만, 압축되지 않은 chunk가 생기면 3.3절의 구성 전제가
바뀐다.

지금 코드도 D를 가정한다. runner, Engine, 원본 대조의 조회는 autocommit 연결에서 서로 다른 문장이라 이미 서로 다른 스냅숏을 본다(F8,
`runner.py` 56~60행의 주석 "Historical candles are immutable"). 이 설계가 더하는 것은 한 조회 안의 구간들이 서로 다른 스냅숏이라는 점이다.

D가 깨질 때의 동작(정의하고 기록하되 일반적으로는 감지하지 않는다):

| 깨지는 방식 | 바뀐 뒤의 동작 | 감지 |
|---|---|---|
| 한 조회의 구간 사이에 어떤 분의 값이 고쳐진다 | 이미 읽은 구간은 옛 값, 뒤 구간은 새 값으로 이어 붙는다. 그런 상태는 한 순간에도 존재하지 않았을 수 있다. | 그 분이 원본 대조 범위(`[range_start, config.end)`) 안이고 Engine이 옛 값을 읽은 뒤 원본 대조가 새 값을 읽으면 기존 검사가 "1m OHLCV Evidence diverges from independent origin query"(`engine.py` 2796행)로 실행을 멈춘다. 그 밖의 경우는 감지하지 않는다. |
| 구간 사이에 분이 더해지거나 지워진다 | 위와 같다. 결측 봉의 수와 평가 봉이 바뀔 수 있다. | 위와 같다. runner 조회와 Engine 조회 사이에 생긴 차이로 평가 봉 시각이 일정에 없으면, 그 시각이 일정의 마지막 시각 안쪽일 때 `_move_clock`이 "Clock schedule does not contain the required candle instant"(`ValueError`)를 내고, 마지막 시각보다 늦을 때는 그 전에 `BacktestClock.advance`가 `StopIteration("simulation schedule is exhausted")`를 낸다(`clock.py` 42~46행, `engine.py` `_move_clock` 3104~3108행). |
| chunk 목록 조회 뒤에 더 이른 chunk가 생긴다(backfill) | 하한 없는 조회가 그 chunk의 행을 읽지 않는다. | 감지하지 않는다. |
| chunk 목록 조회 뒤에 가장 오래된 chunk가 지워진다(보존 정책) | 첫 구간이 그 날만큼 비어 돌아온다. 그 결과는 지운 뒤의 상태와 같다. 한 번에 7일보다 많이 지우면 구간 사이에 지워져 옛 행과 빈 날이 섞일 수 있다. | 감지하지 않는다. |

감지 장치를 더하지 않는 근거: (1) 한 스냅숏으로 여러 문장을 읽으려면 `REPEATABLE READ` 트랜잭션 하나로 읽어야 하는데, 그러면 각 문장의
chunk 잠금이 트랜잭션이 끝날 때까지 쌓여(F6의 문장 뒤 `6c + 5`) 이 이슈가 없애려는 실패가 돌아온다. 일관된 스냅숏과 문장별 잠금 해제는
함께 가질 수 없다. (2) 하한 없는 조회 뒤 chunk 목록을 한 번 더 읽어 견주는 검사는 chunk가 생기거나 지워지는 경우만 잡고 값 수정은 잡지
못하며, 문장 하나와 새 실패 하나를 더한다. (3) D가 깨진 실행은 main에서도 실행 시각에 따라 결과가 달라진다. 그러므로 이 설계는 D를 실행의
전제로 적고, 결과가 main과 같다는 주장(3.3절, 3.7절, 7.3절, 10절)을 D 아래의 주장으로 한정한다. 측정은 D를 따로 증명하지 않는다.
main과 브랜치의 Evidence 해시가 같으면 그 해시가 덮는 `SOURCE_DATA_SNAPSHOT`(`run_id`를 뺀 모든 열)이 두 실행의 기록된 입력이
같았음을 보이고(3.7절), 다르면 브랜치 뒤에 main을 한 번 더 돌려 브랜치가 그때의 main과 같은지를 본다(8.4절 2). 그 재실행은 입력이 언제
바뀌었는지 정하지 못하고, 관찰한 내보낸 스냅숏 필드의 차이만 적는다(3.7절). `<S>/r1/data_state.py`의 요약(chunk 수와 범위, 기하, 통계 계수)은 D의 증거가
아니다. `funding_rates`를 보지 않고, 계수는 내용의 지문이 아니다(14절 B3). 실행 중의 감지는 11절 O8에 남긴다.

## 4. 다이어그램

표시: `<<기존>>`과 `[기존]`은 바뀌지 않는 것, `<<변경>>`과 `[변경]`은 이 이슈에서 바뀌는 것, `<<신규>>`와 `[신규]`는 새로
생기는 것, `[삭제]`는 지우는 것이다.

| 다이어그램 이름 | 실제 위치 |
|---|---|
| `Runner` | `services/backtest-service/backtest_service/runner.py`(모듈 함수 `_connection`, `_manager`, `_engine`, `run_backtest`, `build_harness`, 신규 `_clock_history`) |
| `DataFeedModule` | `services/backtest-service/backtest_service/adapters/data_feed.py`의 모듈 상수와 신규 함수 `read_windows` |
| `BacktestDataFeed` | `data_feed.py` `BacktestDataFeed` |
| `BoundedHistory` | `data_feed.py` 신규 Protocol `BoundedHistory` |
| `EngineBoundedHistory` | `engine.py` `_BoundedHistory`(209~212행) |
| `ReadConnection` | `data_feed.py` `ReadConnection`(86~94행) |
| `DataFeed` | `services/core-lib/core_lib/ports/data_feed.py` `DataFeed` |
| `Clock` | `services/core-lib/core_lib/ports/clock.py` `Clock`(Engine 생성자의 `clock: Clock`, `engine.py` 337행) |
| `BacktestClock` | `services/backtest-service/backtest_service/adapters/clock.py` `BacktestClock` |
| `Engine` | `services/backtest-service/backtest_service/engine/engine.py` `Engine` |
| `Harness` | `services/backtest-service/backtest_service/harness/harness.py` `Harness` |
| `DeclaredGapFeed` | `services/backtest-service/tests/conftest.py` `DeclaredGapFeed`(85~139행) |
| `SyntheticFeed` | `services/backtest-service/backtest_service/diagnostics/synthetic_dry_run.py` `SyntheticFeed`(175~216행) |
| `Resampler` | `services/core-lib/core_lib/candles.py` `resample_confirmed_ohlcv` |

### 4.1 클래스 다이어그램

```mermaid
classDiagram
    direction TB
    class DataFeed {
        <<기존>>
        +candles(symbol, tf, up_to) list~Candle~
        +funding(symbol, at) Decimal
        +mark_price(symbol, at) Decimal
    }
    class BoundedHistory {
        <<신규>>
        +limit_history(floor) None
    }
    class EngineBoundedHistory {
        <<기존>>
        +limit_history(floor) None
    }
    class ReadConnection {
        <<기존>>
        +execute(query, params) QueryResult
    }
    class DataFeedModule {
        <<변경>>
        +_READ_WINDOW_DAYS int = 7
        +_EARLIEST_CHUNK_SQL str
        +_CANDLES_SINCE_SQL str
        +_SOURCE_CANDLES_SQL str
        +read_windows(lower, upper) tuple
    }
    class BacktestDataFeed {
        <<변경>>
        -ReadConnection _connection
        -str _exchange
        -Optional~datetime~ _history_floor
        -dict _source_cache
        -dict _candle_cache
        -int _dropped_bucket_count
        +int dropped_bucket_count
        +limit_history(floor) None
        +candles(symbol, tf, up_to) list~Candle~
        +source_candles(symbol, range_start, range_end) tuple~Candle~
        +funding(symbol, at) Decimal
        +mark_price(symbol, at) Decimal
        -_read_minutes(sql, symbol, lower, upper) tuple
        -_earliest_stored() Optional~datetime~
    }
    class Runner {
        <<변경>>
        +_connection(env, database, *, read_only) Connection
        +_clock_history(feed, config) list~Candle~
        +_engine(config, prereg, *, evidence, crypto_connection, signal_connection, catalog, manager_factory, feed_decorator=None) Engine
        +run_backtest(config, prereg, *, evidence_root, env, manager_factory=None, feed_decorator=None) RunResult
        +build_harness(config, prereg, *, evidence_root, env, seed=0, manager_factory=None) Iterator~Harness~
    }
    class Clock {
        <<기존>>
        +now() datetime
        +advance() None
    }
    class BacktestClock {
        <<기존>>
        +from_candles(candles) BacktestClock
        +now() datetime
        +advance() None
    }
    class Engine {
        <<기존>>
        +run(config) RunResult
        +step_open(candle) None
        +step_close(candle) None
        -_load_histories(config, required_warmups) tuple
        -_read_histories(config, required_warmups) tuple
        -_warmup_span() timedelta
        -_prepare_money_management_sources() None
        -_prepare_funding_sources() None
        -_validate_minute_origin(minute_candles, range_start, *, symbol) tuple
        -_origin_facts(symbol, range_start, range_end) tuple
        -_move_clock(target) None
    }
    class Harness {
        <<기존>>
        +sweep(configs) list~RunResult~
        +is_oos(config, split) dict
        +walk_forward(config, folds) dict
    }
    class DeclaredGapFeed {
        <<기존>>
        +candles(symbol, tf, up_to) list~Candle~
        +source_candles(symbol, range_start, range_end) tuple~Candle~
        +limit_history(floor) None
    }
    class SyntheticFeed {
        <<기존>>
        +candles(symbol, tf, up_to) list~Candle~
        +source_candles(symbol, range_start, range_end) tuple~Candle~
    }
    class Resampler {
        <<기존>>
        +resample_confirmed_ohlcv(rows, *, symbol, exchange, timeframe, boundary) ResampledCandles
    }
    BacktestDataFeed --|> DataFeed
    BacktestDataFeed ..|> BoundedHistory
    BacktestDataFeed ..|> EngineBoundedHistory
    DeclaredGapFeed --|> DataFeed
    DeclaredGapFeed ..|> BoundedHistory
    SyntheticFeed --|> DataFeed
    BacktestDataFeed --> ReadConnection : execute 구간마다
    BacktestDataFeed ..> DataFeedModule : read_windows, SQL 상수
    BacktestDataFeed ..> Resampler : 이어 붙인 행
    Runner ..> BacktestDataFeed : 생성
    Runner ..> BoundedHistory : isinstance 검사
    Runner ..> BacktestClock : from_candles
    Runner ..> Engine : 생성
    Runner ..> Harness : engine_factory
    BacktestClock --|> Clock
    Engine --> DataFeed : feed
    Engine ..> EngineBoundedHistory : isinstance 검사
    Engine --> Clock : clock
    DeclaredGapFeed --> DataFeed : inner
```

요소별 표시

| 요소 | 표시 | 내용 |
|---|---|---|
| `DataFeedModule._READ_WINDOW_DAYS` | 신규 | 7 |
| `DataFeedModule._EARLIEST_CHUNK_SQL` | 신규 | 3.5절, 5.1절의 SQL |
| `DataFeedModule._CANDLES_SQL` | 삭제 | 하한 없는 문장은 더 내지 않는다 |
| `DataFeedModule._CANDLES_SINCE_SQL`, `_SOURCE_CANDLES_SQL` | 기존 | 글자 그대로 |
| `DataFeedModule.read_windows` | 신규 | 3.3절 |
| `BoundedHistory` | 신규 | `@runtime_checkable` Protocol, `EngineBoundedHistory`와 같은 메서드 하나. Engine은 자기 것을 그대로 쓴다. |
| `BacktestDataFeed.candles` | 변경 | 캐시가 비었을 때 읽는 방법만 바뀐다 |
| `BacktestDataFeed.source_candles` | 변경 | 읽는 방법만 바뀐다 |
| `BacktestDataFeed._read_minutes`, `_earliest_stored` | 신규 | 5.1절 |
| `BacktestDataFeed.dropped_bucket_count` | 기존 | `@property`(`data_feed.py` 164~167행). 메서드가 아니다. |
| `BacktestDataFeed`의 나머지 | 기존 | |
| `Clock`, `BacktestClock` | 기존 | Engine은 `Clock` port를 받고(`engine.py` 337행), runner는 `BacktestClock.from_candles`로 만든 객체를 넘긴다. |
| `Runner._connection` | 변경 | 읽기 전용이면 `prepare_threshold = None`, autocommit 주석이 전제 D를 말하게 고친다(5.2절) |
| `Runner._engine` | 변경 | 88행이 `_clock_history(feed, config)`로 바뀐다. `feed_decorator`는 지금처럼 기본값 `None`인 선택 인자다(83행). |
| `Runner._clock_history` | 신규 | 3.1절 |
| `Runner.run_backtest`, `build_harness`, `_manager` | 기존 | |

### 4.2 sequence diagram: 실행을 조립하고 시계를 만든다

```mermaid
sequenceDiagram
    autonumber
    participant JB as web_api.jobs._run_job [기존]
    participant RB as runner.run_backtest [기존]
    participant CN as runner._connection [변경]
    participant EG as runner._engine [변경]
    participant CH as runner._clock_history [신규]
    participant FD as BacktestDataFeed [변경]
    participant RW as data_feed.read_windows [신규]
    participant PG as crypto_data PostgreSQL
    participant CK as BacktestClock [기존]
    JB->>RB: run_backtest(config, prereg, evidence_root, env)
    RB->>CN: _connection(env, crypto_data, read_only=True)
    CN-->>RB: 연결(autocommit=True, prepare_threshold=None)
    RB->>CN: _connection(env, signal_db, read_only=True)
    CN-->>RB: 연결(autocommit=True, prepare_threshold=None) [변경: 준비 끄기가 이 연결에도 걸린다]
    RB->>CN: _connection(env, backtest_db, read_only=False)
    CN-->>RB: 연결(autocommit=False, prepare_threshold 기본값 5) [기존]
    RB->>EG: _engine(config, prereg, ..., feed_decorator)
    EG->>FD: BacktestDataFeed(crypto_connection, exchange)
    opt feed_decorator가 있다(시험만)
        EG->>EG: feed = feed_decorator(feed)
    end
    EG->>CH: _clock_history(feed, config)
    alt feed가 BoundedHistory다(BacktestDataFeed, DeclaredGapFeed)
        CH->>FD: limit_history(config.start)
        CH->>FD: candles(symbol, timeframe, end)
        FD->>RW: read_windows(config.start, end)
        loop 읽기 구간마다(UTC 날짜 7개 이하)
            FD->>PG: _CANDLES_SINCE_SQL(symbol, exchange, 시작, 끝)
            PG-->>FD: 행. 문장이 끝나면 autocommit이 잠금을 모두 푼다
        end
        alt psycopg.Error(예: out of shared memory)
            FD-->>CH: 예외
            CH->>FD: limit_history(None) (finally)
            CH-->>RB: 예외가 _engine과 run_backtest를 지난다
            RB-->>JB: 예외. evidence.close 뒤 작업은 FAILED
        else 행을 모두 읽었다
            FD-->>CH: 재표본한 봉 목록 K
            CH->>FD: limit_history(None) (finally)
        end
        opt K가 비었다
            CH->>FD: candles(symbol, timeframe, end) (하한 없음)
            FD->>PG: _EARLIEST_CHUNK_SQL
            PG-->>FD: min(range_start) 또는 NULL
            loop 읽기 구간마다(NULL이면 없음)
                FD->>PG: _CANDLES_SINCE_SQL(symbol, exchange, 시작, 끝)
            end
            FD-->>CH: 지금의 runner 조회와 같은 목록
        end
    else BoundedHistory가 아니다
        CH->>FD: candles(symbol, timeframe, end) (지금과 같다)
    end
    CH-->>EG: history
    EG->>CK: BacktestClock.from_candles(history)
    alt history가 비었다(저장된 행이 없다)
        CK-->>EG: ValueError simulation schedule must not be empty (지금과 같다)
    else
        CK-->>EG: 시계
    end
    EG-->>RB: Engine(feed, broker, clock, ...)
    RB->>RB: engine.run(config) (4.3절)
```

### 4.3 sequence diagram: Engine의 세 조회와 시계 걸음(Engine은 바뀌지 않고 feed의 읽는 방법이 바뀐다)

```mermaid
sequenceDiagram
    autonumber
    participant EN as Engine [기존]
    participant FD as BacktestDataFeed [변경]
    participant RW as data_feed.read_windows [신규]
    participant PG as crypto_data PostgreSQL
    participant CK as BacktestClock [기존]
    EN->>FD: limit_history(start − _warmup_span()) (_load_histories 1967행)
    loop 필요한 stream마다(_read_histories 2025행)
        EN->>FD: candles(symbol, tf, end)
        alt _candle_cache 또는 _source_cache 적중
            FD-->>EN: 캐시에서 만든 봉
        else
            FD->>RW: read_windows(하한, end)
            loop 읽기 구간마다
                FD->>PG: _CANDLES_SINCE_SQL
            end
            FD-->>EN: 재표본한 봉, 결측 봉이 있으면 경고와 dropped_bucket_count
        end
    end
    opt warm-up이 모자란다(_short_warmups)
        EN->>FD: limit_history(None) (1971행)
        EN->>FD: candles(symbol, tf, end)
        FD->>PG: _EARLIEST_CHUNK_SQL
        loop 읽기 구간마다
            FD->>PG: _CANDLES_SINCE_SQL
        end
        opt 여전히 모자란다
            EN-->>EN: ValueError insufficient warm-up history (1979행)
        end
    end
    opt turtle이고 시작 전 N이 없다(_prepare_money_management_sources 2138~2144행)
        EN->>FD: limit_history(None) (2143행, 두 캐시가 빈다)
        EN->>EN: _turtle_n_from_daily는 _series_histories의 일봉을 다시 쓴다(2149행, DB 문장 없음, F27)
    end
    alt 전략 시간봉이 1m가 아니다(_prepare_funding_sources 2201~2211행)
        EN->>FD: candles(symbol, 1m, end)
        alt 하한이 그대로다
            FD-->>EN: _source_cache 적중(같은 source 키), DB 문장 없음
        else turtle이 하한을 풀었다
            FD->>PG: _EARLIEST_CHUNK_SQL, 읽기 구간마다 _CANDLES_SINCE_SQL
        end
    else 1m 전략
        EN->>EN: _minute_history = list(_history) (2203행, DB 문장 없음)
    end
    EN->>FD: source_candles(symbol, range_start, end) (_validate_minute_origin 2789행)
    FD->>RW: read_windows(range_start, end)
    loop 읽기 구간마다
        FD->>PG: _SOURCE_CANDLES_SQL
    end
    alt 1분 시각이 엄격히 늘지 않는다
        FD-->>EN: ValueError 1m origin timestamps must be strictly increasing (256~260행)
    else observed와 expected가 다르다
        EN-->>EN: ValueError 1m OHLCV Evidence diverges from independent origin query (2796행)
    end
    opt reference_symbol이 있다(_origin_facts 2759행)
        EN->>FD: source_candles(reference_symbol, range_start, range_end)
    end
    loop 평가 봉마다(run 574~584행)
        EN->>CK: _move_clock(open_time): now() < target인 동안 advance()
        alt 일정에 그 시각이 없다
            EN-->>EN: ValueError Clock schedule does not contain the required candle instant
        else 일정이 끝났다
            CK-->>EN: StopIteration simulation schedule is exhausted
        end
        EN->>EN: step_open(candle), now() == open_time 검사
        EN->>CK: _move_clock(close_time)
        EN->>EN: step_close(candle), now() == close_time 검사
    end
```

3.2절 정리 4에 따라 바뀐 뒤에는 전제 D 아래의 단일 실행이 `_move_clock`의 두 오류 분기에 들어가지 않는다. 두 분기는 Engine 코드에
그대로 있고 4.4절의 경우와 D가 깨진 경우(3.9절)에만 닿는다. R12와 R8이 두 분기를 runner로 만든 Engine에서 지킨다.

### 4.4 sequence diagram: Harness가 Engine 여럿을 돌린다(기존, 시계를 만드는 설정만 확인한다)

```mermaid
sequenceDiagram
    autonumber
    participant SJ as web_api.jobs._run_sweep_job [기존]
    participant BH as runner.build_harness [기존]
    participant HA as Harness [기존]
    participant EG as runner._engine [변경]
    participant EN as Engine [기존]
    SJ->>BH: build_harness(plan.config, prereg, evidence_root, env, seed)
    BH-->>SJ: Harness(catalog, engine_factory)
    alt grid
        SJ->>HA: sweep(plan.configs) (같은 기간, params와 money_management만 다르다)
    else walk_forward 또는 is_oos
        SJ->>HA: walk_forward(plan.config, folds) 또는 is_oos(plan.config, split)
        HA->>HA: _segment_config로 plan.config 기간 안의 run 설정을 만든다
    end
    loop run 설정마다
        HA->>EG: engine_factory()는 _engine(plan.config, ...)
        Note over EG: 시계는 plan.config의 [start, end)에서 만든다
        HA->>EN: run(run 설정)
        alt run 설정의 start가 plan.config.start보다 이르다(저장소에 그런 호출자는 없다) [변경: 지금은 돈다]
            EN-->>HA: ValueError Clock schedule does not contain the required candle instant
        else run 설정의 end가 plan.config.end보다 늦다(저장소에 그런 호출자는 없다) [기존]
            EN-->>HA: StopIteration simulation schedule is exhausted
        else run 설정이 plan.config 기간 안이다
            EN-->>HA: RunResult
        end
    end
```

### 4.5 순서도: `runner._clock_history`(신규)

```mermaid
flowchart TD
    A["[신규] _clock_history(feed, config)"] --> B{"[신규] feed가 BoundedHistory인가"}
    B -->|아니오| N["[기존 동작] feed.candles(symbol, timeframe, end)를 하한 없이 한 번 읽는다"]
    B -->|예| D["[신규] feed.limit_history(config.start)"]
    D --> E["[신규] K = feed.candles(symbol, timeframe, end)"]
    E --> X{"[신규] 읽다가 예외가 났는가"}
    X -->|예| XF["[신규] finally: feed.limit_history(None), 예외를 그대로 올린다"]
    X -->|아니오| F["[신규] finally: feed.limit_history(None)"]
    F --> G{"[신규] K가 비었는가"}
    G -->|아니오| R["[신규] K를 돌려준다"]
    G -->|예| H["[신규] feed.candles(symbol, timeframe, end)를 하한 없이 다시 읽어 돌려준다"]
    N --> Z["[기존] BacktestClock.from_candles(history)"]
    R --> Z
    H --> Z
    Z --> Y{"[기존] history가 비었는가"}
    Y -->|예| YE["[기존] ValueError: simulation schedule must not be empty"]
    Y -->|아니오| YO["[기존] Engine 생성"]
```

### 4.6 순서도: `BacktestDataFeed.candles`의 원본 조회(변경)

```mermaid
flowchart TD
    A["[기존] candles(symbol, tf, up_to): boundary = UTC(up_to), floor = _history_floor"] --> B{"[기존] _candle_cache에 (symbol, tf, boundary, floor)가 있는가"}
    B -->|예| BR["[기존] 캐시의 복사본을 돌려준다"]
    B -->|아니오| C{"[기존] _source_cache에 (symbol, boundary, floor)가 있는가"}
    C -->|예| R0["[기존] 캐시의 행"]
    C -->|아니오| D{"[변경] floor가 None인가"}
    D -->|아니오| L1["[변경] lower = floor"]
    D -->|예| L2["[신규] lower = _earliest_stored()"]
    L2 --> E{"[신규] lower가 None인가(chunk 없음)"}
    E -->|예| EMPTY["[신규] rows = 빈 튜플, DB 문장은 chunk 목록 조회 하나"]
    E -->|아니오| RD["[신규] rows = _read_minutes(_CANDLES_SINCE_SQL, symbol, lower, boundary)"]
    L1 --> RD
    RD --> S["[기존] _source_cache에 저장"]
    EMPTY --> S
    S --> R0
    R0 --> F{"[기존] rows가 비었는가"}
    F -->|예| FE["[기존] 빈 목록을 _candle_cache에 넣고 돌려준다"]
    F -->|아니오| G["[기존] resample_confirmed_ohlcv(rows, boundary)"]
    G --> H{"[기존] 버린 봉이 있는가"}
    H -->|예| HW["[기존] dropped_bucket_count에 더하고 경고 로그 한 줄"]
    H -->|아니오| I["[기존] _candle_cache에 넣고 복사본을 돌려준다"]
    HW --> I
```

`_read_minutes`가 `lower ≥ boundary`를 받으면 `read_windows`가 빈 튜플을 내므로 DB 문장 없이 빈 행이 된다. 지금 코드는 같은 경우
`_CANDLES_SINCE_SQL`을 한 번 내고 행 없이 돌아온다. 결과는 같고 문장 수만 다르다.

### 4.7 순서도: `read_windows`(신규)와 `_read_minutes`(신규)

```mermaid
flowchart TD
    A["[신규] read_windows(lower, upper): 둘 다 UTC로 바꾼다"] --> B{"lower ≥ upper 인가"}
    B -->|예| E0["빈 튜플(문장 0개)"]
    B -->|아니오| C["start = lower, edge = lower의 UTC 날짜 자정"]
    C --> D{"upper − edge > 7일 인가(덧셈 없이 차이로 견준다)"}
    D -->|예| D1["stop = edge + 7일(upper보다 이르므로 넘치지 않는다)"]
    D -->|아니오| D2["stop = upper"]
    D1 --> D3["구간 (start, stop)을 더한다"]
    D2 --> D3
    D3 --> F{"stop < upper 인가"}
    F -->|예| G["start = stop, edge = stop"]
    G --> D
    F -->|아니오| H["구간 튜플을 돌려준다(시간 순, 빈틈과 겹침 없음, 구간 사이 경계는 UTC 자정, 구간마다 UTC 날짜 7개 이하)"]
    H --> I["[신규] _read_minutes: 구간 순서대로 connection.execute(sql, (symbol, exchange, 시작, 끝)).fetchall()"]
    I --> J{"[신규] 문장이 예외를 냈는가"}
    J -->|예| JE["예외를 그대로 올린다. 이미 읽은 구간의 행은 버리고 호출자는 캐시에 넣지 않는다(N12)"]
    J -->|아니오| K["행을 차례로 이어 붙여 튜플로 돌려준다"]
```

### 4.8 순서도: `BacktestDataFeed.source_candles`(변경)

```mermaid
flowchart TD
    A["[기존] source_candles(symbol, range_start, range_end): UTC로 바꾼다"] --> B{"[기존] start ≥ end 인가"}
    B -->|예| BE["[기존] ValueError: source validation range must be positive"]
    B -->|아니오| C["[변경] rows = _read_minutes(_SOURCE_CANDLES_SQL, symbol, start, end)"]
    C --> D{"[기존] 행마다: 열이 8개이고 첫 열이 datetime인가"}
    D -->|아니오| DE["[기존] TypeError: ohlcv_futures source value query returned invalid rows"]
    D -->|예| E["[기존] 1분 Candle을 만든다"]
    E --> F{"[기존] open_time이 엄격히 늘어나는가(구간 경계를 건너서도)"}
    F -->|아니오| FE["[기존] ValueError: 1m origin timestamps must be strictly increasing"]
    F -->|예| G["[기존] 튜플로 돌려준다"]
```

### 4.9 순서도: `runner._connection`(변경)

```mermaid
flowchart TD
    A["[기존] _connection(env, database, read_only)"] --> B{"[기존] PGHOST, PGPORT, PGUSER, PGPASSWORD가 모두 있는가"}
    B -->|아니오| BE["[기존] ValueError: env is missing PostgreSQL connection keys"]
    B -->|예| C{"[기존] PGPORT가 정수인가"}
    C -->|아니오| CE["[기존] ValueError: env.PGPORT must be an integer"]
    C -->|예| D["[기존] psycopg.connect(..., options, autocommit=read_only)"]
    D --> E{"[신규] read_only인가"}
    E -->|예| F["[신규] connection.prepare_threshold = None"]
    E -->|아니오| G["[기존] psycopg 기본값 5 그대로"]
    F --> H["연결을 돌려준다"]
    G --> H
```

### 4.10 순서도: `Engine._move_clock`(기존, 3.2절 정리 4의 대상)

```mermaid
flowchart TD
    A["[기존] _move_clock(target)"] --> B{"now() < target 인가"}
    B -->|예| C{"일정에 다음 시각이 있는가"}
    C -->|아니오| CE["StopIteration: simulation schedule is exhausted"]
    C -->|예| D["advance()"]
    D --> B
    B -->|아니오| E{"now() == target 인가"}
    E -->|아니오| EE["ValueError: Clock schedule does not contain the required candle instant"]
    E -->|예| F["돌아간다"]
```

## 5. pseudo code

### 5.1 `services/backtest-service/backtest_service/adapters/data_feed.py`

```python
from typing import Protocol, cast, runtime_checkable   # 변경: runtime_checkable 추가

_READ_WINDOW_DAYS = 7                                  # 신규
# A read that touches c chunks held 8c + 5 locks while it ran, as measured on this
# hypertable (every chunk compressed, three indexes, chunks cut at UTC midnight), plus a
# catalog table and its index for a moment while a new chunk is first opened. A window of
# at most seven UTC dates touches at most seven chunks only while every chunk boundary
# falls on a UTC midnight. Seven chunks measured 61 resident locks (63 at the sampled peak)
# against max_locks_per_transaction (64), however long the requested range is; these are
# measurements on this table, not a guarantee for another chunk layout.

_EARLIEST_CHUNK_SQL = """
SELECT min(range_start)
FROM timescaledb_information.chunks
WHERE hypertable_schema = 'public'
  AND hypertable_name = 'ohlcv_futures'
"""                                                    # 신규
# _CANDLES_SQL                                         # 삭제(25~33행)
_CANDLES_SINCE_SQL = ...                               # 그대로(34~43행)
_SOURCE_CANDLES_SQL = ...                              # 그대로(44~53행)


@runtime_checkable
class BoundedHistory(Protocol):                        # 신규
    """A feed whose source reads can be bounded below; Engine checks the same shape."""

    def limit_history(self, floor: datetime | None) -> None:
        """Bound source reads below, or release the bound when given ``None``."""


def read_windows(lower: datetime, upper: datetime) -> tuple[tuple[datetime, datetime], ...]:  # 신규
    """Split [lower, upper) into consecutive reads that each touch at most seven UTC days."""
    start = _utc(lower, name="lower")
    end = _utc(upper, name="upper")
    span = timedelta(days=_READ_WINDOW_DAYS)
    edge = start.replace(hour=0, minute=0, second=0, microsecond=0)
    windows: list[tuple[datetime, datetime]] = []
    while start < end:
        # edge + span is formed only when it falls before end, so it cannot overflow.
        stop = edge + span if end - edge > span else end
        windows.append((start, stop))
        start = edge = stop
    return tuple(windows)


class BacktestDataFeed(DataFeed):
    def candles(self, symbol: str, tf: str, up_to: datetime) -> list[Candle]:
        boundary = _utc(up_to, name="up_to")                          # 그대로
        floor = self._history_floor                                    # 그대로
        ...                                                            # 그대로(_candle_cache 조회)
        source_key = (symbol, boundary, floor)                         # 그대로
        rows = self._source_cache.get(source_key)                      # 그대로
        if rows is None:
            lower = floor if floor is not None else self._earliest_stored()          # 변경
            rows = (
                ()
                if lower is None
                else self._read_minutes(_CANDLES_SINCE_SQL, symbol, lower, boundary)  # 변경
            )
            self._source_cache[source_key] = rows                      # 그대로
        ...                                                            # 그대로(재표본, 경고, _candle_cache)

    def source_candles(self, symbol: str, range_start: datetime, range_end: datetime) -> tuple[Candle, ...]:
        start = _utc(range_start, name="range_start")                  # 그대로
        end = _utc(range_end, name="range_end")                        # 그대로
        if start >= end:
            raise ValueError("source validation range must be positive")
        rows = self._read_minutes(_SOURCE_CANDLES_SQL, symbol, start, end)           # 변경(238~241행)
        ...                                                            # 그대로(행 검사, Candle, 엄격 증가 검사)

    def _read_minutes(                                                 # 신규
        self, sql: str, symbol: str, lower: datetime, upper: datetime
    ) -> tuple[Sequence[object], ...]:
        """Read [lower, upper) one bounded statement at a time and keep time order."""
        rows: list[Sequence[object]] = []
        for start, stop in read_windows(lower, upper):
            rows.extend(self._connection.execute(sql, (symbol, self._exchange, start, stop)).fetchall())
        return tuple(rows)

    def _earliest_stored(self) -> datetime | None:                    # 신규
        """Return where stored history can begin, without touching any chunk."""
        row = self._connection.execute(_EARLIEST_CHUNK_SQL, ()).fetchone()
        if row is None or row[0] is None:
            return None
        if not isinstance(row[0], datetime):
            raise TypeError("timescaledb_information.chunks.range_start must be datetime")
        return _utc(row[0], name="range_start")
```

`_earliest_stored`의 결과는 캐시하지 않는다. 하한 없는 조회는 실행마다 많아야 몇 번이고(runner의 재조회, Engine의 하한 해제) 조회
하나는 0.034초다(F5). `limit_history`의 docstring(150~156행)은 "every read starts at the oldest stored candle"이 여전히 뜻으로 맞으므로
그대로 둔다.

### 5.2 `services/backtest-service/backtest_service/runner.py`

```python
from core_lib.types import Candle, MarketType                               # 변경: Candle 추가
from backtest_service.adapters.data_feed import BacktestDataFeed, BoundedHistory, ReadConnection  # 변경


def _connection(env, database, *, read_only):
    ...                                                                     # 그대로(키 검사, 포트 검사)
    connection = psycopg.connect(
        ...,
        options=options,
        # 변경(주석만): the last sentence of the existing comment (56~60행) becomes
        # "A run assumes the stored candles it reads do not change while it reads them,
        # so per-statement transactions lose no consistency it relies on."
        autocommit=read_only,
    )                                                                       # 그대로(49~62행)
    if read_only:
        # A prepared statement that reaches a generic plan cannot exclude chunks while
        # planning, so it locks every chunk of the hypertable. Planning each read with
        # its own bounds keeps a statement to the chunks it touches.
        connection.prepare_threshold = None                                 # 신규
    return connection


def _clock_history(feed: DataFeed, config: RunConfig) -> list[Candle]:     # 신규
    """Read only the candles whose instants the Engine can step to.

    The Engine steps the clock to evaluation candles only, and every one of them opens at
    or after config.start, so config.start bounds what the schedule needs. The bound is
    released before the Engine sets its own. A period with no closed candle reads the
    whole history as before, so the Engine reports the same error.
    """
    bounded = feed if isinstance(feed, BoundedHistory) else None
    if bounded is None:
        return feed.candles(config.symbol, config.timeframe, config.end)
    bounded.limit_history(config.start)
    try:
        history = feed.candles(config.symbol, config.timeframe, config.end)
    finally:
        bounded.limit_history(None)
    if history:
        return history
    return feed.candles(config.symbol, config.timeframe, config.end)


def _engine(config, prereg, *, evidence, crypto_connection, signal_connection, catalog,
            manager_factory, feed_decorator=None) -> Engine:
    feed: DataFeed = BacktestDataFeed(crypto_connection, exchange=config.exchange)  # 그대로
    if feed_decorator is not None:
        feed = feed_decorator(feed)                                         # 그대로
    history = _clock_history(feed, config)                                  # 변경(88행)
    ...                                                                     # 그대로
```

`runner.py` 56~60행의 autocommit 주석 가운데 "Historical candles are immutable"은 저장소가 보장하지 않는다(F23). 그 문장만 전제 D를
말하는 문장으로 바꾸고(3.9절) 나머지는 그대로 둔다. 이 설계는 그 전제(문장마다 트랜잭션이 끝난다) 위에서 문장 하나의 잠금 수에 상한을
더한다. `if read_only:` 블록은 `crypto_data`만이 아니라 `signal_db` 연결에도 걸린다(3.4절).

## 6. 시험 feed, `feed_decorator` 사용처, 그 밖의 영향

### 6.1 `feed_decorator`를 쓰는 곳

| 사용처 | 무엇이 되는가 |
|---|---|
| `runner._engine`(85~87행)과 `run_backtest`(112, 131행) | decorator를 씌운 feed에 `_clock_history`를 적용한다. `isinstance(feed, BoundedHistory)`는 씌운 객체를 본다. |
| `tests/conftest.py` `DeclaredGapFeed`(`declared_gap_decorator` 172~178행) | `limit_history`(122~131행)가 안쪽 feed로 넘기므로 `BoundedHistory`다. runner의 하한과 해제가 안쪽 `BacktestDataFeed`에 닿는다. `candles`(94~100행)와 `source_candles`(102~120행)는 안쪽 결과에서 같은 `open_time`을 걸러 내므로 나누어 읽어도 결과가 같다. runner와 Engine의 조회가 같은 걸러내기를 거치므로 3.2절의 포함 관계가 그대로다. |
| `test_acceptance_e2e.py` 673, 695행(`run_backtest(..., feed_decorator=...)`) | acceptance 시험이라 QA에서 돌지 않는다. 위의 이유로 하한과 해제가 그대로 통한다. |
| `test_integration_postgres_adapters.py` `_run_real_vessel`(1140~1187행, 1923행에서 decorator) | runner를 쓰지 않고 1164, 1169행에서 지금의 runner와 같은 방식(하한 없이 읽어 시계를 만든다)을 따로 한다. 바뀐 뒤 이 조회는 chunk 목록 조회와 7일 구간들로 나뉜다. 이 파일의 `_connect`가 지금처럼 autocommit이 아니면 구간 문장의 잠금이 트랜잭션이 끝날 때까지 쌓이고(F6의 문장 뒤 `6c + 5`), `prepare_threshold`가 기본값이면 같은 문장의 반복이 generic plan으로 바뀔 수 있다(F9). 그래서 이 이슈에서 그 `_connect`를 고친다(6.5절). |

### 6.2 시험 feed

| feed | 영향 |
|---|---|
| `DeclaredGapFeed`(conftest) | 6.1절. 코드 변경 없음. R11이 runner로 만든 Engine에서 이 feed로 끝까지 돈다. |
| `SyntheticFeed`(`diagnostics/synthetic_dry_run.py` 175~216행) | `limit_history`가 없고, runner를 거치지 않으며, `run_strategy`(356~386행)가 371행에서 자기 캔들로 시계를 만든다. 이 설계가 바꾸는 코드에 닿지 않는다. `author_check` 6단계(합성 dry run)의 결과도 그대로다. |
| Engine 시험의 메모리 feed(`test_engine_and_harness.py`, `test_trade_money_golden.py` 등) | `BacktestDataFeed`를 쓰지 않고 시계를 직접 만든다(2절 F11의 호출 목록). 바뀌지 않는다. 골든 값도 바뀌지 않는다. |
| `test_input_execution_adapters.py`의 `StubConnection` | F20과 8.2절 |

### 6.3 Harness의 조건

`build_harness`로 돌리는 run 설정의 평가 봉 시각은 모두 `build_harness`에 넘긴 설정의 평가 봉 시각 안에 있어야 한다. 종목과 시간봉이
같고 기간이 그 안이면 성립한다. 지금도 `end`가 더 늦은 run 설정은 `StopIteration("simulation schedule is exhausted")`로 끝난다(R12). 바뀐
뒤에는 `start`가 더 이른 run 설정도 `ValueError("Clock schedule does not contain the required candle instant")`로 끝난다(R8). 어느 쪽도
조용한 결과 변경이 아니라 예외다. 저장소의 호출자(F18)는 모두 이 조건을 지킨다. web-api의 격자 칸은 기간을 바꾸지 않고, walk-forward와
IS/OOS는 `_segment_config`로 기간 안을 나눈다. H1이 `build_harness`의 세 방식을 runner로 만든 Engine에서 끝까지 돌린다. 코드로 막는
장치는 더하지 않는다(11절 O3).

### 6.4 `signal_service/infrastructure/data_feed.py`(범위 밖, 고치지 않는다)

같은 문제가 있다.

- `CryptoDataFeed.candles`(120~126행)는 `_CANDLES_SQL`(21~29행), 곧 `time < %s`만 있는 조회를 낸다. `SignalGenerationService`의
  `_confirmed_history`(`signal_service/application/service.py` 331~341행)와 `_series_history`(343~360행)가 이것으로 warm-up 이력을
  읽는다. 지금의 1,982개 chunk에서 이 문장은 F6에 따라 실행 중 약 `8 × 1,982 + 5 = 15,861`개를 잡아야 하므로, 이 DB에서 실패가 난
  12,661개를 넘는다. 같은 `out of shared memory`로 실패할 것이다.
- `candles_after`(129~148행)의 `_CANDLES_AFTER_SQL`은 양쪽 경계가 있지만 매 polling마다 같은 연결에서 다시 실행된다. 연결의
  `prepare_threshold`가 기본값이면 여섯 번째 실행에서 서버 쪽 준비가 되고(F9), 열한 번째 실행에서 PostgreSQL이 비용 비교로 generic plan을 고르면 그때부터
  모든 chunk를 잠글 수 있다(이 DB에서 약 11,900개, 하루에 약 6개씩 는다). generic plan을 고를지는 계획 비용에 달려 있어 확정할 수 없고,
  이 설계가 잰 펀딩 조회에서는 열한 번째 실행에서 그렇게 되었다(F9). 펀딩과 mark price 조회도 같은 처지다. 연결은 호출자가 넘기므로
  (`build_signal_generator`) 이 위험은 그 연결의 정책에 달려 있다.
- 연결 정책(autocommit, prepare)은 운영자가 정한다(`signal_service/main.py` `build_signal_generator` 34~53행). 이 저장소에서 그 연결을
  만드는 운영 코드는 아직 없다. 시험은 stub 연결(`services/signal-service/tests/test_infrastructure_adapters.py` 158, 182, 196행)이거나
  wallet-service의 PostgreSQL 종단 간 시험(`services/wallet-service/tests/test_signal_wallet_e2e_postgres.py` 210행의 `crypto_reader`)이다. 그래서 지금 실패하는 경로는 없지만 연결을 붙이면 난다.
- 참고로 `services/wallet-service/wallet_service/infrastructure/signal_queue.py`의 `_CANDLES_SQL`(45~54행)은 양쪽 경계가 있다. 범위
  길이와 연결 정책은 이 설계에서 보지 않았다.

### 6.5 시험 쪽 연결 도우미(B2, 이 이슈에서 고치되 돌리지 않는다)

운영 경로(`run_backtest`, `build_harness`, 그리고 그 둘을 부르는 web-api의 `_run_job`과 `_run_sweep_job`)는 모두 `runner._connection`을
거치므로 3.4절의 변경을 받는다. 시험 파일 둘은 자기 `_connect`로 연결을 만들어 `BacktestDataFeed`에 바로 넘긴다(F25). 그 연결로 나누어
읽으면 지금보다 나빠질 수 있다: 한 트랜잭션 안에서 수백 개의 구간 문장이 잠금을 쌓고, 같은 문장의 여섯 번째 실행에서 서버 쪽 준비가 되어
(기준값 5, F9) 열한 번째 실행부터 generic plan이 모든 chunk를 잠글 수 있다. 그러므로 두 `_connect`를 runner의 읽기 연결과 같은 정책으로 바꾼다.

| 파일과 함수 | 바꾸는 내용 | 근거 |
|---|---|---|
| `tests/test_acceptance_e2e.py` `_connect`(74~84행) | `psycopg.connect(..., options="-c default_transaction_read_only=on", autocommit=True, prepare_threshold=None)` | 이 도우미로 만든 연결 셋(145행 `backtest_db`, 344행 `crypto_data`, 986행 `backtest_db`)은 모두 읽기만 한다. `_prepare_route_directions`(339~364행)가 345행에서 이 연결로 하한 없는 1h 조회를 하므로 바뀐 feed의 구간 문장 약 243개가 이 연결로 나간다. |
| `tests/test_integration_postgres_adapters.py` `_connect`(262~271행) | 같다 | 이 도우미로 만든 연결은 모두 읽기만 한다(쓰기와 `commit()`은 `_connect_writer` 274~282행만). `BacktestDataFeed`를 만드는 여덟 곳(F25)이 이 연결을 쓴다. |

autocommit으로 바꾸어도 잃는 일관성은 없다. PostgreSQL의 기본 격리 수준 `READ COMMITTED`에서는 트랜잭션 안에서도 문장마다 새 스냅숏을
쓰고, 두 파일에 격리 수준 지정, `SET LOCAL`, 임시 표가 없다(F25). 두 도우미 모두 `default_transaction_read_only=on`을 유지하므로 autocommit
문장도 읽기 전용이다.

정직하게 적을 한계: 두 파일의 시험은 `-m acceptance`, `-m integration`이라 이 이슈의 QA에서 돌지 않는다(`.claude/OBJECTIVE.md`의 고정
조건). 그러므로 이 변경은 읽어서만 고치고, QA에서는 ruff와 mypy만 이 줄을 본다. 이 변경이 그 시험들을 통과시킨다는 것은 이 이슈에서
확인하지 않는다. `_prepare_route_directions`는 지금 코드에서도 이 DB에서 실패할 가능성이 높다(F25의 13,565개, 돌려 보지 않았다).
integration 파일에는 feed를 거치지 않는 전체 표 문장(예: 286~296행 `ORDER BY time LIMIT 1`)도 있고, 이 설계는 그 문장을 고치지 않는다.

## 7. 측정 기록

모든 측정은 BTC/USDT:USDT, 거래소 `binance`, 2026-12-18의 개발 DB에서 했다. 잠금 수는 2절 앞의 낱말 정의를 따른다.

### 7.1 문장 하나의 잠금 수(정확한 값)

`<S>/probe_locks2.py`: 읽기 전용 트랜잭션 안에서 server-side cursor로 문장을 실행하고 행을 모두 받은 뒤, cursor를 닫기 전에 같은
backend에서 `pg_locks`를 센다. 실행기가 아직 닫히지 않았으므로 실행 중 잡은 잠금이 모두 남아 있다. 아래 값은 `pg_locks` 조회 자신의
잠금 1개를 뺀 값이다. "문장 뒤"는 같은 문장을 보통 cursor로 실행한 뒤 트랜잭션을 끝내기 전에 센 값이다.

| 범위(UTC 자정 시작) | chunk 수 c | 행 | 실행 중 | 식 `8c + 5` | 문장 뒤 | 식 `6c + 5` | 시간(초) |
|---|---|---|---|---|---|---|---|
| 1일 | 1 | 1,440 | 13 | 13 | 11 | 11 | 0.011 |
| 2일 | 2 | 2,880 | 21 | 21 | 17 | 17 | 0.012 |
| 7일 | 7 | 10,080 | 61 | 61 | 47 | 47 | 0.033 |
| 14일 | 14 | 20,160 | 117 | 117 | 89 | 89 | 0.049 |
| 30일 | 30 | 43,200 | 245 | 245 | 185 | 185 | 0.101 |
| 31일 | 31 | 44,640 | 253 | 253 | 191 | 191 | 0.090 |
| 45일 | 45 | 64,800 | 365 | 365 | 275 | 275 | 0.132 |
| 60일 | 60 | 86,400 | 485 | 485 | 365 | 365 | 0.175 |
| 90일 | 90 | 129,600 | 725 | 725 | 545 | 545 | 0.289 |
| 180일 | 180 | 259,200 | 1,445 | 1,445 | 1,085 | 1,085 | 0.609 |
| 30일, 07:00 시작 | 31 | 43,200 | 253 | 253 | | | |
| chunk 목록 조회(`_EARLIEST_CHUNK_SQL`) | 0 | 1 | 32 | | | | 0.034 |
| 펀딩 조회 하나(custom plan) | 1 | 1 | 11 | | | | |

### 7.2 저장된 전체 기간을 읽기 구간 길이별로 나누어 읽은 값

`<S>/probe_full_history.py`: 2021-07-01부터 2026-12-04까지를 3.3절의 규칙으로 나누어 읽는다. 잠금은 7.1절과 같은 방법으로 구간마다
정확히 쟀다. 스크립트 출력은 가상 트랜잭션 ID와 `pg_locks` 조회 자신의 잠금을 뺀 값이고, 아래 표는 가상 트랜잭션 ID 1을 더해 7.1절과
같은 기준으로 적었다. 시간은 autocommit 연결,
`prepare_threshold=None`에서 모든 구간을 읽은 합이다.

| 구간 길이 D(일) | 문장 수 | 행 합 | 문장 잠금 최댓값(가상 트랜잭션 ID 포함) | 시간(초) |
|---|---|---|---|---|
| 1 | 1,982 | 2,854,080 | 13 | 12.5 |
| **7** | **284** | 2,854,080 | **61** | **7.2** |
| 14 | 142 | 2,854,080 | 117 | 7.3 |
| 30 | 67 | 2,854,080 | 245 | 7.4 |
| 60 | 34 | 2,854,080 | 485 | 7.2 |

고른 상한: 구간 7일. 머무는 잠금은 61이고, 일시적인 catalog 잠금(7.4절 끝, 관측 63)을 더한 설계 상한은 64다.

### 7.3 실행 비교(main과 설계 원형)

`<S>/run_measure.py`: `--variant main`은 main의 `runner._engine(config, {}, evidence=BacktestEvidenceSink(임시 폴더),
crypto_connection=..., signal_connection=..., catalog=MemoryCatalog(), manager_factory=runner._manager)`를 부르고 `engine.run(config)`를
돌린다. `--variant proto`는 같은 일을 하되 (1) runner의 시계 조회에 하한을 두었다가 풀고(원형의 하한은 3.1절 (a′)의 봉 시작이다. 해시를 낸 설정은 모두 시작이 봉 경계라 `config.start`와 같다), (2) 연결을 감싸 feed의 세
조회를 3.3절의 7일 구간으로 나누고 하한 없는 조회는 3.5절처럼 chunk 목록에서 시작하며, (3) `prepare_threshold=None`을 둔다. 잠금은
다른 연결에서 0.05초마다 `select ... from pg_locks where pid = 작업 pid or pid in (병렬 작업자)`로 세었다(표본 방식이라 최댓값을 조금
놓칠 수 있다). 아래 표의 "잠금 최댓값" 열은 모든 표본의 최댓값(`locks.max_worker`)이고 어느 문장에도 붙이지 않은 표본까지 넣는다.
"문장 종류별 최댓값" 열은 표본을 세기 전과 뒤에 같은 문장이 실행 중이던 표본만 그 문장에 붙여 낸 최댓값이고, 괄호 안은 그 종류의 문장
가운데 표본이 하나 이상 붙은 문장 수다. 표본이 붙은 문장이 없는 종류는 최댓값 대신 "표본 없음"으로 적는다(3회차 조정, 15절). 설정은 모두 BTC/USDT:USDT, `binance`, futures, 자본 10,000, 위험 1%, seed 17, 수수료
0.0004, 진입 슬리피지 0.0005, 청산 슬리피지 0.0001, 펀딩 대체 비율 0.0001, `params` 빈 값이다.

| 설정 | 판 | 결과 | Evidence 해시 | 거래 | dropped | 시간(초) | 잠금 최댓값 | 문장 종류별 최댓값 |
|---|---|---|---|---|---|---|---|---|
| `supertrend-ema200-flip`, `turtle`, 4h, 2022-01-01~2025-01-01 | main | passed | `b9ad4db4cf4abd1ebf3bd3acf7815ef26d655f9029f105184132c55cff53ff90` | 117 | 1 | 136.8 | 10,151 | runner 조회 1개(표본 1) 10,151, `_CANDLES_SINCE_SQL` 2개(표본 2) 9,757, 펀딩 3,288개(표본 90) 1,709 |
| 같음 | 원형 | passed | 같음 | 117 | 1 | 125.7 | 61 | 7일 구간 495개(표본 174) 61, 펀딩 3,288개(표본 1) 5 |
| `macd-ema200-zero-line`, `manual`, 4h, 2022-01-01~2025-01-01 | main | passed | `e5dec52edc43aab1040416ce3d180b93abad4fcf9df56d54ff52fd7c5a68bf5b` | 79 | 0 | 109.0 | 10,161 | runner 1개(표본 1) 10,161, `_CANDLES_SINCE_SQL` 2개(표본 2) 9,741, 펀딩 3,288개(표본 100) 1,707 |
| 같음 | 원형 | passed | 같음 | 79 | 0 | 99.4 | 61 | 7일 구간 495개(표본 175) 61, 펀딩 3,288개(표본 3) 14 |
| `vessel-reference`, `manual`, 1h, 2024-01-01~2025-01-01 | main | passed | `0b3b81694d707d194257ab350bf64cd05407f55a8aa208d39e499dbed1b546e6` | 662 | 0 | 67.2 | 10,151 | runner 1개(표본 1) 10,151, `_CANDLES_SINCE_SQL` 2개(표본 2) 2,935, 펀딩 1,098개(표본 34) 1,617 |
| 같음 | 원형 | passed | 같음 | 662 | 0 | 56.6 | 59 | 7일 구간 159개(표본 57) 59, 펀딩 1,098개 표본 없음 |
| `macd-ema200-zero-line`, `manual`, 4h, 2024-03-01T02:00~2024-09-01T00:00(시작이 봉 경계가 아님) | main | `ValueError: OHLCV evaluation range must align to its timeframe` | 없음 | | | 21.9 | 9,251 | runner 1개(표본 1) 9,251, `_CANDLES_SINCE_SQL` 2개(표본 2) 2,497, 펀딩 552개(표본 16) 1,698 |
| 같음 | 원형 | 같은 `ValueError` | 없음 | | | 13.2 | 61 | 7일 구간 105개(표본 41) 61, 펀딩 552개(표본 2) 11 |
| `macd-ema200-zero-line`, `manual`, 4h, 2024-03-01T02:00~2024-09-01T02:00(시작과 끝이 봉 경계가 아님, 길이는 4시간의 배수) | main | `ValueError: OHLCV snapshot range must align to its timeframe` | 없음 | | | 21.9 | 9,255 | runner 1개(표본 1) 9,255, `_CANDLES_SINCE_SQL` 2개(표본 2) 2,533, 펀딩 552개(표본 14) 1,663 |
| 같음 | 원형 | 같은 `ValueError` | 없음 | | | 13.1 | 61 | 7일 구간 105개(표본 40) 61, 펀딩 552개 표본 없음 |
| `supertrend-ema200-flip`, `turtle`, 4h, 2025-01-01~2026-12-04 | main | **실패**: `OutOfMemory: out of shared memory` | 없음 | | | 6.8 | 12,661 | runner 조회 1개(표본 1) 12,661(6.368초) |
| 같음 | 원형 | passed | `97814484e00c86bb4ba4fe2e21aa33bb09e4a777d41c8eb6e7aec61f5fbdd37c` | 83 | 1 | 74.1 | 61 | 7일 구간 327개(표본 117) 61, 펀딩 2,106개(표본 2) 12 |
| `macd-ema200-zero-line`, `manual`, 4h, 2024-01-01~2024-03-01, 구간 30일, `prepare_threshold` 기본값 | 원형(참고) | passed | `53468a70df04f5e2edfd09c193438eec0ee63ef54c40a0fb291fd9b84b4702be`(main과 같음) | 4 | 0 | 14.5 | 11,941 | 30일 구간 13개(표본 9) 가운데 열한 번째가 11,941(6.287초). F9 |

원형 실행의 공유 테이블 몫(fast-path 제외) 최댓값은 44였다(`max_worker_shared`, 문장에 붙이지 않은 표본까지 넣은 전체 최댓값). 원형의 7일 구간 문장 가운데 표본이 붙은 것은 실행마다 35~39%(495개 가운데 174와 175, 159개 가운데 57, 105개 가운데 41과 40, 327개 가운데 117)이고 나머지 문장의 잠금은 재지 못했다. 모든 쌍에서 내보낸 스냅숏 필드(3.7절)가 같았다.

기준값(뒤 단계가 같은 설정으로 다시 만들어 견준다)

| 설정 | Evidence 해시 | 내보낸 스냅숏 필드(3.7절. 종목은 모두 BTC/USDT:USDT라 줄였다: snapshot_id, 종류, 시간봉, range_start, range_end(밀리초), row_count, content_hash) |
|---|---|---|
| `supertrend-ema200-flip` `turtle` 4h 2022-01-01~2025-01-01 | `b9ad4db4cf4abd1ebf3bd3acf7815ef26d655f9029f105184132c55cff53ff90` | 1, ohlcv, 1m, 1638115200000, 1735689600000, 1,626,240, `2a15563167e8a5951f91d65e39a3de6cfd1789bb43256b8eb1b54cfcf4c94b23`; 2, ohlcv, 4h, 1638115200000, 1735689600000, 6,776, `99c1bd43ffd6069d8028db237aee04246e30e05e0e8871e962da2d16c65328ab`; 3, funding, 없음, 1640995200000, 1735689600000, 3,288, `865411e064119901e5545503db3fadca0e2df17669d0882db09fa65a0f52573c` |
| `macd-ema200-zero-line` `manual` 4h 2022-01-01~2025-01-01 | `e5dec52edc43aab1040416ce3d180b93abad4fcf9df56d54ff52fd7c5a68bf5b` | 위와 같은 세 행(두 전략 모두 EMA 200의 4시간봉 warm-up이 같다) |
| `vessel-reference` `manual` 1h 2024-01-01~2025-01-01 | `0b3b81694d707d194257ab350bf64cd05407f55a8aa208d39e499dbed1b546e6` | 1, ohlcv, 1m, 1703991600000, 1735689600000, 528,300, `eb3d04f8695d60baf4370c71a023b01a13f75e375ffa8c3969f88f5b7dea5777`; 2, ohlcv, 1h, 1703991600000, 1735689600000, 8,805, `fc5c864dadbf1bca7e2605de805f49af3721d98cf6292ce2995c76711ab83c9a`; 3, funding, 없음, 1704067200000, 1735689600000, 1,098, `fe426c335b47f2acb2f2a5971c85ad5be2ac3424f4d43e0df1e08c82571bbcde` |
| `supertrend-ema200-flip` `turtle` 4h 2025-01-01~2026-12-04(원형, main은 실패) | `97814484e00c86bb4ba4fe2e21aa33bb09e4a777d41c8eb6e7aec61f5fbdd37c` | 1, ohlcv, 1m, 1732809600000, 1796342400000, 1,058,880, `cd48d23b9c82ca9abd7fd71f6140250161c8cab7b7af812594e3fa257bb45b00`; 2, ohlcv, 4h, 1732809600000, 1796342400000, 4,412, `27fbf7640b4cd10d504ed85b1ae71443b8a21788ad3ccc1213e2553a9294db25`; 3, funding, 없음, 1735689600000, 1796342400000, 2,106, `cc4d5c44c44797ec022e935adc4fcb7e5301cb23d12d668433d77fd6a76f1bcd` |

`dropped`가 1인 두 `turtle` 실행에서 그 1은 Engine 조회의 일봉이다. Engine의 하한(`2022-01-01 − 133일 8시간 = 2021-08-21 16:00`)이
일봉 경계가 아니어서 첫 일봉이 반만 읽혀 버려진다. main과 원형이 같다. runner의 조회는 두 판 모두 0을 더했다(BTC 1분봉에 결측이
없다, F4).

### 7.4 저장된 전체 기간을 요구하는 세 조회

`<S>/feed_equivalence.py`: 원형 feed(7일 구간, chunk 목록 조회, `prepare_threshold=None`, autocommit)로 이슈가 말한 세 조회를 저장된
전체 기간(2026-12-04까지)에 대해 돌리고, 0.05초 표본 방식으로 문장별 잠금을 쟀다. 이어서 2025-01-01까지를 한 문장으로 읽은 결과와
나누어 읽은 결과를 견주었다.

| 조회 | 문장 수 | 1분 행 | 결과 | 표본 문장 잠금 최댓값(표본이 붙은 문장 수) | 시간(초) |
|---|---|---|---|---|---|
| A1 하한 있는 조회(하한 2021-07-01, 4h, `_CANDLES_SINCE_SQL`) | 284 | 2,854,080 | 4h 봉 11,892개 | 62(111) | 7.2 |
| A2 하한 없는 조회(`limit_history(None)` 뒤, 4h) | chunk 목록 1 + 284 | 2,854,080 | 4h 봉 11,892개, `dropped_bucket_count` 0 | 61(90) | 5.2 |
| A3 원본 대조 조회(`source_candles`, 2021-07-01~2026-12-04) | 284 | 2,854,080 | 1분봉 2,854,080개 | 61(94) | 5.4 |
| B 비교용 한 문장(main의 `_CANDLES_SQL`, 2025-01-01까지) | 1 | 1,843,200 | | 10,173(1) | 4.3 |

B의 비교: 한 문장의 1분 행과 나누어 읽은 1분 행이 내용과 순서까지 같고(1,843,200행), 하한 없는 4h 봉 목록이 같고,
`dropped_bucket_count`가 0과 0이고, `source_candles` 결과(1,843,200개)가 같다.

A1의 62는 F21의 일시적인 catalog 잠금이다. 같은 일을 쉬지 않는 표본으로 다시 잰 값(`<S>/probe_peak.py`, 7일 구간 284개, 저장된 전체 기간):

| 판 | 표본 수 | 최댓값 | 61을 넘은 표본 |
|---|---|---|---|
| 새 연결의 첫 읽기 | 6,062 | 63 | 62가 10번, 63이 8번. 넘은 표본의 추가 잠금은 `pg_class`, `pg_attribute`, `pg_index` 가운데 하나와 그 인덱스 |
| 같은 연결의 두 번째 읽기 | 3,197 | 61 | 없음 |

### 7.5 1회차 조정에서 다시 잰 값(2026-12-18 01:55 UTC 이후)

| 측정 | 결과 | 파일(`<S>` 아래) |
|---|---|---|
| 데이터 상태(`r1/data_state.py`) | chunk 1,982개, 2021-07-01~2026-12-04, 압축되지 않은 chunk 0, 어긋난 chunk 0, 차원 간격 1일, 인덱스 3, chunk 표 쓰기 누적 0, `max_locks_per_transaction` 64(F23) | `r1/data_state_1.json` |
| TimescaleDB 작업과 최근 행(`r1/probe_jobs.py`) | 압축 job 1005, 보존 job 1007(F23). BTC 마지막 분 2026-12-03 23:59 | `r1/probe_jobs.out` |
| main 사본으로 돈 기준 실행(`ISSUE106_CODE_ROOT=<S>/main-54f86cf`, `macd-ema200-zero-line`, 4h, 2024-01-01~2024-03-01) | `reader.single_statement_reader`가 참이고 `data_feed_file`이 사본을 가리킨다. 해시 `53468a70…4702be`로 7.3절의 같은 설정(`short_main.json`)과 같다. runner 조회 한 문장 7,791개 | `r1/check_main_copy_short.json` |
| 고친 `feed_equivalence.py`(저장소 작업 트리는 아직 main 코드라 시험 대상은 원형, 기준은 사본에서 읽은 main의 한 문장 reader) | A1 284문장 최댓값 61(표본이 붙은 문장 124), A2 285문장 61(91), A3 284문장 61(92), B의 한 문장 10,131개(1), 행, 4h 봉, `dropped_bucket_count`(0과 0), `source_candles`(1,843,200개) 모두 같다 | `r1/feed_equivalence_r1.json` |
| 고친 `read_windows`(5.1절)와 측정에 쓴 원형 `windows`의 비교(`r1/check_read_windows.py`) | 무작위 범위 20,000개에서 같은 구간을 낸다. 구간 수 식, 구간 사이 경계의 자정, 구간마다 UTC 날짜 7개 이하가 성립한다. `datetime.max` 3일 앞에서 원형은 `OverflowError`, 고친 함수는 정상이다. | `r1/check_read_windows.out` |

## 8. 시험 계획

### 8.1 새 시험

새 파일 둘을 둔다. 둘 다 PostgreSQL에 연결하지 않는다. 모든 새 시험은 strict mypy를 지나야 한다(F26).

두 파일은 HEAD에서도 수집되어야 한다. 8.3절의 "HEAD에서" 열은 시험마다의 결과를 적으므로, 파일이 HEAD에서 import 오류로 통째로 깨지면
그 열이 틀린다. 그래서 새 이름(`read_windows`, `_EARLIEST_CHUNK_SQL`, `BoundedHistory`, `_clock_history`)은 모듈 맨 위에서 import하지 않고
시험 함수 안에서 모듈 속성(`data_feed.read_windows`, `runner._clock_history` 등)으로 쓴다. 시험 도구는 문장을 상수가 아니라 SQL 글자로
알아본다.

수집만으로는 모자란다. 8.3절이 HEAD에서 "실패"로 적은 시험은 그 열에 적은 까닭의 단언에서 실패해야 하고, "통과"로 적은 단언은 HEAD에서
실제로 평가되어야 한다(15절 B6, 16절). 그래서 규칙 넷을 더 둔다.

- 새 이름으로 기대값을 만들지 않는다. 문장의 기대 구간과 기대 호출은 시험이 문자 그대로 적은 datetime이다(아래 `W20`, `W20_ALL`, R13의
  일곱 문장, R14의 두 호출과 네 문장). 결과의 기대값은 기존 이름으로만 만든다: 재표본 결과는 `core_lib.candles.resample_confirmed_ohlcv`
  (기존)로 같은 stub 행을 한 번에 재표본한 값이고, `source_candles` 결과는 stub 행마다 시험이 직접 만든 `Candle`의 튜플이다. 시험 대상
  feed로 기대값을 만들지 않는다. `data_feed.read_windows`를 부르는 시험은 그 함수 자체를 시험하는 N1~N4뿐이다. 새 함수를 직접 부르는
  N1~N4(`data_feed.read_windows`)와 R1~R4(`runner._clock_history`)는 HEAD에서 `AttributeError`로 실패하고, 그것이 8.3절이 적은 까닭(함수
  없음)이다. 가짜 feed와 stub은 새 Protocol(`BoundedHistory`)을 상속하지 않는 보통 클래스로 둔다. `BoundedHistory`는 `runtime_checkable`
  이라 `limit_history`를 가진 모양만으로 맞고, 모듈 맨 위에서 상속하면 HEAD에서 수집이 깨진다.
- 한 시험 안에서는 HEAD에서도 지나는 단언(결과, 오류, catalog 호출, 전제 확인)을 앞에 두고 HEAD에서 깨지는 단언(문장 기록, 새 동작)을
  맨 뒤에 둔다. 순서가 결과에 걸리는 시험(N5, N6, N7, N9, N12, R5, R6, R13, R14)은 아래 표에 순서를 적는다.
- 기록은 기대값과 같은 형으로 모아 견준다. `W20`, `W20_ALL`, R13과 R14의 기대값은 튜플이고, Python에서 `list`와 `tuple`은 원소가
  같아도 `==`가 거짓이다. 그래서 받은 1분 문장의 구간은
  `tuple(params[2:] for query, params in 기록 if "public.ohlcv_futures" in query and len(params) == 4)`처럼 튜플로 모아(펀딩 문장도
  매개변수가 넷이라 SQL 글자로 가른다) `W20`과 견주고, 문장 전체를 견줄 때는 문장마다 `params`(chunk 목록 조회는 SQL 글자로
  알아보아 문자열 표지 `"chunks"`)를 튜플로 모은다. `_source_cache`의 값은 HEAD(`data_feed.py` 187~198행)와 바뀐 뒤(`_read_minutes`)
  모두 행 튜플의 튜플이므로 `tuple(행)`과 견준다.
- 오류 문구는 HEAD와 바뀐 뒤에 같은 고정 문자열이므로 문구 전체로 단언한다(`clock.py` 32, 45행, `data_feed.py` 237, 245, 260행,
  `engine.py` 507, 3108행, `core_lib/candles.py` 121행에서 `name`이 `volume`인 경우, `runner.py` 47행. N8의 새 문구도 5.1절의 고정
  문자열이다). 하나만 예외다. HEAD `runner._connection`의 키 누락 오류는 `f"env is missing PostgreSQL connection keys: {missing}"`
  (`runner.py` 43행)라 빠진 키 목록이 뒤에 붙으므로, R6은 그 문구를 접두어로만 맞춘다
  (`pytest.raises(ValueError, match=r"^env is missing PostgreSQL connection keys")`).

공통 시험 도구(두 파일이 각자 두거나 `tests/` 아래 도우미 모듈 하나에 둔다)

| 이름 | 정의 |
|---|---|
| 메모리 표 stub `MinuteTable` | `ReadConnection`을 따르는 연결. 종목별 1분 행(8열 튜플, OHLCV는 `Decimal`)을 갖고, 받은 문장을 `(query, params)`로 기록한다. SQL 글자에 `timescaledb_information.chunks`가 든 문장(chunk 목록 조회)에는 첫 행 날짜의 UTC 자정을(행이 없으면 `(None,)`), 4매개변수 1분 문장에는 그 종목의 `시작 ≤ time < 끝`인 행을 시간 순으로, 3매개변수 `time < %s` 문장에는 `time < 끝`인 행을 시간 순으로 돌려준다(HEAD에서도 같은 시험을 돌릴 수 있게 한다). 펀딩 문장에는 행을 주지 않고, mark price 문장에는 `at` 이하 마지막 1분 행의 종가를 준다(`SyntheticFeed.funding`, `mark_price`와 같은 규칙). `test_candle_read_windows.py`의 stub은 1분 문장을 매개변수 수가 아니라 받은 SQL 글자로 답한다: 글자에 나오는 `time <연산자> %s` 술어마다 순서대로 그 매개변수를 적용하고, 문장이 `ORDER BY time`으로 끝날 때만 시간 순으로, 아니면 역순으로 돌려준다. 그래서 실제 SQL의 `<`를 `<=`로, `>=`를 `>`로 바꾸거나 `ORDER BY time`을 지우면 N5, N6, N9, N11, N12 가운데 일부가 실패한다(Codex 코드 검토 1회차 Non-blocking). |
| 20일 경계 자료 `W20` | 1분 행: 종목 `BTCUSDT`, 거래소 `binance`, 2026-01-01 00:00 UTC부터 2026-01-21 00:00 UTC 전까지 28,800행. 하한(또는 `source_candles`의 시작) `L = 2026-01-01 05:30 UTC`, 끝 `U = 2026-01-21 00:00 UTC`. 하한 있는 조회와 `source_candles(BTCUSDT, L, U)`의 기대 구간은 문자 그대로 `W20 = ((01-01 05:30, 01-08 00:00), (01-08 00:00, 01-15 00:00), (01-15 00:00, 01-21 00:00))`(모두 2026년, UTC)다. 하한 없는 조회는 chunk 목록 조회가 첫 행 날짜의 자정 01-01 00:00을 주므로 `W20_ALL = ((01-01 00:00, 01-08 00:00), (01-08 00:00, 01-15 00:00), (01-15 00:00, 01-21 00:00))`다. HEAD는 같은 요청을 한 문장(`[L, U)`, 또는 하한 없이 `time < U`)으로 읽는다. |
| 합성 경로 | `backtest_service.diagnostics.synthetic_dry_run`의 `synthetic_hourly_candles()`와 `minute_candles()`로 만든 1분 행(2025-12-18 17:00부터 560시간), `run_config()`의 1h 설정(평가 240시간), `manager()`. |
| catalog | `cast(BacktestCatalogStore, MemoryCatalog())`. `_engine`은 catalog를 `CatalogStore`를 받는 Engine에 넘기기만 하므로(F26) 이 cast는 실제 형과 어긋나지 않는다. `_engine`의 형 주석을 넓히는 안은 runner의 시그니처를 바꾸므로 고르지 않는다. 호출 수를 세는 시험은 `MemoryCatalog`를 상속한 spy를 같은 방법으로 넘긴다. |
| 기준 Engine | 같은 `MinuteTable`로 만든 `BacktestDataFeed`(필요하면 같은 decorator)에서 하한 없이 읽은 목록으로 `BacktestClock.from_candles`를 만들고, 새 `MemoryCatalog`와 같은 manager로 만든 Engine. 지금 runner가 만드는 일정과 같은 일정을 쓴다. Evidence 해시는 run_id와 무관하다(`test_engine_hash_parity_uses_different_catalog_run_ids`). |

`services/backtest-service/tests/test_candle_read_windows.py`(신규)

| # | 시험 | 단언 |
|---|---|---|
| N1 | `test_read_windows_cover_the_range_without_gap_or_overlap` | `lower`의 시각 00:00, 00:01, 12:00, 23:59와 길이 1분, 1일, 7일 − 1분, 7일, 7일 + 1분, 20일, 1,982일의 모든 조합에서 첫 시작이 `lower`, 마지막 끝이 `upper`, 각 끝이 다음 시작과 같고, 각 구간이 비어 있지 않다. |
| N2 | `test_read_windows_touch_at_most_seven_utc_days_and_cut_at_midnight` | 같은 조합에서 기대 구간 수 `ceil((upper − d0) / 7일)`(`d0`은 `lower`의 UTC 날짜 자정)을 `read_windows` 없이 먼저 셈한다. 돌아온 구간이 몇 개든 모든 구간이 UTC이고 닿는 UTC 날짜 수(시작의 날짜부터 `끝 − 1마이크로초`의 날짜까지)가 7 이하이며, 구간 사이의 경계(앞 구간의 끝이자 다음 구간의 시작)가 모두 UTC 자정이고, 구간 수가 그 기대 수와 같다. 기대 수가 1인 조합(예: 00:01부터 1분)은 구간이 `(lower, upper)` 하나인지도 본다. 구간이 하나로 돌아왔다고 검사를 건너뛰지 않으므로, 경과 7일을 안전하다고 보는 회귀(00:01부터 7일을 구간 하나로 읽어 8개의 UTC 날짜에 닿는다)가 날짜 수와 구간 수 단언에서 실패한다(Codex 코드 검토 1회차 Blocking 1). |
| N3 | `test_read_windows_are_empty_for_an_empty_range_and_safe_near_the_maximum` | `lower == upper`와 `lower > upper`에서 빈 튜플이다. `upper = datetime.max`(UTC)이고 `lower`가 그 3일 전이면 `OverflowError` 없이 구간 하나 `(lower, upper)`이고, 30일 전이면 구간 5개이며 마지막 끝이 `upper`다. |
| N4 | `test_read_windows_cut_at_utc_midnight_for_other_offsets` | `+09:00`으로 준 `lower`도 UTC 자정에서 자른다. timezone 없는 값은 `ValueError`다. |
| N5 | `test_split_floored_read_equals_one_read` | 매개변수의 `[시작, 끝)`로 거르는 stub(하한 없는 3매개변수 문장이 오면 실패한다)에 `W20`의 행을 두고, 두 자르는 시각(01-08 00:00, 01-15 00:00)의 바로 앞, 그 시각, 바로 뒤의 분을 일부 뺀다. `limit_history(L)` 뒤 `candles(BTCUSDT, "1m", U)`와 `candles(BTCUSDT, "4h", U)`. 기대값은 `[L, U)`의 stub 행 `rows`(시간 순)를 `resample_confirmed_ohlcv(rows, symbol="BTCUSDT", exchange="binance", timeframe=…, boundary=U)`로 1m와 4h에 대해 한 번씩 재표본한 값이다. 단언 순서: (1) 두 결과가 각 재표본의 `list(candles)`와 같고, `_source_cache[("BTCUSDT", U, L)] == tuple(rows)`이고, `dropped_bucket_count`가 두 재표본의 `dropped_bucket_count` 합과 같고, 경고가 버린 봉이 있는 재표본마다 `discarded {수} incomplete OHLCV bucket(s) for BTCUSDT {시간봉} through {U.isoformat()}`이다(HEAD에서도 지난다). (2) 받은 1분 문장의 구간 튜플(8.1절 머리의 모으는 방법)이 `W20`과 같다(HEAD는 `((L, U),)` 하나라 여기서 실패한다). |
| N6 | `test_unbounded_read_starts_at_the_earliest_chunk` | `W20`의 행을 가진 `MinuteTable`(chunk 목록 조회에 01-01 00:00을 준다), 하한 없이 `candles(BTCUSDT, "4h", U)`. 단언 순서: (1) 결과가 `U` 전의 모든 stub 행을 `resample_confirmed_ohlcv`로 4h에 대해 한 번에 재표본한 `list(candles)`와 같다(HEAD에서도 지난다). (2) 첫 문장의 SQL 글자에 `timescaledb_information.chunks`가 들고 매개변수가 빈 튜플이다(HEAD는 3매개변수 `time < %s` 문장 하나를 내므로 여기서 실패한다). (3) 그다음 1분 문장의 구간 튜플이 `W20_ALL`과 같다. |
| N7 | `test_unbounded_read_without_chunks_returns_nothing` | stub이 chunk 목록 조회에 `(None,)`을 주거나 행을 주지 않고 1분 행도 없다. 단언 순서: (1) 하한 없는 `candles`가 빈 목록이다(HEAD에서도 지난다). (2) 받은 문장이 SQL 글자로 알아본 chunk 목록 조회 하나뿐이다(HEAD는 3매개변수 문장 하나라 여기서 실패한다). |
| N8 | `test_earliest_stored_rejects_a_non_datetime` | stub이 chunk 목록 조회(SQL 글자로 알아본다)에만 `("x",)`를 주고 다른 문장에는 정상 행을 주면, 하한 없는 `candles`가 `TypeError("timescaledb_information.chunks.range_start must be datetime")`를 낸다. 문구까지 단언하므로 다른 까닭의 `TypeError`로는 통과하지 않는다. HEAD는 chunk 목록 조회를 내지 않으므로 실패한다. |
| N9 | `test_split_source_candles_equal_one_read` | `W20`의 행으로 `source_candles(BTCUSDT, L, U)`. 기대값은 `[L, U)`의 stub 행마다 시험이 직접 만든 `Candle`(`symbol="BTCUSDT"`, `exchange="binance"`, `timeframe="1m"`, `open_time` = 행 시각, `close_time` = 행 시각 + 1분, 가격, 거래량, `quote_volume`은 `float`, `trade_count`는 `int`. `_build_candle` 263~299행이 행 하나에 하는 변환과 같다)의 튜플이다. 단언 순서: (1) 결과가 그 튜플과 같다(구간 경계의 분이 한 번씩, HEAD에서도 지난다). (2) 받은 1분 문장의 구간 튜플이 `W20`과 같다(HEAD는 `((L, U),)` 하나라 여기서 실패한다). |
| N10 | `test_source_candles_reject_a_minute_repeated_across_windows` | `W20`의 행과 범위 `[L, U)`에서 각 문장을 닫힌 범위 `[시작, 끝]`로 걸러 경계의 분을 앞뒤 두 구간에 다 돌려주는 stub이면 `ValueError("1m origin timestamps must be strictly increasing")`다. 나눈 결과를 이어 붙인 뒤에도 기존 엄격 증가 검사가 구간 경계를 건너 적용된다는 것을 지킨다. HEAD에서는 문장이 하나라 겹치는 분이 생기지 않으므로 이 시험이 실패한다(새 동작의 시험이다). |
| N11 | `test_cached_series_issue_no_statement_and_a_new_floor_reads_again` | 같은 요청을 두 번 하면 둘째는 문장을 내지 않고, `limit_history`로 하한을 바꾸면 다시 읽는다. |
| N12 | `test_a_failed_window_caches_nothing_and_a_retry_reads_every_window` | `W20`의 행으로, 받은 4매개변수 1분 문장 가운데 둘째에서 한 번만 예외를 내는 stub(몇 번째 문장인지로 정하므로 새 이름을 쓰지 않는다). 단언 순서: (1) `limit_history(L)` 뒤 `candles(BTCUSDT, "4h", U)`가 그 예외를 그대로 올린다(HEAD는 문장이 하나라 둘째 문장이 없고 예외가 나지 않으므로 여기서 실패한다). (2) 같은 요청을 다시 하면 그 뒤에 받은 1분 문장의 구간 튜플이 `W20`과 같고(첫 구간부터 모두 다시 읽었다) 결과가 N5와 같은 방법으로 만든 4h 기대값과 같다(첫 시도의 행이 캐시에 남지 않았다). (3) 새 stub으로 `source_candles(BTCUSDT, L, U)`를 같은 방식으로 한 번 실패시킨 뒤 다시 부르면 그 뒤에 받은 1분 문장의 구간 튜플이 `W20`과 같고 결과가 N9의 기대값과 같다. |
| N13 | `test_source_candles_reject_a_non_positive_range_without_a_statement` | `range_start == range_end`와 `range_start > range_end`에서 `ValueError("source validation range must be positive")`이고 stub이 받은 문장이 0개다(`read_windows`가 빈 튜플을 내도 기존 검사가 먼저 막는다). |
| N14 | `test_source_candles_reject_an_invalid_row_from_a_later_window` | `W20`의 범위 `[L, U)`에서 둘째 구간 안의 한 분(예: 2026-01-10 12:00)을 7열 행으로 돌려주는 stub이면 `TypeError("ohlcv_futures source value query returned invalid rows")`다. 그 분이 어느 문장에 들든 같으므로 HEAD에서도 통과한다. |

`services/backtest-service/tests/test_runner_clock_read.py`(신규)

| # | 시험 | 단언 |
|---|---|---|
| R1 | `test_clock_history_reads_from_start_then_releases` | 호출을 기록하는 가짜 `BoundedHistory` feed(`limit_history`와 `candles`를 가진 보통 클래스이고 Protocol을 상속하지 않는다, 8.1절 머리), `start = 2025-01-01T00:00Z`, 4h. 호출 순서가 `limit_history(config.start)`, `candles(symbol, 4h, end)`, `limit_history(None)`이고 그 결과를 돌려준다. |
| R2 | `test_clock_history_releases_the_floor_when_the_read_fails` | `candles`가 예외를 내면 `limit_history(None)`이 불리고 예외가 그대로 올라온다. |
| R3 | `test_clock_history_reads_without_a_floor_when_the_period_has_no_candle` | 하한 조회가 빈 목록이면 `limit_history(None)` 뒤 `candles`를 한 번 더 부르고 그 결과를 돌려준다. 두 번째도 비면 빈 목록이다. |
| R4 | `test_clock_history_reads_once_without_a_floor_for_an_unbounded_feed` | `limit_history`가 없는 feed에는 `candles` 한 번만 부른다. |
| R5 | `test_engine_clock_contains_every_evaluation_instant` | 합성 경로의 `MinuteTable`을 `runner._engine(config, {}, evidence=BacktestEvidenceSink(tmp_path), crypto_connection=stub, signal_connection=stub, catalog=cast(BacktestCatalogStore, MemoryCatalog()), manager_factory=lambda _: manager())`에 넘기고, `_engine`이 돌아온 직후 stub 기록의 길이를 적는다. (a) 그 길이까지의 기록에 3매개변수 문장이 없고 첫 1분 문장의 시작이 `config.start`다. (b) `_engine`이 돌아온 뒤 feed의 하한이 `None`이다. (c) 같은 행을 가진 다른 `MinuteTable` 위의 `BacktestDataFeed`(기존)에서 Engine의 하한(`start − span`)과 하한 없음으로 읽은 평가 봉의 모든 `open_time`과 `close_time`이 시계 일정에 들고 일정의 첫 시각이 첫 평가 봉의 `open_time` 이하다. 정각 시작, 정각이 아닌 시작, 첫 봉이 결측인 경우, `build_harness` 기간 안의 하위 기간을 매개변수로 둔다. 단언 순서는 (b), (c), (a)다. HEAD에서 (b)와 (c)가 실제로 지나고 (a)에서 실패한다. |
| R6 | `test_read_only_connections_disable_prepared_statements` | `runner.psycopg.connect`를 가짜로 바꾼다. 가짜가 돌려주는 연결은 psycopg처럼 `prepare_threshold = 5`로 시작한다(그래야 HEAD에서 실패한다). `read_only=True`이면 `autocommit=True`와 `prepare_threshold is None`, `read_only=False`이면 `autocommit=False`이고 `prepare_threshold`를 건드리지 않음을 본다. 키가 빠진 env는 `ValueError`이고 문구가 `env is missing PostgreSQL connection keys`로 시작한다(접두어 일치 `match=r"^env is missing PostgreSQL connection keys"`. HEAD와 바뀐 뒤 모두 `: ['PGHOST', …]`처럼 빠진 키 목록을 뒤에 붙인다, `runner.py` 43행). 정수가 아닌 `PGPORT`는 `ValueError("env.PGPORT must be an integer")`(문구 전체)이고 두 경우 모두 가짜 `connect`가 불리지 않는다. 단언 순서: 키가 빠진 env, 정수가 아닌 `PGPORT`, `read_only=False`, 마지막으로 `read_only=True`. HEAD에서 깨지는 것은 맨 끝의 `prepare_threshold is None` 하나다. |
| R7 | `test_engine_without_stored_rows_reports_an_empty_schedule` | chunk 목록 조회가 `(None,)`이고 행이 없는 stub으로 `runner._engine`을 부르면 `ValueError("simulation schedule must not be empty")`다. HEAD에서도 같은 오류다(지금 동작을 지키는 시험). |
| R8 | `test_engine_rejects_a_run_that_starts_before_the_clock` | 합성 경로의 `MinuteTable`로 `base_config = run_config()`에서 `start`만 `BASE + 1시간`(2026-01-01 02:00 UTC)으로 바꾼 설정의 `_engine(base_config)`를 만들고, 그 Engine으로 바꾸지 않은 `run_config()`(시작 `BASE`)를 `engine.run`에 넘기면 `ValueError("Clock schedule does not contain the required candle instant")`다. 돌리는 설정을 R10이 끝까지 도는 것으로 보인 `run_config()` 그대로 두므로 warm-up 부족 같은 다른 오류가 먼저 나지 않는다. 두 시작이 시간봉 경계라 기록 단계의 정렬 검사도 지난다. 6.3절의 조건을 어기면 조용히 결과가 바뀌지 않고 오류로 끝난다는 것을 지킨다. |
| R9 | `test_runner_floor_validates_only_rows_the_engine_reads` | 3.1절의 표를 고정한다. 합성 경로의 행에 `NULL` 거래량 행 하나를 더한 세 경우이고, 각 경우를 매개변수(`before-the-engine-floor`, `in-warm-up`, `in-period`)로 따로 돌려 한 경우의 실패가 다른 경우의 평가를 막지 않게 한다(Codex 코드 검토 1회차 Blocking 2). (1) 2020-01-01 00:00(어떤 Engine 하한보다 이르다): `_engine`과 `engine.run`이 예외 없이 끝나고, `_engine`이 돌아온 뒤 Engine이 낸 문장에 chunk 목록 조회가 없다(Engine이 하한을 풀지 않았다는 전제 확인). (2) `config.start − 1시간`(Engine 하한과 시작 사이): `_engine`은 돌아오고, `engine.run`이 `TypeError("volume must be returned as Decimal")`를 내며, catalog spy의 `reconcile_orphaned`가 1번, `register`가 0번 불렸다. (3) `config.start + 1시간`: `_engine`이 같은 `TypeError`를 낸다. |
| R10 | `test_runner_built_engine_runs_to_completion_with_the_bounded_clock` | 합성 경로에서 `runner._engine`으로 만든 Engine의 `run`이 `integrity_status == "passed"`로 끝나고, Evidence 해시가 기준 Engine의 해시와 같다. 둘째 매개변수 경우: `supported_timeframes = ["1m"]`인 시험용 전략(`test_engine_and_harness.py`의 fixture 전략처럼 metadata만 바꾼 것)으로 `timeframe = "1m"`, 평가 6시간인 실행이 같은 단언을 지난다. |
| R11 | `test_runner_built_engine_runs_a_declared_gap_feed_to_completion` | R10의 1h 설정에 평가 기간 안의 연속된 두 시간 `G = BASE + 100시간`과 `G + 1시간`의 모든 분을 빼는 `DeclaredGapFeed` decorator를 주고 `runner._engine`이 돌아온 직후 stub 기록을 따로 둔다. 단언 순서: (1) 끝까지 돌아 `integrity_status == "passed"`이고, 같은 decorator를 씌운 기준 Engine과 Evidence 해시가 같다. (2) 시계 일정에 `G`와 `G + 2시간`이 있고 두 빠진 시간 사이의 `G + 1시간`은 없다(일정이 decorator를 지난 계열로 만들어졌다). (3) `_engine` 뒤의 첫 1분 문장의 시작이 Engine 하한 `config.start − 84시간`이다(Engine의 하한이 decorator를 지나 전달되었다). 여기까지는 HEAD에서도 지난다. (4) `_engine`까지의 기록에 3매개변수 문장이 없고 첫 1분 문장의 시작이 `config.start`다(runner의 하한이 decorator를 지나 전달되었다. HEAD는 3매개변수 문장으로 하한 없이 읽으므로 여기서 실패한다)(Codex 코드 검토 1회차 Non-blocking). |
| R12 | `test_engine_reports_an_exhausted_schedule_for_a_later_end` | 합성 경로의 1분 행은 2026-01-11 01:00 UTC 전에서 끝나고(마지막 행은 00:59에 열린다), `run_config()`의 `end`가 바로 그 01:00이다. `base_config = run_config()`에서 `end`만 한 봉 이른 2026-01-11 00:00으로 바꾼 설정의 `_engine(base_config)`를 만들고, 그 Engine으로 바꾸지 않은 `run_config()`를 `engine.run`에 넘긴다. 두 `end`가 모두 시간봉 경계이고 마지막 봉 `[00:00, 01:00)`의 1분 행 60개가 모두 있으므로, `Engine.run`이 시계를 움직이기 전에 하는 기록과 검사(`catalog.register` 566행, `_record_source_snapshots` 570행, 루프는 574행부터)를 지나 평가 봉 240개로 루프에 들어간다. 마지막 봉의 `_move_clock(00:00)`까지는 일정 안이고 `_move_clock(01:00)`에서 `StopIteration("simulation schedule is exhausted")`다. HEAD에서도 일정이 00:00에서 끝나므로 같다(지금 동작을 지키는 시험). |
| R13 | `test_empty_bounded_read_reaches_the_engine_error_with_older_history` | 합성 경로의 1분 행 가운데 `time < BASE`(2026-01-01 01:00 UTC)인 것만 둔 `MinuteTable`(warm-up 320시간은 모두 있고, chunk 목록 조회에 첫 행 날짜의 자정 2025-12-18 00:00을 준다), 설정은 `run_config()`(시작 `BASE`, 끝 2026-01-11 01:00). `_engine`이 예외 없이 돌아오면(runner가 하한 없이 다시 읽었다) 그때까지의 stub 기록 길이를 적는다. 단언 순서: (1) `engine.run`이 `ValueError("evaluation period contains no confirmed candles")`를 내고, catalog spy의 `reconcile_orphaned`가 1번, `register`가 0번 불렸다(HEAD에서도 지난다). (2) `_engine`이 돌아올 때까지 받은 문장을 문장마다 `params`(chunk 목록 조회는 SQL 글자로 알아보고 매개변수가 `()`임을 확인한 뒤 표지 `"chunks"`)로 바꾼 튜플이 문자 그대로 적은 일곱 원소의 튜플 `(("BTCUSDT", "binance", 2026-01-01 01:00, 2026-01-08 00:00), ("BTCUSDT", "binance", 2026-01-08 00:00, 2026-01-11 01:00), "chunks", ("BTCUSDT", "binance", 2025-12-18 00:00, 2025-12-25 00:00), ("BTCUSDT", "binance", 2025-12-25 00:00, 2026-01-01 00:00), ("BTCUSDT", "binance", 2026-01-01 00:00, 2026-01-08 00:00), ("BTCUSDT", "binance", 2026-01-08 00:00, 2026-01-11 01:00))`(모두 UTC)와 같다. HEAD는 `(("BTCUSDT", "binance", 2026-01-11 01:00),)` 하나라 여기서 실패한다. |
| R14 | `test_split_reads_pass_primary_and_reference_origin_validation` | 고정 자료와 설정(기록 범위가 문자 그대로 정해지도록 모두 적는다). `MinuteTable`: 두 종목 `BTCUSDT`, `ETHUSDT`의 1분 행이 2026-01-06 00:00부터 2026-01-18 00:00 전까지 빠짐없이 있다(종목마다 17,280행). 지표와 전략: `test_engine_and_harness.py`의 짝 지표 fixture를 본뜬다. 지표는 `_PAIRED_PROBE_SPEC`(470~484행: `needs_reference_series`, `min_history` 2)이고, `_run_paired_fixture`(3544행)처럼 `engine_module`과 `evidence_sink_module`의 `DEFAULT_REGISTRY`를 그 지표가 든 registry로 바꾼다. 전략은 `_PairedStrategy`(495~512행: `PAIRED_PROBE`를 4h로 요구, 1h, 신호 없음)와 같되 metadata의 `min_history`를 20으로 둔 시험용 전략이다. 설정은 그 파일의 `_config()`(1179행: 1h, futures, 자금 관리 기본값 `manual`)에서 `strategy_id`, `reference_symbol = "ETHUSDT"`, `start = 2026-01-10 00:00 UTC`, `end = 2026-01-18 00:00 UTC`(평가 8일, 1h와 4h의 경계)만 바꾼다. 이 자료로 `runner._engine`의 Engine을 돌린다. 기록 범위가 정해지는 까닭: stream별 warm-up은 `(BTCUSDT, 1h)` 20(전략 metadata의 `min_history` 20이다. 이 시험용 전략은 legacy `TradingSignal` 경로이고 정책 지원을 선언하지 않으므로 기본 `manual`이 ATR 요구를 더하지 않는다. 더하더라도 14라 20이 더 크다. Codex 5회차의 정정), `(BTCUSDT, 4h)`와 `(ETHUSDT, 4h)` 2다(`Engine._warmups_by_stream` 1930~1952행). Engine은 preload를 그 수만큼만 남기므로(`engine.py` 489~492행) 주 종목 원본 조회는 `[min(start − 20시간, start − 8시간), end) = [2026-01-09 04:00, 2026-01-18 00:00)`(`_record_source_snapshots` 2506~2509행, `_validate_minute_origin` 2789~2793행)이고, reference 원본 조회는 `[start − 8시간, _last_closed_boundary("4h", end)) = [2026-01-09 16:00, 2026-01-18 00:00)`이다(`_record_reference_source_snapshots` 2591~2605행). Engine의 하한은 `start − 80시간 = 2026-01-06 16:00`(`_warmup_span` 2008~2014행, 계수 4)이고 그 뒤로 warm-up이 모자라지 않으므로 Engine은 하한을 풀지 않는다. 문장을 SQL 글자로 원본 조회에 붙이지 않는다: `_SOURCE_CANDLES_SQL is _CANDLES_SINCE_SQL`이라(F10) 같은 기록 안에서 Engine의 하한 있는 캔들 조회와 글자로 갈리지 않는다. 대신 `monkeypatch.setattr(BacktestDataFeed, "source_candles", 감싸개)`로, 감싸개가 원래 메서드를 부르기 전후의 `MinuteTable` 기록 길이를 재어 호출마다 `(symbol, range_start, range_end, 그 호출 동안 받은 문장들)`을 적는다(Engine의 `_SourceOrigin` 검사는 클래스 속성을 보므로 그대로 지난다). 단언 순서(HEAD에서도 지나는 것을 앞에 둔다): (1) `integrity_status == "passed"`. (2) `SOURCE_DATA_SNAPSHOT`에 기록된 원본 행 수와 타임스탬프 해시가 시험이 stub 행에서 따로 셈한 값과 같다. (3) 적힌 호출의 `(symbol, range_start, range_end)` 튜플이 문자 그대로 `(("BTCUSDT", 2026-01-09 04:00, 2026-01-18 00:00), ("ETHUSDT", 2026-01-09 16:00, 2026-01-18 00:00))`(UTC)와 같다. (4) 호출마다 `range_end − (range_start의 UTC 날짜 자정) > 7일`이다(두 호출 모두 9일). datetime 산술만 쓰는 전제 확인이라, 자료를 바꾸었을 때 시험이 구간 하나로 공허하게 통과하지 않게 한다. 여기까지는 HEAD에서도 지난다. (5) 호출마다 그 호출 동안 받은 문장이 둘 이상이다. HEAD는 호출마다 하나라 여기서 실패한다. (6) 호출마다 그 호출 동안 받은 문장의 `params` 튜플이 문자 그대로 적은 값과 같다. 주 종목은 `(("BTCUSDT", "binance", 2026-01-09 04:00, 2026-01-16 00:00), ("BTCUSDT", "binance", 2026-01-16 00:00, 2026-01-18 00:00))`, reference는 `(("ETHUSDT", "binance", 2026-01-09 16:00, 2026-01-16 00:00), ("ETHUSDT", "binance", 2026-01-16 00:00, 2026-01-18 00:00))`(UTC)다. 첫 구간은 자정이 아닌 시각에서 시작해 자정에서 잘리고, 둘째 구간은 `end`에서 끝난다. 이 시험은 새 이름을 부르지 않는다. (1)~(4)가 HEAD에서 지나고 HEAD가 호출마다 문장 하나를 내며 (3)과 (6)의 값이 5.1절 규칙과 같다는 것은 `<S>/r1/check_r14_head.py`로 확인했다(16절). |
| H1 | `test_build_harness_runs_grid_walk_forward_and_is_oos_on_the_bounded_clock` | `runner._connection`을 `contextlib.nullcontext(MinuteTable)`을 돌려주는 가짜로, `runner.BacktestCatalogStore`를 `MemoryCatalog`를 돌려주는 가짜로 바꾸고 `runner.build_harness(config, prereg, evidence_root=tmp_path, env={}, seed=7, manager_factory=lambda _: manager())`를 연다. 격자(`run_name`과 `sweep.fold_label`만 다른 두 칸, web-api `_prepare_sweep`처럼)의 `sweep`, `walk_forward(config, 2)`, `is_oos(config, 0.5)`를 부른다. 공개 메서드의 반환값만으로는 모자란다: `sweep`은 `list[RunResult]`를 돌려주지만 `walk_forward`와 `is_oos`는 집계 사전(run_id, 기간, `pf`, 열화 값, `passed`)만 돌려주고 run별 Evidence 해시, 거래 수, integrity 상태를 담지 않는다(`harness.py` `is_oos` 63~110행, `walk_forward` 112~129행, `_run_walk_forward` 131~182행). 그래서 run별 결과를 따로 모은다. `Harness`를 상속해 `sweep`이 부모의 결과를 목록에 덧붙이고 그대로 돌려주는 `RecordingHarness`를 두고, `monkeypatch.setattr(runner, "Harness", RecordingHarness)`로 바꾼다. `build_harness`는 부를 때 모듈 전역 `Harness`를 찾고(`runner.py` 26행 import, 172행 `yield Harness(...)`), `is_oos`와 `_run_walk_forward`는 안에서 `self.sweep`을 부르므로(`harness.py` 72, 154행) 세 방식의 모든 run이 모인다. 기준은 기준 Engine을 만드는 `engine_factory`와 새 `MemoryCatalog`로 직접 만든 `RecordingHarness(catalog, engine_factory, seed=7)`에서 같은 세 호출을 한 것이다. 단언: 두 쪽에서 모은 run이 같은 수, 같은 순서이고 run마다 `evidence_hash`와 `metrics.trade_count`가 같으며 모두 `integrity_status == "passed"`다. 세 호출의 반환값(`sweep`은 `RunResult` 목록, 나머지 둘은 집계 사전)도 run_id가 든 키(`representative_run_id`, `in_sample_run_id`, `out_of_sample_run_id`, `folds[].run_id`, `RunResult.run_id`, `evidence_path`)를 빼고 같다. |

### 8.2 바뀌는 기존 시험

| 시험 | HEAD | 계획한 변경을 메모리에서 덮어씌운 결과(F20) | 바꾸는 내용 |
|---|---|---|---|
| `test_input_execution_adapters.py::test_data_feed_resamples_complete_1m_rows_and_enforces_up_to`(84~118행) | 통과 | 실패: `calls[0]`가 chunk 목록 조회라 `"public.ohlcv_futures" in query`가 거짓 | handler가 `_EARLIEST_CHUNK_SQL`에 `(base,)`를 주게 하고, `calls[0]`이 그 조회(`params == ()`), `calls[1]`이 `public.ohlcv_futures` 구간 조회(`params == ("BTCUSDT", "binance", base, base + 5분)`)임을 단언한다. 마지막 `len(connection.calls) == 1`은 2가 된다(둘째 요청은 문장을 내지 않는다는 뜻은 그대로). |
| 같은 파일의 `test_data_feed_discards_and_counts_absent_source_buckets`, `test_data_feed_delegates_resampling_to_the_shared_core_calculation`, `test_data_feed_rejects_present_but_incomplete_source_rows` | 통과 | 통과 | 바꾸지 않는다. stub이 모든 문장에 같은 행을 돌려주므로 chunk 목록 조회의 첫 값이 첫 분의 시각이 되고, 범위가 7일보다 짧아 구간 문장이 하나다. |
| `test_source_candles_use_an_independent_bounded_value_query`(236~251행) | 통과 | 통과 | 바꾸지 않는다. 2분 범위라 구간 문장 하나의 매개변수가 지금과 같다. |
| 그 밖의 `services` 시험 | 통과 | 바뀌는 코드에 닿지 않는다 | 바꾸지 않는다. Engine 시험과 골든 값은 `BacktestDataFeed`와 runner를 쓰지 않는다(6.2절). web-api 시험은 `run_backtest`와 `build_harness`를 가짜로 바꾼다(`services/web-api/tests/test_runs_api.py` 192, 235행, `test_p2b_api.py` 97, 185행). |
| `test_acceptance_e2e.py` `_connect`(74~84행), `test_integration_postgres_adapters.py` `_connect`(262~271행) | 이 이슈에서 돌리지 않는다(`-m acceptance`, `-m integration`) | 돌리지 않는다 | `autocommit=True, prepare_threshold=None`을 더한다(6.5절). QA에서는 ruff와 mypy만 이 변경을 본다. |

### 8.3 시험 계획 표(경로와 분기별)

"HEAD에서"는 같은 시험을 지금 코드에 돌렸을 때의 예상이다(두 새 파일이 HEAD에서도 수집된다는 8.1절의 규칙 아래). "통과"인 시험은
지금 동작과 같은 결과를 지키는 회귀 시험이다. 한 시험 안의 단언이 HEAD에서 갈리면(R5, R9) 단언마다 적는다. 2회차 조정에서 이 열의
"실패"를 모두 다시 따져, 실패의 근거가 HEAD 코드에 실제로 있는 것만 남겼다(14절 B6). 3회차 조정에서 "실패"마다 괄호에 HEAD가 처음
어기는 단언을 적고, 8.1절의 두 규칙(새 이름으로 기대값을 만들지 않는다, HEAD에서 깨지는 단언을 맨 뒤에 둔다)으로 그 단언보다 앞에서
`AttributeError`나 다른 실패가 나지 않게 했다(15절 B6). 4회차 조정에서 R14 (6)의 기대값도 문자 그대로로 바꾸어, 새 이름을 부르는 단언은
그 함수 자체의 시험(N1~N4, R1~R4)에만 남았다. 또 기록을 튜플로 모아 튜플 기대값과 견주고 R6의 키 누락 문구를 접두어로 맞추게 해, "통과"로
적은 단언이 형이나 문구 접미어 때문에 HEAD에서 깨지지 않게 했다(8.1절 머리, 16절). "함수 없음"은 새 함수를 부르는 단언에서 나는
`AttributeError`다.

| 경로 또는 분기 | 시험 | HEAD에서 | 변경 뒤 |
|---|---|---|---|
| 4.9절 읽기 전용이면 autocommit과 prepare 끄기 | R6 | 실패(맨 끝 단언 `prepare_threshold is None`: 5다. 앞의 키, 포트, `read_only=False`, autocommit 단언은 지난다) | 통과 |
| 4.9절 키 없음, 포트가 정수가 아님 | R6 | 통과(기존 분기. 지금은 시험이 없어 새로 지킨다. 키 누락은 접두어로 맞추므로 HEAD가 붙이는 키 목록에도 지난다) | 통과 |
| 4.2절과 4.5절 `BoundedHistory`인 feed: 하한, 읽기, 해제 | R1, R5(a)(b) | R1 실패(함수 없음). R5(a) 실패(runner가 3매개변수 문장으로 하한 없이 읽는다). R5(b) 통과: HEAD의 `_engine`은 `limit_history`를 부르지 않아 `_history_floor`가 처음 값 `None`(`data_feed.py` 140행) 그대로다. R5(b)는 바뀐 뒤 해제를 빠뜨리는 것(M15)을 잡는 단언이다. R5 시험 하나로는 단언 순서 (b), (c), (a)에 따라 (b)와 (c)가 지나고 (a)에서 실패한다. | 통과 |
| 4.2절과 4.5절 읽다가 예외 | R2 | 실패(함수 없음) | 통과 |
| 4.2절과 4.5절 하한 조회가 빔, 하한 없이 다시 읽음 | R3(함수), R13(Engine까지: 오류, `reconcile_orphaned` 1번, `register` 0번, 문장 순서) | R3 실패(함수 없음), R13 실패(마지막 단언: `_engine`까지의 문장이 3매개변수 문장 하나라 문자 그대로 적은 일곱 문장과 다르다. 앞의 오류와 catalog 호출 단언은 지난다) | 통과 |
| 4.2절과 4.5절 `BoundedHistory`가 아닌 feed | R4 | 실패(함수 없음) | 통과 |
| 4.2절과 4.5절 history가 빔, `simulation schedule must not be empty` | R7, R3의 두 번째 빈 결과 | R7 통과(같은 오류), R3 실패(함수 없음) | 통과 |
| 3.1절 runner 하한이 좁히는 행 검사(세 경우) | R9(경우마다 매개변수 하나) | `before-the-engine-floor`와 `in-warm-up` 실패(`_engine`에서 `TypeError`), `in-period` 통과 | 통과 |
| 4.3절과 4.10절 시계 걸음: 모든 목표가 일정에 있음, 첫 봉 | R5(c) | 통과(지금은 일정이 더 길다) | 통과 |
| 4.3절과 4.10절 시계 걸음이 끝까지 성공한다(1h, 1m) | R10 | 통과 | 통과 |
| 6.1절 `DeclaredGapFeed`를 씌운 실행이 끝까지 성공한다 | R11 | 실패(마지막 단언 (4): runner의 시계 조회가 3매개변수 문장이다. 앞의 integrity, 해시, 일정에서 빠진 시각, Engine 하한 단언은 지난다) | 통과 |
| 4.4절과 4.10절 일정에 없는 시각(run 설정의 `start`가 이르다) | R8. 단일 실행에서는 3.2절 정리 4에 따라 닿지 않는다. | 실패(지금은 저장된 처음부터 일정이 있어 이른 시작도 오류 없이 돈다) | 통과 |
| 4.4절과 4.10절 일정 끝(run 설정의 `end`가 늦다) | R12, 기존 `test_input_execution_adapters.py::test_clock_uses_only_its_strict_simulation_schedule`(327행) | 통과 | 통과 |
| 4.4절 `build_harness`의 격자, walk-forward, IS/OOS | H1 | 통과 | 통과 |
| 4.3절 Engine의 하한 있는 조회 | N5 | 실패(마지막 단언: 구간 튜플이 `((L, U),)` 하나라 `W20`과 다르다. 앞의 결과 단언은 지난다) | 통과 |
| 4.3절 하한 해제 뒤 조회(warm-up 부족, turtle 뒤 펀딩 준비) | N6, N7 | 실패(결과 단언 뒤의 문장 단언: HEAD는 chunk 목록 조회 없이 3매개변수 문장 하나를 낸다. 앞의 결과 단언은 지난다) | 통과 |
| 4.3절 같은 source 키의 1m 조회, 캐시 | N11, 기존 `test_data_feed_resamples_complete_1m_rows_and_enforces_up_to`의 둘째 요청 | 통과 | 통과 |
| 4.3절과 4.8절 주 종목 원본 대조 조회 | N9, R14 | N9 실패(마지막 단언: 구간 튜플이 `((L, U),)` 하나라 `W20`과 다르다. 앞의 결과 단언은 지난다). R14 실패(단언 (5): 호출마다 받은 문장이 하나다. 앞의 integrity, 원본 행 수, 타임스탬프 해시, 문자 그대로 적은 두 호출, 범위 전제 단언은 지난다. (6)의 기대값도 문자 그대로라 새 이름을 부르지 않는다. `<S>/r1/check_r14_head.py`로 확인했다) | 통과 |
| 4.3절 reference 종목 원본 조회(`_origin_facts`) | R14 | 실패(같은 단언 (5)) | 통과 |
| 4.8절 엄격 증가 검사(구간 경계를 건너서) | N10 | 실패(`pytest.raises`: 문장이 하나라 겹치는 분이 없어 예외가 나지 않는다) | 통과 |
| 4.8절 범위가 양이 아님 | N13 | 통과(기존 분기. 지금은 시험이 없어 새로 지킨다) | 통과 |
| 4.8절 행 모양이 틀림 | N14 | 통과(기존 분기. 지금은 시험이 없어 새로 지킨다) | 통과 |
| 4.6절 캐시 적중 두 갈래 | N11 | 통과 | 통과 |
| 4.6절 chunk 없음 | N7 | 실패(4.3절 줄과 같은 단언) | 통과 |
| 4.6절 결측 봉 경고와 `dropped_bucket_count` | N5, 기존 `test_data_feed_discards_and_counts_absent_source_buckets` | N5 실패(4.3절 줄과 같은 마지막 단언). 경고와 수의 단언은 그 앞에 있어 HEAD에서도 실제로 지난다. 기존 시험 통과 | 통과 |
| 4.6절 chunk 목록 값이 datetime이 아님 | N8 | 실패(`pytest.raises`: HEAD는 chunk 목록 조회를 내지 않아 `TypeError`가 나지 않는다) | 통과 |
| 4.7절 빈 범위, `datetime.max` 근처 | N3 | 실패(함수 없음: `data_feed.read_windows`) | 통과 |
| 4.7절 나누기 반복과 멈춤 | N1, N2, N4 | 실패(함수 없음: `data_feed.read_windows`) | 통과 |
| 4.7절 구간 문장 예외, 캐시에 남지 않음, 다시 부르면 모두 읽음 | N12 | 실패(첫 단언 `pytest.raises`: 문장이 하나라 둘째 문장이 없고 예외가 나지 않는다) | 통과 |
| 6.5절 시험 쪽 연결 도우미 둘 | 자동 시험 없음. 그 시험들은 이 이슈에서 돌지 않고, ruff와 mypy만 이 줄을 본다. | 해당 없음 | 해당 없음 |
| 3.3절 문장 하나의 잠금 (1)(2)(3) | 자동 시험 없음(DB가 있어야 한다). 8.4절 측정이 표본 최댓값(표본이 붙은 1분봉 문장이 1개 이상일 때만, `lock_gate`)과 data_state(전제 G와 구성)를 본다. 표본과 유한한 실행은 보편 상한을 증명하지 못한다(3.3절). | 해당 없음 | 측정 |
| 3.7절 Evidence 해시와 `SOURCE_DATA_SNAPSHOT` 그대로 | 실제 데이터는 8.4절의 비교. stub에서는 R10, R11, H1이 runner의 시계가 해시를 바꾸지 않음을 본다. | 해당 없음 | 측정 |
| 3.9절 전제 D | 자동 시험 없음. D 자체는 재지 않는다. 8.4절 2는 main과 브랜치의 Evidence 해시(그 안의 `SOURCE_DATA_SNAPSHOT`)가 같은지로 같은 입력을 보이고, 다르면 브랜치 뒤에 main을 한 번 더 돌려 브랜치가 그때의 main과 같은지를 본다. 그 재실행은 입력이 언제 바뀌었는지 정하지 못한다. | 해당 없음 | 측정 |

### 8.4 측정 확인(QA 뒤, 7단계 전후에 worker가 한다)

DB를 읽기만 하고 쓰지 않는다. `runner.run_backtest`와 web-api는 쓰지 않는다. catalog는 메모리이고 Evidence는 `<S>` 아래 임시 폴더에 쓰고
지운다.

기준(main)은 반드시 지금 main의 한 문장 reader로 돈다. `_CANDLES_SQL`을 지운 브랜치에서 1차 판 스크립트를 그대로 돌리면 `run_measure.py`의
`_kind`가 지운 상수를 읽다가 `AttributeError`로 멈추고, `feed_equivalence.py`의 "한 번에 읽은 쪽"도 브랜치의 reader가 되어 바뀐 reader를
자기 자신과 견주게 된다(13절 B1). 그래서 1회차 조정에서 둘을 고쳤다.

| 스크립트 | 고친 내용 |
|---|---|
| `<S>/run_measure.py` | 측정할 코드를 환경 변수 `ISSUE106_CODE_ROOT`(기본값 저장소 작업 트리)의 `services/{trading-plugins, core-lib, backtest-service}`에서 import한다. `web_api`(`.env`를 읽는 `_repository_env`)는 언제나 저장소의 것을 쓴다. 문장 종류를 상수의 동일성이 아니라 SQL 글자로 가른다(`timescaledb_information.chunks`, `time >= %s`의 유무). 보고서의 `reader`에 `data_feed_file`, `runner_file`, `single_statement_reader`를 적는다. `--variant runner`는 `--variant main`과 같은 뜻(그 코드의 `runner._engine`)이고, `--variant proto`는 main 코드에서만 돈다. 3회차 조정에서 잠금 집계를 고쳤다. 표본이 하나도 붙지 않은 문장은 최댓값이 없고(`null`) `unsampled`로 센다. 종류별 `max_peak_locks`는 표본이 붙은 문장만으로 내고, 그런 문장이 없으면 `null`이다(고치기 전에는 0에서 시작한 값이라 표본이 없어도 0으로 남았다). 보고서에 `lock_gate`를 더했다: 1분봉 문장 가운데 표본이 붙은 것이 1개 이상(`sampled_statements`)이고 그 최댓값이 64 이하이며 3매개변수 문장(`unbounded_statements`)이 0개일 때만 `passed`가 참이고, 아니면 `reasons`에 까닭을 적는다. `locks`는 어느 문장에도 붙이지 않은 표본까지 넣은 그 backend의 전체 최댓값이고 판정에 쓰지 않는다. `<S>/r1/check_lock_gate.py`가 DB 없이 이 집계를 확인한다. |
| `<S>/feed_equivalence.py` | 시험 대상 reader는 `read_windows`가 있으면 브랜치의 `BacktestDataFeed`, 없으면 원형이다. 기준 reader는 언제나 `ISSUE106_MAIN_ROOT`(기본값 `<S>/main-54f86cf`)의 `data_feed.py`를 다른 모듈 이름으로 읽은 main의 한 문장 reader이고, 그것이 `_CANDLES_SQL`을 갖고 `read_windows`를 갖지 않는지 확인한 뒤에만 돈다. 결과 파일 경로를 첫 인자로 받는다. 3회차 조정에서 `summarize`가 `run_measure.py`와 같은 집계를 쓰게 고쳐, A1~A3과 B마다 `sampled_statements`, `unsampled_statements`, 표본이 붙은 문장만의 `max_peak_locks`, `lock_gate`를 적는다. |
| `<S>/r1/data_state.py`(신규, 2회차에 docstring만 고침) | 3.3절의 전제 G와 구성을 한 줄 JSON으로 적는다: chunk 수와 범위, 압축되지 않은 chunk 수, 어긋난 chunk 수, 차원 간격, 인덱스 수, `max_locks_per_transaction`. chunk 표들의 쓰기 누적 수(`pg_stat_user_tables`)도 적지만 진단용이다. chunk의 행은 읽지 않는다. 이 요약은 전제 D의 증거가 아니다: `funding_rates`를 보지 않고, chunk 수와 통계 계수는 행 내용의 지문이 아니다(14절 B3). |

main 사본은 `git archive`로 만든다. stash와 worktree를 쓰지 않고 저장소의 git 상태를 바꾸지 않는다. 설계 단계에서 만들어 두었고(7.5절), scratch가
지워졌으면 다시 만든다.

| 순서 | 확인 | 명령(저장소 루트) | 기대 |
|---|---|---|---|
| 0 | main 사본 | `mkdir -p <S>/main-54f86cf && git archive 54f86cf services \| tar -x -C <S>/main-54f86cf` | `<S>/main-54f86cf/services/backtest-service/backtest_service/adapters/data_feed.py`에 `_CANDLES_SQL`이 있다 |
| 1 | 측정 전 chunk 기하와 구성 | `.venv/bin/python <S>/r1/data_state.py <S>/after_state_before.json` | 어긋난 chunk 0, 차원 간격 1일, 압축되지 않은 chunk 0, 인덱스 3(전제 G와 3.3절의 구성). 하나라도 다르면 잠금 주장의 전제가 깨졌으므로 멈추고 알린다. 이 단계는 잠금 측정의 전제를 볼 뿐이고 전제 D를 보이지 않는다. |
| 2 | 기준 세 설정, 설정마다 main과 브랜치를 잇달아 | M1(main): `ISSUE106_CODE_ROOT=<S>/main-54f86cf .venv/bin/python <S>/run_measure.py --variant runner <7.3절의 설정> --out <S>/after_main_<label>.json`. B(브랜치): 곧바로 `.venv/bin/python <S>/run_measure.py --variant runner <같은 설정> --out <S>/after_branch_<label>.json`. M2(필요할 때만): B 뒤에 곧바로 M1과 같은 명령을 `--out <S>/after_main2_<label>.json`으로. | main 보고서의 `reader.single_statement_reader`가 참이고 `data_feed_file`이 사본 안이다. 브랜치 보고서는 거짓이고 저장소 안이다. 판정은 아래 셋 가운데 하나다. (가) B와 M1의 Evidence 해시가 같다: 통과. 해시가 `SOURCE_DATA_SNAPSHOT`의 모든 열(`run_id` 제외)을 덮으므로 두 실행은 같은 입력을 기록하고 같은 결과를 냈다(3.7절). 거래 수와 내보낸 스냅숏 필드도 적는다. (나) 다르다: M2를 돌린다. B와 M2의 해시가 같으면 통과다. 이것은 브랜치가 그때의 main(M2)과 같은 Evidence를 냈다는 것만 보이고, M1이 왜 달랐는지는 정하지 않는다. M1과 M2의 내보낸 스냅숏 필드(3.7절)를 행마다(1분봉, 시간봉, 펀딩) 견주어 다른 행과 필드를 적되, 그 차이가 M1과 B 사이에 생겼다고 적지 않는다(B와 M2가 같은 것은 입력이 B 전에 바뀐 경우와도, B가 도는 동안 바뀐 경우와도 맞는다). 내보낸 스냅숏 필드가 모두 같은데 M1과 M2의 해시가 다르면 원인을 정하지 않은 채로 그 관찰만 적는다(내보내지 않은 스냅숏 열, 예: `gap_count`, `fallback_count`, `note`일 수도 있고, 스냅숏에 들지 않는 입력, 예: 1분 스냅숏 범위보다 이른 `turtle` 일봉(3.7절)일 수도 있고, 다른 원인일 수도 있다). (다) M2가 M1과 같고 B와 다르다: main 사본이 앞뒤로 같은 Evidence를 냈는데 그 사이의 브랜치만 다르므로 멈추고 `ask`한다(`.claude/OBJECTIVE.md`의 고정 조건). B와 M1의 내보낸 스냅숏 필드 차이를 함께 적는다. M2가 M1과도 B와도 다르면 결론을 내지 않는다. 세 실행의 내보낸 스냅숏 필드 차이와 F23의 작업 상태를 적고, 그 차이가 해시 차이를 설명하지 못하면 원인을 정하지 않은 채로 둔 뒤 그 설정을 나중에 다시 잰다. 어느 판정이든 브랜치 보고서의 `lock_gate.passed`가 참이어야 한다: 1분봉 문장 가운데 표본이 붙은 것이 1개 이상이고(`sampled_statements ≥ 1`), 그 표본 최댓값(`max_peak_locks`)이 64 이하이며, 3매개변수 문장(`unbounded_statements`)이 0개다. 표본이 붙지 않은 문장 수(`unsampled_statements`)를 함께 적는다. 표본이 붙은 1분봉 문장이 0개이면 잠금을 재지 못한 것이므로 통과로 치지 않고 그 브랜치 실행을 다시 돌린다. `dropped_bucket_count`는 BTC 1분봉에 결측이 없어 두 판이 같을 것으로 본다. 다르면 3.6절의 runner 몫인지 확인한다. |
| 2a | 종료일 2026-12-04 실행 | 브랜치만: `.venv/bin/python <S>/run_measure.py --variant runner <7.3절의 2025-01-01~2026-12-04 설정> --out <S>/after_branch_st_turtle_2526.json` | `passed`로 끝나고, `lock_gate.passed`가 참이다(2와 같은 세 조건. 표본이 붙은 1분봉 문장이 0개이면 다시 돌린다). `sampled_statements`와 `unsampled_statements`를 적는다. main은 다시 돌리지 않는다: 실패는 F12에 기록되어 있고, 다시 돌리면 공유 잠금 테이블을 채워 그 순간 다른 세션의 문장도 실패할 수 있다. 7.3절의 원형 해시 `97814484…bd37c`는 참고값이다. 같으면 적는다. 다르면 브랜치 보고서의 내보낸 스냅숏 필드를 7.3절의 값과 견주어 다른 행과 필드를 적는다. 다른 필드가 있어도 그것이 해시 차이의 유일한 까닭이라고 적지 않고, 내보낸 스냅숏 필드가 모두 같으면 원인을 정하지 않은 채로 그 관찰만 적는다. 원형은 main도 브랜치도 아닌 설계 때의 코드이고, 내보내지 않은 스냅숏 열과 스냅숏에 들지 않는 입력도 해시를 바꿀 수 있어서, 내보낸 필드가 모두 같아도 해시가 다를 수 있다. 원형은 main이 아니므로 이 해시 비교는 닫는 조건이 아니다. |
| 3 | 세 조회의 전체 기간과 main 한 문장과의 비교 | `.venv/bin/python <S>/feed_equivalence.py <S>/after_feed_equivalence.json` | `reader_under_test.single_statement_reader`가 거짓(브랜치 reader)이고 `baseline_reader_file`이 사본 안이다. A1~A3이 끝나고 각각의 `lock_gate.passed`가 참이다(표본이 붙은 1분봉 문장 1개 이상, 그 표본 최댓값 64 이하, 3매개변수 문장 0개. 셋 가운데 하나라도 표본이 붙은 1분봉 문장이 0개이면 다시 돌린다). A1~A3마다 `sampled_statements`와 `unsampled_statements`를 적는다. chunk 목록 조회의 잠금(32, F5)은 이 단계가 판정하지 않는다. B의 행, 4h 봉, `dropped_bucket_count`, `source_candles`가 모두 같다. 같으면 같은 행을 읽었다는 것 자체가 증거다. 다르면 두 읽기 사이에 행이 바뀌었을 수 있으므로 한 번 다시 돌린다. 다시 돌려 같으면 두 결과 파일을 모두 남기고, 또 다르면 멈추고 알린다. |
| 4 | 측정 뒤 chunk 기하와 구성 | `.venv/bin/python <S>/r1/data_state.py <S>/after_state_after.json` | 기하와 구성 항목(어긋난 chunk, 차원 간격, 압축되지 않은 chunk, 인덱스)이 1과 같다. 다르면 2, 2a, 3의 잠금 측정은 3.3절의 구성 아래에서 잰 것이 아니므로 다시 잰다. chunk 수와 범위, 쓰기 누적 수가 1과 다른 것은 적어 두되(2의 (나)를 설명할 수 있다) 무엇도 판정하지 않는다. |
| 5 | 설계 때 값과의 비교(참고) | 2와 2a의 브랜치 결과, 7.3절의 기준값 | 판정이 아니다. 브랜치 해시가 7.3절과 같으면 적는다. 다르고 2를 통과했으면 같은 main 코드(사본)가 설계 때와 다른 Evidence를 냈다는 관찰이다. 7.3절의 내보낸 스냅숏 필드와 견주어 다른 행과 필드를 적는다. 다른 필드가 있으면 그 기록된 입력이 설계 때와 달랐다는 것까지만 적고, 모두 같으면 원인을 정하지 않은 채로 적는다. 보존 작업이 그 사이 chunk를 지웠으면(2026-12-23 11:30 UTC 무렵부터, F23) A1~A3의 행 수(1,440 × chunk 수)와 하한 없이 읽는 실행의 해시가 7.3절과 다를 수 있다. 기준은 언제나 같은 때에 돈 main 사본이다. |

판정 2의 근거: 통과는 언제나 브랜치의 Evidence 해시가 같은 때에 돈 main 사본의 해시와 같다는 데 기댄다. 그 해시는 실행이 쓴 1분봉, 시간봉,
펀딩의 `content_hash`를 담으므로(3.7절) 같으면 입력이 같았다는 것이 따로 필요하지 않다. 통과가 곧 두 Evidence가 같다는 것이므로 해시
충돌을 빼면 거짓 통과는 없다. 남는 오판은 (다)에서 B가 도는 동안에만 입력이 바뀌었다가 M2 전에 되돌아간 경우의 거짓 경보이고, 그때는
멈추고 묻게 되므로 안전한 쪽이다. 해시 비교는 통과 여부만 정한다. 해시가 다를 때 M2를 돌리는 것은 같은 때의 main과 견주기 위해서이고,
입력이 언제 왜 바뀌었는지는 정하지 못한다. 내보낸 스냅숏 필드의 차이는 관찰로만 적는다(3.7절).

잠금 판정의 근거와 한계: `lock_gate`는 표본이 붙은 1분봉 문장의 최댓값만 본다. 7.3절의 원형 실행에서 표본이 붙은 7일 구간 문장은
35~39%였고, 나머지 문장의 잠금은 재지 못했다. 그래서 판정은 "표본이 붙은 문장이 1개 이상이고 그 문장들이 64 이하"이고, 모든 문장이
64 이하라는 주장이 아니다(3.3절의 셋째 값). 표본이 하나도 붙지 않으면 판정할 근거가 없으므로 통과가 아니다.

### 8.5 QA 명령과 기대 결과

| 명령 | 기대 |
|---|---|
| 저장소 루트 `.venv/bin/python -m pytest services -q` | exit 0. 새 시험만큼 통과 수가 늘고 실패 0 |
| `.venv/bin/python -m pytest scripts/research/tests -q` | exit 0(바뀌는 모듈을 import하지 않는다) |
| `.venv/bin/ruff check services scripts/research`, `.venv/bin/ruff format --check services scripts/research` | exit 0 |
| `services/backtest-service`에서 `../../.venv/bin/mypy` | exit 0 |

### 8.6 인수 시험(7단계)에 쓸 만한 파괴

| # | 파괴 | 잡아야 하는 시험 |
|---|---|---|
| M1 | `_READ_WINDOW_DAYS = 8` | N2 |
| M2 | 구간 끝을 1분 늘려 겹치게 한다(`windows.append((start, stop))`를 `windows.append((start, stop + timedelta(minutes=1)))`로 바꾼다. `stop` 변수는 그대로라 다음 구간의 시작이 바뀌지 않고, 경계의 분이 두 구간에 든다) | N1, N5, N9 |
| M3 | 마지막 부분 구간을 빠뜨린다(`windows.append((start, stop))`를 `if end - edge > span:` 아래로 넣는다) | N1, N5 |
| M4 | 자르는 시각을 `lower`의 자정이 아니라 `lower + 7일`로 둔다(`edge = start.replace(...)`를 `edge = start`로 바꾼다) | N2, N5 |
| M5 | 구간을 거꾸로 읽는다(`reversed(read_windows(...))`) | N5, N9 |
| M6 | `_earliest_stored`를 쓰지 않고 `boundary − 7일`에서 시작한다 | N6 |
| M7 | `_clock_history`의 `finally`를 없애고 성공할 때만 푼다(`try:`와 `finally:` 두 줄을 지우고 그 아래 두 문장을 한 단계 내어 쓴다) | R2 |
| M8 | runner의 하한을 `config.start + 시간봉 길이`로 둔다 | R1, R5, R10 |
| M9 | 하한 조회가 비었을 때의 재조회를 없앤다(`if history:`, `return history`, 마지막 `return feed.candles(...)` 세 줄을 `return history` 한 줄로 바꾼다. 마지막 줄만 지우면 `None`을 돌려주어 다른 파괴가 된다) | R3, R13 |
| M10 | `prepare_threshold = None`을 없앤다(`if read_only:` 블록의 `connection.prepare_threshold = None`을 `pass`로 바꾼다. 그 줄만 지우면 블록에 문장이 없어 `SyntaxError`다) | R6 |
| M11 | `source_candles`의 `start >= end` 검사를 지운다(`if start >= end:`와 그 아래 `raise` 두 줄을 함께 지운다. `raise`만 지우면 `SyntaxError`다) | N13 |
| M12 | 실패한 시도의 값이 캐시에 남게 한다(`candles`에서 `_read_minutes`를 부르기 전에 `self._source_cache[source_key] = ()` 한 줄을 넣는다. 구간 문장이 예외를 내면 빈 값이 캐시에 남아 다시 불러도 읽지 않는다) | N12 |
| M13 | `read_windows`를 측정 원형처럼 마지막 구간 뒤에도 자르는 시각을 더하게 되돌린다 | N3 |
| M14 | `_engine`이 `_clock_history` 대신 하한 없는 `feed.candles`를 그대로 부른다 | R5(a), R9(1)(2), R13 |
| M15 | `_clock_history`가 하한을 풀지 않는다(5.2절의 `finally` 안 `bounded.limit_history(None)`을 `pass`로 바꾼다. 그 줄은 `finally`의 유일한 문장이라 지우기만 하면 `SyntaxError`다. 4.5절 순서도의 두 상자 XF와 F는 같은 `finally` 한 곳이다) | R1(호출 순서), R2(예외 뒤 해제가 없다), R5(b)(돌아온 뒤 하한이 `config.start`로 남는다), R3(두 번째 조회 앞의 해제가 없다), R13(하한이 남아 두 번째 조회가 캐시의 빈 값을 받고 `_engine`이 "simulation schedule must not be empty"를 낸다) |

6.5절의 시험 쪽 연결 도우미 변경은 그 시험들이 이 이슈에서 돌지 않으므로 잡을 시험이 없다. 인수 기록에 그렇게 적는다.

## 9. 하지 않는 것

- Engine이 읽는 구간의 규칙(`config.start - _warmup_span()`, 모자라면 하한 해제)과 `_WARMUP_SPAN_FACTOR`를 바꾸지 않는다.
- DB 설정(`max_locks_per_transaction`, `max_connections`, `plan_cache_mode`, chunk 간격, 압축, 보존 정책)을 바꾸지 않는다.
- Engine, `BacktestClock`, `Clock` port, core-lib를 바꾸지 않는다. Engine의 `_BoundedHistory`도 그대로 둔다.
- `signal_service`의 data feed와 wallet-service의 조회를 고치지 않는다.
- `-m acceptance`, `-m integration` 시험을 돌리지 않는다. 그 두 파일에서는 `_connect` 두 곳만 고친다(6.5절). integration 파일의 feed를
  거치지 않는 전체 표 문장은 고치지 않는다.
- runner가 시계 조회에서 하던 저장 행 검사(Engine 하한보다 이른 행의 `NULL` 거래량)를 다른 곳으로 옮기지 않는다(3.1절, O7).
- 전제 D를 실행 중에 감지하는 장치를 더하지 않는다(3.9절, O8).
- Harness에 run 설정 기간 검사를 더하지 않는다.
- chunk 경계를 실행 중에 읽어 구간 길이를 정하지 않는다(O2).
- 펀딩 조회의 문장 수나 방식을 바꾸지 않는다(prepare 끄기의 효과만 받는다).
- 실행 화면, #69의 브랜치와 작업에 손대지 않는다.

## 10. 닫는 조건

- 종료일 2026-12-04 실행(BTC/USDT:USDT 4시간봉, 2025-01-01~2026-12-04, `supertrend-ema200-flip` `turtle`)이 개발 DB를 읽어 `passed`로
  끝나고, 그 보고서의 `lock_gate.passed`가 참이다(8.4절 2a). DB 쓰기는 없다.
- 저장된 전체 기간을 요구하는 세 조회가 모두 끝나고, 세 조회 각각에서 표본이 붙은 1분봉 문장이 1개 이상이며 그 표본 잠금 최댓값이
  64 이하다(`lock_gate.passed`, 표본이 붙지 않은 문장 수를 함께 적는다). 그 측정 앞뒤의 data_state가
  전제 G와 3.3절의 구성(어긋난 chunk 0, 간격 1일, 압축되지 않은 chunk 0, 인덱스 3)을 보인다. 이 결과는 그 구성에서의 표본 관측이고 보편
  상한의 증명이 아니다(3.3절, 3.8절).
- 7.3절 기준값의 세 설정(`turtle` 하나 포함)에서 바뀐 브랜치의 Evidence 해시가 같은 때에 main 사본으로 돈 해시와 같다(8.4절 2의 (가)
  또는 (나)). 같은 입력이었다는 근거는 그 해시가 덮는 `SOURCE_DATA_SNAPSHOT`이고, 보고서의 내보낸 스냅숏 필드나 data_state가 아니다.
- 8.1절의 N1~N14, R1~R14, H1이 있고, 8.2절의 바뀐 시험이 통과한다.
- 8.5절의 QA 명령이 모두 exit 0이다.
- Codex 설계 검토와 코드 리뷰의 Blocking이 0이고, 인수 시험의 파괴가 모두 잡히고 되돌려졌으며 그 기록이 `docs/acceptance-issue-106.md`에
  있다.

## 11. 남은 결정

| # | 결정할 것 | 이 설계의 선택 | 다른 선택과 그 결과 |
|---|---|---|---|
| O1 | 기간 안에 닫힌 봉이 없을 때 runner가 하한 없이 다시 읽는가 | 다시 읽는다. 오류 문구와 순서, `reconcile_orphaned` 호출까지 지금과 같다(R13). 이 경우의 조회 비용은 지금 모든 실행이 내는 비용과 같다. | 다시 읽지 않으면 그 실행은 runner에서 "simulation schedule must not be empty"로 끝나고 Engine의 "evaluation period contains no confirmed candles"를 보지 못한다. `reconcile_orphaned`도 불리지 않는다. 코드가 몇 줄 줄고 데이터 끝 뒤를 고른 실행이 빨리 실패한다. |
| O2 | chunk 경계가 UTC 자정이 아닐 때(전제 G가 깨질 때) | 코드가 chunk 경계를 읽지 않는다. 잠금 상한은 G 아래에서만 성립한다고 문서와 `_READ_WINDOW_DAYS`의 주석에 적고, 측정은 data_state로 G를 확인한다(8.4절). 간격이 1일이어도 경계가 07:00이면 7일 구간이 chunk 8개, 머무는 잠금 69개에 닿는다. | `timescaledb_information.chunks`에서 경계를 읽어 "chunk 7개"로 구간을 정하면 G가 깨져도 상한이 지켜진다. 조회와 분기가 하나씩 늘고 그 조회의 잠금(32)이 문장마다 더해진다. |
| O3 | Harness run 설정이 `build_harness` 설정의 기간 밖일 때 | 검사를 더하지 않는다. `_move_clock`이 `ValueError`를 낸다(지금도 `end`가 늦으면 `StopIteration`으로 끝난다, R12). `start`가 이른 run 설정은 지금은 돌지만 바뀐 뒤에는 오류다(R8). 저장소에 그런 호출자는 없다(F18). | `build_harness`의 `engine_factory`가 run 설정을 받게 바꾸면 run 설정마다 시계를 만들 수 있다. Harness와 `EngineFactory`의 형이 바뀐다. |
| O4 | autocommit이 아닌 연결로 feed를 쓰는 시험 쪽 도우미 | **고친다(1회차 조정에서 바꾼 결정).** acceptance와 integration의 `_connect`에 `autocommit=True, prepare_threshold=None`을 준다(6.5절). 돌려서 확인하지는 않는다. | 고치지 않으면 나눈 구간 문장이 한 트랜잭션에 잠금을 쌓고 generic plan으로 바뀔 수 있어 그 시험들이 지금보다 나빠질 수 있다(13절 B2). 도우미가 `runner._connection(env, database, read_only=True)`를 부르게 하는 안도 같은 효과를 낸다(acceptance의 `_Environment`는 `dict[str, str]`의 하위 형이라 그대로 넘길 수 있다). 고르지 않은 까닭은 `_prepare_route_directions`처럼 실행 결과를 따로 셈하는 시험 쪽 읽기가 검증 대상인 runner의 연결 정책에 묶이지 않게 하려는 것이다. |
| O5 | signal-service의 같은 문제(6.4절) | 이 이슈에서 고치지 않는다. | 별도 이슈로 같은 나누기와 prepare 끄기를 적용한다. |
| O6 | 설계 상한 64 가운데 일시적인 catalog 잠금 몫(F21)은 식이 아니라 표본 측정으로만 확인했다 | 7일을 유지한다. 머무는 잠금 61은 G와 이 구성 아래의 관계이고, 표본 최댓값은 63이다. | 6일로 줄이면 머무는 잠금 53, 일시 잠금을 더해 55 안팎으로 여유가 9 생긴다. 전체 기간의 문장 수는 284에서 331로 늘고 시간은 거의 같다(7.2절의 경향). |
| O7 | runner 하한 때문에 Engine 하한보다 이른 저장 행을 검사하지 않게 되는 것(3.1절의 표, 13절 B4) | 받아들인다. 그 행은 실행 결과와 Evidence에 쓰이지 않고, Engine은 이미 그 행을 읽지 않았다. R9가 세 경우를 고정한다. `[Engine 하한, config.start)`의 행은 여전히 같은 `TypeError`로 실패하되 `Engine.run` 안에서 `reconcile_orphaned` 뒤에 실패한다. | 지금처럼 검사하려면 저장된 전체 기간을 실행마다 다시 읽어야 한다(나누어 읽으면 잠금은 괜찮지만 2,854,080행을 읽는 데 7초 안팎이 든다). 저장 데이터 품질 검사는 collector나 별도 점검이 할 일이다. |
| O8 | 전제 D가 깨졌을 때 감지하는가(3.9절, 13절 B3) | 감지 장치를 더하지 않는다. D를 실행의 전제로 적고 결과 동일성 주장을 D 아래로 한정한다. 기존 원본 대조가 일부를 잡는다(3.9절의 표). 측정은 D를 따로 증명하지 않고, main과 브랜치의 Evidence 해시(그 안의 `SOURCE_DATA_SNAPSHOT`)로 같은 입력을 보인다. 다르면 main을 한 번 더 돌려 브랜치가 그때의 main과 같은지를 보되, 입력이 언제 왜 바뀌었는지는 정하지 않고 관찰한 내보낸 스냅숏 필드의 차이만 적는다(8.4절 2, 14절 B3, 15절, 16절). | 하한 없는 조회 뒤 chunk 목록을 다시 읽어 견주면 chunk가 생기거나 지워지는 경우만 잡는다. 한 스냅숏으로 읽으려면 트랜잭션 하나에 잠금이 쌓여 이 이슈의 실패가 돌아온다. |

## 12. 실험 파일

| 파일(`<S>` 아래) | 내용 |
|---|---|
| `probe_locks.py`, `probe_locks.out` | 문장 뒤 잠금 수, chunk 목록 조회, autocommit과 `idle` 상태 확인 |
| `probe_locks2.py`, `probe_locks2.out` | 실행 중 잠금 수(7.1절) |
| `probe_objects.py`, `probe_objects.out` | 잠금 테이블 크기 설정, 하루 범위가 잠그는 대상 목록. 같은 파일의 prepare 비교는 문장마다 `rollback()`을 불러 무효다. psycopg는 `ROLLBACK`을 보면 prepared statement 상태를 비운다(`psycopg/_preparing.py` `PrepareManager._should_discard`). 그 비교는 `probe_peak.py`가 대신한다. |
| `probe_peak.py`, `probe_peak.out` | 쉬지 않는 표본으로 잰 7일 구간의 일시 잠금(F21, 7.4절 끝), 펀딩 조회의 prepare 기본값과 끈 값 비교(F9) |
| `probe_full_history.py`, `probe_full_history.out` | 전체 기간을 구간 길이별로 나눈 측정(7.2절) |
| `explain.out` | 병렬 설정, 2일과 60일 범위의 실행 계획(ChunkAppend 아래 압축 chunk 인덱스 역방향 scan, Gather 없음), 압축 설정 |
| `run_measure.py` | 실행 측정(7.3절, 8.4절). `ISSUE106_CODE_ROOT`가 측정할 코드를 고른다(기본값 저장소 작업 트리). `--variant main`과 `--variant runner`는 그 코드의 `runner._engine`을, `--variant proto`는 main 코드 위의 설계 원형을 쓴다. 1회차 조정에서 고쳤다(8.4절). 3회차 조정에서 잠금 집계(`lock_summary`, `lock_gate`, 표본이 없는 문장의 최댓값 `null`)를 고쳤다. 7.3절의 기록 파일들은 고치기 전 판이 만든 것이고, 7.3절 표의 괄호 안 수는 그 파일의 종류별 `sampled`(표본이 하나 이상 붙은 문장 수, 고치기 전 판에도 있던 값)를 옮긴 것이다. |
| `base_main_*.json`, `proto7_*.json`, `fail_main_st_turtle.json`, `short_*.json` | 7.3절의 실행 기록(문장별 잠금 포함). `base_main_st_turtle`, `base_main_macd`, `base_main_vessel`, `base_main_macd_unaligned`, `base_main_macd_unaligned2`와 같은 이름의 `proto7_*`, 종료일 2026-12-04의 `fail_main_st_turtle`와 `proto7_st_turtle_2526`, 30일 구간 참고 실행 `short_main`과 `short_proto30` |
| `feed_equivalence.py`, `feed_equivalence.json` | 세 조회의 전체 기간 측정과 한 번에 읽은 결과와의 비교(7.4절). 1회차 조정에서 기준을 main 사본의 한 문장 reader로 고정했다(8.4절). 3회차 조정에서 `summarize`가 `run_measure.py`의 잠금 집계를 쓰게 고쳤다. `feed_equivalence.json`은 1회차에 고치기 전 판의 결과다. |
| `plan_plugin.py` | 계획한 `data_feed.py` 변경을 시험 프로세스 메모리에서만 덮어씌우는 pytest plugin(F20) |
| `main-54f86cf/` | `git archive 54f86cf services`로 꺼낸 main 코드 사본(8.4절의 기준) |
| `r1/data_state.py`, `r1/data_state_1.json` | chunk 기하와 구성 기록(3.3절의 G와 구성)과 설계 때의 값(F23, 7.5절). 쓰기 누적 수는 진단용이고 3.9절의 D의 증거가 아니다(14절 B3). 2회차 조정에서 docstring만 고쳤다. |
| `r1/probe_jobs.py`, `r1/probe_jobs.out` | TimescaleDB 작업, 최근 행, chunk 기하(F23) |
| `r1/check_main_copy_short.json` | main 사본으로 돈 짧은 기준 실행(7.5절) |
| `r1/feed_equivalence_r1.json` | 고친 `feed_equivalence.py`의 결과(7.5절) |
| `r1/check_read_windows.py`, `r1/check_read_windows.out` | 고친 `read_windows`와 측정 원형의 비교(7.5절) |
| `r1/check_lock_gate.py`, `r1/check_lock_gate.out` | 3회차에 고친 잠금 집계를 DB 없이 확인한다. 4회차에 거부 경우마다 `passed`와 `reasons` 전체를 단언하게 고쳤다: 표본이 모두 없으면 거짓(표본 없음 까닭 하나), 표본 최댓값이 61이나 64이면 참, 3매개변수 문장 없이 65이면 거짓(초과 까닭 하나), 표본 최댓값이 61인데 3매개변수 문장이 표본 40으로 붙어 있거나 표본 없이 있으면 거짓(하한 없는 읽기 까닭 하나). 3회차 판은 앞의 둘만 단언하고 65와 하한 없는 경우는 출력만 했다(16절). |
| `r1/check_literal_windows.py` | 8.1절에 문자 그대로 적은 기대 구간(`W20`, `W20_ALL`, R13의 두 조회)이 5.1절의 `read_windows` 규칙과 같은지 확인한다. |
| `r1/check_r14_head.py`, `r1/check_r14_head.out` | 4회차에 더했다. 8.1절 R14의 자료와 설정을 HEAD 코드(`runner._engine`, 메모리 표, `source_candles` 감싸개)로 돌려, `integrity_status`가 `passed`이고 두 원본 호출이 `("BTCUSDT", 2026-01-09 04:00, 2026-01-18 00:00)`과 `("ETHUSDT", 2026-01-09 16:00, 2026-01-18 00:00)`이며 HEAD가 호출마다 문장 하나를 내는 것을 단언하고, 두 호출 범위의 5.1절 구간이 R14 (6)에 적은 값과 같은지 단언한다. DB에 연결하지 않고, Evidence는 `<S>/r1` 아래 임시 폴더에 쓰고 지우며, 저장소에 바이트코드를 쓰지 않게 `-B`로 돈다. |

## 13. Codex 설계 검토 1회차와 조정

- 검토: Codex `gpt-6.2-sol`, reasoning xhigh, `54f86cf`의 정적 검토. Blocking 6, Non-blocking 6묶음. 보고서는
  `<S>/codex_design_r1.out` 13717~13779행이다.
- 이 절은 1회차 조정의 기록이다. 2회차 확인에서 B3, B5, B6의 조정이 모자랐다. 이 절의 B3 줄("8.4절에 측정 앞뒤 data_state 비교를
  더했다")과 B5 줄(3.8절), B6 줄(8.3절)이 말하는 내용은 14절에서 바로잡았고, 본문은 14절을 따른다.
- 조정: 지적마다 코드와 개발 DB(읽기 전용)로 먼저 확인했다. 틀린 지적은 없었다. Blocking 여섯은 모두 이 설계의 잘못이었고, 아래 표에
  무엇이 틀렸는지와 바른 사실을 적는다. 몇 지적은 확인하면서 지적보다 넓은 사실이 드러나 그것까지 반영했다("더 찾은 것" 열).

### 13.1 Blocking

| # | 지적 | 판정 | 확인한 사실 | 설계에서 바꾼 곳 | 더 찾은 것 |
|---|---|---|---|---|---|
| B1 | `_CANDLES_SQL`을 지우면 8.4절의 측정 명령이 깨지고, `feed_equivalence.py`의 기준이 바뀐 reader 자신이 된다 | 맞다. 설계의 잘못 | 고치기 전 `run_measure.py` 51~62행의 `_kind`가 `data_feed_module._CANDLES_SQL`을 무조건 읽는다. 고치기 전 `feed_equivalence.py` 79행의 `single = BacktestDataFeed(recording)`과 89행의 `_CANDLES_SQL`이 브랜치 코드를 가리키게 된다. 1차 판 8.4절은 "브랜치에서 다시 돌리면 된다"고 적었다. | 8.4절을 다시 썼다. 기준은 `git archive`로 꺼낸 main 사본(`<S>/main-54f86cf`)의 한 문장 reader로 돌고, 스크립트는 상수 대신 SQL 글자로 문장을 가르며 어느 reader가 돌았는지 보고서에 적는다. 두 스크립트를 고치고 main 사본으로 실제로 돌려 확인했다(7.5절: 해시 `53468a70…`가 기록과 같고 B 비교가 모두 같다). 12절 | 사본만으로도, 글자 분류만으로도 모자란다. 사본이 없으면 기준이 원래 reader가 아니고, 글자 분류가 없으면 브랜치 측정이 깨진다. 둘 다 했다. 2026-12-04 설정은 main을 다시 돌리지 않는다(공유 잠금 테이블을 채워 다른 세션을 깨뜨릴 수 있다). |
| B2 | acceptance의 `_prepare_route_directions`가 직접 만든 `BacktestDataFeed`로 1,695일을 읽고, 그 연결은 트랜잭션과 기본 prepare를 쓴다. integration의 직접 feed도 같다 | 맞다. 설계의 잘못(integration은 적었으나 고치지 않기로 했고, acceptance는 빠뜨렸다) | F25. acceptance `_connect`(74~84행)와 integration `_connect`(262~271행)는 autocommit이 아니고 prepare가 기본값이다. 두 도우미의 연결은 모두 읽기만 한다. 운영 경로는 모두 `runner._connection`을 거친다(`runner.py` 117~121, 151~153행). 저장소의 다른 직접 생성은 없다. | 6.5절(신규), 0절, 6.1절, 8.2절, 8.3절, 9절, 11절 O4(결정을 뒤집었다). 두 `_connect`에 `autocommit=True, prepare_threshold=None`을 준다. 그 시험들은 이 이슈에서 돌지 않으므로 ruff와 mypy만 이 변경을 본다고 적었다. | `_prepare_route_directions`는 지금 코드에서도 이 DB에서 약 13,565개를 잡아야 해서 실패할 가능성이 높다(돌리지 않았다). |
| B3 | 나누면 한 조회 안에 일관성 경계가 생기는데, 저장소는 과거 행을 바꿀 수 있다(collector upsert, 보존 정책) | 맞다. 설계의 잘못(3.3절이 "지금도 같은 가정"이라며 넘어갔다) | F23. `upsert_batch`의 `ON CONFLICT ... DO UPDATE`, 보존 정책 2,000일. 개발 DB에 보존 job 1007이 하루마다 예약되어 있고 2026-12-23 00:00 UTC 뒤 첫 실행부터 2021-07-01 chunk를 지운다. | 3.9절(신규): 전제 D, D를 깨는 것, 깨질 때의 동작 표, 감지하지 않는 근거. 3.2, 3.3, 3.5, 3.7절과 10절의 동일성 주장을 D 아래로 한정했다. 8.4절에 측정 앞뒤 data_state 비교를 더했다. `runner.py` 주석의 "Historical candles are immutable"을 D를 말하는 문장으로 바꾼다(5.2절). 11절 O8 | 기존 원본 대조(`engine.py` 2796행)가 D 위반의 일부를 이미 잡는다. 한 스냅숏으로 읽으려면 트랜잭션 하나에 잠금이 쌓여 이 이슈의 실패가 돌아오므로, 일관된 스냅숏과 문장별 잠금 해제는 함께 가질 수 없다. 보존 작업 때문에 측정 시점에 따라 7.4절의 행 수가 바뀐다(8.4절 5). |
| B4 | runner 하한 때문에 Engine 하한보다 이른 `NULL` 거래량 행이 더는 실행을 막지 않는다 | 맞다. 설계의 잘못(언급하지 않았다) | F24. `volume`은 `NULL`을 허용하고 재표본이 읽은 모든 행을 검사한다. 지금은 runner의 전체 기간 조회가 그 행에서 `TypeError`를 낸다. | 3.1절에 위치별 표를 두고 검사 축소를 받아들인 동작 변경으로 정했다(11절 O7, 9절). R9가 세 경우를 고정한다. | `[Engine 하한, config.start)`의 행은 여전히 실패하지만 실패하는 자리가 `_engine`에서 `Engine.run`으로 옮겨 `reconcile_orphaned`가 먼저 불린다(F27의 순서). `turtle`이 하한을 푼 뒤에는 펀딩 준비 조회가 그 행을 다시 검사한다. |
| B5 | 잠금 상한 주장이 기하와 측정이 보이는 것보다 넓다. "1일 이상"은 모자라고(07:00 경계면 69), `8c + 5`는 관측 관계이며, 3.8절의 동시 실행 보장은 재지 않은 연결과 다른 클라이언트를 무시한다 | 맞다. 설계의 잘못 | F2와 F23: 지금 chunk는 모두 UTC 자정 경계, 1일, 압축, 인덱스 3. 07:00 경계의 1일 chunk에서 자정 시작 7일 구간은 chunk 8개, `8 × 8 + 5 = 69`다. | 3.3절에 전제 G(chunk 경계가 UTC 자정)를 두고, chunk 수 상한(보장), 머무는 잠금(이 구성에서 잰 관계), 표본 최댓값(관측)을 나누어 적었다. 3.8절을 "정한다, 재었다, 정하지 못한다"로 다시 쓰고 동시 실행 수 계산을 보장이 아닌 예시로 낮추었다. `_READ_WINDOW_DAYS` 주석(5.1절), 10절, 11절 O2, O6. 런타임 검사는 더하지 않고, 측정이 data_state로 G와 구성을 확인한다(8.4절 1). | 압축되지 않은 chunk의 잠금 수는 재지 않았다고 적었다. |
| B6 | QA 계획의 단언 셋이 쓰인 대로는 실패한다: N2의 "첫 구간의 끝은 자정", R5의 `MemoryCatalog`와 strict mypy, N10의 "HEAD 통과" | 맞다. 설계의 잘못 | N2: `00:01`부터 1분이면 구간은 `[00:01, 00:02)` 하나다. R5: `_engine`의 `catalog`는 `BacktestCatalogStore`이고(81행) mypy는 `tests`도 strict로 검사한다(F26). N10: HEAD는 문장 하나라 둘째 구간이 없다. | N2는 "구간이 둘 이상일 때 구간 사이 경계가 자정"으로 고쳤다. 새 시험은 `cast(BacktestCatalogStore, MemoryCatalog())`를 쓴다(8.1절 공통 도구, F26). N10은 닫힌 범위 stub으로 경계의 분을 겹치게 하는 새 동작 시험으로 다시 쓰고 HEAD에서 실패한다고 적었다(8.3절). | 1차 판 8.3절은 `source_candles`의 범위 검사와 행 모양 검사를 "기존 시험, HEAD 통과"로 적었지만 그런 시험은 없었다. N13, N14를 더했다. |

### 13.2 Non-blocking

| 지적 | 판정 | 바꾼 곳 |
|---|---|---|
| 시계 포함 증명은 안정되고 유효한 행에서 성립한다 | 맞다 | 3.2절 머리에 전제 D를 적었다. |
| F22는 밀리초로 버린 뒤의 정렬만 보인다. `00:00:00.000100Z` 같은 시작은 검사를 지나고 Engine은 `00:00` 봉을 평가에서 뺀다 | 맞다. `_epoch_milliseconds`(`ohlcv_gaps.py` 43~46행)는 `int(timestamp × 1000)`이고 `RunConfig._normalize_utc`는 마이크로초를 받는다 | F22를 고쳤다. 3.1절의 (a′) 판단과 하한 문단을 고쳤다. 그런 실행도 결과는 Engine이 정하므로 같다. |
| 4.3절: 1m 전략은 `_history`를 복사하고 `candles("1m")`을 부르지 않는다 | 맞다(`engine.py` 2203행) | 4.3절 sequence에 1m 갈래를 더했다. F27 |
| 4.3절: `turtle`의 일봉은 이미 등록된 stream이고 재시도는 `_series_histories`를 먼저 본다 | 맞다(1944, 2149행) | 4.3절 sequence를 고쳤다. 하한을 푼 뒤 하한 없는 조회가 나는 곳은 일봉이 아니라 1m가 아닌 전략의 `_prepare_funding_sources`다(F27). |
| 4.1절 표시: `dropped_bucket_count`는 property, Engine은 `Clock` port를 받는다, `feed_decorator`는 선택 인자다 | 맞다(`data_feed.py` 164행, `engine.py` 337행, `runner.py` 83행) | 4.1절 class diagram과 요소 표를 고쳤다. `Clock`을 더했다. |
| F18이 격자 칸의 `run_name`과 `sweep.fold_label` 변경을 빠뜨렸다 | 맞다(`main.py` 579~583행) | F18을 고쳤다. 6.3절. |
| 나누기와 prepare 끄기는 고정된 입력에서 결과를 지킨다. prepare 끄기는 실패하던 문장을 성공하게 할 수 있다. signal-service의 열한 번째 실행은 준비와 계획 선택에 달렸다 | 맞다 | 3.4절에 의도한 차이를 적었다. 6.4절의 단정을 조건부로 낮추었다. |
| `read_windows` 의사 코드가 마지막 구간 뒤에도 `cut`을 늘려 `datetime.max` 근처에서 넘친다 | 맞다. 측정 원형도 `OverflowError`를 냈다(7.5절) | 5.1절 의사 코드와 4.7절 순서도를 덧셈 전에 차이로 견주게 고쳤다. 원형과 무작위 범위 20,000개에서 같은 결과임을 확인했다. N3, M13 |
| Evidence 필드는 고정된 입력에서 안정하다. 1분 스냅숏의 `range_start`는 기록 시간봉들의 preload 첫 봉 가운데 가장 이른 것이다. 시작이 정렬되지 않아도 버려지는 봉이 늘 1은 아니다 | 맞다(`engine.py` 2506~2509행, `candles.py` 75행) | 3.7절의 `range_start` 설명을 고쳤다. 3.1절과 3.6절의 "1이 더해진다"를 "많아야 1"로 고쳤다. 3.6절 `limit_history` 줄에 runner가 캐시를 비우고 채우는 순서를 적었다. |
| 시험 표가 합성 경로를 덮지 못한다(성공하는 runner 기반 1m와 `DeclaredGapFeed` 실행, 실제 `build_harness`, 늦은 `end`, 빈 하한 조회 뒤 Engine 오류와 정리, 둘째 구간 실패와 재시도, 주 종목과 reference 원본 대조, 구간 문장 오류, 범위와 행 모양, 연결 키와 포트) | 맞다 | R10~R14, H1, N12~N14를 더하고 R6을 넓혔다(8.1절, 8.3절). 표본과 유한한 실행이 보편 상한이나 동시 실행 보장을 세우지 못한다는 점은 3.3절, 3.8절, 8.3절에 적었다. |

### 13.3 확인 회차가 볼 곳

| 지적 | 볼 곳 |
|---|---|
| B1 | 8.4절, 7.5절, 12절, `<S>/run_measure.py`의 `_kind`와 `reader_identity`, `<S>/feed_equivalence.py`의 `main_reader` |
| B2 | F25, 6.5절, 8.2절 마지막 줄, 11절 O4 |
| B3 | F23, 3.9절, 3.3절 "합친 행" 문단, 3.7절 머리, 8.4절 1, 4, 5, 11절 O8 |
| B4 | F24, 3.1절의 위치별 표, 8.1절 R9, 11절 O7 |
| B5 | 3.3절 전제 G와 세 값, 3.8절, 5.1절 주석, 8.4절 1, 11절 O2 |
| B6 | 8.1절 N2, N10, 공통 도구의 catalog, F26, 8.3절의 N10 줄 |

## 14. Codex 설계 검토 2회차와 조정

- 검토: Codex `gpt-6.2-sol`, reasoning xhigh(출력 머리의 `model:`과 `reasoning effort:` 줄, `<S>/codex_design_r2.out` 9, 13행). 13절까지의
  판, HEAD `54f86cf`, `<S>`의 측정 스크립트와 보고서를 정적으로 보았고 편집, 시험 실행, DB 접근은 없었다. 1회차 B1, B2, B4는 풀렸고 B3,
  B5, B6은 풀리지 않았으며, 새 Blocking 셋(R12, R14, H1)과 사실 정정 셋이 있었다. Blocking 6. 보고서는 같은 파일에서 마지막으로 `codex`만
  있는 줄(9253행) 뒤다.
- 조정: 지적마다 코드로 먼저 확인했다. **틀리거나 일부만 맞는 지적은 없었다.** 아홉 지적이 모두 이 설계의 잘못이고, 그 잘못은 내 것이다.
  아래 표에 무엇이 틀렸고 바른 사실이 무엇인지 적는다. 확인하면서 같은 종류의 잘못을 더 찾아 함께 고쳤다(14.4절). DB는 이번 조정에서
  다시 읽지 않았다. 고친 scratch 파일은 `<S>/r1/data_state.py`의 docstring 하나다(동작 그대로).
- 다이어그램은 바뀌지 않았다. 2회차 지적은 시험 계획, 측정 절차, 주장의 범위에 관한 것이고, 바뀐 형, 호출 흐름, 결정은 없다. 3.9절의
  표(산문 표)와 4.5절 순서도의 설명(M15)만 고쳤다.
- 이 절의 기록 가운데 14.1절 B3 줄("M2가 입력 변화와 코드 차이를 가른다"), B5 줄("custom plan으로 계획된다", "붙일 수 있는 표본만
  적는다"), B6 줄의 조치(수집 규칙만으로 HEAD 열이 맞는다는 판단), 14.3절 M15 줄("한 줄 삭제")은 3회차에서 틀린 것으로 확인되어 15절에서
  바로잡았다. 14.1절의 두 줄은 그 자리에서 고치고 표시했다.

### 14.1 1회차 지적의 확인 판정

| # | Codex 판정 | 내 확인 | 설계에서 바꾼 곳 |
|---|---|---|---|
| B1 | 풀림 | 맞다. 바꾼 것 없음 | 없음 |
| B2 | 풀림 | 맞다. 바꾼 것 없음 | 없음 |
| B3 | 풀리지 않음: data_state 요약이 같다는 것을 입력이 그대로였다는 증거로 썼는데, 요약은 OHLCV 메타데이터와 계수뿐이고 펀딩은 요약이 같아도 바뀔 수 있으며 Engine은 펀딩을 `SOURCE_DATA_SNAPSHOT`에 넣는다 | **맞다. 내 잘못.** `<S>/r1/data_state.py`의 조회 여섯은 `timescaledb_information.chunks`, `dimensions`, `pg_indexes`, `pg_stat_user_tables`, 설정 하나만 보고 `funding_rates`를 읽지 않는다. `Engine._record_funding_snapshot`(`engine.py` 2630~2678행)은 펀딩 비율과 출처로 `content_hash`를 만든다. 계수와 chunk 수는 행 내용의 지문이 아니다. 그러므로 "요약이 같으면 7.3절의 해시와도 같아야 한다"(1회차 8.4절 5)와 "앞뒤 data_state가 같아 D가 지켜졌다"(3.7절, 3.9절, 10절, O8)는 근거가 없었다. 바른 사실: Evidence 해시는 `FINDING_CLAIM`을 뺀 모든 표를 덮어(`evidence_schema.py` `HASH_TABLES`, `HASH_EXCLUDED_TABLES = {"FINDING_CLAIM"}`, `BacktestEvidenceSink.normalized_bytes`) `SOURCE_DATA_SNAPSHOT`의 `row_count`와 `content_hash`를 담는다. | Codex가 낸 두 안 가운데 더 단순한 쪽을 골랐다: 요약이 같다는 것을 같은 입력의 증거로 쓰지 않고, main과 브랜치를 잇달아 돌려 Evidence 해시가 같으면 그 해시에 든 스냅숏이 같은 입력의 증거가 된다. 해시가 다르면 main을 한 번 더 돌려(M2) 브랜치가 그때의 main과 같은지를 본다(3회차에 고친 문장이다. 2회차 판은 M2가 입력 변화와 코드 차이를 가른다고 적었지만 M2는 입력이 언제 왜 바뀌었는지 정하지 못한다, 15절 F1). 펀딩과 구간 내용의 지문을 새로 만드는 안은 측정 스크립트와 조회를 늘리고, 해시 비교가 이미 그 지문을 담으므로 고르지 않았다. 3.7절 마지막 줄, 3.9절 마지막 문단, 8.3절 D 줄, 8.4절 스크립트 표와 1~5단계(2a 신설), 10절, 11절 O8, 12절, `data_state.py` docstring. data_state는 전제 G와 구성을 보는 데에만 쓴다. |
| B4 | 풀림 | 맞다. 바꾼 것 없음 | 없음 |
| B5 | 풀리지 않음: 3.8절이 여전히 이 설계가 `crypto_data` 연결에 대해 64개 가정을 참으로 만든다고 말한다 | **맞다. 내 잘못.** 1회차 판 3.8절의 "이 설계는 그 가정을 백테스트의 `crypto_data` 연결에 대해서만 참으로 만들고"와 "정한다" 줄의 "머무는 잠금이 61 이하다"는 3.3절이 이미 관측으로 낮춘 값을 다시 보장처럼 썼다. 바른 사실: 코드가 정하는 것은 문장이 한 번에 하나라는 것, 문장 하나가 UTC 날짜 7개 이하를 읽는다는 것, 읽기 전용 연결이 문장을 서버에 준비하지 않는다는 것뿐이다(그래서 매개변수 있는 문장은 그 실행의 값으로 custom plan을 받고, 매개변수 없는 chunk 목록 조회는 simple query로 나가 custom과 generic의 구별이 없으며, 준비 끄기는 `signal_db` 연결에도 걸린다. 2회차 판은 "custom plan으로 계획된다"고만 적었고 3회차에 고쳤다, 15절 F2). chunk 7개는 전제 G에서, 61은 이 구성에서 잰 관계(F6)에서, 63은 전제 G와 D 아래의 표본(F21)에서 나온다. 측정 스크립트의 문장별 최댓값은 그 문장에 붙일 수 있는 표본만으로 내고, 전체 최댓값(`locks`)은 어느 문장에도 붙지 않은 표본까지 넣는다(`<S>/run_measure.py`의 잠금 poller. 2회차 판은 붙일 수 있는 표본만 적는다고 했고 3회차에 고쳤다, 15절 F2). | 3.8절의 표를 "코드로 정한다, 전제 G와 구성 아래에서 잰 관계, 전제 G와 D 아래의 표본, 정하지 못한다"로 다시 쓰고, 용량 산술(7,808, 6,400, 64 × 100)을 측정과 따로 적었다. 이 설계는 어느 연결에도 64개 상한을 보장하지 않는다고 적었다. 5.1절 주석과 10절 둘째 줄도 같은 뜻으로 고쳤다. |
| B6 | 풀리지 않음: 8.1절과 8.3절이 R5(b)를 HEAD에서 실패로 적었는데, HEAD는 `_history_floor`를 `None`으로 시작하고 `_engine`이 그대로 둔다 | **맞다. 내 잘못.** `data_feed.py` 140행 `self._history_floor: datetime \| None = None`, HEAD `runner._engine`(74~102행)은 `limit_history`를 부르지 않는다. 그러므로 R5(b)는 HEAD에서 통과하고 R5(a)만 실패한다. | 8.3절의 R5 줄을 단언별로 나누었다. 같은 방식으로 8.1절과 8.3절의 "HEAD에서 실패"를 모두 다시 따졌고, 틀린 셋을 더 찾았다(14.4절의 N5 줄, R14 두 줄, 그리고 HEAD 수집 전제). |

### 14.2 새 Blocking 셋

| # | 지적 | 내 확인 | 바꾼 곳 |
|---|---|---|---|
| R12 | 지정한 시간봉 합성 경로에서 마지막 1분 행은 `:59`에 열린다. 그 시각을 늦은 `end`로, 한 시간 이른 시각을 기준 `end`로 쓰면 실행 끝이 시간봉 격자 밖이고, Engine은 시계를 움직이기 전에 스냅숏을 기록하고 검사하므로 시계 소진에 닿지 못한다 | **맞다. 내 잘못.** 합성 1분 행은 2025-12-18 17:00부터 560시간이라 마지막 행이 2026-01-11 00:59에 열린다(`synthetic_dry_run.py` `BASE`, `WARMUP_HOURS`, `EVALUATION_HOURS` 71~73행, `minute_candles` 149행~). `Engine.run`은 `catalog.register`(566행)와 `_record_source_snapshots`(570행)를 루프(574행)보다 먼저 부르고, 1회차 판 설정이면 `build_ohlcv_gap_contract`가 정렬 오류를 낸다(F22). | R12를 격자 위의 두 `end`로 다시 썼다: 기준 `end` = 2026-01-11 00:00, 돌리는 설정은 `run_config()` 그대로(`end` = 01:00). 마지막 봉 `[00:00, 01:00)`의 1분 행 60개가 모두 있으므로 기록 단계를 지나 `_move_clock(01:00)`에서 `StopIteration`이 난다. HEAD에서도 같다. |
| R14 | 시험이 원본 조회마다 문장 여럿을 요구하는데 HEAD는 하나를 낸다. 두 하한 있는 SQL 상수가 글자가 같아 공유 `(query, params)` 기록만으로는 원본 호출을 가를 수 없다. `source_candles` 호출마다 문장을 기록하고 두 요청 범위가 모두 구간 경계를 건너게 하라 | **맞다. 내 잘못.** `_CANDLES_SINCE_SQL`과 `_SOURCE_CANDLES_SQL`은 글자가 같고 한 객체다(F10, `data_feed.py` 34~53행). 1회차 판 8.3절은 R14를 HEAD에서 "통과"로 적었지만 "문장이 둘 이상" 단언은 HEAD에서 깨진다. 범위가 경계를 건너는지도 정하지 않았다. reference 원본 조회의 범위 끝은 `_last_closed_boundary(tf, config.end)`(2591, 2625~2628행)라 `config.end`가 경계이면 `config.end`다. | R14를 다시 썼다: 평가 기간 8일 이상, 시작과 끝을 기록 시간봉의 경계에 두어 두 범위가 모두 `upper − (lower의 UTC 자정) > 7일`이다. `BacktestDataFeed.source_candles`를 감싸 호출마다 그 호출 동안의 문장을 적고, 호출마다 `read_windows`가 구간 둘 이상임을 먼저 확인한다. 8.3절 R14 두 줄을 HEAD 실패로 고쳤다. |
| H1 | `sweep()`은 `RunResult`를 돌려주지만 `walk_forward()`와 `is_oos()`는 run별 해시, 거래 수, integrity 상태가 없는 집계 사전을 돌려준다. 안쪽 run 결과를 따로 모아야 한다 | **맞다. 내 잘못.** `harness.py` `is_oos`(63~110행)와 `walk_forward`(112~129행)는 `dict[str, object]`를 돌려주고, 둘 다 안에서 `self.sweep`(72, 154행)을 부른다. `RunResult`(`engine.py` 226~237행)에 `evidence_hash`, `integrity_status`, `metrics.trade_count`가 있다. | H1을 다시 썼다: `sweep` 결과를 모으는 `RecordingHarness`를 두고 `monkeypatch.setattr(runner, "Harness", RecordingHarness)`로 바꾼다(`runner.py` 26행 import, 172행 `yield Harness(...)`). 기준도 같은 하위 클래스로 만든다. run별 해시, 거래 수, integrity와 run_id를 뺀 반환값을 견준다. |

### 14.3 그 밖의 사실 정정

| 지적 | 내 확인 | 바꾼 곳 |
|---|---|---|
| 3.9절: 시계 목표가 일정에 없는 경우는 목표가 일정 끝보다 늦으면 `StopIteration`도 낼 수 있다 | **맞다. 내 잘못.** `Engine._move_clock`(3104~3108행)은 `now() < target`인 동안 `advance()`를 부르고, `BacktestClock.advance`(`clock.py` 42~46행)는 일정 끝에서 `StopIteration("simulation schedule is exhausted")`를 낸다. 1회차 판 3.9절은 `ValueError`만 적었다(4.3절 sequence와 3.2절은 두 갈래를 맞게 적었다). | 3.9절 표의 둘째 줄 |
| 6.5절: psycopg는 기본 기준값 5에서 여섯 번째 실행에 준비한다 | **맞다. 내 잘못.** `PrepareManager.get`(`psycopg/_preparing.py` 58~80행)은 준비 없는 실행 수가 기준값 이상일 때 준비를 정하고, 그 수는 실행 뒤 `maybe_add_to_cache`(128~158행)가 더한다. 다섯 번이 준비 없이 돌고 여섯 번째가 준비된다. PostgreSQL은 그 prepared statement의 처음 다섯 번을 custom plan으로 돌리므로 generic plan을 처음 따지는 것은 열한 번째 실행이고, 이것은 F9의 측정(`generic_plans` 4, `custom_plans` 5, 열한 번째 1,709개)과 맞는다. 같은 잘못이 6.4절("다섯 번째 실행부터")에도 있었고 1절의 문장은 뜻이 모호했다. | F9에 psycopg의 규칙을 더했다. 1절, 6.4절, 6.5절 |
| M15가 하한 해제 호출 두 곳을 말하는데 5.2절에는 한 곳이다 | **맞다. 내 잘못.** 5.2절 `_clock_history`의 해제는 `finally` 안 `bounded.limit_history(None)` 한 줄이다. 4.5절 순서도의 두 상자(XF, F)가 같은 `finally`를 성공과 예외 두 갈래로 그린 것을 두 곳으로 읽었다. | M15를 한 줄 삭제로 고치고, 그 파괴를 잡는 시험에 R3과 R13을 더했다(하한이 남으면 두 번째 조회도 비어 `_engine`이 오류를 낸다). |

### 14.4 다시 따지며 더 찾은 것(Codex가 짚지 않은 것)

| 대상 | 무엇이 틀렸나 | 바꾼 곳 |
|---|---|---|
| 8.3절 "HEAD에서" 열의 전제 | 새 시험 파일이 새 이름(`read_windows`, `_EARLIEST_CHUNK_SQL`, `BoundedHistory`, `_clock_history`)을 모듈 맨 위에서 import하면 HEAD에서 파일 수집이 import 오류로 깨져, "HEAD 통과"로 적은 시험(N11, N13, N14, R7, R10~R12, H1 등)이 모두 오류가 된다. 설계가 이것을 정하지 않았다. `MinuteTable`도 `_EARLIEST_CHUNK_SQL`을 이름으로 알아보게 적혀 있었다. | 8.1절 머리에 수집 규칙(새 이름은 시험 안에서 모듈 속성으로 쓴다)을 두고, `MinuteTable`이 chunk 목록 조회를 SQL 글자로 알아보게 고쳤다. |
| 8.3절 4.6절 결측 봉 줄 | N5를 HEAD "통과"로 적었는데 같은 표의 4.3절 줄은 N5를 HEAD "실패"로 적었다. N5는 문장 단언 때문에 HEAD에서 실패한다. | 그 줄을 N5 실패, 기존 시험 통과로 고쳤다. |
| R8의 설정 | 시작을 `run_config()`보다 한 봉 이르게(`BASE − 1시간`) 당겨 합성 경로의 warm-up 여유 320봉에서 한 봉을 썼다. 고른 전략의 warm-up이 320봉을 다 쓰면 기대한 `ValueError` 전에 warm-up 오류가 난다. 확인된 결함은 아니고 전략 선택에 기대는 약점이다. | R12와 같은 모양으로, 기준 설정의 시작을 `BASE + 1시간`으로 늦추고 돌리는 설정은 R10이 끝까지 도는 `run_config()` 그대로 두었다. |
| R6의 가짜 연결 | 가짜 연결의 처음 `prepare_threshold`를 정하지 않아, 처음 값이 `None`이면 HEAD에서도 통과할 수 있었다. | 가짜 연결이 psycopg처럼 5로 시작한다고 적었다. |
| N8(결함 아님) | 모든 문장에 `("x",)`를 주는 stub이면 HEAD도 우연히 `TypeError`로 통과하지 않을까 의심했다. 확인하니 HEAD는 한 열 행에서 `ValueError("ohlcv_futures SELECT returned an unexpected row shape")`(`core_lib/candles.py` 56~57행)를 내므로 원래 단언도 HEAD에서 실패했다. 내 의심이 틀렸다. | 결함은 아니지만, stub이 chunk 목록 조회에만 `("x",)`를 주고 단언이 문구까지 보게 좁혀 다른 경로의 `TypeError`로 통과할 여지를 없앴다. |

### 14.5 확인 회차가 볼 곳

| 지적 | 볼 곳 |
|---|---|
| B3 | 3.7절 마지막 줄, 3.9절 마지막 문단, 8.3절의 3.9절 D 줄, 8.4절 스크립트 표의 `data_state.py` 줄과 1~5단계(2a 포함)와 그 아래 "판정 2의 근거", 10절 셋째 줄, 11절 O8, 12절, `<S>/r1/data_state.py` docstring |
| B5 | 3.8절 표와 그 아래 용량 산술 문단, 5.1절 `_READ_WINDOW_DAYS` 주석, 10절 둘째 줄 |
| B6 | 8.3절 머리 문단과 R5, N5(4.6절 결측 봉), R14 두 줄, 8.1절 머리의 수집 규칙과 `MinuteTable`, R6, N8 |
| R12 | 8.1절 R12 |
| R14 | 8.1절 R14, 8.3절 R14 두 줄 |
| H1 | 8.1절 H1 |
| 그 밖의 정정 | F9, 1절 다섯째 원인 문단, 3.9절 표 둘째 줄, 6.4절 둘째 항목, 6.5절 첫 문단, 8.6절 M15 |
| 14.4절 | 8.1절 R8 |

## 15. Codex 설계 검토 3회차와 조정

- 검토: Codex `gpt-6.2-sol`, reasoning xhigh(출력 머리의 `model:`과 `reasoning effort:` 줄, `<S>/codex_design_r3.out` 9, 13행. 3회차 판은
  8, 12행으로 잘못 적었고 4회차에 고쳤다). 14절까지의 판, HEAD `54f86cf`, `<S>`의 측정 스크립트를 정적으로 보았고 편집, 시험 실행, DB 접근은 없었다. 2회차의 B3, B5, R12, R14, H1, 3.9절과
  6.5절의 정정은 풀렸고, B6과 M15는 풀리지 않았으며, 새 Blocking 하나와 사실 정정 둘이 있었다. Blocking 3. 보고서는 같은 파일에서
  마지막으로 `codex`만 있는 줄(10581행) 뒤다.
- 조정: 지적마다 코드와 scratch 스크립트로 먼저 확인했다. **틀린 지적은 없었다.** 다섯 지적(B6, M15, 새 Blocking, 사실 정정 둘)이 모두
  맞고, 그 잘못은 이 설계의 것이며 내 것이다. 일부만 맞다고 할 만한 곳은 사실 정정 F2의 `signal_db` 부분 하나다: 설계가 틀린 것을
  주장했다기보다 3.4절과 3.8절이 그 연결을 말하지 않은 빠뜨림이었다. 확인하면서 같은 종류의 잘못을 더 찾아 함께 고쳤다(각 표의
  "내 확인" 열).
- DB에는 연결하지 않았다. 고친 scratch 파일은 `<S>/run_measure.py`와 `<S>/feed_equivalence.py`이고, 새로 둔 것은 `<S>/r1/check_lock_gate.py`와
  `<S>/r1/check_literal_windows.py`다. 두 새 스크립트는 DB 없이 돌았고 단언이 모두 지났다.
- 다이어그램: 4.2절 sequence에 `signal_db`(변경)와 `backtest_db`(기존) 연결 줄을 더했다. 형, 결정, 그 밖의 호출 흐름은 바뀌지 않았다.
- 이 절의 기록 가운데 15.1절 B6 줄의 R14 조치(`read_windows`를 (5) 뒤에서만 부른다)와 F2 줄이 남긴 3.8절의 "나머지 연결에 대해서는
  아무것도 바꾸지 않는다", 15.2절의 `check_lock_gate.py` 확인 범위는 4회차에서 모자라거나 틀린 것으로 확인되어 16절에서 바로잡았다.
  15.2절의 그 문장은 그 자리에서 고치고 표시했다.

### 15.1 2회차 지적의 확인 판정

| # | Codex 판정 | 내 확인 | 바꾼 곳 |
|---|---|---|---|
| B3 | 풀림 | 맞다. 바꾼 것 없음. 같은 문단들의 진단 범위는 F1에서 고쳤다. | 없음 |
| B5 | 풀림 | 맞다. 같은 3.8절에 연결 변경의 부풀림(F2)이 남아 있었다. | F2 |
| B6 | 풀리지 않음: R14가 기록된 문장을 보기 전에 없는 `read_windows`를 불러 HEAD에서 8.3절이 적은 까닭이 아니라 `AttributeError`로 실패한다. N5와 N9도 단언 순서를 살펴야 한다 | **맞다. 내 잘못.** 2회차 판 R14는 "호출마다 `read_windows(range_start, range_end)`가 구간 둘 이상"을 문장 단언보다 앞에 두었다. N5와 N9는 기대 구간을 `read_windows(...)`로 만들었으므로 HEAD에서 문장 수를 보기 전에 `AttributeError`가 난다. 2회차의 수집 규칙(새 이름은 시험 안에서 모듈 속성으로 쓴다)은 수집만 지켰고, 단언에서 새 이름을 언제 부르는지는 정하지 않았다. 다시 따지며 같은 결함을 더 찾았다. N6은 첫 문장을 "그 SQL"이라 적어 상수 비교로 읽힐 수 있었고 다음 문장의 기대값을 `read_windows(E, boundary)`로 만들었다. N12와 R13은 다시 읽은 구간 문장의 기대값을 정하지 않았다. 또 HEAD에서 "통과"로 적은 단언 가운데 HEAD에서 실패하는 단언 뒤에 있어 실제로는 평가되지 않는 것이 있었다: R5의 (b)와 (c)는 (a) 뒤, R6의 키와 포트 단언은 `read_only=True` 단언 뒤, R13의 오류와 catalog 호출, R14의 원본 행 수와 해시. | 8.1절 머리에 규칙 둘(새 이름으로 기대값을 만들지 않는다, HEAD에서 깨지는 단언을 맨 뒤에 둔다)을 두고, 공통 도구에 문자 그대로의 기대 구간 `W20`과 `W20_ALL`을 더했다. N5, N6, N7, N9, N12, R5, R6, R13, R14에 단언 순서를 적고 기대 구간을 문자 그대로의 datetime으로 바꾸었다(R13은 일곱 문장). R14는 문장 수 단언 (5) 뒤에서만 `read_windows`를 부르고, 그 앞의 전제는 datetime 산술로 확인한다. 8.3절의 "실패"마다 HEAD가 처음 어기는 단언을 적었다. 문자 그대로의 기대 구간이 5.1절 규칙과 같은지는 `<S>/r1/check_literal_windows.py`로 확인했다. |
| R12, R14, H1 | 풀림(R14의 HEAD 단언 순서 문제는 B6으로 셈) | 맞다 | R14는 B6에서 고쳤다 |
| 3.9절, 6.5절 | 풀림 | 맞다. 바꾼 것 없음 | 없음 |
| M15 | 풀리지 않음: `finally`의 유일한 호출을 지우면 빈 suite라 `SyntaxError`다. 호출을 `pass`로 바꾸면 R1, R2, R3, R5(b), R13이 해제 누락을 잡는다 | **맞다. 내 잘못.** 5.2절 `_clock_history`의 `finally:` 아래 문장은 `bounded.limit_history(None)` 하나뿐인데 2회차 판 M15는 "한 줄을 지운다"고 적었다. 잡는 시험에서 R2도 빠뜨렸다(R2의 가짜 feed는 예외 뒤 `limit_history(None)`이 불렸는지 본다). 8.6절을 다시 따져 같은 결함을 하나 더 찾았다: M10은 5.2절 `if read_only:` 블록의 유일한 문장을 지우는 것이라 주석만 남아 `SyntaxError`다. 문법 오류는 아니지만 적힌 대로는 하나로 정해지지 않는 파괴도 있었다. M11은 `raise`만 지우면 `SyntaxError`이고, M2는 `stop` 변수에 1분을 더하면 구간이 겹치지 않고 밀리며, M9는 마지막 줄만 지우면 `None`을 돌려주고, M12는 `_read_minutes`가 캐시 키를 받지 않아 적힌 대로 넣을 수 없다. M3, M4, M7은 바꿀 줄이 적혀 있지 않았다. | 8.6절 M15를 `pass`로 바꾸는 파괴로 고치고 R2를 더했다. M10도 `pass`로, M11은 두 줄을 함께 지우는 것으로 고쳤다. M2, M3, M4, M7, M9, M12는 바꿀 코드를 정했다(M12는 `candles`에서 읽기 전에 빈 값을 캐시에 넣는 한 줄). M4는 N5도 잡는다. |

### 15.2 새 Blocking

| 지적 | 내 확인 | 바꾼 곳 |
|---|---|---|
| 8.4절 2a는 표본이 하나도 붙지 않은 잠금 검사를 받아들일 수 있다. `peak_locks`가 0에서 시작하고, poller는 표본의 앞뒤로 같은 문장이 실행 중일 때만 그 값을 바꾼다. 보고하는 최댓값에 관찰된 표본을 요구하고, 표본이 없는 문장을 따로 보고하라 | **맞다. 내 잘못.** 고치기 전 `<S>/run_measure.py`의 `Statement.peak_locks`는 0에서 시작하고(90행), poller는 `current is before`일 때만 그것을 고치며(211~213행), 종류별 집계도 0에서 시작해 표본이 없는 문장의 0을 그대로 넣었다(371, 375행). 2회차 판 8.4절 2와 2a는 "표본 잠금 최댓값이 64 이하"만 요구했으므로 표본이 하나도 붙지 않은 실행이 0으로 통과할 수 있었다. 같은 결함이 3단계에도 있었다: `<S>/feed_equivalence.py`의 `summarize`가 모든 문장에 대해 `max(..., default=0)`을 냈다. 기록된 값을 다시 보니 7일 구간 문장 가운데 표본이 붙은 것은 원형 실행마다 35~39%였고, 원형 두 실행(`proto7_vessel`, `proto7_macd_unaligned2`)의 펀딩 문장은 표본이 하나도 없어 JSON에 최댓값 0이 남아 있었다(7.3절 표는 그 값을 적지 않았다). | `run_measure.py`에 `lock_summary`와 `lock_gate`를 더했다. 표본이 없는 문장은 최댓값이 `null`이고 `unsampled`로 센다. `lock_gate.passed`는 표본이 붙은 1분봉 문장이 1개 이상이고 그 최댓값이 64 이하이며 3매개변수 문장이 0개일 때만 참이고, 아니면 `reasons`에 까닭을 적는다. `feed_equivalence.py`의 `summarize`도 같은 집계를 쓴다. `<S>/r1/check_lock_gate.py`로 DB 없이 확인했다: 표본이 모두 없으면 거짓, 하나 붙고 61이면 참(4회차에 고친 문장이다. 3회차 판은 이 둘만 단언하고 65인 경우와 3매개변수 문장이 있는 경우는 출력만 했으며, 출력한 3매개변수 경우는 잠금도 7,791이라 하한 없는 읽기의 거부를 따로 보이지 못했다. 4회차에 두 거부를 따로 단언하게 고쳤다, 16절). 8.4절의 스크립트 표, 2, 2a, 3단계, 판정 근거(잠금 판정의 한계 문단), 3.3절의 인수 기준, 8.3절의 3.3절 줄, 10절 첫째와 둘째 줄을 고쳤다. 7.3절, 7.4절, 7.5절에서 문장 종류별 최댓값마다 표본이 붙은 문장 수를 적고, 표본이 없는 종류는 "표본 없음"으로 적었다. |

### 15.3 사실 정정 둘

| # | 지적 | 내 확인 | 바꾼 곳 |
|---|---|---|---|
| F1 | 8.4절이 해시 불일치로 진단할 수 있는 것을 부풀린다. `B == M2`는 M2와 같다는 것을 보일 뿐 입력 변화를 B 앞에 놓지 못한다. 설계 때의 원형과 다를 때는 내보낸 스냅숏 지문이 모두 같을 수 있다. 관찰한 차이를 적고 스냅숏이 설명하지 못하면 원인을 정하지 말라 | **맞다. 내 잘못.** 2회차 판 (나)는 "M1과 B 사이에 입력이 바뀌었음을 기록한다"고 적었지만, B와 M2가 같은 것은 입력이 B가 도는 동안 바뀐 경우와도 맞는다. 2a와 5단계는 해시가 다르면 "어느 입력이 설계 때와 달라졌는지", "설계 뒤에 입력이 바뀐 것"이라고 적었지만, `run_measure.py`의 `snapshots()`가 내보내는 것은 `SOURCE_DATA_SNAPSHOT`의 행뿐이고, 스냅숏에 들지 않는 입력(3.7절의 `turtle` 일봉 예)이나 원형과 브랜치의 코드 차이는 스냅숏을 바꾸지 않는다. 같은 부풀림("입력 변화와 코드 차이를 가른다")이 3.7절, 3.9절, 8.3절의 D 줄, 11절 O8, 14.1절 B3 줄에도 있었다. | 8.4절 2의 (나)와 (다), 2a, 5단계, 판정 근거 문단: 관찰한 스냅숏 차이만 적고, 스냅숏이 설명하지 못하면 원인을 정하지 않는다. 3.7절, 3.9절, 8.3절 D 줄, 11절 O8, 14.1절 B3 줄을 같은 뜻으로 고쳤다. 통과 기준(브랜치 해시가 같은 때에 돈 main 사본의 해시와 같다)은 바뀌지 않는다. |
| F2 | 3.8절과 14.1절이 연결 변경을 부풀린다. 의사 코드는 `crypto_data`만이 아니라 `signal_db`의 준비도 끈다. 매개변수 없는 chunk 목록 조회는 psycopg의 simple query 길로 가므로 "모든 문장이 custom plan"은 너무 넓다. poller는 문장별 귀속 검사 밖에서 전체 최댓값도 적는다 | **맞다. 내 잘못.** `runner.py` 119, 152행이 `signal_db`를 `read_only=True`로 열고, 5.2절의 `if read_only:`는 두 연결에 다 걸린다. 이 부분은 틀린 주장이라기보다 3.4절과 3.8절이 그 연결을 말하지 않은 빠뜨림이다. psycopg `_execute_send`(`psycopg/_cursor_base.py` 448~459행)는 준비하지 않는 문장이 매개변수가 비고 text 형식이면 `send_query`(simple query)를 쓴다. `_EARLIEST_CHUNK_SQL`은 매개변수 `()`로 그 길을 가므로 custom plan과 generic plan의 구별이 없다. 고치기 전 `run_measure.py`의 poller(204~207행)는 귀속과 상관없이 모든 표본으로 `max_worker`, `max_worker_shared`, `max_all_backends`를 적는다. 7.3절의 "잠금 최댓값" 열과 공유 테이블 몫 44가 그 값인데, 7.3절은 잠금을 "그때 실행 중인 문장에 붙였다"고만 적었고 3.8절과 14.1절은 표본을 문장에 붙인 값만 적는다고 했다. | 3.4절(두 연결, 문장의 두 길, `signal_db`의 결과는 같고 잠금은 재지 않았다). 더 찾은 것: 3.4절 마지막 문단은 7.3절 해시 비교가 이 변경을 덮는다고 적었지만 원형은 `crypto_data`에만 `--no-prepare`를 두었다(`<S>/proto7_*.json`의 `args.no_prepare`). `signal_db` 쪽은 8.4절 2의 브랜치 실행이 처음 덮는다고 고쳤다. 3.8절의 "코드로 정한다", "표본", "정하지 못한다" 줄, 3.3절의 44 설명, 4.2절 sequence의 연결 줄, 5.2절 아래 문단, 7.3절 머리 문단과 공유 테이블 몫 문장, 14.1절 B5 줄 |

### 15.4 확인 회차가 볼 곳

| 지적 | 볼 곳 |
|---|---|
| B6 | 8.1절 머리의 규칙 둘, 공통 도구 `W20`, N5, N6, N7, N9, N12, R5, R6, R13, R14, 8.3절 머리 문단과 "실패" 줄들, `<S>/r1/check_literal_windows.py` |
| M15 | 8.6절 M15, 그리고 M2, M3, M4, M7, M9, M10, M11, M12 |
| 새 Blocking | `<S>/run_measure.py`의 `lock_summary`, `lock_gate`, 종류별 집계, `statement_list`의 `peak_locks`, `<S>/feed_equivalence.py`의 `summarize`, `<S>/r1/check_lock_gate.py`, 8.4절 스크립트 표, 2, 2a, 3단계, 판정 근거, 3.3절 인수 기준, 8.3절 3.3절 줄, 10절, 7.3~7.5절의 표본 수 |
| F1 | 8.4절 2의 (나)와 (다), 2a, 5, 판정 근거, 3.7절 마지막 줄, 3.9절 마지막 문단, 8.3절 D 줄, 11절 O8, 14.1절 B3 |
| F2 | 3.4절, 3.8절 표, 3.3절의 44 설명, 4.2절 sequence, 5.2절 아래 문단, 7.3절 머리 문단, 14.1절 B5 |

## 16. Codex 설계 검토 4회차와 조정

- 검토: Codex `gpt-6.2-sol`, reasoning xhigh(출력 머리의 `model:`과 `reasoning effort:` 줄, `<S>/codex_design_r4.out` 9, 13행). 15절까지의
  판, HEAD `54f86cf`, `<S>`의 측정 스크립트를 정적으로 보았고 편집, 시험 실행, DB 접근은 없었다. 3회차의 M15와 8.6절의 다른 파괴, 잠금
  판정(3회차의 새 Blocking), 해시 불일치 진단(F1)은 풀렸고, B6은 R14 하나가 남아 풀리지 않았다. Non-blocking은 넷(연결 문장, 스냅숏 낱말,
  `check_lock_gate.py`, 15절의 줄 번호)이다. Blocking 1. 보고서는 같은 파일에서 마지막으로 `codex`만 있는 줄(8045행) 뒤다.
- 조정: 지적마다 코드와 scratch 스크립트로 먼저 확인했다. **틀린 지적은 없었다.** 다섯 지적이 모두 이 설계의 잘못이고, 그 잘못은 내
  것이다. 다시 따지며 같은 종류의 잘못을 더 찾아 함께 고쳤다(16.1절 B6 줄의 "더 찾은 것").
- DB에는 연결하지 않았다. 고친 scratch 파일은 `<S>/r1/check_lock_gate.py`이고, 새로 둔 것은 `<S>/r1/check_r14_head.py`다. 둘 다 DB 없이
  돌았고 단언이 모두 지났다(출력 `<S>/r1/check_lock_gate.out`, `<S>/r1/check_r14_head.out`). `check_r14_head.py`는 작업 트리의 HEAD 코드
  (제품 코드와 시험 코드는 아직 바뀌지 않았다)를 메모리 표로 돌렸고, Evidence는 `<S>/r1` 아래 임시 폴더에 쓰고 지웠으며, `-B`로 돌려
  저장소에 바이트코드를 쓰지 않았다. 돌린 뒤 `git status --porcelain --untracked-files=all`은 돌리기 전과 같았다.
- 다이어그램은 바뀌지 않았다. 바뀐 것은 시험 계획(8.1절 머리의 규칙, N5, N6, N9, N12, R1, R5, R6, R13, R14, 8.3절), 주장의 낱말(F14,
  3.7절, 3.8절, 3.9절, 7.3절, 8.4절, 10절, 11절 O8), 12절, 15절의 기록 셋이다.

### 16.1 3회차 지적의 확인 판정

| # | Codex 판정 | 내 확인 | 바꾼 곳 |
|---|---|---|---|
| B6 | 풀리지 않음: HEAD에서의 실패 순서는 맞지만 R14 (6)이 새 `data_feed.read_windows`로 기대값을 만들어 독립된 기대값이 아니다. 기대 구간을 문자 그대로 적고, 기대값이 튜플이면 기록도 튜플로 견주고, R6의 키 누락 오류는 HEAD가 빠진 키를 뒤에 붙이므로 접두어로 맞추라 | **맞다. 내 잘못.** 3회차에 R14 (6)을 (5) 뒤로 옮겨 HEAD 실패 지점만 맞추고, 8.1절 머리의 규칙(새 이름으로 기대값을 만들지 않는다)에 R14를 예외로 남겼다. 그러면 바뀐 뒤의 (6)은 시험 대상 함수로 기대값을 만들어, `read_windows`가 틀리면 기대값도 같이 틀린다. 문자 그대로 적지 못한 까닭은 R14가 자료와 설정을 정하지 않았기 때문이다. 원본 조회의 범위는 stream별 warm-up과 preload 자르기(`engine.py` 489~492행)에서 나오는데, 2회차와 3회차 판은 짝 지표 fixture를 "본뜬다"고만 적었다. 튜플 비교: `W20`과 `W20_ALL`은 튜플로 적혀 있는데 N5, N6, N9, N12는 "`(시작, 끝)` 목록"을 견준다고 적었다. Python에서 `list`와 `tuple`은 원소가 같아도 `==`가 거짓이므로 적힌 대로 짜면 바뀐 뒤에도 실패한다. R13의 일곱 문장도 무엇을 어떤 형으로 견주는지 적지 않았다. R6: HEAD `runner._connection`은 `f"env is missing PostgreSQL connection keys: {missing}"`(`runner.py` 43행)를 내므로, 2회차부터 적은 문구 전체 단언은 HEAD에서 깨지고 8.3절이 HEAD "통과"로 적은 앞쪽 단언이 실제로는 실패한다. 다른 오류 문구는 HEAD에서 고정 문자열임을 확인했다(`clock.py` 32, 45행, `data_feed.py` 237, 245, 260행, `engine.py` 507, 3108행, `runner.py` 47행, `core_lib/candles.py` 121행에서 `name`이 `volume`인 경우). 더 찾은 것: (1) N5와 N12의 "한 번에 재표본한 기대값"과 N9의 "한 번에 읽은 기대값"은 만드는 방법을 적지 않아, 시험 대상 feed로 기대값을 만들 여지가 있었다. (2) R1의 가짜 feed를 모듈 맨 위에서 `data_feed.BoundedHistory`의 하위 클래스로 두면 HEAD에서 수집이 깨지는데, 이것을 막는 말이 없었다. (3) 결함은 아니지만 R5 (a)는 (c)의 기준 조회가 같은 stub으로 읽으면 그 문장까지 기록에 섞여 무엇을 보는지 모호했다. | R14에 고정 자료(두 종목 1분 행 2026-01-06 00:00~2026-01-18 00:00), 지표와 전략(`_PAIRED_PROBE_SPEC`, `min_history` 20인 `_PairedStrategy` 모양), 설정(`_config()`에서 `start` 2026-01-10, `end` 2026-01-18), 그 자료에서 원본 조회 범위가 정해지는 까닭, 문자 그대로의 호출 (3)과 문장 (6)을 적었다. HEAD에서 (1)~(4)가 지나고 (5)에서 깨지며 (3)과 (6)의 값이 5.1절 규칙과 같다는 것을 `<S>/r1/check_r14_head.py`로 확인했다: 호출 `("BTCUSDT", 2026-01-09 04:00, 2026-01-18 00:00)`과 `("ETHUSDT", 2026-01-09 16:00, 2026-01-18 00:00)`, 호출마다 HEAD 문장 하나, `integrity_status` `passed`, warm-up `{(BTCUSDT, 1h): 20, (BTCUSDT, 4h): 2, (ETHUSDT, 4h): 2}`. 8.1절 머리의 규칙을 넷으로 늘렸다: 기대값은 문자 그대로이거나 기존 이름(`resample_confirmed_ohlcv`, 직접 만든 `Candle`)으로만 만들고 `read_windows`를 부르는 시험은 N1~N4뿐이다, 가짜 feed는 Protocol을 상속하지 않는다, 기록은 튜플로 모아 튜플 기대값과 견준다(1분 구간은 SQL 글자로 가른다), 오류 문구는 전체로 단언하되 R6의 키 누락만 접두어로 맞춘다. N5, N6, N9, N12, R13을 튜플 비교와 기존 이름의 기대값으로, R1과 R5를 위의 뜻으로, R6을 접두어 일치로 고쳤다. 8.3절 머리 문단과 R6, N5, N9, R14 줄 |
| M15와 8.6절의 다른 파괴 | 풀림. M3은 `append`를 적힌 `if`로 감싸고 루프의 전진은 그 밖에 두면 유효하다 | 맞다. 8.6절 M3은 "`windows.append((start, stop))`를 `if end - edge > span:` 아래로 넣는다"라 그 뜻이다. 바꾼 것 없음 | 없음 |
| 잠금 판정(3회차의 새 Blocking) | 풀림 | 맞다. 그 판정을 DB 없이 확인하는 스크립트의 단언 범위는 아래 16.2절에서 고쳤다 | 16.2절 |
| F1 해시 불일치 진단 | 풀림. 다만 비교하는 기록을 "내보낸 스냅숏 필드"라고 부르라(아래 16.2절) | 맞다 | 16.2절 |
| F2 연결 | 연결 의사 코드와 3.4절은 풀림. 3.8절은 아직 다른 연결에 아무것도 바꾸지 않는다고 말해 `signal_db`의 준비 끄기와 어긋난다(Non-blocking) | **맞다. 내 잘못.** 3.8절 용량 산술 문단의 "나머지 연결에 대해서는 아무것도 바꾸지 않는다"는 같은 절 표의 "코드로 정한다" 줄과 3.4절(`signal_db` 연결의 `prepare_threshold=None`)과 어긋난다. 3회차에 표만 고치고 그 문단을 놓쳤다. | 3.8절 용량 산술 문단: 바꾸는 것은 `signal_db` 연결의 준비 끄기 하나이고 그 잠금은 재지 않았으며, `backtest_db`와 다른 클라이언트의 연결은 바꾸지 않는다 |

### 16.2 Non-blocking

| 지적 | 내 확인 | 바꾼 곳 |
|---|---|---|
| 비교하는 기록을 "내보낸 스냅숏 필드"라고 불러라. `snapshots()`는 `note` 같은 열을 내보내지 않는다 | **맞다. 내 잘못.** `<S>/run_measure.py`의 `snapshots()`(314~323행)는 `SOURCE_DATA_SNAPSHOT`의 여덟 열(`snapshot_id`, `source_kind`, `symbol`, `timeframe`, `range_start`, `range_end`, `row_count`, `content_hash`)만 내보내고 `source_ref`, `exchange`, `resampled_from`, `gap_count`, `fallback_used`, `fallback_count`, `note`를 내보내지 않는다(`evidence_schema.py` 226~254행). Evidence 해시는 `run_id`만 빼고 그 열들도 덮는다(`HASH_GLOBAL_EXCLUDED_COLUMNS`, `evidence_schema.py` 78행). 그러므로 3회차 판이 "스냅숏 행이 모두 같은데 해시가 다르면"이라 적은 경우에는 내보내지 않은 열의 차이도 원인 후보이고, 보고서의 행을 `SOURCE_DATA_SNAPSHOT` 그 자체처럼 적은 문장은 보고서가 보이는 것보다 넓었다. | 3.7절에 "내보낸 스냅숏 필드"를 정의하고(같은 입력의 근거는 언제나 해시이고, 내보낸 필드는 관찰을 적는 데에만 쓴다), F14, 3.7절의 재실행 문장, 3.9절 마지막 문단, 7.3절의 문장과 기준값 표 머리, 8.4절 2의 (가)(나)(다), 2a, 5, 판정 근거, 10절 셋째 줄, 11절 O8을 그 낱말로 고쳤다. 해시가 덮는 것을 말하는 문장(3.9절, 8.3절 D 줄, 10절)은 `SOURCE_DATA_SNAPSHOT`으로 두고 "`run_id`를 뺀 모든 열"을 적었다. |
| `check_lock_gate.py`는 표본 없음과 61의 경우만 단언하고 65와 하한 없는 경우는 출력만 한다. 출력한 하한 없는 경우는 잠금도 64를 넘어 하한 없는 읽기의 거부를 따로 보이지 못한다 | **맞다. 내 잘못.** 3회차 판은 두 경우를 `print`만 했고, 하한 없는 경우의 잠금이 7,791이라 초과와 하한 없는 읽기 두 까닭이 함께 났다. 그런데 15.2절은 네 경우를 "확인했다"고 적었다. | `<S>/r1/check_lock_gate.py`가 경우마다 `passed`와 `reasons` 전체를 단언한다: 표본 없음(그 까닭 하나), 표본 최댓값 61과 64(통과), 3매개변수 문장 없이 65(초과 까닭 하나), 표본 최댓값 61에 3매개변수 문장이 표본 40으로 붙은 경우와 표본 없이 있는 경우(둘 다 하한 없는 읽기 까닭 하나). 출력 `<S>/r1/check_lock_gate.out`. 12절, 15.2절(그 자리에서 고치고 표시했다). 측정 스크립트 `run_measure.py`의 `lock_gate` 자체는 바뀌지 않았다. |
| 3회차 기록의 모델과 수준은 `codex_design_r3.out` 9, 13행이다 | **맞다. 내 잘못.** 15절 머리는 8, 12행으로 적었다. 2회차(14절)와 4회차 기록도 9, 13행이다. | 15절 머리 |

### 16.3 확인 회차가 볼 곳

| 지적 | 볼 곳 |
|---|---|
| B6 | 8.1절 머리의 규칙 넷, N5, N6, N9, N12, R1, R5, R6, R13, R14, 8.3절 머리 문단과 R6, N5, N9, R14 줄, `<S>/r1/check_r14_head.py`, `<S>/r1/check_r14_head.out` |
| F2 연결 | 3.8절 용량 산술 문단 |
| 내보낸 스냅숏 필드 | 3.7절의 정의와 재실행 문장, F14, 3.9절 마지막 문단, 7.3절, 8.4절 2, 2a, 5, 판정 근거, 10절, 11절 O8 |
| 잠금 판정의 오프라인 확인 | `<S>/r1/check_lock_gate.py`, `<S>/r1/check_lock_gate.out`, 12절, 15.2절 |
| 15절 줄 번호 | 15절 머리 |
