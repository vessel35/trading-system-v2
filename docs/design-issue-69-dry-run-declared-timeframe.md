# 이슈 #69 플랫폼 변경 설계: 인공 경로 실행을 전략이 선언한 시간대로 돌리고, 능력 목록에 세 항목을 더한다

- 이슈: GitHub issue #69 `[09] 여덟째 Agent 회차: 문서 08(볼린저 밴드 돌파)로 author-strategy 회차를 돌린다`
- 브랜치: `feat/round-8-bollinger-breakout`
- 단계: 2(설계) 둘째 판. 첫 판(2026-12-17 Opus 5.5 high)에 Codex 설계 검토(Blocking 9건과 Non-blocking 정정)를 코드로 확인해 반영했다(끝의
  "Design review (Codex)" 절). 분류는 `.claude/OBJECTIVE.md`의 "Platform change classification"대로 money-path 아님이다(0.1절).
- 근거: `.claude/OBJECTIVE.md`의 "Decisions"(사용자, 2026-12-17, 선택 A) 1과 2. 이 결정은 다시 논의하지 않는다.
- 기준 커밋: HEAD `86fe3c4`(Agent 산출물 커밋). 아래의 줄 번호는 모두 이 커밋 기준이다. 인용은 파일 이름과 함수 이름을 먼저 쓴다.
- `<S>`는 이 단계의 scratch 디렉터리 `/private/tmp/claude-501/s/448007892684/scratchpad`다. probe는 모두 `<S>/probes/`에 있고, 저장소 파일을
  바꾸지 않았으며(`PYTHONDONTWRITEBYTECODE=1`과 `-B`), Evidence는 임시 디렉터리에 만들고 지웠고, 어떤 명령도 데이터베이스에 연결하지 않았다.
  Engine을 바꾼 파괴 시험은 probe 프로세스 안에서 메서드를 바꿔 끼운 것이며 파일을 고치지 않았다. probe 결과는 **관찰**이고 시험이 주는
  **보장**이 아니다. 보장은 6절의 시험이 만든다.

| 파일 | 하는 일 | 출력 |
|---|---|---|
| `golden_before.py` | HEAD에서 배포된 모든 (전략, 지원 mode) 쌍에 단계 6과 같은 대표 설정으로 `dry_run`을 돌리고, 1h 경로, 1분봉, 일봉 계열의 SHA-256을 낸다 | `golden_before.json`, 화면 |
| `proto_dry_run.py` | 첫 판의 함수(3절 D1~D6)를 scratch에 옮긴 시제품. 저장소 모듈을 import해 쓰고 고치지 않는다 | 모듈 |
| `proto_compare_1h.py` | 시제품이 1h에서 HEAD와 같은 경로, 일봉, 보고(Evidence 해시 포함)를 내는지 | 화면 |
| `proto_timeframes.py` | 시제품으로 4h(격자 정렬과 01:00 시작), 15m, 12h, 1d 경로의 실제 Engine 실행과 걸린 시간, 선택 규칙의 몇 경우 | 화면 |
| `capability_probe.py`, `capability_probe_a.py`, `capability_probe_c.py` | 실제 Engine으로 세 능력 항목의 동작(보호 가격의 기준, funding, 자료 끝과 빈 봉의 청산) | 화면 |
| `funding_stop_probe.py`, `funding_b1_probe.py` | 경계 봉 안의 손절, 경계 바로 뒤의 진입, 측정값과 fallback이 섞인 funding | 화면 |
| `gap_pending_probe.py` | 빈 봉 바로 앞 봉의 청산 판단 | 화면 |
| `review_probe.py`(둘째 판) | A: `manual` 목표가의 기준. B: spot, fallback 0.0002, 경계 정산을 손절 감시 뒤로 옮긴 파괴. C: 수수료와 청산 slippage가 붙은 강제 청산의 정확한 값. D: 1m 실행, 1h 경로에서 4h series 요청의 전파. E: 4h Turtle의 N 시각. F: 1d Turtle의 N 값. G: `24h` 경로의 일봉 | 화면 |
| `t4_boundary_probe.py`(둘째 판) | HEAD에서 Engine과 시계를 감싸 두 실행의 설정과 feed 계열을 Engine 경계에서 읽는다 | 화면 |
| `feed_calls_probe.py`(둘째 판) | 1m, 1h, 4h(Turtle) 실행에서 Engine이 feed에 보내는 요청의 수 | 화면 |
| `tail_probe.py`(둘째 판) | 평가 구간 끝쪽 봉이 빠진 run의 강제 청산 | 화면 |

**멈춤 조건 검사 결과: 해당 없음.** 이 설계는 엔진, 체결, 자금관리, Evidence의 제품 코드를 바꾸지 않는다. 바뀌는 제품 코드는 진단
모듈 `synthetic_dry_run.py`, 단계 6의 요약 한 줄(`author_check.py`), 서술 목록 `capabilities.py`뿐이다(6.1절). 세 능력 항목은 지금의 동작을
기록할 뿐이며 그 동작을 바꾸지 않는다.

## 0. 분류와 보존 요구

### 0.1 분류

| 항목 | 판정 | 근거 |
|---|---|---|
| money-path | **아님** | 바뀌는 파일은 `backtest_service/diagnostics/`의 진단 모듈, `backtest_service/author_check.py`의 단계 6 보고, `core_lib/capabilities.py`의 서술 목록이다. 셋 다 엔진, 실행, 자금관리, Evidence 모듈 밖이고 실제 run의 주문을 바꾸지 않는다. `capabilities.py`는 런타임에 아무도 import하지 않는다(`capabilities.py` 24행 모듈 docstring). 진단 모듈이 기존 전략의 run을 바꾸면 재분류한다는 OBJECTIVE의 조건은 H1과 H2가 막는다. |
| 기계적 changeset | 아님 | 시간대 선택 규칙, 만들 수 있는 시간대의 경계, 경로의 시작 시각, 일봉 계열의 끝, 하루 길이 경로의 일봉을 이 설계가 정한다(3절). |
| 바뀌는 판단 | 새 판단 셋, 바뀌는 판단 하나 | 새로 생기는 것: 실행 시간대 선택(F1), 만들 수 있는 시간대 판정(F2), feed의 일봉 원천 선택(F3). 바뀌는 것: feed가 시간대별로 원천을 고르는 분기(F4, 지금은 상수 `TIMEFRAME`과 비교). 능력 항목 셋은 판단을 바꾸지 않고, 이미 있는 판단(F5, F6)을 기록한다. |
| 모델과 effort | OBJECTIVE의 표 | 설계 Opus 5.5 high, Codex `gpt-6.2-sol` 설계 검토와 코드 리뷰 high, 구현 Sonnet 5.5 high(worker 세션), QA Haiku 5.5 low, 인수 시험 Opus 5.5 high. |

### 0.2 보존 요구

하나라도 깨지면 그 단계는 멈추고 보고한다(HARNESS의 escalation 규칙). **기준 일곱 전략**은 HEAD `86fe3c4`에서 1h를 선언한 배포 전략
Bollinger Band Bounce, Bollinger RSI Reversion, Donchian Breakout ATR, MACD EMA200 Zero Line, SuperTrend EMA200 Flip, Three Bar Reversion,
Vessel Reference다(V2). 이 목록은 HEAD의 사실이며, 나중에 더해지는 전략은 이 목록과 시험 T4에 들어가지 않는다(D12).

| # | 대상 | 범위 | 증명 |
|---|---|---|---|
| H1 | 기준 일곱 전략의 입력 | 1h 인공 경로(560봉), 그 1분봉(33,600개), 일봉 계열(70개), 실행 설정(`timeframe`, `start`, `end`와 나머지 모든 필드), 시계에 주는 봉, 난수 열(같은 seed, 같은 수, 같은 순서). **두 실행(`acceptance-<id>`와 `again-<id>`) 모두** | 코드 불변식(3.2절의 1h 동일성 논증), 시험 T3(도우미 함수의 변경 전 SHA-256), 시험 T4(실제 `dry_run`의 두 실행에서 Engine 경계에 들어간 설정, feed 계열, 시계 봉) |
| H2 | 기준 일곱 전략의 단계 6 결과 | 지원 mode 12쌍 각각의 `evidence_hash`, `trade_count`, `exit_reasons`, `warmup_candles`, `integrity_status`, `hashes_match` | 시험 T4(HEAD `86fe3c4`에서 잡은 값, 6.3절 표 G, 실제 두 실행), 관찰 V9 |
| H3 | 기존 시험 | 저장소 전체 | 보고 모양만 바꾸는 두 단언(D8의 C5, C6)을 빼고 기존 시험의 단언을 고치지 않고 모두 통과(Q1) |
| H4 | Evidence 골든 값 | `test_hashed_evidence_content_is_pinned_to_its_schema_version`의 `_EVIDENCE_GOLDEN_HASHES`, `test_trade_money_golden.py`, `test_metrics_golden.py` | 고치지 않고 통과(Q1). 이 변경은 Engine과 Evidence 코드를 바꾸지 않는다. |
| H5 | 엔진, 체결, 자금관리, Evidence 제품 코드 | `services/backtest-service/backtest_service/engine/`, `adapters/`, `core_lib/execution/`, `core_lib/costs/`, `core_lib/money_management/`, `trading_plugins/money_management/` | 추적되지 않는 파일까지 보는 `git status --porcelain --untracked-files=all`에 없음(Q6) |

## 1. 지금 잘못된 것

| # | 내용 | 근거 |
|---|---|---|
| P1 | 인공 경로 실행은 시간대를 상수 `TIMEFRAME = "1h"`로 고정한다. 경로(`synthetic_hourly_candles`), 실행 설정(`run_config`의 `"timeframe": TIMEFRAME`, 끝 `BASE + timedelta(hours=EVALUATION_HOURS)`), feed의 분기(`SyntheticFeed.candles`의 `tf == TIMEFRAME`)가 모두 이 상수를 쓴다. | `synthetic_dry_run.py` 70행, 80~110행, 183~194행, 319~353행 |
| P2 | 그래서 4h만 선언한 전략은 Engine이 실행 설정을 거부한다. `Engine.run`은 `config.timeframe not in metadata.supported_timeframes`이면 `ValueError("strategy does not support the configured timeframe")`를 낸다. 단계 6은 이것을 `dry-run-error`로 보고하고 실패한다. 문서 08의 전략 `bollinger-band-breakout`(`supported_timeframes=["4h"]`)이 이 경우다. | `engine.py` `Engine.run` 443~444행, `author_check.py` `stage_dry_run` 182~188행, `bollinger_band_breakout.py` 144행, V1 |
| P3 | 능력 목록이 세 가지 동작을 기록하지 않는다. 보호 가격이 판단의 `reference_price`(보통 판단 봉 종가)에서 계획되고 체결 뒤에도 다시 계산되지 않는다는 것, funding이 UTC 00:00, 08:00, 16:00에만 정산되고 측정값이 없으면 fallback 값을 쓴다는 것, 자료 끝과 빈 봉에서 앞 봉 종가로 닫는다는 것이다. Agent 산출물의 차이 기록표는 첫째를 "[능력 부재로 강제됨, 능력 목록에 항목 없음]"으로 적었다. author-strategy skill은 기록되지 않은 제약을 같은 changeset의 플랫폼 작업으로 기록하라고 한다. | `capabilities.py` 122~564행(어느 id도 이 셋을 다루지 않음), `bollinger_band_breakout.py` 44~45행, `.claude/skills/author-strategy/SKILL.md` 92~96행 |

## 2. 확인한 사실

"종류" 열은 코드 읽기(코드), 명령 실행 결과(명령), scratch probe의 관찰(관찰) 중 하나다.

| # | 종류 | 확인 내용 | 근거 | 결과 |
|---|---|---|---|---|
| V1 | 명령 | HEAD의 단계 6 결과 | `golden_before.py` | 배포된 전략은 여덟이다. `bollinger-band-breakout`의 `signal-exit-atr`은 `ValueError: strategy does not support the configured timeframe`(0.1초). 기준 일곱 전략의 12쌍은 모두 `integrity_status` `passed`, 두 해시 일치이고, 한 쌍(두 번 실행)에 1.61~2.35초다. 값은 6.3절 표 G다. |
| V2 | 코드 | 배포 전략이 선언한 시간대 | `trading_plugins/strategies/*.py`의 `supported_timeframes` | `bollinger_band_bounce.py` 75행 `["1h"]`, `donchian_breakout_atr.py` 76행 `["1h"]`, `three_bar_reversion.py` 63행 `["1h"]`, `vessel_reference.py` 52행 `["1h"]`, `macd_ema200_zero_line.py` 88행, `bollinger_rsi_reversion.py` 91행, `supertrend_ema200_flip.py` 87행이 `["1h", "4h"]`, `bollinger_band_breakout.py` 144행 `["4h"]`. 1h를 선언한 일곱은 모두 `"1h"`를 목록 첫째에 둔다. `StrategyMetadata.__post_init__`은 빈 목록만 거부하고 원소의 문자열은 검사하지 않는다(`core_lib/strategy/base.py` `__post_init__` 125~133행). |
| V3 | 코드 | 지금의 인공 경로 | `synthetic_dry_run.py` 68~110행 | `BASE = 2026-01-01 01:00 UTC`, `WARMUP_HOURS = 320`, `EVALUATION_HOURS = 240`, `SEED = 20260923`. 경로는 자기 `random.Random(seed)`로 봉마다 `gauss`를 세 번 뽑고(충격, high, low), 드리프트는 봉 번호의 사인(주기 160봉)이다. 첫 봉 시작은 `BASE − 320시간`, 봉 `i`의 시작은 거기에 `i`시간을 더한 것이다. 전역 `random`을 쓰지 않으므로 다른 곳의 난수 사용이 이 경로를 바꾸지 않는다. |
| V4 | 코드 | 지금의 일봉 계열 | `synthetic_dry_run.py` `synthetic_daily_candles` 113~146행 | 자기 seed `DAILY_SEED = 20260927`로 하루에 `uniform`을 **네 번**(시가, 종가, 고가, 저가) 뽑는다. 시작은 `BASE`의 날 00:00에서 60일 전(2025-11-02 00:00), 끝은 `BASE + EVALUATION_HOURS`시간(2026-01-11 01:00) 이전에 닫히는 마지막 날이다. 70봉이고 마지막 종가 시각은 2026-01-11 00:00이다(명령). 하루씩 앞에서부터 뽑으므로 끝을 늦추면 앞의 70봉은 그대로이고 뒤에만 더해진다(관찰 V10). |
| V5 | 코드 | feed가 내는 시간대 | `synthetic_dry_run.py` `SyntheticFeed.candles` 183~194행 | `"1m"`이면 1분봉, `TIMEFRAME`이면 경로, `"1d"`이면 일봉 계열, 그 밖에는 `LookupError("the synthetic feed serves 1h, 1m, and 1d only")`. 비교 순서는 `1m`, 경로, `1d`다. 그러니 1h 전략이 1m이나 1d series를 선언하면 지금도 계열이 나오고, 다른 시간대만 `LookupError`다. |
| V6 | 코드 | 운영 feed의 봉 격자 | `core_lib/candles.py` `_bucket_start` 113~116행, `resample_confirmed_ohlcv` 40~106행, `backtest_service/adapters/data_feed.py` `BacktestDataFeed.candles` 180~225행 | 운영 feed는 확정 1분봉을 **epoch 기준 격자**(`epoch_seconds − epoch_seconds % 시간대 초`)로 묶는다. 4h 봉은 UTC 00:00, 04:00, 08:00, 12:00, 16:00, 20:00에 열린다. |
| V7 | 코드, 명령 | `BASE`와 4h 격자 | `BASE`의 epoch 나머지 | `BASE − epoch`를 1h로 나눈 나머지는 0, 4h로 나눈 나머지는 1시간, 1d로 나눈 나머지는 1시간이다. 그러니 01:00은 1h 격자에는 있고 4h와 1d 격자에는 없다. 01:00에서 시작한 4h 봉은 01:00, 05:00, 09:00, 13:00, 17:00, 21:00에 열려 운영 자료의 봉과 다르고, funding 경계 00:00, 08:00, 16:00이 모두 봉 **안**에 들어간다. |
| V8 | 코드 | Engine이 격자를 어디서 보는가 | `backtest_service/adapters/ohlcv_gaps.py` `build_ohlcv_gap_contract` 137~232행, `engine.py` `_record_source_snapshots` 2501~2576행, `_record_reference_source_snapshots` 2578~2622행, `_last_closed_boundary` 2624~2628행 | 빈 봉 계약의 격자는 **기록 구간의 시작**(`range_start`) 기준이다(`(close_time − range_start_ms) % duration`). 그래서 01:00에서 시작한 4h 경로도 계약을 지난다. epoch 기준 경계(`_last_closed_boundary`)는 두 곳에 쓰인다. 기준 심볼의 series 가운데 실행 시간대도 1m도 아닌 것(2549~2573행), 그리고 참조 심볼(`reference_symbol`)의 모든 series다. 참조 심볼의 series는 실행 시간대와 같아도 epoch 경계로 끝을 정한다(2582~2592행). 인공 경로 실행은 참조 심볼을 쓰지 않는다(`run_config`에 `reference_symbol`이 없음). |
| V9 | 관찰 | 시제품이 1h에서 HEAD와 같은가 | `proto_compare_1h.py` | 시제품의 1h 경로가 `synthetic_hourly_candles()`와 같고(dataclass `==`), 기본 일봉 계열이 같으며, 기준 일곱 전략 12쌍의 보고(Evidence 해시, 거래 수, 청산 사유, warm-up, 무결성, 해시 일치)가 표 G와 모두 같다. |
| V10 | 관찰 | 4h 실행 | `proto_timeframes.py` | `bollinger-band-breakout`의 `signal-exit-atr`: 격자 정렬 시작(2026-01-01 00:00)에서 `passed`, 거래 5(`END_OF_DATA` 1, `SIGNAL_EXIT` 3, `STOP_LOSS` 1), warm-up 51, 해시 일치, 3.89초. 01:00 시작으로 돌려도 같은 거래 수와 청산 사유로 `passed`다(가격 열이 같고 dry run의 funding fallback이 0이라서). 1h와 4h를 모두 선언한 `bollinger-rsi-reversion`을 4h만 선언하게 바꾼 변형: `turtle` 3.34초, `signal-exit-atr` 3.72초, 둘 다 `passed`. 4h 일봉 계열을 평가 끝(2026-02-10 00:00)까지 늘리면 100봉이고 앞 70봉은 기본 계열과 같다. |
| V11 | 관찰 | 다른 시간대의 실행과 걸린 시간 | `proto_timeframes.py`(`vessel-reference`를 한 시간대만 선언하게 바꾼 변형) | 한 쌍(두 번 실행)의 시간: 15m `manual` 1.75초, `turtle` 1.26초. 12h 12.08초, 11.72초. 1d 30.2초, 29.49초. 모두 `passed`이고 해시가 일치한다. 1d `turtle`은 거래 13(`END_OF_DATA` 1, `SIGNAL_EXIT` 9, `STOP_LOSS` 3)으로, 같은 가격 열의 다른 시간대(거래 11)와 다르다. Turtle N이 실행 경로 자체의 일봉에서 나오기 때문이다(V13, V33). |
| V12 | 관찰 | 선택 규칙 시제품 | `proto_timeframes.py` | `["1w"]`, `["7h"]`, `["2d"]`는 거부, `["4h", "15m"]`은 `15m`, `["60m"]`은 `60m`. |
| V13 | 코드 | 1d 실행에서 실행 봉과 정책 일봉의 관계 | `engine.py` `_warmups_by_stream` 1930~1952행, `_load_histories` 1954~2040행(2035~2036행 봉의 `timeframe` 표시가 요청한 시간대와 다르면 `ValueError`), `_turtle_n_from_daily` 2148~2159행 | Engine은 계열을 `(symbol, timeframe)` 키 하나로 읽는다. 키는 문자열이라 `"1d"`와 `"24h"`는 다른 키다. 실행 시간대가 `"1d"`이면 Turtle의 `"1d"` 요구와 실행 계열이 같은 키라 한 번 읽히고, `_turtle_n_from_daily`는 `_series_histories[(symbol, "1d")]`, 곧 실행 봉에서 N을 만든다. 실행 시간대가 `"24h"`이면 실행 계열과 Turtle 계열이 두 키로 따로 읽힌다. 지금 feed는 `"1d"`를 늘 별도 seed 계열로 낸다(V5). |
| V14 | 코드 | 단계 6의 오류 경로 | `author_check.py` `stage_dry_run` 137~200행, `check` 359~391행, `main` 399~412행 | mode마다 먼저 정책 배포(`policy-mode-not-deployed`), 설정 해석(`mode-settings-invalid`), 필수 설정(`policy-settings-required`)을 검사하고, 그것을 지난 mode에만 `dry_run_function`을 부른다. 그 호출의 모든 예외를 받아 `Finding("dry-run-error", f"{type(error).__name__}: {error}", {"mode": mode})`로 바꾸고 다음 mode로 간다. 발견이 하나라도 있으면 단계가 실패한다. 모드마다의 요약(189~195행)은 `trade_count`, `exit_reasons`, `warmup_candles`, `integrity_status`, `hashes_match` 다섯 키다. 명령줄 `python -m backtest_service.author_check <id>`는 `main`에서 `check`를 거쳐 `stage_dry_run(strategy_id, cls, mode_settings=..., dry_run_function=...)`을 부른다. |
| V15 | 코드 | 보고와 명령줄의 모양을 고정한 시험 | `test_synthetic_dry_run.py` `test_the_command_line_prints_the_report_as_json` 90행~, `test_author_check_command.py` `_report` 51~64행 | 앞의 것은 명령줄 JSON의 키 집합을 아홉 개로 단언한다. 뒤의 것은 `DryRunReport`를 키워드로 만든다. |
| V16 | 코드 | 보호 가격이 정해지는 곳 | `core_lib/strategy/base.py` `StrategyBase.decide` 275~296행(293행 `reference_price=float(candle.close)`); `docs/strategy-authoring-contract.md` 353행("판단의 근거가 된 가격이며 보통 그 봉의 종가다"); `engine.py` `step_close` 683~723행, `_managed_signal` 1158~1226행(1187~1204행 `plan_entry`와 `MarketSnapshot(reference_price=decision.reference_price, ...)`), `_size` 1131~1156행(1138~1150행 `risk_based`의 계획 `requested_quantity`, 1151~1155행 `pct`의 현금 비율), `_apply_fill` 1305~1449행(1315~1336행 진입 청산 검사가 보호되지 않은 진입을 거부, 1432~1441행 `_stop_price`와 `_take_profit_price`를 신호의 `stop_loss`, `take_profit`을 `quantize_price`로 맞춘 값으로 둠), `walk_triggers` 741~757행(인자는 `position`, `subcandles`이고 754~755행에서 `stop_price=self._stop_price`, `take_profit_price=self._take_profit_price`를 `resolve_triggers`에 넘김); `core_lib/execution/matcher.py` `_execution_candle` 36~59행(다음 봉 시가, 체결 시각 `max(다음 봉 open_time, 판단 봉 close_time + 1밀리초)`), `match` 289~376행(위험 예산과 가용 마진으로 수량을 줄이고, 346~347행 주문 자체의 `stop_price`를 다시 계산함); `trading_plugins/money_management/signal_exit_atr.py` 96행, 125행 `take_profit=None`, `manual.py` 79~80행, `turtle.py` 87행, 112행 `take_profit=None` | 정책은 판단 봉 마감 때 한 번, 판단의 `reference_price`에서 손절가와 목표가를 계획한다. `StrategyBase.decide`가 만든 판단은 그 값이 판단 봉 종가이고, 작성 규범도 보통 종가라고 적지만 다른 가격을 막지는 않는다. Engine이 정책에 주는 가격은 이 값 하나뿐이고 다음 봉 시가는 정책에 가지 않는다. 배포된 세 정책 모두 손절가를 `market.reference_price − side × 거리`로 만들고, 목표가는 `manual`만 만든다(`signal-exit-atr`과 `turtle`은 `None`). 진입은 다음 봉에서 체결된다. 체결의 기준가는 그 봉 시가이고 진입 slippage가 그 위에 붙으며, 체결 시각은 판단 봉 마감보다 적어도 1밀리초 뒤다. 수량은 `sizing_method`에 따른다. 기본값 `risk_based`에서는 계획의 `requested_quantity`로 요청되고, `pct`에서는(`turtle`은 `pct`를 거부한다, `config/run_config.py` 515~516행) `_size`가 현금 × `position_size_pct` ÷ 신호 가격으로 계산해 계획 수량을 쓰지 않는다(`engine.py` 1138~1155행). matcher는 가용 마진에 맞춰서는 두 방식 모두에서, 위험 예산(자산 × `risk_per_trade`)에 맞춰서는 `risk_based`에서만 수량을 줄일 수 있다(Engine이 체결 때 위험 예산을 `risk_based` 진입에만 준다, `engine.py` `_risk_budget` 3053~3059행). Engine은 체결가에서 청산이 손절보다 먼저 오는 진입을 거부한다(그때 포지션은 생기지 않는다). matcher가 수량 검사를 위해 주문 안에서 다시 계산한 `stop_price`는 Engine의 보호 가격이 되지 않는다. 체결되면 Engine은 계획의 손절가와 목표가를 가격 단위로 맞춘 값을 그대로 보호 가격으로 두고, 이후 봉마다 `walk_triggers(position, [candle])`가 그 값으로 감시한다. |
| V17 | 관찰 | V16의 실제 Engine 동작 | `capability_probe.py`, `capability_probe_a.py`, `review_probe.py` A | TR이 5인 봉 20개 preload 뒤 판단 봉(종가 100), 다음 봉 시가 104, 그다음 봉 저가 92, 그다음 봉 저가 89. `signal-exit-atr`(ATR(14), 배수 2.0)과 `manual`(배수 2.0, 보상 비율 10.0) 모두 DECISION `stop_price` 90.0, SIGNAL `stop_loss` 90.0, 진입 체결 기준가 104(체결 시각 `_BASE + 1h + 1밀리초`), 수량 10(위험 100 ÷ 계획 거리 10), 저가 92 봉에서는 청산 없음, 저가 89 봉에서 `STOP_LOSS` 기준가 90. 시가 104에서 계획했다면 손절가는 94였고 저가 92 봉에서 닫혔을 것이다. `manual`의 SIGNAL `take_profit`은 200.0이다. 목표가 시험(A): `manual` 보상 비율 2.0에서 SIGNAL `take_profit` 120.0, 다음 봉 `(104, 105, 103, 104)`에서 진입(기준가 104, 수량 10), 그다음 봉 `(104, 121, 103.5, 120)`에서 `TAKE_PROFIT` 기준가 120.0(체결 시각은 그 봉 마감 `_BASE + 3h`). 체결가 104에서 목표가를 다시 계획했다면 124라 이 봉에서 닫히지 않는다. 모두 `passed`. |
| V18 | 코드 | funding 정산 | `engine.py` `Engine.run` 510행 `_prepare_funding_sources()`, `_prepare_funding_sources` 2201~2245행(2202~2212행 1분봉 원천, 2213~2214행 선물이 아니면 끝, 2217~2227행 `(start, end]`의 모든 경계에 대해 feed 측정값이나 `LookupError`면 비용 모형 fallback을 미리 읽어 `_funding_rates`에 둠), `step_open` 625~681행(629행 봉 시작 경계, 630~653행 대기 주문 체결, 655~659행 `(open, close]` 경계, 661~663행 손절과 익절 감시), `_settle_at_boundary` 1837~1913행(1838행 선물과 경계 검사, 1842~1848행 포지션, 진입 시각, 중복 검사, 1849~1859행 미리 읽은 값, 없으면 feed와 fallback, 1860행 정산 가격, 1871~1889행 `FUNDING_SETTLEMENT` 기록을 거래에 쌓음, 1890~1913행 마진이 바닥나면 경계 + 1밀리초에 청산), `_complete_trade` 안 1646~1649행(거래가 끝날 때 쌓인 정산 기록을 Evidence에 씀), `_funding_price` 1915~1928행; `core_lib/costs/funding.py` `is_boundary` 22~32행, `boundaries_between` 35~60행(`(start, end]`); `backtest_service/adapters/cost_model.py` `_DEFAULTS` 15~28행(20행 `funding_fallback_rate` `Decimal("0.0001")`), `funding_rate` 109~113행 | 경계는 UTC 00:00, 08:00, 16:00 정각뿐이고 선물에서만 정산한다. 율은 `Engine.run`이 평가 구간 `(start, end]`의 경계마다 미리 읽는다. feed가 측정값을 주면 `measured`, `LookupError`를 내면 비용 모형의 `funding_fallback_rate`로 `fallback`이다. 이 값은 run의 `cost_values`가 주지 않으면 0.0001이다(`BacktestCostModel.__init__`이 `{**_DEFAULTS, **overrides}`로 합친다). 봉의 `(open, close]` 안의 경계는 그 봉의 `step_open`에서 대기 주문 체결 뒤, 손절과 익절 감시 **전에** 정산한다. 포지션이 없거나, 진입 체결 시각이 경계와 같거나 늦거나, 이미 정산한 경계이면 넘어간다. 정산이 포지션 마진을 다 쓰면 그 경계 + 1밀리초에 청산된다. 정산 기록은 거래가 끝날 때 Evidence에 쓰인다. **봉 시작 경계 호출(629행)은 연속된 봉에서 효과가 없다.** 앞 봉의 `(open, close]`가 그 경계를 이미 포함하고, 포지션은 `step_open`의 대기 주문 체결에서만 생기므로 앞 봉에서 그 경계를 지난 포지션은 이미 정산되었고 중복 검사가 막는다. 첫 평가 봉에는 포지션이 없고, 빈 봉 뒤에는 포지션이 `DATA_GAP`으로 닫혀 있다. **미리 읽지 않은 경계의 분기(1850~1858행)도 `Engine.run`에서는 닿지 않는다.** 정산을 시도하는 경계는 평가 봉의 시작이나 `(open, close]`이고, `(start, end]` 밖인 것은 첫 평가 봉의 시작(`start`)뿐인데 그때는 포지션이 없다. |
| V19 | 관찰 | V18의 실제 Engine 동작 | `capability_probe.py`, `funding_stop_probe.py`, `funding_b1_probe.py`, `review_probe.py` B | `cost_values`에 `funding_fallback_rate`가 없는 1h run에서: (가) 08:00 경계 봉(07:00~08:00)을 판단 봉으로 진입하면 체결이 08:00:00.001이라 08:00은 정산되지 않고, 16:00(feed가 0.0003을 측정값으로 줌)은 `measured` 0.0003, 다음 날 00:00은 `fallback` 0.0001이다. (나) 02:00에 진입한 포지션이 07:00~08:00 봉에서 손절되어도 08:00이 `fallback` 0.0001로 정산된다. (다) (가)를 spot으로 돌리면 정산 행이 없고 청산은 `END_OF_DATA`. (라) (가)에 `funding_fallback_rate` 0.0002를 주면 00:00이 `fallback` 0.0002. (마) `(open, close]` 경계 정산을 손절 감시 뒤로 옮긴 Engine으로 (나)를 돌리면 정산 행이 없어진다(무결성은 `diagnostic_only`). 파괴하지 않은 run은 모두 `passed`이고 `settled_at`은 00:00, 08:00, 16:00 중 하나다. |
| V20 | 코드 | 자료 끝과 빈 봉의 청산 | `engine.py` `Engine.run` 574~585행(580~583행 **다음 평가 봉이 있고** 그 `open_time`이 이 봉의 `close_time`과 다를 때만 `_close_at_data_gap`), `_close_at_data_gap` 1062~1111행, `finalize` 759~794행, `step_close` 703~723행(703~704행 `None`이면 아무것도 기록하지 않음, 713~715행 `HOLD`는 자기 사유로 기록), `_handle_signal` 899~1060행(943~957행 청산 판단: 포지션이 없으면 `no_position`, 다음 봉이 없으면 `next_candle_gap`이나 `end_of_data`; 982~990행 같은 방향 진입은 `pyramiding_disabled`; 1001~1009행 노출 한도가 먼저, 그다음 `next_candle_gap`이나 `end_of_data`) | 빈 봉: 다음 평가 봉이 있고 시작이 이 봉의 마감과 다르면 Engine이 이 봉의 종가를 시가·고가·저가·종가로 하는 가상 봉을 마감 1밀리초 뒤에 두고, 그 봉을 다음 봉으로 시장가 청산을 맡긴다. broker가 돌려준 체결에 Engine이 청산 사유 `DATA_GAP`을 붙인다. 이 청산은 `decision_ts`가 그 봉 마감인 DECISION 행을 갖는다. 자료 끝: 마지막 평가 봉 뒤 `finalize`가 같은 가상 봉으로 청산하고 사유 `END_OF_DATA`를 붙인다. 이 청산의 EXECUTION은 DECISION이 없다(`decision_id=None`). 평가 구간 끝쪽에 봉이 빠져 있으면 빈 봉이 아니라 자료 끝이다(뒤에 관찰된 봉이 없으므로). 두 경우 모두 기준가는 마지막 확정 봉의 종가이고, 빈 봉 뒤 첫 봉의 시가는 쓰이지 않으며, 청산 slippage와 수수료는 그 기준가에 일반 청산처럼 붙는다. 마지막 봉이나 빈 봉 바로 앞 봉의 판단 가운데 **다음 봉에 주문을 내야 하는 것**(포지션이 있을 때의 청산, 같은 방향이 아니고 노출 한도 안인 진입이나 반전)만 `end_of_data`나 `next_candle_gap`으로 건너뛴다. `HOLD`, `None`, `no_position`, `pyramiding_disabled`, `exposure_limit`은 각자의 기록이 그대로다. |
| V21 | 관찰 | V20의 실제 Engine 동작 | `capability_probe_c.py`, `gap_pending_probe.py`, `review_probe.py` C | 자료 끝: 마지막 봉(04:00~05:00, 종가 103.5) 뒤 `END_OF_DATA` 체결 05:00:00.001, 기준가 103.5. 빈 봉(03:00~04:00 없음): 02:00~03:00 봉(종가 101.25) 뒤 `DATA_GAP` 체결 03:00:00.001, 기준가 101.25, 그 DECISION의 `decision_ts`는 03:00. 빈 봉 뒤 첫 봉의 시가는 103.0이다. 빈 봉 바로 앞 봉에 청산 신호를 내도 run은 `passed`로 끝난다(건너뜀). 비용 시험(C, `futures_taker_fee_rate` 0.0004, `exit_slippage_rate` 0.0001, 진입 slippage 0): 진입 기준가 101.0, 수량 5, 수수료 0.202. `END_OF_DATA`는 기준가 103.5, 체결가 103.48965, 수수료 0.2069793, slippage 0.05175, DECISION 없음. `DATA_GAP`은 기준가 101.25, 체결가 101.239875, 수수료 0.20247975, slippage 0.050625. 둘 다 `passed`. 끝쪽 빠짐(`tail_probe.py`, 같은 비용, 마지막 봉 `_BASE + 3h`를 빼고 `end`는 `_BASE + 4h` 그대로): `DATA_GAP` 없이 `END_OF_DATA`가 `_BASE + 3h` + 1밀리초에 기준가 102.75, 체결가 102.739725, DECISION 없음, `passed`. |
| V22 | 코드 | 능력 목록의 시험과 노출 | `core_lib/capabilities.py` 70~104행(`Capability`, `_entries`), `services/core-lib/tests/test_core_lib_capabilities.py` `test_every_capability_names_a_test_that_exists` 49~63행, `test_every_capability_is_stated_and_proved_one_of_two_ways` 66~72행; `services/trading-plugins/tests/test_trading_plugins_capabilities.py` `test_no_capability_value_records_inventory` 28~50행; `trading_plugins/facts.py` `_capability_payload` 90~97행, `capabilities` 100~107행; `services/trading-plugins/tests/test_facts.py` `test_capabilities_match_the_source_entry_for_entry` 270~276행 | 항목은 `id`, `statement`, `value`, `proof`, `verified_by`를 갖고 `verified_by`는 `경로.py::함수` 꼴이어야 하며, 그 이름의 함수가 파일에 있어야 한다. 그 함수가 항목과 관련 있는지는 보지 않는다. 값에는 배포된 정책 mode, 지표 이름, 패턴 이름이 들어갈 수 없다(대소문자 무시). facts는 목록 전체를 그 순서대로 내고 시험은 원천과 항목마다 같은지 본다. **항목 수를 숫자로 고정한 시험은 없다**(`grep -rn "len(PLATFORM_CAPABILITIES)"` 결과 없음). id 접두는 `run`, `series`, `candles`, `decision`, `money_management`, `execution`, `exit`, `risk`, `deployment`, `plugin`, `registry`다. 값은 모두 불변 값(정수, 문자열, bool, tuple)이다. |
| V23 | 코드 | skill과 작성 규범이 능력 항목을 부르는 방식 | `.claude/skills/author-strategy/SKILL.md` 15~28행, 66~75행; `docs/strategy-authoring-contract.md` 6.6절 1807~1818행 | skill은 능력 목록을 `.venv/bin/python -m trading_plugins.facts capabilities` 명령으로 읽고 문장까지 읽으라고 하며, 측정에 영향을 주는 규칙의 **예**로 다섯 id를 들고 해당하는 것을 id와 함께 차이 기록표에 적으라고 한다. 차이 기록표에서 능력 id를 어떻게 인용하는지(종류 `플랫폼 고정`은 id를 적고, 원문이 다르게 정했으면 `능력 부재로 강제됨`)는 작성 규범 6.6절이 정한다. 어느 쪽도 항목 수나 닫힌 id 목록을 고정하지 않으며, facts 명령은 원천의 새 항목을 그대로 낸다(`facts.py` 100~107행). |
| V24 | 코드 | 관련 기존 시험 | `test_engine_and_harness.py` `test_open_position_is_closed_before_unobservable_gap_boundaries` 1632~1655행, `test_coarse_candle_funding_charges_every_crossed_boundary_with_payment_sign` 2489~2528행, `test_funding_margin_exhaustion_liquidates_without_negative_cash` 2531행~, `test_entry_check_is_absent_for_a_spot_entry` 4714~4727행, `test_entry_check_refuses_a_managed_plan_at_the_fill_price_not_the_reference` 5598~5651행; `services/core-lib/tests/test_costs_and_sizing.py` `test_funding_is_discrete_at_utc_boundaries_and_directional` 129~138행, `test_funding_boundaries_cover_coarse_intervals_without_double_charging` 141~159행; `services/core-lib/tests/test_execution.py` `test_funding_exhaustion_liquidation_fill_is_deterministic` 307행~ | 빈 봉 시험은 `DATA_GAP`과 실행 지연 1밀리초만 보고 가격을 보지 않는다. funding 시험은 측정값만 쓰고 fallback 값, 경계 봉 안의 손절, spot을 보지 않는다. funding으로 마진이 바닥나는 청산은 마진 소진 시험이 이미 본다. spot 진입 시험은 funding 행을 보지 않는다. 관리 계획 시험은 결정 가격 100에서 계획된 손절가 80.42를 보지만, 다음 봉 시가가 같은 100이라 기준이 종가인지 시가인지 가르지 못한다. 그러니 세 항목에는 새 행동 시험이 필요하다. |
| V25 | 코드 | 단계 6 이외의 인공 경로 사용자 | `grep -rn "synthetic_dry_run"`, `grep -rn "SyntheticFeed("` | `author_check.py`(`DryRunReport`, `dry_run`), `test_document_sourced_strategies_engine.py`(`run_strategy`), `test_synthetic_dry_run.py`, `test_author_check_command.py`(`DryRunReport`). 모듈의 `SyntheticFeed`를 만드는 곳은 `run_strategy` 하나다(다른 시험 파일의 `SyntheticFeed`는 각 파일의 지역 클래스다). web-api와 운영 모듈은 import하지 않는다(`test_no_operational_module_imports_the_diagnostics_package`). |
| V26 | 코드 | 길이를 고정한 이유 | `synthetic_dry_run.py` 14~16행, `docs/fullspec/author_check_and_scaffold_design.md` 276~280행 | "경로 길이를 전략마다 바꾸면 난수 열이 달라져 판정이 흔들린다"는 이유로 320봉과 240봉을 고정했다. fullspec 112행은 이 모듈을 "1시간봉 공급 어댑터"라고 적는다. |
| V27 | 코드, 명령 | 시간대 해석의 예외 | `core_lib/candles.py` `timeframe_duration` 28~37행 | 패턴(`[1-9]\d*[mhd]`)에 맞지 않으면 `ValueError`다. 패턴에는 맞지만 너무 큰 수는 `timedelta`를 만들 때 `OverflowError`다: `"1000000000d"`는 `days=1000000000; must have magnitude <= 999999999`, `"99999999999999999999m"`은 `Python int too large to convert to C int`(명령). `"24h"`와 `"1440m"`은 하루다. 전략 메타데이터는 이런 문자열을 막지 않는다(V2). |
| V28 | 관찰 | 하루 길이 경로의 일봉 | `review_probe.py` F, G | 1d만 선언한 변형의 `turtle` 한 번 실행(14.84초): 진입 13건 모두 SIGNAL `money_management.volatility`가 `turtle_n_series(synthetic_candles("1d"), period=20)`의 그 시각 값과 같다(약 0.75~1.04). 같은 시각의 별도 seed 계열 N은 약 6.0~6.8이라 둘은 섞일 수 없다. `24h`만 선언한 변형에 "하루 길이 경로는 표시만 `1d`로 바꾼 경로가 일봉"이라는 규칙(D6)을 넣은 시제품: 14.88초, `passed`, `BACKTEST_RUN_LOCAL.timeframe` `24h`, 진입 13건 모두 N이 경로의 N과 같다. 첫 판의 규칙으로는 `24h` 실행이 별도 seed 계열에서 N을 읽는다(Codex가 시제품으로 확인했고 V13의 키 규칙에서 나온다). |
| V29 | 관찰 | 1m 실행과 다른 시간대 series의 전파 | `review_probe.py` D, `feed_calls_probe.py`; `engine.py` `_prepare_funding_sources` 2202~2203행, `_record_source_snapshots` 2528~2529행 | 1m만 선언한 `vessel-reference` 변형: `manual` 한 쌍 1.85~1.93초, `passed`, 거래 26, 해시 일치, warm-up 21. Engine이 feed에 보내는 요청은 한 실행에 1m 실행이 `candles("1m")` 1회와 `source_candles` 1회, 1h `manual`이 `candles("1h")`, `candles("1m")`, `source_candles` 각 1회, 4h `turtle`이 `candles("4h")`, `candles("1d")`, `candles("1m")`, `source_candles` 각 1회다. 1m 실행에서는 실행 계열을 1분봉 원천으로 다시 쓰고 `candles("1m")`을 따로 부르지 않는다. 1h 변형에 `{"name": "EMA", "params": {"period": 9}, "timeframe": "4h"}`를 더하면 HEAD의 `dry_run`이 `LookupError: the synthetic feed serves 1h, 1m, and 1d only`를 내고, `stage_dry_run`은 `failed`, 두 mode(`manual`, `turtle`) 각각에 `Finding(rule="dry-run-error", detail="LookupError: the synthetic feed serves 1h, 1m, and 1d only")`이다. |
| V30 | 관찰 | Engine 경계에서 두 실행의 입력 고정 | `t4_boundary_probe.py`(HEAD) | `synthetic_dry_run.Engine`을 생성 인자와 `run(config)`을 기록하는 하위 클래스로, `BacktestClock.from_candles`를 받은 봉을 기록하는 함수로 바꿔 `dry_run("vessel-reference", "manual")`을 돌렸다. 두 실행(`acceptance-vessel-reference`, `again-vessel-reference`) 모두 `config`가 HEAD `run_config`의 사전을 `RunConfig.model_validate`로 만든 값과 `==`이고, feed의 `candles(SYMBOL, "1h", 먼 미래)`, `candles(SYMBOL, "1m", 먼 미래)`, `candles(SYMBOL, "1d", 먼 미래)`, `source_candles(SYMBOL, 먼 과거, 먼 미래)`와 시계에 준 봉의 6.2절 해시가 T3의 세 해시와 같다. 보고의 `evidence_hash`는 표 G와 같다. |
| V31 | 코드 | 임시 디렉터리 위치 | Python 표준 라이브러리 `tempfile.gettempdir` | 임시 디렉터리 위치는 처음 쓸 때 `tempfile.tempdir`에 저장되고, 그 뒤 환경 변수 `TMPDIR`을 바꿔도 따르지 않는다. 그러니 `TMPDIR`만 바꾼 시험은 실제로 쓰인 디렉터리를 보지 못할 수 있다. |
| V32 | 관찰 | 4h `turtle`의 N 시각 | `review_probe.py` E | 4h만 선언한 `vessel-reference` 변형의 `turtle` 한 번 실행: `passed`, 진입 SIGNAL 11건. 각 SIGNAL의 `money_management.volatility_timestamp`는 `decision_ts`의 UTC 날 00:00이고, 2026-01-11 00:00보다 늦은 것이 2026-01-15, 01-16(두 건), 02-02, 02-07(두 건)이다. 지금의 일봉 계열(2026-01-11 00:00에서 끝남)을 쓰면 이 여섯 건이 모두 01-11 00:00을 읽는다. |

