# 이슈 #65 설계: 볼린저 밴드 돌파(50, 1σ) 지표를 계산 표준에 넣고 registry에 등록한다

- 이슈: GitHub issue #65 `[08] 볼린저 밴드 돌파(50, 1σ) 지표를 계산 표준에 넣고 registry에 등록한다`
- 브랜치: `feat/issue-65-bollinger-breakout-indicator`
- 단계: 2(설계) 둘째 판. 첫 판은 2026-12-08 Opus 5.5 high로 썼고, 둘째 판은 같은 날 money-path 재분류 뒤 Opus 5.5 xhigh로
  Codex 설계 검토(Blocking 8건, Non-blocking 3건)를 반영해 다시 썼다(11.1절). 같은 날 Codex 확인에서 남은 지적 2와 Non-blocking 셋을
  반영했고(11.2절), 이어진 두 확인의 지적을 반영했다(11.3절, 11.4절). 구현과 코드 리뷰(11.5절) 뒤 2026-12-09에 Opus 5.5 xhigh로
  재분류 뒤의 전체 xhigh 검토(Blocking 7건)를 반영했다(11.6절). 11.6절의 필수 계획 시험은 작업 트리에 구현되었고(커밋 전), 그 구현과
  이 문서에 대한 Codex xhigh 제한 확인이 남긴 Blocking 다섯과 사실 정정을 2026-12-14에 Opus 5.5 xhigh로 반영했다(11.7절). 11.7절의 필수 계획
  시험도 작업 트리에 구현되었고(커밋 전), 그 구현과 이 문서에 대한 Codex 제한 확인(`<S>/codex/confirm7.out`)이 남긴 Blocking 하나와
  Non-blocking 여섯을 같은 날 Opus 5.5 xhigh로 반영했다(11.8절). 11.8절의 판에 대한 Codex 제한 확인(`<S>/codex/confirm8.out`)이 남긴
  Blocking 하나와 새 Non-blocking 셋도 같은 날 Opus 5.5 xhigh로 반영했다(11.9절). 11.9절의 판에 대한 Codex 제한 확인
  (`<S>/codex/confirm9.out`, Blocking 0)이 남긴 Non-blocking은 2026-12-16에 Opus 5.5 xhigh로 반영했다(11.10절). 줄 번호는 HEAD
  `1165f11`(`main`과 같음) 기준이고, 구현된 새 코드(`volatility.py` 1073행 이후)와 새 시험의 인용은 HEAD `27e633e` 기준이며, 작업 트리에만
  있는 시험(T11d, E2 `overflow`, E3~E8, G1 `retry_after_nan`, G1 `unchanged`의 발행 비교)의 인용은 2026-12-14의 작업 트리 기준이다. 엔진, signal-service,
  facts, 카탈로그의 제품 코드는 두 HEAD와 작업 트리에서 같다. 인용은 파일 이름과 함수 이름을 먼저 쓴다.
- 근거: issue #65 본문의 정의 표(권위 있는 정의), issue #64의 마지막 댓글(2026-12-08 결정 기록), `.claude/OBJECTIVE.md`.
- `<S>`는 이 단계의 scratch 디렉터리
  `/private/tmp/claude-501/-Users-vincent-Projects-trading-system-v2/c0c2aa6c-d3bc-48fb-b3a8-db382194c124/scratchpad`다.
  아래 표의 앞 파일들은 `<S>/proto/`에, `probes/`로 시작하는 파일은 `<S>/probes/`에 있다. probe 결과는 **관찰**이고 시험이 주는 **보장**이 아니다.
  보장은 6절의 시험이 만든다. 2026-12-14에 확인했을 때 scratch 디렉터리는 비워져 있어 `<S>/proto/`의 probe와 `<S>/codex/`의 Codex 출력은
  남아 있지 않다. 그 결과는 이 문서에 적힌 관찰로만 남는다. 11.7절의 probe는 `<S>/probes/`에 새로 썼다. 그 뒤 `<S>/codex/`에는 11.8절이
처리한 확인의 출력 `confirm7.out`과 그 지시문 `confirm7.prompt`, 11.9절이 처리한 확인의 `confirm8.out`과 `confirm8.prompt`, 11.10절이 처리한 확인의 `confirm9.out`과 `confirm9.prompt`만 생겼고, 앞선 Codex 출력과 `<S>/proto/`의 probe는 여전히 없다. Q7과 Q11의 기준 파일은 `main`에서
  같은 명령으로 다시 만든다.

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
| `history_probe.py` | **실제 Engine**과 시험용 catalog 하나로 옛 hash run 둘, 새 hash run 둘의 결정성 결과(11.6절 지적 1) | 화면 |
| `b8_probe.py` | **실제 Engine**, 0이 아닌 비용에서 `all` run의 `analyze` 입력과 broker 요청, 체결 비교(지적 2) | 화면 |
| `overflow_probe.py`, `bound_probe.py` | 큰 유한 종가에서 상태와 실제 Engine의 결과(지적 3) | 화면 |
| `retry_probe.py`, `retry_corrected_probe.py` | **실제 signal-service**에서 비유한 `poll` 뒤의 재시도, 다음 봉, `rewarm`, 제자리 정정(지적 5) | 화면 |
| `planned_probe.py` | 새로 계획한 시험 T11d, E6, G1 `retry_after_nan`의 기대값(11.6절) | 화면 |
| `probes/range_probe.py` | 상태 수준에서 범위 밖 종가와 큰 배수의 결과(11.7절 지적 3) | 화면 |
| `probes/engine_range_probe.py` | **실제 Engine**으로 `5e306`, `1e155` 규모 preload의 결과(멈춤과 틀린 유한값, 지적 3) | 화면 |
| `probes/b7_probe.py` | **실제 Engine**과 시험용 catalog 하나로 `mismatched` 옛 hash run 뒤 첫 새 hash run의 요약 비교(지적 1) | 화면 |
| `probes/e7_probe.py` | **실제 Engine**으로 E7(전체 registry, 기준 심볼, 자금관리 정책, 비용, funding)의 기대값(지적 2) | 화면 |
| `probes/e8_probe.py` | **실제 Engine**으로 새 항목을 선언하고 거래하지 않는 `auto` run의 기록(지적 6) | 화면 |
| `probes/retry_probe.py` | **실제 signal-service**로 재시도, 실패한 `rewarm`, 그 뒤의 `poll`, 명시적 `rewarm`, 새 항목을 뺀 fixture(지적 5) | 화면 |
| `probes/b7_both_fail_probe.py` | **실제 Engine**과 시험용 catalog 하나, E7의 fixture로 두 run이 모두 `evidence_complete`에서 실패할 때의 요약 비교(11.8절 Blocking) | 화면 |
| `probes/e7_settings_probe.py` | **실제 Engine**으로 E7의 fixture가 해석하는 manual 정책 설정(11.8절 지적 a) | 화면 |
| `probes/range_outcomes_probe.py` | 상태와 배치의 상수 `2**500` 계열, **실제 Engine**의 큰 평가 봉 종가(11.8절 지적 c) | 화면 |
| `probes/plugin_mark_grid_first.py`, `probes/mark_grid_first_tables.py` | `_mark_grid`를 `_update_indicators`보다 먼저 부르는 `step_close` 사본을 메모리에서 끼운 backtest-service 시험 실행과 해시 표 비교(11.8절 지적 b) | `probes/mark_grid_first.out`, 화면 |
| `probes/mark_grid_first_all_rows.py` | 같은 두 순서의 run에서 모든 Evidence 표의 모든 행과 `INTEGRITY_CHECK.detail_json`의 키를 비교(11.9절 지적 c) | `probes/mark_grid_first_all_rows.out` |
| `probes/stored_summary_probe.py` | V40과 V45의 fixture로 비교한 두 run의 요약 payload를 실제 `BacktestCatalogStore.upsert_summary`에 넘기고, SQL 문과 매개변수만 기록하는 연결로 저장 열을 비교(데이터베이스 연결 없음, 11.9절 Blocking) | `probes/stored_summary.out` |
| `probes/open_position_mark_probe.py` | **실제 Engine**으로 포지션이 열린 봉의 종가를 `1e11`로 바꿨을 때 어디서 실패하는지(11.9절 지적 a) | `probes/open_position_mark.out` |
| `probes/open_position_mark_scan_probe.py` | **실제 Engine**으로 포지션이 열린 두 봉(진입 봉, 그 다음 봉)의 종가를 `1e11`~`1e30` 가운데 여러 값으로, high를 종가의 1.5배나 종가와 같게, 수량을 10과 0.01로 바꿨을 때의 예외와 frame(11.10절 지적 b) | `probes/open_position_mark_scan.out` |

11.6절의 probe(`history_probe.py` 이하)는 구현된 HEAD `27e633e`의 등록 항목과 시험 도우미로 돌렸다. 그 앞의 probe는 시제품으로 돌린 것이며,
그 출력의 수(예: V7의 돌파 건수, V18의 행 수)는 그때의 관찰 기록이다. 11.7절의 probe(`probes/`)는 2026-12-14의 작업 트리(제품 코드는
HEAD `27e633e`와 같다)의 등록 항목과 시험 도우미로 돌렸다. 11.8절의 probe는 같은 날 11.7절의 계획 시험과 그 도우미가 구현된 작업 트리에서
돌렸고, 11.9절의 probe도 같은 작업 트리에서 돌렸다. 11.9절의 probe는 저장소의 시험 모듈을 import만 하고(`PYTHONDONTWRITEBYTECODE=1`과 `-B`로
바이트코드도 쓰지 않았다) Evidence SQLite는 scratch에 만들었다. 11.10절의 probe는 2026-12-16에 HEAD `c7c7a33`(backtest Engine과 signal-service의 제품 코드는 `main`과 같고, 다른 것은 core-lib의 Bollinger Breakout 구현과 registry 등록이다)에서
돌렸고, 시험 모듈을 import만 했으며 저장소 안에 새 바이트코드가 생기지 않았음을 확인했다(11.10절). Evidence는 run마다 scratch에 만들고 지웠다.

저장소 파일은 이 문서와 표준 문서 §3.13 말고는 읽기만 했다(11.8절, 11.9절, 11.10절은 이 문서만 고쳤다). 어떤 명령도 데이터베이스에 연결하지 않았다. 11.7절의
시험 수는 `pytest --collect-only`로 모았고 시험을 실행하지는 않았다. 11.8절은 지적 b를 확인하려고 `services/backtest-service`에서 그 서비스의
시험을 한 번 실행했다. scratch의 pytest plugin(`probes/plugin_mark_grid_first.py`)이 메모리에서 `Engine.step_close`를 바꿨고, 저장소 파일은
바꾸지 않았으며, `-p no:cacheprovider`로 캐시를 쓰지 않았고, 서비스 설정의 `addopts`가 `integration`과 `acceptance` 표시 시험을 뺐다.

## 0. 분류와 보존 요구

### 0.1 분류

| 항목 | 판정 | 근거 |
|---|---|---|
| money-path | **예**(2026-12-08 재분류, OBJECTIVE의 기록과 같음) | 바뀌는 제품 코드는 core-lib의 두 파일(C1, C2)뿐이다. 그러나 `indicator_mode = "all"`인 backtest run은 registry의 모든 지표를 계산하므로, 새 항목이 그런 run의 Evidence에 더해진다(0.2절). HARNESS의 정의에서 "what Evidence records"를 바꾸는 변경이므로 money-path다. 주문, 체결, 사이징, 가격, 비용이 바뀌지 않는다는 약속은 0.3절 H4의 범위(이전에 유효했던 설정, 감사한 전략과 정책 조합, 0.4절의 수치 범위, 비교하는 두 run의 결정성 결과가 같다는 조건)에 한정된다. 첫 판의 "money-path 아님"은 틀렸다(11.1절 지적 2). |
| 기계적 changeset | 아님 | 새 지표로 둘지, 출력 구성, warm-up 길이와 값, 같은 값 규칙을 이 설계가 정한다(3절). |
| 바뀌는 판단 | 새 판단 둘, 기존 판단 0 | 추세 방향 판정(F1)과 돌파 판정(F2)이 새로 생긴다. 기존 선택 판단(`all`)은 코드가 바뀌지 않지만 결과 집합에 원소 하나가 더해진다(F5). 기존 결정성 판단도 코드가 바뀌지 않지만 `all` 설정의 입력 `config_hash`가 바뀌어 상태가 catalog 이력에 따라 달라진다(F6). |
| 시험 범위 | OBJECTIVE에 반영됨 | core-lib 시험과 연구 대조 시험 말고도 backtest-service, signal-service, trading-plugins의 **시험 파일**에 시험을 더한다(E1, E2, G1, K1, 11.6절이 계획해 작업 트리에 구현된 E3~E6과 G1의 새 경우, 11.7절이 계획해 작업 트리에 구현된 E2 `overflow`, E7, E8과 G1 `retry_after_nan`의 변경). 그 서비스들의 제품 코드는 바뀌지 않는다. `.claude/OBJECTIVE.md`의 In scope 문단이 이미 이 범위를 적는다. 이유는 money-path가 요구하는 보존 증명(E1, E3~E5)과 Codex 지적이다(D21). |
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
| B6 | `INTEGRITY_CHECK`의 `deterministic` 행 `detail_json`(두 run의 결정성 결과가 다르면 그 행의 `passed`도, V40) | 이 행은 B7의 **결과**를 적는다. `current_evidence_hash`가 B7의 새 해시가 된다. 이 행 전체는 해시에서 빠지므로(`HASH_EXCLUDED_ROWS`) B7의 원인이 아니다. **결정성 상태는 catalog 이력에 달려 있다.** 바뀐 코드로 예전 `all` 설정을 다시 돌리면 B2 때문에 새 `config_hash`를 가지므로, 옛 hash로 저장된 run과는 비교되지도 않고 상태를 정하는 존재 검사에 세어지지도 않는다. 상태는 새 `config_hash`로 저장된 다른 완료 run(`evidence_hash`가 있고, 상태가 `COMPLETED`나 `EVALUATED`이며, Evidence 스키마 판이 `unknown`이 아닌 run)에 따라 정해진다(F6). 그중 `source_data_hash`와 스키마 판까지 같은 run이 있으면 가장 늦게 끝난 것과 해시를 비교해 `matched`나 `mismatched`다. 없으면, 같은 스키마 판의 run이 있을 때(자료가 다름) `source_changed`, 다른 스키마 판의 run만 있을 때 `evidence_schema_changed`, 하나도 없을 때 `no_prior_config_run`이다. 그러니 바뀐 코드로 돌린 첫 run도 늘 `no_prior_config_run`은 아니다. 예를 들어 바뀐 코드로 같은 설정을 이미 다른 `source_data_hash`의 자료(고쳐진 봉)에서 돌렸다면 `source_changed`다. 검사의 통과(`passed`)는 직렬화 안정성, catalog의 config 일치, catalog의 source 일치, 앞 run 해시 일치(비교 run이 없으면 참)의 논리곱이므로 `mismatched`이거나 catalog의 config나 source 일치가 실패하면 실패한다. 검사가 실패하면 이 행의 `passed`가 0이고 `deterministic`이 최종 감사의 실패 목록에 들어가므로, 그 run의 `RunResult.integrity_status`와 요약 payload의 `integrity_status`는 `diagnostic_only`, `integrity_passed`는 `false`다. 결정성 결과가 다른 두 run의 요약에서 무엇이 달라지는지는 결정성 밖의 다섯 검사에 달려 있다. `integrity_failed_json`은 늘 다르고, `integrity_passed`와 두 `integrity_status`는 결정성 검사를 통과한 run이 다섯 검사도 모두 통과할 때만 다르다(H4의 범위처럼 다섯 검사 결과가 두 run에서 같으면, 다섯 검사가 두 run 모두 통과할 때다). 두 run이 다른 검사(예: `evidence_complete`)에서 함께 실패하면 둘 다 이미 `diagnostic_only`라 integrity 세 필드 가운데 `integrity_failed_json`만 다르다(아래 "요약의 integrity 세 필드" 표, V45). 이것은 기존 규칙이며 이 변경이 새로 만드는 경우가 아니다. 그러나 비교하는 두 run의 결정성 결과가 다르면 `integrity_failed_json`이 달라, B7의 요약 payload 같음도 저장되는 `backtest_summary` 행의 같음도 성립하지 않는다(B7, V49). 실제 Engine과 catalog 하나로 옛 hash 두 번, 새 hash 두 번을 돌리면 `no_prior_config_run`, `matched`, `no_prior_config_run`, `matched`이고 모두 통과한다(V34, 작업 트리의 E3). | `evidence_sink.py` `BacktestEvidenceSink.finalize` 616~670행(629~653행이 통과와 상태), `evidence_schema.py` `HASH_EXCLUDED_ROWS` 94~99행, `catalog_store.py` `determinism_reference` 537~639행(570~585행 비교 run 조회, 586~614행 두 존재 검사), `catalog_store.py` `_CONFIG_HASH_FIELDS` 21~45행(`period_start`, `period_end`가 해시 입력이라 같은 설정의 다른 자료는 고쳐진 봉이다), `engine.py` `Engine.finalize` 857~887행(875~876행이 최종 감사와 `integrity_status`), `Engine._summary` 3025~3027행, `core_lib/eval/integrity.py` `check` 25~30행, V40, V45, 기존 시험 `test_engine_hash_parity_uses_different_catalog_run_ids`(1680행), `test_same_config_with_different_source_is_not_a_determinism_target`(1715행), `test_different_evidence_schema_is_not_a_determinism_target`(1756행), `test_deterministic_check_fails_on_catalog_config_or_previous_hash_mismatch`(2117행) |
| B7 | Evidence 해시 | 해시하는 정규화 Evidence(H5)에 B1의 `BACKTEST_RUN_LOCAL.resolved_indicators_json`, B2의 `BACKTEST_RUN_LOCAL.config_hash`, B3, B4, B5가 들어 있어 바뀐다. 바뀐 해시는 `RunResult.evidence_hash`, Engine이 `upsert_summary`에 넘기는 요약 payload의 `evidence_hash` 키, B6의 `current_evidence_hash` 세 곳에 실린다. 요약 payload의 `evidence_hash` 키는 `upsert_summary`가 필수로 요구하지만 `backtest_summary` 표에는 그 열이 없고, 같은 트랜잭션에서 카탈로그 `backtest_run.evidence_hash`에만 저장된다. 요약 payload의 다른 키가 `run_id` 키를 빼고 바뀌지 않는다는 것은 **비교하는 두 run의 최종 감사 실패 목록이 같을 때만** 성립한다. H4의 범위에서는 결정성 밖의 다섯 검사 결과가 두 run에서 같으므로(E1 (9), E7 (8)), 이 조건은 두 run의 결정성 결과(B6의 `passed`)가 같다는 것과 같다. E1과 V18은 run마다 새 시험용 catalog를 써서 두 run 모두 `no_prior_config_run`으로 통과하는 경우를 비교한다. 이 범위에서 결정성 결과가 다르면 `integrity_failed_json`이 다르고, `integrity_passed`, `integrity_status`, `RunResult.integrity_status`는 다섯 검사가 두 run 모두 통과할 때만 다르다(아래 "요약의 integrity 세 필드" 표). 예를 들어 catalog 하나에서 옛 hash run이 `mismatched`로 끝난 뒤 처음 새 hash로 돌린 run은 `no_prior_config_run`으로 결정성 검사를 통과한다. 다섯 검사가 모두 통과하는 72시간 fixture에서는 두 요약 payload가 `run_id`와 `evidence_hash` 말고도 세 키가 모두 다르고 `RunResult.integrity_status`도 다르다(V40). 두 run이 모두 `evidence_complete`에서 실패하는 E7의 fixture에서는 두 run 모두 `integrity_passed`가 `false`, 두 `integrity_status`가 `diagnostic_only`이고, 요약 payload는 `run_id`와 `evidence_hash` 말고는 `integrity_failed_json`(`["deterministic", "evidence_complete"]`과 `["evidence_complete"]`)만 다르다(V45). gate와 결정 필드는 결정성 기준을 읽기 전의 예비 감사로 정해지므로 이 경우에도 같다. **저장되는 `backtest_summary` 행도 같은 조건을 따른다.** `upsert_summary`는 요약 payload의 키 가운데 `_SUMMARY_FIELDS`에 있는 것을 같은 이름의 `backtest_summary` 열에 그대로 쓰고, integrity 세 키는 그 목록에 있다(`evidence_hash`와 `profile_status` 키는 없어 이 표에 쓰이지 않는다). `computed_at`은 그 목록에 없어 처음 넣을 때 데이터베이스 기본값 `CURRENT_TIMESTAMP`가 들어간다. 그러니 저장 행이 `run_id`와 `computed_at`을 빼고 같은 것은 두 run의 최종 감사 실패 목록이 같을 때뿐이다(H4, H5). 실패 목록이 다르면 저장 행도 그 integrity 열에서 다르다: E7의 fixture에서는 `integrity_failed_json` 열 하나, 72시간 fixture에서는 `integrity_passed`, `integrity_status`, `integrity_failed_json` 세 열이다(V49, 실제 `upsert_summary`에 넘긴 SQL 매개변수의 관찰). H4의 범위에서 실패 목록이 같을 때 저장 행이 같다는 것은, 두 run이 모두 통과하는 경우에 E1 (3)이 단언하는 payload의 같음과 `upsert_summary`의 코드에서 따른다. 저장 행 자체를 비교하는 시험은 없다. | `evidence_sink.py` `BacktestEvidenceSink.normalized_bytes` 672행~, `evidence_schema.py` 72~99행, `catalog_store.py` `_SUMMARY_FIELDS` 83~135행, `upsert_summary` 360행~(376행 필수 키, 381~393행 payload 키를 고른 `backtest_summary` INSERT, 394~414행 `backtest_run.evidence_hash`), 카탈로그 SQL 254행(`computed_at` 기본값), 카탈로그 SQL 72행(`backtest_run.evidence_hash`), 201~254행(`backtest_summary`, `evidence_hash` 열 없음), `engine.py` `Engine.finalize` 803~848행(예비 감사, gate, 결정), 874~887행(최종 감사와 요약), `Engine._summary` 3025~3027행, `evidence_sink.py` 569행(예비 감사의 결정성 기본값 참), `core_lib/eval/integrity.py` `check` 25~30행, V40, V45, V49 |
| B8 | 전략이 받는 `market_data["indicators"]`(Evidence 아님) | 키 하나가 더해진다. Engine은 해석된 mapping 전체를 `analyze`에 넘기므로, 지표 mapping의 크기나 키 목록으로 분기하는 plug-in은 (작성 규범을 어기는 것이지만) 런타임에서 막히지 않는다. 판단이 바뀌지 않는다는 약속은 **감사한 조합**에 한정된다: 배포된 전략 일곱 중 다섯은 선언한 키로만 읽고, Donchian Breakout ATR과 Three Bar Reversion은 series를 선언하지 않고 mapping의 타입만 확인한다(V29). 배포된 자금관리 정책은 선언한 스칼라 하나를 라벨로 읽는다. 작업 트리의 E4가 작은 registry와 0이 아닌 비용에서 `analyze` 입력(새 키 밖이 같음)과 broker 요청, 체결이 같음을 단언하고, 작업 트리의 E7(11.7절의 필수 계획)이 전체 registry(짝 계열과 기준 심볼 포함), 자금관리 정책으로 진입하는 `DecisionIntent` 전략, 0이 아닌 수수료와 slippage, fallback funding 정산 하나에서 broker 요청, 체결, 수량, 가격, 비용이 같음을 단언한다. | `engine.py` `Engine.step_close` 699행 |

**요약의 integrity 세 필드가 바뀌는 조건.** B6, B7, H4는 이 표를 따른다. 세 필드는 최종 감사의 실패 목록 하나로 정해진다. 실패 목록은
여섯 필수 검사(`accounting_identity`, `timestamp_order`, `cost_once`, `net_of_cost`, `deterministic`, `evidence_complete`) 가운데 참이 아닌 것을
그 순서로 모은 목록이다(`core_lib/eval/integrity.py` `check` 25~30행). `deterministic`은 `BacktestEvidenceSink.finalize`가 정하고, 나머지
다섯은 같은 메서드가 부르는 `audit(require_eval_decision=True)`가 정한다(`evidence_sink.py` 623~630행). `Engine.finalize`는 실패 목록이 비면
`integrity_status`를 `passed`, 아니면 `diagnostic_only`로 두고 이 값을 `RunResult`에도 싣는다(`engine.py` 875~876행, 888행~).
`Engine._summary`는 `integrity_passed`를 `integrity_status == "passed"`로, `integrity_failed_json`을 실패 목록 그대로 쓴다(3025~3027행).
그러니 `integrity_failed_json`은 두 run의 실패 목록이 다를 때만 다르고, `integrity_passed`와 요약과 `RunResult`의 `integrity_status`는 한
run의 실패 목록만 비어 있을 때만 다르다. `BacktestCatalogStore.upsert_summary`는 이 세 키를 같은 이름의 `backtest_summary` 열에 그대로 쓰므로
(`catalog_store.py` `_SUMMARY_FIELDS` 83~135행, `upsert_summary` 381~393행), 아래 표는 저장되는 `backtest_summary` 행에도 그대로 맞는다(V49).
두 run을 비교하면 다음과 같다.

| 두 run의 `deterministic` 결과 | 결정성 밖의 다섯 검사 | `integrity_passed`, 요약과 `RunResult`의 `integrity_status` | `integrity_failed_json` | 근거 |
|---|---|---|---|---|
| 같음 | 두 run에서 같음 | 같음 | 같음 | E1 (9)와 (10)(둘 다 통과), E7 (8)(둘 다 `evidence_complete` 실패) |
| 다름 | 두 run 모두 통과 | 다름(`true`와 `false`, `passed`와 `diagnostic_only`) | 다름(`[]`과 `["deterministic"]`) | V40 |
| 다름 | 두 run에서 같은 검사가 실패(예: `evidence_complete`) | 같음(둘 다 `false`, `diagnostic_only`) | 다름(`["evidence_complete"]`과 `["deterministic", "evidence_complete"]`) | V45 |

다섯 검사의 결과가 두 run에서 다른 경우는 H4가 약속하는 범위 밖이다(H4는 B1~B7 밖의 Evidence 행이 같다고 약속하고, E1 (9)와 E7 (8)이 그
경계를 보인다). 그 경우에도 위 일반 규칙이 그대로 적용된다.

`all` run에서도 바뀌지 않는 것(관찰 V18, V41, 보장 E1, E4, E7. 비교하는 두 run의 결정성 결과가 같다는 조건(B6, B7)과 0.4절의 수치 범위를 전제로 한다. 아래의 `integrity_status`는 그 조건에서 같다. 결정성 결과가 다른 두 run에서는 위 표대로 같을 수도 다를 수도 있다): `warmup_candles`와 `warmup_start`(기본 registry의 최대 `min_history`는
`EMA(period=200)`의 200이고 새 항목은 51), `SOURCE_DATA_SNAPSHOT`, `SIGNAL`, `DECISION`, `EXECUTION`, `TRADE`, `POSITION`,
`PORTFOLIO_PNL`과 그것에서 파생되는 표, `RunResult`의 `metrics`, `decision`, `r_multiples`, `integrity_status`, 기존 series의 값.
기본 registry의 `all` run은 BETA와 CORREL 때문에 `reference_symbol`이 필요하다(`test_engine_and_harness.py` 2293~2295행). 새 항목은
단일 계열이라 이 요구를 바꾸지 않는다. 그런 run에서는 기준 심볼의 출처 행이 전략 시간대와 같은 시간대로 기록되어, 기존 출처 계약 검사가
`ohlcv_origin_contract_mismatch`로 실패하고 `integrity_status`가 `diagnostic_only`가 될 수 있다(E7의 fixture에서 관찰, V41). 새 항목이 있든
없든 같으며 이 issue의 범위 밖이다(N12).

이미 저장된 Evidence와 카탈로그 행은 고쳐 쓰지 않는다. 달라지는 것은 바뀐 코드로 다시 돌린 run뿐이다. dev 카탈로그에 `all` run이
몇 개 있는지는 이 단계가 데이터베이스를 읽지 않으므로 세지 않았다(N9).

### 0.3 보존 요구

바뀌지 않아야 하는 것이다. 어느 단계에서든 하나라도 바뀌면 그 단계는 멈추고 보고한다(HARNESS의 escalation 규칙).

| # | 대상 | 범위 | 증명 |
|---|---|---|---|
| H1 | 기존 93개 등록 항목의 값 | 단일 계열 91개는 배치와 상태 두 경로, 짝 계열 BETA와 CORREL은 짝 상태 경로(`make_paired_state`). "모든 입력"은 시험으로 증명할 수 없으므로 **코드 불변식**으로 약속한다: 기존 함수와 기존 항목의 줄을 하나도 바꾸지 않는다. 고정 입력의 시험은 그 불변식의 경계를 보이는 표본이다. | 기존 함수와 항목의 삭제 줄 0(Q9, 불변식), 기존 `REFERENCE`와 parity 시험 통과(Q1), 고정 입력 셋에서 93개 항목의 출력 해시가 변경 전과 같음(Q11, 단일 계열은 두 경로, 짝 계열은 상태 경로를 해시한다) |
| H2 | 기존 시험 결과 | 저장소 전체 | 항목 수만 숫자로 고정한 세 단언(D18)을 빼고 기존 시험의 단언을 고치지 않고 모두 통과(Q1, Q2) |
| H3 | Evidence 골든 값 | `test_trade_money_golden.py`, `test_metrics_golden.py`, 그 밖의 골든 시험 | 고치지 않고 통과(Q1) |
| H4 | 기존 run의 주문, 체결, 사이징, 가격, 비용 | **이전에 유효했던 설정**(변경 전 코드에서 성공하던 backtest `auto`, `explicit`, `all` 설정과 signal-service 설정), **감사한 전략과 정책 조합**(B8), 0.4절의 수치 범위 안의 입력, 비교하는 두 run의 결정성 결과가 같다는 조건(B6, B7). "모든 기존 run"은 유한한 표본으로 증명할 수 없으므로 이 범위로 좁히고, E1, E3~E5, E7, G1 `unchanged`가 경계를 보인다. 주문, 체결, 수량, 가격, 비용 자체는 결정성 결과와 무관하다(결정성 검사는 run 마감에서 Evidence만 본다). | `all` run은 B1~B7 밖의 모든 Evidence 행, `RunResult`의 `metrics`, `decision`, `r_multiples`, `period_returns`, `run_id`와 `evidence_hash` 키 밖의 요약 payload가 같다. 단 integrity 세 필드는 결정성 결과에 따라 다를 수 있다. 이 범위에서는 결정성 밖의 다섯 검사 결과가 두 run에서 같으므로(E1 (9), E7 (8)), 요약 payload의 `integrity_failed_json`은 두 run의 결정성 결과가 같을 때만 같고, 요약 payload의 `integrity_passed`, `integrity_status`와 `RunResult.integrity_status`는 결정성 결과가 같을 때와, 결정성 결과가 달라도 두 run이 다른 검사에서 함께 실패할 때 같다(0.2절의 "요약의 integrity 세 필드" 표, B7, V40, V45). 저장되는 카탈로그 행도 같은 조건을 따른다(`upsert_summary`가 integrity 세 키를 같은 이름의 `backtest_summary` 열에 그대로 쓴다, B7, V49). 두 run의 최종 감사 실패 목록이 같으면(이 범위에서는 결정성 결과가 같으면) 저장되는 `backtest_summary` 행은 H5의 식별·시각 열(`run_id`, `computed_at`) 밖에서 같고, 요약 payload 때문에 생기는 카탈로그 차이는 `backtest_run.evidence_hash`뿐이다(같은 UPDATE가 쓰는 `status`와 `error_message`는 두 run에서 같은 상수이고, `finished_at`과 `evidence_expires_at`은 H5가 빼는 시각 열이다. `evidence_expires_at`이 NULL인지는 두 run에서 같은 `decision_route`와 `envelope_status_declared`가 정한다, `catalog_store.py` 394~414행). 실패 목록이 다르면 요약 payload 때문에 생기는 카탈로그 차이는 `backtest_run.evidence_hash`와, 저장되는 `backtest_summary` 행의 다른 integrity 열이다: E7의 fixture에서는 `integrity_failed_json` 열 하나, V40의 72시간 fixture에서는 `integrity_passed`, `integrity_status`, `integrity_failed_json` 세 열이다(V49). `backtest_run` 행에서는 그 밖에 run 메타 payload로 쓰이는 `resolved_indicators_json`과 `config_hash`도 바뀐다(B1, B2, `catalog_store.py` `register` 273행~가 `_RUN_INSERT_FIELDS`(46행~)를 넣는다)(E1 첫째 부분). 작은 registry와 0이 아닌 비용에서 broker 요청과 체결, 각 봉의 `analyze` 입력에서 새 키 밖이 같음은 E4, 전체 registry와 기준 심볼, 자금관리 정책, funding 정산이 있는 run의 broker 요청, 체결, 수량, 가격, 비용이 같음은 E7(작업 트리), catalog 이력에 따른 결정성 상태는 E3, `explicit` 설정에서 새 항목이 빠진 경우는 E5가 보인다. 나머지는 H5. |
| H5 | 새 항목을 해석하지 않는 run의 출력 | backtest: **정규화된 Evidence**(`BacktestEvidenceSink.normalized_bytes`가 만드는 바이트. `FINDING_CLAIM` 표, 모든 표의 `run_id`와 `backtest_run_id` 열, `BACKTEST_RUN_LOCAL`의 `run_seq`, `run_name`, `submitted_money_management_json`, `prereg_json`, `created_at` 열, `INTEGRITY_CHECK`의 `checked_at` 열, `deterministic` 행을 뺀다, `evidence_schema.py` 72~99행)의 바이트, 그 SHA-256인 `evidence_hash`, 아래 식별·시각 열 밖의 `backtest_summary` 열(요약 payload의 `evidence_hash` 키는 `backtest_summary`가 아니라 `backtest_run.evidence_hash`에 저장되며 앞의 `evidence_hash`와 같다), `period_returns`, 그리고 `RunResult`의 `metrics`, `decision`, `r_multiples`, `integrity_status`. 카탈로그는 식별·시각 필드를 빼고 약속한다. 실제 `backtest_run` 행은 `run_id`, `run_seq`, `evidence_path`, 실행 시각 `started_at`, `finished_at`, `created_at`, `evidence_expires_at`을 빼면 같고(다시 돌릴 때 이름을 바꾸면 `run_name`도 다르다), 실제 `backtest_summary` 행은 두 run의 결정성 결과가 같을 때 `run_id`와 `computed_at`을 빼면 같다(`init-scripts/backtest-service/20260724/01-create-backtest-catalog.sql` 32~78행, 201~254행). 결정성 밖의 다섯 검사 행은 해시하기 전에 기록되어 정규화 Evidence에 들어 있으므로(`evidence_sink.py` `finalize` 623~625행) 정규화 Evidence가 같은 두 run에서 같고, 최종 감사의 실패 목록은 결정성 결과로만 갈린다. 새 항목을 해석하지 않는 run도 결정성 결과는 catalog 이력에 달려 있다(B6, F6). 그래서 integrity 세 필드는 필드마다 다음과 같다(0.2절의 "요약의 integrity 세 필드" 표와 같은 규칙, V40, V45, V49). `integrity_failed_json`(요약 payload의 키와 `backtest_summary` 열)은 두 run의 결정성 결과가 같을 때만 같고, 결정성 결과가 다르면 늘 다르다. `integrity_passed`(요약 payload의 키와 `backtest_summary` 열)와 `integrity_status`(요약 payload의 키, `backtest_summary` 열, `RunResult.integrity_status`)는 결정성 결과가 같으면 같다. 결정성 결과가 달라도 두 run이 결정성 밖의 다섯 검사 가운데 하나 이상에서 함께 실패하면(이 전제에서 다섯 검사 결과는 두 run에서 같으므로 한 run이 실패하면 다른 run도 같은 검사에서 실패한다) 둘 다 `false`와 `diagnostic_only`라 같다. 이 두 필드가 다른 것은 결정성 결과가 다르고 다섯 검사가 두 run 모두 통과할 때뿐이다. 그러니 결정성 결과가 같다는 조건은 `integrity_failed_json`과 저장 행 전체의 같음에는 필요하지만, `integrity_passed`와 `integrity_status` 각각의 같음에는 필요하지 않다. E1 둘째 부분과 E5는 run마다 새 시험용 catalog를 써서(`_run_with_registry`, E5의 `run`이 각각 `_Catalog()`를 만든다) 두 run 모두 `no_prior_config_run`으로 결정성 검사를 통과하는 경우를 비교한다. `period_start`와 `period_end`는 설정에서 나오는 시각이라 같고, `warmup_start`는 첫 preload 봉의 `open_time`(preload가 비면 `None`, `engine.py` 542행)이라 같은 자료와 같은 warm-up 봉 수에서 같다. `RunResult`의 `run_id`와 `evidence_path`도 run마다 달라지므로 약속하지 않는다. E1은 실제 catalog가 아니라 시험용 `_Catalog`가 받는 payload(Engine이 `register`에 넘기는 run 메타와 `upsert_summary`에 넘기는 요약)를 비교하며, 그 payload의 식별·시각 필드는 run 메타의 `run_name`과 요약의 `run_id`뿐이다(`payload_keys_probe.py`). signal-service: 저장하고 내보내는 신호(`PersistedSignal`, `service.py` 498행). | backtest는 E1 둘째 부분과 작업 트리의 E5, signal-service는 G1 `unchanged`(작업 트리에서 발행 목록도 비교), 그리고 D19(core-lib 판 번호를 올리지 않음). 지금 이런 run은 backtest `auto`와 `explicit`의 모든 설정과 signal-service 전부다(새 항목을 선언한 전략이 없다). |
| H6 | `facts series`의 기존 154개 항목 | CLI 출력 한 줄의 바이트 단위(키 순서와 구분자 포함) | Q7(11.7절에서 원래 출력의 바이트를 비교하도록 고침) |

바뀌어도 되는 것: 0.2절의 B1~B8뿐이며 `all` run에만 해당한다. 이것은 비교하는 두 run의 결정성 결과가 같을 때다. 결과가 다르면 B6의 `passed`와
요약 payload와 저장되는 `backtest_summary` 행의 integrity 필드도 0.2절의 "요약의 integrity 세 필드" 표대로 다르다(H4, H5). E1은 run마다 새
시험용 catalog를 써서 결정성 결과가 같은 경우의 이 집합을 정확히 단언한다. 집합 밖의 차이가 하나라도 있으면 E1이 실패한다.

### 0.4 성공했던 `all` run이 계속 성공하는 근거와 그 수치 범위

**지원 수치 범위.** 새 series의 약속은 모든 종가가 유한한 양수이고 `1e150` 이하인 입력에 대해서다. 이것은 등록 조합의 배수 `k = 1`에서 세운
충분 조건이다. 이 범위에서는 종가 50개의 합이 `5e151` 이하이고 Welford 모멘트의 각 곱이 `1e300` 이하이며 밴드가 `2e150` 이하라 float 범위(약
`1.8e308`) 안에 있다. 다른 `k`에서는 `k·σ`가 float 범위를 넘을 수 있으므로 이 조건만으로는 충분하지 않다(관찰: 종가 100 부근에서 `k = 1e308`이면
Upper가 +∞, V39). 이 조건은 필요 조건이 아니다. 범위 밖에서도 맞는 값이 나올 수 있다(아래 (c)).

범위 밖의 계산값은 약속하지 않는다. 관찰한 결과는 아래 셋이다. 이 셋은 관찰한 경우를 적은 것이며 범위 밖의 모든 입력을 나눈 목록이
아니다(V39, V47).

- (a) **유한하지만 틀린 값.** 변동의 제곱이 float 범위를 넘으면 Welford `m2`가 NaN이나 +∞가 된다. NaN은 `_RollingPopulationStdev._remove`
  (`primitives.py` 96행)와 `current`(122행)의 `max(0.0, ·)`에서 0이 되어 **밴드가 middle로 붙은 채 유한한** 값이 된다(관찰: 종가 `1e155`, `1e300`
  규모). 연구 코드도 같은 산술이라 같은 값을 낸다. 이 값은 Engine의 갱신 시 유한성 검사를 지나므로 **run이 멈추지 않고**, `INDICATOR_SNAPSHOT`과
  거래 특징에 기록되고 전략에 넘어간다(관찰: `1e155`와 `2e155`가 번갈아 나오는 preload 55봉 뒤 평범한 평가 봉 넷의 `explicit` run이
  `integrity_status` `passed`로 끝나고 새 키의 네 스냅샷이 모두 밴드 폭 0).
- (b) **비유한 값.** `m2`가 +∞로 남는 봉에서는 밴드가 무한대이고, 종가 50개의 합이 float 범위를 넘으면(관찰: `5e306`, `1e307`) middle이 무한대다.
  두 경우 모두 `warmed_up`은 참으로 남는다. Engine의 갱신 시 유한성 검사가 run을 멈춘다(관찰: 유한한 종가 `5e306`에서 `EMA(period=9)`는 유한하고
  `indicator Bollinger Breakout(multiplier=1.0,period=50) emitted a non-finite value`).
- (c) **맞는 유한값.** 종가가 모두 `2**500`(약 `3.27e150`, 범위 밖)인 60봉에서는 index 49부터 세 밴드가 모두 종가와 같고(σ = 0이라 수학적으로
  맞는 값) 추세와 돌파가 0이며, 배치와 상태가 모든 index에서 같고 상태의 `warmed_up`이 참이다(관찰, V47). 종가 50개의 합(약 `1.6e152`)은 float
  범위 안이고, 종가가 모두 같아 Welford의 편차 `value − mean`이 0이므로 `m2`가 0으로 남는다(`primitives.py` `_add` 79~83행, `_remove` 85~96행).
- 같은 범위 밖 입력에서도 (a)와 (b) 가운데 어느 쪽이 나오는지는 봉마다 바뀔 수 있다. `m2`가 봉마다 0으로 되돌아가거나 +∞로 남기 때문이다(관찰: `1e155`,
  `1.5e155`, `2e155`가 반복되는 preload 뒤에는 폭 0과 폭 +∞가 섞이고, 그 run은 비유한 값이 나온 평가 봉에서 멈춘다).

backtest Engine은 평가 봉마다 `_mark_grid`에서 종가를 mark로 바꾼다. mark는 POSITION 행의 `current_price`와 `mark_price`에 들어가고(`engine.py`
`_position_record` 1785행~), 포지션이 있으면 PORTFOLIO_PNL 행의 포지션 가치와 평가 손익, equity에도 반영된다. `_mark_grid`의 순서는 다음과
같다(`engine.py` 1704~1749행).

- 첫째, mark를 만든다: `to_decimal(candle.close, quantizer=quantize_price)`(1706행).
- 둘째, 포지션이 있으면 `position.update_price(mark)`가 평가 손익을 다시 계산하고, 이어서 `_track_excursions(candle, position)`가 최대 역행과
  최대 순행을 갱신한다(1707~1709행). `_track_excursions`는 진입이 체결된 봉에서는 아무것도 하지 않고 돌아간다(2413~2416행).
- 셋째, `position_value(position)`와 `recompute(self._cash, position)`로 포지션 가치와 equity를 계산하고, 최고 equity와 drawdown을 계산한다
  (1710~1714행).
- 넷째, mark를 담은 POSITION 행을 만든다(1715~1721행). 포지션과 진행 중인 거래가 있으면 그 행을 거래 기록(`_active_trade.position_records`)에
  보류하고, 아니면 바로 기록한다(1722~1725행).
- 다섯째, 마지막으로 PORTFOLIO_PNL 행을 기록하고(1726~1748행) equity 곡선에 더한다(1749행).

Evidence 행의 Decimal 값은 **기록할 때** `1e8`배 정수로 바뀐다(`evidence_sink.py` `record` 336행~, `_normalize_value` 232~240행,
`evidence_schema.py` `scale_decimal` 970~980행). 보류한 POSITION 행은 거래가 끝날 때 `_complete_trade`가 기록하고(1646~1647행), `finalize`는
열린 포지션을 END_OF_DATA로 닫으므로(764~794행) 늦어도 run 마감에서 기록된다. 그래서 평가 봉 종가가 약 `9.22e10`(`MAX_SQLITE_INTEGER / 1e8`)을
넘으면 run은 예외로 실패한다. 다른 예외가 먼저 나지 않으면 그 봉의 mark를 담은 POSITION 행이 기록될 때 `scale_decimal`이 실패하기 때문이다(코드,
관찰한 모든 경우에 실패했다). 그러나 run이 **그 봉에서** 끝난다고는 할 수 없고, 예외의 종류도 하나가 아니다. `Engine.step_close`는
`_update_indicators`를 `_mark_grid`보다 먼저 부르므로(`engine.py` 690~691행), 그 봉에서 지표가 비유한이면 지표 검사의 `ValueError`가 먼저 난다.
아니면 예외의 종류와 자리는 종가의 크기와 열린 포지션(그 크기, 그 봉의 시가에 주문이 체결되는지)에 따라 다르고, 관찰한 경우에는 같은 봉의
high에도 따랐다. 아래는 **관찰한 경우만** 적은 것이며 종가의 크기 구간마다 성립하는 규칙이 아니다(V47, V50). 포지션이 열린 경우의 fixture는
선물 포지션이고 수량은 fixture 기본 `risk_per_trade` 0.01에서 10, `risk_per_trade` 0.00001에서 0.01이다. 바꾼 봉의 high는 따로 적지 않으면
종가의 1.5배다.

- **포지션이 없는 봉**(V47, 첫 평가 봉): 종가 `1e11`과 `1e19`는 그 봉의 `_mark_grid`가 POSITION 행을 바로 기록할 때(1725행) `scale_decimal`의
  `OverflowError("scaled Evidence value exceeds SQLite INTEGER range")`다. 거래 없는 run도 `1e11`에서 같은 예외로 실패한다(V36). 종가 `1e20`과
  `1e30`은 mark를 만드는 줄(1706행)의 `quantize_price`에서 `decimal.InvalidOperation`이고 SQLite 정수 변환에는 닿지 않는다.
- **포지션이 열린 봉, high가 `1e20` 이상**(V50: 종가 `9.99e19`와 high `1.4985e20`, 종가 `1e20`과 high `1e20`이나 `1.5e20`, 이미 열린 포지션의
  봉에서는 종가 `1e30`도): 두 수량 모두 `_mark_grid`에 닿기 전에 `step_open`에서 `decimal.InvalidOperation`이다. 그 봉의 시가에 진입 주문이
  체결되는 봉에서는 체결(643행)의 matcher가 그 봉의 high를 반올림할 때(`core_lib/execution/matcher.py` `_trigger_reference` 65행), 포지션이 이미
  열려 있는 봉에서는 손절과 익절 감시(663행 `walk_triggers`, `matcher.py` `resolve_triggers` 454행)가 high를 반올림할 때다.
- **포지션이 열린 봉, high가 `1e20`보다 작음, 수량 10**(V50):
  - 종가 `1e11`, `1e15`, `1e18`: 그 봉의 `_mark_grid`가 PORTFOLIO_PNL 행을 기록할 때(1727행) `OverflowError`다. 넘친 열은 `position_value`,
    `total_equity`, `unrealized_pnl`, `peak_equity`다(`1e11`에서 확인).
  - 종가 `1e19`: high가 `1e19`이면 `position_value`(1710행, `core_lib/execution/accounting.py` 14행)에서 크기 변환 전에
    `decimal.InvalidOperation`이다. high가 `1.5e19`이면 진입이 체결된 봉에서는 같은 자리이고, 포지션이 이미 열려 있는 봉에서는 그보다 앞서
    `_track_excursions`(1709행, 2423행의 최대 순행 계산)에서 `decimal.InvalidOperation`이다.
  - 종가와 high가 `9.99e19`: `update_price`(1708행, `core_lib/types/position.py` 76행)에서 `decimal.InvalidOperation`이다.
- **포지션이 열린 봉, high가 `1e20`보다 작음, 수량 0.01**(V50):
  - 종가 `1e11`: `_mark_grid`가 끝까지 돌고 run이 다음 봉으로 이어지며, 보류한 POSITION 행을 기록하는 거래 마감에서 `OverflowError`다(넘친 열은
    `current_price`와 `mark_price`). 전략의 청산이 체결되는 봉의 `step_open`(648행, `_complete_trade` 1647행)에서이고, 진입 봉을 바꾼 run에서
    전략이 청산하지 않으면 `finalize`의 END_OF_DATA 청산(794행)에서다.
  - 종가 `1e15`, `1e18`, `1e19`(high `1e19`과 `1.5e19`), 종가와 high `9.99e19`: 그 봉의 `_mark_grid`가 PORTFOLIO_PNL 행을 기록할 때(1727행)
    `OverflowError`다.
- 위의 `decimal.InvalidOperation`은 모두 같은 반올림에서 났다(관찰한 frame, 코드). `quantize_price`와 `quantize_amount`는 소수 8자리로
  반올림하는데(`core_lib/types/money.py` `_quantize` 15~18행, `quantize_price` 21~23행, `quantize_amount` 26~28행) Decimal 기본 문맥의 정밀도가
  28자리라, 정수부가 21자리 이상인 값은 29자리 이상이 필요해 반올림할 수 없다(`1e19`와 `9.99e19`는 28자리로 반올림된다). 관찰한 경우에서
  반올림한 값은 종가 자체(포지션이 없는 봉의 `1e20`, `1e30`), 그 봉의 high(matcher와 `walk_triggers`), 종가나 high와 진입가의 차에 수량을
  곱한 값(`update_price` 76행, `_track_excursions` 2423행), 그 평가 손익에 margin을 더한 값(선물 포지션의 `position_value` 14행)이었다.

따라서 run을 실패하게 하지 않고 범위 밖에 있을 수 있는 것은 preload 봉의 종가뿐이고(평가 봉 종가는 위처럼 늦어도 run 마감에서 실패한다), 그런
입력은 약속 밖이다.

**출처 거부와 계산 결과의 비유한성은 다른 경로다.** 1은 출처 값의 NaN과 무한대만 막고, 2는 범위 안의 계산이 유한함을 말한다. 범위 밖의 유한한
출처가 만드는 계산 결과는 1을 지난다. 그 결과가 비유한이면 Engine의 갱신 시 검사(S3a)에서 멈추고(필수 시험 E2 `overflow`), 유한하면 (a)의 틀린 값이든
(c)의 맞는 값이든 멈추지 않는다. (a)와 (c)는 약속 밖의 값을 기대값으로 고정하게 되므로 시험하지 않는다(8.1절).

1. backtest Engine은 기록할 OHLCV(1분봉, 실행 시간대 봉, 다른 시간대 봉. 구간은 아래)를
   `canonical_json`으로 직렬화하고, 이 직렬화는 NaN과 무한대를 `ValueError("canonical JSON does not support non-finite numbers")`로
   거부한다. 이 거부는 `preload()`보다 먼저 일어나므로 지표 상태는 유한한 종가만 받는다(V25, E2 `nan`). 기록 구간은 스트림마다 다르다:
   1분봉은 기록할 모든 시간대의 preload 시작 중 가장 이른 것부터 `end`까지, 전략 시간대 봉은 그 시간대 preload 시작부터 `end`까지, 다른
   시간대 봉은 그 시간대 preload 시작부터 `end` 이전 마지막으로 닫힌 경계까지다(`engine.py` 2501~2570행). 지표가 읽는 봉은 모두 이 구간 안에 있다.
2. 유한한 종가를 51개 이상 받은 새 상태는 `warmed_up`이 참이고 다섯 출력이 모두 유한하다. 밴드는 유한한 평균과 음이 아닌 분산의
   제곱근에서 나오고 판정은 −1, 0, +1 중 하나다. 단 이것은 위 **지원 수치 범위** 안에서만 성립한다.
3. `all`의 preload는 200봉 이상이라 새 항목의 51봉 요구가 warm-up을 늘리지 않는다.

따라서 **지원 수치 범위 안의 입력에서** 새 항목은 성공했던 `all` run을 멈추게 할 수 없다. 범위 밖의 preload 종가에서는 이 결론이 서지 않는다.
그때 run은 비유한 값이 나온 봉에서 멈출 수도 있고, 멈추지 않고 틀린 유한값을 기록하고 전략에 넘길 수도 있다. 상태가 맞는 유한값을 내는
입력도 있다((c)). 어느 쪽인지는 약속하지 않는다. E1이 성공 경로를, E2 `nan`이 1의 거부를,
필수 시험 E2 `overflow`(11.7절)가 범위 밖의 비유한 계산 결과의 거부를 시험한다.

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
| V8 | 코드, 관찰 | 배치 경로와 상태 경로가 같은 값을 내는가 | `primitives.py` `sma`(125~145행)와 `SmaState.update`(353~366행), `stdev`(223~226행)와 `_RollingPopulationStdev`(59~122행, 570행 별칭); `probe.py` | 코드: `sma`와 `SmaState`는 같은 순서로 더하고 빼며, `stdev`는 `StdevState`와 같은 클래스를 만들어 같은 순서로 갱신한다. 관찰: `random_candles(seed)` 600봉, seed 0, 7, 42, 2026에서 다섯 출력의 불일치 0. 기존 parity 시험은 `isclose(rel_tol=1e-12, abs_tol=1e-12)`로 본다(`test_indicator_parity.py` `assert_parity` 148행). 그러니 기존 시험이 보장하는 것은 근사 같음이고, 정확한 같음은 R1(일곱 입력)과 T2~T5, T8a, T12, T15의 같음 단언이 보장한다. 이 단언은 float `==`(NaN은 NaN끼리 같다고 봄)이며 비트 단위 비교가 아니다(예: `0.0 == -0.0`). 이 문서의 "같다"와 "정확히 같다"는 모두 이 뜻이다. |
| V9 | 관찰 | 출발점이 다르면 밴드가 같은 값이 아니다 | `v9_probe.py`: `random_candles(7, 2000)`을 1, 37, 500, 1200번 봉부터 잘라 다시 계산 | 비교 구간은 잘라 낸 계열의 index 50부터다(판정이 처음 가능한 봉). 6,062봉, 밴드 값 18,186개를 비교했다(index 51부터로 잡으면 6,058봉). 세 밴드 값이 모두 float `==`로 같은 봉은 0개이고 `middle`이 같은 봉도 0개다. `upper` 11개와 `lower` 255개는 우연히 같다. 상대 차이 최대 `2.11e-14`. 추세와 돌파가 다른 봉은 0개다. 이것은 random 계열 하나의 관찰이며, 평탄 구간으로 넘어가는 경우(V24)의 차이를 묶어 주지 못한다. |
| V10 | 관찰 | 시제품의 warm-up | `probe.py` | 기간 50에서 index 0~48은 밴드 NaN, index 0~49는 추세와 돌파 0.0. index 49에서 밴드가 처음 생기지만 앞 봉 밴드가 없어 판정되지 않는다. index 50에서 처음 판정된다. 상태는 50봉 뒤 `warmed_up` 거짓, 51봉 뒤 참. |
| V11 | 관찰 | 손계산 표 | `golden_probe.py`, `golden.out` | 6.2절의 표 A(기간 3), A'(거울), C(NaN 종가, 봉마다의 `warmed_up` 포함), G(기간 50), P(기간 1), H(평탄 전환)를 모두 출력했고 배치와 상태가 모든 봉에서 같다. 첫 판의 `probe.out`에는 표 C와 그 readiness 열이 없었다(11절 Non-blocking 2). |
| V12 | 명령 | registry 항목 수와 집계 | `.venv/bin/python -c ...` | `DEFAULT_REGISTRY.list()` 93개, `REGISTERED_STANDARD_SYSTEMS` 89, follow-up 6개. 새 identifier는 identifier 순서에서 0부터 세어 12번째 자리(`Bollinger Bands(multiplier=2.0,period=20)`와 `CCI(period=20)` 사이)에 들어간다. `min_history` 최댓값은 `EMA(period=200)`의 200이고, 51 이상은 그 밖에 `SMI(long_period=25,period=13,short_period=13,signal_period=3)`(51, 51 이상 중 가장 작음), `KST`(53, 51보다 큰 것 중 가장 작음), `EMA(period=55)`(55), `Connors RSI`(102) 등이 있다. |
| V13 | 명령 | 항목 수를 숫자로 고정한 시험 | `grep -rn` | `services/core-lib/tests/test_indicator_statistics.py` 46행과 `services/core-lib/tests/test_talib_pattern_registry.py` 116행이 `len(DEFAULT_REGISTRY.list()) == 93`, `services/core-lib/tests/test_indicator_registry.py` 167행이 `len(follow_up) == 95 − REGISTERED_STANDARD_SYSTEMS`(160~166행 주석에 "95 systems"). 다른 서비스의 시험에는 지표 개수를 고정한 곳이 없다(`test_integration_postgres_adapters.py` 1393행의 93은 봉 수, `test_evidence_api.py` 166행의 154는 신호 수). |
| V14 | 코드 | 새 항목에 자동으로 걸리는 기존 시험 | `services/core-lib/tests/` 읽기 | `test_indicator_parity.py`의 `test_all_registered_indicators_match_on_long_seeded_random_streams`(186~192행, seed 4개, `isclose` 근사)와 `..._on_flat_streams`(195~197행), `test_min_history_and_seed_warmup`(253~284행); `test_indicator_reference_values.py`의 `test_values_match_an_outside_implementation`(53~64행)와 `test_every_registered_output_is_covered_by_the_outside_comparison`(87~100행); `test_indicator_registry.py`의 78~145행, 194~212행(`test_resolve_enabled_supports_auto_explicit_and_all`과 `test_resolve_specs_is_the_single_descriptor_and_mode_interpreter`의 `all` 단언이 `REGISTERED_IDENTIFIERS`와 같음을 요구), 281~352행; `test_indicator_volatility_no_future_bar.py`의 `test_truncating_the_future_does_not_change_the_present`(38~51행); `test_indicator_volatility_flat_window.py`의 `test_every_volatility_output_stays_finite_on_a_flat_stream`(101~125행, 120번째 봉 뒤의 마지막 값 하나만 본다); `test_core_lib_capabilities.py`의 `test_every_registered_series_names_the_source_of_its_definition`(309~316행, 모든 `pinned_impl`이 비어 있지 않음); `test_talib_pattern_contract.py` 413행(지표 이름이 `pat_`로 시작하지 않음). `test_registry_contains_required_coverage_and_pinned_authority`는 `Bollinger Bands` 말고는 version이 `"1.0.0"`이고 `pinned_impl`에 `technical_indicators_calc_spec.md §`가 있어야 한다(83~85행). |
| V15 | 코드, 명령 | facts `series` | `services/trading-plugins/trading_plugins/facts.py` `series`(110~138행), `_arguments`(725~761행), `_write`(764~765행), `main`(768~780행) | 지표 항목은 `name`, `params`, `min_history`, `kind`, `pinned_impl` 다섯 필드이고, 패턴 항목은 `name`, `params`, `min_history`, `kind`, `version`, `definition_check` 여섯 필드다. 이름은 대소문자까지 정확히 같아야 고른다. 고른 것이 없으면 136행의 검사가 `FactsError("unknown series: ...")`를 낸다. `_arguments`가 payload를 `main`에 돌려주고 `main`이 `_write`(`json.dumps(..., allow_nan=False, ensure_ascii=False, sort_keys=True)`)로 한 줄을 쓴다. `FactsError`면 `{"error": ...}`를 쓰고 1을 돌려주며, 그 밖의 예외와 `SystemExit`은 `{"error": "fact lookup failed"}`를 쓰고 1을 돌려준다(`main` 776~778행). 이름 없이 `series`만 부르면 지표와 패턴 전부를 낸다. 지금 154항목 중 지표 93개. `series "Bollinger breakout"`은 `{"error": "unknown series: Bollinger breakout"}`과 exit 1(명령 실행). 기존 시험 `test_command_line_failure_is_one_json_error_on_stdout`(780~791행)은 `capabilities unknown`만 본다. |
| V16 | 코드 | backtest Engine이 지표 상태를 쓰는 순서 | `services/backtest-service/backtest_service/engine/engine.py` | `Engine.run`(425행~)은 `resolve_series_specs`(453행~)로 고르고, `explicit`이면 전략 필수 series가 빠진 목록을 거부한다. `_warmups_by_stream`(1930~1952행)으로 스트림별 warm-up 봉 수(전략과 해석된 series의 `min_history` 최댓값)를 정하고 `_load_histories`가 모자라면 `insufficient warm-up history: ... requires N, got M`을 낸다. `_prepare_indicator_states`(2083~2091행, 508행에서 호출)가 `make_state()`를 부른다. 그 뒤 run 메타(524~565행), `_record_indicator_definitions`(569행), `_record_source_snapshots`(570행), `preload()`(573행) 순서다. `preload`(587~623행)는 실행 시간대 series에 `seed(preload)`만 하고, 다른 시간대 series에는 `seed(preload[:-1])`, `update(preload[-1])`, `_assert_finite_indicator`를 한 뒤, 둘 다 `warmed_up`이 거짓이면 `ValueError("indicator state did not warm up after required preload")`를 낸다. 평가 봉마다 `Engine.run`의 반복(574~584행)은 `step_open`(625~681행: 대기 주문 체결, funding 경계 정산, 손절과 익절 감시) 뒤 `step_close`(683~723행)를 부르고, `step_close`는 봉을 확정한 뒤 `_update_indicators`, `_mark_grid`, 전략 `analyze` 순서로 부른다(689~702행). `analyze`가 `DecisionIntent` 진입을 돌려주면 `_managed_signal`(1158~1226행)이 정책의 스칼라 입력을 읽는다(V43). `_update_indicators`(2280~2365행)는 실행 시간대 series를 `update`하고 `_assert_finite_indicator`로 보며, 다른 시간대는 그 봉의 종가 시각까지 닫힌 봉이 없으면 저장된 값을 다시 쓰고 하나 이상이면 하나씩 `update`하고 본다. `_assert_finite_indicator(value: object, identifier: str, undefined_outputs: tuple[str, ...] = ())`(2368~2390행)는 static이고 `math.isfinite`로 본다. 짝 계열(BETA, CORREL, 기본 registry의 `all`에 들어 있다)은 다른 길을 간다: `preload`가 짝 preload로 `seed(primary[:-1], reference[:-1])`, `update(마지막 짝)`, 유한성 검사를 하고(593~607행), 평가 봉마다 `_update_indicators`의 짝 계열 반복이 그 봉의 종가까지 닫힌 짝을 하나씩 `update`한다(2321~2337행). 상태는 `ResolvedSeriesSpec.make_state`와 `make_paired_state`가 spec의 factory로 만든다(2083~2091행). |
| V17 | 코드 | 지표 선택과 값을 담는 Evidence | `engine.py` | `resolved_indicators_json`(524~533행), `config_hash`(565행; 입력은 `catalog_store.py` `_CONFIG_HASH_FIELDS` 21~45행), `INDICATOR_DEFINITION`(2247~2278행), `INDICATOR_SNAPSHOT`(2339~2364행), 전략 입력(699행), 거래 특징(1430행, 1667행, 2427행)과 `TRADE_FEATURE_SNAPSHOT`(1689~1702행). |
| V18 | 관찰 | `indicator_mode = "all"`의 영향 | `all_mode_probe.py`(실제 Engine, `engine_module.DEFAULT_REGISTRY`와 `evidence_sink_module.DEFAULT_REGISTRY`를 작은 registry로 바꿈, 60봉 preload와 `_candles()`의 평가 봉 넷, 거래 하나) | registry `{EMA(period=9), EMA(period=55)}`와 거기에 시제품 항목을 더한 registry로 `all` run 두 번: 카탈로그 run 필드는 `config_hash`와 `resolved_indicators_json`만 다르다(`warmup_candles`는 둘 다 55). Evidence 표는 `BACKTEST_RUN_LOCAL`(`config_hash`, `resolved_indicators_json`, 실행 시각 `created_at`), `INDICATOR_DEFINITION`(2행에서 3행), `INDICATOR_SNAPSHOT`(8행에서 12행, `snapshot_seq` 밀림), `TRADE_FEATURE_SNAPSHOT`(`features_json`), `INTEGRITY_CHECK`(`detail_json`, 실행 시각 `checked_at`)만 다르다. `TRADE`, `EXECUTION`, `POSITION`, `PORTFOLIO_PNL`, `DECISION`, `SIGNAL`은 같고 `metrics`와 `decision`은 `repr`이 같다(`metrics`의 `==`는 NaN 필드 때문에 거짓이라 `repr`로 비교했다). 기본 registry와 기본 registry에 시제품을 더한 registry로 `auto` run 두 번: Evidence 해시가 같고 카탈로그 run 필드가 모두 같다. 둘째 관찰(`all_mode_probe2.py`): `all` 두 run의 Evidence 해시가 다르고, 시험용 catalog가 받은 요약 payload(`_Catalog.summaries`)는 `evidence_hash` 키만 다르며 그 값이 `RunResult.evidence_hash`, `deterministic` 행의 `current_evidence_hash`와 같다. R1의 `snapshot_seq`는 1부터 빈틈없이 이어지고 `(feature_ts, resolved 순서)`로 매겨져 각 평가 봉에서 새 키가 먼저다. R0의 봉 `j`(0부터)의 두 행 `2j+1`, `2j+2`는 R1에서 `3j+2`, `3j+3`이 된다. `auto` 두 run은 요약과 `period_returns`까지 같다. 셋째 관찰(`all_mode_probe3.py`): 평가 구간을 72시간으로 늘리면 `period_returns`가 3개(일별)가 되고 두 `all` run에서 같으며, 요약 payload의 차이는 여전히 `evidence_hash` 키 하나다. 4봉 평가 구간에서는 `period_returns`가 비어 있어 같음 단언이 아무것도 증명하지 못한다. `EMA(period=55)`를 넣은 이유는 D20. 이 저장소의 기존 `all` 시험은 `reference_symbol is required`에서 멈추는 것 하나뿐이다(`test_engine_and_harness.py` 2293~2295행). |
| V19 | 코드 | 연구 시험의 실행 방법 | `scripts/research/pyproject.toml`, `docs/research/orange-approximation-plan.md` 125~126행 | 저장소 루트에서 `.venv/bin/python -m pytest scripts/research/tests -q`를 실행하면 pytest가 `scripts/research/pyproject.toml`을 설정 파일로 찾아 rootdir를 `scripts/research`로 잡고 `pythonpath = ["."]`로 `orange`를 import한다. `core_lib`은 `.venv`에 editable로 설치된 것을 import한다. `pytest services -q`는 이 시험을 모으지 않는다. ruff 규칙은 `B, E, F, I, UP`, 줄 길이 100, mypy는 `orange`, `tests`에 strict. 기준선 `69 passed`. 시험은 `from .helpers import ...`로 도우미를 쓴다. |
| V20 | 명령 | 기준선 | `.venv/bin/python -m pytest services/core-lib/tests -q` | `1615 passed`. |
| V21 | 명령 | 이름 충돌 | 변경 전 목록에 대한 `grep -rniI "bollinger breakout\|bollinger_breakout\|BollingerBreakout"`(services, scripts, docs, apps; 이 설계 문서와 `.claude/OBJECTIVE.md`는 뺌) | 결과 없음. `facts.py` 소스와 능력 값에도 없다. 같은 명령을 이 문서까지 넣어 돌리면 이 문서가 걸린다. |
| V22 | 코드 | 표준 문서의 구조 | `docs/references/technical_indicators_calc_spec.md` | 수록 기준은 "★4 이상, 원저자 실명과 1차 출처"이고 예외는 APO(§2.28) 하나라고 3행에 적혀 있다. §3은 3.1~3.12(마지막 3.12 ACCBANDS, 598~610행). §10 의존성 맵은 1083~1178행이고 `STD --> Bollinger`(1155행)가 있다. §11은 1180~1205행, §3 행은 14개, 합계 95, 대안 집계 여섯 줄(98, 93, 94, 94, 96, 96). §13의 27번 끝 문장이 "APO는 이 명세서에서 1차 출처가 없는 유일한 항목이다". |
| V23 | 관찰 | 다시 `seed`할 때 무엇이 보이는가 | `mutation_probe.py`, `mutation.out` | `_value`를 되돌리지 않는 파괴는 T6a가 잡는다. 두 primitive를 함께 되돌리지 않는 파괴는 첫 판의 T6(네 봉, 모두 10)으로 **잡히지 않는다**. 네 봉이 기간 3의 창을 모두 밀어내 남는 차이가 없기 때문이다. 다시 넣는 봉이 0~4개인 모든 경우를 새 상태와 견주면(T6b) 잡힌다. `SmaState`만 되돌리지 않는 파괴는 T6b로도 잡히지 않는다. 창이 다시 차기 전에는 `StdevState`의 NaN이 밴드를 NaN으로 가리고, 창이 찬 뒤에는 수학적으로 같은 창이라 반올림 잔차만 남기 때문이다. 가격 규모가 크게 다른 이력 뒤에 다시 `seed`하면(T6c) 잔차가 드러난다: `middle` `1.1260000001522712`(새 상태 `1.1260000000000003`). `StdevState`만 되돌리지 않으면 `upper` `1.1334934867551765`(새 상태 `1.1443847763108506`). `_last_close`나 `_prior_middle`만 되돌리지 않는 파괴는 어떤 입력으로도 보이지 않는다(I1). |
| V24 | 관찰 | 평탄 구간으로 넘어간 뒤의 밴드 | `flat_probe.py`, `golden.out` 표 H | 종가 99.0 50개 뒤 100.0 120개에서 130번 봉(창 81~130이 모두 100.0)의 값은 `middle` 100.0, `upper` 100.00000031449571, `lower` 99.99999968550429, 추세 +1, 돌파 0이다. 폭은 `6.289914153967402e-07`이고 99~169번 봉에서 일정하며 그 구간에 돌파는 없다. 같은 봉을 `closes[81:]`부터 새로 계산하면 세 밴드가 모두 100.0이고 추세는 0이다. Welford 모멘트가 앞 이력의 잔차를 나르기 때문이다. random 이력 400개 뒤에 그 마지막 종가를 80봉 반복한 계열에서는 `middle`이 종가와 몇 ulp 다르고 폭이 0인 경우와 아주 작은 양수인 경우가 모두 있었고, 평탄 창 안의 돌파는 0건이었다(관찰이며 보장 아님). |
| V25 | 관찰, 코드 | backtest Engine은 비유한 OHLCV를 지표보다 먼저 거부한다 | `engine_paths_probe.py`(실제 Engine); `engine.py` `Engine._record_source_snapshots`(2501행~), `Engine._record_ohlcv_snapshot`(2680행~, 2709행 `canonical_json`); `evidence_schema.py` `_plain_shortest_float` 848행 | 실행 시간대 preload의 0~59번 중 5, 9, 10, 59번 봉, 평가 봉, 다른 시간대(4h) preload의 끝에서 1, 50, 51번째 봉, 시작 뒤 첫 4h 봉의 종가를 NaN으로 바꾸거나 preload 마지막 봉의 종가와 high를 +∞로 바꾸면 모두 `ValueError: canonical JSON does not support non-finite numbers`로 끝난다. 호출 순서상 `preload()`보다 먼저다. preload가 50봉이면 `insufficient warm-up history: BTCUSDT 1h requires 51, got 50`. 깨끗한 입력에서는 실행 시간대와 4h 모두 성공하고, 4h 값은 4h 봉이 닫히는 실행 봉에서만 바뀐다. |
| V26 | 코드 | signal-service의 경로 | `services/signal-service/signal_service/application/service.py` | `start`(103행~)는 항상 `resolve_series_specs("auto", ...)`(145~152행)로 고른다. 실행 시간대 이력이 `required_warmup + 1`보다 적으면 `insufficient finalized history: requires N+1, got M`(186~193행). `decision_window`의 앞 `required_warmup`봉을 `_confirmed`로 두고(211행) 실행 시간대 series를 `seed(self._confirmed)`(253행)한다. 다른 시간대는 `seed(series_history[:-1])`, `update(series_history[-1])`, `_assert_finite_indicator`(266~271행)를 한다. 그 뒤 `warmed_up`이 거짓이면 `did not warm up`(276~277행). 마지막 봉은 `_process`(278행, 426행~)가 `_advance_non_execution_series`(502행~)로 다른 시간대를 밀고(새 봉이 없으면 저장 값 유지) 실행 시간대 series를 `update`하고 본다. `poll`(304~329행)은 새 봉이 없으면 아무것도 하지 않고 `SignalCycleResult(None, gaps)`를 돌려주고, 빈 봉(gap)이 있거나 처리하지 않은 봉이 둘 이상이면 `SignalStateRecoveryRequired`를 내며(runner가 받아 `rewarm`한다), 새 봉이 하나일 때만 `_process`로 넘긴다. `_process`는 봉을 `_confirmed`에 붙이고 다른 시간대와 실행 시간대 상태를 갱신한 **뒤에** 유한성을 보고(433~465행), 검사를 지나면 `analyze`를 부른 직후 `_last_close`를 옮긴다(468~479행). 전략 결과의 검증, `DecisionIntent` 진입의 정책 처리(`_materialize_decision`, 스칼라가 아니면 614행의 `ValueError`), 저장과 발행은 `_last_close`를 옮긴 **뒤**다. 저장은 `sink.store`이고, 발행은 `store`가 참(새 신호, 중복이면 거짓)을 돌려주고 queue가 설정된 때만 한다(497~499행, `ports.py` `SignalSink.store`). 그래서 비유한 `poll`은 상태를 이미 바꾼 채 예외를 내고, 그 봉은 다음 `poll`에서 다시 "새 봉"이 된다(V35). runner는 `SignalStateRecoveryRequired`에서만 `rewarm`하고, 그 밖의 예외는 기록하고 다음 주기에 다시 `poll`한다(`runner.py` 142~187행). `rewarm`(281~302행)은 `_config`와 `_last_close`를 비운 뒤 `start`를 부르는데, `start`는 `_config`를 195행에서 정한 뒤 시드와 warm-up 검사(276~277행)를 하므로 warm-up에서 실패한 `rewarm` 뒤에는 `_config`는 있고 `_last_close`는 None이다. 그 뒤의 `poll`은 `RuntimeError("signal generation session has no processed candle")`(315행)를 낸다(V42). `_assert_finite_indicator(value: object, identifier: str)`(833~841행)는 `undefined_outputs` 면제가 없다. 입력 봉의 값이 유한한지 보는 곳은 없다. 그러니 NaN과 무한대 종가가 지표 상태에 닿을 수 있다. |
| V27 | 관찰 | 무한대 종가 | `flat_probe.py` | 55번 봉 종가와 high가 +∞이면 그 봉의 상태 값은 `middle`, `upper`, `lower`가 모두 +∞, 추세 +1, 돌파 0이고 `warmed_up`은 참이다(NaN만 보는 검사라서). 이동합이 무한대이고 Welford 분산은 `sqrt(max(0.0, nan))`로 0이 된다. 그 봉이 창을 벗어나면 이동합이 ∞ − ∞로 NaN이 되어 다시는 값이 나오지 않고 `warmed_up`은 거짓이다. 배치 경로도 같은 값을 낸다. 연구 코드도 같은 `bollinger_bands`를 쓰므로 같다. |
| V28 | 관찰 | 매개변수 오류, 빈 입력, registry 배치 경계 | `golden.out` | 두 경로 모두: period 0은 `ValueError("period must be positive")`, multiplier 0.0은 `ValueError("multiplier must be positive")`, period 1.5와 `True`는 `TypeError("period must be int")`(상태는 `SmaState`가 낸다). 둘 다 틀리면 배치는 multiplier, 상태는 period를 먼저 알린다. `bollinger_breakout([])`는 `[]`. `compute_batch`: 0봉과 50봉은 `ValueError("Bollinger Breakout(multiplier=1.0,period=50) requires 51 candles, got N")`, 51봉은 성공하고 `compute_vectorized`와 같다. `decision_time`을 49번 봉 종가 시각으로 주면 `UnfinalizedCandleError`, `decision_time`이 없으면 마지막 봉 종가 시각을 쓴다(`registry.py` 213~218행). identifier로도 이름으로도 고른다. `"Bollinger breakout"`은 `KeyError("indicator is not registered: Bollinger breakout")`. |
| V29 | 코드 | 전략과 자금관리는 지표를 키로만 읽는다 | `trading_plugins/strategies/` 일곱 파일, `core_lib/strategy/base.py` 229행, 247행, 323~335행; `engine.py` 1256행 | 다섯 전략(Bollinger Band Bounce, Bollinger RSI Reversion, MACD EMA200 Zero Line, SuperTrend EMA200 Flip, Vessel Reference)은 `market_data["indicators"]`에서 `series_key_of(...)`나 `series(...)`로 만든 키를 읽는다. Donchian Breakout ATR과 Three Bar Reversion은 `required_indicators=[]`이고(각 72행, 59행) mapping의 타입만 확인한다. 지표 매핑을 돌며 판단하는 곳은 없다(`base.py` 229행은 매핑을 복사할 뿐이다). Engine은 mapping 전체를 `analyze`에 넘기므로(699행) 이것은 감사한 일곱 전략에 대한 사실이지 런타임이 강제하는 규칙이 아니다. 자금관리 정책은 Engine이 라벨로 찾아 주며 스칼라 값이어야 한다(1255~1258행, signal-service 612~616행). 다섯 출력 dict를 받으면 `requires current <label>`로 거부한다. |
| V30 | 코드, 명령 | core-lib 판 번호 | `services/core-lib/pyproject.toml` 7행 `version = "0.2.0"`, `core_lib/__init__.py`, `engine.py` 14행, `catalog_store.py` `_CONFIG_HASH_FIELDS` | `core_lib_version`은 `config_hash`의 입력이다. BETA와 CORREL 등록(커밋 `3e65a3e`)은 판 번호를 올리지 않았다. core-lib 자신의 판 번호를 단언하는 시험은 없지만, `test_no_reduplication.py` 247행, 251행, 255행이 backtest-service, signal-service, wallet-service의 의존성 고정 `core-lib==0.2.0`을 단언한다. |
| V31 | 관찰 | 파괴별 검출 | `mutation_probe.py`, `mutation.out`, `first_mismatch.py` | 8.3절 표의 "관찰" 열이 이 출력이다. 첫 판의 예측 중 M1을 R1이 잡는다는 것과 M7을 T4가 잡는다는 것은 틀렸다(11절 지적 8). M5는 R1 `integer-ties`의 index 60, 키 `trend`(기대 1.0, 실제 0.0)에서, M6은 R1 `nan-close`의 index 150, 키 `trend`(기대 −1.0, 실제 0.0)에서 두 경로 모두 처음 어긋난다. |
| V32 | 명령 | 기존 항목 출력의 기준 해시 | `existing_outputs.py`, `existing_outputs_before.txt` | HEAD에서 93줄(항목마다 identifier와 SHA-256). 입력은 `reference_candles()`, `random_candles(0)`, `random_candles(7)`이고 단일 계열은 배치와 상태, 짝 계열은 상태 경로다. 다시 돌려도 바이트 단위로 같다. |
| V33 | 관찰 | E2와 G1의 기대값 | `e2_probe.py`(실제 Engine), `g1_probe.py`(실제 `SignalGenerationService`, 시제품 항목을 넣은 registry를 `indicators=`로 넘김) | E2 `ok`: `enabled_reason`이 `explicit`, 새 키 스냅샷 4행, 값이 `compute_vectorized(preload[-51:] + evaluation)`과 정확히 같다. G1: `ok`는 시작과 `poll` 모두 배치의 마지막 값과 같고, `seed_nan`은 `did not warm up`, `poll_nan`은 `non-finite`, `short`는 `requires 52, got 51`, `aged_nan`은 성공하고 배치와 같으며, 4h의 마지막 봉 NaN은 `non-finite`, 끝에서 51번째 봉 NaN은 `did not warm up`이다. G1 `unchanged`: 새 항목을 선언하지 않는 `_ProbeStrategy`의 저장 신호 2개가 새 항목이 있는 registry와 없는 registry에서 같다(`g1_unchanged_probe.py`). E2의 `nan`과 `short`은 V25. |
| V34 | 관찰 | 한 catalog에서의 결정성 이력 | `history_probe.py`(HEAD `27e633e`의 등록 항목, 시험용 `_Catalog` 하나) | 옛 registry로 두 번, 새 registry로 두 번 `all` run을 돌리면 `status`가 차례로 `no_prior_config_run`, `matched`(첫 run과 비교), `no_prior_config_run`(옛 hash run과 비교하지 않음), `matched`(셋째 run과 비교)이고 모두 `passed` 1, `integrity_status` `passed`다. `comparison_hash_override`로 옛 hash의 비교를 강제로 틀리게 하면 그 run은 `diagnostic_only`다. |
| V35 | 관찰 | 비유한 `poll` 뒤의 재시도 | `retry_probe.py`, `retry_corrected_probe.py`, `planned_probe.py`(실제 `SignalGenerationService`) | 52봉으로 시작한 뒤 NaN 종가 봉을 `poll`하면 `non-finite`이고 `_confirmed`는 53, `_last_close`는 그대로, 상태 middle은 NaN이다. 같은 경계에서 다시 `poll`하면 같은 봉을 다시 붙이고(54) 다시 `non-finite`다. 다음 유한한 봉이 오면 `poll`이 `SignalStateRecoveryRequired`(둘 이상 미처리)를 내고, `rewarm`은 NaN 봉이 시드의 마지막 51봉 안에 있는 동안 `did not warm up`, 그 뒤로는 성공한다. 이것은 `rewarm`을 직접 거듭 부른 관찰이다. runner의 자동 경로에서는 첫 `rewarm`이 실패하면 `_last_close`가 None으로 남아 그 뒤의 `poll`이 `RuntimeError`를 내고 runner가 다시 `rewarm`하지 않는다(V42, 11.7절 지적 5). 신호를 내는 전략으로 보면 실패한 `poll`과 재시도에서 저장과 발행이 늘지 않는다. 그러나 피드가 NaN 봉을 **제자리에서 유한한 값으로 고친** 뒤 같은 경계에서 다시 `poll`하면, 재시도마다 고친 봉이 상태에 또 들어가 49번 실패한 뒤 50번째에 성공하고 그때 전략이 받는 값은 실제 이력의 값과 다르다(middle 153.0, 실제 128.5). 원인은 `_process`가 검사 전에 상태를 바꾸는 서비스의 일반 순서이며 새 항목만의 일이 아니다(D8). |
| V36 | 관찰 | 큰 유한 종가 | `overflow_probe.py`, `overflow2_probe.py`, `bound_probe.py`, `bound_trace.py` | 종가 `1e150`, `1e153`에서 상태는 준비되고 유한하다. `1e155`, `1e300`에서는 유한하지만 밴드가 middle로 붙는다(편차 0). `5e306`, `1e307`에서는 `warmed_up` 참에 밴드 무한대다. 실제 Engine(`explicit`, EMA9와 새 항목)은 `5e306`에서 `indicator Bollinger Breakout(multiplier=1.0,period=50) emitted a non-finite value`로 멈추고(EMA9는 유한), 거래가 없어도 평가 봉 종가 `1e11`에서 `_mark_grid`의 POSITION 기록이 `OverflowError: scaled Evidence value exceeds SQLite INTEGER range`로 멈춘다. |
| V37 | 관찰 | 0이 아닌 비용에서 `all` run의 전략 입력과 주문 | `b8_probe.py`(작은 registry, 수수료 0.0005, 진입 slippage 0.0003, 청산 slippage 0.0002, funding 0.0001) | 두 run의 broker 요청 2개와 체결 2개가 같고 수수료가 0이 아니다. `analyze` 호출 72번 모두에서 R1의 지표 mapping은 새 키를 빼면 R0와 같고 새 키는 매번 있다. `r_multiples`가 같다. |
| V38 | 관찰 | 출발 봉이 다른 계산, multiplier 가드, supplied `decision_time`, `auto` 선언 | 일회성 명령, `planned_probe.py` | 종가 `1e8` 하나 뒤 `1e-8` 52개의 마지막 봉 upper는 처음부터 계산하면 `0.2828427273757802`, 첫 `1e-8`부터 계산하면 `1.0000000000000005e-08`이다(출발 봉에 따른 차이에 오차 한계가 없다). multiplier NaN과 +∞는 배치(`bollinger_bands`의 `multiplier <= 0.0`, `volatility.py` 108행)와 상태(1182행) 모두를 지나 NaN이나 무한대 밴드를 낸다. `compute_batch`는 supplied `decision_time`(마지막 봉 종가)으로 51봉을 받아 `compute_vectorized`와 같은 값을 내고, 가장 늦은 봉을 목록 맨 앞에 둔 52봉은 `decision_time` 없이는 `UnfinalizedCandleError`, 가장 늦은 종가를 주면 받아들인다. backtest `auto`에서 전략이 새 항목을 선언하면 `INDICATOR_DEFINITION.enabled_reason`이 `auto`이고 스냅샷이 같은 첫 봉부터의 배치와 같으며 전략이 매 봉 그 키를 받는다. |
| V39 | 관찰, 코드 | 범위 밖 종가와 큰 배수의 결과 | `probes/range_probe.py`, `probes/engine_range_probe.py`; `primitives.py` `_RollingPopulationStdev._remove`(85~96행), `current`(118~122행) | 상태(종가가 규모 × (1, 1.5, 2)의 반복인 60봉): `1e150`, `1e153`은 유한하고 폭이 0보다 크다. `1e155`, `1e300`은 유한하고 폭 0이다. `5e306`, `1e307`은 middle이 +∞이고 `warmed_up`이 참이다. `1e155` 규모 55봉 뒤 종가 100.0 다섯 봉을 넣으면 폭 0(유한)인 봉과 폭 +∞인 봉이 섞인다. NaN이 된 `m2`는 `max(0.0, ·)`에서 0이 되고 +∞인 `m2`는 남기 때문이다. 배수: 종가 `100 + (i mod 7)` 60봉에서 `k = 1e306`이면 마지막 봉 Upper `1.979898987322334e+306`(유한), `k = 1e308`이면 Upper +∞, Lower −∞. 실제 Engine(`explicit`, EMA(9)와 새 항목, preload 55봉, high와 low는 종가의 1.5배와 0.5배): `5e306` 반복 preload는 평가 봉이 같은 규모이든 100 부근이든 `indicator Bollinger Breakout(multiplier=1.0,period=50) emitted a non-finite value`로 멈춘다. `1e155`, `1.5e155`, `2e155` 반복 preload 뒤 평가 봉 넷(100~103)도 같은 메시지로 멈춘다. `1e155`, `2e155` 교대 preload 뒤 같은 평가 봉 넷은 `integrity_status` `passed`, 거래 1, 거래 특징 4행으로 끝나고 새 키의 네 스냅샷 모두 폭 0이다(middle 약 `1.4e155`). |
| V40 | 코드, 관찰 | 결정성 상태와 요약 payload | `evidence_sink.py` `BacktestEvidenceSink.finalize` 629~653행, `catalog_store.py` `determinism_reference` 570~614행, `engine.py` `Engine.finalize` 803~897행, `Engine._summary` 3025~3027행; `probes/b7_probe.py` | 코드: 비교 run이 없으면 `same_schema_run_exists`일 때 `source_changed`, 아니고 `same_config_run_exists`일 때 `evidence_schema_changed`, 그 밖에는 `no_prior_config_run`이다. 통과는 직렬화 안정, catalog config 일치, catalog source 일치, 앞 해시 일치(비교 run이 없으면 참)의 논리곱이다. 요약 payload의 `integrity_passed`, `integrity_status`, `integrity_failed_json`은 이 결과를 담은 최종 감사에서 나오고, gate와 결정은 그 앞의 예비 감사(결정성 기본값 참, `evidence_sink.py` 569행)에서 나온다. 관찰(작업 트리의 시험 도우미, 72시간 fixture): 시험용 catalog 하나에서 R0의 `all` run(`no_prior_config_run`, 통과), `comparison_hash_override`로 비교를 틀리게 한 R0 run(`mismatched`, `passed` 0, `diagnostic_only`), R1의 `all` run(`no_prior_config_run`, 통과). 둘째와 셋째 run의 요약 payload는 `run_id`를 빼면 `evidence_hash`, `integrity_failed_json`(`["deterministic"]`과 `[]`), `integrity_passed`, `integrity_status` 네 키가 다르다. |
| V41 | 관찰, 코드 | 전체 registry의 `all` run, 자금관리 정책, funding | `probes/e7_probe.py`; `engine.py` `Engine._settle_at_boundary` 1837~1887행, `evidence_sink.py` 출처 계약 검사 1081~1099행 | 실제 Engine, `DEFAULT_REGISTRY`(94)와 새 항목만 뺀 registry(93), `all`, `reference_symbol = "ETHUSDT"`(1시간봉과 그 1분봉), `_breakout_history(210, 24)`, `_DeclaringPinStrategy`를 이어받아 `_BASE` 봉에서 `ENTER_LONG`, `_BASE + 8h` 봉에서 `EXIT`을 내는 전략과 manual 정책(ATR(14). 전략은 손절 배수 1.5와 보상 비율 1.5를 선언하지만 run은 2.0과 2.0으로 해석한다, V46), 수수료 0.0004, 진입과 청산 slippage 0.0005, funding fallback 0.0001(`_Feed.funding`이 `LookupError`를 내서 fallback을 쓴다). 두 run 모두 정의된 지표가 94와 93, 요청 2, 체결 2, 2026-01-01 08:00 UTC의 fallback funding 정산 1건, 거래 하나(`SIGNAL_EXIT`)이고 요청과 체결의 `repr`, 거래 행(진입과 청산 가격, 수량, 수수료, slippage, funding), funding 행, `r_multiples`가 같다. 체결 가격 104.55225와 102.44875, 수량 6.25, 수수료 0이 아님. 한 run에 약 1.5초. 두 run 모두 `integrity_status`가 `diagnostic_only`이고 실패한 검사는 `evidence_complete`의 `ohlcv_origin_contract_mismatch` 하나다. 원인(코드): 출처 계약 검사가 출처 행을 `snapshot_id` 순으로 읽어 시간대만을 키로 계약을 담으므로(`contracts[row_timeframe]`), 나중에 기록된 ETHUSDT 1h 행(warm-up 30, 54행)이 BTCUSDT 1h 행(warm-up 200, 224행)을 덮어쓰고 BTCUSDT 1m 계약과 비교된다. 새 항목과 무관한 기존 동작이다(N12). |
| V42 | 관찰, 코드 | signal-service의 재시도, 실패한 `rewarm`, 명시적 `rewarm` | `probes/retry_probe.py`; `series_resolution.py` `series_specs_from_descriptors` 170~181행, `registry.py` `IndicatorRegistry.list` 140~142행, `service.py` `rewarm` 281~302행, `start` 195행, `poll` 313~315행, `runner.py` 142~187행 | `auto`의 해석 순서는 `indicators.list()`의 identifier 순서이므로 `Bollinger Breakout(...)`이 `EMA(period=9)`보다 앞이고, `_process`에서 먼저 갱신되고 검사된다. 작업 트리의 `_EmittingBreakoutProbeStrategy`(EMA(9)와 새 항목 선언, 매 판단에 신호)로 52봉에서 시작(저장 1, 발행 1)한 뒤 52번 봉(NaN 종가)의 `poll` 두 번이 모두 `indicator Bollinger Breakout(multiplier=1.0,period=50) emitted a non-finite value`이고 (1, 1)에 머문다. 53번 봉에서 `SignalStateRecoveryRequired`. 그 경계의 `rewarm`은 `did not warm up`이고 그 뒤 `_last_close`는 None, `_config`는 있다. 그 뒤 60번, 104번 봉 경계의 `poll`은 모두 `RuntimeError: signal generation session has no processed candle`이다. 명시적 `rewarm`은 103번 봉 경계에서 `did not warm up`(NaN 봉이 마지막 시드 봉의 51봉 앞이라 앞 middle이 NaN), 104번 봉 경계에서 성공하고 저장과 발행이 (2, 2)가 된다. 새 항목을 뺀 fixture(EMA(9)만 선언하고 신호를 내는 `_ProbeStrategy`)에서도 11.7절 전의 G1 `retry_after_nan` 단언(`match="non-finite"`, 개수, `SignalStateRecoveryRequired`)은 모두 성립했다. 메시지가 `indicator EMA(period=9) emitted a non-finite value`이고, 명시적 `rewarm`이 103번 봉 경계에서 이미 성공한다는 점만 다르다. 53번 봉 경계의 `rewarm`은 새 항목이 있든 없든 `did not warm up`이다(11.8절에서 다시 돌려 확인). |
| V43 | 코드 | 정책 선언의 처리 순서 | backtest: `engine.py` `Engine.run` 449~460행, `_record_indicator_definitions` 2275행, `step_close` 692~723행, `_managed_signal` 1181~1185행, `_money_management_volatility` 1240~1258행, `_handle_money_management_error` 725~739행, `_record_blocked_candidate` 2948~2968행; signal-service: `service.py` `start` 132~152행, `_process` 468~499행, `_materialize_decision` 596~614행 | 정책이 전략 시간대에서 새 항목을 선언하면(배포된 정책은 그렇지 않다) 그 선언은 전략의 선언과 같은 목록으로 해석된다. 새 항목은 상태가 만들어지고 시드되며, backtest에서는 정의 행(`enabled_reason`은 `indicator_mode`)과 봉마다의 스냅샷이 기록되고, 두 서비스 모두 다섯 출력 dict가 `analyze`에 넘어간다. 스칼라 검사는 전략이 `DecisionIntent` 진입(`ENTER_LONG`, `ENTER_SHORT`)을 돌려줄 때만 일어난다. 청산과 HOLD는 정책 입력을 읽지 않는다. backtest: `MoneyManagementError("policy ... requires current <label>")`를 `_handle_money_management_error`가 받아, 정책이 있으므로 `CANDIDATE_EVENT`(`blocked_by = "money_management_rejected"`)를 기록하고 돌아간다. 그 진입의 SIGNAL 행과 주문은 없고 run은 계속된다. signal-service: `_last_close`를 옮긴 뒤 `_materialize_decision`이 `ValueError("money management requires current <key>")`를 내므로 저장과 발행이 없고 `start`나 `poll`이 그 예외로 끝나며, 그 봉은 다음 `poll`에서 다시 처리되지 않는다. |
| V44 | 명령, 관찰 | 시험 수집, Q7의 바이트 비교, 거래 없는 run, 상수 계열 | `pytest --collect-only`, 일회성 명령, `probes/e8_probe.py` | 작업 트리(2026-12-14)에서 core-lib 1,667, 연구 77, G1 10, K1 1이다. backtest는 `-k "bollinger or registering_an_indicator or all_mode or new_entry"`가 11.7절의 계획 시험을 더하기 전에는 8개(E1, E2 셋, E3~E6)를, 더한 뒤(11.8절에서 다시 모음)에는 11개(E1, E2 넷, E3~E8)를 모으고 다른 시험은 모으지 않는다. core-lib, 연구, G1의 수는 11.8절에서 다시 모아도 같다. 지금까지 적은 selector `-k "bollinger or registering_an_indicator"`는 4개만 모아 E3~E6을 빠뜨린다. facts `series` 출력 한 줄에서 새 항목의 직렬화(`json.dumps(entry, allow_nan=False, ensure_ascii=False, sort_keys=True)`)와 뒤의 `", "`를 한 번 지우면 41,615바이트(main 출력의 기록과 같은 크기)이고, 그 결과는 새 항목을 뺀 목록을 같은 옵션으로 다시 쓴 줄과 같다. `test_multi_timeframe_series_aligns_without_future_values_and_records_its_source`의 전략 `_MultiTimeframeStrategy`는 늘 `None`을 돌려줘 거래가 없지만 이 시험은 `TRADE_FEATURE_SNAPSHOT` 행 수를 단언하지 않는다. 새 항목을 선언하고 거래하지 않는 `auto` run(`_breakout_history(55, 4)`)은 `TRADE` 0행, `TRADE_FEATURE_SNAPSHOT` 0행, 새 키 스냅샷 4행(같은 첫 봉부터의 배치와 같음), `integrity_status` `passed`다. 종가 100.0 120봉을 0번 봉부터와 30번 봉부터 계산하면 비교할 수 있는 모든 봉에서 다섯 값이 같다(출발 봉이 달라도 같을 수 있는 예). |
| V45 | 관찰, 코드 | 두 run이 모두 다른 검사에서 실패할 때의 요약 | `probes/b7_both_fail_probe.py`; `core_lib/eval/integrity.py` `check` 25~30행, `engine.py` `Engine.finalize` 875~876행, `Engine._summary` 3025~3027행 | 코드: 실패 목록은 여섯 필수 검사 가운데 참이 아닌 것의 목록이고, `integrity_status`는 그 목록이 빌 때만 `passed`, `integrity_passed`는 `integrity_status == "passed"`, `integrity_failed_json`은 그 목록이다. 관찰: 작업 트리의 E7 fixture(전체 registry, `all`, `ETHUSDT` 1시간봉 기준)와 시험용 catalog 하나로 옛 registry run(`no_prior_config_run`), `comparison_hash_override`로 비교를 틀리게 한 옛 registry run(`mismatched`, 실패 목록 `["deterministic", "evidence_complete"]`), 새 registry run(`no_prior_config_run`, 실패 목록 `["evidence_complete"]`)을 돌렸다. 세 run 모두 `diagnostic_only`다. 둘째와 셋째 run의 요약 payload는 `run_id`를 빼면 `evidence_hash`와 `integrity_failed_json` 두 키만 다르고, `integrity_passed`는 둘 다 `false`, `integrity_status`와 `RunResult.integrity_status`는 둘 다 `diagnostic_only`다. |
| V46 | 관찰, 코드 | E7 fixture가 해석하는 manual 정책 설정 | `probes/e7_settings_probe.py`; `run_config.py` `ManualMoneyManagementConfig` 42~50행, `RunConfig._resolve_money_management` 410~439행, `declarations.py` `declared_money_management` 41~45행, `engine.py` `_declared_money_management_evidence` 2161~2174행 | 코드: `RunConfig`는 빠진 manual 설정을 전략의 선언으로 채우지만, 그 선언은 `discover_strategies()`가 찾은 **배포된** 전략의 id로만 찾는다. 시험 fixture의 `strategy_id = "breakout-fixture"`는 배포된 id가 아니므로 제출한 `{"mode": "manual"}`에 `ManualMoneyManagementConfig`의 기본값(`reward_risk` 2.0, `atr_stop_multiple` 2.0)이 채워진다. 관찰: E7 fixture의 run에서 `BACKTEST_RUN_LOCAL.money_management_json`은 `resolved_config`에 `atr_stop_multiple` 2와 `reward_risk` 2를, `declared_by_strategy`에 `_DeclaringPinStrategy`의 1.5와 1.5를 적고, `submitted_money_management_json`은 `{"mode":"manual"}`이다. 첫 broker 요청은 가격 103.0, `stop_price` 87.0, 수량 6.25다. |
| V47 | 관찰, 코드 | 지원 수치 범위 밖의 다른 결과 | `probes/range_outcomes_probe.py`; `engine.py` `_mark_grid` 1704~1706행, `core_lib/types/money.py` 15~23행, `core_lib/execution/normalizer.py` `to_decimal` 13~21행, `evidence_schema.py` `scale_decimal` 970~980행 | 상태와 배치: 종가가 모두 `2**500`(`3.273390607896142e+150`)인 60봉에서 index 48은 밴드 NaN, index 49~59는 세 밴드가 모두 종가와 같고 추세와 돌파가 0이며, 두 경로가 모든 index에서 같고 60봉 뒤 `warmed_up`이 참이다. Decimal 기본 문맥의 정밀도는 28이고, `quantize_price(Decimal(str(x)))`는 `9.3e10`, `1e19`, `9.99e19`에서 성공하고 `1e20`, `1e30`에서 `decimal.InvalidOperation`이다. 실제 Engine(`explicit`, EMA(9)와 새 항목, E2 `ok`의 preload 55봉, 첫 평가 봉의 OHLC 네 값을 바꿈: open과 close는 그 값, high는 1.5배, low는 0.5배. 이 봉에는 아직 포지션이 없다): 첫 평가 봉 종가 `1e11`과 `1e19`는 `step_close`, `_mark_grid`, `record`, `scale_decimal`을 거쳐 `OverflowError: scaled Evidence value exceeds SQLite INTEGER range`, `1e20`과 `1e30`은 `step_close`, `_mark_grid`, `to_decimal`, `quantize_price`를 거쳐 `decimal.InvalidOperation`이다. 이 네 결과는 **포지션이 없는 봉**의 관찰이며, 종가가 `1e20`보다 작으면 `OverflowError`라는 규칙을 세우지 않는다. 포지션이 열린 봉에서는 `1e20`보다 작은 종가에서도 크기 변환 전에 `decimal.InvalidOperation`이 났고(종가 `1e19`와 수량 10의 `position_value` 등), high가 `1e20` 이상이면 `_mark_grid`보다 앞의 `step_open`에서 났다(V50). |
| V48 | 명령, 관찰, 코드 | `_mark_grid`와 `_update_indicators`의 순서를 잡는 시험 | `probes/plugin_mark_grid_first.py`, `probes/mark_grid_first.out`, `probes/mark_grid_first_tables.py`, `probes/mark_grid_first_all_rows.py`, `probes/mark_grid_first_all_rows.out`; `engine.py` `step_close` 683~723행, `_track_excursions`(`dict(self._indicator_values)`를 mae와 mfe 특징으로 복사) | 메모리에서 `Engine.step_close`를 `_mark_grid`가 `_update_indicators`보다 먼저인 사본으로 바꾸고 `services/backtest-service`의 시험을 돌리면 모은 393개 중 `test_hashed_evidence_content_is_pinned_to_its_schema_version`(`test_engine_and_harness.py` 3889행) 하나만 실패하고(`legacy`와 `managed`의 Evidence 해시가 고정값과 다름) 390개가 통과하며 2개는 skip이다(33개는 `addopts`가 deselect). 통과한 것에는 E1, E2 넷(`overflow` 포함), E3~E8이 있다. 그 시험의 `legacy` fixture를 두 순서로 돌려 해시 표를 비교하면 해시 대상 차이는 `TRADE_FEATURE_SNAPSHOT.features_json`뿐이고, 네 행 중 `mae`와 `mfe`만 다르며 `entry`와 `exit`은 같다(예: `ema:period=9@1h`가 101.48과 100.6). 해시에서 빠지는 차이는 실행 시각 열(`BACKTEST_RUN_LOCAL.created_at`, `INTEGRITY_CHECK.checked_at` 6행)과, 행 전체가 해시에서 빠지는 `INTEGRITY_CHECK`의 `deterministic` 행 `detail_json` 안의 `current_evidence_hash` 하나다(두 run의 해시가 다르므로. 그 행의 `passed`는 둘 다 1이다). 이 목록은 `mark_grid_first_all_rows.py`가 모든 Evidence 표의 모든 행과 `detail_json`의 키를 비교해 얻었다. 처음의 `mark_grid_first_tables.py`는 표마다 처음 다른 행만 출력해, `INTEGRITY_CHECK`에서는 `checked_at`만 다른 첫 행이 보이고 `deterministic` 행의 차이가 보이지 않았다. 원인(코드): 포지션이 열린 봉에서 `_mark_grid`가 부르는 `_track_excursions`가 그때의 지표 mapping을 복사하므로, 순서를 바꾸면 앞 봉의 mapping이 복사된다. |
| V49 | 관찰, 코드 | 저장되는 `backtest_summary` 행 | `probes/stored_summary_probe.py`, `probes/stored_summary.out`; `catalog_store.py` `_SUMMARY_FIELDS` 83~135행, `upsert_summary` 360~418행(381~393행 `backtest_summary` INSERT, 394~414행 `backtest_run` UPDATE), `_database_value` 247~252행, 카탈로그 SQL 254행 | 코드: `upsert_summary`는 요약 payload의 키 가운데 `_SUMMARY_FIELDS`에 있는 것만 골라 같은 이름의 `backtest_summary` 열에 `_database_value`로 바꿔 쓴다. integrity 세 키는 그 목록에 있고 `evidence_hash`와 `profile_status` 키는 없다. `computed_at`은 그 목록에 없어 처음 넣을 때 데이터베이스 기본값 `CURRENT_TIMESTAMP`가 들어간다. 같은 트랜잭션의 `backtest_run` UPDATE는 `status`(`EVALUATED`), `evidence_hash`, `finished_at`, `error_message`(NULL), `evidence_expires_at`(`decision_route`와 `envelope_status_declared`로 NULL인지 정함)을 쓴다. 관찰: V40의 72시간 fixture와 V45의 E7 fixture를 각 probe와 같은 순서(옛 registry run, 비교를 틀리게 한 옛 registry run, 새 registry run)로 시험용 catalog 하나에서 돌리고, 둘째와 셋째 run의 요약 payload를 실제 `BacktestCatalogStore.upsert_summary`에 넘겼다. 연결은 SQL 문과 매개변수만 기록하며 데이터베이스에 연결하지 않는다. 두 fixture 모두 두 run이 `backtest_summary`에 같은 48개 열을 쓴다. 72시간 fixture에서 다른 열은 `run_id`, `integrity_failed_json`(`["deterministic"]`과 `[]`), `integrity_passed`(`False`와 `True`), `integrity_status`(`diagnostic_only`와 `passed`)이고, E7 fixture에서는 `run_id`와 `integrity_failed_json`(`["deterministic","evidence_complete"]`과 `["evidence_complete"]`)뿐이다. `backtest_run` UPDATE의 매개변수는 두 fixture 모두 `evidence_hash`와 `run_id`만 다르고 `decision_route`는 같다. |
| V50 | 관찰, 코드 | 거래가 열린 봉의 큰 평가 봉 종가 | `probes/open_position_mark_probe.py`, `probes/open_position_mark.out`, `probes/open_position_mark_scan_probe.py`, `probes/open_position_mark_scan.out`; `engine.py` `_mark_grid` 1704~1749행(1706행 mark, 1708행 `update_price`, 1709행 `_track_excursions`, 1710~1714행 포지션 가치와 equity, 1722~1725행 POSITION 행의 보류나 기록, 1727행 PORTFOLIO_PNL 기록), `_track_excursions` 2413~2441행(2415~2416행 진입 봉에서 돌아감, 2423행 최대 순행), `step_open` 625~681행(643행 체결, 663행 `walk_triggers`), `_complete_trade` 1556행~(1608행 `TRADE`, 1646~1649행 보류한 POSITION과 funding 행), `_apply_fill` 1476행, `finalize` 764~794행(END_OF_DATA 청산), `_position_record` 1785행~; `core_lib/execution/accounting.py` `position_value` 9~15행, `core_lib/types/position.py` `update_price` 65~80행, `core_lib/execution/matcher.py` `_trigger_reference` 63~65행, `resolve_triggers` 434행~(453~454행) | 코드: 0.4절의 평가 봉 문단과 S3d 문단. 관찰: 실제 Engine(`explicit`, EMA(9)와 새 항목, E2 `ok`의 preload 55봉, `_candles()[9:]`의 평가 봉 넷)과 익절만 뺀 `_Strategy`(`_BASE` 봉 종가에 진입 신호, `_BASE + 2h` 봉에 청산 신호, 체결은 다음 봉의 `step_open`)로, 포지션이 열린 `_BASE + 1h` 봉의 close를 `1e11`, high를 `1.5e11`로 바꿨다(open과 low는 그대로라 체결과 손절은 바뀌지 않는다). 수량 0.01(`risk_per_trade` 0.00001)에서는 그 봉과 다음 봉의 `_mark_grid`가 끝까지 돌고 POSITION 행이 보류되며(보류 1행, 2행), `_BASE + 3h` 봉의 `step_open`에서 청산 체결이 `_apply_fill`, `_complete_trade`(1647행), `record`, `_normalize_value`, `scale_decimal`을 거쳐 `OverflowError: scaled Evidence value exceeds SQLite INTEGER range`로 끝난다. 넘친 것은 보류한 POSITION 행의 `current_price`와 `mark_price`다. 같은 수량에서 전략이 청산하지 않으면 평가 봉 넷의 `_mark_grid`가 모두 끝까지 돌고 `finalize`의 END_OF_DATA 청산(794행)에서 같은 경로, 같은 열의 같은 예외다. fixture 기본 `risk_per_trade` 0.01에서는 그 봉의 `_mark_grid`가 PORTFOLIO_PNL 기록(1727행)에서 같은 예외로 끝나고, 넘친 열은 `position_value`, `total_equity`, `unrealized_pnl`, `peak_equity`다. 둘째 관찰(`open_position_mark_scan_probe.py`, 11.10절): 같은 fixture에서 포지션은 선물이고 수량은 기본 `risk_per_trade` 0.01에서 10, 0.00001에서 0.01이다. 바꾼 봉은 진입이 체결되는 `_BASE + 1h` 봉과 포지션이 이미 열려 있고 체결이 없는 `_BASE + 2h` 봉이고, high는 종가의 1.5배이거나 종가와 같다. 결과(예외와 frame): (1) high가 `1e20` 이상(종가 `9.99e19`와 high `1.4985e20`, 종가 `1e20`과 high `1e20`이나 `1.5e20`, `_BASE + 2h` 봉의 종가 `1e30`)이면 두 수량, 두 봉 모두 `_mark_grid`에 들어가기 전에 `decimal.InvalidOperation`이다. `_BASE + 1h` 봉은 `step_open` 643행, broker `submit`, `match`, `_trigger_reference` 65행(high), `to_decimal`, `quantize_price`이고, `_BASE + 2h` 봉은 `step_open` 663행, `walk_triggers`, `resolve_triggers` 454행(high), `to_decimal`, `quantize_price`다. (2) 수량 10: 종가 `1e11`(두 봉), `1e15`, `1e18`(`_BASE + 1h` 봉)은 1727행의 `OverflowError`다. 종가 `1e19`와 high `1e19`는 두 봉 모두 `_mark_grid` 1710행, `position_value` 14행, `quantize_amount`의 `decimal.InvalidOperation`이다(크기 변환 전). 종가 `1e19`와 high `1.5e19`는 `_BASE + 1h` 봉에서 같은 자리(그 봉에서는 `_track_excursions`가 바로 돌아간다), `_BASE + 2h` 봉에서 그보다 앞의 1709행, `_track_excursions` 2423행, `quantize_amount`의 `decimal.InvalidOperation`이다. 종가와 high `9.99e19`는 두 봉 모두 1708행, `update_price` 76행, `quantize_amount`의 `decimal.InvalidOperation`이다. (3) 수량 0.01: 종가 `1e11`은 두 봉 모두 `_mark_grid`가 끝까지 돌고(보류 행이 쌓인다) 다음 청산 체결의 `step_open` 648행, `_apply_fill`, `_complete_trade` 1647행에서 `OverflowError`다. 종가 `1e15`, `1e18`(`_BASE + 1h` 봉), `1e19`(두 봉, high 두 가지), 종가와 high `9.99e19`(두 봉)는 1727행의 `OverflowError`다. probe는 run마다 scratch에 Evidence 디렉터리를 만들고 지웠으며 데이터베이스에 연결하지 않았다. |

## 3. 결정

| # | 결정 | 이유 | 버린 선택지 |
|---|---|---|---|
| D1 | **새 지표로 등록한다.** 기존 `Bollinger Bands` 항목, 그 함수 `bollinger_bands`, 상태 `BollingerBandsState`는 한 글자도 바꾸지 않는다. | 기존 항목의 값과 version이 바뀌지 않아야 한다(H1). 기존 항목에 출력을 더하면 그 항목의 값 형태가 바뀌고 version도 올려야 한다. | 기존 항목에 `trend`, `breakout` 출력 추가. 기존 항목에 (50, 1.0) 조합 추가(같은 이름이 다른 출력 집합을 갖게 됨). |
| D2 | registry 이름은 **`Bollinger Breakout`**, 매개변수는 `{"period": 50, "multiplier": 1.0}` 하나, identifier는 `Bollinger Breakout(multiplier=1.0,period=50)`, series 키는 `bollinger_breakout:multiplier=1,period=50@<시간대>`다. 표준 절 제목은 "볼린저 밴드 돌파"이고 issue의 이름 "볼린저 밴드 돌파(50, 1σ)"는 이 이름과 매개변수 조합을 가리킨다. | 기존 이름이 모두 영어 고유명이다. identifier는 `IndicatorSpec.identifier`(registry.py 86~92행)가 키 이름순으로 만든다. series 키는 V18의 관찰값이다. "오렌지"를 쓰지 않는다. 기간과 배수는 이름이 아니라 매개변수가 표현한다(`series.registration_unit`). | `Bollinger Bands Breakout`(기존 이름과 접두가 같아 헷갈림). 한국어 이름. 이름에 50이나 1σ를 넣기. |
| D3 | 범주는 **`volatility`**, 표준 절은 **§3.13**이다. | 밴드가 §3.10의 Bollinger 밴드 그대로이고 §3이 그 범주다. 범주 volatility에는 미래 봉 시험과 평탄 구간 유한성 시험이 자동으로 걸린다. | `systems`와 §9.8. |
| D4 | 출력은 `dict[str, float]` 하나이고 키 순서는 `middle`, `upper`, `lower`, `trend`, `breakout`이다. `trend`와 `breakout`은 `+1.0`, `−1.0`, `0.0` 셋 중 하나다. 2배 밴드, `%B`, `BandWidth`는 내지 않는다. | `series.value_shapes`의 둘째 형태(`capabilities.py` 257~265행). 부호를 float로 담는 선례는 `SuperTrend`의 `direction`과 `Elder Impulse System`이다. issue #65의 정의 표가 다섯 출력을 정한다. | 추세와 돌파를 다른 series로 나누기. |
| D5 | `trend`: index 0은 0.0. index `t ≥ 1`에서 `middle[t]`나 `middle[t−1]`이 NaN이면 앞 값을 유지하고, 둘 다 있으면 `middle[t] > middle[t−1]`이면 +1.0, `<`이면 −1.0, 같으면 앞 값을 유지한다. 아직 정해지지 않은 동안은 0.0이다. | V5의 연구 코드 그대로다. | NaN일 때 0으로 되돌리기. 같은 값을 0으로 두기. |
| D6 | `breakout`: index 0은 0.0. index `t ≥ 1`에서 `close[t−1] <= upper[t−1]`이고 `close[t] > upper[t]`이면 +1.0, 아니고 `close[t−1] >= lower[t−1]`이고 `close[t] < lower[t]`이면 −1.0, 그 밖에는 0.0이다. 비교식은 연구 코드의 식 그대로이며 Python의 `and`처럼 앞 조건이 거짓이면 뒤 조건을 보지 않는다(F2). NaN이 섞인 비교는 거짓이다. 판정은 **계산된** 밴드 값으로 하며 반올림 잔차가 만드는 추세와 돌파를 걸러 내지 않는다. 수학적으로는 종가가 모두 같은 창에서 σ = 0이고 `upper = lower = middle = 종가`라 돌파가 아니지만, 계산값은 두 경우에 그렇지 않다. 창 앞의 이력이 남긴 잔차(V24, T12)와, **시작부터 평탄한 계열에서도** 이동합의 반올림이 남기는 잔차다. 종가가 처음부터 모두 5.119인 계열에서 index 49의 세 값은 5.119, index 50의 세 값은 5.118999999999999라 middle이 한 ulp 내려가 추세 −1, 그리고 `5.119 <= 5.119`이고 `5.119 > 5.118999999999999`라 돌파 +1이다. 그 뒤 같은 종가가 이어지는 동안 돌파는 0, 추세는 −1이다(T15, R1 `constant`, 표 K). 연구 코드도 같은 산술로 같은 값을 낸다. | V6 그대로다. 앞 봉은 등호 포함, 판단 봉은 엄격 비교다. 계산값에서도 편차가 0 이상이고 반올림이 단조이므로 `upper >= lower`이고 두 조건이 함께 참일 수 없다. 첫 판은 "밴드 폭이 0인 창에서 `upper = lower = middle`"이라고 계산값에 대해 단정했고(11.1절 지적 1), 둘째 판은 정확한 붕괴가 시작부터 평탄한 계열에서는 보장된다고 적었는데 그것도 틀렸다(11.5절 6-1). | 판단 봉에도 등호 포함. 평탄 창을 따로 감지해 폭을 0으로 만들기(연구 코드와 달라지고 parity가 깨짐). |
| D7 | warm-up: `min_history = period + 1 = 51`. 밴드는 index 0~48이 NaN이고 `trend`와 `breakout`은 index 0~49가 0.0이다. 판단에 필요한 값이 모두 있는 첫 봉이 index 50이다. 상태의 `warmed_up`은 `not isnan(_prior_middle) and not isnan(_value["middle"])`이다. NaN만 보고 유한성은 보지 않는다(F4). 유한성은 소비자(Engine, signal-service)가 본다. | V10. 같은 모양의 선례가 `Elder Impulse System`(`elder_impulse_min_history`, systems.py 802~810행)이다. `test_warmed_up_state_agrees_with_declared_min_history`와 `test_min_history_and_seed_warmup`이 50봉에서 거짓, 51봉에서 참을 요구한다. `IndicatorState` Protocol의 `warmed_up`은 "valid value를 낼 만큼 봉을 받았는가"이고 기존 상태들도 NaN으로 판단한다. | `min_history = 50`. warm-up 동안 `trend`, `breakout`을 NaN으로 두기(issue 정의 표와 연구 코드는 0). `warmed_up`에 유한성 검사 더하기(기존 상태들과 뜻이 달라짐). |
| D8 | 비정상 종가: NaN 종가는 그 봉부터 50봉 동안 밴드를 NaN으로 만들고, `trend`는 앞 값을 유지하며, `breakout`은 그 50봉과 다음 한 봉에서 0.0이다. 무한대 종가는 정의역 밖이며 새 상태는 기존 `bollinger_bands`와 연구 코드와 같은 산술을 그대로 따른다(V27). 새 상태에 입력 검사를 더하지 않는다. `undefined_outputs`는 비워 둔다. | backtest Engine에서는 비유한 OHLCV가 지표에 닿기 전에 거부된다(V25). signal-service에서는 닿을 수 있다(V26). **시작**에서는 기존 `did not warm up`과 `non-finite` 검사가 `start`를 예외로 끝낸다. **갱신**(`poll`)에서는 `_process`가 봉을 붙이고 상태를 갱신한 뒤 `non-finite`를 내고 `_last_close`를 옮기지 않으므로, runner는 오류를 기록하고 다음 주기에 같은 봉을 다시 처리하며 매번 같은 예외를 낸다. 다음 봉이 오면 `poll`이 `SignalStateRecoveryRequired`를 내고 runner가 `rewarm`한다. 그 NaN 봉이 시드의 마지막 51봉 안에 있으면 이 `rewarm`은 `did not warm up`으로 실패하고, 실패한 `rewarm`은 `_last_close`를 None으로 남긴다. 그 뒤 runner의 `poll`은 NaN 봉이 시드 창을 벗어난 뒤에도 `RuntimeError("signal generation session has no processed candle")`를 내고, runner는 그것을 일반 오류로 기록할 뿐 다시 `rewarm`하지 않는다. NaN 봉이 시드 창을 벗어난 뒤 `rewarm`을 명시적으로 부르면 성공한다. 이 사이에 신호는 저장되거나 발행되지 않는다(V35, V42, G1 `retry_after_nan`). 피드가 NaN 봉을 제자리에서 고친 뒤 같은 경계를 거듭 `poll`하면 고친 봉이 상태에 거듭 들어가 50번째 재시도에서 틀린 값으로 성공한다(V35). 이것은 검사 전에 상태를 바꾸는 서비스의 일반 순서 때문이며, 고치려면 실패한 갱신을 버리거나 세션을 멈추는 **서비스 변경**이 필요하다. 실패한 `rewarm` 뒤 runner가 스스로 회복하지 못하는 것도 같은 서비스 변경의 몫이다(EMA(9)만 선언한 전략에서도 같다, V42). 이 issue의 범위 밖이므로 별도 설계와 issue로 넘기고(N11), 이 설계는 그 동작을 시험으로 고정하지 않는다. 상태에 검사를 더하면 연구 코드, 배치 경로와 다른 값을 내게 되어 parity가 깨진다. 표준이 밴드를 미정의로 남기는 퇴화 창은 없다. | 밴드에 `undefined_outputs` 선언. 상태에서 비유한 종가를 `ValueError`로 거부(배치 경로와 달라짐). |
| D9 | 배치 함수 `bollinger_breakout`은 `bollinger_bands(candles, period, multiplier)`를 불러 모든 index의 밴드를 얻고, index 0에는 판정 없이 0.0 둘을 두며 index −1을 읽지 않는다. index 1부터 두 판정 함수를 부른다. | 연구 코드와 같은 함수 호출이므로 같은 입력을 같은 첫 봉부터 계산하면 밴드가 같은 값이다(float `==`, V4, V8, D22). §3.10 구현을 다시 쓰지 않는다. index 0 분기가 index −1을 읽지 않는다는 것의 추세 쪽은 T8b가 보이고, 돌파 쪽은 어떤 입력에서도 결과에 드러나지 않으므로 코드 읽기로 본다(I2). | `sma`와 `stdev`로 밴드를 다시 계산. index 0을 따로 두지 않고 `[t − 1]`을 읽기(기간 1에서 추세가 틀림, M20). |
| D10 | 상태 `BollingerBreakoutState`는 `SmaState`와 `StdevState`를 직접 갖고 밴드를 `bollinger_bands`와 같은 식으로 만든다. `BollingerBandsState`는 쓰지 않는다. | `BollingerBandsState`는 NaN이 든 창에서 앞 값을 돌려주므로(V2) 감싸면 NaN 종가에서 배치 경로와 연구 코드와 달라진다(M11). 두 primitive는 배치 함수와 같은 순서로 계산한다(V8). | `BollingerBandsState` 감싸기. `BollingerBandsState` 고치기(N3). |
| D11 | 두 판정은 모듈 함수 `_bollinger_trend`와 `_bollinger_breakout_direction` 하나씩에만 있고 배치와 상태가 같은 함수를 부른다. 부호 값은 상수 `BOLLINGER_BREAKOUT_UPWARD = 1.0`, `BOLLINGER_BREAKOUT_DOWNWARD = -1.0`, `BOLLINGER_BREAKOUT_NEITHER = 0.0`이다. | 판정이 두 경로에 따로 적히면 한쪽만 고쳐질 수 있다. 같은 방식의 선례가 `systems._impulse`다. | 판정을 두 경로에 각각 적기. |
| D12 | registry 항목: `version="1.0.0"`, `min_history=51`, `category="volatility"`, `required_inputs=()`, `undefined_outputs=()`, `needs_reference_series=False`, `pinned_impl`은 5.1절의 문자열. `SPECS` tuple의 **맨 끝**에 더한다. | V14의 version 규칙. 맨 끝에 더하면 diff가 추가 줄만 된다(Q9). `SPECS` 안의 자리는 `all`의 순서에 영향이 없다. `all`은 identifier 순서로 정렬한다(B1). | 다른 자리에 끼우기. |
| D13 | 구현 코드는 `volatility.py`의 **맨 끝**(`AccelerationBandsState` 뒤)에 더한다. | D12와 같은 이유. | `BollingerBandsState` 바로 뒤. |
| D14 | 외부 대조: `middle`, `upper`, `lower`는 Python 3.12 표준 라이브러리 `statistics.fmean`과 `statistics.pstdev`로 `reference_candles()`의 50종가 창마다 계산한 값을 index 100, 200, 299에서 `REFERENCE`에 고정한다(5.3절). `trend`와 `breakout`은 `UNCOMPARED`에 둔다. 이유 문장은 "판정 규칙은 §3.13이 정의하며, 대조된 밴드에 같은 규칙을 다시 적용하면 규칙을 자기와 견주는 것"이라고 쓰고 **라이브러리에 이 판정이 없다는 주장은 쓰지 않는다.** | TA-Lib 0.7.1, Tulip Indicators 0.4.0, ta 0.11.0은 이 환경에 설치되어 있지 않다(`ModuleNotFoundError`). 그러니 이 단계는 세 라이브러리에 같은 판정이 있는지 확인하지 못했고, 확인하지 못한 주장은 시험할 수 없다(11절 Non-blocking 3). 표준 라이브러리 계산은 이 저장소의 이동합과 Welford 코드와 독립인 정의 그대로의 계산이고, `test_large_price_tiny_variation_stdev_and_bollinger_are_stable`이 이미 `statistics.pstdev`를 기준값으로 쓴다. 시제품과의 상대 차이는 최대 `1.0e-15`(`probe.out`)다. | 다섯 출력 모두 `UNCOMPARED`. 첫 판의 "세 라이브러리 어디에도 없다" 문장. |
| D15 | 연구 코드 대조 시험은 **`scripts/research/tests/test_bollinger_breakout_parity.py`**에 둔다. 합성 자료만 쓰고 데이터베이스에 연결하지 않는다. | `services/`의 시험은 `scripts/research`를 import하지 않아야 한다(OBJECTIVE). 파일 이름에 "orange"를 쓰지 않는다. | `services/core-lib/tests`에 두기. 연구 결과 파일(tsv) 읽기. |
| D16 | core-lib 손계산과 상태 시험은 새 파일 **`services/core-lib/tests/test_indicator_bollinger_breakout.py`**에 둔다(6.2절 T1~T15, T18, T19와 계획 시험 T11d). | 기존 범주별 시험 파일 관행. | `test_indicator_parity.py`에 더하기. |
| D17 | 표준 문서: §3.13을 새로 쓰고(5.2절), 3행의 수록 기준 예외 문장, §10 의존성 맵, §11 집계, §13에 28번을 고친다(J1~J8). 새 절에는 별점을 매기지 않는다. | 수록 기준에 맞지 않는 항목을 넣으므로 APO처럼 예외로 못박아야 한다. §11은 "본 명세서 수록 지표 수"이므로 수록하면 센다. | §11에서 세지 않기. |
| D18 | §11이 96이 되므로 `test_indicator_registry.py` 167행의 `95`를 `96`으로, 160~166행 주석의 "95"를 "96"으로 바꾸고, `indicator_reference/volatility.py`의 `STANDARD_SYSTEMS`를 14에서 15로 올린다. `test_indicator_statistics.py` 46행과 `test_talib_pattern_registry.py` 116행의 `93`은 `94`로 바꾼다. | 셋 다 항목 수를 숫자로 고정한 시험이고(V13), 값을 고정한 시험이 아니다. Codex도 이 셋 말고 깨지는 기존 시험을 찾지 못했다(검토 보고 끝 단락). | 숫자 고정 시험을 지우거나 registry에서 읽기. |
| D19 | **core-lib 판 번호(`services/core-lib/pyproject.toml`의 `version = "0.2.0"`)를 올리지 않는다.** | `core_lib_version`은 `config_hash` 입력이라(V30) 올리면 새 항목을 쓰지 않는 run까지 모든 run의 `config_hash`가 바뀌어 H5가 깨진다. 앞선 registry 추가(BETA, CORREL)도 올리지 않았다. 또 backtest-service와 signal-service의 `pyproject.toml`(각 11행)이 `core-lib==0.2.0`을 고정하고, `services/core-lib/tests/test_no_reduplication.py` 247행과 251행(wallet-service는 255행)이 그 고정을 단언한다. 판 번호를 올리면 이 고정과 시험도 함께 바꿔야 하므로 이 changeset의 범위를 넘는다. 이 시험은 판 번호 자체가 아니라 하류의 고정 문자열을 보므로, `services/core-lib/pyproject.toml`만 바꾼 경우는 Q10이 diff로 잡는다. | 판 번호 올리기. |
| D20 | 보존 증명 E1은 실제 Engine을 두 번 돌려 비교한다. `all` 부분은 작은 registry `R0 = {EMA(period=9), EMA(period=55)}`와 `R1 = R0 + 등록된 새 항목`을 쓰고, `auto` 부분은 `DEFAULT_REGISTRY`와 거기서 새 항목만 뺀 registry를 쓴다. registry 교체는 기존 `_run_paired_fixture`처럼 `engine_module.DEFAULT_REGISTRY`와 `evidence_sink_module.DEFAULT_REGISTRY`를 `monkeypatch`한다. | 기본 registry 전체로 `all`을 돌리면 BETA와 CORREL 때문에 `reference_symbol`과 짝 계열 자료가 필요하고 시험이 무거워진다. `EMA(period=9)`만 두면 새 항목의 51이 warm-up 최댓값이 되어 `warmup_candles`, `warmup_start`, `SOURCE_DATA_SNAPSHOT` 구간까지 바뀐다(`_warmups_by_stream`). 기본 registry에서는 `EMA(period=200)`이 warm-up을 정하므로 그 변화는 생기지 않는다. `EMA(period=55)`는 새 항목의 51보다 긴 warm-up을 주는 **EMA 중** 가장 작은 기존 항목이다. 기존 항목 전체에서 51 이상인 가장 작은 이력은 `SMI`의 51(`specs/momentum.py` 115행~)이고, 51보다 큰 것 중 가장 작은 이력은 `KST`의 53(263~268행)이다. EMA를 고른 것은 시험 fixture의 `_Strategy`가 이미 `EMA(period=9)`를 선언하고 EMA가 단일 출력이라 비교가 단순하기 때문이며, 55가 51보다 크다는 것만 필요하다. | `EMA(period=9)` 하나와 새 항목(warm-up 변화가 섞여 기본 registry의 영향을 과장함). 기본 registry 전체 `all`(짝 계열 준비가 필요함). |
| D21 | 서비스 시험: backtest-service의 E1, E2, signal-service의 G1(아홉 경우), trading-plugins의 K1을 더했다. 11.6절이 계획한 필수 시험 E3~E6, G1 `retry_after_nan`, G1 `unchanged`의 발행 비교는 작업 트리에 구현되었다. 11.7절은 E2 `overflow`, E7, E8을 필수로 계획하고 G1 `retry_after_nan`을 고치도록 계획했으며, 넷 모두 작업 트리에 구현되었다(6.4절, 11.8절). G1 `first_decision_nan`과 `other_ok`는 선택으로 남는다. 모두 각 서비스의 기존 시험 파일 끝에 더하고, 어느 것도 `scripts/research`를 import하지 않는다. | E1은 money-path가 요구하는 보존 증명이다. E7은 전체 registry와 자금관리 정책이 있는 주문 경로의 보존을, E2 `overflow`는 범위 밖의 비유한 계산 결과의 거부를, E8은 거래 없는 run의 기록을 보인다(11.7절). E2와 G1은 새 항목이 두 서비스의 선택, 시작, 갱신, 거부 경로를 실제로 지나는지 보인다(11절 지적 3). K1은 facts의 없는 이름 경로가 시험되지 않던 것을 막는다(지적 7). backtest-service는 `--import-mode=importlib`라 시험 모듈끼리 import할 수 없으므로 E1과 E2는 도우미가 있는 `test_engine_and_harness.py`에 둔다(conftest.py 9~10행 주석). | 새 시험 파일(도우미를 쓸 수 없음). 서비스 경로를 상태 수준 시험으로만 보이기(서비스 연결을 증명하지 못함). |
| D22 | 같은 값(float `==`, NaN끼리 같음)은 **같은 순서의 같은 입력을 같은 첫 봉부터** 계산할 때만, 지원 수치 범위(0.4절) 안에서 약속한다. 출발 봉이 다른 두 계산 사이에는 **오차 한계를 약속하지 않는다**. 상수 100.0 계열처럼 정확히 같을 수도 있고, 종가 `1e8` 뒤 `1e-8` 52개처럼 마지막 봉 upper가 `0.2828`과 `1.0e-8`로 크게 다를 수도 있다(V38). 추세는 같은 값 규칙 때문에 출발 뒤 중심선이 움직이기 전까지 다를 수 있다(V9, V24, T12). | 이동합과 Welford 모멘트가 출발 봉부터 잔차를 나르고, 그 잔차는 앞 이력의 크기에 비례할 수 있다. R1은 연구 코드와 core-lib 모두 0번 봉부터 계산하므로 정확한 같음을 요구한다. Engine의 preload 시작과 연구 코드의 캐시 시작은 다르므로 그 둘의 거래 단위 대조는 #69의 몫이다(N6). | 모든 출발점에서 정확한 같음을 약속. 반올림 오차 안의 근사 같음을 약속(V38의 반례). |
| D23 | 직접 API(`bollinger_breakout`, `BollingerBreakoutState`)의 multiplier는 **유한한 양수가 전제 조건**이다. 구현의 가드는 `multiplier <= 0.0`만 거부하므로(배치는 `bollinger_bands` 108행, 상태는 1182행) NaN과 +∞는 지나가 NaN이나 무한대 밴드를 낸다(V38). registry 항목은 1.0만 넘긴다. 가드를 넓히지 않는다. | 기존 `bollinger_bands`와 `BollingerBandsState`가 같은 가드를 쓰고, 배치 경로의 가드는 기존 함수 안에 있어 바꾸면 H1을 어긴다. 상태만 넓히면 두 경로가 갈라진다. | 상태와 배치 모두 `math.isfinite`로 거부(기존 함수 변경). |

## 4. 다이어그램

범례: `<<existing>>` 그대로, `<<changed>>` 이 변경이 바꿈, `<<new>>` 이 변경이 더함, `<<research>>` 바꾸지 않는 `scripts/research` 코드.
시험 다이어그램과 시험 표에서는 둘을 더 쓴다. `working tree`는 HEAD `27e633e` 뒤 작업 트리에 구현되었고 아직 커밋되지 않은 시험이나 도우미,
`planned`는 구현 단계가 더할 시험이나 도우미다(`planned required`, `planned optional`). 11.8절의 판에서는 필수 계획이 모두 작업 트리에
구현되어 `planned required`인 것이 없고 `planned optional`만 남는다.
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
        +resolve_specs(mode: str, declared: Collection[Mapping[str, object]], explicit: Collection[Mapping[str, object]]) list[IndicatorSpec]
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
        +resolve_series_specs(mode: str, declared: Collection[Mapping[str, object]], explicit: Collection[Mapping[str, object]], indicators: IndicatorRegistry, patterns: PatternRegistry, *, execution_timeframe: str) list[ResolvedSeriesSpec]
    }
    class ResolvedSeriesSpec {
        <<existing core_lib/series_resolution.py>>
        +spec: SeriesSpec  IndicatorSpec or PatternSpec
        +timeframe: str
        +make_state() SeriesState  delegates to the spec factory
        +make_paired_state() PairedSeriesState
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
        +step_open(candle: Candle) None
        +step_close(candle: Candle) None
        -_update_indicators(candle: Candle) None
        -_mark_grid(candle: Candle) None
        -_managed_signal(candle: Candle, decision: DecisionIntent) TradingSignal
        -_money_management_volatility(candle: Candle, policy: MoneyManagementBase) tuple[float, str, datetime]
        -_handle_money_management_error(candle: Candle, decision: DecisionIntent, error: MoneyManagementError) None
        -_settle_at_boundary(boundary: datetime) None
        +finalize() RunResult
        -_assert_finite_indicator(value: object, identifier: str, undefined_outputs: tuple[str, ...] = empty tuple) None  static
    }
    class BacktestEvidenceSink {
        <<existing backtest_service/adapters/evidence_sink.py>>
        +set_determinism_reference(*, catalog_config_matches: bool, catalog_source_matches: bool, same_config_run_exists: bool, same_schema_run_exists: bool, source_data_hash: str, evidence_schema_version: str, comparison_run_id: str or None, comparison_hash: str or None) None
        +finalize(run_id: str) str
        +normalized_bytes() bytes
    }
    class BacktestCatalogStore {
        <<existing backtest_service/adapters/catalog_store.py, implements core_lib.ports.catalog_store.CatalogStore and the engine protocol _DeterminismCatalog>>
        +determinism_reference(run_id: str, config_hash: str, source_data_hash: str, evidence_schema_version: str) DeterminismReference
        +upsert_summary(summary: object) None
    }
    class DeterminismReference {
        <<existing frozen dataclass catalog_store.py 177-185>>
        +catalog_config_matches: bool
        +catalog_source_matches: bool
        +same_config_run_exists: bool
        +same_schema_run_exists: bool
        +comparison_run_id: str or None
        +comparison_hash: str or None
    }
    class SignalGenerationService {
        <<existing signal_service/application/service.py>>
        +start(config: SignalGenerationConfig, decision_time: datetime, *, current_position: Position or None = None) SignalCycleResult
        +rewarm(decision_time: datetime, *, current_position: Position or None = None) SignalCycleResult
        +poll(decision_time: datetime, *, current_position: Position or None = None) SignalCycleResult
        -_process(candle: Candle, boundary: datetime, current_position: Position or None) PersistedSignal or None
        -_advance_non_execution_series(boundary: datetime) None
        -_materialize_decision(decision: DecisionIntent, candle: Candle, indicators: Mapping[str, object]) TradingSignal
        -_assert_finite_indicator(value: object, identifier: str) None  static
    }
    class SignalPollingRunner {
        <<existing signal_service/application/runner.py>>
        +run() None  rewarms only on SignalStateRecoveryRequired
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
    series_resolution ..> ResolvedSeriesSpec : returns
    ResolvedSeriesSpec ..> IndicatorSpec : make_state() calls the factory
    Engine ..> ResolvedSeriesSpec : make_state() or make_paired_state()
    SignalGenerationService ..> series_resolution : always auto
    SignalGenerationService ..> ResolvedSeriesSpec : make_state()
    SignalPollingRunner ..> SignalGenerationService : poll each cycle, rewarm on recovery required
    Engine ..> BacktestCatalogStore : determinism_reference, upsert_summary
    BacktestCatalogStore ..> DeterminismReference : returns
    Engine ..> BacktestEvidenceSink : set_determinism_reference, finalize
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
        +T13 test_a_misfiled_registration_is_refused_with_its_identifier(monkeypatch)
        +T14 test_an_infinite_close_is_warm_but_not_finite_and_poisons_the_window()
        +T15 test_a_constant_series_can_still_turn_and_break_out_on_rounding_residue()
        +T18 test_the_state_applies_the_multiplier_exactly_as_the_batch_does(multiplier)
        +T19 test_the_state_defaults_match_the_batch_function_defaults()
        +T11d test_the_registered_batch_checks_finality_for_a_supplied_or_fallback_decision_time()  working tree
        +T6d test_an_empty_reseed_then_update_matches_a_fresh_first_update()  planned optional
        +T16 test_seed_resets_every_private_field()  planned optional
        +T17 test_the_batch_never_reads_a_negative_index()  planned optional
    }
    class test_bollinger_breakout_parity {
        <<new module scripts/research/tests/test_bollinger_breakout_parity.py>>
        +R1 test_the_registered_combination_reproduces_the_research_code(name)  seven inputs
        +R2 test_the_parity_inputs_contain_breakouts_ties_and_a_nan_window()
    }
    class test_engine_and_harness {
        <<changed module services/backtest-service/tests/test_engine_and_harness.py>>
        +E1 test_registering_an_indicator_changes_only_all_mode_series_records(tmp_path, monkeypatch)
        +E2 test_explicit_bollinger_breakout_runs_and_bad_input_is_refused(tmp_path, case)  ok, nan, short at 27e633e, case overflow in the working tree
        +E3 test_all_mode_determinism_history_in_one_catalog(tmp_path, monkeypatch)  working tree
        +E4 test_all_mode_strategy_input_and_broker_requests_match_with_costs(tmp_path, monkeypatch)  working tree
        +E5 test_explicit_selection_without_the_new_entry_is_unchanged(tmp_path, monkeypatch)  working tree
        +E6 test_auto_declaration_resolves_and_records_the_new_entry(tmp_path)  working tree
        +E7 test_all_mode_full_registry_with_reference_symbol_keeps_fills_and_costs(tmp_path, monkeypatch)  working tree
        +E8 test_a_run_without_a_trade_records_the_new_entry_without_trade_features(tmp_path)  working tree
    }
    class test_signal_generation {
        <<changed module services/signal-service/tests/test_signal_generation.py>>
        +G1 test_live_bollinger_breakout_start_and_poll_paths(case)  nine cases at 27e633e, retry_after_nan with its section 11.7 change and the unchanged publication check in the working tree, first_decision_nan and other_ok planned optional
    }
    class _Strategy {
        <<existing test helper>>
    }
    class _BreakoutRecordingStrategy {
        <<working tree test helper>>
        +observed_indicators: ClassVar[list[dict[str, object]]]
        +analyze(market_data: dict[str, object], current_position: Position or None) TradingSignal or None
    }
    class _BreakoutDeclaringStrategy {
        <<working tree test helper>>
        +get_metadata() StrategyMetadata  declares EMA(9) and the entry
    }
    class _SilentBreakoutStrategy {
        <<working tree test helper, E8>>
        +analyze(market_data: dict[str, object], current_position: Position or None) None  records the mapping, never trades
    }
    class _RequestRecordingBroker {
        <<working tree test helper>>
        +requests: list[OrderRequest]
        +submit(request: OrderRequest) Fill
    }
    class _DeclaringPinStrategy {
        <<existing test helper, DecisionIntent contract, declares manual atr_stop_multiple 1.5 and reward_risk 1.5, which RunConfig applies only to a deployed strategy id, so E7 under breakout-fixture resolves 2.0 and 2.0>>
    }
    class _FullRegistryManagedStrategy {
        <<working tree test helper, E7>>
        +analyze(market_data: dict[str, object], current_position: Position or None) DecisionIntent or None  ENTER_LONG at _BASE, EXIT at _BASE + 8h
    }
    class _Feed {
        <<existing test helper, funding raises LookupError so the fallback rate applies>>
    }
    class _ReferenceFeed {
        <<working tree test helper, E7>>
        +candles(symbol: str, tf: str, up_to: datetime) list[Candle]  ETHUSDT 1h as well
        +source_candles(symbol: str, range_start: datetime, range_end: datetime) tuple[Candle, ...]  ETHUSDT minutes as well
    }
    class _EmittingBreakoutProbeStrategy {
        <<working tree test helper in test_signal_generation.py>>
        +get_metadata() StrategyMetadata  declares EMA(9) and the entry, emits a signal at every decision
    }
    _Strategy <|-- _BreakoutRecordingStrategy
    _BreakoutRecordingStrategy <|-- _BreakoutDeclaringStrategy
    _BreakoutDeclaringStrategy <|-- _SilentBreakoutStrategy
    _DeclaringPinStrategy <|-- _FullRegistryManagedStrategy
    _Feed <|-- _ReferenceFeed
    test_engine_and_harness ..> _RequestRecordingBroker : E4, E7
    test_engine_and_harness ..> _BreakoutDeclaringStrategy : E6
    test_engine_and_harness ..> _FullRegistryManagedStrategy : E7
    test_engine_and_harness ..> _ReferenceFeed : E7
    test_engine_and_harness ..> _SilentBreakoutStrategy : E8
    test_signal_generation ..> _EmittingBreakoutProbeStrategy : G1 retry_after_nan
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
                R->>R: store the spec under its own name and sorted params, for the new entry one iteration with Bollinger Breakout, multiplier 1.0, period 50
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
    alt multiplier at or below 0.0, checked first (existing guard, NaN and positive infinity are not caught, D23)
        BB-->>C: raise ValueError multiplier must be positive
    else multiplier not at or below 0.0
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

**S3a: backtest Engine의 선택, preload, 갱신.** 엔진 코드는 바뀌지 않는다. 다른 시간대 경로는 `EMA(period=9)`가 4h에서 이미
지나는 일반 경로이고, 새 항목이 그 경로에서 지키는 몫은 상태 수준(T8a, T9, T10)이다. 짝 계열(BETA, CORREL)의 경로는 V16에 적었고 새 항목은
지나지 않지만, 전체 registry의 `all` run에서는 같은 봉에서 함께 돈다(E7). 평가 봉마다의 순서는 `step_open` 뒤 `step_close`이고,
`step_close` 안에서는 `_update_indicators`, `_mark_grid`, `analyze` 순서다(`engine.py` 574~584행, 689~702행). `_mark_grid` 안의 다섯 단계
순서(mark, 포지션이 있으면 `update_price`와 `_track_excursions`, 포지션 가치와 equity, POSITION 행의 보류나 기록, PORTFOLIO_PNL 기록)는 0.4절에
적은 대로 그렸다(1704~1749행). 거래 특징과 마감은 S3d다.

```mermaid
sequenceDiagram
    participant E as Engine.run (existing)
    participant RS as series_resolution.resolve_series_specs (existing)
    participant L as Engine._load_histories (existing)
    participant RE as ResolvedSeriesSpec (existing)
    participant ST as BollingerBreakoutState (new)
    participant SS as Engine._record_source_snapshots (existing)
    participant PL as Engine.preload (existing)
    participant SO as Engine.step_open (existing)
    participant SC as Engine.step_close (existing)
    participant U as Engine._update_indicators (existing)
    participant A as Engine._assert_finite_indicator (existing)
    participant MG as Engine._mark_grid (existing)
    participant MS as Engine._managed_signal and _money_management_volatility (existing)
    participant MH as Engine._handle_money_management_error (existing)
    participant EV as catalog and Evidence sink (existing)
    E->>RS: resolve_series_specs(indicator_mode, strategy declarations plus strategy-timeframe policy declarations, explicit, DEFAULT_REGISTRY, DEFAULT_PATTERN_REGISTRY, execution_timeframe=timeframe)
    alt auto
        RS-->>E: declared series only. The entry is resolved only when the strategy or a strategy-timeframe policy declares it (E6, V43)
    else explicit
        RS-->>E: explicit_indicators, with or without the entry (E2 ok, E5)
        opt the list misses a strategy-required series
            E-->>E: raise ValueError explicit_indicators missing strategy-required indicators (existing test at 2453)
        end
    else all
        RS-->>E: every registered indicator in identifier order, the entry included, plus declared patterns (E1)
        opt BETA or CORREL resolved and no reference_symbol
            E-->>E: raise ValueError reference_symbol is required by a paired series (existing test at 2294)
        end
    end
    E->>L: warm-up per stream = largest of strategy min_history and each resolved min_history
    opt the stream has fewer than 51 candles before start
        L-->>E: raise ValueError insufficient warm-up history, requires 51, got N (E2 short)
    end
    E->>RE: make_state() through Engine._prepare_indicator_states
    RE->>ST: the spec factory builds a fresh state
    E->>EV: run meta with resolved_indicators_json and config_hash (B1, B2), then INDICATOR_DEFINITION (B3)
    E->>SS: serialize 1m OHLCV from the earliest recorded preload start to end, the strategy timeframe from its preload start to end, other timeframes from their preload start to the last closed boundary
    opt any open, high, low, close or volume is NaN or infinite
        SS-->>E: raise ValueError canonical JSON does not support non-finite numbers, no state has seen a candle (V25, E2 nan)
    end
    E->>PL: preload()
    alt series on the execution timeframe
        PL->>ST: seed(preload)
    else series on another timeframe
        PL->>ST: seed(preload[:-1])
        PL->>ST: update(preload[-1])
        ST-->>PL: fresh dict copy
        PL->>A: value, identifier, empty undefined_outputs
        Note over PL,A: SS already refused source NaN and infinity, so a rejection here needs a non-finite computed output (section 0.4 b). A clamped finite output (section 0.4 a) passes
    end
    PL->>ST: warmed_up
    ST-->>PL: True for 51 or more finite candles, also True for infinite bands
    opt False
        PL-->>E: raise ValueError indicator state did not warm up after required preload, unreachable after SS (T10 b, c, d show the state outcomes)
    end
    loop each evaluation candle
        E->>SO: step_open(candle)
        SO->>SO: fill the pending order from the previous close, settle each funding boundary while a trade is open (feed rate, or the fallback rate on LookupError, E7), check stop and take profit
        opt observed with a position, the candle's high is 1e20 or more (section 0.4, V50)
            SO-->>E: raise decimal.InvalidOperation while rounding the high, in the fill (matcher _trigger_reference) on the entry bar or in walk_triggers (resolve_triggers) once the position is open, before _mark_grid
        end
        E->>SC: step_close(candle)
        SC->>U: first, _update_indicators(candle)
        alt series on the execution timeframe
            U->>ST: update(candle)
            ST-->>U: fresh dict copy
            U->>A: value, identifier, empty undefined_outputs
            alt closes inside the supported numeric domain, or outside it with exact finite bands (section 0.4 c)
                A-->>U: None, five finite values
            else outside the domain, finite but clamped bands (section 0.4 a)
                A-->>U: None, the wrong finite values are kept and recorded, not a rejection (V39, not pinned by a test)
            else outside the domain, a non-finite output (section 0.4 b)
                A-->>E: raise ValueError indicator Bollinger Breakout(multiplier=1.0,period=50) emitted a non-finite value (required E2 overflow)
            end
        else another timeframe, no candle of it closed by this close
            U->>U: reuse the stored dict and its source candle
        else another timeframe, one or more candles closed
            loop each closed candle
                U->>ST: update(source candle)
                U->>A: check finiteness, with the same three outcomes
            end
        end
        Note over U: paired series (BETA and CORREL in a full-registry all run) advance in the same call (E7)
        U->>EV: INDICATOR_SNAPSHOT per resolved series, snapshot_seq plus one each (B4)
        SC->>MG: second, _mark_grid(candle)
        MG->>MG: 1. mark = to_decimal(candle.close, quantizer=quantize_price) (line 1706)
        opt a position is open
            MG->>MG: 2. position.update_price(mark), then _track_excursions(candle, position), which returns at once on the entry bar and otherwise copies the mapping just updated into the excursion features on a new extreme (S3d, the order against _update_indicators is caught by the Evidence golden hash test, V48)
        end
        MG->>MG: 3. position_value(position), recompute(cash, position) for equity, then peak equity and drawdown (lines 1710 to 1714)
        MG->>MG: 4. build the POSITION row carrying the mark (_position_record)
        alt a position and its active trade are open
            MG->>MG: keep the POSITION row in the active trade record, written and scaled by 1e8 only when the trade completes (S3d, V50)
        else no position, or no active trade
            MG->>EV: write the POSITION row now, its Decimal values scaled by 1e8 as it is written
        end
        MG->>EV: 5. write the PORTFOLIO_PNL row, its Decimal values scaled by 1e8 as it is written, then append equity to the curve
        Note over MG,EV: an evaluation close above about 9.22e10 fails the run with an exception, at the latest when the POSITION row carrying that mark is written. The type and the place depend on the close and the open position. Observed (section 0.4, V47, V50) - without a position, OverflowError writing POSITION now (1e11, 1e19) or decimal.InvalidOperation at step 1 (1e20, 1e30). With a position of quantity 10, decimal.InvalidOperation before any scaling at step 2 or 3 (1e19, 9.99e19) or OverflowError writing PORTFOLIO_PNL (1e11, 1e15, 1e18). With quantity 0.01, OverflowError writing PORTFOLIO_PNL (1e15, 1e18, 1e19, 9.99e19), or at 1e11 this candle passes and the held POSITION row fails when the trade completes (S3d)
        SC->>SC: third, strategy.analyze with the whole indicators mapping (B8, E4, E7)
        alt no signal, or a DecisionIntent HOLD
            SC->>SC: no order, a HOLD leaves its decision record
        else a DecisionIntent entry
            SC->>MS: _managed_signal reads the policy's one declared input
            alt the declared value is one number (the manual policy reads ATR(14), E7)
                MS-->>SC: TradingSignal carrying the policy plan, then SIGNAL and DECISION, and a pending order for the next open when the decision acts
            else not a number, such as the five-output dict of a policy that declared the entry (F5, V43)
                MS-->>SC: raise MoneyManagementError policy requires current label
                SC->>MH: _handle_money_management_error(candle, decision, error)
                MH->>EV: CANDIDATE_EVENT blocked_by money_management_rejected, no SIGNAL row and no order, the run continues (existing tests at 3033 and 3301)
            end
        else a TradingSignal, or a DecisionIntent exit (its _managed_signal call does not read the policy input)
            SC->>SC: SIGNAL and DECISION, and a pending order for the next open when the decision acts (E4, E7)
        end
    end
    E->>E: finalize() (S3d)
```

**S3d: 거래 특징과 run 마감.** 거래 특징 행은 평가 봉마다 쓰이지 않는다. 진입 체결 때 그 시점의 지표 mapping을 복사해 두고, 봉마다
excursion이 새 최저와 최고를 만들 때 mapping을 복사하며, 거래가 닫힐 때 네 행을 한꺼번에 쓴다(`engine.py` 1430행, 2413~2441행, 1667~1702행).
거래가 열린 봉의 POSITION 행과 funding 행도 거래 기록에 보류했다가 거래가 닫힐 때 `TRADE` 행 다음에 쓴다(1722~1725행, 1871행, 1646~1649행).
한 평가 봉의 `_mark_grid` 안에서는 excursion 갱신(`update_price` 다음의 `_track_excursions`)이 포지션 가치와 equity 계산보다 먼저이고, 그
다음에 POSITION 행을 보류하며, PORTFOLIO_PNL 행은 맨 마지막에 바로 기록한다(1707~1749행, 0.4절). Decimal 값의 `1e8`배 변환은 행을 기록할 때
일어나므로, 보류한 POSITION 행의 mark가 약 `9.22e10`을 넘고 그 봉과 그 뒤의 다른 계산과 기록이 먼저 실패하지 않으면 run은 거래가 닫히는
이 자리에서 실패한다(0.4절, V50).
거래가 없는 run은 거래 특징 행이 없다(E8). 마감은 열린 포지션을 닫은 뒤 Evidence 해시를 만들고 catalog에 적는다(`Engine.finalize` 759~897행).
결정성 상태와 통과의 판단은 F6이다.

```mermaid
sequenceDiagram
    participant E as Engine (existing)
    participant TR as active trade record (existing)
    participant EV as BacktestEvidenceSink (existing)
    participant CA as BacktestCatalogStore (existing)
    opt an entry fills
        E->>TR: entry_features = copy of the current indicators mapping, the entry included (B5)
    end
    opt each marked bar with an open trade (_mark_grid, in this order)
        E->>TR: after update_price, on a new adverse or favorable extreme, mae_features or mfe_features = copy of the mapping (_track_excursions, skipped on the entry bar)
        E->>E: position value and equity
        E->>TR: the bar's POSITION row, held until the trade completes (V50)
        E->>EV: the bar's PORTFOLIO_PNL row, written now
    end
    opt the trade closes on a strategy exit, a stop, a take profit or the terminal close
        E->>EV: TRADE, the held POSITION and funding rows (Decimal values scaled by 1e8 now, so a held mark above about 9.22e10 raises OverflowError here when no earlier step failed first, section 0.4, V50), then TRADE_FEATURE_SNAPSHOT rows entry, exit (current mapping), mae, mfe (B5)
    end
    Note over E,EV: a run without a trade writes no TRADE_FEATURE_SNAPSHOT row, the mapping still reaches every INDICATOR_SNAPSHOT (E8)
    E->>E: finalize closes an open position at the last close, records terminal equity, computes metrics, r_multiples, period_returns
    E->>EV: preliminary audit with the deterministic check defaulting to true, then gate and decision
    E->>CA: determinism_reference(run_id, config_hash, source_data_hash, EVIDENCE_SCHEMA_VERSION)
    CA-->>E: DeterminismReference from other completed runs with the same config_hash only, so a run under the new hash never counts an old-hash run (B6)
    E->>EV: set_determinism_reference(the six facts, source_data_hash, schema version)
    E->>EV: finalize(run_id)
    EV->>EV: normalized_bytes, evidence_hash = SHA-256 of them
    EV->>EV: status and passed by F6, the deterministic row records them with the hash and is excluded from the hash
    EV-->>E: evidence_hash (B7)
    E->>E: final audit over the six required checks, integrity_status passed only when the failed list is empty, otherwise diagnostic_only
    E->>CA: upsert_summary(summary payload with evidence_hash, integrity_passed, integrity_status, integrity_failed_json from the final audit, gate and decision fields from the preliminary audit)
    CA->>CA: one transaction, INSERT backtest_summary with the payload keys found in _SUMMARY_FIELDS, the three integrity keys included (no evidence_hash column, computed_at by its default, V49), UPDATE backtest_run SET status EVALUATED, evidence_hash, finished_at, error_message NULL, evidence_expires_at
    E-->>E: RunResult(run_id, evidence_path, evidence_hash, integrity_status, metrics, decision, r_multiples, period_returns)
```

**S3b: signal-service의 시작과 갱신.** signal-service는 항상 `auto`라 전략이 선언할 때만 새 항목이 들어온다. 입력 검사가 없어 비정상
종가가 상태에 닿는다(V26). 아래 첫 그림은 시작(`start`)과 그 실패, 둘째 그림은 갱신(`poll`)의 실패와 그 뒤의 재시도다. `_process`는
`analyze` 직후 `_last_close`를 옮기고, 정책 처리와 저장, 발행은 그 뒤다(`service.py` 468~499행). 저장한 신호는 `sink.store`가 참을
돌려주고 queue가 설정된 때만 발행된다(498~499행).

```mermaid
sequenceDiagram
    participant G as SignalGenerationService.start (existing)
    participant RS as resolve_series_specs (existing)
    participant ST as BollingerBreakoutState (new)
    participant A as SignalGenerationService._assert_finite_indicator (existing, no undefined_outputs)
    participant PR as SignalGenerationService._process (existing)
    participant AD as SignalGenerationService._advance_non_execution_series (existing)
    participant MD as SignalGenerationService._materialize_decision (existing)
    participant SK as SignalSink.store (existing)
    participant QU as SignalQueue.publish (existing)
    G->>RS: resolve_series_specs with mode auto, strategy and strategy-timeframe policy declarations, no explicit list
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
    opt NaN or infinite output from a bad deciding candle after a valid seed
        A-->>G: raise ValueError indicator emitted a non-finite value, start fails (optional G1 first_decision_nan)
    end
    PR->>PR: strategy.analyze with the whole indicators mapping, then _last_close = this close
    alt no signal, or a DecisionIntent HOLD
        PR-->>G: SignalCycleResult with no signal
    else a DecisionIntent entry
        PR->>MD: _materialize_decision(decision, candle, indicators)
        alt the policy's one declared input is not a number, such as the five-output dict of a policy that declared the entry (F5, V43)
            MD-->>G: raise ValueError money management requires current key, after _last_close moved, nothing stored or published
        else a number
            MD-->>PR: TradingSignal carrying the policy plan
        end
    end
    opt a signal to keep (a TradingSignal, a materialized entry, or an exit)
        PR->>SK: store(persisted)
        alt store returns true and a queue is configured
            PR->>QU: publish(persisted)
        else store returns false for a duplicate, or no queue
            PR->>PR: not published (existing tests at 643 and 1103)
        end
        PR-->>G: SignalCycleResult with the persisted signal
    end
```

갱신(`poll`)과 실패 뒤의 재시도. runner(`runner.py` 142~187행)는 `poll`의 `SignalStateRecoveryRequired`를 받을 때만 `rewarm`하고, 그 밖의
예외(`rewarm`의 실패 포함)는 기록만 하고 다음 주기에 다시 `poll`한다. `rewarm`(`service.py` 281~302행)은 `_config`와 `_last_close`를 비우고
`start`를 부르며, `start`는 `_config`를 정한 뒤(195행) warm-up을 검사한다(276~277행).

```mermaid
sequenceDiagram
    participant RU as SignalPollingRunner.run (existing)
    participant Q as SignalGenerationService.poll (existing)
    participant PR as SignalGenerationService._process (existing)
    participant ST as BollingerBreakoutState (new)
    participant A as SignalGenerationService._assert_finite_indicator (existing)
    participant W as SignalGenerationService.rewarm (existing)
    RU->>Q: poll(decision_time)
    alt _last_close is None, as after a failed rewarm
        Q-->>RU: raise RuntimeError signal generation session has no processed candle (service.py 315), or is not started (851) when the failed start ended before setting _config
        Note over RU,Q: logged as a poll failure every cycle, even after the bad candle has left the seed window. The runner never rewarms here (known service defect, N11, not pinned)
    else a processed candle exists
        Q->>Q: fresh = finalized candles from _last_close to the decision time
        alt no fresh candle
            Q-->>RU: SignalCycleResult(None, gaps), nothing changes (existing tests at 1116 and 1133)
        else a gap, or two or more unprocessed candles
            Q-->>RU: raise SignalStateRecoveryRequired
            RU->>W: rewarm(decision_time), clears _config and _last_close, then start over the full history (existing tests at 1028 and 1039)
            alt a NaN close is among the 51 seeded candles
                W-->>RU: raise ValueError did not warm up, logged as a failed rewarm. _config is set again and _last_close stays None (V42, G1 retry_after_nan)
            else clean seed
                W-->>RU: a new session that decides the latest candle
            end
        else exactly one fresh candle
            Q->>PR: _process(candle)
            PR->>PR: append the candle to _confirmed
            PR->>ST: update(candle), state advanced before any check
            PR->>A: value, identifier
            alt finite
                PR->>PR: strategy.analyze, _last_close = this close, then the policy step, store, and publish only when store returns true and a queue is configured (first diagram)
                PR-->>RU: SignalCycleResult
            else NaN or infinite
                A-->>RU: raise ValueError indicator Bollinger Breakout(multiplier=1.0,period=50) emitted a non-finite value, _last_close unchanged, nothing stored or published
                Note over RU,ST: the runner logs it and polls again next cycle. The same candle is fresh again, is appended and applied again, and raises again (G1 retry_after_nan). When the next candle arrives, two are unprocessed and the runner rewarms
                Note over RU,ST: known service defect outside this issue: if the feed corrects the bad candle in place, each retry applies the corrected candle again and the 50th retry succeeds with a wrong state (V35, N11)
            end
        end
    end
    Note over RU,W: an explicit rewarm(decision_time) once the bad candle has left the 51 seeded candles succeeds and decides the latest candle (V42, G1 retry_after_nan). The runner does not make this call itself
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
    X->>ST: BollingerBreakoutState(period, multiplier)
    alt period at or below 0
        ST-->>X: raise ValueError period must be positive (T7a)
    else multiplier at or below 0, NaN and positive infinity pass (D23)
        ST-->>X: raise ValueError multiplier must be positive (T7a)
    else period is a bool or not an int
        SM-->>X: SmaState(period) raises TypeError period must be int (T7a)
    else valid
        ST->>ST: min_history = period + 1, build SmaState and StdevState
    end
    X->>ST: seed(candles)
    ST->>SM: reset()
    ST->>SD: reset()
    ST->>ST: _last_close = NaN, _prior_middle = NaN, _value = initial value
    Note over ST: then update(candle) for each candle in order, as below. With no candles the state equals a fresh one, and the next update behaves as a first update (F4c, T6b length 0, optional T6d)
    X->>ST: update(candle)
    ST->>SM: update(close)
    SM-->>ST: middle, NaN until 50 valid closes fill the window
    ST->>SD: update(close)
    SD-->>ST: deviation
    Note over SM,SD: both are NaN under the same condition (full window without NaN), so a NaN deviation with a finite middle cannot occur with these primitives (invariant I3)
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
    U->>M: python -m trading_plugins.facts series, with or without NAME
    M->>A: argv
    A->>F: series(NAME or None)
    F->>R: list()
    R-->>F: 94 specs in identifier order
    alt no NAME
        F-->>A: every indicator entry then every pattern entry, 155 in all
        A-->>M: payload
        M->>W: payload
        W-->>U: one JSON line, keys sorted by the unchanged _write, exit 0 (Q7 compares this raw line, test_series_match_both_registries_entry_for_entry compares the Python lists)
    else NAME given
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
    end
    Note over M,W: any other exception or SystemExit becomes error fact lookup failed with exit 1 (main 776-778, generic, test_command_line_failure_is_one_json_error_on_stdout covers the FactsError form)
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
    PT->>R1: one of seven inputs, random-1, random-2, random-3, random-2026, integer-ties, nan-close, constant
    R1->>H: mk_bars(600, seed, tf=14_400_000) for the four random inputs. constant is 60 bars of close 5.119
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
    R1->>R1: compare every index and key on both paths with float equality, NaN equal to NaN, no tolerance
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

**F3: 배치 함수 `bollinger_breakout`의 index별 진행 (new).** 빈 입력을 따로 거르는 분기는 없다. 반복이 0번 돌아 빈 목록이 된다.

```mermaid
flowchart TD
    B(["bollinger_breakout(candles, period, multiplier) (new)"])
    BB["bands for every index from bollinger_bands, index 0 included, empty for no candles (existing call)"]
    T0["running trend = 0.0 (new)"]
    L{"another index t left in the bands? (new loop)"}
    RE["return the result list, empty when the loop never ran (new, F3e)"]
    I{"t == 0? (new)"}
    Z["breakout 0.0, trend stays 0.0, index -1 is never read (new, F3a)"]
    J["trend from F1 with the running trend, middle at t-1 and t, then breakout from F2 with close, upper, lower at t-1 and t (new, F3b)"]
    O["append middle, upper, lower at t with trend and breakout (new)"]
    B --> BB --> T0 --> L
    L -- no --> RE
    L -- yes --> I
    I -- yes --> Z --> O
    I -- no --> J --> O
    O --> L
```

기간 1에서는 index 0의 밴드가 이미 유한하다(`upper = lower = middle = 종가`). 그래도 index 0의 두 판정은 0.0이다(표 P).

**F4: 상태의 `update`와 `warmed_up` (new).** 상태 경로에는 "첫 봉" 분기가 없다. 아래 두 노트는 분기가 아니라 성질이다. `n`은 `period`이고
등록 항목에서 50이다.

```mermaid
flowchart TD
    U(["BollingerBreakoutState.update(candle) (new)"])
    P["middle = SmaState.update(close), deviation = StdevState.update(close) (existing calls)"]
    N{"isnan(middle) or isnan(deviation)? (new)"}
    NB["middle, upper, lower = NaN (new, F4a)"]
    FB["upper = middle + multiplier * deviation, lower = middle - multiplier * deviation, infinite, collapsed, or still exact outside the supported numeric domain (new, F4b)"]
    J["trend from F1 with _value trend, _value middle, middle, then breakout from F2 with _last_close, _value upper, _value lower, close, upper, lower (new)"]
    NC["after construction or seed of no candles: _value bands are NaN and _last_close is NaN, so F1 gives 0.0 by F1a and F2 gives 0.0 by F2c-3 (F4c)"]
    ND["after a populated seed: _value and _last_close hold the last seeded candle, so the first update decides from it like any other (F4d)"]
    W(["warmed_up property (new)"])
    WN{"isnan(_prior_middle) or isnan(_value middle)? (new)"}
    WF["False (new, F4e): fewer than n + 1 updates since construction or seed, a NaN close among the last n (current middle NaN), or a NaN close exactly n + 1 candles back (prior middle NaN)"]
    WT["True (new, F4f): NaN-based only, an infinite middle counts as warm, consumers check finiteness. The first ready index is n"]
    U --> P --> N
    N -- yes --> NB --> J
    N -- no --> FB --> J
    NC -.-> J
    ND -.-> J
    W --> WN
    WN -- yes --> WF
    WN -- no --> WT
```

**F5: 선택과 그 결과 (existing 판단, 결과 집합만 바뀜).** backtest의 세 모드, signal-service, 정책 선언은 계약이 서로 다르므로
결과를 따로 그린다. 정책의 선언은 바로 거부로 이어지지 않는다. 정책의 전략 시간대 선언은 전략의 선언과 같은 목록으로 해석되므로
(`engine.py` 449~460행, `service.py` 132~152행), 새 항목은 먼저 선택되고 시드되며, backtest에서는 정의 행과 봉마다의 스냅샷이 이미
기록되고, 다섯 출력이 `analyze`에 넘어간다. 스칼라 검사는 전략이 그 봉에서 `DecisionIntent` 진입을 돌려줄 때만 일어난다(V43).

```mermaid
flowchart TD
    S(["a backtest run or a live session (existing)"])
    SV{"which service? (existing)"}
    M{"backtest indicator_mode? (existing)"}
    BA{"auto: strategy or strategy-timeframe policy declares the entry? (existing check, false for every shipped strategy and policy)"}
    BX{"explicit: list holds every series the strategy and its strategy-timeframe policy declare? (existing check)"}
    BXE{"explicit list includes the entry? (existing)"}
    SA{"signal-service, always auto: strategy or strategy-timeframe policy declares the entry? (existing)"}
    ALL["backtest all: Evidence gains B1 to B7, the five values reach analyze (B8) (E1, E3, E4, E7)"]
    UNCH["backtest auto or explicit without the entry: normalized Evidence and catalog identical to a registry without it (H5, E1 second part, E5)"]
    BREC["backtest auto or explicit with the entry: INDICATOR_DEFINITION with enabled_reason auto or explicit, snapshots every bar, the five values reach analyze, trade features only when a trade closes (E6, E2 ok, E8)"]
    BREJ["backtest explicit rejection: ValueError explicit_indicators missing strategy-required indicators, before any record (existing test at 2453)"]
    SDEL["signal-service delivery: the five values reach analyze, a kept signal goes to sink.store and is published only when store returns true and a queue is configured, no backtest Evidence (G1, existing tests at 643 and 1103)"]
    SUN["signal-service without a declaration: persisted and published signals identical (G1 unchanged)"]
    POL{"does a money-management policy declare the entry as its one input? (existing, false for every shipped policy)"}
    NOPOL["no policy reads the entry: the outcome is the box above"]
    ENT{"does the strategy return a DecisionIntent entry on this bar? (existing)"}
    GO["no policy step on this bar (an exit, a HOLD or no signal): the outcome is the box above for this bar"]
    PSV{"which service? (existing)"}
    PREJB["backtest: MoneyManagementError policy requires current label is caught, CANDIDATE_EVENT blocked_by money_management_rejected, no SIGNAL row and no order, the run continues (existing tests at 3033 and 3301)"]
    PREJS["signal-service: ValueError money management requires current key after _last_close moved, nothing stored or published, that start or poll fails and the candle is not processed again (rejected in section 8.1)"]
    S --> SV
    SV -- "backtest-service" --> M
    SV -- "signal-service" --> SA
    M -- all --> ALL
    M -- auto --> BA
    M -- explicit --> BX
    BX -- no --> BREJ
    BX -- yes --> BXE
    BXE -- no --> UNCH
    BXE -- yes --> BREC
    BA -- no --> UNCH
    BA -- yes --> BREC
    SA -- no --> SUN
    SA -- yes --> SDEL
    ALL --> POL
    BREC --> POL
    SDEL --> POL
    POL -- no --> NOPOL
    POL -- yes --> ENT
    ENT -- no --> GO
    ENT -- yes --> PSV
    PSV -- "backtest-service" --> PREJB
    PSV -- "signal-service" --> PREJS
```

**F6: 결정성 상태와 통과 (existing 판단, 이 변경은 입력인 `config_hash`만 바꾼다).** `BacktestEvidenceSink.finalize`(629~653행)가
`BacktestCatalogStore.determinism_reference`(570~614행)의 사실로 정한다. 바뀐 코드로 다시 돌린 `all` 설정은 새 `config_hash`를 가지므로
모든 질문이 새 hash의 run에 대해서만 답해진다(B6).

```mermaid
flowchart TD
    S(["BacktestEvidenceSink.finalize with the DeterminismReference (existing)"])
    P{"another completed run with the same config_hash, source_data_hash and schema version? (existing, the latest one is the comparison run)"}
    H{"its evidence_hash equals this run's hash? (existing)"}
    MA["status matched (existing test at 1680, E3 runs 2 and 4)"]
    MM["status mismatched, previous hash check false (existing test at 2117)"]
    SC{"another completed run with the same config_hash and schema version but another source? (existing same_schema_run_exists)"}
    SCH["status source_changed (existing test at 1715)"]
    EC{"another completed run with the same config_hash under another schema version? (existing same_config_run_exists)"}
    ECH["status evidence_schema_changed (existing test at 1756)"]
    NP["status no_prior_config_run (E1 both runs, E3 runs 1 and 3, existing test at 1680)"]
    PASS{"serialization stable, catalog config matches, catalog source matches, and the previous hash matches or there is none? (existing)"}
    OK["deterministic row passed 1 (E3, existing tests at 1715 and 1756)"]
    FAIL["deterministic row passed 0 and deterministic joins the final failed list, so integrity_status is diagnostic_only and integrity_passed is false. Against a run whose deterministic check passed, integrity_failed_json always differs, while integrity_passed and integrity_status differ only when that run also passes the other five checks, in the summary payload and in the stored backtest_summary row alike (existing test at 2117, V40, V45, V49, section 0.2 integrity table)"]
    S --> P
    P -- yes --> H
    H -- yes --> MA
    H -- no --> MM
    P -- no --> SC
    SC -- yes --> SCH
    SC -- no --> EC
    EC -- yes --> ECH
    EC -- no --> NP
    MA --> PASS
    MM --> PASS
    SCH --> PASS
    ECH --> PASS
    NP --> PASS
    PASS -- yes --> OK
    PASS -- no --> FAIL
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
  모두 100이고 Trend는 0이다.
- 시작부터 평탄한 계열의 반올림 잔차: 앞선 가격 움직임이 없어도 이동합의 반올림은 잔차를 남길 수 있다. 종가가 처음부터 모두 5.119인
  51봉에서 `t = 49`의 세 값은 모두 5.119이고 `t = 50`의 세 값은 모두 5.118999999999999다. 밴드 폭은 두 봉 모두 0이지만 Middle이 한 ulp
  내려가 Trend가 −1이 되고, `C_{49} = 5.119 ≤ Upper_{49} = 5.119`이고 `C_{50} = 5.119 > Upper_{50} = 5.118999999999999`이라 Breakout이
  +1이다. 그 뒤 같은 종가가 이어지는 동안 Breakout은 0이고 Trend는 −1을 유지한다. 따라서 종가가 바뀌지 않는 계열에서도 계산값으로는
  추세와 돌파가 나올 수 있다.
- 판정은 계산값으로 한다. 위 두 경우처럼 반올림 잔차가 만드는 추세와 돌파를 따로 걸러 내지 않는다. 이 정의를 고른 연구 코드가 같은
  산술로 같은 값을 내므로, 이 표준은 연구 코드와의 일치를 위해 그 동작을 그대로 둔다. 평탄 창에서 밴드 폭을 0으로 만들거나 잔차를 무시하는
  규칙을 더하면 연구 코드와 값이 달라진다. (이 세 문단은 구현된 표준 §3.13의 문장과 같다. 11.8절에서 빠져 있던 두 구절을 표준에 맞춰 더했다. 둘째 판의 "정확한 붕괴는 시작부터 평탄한
  계열에서만 보장된다"는 틀렸다, 11.5절 6-1.)
- warm-up: Middle, Upper, Lower는 처음 `n − 1`봉이 미정의다. Trend와 Breakout은 미정의 대신 0이다. 0은 "아직 정해지지 않음"과
  "돌파 없음"이라는 정의의 값이므로 §0.11의 NaN 유지 권장의 예외다. 판정에 필요한 값이 모두 있는 첫 봉은 `t = n`이고 최소 이력은
  `n + 1`봉(n=50에서 51봉)이다.
- 미정의 종가: 종가가 미정의인 봉이 있으면 그 봉부터 `n`봉 동안 Middle, Upper, Lower가 미정의다. 그동안 Trend는 앞 값을 유지하고,
  Breakout은 그 `n`봉과 바로 다음 한 봉(앞 봉 밴드가 미정의인 봉)에서 0이다. 입력 종가는 유한해야 하며 무한대 종가에 대한 값은
  정의하지 않는다.
- 이력 의존: Trend는 같은 값에서 앞 값을 유지하므로 계산을 시작한 봉에 따라 달라질 수 있다. 시작 뒤 중심선이 한 번도 움직이지
  않았으면 0이다. 이동합과 모멘트가 시작 봉부터 반올림 잔차를 나르며 그 잔차는 앞 이력의 크기에 따라 커질 수 있으므로, 시작 봉이
  다른 두 계산의 값 사이에는 오차 한계가 없다. 예를 들어 종가 `1e8` 하나 뒤 `1e-8` 52개의 마지막 봉 Upper는 처음부터 계산하면 약
  `0.2828`, 첫 `1e-8`부터 계산하면 약 `1e-8`이다. 같은 값이 보장되는 것은 같은 순서의 같은 입력을 같은 첫 봉부터 계산할 때뿐이다. 시작
  봉이 다른 두 계산도 종가가 바뀌지 않는 계열처럼 같은 값을 낼 수 있지만 보장되지 않는다.
  (11.6절의 계획 변경 P-DOC로 "반올림 오차 안에서만 같고"를 이 문단으로 바꿨고 작업 트리에 반영되었다. 마지막 두 문장은 11.7절에서 고쳤다.
  P-DOC의 "같은 값은 ... 계산할 때만 나온다"는 D22의 반례(상수 계열, V44)와 맞지 않았다.)
- 입력과 매개변수의 범위: 종가는 유한한 양수여야 한다. 계산이 float 범위 안에 머무는 충분 조건은, 등록 조합의 배수 `k = 1`에서 모든 종가가
  `1e150` 이하인 것이다. 다른 `k`에서는 `k·σ`가 float 범위를 넘을 수 있어 이 조건만으로는 충분하지 않다. 배수 `k`는 유한한 양수여야 한다. 이
  범위 밖의 종가에 대해서는 값을 정의하지 않는다. 계산값은 밴드가 Middle에 붙은 유한한 값일 수도, 비유한일 수도 있다. (P-DOC로 더한 문단이며
  `k = 1` 조건과 마지막 두 문장은 11.7절에서 더했다.)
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
| C7 | `services/core-lib/tests/test_indicator_bollinger_breakout.py` | 새 파일, T1~T15, T18, T19(HEAD `27e633e`), T11d(작업 트리). 계획: T6d, T16, T17(선택). |
| C8 | `scripts/research/tests/test_bollinger_breakout_parity.py` | 새 파일, R1(입력 7개로 parametrize), R2. |
| C9 | `docs/references/technical_indicators_calc_spec.md` | 5.2절의 새 절과 J1~J8(HEAD `27e633e`). P-DOC(§3.13의 이력 의존 문단 교체와 입력·매개변수 범위 문단 추가, 작업 트리). 11.7절의 정정(같은 값 문장, 값 범위의 `k = 1` 조건과 범위 밖 값, 이 단계가 반영). |
| C10 | `services/backtest-service/tests/test_engine_and_harness.py` | 끝에 E1, E2와 그 도우미(HEAD `27e633e`), E3~E6과 그 도우미, 11.7절의 필수 계획인 E2 `overflow`, E7, E8과 도우미 `_FullRegistryManagedStrategy`, `_ReferenceFeed`, `_SilentBreakoutStrategy`(작업 트리). `main` 대비 기존 줄 삭제 0(2026-12-14 작업 트리의 `git diff --numstat main`에서 969줄 추가, 0줄 삭제). |
| C11 | `services/signal-service/tests/test_signal_generation.py` | 끝에 G1(아홉 경우)과 그 도우미(HEAD `27e633e`), G1 `retry_after_nan`과 그 11.7절 변경, `unchanged`의 발행 비교, `_EmittingBreakoutProbeStrategy`(작업 트리). 계획: `first_decision_nan`과 `other_ok`(선택). `main` 대비 기존 줄 삭제 0(작업 트리가 바꾼 줄은 이 브랜치가 더한 줄이다. 2026-12-14 작업 트리의 `git diff --numstat main`에서 302줄 추가, 0줄 삭제). |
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
  처음 `seeded`봉으로 `seed`한 뒤 다음 봉 하나를 `update`한 값이 `bollinger_breakout(random_candles(0))[seeded]`와 정확히 같다. 51봉 시드는 상태가 막 준비된 직후다(첫 준비
  index는 50이고 그 51번째 봉까지 `seed`하면 `warmed_up`이 참이다). 그래서 이 시험이 보는 것은 index 51, 58(돌파 −1), 76(돌파 +1)의 갱신이고 세 자리 모두 추세가 −1이다(`callshape.out`). Engine의 실행 시간대 preload 뒤 첫 평가 봉과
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
- **T12 `test_a_flat_window_after_a_move_keeps_a_rounding_residue_and_the_trend`**: 등록 항목, 종가 99.0 50개 뒤 100.0 120개. 표 H. 두 경로 모두. 새로
  계산한 쪽의 index 49는 앞 middle이 NaN이라 F1a를 지난다(F1d가 아니다).
- **T13 `test_a_misfiled_registration_is_refused_with_its_identifier`**: `monkeypatch`로 `core_lib.indicators.specs.CATEGORY_SPECS`를 `"trend"`에 새 항목만
  든 mapping으로 바꾸고 `specs._reject_misfiled_specs()`를 부르면 `ValueError`이고 문구가
  `Bollinger Breakout(multiplier=1.0,period=50) declares 'volatility' but lives in 'trend'`다.
- **T14 `test_an_infinite_close_is_warm_but_not_finite_and_poisons_the_window`**: 등록 항목, 종가 `100.0 + (i mod 5)` 60봉 중 55번 봉을 종가와 high
  +∞로 바꾼다. 55번 봉 뒤 상태는 `warmed_up` 참이고 `middle`, `upper`, `lower`가 +∞다. 종가 100.0인 봉 60개를 더 넣으면 `middle`이 NaN이고
  `warmed_up`이 거짓이다. 배치 경로의 같은 index 값이 두 시점 모두 상태와 같다. 이 시험은 이 동작을 바람직하다고 정하는 것이 아니라
  `warmed_up`이 NaN만 보고 유한성은 소비자가 본다는 점(D7, D8)을 고정한다.
- **T15 `test_a_constant_series_can_still_turn_and_break_out_on_rounding_residue`**(구현됨, 11.5절 6-1): 등록 항목, 종가 5.119 60봉. 표 K. 두 경로가
  모든 index에서 같다.
- **T18 `test_the_state_applies_the_multiplier_exactly_as_the_batch_does(multiplier)`**(구현됨, 인수 시험 X22): multiplier 0.5와 2.0, `random_candles(0)`에서
  배치와 상태가 모든 index에서 같고 돌파 +1과 −1이 모두 나온다.
- **T19 `test_the_state_defaults_match_the_batch_function_defaults`**(구현됨, 인수 시험 X30): 배치 함수의 기본값이 `{period: 50, multiplier: 1.0}`이고
  `BollingerBreakoutState()`의 `period`, `multiplier`, `min_history`가 50, 1.0, 51이다.
- **T11d `test_the_registered_batch_checks_finality_for_a_supplied_or_fallback_decision_time`**(11.6절의 필수 계획, 작업 트리에 구현됨): `random_candles(0)[:52]`에서 (1)
  `compute_batch(c[:51], {"Bollinger Breakout"}, decision_time=c[50].close_time)`의 값이 `compute_vectorized(c[:51])`와 같다. (2) 가장 늦은 봉을 맨 앞으로
  옮긴 `[c[51]] + c[:51]`은 `decision_time` 없이 `UnfinalizedCandleError`다(마지막 원소의 종가 시각으로 대체한 검사가 그 봉을 미확정으로 본다).
  (3) 같은 목록에 `decision_time=c[51].close_time`을 주면 받아들인다. (2)는 대체 시각의 확정 검사를 지우는 파괴를 잡는다(V38).
- **T6d `test_an_empty_reseed_then_update_matches_a_fresh_first_update`**(계획, 선택): T2의 봉으로 `seed`한 뒤 `seed([])`하고 봉 하나를 `update`한 값이 새
  상태의 첫 `update` 값과 같다.
- **T16 `test_seed_resets_every_private_field`**(계획, 선택, I1): `seed(T2 봉)` 뒤 `seed(T3의 처음 두 봉)`을 한 상태의 `_last_close`, `_prior_middle`, `_value`,
  두 primitive의 내부 창이 같은 두 봉으로만 `seed`한 새 상태와 같다. 내부 필드를 읽는 시험이며 공개 출력으로는 볼 수 없는 불변식을 고정한다.
- **T17 `test_the_batch_never_reads_a_negative_index`**(계획, 선택, I2): 음수 index로 읽으면 예외를 내는 `Sequence` 감싸개로 봉을 넘겨
  `bollinger_breakout`이 예외 없이 끝난다. 계측으로 불변식 I2를 고정한다.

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
| 8 | 10 | 9 | 9+√2 | 9−√2 | −1 | 0 | 참 | F1c, F2c-1(10 < 10.414), F2c-5(앞 종가 7 < 앞 lower 7.551, 결과를 정하지는 않음) |
| 9 | 10 | 9 | 9+√2 | 9−√2 | −1 | 0 | 참 | F1e(같은 값, −1 유지), F2c-1(10 < 10.414), F2c-4(종가 10 > lower 7.586) |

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

**표 K**(T15, R1 `constant`, 등록 항목, 종가 5.119 × 60).

| index | middle | upper | lower | trend | breakout | 지나는 분기 |
|---|---|---|---|---|---|---|
| 49 | 5.119 | 5.119 | 5.119 | 0 | 0 | 앞 밴드 NaN이라 F1a, F2c-3 |
| 50 | 5.118999999999999 | 5.118999999999999 | 5.118999999999999 | −1 | +1 | F1c(한 ulp 내려감), F2a-eq(`5.119 <= 5.119`, `5.119 > 5.118999999999999`) |
| 51~59 | 5.118999999999999 | 같음 | 같음 | −1 | 0 | F1e(−1 유지), F2c-2(앞 종가가 앞 upper보다 높음) |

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

- **R1 `test_the_registered_combination_reproduces_the_research_code(name)`**, 입력 7개로 parametrize:
  - `random-1`, `random-2`, `random-3`, `random-2026`: `mk_bars(600, seed, tf=14_400_000)`.
  - `integer-ties`: 정수 값을 갖는 float 종가 320봉. index 0~59는 `100.0 + i`, 60~159는 `close[i−50]`, 160~219는 앞 종가에서 `2.0`씩 내림,
    220~319는 `close[i−50]`. 봉은 `Bar(i·14_400_000, c, c + 1.0, c − 1.0, c, 1.0)`이고 OHLC가 모두 float다(정수면 `Candle.validate`가 거부한다, V3).
    합이 정확하므로 중심선이 앞 봉과 정확히 같은 봉이 생긴다(V7에서 200개).
  - `nan-close`: `mk_bars(300, 11, tf=14_400_000)`의 150번 봉을 종가 NaN, `high = open·1.002`, `low = open·0.998`인 봉으로 바꾼 것.
  - `constant`(11.5절에서 더함): `Bar(i·14_400_000, 5.119, 6.119, 4.119, 5.119, 1.0)` 60봉. 표 K.

  연구 쪽 기대값: `build_features(bars, "BTC/USDT:USDT", "4h", 14_400_000, "A", 50)`의 `center`, `u1`, `l1`, `trend`(`GREEN` 1.0, `PURPLE` −1.0,
  `NONE` 0.0)와 원래 `breakout` 함수로 만든 돌파(index 0은 0.0, `k ≥ 1`에서 `breakout(1, k, bars, f)`가 참이면 1.0, 아니면 `breakout(−1, k, bars, f)`가
  참일 때 −1.0, 그 밖은 0.0). `d1_signals`의 `finite`와 추세·게이지 조건은 대조 대상이 아니다(V6). core-lib 쪽: 같은 `bars`를
  `to_candles(bars, "BTC/USDT:USDT", "4h", 14_400_000)`로 바꾼 후보에 대해 등록 항목의 `compute_vectorized`와, `make_state()`에 봉을 하나씩
  `update`한 결과. 두 경로 모두 모든 index와 다섯 키에서 연구 값과 허용오차 없이 같아야 한다(NaN은 NaN끼리 같다고 본다). 어긋나면 입력
  이름, 경로(`batch` 또는 `state`), index, 키, 기대값, 실제값을 처음 몇 개 담은 `AssertionError`를 낸다. 이 시험은 `orange.config.BAND1_K == 1.0`도
  단언한다.
- **R2 `test_the_parity_inputs_contain_breakouts_ties_and_a_nan_window`**: R1의 입력이 무엇을 담는지만 단언한다. 네 random 입력을 합쳐 연구 돌파 +1과
  −1이 각각 1개 이상이다. `integer-ties`에 `center[t] == center[t−1]`(NaN 아님)이면서 연구 추세가 `GREEN`인 봉과 `PURPLE`인 봉이 각각 1개 이상
  있다. `nan-close`에 index 50 이후 `center`가 NaN인 봉이 있고 그 봉들의 연구 추세가 `NONE`이 아니다. `constant`의 index 50에서 연구 추세가 −1,
  돌파가 +1이다. 이 이름은 첫 판의 "모든 분기에 닿는다"를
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
  payload, 곧 `runs`(Engine이 `register`에 넘긴 run 메타)와 `summaries`(Engine이 `upsert_summary`에 넘긴 요약)를 본다. run마다 새 `_Catalog`를
  쓰므로(`_run_with_registry`) 모든 run이 `no_prior_config_run`이고, 요약의 integrity 필드가 같다는 단언은 결정성 결과가 같은 이 조건에서다(B7). 실제 catalog의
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
    (11) (11.5절 6-2에서 더함) 새 키의 `INDICATOR_SNAPSHOT` 값이 Engine이 seed한 같은 첫 봉부터의 배치(`compute_vectorized(preload[-55:] + evaluation)`)와
    봉마다 같고, `TRADE_FEATURE_SNAPSHOT`의 새 키 값이 `null`이 아닌 다섯 출력의 유한한 수이며, 두 EMA 값으로 찾은 봉의 그 배치 값과 같다.
  - 둘째 부분: registry를 `DEFAULT_REGISTRY`와, `DEFAULT_REGISTRY`에서 새 항목만 뺀 registry로 바꿔 `indicator_mode = "auto"` run을 한 번씩
    돌린다. 단언: 정규화 Evidence 바이트(`normalized_bytes`)와 `evidence_hash`가 같고, run 메타 payload(`config_hash` 포함)와 `run_id`를 뺀 요약 payload가
    같으며, `RunResult`의 `metrics`와 `decision`의 `repr`, `r_multiples`, `period_returns`, `integrity_status`가 같다(H5). `RunResult`의 `run_id`와
    `evidence_path`는 비교하지 않는다(실제 catalog는 run마다 새 `run_id`를 주고, `evidence_path`는 `tmp_path`마다 다르다).
- **E2 `test_explicit_bollinger_breakout_runs_and_bad_input_is_refused(tmp_path, case)`**(backtest-service), `indicator_mode = "explicit"`,
  `explicit_indicators = [EMA(period=9), Bollinger Breakout(period=50, multiplier=1.0)]`:
  - `ok`: preload 55봉. run이 성공하고, `INDICATOR_DEFINITION`에 새 키의 행이 `enabled_reason = "explicit"`로 있으며, 새 키의 `INDICATOR_SNAPSHOT.value_json`이 평가
    봉마다 `spec.compute_vectorized(preload[-51:] + evaluation)`의 같은 봉 값과 정확히 같다. Engine은 preload를 warm-up 봉 수(51)로 잘라
    `seed`하므로(`engine.py` 489~492행) 배치도 같은 첫 봉에서 시작해야 정확한 같음이 보장된다(D22). 55봉 전체로 계산한 배치와의
    정확한 같음은 보장되지 않는다(이 고정 입력에서는 우연히 같다, `<S>/proto/e2_probe.py`).
  - `nan`: preload 55봉 중 마지막 봉의 종가를 NaN으로 바꾸면 `ValueError(match="canonical JSON does not support non-finite numbers")`(V25).
  - `short`: preload 50봉이면 `ValueError(match="insufficient warm-up history: BTCUSDT 1h requires 51, got 50")`.
  - `overflow`(11.7절의 필수 계획, 작업 트리에 구현됨): preload 55봉의 종가를 `5e306 × (1, 1.5, 2)`의 반복(봉 index를 3으로 나눈 나머지로 고름)으로, `open`은
    종가, `high`와 `low`는 종가의 1.5배와 0.5배로 두고 평가 봉은 `ok`와 같은 `_candles()[9:]`로 둔다. 종가는 모두 유한하므로 출처 기록을
    지나고, preload는 실행 시간대 series를 시드만 하며 무한대 밴드에서도 `warmed_up`이 참이라 지나며, 첫 평가 봉의 `_update_indicators`에서
    `ValueError(match=r"indicator Bollinger Breakout\(multiplier=1\.0,period=50\) emitted a non-finite value")`다. 같은 봉의 EMA(9)는 유한하다.
    지표 검사가 `_mark_grid`보다 먼저이므로 평가 봉 종가의 규모와 무관하게 이 메시지다(V39, 평가 봉도 `5e306` 규모인 경우와 같은 결과). 출처
    거부(`nan`)와 비유한 계산 결과의 거부(0.4절 b)를 따로 보인다. 유한하지만 틀린 값(0.4절 a)과 맞는 유한값(0.4절 c)은 시험하지 않는다. 이 경우의
    평가 봉은 평범한 종가라 `_mark_grid`가 어느 순서에서도 실패하지 않으므로, 이 경우는 `_update_indicators`와 `_mark_grid`의 순서를 잡지 못한다.
    `_mark_grid`를 앞으로 옮겨도 통과한다(V48). 그 순서를 잡는 시험은 8.1절의 "S3a 평가 봉의 순서" 행에 적었다.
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
    저장된 신호(`PersistedSignal`)가 같다(H5, `g1_unchanged_probe.py`에서 관찰). 11.6절의 계획 변경(필수)은 작업 트리에 구현되었다: 두 서비스에
    `_Queue`를 넘기고 `_persisted_signals`가 저장 목록과 발행 목록을 함께 돌려주며, 두 목록이 각각 2개이고 두 서비스에서 같다.
  - `crossing`(구현됨, 11.5절 6-3): 종가 100.0 51개 뒤 200.0, 50.0. `start`에서 돌파 +1, `poll`에서 −1을 받고 둘 다 배치와 같다.
  - `retry_after_nan`(11.6절의 필수 계획에 11.7절의 필수 변경을 더해 작업 트리에 구현됨): `_EmittingBreakoutProbeStrategy`(EMA(9)와 새 항목을
    선언하고 매 판단에 신호를 냄), `_Sink`, `_Queue`, `_candles(105)`를 쓴다. 피드에 0~51번 봉을 두고 51번 봉 종가 시각에 시작하면 저장과 발행이
    (1, 1)이다. 이어서 단언은 차례로 다음과 같다(`test_signal_generation.py`의 `if case == "retry_after_nan"` 갈래).
    (1) 52번 봉(NaN 종가)을 더한 뒤 같은 경계의 `poll` 두 번이 모두
    `ValueError(match=r"indicator Bollinger Breakout\(multiplier=1\.0,period=50\) emitted a non-finite value")`이고 (1, 1)에 머문다. 53번 봉을 더한
    `poll`은 `SignalStateRecoveryRequired`이고 (1, 1)이다. 메시지의 identifier는 새 항목에 달려 있다. `auto`의 해석 순서에서 새 항목이
    `EMA(period=9)`보다 앞이라 먼저 검사되므로(`series_specs_from_descriptors`), 새 항목을 빼면 메시지가 `indicator EMA(period=9) emitted a
    non-finite value`가 되어 이 단언이 실패한다(V42).
    (2) 같은 경계(53번 봉 종가 시각)의 `service.rewarm(...)`이 `ValueError(match="did not warm up")`이고 (1, 1)에 머문다. 이 단언은 새 항목에 달려
    있지 않다. 53번 봉을 판단하는 시드의 마지막 봉이 NaN인 52번 봉이라, 새 항목을 빼고 EMA(9)만 선언한 fixture에서도 이 `rewarm`은 같은
    `did not warm up`으로 실패한다(V42, 11.8절에서 다시 돌려 확인).
    (3) 54~104번 봉을 피드에 더한 뒤, 103번 봉 경계의 명시적 `rewarm`이 `ValueError(match="did not warm up")`(NaN 봉이 마지막 시드 봉의 51봉 앞이라
    앞 middle이 NaN)이고 (1, 1)에 머물며, 104번 봉 경계의 명시적 `rewarm`이 성공해 저장과 발행이 (2, 2)가 된다. 새 항목을 빼면 103번 봉 경계의
    `rewarm`이 이미 성공하므로 이 단언은 새 항목에 달려 있다.
    그러니 새 항목에 달린 것은 (1)의 메시지와 (3)의 103번 경계 실패이고, (2)는 서비스의 일반 동작을 보인다. 11.7절 전의 구현(이 문서의 앞 판이
    적은 것)은 `_candles(54)`로 (1)의 메시지를 `match="non-finite"`로만 보고 (2), (3)이 없어 새 항목을 fixture에서 빼도 통과했다(V42).
    실패한 `rewarm` 뒤 runner의 `poll`이 `RuntimeError`를 내고 다시 `rewarm`하지 않는 것(V42)과 제자리 정정 뒤의 틀린 성공(V35)은 서비스 결함이라
    이 시험이 고정하지 않는다(N11).
  - `first_decision_nan`(계획, 선택): 51봉의 깨끗한 시드 뒤 판단 봉(52번째) 종가가 NaN이면 `start`가 `ValueError(match="non-finite")`이고 아무것도 저장하지 않는다.
  - `other_ok`(계획, 선택): 4h 선언, 깨끗한 4h 이력으로 `start`한 값이 4h 배치의 마지막 값과 같고, 4h 봉이 닫히지 않는 1시간봉의 `poll`에서는 값이
    그대로, 4h 봉이 닫히는 `poll`에서는 다음 4h 배치 값으로 바뀐다.
- **K1 `test_series_lookup_is_exact_and_an_unknown_name_is_one_json_error`**(trading-plugins): `subprocess`로 `python -m trading_plugins.facts series "Bollinger Breakout"`을
  부르면 exit 0, stderr 빈 문자열, stdout이 항목 하나(`min_history` 51, `kind` `indicator`)인 JSON 목록이다. `series "Bollinger breakout"`이면 exit 1,
  stderr 빈 문자열, stdout이 `{"error": "unknown series: Bollinger breakout"}`다.
- **E3~E6**(backtest-service, 11.6절의 필수 계획, 작업 트리에 구현됨): 이름과 단언은 11.6절의 "구현 단계에 넘기는 계획" 표에 적었다. E3는 B6의
  catalog 이력, E4는 B8과 작은 registry의 0이 아닌 비용에서 요청과 체결, E5는 `explicit`에서 새 항목이 빠진 경우의 H5, E6는 `auto` 선언의 기록을
  본다. E4의 fixture는 진입 체결(02:00 UTC)과 청산 사이에 funding 경계가 없어 funding 정산이 없다. 그 몫은 E7이 맡는다.
- **E7 `test_all_mode_full_registry_with_reference_symbol_keeps_fills_and_costs(tmp_path, monkeypatch)`**(backtest-service, 11.7절의 필수 계획, 작업 트리에 구현됨):
  기본 registry 전체로 돈 `all` run의 주문 경로가 새 항목이 있든 없든 같음을 보인다. 기대값은 V41에서 관찰했다.
  - registry: `DEFAULT_REGISTRY`(94)와 작업 트리의 `_default_registry_without_breakout()`(93). `engine_module.DEFAULT_REGISTRY`와
    `evidence_sink_module.DEFAULT_REGISTRY`를 `monkeypatch`로 바꾼다.
  - 자료: `BTCUSDT` 1시간봉 `_breakout_history(210, 24)`(preload 210봉이 `EMA(period=200)`의 warm-up 200을 채우고, 평가 24봉)와 같은 시각의
    `ETHUSDT` 1시간봉(유한한 양수 가격, `high ≥ max(open, close)`, `low ≤ min(open, close)`). 새 도우미 `_ReferenceFeed(_Feed)`가 `ETHUSDT`의
    1시간봉과 그 1분봉(`_minute_candles`)도 내준다. `funding`은 `_Feed`의 `LookupError`를 이어받아 Engine이 fallback 비율을 쓰게 한다.
  - 전략: 새 도우미 `_FullRegistryManagedStrategy(_DeclaringPinStrategy)`. `DecisionIntent` 계약이고 기본 자금관리는 manual 정책(`MoneyManagementBase`,
    ATR(14)을 읽음)이다. 이 fixture가 해석하는 설정은 손절 배수(`atr_stop_multiple`) **2.0**, 보상 비율(`reward_risk`) **2.0**이다.
    `_DeclaringPinStrategy`는 manual 설정으로 1.5와 1.5를 선언하지만, 빠진 설정을 그 선언으로 채우는 `RunConfig._resolve_money_management`는
    `discover_strategies()`가 찾은 배포된 전략의 id로만 선언을 찾는다(`run_config.py` 410~439행, `declarations.py` `declared_money_management`
    41~45행). `strategy_id = "breakout-fixture"`는 배포된 id가 아니므로, 제출한 `{"mode": "manual"}`에는 `ManualMoneyManagementConfig`의
    기본값 2.0과 2.0이 채워진다(`run_config.py` 49~50행). Evidence의 `money_management_json`은 `resolved_config`에 2와 2를,
    `declared_by_strategy`에 1.5와 1.5를 함께 적는다(V46). 두 run이 같은 설정으로 돌므로 시험의 비교에는 영향이 없다. `_BASE` 봉에서
    `ENTER_LONG`, `_BASE + 8h` 봉에서 `EXIT`을 내므로 포지션이 2026-01-01 08:00 UTC funding 경계를 지난다. 관리자는 작업 트리의 `_breakout_manager`, broker는 작업 트리의 `_RequestRecordingBroker`이고 Engine을 직접 만든다(`_engine`은
    비용 0을 쓴다).
  - 설정: `indicator_mode = "all"`, `reference_symbol = "ETHUSDT"`, `strategy_id = "breakout-fixture"`, `end = _BASE + 24h`,
    `money_management = {"mode": "manual"}`, `cost_values`는 `futures_taker_fee_rate` 0.0004, `futures_entry_slippage_rate` 0.0005,
    `exit_slippage_rate` 0.0005, `funding_fallback_rate` 0.0001.
  - 단언: (1) `INDICATOR_DEFINITION` 행이 94와 93이고 새 키는 새 항목이 있는 run에만 있다. (2) broker 요청 목록이 비어 있지 않고 `repr`로 같다.
    (3) 체결 목록이 `repr`로 같고(가격, 수량, 수수료 포함) 모든 체결 수수료가 0이 아니다. (4) `TRADE` 행이 `run_id`와 `backtest_run_id` 밖에서 같고
    `slippage`가 0보다 크며 `funding_cost`가 0이 아니다. (5) `FUNDING_SETTLEMENT` 행이 정확히 하나이고 `rate_source`가 `fallback`이며 두 run에서
    같다. (6) E1 (4)처럼 해시 표 중 `BACKTEST_RUN_LOCAL`, `INDICATOR_DEFINITION`, `INDICATOR_SNAPSHOT`, `TRADE_FEATURE_SNAPSHOT`, `INTEGRITY_CHECK`를 뺀
    모든 표의 행이 같다. (7) `r_multiples`가 같다. (8) 두 run의 `integrity_status`가 같고 `INTEGRITY_CHECK`의 검사별 `passed`가 같다. 이 fixture에서는
    둘 다 `diagnostic_only`(기존 출처 계약 검사의 `ohlcv_origin_contract_mismatch`, N12)이므로 `passed`를 요구하지 않는다.
  - 덮는 경로: S3a의 `all` 선택과 짝 계열(기준 심볼 있음), `step_open`의 체결과 funding 정산, `step_close`의 `analyze`(전체 mapping)와 `DecisionIntent`
    진입의 `_managed_signal`(스칼라 입력), S3d의 거래 기록.
- **E8 `test_a_run_without_a_trade_records_the_new_entry_without_trade_features(tmp_path)`**(backtest-service, 11.7절의 필수 계획, 작업 트리에 구현됨): 새 도우미
  `_SilentBreakoutStrategy(_BreakoutDeclaringStrategy)`(EMA(9)와 새 항목을 선언하고, 받은 mapping을 기록하며 늘 `None`을 돌려줌)로 `auto`,
  `_breakout_history(55, 4)`의 run을 돈다. `TRADE`와 `TRADE_FEATURE_SNAPSHOT`이 각각 0행이고, 새 키의 `INDICATOR_SNAPSHOT`이 4행이며 그 값이
  `compute_vectorized(preload[-51:] + evaluation)`의 평가 봉 값과 같고, 전략이 네 봉 모두 새 키를 받으며, `integrity_status`가 `passed`다(V44).
  S3d의 "거래 없는 run" 경로를 새 항목으로 단언한다. 지금까지 그 경로에 맞춘 `test_multi_timeframe_series_aligns_without_future_values_and_records_its_source`는
  거래가 없지만 `TRADE_FEATURE_SNAPSHOT` 행 수를 단언하지 않는다.

## 7. 하지 않는 것

| # | 하지 않는 것 | 이유 |
|---|---|---|
| N1 | 전략 작성, 능력 변경(`series.history_depth` 등), 2배 밴드, 회귀선 계열 | issue #65의 범위 밖(#69, #66, #67, #68). |
| N2 | `scripts/research/orange/`와 `docs/research/` 변경 | OBJECTIVE. 대조 시험 파일 하나만 `scripts/research/tests/`에 더한다. |
| N3 | `BollingerBandsState`가 NaN 창에서 앞 값을 돌려주는 동작(V2) 고치기 | 기존 등록 항목의 동작이 바뀐다(H1). 기록만 하고 고칠지는 별도 issue의 몫이다. |
| N4 | `docs/fullspec/A1_indicator_inventory.md`와 `indicator_reference/__init__.py` docstring의 "93 systems" 고치기 | 이 변경 전부터 어긋난 과거 기록이며 시험이 읽지 않는다. |
| N5 | `facts.py`, `capabilities.py`, 엔진, signal-service, 카탈로그, Evidence 스키마의 **제품 코드** 변경 | 새 항목은 기존 경로로 노출된다(S3a, S3b, S4). 그 서비스들에는 시험만 더한다(D21). |
| N6 | 연구 결과와 엔진 결과의 거래 단위 대조 | 시작 봉이 다른 두 계산의 값 사이에는 오차 한계가 없고(같은 값을 낼 수도 있지만 보장되지 않는다), 추세가 다를 수 있다(D22, 표준 §3.13의 이력 의존 문단). 그 대조는 전략을 만든 뒤 `verify-strategy`의 몫이다(#69). |
| N7 | 데이터베이스 접근 | 모든 새 시험(계획 시험 포함)은 합성 자료만 쓰고, 시험용 메모리 catalog와 `tmp_path`의 SQLite를 쓴다. 8.1절이 실제 catalog 저장에 맞춘 기존 통합 시험은 사정이 다르다: dev 데이터베이스 `backtest_db`의 `public` schema에 행을 쓰고 지우지 않는다(11.7절 정정 6-4). |
| N8 | 새 상태에 NaN과 무한대 입력 검사 더하기 | 배치 경로, 연구 코드와 달라진다(D8). 소비자의 기존 검사가 멈춘다. |
| N9 | dev 카탈로그에 이미 있는 `all` run 세기 | 이 단계는 데이터베이스를 읽지 않는다. 저장된 run은 고쳐 쓰이지 않으므로 보존 요구에 영향이 없다(0.2절). |
| N10 | 다른 지표에 대한 서비스 경로 시험 더하기 | G1과 E2는 새 항목만 본다. 일반 경로 자체는 바뀌지 않는다. |
| N11 | signal-service의 실패한 갱신 처리 고치기(GitHub issue #100으로 등록됨) | `_process`가 유한성 검사 전에 봉을 붙이고 상태를 갱신하므로, 같은 경계의 재시도가 상태를 거듭 바꾸고 피드가 나쁜 봉을 제자리에서 고치면 틀린 값으로 성공할 수 있다(V35). 실패한 갱신을 버리거나 세션을 멈추는 것은 모든 지표에 걸친 **서비스 변경**이며 이 issue의 범위(제품 코드는 core-lib 두 파일) 밖이다. 별도 issue와 설계로 넘긴다. 실패한 자동 `rewarm`이 `_last_close`를 None으로 남겨, runner가 그 뒤 `poll`마다 `RuntimeError`를 기록할 뿐 다시 `rewarm`하지 않아 나쁜 봉이 창을 벗어나도 스스로 회복하지 못하는 것(V42)도 여기에 든다. |
| N12 | 출처 계약 검사가 OHLCV 출처 행을 시간대만으로 묶는 것 고치기 | `evidence_sink.py` 1081~1099행이 계약을 `contracts[row_timeframe]`에 담으므로, 나중에 기록된 같은 시간대의 기준 심볼 행이 전략 심볼 행을 덮어쓴다. 기준 심볼이 전략 시간대와 같은 시간대로 기록되는 run(기본 registry의 `all`에서 BETA, CORREL)은 기준 심볼의 warm-up이 짧으면 `ohlcv_origin_contract_mismatch`로 `evidence_complete`가 실패해 `diagnostic_only`가 된다(V41에서 관찰). 새 항목이 있든 없든 같은 기존 동작이고 Evidence 감사 코드의 변경이라 이 issue의 범위 밖이다. 별도 issue로 넘긴다. E7은 이 때문에 두 run의 integrity 결과가 같음만 단언한다. |

## 8. 시험 계획

### 8.1 경로와 분기별 시험

"상태" 열의 `new`와 `existing`은 구현된 시험(HEAD `27e633e`), `working tree`는 11.6절과 11.7절이 계획해 작업 트리에 구현된 시험(커밋 전, T11d,
E2 `overflow`, E3~E8, G1 `retry_after_nan`과 그 11.7절 변경, G1 `unchanged`의 발행 비교)이다. `planned optional`은 아직 없는 11.6절의 선택
계획이다. 11.8절의 판에서 `planned required`인 시험은 없다. `rejected`는 시험하지 않기로 하고 이유를 적은 경로다.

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
| S3a `auto`, 새 항목 해석 안 됨 | E1 둘째 부분 | new | 정규화 Evidence 바이트, `evidence_hash`, 시험용 catalog의 run 메타 payload와 `run_id`를 뺀 요약 payload, `period_returns`, `RunResult`의 `metrics`, `decision`, `r_multiples`, `integrity_status`가 같음(H5). run마다 새 시험용 catalog라 두 run의 결정성 결과가 같은 조건이다. |
| S3b 새 항목을 선언하지 않는 전략 | G1 `unchanged` | new, working tree(발행 비교) | 저장 신호와 발행 신호가 registry에 새 항목이 있든 없든 같음(H5). |
| S3b 저장과 발행의 조건 | `test_finalized_candle_uses_core_incremental_state_and_adaptee_contract`(643행), `test_duplicate_sink_result_does_not_publish_to_queue`(1103행), G1 `unchanged` | existing, working tree | `sink.store`가 참이고 queue가 있으면 발행, `store`가 거짓(중복)이면 발행 없음. 일반 경로. |
| S3a `explicit` 선택 | E2 `ok` | new | 정의 행 `enabled_reason = "explicit"`, 스냅샷 값이 배치와 같음. |
| S3a `all` 선택 | E1 첫째 부분 | new | B1~B7만 다르고 나머지는 같음(H4). run마다 새 시험용 catalog라 두 run의 결정성 결과가 같은 조건이다(B7). |
| S3a warm-up 부족 | E2 `short`, `test_indicator_mode_changes_selection_and_longest_history_owns_warmup`(`match="requires 21"`, `test_engine_and_harness.py` 2289행) | new, existing | `insufficient warm-up history ... requires 51, got 50`. |
| S3a 비유한 OHLCV 거부 | E2 `nan` | new | `canonical JSON does not support non-finite numbers`, preload 전. |
| S3a 실행 시간대 preload와 `warmed_up` 참 | E1, E2 `ok`, T10 a | new | run 성공. |
| S3a 실행 시간대 `did not warm up` | T10 b, c, d(상태 결과) | new | Engine에서는 유한한 51봉 이상이 보장되어 닿지 않는다(V25). 상태가 어떤 입력에서 거짓이 되는지는 T10이 고정한다. |
| S3a 다른 시간대 preload(`seed[:-1]`, `update`, 유한성, `warmed_up`) | T10 f, g(상태 결과), T8a, `test_multi_timeframe_series_aligns_without_future_values_and_records_its_source` | new, existing | 상태 결과는 T10, 이어지는 값은 T8a, Engine의 일반 경로는 기존 시험(`EMA(period=9)`@4h). NaN 거부는 Engine에서 닿지 않는다(V25). |
| S3a 평가 봉 갱신과 유한성 검사(지원 수치 범위 안) | E1, E2 `ok`, `test_engine_accepts_a_standard_undefined_indicator_output_and_records_null` | new, existing | 지원 수치 범위 안의 입력에서 다섯 값 유한. 일반 거부 규칙은 기존 시험이 `_assert_finite_indicator`를 직접 부르며 본다. 범위 밖은 아래 두 행. |
| S3a 범위 밖, 비유한 계산 결과(0.4절 b) | E2 `overflow` | working tree | 유한한 종가 `5e306` 규모의 preload가 출처 기록과 preload를 지나 첫 평가 봉의 `_update_indicators`에서 `indicator Bollinger Breakout(multiplier=1.0,period=50) emitted a non-finite value`(V39). |
| S3a 범위 밖, 유한하지만 틀린 값(0.4절 a) | 없음 | rejected | 지원 수치 범위 밖의 틀린 값을 기대값으로 고정하게 된다. 관찰만 기록한다(V39: `1e155`, `2e155` 교대 preload의 run이 폭 0인 밴드로 끝까지 돈다). |
| S3a 범위 밖, 맞는 유한값(0.4절 c) | 없음 | rejected | 약속 밖의 입력이라 값을 고정하지 않는다. 관찰만 기록한다(V47: 상수 `2**500` 계열의 밴드가 종가와 같다). |
| S3a 평가 봉 종가가 약 `9.22e10`을 넘는 경우 | 없음 | rejected | 새 항목과 무관한 기존 Engine 경로이며 지원 수치 범위 밖의 평가 봉이다. 관찰만 기록한다. run은 예외로 실패하지만(늦어도 그 mark를 담은 POSITION 행이 기록될 때), 예외의 종류와 자리는 종가의 크기와 열린 포지션에 따라 다르고 관찰한 경우에는 같은 봉의 high에도 따랐다. 관찰한 경우만 적으며 크기 구간의 규칙이 아니다. 포지션이 없는 봉: `1e11`과 `1e19`는 그 봉의 `_mark_grid`가 POSITION 행을 바로 기록할 때의 `scale_decimal` `OverflowError`, `1e20`과 `1e30`은 mark를 만드는 줄의 `quantize_price` `decimal.InvalidOperation`(V36, V47). 포지션이 열린 봉: high가 `1e20` 이상이면 `_mark_grid`에 닿기 전에 `step_open`(진입 체결의 matcher나 `walk_triggers`)의 `decimal.InvalidOperation`이다. high가 그보다 작으면 수량 10에서는 크기 변환 전의 `decimal.InvalidOperation`(종가 `1e19`는 `position_value`나 `_track_excursions`, 종가와 high `9.99e19`는 `update_price`)이거나 PORTFOLIO_PNL 기록의 `OverflowError`(`1e11`, `1e15`, `1e18`)이고, 수량 0.01에서는 PORTFOLIO_PNL 기록의 `OverflowError`(`1e15`, `1e18`, `1e19`, `9.99e19`)이거나, `1e11`에서 `_mark_grid`가 끝까지 돌고 run이 이어지다가 보류한 POSITION 행을 기록하는 거래 마감(청산 체결의 `step_open`이나 `finalize`의 END_OF_DATA 청산)의 `OverflowError`다(0.4절, V50). |
| S3a 평가 봉의 순서(`step_open`, `_update_indicators`, `_mark_grid`, `analyze`) | `test_hashed_evidence_content_is_pinned_to_its_schema_version`(`test_engine_and_harness.py` 3889행), E1 (4) | existing, new | 바뀌지 않는 일반 순서다. `_mark_grid`를 `_update_indicators`보다 앞으로 옮기면 포지션이 열린 봉에서 `_track_excursions`가 앞 봉의 지표 mapping을 복사해 `TRADE_FEATURE_SNAPSHOT`의 `mae`, `mfe` 행이 바뀌고, backtest-service 시험 가운데 Evidence 해시를 고정한 이 기존 시험 하나만 실패한다(V48). E1 (4)는 새 항목이 POSITION과 PORTFOLIO_PNL을 포함한 해시 표를 바꾸지 않음을 보일 뿐 순서는 보지 않는다. E2 `overflow`는 평가 봉 종가가 평범해 `_mark_grid`가 어느 순서에서도 실패하지 않으므로 이 순서를 잡지 못한다(V48에서 통과). 나머지 순서(`step_open`과 `analyze`의 자리)를 잡는 시험은 이 판이 확인하지 않았다. `_mark_grid` 안의 다섯 단계 순서(S3a 그림, 0.4절)도 이 변경이 바꾸지 않는 기존 코드이며, 그 순서 자체를 잡는 시험은 확인하지 않았다(11.10절). |
| S3a 다른 시간대 재사용과 전진 | `test_multi_timeframe_series_aligns_without_future_values_and_records_its_source`, T9 | existing, new | 일반 경로는 기존 시험. 재사용되는 dict가 뒤의 `update`로 바뀌지 않음은 T9. |
| S3a 스냅샷, 정의, 거래 특징 기록 | E1 | new | B3, B4(`snapshot_seq`의 정확한 번호 포함), B5. |
| S3a Evidence 해시와 카탈로그 기록 | E1 | new | `all`에서는 해시가 바뀌고, 두 run의 결정성 결과가 같은 E1의 조건(run마다 새 시험용 catalog)에서 요약 payload는 `run_id`를 뺀 뒤 `evidence_hash` 키만 다름(그 값은 `backtest_run.evidence_hash`에 저장되고 `backtest_summary`에는 그 열이 없음, B7). `deterministic` 행이 그 해시를 적음(B6). |
| S3d 결정성 결과가 다른 두 run의 요약 | `test_deterministic_check_fails_on_catalog_config_or_previous_hash_mismatch`(2117행) | existing | 실패한 run은 `diagnostic_only`. 결정성 결과가 다른 두 run의 요약은 `integrity_failed_json`이 늘 다르고, `integrity_passed`와 `integrity_status`는 결정성 검사를 통과한 run이 다른 다섯 검사도 모두 통과할 때만 다르다(V40). 두 run이 `evidence_complete`에서 함께 실패하면 둘 다 `diagnostic_only`라 integrity 세 필드 가운데 `integrity_failed_json`만 다르다(V45). 저장되는 `backtest_summary` 행도 같은 열에서 다르다(V49). 기존 규칙의 결과라 새 시험을 두지 않는다(0.2절의 "요약의 integrity 세 필드" 표, B7). |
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
| S5 연구 대조 일치 | R1(7개, `constant` 포함) | new | 모든 입력, 경로, index, 키에서 같음. |
| S5 불일치 출구 | 인수 파괴 M5, M6 | 7단계 | M5: R1 `integer-ties`가 두 경로 모두 index 60, 키 `trend`(기대 1.0, 실제 0.0)로 실패. M6: R1 `nan-close`가 index 150, 키 `trend`(기대 −1.0, 실제 0.0)로 실패(V31). |
| S5 입력의 내용 | R2 | new | 돌파 두 부호, 두 부호의 같은 값 유지, NaN 창의 추세 유지. |
| F1a(앞 추세 0, +1, −1) | T2(1, 2), T5(4~7), T12(새로 계산한 쪽 index 49), T15(49), R1 `nan-close`(150~200) | new | 0, +1, −1 유지. |
| F1b | T2(4, 5), T4(50), T8b(1) | new | +1. |
| F1c | T2(7, 8), T5(8), T8b(2), T15(50, 반올림 잔차) | new | −1. |
| F1d | T2(3), T3(3) | new | 0 유지. |
| F1e(+1과 −1) | T2(6, 9), T3(9), T12(처음부터, +1 유지), R1 `integer-ties` | new | 정해진 값 유지. |
| F2a(앞 종가가 앞 upper보다 엄격하게 아래) | T3(6), R1 | new | +1. |
| F2a-eq | T2(4), T4(50), T5(3), T15(50, 폭 0인 밴드) | new | +1. |
| F2b(엄격) | T2(6), R1 | new | −1. |
| F2b-eq | T3(4), T5(8) | new | −1. |
| F2c-1 같음(엄격 비교) | T2(3), T8b(1, 2) | new | 0. |
| F2c-1 미만 | T2(7, 8) | new | 0. T2(6)도 F2c-1을 지나지만 이어서 F2b로 −1이 된다. |
| F2c-2(결과를 정함) | T4(51), T3(7), T15(51) | new | 0. 결과를 정하지 않는 경우는 T2(5). |
| F2c-3 | T2(1, 2), T5(4~7), R1 `nan-close` | new | 0. |
| F2c-4 같음(엄격 비교) | T2(3), T3(3), T8b(1, 2) | new | 0. |
| F2c-4 초과 | T2(9), T3(7) | new | 0. T2(8)은 F2c-5에서 끝나 F2c-4에 닿지 않는다. |
| F2c-5(결과를 정함) | T2(7) | new | 0. |
| F3a | T2, T4, T5(index 0), T8b(index 0, 밴드가 유한한데도 판정 0) | new | 0과 0. index −1을 읽지 않음의 돌파 쪽은 코드 읽기(I2). |
| F3b | T2~T5 index 1 이상 | new | 표대로. |
| F3e | T7b | new | `[]`. |
| F4a, F4b | T2~T5, T14(F4b 무한대) | new | 표대로. |
| F4c | T2(index 0), T6b(`length` 0과 1), T6d | new, planned optional | 0과 0. 빈 재seed 뒤 따로 부른 `update`는 새 상태의 첫 `update`와 같다(T6d). |
| F4d | T8a, G1 `ok` | new | 배치와 같음. |
| F4e | T4(50봉), T5(4~7), T10 b, c, d, f, g | new | 거짓. |
| F4f | T4(51봉), T10 a, e, T14 | new | 참. |
| F5 backtest `all` | E1, E3, E4, E7 | new, working tree | B1~B8만 바뀜. E7은 전체 registry와 기준 심볼에서. |
| F5 backtest `auto`, 선언 없음 | E1 둘째 부분 | new | H5. |
| F5 backtest `auto`, 선언 있음 | E6, E8 | working tree | 정의 행 `enabled_reason = "auto"`, 스냅샷이 같은 첫 봉부터의 배치와 같음, 전략이 매 봉 키를 받음. E8은 거래 없는 run. 정책의 선언은 전략의 선언과 같은 목록으로 해석된다(`engine.py` 449~452행). |
| F5 backtest `explicit`, 새 항목 포함 | E2 `ok` | new | 정의 행 `enabled_reason = "explicit"`, 스냅샷이 배치와 같음. |
| F5 backtest `explicit`, 새 항목 없음 | E5 | working tree | H5. |
| F5 backtest `explicit` 거부 | `test_explicit_indicator_mode_rejects_missing_strategy_requirement`(2453행) | existing | 기록 전 `ValueError`. 일반 가드. |
| F5 signal-service 전달 | G1 `ok`, `crossing` | new | 다섯 값이 `analyze`에 닿음. 저장과 발행의 조건은 위 S3b 행. |
| F5 signal-service 선언 없음 | G1 `unchanged`(저장과 발행) | new, working tree | 같음. |
| F5 정책이 새 항목을 읽지 않음(NOPOL) | E1~E8, G1 | new, working tree | 위 행들의 결과. 배포된 정책은 모두 이 갈래다. |
| F5 정책이 새 항목을 선언, 그 봉에 진입 요청 없음(GO) | E6(같은 해석 목록), G1 `ok` | working tree, new | 정책 단계가 돌지 않으므로 위 행들의 결과와 같다. 정책이 선언한 경우만의 시험은 두지 않는다(일반 경로, 배포된 정책이 없음). |
| F5 backtest, 정책이 새 항목을 선언하고 진입 요청(PREJB) | `test_a_declared_policy_input_that_is_missing_is_refused_by_name`(3301행), `test_a_policy_rejection_still_blocks_only_that_entry`(3033행) | existing | 3301은 스칼라가 아닌 입력이 `MoneyManagementError("... requires current <label>")`가 됨을, 3033은 정책이 있을 때 그 오류가 `CANDIDATE_EVENT`(`money_management_rejected`)로 기록되고 run이 계속됨을 본다. 같은 타입 검사(`engine.py` 1255~1258행)이며 새 정책을 만들지 않으므로 일반 시험으로 맞춘다(V43). |
| F5 signal-service, 정책이 새 항목을 선언하고 진입 요청(PREJS) | 없음 | rejected | `_materialize_decision`의 기존 스칼라 검사(`service.py` 612~614행)이며 배포된 정책 가운데 dict 값 series를 선언하는 것이 없고 이 변경은 정책을 만들지 않는다. 결과(`_last_close`를 옮긴 뒤의 `ValueError`, 저장과 발행 없음)는 V43에 코드로 적었다. |
| seed 되돌리기 | T6a, T6b, T6c, T16 | new, planned optional | 새 상태와 같음. T16은 내부 필드까지(I1). |
| 돌려준 값의 독립성 | T9 | new | 서로 영향 없음. |
| 미래 봉 불사용 | `test_truncating_the_future_does_not_change_the_present` | existing(자동 포함) | 잘라도 마지막 값이 같다. |
| 밴드 식의 외부 대조 | `test_values_match_an_outside_implementation`(3개), `test_every_registered_output_is_covered_by_the_outside_comparison` | existing(자동 포함, C3로 값 추가) | 5.3절 값과 `rel=1e-9`. 다섯 키 모두 비교 표 셋 중 하나에 있음. |
| S2a supplied `decision_time`과 대체 시각의 구분 | T11d, `test_batch_computes_only_selected_registered_specs`(232행) | working tree, existing | supplied 시각으로 성공, 순서가 어긋난 목록은 대체 시각에서 거부. |
| S2b 두 매개변수가 함께 틀림 | 없음 | rejected | 알리는 순서(배치는 multiplier, 상태는 period)는 계약이 아니다(V28). |
| S2b multiplier NaN, +∞ | 없음 | rejected | 전제 조건 위반이며 기존 가드와 같은 동작이다(D23). |
| S3a `all`과 짝 계열, `reference_symbol` 없음 | `test_indicator_mode_changes_selection_and_longest_history_owns_warmup`(2294행) | existing | 기록 전 `ValueError`. |
| S3a `all`과 짝 계열, `reference_symbol` 있음(전체 registry) | E7 | working tree | 정의 94와 93, broker 요청, 체결(가격, 수량, 수수료), `TRADE` 행, 시리즈 기록 밖의 해시 표, `r_multiples`가 같음. 두 run의 integrity 결과가 같음(이 fixture에서는 둘 다 `diagnostic_only`, N12). |
| S3a `step_open`의 funding 정산(fallback 비율) | E7 | working tree | `FUNDING_SETTLEMENT` 정확히 1행, `rate_source = "fallback"`, 두 run에서 같고 `TRADE.funding_cost`가 0이 아님. |
| S3a `DecisionIntent` 진입의 `_managed_signal`(스칼라 입력) | E7 | working tree | manual 정책이 ATR(14)을 읽어 진입하고(이 fixture의 설정은 손절 배수 2.0, 보상 비율 2.0, V46), 요청과 체결이 새 항목이 있든 없든 같음. |
| S3a 결정성 이력(F6) | E3, `test_engine_hash_parity_uses_different_catalog_run_ids`(1680행), `test_same_config_with_different_source_is_not_a_determinism_target`(1715행), `test_different_evidence_schema_is_not_a_determinism_target`(1756행), `test_deterministic_check_fails_on_catalog_config_or_previous_hash_mismatch`(2117행) | working tree, existing | E3: 한 catalog에서 옛 hash 두 run, 새 hash 두 run이 `no_prior_config_run`, `matched`, `no_prior_config_run`, `matched`이고 모두 통과(B6). F6의 나머지 갈래는 기존 시험: `matched`와 `no_prior_config_run`(1680), `source_changed`(1715), `evidence_schema_changed`(1756), `mismatched`와 catalog config 불일치의 실패(2117). |
| S3a 전략 입력과 주문(작은 registry, 0이 아닌 비용) | E4 | working tree | broker 요청과 체결, `r_multiples`가 같고 각 봉의 `analyze` 입력은 새 키 밖이 같음(B8). funding 경계는 지나지 않는다. |
| S3a 다른 시간대의 새 항목 | T8a, T9, T10 f, g, 기존 EMA 4h 시험 | new, existing | 일반 경로는 바뀌지 않는다. 새 항목 고유의 여러 봉 전진과 짧은 preload의 통합 시험은 rejected(11.6절). |
| S3d 거래 특징 | E1 (8), (11) | new | 진입, 청산, mae, mfe 네 행에 새 키, 값이 배치와 같음. |
| S3d 거래 없는 run | E8 | working tree | `TRADE` 0행, `TRADE_FEATURE_SNAPSHOT` 0행, 새 키 스냅샷 4행. 지금까지 맞춘 `test_multi_timeframe_series_aligns_without_future_values_and_records_its_source`는 거래가 없는 run이지만 거래 특징 행 수를 단언하지 않는다(V44). |
| S3d 마감과 실제 catalog 저장 | E1 (3), `test_catalog_issues_run_id_then_records_prereg_and_evaluated_metadata`, `test_vessel_e2e_writes_evidence_and_real_catalog_with_hash_parity`(`test_integration_postgres_adapters.py` 369행, 1215행) | new, existing | E1은 시험용 catalog의 payload를 본다. 두 기존 통합 시험은 dev 데이터베이스 `backtest_db`에 쓰기 연결(`_connect_writer`, 274~282행)로 `BacktestCatalogStore`를 써서, SQL이 이름을 박아 둔 `public.backtest_run`, `public.backtest_prereg`, `public.backtest_summary`의 실제 행과 `backtest_run.evidence_hash` 저장을 본다. 일회용 schema가 아니며 그 파일에는 행을 지우는 문장(DELETE, TRUNCATE, DROP)이 없어 쓴 행이 남는다. 이 시험들은 `-m integration`을 명시해 돌릴 때만 개발 DB의 `public`에 쓴다. 저장소 루트의 QA 실행(`pytest services -q`)에서는 `services/conftest.py`의 `pytest_collection_modifyitems`가 `-m integration`을 명시하지 않은 실행의 `integration` 표시 시험을 모두 skip으로 만든다(루트에서 16건 모두 skip됨을 관리자가 확인했다). 그래서 #65의 QA는 이 시험이 단언하는 실제 저장 동작을 실행하지 않으며, 그 저장 경로는 E1 (3)의 시험용 catalog 시험이 payload 수준에서 보인다(11.7절 정정 6-4). |
| S3b 판단 봉이 나쁜 시작 | G1 `first_decision_nan` | planned optional | `non-finite`, 저장 없음. |
| S3b 다른 시간대 성공과 전진 | G1 `other_ok`, `test_live_multi_timeframe_alignment_uses_the_same_resolved_key` | planned optional, existing | 4h 봉이 닫힐 때만 값이 바뀜. |
| S3b 비유한 `poll` 뒤의 재시도 | G1 `retry_after_nan` | working tree(11.7절 변경 포함) | 두 `poll`이 `indicator Bollinger Breakout(multiplier=1.0,period=50) emitted a non-finite value`(새 항목을 빼면 실패하도록 identifier까지 맞춤), 다음 봉에서 `SignalStateRecoveryRequired`, 저장과 발행이 (1, 1)에 머묾(D8). |
| S3b 시드에 NaN이 있는 `rewarm`의 실패 | G1 `retry_after_nan`(6.4절의 (2), (3)) | working tree | 53번 봉 경계와 103번 봉 경계의 `rewarm`이 `did not warm up`, (1, 1)에 머묾. 53번 경계의 실패는 새 항목이 없어도 같고, 새 항목에 달린 것은 103번 경계의 실패다(V42). |
| S3b NaN 봉이 시드 창을 벗어난 뒤의 명시적 `rewarm` | G1 `retry_after_nan`(6.4절의 (3)) | working tree | 104번 봉 경계의 `rewarm`이 성공하고 (2, 2). |
| S3b 실패한 `rewarm` 뒤 runner의 `poll` | 없음 | rejected | `RuntimeError("signal generation session has no processed candle")`를 내고 runner가 다시 `rewarm`하지 않는 서비스 결함(V42, N11). 시험으로 고정하지 않는다. |
| S3b 새 봉 없음, gap, 미처리 둘 이상, `rewarm` | `test_missing_candle_is_reported_in_result_and_log`(1116행), `test_poll_reports_missing_expected_candle_without_filling_it`(1133행), `test_poll_marks_multi_candle_backlog_as_recoverable_state`(1028행), `test_runner_rewarms_multi_candle_backlog_and_resumes_signals`(1039행), `test_runner.py::test_unrelated_poll_error_does_not_trigger_indicator_rewarm`(168행) | existing | 일반 경로. |
| S3b 제자리 정정 뒤 재시도의 틀린 성공 | 없음 | rejected | 서비스 결함(V35, N11). 시험으로 고정하지 않는다. |
| S3c 생성자 가드 | T7a | new | 세 가지 거부. |
| S3c 상수 계열과 배수, 기본값 | T15, T18, T19 | new | 표 K, 두 경로 같음, 기본값 같음. |
| F2 NaN 피연산자별 경로 | 없음 | rejected | 어느 피연산자가 NaN이든 결과가 0.0이고 비교 순서는 요구가 아니다. F2c-3이 경로 전체를 본다. |
| I2 음수 index 읽기 없음 | T17 | planned optional | 계측한 `Sequence`가 예외 없이 끝남. |
| I3 deviation만 NaN인 경우 | 없음 | 불변식 | 두 primitive가 같은 조건에서 NaN이라 도달할 수 없다(인수 기록 X25). |
| S4 이름 없는 `series`와 그 밖의 예외 | Q7, `test_series_match_both_registries_entry_for_entry` | existing, 명령 | Q7은 CLI 출력 한 줄에서 새 항목의 직렬화만 지운 바이트가 `main`의 출력과 같음을 본다(키 순서와 구분자 포함, 11.7절에서 고침). 기존 시험은 `facts.series()`의 Python 목록을 registry와 견준다. `fact lookup failed` 경로는 일반 경로이며 바뀌지 않는다. |
| 보존 H1~H6 | Q1, Q7, Q9, Q10, Q11, E1, E3, E4, E5, E7, G1 `unchanged` | existing, new, working tree, 명령 | 0.3절. |

### 8.2 시험 수

"HEAD `27e633e`"은 2026-12-09에, "작업 트리"는 2026-12-14에 11.7절의 필수 계획 시험이 구현된 작업 트리에서 `pytest --collect-only`로 모은
수다(11.8절에서 다시 모음). "계획 뒤"는 11.7절의 필수 계획을 더한 수이며, 그 계획이 모두 작업 트리에 구현되어 "작업 트리"와 같다. 선택 시험은
괄호 안에 따로 적는다. 5단계 QA가 실제 실행으로 확인한다.

| 명령 | 변경 전(`main`) | HEAD `27e633e` | 작업 트리 | 계획 뒤(필수) | 차이의 내역 |
|---|---|---|---|---|---|
| `.venv/bin/python -m pytest services/core-lib/tests -q` | 1615 | 1666 | 1667 | 1667(선택 T6d, T16, T17까지 1670) | HEAD의 51: 자동 포함 10(random parity 4, 평탄 parity 1, warm-up 1, 외부 대조 3, 미래 봉 1)과 C7의 41(T1~T5 5, T6a 1, T6b 5, T6c 1, T7a 4, T7b 1, T8a 3, T8b 1, T9 1, T10 7, T11a 3, T11b 1, T11c 1, T12 1, T13 1, T14 1, T15 1, T18 2, T19 1). 작업 트리: T11d 1. 숫자를 바꾼 세 시험은 수가 늘지 않는다. |
| `.venv/bin/python -m pytest scripts/research/tests -q` | 69 | 77 | 77 | 77 | R1 7과 R2 1. |
| backtest-service의 새 시험(`.venv/bin/python -m pytest services/backtest-service/tests/test_engine_and_harness.py -q -k "bollinger or registering_an_indicator or all_mode or new_entry"`) | 0 | 4(E1 1, E2 3) | 11(E3~E6 4, E2 `overflow` 1, E7 1, E8 1) | 11 | 이 selector는 작업 트리에서 E1, E2 넷(`ok`, `nan`, `short`, `overflow`), E3~E8의 11개만 모으고 다른 시험은 모으지 않는다(`--collect-only`의 "11/149 tests collected (138 deselected)", V44). E7은 `all_mode`, E8은 `new_entry`, E2 `overflow`는 `bollinger`로 모인다. 11.7절의 판이 적은 작업 트리의 8은 11.7절의 계획 시험을 더하기 전의 수였다(11.8절 지적 f). 지금까지 적은 `-k "bollinger or registering_an_indicator"`는 E3~E6을 빠뜨린다(11.7절 정정 6-3). |
| signal-service의 G1(`-k test_live_bollinger_breakout_start_and_poll_paths`) | 0 | 9 | 10(`retry_after_nan`) | 10 | `retry_after_nan`의 변경과 `unchanged`의 발행 비교는 수를 늘리지 않는다. 선택 `first_decision_nan`, `other_ok`까지 12. |
| trading-plugins의 K1 | 0 | 1 | 1 | 1 | |
| `.venv/bin/python -m trading_plugins.facts series` | 154 항목, 지표 93 | 155 항목, 지표 94 | 같음 | 같음 | 새 항목 1. |

### 8.3 인수 시험(7단계)용 파괴와 검출

"잡는 시험" 열은 **인수 시험 기록**(`docs/acceptance-issue-65.md`, HEAD `e364b41`에서 수행, 후속 시험 추가 전)이 관찰한 결과다. 이 판까지 남아 있던
설계의 예측 가운데 기록과 다른 것은 "설계 예측과의 차이" 열에 적는다. 계획 시험(11.6절)이 더해지면 7단계가 그 시험으로 같은 파괴를 다시 확인한다.

| # | 파괴 | 잡는 시험(인수 기록) | 설계 예측과의 차이 |
|---|---|---|---|
| M1 | `previous_close <= previous_upper`를 `<`로 | T2, T4, T5, T15, R1[constant], G1[crossing] | 예측의 T12는 통과했다. "R1은 잡지 못한다"는 R1 `constant`가 더해져 틀리게 되었다. |
| M2 | `previous_close >= previous_lower`를 `>`로 | T3, T5 | 같음 |
| M3 | `close > upper`를 `>=`로 | T2, T3, T6a, T8b | T6a가 더해졌다. parity는 두 경로가 같은 함수를 공유해 잡지 못한다(D11). |
| M4 | `close < lower`를 `<=`로 | T2, T3, T6a, T8b | T6a가 더해졌다. |
| M5 | `_bollinger_trend`에서 같은 값일 때 0.0 | T2, T3, T6a, T12, T15, R1[integer-ties], R1[constant] | S5 불일치 출구의 지정 파괴(R1 `integer-ties` index 60, `trend`). |
| M6 | `_bollinger_trend`의 NaN 분기에서 0.0 | T5, R1[nan-close] | 같음. S5 불일치 출구의 지정 파괴(index 150, `trend`). |
| M7 | 배치 경로가 앞 봉 밴드 대신 이 봉의 밴드로 돌파를 판정 | T2, T3, T14, T15, parity random 넷, R1 여섯 | T4는 예측대로 잡지 못한다. |
| M8 | 상태와 spec의 `min_history`를 모두 50으로 | T1, T11a, parity warm-up, `test_warmed_up_state_agrees_with_declared_min_history`, E2, G1, K1 | 예측보다 많다. |
| M9 | spec의 `min_history`만 50으로 | T1, T11a, parity warm-up, min_history 일치 시험 둘, E2, G1, K1 | 예측보다 많다. |
| M10a | `seed`가 `_value`를 되돌리지 않음 | T6a, T6b, T6c | 같음 |
| M10b | `seed`가 두 primitive를 모두 되돌리지 않음 | T6b[1, 2, 3], T6c | 같음 |
| M10c | `seed`가 `SmaState`만 되돌리지 않음 | T6c | 같음 |
| M10d | `seed`가 `StdevState`만 되돌리지 않음 | T6c | 예측의 T6b는 통과했다. |
| M11 | 상태가 `BollingerBandsState`를 감쌈 | T5, T10[c], T14, R1[nan-close], G1[seed_nan, poll_nan, other_nan] | 예측보다 많다. |
| M12 | spec의 매개변수를 `multiplier=2.0`으로 | core 25건, R1 일곱, E1, E2 셋, G1 아홉 | 예측보다 많다. |
| M13 | 시험 기준표에서 새 identifier를 지움 | registry 범위 시험 다섯 | 예측보다 많다. |
| M14 | 새 spec의 `category`를 `"systems"`로 | 다섯 묶음 모두 수집 단계 오류, T13이 문구를 고정 | 같음 |
| M15 | 위쪽 돌파의 앞 봉 조건을 지움 | T3, T4, T15, R1 일곱 | 예측의 T12는 통과했다. |
| M16 | 아래쪽 돌파의 앞 봉 조건을 지움 | T2, T8a[51], R1 여섯(constant 제외) | 같음 |
| M17 | `update`가 `_value` 자체를 돌려줌 | T9 | 같음 |
| M18 | `current`가 `_value` 자체를 돌려줌 | T9 | 같음 |
| M19 | populated `seed` 뒤 첫 `update`의 두 판정을 0.0으로 강제 | T8a[51, 58, 76], parity warm-up, E1, E2[ok], G1[ok, poll_nan, aged_nan, crossing] | 예측의 T6a~T6c는 통과했다. T6은 `seed` 직후의 `current()`만 보고 다음 `update`를 부르지 않는다. |
| M20 | 배치 경로가 index 0에서도 `[t − 1]`을 읽음 | T8b | 같음 |
| M21 | spec의 `min_history`를 201로 | T1, T11a, T11c, parity warm-up, min_history 일치 시험 둘, E1, E2, G1, K1 | 같음 |
| X22 | 상태가 밴드 폭에서 multiplier를 빼먹음 | 후속 조치 전에는 없음, 지금은 T18 | 인수 시험이 찾은 유효한 파괴, T18을 더해 닫았다. |
| X30 | 상태의 기본 period를 20으로 | 후속 조치 전에는 없음, 지금은 T19 | 인수 시험이 찾은 유효한 파괴, T19를 더해 닫았다. |
| X12, X25 | 상태의 period 가드 `<= 0`을 `< 0`으로, NaN 검사에서 `or isnan(deviation)`을 지움 | 없음 | 무효한 파괴(동작이 같다). X25는 불변식 I3이다. |

11.6절과 11.7절의 필수 계획 시험이 작업 트리에 더해졌으므로 7단계는 적어도 다음을 확인한다. T11d는 `compute_batch`의 대체 시각 확정 검사를 지우는 파괴를 잡아야 한다. E3~E8과
E2 `overflow`는 보존 경계와 경로를 보이는 시험이라 지표 계산 파괴로는 대부분 실패하지 않으므로, 새 항목의 등록을 지우는 파괴(X14)와
`snapshot_seq`나 `enabled_reason`처럼 새 항목이 들어가는 기록을 바꾸는 파괴에서 실패하는지로 확인한다. 11.7절 전의 G1 `retry_after_nan`은
`match="non-finite"`만 보아 새 항목을 fixture에서 빼도 통과했다(V42). 11.6절의 이 단락은 그 이유를 "EMA가 먼저 `non-finite`를 낸다"고 적었는데,
`auto`의 해석 순서에서 새 항목이 `EMA(period=9)`보다 앞이라 먼저 검사되므로 틀렸다(11.7절 지적 5). 11.7절의 변경 뒤에는 identifier까지 맞춘
메시지와 51봉 창에 달린 `rewarm` 경계(103번 실패, 104번 성공) 때문에, 새 항목을 fixture나 registry에서 빼는 파괴와 NaN 창에서 앞 값을 돌려주게
하는 파괴(M11: 밴드가 유한하게 남아 EMA의 메시지가 나옴)에서 실패할 것으로 예상한다. 7단계가 확인한다. 같은 경계(53번 봉)의 `rewarm` 실패는
새 항목이 없어도 같으므로 이런 파괴를 잡는 데 쓰이지 않는다(6.4절의 (2), V42). 7단계에서 `_mark_grid`를 `_update_indicators`보다 앞으로 옮기는
파괴를 쓴다면, 그것을 잡는 시험은 E2 `overflow`가 아니라 `test_hashed_evidence_content_is_pinned_to_its_schema_version`이다(V48). M6(NaN 분기의 추세를 0으로)은 밴드가
어차피 NaN이라 이 시험으로는 잡히지 않으며 G1 `seed_nan`, `poll_nan`과 R1이 잡는다(인수 기록 M6).

**잡히지 않는 것이 맞는 불변식(인수 파괴 목록에서 뺀다).** 아래는 **공개 출력 값으로는** 관찰할 수 없으므로 "모든 파괴가 시험에 잡힌다"는
요구에서 제외한다. 상태의 내부 필드를 읽거나 sequence 접근을 계측하면 시험할 수 있으며, 그 시험은 선택 시험 T16, T17로 계획한다. 선택
시험이 없으면 코드 리뷰(6단계)가 소스에서 확인한다.

| # | 불변식 | 공개 출력으로 관찰할 수 없는 이유 |
|---|---|---|
| I1 | `seed`가 `_last_close`와 `_prior_middle`도 되돌린다(첫 판의 M10x) | `_value`가 되돌려지면 다음 `update`의 앞 봉 밴드가 NaN이라 낡은 `_last_close`는 비교에서 거짓이 되고, `_prior_middle`은 읽히기 전에 매 `update`가 덮어쓴다. 빈 재seed 뒤에도 `warmed_up`은 `_value`의 NaN `middle` 때문에 거짓이다. 내부 필드를 읽는 T16으로는 시험할 수 있다. |
| I2 | 배치 경로의 index 0 분기는 돌파 판정에서도 index −1을 읽지 않는다 | 기간이 2 이상이면 index 0의 밴드가 NaN이라 비교가 거짓이고, 기간 1이면 `close[0] > upper[0] = close[0]`이 늘 거짓이라 어떤 입력에서도 결과가 같다. 추세 쪽은 M20과 T8b로 관찰된다. 음수 index에서 예외를 내는 sequence로 계측하는 T17로는 시험할 수 있다. |
| I3 | deviation만 NaN이고 middle은 유한한 경우는 없다 | `SmaState`와 `StdevState`는 창이 가득 차고 NaN이 없을 때만 값을 내며, 준비된 `StdevState`의 값은 `sqrt(max(0.0, m2) / period)`라 NaN이 될 수 없다(인수 기록 X25). F4a의 `or isnan(deviation)`은 지금의 primitive에서 결과를 바꾸지 않는다. |

## 9. 검증 명령과 기대 출력

| # | 명령(저장소 루트, 따로 적은 경우 제외) | 기대 출력 |
|---|---|---|
| Q1 | `.venv/bin/python -m pytest services -q` | exit 0. 서비스별 증가는 8.2절대로다. 숫자를 바꾼 세 시험 말고 기존 시험의 단언은 바뀌지 않았다. `services/conftest.py`가 `-m integration`을 명시하지 않은 실행의 `integration` 표시 시험을 skip하므로 `services/backtest-service/tests/test_integration_postgres_adapters.py`의 시험은 이 명령에서 실행되지 않는다(루트에서 16건 모두 skip). `-m integration`과 `-m acceptance`는 개발 `backtest_db`에 commit하고 지우지 않으므로 어느 단계에서도 붙이지 않는다(8.1절 S3d 행, 11.7절 정정 6-4). |
| Q2 | `.venv/bin/python -m pytest scripts/research/tests -q` | `77 passed`, exit 0. |
| Q3 | `.venv/bin/ruff check services scripts/research`, `.venv/bin/ruff format --check services scripts/research` | 둘 다 exit 0. |
| Q4 | 바뀐 서비스 디렉터리마다 `../../.venv/bin/mypy`(`services/core-lib`, `services/backtest-service`, `services/signal-service`, `services/trading-plugins`) | 넷 다 exit 0. |
| Q5 | `cd scripts/research && ../../.venv/bin/mypy` | exit 0. |
| Q6 | `.venv/bin/python -m trading_plugins.facts series "Bollinger Breakout"` | `[{"kind": "indicator", "min_history": 51, "name": "Bollinger Breakout", "params": {"multiplier": 1.0, "period": 50}, "pinned_impl": "technical_indicators_calc_spec.md §3.13 ..."}]`, exit 0. |
| Q7 | `main`에서 `.venv/bin/python -m trading_plugins.facts series`의 표준 출력(한 줄)을 그대로 `<S>/probes/facts_series_before.json`에 저장하고, 브랜치에서 같은 명령의 표준 출력 `raw`를 받는다. `raw`를 파싱해 `name`이 `Bollinger Breakout`인 원소 `entry` 하나를 찾고, `raw`에서 `json.dumps(entry, allow_nan=False, ensure_ascii=False, sort_keys=True) + ", "`를 한 번만 지운 문자열을 기준 파일과 바이트 단위로 비교한다. | 같다(H6). 원래 출력의 바이트를 비교하므로 CLI의 키 순서와 구분자까지 본다. 11.7절 전의 Q7은 파싱한 목록을 `sort_keys=True`로 **다시 직렬화**한 줄을 비교해 CLI의 키 순서를 볼 수 없었다(11.7절 정정 6-1). 2026-12-14 작업 트리에서 지운 결과는 41,615바이트이고 새 항목을 뺀 목록의 재직렬화와 같다(V44). |
| Q8 | `git diff --name-only --diff-filter=AM main...HEAD`의 파일마다 `wc -c` | 모든 파일이 1,048,576바이트 미만이다. |
| Q9 | `git diff --numstat main...HEAD -- services/core-lib/core_lib/indicators/volatility.py services/core-lib/core_lib/indicators/specs/volatility.py services/backtest-service/tests/test_engine_and_harness.py services/signal-service/tests/test_signal_generation.py services/trading-plugins/tests/test_facts.py` | 다섯 파일 모두 삭제 줄 수 0. |
| Q10 | `git diff --name-status main...HEAD` | C1~C12, 이 설계 문서, 인수 시험 기록, `.claude/OBJECTIVE.md` 말고는 없다. 특히 `services/core-lib/pyproject.toml`(D19), `scripts/research/orange/`, `docs/research/`, 다른 서비스의 제품 코드가 목록에 없다. |
| Q11 | `.venv/bin/python <S>/proto/existing_outputs.py`의 출력을 `<S>/proto/existing_outputs_before.txt`와 `diff` | 차이 없음(H1). |
| Q12 | `grep -rn -e "^from orange" -e "^import orange" -e "^from scripts" -e "^import scripts" services` | 출력 없음(`services/`의 시험은 연구 코드를 import하지 않는다). |

## 10. 닫는 조건

- `Bollinger Breakout(multiplier=1.0,period=50)`이 registry에 있고 facts `series`에 보인다(Q6, K1).
- 표준 문서에 §3.13이 있고 J1~J8이 반영되어 있으며, 등록 항목의 `pinned_impl`이 §3.13을 가리킨다.
- T1~T15, T18, T19, R1, R2, E1, E2, G1(아홉 경우), K1과 자동 포함 시험이 통과한다(Q1, Q2).
- 11.6절의 필수 계획 시험 T11d, E3, E4, E5, E6, G1 `retry_after_nan`, G1 `unchanged`의 발행 비교와 11.7절의 필수 계획 E2 `overflow`, E7, E8,
  G1 `retry_after_nan`의 변경(6.4절의 (1)~(3))이 통과한다(모두 작업 트리에 구현됨, 커밋 전). 선택 시험은 더하지 않아도 닫을 수 있다. 표준 문서
  §3.13에 P-DOC와 11.7절의 정정(값 범위의 `k = 1` 조건, 같은 값 문장)이 반영되어 있다.
- 보존 요구 H1~H6이 0.3절의 범위 안에서 지켜졌다(Q1, Q7, Q9, Q10, Q11, E1, E3, E4, E5, E7, G1 `unchanged`).
- N11(signal-service의 실패한 갱신 처리와 실패한 `rewarm` 뒤의 회복)과 N12(출처 계약 검사의 시간대 키)가 별도 issue로 기록되어 있다.
- Q3~Q5와 Q12가 기대대로다.
- Codex 설계 검토(이 판에 대한 지적 항목 확인 포함)와 Codex 코드 리뷰가 각각 Blocking 0이다.
- 7단계에서 8.3절의 파괴 M1~M21이 모두 잡히고 되돌려진다. I1, I2, I3은 이유를 적고 제외한다(선택 시험 T16, T17을 더하면 I1, I2도 확인한다). 잡히지 않는 유효한 파괴가 나오면 시험을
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

### 11.6 재분류 뒤의 전체 xhigh 검토(2026-12-09)

검토: Codex `gpt-6.2-sol`, reasoning xhigh, money-path 재분류 뒤 설계 문서 전체와 구현(HEAD `27e633e`)에 대한 **전체 검토** 한 번. 출력은
`<S>/codex/full-xhigh.out`(마지막 메시지는 `<S>/codex/full-final.txt`), 판정 **"Blocking count: 7"**, Non-blocking 다섯 묶음과 시험 계획에서 빠진
경로 표. 11.2~11.4절의 Blocking 0은 지적 항목만 본 **제한 확인**이었고 이것은 그와 별개의 전체 검토다. 아래 판정은 이 판이 코드와 실제 run으로
다시 확인한 결과다(11.6절의 probe, V34~V38). 잘못은 모두 이 설계의 몫이다.

| # | 지적(Blocking) | 판정 | 맞는 사실 | 바꾼 곳 |
|---|---|---|---|---|
| 7-1 | B6, B7, H4가 catalog 이력과 무관한 결정성 결과를 약속한다 | 맞음 | 첫 새 hash run만 `no_prior_config_run`이고 그 뒤는 `matched` 등이며, 실패한 검사는 `passed`, `integrity_status`, 요약의 integrity 필드를 바꾼다(이 두 주장은 뒤에 좁혀졌다. 첫 run의 상태는 11.7절 지적 1, integrity 필드는 11.8절: 다른 검사가 이미 실패한 run끼리는 `integrity_status`가 같고 `integrity_failed_json`만 다르다). E1은 run마다 새 catalog를 만들어 이 전이를 보지 못한다. 한 catalog에서 옛 hash 두 번, 새 hash 두 번을 실제로 돌려 확인했다(V34). | B6, 0.2절 끝 문단, H4, S3d, 8.1절, 계획 시험 E3 |
| 7-2 | B8과 H4가 모든 기존 run의 주문, 체결, 수량, 가격, 비용을 보이지 못한다 | 맞음 | Engine은 mapping 전체를 `analyze`에 넘기고 런타임은 크기나 키로 분기하는 plug-in을 막지 않는다. 둘째 판 V29의 "일곱 전략 모두 키로 읽는다"는 틀렸다: 다섯은 키로 읽고 Donchian Breakout ATR과 Three Bar Reversion은 series를 선언하지 않는다. 0이 아닌 비용에서 broker 요청, 체결, `analyze` 입력을 실제로 비교했다(V37). | B8, H4, V29, 0.1절, 계획 시험 E4, E5 |
| 7-3 | 0.4절의 "새 series는 성공했던 run을 멈추게 할 수 없다"는 증명이 틀렸다 | 맞음, 그리고 더 있음 | 출처 직렬화는 비유한 **입력**만 막는다. 종가 `1e307`의 51봉에서 `warmed_up` 참에 밴드 무한대다. 이 판은 더해서, 변동의 제곱이 넘치는 규모(`1e155`)에서는 밴드가 middle로 붙은 **유한하고 틀린** 값이 되고, Engine은 평가 봉 종가 약 `9.22e10`을 넘으면 POSITION 기록에서 스스로 멈춘다는 것을 확인했다(V36). 기록 구간이 스트림마다 다르다는 지적도 맞다. | 0.4절(지원 수치 범위, 출처 거부와 계산 결과 거부의 구분, 기록 구간), S3a, F4, 5.2절, 선택 시험 E2 `overflow` |
| 7-4 | F5가 계약이 다른 세 경로를 한 결과로 묶었다 | 맞음 | signal-service는 backtest Evidence를 쓰지 않고, `explicit`은 필수 series가 빠지면 거부되며, 정책 선언은 진입 계획에서 스칼라가 아닌 값을 거부한다(`engine.py` 1255~1258행, signal-service 612~616행). | F5(일곱 결과로 나눔), 8.1절의 F5 행, 계획 시험 E6 |
| 7-5 | D8과 S3b가 갱신 실패 뒤의 동작을 잘못 적었다 | 맞음, 그리고 더 나쁨 | runner는 오류를 기록하고 다시 `poll`하며, `_process`는 검사 전에 상태를 바꾼다. 실제 서비스로 재시도가 같은 봉을 다시 붙이고 다시 실패하며, 다음 봉에서 `rewarm`으로 넘어가고, 그 사이 저장과 발행이 없음을 확인했다. 더해서 피드가 나쁜 봉을 제자리에서 고치면 50번째 재시도가 틀린 값으로 성공한다는 것을 확인했다(V35). 이것은 서비스 결함이라 N11로 넘기고 시험으로 고정하지 않는다. | D8, V26, S3b(둘째 그림), N11, 계획 시험 G1 `retry_after_nan` |
| 7-6 | 11.5절이 평탄 계열 정의를 고쳤지만 D6과 5.2절이 그대로였다 | 맞음 | 표준 §3.13과 구현, T15, R1 `constant`는 5.119 계열의 반올림 돌파를 정의의 일부로 둔다. 11.5절의 1663은 T18(둘)과 T19를 더하기 전의 수다. 지금 수집 수는 core-lib 1,666, 연구 77, G1 아홉이다. | D6, 5.2절, 표 K, T15, T18, T19, R1, R2, G1 `crossing`, E1 (11), 8.2절, Q2 |
| 7-7 | S3a가 B6과 B7을 만드는 마감 순서를 빠뜨렸고 거래 특징이 봉마다 쓰이는 것처럼 그렸다 | 맞음 | 진입 체결 때 복사, excursion 때 복사, 거래가 닫힐 때 네 행을 쓴다. 마감은 열린 포지션 정리, 지표, 감사, 결정성 기준, sink 마감과 해시, catalog 요약의 순서다(`Engine.finalize` 759행~). | S3a(거래 특징 줄을 뺌), 새 S3d, 8.1절의 S3d 행 |

Non-blocking 처리.

| 묶음 | 판정 | 처리 |
|---|---|---|
| registry와 클래스 다이어그램 | 맞음 | S1의 저장을 spec마다의 이름과 정렬된 매개변수로, `resolve_specs`의 인자를 `Collection[Mapping[str, object]]`로, `resolve_series_specs` 호출에 `execution_timeframe`을 넣고, 상태를 만드는 주체를 `ResolvedSeriesSpec.make_state`로 고쳤다. 시험 클래스 다이어그램의 E2(`monkeypatch` 없음)와 T13(`monkeypatch` 있음)의 서명을 실제대로 고쳤다. |
| 흐름의 이름과 표의 기대값 | 맞음 | F3을 빈 입력 분기 없는 반복으로 다시 그렸고, F4의 준비 조건을 `n`, `n + 1`로 매개변수화했다. T8a의 "51은 warm이 되는 첫 자리"를 고쳤다(첫 준비 index는 50, 시험하는 갱신은 51). T12의 새로 계산한 index 49는 F1a로, F1d는 T2(3)과 T3(3)으로, F2c-1 미만은 T2(7, 8)로(T2(6)은 F2b로 이어짐), F2c-4 초과는 T2(9)와 T3(7)로 고쳤다. 표 A의 8번과 9번 봉 분기도 고쳤다. |
| D22와 5.2절의 출발 봉 주장, 같음의 뜻, multiplier 가드 | 맞음 | 출발 봉이 다른 계산에는 오차 한계를 약속하지 않는다(반례 V38). "비트 단위"를 float `==`(NaN끼리 같음)로 바꿨다(V8, D9). multiplier는 유한한 양수가 전제 조건이라고 적었다(D23, S2b, S3c). 구현된 표준 §3.13의 같은 문장은 계획 변경 P-DOC로 고친다. |
| 대체된 예측과 범위 문장 | 맞음 | 8.3절을 인수 기록의 관찰로 바꾸고 예측과의 차이를 적었다(M1, M10d, M15, M19 등). S5와 8.1절을 일곱 입력으로, V15에 `main`의 일반 예외 경로를, V16에 짝 계열 경로를, V26에 `poll`의 출구를 더했다. 0.1절의 시험 범위는 OBJECTIVE에 이미 반영되었다고 고쳤다. 앞 probe의 수는 그때의 관찰이라고 머리말에 적었다. |
| I1, I2와 H1, H4의 범위 | 맞음 | I1, I2는 공개 출력으로는 관찰할 수 없지만 내부 필드 읽기와 계측으로는 시험할 수 있다고 고치고 선택 시험 T16, T17을 계획했다. I3(deviation만 NaN)을 불변식으로 더했다. H1은 코드 불변식과 표본 시험으로, H4는 이전에 유효했던 설정, 감사한 조합, 수치 범위, catalog 이력 조건으로 좁혔다. |

시험 계획에서 빠진 경로 표의 처리.

| 영역 | 지적한 빈 곳 | 처리 |
|---|---|---|
| S1, S2a, S2b | supplied `decision_time`의 성공과 대체 시각 검사의 구분 | 계획(필수) T11d. 기존 일반 시험 `test_batch_computes_only_selected_registered_specs`도 맞춘다. |
| | 두 매개변수가 함께 틀릴 때의 순서 | 거부. 순서는 계약이 아니다(V28). |
| S3a, F5 backtest | `auto` 선언 있음 | 계획(필수) E6. |
| | `explicit` 새 항목 없음 | 계획(필수) E5. |
| | `explicit` 필수 series 누락 거부, `all`의 `reference_symbol` 없음 | 기존 일반 시험(2453행, 2294행)에 맞췄다. |
| | `all`의 전략 입력, 0이 아닌 비용의 요청과 체결 | 계획(필수) E4(작은 registry). 전체 registry와 짝 계열을 쓰는 비교는 계획(선택) E7이다. Codex의 probe가 전체 registry에서도 같은 체결과 비용을 보였고, 필수 E4가 같은 성질을 작은 registry에서 고정하므로 선택으로 둔다. (11.7절에서 E7을 필수로 바꿨다, 지적 2.) |
| | 결정성 이력과 실제 catalog 저장 | 계획(필수) E3. 실제 저장은 기존 통합 시험에 맞췄다. (이 행이 그 시험을 "일회용 schema"라고 적은 것은 틀렸다. 그 시험들은 `-m integration`으로 명시해 돌릴 때만 dev `backtest_db`의 `public` schema에 쓴다, 11.7절 정정 6-4.) |
| | 출처 뒤의 비유한 계산 결과 | 계획(선택) E2 `overflow`. 지원 수치 범위 밖의 입력이라 필수로 두지 않는다. (11.7절에서 필수로 바꿨다, 지적 3.) |
| | 거래 없는 run | 기존 일반 시험에 맞췄다. |
| | 다른 시간대의 새 항목(여러 봉 전진, 짧은 보조 preload, 재사용) | 거부. 일반 경로가 바뀌지 않고, 새 항목의 몫은 상태 수준 T8a, T9, T10과 signal-service G1 `other_nan`, `other_old_nan`이 본다. signal-service의 성공과 전진은 선택 G1 `other_ok`로 계획한다. |
| S3b, F5 signal-service | 비유한 `poll` 뒤의 재시도, `unchanged`의 발행 | 계획(필수) G1 `retry_after_nan`, G1 `unchanged`의 발행 비교. |
| | 판단 봉이 나쁜 시작, 다른 시간대의 성공과 전진 | 계획(선택) G1 `first_decision_nan`, `other_ok`. |
| | 앞 middle만 NaN인 실행 시간대 시작, 서비스 경계의 무한대 | 거부. 상태 결과는 T10 d와 T14가 고정하고, 서비스는 같은 `warmed_up`, `_assert_finite_indicator` 검사를 쓰며 그 검사는 G1 `seed_nan`, `poll_nan`이 이미 지난다. |
| | 새 봉 없음, gap, 미처리 둘 이상, `rewarm` | 기존 일반 시험(1028행, 1039행, 1116행, 1133행, `test_runner.py` 168행)에 맞췄다. |
| | 짧은 보조 이력 | 거부. 일반 가드이고 실행 시간대의 같은 가드를 G1 `short`가 지난다. |
| S3c, F1~F4 | 생성자 가드, 빈 재seed 뒤의 `update` | 생성자 가드는 S3c에 그리고 T7a에 맞췄다. 빈 재seed 뒤의 `update`는 계획(선택) T6d. |
| | F2의 NaN 피연산자별 경로 | 거부. 비교 순서는 요구가 아니고 결과는 늘 0.0이다. |
| | F4의 deviation만 NaN | 불변식 I3으로 적었다. |
| S4, S5 | 이름 없는 `series`, 일반 예외, 정렬된 직렬화 | S4에 그리고 Q7과 기존 시험에 맞췄다. 이 행은 "Q7은 바이트를 비교하므로 정렬도 본다"고 적었으나 틀렸다. 그때의 Q7은 파싱한 목록을 `sort_keys=True`로 다시 직렬화한 줄을 비교해 CLI의 키 순서를 볼 수 없었고, 11.7절에서 원래 출력의 바이트를 비교하도록 고쳤다(정정 6-1). 일반 예외 경로는 바뀌지 않는 일반 경로라 새 시험을 두지 않는다. |
| | S5의 입력 수 | 일곱으로 고쳤다. |
| I1, I2 | 내부 필드와 계측 | 계획(선택) T16, T17. |

**구현 단계에 넘기는 계획.** 필수는 이 issue를 닫기 전에 더하고, 선택은 구현 단계가 판단한다. 모두 기존 도우미를 쓰고 `scripts/research`를
import하지 않는다. 기대값은 위 probe로 확인했다.

| 구분 | 파일::이름 | 단언의 요지 |
|---|---|---|
| 필수 | `services/core-lib/tests/test_indicator_bollinger_breakout.py::test_the_registered_batch_checks_finality_for_a_supplied_or_fallback_decision_time` | T11d(6.2절) |
| 필수 | `services/backtest-service/tests/test_engine_and_harness.py::test_all_mode_determinism_history_in_one_catalog` | E3: `_Catalog` 하나와 `_breakout_history(60, 72)`로 `R0 = {EMA(9), EMA(55)}`의 `all` run 두 번, `R1 = R0 + 새 항목`의 `all` run 두 번. `deterministic` 행 `detail_json.status`가 차례로 `no_prior_config_run`, `matched`(첫 run과 비교), `no_prior_config_run`(`comparison_run_id`가 None), `matched`(셋째 run과 비교)이고 네 행 모두 `passed` 1, 네 `RunResult.integrity_status` 모두 `passed`. |
| 필수 | `services/backtest-service/tests/test_engine_and_harness.py::test_all_mode_strategy_input_and_broker_requests_match_with_costs` | E4: 수수료와 slippage, funding이 0이 아닌 `cost_values`로 Engine을 직접 만들고(`_engine`은 비용 0을 쓰므로), `submit`의 `OrderRequest`를 모으는 broker 하위 클래스와 `analyze` 입력을 모으는 전략으로 R0와 R1의 `all` run을 돌린다. 요청 목록과 체결 목록이 `repr`로 같고 체결 수수료가 0이 아니며, 각 봉에서 R1의 지표 mapping은 새 키를 빼면 R0와 같고 새 키는 매번 있으며, `r_multiples`가 같다. |
| 필수 | `services/backtest-service/tests/test_engine_and_harness.py::test_explicit_selection_without_the_new_entry_is_unchanged` | E5: `explicit_indicators = [EMA(9), EMA(55)]`로 `DEFAULT_REGISTRY`와 새 항목만 뺀 registry에서 한 번씩 돌린다. `evidence_hash`, run 메타 payload, `run_id`를 뺀 요약 payload, `RunResult`의 `metrics`와 `decision`의 `repr`, `r_multiples`, `period_returns`, `integrity_status`가 같다. |
| 필수 | `services/backtest-service/tests/test_engine_and_harness.py::test_auto_declaration_resolves_and_records_the_new_entry` | E6: `EMA(9)`와 새 항목을 선언하는 전략(`_Strategy` 하위 클래스와 그 catalog), `auto`, preload 55봉. 새 키의 `INDICATOR_DEFINITION.enabled_reason`이 `auto`, 스냅샷이 `compute_vectorized(preload[-51:] + evaluation)`의 평가 봉 값과 같고, 전략이 매 봉 그 키를 받는다. |
| 필수 | `services/signal-service/tests/test_signal_generation.py::test_live_bollinger_breakout_start_and_poll_paths[retry_after_nan]` | G1 `retry_after_nan`(6.4절) |
| 필수(기존 경우 변경) | `services/signal-service/tests/test_signal_generation.py::test_live_bollinger_breakout_start_and_poll_paths[unchanged]` | 저장 목록에 더해 `_Queue`의 발행 목록도 같다. |
| 선택(11.7절에서 필수로 바뀜) | `services/backtest-service/tests/test_engine_and_harness.py::test_explicit_bollinger_breakout_runs_and_bad_input_is_refused[overflow]` | E2 `overflow`(6.4절) |
| 선택(11.7절에서 필수로 바뀜) | `services/backtest-service/tests/test_engine_and_harness.py::test_all_mode_full_registry_with_reference_symbol_keeps_fills_and_costs` | E7: 기존 `_paired_registry`와 `_PairedFeed`의 짝 계열 fixture로 전체 registry(새 항목 포함과 제외)의 `all` run을 0이 아닌 비용으로 돌려 체결과 비용이 같다. (이 fixture는 맞지 않는다. `_PairedFeed`는 기준 심볼을 4h로만 내주고 `_paired_registry`는 시험용 짝 항목을 더한다. 11.7절이 fixture와 단언을 다시 정했다, 6.4절의 E7.) |
| 선택 | `services/signal-service/tests/test_signal_generation.py::test_live_bollinger_breakout_start_and_poll_paths[first_decision_nan]` | 6.4절 |
| 선택 | `services/signal-service/tests/test_signal_generation.py::test_live_bollinger_breakout_start_and_poll_paths[other_ok]` | 6.4절 |
| 선택 | `services/core-lib/tests/test_indicator_bollinger_breakout.py::test_an_empty_reseed_then_update_matches_a_fresh_first_update` | T6d |
| 선택 | `services/core-lib/tests/test_indicator_bollinger_breakout.py::test_seed_resets_every_private_field` | T16(I1) |
| 선택 | `services/core-lib/tests/test_indicator_bollinger_breakout.py::test_the_batch_never_reads_a_negative_index` | T17(I2) |

시험이 아닌 계획 변경 **P-DOC**(필수): 표준 문서 §3.13의 "이력 의존" 문단에서 "시작 봉이 다른 두 계산의 밴드는 반올림 오차 안에서만 같고"를 지우고
5.2절의 문장(오차 한계 없음, `1e8`과 `1e-8`의 예)으로 바꾸며, 5.2절의 "입력과 매개변수의 범위" 문단을 더한다. 제품 코드의 변경은 계획하지 않는다.
signal-service의 실패한 갱신 처리(N11)는 별도 issue다. (11.6절의 필수 계획은 모두 작업 트리에 구현되었다. 그 뒤의 처리는 11.7절.)

### 11.7 xhigh 제한 확인의 남은 지적과 처리(2026-12-14)

검토: Codex `gpt-6.2-sol`, reasoning xhigh, 11.6절을 반영한 이 문서와 작업 트리의 구현에 대한 제한 확인 한 번. Blocking 다섯이 남았고 작은 사실
정정이 함께 왔다. scratch 디렉터리가 비워져 그 확인의 출력 파일은 남아 있지 않다. 아래 "지적" 열은 작업 세션이 이 단계에 넘긴 요약(번호 1~6)이고,
"판정" 이후는 이 판이 코드와 실제 run(`<S>/probes/`, V39~V44)으로 다시 확인한 결과다. 이 판은 Codex의 새 판정을 받지 않았으며 다음 단계가 지적
항목 확인을 받는다. 잘못은 모두 이 설계의 몫이다. 이 판은 설계 문서와 표준 문서 §3.13만 고쳤고 코드와 시험 파일은 고치지 않았다.

| # | 지적(Blocking) | 판정 | 누구의 잘못과 맞는 사실 | 바꾼 곳 | 계획 시험 |
|---|---|---|---|---|---|
| 1 | B6, B7, H4: 결정성 상태가 catalog 이력에 달려 있는데 `no_prior_config_run`만 적거나 잘못 나눴고, B7의 "요약의 다른 필드는 같다"에 조건이 없다 | 맞음 | 11.6절 판의 잘못이다. B6은 "eligible run이 없으면 `no_prior_config_run`, 있으면 `matched`, `mismatched`, `source_changed`, `evidence_schema_changed` 중 하나"라고 적어 뒤의 두 상태를 비교 run이 **있는** 갈래에 넣었고, 7-1의 처리는 "첫 새 hash run만 `no_prior_config_run`"이라고 적었다. 맞는 사실: 상태는 새 `config_hash`의 다른 완료 run으로 정해진다. `source_data_hash`와 스키마 판까지 같은 run이 있을 때만 `matched`나 `mismatched`이고, 없으면 두 존재 검사로 `source_changed`, `evidence_schema_changed`, `no_prior_config_run` 중 하나다(`evidence_sink.py` 636~653행, `catalog_store.py` 570~614행). 그러니 바뀐 코드의 첫 run도 `source_changed`나 `evidence_schema_changed`일 수 있다. B7의 요약 같음은 두 run의 결정성 결과가 같을 때만 성립한다. catalog 하나에서 `mismatched`로 끝난 옛 hash run 뒤 처음 새 hash로 돌린 run은 통과하므로, 두 요약 payload는 `integrity_passed`, `integrity_status`, `integrity_failed_json`이 다르고 `RunResult.integrity_status`도 다르다(V40에서 재현). gate와 결정 필드는 예비 감사에서 나오므로 같다. (이 문장은 다른 다섯 검사가 두 run 모두 통과하는 V40의 fixture에서만 맞다. 두 run이 다른 검사에서 함께 실패하면 `integrity_failed_json`만 다르다. 11.8절의 Blocking에서 바로잡았다.) | B6, B7, 0.1절, 0.2절 끝 문단, H4, S3d, 새 F6, V40, 8.1절의 S3a 결정성과 S3d 요약 행 | 새 시험 없음. F6의 갈래는 작업 트리의 E3와 기존 시험(1680행, 1715행, 1756행, 2117행)에 맞췄다(8.1절). |
| 2 | E7을 필수로: 전체 registry(`all`), 기준 심볼, 자금관리 정책이 있는 전략, 0이 아닌 수수료와 slippage, 가능하면 funding 정산 하나에서 새 항목이 있든 없든 요청, 체결, 수량, 가격, 비용이 같음 | 맞음 | 11.6절 판의 잘못이다. E4가 같은 성질을 작은 registry에서 고정한다며 E7을 선택으로 두었으나, E4는 자금관리 정책이 없는 `TradingSignal` 전략이고 짝 계열과 기준 심볼이 없으며, 진입 체결(02:00 UTC)과 청산(04:00 UTC) 사이에 funding 경계가 없어 funding 정산이 없다. 또 11.6절이 적은 E7의 fixture(`_paired_registry`, `_PairedFeed`)는 맞지 않는다: `_PairedFeed`는 기준 심볼을 4h로만 내주고 `_paired_registry`는 시험용 짝 항목을 더한다. 맞는 사실: 1시간봉 기준 심볼 피드로 전체 registry의 `all` run을 돌릴 수 있고, 두 run의 요청, 체결, 거래 행, fallback funding 정산 1건이 같다. 두 run 모두 기존 출처 계약 검사 때문에 `diagnostic_only`다(V41, N12). | B8, H4, 0.2절, D21, 4.2절, S3a, F5, 6.4절의 E7, 8.1절, 8.2절, N12, V41, 11.6절 계획 표의 E7 행(주석) | 필수 E7 `test_all_mode_full_registry_with_reference_symbol_keeps_fills_and_costs`: S3a의 `all`과 짝 계열(기준 심볼 있음), `step_open`의 funding 정산, `_managed_signal`의 스칼라 입력, S3d의 거래 기록. |
| 3 | S3a가 범위 밖의 모든 계산을 거부로 그렸다. 0.4절과 맞추고(유한하지만 붙은 밴드, 비유한 계산 결과), 비유한 경우의 필수 시험을 더하며, §3.13의 값 범위에 `k = 1` 조건을 적고, `_mark_grid`의 순서를 고쳐라 | 맞음 | 11.6절 판의 잘못이다. 0.4절은 이미 붙은 밴드가 유한하고 틀린 값이라고 적었는데 S3a는 범위 밖을 거부 하나로 그렸고, `analyze`를 `_mark_grid`보다 먼저 그렸으며, 값 범위 문장에 `k = 1` 조건이 없었다. 맞는 사실: (a) 붙은 유한값은 갱신 시 검사를 지나 기록되고 전략에 넘어가며 run이 끝까지 돈다. (b) 비유한 값은 `_update_indicators`의 검사가 run을 멈춘다(유한한 종가 `5e306`에서 재현). 어느 쪽인지는 봉마다 바뀔 수 있다(`_remove`가 NaN인 `m2`를 0으로 되돌리고 +∞는 남김). `Engine.step_close`는 `_update_indicators`, `_mark_grid`, `analyze` 순서로 부른다(`engine.py` 690~692행). 종가 100 부근에서 `k = 1e308`이면 Upper가 +∞다(V39). | 0.4절, S3a(세 갈래와 순서), 5.2절과 표준 §3.13의 값 범위 문단, 8.1절의 S3a 행, V39 | 필수 E2 `overflow` `test_explicit_bollinger_breakout_runs_and_bad_input_is_refused[overflow]`. (a)는 약속 밖의 틀린 값을 고정하게 되므로 rejected. |
| 4 | F5: 정책의 선언이 바로 거부로 이어지는 것처럼 그렸다. 값은 먼저 `analyze`에 넘어가고 backtest 스냅샷은 이미 기록되며, 스칼라 검사는 전략이 진입을 요청할 때 일어난다. signal-service의 발행 조건(sink가 받아들이고 queue가 설정됨)을 적어라 | 맞음 | 11.6절 판의 잘못이다. F5는 "정책인가"에서 곧바로 "진입 계획의 정책 거부"로 갔고, signal-service 전달을 "저장되고 발행된다"로만 적었으며, S3b는 `_last_close`를 저장과 발행 뒤에 옮긴다고 그렸다. 맞는 사실: 정책의 전략 시간대 선언은 전략의 선언과 같은 목록으로 해석되고(`engine.py` 449~460행, `service.py` 132~152행), 새 항목은 시드되며 backtest에서는 정의 행과 봉마다의 스냅샷이 기록되고 다섯 출력이 `analyze`에 넘어간다. 스칼라 검사는 `DecisionIntent` 진입에서만 일어난다. backtest는 `MoneyManagementError`를 `_handle_money_management_error`가 받아 정책이 있으면 `CANDIDATE_EVENT`(`money_management_rejected`)를 기록하고 run을 계속한다(`engine.py` 716~739행). signal-service는 `analyze` 직후 `_last_close`를 옮기고(479행) 그 뒤 `_materialize_decision`이 `ValueError`를 내며 저장과 발행이 없다(612~614행). 발행은 `sink.store`가 참이고 queue가 있을 때만이다(497~499행). (V43) | F5, S3a, S3b 첫 그림, V26, V43, 4.1절, 8.1절의 F5 행과 S3b 저장·발행 행 | 새 시험 없음. backtest 갈래는 기존 3301행과 3033행, 발행 조건은 기존 643행과 1103행에 맞췄다. signal-service의 정책 거부 갈래는 rejected(일반 검사이고 dict 값 series를 선언하는 배포 정책이 없다). |
| 5 | G1 `retry_after_nan`이 새 항목을 fixture에서 빼도 통과한다. 재시도 뒤의 회복 서술도 틀렸다: 실패한 `rewarm`은 `_last_close`를 비워 나쁜 봉이 사라진 뒤에도 runner의 `poll`이 `RuntimeError`를 내고, 깨끗한 명시적 `rewarm`만 성공한다 | 맞음 | 11.6절 판의 잘못이다. 그 판의 계획이 `match="non-finite"`와 EMA(9) 동시 선언을 정했고 구현은 계획대로였다. 8.3절은 그 이유를 "EMA가 먼저 `non-finite`를 낸다"고 적었으나 `auto`의 해석 순서(`indicators.list()`의 identifier 순서)에서 새 항목이 먼저 검사되므로 틀렸다. D8과 S3b 둘째 그림의 "`rewarm`은 ... 실패하다가 그 뒤 성공한다", "the next cycle tries again"도 틀렸다. 맞는 사실: `rewarm`은 `_config`와 `_last_close`를 비우고 `start`를 부르며 `start`는 `_config`를 정한 뒤 warm-up에서 실패하므로, 실패한 `rewarm` 뒤 `_last_close`는 None이고 runner의 `poll`은 매 주기 `RuntimeError("signal generation session has no processed candle")`를 내며 runner는 다시 `rewarm`하지 않는다. NaN 봉이 시드 창을 벗어난 뒤의 명시적 `rewarm`은 성공한다(103번 봉 경계 실패, 104번 성공). 새 항목을 뺀 fixture에서는 그때의(11.7절 전의) 단언이 모두 성립했다(V42). (그 단언은 11.7절 판의 계획대로 바뀌어 작업 트리에 구현되었고, 지금의 단언은 6.4절에 적었다. 11.8절 지적 d.) | D8, V26, V35, V42, S3b 둘째 그림, 6.4절의 G1 `retry_after_nan`, 8.1절, 8.3절, N11 | 필수 변경 `test_live_bollinger_breakout_start_and_poll_paths[retry_after_nan]`: (1) identifier가 든 메시지, (2) 같은 경계의 `rewarm` 실패, (3) 103번 실패와 104번 성공의 명시적 `rewarm`. ((2)는 새 항목이 없어도 성립하므로 새 항목에 달린 것은 (1)과 (3)이다, 11.8절 지적 d.) 실패한 `rewarm` 뒤 runner의 `RuntimeError`는 서비스 결함이라 rejected(N11). |

사실 정정(작업 세션이 넘긴 6번).

| # | 정정 | 누구의 잘못과 맞는 사실 | 바꾼 곳 |
|---|---|---|---|
| 6-1 | Q7은 파싱한 JSON을 다시 정렬해 쓰므로 CLI의 키 순서를 볼 수 없다 | 둘째 판부터 이 설계의 Q7이 `sort_keys=True`로 다시 직렬화한 줄을 비교했고, 11.6절의 S4·S5 행은 "Q7은 바이트를 비교하므로 정렬도 본다"고 적었다. 맞는 사실: 다시 직렬화한 줄은 CLI의 키 순서와 구분자를 지운다. Q7을 원래 출력 한 줄에서 새 항목의 직렬화와 `", "`만 지운 바이트를 `main`의 원래 출력과 비교하도록 바꿨다. 작업 트리에서 지운 결과는 41,615바이트로 기록된 `main` 출력 크기와 같다(V44). | Q7, H6, S4, 8.1절의 S4 행, 11.6절의 S4·S5 행(주석) |
| 6-2 | §3.13의 "만" 문장: D22가 반례다 | P-DOC로 들어간 "같은 값은 같은 순서의 같은 입력을 같은 첫 봉부터 계산할 때만 나온다"는 이 설계의 문장이다. D22가 적은 대로 시작 봉이 다른 두 계산도 상수 계열에서는 같은 값을 낸다(종가 100.0 120봉, 0번 봉부터와 30번 봉부터, V44). "같은 값이 보장되는 것은 ... 계산할 때뿐이다. ... 같은 값을 낼 수 있지만 보장되지 않는다"로 고쳤다. | 표준 §3.13의 이력 의존 문단, 5.2절 |
| 6-3 | 8.2절의 backtest selector가 E3~E6을 빠뜨린다 | 11.6절 판의 잘못이다. `-k "bollinger or registering_an_indicator"`는 4개만 모은다. `-k "bollinger or registering_an_indicator or all_mode or new_entry"`가 작업 트리에서 E1, E2 셋, E3~E6의 8개만 모으고 계획 이름 E7, E8, E2 `overflow`도 모은다(V44). | 8.2절 |
| 6-4 | PostgreSQL 시험은 dev 데이터베이스의 `public` schema에 쓴다 | 11.6절 판의 잘못이다. 8.1절 S3d 행과 11.6절의 처리 표가 기존 통합 시험을 "일회용 schema"라고 적었다. 맞는 사실: `test_catalog_issues_run_id_then_records_prereg_and_evaluated_metadata`(369행)와 `test_vessel_e2e_writes_evidence_and_real_catalog_with_hash_parity`(1215행)는 `_connect_writer("backtest_db")`(274~282행)로 dev `backtest_db`에 쓰기 연결을 열고 `BacktestCatalogStore`로 쓰며, 그 SQL은 `public.backtest_run` 등 `public` schema의 표 이름을 박아 둔다. 파일에 행을 지우는 문장이 없어 쓴 행이 남는다. 같은 파일에서 같은 쓰기 연결을 여는 시험이 그 밖에도 있다(591행, 722행, 1295행, 1432행, 1542행, 1720행의 시험과, 쓰기 연결을 여는 도우미 `_run_real_vessel`(1140행)을 부르는 시험). 모듈은 `pytest.mark.integration`이며 `-m integration`을 명시해 돌릴 때만 쓴다. 저장소 루트의 `pytest services`에서는 `services/conftest.py`가 이를 skip하므로(루트에서 16건 모두 skip, 관리자 확인) QA는 쓰지 않는다. 이 항목의 앞선 판("루트 실행이 이 시험들을 돌린다")은 틀렸고 이 정정이 맞는 사실이다. 개발 `backtest_db`의 `public.backtest_run`에는 5행뿐이고 모두 2026-12-04에 만들어졌으며 #65의 QA가 만든 행은 없다. | 8.1절의 S3d 행, N7, Q1, 11.6절의 처리 표(주석) |
| 6-5 | EMA의 거래 없는 시험은 거래 특징 행이 0임을 단언하지 않는다 | 이 설계가 8.1절 "S3d 거래 없는 run"을 `test_multi_timeframe_series_aligns_without_future_values_and_records_its_source`에 맞췄으나, 그 시험의 전략은 거래하지 않을 뿐 `TRADE_FEATURE_SNAPSHOT` 행 수를 단언하지 않는다(V44). 새 항목으로 그 단언을 하는 시험 E8을 필수로 계획했다. | 8.1절의 S3d 행, S3d, 6.4절의 E8, 8.2절 |

**이 판이 더 찾은 것.** 전체 registry의 `all` run에서 기준 심볼이 전략 시간대와 같은 시간대로 기록되면 기존 출처 계약 검사가
`ohlcv_origin_contract_mismatch`로 실패해 `diagnostic_only`가 된다(N12, V41). E7은 이 때문에 integrity 결과의 같음만 단언한다. 0.4절에는 평가 봉에서
지표 검사가 `_mark_grid`의 `OverflowError`보다 먼저 run을 멈춘다는 것을 더했다. signal-service가 정책 처리와 저장보다 먼저 `_last_close`를 옮기므로,
정책 거부로 끝난 봉은 다음 `poll`에서 다시 처리되지 않는다(V43).

**작업 세션에 넘기는 사항(정정됨).** 앞선 판은 5단계 QA가 개발 `backtest_db`에 행을 남긴다고 적었으나 틀렸다. `services/conftest.py`가 `-m integration`을 명시하지 않은 실행에서 그 시험을 skip하므로 QA는 쓰지 않는다(6-4). `-m integration`과 `-m acceptance`는 어느 단계에서도 붙이지 않는다.

**구현 단계에 넘기는 계획(11.7절).** 필수는 이 issue를 닫기 전에 더한다. 모두 기존 도우미와 작업 트리의 도우미를 쓰고, `scripts/research`를
import하지 않으며, 데이터베이스에 연결하지 않는다. 기대값은 `<S>/probes/`의 probe로 확인했다(V39, V41, V42, V44).

| 구분 | 파일::이름 | 단언의 요지 | 덮는 경로 |
|---|---|---|---|
| 필수 | `services/backtest-service/tests/test_engine_and_harness.py::test_explicit_bollinger_breakout_runs_and_bad_input_is_refused[overflow]` | 6.4절 E2 `overflow` | S3a 범위 밖의 비유한 계산 결과(0.4절 b). (이 칸이 함께 적었던 "평가 봉의 순서"는 틀렸다. 평가 봉 종가가 평범해 `_mark_grid`를 앞으로 옮겨도 이 시험은 통과한다, 11.8절 지적 b.) |
| 필수 | `services/backtest-service/tests/test_engine_and_harness.py::test_all_mode_full_registry_with_reference_symbol_keeps_fills_and_costs` | 6.4절 E7 | S3a `all`과 짝 계열(기준 심볼 있음), `step_open`의 funding 정산, `_managed_signal`, S3d 거래 기록, F5 backtest `all` |
| 필수 | `services/backtest-service/tests/test_engine_and_harness.py::test_a_run_without_a_trade_records_the_new_entry_without_trade_features` | 6.4절 E8 | S3d 거래 없는 run, F5 backtest `auto` 선언 있음 |
| 필수(변경) | `services/signal-service/tests/test_signal_generation.py::test_live_bollinger_breakout_start_and_poll_paths[retry_after_nan]` | 6.4절 G1 `retry_after_nan`의 (1)~(3) | S3b 비유한 `poll` 뒤의 재시도, 시드에 NaN이 있는 `rewarm`의 실패, 명시적 `rewarm`의 성공 |

11.6절의 선택 계획(T6d, T16, T17, G1 `first_decision_nan`, `other_ok`)은 그대로 선택이다. 새 도우미는 `_FullRegistryManagedStrategy`, `_ReferenceFeed`,
`_SilentBreakoutStrategy`이고(4.2절), 모두 `test_engine_and_harness.py` 끝에 둔다(conftest.py의 importlib 제약, D21). (이 표의 필수 계획은 모두 작업
트리에 구현되었다. 그 뒤의 처리는 11.8절.)

### 11.8 Codex 제한 확인(`confirm7`)의 판정과 처리(2026-12-14)

검토: Codex `gpt-6.2-sol`, 11.7절을 반영한 이 문서와 11.7절의 필수 계획 시험이 구현된 작업 트리에 대한 제한 확인 한 번. 출력은
`<S>/codex/confirm7.out`이고, 마지막 답의 판정은 **"Blocking count: 1"**(B6, B7, H4)이며 Non-blocking은 아래 a~f의 여섯이다. 같은 답에서 Codex는
11.7절의 E7, S3a, F5, G1과 작은 정정이 구현되었고 검토한 새 시험과 바뀐 시험 가운데 동어반복인 것은 없다고 적었다. F5에는 남은 지적이 없다.
아래 "지적" 열은 그 답을 작업 세션이 이 단계에 넘긴 요약이고, "판정" 이후는 이 판이 코드와 실제 run(`<S>/probes/`, V45~V48)으로 다시 확인한
결과다. **이 판의 처리에 대한 Codex의 판정은 아직 없다.** 다음 단계가 지적 항목 확인을 받는다. 이 판은 설계 문서만 고쳤고 표준 문서, 제품 코드,
시험 파일은 고치지 않았다.

| # | 지적 | 판정 | 누구의 잘못과 맞는 사실 | 바꾼 곳 |
|---|---|---|---|---|
| Blocking | B6, B7, H4가 요약의 어느 필드가 바뀌는지를 넓게 적었다. 두 run이 따로 `evidence_complete`에서 실패하면 둘 다 `integrity_passed = false`, `integrity_status = diagnostic_only`이고 세 필드 가운데 `integrity_failed_json`만 바뀐다(`engine.py`의 요약 작성, 3025행 부근) | 맞음 | 11.7절 판의 잘못이다. B6은 "검사가 실패하면 ... `integrity_passed`, `integrity_status`, `integrity_failed_json`이 함께 바뀐다", B7은 "결과가 다르면 세 필드도 다르다", H4는 "`RunResult.integrity_status`와 세 필드는 결정성 결과가 같을 때만 같다"고 적어, 결정성 밖의 검사가 이미 실패한 경우를 빠뜨렸다. F6의 FAIL 노드와 8.1절의 S3d 요약 행도 같은 말을 되풀이했다. 맞는 사실: 세 필드는 최종 감사의 실패 목록 하나로 정해진다(`core_lib/eval/integrity.py` `check` 25~30행, `engine.py` 875~876행, 3025~3027행). `integrity_failed_json`은 두 실패 목록이 다를 때만 다르고, `integrity_passed`와 요약과 `RunResult`의 `integrity_status`는 한 run의 실패 목록만 비어 있을 때만 다르다. 그러니 결정성 결과가 다른 두 run에서 `integrity_failed_json`은 늘 다르고, 나머지 둘은 결정성 검사를 통과한 run이 다른 다섯 검사도 모두 통과할 때만 다르다(다섯 검사 결과가 두 run에서 같은 H4의 범위에서는 다섯 검사가 두 run 모두 통과할 때다). E7의 fixture로 `mismatched` 옛 hash run과 첫 새 hash run을 돌리면 실패 목록이 `["deterministic", "evidence_complete"]`과 `["evidence_complete"]`이고, 두 요약 payload는 `run_id`를 빼면 `evidence_hash`와 `integrity_failed_json`만 다르다(V45에서 재현). | 0.2절의 새 "요약의 integrity 세 필드" 표, B6(본문과 근거), B7(본문과 근거), 0.2절의 "바뀌지 않는 것" 문단, H4, F6의 FAIL 노드, S3d의 최종 감사 메시지, V45, 8.1절의 S3d 요약 행, 11.6절 7-1 행과 11.7절 지적 1 행(주석) |
| a | E7: 설계가 손절 배수와 보상 비율을 1.5로 적었지만 fixture는 둘 다 2.0으로 해석한다 | 맞음 | 11.7절 판의 잘못이다. V41과 6.4절의 E7이 `_DeclaringPinStrategy`의 선언(1.5, 1.5)을 run이 쓰는 설정으로 적었다. 맞는 사실: 빠진 manual 설정을 전략의 선언으로 채우는 `RunConfig._resolve_money_management`는 배포된 전략 id의 선언만 찾고(`run_config.py` 410~439행, `declarations.py` 41~45행), `breakout-fixture`는 배포된 id가 아니므로 `ManualMoneyManagementConfig`의 기본값 2.0과 2.0이 채워진다(`run_config.py` 49~50행). Evidence는 `resolved_config` 2와 2, `declared_by_strategy` 1.5와 1.5를 함께 적는다(V46에서 재현). 두 run이 같은 설정을 쓰므로 E7의 비교는 영향을 받지 않는다. | 6.4절 E7의 전략 항목, V41, V46, 4.2절의 `_DeclaringPinStrategy`, 8.1절의 `_managed_signal` 행 |
| b | 11.7절: E2는 `_mark_grid`를 앞으로 옮기는 것을 잡지 못한다. 그 순서를 잡는 실제 시험이 있으면 이름을 대고, 없으면 "이 순서를 잡는 시험은 없다"고 적어라 | 맞음 | 11.7절 판의 잘못이다. 11.7절 계획 표의 E2 `overflow` "덮는 경로"와 8.1절의 "S3a 평가 봉의 순서" 행이 E2 `overflow`가 그 순서를 본다고 적었다. E2 `overflow`의 평가 봉은 평범한 종가라 `_mark_grid`가 어느 순서에서도 실패하지 않는다. 맞는 사실: 그 순서를 잡는 실제 시험은 있다. 메모리에서 `_mark_grid`를 먼저 부르게 바꾸면 backtest-service 시험 가운데 `test_hashed_evidence_content_is_pinned_to_its_schema_version`(`test_engine_and_harness.py` 3889행) 하나만 실패하고 E1~E8은 모두 통과한다. 포지션이 열린 봉에서 `_track_excursions`가 앞 봉의 지표 mapping을 복사해 `TRADE_FEATURE_SNAPSHOT`의 `mae`, `mfe` 행과 Evidence 해시가 바뀌기 때문이다(V48에서 재현). 시험은 더하지 않았다. | 8.1절의 "S3a 평가 봉의 순서" 행, 6.4절 E2 `overflow`, 8.3절 끝 단락, S3a 그림의 `_mark_grid` 메시지, V48, 11.7절 계획 표의 E2 행(주석) |
| c | 0.4절: 범위 밖의 두 결과는 전부가 아니다. 상수 `2**500` 계열은 범위 밖에서 맞는 유한 밴드를 내고, 아주 큰 유한 mark는 SQLite 정수 변환 전에 반올림에서 `decimal.InvalidOperation`을 낼 수 있다 | 맞음 | 11.6절과 11.7절 판의 잘못이다. 0.4절이 "범위 밖에서는 계산값이 두 가지로 나온다"고 적어 두 결과를 전부처럼 적었고, 평가 봉 종가의 끝을 `scale_decimal`의 `OverflowError` 하나로 적었다. 맞는 사실: 지원 수치 범위는 충분 조건이다. 종가가 모두 `2**500`(약 `3.27e150`)인 60봉은 index 49부터 세 밴드가 종가와 같고 추세와 돌파가 0이며 두 경로가 같다(편차가 0이라 `m2`가 0으로 남는다). 실제 Engine에서 첫 평가 봉 종가가 `1e11`과 `1e19`이면 `scale_decimal`의 `OverflowError`, `1e20`과 `1e30`이면 그보다 앞서 `to_decimal(candle.close, quantizer=quantize_price)`(`engine.py` 1706행)의 `decimal.InvalidOperation`이다. Decimal 기본 문맥의 정밀도 28자리로는 정수부가 21자리 이상인 값을 소수 8자리로 반올림할 수 없기 때문이다(V47에서 재현). 표준 §3.13의 "이 범위 밖의 종가에 대해서는 값을 정의하지 않는다. 계산값은 ... 일 수도, ... 일 수도 있다"는 값을 정의하지 않는다고 먼저 적고 가능한 예를 드는 문장이라 고치지 않았다. | 0.4절(지원 범위 문단, 결과 (c), 평가 봉 문단, 마지막 문단), S3a 그림(정의역 안 갈래, `_mark_grid` 메시지), F4의 F4b 노드, 6.4절 E2 `overflow`, 8.1절의 새 rejected 행 둘, V47 |
| d | 6.4절과 11.7절의 G1 서술이 고치기 전의 단언을 지금의 것처럼 적는다. 같은 경계의 `rewarm` 실패(단계 (2))는 새 항목에 달려 있지 않다는 것도 적어라 | 맞음 | 이 설계 문서의 잘못이다. 11.7절 판이 "작업 트리의 구현은 ..."으로 그때의 단언(`_candles(54)`, `match="non-finite"`)을 적고 바꿀 것을 계획했는데, 구현 뒤에도 6.4절, 11.7절 지적 5 행, V42가 그 단언을 지금의 것으로 적은 채 남았다. 맞는 사실: 지금의 시험은 `_candles(105)`로 (1) identifier가 든 메시지의 `poll` 두 번과 `SignalStateRecoveryRequired`, (2) 53번 봉 경계의 `rewarm` 실패, (3) 103번 경계의 실패와 104번 경계의 성공을 단언한다. (2)는 새 항목을 빼고 EMA(9)만 선언해도 같은 `did not warm up`이고(53번 봉을 판단하는 시드의 마지막 봉이 NaN), 새 항목에 달린 것은 (1)과 (3)이다(V42를 다시 돌려 확인). 6.4절 (2)의 앞 판 문장은 이미 그렇게 적었으나 11.7절과 8.1절은 그렇지 않았다. | 6.4절 G1 `retry_after_nan`, V42, 8.1절의 S3b `rewarm` 행, 8.3절 끝 단락, 11.7절 지적 5 행의 판정과 계획 칸(주석) |
| e | N6이 옛 반올림 오차 문장을 되풀이한다 | 맞음 | 이 설계 문서의 잘못이다. 11.6절의 P-DOC와 11.7절이 표준 §3.13의 이력 의존 문단을 "오차 한계가 없다, 같은 값은 같은 첫 봉부터 계산할 때만 보장되고, 시작 봉이 달라도 같은 값을 낼 수 있지만 보장되지 않는다"로 바꿨는데, N6은 "반올림 오차 안에서만 같고"를 그대로 두었다. 표준 §3.13은 이미 맞으므로 고치지 않았다. | N6 |
| f | 8.2절의 작업 트리 수 8은 selector가 실제로 모으는 11이어야 한다 | 맞음 | 이 설계 문서의 잘못이다. 11.7절 판의 8은 계획 시험을 구현하기 전의 수였고, 구현 뒤 고치지 않았다. 맞는 사실: `.venv/bin/python -m pytest services/backtest-service/tests/test_engine_and_harness.py -k "bollinger or registering_an_indicator or all_mode or new_entry" --collect-only -q`는 "11/149 tests collected (138 deselected)"이고 E1, E2 넷, E3~E8을 모은다. core-lib 1,667, 연구 77, G1 10은 다시 모아도 같다. | 8.2절(머리 문단과 backtest 행), V44 |

**이 판이 더 찾은 것.**

- 11.7절의 필수 계획 시험(E2 `overflow`, E7, E8, G1 `retry_after_nan`의 변경)과 도우미 셋은 작업 트리에 구현되었는데, 문서의 상태 표시는
  `planned required`로 남아 있었다. 머리말, 0.1절, B8, H4, D21, 4절 범례, 4.2절, 6.1절의 C10과 C11, 6.4절, 8.1절의 범례와 행, 8.2절, 8.3절,
  10절을 `working tree`로 고쳤다. `--collect-only`와 시험 파일 읽기로 확인했다. C10과 C11의 `main` 대비 삭제 줄 0은
  `git diff --numstat main`(969줄과 302줄 추가, 삭제 0)으로 다시 확인했다.
- 5.2절은 "이 세 문단은 구현된 표준 §3.13의 문장과 같다"고 적었지만 표준의 "따라서 종가가 바뀌지 않는 계열에서도 계산값으로는 추세와 돌파가
  나올 수 있다"와 "이 표준은"이 빠져 있었다. 5.2절을 표준에 맞췄다.
- 평가 봉 종가가 약 `9.22e10`을 넘어 `_mark_grid`가 run을 끝내는 경로는 S3a 그림에 있었지만 8.1절에 행이 없었다. rejected 행으로 더했다.

### 11.9 Codex 제한 확인(`confirm8`)의 판정과 처리(2026-12-14)

검토: Codex `gpt-6.2-sol`, 11.8절을 반영한 이 문서와 작업 트리에 대한 제한 확인 한 번. 지시문은 `<S>/codex/confirm8.prompt`, 출력은
`<S>/codex/confirm8.out`이고, 마지막 답의 판정은 **"Blocking count: 1"**(B6, B7, H4)이다. 같은 답은 Non-blocking으로 여섯 항목(a~f)을 적었다.
그 가운데 a(E7과 V46), d(G1), e(N6과 5.2절), f(8.2절의 수 11과 작업 트리 표시)는 11.8절의 처리가 맞음을 확인한 것이고, b(순서 시험 정정)와
c(범위 밖 결과)는 11.8절의 처리를 확인하면서 새 잘못 셋을 적었다. 아래 표의 a~c는 그 셋이며 Codex 항목 기호와 다르다. Codex는 0.2절의
"요약의 integrity 세 필드" 표, V45, F6, S3d와 11절의 필드 단위 설명이 맞다고 적었다.

**이 판의 처리에 대한 Codex의 판정은 이 절 끝에 적은 confirm9다**(Blocking 0). 아래 "판정" 이후는 이 판이 코드와 실제 run(`<S>/probes/`,
V48~V50)으로 다시 확인한 결과다. 이 판은 설계 문서만 고쳤고 표준 문서, 제품 코드, 시험 파일은 고치지 않았다. 고친 곳의 다이어그램(S3a, S3d, F6)과
8.1절의 시험 계획 표는 서로 맞췄으며, 새 시험은 계획하지 않았다.

| # | 지적 | 판정 | 누구의 잘못과 맞는 사실 | 바꾼 곳 |
|---|---|---|---|---|
| Blocking | B7과 H4가 저장되는 `backtest_summary` 행이 `run_id`와 `computed_at` 밖에서 같다고 조건 없이 적었다. 그 같음은 두 run의 최종 감사 실패 목록(곧 `integrity_failed_json`)이 같을 때만 성립한다. H4의 "요약 payload 때문에 생기는 카탈로그 차이는 `backtest_run.evidence_hash`뿐"도 같은 조건이 없다(Codex는 데이터베이스 없이 SQL 매개변수를 잡아, 다른 `integrity_failed_json`이 `backtest_summary`에 저장됨을 확인했다) | 맞음 | 11.8절 판의 잘못이다. 11.8절은 요약 payload의 integrity 필드는 고쳤지만, B7 끝의 "같은 조건에서 저장되는 `backtest_summary` 행은 `run_id`와 `computed_at`을 빼면 같다"와 H4의 "곧 저장되는 `backtest_summary` 행은 ... 같고, 요약 payload 때문에 생기는 카탈로그 차이는 `backtest_run.evidence_hash`뿐이다"를 남겼다. B7의 문장은 바로 앞의 E7 fixture 경우를 가리키는 것으로 읽혀 그 경우에 틀리고, H4의 문장은 결정성 결과가 다른 경우까지 이어지는 결론처럼 적혀 있었다. 맞는 사실: `upsert_summary`는 요약 payload의 키 가운데 `_SUMMARY_FIELDS`에 있는 것을 같은 이름의 `backtest_summary` 열에 그대로 쓰고 integrity 세 키는 그 목록에 있다(`catalog_store.py` 83~135행, 381~393행). 그러니 저장 행이 `run_id`와 `computed_at` 밖에서 같은 것은 두 run의 실패 목록이 같을 때뿐이고, H4의 범위에서는 그때 요약 payload 때문에 생기는 카탈로그 차이가 `backtest_run.evidence_hash`뿐이다. 실패 목록이 다르면 저장 행도 다르다: E7의 fixture에서는 `integrity_failed_json` 열 하나, V40의 72시간 fixture에서는 `integrity_passed`, `integrity_status`, `integrity_failed_json` 세 열이다(V49에서 실제 `upsert_summary`로 재현). 같은 조건을 자체 점검으로 더 찾았다. H5가 새 항목을 해석하지 않는 run의 저장 행과 `RunResult.integrity_status`를 조건 없이 같다고 적었는데, 그런 run도 결정성 결과는 catalog 이력에 달려 있다. B6의 필드 칸은 `detail_json`만 적었는데 결정성 결과가 다르면 그 행의 `passed`도 다르다(V40). 0.3절 끝의 "바뀌어도 되는 것: B1~B8뿐"도 결정성 결과가 같을 때의 말이다. 저장 행 자체를 비교하는 시험은 없고, 실패 목록이 같을 때의 같음은 E1 (3)의 payload 단언과 `upsert_summary`의 코드에서 따른다. | B6(필드 칸과 본문), B7(본문 끝과 근거), 0.2절 "요약의 integrity 세 필드" 머리 문단, 0.3절 끝 문단, H4, H5, F6의 FAIL 노드, S3d 그림의 catalog 메시지, 6.4절 E1 머리, 8.1절의 S3a `auto`, S3a `all`, S3d 요약 행, 새 V49, 머리말의 probe 표 |
| a | 8.1절 S3a의 큰 평가 봉 종가 행이 크기 변환이 실패하는 때를 넓게 일반화했다. 작은 포지션이 열린 봉에서 mark가 `1e11`이면 `_mark_grid`는 끝까지 돌고, 보류한 POSITION 행이 나중에 기록될 때 실패한다(Codex c 항목, `engine.py` 1715행 부근) | 맞음 | 11.8절 판의 잘못이다. 0.4절이 "평가 봉 종가가 약 `9.22e10`을 넘으면 run이 그 봉에서 끝난다", "아니면 `_mark_grid`가 run을 끝내며"라고 적었고, 8.1절 행과 S3a 그림의 메시지가 그대로 따랐다. 그 판의 probe는 포지션이 없는 첫 평가 봉만 바꿨다. 맞는 사실: Evidence 행의 Decimal 값은 기록할 때 `1e8`배로 바뀌고, 포지션과 진행 중인 거래가 있으면 `_mark_grid`는 POSITION 행을 거래 기록에 보류하며(`engine.py` 1722~1725행) 거래가 끝날 때 `_complete_trade`가 기록한다(1646~1647행). 실제 Engine에서 포지션이 열린 봉의 종가를 `1e11`로 바꾸면, 수량 0.01에서는 `_mark_grid`가 끝까지 돌고 run이 이어지다가 청산 체결의 `step_open`에서(청산하지 않으면 `finalize`의 END_OF_DATA 청산에서) `OverflowError`로 끝나고, fixture 기본 크기에서는 그 봉의 `_mark_grid`가 PORTFOLIO_PNL 기록(1727행)에서 같은 예외로 끝난다(V50에서 재현). `1e20` 이상의 `decimal.InvalidOperation`은 mark를 만드는 줄(1706행)에서 나며 관찰한 것은 포지션이 없는 봉이다. 포지션이 있는 봉에서는 `step_open`의 `walk_triggers`가 같은 봉의 가격을 먼저 다루므로 예외의 자리를 확인하지 않았다(0.4절에 그렇게 적었다). | 0.4절의 평가 봉 문단과 그 아래 목록과 마지막 문단, S3a 그림의 `_mark_grid` 메시지(보류 갈래를 `opt`로 나눔), S3d 문단과 그림, 8.1절의 S3a 행, 새 V50, 머리말의 probe 표 |
| b | V47이 probe가 첫 평가 봉의 종가만 바꿨다고 적었으나 그 봉의 OHLC 네 값을 바꿨다(Codex c 항목) | 맞음 | 11.8절 판의 잘못이다. 맞는 사실: `probes/range_outcomes_probe.py`는 첫 평가 봉을 `replace(first, open=value, high=value * 1.5, low=value * 0.5, close=value)`로 바꿨다. 그 봉에는 아직 포지션이 없다(진입 체결은 다음 봉의 `step_open`이다). | V47 |
| c | V48이 행 전체가 해시에서 빠지는 `deterministic` 행의 `current_evidence_hash` 차이를 빠뜨렸다. 해시 대상에 대한 서술은 맞다(Codex b 항목) | 맞음 | 11.8절 판의 잘못이다. 그 판의 `probes/mark_grid_first_tables.py`는 표마다 처음 다른 행만 출력해, `INTEGRITY_CHECK`에서는 `checked_at`만 다른 첫 행이 보이고 `deterministic` 행의 `detail_json` 차이가 보이지 않았다(다시 돌려 확인). 맞는 사실: 모든 Evidence 표의 모든 행을 비교하면 차이는 `BACKTEST_RUN_LOCAL.created_at`, `INTEGRITY_CHECK.checked_at`(6행), `deterministic` 행 `detail_json`의 `current_evidence_hash` 하나(`passed`는 둘 다 1), `TRADE_FEATURE_SNAPSHOT.features_json`(`mae`, `mfe` 2행)이다(`probes/mark_grid_first_all_rows.py`). 해시 대상 차이가 `features_json`뿐이라는 V48의 결론과 8.1절의 "S3a 평가 봉의 순서" 행은 바뀌지 않는다. | V48, 머리말의 probe 표 |

**자체 점검.** B6, B7, H4, H5, 0.2절, 0.3절, 6.4절의 E1, 8.1절과 다이어그램에서 저장 행이나 요약 payload의 같음과 배타성을 말하는 문장("같다",
"뿐이다", "만 다르다", "키만", "only")을 `_SUMMARY_FIELDS`, `_RUN_INSERT_FIELDS`, `Engine._summary`와 견줬다. 조건을 더한 곳은 위 Blocking 행의
"바꾼 곳"에 적었고, 그 밖에 B7의 두 fixture 문장에 `run_id`를 더하고("`run_id`와 `evidence_hash` 말고"), H4의 "integrity 세 필드는 결정성 결과에
따라 다르다"를 "다를 수 있다"로 고쳤으며, H4의 `register` 인용 줄을 실제 정의 줄인 273행으로 고쳤다(앞 판은 271행). 조건 없이 남긴 같음 문장은 시험이나 probe가 그 조건에서 본 것을 적은 문장이다: E1 (1), (3), (5), (9)는 run마다 새
시험용 catalog에서의 단언이고(6.4절 E1 머리에 조건을 적었다), V18, V40, V45, V49, V50은 fixture를 적은 관찰이다. `_RUN_INSERT_FIELDS`로 쓰이는
`backtest_run` 열은 결정성 결과와 무관하다(`register`는 run 메타와 발급한 `run_id`, `run_seq`, `evidence_path`만 쓰고(273~317행), 결정성
기준을 읽는 `determinism_reference`(537~641행)가 쓰는 열은 `source_data_hash` 하나다, `catalog_store.py` 556~566행). 요약 payload의 `profile_status` 키는 `_SUMMARY_FIELDS`에도 `backtest_run` UPDATE에도
없어 저장되지 않는다(V49). 11절의 지난 판정 기록(11.1~11.8절)은 이력이라 고치지 않았다.

**confirm9 판정(Codex `gpt-6.2-sol`, reasoning effort xhigh, 한정 확인 한 번).** Blocking count: 0. confirm8의 Blocking(B7, H4의 저장 행 같음 조건)은 해결로 판정되었다. 남은 Non-blocking 지적은 이 판(11.9절)에서는 고치지 않고 알렸으며, 11.10절이 처리한다: (1) H5의 서술이 필드별로는 더 정확할 수 있다(두 run이 다른 검사에 실패하면 `integrity_passed`와 `integrity_status`는 결정성 결과가 달라도 각각 같을 수 있다. 표, 0.3절, F6, S3d의 필드별 규칙이 맞다). (2) 0.4절과 S3a에 오류 둘이 남아 있다: 기본 크기의 열린 포지션과 `1e19` mark에서는 크기 변환 전에 `position_value`에서 `decimal.InvalidOperation`이 나므로 "`1e20` 아래는 `OverflowError`"라는 일반화에 조건이 필요하고, S3a 그림은 `PORTFOLIO_PNL` 기록을 최대 변동 추적과 POSITION 행 보류보다 앞에 그렸으나 Engine은 그 둘을 먼저 한다(`engine.py` 1704행 부근). 두 가지 모두 실제 동작(run이 멈춘다)과 시험의 단언은 바뀌지 않는다.

### 11.10 Codex 제한 확인(`confirm9`)의 Non-blocking 지적과 처리(2026-12-16)

검토: Codex `gpt-6.2-sol`, reasoning effort xhigh(출력 머리의 `model:`과 `reasoning effort:` 줄로 확인), 11.9절을 반영한 이 문서에 대한 제한
확인 한 번. 지시문은 `<S>/codex/confirm9.prompt`, 출력은 `<S>/codex/confirm9.out`이고, 마지막 답의 판정은 **"Blocking count: 0"**이다(11.9절 끝).
같은 답의 Non-blocking 네 항목 가운데 둘(B7, H4, V49의 확인과 V47, V48, 11.9절의 확인)은 이 문서가 맞음을 확인한 것이고, 나머지 둘이 고칠
것을 적었다. 아래 표의 a~c는 그 둘에서 나온 지적 셋이며 Codex 항목 기호와 다르다. "판정" 이후는 이 판이 코드와 실제 run
(`<S>/probes/open_position_mark_scan_probe.py`, V50의 둘째 관찰)으로 다시 확인한 결과다. 이 판은 설계 문서만 고쳤고 표준 문서, 제품 코드, 시험
파일은 고치지 않았다. 고친 곳의 다이어그램(S3a, S3d)과 8.1절의 시험 계획 표는 서로 맞췄으며, 새 시험은 계획하지 않았다. 이 판의 처리에 대한
Codex 확인은 이 판을 쓸 때 아직 없었다.

| # | 지적 | 판정 | 누구의 잘못과 맞는 사실 | 바꾼 곳 |
|---|---|---|---|---|
| a | H5가 integrity 세 필드를 필드별로 적지 않았다. 결정성 결과가 같아야 하는 것은 integrity 비교 전체이고, 두 run이 다른 검사에서 함께 실패하면 `integrity_passed`와 `integrity_status`는 결정성 결과가 달라도 각각 같을 수 있다. 0.2절의 표, 0.3절, F6, S3d의 필드별 규칙은 맞다 | 맞음 | 11.9절 판의 잘못이다. 그 판의 자체 점검이 H5에 "요약 payload와 `backtest_summary`의 integrity 세 필드, `RunResult.integrity_status`에는 이 조건(결정성 결과가 같음)이 필요하다"와 "결정성 결과가 다르면 이 세 필드는 표대로 다르다"를 더했는데, 두 문장 모두 세 필드를 한 덩어리로 다뤄 필드별 규칙과 어긋났다. 맞는 사실: 세 필드는 최종 감사의 실패 목록 하나로 정해진다(`core_lib/eval/integrity.py` `check` 25~30행, `engine.py` `Engine.finalize` 875~876행, `Engine._summary` 3025~3027행). H5의 전제에서는 결정성 밖의 다섯 검사 결과가 두 run에서 같으므로, `integrity_failed_json`(요약 payload의 키와 `backtest_summary` 열)은 결정성 결과가 같을 때만 같고 다르면 늘 다르다. `integrity_passed`와 `integrity_status`(요약 payload, `backtest_summary` 열, `RunResult`)는 결정성 결과가 같으면 같고, 결정성 결과가 달라도 다섯 검사 가운데 하나 이상에서 두 run이 함께 실패하면 둘 다 `false`와 `diagnostic_only`로 같으며, 다섯 검사가 두 run 모두 통과할 때만 다르다(V40, V45, V49). | H5 |
| b | 0.4절, S3a 그림, 8.1절의 S3a 큰 종가 행의 "종가가 약 `9.22e10`보다 크고 `1e20`보다 작으면 `scale_decimal`의 `OverflowError`"라는 일반화에 조건이 필요하다(V47과 V50은 11.9절 판에서 이미 구체적인 경우만 적었다). 기본 크기의 열린 포지션과 `1e19` mark에서는 크기 변환 전에 `position_value`에서 `decimal.InvalidOperation`이 난다 | 맞음 | 이 설계 문서의 11.8절과 11.9절 판의 잘못이다. 11.8절 판이 포지션이 없는 봉의 관찰(`1e11`, `1e19`의 `OverflowError`와 `1e20`, `1e30`의 `decimal.InvalidOperation`)을 종가 크기 구간의 규칙으로 적었고, 11.9절 판은 포지션에 따른 하위 목록을 더하면서도 그 구간 규칙을 남겼다. 맞는 사실: 평가 봉 종가가 약 `9.22e10`을 넘으면 run은 예외로 실패하지만(늦어도 그 mark를 담은 POSITION 행이 기록될 때), 예외의 종류와 자리는 종가의 크기와 열린 포지션에 따라 다르고 관찰한 경우에는 같은 봉의 high에도 따랐다. 같은 fixture에서 다시 돌리면 수량 10의 선물 포지션과 종가 `1e19`(high `1e19`, 그리고 진입 봉에서 high `1.5e19`)는 `_mark_grid` 1710행, `position_value`(`accounting.py` 14행), `quantize_amount`에서 `decimal.InvalidOperation`이다(Codex의 재현과 같다). 같은 반올림이 다른 자리에서도 났다: 종가와 high `9.99e19`는 `update_price`(1708행), 진입 뒤의 봉에서 high `1.5e19`는 `_track_excursions`(1709행). 11.9절 판이 "확인하지 않았다"고 적었던 포지션이 열린 봉의 high `1e20` 이상은 `_mark_grid`에 닿기 전에 `step_open`(진입 체결의 matcher 643행, 또는 `walk_triggers` 663행)에서 `decimal.InvalidOperation`이다(V50의 둘째 관찰). 원인은 모두 Decimal 기본 문맥의 28자리 정밀도로는 정수부가 21자리 이상인 값을 소수 8자리로 반올림할 수 없다는 것이다(`core_lib/types/money.py` 15~28행). 이 판은 새 구간 규칙을 세우지 않고 관찰한 경우만 적었다. | 0.4절(평가 봉 문단과 그 아래 관찰 목록을 다시 씀), S3a 그림(`step_open`의 `opt`, `_mark_grid` 메시지와 Note), 8.1절의 "S3a 평가 봉 종가가 약 `9.22e10`을 넘는 경우" 행, V47(포지션이 없는 봉의 관찰이며 구간 규칙이 아님을 적음), V50(둘째 관찰과 코드 인용), 머리말 |
| c | S3a 그림이 `PORTFOLIO_PNL` 기록을 excursion 갱신과 POSITION 행 보류보다 앞에 그렸다. Engine은 그 둘을 먼저 한다(Codex의 `1e11` 재현에서는 PORTFOLIO_PNL 기록이 실패할 때 보류 행이 하나 있었다) | 맞음 | 11.9절 판의 잘못이다. 그 판이 `_mark_grid` 메시지를 고치면서 PORTFOLIO_PNL 기록을 앞에 두고 보류와 excursion 갱신을 그 뒤의 `opt`로 그렸다. 이 판의 자체 점검으로 S3d 그림의 `opt each marked bar`도 POSITION 행 보류를 excursion 갱신보다 앞에 그린 것을 찾았다. 맞는 사실(`engine.py` `_mark_grid` 1704~1749행): mark(1706행), 포지션이 있으면 `update_price`(1708행)와 `_track_excursions`(1709행, 진입 봉에서는 바로 돌아간다, 2415~2416행), `position_value`와 `recompute`, 최고 equity와 drawdown(1710~1714행), POSITION 행을 만들어 보류하거나 바로 기록(1715~1725행), 마지막으로 PORTFOLIO_PNL 기록(1726~1748행)과 equity 곡선(1749행) 순서다. 이 순서는 이 변경이 바꾸지 않는 기존 코드이고, `_mark_grid` 안의 순서 자체를 잡는 시험은 이 판이 확인하지 않았다. 실제 동작과 시험의 단언은 바뀌지 않는다. | S3a 그림(`_mark_grid`를 다섯 단계로 다시 그림), S3a 머리 문단, 0.4절의 평가 봉 문단(순서 목록), S3d 문단과 그림, 8.1절의 "S3a 평가 봉의 순서" 행 |

**이 판이 더 찾은 것.**

- 머리말의 `<S>/codex/` 목록에 11.10절이 처리한 확인의 `confirm9.out`과 `confirm9.prompt`가 빠져 있었다. 더했다.
- probe는 저장소의 시험 모듈을 import만 했고, run마다 scratch에 Evidence 디렉터리를 만들고 지웠으며, catalog는 메모리 시험용을 썼고 데이터베이스에 연결하지 않았다(Evidence SQLite만 scratch에 열었다).
  저장소 안에 이날 새로 쓰인 바이트코드가 없음을 `find services scripts -name '*.pyc' -newermt '2026-12-16 00:00'`(0개)로 확인했다. probe 뒤의
  `git status --porcelain --untracked-files=all`은 이 문서의 변경 말고는 시작할 때와 같다(`?? .env.bak-m4pro`).
- 11절의 지난 판정 기록(11.1~11.8절)은 이력이라 고치지 않았다. 11.9절은 판정이 없다는 문장(confirm9가 바로 그 절 끝에 있다)과 confirm9의
  Non-blocking을 "고치지 않고 알린다"고 적은 문장만 고쳤다.

**confirm10 판정(Codex `gpt-6.2-sol`, reasoning effort xhigh, 한정 확인 한 번).** Blocking count: 0. 11.10절이 고친 a~d는 모두 확인되었다. Non-blocking으로 지적된 세 문장(머리말의 "제품 코드는 `main`과 같다"가 너무 넓음, 11.10절 행 b가 V47과 V50의 옛 서술을 잘못 짚음, probe 문장의 데이터베이스 범위)은 그 문장만 위와 같이 고쳤고 Codex 확인은 다시 받지 않았다.
