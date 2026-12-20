# 이슈 #106 인수 시험(7단계) 기록: 1분봉 조회 분할과 runner 시계 조회의 하한을 일부러 깨뜨리고 시험이 잡는지 확인한다

- 브랜치: `fix/issue-106-candle-read-lock-limit`
- 기준 스냅숏: HEAD `648971c`(코드 리뷰를 마친 diff를 작업 세션이 로컬에 커밋한 것, 설계 커밋 `a6a8c65` 위)
- 설계: `docs/design-issue-106-candle-read-lock-limit.md` 8.1절(새 시험), 8.3절(시험 계획 표), 8.6절(파괴 M1~M15)
- 수행: 7단계 stage agent(Opus 5.5, effort high), 2026-12-18

## 1. 방법

| 항목 | 값 |
|---|---|
| 시작 시 `git status --porcelain --untracked-files=all` | `?? .env.bak-m4pro` 한 줄이고, 작업 세션이 저장한 기준선(세션 scratch 디렉터리의 `baseline_106.txt`)과 같았다. |
| 파괴 전 시험 | 아래 세 파일이 103 passed였다. |
| 파괴 적용 | 세션 scratch 디렉터리의 `accept106/mutate.py`가 파괴 하나마다 대상 파일의 원본 바이트를 메모리에 두고, 정확한 문자열 치환(일치가 정확히 1회임을 확인)으로 파괴를 넣었다. 한 번에 파괴 하나만 넣었다. |
| 파괴마다 돌린 시험 | 저장소 루트에서 `.venv/bin/python -m pytest services/backtest-service/tests/test_candle_read_windows.py services/backtest-service/tests/test_runner_clock_read.py services/backtest-service/tests/test_input_execution_adapters.py -q -rf -p no:cacheprovider`. 잡은 시험을 모두 적기 위해 `-x`는 쓰지 않았다. 출력은 `accept106/<번호>.log`에 남겼다. `-m integration`과 `-m acceptance` 시험은 돌리지 않았다. |
| bytecode | 파괴마다 다른 `PYTHONPYCACHEPREFIX`(`pyc_accept_<번호>`)를 썼다. 같은 초, 같은 크기의 편집이 옛 bytecode를 다시 쓰는 일을 막기 위해서다. |
| 되돌리기 | 시험이 끝나면(예외가 나도 `finally`에서) 원본 바이트를 그대로 다시 썼고, 다시 읽은 바이트가 원본과 같음을 파괴마다 확인했다(15건 모두 같음). 마지막에 두 파일의 `git hash-object`가 `git rev-parse HEAD:<파일>`과 같았고, `git diff --stat -- services`는 비어 있었다. `git checkout`, `git reset`, `git stash`는 쓰지 않았다. |
| 데이터베이스 | 쓰지도 읽지도 않았다. 세 시험 파일은 PostgreSQL에 연결하지 않고 메모리 stub만 쓴다. |

시험 이름은 설계 8.1절의 번호로 줄여 쓴다. N1~N14는 `services/backtest-service/tests/test_candle_read_windows.py`, R1~R14와 H1은 `services/backtest-service/tests/test_runner_clock_read.py`의 시험이다. 매개변수가 있는 시험은 실패한 경우 수를 괄호에 적는다(R5는 4경우, R9는 3경우, R10은 2경우, N1과 N2는 28경우, N7은 2경우). 기존 시험은 다음처럼 줄여 쓴다. 모두 `services/backtest-service/tests/test_input_execution_adapters.py`에 있다.

| 줄임 | 시험 |
|---|---|
| IEA-resample | `test_data_feed_resamples_complete_1m_rows_and_enforces_up_to` |
| IEA-discard | `test_data_feed_discards_and_counts_absent_source_buckets` |
| IEA-delegate | `test_data_feed_delegates_resampling_to_the_shared_core_calculation` |
| IEA-incomplete | `test_data_feed_rejects_present_but_incomplete_source_rows` |
| IEA-source | `test_source_candles_use_an_independent_bounded_value_query` |

`DF`는 `services/backtest-service/backtest_service/adapters/data_feed.py`, `RN`은 `services/backtest-service/backtest_service/runner.py`다.

## 2. 파괴별 결과

### M1. 구간 길이를 8일로 늘린다