## 3. 결정

### 3.1 결정 표

| # | 결정 | 이유 | 버린 선택지 |
|---|---|---|---|
| D1 | **실행 시간대 선택**(`synthetic_timeframe(declared)`, F1): 선언에 `"1h"`가 있으면 `"1h"`. 없으면 선언 가운데 인공 경로가 만들 수 있는 것(D2) 중 **봉 길이가 가장 짧은 것**, 길이가 같으면 선언 순서에서 앞의 것. 하나도 없으면 `UnsupportedSyntheticTimeframe`(D7). 만들 수 없는 원소가 섞여 있어도 나머지에서 고른다. | `"1h"` 우선은 기준 일곱 전략의 경로가 구조적으로 바뀌지 않게 한다. 1h 전략이 나중에 더 짧은 시간대를 선언에 더해도 그 dry run이 소리 없이 옮겨 가지 않는다. 나머지 중 가장 짧은 것은 1분봉 수와 실행 시간이 가장 적고(V11, 3.4절), 선언 순서에 기대지 않는다. 같은 길이(예: `"2h"`와 `"120m"`, `"1d"`와 `"24h"`)에서만 순서를 쓰므로 결과는 늘 하나로 정해진다. | 선언 첫째(작성자가 쓴 순서에 따라 바뀜). 가장 긴 것(일봉이면 실행이 30초 이상, V11). 1h가 없으면 거부(문서 08의 4h 전략을 막음). |
| D2 | **만들 수 있는 시간대**(`producible_width(timeframe)`, F2): `core_lib.candles.timeframe_duration`이 `ValueError`나 `OverflowError` 없이 받아들이는 시간대(분, 시, 일의 양의 정수배) 가운데 길이가 하루 이하이고 **하루를 나누어떨어지게 하는** 것. 1h, 2h, 3h, 4h, 6h, 8h, 12h, 1d와 그 다른 표기(`60m`, `24h`, `1440m` 등), 1440의 약수인 분(1m, 5m, 15m, 30m 등)이 들고, 5h, 7h, 2d와 패턴에 맞지 않는 `1w`, 너무 커서 `OverflowError`가 나는 `1000000000d`는 빠진다. | epoch 1970-01-01 00:00은 UTC 자정이다. 봉 길이가 하루를 나누면 하루는 봉 길이의 정수배이므로 **모든 UTC 자정이 epoch 격자 위에 놓인다**. 그래서 경로 시작을 운영 자료처럼 격자에 두면서(D4) 날 경계와 funding 경계(8시간 간격, 8h 이하로 하루를 나누는 길이의 배수인 경우)가 봉 경계와 맞는다. 5h도 epoch 격자에는 놓을 수 있지만 그 격자는 대부분의 UTC 자정을 지나지 않는다. 하루보다 긴 시간대는 정책 일봉보다 실행 봉이 길어지고 1분봉이 1,612,800개(2d, 560 × 2,880)라 dry run이 실용적이지 않다. 이 경계 밖은 조용히 다른 시간대로 바꾸지 않고 거부한다(D7). 해석 오류를 `None`으로 바꾸므로 선택 함수가 예외로 멈추지 않는다. | 패턴에 맞는 모든 시간대(5h 봉은 하루 격자와 어긋나고 2d는 느림). 1h와 4h만 받는 닫힌 목록(다음 문서가 2h나 1d를 쓰면 다시 플랫폼 변경이 필요함). `ValueError`만 받기(`OverflowError`가 단계 6을 오류로 멈추게 함). |
| D3 | **봉 수 고정, 봉 길이만 바뀜.** warm-up 320봉, 평가 240봉, 같은 seed, 같은 뽑기 순서를 모든 시간대에 쓴다. 상수 이름 `WARMUP_HOURS`, `EVALUATION_HOURS`는 그대로 두고(기존 시험이 고정한다) 뜻을 "봉 수, 1h에서는 시간 수"로 docstring에 적는다. | 가격 열이 시간대와 무관하게 같아 fullspec의 "길이를 바꾸면 판정이 흔들린다"(V26)를 지킨다. 드리프트 주기 160봉도 봉 단위로 같다. EMA200 같은 봉 단위 warm-up이 시간대와 무관하게 320봉 안에 든다. 평가 구간의 **달력 길이**는 봉 길이에 비례해 늘어난다(3.4절). | 달력 길이 고정(4h에서 평가 60봉, warm-up 80봉이라 EMA200이 모자람). 상수 이름 바꾸기(기존 시험 수정이 늘어남). |
| D4 | **경로 시작은 그 시간대의 UTC epoch 격자에 맞춘다**(`path_base(timeframe)`): `BASE − ((BASE − epoch) mod 봉 길이)`. 1h와 15m에서는 나머지가 0이라 `BASE`(01:00) 그대로이고, 4h, 12h, 1d, 24h에서는 2026-01-01 00:00이다. | 운영 feed가 같은 격자로 봉을 묶는다(V6). 01:00에서 시작한 4h 봉은 운영 자료에 없는 봉이고 funding 경계를 모두 봉 안에 둔다(V7). Engine이 01:00 시작도 받아들이므로(V8, V10) 이것은 필수가 아니라 사실성의 선택이다. 1h의 `BASE`를 바꾸지 않으므로 H1을 지킨다. | `BASE` 01:00을 모든 시간대에 씀(운영과 다른 봉). `BASE`를 00:00으로 옮김(1h 경로가 바뀌어 H1 위반). |
| D5 | **일봉 계열은 평가 끝까지 늘린다**(`synthetic_daily_candles(seed, *, last_close=None)`): `last_close`가 없으면 지금처럼 `BASE + EVALUATION_HOURS`시간, feed는 경로 마지막 봉의 `close_time`을 넘긴다. 시작(60일 전)과 seed는 그대로다. | 지금 끝은 1h 평가 끝에 묶여 있어(V4) 4h 평가 구간 40일 중 앞 10일만 덮는다. Turtle의 N은 `available[-1]`로 가장 늦은 확정 값을 읽으므로 run은 멈추지 않지만 뒤 30일 동안 낡은 N을 쓴다(`engine.py` `_money_management_volatility` 1228~1268행, 1267행 `available[-1]`, 관찰 V32). 기준 1h 경로에서는 경로 마지막 `close_time`이 기본값과 같아 계열이 바뀌지 않고, 앞에서부터 뽑으므로 늘린 계열의 앞 70봉은 기존 계열과 같다(V10). | 일봉을 경로에서 합쳐 만들기(1h 경로는 warm-up 13일뿐이라 일봉 스무 개가 안 됨, fullspec 482~484행). 끝을 고정. |
| D6 | **하루 길이 경로는 그 자체가 일봉 계열이다.** 경로의 봉 길이가 하루이면(`"1d"`, `"24h"`, `"1440m"` 어느 표기든) feed의 일봉은 경로의 봉에서 `timeframe` 표시만 `"1d"`로 바꾼 목록이다(시각과 가격은 같다). 표기가 `"1d"`이면 이 목록은 경로와 같다. 하루 길이 경로에 `daily`를 따로 넘기면 `ValueError("a path one day wide is its own daily series")`로 거부한다(F3). | `"1d"` 경로에서는 Engine이 실행 계열과 정책 일봉을 같은 키로 한 번 읽으므로(V13) 두 계열이 있을 수 없다. `"24h"`나 `"1440m"` 경로에서는 키가 둘이지만, 운영 feed는 같은 1분봉을 같은 epoch 격자로 묶으므로 두 계열의 값이 같다(V6). 그러니 표기와 무관하게 같은 봉에서 N을 만드는 것이 운영과 같은 의미다. Engine은 요청한 시간대와 표시가 다른 봉을 거부하므로(V13, 2035~2036행) `"24h"` 경로를 그대로 `"1d"` 요청에 낼 수 없고 표시를 바꾼 사본을 낸다. 관찰 V28이 두 경우 모두 `passed`이고 N이 경로의 N임을 보였다. | 별도 계열을 우선(실행 봉과 정책 일봉이 다른 가격 열). 표기 `"1d"`만 경로로(첫 판, `"24h"` 전략이 별도 계열을 읽음). 하루 길이 표기를 `"1d"` 말고는 거부(같은 길이의 `"60m"`은 받으면서 `"24h"`만 막는 이유가 없음). |
| D7 | **만들 수 없으면 명시적으로 실패한다.** `UnsupportedSyntheticTimeframe(ValueError)`를 `run_config`에서, Engine을 만들기 전에 낸다. 메시지는 선언 목록과 규칙을 적는다(5.1절의 문장). 단계 6은 기존 오류 경로로, mode 검사를 지나 `dry_run_function`까지 간 mode마다 `dry-run-error` 발견을 내고 실패한다(V14). 명령줄은 `{"error": "UnsupportedSyntheticTimeframe: ..."}`와 exit 1이다. 다른 시간대로 바꾸어 돌리지 않는다. | 조용한 대체는 다른 전략을 시험한 것과 같다. 기존 발견 규칙을 쓰면 `author_check.py`의 오류 처리를 바꾸지 않아도 되고, 예외 타입 이름이 메시지 맨 앞에 남아 원인이 드러난다. `ValueError`의 하위 타입이라 기존에 `ValueError`를 기대하는 호출자도 깨지지 않는다. | 1h로 돌리기(Engine이 거부하거나 다른 전략을 시험함). 새 발견 규칙 이름(단계 6의 규칙 어휘가 늘고, 메시지로 이미 구별됨). |
| D8 | **보고에 실제 시간대를 싣는다.** `DryRunReport`에 마지막 필드 `timeframe: str`을 더하고, `_read_report`가 첫 run의 Evidence `BACKTEST_RUN_LOCAL.timeframe`에서 읽는다. 단계 6의 mode 요약에 `"timeframe"` 키를 더한다. 그래서 기존 시험 두 곳의 **모양 단언**이 바뀐다: C5(`test_the_command_line_prints_the_report_as_json`의 키 집합에 `"timeframe"`)와 C6(`test_author_check_command.py`의 `_report`가 `timeframe="1h"`를 넘김). 값 단언은 바뀌지 않는다. | 여러 시간대를 선언한 전략에서 어느 것이 돌았는지가 보고에 보여야 선택이 조용하지 않다. Engine이 기록한 값을 읽으므로 선택 함수와 실제 run이 어긋나면 드러난다. 기본값을 둔 필드(`timeframe: str = "1h"`)는 시험 수정을 피하지만 고쳐 쓰지 않은 호출자에서 거짓 값을 낸다. | 보고를 그대로 두기(선택이 보고에 안 보임). 기본값 있는 필드. |
| D9 | **기존 공개 이름과 동작을 지킨다.** `TIMEFRAME`, `BASE`, `WARMUP_HOURS`, `EVALUATION_HOURS`, `SEED`, `DAILY_SEED`, `DAILY_HISTORY_DAYS`의 값, `synthetic_hourly_candles(seed)`(= `synthetic_candles(TIMEFRAME, seed)`), `minute_candles`, `run_strategy`와 `dry_run`과 `main`의 시그니처, `SyntheticFeed(candles, daily=None)`의 시그니처, 1h 경로에서의 `LookupError` 문장을 그대로 둔다. `__all__`에 새 공개 이름 다섯(`UnsupportedSyntheticTimeframe`, `path_base`, `producible_width`, `synthetic_candles`, `synthetic_timeframe`)을 더한다. **동작의 보존은 표준 1h 경로 전체(`synthetic_hourly_candles()` 560봉)에 대한 것이다.** 경로의 일부만 넘긴 `SyntheticFeed`는 기본 일봉 계열이 그 일부의 끝까지로 바뀐다(예: 앞 320봉이면 HEAD는 70봉, 이 설계는 60봉). 그런 호출자는 저장소에 없다(V25). | `test_document_sourced_strategies_engine.py`와 `test_synthetic_dry_run.py`가 이 이름을 쓴다(V25). | 이름을 시간대 중립으로 바꾸기. |
| D10 | **능력 항목 셋**(5.2절): `money_management.protection_anchored_at_decision_price`(정책 절, `money_management.protection_fixed_at_entry` 뒤), `costs.funding_settlement`(새 절 "costs", `execution` 절 뒤), `exit.forced_close_at_last_close`(청산 절, `exit.trailing_stop` 뒤). 셋 다 `BEHAVIOR`이고 값에 배포 재고 이름이 없다. | id 접두는 기존 관례(V22)를 따르고, funding은 `core_lib.costs` 모듈의 일이라 `costs`를 새로 연다. 값은 기존처럼 불변 값(문자열, tuple)으로 둔다. fallback 값 0.0001은 run이 바꿀 수 있는 기본값이라 값이 아니라 문장에 적고 시험이 고정한다. 문장은 시험이 관찰하는 동작만 적는다. 봉 시작 경계의 정산 순서는 연속된 봉에서 관찰할 수 없으므로(V18) 적지 않는다. | dict 값(기존 항목에 없는 가변 값). 정책 mode 이름을 값에 쓰기(재고 시험이 거부). |
| D11 | **능력 시험은 `test_engine_and_harness.py` 끝에 더한다**(T11~T13). | backtest-service 시험은 `--import-mode=importlib`라 모듈끼리 import할 수 없고(`services/backtest-service/tests/conftest.py` 9~10행), 필요한 도우미(`_probe_candles`, `_liquidation_probe`, `_ManagedLiquidationStrategy`, `_HoldStrategyCatalog`, `_Feed`, `_Catalog`, `_prereg`, `_config`, `_run_liquidation_probe`)가 이 파일에 있다. 기존 항목도 이 파일의 시험을 `_ENGINE_TESTS`로 가리킨다. | `test_backtest_service_capabilities.py`(도우미를 다시 만들어야 함). |
| D12 | **1h 골든은 변경 전에 잡은 값으로, 기준 일곱 전략의 12쌍에만 고정한다**(T3, T4). T4의 매개변수는 시험 파일 안의 글자 그대로의 표 G이고 discovery에서 만들지 않는다. 표는 `EVIDENCE_SCHEMA_VERSION`("1.12.0")을 키로 둔다. 새 전략을 배포해도 T4를 고칠 필요가 없다. | 기존 Evidence 고정 시험과 같은 관례다(`_EVIDENCE_GOLDEN_HASHES`). Evidence 판이 바뀌면 값을 고치는 대신 새 키를 더하게 된다. 작성 규범 6.1절은 전략을 파일과 등록만으로 더하게 하므로, 새 전략이 진단 시험의 표를 고치게 해서는 안 된다. 기준 일곱 전략 가운데 하나의 코드가 바뀌어 dry run이 바뀌면 이 시험이 실패하며, 그 변경이 같은 changeset에서 값을 이유와 함께 고친다. 단계 6이 바로 그 변화를 보고하는 자리이므로 이 결합은 의도한 것이다. | 변경 전후를 같은 실행에서 비교(변경 전 코드가 시험 시점에 없음). 1h를 선언한 배포 전략이 모두 표에 있다는 단언(첫 판, 새 1h 전략마다 진단 시험 수정을 요구함). |
| D13 | **문서 동기화**: `docs/fullspec/author_check_and_scaffold_design.md` 3.4.1의 경로 문단에 시간대 규칙 세 문장(D1, D2와 D7, D4~D6)을 더하고 112행의 "1시간봉 공급 어댑터"를 "선언 시간대 공급 어댑터(1h 우선)"로 고친다. author-strategy skill과 작성 규범은 고치지 않는다(N5). | 그 절이 이 모듈의 설계 원본이다. | 고치지 않음(설계 원본이 낡음). |

