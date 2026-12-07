# Issue #64 오렌지 근사안 비교 연구 계획서 (사전 등록)

> 상태: 결과를 하나도 계산하기 전에 쓴 사전 등록 계획서다(2026-12-07). 데이터베이스를 읽거나 백테스트를 돌리지 않고 썼다.
> 3단계 Codex 설계 검토 1차(Blocking 15건), 2차(Blocking 7건), 3차 확인(Blocking 3건), 4차 확인(Blocking 3건), 5차 확인(Blocking 3건), 6차 확인(Blocking 2건)을 반영한 개정판이다. 반영 내역은 마지막 절에 있다.
> 고정 입력: `docs/research/orange-assignment.md`(후보 집합, 평가·선택 규칙), `docs/research/orange-data-check.tsv`(0단계 점검),
> `docs/samples_for_strategy_agent/07.Orange_Web3_Band_Retest.md` 1~5절(뼈대).
> 분류: money-path 아님, mechanical 아님(`.claude/OBJECTIVE.md`). `services/` 아래 코드는 바꾸지 않는다.
> 표기: 다이어그램의 요소는 `<<existing>>`(저장소에 있는 클래스, 이름을 코드에서 확인함), `<<existing module group>>`(저장소에 있는 모듈의 함수 묶음,
> 클래스가 아니라 UML에서 묶어 보인 것), `<<new>>`(이 연구가 `scripts/research/`에 만듦)로 표시한다. `services/` 아래 어떤 요소도 바꾸지
> 않으므로 `<<changed>>`는 없다.
> 관리자 승인: 10절 표에서 "승인"으로 표시한 해석은 배정문이 정하지 않은 것을 이 계획서가 정한 것이고, 작업 관리자가 2026-12-07에
> 승인했다. 그 승인 기록이 첫 계산의 전제 조건이다(13절).

## 1. 현재 상태와 확인한 사실

원작 지표의 공개 정의가 없어서 뼈대만 남긴 근사안 144개를 비교해야 한다. 지금 저장소에는 이 비교를 하는 코드가 없다(`scripts/research/`에는
0단계 점검 스크립트 `verify_data.py`만 있다). 아래 사실은 모두 코드에서 읽어 확인했다.

| 사실 | 근거(파일과 위치) |
|---|---|
| 단순이동평균은 `core_lib.indicators.primitives.sma(values, period)`, 모표준편차(분모 n)는 `core_lib.indicators.primitives.stdev(values, period)`이다 | `services/core-lib/core_lib/indicators/primitives.py`의 `sma`(125행), `stdev`(223행), `_RollingPopulationStdev.current`(118~122행, `sqrt(M2/period)`) |
| Bollinger는 `core_lib.indicators.volatility.bollinger_bands(candles, period=20, multiplier=2.0)`이고 `middle = sma(close)`, `upper/lower = middle ± multiplier·stdev(close)`, `percent_b`, `bandwidth`를 낸다. 지표 표준(`docs/references/technical_indicators_calc_spec.md`) 3.10절의 기본값은 n=20, k=2다. 이 연구의 N=50과 배수 1.0은 같은 함수에 넘기는 연구 매개변수다 | `services/core-lib/core_lib/indicators/volatility.py` 102~138행, `docs/references/technical_indicators_calc_spec.md` 3.10절(575행) |
| 회귀선 끝값은 `core_lib.indicators.primitives.linreg(values, period)`이며 `a + b·(n−1)`을 낸다. 기울기와 절편은 반환하지 않는다 | `primitives.py` 303~323행, `docs/references/technical_indicators_calc_spec.md` 부록 A(§14, `LinRegForecast`) |
| ATR은 `core_lib.indicators.volatility.atr(candles, period=14) = rma(tr(candles), 14)`이다. `rma`는 처음 n개 단순평균으로 시작하는 Wilder 평활(α = 1/n)이고 `tr`의 첫 값은 `H − L`이다 | `volatility.py` 52~54행, `primitives.py`의 `rma`(194행), `_recursive_average`(148~168행), `tr`(200~215행), `docs/references/technical_indicators_calc_spec.md` 0.5·0.6·3.1절 |
| RSI는 `core_lib.indicators.momentum.rsi(candles, period=14)`이고 종가 변화의 Wilder 평활이다. `_rsi_value`는 평균 손실이 0인지를 먼저 보고 100을 낸 뒤, 평균 이익이 0이면 0을 낸다. 그러므로 완전히 평평한 계열은 warm-up 뒤 100이다 | `services/core-lib/core_lib/indicators/momentum.py` `_rsi_value`(43~49행), `_rsi_from_values`(52~76행), `rsi`(79~81행), `docs/references/technical_indicators_calc_spec.md` 2.1절 |
| 지표 함수의 입력 봉은 `core_lib.types.Candle`(가격은 float, `close_time = open_time + timeframe`, timeframe 형식 `^[1-9]\d*[mhd]$`)이다 | `services/core-lib/core_lib/types/candle.py` 7~53행 |
| 플랫폼 선물 비용 기본값: taker 수수료 0.0005, 진입 슬리피지 0.0005, 청산 슬리피지 0.0001, gap 배수 2, 유지 증거금률 0.004. funding 대체값 0.0001은 별도 키다 | `services/backtest-service/backtest_service/adapters/cost_model.py` `_DEFAULTS`(15~28행) |
| `BacktestCostModel.params`는 `Mapping[str, Decimal]`이다. `BacktestCostModel.fee(symbol, notional)`은 수수료율을, `BacktestCostModel.slippage(order, context)`는 주문마다 `SlippageParams(fixed_rate=…)`를 만들어(reduce-only 또는 close-position이면 청산 비율, 선물이면 진입 비율) `effective_slippage_rate`를 부른 결과를 낸다. `liq_params()`는 유지 증거금률을 낸다 | `cost_model.py` 69~119행 |
| `core_lib.costs.effective_slippage_rate(params: SlippageParams, *, order: Order, context: Mapping[str, object] \| None = None) -> Decimal`이다. `order`와 `context`는 키워드 전용이다. `context["gap_filled"] is True`이면 비율에 `gap_multiplier`를 곱한다 | `services/core-lib/core_lib/costs/slippage.py` `SlippageParams`(12~41행), `effective_rate`(44~62행), `services/core-lib/core_lib/costs/__init__.py` 12행 |
| `calculate_fee(notional, rate)`와 `settle_funding(position, rate, price)`는 Decimal을 받고 결과를 소수 8자리(half-even)로 반올림한다. 슬리피지 금액(`apply`), 체결가(`quantize_price`), 명목금액도 8자리로 반올림된다 | `services/core-lib/core_lib/costs/fee.py` 8~16행, `services/core-lib/core_lib/costs/funding.py` 10~19행, `slippage.py` 86행, `services/core-lib/core_lib/types/money.py` 8~28행 |
| 체결: 슬리피지 금액은 기준가 명목금액 × 비율이고 불리한 방향이다. 체결가 = 기준가 + 슬리피지/수량(8자리). 수수료는 슬리피지 반영 체결가 × 수량 × 수수료율이다 | `services/core-lib/core_lib/execution/matcher.py` `_fill`(96~148행), `_execution_price`(151~178행) |
| 시장가 진입과 신호 청산의 체결 시각은 `max(다음 봉 open_time, 판단 봉 close_time + 1ms)`이다. 이어진 자료에서는 다음 봉 시작 + 1ms이고 가격은 다음 봉 시가다 | `matcher.py` `_execution_candle`(35~60행) |
| 보호 청산(손절, 목표, 강제청산)은 합성 시장가 reduce-only 주문(`_synthetic_exit_order`)으로 체결되고 시각은 그 봉의 `close_time`이다. 기준가는 `_protection_reference`: 손절은 롱 `min(손절, 시가)`, 목표는 롱 `max(목표, 시가)`이고, 시가가 수준을 엄격히 넘었을 때만 `gap_filled`다. 같은 봉에서 손절과 목표가 함께 닿으면 손절이다(강제청산이 먼저인 경우 제외) | `matcher.py` `resolve_triggers`(434~521행), `_protection_reference`(379~400행), `_synthetic_exit_order`(403~431행) |
| 일반 `TAKE_PROFIT_MARKET` 주문 경로(`_trigger_reference`)는 gap 표시를 언제나 거짓으로 둔다. 엔진의 보호 청산은 이 경로를 쓰지 않는다 | `matcher.py` 87~92행 |
| 엔진은 체결 봉에서 보호를 검사하지 않는다(`PositionBook.skip_first_sl_check = True`, `candle.open_time <= entry_time`인 봉을 건너뜀) | `services/core-lib/core_lib/execution/position_book.py` 27행, `matcher.py` 447~452행 |
| manual 정책: `stop_distance = ATR × atr_stop_multiple(기본 2.0)`, 손절 = 기준가 − 방향 × 거리, 목표 = 기준가 + 방향 × 거리 × reward_risk. 손절이나 목표가 0 이하이면 거부한다. 기준가는 판단의 `reference_price`(전략이 판단 봉 종가를 넣음)다 | `services/trading-plugins/trading_plugins/money_management/manual.py` 70~95행, `services/trading-plugins/trading_plugins/strategies/bollinger_band_bounce.py` 179행 |
| 엔진의 진입 주문은 `price=signal.price`, `stop_price=signal.stop_loss`를 싣는다. matcher의 `recompute_qty_and_stop`은 주문 안의 손절을 슬리피지 반영 체결가로 옮기지만, 엔진의 보호 검사는 `signal.stop_loss`(판단 기준가 기준)를 쓴다. 엔진의 초기 위험 R0 = \|fill.reference_price − signal.stop_loss\| × 수량이고 시장가 진입의 `fill.reference_price`는 다음 봉 시가다 | `engine.py` 1281~1282행(진입 주문), `matcher.py` `recompute_qty_and_stop`(237~286행), `engine.py` `_apply_fill` 1409~1441행 |
| 엔진은 선물 진입 체결마다 손절과 강제청산 가격을 비교해 보호되지 않는 진입을 버린다 | `engine.py` `_apply_fill` 1315~1336행, `_entry_liquidation_check`(1481~1502행) |
| 엔진은 같은 방향 진입을 건너뛰지만 반대 방향 진입 신호에서는 청산(REVERSAL)과 새 진입을 함께 대기시킨다 | `engine.py` 1027~1060행 |
| 엔진의 자료 끝 청산: 마지막 봉 종가를 시가로 하는 가상 봉을 만들어 마지막 봉 `close_time + 1ms`에 마지막 종가로 체결한다(`END_OF_DATA`). 자료 공백에서는 공백 직전 종가로 청산한다 | `engine.py` `finalize`(759~794행), `_close_at_data_gap`(1062행) |
| 엔진의 한 봉 처리: 봉 시작 경계의 funding 정산, 대기 주문 체결, 봉 안 `(open, close]`의 모든 funding 경계 정산, 보호 검사 순이다. 그래서 마지막 봉의 끝 경계도 `finalize` 전에 정산한다 | `engine.py` `step_open`(625~681행), `run`(573~585행) |
| 엔진은 funding을 UTC 00·08·16시 경계에서만 정산하고(`is_boundary`), 진입 체결 시각이 경계와 같거나 늦으면 정산하지 않는다 | `funding.py` 22~33행, `engine.py` `_settle_at_boundary`(1837~1913행) |
| 엔진의 funding rate 조회는 `[경계, 경계 + 1초]`(양 끝 포함, `boundary <= t <= deadline`) 안의 첫 측정 행이다. 없으면 대체값 0.0001이다 | `services/backtest-service/backtest_service/adapters/data_feed.py` `_FUNDING_COLLECTION_WINDOW`(22행), `funding`(307~328행), `engine.py` 1848~1856행 |
| 엔진의 funding 가격은 1분봉 이력(없으면 실행 주기 봉 이력)에서 `open_time == 경계`인 봉의 시가, 없으면 `close_time <= 경계`인 마지막 봉의 종가, 그것도 없으면 `open_time < 경계`인 실행 주기 봉의 종가다. 마지막 경우는 그 봉이 정산 시각까지 닫혔음을 보장하지 않는다 | `engine.py` `_funding_price`(1915~1928행) |
| 엔진은 이론 funding을 계산한 뒤 `PositionBook.apply_funding`으로 격리 증거금에 적용한다. 양수 비용은 남은 증거금까지만 적용하고(적용액), 바뀐 증거금으로 강제청산 가격을 다시 계산하며(`price_from_margin`), 증거금이 0이 되면 강제청산한다. 거래 기록에는 적용액을 쌓는다 | `position_book.py` `apply_funding`(130~163행, 재계산 155~158행), `engine.py` 1860~1912행 |
| 강제청산 가격(격리): 롱 `진입가 × (1 − 1/레버리지 + 유지증거금률)`, 숏 `진입가 × (1 + 1/레버리지 − 유지증거금률)` | `services/core-lib/core_lib/costs/liquidation.py` `price`(9~35행) |
| `ohlcv_futures.time`은 1분봉 시작 시각이고 가격은 `NUMERIC(20,8)`, `volume`은 NULL 가능. `funding_rates`는 `(time, symbol, exchange)` 기본키, `funding_rate NUMERIC(20,10)`, `mark_price` NULL 가능 | `init-scripts/02-init-crypto-data.sql` 7~25행·58~69행 |
| 수집기는 funding 행의 시각을 거래소 응답 `info.fundingTime`에서 읽고, 그 필드가 없으면 CCXT 통합 `timestamp`를 쓴다 | `services/collector/collector_service/infrastructure/exchange.py` `_to_funding_rate`(199~225행, 206행) |
| `.venv`는 Python 3.12.16이고 numpy, pandas, pyarrow, polars, scipy가 없다. psycopg 3.3.9, pytest 9.2.0, ruff 0.17.5, mypy 2.4.1, core-lib·backtest-service(editable)는 있다 | 이 계획서 작성 중 `.venv/bin/python`으로 확인 |
| 저장소 루트에는 pytest·ruff·mypy 설정 파일이 없다. `services/conftest.py`는 `services/` 아래에만 적용된다. 각 서비스가 자기 `pyproject.toml`에 설정을 둔다 | 루트 `ls -a`, `services/conftest.py`, `services/core-lib/pyproject.toml`, `services/backtest-service/pyproject.toml` |
| psycopg는 `read_only = True`를 트랜잭션 시작 문장 `BEGIN READ ONLY`로만 서버에 전한다. autocommit 연결에서는 `_start_query`가 트랜잭션을 시작하지 않으므로 이 속성이 서버에 전해지지 않는다. autocommit이 아니면 `conn.transaction()`이 이 시작 문장을 보낸다. 읽기 전용 트랜잭션의 쓰기는 `psycopg.errors.ReadOnlySqlTransaction`(SQLSTATE 25006)이다 | `.venv/lib/python3.12/site-packages/psycopg/_connection_base.py` `_start_query`(545~555행), `_get_tx_start_command`(557~575행), `psycopg/transaction.py` 173행 |
| `backtest_service` 패키지에는 `py.typed`가 없다 | `services/backtest-service/backtest_service/` 목록 |
| `var/`는 `.gitignore`에 있다 | `.gitignore` |
| 0단계 점검: 네 종목 모두 2021-07~2026-12(12-04 제외) 모든 달에서 빠진 분 0. funding 행은 대개 하루 3행이고 SOL 2022-11만 165행이다. 2026-12 행은 1분봉 4320, funding 9이다. 0단계 스크립트는 마지막 달을 12-04로 잘라 센다 | `docs/research/orange-data-check.tsv`, `scripts/research/verify_data.py` 32~47행 |
| `statistical-validation` skill 1절은 Sharpe 연율 계수로 "crypto-perp daily는 252, hourly를 daily로 모은 계열은 365"를 준다. 6절은 이 프로젝트의 기본 다중 비교 보정을 "Bonferroni at K"로 둔다 | `.claude/skills/statistical-validation/SKILL.md` 24행, 131~133행 |
| 저장소 루트에서 `ruff check scripts/`는 지금도 `scripts/capture_talib_*.py`, `scripts/seed_evidence.py`에서 6건을 낸다. `scripts/research/verify_data.py`는 현재 `ruff format --check`를 통과하지 못한다 | 이 계획서 작성 중 `.venv/bin/ruff`로 확인 |

## 2. 바꾸는 것, 하지 않는 것, 닫는 조건