| 항목 | 값 |
|---|---|
| 바꾼 것 | `DF`의 `_READ_WINDOW_DAYS = 7`을 `_READ_WINDOW_DAYS = 8`로 바꾸었다. |
| 설계가 요구한 시험 | N2 |
| 잡은 시험 | N2(17경우), N3, N4, N5, N6, N9, N12, R13, R14. 25 failed, 78 passed. |
| 결과 | 잡혔다. N2는 구간이 닿는 UTC 날짜 수가 7을 넘는다는 단언에서 실패했다. 나머지는 문자 그대로 적은 구간 튜플(`W20`, `W20_ALL`, R13의 일곱 문장, R14의 네 문장)과 달라 실패했다. |
| 되돌림 확인 | 원본 바이트와 같음 |

### M2. 구간 끝을 1분 늘려 경계의 분이 두 구간에 들게 한다

| 항목 | 값 |
|---|---|
| 바꾼 것 | `read_windows`의 `windows.append((start, stop))`를 `windows.append((start, stop + timedelta(minutes=1)))`로 바꾸었다. `stop` 변수는 그대로라 다음 구간의 시작은 바뀌지 않는다. |
| 설계가 요구한 시험 | N1, N5, N9 |
| 잡은 시험 | N1(28경우), N2(28경우), N3, N4, N5, N6, N9, N11, N12, R5(4경우), R8, R9(`before-the-engine-floor`, `in-warm-up`), R10(2경우), R11, R12, R13, R14, H1, IEA-resample, IEA-source. 79 failed, 24 passed. |
| 결과 | 잡혔다. 요구한 세 시험이 모두 실패했다. 범위가 하나의 구간인 기존 시험도 끝이 1분 늘어 매개변수 단언에서 실패했다. |
| 되돌림 확인 | 원본 바이트와 같음 |

### M3. 마지막 부분 구간을 빠뜨린다

| 항목 | 값 |
|---|---|
| 바꾼 것 | `read_windows`의 `windows.append((start, stop))`를 `if end - edge > span:` 아래로 넣었다. 꽉 찬 7일 구간만 남고 마지막 구간(또는 구간 하나뿐인 범위 전체)이 빠진다. |
| 설계가 요구한 시험 | N1, N5 |
| 잡은 시험 | N1(28경우), N2(28경우), N3, N4, N5, N6, N9, N12, R5(4경우), R8, R9(`before-the-engine-floor`), R10(2경우), R11, R12, R13, R14, H1, IEA-resample, IEA-discard, IEA-delegate, IEA-incomplete, IEA-source. 80 failed, 23 passed. |
| 결과 | 잡혔다. |
| 되돌림 확인 | 원본 바이트와 같음 |

### M4. 자르는 시각을 `lower`의 자정이 아니라 `lower + 7일`로 둔다

| 항목 | 값 |
|---|---|
| 바꾼 것 | `read_windows`의 `edge = start.replace(hour=0, minute=0, second=0, microsecond=0)`를 `edge = start`로 바꾸었다. |
| 설계가 요구한 시험 | N2, N5 |
| 잡은 시험 | N2(14경우), N4, N5, N9, N12, R13, R14. 20 failed, 83 passed. |
| 결과 | 잡혔다. N2는 구간 사이의 경계가 UTC 자정이 아니라는 단언과 날짜 수 단언에서 실패했다. N2의 나머지 14경우는 `lower`가 자정이라 이 파괴가 아무것도 바꾸지 않는 경우다. |
| 되돌림 확인 | 원본 바이트와 같음 |

### M5. 구간을 거꾸로 읽는다

| 항목 | 값 |
|---|---|
| 바꾼 것 | `_read_minutes`의 `for start, stop in read_windows(lower, upper):`를 `for start, stop in reversed(read_windows(lower, upper)):`로 바꾸었다. |
| 설계가 요구한 시험 | N5, N9 |
| 잡은 시험 | N5, N6, N9, N12, R5(4경우), R8, R9(`before-the-engine-floor`), R10(`1h`), R11, R12, R13, R14, H1. 16 failed, 87 passed. |
| 결과 | 잡혔다. 행의 시간 순서가 깨져 재표본 결과와 문장 순서 단언이 실패했다. |
| 되돌림 확인 | 원본 바이트와 같음 |