### 3.2 1h 동일성 논증(H1)

기준 일곱 전략에서 새 코드가 만드는 값은 다음 이유로 기존 값과 **같은 객체 값**이다. 시험 T3과 T4가 이것을 확인하고, 관찰 V9와 V30이 이미
확인했다.

- 선택: 일곱 전략은 모두 `"1h"`를 선언하므로(V2) D1의 첫 분기에서 `"1h"`다.
- 시작: `(BASE − epoch) mod 1시간 = 0`(V7)이라 `path_base("1h") == BASE`다.
- 경로: 봉 길이 `w = timedelta(hours=1)`. 첫 시작 `BASE − w × 320`은 `BASE − timedelta(hours=320)`과 같다(timedelta는 정수 마이크로초 산술이라 정확하다). 봉 `i`의 시작 `첫 시작 + w × i`도 같다. `random.Random(SEED)`에서 봉마다 `gauss` 세 번을 같은 순서로 뽑고, 가격 식과 `Candle` 필드(시간대 문자열 `"1h"`, 거래량 100.0, `quote_volume` 10,000.0, `trade_count` 100)가 같다.
- 1분봉: `minute_candles`를 바꾸지 않는다.
- 일봉: 1h 경로의 봉 길이는 하루가 아니므로 D6의 분기에 들지 않는다. feed가 넘기는 `last_close`는 경로 마지막 `close_time` = `BASE + 240시간`이고 기본값과 같다.
- 실행 설정: `timeframe` `"1h"`, `start` `BASE`, `end` `BASE + w × 240` = `BASE + timedelta(hours=240)`, 나머지 필드는 바뀌지 않는다. 그래서 `config_hash`도 같다. 두 실행의 차이는 지금처럼 `run_name`뿐이다.
- 시계: `BacktestClock.from_candles`에 같은 경로를 준다.
- feed 분기: 경로 시간대가 `"1h"`이므로 F4의 분기와 오류 문장이 지금과 같다.
- Engine, 비용 모형, 카탈로그, 등록 행, 정책은 바뀌지 않는다(H5).

### 3.3 새 함수와 바뀌는 함수의 정의

pseudo code이며 이름과 시그니처는 구현이 그대로 쓴다. 타입 표기는 strict mypy를 지나는 꼴로 적었다.

```text
_DAY: Final = timedelta(days=1)
_EPOCH: Final = datetime(1970, 1, 1, tzinfo=UTC)

class UnsupportedSyntheticTimeframe(ValueError):
    """The strategy declares no timeframe the synthetic path can produce."""

def producible_width(timeframe: str) -> timedelta | None:
    try:
        width = timeframe_duration(timeframe)              # core_lib.candles
    except (ValueError, OverflowError):                    # V27: other text, or a count too large for timedelta
        return None
    if width > _DAY or _DAY % width != timedelta(0):
        return None
    return width

def synthetic_timeframe(declared: Sequence[str]) -> str:
    if TIMEFRAME in declared:
        return TIMEFRAME                                   # "1h" first, always
    best: tuple[timedelta, str] | None = None
    for timeframe in declared:                             # declared order
        width = producible_width(timeframe)
        if width is not None and (best is None or width < best[0]):   # strict "<": the first declared wins a tie
            best = (width, timeframe)
    if best is None:
        raise UnsupportedSyntheticTimeframe(_unsupported_message(declared))   # 5.1절 문장
    return best[1]

def _required_width(timeframe: str) -> timedelta:
    width = producible_width(timeframe)
    if width is None:
        raise UnsupportedSyntheticTimeframe(_unsupported_message([timeframe]))
    return width

def path_base(timeframe: str) -> datetime:
    return BASE - (BASE - _EPOCH) % _required_width(timeframe)

def synthetic_candles(timeframe: str = TIMEFRAME, seed: int = SEED) -> list[Candle]:
    width = _required_width(timeframe); base = path_base(timeframe)
    rng = random.Random(seed); first_open = base - width * WARMUP_HOURS
    (지금의 synthetic_hourly_candles 본문과 같은 반복; opened = first_open + width * index,
     close_time = opened + width, timeframe = timeframe)

def synthetic_hourly_candles(seed: int = SEED) -> list[Candle]:
    return synthetic_candles(TIMEFRAME, seed)

def synthetic_daily_candles(seed: int = DAILY_SEED, *, last_close: datetime | None = None) -> list[Candle]:
    end = BASE + timedelta(hours=EVALUATION_HOURS) if last_close is None else last_close
    (나머지는 지금과 같음; 하루에 uniform 네 번)

class SyntheticFeed(DataFeed):
    def __init__(self, candles: Sequence[Candle], daily: Sequence[Candle] | None = None) -> None:
        path = list(candles)
        if not path or len({candle.timeframe for candle in path}) != 1:
            raise ValueError("the synthetic feed needs a non-empty path on one timeframe")
        self._timeframe = path[0].timeframe
        self._candles = path
        self._minutes = minute_candles(path)
        if path[0].close_time - path[0].open_time == _DAY:            # "1d", "24h", "1440m" (D6)
            if daily is not None:
                raise ValueError("a path one day wide is its own daily series")
            self._daily = [dataclasses.replace(candle, timeframe="1d") for candle in path]
        elif daily is None:
            self._daily = synthetic_daily_candles(last_close=path[-1].close_time)
        else:
            self._daily = list(daily)

    def candles(self, symbol: str, tf: str, up_to: datetime) -> list[Candle]:
        (symbol 검사는 지금과 같음)
        if tf == "1m": source = self._minutes
        elif tf == self._timeframe: source = self._candles
        elif tf == "1d": source = self._daily
        else: raise LookupError(f"the synthetic feed serves {self._timeframe}, 1m, and 1d only")
        return [candle for candle in source if candle.close_time <= up_to]

    (source_candles, funding, mark_price는 지금과 같음)

def run_config(strategy_id: str, money_management: Mapping[str, object], *,
               run_name: str | None = None, strategies: Mapping[str, AdapterClass] | None = None) -> RunConfig:
    adaptee = (지금과 같음)
    timeframe = synthetic_timeframe(adaptee.get_metadata().supported_timeframes)   # D7의 예외가 여기서 난다
    start = path_base(timeframe); width = _required_width(timeframe)
    (지금의 dict에서 "timeframe": timeframe, "start": start, "end": start + width * EVALUATION_HOURS)

def run_strategy(strategy_id: str, money_management: Mapping[str, object], root: Path, *,
                 run_name: str | None = None) -> RunResult:
    found = _discovered()
    config = run_config(strategy_id, money_management, run_name=run_name, strategies=found)
    candles = synthetic_candles(config.timeframe)
    (나머지는 지금과 같음: SyntheticFeed(candles), BacktestClock.from_candles(candles), ...)

def _read_report(strategy_id: str, mode: str, first: RunResult, second: RunResult) -> DryRunReport:
    SELECT warmup_candles, timeframe FROM BACKTEST_RUN_LOCAL   # timeframe을 DryRunReport.timeframe에
```

`run_strategy`에서 경로를 실행 설정 **뒤에** 만든다. 경로는 자기 `random.Random`만 쓰므로(V3) 순서를 바꿔도 값이 같다.

**1m 경로.** `"1m"`도 D2에 든다. 그때 feed의 `"1m"` 분기가 경로 분기보다 앞이라 `"1m"` 요청에는 `minute_candles(경로)`가 나간다. 값은 경로와
같고 `quote_volume`과 `trade_count`만 `None`이다. Engine은 1m 실행에서 실행 계열을 1분봉 원천으로 다시 쓰고 `candles("1m")`을 따로 부르지
않는다(V29). 1m만 선언한 배포 전략은 지금 없고, 이 경우를 T8(feed)과 T14(실제 실행)로 시험한다.

**mypy.** 첫 판의 `min(producible, key=producible_width)`는 key가 `timedelta | None`을 돌려주어 strict mypy가 거부한다. 위의 반복은 해석에
성공한 길이를 그 표기와 함께 들고 다니므로 `None`이 비교에 들어가지 않는다.

### 3.4 확인하라고 한 네 가지

| 질문 | 답 | 근거 |
|---|---|---|
| `BASE` 01:00과 4h 격자 | 01:00은 4h 격자(00:00, 04:00, ...)에 있지 않다. 그대로 쓰면 4h 봉이 01:00, 05:00, ...에 열리고 funding 경계가 모두 봉 안에 든다. Engine은 이것을 받아들이지만(빈 봉 계약은 기록 구간 시작 기준) 운영 자료와 다른 봉이다. D4가 4h 경로를 2026-01-01 00:00에서 시작하게 하고 1h는 01:00 그대로 둔다. | V6, V7, V8, V10 |
| 평가 구간 길이와 일봉 계열 | 봉 수가 고정이므로 달력 길이는 봉 길이에 비례한다. 1h 10일(2026-01-01 01:00~01-11 01:00), 4h 40일(01-01 00:00~02-10 00:00), 12h 120일, 1d 240일(01-01 00:00~08-29 00:00). warm-up 시작은 1h 2025-12-18 17:00, 4h 2025-11-08 16:00, 12h 2025-07-25, 1d 2025-02-15. 지금의 일봉 계열은 2026-01-11 00:00에 끝나 4h 평가의 뒤 30일을 덮지 못한다. D5가 끝을 경로 마지막 `close_time`으로 늘린다(4h에서 100봉). 일봉 시작(2025-11-02)은 그대로이고 Turtle은 평가 시작 전 일봉 60개를 갖는다. 하루 길이 경로는 경로 자체가 일봉이다(D6). | V4, V10, V28, `proto_timeframes.py`의 출력 |
| 1분봉 수와 실행 시간 | 1분봉 수는 `560 × 봉 길이(분)`이다. 1m 560, 15m 8,400, 1h 33,600, 4h 134,400, 12h 403,200, 1d 806,400. 한 쌍(두 번 실행)의 관찰 시간은 1m 1.85~1.93초, 15m 1.26~1.75초, 1h 1.61~2.35초, 4h 3.34~3.89초, 12h 11.7~12.1초, 1d 29.5~30.2초(한 번 실행 14.8초). 늘어나는 부분은 1분봉에 비례하는 일(1분봉 생성, 원천 대조 `_validate_minute_origin`, 출처 스냅샷 직렬화)과 funding 정산 가격 찾기다. `_funding_price`는 **정산하는 경계마다** 1분봉 기록을 앞에서부터 훑으므로 경계 하나의 비용이 1분봉 수에 비례하고, 경계 수(하루 세 개)는 달력 길이에 비례한다. 단계 6은 mode마다 한 쌍을 돌리므로 4h 전략 하나의 단계 6은 mode 수 × 약 4초다. | V1, V10, V11, V28, V29; `engine.py` `_funding_price` 1915~1928행, `_record_source_snapshots` 2501~2526행 |
| 1d만 선언한 전략에서 실행 봉과 정책 일봉 | 같은 봉이어야 한다. `"1d"`에서는 Engine이 같은 키로 한 번 읽기 때문이고, `"24h"`나 `"1440m"`에서는 운영 feed라면 같은 값이 나오기 때문이다. D6이 하루 길이 경로의 일봉을 경로 자체(표시만 `"1d"`)로 둔다. 관찰에서 두 경우 모두 N이 경로의 N이고 `passed`다. | V11, V13, V28 |

## 4. 다이어그램

범례: `<<existing>>` 그대로, `<<changed>>` 이 변경이 바꿈, `<<new>>` 이 변경이 더함. 클래스 다이어그램의 멤버 끝 낱말(new, changed)은
그 멤버만의 표시이고, 표시가 없는 멤버는 그 클래스의 표시를 따른다. 인자 목록의 `*` 뒤 인자는 keyword-only다. sequence diagram과 순서도에서는
참여자와 노드 이름 끝에 같은 표시를 괄호로 붙인다.

### 4.1 클래스 다이어그램

```mermaid
classDiagram
    direction LR
    class synthetic_dry_run {
        <<changed module backtest_service/diagnostics/synthetic_dry_run.py>>
        +SYMBOL: str = BTCUSDT
        +TIMEFRAME: str = 1h  meaning changed: the preferred timeframe
        +BASE: datetime = 2026-01-01 01:00 UTC
        +WARMUP_HOURS: int = 320  meaning changed: bars
        +EVALUATION_HOURS: int = 240  meaning changed: bars
        +SEED: int = 20260923
        +DAILY_SEED: int = 20260927
        +DAILY_HISTORY_DAYS: int = 60
        -_DAY: timedelta  new
        -_EPOCH: datetime  new
        +producible_width(timeframe: str) timedelta or None  new
        +synthetic_timeframe(declared: Sequence[str]) str  new
        +path_base(timeframe: str) datetime  new
        +synthetic_candles(timeframe: str, seed: int) list[Candle]  new
        +synthetic_hourly_candles(seed: int) list[Candle]  changed
        +synthetic_daily_candles(seed: int, *, last_close: datetime or None) list[Candle]  changed
        +minute_candles(candles: Sequence[Candle]) list[Candle]
        +run_config(strategy_id: str, money_management: Mapping, *, run_name: str or None, strategies: Mapping or None) RunConfig  changed
        +run_strategy(strategy_id: str, money_management: Mapping, root: Path, *, run_name: str or None) RunResult  changed
        +dry_run(strategy_id: str, mode: str, settings: Mapping or None) DryRunReport
        +main(argv: Sequence[str] or None) int
        -_required_width(timeframe: str) timedelta  new
        -_unsupported_message(declared: Sequence[str]) str  new
        -_read_report(strategy_id: str, mode: str, first: RunResult, second: RunResult) DryRunReport  changed
        -_discovered() Mapping[str, AdapterClass]
    }
    class UnsupportedSyntheticTimeframe {
        <<new>>
    }
    class ValueError {
        <<existing builtin>>
    }
    class DataFeed {
        <<existing abstract class core_lib.ports.DataFeed>>
        +candles(symbol: str, tf: str, up_to: datetime) list[Candle]
        +funding(symbol: str, at: datetime) Decimal
        +mark_price(symbol: str, at: datetime) Decimal
    }
    class _SourceOrigin {
        <<existing Protocol backtest_service.engine.engine>>
        +source_candles(symbol: str, range_start: datetime, range_end: datetime) tuple[Candle, ...]
    }
    class SyntheticFeed {
        <<changed>>
        -_timeframe: str  new
        -_candles: list[Candle]
        -_minutes: list[Candle]
        -_daily: list[Candle]  changed: the path relabelled 1d when one day wide
        +__init__(candles: Sequence[Candle], daily: Sequence[Candle] or None) changed
        +candles(symbol: str, tf: str, up_to: datetime) list[Candle]  changed
        +source_candles(symbol: str, range_start: datetime, range_end: datetime) tuple[Candle, ...]
        +funding(symbol: str, at: datetime) Decimal
        +mark_price(symbol: str, at: datetime) Decimal
    }
    class DryRunReport {
        <<changed frozen dataclass>>
        +strategy_id: str
        +mode: str
        +integrity_status: str
        +trade_count: int
        +exit_reasons: Mapping[str, int]
        +warmup_candles: int
        +evidence_hash: str
        +hashes_match: bool
        +warning: str or None
        +timeframe: str  new
    }
    class author_check {
        <<changed module backtest_service/author_check.py>>
        +main(argv: Sequence[str] or None) int
        +check(strategy_id: str, *, mode_settings, runner, probe, dry_run_function) CheckReport
        +stage_dry_run(strategy_id: str, cls: AdapterClass, *, mode_settings, policies, dry_run_function) StageResult  changed: mode summary gains timeframe
    }
    class Engine {
        <<existing backtest_service.engine.Engine>>
        +run(config: RunConfig) RunResult
        +step_open(candle: Candle) None
        +step_close(candle: Candle) None
        +walk_triggers(position: Position, subcandles: list[Candle]) Fill or None
        +finalize() RunResult
        -_managed_signal(candle: Candle, decision: DecisionIntent) TradingSignal
        -_apply_fill(fill: Fill, *, decision_id: int or None, signal: TradingSignal or None, candidate_id: int or None) None
        -_prepare_funding_sources() None
        -_settle_at_boundary(boundary: datetime) None
        -_funding_price(boundary: datetime) tuple[Decimal, str]
        -_close_at_data_gap(candle: Candle) None
        -_turtle_n_from_daily(period: int) tuple
        -_stop_price: Decimal or None
        -_take_profit_price: Decimal or None
        -_funding_rates: dict
    }
    class RunConfig {
        <<existing>>
        +timeframe: str
        +start: datetime
        +end: datetime
    }
    class timeframe_duration {
        <<existing function core_lib.candles>>
    }
    class Capability {
        <<existing frozen dataclass core_lib.capabilities>>
        +id: str
        +statement: str
        +value: object
        +proof: CapabilityProof
        +verified_by: tuple[str, ...]
    }
    class PLATFORM_CAPABILITIES {
        <<changed Mapping in core_lib/capabilities.py>>
        +money_management.protection_anchored_at_decision_price  new
        +costs.funding_settlement  new
        +exit.forced_close_at_last_close  new
    }
    class MoneyManagementBase {
        <<existing core_lib.money_management>>
        +plan_entry(decision, market: MarketSnapshot, account, global_limits) MoneyManagementPlan
    }
    class BacktestCostModel {
        <<existing>>
        +funding_rate(at: datetime) Decimal
    }
    class match {
        <<existing function core_lib.execution.matcher>>
    }
    ValueError <|-- UnsupportedSyntheticTimeframe
    DataFeed <|-- SyntheticFeed
    _SourceOrigin <|.. SyntheticFeed
    synthetic_dry_run ..> UnsupportedSyntheticTimeframe : raises from run_config
    synthetic_dry_run ..> timeframe_duration : producible_width
    synthetic_dry_run ..> SyntheticFeed : builds
    synthetic_dry_run ..> RunConfig : run_config
    synthetic_dry_run ..> Engine : run_strategy
    synthetic_dry_run ..> DryRunReport : dry_run
    author_check ..> synthetic_dry_run : dry_run
    Engine ..> DataFeed : candles, funding, mark_price
    Engine ..> _SourceOrigin : source_candles
    Engine ..> MoneyManagementBase : plan_entry once per entry
    Engine ..> BacktestCostModel : funding_rate on LookupError, in the prefetch
    Engine ..> match : through BacktestBroker.submit
    PLATFORM_CAPABILITIES o-- Capability
```

### 4.2 sequence diagram

S1. 단계 6과 명령줄의 성공 경로(만들 수 있는 시간대).

```mermaid
sequenceDiagram
    participant CLI as author_check.main / synthetic_dry_run.main (existing)
    participant AC as author_check.check, stage_dry_run (changed)
    participant DR as synthetic_dry_run.dry_run (existing)
    participant TD as tempfile.TemporaryDirectory (existing)
    participant RS as run_strategy (changed)
    participant RC as run_config (changed)
    participant ST as synthetic_timeframe (new)
    participant PB as path_base, synthetic_candles (new)
    participant F as SyntheticFeed (changed)
    participant E as Engine.run (existing)
    participant RR as _read_report (changed)
    alt python -m backtest_service.author_check <id>
        CLI->>AC: check(strategy_id, mode_settings=...)
        AC->>AC: stage_dry_run(strategy_id, cls, mode_settings=..., dry_run_function=dry_run)
        AC->>DR: dry_run(strategy_id, mode, settings) for each mode past the mode checks
    else python -m backtest_service.diagnostics.synthetic_dry_run <id> <mode>
        CLI->>DR: dry_run(strategy_id, mode, settings)
    end
    DR->>TD: allocate synthetic-dry-run-*
    loop first: run_name None, root/first, second: run_name="again-<id>", root/second
        DR->>RS: run_strategy(strategy_id, money_management, root, run_name=...)
        RS->>RC: run_config(strategy_id, money_management, run_name=..., strategies=found)
        RC->>ST: synthetic_timeframe(metadata.supported_timeframes)
        ST-->>RC: "1h" if declared, else the shortest producible
        RC->>PB: path_base(timeframe)
        RC-->>RS: RunConfig(timeframe, start=base, end=base + width x 240)
        RS->>PB: synthetic_candles(config.timeframe)
        PB-->>RS: 560 bars on the timeframe grid
        RS->>F: SyntheticFeed(candles)
        RS->>E: Engine(feed, broker, BacktestClock.from_candles(candles), ...).run(config)
        E-->>RS: RunResult
    end
    DR->>RR: _read_report(strategy_id, mode, first, second)
    RR-->>DR: DryRunReport(..., timeframe from BACKTEST_RUN_LOCAL)
    DR->>TD: remove the directory
    alt stage 6
        DR-->>AC: report
        AC->>AC: modes[mode] gains "timeframe", integrity and hash rules unchanged
    else command line
        DR-->>CLI: report
        CLI->>CLI: print JSON with ten keys, exit 0
    end
```

S2. 만들 수 없는 시간대(실패 경로). Engine을 만들지 않는다.

```mermaid
sequenceDiagram
    participant M as synthetic_dry_run.main or author_check.stage_dry_run (existing error handling)
    participant DR as dry_run (existing)
    participant TD as tempfile.TemporaryDirectory (existing)
    participant RS as run_strategy (changed)
    participant RC as run_config (changed)
    participant ST as synthetic_timeframe (new)
    M->>DR: dry_run(strategy_id, mode, settings)
    DR->>TD: allocate synthetic-dry-run-*
    DR->>RS: run_strategy(...)
    RS->>RC: run_config(...)
    RC->>ST: synthetic_timeframe(["2d"])
    ST--xRC: raise UnsupportedSyntheticTimeframe
    RC--xRS: propagates, no Engine constructed
    RS--xDR: propagates
    DR->>TD: the context manager removes the directory
    DR--xM: propagates
    alt main
        M->>M: print {"error": "UnsupportedSyntheticTimeframe: ..."}, return 1
    else stage 6
        M->>M: Finding("dry-run-error", "UnsupportedSyntheticTimeframe: ...", {"mode": mode}) for each mode that reached dry_run, stage failed
    end
```

S3. Engine이 인공 feed에서 계열을 읽는 경로(시간대별)와 읽지 못하는 계열의 전파.

```mermaid
sequenceDiagram
    participant AC as author_check.stage_dry_run (existing)
    participant E as Engine.run (existing)
    participant F as SyntheticFeed.candles (changed)
    participant D as synthetic_daily_candles (changed)
    Note over F: built by run_strategy for each run
    alt path one day wide (1d, 24h, 1440m)
        F->>F: daily = the path relabelled 1d (no call to D)
    else any other path
        F->>D: synthetic_daily_candles(last_close=candles[-1].close_time)
        D-->>F: 60 days before BASE's day through the path end
    end
    Note over E: _warmups_by_stream builds one key per (symbol, timeframe): the execution stream, the resolved series specs in resolved-spec order, and the policy requirement. Equal keys merge, so a Turtle 1d requirement and a declared 1d series, or a 1d path, are one key
    loop each key once, in that order (no order among other timeframes is promised)
        E->>F: candles(SYMBOL, timeframe, end)
        alt timeframe is 1m
            F-->>E: minute_candles(path), the 1m branch comes first
        else timeframe is the path timeframe
            F-->>E: the path
        else timeframe is 1d
            F-->>E: the extended daily series, or the path relabelled 1d on a path one day wide
        else any other timeframe
            F--xE: LookupError("the synthetic feed serves {path timeframe}, 1m, and 1d only")
            E--xAC: propagates out of _load_histories wherever it comes, the remaining keys, _prepare_funding_sources and the origin read do not run, then through run_strategy and dry_run
            AC->>AC: Finding("dry-run-error", "LookupError: the synthetic feed serves 1h, 1m, and 1d only", {"mode": mode}) on a 1h path
        end
    end
    Note over E: later, _prepare_funding_sources (Engine.run line 510) and _record_source_snapshots (line 570)
    alt the path is 1m
        Note over E: _prepare_funding_sources reuses the execution history as the 1m source, no second candles("1m")
    else
        E->>F: candles(SYMBOL, "1m", end)
        F-->>E: minute_candles(path)
    end
    E->>F: source_candles(SYMBOL, range_start, end)
    F-->>E: the minutes with range_start <= open_time and close_time <= end
```

S4. 보호 가격의 기준(능력 항목 `money_management.protection_anchored_at_decision_price`, 코드는 그대로).

```mermaid
sequenceDiagram
    participant E as Engine (existing)
    participant S as Strategy.analyze (existing)
    participant P as policy.plan_entry (existing)
    participant B as BacktestBroker.submit, match (existing)
    Note over E: step_close of the deciding bar
    E->>S: analyze(market_data, position)
    S-->>E: DecisionIntent(ENTER_LONG, reference_price, the close when built by StrategyBase.decide)
    E->>P: plan_entry(decision, MarketSnapshot(reference_price = decision.reference_price, volatility), account, limits)
    P-->>E: plan(stop_loss = reference - side x distance, take_profit only for manual, requested_quantity)
    E->>E: _managed_signal: TradingSignal(price = reference, stop_loss, take_profit), SIGNAL and DECISION record them
    E->>E: _handle_signal calls _size(signal)
    alt sizing_method risk_based
        E->>E: _size takes the plan's requested_quantity
    else sizing_method pct (not with turtle)
        E->>E: _size computes cash x position_size_pct / signal price, ignoring requested_quantity
    end
    E->>E: _handle_signal queues the entry with that quantity for the next bar
    Note over E: step_open of the next bar
    E->>B: configure_execution(risk_budget = equity x risk_per_trade under risk_based, None under pct, available_margin = cash), submit(entry request)
    B->>B: reference = next open, slippage applied, quantity may be reduced to the available margin in either mode and to the risk budget only when one is given (risk_based), the order's own stop_price is recomputed for that check only
    B-->>E: Fill(reference_price = next open, timestamp = max(next open, deciding close + 1 ms))
    alt the entry liquidation check finds the fill unprotected
        E->>E: _apply_fill records the refusal, no position, no protection
    else
        E->>E: _apply_fill sets _stop_price and _take_profit_price = plan levels rounded to the price tick (not re-derived from the fill)
    end
    Note over E: step_open of each later bar
    E->>E: walk_triggers(position, [candle]) passes _stop_price and _take_profit_price to resolve_triggers
```

S5. funding 정산(능력 항목 `costs.funding_settlement`, 코드는 그대로).

