# 이슈 #65 설계: 볼린저 밴드 돌파(50, 1σ) 지표를 계산 표준에 넣고 registry에 등록한다

- 이슈: GitHub issue #65 `[08] 볼린저 밴드 돌파(50, 1σ) 지표를 계산 표준에 넣고 registry에 등록한다`
- 브랜치: `feat/issue-65-bollinger-breakout-indicator`
- 단계: 2(설계) 둘째 판. 첫 판은 2026-12-08 Opus 5.5 high로 썼고, 둘째 판은 같은 날 money-path 재분류 뒤 Opus 5.5 xhigh로
  Codex 설계 검토(Blocking 8건, Non-blocking 3건)를 반영해 다시 썼다(11.1절). 같은 날 Codex 확인에서 남은 지적 2와 Non-blocking 셋을
  반영했고(11.2절), 이어진 두 확인의 지적을 반영했다(11.3절, 11.4절). 줄 번호는 모두 HEAD `1165f11`(`main`과 같음) 기준이며,
  인용은 파일 이름과 함수 이름을 먼저 쓴다.
- 근거: issue #65 본문의 정의 표(권위 있는 정의), issue #64의 마지막 댓글(2026-12-08 결정 기록), `.claude/OBJECTIVE.md`.
- `<S>`는 이 단계의 scratch 디렉터리
  `/private/tmp/claude-501/-Users-vincent-Projects-trading-system-v2/c0c2aa6c-d3bc-48fb-b3a8-db382194c124/scratchpad`다.
  아래 파일은 모두 `<S>/proto/`에 있다. probe 결과는 **관찰**이고 시험이 주는 **보장**이 아니다. 보장은 6절의 시험이 만든다.
  scratch가 지워지면 Q7과 Q11의 기준 파일은 `main`에서 같은 명령으로 다시 만든다.

| 파일 | 하는 일 | 출력 |
|---|---|---|
| `proto_breakout.py` | 이 설계의 함수와 상태 클래스를 scratch에 옮긴 시제품 | 모듈 |
| `probe.py` | 시제품을 연구 코드와 HEAD의 core-lib에 대어 봄 | `probe.out` |
| `golden_probe.py` | 6.2절의 손계산 표 A, A', C, G, P, H와 매개변수 오류, 빈 입력, registry 배치 경계 | `golden.out` |
| `mutation_probe.py` | 8.3절의 파괴를 시제품에 넣고 어떤 시험 입력이 잡는지 | `mutation.out` |
| `first_mismatch.py` | M5와 M6이 R1에서 처음 어긋나는 입력, 경로, index, 키 | 화면 |
| `callshape_probe.py` | T8a와 T10의 기대값 | `callshape.out` |
| `flat_probe.py` | 평탄 창의 반올림 잔차, 무한대 종가 | 화면 |
| `v9_probe.py` | V9의 비교 구간과 수 | 화면 |
| `all_mode_probe.py` | **실제 Engine**으로 `all`과 `auto` run의 Evidence를 비교(시험용 메모리 catalog, scratch SQLite) | 화면 |
| `engine_paths_probe.py` | **실제 Engine**으로 NaN과 무한대 종가, 짧은 preload, 다른 시간대 경로의 결과 | 화면 |
| `all_mode_probe2.py`, `all_mode_probe3.py` | **실제 Engine**으로 E1의 추가 단언(카탈로그 요약, `period_returns`, Evidence 해시, `snapshot_seq` 번호, 72시간 평가 구간) | 화면 |
| `e2_probe.py` | **실제 Engine**으로 E2 `ok`의 기대값(`explicit` 선택, 스냅샷 값) | 화면 |
| `payload_keys_probe.py` | **실제 Engine**이 시험용 catalog에 넘기는 run 메타와 요약 payload의 식별·시각 필드 | 화면 |
| `g1_unchanged_probe.py` | **실제 signal-service**로 새 항목이 있는 registry와 없는 registry에서 기존 전략의 저장 신호 비교 | 화면 |
| `g1_probe.py` | **실제 signal-service**로 G1 일곱 경우의 기대값 | 화면 |
| `existing_outputs.py` | 기존 93개 등록 항목의 두 경로 출력 해시(고정 입력 셋) | `existing_outputs_before.txt`(HEAD) |
| `facts_series_before.json` | HEAD의 `python -m trading_plugins.facts series` 출력(41,615바이트, 154항목) | 파일 |

저장소 파일은 이 문서 말고는 읽기만 했다. 어떤 명령도 데이터베이스에 연결하지 않았다.

## 0. 분류와 보존 요구

### 0.1 분류

| 항목 | 판정 | 근거 |
|---|---|---|
| money-path | **예**(2026-12-08 재분류, OBJECTIVE의 기록과 같음) | 바뀌는 제품 코드는 core-lib의 두 파일(C1, C2)뿐이다. 그러나 `indicator_mode = "all"`인 backtest run은 registry의 모든 지표를 계산하므로, 새 항목이 그런 run의 Evidence에 더해진다(0.2절). HARNESS의 정의에서 "what Evidence records"를 바꾸는 변경이므로 money-path다. 주문, 체결, 사이징, 가격, 비용은 어떤 run에서도 바뀌지 않는다(0.3절, 0.4절). 첫 판의 "money-path 아님"은 틀렸다(11절 지적 2). |
| 기계적 changeset | 아님 | 새 지표로 둘지, 출력 구성, warm-up 길이와 값, 같은 값 규칙을 이 설계가 정한다(3절). |
| 바뀌는 판단 | 새 판단 둘, 기존 판단 0 | 추세 방향 판정(F1)과 돌파 판정(F2)이 새로 생긴다. 기존 선택 판단(`all`)은 코드가 바뀌지 않지만 결과 집합에 원소 하나가 더해진다(F5). |
| 시험 범위 | OBJECTIVE의 범위보다 넓다 | core-lib 시험과 연구 대조 시험 말고도 backtest-service, signal-service, trading-plugins의 **시험 파일**에 시험을 더한다(E1, E2, G1, K1). 그 서비스들의 제품 코드는 바뀌지 않는다. 이유는 money-path가 요구하는 보존 증명(E1)과 Codex 지적 3과 7이다(D21). 이 넓힘은 worker가 OBJECTIVE에 반영할지 판단한다. |
| 모델과 effort | 재분류 뒤의 표 | 설계 Opus 5.5 xhigh(이 판), Codex `gpt-6.2-sol` 설계 검토와 코드 리뷰 xhigh, 구현 Opus 5.5 high, QA Haiku 5.5 low, 인수 시험 Opus 5.5 high. |

### 0.2 바뀌는 Evidence: `indicator_mode = "all"`인 backtest run에서만

아래 B1~B7이 바뀌는 Evidence의 **전부**다. `all_mode_probe.py`가 실제 Engine으로 관찰했고(V18), E1이 시험으로 보장한다.
B8은 Evidence가 아니지만 전략 입력이라 함께 적는다.

| # | 기록과 필드 | 바뀌는 방식 | 근거 |
|---|---|---|---|
| B1 | 카탈로그 `backtest_run.resolved_indicators_json`과 Evidence `BACKTEST_RUN_LOCAL.resolved_indicators_json` | 원소 하나 `{"name": "Bollinger Breakout", "params": {"period": 50, "multiplier": 1.0}, "timeframe": <실행 시간대>, "version": "1.0.0"}`가 identifier 순서의 자리에 끼어든다. 기본 registry에서는 `Bollinger Bands(multiplier=2.0,period=20)` 바로 뒤, `CCI(period=20)` 바로 앞(0부터 세어 12번째)이다. 다른 원소와 그 순서는 그대로다. | `series_resolution.py` `resolve_series_specs` 239~254행(`indicators.list()`는 identifier 순), `engine.py` `Engine.run` 524~533행, `Engine._record_local_run` 2465행 |
| B2 | `config_hash`(카탈로그와 `BACKTEST_RUN_LOCAL`) | B1이 해시 입력이라 바뀐다. | `catalog_store.py` `_CONFIG_HASH_FIELDS` 21~45행, `normalized_config_hash` 229~244행, `engine.py` 565행 |
| B3 | `INDICATOR_DEFINITION` | 행 하나가 더해진다. `indicator_key`는 `bollinger_breakout:multiplier=1,period=50@<시간대>`, `impl_version` `1.0.0`, `category` `volatility`, `min_history` 51, `enabled_reason` `all`. 기존 행은 그대로다. | `engine.py` `Engine._record_indicator_definitions` 2247~2278행 |
| B4 | `INDICATOR_SNAPSHOT` | 평가 봉마다 새 키의 행 하나가 더해진다. `snapshot_seq`는 run 전체에 하나인 계수기로 봉마다 resolved 순서대로 매기므로, 첫 평가 봉에서는 새 항목 뒤 순서의 기존 행부터, 둘째 평가 봉부터는 모든 기존 행의 `snapshot_seq`가 밀린다. 기존 행의 `indicator_key`, `feature_ts`, 봉 시각, `value`, `value_json`, `is_warmup`은 그대로다. | `engine.py` `Engine._update_indicators` 2339~2364행, `_sequence` 410~423행 |
| B5 | `TRADE_FEATURE_SNAPSHOT.features_json` | entry, exit, mae, mfe 네 행 모두에 새 키 하나가 더해진다. 기존 키의 값은 그대로다. | `engine.py` 1430행(entry), 1667행(exit), 2427행(mae, mfe), 1689~1702행 |
| B6 | `INTEGRITY_CHECK`의 `deterministic` 행 `detail_json` | 이 행은 B7의 **결과**를 적는다. `current_evidence_hash`가 B7의 새 해시가 된다. 이 행 전체는 해시에서 빠지므로(`HASH_EXCLUDED_ROWS`) B7의 원인이 아니다. 바뀐 코드로 예전 `all` 설정을 다시 돌리면 B2 때문에 같은 `config_hash`의 앞 run이 없어 `status`가 `no_prior_config_run`이 되고 검사는 통과한다. 예전 run과 비교되어 `mismatched`가 되는 일은 없다. | `evidence_sink.py` `BacktestEvidenceSink.finalize` 616~670행, `evidence_schema.py` `HASH_EXCLUDED_ROWS` 94~99행, `catalog_store.py` `determinism_reference` 537행~ |
| B7 | Evidence 해시 | 해시하는 정규화 Evidence(H5)에 B1의 `BACKTEST_RUN_LOCAL.resolved_indicators_json`, B2의 `BACKTEST_RUN_LOCAL.config_hash`, B3, B4, B5가 들어 있어 바뀐다. 바뀐 해시는 `RunResult.evidence_hash`, Engine이 `upsert_summary`에 넘기는 요약 payload의 `evidence_hash` 키, B6의 `current_evidence_hash` 세 곳에 실린다. 요약 payload의 `evidence_hash` 키는 `upsert_summary`가 필수로 요구하지만 `backtest_summary` 표에는 그 열이 없고, 같은 트랜잭션에서 카탈로그 `backtest_run.evidence_hash`에만 저장된다. 요약 payload의 다른 키는 `run_id` 키를 빼면 바뀌지 않고(E1과 V18은 시험용 catalog가 받은 payload를 비교한다), 저장되는 `backtest_summary` 행은 `run_id`와 `computed_at`을 빼면 같다(H4, H5). | `evidence_sink.py` `BacktestEvidenceSink.normalized_bytes` 672행~, `evidence_schema.py` 72~99행, `catalog_store.py` `upsert_summary` 360행~(376행 필수 키, 388행 `backtest_summary`, 396~410행 `backtest_run.evidence_hash`), 카탈로그 SQL 72행(`backtest_run.evidence_hash`), 201~254행(`backtest_summary`, `evidence_hash` 열 없음) |
| B8 | 전략이 받는 `market_data["indicators"]`(Evidence 아님) | 키 하나가 더해진다. 배포된 전략 일곱과 `StrategyAdapter`의 읽기 도우미는 키로만 읽으므로 판단이 바뀌지 않는다(V29). | `engine.py` `Engine.step_close` 699행 |

`all` run에서도 바뀌지 않는 것(관찰 V18, 보장 E1): `warmup_candles`와 `warmup_start`(기본 registry의 최대 `min_history`는
`EMA(period=200)`의 200이고 새 항목은 51), `SOURCE_DATA_SNAPSHOT`, `SIGNAL`, `DECISION`, `EXECUTION`, `TRADE`, `POSITION`,
`PORTFOLIO_PNL`과 그것에서 파생되는 표, `RunResult`의 `metrics`, `decision`, `r_multiples`, `integrity_status`, 기존 series의 값.
기본 registry의 `all` run은 BETA와 CORREL 때문에 `reference_symbol`이 필요하다(`test_engine_and_harness.py` 2293~2295행). 새 항목은
단일 계열이라 이 요구를 바꾸지 않는다.

이미 저장된 Evidence와 카탈로그 행은 고쳐 쓰지 않는다. 달라지는 것은 바뀐 코드로 다시 돌린 run뿐이다. dev 카탈로그에 `all` run이
몇 개 있는지는 이 단계가 데이터베이스를 읽지 않으므로 세지 않았다(N9).

### 0.3 보존 요구

바뀌지 않아야 하는 것이다. 어느 단계에서든 하나라도 바뀌면 그 단계는 멈추고 보고한다(HARNESS의 escalation 규칙).

| # | 대상 | 범위 | 증명 |
|---|---|---|---|
| H1 | 기존 93개 등록 항목의 값 | 모든 입력. 단일 계열 91개는 배치와 상태 두 경로, 짝 계열 BETA와 CORREL은 짝 상태 경로(`make_paired_state`) | 기존 함수와 항목의 삭제 줄 0(Q9), 기존 `REFERENCE`와 parity 시험 통과(Q1), 고정 입력 셋에서 93개 항목의 출력 해시가 변경 전과 같음(Q11, 단일 계열은 두 경로, 짝 계열은 상태 경로를 해시한다) |
| H2 | 기존 시험 결과 | 저장소 전체 | 항목 수만 숫자로 고정한 세 단언(D18)을 빼고 기존 시험의 단언을 고치지 않고 모두 통과(Q1, Q2) |
| H3 | Evidence 골든 값 | `test_trade_money_golden.py`, `test_metrics_golden.py`, 그 밖의 골든 시험 | 고치지 않고 통과(Q1) |
| H4 | 모든 기존 run의 주문, 체결, 사이징, 가격, 비용 | backtest의 `auto`, `explicit`, `all`과 signal-service | `all` run은 B1~B7 밖의 모든 Evidence 행, `RunResult`의 `metrics`, `decision`, `r_multiples`, `period_returns`, `integrity_status`, `run_id`와 `evidence_hash` 키 밖의 요약 payload가 같다. 곧 저장되는 `backtest_summary` 행은 H5의 식별·시각 열(`run_id`, `computed_at`) 밖에서 같고, 요약 payload 때문에 생기는 카탈로그 차이는 `backtest_run.evidence_hash`뿐이다. `backtest_run` 행에서는 그 밖에 run 메타 payload로 쓰이는 `resolved_indicators_json`과 `config_hash`도 바뀐다(B1, B2, `catalog_store.py` `register` 271행~가 `_RUN_INSERT_FIELDS`(46행~)를 넣는다)(E1 첫째 부분). 나머지는 H5. |
| H5 | 새 항목을 해석하지 않는 run의 출력 | backtest: **정규화된 Evidence**(`BacktestEvidenceSink.normalized_bytes`가 만드는 바이트. `FINDING_CLAIM` 표, 모든 표의 `run_id`와 `backtest_run_id` 열, `BACKTEST_RUN_LOCAL`의 `run_seq`, `run_name`, `submitted_money_management_json`, `prereg_json`, `created_at` 열, `INTEGRITY_CHECK`의 `checked_at` 열, `deterministic` 행을 뺀다, `evidence_schema.py` 72~99행)의 바이트, 그 SHA-256인 `evidence_hash`, 아래 식별·시각 열 밖의 `backtest_summary` 열(요약 payload의 `evidence_hash` 키는 `backtest_summary`가 아니라 `backtest_run.evidence_hash`에 저장되며 앞의 `evidence_hash`와 같다), `period_returns`, 그리고 `RunResult`의 `metrics`, `decision`, `r_multiples`, `integrity_status`. 카탈로그는 식별·시각 필드를 빼고 약속한다. 실제 `backtest_run` 행은 `run_id`, `run_seq`, `evidence_path`, 실행 시각 `started_at`, `finished_at`, `created_at`, `evidence_expires_at`을 빼면 같고(다시 돌릴 때 이름을 바꾸면 `run_name`도 다르다), 실제 `backtest_summary` 행은 `run_id`와 `computed_at`을 빼면 같다(`init-scripts/backtest-service/20260724/01-create-backtest-catalog.sql` 32~78행, 201~254행). `period_start`와 `period_end`는 설정에서 나오는 시각이라 같고, `warmup_start`는 첫 preload 봉의 `open_time`(preload가 비면 `None`, `engine.py` 542행)이라 같은 자료와 같은 warm-up 봉 수에서 같다. `RunResult`의 `run_id`와 `evidence_path`도 run마다 달라지므로 약속하지 않는다. E1은 실제 catalog가 아니라 시험용 `_Catalog`가 받는 payload(Engine이 `register`에 넘기는 run 메타와 `upsert_summary`에 넘기는 요약)를 비교하며, 그 payload의 식별·시각 필드는 run 메타의 `run_name`과 요약의 `run_id`뿐이다(`payload_keys_probe.py`). signal-service: 저장하고 내보내는 신호(`PersistedSignal`, `service.py` 498행). | backtest는 E1 둘째 부분, signal-service는 G1 `unchanged`, 그리고 D19(core-lib 판 번호를 올리지 않음). 지금 이런 run은 backtest `auto`와 `explicit`의 모든 설정과 signal-service 전부다(새 항목을 선언한 전략이 없다). |
| H6 | `facts series`의 기존 154개 항목 | 바이트 단위 | Q7 |

바뀌어도 되는 것: 0.2절의 B1~B8뿐이며 `all` run에만 해당한다. E1은 이 집합을 정확히 단언한다. 집합 밖의 차이가 하나라도 있으면
E1이 실패한다.

### 0.4 성공했던 `all` run이 계속 성공하는 근거

1. backtest Engine은 기록할 OHLCV 구간(가장 이른 preload 봉부터 `end`까지의 1분봉, 실행 시간대 봉, 다른 시간대 봉)을
   `canonical_json`으로 직렬화하고, 이 직렬화는 NaN과 무한대를 `ValueError("canonical JSON does not support non-finite numbers")`로
   거부한다. 이 거부는 `preload()`보다 먼저 일어나므로 지표 상태는 유한한 종가만 받는다(V25, E2의 둘째 경우).
2. 유한한 종가를 51개 이상 받은 새 상태는 `warmed_up`이 참이고 다섯 출력이 모두 유한하다. 밴드는 유한한 평균과 음이 아닌 분산의
   제곱근에서 나오고 판정은 −1, 0, +1 중 하나다. 1의 거부는 **출처 값의 NaN과 무한대**만 막는다. 유한한 종가라도 크기가 극단적이면
   이동합이나 이동 분산(Welford 모멘트의 곱)이 float 범위를 넘어 비유한 값이 나올 수 있다. 이것은 현실 가격에서 일어나지 않으므로 이
   논의에서 빼며, 그런 입력에서는 같은 이동합과 분산을 쓰는 기존 항목도 같은 위험을 진다.
3. `all`의 preload는 200봉 이상이라 새 항목의 51봉 요구가 warm-up을 늘리지 않는다.

따라서 새 항목은 성공했던 `all` run을 멈추게 할 수 없다. E1이 성공 경로를, E2가 1의 거부를 시험한다.

## 1. 지금 잘못된 것

| # | 내용 | 근거 |
|---|---|---|
| P1 | 전략은 등록 series마다 판단 봉의 값 하나만 받고 상태를 갖지 못한다. 그래서 "앞 봉 종가가 위쪽 밴드 이하이고 판단 봉 종가가 위쪽 밴드보다 높다"는 돌파와 "중심선이 앞 봉보다 높다"는 추세 방향을 전략이 스스로 판정할 수 없다. | `services/core-lib/core_lib/capabilities.py`의 `series.history_depth`(267~281행, 값 1) |
| P2 | 등록된 `Bollinger Bands`는 기간 20, 배수 2.0 한 조합뿐이고 출력은 `middle`, `upper`, `lower`, `percent_b`, `bandwidth`다. 기간 50, 배수 1.0의 밴드도, 앞 봉 값이 필요한 추세와 돌파 출력도 registry에 없다. | `services/core-lib/core_lib/indicators/specs/volatility.py` 20~45행, V1 |
| P3 | issue #64의 결정(2026-12-08)이 고른 정의 `4h-A-50-G1-D1-X3`의 판정 근거는 연구 코드(`scripts/research/orange/`)에만 있고, 계산 표준(`docs/references/technical_indicators_calc_spec.md`)에는 해당 절이 없다. 등록 항목이 가리킬 절이 없다(`registry.name_does_not_fix_definition`). | V3~V6, `capabilities.py` 551~563행 |

## 2. 확인한 사실

"종류" 열은 코드 읽기(코드), 명령 실행 결과(명령), scratch probe의 관찰(관찰) 중 하나다. 관찰은 시험 보장이 아니다.