### M6. 하한 없는 조회가 chunk 목록 대신 `boundary − 7일`에서 시작한다

| 항목 | 값 |
|---|---|
| 바꾼 것 | `candles`의 `lower = floor if floor is not None else self._earliest_stored()`를 `lower = floor if floor is not None else boundary - timedelta(days=7)`로 바꾸었다. |
| 설계가 요구한 시험 | N6 |
| 잡은 시험 | N6, N7(2경우), N8, R10(`1h`), R11, R13, H1, IEA-resample, IEA-discard, IEA-delegate. 11 failed, 92 passed. |
| 결과 | 잡혔다. N6은 결과 단언(첫 4h 봉이 2026-01-14로 늦어진다)에서, N7은 chunk 목록 조회가 없다는 문장 단언에서, N8은 `TypeError`가 나지 않아 실패했다. Engine 경로의 시험은 오래된 이력을 잃어 `Clock schedule does not contain the required candle instant`로 실패했다. |
| 되돌림 확인 | 원본 바이트와 같음 |

### M7. `_clock_history`의 `finally`를 없애고 성공할 때만 하한을 푼다

| 항목 | 값 |
|---|---|
| 바꾼 것 | `RN`의 `_clock_history`에서 `try:`와 `finally:` 두 줄을 지우고 그 아래 두 문장(`history = feed.candles(...)`, `bounded.limit_history(None)`)을 한 단계 내어 썼다. |
| 설계가 요구한 시험 | R2 |
| 잡은 시험 | R2. 1 failed, 102 passed. |
| 결과 | 잡혔다. 예외 뒤의 호출 기록에 `('limit_history', None)`이 없어 실패했다. |
| 되돌림 확인 | 원본 바이트와 같음 |

### M8. runner의 하한을 `config.start + 시간봉 길이`로 둔다

| 항목 | 값 |
|---|---|
| 바꾼 것 | `_clock_history`의 `bounded.limit_history(config.start)`를 `config.start`에 시간봉 길이(1m는 1분, 1h는 60분, 4h는 240분, 1d는 1,440분)를 더한 값으로 바꾸었다. |
| 설계가 요구한 시험 | R1, R5, R10 |
| 잡은 시험 | R1, R2, R3, R5(4경우), R9(`before-the-engine-floor`), R10(2경우), R11, R12, R13, R14, H1. 15 failed, 88 passed. |
| 결과 | 잡혔다. R1~R3은 `limit_history`의 인자가 문자 그대로 적은 `config.start`와 달라 실패했다. R5는 첫 평가 봉의 시각이 일정에 없다는 단언과 첫 1분 문장의 시작 단언에서, Engine 경로의 시험은 `Clock schedule does not contain the required candle instant`로 실패했다. |
| 되돌림 확인 | 원본 바이트와 같음 |

### M9. 하한 조회가 비었을 때의 재조회를 없앤다

| 항목 | 값 |
|---|---|
| 바꾼 것 | `_clock_history`의 `if history:`, `return history`, 마지막 `return feed.candles(...)` 세 줄을 `return history` 한 줄로 바꾸었다. |
| 설계가 요구한 시험 | R3, R13 |
| 잡은 시험 | R3, R13. 2 failed, 101 passed. |
| 결과 | 잡혔다. |
| 되돌림 확인 | 원본 바이트와 같음 |

### M10. `prepare_threshold = None`을 없앤다

| 항목 | 값 |
|---|---|
| 바꾼 것 | `RN`의 `_connection`에서 `if read_only:` 블록의 `connection.prepare_threshold = None`을 `pass`로 바꾸었다. |
| 설계가 요구한 시험 | R6 |
| 잡은 시험 | R6. 1 failed, 102 passed. |
| 결과 | 잡혔다. `assert 5 is None`(가짜 연결의 처음 값 5가 남았다)에서 실패했다. |
| 되돌림 확인 | 원본 바이트와 같음 |

### M11. `source_candles`의 `start >= end` 검사를 지운다

| 항목 | 값 |
|---|---|
| 바꾼 것 | `DF`의 `source_candles`에서 `if start >= end:`와 그 아래 `raise ValueError("source validation range must be positive")` 두 줄을 함께 지웠다. |
| 설계가 요구한 시험 | N13 |
| 잡은 시험 | N13. 1 failed, 102 passed. |
| 결과 | 잡혔다. `DID NOT RAISE ValueError`로 실패했다. `read_windows`가 빈 튜플을 내므로 문장은 나가지 않지만, 시험이 오류를 먼저 단언하므로 잡힌다. |
| 되돌림 확인 | 원본 바이트와 같음 |