```mermaid
sequenceDiagram
    participant R as Engine.run (existing)
    participant PF as _prepare_funding_sources (existing)
    participant F as DataFeed.funding (existing)
    participant C as BacktestCostModel.funding_rate (existing)
    participant O as Engine.step_open (existing)
    participant SB as _settle_at_boundary (existing)
    participant T as _complete_trade (existing)
    R->>PF: before the bar loop
    alt market type is not futures
        PF-->>R: return (no rates, every later settlement returns at the first guard)
    else futures
        loop each boundary in (start, end]
            PF->>F: funding(symbol, boundary)
            alt measured
                F-->>PF: rate, source "measured"
            else LookupError
                PF->>C: funding_rate(boundary)
                C-->>PF: cost_values funding_fallback_rate (default 0.0001), source "fallback"
            end
            PF->>PF: _funding_rates[boundary] = (rate, source)
        end
    end
    Note over O: each evaluated bar
    O->>SB: _settle_at_boundary(candle.open_time), on contiguous bars already settled by the previous bar or no position
    O->>O: fill pending orders at this open
    loop each boundary in (open, close]
        O->>SB: _settle_at_boundary(boundary)
        Note over SB: returns unless futures, boundary is 00:00/08:00/16:00 UTC, a position and trade exist, entry fill is before the boundary, and the boundary is not settled yet
        SB->>SB: rate from _funding_rates (the uncached feed and fallback branch is not reached from Engine.run)
        SB->>SB: _funding_price(boundary), apply_funding, append FUNDING_SETTLEMENT(settled_at = boundary, funding_rate, rate_source) to the trade
        opt the settlement exhausts the position margin
            SB->>SB: liquidation fill at boundary + 1 ms, exit_reason LIQUIDATION
        end
    end
    O->>O: walk_triggers (stop, target, liquidation)
    Note over T: when the trade completes
    T->>T: write the trade's FUNDING_SETTLEMENT records to Evidence
```

S6. 자료 끝과 빈 봉의 청산(능력 항목 `exit.forced_close_at_last_close`, 코드는 그대로).

```mermaid
sequenceDiagram
    participant R as Engine.run loop (existing)
    participant SC as step_close (existing)
    participant H as _handle_signal (existing)
    participant G as _close_at_data_gap (existing)
    participant Z as finalize (existing)
    participant B as BacktestBroker (existing)
    R->>R: step_open, step_close of bar k
    SC->>SC: None records nothing, HOLD records its own reason
    opt a signal on bar k
        SC->>H: _handle_signal(bar k, signal)
        alt exit with no position, or a same-side entry, or over the exposure limit
            H->>H: skip no_position, pyramiding_disabled, or exposure_limit
        else an order that needs bar k+1, and k+1 is missing or k is last
            H->>H: skip next_candle_gap or end_of_data, no order
        end
    end
    alt a later evaluated bar exists and its open_time != bar k close_time
        R->>G: _close_at_data_gap(bar k)
        G->>G: DECISION(exit, decision_ts = bar k close_time)
        G->>B: exit request with next bar = terminal bar (OHLC = bar k close, open at close_time + 1 ms)
        B-->>G: Fill(reference_price = bar k close, slippage and fee applied, timestamp close_time + 1 ms)
        G->>G: Engine sets exit_reason DATA_GAP on the returned fill
    else bar k is the last evaluated bar
        R->>Z: finalize()
        Z->>B: exit request with next bar = terminal bar (OHLC = bar k close, open at close_time + 1 ms)
        B-->>Z: Fill(reference_price = bar k close, slippage and fee applied, timestamp close_time + 1 ms)
        Z->>Z: Engine sets exit_reason END_OF_DATA, EXECUTION without a DECISION
    end
```

### 4.3 순서도

F1. `synthetic_timeframe`(new).

```mermaid
flowchart TD
    A["synthetic_timeframe(declared) (new)"] --> B{"'1h' in declared?"}
    B -- yes --> R1["return '1h' (F1-a)"]
    B -- no --> L["best = None, for each timeframe in declared order"]
    L --> W{"producible_width(timeframe) is not None and (best is None or width < best width)?"}
    W -- yes --> U["best = (width, timeframe)"]
    W -- no --> N["keep best (unproducible or not shorter) (F1-d)"]
    U --> M{"more declared?"}
    N --> M
    M -- yes --> W
    M -- no --> D{"best is None?"}
    D -- yes --> X["raise UnsupportedSyntheticTimeframe (F1-c)"]
    D -- no --> E["return best timeframe: the shortest, the first declared on equal width (F1-b)"]
```

F2. `producible_width`(new).

```mermaid
flowchart TD
    A["producible_width(timeframe) (new)"] --> B{"timeframe_duration(timeframe)"}
    B -- "ValueError (pattern)" --> N1["None (F2-a)"]
    B -- "OverflowError (count too large)" --> N3["None (F2-d)"]
    B -- width --> C{"width <= 1 day and 1 day % width == 0?"}
    C -- no --> N2["None (F2-b)"]
    C -- yes --> W["width (F2-c)"]
```

F3. `SyntheticFeed.__init__`의 일봉 원천(changed).

```mermaid
flowchart TD
    A["SyntheticFeed(candles, daily) (changed)"] --> G{"candles non-empty and on one timeframe?"}
    G -- no --> X1["ValueError (F3-a)"]
    G -- yes --> B{"first bar close_time - open_time == 1 day?"}
    B -- yes --> C{"daily given?"}
    C -- yes --> X2["ValueError: a path one day wide is its own daily series (F3-b)"]
    C -- no --> D1["daily = the path relabelled 1d, equal to the path when spelled 1d (F3-c)"]
    B -- no --> E{"daily given?"}
    E -- yes --> D2["daily = given (F3-d, existing behavior)"]
    E -- no --> D3["daily = synthetic_daily_candles(last_close = path end) (F3-e)"]
```

F4. `SyntheticFeed.candles`의 분기(changed: 상수 대신 경로 시간대와 비교).

```mermaid
flowchart TD
    A["candles(symbol, tf, up_to) (changed)"] --> S{"symbol == SYMBOL?"}
    S -- no --> L1["LookupError: serves BTCUSDT only (F4-a, existing)"]
    S -- yes --> M{"tf == '1m'?"}
    M -- yes --> O1["minutes (F4-b)"]
    M -- no --> P{"tf == path timeframe?"}
    P -- yes --> O2["the path (F4-c)"]
    P -- no --> Q{"tf == '1d'?"}
    Q -- yes --> O3["daily series (F4-d)"]
    Q -- no --> L2["LookupError: serves path timeframe, 1m, and 1d only (F4-e)"]
    O1 --> U["keep close_time <= up_to (F4-f)"]
    O2 --> U
    O3 --> U
```

F5. funding 정산의 가드(existing, 능력 항목이 기록함).

```mermaid
flowchart TD
    A["_settle_at_boundary(boundary) (existing)"] --> B{"market type futures?"}
    B -- no --> Z0["no settlement (F5-a, spot)"]
    B -- yes --> B2{"UTC 00:00/08:00/16:00 exactly?"}
    B2 -- no --> Z1["no settlement (F5-b)"]
    B2 -- yes --> C{"position and active trade, entry fill before boundary, boundary not settled?"}
    C -- no --> Z2["no settlement (F5-c)"]
    C -- yes --> K{"rate prefetched by _prepare_funding_sources?"}
    K -- "no (not reached from Engine.run, V18)" --> Q{"feed.funding returns a rate?"}
    K -- yes --> S{"prefetched source"}
    S -- measured --> M["measured rate (F5-d)"]
    S -- fallback --> FB["cost model fallback rate, default 0.0001 unless cost_values sets it (F5-e)"]
    Q -- yes --> M
    Q -- LookupError --> FB
    M --> R["apply funding, FUNDING_SETTLEMENT row on the trade"]
    FB --> R
    R --> X{"margin exhausted?"}
    X -- yes --> LQ["LIQUIDATION at boundary + 1 ms (F5-f)"]
    X -- no --> DONE["position continues (F5-g)"]
```

F6. 자료 끝과 빈 봉(existing, 능력 항목이 기록함).

```mermaid
flowchart TD
    A["step_close of bar k (existing)"] --> A1{"analyze returned?"}
    A1 -- None --> C
    A1 -- HOLD --> H0["record HOLD with its reason (F6-g)"] --> C
    A1 -- "a signal or a managed entry" --> P{"exit without position, same-side entry, or over the exposure limit?"}
    P -- yes --> S0["skip no_position, pyramiding_disabled, or exposure_limit (F6-h)"] --> C
    P -- no --> B{"bar k+1 missing or k last?"}
    B -- yes --> S["skip next_candle_gap or end_of_data (F6-a)"] --> C
    B -- no --> Q["queue the order for bar k+1"] --> C
    C{"k is the last evaluated bar?"}
    C -- yes --> E{"position open?"}
    E -- yes --> X1["finalize: END_OF_DATA at bar k close, close_time + 1 ms, no DECISION (F6-b)"]
    E -- no --> N1["nothing (F6-c)"]
    C -- no --> G{"bar k+1 open_time != bar k close_time?"}
    G -- no --> N2["next bar (F6-d)"]
    G -- yes --> H{"position open?"}
    H -- yes --> X2["DATA_GAP at bar k close, close_time + 1 ms, DECISION at close_time (F6-e)"]
    H -- no --> N3["nothing (F6-f)"]
```

보호 가격의 기준(S4)에는 이 변경이 기록하는 새 판단이 없다. 진입 청산 검사의 거부와 matcher의 수량 줄이기는 기존 능력 항목과 기존 시험이
다루는 판단이고(`test_entry_check_refuses_a_managed_plan_at_the_fill_price_not_the_reference` 등), 이 항목은 그 판단을 지난 포지션의 보호 가격이
어디서 오는지만 적는다. 그러니 순서도는 필요 없다.

## 5. 문장과 능력 항목

### 5.1 `UnsupportedSyntheticTimeframe`의 메시지

```text
the synthetic dry run cannot produce any declared timeframe {declared!r}: it runs at 1h when 1h is declared, otherwise at the shortest declared timeframe that is a whole number of minutes, hours, or days dividing one day
```

`{declared!r}`는 선언 목록을 `list`로 바꾼 것의 `repr`이다(예: `['2d']`). 명령줄과 단계 6의 메시지는 이 앞에 `UnsupportedSyntheticTimeframe: `이 붙는다.

### 5.2 `capabilities.py`에 더할 항목

`verified_by`의 `_ENGINE_TESTS`, `_CORE_TESTS`는 기존 상수다. `_COST_TESTS: Final = "services/core-lib/tests/test_costs_and_sizing.py"`를 상수
목록(`capabilities.py` 105~117행)에 더한다.

```python
    # (money management section, after money_management.protection_fixed_at_entry)
    Capability(
        id="money_management.protection_anchored_at_decision_price",
        statement=(
            "A policy plans its stop, and its target when it plans one, once, at the close of "
            "the bar that decided, from the decision's reference_price. StrategyBase.decide "
            "sets that price to the deciding bar's close, which the authoring contract names as "
            "the usual value, but a strategy may give another price; the Engine gives the "
            "policy no other price. The entry then fills on the next bar: the fill's reference "
            "price is that bar's open, entry slippage is applied to it, and it executes at "
            "least one millisecond after the deciding close. Under risk_based sizing the "
            "requested quantity is the plan's; under pct sizing, which turtle does not accept, "
            "the Engine computes it from cash, position_size_pct, and the signal price instead. "
            "The fill may still reduce it to fit the available margin in either mode, and, "
            "under risk_based sizing only, to fit the risk budget: equity times "
            "risk_per_trade divided by the distance from the decision's reference_price to the "
            "planned stop, a distance that is not measured from the fill. An entry that would "
            "be liquidated before its stop at the fill price is refused. Once filled, "
            "the Engine keeps the planned stop and target, rounded to the price tick, as the "
            "position's protection; they are not re-derived from the fill, and a stop the "
            "execution layer recomputes for its own quantity check does not replace them. So "
            "when the next bar opens away from the reference price, the stop and target sit at "
            "their planned distance from that price, not from the fill; an entry that fills "
            "farther from its stop than the reference price can lose more than the risk "
            "budget when the stop is hit, and a document that measures the stop and target "
            "from the entry price is only approximated."
        ),
        value="decision_reference_price",
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(
            f"{_ENGINE_TESTS}"
            "::test_protection_is_planned_at_the_decision_price_and_kept_after_the_fill",
        ),
    ),
    # ----- costs ---------------------------------------------------------------
    # (new section, after the execution section)
    Capability(
        id="costs.funding_settlement",
        statement=(
            "A futures position settles funding, paying or receiving it, only at the UTC "
            "00:00, 08:00, and 16:00 boundaries, at most once per boundary; a spot position "
            "never settles funding. A boundary inside a bar or at its close is settled at the "
            "start of that bar, after orders fill at that bar's open and before its stop and "
            "target are checked, so a position stopped inside that bar still settles it. An "
            "entry that fills at or after a boundary does not settle that boundary. Each "
            "boundary uses the rate the data feed measured for it; when the feed has none, the "
            "run's funding_fallback_rate in cost_values is used, which is 0.0001 (0.01 percent) "
            "unless the run sets another value. Every settlement is recorded as measured or "
            "fallback, and a settlement that exhausts the position's margin liquidates the "
            "position one millisecond after that boundary."
        ),
        value=("00:00", "08:00", "16:00"),
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(
            f"{_ENGINE_TESTS}"
            "::test_funding_settles_only_at_utc_boundaries_with_measured_or_fallback_rates",
            f"{_ENGINE_TESTS}::test_funding_margin_exhaustion_liquidates_without_negative_cash",
            f"{_COST_TESTS}::test_funding_is_discrete_at_utc_boundaries_and_directional",
            f"{_COST_TESTS}"
            "::test_funding_boundaries_cover_coarse_intervals_without_double_charging",
        ),
    ),
    # (exits section, after exit.trailing_stop)
    Capability(
        id="exit.forced_close_at_last_close",
        statement=(
            "A position still open after the last bar of a run is closed by the Engine with "
            "reason END_OF_DATA. When a later bar follows whose open_time is not a bar's "
            "close_time, a position still open after that bar is processed, its stop, target, "
            "and liquidation checks included, is closed with reason DATA_GAP; a position that "
            "bar's protection already closed keeps that exit. Bars missing "
            "at the very end are not a gap: the run ends at the last bar it has. Both exits use "
            "the close of the last confirmed bar as the reference price and execute one "
            "millisecond after that bar closes; exit slippage and fee apply as for any exit, "
            "and the Engine sets the reason on the fill. The open of the bar after a gap is "
            "never used. A decision on that last bar, or on the bar before a gap, that would "
            "need the next bar to fill an order is recorded as a skip (end_of_data or "
            "next_candle_gap) instead of being filled."
        ),
        value=("END_OF_DATA", "DATA_GAP"),
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(
            f"{_ENGINE_TESTS}::test_end_of_data_and_a_data_gap_close_at_the_last_confirmed_close",
        ),
    ),
```