| # | 종류 | 확인 내용 | 근거(파일·함수) | 결과 |
|---|---|---|---|---|
| V1 | 코드 | 기존 Bollinger 구현 | `services/core-lib/core_lib/indicators/volatility.py` `bollinger_bands`(102~138행), `BollingerBandsState`(141~207행) | 배치 경로는 `multiplier <= 0.0`이면 `ValueError("multiplier must be positive")`를 먼저 내고, `sma(closes, period)`와 `stdev(closes, period)`로 밴드를 만든다. 둘 중 하나가 NaN이면 다섯 출력이 모두 NaN이다. `sma`와 `stdev`의 `_validate_period`(`primitives.py` 14~18행)는 period가 bool이거나 int가 아니면 `TypeError("period must be int")`, 0 이하면 `ValueError("period must be positive")`를 낸다. 빈 입력이면 매개변수 검사 뒤 `[]`을 돌려준다. 상태 경로는 `SmaState`와 `StdevState`를 쓴다. |
| V2 | 관찰 | 기존 상태는 NaN 종가 뒤에 앞 값을 그대로 돌려준다 | `BollingerBandsState.update` 191~192행; `probe.py` 마지막 단락 | 창 안에 NaN이 있으면 `self.current()`, 곧 이전 봉의 값을 돌려준다. 배치 경로는 같은 자리에서 NaN을 낸다. `random_candles(0)`의 40번 봉 종가를 NaN으로 바꾸면 배치 `middle`은 `nan`, 상태 `middle`은 39번 봉의 값 `100.71903636901283`이다. 이 설계는 기존 항목을 바꾸지 않는다(N3). |
| V3 | 코드, 명령 | `Candle`이 받아들이는 가격 | `services/core-lib/core_lib/types/candle.py` `Candle.validate`(35~68행) | 가격이 float가 아니면 `TypeError("candle prices must be float")`(45~46행)라 정수 OHLC는 거부된다. NaN 종가는 받아들인다(`price <= 0`과 두 high, low 비교가 NaN에서 거짓). 종가가 +∞이고 high도 +∞이면 받아들인다. |
| V4 | 코드 | 연구 코드의 밴드 | `scripts/research/orange/features.py` `build_features`(125~149행), `scripts/research/orange/config.py` 36행 | 계열 A는 core-lib의 `bollinger_bands(candles, period=n, multiplier=BAND1_K)`를 그대로 부르고 `center`, `u1`, `l1`을 꺼낸다. `BAND1_K = 1.0`. 후보는 `to_candles`(55~75행)가 `Bar`의 값을 그대로 넘겨 만든다. |
| V5 | 코드 | 연구 코드의 추세 | `features.py` `trend_colors`(78~89행) | index 0은 `Color.NONE`. index `i ≥ 1`에서 `m[i]`나 `m[i−1]`이 NaN이면 앞 값을 유지한다. 둘 다 있으면 `d = m[i] − m[i−1]`이 양수면 `GREEN`, 음수면 `PURPLE`, 0이면 앞 값 유지. 빈 입력은 `[]`. |
| V6 | 코드 | 연구 코드의 돌파 | `scripts/research/orange/signals.py` `breakout`(57~60행), `finite`(44~54행), `d1_signals`(78~87행) | 롱: `bars[k−1].close <= f.u1[k−1] and bars[k].close > f.u1[k]`. 숏은 아래쪽 거울. NaN 검사는 없고 NaN과의 비교가 거짓이 되어 돌파가 아니다. `d1_signals`와 `d2_signals`는 `k = 1`부터 돌고, `breakout` 위에 `finite`와 추세·게이지 조건(`match`)을 더한다. R1의 대조 대상은 그 걸러진 신호가 아니라 **원래 `breakout` 함수**다(index 0은 0.0). |
| V7 | 관찰 | 시제품이 연구 코드와 같은 값을 내는가 | `probe.py`, `probe.out` | 비교는 정확한 수치 같음이며 NaN은 NaN끼리 같다고 본다. 4시간봉 600개 random walk 넷(seed 1, 2, 3, 2026, `probe.py`의 `random_bars`는 `tests/helpers.py`의 `mk_bars`와 같은 알고리즘): 불일치 0, 위쪽 돌파 25·17·27·25건, 아래쪽 돌파 14·20·21·22건. 정수 값 float 종가 320봉: 불일치 0, 중심선이 앞 봉과 정확히 같은 봉 200개(추세 +1 유지 구간과 −1 유지 구간이 모두 있다). 150번 봉 종가가 NaN인 300봉: 불일치 0, 150~199번 밴드 NaN, 149~200번 추세 −1 유지, 150~200번 돌파 0. 배치와 상태 모두 같다. 이것은 관찰이며 보장은 R1이 한다. |
| V8 | 코드, 관찰 | 배치 경로와 상태 경로가 비트 단위로 같은가 | `primitives.py` `sma`(125~145행)와 `SmaState.update`(353~366행), `stdev`(223~226행)와 `_RollingPopulationStdev`(59~122행, 570행 별칭); `probe.py` | 코드: `sma`와 `SmaState`는 같은 순서로 더하고 빼며, `stdev`는 `StdevState`와 같은 클래스를 만들어 같은 순서로 갱신한다. 관찰: `random_candles(seed)` 600봉, seed 0, 7, 42, 2026에서 다섯 출력의 불일치 0. 기존 parity 시험은 `isclose(rel_tol=1e-12, abs_tol=1e-12)`로 본다(`test_indicator_parity.py` `assert_parity` 148행). 그러니 기존 시험이 보장하는 것은 근사 같음이고, 정확한 같음은 R1(여섯 입력)과 T2~T5, T8a, T12의 같음 단언이 보장한다. |
| V9 | 관찰 | 출발점이 다르면 밴드가 비트 단위로 같지 않다 | `v9_probe.py`: `random_candles(7, 2000)`을 1, 37, 500, 1200번 봉부터 잘라 다시 계산 | 비교 구간은 잘라 낸 계열의 index 50부터다(판정이 처음 가능한 봉). 6,062봉, 밴드 값 18,186개를 비교했다(index 51부터로 잡으면 6,058봉). 세 밴드 값이 모두 비트 단위로 같은 봉은 0개이고 `middle`이 같은 봉도 0개다. `upper` 11개와 `lower` 255개는 우연히 같다. 상대 차이 최대 `2.11e-14`. 추세와 돌파가 다른 봉은 0개다. 이것은 random 계열 하나의 관찰이며, 평탄 구간으로 넘어가는 경우(V24)의 차이를 묶어 주지 못한다. |
| V10 | 관찰 | 시제품의 warm-up | `probe.py` | 기간 50에서 index 0~48은 밴드 NaN, index 0~49는 추세와 돌파 0.0. index 49에서 밴드가 처음 생기지만 앞 봉 밴드가 없어 판정되지 않는다. index 50에서 처음 판정된다. 상태는 50봉 뒤 `warmed_up` 거짓, 51봉 뒤 참. |
| V11 | 관찰 | 손계산 표 | `golden_probe.py`, `golden.out` | 6.2절의 표 A(기간 3), A'(거울), C(NaN 종가, 봉마다의 `warmed_up` 포함), G(기간 50), P(기간 1), H(평탄 전환)를 모두 출력했고 배치와 상태가 모든 봉에서 같다. 첫 판의 `probe.out`에는 표 C와 그 readiness 열이 없었다(11절 Non-blocking 2). |
| V12 | 명령 | registry 항목 수와 집계 | `.venv/bin/python -c ...` | `DEFAULT_REGISTRY.list()` 93개, `REGISTERED_STANDARD_SYSTEMS` 89, follow-up 6개. 새 identifier는 identifier 순서에서 0부터 세어 12번째 자리(`Bollinger Bands(multiplier=2.0,period=20)`와 `CCI(period=20)` 사이)에 들어간다. `min_history` 최댓값은 `EMA(period=200)`의 200이고, 51 이상은 그 밖에 `SMI(long_period=25,period=13,short_period=13,signal_period=3)`(51, 51 이상 중 가장 작음), `KST`(53, 51보다 큰 것 중 가장 작음), `EMA(period=55)`(55), `Connors RSI`(102) 등이 있다. |
| V13 | 명령 | 항목 수를 숫자로 고정한 시험 | `grep -rn` | `services/core-lib/tests/test_indicator_statistics.py` 46행과 `services/core-lib/tests/test_talib_pattern_registry.py` 116행이 `len(DEFAULT_REGISTRY.list()) == 93`, `services/core-lib/tests/test_indicator_registry.py` 167행이 `len(follow_up) == 95 − REGISTERED_STANDARD_SYSTEMS`(160~166행 주석에 "95 systems"). 다른 서비스의 시험에는 지표 개수를 고정한 곳이 없다(`test_integration_postgres_adapters.py` 1393행의 93은 봉 수, `test_evidence_api.py` 166행의 154는 신호 수). |
| V14 | 코드 | 새 항목에 자동으로 걸리는 기존 시험 | `services/core-lib/tests/` 읽기 | `test_indicator_parity.py`의 `test_all_registered_indicators_match_on_long_seeded_random_streams`(186~192행, seed 4개, `isclose` 근사)와 `..._on_flat_streams`(195~197행), `test_min_history_and_seed_warmup`(253~284행); `test_indicator_reference_values.py`의 `test_values_match_an_outside_implementation`(53~64행)와 `test_every_registered_output_is_covered_by_the_outside_comparison`(87~100행); `test_indicator_registry.py`의 78~145행, 194~212행(`test_resolve_enabled_supports_auto_explicit_and_all`과 `test_resolve_specs_is_the_single_descriptor_and_mode_interpreter`의 `all` 단언이 `REGISTERED_IDENTIFIERS`와 같음을 요구), 281~352행; `test_indicator_volatility_no_future_bar.py`의 `test_truncating_the_future_does_not_change_the_present`(38~51행); `test_indicator_volatility_flat_window.py`의 `test_every_volatility_output_stays_finite_on_a_flat_stream`(101~125행, 120번째 봉 뒤의 마지막 값 하나만 본다); `test_core_lib_capabilities.py`의 `test_every_registered_series_names_the_source_of_its_definition`(309~316행, 모든 `pinned_impl`이 비어 있지 않음); `test_talib_pattern_contract.py` 413행(지표 이름이 `pat_`로 시작하지 않음). `test_registry_contains_required_coverage_and_pinned_authority`는 `Bollinger Bands` 말고는 version이 `"1.0.0"`이고 `pinned_impl`에 `technical_indicators_calc_spec.md §`가 있어야 한다(83~85행). |
| V15 | 코드, 명령 | facts `series` | `services/trading-plugins/trading_plugins/facts.py` `series`(110~138행), `_arguments`(725~761행), `_write`(764~765행), `main`(768~780행) | 지표 항목은 `name`, `params`, `min_history`, `kind`, `pinned_impl` 다섯 필드이고, 패턴 항목은 `name`, `params`, `min_history`, `kind`, `version`, `definition_check` 여섯 필드다. 이름은 대소문자까지 정확히 같아야 고른다. 고른 것이 없으면 136행의 검사가 `FactsError("unknown series: ...")`를 낸다. `_arguments`가 payload를 `main`에 돌려주고 `main`이 `_write`(`json.dumps(..., allow_nan=False, ensure_ascii=False, sort_keys=True)`)로 한 줄을 쓴다. `FactsError`면 `{"error": ...}`를 쓰고 1을 돌려준다. 지금 154항목 중 지표 93개. `series "Bollinger breakout"`은 `{"error": "unknown series: Bollinger breakout"}`과 exit 1(명령 실행). 기존 시험 `test_command_line_failure_is_one_json_error_on_stdout`(780~791행)은 `capabilities unknown`만 본다. |
| V16 | 코드 | backtest Engine이 지표 상태를 쓰는 순서 | `services/backtest-service/backtest_service/engine/engine.py` | `Engine.run`(425행~)은 `resolve_series_specs`(453행~)로 고르고, `explicit`이면 전략 필수 series가 빠진 목록을 거부한다. `_warmups_by_stream`(1930~1952행)으로 스트림별 warm-up 봉 수(전략과 해석된 series의 `min_history` 최댓값)를 정하고 `_load_histories`가 모자라면 `insufficient warm-up history: ... requires N, got M`을 낸다. `_prepare_indicator_states`(2083~2091행, 508행에서 호출)가 `make_state()`를 부른다. 그 뒤 run 메타(524~565행), `_record_indicator_definitions`(569행), `_record_source_snapshots`(570행), `preload()`(573행) 순서다. `preload`(587~623행)는 실행 시간대 series에 `seed(preload)`만 하고, 다른 시간대 series에는 `seed(preload[:-1])`, `update(preload[-1])`, `_assert_finite_indicator`를 한 뒤, 둘 다 `warmed_up`이 거짓이면 `ValueError("indicator state did not warm up after required preload")`를 낸다. 평가 봉마다 `_update_indicators`(2280~2365행)는 실행 시간대 series를 `update`하고 `_assert_finite_indicator`로 보며, 다른 시간대는 그 봉의 종가 시각까지 닫힌 봉이 없으면 저장된 값을 다시 쓰고 하나 이상이면 하나씩 `update`하고 본다. `_assert_finite_indicator(value: object, identifier: str, undefined_outputs: tuple[str, ...] = ())`(2368~2390행)는 static이고 `math.isfinite`로 본다. |
| V17 | 코드 | 지표 선택과 값을 담는 Evidence | `engine.py` | `resolved_indicators_json`(524~533행), `config_hash`(565행; 입력은 `catalog_store.py` `_CONFIG_HASH_FIELDS` 21~45행), `INDICATOR_DEFINITION`(2247~2278행), `INDICATOR_SNAPSHOT`(2339~2364행), 전략 입력(699행), 거래 특징(1430행, 1667행, 2427행)과 `TRADE_FEATURE_SNAPSHOT`(1689~1702행). |
| V18 | 관찰 | `indicator_mode = "all"`의 영향 | `all_mode_probe.py`(실제 Engine, `engine_module.DEFAULT_REGISTRY`와 `evidence_sink_module.DEFAULT_REGISTRY`를 작은 registry로 바꿈, 60봉 preload와 `_candles()`의 평가 봉 넷, 거래 하나) | registry `{EMA(period=9), EMA(period=55)}`와 거기에 시제품 항목을 더한 registry로 `all` run 두 번: 카탈로그 run 필드는 `config_hash`와 `resolved_indicators_json`만 다르다(`warmup_candles`는 둘 다 55). Evidence 표는 `BACKTEST_RUN_LOCAL`(`config_hash`, `resolved_indicators_json`, 실행 시각 `created_at`), `INDICATOR_DEFINITION`(2행에서 3행), `INDICATOR_SNAPSHOT`(8행에서 12행, `snapshot_seq` 밀림), `TRADE_FEATURE_SNAPSHOT`(`features_json`), `INTEGRITY_CHECK`(`detail_json`, 실행 시각 `checked_at`)만 다르다. `TRADE`, `EXECUTION`, `POSITION`, `PORTFOLIO_PNL`, `DECISION`, `SIGNAL`은 같고 `metrics`와 `decision`은 `repr`이 같다(`metrics`의 `==`는 NaN 필드 때문에 거짓이라 `repr`로 비교했다). 기본 registry와 기본 registry에 시제품을 더한 registry로 `auto` run 두 번: Evidence 해시가 같고 카탈로그 run 필드가 모두 같다. 둘째 관찰(`all_mode_probe2.py`): `all` 두 run의 Evidence 해시가 다르고, 시험용 catalog가 받은 요약 payload(`_Catalog.summaries`)는 `evidence_hash` 키만 다르며 그 값이 `RunResult.evidence_hash`, `deterministic` 행의 `current_evidence_hash`와 같다. R1의 `snapshot_seq`는 1부터 빈틈없이 이어지고 `(feature_ts, resolved 순서)`로 매겨져 각 평가 봉에서 새 키가 먼저다. R0의 봉 `j`(0부터)의 두 행 `2j+1`, `2j+2`는 R1에서 `3j+2`, `3j+3`이 된다. `auto` 두 run은 요약과 `period_returns`까지 같다. 셋째 관찰(`all_mode_probe3.py`): 평가 구간을 72시간으로 늘리면 `period_returns`가 3개(일별)가 되고 두 `all` run에서 같으며, 요약 payload의 차이는 여전히 `evidence_hash` 키 하나다. 4봉 평가 구간에서는 `period_returns`가 비어 있어 같음 단언이 아무것도 증명하지 못한다. `EMA(period=55)`를 넣은 이유는 D20. 이 저장소의 기존 `all` 시험은 `reference_symbol is required`에서 멈추는 것 하나뿐이다(`test_engine_and_harness.py` 2293~2295행). |
| V19 | 코드 | 연구 시험의 실행 방법 | `scripts/research/pyproject.toml`, `docs/research/orange-approximation-plan.md` 125~126행 | 저장소 루트에서 `.venv/bin/python -m pytest scripts/research/tests -q`를 실행하면 pytest가 `scripts/research/pyproject.toml`을 설정 파일로 찾아 rootdir를 `scripts/research`로 잡고 `pythonpath = ["."]`로 `orange`를 import한다. `core_lib`은 `.venv`에 editable로 설치된 것을 import한다. `pytest services -q`는 이 시험을 모으지 않는다. ruff 규칙은 `B, E, F, I, UP`, 줄 길이 100, mypy는 `orange`, `tests`에 strict. 기준선 `69 passed`. 시험은 `from .helpers import ...`로 도우미를 쓴다. |
| V20 | 명령 | 기준선 | `.venv/bin/python -m pytest services/core-lib/tests -q` | `1615 passed`. |
| V21 | 명령 | 이름 충돌 | 변경 전 목록에 대한 `grep -rniI "bollinger breakout\|bollinger_breakout\|BollingerBreakout"`(services, scripts, docs, apps; 이 설계 문서와 `.claude/OBJECTIVE.md`는 뺌) | 결과 없음. `facts.py` 소스와 능력 값에도 없다. 같은 명령을 이 문서까지 넣어 돌리면 이 문서가 걸린다. |
| V22 | 코드 | 표준 문서의 구조 | `docs/references/technical_indicators_calc_spec.md` | 수록 기준은 "★4 이상, 원저자 실명과 1차 출처"이고 예외는 APO(§2.28) 하나라고 3행에 적혀 있다. §3은 3.1~3.12(마지막 3.12 ACCBANDS, 598~610행). §10 의존성 맵은 1083~1178행이고 `STD --> Bollinger`(1155행)가 있다. §11은 1180~1205행, §3 행은 14개, 합계 95, 대안 집계 여섯 줄(98, 93, 94, 94, 96, 96). §13의 27번 끝 문장이 "APO는 이 명세서에서 1차 출처가 없는 유일한 항목이다". |
| V23 | 관찰 | 다시 `seed`할 때 무엇이 보이는가 | `mutation_probe.py`, `mutation.out` | `_value`를 되돌리지 않는 파괴는 T6a가 잡는다. 두 primitive를 함께 되돌리지 않는 파괴는 첫 판의 T6(네 봉, 모두 10)으로 **잡히지 않는다**. 네 봉이 기간 3의 창을 모두 밀어내 남는 차이가 없기 때문이다. 다시 넣는 봉이 0~4개인 모든 경우를 새 상태와 견주면(T6b) 잡힌다. `SmaState`만 되돌리지 않는 파괴는 T6b로도 잡히지 않는다. 창이 다시 차기 전에는 `StdevState`의 NaN이 밴드를 NaN으로 가리고, 창이 찬 뒤에는 수학적으로 같은 창이라 반올림 잔차만 남기 때문이다. 가격 규모가 크게 다른 이력 뒤에 다시 `seed`하면(T6c) 잔차가 드러난다: `middle` `1.1260000001522712`(새 상태 `1.1260000000000003`). `StdevState`만 되돌리지 않으면 `upper` `1.1334934867551765`(새 상태 `1.1443847763108506`). `_last_close`나 `_prior_middle`만 되돌리지 않는 파괴는 어떤 입력으로도 보이지 않는다(I1). |
| V24 | 관찰 | 평탄 구간으로 넘어간 뒤의 밴드 | `flat_probe.py`, `golden.out` 표 H | 종가 99.0 50개 뒤 100.0 120개에서 130번 봉(창 81~130이 모두 100.0)의 값은 `middle` 100.0, `upper` 100.00000031449571, `lower` 99.99999968550429, 추세 +1, 돌파 0이다. 폭은 `6.289914153967402e-07`이고 99~169번 봉에서 일정하며 그 구간에 돌파는 없다. 같은 봉을 `closes[81:]`부터 새로 계산하면 세 밴드가 모두 100.0이고 추세는 0이다. Welford 모멘트가 앞 이력의 잔차를 나르기 때문이다. random 이력 400개 뒤에 그 마지막 종가를 80봉 반복한 계열에서는 `middle`이 종가와 몇 ulp 다르고 폭이 0인 경우와 아주 작은 양수인 경우가 모두 있었고, 평탄 창 안의 돌파는 0건이었다(관찰이며 보장 아님). |
| V25 | 관찰, 코드 | backtest Engine은 비유한 OHLCV를 지표보다 먼저 거부한다 | `engine_paths_probe.py`(실제 Engine); `engine.py` `Engine._record_source_snapshots`(2501행~), `Engine._record_ohlcv_snapshot`(2680행~, 2709행 `canonical_json`); `evidence_schema.py` `_plain_shortest_float` 848행 | 실행 시간대 preload의 0~59번 중 5, 9, 10, 59번 봉, 평가 봉, 다른 시간대(4h) preload의 끝에서 1, 50, 51번째 봉, 시작 뒤 첫 4h 봉의 종가를 NaN으로 바꾸거나 preload 마지막 봉의 종가와 high를 +∞로 바꾸면 모두 `ValueError: canonical JSON does not support non-finite numbers`로 끝난다. 호출 순서상 `preload()`보다 먼저다. preload가 50봉이면 `insufficient warm-up history: BTCUSDT 1h requires 51, got 50`. 깨끗한 입력에서는 실행 시간대와 4h 모두 성공하고, 4h 값은 4h 봉이 닫히는 실행 봉에서만 바뀐다. |
| V26 | 코드 | signal-service의 경로 | `services/signal-service/signal_service/application/service.py` | `start`(103행~)는 항상 `resolve_series_specs("auto", ...)`(145~152행)로 고른다. 실행 시간대 이력이 `required_warmup + 1`보다 적으면 `insufficient finalized history: requires N+1, got M`(186~193행). `decision_window`의 앞 `required_warmup`봉을 `_confirmed`로 두고(211행) 실행 시간대 series를 `seed(self._confirmed)`(253행)한다. 다른 시간대는 `seed(series_history[:-1])`, `update(series_history[-1])`, `_assert_finite_indicator`(266~271행)를 한다. 그 뒤 `warmed_up`이 거짓이면 `did not warm up`(276~277행). 마지막 봉은 `_process`(278행, 426행~)가 `_advance_non_execution_series`(502행~)로 다른 시간대를 밀고(새 봉이 없으면 저장 값 유지) 실행 시간대 series를 `update`하고 본다. `poll`(304행~)은 새 봉 하나를 `_process`로 넘긴다. `_assert_finite_indicator(value: object, identifier: str)`(833~841행)는 `undefined_outputs` 면제가 없다. 입력 봉의 값이 유한한지 보는 곳은 없다. 그러니 NaN과 무한대 종가가 지표 상태에 닿을 수 있다. |
| V27 | 관찰 | 무한대 종가 | `flat_probe.py` | 55번 봉 종가와 high가 +∞이면 그 봉의 상태 값은 `middle`, `upper`, `lower`가 모두 +∞, 추세 +1, 돌파 0이고 `warmed_up`은 참이다(NaN만 보는 검사라서). 이동합이 무한대이고 Welford 분산은 `sqrt(max(0.0, nan))`로 0이 된다. 그 봉이 창을 벗어나면 이동합이 ∞ − ∞로 NaN이 되어 다시는 값이 나오지 않고 `warmed_up`은 거짓이다. 배치 경로도 같은 값을 낸다. 연구 코드도 같은 `bollinger_bands`를 쓰므로 같다. |
| V28 | 관찰 | 매개변수 오류, 빈 입력, registry 배치 경계 | `golden.out` | 두 경로 모두: period 0은 `ValueError("period must be positive")`, multiplier 0.0은 `ValueError("multiplier must be positive")`, period 1.5와 `True`는 `TypeError("period must be int")`(상태는 `SmaState`가 낸다). 둘 다 틀리면 배치는 multiplier, 상태는 period를 먼저 알린다. `bollinger_breakout([])`는 `[]`. `compute_batch`: 0봉과 50봉은 `ValueError("Bollinger Breakout(multiplier=1.0,period=50) requires 51 candles, got N")`, 51봉은 성공하고 `compute_vectorized`와 같다. `decision_time`을 49번 봉 종가 시각으로 주면 `UnfinalizedCandleError`, `decision_time`이 없으면 마지막 봉 종가 시각을 쓴다(`registry.py` 213~218행). identifier로도 이름으로도 고른다. `"Bollinger breakout"`은 `KeyError("indicator is not registered: Bollinger breakout")`. |
| V29 | 코드 | 전략과 자금관리는 지표를 키로만 읽는다 | `trading_plugins/strategies/` 일곱 파일, `core_lib/strategy/base.py` 229행, 247행, 323~335행; `engine.py` 1256행 | 일곱 전략 모두 `market_data["indicators"]`에서 `series_key_of(...)`로 만든 키를 읽는다. 지표 매핑을 돌며 판단하는 곳은 없다(`base.py` 229행은 매핑을 복사할 뿐이다). 자금관리 정책은 Engine이 라벨로 찾아 준다. |
| V30 | 코드, 명령 | core-lib 판 번호 | `services/core-lib/pyproject.toml` 7행 `version = "0.2.0"`, `core_lib/__init__.py`, `engine.py` 14행, `catalog_store.py` `_CONFIG_HASH_FIELDS` | `core_lib_version`은 `config_hash`의 입력이다. BETA와 CORREL 등록(커밋 `3e65a3e`)은 판 번호를 올리지 않았다. core-lib 자신의 판 번호를 단언하는 시험은 없지만, `test_no_reduplication.py` 247행, 251행, 255행이 backtest-service, signal-service, wallet-service의 의존성 고정 `core-lib==0.2.0`을 단언한다. |
| V31 | 관찰 | 파괴별 검출 | `mutation_probe.py`, `mutation.out`, `first_mismatch.py` | 8.3절 표의 "관찰" 열이 이 출력이다. 첫 판의 예측 중 M1을 R1이 잡는다는 것과 M7을 T4가 잡는다는 것은 틀렸다(11절 지적 8). M5는 R1 `integer-ties`의 index 60, 키 `trend`(기대 1.0, 실제 0.0)에서, M6은 R1 `nan-close`의 index 150, 키 `trend`(기대 −1.0, 실제 0.0)에서 두 경로 모두 처음 어긋난다. |
| V32 | 명령 | 기존 항목 출력의 기준 해시 | `existing_outputs.py`, `existing_outputs_before.txt` | HEAD에서 93줄(항목마다 identifier와 SHA-256). 입력은 `reference_candles()`, `random_candles(0)`, `random_candles(7)`이고 단일 계열은 배치와 상태, 짝 계열은 상태 경로다. 다시 돌려도 바이트 단위로 같다. |
| V33 | 관찰 | E2와 G1의 기대값 | `e2_probe.py`(실제 Engine), `g1_probe.py`(실제 `SignalGenerationService`, 시제품 항목을 넣은 registry를 `indicators=`로 넘김) | E2 `ok`: `enabled_reason`이 `explicit`, 새 키 스냅샷 4행, 값이 `compute_vectorized(preload[-51:] + evaluation)`과 정확히 같다. G1: `ok`는 시작과 `poll` 모두 배치의 마지막 값과 같고, `seed_nan`은 `did not warm up`, `poll_nan`은 `non-finite`, `short`는 `requires 52, got 51`, `aged_nan`은 성공하고 배치와 같으며, 4h의 마지막 봉 NaN은 `non-finite`, 끝에서 51번째 봉 NaN은 `did not warm up`이다. G1 `unchanged`: 새 항목을 선언하지 않는 `_ProbeStrategy`의 저장 신호 2개가 새 항목이 있는 registry와 없는 registry에서 같다(`g1_unchanged_probe.py`). E2의 `nan`과 `short`은 V25. |

