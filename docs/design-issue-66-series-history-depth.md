# 이슈 #66 설계: 선언한 series의 이전 봉 값 창(`history_depth`)

- 이슈: GitHub #66 [05] (Project "trading-system-v2 초기 런칭")
- branch: `feat/issue-66-series-history-depth`
- 분류: money-path(`.claude/OBJECTIVE.md`). 전략이 받는 입력, Engine과 signal-service의 warm-up, Evidence의
  `INDICATOR_SNAPSHOT` 기록이 바뀐다.
- 이 문서는 설계 단계(stage 2)의 산출물이다. 설계 리뷰(stage 3)의 지적과 그 처리는 11절에 둔다.
- 이슈 본문의 첫째 선택지(이전 값을 입력으로 넘기고 전략은 stateless로 둔다)를 택한다. 둘째 선택지(전략용
  상태 저장소)는 필요하지 않다. 이유는 9절에 있다.

---

## 0. 요약

### 0.1 지금 잘못된 것

1. **전략은 series마다 판단 봉의 값 하나만 받는다.** `Engine.step_close`가 `"indicators":
   dict(self._indicator_values)`를 넘기고(`services/backtest-service/backtest_service/engine/engine.py`
   683–702행), `Engine._update_indicators`는 key마다 마지막 값 하나만 남긴다(같은 파일 2280–2365행).
   `services/core-lib/core_lib/capabilities.py`의 `series.history_depth`가 이것을 값 1로 기록한다(268행 이하).
   그래서 두 series의 교차, 가격과 밴드의 교차 뒤 리테스트 같은 규칙을 판단할 수 없고, 배포된 전략 셋의
   docstring(`bollinger_rsi_reversion.py`, `macd_ema200_zero_line.py`, `supertrend_ema200_flip.py`)과 문서 07의
   기록표 두 행(`docs/samples_for_strategy_agent/07.Orange_Web3_Band_Retest.md` 341행과 344행)이 이 항목을 근거로
   "능력 부재로 강제됨"을 적었다. `bollinger_band_breakout.py`의 docstring은 같은 항목을 인용하되 그 series가 이전
   봉 비교를 스스로 계산해 이 항목에 걸리지 않는다고 적었다.
2. **규범 문서의 한 문장이 이미 틀렸다.** `docs/strategy-authoring-contract.md` 608–612행은 "선언은 `name`과
   `params` 둘만 받고 그 밖의 key가 있으면 거부한다"고 적지만, `series_descriptor_parts`는 이미 `timeframe`도
   받는다(`services/core-lib/core_lib/series/__init__.py` 18–40행). 이 설계가 그 문장을 함께 고친다.
3. **(발견, 이 이슈에서 고치지 않음) signal-service의 다른 timeframe series는 backtest와 다른 구간에서 시드된다.**
   backtest는 그 흐름에서 실행 시작 시각까지 마감된 봉 가운데 마지막 R개(1절의 기호)만 남겨 시드한다
   (`engine.py` 486–492행, 609–620행). signal-service는 `_series_history`가 poll 경계까지 돌려준 봉 전부로
   시드한다(`services/signal-service/signal_service/application/service.py` 254–275행). 운영 피드의 조회에는 상한만
   있고 하한과 `LIMIT`이 없다(`signal_service/infrastructure/data_feed.py` 21–29행). EMA처럼 상태를 이어 가는
   series는 시드 길이에 따라 같은 봉의 값이 달라지므로(0.2절의 측정), depth 1에서도 두 경로의 다른 timeframe
   series 값은 다를 수 있다. 또 poll 경계는 판단 봉의 마감보다 늦을 수 있으므로, 실행 흐름의 봉이 늦게 들어오면
   판단 봉 마감 뒤에 마감된 상위 봉이 그 시드에 들어갈 수 있다. 이 설계는 이 차이를 고치지 않고, 그 대신 signal
   생성이 다른 timeframe의 `history_depth` 2 이상을 거부한다(2.7절).
4. **(발견, 이 이슈에서 고치지 않음) 유한성 검사가 두 경로에서 다르다.** Engine의 `_assert_finite_indicator`는
   registry가 정의하지 않는다고 적은 출력(지금은 Bollinger `percent_b` 하나)의 비유한 값을 통과시킨다. NaN뿐 아니라
   무한대도 통과한다(`engine.py` 2368–2391행). signal-service의 같은 이름의 함수는 모든 비유한 값을 거부한다
   (`service.py` 833–841행). 이 설계는 창을 선언한 series에 한해 signal-service도 Engine의 규칙을 쓰게 하고(2.8절),
   depth 1의 검사는 두 경로 모두 그대로 둔다.
5. **(발견, 이 이슈에서 고치지 않음) 실패한 signal poll 뒤의 poll은 같은 봉을 다시 처리한다.** `_process`는 캔들을
   `_confirmed`에 붙이고 series 상태를 갱신한 뒤 `analyze`를 부르며, `_last_close`는 `analyze`가 돌아온 뒤에야
   옮긴다(`service.py` 426–483행). runner는 `SignalStateRecoveryRequired`가 아닌 예외를 기록하고 다음 poll로
   넘어가므로(`signal_service/application/runner.py` 143–186행), 다음 poll이 같은 봉을 다시 처리하고 상태를 이어
   가는 series는 같은 봉으로 두 번 갱신된다. 기존 시험 `test_live_bollinger_breakout_start_and_poll_paths`의
   `retry_after_nan` 경우가 같은 봉의 재시도를 고정한다(`test_signal_generation.py` 1390–1430행). 이 설계는 창을
   가진 세션만 이 경우를 다시 데우기로 돌리고(2.7절), 창이 없는 세션은 그대로 둔다.
6. **(발견, 이 이슈에서 고치지 않음) 실행 timeframe의 paired series가 참조 봉이 빠진 봉을 지나면 Evidence 감사가
   실패한다.** 참조 봉이 없는 판단에서 Engine은 이전 쌍의 값을 그 원천 봉의 시각으로 다시 기록하고(`engine.py`
   2320–2363행), `_indicator_failures`는 실행 timeframe series의 `feature_ts`가 판단 봉의 마감과 같기를
   요구한다(`backtest_service/adapters/evidence_sink.py` 884–935행). paired series의 depth를 거부하는 이유 가운데
   하나다(2.1절).
7. **(발견, 이 이슈에서 고치지 않음) 실패한 `rewarm` 뒤의 signal 세션은 다시 데워지지 않는다.** `rewarm`은 `_config`를
   비운 뒤 `start`를 부른다(`service.py` 281–302행). `start`가 `self._config = config`(195행) 이전에 실패하면 다음
   poll은 `_require_config`의 "signal generation session is not started"를 내고(311행, 849–852행), 그 뒤에
   `_last_close`를 옮기기 전에 실패하면 "signal generation session has no processed candle"을 낸다(313–315행). 둘 다
   `SignalStateRecoveryRequired`가 아니므로 runner는 기록만 하고(`runner.py` 174–186행) 다시 `rewarm`을 부르지
   않는다. 이력 읽기의 일시 오류 하나로 세션이 멈춘다. `start`가 `_last_close`를 옮긴 뒤(479행)에 실패하면, 곧 결과
   검사, 결정의 구체화, 시각 검사, 저장할 신호 만들기, 저장, 발행(486–499행)에서 실패하면, `rewarm`은 예외를 내고 runner는
   `signal_rewarm_failed`를 기록하지만 세션은 `_config`와 `_last_close`를 가지므로 다음 poll은 그 cursor에서 지금의
   poll 검사를 그대로 거친다(304–336행). 새 봉이 없으면 판단 없이 돌아오고, 새 봉이 하나면 그 봉을 처리하며, 공백
   보고가 있거나 새 봉이 둘 이상이면 `SignalStateRecoveryRequired`를 내어 runner가 `rewarm`을 다시 부른다. 이 설계는
   창을 가진 세션에서만 `_last_close` 이전에 실패한 `rewarm`을 다음 poll에서 다시 시도하게 하고(2.7절), 창이 없는
   세션은 그대로 둔다.

### 0.2 확인한 것

| 사실 | 근거 |
|---|---|
| `series_descriptor_parts`는 key 집합이 `{name, params}` 또는 `{name, params, timeframe}`일 때만 받고, key 집합, name, params, timeframe 순서로 검사해 세 값을 돌려준다 | `core_lib/series/__init__.py` 18–40행 |
| 그 함수의 직접 호출자는 `split_series_descriptors`, `series_specs_from_descriptors`, `reconciliation._indicator_identities`, `RunConfig._validate_explicit_indicators`, 그리고 시험 하나다 | `series_resolution.py` 127·155행, `reconciliation.py` 179행, `run_config.py` 478행, `test_engine_and_harness.py` 7631–7635행 |
| 거부 문구 "series descriptor must contain exactly name, params, and optional timeframe"를 두 시험이 정규식으로 고정한다 | `services/core-lib/tests/test_series_resolution.py` 317행, `services/backtest-service/tests/test_engine_and_harness.py` 7631–7635행 |
| `ResolvedSeriesSpec`은 `spec`과 `timeframe` 두 필드의 frozen, slots dataclass이고 `min_history`, `undefined_outputs`, `needs_reference_series`는 property다 | `series_resolution.py` 32–84행 |
| `series_specs_from_descriptors`는 선언마다 원래 선언을 `series_descriptor_parts`로 읽고 timeframe을 해석한 뒤, 정규화한 선언을 `split_series_descriptors`로 registry에 보낸다. 그 뒤 registry 순서로 정렬하고 `(identifier, timeframe)`가 같은 것 가운데 첫째만 남긴다 | `series_resolution.py` 145–189행 |
| `resolve_series_specs`는 mode와 무관하게 `declared`와 `explicit`를 `split_series_descriptors`로 검사한다. 이 검사는 key 모양, timeframe, registry 이름의 소유만 보고 params 조합은 보지 않는다. `auto`와 `explicit`는 고른 선언을 끝까지 해석하고, `all`은 등록된 지표 전부를 실행 timeframe으로 만들고 선언한 패턴만 끝까지 해석한다. 그래서 `all`에서는 다른 timeframe으로 선언한 지표가 선택되지 않고, 알려진 이름에 등록되지 않은 params 조합도 통과한다 | `series_resolution.py` 112–142행, 192–253행 |
| `series_resolution.py`가 가져올 수 있는 core-lib 구성 요소는 `indicators`, `patterns`, `series`뿐이고, `core_lib.series`는 `candles`와 `types`를 가져올 수 있다. `core_lib.series`는 이미 `core_lib.candles`의 `_TIMEFRAME_PATTERN`을 가져온다. `timeframe_duration`은 `core_lib.candles`에 있다 | `services/core-lib/tests/test_no_reduplication.py` 171–222행, `core_lib/series/__init__.py` 6행, `core_lib/candles.py` 29–37행 |
| core-lib의 mypy는 strict다. `Mapping[str, object]`의 `get`은 `object`를 돌려준다 | `services/core-lib/pyproject.toml` |
| Engine은 흐름마다 필요한 봉 수를 `_warmups_by_stream`에서 정하고, `_load_histories`가 `_read_histories`와 `_short_warmups`를 불러 bounded 읽기가 짧으면 경계를 풀고 다시 읽는다. 흐름 preload는 그 수로 자른다 | `engine.py` 486–492행, 1930–2014행 |
| Engine `preload`의 호출 순서: 실행 timeframe의 한 종목 series는 `seed(preload)`(preload 목록 그 객체) 뒤 `warmed_up`을 한 번 읽는다. 다른 timeframe series는 `seed(preload[:-1])`, `update(preload[-1])`, 유한성 검사 뒤 `warmed_up`을 한 번 읽는다. paired series는 마지막 쌍으로 같은 일을 한다 | `engine.py` 587–623행 |
| `_update_indicators`는 흐름별로 판단 봉 마감까지 닫힌 원천 봉마다 `update`하고, 이어서 paired series를 갱신하고, 해석된 series 순서로 key당 `INDICATOR_SNAPSHOT` 한 행을 `is_warmup` False로 남긴 뒤 `_indicator_values`를 그 순서로 다시 만든다. 이 순서가 `analyze`가 보는 key 순서다 | `engine.py` 2280–2365행 |
| `step_close`는 `DecisionIntent`의 `HOLD`를 기록하고, 그 밖의 결정(`EXIT` 포함)은 `_managed_signal`로 보내며, 옛 `TradingSignal`은 `_handle_signal`로 보낸다 | `engine.py` 703–723행, 1158–1180행 |
| `_indicator_values`는 전략 입력 말고도 `_money_management_volatility`와 `TRADE_FEATURE_SNAPSHOT`이 읽는다 | `engine.py` 1256행(`_money_management_volatility`), 1430행, 1667행, 2427행 |
| `normalized_bytes`는 `HASH_TABLES`를 직렬화하되 `run_id`, `backtest_run_id`, `BACKTEST_RUN_LOCAL`의 다섯 열, `INTEGRITY_CHECK.checked_at`을 빼고 `deterministic` 검사 행을 뺀다. `INDICATOR_SNAPSHOT`은 `snapshot_seq`, `is_warmup`을 포함해 해시된다. 스키마 판은 "1.13.0"이다 | `evidence_sink.py` 672행 이하, `evidence_schema.py` 72–116행 |
| `config_hash`는 순서가 있는 `resolved_indicators_json`과 `engine_version`, `core_lib_version`을 포함한 입력의 해시다 | `backtest_service/adapters/catalog_store.py` 21행의 `_CONFIG_HASH_FIELDS` |
| `INDICATOR_SNAPSHOT.is_warmup` 열은 있고 지금은 언제나 0이다. `(indicator_key, feature_ts)` 색인은 유일하지 않다. `value`와 `value_json` 가운데 정확히 하나가 차 있고 `candle_close_time ≤ feature_ts`다 | `evidence_schema.py` 274–291행 |
| Evidence 감사 `_indicator_failures`는 `is_warmup = 0`인 행만 세고, 실행 timeframe key의 `feature_ts` 목록이 판단 봉 격자와 같기를 요구한다 | `evidence_sink.py` 884–935행 |
| `resolved_indicators_json`을 읽는 `_indicator_timeframes`, `_expected_indicator_keys`, `test_strategy_contract_engine_layer.py`의 `_resolved_for_the_strategy`는 `name`, `params`, `timeframe`을 읽고, web 비교 화면의 `resolvedSeries`는 그 셋과 `version`을 읽는다. 다른 key는 무시한다. web-api 모델은 `JsonValue`다 | 각 파일, `apps/web/src/pages/comparison-page.tsx` 85행 이하, `services/web-api/web_api/models.py` |
| signal `start`는 언제나 `{"mode": "manual"}`(전략 params의 manual 설정만 옮긴 것)로 `AdapterManager.create_runtime`을 부른다. `create_runtime`은 전략이 자금관리를 지원하지 않으면(`MoneyManagementSupport.supported`가 빈 tuple) 정책 없이 돌아오고, 지원하면 manual 정책을 붙이며, 지원 목록이 있는데 결정 형식이 `TradingSignal`이거나 지원 목록에 `manual`이 없으면 `ValueError`를 낸다. `start`는 붙은 정책의 `"strategy"` 요구를 전략 선언에 더해 `auto` mode로 해석하고, 정책 요구의 `min_history`를 그 흐름의 필요 봉 수에 넣는다. 실행 흐름은 `decision_window[:-1]`(R봉)로, 다른 timeframe은 피드가 준 이력 전부로, paired는 판단 봉 이전 맞물린 쌍의 마지막 `min_history`개로 시드한다. 끝에서 spec마다 `warmed_up`을 한 번 읽는다 | `service.py` 103–279행(정책은 117–152행과 169–179행), `core_lib/strategy/manager.py` 70–125행(정책 없음은 80–81행, `TradingSignal` 결정 형식은 82–86행, `manual`을 지원하지 않음은 113–116행) |
| Engine `run`도 `RunConfig.money_management`(기본값 manual)로 같은 `create_runtime`을 부르므로, 자금관리를 지원하지 않는 전략은 backtest에서도 정책이 없다. 붙은 정책의 `"strategy"` 요구를 선언에 더해 실행의 mode로 해석하고 `_warmups_by_stream`이 정책 요구를 흐름 필요 봉 수에 넣는다 | `engine.py` 434–460행, 1942–1951행, 2093–2105행, `run_config.py` 392행 |
| manual 정책은 실행 timeframe(`"strategy"`)의 `ATR(period=14)`를 `min_history` 14로 요구한다. registry의 `ATR(period=14)` warm-up도 14다 | `trading_plugins/money_management/manual.py` 51–59행, registry 조회 |
| `MoneyManagementFactory.create`는 config의 `mode`로 manager에 주입된 `money_management_policies`에서 class를 찾는다. 그래서 시험은 `RunConfig`의 manual 검증을 그대로 두고 manager의 `"manual"` 항목만 하위 클래스로 바꿀 수 있다. 등록 행이 없으면(`None`) 모든 주입된 정책이 실행 가능하다 | `core_lib/money_management/registry.py` 33–51행, `core_lib/money_management/reconciliation.py` 33–48행 |
| `required_indicators`만 바꾼 `ManualMoneyManagement`의 하위 클래스를 `"manual"`에 두면 factory가 그 하위 클래스를 만들고 `id`는 `manual`, `requires_signal_exit`는 False다. 시가가 종가, 고가가 종가 + 1, 저가가 종가 − 1인 1시간 경로에서 `ATR(period=14)`는 14봉 시드로 데워지고(13봉으로는 데워지지 않는다) 다음 봉의 값이 2.0이다 | 읽기 전용 probe, 2026-12-21 |
| signal `poll`은 새 봉이 없으면 공백 보고가 있어도 판단 없이 돌아오고, 공백이 있거나 새 봉이 둘 이상이면 `SignalStateRecoveryRequired`를 낸다 | `service.py` 304–336행 |
| runner는 `SignalStateRecoveryRequired`를 받으면 `rewarm`을 부르고, `rewarm`이 실패하면 `signal_rewarm_failed`로 기록만 한다. 다른 예외도 기록만 하고 다음 poll로 간다 | `runner.py` 142–186행 |
| `_process`는 `analyze`가 돌아온 뒤 `_last_close`를 옮기고(479행), 그 뒤에 결과 검사(`validate_strategy_result`), `_materialize_decision`, 시각 검사, `_persisted_signal`, 저장과 발행을 한다(486–499행). 그래서 이 뒤의 실패는 cursor를 옮긴 뒤에 나가고, 다음 poll은 그 cursor에서 지금의 검사(새 봉 없음, 공백 보고, 새 봉 둘 이상)를 그대로 거친다 | `service.py` 426–500행 |
| backtest의 preload는 흐름마다 마감 시각이 실행 `start` 이하인 봉의 마지막 R개이고, 평가 구간은 여는 시각이 `start` 이상인 봉이다. signal `start`는 `decision_time`까지 확정된 실행 봉의 마지막 R + 1개를 `decision_window`로 잡아 마지막 봉을 판단하고 그 앞 R봉으로 시드한다 | `engine.py` 489–505행, 2039행, `service.py` 197–211행, 253행 |
| paired series의 시드는 두 경로 모두 흐름의 R과 무관하게 맞물린 쌍의 마지막 `min_history`(W)개다. Engine은 `preloads[-resolved.min_history:]`, signal은 `pairs[-spec.min_history:]`를 쓴다 | `engine.py` 2072–2080행, `service.py` 243–250행 |
| 공통 검사의 `_declared_specs`는 선언의 `timeframe`이 문자열이면 그대로 `series_key_of`에 넘긴다. `series_key_of`는 `"strategy"`를 timeframe 형식 오류로 거부하므로, `"strategy"`를 명시한 선언은 지금 그 함수에서 `ValueError`가 난다. 배포된 전략 여덟은 `timeframe`을 적지 않는다 | `test_strategy_contract_suite.py` 586–600행, `core_lib/series/__init__.py` 59–71행 |
| `rewarm`은 지금의 설정을 읽은 뒤 `_config`를 포함한 세션 상태를 비우고 `start`를 부른다. `start`는 `_config`가 있으면 "already started"로 거부하고, 설정 확인, 이력 읽기, 부족 검사 뒤에야 `_config`를 둔다 | `service.py` 103–112행, 187–195행, 281–302행 |
| signal의 `_materialize_decision`은 `EXIT`을 진입 계획 없이 만들고, `None`과 `HOLD`는 만들지 않고 돌아온다 | `service.py` 484–497행, 573–590행 |
| Bollinger의 `percent_b`는 밴드 폭이 0이면 NaN이고, registry가 정의하지 않는 출력으로 적은 것은 이 하나다. Engine은 이것을 받아들이고 Evidence에 JSON `null`로 쓴다 | `core_lib/indicators/volatility.py` 121–201행, `core_lib/indicators/specs/volatility.py` 44행, `engine.py` 2394–2411행 |
| `catalog_declaration_mismatch`는 `str \| None`을 돌려주고 두 쪽에 `_indicator_identities`를 부른다. 형식 오류는 예외로 나간다. `_indicator_identities`는 `(name, 정렬한 params 항목, timeframe)`을 list에 모으며 `in`(곧 `==`)으로 중복을 거르고 hash하지 않는다. 그래서 `{"period": [9]}`처럼 list 값을 가진 params도 비교되고, 같은 선언이 양쪽에 있으면 일치한다. 그런 선언은 `all` mode의 선택도 통과한다(params 조합을 해석하지 않으므로). 이 함수는 Manager의 `create`가 `_validate_declared_history`에서, 그리고 `reconcile_strategy_entry`가 부른다. web-api의 `StrategyRepository._database_option`은 선언 읽기만 예외를 감싸고 `reconcile_strategy_entry`는 감싸지 않는다 | `core_lib/strategy/reconciliation.py` 92–183행, `core_lib/strategy/manager.py` 47–68행, 153–170행, `web_api/repository.py` 688–720행 |
| `RunConfig._validate_explicit_indicators`는 항목을 `name`, `params`, `timeframe`으로 다시 만든다. 파서가 받는 key가 늘면 그 key는 말없이 버려진다 | `backtest_service/config/run_config.py` 471–487행 |
| `trading_plugins.author_check` 단계 2는 형식이 틀린 지원 timeframe을 건너뛰고, 선언마다 지원 timeframe별로 `series_specs_from_descriptors`를 부르다 첫 실패에서 멈추며, 어떤 예외든 `series-unregistered`로 보고한다. 규칙 이름은 `RULES`로 고정되고 시험이 그 집합을 고정한다 | `services/trading-plugins/trading_plugins/author_check.py` 70–92행, 225–275행, `tests/test_author_check_stages.py` 442행 |
| 합성 dry run(author_check 단계 6)의 경로는 고른 timeframe의 warm-up 320봉을 갖는다. 피드는 경로의 timeframe, 1m, 1d만, 종목 하나만 준다. 4시간 경로는 4시간봉을 주지만 그것은 실행 timeframe이다. 하루 폭 경로는 자기 봉을 `1d`로 주고, 그 밖의 경로의 `1d`는 따로 만든 일봉 계열이며 `BASE`의 날보다 60일(`DAILY_HISTORY_DAYS`) 이전에서 시작한다. 실행 설정에 `reference_symbol`이 없다 | `backtest_service/diagnostics/synthetic_dry_run.py` 95–101행, 172–259행, 282–318행, 442–480행 |
| scaffold의 `ScaffoldSpec.from_json`은 series 항목의 key를 `name`, `params`, `timeframe`으로 제한하고, `validate_against_the_platform`은 단계 2와 3이 거부할 것을 파일을 쓰기 전에 거부한다. 모듈 수준 함수 `render_strategy_module`과 `render_test_module`이 만드는 시험은 캔들 하나와 `1.0` 자리값을 가진 `_market_data`, 그리고 HOLD 시험이다 | `trading_plugins/scaffold.py` 131–165행, 243행 이하, 364행 이하, 499행 이하 |
| 공통 검사의 `_CASES`와 `check_declared_series_are_registered`는 series key 집합만 보고 값 모양은 보지 않는다 | `services/trading-plugins/tests/test_strategy_contract_suite.py` 359행, 790행 이하 |
| `_CASES`의 여덟 경우가 단계마다 주는 series 값 44개 가운데 tuple은 없다 | 읽기 전용 확인(모듈을 가져와 `case.steps`의 `inputs.series`를 셈), 2026-12-21 |
| `SeriesValue`는 `float \| dict[str, float]`이며, 등록된 series의 값이 tuple인 경우는 없다 | `core_lib/series/contracts.py` |
| registry에는 지표 94개(그 가운데 paired는 `BETA(period=5)`, `CORREL(period=30)` 둘)와 패턴 61개가 있고, warm-up의 최댓값은 `EMA(period=200)`의 200이다 | 읽기 전용 조회, 2026-12-21 |
| 등록된 series 153개(paired가 아닌 지표와 패턴 전부)에서 `seed(P)` 뒤 `update`한 값과 `seed(P[:-5])` 뒤 다섯 번 `update`하고 다시 `update`한 값이 하나도 다르지 않았다(한 합성 경로). 이 설계는 이 성질에 기대지 않는다 | 읽기 전용 probe, 2026-12-21 |
| EMA(period=9)는 같은 봉의 값이 시드 길이에 따라 다르다. 시드 9봉, 10봉, 20봉, 30봉에서 104.4287, 104.2968, 104.7611, 104.7014였다 | 읽기 전용 probe |
| ATR도 `seed`가 Wilder 평균을 비우고 받은 봉 전부로 다시 쌓으므로 같은 봉의 값이 시드 길이에 따라 다르다. 자금관리 정책은 실행 timeframe의 변동성을 `_indicator_values`의 판단 봉 값에서 읽는다 | `core_lib/indicators/volatility.py` 79–96행, `engine.py` 1240–1259행 |
| `BACKTEST_RUN_LOCAL.warmup_candles`는 실행 흐름 preload의 길이, 곧 실행 흐름의 R이다 | `engine.py` 489–495행, 543행 |
| registry의 EMA는 period 9, 21, 55, 200 넷이다 | 읽기 전용 조회, 2026-12-21 |
| 공통 검사의 `_declared_specs`는 선언마다 production key(`series_key_of(name, params, 그 선언의 timeframe 또는 실행 timeframe)`)를 만들어 bare key로 모으고, `check_declared_series_are_registered`는 경우의 입력 key 집합이 그 production key 집합과 같은지 본다 | `test_strategy_contract_suite.py` 586–605행, 790–815행 |
| 공통 검사의 `_market`은 경우의 series 값 위에 `_policy_keys`가 만든 정책 key의 자리값(`_POLICY_SERIES_VALUE`, 2.0)을 덮어 합친다(`{**inputs.indicators(cls, timeframe), **(extra_series or {})}`). `check_declared_versus_accessed`도 같은 순서로 `AccessTracer`를 만든다. 그래서 전략과 정책이 같은 key를 선언하면 정책 mode의 입력에서 전략은 경우의 값 대신 2.0을 받는다. 값 모양 확인을 `check_declared_series_are_registered`에만 두면 그 확인은 이 합치기 이전의 값을 본다. 배포된 여덟의 `_CASES` 행에서는 선언한 key와 지원하는 정책 mode의 `_policy_keys`가 하나도 겹치지 않는다 | `test_strategy_contract_suite.py` 166행, 614–645행(합치기는 641행), 944–951행(947행), 읽기 전용 확인(모듈을 가져와 경우, timeframe, 지원 mode마다 `_declared_keys`와 `_policy_keys`의 교집합을 셈), 2026-12-21 |
| 공통 검사의 시험 전용 전략 `_FaultBase`는 `_fault_metadata()`로 `DecisionIntent` 결정 형식과 manual 지원(`MoneyManagementSupport(supported=("manual",), default="manual", supports_external_stop=True, supports_external_take_profit=True, supports_signal_exit=True)`)을 선언하고, 결정은 `_fault_decision`이 일곱 필드를 채워 만들며, `_HiddenReadFault`와 `_EnumeratingReadFault`는 선언하지 않은 정책 key(`atr:period=14@1h`)를 읽거나 세는 결함이다 | `test_strategy_contract_suite.py` 1313–1358행, 1512–1535행 |
| `PolicyIndicatorRequirement`는 `name`, `params`, `timeframe`, `min_history` 넷만 가진다. 두 경로는 정책의 실행 timeframe 요구를 `name`, `params`, `timeframe`만 가진 선언으로 옮겨 전략 선언에 더한다. 그래서 정책의 선언은 언제나 `history_depth`가 없는 선언(D 1)이다 | `core_lib/money_management/models.py` 26–39행, `engine.py` 2093–2105행, `service.py` 132–145행 |
| `StrategyMetadata.decision_contract`의 기본값은 `StrategyDecisionContract.TRADING_SIGNAL`이다. `create_runtime`은 지원 목록이 비면 정책 없이 돌아오고(80–81행), 지원 목록이 있는데 결정 형식이 `TRADING_SIGNAL`이면 "declares TradingSignal and cannot attach money management" `ValueError`를 낸다(82–86행). Engine은 정책이 없는 실행에서 `DecisionIntent`의 ENTER를 받으면 `MoneyManagementError`("strategy entry requires a money-management policy")로 실행을 멈춘다 | `core_lib/strategy/base.py` 114–123행, `core_lib/strategy/manager.py` 70–86행, `engine.py` 1158–1182행, 725–733행 |
| `AdapterManager.create`는 catalog 행의 `strategy_id`, `is_active`, `is_deprecated`, 있으면 `class_name`과 `module_path`를 class와 맞추고, 행이 `min_history`, `supported_timeframes`, `required_indicators_json`을 적었으면 선언과 비교한다. 시험 catalog는 대개 뒤의 셋을 적지 않는다 | `core_lib/strategy/manager.py` 47–60행, 127–169행, `core_lib/strategy/reconciliation.py` 143–170행, `test_engine_and_harness.py` 568–584행 |
| `MoneyManagementSupport`의 `supports_external_stop`과 `supports_external_take_profit`은 기본값이 False다. `AdapterManager.create_runtime`은 지원 목록, 결정 형식, mode의 실행 가능성, `default_settings`, 정책 id의 지원 여부, `requires_signal_exit`와 `supports_signal_exit`의 짝만 보고 두 자리는 읽지 않는다. Engine과 signal-service의 production 코드도 읽지 않는다(읽는 곳은 `trading_plugins`의 `facts.py`와 `scaffold.py`다). 규범 문서는 두 자리를 "`stop_loss`(`take_profit`)를 정책이 정해 주어도 되는가"로 정의하고, 정책이 `stop_loss`를 정하면 전략의 `supports_external_stop`이 참이어야 한다고 적는다. manual의 `plan_entry`는 손절가와 목표가를 모두 정하고, manual의 `requires_signal_exit`는 기본값 False다. manual을 지원하는 기존 시험 fixture는 두 자리를 참으로 선언한다 | `core_lib/strategy/base.py` 34–42행, `core_lib/strategy/manager.py` 70–125행, `trading_plugins/facts.py` 217–218행, `trading_plugins/scaffold.py` 68–69행, `docs/strategy-authoring-contract.md` 691–731행과 1193–1196행, `manual.py` 69–102행(손절가와 목표가는 79–80행), `core_lib/money_management/policies.py` 31행, `test_signal_generation.py` 530–540행, `test_engine_and_harness.py` 4378–4392행, `services/core-lib/tests/test_strategy_manager.py` 166–177행 |
| `DecisionIntent`는 `action`, `symbol`, `timestamp`, `reference_price`, `confidence`, `reason`, `metadata` 일곱 필드를 모두 받는다. HOLD도 비지 않은 `symbol`, timezone이 있는 `timestamp`, 유한한 양의 `float` `reference_price`, 0 이상 1 이하의 `float` `confidence`, 비지 않은 `reason`을 가져야 하고, 아니면 생성에서 `ValueError`가 난다. 공통 검사의 `_fault_decision`은 판단 봉의 `symbol`, 마감 시각, 종가의 `float`, `confidence` 1.0, `metadata` `{}`로 만든다 | `core_lib/types/decision.py` 25–58행, `test_strategy_contract_suite.py` 1348–1357행 |
| `resolved_indicators_json`은 해석된 series마다 항목 하나(`name`, `params`, 해석된 `timeframe`, series의 `version`)를 spec 순서로 둔 뒤, 붙은 정책이 `1d`에 요구하는 것마다 항목 하나(`timeframe` `"1d"`, `version`은 정책의 판)를 목록 끝에 덧붙인다. 그 요구는 series로 해석되지 않지만 `_warmups_by_stream`이 `(종목, "1d")` 흐름의 필요 봉 수에 넣으므로, 1d 실행에서는 실행 흐름의 R에 든다. 배포된 정책 가운데 `1d`를 요구하는 것은 turtle(`TURTLE_N`, `min_history`는 `n_period`)뿐이고 manual과 signal-exit-atr은 `"strategy"`만 요구한다. 기존 시험이 1시간 turtle 실행의 목록을 해석된 series 항목 둘 뒤의 `TURTLE_N` 항목으로 고정한다 | `engine.py` 524–533행, 1942–1951행, 2093–2120행, `trading_plugins/money_management/turtle.py` 58–66행, `manual.py` 51–59행, `signal_exit_atr.py` 67–75행, `test_engine_and_harness.py::test_vessel_turtle_uses_only_prior_finalized_daily_n_and_records_plan` |
| 등록된 `Bollinger Bands`의 실행 key는 `bollinger_bands:multiplier=2,period=20@<timeframe>`이고 warm-up은 20, 출력은 `middle`, `upper`, `lower`, `percent_b`, `bandwidth`다 | registry 조회 |
| 이슈의 2026-12-08 댓글에 따라 이 이슈는 #65와 #69의 선행 조건이 아니다. 이슈 본문의 닫힘 문구는 그대로 남아 있고, 이 설계는 목표 문서가 정한 한정된 시연을 닫힘 조건으로 쓴다 | `gh issue view 66 --comments`, `.claude/OBJECTIVE.md` |

### 0.3 바꾸는 것

- series 선언에 선택 key `history_depth`(정수 D, 1부터 100)를 더한다. 적지 않은 것과 1을 적은 것은 같다.
- D가 2 이상인 key의 `indicators` 값은 길이 D의 `tuple[SeriesValue, ...]`이다. 시간 순서이며 마지막 원소가 판단
  봉의 값이다. D가 1인 key와 선언하지 않은 key의 값은 지금과 같다.
- 받지 않는 선언을 정한다: paired series의 D 2 이상, 실행 timeframe보다 짧은 timeframe의 D 2 이상, 실행 설정이
  적은 `history_depth`, 실행의 mode가 계산하지 않는 D 2 이상 선언.
- series의 필요 봉 수를 `W + D − 1`로 둔다. 흐름의 warm-up은 이것이 그 흐름의 최댓값일 때만 커진다.
- preload의 시드 분할, 창의 관리, 전략 입력의 조립, 값의 받아들임 규칙을 core-lib의 함수와 클래스로 모아
  Engine과 signal-service가 같은 코드를 부른다.
- Evidence는 새 열이나 표 없이 기록한다. `resolved_indicators_json` 항목에 D가 2 이상일 때만 `history_depth`를
  적고, 창을 위해 남긴 값을 `INDICATOR_SNAPSHOT`의 `is_warmup` 1 행으로 남긴다.
- signal 생성은 실행 timeframe의 한 종목 series에 창을 넘기고, 다른 timeframe의 D 2 이상은 시작할 때 거부한다.
  창의 값이 backtest와 같다고 말하는 것은 2.7절의 정의 P(일치 조건 다섯)가 모두 성립할 때뿐이다. P가 깨진
  backtest는 거부하지 않고 한계로 적는다.
- 창을 가진 signal 세션에서 poll이나 `rewarm`이 `_last_close`를 옮기기 전에 실패하면 세션에 다시 데우기 표시가
  남고, 다음 poll이 다시 데우기를 요구한다. 그렇게 실패한 `rewarm`도 다음 poll에서 다시 시도된다. `_last_close`를
  옮긴 뒤의 실패는 표시를 남기지 않으며, 다음 poll은 지금처럼 그 cursor에서 poll의 기존 검사를 거친다. 그래서 공백
  보고나 밀린 봉이 있으면 그 poll도 지금처럼 다시 데우기를 요구한다.
- `StrategyBase.series`는 tuple이면 마지막 원소를 돌려주고, 새 `StrategyBase.series_history`가 tuple 전체를
  돌려준다.
- 등록 행 비교는 series마다 유효한 D(같은 series의 최댓값)를 비교하고, 형식이 틀린 행은 예외가 아니라 그 전략의
  실행 불가 사유가 된다. params 값은 지금처럼 `==`로만 비교하고 hash하지 않는다.
- author_check 단계 2와 scaffold가 합성 dry run과 signal 생성이 다룰 수 없는 선언(다른 timeframe의 D 2 이상)을
  새 규칙 `series-history-unsupported`로 거부한다. scaffold는 창을 읽는 코드와 자리값을 만들고, 공통 검사는 key의
  유효 깊이(같은 key를 낸 선언들의 가장 큰 `history_depth`, 적지 않으면 1)에 따라 값 모양을 확인한다. 유효 깊이 1은
  `history_depth: 1`을 적은 경우를 포함해 값 하나이고, 2 이상은 그 길이의 tuple이다. 이 확인은 경우의 행과, 정책
  자리값을 더한 뒤 `analyze`가 실제로 받는 입력 둘 다에서 한다. 공통 검사는 정책의 자리값을 전략이 선언하지 않은
  key에만 더하므로, 전략과 정책이 함께 선언한 key는 모든 mode에서 경우의 값(유효 깊이의 모양)을 지킨다.
- web-api의 전략 목록은 전략 하나의 행마다 경계 하나를 두어, registry 조회와 행을 만드는 네 단계에서 빠져나온
  `Exception`과 `SystemExit`을 그 전략의 최소 행으로 가둔다. 선언 읽기의 실패는 main과 같은 행이다(작업 세션의 해석,
  2026-12-22 관리자 확인, 2.1절). 경계와 `_malformed`의 log는 실패한 예외를 다시 평가하지 않고, 예외 클래스 이름도 기본
  `str`로 바꿔 적는다. trading-plugins의 `discover_strategies`는 `str`인 전략 id를 기본 `str`로 바꿔 내므로 discovery의
  검사와 목록의 id 정렬이 전략 코드를 부르지 않는다(2.1절).
- turtle 자금관리의 일간 N이 선언한 depth에 따라 달라질 수 있다는 것을 이 설계, 규범 문서, 두 skill에 같은 뜻의
  문장으로 적는다. turtle에는 이 이슈에서 새 type, 호출 흐름, 결정이 없으므로 코드, 다이어그램, 시험을 더하지
  않는다(2.6절).
- 능력 목록, 규범 문서, 두 skill, DB 설계 문서의 `is_warmup` 설명을 맞춘다.

### 0.4 하지 않는 것

- 배포된 전략 여덟의 모듈, 문서, 등록 행을 바꾸지 않는다. 그 docstring의 `series.history_depth` 인용도 그대로
  둔다. 교차 조건을 원문대로 되돌리는 것은 결과와 판이 바뀌는 다른 산출물이다.
- 문서 07의 전략을 만들지 않고, Orange Web3의 밴드를 등록하지 않는다.
- 0.1절 3, 4, 5, 6, 7의 기존 차이를 고치지 않는다. 이 설계는 그 차이가 창으로 번지지 않게 막는 데까지만 한다.
- 2.7절 3의 정의 P가 깨진 backtest(`indicator_mode`나 정책 요구 때문에 실행 timeframe의 선택이 다른 실행, 정책
  warm-up이 다른 실행, 시작 시각이 signal과 다른 실행)를 거부하지 않고, 실행
  흐름의 시드 길이를 위한 새 Evidence 열도 두지 않는다.
- paired series의 창과 signal 생성의 다른 timeframe 창을 만들지 않는다.
- 일곱째 입력 key를 더하지 않는다(`run.strategy_inputs`의 값과 세 서비스의 여섯 key 시험이 그대로다).
- 전략용 상태 저장소를 만들지 않는다.
- Evidence 스키마, `EVIDENCE_SCHEMA_VERSION`, core-lib(0.2.0)과 backtest-service(1.5.0)의 판을 바꾸지 않는다.
- `/api/v1/strategies` 응답 모델과 사유 값, web-api 모델(`web_api/models.py`), `apps/web`의 코드와 생성된 schema를
  바꾸지 않으며 `npm run generate:api`를 돌리지 않는다(2.12절). web-api에서 바뀌는 것은 `web_api/repository.py`의
  목록 행 경계(2.1절) 하나다. 그 경계를 위해 trading-plugins의 `discovery.py`에서 `discover_strategies`의 한 줄이
  바뀌고, `discover_money_management`와 core-lib의 `InProcessStrategyRegistry`는 바뀌지 않는다.
- `StrategyMetadata`의 검사(`core_lib/strategy/base.py` 125–129행)를 강화하지 않는다. 그 검사가 받는 잘못된
  선언(`supported_timeframes=[3]`, `min_history=1.5`)은 목록의 행 경계가 그 전략 하나로 가둔다(2.1절).
- `synthetic_dry_run.py`를 바꾸지 않는다.
- 공통 검사가 같은 series를 여러 timeframe으로 선언할 때 bare key로 겹쳐 세는 기존 동작은 고치지 않는다.
- `docs/fullspec` 아래의 지난 설계 기록은 고치지 않는다. 예외는 DB 설계 문서의 `is_warmup` 설명 한 행이다.

### 0.5 닫힘 조건

- 7절 시험 계획의 신규 시험이 모두 통과한다.
- 기존 시험은 네 곳을 빼고 고치지 않은 채 통과한다. 네 곳은
  `test_a_strategy_receives_one_value_per_resolved_series_at_each_bar`의 능력 값 한 줄과 docstring(2.10절),
  `test_strategy_contract_engine_layer.py`의 `check_series_timestamps` 조회 조건,
  `test_author_check_stages.py::test_the_rule_vocabulary_is_fixed`의 규칙 이름 하나,
  `test_strategy_contract_suite.py`의 세 자리(`_declared_specs`가 `"strategy"`를 실행 timeframe으로 바꾸는 정규화,
  `_market`과 `check_declared_versus_accessed`가 함께 쓰는 정책 자리값의 합치기(전략이 선언하지 않은 key에만 더함),
  key별 유효 깊이에 따른 값 모양 단언(`check_declared_series_are_registered`의 행과 합친 뒤의 입력), 2.9절 4)다. 뒤의
  셋은 배포된 전략의 결과를 바꾸지 않는다(배포된 전략은 depth도 `timeframe`도 선언하지 않고, 지원하는 정책이 더하는
  key를 선언하지도 않는다, 0.2절).
- 호출 순서를 고정하는 두 시험(2.4절)을 production 파일을 고치기 전에 쓰고 돌려 통과한 출력을 QA 기록에 남기며,
  구현 뒤에도 고치지 않은 채 통과한다.
- `_EVIDENCE_GOLDEN_HASHES`와 `test_hashed_evidence_content_is_pinned_to_its_schema_version`은 고치지 않고 통과한다.
- 저장소 루트 `pytest services -q`, `pytest scripts/research/tests -q`, `ruff check`, `ruff format --check`, 바뀐
  서비스 다섯(core-lib, backtest-service, signal-service, trading-plugins, web-api)에서의 mypy가 0으로 끝난다.
- 배포된 전략 여덟이 `python -m backtest_service.author_check <id>`를 단계 9까지 통과한다.
- 배포된 전략 둘 이상(하나는 turtle 자금관리)의 Evidence 해시가 변경 전후로 같다.
- Codex 설계 리뷰와 코드 리뷰의 Blocking이 0이고 `docs/acceptance-issue-66.md`가 있다.

---

## 1. 기호와 정의

| 기호 | 뜻 |
|---|---|
| D | 선언의 `history_depth`. 판단 봉 값을 포함해 전략이 받는 값의 개수다. 1 ≤ D ≤ `MAX_SERIES_HISTORY_DEPTH`(100) |
| N | D − 1. 판단 봉 이전의 값 개수다. 이슈와 목표 문서가 말하는 "깊이 N의 이전 값 N개"는 `history_depth` = N + 1로 선언한다 |
| W | 그 series의 registry warm-up(`spec.min_history`) |
| R | 한 흐름(종목과 timeframe의 쌍)에 필요한 봉 수. Engine의 `_required_warmups[stream]`, signal의 `required_warmups[stream]` |
| k | 한 종목 series의 preload에서 시드 뒤 하나씩 `update`하는 봉 수(`ResolvedSeriesSpec.preload_updates`) |
| 창 | key 하나의 최근 D개 값과 그 원천 봉의 마감 시각. 길이 D의 `collections.deque`로 두고 전략에는 값만 `tuple`로 넘긴다 |

**`history_depth`를 D로 정한 이유.** 지금의 능력 값 1이 "series마다 값 하나"를 뜻하므로, 같은 이름의 선언
값도 받는 값의 개수로 두어야 1이 지금과 같은 뜻이 된다.

**공식.**

- `required_bars = W + D − 1`. paired series는 D가 언제나 1이므로(2.1절) `W`다.
- `R(stream) = max(전략 min_history(실행 흐름일 때), 그 흐름에 걸린 각 series의 required_bars, 그 흐름이 참조
  종목 흐름일 때 각 paired series의 W, 그 흐름의 각 정책 요구 min_history)`. 그러므로 D가 R을 키우는 것은 그
  series의 `required_bars`가 그 흐름의 최댓값일 때뿐이다.
- `k = D − 1`(실행 timeframe의 한 종목 series), `k = D`(다른 timeframe의 한 종목 series). D가 1이면 k는 0과
  1이며, 지금의 `seed(preload)`와 `seed(preload[:-1])` 뒤 `update(preload[-1])`과 같다. paired series는 k를 쓰지
  않고 지금의 시드 규칙을 그대로 쓴다.
- 시드 분할: `split = len(candles) − k`, `seed(candles[0:split])`, 그 뒤 `candles[split:]`을 차례로 `update`.
  `candles[:-k]`로 쓰면 k가 0일 때 빈 목록이 되므로 길이로 자른다. k가 0이면 목록을 자르지 않고 받은 객체를
  그대로 `seed`에 넘긴다(지금과 같은 인자).

**단위와 반올림.** 창의 원소는 series가 낸 `float` 또는 `dict[str, float]` 그대로다. 반올림, 환산, 보간을 하지
않는다. 돈, 수량, 가격 계산은 바뀌지 않는다.

---

## 2. 결정

### 2.1 선언 모양과 받지 않는 선언

**결정.**

| 규칙 | 결정 | 이유 |
|---|---|---|
| 모양 | `required_indicators`의 항목에 선택 key `history_depth`를 더한다. 값은 `bool`이 아닌 `int`이고 1 이상 100 이하다. 없으면 1이다 | 이슈 본문이 "`StrategyBase.series`의 timeframe처럼 depth 인자"를 예상했다. timeframe과 같은 자리에 두면 선언, 등록 행, 검사 도구가 한 모양을 계속 쓴다 |
| 상한 100 | `MAX_SERIES_HISTORY_DEPTH = 100` | D는 그 흐름의 warm-up을 D − 1봉 늘리고 판단 봉마다 원소 D개를 복사하므로 상한이 읽는 양과 봉당 작업을 묶는다. 오늘 등록된 warm-up의 최댓값 200에 99를 더한 299는 합성 dry run의 warm-up 320봉 안에 든다(이 200은 조회한 재고이고 능력 값이 아니다). 100봉보다 먼 과거를 봐야 하는 규칙은 그 범위를 요약하는 등록 series(예: 기간 최고가)로 표현하는 것이 맞다 |
| 짧은 timeframe | `timeframe_duration(timeframe) < timeframe_duration(실행 timeframe)`이면 D 2 이상을 거부한다. 길이가 같은 다른 표기(1시간 실행의 `60m`)는 짧지 않으므로 받으며, 지금처럼 따로 된 흐름이다 | 1시간봉 판단에서 15분봉 series의 이전 값 셋은 대부분 판단 봉 안쪽의 값이다. 이것은 이전 봉이 아니라 봉 안의 경로를 읽는 다른 능력이며 이슈가 요구하지 않았다. 막아 두면 창의 원소마다 그 원천 봉이 판단 봉보다 넓거나 같은 봉이라는 성질이 생긴다 |
| paired series | `needs_reference_series`인 series의 D 2 이상을 backtest와 signal 생성 모두에서 해석할 때 거부한다. D 1은 지금과 똑같다 | 참조 봉이 빠지거나 늦게 들어올 때 무엇을 "이전 쌍"으로 볼지 정하지 않으면 두 경로의 창이 다르다. signal-service는 판단 봉 마감과 같은 시각의 참조 봉만 보고 놓친 쌍을 다시 보지 않으므로(`service.py` 437–458행), backtest의 맞물린 흐름에 있는 쌍이 signal 창에는 영영 없을 수 있다. 또 실행 timeframe의 paired series는 depth 1에서도 참조 봉이 빠지면 Evidence 감사에 걸린다(0.1절 6). 이슈가 겨냥한 규칙 가운데 paired 창이 필요한 것은 없다 |
| 같은 series의 여러 선언 | 같은 `identifier`와 해석된 `timeframe`을 가진 선언(전략과 정책이 같은 ATR을 선언하는 경우 등)은 가장 큰 D로 합친다. 같은 series라도 timeframe이 다르면 따로 둔다 | 정책이 같은 series를 D 1로 요구해도 전략의 창이 줄면 안 된다. 전략이 두 번 선언해 서로 다른 D를 적었다면 긴 쪽을 받고 짧은 쪽은 tuple을 잘라 읽으면 된다 |
| 실행 설정 | `RunConfig.explicit_indicators`의 항목과 `resolve_series_specs`의 `explicit` 인자 항목은 `history_depth` key를 가질 수 없다. 값이 1이어도 거부한다 | D는 전략이 값을 어떤 모양으로 읽는지를 정한다. 실행 설정이 D를 정하면 전략이 기대하지 않은 tuple을 받아 판단 코드가 깨진다. 실행 설정은 어떤 series를 계산할지만 고른다. `RunConfig`의 정규화는 모르는 key를 버리므로 명시적으로 거부해야 말없이 사라지지 않는다 |
| 실행이 계산하지 않는 선언 | D 2 이상인 선언의 `(identifier, timeframe)`가 mode가 고른 목록에 없으면 실행 전에 거부한다. `all` mode에서 다른 timeframe의 지표에 D 2 이상을 적은 경우와 `explicit` mode의 목록이 그 series를 빠뜨린 경우가 여기에 걸린다 | `all`은 지표를 실행 timeframe으로만 만들므로, 받아들이면 전략이 선언한 창의 key가 입력에 없다. 지금 depth 1에서는 같은 경우 전략의 `series()`가 `KeyError`를 내지만, 창은 전략이 읽기 전에 막는 편이 원인을 바로 알린다 |
| 등록 행 비교 | `(name, params, 선언 timeframe)`마다 유효한 D(같은 identity의 최댓값, 없으면 1)를 비교한다. identity는 지금처럼 list에 모으고 `==`로 찾으며 hash하지 않는다. 등록 행이나 코드 선언의 형식이 틀리면 예외 대신 불일치 문구를 돌려준다 | 실행은 같은 series의 여러 선언을 최댓값으로 합치므로, `[3, 5]`와 `[5]`는 같은 실행을 낸다. 등록 행은 실행을 설명하는 기록이므로 같은 실행을 같게 본다. params 값을 hash하면 `{"period": [9]}`처럼 지금 일치하고 `all` mode로 실행되는 선언이 `TypeError`를 거쳐 "malformed"가 되므로, 비교 방식은 바꾸지 않고 D만 더한다. 형식이 틀린 한 행이 `/api/v1/strategies` 목록 전체를 실패시키면 안 된다. "형식이 틀림"은 두 선언을 읽거나 비교하거나 불일치 문구를 만드는 동안 일어난 모든 `Exception`과 `SystemExit`이다 |
| 목록의 행 경계 | `StrategyRepository.list`의 두 경로(`_database_option`, `_code_option`)는 전략 하나의 행을 만드는 일(registry 조회와 네 단계: 선언 읽기, 대조, 응답 행 만들기, 순수 JSON 값으로 바꾸기)을 그 전략의 경계 하나 안에서 한다. 그 안에서 `Exception`이나 `SystemExit`이 경계까지 빠져나오면 그 전략은 순수 값만으로 만든 최소 행(`runnable` False, `declaration_read_failed`)이 되고, 서버 log에는 id와 예외 클래스 이름(기본 `str`로 바꾼 것)만 남는다. 선언 읽기 안에서 main의 처리기가 잡는 실패(`get_metadata()`, `get_parameter_schema()` 등의 예외)는 빠져나오지 않으므로 그 행은 main과 같다(작업 세션의 해석, 2026-12-22 관리자 확인, 아래 "목록의 행 경계"). 코드 경로의 id는 `trading_plugins/discovery.py`가 기본 `str`로 바꿔 내므로, 경계 밖에서 id를 정렬하는 일도 전략 코드를 부르지 않는다. 다른 행은 그대로다. 새 사유 값은 없다 | 값마다 미리 검사하는 방식은 찾아낸 경우를 하나씩 막을 뿐이었고, 리뷰가 다음 경우(나중 읽기에서 예외를 내는 depth, `__str__`이 실패하는 `SystemExit` 하위 클래스, `StrategyMetadata`가 받는 `[3]`과 `1.5`)를 계속 찾았다. 응답이 실패한 곳은 응답 모델 검증과 JSON 쓰기였으므로, 그 일을 행마다 경계 안에서 미리 끝내면 경계 밖에서는 전략 코드의 값이 다시 평가되지 않는다(2026-12-22 사람의 결정 2, 11.2.2절). registry의 id 목록은 어느 행도 시작하기 전에 정렬되므로 행 경계로는 가둘 수 없고, id가 생기는 곳에서 기본 `str`로 바꾸는 것이 가장 좁은 고침이다 |

```python
{"name": "Bollinger Bands", "params": {"period": 20, "multiplier": 2.0}, "history_depth": 4}
{"name": "EMA", "params": {"period": 9}, "timeframe": "4h", "history_depth": 3}   # backtest만(2.7절, 2.9절)
```

```python
# core_lib/series/__init__.py  (변경)
from core_lib.candles import _TIMEFRAME_PATTERN, timeframe_duration   # 변경: timeframe_duration 추가
from .history import SeriesHistoryWindows, check_series_value, seed_and_buffer   # 신규 내보내기

DEFAULT_SERIES_HISTORY_DEPTH: Final = 1
MAX_SERIES_HISTORY_DEPTH: Final = 100
_REQUIRED_KEYS: Final = frozenset({"name", "params"})
_OPTIONAL_KEYS: Final = frozenset({"timeframe", "history_depth"})

def series_descriptor_parts(descriptor: Mapping[str, object]) -> tuple[str, Mapping[str, object], str]:
    keys = set(descriptor)
    if not _REQUIRED_KEYS <= keys or not keys <= _REQUIRED_KEYS | _OPTIONAL_KEYS:
        raise ValueError(
            "series descriptor must contain exactly name, params, and optional timeframe"
            " and history_depth"
        )                               # 기존 두 시험의 정규식이 이 첫 부분과 맞는다
    ...                                 # name, params, timeframe 검사는 지금 그대로, 같은 순서
    if "history_depth" in descriptor:
        checked_history_depth(descriptor["history_depth"])
    return name, params, timeframe      # 세 값 그대로. 직접 호출자 다섯 곳의 모양이 바뀌지 않는다

def checked_history_depth(value: object) -> int:                       # 신규
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError("series descriptor history_depth must be an integer")
    if not DEFAULT_SERIES_HISTORY_DEPTH <= value <= MAX_SERIES_HISTORY_DEPTH:
        raise ValueError(
            f"series descriptor history_depth must be between 1 and {MAX_SERIES_HISTORY_DEPTH}"
        )
    return value

def series_history_depth(descriptor: Mapping[str, object]) -> int:      # 신규
    series_descriptor_parts(descriptor)
    if "history_depth" not in descriptor:
        return DEFAULT_SERIES_HISTORY_DEPTH
    return checked_history_depth(descriptor["history_depth"])           # 검사한 int를 돌려준다

def check_history_window_timeframe(                                     # 신규
    name: str, depth: int, timeframe: str, execution_timeframe: str
) -> None:
    if depth == DEFAULT_SERIES_HISTORY_DEPTH:
        return                          # depth 1은 기간을 계산하지 않는다(지금과 같은 경로)
    if timeframe_duration(timeframe) < timeframe_duration(execution_timeframe):
        raise ValueError(
            f"series {name} on {timeframe} cannot declare history_depth {depth}: "
            f"a history window needs a timeframe at least as long as {execution_timeframe}"
        )
```

기간 비교를 `core_lib.series`에 두는 이유: `series_resolution.py`는 `indicators`, `patterns`, `series`만 가져올 수
있고, `core_lib.series`는 `candles`를 가져올 수 있으며 이미 가져온다. 의존 규칙과 두 시험
(`test_core_lib_dependencies_follow_the_one_way_component_graph`, `test_series_resolution_dependencies_are_explicitly_bounded`)을
고치지 않는다.

```python
# core_lib/series_resolution.py  (변경)
@dataclass(frozen=True, slots=True)
class ResolvedSeriesSpec:
    spec: SeriesSpec
    timeframe: str
    history_depth: int = DEFAULT_SERIES_HISTORY_DEPTH      # 신규. 두 인자 생성자는 그대로 동작

    def __post_init__(self) -> None:                        # 신규
        checked_history_depth(self.history_depth)           # spec을 읽지 않는다
        if self.history_depth > DEFAULT_SERIES_HISTORY_DEPTH and self.spec.needs_reference_series:
            raise ValueError(
                f"series {self.spec.name} is computed from two symbols and cannot declare "
                f"history_depth {self.history_depth}: a paired series passes only its deciding value"
            )

    @property
    def required_bars(self) -> int:                         # 신규
        return self.spec.min_history + self.history_depth - 1

    def preload_updates(self, execution_timeframe: str) -> int:   # 신규, 한 종목 series만
        if self.spec.needs_reference_series:
            raise TypeError("a paired series is preloaded from matched pairs, not by preload_updates")
        if self.timeframe == execution_timeframe:
            return self.history_depth - 1
        return self.history_depth

def series_specs_from_descriptors(descriptors, indicators, patterns, *, execution_timeframe):
    resolved = []
    for descriptor in descriptors:
        name, params, declared_timeframe = series_descriptor_parts(descriptor)   # 기존
        depth = series_history_depth(descriptor)                                 # 신규
        timeframe = resolve_series_timeframe(declared_timeframe, execution_timeframe)   # 기존
        check_history_window_timeframe(name, depth, timeframe, execution_timeframe)     # 신규
        ...                                                 # split_series_descriptors와 registry 조회는 지금 그대로
        resolved.append(ResolvedSeriesSpec(cast(SeriesSpec, specs[0]), timeframe, depth))  # paired 거부는 __post_init__
    resolved.sort(...)                                      # 지금 그대로
    deepest: dict[tuple[str, str], int] = {}
    for item in resolved:
        identity = (item.identifier, item.timeframe)
        deepest[identity] = max(deepest.get(identity, 1), item.history_depth)
    unique, seen = [], set()
    for item in resolved:                                   # 첫 항목을 남기는 규칙은 그대로
        identity = (item.identifier, item.timeframe)
        if identity not in seen:
            seen.add(identity)
            depth = deepest[identity]
            unique.append(item if item.history_depth == depth else replace(item, history_depth=depth))
    return unique

def resolve_series_specs(mode, declared, explicit, indicators, patterns, *, execution_timeframe):
    ...                                                     # mode 검사와 두 split 검사는 지금 그대로
    for descriptor in explicit:                             # 신규
        if "history_depth" in descriptor:
            raise ValueError(
                "explicit series selection cannot set history_depth: "
                f"{descriptor['name']} {dict(descriptor['params'])}"
            )
    selected = <mode별 선택, 지금 그대로>
    deep = [d for d in declared if series_history_depth(d) > 1]
    if not deep:
        return selected                                     # 선언하지 않은 전략은 지금과 같은 경로, 같은 객체
    wanted = {(s.identifier, s.timeframe): s.history_depth
              for s in series_specs_from_descriptors(deep, ..., execution_timeframe=...)}
    chosen = {(s.identifier, s.timeframe) for s in selected}
    missing = sorted(f"{identifier}@{timeframe}" for identifier, timeframe in wanted.keys() - chosen)
    if missing:
        raise ValueError(
            f"indicator mode {mode} does not compute {', '.join(missing)}, "
            "declared with history_depth above 1"
        )
    return [s if wanted.get((s.identifier, s.timeframe), 1) <= s.history_depth
            else replace(s, history_depth=wanted[(s.identifier, s.timeframe)])
            for s in selected]
```

`resolve_series_specs`가 D 2 이상인 선언만 다시 해석하는 이유: `all` mode는 지금 선언한 지표의 params 조합을
해석하지 않으므로(0.2절), 모든 선언을 다시 해석하면 선언하지 않은 전략의 `all` mode 실행이 등록되지 않은 조합에서
새로 실패할 수 있다. D 2 이상인 선언은 창을 받으려면 계산되어야 하므로 끝까지 해석한다.

**등록 행 비교와 실행 설정.**

```python
# core_lib/strategy/reconciliation.py  (변경)
_LOGGER = logging.getLogger(__name__)                   # 신규

def catalog_declaration_mismatch(catalog_entry, metadata) -> str | None:
    try:                                                # 신규: 비교 전체를 감싼다
        return _declaration_mismatch(catalog_entry, metadata)
    except (Exception, SystemExit) as error:            # noqa: BLE001 - 전략 하나의 선언을 가둔다
        return _malformed(catalog_entry, "catalog and Adaptee declarations cannot be compared", error)

def _declaration_mismatch(catalog_entry, metadata) -> str | None:   # 신규 이름, 본문은 지금 함수
    ...                                                 # min_history, supported_timeframes 비교는 지금 그대로
    registered_indicators = catalog_entry.get("required_indicators_json")
    if registered_indicators is None:
        return None
    try:
        registered = _indicator_identities(cast(Sequence[Mapping[str, object]], registered_indicators))
    except (Exception, SystemExit) as error:            # 변경: (TypeError, ValueError)에서
        return _malformed(catalog_entry, "catalog required_indicators are malformed", error)
    try:
        declared = _indicator_identities(metadata.required_indicators)
        matches = registered == declared                # 변경: 비교도 같은 try 안
    except (Exception, SystemExit) as error:
        return _malformed(catalog_entry, "Adaptee required_indicators are malformed", error)
    if matches:
        return None
    return ("catalog required_indicators do not match the Adaptee: "
            f"{registered_indicators!r} != {list(metadata.required_indicators)!r}")       # 지금 문구

def _malformed(catalog_entry, problem: str, error: BaseException) -> str:   # 신규
    _LOGGER.warning("strategy %s: %s (%s); it is a declaration mismatch",
                    catalog_entry.get("strategy_id"), problem, _error_class_name(error))   # exc_info를 넘기지 않는다
    return f"{problem}: {_error_text(error)}"

def _error_text(error: BaseException) -> str:          # 신규. 언제나 정확히 str을 돌려준다
    try:
        return str.__str__(str(error))                  # 하위 클래스의 문자열도 기본 str로 바꾼다
    except (Exception, SystemExit):                     # noqa: BLE001 - SystemExit도 잡는다
        return _error_class_name(error)                 # 클래스 이름도 기본 str로 바꾼 것

def _error_class_name(error: BaseException) -> str:    # 신규
    return str.__str__(type(error).__name__)            # 이름이 str 하위 클래스여도 재정의된 method를 부르지 않는다

def _indicator_identities(requirements) -> tuple[tuple[str, tuple[tuple[str, object], ...], str, int], ...]:
    identities: list[tuple[str, tuple[tuple[str, object], ...], str]] = []   # 기존: list, hash하지 않는다
    depths: list[int] = []                                                   # 신규: identities와 같은 첨자
    for requirement in requirements:
        name, params, timeframe = series_descriptor_parts(requirement)
        identity = (name, tuple(sorted(params.items())), timeframe)          # 기존. key만 정렬한다
        depth = series_history_depth(requirement)                            # 신규
        if identity in identities:                                           # 기존: == 비교
            index = identities.index(identity)
            depths[index] = max(depths[index], depth)                        # 신규
        else:
            identities.append(identity)
            depths.append(depth)
    return tuple(sorted(
        (*identity, depth) for identity, depth in zip(identities, depths, strict=True)
    ))
    # identity가 모두 다르므로 정렬은 넷째 원소(D)까지 가지 않는다. 비교는 지금의 세 원소 정렬과 같다

# backtest_service/config/run_config.py  (변경) _validate_explicit_indicators
if "history_depth" in item:
    raise ValueError(
        f"explicit_indicators[{index}]: history_depth is declared by the strategy, "
        "not selected by the run"
    )
```

형식이 틀린 등록 행의 경로: Manager의 `create`는 `_validate_declared_history`에서 이 문구로 `ValueError`를 내고
(실행은 지금처럼 거부된다), `reconcile_strategy_entry`는 그 전략에 `DECLARATION_MISMATCH`를 준다. 그래서 web-api의
목록은 실패하지 않고 그 전략만 `runnable` False가 된다. 이 규칙은 depth만이 아니라 지금 예외를 내는 모든 선언 형식
오류(모르는 key 등)에 적용된다. 그런 행이 지금은 목록 전체를 실패시키므로 이 변경은 오류 경로만 바꾼다. 정렬이
`TypeError`를 내는 선언(같은 이름의 같은 params key에 서로 비교할 수 없는 값, 예: `9`와 `"9"`)도 지금은 예외로
실패하므로 일치하는 등록이 아니었고, 바뀐 뒤에는 "malformed" 불일치가 된다. 지금 일치하는 등록(list 값을 가진
params 포함)은 바뀐 뒤에도 일치한다. identity를 hash하지 않기 때문이다.
`trading_plugins.facts`의 `_canonical_series`는 선언을 그대로 옮기므로 등록 SQL에 `history_depth`가 들어간다.

**`_error_text`가 `SystemExit`도 잡는 이유.** 선언 값은 전략 코드가 정하므로 비교 중에 `SystemExit`의 하위
클래스가 나고, 그 예외의 `__str__`이 다시 같은 종류의 예외를 낼 수 있다(리뷰가 재현한 경우: `int`의 하위 클래스인
depth의 `__ge__`가 그런 예외를 낸다). `_error_text`가 `Exception`만 잡으면 문구를 만드는 중에 그 예외가 감싼 처리기까지
빠져나가 `AdapterManager.create`와 `reconcile_catalog` 밖으로 `SystemExit` 하위 클래스가 나간다. 고친 뒤에는 그 경우도
"Adaptee required_indicators are malformed: <예외 클래스 이름>" 문구가 되어 `create`는 `ValueError`를, 대조는
`DECLARATION_MISMATCH`를 낸다. `str(error)`가 `str`의 하위 클래스를 돌려줄 수도 있으므로(`__str__`이 그런 값을 돌려줄
때) `_error_text`는 그 결과를 `str.__str__`로 기본 `str`로 바꿔 돌려준다. 바꾸지 않으면 `_malformed`의 f-string이 그
하위 클래스의 `__format__`을 불러, 거기서 난 `SystemExit`이 비교의 처리기 밖으로 나간다(이 저장소의 Python 3.12.16에서
재현했다). `str.__str__`은 기본 `str`이면 같은 객체를, 하위 클래스면 재정의된 method를 부르지 않고 같은 글자의 기본
`str`을 돌려준다.

**예외 클래스 이름도 기본 `str`로 바꾸는 이유.** 예외 클래스의 `__name__`도 `str`의 하위 클래스일 수 있다. 보통의
`type` metaclass로 만든 클래스라도 `type(label, (RuntimeError,), {})`처럼 이름 자리에 `str`의 하위 클래스를 주면
`__name__`과 `__qualname__`이 그 객체를 그대로 담는다. 그 이름을 log의 `%s`로 넘기면 logging이 메시지를 만들 때 그
이름의 `__str__`을 부르고, f-string에 넣으면 `__format__`을 부른다. 둘 다 `SystemExit` 하위 클래스를 내면 log 호출과
문구 만들기 밖으로 나간다(이 저장소의 Python 3.12.16에서 재현했다). 그래서 두 log와 `_error_text`의 대체 값은 이름을
`_error_class_name(error)`, 곧 `str.__str__(type(error).__name__)`로 쓴다. `type(error)`는 객체의 type을 바로 읽으므로
`__class__`의 재정의를 거치지 않고, 보통의 `type` metaclass에서 `__name__` 읽기는 클래스에 둔 객체를 돌려줄 뿐이며,
`str.__str__`은 재정의된 method를 부르지 않는다. 같은 재현에서 이 모양은 이름의 `__str__`, `__repr__`, `__format__`을
0번 불렀고, `_error_text`는 하위 클래스를 돌려주지 않았다. metaclass가 `__name__` 읽기 자체를 바꾼 클래스는 실수가
아니라 적대적인 코드이므로 경계의 범위 밖이다(아래 "경계의 범위").

**`_malformed`의 log가 예외 클래스 이름만 남기는 이유.** 실패한 예외를 log의 `exc_info`로 넘기면 logging이 traceback을
쓰면서 그 예외의 `__str__`을 다시 부르고, `__notes__`도 순회한다. Python 3.12.16에서 확인한 결과, `__str__`이 실패해도
traceback은 `<exception str() failed>`로 적고 넘어가지만 그 평가는 일어나며, `__notes__`의 순회가 `SystemExit`을 내면
logging 처리기의 `except Exception`을 지나 log 호출 밖으로 나간다. 그래서 `_malformed`는 `exc_info`를 넘기지 않고
전략 id, 문제의 문구, `_error_class_name(error)`만 적는다. 실패한 예외를 평가하는 일은 `_error_text`의 `str(error)` 한
번뿐이고 그것은 처리기 안에 있다. `__str__`이 `SystemExit` 하위 클래스를 내는 예외로 이 저장소의 해석기에서 센
결과는 다음과 같다. 이 PR의 앞선 구현(커밋하지 않은 판)의 `_malformed`(`exc_info`)와 `_error_text`(`Exception`만 잡음)는 `__str__`을 다섯 번
부르고 그 예외를 `catalog_declaration_mismatch` 밖으로 내보냈다. 앞선 설계의 모양(`exc_info`, `SystemExit`도 잡는
`_error_text`)은 빠져나가지 않았지만 `__str__`을 두 번 불렀다. 위의 모양은 `__str__` 한 번, `__repr__`과 `__format__`
0번이고, 문구 "Adaptee required_indicators are malformed: <예외 클래스 이름>"을 돌려주며 log 기록에 `exc_info`가 없다.
클래스 이름이 `str`의 하위 클래스여도 그 이름의 method는 0번 불리고, 돌려준 문구와 log 인자는 모두 정확히 `str`이다.

**목록의 행 경계(`web_api/repository.py`, 2026-12-22 사람의 결정 2).**

*경계의 범위.* 전략 모듈은 이 저장소의 코드이고, 경계는 그 코드의 실수를 가두며 적대적인 코드를 가두지 않는다.
가두는 것은 전략 하나의 클래스를 registry에서 찾고, 선언을 읽고, 대조하고, 응답 행을 만들고, 순수 JSON 값으로
바꾸는 동안 일어난 모든 `Exception`과 `SystemExit`이다. 가두지 않는 것은 `KeyboardInterrupt`, 요청 취소와 그 밖의 process 제어 신호,
돌아오지 않는 코드, process 상태를 망가뜨리는 코드다. 이 범위 밖의 경우는 이 설계가 막지 않으며, 리뷰에서도 범위
밖으로 보고하고 Blocking으로 세지 않는다.

*조회와 네 단계.* 전략 하나의 행은 다음 순서로 만든다. 0은 지금도 하는 일을 경계 안으로 옮긴 것이고, 1과 2와 3은
지금 코드가 하는 일을 이름 붙인 함수로 나눈 것이다.

0. registry 조회 `self._strategy_registry.get(strategy_id)`: 카탈로그 경로에서는 `KeyError`만 지금처럼 클래스
   없음(`CATALOG_ONLY`로 가는 길)으로 읽고, 다른 예외는 경계까지 빠져나온다. 코드 경로의 id는 `list()`가 준
   것이므로 `KeyError`를 포함한 모든 예외가 경계까지 빠져나온다.
1. 선언 읽기 `_read_declaration(strategy_id, strategy_class)`: 클래스가 있으면 `get_metadata()`,
   `get_parameter_schema()`, `_parameter_defaults(schema)`, `_money_management_options(metadata.money_management)`을
   한 번씩 부르고 결과를 `_DeclarationRead`에 담는다. 그 안의 `(Exception, SystemExit)` 처리기와 log 호출
   (`_LOGGER.exception("strategy %s declaration could not be read", strategy_id)`)은 main의 것을 그대로 옮긴다.
2. 대조 `reconcile_strategy_entry(...)`: 지금과 같다. 모듈 전역 이름으로 부르므로 그 이름을 바꿔 넣는 기존 시험이
   그대로 쓰인다.
3. 응답 행 만들기 `_database_row(row, strategy_class, read, finding)`와 `_code_row(strategy_id, strategy_class, read,
   finding)`: 지금 `_database_option`과 `_code_registry`가 `StrategyOption(...)`을 만드는 식을 그대로 옮긴다.
   `VERSION`, `profile`, `required_indicators`를 읽는 일도 여기서 한다.
4. 순수 값으로 바꾸기 `_plain_option(option)`: `StrategyOption.model_validate_json(option.model_dump_json())`.

`_database_option(row)`과 새 `_code_option(strategy_id)`는 0부터 4까지를 한 `try`로 감싸고
`except (Exception, SystemExit)`에서 `_unlisted_option(...)`을 돌려준다. `list()`와 `_code_registry()`는 행마다 그
함수를 불러 결과를 모은다. registry의 id 목록(`self._strategy_registry.list()`)과 DB 행 읽기는 행 하나의 일이
아니므로 경계 밖이며 지금과 같다. `strategy_id`(카탈로그 경로는 지금처럼 `str(row["strategy_id"])`, 코드 경로는
인자)와 `source`는 `try`에 들어가기 전에 정하므로 처리기에서 언제나 쓸 수 있다.

*행을 정하는 규칙: 예외가 어디서 잡혔는가.* 행은 예외를 잡은 처리기가 정한다. 규칙은 이 하나이고, 두 경로에 다음처럼
적용된다.

| 실패 | 잡는 곳 | 코드 경로의 행 | 카탈로그 경로의 행 |
|---|---|---|---|
| 선언 읽기의 실패: `get_metadata()`, `get_parameter_schema()`, `_parameter_defaults`, `_money_management_options`가 낸 `Exception`이나 `SystemExit` (작업 세션의 해석, 2026-12-22 관리자 확인: 아래 문단) | 1 안의 main 처리기. `declaration_read_failed=True`로 2, 3, 4가 지금처럼 이어진다 | main과 같다. 카탈로그 행이 없으므로 대조 순서의 첫 사유인 `allowlist_only`, `strategy_version`은 클래스의 `VERSION`, 선언 칸은 빈 값, `display_name`은 id로 만든 이름이다 | main과 같다. identity가 다르면 `identity_mismatch`, 같으면 `declaration_read_failed`이고, 값은 카탈로그 행의 값과 `VERSION`이다 |
| 경계까지 빠져나온 예외: 0의 조회(카탈로그 경로의 `KeyError`는 빼고), 1의 처리기 자신(그 log 호출이 낸 예외 포함), 2, 3(`VERSION`과 `profile` 읽기 포함), 4 | 행 경계 | 최소 행(`declaration_read_failed`) | 최소 행(`declaration_read_failed`) |

> **작업 세션의 해석, 2026-12-22 관리자 확인.** 이 문단은 사용자의 결정이 아니다. 결정 2의 "안에서 무엇이든
> 예외를 내면 그 전략은 최소 행이 된다"를 선언 읽기의 실제 실패에 어떻게 적용할지는 작업 세션(worker)이 정했고,
> 관리자가 2026-12-22에 이 읽기를 확인했다.
>
> - **요구를 읽은 방식.** 결정 2의 요구를 "가두기"로 읽는다. registry 조회와 네 단계의 어느 실패든 그 전략의 행은 목록에
>   남고(`runnable` False), 응답은 HTTP 200이며, 다른 행은 그대로다.
> - **실제 선언 읽기의 실패는 지금의 갇힌 행을 지킨다.** `get_metadata()`, `get_parameter_schema()`, `_parameter_defaults`,
>   `_money_management_options`가 낸 `Exception`이나 `SystemExit`은 main의 처리기가 이미 가두고 있고, 그 행은 이미 목록에
>   남는다. 그래서 그 행은 지금 그대로다. 코드 경로는 `allowlist_only`(`strategy_version`은 클래스의 `VERSION`)이고,
>   카탈로그 경로는 identity가 다르면 `identity_mismatch`, 같으면 카탈로그 행의 값과 `VERSION`으로 채운
>   `declaration_read_failed`다. log도 main 그대로 "strategy %s declaration could not be read"와 `exc_info`다.
> - **최소 행이 되는 것.** 그 처리기가 잡지 않는 실패, 곧 조회(카탈로그 경로의 `KeyError`는 빼고), 처리기 자신의 log
>   호출이 낸 예외, 대조, 응답 행 만들기, 순수 값으로 바꾸기에서 빠져나온 예외만 최소 행이 된다.
> - **이렇게 읽은 이유.** main의 시험이 이 행과 log를 고정한다. `test_code_registry_isolates_and_logs_each_declaration_failure`는
>   두 읽기 실패의 행 전체(`allowlist_only`, `strategy_version` "9.9.9", id로 만든 `display_name`, 빈 선언 칸)와 `exc_info`가
>   있는 기록을, `test_declaration_errors_and_system_exit_are_isolated_from_other_rows`는 카탈로그 경로의
>   `declaration_read_failed`와 예외 문구를 담은 `exc_info` 기록을 단언한다. 0.5절은 main의 시험을 고치지 않기로 했다.
> - **관리자의 확인(2026-12-22).** 관리자는 이 읽기를 확인했다. main의 처리기가 이미 가두는 실제 선언 읽기의 실패는
>   main의 행, log, 사유 순서를 지키고, 그것을 고정하는 main의 시험은 바뀌지 않는다. 최소 행은 행 경계까지 빠져나온
>   실패에만 쓴다. 결정 2의 뜻은 한 전략의 어떤 실패도 목록 전체를 실패시키지 않고, 그 전략은 실행할 수 없는 행으로
>   보이며, 다른 행은 그대로라는 것이다. 그래서 실제 선언 읽기의 실패까지 최소 행으로 바꾸는 대안은 택하지 않으며,
>   0.5절의 "기존 시험은 고치지 않는다"에 예외가 없다.

1의 처리기의 log 호출은 main 그대로 `exc_info`를 남긴다(main의 시험이 `record.exc_info`를 단언한다). 그래서 그 log는
실패한 예외의 `__str__`을 한 번 평가하고 `__notes__`를 순회한다. `__str__`의 실패는 traceback이
`<exception str() failed>`로 적고 넘어간다. `__notes__`의 순회가 낸 `Exception`은 logging 처리기가 삼키고, `SystemExit`은
log 호출 밖으로 나와 1에서 빠져나오므로 경계가 최소 행으로 가둔다. 이것은 main에 이미 있는 log이고,
다시 평가하지 않는다는 요구는 경계의 처리기와 `_malformed`에 적용한다.

*순수 값으로 바꾸는 규칙.* `model_dump_json()`은 응답이 쓰는 것과 같은 pydantic serializer로 행을 JSON 문자열(`str`)로
쓰고(`StrategyOption`에는 alias가 없어 FastAPI의 `by_alias=True`와 결과가 같다), `model_validate_json()`은 그 문자열을
다시 읽어 Python 기본 값(`str`, `int`, `float`, `bool`, `None`, `list`, `dict`)과 그것으로 다시 만든 모델과 enum
member만 가진 새 `StrategyOption`을 만든다. 응답에 실리는 행은 이 왕복의 결과가 정한다.

- 왕복이 성공하면 응답에는 바꾼 행이 실린다. 경계 밖에서 행이 다시 거치는 검증은 둘이다. 하나는 `list()`가
  `StrategyListResponse(data=행들)`를 만들 때다. pydantic(2.14.4)은 이미 `StrategyOption`인 행의 필드를 다시 검증하지
  않고 같은 객체를 쓰지만, model의 after-validator `validate_response_invariants`(`web_api/models.py` 970–978행)는 행마다
  다시 돈다. 다른 하나는 FastAPI(0.165.0)의 응답 처리다. FastAPI는 `TypeAdapter.validate_python(value,
  from_attributes=True)`와 `dump_json`을 부른다(`fastapi/routing.py`의 `serialize_response`, `fastapi/_compat/v2.py`).
  이미 `StrategyListResponse`인 응답은 같은 객체로 돌아오고 after-validator도 다시 돌지 않는다(이 저장소에서 세어
  확인했다). 다시 도는 after-validator는 왕복 뒤의 기본 값인 `runnable`, `unrunnable_reason`, `profile`, `profile_id`,
  `profile.id`만 읽고, 같은 검사를 4의 `model_validate_json()`에서 이미 통과했다. 쓰는 값도 모두 기본 값이다. 그래서
  경계 밖에서 전략 코드의 객체가 평가되지 않는다. 시험은 읽을 때마다 세는 depth 값으로 이것을 확인한다(7절). Python 객체로 보면 tuple은 list가 되고 `str`이나 `int`의 하위 클래스는 기본 `str`과 `int`가 되며,
  자유 형식 칸(`dict[str, object]`)의 NaN은 `None`이 된다. 이 세 경우에 응답의 JSON 글자는 바꾸지 않았을 때와 같다(이
  저장소에서 확인했다).
- 왕복이 실패하면 그 행은 최소 행이다. 응답 모델이 받지 않는 값(`supported_timeframes=[3]`의 `3`, `min_history=1.5`)은
  3의 `StrategyOption` 생성에서, JSON으로 쓸 수 없는 값(`object()`), UTF-8로 쓸 수 없는 문자열(짝이 없는 surrogate),
  너무 깊게 중첩된 값은 3이나 4에서 예외를 낸다. 쓰기는 되지만 다시 읽을 수 없는 값도 4에서 실패한다. 예를 들어
  `envelope_tolerance=float("inf")`인 profile은 `StrategyProfile`과 `StrategyProfileResponse`를 지나고
  `model_dump_json()`이 `null`로 쓰지만, `model_validate_json()`은 `float` 칸의 `null`을 받지 않는다. 바꾸지 않았다면
  응답은 `float`로 선언한 칸에 `null`을 실었을 것이다. 이 PR에서는 그 행이 최소 행이 된다(이 저장소에서 확인했다).
  행은 대조 사유가 없을 때만 profile을 싣는다(main과 같은 식). 그래서 이 실패는 카탈로그 경로의 실행할 수 있는 행에서만
  생긴다. 코드 경로의 행은 카탈로그 행이 없어 언제나 `allowlist_only`이므로 profile이 `None`이고, 같은 전략도
  `allowlist_only` 행으로 왕복을 지난다.

*최소 행.* `_unlisted_option(strategy_id, source, row)`는 실패한 객체를 다시 평가하지 않고 다음 값만으로
`StrategyOption`을 만든다. `strategy_id`는 카탈로그 경로에서는 DB의 text 열을 `str`로 읽은 값, 코드 경로에서는
registry의 key다. 코드 경로의 key는 `trading_plugins/discovery.py`의 `discover_strategies`가 기본 `str`로 바꾼 값이다
(아래 "id"). 그래서 두 경로 모두 id는 기본 `str`이고, 그 `replace`와 `title`, log의 `%s`는 전략 코드를 부르지 않는다.
행의 값은 `row.get(열 이름)`으로 읽는다(행은 DB가 준 dict이고 전략 코드가 아니다).
`display_name`은 행의 값이 정확히 `str`이면 그 값, 아니면 지금 코드 경로의 식
(`strategy_id.replace("-", " ").title()`)이다. `strategy_version`은 행의 값이 정확히 `str`이면 그 값, 아니면 `""`다
(`VERSION`은 읽지 않는다). `is_active`와 `is_deprecated`는 행의 값이 정확히 `bool`이면 그 값, 아니면 `True`와
`False`다. 나머지는 `profile_id`와 `profile`이 `None`, `supported_timeframes`, `required_indicators`,
`supported_money_management`, `money_management_availability`가 빈 list, `min_history`가 0, `default_params`와
`default_money_management`가 빈 dict, `runnable` False, `unrunnable_reason`이 `DECLARATION_READ_FAILED`, `source`가
그 경로의 값이다. 이 값은 기본 값과 core-lib의 사유 enum member뿐이고 전략 코드에서 온 것이 없으므로 4를 거치지
않는다.

*경계의 처리기와 실패의 기록.*

```python
# web_api/repository.py  (신규) _database_option과 _code_option의 처리기
except (Exception, SystemExit) as error:   # noqa: BLE001 - 전략 하나의 행을 가둔다
    _LOGGER.error(
        "strategy %s could not be listed; it is listed as declaration_read_failed (%s)",
        strategy_id, _error_class_name(error),
    )
    return _unlisted_option(strategy_id, source, row)

def _error_class_name(error: BaseException) -> str:    # 신규, 모듈 수준. reconciliation.py의 같은 이름과 같은 한 줄
    return str.__str__(type(error).__name__)
```

처리기의 log는 id(기본 `str`)와 예외 클래스 이름(`_error_class_name(error)`, 기본 `str`)만 적는다. `exc_info`를 넘기지
않고 `_LOGGER.exception`도 쓰지 않으며, `str(error)`, `repr(error)`, 형식화, traceback 쓰기를 하지 않는다. `exc_info`가 있는
log는 앞의 `_malformed`에서 본 대로 실패한 예외의 `__str__`을 부르고 `__notes__`를 순회하며, 그 순회가 낸
`SystemExit`은 log 호출 밖으로 나간다(Python 3.12.16에서 확인했다). 그래서 경계의 처리기는 실패한 객체를 다시 평가하지
않고, 실패한 행의 선언과 값도 다시 읽지 않는다. 대가는 경계가 가둔 실패의 traceback이 log에 남지 않는 것이다. 선언
읽기의 실패는 1의 처리기가 지금처럼 traceback을 남긴다. 예외 클래스 이름을 `type(error).__name__` 그대로 넘기지 않는
이유는 앞의 "예외 클래스 이름도 기본 `str`로 바꾸는 이유"와 같다. 보통의 `type` metaclass로 만든 클래스도 이름이 `str`의
하위 클래스일 수 있고, 그 이름을 `%s`로 넘기면 logging이 그 이름의 `__str__`을 불러 거기서 난 `SystemExit`이 처리기
밖으로 나가 `_unlisted_option`에 이르지 못한다(이 저장소에서 재현했다). `_error_class_name`은 두 서비스에 같은 한 줄로
둔다. web-api가 core-lib의 비공개 이름을 가져오지 않게 하고, core-lib에 새 공개 함수를 더하지 않기 위해서다.
metaclass가 `__name__` 읽기 자체를 바꾼 클래스는 실수가 아니라 적대적인 코드이므로 경계의 범위 밖이다.

*id(`trading_plugins/discovery.py`).* `InProcessStrategyRegistry.list()`는 `sorted(self._adaptees)`로 key를
정렬하며(`core_lib/strategy/registry.py` 31–33행), 이 일은 어느 행도 시작하기 전에 경계 밖에서 일어난다. 지금
`discover_strategies`는 `STRATEGY_ID`가 `isinstance(strategy_id, str)`이면 그 객체를 그대로 검사하고 key로 쓴다. 그래서
`str`의 하위 클래스인 id는 둘 중 한 곳에서 목록 전체를 실패시킨다(둘 다 이 저장소에서 재현했다). `__bool__`이나
`__hash__`가 예외를 내는 id는 discovery의 검사(`not strategy_id`, `discovery.py` 97행, 그 뒤 `found.get`)에서 그 예외를
`discover_strategies` 밖으로 낸다. 이것은 hash와 정렬보다 먼저이며, web-api는 시작할 때 registry를 만들지 못한다. 정렬
비교만 예외를 내는 kebab-case id는 discovery와 등록을 지나고 `list()`의 정렬이 그 비교 method의 예외를 그대로 낸다.
고침은 discovery가 id를 받아들이는 곳 하나이며, 바꾼 id로 이후의 모든 검사를 하므로 두 경우를 함께 막는다.

```python
# trading_plugins/discovery.py  (변경) discover_strategies의 후보마다
strategy_id = vars(candidate).get("STRATEGY_ID")
if isinstance(strategy_id, str):
    strategy_id = str.__str__(strategy_id)        # 신규: str의 하위 클래스를 같은 글자의 기본 str로 바꾼다
if not isinstance(strategy_id, str) or not strategy_id:
    ...                                           # 이하 지금 그대로(빈 id, kebab-case, 중복 검사와 등록)
```

`str.__str__`은 기본 `str`이면 같은 객체를 돌려주므로 배포된 전략의 id, 검사, 결함 문구, 등록은 그대로다. 하위
클래스이면 재정의된 method를 부르지 않고 같은 글자의 기본 `str`을 돌려주므로 전략은 빠지지 않고 같은 id로 등록된다.
그 뒤로 registry의 key, `list()`의 정렬, `get`, log의 `%s`, 최소 행의 `replace`와 `title`은 기본 `str`만 본다. 이
범위를 밖으로 둘 근거는 없다. 결정 2의 범위가 가두지 않는 것(`KeyboardInterrupt`, process 제어 신호, 돌아오지 않는
코드, process 상태를 망가뜨리는 코드)에 들지 않고, 같은 결정이 내장 type의 하위 클래스로 생긴 리뷰의 재현(`int`의
하위 클래스인 depth의 `__ge__`가 내는 `SystemExit` 하위 클래스)을 고치라고 했기 때문이다. 목록의 경계 안에서 id를 바꾸는 것은 늦다. 정렬이 행보다 먼저이기 때문이다.
`isinstance`를 속이려고 `__class__`를 바꾼 객체는 적대적인 코드이므로 범위 밖이다.
자금관리 정책의 mode(`discover_money_management`)도 같은 모양이지만 전략 목록의 행이 아니므로 이 이슈에서 바꾸지
않는다(10절).

*없애는 것.* 이 경계가 대신하므로 값마다 미리 검사하던 `_REGISTERED_DECLARATIONS`, `_encode_as_the_response`,
`_registered_declarations`, `_declared_declarations`, `_response_declarations`와, 그 검사가 실패하면 사유를
`DECLARATION_MISMATCH`로 올리던 두 경로의 분기를 없앤다. 그에 따라 쓰지 않게 되는 `TypeAdapter`와 `JSONResponse`의
import도 없앤다.

*바뀌는 결과.* 경계가 가둔 행은 사유가 `declaration_read_failed`다. 그래서 카탈로그에만 있는 행의
`required_indicators_json`이 응답 모델로 바꿀 수 없는 값(예: `[42, ...]`, 짝이 없는 surrogate, 너무 깊은 중첩)을
가지면, 이 PR의 앞선 구현이 `catalog_only`와 빈 목록으로 보이던 것이 이제 `declaration_read_failed`의 최소 행이
된다. 대조가 불일치 문구를 내는 경우(형식이 틀린 등록 depth, 값이 다른 depth, 대조 중에 예외를 내는 선언)는 행을
만들 수 있으면 지금처럼 `declaration_mismatch`다. `StrategyMetadata`가 받는 `supported_timeframes=[3]`과
`min_history=1.5`는 대조를 지나 3의 `StrategyOption` 생성에서 실패하므로 두 경로 모두 `declaration_read_failed`다.
`StrategyMetadata`를 바꾸지 않고 경계만으로 HTTP 200과 다른 행의 보존이 성립하는 것은 `TestClient`로 두 경로를
돌린 읽기 전용 모의 구현으로 확인했다. 선언 읽기의 실패(`get_metadata()`나 `get_parameter_schema()`의 예외)가 내는
행은 main과 같다(작업 세션의 해석, 2026-12-22 관리자 확인, 위 문단).

### 2.2 값 모양

**결정.**

D는 key의 유효 깊이, 곧 같은 series의 선언을 2.1절대로 합친 뒤의 가장 큰 `history_depth`(적지 않은 선언은 1)다.

| 선언 | `market_data["indicators"][key]` |
|---|---|
| D 없음 또는 D = 1(`history_depth: 1`을 적은 경우 포함) | `SeriesValue` 하나이고 tuple이 아니다. 지금과 같은 객체 규칙(`dict(self._indicator_values)`의 얕은 복사) |
| D ≥ 2 | 판단마다 새로 만든 `tuple[SeriesValue, ...]`, 길이는 언제나 D. 시간 순서이고 `[-1]`이 판단 봉의 값이다. `dict` 원소는 `dict(...)`로 복사한다 |

- **첫 봉들의 모양.** 짧은 tuple, `None`, 채움 값은 오지 않는다. Engine과 signal-service가 필요 봉 수를
  `W + D − 1`로 두므로(2.4절) 첫 판단 봉부터 창이 꽉 찬다. 데이터가 모자라면 실행은 시작하지 않고
  "insufficient warm-up history"(backtest) 또는 "insufficient finalized history"(signal)로 멈춘다.
- **실행 timeframe의 한 종목 series.** `tuple[m]`은 `candles[-D:][m]`의 봉에서 낸 값이다. 같은 첨자가 같은
  봉이다. 데이터 공백이 있으면 둘 다 공백 이전의 확정 봉으로 건너뛴다. `candles`는 R봉 이상의 preload로 시작하고
  R ≥ D이므로 첫 판단부터 짝이 맞는다.
- **key 순서.** `strategy_indicators`는 `dict(current)`로 시작해 창을 가진 key의 값만 바꾸므로 key 순서는
  지금과 같다.
- **`dict` 원소를 복사하는 이유.** 창은 D봉 동안 살아 있으므로 전략이 원소의 dict를 고치면 다음 판단의 창이
  오염된다. tuple은 바꿀 수 없고 원소 dict만 복사하면 된다. 값은 `float`이라 얕은 복사로 충분하다.
- **일곱째 key를 두지 않은 이유.** `run.strategy_inputs`의 여섯 key와 그 값을 고정하는 시험 셋
  (`test_engine_passes_exactly_the_six_declared_inputs`, `test_a_strategy_is_called_with_market_data_and_its_open_position`,
  `test_finalized_candle_uses_core_incremental_state_and_adaptee_contract`)이 그대로 남고, 선언과 그 값이 한 key에
  모인다.

```python
# core_lib/series/history.py  (신규)
class SeriesHistoryWindows:
    def __init__(self, depths: Mapping[str, int]) -> None:
        self._depths = {key: depth for key, depth in depths.items() if depth > 1}
        self._windows: dict[str, deque[tuple[datetime, SeriesValue]]] = {
            key: deque(maxlen=depth) for key, depth in self._depths.items()
        }

    @property
    def has_windows(self) -> bool: ...
    def __contains__(self, key: object) -> bool: ...
    def depth(self, key: str) -> int:                       # 창이 없는 key는 1
        return self._depths.get(key, 1)

    def append(self, key: str, source_close: datetime, value: SeriesValue) -> None:
        window = self._windows.get(key)
        if window is None:
            return                                          # 창이 없는 key는 아무 일도 없다
        if window and source_close <= window[-1][0]:
            raise RuntimeError(
                f"series history window for {key} received a bar that does not follow its last bar"
            )
        window.append((source_close, value))

    def extend(self, key: str, items: Sequence[tuple[datetime, SeriesValue]]) -> None:
        for source_close, value in items:
            self.append(key, source_close, value)

    def strategy_indicators(self, current: Mapping[str, object]) -> dict[str, object]:
        result = dict(current)                              # 창이 없으면 지금의 dict(...)와 같다
        for key, window in self._windows.items():
            if len(window) != self._depths[key] or key not in current or window[-1][1] is not current[key]:
                raise RuntimeError(f"series history window for {key} is out of step with its current value")
            result[key] = tuple(dict(value) if isinstance(value, Mapping) else value for _, value in window)
        return result
```

창이 원천 봉의 마감 시각을 함께 두는 이유: 같은 봉이 두 번 들어오는 일(0.1절 5의 재시도)을 `append`에서 바로
거부한다. 마지막 원소의 객체만 비교하면 같은 봉이 창 안에 두 번 있어도 통과하기 때문이다.

```python
# core_lib/strategy/base.py  (변경)
@staticmethod
def series(inputs, name, params, timeframe=None) -> object:
    value = <지금 그대로 key로 찾기, 없으면 지금의 KeyError>
    return value[-1] if isinstance(value, tuple) else value          # 변경: 판단 봉 값

@staticmethod
def series_history(inputs, name, params, timeframe=None) -> tuple[object, ...]:   # 신규
    value = <series와 같은 key로 찾기, 없으면 같은 KeyError>
    if not isinstance(value, tuple):
        raise TypeError(f"series {key!r} carries one value; declare history_depth above 1 to read earlier values")
    return value
```

`series`가 tuple을 풀어 주는 이유: D를 나중에 더한 전략도 판단 봉 값을 읽는 코드를 고치지 않아도 되고, scaffold가
만든 `analyze`도 그대로 동작한다. 등록된 series의 값은 tuple이 아니므로 풀어 줄 대상이 다른 것과 섞이지 않는다.

### 2.3 미래 참조 없음

세 부분으로 나누고 부분마다 시험을 둔다. 시험의 기대값은 구현의 분할 식을 다시 계산하지 않고, 손으로 적은 값으로
둔다(7절의 probe 기준표).

**(a) 판단 봉과 그 이전의 확정 봉만 넘긴다.** 창에 들어가는 값은 `state.update(원천 봉)`의 반환값뿐이고, 원천 봉은
preload(실행 시작 시각까지 마감된 봉)이거나 `_update_indicators`가 `close_time ≤ 판단 봉 마감`으로 고른 봉이다.
preload를 `len − k`에서 나누는 것은 같은 경계 안의 일이다. `strategy_indicators`는 창의 끝이 판단 봉의 현재 값과
같은 객체인지 확인하므로, 창이 어긋나면 전략을 부르기 전에 멈춘다.

**(b) 더 긴 timeframe series는 마감된 봉만 넘긴다.** 이전 봉은 그 series 자신의 timeframe에서 이전에 마감된
봉이다(2.5절). 창은 그 흐름의 봉이 판단 봉 마감 시각까지 닫힐 때만 늘어나므로, 상위 봉이 새로 마감되지 않은
판단 봉에서는 직전 판단과 같은 창이 온다. 창의 끝은 `close_time ≤ 판단 봉 마감`인 마지막 원천 봉의 값이다.
마감 시각이 판단 봉 마감과 같은 상위 봉은 그 판단에서 창에 들어간다.

**(c) 이전 값은 그 봉이 마감될 때 계산된 값이고, 나중 데이터로 다시 계산하지 않는다.** 창은 `update`의 반환값을
그 자리에 보관할 뿐 다시 계산하지 않는다. preload의 값은 시드 뒤 하나씩 `update`한 반환값이며, 그 시점의 상태는
그 봉까지의 데이터만 보았다. 판단마다 새 상태를 더 긴 구간으로 다시 시드하는 구현은 시드 길이에 따라 값이
달라지는 series(EMA, 시험의 probe)에서 다른 값을 내므로 시험이 잡는다.

### 2.4 warm-up과 호출 순서

**결정.** 한 종목 series의 필요 봉 수에 `min_history` 대신 `required_bars`를 쓴다.

- Engine: `_warmups_by_stream`의 주 종목 흐름 줄만 `resolved.required_bars`로 바꾼다. paired series는 D가 1이라
  값이 같고, 참조 종목 흐름 줄과 paired의 쌍 수 검사(`_short_warmups`, `_prepare_paired_histories`)는 고치지
  않는다. preload 자르기, `_warmup_span`의 bounded 읽기 경계, 경계를 푼 재시도는 `_required_warmups`를 읽으므로
  저절로 따라간다.
- signal-service `start`: `required_warmups`의 주 종목 흐름 줄만 `spec.required_bars`로 바꾼다.
- `series.warmup_is_the_longest_requirement`와의 관계: 값 `"longest_requirement_per_stream"`은 그대로이고 문장의
  "the registered warm-up of each series resolved on that timeframe"이 "... plus its declared history depth
  minus one"이 된다(2.10절). D가 1이면 식이 지금과 같으므로 그 항목의 시험 셋은 바뀌지 않는다.
- `BACKTEST_RUN_LOCAL.warmup_candles`는 지금처럼 실행 흐름 preload의 길이다. `INDICATOR_DEFINITION.min_history`는
  registry warm-up(W) 그대로다(`engine.py` 2247–2278행이 `spec.min_history`를 쓴다).
- 늘린 봉의 쓰임: 실행 timeframe의 한 종목 series는 R − (D − 1) ≥ W봉으로 시드한 뒤 D − 1봉을 `update`해 창을
  채운다. 다른 timeframe의 한 종목 series는 R − D ≥ W − 1봉으로 시드한 뒤 D봉을 `update`하고 마지막 값이 지금처럼
  현재 값이 된다.

```python
# core_lib/series/history.py  (신규)
def seed_and_buffer(
    state: SeriesState,
    candles: Sequence[Candle],
    updates: int,
    check: Callable[[SeriesValue], None],
) -> list[tuple[Candle, SeriesValue]]:
    if updates < 0 or updates > len(candles):
        raise ValueError("preload updates must fit inside the preload")
    state.seed(candles if updates == 0 else candles[: len(candles) - updates])   # k = 0은 받은 객체 그대로
    buffered: list[tuple[Candle, SeriesValue]] = []
    for candle in candles[len(candles) - updates :]:
        value = state.update(candle)
        check(value)                                   # 지금처럼 유한성 검사가 warm-up 검사보다 먼저
        if not state.warmed_up:                        # update마다 한 번 읽는다
            raise ValueError("indicator state did not warm up after required preload")
        buffered.append((candle, value))
    if updates == 0 and not state.warmed_up:           # k = 0일 때만 시드 뒤에 한 번 읽는다
        raise ValueError("indicator state did not warm up after required preload")
    return buffered
```

**지금의 호출 순서를 지키는 규칙.** 선언하지 않은 실행은 상태 호출, 유한성 검사, `warmed_up` 읽기, 전략 입력의
key 순서, snapshot 기록 순서가 지금과 같아야 한다. 이 함수는 k가 0이면 `seed(같은 객체)`와 `warmed_up` 한 번,
k가 1이면 `seed(처음 len − 1개)`, `update(마지막)`, 검사, `warmed_up` 한 번을 부른다. 지금 코드와 같다.

| spec 종류 | 지금의 preload 호출(Engine, signal 모두) | D가 1일 때 새 코드 |
|---|---|---|
| 실행 timeframe, 한 종목 | `seed(preload 목록 그 객체)`, `warmed_up` 한 번 | `seed_and_buffer(k = 0)`: 같다 |
| 다른 timeframe, 한 종목 | `seed(preload[:-1])`, `update(preload[-1])`, 유한성 검사, `warmed_up` 한 번 | `seed_and_buffer(k = 1)`: 같다. 현재 값과 원천 봉을 적는 일이 `warmed_up` 읽기 뒤로 옮겨지나, 그 사이에 실패하면 실행이 멈추므로 보이는 차이가 없다 |
| paired | `seed(primary[:-1], reference[:-1])`, `update(마지막 쌍)`, 유한성 검사, `warmed_up` 한 번 | 코드를 고치지 않는다 |

판단 봉마다의 호출 순서(Engine: 흐름 순서대로 원천 봉마다 spec 순서의 `update`와 검사, 이어서 paired, 이어서 spec
순서의 판단 봉 행, 이어서 spec 순서로 `_indicator_values`를 다시 만듦. signal: 다른 흐름 전진, 실행 timeframe
spec 순서의 `update`와 검사)는 바뀌지 않는다. 창이 없는 key에 대해 `append`, `extend`는 아무 일도 하지 않고,
`is_warmup` 1 행도 생기지 않는다.

이 규칙은 두 시험(`test_an_undeclared_run_keeps_the_baseline_series_call_trace`,
`test_an_undeclared_session_keeps_the_baseline_series_call_trace`)이 고정한다. 두 시험은 상태의 `seed`, `update`,
`warmed_up` 읽기, 유한성 검사 함수, `INDICATOR_SNAPSHOT` 기록, 전략이 받은 key 순서를 하나의 순서 목록으로 기록해
손으로 적은 기대 목록과 비교한다. 구현 단계는 이 두 시험을 production 파일을 고치기 전에 쓰고 돌려 통과시키며
(그때의 코드가 기준이다), 구현 뒤에도 고치지 않은 채 통과시킨다(8절의 순서).

### 2.5 "이전 봉"의 뜻

| series | 판단 t의 창 | 이전 봉 |
|---|---|---|
| 실행 timeframe, 한 종목 | 마감 시각이 `candles[-D:]`의 마감 시각인 봉들의 값 | 실행 흐름에서 판단 봉 이전에 확정된 봉. 데이터 공백이 있으면 공백 이전의 확정 봉이다. 공백은 `candles`의 마감 시각으로 알 수 있다 |
| 다른(같거나 더 긴) timeframe, 한 종목 | 그 timeframe에서 마감 시각이 t 이하인 마지막 D봉의 값 | 그 series 자신의 흐름에서 이전에 마감된 봉. 직전 판단 봉에서 읽은 값이 아니다. 실행 흐름의 공백 안에서 마감된 상위 봉도 창에 들어간다. backtest만 받는다(2.7절, 2.9절) |
| paired(BETA, CORREL) | 받지 않는다. D 1만 된다 | 해당 없음(2.1절) |
| 출력이 여럿인 series(밴드, 패턴) | 원소 하나가 그 봉의 출력 dict 전체 | 출력별로 따로 밀리지 않는다. 같은 원소의 출력은 같은 봉의 것이다 |

### 2.6 Evidence

**결정.**

1. `resolved_indicators_json`의 항목은 지금의 `{"name", "params", "timeframe", "version"}`에 D가 2 이상일 때만
   `"history_depth": D`를 더한다.
2. D 2 이상인 key에 대해 창을 위해 남긴 값을 `INDICATOR_SNAPSHOT` 행으로 남기고 `is_warmup`을 1로 적는다. 대상은
   둘이다.
   - preload에서 버퍼한 값 전부(실행 timeframe 한 종목 series는 D − 1개, 다른 timeframe은 D개). `feature_ts`,
     `candle_open_time`, `candle_close_time`은 그 원천 봉의 시각이다.
   - 한 판단 봉에서 같은 key에 값이 둘 이상 들어올 때 마지막을 뺀 값 전부. 짧은 timeframe과 paired를 막았으므로
     이 일은 실행 흐름의 공백 안에서 상위 봉이 둘 이상 마감될 때만 생긴다. D보다 많이 들어오면 앞선 값은 전략이
     보기 전에 창에서 밀려나지만 기록은 남는다.
3. 판단 봉 행(`is_warmup` 0, key당 판단 봉마다 한 행)은 지금과 같다. 판단 봉 행을 쓰는 코드는 행 하나를 쓰는
   보조 함수 `_record_indicator_snapshot(key, value, source_candle, *, is_warmup)`로 옮기되 같은 열과 값을 같은
   순서로 쓴다.
4. 새 열, 새 표, 스키마 판 변경, 패키지 판 변경은 없다.

**`is_warmup`의 뜻.** 지금 DB 설계 문서는 "워밍업 구간의 값이면 1"이라 적는다(`docs/fullspec/backtest_v2_detailed_design_database.md`
1623행). 이 설계 뒤의 뜻은 "판단 봉 격자의 행이 아니라 `history_depth` 창을 위해 남긴 값이면 1"이며, 위 2의 두
경우다. 이 기록은 창에 들어간 값의 보관 기록이다. 그래서 전략에 끝내 넘어가지 않은 값(한 판단에서 D보다 많이
들어온 값)도 남고, 같은 원천 봉이 `is_warmup` 1 행과 `is_warmup` 0 행에 함께 있을 수 있다. 다른 timeframe
series의 마지막 preload 값은 첫 판단에서 새 상위 봉이 마감되지 않으면 그 판단의 현재 값이기도 하기 때문이다.
그 행을 이렇게 고친다. `is_warmup` 0 행의 수와 시각은 바뀌지 않으므로 그것만 세는 `_indicator_failures`는
그대로다.

**창을 Evidence에서 되만드는 규칙.** key k, 판단 시각 t의 창은 k의 행(`is_warmup` 0과 1 모두) 가운데
`candle_close_time ≤ t`인 것을 `candle_close_time`별로 하나씩 모아 시각 순으로 놓았을 때 마지막 D개의 값이다.

**행 값을 읽는 규칙.** `value`가 있으면 그 수다. 없으면 `value_json`을 읽고 `null`인 출력을 NaN으로 읽는다.
Evidence는 비유한 출력을 `null`로 쓰므로(`engine.py` 2394–2411행), 창의 원소와 Evidence 원소는 출력마다 "둘 다
유한하고 같다" 또는 "둘 다 유한하지 않다"이면 같다. NaN과 무한대는 Evidence에서 구별되지 않는다. 비유한 출력은
registry가 정의하지 않는 출력으로 적은 key에서만 받아들여지고(2.8절), 그런 출력은 지금 Bollinger `percent_b`
하나이며 그 값은 NaN만 낸다.

**같은 시각 같은 값 불변식.** 같은 key와 같은 `candle_close_time`을 가진 행은 `value`와 `value_json`이 같다.

**선언하지 않은 실행의 해시가 바뀌지 않는 근거.**

1. Evidence 스키마와 `EVIDENCE_SCHEMA_VERSION`("1.13.0")이 그대로다.
2. `config_hash`와 해시되는 `BACKTEST_RUN_LOCAL`이 담는 `engine_version`과 `core_lib_version`이 그대로다(패키지
   판 1.5.0과 0.2.0을 올리지 않는다).
3. D가 1이면 `resolved_indicators_json` 항목이 지금과 같은 key 넷이고 순서도 같다. 그러므로 `config_hash`도 같다.
4. D가 2 이상인 key가 없으면 `is_warmup` 1 행이 하나도 생기지 않고 `snapshot_seq`의 번호가 지금과 같다.
5. 호출 순서와 인자가 지금과 같다(2.4절). 판단 봉 행의 값과 순서도 같다.
6. 창이 없으면 `strategy_indicators`가 `dict(current)`를 돌려주므로 전략의 입력과 판단이 같고, 그 뒤의 모든 표가
   같다.
7. 전략 선언(`metadata.required_indicators`)은 Evidence에 그대로 기록되지 않는다(`engine.py`에서 그 목록은 해석에만
   쓰인다). 그러므로 `history_depth: 1`을 적은 선언과 적지 않은 선언의 해시도 같다.

시험은 기존 고정값(`_EVIDENCE_GOLDEN_HASHES`)과 그 시험을 고치지 않고 통과시키는 것, 호출 순서 시험(2.4절),
`history_depth` 1과 무선언의 해시가 같은 신규 시험, 그리고 worker가 배포된 전략 둘(하나는 turtle)로 변경 전후를
비교하는 것이다. 마지막 둘은 서로 보완한다. 새 코드 안에서의 비교만으로는 두 실행이 함께 기준에서 벗어난 경우를
잡지 못하므로, 기준과의 비교는 호출 순서 시험, 고정값, worker의 변경 전후 비교가 맡는다.

**D를 선언한 전략의 다른 series 값.** `TRADE_FEATURE_SNAPSHOT`과 자금관리 정책의 변동성 입력은 지금처럼
`_indicator_values`의 판단 봉 값을 읽고 tuple을 받지 않는다. 그러나 그 값 자체는 D에 따라 달라질 수 있다. D가 그
흐름의 R을 키우면(1절의 공식) 그 흐름의 preload가 길어지고, 같은 흐름의 다른 한 종목 series(지표와 패턴, 정책이
읽는 ATR 포함)도 더 긴 구간으로 시드된다. 한 종목 series는 Engine과 signal 모두 그 흐름의 R봉에서 자기 k(1절)를
뺀 봉으로 시드하기 때문이다(`engine.py` 489–492행과 607–620행, 실행 timeframe은 `service.py` 211행과 253행).
signal에서 depth가 R을 키울 수 있는 흐름은 실행 흐름뿐이다(다른 timeframe의 depth는 `start`가 거부한다). EMA와 ATR처럼 상태를 이어 가는
series는 같은 봉의 값이 시드 길이에 따라 다르므로(0.2절), 그 전략의 판단 봉 값, 진입 계획의 변동성,
`TRADE_FEATURE_SNAPSHOT`이 D를 적지 않았을 때와 다를 수 있다. paired series는 여기에 들지 않는다. 두 경로 모두
paired series를 흐름의 R과 무관하게 맞물린 쌍의 마지막 W개로 시드하므로(0.2절, `engine.py` 2072–2080행,
`service.py` 243–250행) D 1인 paired series의 시드와 값은 D가 R을 키워도 그대로다. 이 변화는 D 2 이상을 선언한
전략의 실행에만 생긴다. 선언하지 않은 전략은 R이 그대로이므로(위 근거) 값도 그대로다. 같은 일이 지금도 다른
series를 선언에 더할 때 생긴다. 이 사실은 규범 문서와 skill에 적고(2.11절) 시험으로 고정한다(7절).

**turtle 자금관리의 일간 N(2026-12-22 사람의 결정 1과 그 변경, 11.2.2절과 11.2.3절).** depth의 영향은 같은 흐름의
series에 그치지 않을 수 있다. turtle 자금관리의 일간 N은 실행이 시작되기 전에 Engine이 읽어 둔 일봉 목록의 처음부터
계산되고, 선언한 `history_depth`는 그 목록에 실행 시작 전의 일봉이 몇 개 들어가는지를 바꿀 수 있다. 그러므로 선언이
다른 실행 사이에서는 N이 다를 수 있으며, 같은 N을 가정해서는 안 된다. N의 식과, 판단에 판단 봉 마감 시각까지
마감된 일봉의 N만 쓰는 규칙은 바뀌지 않는다.

이 문단은 메커니즘을 적을 뿐이며, N이 달라지는 경우를 열거하거나 어떤 조건에서만 달라진다고 한정하지 않는다. 문장의
각 부분은 다음처럼 코드로 확인했다.

| 문장의 부분 | 근거 |
|---|---|
| N은 실행이 시작되기 전에 읽어 둔 일봉 목록의 처음부터 계산된다 | `Engine.run`은 `_load_histories`가 읽은 목록을 `_series_histories`에 두고(`engine.py` 497–498행), 봉을 돌기 전에 `_prepare_money_management_sources`를 부른다(519행, 정의는 2157–2181행). 그 함수는 `_turtle_n_from_daily`(2183–2194행)로 `_series_histories`의 `(종목, "1d")` 목록을 `turtle_n_series`(`core_lib/money_management/policies.py` 95–130행)에 넘긴다. `turtle_n_series`는 목록의 처음 `n_period`개 true range의 평균에서 시작해 Wilder 평활로 이어 간다 |
| 선언한 depth는 그 목록에 실행 시작 전의 일봉이 몇 개 들어가는지를 바꿀 수 있다 | depth는 그 series의 `required_bars`(W + D − 1, `series_resolution.py` 85–88행)를 늘리고, `_warmups_by_stream`(`engine.py` 1965–1987행)은 흐름마다 그 최댓값을 필요한 봉 수로 둔다. `_warmup_span`(2043–2049행)은 그 수로 읽기 기간을 구하고(`_WARMUP_SPAN_FACTOR`, 215행), `_load_histories`(1989–2015행)는 그 기간에서 정한 하한으로 일봉을 포함한 모든 흐름을 읽을 수 있다 |
| N의 식과 판단 봉 마감까지 마감된 일봉만 쓰는 규칙은 바뀌지 않는다 | 이 branch는 `core_lib/money_management`와 `trading_plugins/money_management`를 바꾸지 않는다. `git diff main...HEAD`의 `engine.py`에서 `_load_histories`, `_short_warmups`, `_warmup_span`, `_read_histories`, `_prepare_money_management_sources`, `_turtle_n_from_daily`, `_money_management_volatility`(1263–1303행)의 본문은 바뀌지 않았고, 흐름의 필요한 봉 수에 닿는 변경은 `_warmups_by_stream`이 `resolved.min_history` 대신 `resolved.required_bars`를 쓰는 한 줄이다. 판단에 쓰는 N은 `_turtle_n_values` 가운데 마감 시각이 판단 봉의 마감 시각 이하인 마지막 값이다(1297행) |
| N을 따르는 값 | turtle의 `plan_entry`(`trading_plugins/money_management/turtle.py` 77–128행)는 손절 거리를 N × `stop_n_multiple`로, 수량을 `risk_inputs`(`policies.py` 72–92행)의 위험 예산(equity × `risk_per_trade`) ÷ 손절 거리로 정한다. 그래서 N이 다르면 손절 거리와 수량도 달라질 수 있고(N의 차이가 반올림 아래로 작으면 같을 수도 있다), 손절에서의 계획 손실은 위험 예산 그대로다 |

**main에 이미 있는 의존.** main의 `engine.py`도 같은 구조다(`_WARMUP_SPAN_FACTOR` 206행, 하한을 거는 1967행,
`_warmup_span` 2008행, `_turtle_n_from_daily` 2148행). 다른 점은 흐름의 필요한 봉 수가 `resolved.min_history`라는
것뿐이다(1936행). 그래서 main에서도 선언한 series에 따라 읽히는 일봉의 수가 달라질 수 있고, depth는 그 수를 바꿀 수
있는 길을 하나 더한다. depth를 선언하지 않은 전략(적지 않거나 1로 적은 전략)은 흐름의 필요한 봉 수가 main과 같으므로
이 이슈로 N이 바뀌지 않는다.

**turtle에는 새 다이어그램과 새 시험이 없다.** 이 이슈는 turtle에 새 type, 호출 흐름, 결정을 더하지 않는다. 그래서
4절, 5절, 6절에 turtle의 다이어그램이 없고 7절에 turtle의 새 시험이 없다. 읽힌 일봉의 수에 따라 N이 달라질 수 있다는
것은 식에서 바로 나오므로 시험하지 않는다(11.2.3절). 지켜야 할 성질은 이 branch에 이미 있는 시험이 고정한다(7절의
"2.6절, turtle의 일간 N" 행).

- N의 식: `services/core-lib/tests/test_money_management.py::test_turtle_n_uses_only_finalized_candle_values_and_wilder_update`
- 미래 참조 없음: `services/backtest-service/tests/test_strategy_contract_engine_layer.py::test_turtle_sized_from_the_last_daily_bar_closed_by_the_decision`,
  `services/backtest-service/tests/test_engine_and_harness.py::test_vessel_turtle_uses_only_prior_finalized_daily_n_and_records_plan`
- depth가 그 흐름의 warm-up을 늘림: `services/backtest-service/tests/test_engine_and_harness.py::test_history_depth_extends_the_warmup_of_its_stream`,
  `services/core-lib/tests/test_series_resolution.py::test_required_bars_and_preload_updates_follow_the_declared_depth`

### 2.7 backtest와 signal-service의 일치, 실패한 poll과 rewarm의 복구

**결정.**

1. 두 경로는 시드 분할(`seed_and_buffer`), k의 규칙(`ResolvedSeriesSpec.preload_updates`), 필요 봉 수
   (`ResolvedSeriesSpec.required_bars`), 창과 입력 조립(`SeriesHistoryWindows`), 창 원소의 받아들임
   (`check_series_value`, 2.8절)을 core-lib의 같은 코드로 부른다.
2. signal 생성은 실행 timeframe의 한 종목 series에 창을 넘긴다. 다른 timeframe의 D 2 이상은 `start`에서
   `ValueError`로 거부한다(literal timeframe이 실행 timeframe과 다르면 거부하므로 `60m`도 거부된다). 다른
   timeframe의 시드 구간이 이미 다르기 때문이다(0.1절 3). paired의 D 2 이상은 해석 단계에서 거부된다(2.1절).
3. **일치 조건(정의 P).** 이 문서에서 "signal 생성의 창이 backtest의 창과 같다"는 말은 아래 정의 P가 성립하는
   경우만 뜻한다. 정의는 여기 한 곳에만 두고, 0.3절, 10절, 능력 문장(2.10절), 규범 문서와 두 skill의 문장(2.11절),
   시험 계획(7절)은 이 정의를 글자 그대로 옮기거나 "정의 P"로 가리키며 조건을 빼거나 더하지 않는다. 규범 문서는
   아래 인용 블록을 그대로 옮기고, 능력 문장과 두 skill은 그 영어 문장(P-EN)을 그대로 옮긴다.

   > **정의 P.** signal 세션과 backtest 실행이 판단 봉 t에서 실행 timeframe의 창 key에 같은 tuple을 넘기는 것은 다음
   > 다섯이 모두 성립할 때다. 여기서 "signal 생성의 정책"은 signal 생성이 `manual` mode로 만든 runtime의 정책이다.
   > 전략이 자금관리를 지원하면 manual 정책이고(지원 목록에 `manual`이 없거나 결정 형식이 `TradingSignal`이면 signal
   > 생성이 시작하지 않는다), 자금관리를 지원하지 않으면 정책이 없다.
   > - P1 같은 선언: 같은 전략 클래스와 판, params, 종목, 실행 timeframe, registry다.
   > - P2 같은 선택: backtest의 선택이 실행 timeframe에 series를 더하지 않는다. 곧 backtest의 `indicator_mode`가
   >   `auto`이거나, `explicit`이되 그 목록이 실행 timeframe에서 고르는 series가 전략 선언과 backtest의 자금관리 정책이
   >   실행 timeframe(`"strategy"`)에 요구하는 series뿐이다(`all`은 등록된 지표 전부를 실행 timeframe에 더하므로 이
   >   조건을 깨뜨린다). 그리고 그 선택으로 backtest가 실행 timeframe에서 계산하는 series가, signal 생성이 그
   >   timeframe에서 해석하는 series, 곧 전략 선언과 signal 생성의 정책이 실행 timeframe에 요구하는 series를
   >   `indicator_mode` `auto`로 해석한 series와 같다. signal 생성의 정책이 없으면 전략 선언만이다.
   > - P3 같은 정책 warm-up: backtest의 자금관리 정책이 실행 timeframe에 요구하는 warm-up이 signal 생성의 정책의
   >   요구와 같다. 정책이 없는 쪽의 요구는 없음이다. P1, P2와 함께 두 경로가 같은 수의 봉으로 시드한다.
   > - P4 같은 시드 구간의 끝: backtest의 실행 시작 시각이, signal 세션이 마지막으로 시작하거나 다시 데울 때 판단한
   >   봉의 여는 시각과 같다. 그러면 두 경로가 같은 봉들로 시드한다.
   > - P5 같은 캔들: 첫 시드 봉부터 t까지 두 경로가 같은 캔들을 받고, t는 그 세션의 다음 다시 데우기 이전이다.
   >
   > 하나라도 깨진 실행은 다른 값을 넘길 수 있다. 판단 봉 값도 지금 같은 이유로 다를 수 있다.

   **P-EN.** 정의 P를 옮긴 영어 문장이다. 정책의 정의, 다섯 조건, 마지막 문장이 위와 하나씩 대응한다(영어에서는
   정책의 정의를 맨 앞에 둔다).

   > Signal generation's policy below is the policy of the runtime it builds in manual mode: the manual policy when
   > the strategy supports money management (signal generation does not start when manual is not among the supported
   > modes or the strategy declares the TradingSignal decision contract), and no policy when the strategy does not.
   > Signal generation passes the same tuple as a backtest at a decision when all five of these hold: (1) the same
   > strategy class and version, params, symbol, run timeframe and registry; (2) the backtest's selection adds no
   > series on the run's timeframe, meaning its indicator mode is auto, or explicit with a list that picks there only
   > the strategy's declarations and the series the backtest's money-management policy requires on the strategy
   > timeframe (indicator mode all adds every registered indicator there and breaks this), and with that selection the
   > backtest computes on the run's timeframe the same series that signal generation resolves there, which are the
   > strategy's declarations and the series its policy requires on the strategy timeframe, resolved in indicator mode
   > auto, or the strategy's declarations alone when it has no policy; (3) the
   > backtest's money-management policy requires the same warm-up on the run's timeframe as signal generation's
   > policy, a side without a policy requiring none, so with (1) and (2) both seed from the same number of bars;
   > (4) the backtest starts at the open time of the bar the session decided when it last started or rewarmed, so both
   > seed from the same bars; (5) both receive the same candles from the first seed bar to the decision, and the
   > decision comes before the session's next rewarm. A run that breaks any of these can pass different values, as it
   > already can for the deciding value.

   **P의 근거(정의에 옮기지 않는 설명).**
   - signal 생성의 정책: `start`는 언제나 `{"mode": "manual"}`로 `create_runtime`을 부르고, `create_runtime`은 전략이
     자금관리를 지원하지 않으면 정책 없이 돌아온다(0.2절, `manager.py` 80–81행). Engine도 같은 함수를 부르므로 그런
     전략은 backtest에서도 정책이 없고, P2의 정책 부분은 비며 P3은 언제나 성립한다. 자금관리를 지원하는 전략은
     signal에서 manual 정책(실행 timeframe의 `ATR(period=14)`, `min_history` 14)을 받는다. 그 전략의 backtest에서
     P2와 P3은 정책의 이름이 아니라 실행 timeframe의 실제 선택과 warm-up 요구로 정해진다. 예를 들어 manual이나
     `atr_period` 14인 `signal_exit_atr`로 `auto` 실행하면 둘 다 성립하고, `atr_period`가 14가 아니면 warm-up 요구가
     달라 P3이 깨진다. 정책 요구가 manual과 같아도 `explicit` 목록이 실행 timeframe에 series를 더하거나 실행이
     `all`이면 P3은 성립하지만 P2가 깨진다. 정책 요구가 같다는 것만으로는 P2가 성립하지 않는다. 깨진 P2가 창에 닿는
     길은 다음 항목에 적는다.
   - P1–P3: 실행 흐름의 R은 전략 `min_history`, 그 흐름 series의 `required_bars`(paired는 W), 그 흐름 정책 요구의
     최댓값이다(1절). 정책 요구에는 `"strategy"` 요구가 들고, 1d 실행이면 정책의 `1d` 요구(turtle의 `TURTLE_N`)도
     든다(0.2절). signal은 언제나 `auto`로 해석하고(`service.py` 132–152행) Engine은 실행의 `indicator_mode`를
     따른다(`engine.py` 449–460행). `explicit`의 선택은 목록 그 자체이며, Engine은 전략 선언과 정책 요구 가운데
     빠진 것이 있는 목록만 거부하고 더한 것은 받는다(`engine.py` 467–485행). P2는 고른 series가 같기를 요구하는
     조건이다. 한쪽 선택에만 있는 series는 창 key의 상태, 갱신, 받아들임 검사에 관여하지 않으므로, P2가 깨진 선택이
     창 key의 tuple에 닿을 수 있는 길은 그 흐름의 R, 곧 창의 시드 길이 하나다. 그리고 한쪽에만 있는 series가 R을
     바꾸는 것은 그 warm-up W가 그 흐름의 나머지 요구 가운데 가장 긴 것보다 클 때뿐이다. 그때 창을 가진 series를
     포함해 그 흐름의 한 종목 series가 더 긴 구간으로 시드된다. 예: manual 기준표의 구성(7절, R 14)에 `explicit`로
     `EMA(period=21)`를 더하면 R이 21이 되어 창의 시드가 11봉에서 18봉이 된다. 같은 `EMA(period=21)`를
     `EMA(period=200)`을 선언한 전략(`supertrend_ema200_flip.py` 84행)의 실행에 더하면 R은 200 그대로이고, manual
     기준표의 구성에 `EMA(period=9)`를 더해도 R은 14 그대로다. 7절의 P 시험이 manual 기준표 구성의 두 경우(EMA 21과
     EMA 9)를 고정한다. `all`은 등록된 지표 전부(오늘 warm-up 최댓값 200)를 실행 timeframe에 더하므로 R이 200보다
     작은 흐름에서만 R을 키운다. R을
     바꾸지 않는 선택의 차이도 P2를 깨뜨린다. P는 일치를 말하는 조건일 뿐이고, 조건이 깨진 실행이 반드시 다른 값을
     낸다는 뜻이 아니다(아래).
   - P4: backtest의 preload는 마감 시각이 실행 시작 이하인 마지막 R봉이고, 첫 판단 봉은 여는 시각이 실행 시작
     이상인 첫 봉이다. signal `start`는 `decision_time`까지 확정된 마지막 봉을 판단하고 그 앞 R봉으로 시드한다
     (0.2절). `rewarm`은 그때의 `decision_time`으로 `start`를 다시 부르므로 시드 구간이 그 판단 봉으로 옮겨 간다.
     더 일찍 시작한 backtest는 같은 판단 봉에서 더 앞선 구간으로 시드된 뒤 더 많은 봉을 `update`한 상태다.
   - P5: 같은 봉을 같은 순서로 `update`한다는 조건이다. signal은 공백이나 밀린 봉을 만나면(기존
     `SignalStateRecoveryRequired`), 그리고 창을 가진 세션은 `_last_close` 이전에 실패한 poll 뒤에도(아래 4) 다시
     데운다. 다시 데운 뒤의 창은 그 판단 봉에서 시작한 backtest(P4)의 창과 같고, 공백을 지나 계속 달린 backtest의
     창과는 상태를 이어 가는 series에서 다를 수 있다. `_last_close` 뒤의 실패는 그 자체로는 다시 데우기를 부르지
     않고 같은 봉을 다시 `update`하지도 않으므로 P5를 깨지 않는다. 그 뒤의 poll이 공백 보고나 밀린 봉을 만나 다시
     데우는 것은 앞에 적은 기존 경우이며, 실패한 poll이나 `rewarm` 뒤의 poll에서도 같다.
   - P가 주는 것은 실행 timeframe 창 key의 tuple이 같다는 것뿐이다. 두 경로가 같은 R봉을 core-lib의 같은 코드
     (`seed_and_buffer`, 같은 k)로 시드하고, 같은 봉을 같은 순서로 `update`하며, 같은 받아들임 규칙(2.8절)을 쓰기
     때문이다. P는 다른 key, 다른 timeframe series, paired series의 값에 대해 말하지 않는다. 조건 하나가 깨진 실행이
     반드시 다른 값을 낸다는 뜻도 아니다. 선형 경로에서 SMA로 시드한 EMA처럼 시드 길이와 무관한 경우가 있다.
   - 이 의존(시드 길이와 시작 시점)은 depth 1의 현재 값에도 이미 있다. EMA의 판단 봉 값이 R에 따라 다르기
     때문이다(0.2절). 창은 그 의존을 물려받을 뿐 새로 만들지 않는다.

   **P가 깨진 실행은 거부하지 않고 문서화한 한계로 둔다.** 고른 이유는 셋이다.
   - 같은 차이가 depth 1의 판단 봉 값에도 이미 있다. 창만 거부해도 차이는 사라지지 않고, depth 1까지 거부하면 지금
     되는 연구용 실행(`explicit`로 series를 더 보는 실행, `all` 실행, 다른 기간의 실행)이 막힌다.
   - 강제할 자리가 없다. signal-service는 어떤 backtest가 비교 대상인지 모른다. Engine이 강제하려면 "signal과 같게
     실행한다"는 새 실행 설정이 필요하고, 그것은 이 이슈의 범위 밖이다.
   - P는 이미 Evidence로 확인할 수 있어 새 열이 필요 없다. P2는 두 가지를 본다. 먼저
     `BACKTEST_RUN_LOCAL.resolved_indicators_json`에서 정책 항목을 뺀 나머지의 실행 timeframe 항목(D 포함)과, 같은
     선언에 signal 생성의 정책 요구를 더해 `auto`가 고를 집합을 비교해 본다. 정책 항목은 Engine이 해석된 series
     항목 뒤, 목록 끝에 덧붙이는 항목이며, 그 실행의 정책이 `1d`에 요구하는 것마다 하나다(`engine.py` 524–533행,
     2107–2120행). 어느 정책이 돌았는지는 `params_json`의
     `_money_management.policy_id`에 있고, 배포된 정책 가운데 `1d`를 요구하는 것은 turtle(`TURTLE_N`) 하나다(0.2절).
     이 항목을 빼지 않으면 1d 실행에서는 `TURTLE_N@1d`가 실행 timeframe 항목에 섞여, 고른 series가 같아도 다르다고
     읽힌다. 남은 항목은 backtest의 `indicator_mode`가 실제로 고른 목록이므로, `explicit`나 `all`이 더한 series도
     드러난다.
     이 비교는 필요한 검사일 뿐이다. 두 집합이 다르면 P2가 깨졌지만, 같다고 해서 P2가 성립하지는 않는다. backtest의
     자금관리 정책과 signal 생성의 정책이 실행 timeframe에 가져오는 series가 다를 수 있어서, `explicit`가 더한
     series가 signal 생성의 정책이 가져오는 series와 겹칠 수 있기 때문이다. 예를 들어 turtle로 돈 1d 실행에서 turtle은
     `1d`의 `TURTLE_N`만 요구하고 `"strategy"`에는 아무것도 요구하지 않는다(`turtle.py` 58–66행). 그 실행의
     `explicit` 목록이 선언에 없는 `ATR(period=14)`를 더하면 Engine은 받고(`engine.py` 467–485행), `TURTLE_N` 항목을
     뺀 나머지는 signal 생성이 manual 정책에서 받는 `ATR(period=14)`(`manual.py` 51–59행)를 선언에 더한 집합과
     같아진다. 그래도 그 ATR은 전략 선언도 turtle의 `"strategy"` 요구도 아니므로 P2는 깨진다. 그래서 P2가
     성립한다고 말하려면 비교가 같은 것에 더해 P2의 첫 문장을 Evidence에서 따로 확인한다.
     `BACKTEST_RUN_LOCAL.indicator_mode`(`engine.py` 2475행)가 `auto`이거나, `explicit`이고 남은 실행 timeframe 항목이
     전략 선언의 실행 timeframe series와, `params_json`의 `_money_management`(`policy_id`와 `resolved_config`)가
     가리키는 backtest의 정책이 `"strategy"`에 요구하는 series뿐이어야 한다. 전략 선언은 Evidence에 없으므로 비교에서처럼
     전략 클래스에서 읽는다. `indicator_mode`가 `all`이면 P2는 깨진다.
     P1–P3이 정하는 실행 흐름의 R은 `warmup_candles`(`engine.py` 543행)와, 같은 선언과 signal 생성의 정책으로 계산한
     R을 비교해 본다. P4는 `period_start`(`engine.py` 540행)와 세션이 판단한 봉의 여는 시각을 비교해 본다. 실행
     timeframe에서 창을 가진 series의 시드 길이는 `warmup_candles − (D − 1)`이다. signal의 R은 기록되지 않지만 전략
     선언과 signal 생성의 정책(전략의 자금관리 지원 여부로 정해진다)의 요구만으로 정해진다.

   시험은 P가 성립하는 경우 둘(정책이 없는 구성과 manual 정책이 붙는 구성, 각각 signal 시험과 Engine 시험의 같은
   기준값)과 P2, P3, P4가 하나씩 깨진 경우를 고정한다(7절). P2가 깨진 경우는 셋이다. 정책이 없는 구성에서
   `explicit`가 `EMA(period=21)`를 더한 실행(R 6이 21이 된다), manual 구성에서 정책 요구가 signal 생성과 같은 채로
   `explicit`가 `ATR(period=14)`를 남기고 `EMA(period=21)`를 더한 실행(R 14가 21이 된다), 같은 manual 구성에서
   `EMA(period=21)` 대신 `EMA(period=9)`를 더한 실행(R 14 그대로)이다. 둘째는 P3이 성립해도 R을 키운 P2의 위반이 창을
   바꿈을, 셋째는 R을 바꾸지 않는 P2의 위반이 창 key의 tuple에 닿지 않음을 보인다. P3이 깨진 경우는 manual 구성의
   기준값과 비교한다.
   P1과 P5가 깨진 경우는 다른 전략이나 다른 캔들을 넣는 일이라 따로 시험하지 않는다. P5의 "다음 다시 데우기
   이전"은 다시 데운 뒤의 창이 그 판단 봉에서 시작한 기준과 같다는 시험이 덮는다.
4. **실패한 poll과 rewarm의 복구(창을 가진 세션만).** 표시 하나를 둔다.
   `self._window_recovery: SignalGenerationConfig | None`은 "이 세션의 창이 어긋났을 수 있으니 이 설정으로 다시
   데워야 한다"는 뜻이다.
   - **두는 곳 둘.** `_process`는 창을 가진 세션(`self._history_windows.has_windows`)에서 캔들을 붙이기 전에
     지금의 설정을 둔다. `rewarm`은 세션이 창을 가졌거나 표시가 이미 있으면, 상태를 비운 뒤 `start`를 부르기 전에
     그 설정을 둔다.
   - **지우는 곳 하나.** `_process`가 `_last_close`를 옮긴 직후다. `start`는 표시를 건드리지 않는다.
   - **poll.** 맨 먼저, 설정 확인(`_require_config`)보다도 먼저 이 표시를 보고, 있으면 새 봉이 없어도
     `SignalStateRecoveryRequired("a series history window session must be rewarmed before it can poll again")`를
     낸다. 그래서 `_config`가 비어 있어도 "not started" `RuntimeError`가 아니라 복구 예외가 나간다.
   - **rewarm.** 표시가 있으면 그 설정을, 없으면 지금처럼 `_require_config()`를 쓴다. 그래서 `_config`가 비어 있는
     세션도 다시 데울 수 있다.
   - **결과: `rewarm` 안의 `start`가 실패한 자리에 따라 셋으로 갈린다.** 어느 경우든 `rewarm`은 그 예외를 내고
     runner는 지금처럼 `signal_rewarm_failed`로 기록한다(`runner.py` 146–160행). runner는 고치지 않는다.
     - `_config`를 두기 전(설정 확인, 이력 읽기의 일시 오류, 실행 흐름 이력 부족, 다른 timeframe의 depth 거부) 또는
       `_config`를 둔 뒤 `_last_close`를 옮기기 전(시드, 다른 timeframe 이력 읽기와 부족, 유한성 검사, 데워지지 않음,
       창 검사, `analyze`의 예외): 창을 가진 세션은 표시가 남는다. 다음 poll이 복구 예외를 내고 runner가 다시
       `rewarm`을 부른다(`runner.py` 143–147행). 이렇게 다시 부를 때마다 runner의 `gap_rewarmups` 계수가 하나씩
       늘고, 실패는 지금처럼 `poll_errors`와 실패 연속 수에 잡힌다. 다시 데우기가 계속 실패하면 매 poll마다 다시
       시도하며 오류를 기록한다. 지금 창이 없는 세션이 멈춘 뒤 매 poll마다 "not started" 오류를 기록하는 것과
       같은 빈도다.
     - `_last_close`를 옮긴 뒤(결과 검사 `validate_strategy_result`, `_materialize_decision`, 시각 검사,
       `_persisted_signal`, 저장, 발행, `service.py` 479–499행): `_process`가 표시를 이미 지웠고 세션은 `_config`와
       `_last_close`를 가진다. 다음 poll은 표시 검사를 지나 그 cursor에서 poll의 기존 검사를 그대로 거친다. 새 봉이
       없으면 판단 없이 돌아오고, 새 봉이 하나면 그 봉을 처리하며, 공백 보고가 있거나 새 봉이 둘 이상이면 기존
       `SignalStateRecoveryRequired`를 내어 runner가 `rewarm`을 다시 부른다. 표시 때문에 다시 데우는 일만 없다.
       실패한 판단 봉의 신호는 지금처럼 다시 만들어지지 않는다. 창은 그 판단 봉까지 쌓였으므로 어긋나지 않는다.
   - **poll의 `_last_close` 뒤 실패도 같다.** 같은 자리의 실패는 표시를 지운 뒤에 나가므로 runner가
     `signal_poll_failed`로 기록하고, 다음 poll은 위와 같이 그 cursor에서 기존 검사를 거친다(새 봉 하나면 처리, 공백
     보고나 새 봉 둘 이상이면 기존 복구 예외). 상태를 다시 바꾸지 않으므로 표시가 필요 없다.
   - **같은 봉이 창에 두 번 들어가지 않는다.** 창은 `start`가 새로 만든다.
   - **창이 없는 세션은 지금과 같다.** 표시를 두지 않으므로 실패한 poll 뒤의 재처리(0.1절 5, 기존
     `retry_after_nan` 경우)와 `_last_close` 이전에 실패한 `rewarm` 뒤의 멈춤(0.1절 7: `_config` 이전이면 "not
     started", 그 뒤면 "has no processed candle")이 그대로다. `_last_close` 뒤에 실패한 `rewarm`은 창을 가진 세션과
     마찬가지로 다음 poll이 그 cursor에서 기존 검사를 거치며, 공백 보고나 새 봉 둘 이상이면 다시 `rewarm`을 부른다.
5. runner의 `run`이 처음 부르는 `start`가 실패하면 지금처럼 그 예외가 `run` 밖으로 나간다(`runner.py` 115–116행은
   `try`/`finally`만 두고 예외를 받지 않는다). 그 `start` 안의 `_process`가 표시를 두었더라도 `run`이 끝나므로 이
   경우는 바뀌지 않는다.

```python
# signal_service/application/service.py  (변경)
# __init__: self._history_windows = SeriesHistoryWindows({})
#           self._window_recovery: SignalGenerationConfig | None = None

# start: 첫 줄의 "already started" 검사는 그대로. _window_recovery는 읽지도 지우지도 않는다
specs = resolve_series_specs("auto", ...)                       # 기존. paired와 짧은 timeframe의 depth는 여기서 거부
for spec in specs:                                              # 신규
    if spec.history_depth > 1 and spec.timeframe != config.timeframe:
        raise ValueError(
            f"signal generation passes a history window only for series on {config.timeframe}: "
            f"{series_key(spec.spec, spec.timeframe)} declares history_depth {spec.history_depth}"
        )
required_warmups[primary] = max(..., spec.required_bars)        # 변경: 주 종목 흐름 줄만. 참조 흐름은 그대로
...
self._history_windows = SeriesHistoryWindows({series_key(s.spec, s.timeframe): s.history_depth for s in specs})
for spec in specs:
    if spec.needs_reference_series:  <지금 그대로, warmed_up 읽기 포함>
    elif spec.timeframe == config.timeframe:
        buffered = seed_and_buffer(state, self._confirmed, spec.preload_updates(config.timeframe), self._check(spec))
        self._history_windows.extend(key, [(c.close_time, v) for c, v in buffered])
    else:                                                       # D는 언제나 1
        <길이 검사는 지금 그대로>
        source, value = seed_and_buffer(state, series_history, 1, self._check(spec))[-1]
        <현재 값과 _series_last_close는 지금 그대로>

# _check(spec): D가 1이면 lambda v: self._assert_finite_indicator(v, spec.identifier)   (지금의 검사)
#               D가 2 이상이면 lambda v: check_series_value(v, spec.identifier, spec.undefined_outputs)

# poll: 맨 앞, _require_config()보다 먼저
if self._window_recovery is not None:                           # 신규
    raise SignalStateRecoveryRequired(
        "a series history window session must be rewarmed before it can poll again"
    )
config = self._require_config()                                 # 기존

# rewarm
recovery = self._window_recovery                                # 신규
config = recovery if recovery is not None else self._require_config()   # 변경: _config가 비어 있어도 된다
retry = recovery is not None or self._history_windows.has_windows       # 신규
<지금의 초기화: _config, _strategy, ..., _reported_missing_until>      # 기존
self._history_windows = SeriesHistoryWindows({})                # 신규
self._window_recovery = config if retry else None               # 신규: start가 실패하면 남는다
return self.start(config, decision_time, current_position=current_position)   # 기존

# _process
assert_finalized(candle, boundary)                              # 기존
if self._history_windows.has_windows:
    self._window_recovery = self._require_config()              # 신규
self._confirmed.append(candle)                                  # 기존
...                                                             # 다른 흐름 전진과 paired는 지금 그대로
     value = state.update(candle); self._check(spec)(value)     # 검사의 선택만 D에 따른다
     indicator_values[key] = value; self._series_values[key] = value
     self._history_windows.append(key, candle.close_time, value)                   # 신규, 창이 없으면 아무 일도 없다
signal = strategy.analyze({..., "indicators": self._history_windows.strategy_indicators(indicator_values)}, ...)
self._last_close = candle.close_time                            # 기존
self._window_recovery = None                                    # 신규: 표시를 지우는 유일한 곳
...  self._materialize_decision(signal, candle, indicator_values)   # 정책은 지금처럼 판단 봉 값을 읽는다

# _advance_non_execution_series: 바꾸지 않는다(다른 timeframe의 창은 없다)
```

```python
# backtest_service/engine/engine.py  (변경)
def preload(self):
    ...                                                         # 지금의 초기화
    self._history_windows = SeriesHistoryWindows(
        {series_key(r.spec, r.timeframe): r.history_depth for r in self._indicator_specs})
    for resolved in self._indicator_specs:
        if resolved.needs_reference_series:
            <지금 그대로, warmed_up 읽기 포함>
            continue
        preload = self._series_preloads[(self._config().symbol, resolved.timeframe)]
        buffered = seed_and_buffer(
            cast(SeriesState, state), preload, resolved.preload_updates(execution_timeframe),
            lambda value: self._assert_finite_indicator(value, resolved.identifier, resolved.undefined_outputs),
        )
        if resolved.timeframe != execution_timeframe:
            source, value = buffered[-1]
            self._indicator_values[key] = value                 # 지금처럼 현재 값
            self._indicator_source_candles[key] = source
        if key in self._history_windows:
            self._history_windows.extend(key, [(source.close_time, value) for source, value in buffered])
            for source, value in buffered:
                self._record_indicator_snapshot(key, value, source, is_warmup=True)

def _update_indicators(self, candle):
    produced: dict[str, list[tuple[object, Candle]]] = {}
    ...  # 한 종목 흐름에서 값을 넣는 자리
         self._indicator_values[key] = value; self._indicator_source_candles[key] = source_candle   # 기존
         if key in self._history_windows:
             self._history_windows.append(key, source_candle.close_time, value)
             produced.setdefault(key, []).append((value, source_candle))
    ...  # paired 갱신은 지금 그대로
    for key, items in produced.items():                         # 만든 순서대로
        for value, source in items[:-1]:
            self._record_indicator_snapshot(key, value, source, is_warmup=True)
    ...  # 판단 봉 행과 _indicator_values의 재구성은 지금 그대로(_record_indicator_snapshot(..., is_warmup=False))

def step_close(self, candle):
    ...  "indicators": self._history_windows.strategy_indicators(self._indicator_values),

@staticmethod
def _assert_finite_indicator(value, identifier, undefined_outputs=()):
    check_series_value(value, identifier, undefined_outputs)    # 변경: 같은 규칙과 문구를 core-lib로 옮김
```

`self._history_windows`는 `__init__`에서 `SeriesHistoryWindows({})`로 둔다. 이 이름은 기존 `self._series_histories`
(흐름별 캔들 목록)와 겹치지 않게 골랐다.

### 2.8 정의되지 않은 출력과 값의 받아들임

**결정.** 창의 원소와 Evidence의 해독에 하나의 규칙을 쓴다.

- **받아들임.** `core_lib.series.check_series_value(value, identifier, undefined_outputs=())`가 지금 Engine의
  `_assert_finite_indicator` 규칙과 문구를 그대로 옮긴다. bool이거나 수가 아니면 "emitted a non-numeric value",
  유한하지 않으면 그 출력 이름이 `undefined_outputs`에 있을 때만 통과하고 아니면 "emitted a non-finite value"다.
  Engine의 `_assert_finite_indicator`는 이 함수를 부르기만 한다.
- **쓰는 자리.** Engine은 지금처럼 모든 key에 이 규칙을 쓴다. signal-service는 D가 2 이상인 key(preload의 창 원소와
  판단 봉 값 모두)에 이 규칙을 쓰고, D가 1인 key는 지금의 검사(모든 비유한 값 거부)를 그대로 쓴다.
- **해독.** 2.6절의 "행 값을 읽는 규칙"이다. `null` 출력은 NaN으로 읽고, 비교는 출력마다 둘 다 유한하고 같거나
  둘 다 유한하지 않으면 같다.

**이유.** 밴드 폭이 0인 구간을 지난 Bollinger 창은 이전 원소의 `percent_b`가 NaN이다. depth 1의 signal 경로는
그 봉을 시드로만 지나가 값을 검사하지 않지만, 창은 그 값을 원소로 넘기므로 검사를 거친다. signal-service가 지금의
검사를 창에 쓰면 판단 봉 값이 유한해도 Engine이 받아들인 창을 거부한다. 창을 선언한 series에만 Engine의 규칙을
쓰면 그 차이가 창에 생기지 않고, D가 1인 series의 동작(0.1절 4)은 그대로다. 그 대신 D 2 이상인 series는 signal
생성에서도 판단 봉 값의 정의되지 않은 출력을 받아들인다. backtest가 이미 받아들이는 값이므로 두 경로가 같아지는
쪽이다.

### 2.9 작성 도구: author_check, scaffold, 공통 검사

**결정.**

1. **author_check 단계 2.** 선언마다 해석 검사(지금의 루프)를 먼저 하고, 그 선언에 `series-unregistered`가 없으면
   `history_window_refusal(descriptor)`를 본다. D가 2 이상이고 선언의 timeframe이 `strategy`(적지 않은 것 포함)가
   아니면 새 규칙 `series-history-unsupported`의 finding을 낸다. 문구는 "history_depth {D} on timeframe {tf} is
   backtest-only: author_check's synthetic dry run and signal generation pass a history window only on the
   strategy's own timeframe"이다. depth의 형식과 범위, 짧은 timeframe, paired, 미등록은 해석이 예외를 내므로 지금처럼
   `series-unregistered`다. 선언 하나는 finding을 많아야 하나 받는다.
2. **단계 6(합성 dry run)은 바꾸지 않는다.** 단계 2를 통과한 depth 선언은 실행 timeframe의 한 종목 series뿐이고,
   그 필요 봉 수는 많아야 200 + 99 = 299로 경로의 warm-up 320봉 안에 든다. 이것을 실제 dry run 시험 하나로
   확인한다.
3. **scaffold.** `ScaffoldSpec.from_json`이 series 항목의 `history_depth`를 받는다(오류 문구는
   "series must be a list of {name, params[, timeframe][, history_depth]} objects"이며 기존 시험의 접두와 맞는다).
   `validate_against_the_platform`은 해석 검사 뒤 같은 `history_window_refusal`을 보고, 걸리면 파일을 쓰기 전에
   `ValueError`를 낸다. 생성 코드는 key마다 합친 D(같은 production key를 가진 선언의 가장 큰 D, 2.1절의 합치기)를
   쓴다. `timeframe`이 없거나 `"strategy"`인 선언은 실행 timeframe의 같은 key로 센다(scaffold의 `_read_timeframe`과
   `_timeframe_literal`이 이미 `"strategy"`를 적지 않은 것과 같게 다룬다, `scaffold.py` 478–483행과 621–625행).
   `render_strategy_module`은 합친 D가 2 이상인 key를 `self.series_history(...)`로 읽는 줄을 하나 만든다.
   `render_test_module`은 그런 key가 있을 때 `_market_data`의 `candles`를 가장 큰 D 길이로 판단 봉에서 끝나게
   만들고, 그 key의 자리값을 합친 D 길이의 tuple로 만든다. 자리값 원소는 지금처럼 `1.0`이다. scaffold는 series의
   출력 모양을 모르며, 생성된 docstring이 이미 실제 값으로 채우라고 적는다. 합친 D가 1인 key(`history_depth: 1`만
   적은 key 포함)는 지금처럼 `self.series(...)`로 읽고 자리값 하나를 받는다. depth가 없는 입력의 생성 결과는 지금과
   같다.
4. **공통 검사.** `test_strategy_contract_suite.py`의 세 자리를 고친다. 흐름은 6.14절이다.
   - **key의 timeframe 정규화.** 새 보조 함수 `_declared_timeframe(item, timeframe)`은 선언의 `timeframe`이 없거나
     `"strategy"`이면 실행 timeframe을, 그 밖의 문자열이면 그 값을 돌려준다. `_declared_specs`는 지금의
     `own = declared_timeframe if isinstance(declared_timeframe, str) else timeframe` 대신 이 함수의 값을
     `series_key_of`에 넘긴다. 그래서 `"strategy"`를 명시한 선언이 `series_key_of`에 `"strategy"`를 넘겨
     `ValueError`가 나는 일(0.2절)이 없어지고, 그 선언은 `timeframe`을 적지 않은 선언과 같은 production key가
     된다. 실행 timeframe 문자열을 그대로 적은 선언도 같은 key가 되지만, 그런 선언은 해석이 거부하므로
     (`resolve_series_timeframe`) 등록된 전략에는 없다. 배포된 전략은 `timeframe`을 적지 않으므로 그 결과는
     바뀌지 않는다.
   - **정책 자리값은 전략이 선언하지 않은 key에만 더한다.** 새 보조 함수 둘을 둔다.
     `_with_policy_placeholders(series, extra)`는 `series`의 값을 그대로 두고, `extra`(`_policy_keys`가 만든 정책 key와
     자리값)의 key 가운데 `series`에 없는 key만 더한 새 dict를 돌려준다(합치기 한 단계만 한다).
     `_strategy_series(cls, inputs, timeframe, extra)`는 `_with_policy_placeholders(inputs.indicators(cls, timeframe), extra)`로
     dict를 만들고, 그 dict에 아래의 값 모양 확인 `_assert_series_shapes`를 부른 뒤 돌려준다. `_market`은 지금의
     `{**inputs.indicators(cls, timeframe), **(extra_series or {})}` 대신
     `_strategy_series(cls, inputs, timeframe, extra_series or {})`를 쓰고, `check_declared_versus_accessed`는
     `AccessTracer(_strategy_series(cls, inputs, timeframe, extra))`를 만든다. 그래서 공통 검사가 `analyze`에 넘기는
     모든 series mapping이 이 함수를 지난다.
     **규칙(전략의 값이 이긴다).** 실행은 전략과 정책이 같은 timeframe으로 선언한 series를 spec 하나로 합치고 가장 큰
     D를 쓴다(2.1절). 정책의 선언은 언제나 D 1이므로(0.2절) 그 key의 유효 깊이는 전략 선언들의 가장 큰 D이고, 전략은
     그 key를 그 모양으로 받으며, 정책은 판단 봉 값을 `_indicator_values`에서 따로 읽는다(2.2절, 5.3절,
     `test_a_policy_reads_the_deciding_value_of_a_series_the_strategy_reads_as_a_window`). 그러므로 겹친 key에서
     전략이 받는 값의 시험 대역은 경우의 값이다. 지금처럼 정책의 스칼라 2.0으로 덮으면 유효 깊이 2 이상인 key에 실행이
     결코 넘기지 않는 스칼라가 가고, 행의 모양 확인은 통과한 채 `analyze`가 다른 모양을 받는다. 유효 깊이 1인 겹친
     key도 경우의 값을 받게 되는데, 실행도 그 key에 같은 series의 값을 넘기지 상수를 넘기지 않으므로 이것이 실행과
     같다. 겹치지 않는 정책 key에는 지금처럼 2.0을 더하므로 선언하지 않은 정책 key를 읽거나 세는 결함
     (`_HiddenReadFault`, `_EnumeratingReadFault`)은 지금처럼 잡힌다. 배포된 여덟은 지원하는 정책 mode의 key를
     선언하지 않으므로(0.2절) 그 입력과 결과가 바뀌지 않는다. 공통 검사는 겹침을 거부하지 않는다. 실행이 받는
     선언이기 때문이다.
   - **key별 유효 깊이와 값 모양.** 새 보조 함수 `_assert_series_shapes(cls, series, timeframe)`는 같은 정규화로
     선언마다 production key(`series_key_of(name, params, _declared_timeframe(item, 실행 timeframe))`)를 만들고 key마다
     유효 깊이를 구한다. 유효 깊이는 그 key를 낸 선언들의 `history_depth` 가운데 가장 큰 값이고, 적지 않은 선언은 1로
     센다. 주어진 mapping에 있는 선언 key마다, 유효 깊이가 2 이상이면 값이 그 길이의 tuple이어야 하고, 유효 깊이가
     1이면 값이 tuple이 아니어야 한다. 어긋나면 key, 유효 깊이, 받은 모양을 담은 `AssertionError`를 낸다. mapping에
     없는 선언 key는 보지 않고(빠진 key는 `check_declared_series_are_registered`의 기존 key 집합 단언이 지금의 문구로
     잡는다), 선언하지 않은 key(정책 자리값 등)도 보지 않는다. 부르는 곳은 둘이다. (1)
     `check_declared_series_are_registered`가 경우의 모든 step과 모든 timeframe의 `inputs.indicators(cls, timeframe)`에
     부른다(행의 확인). (2) `_strategy_series`가 정책 자리값을 더한 dict에 부른다(`analyze`가 실제로 받는 입력의
     확인). 그래서 행은 맞지만 합치기가 그 key를 다른 모양으로 바꾸는 경우도 실패한다.
     유효 깊이 1에는 `history_depth`를 적지 않은 key와 `history_depth: 1`만 적은 key가 모두
     든다. 실행이 그런 key에 값 하나를 넘기기 때문이다(2.2절). 같은 series를 3과 5로 선언하면 key 하나에 유효 깊이
     5다. `"strategy"`를 적은 D 3 선언과 `timeframe`을 적지 않은 D 5 선언도 key 하나에 유효 깊이 5다. 선언마다
     길이를 요구하면 이 경우 3의 단언이 반드시 실패하므로 그렇게 하지 않는다. 유효 깊이는 시험 안에서 전략 선언만으로
     계산하고 core-lib의 합치기 코드를 부르지 않는다. 정책의 선언은 D 1이라 유효 깊이를 바꾸지 않으므로 전략 선언만으로
     충분하다. 이 검사가 두 모양 모두에서, 그리고 합친 뒤의 입력에서 실제로 실패할 수 있음은 시험 전용 클래스와
     경우로 확인한다. 배포된 여덟의 경우는 모든 key의 유효 깊이가 1이고 값 44개 가운데 tuple이 없으며 겹친 key가
     없으므로(0.2절) 결과가 바뀌지 않는다. 같은 series를 여러 timeframe으로 선언했을 때의 bare key 겹침(0.4절)은 고치지
     않는다.

**이유.** 합성 dry run의 피드는 경로의 timeframe, 1m, 1d만, 종목 하나만 준다(0.2절). 다른 timeframe series는
실행 timeframe과 다른 문자열이어야 하므로(`resolve_series_timeframe`) 경로의 봉으로는 읽을 수 없고, 1d가 아닌
timeframe(1시간 경로의 4시간 series 등)은 피드가 `LookupError`로 거부한다. 1d series는 경로가 하루 폭이 아니면 따로
만든 일봉 계열에서 읽으며, 그 계열은 `BASE`의 날보다 60일 이전에서 시작하므로 W + D − 1이 그보다 길면 모자란다.
paired series는 참조 종목이 없어 depth 1에서도 돌지 못한다. 합성 경로를 넓히는 대신 단계 2에서 거부하는 쪽을 고른
이유는 셋이다. 첫째,
signal 생성이 다른 timeframe의 창을 거부하므로 그런 선언을 가진 전략은 배포되어도 signal을 만들지 못한다. 둘째,
단계 2가 거부하는 집합이 signal `start`가 거부하는 집합을 덮으므로, 작성자는 단계 2에서 signal 생성의 거부를 미리
안다. 셋째, `synthetic_dry_run.py`의 경로와 해시가 바뀌지 않는다. Engine은 다른 timeframe의 창을 계속 받으며 Engine
시험이 그 동작을 증명한다. 그래서 다른 timeframe의 창은 지금 직접 실행하는 backtest에서만 쓸 수 있다. 이 사실은
능력 문장, 규범 문서, skill에 적는다.

`history_window_refusal`은 `trading_plugins/author_check.py`에 두고 scaffold가 가져온다. scaffold는 이미 같은 모듈의
`MONEY_MANAGEMENT_OWNED_PARAMETERS`를 가져온다.

### 2.10 능력 항목

**`series.history_depth`의 새 값과 문장.**

```python
Capability(
    id="series.history_depth",
    statement=(
        "A strategy receives one value per registered series, the value at the deciding bar, "
        "unless its declaration sets history_depth above 1; history_depth 1 is the same as "
        "leaving it out. A series whose declarations on one timeframe set a largest "
        "history_depth D of 2 or more arrives as a tuple of D values in time order: the last is the deciding bar's value and each earlier one "
        "is the value the series produced when that earlier bar of its own timeframe closed. "
        "D runs up to the value recorded here. The series then needs its registered warm-up "
        "plus D - 1 bars, which raises its stream's warm-up when that is the largest "
        "requirement there, so the tuple is full from the first evaluated bar. A longer "
        "warm-up seeds every other single-symbol series on that stream, indicator or "
        "pattern and including one a policy reads, from more bars, so the declaring "
        "strategy's other values can differ from a run without the depth. A paired series "
        "is still seeded from its last matched bar pairs, as many as its registered warm-up, "
        "and is unaffected, as is every series of a strategy that declares no depth. "
        "A depth above 1 is refused "
        "for a paired series, on a timeframe shorter than the run's, in an explicit series "
        "selection, and when the run's indicator mode would not compute that series. Signal "
        "generation passes a tuple only for a series on the run's own timeframe and refuses a "
        "depth above 1 on any other timeframe; author_check refuses that declaration as well, "
        "so a window on another timeframe is for direct backtests only. "
        "<P-EN, 2.7절 3의 문장을 글자 그대로> "
        "The tuple holds only that series' last D values; the strategy still keeps no state, "
        "and every confirmed candle remains in its candles input. The shape of each element "
        "is what series.value_shapes states."
    ),
    value=MAX_SERIES_HISTORY_DEPTH,            # 100. 정수이며 재고가 아니다
    proof=CapabilityProof.BEHAVIOR,
    verified_by=(
        f"{_ENGINE_TESTS}::test_a_strategy_receives_one_value_per_resolved_series_at_each_bar",
        f"{_ENGINE_TESTS}::test_a_declared_history_depth_passes_earlier_values_aligned_with_candles",
        f"{_ENGINE_TESTS}::test_a_longer_timeframe_history_holds_only_closed_bars",
        f"{_ENGINE_TESTS}::test_an_earlier_value_is_the_value_its_bar_produced",
        f"{_ENGINE_TESTS}::test_the_document_07_retest_rule_is_expressible_within_a_history_depth",
        f"{_ENGINE_TESTS}::test_a_window_differs_from_signal_generation_when_a_parity_condition_breaks",
        f"{_ENGINE_TESTS}::test_a_declared_depth_reseeds_the_other_series_of_its_stream",
        f"{_CORE_TESTS}::test_history_depth_is_bounded_and_refused_on_a_shorter_timeframe",
        f"{_SIGNAL_TESTS}::test_signal_generation_passes_the_backtest_history_window_on_the_run_timeframe",
        f"{_SIGNAL_TESTS}::test_signal_generation_refuses_a_history_depth_on_another_timeframe",
    ),
)
```

`<P-EN, ...>` 자리에는 2.7절 3의 P-EN을 글자 그대로 넣는다(문자열을 나누는 자리만 다르다). 일치 조건을 능력 문장
안에서 따로 줄여 쓰지 않는다. 이 문장의 "longer warm-up" 부분은 2.6절의 마지막 문단과 같은 사실이다. 같은 흐름의
한 종목 series는 그 흐름의 R봉에서 자기 k(1절)를 뺀 봉으로 시드되므로, k가 그대로인 다른 series는 R이 커진 만큼
더 긴 구간으로 시드된다. paired series는 R과 무관하게 맞물린 쌍의 마지막 W개로 시드된다. depth를 선언한 series
자신은 k가 D에 따라 커지므로(1절) 시드 길이가 늘지 않을 수 있어 "other"라고 쓴다.

`capabilities.py`는 `core_lib.series`에서 `MAX_SERIES_HISTORY_DEPTH`를 가져온다. 이 모듈은 이미 `core_lib.candles`와
`core_lib.identifiers`를 가져오므로 같은 방식이다. `_CORE_TESTS`는 `services/core-lib/tests/test_core_lib_capabilities.py`를
가리키며, 상한과 짧은 timeframe 거부 시험은 그 파일에 둔다.

**기존 시험의 한 줄.** `test_a_strategy_receives_one_value_per_resolved_series_at_each_bar`(`test_engine_and_harness.py`
3487–3521행)의 `assert capability("series.history_depth").value == 1`(3498행)은 능력 값이 바뀌므로 그대로 둘 수 없다.
이 줄을 "이 fixture의 선언에 `history_depth`가 없다"는 단언으로 바꾸고, docstring 첫 문장을 "선언하지 않은 series는
판단 봉의 값 하나만 받는다"는 뜻으로 고친다. 나머지 단언(판단 봉마다 key 집합이 해석된 series와 같고, 값이
snapshot과 같고, list나 tuple이 아니라는 단언)은 고치지 않고 통과해야 하며, 그것이 선언하지 않은 값 모양이
그대로라는 증명이다.

**`series.warmup_is_the_longest_requirement`.** 값과 시험은 그대로이고 문장의 두 곳을 바꾼다.
"the registered warm-up of each series resolved on that timeframe"을 "the registered warm-up of each series resolved on
that timeframe plus its declared history depth minus one"으로, "is seeded from those bars"를 "is computed from those
bars"로 바꾼다. 창을 가진 series는 그 봉들의 처음 부분으로 시드하고 나머지를 `update`하기 때문이다.

### 2.11 규범 문서와 skill의 문장

배포된 전략의 기록표 행과 docstring은 고치지 않는다. turtle 자금관리의 일간 N은 규범 문서(4.1절 문단), author-strategy
skill(3절 표 뒤 문단), verify-strategy skill(3절 끝)에 한 문장씩만 적고, 세 문장은 2.6절의 문단과 같은 뜻이다(11.2.3절).
규범 문서와 두 skill은 구현 단계에서 이 절의 문장대로 고친다.

**`docs/strategy-authoring-contract.md` 4.1절의 표, `indicators` 행.**

- 지금: "| `indicators` | `Mapping[str, SeriesValue]` | 선언한 series의 이번 봉 값. key 규칙은 §4.4에 있다 |"
- 바꾼 뒤: "| `indicators` | `Mapping[str, SeriesValue \| tuple[SeriesValue, ...]]` | 선언한 series의 이번 봉 값.
  `history_depth`를 2 이상으로 선언한 series는 이번 봉 값으로 끝나는 tuple이다. key 규칙은 §4.4에 있다 |"

**4.1절, "`SeriesValue`는 `float` 또는 `dict[str, float]`이다(§1.1)." 뒤에 더하는 문단.**

> **이전 봉의 series 값이 필요하면 선언에 `history_depth`를 적는다.** `{"name": "Bollinger Bands", "params":
> {"period": 20, "multiplier": 2.0}, "history_depth": 4}`처럼 2 이상을 적으면 그 key의 값은 길이 4의 `tuple`이다.
> 원소는 시간 순서이고 마지막 원소가 판단 봉의 값이며, 나머지는 그 series의 timeframe에서 판단 봉 이전에 마감된
> 봉의 값을 그 봉이 마감될 때 계산된 그대로 담는다. 적지 않거나 1로 적으면 지금처럼 값 하나가 온다. 같은 series를
> 같은 timeframe으로 여러 번 선언하면(자금관리 정책의 선언 포함) 가장 큰 `history_depth`를 따른다. 상한은
> `series.history_depth`의 값(100)이다. 그 series는 registry warm-up에 `history_depth − 1`봉을 더한 만큼이 필요하고,
> 실행은 그 흐름의 warm-up을 그만큼 확보해 첫 판단 봉부터 tuple을 채우므로 짧은 tuple이나 빈 자리는 오지 않는다.
> 판단 봉 값은 `StrategyBase.series()`로, tuple 전체는 `StrategyBase.series_history()`로 읽는다. 원소에는 registry가
> 정의하지 않는 출력의 NaN(밴드 폭이 0인 봉의 Bollinger `percent_b`)이 있을 수 있다. paired series에는 2 이상을
> 적을 수 없고, 실행 설정(`explicit_indicators`)은 `history_depth`를 적을 수 없다. tuple은 그 series의 마지막
> `history_depth`개 값만 담는다. 전략은 여전히 상태를 갖지 않으며, 확정 캔들은 `candles`로 모두 온다.
>
> **늘어난 warm-up은 같은 흐름의 다른 한 종목 series에도 미친다.** `history_depth`가 그 흐름의 warm-up을 늘리면
> 같은 흐름의 다른 한 종목 series(지표와 패턴, 자금관리 정책이 읽는 ATR 포함)도 더 긴 구간으로 시드된다. EMA와
> ATR처럼 앞선 값을 이어 가는 series는 시드 길이에 따라 같은 봉의 값이 다르므로, 그 전략의 판단 봉 값과 진입
> 계획이 `history_depth`를 적지 않았을 때와 다를 수 있다. paired series는 흐름의 warm-up과 무관하게 맞물린 쌍의
> 마지막 registry warm-up 개수로 시드되므로 바뀌지 않는다. `history_depth`를 적지 않은 전략에는 영향이 없다.
>
> **turtle 자금관리의 일간 N은** 실행이 시작되기 전에 backtest가 읽어 둔 일봉 목록의 처음부터 계산되고
> `history_depth` 선언이 그 목록에 실행 시작 전의 일봉이 몇 개 들어가는지를 바꿀 수 있으므로, 선언이 다른 실행
> 사이에서 N과 그것을 따르는 손절 거리와 수량이 같다고 가정하지 말아야 하며, N의 식과 판단 봉 마감 시각까지
> 마감된 일봉의 N만 쓰는 규칙은 그대로다.
>
> **signal 생성과 같은 값이 되는 조건.** signal 생성은 실행 timeframe의 series에 backtest와 같은 방식으로 tuple을
> 만든다. 두 경로의 tuple이 같다고 말할 수 있는 조건은 다음 정의다.
>
> <2.7절 3의 정의 P 인용 블록을 글자 그대로>
>
> Evidence에서는 P2를 `resolved_indicators_json`의 실행 timeframe 항목으로 확인하되, Engine이 그 목록 끝에
> 덧붙이는 자금관리 정책의 `1d` 요구 항목(그 정책이 `1d`에 요구하는 것마다 하나, 지금은 turtle의 `TURTLE_N` 하나)은
> 뺀다. 1d 실행에서는 그 항목의 timeframe도 실행 timeframe이기 때문이다. 이 비교는 필요한 검사다. 남은 항목이
> signal 생성이 고를 series와 다르면 P2가 깨졌지만, 같다고 해서 P2가 성립하지는 않는다. backtest의 자금관리 정책과
> signal 생성의 정책이 실행 timeframe에 가져오는 series가 다를 수 있어서, `explicit`가 더한 series가 signal 생성의
> 정책이 가져오는 series와 겹칠 수 있기 때문이다(turtle로 돈 1d 실행에 `explicit`로 `ATR(period=14)`를 더한 실행이
> 그렇다). P2가 성립하는 것은 이 비교가 같고, 그 실행의 `indicator_mode`가 `auto`이거나, `explicit`이고 남은 항목이
> 전략 선언의 실행 timeframe series와 `params_json`의 `_money_management`가 가리키는 자금관리 정책이 `"strategy"`에
> 요구하는 series뿐일 때다. P1–P3이 정하는 warm-up 봉 수는 `warmup_candles`로, P4는 `period_start`로 확인한다.

**4.1절 608–612행 문단.**

- 지금: "**series마다 warm-up을 골라 적는 것은 아직 안 된다.** 선언은 `name`과 `params` 둘만 받고 그 밖의 key가
  있으면 거부한다. 그러므로 …"
- 바꾼 뒤: "**series마다 warm-up을 골라 적는 것은 아직 안 된다.** 선언은 `name`, `params`와 선택 항목 `timeframe`
  (§4.4.1), `history_depth`(위)만 받고 그 밖의 key가 있으면 거부한다. `history_depth`는 이전 봉 값을 몇 개 받을지를
  정할 뿐 warm-up 설정이 아니다. warm-up이 `history_depth − 1`봉 늘어나는 것은 그 값을 채우기 위한 결과다.
  그러므로 …"(뒷부분은 그대로)

**4.4.1절 끝에 더하는 문단.**

> **다른 timeframe의 series에도 `history_depth`를 적을 수 있으나 backtest에서만 쓸 수 있다.** 그때 이전 봉은 그
> series 자신의 timeframe에서 이전에 마감된 봉이다. 1시간봉 판단에서 4시간봉 EMA를 `history_depth` 3으로 받으면
> 판단 시각까지 마감된 마지막 4시간봉과 그 이전 4시간봉 둘의 값이 오고, 4시간봉이 새로 마감되지 않은 1시간봉에서는
> 직전 판단과 같은 tuple이 온다. 실행 timeframe보다 짧은 timeframe에는 2 이상을 적을 수 없다. 그런 선언은 series
> 해석 단계에서 실패하므로 author_check 단계 2는 이를 `series-unregistered`로 보고한다. signal 생성은 실행
> timeframe이 아닌 series의 2 이상을 거부한다. author_check 단계 2의 `series-history-unsupported`는 해석에 성공한
> 선언에만 쓰며, 1시간봉 실행에서 4시간봉 series에 2 이상을 적은 경우처럼 실행 timeframe보다 짧지 않은 다른
> timeframe의 창이 여기에 걸린다. `indicator_mode`가 `all`이면 다른 timeframe의 지표는 계산되지 않으므로 그 실행도
> 거부된다.

**4.5절의 식.**

- 지금: "각 지표 요구에 대해  그 요구의 timeframe × 그 요구의 기간"
- 바꾼 뒤: "각 지표 요구에 대해  그 요구의 timeframe × (그 요구의 기간 + history_depth − 1)"

**6.6절 표의 "능력 부재로 강제됨" 행의 뜻 칸.**

- 지금: "능력 목록의 항목 때문에 원문대로 표현할 수 없어 다른 규칙을 씀(등록된 series의 교차를 판단 봉의 상태로
  읽는 것, `series.history_depth`)"
- 바꾼 뒤: "능력 목록의 항목 때문에 원문대로 표현할 수 없어 다른 규칙을 씀(`history_depth`의 상한보다 이전의 일을
  읽어야 하는 것, `series.history_depth`)"

**6.6절 표 바로 뒤에 더하는 문장.**

> 등록된 series의 교차와 리테스트는 `history_depth`로 이전 봉 값을 받아 판단할 수 있으므로 그 자체로는 능력
> 부재가 아니다. 원문이 그 일이 몇 봉 안에 일어나야 하는지 정하지 않았다면 고른 `history_depth`는 빈 값을 정함이다.

**`.claude/skills/author-strategy/SKILL.md` 2절(66–73행).**

- 지금: "… how many positions a run holds (`run.concurrent_directional_positions`), and how much series history a
  strategy sees (`series.history_depth`)."
- 바꾼 뒤: "… how many positions a run holds (`run.concurrent_directional_positions`), and how much series history a
  strategy can declare (`series.history_depth`: a series entry may set `history_depth` from 2 up to the recorded
  value and then arrives as a tuple ending at the deciding bar; 1 or nothing gives one value, and several entries for
  the same series on one timeframe use the largest)."

**같은 skill 3절 표 뒤에 더하는 문단.**

> **A rule that compares a registered series across bars is not a missing capability.** A crossing of two series,
> or a break of a band followed by a retest, is expressed by declaring a `history_depth` of 2 or more on each series
> it reads. The
> window length is a blank value unless the document bounds how many bars the pattern may take; record it under
> `빈 값을 정함`. A rule is `능력 부재로 강제됨` when it needs a window the platform does not pass, which is any of
> four: one longer than the recorded maximum, one on a paired series (a depth above 1 is refused there), one on a
> series of another timeframe that is not shorter than the strategy's own, such as a 4h series in a 1h run
> (author_check refuses it as `series-history-unsupported` because neither the synthetic dry run nor signal
> generation can pass that window, although a direct backtest can), or one on a series of a timeframe shorter than
> the strategy's own (the declaration fails resolution, so author_check reports it as `series-unregistered`;
> `series-history-unsupported` is kept for declarations that resolve).
> A depth that lengthens its stream's warm-up also seeds the other single-symbol series of that stream, indicators
> and patterns and a policy's ATR included, from more bars, so those values can move for this strategy; record that
> when the strategy also reads them. A paired series is still seeded from its last matched bar pairs, as many as its
> registered warm-up, and does not move. Under the turtle policy, the daily N is computed from
> the start of the daily candle list a backtest loads before the run starts, and a `history_depth` can change how many
> daily candles before the start that list holds, so do not assume the same N, or the same stop distance and quantity
> that follow it, across runs whose declarations differ; the N formula and the rule that a decision uses only the N of
> daily candles closed by that decision are unchanged. When the strategy's signals are to be
> compared with a backtest, these are the conditions under which the window is the same: <2.7절 3의 P-EN을 글자
> 그대로>

**같은 skill 6절, scaffold 항목 뒤에 더하는 문장.**

> Put a `history_depth` of 2 or more into the series entry of the scaffold input when the rule needs earlier
> values. The generated `analyze` reads that series with `self.series_history(...)`, which returns the whole tuple;
> `self.series(...)` still returns the deciding value. The generated test gives that series a placeholder tuple of
> its length and as many candles; replace the placeholders with real values. A series whose largest
> `history_depth` is 1, written or left out, is generated with one value, as before.

**같은 skill 6절, 공통 검사 항목(`_CASES`) 뒤에 더하는 문장.**

> In the `_CASES` row of `test_strategy_contract_suite.py`, the value of each series key follows its effective
> depth: the largest `history_depth` among the declarations of that key, where a declaration that leaves
> `history_depth` out counts as 1 and a declaration that writes `timeframe` `"strategy"` names the same key as one
> that leaves `timeframe` out. A key whose effective depth is 2 or more supplies one tuple of that many values
> ending at the deciding bar. A key whose effective depth is 1 supplies one value, not a tuple, even when a
> declaration writes `history_depth: 1`. Declaring the same series with 3 and 5 therefore needs one tuple of 5
> values. A key that a supported policy also requires on the strategy timeframe (the ATR of `manual`, for one)
> keeps the row's value under every policy mode, as a run passes that series to the strategy in the shape of its
> effective depth; the suite adds a policy's placeholder value only for a key the strategy does not declare. The
> suite checks both shapes, on the row and on the input each `analyze` call receives after the policy's keys are
> added.

**`.claude/skills/verify-strategy/SKILL.md` 1절 끝에 더하는 문장.**

> For a series declared with `history_depth` D of 2 or more, also check the window at a few decisions: it is the
> values of the last D distinct `candle_close_time` rows of that key at or before the decision, counting the rows
> marked `is_warmup`, with each `null` output read as an undefined value. Before comparing such a window with
> signal generation's output, check the conditions under which the two are the same: <2.7절 3의 P-EN을 글자
> 그대로> In Evidence, check (2) against the run-timeframe entries of `resolved_indicators_json`, leaving out the
> entries the Engine appends at the end of that list for the money-management policy's requirements on `1d` (one per
> such requirement, today only turtle's `TURTLE_N`), because on a daily run their timeframe is the run's as well.
> That comparison is a necessary test: entries that differ from what signal generation resolves show (2) broken, but
> a match does not by itself show (2) holds, because the backtest's money-management policy and signal generation's
> policy can bring different series to the run's timeframe, so a series an explicit list adds can coincide with one
> signal generation's policy brings (an explicit `ATR` with period 14 on a daily turtle run, for one). (2) holds when
> the entries match and the run's `indicator_mode` is auto, or it is explicit and the remaining entries are only the
> strategy's declarations on the run's timeframe and the series that the policy recorded under `_money_management`
> in `params_json` requires on the strategy timeframe. Check the warm-up that (1) to (3) fix against
> `warmup_candles`, and (4) against `period_start`. A run that breaks a
> condition can pass different values, so a difference there is not by itself a finding against the strategy.

**같은 skill 3절(Evidence arithmetic) 끝에 더하는 문장.**

> Under the turtle policy, the daily N is computed from the start of the daily candle list a backtest loads before the
> run starts, and a `history_depth` can change how many daily candles before the start that list holds, so do not
> assume the same N, or the same stop distance and quantity that follow it, across runs whose declarations differ; the
> N formula and the rule that a decision uses only the N of daily candles closed by that decision are unchanged.

### 2.12 API와 web

**결정.** web-api에서는 `web_api/repository.py`의 목록 행 경계(2.1절)만 바꾸고, 응답 모델(`web_api/models.py`), 사유
값, `apps/web`의 코드는 바꾸지 않는다. `npm test`와 `npm run typecheck`는 이 이슈의 QA에 넣지 않는다. 행 경계는 응답
모양을 바꾸지 않으므로 생성된 `schema.d.ts`도 그대로 맞다.

**바뀌는 응답과 화면에서 보이는 것.**

- `/api/v1/strategies`의 `required_indicators`는 `list[dict[str, object]]`로 선언 항목을 그대로 옮기므로
  `history_depth`가 응답에 실린다. 모델과 생성된 `schema.d.ts`(`{[key: string]: unknown}[]`)는 그대로 맞다.
- 실행 비교 화면의 `resolvedSeries`는 `history_depth`를 읽지 않는다. 같은 key와 판의 series가 서로 다른 depth로
  실행되었어도 같아 보인다. depth는 전략 코드의 선언이라, 같은 전략 판끼리의 비교에서는 같다.
- 지표 그림은 `is_warmup`을 거르지 않고 조회한다(`apps/web/src/hooks/use-evidence.ts` 357–382행). 캔들 범위가
  preload를 포함하면 실행 timeframe 창의 preload 행(D − 1개)이 판단 봉 행보다 이른, 서로 다른 시각의 점으로
  그려진다. 다른 timeframe 창의 공백 행은 판단 봉이 없는 시각의 점이 되고, 다른 timeframe series의 같은
  `feature_ts`가 여러 행인 것은 depth 1에서도 지금 있는 일이다. 패턴 표식은 조건에 맞는 행을 모두 세므로, 창을
  선언한 패턴의 preload 행에서 패턴이 성립했다면 preload 봉에 표식이 생긴다. 행 수 한도 5,000에는 key마다 많아야
  D개(공백 행 제외)가 더해진다.

**그것으로 충분한 이유.** 배포된 전략은 depth를 선언하지 않고, 단계 2를 통과할 수 있는 depth는 실행 timeframe의
한 종목 series뿐이다. 그 경우 화면에 생기는 것은 판단 봉 행과 시각이 겹치지 않는 preload 점과 실제로 성립한
패턴의 표식이며, 값은 Evidence에 기록된 그대로다. 다른 timeframe 창의 공백 행은 직접 실행한 backtest에서만 생긴다.
서버 쪽은 시험으로 확인한다: web-api의 목록 시험이 `history_depth`를 담은 응답, 형식이 틀린 등록 행의 격리, 행
경계의 규칙(registry 조회와 네 단계 어디서든 예외가 빠져나오면 그 행만 최소 행이 되고, 선언 읽기의 처리기가 잡은
실패는 main의 행 그대로다. 뒤의 것은 작업 세션의 해석이며 2026-12-22에 관리자가 확인했다, 2.1절)을 HTTP 응답으로 확인하고(7절), 지표 snapshot API는 이미 `is_warmup` 조건을
받는다(`web_api/evidence.py` 672–712행). 화면을 바꾸는
일(비교 화면의 depth 표시, 그림의 `is_warmup` 거르기)은 하지 않는다. 이유는 11절 "사람의 결정"의 (2)에 있다.

---

## 3. 문서 07의 리테스트 규칙

### 3.1 원문

- 3절 ① 3: "1차 편차 밴드를 뚫은 후, 해당 라인을 **최소 1회(안정성을 높이려면 2회) 이상 지지(N자형 눌림목
  반등)** 받는 봉 완성 확인"
- 3절 ① 4: "지지 확인 후 재돌파 양봉 완성 시 롱 포지션 오픈"
- 3절 ② 3: "1차 편차 밴드에 도달하거나 뚫은 후, 저항/리테스트를 최소 1회 이상 거친 뒤 다시 하향 돌파 확인"
- 3절 ② 4: "저항 확인 후 음봉 확정 시 숏 포지션 오픈"
- 5절 의사코드: `check_break_and_retest(bar, band_1st.upper, direction='BULLISH', min_tests=1)`

### 3.2 창 안에서의 표현

판단 봉 t에서 `history_depth` D인 밴드 창 B와 같은 봉들의 캔들 `c = candles[-D:]`를 쓴다. 첨자 m은 0부터 D − 1이고
D − 1이 판단 봉이다. U[m]은 `B[m]["upper"]`, L[m]은 `B[m]["lower"]`다. 아래 읽기는 시험이 쓰는 한 가지 읽기이며,
문서 07의 전략이 쓸 정의가 아니다("지지", "저항", "재돌파"의 정의는 원문이 정하지 않았다).

**롱.**

- 돌파 `cross(m)`: `c[m-1].close ≤ U[m-1]` 그리고 `c[m].close > U[m]` (1 ≤ m)
- 지지 `support(j)`: `c[j].low ≤ U[j] ≤ c[j].close`
- 재돌파 `rebreak_long`: `c[D-1].close > U[D-1]` 그리고 `c[D-1].close > c[D-1].open`
- 진입: `rebreak_long`이고, 1 ≤ i < D − 1인 가장 늦은 `cross(i)`가 있고, i < j < D − 1에서 `support(j)`가
  `min_tests`번 이상이다.

**숏.** 원문의 "도달하거나 뚫은"은 롱보다 느슨하다(기록표 344행의 비고).

- 도달 `reach(m)`: `c[m-1].low > L[m-1]` 그리고 `c[m].low ≤ L[m]` (1 ≤ m). 밴드에 닿기 시작한 봉이며, 뚫은 봉도
  여기에 든다.
- 저항 `resist(j)`: `c[j].close ≤ L[j] ≤ c[j].high`
- 재하향 `rebreak_short`: `c[D-1].close < L[D-1]` 그리고 `c[D-1].close < c[D-1].open`(② 4의 음봉)
- 진입: `rebreak_short`이고, 1 ≤ i < D − 1인 가장 늦은 `reach(i)`가 있고, i < j < D − 1에서 `resist(j)`가
  `min_tests`번 이상이다.

**방향별 최소 D.** 두 방향 모두 사건(`cross`, `reach`)이 m − 1을 읽으므로 i ≥ 1이고, 그 뒤에 지지나 저항 봉이
`min_tests`개, 그 뒤에 판단 봉이 있어야 한다. 그러므로 D − 1 ≥ i + min_tests + 1이고 최소 D는 `min_tests` + 3이다.
`min_tests`가 1이면 두 방향 모두 D ≥ 4, 2이면 D ≥ 5다. D가 3이면 어느 방향도 진입하지 않는다.

**가장 늦은 사건을 쓰는 이유.** 사건이 창 안에 둘 이상이면 뒤의 사건이 새 국면의 시작이다. 지지나 저항은 그
뒤에서만 센다. 그래서 이전 사건 뒤에 지지가 있었어도 뒤 사건 뒤에 지지가 없으면 진입하지 않는다.

### 3.3 표현하지 못하는 것

1. **창보다 이전의 사건.** 돌파나 도달이 판단 봉보다 D − 2봉 넘게 이전이면(창의 첨자 0 이전 값을 읽어야 하면)
   보이지 않는다. 원문은 사건 뒤 몇 봉 안에 지지와 재돌파가 와야 하는지 말하지 않으므로, D를 고르는 것은 원문에
   없는 값을 정하는 일이다.
2. **상한 너머.** D ≤ 100이므로 98봉보다 이전의 사건은 어떤 선언으로도 보이지 않는다.
3. **"지지", "저항", "N자형 눌림목 반등", "재돌파"의 정의**는 원문에 없다. 위 읽기는 정의를 채운 것이다.
4. **밴드 자체.** Orange Web3의 1차 편차 밴드는 등록되지 않았다(문서 07의 재료 부재 행). 시험은 등록된
   `Bollinger Bands`(20, 2.0)의 `upper`와 `lower`를 대신 쓴다. 문서 07의 전략은 이 이슈 뒤에도 재료 부재로 만들 수
   없다.
5. **의사코드의 `partial_tp_done`.** 이것은 포지션이 부분 익절을 했는지의 상태이며 series의 이전 값이 아니다.
   `history_depth`로 풀리지 않고, 문서 07의 기록표 243행처럼 `run.strategy_inputs`의 능력 부재로 남는다.

### 3.4 기록표 두 행의 결과

문서 07 기록표의 3절 ① 3 행과 3절 ② 3 행(341행과 344행)은 이 능력이 있으면 "능력 부재로 강제됨"에서 벗어난다.
다만 "차이 없음"이 되지는 않는다. 창의 길이 D는 원문이 주지 않은 값이므로 "빈 값을 정함"이고, 지지와 저항의
정의는 "값은 원문대로이나 정의는 채움"이다. 이슈 본문의 닫힘 조건("차이 없음이 될 수 있다")은 원문이 패턴의
길이를 정했을 때에만 그대로 성립하고, 문서 07은 정하지 않았다. 이 설계는 목표 문서가 정한 한정된 시연(등록된
밴드를 대신 쓰고, 정한 D 안에서 규칙을 표현하는 시험)을 닫힘 조건으로 쓴다. 두 행을 "빈 값을 정함"으로 읽는
판단은 2026-12-21에 사람이 확인했다(11절 "사람의 결정"의 A).

---

## 4. 클래스 다이어그램

범례: 클래스의 stereotype이 `<<existing>>`, `<<changed>>`, `<<new>>`이고, 바뀌는 클래스 안의 각 줄은 `기존`,
`변경`, `신규`로 시작한다. 모듈 수준 함수는 모듈 이름의 클래스로 그린다.

```mermaid
classDiagram
    direction LR

    class core_lib_series {
        <<changed>>
        +신규 DEFAULT_SERIES_HISTORY_DEPTH: int = 1
        +신규 MAX_SERIES_HISTORY_DEPTH: int = 100
        +변경 series_descriptor_parts(descriptor) tuple
        +신규 checked_history_depth(value) int
        +신규 series_history_depth(descriptor) int
        +신규 check_history_window_timeframe(name, depth, timeframe, execution_timeframe) None
        +기존 resolve_series_timeframe(declared, execution) str
        +기존 series_key(spec, timeframe) str
        +기존 series_key_of(name, params, timeframe) str
    }

    class core_lib_candles {
        <<existing>>
        +timeframe_duration(timeframe) timedelta
    }

    class core_lib_series_history {
        <<new>>
        +seed_and_buffer(state, candles, updates, check) list
        +check_series_value(value, identifier, undefined_outputs) None
    }

    class SeriesHistoryWindows {
        <<new>>
        -_depths: dict~str, int~
        -_windows: dict~str, deque~
        +has_windows: bool
        +__contains__(key) bool
        +depth(key) int
        +append(key, source_close, value) None
        +extend(key, items) None
        +strategy_indicators(current) dict
    }

    class ResolvedSeriesSpec {
        <<changed>>
        +기존 spec: SeriesSpec
        +기존 timeframe: str
        +신규 history_depth: int = 1
        +신규 __post_init__() None
        +기존 min_history: int property
        +기존 needs_reference_series: bool property
        +기존 undefined_outputs: tuple property
        +신규 required_bars: int property
        +신규 preload_updates(execution_timeframe) int
        +기존 make_state() SeriesState
        +기존 make_paired_state() PairedSeriesState
    }

    class core_lib_series_resolution {
        <<changed>>
        +기존 split_series_descriptors(descriptors, indicators, patterns, *, execution_timeframe) SplitSeriesDescriptors
        +변경 series_specs_from_descriptors(descriptors, indicators, patterns, *, execution_timeframe) list
        +변경 resolve_series_specs(mode, declared, explicit, indicators, patterns, *, execution_timeframe) list
    }

    class StrategyBase {
        <<changed>>
        +기존 read_inputs(market_data) DecisionInputs
        +변경 series(inputs, name, params, timeframe) object
        +신규 series_history(inputs, name, params, timeframe) tuple
        +기존 number(value, name) float
        +기존 outputs(value, name) Mapping
    }

    class DecisionInputs {
        <<existing>>
        +indicators: Mapping~str, object~
        +candles: tuple
    }

    class core_lib_strategy_reconciliation {
        <<changed>>
        +변경 catalog_declaration_mismatch(catalog_entry, metadata) str or None
        -신규 _declaration_mismatch(catalog_entry, metadata) str or None
        -신규 _malformed(catalog_entry, problem: str, error: BaseException) str
        -신규 _error_text(error: BaseException) str
        -신규 _error_class_name(error: BaseException) str
        +변경 _indicator_identities(requirements) tuple
        +기존 reconcile_strategy_entry(strategy_id, catalog_entry, adaptee_class, *, metadata, declaration_read_failed) StrategyReconciliation or None
    }

    class AdapterManager {
        <<existing>>
        +create(strategy_id, raw_config) StrategyAdapter
        +create_runtime(strategy_id, raw_config, money_management_config) StrategyRuntime
        -_validate_declared_history(adaptee_class, catalog_entry) None
    }

    class Capability_series_history_depth {
        <<changed>>
        +변경 statement
        +변경 value = MAX_SERIES_HISTORY_DEPTH
        +변경 verified_by
    }

    class Capability_series_warmup_is_the_longest_requirement {
        <<changed>>
        +변경 statement
        +기존 value = longest_requirement_per_stream
    }

    class Engine {
        <<changed>>
        +신규 _history_windows: SeriesHistoryWindows
        +변경 run(config) RunResult
        +변경 preload() list
        +변경 step_close(candle) None
        +변경 _warmups_by_stream(strategy_min_history) dict
        +기존 _load_histories(config, required_warmups) tuple
        +기존 _short_warmups(config, required_warmups, preloads) dict
        +기존 _prepare_paired_histories(config, histories) None
        +변경 _update_indicators(candle) None
        +신규 _record_indicator_snapshot(key, value, source_candle, *, is_warmup) None
        +변경 _assert_finite_indicator(value, identifier, undefined_outputs) None
        +기존 _managed_signal(candle, decision) TradingSignal
        +기존 _money_management_volatility(candle, policy) tuple
    }

    class RunConfig {
        <<changed>>
        +변경 _validate_explicit_indicators(value) list
    }

    class SignalGenerationService {
        <<changed>>
        +신규 _history_windows: SeriesHistoryWindows
        +신규 _window_recovery: SignalGenerationConfig or None
        +기존 _require_config() SignalGenerationConfig
        +변경 start(config, decision_time, *, current_position) SignalCycleResult
        +변경 rewarm(decision_time, *, current_position) SignalCycleResult
        +변경 poll(decision_time, *, current_position) SignalCycleResult
        +변경 _process(candle, boundary, current_position) PersistedSignal or None
        +기존 _advance_non_execution_series(boundary) None
        +기존 _materialize_decision(decision, candle, indicators) TradingSignal
        +기존 _assert_finite_indicator(value, identifier) None
    }

    class SignalPollingRunner {
        <<existing>>
        +run() None
    }

    class trading_plugins_author_check {
        <<changed>>
        +변경 RULES: frozenset
        +변경 stage_declaration(strategy_id, cls) StageResult
        +신규 history_window_refusal(descriptor) str or None
    }

    class ScaffoldSpec {
        <<changed>>
        +변경 from_json(data) ScaffoldSpec
        +변경 validate_against_the_platform(policies) None
    }

    class trading_plugins_scaffold {
        <<changed>>
        +변경 render_strategy_module(spec) str
        +변경 render_test_module(spec, registration_relative) str
    }

    class StrategyRepository {
        <<changed>>
        +기존 list() StrategyListResponse
        -변경 _database_option(row: Mapping[str, object]) StrategyOption
        -변경 _code_registry() StrategyListResponse
        -신규 _code_option(strategy_id: str) StrategyOption
        -신규 _read_declaration(strategy_id: str, strategy_class: AdapterClass or None) _DeclarationRead
        -신규 _database_row(row, strategy_class, read: _DeclarationRead, finding) StrategyOption
        -신규 _code_row(strategy_id: str, strategy_class, read: _DeclarationRead, finding) StrategyOption
        -기존 _parameter_defaults(schema) dict
    }

    class trading_plugins_discovery {
        <<changed>>
        +변경 discover_strategies(package) tuple
        +기존 build_strategy_registry() InProcessStrategyRegistry
        +기존 discover_money_management(package) tuple
    }

    class InProcessStrategyRegistry {
        <<existing>>
        +register(strategy_id: str, adaptee_class) None
        +get(strategy_id: str) AdapterClass
        +list() list~str~
    }

    class _DeclarationRead {
        <<new>>
        frozen dataclass
        +metadata: StrategyMetadata or None
        +default_params: dict or None
        +modes: list~str~
        +default: dict
        +read_failed: bool
    }

    class web_api_repository {
        <<changed>>
        +신규 _plain_option(option: StrategyOption) StrategyOption
        +신규 _unlisted_option(strategy_id: str, source: str, row: Mapping or None) StrategyOption
        +신규 _error_class_name(error: BaseException) str
        +기존 _money_management_options(support) tuple
        +삭제 _REGISTERED_DECLARATIONS, _encode_as_the_response, _registered_declarations, _declared_declarations, _response_declarations
    }

    class StrategyOption {
        <<existing>>
        +strategy_id: str
        +supported_timeframes: list~str~
        +required_indicators: list~dict~
        +min_history: int
        +runnable: bool
        +unrunnable_reason: UnrunnableReason or None
        +source: Literal
        +model_dump_json() str
        +model_validate_json(data) StrategyOption
    }

    class BacktestEvidenceSink {
        <<existing>>
        +record(entity) None
        +normalized_bytes() bytes
        -_indicator_failures() list
    }

    core_lib_series ..> core_lib_candles : timeframe_duration
    core_lib_series ..> core_lib_series_history : 내보냄
    ResolvedSeriesSpec ..> core_lib_series : checked_history_depth
    core_lib_series_resolution --> ResolvedSeriesSpec : 만든다
    core_lib_series_resolution ..> core_lib_series : series_descriptor_parts, series_history_depth, check_history_window_timeframe
    core_lib_strategy_reconciliation ..> core_lib_series : series_descriptor_parts, series_history_depth
    AdapterManager ..> core_lib_strategy_reconciliation : catalog_declaration_mismatch
    StrategyRepository ..> core_lib_strategy_reconciliation : reconcile_strategy_entry
    StrategyRepository ..> _DeclarationRead : 만든다
    StrategyRepository ..> web_api_repository : _plain_option, _unlisted_option, _error_class_name
    StrategyRepository ..> InProcessStrategyRegistry : list, get
    trading_plugins_discovery --> InProcessStrategyRegistry : 기본 str id로 register
    web_api_repository ..> StrategyOption : 만든다
    RunConfig ..> core_lib_series : series_descriptor_parts
    StrategyBase ..> DecisionInputs : 읽는다
    Engine ..> core_lib_series_resolution : resolve_series_specs
    Engine ..> core_lib_series_history : seed_and_buffer, check_series_value
    Engine *-- SeriesHistoryWindows
    Engine ..> BacktestEvidenceSink : INDICATOR_SNAPSHOT
    SignalGenerationService ..> core_lib_series_resolution : resolve_series_specs
    SignalGenerationService ..> core_lib_series_history : seed_and_buffer, check_series_value
    SignalGenerationService *-- SeriesHistoryWindows
    SignalPollingRunner ..> SignalGenerationService : poll, rewarm
    Capability_series_history_depth ..> core_lib_series : MAX_SERIES_HISTORY_DEPTH
    trading_plugins_author_check ..> core_lib_series_resolution : series_specs_from_descriptors
    trading_plugins_author_check ..> core_lib_series : series_history_depth
    ScaffoldSpec ..> trading_plugins_author_check : history_window_refusal
    ScaffoldSpec ..> core_lib_series_resolution : series_specs_from_descriptors
    note for core_lib_strategy_reconciliation "_malformed의 log는 id, 문구, 예외 클래스 이름만 적고 exc_info가 없다. _error_text는 str.__str__(str(error))이고 실패하면 예외 클래스 이름이다. 클래스 이름은 _error_class_name = str.__str__(type(error).__name__)이라 언제나 기본 str이다"
    note for trading_plugins_discovery "discover_strategies는 STRATEGY_ID를 str.__str__로 기본 str로 바꾼 뒤 지금의 검사를 한다. discover_money_management는 바꾸지 않는다"
    note for InProcessStrategyRegistry "list()는 sorted(key)이고 목록의 행 경계 밖에서 불린다"
    note for StrategyRepository "_database_option과 _code_option은 registry 조회와 네 단계를 한 경계로 감싼다. 경계의 처리기 log는 id와 _error_class_name(error)만 적는다. 선언 읽기의 실제 실패는 main의 행이다(작업 세션의 해석, 2026-12-22 관리자 확인)"
```

실제 위치: `core_lib_series`는 `services/core-lib/core_lib/series/__init__.py`, `core_lib_candles`는
`services/core-lib/core_lib/candles.py`, `core_lib_series_history`와 `SeriesHistoryWindows`는 새 파일
`services/core-lib/core_lib/series/history.py`(이름은 `core_lib.series`에서 내보낸다), `core_lib_series_resolution`과
`ResolvedSeriesSpec`은 `services/core-lib/core_lib/series_resolution.py`, `StrategyBase`와 `DecisionInputs`는
`services/core-lib/core_lib/strategy/base.py`, `core_lib_strategy_reconciliation`은
`services/core-lib/core_lib/strategy/reconciliation.py`, `AdapterManager`는 `services/core-lib/core_lib/strategy/manager.py`,
두 Capability는 `services/core-lib/core_lib/capabilities.py`의 항목, `Engine`은
`services/backtest-service/backtest_service/engine/engine.py`, `RunConfig`는
`services/backtest-service/backtest_service/config/run_config.py`, `SignalGenerationService`는
`services/signal-service/signal_service/application/service.py`, `SignalPollingRunner`는
`services/signal-service/signal_service/application/runner.py`, `trading_plugins_author_check`는
`services/trading-plugins/trading_plugins/author_check.py`, `ScaffoldSpec`과 `trading_plugins_scaffold`는
`services/trading-plugins/trading_plugins/scaffold.py`, `trading_plugins_discovery`(모듈 수준 함수)는
`services/trading-plugins/trading_plugins/discovery.py`, `InProcessStrategyRegistry`는
`services/core-lib/core_lib/strategy/registry.py`(바뀌지 않는다), `StrategyRepository`, `_DeclarationRead`, `web_api_repository`(모듈
수준 함수)는 `services/web-api/web_api/repository.py`, `StrategyOption`은 `services/web-api/web_api/models.py`(948–978행,
바뀌지 않는다),
`BacktestEvidenceSink`는 `services/backtest-service/backtest_service/adapters/evidence_sink.py`다.

---

## 5. 시퀀스 다이어그램

### 5.1 선언 해석과 거부

```mermaid
sequenceDiagram
    autonumber
    participant C as Engine.run 또는 SignalGenerationService.start (changed)
    participant RS as resolve_series_specs (changed)
    participant SPL as split_series_descriptors (existing)
    participant SFD as series_specs_from_descriptors (changed)
    participant SDP as series_descriptor_parts, series_history_depth (changed, new)
    participant TW as check_history_window_timeframe (new)
    participant REG as IndicatorRegistry 또는 PatternRegistry (existing)
    participant RSS as ResolvedSeriesSpec.__post_init__ (new)

    C->>RS: mode, 전략 선언과 정책 선언, explicit, execution_timeframe
    RS->>SPL: declared, 이어서 explicit
    SPL->>SDP: 선언마다
    alt key 집합이 틀림 (필수 key 없음 또는 모르는 key)
        SDP-->>C: ValueError exactly name, params, and optional timeframe and history_depth
    else name, params, timeframe 형식이 틀림 (기존 검사, 같은 순서)
        SDP-->>C: TypeError 또는 ValueError (기존 문구)
    else history_depth가 bool이거나 int가 아님
        SDP-->>C: TypeError history_depth must be an integer
    else history_depth가 1에서 100 밖
        SDP-->>C: ValueError history_depth must be between 1 and 100
    end
    alt 두 registry 어디에도 없는 이름
        SPL-->>C: KeyError series is not registered in either registry (기존)
    end
    alt explicit 항목에 history_depth key가 있음
        RS-->>C: ValueError explicit series selection cannot set history_depth
    end
    RS->>SFD: mode가 고른 선언 (auto는 declared, explicit는 explicit, all은 선언한 패턴만)
    loop 선언마다
        SFD->>SDP: name, params, declared_timeframe, D
        SFD->>SFD: resolve_series_timeframe (기존)
        SFD->>TW: name, D, timeframe, execution_timeframe
        alt D가 2 이상이고 timeframe이 실행 timeframe보다 짧음
            TW-->>C: ValueError a history window needs a timeframe at least as long as
        end
        SFD->>SPL: 정규화한 선언 하나 (기존)
        SFD->>REG: specs_from_descriptors (기존)
        alt 등록되지 않은 params 조합
            REG-->>C: KeyError indicator is not registered (기존)
        end
        SFD->>RSS: ResolvedSeriesSpec(spec, timeframe, D)
        alt D가 2 이상이고 paired
            RSS-->>C: ValueError computed from two symbols and cannot declare history_depth
        end
    end
    SFD->>SFD: 기존 정렬, identity별 최대 D, 첫 항목 유지
    SFD-->>RS: 고른 specs
    alt declared에 D가 2 이상인 선언이 있음
        RS->>SFD: D가 2 이상인 선언만 해석
        SFD-->>RS: identity별 D
        alt 그 identity가 고른 specs에 없음
            RS-->>C: ValueError indicator mode does not compute ... declared with history_depth above 1
        end
        RS->>RS: 같은 identity에 최대 D를 덮어씀
    end
    RS-->>C: list of ResolvedSeriesSpec
```

### 5.2 Engine의 warm-up 계산과 preload

```mermaid
sequenceDiagram
    autonumber
    participant E as Engine.run (changed)
    participant W as Engine._warmups_by_stream (changed)
    participant L as Engine._load_histories with _read_histories and _short_warmups (existing)
    participant P as Engine._prepare_paired_histories (existing)
    participant PL as Engine.preload (changed)
    participant SB as seed_and_buffer (new)
    participant H as SeriesHistoryWindows (new)
    participant EV as BacktestEvidenceSink.record (existing)

    E->>W: metadata.min_history
    W->>W: 주 종목 흐름은 max(지금 값, required_bars), 참조 흐름과 정책 요구는 기존
    W-->>E: _required_warmups
    E->>L: 흐름별 이력 읽기 (bounded 경계는 _required_warmups로 계산)
    alt bounded 읽기에서 어느 흐름이 R보다 짧거나 paired 쌍이 min_history보다 적음
        L->>L: 경계를 풀고 다시 읽음 (기존)
    end
    alt 다시 읽어도 짧음
        L-->>E: ValueError insufficient warm-up history ... requires R, got n
    end
    E->>E: 흐름 preload를 마지막 R봉으로 자름 (기존)
    E->>P: paired 쌍 준비 (기존, D는 1)
    E->>E: _run_meta의 resolved_indicators_json, D가 2 이상이면 history_depth 추가, config_hash
    E->>E: _record_local_run, _record_indicator_definitions (기존, min_history는 W)
    E->>PL: preload()
    PL->>H: SeriesHistoryWindows(key별 D)
    loop 해석된 series마다 (spec 순서)
        alt paired
            PL->>PL: 지금 그대로 시드, 마지막 쌍 update, 검사, warmed_up 한 번
        else 한 종목
            PL->>SB: state, 그 흐름의 preload, k = preload_updates, 검사 함수
            SB->>SB: k가 0이면 seed(받은 목록), 아니면 seed(처음 len-k개)와 k번 update
            alt 검사 실패 (registry가 정의하지 않는 출력 밖의 비유한 값)
                SB-->>E: ValueError emitted a non-finite value
            else update 뒤 또는 k가 0일 때 seed 뒤 warmed_up이 아님
                SB-->>E: ValueError indicator state did not warm up after required preload
            end
            SB-->>PL: (원천 봉, 값) k개
            opt 다른 timeframe
                PL->>PL: _indicator_values와 source candle을 마지막 값으로 (기존 규칙)
            end
            opt key가 창을 가짐 (D가 2 이상)
                PL->>H: extend(key, 원천 봉 마감 시각과 값)
                loop buffered 값마다
                    PL->>EV: INDICATOR_SNAPSHOT, is_warmup 1, 원천 봉의 시각
                end
            end
        end
    end
```

### 5.3 Engine의 판단 봉 하나: 갱신, 기록, 전략 호출

```mermaid
sequenceDiagram
    autonumber
    participant SC as Engine.step_close (changed)
    participant U as Engine._update_indicators (changed)
    participant ST as SeriesState or PairedSeriesState (existing)
    participant H as SeriesHistoryWindows (new)
    participant EV as BacktestEvidenceSink.record (existing)
    participant S as strategy.analyze with StrategyBase (changed)
    participant MM as Engine._managed_signal, _handle_signal, _money_management_volatility (existing)

    SC->>U: candle
    loop 한 종목 흐름마다, 판단 봉 마감까지 닫힌 원천 봉마다 (실행 흐름은 판단 봉 하나, 상위 흐름은 0개 이상)
        U->>ST: update(원천 봉)
        ST-->>U: value
        U->>U: 유한성 검사 (기존), _indicator_values와 source candle 갱신
        opt key가 창을 가짐
            U->>H: append(key, 원천 봉 마감, value)
            alt 마감 시각이 창의 마지막 원소보다 늦지 않음
                H-->>SC: RuntimeError received a bar that does not follow its last bar
            end
            U->>U: 이번 판단에 만든 값 목록에 추가
        end
    end
    U->>ST: paired 갱신 (기존, 창 없음)
    loop 창을 가진 key 가운데 이번 판단에 값이 둘 이상 들어간 key
        U->>EV: 마지막을 뺀 값마다 INDICATOR_SNAPSHOT, is_warmup 1
    end
    loop 해석된 series마다 (기존, spec 순서)
        alt 현재 값이나 source candle이 없음
            U-->>SC: ValueError series has no finalized value
        end
        U->>EV: INDICATOR_SNAPSHOT, is_warmup 0
    end
    U->>U: _indicator_values를 spec 순서로 다시 만듦 (기존)
    SC->>H: strategy_indicators(_indicator_values)
    alt 창 길이가 D가 아님, key가 현재 값에 없음, 또는 창의 끝이 현재 값과 다른 객체
        H-->>SC: RuntimeError series history window is out of step
    end
    H-->>SC: 새 dict, 창을 가진 key는 tuple, key 순서는 그대로
    SC->>S: market_data 여섯 key, current_position
    S->>S: series()는 판단 봉 값, series_history()는 tuple
    alt 창이 없는 key를 series_history로 읽음
        S-->>SC: TypeError declare history_depth above 1
    end
    S-->>SC: DecisionIntent, 옛 TradingSignal, 또는 None
    alt DecisionIntent HOLD
        SC->>SC: HOLD 기록 (기존)
    else DecisionIntent ENTER 또는 EXIT
        SC->>MM: _managed_signal, 변동성은 _indicator_values의 판단 봉 값 (기존)
    else 옛 TradingSignal
        SC->>MM: _handle_signal (기존)
    end
```

### 5.4 signal 생성의 시작

```mermaid
sequenceDiagram
    autonumber
    participant ST as SignalGenerationService.start (changed)
    participant RS as resolve_series_specs (changed)
    participant SB as seed_and_buffer (new)
    participant H as SeriesHistoryWindows (new)
    participant PR as SignalGenerationService._process (changed)

    ST->>ST: AdapterManager.create_runtime(전략, manual mode) (기존). 자금관리를 지원하지 않는 전략은 정책 없음, 지원하면 manual 정책, 지원 목록이 있는데 결정 형식이 TradingSignal이거나 지원 목록에 manual이 없으면 ValueError
    ST->>RS: auto, 전략 선언과 붙은 정책의 strategy 요구(정책이 없으면 전략 선언만), explicit 없음
    RS-->>ST: specs (5.1절의 거부 포함, paired와 짧은 timeframe의 D는 여기서 거부)
    alt D가 2 이상인 spec의 timeframe이 실행 timeframe과 다른 문자열 (4h, 1d, 60m 등)
        ST-->>ST: ValueError signal generation passes a history window only for series on the run timeframe
    end
    ST->>ST: required_warmups, 주 종목 흐름은 required_bars (참조 흐름과 정책은 기존)
    ST->>ST: _confirmed_history, 피드 읽기 (기존)
    alt 피드 읽기가 예외를 냄 (일시 오류 포함)
        ST-->>ST: 그 예외, _config는 아직 없음 (기존)
    end
    alt 실행 흐름 이력이 R+1보다 짧음
        ST-->>ST: ValueError insufficient finalized history requires R+1
    end
    ST->>ST: self._config = config 이하 세션 상태 (기존). 여기부터의 실패는 _config가 있고 _last_close가 없다
    ST->>H: SeriesHistoryWindows(key별 D). _window_recovery는 건드리지 않음
    loop spec마다
        alt paired (D는 1)
            ST->>ST: 지금 그대로, 쌍이 min_history보다 적으면 ValueError, warmed_up 한 번
        else 실행 timeframe 한 종목
            ST->>SB: self._confirmed (판단 봉 이전 R봉), k = D - 1, 검사 함수
            Note over ST,SB: D가 1이면 지금의 검사, 2 이상이면 check_series_value
            SB-->>ST: (봉, 값) D-1개
            ST->>H: extend(key, 봉 마감과 값)
        else 다른 timeframe 한 종목 (D는 1)
            ST->>ST: _series_history 피드 읽기 (예외는 그대로 나감), 이력 길이가 R보다 짧으면 ValueError (기존)
            ST->>SB: 피드가 준 이력 전부, k = 1 (기존 시드 구간 그대로)
            SB-->>ST: 마지막 (봉, 값), 현재 값과 _series_last_close (기존)
        end
        alt 유한하지 않음 또는 데워지지 않음
            SB-->>ST: ValueError (기존 문구 또는 check_series_value 문구)
        end
    end
    ST->>PR: decision_window의 마지막 봉
    Note over ST,PR: _process의 실패는 5.5절과 같은 두 자리다. _last_close 전이면 _config는 있고 _last_close는 없으며, 뒤(결과 검사, _materialize_decision, 시각 검사, _persisted_signal, 저장, 발행)면 _config와 _last_close가 있는 채로 예외가 start 밖으로 나간다
```

### 5.5 signal 생성의 판단 봉, poll, 실패와 복구

```mermaid
sequenceDiagram
    autonumber
    participant RN as SignalPollingRunner.run (existing)
    participant PO as SignalGenerationService.poll (changed)
    participant PR as SignalGenerationService._process (changed)
    participant H as SeriesHistoryWindows (new)
    participant S as strategy.analyze (existing)
    participant MD as _materialize_decision (existing)
    participant RW as SignalGenerationService.rewarm (changed)

    RN->>PO: poll(decision_time)
    Note over RN,PO: runner는 poll 주기마다 이 흐름을 처음부터 지난다. 실패한 poll이나 실패한 rewarm 뒤의 다음 poll도 아래 검사를 처음부터 차례로 거친다
    alt _window_recovery가 있음 (창을 가진 세션의 이전 poll 또는 rewarm이 _last_close 전에 실패, _config가 없어도)
        PO-->>RN: SignalStateRecoveryRequired must be rewarmed before it can poll again
    else _window_recovery가 없고 _config도 없음 (창이 없는 세션이 _config를 두기 전에 실패한 rewarm 뒤)
        PO-->>RN: RuntimeError session is not started (기존, 0.1절 7)
    else _last_close가 없음 (창이 없는 세션이 _config를 둔 뒤 _last_close 전에 실패한 rewarm 뒤)
        PO-->>RN: RuntimeError session has no processed candle (기존, 0.1절 7)
    else 새 봉이 없음 (공백 보고가 있어도)
        PO-->>RN: SignalCycleResult(None, gaps), 판단 없음, 창 그대로
    else 공백 보고가 있음
        PO-->>RN: SignalStateRecoveryRequired (기존)
    else 새 봉이 둘 이상
        PO-->>RN: SignalStateRecoveryRequired (기존)
    else 새 봉 하나
        PO->>PR: 판단 봉
        PR->>PR: 창이 있으면 _window_recovery = 지금의 설정
        PR->>PR: _confirmed에 붙임, 다른 흐름 전진 (기존)
        alt 다른 흐름의 피드 읽기나 검사가 예외를 냄
            PR-->>RN: 그 예외 (창이 있으면 표시가 남음)
        end
        loop 실행 timeframe spec마다
            PR->>PR: update, 검사 (D가 1이면 지금의 검사, 2 이상이면 check_series_value)
            alt 검사 실패
                PR-->>RN: ValueError (창이 있으면 표시가 남음)
            end
            PR->>H: append(key, 봉 마감, value) (창이 없으면 아무 일도 없음)
            alt 마감 시각이 창의 마지막 원소보다 늦지 않음
                H-->>RN: RuntimeError does not follow (표시가 남음)
            end
        end
        PR->>H: strategy_indicators(indicator_values)
        alt 창의 길이, key, 끝 원소의 객체가 현재 값과 어긋남 (빠진 append, 다른 객체의 append)
            H-->>RN: RuntimeError out of step (표시가 남음, 전략은 불리지 않음)
        end
        PR->>S: market_data, 창을 가진 key는 tuple
        alt analyze가 예외를 냄
            S-->>RN: 예외 (창이 있으면 표시가 남음)
        end
        S-->>PR: DecisionIntent, 옛 TradingSignal, 또는 None
        PR->>PR: _last_close = 봉 마감, _window_recovery = None
        alt None 또는 HOLD
            PR-->>RN: None (기존)
        else ENTER 또는 EXIT
            PR->>MD: indicator_values (판단 봉 값만), EXIT은 진입 계획 없음 (기존)
        end
        alt 결과 검사, _materialize_decision, 시각 검사, _persisted_signal, 저장, 발행이 예외를 냄 (service.py 486–499행)
            PR-->>RN: 그 예외 (표시는 이미 지워짐, _last_close는 옮겨짐, 다음 poll은 그 cursor에서 위의 기존 검사를 다시 거침) (기존)
        end
    end
    alt RN이 SignalStateRecoveryRequired를 받음
        RN->>RW: rewarm(decision_time)
        RW->>RW: 설정 = _window_recovery가 있으면 그것, 없으면 _require_config()
        RW->>RW: 창을 가졌거나 표시가 있었는지 기억, 지금의 초기화, 창 비움
        RW->>RW: 기억한 것이 참이면 _window_recovery = 설정
        RW->>RW: start(설정, decision_time) (5.4절)
        alt start가 _config를 두기 전에 실패 (설정 확인, 피드 일시 오류, 실행 흐름 이력 부족)
            RW-->>RN: 그 예외. _config 없음, 창 세션은 표시가 남음
            RN->>RN: signal_rewarm_failed 기록 (기존)
            Note over RN,RW: 다음 poll: 창 세션은 복구 예외와 다시 rewarm, 창이 없는 세션은 not started (기존, 0.1절 7)
        else start가 _config를 둔 뒤 _last_close 전에 실패 (시드, 다른 timeframe 이력, 검사, 창 검사, analyze)
            RW-->>RN: 그 예외. _config는 있고 _last_close 없음, 창 세션은 표시가 남음
            RN->>RN: signal_rewarm_failed 기록 (기존)
            Note over RN,RW: 다음 poll: 창 세션은 복구 예외와 다시 rewarm, 창이 없는 세션은 has no processed candle (기존, 0.1절 7)
        else start의 _process가 _last_close 뒤에 실패 (결과 검사, _materialize_decision, 시각 검사, _persisted_signal, 저장, 발행)
            RW-->>RN: 그 예외. _config와 _last_close가 있고 표시는 _process가 지움
            RN->>RN: signal_rewarm_failed 기록 (기존)
            Note over RN,RW: 다음 poll: 두 세션 모두 표시가 없어 그 cursor에서 위의 기존 검사를 거침. 새 봉 없음은 판단 없이 반환, 공백 보고나 새 봉 둘 이상은 SignalStateRecoveryRequired로 runner가 다시 rewarm, 새 봉 하나는 처리 (기존과 같음)
        else start가 성공
            RW-->>RN: SignalCycleResult, 표시는 _process가 지움
        end
    else RN이 다른 예외를 받음
        RN->>RN: signal_poll_failed 기록하고 다음 poll (기존)
    end
```

### 5.6 등록, 실행 설정, 작성 도구

```mermaid
sequenceDiagram
    autonumber
    participant AM as AdapterManager.create via _validate_declared_history (existing)
    participant WR as StrategyRepository._database_option via reconcile_strategy_entry (changed, 행 경계는 5.8절)
    participant CM as catalog_declaration_mismatch and _indicator_identities (changed)
    participant RC as RunConfig._validate_explicit_indicators (changed)
    participant AC as trading_plugins.author_check.stage_declaration (changed)
    participant SF as ScaffoldSpec.from_json and validate_against_the_platform (changed)
    participant SFD as series_specs_from_descriptors (changed)
    participant HR as history_window_refusal (new)

    AM->>CM: 등록 행, metadata
    WR->>CM: 등록 행, metadata (선언 읽기가 성공한 경우)
    alt 등록 행의 선언 형식이 틀림 (depth True, "2", 0, 101, 모르는 key 등)
        CM-->>AM: catalog required_indicators are malformed
    else 코드 선언의 형식이 틀림
        CM-->>AM: Adaptee required_indicators are malformed
    else identity(list와 == 비교, hash 없음)와 identity별 유효 D까지 같지 않음 (행 D 없음과 코드 4, 행 3과 코드 4 등)
        CM-->>AM: catalog required_indicators do not match the Adaptee
    else 같음 (list 값 params 포함, 코드 3과 5 대 행 5 포함)
        CM-->>AM: None
    end
    AM->>AM: 문구가 있으면 ValueError (기존)
    WR->>WR: 문구가 있으면 DECLARATION_MISMATCH, runnable False, 다른 행은 그대로
    RC->>RC: explicit_indicators 항목마다
    alt 형식 오류
        RC-->>RC: ValueError explicit_indicators[i]: (기존)
    else history_depth key가 있음 (값 1 포함)
        RC-->>RC: ValueError history_depth is declared by the strategy, not selected by the run
    end
    AC->>SFD: 선언 하나, 형식이 맞는 지원 timeframe마다
    alt 해석 실패 (depth 형식과 범위, 짧은 timeframe, paired, 미등록)
        SFD-->>AC: 예외
        AC->>AC: series-unregistered, 그 선언은 다음 timeframe을 보지 않음 (기존)
    else 해석 성공
        AC->>HR: 선언
        alt D가 2 이상이고 선언 timeframe이 strategy가 아님
            HR-->>AC: 문구
            AC->>AC: series-history-unsupported
        end
    end
    SF->>SF: series 항목 key가 name, params, timeframe, history_depth 안인지
    alt 그 밖의 key
        SF-->>SF: ValueError series must be a list of ... objects
    end
    SF->>SFD: 지원 timeframe마다
    alt 해석 실패
        SFD-->>SF: ValueError does not resolve at timeframe (파일을 쓰기 전)
    end
    SF->>HR: 선언
    alt 문구가 있음
        HR-->>SF: ValueError (파일을 쓰기 전)
    end
```

### 5.7 Evidence에서 창을 되만들기

```mermaid
sequenceDiagram
    autonumber
    participant R as 검증자 (시험 또는 verify-strategy)
    participant DB as Evidence SQLite (existing)

    R->>DB: BACKTEST_RUN_LOCAL.resolved_indicators_json
    DB-->>R: key별 history_depth (없으면 1)
    R->>DB: INDICATOR_SNAPSHOT where indicator_key = k and candle_close_time <= t, is_warmup 0과 1 모두
    DB-->>R: 행들
    R->>R: candle_close_time별로 하나 (같은 시각 같은 값 불변식이 깨지면 실패)
    R->>R: 행 값을 읽음, value 또는 value_json, null 출력은 NaN
    R->>R: 시각 순 마지막 D개가 판단 t의 창
    alt 행이 모자라 D개가 안 됨
        R->>R: 되만들기 실패
    end
    R->>R: 전략이 받은 창과 비교, 출력마다 같거나 둘 다 유한하지 않음
```

### 5.8 전략 목록의 행 경계 (`StrategyRepository.list`)

두 경로는 행 하나를 만드는 함수만 다르다. 카탈로그 경로는 `_database_option(row)`가 `_database_row`를, 코드 경로는
`_code_option(strategy_id)`가 `_code_row`를 쓴다. 아래 그림의 `X`는 둘 중 하나다. 코드 경로의 registry는 web-api가
시작할 때 `build_strategy_registry()`가 `discover_strategies()`의 결과로 만든 것이고, 그 key는 discovery가 기본 `str`로
바꾼 id다(2.1절).

```mermaid
sequenceDiagram
    autonumber
    participant DS as trading_plugins.discovery.discover_strategies (changed, 시작할 때)
    participant API as main.py list_strategies, GET /api/v1/strategies (existing)
    participant L as StrategyRepository.list / _code_registry (changed)
    participant B as _database_option(row) 또는 _code_option(strategy_id) (changed, 행 경계)
    participant REG as InProcessStrategyRegistry (existing)
    participant RD as StrategyRepository._read_declaration (new)
    participant RC as reconcile_strategy_entry (existing)
    participant RB as _database_row 또는 _code_row (new)
    participant P as _plain_option (new)
    participant U as _unlisted_option (new)
    participant LOG as web_api.repository logger (existing)

    DS->>DS: STRATEGY_ID가 str이면 str.__str__로 기본 str로 바꾼 뒤 빈 id(not strategy_id), kebab-case, 중복 검사(found.get) (신규 한 줄, 나머지 기존. 바꾸기 전에는 __bool__이나 __hash__의 예외가 여기서 discovery 밖으로 나감)
    DS->>REG: register(기본 str id, class) (build_strategy_registry, 기존)
    API->>L: list()
    L->>L: strategy_registry 표가 있고 행이 있으면 DB 행, 아니면 REG.list()의 id 목록 (경계 밖, 지금과 같음, key가 기본 str이라 정렬이 전략 코드를 부르지 않음)
    loop 행 또는 id 하나마다
        L->>B: 행 또는 id
        Note over B: strategy_id와 source를 정한 뒤 try 시작, except (Exception, SystemExit)
        B->>REG: get(strategy_id)
        alt 카탈로그 경로의 KeyError
            REG-->>B: 클래스 없음 (기존, CATALOG_ONLY로 가는 길)
        else 클래스
            REG-->>B: strategy_class
        else 카탈로그 경로의 다른 예외, 코드 경로의 모든 예외(KeyError 포함)
            REG-->>B: 예외가 경계까지 빠져나옴 (아래 최소 행)
        end
        B->>RD: strategy_id, strategy_class
        RD->>RD: get_metadata, get_parameter_schema, _parameter_defaults, _money_management_options를 한 번씩
        alt 그 읽기가 (Exception, SystemExit)을 냄 (선언 읽기의 실패, main의 처리기가 잡음)
            RD->>LOG: exception "strategy %s declaration could not be read" (기존, exc_info 있음)
            alt 그 log 호출이 예외를 냄 (예: __notes__ 순회의 SystemExit)
                RD-->>B: 예외가 경계까지 빠져나옴 (아래 최소 행)
            else log 성공
                RD-->>B: _DeclarationRead(metadata None, read_failed True), 이후는 main과 같은 행 (작업 세션의 해석, 2026-12-22 관리자 확인, 2.1절)
            end
        else 성공
            RD-->>B: _DeclarationRead(metadata, default_params, modes, default, read_failed False)
        end
        B->>RC: strategy_id, row 또는 None, strategy_class, metadata, declaration_read_failed
        RC-->>B: finding 또는 None (catalog_declaration_mismatch가 형식 오류를 불일치 문구로 돌려줌, 코드 경로는 ALLOWLIST_ONLY)
        B->>RB: row 또는 id, strategy_class, read, finding
        RB->>RB: StrategyOption(...) 검증, VERSION, profile, required_indicators 읽기
        RB-->>B: option
        B->>P: option
        P->>P: model_dump_json()이 쓴 JSON 문자열(str)을 model_validate_json()으로 다시 읽음
        P-->>B: 기본 값만 가진 StrategyOption (왕복이 실패하면 예외, 예: 카탈로그 경로의 실행할 수 있는 행에서 inf인 envelope_tolerance가 쓴 null)
        alt 조회와 네 단계에서 예외가 빠져나오지 않음
            B-->>L: 그 행 (사유는 대조가 정한 것, 선언 읽기의 실패면 main과 같은 행)
        else 조회나 어느 단계에서든 (Exception, SystemExit)이 빠져나옴
            B->>LOG: error "strategy %s could not be listed ..." (문구 전체는 2.1절), 인자는 id와 _error_class_name(error)(둘 다 기본 str), exc_info 없음
            B->>U: strategy_id, source, row 또는 None
            U->>U: 행의 값은 type이 정확히 str 또는 bool일 때만 씀, 실패한 객체를 다시 평가하지 않음
            U-->>B: 최소 행 (runnable False, DECLARATION_READ_FAILED)
            B-->>L: 최소 행
        end
    end
    L->>L: StrategyListResponse(data=행들) (행의 필드는 다시 검증하지 않고 같은 객체, after-validator validate_response_invariants는 행마다 다시 돌며 기본 값 필드만 읽음)
    L-->>API: StrategyListResponse
    API->>API: serialize_response: validate_python(from_attributes=True)는 같은 객체이고 after-validator도 돌지 않음, dump_json은 기본 값만 씀
    API-->>API: HTTP 200, 다른 행은 경계가 없을 때와 같음
    Note over API,LOG: KeyboardInterrupt, 요청 취소와 그 밖의 process 제어 신호, 돌아오지 않는 코드, process 상태를 망가뜨리는 코드는 범위 밖
```

---

## 6. 순서도

### 6.1 선언 하나의 검사 (`series_descriptor_parts`, `series_history_depth`)

```mermaid
flowchart TD
    A["series_descriptor_parts(descriptor)"] --> B{"name과 params가 있고, 그 밖의 key는 timeframe, history_depth뿐인가"}
    B -- 아니오 --> BX["ValueError exactly name, params, and optional timeframe and history_depth"]
    B -- 예 --> C{"name, params, timeframe 형식이 맞는가 (기존 검사, 같은 순서)"}
    C -- 아니오 --> CX["TypeError 또는 ValueError (기존 문구)"]
    C -- 예 --> D{"history_depth가 있는가"}
    D -- 아니오 --> R1["name, params, timeframe 반환. series_history_depth는 1"]
    D -- 예 --> E{"bool이 아닌 int인가"}
    E -- 아니오 --> EX["TypeError history_depth must be an integer"]
    E -- 예 --> F{"1 이상 100 이하인가"}
    F -- 아니오 --> FX["ValueError history_depth must be between 1 and 100"]
    F -- 예 --> R2["name, params, timeframe 반환. series_history_depth는 검사한 int"]
```

### 6.2 선언 하나의 해석 (`series_specs_from_descriptors`)

```mermaid
flowchart TD
    A["선언 하나"] --> B["6.1절의 검사, resolve_series_timeframe (기존)"]
    B --> C{"D ≥ 2 이고 timeframe_duration이 실행 timeframe보다 짧은가"}
    C -- 예 --> CX["ValueError a history window needs a timeframe at least as long as"]
    C -- 아니오 --> D{"이름이 어느 registry에 있는가 (기존)"}
    D -- 없음 --> DX["KeyError series is not registered in either registry"]
    D -- 있음 --> E{"params 조합이 등록되었는가 (기존)"}
    E -- 아니오 --> EX["KeyError indicator is not registered (패턴은 패턴 registry 문구)"]
    E -- 예 --> G{"ResolvedSeriesSpec 생성: D ≥ 2 이고 paired인가"}
    G -- 예 --> GX["ValueError computed from two symbols and cannot declare history_depth"]
    G -- 아니오 --> H["목록에 추가"]
    H --> I["모든 선언 뒤: registry 순서로 정렬 (기존)"]
    I --> J["identity별 최대 D, 첫 항목 유지. D가 같으면 같은 객체, 다르면 replace"]
```

### 6.3 mode별 선택과 창 선언의 확인 (`resolve_series_specs`)

```mermaid
flowchart TD
    A["resolve_series_specs(mode, declared, explicit)"] --> B{"mode가 auto, explicit, all 가운데 하나인가"}
    B -- 아니오 --> BX["ValueError indicator mode must be auto, explicit, or all (기존)"]
    B -- 예 --> C["split_series_descriptors(declared), split_series_descriptors(explicit) (기존, 6.1절 포함)"]
    C --> D{"explicit 항목 가운데 history_depth key를 가진 것이 있는가"}
    D -- 예 --> DX["ValueError explicit series selection cannot set history_depth"]
    D -- 아니오 --> E{"mode"}
    E -- auto --> E1["declared를 6.2절로 해석"]
    E -- explicit --> E2["explicit를 6.2절로 해석 (D는 모두 1)"]
    E -- all --> E3["등록 지표 전부를 실행 timeframe으로, 선언한 패턴은 6.2절로"]
    E1 --> F{"declared에 D ≥ 2 선언이 있는가"}
    E2 --> F
    E3 --> F
    F -- 아니오 --> FX["고른 목록 그대로 반환 (선언하지 않은 전략은 지금과 같은 경로)"]
    F -- 예 --> G["D ≥ 2 선언만 6.2절로 해석해 identity별 D"]
    G --> H{"그 identity가 모두 고른 목록에 있는가"}
    H -- 아니오 --> HX["ValueError indicator mode does not compute ... declared with history_depth above 1"]
    H -- 예 --> I["같은 identity에 최대 D를 덮어써 반환"]
```

### 6.4 흐름마다 필요한 봉 수

```mermaid
flowchart TD
    A["Engine._warmups_by_stream 또는 start의 required_warmups"] --> B["실행 흐름 = 전략 min_history (기존)"]
    B --> C["해석된 spec마다 주 종목 흐름(spec.timeframe) = max(지금 값, required_bars)"]
    C --> D{"paired인가"}
    D -- 예 --> E["참조 종목 흐름 = max(지금 값, min_history) (기존, D는 1)"]
    D -- 아니오 --> F["다음 spec"]
    E --> F
    F --> G["정책 요구마다 그 흐름 = max(지금 값, 요구 min_history) (기존)"]
    G --> H{"어느 경로인가"}
    H -- Engine --> I{"흐름마다 preload가 R 이상이고 paired 쌍이 min_history 이상인가 (_short_warmups)"}
    I -- 아니오, bounded 읽기였음 --> I2["경계를 풀고 다시 읽음 (기존)"] --> I
    I -- 아니오, 경계 없음 --> IX["ValueError insufficient warm-up history ... requires R, got n"]
    I -- 예 --> J["흐름 preload를 마지막 R봉으로 자름 (기존)"]
    H -- signal --> K{"실행 흐름 이력이 R+1 이상인가"}
    K -- 아니오 --> KX["ValueError insufficient finalized history: requires R+1"]
    K -- 예 --> L["다른 timeframe 이력이 R 이상인지 (기존), paired 쌍 수 (기존)"]
```

### 6.5 preload의 시드 분할 (`seed_and_buffer`)

```mermaid
flowchart TD
    A["ResolvedSeriesSpec.preload_updates(execution_timeframe)"] --> P{"paired인가"}
    P -- 예 --> PX["TypeError, paired는 지금의 쌍 규칙을 쓴다"]
    P -- 아니오 --> B{"실행 timeframe인가"}
    B -- 예 --> K1["k = D - 1"]
    B -- 아니오 --> K2["k = D"]
    K1 --> V{"0 ≤ k ≤ len(candles) 인가"}
    K2 --> V
    V -- 아니오 --> VX["ValueError preload updates must fit inside the preload"]
    V -- 예 --> S{"k = 0 인가"}
    S -- 예 --> S0["seed(받은 목록 그 객체)"]
    S0 --> Z{"warmed_up인가 (한 번 읽음)"}
    Z -- 아니오 --> WX["ValueError did not warm up after required preload"]
    Z -- 예 --> OUT["빈 buffered 반환"]
    S -- 아니오 --> S1["seed(처음 len - k개)"]
    S1 --> L{"남은 update가 있는가"}
    L -- 예 --> U["value = update(다음 봉), check(value)"]
    U --> UF{"check가 통과하는가"}
    UF -- 아니오 --> UX["ValueError emitted a non-finite value 또는 non-numeric value"]
    UF -- 예 --> UW{"warmed_up인가 (update마다 한 번)"}
    UW -- 아니오 --> WX
    UW -- 예 --> UB["(봉, 값)을 buffered에 추가"] --> L
    L -- 아니오 --> OUT2["buffered 반환 (k개)"]
```

### 6.6 Engine preload 뒤와 판단 봉의 값, Evidence 행

```mermaid
flowchart TD
    A["preload: seed_and_buffer의 결과"] --> B{"다른 timeframe인가"}
    B -- 예 --> B1["마지막 값이 현재 값과 source candle (기존 규칙)"]
    B -- 아니오 --> B2["현재 값 없음, 첫 판단 봉에서 생김 (기존 규칙)"]
    B1 --> C{"D ≥ 2 인가"}
    B2 --> C
    C -- 예 --> C1["창.extend, buffered마다 is_warmup 1 행"]
    C -- 아니오 --> C2["창 없음, 행 없음"]
    D["_update_indicators: 원천 봉에서 key에 값 하나"] --> E["_indicator_values와 source candle 갱신 (기존)"]
    E --> F{"key가 창을 갖는가"}
    F -- 예 --> F1["창.append(마감, 값), 이번 판단 목록에 추가"]
    F -- 아니오 --> G
    F1 --> G{"모든 흐름의 원천 봉과 paired를 다 돌았는가"}
    G -- 아니오 --> D
    G -- 예 --> H{"이번 판단에 값이 둘 이상 들어간 창 key가 있는가"}
    H -- 예 --> H1["마지막을 뺀 값마다 is_warmup 1 행 (D보다 많으면 밀려난 값 포함)"]
    H -- 아니오 --> I
    H1 --> I["spec마다 현재 값과 source candle 확인 (기존)"]
    I --> I2{"둘 다 있는가"}
    I2 -- 아니오 --> IX["ValueError series has no finalized value"]
    I2 -- 예 --> J["spec마다 is_warmup 0 행 한 줄, _indicator_values를 spec 순서로 다시 만듦 (기존)"]
```

### 6.7 창의 추가와 전략 입력의 조립 (`SeriesHistoryWindows`)

```mermaid
flowchart TD
    A["append(key, source_close, value)"] --> B{"key가 창을 갖는가"}
    B -- 아니오 --> BN["아무 일도 없음"]
    B -- 예 --> C{"창이 비었거나 source_close가 마지막 원소보다 늦은가"}
    C -- 아니오 --> CX["RuntimeError received a bar that does not follow its last bar"]
    C -- 예 --> D["deque에 추가 (maxlen D)"]
    E["strategy_indicators(current)"] --> F["result = dict(current)"]
    F --> G{"창을 가진 key가 남았는가"}
    G -- 아니오 --> R["result 반환 (창이 없으면 지금의 dict(...)와 같고 key 순서도 같음)"]
    G -- 예 --> H{"len(창) = D 이고 key가 current에 있고 창의 마지막 값 is current[key] 인가"}
    H -- 아니오 --> HX["RuntimeError series history window is out of step with its current value"]
    H -- 예 --> I["result[key] = 값들의 tuple, dict 원소는 복사"] --> G
```

### 6.8 값의 받아들임 (`check_series_value`와 검사의 선택)

```mermaid
flowchart TD
    A["새 값 하나와 그 spec"] --> P{"어느 경로이고 D는 얼마인가"}
    P -- Engine, 모든 D --> C["check_series_value(value, identifier, undefined_outputs)"]
    P -- signal, D ≥ 2 --> C
    P -- signal, D = 1 --> S["지금의 signal 검사: 비유한 값은 모두 거부"]
    S --> SX{"모두 유한한 수인가"}
    SX -- 아니오 --> SXX["ValueError emitted a non-finite value"]
    SX -- 예 --> OK["받아들임"]
    C --> N{"출력마다 bool이 아닌 수인가"}
    N -- 아니오 --> NX["ValueError emitted a non-numeric value"]
    N -- 예 --> F{"유한한가"}
    F -- 예 --> OK
    F -- 아니오 --> U{"그 출력 이름이 undefined_outputs에 있는가 (스칼라는 이름이 없다)"}
    U -- 예 --> OK2["받아들임. Evidence에는 null, 해독은 NaN"]
    U -- 아니오 --> FX["ValueError emitted a non-finite value"]
```

### 6.9 signal 생성의 받아들임, poll과 rewarm의 복구

```mermaid
flowchart TD
    A["start: 해석된 spec마다"] --> B{"D ≥ 2 인가"}
    B -- 아니오 --> OK["지금처럼 진행"]
    B -- 예 --> C{"spec.timeframe 문자열이 실행 timeframe과 같은가"}
    C -- 아니오 --> CX["ValueError signal generation passes a history window only for series on the run timeframe"]
    C -- 예 --> D["self._confirmed (R봉), k = D - 1, 창.extend"]
    D --> OK
    P["poll"] --> Q{"_window_recovery가 있는가 (_config 확인보다 먼저)"}
    Q -- 예 --> QX["SignalStateRecoveryRequired must be rewarmed before it can poll again"]
    Q -- 아니오 --> Q1{"_config가 있는가 (기존)"}
    Q1 -- 아니오 --> Q1X["RuntimeError signal generation session is not started (기존)"]
    Q1 -- 예 --> Q3{"_last_close가 있는가 (기존)"}
    Q3 -- 아니오 --> Q3X["RuntimeError signal generation session has no processed candle (기존)"]
    Q3 -- 예 --> R{"새 봉이 있는가"}
    R -- 아니오 --> RN["판단 없이 반환, 공백 보고는 결과에 담김 (기존)"]
    R -- 예 --> S{"공백 보고가 있거나 새 봉이 둘 이상인가"}
    S -- 예 --> SX["SignalStateRecoveryRequired (기존)"]
    S -- 아니오 --> T{"창을 가진 세션인가"}
    T -- 예 --> T1["_window_recovery = 설정"]
    T -- 아니오 --> PR
    T1 --> PR["_process: 붙임, 다른 흐름 전진, 갱신과 검사, 창 추가와 조립, analyze"]
    PR --> TE{"_last_close를 옮기기 전에 실패했는가"}
    TE -- "예, 창을 가진 세션" --> TEX["예외, 표시가 남음. runner가 signal_poll_failed 기록"]
    TE -- "예, 창이 없는 세션" --> TEY["예외. runner가 signal_poll_failed 기록 (기존)"]
    TE -- 아니오 --> TL["_last_close = 봉 마감, _window_recovery = None"]
    TL --> TF{"결과 검사, _materialize_decision, 시각 검사, _persisted_signal, 저장, 발행이 실패했는가"}
    TF -- 예 --> TFX["예외, 표시 없음. runner가 signal_poll_failed 기록 (기존)"]
    TF -- 아니오 --> TOK["결과 반환 (기존)"]
    TEX -- "다음 poll: Q에서 QX, 다시 rewarm" --> P
    TEY -- "다음 poll: R과 S의 기존 검사, 새 봉 하나면 같은 봉을 다시 처리 (기존, 0.1절 5)" --> P
    TFX -- "다음 poll: Q, Q1, Q3을 지나 R과 S의 기존 검사, S가 예이면 SX로 다시 rewarm" --> P
    QX --> RW["runner가 rewarm"]
    SX --> RW
    RW --> W1{"_window_recovery가 있는가"}
    W1 -- 예 --> W2["설정 = _window_recovery"]
    W1 -- 아니오 --> W3["설정 = _require_config() (기존)"]
    W2 --> W4{"표시가 있었거나 창을 가진 세션인가"}
    W3 --> W4
    W4 -- 예 --> W5["지금의 초기화, 창 비움, _window_recovery = 설정"]
    W4 -- 아니오 --> W6["지금의 초기화, 창 비움, _window_recovery = None (기존과 같음)"]
    W5 --> ST["start(설정, decision_time)"]
    W6 --> ST
    ST --> W7{"start가 어디에서 실패했는가"}
    W7 -- 실패 없음 --> W9["결과 반환. 창을 가진 세션의 표시는 _process가 지움"]
    W7 -- "_config를 두기 전: 설정 확인, 이력 읽기, 실행 흐름 이력 부족" --> WA{"표시가 있는가"}
    W7 -- "_config를 둔 뒤 _last_close 전: 시드, 다른 timeframe 이력, 검사, 창, analyze" --> WB{"표시가 있는가"}
    W7 -- "_last_close 뒤: 결과 검사, _materialize_decision, 시각 검사, _persisted_signal, 저장, 발행" --> WC["예외, runner가 signal_rewarm_failed 기록. 표시는 _process가 지웠고 _config와 _last_close가 있음 (두 세션 모두, 기존과 같음)"]
    WA -- 예 --> W8["예외, 표시가 남음. runner가 signal_rewarm_failed 기록"]
    WA -- 아니오 --> W11["예외, runner가 signal_rewarm_failed 기록 (기존, 0.1절 7)"]
    WB -- 예 --> W8
    WB -- 아니오 --> W12["예외, runner가 signal_rewarm_failed 기록 (기존, 0.1절 7)"]
    WC -- "다음 poll: Q, Q1, Q3을 지나 R과 S의 기존 검사. 새 봉 없음은 RN, 하나는 처리, S가 예이면 SX로 다시 rewarm" --> P
    W8 -- "다음 poll: Q에서 QX, 다시 rewarm" --> P
    W11 -- "다음 poll: Q1X (기존)" --> P
    W12 -- "다음 poll: Q3X (기존)" --> P
```

### 6.10 등록 행 비교 (`catalog_declaration_mismatch`)

```mermaid
flowchart TD
    A["catalog_declaration_mismatch(행, metadata)"] --> B{"min_history, supported_timeframes가 같은가 (기존)"}
    B -- 아니오 --> BX["min_history 또는 supported_timeframes 불일치 문구 (기존)"]
    B -- 예 --> C{"행에 required_indicators_json이 있는가"}
    C -- 아니오 --> N["None"]
    C -- 예 --> D{"행의 선언을 identity로 읽을 수 있는가"}
    D -- 아니오 --> DX["catalog required_indicators are malformed"]
    D -- 예 --> E{"코드 선언을 identity로 읽을 수 있는가"}
    E -- 아니오 --> EX["Adaptee required_indicators are malformed"]
    E -- 예 --> F["양쪽 모두 (name, 정렬한 params 항목, timeframe)을 list에 모아 == 로 찾고 hash하지 않음. identity별 최대 D, 없으면 1"]
    F --> G{"정렬한 두 목록이 같은가"}
    G -- 아니오 --> GX["catalog required_indicators do not match the Adaptee"]
    G -- 예 --> N
    B -.->|"비교 중 (Exception, SystemExit), 변경"| CX["catalog and Adaptee declarations cannot be compared (신규, 바깥 try)"]
    GX -.->|"문구를 만드는 중 (Exception, SystemExit), 변경"| CX
    DX --> LG["_malformed: WARNING log에 id, 문구, _error_class_name(error)만 적음, exc_info 없음 (변경)"]
    EX --> LG
    CX --> LG
    LG --> T{"_error_text: str.__str__(str(error))가 성공하는가 (신규)"}
    T -- 예 --> TM["problem: 예외 문구(기본 str)"]
    T -- "아니오, (Exception, SystemExit) 모두 (변경)" --> TN["problem: _error_class_name(error) = str.__str__(type(error).__name__), 기본 str"]
```

D와 E의 "읽을 수 있는가"는 `TypeError`와 `ValueError`만이 아니라 읽거나 비교하는 동안의 모든 `Exception`과
`SystemExit`을 "아니오"로 본다(2.1절의 code block). `_error_text`가 `SystemExit`도 잡고 결과를 기본 `str`로 바꾸는
것과 `_malformed`의 log가 `exc_info` 없이 예외 클래스 이름만 적는 것은 2026-12-22의 변경이다. 실패한 예외를 평가하는
것은 T의 `str(error)` 한 번뿐이다. 예외 클래스 이름은 log와 TN 모두 `_error_class_name`으로 기본 `str`로 바꾼 것이므로,
이름이 `str`의 하위 클래스여도 그 method는 불리지 않고 TM과 TN 어느 쪽이든 돌려주는 문구는 정확히 `str`이다.

### 6.11 작성 도구의 depth 규칙 (`history_window_refusal`)

```mermaid
flowchart TD
    A["단계 2 또는 scaffold: 선언 하나"] --> B{"형식이 맞는 지원 timeframe마다 해석되는가"}
    B -- 아니오 --> BX["단계 2: series-unregistered, scaffold: ValueError does not resolve at (기존)"]
    B -- 예 --> C{"D ≥ 2 인가"}
    C -- 아니오 --> OK["통과"]
    C -- 예 --> D{"선언 timeframe이 strategy이거나 적지 않았는가"}
    D -- 예 --> OK
    D -- 아니오 --> DX["단계 2: series-history-unsupported, scaffold: ValueError, 파일을 쓰기 전"]
```

### 6.12 전략의 읽기

```mermaid
flowchart TD
    A["StrategyBase.series 또는 series_history(inputs, name, params, timeframe)"] --> B["timeframe이 None 또는 strategy면 실행 timeframe, 아니면 그 값. series_key_of (기존)"]
    B --> C{"inputs.indicators에 key가 있는가"}
    C -- 아니오 --> CX["KeyError declare it in required_indicators (기존)"]
    C -- 예 --> D{"어느 함수인가"}
    D -- series --> E{"값이 tuple인가"}
    E -- 예 --> E1["마지막 원소 반환"]
    E -- 아니오 --> E2["값 반환 (기존)"]
    D -- series_history --> F{"값이 tuple인가"}
    F -- 예 --> F1["tuple 반환"]
    F -- 아니오 --> FX["TypeError declare history_depth above 1"]
```

### 6.13 문서 07 리테스트의 시험용 읽기

```mermaid
flowchart TD
    A["판단 봉 t, 밴드 창 B (길이 D), c = candles[-D:]"] --> DIR{"방향"}
    DIR -- 롱 --> L1{"판단 봉 종가가 U보다 높고 양봉인가"}
    L1 -- 아니오 --> N1["진입 없음: 재돌파 없음"]
    L1 -- 예 --> L2{"1 ≤ i ≤ D-2 인 cross(i)가 있는가"}
    L2 -- 아니오 --> N2["진입 없음: 돌파가 창 밖이거나 없음 (표현하지 못하는 부분)"]
    L2 -- 예 --> L3["가장 늦은 cross의 첨자 i"]
    L3 --> L4{"i 와 D-1 사이에서 support(j)가 min_tests번 이상인가"}
    L4 -- 아니오 --> N3["진입 없음: 지지 부족"]
    L4 -- 예 --> EL["ENTER_LONG"]
    DIR -- 숏 --> S1{"판단 봉 종가가 L보다 낮고 음봉인가"}
    S1 -- 아니오 --> M1["진입 없음: 재하향 없음"]
    S1 -- 예 --> S2{"1 ≤ i ≤ D-2 인 reach(i)가 있는가"}
    S2 -- 아니오 --> M2["진입 없음: 도달이 창 밖이거나 없음"]
    S2 -- 예 --> S3["가장 늦은 reach의 첨자 i"]
    S3 --> S4{"i 와 D-1 사이에서 resist(j)가 min_tests번 이상인가"}
    S4 -- 아니오 --> M3["진입 없음: 저항 부족"]
    S4 -- 예 --> ES["ENTER_SHORT"]
```

### 6.14 공통 검사의 입력 조립과 값 모양 (`test_strategy_contract_suite.py`의 `_strategy_series`, `_assert_series_shapes`)

시험 코드의 결정이다. `_market`(changed), `check_declared_versus_accessed`(changed),
`check_declared_series_are_registered`(changed), `_strategy_series`(new), `_with_policy_placeholders`(new),
`_assert_series_shapes`(new), `_policy_keys`(existing)를 그린다.

```mermaid
flowchart TD
    A["_market 또는 check_declared_versus_accessed: 경우의 step 하나, 정책 mode 하나 또는 없음"] --> B["extra = mode가 있으면 _policy_keys(cls, mode, timeframe), 없으면 빈 dict (기존)"]
    B --> C["_strategy_series(cls, inputs, timeframe, extra)"]
    C --> D["_with_policy_placeholders(inputs.indicators(cls, timeframe), extra): 경우의 값에서 시작"]
    D --> E{"extra의 key가 남았는가"}
    E -- 예 --> F{"그 key가 series에 있는가 (전략도 선언한 key)"}
    F -- 예 --> F1["경우의 값을 그대로 둔다 (전략의 값이 이긴다)"] --> E
    F -- 아니오 --> F2["series[key] = 정책 자리값 2.0"] --> E
    E -- 아니오 --> G["_assert_series_shapes(cls, series, timeframe)"]
    H["check_declared_series_are_registered: step과 timeframe마다 inputs.indicators(cls, timeframe)"] --> H1{"key 집합이 선언 key 집합과 같은가 (기존)"}
    H1 -- 아니오 --> H1X["AssertionError the scenario must carry exactly the declared series (기존)"]
    H1 -- 예 --> G
    G --> I{"mapping에 있는 선언 key가 남았는가 (선언하지 않은 key와 빠진 선언 key는 보지 않음)"}
    I -- 아니오 --> OK["통과. 행의 확인이면 다음 step으로, _strategy_series 경로면 series를 돌려주고 analyze가 받는다 (tracer 경로는 AccessTracer로 감싼다)"]
    I -- 예 --> J["유효 깊이 = 그 key를 낸 전략 선언들의 가장 큰 history_depth, 없으면 1"]
    J --> K{"유효 깊이 ≥ 2 인가"}
    K -- 예 --> K1{"값이 길이 = 유효 깊이인 tuple인가"}
    K1 -- 아니오 --> KX["AssertionError: key, 유효 깊이, 받은 모양"]
    K1 -- 예 --> I
    K -- 아니오 --> K2{"값이 tuple이 아닌가"}
    K2 -- 아니오 --> KX
    K2 -- 예 --> I
```

### 6.15 목록 행 하나의 결정 (`_database_option`, `_code_option`, 신규 경계)

```mermaid
flowchart TD
    A0["strategy_id와 source를 정함 (경계 밖, 코드 경로의 id는 discovery가 바꾼 기본 str)"] --> A["경계 시작: try"]
    A --> G{"registry get이 클래스를 주는가"}
    G -- "KeyError, 카탈로그 경로" --> N0["클래스 없음 (기존)"]
    G -- 예 --> R1{"_read_declaration: get_metadata, get_parameter_schema, _parameter_defaults, _money_management_options가 성공하는가"}
    G -- "카탈로그 경로의 다른 예외, 또는 코드 경로의 모든 예외 (KeyError 포함)" --> F
    N0 --> C
    R1 -- 예 --> C
    R1 -- "아니오 (선언 읽기의 실패)" --> R1L{"기존 처리기의 log 호출 (exc_info 있음)이 돌아오는가"}
    R1L -- 예 --> R1X["read_failed True (기존). 이후 행은 main과 같음: 코드 경로 allowlist_only, 카탈로그 경로 identity_mismatch 또는 declaration_read_failed (작업 세션의 해석, 2026-12-22 관리자 확인, 2.1절)"]
    R1L -- "아니오 (예: __notes__ 순회의 SystemExit)" --> F
    R1X --> C
    R1 -- "_read_declaration의 처리기 밖에서 예외" --> F
    C{"reconcile_strategy_entry가 돌아오는가"} -- 예 --> D{"_database_row 또는 _code_row가 StrategyOption을 만드는가"}
    C -- "아니오 (Exception, SystemExit)" --> F
    D -- 예 --> P{"_plain_option: model_dump_json의 문자열을 model_validate_json이 다시 읽는가"}
    D -- "아니오 (검증 오류, VERSION이나 profile 읽기 예외, [3], 1.5 등)" --> F
    P -- 예 --> OK["그 행, 사유는 대조가 정한 것 (None, catalog_only, declaration_mismatch, allowlist_only, declaration_read_failed 등)"]
    P -- "아니오 (surrogate, object(), 너무 깊은 중첩, 카탈로그 경로의 실행할 수 있는 행에서 inf인 envelope_tolerance 등)" --> F
    F["경계의 처리기: ERROR log에 id와 _error_class_name(error)만(둘 다 기본 str), exc_info 없음, 실패한 객체와 그 클래스 이름의 method를 부르지 않음"] --> U["_unlisted_option: 최소 행, runnable False, declaration_read_failed"]
    OK --> Z["다음 행"]
    U --> Z
    X["KeyboardInterrupt, 요청 취소와 process 제어 신호, 돌아오지 않는 코드, process 상태를 망가뜨리는 코드, metaclass로 __name__ 읽기 자체를 바꾼 예외 클래스, __class__로 isinstance를 속이는 id"] -.-> XX["범위 밖, 경계가 가두지 않음"]
```

---

## 7. 시험 계획

시험 파일과 경로는 다음과 같다. 표에는 파일 이름만 적는다.

- `test_engine_and_harness.py`, `test_run_config.py`, `test_strategy_contract_engine_layer.py`, `test_synthetic_dry_run.py`:
  `services/backtest-service/tests/` 아래
- `test_signal_generation.py`: `services/signal-service/tests/test_signal_generation.py`
- `test_core_lib_capabilities.py`, `test_series_resolution.py`, `test_series_history.py`(신규), `test_strategy_base.py`,
  `test_strategy_manager.py`, `test_no_reduplication.py`, `test_money_management.py`: `services/core-lib/tests/` 아래
- `test_scaffold.py`, `test_author_check_stages.py`, `test_trading_plugins_capabilities.py`, `test_strategy_contract_suite.py`,
  `test_discovery.py`: `services/trading-plugins/tests/` 아래
- `test_strategy_runnability.py`: `services/web-api/tests/test_strategy_runnability.py`

**시험 전용 전략의 공통 조건.** Engine과 signal-service의 시험 전용 전략은 실제 `AdapterManager`의 `create`와
`create_runtime`을 거쳐 붙으므로, manager가 받아들이는 선언이어야 한다(0.2절).

- **metadata.** `StrategyMetadata`의 필수 필드 넷(`required_indicators`, 1 이상의 `min_history`, 실행 timeframe을
  담은 `supported_timeframes`, 검사를 통과하는 `StrategyProfile`)을 적는다. 기존 fixture처럼 Engine 시험은
  `_Strategy.get_metadata()`, signal 시험은 기존 `_ProbeStrategy`의 metadata에서 시작해 아래 항목만 바꾼다.
- **시험 catalog 행.** `strategy_id`, 그 class의 `class_name`과 `module_path`, `is_active` True, `is_deprecated` False를
  적는다. `required_indicators_json`, `min_history`, `supported_timeframes`는 적지 않는다. 적는 시험(5.6절의 등록 행
  시험)은 `history_depth`까지 선언과 같은 값을 적는다.
- **결정 형식과 자금관리(기본).** 따로 적지 않은 시험 전용 전략은 자금관리를 선언하지 않고(`MoneyManagementSupport()`)
  결정 형식은 기본값(`StrategyDecisionContract.TRADING_SIGNAL`)이며, HOLD로 `None`을 돌려준다. 옛 `TradingSignal`을
  내는 전략도 이 기본을 쓴다. 지원 목록이 비었으므로 `create_runtime`은 결정 형식을 보기 전에 정책 없이 돌아온다.
- **manual을 붙이는 전략.** `decision_contract=StrategyDecisionContract.DECISION_INTENT`와
  `MoneyManagementSupport(supported=("manual",), default="manual", supports_external_stop=True,
  supports_external_take_profit=True)`을 함께 선언하고, 매 판단에 `DecisionIntent`를 돌려준다. 두 external 자리는
  manual이 손절가와 목표가를 모두 정하므로 규범 문서가 요구하는 값이다(0.2절). `create_runtime`은 이 둘을 읽지
  않으므로 빠뜨려도 시험은 돌지만 규범을 어긴 fixture가 된다(10절 14). `supports_signal_exit`와
  `supports_pyramiding`은 기본값 False로 둔다. 이 전략들은 `EXIT`을 내지 않고 포지션에 더 얹지 않으며, manual의
  `requires_signal_exit`가 False라 `create_runtime`이 `supports_signal_exit`를 요구하지 않는다. `DecisionIntent`는
  일곱 필드를 모두 채운다. 판단 봉의 `symbol`, 그 마감 시각(`timestamp`), 그 종가의 `float`(`reference_price`, HOLD도
  같다), `confidence` 1.0, 비지 않은 `reason`, `metadata` `{}`이며 공통 검사의 `_fault_decision`과 같은 방식이다(0.2절).
  HOLD는 `DecisionAction.HOLD`, 진입은 `ENTER_LONG` 또는 `ENTER_SHORT`다. 결정 형식을 적지 않고 지원 목록만 적으면
  두 경로 모두 `create_runtime`이 정책을 붙이기 전에 "declares TradingSignal and cannot attach money management"
  `ValueError`를 낸다. 진입을 내는 전략은 manual을 붙인다. 정책이 없는 Engine 실행은 `DecisionIntent`의 ENTER에서
  "strategy entry requires a money-management policy"로 멈추기 때문이다.

**probe 기준표.** 창의 정렬, 시드 분할, 다시 계산하지 않음을 독립적으로 확인하려고 두 서비스의 시험이 같은 시험
전용 series를 쓴다. `HISTORY_PROBE`(W = 3, 한 종목)의 상태는 `seed(candles)`에서 `seen = len(candles)`, `update(c)`에서
`seen += 1`로 하고 `{"close": c.close, "seen": float(seen)}`를 돌려주며, `seen ≥ 3`이면 데워졌다. 이 probe는 시험의
registry(기존 `_paired_registry`처럼 기본 spec에 더한 registry)에만 있다. 1시간봉 `close = 100 + index`, 시가는
종가, 고가는 종가 + 1, 저가는 종가 − 1이고 index 0이 2026-01-01T00:00Z에 열린다. 전략 `min_history`는 1이고
위의 기본 조건을 따른다(자금관리 없음, 결정 형식 기본값, 언제나 `None`). 그래서 signal `start`가 `manual` mode를
넘겨도 `create_runtime`이 정책 없이 돌아오고(0.2절), backtest도 정책이 없다. 정의 P의 P2에서 signal 생성이
해석하는 series는 전략 선언만이고, backtest는 `auto`(또는 실행 timeframe에 더하지 않는 `explicit`)로 실행할 때 P2를
지킨다. P3은 성립한다. 아래 기준표의 backtest는 따로 적지 않으면 `auto`다.
backtest의 시작은 index 10의 여는 시각, signal의 `start`는 index 10의 마감 시각이다. D = 4이면 R = 6이고, 시드는
index 4–6(seen 3), 이어서 index 7–9를 `update`한다. 기대값은 손으로 적는다.

| 판단 봉 | 창의 `close` | 창의 `seen` |
|---|---|---|
| index 10 | 107, 108, 109, 110 | 4, 5, 6, 7 |
| index 11 | 108, 109, 110, 111 | 5, 6, 7, 8 |
| index 12 | 109, 110, 111, 112 | 6, 7, 8, 9 |

`close`는 정렬과 한 봉 밀림을, `seen`은 시드 길이와 다시 시드하는 구현을 잡는다. 4시간 probe(4시간봉
`close = 200 + index`)와 공백 경로의 기대값도 같은 방식으로 각 시험에 손으로 적는다.

**manual 기준표.** signal 생성이 실제로 붙이는 manual 정책과의 일치를 확인하려고, 같은 경로와 probe D 4에 위 공통
조건의 "manual을 붙이는 전략"을 그대로 따르는(결정 형식 `DECISION_INTENT`, manual 지원과 두 external 자리, 일곱 필드를
채운 `DecisionIntent`) probe 전략을 쓰며, 이 전략은 언제나 HOLD를 낸다. 결정 형식을 빠뜨리면 기본값
`TradingSignal` 때문에 두 경로 모두 manual을 붙이기 전에 거부된다(0.2절). signal `start`는 지금처럼 `manual` mode로
runtime을 만들고, backtest는 `RunConfig.money_management`의 기본값(manual)과 `indicator_mode`의 기본값(`auto`)으로
실행한다(P2와 P3이 성립한다). 두 경로 모두 실제 `ManualMoneyManagement`가 붙어 실행 timeframe의 `ATR(period=14)`
(W 14, 고가와 저가 덕에 유한하다)가 선택에 더해지고 정책 요구가 14이므로 R = max(1, 6, 14, 14) = 14다. probe는
R − 3 = 11봉으로 시드하고 세 봉을 `update`한다. backtest의 시작은 index 35의 여는 시각, signal의 `start`는 index
35의 마감 시각이다.

| 판단 봉 | 창의 `close` | 창의 `seen` |
|---|---|---|
| index 35 | 132, 133, 134, 135 | 12, 13, 14, 15 |
| index 36 | 133, 134, 135, 136 | 13, 14, 15, 16 |

| 경로 또는 가지 | 시험 | 기대 결과 |
|---|---|---|
| 6.1절 전체, 5.1절의 형식 거부 넷 | 신규 `test_series_resolution.py::test_a_history_depth_declaration_is_checked_with_the_descriptor` | 필수 key가 없는 `{"params": {}, "history_depth": 2}`와 모르는 key를 더한 선언은 key 집합 `ValueError`. `history_depth`가 있어도 빈 name, mapping이 아닌 params, `"2x"` timeframe은 기존 문구. `True`, `2.0`, `"2"`는 `TypeError`, 0과 101은 `ValueError`, 1과 100은 통과. 없으면 `series_history_depth`가 1, 있으면 그 int |
| 6.1절, key 집합 문구의 호환 | 기존 `test_series_resolution.py` 317행의 단언, 기존 `test_engine_and_harness.py` 7631–7635행의 단언 | 고치지 않고 통과. 새 문구가 기존 정규식과 맞는다 |
| 2.10절, 능력 값. 6.2절, 짧은 timeframe과 같은 길이의 다른 표기 | 신규 `test_core_lib_capabilities.py::test_history_depth_is_bounded_and_refused_on_a_shorter_timeframe` | `capability("series.history_depth").value`가 `MAX_SERIES_HISTORY_DEPTH`(100)이고 그 값이 받아들이는 최댓값. 1시간 실행에서 15분 series의 D 2는 `ValueError`, D 1은 지금처럼 해석. `60m`의 D 2는 해석되고 timeframe이 `60m` |
| 6.2절, 최대 D로 합치기와 timeframe별 분리 | 신규 `test_series_resolution.py::test_duplicate_declarations_keep_the_deepest_history` | 같은 series의 D 3과 D 5, 정책의 D 1이 spec 하나로 합쳐지고 D는 5, 목록 순서는 D 없는 같은 호출과 같다. EMA 9의 `strategy` D 3과 `4h` D 2는 따로 남고 각자의 D를 갖는다 |
| 6.2절, paired 거부. `ResolvedSeriesSpec` 생성 검사 | 신규 `test_series_resolution.py::test_a_paired_series_refuses_a_history_depth` | `BETA` D 2는 "two symbols" `ValueError`, D 1은 지금처럼 해석. `ResolvedSeriesSpec(beta, "1h", 2)`는 `ValueError`, `ResolvedSeriesSpec(ema, "1h", 0)`과 101은 `ValueError`. 두 인자 생성은 spec을 읽지 않는다(spec 속성 접근을 세는 가짜로 확인) |
| 6.2절, 미등록 이름과 조합 | 신규 `test_series_resolution.py::test_unknown_names_and_parameters_fail_the_same_way_with_a_depth` | 모르는 이름 D 3은 "either registry" `KeyError`, 알려진 이름의 미등록 params D 3은 "indicator is not registered" `KeyError`(auto와 all 모두). 미등록 params D 1은 all에서 지금처럼 통과 |
| 6.3절 전체 | 신규 `test_series_resolution.py::test_every_mode_must_compute_a_series_declared_with_a_depth` | auto: 창 key가 D를 가짐. all: 실행 timeframe 지표에 D가 붙고, D 2인 패턴(`pat_engulfing`)은 선택되어 D를 가지며, `EMA@4h` D 3은 "indicator mode all does not compute" `ValueError`. explicit: 목록에 그 series가 있으면 D가 붙고 없으면 같은 `ValueError`. explicit 항목에 `history_depth` 1 또는 3이 있으면 "explicit series selection cannot set history_depth" `ValueError`(모든 mode). mode 문자열 오류는 기존 문구. D 2 이상 선언이 없으면 반환 목록의 원소가 D 없는 같은 호출의 원소와 같다 |
| 1절의 공식 | 신규 `test_series_resolution.py::test_required_bars_and_preload_updates_follow_the_declared_depth` | `required_bars = W + D − 1`. `preload_updates`가 실행 timeframe 한 종목은 D − 1, 다른 timeframe은 D. paired의 `required_bars`는 W이고 `preload_updates`는 `TypeError` |
| 6.5절, k가 0과 1일 때의 호출 | 신규 `test_series_history.py::test_seed_and_buffer_reproduces_the_baseline_calls_for_zero_and_one_update` | 호출을 기록하는 가짜 상태에서 k 0은 `seed(받은 목록과 같은 객체)`, `warmed_up` 한 번. k 1은 `seed(처음 len − 1개)`, `update(마지막)`, `check`, `warmed_up` 한 번. 다른 호출이 없다 |
| 6.5절, k가 2 이상, 검사 실패, 잘못된 k | 신규 `test_series_history.py::test_seed_and_buffer_checks_each_update_and_rejects_a_bad_split` | k 3은 `seed(처음 len − 3개)` 뒤 (`update`, `check`, `warmed_up`) 세 번이고 (봉, 값) 셋을 돌려준다. 둘째 `update`의 `check`가 실패하면 그 예외가 나가고 셋째 `update`는 없다. `update` 뒤 데워지지 않으면 "did not warm up". k 0에서 데워지지 않으면 "did not warm up". k −1과 len + 1은 "must fit" `ValueError` |
| 6.7절, 조립과 복사 | 신규 `test_series_history.py::test_series_history_windows_assemble_a_fresh_tuple_per_call` | 창이 없으면 `dict(current)`와 같고 key 순서도 같다. 창 key는 길이 D tuple, 시간 순서. dict 원소는 새 객체이고 호출마다 새 tuple. 돌려준 dict를 고쳐도 다음 호출이 바뀌지 않는다 |
| 6.7절, 어긋남과 같은 봉 거부 | 신규 `test_series_history.py::test_series_history_windows_refuse_a_window_out_of_step` | 길이가 D가 아닌 창, 값은 같지만 다른 객체인 끝 원소, current에 없는 key는 `RuntimeError` "out of step". 같은 마감 시각이나 이전 시각의 `append`, 마감 시각이 늘지 않는 `extend`는 `RuntimeError` "does not follow". 창이 없는 key의 `append`는 아무 일도 없다 |
| 6.8절, 받아들임 규칙 | 신규 `test_series_history.py::test_check_series_value_is_the_engine_rule` | 유한한 스칼라와 dict는 통과. NaN 스칼라는 "non-finite", bool은 "non-numeric". `undefined_outputs`에 든 출력의 NaN과 무한대는 통과, 다른 출력의 NaN은 "non-finite". 같은 입력에서 `Engine._assert_finite_indicator`가 같은 결과와 문구를 낸다 |
| 6.12절, 읽기 | 신규 `test_strategy_base.py::test_series_reads_the_deciding_value_and_series_history_reads_the_window` | timeframe을 주지 않은 경우, `"strategy"`, `"4h"` 각각에서 tuple이면 `series`가 마지막 원소, `series_history`가 tuple. 값 하나면 `series_history`가 `TypeError`. key가 없으면 둘 다 기존 `KeyError`. 값 하나의 `series`는 기존 시험이 덮는다 |
| 2.4절, 선언하지 않은 실행의 호출 순서(Engine) | 신규 `test_engine_and_harness.py::test_an_undeclared_run_keeps_the_baseline_series_call_trace` | 기존 다중 timeframe fixture(실행 흐름과 4시간 EMA)와 paired fixture를 돌려, 상태의 `seed`(인자 길이와 첫, 끝 봉), `update`(봉), `warmed_up` 읽기, `_assert_finite_indicator` 호출, `INDICATOR_SNAPSHOT`의 (key, `is_warmup`) 순서, 전략이 받은 key 순서를 한 목록으로 기록한다. 손으로 적은 기대 목록과 같다. production 파일을 고치기 전에 쓰고 통과시킨 뒤 고치지 않는다 |
| 2.4절, 선언하지 않은 세션의 호출 순서(signal) | 신규 `test_signal_generation.py::test_an_undeclared_session_keeps_the_baseline_series_call_trace` | 실행 흐름, 다른 timeframe(D 1), paired probe를 가진 세션의 `start`와 poll 둘에서 같은 방식으로 기록한 목록이 손으로 적은 기대 목록과 같다. 같은 순서로 쓴다 |
| 5.2절과 5.3절, 선언하지 않은 실행의 값 모양 | 기존 `test_engine_and_harness.py::test_a_strategy_receives_one_value_per_resolved_series_at_each_bar` (3498행 한 줄과 docstring만 2.10절대로 교체) | 나머지 단언이 고치지 않고 통과 |
| 5.3절과 5.5절, 여섯 입력 key | 기존 `test_engine_and_harness.py::test_engine_passes_exactly_the_six_declared_inputs`, `test_core_lib_capabilities.py::test_a_strategy_is_called_with_market_data_and_its_open_position`, `test_signal_generation.py::test_finalized_candle_uses_core_incremental_state_and_adaptee_contract` | 고치지 않고 통과 |
| 2.6절, 해시 불변(고정값) | 기존 `test_engine_and_harness.py::test_hashed_evidence_content_is_pinned_to_its_schema_version`과 `_EVIDENCE_GOLDEN_HASHES` | 고치지 않고 통과 |
| 2.6절, 해시 불변(D 1과 무선언) | 신규 `test_engine_and_harness.py::test_a_depth_one_declaration_keeps_the_undeclared_evidence_hash` | 같은 fixture를 무선언과 `history_depth: 1`로 돌린 두 실행의 정규화 바이트와 해시가 같다 |
| 2.3절 (a), 5.2절 실행 timeframe preload, 5.3절 창 추가, 6.5절 k = D − 1 | 신규 `test_engine_and_harness.py::test_a_declared_history_depth_passes_earlier_values_aligned_with_candles` | probe D 4. 판단 index 10, 11, 12의 창이 probe 기준표와 같다. 첫 D − 1 판단의 preload 원소는 기준표의 값과, 그 뒤 원소는 이전 판단에서 받은 판단 봉 값과 같다. 창 원소의 `close`가 `candles[-4:]`의 종가와 같다. 마지막 preload 봉의 종가를 바꾸면 그 봉을 담은 원소만 바뀌고, index 12의 종가를 바꾸면 index 11까지의 창은 같다 |
| 6.4절, 전략 warm-up이 이김 | 신규 `test_engine_and_harness.py::test_a_strategy_warmup_larger_than_the_window_keeps_the_window_full` | 전략 `min_history` 20, probe D 4, 시작 index 25. `warmup_candles`가 20이고 첫 판단의 창이 `close` 122–125, `seen` 18–21 |
| 6.4절, 정책 warm-up이 이김(D 2 이상의 spec) | 신규 `test_engine_and_harness.py::test_a_policy_warmup_larger_than_the_window_keeps_the_window_full` | (1) 기존 `test_warmup_counts_are_kept_per_timeframe_and_policy_minimum_wins`의 방식으로 `_warmups_by_stream`을 직접 부른다. 5분 실행, `ResolvedSeriesSpec(ATR 14, "5m", 4)`(required_bars 17), `ResolvedSeriesSpec(EMA 55, "4h", 3)`(57), 정책 요구 ATR 14 `min_history` 50이면 `{5m: 50, 4h: 57}`. ATR의 D를 40으로 바꾸면(53) `{5m: 53, 4h: 57}`. (2) manual 기준표의 전략으로, manager의 `money_management_policies`에서 `"manual"` 항목만 `ManualMoneyManagement`의 시험 전용 하위 클래스(실행 timeframe의 ATR 14 요구의 `min_history`만 30)로 바꾼 probe D 4 실행, `RunConfig`는 기본 manual 그대로, 시작 index 35. `warmup_candles`가 30이고 첫 판단의 창이 `close` 132–135, `seen` 28–31(시드 27봉 뒤 세 번 `update`) |
| 2.7절 3, 정의 P가 성립하는 두 구성과 P2, P3, P4가 하나씩 깨진 실행(문서화한 한계) | 신규 `test_engine_and_harness.py::test_a_window_differs_from_signal_generation_when_a_parity_condition_breaks` | probe D 4. 이 시험의 실행은 모두 1시간 실행이고 정책은 없음이거나 manual(또는 그 하위 클래스)이라 `1d` 요구가 없으므로, `resolved_indicators_json`에 정책 항목이 없고 아래의 "실행 timeframe 항목"은 2.7절 3의 규칙(정책 항목을 뺀 실행 timeframe 항목)과 같다. (P 성립, 정책 없음) probe 기준표의 전략, `auto`, 시작 index 25: `resolved_indicators_json`의 실행 timeframe 항목이 probe 하나, `warmup_candles` 6, `period_start`가 index 25의 여는 시각, 첫 판단의 창이 `close` 122–125, `seen` 4–7이다. 이 값은 signal 시험의 index 25 `start` 기준값과 같다. (P 성립, manual) manual 기준표의 전략, `RunConfig` 기본 manual, 시작 index 35: 실제 `ManualMoneyManagement`가 붙고 `resolved_indicators_json`의 실행 timeframe 항목이 probe와 `ATR(period=14)`, `warmup_candles` 14, 판단 index 35와 36의 창이 manual 기준표와 같다. 이 값은 signal 시험의 manual `start`와 poll 기준값과 같다. (P2가 깨짐, 정책 없음) probe 기준표의 전략에 `indicator_mode` `explicit`, `explicit_indicators`를 probe와 `EMA(period=21)`(둘 다 `history_depth` 없이)로 준 실행, 시작 index 25: `resolved_indicators_json`에 EMA 21이 더 있고 EMA 21의 warm-up 21이 R 6보다 커서 `warmup_candles` 21, 창의 `close`는 같고 `seen` 19–22. (P2만 깨짐, manual) manual 기준표의 전략, `RunConfig` 기본 manual에 `indicator_mode` `explicit`, `explicit_indicators`를 probe, `ATR(period=14)`, `EMA(period=21)`(모두 `history_depth` 없이)로 준 실행, 시작 index 35: 실제 `ManualMoneyManagement`가 붙어 정책 요구(실행 timeframe의 ATR 14, `min_history` 14)가 signal 생성과 같으므로 P3은 성립하고, Engine의 빠진 요구 검사도 통과한다. `resolved_indicators_json`의 실행 timeframe 항목이 probe, `ATR(period=14)`, `EMA(period=21)`로 "P 성립, manual" 실행보다 EMA 21이 더 있고, EMA 21의 warm-up 21이 R 14보다 커서 `warmup_candles` 21, 판단 index 35의 창은 `close` 132–135로 같고 `seen`이 19–22로 manual 기준표의 12–15와 다르다. 같은 구성에서 `explicit_indicators`를 probe와 `ATR(period=14)`만으로 준 실행은 "P 성립, manual" 실행과 `resolved_indicators_json`, `warmup_candles`, 창이 모두 같다(더하지 않는 `explicit`는 P2를 지킨다). (P2만 깨지고 R은 그대로, manual) 같은 구성에서 `explicit_indicators`를 probe, `ATR(period=14)`, `EMA(period=9)`(모두 `history_depth` 없이)로 준 실행, 시작 index 35: `resolved_indicators_json`의 실행 timeframe 항목에 EMA 9가 더 있어 P2는 깨지지만, EMA 9의 warm-up 9가 R 14보다 작아 `warmup_candles` 14이고 판단 index 35의 창은 "P 성립, manual" 실행과 같은 `close` 132–135, `seen` 12–15다(P2의 위반은 R을 통해서만 창 key의 tuple에 닿는다, 2.7절 3). (P3이 깨짐) manual 실행과 같은 `RunConfig`에서 manager의 `money_management_policies`의 `"manual"` 항목만 `ManualMoneyManagement`의 시험 전용 하위 클래스(실행 timeframe의 ATR 14 요구의 `min_history`만 30)로 바꾼 실행, 시작 index 35: 선택 집합과 `resolved_indicators_json`은 manual 실행과 같고 `warmup_candles` 30, 판단 index 35의 창은 `close` 132–135로 같고 `seen`이 28–31로 manual 기준표의 12–15와 다르다. (P4가 깨짐) probe 기준표의 전략, `auto`, 시작 index 20: `warmup_candles`는 6으로 같고 `period_start`가 index 20의 여는 시각이며, 판단 index 25의 창은 `close` 122–125, `seen` 9–12. 모든 실행에서 그 실행의 첫 판단 창 첫 원소의 `seen`에서 1을 뺀 시드 길이가 Evidence만으로 계산한 `warmup_candles − (D − 1)`과 같다(적은 차례로 3, 11, 18, 18, 11, 11, 27, 3) |
| 2.7절 3, P2의 Evidence 확인에서 빼는 정책 항목의 자리 | 기존 `test_engine_and_harness.py::test_vessel_turtle_uses_only_prior_finalized_daily_n_and_records_plan` | 고치지 않고 통과. turtle 실행의 `resolved_indicators_json`이 해석된 series 항목(EMA 21, EMA 9) 뒤에 `TURTLE_N` 항목 하나로 끝난다. 규범 문서와 verify-strategy skill이 "목록 끝의 정책 `1d` 요구 항목을 뺀다"고 적는 근거가 이 순서다. 같은 시험이 `params_json`의 `_money_management.policy_id`가 `"turtle"`임을 고정하며, 비교가 같을 때 P2의 첫 문장을 확인하는 둘째 확인이 backtest의 정책을 이 값으로 읽는다(그 확인의 `indicator_mode`는 이 이슈가 바꾸지 않는 기존 열이다, `evidence_schema.py` 170–171행). 비교가 같아도 P2가 깨지는 경우(2.7절 3의 turtle 1d 실행에 `explicit`로 `ATR(period=14)`를 더한 실행)는 코드가 아니라 검증자의 절차가 가려내므로 시험이 아니라 규범 문서와 verify-strategy skill의 문장이 덮는다 |
| 2.6절, D가 같은 흐름의 다른 한 종목 series를 다시 시드하고 paired series는 그대로 둠 | 신규 `test_engine_and_harness.py::test_a_declared_depth_reseeds_the_other_series_of_its_stream` | probe, `EMA(period=9)`, 실행 timeframe의 시험 전용 `PAIRED_PROBE`(W 2, 시드 길이를 `samples`로 세는 기존 probe, 참조 종목 봉을 실행 timeframe으로 주는 피드)를 선언한 전략(공통 조건의 기본: 자금관리 없음, 결정 형식 `TradingSignal`. 정책이 붙지 않으므로 ATR 14가 R에 들지 않는다. `RunConfig`는 `reference_symbol`을 적는다)을 probe D 1과 probe D 10으로 같은 경로, 같은 시작(index 25)에서 돌린다. 경로는 종가가 선형이 아닌 것(`close = 100 + index + 5 × (index mod 3)`)을 쓴다. 선형 경로에서는 SMA로 시드한 EMA(`core_lib/indicators/primitives.py`의 `_RecursiveAverageState`)가 시드 길이와 무관하게 같은 값을 내므로 차이를 보일 수 없다. `warmup_candles`가 9와 12다. 두 실행의 EMA 9 첫 판단 봉 값이 다르고, 각각 그 실행의 `warmup_candles`만큼의 마지막 봉으로 시드한 새 EMA 9 상태에 판단 봉을 `update`한 값과 같다. `PAIRED_PROBE`의 첫 판단 봉 `samples`는 두 실행 모두 3이다(맞물린 쌍 2개 가운데 1개로 시드, 마지막 쌍과 판단 봉 쌍을 `update`). 선언하지 않은 실행이 그대로라는 쪽은 호출 순서 시험과 고정 해시가 맡는다 |
| 6.4절, 필요 봉 수와 부족 | 신규 `test_engine_and_harness.py::test_history_depth_extends_the_warmup_of_its_stream` | 실행 흐름의 `warmup_candles`가 W + D − 1(6). 한 봉 모자라면 "insufficient warm-up history: BTCUSDT 1h requires 6, got 5". 4시간 probe D 3에서 4시간 흐름이 한 봉 모자라면 "BTCUSDT 4h requires 5, got 4" |
| 6.4절, bounded 읽기와 재시도 | 신규 `test_engine_and_harness.py::test_a_history_depth_widens_the_bounded_read_and_its_retry` | 경계를 기록하는 bounded 가짜 피드에서 경계가 R = W + D − 1로 계산된 폭이다. 경계 안에 W봉만 있으면 경계를 풀고 다시 읽어 성공하고, 풀어도 모자라면 위와 같은 "insufficient warm-up history" |
| 6.4절, 기존 warm-up 규칙 | 기존 `test_engine_and_harness.py::test_series_are_seeded_from_the_longest_warmup_on_their_stream`, `test_warmup_counts_are_kept_per_timeframe_and_policy_minimum_wins`, `test_indicator_mode_changes_selection_and_longest_history_owns_warmup`, `test_paired_warmups_are_counted_per_symbol_and_timeframe_and_report_short_reference` | 고치지 않고 통과 |
| 2.3절 (b), 5.2절 다른 timeframe preload, 6.5절 k = D, 6.6절 다른 timeframe | 신규 `test_engine_and_harness.py::test_a_longer_timeframe_history_holds_only_closed_bars` | 1시간 실행, 4시간 probe D 3. 첫 판단의 창이 손으로 적은 값(`close` 203, 204, 205, `seen` 3, 4, 5)이다. 4시간봉 마감과 같은 시각의 판단에서만 창이 바뀌고(`close` 204, 205, 206) 그 사이 판단은 직전과 같다. 아직 마감되지 않은 4시간봉의 값을 바꾼 경로는 그 마감 이전 판단의 창이 같고 마감 뒤에만 끝 원소가 다르다. 창 끝의 원천 봉 마감은 언제나 판단 봉 마감 이하 |
| 2.3절 (c), 다시 계산하지 않음 | 신규 `test_engine_and_harness.py::test_an_earlier_value_is_the_value_its_bar_produced` | 위 두 실행에서 원소의 `seen`이 그 봉을 처리할 때의 값(손으로 적은 수)과 같다. 판단마다 더 긴 구간으로 다시 시드하면 `seen`이 달라진다 |
| 6.6절, 실행 흐름의 데이터 공백 | 신규 `test_engine_and_harness.py::test_an_execution_gap_keeps_the_window_aligned_with_candles` | probe D 3, 실행 흐름에서 한 봉이 빠진 경로. 공백 뒤 판단의 창이 `candles[-3:]`의 봉 값과 같고 빠진 봉을 건너뛴다 |
| 6.6절, 한 판단에 D보다 많은 상위 봉 | 신규 `test_engine_and_harness.py::test_more_upper_bars_than_the_depth_close_inside_one_decision` | 4시간 probe D 2, 실행 흐름 공백 안에서 4시간봉 셋이 마감. 공백 뒤 판단의 창이 마지막 둘, 셋 가운데 처음 둘이 `is_warmup` 1 행(창에서 밀려난 값 포함), 마지막은 판단 봉 행 |
| 6.6절과 6.7절, 모양과 깊이가 다른 여러 창 | 신규 `test_engine_and_harness.py::test_several_windowed_series_of_different_shapes_and_depths` | EMA 9 D 3(float), Bollinger(20, 2) D 5(dict), `pat_engulfing` D 2(dict), 선언하지 않은 RSI 14. 각 key가 자기 D의 tuple이고 dict 원소가 복사이며 RSI는 값 하나. key 순서가 spec 순서 |
| 5.3절, 옛 `TradingSignal` 분기 | 신규 `test_engine_and_harness.py::test_a_legacy_trading_signal_strategy_receives_its_window` | 옛 결정 형식의 probe 전략(공통 조건의 기본: 자금관리 없음, 결정 형식 `TradingSignal`)이 D 3의 tuple을 받고, 그 신호는 지금처럼 `_handle_signal`로 간다 |
| 5.3절, `DecisionIntent`의 진입과 정책 입력 | 신규 `test_engine_and_harness.py::test_a_policy_reads_the_deciding_value_of_a_series_the_strategy_reads_as_a_window` | 전략이 ATR 14를 D 3으로 선언하고 공통 조건의 "manual을 붙이는 전략"을 따르며(결정 형식 `DECISION_INTENT`, manual 지원과 두 external 자리, 일곱 필드를 채운 `DecisionIntent`), `RunConfig` 기본 manual로 실제 `ManualMoneyManagement`가 같은 ATR을 요구할 때, 전략이 정한 봉에서 낸 `DecisionIntent`의 ENTER_LONG이 `_managed_signal`로 가고, 진입 계획의 변동성과 `TRADE_FEATURE_SNAPSHOT`이 판단 봉의 ATR 값이며 전략은 길이 3 tuple을 받는다. 해석된 spec은 ATR 14 하나이고 D가 3이다 |
| 5.3절, 창 어긋남과 같은 봉 | 신규 `test_engine_and_harness.py::test_the_engine_stops_when_a_history_window_is_out_of_step` | `_update_indicators`를 감싸 (1) 더 늦은 마감 시각과 함께 다른 객체를 창에 넣으면 `strategy_indicators`가 전략 호출 전에 "out of step", (2) 같은 원천 봉을 한 번 더 넣으면 `append`가 "does not follow". 두 경우 모두 전략이 불리지 않는다 |
| 6.6절, 현재 값 없음 | 신규 `test_engine_and_harness.py::test_a_series_without_a_finalized_value_stops_the_decision` | 현재 값이나 source candle이 없는 key가 있으면 "series ... has no finalized value"(기존 문구) |
| 2.6절, 실행 기록 | 신규 `test_engine_and_harness.py::test_a_declared_history_depth_is_recorded_in_resolved_indicators` | `resolved_indicators_json`의 창 항목에만 `history_depth`가 있다. preload의 `is_warmup` 1 행 수가 D − 1(실행 timeframe) 또는 D(다른 timeframe)이고 시각이 원천 봉의 시각이다. `INDICATOR_DEFINITION.min_history`는 W, `warmup_candles`는 R |
| 2.6절, turtle의 일간 N(문서에만 기록, 새 시험 없음) | 기존 `test_money_management.py::test_turtle_n_uses_only_finalized_candle_values_and_wilder_update`, `test_strategy_contract_engine_layer.py::test_turtle_sized_from_the_last_daily_bar_closed_by_the_decision`, `test_engine_and_harness.py::test_vessel_turtle_uses_only_prior_finalized_daily_n_and_records_plan`, 그리고 이 branch의 `test_engine_and_harness.py::test_history_depth_extends_the_warmup_of_its_stream`(위 6.4절 행)과 `test_series_resolution.py::test_required_bars_and_preload_updates_follow_the_declared_depth`(위 1절의 공식 행) | 고치지 않고 통과한다. 앞의 셋이 N의 식(처음 `n_period`개 true range의 평균에서 시작하는 Wilder 평활)과 판단 봉 마감까지 마감된 일봉의 N만 쓰는 규칙을, 뒤의 둘이 depth가 그 흐름의 필요한 봉 수와 warm-up을 늘리는 것을 고정한다. turtle에는 이 이슈에서 새 type, 호출 흐름, 결정이 없으므로 다이어그램의 경로나 가지가 없고, 읽힌 일봉의 수에 따라 N이 달라질 수 있다는 것은 식에서 바로 나오므로 새 시험을 두지 않는다(2.6절, 11.2.3절) |
| 5.7절, 2.6절의 되만들기, 해독, 불변식 | 신규 `test_engine_and_harness.py::test_history_windows_are_reconstructible_from_indicator_snapshots` | 위 실행들(실행 timeframe, 다른 timeframe, 공백, 여러 창)에서 판단마다 5.7절 규칙으로 만든 창이 전략이 받은 창과 같다. 같은 시각 같은 값 불변식이 성립한다. `_indicator_failures`가 빈 목록이고 감사가 통과한다. `is_warmup` 1 행 하나를 지우면 그 행이 필요한 판단에서 되만들기가 실패하고, 같은 시각에 다른 값의 행을 넣으면 불변식 검사가 실패한다 |
| 6.8절과 2.8절, 정의되지 않은 출력(Engine과 Evidence) | 신규 `test_engine_and_harness.py::test_a_flat_band_is_accepted_in_a_window_and_decoded_from_evidence` | Bollinger D 3, 종가가 20봉 동안 같다가 움직이는 경로. 이전 원소의 `percent_b`가 NaN이고 판단 봉 원소는 유한하다. 실행이 통과하고 Evidence의 그 출력이 `null`, 해독이 NaN, 비교가 같다. 정의되지 않은 출력이 아닌 key에 NaN을 내는 probe는 preload에서 "non-finite"로 멈춘다 |
| 엔진 층 규범 검사 | `test_strategy_contract_engine_layer.py`의 `check_series_timestamps` 조회에 `WHERE is_warmup = 0` 추가 | 배포된 여덟 전략의 결과가 같다(그 행은 모두 0). 깊이를 선언한 전략이 뒤에 표에 들어와도 그룹 계산이 맞다 |
| 3절과 6.13절, Engine 안의 시연 | 신규 `test_engine_and_harness.py::test_the_document_07_retest_rule_is_expressible_within_a_history_depth` | 실행 timeframe `Bollinger Bands`(20, 2.0), D 6, futures. 진입을 내므로 시험 전략은 공통 조건의 "manual을 붙이는 전략"이고(`DECISION_INTENT`, manual 지원과 두 external 자리, 일곱 필드를 채운 `DecisionIntent`), `RunConfig` 기본 manual로 실제 `ManualMoneyManagement`가 붙어 ATR 14가 선택에 더해진다. 포지션이 있는 판단에서는 HOLD를 낸다. 돌파, 지지, 양봉 재돌파가 있는 경로에서 롱 진입이 정확히 그 봉에서 한 번 나고, 도달, 저항, 음봉 재하향이 있는 경로에서 숏 진입이 그 봉에서 한 번 난다. 각 판단을 snapshot 행과 캔들로 따로 계산한 결과와 같다. 지지나 저항이 없는 경로에서는 진입이 없다 |
| 6.13절의 모든 가지와 방향별 최소 D | 신규 `test_engine_and_harness.py::test_the_document_07_retest_predicate_follows_each_direction_s_minimum_depth` | 손으로 쓴 창과 캔들로 방향마다: D 4와 `min_tests` 1의 최소 배치에서 진입, D 3에서는 어떤 배치도 진입 없음, `min_tests` 2에서 지지(저항) 하나는 진입 없음이고 둘(D 5)은 진입, 사건과 지지가 맞아도 재돌파 종가가 밴드를 넘지 않거나 봉 색이 틀리면 진입 없음, 사건이 첨자 0에만 있으면 진입 없음, 사건이 둘이고 뒤 사건 뒤에 지지가 없으면 진입 없음, 뒤 사건 뒤에 지지가 있으면 진입 |
| 5.4절 실행 timeframe, 5.5절 새 봉 하나, 2.7절 3의 정의 P가 성립하는 경우 | 신규 `test_signal_generation.py::test_signal_generation_passes_the_backtest_history_window_on_the_run_timeframe` | probe D 4, probe 기준표와 manual 기준표의 두 fixture(P1, P2, P3, P5가 성립하고, 아래 경우마다 Engine 시험의 시작 시각과 P4가 맞는다). 정책 없음: `start`(index 10 마감)와 poll 둘의 창이 probe 기준표(Engine의 index 10 시작 실행과 같은 값)와 같다. index 25의 마감에서 `start`하면 창이 `close` 122–125, `seen` 4–7이다(위 P 시험의 "P 성립, 정책 없음" 실행과 같은 값). 실행 흐름이 R + 1보다 짧으면 "insufficient finalized history: requires 7, got 6". manual: manual 기준표의 전략을 index 35의 마감에서 `start`하면 runtime에 실제 `ManualMoneyManagement`가 붙고 해석된 spec이 probe와 `ATR(period=14)`이며, `start`와 poll 하나의 창이 manual 기준표(위 P 시험의 "P 성립, manual" 실행과 같은 값)와 같다. 그 세션에서 실행 흐름이 15봉보다 짧으면 "insufficient finalized history: requires 15, got 14". 같은 manual 구성에서 ENTER_LONG을 내는 변형 probe 전략(manual 기준표 전략의 하위 클래스라 결정 형식 `DECISION_INTENT`와 `MoneyManagementSupport`(manual 지원과 두 external 자리)를 그대로 갖고, `analyze`만 공통 조건의 일곱 필드로 만든 `DecisionIntent`의 ENTER_LONG을 낸다)은 `_materialize_decision`의 변동성이 판단 봉의 ATR 14 값이다. 옛 결정 형식 probe(공통 조건의 기본: 자금관리 없음, 결정 형식 `TradingSignal`, 정책 없음)도 tuple을 받는다 |
| 5.5절, 새 봉 없음, 공백, 밀린 봉, 다시 데우기 | 신규 `test_signal_generation.py::test_signal_generation_rebuilds_the_window_after_a_gap_or_backlog` | 새 봉이 없는 poll은 판단 없이 돌아오고 창이 그대로다. 공백 보고가 있어도 새 봉이 없으면 같다. 공백 뒤 새 봉 하나와 밀린 봉 둘은 `SignalStateRecoveryRequired`. 각각 `rewarm` 뒤 창이 그 판단 봉에서 시작한 기준(손으로 적은 값)과 같고 길이 D |
| 5.5절과 6.9절, runner가 이끄는 복구 | 신규 `test_signal_generation.py::test_the_runner_rewarms_a_windowed_session_after_each_recovery_exception` | 가짜 시계와 sleep으로 `SignalPollingRunner.run`을 돌려 공백, 밀린 봉, 실패한 poll 뒤의 표시를 차례로 만든다. 세 경우 모두 runner가 `rewarm`을 부르고, 그 뒤 창이 기준과 같으며 같은 봉이 두 번 없다. 이어서 피드의 `candles`가 한 번 예외를 내는 동안 `rewarm`이 실패하면 runner가 `signal_rewarm_failed`를 기록하고, 다음 poll 주기에 복구 예외를 받아 다시 `rewarm`을 불러 성공한다(`signal_poll_rewarmed`). 그 뒤 창이 그 판단 봉에서 시작한 기준과 같다. 끝으로 `rewarm` 안의 판단 봉에서 신호 저장(`sink.store`)이 한 번 예외를 내면 runner가 `signal_rewarm_failed`를 기록하고, 다음 poll 주기까지 새 봉이 하나면 복구 예외도 `rewarm`도 없이(`gap_rewarmups`가 늘지 않는다) 그 봉을 처리하며, 그 판단의 창이 기준과 같다. 같은 실패 뒤 다음 poll 주기까지 새 봉이 둘 쌓인 경우는 그 poll이 기존 검사에서 "multiple unprocessed candles require indicator state recovery" 복구 예외를 내고, runner가 `rewarm`을 다시 불러(`gap_rewarmups`가 하나 는다) 성공하며(`signal_poll_rewarmed`), 창이 그 판단 봉에서 시작한 기준과 같다 |
| 5.5절과 6.9절, 실패한 poll의 표시 | 신규 `test_signal_generation.py::test_a_failed_poll_cannot_advance_a_window_twice` | 창 세션에서 `analyze`가 한 번 예외를 내면, 다음 poll은 새 봉이 없어도 "must be rewarmed before it can poll again" `SignalStateRecoveryRequired`. `rewarm` 뒤 창이 기준과 같다. 실행 timeframe spec의 검사가 실패한 poll(정의되지 않은 출력이 아닌 출력에 NaN을 낸 probe)과 아래 창 검사 실패도 같은 표시를 남긴다. `_last_close`를 옮긴 뒤 저장이 실패한 poll은 표시를 남기지 않는다. 그 뒤의 poll은 새 봉이 하나면 그 봉을 처리하고, 새 봉이 둘이면 표시의 문구가 아니라 기존 "multiple unprocessed candles" `SignalStateRecoveryRequired`를 낸다. 창이 없는 세션은 기존 `test_live_bollinger_breakout_start_and_poll_paths[retry_after_nan]`가 고치지 않고 통과한다 |
| 6.9절, 실패한 rewarm의 재시도 | 신규 `test_signal_generation.py::test_a_failed_rewarm_of_a_windowed_session_can_be_retried` | probe D 4와 4시간 EMA D 1을 가진 창 세션에서 `analyze`가 한 번 예외를 낸 뒤: (1) `rewarm` 중 실행 흐름 이력 읽기가 `ConnectionError`를 내면 `rewarm`이 그 예외를 내고 `_config`가 비어 있다. 다음 `poll`은 "not started" `RuntimeError`가 아니라 `SignalStateRecoveryRequired`이고, 다음 `rewarm`이 성공해 창이 기준과 같다. (2) `rewarm` 중 4시간 이력 읽기가 실패하면(`_config`는 있고 `_last_close`는 없음) 다음 `poll`이 "has no processed candle"이 아니라 `SignalStateRecoveryRequired`이고, 다음 `rewarm`이 성공한다. (3) `rewarm` 안의 `analyze`가 실패해도 같다. (4) `rewarm` 안의 판단 봉에서 `_last_close`를 옮긴 뒤 신호 저장이 실패하면 `rewarm`이 그 예외를 내지만 `_window_recovery`는 None이고 `_last_close`는 그 판단 봉의 마감이다. 다음 `poll`은 새 봉이 하나면 복구 예외 없이 그 봉을 처리하고 창이 기준과 같다. (5) (4)와 같이 실패한 뒤 다음 poll 경계까지 새 봉이 둘이면 그 `poll`은 기존 "multiple unprocessed candles require indicator state recovery" `SignalStateRecoveryRequired`를 내고, 이어진 `rewarm`이 성공해 창이 그 판단 봉에서 시작한 기준과 같다. 새 봉이 없으면 판단 없이 돌아오고 창이 그대로다. 창이 없는 세션(같은 fixture에서 probe D 1)에서는 지금 동작을 고정한다: (1)의 실패 뒤 다음 `poll`은 "signal generation session is not started" `RuntimeError`, (2)의 실패 뒤는 "signal generation session has no processed candle" `RuntimeError`, (4)의 실패 뒤는 새 봉 하나를 처리하고, (5)의 경우는 같은 "multiple unprocessed candles" 복구 예외를 낸다(0.1절 7의 범위 고정) |
| 6.9절, 다른 timeframe 거부 | 신규 `test_signal_generation.py::test_signal_generation_refuses_a_history_depth_on_another_timeframe` | 1시간 실행에서 4시간 EMA D 2와 `60m` D 2는 signal 전용 문구의 `ValueError`, 15분 D 2는 해석 단계의 짧은 timeframe 문구. 4시간 EMA D 1은 지금처럼 시작 |
| 5.4절, paired 거부 | 신규 `test_signal_generation.py::test_signal_generation_refuses_a_paired_history_depth` | paired probe D 2는 해석 단계의 "two symbols" 문구로 `start`가 실패. D 1은 기존 `test_live_paired_series_matches_backtest_alignment_and_never_reuses_a_reference_bar`가 그대로 통과 |
| 5.4절, 다른 timeframe D 1의 시드 구간 | 신규 `test_signal_generation.py::test_a_longer_timeframe_depth_one_start_keeps_its_seed_slice` | 4시간 EMA D 1의 `start`에서 `seed`가 피드가 경계까지 준 4시간봉 전부에서 마지막을 뺀 목록을, `update`가 마지막 봉을 받는다. 결과 값이 같은 목록 전체의 registry 일괄 계산의 마지막 값과 같다 |
| 5.5절, 서비스 경계의 창 검사 | 신규 `test_signal_generation.py::test_the_signal_window_guard_stops_before_the_strategy` | 결함은 `_process`의 실제 갱신 순서 안, 곧 `append`와 `strategy_indicators` 사이에 넣는다. `_process` 전에 창을 바꾸면 이번 봉의 `append`가 끝 원소를 새 값으로 바꾸거나 시각 검사에서 먼저 멈추므로 쓰지 않는다. `SeriesHistoryWindows.append`를 감싸 probe key에 대해 (1) 한 poll에서 `append`를 건너뛰면 창의 끝이 이전 봉의 값이라 "out of step", (2) 값 대신 같은 내용의 새 dict(`dict(value)`)를 넣으면 끝 원소가 현재 값과 다른 객체라 "out of step", (3) 같은 마감 시각으로 두 번 넣으면 둘째가 "does not follow". 세 경우 모두 전략이 불리지 않고 `_last_close`가 그대로이며 표시가 남는다 |
| 6.8절과 2.8절, 정의되지 않은 출력(signal) | 신규 `test_signal_generation.py::test_a_flat_band_in_a_signal_window_is_accepted_like_the_engine` | Bollinger D 3, 이전 봉의 `percent_b`가 NaN이고 판단 봉 값은 유한한 경로에서 `start`가 성공하고 창의 그 원소가 NaN. `upper`에 NaN을 낸 probe는 D 3에서도 "non-finite". D 1의 기존 거부는 `test_live_bollinger_breakout_start_and_poll_paths`가 고치지 않고 통과 |
| 2.7절, 두 경로가 core-lib의 같은 코드를 부름 | 신규 `test_no_reduplication.py::test_both_paths_build_history_windows_through_core_lib` | `engine.py`와 `service.py`의 구문 트리에 `seed_and_buffer`, `SeriesHistoryWindows`, `check_series_value` 호출, `preload_updates` 호출, `required_bars` 속성 읽기가 모두 있고, 두 파일 어디에도 `deque` 생성이 없다 |
| 5.6절과 6.10절, 유효 D 비교 | 신규 `test_strategy_manager.py::test_catalog_comparison_uses_the_effective_history_depth` | `catalog_declaration_mismatch`: 행에 D가 없고 코드가 4면 "do not match" 문구. 둘 다 4면 None. 행이 1을 적고 코드가 적지 않으면 None. 코드가 같은 series를 3과 5로, 행이 5로 적으면 None. 행 3과 코드 4는 "do not match". 형식이 맞는 불일치 두 경우(행 없음과 4, 3과 4)는 `AdapterManager.create`가 "catalog required_indicators do not match the Adaptee" `ValueError`를 내고 `AdapterManager.reconcile_catalog`가 그 전략에 `DECLARATION_MISMATCH`를 준다. 일치하는 세 경우는 `create`가 성공하고 finding이 없다 |
| 5.6절과 6.10절, params 값을 hash하지 않음 | 신규 `test_strategy_manager.py::test_catalog_comparison_does_not_hash_parameter_values` | 행과 코드가 모두 `{"name": "EMA", "params": {"period": [9]}}`(D 없음)이면 `catalog_declaration_mismatch`가 None, `create`가 성공, `reconcile_catalog`에 finding이 없고, `resolve_series_specs("all", ...)`이 지금처럼 등록된 지표 전부를 돌려준다(변경 전 코드에서도 같은 결과인 것을 시험 작성 때 확인한다). 양쪽이 같은 list params에 `history_depth` 3을 적어도 비교는 None이다. 행 `[9]`와 코드 `[10]`은 "malformed"가 아니라 "do not match" |
| 5.6절과 6.10절, 형식이 틀린 선언 | 신규 `test_strategy_manager.py::test_a_malformed_declared_depth_is_a_declaration_mismatch` | 행의 `history_depth`가 `true`, `"2"`, 0, 101이면 `manager.create`가 "catalog required_indicators are malformed" `ValueError`이고 `reconcile_catalog`는 예외 없이 `DECLARATION_MISMATCH`. 코드 선언이 틀리면 "Adaptee required_indicators are malformed" |
| 2.1절과 6.10절, `_error_text`와 `_malformed`의 log | 신규 `test_strategy_manager.py::test_a_declaration_error_whose_text_raises_system_exit_is_a_mismatch` | 시험 전용 `BrokenErrorText(SystemExit)`는 `__str__`, `__repr__`, `__format__`이 불릴 때마다 클래스 수준의 수를 method별로 하나씩 늘리고 `BrokenErrorText()`를 낸다. `RaisingDepth(int)`는 `__ge__`가 그것을 낸다. 코드가 EMA 9를 `history_depth` `RaisingDepth(4)`로, 행이 4로 적은 `_depth_manager`에서: `catalog_declaration_mismatch`가 "Adaptee required_indicators are malformed: BrokenErrorText"를 돌려주고, `create`가 그 문구의 `ValueError`를 내며(`BrokenErrorText`가 밖으로 나가지 않는다), `reconcile_catalog`가 `DECLARATION_MISMATCH`를 준다. `caplog`가 WARNING 기록을 받아 형식화하도록 둔 상태에서 `catalog_declaration_mismatch` 한 번 동안 `__str__`이 정확히 한 번(`_error_text`의 `str(error)`), `__repr__`과 `__format__`이 0번 불리고, 그 기록은 `exc_info`가 `None`이며 메시지가 그 전략 id와 `BrokenErrorText`를 담는다. 6.10절의 "문구를 만드는 중" 가지: 코드가 EMA의 `period`를 `repr`가 `BrokenErrorText`를 내는 `int` 하위 클래스 10으로, 행이 9로 적으면 비교는 불일치이고 문구를 만드는 `repr`가 예외를 내므로 `catalog_declaration_mismatch`가 "catalog and Adaptee declarations cannot be compared: BrokenErrorText"를 돌려주고 `create`가 그 문구의 `ValueError`를 내며, 같은 수 단언이 성립한다. 기본 `str`로 바꾸는 가지: `__str__`이 `__format__`에서 `SystemExit`을 내는 `str` 하위 클래스를 돌려주는 예외를 depth의 `__ge__`가 내면 `catalog_declaration_mismatch`가 그 글자를 담은 문구를 돌려주고 그 type이 정확히 `str`이며 예외가 밖으로 나가지 않는다. 클래스 이름이 `str` 하위 클래스인 가지(6.10절 TN과 LG): 시험 전용 `BrokenName(str)`은 `__str__`, `__repr__`, `__format__`이 불릴 때마다 수를 늘리고 `SystemExit` 하위 클래스를 낸다. 예외 클래스를 `type(BrokenName("BrokenNameError"), (SystemExit,), {"__str__": 늘 SystemExit을 내는 함수})`로 만들고(그 `__name__`과 `__qualname__`의 type이 `BrokenName`임을 먼저 단언한다), depth의 `__ge__`가 그 예외를 낸다. `catalog_declaration_mismatch`가 "Adaptee required_indicators are malformed: BrokenNameError"를 돌려주고 그 type이 정확히 `str`이며, `create`가 그 문구의 `ValueError`를 내고 예외가 밖으로 나가지 않는다. `caplog`가 WARNING 기록을 형식화한 뒤에도 `BrokenName`의 세 method가 0번 불렸고, 그 기록의 `args`가 모두 type이 정확히 `str`이다. 고치기 전 판(`type(error).__name__`을 그대로 쓰는 판)에서는 logging의 `%s`가 이름의 `__str__`을 불러 이 시험이 실패한다(이 저장소에서 재현했다) |
| 5.6절, web-api 목록의 격리와 응답 | 신규 `test_strategy_runnability.py::test_a_malformed_registered_depth_leaves_the_listing_and_other_rows_intact` | 형식이 틀린 depth 행을 가진 목록이 예외 없이 돌아오고 그 전략만 `DECLARATION_MISMATCH`, `runnable` False. 다른 행은 그대로. depth 4를 선언하고 등록 행이 맞는 전략은 runnable이고 `required_indicators`에 `history_depth: 4`가 실린다 |
| 5.6절, web-api 목록의 형식이 맞는 depth 불일치 | 신규 `test_strategy_runnability.py::test_a_registered_depth_that_differs_from_the_code_is_unrunnable_and_refused_by_the_manager` | 코드가 D 4를 선언한 fixture 전략에 대해, 등록 행이 D를 적지 않은 경우와 D 3을 적은 경우는 목록에서 그 전략만 `DECLARATION_MISMATCH`, `runnable` False이고 다른 행은 그대로다. 같은 행으로 만든 `AdapterManager.create`가 `ValueError`를 낸다(기존 `test_list_runnability_matches_adapter_manager_creation`과 같은 방식). 코드가 같은 series를 3과 5로, 행이 5로 적은 경우는 runnable이고 `create`가 성공한다 |
| 5.8절과 6.15절의 공통 단언(아래 목록 시험 모두) | `test_strategy_runnability.py`의 `_http_strategy_listing`(이 PR, 변경)과 신규 보조 함수 | "HTTP 200"은 `TestClient(app)`를 `with` 없이 만들어 `GET /api/v1/strategies`를 부른 응답이다. Starlette의 `TestClient`는 `with`로 들어갈 때만 app의 lifespan을 돌리므로, `web_api/main.py`의 `lifespan`(`build_strategy_registry()`, `registered_money_management()`, `start_executor()`)이 돌지 않고 배포된 전략의 선언이 읽히지 않는다. 의존성은 지금처럼 `app.dependency_overrides[strategy_repository] = lambda: repository`로 바꾸며, 이 함수는 인자가 없으므로 `signal_connection`과 `money_management_context`도 풀리지 않는다. `_http_strategy_listing`의 `with TestClient(app) as client`를 이렇게 바꾸고, 같은 블록을 따로 쓰던 `test_a_catalog_only_row_with_a_deeply_nested_parameter_stays_in_the_http_listing`도 이 보조 함수를 쓴다. "건강한 행이 그대로"는 같은 저장소에서 결함 전략만 뺀 목록의 건강한 행과 JSON이 같다는 뜻이다. "최소 행"은 2.1절의 값 그대로다(카탈로그 경로는 행의 `display_name`, `strategy_version`, `is_active`, `is_deprecated`, 코드 경로는 id에서 만든 `display_name`, `strategy_version` `""`, `True`, `False`). "경계의 기록"은 "could not be listed", 그 id, 예외 클래스 이름을 담고 `exc_info`가 `None`이며 `args`가 모두 type이 정확히 `str`인 ERROR 기록 하나다. 시험 전용 결함 클래스는 `_FixtureStrategy`의 하위 클래스이고, 카탈로그 경로는 그 클래스의 등록 행과 함께, 코드 경로는 `table_exists=False`로 돈다. 시험 파일을 import하면 `web_api.repository`가 모듈 수준에서 배포된 자금관리 정책을 읽는 것은 main과 같고 전략 선언이 아니다 |
| 5.8절, HTTP 시험이 lifespan에 들어가지 않음 | 신규 `test_strategy_runnability.py::test_the_http_listing_helper_does_not_build_the_deployed_registry` | `monkeypatch`로 `web_api.main.build_strategy_registry`를 부르면 기록하고 `RuntimeError`를 내는 함수로 바꾼 뒤, 건강한 시험 전용 전략 하나의 저장소로 `_http_strategy_listing`을 부르면 HTTP 200이고 그 행이 오며 기록이 비어 있다. 같은 바꿈에서 `with TestClient(app)`는 그 `RuntimeError`로 실패한다(대조, 이 메커니즘이 실제로 lifespan을 건너뛴다는 확인). 이 결과는 이 저장소에서 읽기 전용 probe로 확인했다 |
| 2.1절, 리뷰 재현 넷의 두 경로 | 신규 `test_strategy_runnability.py::test_each_reviewed_declaration_fault_keeps_the_http_listing` (결함 넷 × 경로 둘로 parametrize) | (1) 필드를 셋째 읽기부터 예외를 내는 dataclass를 `history_depth`로 선언(행은 4): 카탈로그 경로는 `declaration_mismatch`, 코드 경로는 `allowlist_only`이고 둘 다 `required_indicators`가 그 필드를 담은 JSON 한 항목이다(필드는 경계 안의 변환에서 한 번만 읽히고 응답이 다시 읽지 않는다). 같은 값이 첫 읽기부터 예외를 내면 두 경로 모두 최소 행(`declaration_read_failed`). (2) `RaisingDepth(4)`와 `BrokenErrorText`: 카탈로그 경로는 `declaration_mismatch`, 코드 경로는 `allowlist_only`이고, 같은 행으로 만든 `AdapterManager.create`가 `ValueError`("Adaptee required_indicators are malformed: BrokenErrorText"). (3) `supported_timeframes=[3]`과 (4) `min_history=1.5`(`StrategyMetadata`가 받는다): 두 경로 모두 최소 행(`declaration_read_failed`)이고 경계의 기록이 하나 남는다. 넷 모두 HTTP 200, 그 행 `runnable` False, 건강한 행이 그대로다 |
| 5.8절과 6.15절, 조회와 네 단계에 넣은 실패 | 신규 `test_strategy_runnability.py::test_a_failure_at_each_listing_step_is_contained_to_its_row` (자리 다섯 × 예외 × 경로 둘로 parametrize) | `monkeypatch`로 결함 전략의 id에서만 예외를 내고 다른 id에서는 원래 함수를 부르도록 바꾼다. 자리는 registry 조회(그 시험의 `InProcessStrategyRegistry` 인스턴스의 `get`), `StrategyRepository._read_declaration`(선언 읽기), `repository_module.reconcile_strategy_entry`(대조), `StrategyRepository._database_row` 또는 `_code_row`(응답 행 만들기), `repository_module._plain_option`(순수 값으로 바꾸기)이다. 예외는 `RuntimeError`, `BrokenErrorText`, 그리고 클래스 이름이 `str` 하위 클래스인 예외(위 `_error_text` 시험의 `BrokenName`으로 만든 `SystemExit` 하위 클래스)이고, 조회 자리에서는 `KeyError`도 넣는다. 기대: 조회 자리의 카탈로그 경로 `KeyError`는 지금처럼 `catalog_only`(그 행의 선언), 그 밖의 모든 조합(조회 자리의 카탈로그 경로 `RuntimeError`, `BrokenErrorText`, 이름이 `str` 하위 클래스인 예외, 조회 자리의 코드 경로 `KeyError`와 같은 세 예외, 네 단계의 세 예외와 두 경로)은 최소 행(`declaration_read_failed`)과 경계의 기록 하나다. 모든 경우 HTTP 200이고 건강한 행이 그대로다. `BrokenErrorText`의 경우마다 넣은 예외의 `__str__`, `__repr__`, `__format__`이 0번 불렸음을 단언한다(경계의 처리기가 실패한 객체를 다시 평가하지 않는다). 이름이 `str` 하위 클래스인 예외의 경우마다 `BrokenName`의 세 method가 0번 불렸고 경계의 기록 `args`가 모두 type이 정확히 `str`임을 단언한다(처리기가 `_error_class_name`을 쓴다. `type(error).__name__`을 그대로 넘기는 판에서는 logging이 이름의 `__str__`을 불러 그 `SystemExit`이 처리기 밖으로 나가므로 이 경우가 실패한다). 조회 자리의 시험은 `get`을 경계 밖으로 옮긴 구현에서 실패한다 |
| 2.1절, 선언 읽기의 실패와 그 log가 빠져나온 경우 | 신규 `test_strategy_runnability.py::test_a_declaration_read_failure_keeps_its_main_row_in_the_http_listing` (실패 셋 × 경로 둘로 parametrize) | 실제 `get_metadata()`가 예외를 내는 `_FixtureStrategy`의 하위 클래스로, 주입이 아니라 1의 main 처리기를 거친다. `caplog`는 `web_api.repository`의 ERROR를 받아 형식화한다. (1) `RuntimeError`와 (2) `BrokenErrorText`(`get_parameter_schema()`가 내는 경우도 하나 둔다): 코드 경로는 `allowlist_only`, `strategy_version`이 그 클래스의 `VERSION`, 선언 칸이 빈 값, `display_name`이 id로 만든 이름이다. 카탈로그 경로는 identity가 같은 행이면 `declaration_read_failed`이고 값이 카탈로그 행의 값과 `VERSION`, `class_name`이 다른 행이면 `identity_mismatch`다. 둘 다 최소 행이 아니고, "declaration could not be read" 기록이 `exc_info`를 가진다(main의 시험과 같은 행과 같은 기록). (3) 예외의 `__notes__`가 순회할 때 `SystemExit`을 내는 `list` 하위 클래스인 경우: 1의 처리기의 log 호출이 그 `SystemExit`을 내므로 두 경로 모두 최소 행(`declaration_read_failed`)이고 경계의 기록이 남는다. 세 경우 모두 HTTP 200이고 건강한 행이 그대로다. (1)과 (2)의 기대값은 2026-12-22에 관리자가 확인한 읽기(2.1절의 "작업 세션의 해석, 2026-12-22 관리자 확인")를 따른다. 그 읽기에 따라 아래 main의 목록 시험도 고치지 않는다 |
| 2.1절, `str` 하위 클래스인 전략 id | 신규 `test_discovery.py::test_a_strategy_id_that_is_a_str_subclass_is_registered_as_a_plain_str`, 신규 `test_strategy_runnability.py::test_a_discovered_strategy_id_that_is_a_str_subclass_keeps_the_http_listing` (둘 다 id 클래스 둘로 parametrize) | `plugin_dir`의 일회용 package에 `_STRATEGY_BODY`와 같은 전략을 두되 `STRATEGY_ID`를 `"faulty-id"` 글자의 시험 전용 `str` 하위 클래스로 둔다. 두 변형은 다음과 같다. `FaultyId`는 비교 method 여섯, `__hash__`, `__str__`, `__repr__`, `__format__`, `__len__`, `__bool__`, `replace`, `title`이 불릴 때마다 모듈 수준의 수를 늘리고 `SystemExit` 하위 클래스를 낸다. `OrderingId`는 정렬 비교 넷(`__lt__`, `__le__`, `__gt__`, `__ge__`)만 그렇게 한다. discovery 시험: `discover_strategies(package)`의 결과에 결함이 없고 key가 `"faulty-id"`이며 `type(key) is str`이다. 그 결과로 `InProcessStrategyRegistry`를 만들고 `list()`를 부른 뒤에도 수가 0이다. web-api 시험: 같은 방식의 일회용 package(건강한 전략 `"aaa-healthy"`와 결함 id 전략)를 `discover_strategies`로 읽어 registry를 만들고 코드 경로(`table_exists=False`)로 HTTP 목록을 부른다. HTTP 200, 두 행이 정렬된 순서로 오고, 결함 id의 행은 `strategy_id` `"faulty-id"`, `display_name` `"Faulty Id"`이며 수가 0이다. 고치기 전 코드에서 두 변형은 서로 다른 곳에서 실패한다(이 저장소에서 둘 다 재현했다). `FaultyId`는 discovery의 `not strategy_id`(`discovery.py` 97행)가 `__bool__`을 불러, hash나 정렬보다 먼저 그 `SystemExit` 하위 클래스가 `discover_strategies` 밖으로 나간다. `OrderingId`는 discovery와 등록을 지나고 `list()`의 정렬이 비교 method를 불러 목록 전체가 실패한다 |
| 2.1절과 5.8절, discovery의 hash 실패 경로(진리값 검사는 통과하고 `__hash__`가 예외를 냄) | 신규 `test_discovery.py::test_a_strategy_id_whose_hash_raises_is_registered_as_a_plain_str` | 위 행과 같은 `plugin_dir`의 일회용 package에 `_STRATEGY_BODY`와 같은 전략을 두되 `STRATEGY_ID`를 `"hashing-id"` 글자의 시험 전용 `str` 하위 클래스 `HashingId`로 둔다. `HashingId`는 `__hash__`만 재정의하며, 불릴 때마다 모듈 수준의 수를 늘리고 `SystemExit` 하위 클래스를 낸다(`__bool__`, `__len__`, 비교 method는 재정의하지 않는다). 시험은 먼저 그 id 값에 대해 `not` 결과가 거짓이고 `core_lib.identifiers.is_plugin_identifier`가 참이며 수가 0임을 단언한다(진리값 검사와 kebab-case 검사는 `__hash__`를 부르지 않는다). 그 뒤 `discover_strategies(package)`의 결과에 결함이 없고 key가 `"hashing-id"`이며 `type(key) is str`이고, 그 결과로 만든 `InProcessStrategyRegistry`에서 `list()`와 `get("hashing-id")`를 부른 뒤에도 수가 0이다. 고치기 전 코드에서는 `not strategy_id`(`discovery.py` 97행)와 kebab-case 검사를 지나 중복 검사 `found.get(strategy_id)`(116행)가 `__hash__`를 불러 그 `SystemExit` 하위 클래스가 `discover_strategies` 밖으로 나가므로 이 시험이 실패한다(이 저장소에서 메모리 probe로 확인했다: `not`과 `is_plugin_identifier`는 수를 늘리지 않고 `dict.get`이 늘리며, `str.__str__`로 바꾼 값은 늘리지 않는다). `FaultyId`는 `__bool__`에서, `OrderingId`는 정렬에서 실패하므로 이 경로를 따로 덮지 않는다 |
| 5.8절, 경계 밖에서 다시 읽지 않음 | 신규 `test_strategy_runnability.py::test_the_http_response_reads_no_strategy_value_after_the_listing` | 필드 읽기를 세는 dataclass를 `history_depth`로 선언한 전략을 두 경로에서 HTTP로 나열한다. `StrategyRepository.list`를 감싸 돌아온 순간의 읽기 수를 기록하고, 응답이 끝난 뒤의 읽기 수가 그것과 같다. 응답의 그 행은 `list()`가 돌려준 행의 `model_dump(mode="json")`과 같고, 그 행의 값은 모두 Python 기본 값(`type`이 정확히 `str`, `int`, `float`, `bool`, `NoneType`, `list`, `dict`)이거나 다시 만든 모델과 enum member다. `StrategyListResponse(data=행들)`이 다시 돌리는 after-validator `validate_response_invariants`는 기본 값 필드만 읽으므로 이 단언에 영향이 없다 |
| 2.1절, 응답으로 다시 읽을 수 없는 profile | 신규 `test_strategy_runnability.py::test_a_profile_that_cannot_be_read_back_is_contained_to_its_row` (경로 둘로 parametrize) | 시험 전용 전략은 `_FixtureStrategy`의 하위 클래스이고 `envelope_tolerance`가 `float("inf")`인 profile을 가진다(`StrategyProfile`과 `StrategyProfileResponse`가 받는다). 카탈로그 경로에서 등록 행이 선언과 맞아 대조 사유가 없는 실행할 수 있는 행이면, `_plain_option`의 `model_dump_json`이 그 값을 `null`로 쓰고 `model_validate_json`이 `("profile", "envelope_tolerance")`에서 `ValidationError`를 내므로, 그 행은 최소 행(`declaration_read_failed`)이고 경계의 기록 하나(예외 클래스 이름 `ValidationError`)가 남는다. 코드 경로에서는 행이 언제나 `allowlist_only`이고 profile이 실리지 않으므로(`profile` `null`) 왕복이 성공해 그 행이 `allowlist_only`로 온다. 두 경우 모두 HTTP 200이고 건강한 행이 그대로다. 왕복이 없는 판에서는 카탈로그 경로의 응답이 그 값을 `null`로 실어 `runnable` 참인 행이 다시 읽을 수 없는 JSON으로 나간다(이 저장소에서 재현했다) |
| 2.1절, 이 PR의 앞선 목록 시험의 기대값 | `test_strategy_runnability.py`의 `test_a_row_without_a_readable_declaration_and_malformed_entries_stays_in_the_listing`, `test_a_catalog_only_row_with_a_deeply_nested_parameter_stays_in_the_http_listing`, `test_a_discovered_strategy_whose_depth_cannot_be_serialized_stays_in_the_http_listing`, `test_a_code_registry_strategy_whose_depth_cannot_be_serialized_stays_in_the_http_listing`, `test_a_catalog_only_row_whose_depth_is_a_lone_surrogate_stays_in_the_http_listing` | 응답 모델로 바꿀 수 없는 값(`[42, ...]`, 깊이 1000의 중첩, `object()`, 짝이 없는 surrogate)을 가진 행은 사유가 `catalog_only`, `declaration_mismatch`, `allowlist_only`가 아니라 `declaration_read_failed`이고 `required_indicators`가 `[]`다. 선언 읽기가 실패한 행(`_RuntimeReadFailure`)은 지금처럼 `declaration_read_failed`, 형식이 맞는 행(`catalog-only-deep`, `catalog-only-shallow`)은 지금처럼 `catalog_only`와 그 선언이다. 이 기대값의 변경은 이 PR 안의 시험에만 있고 main의 시험은 고치지 않는다 |
| 2.1절, 대조 중에 예외를 내는 선언 | 기존(이 PR) `test_strategy_runnability.py::test_a_declaration_that_raises_during_reconciliation_stays_in_the_http_listing` | 기대값을 고치지 않고 통과한다: 카탈로그 경로에서 `declaration_mismatch`, WARNING log, `create`의 `ValueError` |
| 2.1절, main의 목록 시험 | 기존 `test_strategy_runnability.py`의 main 시험 전부(`test_code_registry_isolates_and_logs_each_declaration_failure`, `test_declaration_errors_and_system_exit_are_isolated_from_other_rows`, `test_each_declaration_is_read_once_and_one_snapshot_fills_existing_fields`, `test_code_registry_profile_uses_the_same_present_and_null_conditions` 등) | 고치지 않고 통과한다. 선언 읽기의 처리기와 log 문구, `reconcile_strategy_entry`의 모듈 전역 이름, 선언을 한 번씩 읽는 것이 그대로이기 때문이다 |
| 5.6절, 실행 설정 거부 | 신규 `test_run_config.py::test_explicit_indicators_refuse_a_history_depth` | `history_depth` 1과 3 모두 `ValidationError`, 문구에 `history_depth`. 기존의 `RunConfig` 필드 이름 단언은 그대로 |
| 5.6절과 6.11절, 단계 2 | 신규 `test_author_check_stages.py::test_stage_two_reports_each_history_depth_refusal_by_rule` | 실행 timeframe의 Bollinger D 6은 단계 2 통과. depth의 형식 오류, 범위 밖, 15분 D 2, paired D 2, 모르는 이름 D 3은 각각 `series-unregistered`이고 문구가 원인을 담는다. `4h`, `1d`, `60m`의 D 2는 `series-history-unsupported`. 선언 하나에 finding 하나 |
| 단계 2의 규칙 이름 | 기존 `test_author_check_stages.py::test_the_rule_vocabulary_is_fixed` | `series-history-unsupported` 하나를 더한 집합과 같다 |
| 2.9절, 단계 6의 실제 dry run | 신규 `test_synthetic_dry_run.py::test_a_strategy_declaring_a_history_depth_dry_runs_with_matching_hashes` | `_discovered`를 바꿔 넣은 시험 전용 전략(공통 조건의 기본: 자금관리 없음, 결정 형식 `TradingSignal`, 언제나 `None`)이 EMA 200 D 100과 Bollinger D 6을 선언하고 `dry_run(id, "manual")`로 돈다(지원 목록이 비어 정책은 붙지 않는다). `dry_run`의 `warmup_candles`가 299, 감사 통과, 두 해시가 같다 |
| 5.6절과 6.11절, scaffold | 신규 `test_scaffold.py::test_a_series_declared_with_history_depth_is_scaffolded_with_a_window` | Bollinger D 4 입력으로 만든 모듈이 `series_history`로 읽고, 생성된 시험의 `_market_data`가 캔들 4개와 길이 4 tuple을 주며, 생성된 시험이 통과하고 ruff를 통과한다. 모르는 key는 "series must be a list". `4h` D 3과 15분 D 2는 파일을 쓰기 전에 `ValueError`이고 파일이 없다. `history_depth: 1`을 적은 입력으로 만든 모듈은 `series`로 읽고 생성된 시험의 자리값이 값 하나(`1.0`)이며, 생성된 시험이 통과한다. depth가 없는 입력의 생성 결과는 기존 시험대로다 |
| 2.9절과 6.14절, 공통 검사의 유효 깊이와 값 모양(행의 확인) | `test_strategy_contract_suite.py`의 `_assert_series_shapes`와 그것을 부르는 `check_declared_series_are_registered`, 신규 `test_strategy_contract_suite.py::test_each_declared_series_has_the_shape_of_its_effective_depth_in_every_case` | 배포된 여덟의 경우는 결과가 같다(모든 key의 유효 깊이가 1이고 값 44개 가운데 tuple이 없다, 0.2절. 이 수는 지금 행을 설명할 뿐이며, 시험은 값의 개수나 key마다 값 하나라는 것을 고정하지 않고 각 행을 그 전략이 지금 선언한 유효 깊이와만 비교한다). 시험 전용 클래스는 `_FaultBase`에서 선언만 바꾸고(`_fault_metadata()`의 `DECISION_INTENT`, manual 지원과 참으로 둔 두 external 자리와 `supports_signal_exit`, `"1h"` 하나, `min_history` 1을 그대로 쓰며, 결정은 `_fault_decision`으로 만든다) 경우는 `_FAULT_CASE`처럼 `timeframes=("1h",)`와 봉 둘을 둔다. 시험 전용 클래스(D 3 선언)와 길이 2 tuple의 경우는 `AssertionError`, 길이 3이면 통과, 값 하나(`float`)면 `AssertionError`. EMA 9를 `history_depth: 1`로 명시한 시험 전용 클래스는 key의 유효 깊이가 1이라서 값 하나(`float`)면 통과하고, 길이 1 tuple이나 길이 3 tuple이면 `AssertionError`다. 같은 series를 D 3과 D 5로 두 번 선언한 시험 전용 클래스는 key 하나의 유효 깊이가 5이고, 길이 5 tuple이면 통과, 길이 3 tuple이면 `AssertionError`다. 같은 EMA 9를 `{"timeframe": "strategy", "history_depth": 3}`과 `timeframe` 없이 `history_depth` 5로 선언한 시험 전용 클래스는 `_declared_keys(cls, "1h")`가 `{"ema:period=9@1h"}` 하나이고 `ValueError`가 나지 않으며, 그 key의 유효 깊이가 5라서 길이 5 tuple이면 통과, 길이 3 tuple이면 `AssertionError`다. 선언 key가 빠진 행은 값 모양 확인이 아니라 기존 "the scenario must carry exactly the declared series" 문구로 실패한다. 기존 `test_a_series_declared_on_its_own_timeframe_keeps_that_key`는 고치지 않고 통과한다 |
| 2.9절과 6.14절, 전략과 정책이 함께 선언한 key(합친 뒤의 확인과 전략의 값이 이기는 규칙) | `test_strategy_contract_suite.py`의 `_strategy_series`와 그것을 쓰는 `_market`, `check_declared_versus_accessed`, 신규 `test_strategy_contract_suite.py::test_a_series_the_strategy_and_its_policy_both_declare_keeps_the_strategy_shape` | 시험 전용 클래스는 `_FaultBase`에서 선언만 바꿔 EMA 9와 `{"name": "ATR", "params": {"period": 14}, "history_depth": 3}`을 선언하고(`DECISION_INTENT`, manual 지원은 그대로), `analyze`는 ATR key의 값이 길이 3 tuple이 아니면 예외를 낸다. 경우의 행은 ATR key에 길이 3 tuple을 준다. (1) `_policy_keys(cls, "manual", "1h")`가 `atr:period=14@1h`를 담는데도 `_strategy_series`가 돌려준 dict와 `_market(..., extra_series=...)`의 `indicators`의 ATR 값이 행의 tuple(같은 길이와 값)이다. (2) 그 클래스로 `check_declared_series_are_registered`, `check_policy_independence`, `check_declared_versus_accessed`가 통과한다. (3) 같은 선언에서 `history_depth`만 뺀 시험 전용 클래스와 ATR 값 하나(`float` 7.0)의 행은 manual mode의 입력에서도 7.0을 받는다(2.0이 아니다). (4) 정책 key를 선언하지 않은 `_FaultBase`는 manual mode의 입력에 `atr:period=14@1h` = 2.0을 받고, 기존 `_HiddenReadFault`와 `_EnumeratingReadFault`의 단언이 고치지 않고 통과한다. (5) 합치기 단계 `_with_policy_placeholders`만 정책 자리값이 덮는 지금의 합치기(`{**series, **extra}`)로 바꿔 넣은 경우(시험 안에서 monkeypatch, `_assert_series_shapes`는 그대로) 같은 행이 `check_declared_series_are_registered`는 통과하고 `check_policy_independence`는 `_strategy_series` 안의 값 모양 확인에서 ATR key, 유효 깊이 3, 받은 `float`를 담은 `AssertionError`로 실패한다(`analyze`에 이르기 전) |
| 2.9절과 6.14절, 새 행의 창 | 신규 `test_strategy_contract_suite.py::test_a_new_row_with_a_window_passes_the_effective_depth_check` | `_assert_rows_follow_effective_depth`가 표를 인자로 받게 바꾼다(`rows: Mapping[str, tuple[AdapterClass, Case]]`). 배포된 전략의 시험 `test_each_declared_series_has_the_shape_of_its_effective_depth_in_every_case`는 `_DISCOVERED`와 `_CASES`로 만든 표를 넘기고 단언은 그대로다. 이 시험은 자기 표만 쓴다. 시험 전용 `_declaring_fault([EMA 9, history_depth 3])`과 길이 3 tuple의 `_shape_case`로 만든 표 `{"fault-fixture": (그 클래스, 그 경우)}`는 통과하고, 길이 2 tuple의 경우로 만든 표는 "effective history_depth 3 but the input carries" `AssertionError`다. `_DISCOVERED`, `_CASES`, `_DISCOVERY_FAULTS`를 바꾸지 않고, 배포된 전략의 시험 함수를 부르지 않는다 |
| 2.9절과 6.14절, 이미 있는 전략이 처음으로 창을 쓰는 경우(2026-12-22 사람의 결정 3) | 신규 `test_strategy_contract_suite.py::test_an_existing_strategy_that_adopts_a_window_passes_every_value_check`(배포된 전략에 기대지 않도록 다시 만든다) | 배포된 전략의 선언과 행을 쓰지 않고, `_DISCOVERED`, `_CASES`, `_DISCOVERY_FAULTS`를 바꾸거나 읽지 않는다. 이 파일이 `_HigherTimeframeStrategy`에 하듯 `check_*` 함수를 시험 전용 클래스와 경우로 바로 부른다. "이미 있는 전략"은 시험 전용 `_FaultBase`와 `_FAULT_CASE`이고, 그 다음 판은 시험 전용 `_WindowedFault(_FaultBase)`다. `_WindowedFault`는 EMA 9를 `history_depth` 2로 선언하고, `analyze`가 그 key의 값이 길이 2 tuple이 아니면 예외를 내며, 마지막 원소를 그 key의 값으로 둔 입력으로 `_FaultBase.analyze`를 부른다. 창 경우는 `_FAULT_CASE`의 각 단계 EMA 값을 (이전 값, 그 값) tuple로 바꾼 것이다. (1) `_replay(_FaultBase, _FAULT_CASE, "1h")`의 결정을 기록한다. (2) `_assert_rows_follow_effective_depth({"fault-fixture": (_WindowedFault, 창 경우)})`가 통과하고, `check_signatures`, `check_declared_series_are_registered`, `check_policy_declaration`과, 창 경우의 timeframe마다 `check_determinism`, `check_config_immutability`, `check_policy_independence`, `check_time_integrity_defensive`, `check_declared_versus_accessed`, `check_entry_and_exit_correspondence`, `check_runtime_dependencies`가 `_WindowedFault`와 창 경우로 통과한다. 부르지 않는 것은 둘이다. 발견 목록과 경우 표가 같은 이름을 가진다는 시험은 `_DISCOVERY_FAULTS`와 배포된 목록을 읽고, `check_static_dependencies`는 모듈 source를 읽으므로 시험 전용 클래스에서는 시험 파일 자신의 import를 보게 된다. `check_policy_declaration`이 읽는 것은 배포된 자금관리 정책(manual)이며 전략 선언이 아니다. (3) `_replay(_WindowedFault, 창 경우, "1h")`의 결정이 (1)의 결정과 같다. (4) `_assert_rows_follow_effective_depth({"fault-fixture": (_WindowedFault, _FAULT_CASE)})`가 "effective history_depth 2 but the input carries" `AssertionError`다. 이 단언들이 성립하는 것은 이 저장소에서 읽기 전용 probe로 확인했다. 이 PR의 앞선 판이 쓰던 `BollingerBandBounce` import와 `_BOUNCE_ID`, `_BOUNCE_BANDS`, `_BOUNCE_BARE_KEY`, `_EARLIER_BANDS`, `_WindowedBounce`, `_with_window`, `_windowed_bounce_row`는 없앤다. 배포된 전략이 뒤에 창을 선언해도 이 시험은 바뀌지 않는다 |
| 2.10절, 능력 항목의 형식 | 기존 `test_core_lib_capabilities.py::test_every_capability_names_a_test_that_exists`, `test_trading_plugins_capabilities.py::test_no_capability_value_records_inventory` | 새 `verified_by`가 모두 있고 값 100이 재고가 아니다 |
| 배포된 전략의 회귀 | 기존 `test_strategy_contract_suite.py`, `test_strategy_contract_engine_layer.py`, 여덟 전략의 `author_check` 단계 9까지 | 고치지 않고 통과(위의 `check_series_timestamps` 조회 조건, `_declared_specs`의 timeframe 정규화, 정책 자리값의 합치기(`_strategy_series`), 값 모양 단언 추가 제외. 배포된 여덟은 겹치는 key가 없어 합치기를 바꿔도 입력이 같다) |

**시험이 없는 가지와 그 이유.**

- paired series의 창에 걸린 경로(참조 이력 부족, 맞물린 쌍 부족, 참조 봉 공백과 회복, 상위 timeframe paired의 밀린
  쌍, 늦게 들어온 참조 봉, 판단 봉의 참조 봉 없음, `_prepare_paired_histories`의 직접 검사, paired 시드 분할): 해당
  없음. paired의 D 2 이상은 해석에서 거부되고(위 paired 거부 시험 둘) paired 코드는 바뀌지 않는다. depth 1의 이
  경로는 기존 `test_paired_series_*`와 `test_live_paired_series_*` 시험이 덮는다.
- signal의 다른 timeframe 창(`_advance_non_execution_series`의 창 추가): 해당 없음. `start`가 거부하고 그 함수는
  바뀌지 않는다.
- runner의 `run`이 처음 부르는 `start` 안의 실패: 바뀌지 않는 경로다(2.7절 5). `rewarm`이 부르는 `start`의 실패는
  위 재시도 시험이 덮는다.
- 6.9절의 가지는 모두 시험이 있다. 창이 없는 세션의 `rewarm`(W6)은 성공 경로를 기존 `rewarm` 시험이, 실패한 세
  자리(W11, W12, WC)와 그 뒤 다음 poll로 돌아가는 길(Q1X, Q3X, 그리고 WC 뒤의 새 봉 하나와 새 봉 둘)을 위 재시도
  시험의 창이 없는 세션 단언이 덮는다. 창을 가진 세션의 세 자리(W8의 두 입구와 WC)는 같은 시험의 (1)–(5)와 runner
  시험이 덮는다. WC 뒤의 다음 poll이 기존 검사로 가는 세 길(새 봉 없음은 RN, 새 봉 하나는 처리, 새 봉 둘은 SX를 거쳐
  다시 rewarm)은 (4), (5)와 runner 시험의 마지막 두 단언이 덮는다. poll의 TEY(창이 없는 세션의 같은 봉 재처리)는 기존
  `retry_after_nan` 경우가, TFX와 그 뒤의 다음 poll(새 봉 하나와 새 봉 둘)은 실패한 poll의 표시 시험이 창을 가진
  세션에서 덮는다. 창이 없는 세션의 TFX는 코드가 바뀌지 않는 자리이며 새 시험을 두지 않는다.
- web 화면: 코드가 바뀌지 않는다(2.12절).
- 6.15절의 범위 밖 가지(`KeyboardInterrupt`, 요청 취소, 돌아오지 않는 코드, process 상태를 망가뜨리는 코드,
  metaclass로 `__name__` 읽기 자체를 바꾼 예외 클래스, `__class__`로 `isinstance`를 속이는 id): 해당 없음. 경계가
  가두지 않기로 정한 경우다(2.1절의 범위). 보통의 `type` metaclass로 만들어 이름이 `str` 하위 클래스인 예외 클래스는
  범위 안이며 위 `_error_text` 시험과 주입 시험이 덮는다.
- 6.15절의 나머지 가지는 모두 시험이 있다. 조회의 세 가지(카탈로그 경로의 `KeyError`, 카탈로그 경로의 다른 예외, 코드
  경로의 모든 예외)와 네 단계의 실패는 주입 시험이, 선언 읽기의 실패(그 log가 돌아오는 가지와 빠져나오는 가지)는
  선언 읽기 시험과 main의 기존 시험(`_RuntimeReadFailure` 행을 담은 시험들)이, 경계 밖의 id는 `str` 하위 클래스 id
  시험(두 변형)과 discovery의 hash 실패 시험이 덮는다. P의 "아니오" 가운데 inf인 `envelope_tolerance`는 주입이 아닌 실제 값으로 profile 시험이
  덮는다.
- turtle의 일간 N: 해당 없음. 이 이슈는 turtle에 새 type, 호출 흐름, 결정을 더하지 않으므로 다이어그램의 경로나 가지가
  없고 새 시험도 없다. 지킬 성질은 위 "2.6절, turtle의 일간 N" 행의 기존 시험이 고정한다(2.6절, 11.2.3절).

---

## 8. 구현 파일 목록과 순서

| 파일 | 바뀌는 것 |
|---|---|
| `services/core-lib/core_lib/series/__init__.py` | 상수 둘, `series_descriptor_parts`의 key 검사와 문구, `checked_history_depth`, `series_history_depth`, `check_history_window_timeframe`, 새 이름 내보내기 |
| `services/core-lib/core_lib/series/history.py` (신규) | `seed_and_buffer`, `check_series_value`, `SeriesHistoryWindows` |
| `services/core-lib/core_lib/series_resolution.py` | `ResolvedSeriesSpec.history_depth`, `__post_init__`, `required_bars`, `preload_updates`, `series_specs_from_descriptors`의 거부와 합치기, `resolve_series_specs`의 explicit 거부와 선택 확인 |
| `services/core-lib/core_lib/strategy/base.py` | `series`의 tuple 풀기, `series_history` |
| `services/core-lib/core_lib/strategy/reconciliation.py` | `catalog_declaration_mismatch`의 형식 오류 처리(비교 전체를 감싸는 `(Exception, SystemExit)`, `_declaration_mismatch`, `_malformed`, `_LOGGER`), `_malformed`의 log가 `exc_info` 없이 id, 문구, 예외 클래스 이름만 적음, `_error_text`가 `(Exception, SystemExit)`를 잡고 결과를 `str.__str__`로 기본 `str`로 바꿈, 신규 `_error_class_name`(`str.__str__(type(error).__name__)`)을 `_malformed`의 log와 `_error_text`의 대체 문구가 씀, `_indicator_identities`의 유효 D |
| `services/core-lib/core_lib/capabilities.py` | `series.history_depth`의 문장, 값, `verified_by`. `series.warmup_is_the_longest_requirement`의 문장 |
| `services/core-lib/tests/` 아래 `test_core_lib_capabilities.py`, `test_series_resolution.py`, `test_series_history.py`(신규), `test_strategy_base.py`, `test_strategy_manager.py`, `test_no_reduplication.py` | 7절의 core-lib 시험 |
| `services/backtest-service/backtest_service/engine/engine.py` | `run`(`resolved_indicators_json`), `_warmups_by_stream`, `preload`, `_update_indicators`, `step_close`, `_record_indicator_snapshot`(신규), `_assert_finite_indicator`의 위임, `__init__`의 `_history_windows` |
| `services/backtest-service/backtest_service/config/run_config.py` | `_validate_explicit_indicators`의 거부 |
| `services/backtest-service/tests/test_engine_and_harness.py` | 3498행 한 줄과 docstring, 신규 시험, probe와 depth용 fixture. Engine warm-up 시험(`test_warmup_counts_are_kept_per_timeframe_and_policy_minimum_wins`, `test_a_history_depth_widens_the_bounded_read_and_its_retry`)이 있는 파일이다. turtle의 시험은 더하지도 고치지도 않는다(2.6절) |
| `services/backtest-service/tests/test_run_config.py`, `test_synthetic_dry_run.py` | 신규 시험 |
| `services/backtest-service/tests/test_strategy_contract_engine_layer.py` | `check_series_timestamps`의 조회 조건 |
| `services/signal-service/signal_service/application/service.py` | `__init__`(`_history_windows`, `_window_recovery`), `start`, `rewarm`(복구 설정과 표시), `poll`(맨 앞의 표시 검사), `_process`(표시를 두고 지움, 창 추가와 조립) |
| `services/signal-service/tests/test_signal_generation.py` | 신규 시험과 probe fixture |
| `services/trading-plugins/trading_plugins/author_check.py` | `RULES`에 `series-history-unsupported`, `history_window_refusal`, `stage_declaration` |
| `services/trading-plugins/trading_plugins/scaffold.py` | `from_json`의 series 검사, `validate_against_the_platform`, `render_strategy_module`, `render_test_module` |
| `services/trading-plugins/trading_plugins/discovery.py` | `discover_strategies`가 `str`인 `STRATEGY_ID`를 `str.__str__`로 기본 `str`로 바꾼 뒤 지금의 검사를 함(2.1절의 id). `discover_money_management`와 `build_strategy_registry`는 그대로 |
| `services/trading-plugins/tests/test_discovery.py` | `str` 하위 클래스 id 시험(`FaultyId`와 `OrderingId` 두 변형)과 discovery의 hash 실패 시험(`HashingId`), 7절 |
| `services/trading-plugins/tests/test_scaffold.py`, `test_author_check_stages.py`, `test_strategy_contract_suite.py` | 신규 시험, 규칙 이름 한 줄, `_declared_specs`의 timeframe 정규화(`_declared_timeframe`), 정책 자리값의 합치기(`_with_policy_placeholders`, `_strategy_series`, 그것을 쓰는 `_market`과 `check_declared_versus_accessed`), key별 유효 깊이에 따른 값 모양 단언(`_assert_series_shapes`, 행과 합친 뒤의 입력) |
| `services/web-api/web_api/repository.py` | 목록의 행 경계(2.1절, 5.8절, 6.15절): `_database_option`과 신규 `_code_option`의 경계, `_code_registry`가 행마다 `_code_option`을 부름, 신규 `_DeclarationRead`, `_read_declaration`, `_database_row`, `_code_row`, `_plain_option`, `_unlisted_option`, 경계의 log가 쓰는 모듈 수준 `_error_class_name`(reconciliation.py와 같은 한 줄). 선언 읽기의 실제 실패는 main의 처리기와 행 그대로(작업 세션의 해석, 2026-12-22 관리자 확인, 2.1절). 없애는 것: `_REGISTERED_DECLARATIONS`, `_encode_as_the_response`, `_registered_declarations`, `_declared_declarations`, `_response_declarations`, 사유를 `DECLARATION_MISMATCH`로 올리던 분기, 쓰지 않게 되는 `TypeAdapter`와 `JSONResponse` import |
| `services/web-api/tests/test_strategy_runnability.py` | 신규 시험(리뷰 재현 넷, 조회와 네 단계의 실패(이름이 `str` 하위 클래스인 예외 포함), 선언 읽기의 실패, `str` 하위 클래스 id(두 변형), lifespan에 들어가지 않음, 다시 읽지 않음, 다시 읽을 수 없는 profile), `_http_strategy_listing`이 `with` 없는 `TestClient(app)`를 씀, 깊은 중첩 시험이 그 보조 함수를 씀, 이 PR의 앞선 목록 시험 다섯의 기대값(7절) |
| `services/trading-plugins/tests/test_strategy_contract_suite.py`(다시) | `_assert_rows_follow_effective_depth`가 표를 인자로 받음, `test_a_new_row_with_a_window_passes_the_effective_depth_check`가 자기 표만 씀(`monkeypatch.setitem`으로 `_DISCOVERED`와 `_CASES`를 바꾸지 않음), `test_an_existing_strategy_that_adopts_a_window_passes_every_value_check`를 시험 전용 `_FaultBase`와 `_WindowedFault`의 자기 표와 `check_*` 직접 호출로 다시 만들고 `BollingerBandBounce`에 기대던 이름을 없앤다(7절) |
| `docs/strategy-authoring-contract.md` | 2.11절의 4.1(turtle 일간 N의 한 문장 포함), 4.4.1, 4.5, 6.6 문장 |
| `docs/fullspec/backtest_v2_detailed_design_database.md` | `INDICATOR_SNAPSHOT.is_warmup` 설명 한 행 |
| `.claude/skills/author-strategy/SKILL.md`, `.claude/skills/verify-strategy/SKILL.md` | 2.11절의 문장(skill마다 turtle 일간 N의 한 문장 포함) |

바뀌지 않는 것: `evidence_schema.py`, `evidence_sink.py`, `catalog_store.py`, `synthetic_dry_run.py`, `runner.py`,
`engine.py`의 warm-up 하한과 turtle N 코드(`_warmup_span`, `_load_histories`, `_prepare_money_management_sources`,
`_turtle_n_from_daily`, `_WARMUP_SPAN_FACTOR`), `core_lib/money_management/policies.py`와 turtle의 시험, `core_lib/strategy/base.py`의
`StrategyMetadata`, `core_lib/strategy/registry.py`, web-api의 `repository.py` 밖의 production 코드(`main.py`, `models.py`), trading-plugins의 `discover_money_management`, `apps/web`, 모든
`pyproject.toml`의 판, 배포된 전략 여덟과 그 문서와 등록 SQL, `docs/samples_for_strategy_agent` 아래의 문서.

**구현 순서.**

1. 호출 순서 시험 둘(`test_an_undeclared_run_keeps_the_baseline_series_call_trace`,
   `test_an_undeclared_session_keeps_the_baseline_series_call_trace`)을 먼저 쓰고, production 파일을 하나도 고치지
   않은 상태에서 돌려 통과시킨다. 그 출력을 QA 기록에 남긴다.
2. core-lib(선언, 해석, 창, 받아들임, 읽기, 등록 비교, 능력), backtest-service, signal-service, trading-plugins(작성
   도구와 `discovery.py`의 id), web-api(`repository.py`의 행 경계와 그 시험), 문서와 skill 순으로 바꾼다.
3. 1의 두 시험은 고치지 않는다. 고쳐야 한다면 선언하지 않은 동작이 바뀐 것이므로 멈추고 보고한다.

---

## 9. 둘째 선택지(상태 저장소)가 필요 없는 이유

첫째 선택지가 막히는 경우는 규칙이 판단 봉보다 `MAX_SERIES_HISTORY_DEPTH − 1`봉 넘게 이전의 일을 기억해야 할 때다.
이슈가 겨냥한 규칙(두 series의 교차, 밴드 돌파 뒤 리테스트, 직전 봉의 영점 조건)은 모두 판단 봉 근처 몇 봉의 series
값과 캔들의 함수이고, 3절이 문서 07의 리테스트를 두 방향 모두 D 4 이상으로 표현했다. 남는 것은 원문이 패턴의
길이를 정하지 않았다는 점이며, 이것은 빈 값을 정하는 일로 기록하면 되고 상태를 둘 이유가 아니다. 의사코드의
`partial_tp_done`은 series 이력이 아니라 포지션 상태라 두 선택지 어느 쪽의 대상도 아니다(3.3절 5). 그러므로 둘째
선택지로 가지 않는다. 이 판단이 뒤집히는 경우는 사람이 문서 07의 리테스트를 "돌파가 얼마나 오래전이든 기억한다"로
읽기로 정할 때뿐이다.

---

## 10. 확인하지 못한 것과 위험

1. 분할 시드가 분할하지 않은 시드와 같은 값을 낸다는 측정은 한 합성 경로와 N = 5에서 한 것이다. 이 설계는 그
   성질에 기대지 않는다(시험의 기대값은 probe 기준표다).
2. `history_depth: 1`을 적은 실행과 적지 않은 실행의 Evidence 해시가 같다는 것은 코드를 읽어 낸 결론이며 신규
   시험으로 확인한다. 기준과의 비교는 호출 순서 시험, 고정 해시, worker의 변경 전후 비교가 맡는다. 호출 순서 시험을
   production 변경 전에 돌리지 않으면 그 시험은 기준을 증명하지 못한다(8절의 순서).
3. 운영 DB에 signal 피드가 읽을 이력이 얼마나 있는지는 확인하지 않았다. 피드 조회에 하한이 없으므로 0.1절 3의
   차이는 그 양에 따라 커진다. depth 1의 다른 timeframe series에만 해당하며 창에는 해당하지 않는다.
4. 화면의 지표 그림이 `is_warmup` 1 행과 같은 시각의 여러 점을 어떻게 그리는지는 실행해 보지 않았다(2.12절은 코드
   읽기). 같은 `feature_ts`의 여러 행은 depth 1의 다른 timeframe series에서도 이미 생기는 일이다. 비교 화면의 depth
   표시와 그림의 `is_warmup` 거르기는 고치지 않는다(11절 "사람의 결정"의 2).
5. 이 문서의 mermaid 다이어그램은 렌더러로 확인하지 않았다.
6. 3.4절의 결론(문서 07의 두 행은 "차이 없음"이 아니라 "빈 값을 정함"이 된다)은 이슈 본문의 닫힘 문구와 다르다.
   이 판단은 2026-12-21에 사람이 확인했다(11절 "사람의 결정"의 A).
7. 다른 timeframe의 창은 Engine이 받고 시험이 증명하지만, author_check가 거부하므로 배포되는 전략은 지금 쓸 수
   없다. 쓰게 하려면 합성 dry run이 그 흐름을 만들고 signal-service가 같은 시드 구간을 쓰도록 바꾸는 일이
   필요하며 이 이슈에서 하지 않는다. 사람이 이 범위를 2026-12-21에 승인했다(11절 "사람의 결정"의 C).
8. 0.1절 3, 4, 5, 6, 7의 기존 차이는 이 이슈에서 고치지 않는다(7은 아래 12). 특히 5(실패한 poll 뒤 같은 봉의 재처리)는 depth
   1에서 상태를 이어 가는 series의 값을 바꿀 수 있으므로 산출물이 달라진다. 이 이슈에서 고치지 않는다(11절 "사람의 결정"의 1).
9. 정의되지 않은 출력의 무한대는 Evidence에서 NaN과 구별되지 않는다. 오늘 등록된 그런 출력(Bollinger
   `percent_b`)은 NaN만 낸다. 무한대를 낼 수 있는 출력이 등록되면 되만들기 규칙이 그 차이를 잃는다.
10. 형식이 틀린 등록 행의 처리(예외 대신 불일치)는 depth 밖의 형식 오류에도 적용된다. 지금 그런 행이 있으면 목록이
    실패하므로 배포된 상태에서는 그런 행이 없다고 보지만, 운영 `signal_db`의 행을 조회하지는 않았다. 목록의 행
    경계(2.1절)는 값마다 미리 검사하는 대신 전략 하나의 registry 조회와 네 단계를 한 번에 가둔다. 가두는 범위는 저장소
    코드의 실수이며 `KeyboardInterrupt`, 요청 취소와 그 밖의 process 제어 신호, 돌아오지 않는 코드, process 상태를
    망가뜨리는 코드는 범위 밖이다. 응답 모델로 바꿀 수 없는 값을 가진 카탈로그 전용 행은 이제 `catalog_only`가 아니라
    `declaration_read_failed`로 보인다. 경계가 가둔 행은 사유 하나로 모이고, 서버 log도 id와 예외 클래스 이름만
    담는다(traceback을 쓰면 실패한 예외를 다시 평가하기 때문이다). 예외 클래스 이름도 `str.__str__`로 기본 `str`로
    바꿔 적으므로 이름이 `str` 하위 클래스여도 그 method는 불리지 않는다. metaclass가 `__name__` 읽기 자체를 바꾼
    클래스는 범위 밖이다. 그래서 경계가 가둔 실패의 원인은 화면과 log만으로는
    좁혀지지 않으며, 원인을 찾으려면 그 전략을 따로 불러 보아야 한다. 선언 읽기의 실패는 main처럼 traceback을 남긴다.
    선언 읽기의 실패를 main과 같은 행(`allowlist_only`, `identity_mismatch`, `declaration_read_failed`)으로 두는 것은
    결정 2를 "모든 단계의 실패가 그 행을 목록에 남기고 HTTP 200을 지킨다"는 격리로 읽은 작업 세션의 해석이며, 관리자가
    2026-12-22에 이 읽기를 확인했다(2.1절과 11.2.2절의 "작업 세션의 해석, 2026-12-22 관리자 확인"). 그래서 main의 목록
    시험은 고치지 않는다. 자금관리 정책의 mode
    (`discover_money_management`)도 `str` 하위 클래스를 그대로 key로 쓰는 같은 모양이지만, 전략 목록의 행이 아니고
    결정 2의 범위 밖이므로 이 이슈에서 바꾸지 않는다. `discover_strategies`가 fault 문구를 만들 때 import에 실패한
    모듈의 예외를 `str`로 바꾸고(`discovery.py` 92행) 클래스 이름을 f-string에 넣는 것도 main 그대로다. 이것은 web-api가
    시작할 때의 일이고 목록의 행이 아니므로 이 이슈에서 바꾸지 않는다.
11. backtest와 signal 생성의 창이 같다고 말하는 것은 2.7절 3의 정의 P(P1–P5)가 모두 성립할 때뿐이다. P가 깨진
    실행(P2: `explicit`로 실행 timeframe에 series를 더하거나 `all`로 실행 timeframe의 선택을 바꾼 실행. 정책 요구가
    signal 생성과 같아도 깨진다, P3: signal 생성의 정책(자금관리를 지원하는
    전략은 manual, 지원하지 않는 전략은 없음)과 실행 timeframe의 warm-up 요구가 다른 자금관리 설정, P4: signal 세션이
    판단한 봉과 다른 시각에 시작한 실행 등)은 거부하지 않으며, 창과 판단 봉 값이 signal과
    다를 수 있다. 확인은 Evidence의 `resolved_indicators_json`(목록 끝의 정책 `1d` 요구 항목을 뺀 실행 timeframe
    항목, 2.7절 3), `warmup_candles`, `period_start`로 검증자가 한다. `resolved_indicators_json`의 비교는 P2가 깨졌음을
    보일 수 있을 뿐 그것만으로 P2를 증명하지 못한다. backtest의 정책과 signal 생성의 정책이 가져오는 series가 다를 수
    있기 때문이다(turtle로 돈 1d 실행에 `explicit`로 `ATR(period=14)`를 더한 실행). 그래서 검증자는 `indicator_mode`와,
    `explicit`이면 남은 항목이 전략 선언과 `_money_management`가 가리키는 정책의 `"strategy"` 요구뿐인지도 본다. 이
    한계는 2026-12-21에 사람이 받아들였다(11절 "사람의 결정"의 B).
12. 실패한 `rewarm`의 재시도는 창을 가진 세션에서 `_last_close` 이전에 실패한 경우에만 생긴다. 창이 없는 세션은
    `_last_close` 이전에 실패한 `rewarm` 뒤에 지금처럼 멈춘다(0.1절 7). `_last_close` 뒤의 실패는 두 세션 모두 표시를
    남기지 않으며, 다음 poll이 지금처럼 그 cursor에서 poll의 기존 검사를 거친다. 그 poll도 공백 보고나 새 봉 둘
    이상을 만나면 기존 복구 예외로 다시 `rewarm`을 부른다. 실패한 판단 봉의 신호는 다시 만들어지지 않는다. 모든 세션에 같은 복구를 두는 것은 선언하지 않은 signal 세션의 오류 경로를 바꾸는 일이라 이 이슈에서 하지 않는다(11절
    "사람의 결정"의 1). 창을 가진 세션의 다시 데우기가 계속 실패하면 poll마다 다시 시도하고 오류를 기록한다.
13. D 2 이상을 선언한 전략은 그 흐름의 warm-up이 늘어 같은 흐름의 다른 한 종목 series(정책이 읽는 ATR 포함)의 값이
    D가 없을 때와 다를 수 있다(2.6절). paired series는 시드가 맞물린 쌍의 마지막 W개로 정해져 있어 바뀌지 않는다.
    depth의 영향은 같은 흐름의 series에 그치지 않을 수 있다. turtle 자금관리의 일간 N은 실행이 시작되기 전에 Engine이
    읽어 둔 일봉 목록의 처음부터 계산되고, 선언한 `history_depth`는 그 목록에 실행 시작 전의 일봉이 몇 개 들어가는지를
    바꿀 수 있다. 그러므로 선언이 다른 실행 사이에서는 N이 다를 수 있으며, 같은 N을 가정해서는 안 된다. N의 식과,
    판단에 판단 봉 마감 시각까지 마감된 일봉의 N만 쓰는 규칙은 바뀌지 않는다. N이 다르면 그것을 따르는 손절 거리와
    수량도 달라질 수 있고, 손절에서의 계획 손실은 위험 예산 그대로다. 이 의존은 main에도 있으며 depth는 읽히는 일봉의 수를
    바꿀 수 있는 길을 하나 더한다. depth를 선언하지 않은 전략의 N은 이 이슈로 바뀌지 않는다. 사람은 코드를 그대로 두고
    이것을 문서에만 적기로 정했다(2.6절, 11.2.3절). turtle에는 새 type, 호출 흐름, 결정이 없으므로 새 다이어그램과 새
    시험이 없고, 지킬 성질은 이미 있는 시험이 고정한다(2.6절의 목록, 7절). 이것은 그 전략의 결과를 바꾸는 성질이므로
    전략 작성자와 검증자가 알아야 하며, 규범 문서와 두 skill에 같은 뜻의 한 문장으로 적는다(2.11절).
14. 규범 문서 4.3절은 정책이 요구하는 capability를 전략이 제공하지 않으면 Adapter Manager가 생성 단계에서 실패해야
    한다고 적지만, `create_runtime`은 `requires_signal_exit`와 `supports_signal_exit`의 짝만 확인하고
    `supports_external_stop`과 `supports_external_take_profit`은 읽지 않는다(0.2절). 그래서 manual을 붙이는 시험
    전용 전략이 두 자리를 빠뜨려도 시험은 통과한다. 7절의 공통 조건이 두 자리를 명시하는 이유이며, 그 확인을
    manager에 더하는 것은 이 이슈의 범위 밖이며 하지 않는다(11절 "사람의 결정"의 3).

---

## 11. 설계 리뷰 기록

검토자는 Codex(`gpt-6.2-sol`, reasoning effort xhigh)이고 출력 머리말의 `model:`과 `reasoning effort:`를 매 회차 확인했다.
전체 검토는 한 번이고, 그 뒤는 앞 회차에서 해결되지 않았다고 한 Blocking 항목과 고친 문장만 확인했다.

| 회차 | 범위 | Blocking 수 | 처리 |
|---|---|---|---|
| 1 | 설계 전체 | 11 | 아래 표의 항목 전부를 저장소 코드와 대조해 받아들였다 |
| 2 | 1회차 Blocking의 확인 | 6 | 해결되지 않은 셋(병렬 일치 문구, 등록 행 시험, 시험 주입 위치)과 새 셋(등록 비교의 해시 불가 값, 공통 시험의 중복 선언 길이, 실패한 rewarm 뒤 세션)을 고쳤다 |
| 3 | 2회차의 확인 | 4 | 일치 조건을 정의 P 하나로 모으고, 공통 규범 검사(`test_strategy_contract_suite.py`)의 timeframe 정규화, paired 시드 문구, rewarm 순서도를 고쳤다 |
| 4 | 3회차의 확인 | 3 | manual 정책을 기준으로 정의 P의 P2와 P3를 고치고, 깊이 1의 값 모양과 실패한 rewarm 뒤 poll을 고쳤다 |
| 5 | 4회차의 확인 | 3 | 시험용 전략의 decision contract, 선택(indicator_mode) 조건, 공통 시험의 정책 병합을 고쳤다 |
| 6 | 5회차의 확인 | 3 | P2 근거 문구, 일봉 정책 행 제외, 시험용 manual 전략의 외부 stop 지원 표시를 고쳤다 |
| 7 | 6회차의 확인 | 1 | Evidence 비교는 P2가 깨졌음을 보이는 필요 시험일 뿐 성립을 증명하지 않는다고 고쳤다 |
| 8 | 7회차의 확인 | 0 | 해결됨. 새 Blocking 없음 |

**내가 소유한 지적(틀린 것은 내 설계 주장이었다).** 1회차의 5(`series_resolution.py`의 의존 범위와 `timeframe_duration` 위치),
6(`all` mode가 다른 timeframe 선언을 고르지 않아 깊이를 조용히 버림), 12(등록 행 비교가 잘못된 깊이에서 목록 전체를 깨뜨림)는
작업 세션이 코드로 직접 확인했고, 나머지도 설계 agent가 코드와 대조해 모두 사실로 확인했다. 기각한 Blocking은 없다. 일부만
받아들인 것은 다음과 같다. 이 설계는 paired series의 깊이 2 이상을 거부하는 쪽으로 결정해 1회차의 1을 없앴고, 실행 timeframe이
아닌 series의 깊이는 signal 생성에서 거부한다. 실패한 poll의 이중 갱신과 depth 1의 두 경로 차이는 이 이슈에서 고치지 않고 0.1절에
기록했다.

**사람의 판단이 필요했던 것(아래 "사람의 결정"에서 확인되었다).** 3.4절의 결론(문서 07의 두 행은 "차이 없음"이 아니라 "빈 값을 정함"이 된다)과, 일치가 정의 P의 조건
아래에서만 보장된다는 점(목표 문장의 "backtest와 signal 경로에서 같게"는 이 조건을 붙여 읽어야 한다)이다.

### 11.1 코드 리뷰에서 확정되어 설계 본문과 달라진 것

코드 리뷰(Codex, `gpt-6.2-sol`, xhigh)는 첫 회차에서 Blocking 3, 확인 회차에서 Blocking 2, 마지막 확인 회차에서 Blocking 0이었다.
코드 리뷰의 지적을 고치면서 설계 본문(2절과 4절의 다이어그램)과 달라진 곳은 다음 셋이며, 구현을 읽는 사람은 본문 대신 이
절을 따른다. 다만 2는 2026-12-22에 2.1절의 목록 행 경계로 바뀌었으므로 따르지 않는다(11.2.2절).

그 뒤 PR #113의 최종 코드 리뷰(Codex, `gpt-6.2-sol`, xhigh, 2026-12-21)는 Blocking 3(turtle의 일간 N, 공통 검사의
회귀 시험, 목록의 HTTP 500)이었고, 이어진 확인 회차 셋은 Blocking 2, 1, 4였다. 마지막 확인 회차는 공통 검사의 회귀
시험(배포된 전략이 창을 선언하면 깨지는 단언)과 목록의 HTTP 500(나중 읽기에서 예외를 내는 depth)을 해결되지 않은
것으로 남기고, 새 Blocking 둘(`__str__`이 실패하는 `SystemExit` 하위 클래스, `StrategyMetadata`가 받는 `[3]`과
`1.5`)을 더했다. turtle의 일간 N을 포함한 남은 지적 다섯은 사람이 2026-12-22에 결정했다(11.2.2절).

1. **창의 값은 붙잡을 때 복사한다.** `core_lib.series.history`에 `capture_series_value(value)`(dict면 복사하고 숫자면 그대로)가 있고,
   `seed_and_buffer(state, candles, updates, check, *, windowed)`가 `windowed`가 참일 때만 그것을 쓴다. Engine의 `_update_indicators`와
   signal 생성의 `_process`도 창이 있는 key에만 같은 복사를 하고, 복사한 같은 객체를 현재 값, 창, 미뤄 둔 Evidence 행이 함께
   쓴다. 이유는 상태가 돌려준 dict를 다음 `update`에서 다시 쓰는 구현이 앞 봉 값을 덮어쓸 수 있기 때문이다. 깊이를 선언하지 않았거나
   1인 series는 지금처럼 상태가 돌려준 객체를 그대로 받는다(`OrderedDict`의 형식도 바뀌지 않는다).
2. **(2026-12-22에 대체됨) 등록 행이 전략 클래스 없이 잘못된 선언을 가진 경우.** 한때 `StrategyRepository._database_option`이
   선언을 읽지 못한 행과 카탈로그에만 있는 행의 `required_indicators`를 응답 모델과 같은 검사(`TypeAdapter`로 검사하고
   직렬화)에 값마다 미리 통과시키고, 통과하지 못하면 경고를 남기고 빈 목록으로 보이며 기존 사유를 그대로 두었다. 이 값마다의
   검사는 목록을 지키지 못했다(나중 읽기에서 예외를 내는 값, `__str__`이 실패하는 `SystemExit`, `StrategyMetadata`가 받는
   `[3]`과 `1.5`가 응답 단계에서 HTTP 500을 냈다). 그래서 사람의 결정 2(11.2.2절)에 따라 없애고, 2.1절의 목록 행 경계가
   대신한다. 그 경계에서 이런 행의 사유는 `declaration_read_failed`다.
3. **author_check 단계 2.** 지원하는 timeframe이 모두 잘못된 경우 `timeframe-format` 발견만 돌려주고, 창 거부 검사는 해석에 성공한 선언에만
   한다(5.6절의 "해석 성공" 가지와 같다).

### 11.2 사람의 결정

이 문서의 다른 절이 '11절 "사람의 결정"'의 A, B, C 또는 1부터 4까지를 가리키면 11.2.1절의 항목이다. 11.2.2절의 항목은
"결정 1"처럼 적는다. 11.2.3절은 같은 날 결정 1을 바꾼 나중 결정이다.

#### 11.2.1 사람의 결정(2026-12-21)

작업 세션이 위 검토 결과와 남긴 지적을 관리자에게 보냈고, 관리자가 사용자의 결정을 그대로 전달했다.

**받아들인 읽기 셋.**

- **A.** 문서 07 기록표의 리테스트 행 둘(341행과 344행)은 "능력 부재로 강제됨"에서 벗어나되 "차이 없음"이 아니라 "빈 값을 정함"과
  "값은 원문대로이나 정의는 채움"이 된다(3.4절). 닫힘 조건은 깊이 N 안에서 문서 07의 규칙을 표현하는 능력 시험으로 충족한다.
- **B.** backtest와 signal 생성이 같은 창을 넘기는 것은 2.7절 정의 P의 다섯 조건이 성립할 때뿐이다. 목표 문장의 "identically"는
  이 조건 아래의 뜻으로 읽는다.
- **C.** 배포되는 전략이 쓸 수 있는 창은 실행 timeframe의 한 종목 series(D 최대 100)뿐이다. 다른 timeframe의 창은 author_check와
  signal-service가 거부하고 paired series의 창은 거부된다(10절 7).

**남긴 지적의 판단.** 어느 것도 다른 이슈로 미루지 않는다.

1. 0.1절 3부터 7까지의 기존 차이는 이 이슈에서 고치지 않는다. 깊이 1인 기존 동작을 바꾸는 일이라 선언하지 않은 전략의 입력과
   Evidence가 달라진다. 이슈로 등록할지는 관리자가 사용자와 따로 정한다.
2. web(비교 화면의 depth 표시, 지표 그림의 preload 점)은 고치지 않는다. 값과 시각은 Evidence에 기록된 그대로이고, depth를 선언한
   배포 전략이 없으며, depth를 선언하는 첫 전략을 작성하는 회차의 화면 실행에서 확인하게 된다. 이것은 다른 이슈로 미루는 것이
   아니다.
3. manager가 `supports_external_stop`과 `supports_external_take_profit`을 확인하지 않는 것(10절 14)은 1과 같은 이유로 고치지
   않는다.
4. 배포된 전략 여덟의 docstring이 `series.history_depth`를 인용하는 것은 승인된 범위에 따라 고치지 않는다.

#### 11.2.2 사람의 결정(2026-12-22)

작업 세션이 PR #113의 최종 코드 리뷰에서 남은 지적(11.1절 끝)을 관리자에게 보냈고, 관리자가 사용자의 결정을 그대로
전달했다. 자동 응답이 아니라 사용자의 결정이다.

**결정 1 (turtle의 일간 N, 최종 리뷰의 1).** 코드는 그대로 둔다. 처음 전달된 결정은 영향을 기록하고 고정 시험 둘로
고정하며, N이 바뀌는 정확한 조건과 관리자가 계산한 한계를 적으라는 것이었다. 같은 날의 나중 결정이 시험 둘과 정확한
조건을 적으라는 지시를 철회했다(11.2.3절). 남은 내용은 다음과 같다.

- 기록할 사실: 2.6절의 문단. turtle의 일간 N은 실행이 시작되기 전에 읽어 둔 일봉 목록의 처음부터 계산되고, depth는
  그 목록에 실행 시작 전의 일봉이 몇 개 들어가는지를 바꿀 수 있으므로, 선언이 다른 실행 사이에서 같은 N을 가정하지
  않는다. N의 식과 판단 봉 마감까지 마감된 일봉의 N만 쓰는 규칙은 그대로다. 손절 거리와 수량은 N을 따르고 손절에서의
  계획 손실은 위험 예산 그대로다. 이 설계는 이 사실을 코드와 대조해 2.6절에 적었다.
- 이 의존은 main에 이미 있다(main에서도 선언한 series에 따라 읽히는 일봉의 수가 달라질 수 있다). depth는 그 수를 바꿀
  수 있는 길을 하나 더한다.
- 적는 곳: 이 문서의 2.6절과 10절 13, 이 절, `docs/strategy-authoring-contract.md`, `.claude/skills/author-strategy/SKILL.md`,
  `.claude/skills/verify-strategy/SKILL.md`(문장은 2.11절).

**결정 2 (전략 목록, 최종 리뷰의 3과 넷째 확인 회차의 새 Blocking 둘).** 값마다의 검사 대신 행 하나의 경계를 둔다.

- `StrategyRepository.list`의 두 경로(`_database_option`, `_code_registry`)에서 전략 행 하나마다 경계 하나가 전략 코드에서 온
  것을 평가하는 모든 단계(선언 읽기, 대조, 응답 행 만들기, 순수 JSON 값으로 바꾸기)를 덮는다. 잡는 것은 main이 같은
  목적으로 이미 쓰는 `(Exception, SystemExit)`이다(`discovery.py`, `repository.py`, `reconciliation.py`).
- 안에서 무엇이든 예외를 내면 그 전략은 순수 값만으로 만든 최소 행(`runnable` False, 기존 사유 `declaration_read_failed`)이
  되고 실패는 서버 log에 남는다. 처리기는 실패한 객체를 다시 평가하지 않는다(감싸지 않은 `str(error)` 등). 다른 행은
  그대로 돌아온다. 새 사유 값과 `apps/web`의 변경은 없다.
- 경계 밖에서는 이미 바꾼 순수 값만 쓰므로 응답을 검증하고 쓸 때 전략 코드의 것이 다시 평가되지 않는다. 만드는 방법은
  설계가 정한다(2.1절: `model_validate_json(model_dump_json())`).
- 경계가 대신하는 값마다의 검사(`_encode_as_the_response`와 그 보조 함수)를 없앤다. 등록 값의 형식이 틀리면 불일치
  문구를 낸다는 2.1절의 대조 규칙은 둔다. `reconciliation.py`의 `_error_text`는 리뷰가 재현한 `SystemExit` 경우에도
  안전하게 한다.
- `StrategyMetadata`의 검사는 이 이슈에서 강화하지 않는다. `supported_timeframes=[3]`과 `min_history=1.5`는 HTTP 200과
  실행할 수 없는 행이 되고 건강한 행은 그대로여야 한다. 경계가 `StrategyMetadata`를 바꾸지 않고 이것을 덮지 못하면 멈추고
  보고한다. 이 설계는 덮을 수 있음을 읽기 전용 모의 구현으로 확인했다(2.1절).
- 경계의 범위를 2.1절에 적는다: 전략 모듈은 저장소 코드이며 경계는 그 코드의 실수를 가두고 적대적인 코드를 가두지
  않는다. 가두지 않는 것은 `KeyboardInterrupt`, 요청 취소와 그 밖의 process 제어 신호, 돌아오지 않는 코드, process 상태를
  망가뜨리는 코드다. 이 범위를 Codex 요청문에 넣어, 범위 밖의 지적은 Blocking이 아니라 범위 밖으로 보고되게 한다.
- 시험(두 목록 경로 모두): 리뷰의 재현 넷(나중 읽기에서 필드가 예외를 내는 depth, `__str__`이 예외를 내는 `SystemExit`
  하위 클래스, `supported_timeframes=[3]`, `min_history=1.5`)이 각각 HTTP 200, 그 행은 실행할 수 없음, 건강한 행은
  그대로이고, 네 단계 각각에 넣은 실패도 같은 방식으로 갇힌다(7절).
- 설계가 이 결정을 읽은 방식(설계 확인에서 드러나 정한 것):
  - "안에서 무엇이든 예외를 내면"을 선언 읽기의 실제 실패에 어떻게 적용하는지는 사용자의 결정이 정하지 않았다. 이
    설계의 읽기는 작업 세션의 해석이며, 아래 "작업 세션의 해석, 2026-12-22 관리자 확인" 문단에 적는다. 관리자는
    2026-12-22에 이 읽기를 확인했다(11.2.3절).
  - "처리기는 실패한 객체를 다시 평가하지 않는다"는 경계의 처리기와 `_malformed`에 적용하며, 두 log 모두 `exc_info`
    없이 id와 예외 클래스 이름만 적는다. traceback을 쓰는 log는 실패한 예외의 `__str__`을 부르고 `__notes__`의 순회에서
    난 `SystemExit`을 밖으로 내기 때문이다. 예외 클래스 이름은 `_error_class_name`(`str.__str__(type(error).__name__)`)으로
    기본 `str`로 바꿔 적는다. 이름 자체가 `str` 하위 클래스일 수 있고, 그 이름을 그대로 `%s`에 넘기면 logging이 그
    이름의 `__str__`을 부르기 때문이다(2.1절). 선언 읽기의 main 처리기는 main의 시험이 `exc_info`를 단언하므로 그대로
    둔다.
  - "다른 행은 그대로 돌아온다"를 지키려고 registry 조회를 경계 안에 넣고, 경계 밖의 id 정렬이 전략 코드를 부르지
    않도록 `discover_strategies`가 `str`인 id를 기본 `str`로 바꾼다(2.1절의 id). 결정의 범위가 가두지 않는 것에 `str`
    하위 클래스인 id가 들지 않기 때문이다.

> **작업 세션의 해석, 2026-12-22 관리자 확인(결정 2의 "안에서 무엇이든 예외를 내면").** 이 문단은 사용자의 결정이
> 아니라 작업 세션(worker)의 해석이며, 관리자가 2026-12-22에 확인했다.
>
> - **요구를 읽은 방식.** 결정 2의 요구를 가두기로 읽는다. registry 조회와 네 단계의 어느 실패든 그 전략의 행은 목록에
>   남고(`runnable` False), 응답은 HTTP 200이며, 다른 행은 그대로다.
> - **실제 선언 읽기의 실패는 지금의 갇힌 행을 지킨다.** `get_metadata()`나 `get_parameter_schema()`의 실제 실패는 선언
>   읽기 안의 main 처리기가 이미 가두고 있으므로 그 행은 지금 그대로다. 코드 경로는 `allowlist_only`(`strategy_version`은
>   클래스의 `VERSION`), 카탈로그 경로는 `identity_mismatch` 또는 카탈로그 행의 값으로 채운 `declaration_read_failed`이며,
>   log도 main의 문구와 `exc_info`다.
> - **최소 행이 되는 것.** 그 처리기가 잡지 않는 실패만 최소 행이 된다. 조회(카탈로그 경로의 `KeyError`는 빼고), 처리기
>   자신의 log 호출이 낸 예외, 대조, 응답 행 만들기, 순수 값으로 바꾸기에서 빠져나온 예외다.
> - **이렇게 읽은 이유.** main의 `test_code_registry_isolates_and_logs_each_declaration_failure`와
>   `test_declaration_errors_and_system_exit_are_isolated_from_other_rows`가 이 행(`allowlist_only`, `identity_mismatch`,
>   채워진 `declaration_read_failed`), log 문구와 `exc_info`, 사유의 순서, `VERSION` "9.9.9"를 고정하고, 0.5절은 main의
>   시험을 고치지 않기로 했다. 두 행 모두 실행할 수 없고 HTTP 200이며 건강한 행은 그대로이므로 결정의 시험 요구는
>   성립한다.
> - **관리자의 확인(2026-12-22).** 관리자는 이 읽기를 확인했다. main의 처리기가 이미 가두는 실제 선언 읽기의 실패는
>   main의 행, log, 사유 순서를 지키고, 그것을 고정하는 main의 시험은 바뀌지 않는다. 최소 행은 행 경계까지 빠져나온
>   실패에만 쓴다. 결정 2의 뜻은 한 전략의 어떤 실패도 목록 전체를 실패시키지 않고, 그 전략은 실행할 수 없는 행으로
>   보이며, 다른 행은 그대로라는 것이다. 그래서 실제 선언 읽기의 실패까지 최소 행으로 바꾸는 대안은 택하지 않는다.

**결정 3 (공통 검사의 회귀 시험, 최종 리뷰의 2).** 그 회귀 시험은 배포된 전략의 선언에 기대면 안 된다(넷째 확인
회차의 2: `bollinger-band-bounce`가 창을 선언하면 단언이 깨진다). 이 파일이 다른 곳에서 하듯 시험 전용 전략으로
만든다(7절).

**절차.**

- 설계를 먼저 고친다(2.1, 10, 11.2절과 시험 계획 표). Codex가 바뀐 절을 확인한 뒤 구현하고 QA 전체를 돌린다. Codex가
  4251d0b 이후의 고친 diff 전체를 리뷰하고 남은 지적 다섯(최종 리뷰의 1, 2, 3과 새 둘: `SystemExit`의 `__str__`,
  `StrategyMetadata`의 경우)을 확인한다. 그 뒤 새 시험이 일부러 깨뜨린 것을 잡는지 확인하고(더한 시험의 인수 시험,
  단계 7) `docs/acceptance-issue-66.md`를 고친다.
- 아직 맞는 커밋하지 않은 수정은 둔다(Codex가 해결로 표시한 Non-blocking 둘: 규범 문서와 author-strategy skill의 finding
  이름 문구, depth 1 signal 시험의 ATR fixture). 알려진 문서 오류는 Non-blocking이어도 push 전에 고친다.
- 수렴 규칙: 이어진 두 Codex 확인이 모두 Blocking 0이 아니면 셋째 수정 회차를 시작하지 않고 멈추고 묻는다.

**이 결정으로 고친 이 문서의 곳.** 0.3절과 0.4절, 2.1절(규칙 표의 두 행, 등록 행 비교의 code block, `_error_text`와
`_malformed`의 log, 목록의 행 경계와 행을 정하는 규칙, 순수 값의 왕복, 경계의 처리기, discovery의 id), 2.6절(turtle의
일간 N 문단, 11.2.3절의 변경을 따름), 2.11절(규범 문서와 두 skill의 turtle 문장 하나씩, 그리고 커밋하지 않은 수정과 맞춘
4.4.1절과 author-strategy 3절의 finding 이름 문구), 2.12절, 4절(`StrategyRepository`, `_DeclarationRead`, `web_api_repository`, `StrategyOption`,
reconciliation의 새 함수, `trading_plugins_discovery`, `InProcessStrategyRegistry`), 5.6절의 참가자 이름, 5.8절(신규),
6.10절, 6.15절(신규), 7절(새 행과 바뀐 기대값), 8절, 10절의 10과 13, 11.1절(2를 대체됨으로 표시하고 최종 리뷰의
경과를 더함), 이 절, 11.2.3절, 11.3절부터 11.5절. 11.2.1절의 2026-12-21 항목 가운데 이 결정과 어긋나는 것은 없다(그 3은 manager의 external
stop 확인에 관한 것이다).

#### 11.2.3 결정 1의 변경(2026-12-22, 나중)

관리자가 같은 날 사용자의 나중 결정을 그대로 전달했다. 자동 응답이 아니라 사용자의 결정이다. 결정 1은 "문서와 시험"에서
"문서만"으로 바뀌었다.

- **철회한 것.** 결정 1의 고정 시험 둘과, N이 바뀌는 정확한 조건을 적으라는 지시다.
- **이유(사용자).** 실행 시작 전에 읽은 일봉의 수가 다르면 N이 달라질 수 있다는 것은 식에서 바로 나오는 사실이라 시험이 필요
  없다. 지켜야 할 것은 이 branch에 이미 시험이 있다. N의 식은
  `test_turtle_n_uses_only_finalized_candle_values_and_wilder_update`, 미래 참조 없음은
  `test_turtle_sized_from_the_last_daily_bar_closed_by_the_decision`과
  `test_vessel_turtle_uses_only_prior_finalized_daily_n_and_records_plan`, depth가 그 흐름의 warm-up을 늘리는 것은
  `test_history_depth_extends_the_warmup_of_its_stream`과 `test_required_bars_and_preload_updates_follow_the_declared_depth`가
  고정한다. 다섯 이름은 `services/` 아래에서 모두 찾아 확인했다(파일은 2.6절).
- **설계에 적는 것.** depth의 영향을 그 흐름에 한정하던 문장을 고치고, 경우의 목록이 아닌 메커니즘의 문단 하나로
  바꾼다(2.6절, 10절 13). 어떤 조건에서만 N이 바뀐다는 주장과 원인의 전체 목록은 적지 않는다.
- **설계에서 없앤 것.** 앞선 수정 회차가 철회된 지시를 따르려고 더한 turtle 일간 입력의 경우 표, 하한을 풀고 일봉을 새로
  읽는 경우의 규칙, turtle 흐름도, 여러 경우로 나눈 시험과 그 시험의 피드 fixture, 그 시험 계획 행과 구현 파일 목록의
  항목이다. turtle에는 이 이슈에서 새 type, 호출 흐름, 결정이 없으므로 새 다이어그램과 새 시험이 없다(2.6절).
- **규범 문서와 두 skill.** 같은 뜻의 한 문장씩이다. 2.11절이 앞서 정했던 turtle의 긴 문장들은 이 한 문장으로 바뀐다.
  문서와 skill은 구현 단계에서 고친다.
- **셋째 설계 확인의 지적.** Blocking(맞물린 쌍의 부족도 하한을 풀게 하는데 열거한 규칙에 없음)과 turtle 흐름도에 관한
  Non-blocking은 열거한 규칙을 없애면서 끝난다. discovery의 hash 실패 경로에 전용 시험이 없다는 Non-blocking은
  고친다(11.5절).
- **그대로인 것.** 결정 2와 3, 목록 경계의 범위와 한계는 그대로다. turtle의 코드와 시험은 바꾸지도 더하지도 않는다.
- **관리자의 확인.** 같은 전달에서 관리자는 결정 2에 대한 작업 세션의 해석(2.1절)을 확인했다. main의 처리기가 이미 가두는
  실제 선언 읽기의 실패는 main의 행, log, 사유 순서를 지키고 그것을 고정하는 main의 시험은 바뀌지 않는다. 최소 행은 행
  경계까지 빠져나온 실패에만 쓴다. 결정 2의 뜻은 한 전략의 어떤 실패도 목록 전체를 실패시키지 않고, 그 전략은 실행할 수
  없는 행으로 보이며, 다른 행은 그대로라는 것이다.

### 11.3 2026-12-22 설계 수정의 확인(Codex)

Codex(`gpt-6.2-sol`, xhigh)가 11.2.2절의 결정으로 바뀐 절을 확인했고, Blocking 7과 Non-blocking 1을 냈다. 설계 agent가 각
지적을 이 저장소의 코드와 읽기 전용 메모리 probe로 다시 확인했다. 여덟 모두 사실이었고 모두 이 설계의 잘못이었다.
기각한 지적은 없다.

| 지적 | 판단 | 설계의 잘못과 고친 곳 |
|---|---|---|
| 1. turtle 일간 입력의 규칙(Blocking) | 받아들임, 뒤에 대체됨 | 설계가 turtle의 일간 입력이 늘어나는 경우를 틀리게 적었다(옮겨 간 구간의 원천이 비면 일봉이 같고, 이른 하한이 기준 실행에서 하한을 풀지 않게 하면 일봉이 준다). 그때 경우의 규칙, 흐름도, 시험을 더했으나, 11.2.3절의 변경으로 그것을 모두 없애고 경우를 열거하지 않는 메커니즘의 문단(2.6절)으로 바꾸었다 |
| 2. 비교의 기준(Blocking) | 받아들임, 뒤에 대체됨 | 2.11절과 10절 13이 하한이 옮겨 가는 조건의 비교 기준을 "다른 모든 흐름"으로 잘못 적었다(같은 흐름의 전략 `min_history`도 기준에 든다). 그 조건의 서술은 11.2.3절의 변경으로 없앴다 |
| 3. `str` 하위 클래스인 전략 id(Blocking) | 받아들임 | 2.1절이 registry의 key를 기본 `str`로 보았다. discovery는 하위 클래스를 그대로 key로 두고 `list()`가 경계 밖에서 정렬한다. 범위 밖으로 둘 근거가 없으므로 `discover_strategies`가 id를 `str.__str__`로 바꾸게 했다(2.1절, 4절, 5.8절, 6.15절, 7절, 8절) |
| 4. 실패의 log가 예외를 다시 평가함(Blocking) | 받아들임 | 2.1절이 `_LOGGER.exception`과 `exc_info`가 안전하다고 적었다. traceback은 `__str__`을 부르고, `__notes__`의 순회에서 난 `SystemExit`은 log 밖으로 나간다(Python 3.12.16에서 확인). 경계의 처리기와 `_malformed`의 log를 id와 예외 클래스 이름만 적게 고치고, 7절에 `__str__`, `__repr__`, `__format__`을 세는 단언을 두었다 |
| 5. 실제 선언 읽기의 실패와 주입한 실패의 행(Blocking) | 받아들임 | 설계가 두 경우의 행을 하나의 규칙으로 적지 않았다. "예외를 잡은 곳이 행을 정한다"를 2.1절의 표로 적고, 실제 실패의 시험을 7절에 더했다. 실제 실패의 행은 main과 같다(11.2.2절의 읽기. 다음 확인에서 이 읽기는 작업 세션의 해석으로 다시 적었고, 관리자가 2026-12-22에 확인했다, 11.4절과 11.2.3절) |
| 6. registry 조회의 실패가 시험되지 않음(Blocking) | 받아들임 | 7절의 주입 시험이 선언 읽기부터 시작했다. 조회 자리(카탈로그 경로의 `KeyError`와 다른 예외, 코드 경로의 모든 예외)를 더했다 |
| 7. 회귀 시험이 배포된 선언에 닿음(Blocking) | 받아들임 | 공통 검사의 시험이 `_DISCOVERED`와 `_CASES`에 넣어 배포된 전략 전체의 검사를 돌렸고, HTTP 시험이 `with TestClient(app)`로 lifespan에 들어가 배포된 registry를 만들었다. 공통 검사는 자기 표와 `check_*` 직접 호출로, HTTP 시험은 `with` 없는 `TestClient(app)`로 바꾸었다(둘 다 probe로 확인) |
| 8. JSON 왕복의 서술(Non-blocking) | 받아들임 | `model_dump_json()`은 `str`을 돌려주는데 2.1절과 5.8절이 bytes라고 적었고, 응답이 바꾸지 않을 때와 같다고 적었다. `inf`인 `envelope_tolerance`는 왕복에서 실패해 최소 행이 된다. 2.1절과 5.8절을 고쳤다 |

지적 밖에서 설계 agent가 더한 것 하나: `_error_text`가 `str(error)`의 결과를 `str.__str__`로 바꾼다. `__str__`이 `str`
하위 클래스를 돌려주고 그 `__format__`이 `SystemExit`을 내면 `_malformed`의 f-string에서 예외가 밖으로 나가는 것을
재현했기 때문이다(2.1절).

### 11.4 2026-12-22 설계 수정의 둘째 확인(Codex)

Codex(`gpt-6.2-sol`, xhigh)가 11.3절의 수정을 다시 확인했고, 11.3절의 2, 3, 4, 6, 7, 8을 해결로 표시했다. 남은 것은
Blocking 3(1, 5, 9)과 Non-blocking 6(10–15)이다. 설계 agent가 각 지적을 이 저장소의 코드와 읽기 전용 메모리 probe로
다시 확인했다. 아홉 모두 사실이었고 기각한 지적은 없다. 5를 뺀 여덟은 이 설계의 잘못이다. 5는 사실 서술은 맞았지만,
설계가 자기의 읽기를 사용자의 결정 아래 확정된 것처럼 적은 것이 잘못이었다.

| 지적 | 판단 | 설계의 잘못과 고친 곳 |
|---|---|---|
| 1. 한쪽만 하한을 푸는 turtle 규칙(Blocking) | 받아들임, 뒤에 대체됨 | 설계의 여러 곳이 한 실행만 하한을 풀 때 일봉이 "는다", "준다"로 단정했으나 같을 수도 있었다. 그때 서술을 "늘 수도, 줄 수도, 같을 수도 있다"로 맞추었으나, 11.2.3절의 변경으로 그 규칙의 서술을 모두 없앴다 |
| 5. 실제 선언 읽기의 실패(Blocking) | 사실은 확인함. 행동은 바꾸지 않음(작업 세션의 결정, 2026-12-22 관리자 확인) | Codex의 사실(실제 `get_metadata()` 실패가 HTTP에서 코드 경로 `allowlist_only`, 카탈로그 경로 `identity_mismatch`나 채워진 `declaration_read_failed`가 됨)은 맞다. 작업 세션은 이 행동을 바꾸지 않기로 했다. main의 시험이 그 행과 log를 고정하기 때문이다. 설계는 이것을 "결정 2를 읽은 방식"으로 확정해 적었으므로, 2.1절과 11.2.2절에 "작업 세션의 해석" 문단을 두고 관리자의 확인을 구했다. 0.3절, 2.1절의 표, 2.12절, 4절의 note, 5.8절, 6.15절, 7절, 8절, 10절 10에 같은 표시를 두었다. 관리자는 2026-12-22에 이 읽기를 확인했고(11.2.3절), 그 표시는 모두 "2026-12-22 관리자 확인"이 되었다 |
| 9. 예외 클래스 이름이 대체 문구에서 빠져나감(Blocking) | 받아들임 | 2.1절은 예외 클래스 이름을 Python이 둔 이름이라 안전하다고 보고 metaclass만 범위 밖으로 두었다. 보통의 `type`으로도 이름이 `str` 하위 클래스일 수 있고, `%s`의 log가 그 `__str__`에서 `SystemExit`을 내 처리기가 `_unlisted_option`에 이르지 못하며, `_error_text`는 하위 클래스를 돌려주었다(probe에서 재현했다). 두 서비스에 `_error_class_name`(`str.__str__(type(error).__name__)`)을 두어 `_malformed`, `_error_text`의 대체 문구, 경계의 처리기가 쓰게 하고, 7절의 `_error_text` 시험과 주입 시험에 그 경우를, 공통 단언에 기록 `args`의 type을 더했다(2.1절, 4절, 5.8절, 6.10절, 6.15절, 7절, 8절, 10절 10) |
| 10. turtle 흐름도의 두 가지에 시험이 없음(Non-blocking) | 받아들임, 뒤에 대체됨 | 그때 turtle 시험의 경우를 늘렸으나, 11.2.3절의 변경으로 turtle 흐름도와 그 시험을 없앴다 |
| 11. 일봉이 늘어도 N이 같을 수 있음(Non-blocking) | 받아들임, 뒤에 대체됨 | 설계가 일봉이 늘면 손절 거리와 수량이 바뀐다고 바로 이었다. true range가 모두 같으면 N이 같다. 2.6절의 문단은 "N이 다를 수 있다"고만 적고 같은 N을 가정하지 말라고 하므로 이 경우를 포함한다. 그때 더한 경우와 흐름도의 판단은 11.2.3절의 변경으로 없앴다 |
| 12. 하한 규칙의 피드 조건(Non-blocking) | 받아들임, 뒤에 대체됨 | Engine은 `limit_history`를 가진 피드(`_BoundedHistory`)에만 하한을 건다. 그때 그 조건을 서술과 시험에 더했으나, 11.2.3절의 변경으로 하한 규칙의 서술과 시험을 없앴다. 2.6절의 문단은 depth가 일봉의 수를 "바꿀 수 있다"고만 적으므로 이 조건과 어긋나지 않는다 |
| 13. 응답 행의 after-validator(Non-blocking) | 받아들임 | 2.1절이 `StrategyListResponse(data=행들)`이 행을 다시 검증하지 않는다고 적었다. 필드는 다시 검증하지 않지만 after-validator `validate_response_invariants`는 다시 돈다. 그 validator는 기본 값 필드만 읽으므로 전략 객체를 다시 평가하지 않는다. 2.1절, 5.8절, 7절의 다시 읽지 않음 시험을 고쳤다 |
| 14. id fixture가 실패하는 곳(Non-blocking) | 받아들임 | 7절이 고치기 전 코드에서 `FaultyId`가 `list()`의 정렬에서 실패한다고 적었다. 실제로는 discovery의 `not strategy_id`가 `__bool__`을 불러 정렬보다 먼저 실패한다. 정규화는 그대로 두고, 시험을 `FaultyId`와 정렬 비교만 예외를 내는 `OrderingId`의 두 변형으로 나누어 두 실패 지점을 따로 적었다(2.1절, 5.8절, 7절, 8절) |
| 15. JSON 다시 읽기 거부의 HTTP 경우(Non-blocking) | 받아들임 | 다이어그램의 inf `envelope_tolerance`는 `model_validate_json()`에서만 실패하는데 그 경우의 시험이 없었다. 7절에 `test_a_profile_that_cannot_be_read_back_is_contained_to_its_row`를 더하고, profile은 대조 사유가 없을 때만 실리므로 이 실패가 카탈로그 경로의 실행할 수 있는 행에서만 생긴다는 것을 2.1절, 5.8절, 6.15절에 적었다 |

이 확인은 11.2.2절의 수렴 규칙("이어진 두 Codex 확인이 모두 Blocking 0이 아니면 셋째 수정 회차를 시작하지 않고 멈추고
묻는다")의 둘째 확인이다. 11.3절의 확인은 Blocking 7, 이 확인은 Blocking 3이었다. 이 셋째 수정 회차는 작업 세션이
시작했다.

### 11.5 2026-12-22 설계 수정의 셋째 확인(Codex)

Codex(`gpt-6.2-sol`, xhigh)가 11.4절의 수정을 다시 확인했고, 11.4절의 1, 5, 9, 10, 11, 12, 13, 14, 15를 해결로 표시했다
(5는 작업 세션의 해석이 일관되고 관리자의 확인을 기다린다고 적힌 상태로). 새 지적은 Blocking 1과 Non-blocking 2였다. 그 뒤
관리자가 결정 1의 변경(11.2.3절)을 전달했고, 이 회차는 그 변경과 아래 처리를 함께 반영했다.

| 지적 | 판단 | 처리 |
|---|---|---|
| 맞물린 쌍의 부족도 turtle의 일봉을 다시 읽게 함(Blocking) | 사실, 이 설계의 잘못. 열거한 규칙과 함께 끝남 | `_short_warmups`(`engine.py` 2017–2041행)는 흐름의 봉 수와 함께 paired series의 맞물린 쌍 수도 보고, 모자라면 `_load_histories`가 하한을 풀고 다시 읽는다. 설계가 열거한 규칙은 흐름의 봉 수만 원인으로 적어 이 경우를 빠뜨렸다. 11.2.3절의 변경으로 열거한 규칙, 경우 표, 흐름도, 시험을 없앴고, 2.6절의 문단은 원인을 열거하지 않으므로 이 경우도 그 문단 안에 든다 |
| 다른 N이 첫 판단 전에 같아질 수 있음(Non-blocking) | 사실(Codex의 재현), 흐름도와 함께 끝남 | 시드가 다른 두 N은 float 계산에서 첫 판단 전에 같은 값이 될 수 있다. 이 경로를 빠뜨린 것은 없앤 turtle 흐름도이며, 2.6절의 문단은 N이 "다를 수 있다"고만 적어 이 경우와 어긋나지 않는다 |
| discovery의 hash 실패 경로에 전용 시험이 없음(Non-blocking) | 받아들임, 이 설계의 잘못 | `FaultyId`는 `__bool__`에서, `OrderingId`는 정렬에서 실패하므로, 진리값 검사가 통과하고 `found.get(strategy_id)`(`discovery.py` 116행)의 `__hash__`가 예외를 내는 5.8절의 경로를 따로 덮는 시험이 없었다. 메모리 probe로 그 경로를 확인했다(`not`과 `is_plugin_identifier`는 `__hash__`를 부르지 않고 `dict.get`이 부르며, `str.__str__`로 바꾼 값은 부르지 않는다). 7절에 `test_discovery.py::test_a_strategy_id_whose_hash_raises_is_registered_as_a_plain_str` 행을 더하고, 7절의 "시험이 없는 가지"와 8절의 `test_discovery.py` 항목을 맞추었다 |

같은 회차에서 관리자의 확인을 기다린다는 표시를 모두 "2026-12-22 관리자 확인"으로 바꾸었다(0.3절, 2.1절, 2.12절,
4절의 note, 5.8절, 6.15절, 7절, 8절, 10절 10, 11.2.2절).