### M12. 실패한 시도의 값이 캐시에 남게 한다

| 항목 | 값 |
|---|---|
| 바꾼 것 | `candles`의 `if rows is None:` 아래, `lower = ...` 줄 앞에 `self._source_cache[source_key] = ()` 한 줄을 넣었다. |
| 설계가 요구한 시험 | N12 |
| 잡은 시험 | N12. 1 failed, 102 passed. |
| 결과 | 잡혔다. 다시 부른 뒤 받은 1분 문장의 구간 튜플이 `()`로 `W20`과 달라 실패했다(빈 값이 캐시에 남아 다시 읽지 않았다). |
| 되돌림 확인 | 원본 바이트와 같음 |

### M13. `read_windows`를 측정 원형처럼 마지막 구간 뒤에도 자르는 시각을 더하게 되돌린다

| 항목 | 값 |
|---|---|
| 바꾼 것 | `read_windows`의 `stop = edge + span if end - edge > span else end`를 `stop = min(edge + span, end)`로 바꾸었다. 덧셈을 비교 전에 늘 하므로 `datetime.max` 근처에서 넘친다. |
| 설계가 요구한 시험 | N3 |
| 잡은 시험 | N3. 1 failed, 102 passed. |
| 결과 | 잡혔다. `OverflowError: date value out of range`로 실패했다. 다른 결과는 원형과 같으므로 다른 시험은 지난다. |
| 되돌림 확인 | 원본 바이트와 같음 |

### M14. `_engine`이 `_clock_history` 대신 하한 없는 `feed.candles`를 그대로 부른다

| 항목 | 값 |
|---|---|
| 바꾼 것 | `RN`의 `_engine`에서 `history = _clock_history(feed, config)`를 `history = feed.candles(config.symbol, config.timeframe, config.end)`로 바꾸었다. |
| 설계가 요구한 시험 | R5(a), R9(1)(2), R13 |
| 잡은 시험 | R5(4경우), R8, R9(`before-the-engine-floor`, `in-warm-up`), R11, R13. 9 failed, 94 passed. |
| 결과 | 잡혔다. R5는 단언 (a)(첫 1분 문장의 시작이 `config.start`, `test_runner_clock_read.py` 439행)에서 실패했다. R9의 두 경우는 `_engine`에서 `TypeError: volume must be returned as Decimal`로, R11은 단언 (4)(660행)에서, R13은 문자 그대로 적은 일곱 문장 단언(687행, 첫 문장이 chunk 목록 조회다)에서 실패했다. R8은 일정이 다시 저장된 처음부터 있어 이른 시작이 오류 없이 돌아 실패했다. 8.3절이 HEAD에 대해 적은 결과와 같다. |
| 되돌림 확인 | 원본 바이트와 같음 |

### M15. `_clock_history`가 하한을 풀지 않는다

| 항목 | 값 |
|---|---|
| 바꾼 것 | `_clock_history`의 `finally` 안 `bounded.limit_history(None)`을 `pass`로 바꾸었다. |
| 설계가 요구한 시험 | R1, R2, R5(b), R3, R13 |
| 잡은 시험 | R1, R2, R3, R5(4경우), R13. 8 failed, 95 passed. |
| 결과 | 잡혔다. R1과 R2는 호출 기록에 `('limit_history', None)`이 없어, R3은 두 번째 조회 앞의 해제가 없어 실패했다. R5는 단언 (b)(425행, `_history_floor`가 `config.start`로 남았다)에서, R13은 `_engine`이 `ValueError: simulation schedule must not be empty`를 내어 실패했다. 설계가 예상한 다섯 시험과 실패 까닭이 모두 같다. |
| 되돌림 확인 | 원본 바이트와 같음 |

## 3. 요약과 판정