## 3. 결정

| # | 결정 | 이유 | 버린 선택지 |
|---|---|---|---|
| D1 | **새 지표로 등록한다.** 기존 `Bollinger Bands` 항목, 그 함수 `bollinger_bands`, 상태 `BollingerBandsState`는 한 글자도 바꾸지 않는다. | 기존 항목의 값과 version이 바뀌지 않아야 한다(H1). 기존 항목에 출력을 더하면 그 항목의 값 형태가 바뀌고 version도 올려야 한다. | 기존 항목에 `trend`, `breakout` 출력 추가. 기존 항목에 (50, 1.0) 조합 추가(같은 이름이 다른 출력 집합을 갖게 됨). |
| D2 | registry 이름은 **`Bollinger Breakout`**, 매개변수는 `{"period": 50, "multiplier": 1.0}` 하나, identifier는 `Bollinger Breakout(multiplier=1.0,period=50)`, series 키는 `bollinger_breakout:multiplier=1,period=50@<시간대>`다. 표준 절 제목은 "볼린저 밴드 돌파"이고 issue의 이름 "볼린저 밴드 돌파(50, 1σ)"는 이 이름과 매개변수 조합을 가리킨다. | 기존 이름이 모두 영어 고유명이다. identifier는 `IndicatorSpec.identifier`(registry.py 86~92행)가 키 이름순으로 만든다. series 키는 V18의 관찰값이다. "오렌지"를 쓰지 않는다. 기간과 배수는 이름이 아니라 매개변수가 표현한다(`series.registration_unit`). | `Bollinger Bands Breakout`(기존 이름과 접두가 같아 헷갈림). 한국어 이름. 이름에 50이나 1σ를 넣기. |
| D3 | 범주는 **`volatility`**, 표준 절은 **§3.13**이다. | 밴드가 §3.10의 Bollinger 밴드 그대로이고 §3이 그 범주다. 범주 volatility에는 미래 봉 시험과 평탄 구간 유한성 시험이 자동으로 걸린다. | `systems`와 §9.8. |
| D4 | 출력은 `dict[str, float]` 하나이고 키 순서는 `middle`, `upper`, `lower`, `trend`, `breakout`이다. `trend`와 `breakout`은 `+1.0`, `−1.0`, `0.0` 셋 중 하나다. 2배 밴드, `%B`, `BandWidth`는 내지 않는다. | `series.value_shapes`의 둘째 형태(`capabilities.py` 257~265행). 부호를 float로 담는 선례는 `SuperTrend`의 `direction`과 `Elder Impulse System`이다. issue #65의 정의 표가 다섯 출력을 정한다. | 추세와 돌파를 다른 series로 나누기. |
| D5 | `trend`: index 0은 0.0. index `t ≥ 1`에서 `middle[t]`나 `middle[t−1]`이 NaN이면 앞 값을 유지하고, 둘 다 있으면 `middle[t] > middle[t−1]`이면 +1.0, `<`이면 −1.0, 같으면 앞 값을 유지한다. 아직 정해지지 않은 동안은 0.0이다. | V5의 연구 코드 그대로다. | NaN일 때 0으로 되돌리기. 같은 값을 0으로 두기. |
| D6 | `breakout`: index 0은 0.0. index `t ≥ 1`에서 `close[t−1] <= upper[t−1]`이고 `close[t] > upper[t]`이면 +1.0, 아니고 `close[t−1] >= lower[t−1]`이고 `close[t] < lower[t]`이면 −1.0, 그 밖에는 0.0이다. 비교식은 연구 코드의 식 그대로이며 Python의 `and`처럼 앞 조건이 거짓이면 뒤 조건을 보지 않는다(F2). NaN이 섞인 비교는 거짓이다. 판정은 **계산된** 밴드 값으로 한다. 수학적으로는 종가가 모두 같은 창에서 σ = 0이고 `upper = lower = middle = 종가`라 돌파가 아니지만, 계산값은 창 앞의 이력이 남긴 반올림 잔차를 가질 수 있다(V24). 그 잔차까지 연구 코드와 같은 산술이다. | V6 그대로다. 앞 봉은 등호 포함, 판단 봉은 엄격 비교다. 계산값에서도 편차가 0 이상이고 반올림이 단조이므로 `upper >= lower`이고 두 조건이 함께 참일 수 없다. 첫 판은 "밴드 폭이 0인 창에서 `upper = lower = middle`"이라고 계산값에 대해 단정했는데, 이것은 계산을 시작부터 평탄한 계열에서만 맞다(11절 지적 1). | 판단 봉에도 등호 포함. 평탄 창을 따로 감지해 폭을 0으로 만들기(연구 코드와 달라지고 parity가 깨짐). |
| D7 | warm-up: `min_history = period + 1 = 51`. 밴드는 index 0~48이 NaN이고 `trend`와 `breakout`은 index 0~49가 0.0이다. 판단에 필요한 값이 모두 있는 첫 봉이 index 50이다. 상태의 `warmed_up`은 `not isnan(_prior_middle) and not isnan(_value["middle"])`이다. NaN만 보고 유한성은 보지 않는다(F4). 유한성은 소비자(Engine, signal-service)가 본다. | V10. 같은 모양의 선례가 `Elder Impulse System`(`elder_impulse_min_history`, systems.py 802~810행)이다. `test_warmed_up_state_agrees_with_declared_min_history`와 `test_min_history_and_seed_warmup`이 50봉에서 거짓, 51봉에서 참을 요구한다. `IndicatorState` Protocol의 `warmed_up`은 "valid value를 낼 만큼 봉을 받았는가"이고 기존 상태들도 NaN으로 판단한다. | `min_history = 50`. warm-up 동안 `trend`, `breakout`을 NaN으로 두기(issue 정의 표와 연구 코드는 0). `warmed_up`에 유한성 검사 더하기(기존 상태들과 뜻이 달라짐). |
| D8 | 비정상 종가: NaN 종가는 그 봉부터 50봉 동안 밴드를 NaN으로 만들고, `trend`는 앞 값을 유지하며, `breakout`은 그 50봉과 다음 한 봉에서 0.0이다. 무한대 종가는 정의역 밖이며 새 상태는 기존 `bollinger_bands`와 연구 코드와 같은 산술을 그대로 따른다(V27). 새 상태에 입력 검사를 더하지 않는다. `undefined_outputs`는 비워 둔다. | backtest Engine에서는 비유한 OHLCV가 지표에 닿기 전에 거부된다(V25). signal-service에서는 닿을 수 있고(V26), 기존 `did not warm up`과 `non-finite` 검사가 세션을 멈춘다. 상태에 검사를 더하면 연구 코드, 배치 경로와 다른 값을 내게 되어 parity가 깨진다. 표준이 밴드를 미정의로 남기는 퇴화 창은 없다. | 밴드에 `undefined_outputs` 선언. 상태에서 비유한 종가를 `ValueError`로 거부(배치 경로와 달라짐). |
| D9 | 배치 함수 `bollinger_breakout`은 `bollinger_bands(candles, period, multiplier)`를 불러 모든 index의 밴드를 얻고, index 0에는 판정 없이 0.0 둘을 두며 index −1을 읽지 않는다. index 1부터 두 판정 함수를 부른다. | 연구 코드와 같은 함수 호출이므로 같은 입력을 같은 첫 봉부터 계산하면 밴드가 비트 단위로 같다(V4, D22). §3.10 구현을 다시 쓰지 않는다. index 0 분기가 index −1을 읽지 않는다는 것의 추세 쪽은 T8b가 보이고, 돌파 쪽은 어떤 입력에서도 결과에 드러나지 않으므로 코드 읽기로 본다(I2). | `sma`와 `stdev`로 밴드를 다시 계산. index 0을 따로 두지 않고 `[t − 1]`을 읽기(기간 1에서 추세가 틀림, M20). |
| D10 | 상태 `BollingerBreakoutState`는 `SmaState`와 `StdevState`를 직접 갖고 밴드를 `bollinger_bands`와 같은 식으로 만든다. `BollingerBandsState`는 쓰지 않는다. | `BollingerBandsState`는 NaN이 든 창에서 앞 값을 돌려주므로(V2) 감싸면 NaN 종가에서 배치 경로와 연구 코드와 달라진다(M11). 두 primitive는 배치 함수와 같은 순서로 계산한다(V8). | `BollingerBandsState` 감싸기. `BollingerBandsState` 고치기(N3). |
| D11 | 두 판정은 모듈 함수 `_bollinger_trend`와 `_bollinger_breakout_direction` 하나씩에만 있고 배치와 상태가 같은 함수를 부른다. 부호 값은 상수 `BOLLINGER_BREAKOUT_UPWARD = 1.0`, `BOLLINGER_BREAKOUT_DOWNWARD = -1.0`, `BOLLINGER_BREAKOUT_NEITHER = 0.0`이다. | 판정이 두 경로에 따로 적히면 한쪽만 고쳐질 수 있다. 같은 방식의 선례가 `systems._impulse`다. | 판정을 두 경로에 각각 적기. |
| D12 | registry 항목: `version="1.0.0"`, `min_history=51`, `category="volatility"`, `required_inputs=()`, `undefined_outputs=()`, `needs_reference_series=False`, `pinned_impl`은 5.1절의 문자열. `SPECS` tuple의 **맨 끝**에 더한다. | V14의 version 규칙. 맨 끝에 더하면 diff가 추가 줄만 된다(Q9). `SPECS` 안의 자리는 `all`의 순서에 영향이 없다. `all`은 identifier 순서로 정렬한다(B1). | 다른 자리에 끼우기. |
| D13 | 구현 코드는 `volatility.py`의 **맨 끝**(`AccelerationBandsState` 뒤)에 더한다. | D12와 같은 이유. | `BollingerBandsState` 바로 뒤. |
| D14 | 외부 대조: `middle`, `upper`, `lower`는 Python 3.12 표준 라이브러리 `statistics.fmean`과 `statistics.pstdev`로 `reference_candles()`의 50종가 창마다 계산한 값을 index 100, 200, 299에서 `REFERENCE`에 고정한다(5.3절). `trend`와 `breakout`은 `UNCOMPARED`에 둔다. 이유 문장은 "판정 규칙은 §3.13이 정의하며, 대조된 밴드에 같은 규칙을 다시 적용하면 규칙을 자기와 견주는 것"이라고 쓰고 **라이브러리에 이 판정이 없다는 주장은 쓰지 않는다.** | TA-Lib 0.7.1, Tulip Indicators 0.4.0, ta 0.11.0은 이 환경에 설치되어 있지 않다(`ModuleNotFoundError`). 그러니 이 단계는 세 라이브러리에 같은 판정이 있는지 확인하지 못했고, 확인하지 못한 주장은 시험할 수 없다(11절 Non-blocking 3). 표준 라이브러리 계산은 이 저장소의 이동합과 Welford 코드와 독립인 정의 그대로의 계산이고, `test_large_price_tiny_variation_stdev_and_bollinger_are_stable`이 이미 `statistics.pstdev`를 기준값으로 쓴다. 시제품과의 상대 차이는 최대 `1.0e-15`(`probe.out`)다. | 다섯 출력 모두 `UNCOMPARED`. 첫 판의 "세 라이브러리 어디에도 없다" 문장. |
| D15 | 연구 코드 대조 시험은 **`scripts/research/tests/test_bollinger_breakout_parity.py`**에 둔다. 합성 자료만 쓰고 데이터베이스에 연결하지 않는다. | `services/`의 시험은 `scripts/research`를 import하지 않아야 한다(OBJECTIVE). 파일 이름에 "orange"를 쓰지 않는다. | `services/core-lib/tests`에 두기. 연구 결과 파일(tsv) 읽기. |
| D16 | core-lib 손계산과 상태 시험은 새 파일 **`services/core-lib/tests/test_indicator_bollinger_breakout.py`**에 둔다(6.2절 T1~T14). | 기존 범주별 시험 파일 관행. | `test_indicator_parity.py`에 더하기. |
| D17 | 표준 문서: §3.13을 새로 쓰고(5.2절), 3행의 수록 기준 예외 문장, §10 의존성 맵, §11 집계, §13에 28번을 고친다(J1~J8). 새 절에는 별점을 매기지 않는다. | 수록 기준에 맞지 않는 항목을 넣으므로 APO처럼 예외로 못박아야 한다. §11은 "본 명세서 수록 지표 수"이므로 수록하면 센다. | §11에서 세지 않기. |
| D18 | §11이 96이 되므로 `test_indicator_registry.py` 167행의 `95`를 `96`으로, 160~166행 주석의 "95"를 "96"으로 바꾸고, `indicator_reference/volatility.py`의 `STANDARD_SYSTEMS`를 14에서 15로 올린다. `test_indicator_statistics.py` 46행과 `test_talib_pattern_registry.py` 116행의 `93`은 `94`로 바꾼다. | 셋 다 항목 수를 숫자로 고정한 시험이고(V13), 값을 고정한 시험이 아니다. Codex도 이 셋 말고 깨지는 기존 시험을 찾지 못했다(검토 보고 끝 단락). | 숫자 고정 시험을 지우거나 registry에서 읽기. |
| D19 | **core-lib 판 번호(`services/core-lib/pyproject.toml`의 `version = "0.2.0"`)를 올리지 않는다.** | `core_lib_version`은 `config_hash` 입력이라(V30) 올리면 새 항목을 쓰지 않는 run까지 모든 run의 `config_hash`가 바뀌어 H5가 깨진다. 앞선 registry 추가(BETA, CORREL)도 올리지 않았다. 또 backtest-service와 signal-service의 `pyproject.toml`(각 11행)이 `core-lib==0.2.0`을 고정하고, `services/core-lib/tests/test_no_reduplication.py` 247행과 251행(wallet-service는 255행)이 그 고정을 단언한다. 판 번호를 올리면 이 고정과 시험도 함께 바꿔야 하므로 이 changeset의 범위를 넘는다. 이 시험은 판 번호 자체가 아니라 하류의 고정 문자열을 보므로, `services/core-lib/pyproject.toml`만 바꾼 경우는 Q10이 diff로 잡는다. | 판 번호 올리기. |
| D20 | 보존 증명 E1은 실제 Engine을 두 번 돌려 비교한다. `all` 부분은 작은 registry `R0 = {EMA(period=9), EMA(period=55)}`와 `R1 = R0 + 등록된 새 항목`을 쓰고, `auto` 부분은 `DEFAULT_REGISTRY`와 거기서 새 항목만 뺀 registry를 쓴다. registry 교체는 기존 `_run_paired_fixture`처럼 `engine_module.DEFAULT_REGISTRY`와 `evidence_sink_module.DEFAULT_REGISTRY`를 `monkeypatch`한다. | 기본 registry 전체로 `all`을 돌리면 BETA와 CORREL 때문에 `reference_symbol`과 짝 계열 자료가 필요하고 시험이 무거워진다. `EMA(period=9)`만 두면 새 항목의 51이 warm-up 최댓값이 되어 `warmup_candles`, `warmup_start`, `SOURCE_DATA_SNAPSHOT` 구간까지 바뀐다(`_warmups_by_stream`). 기본 registry에서는 `EMA(period=200)`이 warm-up을 정하므로 그 변화는 생기지 않는다. `EMA(period=55)`는 새 항목의 51보다 긴 warm-up을 주는 **EMA 중** 가장 작은 기존 항목이다. 기존 항목 전체에서 51 이상인 가장 작은 이력은 `SMI`의 51(`specs/momentum.py` 115행~)이고, 51보다 큰 것 중 가장 작은 이력은 `KST`의 53(263~268행)이다. EMA를 고른 것은 시험 fixture의 `_Strategy`가 이미 `EMA(period=9)`를 선언하고 EMA가 단일 출력이라 비교가 단순하기 때문이며, 55가 51보다 크다는 것만 필요하다. | `EMA(period=9)` 하나와 새 항목(warm-up 변화가 섞여 기본 registry의 영향을 과장함). 기본 registry 전체 `all`(짝 계열 준비가 필요함). |
| D21 | 서비스 시험을 넷 더한다: backtest-service의 E1, E2, signal-service의 G1, trading-plugins의 K1. 모두 각 서비스의 기존 시험 파일 끝에 더하고, 어느 것도 `scripts/research`를 import하지 않는다. | E1은 money-path가 요구하는 보존 증명이다. E2와 G1은 새 항목이 두 서비스의 선택, 시작, 갱신, 거부 경로를 실제로 지나는지 보인다(11절 지적 3). K1은 facts의 없는 이름 경로가 시험되지 않던 것을 막는다(지적 7). backtest-service는 `--import-mode=importlib`라 시험 모듈끼리 import할 수 없으므로 E1과 E2는 도우미가 있는 `test_engine_and_harness.py`에 둔다(conftest.py 9~10행 주석). | 새 시험 파일(도우미를 쓸 수 없음). 서비스 경로를 상태 수준 시험으로만 보이기(서비스 연결을 증명하지 못함). |
| D22 | 정확한 parity는 **같은 순서의 같은 입력을 같은 첫 봉부터** 계산할 때만 약속한다. 출발 봉이 다르면 밴드는 반올림 오차 안에서만 같고, 추세는 같은 값 규칙 때문에 출발 뒤 중심선이 움직이기 전까지 다를 수 있다(V9, V24, T12). | 이동합과 Welford 모멘트가 출발 봉부터 잔차를 나른다. R1은 연구 코드와 core-lib 모두 0번 봉부터 계산하므로 정확한 같음을 요구한다. Engine의 preload 시작과 연구 코드의 캐시 시작은 다르므로 그 둘의 거래 단위 대조는 #69의 몫이다(N6). | 모든 출발점에서 정확한 같음을 약속. |

## 4. 다이어그램

범례: `<<existing>>` 그대로, `<<changed>>` 이 변경이 바꿈, `<<new>>` 이 변경이 더함, `<<research>>` 바꾸지 않는 `scripts/research` 코드.
sequence diagram과 순서도에서는 참여자와 노드 이름 끝에 같은 표시를 괄호로 붙인다. 클래스 다이어그램의 `@property`는 Python
property, `static`은 staticmethod다.

### 4.1 클래스 다이어그램: 제품 코드

```mermaid
classDiagram
    direction LR
    class IndicatorSpec {
        <<existing registry.py 45-110>>
        +name: str
        +params: Mapping[str, IndicatorParam]
        +version: str
        +pinned_impl: str
        +min_history: int
        +category: str
        +required_inputs: tuple[str, ...]
        -_vectorized: Callable[[Sequence[Candle]], IndicatorSeries]
        -_state_factory: Callable[[], Any]
        +needs_reference_series: bool = False
        +undefined_outputs: tuple[str, ...] = empty tuple
        +identifier: str  @property
        +compute_vectorized(candles: Sequence[Candle]) IndicatorSeries
        +make_state() IndicatorState
    }
    class IndicatorRegistry {
        <<existing registry.py 116-264>>
        +get(name: str, params: Mapping[str, IndicatorParam]) IndicatorSpec
        +register(spec: IndicatorSpec) None
        +list() list[IndicatorSpec]
        +specs_for(enabled_set: Collection[str]) list[IndicatorSpec]
        +compute_batch(candles: Sequence[Candle], enabled_set: set[str], *, decision_time: datetime or None = None, available_inputs: Collection[str] = empty tuple) dict[str, IndicatorSeries]
        +resolve_enabled(mode: str, declared: Collection[str], explicit: Collection[str]) set[str]
        +resolve_specs(mode: str, declared: Collection[Mapping], explicit: Collection[Mapping]) list[IndicatorSpec]
    }
    class IndicatorState {
        <<existing Protocol registry.py 21-42>>
        +min_history: int
        +warmed_up: bool  @property
        +seed(candles: Sequence[Candle]) None
        +update(candle: Candle) IndicatorValue
        +current() IndicatorValue
    }
    class series_resolution {
        <<existing module core_lib/series_resolution.py>>
        +resolve_series_specs(mode: str, declared, explicit, indicators: IndicatorRegistry, patterns: PatternRegistry, *, execution_timeframe: str) list[ResolvedSeriesSpec]
    }
    class specs_init {
        <<existing module core_lib/indicators/specs/__init__.py>>
        +CATEGORY_SPECS: Mapping[str, tuple[IndicatorSpec, ...]]
        +all_specs() tuple[IndicatorSpec, ...]
        -_reject_misfiled_specs() None  runs at package import
    }
    class specs_volatility {
        <<changed module core_lib/indicators/specs/volatility.py>>
        +SPECS: tuple[IndicatorSpec, ...]  one entry appended
    }
    class volatility {
        <<changed module core_lib/indicators/volatility.py>>
        +bollinger_bands(candles: Sequence[Candle], period: int = 20, multiplier: float = 2.0) list[BollingerValue]  existing
        +BollingerBreakoutValue = dict[str, float]  new
        +BOLLINGER_BREAKOUT_UPWARD: float = 1.0  new
        +BOLLINGER_BREAKOUT_DOWNWARD: float = -1.0  new
        +BOLLINGER_BREAKOUT_NEITHER: float = 0.0  new
        -_bollinger_trend(previous_trend: float, previous_middle: float, middle: float) float  new
        -_bollinger_breakout_direction(previous_close: float, previous_upper: float, previous_lower: float, close: float, upper: float, lower: float) float  new
        +bollinger_breakout(candles: Sequence[Candle], period: int = 50, multiplier: float = 1.0) list[BollingerBreakoutValue]  new
    }
    class BollingerBandsState {
        <<existing volatility.py 141-207, not used by the new state>>
        +update(candle: Candle) BollingerValue
    }
    class BollingerBreakoutState {
        <<new volatility.py, dataclass slots>>
        +period: int = 50
        +multiplier: float = 1.0
        +min_history: int  init=False, period + 1
        -_middle: SmaState
        -_deviation: StdevState
        -_last_close: float = NAN
        -_prior_middle: float = NAN
        -_value: BollingerBreakoutValue
        +warmed_up: bool  @property
        +seed(candles: Sequence[Candle]) None
        +update(candle: Candle) BollingerBreakoutValue
        +current() BollingerBreakoutValue
    }
    class SmaState {
        <<existing primitives.py 326-370>>
        +update(value: float) float
        +reset() None
    }
    class StdevState {
        <<existing alias of _RollingPopulationStdev primitives.py 59-122, 570>>
        +update(value: float) float
        +reset() None
    }
    class facts {
        <<existing module trading_plugins/facts.py>>
        +series(name: str or None = None) list[JSONObject]
        -_arguments(argv: Sequence[str]) JSONValue
        -_write(payload: JSONValue) None
        +main(argv: Sequence[str] or None = None) int
    }
    class Engine {
        <<existing backtest_service/engine/engine.py>>
        +run(config: RunConfig) RunResult
        -_prepare_indicator_states() None
        -_record_indicator_definitions() None
        -_record_source_snapshots() None
        +preload() list[Candle]
        -_update_indicators(candle: Candle) None
        -_assert_finite_indicator(value: object, identifier: str, undefined_outputs: tuple[str, ...] = empty tuple) None  static
    }
    class SignalGenerationService {
        <<existing signal_service/application/service.py>>
        +start(config: SignalGenerationConfig, decision_time: datetime, *, current_position: Position or None = None) SignalCycleResult
        +poll(decision_time: datetime, *, current_position: Position or None = None) SignalCycleResult
        -_process(candle: Candle, boundary: datetime, current_position: Position or None) PersistedSignal or None
        -_advance_non_execution_series(boundary: datetime) None
        -_assert_finite_indicator(value: object, identifier: str) None  static
    }
    IndicatorState <|.. BollingerBreakoutState : satisfies structurally
    BollingerBreakoutState *-- SmaState
    BollingerBreakoutState *-- StdevState
    BollingerBreakoutState ..> volatility : calls _bollinger_trend and _bollinger_breakout_direction
    volatility ..> SmaState : bollinger_bands uses sma and stdev, same arithmetic
    specs_volatility ..> volatility : partial(bollinger_breakout), partial(BollingerBreakoutState)
    specs_volatility ..> IndicatorSpec : builds
    specs_init ..> specs_volatility : gathers SPECS
    IndicatorRegistry o-- IndicatorSpec
    series_resolution ..> IndicatorRegistry : list() for all, descriptors for auto and explicit
    facts ..> IndicatorRegistry : build_default_registry().list()
    Engine ..> series_resolution : mode from RunConfig
    Engine ..> IndicatorSpec : make_state()
    SignalGenerationService ..> series_resolution : always auto
    SignalGenerationService ..> IndicatorSpec : make_state()
```