세 값의 문자열(`decision_reference_price`, `00:00`, `08:00`, `16:00`, `END_OF_DATA`, `DATA_GAP`)은 배포된 정책 mode, 지표 이름, 패턴 이름이
아니다(`test_no_capability_value_records_inventory`가 확인한다). 문장의 `StrategyBase.decide`, `reference_price`, `funding_fallback_rate`,
`cost_values`는 코드 이름이고 재고가 아니다. 보호 가격의 기준을 바꿀지는 issue #93(`[24] 체결 갭에서 거래당 위험이 위험 예산을 넘지 않게
한다(matcher 손절 재계산)`, 열림)의 몫이고, 이 항목은 지금 동작만 적는다. issue 번호는 오래 남는 문장에 넣지 않는다.

`python -m trading_plugins.facts capabilities`는 항목을 `PLATFORM_CAPABILITIES`의 순서대로 내므로 세 항목이 위 자리에 나타나고,
`python -m trading_plugins.facts capabilities costs.funding_settlement`처럼 id로 한 항목을 읽을 수 있다(`facts.py` 100~107행). facts
코드는 바뀌지 않는다.

## 6. 바뀌는 것과 새 시험

### 6.1 파일

| # | 파일 | 바뀌는 것 |
|---|---|---|
| C1 | `services/backtest-service/backtest_service/diagnostics/synthetic_dry_run.py` | 3.3절 전부, 모듈 docstring(시간대 규칙, 봉 수의 뜻, 하루 길이 경로의 일봉), `__all__`에 `UnsupportedSyntheticTimeframe`, `path_base`, `producible_width`, `synthetic_candles`, `synthetic_timeframe`. |
| C2 | `services/backtest-service/backtest_service/author_check.py` | 단계 6의 mode 요약(189~195행)에 `"timeframe": report.timeframe` 한 줄. 모듈 docstring의 단계 6 설명에 "선언 시간대" 한 구절. |
| C3 | `services/core-lib/core_lib/capabilities.py` | 5.2절의 세 항목과 `_COST_TESTS` 상수. |
| C4 | `services/backtest-service/tests/test_synthetic_dry_run.py` | 새 시험 T1~T8, T14. 기존 `test_the_command_line_prints_the_report_as_json`의 키 집합에 `"timeframe"`을 더하고 `report["timeframe"] == "1h"`를 단언한다(C5). |
| C5 | (C4 안의 기존 시험 한 곳) | 모양 단언 변경(D8). |
| C6 | `services/backtest-service/tests/test_author_check_command.py` | `_report`가 `timeframe="1h"`를 넘긴다(D8). 새 시험 T9, T10, T15. |
| C7 | `services/backtest-service/tests/test_engine_and_harness.py` | 파일 끝에 새 시험 T11~T13과 그 fixture. 기존 줄을 지우지 않는다. |
| C8 | `docs/fullspec/author_check_and_scaffold_design.md` | D13. |

`services/backtest-service/tests/test_document_sourced_strategies_engine.py`, Engine, 어댑터, 정책, core-lib의 다른 파일, trading-plugins는
바뀌지 않는다.

### 6.2 시험 fixture 규칙

- **선언만 바꾼 변형 전략**: 배포된 전략 클래스 `base`(예: `VesselReference`)를 상속해 `get_metadata()`가 `base.get_metadata()`의
  `supported_timeframes`만 바꾼 값(T15는 `required_indicators`에 한 항목을 더한 값)을 돌려주게 하고, 변형의 `__name__`과 `__module__`을 `base`의
  것으로 둔다. 시험은 `found = dict(discover_strategies()[0])`, `found[<base의 id>] = 변형`을 만들고
  `monkeypatch.setattr(synthetic_dry_run, "_discovered", lambda: found)`로 넣는다. id를 바꾸지 않는 이유는 전략 생성자가 자기 id를 검사하기
  때문이다(`proto_timeframes.py`와 `review_probe.py`가 이 방식으로 돌았다). 배포된 4h 전략 `bollinger-band-breakout`은 Agent 산출물이라 다시
  쓰일 수 있으므로 단위 시험에서는 이 변형을 쓴다.
- **골든 표 G**(T4)의 설정은 단계 6과 같다: `representative_settings(cls, mode, discover_money_management()[0][mode], None)`의 설정. 표는 시험
  파일 안의 글자 그대로의 목록이고, 각 행은 전략 id, mode, 표 G의 다섯 값이다.
- **입력 해시**(T3, T4)의 직렬화: 봉마다 `[symbol, exchange, timeframe, open_time.isoformat(), close_time.isoformat(), open, high, low, close, volume, quote_volume, trade_count]`를
  모은 목록을 `json.dumps`(기본 옵션)로 바꾼 UTF-8 바이트의 SHA-256. `golden_before.py`, `t4_boundary_probe.py`와 같은 직렬화다.
- **Engine 경계 기록**(T4, T14): `synthetic_dry_run.Engine`을 `Engine`의 하위 클래스로 바꿔 끼운다. 하위 클래스는 생성자의 첫 인자(feed)를 들고
  `run(config)`에서 `(config, feed)`를 목록에 더한 뒤 원래 `run`을 부른다. feed를 감싸 `candles` 요청의 `tf`를 세는 일은 T14만 한다.
  `BacktestClock.from_candles`는 받은 봉의 해시를 목록에 더하고 원래 함수를 부르는 함수로 바꿔 끼운다. 모두 `monkeypatch`로 넣고 되돌린다.
- **임시 디렉터리 기록**(T2): `tempfile.TemporaryDirectory`의 하위 클래스가 만든 디렉터리의 `name`을 목록에 더한다.
  `monkeypatch.setattr(synthetic_dry_run.tempfile, "TemporaryDirectory", 기록 클래스)`로 넣는다. `TMPDIR`만 바꾸지 않는다(V31).

### 6.3 새 시험과 바뀌는 시험

| # | 파일과 이름 | 단언 |
|---|---|---|
| T1 | `test_synthetic_dry_run.py::test_the_synthetic_timeframe_prefers_1h_then_the_shortest_producible` | `synthetic_timeframe`: `["1h"]`, `["1h","4h"]`, `["4h","1h"]`, `["15m","1h"]`은 `"1h"`; `["4h"]`은 `"4h"`; `["4h","15m"]`과 `["15m","4h"]`은 `"15m"`; `["1d","4h"]`은 `"4h"`; `["1d"]`은 `"1d"`; `["2h","120m"]`은 `"2h"`, `["120m","2h"]`은 `"120m"`; `["1d","24h"]`은 `"1d"`, `["24h","1d"]`은 `"24h"`; `["60m"]`은 `"60m"`; `["1m"]`은 `"1m"`. **섞인 선언**: `["1000000000d","4h"]`은 `"4h"`, `["7h","4h"]`은 `"4h"`, `["1w","2d","15m"]`은 `"15m"`, `["4h","99999999999999999999m"]`은 `"4h"`. `producible_width`: `"7h"`, `"5h"`, `"2d"`, `"1w"`, `"90s"`, `""`, `"1000000000d"`, `"99999999999999999999m"`은 `None`, `"1d"`, `"24h"`, `"1440m"`은 하루, `"12h"`은 12시간. `path_base`: `"1h"`과 `"15m"`은 `BASE`, `"4h"`, `"12h"`, `"1d"`, `"24h"`은 2026-01-01 00:00 UTC. |
| T2 | `test_synthetic_dry_run.py::test_an_unproducible_declaration_is_refused_before_any_run` | `synthetic_timeframe(["2d"])`, `(["7h"])`, `(["1w"])`, `(["1000000000d"])`, `([])`이 `UnsupportedSyntheticTimeframe`이고 메시지에 선언 목록의 `repr`이 있으며 `isinstance(error, ValueError)`. 변형(`vessel-reference`를 `["2d"]`로)에서 `dry_run("vessel-reference", "manual")`이 같은 예외를 낸다. 6.2절의 임시 디렉터리 기록으로 디렉터리가 정확히 하나 만들어졌고 예외 뒤에 그 경로가 없음을 본다. Engine 생성자를 세는 `monkeypatch`로 Engine이 한 번도 만들어지지 않았음을 본다. `main(["vessel-reference", "manual"])`이 1이고 출력 JSON의 `error`가 `"UnsupportedSyntheticTimeframe: the synthetic dry run cannot produce any declared timeframe ['2d']"`로 시작한다. |
| T3 | `test_synthetic_dry_run.py::test_the_1h_inputs_are_the_pre_change_inputs` | 6.2절 직렬화로 `synthetic_hourly_candles()` 560봉 `76097e983db1623e629ad5f3be6b6345a3979ee3180634005c39f89d2e210c82`, `minute_candles(그것)` 33,600개 `f8e1597c8614719380ea5bae1d91afe144eeebe05395c487b90e38fee45792c8`, `synthetic_daily_candles()` 70봉 `01e25f7745b116027cc0dc6af80c2abbd34b8615099751389a416b0b99f738c7`(HEAD `86fe3c4`에서 잡은 값). `synthetic_candles("1h") == synthetic_hourly_candles()`. `SyntheticFeed(경로).candles(SYMBOL, "1d", 경로 끝)`이 `synthetic_daily_candles()`와 같다. 이 시험은 도우미 함수의 값을 고정하고, 실제 두 실행의 입력은 T4가 고정한다. |
| T4 | `test_synthetic_dry_run.py::test_the_baseline_1h_strategies_keep_their_pre_change_dry_run_results`(표 G의 12쌍으로 매개변수화) | 시작에서 그 전략이 discovery에 있고 `"1h"`를 선언함을 단언한다(아니면 "기준 전략이 바뀌었으니 표를 이유와 함께 고쳐라"는 메시지로 실패). 6.2절의 Engine 경계 기록을 넣고 **실제 `dry_run(id, mode, settings)`** 을 한 번 부른다. 보고의 `evidence_hash`, `trade_count`, `exit_reasons`, `warmup_candles`, `integrity_status`가 표 G와 같고, `hashes_match`가 참이며, `timeframe`이 `"1h"`. Engine 경계에서 두 실행 각각이 돌려준 `RunResult.evidence_hash`가 모두 표 G의 값과 같다(코드 리뷰 NB1). Engine 실행이 정확히 둘이고 `run_name`이 차례로 `"acceptance-<id>"`, `"again-<id>"`. 두 실행 각각에서 `config`가 HEAD `run_config`의 사전(시험 파일 안에 글자 그대로 둔다: `symbol`, `exchange`, `timeframe` `"1h"`, `market_type` `"futures"`, `data_source`, `start` `BASE`, `end` `BASE + 240시간`, `initial_capital` 10000, `risk_per_trade` 0.01, `money_management` = `{"mode": mode, **settings}`, `cost_values` 네 값, `profile_ref`, `seed` 7, `params` `{}`)을 그 `run_name`으로 `RunConfig.model_validate`한 값과 `==`. 두 실행 각각에서 feed의 `candles(SYMBOL, "1h", 먼 미래)`, `candles(SYMBOL, "1m", 먼 미래)`, `candles(SYMBOL, "1d", 먼 미래)`, `source_candles(SYMBOL, 먼 과거, 먼 미래)`의 해시가 T3의 경로, 1분봉, 일봉, 1분봉 해시와 같고, 시계에 준 봉의 해시가 경로 해시와 같다. 표는 `{"1.12.0": [...]}`이고 `EVIDENCE_SCHEMA_VERSION`으로 고른다. 없으면 "새 키를 더하라"는 메시지로 실패한다. **다른 전략이 1h를 선언했는지는 보지 않는다**(D12). |
| T5 | `test_synthetic_dry_run.py::test_a_4h_only_strategy_runs_on_the_utc_4h_grid_over_the_same_prices` | 변형(`vessel-reference`를 `["4h"]`로)에서 `dry_run("vessel-reference", "manual")`이 `timeframe == "4h"`, `integrity_status == "passed"`, `hashes_match`. `synthetic_candles("4h")`: 560봉, 모든 `open_time`의 epoch 초가 14,400의 배수, 첫 시작 2025-11-08 16:00 UTC, 평가 시작 봉 2026-01-01 00:00, 마지막 `close_time` 2026-02-10 00:00, 종가 열이 `synthetic_hourly_candles()`의 종가 열과 같음, `minute_candles`가 134,400개. `run_config`의 `end − start == timedelta(hours=960)`. |
| T6 | `test_synthetic_dry_run.py::test_the_daily_series_reaches_the_end_of_a_longer_window` | 4h 경로의 `SyntheticFeed`에서 `candles(SYMBOL, "1d", 끝)`이 100봉이고 마지막 `close_time`이 경로 끝(2026-02-10 00:00)이며 앞 70봉이 `synthetic_daily_candles()`와 같다. 변형(`vessel-reference`를 `["4h"]`로)의 `run_strategy(..., {"mode": "turtle"}, ...)` 한 번이 `integrity_status == "passed"`이고, Evidence의 진입 SIGNAL(`stop_loss`가 있는 행)마다 `metadata_json`의 `money_management.volatility_timestamp`가 그 `decision_ts`의 UTC 날 00:00과 같으며, 그 가운데 적어도 하나는 2026-01-11 00:00보다 늦다(관찰 V32: 여섯 건). 낡은 일봉이면 2026-01-12 이후 판단의 시각이 2026-01-11 00:00에 머물러 실패한다. |
| T7 | `test_synthetic_dry_run.py::test_a_path_one_day_wide_is_its_own_daily_series` | feed: `SyntheticFeed(synthetic_candles("1d"))`의 `candles(SYMBOL, "1d", 끝)`이 경로와 같다. `"24h"`와 `"1440m"` 경로 각각에서 `candles(SYMBOL, "1d", 끝)`이 `[replace(c, timeframe="1d") for c in 경로]`이고 `candles(SYMBOL, <그 표기>, 끝)`이 경로다. 세 표기 모두 `daily=synthetic_daily_candles()`를 주면 `ValueError("a path one day wide is its own daily series")`. Engine: 변형(`vessel-reference`를 `["1d"]`로)의 `run_strategy(..., {"mode": "turtle"}, ...)` **한 번**(관찰 약 15초)이 `passed`이고 `BACKTEST_RUN_LOCAL.timeframe`이 `"1d"`이며, 진입 SIGNAL이 적어도 하나 있고(관찰 V28: 13건) 각 `money_management.volatility`가 `turtle_n_series(synthetic_candles("1d"), period=20)`의 그 `volatility_timestamp` 값과 같다. |
| T8 | `test_synthetic_dry_run.py::test_the_feed_serves_its_path_minutes_and_daily_only` | 4h 경로의 feed: `"4h"`는 경로, `"1m"`은 1분봉, `"1d"`는 일봉, `"1h"`는 `LookupError("the synthetic feed serves 4h, 1m, and 1d only")`, 다른 심볼은 `LookupError`. **안쪽 시각에서 자르기**: `cut = 경로[400].close_time`(2026-01-14 12:00)에 대해 `candles(SYMBOL, "4h", cut)`과 `candles(SYMBOL, "4h", cut + 1분)`이 모두 `경로[:401]`, `candles(SYMBOL, "1m", cut)`이 96,240개이고 마지막 `close_time`이 `cut`, `candles(SYMBOL, "1d", cut)`이 73봉이고 마지막 `close_time`이 2026-01-14 00:00. 1h 경로의 feed: `"4h"`가 `LookupError("the synthetic feed serves 1h, 1m, and 1d only")`(지금 문장 그대로). **주어진 일봉(F3-d)**: `SyntheticFeed(1h 경로, daily=synthetic_daily_candles()[:5])`의 `candles(SYMBOL, "1d", 경로 끝)`이 그 다섯 봉이다. `"1m"` 경로의 feed: `"1m"` 요청이 `minute_candles(경로)`이고 경로와는 다르다(첫 분기, `quote_volume`이 `None`). 빈 목록과 시간대가 섞인 목록은 `ValueError`. |
| T9 | `test_author_check_command.py::test_stage_6_reports_an_unproducible_timeframe_as_failed` | T2의 변형으로 `stage_dry_run("vessel-reference", 변형)`(실제 `dry_run`)이 `status == "failed"`, 발견이 mode 검사를 지난 mode(`manual`, `turtle`)마다 하나씩 모두 `dry-run-error`, 메시지가 `UnsupportedSyntheticTimeframe: `으로 시작, `data["modes"]`가 비어 있다. |
| T10 | `test_author_check_command.py::test_stage_6_reports_the_timeframe_that_ran` | 스크립트 `dry_run_function`이 `timeframe="4h"` 보고를 돌려주면 `data["modes"][mode]["timeframe"] == "4h"`. 기존 `test_stage_6_runs_the_engine_for_every_declared_mode_of_vessel_reference`의 실제 실행에서는 `"1h"`임을 이 시험에서 따로 단언하지 않는다(T4가 본다). |
| T11 | `test_engine_and_harness.py::test_protection_is_planned_at_the_decision_price_and_kept_after_the_fill`(세 경우로 매개변수화) | 공통 fixture: `TR = (100.0, 102.5, 97.5, 100.0)`, preload `TR` 20봉, `_ManagedLiquidationStrategy`를 이어받아 지원 정책만 바꾸고 판단의 `reference_price`를 102.0으로 바꾼 전략(판단 봉 종가 100, 다음 봉 시가 104와 모두 다름, 코드 리뷰 B2), 비용 0. (가) `signal-exit-atr`(`atr_period` 14, `atr_stop_multiple` 2.0), (나) `manual`(`atr_stop_multiple` 2.0, `reward_risk` 10.0): 행 `[TR, (104.0, 105.0, 103.0, 104.0), (104.0, 104.5, 93.0, 93.5), (93.5, 94.0, 91.0, 91.5)]`. 단언: DECISION의 진입 `stop_price` 92.0과 `take_profit_price`, SIGNAL의 `price` 102.0과 `stop_loss` 92.0, `take_profit`이 (가) `None`, (나) 202.0, 진입 EXECUTION의 `reference_price` 104, `execution_ts` `_BASE + 1h + 1밀리초`, 수량 10(위험 예산 100 ÷ 판단 가격에서 손절까지의 거리 10), 저가 93 봉(`_BASE + 2h`)에 청산 없음(체결가 기준이면 94라 닫힘), `_BASE + 3h` 봉에서 `STOP_LOSS` 기준가 92(종가 기준이면 90이라 닫히지 않음), TRADE 하나의 `gross_pnl` −120(위험 예산 100을 넘음). (다) `manual`(`atr_stop_multiple` 2.0, `reward_risk` 2.0): 행 `[TR, (104.0, 105.0, 103.0, 104.0), (104.0, 122.5, 103.5, 122.0), (122.0, 122.5, 121.5, 122.0)]`. 단언: SIGNAL `take_profit` 122.0, 진입 기준가 104와 수량 10, `_BASE + 2h` 봉에서 `TAKE_PROFIT` 기준가 122.0(`execution_ts` `_BASE + 3h`), TRADE 하나의 청산 사유 `TAKE_PROFIT`. 종가 기준이면 목표가 120이라 기준가가 다르고, 체결가 기준이면 124라 닫히지 않는다. 세 경우 모두 무결성 여섯 검사 통과. 끝에 `capability("money_management.protection_anchored_at_decision_price").value == "decision_reference_price"`. |
| T12 | `test_engine_and_harness.py::test_funding_settles_only_at_utc_boundaries_with_measured_or_fallback_rates` | 비용 `cost_values`는 `_config()`의 것에서 `funding_fallback_rate`만 뺀다. feed는 `_Feed`를 이어받아 16:00에만 `Decimal("0.0003")`, 다른 경계는 `LookupError`. (가) `_liquidation_probe({6: (80.0, None, 1)})`, 평평한 봉 24개, `end = _BASE + 24h`: FUNDING_SETTLEMENT가 정확히 `[(2026-01-01 16:00, 0.0003, "measured"), (2026-01-02 00:00, 0.0001, "fallback")]`(08:00 없음), 청산 `END_OF_DATA`. (나) `_liquidation_probe({0: (80.0, None, 1)})`, 평평한 봉 여섯 뒤 `(100.0, 100.5, 79.0, 79.5)`와 평평한 봉 둘, `end = _BASE + 9h`: 정산이 `[(2026-01-01 08:00, 0.0001, "fallback")]`이고 청산 `STOP_LOSS`. (다) (가)를 spot으로(`_liquidation_probe(..., market_type=MarketType.SPOT)`, 설정 `market_type="spot"`, `test_entry_check_is_absent_for_a_spot_entry`와 같은 방식): FUNDING_SETTLEMENT 0행, 청산 `END_OF_DATA`. (라) (가)에 `funding_fallback_rate` `Decimal("0.0002")`를 준 run: `[(16:00, 0.0003, "measured"), (2026-01-02 00:00, 0.0002, "fallback")]`. 네 run 모두 모든 `settled_at`의 UTC 시가 0, 8, 16이고 분, 초가 0, `passed`(관찰 V19). `BacktestCostModel().funding_rate(<UTC 시각>) == Decimal("0.0001")`. 끝에 `capability("costs.funding_settlement").value == ("00:00", "08:00", "16:00")`. |
| T13 | `test_engine_and_harness.py::test_end_of_data_and_a_data_gap_close_at_the_last_confirmed_close` | V21의 fixture에 비용 `futures_taker_fee_rate` `Decimal("0.0004")`와 `exit_slippage_rate` `Decimal("0.0001")`을 더한다(진입 slippage는 `_config()`의 0). 행 `(100.0, 100.5, 99.5, 100.0)`, `(101.0, 101.5, 100.5, 101.25)`, `(102.0, 103.0, 101.5, 102.75)`, `(103.0, 104.0, 102.5, 103.5)`, preload `_FLAT_ROW`, 신호 `_liquidation_probe({0: (80.0, None, 1)})`. 진입: 기준가 101.0, 수량 5. (가) 자료 끝: `END_OF_DATA` EXECUTION의 `decision_id`가 NULL, `reference_price` 103.5, `execution_ts` = 마지막 봉 마감(`_BASE + 4h`) + 1밀리초, `price` 103.48965, `fee` 0.2069793, `slippage` 0.05175. (나) 빈 봉(`_BASE + 2h` 봉을 뺌): `DATA_GAP` EXECUTION의 `reference_price` 101.25, `execution_ts` = `_BASE + 2h` + 1밀리초, 그 DECISION `decision_ts` = `_BASE + 2h`, `price` 101.239875, `fee` 0.20247975, `slippage` 0.050625(관찰 V21). (다) 같은 빈 봉 fixture에서 `_BASE + 1h` 봉에도 청산 신호(`(None, None, 1)`)를 내면 그 DECISION이 `skip`, `skip_reason` `next_candle_gap`이고 청산은 여전히 `DATA_GAP` 하나. (라) 자료 끝 fixture에서 마지막 봉(`_BASE + 3h`)에 청산 신호를 내면 `skip_reason` `end_of_data`이고 청산은 `END_OF_DATA`. (마) 끝쪽 봉 빠짐: 자료 끝 fixture에서 마지막 봉을 빼고 `end`를 그대로 두면 `DATA_GAP`이 없고 `END_OF_DATA`가 `_BASE + 3h` + 1밀리초에 기준가 102.75, 체결가 102.739725로 체결된다(관찰 V21). (바) 빈 봉 앞 봉의 손절: 행 다섯(`_FORCED_CLOSE_ROWS`의 앞 둘, `(102.0, 103.0, 79.0, 79.5)`, 넷째 행 두 번), `_BASE + 3h` 봉을 빼고 `end` `_BASE + 5h`: 청산이 `STOP_LOSS` 하나이고 `DATA_GAP`이 없다(코드 리뷰 B3). 모두 `passed`. 끝에 `capability("exit.forced_close_at_last_close").value == ("END_OF_DATA", "DATA_GAP")`. |
| T14 | `test_synthetic_dry_run.py::test_a_1m_only_strategy_runs_on_its_minute_path` | 변형(`vessel-reference`를 `["1m"]`로)에서 6.2절의 Engine 경계 기록과 feed 요청 세기를 넣고 `dry_run("vessel-reference", "manual")`: `timeframe == "1m"`, `integrity_status == "passed"`, `hashes_match`(관찰 V29: 거래 26). 실행마다 feed의 `candles` 요청은 `tf == "1m"` 한 번뿐이다(실행 계열 읽기; Engine이 1분봉 원천을 다시 읽지 않음). `config.start == BASE`, `config.end == BASE + 240분`. |
| T15 | `test_author_check_command.py::test_stage_6_reports_a_series_the_synthetic_feed_cannot_serve` | 변형(`vessel-reference`, 선언 `["1h"]`, `required_indicators`에 `{"name": "EMA", "params": {"period": 9}, "timeframe": "4h"}`를 더함)으로 `dry_run("vessel-reference", "manual")`이 `LookupError("the synthetic feed serves 1h, 1m, and 1d only")`를 내고, `stage_dry_run("vessel-reference", 변형)`이 `failed`, 발견이 `manual`, `turtle` 각각 `dry-run-error`이며 `detail`이 `"LookupError: the synthetic feed serves 1h, 1m, and 1d only"`(관찰 V29). |

표 G(HEAD `86fe3c4`, `EVIDENCE_SCHEMA_VERSION` "1.12.0", `golden_before.json`). 모든 쌍이 `integrity_status` `passed`, `hashes_match` 참,
`timeframe` `1h`(새 필드). 마지막 열은 관찰 시간이며 시험이 단언하지 않는다.

| 전략 / mode | `evidence_hash` | 거래 | `exit_reasons` | warm-up | 두 번 실행(초) |
|---|---|---|---|---|---|
| `bollinger-band-bounce` / `manual` | `1df12ce8ef549dc6d75e2a743064ec6f677ed8476c0e831739e1ae7f03502ca8` | 10 | `{"STOP_LOSS": 5, "TAKE_PROFIT": 5}` | 20 | 1.74 |
| `bollinger-rsi-reversion` / `manual` | `7787bc139bf354eb578555301951122836f0ab396f8156fd3d850072e8bc27a3` | 5 | `{"SIGNAL_EXIT": 5}` | 20 | 1.97 |
| `bollinger-rsi-reversion` / `signal-exit-atr` | `0c791bcb2d596587800305f434d6781f783fe811d87e6f7d570405e86450d237` | 5 | `{"SIGNAL_EXIT": 5}` | 20 | 1.90 |
| `bollinger-rsi-reversion` / `turtle` | `819a487e2d39dcb49077bf177f971f4c33e72ec80f3176ad6f0cc43158708aa1` | 5 | `{"SIGNAL_EXIT": 5}` | 20 | 1.86 |
| `donchian-breakout-atr` / `manual` | `2e7aaa64b7915b4fc9939c0731cc8e216b0d4da1c4259d14e9b4028a418cacb7` | 14 | `{"STOP_LOSS": 9, "TAKE_PROFIT": 5}` | 21 | 1.65 |
| `macd-ema200-zero-line` / `manual` | `1163e0b4586770ce660bc7488d41f6718f18636ce0dbab1a848071f89e8cf4b5` | 2 | `{"STOP_LOSS": 2}` | 200 | 2.06 |
| `supertrend-ema200-flip` / `manual` | `2e16a366fdec0f0b0d61410a88007b9b150b020b25dc15bfb9a2cb24f023a003` | 14 | `{"END_OF_DATA": 1, "SIGNAL_EXIT": 4, "STOP_LOSS": 5, "TAKE_PROFIT": 4}` | 200 | 2.17 |
| `supertrend-ema200-flip` / `signal-exit-atr` | `e9149f3fb578070c6586d75fd8e0be14ebd5707f3da78926ca237319e0a9c4a7` | 9 | `{"END_OF_DATA": 1, "SIGNAL_EXIT": 5, "STOP_LOSS": 3}` | 200 | 2.07 |
| `supertrend-ema200-flip` / `turtle` | `96d893f05aec570655ccced0aa12e55d5d3dd2149d55d1abaa3bd8bf4c765274` | 8 | `{"END_OF_DATA": 1, "SIGNAL_EXIT": 7}` | 200 | 1.88 |
| `three-bar-reversion` / `manual` | `6a7edd922136675cd63b647bdef24a6543ef63bacc9eab01dd378894e469242f` | 13 | `{"END_OF_DATA": 1, "STOP_LOSS": 9, "TAKE_PROFIT": 3}` | 14 | 1.61 |
| `vessel-reference` / `manual` | `fc1b22274ba5df84601b9cc2a820821c17159dccdb777ea93d76fd589bdad0ac` | 26 | `{"END_OF_DATA": 1, "SIGNAL_EXIT": 8, "STOP_LOSS": 9, "TAKE_PROFIT": 8}` | 21 | 2.35 |
| `vessel-reference` / `turtle` | `ebf33a7629282834a575bd5e548c40a80b763272288ac033621707905052bd92` | 11 | `{"END_OF_DATA": 1, "SIGNAL_EXIT": 10}` | 21 | 1.70 |

**표 G의 `EVIDENCE_SCHEMA_VERSION` "1.13.0" 행**(#104가 판을 올린 뒤 더했다. "1.12.0" 값은 그대로 둔다). 값은 이 #69 변경이 없는 main
`54f86cf`의 `services`를 저장소 밖 임시 폴더에 `git archive`로 풀고 `PYTHONPATH`로 그 코드를 올려 `golden_before.py`로 얻었다. 같은 임시 코드에서
`EVIDENCE_SCHEMA_VERSION`만 "1.12.0"으로 바꿔 다시 돌리면 12쌍의 해시가 위 "1.12.0" 값과 모두 같았다. 따라서 해시가 바뀐 원인은 판
문자열뿐이다. 거래 수, 청산 사유, warm-up, 무결성, 두 해시 일치는 12쌍 모두 두 판에서 같다.

| 전략 / mode | `evidence_hash` ("1.13.0") |
|---|---|
| `bollinger-band-bounce` / `manual` | `b395e265ffbdde33e8a17ca185176945aa682d12093f59cc6edeb4e5adfe950c` |
| `bollinger-rsi-reversion` / `manual` | `4a734e2fd9ce58dfc0cadc147a30b85830fc3135ca5a7b43808189d24c4bfcfa` |
| `bollinger-rsi-reversion` / `signal-exit-atr` | `0224715895ff90a36567d090bd2bf7a29d1e6eb5ae79710826bb4f848a5f183f` |
| `bollinger-rsi-reversion` / `turtle` | `668eadfc3320e04b45638d668c88374ec11b7964c8290d0e2dc0c2f9685bc12a` |
| `donchian-breakout-atr` / `manual` | `4efaae1c36cb0ad10fba41406c6393e4bdca9d223c3c342f1c8b7d7046c30a25` |
| `macd-ema200-zero-line` / `manual` | `6e3cb2357de5540191a47e046cb1f58fa331c79ad48cb0cd8c2e78a6ecfd28f0` |
| `supertrend-ema200-flip` / `manual` | `8ed4a6e53369c34f8acdaea723368c121069b19456c09237899c8fd1ac0defe0` |
| `supertrend-ema200-flip` / `signal-exit-atr` | `80ce3a1aaa94117414db3207a50a552e7f00d8c8321ce996614786d5e5eaa9d3` |
| `supertrend-ema200-flip` / `turtle` | `fb616f4aa4c658c8031dd596246d294f2f326dc4419b71222dd3878434116db8` |
| `three-bar-reversion` / `manual` | `cb71262bbfbb2caf84bf6ab11cbdec13c45afc1f6acae1c15665e8b94a616f5e` |
| `vessel-reference` / `manual` | `9038a1a753ea3e297673e0b5968eb7cd6e4d5bcea3a9e02274028968bc8e214f` |
| `vessel-reference` / `turtle` | `1aab893524bb0e6e78bd4d68ee7499c4591a78480de6215d57a208a89c06e5a9` |

**1h 보존을 보이는 기존 시험**: `test_synthetic_dry_run.py`의 `test_two_runs_of_vessel_reference_hash_the_same_and_the_evidence_is_removed`,
`test_the_synthetic_path_is_the_one_the_acceptance_tests_were_written_on`(320, 240, seed, 560봉, 마지막 `close_time`), `test_settings_cannot_select_another_mode_than_the_one_reported`,
`test_an_unknown_strategy_or_mode_is_a_reported_error_not_a_crash`, `test_the_rows_come_from_discovery_and_cover_every_deployed_strategy`,
`test_no_operational_module_imports_the_diagnostics_package`; `test_document_sourced_strategies_engine.py`의 두 시험(네 전략의 warm-up, 선언 키,
청산 사유 종류, 같은 설정 두 run의 해시, 전략끼리 거래 수가 다름); `test_author_check_command.py`의
`test_stage_6_runs_the_engine_for_every_declared_mode_of_vessel_reference`, `test_stage_6_maps_each_dry_run_outcome_to_its_rule`,
`test_stage_6_passes_mode_settings_through_to_the_dry_run`. 이 시험들은 값이 아니라 성질을 보므로 1h 결과가 조금 바뀌어도 통과할 수 있고,
두 실행 가운데 하나에만 생긴 변화(예: 둘째 실행의 seed)는 해시 일치로만 드러난다. 값 단위의 보장은 T3과, 두 실행을 Engine 경계에서 보는
T4가 한다.

## 7. 하지 않는 것

| # | 하지 않는 것 | 이유 |
|---|---|---|
| N1 | Engine, 체결, 자금관리 정책, 비용 모형, Evidence 코드를 바꾸지 않는다. 보호 가격의 기준, funding 정산 시점, 강제 청산 가격을 바꾸지 않는다. | 사용자 결정 3(이번 회차는 기록만, 기준 변경은 issue #93). |
| N2 | 경로 시간대, 1m, 1d가 아닌 시간대의 series(예: 1h 전략의 4h series)를 인공 feed가 내게 하지 않는다. 그런 series는 지금처럼 `LookupError`이고 단계 6은 `dry-run-error`로 실패한다(T15). 1m과 1d series는 지금처럼 나온다(1d는 하루 길이 경로에서 경로 자체). | 지금도 같은 동작이고, 1분봉에서 다시 묶는 일은 별도 설계가 필요하다. 문서 08의 전략은 4h 한 시간대만 쓴다. |
| N3 | 하루보다 긴 시간대나 하루를 나누지 않는 시간대를 지원하지 않는다(D2, D7). | 실행 시간과 일봉 정합성. 거부는 명시적이다. |
| N4 | 단계 6의 발견 규칙 이름을 늘리지 않는다(D7). | 기존 `dry-run-error`와 예외 타입 이름으로 구별된다. |
| N5 | author-strategy skill과 작성 규범을 고치지 않는다. | skill은 능력 목록을 `.venv/bin/python -m trading_plugins.facts capabilities`로 읽고 문장까지 읽은 뒤 해당하는 id를 인용하라고 하며, 다섯 id는 예시다(`SKILL.md` 15~28행, 66~75행). 차이 기록표에서 능력 id를 인용하는 방식은 작성 규범 6.6절이 정한다(`strategy-authoring-contract.md` 1807~1818행). 어느 쪽도 항목 수나 닫힌 id 목록을 고정하지 않고, facts 명령은 원천의 새 항목을 그대로 내므로(`facts.py` 100~107행) 새 id는 문서를 고치지 않아도 Agent에게 보인다(V23). 회차 중 절차 문서를 바꾸면 이 회차가 시험하는 절차가 바뀐다. |
| N6 | 1d나 하루 길이 표기 경로의 **두 번 실행**(`dry_run`)을 단위 시험에서 돌리지 않는다. 1d Engine 경로는 T7이 한 번 실행으로 보고, `"24h"`와 `"1440m"`은 feed 수준으로 본다. | 한 쌍 30초, 한 번 15초(V11, V28). 하루 길이 표기들의 차이는 feed가 내는 일봉뿐이고 Engine 쪽 키 규칙은 V13의 코드와 관찰 V28이 확인했다. |
| N7 | Agent 산출물(`bollinger_band_breakout.py`, 그 시험, 등록 SQL, 문서 08의 6, 7절)을 고치지 않는다. | OBJECTIVE의 규칙. 차이 기록표의 "능력 목록에 항목 없음"을 새 id로 바꾸는 일은 Agent 재실행의 몫이다. |
| N8 | 봉 시작 경계의 정산 순서(대기 주문 체결 전)를 능력 문장에 적거나 호출 순서 시험으로 고정하지 않는다. | 연속된 봉에서 그 호출은 언제나 효과가 없어 run의 결과로 관찰할 수 없다(V18). 관찰할 수 없는 순서를 계약으로 적으면 아무 시험도 그 문장을 지키지 못한다. |

## 8. 시험 계획

### 8.1 경로와 분기별 시험

| 경로나 분기 | 시험 | 기대 |
|---|---|---|
| S1, 기준 일곱 전략, 두 실행 | T3, T4, 6.3절 끝의 기존 시험 | 입력 해시, Engine 경계의 설정과 feed 계열과 시계 봉, 표 G가 같고 `timeframe` `1h` |
| S1, 4h만 선언한 전략 | T5, T6 | `timeframe` `4h`, `passed`, 해시 일치, 격자 정렬 |
| S1, 1m만 선언한 전략 | T14 | `timeframe` `1m`, `passed`, 해시 일치 |
| S1, 단계 6 요약의 `timeframe` | T10, C6의 `_report` | 요약에 보고의 값이 실림 |
| S1, 명령줄 JSON | C5(바뀐 기존 시험) | 키 열 개, `timeframe` `1h` |
| S1, 둘째 실행의 `run_name` | T4 | `again-<id>` |
| S2, `main` | T2 | exit 1, `UnsupportedSyntheticTimeframe: ...` |
| S2, 단계 6 | T9 | `failed`, mode마다 `dry-run-error` |
| S2, Engine을 만들지 않음, 임시 디렉터리 정리 | T2 | Engine 생성 0회, 실제로 만든 디렉터리가 없음 |
| S3, 하루 길이가 아닌 경로의 일봉 생성 | T3(1h), T6(4h) | 경로 끝까지 |
| S3, 하루 길이 경로의 일봉 | T7(`1d`, `24h`, `1440m` feed; `1d` Engine) | 표시만 `1d`인 경로, N이 경로의 N |
| S3, 경로 시간대 요청 | T5, T14(실행), T8 | 경로, 1m 경로에서는 1분봉 |
| S3, Turtle의 일봉(경로가 `1d` 표기 아님) | T6 | 늘린 일봉, N 시각이 판단 날 00:00 |
| S3, 경로가 `1d` 표기 | T7 | 한 키, N이 경로의 N |
| S3, 1m 원천: 1m 경로 | T14 | `candles("1m")` 한 번 |
| S3, 1m 원천: 그 밖 | T4(1분봉 해시), T5 | 1분봉 |
| S3, `source_candles` | T4 | 1분봉 해시 |
| S3, 다른 시간대 요청 | T8(feed), T15(Engine과 단계 6) | `LookupError`, 문장, `dry-run-error` |
| S4, 손절 | T11 (가), (나) | 손절가 90, 기준가 104, 체결 시각 + 1밀리초, 수량 10, 92에서 안 닫힘, 90에서 `STOP_LOSS` |
| S4, 목표 | T11 (나)(200.0 기록), (다)(120에서 `TAKE_PROFIT`) | 목표가가 판단 가격 기준 |
| S4, 수량 줄이기, 진입 거부 | 기존 `test_entry_check_refuses_a_managed_plan_at_the_fill_price_not_the_reference`와 matcher 시험 | 이 변경이 기록만 하는 기존 동작 |
| S5, 미리 읽기: 측정값 | T12 (가)(16:00) | `measured` 0.0003 |
| S5, 미리 읽기: fallback 기본값 | T12 (가)(00:00), (나) | `fallback` 0.0001 |
| S5, 미리 읽기: fallback 다른 값 | T12 (라) | `fallback` 0.0002 |
| S5, spot | T12 (다) | 정산 없음 |
| S5, 봉 안 경계가 손절 감시 전 | T12 (나) | 08:00 정산 뒤 `STOP_LOSS` |
| S5, 진입 뒤 경계 | T12 (가) | 08:00 없음 |
| S5, 마진 소진 청산 | 기존 `test_funding_margin_exhaustion_liquidates_without_negative_cash`, core `test_funding_exhaustion_liquidation_fill_is_deterministic` | `LIQUIDATION` |
| S5, 거래 끝의 Evidence 기록 | T12의 모든 run(정산 행은 거래가 끝난 뒤에만 Evidence에 있음) | 행이 있음 |
| S5, 봉 시작 경계 호출 | 시험 없음(N8) | 연속된 봉에서 효과 없음 |
| S5, 미리 읽지 않은 경계 | 시험 없음 | `Engine.run`에서 닿지 않음(V18) |
| S6, 빈 봉 | T13 (나), 기존 `test_open_position_is_closed_before_unobservable_gap_boundaries` | `DATA_GAP` 기준가 101.25, 체결가 101.239875, 수수료 0.20247975, `_BASE + 2h` + 1밀리초 |
| S6, 자료 끝 | T13 (가) | `END_OF_DATA` 기준가 103.5, 체결가 103.48965, 수수료 0.2069793, DECISION 없음 |
| S6, 끝쪽 봉 빠짐 | T13 (마) | `DATA_GAP` 없음, `END_OF_DATA` 기준가 102.75 |
| S6, 건너뜀 | T13 (다), (라) | `next_candle_gap`, `end_of_data` |
| S6, 다른 건너뜀과 HOLD, None | 기존 `test_hold_leaves_its_reason_in_evidence_and_none_leaves_nothing` 등 | 각자의 기록 |
| F1-a | T1(`["1h"]`, `["4h","1h"]`, `["15m","1h"]`), T3, T4 | `1h` |
| F1-b | T1(`["4h"]`, `["4h","15m"]`, `["15m","4h"]`, `["1d","4h"]`, `["2h","120m"]`, `["120m","2h"]`, `["1d","24h"]`, `["24h","1d"]`) | 가장 짧은 것, 같으면 앞의 것 |
| F1-c | T2(`["2d"]`, `["7h"]`, `["1w"]`, `["1000000000d"]`, `[]`) | 예외 |
| F1-d | T1(`["1000000000d","4h"]`, `["7h","4h"]`, `["1w","2d","15m"]`, `["4h","99999999999999999999m"]`) | 만들 수 없는 원소를 건너뛰고 고름 |
| F2-a | T1(`"1w"`, `"90s"`, `""`) | `None` |
| F2-b | T1(`"7h"`, `"5h"`, `"2d"`) | `None` |
| F2-c | T1(`"1d"`, `"24h"`, `"1440m"`, `"12h"`), T5 | 길이 |
| F2-d | T1(`"1000000000d"`, `"99999999999999999999m"`) | `None` |
| F3-a | T8 | `ValueError` |
| F3-b | T7(세 표기) | `ValueError` |
| F3-c | T7 | 일봉 = 표시만 `1d`인 경로 |
| F3-d | T8(`daily=synthetic_daily_candles()[:5]`) | 주어진 계열 |
| F3-e | T3(1h 기본값과 같음), T6(4h에서 늘어남) | 경로 끝까지 |
| F4-a | 기존 `SyntheticFeed`의 동작, T8 | `LookupError` |
| F4-b | T8(4h 경로와 `"1m"` 경로), T14 | 1분봉 |
| F4-c | T8, T5 | 경로 |
| F4-d | T8, T6, T7 | 일봉 |
| F4-e | T8, T15 | `LookupError`, 시간대가 들어간 문장 |
| F4-f | T8(안쪽 시각과 그 1분 뒤, 세 시간대) | `close_time <= up_to`만 |
| F5-a | T12 (다) | 정산 없음 |
| F5-b | 기존 core 시험 `test_funding_is_discrete_at_utc_boundaries_and_directional`(08:01은 경계 아님), T12의 "모든 `settled_at`이 0, 8, 16시" | 정산 없음 |
| F5-c | T12 (가)(08:00, 진입이 경계 뒤) | 정산 없음 |
| F5-d | T12 (가)(16:00), (라)(16:00) | `measured` 0.0003 |
| F5-e | T12 (가)(00:00), (나)(08:00), (라)(00:00, 0.0002) | `fallback` |
| F5-f | 기존 `test_funding_margin_exhaustion_liquidates_without_negative_cash` | `LIQUIDATION` |
| F5-g | T12 (가) | 정산 뒤 포지션 유지 |
| F5의 미리 읽지 않은 분기 | 시험 없음 | `Engine.run`에서 닿지 않음(V18) |
| F6-a | T13 (다), (라) | 건너뜀 |
| F6-b | T13 (가), (마) | `END_OF_DATA` |
| F6-c | 기존: 포지션 없이 끝나는 run 모두(예: `test_hold_leaves_its_reason_in_evidence_and_none_leaves_nothing`) | 청산 없음 |
| F6-d | 모든 연속 봉 run | 다음 봉 |
| F6-e | T13 (나) | `DATA_GAP` |
| F6-f | 기존 `test_declared_source_gap_passes_but_an_evidence_record_gap_fails`(빈 봉, 포지션 상태와 무관하게 run이 이어짐) | 청산 없음 |
| F6-g | 기존 `test_hold_leaves_its_reason_in_evidence_and_none_leaves_nothing` | HOLD 기록 |
| F6-h | T11과 T13의 고정된 신호 밖의 기존 시험(`pyramiding_disabled`, `no_position`, `exposure_limit` 시험) | 각자의 사유 |
| 능력 목록의 형식, 시험 이름 존재, 재고 없음, facts 일치 | 기존 `test_every_capability_names_a_test_that_exists`, `test_every_capability_is_stated_and_proved_one_of_two_ways`, `test_no_capability_value_records_inventory`, `test_capabilities_match_the_source_entry_for_entry` | 새 세 항목에서도 통과 |

### 8.2 인수 시험(7단계)용 파괴와 검출

각 파괴는 하나씩 넣고 해당 시험만 돌린 뒤 되돌린다. 7단계 Agent가 실제 결과로 "잡음/못 잡음과 이유"를 기록한다.

| # | 파괴 | 잡아야 할 시험 |
|---|---|---|
| M1 | F1에서 `"1h"` 우선 분기를 지움(가장 짧은 것만) | T1(`["15m","1h"]`) |
| M2 | F1에서 가장 긴 것을 고름 | T1(`["4h","15m"]` 등). T5는 후보가 하나라 이 파괴를 가르지 못하는 것이 정상이다 |
| M3 | F1에서 같은 길이의 뒤 것을 고름(`<`를 `<=`로) | T1(`["2h","120m"]`, `["1d","24h"]`) |
| M4 | F1-c 대신 `"1h"`로 대체 | T2, T9 |
| M5 | F2에서 "하루를 나눔" 조건을 지움 | T1(`"7h"`, `"5h"`) |
| M6 | `path_base`가 늘 `BASE`를 돌려줌 | T1, T5 |
| M7 | `path_base`가 늘 날의 00:00을 돌려줌 | T1, T3, T4 |
| M8 | 경로에서 `width × index` 대신 `timedelta(hours=index)` | T5 |
| M9 | 경로의 난수 뽑기 순서를 바꿈(high와 low) | T3, T4 |
| M10 | D5를 되돌림(일봉 끝 고정) | T6(봉 수와 N 시각) |
| M11 | D6을 되돌림(하루 길이 경로에서 별도 seed 계열) | T7(feed와 Engine N) |
| M12 | F4에서 `self._timeframe` 대신 `TIMEFRAME` | T5, T8 |
| M13 | `_read_report`가 `timeframe`을 상수 `"1h"`로 채움 | T5(4h 실행 보고), T14. T10은 스크립트 보고를 쓰므로 이 파괴를 잡지 못하는 것이 정상이다 |
| M14 | (Engine, 되돌릴 것) `_apply_fill`이 `_stop_price`를 체결 기준가 − 계획 거리로 다시 계산 | T11 (가), (나) |
| M15 | (Engine, 되돌릴 것) `_apply_fill`이 `_take_profit_price`만 체결 기준가 + 계획 거리로 다시 계산 | T11 (다) |
| M16 | (Engine, 되돌릴 것) `step_open`에서 `(open, close]` 경계 정산 반복을 손절과 익절 감시 **뒤로** 옮김 | T12 (나)(관찰 V19 (마): 정산 행이 없어짐) |
| M17 | (Engine, 되돌릴 것) `_close_at_data_gap`의 가상 봉 시가, 고가, 저가, 종가 **넷 모두**를 다음 평가 봉의 시가로 | T13 (나). 시가만 바꾸면 고가가 시가보다 낮은 잘못된 봉이라 가격을 보기 전에 `Candle` 검증에서 실패하므로 유효한 파괴가 아니다 |
| M18 | (비용 모형, 되돌릴 것) `funding_fallback_rate` 기본값을 0으로 | T12 (가), (나) |
| M19 | (Engine, 되돌릴 것) `_prepare_funding_sources`가 `LookupError`에서 비용 모형 대신 상수 `Decimal("0.0001")`을 씀 | T12 (라) |
| M20 | (Engine, 되돌릴 것) `_settle_at_boundary`의 선물 검사를 지움 | T12 (다) |
| M21 | (Engine, 되돌릴 것) `finalize`의 가상 봉 값을 마지막 봉 시가로 | T13 (가) |
| M22 | `producible_width`가 `ValueError`만 받음 | T1(`["1000000000d","4h"]`) |
| M23 | F4의 자르기를 `close_time < up_to`로 | T8(안쪽 시각) |
| M24 | D6의 조건을 `self._timeframe == "1d"`로(첫 판의 규칙) | T7(`24h`, `1440m` feed) |
| M25 | F4에서 경로 분기를 `"1m"` 분기보다 앞으로 | T8(`"1m"` 경로) |
| M26 | `run_strategy`가 둘째 실행(`run_name`이 `again-`으로 시작)에서 경로 앞에 봉 하나를 더 붙여 feed에 줌 | T4(둘째 실행의 경로 해시) |
| M27 | `run_strategy`가 둘째 실행의 설정에서 `seed`를 바꿈 | T4(둘째 실행의 설정 비교) |
| M28a | 능력 항목의 값을 틀리게 함 | T11~T13의 값 단언 |
| M28b | 능력 항목의 `verified_by` 함수 이름을 없는 이름으로 | `test_every_capability_names_a_test_that_exists` |
| M28c | 능력 항목의 `verified_by`를 있지만 관련 없는 시험 이름으로 | 자동 시험은 잡지 못한다. 기존 참조 검사는 이름의 존재만 본다(V22). 기록에 "시험 없음, 참조 검사의 한계, 6단계 코드 리뷰가 보는 자리"로 적는다 |

M14~M21은 제품 코드를 잠시 바꾸는 파괴이며 7단계에서만 하고 반드시 되돌린다(HARNESS 7단계, 기준선 비교). 첫 판의 M16(봉 시작 경계 정산을
대기 주문 체결 뒤로 옮김)은 연속된 봉에서 결과가 같은 등가 파괴라(V18, N8) 표에서 뺐다.

## 9. 검증 명령과 기대 출력

| # | 명령(저장소 루트) | 기대 |
|---|---|---|
| Q1 | `.venv/bin/python -m pytest services -q` | exit 0. 새 시험 T1~T15(T4는 12건, T11은 3건으로 모임)가 통과하고, C5와 C6 말고 기존 시험의 단언은 바뀌지 않았다. `integration`과 `acceptance` 표시 시험은 이 명령에서 실행되지 않는다. 새 시험이 더하는 시간은 관찰 기준 약 50초(T4 약 24초, T7 약 15초, T5, T6, T14 합 약 8초)다. |
| Q2 | `.venv/bin/python -m pytest scripts/research/tests -q` | exit 0(이 변경과 무관, OBJECTIVE의 닫는 조건). |
| Q3 | `.venv/bin/ruff check services scripts/research`, `.venv/bin/ruff format --check services scripts/research` | 둘 다 exit 0. |
| Q4 | `cd services/backtest-service && ../../.venv/bin/mypy`, `cd services/core-lib && ../../.venv/bin/mypy` | 둘 다 exit 0. 두 서비스의 `[tool.mypy]`가 `files`와 strict를 정한다. 3.3절의 선택 함수는 `None`을 비교하지 않는다. trading-plugins는 바뀌지 않는다. |
| Q5 | `.venv/bin/python -m backtest_service.diagnostics.synthetic_dry_run bollinger-band-breakout signal-exit-atr` | exit 0, `"timeframe": "4h"`, `"integrity_status": "passed"`, `"hashes_match": true`(관찰 V10은 거래 5). Agent 재실행 뒤의 전략에서도 이 셋이 성립해야 한다. 거래 수는 전략에 따라 달라질 수 있다. |
| Q6 | `git status --porcelain --untracked-files=all`(구현 뒤, 커밋 전) | 항목이 C1~C4, C6~C8의 파일, 이 설계 문서, 그리고 1단계 기준선에 이미 있던 `.claude/OBJECTIVE.md`(수정)와 `.env.bak-m4pro`(추적되지 않음)뿐이다. `engine/`, `adapters/`, `core_lib/execution/`, `core_lib/costs/`, `core_lib/money_management/`, `trading_plugins/` 아래 항목이 없다(H5). 추적되지 않는 새 파일도 이 명령에 보인다. |
| Q7 | `git diff --numstat HEAD -- services/backtest-service/tests/test_engine_and_harness.py` | 삭제 줄 0. |
| Q8 | `.venv/bin/python -m trading_plugins.facts capabilities costs.funding_settlement` | 5.2절의 항목 하나, exit 0. |

## 10. 닫는 조건

- Q1, Q3, Q4가 exit 0이고 T3과 T4가 변경 전 값과 같다(H1, H2).
- Q5가 exit 0이고 `timeframe` `4h`다.
- Q6에 금지된 경로가 없고 예상 밖의 추적되지 않는 파일이 없다(H5).
- Codex 설계 검토와 코드 리뷰가 Blocking 0이다.
- 7단계 인수 시험 기록이 8.2절의 파괴마다 결과와 판정을 적고, 모든 파괴를 되돌렸다.

## 11. 추가 능력 항목: series는 그 계열에서 가장 긴 warm-up만큼만 데운다

### 11.0 근거, 분류, 기준

- 근거: `.claude/OBJECTIVE.md`의 "Decisions (user, 2026-12-17, after rerun 2)" 3("indicator series are warmed only for the longest warm-up"라는
  능력 항목을 행동 시험과 함께 더한다, 엔진, 체결, 자금관리, Evidence 제품 코드는 바꾸지 않는다). 같은 결정 1이 승인 행 ROW B(지표 warm-up
  51봉)를 이번 회차에 승인했고 플랫폼 동작은 바꾸지 않는다. 이 절은 그 동작을 기록할 뿐이다.
- 기준 커밋: HEAD `1773945`. 이 절의 줄 번호는 모두 이 커밋 기준이다. 앞 절(0~10절)의 줄 번호는 `86fe3c4` 기준이며 이 절은 그것을 고치지
  않는다.
- 분류: **money-path 아님.** 바뀌는 파일은 서술 목록 `services/core-lib/core_lib/capabilities.py`(항목 하나)와 시험 파일
  `services/backtest-service/tests/test_engine_and_harness.py`(끝에 시험 하나와 fixture)뿐이다. `capabilities.py`는 런타임에 아무도 import하지
  않는다(`capabilities.py` 모듈 docstring 24행). 0.1절의 판정과 같은 근거다. 설계 Opus 5.5 high, Codex 설계 검토와 코드 리뷰 `gpt-6.2-sol`
  high, 구현 Sonnet 5.5 high, QA Haiku 5.5 low, 인수 시험 Opus 5.5 high.
- **멈춤 조건 검사 결과: 해당 없음.** Engine, 체결, 자금관리, Evidence 코드를 바꾸지 않는다.
- probe(모두 `<S>/probes/`, 저장소 파일을 바꾸지 않음, Evidence는 임시 디렉터리, 데이터베이스 연결 없음). probe는 시험 파일을
  `importlib`로 읽어 그 도우미(`_probe_candles`, `_run_liquidation_probe`, `_run_paired_fixture`, `_TurtleDailyFeed`, `_vessel_manager`,
  `_assert_six_checks_pass`)를 그대로 썼다. 결과는 관찰이고 보장은 11.6절의 시험이 만든다.

| 파일 | 하는 일 |
|---|---|
| `warmup_probe.py` | 물결 모양 1h fixture(warm-up 후보 120봉, 평가 6봉)에서 실제 Engine을 세 번 돌린다: Bollinger Breakout(50, 1.0)과 RSI(14)를 선언하고 `min_history` 1, 같은 선언에 `min_history` 120, RSI(14)만 선언하고 `min_history` 1. 셋 다 정책은 `signal-exit-atr`(ATR(14)). 전략이 받은 `candles` 길이와 series 값을, 등록된 state를 앞 봉 14, 15, 51, 120개로 seed한 값과 비교한다 |
| `warmup_probe2.py` | (1) 오르다 평평해지는 fixture에서 이어지는 추세 출력, (2) paired fixture에 4h EMA(9)를 더한 실행, (3) 일봉 40개의 Turtle N |
| `warmup_probe3.py` | (2)에서 `Engine._load_histories`가 받은 계열별 warm-up 수 |
| `warmup_probe4.py` | 인공 4h 경로(`synthetic_candles("4h")`)에서 RSI(14)와 ATR(14)를 51봉과 320봉으로 seed했을 때의 차이와 줄어드는 속도 |
| `warmup_probe5.py` | Evidence `INDICATOR_DEFINITION.min_history`, series 선언에 키를 더한 경우와 실행 설정에 warm-up 필드를 넣은 경우의 거부, 한 실행의 시간 |

### 11.1 지금 잘못된 것

| # | 내용 | 근거 |
|---|---|---|
| P4 | 능력 목록에 warm-up 길이의 규칙이 없다. Engine은 계열마다 가장 긴 요구만큼의 봉만 남겨 모든 series를 그 봉으로 seed하고, 더 긴 이력을 요청할 series 단위의 선언이 없다. 그래서 Wilder 평활 RSI와 ATR처럼 앞 값을 이어 가는 series는 연구가 계속 계산한 값과 실행 첫머리에서 다를 수 있다. Agent 산출물의 차이 기록표는 이 행을 "[근사함] ... series마다 길게 데우는 선언이 없고 이 제약을 적은 능력 항목도 없다(막힘으로 보고)"로 적었다. | `capabilities.py` 123~656행(어느 id도 warm-up 길이를 다루지 않음, `grep -n "warm" capabilities.py` 결과 없음), `bollinger_band_breakout.py` 27~31행 |

### 11.2 확인한 사실

| # | 종류 | 확인 내용 | 근거 | 결과 |
|---|---|---|---|---|
| V33 | 코드 | 계열별 warm-up 수 | `engine.py` `Engine.run` 445~460행(`required_indicators`가 전략 선언과 `_strategy_timeframe_policy_indicators()`를 합침), 486행, `_warmups_by_stream` 1930~1952행, `_strategy_timeframe_policy_indicators` 2093~2105행 | 키는 `(symbol, timeframe)`이다. 값은 다음 가운데 가장 큰 것이다. (1) 실행 계열 `(symbol, config.timeframe)`에 전략의 `metadata.min_history`. 다른 계열에는 들어가지 않는다. (2) 해석된 series spec 각각의 `resolved.min_history`(등록부 spec의 `min_history`)를 그 spec의 계열에. paired series는 참조 심볼 계열에도 같은 값을 둔다. (3) 정책의 `required_indicators()` 각각의 `requirement.min_history`를 그 계열에(`"strategy"`는 실행 시간대로 바꿈). 해석된 spec에는 정책이 실행 시간대로 요구하는 series(예: `signal-exit-atr`과 `manual`의 ATR)가 들어 있다(445~460행). 그러니 정책의 ATR은 (2)와 (3) 두 번 셈해지고, 일봉 Turtle 요구(`timeframe="1d"`)는 spec이 아니어서 (3)으로만 셈해진다. 해석된 spec은 `indicator_mode`에 따라 전략 선언(`auto`), 실행 설정의 `explicit_indicators`(`explicit`), 등록부 전체 지표와 선언된 패턴(`all`)이다(`core_lib/series_resolution.py` `resolve_series_specs` 192~253행). |
| V34 | 코드 | 이력 읽기와 잘라내기 | `engine.py` `_load_histories` 1954~1980행, `_short_warmups` 1982~2006행, `_warmup_span` 2008~2014행, `_read_histories` 2016~2040행, `Engine.run` 487~495행 | `_read_histories`는 키마다 `feed.candles(symbol, timeframe, config.end)`를 한 번 읽고, `close_time <= config.start`인 봉을 warm-up 후보로 둔다. 후보가 V33의 수보다 적은 계열이 있으면 `ValueError("insufficient warm-up history: ...")`로 실행을 거부한다. 그다음 `Engine.run` 489~492행이 계열마다 후보의 **마지막 V33 수만큼만** `_series_preloads`로 남긴다(`preload[-self._required_warmups[stream]:]`). 피드가 더 오랜 이력을 주어도 그 앞 봉은 warm-up에 쓰이지 않는다. 전체 이력은 `_series_histories`에 남고 평가 구간의 봉과 다른 시간대 series의 다음 봉을 고르는 데 쓰인다(`_series_positions` 496~499행, `_update_indicators` 2280~2318행). |
| V35 | 코드 | series를 seed하는 봉 | `engine.py` `preload` 587~623행, `step_close` 683~700행, `_prepare_indicator_states` 2083~2091행; `core_lib/indicators/momentum.py` `RSIState.seed` 149~152행, `core_lib/indicators/volatility.py` `ATRState.seed` 80~84행, `BollingerBreakoutState.seed` 1194~1207행 | paired가 아닌 series는 모두 자기 계열의 `_series_preloads`로 seed한다. 실행 시간대 series는 `seed(preload)`, 다른 시간대 series는 `seed(preload[:-1])` 뒤 `update(preload[-1])`이다(같은 봉들). 각 state의 `seed`는 상태를 비우고 받은 봉을 처음부터 넣는다. 그러니 계열 안의 series는 자기 등록 warm-up과 무관하게 **같은 수의 봉**으로 seed된다. 전략이 받는 `candles`는 `self._confirmed = list(self._preload)`(589행)에서 시작해 봉마다 하나씩 늘어난다(689행, 694행). |
| V36 | 코드 | 두 예외 | `engine.py` `_prepare_paired_histories` 2054~2081행(2080행 `preloads[-resolved.min_history:]`), `_prepare_money_management_sources` 2122~2146행, `_turtle_n_from_daily` 2148~2159행; `core_lib/money_management/policies.py` `turtle_n_series` 95~130행 | paired series는 두 심볼의 봉을 마감 시각으로 짝지은 뒤 **자기** `min_history`만큼의 짝으로 seed한다. 계열의 가장 긴 warm-up을 쓰지 않는다. Turtle 일봉 N은 `_series_histories[(symbol, "1d")]`, 곧 피드가 이 실행에 돌려준 **모든** 일봉(잘라내지 않은 이력)에서 `turtle_n_series`로 계산한다. 그 계산은 처음 `period`개 TR의 평균에서 시작하는 Wilder 평활이므로, 이력의 시작이 바뀌면 N이 바뀐다. |
| V37 | 코드 | 플랫폼 피드의 읽기 하한 | `engine.py` `_WARMUP_SPAN_FACTOR` 202~206행, `_load_histories` 1965~1973행, `_prepare_money_management_sources` 2138~2144행; `backtest_service/adapters/data_feed.py` `BacktestDataFeed.limit_history` 149~162행, `candles` 180~199행 | 피드가 `limit_history`를 가지면 Engine은 읽기 전에 하한을 `config.start − 4 × max(시간대 길이 × warm-up 수)`로 둔다. 그 하한으로 warm-up이 모자라면 `_load_histories`가 하한을 풀고 모든 계열을 다시 읽는다. Turtle N이 시작 시각까지 없을 때 `_prepare_money_management_sources`도 하한을 풀지만, `_turtle_n_from_daily`는 이미 읽은 `_series_histories[(symbol, "1d")]`를 다시 쓰므로 일봉을 다시 읽지 않는다(코드 검토 NB1). 하한은 읽기 비용을 줄일 뿐이고 warm-up의 봉 수를 바꾸지 않는다(V34의 잘라내기가 그 뒤에 온다). Turtle N에서만 하한이 결과에 닿는다: 하한 뒤의 일봉만 읽히므로 N의 평활이 그 하한에서 시작한다. 하한 계산 자체는 `test_trade_money_golden.py` 514행 부근의 시험이 보지만, 하한을 둔 읽기가 모자라 다시 읽는 경로를 직접 보는 단위 시험은 없다. |
| V38 | 코드 | 더 긴 이력을 요청하는 다른 방법 | `core_lib/series/__init__.py` `series_descriptor_parts` 18~40행, `backtest_service/config/run_config.py` `RunConfig` 365~393행(368행 `extra="forbid"`), V33 | series 선언은 키가 정확히 `name`, `params`, 그리고 선택 `timeframe`이어야 한다. 다른 키는 `ValueError("series descriptor must contain exactly name, params, and optional timeframe")`이다. 실행 설정에는 warm-up이나 이력 길이 필드가 없고(`RunConfig.model_fields`에 `warm`이나 `history`가 든 이름이 없음) 알 수 없는 필드는 거부된다. 그러니 warm-up을 늘리는 방법은 V33의 세 원천뿐이다: 전략의 `min_history`(실행 계열의 모든 series에 함께 적용), 등록 warm-up이 더 긴 series를 그 계열에 선언하거나 실행 설정으로 더하기, 정책 요구의 `min_history`(정책 작성자의 몫). |
| V39 | 코드 | Evidence가 적는 것 | `engine.py` `Engine.run` 542~543행(`warmup_start`, `warmup_candles`는 실행 계열의 `_preload`), `_record_indicator_definitions` 2247~2278행(`INDICATOR_DEFINITION.min_history`는 `spec.min_history`), `_record_source_snapshots` 2501~2509행(원천 스냅샷의 시작은 잘라낸 preload의 첫 봉) | Evidence는 series마다 **등록** warm-up을 적고, 실제로 seed한 봉 수는 실행 계열에 대해서만(`warmup_candles`) 적는다. 원천 스냅샷은 잘라낸 warm-up의 첫 봉에서 시작한다. |
| V40 | 관찰 | V33~V35의 실제 Engine 동작 | `warmup_probe.py` | Bollinger Breakout(50, 1.0)과 RSI(14), `min_history` 1, `signal-exit-atr`: `warmup_candles` 51, `warmup_start` `_BASE − 51h`(1767045600000), 첫 평가 봉에서 `candles` 52개. 첫 평가 봉 RSI 82.0588951570698, ATR 2.826422870750471로 앞 51봉으로 seed한 state의 값과 같다. 120봉 seed라면 RSI 80.48287525139675, ATR 2.8167551487071165다. ATR 차이는 첫 봉 0.00967에서 여섯째 봉 0.00667로 줄어든다(2.798011340790955 대 2.791337117400695). 같은 선언에 `min_history` 120: `warmup_candles` 120, `candles` 121, RSI와 ATR이 120봉 seed 값과 같다. RSI(14)만 선언: `warmup_candles` 15, RSI 93.77051374710219, ATR 2.690116581632654로 둘 다 15봉 seed 값이다(정책의 ATR이 자기 14가 아니라 계열의 15로 seed됨; 14봉 seed라면 2.7659443877551024). 모두 `passed`. Bollinger Breakout의 중심선은 51봉, 52봉, 60봉 seed에서 100.51417800000002, 120봉 seed에서 100.51417800000003으로 부동소수점 끝자리만 다르다. 한 실행 약 0.1초. |
| V41 | 관찰 | 이어지는 추세 출력 | `warmup_probe2.py` (1) | 후보 120봉이 오르는 60봉(`(100+i, 101+i, 99+i, 100.5+i)`) 뒤 평평한 60봉(`(159.5, 160, 159, 159.5)`), 평가 4봉도 평평. `min_history` 1(seed 51봉, 모두 평평): Bollinger Breakout `trend`가 네 평가 봉 모두 0.0(처음 값 그대로), ATR 1.0. `min_history` 120: `trend` 네 봉 모두 1.0(오르던 중심선이 남긴 값을 같은 중심선에서 이어 감), ATR 1.010883에서 1.008713으로 줄어듦. RSI는 둘 다 100.0. 둘 다 `passed`. |
| V42 | 관찰 | paired 예외 | `warmup_probe2.py` (2), `warmup_probe3.py` | `_run_paired_fixture`에 `_PairedStrategy.get_metadata`가 4h EMA(9)를 더하게 하면 `_load_histories`가 받은 warm-up 수는 `{("BTCUSDT", "1h"): 1, ("BTCUSDT", "4h"): 9, ("ETHUSDT", "4h"): 2}`이고, `paired_probe@4h`의 `samples`는 처음 네 평가 봉에서 2.0, 2.0, 2.0, 3.0으로 EMA(9)를 더하지 않은 실행과 같다. `passed`. |
| V43 | 관찰 | Turtle N은 모든 일봉에서 | `warmup_probe2.py` (3) | 일봉 40개(2025-11-22부터, 앞 20개는 폭 `1.0 + (i mod 7) × 1.5`, 뒤 20개는 폭 2.0, 시가와 종가 100, 고가와 저가는 100 ± 폭/2, 마지막 마감 2026-01-01 00:00)를 `_TurtleDailyFeed`로 주고 기존 `test_vessel_turtle_uses_only_prior_finalized_daily_n_and_records_plan`의 설정(`turtle`, `n_period` 20)으로 돌리면 진입 SIGNAL의 `money_management.volatility`가 3.174041395887976(`volatility_timestamp` 2026-01-01 00:00)이고, `turtle_n_series(일봉 40개, period=20)`의 그 시각 값과 같다. 시작 전 마지막 20개만으로 계산하면 2.0이다. `passed`. |
| V44 | 관찰 | 이번 회차의 크기 | `warmup_probe4.py` | 인공 4h 경로에서 RSI(14)는 51봉 seed와 320봉 seed의 차이가 첫 평가 봉(번호 0) 0.00684, 둘째 봉(번호 1) 0.01202로 오히려 커지고, 번호 20 봉 0.00459, 번호 160 봉에서 1e-6 아래로 내려간다. ATR(14)는 0.00475, 0.00441, 0.00108, 번호 115 봉. RSI는 두 Wilder 평균의 비율이라 차이가 봉마다 줄어든다는 보장이 없다. 실제 BTC 4h 자료에서의 크기는 자료에 달려 있고 이 probe는 재지 않았다. |
| V45 | 관찰 | 선언과 설정의 거부 | `warmup_probe5.py` | `series_descriptor_parts({"name": "RSI", "params": {"period": 14}, "min_history": 120})`는 V38의 `ValueError`. `RunConfig.model_validate({**_config().model_dump(), "warmup_candles": 120})`은 `ValidationError`(`extra_forbidden`, 위치 `("warmup_candles",)`). `INDICATOR_DEFINITION.min_history`는 `atr:period=14@1h` 14, `bollinger_breakout:multiplier=1,period=50@1h` 51, `rsi:period=14@1h` 15. |

인공 경로 실행(단계 6)은 실행 경로의 warm-up 후보가 320봉이므로(V3) 실행 계열의 warm-up 수가 320을 넘으면(일봉 계열은 별도이고 시작 전 60봉, 1분봉은 경로 봉 수 × 봉 길이) V34의 `insufficient warm-up history`로
`dry-run-error`가 된다. 전략 작성자가 `min_history`를 크게 잡을 때 알아야 하지만 진단 하네스의 성질이라 능력 문장에 넣지 않는다.

### 11.3 결정

| # | 결정 | 이유 | 버린 선택지 |
|---|---|---|---|
| D14 | 항목 id `series.warmup_is_the_longest_requirement`, 값 `"longest_requirement_per_stream"`, `BEHAVIOR`. 자리는 series 절의 `series.history_depth` 뒤, `candles.kinds` 앞. | series가 받는 입력의 성질이라 `series` 접두가 맞고, warm-up은 V33의 세 원천 가운데 가장 큰 값이 계열마다 정해진다는 것이 핵심이다. 값은 불변 문자열이고 배포된 정책 mode, 지표 이름, 패턴 이름이 아니다. | `run.` 접두(실행 범위가 아니라 series 입력). 값에 숫자나 지표 이름(재고 시험이 거부하거나 다른 전략에 틀림). |
| D15 | 문장은 **backtest의 실행 시간대**에 한정해 다음만 적는다: 남기는 봉 수의 규칙(세 원천의 최댓값), 그 시간대의 paired가 아닌 series와 전략의 `candles`가 그 봉들로 시작하고 그 둘에는 더 앞 봉이 쓰이지 않음, series 선언과 실행 설정에 warm-up 설정이 없음, 앞 값을 이어 가는 series는 더 긴 이력의 값과 다를 수 있음, Evidence가 적는 것, Turtle 일봉 N은 피드가 돌려준 모든 일봉에서 계산됨. 다른 시간대 series, paired series, 이력이 모자랄 때의 거부, 차이가 줄어드는지, 창 series가 같은지는 적지 않는다. | 문장의 모든 구절을 T16이나 `verified_by`의 기존 시험이 관찰한다. 다른 시간대와 paired series는 seed 길이의 규칙이 실행 시간대와 다르고(V35, V36) 실시간 signal-service는 다른 시간대 series를 반환된 이력 전체로 seed하므로(`signal_service/application/service.py` 252~273행) 한 문장으로 참이 되지 않으며, 참으로 적으려면 시험이 더 필요하다. 차이가 줄어든다는 말은 RSI에서 거짓일 수 있고(V44), 창 series의 같음은 rolling 분산의 반올림 오차가 남을 수 있는데 행동 시험이 없다. Evidence의 `INDICATOR_DEFINITION.min_history`는 실제 seed 길이가 아니어서(V39) 검증하는 쪽이 오해할 수 있다. Turtle N은 같은 실행 안에서 warm-up 규칙의 예외라 작성자가 알아야 한다. | 계열마다의 규칙과 두 예외를 모두 적기(첫 판, 코드 검토 B1, B2, B4, B6). 차이가 줄어든다고 적기(B3). |
| D16 | 플랫폼 피드의 읽기 하한(V37)과 인공 경로의 320봉 상한은 문장에 넣지 않고 이 절에만 적는다. | 하한은 warm-up의 봉 수를 바꾸지 않고 Turtle N의 평활 시작만 바꾸는데, 단위 시험이 없고 자료 저장소가 있어야 관찰된다. 시험이 지키지 못하는 문장은 두지 않는다(N8과 같은 이유). 320봉은 진단 하네스의 성질이다. 문장의 Turtle 구절은 "피드가 이 실행에 돌려준 모든 일봉"으로 적어 하한이 있어도 참이다. | 하한을 문장에 적기(시험 없음). |
| D17 | 시험은 `test_engine_and_harness.py` 끝(T13 뒤)에 T16 하나로 더하고, 기존 두 시험(`test_warmup_counts_are_kept_per_timeframe_and_policy_minimum_wins`, `test_indicator_mode_changes_selection_and_longest_history_owns_warmup`)을 `verified_by`에 함께 둔다. | 도우미가 이 파일에 있고 다른 파일에서 import할 수 없다(D11). 기존 두 시험이 이미 계열별 최댓값, 정책 요구가 이기는 경우, `explicit` mode가 더한 series의 warm-up, 이력이 모자랄 때의 거부를 본다. T16은 그 위에 seed 길이와 그 결과 값을 본다. | 새 시험 파일(도우미를 다시 만들어야 함). |
| D18 | T16은 기대값을 글자 그대로의 숫자가 아니라 **같은 등록 state를 정해진 봉 조각으로 seed한 값**과의 정확한 같음으로 단언하고, 다른 길이의 seed와는 정해진 여유 이상 다름을 단언한다. 관찰된 숫자는 11.2절과 11.6절에 기록으로 둔다. | Engine은 `resolved.make_state()`로 같은 state 클래스를 만들고 같은 순서로 `seed`와 `update`를 부르므로 같은 조각이면 비트까지 같다. 숫자를 박으면 지표 구현의 부동소수점 순서 변경 같은 무관한 변경에 깨진다. 창 series(Bollinger Breakout의 중심선과 밴드)는 seed 길이에 따라 끝자리가 다를 수 있으므로(V40) 다른 길이와의 같음을 단언하지 않는다. | 숫자를 박기. 창 series도 다른 길이와 같다고 단언하기(부동소수점 끝자리에서 실패). |
| D19 | author-strategy skill, 작성 규범, Agent 산출물을 고치지 않는다. | N5, N7과 같다. facts 명령이 새 항목을 그대로 내므로 Agent 재실행이 이 id를 차이 기록표에 인용한다. | 고치기. |

### 11.4 다이어그램

**클래스 다이어그램: 필요 없다.** 더하거나 바꾸는 타입, 필드, 메서드가 없다. 바뀌는 것은 4.1절에 이미 `<<changed>>`로 그린
`PLATFORM_CAPABILITIES` mapping에 항목 하나가 더해지는 것뿐이며 4.1절은 고치지 않는다. 아래 두 다이어그램의 참여자와 노드는 모두
`<<existing>>`이다(4절의 범례).

S7. warm-up을 정하고 series를 seed하는 경로(existing, 능력 항목 `series.warmup_is_the_longest_requirement`가 기록함).

```mermaid
sequenceDiagram
    participant R as Engine.run (existing)
    participant RS as resolve_series_specs (existing)
    participant W as Engine._warmups_by_stream (existing)
    participant L as Engine._load_histories, _read_histories, _short_warmups (existing)
    participant F as DataFeed.candles (existing)
    participant PP as Engine._prepare_paired_histories (existing)
    participant MM as Engine._prepare_money_management_sources, _turtle_n_from_daily (existing)
    participant P as Engine.preload (existing)
    participant SC as Engine.step_close, _update_indicators (existing)
    R->>RS: strategy series + policy series on "strategy", by indicator_mode (auto, explicit, all)
    RS-->>R: _indicator_specs
    R->>W: _warmups_by_stream(metadata.min_history)
    W-->>R: per (symbol, timeframe): max(strategy min_history on the run's timeframe, each spec min_history, each policy requirement min_history)
    R->>L: _load_histories(config, required_warmups)
    opt the feed has limit_history
        L->>F: limit_history(start - 4 x longest calendar span)
    end
    loop each (symbol, timeframe) key once
        L->>F: candles(symbol, timeframe, end)
        F-->>L: history, and the candidates are the bars with close_time <= start
    end
    alt some key has fewer candidates than its count, and the read was bounded
        L->>F: limit_history(None), read every key again
    end
    alt still short
        L--xR: ValueError insufficient warm-up history, the run does not start
    else
        L-->>R: histories, candidates
    end
    R->>R: _series_preloads[stream] = the last count candidates (earlier bars are dropped), _preload = the run's own stream
    R->>PP: matched pairs per paired spec
    PP->>PP: paired preload = the last spec.min_history pairs (not the stream count)
    R->>MM: Turtle only
    MM->>MM: N = turtle_n_series(every daily bar in _series_histories), not the trimmed preload
    R->>P: preload()
    P->>P: _confirmed = _preload (the strategy's candle list starts here)
    loop each resolved spec
        alt paired
            P->>P: seed(paired preload minus last), update(last pair)
        else on the run's timeframe
            P->>P: seed(_series_preloads[stream])
        else on another timeframe
            P->>P: seed(_series_preloads[stream] minus last), update(last)
        end
    end
    loop each evaluated bar
        SC->>SC: append the bar to _confirmed, update every state with the new bars, call analyze(candles, indicators)
    end
```

F7. 계열의 warm-up 수와 seed하는 봉(existing). 능력 항목이 기록하는 것은 실행 시간대의 F7-a, F7-c, F7-d, F7-g, F7-h, F7-j뿐이다. F7-b, F7-e, F7-f는 코드의 사실로만 그렸고 항목은 그것을 주장하지 않는다(D15).

```mermaid
flowchart TD
    A["(symbol, timeframe) stream (existing)"] --> B["count = max of three: strategy min_history if this is the run's timeframe, min_history of each resolved spec on it, min_history of each policy requirement on it (F7-a)"]
    B --> C{"candidates (close_time <= start) >= count?"}
    C -- no --> D{"read was bounded by limit_history?"}
    D -- yes --> E["release the bound, read again"] --> C2{"enough now?"}
    D -- no --> X["ValueError insufficient warm-up history (F7-b)"]
    C2 -- no --> X
    C2 -- yes --> T
    C -- yes --> T["keep the last count candidates, earlier bars never seed a non-paired series or the strategy candles (F7-c)"]
    T --> S{"which input?"}
    S -- "series on the run's timeframe" --> S1["seed(all count bars) (F7-d)"]
    S -- "series on another timeframe" --> S2["seed(count - 1 bars), update(last) (F7-e)"]
    S -- "paired series" --> S3["seed from its own min_history matched pairs, not count (F7-f)"]
    S -- "Turtle daily N" --> S4["Wilder N over every daily bar the feed returned (F7-g)"]
    S -- "strategy candles" --> S5["start with the count bars of the run's own stream (F7-h)"]
    S1 --> K["a state that carries values forward (Wilder RSI, ATR, a kept trend) can differ from a longer history (F7-j)"]
```

### 11.5 `capabilities.py`에 더할 항목

`verified_by`의 `_ENGINE_TESTS`는 기존 상수다. 새 상수는 없다.

```python
    # (series section, after series.history_depth and before candles.kinds)
    Capability(
        id="series.warmup_is_the_longest_requirement",
        statement=(
            "In a backtest the Engine keeps as warm-up for the run's own timeframe only the "
            "last bars that closed at or before the run start. How many is the largest of the "
            "strategy's min_history, the registered warm-up of each series resolved on that "
            "timeframe, including one a policy reads there such as the ATR behind an ATR "
            "stop, and the min_history of each policy requirement on that timeframe. Every "
            "series on the run's timeframe other than a paired series, which is computed from "
            "two symbols, is seeded from those bars, and the strategy's "
            "candle list starts with them; neither those series nor that list uses an earlier "
            "bar, even when the data feed holds one. Neither a series declaration nor the run configuration has a warm-up "
            "setting. A series that carries state forward, such as Wilder-smoothed RSI and "
            "ATR or an output that keeps its previous value, can therefore differ from the "
            "value a longer continuous history gives. Evidence records each series' "
            "registered warm-up, and the number of bars kept as warmup_candles. The Turtle "
            "daily N is not one of these series: it is computed over every daily bar the data "
            "feed returned for the run."
        ),
        value="longest_requirement_per_stream",
        proof=CapabilityProof.BEHAVIOR,
        verified_by=(
            f"{_ENGINE_TESTS}::test_series_are_seeded_from_the_longest_warmup_on_their_stream",
            f"{_ENGINE_TESTS}::test_warmup_counts_are_kept_per_timeframe_and_policy_minimum_wins",
            f"{_ENGINE_TESTS}"
            "::test_indicator_mode_changes_selection_and_longest_history_owns_warmup",
        ),
    ),
```

문장의 `min_history`, `warmup_candles`는 코드 이름이고, ATR, RSI, Turtle은 예로 든 이름이다. 값 문자열
`longest_requirement_per_stream`은 배포된 정책 mode, 지표 이름, 패턴 이름이 아니다(`test_no_capability_value_records_inventory`가 확인한다).
`python -m trading_plugins.facts capabilities series.warmup_is_the_longest_requirement`로 이 항목 하나를 읽을 수 있고 facts 코드는 바뀌지 않는다
(`facts.py` `capabilities` 100~107행).

### 11.6 바뀌는 것과 새 시험

| # | 파일 | 바뀌는 것 |
|---|---|---|
| C9 | `services/core-lib/core_lib/capabilities.py` | 11.5절의 항목 하나. |
| C10 | `services/backtest-service/tests/test_engine_and_harness.py` | 파일 끝(T13 `test_end_of_data_and_a_data_gap_close_at_the_last_confirmed_close` 뒤)에 T16과 그 fixture. 기존 줄을 지우지 않는다. 필요한 import는 `from core_lib.series import series_descriptor_parts`와 `pydantic.ValidationError` 둘이다(이미 있으면 더하지 않는다). |

다른 파일, Engine, 정책, Agent 산출물은 바뀌지 않는다.

**fixture.**

- `_WARMUP_PRELOAD = 120`, `_WARMUP_EVALUATION = 6`.
- `_warmup_wave_rows()`: `i = 0..125`에 대해 `close = round(100 + 8 × sin(i / 6) + 3 × sin(i / 2.3), 4)`, `open`은 `i = 0`이면 `close`,
  아니면 앞 봉의 `close`, `high = round(max(open, close) + 0.5 + (i mod 4) × 0.25, 4)`, `low = round(min(open, close) − 0.5 − (i mod 3) × 0.25, 4)`.
- `_warmup_trend_rows()`: `i = 0..59`는 `(100 + i, 101 + i, 99 + i, 100.5 + i)`, 그 뒤 64개는 `(159.5, 160.0, 159.0, 159.5)`(후보 120봉,
  평가 4봉).
- `_warmup_candles(rows)`: 봉 `i`의 `open_time`은 `_BASE − 120h + i시간`, 1h, `BTCUSDT`, `binance`, 거래량 100.0, `quote_volume` 10,000.0,
  `trade_count` 10(`_probe_candles`와 같은 필드). 첫 평가 봉은 `_BASE`에 열린다.
- `_warmup_strategy(series, min_history)`: `_ManagedLiquidationStrategy`처럼 `DecisionIntent` 계약, 정책 지원은 `signal-exit-atr`만(기본값도
  같음, `_managed_entry_for`의 `MoneyManagementSupport` 꼴), `required_indicators`는 `series`, `min_history`는 인자. `analyze`는 받은
  `[candle.open_time for candle in market_data["candles"]]`과 `dict(market_data["indicators"])`를 클래스 목록에 더하고 `None`을 돌려준다.
- 실행: `_run_liquidation_probe(tmp_path / <이름>, 전략, 봉, money_management=<signal-exit-atr>, end=_BASE + 평가 봉 수 시간)`. `signal-exit-atr`
  설정은 T11처럼 `RunConfig.model_validate({**_config().model_dump(), "money_management": {"mode": "signal-exit-atr"}}).money_management`.
- `_seeded(name, params, candles, kept, through)`: `DEFAULT_REGISTRY.get(name, params).make_state()`를 `candles[120 − kept : 120]`로 seed하고
  `candles[120 : through + 1]`을 차례로 `update`한 마지막 값.
- 키: `BB = "bollinger_breakout:multiplier=1,period=50@1h"`, `RSI = "rsi:period=14@1h"`, `ATR = "atr:period=14@1h"`.

| # | 파일과 이름 | 단언 |
|---|---|---|
| T16 | `test_engine_and_harness.py::test_series_are_seeded_from_the_longest_warmup_on_their_stream` | **(가) 가장 긴 등록 warm-up.** 물결 fixture, 선언 Bollinger Breakout(`period` 50, `multiplier` 1.0)과 RSI(`period` 14), `min_history` 1. `BACKTEST_RUN_LOCAL`의 `warmup_candles` 51, `warmup_start` `_ms(_BASE − 51h)`. `INDICATOR_DEFINITION`의 `(indicator_key, min_history)`가 `[(ATR, 14), (BB, 51), (RSI, 15)]`(키 순서). 전략이 평가 봉 `k`(0~5)에서 받은 `candles`의 `open_time` 목록이 `[c.open_time for c in 봉[69 : 121 + k]]`과 같다(남긴 마지막 51봉과 그때까지의 평가 봉; 길이 52~57). 평가 봉 `k`마다 RSI와 ATR 값이 `_seeded(..., kept=51, through=120 + k)`와 `==`(정책의 ATR도 실행 시간대의 51봉으로 seed됨). 첫 평가 봉에서 `abs(RSI − _seeded(RSI, kept=120)) > 1.0`(관찰 82.0589 대 80.4829), `abs(ATR − _seeded(ATR, kept=120)) > 0.005`(관찰 2.826423 대 2.816755). **(나) 전략 `min_history`가 늘린다.** 같은 선언, `min_history` 120: `warmup_candles` 120, `warmup_start` `_ms(_BASE − 120h)`, 평가 봉 `k`의 `candles` `open_time` 목록이 `봉[0 : 121 + k]`의 것과 같고, RSI와 ATR이 평가 봉마다 `_seeded(..., kept=120, ...)`와 `==`. **(다) 짧은 요구는 최댓값을 따른다.** RSI만 선언, `min_history` 1: `warmup_candles` 15, RSI와 ATR이 평가 봉마다 `kept=15` 값과 `==`이고, 첫 평가 봉 ATR이 `kept=14` 값과 0.05 넘게 다르다(관찰 2.690117 대 2.765944). **(라) 이어 가는 값.** 추세 fixture, (가)의 선언: `min_history` 1에서 네 평가 봉의 `BB["trend"]`가 모두 0.0, `min_history` 120에서 모두 1.0. **(바) Turtle N은 모든 일봉에서.** V43의 일봉 40개로 `_TurtleDailyFeed`, `test_vessel_turtle_uses_only_prior_finalized_daily_n_and_records_plan`과 같은 설정과 엔진 구성: 진입 SIGNAL 하나의 `money_management.volatility`가 `dict(turtle_n_series(일봉 40개, period=20))[2026-01-01 00:00]`과 `==`(관찰 3.174041395887976), `volatility_timestamp` 2026-01-01 00:00, 시작 전 마지막 20개만의 `turtle_n_series(...)[-1][1]`(2.0)과 다름, `passed`. **(사) warm-up 설정이 없음.** `series_descriptor_parts({"name": "RSI", "params": {"period": 14}, "min_history": 120})`이 `ValueError`(메시지 `series descriptor must contain exactly name, params, and optional timeframe`). `[name for name in RunConfig.model_fields if "warm" in name or "history" in name] == []`. `RunConfig.model_validate({**_config().model_dump(), "warmup_candles": 120})`이 `ValidationError`. (가)~(라)의 다섯 run 모두 `_assert_six_checks_pass`. 끝에 `capability("series.warmup_is_the_longest_requirement").value == "longest_requirement_per_stream"`. 관찰 시간: (가)~(라) 다섯 run 합 약 0.5초, (바)는 기존 Turtle 시험과 같은 크기. 첫 판의 (마)(paired)는 항목이 paired series를 주장하지 않으므로 뺐다(D15). |

(라)는 `min_history` 120 run의 ATR과 RSI를 단언하지 않는다. (가)와 (나)가 같은 규칙을 이미 정확한 같음으로 본다. 차이가 봉마다 줄어드는지는 단언하지 않는다(항목이 주장하지 않음, D15). 창 series(`BB`의 중심선과
밴드)의 다른 길이 seed와의 같음은 단언하지 않는다(D18).

### 11.7 하지 않는 것

| # | 하지 않는 것 | 이유 |
|---|---|---|
| N9 | series 단위의 warm-up 선언, 실행 설정의 warm-up 필드, 하한의 변경 등 Engine 동작을 바꾸지 않는다. | 사용자 결정 3(능력 항목과 행동 시험만, 제품 코드 변경 없음). 승인 행 ROW B가 이번 회차의 차이를 승인했다. |
| N10 | 플랫폼 피드의 읽기 하한(V37)을 단위 시험으로 고정하지 않고 능력 문장에 적지 않는다. | D16. 자료 저장소가 있어야 관찰되며 warm-up 수를 바꾸지 않는다. |
| N11 | 실제 BTC 4h 자료에서 51봉 seed와 긴 seed의 차이를 재지 않는다. | 이 회차의 결정 4가 등록과 실행을 #104 병합 뒤로 미뤘다. 크기는 자료에 달려 있고 능력 문장은 크기를 주장하지 않는다(V44는 인공 경로의 관찰일 뿐이다). |
| N12 | Agent 산출물(`bollinger_band_breakout.py`의 차이 기록표 등)과 author-strategy skill, 작성 규범을 고치지 않는다. | D19, N5, N7. |
| N13 | 다른 시간대 series와 paired series의 seed 길이, 이력이 모자랄 때의 거부, 실시간 signal-service의 seed를 능력 문장에 적지 않고 그 행동 시험을 더하지 않는다. | D15. 계열마다 규칙이 다르고 실시간 경로는 다르게 seed하므로 한 문장으로 참이 되지 않는다. 짧고 좁게 참인 문장을 택했다. 그 코드의 사실은 V35, V36에 남는다. |

### 11.8 시험 계획

| 경로나 분기 | 시험 | 기대 |
|---|---|---|
| S7, spec 해석에 정책 series가 들어감 | T16 (가), (다) | ATR이 계열의 수로 seed됨 |
| S7, `indicator_mode` `explicit`가 더한 series의 warm-up | 기존 `test_indicator_mode_changes_selection_and_longest_history_owns_warmup` | `warmup_candles` 21 |
| S7, `_warmups_by_stream`의 최댓값과 정책 요구 | 기존 `test_warmup_counts_are_kept_per_timeframe_and_policy_minimum_wins`, T16 (가), (나), (다) | `{5m: 50, 4h: 55}`, 51, 120, 15 |
| S7, 하한을 둔 읽기와 다시 읽기 | 시험 없음(N10) | 단위 시험의 피드는 `limit_history`가 없다 |
| S7, 모자라면 거부 | 항목이 주장하지 않음(N13). 기존 `test_indicator_mode_changes_selection_and_longest_history_owns_warmup`(`requires 21`)이 본다 | `ValueError` |
| S7, 잘라내기 | T16 (가)(`warmup_candles` 51, 값이 51봉 seed), (나) | 마지막 수만큼만 |
| S7, paired preload | 항목이 주장하지 않음(N13), 시험 없음 | 코드의 사실(V36) |
| S7, Turtle N | T16 (바) | 모든 일봉에서 |
| S7, 전략의 `candles` | T16 (가), (나) | `open_time`이 남긴 마지막 봉들과 평가 봉 |
| S7, 다른 시간대 series의 seed | 항목이 주장하지 않음(N13), 길이를 가르는 시험 없음(기존 다중 시간대 시험은 후보 수가 요구와 같아 가르지 못함) | 코드의 사실(V35) |
| S7, 평가 봉의 갱신 | T16 (가), (나)(평가 봉마다 seed 값에서 이어진 값) | `==` |
| F7-a | T16 (가), (나), (다), 기존 두 시험 | 최댓값 |
| F7-b | 항목이 주장하지 않음, 기존 `requires 21` 시험 | 거부 |
| F7-c | T16 (가), (나) | 앞 봉은 seed하지 않음 |
| F7-d | T16 (가), (나), (다) | 수만큼 seed |
| F7-e | 항목이 주장하지 않음(N13) | 시험 없음 |
| F7-f | 항목이 주장하지 않음(N13) | 시험 없음 |
| F7-g | T16 (바) | 모든 일봉 |
| F7-h | T16 (가), (나) | `candles`의 `open_time` 목록 |
| F7-j | T16 (가)(RSI, ATR), (라)(`trend`) | 차이 > 여유, `trend` 0.0 대 1.0 |
| 선언과 설정에 warm-up 설정이 없음 | T16 (사) | `ValueError`, 필드 없음, `ValidationError` |
| Evidence가 적는 것 | T16 (가)(`INDICATOR_DEFINITION.min_history`, `warmup_candles`, `warmup_start`) | 등록 warm-up과 실행 계열의 수 |
| 능력 목록 형식, 시험 이름, 재고 없음, facts 일치 | 기존 `test_every_capability_names_a_test_that_exists`, `test_every_capability_is_stated_and_proved_one_of_two_ways`, `test_no_capability_value_records_inventory`, `test_capabilities_match_the_source_entry_for_entry` | 새 항목에서도 통과 |

### 11.9 인수 시험(7단계)용 파괴와 검출

8.2절과 같은 방식이다. 제품 코드를 바꾸는 파괴는 7단계에서만 하고 반드시 되돌린다.

| # | 파괴 | 잡아야 할 시험 |
|---|---|---|
| M29 | (Engine, 되돌릴 것) `Engine.run` 489~492행에서 잘라내지 않고 후보 전체를 `_series_preloads`로 둠 | T16 (가)(`warmup_candles` 120, 값이 120봉 seed), (라)(`trend` 1.0) |
| M30 | (Engine, 되돌릴 것) `preload`가 실행 시간대 series를 자기 `resolved.min_history`만큼만 seed함(`seed(preload[-resolved.min_history:])`) | T16 (가)(RSI가 15봉 seed), (다)(ATR이 14봉 seed) |
| M31 | (Engine, 되돌릴 것) `_warmups_by_stream`이 전략 `min_history`를 무시함 | T16 (나)(`warmup_candles` 51) |
| M32 | (Engine, 되돌릴 것) `_warmups_by_stream`이 정책 요구를 무시함 | 기존 `test_warmup_counts_are_kept_per_timeframe_and_policy_minimum_wins`. T16은 정책 요구(14)가 다른 요구보다 길지 않아 이 파괴를 가르지 못하는 것이 정상이다 |
| M33 | (뺌) paired preload의 파괴(기준 심볼이나 참조 심볼 계열의 수만큼 짝을 남김)와 다른 시간대 series를 자기 `min_history`만큼만 seed하는 파괴 | 유효하지 않은 파괴로 기록한다: 줄인 항목은 paired series와 다른 시간대 series의 seed 길이를 주장하지 않는다(D15, N13). 코드 검토 B4와 B6이 첫 판의 시험이 이 둘을 놓친다고 보였고, 첫 판은 이를 주장으로 넣었으므로 주장을 뺐다 |
| M34 | (Engine, 되돌릴 것) `_turtle_n_from_daily`가 일봉 이력을 잘라낸 preload의 첫 봉 이후로만 씀 | T16 (바)(N 2.0) |
| M35 | (Engine, 되돌릴 것) `preload`가 `_confirmed`를 잘라내지 않은 이력 전체로 시작함 | T16 (가)(`candles` `open_time` 목록, 길이 121) |
| M38 | (Engine, 되돌릴 것) `preload`가 `_confirmed`를 후보의 **가장 오래된** 51봉으로 시작함(`candidates[:51]`; 길이, 지표 값, warm-up 기록은 그대로) | T16 (가)(`candles`의 `open_time`이 `봉[69:...]`가 아님). 코드 검토 B5가 첫 판의 길이 단언으로는 살아남음을 보였다 |
| M36 | (core-lib, 되돌릴 것) `series_descriptor_parts`가 `min_history` 키를 받아 들임 | T16 (사) |
| M37a | 능력 항목의 값을 틀리게 함 | T16 끝의 값 단언 |
| M37b | `verified_by`의 함수 이름을 없는 이름으로 | `test_every_capability_names_a_test_that_exists` |
| M37c | `verified_by`를 있지만 관련 없는 시험으로 | 자동 시험은 잡지 못한다(M28c와 같은 한계, 기록에 "시험 없음, 참조 검사의 한계"로 적음) |

### 11.10 검증 명령과 닫는 조건

| # | 명령(저장소 루트) | 기대 |
|---|---|---|
| Q9 | `.venv/bin/python -m pytest services -q` | exit 0. T16이 통과하고 기존 시험의 단언은 바뀌지 않았다. |
| Q10 | `.venv/bin/ruff check services scripts/research`, `.venv/bin/ruff format --check services scripts/research` | 둘 다 exit 0. |
| Q11 | `cd services/backtest-service && ../../.venv/bin/mypy`, `cd services/core-lib && ../../.venv/bin/mypy` | 둘 다 exit 0. |
| Q12 | `.venv/bin/python -m trading_plugins.facts capabilities series.warmup_is_the_longest_requirement` | 11.5절의 항목 하나, exit 0. |
| Q13 | `git status --porcelain --untracked-files=all`(구현 뒤, 커밋 전) | 항목이 C9, C10의 두 파일, 이 설계 문서, 그 시점의 기준선에 이미 있던 항목(`.env.bak-m4pro` 등)뿐이다. `engine/`, `adapters/`, `core_lib/execution/`, `core_lib/costs/`, `core_lib/money_management/`, `core_lib/indicators/`, `trading_plugins/` 아래 항목이 없다. |
| Q14 | `git diff --numstat HEAD -- services/backtest-service/tests/test_engine_and_harness.py` | 삭제 줄 0. |

닫는 조건: Q9~Q12가 exit 0, Q13에 금지된 경로가 없음, Codex 설계 검토와 코드 리뷰가 Blocking 0, 7단계 기록이 M29~M38마다(M33은 뺀 파괴로) 결과와 판정을
적고 모든 파괴를 되돌림.

## Design review (Codex)

검토: Codex `gpt-6.2-sol`, 첫 판 대상, Blocking 9건과 Non-blocking 정정, N5 판단(`<S>/codex-design-final.txt`). 각 지적을 인용된 코드와
probe로 먼저 확인했다. **거부한 지적은 없다.** 아래의 "설계의 오류" 표시는 첫 판이 사실과 다르게 적었던 곳이다.

| # | 지적 | 코드 확인 | 판정 | 바뀐 것 |
|---|---|---|---|---|
| B1 | 보호 가격 문장과 S4가 Engine이 지키는 것을 넘어 적었다: 정책은 판단의 `reference_price`를 받고 종가는 `StrategyBase.decide`의 값일 뿐이다, Engine이 가격 단위로 맞춘다, 두 정책은 목표가가 없다, matcher가 수량을 줄이고 Engine이 체결을 거부할 수 있다, matcher는 주문의 손절을 안에서 다시 계산한다, 체결 기준가와 slippage와 1밀리초를 적어야 한다, T11은 목표가만 다시 계산하는 파괴를 못 잡는다 | `engine.py` 1432~1441행(`quantize_price`), 1315~1336행(거부), `matcher.py` `match` 289~376행(수량 줄이기, 346~347행 주문 `stop_price`), 36~59행(시각), `signal_exit_atr.py` 125행과 `turtle.py` 112행(`take_profit=None`), `base.py` 293행, 작성 규범 353행. 목표가 경우는 `review_probe.py` A로 확인(120에서 `TAKE_PROFIT`) | 수용. **설계의 오류**: 첫 판 문장의 "판단 봉 종가에서", "계획된 값을 그대로", "계획 거리로 수량을 정한다"와 S4의 `walk_triggers(stop_price = _stop_price)`(실제 인자는 `position`, `subcandles`) | V16, V17, S4, 5.2절 문장과 시험 이름(`..._at_the_decision_price_...`), T11에 목표가 경우 (다)와 체결 시각, M15 추가 |
| B2 | S5, F5, funding 문장이 분기를 빠뜨렸다: 평소 run은 율을 미리 읽고 캐시에서 정산한다, 캐시 없는 분기는 시험되지 않는다, funding 자체가 청산을 낼 수 있다, 정산 기록은 거래가 끝날 때 쓰인다, "pays"는 "settles"여야 한다, spot과 기본값 아닌 fallback의 Engine 시험이 없다 | `engine.py` 510행, 2201~2245행(미리 읽기), 1849~1859행(캐시), 1890~1913행(청산), 1646~1649행(기록), `funding.py` 35~60행(`(start, end]`). 캐시 없는 분기는 `Engine.run`에서 닿지 않음을 코드로 확인(V18). spot과 0.0002는 `review_probe.py` B로 확인 | 수용. **설계의 오류**: S5가 feed 호출을 정산 안의 평소 경로로 그렸고, 마진 소진 청산과 Evidence 기록 시점을 빠뜨렸다 | V18, V19, S5와 F5 다시 그림(spot 가드, 미리 읽기, 청산 분기), 문장의 "settles", spot, 마진 소진 청산과 그 기존 시험을 `verified_by`에 추가, T12 (다), (라), 8.1절에 "닿지 않음" 행 |
| B3 | M16은 T12의 두 경우에서 살아남는다: 08:00 진입은 08:00:00.001이라 어느 순서든 빠지고, 앞 봉이 그 경계를 이미 지나며 중복 검사가 막는다 | `engine.py` 625~681행, 1842~1848행. 포지션은 대기 주문 체결에서만 생기므로 봉 시작 경계 호출은 연속된 봉에서 언제나 효과가 없음을 코드로 확인. 대신 경계 반복을 손절 감시 뒤로 옮긴 파괴는 `review_probe.py` B (마)에서 정산 행이 없어짐을 확인 | 수용. **설계의 오류**: 첫 판 문장이 관찰할 수 없는 순서("봉 시작 경계는 체결 전에 정산")를 동작으로 적었다. 호출 순서 시험은 더하지 않았다(N8): 관찰할 수 없는 순서는 계약으로 두지 않는다 | 5.2절 문장에서 그 순서를 뺌, D10, N8, M16을 경계 반복의 위치 파괴로 바꿈 |
| B4 | 강제 청산 가격은 맞지만 S6, F6, 문장이 건너뛰는 판단을 잘못 적었다: `DATA_GAP`은 뒤에 관찰된 봉이 있어야 한다, 끝쪽 빠짐은 `finalize`다, 건너뜀은 다음 봉이 필요한 주문에만 해당한다, `HOLD`, `None`, `no_position`, `pyramiding_disabled`가 먼저다, 사유는 broker 뒤에 Engine이 붙인다, T13은 수수료가 0이고 빈 봉의 정확한 slippage 가격을 보지 않는다 | `engine.py` 574~585행, 703~715행, 943~1009행, 1062~1111행, 759~794행. 수수료와 slippage의 정확한 값은 `review_probe.py` C로 확인(`END_OF_DATA`는 DECISION 없음도 확인) | 수용. **설계의 오류**: 첫 판 V20과 문장의 "마지막 봉의 판단은 건너뛴다"가 너무 넓었고, 빈 봉의 조건과 사유를 붙이는 주체를 빠뜨렸다 | V20, V21, S6과 F6 다시 그림(F6-g, F6-h 추가), 5.2절 문장, T13에 수수료 0.0004, 정확한 체결가, 수수료, slippage, DECISION 없음, (마) 끝쪽 빠짐, M21 추가 |
| B5 | 선택 함수에 처리하지 않은 오류가 있고 strict mypy를 지나지 못한다: `"1000000000d"`가 `OverflowError`, `min(..., key=producible_width)`의 key가 `None`을 돌려줌, 섞인 선언 시험이 없음 | `candles.py` 28~37행, 명령으로 `OverflowError` 두 경우 확인(V27), `base.py` 125~133행(문자열 검사 없음) | 수용. **설계의 오류**: 첫 판 의사 코드가 `ValueError`만 받았고 `None`을 비교하는 key를 썼다 | D2, F2-d, 3.3절 의사 코드(길이와 표기를 함께 들고 다님), F1 다시 그림(F1-d), T1에 섞인 선언, M22 추가 |
| B6 | 일봉 겹침이 표기에 달려 있다(`24h`, `1440m`), T7은 Engine 경로를 보지 못한다, T6의 `passed`는 낡은 N을 허용한다 | `engine.py` 2035~2036행(표시 검사), 1930~1952행, 2148~2159행. `review_probe.py` F(1d N이 경로의 N, 별도 계열과 값이 다름), G(표시를 바꾼 `24h` 시제품), E(4h N 시각) | 수용. **설계의 오류**: 첫 판 D6이 `"1d"` 표기만 다뤘고, T7이 feed만 불렀으며(F4가 `"1d"`에 `_candles`를 먼저 내므로 생성자 안의 별도 계열을 가르지 못함), T6이 N의 출처를 보지 않았다. 하루 길이 표기의 동작은 "표시만 `1d`인 경로"로 정했다 | D6, F3, 3.3절 의사 코드, V28, V32, T6에 N 시각, T7에 세 표기와 1d Engine 한 번 실행, N6 고침, M24 추가 |
| B7 | T3과 T4가 1h 보존 약속을 열어 둔다: T4는 같은 결과를 두 인자로 넘겨 둘째 실행을 보지 못한다, T3은 실제 실행의 설정과 feed를 보지 않는다, 실행 안에서 더한 앞쪽 봉은 Evidence 스냅샷 범위 밖이라 둘 다 놓친다 | `synthetic_dry_run.py` 426~446행, `engine.py` 2501~2509행(스냅샷 시작이 preload), 기존 `test_synthetic_dry_run.py` 45행. `t4_boundary_probe.py`로 Engine 경계 기록이 HEAD에서 두 실행 모두 T3 해시와 같음을 확인(V30) | 수용. **설계의 오류**: 첫 판 T4가 `_read_report(id, mode, r, r)`로 둘째 실행을 고정하지 않았다 | H1, H2, T3 범위 문장, T4를 실제 `dry_run`과 Engine 경계의 설정, feed 계열, 시계 봉 비교로 다시 씀, 6.2절 기록 규칙, M26, M27 추가 |
| B8 | 표가 경로와 가드를 더 남긴다: 1m 실행이 없다, S3의 다른 시간대 오류가 Engine과 단계 6으로 퍼지는지 보지 않는다, 1m 실행은 `candles("1m")`을 따로 부르지 않는다, F4의 안쪽 자르기가 없다, F3-d가 표에만 있다, `TMPDIR`만 바꾸면 Python이 캐시한 위치를 못 본다 | `engine.py` 2202~2203행, `_record_source_snapshots` 2528~2529행, `synthetic_dry_run.py` 440행, `tempfile.gettempdir`의 캐시(V31). `review_probe.py` D와 `feed_calls_probe.py`로 1m 실행, 요청 수, `LookupError` 전파를 확인(V29), 안쪽 자르기의 개수는 시제품으로 확인 | 수용. **설계의 오류**: 첫 판 S3이 1m 실행의 분기를 빠뜨렸고, T2가 `TMPDIR`에 기댔으며, F3-d를 8.1절에만 적고 T8 본문에 넣지 않았다 | S3 다시 그림(1m 분기, 하루 길이, 전파), T2의 디렉터리 기록, T8에 안쪽 자르기와 F3-d와 1m 경로, 새 T14(1m)와 T15(전파), F4-f, M23, M25 추가 |
| B9 | T4가 무관한 전략을 더할 때 진단 시험 수정을 요구한다 | 작성 규범 6.1절(1527행~, 파일과 등록만으로 더함), `test_engine_and_harness.py` 3889행 부근의 Evidence 골든이 배포 전략과 fixture를 떼어 둔 관례 | 수용. **설계의 오류**: 첫 판 T4의 "표에 없는 1h 선언 배포 전략이 없음" 단언 | D12, 0.2절의 기준 일곱 전략 정의, T4가 글자 그대로의 12쌍만 고정 |
| NB1 | 산술: 일봉은 하루에 `uniform` 네 번, 2d 경로는 1분봉 1,612,800개. 5h도 epoch 격자에 맞출 수 있고, 하루를 나누는 규칙이 보장하는 것은 UTC 자정이 격자를 공유하는 것. `_funding_price`는 경계마다 선형 | `synthetic_dry_run.py` 127~138행(네 번), 560 × 2,880 = 1,612,800, `candles.py` 113~116행, `engine.py` 1915~1928행 | 수용. **설계의 오류**: 첫 판 V4의 "다섯 번", D2의 "241만 개 이상", D2의 이유 문장, 3.4절의 비용 서술 | V4, D2, 3.4절 |
| NB2 | UML이 실제 인터페이스를 빠뜨렸다: `SyntheticFeed`는 `DataFeed` ABC의 하위 클래스, `source_candles`는 Engine의 `_SourceOrigin` Protocol이고 1분봉의 범위 부분을 돌려줌, `walk_triggers(position, subcandles)`, `_apply_fill`, `run_strategy`의 `run_name`, `stage_dry_run`의 선택 인자는 keyword-only, S1에 실제 명령줄 호출자와 둘째 실행의 `run_name` | `synthetic_dry_run.py` 175행, `engine.py` 215~223행, 741~757행, 1305~1312행, `author_check.py` 137~144행, 359~412행 | 수용. **설계의 오류**: 첫 판 클래스 다이어그램의 실현 관계(`<|..`)와 시그니처, S1의 호출자 | 4.1절(상속, Protocol, `*` 표기, `check`, `main`, `match`), S1에 두 명령줄과 `run_name`, 임시 디렉터리 |
| NB3 | 기준 서술을 좁혀라: V8의 epoch 경계에는 참조 심볼 예외가 있다, N2의 오류 서술에는 1m과 1d 예외가 있다, D9의 호환은 표준 1h 전체 경로에만 해당한다(앞 320봉이면 60봉 대 70봉), 단계 6은 mode 검사를 지난 mode에만 `dry-run-error`를 낸다 | `engine.py` 2578~2622행, `synthetic_dry_run.py` 183~194행, D5의 기본값 계산(앞 320봉의 끝은 `BASE`라 60봉), `author_check.py` 160~188행 | 수용. **설계의 오류**: 네 서술 모두 첫 판이 넓게 적었다 | V5, V8, V14, D7, D9, N2, S2, T9 |
| NB4 | 파괴 표를 조여라: T5는 후보가 하나라 M2를 T1만 가른다, M17은 시가만 바꾸면 잘못된 봉이라 가격 전에 실패한다, M18은 관련 없는 시험 이름을 잡지 못한다 | `types/candle.py` 45~53행(고가 검사), `test_core_lib_capabilities.py` 49~63행(존재만 봄) | 수용. **설계의 오류**: 첫 판 M2, M17, M18의 대응 | M2 대응 고침, M17을 네 값 모두로, M18을 M28a~M28c로 나눔(관련 없는 이름은 "시험 없음"으로 기록) |
| NB5 | Q6은 추적되지 않는 파일을 보지 못한다(이 설계 문서 자체가 추적되지 않았다) | `.claude/HARNESS.md`의 기준선 규칙(`git status --porcelain --untracked-files=all`), 지금 `git status`에 `??` 두 항목 | 수용. **설계의 오류**: 첫 판 Q6의 `git diff --name-only HEAD` | Q6, H5, 10절 |
| N5 | skill은 고치지 않는다는 판단은 유지하되 이유를 고쳐라: skill은 명령을 정하고, 차이 기록표의 id 인용 방식은 작성 규범이 정한다 | `SKILL.md` 15~28행, 66~75행, `strategy-authoring-contract.md` 1807~1818행, `facts.py` 100~107행 | 수용. 판단(SKILL.md 그대로)은 유지. **설계의 오류**: 첫 판 N5와 V23이 "둘 다 facts 명령으로 읽는다"고 적었다 | V23, N5 |

**확인 검토(Codex `gpt-6.2-sol` xhigh, 둘째 판 대상, `<S>/codex-design2.txt`).** B2, B3, B5, B6, B7, B9는 해소로 판정되었다. 남은 항목과 새
항목을 코드로 확인하고 모두 수용했다.

| # | 지적 | 코드 확인 | 판정 | 바뀐 것 |
|---|---|---|---|---|
| B1 재지적 | 능력 문장이 여전히 "정책이 손절과 목표를 계획한다"고 적어, 목표가가 없는 `turtle`과 `signal-exit-atr`를 덮지 못한다 | `turtle.py` 112행, `signal_exit_atr.py` 125행 `take_profit=None` | 수용. **설계의 오류**: 둘째 판 문장 첫 구절 | 5.2절 문장을 "손절, 그리고 계획할 때는 목표"로 |
| B4 재지적 | 빈 봉 조건을 "다음 봉의 open이 그 봉의 close가 아니다"라고 가격 용어로 적었다. Engine은 다음 봉의 `open_time`과 이 봉의 `close_time`을 비교한다 | `engine.py` 580~583행 `next_candle.open_time != candle.close_time` | 수용. **설계의 오류**: 둘째 판 문장 | 5.2절 `exit.forced_close_at_last_close` 문장을 `open_time`과 `close_time`으로 |
| B8 재지적 | S3이 지원하지 않는 series 요청을 1분봉과 원천 읽기 뒤에 그렸다. 실제로는 `_load_histories`가 필요한 계열을 키마다 한 번씩 요청하고, 거기서 난 `LookupError`가 뒤의 읽기를 막는다(셋째 확인에서 더 좁힘, 아래 행) | `engine.py` 486~487행(`_warmups_by_stream`, `_load_histories`), 1933~1951행(키 순서: 실행 계열, 선언 series, 정책 요구), 2016~2025행(`_read_histories`가 그 순서로 읽음), 510행(1분봉), 570행(원천). Codex의 probe가 두 mode 모두 `1h` 다음 바로 `4h`를 관찰 | 수용. **설계의 오류**: 둘째 판 S3의 순서. T15는 예외 종류, 문장, 단계 6의 발견만 단언하고 순서를 단언하지 않으므로 그대로 맞는다 | S3을 읽는 순서대로 다시 그림(실행 계열, 선언 series와 그 오류, Turtle 일봉, 그다음 1분봉과 원천) |
| 새 Blocking | 보호 가격 문장이 수량을 늘 정책의 계획 수량이라고 적었다. `manual`은 `pct` sizing도 받고, 그때 Engine은 현금, `position_size_pct`, 신호 가격으로 수량을 계산한다(Codex probe: 계획 10, 요청 5) | `engine.py` `_size` 1138~1155행, `config/run_config.py` 383~385행, 503~516행(`pct`는 `turtle`과 함께 쓸 수 없음) | 수용. **설계의 오류**: 둘째 판 문장, V16, S4가 sizing 방식을 구별하지 않았다. 보호 가격(손절, 목표)은 sizing 방식과 무관하게 계획 값이라 항목의 값과 T11은 바뀌지 않는다(T11은 `_config()`의 `risk_based`) | 5.2절 문장에 `risk_based`와 `pct`의 구별, V16, S4에 `_size`의 두 분기 |
| 셋째 확인 1 | S3이 실패가 "어떤 1m 읽기보다 먼저" 난다고 적었다. Codex probe에서 요청은 `1h`, `1m`, `4h` 순서였고 `4h`에서 `LookupError`가 났다. 이 순서 자체는 보장이 아니다(넷째 확인, 아래 행) | `engine.py` 1933~1951행(실행 계열, `_indicator_specs` 순서의 선언 series, 정책 요구), 2016행~ `_read_histories`(그 순서로 읽음), 510행, 570행. Codex probe가 `1h`, `1m`, `4h` 순서를 관찰 | 수용. **설계의 오류**: 둘째 판 고침의 S3 문장("before any 1m or origin read")과 그 근거로 쓴 B8 재지적 행. T14(1m 경로에서 실행마다 `candles("1m")` 한 번)와 T15(4h만 더한 변형, 예외 종류와 문장과 발견만 단언)는 순서를 단언하지 않으므로 그대로 맞는다 | S3에 앞서 선언된 1m, 1d series 읽기를 더하고 오류가 막는 읽기를 정확히 적음, B8 재지적 행 고침 |
| 셋째 확인 2 | sizing 문장이 체결 때의 위험 예산 줄이기가 두 sizing 방식 모두에 적용되는 것처럼 적었다. Engine은 체결 때 위험 예산을 `risk_based` 진입에만 주고, 가용 마진은 두 방식 모두를 제한한다 | `engine.py` `_risk_budget` 3053~3059행(`sizing_method != "risk_based"`이면 `None`), `step_open` 635~642행(`risk_budget=self._risk_budget(pending)`, `available_margin=self._cash`) | 수용. **설계의 오류**: 둘째 판 고침의 5.2절 문장("Either way ... the risk budget or the available margin"), V16, S4 | 5.2절 문장, V16, S4의 `configure_execution`과 matcher 설명에 두 제한의 적용 범위를 구별 |
| 넷째 확인 1 | 셋째 고침의 S3이 선언 series를 "선언 순서"로, 1m과 1d를 지원하지 않는 시간대보다 앞에 오는 것처럼 그렸다. Engine은 해석된 spec 순서(registry 순서로 정렬하고 중복을 뺀 것)로 읽는다 | `core_lib/series_resolution.py` 170~188행(`resolved.sort`, 중복 제거), `engine.py` 1930~1952행(`_warmups_by_stream`), 2016~2025행(`_read_histories`가 키 순서로 읽음) | 수용. **설계의 오류**: 셋째 고침의 S3과 "셋째 확인 1" 행이 특정 읽기 순서를 주장했다. 이제 S3은 필요한 `(symbol, timeframe)` 계열을 해석된 spec 순서로 한 번씩 요청하고, 지원하지 않는 시간대 요청이 어디서 오든 그 자리에서 `LookupError`를 내며 그 뒤의 읽기는 건너뛴다는 것만 적는다. 1m, 1d, 4h 사이의 순서는 주장하지 않는다. T14와 T15는 순서를 단언하지 않는다(T14는 1m 경로에서 실행마다 `candles("1m")` 한 번, T15는 예외 종류, 문장, 발견만) | S3의 읽기 부분을 키마다 한 번 도는 반복으로 다시 그림 |
| 넷째 확인 2 | S3이 실행 시간대가 `1d`가 아니면 Turtle `1d`를 늘 따로 읽는 것처럼 그렸다. 전략이 이미 `1d` series를 선언했으면 Turtle 요구와 같은 키로 합쳐져 한 번 읽힌다 | `engine.py` 1933~1951행(같은 키는 `max`로 합침). Codex probe가 그 경우 `1h`, `1d`를 한 번씩 관찰 | 수용. **설계의 오류**: 셋째 고침의 S3 Turtle 분기 | S3의 첫 Note에 같은 키의 합침(Turtle 요구, 선언된 1d series, 1d 경로)을 적음 |

**코드 리뷰(Codex `gpt-6.2-sol`, 커밋 `86653db`, `<S>/codex-code.txt` 마지막 절).** Blocking 3건과 Non-blocking 1건을 코드로 확인하고 모두
수용했다. Engine과 matcher는 바꾸지 않았고 능력 문장, 시험, 이 문서만 고쳤다.

| # | 지적 | 코드 확인 | 판정 | 바뀐 것 |
|---|---|---|---|---|
| B1 | 보호 가격 문장이 체결 때의 위험 예산 줄이기가 무엇을 덮는지 넓게 적었다. matcher는 판단 가격에서 손절까지의 거리로 수량을 줄이고 Engine은 원래 손절을 유지하므로, 진입 갭이 있으면 손실이 위험 예산을 넘을 수 있다 | `matcher.py` `recompute_qty_and_stop`(`stop_distance = abs(order.price − order.stop_price)`, `risk_budget / stop_distance`), `engine.py` 1432~1441행(계획 손절 유지) | 수용. **설계의 오류**: 5.2절 문장이 거리의 기준을 적지 않았다 | 5.2절 문장(거리의 기준, 갭에서 예산을 넘을 수 있음), T11의 `gross_pnl` −120 단언 |
| B2 | T11이 판단의 `reference_price`와 판단 봉 종가를 같게 두어, 종가로 다시 잡는 Engine 변경을 잡지 못한다 | `base.py` 293행, `engine.py` `_managed_signal`(판단의 `reference_price`를 정책에 넘김) | 수용. **설계의 오류**: T11 fixture | T11이 `reference_price` 102.0(종가 100, 다음 시가 104와 다름)을 쓰고 손절 92, 목표 122와 202를 단언 |
| B3 | 강제 청산 문장이 `DATA_GAP`을 그 봉에 열려 있던 포지션 모두에 적용되는 것처럼 적었다. Engine은 그 봉의 보호 가격 검사를 먼저 처리하고 남은 포지션만 닫는다 | `engine.py` 574~585행(`step_open`, `step_close` 뒤에 빈 봉 검사), `_close_at_data_gap` 1062~1068행(포지션이 없으면 반환) | 수용. **설계의 오류**: 5.2절 문장 | 5.2절 문장("그 봉을 처리한 뒤에도 열려 있는 포지션"), T13 (바) |
| NB1 | T4가 둘째 실행의 해시를 `hashes_match`로만 본다 | `synthetic_dry_run.py` `_read_report` | 수용 | T4가 Engine 경계에서 두 `RunResult.evidence_hash`를 모아 표 G와 비교 |

**확인 검토(Codex `gpt-6.2-sol`, 커밋 `12dfe8c`, `<S>/codex-code2.txt`).** 새 Blocking 1건을 코드로 확인하고 수용했다.

| # | 지적 | 코드 확인 | 판정 | 바뀐 것 |
|---|---|---|---|---|
| B4 | 보호 가격 문장이 체결가가 판단 가격보다 손절에서 멀면 손실이 **언제나** 위험 예산을 넘는다고 적었다. 가용 마진이 수량을 더 줄일 수 있으므로 넘을 **수** 있을 뿐이다(Codex 실행: 판단 가격 103.80, 체결 104, 손절 103.30, 예산 100에 손실 67.31) | `matcher.py` `recompute_qty_and_stop`(위험 예산 뒤에 `_affordable_entry_quantity`로 다시 줄임) | 수용. **설계의 오류**: B1을 고친 문장 | 5.2절 문장과 `capabilities.py`를 "can lose more than"으로, B1 행의 서술. T11의 −120은 그 fixture의 값이라 그대로 둠 |

**11절 설계 검토(Codex `gpt-6.2-sol`, HEAD `b363a69`, `<S>/codex-w.txt` 마지막 절).** Blocking 6건과 Non-blocking 2건을 코드와
probe로 확인하고 모두 수용했다. 고치는 방향은 문장을 늘리는 대신 시험이 지키지 못하는 주장을 빼는 것이다.

| # | 지적 | 코드 확인 | 판정 | 바뀐 것 |
|---|---|---|---|---|
| W-B1 | 문장이 "전략의 `candles`가 그 봉들로 시작한다"를 모든 계열에 적용했다. `_confirmed`는 실행 계열에서만 시작하고, 실시간 signal-service는 다른 시간대 series를 반환된 이력 전체로 seed한다 | `engine.py` `preload` 587~623행(589행), `signal_service/application/service.py` 252~273행 | 수용. **설계의 오류**: 첫 판 문장이 계열과 경로를 가리지 않았다 | 문장을 "In a backtest"와 실행 시간대로 한정(D15, N13) |
| W-B2 | "the only ways" 구절이 정책 요구의 `min_history`(Turtle `n_period` 포함)를 빠뜨렸고, T16 (사)는 두 입력의 거부만 보여 다른 방법이 없다는 전칭을 증명하지 않는다 | `engine.py` `_warmups_by_stream` 1942~1951행, `turtle.py` 58~65행, `series/__init__.py` 18~40행 | 수용. **설계의 오류**: 첫 판 문장의 "only ways" | 전칭을 빼고 "선언과 실행 설정에 warm-up 설정이 없다"만 남김(T16 (사)가 관찰) |
| W-B3 | 차이가 봉마다 줄어든다는 말과 창 series가 반올림까지 같다는 말을 시험이 지키지 못한다. 인공 4h 경로에서 RSI 차이는 둘째 봉에서 0.00684에서 0.01202로 커진다 | `momentum.py` `_RSIValueState.update` 112~124행(두 평균의 비율), `warmup_probe4.py` 재실행으로 0.012020744을 확인 | 수용. **설계의 오류**: 첫 판 문장, F7-i, F7-j, V44 | 두 주장을 문장과 F7에서 뺌, V44에 증가를 적음, T16 (가)의 ATR 줄어듦 단언을 뺌 |
| W-B4 | 다른 시간대 series의 seed 분기를 가르는 시험이 없다. 자기 `min_history`만큼 seed하는 파괴가 기존 다중 시간대 시험과 T16 (마)를 모두 지난다 | `engine.py` 608~620행, 기존 `_multi_timeframe_candles`(4h 후보 9봉, EMA(9) 요구 9) | 수용. **설계의 오류**: 첫 판 11.8절 표가 기존 다중 시간대 시험이 이 분기를 본다고 적었다 | 시험을 더하는 대신 항목에서 다른 시간대 series의 주장을 뺌(N13), M33을 유효하지 않은 파괴로 기록 |
| W-B5 | T16이 `candles`의 길이만 보아, 가장 오래된 51봉으로 시작하는 파괴가 지난다 | `engine.py` 589행, 689행, 694행 | 수용. **설계의 오류**: 첫 판 T16 (가), (나) | T16이 `candles`의 `open_time` 목록을 남긴 마지막 봉과 평가 봉과 비교, M38 추가 |
| W-B6 | M33은 기준 심볼 계열의 수만 가른다. 참조 심볼 계열의 수를 쓰는 파괴는 그 수가 paired spec의 `min_history`와 같아 지난다 | `engine.py` `_warmups_by_stream` 1937~1941행, `_prepare_paired_histories` 2080행, V42의 기록(ETH 4h 2) | 수용. **설계의 오류**: 첫 판 (마)와 M33 | paired 주장과 (마)를 빼고 M33을 유효하지 않은 파괴로 기록(N13) |
| W-NB1 | V37이 Turtle 분기에서 다시 읽는다고 적었으나 `_turtle_n_from_daily`는 이미 읽은 일봉을 다시 쓴다. 하한 계산에는 기존 시험이 있다 | `engine.py` 2138~2144행, 2148~2159행, `test_trade_money_golden.py` 514행 부근 | 수용. **설계의 오류**: 첫 판 V37 | V37 |
| W-NB2 | 320봉 상한은 실행 경로에만 해당한다(일봉은 별도 60봉). V44의 번호는 0부터다. T16의 무결성 문장이 run을 넷이라고 적었다(다섯) | `synthetic_dry_run.py` `SyntheticFeed.candles`, `warmup_probe4.py` | 수용. **설계의 오류**: 세 서술 | 11.2절 끝 문단, V44, T16 |

**11절 확인 검토(Codex `gpt-6.2-sol`, `<S>/codex-w2.txt`).** 두 건을 코드로 확인하고 수용했다.

| # | 지적 | 코드 확인 | 판정 | 바뀐 것 |
|---|---|---|---|---|
| W2-1 | W-B5를 고친 T16은 `candles`의 `open_time` 목록을 단언하는데 fixture 설명은 전략이 `candles`의 길이만 기록한다고 적었다 | 11.6절의 `_warmup_strategy` 설명 | 수용. **설계의 오류**: W-B5를 고칠 때 fixture 설명을 함께 고치지 않았다 | `_warmup_strategy`가 `[candle.open_time for candle in market_data["candles"]]`을 기록 |
| W2-2 | "Every series on the run's timeframe"은 실행 시간대의 paired series도 덮는데, paired series는 자기 `min_history`만큼의 짝으로 seed된다 | `engine.py` `preload` 596~607행, `_prepare_paired_histories` 2080행 | 수용. **설계의 오류**: 첫 고침의 문장이 paired series를 범위에서 빼지 않았다 | 11.5절 문장을 "other than a paired series, which is computed from two symbols"로, D15를 "paired가 아닌 series"로 |
| W3-1 | 문장의 "an earlier bar is not used"가 범위 없이 남아, 남긴 봉보다 오래된 짝으로 seed될 수 있는 paired series까지 덮었다(`<S>/codex-w3.txt`) | `engine.py` `_prepare_paired_histories` 2068~2080행(짝은 잘라내지 않은 `histories`에서 만들고 자기 `min_history`만큼 남김) | 수용. **설계의 오류**: W2-2를 고칠 때 같은 문장의 이 구절을 함께 좁히지 않았다 | 11.5절 문장을 "neither those series nor that list uses an earlier bar"로, D15와 F7-c를 같은 범위로 |