| # | 요구한 시험이 모두 실패했는가 | 실패 수 | 되돌림 |
|---|---|---|---|
| M1 | 예 | 25 | 확인 |
| M2 | 예 | 79 | 확인 |
| M3 | 예 | 80 | 확인 |
| M4 | 예 | 20 | 확인 |
| M5 | 예 | 16 | 확인 |
| M6 | 예 | 11 | 확인 |
| M7 | 예 | 1 | 확인 |
| M8 | 예 | 15 | 확인 |
| M9 | 예 | 2 | 확인 |
| M10 | 예 | 1 | 확인 |
| M11 | 예 | 1 | 확인 |
| M12 | 예 | 1 | 확인 |
| M13 | 예 | 1 | 확인 |
| M14 | 예 | 9 | 확인 |
| M15 | 예 | 8 | 확인 |

열다섯 파괴가 모두 시험에 잡혔고, 통과한 파괴는 없었다. 그래서 빠진 시험이나 무효인 파괴로 판정할 것이 없다. 모든 파괴는 `SyntaxError`나 import 오류 없이 수집되었고(파괴마다 통과한 시험이 함께 있다), 실패는 모두 설계가 적은 단언이나 그 단언이 지키는 동작에서 났다.

잡을 시험이 없는 것은 하나다. 설계 6.5절의 시험 쪽 연결 도우미 변경(`services/backtest-service/tests/test_acceptance_e2e.py`와 `services/backtest-service/tests/test_integration_postgres_adapters.py`의 `_connect`에 `autocommit=True, prepare_threshold=None`을 더한 것)은 그 시험들이 `-m acceptance`, `-m integration` 층이라 이 이슈에서 돌지 않으므로 파괴하지 않았고, 잡을 시험도 없다. QA에서 ruff와 mypy만 이 줄을 본다.

## 4. worker 측정 기록

아래는 작업 세션(worker)이 7단계 전후에 설계 8.4절의 방법으로 이미 잰 값이고, 이 인수 시험이 새로 잰 것이 아니다. 모두 세션 scratch 디렉터리(`/private/tmp/claude-501/s/732617561823/scratchpad`)의 파일에서 옮겼다. main 쪽은 `git archive`로 만든 main 사본(`main-54f86cf`)의 한 문장 reader이고(`reader.single_statement_reader`가 참), 브랜치 쪽은 저장소 작업 트리의 코드다(거짓, `prepare_threshold`가 `null`).

### 4.1 기준 세 설정의 main과 브랜치(파일 `after_main_<설정>.json`, `after_branch_<설정>.json`)

| 설정 | Evidence 해시(main과 브랜치가 같다) | 스냅숏 필드 | 거래 수 | `dropped_bucket_count` | 브랜치 `lock_gate` | main `lock_gate` |
|---|---|---|---|---|---|---|
| `supertrend-ema200-flip`, `turtle`, 4h, 2022-01-01~2025-01-01(`st_turtle`) | `b9ad4db4cf4abd1ebf3bd3acf7815ef26d655f9029f105184132c55cff53ff90` | 세 행 모두 같다 | 117, 117 | 1, 1 | 통과. 1분봉 문장 495개 가운데 표본이 붙은 것 182개, 붙지 않은 것 313개, 표본 최댓값 62, 3매개변수 문장 0개 | 실패. 표본 최댓값 10,177, 하한 없는 문장 1개 |
| `macd-ema200-zero-line`, `manual`, 4h, 같은 기간(`macd_manual`) | `e5dec52edc43aab1040416ce3d180b93abad4fcf9df56d54ff52fd7c5a68bf5b` | 세 행 모두 같다 | 79, 79 | 0, 0 | 통과. 495개 가운데 표본 169개, 붙지 않은 것 326개, 표본 최댓값 63, 3매개변수 문장 0개 | 실패. 표본 최댓값 10,201, 하한 없는 문장 1개 |
| `vessel-reference`, `manual`, 1h, 2024-01-01~2025-01-01(`vessel`) | `0b3b81694d707d194257ab350bf64cd05407f55a8aa208d39e499dbed1b546e6` | 세 행 모두 같다 | 662, 662 | 0, 0 | 통과. 159개 가운데 표본 55개, 붙지 않은 것 104개, 표본 최댓값 61, 3매개변수 문장 0개 | 실패. 표본 최댓값 10,199, 하한 없는 문장 1개 |