`BollingerBreakoutState`의 필드와 메서드 정의:

- `_last_close`: 마지막으로 `update`가 받은 봉의 종가. 다음 봉의 돌파 판정에서 `previous_close`다.
- `_value`: 마지막 봉의 출력. 다음 봉의 판정에서 `previous_middle`, `previous_upper`, `previous_lower`, `previous_trend`를 여기서 읽는다.
  초기값과 `seed`가 되돌리는 값은 `{"middle": NAN, "upper": NAN, "lower": NAN, "trend": 0.0, "breakout": 0.0}`이다.
- `_prior_middle`: 마지막 봉보다 한 봉 앞의 `middle`. `warmed_up`만 읽는다.
- `warmed_up`(property)은 `not isnan(self._prior_middle) and not isnan(self._value["middle"])`이다. 무한대는 NaN이 아니므로 참이 될 수 있다(V27).
- `__post_init__`은 `period <= 0`이면 `ValueError("period must be positive")`, `multiplier <= 0.0`이면 `ValueError("multiplier must be positive")`를
  내고, `min_history = period + 1`을 정하고 두 primitive를 만든다. period가 int가 아니면 `SmaState`의 `_validate_period`가
  `TypeError("period must be int")`를 낸다(V28).
- `seed(candles)`는 두 primitive의 `reset()`, `_last_close = NAN`, `_prior_middle = NAN`, `_value`를 초기값으로 되돌린 뒤 봉마다 `update`를
  부른다. 빈 목록이면 초기 상태와 같아진다.
- `update(candle)`은 4.3절 S3c대로 계산하고 `dict(self._value)`를 돌려준다. `_value`는 매번 새 dict로 바꾼다. 돌려준 dict를 호출자가
  바꾸거나 간직해도 상태에 영향이 없다(T9). Engine은 다른 시간대 값을 다음 봉에서 다시 쓰고 거래 특징으로 간직하므로 이 성질이 필요하다.
- `current()`는 `dict(self._value)`(복사본)를 돌려준다.

### 4.2 클래스 다이어그램: 시험

```mermaid
classDiagram
    direction LR
    class indicator_reference_volatility {
        <<changed module services/core-lib/tests/indicator_reference/volatility.py>>
        +IDENTIFIERS: frozenset[str]  adds Bollinger Breakout(multiplier=1.0,period=50)
        +NAMES: frozenset[str]  adds Bollinger Breakout
        +STANDARD_SYSTEMS = 15  was 14
        +REFERENCE  adds .middle .upper .lower
        +UNCOMPARED  adds .trend .breakout
    }
    class test_indicator_bollinger_breakout {
        <<new module services/core-lib/tests/test_indicator_bollinger_breakout.py>>
        +T1 test_the_registered_combination_is_pinned_to_section_3_13()
        +T2 test_hand_computed_values_on_a_rising_then_falling_window()
        +T3 test_the_mirrored_window_breaks_out_downward()
        +T4 test_the_registered_combination_breaks_out_after_a_flat_window()
        +T5 test_a_nan_close_keeps_the_trend_and_withholds_the_breakout()
        +T6a test_reseeding_drops_a_carried_trend()
        +T6b test_reseeding_matches_a_fresh_state_at_every_replay_length(length)
        +T6c test_reseeding_leaves_no_residue_from_a_different_price_scale()
        +T7a test_invalid_parameters_are_refused_by_both_paths(period, multiplier, error, message)
        +T7b test_an_empty_direct_batch_is_empty()
        +T8a test_the_first_update_after_a_populated_seed_continues_the_batch(seeded)
        +T8b test_period_one_has_bands_on_the_first_candle_but_no_decision()
        +T9 test_returned_values_are_independent_copies()
        +T10 test_service_call_shapes_reach_the_documented_outcomes(case)
        +T11a test_the_registered_batch_enforces_the_51_candle_minimum(count)
        +T11b test_the_registered_batch_refuses_an_unfinalized_tail()
        +T11c test_the_registered_batch_selects_by_name_or_identifier()
        +T12 test_a_flat_window_after_a_move_keeps_a_rounding_residue_and_the_trend()
        +T13 test_a_misfiled_registration_is_refused_with_its_identifier()
        +T14 test_an_infinite_close_is_warm_but_not_finite_and_poisons_the_window()
    }
    class test_bollinger_breakout_parity {
        <<new module scripts/research/tests/test_bollinger_breakout_parity.py>>
        +R1 test_the_registered_combination_reproduces_the_research_code(name)
        +R2 test_the_parity_inputs_contain_breakouts_ties_and_a_nan_window()
    }
    class test_engine_and_harness {
        <<changed module services/backtest-service/tests/test_engine_and_harness.py>>
        +E1 test_registering_an_indicator_changes_only_all_mode_series_records(tmp_path, monkeypatch)
        +E2 test_explicit_bollinger_breakout_runs_and_bad_input_is_refused(tmp_path, monkeypatch, case)
    }
    class test_signal_generation {
        <<changed module services/signal-service/tests/test_signal_generation.py>>
        +G1 test_live_bollinger_breakout_start_and_poll_paths(case)
    }
    class test_facts {
        <<changed module services/trading-plugins/tests/test_facts.py>>
        +K1 test_series_lookup_is_exact_and_an_unknown_name_is_one_json_error()
    }
    class features {
        <<research scripts/research/orange/features.py>>
        +to_candles(bars, symbol, tf, tf_ms) list[Candle]
        +build_features(bars, symbol, tf, tf_ms, family, n) SeriesFeatures
    }
    class signals {
        <<research scripts/research/orange/signals.py>>
        +breakout(side: int, k: int, bars, f) bool
    }
    class helpers {
        <<existing scripts/research/tests/helpers.py>>
        +mk_bars(n: int, seed: int = 1, tf: int = TF) list[Bar]
    }
    test_bollinger_breakout_parity ..> features
    test_bollinger_breakout_parity ..> signals
    test_bollinger_breakout_parity ..> helpers
    test_bollinger_breakout_parity ..> IndicatorRegistry : DEFAULT_REGISTRY.get
    test_indicator_bollinger_breakout ..> IndicatorRegistry : DEFAULT_REGISTRY.get, compute_batch
    test_engine_and_harness ..> Engine : two runs, registries swapped by monkeypatch
    test_signal_generation ..> SignalGenerationService : probe strategy declaring the entry
    test_facts ..> facts : subprocess python -m trading_plugins.facts
```

항목 수만 고정한 기존 시험의 숫자 변경(D18): `test_indicator_registry.py`의 `test_follow_up_catalog_preserves_all_6_not_yet_registered_items`,
`test_indicator_statistics.py`의 `test_beta_and_correl_are_registered_as_paired_statistics`,
`test_talib_pattern_registry.py`의 `test_public_pattern_names_stay_disjoint_from_indicators_and_indicator_tally_stays_put`.

### 4.3 sequence diagram

**S1: import 시 등록(existing 흐름에 new 항목).**

```mermaid
sequenceDiagram
    participant M as core_lib.indicators.registry module import (existing)
    participant B as build_default_registry (existing)
    participant P as core_lib.indicators.specs package import (existing)
    participant V as specs.volatility.SPECS (changed)
    participant R as IndicatorRegistry (existing)
    M->>B: DEFAULT_REGISTRY = build_default_registry()
    B->>P: from .specs import all_specs, the first import runs the package body
    P->>V: import volatility, SPECS now holds 13 entries
    P->>P: _reject_misfiled_specs() at package import
    alt a spec's category differs from the module that holds it (existing guard)
        P-->>M: raise ValueError naming the identifier, its declared category and the owning module
        Note over M: every importer of core_lib.indicators fails, T13 pins the message, M14 is the acceptance mutation
    else every category matches
        B->>P: all_specs()
        P-->>B: tuple of 94 specs in category order
        loop each spec
            B->>R: register(spec)
            alt key of name and sorted params already present (existing guard)
                R-->>B: raise ValueError indicator already registered
            else new key
                R->>R: store under Bollinger Breakout with multiplier 1.0 and period 50
            end
        end
        B-->>M: registry with 94 specs
    end
```

**S2a: registry 배치 경로.** 등록된 partial은 늘 올바른 매개변수(50, 1.0)를 넘기므로 매개변수 오류는 이 경로에 없다. 그 오류는 S2b에 있다.

```mermaid
sequenceDiagram
    participant C as caller, research code or test (existing)
    participant R as IndicatorRegistry.compute_batch (existing)
    participant S as IndicatorSpec (existing)
    participant F as volatility.bollinger_breakout (new)
    C->>R: compute_batch(candles, enabled_set, decision_time, available_inputs)
    alt decision_time given
        R->>R: effective decision time = decision_time
    else decision_time is None and candles is not empty
        R->>R: effective decision time = close time of the last candle
    else decision_time is None and no candles
        R->>R: no finality check
    end
    loop each candle, when an effective decision time exists
        R->>R: assert_finalized(candle, effective decision time)
    end
    alt a candle closes after the effective decision time (existing)
        R-->>C: raise UnfinalizedCandleError
    else all candles finalized
        R->>R: specs_for(enabled_set), exact name or identifier
        alt a requested name matches no spec (existing)
            R-->>C: raise KeyError indicator is not registered
        else Bollinger Breakout selected
            Note over R: required_inputs is empty, so the input-channel skip never applies to this entry
            alt fewer than 51 candles, none included (existing check)
                R-->>C: raise ValueError Bollinger Breakout(multiplier=1.0,period=50) requires 51 candles, got N
            else 51 or more
                R->>S: compute_vectorized(candles)
                S->>F: partial(bollinger_breakout, period=50, multiplier=1.0)(candles)
                F-->>S: one five-key dict per candle, computed as in S2b
                S-->>R: series
                R-->>C: dict keyed by the identifier Bollinger Breakout(multiplier=1.0,period=50)
            end
        end
    end
```

**S2b: 직접 배치 계산.**

```mermaid
sequenceDiagram
    participant C as direct caller, test or research (existing)
    participant F as volatility.bollinger_breakout (new)
    participant BB as volatility.bollinger_bands (existing)
    participant P as primitives.sma and stdev (existing)
    participant T as volatility._bollinger_trend (new)
    participant D as volatility._bollinger_breakout_direction (new)
    C->>F: bollinger_breakout(candles, period, multiplier)
    F->>BB: bollinger_bands(candles, period, multiplier)
    alt multiplier at or below 0, checked first (existing guard)
        BB-->>C: raise ValueError multiplier must be positive
    else multiplier positive
        BB->>P: sma(closes, period), stdev(closes, period)
        alt period is a bool or not an int (existing _validate_period)
            P-->>C: raise TypeError period must be int
        else period at or below 0 (existing _validate_period)
            P-->>C: raise ValueError period must be positive
        else valid period
            P-->>BB: two series, NaN where the window is short or holds a NaN close
            BB-->>F: band dict for every index, index 0 included, empty list for no candles
            alt no candles
                F-->>C: empty list
            else one or more candles
                F->>F: index 0 takes trend 0.0 and breakout 0.0 and never reads index -1 (F3a)
                loop index t from 1
                    F->>T: previous trend, middle[t-1], middle[t]
                    T-->>F: trend (F1)
                    F->>D: close[t-1], upper[t-1], lower[t-1], close[t], upper[t], lower[t]
                    D-->>F: breakout (F2)
                end
                F-->>C: list of five-key dicts in the order middle, upper, lower, trend, breakout
            end
        end
    end
```

**S3a: backtest Engine의 선택, preload, 갱신, 기록.** 엔진 코드는 바뀌지 않는다. 다른 시간대 경로는 `EMA(period=9)`가 4h에서 이미
지나는 일반 경로이고, 새 항목이 그 경로에서 지키는 몫은 상태 수준(T8a, T9, T10)이다.

```mermaid
sequenceDiagram
    participant E as Engine.run (existing)
    participant RS as series_resolution.resolve_series_specs (existing)
    participant L as Engine._load_histories (existing)
    participant ST as BollingerBreakoutState (new)
    participant SS as Engine._record_source_snapshots (existing)
    participant PL as Engine.preload (existing)
    participant U as Engine._update_indicators (existing)
    participant A as Engine._assert_finite_indicator (existing)
    participant EV as catalog and Evidence sink (existing)
    E->>RS: resolve_series_specs(indicator_mode, declared, explicit, DEFAULT_REGISTRY, patterns)
    alt auto
        RS-->>E: declared series only, no strategy or policy declares Bollinger Breakout today
    else explicit
        RS-->>E: explicit_indicators, then Engine refuses a list missing a strategy-required series
    else all
        RS-->>E: every registered indicator in identifier order, Bollinger Breakout included, plus declared patterns
    end
    E->>L: warm-up per stream = largest of strategy min_history and each resolved min_history
    opt the stream has fewer than 51 candles before start
        L-->>E: raise ValueError insufficient warm-up history, requires 51, got N
    end
    E->>ST: make_state() through Engine._prepare_indicator_states
    E->>EV: run meta with resolved_indicators_json and config_hash (B1, B2), then INDICATOR_DEFINITION (B3)
    E->>SS: serialize OHLCV of every recorded stream from the first preload candle to end
    opt any open, high, low, close or volume is NaN or infinite
        SS-->>E: raise ValueError canonical JSON does not support non-finite numbers, no state has seen a candle (V25)
    end
    E->>PL: preload()
    alt series on the execution timeframe
        PL->>ST: seed(preload)
    else series on another timeframe
        PL->>ST: seed(preload[:-1])
        PL->>ST: update(preload[-1])
        ST-->>PL: fresh dict copy
        PL->>A: value, identifier, empty undefined_outputs
        Note over PL,A: a rejection here needs a source NaN or infinity, which SS already refused, or float overflow at extreme magnitudes
    end
    PL->>ST: warmed_up
    ST-->>PL: True for 51 or more finite candles
    opt False
        PL-->>E: raise ValueError indicator state did not warm up after required preload, unreachable after SS (T10 b, c, d show the state outcomes)
    end
    loop each evaluation candle
        E->>U: _update_indicators(candle)
        alt series on the execution timeframe
            U->>ST: update(candle)
            ST-->>U: fresh dict copy
            U->>A: value, identifier, empty undefined_outputs
            A-->>U: None, five finite values whenever the source has no NaN or infinity and no overflow occurs
        else another timeframe, no candle of it closed by this close
            U->>U: reuse the stored dict and its source candle
        else another timeframe, one or more candles closed
            loop each closed candle
                U->>ST: update(source candle)
                U->>A: check finiteness
            end
        end
        U->>EV: INDICATOR_SNAPSHOT per resolved series, snapshot_seq plus one each (B4)
        E->>E: strategy.analyze with market_data indicators, read by key (B8)
        E->>EV: entry, exit, mae and mfe feature copies into TRADE_FEATURE_SNAPSHOT (B5)
    end
```

**S3b: signal-service의 시작과 갱신.** signal-service는 항상 `auto`라 전략이 선언할 때만 새 항목이 들어온다. 입력 검사가 없어 비정상
종가가 상태에 닿는다(V26).

```mermaid
sequenceDiagram
    participant G as SignalGenerationService.start (existing)
    participant RS as resolve_series_specs (existing)
    participant ST as BollingerBreakoutState (new)
    participant A as SignalGenerationService._assert_finite_indicator (existing, no undefined_outputs)
    participant PR as SignalGenerationService._process (existing)
    participant AD as SignalGenerationService._advance_non_execution_series (existing)
    participant Q as SignalGenerationService.poll (existing)
    G->>RS: resolve_series_specs with mode auto, strategy and policy declarations, no explicit list
    G->>G: history = finalized execution candles up to the decision time
    opt fewer than required warm-up plus one candles
        G->>G: raise ValueError insufficient finalized history, requires N+1, got M
    end
    G->>ST: make_state()
    alt series on the execution timeframe
        G->>ST: seed(decision_window[:-1]), the required warm-up candles before the deciding candle
    else series on another timeframe
        opt fewer series candles than its warm-up
            G->>G: raise ValueError insufficient finalized history
        end
        G->>ST: seed(series_history[:-1])
        G->>ST: update(series_history[-1])
        ST-->>G: fresh dict copy
        G->>A: value, identifier
        opt a NaN close among the last 50 series candles
            A-->>G: raise ValueError indicator emitted a non-finite value, before readiness
        end
    end
    G->>ST: warmed_up
    ST-->>G: False when a NaN close is among the last 51 seeded candles, or an infinite close already left the window
    opt False
        G->>G: raise ValueError indicator state did not warm up after required preload
    end
    G->>PR: _process(decision_window[-1])
    PR->>AD: advance other-timeframe series to this close
    alt no new candle of that timeframe closed
        AD->>AD: keep the stored value
    else one or more closed
        AD->>ST: update(each), then A checks each
    end
    PR->>ST: update(deciding candle) for an execution-timeframe series
    ST-->>PR: fresh dict copy that continues from the last seeded candle
    PR->>A: value, identifier
    opt NaN or infinite output
        A-->>PR: raise ValueError indicator emitted a non-finite value
    end
    PR->>PR: strategy.analyze with market_data indicators
    Q->>PR: later, the next single finalized candle through _process
```

**S3c: 새 상태의 `seed`와 `update`.**

```mermaid
sequenceDiagram
    participant X as caller, Engine or signal-service or test (existing)
    participant ST as BollingerBreakoutState (new)
    participant SM as SmaState (existing)
    participant SD as StdevState (existing)
    participant T as _bollinger_trend (new)
    participant D as _bollinger_breakout_direction (new)
    X->>ST: seed(candles)
    ST->>SM: reset()
    ST->>SD: reset()
    ST->>ST: _last_close = NaN, _prior_middle = NaN, _value = initial value
    Note over ST: then update(candle) for each candle in order, as below
    X->>ST: update(candle)
    ST->>SM: update(close)
    SM-->>ST: middle, NaN until 50 valid closes fill the window
    ST->>SD: update(close)
    SD-->>ST: deviation
    alt isnan(middle) or isnan(deviation) (F4a)
        ST->>ST: middle, upper, lower = NaN
    else neither is NaN, an infinite close still lands here (F4b)
        ST->>ST: upper = middle + multiplier * deviation, lower = middle - multiplier * deviation
    end
    ST->>T: _value trend, _value middle, middle
    T-->>ST: trend (F1)
    ST->>D: _last_close, _value upper, _value lower, close, upper, lower
    D-->>ST: breakout (F2)
    ST->>ST: _prior_middle = old _value middle, _last_close = close, _value = new dict
    ST-->>X: dict(_value), a copy the caller may keep or change
```

**S4: facts `series`.**

```mermaid
sequenceDiagram
    participant U as shell (existing)
    participant M as trading_plugins.facts.main (existing)
    participant A as facts._arguments (existing)
    participant F as facts.series (existing)
    participant R as build_default_registry().list() (existing)
    participant W as facts._write (existing)
    U->>M: python -m trading_plugins.facts series NAME
    M->>A: argv series NAME
    A->>F: series(NAME)
    F->>R: list()
    R-->>F: 94 specs in identifier order
    F->>F: keep indicator specs whose name equals NAME exactly, then patterns with that name
    alt nothing kept (facts.py 136)
        F-->>A: raise FactsError unknown series NAME
        A-->>M: FactsError propagates
        M->>W: error object with the message
        W-->>U: one JSON line on stdout, nothing on stderr, exit 1 (K1)
    else one indicator kept
        F-->>A: list of one entry with kind, min_history 51, name, params, pinned_impl
        A-->>M: payload
        M->>W: payload
        W-->>U: one JSON line with sorted keys, exit 0 (K1, Q6)
    end
```

**S5: 연구 코드 대조 시험(new).** `services/`의 어떤 시험도 이 흐름에 들어오지 않는다.

```mermaid
sequenceDiagram
    participant PT as pytest with rootdir scripts/research (existing config)
    participant R1 as R1 test_the_registered_combination_reproduces_the_research_code (new)
    participant H as tests.helpers.mk_bars (existing)
    participant BF as orange.features.build_features and to_candles (research)
    participant BO as orange.signals.breakout (research)
    participant REG as core_lib DEFAULT_REGISTRY entry (new)
    PT->>R1: one of six inputs
    R1->>H: mk_bars(600, seed, tf=14_400_000) for the four random inputs
    R1->>BF: build_features(bars, BTC/USDT:USDT, 4h, 14_400_000, A, 50)
    BF-->>R1: center, u1, l1 and trend colours
    loop k from 1
        R1->>BO: breakout(1, k, bars, f)
        alt true
            BO-->>R1: map to +1.0, the short side is not asked
        else false
            R1->>BO: breakout(-1, k, bars, f)
            BO-->>R1: map to -1.0 when true, otherwise 0.0
        end
    end
    Note over R1: index 0 is 0.0. This is the raw breakout rule, not d1_signals, which adds finite and trend or gauge filters
    R1->>BF: to_candles(bars, BTC/USDT:USDT, 4h, 14_400_000)
    R1->>REG: get(Bollinger Breakout, period 50, multiplier 1.0)
    R1->>REG: compute_vectorized(candles), and make_state() updated candle by candle
    R1->>R1: compare every index and key on both paths, NaN equal to NaN, no tolerance
    alt any mismatch
        R1-->>PT: AssertionError listing input, path, index, key, expected and actual (named acceptance mutations M5, M6)
    else all equal
        R1-->>PT: pass
    end
```

### 4.4 순서도

**F1: `_bollinger_trend(previous_trend, previous_middle, middle)` (new).**

```mermaid
flowchart TD
    S(["_bollinger_trend (new)"])
    N{"previous_middle or middle is NaN? (new)"}
    K1["return previous_trend (new, F1a)"]
    U{"middle > previous_middle? (new)"}
    R["return BOLLINGER_BREAKOUT_UPWARD 1.0 (new, F1b)"]
    L{"middle < previous_middle? (new)"}
    FA["return BOLLINGER_BREAKOUT_DOWNWARD -1.0 (new, F1c)"]
    K2["equal: return previous_trend, 0.0 if never set (new, F1d and F1e)"]
    S --> N
    N -- yes --> K1
    N -- no --> U
    U -- yes --> R
    U -- no --> L
    L -- yes --> FA
    L -- no --> K2
```

F1a는 앞 추세가 0.0, +1.0, −1.0인 세 경우가 있다. F1d는 아직 정해지지 않은 추세(0.0)에서 같은 값이 나와 0.0이 유지되는 경우,
F1e는 정해진 추세(+1.0 또는 −1.0)에서 같은 값이 나와 그 값이 유지되는 경우다.

**F2: `_bollinger_breakout_direction(previous_close, previous_upper, previous_lower, close, upper, lower)` (new).** 각 조건은 앞이 거짓이면
뒤를 보지 않는다.