| 구분 | 내용 |
|---|---|
| 바꾸는 것 | `scripts/research/orange/` 패키지(새), `scripts/research/tests/`(새), `scripts/research/pyproject.toml`(새, pytest·ruff·mypy 설정), `scripts/research/verify_data.py`(새 ruff 설정에 맞춘 서식만), `docs/research/` 아래 결과 파일과 보고서 |
| 하지 않는 것 | `services/` 변경, 지표 registry 등록(#65), 전략 작성(#69), 데이터베이스 쓰기, `backtest_db` 접근, 플랫폼 엔진 실행(엔진은 등록된 series만 받으므로 쓰지 않고, 체결 규칙은 9절의 차이까지 적고 스크립트에 둔다), retention 변경, 새 패키지 설치, 결과를 본 뒤 후보·구간·규칙 변경 |
| 닫는 조건 | 11절 시험이 모두 통과, `.venv/bin/python -m pytest services -q`와 `.venv/bin/python -m pytest scripts/research/tests -q`가 각각 exit 0, `ruff check scripts/research`와 `ruff format --check scripts/research` exit 0, `scripts/research`에서 `../../.venv/bin/mypy` exit 0, `docs/research/orange-oos-open.json`이 한 번만 만들어져 표본 외 결과와 함께 로컬 커밋되었고 그 `selection_sha256`이 그보다 앞서 커밋된 `orange-selection.json`의 sha256과 같음, 표본 외 결과 파일은 그 기록 뒤에만 생김, 커밋된 `orange-verdict.json`의 `completion`이 개봉 기록·selection·표본 외 결과 파일의 sha256과 맞음, `orange verify`가 모든 결과 파일을 바이트 단위로 재현, 보고서의 모든 수치가 `docs/research/` 결과 파일에서 나옴 |

## 3. 파일 배치

```text
scripts/research/
  pyproject.toml            <<new>>  [tool.pytest.ini_options] testpaths=["tests"], pythonpath=["."],
                                     addopts=["--import-mode=importlib","--strict-config","--strict-markers"];
                                     [tool.ruff] line-length=100, target-version="py312", lint select B,E,F,I,UP;
                                     [tool.mypy] files=["orange","tests"], strict=true, python_version="3.12",
                                     overrides: module ["backtest_service","backtest_service.*"] ignore_missing_imports=true
  verify_data.py            <<existing>> (서식만 ruff format)
  orange/
    __init__.py             <<new>>
    __main__.py             <<new>>  CLI: cache | bars | is | oos | explore | verify. 모든 명령이 실행 내내 GateLock을 쥔다
    config.py               <<new>>  상수(4.1절 표), 조합 열거, 창(window), 결과 파일 목록과 쓰는 순서(6.16절)
    cache_build.py          <<new>>  유일하게 DB를 읽는 모듈(읽기 전용 트랜잭션). 창별 캐시 디렉터리 둘을 만든다
    cache_read.py           <<new>>  CacheReader. 공개 생성자는 IS 캐시만 연다. OOS 캐시 경로 상수는 oos_gate.py만 import한다
    oos_gate.py             <<new>>  GateLock, OosGate: 커밋·binding 확인, 연구 전체에 하나인 개봉 기록(배타 생성), OOS CacheReader 생성
    bars.py                 <<new>>  1분봉 연속성 확인, 15m/1h/4h(/5m 탐색) 집계, funding 사건 만들기
    features.py             <<new>>  core_lib 지표 호출, 회귀 잔차 표준편차, 추세선 색, 게이지 색, 활성 구간 확인
    signals.py              <<new>>  D1, D2 상태 기계(롱·숏), 무작위 진입 신호
    simulator.py            <<new>>  체결, 손절·목표, X1/X2/X3, 분할 청산, 중앙선 손절, 비용, funding, R
    ledger.py               <<new>>  계좌 기준 탐색의 공유 장부(5배 상한, 위험 1%)
    metrics.py              <<new>>  거래 지표, 일별 R 합계, Sharpe, 날짜 block bootstrap 구간과 p 값
    selection.py            <<new>>  점수, 적격성, 요인 수준 선택, 낙관적 참고, 판정, binding 계산
    artifacts.py            <<new>>  결과 파일 직렬화 규칙(6.20절), 95MB 한도
    report.py               <<new>>  docs/research 결과 파일 쓰기, 표 생성
  tests/
    conftest.py             <<new>>  합성 1분봉 생성기(고정 seed), 격자 random walk 봉, 작은 봉 fixture, 임시 git 저장소, 열기 감시(spy),
                                     잠금을 쥐고 있는 다른 프로세스 fixture
    test_orange_config.py, test_orange_cache.py, test_orange_bars.py, test_orange_features.py,
    test_orange_signals.py, test_orange_simulator.py, test_orange_costs.py, test_orange_funding.py,
    test_orange_metrics.py, test_orange_selection.py, test_orange_gate.py, test_orange_ledger.py,
    test_orange_artifacts.py, test_orange_causality.py, test_orange_random_baseline.py   <<new>>
var/research/orange/          (git 무시)
  gate.lock                                                                                  GateLock 파일(fcntl.flock)
  cache/is/1m/<COIN>_<YYYY>.csv.gz, cache/is/funding/<COIN>.csv, cache/is/manifest.json     [2021-07-01, 2025-01-01)
  cache/oos/1m/<COIN>_<YYYY>.csv.gz, cache/oos/funding/<COIN>.csv, cache/oos/manifest.json  [2025-01-01, 2026-12-04)
  bars/is/<COIN>_<tf>.csv.gz                                                                 IS 캐시에서만 만든 봉
docs/research/
  orange-approximation-plan.md            이 문서
  orange-cache-manifest-is.json, orange-cache-manifest-oos.json   <<new>> 캐시 출처(행 수, 범위, sha256, 월별 대조)
  orange-funding-events-is.tsv            <<new>> 표본 내 funding 사건(원시 시각, 정산 분, rate 문자열, 가격)
  orange-features-is.tsv                  <<new>> 계열별 활성 구간의 NONE 색 봉 수
  orange-trades-is-<tf>.tsv.gz            <<new>> 표본 내 거래 목록(주기별)
  orange-metrics-is.tsv                   <<new>> 조합·종목·방향별 지표
  orange-scores-is.tsv                    <<new>> 조합 점수와 적격성
  orange-baseline-is.tsv                  <<new>> 실제 자료 무작위 진입 참고 기준선
  orange-selection.json                   <<new>> 선택 경로, 결과, binding. `is`가 마지막으로 쓴다(로컬 커밋 대상)
  orange-oos-open.json                    <<new>> 연구 전체에 하나인 표본 외 개봉 기록(배타 생성, 한 번, 표본 외 결과와 함께 커밋)
  orange-funding-events-oos.tsv, orange-features-oos.tsv, orange-trades-oos-<tf>.tsv.gz, orange-metrics-oos.tsv,
  orange-scores-oos.tsv, orange-oos-distribution.tsv, orange-verdict.json         <<new>> 표본 외(개봉 기록 뒤)
  orange-explore-*.tsv                    <<new>> 탐색(선택된 조합만, "탐색" 표시, 판정 뒤)
  orange-report-tables.md                 <<new>> report.py가 결과 파일에서 만든 표
  orange-approximation-report.md          <<new>> 보고서(수치는 위 파일에서만 인용)
```

시험 수집: 저장소 루트에서 `.venv/bin/python -m pytest scripts/research/tests -q`를 실행하면 pytest가 인자의 조상에서 `scripts/research/pyproject.toml`을
설정 파일로 찾아 rootdir를 `scripts/research`로 잡고 `pythonpath=["."]`로 `orange`를 import한다. `pytest services -q`의 조상에는 이 파일이 없으므로
그 실행은 바뀌지 않는다. 서비스 설정은 루트 실행에 합쳐지지 않는다. 두 트리를 한 번의 pytest 실행으로 묶는 것은 다른 설정 조합이므로 QA는 두 번
따로 실행한다. 시험 파일 이름은 `test_orange_*.py`로 시작해 서비스 시험과 basename이 겹치지 않는다. 시험은 DB와 실제 캐시 없이 합성 자료만 쓴다. 예외는 CACHE-11 하나로, 개발 DB에 읽기 전용으로 붙어 서버가 쓰기를
거부하는지만 확인하고 아무것도 남기지 않는다(`COLLECTOR_DATA_DB_URL`이 없으면 skip. 5단계 QA는 `.env`를 읽은 셸에서 돌려 skip이 없어야 한다).

## 4. 자료형(class diagram)

```mermaid
classDiagram
    class Candle {
        <<existing>>
        core_lib.types.candle.Candle
        +symbol: str
        +exchange: str
        +timeframe: str
        +open_time: datetime
        +close_time: datetime
        +open: float
        +high: float
        +low: float
        +close: float
        +volume: float
        +quote_volume: float or None
        +trade_count: int or None
    }
    class CoreIndicators {
        <<existing module group>>
        core_lib.indicators modules, not a class
        +volatility.bollinger_bands(candles, period, multiplier) list~dict~
        +volatility.atr(candles, period) list~float~
        +momentum.rsi(candles, period) list~float~
        +primitives.linreg(values, period) list~float~
    }
    class CoreCosts {
        <<existing module group>>
        core_lib.costs modules, not a class
        +calculate_fee(notional: Decimal, rate: Decimal) Decimal
        +effective_slippage_rate(params: SlippageParams, keyword-only order: Order, keyword-only context: Mapping or None) Decimal
        +settle_funding(position: Position, rate: Decimal, price: Decimal) Decimal
    }
    class SlippageParams {
        <<existing>>
        core_lib.costs.slippage.SlippageParams frozen
        +spread_rate: Decimal
        +impact_coefficient: Decimal
        +liquidity: Decimal or None
        +fixed_rate: Decimal or None
        +gap_multiplier: Decimal
    }
    class CoreMatcher {
        <<existing module group>>
        core_lib.execution.matcher module, not a class
        +match(order, candle, history, cost_model, fill_timing, keyword-only risk_budget, available_margin, leverage) Fill
        +resolve_triggers(position, candles, cost_model, keyword-only stop_price, take_profit_price, entry_time) Fill or None
    }
    class BacktestCostModel {
        <<existing>>
        backtest_service.adapters.cost_model
        +params: Mapping~str, Decimal~
        +fee(symbol, notional) Decimal
        +slippage(order, context) Decimal
        +liq_params() dict
    }
    class MinuteRow {
        <<new>>
        orange.bars.MinuteRow frozen slots
        +open_ms: int
        +open: float
        +high: float
        +low: float
        +close: float
        +volume: float or None
    }
    class Bar {
        <<new>>
        orange.bars.Bar frozen slots
        +open_ms: int
        +open: float
        +high: float
        +low: float
        +close: float
        +volume: float
        +close_ms(tf_ms) int
        +to_candle(symbol, tf) Candle
    }
    class FundingEvent {
        <<new>>
        orange.bars.FundingEvent frozen
        +symbol: str
        +t_raw_ms: int  stored time as returned
        +t_set_ms: int  settlement minute, floor of t_raw_ms
        +rate_text: str  NUMERIC text as returned
        +rate: float
        +price: float  1m open at t_set_ms
    }
    class Color {
        <<new>>
        orange.features.Color Enum
        NONE
        GREEN
        PURPLE
    }
    class SeriesFeatures {
        <<new>>
        orange.features.SeriesFeatures
        +tf: str
        +family: str
        +n: int
        +center: list~float~
        +u1: list~float~
        +l1: list~float~
        +u2: list~float~
        +l2: list~float~
        +atr: list~float~
        +rsi: list~float~
        +trend: list~Color~
        +gauge_g1: list~Color~
        +gauge_g2: list~Color~
        +none_counts(window) dict~str, int~
    }
    class ComboConfig {
        <<new>>
        orange.config.ComboConfig frozen
        +combo_id: int
        +tf: str
        +family: str
        +n: int
        +gauge: str
        +entry: str
        +exit: str
        +label() str
    }
    class Window {
        <<new>>
        orange.config.Window frozen
        +name: str  IS or OOS
        +start_ms: int  inclusive
        +end_ms: int  exclusive
        +days: int
    }
    class CacheReader {
        <<new>>
        orange.cache_read.CacheReader
        +window_name: str
        +for_is(cache_root) CacheReader
        +minutes(symbol) list~MinuteRow~
        +funding_raw(symbol) list~tuple~
    }
    class GateLock {
        <<new>>
        orange.oos_gate.GateLock context manager
        +path: var/research/orange/gate.lock
        +__enter__() flock LOCK_EX | LOCK_NB, else GateBusyError
        +__exit__() unlock
    }
    class OosGate {
        <<new>>
        orange.oos_gate
        +open(repo_root, lock: GateLock) GateResult
        +reader_for_rerun(repo_root, lock: GateLock) GateResult
    }
    class GateResult {
        <<new>>
        orange.oos_gate.GateResult frozen
        +reader: CacheReader  OOS
        +selection: SelectionRecord  parsed from the verified bytes, the evaluator's only selection
        +selection_sha256: str
        +head: str  commit pinned once by git rev-parse HEAD, used by every git check and the record
    }
    class Binding {
        <<new>>
        orange.selection.Binding frozen
        +plan_sha256: str
        +code_sha256: str
        +cost_params_sha256: str
        +is_manifest_sha256: str
        +oos_manifest_sha256: str  docs copy, no price read
        +is_files_sha256: dict~str, str~
    }
    class OpenRecord {
        <<new>>
        orange.oos_gate.OpenRecord
        +opened_at_utc: str
        +head_commit: str
        +selection_sha256: str
        +binding: Binding
    }
    class CostParams {
        <<new>>
        orange.simulator.CostParams frozen
        +fee_rate: float
        +entry_slip: float
        +exit_slip: float
        +gap_mult: float
        +from_platform() CostParams
        +scaled(k) CostParams
    }
    class SignalParams {
        <<new>>
        orange.signals.SignalParams frozen
        +entry: str  D1 or D2
        +gauge: str  G1 or G2
        +use_trend: bool = True
        +use_gauge: bool = True
        +retest_window: int = 12
        +min_touches: int = 1
    }
    class SimParams {
        <<new>>
        orange.simulator.SimParams frozen
        +exit_rule: str  X1 X2 X3
        +atr_mult: float = 2.0
        +reward_risk: float = 1.5
        +stop_mode: str = ATR  or CENTER
        +partial: bool = False
    }
    class D2Pattern {
        <<new>>
        orange.signals.D2Pattern
        +side: int
        +breakout_index: int
        +touch_extremes: list~float~
    }
    class ExitReason {
        <<new>>
        orange.simulator.ExitReason Enum
        STOP
        TARGET
        BAND2
        CENTER
        END_OF_WINDOW
    }
    class ExitKind {
        <<new>>
        orange.simulator.ExitKind Enum
        OPEN_FILL
        INTRABAR
        WINDOW_END
    }
    class Leg {
        <<new>>
        orange.simulator.Leg
        +role: str  FULL or A or B
        +weight: float
        +target: float or None
        +closed: bool
        +reason: ExitReason
        +kind: ExitKind
        +exit_ms: int
        +exit_bar_open_ms: int
        +exit_ref: float
        +gap: bool
        +fee_pu: float
        +slip_pu: float
        +funding: list~tuple~
    }
    class OpenPosition {
        <<new>>
        orange.simulator.OpenPosition
        +side: int
        +signal_index: int
        +signal_close: float
        +entry_index: int
        +entry_ms: int
        +entry_ref: float
        +stop_distance: float
        +stop_level: float
        +legs: list~Leg~
        +runner_from: int or None
        +mae_frac: float
    }
    class Trade {
        <<new>>
        orange.simulator.Trade frozen
        +combo_id: int
        +symbol: str
        +side: int
        +signal_open_ms: int
        +signal_close: float
        +entry_ms: int
        +entry_ref: float
        +stop_distance: float
        +exit_ms: int
        +exit_bar_open_ms: int
        +exit_reason: ExitReason
        +exit_kind: ExitKind
        +exit_ref: float
        +gap_filled: bool
        +fee_per_unit: float
        +slippage_per_unit: float
        +funding_per_unit: float
        +funding_n: int
        +mae_frac: float
        +legs: tuple~Leg~
        +r_gross: float
        +cost_r: float
        +r_net: float
        +holding_hours: float
    }
    class SimResult {
        <<new>>
        +trades: list~Trade~
        +rejected_invalid_stop: int
        +ignored_while_holding: int
    }
    class MetricRow {
        <<new>>
        orange.metrics.MetricRow
        +combo_id: int
        +symbol: str  coin or ALL
        +window: str
        +side: str  both long short
        +n: int
        +win_rate: float
        +mean_r_gross: float
        +mean_r_net: float
        +profit_factor: float
        +cum_r: float
        +annual_r: float
        +max_dd_r: float
        +mean_hold_h: float
        +mean_cost_r: float
        +ci_lo: float
        +ci_hi: float
    }
    class ScoreRow {
        <<new>>
        orange.selection.ScoreRow
        +combo_id: int
        +sharpe: dict~str, float~
        +n_trades: dict~str, int~
        +score: float
        +eligible: bool
    }
    class PValueRow {
        <<new>>
        orange.metrics.PValueRow
        +combo_id: int
        +n_trades: int
        +mean_daily_r: float
        +status: str  tested, sparse, zero_variance
        +p_boot: float
        +p_adj: float
        +significant: bool
    }
    class SelectionRecord {
        <<new>>
        orange.selection.SelectionRecord
        +status: str  selected or none_eligible
        +steps: list~dict~
        +selected: ComboConfig or None
        +fallback_used: bool
        +optimistic: ComboConfig or None
        +binding: Binding
    }
    class Verdict {
        <<new>>
        orange.selection.Verdict
        +label: str
        +selected: str or None
        +pooled_mean_r_net: float
        +ci_lo: float
        +ci_hi: float
        +positive_symbols: int
        +n_trades: int
        +underpowered: bool
        +oos_rank: int or None
        +open_record_sha256: str  completion, sha256 of the record bytes
        +selection_sha256: str  completion, GateResult.selection_sha256
        +oos_files: list~tuple~  completion, (path, sha256) of OOS_ARTIFACTS before the verdict, in order
    }
    class LedgerState {
        <<new>>
        orange.ledger.LedgerState  every amount is fractions.Fraction
        +E: Fraction  realized equity, starts at 1
        +open_: dict~int, OpenSlot~  keyed by the trade object id, insertion order
        +peak: Fraction
        +mdd: Fraction
        +max_lev: Fraction
        +truncated: int
        +skipped: int
        +accepted: set~int~
        +open_notional() Fraction
        +enter(trade, costs) bool
    }
    class OpenSlot {
        <<new>>
        orange.ledger.OpenSlot frozen
        +q: Fraction  quantity on the 2^k grid
        +fe: Fraction  entry fill price F_e
        +w_open: Fraction  remaining weight
    }
    class LedgerResult {
        <<new>>
        orange.ledger.LedgerResult  floats converted from LedgerState for reporting only
        +scope: str  symbol or ALL
        +window: str
        +e_end: float
        +annual_return: float
        +max_dd_realized: float
        +taken: int
        +truncated_cap: int
        +skipped_cap: int
        +max_leverage: float
        +insolvent: bool
        +liq_bound_breaches: int
    }
    Bar ..> Candle : to_candle for core_lib calls
    SeriesFeatures ..> CoreIndicators : computed by
    SeriesFeatures --> Color
    CostParams ..> BacktestCostModel : from_platform reads params
    CoreCosts ..> SlippageParams : takes
    BacktestCostModel ..> CoreCosts : slippage delegates
    CostParams ..> CoreCosts : parity test COST-3
    CostParams ..> CoreMatcher : parity test COST-4
    OpenPosition o-- Leg
    Trade o-- Leg
    Leg --> ExitReason
    Leg --> ExitKind
    SimResult o-- Trade
    MetricRow ..> Trade : aggregates
    ScoreRow ..> Trade : daily R sums
    PValueRow ..> Trade : daily R sums
    SelectionRecord --> ComboConfig
    SelectionRecord --> Binding
    OpenRecord --> Binding
    OosGate ..> OpenRecord : creates once
    OosGate ..> GateLock : requires held
    OosGate ..> GateResult : returns
    GateResult --> CacheReader : only OOS reader
    GateResult --> SelectionRecord
    Verdict ..> SelectionRecord
    Verdict ..> OpenRecord : completion binds its sha256
    LedgerResult ..> Trade : replays
    LedgerResult ..> LedgerState : float() of the final state
    LedgerState o-- OpenSlot
    D2Pattern ..> SeriesFeatures : reads u1 l1 center
```

### 4.1 고정 상수(`orange/config.py`)

| 이름 | 값 | 출처 |
|---|---|---|
| `SYMBOLS` | `BTC/USDT:USDT`, `ETH/USDT:USDT`, `SOL/USDT:USDT`, `XRP/USDT:USDT`(이 순서가 종목 순서), exchange `binance` | 배정문 |
| `DATA_START_MS` | 2021-07-01T00:00:00Z | 배정문 |
| `IS_END_MS` | 2025-01-01T00:00:00Z(IS 캐시 끝, OOS 캐시 시작) | 배정문 |
| `DATA_END_MS`(제외) | 2026-12-04T00:00:00Z | 배정문 |
| `WINDOWS["IS"]` | [2022-01-01T00:00Z, 2025-01-01T00:00Z), `days` = 1096 | 배정문(2022-01-01~2024-12-31) |
| `WINDOWS["OOS"]` | [2025-01-01T00:00Z, 2026-12-04T00:00Z), `days` = 702 | 배정문(2025-01-01~2026-12-03) |
| `TIMEFRAMES` | `15m`=900000, `1h`=3600000, `4h`=14400000 ms. 탐색 전용 `5m`=300000 | 배정문 |
| `BAND1_K`, `BAND2_K` | 1.0, 2.0 | 배정문 |
| `RSI_PERIOD`, `ATR_PERIOD` | 14, 14 | 배정문 |
| `ATR_STOP_MULT`, `REWARD_RISK` | 2.0, 1.5 | 배정문(manual 기본 2.0, X1 손익비 1.5) |
| `G1_LEVEL`, `G2_LOW`, `G2_HIGH` | 50.0, 30.0, 70.0 | 배정문 |
| `RETEST_WINDOW`, `RETEST_MIN_TOUCHES` | 12, 1 | 배정문 |
| `MIN_TRADES_IS` | 30 | 배정문 |
| `TIE_MARGIN`, `TIE_DECIMALS` | `Decimal("0.05")`, 12 | 배정문, 비교 표현(6.13절) |
| `DAYS_PER_YEAR` | 365 | 6.10절 |
| `BOOT_BLOCK_DAYS`, `BOOT_B`, `BOOT_B_VERDICT`, `BOOT_B_PVAL` | 10, 2000, 10000, 10000 | 6.11절, 6.15절 |
| `BOOT_SEED_PREFIX` | `"orange-64"` | 6.20절 |
| `MIN_TRADES_TEST` | 30 | 6.15절(검정 가능 최소 거래 수, 승인 2026-12-07) |
| `UNDERPOWERED_TRADES` | 250 | `statistical-validation` skill 9절 |
| `RANDOM_ENTRY_PROB` | 0.05 | 6.17절 |
| `FUNDING_MAX_OFFSET_MS` | 1000(이 값 이상이면 멈춤) | `data_feed.py`의 `_FUNDING_COLLECTION_WINDOW`(1초). 플랫폼은 +1000ms 끝점을 받는다(9절) |
| `ACCOUNT_RISK`, `ACCOUNT_LEV_CAP` | `Fraction(1, 100)`, `Fraction(5)`(정확한 유리수) | 배정문 |
| `QTY_BITS` | 64(장부 수량 내림 격자의 간격을 정하는 값: g = 2^k, k = x 분자의 비트 길이 − x 분모의 비트 길이 − `QTY_BITS`. 내림한 수량은 m·g이고 정수 m은 2^63 ≤ m < 2^65이므로 64비트 또는 65비트다. 유효 2진 비트 수를 64로 고정하는 값이 아니다) | 6.19절 |
| `DUST_ROOM_FRAC` | `Fraction(1, 2**40)`(상한 여유가 5·E의 이 비율 이하이면 진입을 건너뛰고, E가 E_0 = 1의 이 비율 이하이면 파산. 경제적으로 의미 없는 크기의 문턱) | 6.19절(관리자 확인 필요) |
| `MAX_GATE_JSON_BYTES` | 1024 × 1024(관문이 읽는 기록·판정·selection JSON의 바이트 상한) | 6.16절, 6.20절 |
| `MMR` | `BacktestCostModel().liq_params()["maintenance_margin_rate"]`를 float로(현재 0.004) | `cost_model.py` 115~119행 |
| `MAX_RESULT_BYTES` | 95 × 1024 × 1024 | 6.20절 |
| 비용 | `CostParams.from_platform()`이 `BacktestCostModel().params`에서 `futures_taker_fee_rate`, `futures_entry_slippage_rate`, `exit_slippage_rate`, `gap_multiplier`를 float로 읽는다(숫자를 스크립트에 다시 적지 않는다) | `cost_model.py` 15~28행 |

## 5. 평가 흐름(sequence diagram)

### 5.1 캐시 만들기(자료 획득, 창별로 나눠 저장)

```mermaid
sequenceDiagram
    autonumber
    actor W as worker CLI orange cache
    participant CB as cache_build.py new
    participant DB as crypto_data DB existing, read only
    participant DC as orange-data-check.tsv existing
    participant FS as var/research/orange/cache new
    W->>CB: run(SYMBOLS, DATA_START_MS, IS_END_MS, DATA_END_MS) under GateLock, SelectionFrozenError if the open record exists or is in git history
    CB->>DB: psycopg.connect(env COLLECTOR_DATA_DB_URL, autocommit=False), conn.read_only = True
    alt connect or any query raises psycopg.Error
        DB-->>CB: error
        CB-->>W: delete every tmp file, exit code 2, report message, no retry
    end
    Note over CB,DB: every data transaction below is read_only_tx(): with conn.transaction() sends BEGIN READ ONLY, then SHOW transaction_read_only as its first statement. Not on -> ReadOnlyNotEnforcedError, exit code 2, delete tmp files, that transaction's data query is never sent
    loop symbol x month m, 66 months, m_end = min(next month, DATA_END_MS), so 2026-12 is [12-01, 12-04)
        CB->>DB: in its own read_only_tx(): SHOW transaction_read_only, then SELECT time, open, high, low, close, volume FROM ohlcv_futures WHERE symbol, exchange binance, timeframe 1m, time in [m_start, m_end) ORDER BY time
        DB-->>CB: rows
        CB->>DC: expected and rows for (symbol, month)
        alt row count differs from DC, or a time is off the minute grid, or not strictly increasing
            CB-->>W: CacheCountError or CacheOrderError, delete tmp files, exit code 2
        end
        CB->>FS: append decimal text to is/1m/COIN_YYYY.csv.gz.tmp when m_end <= IS_END_MS, else oos/1m/COIN_YYYY.csv.gz.tmp
    end
    loop symbol
        CB->>DB: in its own read_only_tx(): SHOW transaction_read_only, then SELECT time, funding_rate FROM funding_rates WHERE symbol, exchange binance, time in [DATA_START_MS, DATA_END_MS) ORDER BY time
        DB-->>CB: rows
        CB->>CB: keep t_raw_ms, t_set_ms = floor to minute, check offset, duplicates, 00 08 16 boundaries, monthly count vs DC funding_rows
        alt t_raw_ms - t_set_ms >= 1000, duplicate t_set_ms, missing boundary, or monthly count differs
            CB-->>W: FundingTimestampError, FundingDuplicateError, FundingGapError or FundingCountError, delete tmp files, exit code 2
        end
        CB->>FS: is/funding/COIN.csv.tmp for t_set_ms < IS_END_MS, oos/funding/COIN.csv.tmp for the rest
    end
    CB->>FS: rename all tmp files, write is/manifest.json and oos/manifest.json (each with read_only_probe on)
    CB-->>W: copy manifests to docs/research/orange-cache-manifest-is.json and orange-cache-manifest-oos.json
```

읽기 전용의 보장은 서버 쪽이다. 모든 데이터 질의가 `BEGIN READ ONLY`로 시작한 자기 트랜잭션 안에서 돌고, 그 트랜잭션의 첫 문장
`SHOW transaction_read_only`가 `on`임을 확인한 뒤에만 데이터 문장을 보낸다(트랜잭션마다 한 번, 모두 4 × 66 + 4 = 268번). Python 속성만 보는 확인은
보장이 아니다(1절 psycopg 행).

캐시 단계는 자료를 받아 개수만 대조한다. 가격으로 계산하는 단계(분석 단계)는 5.2절부터이고, 선택이 끝날 때까지 `cache/oos/`를 열지 않는다.

### 5.2 표본 내 평가와 선택(IS 캐시만 읽음)

```mermaid
sequenceDiagram
    autonumber
    actor W as worker CLI orange bars, is
    participant CR as CacheReader IS new
    participant BR as bars.py new
    participant FE as features.py new
    participant CL as core_lib.indicators existing
    participant SG as signals.py new
    participant SM as simulator.py new
    participant CM as BacktestCostModel existing
    participant MT as metrics.py new
    participant SL as selection.py new
    participant RP as report.py new
    W->>W: acquire GateLock for the whole command, GateBusyError if held
    W->>SL: refuse with SelectionFrozenError if docs/research/orange-oos-open.json exists or is in git history of HEAD
    W->>CR: CacheReader.for_is(cache_root), verify sha256 of every file in is/manifest.json
    alt sha mismatch
        CR-->>W: CacheIntegrityError, stop
    end
    W->>BR: aggregate(minutes, DATA_START_MS, IS_END_MS, tf) per symbol and tf, funding_events(raw, minute_open)
    alt minute grid not contiguous, or leading bucket incomplete
        BR-->>W: MinuteContiguityError or IncompleteBarError, stop
    end
    W->>SM: CostParams.from_platform()
    SM->>CM: BacktestCostModel().params
    loop symbol x tf x family x N, 4 x 3 x 2 x 2
        W->>FE: build_features(bars, family, N)
        FE->>CL: bollinger_bands(c, N, 1.0), bollinger_bands(c, N, 2.0) when family A
        FE->>CL: linreg(closes, N) when family B
        FE->>FE: residual_std(closes, N) when family B
        FE->>CL: atr(c, 14), rsi(c, 14)
        FE->>FE: trend colors, G1, G2, check_active_window(feats, bars, IS)
        alt a numeric feature is non-finite on an active IS bar
            FE-->>W: FeatureError, stop
        end
        loop gauge x entry, 2 x 2
            W->>SG: signals(bars, feats, SignalParams)
            loop exit, 3
                W->>SM: simulate(bars, feats, signals, SimParams(exit), IS, funding IS, costs)
                SM-->>W: SimResult
            end
        end
    end
    W->>MT: metric rows, daily R sums, Sharpe, bootstrap CI
    W->>SL: scores, eligibility, select(), optimistic()
    alt eligible set E is empty
        SL-->>W: SelectionRecord status none_eligible, selected null, optimistic null
    end
    W->>SM: random baseline (6.17) with the same IS reader
    W->>RP: write IS_ARTIFACTS 1 to 8 in the fixed order (6.16), each tmp, fsync, rename
    W->>SL: binding(plan, code, cost params, IS manifest, OOS manifest docs copy, sha256 of the bytes just written)
    W->>RP: write orange-selection.json with binding last, release GateLock
    Note over W,RP: worker commits the plan, scripts/research/orange, both manifest copies, IS_ARTIFACTS and orange-selection.json in one local commit, the script never commits
```

### 5.3 표본 외 한 번 열기(`orange oos`)

```mermaid
sequenceDiagram
    autonumber
    actor W as worker CLI orange oos
    participant OG as oos_gate.py new
    participant G as git, read only
    participant REC as docs/research/orange-oos-open.json new
    participant OR as CacheReader OOS new
    participant EV as bars, features, signals, simulator, metrics, selection new
    participant RP as report.py new
    W->>W: acquire GateLock for the whole command, GateBusyError if held (no IS writer can publish meanwhile)
    W->>OG: open(repo_root, lock)
    OG->>G: head = git rev-parse HEAD, once. Every git call below names head, never HEAD
    OG->>REC: record path exists?
    OG->>G: git log -1 head -- record path, any commit ever held the record?
    alt either is true
        OG-->>W: OosAlreadyOpenedError, OOS cache not opened
    end
    OG->>G: git ls-files --error-unmatch and git diff --quiet head for GATE_PATHS (6.16)
    OG->>G: git show head:orange-selection.json equals the selection bytes read once
    OG->>OG: recompute Binding, compare with the binding parsed from those same bytes, selection = SelectionRecord parsed from those bytes
    alt untracked, modified, not equal to head, or binding differs
        OG-->>W: OosGuardError, no record written, OOS cache not opened
    end
    OG->>REC: open(path, mode x), write OpenRecord(head, selection_sha256 of those bytes, binding), fsync file and directory
    alt FileExistsError
        OG-->>W: OosAlreadyOpenedError, OOS cache not opened
    end
    OG->>OR: create OOS CacheReader, oos/manifest.json sha256 equals binding.oos_manifest_sha256, then every file sha256
    alt sha mismatch
        OR-->>W: CacheIntegrityError, record stays without verdict (incomplete opening, 6.16), report to manager
    end
    OG-->>W: GateResult(reader, selection, selection_sha256, head)
    W->>EV: aggregate IS minutes followed by OOS minutes over [DATA_START_MS, DATA_END_MS)
    W->>EV: features over the whole series, IS bars are warm-up and state source
    W->>EV: simulate 144 combos x 4 symbols in OOS window
    W->>EV: OOS metrics, scores, block bootstrap p values for 144, pooled CI for GateResult.selection.selected with B 10000
    W->>EV: verdict(GateResult.selection, ...), oos_rank, null rank when no selection. orange-selection.json is not read again
    W->>RP: write OOS_ARTIFACTS before the verdict in the fixed order (6.16), keep the sha256 of the bytes written
    W->>RP: write orange-verdict.json last with completion = (sha256 of the record bytes, GateResult.selection_sha256, those paths and sha256), release GateLock
    Note over W,RP: any stop after the record and before the verdict leaves an incomplete opening, which is a hard stop (6.16), never a second evaluation
    Note over W,RP: worker commits the record and OOS_ARTIFACTS in one local commit
```

### 5.4 다시 계산해 확인(`orange verify`, 읽기 전용)

```mermaid
sequenceDiagram
    autonumber
    actor W as worker CLI orange verify
    participant CR as CacheReader IS new
    participant OG as oos_gate.py new
    participant OR as CacheReader OOS new
    participant FS as docs/research files
    W->>W: acquire GateLock for the whole command
    W->>CR: recompute every IS artifact in memory, selection with the recorded git_head_at_write
    W->>FS: compare bytes, write nothing
    W->>OG: reader_for_rerun(repo_root, lock), never creates the record, all checks of 7.9 rerun branch on one pinned head
    alt no record
        OG-->>W: OosNotOpenedError, verify ends after the IS comparison with exit 0, zero OOS reads
    else record exists, verdict missing or its completion is malformed or does not match (incomplete opening)
        OG-->>W: OosIncompleteError, verify exits 3 after the IS comparison with the explanation, zero OOS reads, report to manager
    else a commit, strict parse (size, UTF-8, duplicate key, nesting depth), selection, binding or label check fails
        OG-->>W: OosGuardError, verify exits 3, zero OOS reads
    else all checks pass
        OG-->>W: GateResult(reader, selection, selection_sha256, head)
        W->>FS: recompute OOS and exploration artifacts in memory with GateResult.selection, compare bytes, write nothing
    end
```

`explore`도 GateLock을 쥐고 `reader_for_rerun`이 통과할 때만 OOS를 읽고 `GateResult.selection`만 쓴다. `OosNotOpenedError`,
`OosIncompleteError`, `OosGuardError`에서는 같은 예외로 exit 3, 쓰기 0회다.

## 6. 식과 규칙

기호: 봉 i의 시가·고가·저가·종가는 `O_i, H_i, L_i, C_i`, 시작 시각 `T_i`(ms), 주기 길이 `Δ`(ms), 끝 시각 `T_i + Δ`. 방향 `s = +1`(롱), `−1`(숏).
모든 계산은 Python `float`(IEEE 754 double)로 한다. R은 수량이 약분되는 무차원 비율이고 주문 수량을 정하지 않으므로 Decimal 양자화를 하지 않는다
(엔진과의 차이는 9절). 비교 연산자는 적힌 그대로(엄격/비엄격)다.

### 6.1 1분봉 연속성과 주기 집계

```text
입력: 1분봉 rows, 요청 구간 [start_ms, end_ms), 주기 Δ
연속성: rows의 open_ms 목록은 정확히 start_ms, start_ms+60000, ..., end_ms−60000 이어야 한다.
        어긋남(빠진 분, 중복, 역순, 60000의 배수가 아닌 시각, 구간 밖 시각) → MinuteContiguityError
앞 끝: start_ms % Δ ≠ 0 이면 첫 버킷이 불완전 → IncompleteBarError
bucket(t) = floor(t / Δ) · Δ                      (UTC epoch 기준)
완성 봉 B: 1분봉 B, B+60000, ..., B+Δ−60000 (Δ/60000개)
  O = 첫 open, H = max high, L = min low, C = 마지막 close, V = Σ volume (NULL은 0.0, volume은 어떤 계산에도 쓰지 않음)
뒤 끝: end_ms % Δ ≠ 0 이면 마지막 버킷 [floor(end_ms/Δ)·Δ, end_ms)는 그 버킷 앞부분만 있는 진행 중 봉이다. 버린다.
       연속성을 먼저 확인했으므로 버리는 봉은 앞부분이 빠짐없이 이어진 것뿐이다.
```

실제 자료의 구간 [2021-07-01, 2025-01-01)과 [2021-07-01, 2026-12-04)는 4h 경계에 맞으므로 버리는 봉이 없다. 진행 중 봉을 버리는 분기는 인과성
시험(CAUS-1)의 버킷 안 절단에서만 쓰인다. 시뮬레이터는 체결 봉이 판단 봉 바로 다음 봉(`T_{j+1} = T_j + Δ`)인지 확인하고 아니면 `BarGapError`로 멈춘다.

### 6.2 중앙선과 밴드

가 계열(`family = "A"`), `docs/references/technical_indicators_calc_spec.md` 3.10절의 Bollinger 정의(같은 함수, 연구 매개변수 N과 배수):

```text
bb1 = core_lib.indicators.volatility.bollinger_bands(candles, period=N, multiplier=1.0)
bb2 = core_lib.indicators.volatility.bollinger_bands(candles, period=N, multiplier=2.0)
M_i  = bb1[i]["middle"]  = (1/N) Σ_{j=0}^{N−1} C_{i−j}
S_i  = sqrt( (1/N) Σ_{j=0}^{N−1} (C_{i−j} − M_i)^2 )          (모표준편차, 분모 N, primitives.stdev)
U1_i = bb1[i]["upper"] = M_i + 1.0·S_i ,  L1_i = bb1[i]["lower"]
U2_i = bb2[i]["upper"] = M_i + 2.0·S_i ,  L2_i = bb2[i]["lower"]
처음 N−1 봉은 NaN. percent_b와 bandwidth는 쓰지 않는다.
```

나 계열(`family = "B"`), 회귀선 끝값과 회귀 잔차 표준편차:

```text
창 y_x = C_{i−N+1+x}, x = 0..N−1
Σx = N(N−1)/2, Σx² = N(N−1)(2N−1)/6, D = N·Σx² − (Σx)²
b = (N·Σ(x·y_x) − Σx·Σy) / D ,  a = (Σy − b·Σx) / N               (지표 표준 부록 A)
M_i = core_lib.indicators.primitives.linreg(closes, N)[i]          (= a + b·(N−1))
e_x = y_x − (a + b·x)                                             (창 안 모든 점의 잔차)
S_i = sqrt( (1/N) Σ_{x=0}^{N−1} e_x² )                            (ddof = 0, 가 계열과 같은 분모)
U1 = M + 1.0·S, L1 = M − 1.0·S, U2 = M + 2.0·S, L2 = M − 2.0·S
처음 N−1 봉은 NaN. 창 안에 NaN이 있으면 NaN.
```

`residual_std(closes, N)`(새 함수)는 a, b를 위 식으로 직접 구한다. 시험은 그 함수가 내부에서 구한 `a + b·(N−1)`이 `linreg` 값과 상대오차 1e-9 안에서
같음을 확인한다.

### 6.3 ATR, RSI, 손절 거리

```text
ATR_i = core_lib.indicators.volatility.atr(candles, 14)[i]
      TR_0 = H_0 − L_0 , TR_i = max(H_i − L_i, |H_i − C_{i−1}|, |L_i − C_{i−1}|)
      ATR_13 = (1/14) Σ_{i=0}^{13} TR_i , ATR_i = ATR_{i−1} + (TR_i − ATR_{i−1}) / 14    (i ≥ 14)
RSI_i = core_lib.indicators.momentum.rsi(candles, 14)[i]
      Δ_i = C_i − C_{i−1} (i ≥ 1), gain = max(Δ,0), loss = max(−Δ,0)
      AG, AL = Wilder 평활(처음 14개 단순평균으로 시작, 첫 값은 i = 14)
      RSI = 100 if AL = 0 (먼저 봄) , elif AG = 0 → 0 , else 100 − 100/(1 + AG/AL)
손절 거리 d (판단 봉 s, 체결 봉 e = s+1, P_e = O_e):
  stop_mode ATR    : d = atr_mult · ATR_s        (본 조합 atr_mult = 2.0)
  stop_mode CENTER : d = s·(P_e − M_s)           (탐색 전용, 6.18절)
SL = P_e − s·d ; TP = P_e + s·reward_risk·d (목표가 있는 다리만)
유효성(체결 봉에서 확인): d 유한, d > 0, SL > 0, TP가 있으면 TP > 0
  하나라도 거짓 → 진입하지 않고 rejected_invalid_stop += 1
```

### 6.4 색상

```text
추세선 색 trend_i:  상태 변수 state, 시작값 NONE
  i = 0: M_{−1}이 없으므로 trend_0 = state = NONE
  i ≥ 1: M_i 또는 M_{i−1}이 NaN → state 유지
         Δ_i = M_i − M_{i−1} > 0 → state = GREEN ; < 0 → state = PURPLE ; == 0.0 → state 유지
         trend_i = state
G1_i:  RSI_i NaN → NONE ; RSI_i ≥ 50 → GREEN ; else PURPLE          (상태 없음)
G2_i:  상태 변수 g, 시작값 NONE
       RSI_i NaN → g 유지 ; RSI_i ≤ 30 → g = GREEN ; elif RSI_i ≥ 70 → g = PURPLE ; else g 유지
       G2_i = g
match(+1, i) = use_trend 이면 trend_i == GREEN, 아니면 참 ; 그리고 use_gauge 이면 gauge_i == GREEN, 아니면 참
match(−1, i) = 위와 같고 GREEN 대신 PURPLE                          (NONE은 어느 쪽과도 맞지 않음)
```

NONE의 처리: NONE은 오류가 아니다. 켜진 색 검사(`use_trend` 또는 `use_gauge`가 참)의 색이 판단 봉에서 NONE이면 `match`가 거짓이므로 그 봉에서는
신호가 없다. 꺼진 색 검사의 NONE은 신호를 막지 않는다(요소 제거 탐색). 활성 구간(6.16절)에서
NONE인 봉 수를 계열마다 `orange-features-<window>.tsv`에 적는다. 중간의 NaN은 검증된 자료에서는 생기지 않지만 위 규칙(상태 유지)으로 정의해 둔다.

### 6.5 진입 신호(위치와 무관하게 계산)

신호는 봉과 지표만의 함수로 한 번 계산한다. 포지션 보유 여부는 6.6절의 시뮬레이터가 신호를 버릴 때만 쓴다.

```text
finite(k) = C_{k−1}, C_k, U1_{k−1}, U1_k, L1_{k−1}, L1_k, M_k가 모두 유한
breakout(+1, k) = C_{k−1} ≤ U1_{k−1} and C_k > U1_k
breakout(−1, k) = C_{k−1} ≥ L1_{k−1} and C_k < L1_k
D1: finite(k)가 거짓이면 0. signal_k = +1 if breakout(+1,k) and match(+1,k) ; −1 if breakout(−1,k) and match(−1,k) ; else 0
touched(+1, k) = L_k ≤ U1_k          (봉 전체가 밴드 아래에 있어도 저가가 밴드 이하이므로 닿음으로 센다)
touched(−1, k) = H_k ≥ L1_k
cancel(+1, k)  = C_k < M_k  ;  cancel(−1, k)  = C_k > M_k
confirm(+1, k, T) = C_k > O_k and C_k > U1_k and C_k > max(T)
confirm(−1, k, T) = C_k < O_k and C_k < L1_k and C_k < min(T)
D2: 방향마다 독립된 상태 기계(7.4절 순서도, 8절 의사코드). T는 돌파 뒤 닿은 봉들의 고가(롱) 또는 저가(숏).
    첫 닿음은 b+1..b+retest_window 안이어야 하고, 첫 닿음 뒤의 닿음은 기한 없이 T에 더한다.
    확인은 닿음이 min_touches개 이상 기록된 뒤의 봉에서만 본다. 색 검사(match)는 확인 봉에서만 한다.
    finite(k)가 거짓인 봉에서는 상태를 IDLE로 되돌린다.
```

배정문의 "양봉이 1차 밴드와 닿은 봉의 고가를 모두 넘겨 닫히면"을 "종가가 현재 1차 밴드보다 크고, 기록된 모든 닿은 봉의 고가보다도 크다"로
읽는다(10절, 승인 2026-12-07). 예: 닿은 봉 고가 104, 확인 후보 봉 종가 105(양봉)이어도 현재 U1이 106이면 확인이 아니다. 같음(`C_k == U1_k` 또는
`C_k == max(T)`)도 확인이 아니다.

같은 봉에서 롱과 숏 신호가 함께 나올 수 없다(D1은 색이 서로 배타적이고, D2 확인은 롱이 `C > U1`, 숏이 `C < L1`이며 `L1 ≤ U1`). 시험은 그런 봉이
없음을 단언한다. 요소 제거 탐색에서 색 검사를 끈 경우(`use_trend = use_gauge = False`)에도 돌파 조건 둘은 `L1 ≤ U1`이라 한 봉에서 함께 참일 수 없다.

### 6.6 체결과 청산

```text
판단 봉 s에서 신호 → 체결 봉 e = s+1 (T_e = T_s + Δ, 아니면 BarGapError), P_e = O_e, entry_ms = T_e
보호(손절·목표) 검사는 체결 봉 e부터 한다(엔진과 다름, 9절).
봉 j의 보호 판정(롱; 숏은 부등호와 min/max를 뒤집음):
  stop_hit = L_j ≤ SL ; take_hit = 열린 목표 다리 있음 and H_j ≥ TP
  stop_hit → 손절(열린 모든 다리). P_x = min(SL, O_j), gap = O_j < SL
             kind = OPEN_FILL if O_j ≤ SL else INTRABAR
  elif take_hit → 목표(목표 다리만). P_x = max(TP, O_j), gap = O_j > TP
             kind = OPEN_FILL if O_j ≥ TP else INTRABAR
  OPEN_FILL: 시가에서 이미 체결 가능한 청산. exit_ms = T_j
  INTRABAR : 봉 안 어느 시각인지 모르는 청산. exit_ms = T_j + Δ (상한으로 기록)
  gap은 시가가 수준을 엄격히 넘을 때만 참(플랫폼 _protection_reference와 같음). O_j == SL이면 OPEN_FILL이고 gap은 거짓.
신호 청산(봉 j 종가에서 판단, 봉 j+1 시가에 체결, kind = OPEN_FILL, gap = False, exit_ms = T_{j+1}):
  X2 롱: H_j ≥ U2_j ; X2 숏: L_j ≤ L2_j
  X3 롱: C_j < M_j ; X3 숏: C_j > M_j          (진입 판단 봉에서 C_s ≥ M_s이므로 첫 되넘음과 같다)
창 끝: 창의 마지막 봉 j_last가 끝났을 때 포지션이 있으면(신호 청산 대기 포함) P_x = C_{j_last}, gap = False,
       kind = WINDOW_END, exit_ms = T_{j_last} + Δ = window.end_ms, 이유 END_OF_WINDOW. 마지막 봉의 진입 신호는 버린다.
한 봉 안의 순서: (1) 대기 신호 청산 체결 (2) 대기 진입 체결(유효성 확인 포함) (3) 보호 판정 (4) 창 끝 처리 (5) 신호 청산 판단 (6) 진입 판단
진입 판단은 (5) 뒤에도 포지션이 없을 때만 한다. 보유 중 신호는 버리고 ignored_while_holding을 1 늘린다. 종목당 포지션은 하나다.
청산 봉 시작 시각 exit_bar_open_ms: 보호 청산은 T_j, 신호 청산은 T_{j+1}, 창 끝은 T_{j_last}.
mae_frac = 보유한 봉(체결 봉부터 청산 봉까지)의 불리한 극값에 대한 max(롱 (P_e − L_j)/P_e, 숏 (H_j − P_e)/P_e), 0 이상.
```

### 6.7 비용과 funding

`CostParams`: `f = futures_taker_fee_rate`, `σ_in = futures_entry_slippage_rate`, `σ_out = exit_slippage_rate`, `g = gap_multiplier`
(`BacktestCostModel().params`에서 읽음, 현재 0.0005, 0.0005, 0.0001, 2).

다리(leg) 하나의 단위 수량당 비용(전량 청산은 다리 하나, 가중치 1):

```text
F_e = P_e · (1 + s·σ_in)                         슬리피지 반영 진입 체결가
σ_x = σ_out · (g if gap else 1)
F_x = P_x · (1 − s·σ_x)                          슬리피지 반영 청산 체결가
fee_pu      = f·F_e + f·F_x                      (수수료는 체결가 명목금액 기준)
slip_pu     = σ_in·P_e + σ_x·P_x                 (슬리피지는 기준가 명목금액 기준)
funding_pu  = Σ_{ev ∈ Fund(leg)} s · ev.rate · ev.price
gross_pu    = s · (P_x − P_e)
```

funding 사건과 포함 규칙:

```text
ev.t_raw_ms = funding_rates.time (밀리초, 저장값 그대로 보존)
ev.t_set_ms = floor(t_raw_ms / 60000) · 60000      정산 시각으로 보는 분
  t_raw_ms − t_set_ms ≥ 1000 이면 캐시 단계에서 FundingTimestampError (플랫폼의 1초 수집 허용폭. 플랫폼은 정확히 +1000ms를 받고 이 연구는 멈춘다)
ev.price = 그 종목 1분봉 중 open_ms == t_set_ms 인 봉의 open   (정산 명목금액의 대용값. mark_price는 쓰지 않는다)
같은 시각의 순서: 봉 시작 시각 T에서는 그 분에 정산하는 funding이 그 시각의 모든 체결(진입, 신호 청산, 시가 보호 청산)보다 먼저다.
                  (엔진 step_open이 경계 정산을 대기 주문 체결보다 먼저 하는 순서와 같다)
c(ev) = s · ev.rate · ev.price        (양수 = 이 포지션의 비용)
Fund(leg) = { ev : entry_ms < t_set_ms  and  t_set_ms < window.end_ms  and  held(ev) }
held(ev):
  kind OPEN_FILL (exit_ms = X)          : t_set_ms ≤ X
  kind INTRABAR  (봉 j, T_j = exit_bar_open_ms) :
      t_set_ms ≤ T_j                       → 포함 (봉 시작에서 아직 보유)
      T_j < t_set_ms < T_j + Δ            → c(ev) > 0 일 때만 포함 (봉 안 순서를 모르므로 불리한 쪽으로 정함)
      t_set_ms ≥ T_j + Δ                  → 제외 (봉이 끝나기 전에 이미 청산)
  kind WINDOW_END                       : 포함 (창 끝 울타리 t_set_ms < window.end_ms만 적용)
```

- funding 부호: rate > 0이면 롱은 비용(양수), 숏은 수입(음수 비용). `core_lib.costs.funding.settle`과 같다.
- 정산 대상은 `funding_rates`의 모든 행이다(8시간이 아닌 간격의 행 포함). 00·08·16시 경계 행이 하나라도 없으면 캐시 단계에서 멈추므로 대체값
  0.0001은 쓰지 않는다. 1분봉 open이 없으면 `MissingMinuteError`로 멈춘다(연속성 확인 뒤에는 일어나지 않음).
- 0단계 개수와 캐시 단계의 월별 개수 대조는 행 수와 경계 존재만 확인한다. 8시간이 아닌 간격의 정산이 거래소 기록과 빠짐없이 같은지는 이 자료로
  확인할 수 없다. 보고서에 그 한계를 적는다.
- 명목 왕복 비용 비율(funding과 gap 제외, 적힌 비율의 합): f + f + σ_in + σ_out = 0.16%. 실제 다리의 명목금액은 서로 다르므로(F_e, F_x, P_e, P_x)
  거래마다 실제 비용 비율은 이 값과 조금 다르다.

### 6.8 R 배수

```text
다리 L(가중치 w_L, 전량은 w = 1, 분할은 0.5와 0.5):
R_gross = Σ_L w_L · gross_pu(L) / d
cost_R  = Σ_L w_L · (fee_pu(L) + slip_pu(L) + funding_pu(L)) / d
R_net   = R_gross − cost_R
holding_hours = (exit_ms − entry_ms) / 3600000      (exit_ms는 마지막으로 닫힌 다리의 값)
```

배정문의 "순손익 ÷ (진입 때 손절 거리 × 수량)"에서 수량이 약분된다. 분모 d는 진입 기준가 P_e에서 손절까지의 거리다. 슬리피지 반영 진입가 F_e는
손절에서 d보다 더 멀므로, 비용을 포함한 손절 거래나 갭으로 넘어간 손절은 −1R보다 나쁠 수 있다. 이것은 정의대로이며 결과 파일에서 그대로 보인다.

### 6.9 거래 지표(조합 × 종목(네 종목과 ALL) × 창 × 방향(both, long, short))

```text
n          = 거래 수
win_rate   = #(R_net > 0) / n                    (R_net == 0은 패)
mean_r_gross, mean_r_net, mean_cost_r = 산술평균
gross_profit = Σ_{R_net>0} R_net ; gross_loss = |Σ_{R_net<0} R_net|
profit_factor = gross_profit / gross_loss          gross_loss > 0
              = +inf                               gross_loss == 0 and gross_profit > 0
              = NaN (정의 안 됨)                   gross_loss == 0 and gross_profit == 0 (n = 0 포함)
cum_r      = Σ R_net
annual_r   = cum_r · 365 / window.days
max_dd_r   = max_k (peak_k − cum_k), cum_k = 거래를 (exit_ms, entry_ms, symbol 순서, side) 순으로 정렬한 누적 R_net, peak_k = max(0, cum_1..cum_k)
             (ALL에서 같은 시각에 닫힌 거래의 순서가 낙폭 값을 바꿀 수 있으므로 이 정렬을 고정한다)
mean_hold_h = 평균 holding_hours
ci_lo, ci_hi = 6.11절 bootstrap의 mean_r_net 95% 구간
n = 0이면 평균·승률·구간은 NaN, cum_r = 0, max_dd_r = 0
```

### 6.10 조합 점수

```text
day(tr) = floor((tr.exit_bar_open_ms − window.start_ms) / 86400000)  ∈ [0, window.days)
r_d     = Σ_{tr: day(tr)=d} tr.R_net  (거래 없는 날은 0, 모든 날 포함)
mean = (1/D) Σ r_d , sd = sqrt( Σ (r_d − mean)^2 / (D − 1) )          D = window.days
Sharpe_sym = 0.0 if sd == 0 else mean / sd · sqrt(365)
score(combo) = (1/4) Σ_{sym} Sharpe_sym
eligible(combo) = 표본 내에서 네 종목 모두 n(both) ≥ 30
```

연율 계수 365: `statistical-validation` skill 1절은 native daily 수익률에 252, hourly를 daily로 모은 계열에 365를 준다. 이 연구의 계열은 15m·1h·4h
주기의 거래를 달력 날짜로 모은 것이고 거래 없는 날을 포함한 모든 달력일을 쓰므로 뒤의 경우에 해당한다.

### 6.11 날짜 단위 block bootstrap 구간

```text
block_indices(rng, D, L): K = ceil(D / L)번 u = rng.randrange(0, D − L + 1)를 뽑아 날 u..u+L−1을 이어 붙이고 앞에서 D개만 남긴다
입력: 일별 합 sums[d], 일별 거래 수 counts[d], d = 0..D−1 ; L = 10 ; B = 2000(판정은 10000)
rng = random.Random(6.20절의 seed 문자열)
한 번 뽑기: idx = block_indices(rng, D, L) ; 통계량 = Σ sums[idx] / Σ counts[idx]  (중복 포함)
           Σ counts[idx] = 0이면 그 뽑기를 버리고 다시 뽑는다. 시도가 10·B 회를 넘으면 구간은 NaN(소진)
draws를 오름차순 정렬, lo = draws[floor(0.025·B)], hi = draws[ceil(0.975·B) − 1]   (B=2000: 50, 1949 ; B=10000: 250, 9749)
ALL(네 종목 합침): sums, counts를 같은 날의 종목 합으로 만든 뒤 위와 같다(같은 날 인덱스를 네 종목에 함께 적용)
```

### 6.12 144개 조합 열거

```text
TF = (15m, 1h, 4h); FAM = (A, B); NN = (20, 50); GA = (G1, G2); EN = (D1, D2); EX = (X1, X2, X3)
combo_id = ((((tf·2 + fam)·2 + n)·2 + g)·2 + e)·3 + x      (각 인덱스는 위 튜플 순서, 0..143)
label = f"{tf}-{fam}-{n}-{g}-{e}-{x}"   예: "1h-A-20-G1-D1-X1"
```

### 6.13 요인 수준 선택(표본 내만)

```text
선호(단순한 쪽이 앞): TF (4h, 1h, 15m) ; EX (X1, X3, X2) ; FAM (A, B) ; NN (20, 50) ; GA (G1, G2) ; EN (D1, D2)
choose(means, pref): 정의된 평균(그 수준에 적격 조합이 1개 이상)만 본다. 정의된 수준이 없으면 None.
    q(x) = Decimal(repr(round(x, TIE_DECIMALS)))       (float 평균을 소수 12자리로 반올림한 값의 repr을 Decimal로)
    best = max ; candidates = { l : q(best) − q(mean_l) < Decimal("0.05") }   (Decimal 뺄셈과 비교는 정확) ; pref 순서에서 가장 앞의 후보
E    = 적격 조합 집합
E = ∅ → status = "none_eligible", selected = None, optimistic = None, steps = [], 판정은 6.14절의 "효과 없음(선택 불가)"
tf*  = choose(평균 score over E by tf, TF)
E1   = E ∩ {tf = tf*} ; x* = choose(평균 score over E1 by exit, EX)
E2   = E1 ∩ {exit = x*}
fam*, n*, g*, e* = 각각 choose(평균 score over E2 by 그 요인, 그 선호)   (네 요인은 서로 독립, 같은 E2에서)
cand = (tf*, fam*, n*, g*, e*, x*)
cand ∈ E → selected = cand, fallback_used = False
else      → selected = E2를 (−일치 요인 수, FAM 순위, NN 순위, GA 순위, EN 순위)로 정렬한 첫 조합, fallback_used = True   (10절, 승인 2026-12-07)
optimistic = E를 (−score, TF 순위, EX 순위, FAM 순위, NN 순위, GA 순위, EN 순위)로 정렬한 첫 조합("낙관적 참고")
```

E가 비지 않으면 각 단계에서 정의된 수준이 적어도 하나 있으므로 `choose`는 None을 내지 않는다. 모든 단계의 수준별 평균, 후보, 선택은
`orange-selection.json`의 `steps`에 남긴다. 대체 규칙은 배정문에 없는 규칙이다. 네 요인을 따로 고른 조합이 부적격일 때만 쓰이며, 점수가 훨씬 높은
다른 근접 후보가 있어도 일치 요인 수와 단순성으로 고른다는 성질을 보고서에 적는다.

동률 비교의 수치 표현: 배정문의 "평균 차이가 0.05 미만"을 소수 12자리 십진 표현에서 엄격 비교로 계산한다. 경계 0.05는 조정하지 않는다.
예: 0.30과 0.25(float 뺄셈은 0.04999999999999999)는 차이가 정확히 0.05라 동률이 아니고, 0.3과 0.250000000001은 동률이다. 평균 하나의 반올림은 값을
최대 5e-13 옮기고, 두 평균을 따로 반올림하므로 차이는 최대 1e-12 가까이 옮겨진다. 예: 0.29999999999951과 0.25000000000049는 반올림 전 십진 차이가
0.04999999999902(미만)이지만 반올림 뒤 0.3과 0.25로 차이 0.05가 되어 동률이 아니다. 차이가 0.05에서 1e-12 안쪽인 경우는 이 표현의 값으로 정한다(float
점수 자체의 반올림 오차는 1e-15 수준이다). `steps`에 각 수준의 q 값을 문자열로 남긴다.

### 6.14 판정(표본 외, 선택된 조합, 한 번)

```text
selected = None (E = ∅) → label = "효과 없음(선택 불가)", pooled_mean·ci = NaN, positive_symbols = 0, n_trades = 0,
                          underpowered = False, oos_rank = None. 144개 표본 외 분포(6.15절)는 그대로 계산해 쓴다.
그 밖:
T = 선택된 조합의 네 종목 표본 외 거래 전체(both)
pooled_mean = mean(R_net over T) (T가 비면 NaN) ; ci = 6.11절 ALL bootstrap, B = 10000, seed key 6.20절
positive_symbols = #(sym : 그 종목 n > 0 and mean R_net > 0)
"효과 있음"       if pooled_mean > 0 and ci_lo > 0 and positive_symbols ≥ 3
"양수이나 불확실" elif pooled_mean > 0
"효과 없음"       else (T가 비었거나 NaN 비교 포함)
underpowered = |T| < 250 → 판정 문자열 뒤에 " [underpowered]"를 붙인다(판정 자체는 바꾸지 않음)
oos_rank = 1 + #(조합 : OOS score > 선택 조합의 OOS score)  (144개 전체, 같은 점수는 같은 순위)
```

`orange-verdict.json`은 selected가 None이어도 만든다(`"selected": null`, `"oos_rank": null`). 탐색(6.18절)은 선택된 조합이 없으면 "해당 없음: 선택 없음"
한 줄만 쓴다.

### 6.15 다중 비교

| 대상 | 처리 |
|---|---|
| 판정 | 표본 내에서 고른 조합 하나를 표본 외에서 한 번 검정한다(가설 수 1, 95% 구간). 선택이 표본 외를 보지 않았다는 것은 5.2절의 IS 전용 독자와 5.3절의 개봉 관문으로 보장한다 |
| 144개 표본 외 분포 | 아래 날짜 block bootstrap p 값. 가족 크기 K = 144로 고정하고 Bonferroni 보정(`statistical-validation` skill 6절의 기본값)을 쓴다. 표에는 효과 크기(평균 일별 R, Sharpe), p, p_adj, 상태를 적고 유의한 조합 수를 적는다. 판정에는 쓰지 않는다 |
| 표본 내 점수 | 선택에 쓴 값이라 검정하지 않는다. 낙관적 참고(최댓값)는 선택 편향이 있는 값으로 표시한다 |
| 효과 크기 | skill 1절 순서대로 평균 R, Sharpe, profit factor를 p 값보다 먼저 적는다. skill의 승격 기준(Sharpe ≥ 1.0, PF ≥ 1.3)은 참고로만 비교한다(판정 규칙은 배정문이 정한다) |

```text
대상: 표본 외, 조합마다 ALL 일별 합 r_d (6.10절과 같은 날 귀속, 네 종목 합, d = 0..D−1, D = 702)
상태: 그 조합의 OOS 거래 수(네 종목 합) < MIN_TRADES_TEST(30) → "sparse", p = NaN
      elif 모든 r_d가 같음(표본 분산 0)                     → "zero_variance", p = NaN
      else                                                  → "tested"
m = mean(r) ; z_d = r_d − m                  (귀무가설 평균 0에 맞춰 옮긴 계열, 의존 구조는 유지)
rng = random.Random(6.20절의 p 값 seed 문자열)
b = 1..B_p(10000): idx = block_indices(rng, D, 10) ; m*_b = (1/D) Σ z[idx]
p = (1 + #{b : |m*_b| ≥ |m|}) / (B_p + 1)                 (양측)
p_adj = min(1, 144 · p) ; significant = status == "tested" and p_adj < 0.05
해상도: 최소 p = 1/10001, p_adj = 144/10001(≈ 0.014399, 표에는 repr 값) < 0.05 이므로 Bonferroni 기준을 넘는 것이 가능하다.
"sparse"와 "zero_variance"는 유의로 세지 않고 K = 144는 줄이지 않는다.
```

블록 길이 10일의 이동 블록 bootstrap은 날짜 사이 의존(보유 기간이 며칠에 걸치는 거래, 변동성 군집)을 블록 안에 보존한다. 근사임을 밝힌다:
원형이 아닌 이동 블록은 창 양 끝의 날짜를 덜 뽑으므로, 가중치 없는 평균 m을 뺀 z의 재표본 평균은 기대값이 정확히 0이 아니다(끝에 큰 값이 몰린
계열일수록 어긋남이 크다. MET-12). 그러므로 p는 근사 p 값이다. Bonferroni는 조합 사이의 의존과 무관하게 가족 오류율을 지키지만, 그 보장은 각 p가
유효할 때만 성립하므로 이 표의 유의 개수도 근사로 보고한다.

### 6.16 활성 구간, warm-up, 창, 표본 외 관문

```text
활성 봉: window.start_ms ≤ T_i 이고 T_i + Δ ≤ window.end_ms (창 안의 완성 봉)
판단 봉: 활성 봉 중 마지막 봉이 아닌 것 (다음 봉이 창 안에 있어야 체결 가능)
지표·색·D2 상태 기계는 DATA_START_MS(2021-07-01)부터 계속 계산한다(뒤쪽 창과 앞으로만 가는 상태 기계라 미래 인덱스가 없다).
check_active_window(feats, bars, window): 활성 봉에서 center, u1, l1, u2, l2, atr, rsi가 모두 유한해야 한다. 아니면 FeatureError.
  창 밖 봉의 NaN은 검사하지 않는다. 색 NONE은 오류가 아니다(6.4절).
  필요한 warm-up: 길이 50 창과 RSI 15봉. 표본 내 창 앞에는 184일(4h 1104봉)이 있으므로 완전한 자료에서는 FeatureError가 나지 않는다.
IS 실행: IS 캐시만 읽는다. 입력 구간은 [DATA_START_MS, IS_END_MS)이고 IS 창 끝과 같다. 그래서 IS 계산은 2025년 이후 자료를 가질 수 없다.
OOS 실행: 개봉 관문을 지난 뒤 IS 1분봉과 OOS 1분봉을 이어 [DATA_START_MS, DATA_END_MS)로 집계하고 지표·색·D2 상태를 처음부터 다시 계산한다.
  OOS 창 첫 봉의 상태는 IS 마지막 봉까지의 상태를 그대로 이어받는다(과거 자료만 쓰므로 인과적이다). 시뮬레이터는 OOS 창 봉만 처리한다.
IS_ARTIFACTS(docs/research, `is`가 이 순서로 쓴다. 파일마다 tmp, fsync, rename):
  1 orange-funding-events-is.tsv  2 orange-features-is.tsv  3~5 orange-trades-is-15m/1h/4h.tsv.gz  6 orange-metrics-is.tsv
  7 orange-scores-is.tsv  8 orange-baseline-is.tsv  9 orange-selection.json(마지막, 1~8의 binding 포함)
OOS_ARTIFACTS(`oos`가 개봉 기록 뒤 이 순서로 쓴다):
  orange-funding-events-oos.tsv, orange-features-oos.tsv, orange-trades-oos-15m/1h/4h.tsv.gz, orange-metrics-oos.tsv,
  orange-scores-oos.tsv, orange-oos-distribution.tsv, orange-verdict.json(마지막)
GATE_PATHS = 계획서, scripts/research/orange/*.py, orange-cache-manifest-is.json, orange-cache-manifest-oos.json, IS_ARTIFACTS 1~9
binding = {
  plan_sha256: docs/research/orange-approximation-plan.md,
  code_sha256: sha256( 경로 순으로 정렬한 "경로\tsha256\n" 줄들 ), 대상 = scripts/research/orange/*.py,
               services/core-lib/core_lib/indicators/primitives.py, volatility.py, momentum.py, services/core-lib/core_lib/types/candle.py,
               services/backtest-service/backtest_service/adapters/cost_model.py,
  cost_params_sha256: BacktestCostModel().params를 키 순서로 "키\t값 문자열\n"로 적은 바이트,
  is_manifest_sha256: var/research/orange/cache/is/manifest.json,
  oos_manifest_sha256: docs/research/orange-cache-manifest-oos.json(캐시 단계가 쓴 사본, 가격을 담지 않음. OOS 캐시 파일 바이트를 선택 전에 묶는다),
  is_files_sha256: IS_ARTIFACTS 1~8마다, 방금 쓴 바이트의 sha256
}
GateLock: var/research/orange/gate.lock에 fcntl.flock(LOCK_EX | LOCK_NB). 이미 잡혀 있으면 GateBusyError. cache, bars, is, oos, explore,
  verify가 명령 내내 쥔다. 그래서 IS 쓰기와 개봉 확인·OOS 계산이 겹치지 않는다.
개봉 기록 docs/research/orange-oos-open.json: 연구 전체에 하나, 고정 경로. open(path, "x")로 만든다. 내용 = OpenRecord(6.20절 JSON 규칙).
  관문의 모든 확인이 통과한 뒤, OOS 캐시를 열기 전에 만든다. 계산이 실패해도 지우지 않는다. 작업자는 기록을 OOS_ARTIFACTS와 함께 커밋한다.
고정 커밋: open과 reader_for_rerun은 시작할 때 `git rev-parse HEAD`를 한 번 불러 head로 고정하고, 모든 git 확인(log, diff, show, merge-base)과
  OpenRecord.head_commit에 그 head를 쓴다. 둘 다 GateResult(reader, selection, selection_sha256, head)를 돌려준다. selection은 확인한 바로 그
  바이트에서 파싱한 SelectionRecord이고, oos·verify·explore의 평가는 이것만 쓰며 orange-selection.json을 다시 읽지 않는다.
완료 판정(completion): orange-verdict.json은 OOS_ARTIFACTS의 마지막 파일이고 completion = {open_record_sha256: 기록 바이트의 sha256,
  selection_sha256: GateResult.selection_sha256, oos_files: 판정 앞 OOS_ARTIFACTS의 [경로, 방금 쓴 바이트의 sha256] 목록(6.16절 순서)}을 담는다.
"개봉했으나 완료되지 않음"(incomplete) = 기록은 있고, 판정 파일이 없거나 completion이 없거나 형식이 깨졌거나 맞지 않음(아래 완료 확인 중 하나라도 거짓).
  중단된 개봉의 유일한 처리는 멈춤이다: verify와 explore는 OosIncompleteError("개봉 기록은 있으나 완료 판정이 없거나 맞지 않음, 표본 외를 다시
  평가하지 않음, 관리자에게 보고")로 OOS를 한 번도 읽지 않고, oos는 OosAlreadyOpenedError다. 이어서 계산하는 경로는 두지 않는다.
"이미 개봉함" = 기록 파일이 있거나, head의 이력에 기록을 담은 커밋이 있음(`git log -1 head -- 기록 경로`가 비지 않음).
IS 쓰기 단계(cache, bars, is)는 "이미 개봉함"이면 SelectionFrozenError로 쓰기를 거부한다.
다시 읽기(verify, explore)의 조건, 이 순서로 확인: (1) 기록이 있음(없으면 OosNotOpenedError) (2) 기록 바이트가 head에 커밋된 바이트와 같고, 기록의
  head_commit이 head의 조상이고, 현재 selection 바이트가 head와 같고 그 sha256이 기록의 selection_sha256과도, head_commit 시점 selection의 sha256과도
  같고, 현재 binding이 기록의 binding과 같다(아니면 OosGuardError) (3) 판정 파일이 있음(없으면 OosIncompleteError) (4) 판정 바이트가 head와 같고
  label(" [underpowered]" 제외)이 6.14절 네 값 중 하나(아니면 OosGuardError) (5) 완료 확인: 먼저 구조, 다음 값. 구조는 completion이 JSON 객체이고
  키가 정확히 open_record_sha256, selection_sha256, oos_files 셋이며, 두 sha256 값이 소문자 16진수 64자 문자열이고, oos_files가 목록이고 그 원소가
  모두 길이 2인 목록 [문자열 경로, 소문자 16진수 64자 sha256]이다. 구조가 맞을 때만 값을 본다: open_record_sha256 = sha256(기록 바이트),
  selection_sha256 = 기록의 selection_sha256, oos_files의 경로 목록이 판정 앞 OOS_ARTIFACTS와 순서까지 같고, 각 파일이 있고 그 바이트가 head와 같고
  sha256이 적힌 값과 같다. 구조나 값이 하나라도 어긋나면 OosIncompleteError이고, 이 확인은 다른 예외(ValueError, TypeError, KeyError)를 내지 않는다.
  하나라도 거짓이면 OOS를 한 번도 읽지 않는다. 그래서 커밋되고 label이 맞는 자리 표시 판정이나 다른 개봉의 판정, 형식이 깨진 completion도 통과하지 못한다.
파싱 실패: 커밋된 기록·판정·selection 바이트는 `load_object`가 이 순서로 엄격하게 읽는다: 크기가 MAX_GATE_JSON_BYTES(1 MiB) 이하, UTF-8 BOM 없음,
  `bytes.decode("utf-8")`(strict) 성공, 모든 깊이의 객체에서 키 중복 없음(`object_pairs_hook`), JSON 해석 중 RecursionError 없음(깊은 중첩), 최상위가 객체.
  하나라도 어긋나거나, OpenRecord의 필드가 없거나 형이 다르거나, 판정의 label이 문자열이 아니면 그 단계의 OosGuardError다(`load_object`).
  6.20절의 형식(UTF-8, 키가 하나씩인 객체)을 어긴 바이트는 내용이 무엇이든 관문을 통과하지 않는다. 그래서 커밋된 기록·판정 바이트의 내용이 어떻든 다시 읽기 관문은 6.16절의
  관문 예외(OosNotOpenedError, OosGuardError, OosIncompleteError, CacheIntegrityError)로만 멈춘다. git 실행 실패 같은 환경 오류는 이 규칙 밖이다.
한계(공개): 이 관문은 절차상의 장치이고 위조를 막지 못한다. 기록을 커밋한 뒤 지우면 이력 확인이 잡고, 커밋 전에 지우거나 다른 checkout·clone을
  쓰거나 git 이력을 고쳐 쓰는 로컬 행위자는 막지 못한다. 막는 것은 실수로 다시 여는 것과 표본 외를 본 뒤 선택을 바꾸는 것의 흔적 없는 경로다.
```

### 6.17 무작위 진입 기준선

| 구분 | 정의 |
|---|---|
| 무작위 신호 | `random_signals(bars, window, tf_ms, key, prob)`: rng = `random.Random(key)`. 창의 활성 봉 j(i0..i_last)마다 오름차순으로 정확히 두 번 뽑는다: `u = rng.random()`, `v = rng.random()`. 포지션 상태와 무관하게 언제나 두 번 소비한다. `j < i_last`이고 `u < prob`이면 신호 `+1 if v < 0.5 else −1`, 아니면 0 |
| 판단 봉 제외 | 신호는 위 배열을 6.6절 시뮬레이터에 그대로 넣는다. 보유 중이거나 신호 청산 대기 중이면 버림(ignored_while_holding), 마지막 활성 봉은 신호 없음(뽑기는 소비), 체결 봉에서 6.3절 유효성이 거짓이면 거부(rejected_invalid_stop) |
| 합성 정확 귀무(시험 RAND-1) | 격자 random walk 봉을 집계 없이 바로 만든다: P_0 = 10000, h = 10.0, 봉마다 O_i = C_{i−1}, C_i = O_i ± h(동전), H_i = max(O_i, C_i), L_i = min(O_i, C_i). 그러면 TR = h이므로 ATR = h, d = 2h = 20, SL = P_e − 20, TP = P_e + 30이 모두 격자점이다. 봉마다 한 칸만 움직이므로 수준은 넘지 않고 정확히 닿고(넘침 없음, 시가 갭 없음), 한 봉이 손절과 목표를 함께 닿는 일이 없다(거리 5칸). 그래서 모든 청산가가 봉 종가의 정지 시각 값 C_τ이다(손절·목표는 그 봉의 종가가 수준이고, 신호 청산은 O_{j+1} = C_j, 창 끝은 C_last). 진입가 P_e = C_s이고 진입 결정은 과거만 본다. 종가 과정이 마팅게일이고 창 끝으로 정지 시각이 유계이므로 선택적 정지 정리에 따라 거래마다 E[P_x − P_e] = 0이고, d가 상수이므로 E[R_gross] = 0이 X1, X2, X3 모두에서 정확히 성립한다. 경로 200개 × 봉 600개(서로 독립, 경로마다 seed), 활성 구간은 봉 60부터, funding 없음 |
| 합성 귀무의 판정 식 | (a) 거래마다 시험이 6.7절 식을 따로 구현해 계산한 cost_R과 시뮬레이터 cost_R의 차이 ≤ 1e-12. (b) \|mean R_gross\| ≤ 4·sd(R_gross)/sqrt(n). 거래들은 겹치지 않고 각 거래의 R_gross는 진입 시점 정보에 대해 평균 0인 마팅게일 차분이므로 서로 상관이 없고, 보통의 표본평균 표준오차를 쓸 수 있다. (c) mean R_net = mean R_gross − mean cost_R(항등식) 이므로 (a)와 (b)를 합치면 "평균 R_net은 약 −평균 비용"이 된다 |
| 실제 자료 참고 기준선(`orange-baseline-is.tsv`) | 표본 내, tf × exit마다, key 6.20절. 밴드가 필요한 X2·X3는 가 계열 N=20의 밴드를 쓴다. 손절·비용·funding은 본 규칙과 같다. 평균 R_gross, 평균 cost_R, 평균 R_net과 구간을 적는다. 이것은 참고 기준선이며 계열·N이 다른 후보마다 맞춘 대조군이 아니다. 실제 가격은 마팅게일이 아니고 갭과 한 봉 양쪽 닿음이 있으므로 평균 R_gross가 0이라는 보장은 없다 |

### 6.18 탐색(선택된 조합만, 판정 뒤, 선택에 쓰지 않음)

모든 탐색은 표본 내 창과 표본 외 창에서 따로 계산하고 결과 행에 `탐색`을 붙인다. 선택된 조합이 없으면 "해당 없음: 선택 없음"만 쓴다.

| 분석 | 정의 |
|---|---|
| 계좌 기준(종목별, 네 종목 동시) | 6.19절 공유 장부 |
| 비용 1.5배 | f, σ_in, σ_out에 1.5를 곱한다(`CostParams.scaled(1.5)`). gap 배수와 funding은 그대로 둔다 |
| 연도별 | 청산 봉 시작 시각의 UTC 연도별로 6.9절 지표 |
| 요소 제거(배정문) | 진입은 D1으로 고정한다: (a) 돌파만(`use_trend = use_gauge = False`) (b) 돌파 + 추세선 색(`use_gauge = False`) (c) 돌파 + 추세선 색 + 게이지. 주기, 계열, N, 게이지 종류, 청산은 선택 조합 그대로. 선택 조합이 D1이면 (c)는 선택 조합과 같다 |
| 요소 제거(D2 맞춤, 추가) | 선택 조합이 D2일 때만, 같은 세 행을 D2로 계산하고 `D2 맞춤`으로 따로 표시한다. 배정문의 "돌파만" 행과 섞지 않는다 |
| 값 주변 | ATR 배수 1.5, 2.5(`SimParams.atr_mult`). 선택 조합이 D2일 때만 리테스트 2회(`min_touches = 2`), 리테스트 대기 6봉·24봉(`retest_window`). D1이면 "해당 없음"으로 적는다 |
| 중앙선 손절(#68 필요) | `stop_mode = CENTER`: SL = M_s, d = s·(P_e − M_s). 6.3절 유효성이 거짓이면 거부(개수 기록). X1이면 TP = P_e + s·1.5·d. X2·X3는 목표 없음. 나머지는 선택 조합 그대로 |
| 분할 청산(#67 필요) | `partial = True`. 선택 조합의 청산 규칙 대신 아래 두 다리를 쓴다. 다리 A(가중치 0.5): 손절 SL과 목표 TP = P_e + s·1.5·d. 다리 B(가중치 0.5, runner): 손절 SL과 X2 밴드 청산. 규칙: (1) 두 다리는 같은 SL을 쓰고 손절은 열린 모든 다리를 같은 가격에 닫는다(같은 봉 손절 우선). (2) 다리 B의 X2 판단은 다리 A의 목표가 체결된 봉의 다음 봉부터 한다(`runner_from = j + 1`). 목표 체결 봉에서 2차 밴드에 닿아도 세지 않는다(봉 안 순서를 모르므로). (3) 다리 A가 열려 있는 동안 다리 B는 손절로만 닫힌다. (4) 포지션은 두 다리가 모두 닫힐 때까지 그 종목을 차지한다. (5) 창 끝에서 열린 다리는 C_last로 닫는다. (6) 거래 기록은 하나다: R_gross, cost_R, R_net은 6.8절의 가중 합, exit_ms·exit_reason·exit_kind는 마지막에 닫힌 다리의 값, legs 열(6.20절)에 다리마다 원자료 없이 R과 funding을 다시 계산할 수 있는 값(이유, 청산 종류, 시각, 청산 봉 시작, 기준가, gap, 비용, funding 합과 개수, R_net)을 적는다. 각 다리의 funding은 그 다리의 보유 구간으로 6.7절 규칙을 적용한다. (7) 두 다리가 모두 열린 채 창이 끝나면 둘 다 C_last로 닫는다 |
| 5분봉 | `5m`으로 같은 조합을 두 창에서 계산 |

### 6.19 계좌 기준 공유 장부(`ledger.run_ledger`, 탐색)

```text
입력: 선택 조합의 거래(한 종목 또는 네 종목, 모두 같은 주기 Δ), 창 W, CostParams, MMR
수 표현: 장부의 모든 금액, 수량, 비율은 fractions.Fraction(정확한 유리수)이다. 입력 float(P_e = entry_ref, d = stop_distance, P_x = exit_ref, funding의
      c(ev), 다리 가중치, CostParams의 f, σ_in, σ_out, gap 배수)는 Fraction(x)로 바꾼다. 이 변환은 float의 2진 값을 그대로 옮기므로 오차가 없다.
      상수는 ACCOUNT_RISK = 1/100, ACCOUNT_LEV_CAP = 5(4.1절)이다. 유한하지 않은 입력은 Fraction(x)에서 ValueError나 OverflowError로 멈춘다.
      float로 바꾸는 것은 LedgerResult를 만들 때뿐이고, 장부 안의 어떤 판단도 float 값을 쓰지 않는다. 그래서 허용폭, 반복 내림, 정밀도 오류가 없다.
상태(LedgerState): E (실현 자본, E_0 = 1), open = {거래: OpenSlot(q, F_e, w_open)}, peak = 1, mdd = 0, max_lev = 0,
      truncated_cap = 0, skipped_cap = 0, insolvent = False
사건(거래마다): ENTRY(entry_ms), FUNDING(다리마다 포함된 사건의 t_set_ms, c(ev)), EXIT(다리마다 recognized_ms(L))
recognized_ms(L) = L.exit_bar_open_ms + Δ   if L.reason == TARGET and L.kind == OPEN_FILL
                 = L.exit_ms                  그 밖
  (시가 목표 체결은 손절 우선 규칙 때문에 그 봉의 남은 가격(롱은 저가)이 손절에 닿지 않아야 확정된다. 그래서 장부는 그 봉 끝에서 인식하고,
   같은 시가에 다른 종목의 진입 크기를 정할 때 쓰지 않는다. 진입은 봉 시작에만 있으므로 봉 안 시각의 사건은 크기 결정에 쓰이지 않는다)
같은 시각의 순서: FUNDING, EXIT, ENTRY 순. 같은 종류는 종목 순서(BTC, ETH, SOL, XRP), 같은 거래의 다리는 A, B 순
  (봉 시작에서 정산이 체결보다 먼저이고, 같은 시각의 청산이 같은 시각의 진입보다 먼저 자본과 한도를 비운다.
   INTRABAR 청산은 T_j + Δ에 반영하므로 실제보다 늦게 반영된다. 미래 정보를 앞당겨 쓰지 않는다)
open_notional = Σ_{open} w_open,k · q_k · F_e,k                 (분할 청산 뒤에는 남은 가중치만. 정확한 합이라 더하는 순서와 무관)
lev(E) = open_notional / E                                       (상한 확인, max_lev, 보고가 모두 이 한 값을 쓴다)
F_e = P_e · (1 + s·σ_in)
ENTRY: c_in = f·F_e + σ_in·P_e                                   (단위 수량당 진입 비용)
       room = ACCOUNT_LEV_CAP · E − open_notional
       room ≤ DUST_ROOM_FRAC · ACCOUNT_LEV_CAP · E → 건너뜀, skipped_cap += 1 (이 거래의 나머지 사건도 건너뜀. 비교는 정확한 Fraction)
       q_risk = ACCOUNT_RISK · E / d
       q_cap = room / (F_e + ACCOUNT_LEV_CAP · c_in)
       q = floor_qty(min(q_risk, q_cap))
       q_cap < q_risk 이면 truncated_cap += 1             (상한 때문에 위험 기준보다 작게 들어감. 격자 내림은 세지 않음)
       open에 OpenSlot(q, F_e, 1)을 넣고 E −= q · c_in, accepted에 거래를 넣음   (진입 수수료와 진입 슬리피지는 진입 시각에 실현)
먼지 여유 규칙(DUST_ROOM_FRAC = Fraction(1, 2^40), 관리자 확인 필요): 남은 여유가 상한 명목금액 5·E의 2^−40(약 9.1·10^−13) 이하이면 그 여유로
       들어갈 진입은 경제적으로 의미 없는 크기이므로 건너뛴다. 이 문턱은 상한이 크기를 정한 진입 바로 뒤에 남는 격자 잔여(아래, 5·E의 2^−63 미만)보다
       크고, 실제 크기의 진입보다 훨씬 작다. 문턱 근처의 판정은 격자 장부의 정확한 값이 정한다(아래 명세).
floor_qty(x), x > 0: k = x.numerator.bit_length() − x.denominator.bit_length() − QTY_BITS, g = 2^k 일 때 floor(x / g) · g.
       x 이하인 g의 배수 중 가장 큰 값이다. 격자 간격: 분자와 분모의 비트 길이를 a, b라 하면 2^(a−1) ≤ 분자 < 2^a, 2^(b−1) ≤ 분모 < 2^b이므로
       2^(a−b−1) < x < 2^(a−b+1)이고, k = a − b − QTY_BITS이므로 2^63 < x/g < 2^65다. 그래서 결과 = m·g이고 정수 m = floor(x/g)는
       2^63 ≤ m < 2^65(64비트 또는 65비트)다. 결과의 유효 2진 비트 수(기약 분자에서 끝의 0을 뺀 비트 길이)는 65 이하이고, 64비트로 고정된 격자가
       아니다(예: x = 3/5면 k = −65이고 m은 65비트, x = 1/3이면 m은 64비트). 결과의 분모는 2의 거듭제곱이고 2^max(0, −k) 이하다.
       결과는 2^63·g 이상이므로 언제나 0보다 크고, 줄어드는 양 x − 결과는 g보다 작으며 g < 2^−63·x다.
명세: 격자 장부(floor_qty 내림, 먼지 여유 규칙, 파산 문턱)가 그대로 이 장부의 정의다. 같은 입력에서 언제나 같은 값을 내는 결정적 함수이고, 재현에는
       그것으로 충분하다. 격자 없는(순수 Fraction) 장부와 결과가 같다고 주장하지 않는다. 문턱에서 2^−40 안쪽인 경우에는 격자 잔여가 건너뜀이나 파산
       판정을 바꿀 수 있고(LED-19, LED-20), 그 판정은 이 정의를 따른다. 격자 간격도 위 k가 정의이므로, 유효 비트 수를 정확히 64로 고정하는 다른
       격자는 같은 문턱 근처에서 다른 판정을 낼 수 있고 명세가 아니다(LED-22). 계좌 기준 숫자는 경계 동작이 격자로 정의된 탐색 결과이고, 문턱에서 2^−40
       안쪽인 경우는 이 정의가 정한다.
상한이 정확히 지켜지는 이유(실수 연산이 아니라 유리수 연산의 항등식):
       진입 뒤 5·E' − open_notional' = 5·(E − q·c_in) − open_notional − q·F_e = room − q·(F_e + 5·c_in) = (q_cap − q)·(F_e + 5·c_in).
       q ≤ q_cap이므로 이 값은 0 이상이고 정확한 lev ≤ 5다(허용폭 없음). 위험 기준이 크기를 정하면(q ≤ q_risk < q_cap) 0보다 크다.
       상한이 크기를 정하면(q = floor_qty(q_cap)) 이 값은 0 이상이고 2^−63 · room ≤ 2^−63 · 5·E 미만이다. c_in < F_e(단위 진입 비용이 체결가보다 작음. 기본 비용에서 c_in ≈ 0.001·F_e)이면
       q·c_in < room/6 ≤ 5·E/6이라 E' > E/6이므로, 이 잔여는 2^−40 · 5·E'보다 작고 같은 시각에 이어서 오는 진입은 먼지 여유 규칙으로 건너뛴다.
       room > 0, open_notional ≥ 0, q > 0이므로 E' = E − q·c_in > 0이다. 상한 확인과 기록된 포지션은 같은 OpenSlot 값으로 계산한다.
       funding 이익이나 청산으로 생긴 여유가 문턱보다 크면 실제 여유이므로 새 진입에 쓴다.
FUNDING: E −= q · w_L · c(ev)                                      (정산 시각에 실현)
EXIT(다리 L): E += q · w_L · ( s·(P_x − P_e) − f·F_x − σ_x·P_x ), F_x = P_x·(1 − s·σ_x) ; w_open −= w_L ; w_open = 0이면 open에서 뺀다
각 사건 뒤, 이 순서로: peak = max(peak, E) ; mdd = max(mdd, (peak − E)/peak)  (peak ≥ 1이라 나눗셈은 언제나 정의됨) ;
            E ≤ DUST_ROOM_FRAC · E_0 (= 2^−40, 관리자 확인 필요) → insolvent = True, 장부 멈춤(E로 나누지 않음) ; 아니면 max_lev = max(max_lev, lev(E))
            (문턱은 시작 자본 E_0 = 1의 2^−40인 고정값이고 고점이나 현재 자본에 비례하지 않는다. 시작 자본의 2^−40 이하는 경제적으로 파산으로 본다.
             이 문턱은 E_0 근처의 계좌가 E ≈ 10^−20 같은 자본으로 거래를 이어 가는 경우를 막는다. 계좌가 커진 뒤에는 고점의 아주 작은 비율로 줄어든
             자본도 이 고정 문턱보다 크면 파산이 아니고 장부가 이어진다. 예: 자본이 약 4.97·10^9로 커진 뒤 상한 진입과 funding으로 E가 약 1.7·10^−10이
             되어도 문턱보다 크므로 계속한다(LED-21). 이것이 정의된 동작이다)
결과(여기서만 float): e_end = float(E) (insolvent면 0.0), annual_return = e_end^(365 / W.days) − 1 (float 거듭제곱, insolvent면 −1.0),
      max_dd_realized = float(mdd) (insolvent면 1.0), taken = |accepted|, truncated_cap, skipped_cap, max_leverage = float(max_lev), insolvent.
      float(Fraction)은 가장 가까운 float로 반올림하고 5.0은 float로 정확하므로, 정확한 값이 5 이하이면 보고 값도 5.0 이하다.
상한을 지키는 때: 진입 직후(진입 비용을 뺀 뒤)에만 정확한 lev(E) ≤ 5를 지킨다(허용폭 없음). 그 뒤 funding이나 손실로 E가 줄어 5배를
  넘어도 포지션을 줄이지 않는다. 그 정도는 max_leverage(진단)로 보고하고, 넘은 상태에서는 room ≤ 0이고 따라서 먼지 여유 문턱 이하라 새 진입이 건너뛰어진다.
실행 시간: 장부는 선택된 조합 하나에만 돈다(종목 넷과 ALL, 두 창). 격자 내림이 없으면 위험 기준 수량 E/(100·d)가 거래마다 E의 분모에 d의 분자를
  곱해 분모가 거래당 약 165비트 자라고, 측정에서 거래 1,600건에 88초였으며 시간은 거래 수의 세제곱에 가깝게 늘었다. 격자 내림 뒤에는 모든 값이
  2진 유리수(분모가 2의 거듭제곱)라 분모가 거래 수와 무관하게 300비트 안팎에 머문다. 이 절의 의사코드(8절 `ledger.py`)를 그대로 실행한 5차 반영
  측정에서 무작위 거래 20,000건(네 종목, 분할 다리, funding, gap 포함, 모든 사건 처리) 두 묶음이 1.9초와 1.8초, E 분모 최대 302비트와 248비트였다
  (한 묶음은 손실로 E가 10^−15 근처까지 내려가므로 파산 문턱을 0으로 두고 끝까지 잰 값, 다른 묶음은 이익으로 커지는 경우). 그래서 격자 내림은 유지한다.
한도와 레버리지의 기준: 열린 포지션의 명목금액은 진입 체결가 F_e로 잰다(시가 평가 안 함). 자본 E는 실현 자본이다.
낙폭: 실현 자본 기준이다. 보유 중 평가손익을 반영하지 않으므로 시가 평가 낙폭과 다르다. 두 낙폭은 고점이 달라 어느 쪽이 크다고 정할 수 없다
  (다른 종목의 평가이익이 실현손실을 덮는 순간에는 실현 낙폭이 더 크다). 시가 평가 낙폭은 계산하지 않는다고 보고서에 적는다.
강제청산은 모델링하지 않는다. 정적 진단: LIQ_DIST = float(1/ACCOUNT_LEV_CAP) − MMR (float, = 0.2 − 0.004 = 0.196, 5배 격리 증거금의 진입 시점 강제청산 거리,
  liquidation.price와 같은 식). 플랫폼은 funding이 격리 증거금을 바꿀 때마다 강제청산 가격을 다시 계산하므로(1절) 이것은 처음 임계값 기준의
  진단일 뿐이다. 장부가 받아들인 거래(accepted, 파산으로 멈춘 뒤의 거래는 들어가지 않음) 중 mae_frac ≥ LIQ_DIST인 거래 수를 liq_bound_breaches로 적는다.
  0보다 크면 보고서에서 그 계좌 결과에 "강제청산 미모델링 한계 초과"를 붙인다.
  (위험 1%, 손절 거리 d에서 한 포지션의 명목금액은 대략 E·0.01·P_e/d이고, 5배 상한이 걸리는 것은 대략 d/P_e < 0.002일 때다.)
```

### 6.20 결과 파일 형식(바이트 단위 재현)

```text
TSV: UTF-8, 줄 끝 LF, 첫 줄 머리글, 구분 탭, 따옴표 없음, 파일 끝 LF 하나
값: float는 repr(x)(Python 3.12 최단 왕복 표현), −0.0은 0.0으로 바꾼다, NaN → nan, +∞ → inf, −∞ → -inf
    int는 십진수, bool은 true/false, None은 빈 칸, Enum은 이름, 원시 DB 숫자 문자열(rate_text, 캐시 가격)은 받은 그대로
JSON: json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
      유한하지 않은 float는 문자열 "nan", "inf", "-inf"로 바꾼 뒤 dumps한다. None은 null
gzip: gzip.GzipFile(fileobj=..., mode="wb", compresslevel=9, mtime=0, filename="")  (헤더에 시각과 파일 이름이 없다)
행 순서:
  trades: (combo_id, 종목 순서, entry_ms)   (종목·조합 안에서 포지션은 하나이므로 entry_ms가 유일)
  metrics: (combo_id, 종목 순서 BTC ETH SOL XRP ALL, window, side 순서 both long short)
  scores, oos-distribution(p 값 포함): combo_id
  funding-events: (종목 순서, t_raw_ms)
  features: (종목 순서, tf, family, n)
trades 열: combo_id, label, symbol, side, signal_open_ms, signal_close, entry_ms, entry_ref, stop_distance, exit_ms, exit_bar_open_ms,
           exit_reason, exit_kind, exit_ref, gap_filled, fee_per_unit, slippage_per_unit, funding_per_unit, funding_n, mae_frac,
           r_gross, cost_r, r_net, holding_hours, legs
legs 열: 분할 청산만, 그 밖에는 빈 칸(다리 하나의 값은 거래 열과 같다). 다리마다 ":"로 이은 role, reason, kind, exit_ms, exit_bar_open_ms, exit_ref,
         gap, fee_pu, slip_pu, funding_pu(Σ c), funding_n, r_net 을 "|"로 잇는다(A 다음 B). 값 표기는 아래 규칙.
         다리의 R 재구성은 이 값과 부모 행의 side, entry_ref, stop_distance(가중치는 role로 A·B 각 0.5)를 함께 쓴다
funding-events 열: symbol, t_raw_ms, t_set_ms, rate_text, price
seed 문자열(random.Random(str)은 문자열을 SHA-512로 seed하므로 PYTHONHASHSEED와 무관):
  CI:       "orange-64|ci|<window>|<label>|<symbol 또는 ALL>|<side>"
  판정:     "orange-64|verdict|<label>"
  p 값:     "orange-64|pval|OOS|<label>"
  기준선:   "orange-64|baseline|<symbol>|<tf>|<exit>"
  탐색 CI:  "orange-64|explore|<분석 이름>|<window>|<symbol 또는 ALL>"
manifest: {"schema": "orange-cache/1", "window": "IS" 또는 "OOS", "start_ms", "end_ms", "symbols": [...],
           "minute_files": [{"path", "symbol", "rows", "first_ms", "last_ms", "sha256"}],
           "funding_files": [{"path", "symbol", "rows", "first_raw_ms", "last_raw_ms", "sha256"}],
           "monthly": [{"symbol", "month", "rows", "funding_rows"}], "stage0_check_sha256": orange-data-check.tsv의 sha256,
           "read_only_probe": "on"}
selection.json: {"status", "steps", "selected", "fallback_used", "optimistic", "binding", "git_head_at_write"}
  git_head_at_write = `is` 실행 때의 `git rev-parse HEAD`. verify는 다시 만들 때 현재 HEAD가 아니라 커밋된 파일에 적힌 이 값을 쓴다
OpenRecord: {"opened_at_utc", "head_commit", "selection_sha256", "binding"}  (head_commit = open이 고정한 head, selection 커밋을 담음)
verdict.json: {"label", "selected", "pooled_mean_r_net", "ci_lo", "ci_hi", "positive_symbols", "n_trades", "underpowered", "oos_rank",
               "completion": {"open_record_sha256", "selection_sha256", "oos_files": [[경로, sha256], ...]}}  (oos_files는 판정 앞 OOS_ARTIFACTS 순서.
               completion의 키는 이 셋뿐, 경로는 문자열, sha256은 hexdigest()의 소문자 16진수 64자)
크기 한도: 쓰기 전에 직렬화한 바이트가 MAX_RESULT_BYTES를 넘으면 ResultTooLargeError, 파일을 만들지 않는다. 관문이 다시 읽는 selection.json과
  verdict.json은 MAX_GATE_JSON_BYTES(1 MiB)를 넘으면 같은 오류다(OpenRecord는 고정 필드뿐이라 1 KiB 안팎). 그래서 정상 산출물은 관문의 읽기 한도에 걸리지 않는다.
```

## 7. 순서도

범례: 모든 상자는 `<<new>>`(`scripts/research/orange/`)다. 괄호 안은 함수 이름이다.

### 7.1 연속성과 집계(`bars.aggregate`)

```mermaid
flowchart TD
    A["1m rows, requested [start_ms, end_ms), Δ (aggregate)"] --> B{"open_ms list equals start_ms, start_ms+60000, ..., end_ms−60000?"}
    B -- no --> E1["raise MinuteContiguityError (gap, duplicate, reversed, off-grid, out of bounds)"]
    B -- yes --> L{"start_ms % Δ == 0?"}
    L -- no --> E2["raise IncompleteBarError (leading bucket)"]
    L -- yes --> C["group by bucket = floor(open_ms / Δ)·Δ"]
    C --> D{"bucket has all Δ/60000 minutes?"}
    D -- yes --> F["Bar(O first, H max, L min, C last, V sum with NULL as 0.0)"]
    D -- no --> T["trailing bucket cut by end_ms, drop it (unfinished bar)"]
```

연속성을 먼저 확인했으므로 마지막이 아닌 버킷은 언제나 완전하다. 불완전 버킷은 `end_ms`가 버킷 안에 있을 때의 마지막 버킷뿐이다.

### 7.2 추세선 색(`features.trend_colors`)

```mermaid
flowchart TD
    S["state = NONE"] --> Z["i = 0: trend_0 = NONE"]
    Z --> L["for each bar i ≥ 1"]
    L --> N{"M_i or M_{i-1} is NaN?"}
    N -- yes --> K["trend_i = state (unchanged)"]
    N -- no --> D{"Δ = M_i − M_{i−1}"}
    D -- "Δ > 0" --> G["state = GREEN"]
    D -- "Δ < 0" --> P["state = PURPLE"]
    D -- "Δ == 0.0" --> K
    G --> K
    P --> K
    K --> L
```

### 7.3 RSI 게이지(`features.gauge_g1`, `features.gauge_g2`)

```mermaid
flowchart TD
    subgraph G1
      a1{"RSI_i is NaN?"} -- yes --> a2["NONE"]
      a1 -- no --> a3{"RSI_i ≥ 50"}
      a3 -- yes --> a4["GREEN"]
      a3 -- no --> a5["PURPLE"]
    end
    subgraph G2
      b0["state = NONE before index 0"] --> b1{"RSI_i is NaN?"}
      b1 -- yes --> b5["G2_i = state"]
      b1 -- no --> b2{"RSI_i ≤ 30"}
      b2 -- yes --> b3["state = GREEN"]
      b2 -- no --> b4{"RSI_i ≥ 70"}
      b4 -- yes --> b6["state = PURPLE"]
      b4 -- no --> b5
      b3 --> b5
      b6 --> b5
    end
```

### 7.4 진입 상태 기계(`signals.d1_signals`, `signals.d2_signals`)

D1(롱; 숏은 U1→L1, ≤→≥, >→<, GREEN→PURPLE):

```mermaid
flowchart TD
    k["bar k ≥ 1"] --> f{"finite(k)?"}
    f -- no --> z["signal_k = 0"]
    f -- yes --> b{"C_{k−1} ≤ U1_{k−1} and C_k > U1_k"}
    b -- no --> z
    b -- yes --> c{"match(+1, k): trend GREEN if use_trend, gauge GREEN if use_gauge"}
    c -- no --> z
    c -- yes --> s["signal_k = +1"]
```

D2(롱 상태 기계 하나; 숏은 대칭으로 따로 돈다: breakout −1, touched H_k ≥ L1_k, cancel C_k > M_k, confirm C_k < O_k and C_k < L1_k and C_k < min(T), 색 PURPLE):

```mermaid
flowchart TD
    I["IDLE"] --> k1["next bar k"]
    k1 --> fin{"finite(k)?"}
    fin -- no --> R0["state = IDLE"] --> k1
    fin -- yes --> st{"state"}
    st -- IDLE --> br{"breakout(+1, k)"}
    br -- no --> k1
    br -- yes --> AR["ARMED: b = k, T = empty"] --> k1
    st -- ARMED --> cn{"cancel: C_k < M_k"}
    cn -- yes --> R1["state = IDLE (bar k cannot arm)"] --> k1
    cn -- no --> cf{"len(T) ≥ min_touches and C_k > O_k and C_k > U1_k and C_k > max(T)"}
    cf -- yes --> col{"match(+1, k)"}
    col -- yes --> SIG["signal_k = +1, then state = IDLE"] --> k1
    col -- no --> CON["pattern consumed without signal, state = IDLE"] --> k1
    cf -- no --> tc{"L_k ≤ U1_k and (k ≤ b + retest_window or T not empty)"}
    tc -- yes --> AP["append H_k to T"] --> ex
    tc -- no --> ex{"T empty and k ≥ b + retest_window"}
    ex -- yes --> R2["expire: state = IDLE"] --> k1
    ex -- no --> k1
```

규칙: ARMED 동안 새 돌파는 무시한다(상태 유지). 상태가 IDLE로 바뀐 봉(입력 무효, 취소, 신호, 소진, 만료)은 같은 봉에서 새 패턴을 시작하지 않는다.
돌파 봉 b 자체는 확인 대상이 아니다. 저가가 밴드 이하인 봉은 봉 전체가 밴드 아래여도 닿음이다.

### 7.5 봉 한 개의 처리(`simulator.simulate`)

```mermaid
flowchart TD
    J["bar j in window (i0..i_last), check T_j == T_{j−1} + Δ else BarGapError"] --> PE{"pending signal exit?"}
    PE -- yes --> FX["close pending legs at O_j, OPEN_FILL, gap False, exit_ms T_j, reason BAND2 or CENTER"] --> PN
    PE -- no --> PN{"pending entry (s, side)?"}
    PN -- yes --> VD{"d, SL, TP valid (6.3)?"}
    VD -- no --> RJ["rejected_invalid_stop += 1, no position"] --> PR
    VD -- yes --> EN["open: P_e = O_j, legs FULL or A and B"] --> PR
    PN -- no --> PR{"position open?"}
    PR -- yes --> PT["update mae_frac, protective check on bar j (7.6)"] --> LB
    PR -- no --> LB{"j == i_last?"}
    LB -- yes --> EW{"position open?"}
    EW -- yes --> CW["close open legs at C_j, WINDOW_END, exit_ms window.end_ms"] --> STOP["end of window"]
    EW -- no --> STOP
    LB -- no --> SX{"position open?"}
    SX -- yes --> RU{"partial and (leg A open or j < runner_from)?"}
    RU -- yes --> ED
    RU -- no --> XC{"rule X2 or X3 (X2 for partial) hit on bar j?"}
    XC -- yes --> SP["set pending signal exit for open legs"] --> ED
    XC -- no --> ED
    SX -- no --> ED{"signal_j ≠ 0?"}
    ED -- no --> NX["next j"]
    ED -- yes --> HO{"position open?"}
    HO -- yes --> IG["ignored_while_holding += 1"] --> NX
    HO -- no --> PEN["pending entry = (j, signal_j)"] --> NX
```

X1(분할 아님)은 신호 청산이 없으므로 XC가 언제나 거짓이다.

### 7.6 보호 판정(`simulator.protect`, 롱; 숏은 대칭)

```mermaid
flowchart TD
    A["bar j, SL, TP of the open target leg or None"] --> S{"L_j ≤ SL"}
    S -- yes --> SO{"O_j ≤ SL"}
    SO -- yes --> SG{"O_j < SL"}
    SG -- yes --> S1["STOP all open legs, P_x = O_j, gap True, OPEN_FILL, exit_ms T_j"]
    SG -- no --> S0["STOP all open legs, P_x = SL, gap False, OPEN_FILL, exit_ms T_j"]
    SO -- no --> S2["STOP all open legs, P_x = SL, gap False, INTRABAR, exit_ms T_j + Δ"]
    S -- no --> T{"TP set and H_j ≥ TP"}
    T -- yes --> TO{"O_j ≥ TP"}
    TO -- yes --> TG{"O_j > TP"}
    TG -- yes --> T1["TARGET leg, P_x = O_j, gap True, OPEN_FILL, exit_ms T_j"]
    TG -- no --> T0["TARGET leg, P_x = TP, gap False, OPEN_FILL, exit_ms T_j"]
    TO -- no --> T2["TARGET leg, P_x = TP, gap False, INTRABAR, exit_ms T_j + Δ"]
    T1 --> RF["runner_from = j + 1 when partial"]
    T0 --> RF
    T2 --> RF
    T -- no --> N["no exit"]
```

손절과 목표가 같은 봉에서 모두 닿으면 첫 분기에서 손절로 끝난다. 체결 봉 e에서는 `O_e = P_e > SL`이므로 OPEN_FILL 손절이 생기지 않는다.

### 7.7 funding 포함(`simulator.included_funding`)

```mermaid
flowchart TD
    A["event ev (t_set_ms, c = s·rate·price), leg exit kind"] --> B{"entry_ms < t_set_ms"}
    B -- no --> X["exclude (settles before the entry fill at the same instant)"]
    B -- yes --> W{"t_set_ms < window.end_ms"}
    W -- no --> X
    W -- yes --> K{"exit kind"}
    K -- OPEN_FILL --> O{"t_set_ms ≤ exit_ms"}
    O -- yes --> I["include"]
    O -- no --> X
    K -- WINDOW_END --> I
    K -- INTRABAR --> P{"t_set_ms ≤ T_j"}
    P -- yes --> I
    P -- no --> Q{"t_set_ms < T_j + Δ"}
    Q -- no --> X
    Q -- yes --> R{"c > 0 (adverse)"}
    R -- yes --> I
    R -- no --> X
```

### 7.8 선택과 판정(`selection.select`, `selection.verdict`)

```mermaid
flowchart TD
    A["IS scores for 144 combos"] --> E{"eligible set E empty?"}
    E -- yes --> NV["status none_eligible, selected None, optimistic None"]
    E -- no --> TF["tf* = choose by tf means over E, pref 4h, 1h, 15m"]
    TF --> XS["x* = choose by exit means over E ∩ tf*, pref X1, X3, X2"]
    XS --> F4["fam*, n*, g*, e* = choose each over E2 = E ∩ tf* ∩ x*"]
    F4 --> IN{"(tf*, fam*, n*, g*, e*, x*) in E?"}
    IN -- yes --> SEL["selected = candidate, fallback_used False"]
    IN -- no --> FB["selected = best match in E2 by match count then simplicity, fallback_used True"]
    SEL --> CM["write IS_ARTIFACTS, orange-selection.json with binding last, then the worker commits them locally"]
    FB --> CM
    NV --> CM
    CM --> GU{"OosGate.open passes (7.9)?"}
    GU -- no --> ERR["OosGuardError or OosAlreadyOpenedError, stop"]
    GU -- yes --> O["simulate OOS for 144 combos, p values"]
    O --> NS{"selected is None?"}
    NS -- yes --> V0["효과 없음(선택 불가), rank None"]
    NS -- no --> P{"pooled mean R_net > 0"}
    P -- no --> V3["효과 없음"]
    P -- yes --> Q{"ci_lo > 0 and positive symbols ≥ 3"}
    Q -- yes --> V1["효과 있음"]
    Q -- no --> V2["양수이나 불확실"]
```

`choose` 안의 동률 규칙: 소수 12자리 Decimal 표현에서 최고 평균과의 차이가 `Decimal("0.05")` 미만(엄격)인 수준 중 선호 순서가 가장 앞인 것.

### 7.9 표본 외 관문(`oos_gate.open`, `oos_gate.reader_for_rerun`)

```mermaid
flowchart TD
    L{"GateLock acquired (LOCK_NB)?"} -- no --> GB["GateBusyError, no OOS read"]
    L -- yes --> PH["head = git rev-parse HEAD once, every check below uses head"]
    PH --> CMD{"command"}
    CMD -- oos --> A["open(repo_root, lock)"]
    A --> AO{"record file exists or record in head history?"}
    AO -- yes --> G2["OosAlreadyOpenedError, no OOS read"]
    AO -- no --> T{"GATE_PATHS all tracked and git diff --quiet head?"}
    T -- no --> G1["OosGuardError, no record, no OOS read"]
    T -- yes --> H{"selection bytes read once == git show head:selection?"}
    H -- no --> G1
    H -- yes --> B{"current Binding == binding parsed from those bytes?"}
    B -- no --> G1
    B -- yes --> R{"open(record, mode x) succeeds?"}
    R -- no --> G2
    R -- yes --> W["write OpenRecord(head, sha256 of those bytes, binding), fsync file and directory"]
    W --> M{"oos manifest sha256 == binding.oos_manifest_sha256 and every file sha256 matches?"}
    M -- no --> G3["CacheIntegrityError, record stays, incomplete opening, report to manager"]
    M -- yes --> OK["return GateResult(reader, selection parsed from the verified bytes, selection_sha256, head): oos writes OOS_ARTIFACTS then verdict with completion, verify compares and writes nothing, explore writes explore files"]
    CMD -- "verify or explore" --> RR{"record exists?"}
    RR -- no --> NO["OosNotOpenedError: verify ends after IS with exit 0, explore exits 3, no OOS read"]
    RR -- yes --> RC{"record bytes == head, load_object strict (≤ 1 MiB, UTF-8 no BOM, no duplicate keys, no RecursionError) as OpenRecord, head_commit ancestor of head?"}
    RC -- no --> G1
    RC -- yes --> RS{"selection bytes == head and sha256 == record.selection_sha256 == sha256 of selection at head_commit?"}
    RS -- no --> G1
    RS -- yes --> RB{"current Binding == record binding?"}
    RB -- no --> G1
    RB -- yes --> VE{"verdict file exists?"}
    VE -- no --> INC["OosIncompleteError: incomplete opening, hard stop, no second evaluation, report to manager, exit 3, no OOS read"]
    VE -- yes --> VC{"verdict bytes == head, load_object strict as a JSON object, label is a string and base label in the four labels?"}
    VC -- no --> G1
    VC -- yes --> CS{"completion well formed: object with exactly the three keys, both sha256 values 64 lowercase hex, oos_files a list of [str path, 64 lowercase hex] pairs?"}
    CS -- no --> INC
    CS -- yes --> CP{"open_record_sha256 == sha256(record bytes), selection_sha256 == record.selection_sha256, oos_files paths == OOS_ARTIFACTS before verdict in order, each file == head and its sha256 matches?"}
    CP -- no --> INC
    CP -- yes --> M
```

### 7.10 공유 장부 사건 하나(`ledger.run_ledger`)

```mermaid
flowchart TD
    A["next event by (time, FUNDING < EXIT < ENTRY, symbol order, leg order), EXIT time = recognized_ms, open-target fills at bar end"] --> K{"kind"}
    K -- ENTRY --> Q["all Fraction: F_e = P_e·(1 + s·σ_in), c_in = f·F_e + σ_in·P_e, room = 5·E − open_notional (w_open·q·F_e summed)"]
    Q --> CAP{"room ≤ DUST_ROOM_FRAC·5·E (exact, 2^-40, dust room incl. grid residual)?"}
    CAP -- yes --> SK["skipped_cap += 1, mark trade skipped"] --> NX
    CAP -- no --> QC["q_risk = E/(100·d), q_cap = room / (F_e + 5·c_in), q = floor_qty(min(q_risk, q_cap)) on the grid g = 2^k, k = bit_length(numerator) − bit_length(denominator) − 64, so q = m·g with integer 2^63 ≤ m < 2^65 (64 or 65 bits), 0 < q ≤ q_cap, so exact lev ≤ 5 after entry"]
    QC --> TR{"q_cap < q_risk?"}
    TR -- yes --> TC["truncated_cap += 1 (room left after entry is below 2^-63·5·E, so a same-time entry hits the dust rule)"] --> OP
    TR -- no --> OP["add OpenSlot(q, F_e, 1) to open, E −= q·c_in, add to accepted"] --> DD
    K -- FUNDING --> FS{"trade skipped?"}
    FS -- yes --> NX
    FS -- no --> FU["E −= q·w·c, no forced reduction"] --> DD
    K -- EXIT --> XS{"trade skipped?"}
    XS -- yes --> NX
    XS -- no --> EX["E += q·w·(s·(P_x − P_e) − f·F_x − σ_x·P_x), w_open −= w, remove at 0"] --> DD
    DD["peak = max(peak, E), mdd = max(mdd, (peak − E)/peak)"] --> IV{"E ≤ DUST_ROOM_FRAC (fixed 2^-40 of E_0 = 1, not of peak)?"}
    IV -- yes --> STOP["insolvent, stop ledger, no division by E, later trades never accepted"]
    IV -- no --> LV["max_lev = max(max_lev, open_notional / E), exact; float() only in LedgerResult"] --> NX["next event"]
```

### 7.11 표본 외 p 값(`metrics.block_pvalue`)

```mermaid
flowchart TD
    A["combo OOS daily sums r (D = 702), n_trades"] --> S{"n_trades < 30?"}
    S -- yes --> SP["status sparse, p NaN, not significant"]
    S -- no --> V{"all r_d equal?"}
    V -- yes --> ZV["status zero_variance, p NaN, not significant"]
    V -- no --> C["m = mean(r), z = r − m"]
    C --> B["10000 block draws, m*_b = mean(z[idx])"]
    B --> P["p = (1 + #(|m*_b| ≥ |m|)) / 10001"]
    P --> J["p_adj = min(1, 144·p), significant = p_adj < 0.05"]
```

## 8. 의사코드

```python
# orange/bars.py  <<new>>
def aggregate(rows: list[MinuteRow], start_ms: int, end_ms: int, tf_ms: int) -> list[Bar]:
    expected = range(start_ms, end_ms, 60_000)
    if len(rows) != len(expected) or any(r.open_ms != t for r, t in zip(rows, expected)):
        raise MinuteContiguityError(first_mismatch(rows, expected))
    if start_ms % tf_ms != 0:
        raise IncompleteBarError(start_ms)
    per = tf_ms // 60_000
    out = []
    for k in range(0, len(rows), per):
        g = rows[k : k + per]
        if len(g) < per:                       # only possible for the last bucket when end_ms % tf_ms != 0
            break                              # unfinished trailing bar
        out.append(Bar(g[0].open_ms, g[0].open, max(r.high for r in g), min(r.low for r in g),
                       g[-1].close, sum(r.volume or 0.0 for r in g)))
    return out

def funding_events(symbol, raw: list[tuple[int, str]], minute_open: Callable[[int], float]) -> list[FundingEvent]:
    events = []
    for t_raw, rate_text in raw:                                        # already sorted and checked at cache time
        t_set = t_raw // 60_000 * 60_000
        if t_raw - t_set >= FUNDING_MAX_OFFSET_MS: raise FundingTimestampError(t_raw)
        if events and events[-1].t_set_ms == t_set: raise FundingDuplicateError(t_set)
        events.append(FundingEvent(symbol, t_raw, t_set, rate_text, float(rate_text), minute_open(t_set)))  # MissingMinuteError
    return events

# orange/features.py  <<new>>
def build_features(bars, symbol, tf, family, n) -> SeriesFeatures:
    candles = [b.to_candle(symbol, tf) for b in bars]                  # core_lib.types.Candle
    closes = [c.close for c in candles]
    if family == "A":
        bb1 = bollinger_bands(candles, period=n, multiplier=1.0)
        bb2 = bollinger_bands(candles, period=n, multiplier=2.0)
        center = [v["middle"] for v in bb1]; u1 = [v["upper"] for v in bb1]; l1 = [v["lower"] for v in bb1]
        u2 = [v["upper"] for v in bb2]; l2 = [v["lower"] for v in bb2]
    else:
        center = linreg(closes, n); sd = residual_std(closes, n)
        u1 = [m + 1.0 * s for m, s in zip(center, sd)]; l1 = [m - 1.0 * s ...]; u2 = [m + 2.0 * s ...]; l2 = [m - 2.0 * s ...]
    atr_ = atr(candles, 14); rsi_ = rsi(candles, 14)
    return SeriesFeatures(..., trend=trend_colors(center), gauge_g1=g1(rsi_), gauge_g2=g2(rsi_))

def trend_colors(m: list[float]) -> list[Color]:
    out = [Color.NONE]; state = Color.NONE
    for i in range(1, len(m)):
        if not (isnan(m[i]) or isnan(m[i - 1])):
            dlt = m[i] - m[i - 1]
            if dlt > 0: state = Color.GREEN
            elif dlt < 0: state = Color.PURPLE
        out.append(state)
    return out

def g2(r: list[float]) -> list[Color]:
    out = []; state = Color.NONE
    for x in r:
        if not isnan(x):
            if x <= 30.0: state = Color.GREEN
            elif x >= 70.0: state = Color.PURPLE
        out.append(state)
    return out

def residual_std(values, n) -> list[float]:
    sx = n * (n - 1) / 2; sxx = n * (n - 1) * (2 * n - 1) / 6; den = n * sxx - sx * sx
    out = []
    for i in range(len(values)):
        if i + 1 < n or any(isnan(v) for v in values[i - n + 1 : i + 1]): out.append(NaN); continue
        y = values[i - n + 1 : i + 1]
        b = (n * sum(x * y[x] for x in range(n)) - sx * sum(y)) / den if n > 1 else 0.0
        a = (sum(y) - b * sx) / n
        out.append(sqrt(sum((y[x] - (a + b * x)) ** 2 for x in range(n)) / n))
    return out

def check_active_window(feats, bars, win, tf_ms):    # FeatureError
    for i, b in enumerate(bars):
        if win.start_ms <= b.open_ms and b.open_ms + tf_ms <= win.end_ms:
            if not all(isfinite(v[i]) for v in (feats.center, feats.u1, feats.l1, feats.u2, feats.l2, feats.atr, feats.rsi)):
                raise FeatureError(i)

# orange/signals.py  <<new>>
def d2_signals(bars, f, sp: SignalParams) -> list[int]:
    out = [0] * len(bars)
    for side in (+1, -1):
        state: D2Pattern | None = None
        for k in range(1, len(bars)):
            if not finite(f, bars, k):
                state = None; continue
            if state is None:
                if breakout(side, k): state = D2Pattern(side, k, [])
                continue
            if cancel(side, k):
                state = None; continue
            if len(state.touch_extremes) >= sp.min_touches and confirm(side, k, state.touch_extremes):
                # confirm includes the current first-band predicate: C_k > U1_k (long), C_k < L1_k (short)
                if match(side, k, sp): out[k] = side
                state = None; continue
            if touched(side, k) and (k <= state.breakout_index + sp.retest_window or state.touch_extremes):
                state.touch_extremes.append(bars[k].high if side == 1 else bars[k].low)
            if not state.touch_extremes and k >= state.breakout_index + sp.retest_window:
                state = None
    return out

def random_signals(bars, win, tf_ms, key, prob) -> list[int]:
    rng = random.Random(key); out = [0] * len(bars)
    i0, i_last = active_bounds(bars, win, tf_ms)
    for j in range(i0, i_last + 1):
        u = rng.random(); v = rng.random()                 # exactly two draws per active bar, always
        if j < i_last and u < prob: out[j] = 1 if v < 0.5 else -1
    return out

# orange/simulator.py  <<new>>
def simulate(bars, tf_ms, f, signals, p: SimParams, win, funding, costs, symbol, combo) -> SimResult:
    i0, i_last = active_bounds(bars, win, tf_ms)
    pos = None; pend_exit = None; pend_entry = None; trades = []; rej = ign = 0
    for j in range(i0, i_last + 1):
        b = bars[j]
        if j > i0 and b.open_ms != bars[j - 1].open_ms + tf_ms: raise BarGapError(j)
        if pend_exit is not None:                                                     # (1)
            for leg in pend_exit.legs:
                close_leg(pos, leg, b.open, False, pend_exit.reason, OPEN_FILL, b.open_ms, b.open_ms, ...)
            pend_exit = None
            if pos.flat(): trades.append(finish(pos)); pos = None
        if pend_entry is not None:                                                    # (2)
            s_idx, side = pend_entry; pend_entry = None
            pos = open_position(bars, f, s_idx, side, j, p)
            if pos is None: rej += 1
        if pos is not None:                                                           # (3)
            pos.mae_frac = max(pos.mae_frac, adverse_frac(pos, b))
            protect(pos, b, j, tf_ms, p)
            if pos.flat(): trades.append(finish(pos)); pos = None
        if j == i_last:                                                               # (4)
            if pos is not None:
                for leg in pos.open_legs():
                    close_leg(pos, leg, b.close, False, END_OF_WINDOW, WINDOW_END, b.open_ms + tf_ms, b.open_ms, ...)
                trades.append(finish(pos))
            break
        if pos is not None and (legs := signal_exit_legs(pos, p, f, b, j)):            # (5)
            pend_exit = PendingExit(legs, BAND2 if (p.partial or p.exit_rule == "X2") else CENTER)
        if signals[j] != 0:                                                           # (6)
            if pos is not None: ign += 1
            else: pend_entry = (j, signals[j])
    return SimResult(trades, rej, ign)

def open_position(bars, f, s_idx, side, j, p) -> OpenPosition | None:
    pe = bars[j].open
    d = p.atr_mult * f.atr[s_idx] if p.stop_mode == "ATR" else side * (pe - f.center[s_idx])
    sl = pe - side * d
    tp = pe + side * p.reward_risk * d if (p.exit_rule == "X1" or p.partial) else None
    if not (isfinite(d) and d > 0 and sl > 0 and (tp is None or tp > 0)): return None
    legs = [Leg("FULL", 1.0, tp)] if not p.partial else [Leg("A", 0.5, tp), Leg("B", 0.5, None)]
    return OpenPosition(side, s_idx, bars[s_idx].close, j, bars[j].open_ms, pe, d, sl, legs, runner_from=None, mae_frac=0.0)

def protect(pos, b, j, tf_ms, p):
    s = pos.side; sl = pos.stop_level; tgt = pos.open_target_leg()            # leg with a target that is still open
    stop_hit = b.low <= sl if s == 1 else b.high >= sl
    take_hit = tgt is not None and (b.high >= tgt.target if s == 1 else b.low <= tgt.target)
    if stop_hit:
        at_open = b.open <= sl if s == 1 else b.open >= sl
        ref = min(sl, b.open) if s == 1 else max(sl, b.open)
        gap = b.open < sl if s == 1 else b.open > sl
        legs, reason = pos.open_legs(), STOP
    elif take_hit:
        tp = tgt.target
        at_open = b.open >= tp if s == 1 else b.open <= tp
        ref = max(tp, b.open) if s == 1 else min(tp, b.open)
        gap = b.open > tp if s == 1 else b.open < tp
        legs, reason = [tgt], TARGET
        if p.partial: pos.runner_from = j + 1
    else:
        return
    kind, exit_ms = (OPEN_FILL, b.open_ms) if at_open else (INTRABAR, b.open_ms + tf_ms)
    for leg in legs: close_leg(pos, leg, ref, gap, reason, kind, exit_ms, b.open_ms, ...)

def signal_exit_legs(pos, p, f, b, j) -> list[Leg]:
    rule = "X2" if p.partial else p.exit_rule
    if rule == "X1": return []
    if p.partial and (pos.open_target_leg() is not None or j < pos.runner_from): return []
    s = pos.side
    if rule == "X2": hit = b.high >= f.u2[j] if s == 1 else b.low <= f.l2[j]
    else:            hit = b.close < f.center[j] if s == 1 else b.close > f.center[j]
    return pos.open_legs() if hit else []

def close_leg(pos, leg, px, gap, reason, kind, exit_ms, bar_open_ms, funding, costs, win, tf_ms):
    s = pos.side; pe = pos.entry_ref                                # entry_ms, entry_ref from OpenPosition (set at fill)
    sx = costs.exit_slip * (costs.gap_mult if gap else 1.0)         # costs = the CostParams passed to simulate
    fe = pe * (1 + s * costs.entry_slip); fx = px * (1 - s * sx)
    leg.fee_pu = costs.fee_rate * fe + costs.fee_rate * fx
    leg.slip_pu = costs.entry_slip * pe + sx * px
    leg.funding = included_funding(funding, s, pos.entry_ms, kind, exit_ms, bar_open_ms, tf_ms, win)
    leg.closed = True; leg.reason, leg.kind, leg.exit_ms, leg.exit_bar_open_ms, leg.exit_ref, leg.gap = reason, kind, exit_ms, bar_open_ms, px, gap

def included_funding(events, s, entry_ms, kind, exit_ms, bar_open_ms, tf_ms, win) -> list[tuple[int, float]]:
    out = []
    for ev in events_from(events, entry_ms):                        # bisect on t_set_ms, strictly after entry_ms
        t = ev.t_set_ms; c = s * ev.rate * ev.price
        if t >= win.end_ms: break
        if kind == OPEN_FILL: ok = t <= exit_ms
        elif kind == INTRABAR: ok = t <= bar_open_ms or (t < bar_open_ms + tf_ms and c > 0)
        else: ok = True                                             # WINDOW_END
        if ok: out.append((t, c))
        elif kind != INTRABAR or t >= bar_open_ms + tf_ms: break
    return out

def finish(pos) -> Trade:
    s, pe, d = pos.side, pos.entry_ref, pos.stop_distance
    legs = pos.legs; last = max(legs, key=lambda L: (L.exit_ms, L.role))     # FULL, or B when both close at once
    r_gross = sum(L.weight * s * (L.exit_ref - pe) / d for L in legs)
    fee = sum(L.weight * L.fee_pu for L in legs); slip = sum(L.weight * L.slip_pu for L in legs)
    fund = sum(L.weight * c for L in legs for _, c in L.funding)
    cost_r = (fee + slip + fund) / d
    return Trade(..., signal_close=pos.signal_close, entry_ms=pos.entry_ms, exit_ms=last.exit_ms,
                 exit_bar_open_ms=last.exit_bar_open_ms, exit_reason=last.reason, exit_kind=last.kind, exit_ref=last.exit_ref,
                 gap_filled=any(L.gap for L in legs), fee_per_unit=fee, slippage_per_unit=slip, funding_per_unit=fund,
                 funding_n=sum(len(L.funding) for L in legs), mae_frac=pos.mae_frac, legs=tuple(legs),
                 r_gross=r_gross, cost_r=cost_r, r_net=r_gross - cost_r,
                 holding_hours=(last.exit_ms - pos.entry_ms) / 3_600_000)   # win in metrics = r_net > 0

# orange/ledger.py  <<new>>   (from fractions import Fraction; X = Fraction converts each float input exactly)
def recognized_ms(leg, tf_ms) -> int:
    # an open-gap target is final only after the rest of the bar misses the stop (stop-first rule)
    return leg.exit_bar_open_ms + tf_ms if (leg.reason == TARGET and leg.kind == OPEN_FILL) else leg.exit_ms

def floor_qty(x: Fraction) -> Fraction:                       # x > 0; largest multiple of g = 2^k not above x
    k = x.numerator.bit_length() - x.denominator.bit_length() - QTY_BITS
    g = Fraction(2) ** k                                      # 2^63 < x/g < 2^65
    return math.floor(x / g) * g                              # m·g, 2^63 <= m < 2^65 (64 or 65 bits), > 0, loss < g < 2^-63·x

@dataclass(frozen=True)
class OpenSlot: q: Fraction; fe: Fraction; w_open: Fraction

class LedgerState:
    def __init__(self, E: Fraction = Fraction(1)) -> None:
        self.E = E; self.peak = Fraction(1); self.mdd = Fraction(0); self.max_lev = Fraction(0)
        self.open_: dict[int, OpenSlot] = {}; self.accepted: set[int] = set(); self.truncated = 0; self.skipped = 0

    def open_notional(self) -> Fraction:                      # remaining weight only; exact, so order does not matter
        return sum((o.w_open * o.q * o.fe for o in self.open_.values()), Fraction(0))

    def enter(self, tr, costs) -> bool:                       # the cap check and the recorded slot use the same values
        s, pe, d = tr.side, X(tr.entry_ref), X(tr.stop_distance)
        f, sin = X(costs.fee_rate), X(costs.entry_slip)
        fe = pe * (1 + s * sin); c_in = f * fe + sin * pe
        room = ACCOUNT_LEV_CAP * self.E - self.open_notional()
        if room <= DUST_ROOM_FRAC * ACCOUNT_LEV_CAP * self.E:  # exact; dust room (incl. any grid residual) is skipped
            self.skipped += 1; return False
        q_risk = ACCOUNT_RISK * self.E / d; q_cap = room / (fe + ACCOUNT_LEV_CAP * c_in)
        q = floor_qty(min(q_risk, q_cap))                     # q <= q_cap, so exact lev <= 5 right after entry
        if q_cap < q_risk: self.truncated += 1
        self.open_[id(tr)] = OpenSlot(q, fe, Fraction(1)); self.accepted.add(id(tr))
        self.E -= q * c_in
        return True

def run_ledger(trades, tf_ms, win, costs, mmr, state: LedgerState | None = None) -> LedgerResult:
    ev = []
    for tr in trades:
        sym = SYMBOL_ORDER[tr.symbol]
        ev.append((tr.entry_ms, 2, sym, 0, "ENTRY", tr, None, 0.0))
        for li, leg in enumerate(tr.legs):
            for t, c in leg.funding: ev.append((t, 0, sym, li, "FUNDING", tr, leg, c))
            ev.append((recognized_ms(leg, tf_ms), 1, sym, li, "EXIT", tr, leg, 0.0))
    ev.sort(key=lambda e: e[:4])
    st = state or LedgerState(); insolvent = False                # tests pass a prepared state (LED-10 (c))
    for t, _, _, _, kind, tr, leg, c in ev:
        if kind == "ENTRY":
            if not st.enter(tr, costs): continue                  # skipped: its FUNDING and EXIT events are ignored below
        elif id(tr) not in st.accepted: continue
        elif kind == "FUNDING":
            st.E -= st.open_[id(tr)].q * X(leg.weight) * X(c)     # never forces a reduction
        else:
            o = st.open_[id(tr)]; s, pe, px, w = tr.side, X(tr.entry_ref), X(leg.exit_ref), X(leg.weight)
            sx = X(costs.exit_slip) * (X(costs.gap_mult) if leg.gap else 1)
            st.E += o.q * w * (s * (px - pe) - X(costs.fee_rate) * px * (1 - s * sx) - sx * px)
            if o.w_open - w <= 0: del st.open_[id(tr)]
            else: st.open_[id(tr)] = replace(o, w_open=o.w_open - w)
        st.peak = max(st.peak, st.E); st.mdd = max(st.mdd, (st.peak - st.E) / st.peak)
        if st.E <= DUST_ROOM_FRAC: insolvent = True; break        # fixed 2^-40 of E_0 = 1, not of peak; checked before any division by E
        st.max_lev = max(st.max_lev, st.open_notional() / st.E)
    liq_dist = float(1 / ACCOUNT_LEV_CAP) - mmr                   # float diagnostic, 0.196
    liq = sum(1 for tr in trades if id(tr) in st.accepted and tr.mae_frac >= liq_dist)
    e_end = 0.0 if insolvent else float(st.E)                     # float() appears only from here on
    ...   # annual_return = e_end ** (365 / win.days) - 1 (or -1.0), max_dd_realized = float(st.mdd) (or 1.0),
          # max_leverage = float(st.max_lev), taken = len(st.accepted), truncated_cap = st.truncated, skipped_cap = st.skipped

# orange/metrics.py  <<new>>
def block_indices(rng, D, L) -> list[int]:
    idx: list[int] = []
    for _ in range(ceil(D / L)): u = rng.randrange(0, D - L + 1); idx.extend(range(u, u + L))
    return idx[:D]

def block_pvalue(r: list[float], n_trades: int, key: str, B=10_000, L=10) -> tuple[float, str]:
    if n_trades < MIN_TRADES_TEST: return NaN, "sparse"
    if all(x == r[0] for x in r): return NaN, "zero_variance"
    D = len(r); m = sum(r) / D; z = [x - m for x in r]; rng = random.Random(key); hits = 0
    for _ in range(B):
        if abs(sum(z[i] for i in block_indices(rng, D, L)) / D) >= abs(m): hits += 1
    return (1 + hits) / (B + 1), "tested"

# orange/oos_gate.py  <<new>>   (the only module that imports OOS_CACHE_DIR)
def pin_head() -> str:
    return run_git("rev-parse", "HEAD").strip()                               # the only place HEAD is resolved

def already_opened(repo, head) -> bool:
    return exists(RECORD) or run_git("log", "-1", "--format=%H", head, "--", RECORD).strip() != ""

def open(repo, lock: GateLock) -> GateResult:                               # caller holds lock for the whole oos command
    lock.assert_held(); head = pin_head()
    if already_opened(repo, head): raise OosAlreadyOpenedError(RECORD)
    for p in GATE_PATHS: run_git("ls-files", "--error-unmatch", p)            # non-zero -> OosGuardError
    run_git("diff", "--quiet", head, "--", *GATE_PATHS)                       # non-zero -> OosGuardError
    sel_bytes = read_bytes(SELECTION)                                         # read once, every check and the result use these bytes
    if sel_bytes != git_show(head, SELECTION): raise OosGuardError("selection not committed")
    sel = load_object(sel_bytes, "selection", SelectionRecord.from_json); b = current_binding(repo)
    if b != sel.binding: raise OosGuardError("binding")
    try: fh = builtins.open(RECORD, "x", encoding="utf-8")                    # exclusive create
    except FileExistsError: raise OosAlreadyOpenedError(RECORD)
    with fh: fh.write(dumps(OpenRecord(now_utc(), head, sha256(sel_bytes), b))); fh.flush(); os.fsync(fh.fileno())
    fsync_dir(RECORD.parent)
    reader = CacheReader._create(OOS_CACHE_DIR, manifest_sha256=b.oos_manifest_sha256)   # then every file sha256
    return GateResult(reader, sel, sha256(sel_bytes), head)

def unique_keys(pairs: list[tuple[str, object]]) -> dict:                    # object_pairs_hook, applied to every nested object
    obj: dict = {}
    for k, v in pairs:
        if k in obj: raise ValueError(f"duplicate key {k!r}")
        obj[k] = v
    return obj

def load_object(data: bytes, what: str, parse=None):
    # committed bytes are untrusted input: any size, decoding, nesting or shape failure is this stage's OosGuardError
    try:
        if len(data) > MAX_GATE_JSON_BYTES: raise ValueError("too large")        # checked before decoding
        if data.startswith(b"\xef\xbb\xbf"): raise ValueError("UTF-8 BOM")
        text = data.decode("utf-8")                                           # strict; UnicodeDecodeError is a ValueError
        obj = json.loads(text, object_pairs_hook=unique_keys)                 # JSONDecodeError is a ValueError (ASCII UTF-16 decodes to NULs)
        if not isinstance(obj, dict): raise TypeError(what)
        return parse(obj) if parse else obj                                   # from_json raises KeyError, TypeError or ValueError
    except (ValueError, TypeError, KeyError, RecursionError) as e:            # RecursionError: deep nesting inside json.loads
        raise OosGuardError(what) from e

def reader_for_rerun(repo, lock: GateLock) -> GateResult:                   # verify and explore; never creates the record
    lock.assert_held(); head = pin_head()
    if not exists(RECORD): raise OosNotOpenedError
    rec_bytes, sel_bytes = read_bytes(RECORD), read_bytes(SELECTION)
    if rec_bytes != git_show(head, RECORD): raise OosGuardError("record not committed")
    rec = load_object(rec_bytes, "record", OpenRecord.from_json)
    if run_git_status("merge-base", "--is-ancestor", rec.head_commit, head) != 0: raise OosGuardError("head_commit")
    sel_at_open = git_show(rec.head_commit, SELECTION)                        # None when absent at head_commit
    if not (sel_bytes == git_show(head, SELECTION) and sel_at_open is not None
            and sha256(sel_bytes) == rec.selection_sha256 == sha256(sel_at_open)):
        raise OosGuardError("selection")
    if current_binding(repo) != rec.binding: raise OosGuardError("binding")
    if not exists(VERDICT): raise OosIncompleteError("record without verdict")
    v_bytes = read_bytes(VERDICT)
    if v_bytes != git_show(head, VERDICT): raise OosGuardError("verdict not committed")
    v = load_object(v_bytes, "verdict label")
    if not isinstance(v.get("label"), str) or base_label(v["label"]) not in VERDICT_LABELS: raise OosGuardError("verdict label")
    check_completion(v.get("completion"), rec_bytes, rec, head)               # raises only OosIncompleteError
    sel = load_object(sel_bytes, "selection", SelectionRecord.from_json)
    reader = CacheReader._create(OOS_CACHE_DIR, manifest_sha256=rec.binding.oos_manifest_sha256)
    return GateResult(reader, sel, rec.selection_sha256, head)

COMPLETION_KEYS = {"open_record_sha256", "selection_sha256", "oos_files"}

def is_sha256_hex(x) -> bool:
    return isinstance(x, str) and re.fullmatch(r"[0-9a-f]{64}", x) is not None

def completion_well_formed(comp) -> bool:                                   # structure before any unpacking or comparison
    if not (isinstance(comp, dict) and set(comp) == COMPLETION_KEYS): return False
    if not (is_sha256_hex(comp["open_record_sha256"]) and is_sha256_hex(comp["selection_sha256"])): return False
    rows = comp["oos_files"]
    return isinstance(rows, list) and all(
        isinstance(r, list) and len(r) == 2 and isinstance(r[0], str) and is_sha256_hex(r[1]) for r in rows)

def check_completion(comp, rec_bytes, rec, head) -> None:
    if not completion_well_formed(comp): raise OosIncompleteError("completion structure")
    if comp["open_record_sha256"] != sha256(rec_bytes) or comp["selection_sha256"] != rec.selection_sha256:
        raise OosIncompleteError("completion does not match this opening")
    if [p for p, _ in comp["oos_files"]] != OOS_ARTIFACTS[:-1]: raise OosIncompleteError("output list")
    for p, h in comp["oos_files"]:                                            # p is now one of OOS_ARTIFACTS
        b = read_bytes(p) if exists(p) else None
        if b is None or b != git_show(head, p) or sha256(b) != h: raise OosIncompleteError(p)

# orange/__main__.py oos command (evaluator): g = oos_gate.open(repo, lock); every use of the selection is g.selection
#   written = [(p, sha256(write_artifact(p, ...))) for p in OOS_ARTIFACTS[:-1]]
#   write_artifact(VERDICT, verdict(g.selection, ...) with completion(sha256(read_bytes(RECORD)), g.selection_sha256, written))
```

`verify`는 IS를 언제나(selection은 커밋된 파일의 `git_head_at_write`로), OOS와 탐색은 `reader_for_rerun`이 통과할 때만 `GateResult.selection`으로
메모리에서 다시 계산해 결과 파일과 바이트 단위로 비교한다. 어떤 파일도 쓰지 않고 개봉 기록을 만들지 않는다. `git_show(head, p)`는 head에 p가 없으면
None을 내므로 비교가 거짓이 된다.

## 9. 플랫폼 엔진과의 차이

이 연구는 엔진을 실행하지 않는다. 아래는 엔진(`services/backtest-service/backtest_service/engine/engine.py`)과 matcher(`core_lib.execution.matcher`)가 같은
자료로 냈을 결과와 이 스크립트가 다를 수 있는 모든 곳이다.

| 항목 | 플랫폼 엔진 | 이 스크립트 | 이유 |
|---|---|---|---|
| 체결 봉의 보호 검사 | 하지 않는다(`PositionBook.skip_first_sl_check = True`, `resolve_triggers` 447~452행) | 체결 봉부터 한다 | 진입이 시가에 체결된 뒤 그 봉의 고가·저가는 모두 진입 뒤에 일어난다. 실제 거래소의 손절 주문도 체결 직후부터 살아 있다 |
| 손절 기준점 | 보호 검사의 손절은 `signal.stop_loss` = 판단 봉 종가 C_s − s·d(`manual.py` 77~80행, `engine.py` 1431~1436행). matcher의 `recompute_qty_and_stop`은 주문 안의 손절을 슬리피지 반영 체결가로 옮기지만 보호 검사에는 쓰이지 않는다 | SL = O_e − s·d(진입 기준가 기준) | 배정문의 "진입 때 손절 거리"를 d로 고정한다. 판단 종가와 다음 시가의 차이(O_e − C_s)만큼 손절 위치가 다르다. 그 크기는 측정하지 않았으므로 주장하지 않는다. 거래 기록의 `signal_close`로 보고서가 결과 파일에서 아래 R0 거리 비율의 분포를 보인다 |
| 목표 기준점 | 엔진은 정책이 낸 `signal.take_profit`(manual: C_s + s·reward_risk·d)을 그대로 보호 가격으로 둔다(`engine.py` 1437~1441행) | X1 목표 TP = O_e + s·1.5·d(진입 기준가 기준) | 손절과 같은 이유. 그래서 아래 "보호 체결 경로"의 일치는 두 쪽에 같은 수준을 넣었을 때만 성립한다 |
| 초기 위험 R0 | abs(fill.reference_price − signal.stop_loss) × 수량(`engine.py` 1409~1420행). 시장가 진입의 `fill.reference_price` = O_e이므로 거리는 abs(d + s·(O_e − C_s)). 시가가 판단 봉 손절을 넘어 열리면(롱 C_s = 100, d = 2, O_e = 95) 거리 3 | 거리 d | 위와 같다. `metrics.platform_r0_ratio(trade) = abs(d + s·(O_e − C_s)) / d`를 보고서에 낸다(PLAT-1) |
| 진입 거부 | 판단 시점에 손절·목표 ≤ 0이면 거부(`manual.py` 81~82행). 체결 시점에 강제청산 가격보다 손절이 안쪽이 아니면 진입을 버림(`engine.py` 1315~1336행) | 체결 시점에 d, SL, TP 유효성만 확인(6.3절). 강제청산 비교는 없음 | R 단위 비교에서 레버리지를 두지 않는다. 계좌 탐색은 6.19절의 경계 확인 |
| 체결 시각 표기 | 시장가 진입과 신호 청산은 `T_next + 1ms`(`matcher.py` 56~59행). 보호 청산은 그 봉의 `close_time` | 진입 T_e, 신호 청산 T_{j+1}, 시가 보호 청산 T_j, 봉 안 보호 청산 T_j + Δ | 가격은 같다. 같은 시각의 funding 순서는 6.7절에서 명시한다 |
| 자료 끝과 공백 | 마지막 종가로 `last.close_time + 1ms`에 청산(`END_OF_DATA`, `engine.py` 759~794행). 공백에서는 공백 직전 종가로 청산(`_close_at_data_gap`) | 창 끝에서 C_last, exit_ms = window.end_ms(`END_OF_WINDOW`). 공백은 집계 단계에서 멈춤 | 창마다 따로 시뮬레이션한다 |
| 반대 방향 신호 | 보유 중 반대 방향 진입 신호는 청산(REVERSAL)과 새 진입을 함께 대기시킨다(`engine.py` 1027~1060행). 같은 방향은 건너뜀 | 보유 중 모든 신호를 버린다 | 배정문 "보유 중 신호는 무시" |
| 보호 체결 경로 | 손절·목표는 합성 시장가 reduce-only 주문(`_synthetic_exit_order`)과 `_protection_reference`로 체결한다. 일반 `TAKE_PROFIT_MARKET` 경로(`_trigger_reference` 87~92행)는 gap 표시를 하지 않지만 엔진의 보호 청산은 그 경로를 쓰지 않는다 | 합성 보호 경로와 같은 기준가·gap 규칙 | 같은 손절·목표 수준을 넣고 강제청산이 끼지 않을 때만 같다(수준 자체는 위 두 행처럼 다르다) |
| 강제청산 | 매 봉 강제청산 가격을 검사하고(손절이 강제청산 가격 밖이면 강제청산 우선), funding이 격리 증거금을 소진하면 강제청산(`position_book.py` 130~163행, `engine.py` 1889~1912행). 레버리지는 manual 설정값(기본 1) | 하지 않음 | R 단위 비교다. 계좌 탐색은 6.19절의 정적 경계 확인(진입 시점 임계값 기준 mae_frac ≥ 0.196 개수). 엔진은 funding 뒤 강제청산 가격을 다시 계산하므로(`position_book.py` 155~158행) 이 확인은 진단일 뿐이다 |
| funding 시각 | UTC 00·08·16시 경계만(`is_boundary`) | `funding_rates`의 모든 행(8시간이 아닌 간격 포함) | 배정문의 "실제 funding 정산". SOL 2022-11은 165행 |
| funding rate 조회 | 경계마다 `[경계, 경계 + 1초]`(끝점 포함) 안의 첫 행(`data_feed.py` 307~328행). 없으면 대체값 0.0001 | 모든 행을 정산 분 `t_set_ms`로 둔다. 원시 시각이 그 분에서 1000ms 이상 늦으면 멈춘다. 그래서 정확히 경계 + 1000ms인 행은 엔진은 받고 이 연구는 멈춘다. 대체값 없음(경계 행이 없으면 멈춤) | 측정값만 쓴다. 끝점 행이 있으면 캐시 단계가 멈추고 보고하므로 조용히 갈라지지 않는다 |
| funding 가격 | 1분봉 이력(없으면 실행 주기 이력)의 경계 시가, 없으면 경계까지 닫힌 봉의 종가, 그것도 없으면 경계 전에 시작한 실행 주기 봉의 종가(정산까지 닫혔다는 보장 없음)(`engine.py` 1915~1928행) | 정산 분의 1분봉 시가만. 없으면 멈춤 | 정산 명목금액의 대용값이다(거래소는 mark price를 쓰고, `mark_price` 열은 일부 비어 있다) |
| funding 적용액 | 이론값을 격리 증거금에 적용하고 양수 비용은 남은 증거금까지만 적용, 거래 기록에는 적용액 | 이론값 그대로(상한 없음) | 단위 수량 R에는 증거금이 없다 |
| funding 포함 구간 | 봉 시작 경계를 대기 주문 체결 전에, 봉 안 `(open, close]` 경계를 보호 검사 전에 정산한다. 그래서 봉 안 보호 청산도 그 봉 끝 경계를 내고, 시가에서 갭으로 넘어간 손절도 그 봉 안 경계를 낸다. 마지막 봉의 끝 경계도 정산한다(`engine.py` 625~681행) | 6.7절: 시가 청산은 그 시각까지, 봉 안 청산은 봉 시작까지와 봉 안의 불리한 사건만, 봉 끝 사건은 제외, 창 끝 시각 사건은 제외 | 청산 뒤 funding을 물리지 않고, 순서를 모르는 봉 안 사건은 불리한 쪽으로 정한다. 표본 경계 밖 자료를 읽지 않는다 |
| 수집 시각 | 수집기는 `info.fundingTime`, 없으면 CCXT `timestamp`를 저장한다(`exchange.py` 206행) | 저장된 시각을 그대로 `t_raw_ms`로 보존하고 1초 확인 | 어느 필드에서 왔는지는 자료로 구분할 수 없다 |
| 수량, 증거금, 양자화 | Decimal, 가격·금액 8자리 half-even 양자화, 위험·증거금 절삭 | float, 단위 수량 | R은 수량이 약분된다. 비용 일치 시험(COST-3, COST-4)은 양자화 오차를 허용폭에 넣는다 |
| 지표 | 등록된 series만 | 등록되지 않은 근사안(회귀선 잔차, 이력형 게이지, 리테스트 상태) | 이 연구의 대상 자체가 미등록 정의다 |
| 전략 상태 | 전략은 상태를 갖지 못한다(`series.history_depth`, `run.strategy_inputs`) | D2 상태 기계를 스크립트가 가진다 | 연구 목적. 플랫폼 반영은 #65·#69 소관 |
| 같은 것 | 같은 봉 손절 우선, 다음 봉 시가 체결 가격, 종목당 포지션 하나, 갭 체결가와 gap 슬리피지 배수, 신호 청산과 보호 청산에 청산 슬리피지 비율(reduce-only, `cost_model.py` 94~95행), 진입에 선물 진입 슬리피지 비율, 수수료는 체결가 명목금액 기준 | 같음 | 배정문이 플랫폼 능력을 따르라고 정했다 |

## 10. 해소한 모호점

"승인" 열의 "승인(2026-12-07)"은 배정문이 정하지 않은 것을 이 계획서가 정한 해석이고, 작업 관리자가 그날 적힌 그대로 승인했다. 계좌 장부 5배
상한 행은 관리자가 같은 날 규칙을 바꿔(건너뛰기 대신 수량 축소) 결정한 것이다. "아님"은 배정문이나 코드에서 바로 나오는 것이다.

| 모호점 | 정한 것 | 근거 | 승인 |
|---|---|---|---|
| D2 확인 조건 | 양봉이고 종가가 현재 1차 밴드보다 크며 기록된 모든 닿은 봉의 고가보다도 크다(숏 대칭). 같음은 확인 아님 | 배정문 "양봉이 1차 밴드와 닿은 봉의 고가를 모두 넘겨 닫히면"을 "1차 밴드와, 닿은 봉의 고가 모두를 넘긴다"로 읽음 | 승인(2026-12-07) |
| D2 닿음 | 롱 `L_k ≤ U1_k`, 봉 전체가 밴드 아래여도 닿음 | "저가가 1차 밴드에 닿는 봉". 밴드 아래로 내려간 봉은 밴드를 지나간 것으로 본다 | 승인(2026-12-07) |
| D2의 색 검사 위치 | 확인(신호) 봉에서만. 돌파 봉에서는 보지 않는다 | 배정문 "판단 봉에서 추세선과 게이지가 같은 색" | 승인(2026-12-07) |
| D2의 12봉 기한이 덮는 범위 | 첫 닿음만 b+1..b+12 안이어야 한다. 확인은 기한 없이 취소(중앙선 아래 종가)까지 기다린다 | 배정문 "돌파 봉 뒤 12봉 안에 저가가 … 닿는 봉이 나오고, 그 뒤 양봉이 …". 확인에 기한을 더하면 배정문에 없는 수가 생긴다 | 승인(2026-12-07) |
| "닿은 봉의 고가를 모두" | 돌파 뒤 확인 전까지 닿은 모든 봉(첫 닿음 뒤에는 12봉 밖도 포함)의 고가 최댓값 | 배정문 "모두" | 승인(2026-12-07) |
| 닿음과 확인이 한 봉에 겹칠 때 | 확인을 먼저 본다(앞서 기록된 닿음들의 고가 기준). 확인이 아니면 닿음으로 기록 | 자기 고가를 넘는 종가는 불가능하므로 닿은 봉 자신을 포함하면 그 봉은 신호가 될 수 없다 | 승인(2026-12-07) |
| 취소 검사 범위 | 돌파 다음 봉부터 확인 봉까지(확인 봉 포함) 종가 < 중앙선이면 취소. 첫 닿음 전에도 취소 | 배정문 "그 사이 종가가 중앙선 아래로 닫히면 취소" | 승인(2026-12-07) |
| ARMED 중 새 돌파 | 무시하고 기존 패턴을 유지 | 패턴은 한 번에 하나. 새 돌파 직전 봉은 반드시 닿음이므로(C ≤ U1이면 L ≤ U1) 정보는 T에 남는다 | 승인(2026-12-07) |
| 확인 봉의 색이 맞지 않을 때 | 패턴을 소진하고 신호 없음 | D1에서 색이 맞지 않으면 그 돌파가 소진되는 것과 같게 | 승인(2026-12-07) |
| 보유 중 D2 상태 | 포지션과 무관하게 계속 돈다. 신호만 버린다 | 배정문 "보유 중 신호는 무시", 신호를 위치와 무관한 함수로 둬 인과성 시험이 쉽다 | 아님 |
| 색 NONE | 오류가 아니다. 켜진 색 검사의 NONE만 그 봉의 신호를 막는다(꺼진 검사는 보지 않음). 활성 구간의 NONE 봉 수를 결과 파일에 적는다 | 기울기가 0이 아니거나 G2 임계를 지난 적이 있다는 것은 자료에 달려 있어 미리 보장할 수 없다 | 아님 |
| 보호 검사 시작 봉 | 체결 봉부터 | 9절 첫 행 | 아님 |
| 손절 기준점 | P_e = O_{s+1} | 배정문 "진입 때 손절 거리", 9절 | 아님 |
| X3 "되넘으면" | 종가 수준 비교(롱 C_j < M_j). 진입 판단 봉에서 C_s ≥ M_s이므로 첫 교차와 같다 | 같은 결과를 내는 단순한 식 | 아님 |
| X2 "닿으면" | 롱 H_j ≥ U2_j, 숏 L_j ≤ L2_j | 원문 5절 의사코드, 문서 07의 6.1절 | 아님 |
| 회귀 잔차 표준편차의 분모 | N(ddof = 0) | 가 계열과 같은 "표준편차 한 배와 두 배" | 아님 |
| 일별 R 귀속 | 청산 봉 시작 시각의 UTC 날짜 | 창 끝 청산과 하루 끝 봉의 날짜가 창 밖으로 넘어가지 않게 | 아님 |
| 거래 없는 날 | Sharpe 계열에 0으로 포함 | 거래 빈도가 다른 조합을 같은 달력에서 비교 | 아님 |
| 표본 경계에 걸친 거래 | 창마다 따로 시뮬레이션, 창 끝에서 종가 청산 | 표본 내 계산이 2025년 자료를 읽지 않는다 | 아님 |
| funding 정산 시각과 같은 시각 순서 | 원시 시각 보존, 정산 분 = 분 단위 내림(1초 이상 어긋나면 멈춤), 봉 시작 시각에서는 정산이 체결보다 먼저 | 엔진 `step_open`의 순서와 `data_feed.py`의 1초 허용폭 | 아님 |
| 봉 안 보호 청산과 봉 안 funding의 순서 | 모른다. 불리한 사건(비용 > 0)만 포함하고 유리한 사건은 제외. 봉 끝 사건은 제외 | 고가·저가만으로는 순서를 알 수 없으므로 전략에 불리하게 정한다 | 승인(2026-12-07) |
| 갭으로 넘어간 손절의 시각 | 시가 T_j에 청산(OPEN_FILL). 그 뒤 funding은 물리지 않는다 | 시가에서 이미 체결 가능 | 아님 |
| "0.05 미만"의 수치 표현 | 평균을 소수 12자리 Decimal(`Decimal(repr(round(x, 12)))`)로 바꾼 뒤 `q(best) − q(mean) < Decimal("0.05")`를 정확히 비교한다. 경계 0.05는 조정하지 않는다(6.13절) | 배정문의 엄격 비교를 그대로 계산하고, 0.30 − 0.25 = 0.04999999999999999 같은 float 표현 오차가 "미만"으로 읽히지 않게 | 승인(2026-12-07). 2차 검토 #8로 승인 때의 엡실론(1e-12)을 없애 배정문의 엄격 경계로 되돌렸다 |
| 네 요인 선택 방식 | 같은 (주기, 청산) 적격 조합 안에서 요인마다 독립으로 평균 | 배정문 "나머지 네 요인 각각" | 아님 |
| 독립 선택 조합이 부적격일 때 | 6.13절 대체 규칙(일치 요인 수, 단순성 순) | 배정문에 없음. 결과를 보기 전에 정해 둔다 | 승인(2026-12-07) |
| 적격 조합이 없을 때 | 판정 "효과 없음(선택 불가)", 144개 표본 외 분포는 계산해 보고, selected·optimistic·rank는 null, 탐색은 해당 없음 | 배정문 "효과 없음도 유효한 결과", "144개 조합 전체의 표본 외 분포" | 승인(2026-12-07) |
| 144개 표본 외 p 값 | 날짜 block bootstrap(블록 10일, 평균 0으로 옮긴 계열, B 10000), Bonferroni K = 144, 거래 30건 미만은 검정 안 함 | `statistical-validation` skill 6절 기본값. 일별 손익의 의존을 반영 | 승인(2026-12-07, 검정 불가 기준 30건 포함) |
| 비용 1.5배에 funding | 포함하지 않음 | funding은 가정이 아니라 측정값 | 아님 |
| 탐색의 리테스트 변형 | 선택이 D2일 때만 | D1에는 리테스트가 없다 | 아님 |
| 요소 제거 | 배정문 세 행은 D1으로 고정. 선택이 D2이면 D2 맞춤 세 행을 따로 표시해 더함 | 배정문 "돌파만" | 아님 |
| 분할 청산 | 6.18절 규칙(목표 체결 다음 봉부터 runner의 밴드 판단, 같은 SL, 한 거래 기록, 가중치 0.5) | 배정문 "목표가에서 50% 청산하고 나머지는 2차 밴드" | 승인(2026-12-07) |
| 중앙선 손절의 d ≤ 0 | 진입 거부, 개수 기록 | 판단 봉 중앙선이 진입가보다 불리하지 않으면 손절이 성립하지 않는다 | 아님 |
| 계좌 장부의 5배 상한 | 넘는 진입은 건너뛰지 않고 수량을 줄인다: room = 5·E − 열린 명목금액, q_cap = room / (F_e + 5·c_in), q = `floor_qty`(min(위험 기준 수량, q_cap)). 건너뛰기는 정확한 room이 5·E의 2^−40(`DUST_ROOM_FRAC`) 이하일 때, 그리고 그때뿐이다(room ≤ `DUST_ROOM_FRAC`·5·E. 먼지 여유 규칙: 격자 잔여와 경제적으로 의미 없는 크기의 진입을 막음. room ≤ 0은 그 한 경우다). truncated_cap과 skipped_cap을 따로 센다. 상한은 진입 직후(진입 비용 차감 뒤)에만 지키고 그 뒤 E가 줄어도 줄이지 않는다(max_leverage 보고). 열린 명목금액은 분할 청산 뒤 남은 수량 × 진입 체결가. 실현 자본 기준 낙폭. 수 표현(6.19절): 장부는 모든 값을 `fractions.Fraction`으로 정확히 계산한다. `floor_qty`는 수량을 간격 g = 2^k(k = 분자 비트 길이 − 분모 비트 길이 − 64)의 2진 격자로 내림하고(결과 m·g의 정수 m은 2^63 이상 2^65 미만이라 64비트 또는 65비트, 줄어드는 양은 x의 2^−63 미만), q ≤ q_cap이므로 진입 직후 정확한 레버리지는 5 이하다. 파산은 E가 시작 자본 E_0의 2^−40(고정값, 고점 기준 아님) 이하일 때다. 격자 장부 자체가 명세이고 격자 없는 장부와 결과가 같다고 주장하지 않는다. float는 결과 보고에만 쓴다 | 작업 관리자 결정(2026-12-07)의 원래 문구는 q = min(위험 기준 수량, (5·E − 열린 명목금액)/F_e), 여유 ≤ 0이면 건너뜀이었다. 이 행의 규칙은 그 결정에 아래 개정을 더한 것이고, 건너뛰기 조건과 격자 내림은 왼쪽 열이 명세다. 분모의 5·c_in은 2차 검토 #7(진입 비용을 뺀 뒤에도 5배 이내)을 함께 지키는 항이다. 정확한 유리수 연산은 4차 확인 #7(float 합의 순서 차이, 반올림 평탄 구간)에 대한 관리자 결정이다. 격자 내림은 그 결정을 실행 가능한 시간 안에 두기 위해 이 개정이 더한 것이다(6.19절 실행 시간). 먼지 여유 규칙은 5차 확인 #1(funding 뒤 격자 잔여 진입)에 대한 작업자 지시(2026-12-07)이고, 파산 문턱은 격자 장부가 경제적으로 0인 자본(E ≈ 10^−20)으로 거래를 이어 가는 경우를 막으려고 5차 반영이 더한 것이다. 문턱 근처의 판정을 격자 장부가 정한다는 것은 6차 확인 반영이다. 플랫폼 matcher도 증거금에 맞춰 수량을 줄인다(`recompute_qty_and_stop`) | 관리자 결정(2026-12-07). Fraction 연산은 4차 확인 반영 지시(2026-12-07). 격자 내림, 먼지 여유 규칙(DUST_ROOM_FRAC = 2^−40), 파산 문턱은 관리자 확인 필요 |

정의가 성립하지 않는 후보는 없었다.

## 11. 시험 계획

위치는 모두 `scripts/research/tests/`다. 자료는 `conftest.py`의 고정 seed 합성 1분봉, 격자 random walk 봉, 또는 손으로 만든 봉이다.

| ID | 대상(절, 분기) | 준비 | 기대 결과 |
|---|---|---|---|
| CFG-1 | 4.1절 창 | 상수 읽기 | IS = [2022-01-01T00:00Z, 2025-01-01T00:00Z), OOS = [2025-01-01T00:00Z, 2026-12-04T00:00Z), days 1096·702, IS_END_MS = OOS 시작 |
| CFG-2 | 6.12절 열거 | `enumerate_combos()` | 144개, id 0..143 유일, id 식과 label 일치. "15m-A-20-G1-D1-X1"은 0, "1h-A-20-G1-D1-X1"은 48, "4h-B-50-G2-D2-X3"은 143 |
| CFG-3 | 4.1절 비용 | `CostParams.from_platform()`, `MMR` | 0.0005, 0.0005, 0.0001, 2.0, MMR 0.004 |
| CACHE-1 | 5.1 월 행 수 대조 | 가짜 연결이 한 달 행을 하나 덜 냄 | `CacheCountError`, 최종 파일 없음, tmp 없음 |
| CACHE-2 | 5.1 DB 오류 | 가짜 연결이 `psycopg.OperationalError` | 예외 전파, tmp 삭제, 질의 호출 1회(재시도 없음) |
| CACHE-3 | 5.1 funding 중복 | 같은 분의 두 행 | `FundingDuplicateError`, tmp 삭제 |
| CACHE-4 | 5.1 funding 경계 누락 | 08시 행 하나 뺌 | `FundingGapError`, tmp 삭제 |
| CACHE-5 | 5.2 sha 확인 | 캐시 파일 한 바이트 변경 | `CacheIntegrityError` |
| CACHE-6 | 5.1 끝까지 성공 | 가짜 연결: 2024-12와 2025-01 두 달, 한 종목, 올바른 행. 0단계 표 fixture | 연결이 autocommit False이고, 모든 데이터 질의가 자기 `conn.transaction()` 안에서 실행되며 각 트랜잭션의 첫 문장이 `SHOW transaction_read_only`(SHOW 횟수 = 데이터 트랜잭션 수, 각 SHOW가 그 트랜잭션의 SELECT보다 앞), 데이터 문장은 모두 SELECT. 가짜 연결이 첫 SHOW에 `off`를 내면 `ReadOnlyNotEnforcedError`, 데이터 질의 0회. 두 번째 트랜잭션(2025-01)의 SHOW에만 `off`를 내면 그 트랜잭션의 SELECT 0회, funding 질의 0회, `ReadOnlyNotEnforcedError`, tmp 삭제. 2024-12는 `is/`, 2025-01은 `oos/`, 두 manifest와 docs 사본 생성, manifest 행 수·sha 일치, 이어서 `bars` 단계가 IS 파일만으로 성공 |
| CACHE-7 | 5.1 마지막 달 자르기 | 질의 인자 기록 | 2026-12 질의가 [2026-12-01, 2026-12-04) |
| CACHE-8 | 5.1 funding 월 개수 | 한 달의 funding 행 하나 더 | `FundingCountError`, tmp 삭제 |
| CACHE-9 | 5.1 funding 시각 어긋남 | 원시 시각이 분 + 999ms, 분 + 1000ms | 999는 받아들여 t_set = 분, 1000은 `FundingTimestampError` |
| CACHE-10 | 5.1 격자 밖 시각 | 1분봉 time이 60000의 배수 아님 | `CacheOrderError`, tmp 삭제 |
| CACHE-11 | 5.1 서버의 읽기 전용 강제(개발 DB, 쓰기 없음) | `cache_build`의 연결 함수와 `read_only_tx()`로 개발 DB에 붙음 | 데이터 경로 트랜잭션 안에서 `SHOW transaction_read_only` = `on`, 같은 트랜잭션의 `CREATE TEMP TABLE orange_ro_probe (x int)`가 `psycopg.errors.ReadOnlySqlTransaction`, 끝난 뒤 그 표가 없음. 대조(단언 없음): autocommit True와 `read_only = True`로 연 연결의 `SHOW transaction_read_only` 값은 서버·세션 기본값을 따르므로 `on`이든 `off`든 통과로 보고 값만 시험 출력에 남긴다(쓰기는 시도하지 않음). 함정 자체는 CACHE-6의 `off` 분기가 고정한다 |
| AGG-1 | 7.1 완성 봉 | 15개 1분봉 | O 첫, H 최대, L 최소, C 마지막, V 합(NULL은 0) |
| AGG-2 | 7.1 앞 끝 | start 00:30, 1h | `IncompleteBarError` |
| AGG-3 | 7.1 중간 빠진 분 | 한 분 제거 | `MinuteContiguityError` |
| AGG-4 | 7.1 뒤 끝 진행 중 봉 | end가 버킷 안(1h에서 7분), 앞부분 7분 있음 | 그 봉 버림, 예외 없음 |
| AGG-5 | 7.1 순서 | 중복·역순 | `MinuteContiguityError` |
| AGG-6 | 7.1 통째로 빠진 버킷 | 1h 자료에서 한 시간 60분 제거 | `MinuteContiguityError`(관측된 버킷만 묶으면 놓치는 경우) |
| AGG-7 | 7.1 마지막 버킷의 중간 빈 분 | end는 경계에 맞고 마지막 버킷 가운데 한 분 없음 | `MinuteContiguityError`(진행 중 봉으로 버리지 않음) |
| AGG-8 | 7.1 구간 밖 | 첫 행이 start보다 늦음, 마지막 행이 end−60000보다 이름 | 둘 다 `MinuteContiguityError` |
| AGG-9 | 6.1 체결 봉 인접 | 봉 목록 가운데 한 봉 제거 후 시뮬레이션 | `BarGapError` |
| FEA-1 | 6.2 가 계열 | 작은 봉 | U1 = middle + 1·dev, U2 = middle + 2·dev, `bollinger_bands` 값과 동일 |
| FEA-2 | 6.2 나 계열 손계산 | 종가 [1, 3, 2], N = 3 | b = 0.5, a = 1.5, M = 2.5, 잔차 (−0.5, 1, −0.5), S = sqrt(0.5) |
| FEA-3 | 6.2 직선 | 종가가 등차수열 | S = 0, M = 마지막 종가 |
| FEA-4 | 6.2 끝값 일치 | 합성 300봉, N 20·50 | `residual_std` 내부 a + b(N−1)과 `linreg` 상대오차 ≤ 1e-9 |
| FEA-5 | 7.2 추세선 색, 인덱스 0 | M = [NaN, 1, 2, 2, 1, 1] | [NONE, NONE, GREEN, GREEN, PURPLE, PURPLE] |
| FEA-6 | 7.2 중간 NaN | M = [1, 2, NaN, 3, 1] | [NONE, GREEN, GREEN, GREEN, PURPLE] |
| FEA-7 | 7.3 G1 | RSI = [NaN, 50.0, 49.999, NaN, 60] | [NONE, GREEN, PURPLE, NONE, GREEN] |
| FEA-8 | 7.3 G2 | RSI = [NaN, 55, 30, 50, NaN, 70.0, 40, 29] | [NONE, NONE, GREEN, GREEN, GREEN, PURPLE, PURPLE, GREEN] |
| FEA-9 | 6.3 core_lib 사용 | 합성 봉 | `atr` 첫 유한 인덱스 13, `rsi` 14, 값이 core_lib 호출과 동일 |
| FEA-10 | 6.3 평평한 계열 | 종가가 모두 같음 | RSI warm-up 뒤 100.0(손실 0 분기가 먼저), G1 GREEN |
| FEA-11 | 6.16 활성 구간 | 활성 봉 하나의 RSI를 NaN으로 | `FeatureError` |
| FEA-12 | 6.16 창 밖 NaN | 창 시작 전 봉의 NaN, 창 끝 뒤 봉의 NaN | 예외 없음 |
| FEA-13 | 6.4 NONE 색 | 활성 구간에서 G2가 NONE인 봉에 돌파 | 예외 없음, 신호 0, `none_counts`에 그 봉이 셈 |
| D1-1 | 7.4 D1 롱 | C_{k−1} = U1_{k−1}(같음), C_k > U1_k, 색 GREEN | signal_k = +1 |
| D1-2 | 7.4 D1 | C_{k−1} > U1_{k−1} | 0 |
| D1-3 | 7.4 D1 색 | trend GREEN, gauge PURPLE | 0 |
| D1-4 | 7.4 D1 숏 | 대칭 | −1 |
| D1-5 | 7.4 현재 밴드 같음 | C_k == U1_k | 0 |
| D1-6 | 7.4 유한하지 않은 입력 | U1_{k−1} NaN | 0 |
| D2-1 | 7.4 정상 | b 돌파, b+3 닿음, b+5 양봉 종가 > U1_{b+5}이고 > H_{b+3}, 색 GREEN | signal_{b+5} = +1 |
| D2-2 | 7.4 밴드 조건(반례) | 닿은 봉 고가 104, b+5 양봉 종가 105, H_{b+5} = 105.5, U1_{b+5} = 106(그래서 b+5도 닿음이 되어 T에 105.5가 더해짐), 다음 봉 양봉 종가 107 > U1 106.5, > 105.5 | b+5 신호 없음(ARMED 유지, T = [104, 105.5]), 다음 봉 +1 |
| D2-3 | 7.4 밴드 같음 | 종가 == U1_k(> max(T)) | 신호 없음 |
| D2-4 | 7.4 고가 같음 | 종가 == max(T)(> U1_k) | 신호 없음 |
| D2-5 | 7.4 만료 | b+1..b+12 닿음 없음, b+13 닿음 | 신호 없음, 상태 IDLE |
| D2-6 | 7.4 마지막 허용 | 첫 닿음 b+12 | 뒤의 확인에서 신호 |
| D2-7 | 7.4 닿음 뒤 취소 | 닿음 뒤 C < M인 봉 | 신호 없음 |
| D2-8 | 7.4 첫 닿음 전 취소 | b+1 종가 < M | 신호 없음, IDLE |
| D2-9 | 7.4 취소가 닿음보다 먼저 | 첫 닿음 뒤 L_k ≤ U1_k이고 C_k < M_k인 봉(확인과 취소는 U1 ≥ M이라 한 봉에서 함께 참일 수 없음) | 닿음으로 기록하지 않고 IDLE, 뒤 봉의 확인 조건에서도 신호 없음 |
| D2-10 | 7.4 음봉 | C_k > max(T), C_k > U1_k이나 C_k ≤ O_k | 신호 없음, ARMED 유지 |
| D2-11 | 7.4 모두 넘기 | 닿음 두 봉, 종가가 두 고가 사이 | 신호 없음 |
| D2-12 | 7.4 색 불일치 | 확인 봉 gauge PURPLE, 뒤 봉 다시 확인 조건 | 두 봉 모두 신호 없음 |
| D2-13 | 7.4 새 돌파 무시 | ARMED 중 다시 돌파 | b 유지, 기존 T 유지 |
| D2-14 | 7.4 숏 대칭 | D2-1과 D2-2의 대칭(L1 조건 포함) | −1, 반례는 신호 없음 |
| D2-15 | 7.4 닿음·확인 겹침 | 닿는 양봉이 앞 닿음 고가와 U1을 넘겨 마감 | 그 봉에서 신호 |
| D2-16 | 7.4 돌파 봉 | 돌파 봉 자체가 양봉 | 돌파 봉 신호 없음 |
| D2-17 | 6.18 변형 | `min_touches=2`, 닿음 하나 | 신호 없음 |
| D2-18 | 6.18 변형 성공 | `min_touches=2`, 닿음 둘, 종가가 두 고가 최댓값과 U1을 넘는 양봉 | 신호 |
| D2-19 | 7.4 입력 무효 초기화 | ARMED 중 한 봉의 M NaN, 그 뒤 확인 조건 | 신호 없음(상태가 IDLE로 돌아감) |
| D2-20 | 7.4 같은 봉 재무장 없음 | (a) 신호가 난 확인 봉 k가 동시에 돌파 조건(C_{k−1} ≤ U1_{k−1}) (b) 만료되는 봉 k(T 비어 있음, k = b + 12, L_k > U1_k)가 동시에 돌파 조건 | 두 경우 모두 k에서 ARMED가 되지 않음, 그 뒤 다음 돌파 봉에서 무장 |
| D2-21 | 6.5 밴드 아래 봉 | 봉 전체가 U1 아래(H < U1)이고 C > M | 닿음으로 기록 |
| D2-22 | 6.16 경계 연속 | 패턴이 IS 마지막 봉들에서 무장·닿음, OOS 첫 봉에서 확인 | 이어 계산한 OOS 신호와 전체 자료 한 번 계산의 신호가 같고 OOS 첫 봉에 신호 |
| D2-23 | 6.18 대기 6·24 | retest_window 6, 24 | 첫 닿음 b+6·b+24 허용, b+7·b+25 만료 |
| SIM-1 | 7.5 진입 시각 | 신호 s | entry_ms = T_{s+1}, entry_ref = O_{s+1}, signal_close = C_s |
| SIM-2 | 7.5 보유 중 신호 | 보유 중 신호 2개 | 무시, ignored_while_holding = 2 |
| SIM-3 | 7.6 손절만 | L_j ≤ SL < O_j | STOP, P_x = SL, INTRABAR, exit_ms T_j + Δ |
| SIM-4 | 7.6 목표만 | H_j ≥ TP > O_j | TARGET, P_x = TP, INTRABAR |
| SIM-5 | 7.6 동시 | 한 봉이 둘 다 닿음 | STOP |
| SIM-6 | 7.6 손절 갭 | O_j < SL | P_x = O_j, gap, OPEN_FILL, exit_ms T_j, 청산 슬리피지 0.0002 |
| SIM-7 | 7.6 목표 갭 | O_j > TP | P_x = O_j, gap, OPEN_FILL |
| SIM-8 | 7.5 체결 봉 보호 | 체결 봉 저가가 SL 아래 | 체결 봉에서 STOP, INTRABAR, exit_ms = T_e + Δ |
| SIM-9 | 7.5 X2 | H_j ≥ U2_j | O_{j+1}에 BAND2, OPEN_FILL |
| SIM-10 | 7.5 X3 | C_j < M_j, 다른 봉 C_j == M_j | 앞은 CENTER 청산, 뒤는 보유 |
| SIM-11 | 7.5 X2·X3 숏 | 대칭 | 대칭 결과 |
| SIM-12 | 7.5 신호 청산 대기 중 진입 | 봉 j에서 청산 판단과 진입 신호 | 진입 무시, j+1 신호는 j+2에 진입 |
| SIM-13 | 7.5 보호 청산 뒤 진입 | 봉 j 손절, 봉 j 신호 | O_{j+1}에 진입 |
| SIM-14 | 7.5 창 끝 | 마지막 봉 보유, 마지막 봉 신호 | END_OF_WINDOW at C_last, WINDOW_END, exit_ms = end, 신호 무시 |
| SIM-15 | 6.16 IS 격리, 전체 선택 경로 | 합성 네 종목 60일 1분봉을 IS·OOS 캐시 디렉터리로 나눔, 144개 조합 열거 그대로, `MIN_TRADES_IS`만 1로 주입. OOS 봉과 OOS funding을 극단값으로 바꿔 두 번 실행 | 모든 IS 결과 파일 바이트 동일, `orange-selection.json` 동일, 열기 감시에서 `cache/oos/` 아래 경로가 한 번도 열리지 않음 |
| SIM-16 | 6.3 유효하지 않은 거리 | ATR_s = 0, ATR_s NaN, CENTER 모드에서 P_e ≤ M_s(롱) | 진입 없음, rejected_invalid_stop 각 1 |
| SIM-17 | 7.5 창 앞 신호 | start 전 봉의 신호 | 진입 없음 |
| SIM-18 | 7.5 마지막 시가 대기 청산 | i_last − 1에서 X2 판단 | O_{i_last}에 BAND2, END_OF_WINDOW 거래 없음 |
| SIM-19 | 7.5 평평하게 끝남 | 마지막 봉에 포지션 없음 | END_OF_WINDOW 거래 없음 |
| SIM-20 | 7.6 시가가 정확히 수준 | O_j == SL, 다른 경우 O_j == TP | P_x = 수준, gap False, OPEN_FILL, exit_ms T_j |
| SIM-21 | 7.6 숏 갭 | 숏에서 O_j > SL, O_j < TP | P_x = O_j, gap, OPEN_FILL |
| SIM-22 | 6.3 보호 가격 ≤ 0 | 숏 TP ≤ 0, 롱 SL ≤ 0 | 진입 없음, rejected_invalid_stop |
| SIM-23 | 6.18 중앙선 손절 | CENTER, X1 | SL = M_s, d = P_e − M_s, TP = P_e + 1.5d |
| SIM-24 | 6.18 분할: 목표 뒤 밴드 | j에서 목표, j+1에서 U2 닿음 | 다리 A TARGET at TP, 다리 B BAND2 at O_{j+2}, 한 거래, R = 0.5R_A + 0.5R_B |
| SIM-25 | 6.18 분할: 같은 봉 밴드와 목표 | 목표 체결 봉 j에서 H_j ≥ U2_j, j+1은 밴드 아래 | j의 밴드 닿음은 세지 않음, 다리 B 계속 보유 |
| SIM-26 | 6.18 분할: 목표 전 손절 | 목표 전에 손절 | 두 다리 STOP 같은 가격, R = 일반 손절과 같음 |
| SIM-27 | 6.18 분할: 목표 뒤 손절 | 목표 뒤 다리 B 손절 | 다리 B STOP, legs 열에 두 다리, exit_reason STOP |
| SIM-28 | 6.18 분할: 목표 전 밴드 | 다리 A 보유 중 U2 닿음 | 청산 없음 |
| SIM-29 | 6.18 분할: 창 끝 | runner 보유 중 창 끝 | 다리 B END_OF_WINDOW |
| SIM-30 | 6.6 mae_frac | 손으로 만든 봉 | 롱 max((P_e − L_j)/P_e), 숏 대칭 |
| SIM-31 | 6.18 분할: 두 다리 모두 연 채 창 끝 | 목표 전 창 끝 | 다리 A·B 모두 END_OF_WINDOW, WINDOW_END, C_last, R = 같은 거래의 전량 창 끝 청산과 같음, legs 열에 두 다리 |
| PLAT-1 | 9절 R0 거리 비율 | 롱 C_s = 100, d = 2, (a) O_e = 100.5 (b) 시가가 판단 봉 손절을 넘은 O_e = 95. 숏 C_s = 100, d = 2, O_e = 99.5와 105 | `platform_r0_ratio` (a) 1.25 (b) 1.5(abs 없이 계산하면 −1.5), 숏도 1.25와 1.5 |
| COST-1 | 6.7 롱 손계산 | P_e = 100, P_x = 110, d = 4, gap 없음, funding 없음 | F_e = 100.05, F_x = 109.989, fee = 0.050025 + 0.0549945 = 0.1050195, slip = 0.05 + 0.011 = 0.061, R_gross = 2.5, cost_R = 0.1660195 / 4 = 0.041504875, R_net = 2.458495125(상대오차 ≤ 1e-12) |
| COST-2 | 6.7 숏 손계산 | 대칭 수치 | 부호 포함 손계산과 같음 |
| COST-3 | 6.7 core_lib 공식 일치 | 수량 1, 가격 100.25(8자리 이하), gap 참·거짓, 롱·숏 | `calculate_fee(Decimal(명목), BacktestCostModel().fee(symbol, 명목))`; 진입 슬리피지 비율 `BacktestCostModel().slippage(entry_order, {"gap_filled": False})`와 청산 `BacktestCostModel().slippage(reduce_only_order, {"gap_filled": g})`(내부에서 `SlippageParams(fixed_rate=…)`와 `effective_slippage_rate(params, order=…, context=…)`를 부름), 그리고 같은 비율을 `effective_slippage_rate(SlippageParams(fixed_rate=Decimal("0.0001"), gap_multiplier=Decimal("2")), order=…, context={"gap_filled": True})`로 직접 부른 값; `settle_funding(Position 롱·숏, Decimal(rate), Decimal(price))`. 스크립트 float 값과 절대 차이 ≤ 3e-8(8자리 half-even 반올림이 최대 세 번 겹친 오차 1.5e-8에 여유) |
| COST-4 | 6.6·6.7 matcher 체결 일치 | 수량 1, 이어진 두 봉. 진입: 시장가 주문을 `matcher.match(order, decision_candle, [decision_candle, next_candle], BacktestCostModel(), "next_bar")`. 청산: 롱 `Position`(leverage 1)과 시가가 손절 아래인 봉으로 `resolve_triggers(position, [candle], BacktestCostModel(), stop_price=SL, take_profit_price=TP)` | 진입 Fill: `reference_price` = O_next, `price` ≈ F_e, `fee` ≈ f·F_e, `slippage` ≈ σ_in·P_e, `gap_filled` False, `timestamp` = T_next + 1ms(9절 차이 확인). 청산 Fill: `reference_price` = O_j, `gap_filled` True, `price` ≈ F_x, `slippage` ≈ σ_out·2·P_x, `exit_reason` STOP_LOSS. 금액 허용폭 3e-8 |
| COST-5 | 6.7 명목 비율 | `CostParams` | f + f + σ_in + σ_out = 0.0016, `scaled(1.5)`는 f, σ_in, σ_out만 1.5배 |
| FUND-1 | 7.7 진입 시각 | t_set = entry_ms | 제외 |
| FUND-2 | 7.7 신호 청산 시각 | t_set = exit_ms(다음 봉 시가) | 포함 |
| FUND-3 | 7.7 봉 안 청산, 봉 시작 | INTRABAR, t_set = T_j | 포함 |
| FUND-4 | 7.7 봉 안 청산, 봉 안 불리 | INTRABAR, T_j < t_set < T_j + Δ, c > 0 | 포함 |
| FUND-5 | 7.7 봉 안 청산, 봉 안 유리 | 같은 시각, c < 0 | 제외 |
| FUND-6 | 7.7 봉 안 청산, 봉 끝 | INTRABAR, t_set = T_j + Δ | 제외 |
| FUND-7 | 7.7 갭 손절 | OPEN_FILL at T_j, 사건 T_j와 T_j + 30분 | T_j 포함, T_j + 30분 제외 |
| FUND-8 | 7.7 청산 뒤 사건 | OPEN_FILL, t_set > exit_ms | 제외 |
| FUND-9 | 7.7 창 끝 | t_set = window.end_ms, WINDOW_END | 제외 |
| FUND-10 | 6.7 부호 | rate > 0 | 롱 funding_per_unit > 0, 숏 < 0 |
| FUND-11 | 6.7 가격 | t_set의 1분봉 없음 | `MissingMinuteError` |
| FUND-12 | 6.7 비표준 정산 | 보유 중 03:00(8시간 경계 아님) 사건 | 포함, 가격은 03:00 1분봉 시가 |
| FUND-13 | 6.7 원시 시각 어긋남 | 원시 T_e + 500ms(진입 분), 원시 exit + 500ms(OPEN_FILL 청산 분) | 앞은 제외, 뒤는 포함 |
| MET-1 | 6.9 지표 | 손으로 만든 R 목록 | 승률(0은 패), PF 세 경우(손실 있음, 손실 없음과 이익 있음 +inf, 모두 0 또는 n=0 NaN), cum, annual, max_dd |
| MET-2 | 6.10 일별 | 3일 창, 거래는 하루만 | r = [x, 0, 0], ddof 1, sqrt(365). 모든 날 0이면 Sharpe 0.0 |
| MET-3 | 6.11 결정성 | 같은 key 두 번 | 같은 구간. 모든 R 같으면 lo = hi = 그 값. 인덱스 50·1949 |
| MET-4 | 6.11 ALL | 두 종목 | 같은 날 인덱스 사용(종목 합 계열과 일치) |
| MET-5 | 6.11 소진 | 모든 counts가 0 | 구간 NaN, 시도 10·B에서 멈춤 |
| MET-6 | 6.15 p 값 | 큰 양의 평균(모든 날 1.0 ± 작은 잡음), 0 근처 대칭 계열 | 앞은 p = 1/10001, p_adj = 144/10001(repr `0.0143985601439856`), 유의. 뒤는 p > 0.05 |
| MET-7 | 6.15 분산 0 | 모든 r_d 같음, 거래 ≥ 30 | status zero_variance, p NaN, 유의 아님 |
| MET-8 | 6.15 희소 | 거래 29건 | status sparse, p NaN |
| MET-9 | 6.15 Bonferroni | p 목록 | p_adj = min(1, 144p), 유의 개수 |
| MET-10 | 6.15 결정성 | 같은 key 두 번, `block_indices` 소비 수 | 같은 p, 뽑기 한 번에 randrange 정확히 ceil(D/L)번 |
| MET-11 | 6.9 낙폭 정렬 | 같은 exit_ms의 두 종목 거래 | 정렬 (exit_ms, entry_ms, 종목 순서, side)로 고정된 값 |
| MET-12 | 6.15 끝에 몰린 귀무(근사 고정) | D = 30, L = 10, 평균 0인 z로 0이 아닌 값이 처음 3일과 마지막 3일에만 있음 | B 회 뽑은 m*_b 평균이 열거로 구한 기대값 Σ_d π_d·z_d(π_d = `block_indices` 아래 날 d의 기대 포함 비율)와 4 표준오차 안에서 같고, 그 기대값이 0이 아님(근사를 시험으로 드러냄) |
| SEL-1 | 6.10 적격 | 한 종목 29건 | eligible = False |
| SEL-2 | 6.13 동률 | 평균 1.00과 0.951 | 단순한 쪽 |
| SEL-3 | 6.13 동률 경계 | 0.30과 0.25, 0.30000000000000004와 0.25 | 둘 다 높은 쪽(q 차이가 정확히 0.05) |
| SEL-11 | 6.13 엄격 경계 세 점과 두 반올림 | 높은 쪽 0.3, 단순한 쪽 (a) 0.250000000001 (b) 0.25 (c) 0.249999999999. (d) 높은 쪽 0.29999999999951, 단순한 쪽 0.25000000000049 | (a) 차이 0.049999999999 동률, 단순한 쪽 (b) 0.05 동률 아님, 높은 쪽 (c) 0.050000000001 높은 쪽 (d) 반올림 전 십진 차이 0.04999999999902이나 q 차이 0.05라 동률 아님, 높은 쪽. `steps`의 q 문자열이 "0.3", "0.250000000001" 등 |
| SEL-4 | 6.13 3수준 | tf 평균 15m 1.00, 1h 0.97, 4h 0.94 | 1h |
| SEL-5 | 6.13 순서 | 주기 먼저, 그 안에서 청산 | 기대 경로와 `steps` 일치 |
| SEL-6 | 6.13 대체 | 독립 선택 조합이 부적격 | 일치 수, 단순성 순 첫 조합, fallback_used = True |
| SEL-7 | 6.13 빈 집합 | 적격 없음 | status none_eligible, selected·optimistic null, steps 빈 목록, selection.json 직렬화 |
| SEL-8 | 6.13 낙관적 참고 | 점수 동률 둘 | 선호 순서로 결정 |
| SEL-9 | 6.13 정의 안 된 수준 | E에 15m 조합이 없음 | 15m은 평균 계산에서 빠지고 나머지 수준에서 선택 |
| SEL-10 | 6.13 정상 재구성 | 독립 선택 조합이 적격 | selected = cand, fallback_used = False |
| VER-1 | 7.8 효과 있음 | 평균 > 0, lo > 0, 양수 3종목 | "효과 있음" |
| VER-2 | 7.8 불확실 | 평균 > 0, 양수 2종목 | "양수이나 불확실" |
| VER-3 | 7.8 효과 없음 | 평균 ≤ 0 | "효과 없음" |
| VER-4 | 6.14 표본 수 | 거래 249, 250 | 249는 " [underpowered]", 250은 붙지 않음 |
| VER-5 | 7.8 낮은 구간 | 평균 > 0, 양수 3종목, lo ≤ 0 | "양수이나 불확실" |
| VER-6 | 6.14 OOS 거래 없음 | 선택 조합의 OOS 거래 0 | "효과 없음 [underpowered]", 평균·구간 NaN |
| VER-7 | 6.14 순위 동률 | 선택 조합과 같은 OOS score가 둘 | 같은 순위, 1 + 엄격히 큰 개수 |
| VER-8 | 6.14 선택 없음 | selected None | "효과 없음(선택 불가)", oos_rank null, 144개 분포 파일 생성 |
| GATE-1 | 7.9 개봉 실패 경우 | 임시 git 저장소: selection 미추적, selection 작업본 수정, IS 파일 수정, plan 수정, 코드 수정, OOS manifest 사본 수정, binding 불일치(IS manifest 변경) | 모두 `OosGuardError`, 기록 파일 없음, 열기 감시에서 `cache/oos/` 열기 0회 |
| GATE-2 | 7.9 성공, 두 번째, 지운 기록 | 정상 커밋 상태에서 두 번 호출. 이어서 기록을 커밋한 뒤 작업본에서 지우고(`git rm`도 커밋) 다시 호출 | 첫 호출: 기록이 OOS 캐시를 열기 전에 생김(열기 순서 감시), 기록의 selection_sha256 = 커밋된 selection 바이트의 sha256, 독자 반환. 둘째와 셋째: `OosAlreadyOpenedError`(셋째는 이력 확인), OOS 열기 추가 0회 |
| GATE-3 | 7.9 잠금으로 쓰기와 개봉 직렬화 | (a) 다른 프로세스가 잠금을 쥔 채 `oos` (b) 그 프로세스가 잠금 안에서 IS 결과 파일 하나를 다시 쓰고 놓은 뒤 `oos` (c) `oos`가 잠금을 쥔 동안 `is` (d) 개봉 뒤 `is` | (a) `GateBusyError` (b) `OosGuardError`(HEAD와 다름) (c) `GateBusyError` (d) `SelectionFrozenError`. (a)(b) 모두 OOS 열기 0회, 기록 없음 |
| GATE-4 | 5.4 기록 없는 verify | 기록 없음 | IS 비교만, OOS 열기 0회, 쓰기 0회 |
| GATE-5 | 5.4 커밋된 기록과 판정이 있는 verify, 재현 | 정상 개봉, 기록과 OOS 결과 커밋으로 HEAD가 `git_head_at_write`에서 두 커밋 앞섬 | IS(selection 포함)와 OOS를 바이트 단위로 재현, 쓰기 0회, 모든 파일 sha 그대로 |
| GATE-6 | 7.9 다시 읽기 우회 시도 | verify와 explore 각각: (a) 기록만 있고 판정 없음(중단된 개봉) (b) 기록이 커밋되지 않음 (c) 판정이 커밋되지 않은 자리 표시 파일 (d) 판정 label이 네 값 밖 (e) 개봉 뒤 selection의 `selected`를 고쳐 커밋 (f) 기록의 head_commit이 HEAD의 조상이 아님(다른 가지) (g) 개봉 뒤 코드 수정 커밋 (h) label이 맞는 자리 표시 판정(completion 없음)을 커밋 (i) 다른 개봉의 판정(completion의 open_record_sha256이 이 기록과 다름)을 커밋 (j) completion은 맞으나 OOS 결과 파일 하나가 head에 없음(OOS 쓰기 도중 중단 뒤 판정만 커밋) | (a)(h)(i)(j) `OosIncompleteError`, 나머지는 `OosGuardError`. verify는 IS 비교를 마친 뒤 같은 예외로 exit 3(5.4절과 같은 관찰 결과), explore도 exit 3. 모두 OOS 열기 0회, 쓰기 0회, 기록과 판정 바이트 그대로. `oos`는 (a)~(j)에서 `OosAlreadyOpenedError` |
| GATE-7 | 6.16 IS 동결 | 기록 있음, 또는 기록은 지웠지만 이력에 있음 | `cache`, `bars`, `is`가 `SelectionFrozenError` |
| GATE-8 | 7.9 OOS manifest 불일치 | 기록 생성 뒤 OOS 파일 한 바이트 변경, 다른 경우 OOS manifest 바이트 변경 | 둘 다 `CacheIntegrityError`, 기록 남음 |
| GATE-9 | 6.16 쓰는 순서 | `is`의 파일 쓰기 감시 | IS_ARTIFACTS 1~8 다음에 selection, selection의 is_files_sha256이 디스크의 바이트와 같음, 잠금 안에서만 씀 |
| GATE-10 | 6.16 평가기가 쓰는 selection과 고정 커밋 | 임시 git 저장소, 정상 커밋 상태. `oos`의 관문이 돌아온 직후(평가 전) 시험 훅이 작업본 `orange-selection.json`을 `selected`가 다른 바이트로 바꾼다. 같은 훅을 verify에도 건다. `run_git` 감시 | `orange-verdict.json`의 `selected`와 pooled 값이 관문이 확인한 바이트의 조합으로 계산됨(바꾼 조합이 아님), `oos` 중 selection 파일 열기 정확히 1회, `rev-parse HEAD` 호출 1회이고 나머지 git 호출 인자에 `HEAD`가 없고 고정 sha만 있음, 기록의 head_commit = 그 sha. verify에서는 바꾼 뒤에도 `GateResult.selection`으로 다시 계산한 값이 커밋된 결과와 같음 |
| GATE-11 | 6.16 완료 판정 내용 | 정상 개봉 뒤 `orange-verdict.json` | completion.open_record_sha256 = 기록 바이트의 sha256, selection_sha256 = 기록의 값, oos_files 경로가 판정 앞 OOS_ARTIFACTS와 순서까지 같고 각 sha256이 디스크 바이트와 같음. 그 상태를 커밋하면 GATE-5가 통과 |
| GATE-12 | 6.16 completion 구조 확인 | 정상 개봉 뒤 판정의 completion만 바꿔 커밋(판정 바이트 = head). verify와 explore 각각, 그리고 `check_completion` 직접 호출: (a) oos_files 원소 `[경로]`(길이 1) (b) `[경로, sha256, 덧붙인 값]` (c) 원소가 문자열 (d) 경로가 정수 (e) sha256이 대문자, 63자, 끝에 줄바꿈 (f) oos_files가 객체 (g) completion이 목록 (h) 키 하나 더함, 키 하나 뺌 (i) open_record_sha256이 정수 | 모두 `OosIncompleteError`(ValueError, TypeError, KeyError가 나지 않음), verify는 IS 비교 뒤 exit 3, explore exit 3, OOS 열기 0회, 쓰기 0회 |
| GATE-13 | 6.16 커밋된 바이트의 파싱 실패 | 커밋한 상태에서: (a) 기록이 JSON이 아님 (b) 기록이 JSON 목록 (c) 기록에 head_commit 없음 (d) 판정이 UTF-8이 아님 (e) 판정이 JSON이 아님 (f) 판정 label이 숫자 (g) 판정의 completion 안에 `oos_files` 키가 둘(앞 값 `"bad"`, 뒤 값 정상), 다른 경우 최상위 `label` 키가 둘, 기록의 키가 둘 (h) 정상 판정을 UTF-16으로 인코딩(BOM 있음), 다른 경우 ASCII label의 UTF-16-LE(BOM 없음) (i) 정상 판정 앞에 UTF-8 BOM (j) completion이 10,000단계 중첩 목록(약 20 KB) (k) 판정이 MAX_GATE_JSON_BYTES + 1 바이트, 다른 경우 정확히 MAX_GATE_JSON_BYTES 바이트인 정상 객체를 `load_object`에 직접 | (a)~(j)와 (k)의 첫째: 모두 `OosGuardError`(RecursionError, UnicodeDecodeError, JSONDecodeError가 밖으로 나가지 않음), 다른 예외 없음, verify와 explore exit 3, OOS 열기 0회. (g)에서 앞의 `"bad"` 항목만 지운 바이트는 통과함을 함께 단언(거부 원인이 중복 키임). (k)의 둘째: 객체를 돌려줌 |
| LED-1 | 6.19 크기 | 한 종목 거래 하나 | q = floor_qty(Fraction(1, 100)·E/d)(Fraction으로 같음), q_risk와의 차이 < 2^−63·q_risk, truncated_cap = 0, 진입 비용 진입 시각 반영 |
| LED-2 | 6.19 상한 축소(정확한 유리수) | 기본 비용, 열린 포지션 없음, d = 1e-4(q_risk가 q_cap보다 큼): (a) 롱 P_e = 99, E = 1 (b) 숏 P_e = 10, E = 1(float 식이면 lev 5.000000000000001이던 경우) | truncated_cap = 1, skipped_cap = 0, 진입 직후 `open_notional() / E <= Fraction(5)`(정확한 비교, 허용폭 없음), 진입 뒤 room = 5·E' − open_notional'이 0 이상이고 2^−63·room_진입전 미만이며 `DUST_ROOM_FRAC·5·E'` 이하, q의 분모가 2의 거듭제곱, 보고 max_leverage가 float 5.0. 그 거래의 funding·청산이 OpenSlot의 q로 반영 |
| LED-3 | 6.19 같은 시각 순서 | 한 종목 청산과 다른 종목 진입이 같은 시각, 청산 없이는 여유 ≤ 0 | 청산이 먼저라 진입이 받아들여짐 |
| LED-4 | 6.19 funding 시점 | 보유 중 funding 뒤 다른 종목 진입 | 진입 크기가 funding 반영 뒤 E로 계산됨 |
| LED-5 | 6.19 파산 | E가 정확히 0.0이 되는 청산, 다른 경우 음수, 다른 경우 정확히 `DUST_ROOM_FRAC`(2^−40), 다른 경우 `DUST_ROOM_FRAC·(1 + 2^−20)`. 파산 뒤에 진입이 예정된 거래 하나는 mae_frac 0.3. 별도로 기본 비용, ETH 롱 P_e = 5, d = 1e-4(상한 진입)를 t = 0에, 보유 중 funding c = 1.0005(t = 1)와 5.5077470362263625e-17(t = 2)(합이 정확히 F_e/5인 값), SOL 롱 P_e = 10, d = 1e-4, mae_frac 0.3을 t = 10에 | 앞의 세 경우: insolvent True, e_end 0, annual −1.0, 뒤 사건 처리 안 함, E = 0.0에서 ZeroDivisionError 없음, 파산 뒤 거래는 taken과 liq_bound_breaches에 세지 않음. 넷째: insolvent False, 뒤 거래 처리. funding 흐름: t = 1 funding 뒤 격자 장부의 E가 약 5.48·10^−17로 문턱(2^−40) 아래라 그 사건에서 insolvent True, 장부가 멈춰 t = 2 funding과 t = 10 SOL 진입을 처리하지 않음(t = 2 값은 문턱을 0으로 바꾼 변형을 잡는 데만 쓰임), taken 1, truncated_cap 1, skipped_cap 0, e_end 0.0, max_leverage 5.0(진입 직후 값, t = 1에서는 갱신 전에 멈춤), liq_bound_breaches 0(SOL이 받아들여지지 않음). 파산 문턱이 0이면 격자 장부는 t = 1을 넘겨 t = 2 뒤 E 약 4.6·10^−20으로 이어 가 max_leverage 약 1.07·10^20이 된다 |
| LED-6 | 6.19 실현 낙폭 | 손계산 사건열 | max_dd_realized 손계산 값 |
| LED-7 | 6.19 강제청산 정적 경계 | mae_frac 0.196, 0.195 | 첫째만 셈 |
| LED-8 | 6.19 분할 다리 | 분할 거래 | 다리마다 q·0.5로 실현 |
| LED-9 | 6.19 상한 경계 | 비용 항 없이 5배가 되는 q_risk(d = float(0.01·F_e/5), 열린 포지션 없음, 기본 비용). 다른 경우 d를 그 값의 1.01배로 둠 | 첫째: 축소됨(truncated_cap = 1), 진입 직후 정확한 lev ≤ 5이고 5 − lev < 2^−58(5.025가 아님). 둘째(q_risk가 q_cap보다 조금 작음): 축소 없음(truncated_cap = 0), 정확한 lev < 5 |
| LED-10 | 6.19 여유 없음과 반올림 평탄 구간 | (a) open_notional ≥ 5E인 상태의 새 진입 (b) LED-2 (a)의 상한 진입이 열린 채 같은 시각 다른 종목 롱 P_e = 99, d = 1e-4 진입(float 식에서는 room 8.88e-16이던 경우) (c) `LedgerState(E = Fraction(99, 100))`에 OpenSlot 하나를 넣어 room = Fraction(2e-9)·5·E로 만든 뒤 롱 P_e = 99, d = 1e-4 진입(float 식에서는 64단계 안에 끝나지 않던 경우. 4차 확인 계산으로 nextafter 358,479,607단계) | (a)(b) 건너뜀, skipped_cap = 1, truncated 증가 없음, taken은 첫 진입만, 그 거래의 funding·청산 사건 무시. (b)에서 진입 전 room이 0보다 크고 `DUST_ROOM_FRAC·5·E` 이하(격자 잔여, 먼지 여유 규칙으로 건너뜀) (c) 받아들여짐(2e-9 > 2^−40), truncated_cap = 1, 진입 직후 정확한 lev ≤ 5이고 남은 room ≤ `DUST_ROOM_FRAC·5·E'` |
| LED-11 | 6.19 보유 중 funding 차감 | 5배로 진입한 뒤 큰 funding 비용 | 포지션을 줄이지 않음, max_leverage > 5, 이어진 다른 종목 진입은 여유 ≤ 0(먼지 여유 문턱 이하)이라 건너뜀 |
| LED-12 | 6.19 절반 청산 뒤 진입 | 분할 거래의 다리 A 목표 뒤 다른 종목 진입 | open_notional이 남은 0.5만 셈, 손계산 q(Fraction, floor_qty 포함)와 같음 |
| LED-13 | 6.19 시가 목표의 인식 시각 | BTC 봉 j의 시가가 목표 위, ETH 진입이 T_j. 두 경우: (a) 뒤 저가가 손절에 닿지 않음(목표) (b) 같은 시가, 뒤 저가만 손절에 닿음(손절) | ETH의 q, truncated·skipped 판정이 두 경우 같음. BTC 청산은 두 경우 모두 T_j + Δ에 반영 |
| LED-14 | 6.19 4차 확인의 float 반례 | 기본 비용, E = 1에서 시작: (a) 같은 시각 세 롱 (P_e, d) = BTC (20, 0.1), ETH (99, 2), SOL (1000, 1)(float 합이면 5.000000000000001이던 경우) (b) BTC 롱 P_e = 1, d = 1e-4를 t = 0에 진입, t = 1에 funding c = −4.001995329343533e-10(이익), ETH 롱 P_e = 99, d = 1e-4를 t = 2에 진입(float 식에서는 내림이 64단계 안에 끝나지 않던 경우) | 모든 진입 직후 `open_notional() / E <= Fraction(5)`(Fraction 비교). (a) taken 3, truncated_cap 1(SOL), skipped_cap 0, SOL 진입 전 확인과 기록된 OpenSlot이 같은 값(진입 뒤 room을 다시 계산하면 0 이상이고 `DUST_ROOM_FRAC·5·E'` 이하) (b) taken 2, truncated_cap 2, skipped_cap 0, 두 진입 직후 정확한 lev ≤ 5, 둘째 진입의 room − 5·q·\|c\|(funding 이익)가 첫 진입 뒤 남은 room과 정확히 같고 그 값은 0 이상 2^−63·5 미만 |
| LED-15 | 6.19 `floor_qty`와 분모 크기 | (a) x = 1/3, 3/5, 10^−30, 7·2^80, 2^−1074, 3/8 (b) 고정 seed 무작위 거래 5,000건(네 종목, 겹치는 보유, funding, gap 포함) | (a) k = x.numerator.bit_length() − x.denominator.bit_length() − 64일 때 결과 / 2^k가 정수 m이고 2^63 ≤ m < 2^65, 0 < 결과 ≤ x, x − 결과 < 2^k < 2^−63·x, 결과의 분모가 2의 거듭제곱이고 2^max(0, −k) 이하, 3/5는 k = −65이고 m이 65비트(결과 = 22136092888451461939 / 2^65), 1/3은 m이 64비트, 3/8은 그대로 (b) 모든 사건 뒤 E의 분모가 2의 거듭제곱이고 bit_length ≤ 512, 모든 진입 직후 정확한 lev ≤ 5, 같은 입력으로 두 번 돌린 LedgerResult와 끝 E(Fraction)가 같음 |
| LED-16 | 6.19 유한하지 않은 입력 | stop_distance = nan인 거래, 다른 경우 entry_ref = inf | 각각 `ValueError`, `OverflowError`로 멈춤, LedgerResult 없음 |
| LED-17 | 6.19 funding 뒤 격자 잔여 진입(5차 확인 반례) | 기본 비용, E = 1. BTC 롱 P_e = 99, d = 1e-4를 t = 0에, 보유 중 funding c = −1.0을 t = 1과 t = 10에(이익), BTC 청산 t = 20. ETH 롱 P_e = 5, d = 1e-4를 t = 2에, 보유 중 funding을 t = 3부터 (F_e + 5·c_in)/5를 float 조각으로 나눈 값 `1.00550125`, `−1.2959442546867094e-17`, `−4.323938420064702e-34`로(합이 정확히 그 Fraction), ETH 청산 t = 20. SOL 롱 P_e = 10, d = 1e-4, mae_frac 0.25를 t = 11에, gap 청산 7.5를 t = 13에 | SOL 건너뜀(skipped_cap 1), taken 2, truncated_cap 2, liq_bound_breaches 0, insolvent False. SOL 진입 전 room ≤ `DUST_ROOM_FRAC·5·E`(이 계획서의 의사코드로 계산한 값은 약 −4.2·10^−20). 같은 입력으로 두 번 돌리면 LedgerResult와 끝 E(Fraction)가 같음(결정성) |
| LED-18 | 6.19 먼지 여유 문턱 경계 | `LedgerState(E = Fraction(1))`에 OpenSlot(q = 5·E − 문턱 − δ, F_e = 1, w_open = 1) 하나를 넣어 room = `DUST_ROOM_FRAC·5·E + δ`로 만든 뒤 ETH 롱 P_e = 99, d = 1e-4 진입. (a) δ = 0 (b) δ = `DUST_ROOM_FRAC·5·2^−20` | (a) 건너뜀, skipped_cap 1, accepted에 없음(문턱과 같은 여유는 건너뜀, 비교는 Fraction) (b) 받아들여짐, truncated_cap 1, 진입 직후 정확한 lev ≤ 5, 남은 room ≤ `DUST_ROOM_FRAC·5·E'` |
| LED-19 | 6.19 문턱 근처 먼지 여유 판정은 격자 장부가 정함(6차 확인 반례 1) | 기본 비용, E = 1. BTC 롱 P_e = 5, d = 1e-4(상한 진입)를 t = 0에, 보유 중 funding c = −9.099494491246422e-13(이익)을 t = 1에, BTC 청산 P_x = 5를 t = 20에. ETH 롱 P_e = 10, d = 1e-4, mae_frac 0.25를 t = 2에, gap 청산 7.5를 t = 13에 | ETH 진입 전 room − `DUST_ROOM_FRAC·5·E`가 0보다 커(약 2.32·10^−19) 받아들여짐: taken 2, truncated_cap 2, skipped_cap 0, liq_bound_breaches 1, insolvent False. 두 번 돌려 같은 결과(결정성). 격자 없는 장부에서는 그 차이가 약 −2.97·10^−28이라 ETH를 건너뛰지만 그것은 명세가 아니고, 시험은 격자 없는 장부를 돌리지 않는다 |
| LED-20 | 6.19 문턱 근처 파산 판정은 격자 장부가 정함(6차 확인 반례 2) | 기본 비용, E = 1. BTC 롱 P_e = 5, d = 1e-4(상한 진입)를 t = 0에, 보유 중 funding c = 1.0004999999990853(t = 1), 1.5874565550966216e-16(t = 2), −2.0(t = 10, 이익), BTC 청산 P_x = 5를 t = 20에. ETH 롱 P_e = 10, d = 1e-4, mae_frac 0.25를 t = 11에, gap 청산 7.5를 t = 13에 | t = 2 뒤 E − `DUST_ROOM_FRAC`가 0보다 커(약 4.64·10^−20) 파산이 아니고, t = 10 funding 이익을 처리한 뒤 ETH를 받아들임: taken 2, truncated_cap 2, skipped_cap 0, liq_bound_breaches 1, insolvent False, max_leverage 약 5.47·10^12. 격자 없는 장부에서는 E가 문턱보다 약 2.16·10^−32 아래라 멈추지만 그것은 명세가 아니고, 시험은 격자 없는 장부를 돌리지 않는다 |
| LED-21 | 6.19 파산 문턱은 시작 자본 기준 고정값 | 기본 비용, E = 1. BTC 롱 P_e = 1, d = 1e-4를 t = 0에, 청산 P_x = 10^9를 t = 3에(청산 뒤 E 약 4.97·10^9, 이것이 고점). ETH 롱 P_e = 5, d = 1e-4(상한 진입)를 t = 4에(진입 비용 뒤 E 약 4.94·10^9), 보유 중 funding c = 1.0005(t = 5), 5.5077470362263625e-17(t = 6), −2.0(t = 10, 이익), ETH 청산 P_x = 5를 t = 20에. SOL 롱 P_e = 10, d = 1e-4, mae_frac 0.25를 t = 11에, gap 청산 7.5를 t = 13에 | t = 6 뒤 E 약 1.71·10^−10(t = 3 고점의 약 3.44·10^−20배이지만 E_0의 2^−40보다 큼)이라 파산이 아니고 장부가 이어짐: taken 3, truncated_cap 3, skipped_cap 0, liq_bound_breaches 1, insolvent False, max_leverage 약 1.45·10^20 |
| LED-22 | 6.19 격자 간격은 의사코드의 k가 정함(8차 확인 반례) | 기본 비용, E = 1. BTC 롱 P_e = 19, d = 1e-4(상한 진입)를 t = 0에, 보유 중 funding c = −3.4578077657572887e-12(이익)를 t = 1에, BTC 청산 P_x = 19를 t = 20에. ETH 롱 P_e = 10, d = 1e-4, mae_frac 0.25를 t = 2에, gap 청산 7.5를 t = 13에 | ETH 진입 전 room − `DUST_ROOM_FRAC·5·E`가 0 이하(약 −1.29·10^−19)라 ETH 건너뜀: taken 1, truncated_cap 1, skipped_cap 1, liq_bound_breaches 0, insolvent False. 두 번 돌려 같은 결과(결정성). 수량을 유효 비트 정확히 64개로 내리는 격자로 바꾸면 그 값이 약 +1.29·10^−19가 되어 ETH를 받아들이므로(taken 2, liq 1) 이 시험이 그 변경을 잡는다 |
| ABL-1 | 6.18 요소 제거 | 선택 조합이 D2인 fixture | 배정문 세 행은 D1으로 계산, D2 맞춤 세 행은 따로 표시 |
| ART-1 | 6.20 결정성 | 같은 입력으로 두 번 쓰기 | 바이트 동일, gzip 헤더 mtime 0, 파일 이름 없음 |
| ART-2 | 6.20 값 표기 | NaN, inf, −inf, −0.0, 0.1 | "nan", "inf", "-inf", "0.0", "0.1". JSON은 문자열로, allow_nan=False에서 예외 없음 |
| ART-3 | 6.20 크기 한도 | 95MB를 넘는 직렬화, 다른 경우 1 MiB를 넘는 selection.json과 verdict.json | `ResultTooLargeError`, 파일 없음 |
| ART-4 | 6.20 legs 열 재구성 | 분할 거래 둘(다리 A가 봉 안 목표, 다른 하나는 시가 갭 목표), funding 포함 | legs 열과 부모 행의 side, entry_ref, stop_distance만 읽어 다시 계산한 r_gross, cost_r, r_net, funding_per_unit이 거래 열과 같고 두 목표의 kind와 exit_bar_open_ms가 구분됨 |
| CAUS-1 | 인과성(필수) | 합성 1분봉 30일, 주기 15m·1h·4h, 두 계열, N 20·50, D1·D2. 절단 시점: 버킷 안(1h 버킷 37분째, 4h 버킷 안), 봉 경계 정확히, funding 정산 분 정확히(8시간 경계와 비표준 시각 하나), 합성 IS/OOS 경계 정확히, 고정 seed 무작위 시점 5개. fixture는 손으로 넣은 가격 구간으로 (i) 절단 시점에 열린 거래 (ii) 절단 직전 완성 봉에서 결정된 신호 청산 대기 (iii) 절단 전에 열린 거래에 포함된 funding 사건이 각각 적어도 한 절단에서 생기게 만들고, 시험은 비교 전에 세 상태가 실제로 생겼음을 단언한다 | 절단 자료로 다시 계산한 지표·색·D1·D2 신호가 완성 봉(T_i + Δ ≤ 절단 시점)에서 전체 자료 계산과 완전히 같다. 거래: 전체 자료 거래 중 청산 봉이 절단 전에 완성된 것과, 절단 자료 거래 중 END_OF_WINDOW가 아닌 것이 같다(절단이 만든 창 끝 거래는 비교에서 뺀다) |
| RAND-1 | 무작위 진입 기준선(필수) | 6.17절 합성 정확 귀무: 격자 random walk 봉 200경로 × 600봉, 경로 p의 동전 seed `"orange-64\|rand1\|path\|<p>"`, 신호 key `"orange-64\|rand1\|signal\|<p>"`, 확률 0.05, X1·X2·X3 각각. X2·X3의 밴드는 가 계열 N = 20(`bollinger_bands(candles, 20, 1.0/2.0)`), 색 검사 없음, ATR 14. 거래 수 ≥ 1000 단언 | (a) 거래마다 독립 계산 cost_R과 차이 ≤ 1e-12, (b) \|mean R_gross\| ≤ 4·sd/sqrt(n), (c) \|mean R_net + mean cost_R\| ≤ 4·sd/sqrt(n). 같은 봉 양쪽 닿음 0건, gap 0건 단언 |
| RAND-2 | 기준선 자기 점검 | RAND-1을 비용 0으로 | 거래 목록과 R_gross가 RAND-1과 같고, 거래마다 R_net(비용 0) − R_net(RAND-1) = cost_R(RAND-1) |
| RAND-3 | 6.17 뽑기 순서 고정 | 같은 key로 청산 규칙만 바꿔 두 번 | 무작위 신호 배열 동일, 활성 봉마다 정확히 두 번 소비(보유 여부와 무관) |

인수 시험 파괴와 잡는 시험: 신호 한 봉 앞당김(SIM-1, CAUS-1), 비용 0(COST-1, RAND-1, RAND-2), 같은 봉 목표 우선(SIM-5), 표본 경계 이동(CFG-1, SIM-15),
D2 밴드 조건 제거(D2-2, D2-3), funding을 청산 뒤까지 물림(FUND-6, FUND-7, FUND-8), OOS 관문 우회(GATE-1, GATE-2, GATE-6, SIM-15), 5배 상한 제거(LED-2,
LED-9), 상한의 진입 비용 항 제거(LED-9), 먼지 여유 문턱을 0으로(LED-10 (b), LED-18), 파산 문턱을 0으로(LED-5), 파산 문턱을 고점 기준으로(LED-21),
`floor_qty`의 Fraction 격자 내림 제거(LED-2, LED-19, LED-20, LED-21), `floor_qty`를 유효 비트 정확히 64개 격자로 바꿈(LED-15 (a), LED-22),
시가 목표를 T_j에 인식(LED-13), 파산 확인을
max_lev 뒤로 옮기기(LED-5), 동률 비교에 엡실론 다시 넣기(SEL-11), R0 거리의 abs 제거(PLAT-1), autocommit 연결로 되돌리기(CACHE-6, CACHE-11),
트랜잭션별 SHOW 생략(CACHE-6), 완료 확인 제거나 label만 확인(GATE-6 (h)~(j)), 평가기가 selection을 다시 읽음 또는 `HEAD`를 두 번 해석(GATE-10),
`load_object`의 키 중복 거부·BOM 거부·크기 한도·RecursionError 처리 중 하나 제거(GATE-13 (g)~(k)).

## 12. 오류 경로와 처리

| 오류 | 발생 위치 | 처리 |
|---|---|---|
| `psycopg.Error`(연결, 질의, 서버 오류) | `cache_build` | 멈추고 보고. 재시도하지 않음. 임시 파일 삭제 |
| `ReadOnlyNotEnforcedError` | `cache_build` | 서버의 `transaction_read_only`가 `on`이 아니면 데이터 질의 전에 멈추고 보고 |
| `GateBusyError` | 모든 CLI 명령(`GateLock`) | 다른 명령이 잠금을 쥐고 있으면 아무것도 읽거나 쓰지 않고 멈춤 |
| `CacheCountError`, `CacheOrderError` | `cache_build` | 월 행 수가 `orange-data-check.tsv`와 다르거나 시각이 격자 밖·역순이면 멈춤, 임시 파일 삭제 |
| `FundingDuplicateError`, `FundingGapError`, `FundingCountError`, `FundingTimestampError` | `cache_build`, `bars.funding_events` | 멈춤, 임시 파일 삭제. 대체 rate를 쓰지 않음 |
| `CacheIntegrityError` | `CacheReader` | manifest의 sha256과 다르면 멈춤. OOS에서 나면 개봉 기록은 남기고 관리자에게 보고 |
| `MinuteContiguityError`, `IncompleteBarError` | `bars.aggregate` | 멈춤 |
| `BarGapError` | `simulator` | 멈춤 |
| `MissingMinuteError` | `bars.funding_events` | 멈춤 |
| `FeatureError` | `features.check_active_window` | 멈춤 |
| 유효하지 않은 손절 | `simulator` | 그 신호만 거부, 개수를 결과에 적음 |
| `SelectionFrozenError` | `cache`, `bars`, `is` | 개봉 기록이 있거나 이력에 있으면 캐시와 표본 내 파일을 다시 쓰지 않음 |
| `OosGuardError` | `oos_gate.open`, `reader_for_rerun` | 표본 외를 열지 않음, 기록을 만들지 않음. 커밋된 기록·판정·selection 바이트의 파싱 실패도 여기다(`load_object`: 1 MiB 초과, UTF-8 BOM, UTF-8 해독 실패, 키 중복, 깊은 중첩의 RecursionError, JSON 오류, 객체가 아닌 최상위, 필드 오류). CLI는 exit 3 |
| `OosAlreadyOpenedError` | `oos_gate.open` | 두 번째 개봉 거부(기록 파일 또는 이력). 관리자에게 보고 |
| `OosNotOpenedError` | `reader_for_rerun` | 기록 없음. verify는 IS 비교 뒤 OOS를 건너뛰고 exit 0, explore는 exit 3 |
| `OosIncompleteError` | `reader_for_rerun` | 기록은 있으나 판정이 없거나 completion이 형식에 맞지 않거나 값이 맞지 않음(중단된 개봉). 이어서 계산하지 않는 멈춤: verify(IS 비교 뒤)와 explore 모두 설명 문구와 함께 exit 3, OOS 읽기 0회, 관리자에게 보고 |
| `ValueError`, `OverflowError`(Fraction 변환) | `ledger.run_ledger` | 장부 입력 float가 NaN이나 무한대. 멈추고 보고(시뮬레이터가 유한한 값만 내므로 나면 결함이다) |
| `ResultTooLargeError` | `artifacts` | 쓰기 전에 멈추고 작업자에게 보고 |

## 13. 실행 절차와 QA

```text
0. 전제: 10절의 모든 "승인" 행에 작업 관리자 승인 날짜가 적혀 있다(2026-12-07). 이것이 없으면 1단계를 시작하지 않는다
1. set -a; . ./.env; set +a   (비밀은 환경 변수로만, 파일에 쓰지 않음)
2. cd scripts/research && ../../.venv/bin/python -m orange cache      (DB 읽기 전용 트랜잭션, 한 번. cache/is, cache/oos, 두 manifest 사본)
3. ../../.venv/bin/python -m orange bars                              (IS 캐시만)
4. ../../.venv/bin/python -m orange is       (IS 캐시만. IS_ARTIFACTS 1~8, 마지막에 orange-selection.json)
5. worker: 이 계획서, scripts/research/orange, 두 manifest 사본, IS_ARTIFACTS, orange-selection.json을 한 번에 로컬 커밋
6. ../../.venv/bin/python -m orange oos      (관문 통과 시 한 번. 개봉 기록을 먼저 만든다. OOS_ARTIFACTS, 판정 마지막)
7. worker: orange-oos-open.json과 OOS_ARTIFACTS를 한 번에 로컬 커밋
8. ../../.venv/bin/python -m orange explore ; ../../.venv/bin/python -m orange verify
9. worker: 탐색 결과 파일 로컬 커밋
QA(저장소 루트, 1단계처럼 .env를 읽은 셸, 두 번 따로. CACHE-11이 skip되면 QA 실패로 본다): .venv/bin/python -m pytest services -q ; .venv/bin/python -m pytest scripts/research/tests -q ;
                 .venv/bin/ruff check scripts/research ; .venv/bin/ruff format --check scripts/research
QA(scripts/research): ../../.venv/bin/mypy
```

루트에서 경로 없이 `ruff check`를 돌리면 이 연구와 무관한 기존 6건(`scripts/capture_talib_*.py`, `scripts/seed_evidence.py`)이 나온다. 이 연구는 그 파일을 고치지 않는다.

## 설계 검토 결과와 반영

### 1차 검토

3단계 Codex 설계 검토(`gpt-6.2-sol`)는 Blocking 15건(번호 1~4, 7~17)과 Non-blocking 4묶음(번호 5, 6, 남은 시험 공백, 재현 형식)을 냈다. 각 지적을
코드에서 직접 확인한 뒤 판단했다. 거부한 지적은 없다.

| 번호 | 등급 | 지적 | 판단과 코드 확인 | 바꾼 곳 |
|---|---|---|---|---|
| 1 | Blocking | 슬리피지 API 서명이 틀림, 8자리 반올림 때문에 상대오차 1e-8이 깨질 수 있음, matcher 체결 일치 시험 필요 | 수용. `slippage.py` 44~49행에서 `effective_rate(params: SlippageParams, *, order, context=None)`, `cost_model.py` 89~107행에서 주문마다 `SlippageParams(fixed_rate=…)`를 만드는 것, `money.py`의 8자리 half-even 반올림을 확인했다. 이 계획서의 세 인자 위치 표기는 내 오류였다 | 1절 사실 표, 4절 class(`SlippageParams`, `CoreMatcher`, `BacktestCostModel` 메서드), COST-3(서명과 변환, 절대 허용폭 3e-8), COST-4 새로 추가 |
| 2 | Blocking | 플랫폼 초기 위험 식을 잘못 적음, "대개 한 호가" 주장은 근거 없음 | 수용. `engine.py` 1409~1441행에서 R0가 `fill.reference_price`(다음 시가)와 `signal.stop_loss`(판단 종가 기준)로 계산되고 보호 검사도 `signal.stop_loss`를 쓰는 것, `matcher.py` 237~286행의 체결가 기준 손절 재계산을 확인했다. 한 호가 주장은 측정 없이 쓴 내 오류다 | 1절, 9절 "손절 기준점"과 "초기 위험 R0" 행, `Trade.signal_close` 추가, 주장 삭제 |
| 3 | Blocking | 체결 행이 가격, 시각, 포지션 정책을 섞음 | 수용. `matcher.py` 56~59행(T_next + 1ms), `engine.py` 759~794행(자료 끝 청산), 1027~1060행(반대 신호), `_protection_reference`와 `TAKE_PROFIT_MARKET` 분기를 확인했다 | 9절 "체결 시각 표기", "자료 끝과 공백", "반대 방향 신호", "보호 체결 경로" 행, 1절 |
| 4 | Blocking | funding 일치를 과장함 | 수용. `data_feed.py` 22행·307~328행(1초 창), `engine.py` 1915~1928행(가격 대체 경로), 625~681행(정산 순서), `position_book.py` 130~163행(적용액 상한, 소진 강제청산), `exchange.py` 206행(`timestamp` 대체)을 확인했다 | 9절 funding 다섯 행과 수집 시각 행, 1절 |
| 5 | Non-blocking | 모듈 묶음 표기, 지표 표준 기본값, RSI 0 손실 분기 순서 | 수용. `momentum.py` 43~49행 확인 | 머리말 표기, 4절 `<<existing module group>>`, 1절, 6.2절, 6.3절, FEA-10 |
| 6 | Non-blocking | 0.16%는 명목값, pytest 설정 범위 | 수용 | 6.7절 명목 표기와 다리별 명목금액 설명, 3절 QA 두 번 실행 설명, COST-5 |
| 7 | Blocking | D2 확인에 현재 1차 밴드 조건이 빠짐 | 수용. 배정문 53행을 "1차 밴드와, 닿은 봉의 고가 모두를 넘긴다"로 읽는다(작업자 결정). 밴드 아래로 내려간 봉도 닿음으로 센다 | 6.5절, 7.4절, 8절 `d2_signals`, 10절(승인 필요 표시), D2-1~D2-4, D2-14, D2-21 |
| 8 | Blocking | 표본 외 관문이 눈가림 한 번 개봉을 보장하지 못함 | 수용. 캐시를 창별 디렉터리로 나누고, 분석 단계는 IS 독자만 쓰며, OOS 독자는 `oos_gate`만 만들고, 배타 생성 개봉 기록과 binding(계획서, 코드, 비용 값, IS 입력, IS 결과)을 둔다. verify는 기록 없이는 OOS를 열지 않는다. OOS의 상태 연속은 IS 1분봉을 앞에 이어 처음부터 다시 계산해 정의했다 | 3절, 4절(`CacheReader`, `OosGate`, `Binding`, `OpenRecord`), 5.1~5.4절, 6.16절, 7.9절, 8절, 12절, 13절, GATE-1~GATE-8 |
| 9 | Blocking | 알려진 청산 뒤 funding을 물리거나 정산 전에 귀속함 | 수용. 원시 시각 보존, 1초 확인, 봉 시작 시각에서 정산이 체결보다 먼저, 갭 손절은 시가 청산, 봉 안 청산은 봉 안 불리한 사건만(보수적 규칙, 승인 필요), IS 끝 울타리 유지, 비표준 정산 완전성은 확인 불가로 공개 | 4절 `FundingEvent`, `ExitKind`, 6.6절, 6.7절, 7.6절, 7.7절, 8절 `included_funding`, 9절, FUND-1~FUND-13 |
| 10 | Blocking | warm-up 판정이 뒤 자료에 기대고 상태 규칙이 서로 다름 | 수용. 인덱스 0 상태를 정하고, NaN이면 상태 유지로 6.4절과 7.2절을 맞추고, 색 NONE은 오류가 아니라 신호를 막는 것으로 하고, 수치 검사를 활성 구간으로 한정했다 | 6.4절, 6.16절, 7.2절, 7.3절, 8절, FEA-5~FEA-13 |
| 11 | Blocking | 집계가 빠진 시간을 조용히 건넘 | 수용. 요청 구간 대비 연속성을 먼저 확인하고, 진행 중 봉은 뒤쪽 앞부분만 버리고, 체결 봉 인접을 확인하고, 2026-12 질의를 12-04로 자르고, funding 월 개수를 0단계 표와 대조한다 | 5.1절, 6.1절, 7.1절, 8절 `aggregate`, AGG-1~AGG-9, CACHE-7, CACHE-8 |
| 12 | Blocking | 대체 규칙이 고정 절차를 바꾸고 빈 집합 경로가 불완전함 | 수용. 대체 규칙은 유지하되 승인 필요로 표시하고, `TIE_EPS`는 수치 조정으로 공개하고, 빈 집합은 "효과 없음(선택 불가)"로 하되 144개 분포는 계산하고 null 직렬화를 정했다. 5.2절과 7.8절을 맞췄다 | 6.13절, 6.14절, 7.8절, 10절, SEL-7, SEL-9, SEL-10, VER-8 |
| 13 | Blocking | 144개 p 값에 시계열 귀무가 없음 | 수용. erfc는 정규 꼬리인데 t 검정으로 부른 것은 내 오류다. 평균 0으로 옮긴 계열의 날짜 block bootstrap p 값, Bonferroni K = 144, 분산 0과 희소 분기를 정했다. 판정은 단일 검정으로 둔다. skill 인용을 "hourly를 daily로 모은 계열은 365"로 고쳤다 | 6.10절, 6.15절, 7.11절, 8절 `block_pvalue`, 4절 `PValueRow`, MET-6~MET-10 |
| 14 | Blocking | 계좌 시뮬레이션이 포트폴리오 5배 상한을 지키지 않음 | 수용. 공유 장부, 같은 시각 순서, 진입 체결가 기준 명목금액, 실현 자본 기준 위험 1%, 진입 비용은 진입 때, funding은 정산 때, 청산은 청산 때 반영, 실현 낙폭으로 명시, 파산 분기, 강제청산 경계 확인을 정했다. 보호 가격 양수 확인도 더했다. 상한 초과는 건너뛰기(작업자 결정, 승인 필요) | 6.3절, 6.19절, 7.10절, 8절 `run_ledger`, 4절 `LedgerResult`, LED-1~LED-8, SIM-22 |
| 15 | Blocking | 요소 제거와 분할 청산이 배정과 다르거나 부족함 | 수용. 배정문 세 행은 D1 고정, D2 맞춤 행은 따로 표시. 분할 청산의 runner 자격, 같은 봉 순서, 공유 손절, 한 거래 기록, 중앙선 손절을 의사코드와 `SimParams`에 넣었다 | 6.18절, 7.5절, 7.6절, 8절 `open_position`·`protect`·`signal_exit_legs`·`finish`, 4절 `SignalParams`, `Leg`, SIM-23~SIM-29, ABL-1 |
| 16 | Blocking | 무작위 진입 귀무가 근거 없음 | 수용. 집계한 random walk는 넘침과 양쪽 닿음 때문에 귀무가 정확하지 않다. 집계 없이 한 칸씩 움직이는 격자 봉으로 선택적 정지 정리에 따라 E[R_gross] = 0이 정확히 성립하게 하고, 비용은 거래마다 독립 계산과 대조하고, 표준오차 사용 근거(마팅게일 차분)를 적고, X2를 넣고, 뽑기 순서와 제외 조건을 고정했다. 실제 자료 기준선은 참고 기준선으로 표시했다 | 6.17절, 8절 `random_signals`, RAND-1~RAND-3 |
| 17 | Blocking | 필수 인과성 시험이 경계 경로를 놓침 | 수용. CAUS-1에 4h, 버킷 안 절단, 봉·funding·IS/OOS 경계 절단, 완성 봉 비교, 절단이 만든 창 끝 거래 제외를 넣었다. SIM-15는 OOS 봉과 funding을 함께 바꾸고 전체 선택 경로를 돌린다. 옛 VER-5는 GATE-1~GATE-3으로 바꿔 실패한 관문 뒤 OOS 열기가 없음을 감시한다 | 11절 CAUS-1, SIM-15, GATE-1~GATE-3 |
| 남은 시험 공백 | Non-blocking | 캐시 끝까지 성공, 격자 밖 시각, 실패 뒤 정리, 95MB, 중간 NaN 색, D1 같음, D2 입력 무효·첫 닿음 전 취소·같은 봉 재무장·극값 같음·두 번 닿음 성공·경계 연속, 시뮬레이터 경계, 청산 뒤 funding, 비표준 정산 성공, 정의 안 된 수준, 정상 재구성, 순위 동률, OOS 거래 없음, 낮은 구간과 양수 3종목, 250 경계, bootstrap 소진 | 수용 | CACHE-6~CACHE-10, ART-3, FEA-6~FEA-8, D1-5, D1-6, D2-8, D2-18~D2-22, SIM-18~SIM-21, FUND-8, FUND-12, SEL-9, SEL-10, VER-4~VER-7, MET-5 |
| 재현 형식 | Non-blocking | gzip 메타데이터, 정렬, float·NaN 직렬화, seed 키, manifest 식별자, PF 정의 안 됨, `close()`의 입력 출처, funding 재구성, 같은 시각 낙폭 순서 | 수용 | 6.9절(PF 세 경우, 낙폭 정렬), 6.20절, 8절 `close_leg`·`finish` 주석, `orange-funding-events-<window>.tsv`, ART-1, ART-2, MET-11 |

내가 틀렸던 사실(설계자의 오류): 슬리피지 함수 서명(위치 인자 셋으로 적음), 엔진 R0와 손절 기준점 설명, 판단 종가와 다음 시가 차이가 대개 한
호가라는 근거 없는 주장, funding이 엔진과 "같다"는 표기(조회 창, 가격 대체, 적용액, 정산 순서가 다르다), D2 확인에서 현재 1차 밴드 조건 누락,
p 값을 t 검정이라 부르면서 정규 꼬리를 쓴 것, skill 1절 인용 문구. 위 표의 해당 절을 모두 고쳤다.

### 2차 검토

2차 Codex 검토(`gpt-6.2-sol`)는 Blocking 7건(번호 1, 2, 4~8)과 Non-blocking 6묶음을 냈다. 각 지적을 코드와 설치된 psycopg에서 직접 확인했다.
거부한 지적은 없다. 같은 날 작업 관리자가 계좌 장부 상한 규칙을 바꿨고(건너뛰기 대신 수량 축소), 10절의 나머지 해석을 적힌 그대로 승인했다.

| 번호 | 등급 | 지적 | 판단과 코드 확인 | 바꾼 곳 |
|---|---|---|---|---|
| 1 | Blocking | 플랫폼 R0 거리에 abs가 빠짐, 목표 기준점 차이 누락 | 수용. `engine.py` 1409~1420행이 `abs(fill.reference_price − signal.stop_loss)`이고, 1437~1441행이 정책의 `signal.take_profit`(판단 종가 기준)을 보호 가격으로 둔다. abs를 펼치며 잃은 것은 내 오류다 | 9절 "목표 기준점" 행 추가, "초기 위험 R0" 행(abs, 시가가 손절을 넘은 예), "보호 체결 경로" 행 한정, `metrics.platform_r0_ratio`, PLAT-1 |
| 2 | Blocking | 캐시 연결이 서버에서 읽기 전용이 아님 | 수용. `_connection_base.py` `_start_query`(545~555행)는 autocommit이면 트랜잭션을 시작하지 않고, `read_only`는 `_get_tx_start_command`(557~575행)의 `BEGIN READ ONLY`로만 전해진다. `psycopg.errors.ReadOnlySqlTransaction`(25006)이 있음을 확인했다. autocommit과 `read_only`를 함께 쓴 것과 Python 속성만 본 CACHE-6은 내 오류다 | 1절 psycopg 행, 5.1절(autocommit False, 질의마다 `conn.transaction()`, 시작 때 `SHOW transaction_read_only` 확인, manifest `read_only_probe`), 3절 시험 예외, 12절 `ReadOnlyNotEnforcedError`, 13절 QA, CACHE-6, CACHE-11 |
| 3 | Non-blocking | funding 끝점 차이와 강제청산 임계값의 정적 성격 | 수용. `data_feed.py` 322행 `boundary <= normalized_at <= deadline`(끝점 포함), `position_book.py` 155~158행의 `price_from_margin` 재계산을 확인했다 | 1절 두 행, 4.1절 `FUNDING_MAX_OFFSET_MS`, 6.7절, 6.19절(정적 진단), 9절 funding rate 조회·강제청산 행, LED-7 |
| 4 | Blocking | verify와 explore가 커밋된 선택 관문을 우회함, 기록을 지우면 다시 열 수 있음 | 수용. 옛 `reader_for_verify`는 binding만 비교했고 binding에는 selection 자체가 들어가지 않으므로 `selected`를 고쳐도 통과했다. 연구 전체에 하나인 고정 경로 기록, 이력 확인("이미 개봉함"), 다시 읽기마다 커밋된 기록·판정·selection의 바이트와 sha256, head_commit 조상 관계, 판정 label을 확인하고 하나라도 어긋나면 OOS를 읽지 않게 했다. 기록은 결과와 함께 커밋한다. 절차상의 장치이고 위조를 막지 못함을 공개했다 | 4절(`OosGate`, `GateLock`), 5.3·5.4절, 6.16절, 7.9절, 8절 `already_opened`·`open`·`reader_for_rerun`, 12절, GATE-2, GATE-6, GATE-7 |
| 5 | Blocking | 관문이 확인한 바이트와 연 바이트가 묶이지 않음, 쓰는 순서가 없음 | 수용. 옛 5.2절은 binding을 IS 파일을 쓰기 전에 계산했고 13절은 selection 뒤에 `baseline`을 돌렸다. 모든 명령이 실행 내내 쥐는 GateLock으로 IS 쓰기와 개봉·OOS 계산을 직렬화하고, IS_ARTIFACTS·OOS_ARTIFACTS 목록과 순서를 고정하고(selection과 판정이 마지막), binding을 방금 쓴 바이트로 계산하고, selection은 한 번 읽은 바이트로 모든 확인과 기록을 하며, OOS manifest 사본의 sha256을 binding에 넣어 OOS 캐시 바이트도 선택 전에 묶었다. `baseline` 명령은 `is`에 합쳤다 | 3절, 4절 `Binding.oos_manifest_sha256`, 5.2·5.3절, 6.16절, 7.9절, 8절, 13절, GATE-1, GATE-3, GATE-8, GATE-9 |
| 6 | Blocking | 같은 시가에서 다른 종목 진입 크기가 그 봉의 뒤 저가에 기댐 | 수용. `protect`는 손절을 먼저 보므로 시가 갭 목표는 봉의 뒤 가격이 손절에 닿지 않아야 확정되는데, 장부는 그것을 T_j에 반영했다. 장부가 시가 목표를 봉 끝(`recognized_ms`)에 인식하게 했다. 시뮬레이터의 R과 funding 규칙은 바꾸지 않았다 | 6.19절, 7.10절, 8절 `recognized_ms`·`run_ledger`, LED-13 |
| 7 | Blocking | 받아들인 진입이 5배를 넘음, 상한이 언제 지켜지는지 없음, 절반 청산 뒤 명목금액 | 수용. 기본 비용에서 비용 전 5배 진입이 비용 뒤 5.0251배가 됨을 계산으로 확인했다. 진입 비용 항을 넣은 q_cap으로 진입 직후 5배를 지키고, 상한은 진입 때만 지키며 그 뒤는 줄이지 않고 max_leverage로 보고하고, 열린 명목금액은 남은 가중치로 잰다. 관리자 결정(수량 축소, 여유 ≤ 0일 때만 건너뜀, 두 개수를 따로 셈)을 같은 식에 넣었다 | 4절 `LedgerResult`(`truncated_cap`, `max_leverage`), 6.19절, 7.10절, 8절 `run_ledger`, 10절 상한 행, LED-2, LED-3, LED-9~LED-12 |
| 8 | Blocking | `TIE_EPS`가 배정문의 엄격 경계를 바꿈 | 수용. 엡실론을 없애고 평균을 소수 12자리 Decimal로 바꿔 `< Decimal("0.05")`를 정확히 비교한다. 0.30과 0.25는 정확히 0.05라 동률이 아님을 확인했다. 표현의 해상도(1e-12)는 공개했다 | 4.1절 `TIE_DECIMALS`, 6.13절, 7.8절, 10절 행, SEL-3, SEL-11 |
| 남은 시험 공백(D2) | Non-blocking | D2-9·D2-20 불가능한 fixture, D2-2 고가 고정, NONE 규칙 범위 | 수용. 롱에서 U1 ≥ M이므로 확인·돌파(C > U1)와 취소(C < M)는 한 봉에서 함께 참일 수 없다. D2-2의 b+5는 종가 < U1이라 닿음이 되어 그 고가가 T에 들어간다 | D2-2, D2-9, D2-20, 6.4절, 10절 NONE 행 |
| 시계열 귀무 | Non-blocking | 이동 블록 중심화가 근사, Bonferroni 보장 문구가 강함, MET-6 값 | 수용 | 6.15절(근사 공개), MET-6(144/10001), MET-12 |
| 분할 청산 기록 | Non-blocking | legs 열로 다리별 funding·비용을 재구성할 수 없음, 두 다리 모두 연 창 끝 | 수용 | 6.18절, 6.20절 legs 열, SIM-31, ART-4 |
| 경계 시험 | Non-blocking | CAUS-1이 열린 거래·대기 청산·포함 funding을 강제하지 않음, RAND-1 seed와 밴드 | 수용 | CAUS-1, RAND-1 |
| 승인과 재현 정보 | Non-blocking | 상한 행의 승인 상태 모순, 승인이 첫 계산의 전제여야 함, `git_head_at_write` 재사용 | 수용. 관리자 승인(2026-12-07)을 10절에 적고 "승인 필요" 표기를 지웠다 | 머리말, 10절, 13절 0단계, 6.20절, 5.4절, GATE-5 |
| 1차 #2, #8, #12, #14 | 확인 | 2차가 남은 결함으로 든 1차 지적 | 위 #1(=1차 #2), #4·#5(=1차 #8), #8(=1차 #12), #6·#7(=1차 #14)로 닫음 | 위와 같음 |

내가 틀렸던 사실(2차): 플랫폼 R0 거리를 펼치며 abs를 잃은 것, 목표 기준점 차이를 빠뜨린 것, autocommit 연결에 `read_only`를 두고 읽기 전용이라고
적은 것, 관문 다시 읽기가 selection 자체를 확인한다고 여긴 것, 진입 비용 뒤의 레버리지를 계산하지 않은 것, 불가능한 D2 fixture 둘. 위 표의 해당 절을
모두 고쳤다.

### 3차 확인

3차 Codex 확인(`gpt-6.2-sol`)은 2차 지적 #1, #2, #6, #8을 해결로, #4, #5, #7을 Blocking으로 남겼고 Non-blocking 5묶음을 냈다. 각 지적을 계획서 본문과
`.venv/bin/python` 계산으로 직접 확인했다. 거부한 지적은 없다.

| 번호 | 등급 | 지적 | 판단과 확인 | 바꾼 곳 |
|---|---|---|---|---|
| 4 | Blocking | 다시 읽기 관문이 커밋된 판정의 label만 보므로, 중단된 개봉 뒤 자리 표시 판정이나 다른 개봉의 판정이 통과함 | 수용. 옛 `reader_for_rerun`은 판정 바이트가 HEAD와 같고 label이 네 값 중 하나인지만 봤다. 판정에 completion(기록 sha256, selection sha256, 판정 앞 OOS 결과 파일의 경로와 sha256)을 넣고 관문이 모두 확인한다. 기록은 있고 완료가 확인되지 않으면 중단된 개봉으로 보고 OosIncompleteError로 멈춘다. 이어서 계산하는 경로는 두지 않는다 | 4절 `Verdict` completion 필드, 5.3·5.4절, 6.16절(완료 판정, 확인 순서), 6.20절 verdict.json, 7.9절, 8절 `reader_for_rerun`·`check_completion`·oos 명령, 12절 `OosIncompleteError`, 2절 닫는 조건, GATE-6 (h)~(j), GATE-11 |
| 5 | Blocking | 관문이 확인한 SelectionRecord를 평가기에 넘기지 않고, HEAD를 확인 중과 기록 쓰기에서 따로 해석함 | 수용. 옛 `open`은 `CacheReader`만 돌려주고 기록에 `git_head()`를 따로 불렀다. 두 관문 함수가 시작 때 head를 한 번 고정해 모든 git 확인과 기록에 쓰고, 확인한 바이트에서 파싱한 SelectionRecord를 `GateResult`로 돌려주며, 평가기는 그것만 쓴다 | 4절 `GateResult`, `OosGate` 반환형, 5.3·5.4절, 6.16절 고정 커밋, 6.20절 OpenRecord, 7.9절, 8절 `pin_head`·`open`·`reader_for_rerun`, GATE-10 |
| 7 | Blocking | 상한 식이 float 경계에서 5배를 넘고, 여유가 반올림 잔여일 때 진입을 받아들임 | 수용. 기본 비용에서 숏 P_e = 10, E = 1이 레버리지 5.000000000000001, 롱 P_e = 99 상한 진입 뒤 room이 8.88e-16이고 두 번째 진입 크기가 약 8.9e-18임을 계산으로 확인했다. 여유가 `REL_ROOM_EPS`(1e-9) · 5 · E 이하이면 건너뛰고, 진입 직후 레버리지가 장부와 같은 float 식에서 5.0 이하가 될 때까지 q를 `nextafter`로 내린다. 무작위 20만 경우에서 내림은 최대 3단계였고 상한 초과는 0건이었다(한도 64단계, 넘으면 LedgerPrecisionError). truncated_cap은 최종 q < q_risk로 센다 | 4.1절 상수, 6.19절, 7.10절, 8절 `run_ledger`, 10절 상한 행, 12절, LED-2, LED-10 |
| 동률 정밀도 | Non-blocking | 두 평균을 따로 반올림하면 차이가 1e-12 가까이 옮겨짐 | 수용. 0.29999999999951과 0.25000000000049의 십진 차이 0.04999999999902가 반올림 뒤 0.05가 됨을 확인했다. 5e-13 설명은 평균 하나에만 맞는 내 오류다 | 6.13절, SEL-11 (d) |
| 읽기 전용 QA | Non-blocking | CACHE-11 대조가 `off`를 요구하면 이미 읽기 전용인 서버에서 실패함, SHOW 횟수가 sequence와 CACHE-6에서 다름 | 수용. 대조는 값만 남기고 단언하지 않는다. SHOW는 데이터 트랜잭션마다 첫 문장으로 정했다 | 5.1절, CACHE-6, CACHE-11 |
| 관문 표기와 시험 | Non-blocking | class의 `LOCK_EX or LOCK_NB`, verify의 판정 없는 기록 처리와 GATE-6 (a)의 기대가 다름 | 수용. `LOCK_EX \| LOCK_NB`로 고쳤고, 중단된 개봉은 verify와 explore 모두 OosIncompleteError, exit 3으로 맞췄다. 쓰이지 않는 `status`를 지웠다 | 4절 `GateLock`, `OosGate`, 5.4절, 7.9절, GATE-6 |
| 장부 진단 | Non-blocking | 식과 순서도가 파산 확인 전에 E로 나눔, 파산 뒤 거래가 강제청산 진단에 셈, 실현 낙폭이 언제나 작다는 주장 | 수용. 파산 확인을 max_lev 앞에 두고, 진단은 받아들인 거래(accepted)만 세고, 낙폭 주장을 "고점이 달라 대소를 정할 수 없음"으로 바꿨다(다른 종목의 평가이익이 실현손실을 덮는 순간에는 실현 낙폭이 더 크다) | 6.19절, 7.10절, 8절 `run_ledger`, LED-5 |
| 분할 청산 재구성 | Non-blocking | ART-4가 legs 열만으로 R을 다시 계산한다고 함 | 수용. 진입가, 방향, 손절 거리는 부모 행에 있다 | 6.20절 legs 열, ART-4 |

내가 틀렸던 사실(3차): 다시 읽기 관문이 label 확인만으로 완료를 보장한다고 여긴 것, 관문이 확인한 selection을 평가기에 넘기지 않고 HEAD를 두 번
해석한 것, 상한 식을 실수 연산으로만 확인하고 float 경계를 계산하지 않은 것, 동률 해상도를 평균 하나 기준(5e-13)으로 적은 것, 실현 낙폭이 시가
평가 낙폭보다 언제나 작다고 쓴 것, 장부 식에서 파산 확인 전에 E로 나눈 것. 위 표의 해당 절을 모두 고쳤다.

### 4차 확인

4차 Codex 확인(`gpt-6.2-sol`)은 3차 지적 #5를 해결로, #4와 #7을 Blocking으로 남겼다(Blocking 3건: #4 하나, #7 둘). 표 서식 지적 하나가 함께 왔다.
각 지적을 이 계획서의 의사코드를 `.venv/bin/python`에서 그대로 실행해 확인했다. 거부한 지적은 없다. #7의 처리 방향(float 반올림 장치를 없애고
정확한 유리수 연산으로 바꿈)은 작업 관리자의 결정(2026-12-07)이다.

| 번호 | 등급 | 지적 | 판단과 확인 | 바꾼 곳 |
|---|---|---|---|---|
| 4 | Blocking | 커밋된 판정의 completion에 형식이 깨진 `[경로, sha256]` 원소가 있으면 `check_completion`이 OosIncompleteError가 아니라 ValueError를 내어 CLI 보고 경로를 벗어남 | 수용. 옛 의사코드의 `for p, _ in ...` 풀기가 길이 1 원소에서 ValueError를 냄을 실행으로 확인했다. 값 비교 전에 구조를 확인한다: completion이 객체이고 키가 정확히 셋, 두 sha256이 소문자 16진수 64자, oos_files가 `[문자열, 소문자 16진수 64자]` 쌍의 목록. 아니면 OosIncompleteError. 길이 1·3 원소, 문자열 원소, 정수 경로, 대문자·63자·줄바꿈 sha256, 객체 oos_files, 목록 completion, 키 더함·뺌, 정수 sha256이 모두 OosIncompleteError임을 실행으로 확인했다. 같은 종류의 결함을 함께 닫았다: 커밋된 기록·판정·selection 바이트의 JSON 해독 실패, 객체가 아닌 최상위, 필드 누락, 문자열이 아닌 label은 `load_object`가 그 단계의 OosGuardError로 바꾸고, head_commit 시점에 selection이 없으면 `sha256(None)` 대신 OosGuardError다(이 둘은 내가 이번에 찾은 것이다) | 6.16절(완료 확인 순서, 파싱 실패), 6.20절 verdict.json, 5.4절, 7.9절(`VC`, `CS`, `CP`, `RC`), 8절 `load_object`·`reader_for_rerun`·`completion_well_formed`·`check_completion`·`open`, 12절, GATE-12, GATE-13 |
| 7 | Blocking | 진입 전 상한 확인은 `(n0 + q·F_e)/(E − q·c_in)`이고 기록 뒤 레버리지는 `sum()`이라 float 값이 달라짐: 세 롱 (20, 0.1), (99, 2), (1000, 1)에서 확인은 5.0, 기록은 5.000000000000001 | 수용. 같은 결과를 실행으로 재현했다. 장부의 모든 값을 `fractions.Fraction`으로 바꿨다(입력 float는 Fraction(x)로 오차 없이 옮김, 상수는 1/100과 5). 정확한 합은 더하는 순서와 무관하고, 상한 확인과 기록된 포지션이 같은 OpenSlot 값을 쓰므로 두 값이 갈라질 수 없다. float는 LedgerResult에서만 쓴다 | 4절 `LedgerState`·`OpenSlot`·`LedgerResult`, 4.1절 상수, 6.19절, 7.10절, 8절 `ledger.py`, 10절 상한 행, LED-1, LED-2, LED-9, LED-12, LED-14 (a) |
| 7 | Blocking | `nextafter` 내림이 반올림 평탄 구간에서 수억 단계를 요구해(E = 0.99, room = 2e-9·5·E, 롱 P_e = 99에서 358,479,607단계) 64단계 한도가 올바른 입력에서 LedgerPrecisionError를 냄. 초기 상태에서 funding 이익으로도 재현됨 | 수용. 같은 상태에서 100만 단계 뒤에도 float 레버리지가 5.000000000000001임을 확인했다. `nextafter`, `REL_ROOM_EPS`, `CAP_ROUND_MAX_STEPS`, `LedgerPrecisionError`를 모두 지웠다. 건너뛰기는 정확한 room ≤ 0일 때뿐이다. 새 장부에서 E = 0.99 평탄 구간 진입과 funding 이익 뒤 진입이 받아들여지고 진입 직후 레버리지가 정확히 `Fraction(5)`임을 의사코드 실행으로 확인했다 | 4.1절, 6.19절, 7.10절, 8절, 12절(`LedgerPrecisionError` 행을 Fraction 변환 오류 행으로 바꿈), LED-10 (c), LED-14 (b), LED-16 |
| 7 추가 | 설계 보완(관리자 확인 필요) | 순수 Fraction 장부의 실행 시간 | 위험 기준 수량 E/(100·d)가 거래마다 E의 분모에 d의 분자를 곱해, 단순화한 장부 측정에서 분모가 거래당 약 165비트 자랐고 거래 1,600건에 88초, 시간은 거래 수의 세제곱에 가깝게 늘었다. 그래서 수량을 유효 64비트 2진 격자로 내림한다(`floor_qty`, Fraction 정수 연산이고 반복이나 허용폭이 없음). 그러면 모든 값이 2진 유리수라 분모가 300비트 안팎에 머물고 거래 20,000건이 2.7초였다. 격자 내림은 상한이 크기를 정한 진입 뒤 2^−63 수준의 여유를 남기고, 그대로 두면 그 여유에 10^−19 수준의 진입이 받아들여진다. 그 여유를 포지션의 reserve로 open_notional에 묶어 진입 직후 레버리지가 정확히 5이고 같은 시각의 다음 진입은 room = 0으로 건너뛴다. 관리자 결정의 "수량도 정확한 Fraction"에서 수량만 격자 위의 정확한 Fraction으로 바꾼 것이므로 관리자 확인을 요청한다 | 4.1절 `QTY_BITS`, 6.19절(격자 내림, reserve, 실행 시간), 7.10절, 8절 `floor_qty`·`OpenSlot`, 10절 상한 행, LED-10 (b), LED-15 |
| RAND-1 서식 | Non-blocking | seed 문자열 안의 이스케이프하지 않은 `\|`가 4열 표의 행을 10칸으로 나눠 기대 결과를 가림 | 수용. 두 seed 문자열의 `\|`를 이스케이프했고, 문서 안의 모든 표 행이 머리글과 같은 칸 수임을 스크립트로 확인했다 | RAND-1 |
| 5 | 해결 | 관문이 확인한 selection과 고정 head | 4차가 해결로 확인했다 | 없음 |

내가 틀렸던 사실(4차): 3차 반영에서 상한 확인 식과 기록 뒤 레버리지 식을 "같은 float 값"이라고 적었지만 더하는 순서가 달라 값이 갈라졌다. 무작위 20만 경우에서
내림이 최대 3단계였다는 확인을 근거로 64단계 한도가 충분하다고 여겼지만, 여유가 상대 1e-9 근처인 평탄 구간을 표본에 넣지 않았다. completion 값을 비교하면서
구조를 먼저 확인하지 않았다. 위 표의 해당 절을 모두 고쳤다.

### 5차 확인

5차 Codex 확인(`gpt-6.2-sol`, reasoning high)은 4차 Blocking 셋(#4 completion 구조, #7 정확한 유리수 상한, #7 반올림 평탄 구간)을 해결로 확인하고
새 Blocking 3건을 냈다. 각 지적을 이 계획서의 의사코드를 `.venv/bin/python`에서 그대로 실행해 확인했다. 거부한 지적은 없다. #1의 처리 방향(먼지 여유
규칙, `DUST_ROOM_FRAC` = 2^−40)과 #2·#3의 처리 방향(엄격한 UTF-8, 키 중복 거부, 1 MiB 상한, RecursionError 변환)은 작업자 지시(2026-12-07)다.

| 번호 | 등급 | 지적 | 판단과 확인 | 바꾼 곳 |
|---|---|---|---|---|
| 1 | Blocking | 격자 내림과 reserve가 funding 뒤에 반올림 잔여 진입을 만든다: BTC funding 이익으로 ETH를 상한까지 넣고 정확히 상쇄되는 funding을 흘리면, 격자 없는 장부는 room 0으로 SOL을 건너뛰지만 격자 장부는 room 7.575e-21로 SOL을 받아들여 liq_bound_breaches가 0에서 1로 바뀜 | 수용. 같은 결과를 재현했다. reserve는 진입 때의 잔여만 묶고, 뒤의 funding·청산은 격자 위의 q로 흐르므로 잔여가 다시 생긴다. 건너뛰기를 "정확한 room ≤ DUST_ROOM_FRAC · 5 · E"(먼지 여유 규칙, 관리자 확인 필요)로 바꿨다. 상한이 크기를 정한 진입 뒤 잔여는 2^−63·5·E 미만이고 E' > E/6이므로 언제나 문턱 아래라 reserve가 할 일이 없어져 reserve를 지웠다(정확한 lev ≤ 5는 q ≤ q_cap에서 그대로 성립). 격자 내림은 실행 시간 때문에 남겼다(의사코드 실행으로 거래 20,000건 두 묶음이 1.9초와 1.8초, E 분모 최대 302비트). 바꾼 의사코드에서 Codex 반례는 SOL 건너뜀, liq 0이고 격자 없는 장부와 같다. 무작위 소규모 시나리오 20,000개(상한 진입, 같은 시각 진입, ±1 funding, gap 포함)에서 격자 장부와 격자 없는 장부의 taken, skipped, truncated, liq, insolvent를 비교하던 중 차이 2건을 찾았다: 격자 없는 장부에서 E가 정확히 0이 되는 흐름을 격자 장부는 E ≈ 10^−20으로 남겨 레버리지 약 10^20으로 거래를 이어 갔다. 같은 종류의 경계라 파산 문턱을 E ≤ DUST_ROOM_FRAC · E_0로 바꿨고(관리자 확인 필요, 이것은 내가 이번에 찾은 것이다), 그 뒤 차이는 0건이다 | 4절 `OpenSlot`(reserve 삭제), 4.1절 `DUST_ROOM_FRAC`, 6.19절(먼지 여유 규칙, 상한 증명, 파산 문턱, 실행 시간), 7.10절(`CAP`, `QC`, `TR`, `IV`), 8절 `LedgerState.enter`·`open_notional`·`run_ledger`, 10절 상한 행, LED-2, LED-5, LED-9, LED-10, LED-11, LED-12, LED-14, LED-17, LED-18, 인수 시험 파괴 목록 |
| 2 | Blocking | `load_object`가 형식을 어긴 판정을 통과시킴: completion 안의 `oos_files` 키가 둘이면 `json.loads`가 앞의 깨진 값을 버리고, UTF-16 판정도 해독되어 OOS 열기에 이름 | 수용. 둘 다 재현했다(`json.loads`는 bytes의 인코딩을 자동 판별하고 중복 키는 뒤 값을 남긴다). 크기 확인(1 MiB, `MAX_GATE_JSON_BYTES`), UTF-8 BOM 거부, `bytes.decode("utf-8")`(strict), 모든 깊이의 객체에 키 중복을 거부하는 `object_pairs_hook`을 넣었다. 중첩·최상위 중복 키, BOM 있는 UTF-16, BOM 없는 UTF-16-LE, UTF-8 BOM, Latin-1, 1 MiB + 1바이트가 모두 OosGuardError이고 정확히 1 MiB인 정상 객체는 통과함을 실행으로 확인했다. 정상 산출물이 이 한도에 걸리지 않도록 selection.json과 verdict.json의 쓰기 크기 한도도 1 MiB로 정했다 | 4.1절 `MAX_GATE_JSON_BYTES`, 5.4절, 6.16절 파싱 실패, 6.20절 크기 한도, 7.9절(`RC`, `VC`), 8절 `unique_keys`·`load_object`, 12절 `OosGuardError` 행, GATE-13 (g)~(k), ART-3 |
| 3 | Blocking | 10,000단계 중첩 completion(약 20 KB)에서 `json.loads`가 RecursionError를 내어 OosGuardError와 exit 3 경로를 벗어남 | 수용. 재현했다. `load_object`가 RecursionError도 OosGuardError로 바꾼다. 10,000단계와 1 MiB 안의 500,000단계가 모두 OosGuardError임을 실행으로 확인했다(CPython의 JSON 해석기는 재귀 한도에서 RecursionError를 내고 프로세스를 죽이지 않는다) | 6.16절, 8절 `load_object`, 12절, GATE-13 (j) |

내가 틀렸던 사실(5차): reserve가 격자 잔여를 묶으면 반올림 잔여 진입이 없어진다고 여겼지만, 진입 뒤의 funding과 청산이 격자 위의 q로 흘러 잔여가 다시
생겼다. 같은 이유로 파산 판정(E ≤ 0)도 격자 여부에 기대는 경계였다. `json.loads`가 "UTF-8 JSON"만 받는다고 여겼지만 bytes 입력의 인코딩을 자동 판별하고,
중복 키를 조용히 덮고, 깊은 중첩에서 ValueError가 아닌 RecursionError를 낸다. 위 표의 해당 절을 모두 고쳤다.

### 6차 확인

6차 Codex 확인(`gpt-6.2-sol`, reasoning high)은 5차 #1의 원래 반례(LED-17, LED-5)와 #2·#3(관문 파싱)을 해결로 확인하고 새 Blocking 2건을 냈다.
두 지적 모두 장부 결과가 수량 격자 내림과 무관하다는 이 계획서의 주장을 겨눈다. 두 반례와 Codex가 함께 적은 "계좌가 커진 뒤 정확히 0이 되는 흐름"을
이 계획서의 의사코드를 `.venv/bin/python`에서 그대로 실행해 재현했다. 처리 방향(격자 장부 자체를 명세로 삼고 격자 없는 장부와의 같음 주장을 지움)은
작업자 지시(2026-12-07)다. 지적을 거부하지 않았다. 지적이 반박한 것은 주장이고 규칙 자체는 결정적이므로, 규칙은 바꾸지 않고 주장과 시험을 고쳤다.

| 번호 | 등급 | 지적 | 판단과 확인 | 바꾼 곳 |
|---|---|---|---|---|
| 1 | Blocking | 격자 내림이 먼지 여유 판정을 뒤집는다: 기본 비용, 상한 진입 롱 P_e = 5, d = 1e-4, funding c = −9.099494491246422e-13에서 room − 문턱이 격자 없이 −2.97e-28, 격자로 +2.32e-19라 다음 진입이 한쪽에서만 받아들여지고 liq_bound_breaches가 0과 1로 갈림 | 수용(주장에 대해). 같은 값을 재현했다. 문턱 근처에서는 격자 잔여가 판정을 바꿀 수 있으므로 "판정이 격자 내림 여부에 기대지 않는다"는 거짓이다. 그 문장과 "잔여가 funding·청산 흐름에 실려 남는 차이보다 문턱이 크다"는 문장을 지우고, 격자 장부가 명세라는 단락을 넣었다. 반례를 격자 장부의 동작을 고정하는 시험으로 넣었다(받아들임, taken 2, liq 1). 이 계획서의 LED-17은 지금 의사코드에서 SOL 진입 전 room이 약 −4.2·10^−20(0 이하)이라 먼지 여유 문턱을 0으로 바꿔도 결과가 같다. 그래서 그 파괴를 LED-17이 잡는다는 인수 시험 목록의 주장도 틀렸고(내가 5차에 적은 것이다), 목록에서 뺐다 | 6.19절(먼지 여유 규칙, 명세 단락), 10절 상한 행, LED-17, LED-19, 인수 시험 파괴 목록 |
| 2 | Blocking | 격자 내림이 파산 판정을 뒤집는다: 같은 상한 진입에 funding 1.0004999999990853과 1.5874565550966216e-16을 물리면 E − 문턱이 격자 없이 −2.16e-32, 격자로 +4.64e-20이라 한쪽만 멈춤. 또 계좌가 커진 뒤에는 LED-5의 funding 쌍이 격자 없이 E = 0, 격자로 E = 1.71e-10(문턱 위)을 남김 | 수용(주장에 대해). 둘 다 재현했다(격자 장부: taken 2, liq 1, max_leverage 약 5.47·10^12, 그리고 taken 3, liq 1, max_leverage 약 1.45·10^20). 파산 문턱은 시작 자본 E_0의 2^−40인 고정값이므로, 계좌가 커진 뒤의 작은 잔여 자본은 그 문턱보다 크면 파산이 아니다. 6.19절에 이것을 명시하고, "정확한 장부의 E = 0을 격자 장부가 E ≈ 10^−20으로 남기는 경우를 막는다"는 비교 문장을 지웠다. LED-5의 funding 흐름 기대값에서 격자 없는 장부와의 비교를 지우고, 두 반례를 LED-20, LED-21로 격자 장부의 정의된 동작으로 고정했다 | 6.19절(파산 문턱 설명), 7.10절 `IV`, 8절 `run_ledger` 주석, 10절 상한 행, LED-5, LED-15 (b)(결정성), LED-20, LED-21, 인수 시험 파괴 목록(파산 문턱을 고점 기준으로, 격자 내림 제거) |
| 5차 #1 원래 반례 | 해결 | LED-17, LED-5의 원래 재현 | 6차가 해결로 확인했다 | 없음 |
| 5차 #2, #3 | 해결 | `load_object`의 키 중복, 인코딩, 크기, 깊은 중첩 | 6차가 해결로 확인했다 | 없음 |

내가 틀렸던 사실(6차): 5차 반영에서 무작위 소규모 시나리오 20,000개에서 차이가 0건이라는 확인을 근거로 장부 결과가 격자 내림과 무관하다고 적었다.
그 표본은 문턱에서 10^−19 안쪽인 경우를 만들지 않았고, 문턱 근처에서는 격자 잔여가 판정을 바꾼다. 5차 표 #1의 "격자 없는 장부와 같다", "그 뒤 차이는
0건이다"는 그 표본에 한한 관찰이고 일반 성질이 아니다. 또 파산 문턱을 더하면서 시작 자본 기준 고정값이라 계좌가 커진 뒤에는 작은 잔여를 잡지 않는다는
점을 적지 않았고, 인수 시험 목록에 LED-17이 먼지 여유 문턱 파괴를 잡는다고 적었지만 지금 의사코드에서 LED-17의 SOL 진입 전 여유는 0 이하다.
위 표의 해당 절을 모두 고쳤다.

### 7차 확인

7차 Codex 확인(`gpt-6.2-sol`)은 6차 지적 2건을 해결로 확인하고 문서 문장의 Blocking 2건을 냈다. 둘 다 이 계획서를 쓴 쪽의 잘못이고, 의사코드는 바꾸지 않았다.

| 번호 | 등급 | 지적 | 판단과 확인 | 바꾼 곳 |
|---|---|---|---|---|
| 1 | Blocking | 10절 상한 행이 "여유가 0 이하일 때만 건너뜀"과 내림 없는 수량을 먼지 여유 규칙·격자 내림과 함께 적어 두 규칙을 말함 | 수용. 내가 개정 때 앞 문장을 지우지 않았다. 행을 의사코드대로 "room ≤ `DUST_ROOM_FRAC`·5·E일 때만 건너뜀, q = `floor_qty`(min(q_risk, q_cap))"로 고치고, 오른쪽 열의 원래 관리자 결정 문구는 원래 문구임을 밝혔다. 문서 전체에서 room ≤ 0을 건너뛰기 조건으로 적은 다른 곳(6.19절 상한 설명)도 문턱의 한 경우로 고쳤다 | 6.19절, 10절 상한 행 |
| 2 | Blocking | LED-5 funding 흐름이 장부가 멈춘 뒤의 t = 2 E를 기대함 | 수용. 내 잘못이다. 의사코드를 `.venv/bin/python`에서 실행해 t = 1 뒤 E 약 5.48·10^−17에서 파산하고 t = 2와 SOL을 처리하지 않음을 확인했다(taken 1, truncated_cap 1, skipped_cap 0, max_leverage 5.0, liq 0). 문턱을 0으로 바꾸면 skipped_cap 1, max_leverage 약 1.07·10^20이라 이 시험이 그 파괴를 잡는다. LED-17, LED-19, LED-20, LED-21은 같은 실행으로 기대값과 맞음을 확인했다 | LED-5 |

### 8차 확인

8차 Codex 확인(`gpt-6.2-sol`)은 Blocking 1건과 Non-blocking 2건을 냈다. 셋 다 이 계획서를 쓴 쪽의 잘못이고, `floor_qty`와 장부 의사코드는 바꾸지 않았다(주석만 고침).

| 번호 | 등급 | 지적 | 판단과 확인 | 바꾼 곳 |
|---|---|---|---|---|
| 1 | Blocking | 산문이 `floor_qty`를 "유효 64비트 2진 격자"라 적지만 의사코드의 `floor_qty(Fraction(3, 5))`는 유효 65비트를 냄. 64비트로 고정하면 BTC 상한 진입 P_e = 19, d = 1e-4, funding c = −3.4578077657572887e-12 뒤 ETH 진입 판정이 바뀜 | 수용. 내 잘못이다(7차 추가 행에서 "유효 64비트"라고 처음 적었다). `.venv/bin/python`에서 3/5가 k = −65, 결과 22136092888451461939 / 2^65(65비트)임을 확인했고, 무작위 유리수 20만 개에서 m = 결과 / 2^k가 언제나 2^63 이상 2^65 미만(64비트와 65비트 둘 다 나옴), 줄어드는 양 < 2^k < 2^−63·x, 분모가 2의 거듭제곱이고 2^max(0, −k) 이하임을 확인했다. 반례도 재현했다(의사코드: ETH 건너뜀, 여유 − 문턱 약 −1.29·10^−19. 64비트 고정 격자: 받아들임, 약 +1.29·10^−19). 의사코드가 명세이므로 산문을 의사코드에 맞췄다: 격자 간격 g = 2^k, k = 분자 비트 길이 − 분모 비트 길이 − `QTY_BITS`, 결과 m·g에서 2^63 ≤ m < 2^65. 반례를 LED-22로 고정하고 LED-15 (a)가 m의 범위와 3/5의 정확한 값을 단언하게 했다 | 4.1절 `QTY_BITS`, 6.19절(`floor_qty` 정의, 명세 단락), 7.10절 `QC`, 8절 `floor_qty` 주석, 10절 상한 행, LED-15, LED-22, 인수 시험 파괴 목록 |
| 2 | Non-blocking | LED-21의 사건별 자본 값이 다른 사건에 붙어 있음 | 수용. 의사코드 실행으로 BTC 청산(t = 3) 뒤 E 약 4.97·10^9(고점), ETH 진입 비용(t = 4) 뒤 약 4.94·10^9, t = 6 뒤 약 1.71·10^−10이고 고점의 약 3.44·10^−20배임을 확인해 고쳤다. 개수(taken 3, truncated_cap 3, skipped_cap 0, liq 1, insolvent False)와 max_leverage 약 1.45·10^20은 그대로 맞다 | 6.19절 파산 문턱 예, LED-21 |
| 3 | Non-blocking | 인수 시험 파괴 목록이 아직 LED-2의 "상한 float 내림 제거"를 요구함 | 수용. float 내림은 7차에 지웠고 지금 내림은 `floor_qty`의 Fraction 격자 내림이며 그 제거는 목록에 따로 있다. 항목을 지우고 남은 항목을 "`floor_qty`의 Fraction 격자 내림 제거"로 적었다 | 인수 시험 파괴 목록 |

내가 틀렸던 사실(8차): `floor_qty`의 k를 분자·분모의 비트 길이 차로 정하면 x/g가 2^63과 2^65 사이에 놓이므로 m이 64비트 또는 65비트인데, 이것을 "유효 64비트"라고 적었다.