세 설정 모두 main과 브랜치의 Evidence 해시가 같으므로 설계 8.4절 판정 2의 (가)에 해당하고, M2 재실행은 필요하지 않았다. 스냅숏 필드는 내보낸 세 행(1분봉, 4h 또는 1h 봉, 펀딩)의 `range_start`, `range_end`, 행 수, `content_hash`가 모두 같았다. main은 runner의 시계 조회가 하한 없는 한 문장으로 1만 개 남짓의 잠금(`max_locks_per_transaction` 64의 백 배가 넘는다)을 잡았고, 브랜치의 1분봉 문장은 모두 7일 이하 구간이었다(`max_span_days` 7.0).

### 4.2 종료일 2026-12-04 실행(파일 `after_branch_st_turtle_2526.json`)

`supertrend-ema200-flip`, `turtle`, 4h, 2025-01-01~2026-12-04를 브랜치에서만 돌렸다. `integrity_status`가 `passed`이고 Evidence 해시는 `97814484e00c86bb4ba4fe2e21aa33bb09e4a777d41c8eb6e7aec61f5fbdd37c`로 설계 7.3절의 원형 해시와 같다. 거래 수 83, `dropped_bucket_count` 1이다. `lock_gate`는 통과했다(1분봉 문장 327개 가운데 표본이 붙은 것 120개, 붙지 않은 것 207개, 표본 최댓값 61, 3매개변수 문장 0개). 같은 설정은 main에서 runner의 첫 조회가 `OutOfMemory: out of shared memory`로 실패했다(설계 2절 F12, 잠금 12,661개). 공유 잠금 테이블을 다시 채우지 않도록 main은 다시 돌리지 않았다.

### 4.3 저장된 전체 기간을 요구하는 세 조회(파일 `after_feed_equivalence.json`)

시험 대상 reader는 브랜치의 것이고(`single_statement_reader`가 거짓), 기준 reader는 main 사본의 `data_feed.py`다.

| 조회 | 문장 수 | 행 수 | 표본이 붙은 문장, 붙지 않은 문장 | 표본 최댓값 | `lock_gate` |
|---|---|---|---|---|---|
| A1 하한 있는 4h 전체 | 284 | 2,854,080 | 129, 155 | 61 | 통과 |
| A2 하한 없는 4h 전체(chunk 목록 조회 1개 포함) | 285 | 2,854,081 | 93, 192 | 61 | 통과 |
| A3 `source_candles` 전체 | 284 | 2,854,080 | 80, 204 | 61 | 통과 |

결과 파일에 적힌 A1~A3의 표본 최댓값은 셋 다 61이다. 이 기록을 맡길 때 전달된 값(63, 61, 61)과 A1이 다르므로 파일의 값을 적었다.

main의 한 문장과 견줄 수 있는 범위(B)에서는 main의 하한 없는 한 문장(1,843,200행, 표본 최댓값 10,235, `lock_gate` 실패)과 브랜치의 나눈 읽기(문장 184개, 표본 최댓값 61, `lock_gate` 통과)가 같은 행(`B_rows_equal` 참, 두 쪽 1,843,200행), 같은 4h 봉(`B_unfloored_4h_equal` 참), 같은 `dropped_bucket_count`(0, 0), 같은 `source_candles`(`B_source_equal` 참, 두 쪽 1,843,200개)를 냈다.

### 4.4 측정 전후의 chunk 기하와 구성(파일 `after_state_before.json`, `after_state_after.json`)

두 파일이 같다. chunk 1,982개(2021-07-01 00:00 UTC부터 2026-12-04 00:00 UTC까지), 압축되지 않은 chunk 0, 어긋난 chunk 0, 차원 간격 1일, 인덱스 3, `max_locks_per_transaction` 64, chunk 쓰기 누적 0이다. 그래서 4.1~4.3의 잠금 값은 설계 3.3절의 구성 아래에서 잰 것이다.

### 4.5 측정 스크립트 문제로 다시 돈 첫 묶음

첫 측정 묶음은 main과 브랜치 모두에서 실패했다. scratch 라벨에 밑줄(`_`)이 들어 있었기 때문이고, 이것은 측정 스크립트의 입력 문제이지 코드의 문제가 아니다. 라벨을 하이픈으로 바꾸어(`st-turtle`, `macd-manual`, `vessel`, `st-turtle-2526`) 다시 돌린 결과가 위의 값이다. 출력 파일 이름의 밑줄은 `--out` 경로일 뿐이고 라벨이 아니다.