```mermaid
flowchart TD
    S(["_bollinger_breakout_direction (new)"])
    U1{"previous_close <= previous_upper? (new)"}
    U2{"close > upper? (new)"}
    RU["return 1.0 (new, F2a, F2a-eq when previous_close equals previous_upper)"]
    D1{"previous_close >= previous_lower? (new)"}
    D2{"close < lower? (new)"}
    RD["return -1.0 (new, F2b, F2b-eq when previous_close equals previous_lower)"]
    RN["return 0.0 (new, F2c)"]
    S --> U1
    U1 -- "yes" --> U2
    U1 -- "no: previous close already above the previous upper (F2c-2), or a NaN operand (F2c-3)" --> D1
    U2 -- "yes" --> RU
    U2 -- "no: close at or under upper, strict (F2c-1), or NaN" --> D1
    D1 -- "yes" --> D2
    D1 -- "no: previous close already below the previous lower (F2c-5), or NaN" --> RN
    D2 -- "yes" --> RD
    D2 -- "no: close at or over lower, strict (F2c-4), or NaN" --> RN
```

F2c-2가 결과를 **정하는** 경우는 판단 봉 종가가 위쪽 밴드보다도 높을 때다(그렇지 않으면 U2가 어차피 거짓이다). F2c-5도 같은
뜻에서 판단 봉 종가가 아래쪽 밴드보다 낮을 때 결과를 정한다. 8.1절은 이 "정하는" 경우를 따로 시험에 맞춘다.

**F3: 배치 함수 `bollinger_breakout`의 index별 진행 (new).**

```mermaid
flowchart TD
    B(["bollinger_breakout(candles, period, multiplier) (new)"])
    BB["bands for every index from bollinger_bands, index 0 included (existing call)"]
    E{"no candles? (new)"}
    RE["return empty list (new, F3e)"]
    I{"index t == 0? (new)"}
    Z["trend 0.0, breakout 0.0, index -1 is never read (new, F3a)"]
    J["trend from F1 with the running trend and middle at t-1 and t, then breakout from F2 with close, upper, lower at t-1 and t (new, F3b)"]
    O["append middle, upper, lower at t with trend and breakout (new)"]
    B --> BB --> E
    E -- yes --> RE
    E -- no --> I
    I -- yes --> Z --> O
    I -- no --> J --> O
```

기간 1에서는 index 0의 밴드가 이미 유한하다(`upper = lower = middle = 종가`). 그래도 index 0의 두 판정은 0.0이다(표 P).

**F4: 상태의 `update`와 `warmed_up` (new).** 상태 경로에는 "첫 봉" 분기가 없다. 아래 두 노트는 분기가 아니라 성질이다.

```mermaid
flowchart TD
    U(["BollingerBreakoutState.update(candle) (new)"])
    P["middle = SmaState.update(close), deviation = StdevState.update(close) (existing calls)"]
    N{"isnan(middle) or isnan(deviation)? (new)"}
    NB["middle, upper, lower = NaN (new, F4a)"]
    FB["upper = middle + multiplier * deviation, lower = middle - multiplier * deviation, infinite when an infinite close is in the window (new, F4b)"]
    J["trend from F1 with _value trend, _value middle, middle, then breakout from F2 with _last_close, _value upper, _value lower, close, upper, lower (new)"]
    NC["after construction or seed of no candles: _value bands are NaN and _last_close is NaN, so F1 gives 0.0 by F1a and F2 gives 0.0 by F2c-3 (F4c)"]
    ND["after a populated seed: _value and _last_close hold the last seeded candle, so the first update decides from it like any other (F4d)"]
    W(["warmed_up property (new)"])
    WN{"isnan(_prior_middle) or isnan(_value middle)? (new)"}
    WF["False (new, F4e): fewer than 51 updates since construction or seed, a NaN close among the last 50 (current middle NaN), or a NaN close exactly 51 candles back (prior middle NaN)"]
    WT["True (new, F4f): NaN-based only, an infinite middle counts as warm, consumers check finiteness"]
    U --> P --> N
    N -- yes --> NB --> J
    N -- no --> FB --> J
    NC -.-> J
    ND -.-> J
    W --> WN
    WN -- yes --> WF
    WN -- no --> WT
```

**F5: 선택과 Evidence 영향 (existing 판단, 결과 집합만 바뀜).**

```mermaid
flowchart TD
    S(["a backtest run or a live session (existing)"])
    SV{"which service? (existing)"}
    M{"backtest indicator_mode? (existing)"}
    A1{"strategy or policy declares Bollinger Breakout? (existing check, false for every strategy today)"}
    X1{"explicit_indicators lists it? (existing check)"}
    ALL["resolved: Evidence gains B1 to B7, strategy input gains B8 (E1)"]
    NO["not resolved: output identical to a registry without the entry (H5, E1 second part, G1 unchanged)"]
    YES["resolved by declaration: definition, snapshots and features recorded like any declared series (E2, G1)"]
    S --> SV
    SV -- "backtest-service" --> M
    SV -- "signal-service, always auto" --> A1
    M -- auto --> A1
    M -- explicit --> X1
    M -- all --> ALL
    A1 -- no --> NO
    A1 -- yes --> YES
    X1 -- no --> NO
    X1 -- yes --> YES
```

## 5. 표준과 registry에 들어갈 내용

### 5.1 registry 항목(`specs/volatility.py`의 `SPECS` 맨 끝)

```python
IndicatorSpec(
    name="Bollinger Breakout",
    params={"period": 50, "multiplier": 1.0},
    version="1.0.0",
    pinned_impl=(
        "technical_indicators_calc_spec.md §3.13 + §3.10 + §0.2 + §0.7 "
        "(the §3.10 bands at period 50 and multiplier 1.0, with two decisions on the "
        "same bar: trend is +1.0 when the middle rose, -1.0 when it fell, and keeps its "
        "previous value on an equal middle or a NaN operand, starting at 0.0; breakout "
        "is +1.0 when the previous close was at or below the previous upper band and "
        "this close is above this upper band, -1.0 for the mirror on the lower band, "
        "and 0.0 otherwise, including any comparison with a NaN)"
    ),
    min_history=51,
    category="volatility",
    required_inputs=(),
    _vectorized=partial(volatility.bollinger_breakout, period=50, multiplier=1.0),
    _state_factory=partial(volatility.BollingerBreakoutState, period=50, multiplier=1.0),
),
```

### 5.2 표준 문서의 새 절과 고칠 곳

**새 절의 자리**는 §3.12 ACCBANDS(610행) 뒤, `## §4. Volume 계열`(612행) 앞이다. 구현 단계가 문장을 다듬을 수 있지만 규칙과 수치는
바꾸지 않는다.

- 제목: `### 3.13 볼린저 밴드 돌파 (Bollinger Breakout)`. 별점을 붙이지 않는다.
- 중복 제거: Bollinger Bands(§3.10)의 Middle, Upper, Lower를 그대로 쓰고 판정 출력 둘을 더한다.
- 수식:

  ```
  Middle_t = SMA(C, n)_t                                  (n=50)
  σ_t      = StDev(C, n)_t                                (모표준편차, 분모 n)
  Upper_t  = Middle_t + k·σ_t                             (k=1)
  Lower_t  = Middle_t − k·σ_t
  Trend_0  = 0
  Trend_t  = +1          Middle_t > Middle_{t-1}
             −1          Middle_t < Middle_{t-1}
             Trend_{t-1} 그 밖(같은 값, 또는 둘 중 하나가 미정의)
  Breakout_0 = 0
  Breakout_t = +1   C_{t-1} ≤ Upper_{t-1} 이고 C_t > Upper_t
               −1   C_{t-1} ≥ Lower_{t-1} 이고 C_t < Lower_t
                0   그 밖(비교에 쓰는 값 중 하나라도 미정의인 경우 포함)
  ```

- 출력 이름: `middle`, `upper`, `lower`, `trend`, `breakout`. `trend`와 `breakout`은 `+1`, `−1`, `0` 셋 중 하나다. 2배 밴드, %B,
  BandWidth는 내지 않는다.
- 같은 값 규칙: 중심선이 앞 봉과 같으면 추세는 앞 값을 유지하고, 한 번도 정해지지 않았으면 0을 유지한다. 돌파의 앞 봉 조건은
  등호를 포함하고 판단 봉 조건은 엄격하다. `σ ≥ 0`, `k > 0`이므로 `Upper ≥ Lower`이고 `+1`과 `−1`의 조건이 함께 참일 수 없다.
- 평탄 창: 종가가 모두 같은 창에서는 수학적으로 `σ = 0`이고 `Upper = Lower = Middle = C`라 돌파가 아니다. 그러나 이동합과 Welford
  모멘트로 계산한 값은 그 창 앞의 이력이 남긴 반올림 잔차를 가진다. 예를 들어 종가 99 50개 뒤 100 120개에서 130번째 봉의 계산값은
  Middle 100, Upper 100.00000031449571, Lower 99.99999968550429, Trend +1이다. 같은 봉을 평탄 구간 시작부터 새로 계산하면 세 값이
  모두 100이고 Trend는 0이다. 판정은 계산값으로 하며, 정확한 붕괴는 계산을 시작부터 평탄한 계열에서만 보장된다.
- warm-up: Middle, Upper, Lower는 처음 `n − 1`봉이 미정의다. Trend와 Breakout은 미정의 대신 0이다. 0은 "아직 정해지지 않음"과
  "돌파 없음"이라는 정의의 값이므로 §0.11의 NaN 유지 권장의 예외다. 판정에 필요한 값이 모두 있는 첫 봉은 `t = n`이고 최소 이력은
  `n + 1`봉(n=50에서 51봉)이다.
- 미정의 종가: 종가가 미정의인 봉이 있으면 그 봉부터 `n`봉 동안 Middle, Upper, Lower가 미정의다. 그동안 Trend는 앞 값을 유지하고,
  Breakout은 그 `n`봉과 바로 다음 한 봉(앞 봉 밴드가 미정의인 봉)에서 0이다. 입력 종가는 유한해야 하며 무한대 종가에 대한 값은
  정의하지 않는다.
- 이력 의존: Trend는 같은 값에서 앞 값을 유지하므로 계산을 시작한 봉에 따라 달라질 수 있다. 시작 뒤 중심선이 한 번도 움직이지
  않았으면 0이다. 이동합과 모멘트가 시작 봉부터 반올림 잔차를 나르므로, 시작 봉이 다른 두 계산의 밴드는 반올림 오차 안에서만 같고
  경계에 붙은 판정은 그 오차로 갈릴 수 있다. 정확히 같은 값은 같은 순서의 같은 입력을 같은 첫 봉부터 계산할 때만 나온다.
- 출처: 원저자 1차 출처가 없다. 이 저장소의 근사안 비교 연구가 고른 정의를 issue #64의 결정(2026-12-08)으로 채택한 것이다(§13의
  28번). 그 연구의 표본 외 판정은 "양수이나 불확실"이다.

**고칠 곳.**

| # | 자리 | 지금 | 바꾼 뒤 |
|---|---|---|---|
| J1 | 3행 범위 문단 | "이 수록 기준에는 예외가 하나 있다. APO(§2.28)는 ... 이 한 항목만 예외로 못박은 것이다." | 예외가 둘이라고 고치고 둘째 예외로 §3.13을 적는다. 원저자 1차 출처 없이 이 저장소의 연구가 고른 정의를 issue #64의 결정으로 수록했고(§13의 28번), 별점을 매기지 않는다. "기준을 넓힌 것이 아니라 이 두 항목만 예외로 못박은 것이다." |
| J2 | §10 의존성 맵, `STD --> Bollinger`(1155행) 다음 | 없음 | `Bollinger --> BollingerBreakout["Bollinger Breakout"]` 한 줄 |
| J3 | §11 표의 §3 행(1186행) | "... Mass Index, Acceleration Bands \| 14" | "... Mass Index, Acceleration Bands, Bollinger Breakout \| 15" |
| J4 | §11 합계(1194행)와 세는 규칙 문장(1196행) | **95**, `11+31+14+10+6+4+3+8+6+2=95` | **96**, `11+31+15+10+6+4+3+8+6+2=96` |
| J5 | §11 대안 집계 여섯 줄(1198~1203행) | 98, 93, 94, 94, 96, 96 | 99, 94, 95, 95, 97, 97. 각 줄의 규칙 문장은 그대로다. |
| J6 | §11 인용 블록에 한 줄 추가 | 없음 | §3.13 볼린저 밴드 돌파는 §3.10의 밴드를 그대로 쓰지만 판정 출력 둘을 더한 별개 지표로 1개로 센다. |
| J7 | §13의 27번 끝 문장(1252행) | "APO는 이 명세서에서 1차 출처가 없는 유일한 항목이다." | "APO와 §3.13 볼린저 밴드 돌파는 이 명세서에서 원저자 1차 출처가 없는 두 항목이다." |
| J8 | §13에 28번 추가 | 없음 | "28. issue #64 결정 기록(2026-12-08)과 PR #98의 근사안 비교 연구 보고서 `docs/research/orange-approximation-report.md`(main `1165f11`). — 볼린저 밴드 돌파(§3.13). 원저자 1차 출처가 아니라 이 저장소의 연구가 고른 근사 정의이며 표본 외 효과는 '불확실'로 판정되었다." 파일 경로에 든 낱말은 지표 이름이 아니다. |

### 5.3 외부 대조 값(`indicator_reference/volatility.py`)

`IDENTIFIERS`에 `"Bollinger Breakout(multiplier=1.0,period=50)"`, `NAMES`에 `"Bollinger Breakout"`, `STANDARD_SYSTEMS = 15`.
`REFERENCE`에 아래 세 항목을 더하고, 출처 주석에 "Python 3.12 표준 라이브러리 `statistics.fmean`과 `statistics.pstdev`를
`reference_candles()`의 index `t−49..t` 종가 50개에 적용하고 Upper와 Lower는 §3.13의 식으로 만든 값. 우리 값과의 상대 차이는 최대
1.0e-15다"라고 적는다.

| 출력 | 100 | 200 | 299 |
|---|---|---|---|
| `.middle` | `115.41794748935249` | `110.7869428509705` | `114.03460726505857` |
| `.upper` | `132.48875350746235` | `126.49045239203495` | `130.60130350743046` |
| `.lower` | `98.34714147124262` | `95.08343330990606` | `97.46791102268668` |

`UNCOMPARED`에 `.trend`와 `.breakout`을 더하고 이유를 적는다: 두 판정의 규칙은 §3.13이 정의한다. 위에서 대조한 밴드에 같은 규칙을
다시 적용하면 규칙을 자기와 견주는 것이라 얻는 것이 없다. 판정은 `test_indicator_bollinger_breakout.py`의 손계산 값과
`scripts/research/tests/test_bollinger_breakout_parity.py`의 연구 코드 대조가 본다. 외부 라이브러리에 같은 판정이 있는지는 적지 않는다(D14).

## 6. 바뀌는 것과 새 시험

### 6.1 파일

| # | 파일 | 바뀜 |
|---|---|---|
| C1 | `services/core-lib/core_lib/indicators/volatility.py` | 맨 끝에 추가만: `BollingerBreakoutValue`, 세 상수, `_bollinger_trend`, `_bollinger_breakout_direction`, `bollinger_breakout`, `BollingerBreakoutState`. 삭제 줄 0. |
| C2 | `services/core-lib/core_lib/indicators/specs/volatility.py` | `SPECS` 맨 끝에 5.1절 항목 추가만. 삭제 줄 0. |
| C3 | `services/core-lib/tests/indicator_reference/volatility.py` | 5.3절. `STANDARD_SYSTEMS` 한 줄 바뀜. |
| C4 | `services/core-lib/tests/test_indicator_registry.py` | 167행 `95`를 `96`으로, 160~166행 주석의 "95"를 "96"으로. |
| C5 | `services/core-lib/tests/test_indicator_statistics.py` | 46행 `93`을 `94`로. |
| C6 | `services/core-lib/tests/test_talib_pattern_registry.py` | 116행 `93`을 `94`로. |
| C7 | `services/core-lib/tests/test_indicator_bollinger_breakout.py` | 새 파일, T1~T14. |
| C8 | `scripts/research/tests/test_bollinger_breakout_parity.py` | 새 파일, R1(입력 6개로 parametrize), R2. |
| C9 | `docs/references/technical_indicators_calc_spec.md` | 5.2절의 새 절과 J1~J8. |
| C10 | `services/backtest-service/tests/test_engine_and_harness.py` | 끝에 E1, E2와 그 도우미만 추가. 기존 줄 삭제 0. |
| C11 | `services/signal-service/tests/test_signal_generation.py` | 끝에 G1과 그 도우미(새 항목을 선언하는 probe 전략)만 추가. 기존 줄 삭제 0. |
| C12 | `services/trading-plugins/tests/test_facts.py` | 끝에 K1만 추가. 기존 줄 삭제 0. |

### 6.2 core-lib 시험(C7)

T2~T5, T8b, T12는 `DEFAULT_REGISTRY`의 등록 항목이나 `volatility.bollinger_breakout`과 `volatility.BollingerBreakoutState`를 직접 부르고,
배치와 상태 **두 경로 모두**에 같은 기대값을 적용한다. `trend`, `breakout`, 정수로 떨어지는 밴드 값은 `==`로, √가 든 밴드는
`pytest.approx(rel=1e-12)`로 본다. 이 시험들은 기대값 단언과 함께 **두 경로의 출력이 서로 정확히 같음**(NaN은 NaN끼리 같다고 봄)도
단언한다. 상태끼리 견주는 T6, T8a도 같은 정확한 같음이다. 후보 봉은
`open=close`, `high=close+1.0`, `low=close−1.0`(NaN 종가는 `open=10.0, high=14.0, low=9.0`)로 만든다. 모든 가격은 float다(V3).

- **T1 `test_the_registered_combination_is_pinned_to_section_3_13`**: identifier `Bollinger Breakout(multiplier=1.0,period=50)`, version `"1.0.0"`,
  `min_history == 51 == make_state().min_history`, category `"volatility"`, `required_inputs == ()`, `undefined_outputs == ()`,
  `needs_reference_series is False`, `pinned_impl`이 `"technical_indicators_calc_spec.md §3.13"`으로 시작, 출력 키 목록이
  `["middle", "upper", "lower", "trend", "breakout"]`, `series_key(spec, "4h") == "bollinger_breakout:multiplier=1,period=50@4h"`.
- **T2 `test_hand_computed_values_on_a_rising_then_falling_window`**: 기간 3, 배수 1.0, 종가 `[10, 10, 10, 10, 13, 13, 10, 7, 10, 10]`. 표 A.
- **T3 `test_the_mirrored_window_breaks_out_downward`**: 같은 매개변수, 종가 `[10, 10, 10, 10, 7, 7, 10, 13, 10, 10]`. 표 A'.
- **T4 `test_the_registered_combination_breaks_out_after_a_flat_window`**: 등록 항목, 종가 100.0 50개 뒤 200.0 두 개(52봉). 표 G와 warm-up
  (index 0~48의 밴드 NaN, index 0~49의 `trend`와 `breakout` 0.0, 상태는 50봉 뒤 `warmed_up` 거짓, 51봉 뒤 참).
- **T5 `test_a_nan_close_keeps_the_trend_and_withholds_the_breakout`**: 기간 3, 종가 `[10, 10, 10, 13, NaN, 13, 13, 13, 10]`. 표 C와 봉마다의
  상태 `warmed_up`.
- **T6a `test_reseeding_drops_a_carried_trend`**: T2의 봉 10개로 `seed`한 상태에 T3의 처음 네 봉으로 다시 `seed`하면 `current()`와 `warmed_up`이
  그 네 봉으로만 `seed`한 새 상태와 같다(`middle` 10, `trend` 0.0, `breakout` 0.0, `warmed_up` 참). `_value`를 되돌리지 않으면 T2의 마지막 추세
  −1이 같은 값 규칙으로 남아 다르다.
- **T6b `test_reseeding_matches_a_fresh_state_at_every_replay_length(length)`**, `length`는 0~4: T2의 봉 10개로 `seed`한 뒤 T3의 처음 `length`봉으로
  다시 `seed`한 상태가 같은 봉으로만 `seed`한 새 상태와 `current()`(NaN 같음)와 `warmed_up`에서 같다. `length` 0은 빈 재seed이며
  `current()`가 초기값과 같고 `warmed_up`이 거짓이다. 두 primitive를 되돌리지 않으면 `length` 1에서 낡은 창으로 밴드가 생겨 다르다.
- **T6c `test_reseeding_leaves_no_residue_from_a_different_price_scale`**: 등록 항목. 종가 `1_000_000.1 + 0.37·(i mod 7)`(i는 0~59) 60봉으로
  `seed`한 뒤 종가 `1.1 + 0.013·(i mod 5)`(i는 0~50) 51봉으로 다시 `seed`하면, `current()`의 다섯 값과 `warmed_up`(참)이 그 51봉으로만 `seed`한
  새 상태와 **정확히** 같다. 이 봉은 `high = close + 1.0`, `low = close · 0.5`다. 어느 한 primitive라도 되돌리지 않으면 앞 가격 규모의 반올림
  잔차가 남아 다르다(V23).
- **T7a `test_invalid_parameters_are_refused_by_both_paths(period, multiplier, error, message)`**: 네 경우 `(0, 1.0, ValueError, "period must be positive")`,
  `(50, 0.0, ValueError, "multiplier must be positive")`, `(1.5, 1.0, TypeError, "period must be int")`, `(True, 1.0, TypeError, "period must be int")`.
  각각 `volatility.bollinger_breakout([봉 하나], period, multiplier)`와 `volatility.BollingerBreakoutState(period, multiplier)`가 그 예외와 문구를 낸다.
  mypy를 위해 잘못된 타입은 `cast`로 넘긴다. 매개변수 하나만 틀리게 한다(둘 다 틀리면 두 경로가 알리는 순서가 다르다, V28).
- **T7b `test_an_empty_direct_batch_is_empty`**: `volatility.bollinger_breakout([]) == []`.
- **T8a `test_the_first_update_after_a_populated_seed_continues_the_batch(seeded)`**, `seeded`는 51, 58, 76: `random_candles(0)`(`indicator_reference.series`)의
  처음 `seeded`봉으로 `seed`한 뒤 다음 봉 하나를 `update`한 값이 `bollinger_breakout(random_candles(0))[seeded]`와 정확히 같다. 51은 warm이 되는
  첫 자리, 58은 돌파 −1, 76은 돌파 +1인 자리이고 세 자리 모두 추세가 −1이다(`callshape.out`). Engine의 실행 시간대 preload 뒤 첫 평가 봉과
  signal-service의 시작 판단 봉이 이 모양이다.
- **T8b `test_period_one_has_bands_on_the_first_candle_but_no_decision`**: 기간 1, 종가 `[10, 12, 11]`. 표 P. 상태는 첫 봉 뒤 `warmed_up` 거짓,
  둘째 봉 뒤 참.
- **T9 `test_returned_values_are_independent_copies`**: 기간 3 상태에 T2의 봉을 넣으며 (1) `update`가 돌려준 dict의 키를 바꿔도 `current()`가
  바뀌지 않고, (2) `current()`가 돌려준 dict를 바꿔도 다음 `current()`가 바뀌지 않으며, (3) 앞서 돌려받은 dict는 뒤의 `update`로 바뀌지 않는다.
- **T10 `test_service_call_shapes_reach_the_documented_outcomes(case)`**: 등록 항목, `random_candles(0)[:60]`, NaN은 `dataclasses.replace(candle, close=NaN)`로
  넣는다. 표 T10. 두 서비스가 상태를 부르는 모양(V16, V26)마다 상태가 내는 결과를 고정한다.
- **T11a `test_the_registered_batch_enforces_the_51_candle_minimum(count)`**, `count`는 0, 50, 51: `DEFAULT_REGISTRY.compute_batch(random_candles(0)[:count], {"Bollinger Breakout"})`가
  0과 50에서 `ValueError(match="requires 51 candles, got <count>")`, 51에서 키가 identifier 하나인 결과를 내고 그 값이 `spec.compute_vectorized`와
  정확히 같다.
- **T11b `test_the_registered_batch_refuses_an_unfinalized_tail`**: 51봉에 `decision_time = candles[49].close_time`을 주면 `UnfinalizedCandleError`.
- **T11c `test_the_registered_batch_selects_by_name_or_identifier`**: `decision_time` 없이 identifier로 고른 결과가 이름으로 고른 결과와 같다(마지막 봉
  종가 시각 대체). `{"Bollinger breakout"}`은 `KeyError(match="not registered")`. `DEFAULT_REGISTRY.resolve_specs("explicit", (), [{"name": "bollinger breakout", "params": {"period": 50, "multiplier": 1.0}}])`는
  등록 항목 하나를 돌려준다(descriptor는 대소문자를 가리지 않는다, `registry.py` `_descriptor_spec`).
- **T12 `test_a_flat_window_after_a_move_keeps_a_rounding_residue_and_the_trend`**: 등록 항목, 종가 99.0 50개 뒤 100.0 120개. 표 H. 두 경로 모두.
- **T13 `test_a_misfiled_registration_is_refused_with_its_identifier`**: `monkeypatch`로 `core_lib.indicators.specs.CATEGORY_SPECS`를 `"trend"`에 새 항목만
  든 mapping으로 바꾸고 `specs._reject_misfiled_specs()`를 부르면 `ValueError`이고 문구가
  `Bollinger Breakout(multiplier=1.0,period=50) declares 'volatility' but lives in 'trend'`다.
- **T14 `test_an_infinite_close_is_warm_but_not_finite_and_poisons_the_window`**: 등록 항목, 종가 `100.0 + (i mod 5)` 60봉 중 55번 봉을 종가와 high
  +∞로 바꾼다. 55번 봉 뒤 상태는 `warmed_up` 참이고 `middle`, `upper`, `lower`가 +∞다. 종가 100.0인 봉 60개를 더 넣으면 `middle`이 NaN이고
  `warmed_up`이 거짓이다. 배치 경로의 같은 index 값이 두 시점 모두 상태와 같다. 이 시험은 이 동작을 바람직하다고 정하는 것이 아니라
  `warmed_up`이 NaN만 보고 유한성은 소비자가 본다는 점(D7, D8)을 고정한다.

**표 A**(기간 3, 배수 1.0; `√2 = 1.4142135623730951`, `√6 = 2.449489742783178`). 각 창의 분산은 `(1/3)·Σ(종가 − 평균)²`다.

| index | 종가 | middle | upper | lower | trend | breakout | 상태 `warmed_up` | 지나는 분기 |
|---|---|---|---|---|---|---|---|---|
| 0 | 10 | NaN | NaN | NaN | 0 | 0 | 거짓 | F3a, F4c |
| 1 | 10 | NaN | NaN | NaN | 0 | 0 | 거짓 | F4a, F1a(앞 추세 0), F2c-3 |
| 2 | 10 | 10 | 10 | 10 | 0 | 0 | 거짓 | F1a(앞 middle NaN), F2c-3 |
| 3 | 10 | 10 | 10 | 10 | 0 | 0 | 참 | F1d, F2c-1(종가 10 = upper 10, 엄격), F2c-4(종가 10 = lower 10, 엄격) |
| 4 | 13 | 11 | 11+√2 | 11−√2 | +1 | +1 | 참 | F1b, F2a-eq(앞 종가 10 = 앞 upper 10) |
| 5 | 13 | 12 | 12+√2 | 12−√2 | +1 | 0 | 참 | F1b, F2c-2(앞 종가 13 > 앞 upper 12.414, 결과를 정하지는 않음) |
| 6 | 10 | 12 | 12+√2 | 12−√2 | +1 | −1 | 참 | F1e(같은 값, +1 유지), F2c-1, F2b(앞 종가 13 > 앞 lower 10.586, 종가 10 < 10.586) |
| 7 | 7 | 10 | 10+√6 | 10−√6 | −1 | 0 | 참 | F1c, F2c-1, F2c-5(앞 종가 10 < 앞 lower 10.586, 종가 7 < lower 7.551이라 결과를 정함) |
| 8 | 10 | 9 | 9+√2 | 9−√2 | −1 | 0 | 참 | F1c, F2c-1(10 < 10.414), F2c-4 |
| 9 | 10 | 9 | 9+√2 | 9−√2 | −1 | 0 | 참 | F1e(같은 값, −1 유지) |

**표 A'**(T3, 표 A의 거울).

| index | 종가 | middle | upper | lower | trend | breakout | 지나는 분기 |
|---|---|---|---|---|---|---|---|
| 0~2 | 10 | 표 A와 같음 | | | 0 | 0 | |
| 3 | 10 | 10 | 10 | 10 | 0 | 0 | F2c-1, F2c-4(종가 10 = lower 10, 엄격) |
| 4 | 7 | 9 | 9+√2 | 9−√2 | −1 | −1 | F2b-eq(앞 종가 10 = 앞 lower 10) |
| 5 | 7 | 8 | 8+√2 | 8−√2 | −1 | 0 | |
| 6 | 10 | 8 | 8+√2 | 8−√2 | −1 | +1 | F2a(앞 종가 7 < 앞 upper 9.414, 엄격하게 아래) |
| 7 | 13 | 10 | 10+√6 | 10−√6 | +1 | 0 | F2c-2(앞 종가 10 > 앞 upper 9.414, 종가 13 > upper 12.449라 결과를 정함), F2c-4 |
| 8 | 10 | 11 | 11+√2 | 11−√2 | +1 | 0 | |
| 9 | 10 | 11 | 11+√2 | 11−√2 | +1 | 0 | F1e(+1 유지) |

**표 G**(등록 항목, 기간 50, 배수 1.0; 종가 100.0 × 50, 200.0, 200.0).

| index | middle | σ | upper | lower | trend | breakout |
|---|---|---|---|---|---|---|
| 48 | NaN | NaN | NaN | NaN | 0 | 0 |
| 49 | 100 | 0 | 100 | 100 | 0 | 0 |
| 50 | 102 | √196 = 14 | 116 | 88 | +1 | +1 |
| 51 | 104 | √384 = 19.595917942265423 | 104+√384 | 104−√384 | +1 | 0 |

index 50: 분산 `(49·2² + 98²)/50 = 196`이고 앞 종가 100 = 앞 upper 100이라 F2a-eq다. index 51: 분산 `(48·4² + 2·96²)/50 = 384`.
index 51의 돌파가 0인 이유는 앞 봉 종가 200이 앞 upper 116보다 높기 때문이며(F2c-2), 판단 봉 종가 200이 upper 123.596보다도 높으므로
F2c-2가 결과를 정한다.

**표 C**(T5, 기간 3, 배수 1.0, 4번 봉 종가 NaN).

| index | 종가 | middle | upper | lower | trend | breakout | 상태 `warmed_up` |
|---|---|---|---|---|---|---|---|
| 0~1 | 10 | NaN | NaN | NaN | 0 | 0 | 거짓 |
| 2 | 10 | 10 | 10 | 10 | 0 | 0 | 거짓 |
| 3 | 13 | 11 | 11+√2 | 11−√2 | +1 | +1 | 참 |
| 4 | NaN | NaN | NaN | NaN | +1 | 0 | 거짓 |
| 5 | 13 | NaN | NaN | NaN | +1 | 0 | 거짓 |
| 6 | 13 | NaN | NaN | NaN | +1 | 0 | 거짓 |
| 7 | 13 | 13 | 13 | 13 | +1 | 0 | 거짓(앞 middle NaN) |
| 8 | 10 | 12 | 12+√2 | 12−√2 | −1 | −1 | 참 |

index 3은 F2a-eq(앞 종가 10 = 앞 upper 10), index 4~7은 F1a(+1 유지)와 F2c-3, index 8은 F2b-eq(앞 종가 13 = 앞 lower 13)다.

**표 P**(T8b, 기간 1, 배수 1.0).

| index | 종가 | middle = upper = lower | trend | breakout | 지나는 분기 |
|---|---|---|---|---|---|
| 0 | 10 | 10 | 0 | 0 | F3a(밴드가 이미 유한함) |
| 1 | 12 | 12 | +1 | 0 | F1b, F2c-1(종가 12 = upper 12, 엄격), F2c-4 |
| 2 | 11 | 11 | −1 | 0 | F1c, F2c-1, F2c-4 |

**표 H**(T12, 등록 항목, 종가 99.0 × 50 뒤 100.0 × 120).

| 계산 | 봉 | middle | upper | lower | trend | breakout |
|---|---|---|---|---|---|---|
| 처음부터 | 130 | 100.0 | 100.00000031449571 | 99.99999968550429 | +1 | 0 |
| `closes[81:]`부터 새로 | 같은 봉(새 계열의 49) | 100.0 | 100.0 | 100.0 | 0 | 0 |

처음부터 계산한 쪽은 99~169번 봉 모두에서 `upper − lower`가 `pytest.approx(6.289914153967402e-07, rel=1e-6)`이고 0보다 크며 돌파가 0이다.
`upper`와 `lower`는 위 값과 `==`로 본다(같은 산술의 골든 값).

**표 T10**(등록 항목, `random_candles(0)[:60]`의 0~59번 봉).

| case | 부르는 모양 | NaN 종가 자리 | 기대 | 해당 서비스 경로 |
|---|---|---|---|---|
| a | `seed(60봉)` | 없음 | `warmed_up` 참, 다섯 값 유한 | Engine 실행 시간대 preload, signal-service 실행 시간대 시작 |
| b | `seed(50봉)` | 없음 | `warmed_up` 거짓 | warm-up 부족 |
| c | `seed(60봉)` | 59(마지막) | `middle` NaN, `warmed_up` 거짓 | 현재 middle 실패 |
| d | `seed(60봉)` | 9(끝에서 51번째) | `middle` 유한(`97.41890242806515`), `warmed_up` 거짓 | 앞 middle 실패 |
| e | `seed(60봉)` | 8(끝에서 52번째) | `warmed_up` 참, 다섯 값 유한 | 창을 벗어난 NaN |
| f | `seed(앞 59봉)` 뒤 `update(59번)` | 30 | 돌려준 `middle`, `upper`, `lower` NaN, `warmed_up` 거짓 | 다른 시간대 시작의 유한성 거부 |
| g | `seed(앞 59봉)` 뒤 `update(59번)` | 9 | 돌려준 다섯 값 유한, `warmed_up` 거짓 | 다른 시간대 시작의 warm 실패 |

### 6.3 연구 코드 대조 시험(C8)

- **R1 `test_the_registered_combination_reproduces_the_research_code(name)`**, 입력 6개로 parametrize:
  - `random-1`, `random-2`, `random-3`, `random-2026`: `mk_bars(600, seed, tf=14_400_000)`.
  - `integer-ties`: 정수 값을 갖는 float 종가 320봉. index 0~59는 `100.0 + i`, 60~159는 `close[i−50]`, 160~219는 앞 종가에서 `2.0`씩 내림,
    220~319는 `close[i−50]`. 봉은 `Bar(i·14_400_000, c, c + 1.0, c − 1.0, c, 1.0)`이고 OHLC가 모두 float다(정수면 `Candle.validate`가 거부한다, V3).
    합이 정확하므로 중심선이 앞 봉과 정확히 같은 봉이 생긴다(V7에서 200개).
  - `nan-close`: `mk_bars(300, 11, tf=14_400_000)`의 150번 봉을 종가 NaN, `high = open·1.002`, `low = open·0.998`인 봉으로 바꾼 것.

  연구 쪽 기대값: `build_features(bars, "BTC/USDT:USDT", "4h", 14_400_000, "A", 50)`의 `center`, `u1`, `l1`, `trend`(`GREEN` 1.0, `PURPLE` −1.0,
  `NONE` 0.0)와 원래 `breakout` 함수로 만든 돌파(index 0은 0.0, `k ≥ 1`에서 `breakout(1, k, bars, f)`가 참이면 1.0, 아니면 `breakout(−1, k, bars, f)`가
  참일 때 −1.0, 그 밖은 0.0). `d1_signals`의 `finite`와 추세·게이지 조건은 대조 대상이 아니다(V6). core-lib 쪽: 같은 `bars`를
  `to_candles(bars, "BTC/USDT:USDT", "4h", 14_400_000)`로 바꾼 후보에 대해 등록 항목의 `compute_vectorized`와, `make_state()`에 봉을 하나씩
  `update`한 결과. 두 경로 모두 모든 index와 다섯 키에서 연구 값과 허용오차 없이 같아야 한다(NaN은 NaN끼리 같다고 본다). 어긋나면 입력
  이름, 경로(`batch` 또는 `state`), index, 키, 기대값, 실제값을 처음 몇 개 담은 `AssertionError`를 낸다. 이 시험은 `orange.config.BAND1_K == 1.0`도
  단언한다.
- **R2 `test_the_parity_inputs_contain_breakouts_ties_and_a_nan_window`**: R1의 입력이 무엇을 담는지만 단언한다. 네 random 입력을 합쳐 연구 돌파 +1과
  −1이 각각 1개 이상이다. `integer-ties`에 `center[t] == center[t−1]`(NaN 아님)이면서 연구 추세가 `GREEN`인 봉과 `PURPLE`인 봉이 각각 1개 이상
  있다. `nan-close`에 index 50 이후 `center`가 NaN인 봉이 있고 그 봉들의 연구 추세가 `NONE`이 아니다. 이 이름은 첫 판의 "모든 분기에 닿는다"를
  대신한다. warm-up, 첫 봉, 엄격 비교의 등호, 앞 봉 등호, 이미 밖인 경우 같은 나머지 분기는 결정적 입력의 T 시험이 맡는다(8.1절).

연구 쪽 밴드는 core-lib의 같은 `bollinger_bands`에서 나오므로(V4) R1의 밴드 비교는 배치 경로의 매개변수(기간 50, 배수 `BAND1_K`)와 상태
경로의 독립 계산을 본다. 밴드 식 자체의 독립 대조는 5.3절의 표준 라이브러리 값이 맡는다.

### 6.4 서비스 시험(C10~C12)

- **E1 `test_registering_an_indicator_changes_only_all_mode_series_records(tmp_path, monkeypatch)`**(backtest-service): preload는 `_BASE` 앞
  1시간봉 60개, 평가 구간은 `_BASE`부터 1시간봉 72개이고 `RunConfig.end = _BASE + 72h`다(가격은 유한하고 `high ≥ max(open, close)`,
  `low ≤ min(open, close)`). 일별 `period_returns`는 equity 곡선의 UTC 날짜마다 마지막 점을 잡아 이웃한 날짜 사이의 수익률을 내므로
  (`core_lib/eval/metrics.py` `daily_returns` 165행, `_daily_points` 62행), 곡선이 UTC 날짜 둘 이상에 걸쳐야 비지 않는다. 4봉 구간
  (2026-01-01 01:00~05:00 UTC)은 날짜가 하나라 비어 있어 같음 단언이 아무것도 증명하지 못한다(V18). 72시간 구간은 날짜 넷에 걸쳐
  수익률 3개를 주며, 날짜 수가 늘어 같음 단언이 볼 값이 많아지므로 그대로 쓴다. `_Strategy`가 `_BASE` 봉에 진입하고 `_BASE + 2h` 봉에서 청산해 거래 하나를 만든다. 두 부분 모두 시험용 `_Catalog`가 받은
  payload, 곧 `runs`(Engine이 `register`에 넘긴 run 메타)와 `summaries`(Engine이 `upsert_summary`에 넘긴 요약)를 본다. 실제 catalog의
  `run_seq`, `evidence_path`, 실행 시각, `computed_at`은 이 payload에 없으므로 E1의 대상이 아니다(H5). 요약 payload는 비교 전에 `run_id`를 뺀다.
  - 첫째 부분: registry를 `R0 = {EMA(period=9), EMA(period=55)}`와 `R1 = R0 + DEFAULT_REGISTRY.get("Bollinger Breakout", {"period": 50, "multiplier": 1.0})`로
    바꿔 `indicator_mode = "all"` run을 한 번씩 돌린다. 단언:
    (1) 카탈로그 run 메타는 `config_hash`와 `resolved_indicators_json`만 다르고 `warmup_candles`는 둘 다 55다.
    (2) R1의 `resolved_indicators_json`은 R0의 목록 맨 앞에 B1의 원소 하나를 넣은 것과 같다(identifier 순서에서 `Bollinger Breakout(...)`이
    `EMA(...)`보다 앞).
    (3) `run_id`를 뺀 요약 payload는 `evidence_hash` 키만 다르고(실제 catalog에서 이 키는 `backtest_run.evidence_hash`에 저장된다), 두 run의 `evidence_hash`가 서로 다르다(B7). 각 run에서 요약 payload의 `evidence_hash` 키,
    `RunResult.evidence_hash`, `deterministic` 행 `detail_json`의 `current_evidence_hash`가 같다.
    (4) 두 Evidence SQLite의 해시 표 중 `BACKTEST_RUN_LOCAL`, `INDICATOR_DEFINITION`, `INDICATOR_SNAPSHOT`, `TRADE_FEATURE_SNAPSHOT`,
    `INTEGRITY_CHECK`를 뺀 모든 표의 행이 같다.
    (5) `BACKTEST_RUN_LOCAL`은 `config_hash`, `resolved_indicators_json`, `created_at`만 다르다.
    (6) R1의 `INDICATOR_DEFINITION`은 R0의 행에 `indicator_key = "bollinger_breakout:multiplier=1,period=50@1h"`, `enabled_reason = "all"`인 행 하나를
    더한 것이다.
    (7) `INDICATOR_SNAPSHOT`: 두 run 모두 `snapshot_seq`가 1부터 빈틈없이 이어지고 `(feature_ts, resolved 순서)`의 순서와 같다. R0는 144행,
    R1은 216행이다. R0에서 평가 봉 `j`(0부터)의 `ema:period=55@1h` 행과 `ema:period=9@1h` 행은 `snapshot_seq`가 `2j+1`과 `2j+2`이고, R1에서
    같은 행은 `3j+2`와 `3j+3`이며 새 키의 행이 `3j+1`이다(B4). `snapshot_seq`를 뺀 나머지 열은 키와 `feature_ts`가 같은 R0 행과 R1 행에서 같다.
    (8) R1의 `TRADE_FEATURE_SNAPSHOT.features_json`에서 새 키를 빼면 R0와 같다.
    (9) `INTEGRITY_CHECK`의 검사 이름과 결과가 같고, `detail_json`이 다른 행은 `deterministic`뿐이다.
    (10) 두 `RunResult`의 `integrity_status`가 같고 `metrics`, `decision`의 `repr`이 같으며, `r_multiples`와 `period_returns`가 같고
    `period_returns`는 비어 있지 않다.
  - 둘째 부분: registry를 `DEFAULT_REGISTRY`와, `DEFAULT_REGISTRY`에서 새 항목만 뺀 registry로 바꿔 `indicator_mode = "auto"` run을 한 번씩
    돌린다. 단언: 정규화 Evidence 바이트(`normalized_bytes`)와 `evidence_hash`가 같고, run 메타 payload(`config_hash` 포함)와 `run_id`를 뺀 요약 payload가
    같으며, `RunResult`의 `metrics`와 `decision`의 `repr`, `r_multiples`, `period_returns`, `integrity_status`가 같다(H5). `RunResult`의 `run_id`와
    `evidence_path`는 비교하지 않는다(실제 catalog는 run마다 새 `run_id`를 주고, `evidence_path`는 `tmp_path`마다 다르다).
- **E2 `test_explicit_bollinger_breakout_runs_and_bad_input_is_refused(tmp_path, monkeypatch, case)`**(backtest-service), `indicator_mode = "explicit"`,
  `explicit_indicators = [EMA(period=9), Bollinger Breakout(period=50, multiplier=1.0)]`:
  - `ok`: preload 55봉. run이 성공하고, `INDICATOR_DEFINITION`에 새 키의 행이 `enabled_reason = "explicit"`로 있으며, 새 키의 `INDICATOR_SNAPSHOT.value_json`이 평가
    봉마다 `spec.compute_vectorized(preload[-51:] + evaluation)`의 같은 봉 값과 정확히 같다. Engine은 preload를 warm-up 봉 수(51)로 잘라
    `seed`하므로(`engine.py` 489~492행) 배치도 같은 첫 봉에서 시작해야 정확한 같음이 보장된다(D22). 55봉 전체로 계산한 배치와의
    정확한 같음은 보장되지 않는다(이 고정 입력에서는 우연히 같다, `<S>/proto/e2_probe.py`).
  - `nan`: preload 55봉 중 마지막 봉의 종가를 NaN으로 바꾸면 `ValueError(match="canonical JSON does not support non-finite numbers")`(V25).
  - `short`: preload 50봉이면 `ValueError(match="insufficient warm-up history: BTCUSDT 1h requires 51, got 50")`.
- **G1 `test_live_bollinger_breakout_start_and_poll_paths(case)`**(signal-service): 새 항목을 선언하는 probe 전략(기존 `_ProbeStrategy`의 하위 클래스, 판단은
  하지 않고 `market_data`를 기록)과 기존 `_Feed`, `_MultiTimeframeFeed`를 쓴다.
  - `ok`: 실행 시간대 선언, 전략 `min_history` 1, 유한한 1시간봉 52개. `start`가 성공하고 전략이 받은 값이 `bollinger_breakout(52봉)[-1]`과 정확히 같다.
    1시간봉 하나를 더하고 `poll`하면 받은 값이 `bollinger_breakout(53봉)[-1]`과 같다.
  - `seed_nan`: `ok`와 같되 51번째 봉(시드의 마지막)의 종가가 NaN이면 `start`가 `ValueError(match="did not warm up")`.
  - `poll_nan`: `ok`처럼 시작한 뒤 더한 봉의 종가가 NaN이면 `poll`이 `ValueError(match="non-finite")`.
  - `other_nan`: 4h 선언, 4h 이력의 마지막 봉 종가가 NaN이면 `start`가 `ValueError(match="non-finite")`(준비 전 거부).
  - `other_old_nan`: 4h 선언, 4h 이력의 끝에서 51번째 봉 종가가 NaN이면 `start`가 `ValueError(match="did not warm up")`.
  - `short`: 실행 시간대 선언, 유한한 1시간봉 51개면 `ValueError(match="insufficient finalized history: requires 52, got 51")`.
  - `aged_nan`: 전략 `min_history` 60, 1시간봉 61개 중 시드의 가장 오래된 봉 종가가 NaN이면 `start`가 성공하고 받은 값이 `bollinger_breakout(61봉)[-1]`과
    같다.
  - `unchanged`: 새 항목을 선언하지 않는 기존 `_ProbeStrategy`(`EMA(period=9)` 선언)로, `indicators=DEFAULT_REGISTRY`인 서비스와
    `indicators=`(DEFAULT_REGISTRY에서 새 항목만 뺀 registry)인 서비스를 같은 1시간봉으로 `start`하고 한 번 `poll`한다. 두 서비스의 `_Sink`에
    저장된 신호(`PersistedSignal`)가 같다(H5, `g1_unchanged_probe.py`에서 관찰).
- **K1 `test_series_lookup_is_exact_and_an_unknown_name_is_one_json_error`**(trading-plugins): `subprocess`로 `python -m trading_plugins.facts series "Bollinger Breakout"`을
  부르면 exit 0, stderr 빈 문자열, stdout이 항목 하나(`min_history` 51, `kind` `indicator`)인 JSON 목록이다. `series "Bollinger breakout"`이면 exit 1,
  stderr 빈 문자열, stdout이 `{"error": "unknown series: Bollinger breakout"}`다.

## 7. 하지 않는 것

| # | 하지 않는 것 | 이유 |
|---|---|---|
| N1 | 전략 작성, 능력 변경(`series.history_depth` 등), 2배 밴드, 회귀선 계열 | issue #65의 범위 밖(#69, #66, #67, #68). |
| N2 | `scripts/research/orange/`와 `docs/research/` 변경 | OBJECTIVE. 대조 시험 파일 하나만 `scripts/research/tests/`에 더한다. |
| N3 | `BollingerBandsState`가 NaN 창에서 앞 값을 돌려주는 동작(V2) 고치기 | 기존 등록 항목의 동작이 바뀐다(H1). 기록만 하고 고칠지는 별도 issue의 몫이다. |
| N4 | `docs/fullspec/A1_indicator_inventory.md`와 `indicator_reference/__init__.py` docstring의 "93 systems" 고치기 | 이 변경 전부터 어긋난 과거 기록이며 시험이 읽지 않는다. |
| N5 | `facts.py`, `capabilities.py`, 엔진, signal-service, 카탈로그, Evidence 스키마의 **제품 코드** 변경 | 새 항목은 기존 경로로 노출된다(S3a, S3b, S4). 그 서비스들에는 시험만 더한다(D21). |
| N6 | 연구 결과와 엔진 결과의 거래 단위 대조 | 시작 봉이 다르면 밴드는 반올림 오차 안에서만 같고 추세가 다를 수 있다(D22). 그 대조는 전략을 만든 뒤 `verify-strategy`의 몫이다(#69). |
| N7 | 데이터베이스 접근 | 모든 새 시험은 합성 자료만 쓴다. E1과 E2는 시험용 메모리 catalog와 `tmp_path`의 SQLite를 쓴다. |
| N8 | 새 상태에 NaN과 무한대 입력 검사 더하기 | 배치 경로, 연구 코드와 달라진다(D8). 소비자의 기존 검사가 멈춘다. |
| N9 | dev 카탈로그에 이미 있는 `all` run 세기 | 이 단계는 데이터베이스를 읽지 않는다. 저장된 run은 고쳐 쓰이지 않으므로 보존 요구에 영향이 없다(0.2절). |
| N10 | 다른 지표에 대한 서비스 경로 시험 더하기 | G1과 E2는 새 항목만 본다. 일반 경로 자체는 바뀌지 않는다. |

## 8. 시험 계획

### 8.1 경로와 분기별 시험

| 경로·분기 | 시험 | 상태 | 기대 결과 |
|---|---|---|---|
| S1 정상 등록 | `test_registry_contains_required_coverage_and_pinned_authority`, `test_each_category_registers_exactly_what_its_own_module_expects`, `test_the_registry_is_exactly_the_eight_category_modules_gathered`, `test_resolve_enabled_supports_auto_explicit_and_all`, `test_resolve_specs_is_the_single_descriptor_and_mode_interpreter`, T1 | existing(C3로 기대값 갱신), new | registry 94개, identifier 집합이 손으로 적은 집합과 같음, `all` 선택이 94개, 새 항목 version `1.0.0`, `pinned_impl`에 `§`. |
| S1 범주 불일치 거부 | T13, 인수 파괴 M14 | new | `_reject_misfiled_specs()`가 identifier, 선언 범주, 소유 모듈을 담은 `ValueError`를 낸다. M14에서는 `core_lib.indicators` import가 그 오류로 실패한다. |
| S1 중복 identity 거부 | `test_register_rejects_duplicate_identity` | existing | 일반 가드, 바뀌지 않음. 새 키가 기존 키와 다름은 T1의 `get`이 보인다. |
| S2a 정상 배치(51봉) | T11a(51), `test_all_registered_indicators_match_on_long_seeded_random_streams`, `..._on_flat_streams` | new, existing(자동 포함) | 결과 키 하나, 값이 `compute_vectorized`와 정확히 같음. 두 경로가 4 seed와 평탄 계열에서 `isclose` 안에서 같음. |
| S2a 이력 부족(0봉, 50봉) | T11a(0, 50) | new | `requires 51 candles, got 0`과 `got 50`. |
| S2a 미확정 봉 | T11b, `test_batch_rejects_insufficient_history_and_unfinalized_tail` | new, existing | `UnfinalizedCandleError`. |
| S2a `decision_time` 없음 | T11c | new | 마지막 봉 종가 시각을 써서 성공. |
| S2a 없는 이름 | T11c, `test_resolve_specs_rejects_invalid_or_empty_descriptor_selection` | new, existing | `KeyError ... not registered`. |
| S2a 입력 채널 건너뜀 | T1(`required_inputs == ()`), `test_batch_skips_specs_without_their_declared_input_channels` | new, existing | 새 항목에는 닿지 않는 분기. 일반 동작은 기존 시험. |
| S2b 정상 직접 계산 | T2~T5, T12, R1 | new | 표 A, A', G, C, H, 연구 값. |
| S2b multiplier 오류 | T7a | new | `ValueError("multiplier must be positive")`, 두 경로. |
| S2b period 타입 오류 | T7a(1.5, `True`) | new | `TypeError("period must be int")`, 두 경로. |
| S2b period 값 오류 | T7a(0) | new | `ValueError("period must be positive")`, 두 경로. |
| S2b 빈 입력 | T7b | new | `[]`. |
| S3a `auto`, 새 항목 해석 안 됨 | E1 둘째 부분 | new | 정규화 Evidence 바이트, `evidence_hash`, 시험용 catalog의 run 메타 payload와 `run_id`를 뺀 요약 payload, `period_returns`, `RunResult`의 `metrics`, `decision`, `r_multiples`, `integrity_status`가 같음(H5). |
| S3b 새 항목을 선언하지 않는 전략 | G1 `unchanged` | new | 저장 신호가 registry에 새 항목이 있든 없든 같음(H5). |
| S3a `explicit` 선택 | E2 `ok` | new | 정의 행 `enabled_reason = "explicit"`, 스냅샷 값이 배치와 같음. |
| S3a `all` 선택 | E1 첫째 부분 | new | B1~B7만 다르고 나머지는 같음(H4). |
| S3a warm-up 부족 | E2 `short`, `test_indicator_mode_changes_selection_and_longest_history_owns_warmup`(`match="requires 21"`, `test_engine_and_harness.py` 2289행) | new, existing | `insufficient warm-up history ... requires 51, got 50`. |
| S3a 비유한 OHLCV 거부 | E2 `nan` | new | `canonical JSON does not support non-finite numbers`, preload 전. |
| S3a 실행 시간대 preload와 `warmed_up` 참 | E1, E2 `ok`, T10 a | new | run 성공. |
| S3a 실행 시간대 `did not warm up` | T10 b, c, d(상태 결과) | new | Engine에서는 유한한 51봉 이상이 보장되어 닿지 않는다(V25). 상태가 어떤 입력에서 거짓이 되는지는 T10이 고정한다. |
| S3a 다른 시간대 preload(`seed[:-1]`, `update`, 유한성, `warmed_up`) | T10 f, g(상태 결과), T8a, `test_multi_timeframe_series_aligns_without_future_values_and_records_its_source` | new, existing | 상태 결과는 T10, 이어지는 값은 T8a, Engine의 일반 경로는 기존 시험(`EMA(period=9)`@4h). NaN 거부는 Engine에서 닿지 않는다(V25). |
| S3a 평가 봉 갱신과 유한성 검사 | E1, E2 `ok`, `test_engine_accepts_a_standard_undefined_indicator_output_and_records_null` | new, existing | 출처에 NaN과 무한대가 없는 입력에서 다섯 값 유한. 극단적 크기의 유한 입력에서 생기는 float 범위 초과는 이 계획 밖이다(0.4절). 일반 거부 규칙은 기존 시험이 `_assert_finite_indicator`를 직접 부르며 본다. |
| S3a 다른 시간대 재사용과 전진 | `test_multi_timeframe_series_aligns_without_future_values_and_records_its_source`, T9 | existing, new | 일반 경로는 기존 시험. 재사용되는 dict가 뒤의 `update`로 바뀌지 않음은 T9. |
| S3a 스냅샷, 정의, 거래 특징 기록 | E1 | new | B3, B4(`snapshot_seq`의 정확한 번호 포함), B5. |
| S3a Evidence 해시와 카탈로그 기록 | E1 | new | `all`에서는 해시가 바뀌고 요약 payload는 `run_id`를 뺀 뒤 `evidence_hash` 키만 다름(E1이 시험 카탈로그의 payload를 비교하며 `run_id`를 제외, 그 값은 `backtest_run.evidence_hash`에 저장되고 `backtest_summary`에는 그 열이 없음, B7). `deterministic` 행이 그 해시를 적음(B6). |
| S3b `auto` 선언으로 선택, 시작 성공과 `poll` | G1 `ok` | new | 받은 값이 배치의 마지막 값과 같음. |
| S3b 이력 부족 | G1 `short` | new | `requires 52, got 51`. |
| S3b 실행 시간대 현재 middle 실패 | G1 `seed_nan`, T10 c | new | `did not warm up`. |
| S3b 실행 시간대 앞 middle 실패 | T10 d | new | 상태 `warmed_up` 거짓. 서비스는 `seed_nan`과 같은 검사(276행)로 멈춘다. |
| S3b 창을 벗어난 NaN | G1 `aged_nan`, T10 e | new | 시작 성공, 값이 배치와 같음. |
| S3b 다른 시간대 준비 전 유한성 거부 | G1 `other_nan`, T10 f | new | `non-finite`. |
| S3b 다른 시간대 warm 실패 | G1 `other_old_nan`, T10 g | new | `did not warm up`. |
| S3b `_process` 갱신 거부 | G1 `poll_nan` | new | `non-finite`. |
| S3b 다른 시간대 재사용과 전진 | `test_live_multi_timeframe_alignment_uses_the_same_resolved_key`, T9 | existing, new | 일반 경로는 기존 시험. |
| S3b, S3a 무한대 종가 | T14 | new | `warmed_up` 참이면서 비유한, 창을 벗어난 뒤 NaN. 두 서비스의 검사는 `math.isfinite`다(V16, V26). |
| S3c 상태 계산 | T2~T5, T8, T9, T10, T12, T14, 기존 parity | new, existing | 표대로. |
| S4 정상 노출 | K1, `test_series_match_both_registries_entry_for_entry`, Q6 | new, existing | 항목 하나, exit 0. |
| S4 없는 이름 | K1 | new | `{"error": "unknown series: Bollinger breakout"}`, exit 1, stderr 빈 문자열. |
| S5 연구 대조 일치 | R1(6개) | new | 모든 입력, 경로, index, 키에서 같음. |
| S5 불일치 출구 | 인수 파괴 M5, M6 | 7단계 | M5: R1 `integer-ties`가 두 경로 모두 index 60, 키 `trend`(기대 1.0, 실제 0.0)로 실패. M6: R1 `nan-close`가 index 150, 키 `trend`(기대 −1.0, 실제 0.0)로 실패(V31). |
| S5 입력의 내용 | R2 | new | 돌파 두 부호, 두 부호의 같은 값 유지, NaN 창의 추세 유지. |
| F1a(앞 추세 0, +1, −1) | T2(1, 2), T5(4~7), R1 `nan-close`(150~200) | new | 0, +1, −1 유지. |
| F1b | T2(4, 5), T4(50), T8b(1) | new | +1. |
| F1c | T2(7, 8), T5(8), T8b(2) | new | −1. |
| F1d | T2(3), T12(새로 계산한 쪽) | new | 0 유지. |
| F1e(+1과 −1) | T2(6, 9), T3(9), T12(처음부터, +1 유지), R1 `integer-ties` | new | 정해진 값 유지. |
| F2a(앞 종가가 앞 upper보다 엄격하게 아래) | T3(6), R1 | new | +1. |
| F2a-eq | T2(4), T4(50), T5(3) | new | +1. |
| F2b(엄격) | T2(6), R1 | new | −1. |
| F2b-eq | T3(4), T5(8) | new | −1. |
| F2c-1 같음(엄격 비교) | T2(3), T8b(1, 2) | new | 0. |
| F2c-1 미만 | T2(6, 7, 8) | new | 0. |
| F2c-2(결과를 정함) | T4(51), T3(7) | new | 0. 결과를 정하지 않는 경우는 T2(5). |
| F2c-3 | T2(1, 2), T5(4~7), R1 `nan-close` | new | 0. |
| F2c-4 같음(엄격 비교) | T2(3), T3(3), T8b(1, 2) | new | 0. |
| F2c-4 초과 | T2(8), T3(7) | new | 0. |
| F2c-5(결과를 정함) | T2(7) | new | 0. |
| F3a | T2, T4, T5(index 0), T8b(index 0, 밴드가 유한한데도 판정 0) | new | 0과 0. index −1을 읽지 않음의 돌파 쪽은 코드 읽기(I2). |
| F3b | T2~T5 index 1 이상 | new | 표대로. |
| F3e | T7b | new | `[]`. |
| F4a, F4b | T2~T5, T14(F4b 무한대) | new | 표대로. |
| F4c | T2(index 0), T6b(`length` 0과 1) | new | 0과 0. |
| F4d | T8a, G1 `ok` | new | 배치와 같음. |
| F4e | T4(50봉), T5(4~7), T10 b, c, d, f, g | new | 거짓. |
| F4f | T4(51봉), T10 a, e, T14 | new | 참. |
| F5 | E1(`all`, `auto` 미해석), E2(`explicit`), G1(`auto` 선언) | new | 0.2절과 0.3절대로. |
| seed 되돌리기 | T6a, T6b, T6c | new | 새 상태와 같음. |
| 돌려준 값의 독립성 | T9 | new | 서로 영향 없음. |
| 미래 봉 불사용 | `test_truncating_the_future_does_not_change_the_present` | existing(자동 포함) | 잘라도 마지막 값이 같다. |
| 밴드 식의 외부 대조 | `test_values_match_an_outside_implementation`(3개), `test_every_registered_output_is_covered_by_the_outside_comparison` | existing(자동 포함, C3로 값 추가) | 5.3절 값과 `rel=1e-9`. 다섯 키 모두 비교 표 셋 중 하나에 있음. |
| 보존 H1~H6 | Q1, Q7, Q9, Q10, Q11, E1 | existing, new, 명령 | 0.3절. |

### 8.2 바뀌는 시험 수(예상, 5단계 QA에서 실제 실행으로 확인)

| 명령 | 지금 | 예상 | 차이의 내역 |
|---|---|---|---|
| `.venv/bin/python -m pytest services/core-lib/tests -q` | 1615 passed | 1662 passed | 자동 포함 10(random parity 4, 평탄 parity 1, warm-up 1, 외부 대조 3, 미래 봉 1)과 C7의 37(T1~T5 5, T6a 1, T6b 5, T6c 1, T7a 4, T7b 1, T8a 3, T8b 1, T9 1, T10 7, T11a 3, T11b 1, T11c 1, T12 1, T13 1, T14 1). 숫자를 바꾼 세 시험은 수가 늘지 않는다. |
| `.venv/bin/python -m pytest scripts/research/tests -q` | 69 passed | 76 passed | R1 6과 R2 1. |
| backtest-service 몫 | 구현 전 `main`에서 잰 수 | 그 수 + 4 | E1 1, E2 3. |
| signal-service 몫 | 구현 전 `main`에서 잰 수 | 그 수 + 8 | G1 8. |
| trading-plugins 몫 | 구현 전 `main`에서 잰 수 | 그 수 + 1 | K1 1. |
| `.venv/bin/python -m trading_plugins.facts series` | 154 항목, 지표 93 | 155 항목, 지표 94 | 새 항목 1. |

### 8.3 인수 시험(7단계)용 파괴와 검출

"관찰" 열은 시제품에 같은 파괴를 넣은 `mutation.out`의 결과이고, "예측" 표시는 코드 읽기로 정한 기대다. 7단계가 실제 구현에서 다시
확인한다. 파괴가 잡히지 않으면 시험이 없는 것인지 파괴가 무효인지 먼저 가리고 어느 쪽인지 적는다.

| # | 파괴 | 잡는 시험 | 근거 |
|---|---|---|---|
| M1 | `previous_close <= previous_upper`를 `<`로 | T2(4), T4(50), T5(3), T12 | 관찰. R1은 잡지 못한다(여섯 입력 모두 앞 종가가 앞 upper와 정확히 같은 봉이 없다). |
| M2 | `previous_close >= previous_lower`를 `>`로 | T3(4), T5(8) | 관찰 |
| M3 | `close > upper`를 `>=`로 | T2(3), T3(3), T8b | 관찰. parity는 두 경로가 같은 함수를 공유해 잡지 못한다(D11). |
| M4 | `close < lower`를 `<=`로 | T2(3), T3(3), T8b | 관찰 |
| M5 | `_bollinger_trend`에서 같은 값일 때 0.0 | T2, T3, T12, R1 `integer-ties` | 관찰. S5 불일치 출구의 지정 파괴(index 60, `trend`). |
| M6 | `_bollinger_trend`의 NaN 분기에서 0.0 | T5, R1 `nan-close` | 관찰. S5 불일치 출구의 지정 파괴(index 150, `trend`). |
| M7 | 배치 경로가 앞 봉 밴드 대신 이 봉의 밴드로 돌파를 판정 | T2, T3, 기존 random parity, R1(random 넷과 `nan-close`) | 관찰. T4는 잡지 못한다(50번 봉은 결과가 같고, 51번 봉은 앞 종가 200이 이 봉 upper 123.6보다도 높아 결과가 같다). |
| M8 | 상태와 spec의 `min_history`를 모두 50으로 | T1, `test_warmed_up_state_agrees_with_declared_min_history`, `test_min_history_and_seed_warmup` | 예측 |
| M9 | spec의 `min_history`만 50으로 | T1, `test_every_spec_min_history_matches_its_state_min_history` | 예측 |
| M10a | `seed`가 `_value`를 되돌리지 않음 | T6a, T6b, T6c | 관찰 |
| M10b | `seed`가 두 primitive를 모두 되돌리지 않음 | T6b, T6c | 관찰. 첫 판의 T6(=T6a)은 잡지 못한다. |
| M10c | `seed`가 `SmaState`만 되돌리지 않음 | T6c | 관찰. T6a와 T6b는 잡지 못한다(V23). |
| M10d | `seed`가 `StdevState`만 되돌리지 않음 | T6b, T6c | 관찰 |
| M11 | 상태가 `BollingerBandsState`를 감싸도록 바꿈 | T5, R1 `nan-close` | 관찰 |
| M12 | spec의 매개변수를 `multiplier=2.0`으로 | R1, T4, 외부 대조 3개, 등록 identity 시험 | 예측 |
| M13 | `indicator_reference/volatility.py`에서 새 identifier를 지움 | `test_registry_contains_required_coverage_and_pinned_authority`, `test_each_category_registers_exactly_what_its_own_module_expects` | 예측 |
| M14 | 새 spec의 `category`를 `"systems"`로 | `core_lib.indicators` import의 `ValueError`로 core-lib 시험 모듈 전부가 수집 단계에서 실패, T13이 문구를 고정 | 예측 |
| M15 | 위쪽 돌파의 앞 봉 조건을 지움(`close > upper`만) | T3(7), T4(51), T12, R1(여섯 입력) | 관찰 |
| M16 | 아래쪽 돌파의 앞 봉 조건을 지움(`close < lower`만) | T2(7), R1(여섯 입력) | 관찰 |
| M17 | `update`가 `_value` 자체를 돌려줌 | T9 | 관찰 |
| M18 | `current`가 `_value` 자체를 돌려줌 | T9 | 관찰 |
| M19 | populated `seed` 뒤 첫 `update`의 두 판정을 0.0으로 강제(첫 판 F3을 글자대로 따른 구현) | T6a, T6b, T6c, T8a | 관찰 |
| M20 | 배치 경로가 index 0에서도 `[t − 1]`(마지막 봉)을 읽음 | T8b | 관찰(추세 쪽이 −1이 된다) |
| M21 | spec의 `min_history`를 201로 | E1(`all` run의 warm-up이 55에서 201로 바뀌거나 이력 부족으로 실패), T1 | 예측 |

**잡히지 않는 것이 맞는 불변식(인수 파괴 목록에서 뺀다).** 아래는 공개 API로 관찰할 수 없으므로 "모든 파괴가 시험에 잡힌다"는
요구에서 제외하고, 코드 리뷰(6단계)가 소스에서 확인한다.

| # | 불변식 | 관찰할 수 없는 이유 |
|---|---|---|
| I1 | `seed`가 `_last_close`와 `_prior_middle`도 되돌린다(첫 판의 M10x) | `_value`가 되돌려지면 다음 `update`의 앞 봉 밴드가 NaN이라 낡은 `_last_close`는 비교에서 거짓이 되고, `_prior_middle`은 읽히기 전에 매 `update`가 덮어쓴다. 빈 재seed 뒤에도 `warmed_up`은 `_value`의 NaN `middle` 때문에 거짓이다. 두 필드를 되돌리는 것은 읽는 사람을 위한 것이다. |
| I2 | 배치 경로의 index 0 분기는 돌파 판정에서도 index −1을 읽지 않는다 | 기간이 2 이상이면 index 0의 밴드가 NaN이라 비교가 거짓이고, 기간 1이면 `close[0] > upper[0] = close[0]`이 늘 거짓이라 어떤 입력에서도 결과가 같다. 추세 쪽은 M20과 T8b로 관찰된다. |

## 9. 검증 명령과 기대 출력

| # | 명령(저장소 루트, 따로 적은 경우 제외) | 기대 출력 |
|---|---|---|
| Q1 | `.venv/bin/python -m pytest services -q` | exit 0. 서비스별 증가는 8.2절대로다. 숫자를 바꾼 세 시험 말고 기존 시험의 단언은 바뀌지 않았다. |
| Q2 | `.venv/bin/python -m pytest scripts/research/tests -q` | `76 passed`, exit 0. |
| Q3 | `.venv/bin/ruff check services scripts/research`, `.venv/bin/ruff format --check services scripts/research` | 둘 다 exit 0. |
| Q4 | 바뀐 서비스 디렉터리마다 `../../.venv/bin/mypy`(`services/core-lib`, `services/backtest-service`, `services/signal-service`, `services/trading-plugins`) | 넷 다 exit 0. |
| Q5 | `cd scripts/research && ../../.venv/bin/mypy` | exit 0. |
| Q6 | `.venv/bin/python -m trading_plugins.facts series "Bollinger Breakout"` | `[{"kind": "indicator", "min_history": 51, "name": "Bollinger Breakout", "params": {"multiplier": 1.0, "period": 50}, "pinned_impl": "technical_indicators_calc_spec.md §3.13 ..."}]`, exit 0. |
| Q7 | `.venv/bin/python -m trading_plugins.facts series`의 JSON 목록에서 `name`이 `Bollinger Breakout`인 원소를 빼고 `json.dumps(..., allow_nan=False, ensure_ascii=False, sort_keys=True)`로 다시 쓴 줄을 `<S>/proto/facts_series_before.json`과 비교 | 바이트 단위로 같다(H6). |
| Q8 | `git diff --name-only --diff-filter=AM main...HEAD`의 파일마다 `wc -c` | 모든 파일이 1,048,576바이트 미만이다. |
| Q9 | `git diff --numstat main...HEAD -- services/core-lib/core_lib/indicators/volatility.py services/core-lib/core_lib/indicators/specs/volatility.py services/backtest-service/tests/test_engine_and_harness.py services/signal-service/tests/test_signal_generation.py services/trading-plugins/tests/test_facts.py` | 다섯 파일 모두 삭제 줄 수 0. |
| Q10 | `git diff --name-status main...HEAD` | C1~C12, 이 설계 문서, 인수 시험 기록, `.claude/OBJECTIVE.md` 말고는 없다. 특히 `services/core-lib/pyproject.toml`(D19), `scripts/research/orange/`, `docs/research/`, 다른 서비스의 제품 코드가 목록에 없다. |
| Q11 | `.venv/bin/python <S>/proto/existing_outputs.py`의 출력을 `<S>/proto/existing_outputs_before.txt`와 `diff` | 차이 없음(H1). |
| Q12 | `grep -rn -e "^from orange" -e "^import orange" -e "^from scripts" -e "^import scripts" services` | 출력 없음(`services/`의 시험은 연구 코드를 import하지 않는다). |

## 10. 닫는 조건

- `Bollinger Breakout(multiplier=1.0,period=50)`이 registry에 있고 facts `series`에 보인다(Q6, K1).
- 표준 문서에 §3.13이 있고 J1~J8이 반영되어 있으며, 등록 항목의 `pinned_impl`이 §3.13을 가리킨다.
- T1~T14, R1, R2, E1, E2, G1, K1과 자동 포함 시험이 통과한다(Q1, Q2).
- 보존 요구 H1~H6이 지켜졌다(Q1, Q7, Q9, Q10, Q11, E1).
- Q3~Q5와 Q12가 기대대로다.
- Codex 설계 검토(이 판에 대한 지적 항목 확인 포함)와 Codex 코드 리뷰가 각각 Blocking 0이다.
- 7단계에서 8.3절의 파괴 M1~M21이 모두 잡히고 되돌려진다. I1과 I2는 이유를 적고 제외한다. 잡히지 않는 유효한 파괴가 나오면 시험을
  더한 뒤 다시 확인한다.
- Q8이 기대대로이고 PR이 열려 있으며 병합하지 않았다.

## 11. Codex 설계 검토 결과와 처리

### 11.1 첫 검토(전체)

검토: Codex `gpt-6.2-sol`, 첫 판 전체에 대한 한 번(`<S>/codex/findings_full.txt`), Blocking 8건과 Non-blocking 3건. 아래 "판정"은 이 판이 코드와
probe로 직접 확인한 결과다. 첫 판의 잘못은 모두 첫 판 설계의 몫이다.

| # | 지적 | 판정 | 누구의 잘못과 맞는 사실 | 바꾼 곳 |
|---|---|---|---|---|
| 1 | 평탄 창 규칙이 연구 계산과 모순된다 | 맞음 | 첫 판의 D6과 §5.2가 "밴드 폭이 0인 창에서 `upper = lower = middle`"을 계산값에 대해 단정했다. 99.0 50개 뒤 100.0 120개의 130번 봉은 `upper` 100.00000031449571, `lower` 99.99999968550429, 추세 +1이고, `closes[81:]`부터 새로 계산하면 세 값이 100.0이고 추세 0이다(V24). 정확한 붕괴는 수학적 성질이고 계산에서는 시작부터 평탄한 계열에서만 성립한다. V9의 random 관찰은 이 경우를 묶어 주지 못한다. | D6, D22, §5.2의 평탄 창과 이력 의존 문단, V9, V24, T12, 표 H |
| 2 | 기존 `all` 설정의 Evidence가 바뀐다 | 맞음 | 첫 판의 0절 "money-path 아님"과 V18이 틀렸다. 실제 Engine 비교(V18)에서 Codex가 짚은 `resolved_indicators_json`, `config_hash`, `snapshot_seq` 말고도 `INDICATOR_DEFINITION` 행 추가, `TRADE_FEATURE_SNAPSHOT.features_json`, `deterministic` 행의 `detail_json`, Evidence 해시가 바뀐다. 주문, 체결, 사이징과 지표값을 담지 않는 모든 표는 같다. 성공하는 `all` 시험이 없다는 지적도 맞다. | 0절 전체(B1~B8, H1~H6, 0.4), V17, V18, D19, D20, F5, E1 |
| 3 | S3의 호출 순서가 틀리고 두 서비스 경로가 새 항목으로 시험되지 않는다 | 대부분 맞음, 한 부분 틀림 | 맞는 부분: 첫 판 S3은 `_prepare_indicator_states`, 실행 시간대와 다른 시간대 preload의 순서 차이, `explicit` 선택을 그리지 않았고 signal-service를 같은 검사로 그렸다. signal-service는 `auto`만 쓰고 `undefined_outputs` 없는 자기 검사를 쓴다(V26). 틀린 부분: Codex가 시제품으로 재현한 세 결과(실행 시간대 preload 끝의 NaN은 `did not warm up`, 다른 시간대는 `non-finite`, preload 뒤 NaN은 갱신의 `non-finite`)는 **실제 backtest Engine에서는 일어나지 않는다.** Engine은 `_record_source_snapshots`가 `preload()`보다 먼저 비유한 OHLCV를 `canonical JSON does not support non-finite numbers`로 거부한다(V25, 실제 Engine으로 일곱 자리 모두 확인). 그 세 결과는 signal-service에서 일어난다. | S3a, S3b, S3c, F4, V16, V25, V26, D8, T10, E2, G1, 8.1절의 S3a와 S3b 행 |
| 4 | S2가 잘못된 매개변수를 늘 올바른 값을 넘기는 경로에 두었고 registry 진입점이 시험되지 않는다 | 맞음 | 첫 판 S2가 registry 배치와 직접 계산을 한 그림에 섞었다. 두 경로 모두 정수가 아닌 period에 `TypeError`를 내는 것, 빈 직접 배치가 `[]`이고 빈 `compute_batch`가 `ValueError`인 것, `decision_time` 대체, 없는 이름의 `KeyError`를 확인했다(V28). 입력 채널 건너뜀은 이 항목에 닿지 않는다. | S2a, S2b, F3, V1, V28, T7a, T7b, T11a~c |
| 5 | F3을 글자대로 따르면 첫 실시간 갱신이 틀린다 | 맞음 | 첫 판 F3의 "state path: first update after seed?" 분기는 코드에 없는 분기이고 populated seed 뒤 첫 갱신을 0으로 만들게 읽힌다(그 구현을 M19로 넣으면 T6과 T8a가 잡는다). 기간 1의 첫 봉은 밴드가 유한한데 판정은 0이다(표 P). "both finite"는 NaN 검사를 과장했고, 무한대 종가는 `Candle.validate`를 지나 `warmed_up` 참과 무한대 밴드를 낸다(V27). | F3, F4, S3c, D7, D8, T8a, T8b, T14, 표 P |
| 6 | T6이 primitive 되돌리기 파괴를 잡지 못한다 | 맞음, 그리고 더 있음 | 첫 판 T6은 두 primitive를 함께 되돌리지 않는 파괴도, 하나만 되돌리지 않는 파괴도 잡지 못한다. Codex가 권한 "다시 넣는 봉 0~4개 비교"(T6b)는 두 primitive를 함께 빼거나 `StdevState`만 뺀 경우를 잡지만 **`SmaState`만 뺀 경우는 잡지 못한다**(V23). 그것은 가격 규모가 다른 이력 뒤의 재seed(T6c)로만 드러난다. M10x는 불변식 I1로 옮겼다. 빈 재seed와 돌려준 dict의 독립성도 시험에 맞췄다. | T6a~c, T9, V23, M10a~d, M17, M18, I1 |
| 7 | S1, S4, S5의 오류 경로에 시험이 없다 | 맞음 | 첫 판은 범주 불일치를 설치된 목록의 빈 결과로만 보였고, facts의 없는 이름을 "시험 없음"으로 두었고, S5의 불일치 출구를 성공 parity에만 맞췄다. | T13, M14, K1, S4, S5, M5와 M6의 지정(V31), 8.1절 |
| 8 | R2가 분기 범위를 과장하고 두 파괴 예측이 틀렸다 | 맞음 | 시제품으로 확인했다. M1은 R1의 여섯 입력 어디서도 잡히지 않고, M7은 T4에서 잡히지 않는다(V31). `integer-ties`의 `100 + i`는 정수라 `Candle.validate`가 거부한다(V3). 이 판은 또 F2c-2와 F2c-5가 결과를 **정하는** 봉을 따로 찾았다(T4의 51과 T3의 7, T2의 7). | R1의 `integer-ties` 조리법, R2의 이름과 단언, F2, 표 A와 A'의 분기 열, 8.1절의 F 행, 8.3절의 M1과 M7 |

Non-blocking 처리.

| # | 지적 | 판정과 처리 |
|---|---|---|
| 1 | 기존 인터페이스와 호출 화살표를 실제대로 | 맞음. `identifier`와 `warmed_up`을 property로, `_vectorized`와 `_state_factory`, `compute_batch`의 키워드 전용 인자와 기본값, `_assert_finite_indicator`의 static 서명과 `undefined_outputs` 기본값을 4.1절에 적었다. S4는 `_arguments`가 payload를 `main`에 돌려주고 `main`이 `_write`로 쓰는 순서로 고쳤다. S5는 롱 돌파가 참이면 숏을 묻지 않는 단락을 그렸다. |
| 2 | V7~V9, V11, V14, V15, V21의 범위를 바로잡기 | 맞음. 2절에 "종류" 열을 두어 관찰과 보장을 나눴다. V8에 기존 parity의 `isclose` 허용오차를 적었다. V9의 비교 구간과 수(6,062봉 또는 6,058봉)를 적고, "비트 단위로 같은 밴드 0개"는 "세 값이 모두 같은 봉 0개, `middle` 0개, `upper` 11개, `lower` 255개"로 고쳤다(이것은 첫 판의 부정확함이다). V11은 표 C와 readiness를 출력하는 `golden.out`을 가리킨다. V14에 능력, 패턴 이름 공간, 두 `all` 선택 단언과 평탄 유한성 시험이 마지막 값만 본다는 점을 더했다. V15는 지표와 패턴 항목의 필드를 나누고 가드 줄을 136행으로 고쳤다. V21은 변경 전 목록으로 범위를 좁혔다. |
| 3 | 시험이 받칠 수 있는 주장으로 좁히기 | 맞음. R1의 대조 대상을 원래 `breakout` 함수로 못박았다(V6, S5). index 0이 index −1을 읽지 않음은 추세 쪽을 T8b로 보이고 돌파 쪽은 불변식 I2로 코드 읽기에 맡겼다. 라이브러리에 판정이 없다는 주장은 지웠다(D14, 5.3절). Q9만으로는 값 보존을 증명하지 못하므로 고정 입력의 출력 해시 비교 Q11을 더했다. 1MB 확인은 바이트 수(Q8)로 하고, 열린 채 병합하지 않은 PR을 닫는 조건에 넣었다. |

Codex가 짚지 않았지만 이 판이 고친 것: `SmaState`만 되돌리지 않는 파괴의 검출(T6c), F2c-2와 F2c-5가 결과를 정하는 경우의 구분,
T8a의 자리를 돌파가 0이 아닌 봉(58, 76)으로 넓힘(51만으로는 돌파 쪽을 0으로 만드는 파괴를 놓침), core-lib 판 번호를 올리지 않는 결정(D19),
E1의 작은 registry에 `EMA(period=55)`를 넣어 warm-up 변화가 섞이지 않게 한 것(D20), Engine의 비유한 OHLCV 거부를 시험(E2 `nan`)으로 고정한 것.

### 11.2 둘째 검토(지적 항목 확인)

검토: Codex `gpt-6.2-sol`, 둘째 판에 대한 지적 항목 확인 한 번(`<S>/codex/confirm.out`의 마지막 메시지). 지적 1, 3~8과 Non-blocking 셋은
해결로 판정되었고 지적 2 하나가 남았다. 남은 지적과 함께 온 Non-blocking 셋도 코드와 실제 run으로 확인한 뒤 반영했다. 아래 잘못은 모두 둘째 판
설계의 몫이다.

| # | 지적 | 판정 | 맞는 사실 | 바꾼 곳 |
|---|---|---|---|---|
| 2-a | B7이 카탈로그 `backtest_run.evidence_hash`를 빠뜨렸고, 해시 변화를 B6 탓으로 돌렸다 | 맞음 | `CatalogStore.upsert_summary`는 `backtest_summary`를 쓰는 같은 트랜잭션에서 `backtest_run.evidence_hash`도 갱신한다(`catalog_store.py` 388행, 396행). `deterministic` 행은 `HASH_EXCLUDED_ROWS`로 해시에서 통째로 빠지고 결과 해시를 적을 뿐이다(`evidence_schema.py` 94~99행). 해시를 바꾸는 것은 B1, B2의 `BACKTEST_RUN_LOCAL` 열과 B3, B4, B5다. | B6, B7, H5 |
| 2-b | E1이 `snapshot_seq`를 비교에서 빼고, 해시 변화와 `period_returns`를 단언하지 않으며, 카탈로그 요약을 보지 않는다 | 맞음, 그리고 더 있음 | 실제 Engine에서 `all` 두 run의 해시가 다르고 요약 payload는 `evidence_hash` 키만 다르다(11.4절 4-2에서 저장 위치를 바로잡음). `snapshot_seq`는 봉 `j`에서 R0의 `2j+1`, `2j+2`가 R1의 `3j+2`, `3j+3`이 된다. 첫 판의 4봉 평가 구간에서는 `period_returns`가 비어 있어 같음 단언이 아무것도 증명하지 못하므로, 평가 구간을 72시간으로 늘렸다(일별 수익 3개, 두 run에서 같음, V18). | E1 첫째와 둘째 부분, V18, 8.1절의 S3a 행 |
| 2-c | H5는 정규화된 backtest Evidence를 말해야 하고, H1의 배치 범위는 단일 계열에만 맞는다 | 맞음 | 해시는 `normalized_bytes`가 `FINDING_CLAIM` 표, `run_id`와 `backtest_run_id` 열, `BACKTEST_RUN_LOCAL`의 다섯 열, `INTEGRITY_CHECK`의 `checked_at` 열, `deterministic` 행을 빼고 만든 바이트(`evidence_schema.py` 72~99행)의 SHA-256 hex 값이다(`evidence_sink.py` 625~627행). 첫 기록(셋째 판)은 이 바이트를 해시 자체라고 적었고, 아래 셋째 검토에서 바로잡았다. 등록 항목 93개 중 단일 계열은 91개이고 BETA와 CORREL은 짝 상태 경로만 있다. signal-service 쪽 보존 대상은 저장 신호이며, 새 항목이 있든 없든 같음을 실제 서비스로 확인했다(`g1_unchanged_probe.py`). | H1, H4, H5, G1 `unchanged`, 8.2절(signal-service +8) |

Non-blocking 처리.

| # | 지적 | 판정과 처리 |
|---|---|---|
| 1 | S3a의 유한성 문구를 출처의 NaN과 무한대로 좁히기 | 맞음. 출처 값이 유한해도 크기가 극단적이면 이동 분산이 float 범위를 넘을 수 있다. 0.4절 2, S3a의 두 메시지, 8.1절의 S3a 갱신 행을 고쳤다. |
| 2 | D19의 이유에 하류의 `core-lib==0.2.0` 고정 시험을 적기 | 맞음. backtest-service와 signal-service의 `pyproject.toml` 11행이 고정하고 `test_no_reduplication.py` 247행, 251행(wallet-service는 255행)이 단언한다. 둘째 판 V30의 "판 번호를 시험으로 고정한 곳은 없다"는 이 하류 고정을 빠뜨린 부정확한 문장이었다. D19와 V30을 고쳤다. |
| 3 | D20: `EMA(period=55)`는 51 이상인 가장 작은 기존 이력이 아니다 | 맞음. `KST`가 53이다(`specs/momentum.py` 263~268행). `EMA(period=55)`는 그 조건을 만족하는 가장 작은 **EMA**이며, fixture에는 51보다 크다는 것만 필요하다. D20과 V12를 고쳤다. |

### 11.3 셋째 검토(지적 항목 확인)

검토: Codex `gpt-6.2-sol`, 셋째 판에 대한 제한 확인 한 번(`<S>/codex/confirm2.out`의 마지막 메시지). B6, B7, E1, H1, S3a, D19는 해결로
판정되었고 아래 넷이 남았다. 모두 셋째 판의 문장 오류이며 그 판 설계의 몫이다. 코드와 registry로 확인한 뒤 고쳤다.

| # | 지적 | 판정 | 맞는 사실 | 바꾼 곳 |
|---|---|---|---|---|
| 3-1 | H5가 `RunResult` 전부가 같다고 약속한다(Blocking) | 맞음 | `RunResult`의 `evidence_path`는 run마다 다른 경로이고, 실제 catalog는 run마다 새 `run_id`를 준다. 약속은 정규화 Evidence 바이트, `evidence_hash`, 카탈로그 필드, `RunResult`의 `metrics`, `decision`, `r_multiples`, `period_returns`, `integrity_status`로 좁혔다. 이때 카탈로그 쪽을 `run_id`만 빼면 같다고 적은 것은 여전히 넓었고, 11.4절에서 바로잡았다. | H5, E1 둘째 부분, 8.1절의 S3a `auto` 행 |
| 3-2 | D20과 V12: 51 이상 중 가장 작은 기존 이력은 KST가 아니다 | 맞음 | `SMI(long_period=25,period=13,short_period=13,signal_period=3)`의 `min_history`가 51이다(`specs/momentum.py` 115행~). `KST`의 53은 51보다 **큰** 것 중 가장 작다. `EMA(period=55)`는 51보다 큰 warm-up을 주므로 fixture에는 그대로 맞다. | D20, V12 |
| 3-3 | E1: 일별 수익이 비지 않으려면 사흘이 필요하다는 문장이 틀렸다 | 맞음 | `daily_returns`는 UTC 날짜마다 마지막 equity 점을 잡아 이웃한 날짜 사이 수익률을 내므로 곡선이 UTC 날짜 둘에 걸치면 수익률 하나가 생긴다(Codex의 24시간 fixture에서 하나). 72시간 fixture는 날짜 넷에 걸쳐 수익률 3개를 주므로 그대로 둔다. | E1 앞 문단 |
| 3-4 | 11.2절이 정규화 바이트를 해시라고 불렀다 | 맞음 | 해시는 그 바이트의 SHA-256 hex 값이다(`evidence_sink.py` 625~627행). | 11.2절의 2-c 행 |

### 11.4 넷째 검토(지적 항목 확인)

검토: Codex `gpt-6.2-sol`의 제한 확인 네 번(`<S>/codex/confirm3.out`, `<S>/codex/confirm4.out`, `<S>/codex/confirm5.out`, `<S>/codex/confirm6.out`의 각 마지막 메시지). 이 절의 마지막 확인은 `confirm6.out`(xhigh)이고 판정은 "Blocking count: 0"이다. 4-3의 Blocking(H4)과 B7은 해결로, 8.1절 해시 행의 `run_id` 제외는 Non-blocking으로 남겼다.
`confirm3.out`은 D20과 V12, E1의 일별 수익, 11.2절의 해시 문장을 해결로 판정하고 H5의 카탈로그 범위 하나를 Blocking으로 남겼다(4-1).
`confirm4.out`은 4-1을 해결로 판정하고 Blocking 1건과 Non-blocking 1건을 냈다(4-2, "Blocking count: 1"). `confirm5.out`(xhigh)은 4-2의 두
항목을 해결로 판정하고 새 Blocking 1건과 Non-blocking 1건을 냈다(4-3, "Blocking count: 1"). 모두 이 설계의 몫이다.

| # | 지적 | 판정 | 맞는 사실 | 바꾼 곳 |
|---|---|---|---|---|
| 4-1 | H5의 카탈로그 약속이 아직 넓다(Blocking) | 맞음 | 카탈로그 스키마(`init-scripts/backtest-service/20260724/01-create-backtest-catalog.sql`)에서 `backtest_run`은 `run_id`(33행), `run_seq`(34행), `evidence_path`(71행), 실행 시각 `evidence_expires_at`(74행), `started_at`(76행), `finished_at`(77행), `created_at`(78행)이 run마다 달라지고, `backtest_summary`는 `run_id`(202행)와 `computed_at`(254행)이 달라진다. 다시 돌릴 때 이름을 바꾸면 `run_name`도 다르다. Engine이 시험용 `_Catalog`에 넘기는 payload에는 이 가운데 run 메타의 `run_name`과 요약의 `run_id`만 있다(`payload_keys_probe.py`). 약속은 정규화 Evidence 바이트, `evidence_hash`, 식별·시각 필드 밖의 요약 필드, `period_returns`(그리고 `RunResult`의 `metrics`, `decision`, `r_multiples`, `integrity_status`)로 적고, E1은 시험용 catalog payload를 비교한다고 적었다. | H4, H5, E1 앞 문단과 두 부분, 8.1절의 S3a `auto` 행, 11.3절의 3-1 행 |
| 4-2 | H4와 8.1절의 해시 행이 요약 payload와 저장된 요약을 섞었고, H5가 `warmup_start`를 설정에서 나온다고 적었다(`confirm4.out`: 앞의 것 Blocking, 뒤의 것 Non-blocking) | 맞음 | `evidence_hash`는 Engine이 `upsert_summary`에 넘기는 요약 payload의 필수 키(`catalog_store.py` 376행)이고 `backtest_run.evidence_hash`(SQL 72행, `catalog_store.py` 396~410행)에 저장된다. `backtest_summary` 표(SQL 201~254행)에는 `evidence_hash` 열이 없다. 셋째 판 B7의 "`backtest_summary.evidence_hash`"도 같은 잘못이었다. `warmup_start`는 첫 preload 봉의 `open_time`이고 preload가 비면 `None`이다(`engine.py` 542행). | B7, V18, H4, H5, E1 첫째 부분 (3), 8.1절의 해시 행, 11.2절의 2-b 행 |
| 4-3 | H4가 `backtest_run.evidence_hash`를 유일한 카탈로그 변화라고 적었다(`confirm5.out` Blocking). B7의 저장 행 같음에 H4의 `run_id`, `computed_at` 제외가 필요하고, B7과 8.1절의 payload 같음에 E1의 `run_id` 제외가 필요하다(Non-blocking) | 맞음 | `all` run에서는 `register`가 넣는 `backtest_run.resolved_indicators_json`과 `backtest_run.config_hash`도 바뀐다(B1, B2, `catalog_store.py` 271행~, 46행 `_RUN_INSERT_FIELDS`, SQL 32~78행). "뿐"은 요약 payload 때문에 생기는 차이로 좁혔다. B7에 두 제외를 적었다. 8.1절 해시 행의 `run_id` 제외는 이 수정에서는 고치지 않았고(`confirm6.out`이 Non-blocking으로 남김), `confirm6.out` 뒤에 작업 세션이 그 행("S3a Evidence 해시와 카탈로그 기록")에 `run_id` 제외를 더했다(커밋 7c9c780). 이 문구는 Codex의 확인을 받지 않은 Non-blocking 수정이다. 그 행이 가리키는 E1 (3)은 처음부터 `run_id`를 뺀 payload를 비교한다. | H4, B7 |


### 11.5 코드 리뷰(6단계) 결과와 처리

검토: Codex `gpt-6.2-sol`, 구현 diff 전체에 대한 한 번(`<S>/codex/code_review.out`의 마지막 메시지), Blocking 1건과 Non-blocking 4건. 계산
코드는 바꾸지 않았다(연구 코드와의 일치가 요구된다). Blocking의 잘못은 이 설계의 몫이다. D6과 5.2절의 "정확한 붕괴는 계산을 시작부터
평탄한 계열에서만 보장된다"는 틀렸다.

| # | 지적 | 판정 | 맞는 사실 | 바꾼 곳 |
|---|---|---|---|---|
| 6-1 | 시작부터 평탄한 계열에서도 돌파가 나온다(Blocking) | 맞음 | 종가가 처음부터 모두 5.119인 51봉에서 index 49의 세 밴드는 5.119, index 50의 세 밴드는 5.118999999999999다. 밴드 폭은 0이지만 이동합의 반올림으로 middle이 한 ulp 내려가 `trend = −1`, `breakout = +1`이다. 배치, 상태, 연구 코드가 모두 같은 값을 낸다(재현함). 앞선 가격 움직임이 없어도 반올림 잔차가 추세와 돌파를 만들 수 있다. | 표준 §3.13에 이 예와 "연구 코드와의 일치를 위해 그대로 둔다"는 문단을 더하고 앞의 잘못된 문장을 지웠다. core-lib 시험 `test_a_constant_series_can_still_turn_and_break_out_on_rounding_residue`(T15, 두 경로), 연구 대조 R1의 일곱째 입력 `constant`와 R2의 단언을 더했다. |
| 6-2 | E1이 새 키의 값이 `null`이어도 통과한다 | 맞음 | E1이 `TRADE_FEATURE_SNAPSHOT`의 새 키 값이 다섯 출력의 유한한 수이고, 두 EMA 값으로 찾은 봉의 기대값(engine이 seed한 같은 봉부터 계산한 배치)과 같으며, 새 키의 `INDICATOR_SNAPSHOT` 값이 그 배치와 같다고 단언한다. | E1 |
| 6-3 | G1이 0이 아닌 돌파를 실제 서비스로 전달하지 않는다 | 맞음 | G1에 아홉째 경우 `crossing`(종가 100.0 51개 뒤 200.0, 50.0)을 더했다. 시작에서 돌파 +1, `poll`에서 −1을 받고 배치와 같다. 상태의 돌파를 0으로 강제하면 이 경우가 실패함을 확인했다. | G1 |
| 6-4 | `_assert_row`가 정수 밴드에 허용오차를 쓴다 | 맞음 | 폭이 정수이면 밴드를 `==`로 본다(T4의 116과 88 포함). | T2~T5, T8b의 도우미 |
| 6-5 | 추적되지 않는 `.env.bak-m4pro`에 비밀번호가 있다 | 범위 밖 | 이 변경의 파일이 아니며 stage하지 않는다. | 없음 |

이에 따라 8.2절의 예상 수는 core-lib 1663, 연구 시험 77, signal-service 몫 +9가 된다.
