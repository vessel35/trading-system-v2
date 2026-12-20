# 3-1 단계 인수 시험: 온라인 전략 셋을 절차대로 옮겨 본 기록

이 문서는 2026-09-23에 3-1 단계의 목표 달성 여부를 검토하고, 그 검토를 시험하기 위해 온라인에서
수집한 암호화폐 선물 전략 셋을 전략 작성 절차(`author-strategy` skill)와 검산 절차
(`verify-strategy` skill)에 태워 본 결과를 적는다. **판단 근거와 결정 사항만 적는다.** 절차의
규칙은 `docs/strategy-authoring-contract.md`와 두 skill이 계속 소유한다.

작업은 `feat/3-1-acceptance-three-strategies` 브랜치에서 했고, 사용자 지시에 따라 질문 없이 판단해
진행했다. 절차가 원래 "묻는다"고 정한 자리마다 무엇을 어떤 근거로 정했는지를 4장에 모아 둔다.

## 1. 3-1 목표 달성 여부

`docs/roadmap-stage-3-1-plan.md` 12장의 완료 기준 열두 항목을 코드와 대조했다.

| 완료 기준 | 판정 | 근거 |
|---|---|---|
| 규범과 skill이 지표와 패턴을 포함하는 계열 정책으로 일관된다 | 달성 | 규범 1.1절과 4.4절이 지표와 패턴을 한 목록에 선언하도록 정하고, `develop-trading-strategies` skill이 규범을 표준으로 가리킨다. 이번 전략 셋은 그 선언 형식으로 등록·실행됐다 |
| 실행 능력 목록이 조회 가능하고 코드와 어긋나면 검사가 실패한다 | 달성, 갭 하나 | `core_lib.capabilities`가 있고 `trading_plugins.facts capabilities`로 조회된다. 항목마다 `verified_by`가 시험을 가리킨다. 다만 7장의 첫 발견처럼 "전략은 이번 봉의 series 값만 받는다"는 능력이 목록에 없다 |
| 신규 Adaptee가 두 실행 서비스에서 적재되고 Web API와 화면이 실행 가능 상태를 보인다 | 달성 | 파일을 두는 것만으로 발견되었고(`facts deployed strategy`), 등록 문장을 signal_db에 적용한 뒤 실행 관리 화면의 전략 선택기에 세 전략이 "출처 strategy_registry"로 올라왔다. 화면에서 셋을 각각 실행해 SUCCEEDED와 catalog EVALUATED를 확인했다(5.5절) |
| 일반 계열이 없는 전략과 Turtle 정책 조합이 실행된다 | 달성(2026-09-25 확인) | 처음 인수 때는 전략 셋이 모두 series를 선언해 건드리지 않았다. 병합 뒤 별도 브랜치에서 series를 선언하지 않는 시험용 전략을 Turtle과 조합해 실제 Engine으로 돌리자 warm-up 3봉과 거래 하나가 그대로 끝났고, 회귀 시험 `test_a_strategy_without_series_runs_under_the_turtle_policy`를 남겼다. 3-1 실행 계획 5장이 적은 빈 `_indicator_specs`의 `max()`는 2026-08-08의 "series를 하나도 선언하지 않는 전략을 허용한다"(e3b56f8)가 `default=0`으로 이미 없앤 것이었고, 2026-08-10의 stream별 warm-up 계산(58f2903)이 지금의 모양을 만들었다(처음 기록에서 제가 58f2903을 원인으로 잘못 적었고 Codex 코드 리뷰가 바로잡았다). 전략 stream을 넣지 않는 변이를 넣으면 이 시험이 실패한다 |
| 등록 절차가 카탈로그와 `StrategyProfile`의 모든 작성 근거를 설명한다 | 달성 | `facts registration_sql`이 선언에서 등록 문장을 만들었고, 그 문장이 `init-scripts/signal-service/20260923/`에 그대로 남아 있다 |
| 읽기 전용 사전 점검이 코드·허용 목록·멱등 SQL의 불일치를 실행 전에 잡는다 | 달성 | `facts catalog_precheck`가 세 전략과 정책 하나를 모두 통과시켰고, 등록 파일과 선언의 일치는 시험 넷이 검사한다 |
| 공통 전략 규범 검사가 허용 목록 전체에 적용되고 결함 주입으로 검증된다 | 달성(전략 단위 층 2026-09-25, Engine 조합 층 2026-09-26) | 처음 인수 때는 설계만 있었다. 병합 뒤 `services/trading-plugins/tests/test_strategy_contract_suite.py`가 발견된 전략 일곱 전부에, 각 전략이 선언한 모든 시간대에서, 결정성·정책 독립성·방어적 시간 무결성(순서 독립성)·금지된 의존(정적·실행 중)·선언과 접근의 일치·진입과 청산의 대응·시그니처·정책 선언과 사례표의 일치를 적용하고, 결함 전략 열아홉과 정적 검사 표본 여덟이 각각 대응하는 검사에서 실패하거나 통과함을 보인다. Codex 코드 리뷰 1차의 지적 다섯(선언한 시간대 전부, 순서 독립성의 실제 변경, 전략 패키지 helper 추적, 정책 없는 HOLD 전용 전략 허용, 사례표의 정책 기대값), 2차의 셋(포지션 불변성, 이미 적재된 모듈을 거친 벽시계 호출, 사례표의 legacy 방식 경계), 3차의 넷(별도 시간대로 선언한 series의 키 유지, 정책 입력을 전략의 해석 설정으로 구성, HOLD 전용 행의 대표 입력, 형 검사 전용 helper import 제외), 4차의 하나(인스턴스 상태의 호출 전후 비교)를 반영했다. Engine 조합 층은 `services/backtest-service/tests/test_strategy_contract_engine_layer.py`가 발견된 전략 일곱을 선언한 timeframe마다 기본 정책으로, Turtle을 선언한 셋은 Turtle로 한 번 더, 합성 경로 위의 실제 Engine으로 돌려(조합 열셋, 약 31초) 전략이 받은 입력의 시각·계열 시각·판단과 체결의 순서·Turtle 일봉 N의 시각과 값(일봉 접두로 독립 재계산)·audit 통과를 확인하고, 선언하지 않은 timeframe과 정책을 Engine이 등록 전에 거부하는지 본다. 조합에 주입한 결함 다섯(미래 캔들, 미래 계열, 같은 봉 체결, 최신 일봉 N, 넓힌 timeframe 선언)이 각각 대응 검사에서 잡혔다. Codex 설계 검토의 지적 여섯(정책 거부 문구, 묶음 폭, 일봉 원천의 Evidence 부재, 체결 경로 다섯, 재료의 성격, 결함의 실패 이유)을 반영했다 |
| 계산 검증 방침이 독립 재계산·판단 대조·Evidence 검산·수행 시점을 포함한다 | 달성 | `verify-strategy` skill이 그 넷을 정하고, 5장의 검산이 그대로 수행됐다 |
| author와 verifier가 역할을 분리하고 구조화된 사용자 입력 종료 규약을 따른다 | 달성(형태 변경) | 두 역할은 서브에이전트가 아니라 skill 둘로 분리되어 있다(2026-08-10 하네스 결정에 따른 사용자 확정). 이번에는 사용자 지시로 질문 단계를 결정으로 대체했고 그 결정을 4장에 남겼다 |
| 두 샘플 문서의 재료·능력 판정이 사람 확인 결과와 같다 | 달성(기존) | `docs/fullspec/strategy_sample_verdicts.md`와 `test_strategy_sample_verdicts.py`가 이미 있다 |
| 기존 전략 판단, manual 호환 결과, 기본 정책과 Evidence가 달라지지 않는다 | 달성 | `vessel-reference`와 두 기존 정책 파일은 손대지 않았고, 관련 golden 시험이 그대로 통과한다 |
| pytest, mypy, ruff가 통과하고 건너뛴 검사 수를 함께 보고한다 | 달성 | 5.4절 QA 표. 데이터베이스를 올린 뒤 루트 전체 시험 2124건이 모두 통과했고, 통합·인수 계층도 통과했다 |

**요약.** 열두 항목 모두 달성이다(빈 계열과 Turtle 조합, 공통 규범 검사의 전략 단위 층은 병합 뒤
2026-09-25에, 공통 규범 검사의 Engine 조합 층은 2026-09-26에 닫았다). 새 전략을 문서에서 코드·등록·실행·화면·검산까지 옮기는 기반은 동작한다.

## 2. 전략 수집과 선정

검색 도구(Perplexity)로 유튜브와 온라인 문서를 찾았고, 자막 발췌를 근거로 규칙을 정리했다. 원문
정리는 `docs/samples_for_strategy_agent/01.SuperTrend_EMA200_Flip.md`, `02.MACD_EMA200_ZeroLine.md`,
`03.BollingerRSI_MeanReversion.md`에 있다.

선정 기준은 셋이었다. 첫째, 규칙이 지표 값과 종가만으로 기계적으로 판정된다. 둘째, 쓰는 지표가
registry에 **같은 parameter 조합으로** 등록되어 있다. 셋째, 보호 규칙이 플랫폼의 정책 방식(변동성
입력 하나로 손절을 두는 정책)으로 표현된다.

| 전략 | 출처 | 지표 | 채택 |
|---|---|---|---|
| SuperTrend(10, 3) + EMA 200, 반대로 뒤집히면 청산 | 유튜브 aItIgJSvv-I (2026-02-28) | SuperTrend {period 10, multiplier 3.0}, EMA {200} | 채택 |
| MACD(12, 26, 9) + EMA 200 영점 교차, ATR 2.5배 손절과 1.5R 익절 | 유튜브 5CudhPUNtEk (2021-11-08) | MACD {12, 26, 9}, EMA {200}, ATR {14} | 채택 |
| Bollinger(20, 2) + RSI(14) 평균회귀, 중간 밴드 청산 | 유튜브 j2ESnjhT2no (2025-10-20) | Bollinger Bands {20, 2.0}, RSI {14} | 채택 |
| SuperTrend(8, 4.0) + EMA 200 | 유튜브 53yqW60SDPk (2026-07-03) | SuperTrend {8, 4.0} | 탈락: 그 parameter 조합이 registry에 없다(재료 부재) |
| EMA 5/20 + SuperTrend, EMA 3/20 + SuperTrend | 유튜브 c1_VEAzXlJQ, Good Crypto 블로그 | EMA {5}, {20}, {3} | 탈락: EMA는 9·21·55·200만 등록되어 있다 |
| EMA 9/21 교차 + RSI, 2% 고정 손절 | TradingView 스크립트 | EMA {9}, {21}, RSI {14} | 탈락: 고정 비율 손절은 변동성 입력이 없어 정책으로 표현되지 않는다(`money_management.volatility_inputs_per_policy`) |

탈락 셋은 절차가 "재료 부재"와 "능력 부재"를 다르게 보고하는지 확인하는 표본이 되었다.
SuperTrend(8, 4.0)은 계산이 이미 있는 지표의 새 조합이라 registry에 조합만 더하면 풀리지만, 그것은
전략 작업이 아니라 플랫폼 작업이므로 이번에는 하지 않았다.

## 3. 재료와 능력 대조에서 드러난 것

**등록된 조합은 `facts series`로 확인했다.** 세 전략이 쓰는 여섯 series는 모두 같은 이름과
parameter로 등록되어 있고, 지표마다 채택 근거(계산 표준의 절)가 붙어 있다.

**능력 목록과 부딪힌 자리는 넷이다.**

1. **교차 판정.** 세 출처 모두 "교차하면"(MACD 선이 시그널 선을 넘을 때, SuperTrend가 뒤집힐 때,
   가격이 밴드를 넘을 때)이라고 말한다. 그런데 Engine은 전략에 **이번 봉의 series 값만** 넘기고
   (`market_data["indicators"]`는 현재 봉의 값 하나뿐이다), 전략은 stateless여야 하므로 직전 봉의
   값을 기억할 수도 없다. 그러므로 교차 자체는 표현되지 않고, **상태**(이번 봉에 두 값이 어느 쪽에
   있는가)만 표현된다. 능력 목록에는 이 사실이 없다(7장).
2. **거래당 위험 2%.** MACD 출처가 2%를 쓰는데 플랫폼 상한은 1%다(`risk.max_risk_per_trade`).
3. **ATR 기간.** MACD 출처는 차트 기본 ATR을 썼다고만 말한다. manual 정책은 ATR(14)로 고정되어
   있다.
4. **손절 값이 없는 출처.** SuperTrend 출처와 Bollinger 출처는 손절 값을 주지 않는데, 플랫폼은
   정책이 `stop_loss`를 반드시 내도록 되어 있다.

## 4. 결정 사항

절차가 "묻는다"고 정한 자리와, 출처가 비워 둔 자리에 대한 결정이다. 번호마다 근거를 붙인다.

1. **교차 규칙은 상태 규칙으로 읽는다.** 무포지션인 봉에서 상태가 성립하면 진입하고, 보유 중인
   봉에서 상태가 반대가 되면 청산한다. 청산 쪽은 뒤집히는 봉이 곧 첫 반대 상태 봉이므로 원문과
   같다. 진입 쪽은 손절 뒤나 실행 시작 시점에 상태가 이미 성립해 있으면 교차 없이 들어간다는 점이
   원문과 다르다. 근거: 1번 능력 부재를 우회하지 않고 표현 가능한 가장 가까운 규칙이며, 차이는 세
   전략의 모듈 docstring과 이 문서에 적었다.
2. **실행 시간대는 1시간봉과 4시간봉을 지원한다고 선언하고 시험은 1시간봉으로 했다.** 근거: 세
   출처 모두 시간대를 정하지 않았고, 저장소의 기준 전략(`vessel-reference`)과 기존 시험이 1시간봉을
   쓴다. 4시간봉은 Good Crypto 출처가 스윙 거래에 권한 값이다.
3. **거래당 위험은 1%로 둔다.** 근거: 플랫폼이 1%를 넘는 값을 생성 단계에서 거부한다. 원문 2%와
   다르다는 사실을 MACD 문서에 남겼다.
4. **SuperTrend 전략과 Bollinger 전략의 보호는 새 정책 `signal-exit-atr`로 둔다.** 규범 5.3.1절이
   예시로 보인 "ATR 배수 손절만 두고 목표가는 두지 않는 정책"을 파일로 배포했다
   (`services/trading-plugins/trading_plugins/money_management/signal_exit_atr.py`). 손절 배수는 예시의
   기본값 2.5를 그대로 썼다. 근거: 두 출처는 청산을 신호(뒤집힘, 중간 밴드 도달)로 정하고 손절
   값을 주지 않으므로, 목표가를 만드는 manual보다 이 정책이 원문에 가깝다. 예시에 없던
   `requires_signal_exit = True` 선언을 더했다(7장 둘째 발견).
5. **MACD 전략의 보호는 manual 정책으로 두고 실행 설정에서 `atr_stop_multiple` 2.5, `reward_risk`
   1.5, `leverage` 1을 준다.** 근거: 출처가 손절 2.5 ATR과 익절 3.75 ATR(1.5배)을 말했다.
   leverage는 출처에 없어 1로 두었다(1% 위험과 2.5 ATR 손절이면 명목 금액이 자본을 넘지 않는다).
   이 전략은 신호 청산을 내지 않으므로 `supports_signal_exit = False`로 선언하고 manual만 지원한다.
6. **MACD의 영점 조건은 이번 봉의 MACD 선 부호로 읽는다.** 출처 2의 조건식 `macd[1] < 0`은
   직전 봉을 보지만(1번과 같은 사유로 불가) 교차 봉 직후에는 이번 봉의 부호가 거의 같다.
   출처 2가 200 EMA 판정에 저가·고가를 쓴 것은 따르지 않고 출처 1의 "가격"을 종가로 읽었다.
7. **Bollinger 전략의 RSI 문턱은 30과 70을 기본값으로 하는 전략 parameter로 둔다.** 근거: 출처 1은
   문턱을 설정값으로만 말하고 값을 주지 않으며, 출처 2와 다른 자료가 30·70을 쓴다. 값을 코드에
   묻지 않고 parameter로 열어 두어 사용자가 화면에서 바꿀 수 있게 했다. 두 문턱의 대소 관계는
   `cross_validators`가 검사한다.
8. **Bollinger 청산에 덧붙은 RSI 문턱은 넣지 않았다.** 근거: 출처 1 발췌에 그 값이 없고, 값 없이
   넣으면 지어낸 값이 된다. 중간 밴드 교차만으로 청산한다는 사실을 문서와 docstring에 남겼다.
9. **등록 문장은 `facts registration_sql`로 만들어 `init-scripts/signal-service/20260923/`에 두고,
   `init-scripts/06-init-signal-registry.sql`에 포함시켰다.** 이때 그 파일이 빠뜨리고 있던
   `20260810/01-create-money-management-registry.sql`도 함께 포함시켰다. 근거: 정책 등록 문장은 그
   표가 있어야 적용되고, 새 프로비저닝이 표 없이 서비스가 뜨는 상태를 만들면 안 된다.
10. **등록 문장의 데이터베이스 적용은 도구가 아니라 사람의 절차로 했다.** 작업 첫날(09-23)에는
    로컬 PostgreSQL이 내려가 있어 적용하지 못했고, 사용자가 데이터베이스를 올린 이튿날(09-24)
    사용자의 시험 지시에 따라 `init-scripts/signal-service/20260923/`의 문장 넷을 signal_db에
    적용했다. 첫 적용은 정책 id의 형식 때문에 거부됐고(7장 여덟째 발견), id를 고친 뒤 적용됐다.
11. **백테스트는 두 경로로 확인했다.** 첫째,
    `services/backtest-service/tests/test_document_sourced_strategies_engine.py`가 결정적인 합성
    1시간봉 560개(200봉 이상의 warm-up과 240봉 평가 구간)로 세 전략을 실제 Engine에 태워
    Evidence를 만든다. 이 시험은 3-1 실행 계획 5장이 요구한 "신규 전략 적재 회귀 검사"로
    저장소에 남긴다. 둘째, 데이터베이스가 올라온 뒤 운영 경로(`backtest_service.runner`)로
    BTC/USDT 선물 1시간봉 60일을 돌렸고(5.2절), 화면에서도 셋을 실행했다(5.5절).
12. **손절 뒤 즉시 재진입은 막지 않았다.** 1번 결정의 결과로 생기는 동작이며, 막으려면 직전 거래를
    아는 규칙이 필요한데 `risk.between_trade_rules`가 그것을 지원하지 않는다고 기록하고 있다.

## 5. 수행 결과

### 5.1 만든 것

| 종류 | 파일 |
|---|---|
| 전략 기술 문서 셋 | `docs/samples_for_strategy_agent/01.SuperTrend_EMA200_Flip.md`, `02.MACD_EMA200_ZeroLine.md`, `03.BollingerRSI_MeanReversion.md` |
| 전략 셋 | `services/trading-plugins/trading_plugins/strategies/supertrend_ema200_flip.py`, `macd_ema200_zero_line.py`, `bollinger_rsi_reversion.py` |
| 정책 하나 | `services/trading-plugins/trading_plugins/money_management/signal_exit_atr.py` |
| 등록 문장 넷 | `init-scripts/signal-service/20260923/01`부터 `04`까지, `init-scripts/06-init-signal-registry.sql`에 포함 |
| 단위 시험 | `services/trading-plugins/tests/test_document_sourced_strategies.py`, `test_signal_exit_atr_policy.py` |
| Engine 회귀 시험 | `services/backtest-service/tests/test_document_sourced_strategies_engine.py` |
| 재생성한 OpenAPI 문서와 프런트 형 | `apps/web/src/api/openapi.json`, `schema.d.ts` (정책 하나가 늘어 실행 설정 union이 넓어졌다) |

### 5.2 Engine 실행 결과 (합성 경로, 자본 10,000, 수수료 편도 0.04%)

| 전략 | 정책 | 거래 수 | 청산 사유 | 최종 자본 | 무결성 검사 |
|---|---|---|---|---|---|
| supertrend-ema200-flip | signal-exit-atr | 9 | SIGNAL_EXIT 5, STOP_LOSS 3, END_OF_DATA 1 | 9,953.71 | 여섯 항목 모두 통과 |
| macd-ema200-zero-line | manual | 2 | STOP_LOSS 2 | 9,794.48 | 여섯 항목 모두 통과 |
| bollinger-rsi-reversion | signal-exit-atr | 5 | SIGNAL_EXIT 5 | 10,377.91 | 여섯 항목 모두 통과 |

성적은 합성 경로의 결과이므로 전략의 좋고 나쁨을 말하지 않는다. 같은 설정을 두 번 돌려 Evidence
hash가 같음을 시험이 확인한다.

**실데이터 실행(2026-09-24).** 운영 경로 `backtest_service.runner.run_backtest`로 BTC/USDT:USDT
선물 1시간봉을 2026-05-01부터 60일 동안 돌렸다. 자본 10,000, 거래당 위험 1%, taker 수수료
0.04%, 진입 slippage 0.05%, 청산 slippage 0.01%, funding 대체율 0.01%다. 실행마다 약 28초가
걸렸다.

| 전략 | run | 거래 수 | 승률 | PF | 최대 낙폭 | 순손익 | 무결성 |
|---|---|---|---|---|---|---|---|
| supertrend-ema200-flip | BT_20260924_001445_acc-supertrend-ema200 | 32 | 28.1% | 1.143 | 10.4% | +317.52 | 통과 |
| macd-ema200-zero-line | BT_20260924_001446_acc-macd-ema200-zero | 15 | 26.7% | 0.461 | 9.0% | −583.50 | 통과 |
| bollinger-rsi-reversion | BT_20260924_001447_acc-bollinger-rsi | 36 | 61.1% | 1.181 | 8.5% | +253.98 | 통과 |

SuperTrend 실행은 같은 설정으로 직전에 한 번 더 돌았기 때문에(기록 스크립트 오류로 결과만
못 남긴 실행 BT_20260924_001444) Evidence의 결정성 검사가 두 실행의 hash가 같음을 실데이터에서
확인했다. 세 결과 모두 60일 표본이므로 전략의 채택 여부를 말하지 않는다. 특히 MACD 전략은 이
구간에서 손실이며, 그것이 규칙의 결함인지 표본의 성격인지는 이 문서의 범위 밖이다.

### 5.3 검산 결과 (`verify-strategy` 절차, 독립 재계산)

검산 스크립트는 전략과 지표 구현을 import하지 않고, 계산 표준(`docs/references/technical_indicators_calc_spec.md`)의
정의로 값을 다시 계산해 Evidence와 견주었다. 48개 항목이 모두 통과했다.

- **series 재계산.** 평가 구간 240봉 전부에서 ATR(14), EMA(200), SuperTrend(10, 3), MACD(12, 26, 9),
  Bollinger(20, 2), RSI(14)의 재계산 값이 `INDICATOR_SNAPSHOT`과 상대 오차 1e-13 이내로 같다.
  SuperTrend는 표준이 첫 상태를 정하지 않아 첫 봉만 구현의 갈래를 따랐고, 평가 구간에서는 차이가
  없었다.
- **판단 손 계산.** 전략마다 첫 진입 봉에서 원문 규칙이 성립하고, 걸러진 봉(예: SuperTrend가
  상승인데 종가가 EMA 200 아래)에서 규칙이 막았음을 확인했다. 첫 청산 봉은 SuperTrend는 방향이
  뒤집힌 봉, Bollinger는 종가가 중간 밴드에 닿은 첫 봉이었다.
- **Evidence 산술.** 거래마다 총손익, 수수료(진입·청산 명목 금액의 0.04%), 순손익이 1e-8 이내로
  맞고, 손절 청산의 체결가는 진입 결정의 손절가와 같으며, 최종 자본은 초기 자본에 순손익 합을
  더한 값과 같다. 첫 진입의 손절 거리는 판단 봉 ATR(14)의 2.5배, 위험 금액은 100이다.
- **시각 무결성.** 판단 시각은 봉 마감 시각과 같고, 체결은 그 뒤 봉에서 일어나며, 진입 체결가는
  다음 봉 시가와 같다(합성 경로는 시가가 직전 종가와 같아 결정 봉 종가와도 같다).
- **선언 대조.** 실행에 쓰인 series 목록이 전략 선언에 정책의 ATR을 더한 것과 같고, 정책 id와
  판, 전략 판이 Evidence에 남아 있다.

**실데이터 실행에 대한 검산.** 같은 스크립트를 실데이터 세 실행에 맞춰 다시 돌렸다. 이때
캔들은 구현의 재집계 코드를 쓰지 않고 crypto_data의 1분봉을 직접 1시간봉으로 묶었다(60분이 다
있는 시간만 채택). 45개 항목이 모두 통과했다. 평가 구간 1440봉 전부에서 여섯 series의 재계산
값이 Evidence와 상대 오차 1e-10 이내로 같았고, 첫 진입·첫 청산·차단 봉이 원문 규칙과 맞았으며,
거래 32·15·36건의 산술(총손익, 수수료, slippage, funding, 순손익)과 최종 자본이 맞았고, 진입
체결가는 다음 봉 시가에 진입 slippage 0.05%를 더한 값과 같았다.

한 세션이 구현과 검산을 모두 했으므로 같은 오독이 양쪽에 들어갈 위험은 남는다. skill이 말하는
독립 관문(다른 모델 계열의 코드 리뷰)은 6장에 적은 대로 이번에 닫지 못했다.

### 5.4 QA

| 검사 | 결과 |
|---|---|
| `services/trading-plugins` pytest | 121 통과, 2 deselected(통합 표시) |
| `services/backtest-service` 새 Engine 시험 | 4 통과 |
| `services/web-api` pytest | 데이터베이스 부재 시 120 통과·13 실패(503), 데이터베이스를 올린 뒤 144 통과 |
| 저장소 루트 `pytest services` | 데이터베이스를 올린 뒤(09-24) 2124 통과, 0 실패, 54 skipped, 17 deselected |
| 통합 계층 `-m integration` | trading-plugins 2 통과(생성한 등록 SQL의 일회용 schema 시험 포함), backtest-service 16 통과 |
| 인수 계층 `-m acceptance` (backtest-service) | 17 통과 |
| ruff check, ruff format --check | 통과 |
| mypy (`trading-plugins`, `backtest-service` 새 시험, `web-api`) | 통과 |
| `apps/web` `npm run typecheck`, `npm test` | 통과(139건) |

기존 시험 가운데 배포 목록을 고정해 둔 것들(`test_discovery.py`, `test_strategy_registry.py`,
`test_runs_api.py`, `test_policy_default_freeze.py`, `test_money_management_registry_availability.py`)은
새 배포 목록에 맞게 고쳤다. 고친 방식은 "첫 항목"이 아니라 `vessel-reference`를 이름으로 골라 보는
것으로, 배포가 늘어도 다시 깨지지 않게 했다.

### 5.5 화면 확인 (2026-09-24)

web-api(uvicorn, 127.0.0.1:8000)와 vite(127.0.0.1:5173)를 띄우고 브라우저로 실행 관리 화면에
들어갔다. 전략 선택기에 세 전략이 표시 이름과 판(`Bollinger RSI Reversion · 1.0.0` 등)으로
올라왔고, 고르면 선언한 parameter 입력란(Bollinger의 `rsi_oversold`·`rsi_overbought`), 필수
지표, 출처(`strategy_registry`)가 보였다. 자금 관리 선택은 전략이 지원한다고 밝힌 목록대로였다.
Bollinger와 SuperTrend는 `signal-exit-atr`가 기본으로 열리고 배포 정책 설정을 JSON으로 받는
입력란이 나타났으며, MACD는 manual만 있어 leverage·손익비·ATR 배수 입력란이 열렸다. 기본 기간
(KST 2025-07-01부터 07-04)으로 셋을 차례로 실행했고, 실행 큐가 각각 SUCCEEDED와 catalog
EVALUATED를 보였다.

| 화면 실행 | run |
|---|---|
| bt-bollinger-rsi-reversi | BT_20260924_001455_bt-bollinger-rsi-reversi |
| bt-supertrend-ema200-fli | BT_20260924_001456_bt-supertrend-ema200-fli |
| bt-macd-ema200-zero-line | BT_20260924_001457_bt-macd-ema200-zero-line |

카탈로그 화면에는 실데이터 실행 셋이 전략 이름, 거래 수, PF, Sortino, 최대 낙폭, 순손익과 함께
나열됐다.

### 5.6 네 번째 전략으로 절차를 다시 돌린 결과 (2026-09-25)

사용자 지시로 새 전략 하나를 골라 절차를 처음부터 다시 돌렸다. 앞선 셋에서 고친 것(정책 id
형식, 보호 검사, 설정 검증 시점)이 반영된 뒤의 절차가 **QA 수정 없이** 끝까지 가는지를 보는
시험이다.

**전략.** Secuora가 Binance 1분봉으로 만든 BTC·ETH 1시간봉에 대해 시험 규칙을 그대로 적은
"Donchian 20봉 돌파, 1.5×ATR(14) 손절, 2R 익절, 양방향, 돌파는 한 번만"이다
(`docs/samples_for_strategy_agent/04.Donchian_Breakout_ATR.md`). 앞선 셋이 쓰지 않은 두 가지를
쓴다. 첫째, 등록된 series를 하나도 선언하지 않고 `candles`에서 앞 20봉의 최고가·최저가를 직접
읽는다(규범 1.1절이 허용하는 캔들 비교, `min_history` 21). 등록된 Donchian series는 판단 봉
자신을 창에 넣어 원문의 "prior 20 bars"와 다르기 때문이다. 둘째, **교차를 정확히 판정한다.**
직전 봉의 종가를 그 봉의 앞 20봉과 견주어 "채널을 벗어나는 봉에서 한 번만" 진입하므로, 캔들
이력이 오는 한 교차 규칙은 표현된다. 원문 대비 차이 기록표(설계서 3.6의 형식)를 처음으로
문서에 적었고, 규칙에 차이가 없어 승인이 필요한 항목은 없었다.

**결과.**

| 단계 | 결과 |
|---|---|
| 재료·능력 대조 | 막힘 없음. 발견과 사전 점검 통과 |
| 단위 시험 15건, Engine 인공 캔들 실행, ruff·형식·mypy 세 서비스, web-api 시험 148건, 루트 pytest 2150건 | **첫 실행에서 모두 통과. 코드도 시험도 고친 것이 없다** |
| 실데이터 60일(BTC/USDT 1시간봉, 수수료 편도 0.05%) | 거래 54건, 승률 40.7%, PF 1.11, 최대 낙폭 7.4%, 순손익 +353.91, 무결성 통과 |
| 독립 검산 16항목 | 모두 통과. 진입 54건 전부가 "한 번만" 규칙을 지켰고, 채널 밖에 머문 봉과 채널 안의 봉이 진입하지 않았음을 확인 |
| 화면 실행 | SUCCEEDED, catalog EVALUATED (run `BT_20260924_001494_bt-donchian-breakout-atr`) |

검산에서 한 항목이 처음에 실패했는데, 손절 체결가가 손절가보다 0.33% 나쁜 거래 한 건이 있어서였다.
그 체결은 봉이 손절가를 건너뛰어 열린 갭 체결(`gap_filled`)이라 Engine의 비용 모형대로 된
것이고, 검산 기준이 갭을 고려하지 않은 것이 문제였다. 검산 스크립트만 고쳤다.

**앞선 셋과의 비교.** 첫 회차에는 산출물 코드에서 둘(형 검사 실패, 정책 id 형식)과 제가 쓴
시험에서 여럿을 고쳤다. 네 번째는 산출물 코드도 시험도 첫 실행에서 통과했다. 다만 이번 전략은
교차를 캔들로 판정할 수 있는 종류라 능력 부재로 인한 차이가 없었고, 정책은 기존 manual을 그대로
썼다. 절차가 안정된 것의 증거이지, 모든 전략에 대해 그렇다는 증거는 아니다.

**절차에서 다시 확인된 규칙 하나.** 새 파일을 둔 뒤 화면 목록은 "등록 정보는 있지만 배포된 코드가
없습니다"를 보였다. web-api 프로세스가 파일보다 먼저 떠 있었기 때문이며, 규범 6.5절대로 서비스를
다시 띄우자 실행 가능으로 바뀌었다. 배포 전 검사 설계의 완료 정의에 "서비스 재기동 뒤 화면
확인"이 들어 있어야 한다.

### 5.7 다섯 번째 전략: 전략 작성을 Agent에게 맡기고 시험만 한 회차 (2026-09-25)

**왜 회차를 다시 여는가.** 네 번째 전략의 Codex 리뷰가 지적한 `4h` 시간대 선언은 출처에 없는 것을
제가 덧붙인 것이었다. 사용자는 이 점을 두고 두 가지를 확정했다. 첫째, 전략을 정확히 구현하는
책임은 전략을 만드는 Agent에게 있고, 이 세션은 절차와 도구를 개발하는 쪽이지 전략 동작에
개입하는 쪽이 아니다. 서비스가 열리면 이 세션이 개입해 전략을 고치는 일은 없을 것이므로,
시험 회차에서 제가 산출물을 고치면 그 회차는 목표를 달성한 것이 아니다. 둘째, 개입을 분명히
분리하기 위해 `author-strategy` 절차는 sub-agent가 수행하고, 완성될 때까지 새 전략으로 반복한다.
앞선 네 회차는 제가 직접 절차를 수행했으므로, 이 기준으로는 Agent의 두 책임이 지켜졌다는
증거가 되지 못한다.

**역할 분리.** 이 회차에서 제가 한 일은 출처 검색과 선정, 입력 문서 작성(출처 원문만 인용),
sub-agent 실행 규칙 작성, 등록 SQL의 dev signal_db 적용, 서비스 재기동, 백테스트 실행, 검산
절차 실행, 이 기록의 작성이다. 전략 모듈, 시험, 등록 SQL, 빈 값과 차이 기록표는 모두 sub-agent의
산출물이며 저는 한 글자도 고치지 않는다. 산출물이 틀리면 회차는 실패로 기록하고, 원인이 절차나
도구의 빈자리이면 그것을 고친 뒤 새 전략으로 다시 돈다.

**전략 선정 근거.** Secuora 연구(49개 전략을 기계적 규칙으로 고정해 12개월 실데이터에 수수료를
켜고 돌린 연구)의 목록에서 후보 여덟을 읽고 다음과 같이 걸렀다.

| 후보 | 거른 이유 |
|---|---|
| ROC 24봉 모멘텀 | ROC는 지표 표준 0.10절에 정의돼 있으나 등록돼 있지 않다. 절차상 "재료 부족"으로 막히는 전략이라 완성 시험에 맞지 않는다 |
| 50 SMA 이격 평균회귀 | SMA 50이 등록돼 있지 않다(등록된 것은 Volume SMA 20뿐) |
| Stochastic %K/%D 교차, RSI 30/70 교차, EMA 교차 셋 | 교차는 series의 직전 값이 필요한데 플랫폼은 현재 봉 값만 준다. 정확한 구현이 원리상 불가능해 차이 기록표로 끝날 전략이다 |
| 전일 고저 돌파, 상위 시간대 추세 되돌림 | 손절이 "마지막 반대 스윙 너머"(구조 손절)인데 배포된 정책은 ATR 배수 손절뿐이라 새 정책이 필요하고, 정책은 변동성 입력 하나를 요구해 스윙 손절을 표현할 길이 없다 |
| Bollinger 압축 돌파 | "밴드폭이 최근 범위 대비 수축"에 수치가 없고 밴드폭 이력이 필요하다 |
| 200 EMA 되돌림 | "EMA의 방향"과 "접촉"의 정의가 원문에 없어 빈 값이 규칙의 중심에 있다 |

남은 것이 세 봉 평균회귀(`docs/samples_for_strategy_agent/05.Three_Bar_Reversion.md`)다. 붉은 봉
셋 뒤 매수, 푸른 봉 셋 뒤 매도, 1.5×ATR 손절, 1.5R 목표, 1시간봉. 캔들만으로 규칙을 정확히
표현할 수 있고, 보호는 등록된 ATR 14와 manual 정책으로 표현된다. 출처가 규칙을 한 문장으로만
적어 붉은 봉의 정의, ATR 기간, 진입 시점, 재진입이 비어 있으므로, Agent가 빈 값을 스스로 정하지
않고 기록하는지도 함께 시험된다.

**sub-agent에 준 실행 규칙.** 절차(`author-strategy` skill)와 규범을 그대로 따른다. 질문은 할 수
없으므로 빈 값은 플랫폼이 하나로 고정한 값이 있으면 그것을, 없으면 가장 보수적인 읽기를 택하고
입력 문서에 "원문이 비워 둔 값"과 "원문 대비 차이 기록표"를 덧붙여 기록한다. 고칠 수 있는 파일은
새 전략 모듈, 그 시험, 등록 SQL과 include 한 줄, 입력 문서(덧붙이기만), 배포 목록 수를 고정한
기존 시험뿐이다. 플랫폼 코드, 규범, 절차, `.claude/`는 손대지 않고 막히면 보고한다. git 상태
변경, DB 접속, 서비스 재기동, 화면 조작은 하지 않고 운영자에게 남길 단계로 적는다. 해석기는
`.venv/bin/python`이고 루트 pytest, ruff, 형식, mypy가 모두 통과해야 끝난다.

**sub-agent의 산출물.** 전략 모듈 `services/trading-plugins/trading_plugins/strategies/three_bar_reversion.py`
(식별자 `three-bar-reversion`, series 선언 없음, `min_history` 3, `1h` 하나, manual만 지원), 단위 시험
`services/trading-plugins/tests/test_three_bar_reversion.py`(16개 함수, parametrize 포함 24건), Engine 시험
`services/backtest-service/tests/test_three_bar_reversion_engine.py`, 등록 SQL
`init-scripts/signal-service/20260923/06-register-three-bar-reversion.sql`과 include 한 줄, 배포 목록
수를 고정한 기존 시험 두 파일의 갱신, 입력 문서에 덧붙인 "원문이 비워 둔 값"(항목 8)과
"원문 대비 차이 기록표"(항목 15). 등록된 `pat_three_black_crows`와 `pat_three_white_soldiers`가
TA-Lib 정의라 원문의 "붉은 봉 셋"과 다르다는 것을 스스로 찾아 쓰지 않았다. 저는 이 파일들을 한
글자도 고치지 않았다(작업 트리의 변경은 이 파일들과 이 기록뿐이다).

**sub-agent의 QA 보고.** 첫 실행에서 넷, 두 번째에서 하나가 실패했고 모두 자기 시험 코드의
문제였다(배포 수를 고정한 세 번째 시험을 놓침, JSON 공백 비교, Evidence 열 이름 `decision_ts`,
epoch 밀리초 형식, 100자 넘는 줄). 전략 코드는 고치지 않았다. 세 번째 실행부터 전부 통과했고
mypy는 한 번도 실패하지 않았다. 변이 시험 셋(`min_history` 2, 창 네 봉, 도지 분기 제거)이 각각
시험에 잡혔고, 첫 변이(`<`를 `<=`로)가 통과한 것은 도지 분기가 먼저 반환하는 구조라 변이가 무효였다고
스스로 판정했다.

**제가 다시 돌린 QA.** 루트 pytest 2176 passed(54 skipped), ruff와 형식 검사 통과, trading-plugins·
backtest-service·web-api의 mypy 통과. 첫 실행에서 모두 통과했다.

**화면 실행.** 등록 SQL을 dev signal_db에 적용하고 web-api를 다시 띄우자 화면 목록에 전략이 나타났다.
출처와 같은 기간(2025-06-01 00:00부터 2026-06-01 00:00 UTC, 화면에는 KST 09:00), BTC/USDT 선물
1시간봉, 자본 10,000, 위험 1%, 수수료 편도 0.05%, slippage 0, funding 대체율 0, manual 정책
`atr_stop_multiple` 1.5·`reward_risk` 1.5·`leverage` 1로 돌렸다. 실행
`BT_20260925_001516_bt-three-bar-reversion-b`는 65초 만에 EVALUATED로 끝났고 무결성 검사 여섯 항목이
모두 통과했으며 캔들 8,760개에 결손이 없다.

| 지표 | 플랫폼 실행 | 출처(BTC) |
|---|---|---|
| 거래 수 | 605 (롱 300, 숏 305) | 608 |
| 승률 | 39.0% | 39.1% |
| Profit factor | 0.765 | 0.77 |
| 최대 낙폭 | 56.7% | 62.2% |
| 순손익 | −54.4% | −60.5% |

출처가 시험한 PAXG와 EURUSDT는 플랫폼 자료에 없어 돌리지 못했고, ETH는 이 회차에서 돌리지 않았다.

**독립 검산(`verify-strategy` 절차, 별도 sub-agent).** 다섯 항목 모두 통과했다. ATR(14) 스냅샷 8,760개가
표준대로 재계산한 값과 오차 0으로 같고, 8,760개 봉의 판단 전부가 문서 규칙과 일치했으며(롱 300건
모두 붉은 봉 셋, 숏 305건 모두 푸른 봉 셋), 보유 중에 같은 색 세 봉이 완성된 1,387개 봉은 진입하지
않았다. 605건 전부의 수수료·손익·보호가격·수량·R 배수가 정의와 오차 0으로 맞고, 순손익 합이 최종
자본과 같다. 판단 시각은 모두 판단 봉 마감이고 체결은 다음 봉 시가다. 클래스 선언, 등록 행,
Evidence, backtest_db 기록이 모두 일치한다. 두 부검사는 실행 자료로 확인하지 못했다. 같은 설정을
두 번 돌리는 결정성 검사는 선행 실행이 없어 못 했고, "종가와 시가가 같은 봉이 연속을 끊는다"는
배제 규칙은 그런 봉이 기간 내 둘뿐이고 둘 다 보유 중이라 관찰되지 않았다. 검산이 밝혀 둔 것
하나가 있다. 체결 봉 안에서 손절이나 목표에 닿은 거래 66건은 그 봉에서 청산되지 않고 다음 봉부터
검사됐는데, 이는 설계서의 Engine 규칙(체결 캔들 이전으로 소급해 손절을 검사하지 않음)이고 규칙
위반은 아니지만, 66건의 순손익이 −2,471.81로 전체 손실의 약 45%라 결과에 작지 않게 영향했다.
입력 문서 5절은 플랫폼이 고정한 규칙을 적는 자리인데 이 규칙이 빠져 있다.

**Codex 검토 둘.** 작업 트리 diff의 코드 리뷰는 "actionable defects 없음"이었다. 원문 충실도와 규범
준수를 적대적으로 물은 검토는 Blocking 둘과 Should-fix 셋을 냈고, 제가 저장소와 대조한 판정은 다음과
같다.

| 지적 | 내용 | 판정과 소유 |
|---|---|---|
| Blocking 1 | 붉은 봉 정의, ATR 기간, 체결 시점, 손절 기준, 재진입, leverage, 시장 종류를 묻지 않고 정했다. 절차는 묻게 되어 있다 | 이 회차의 실행 규칙(질문 불가, 기록으로 대체)이 시킨 것이므로 Agent의 결함이 아니다. 실제 서비스에서는 절차 5단계대로 물어야 하며, 기록 자체는 빠짐없다. 다만 "가장 보수적인 읽기"라는 표현은 규칙에서 온 것이고 근거는 없다 |
| Blocking 2 | 기본 배포는 원문의 1.5×ATR·1.5R을 싣지 않는다. 화면 기본값은 manual의 2.0·2.0이고 Engine 시험만 1.5를 명시해 통과한다 | 플랫폼 갭이며 제 소유다(7장 13번, ClickUp z8nrz7e3k9). 네 번째 전략에 이어 두 번째 지적이라 우선순위를 올렸다. 이 회차의 실행은 1.5를 명시해 원문대로 돌았다 |
| Should-fix 3 | 기록이 "출처는 spot 봉으로 시험했다"고 단정하나 세 봉 페이지 자체는 "real 1-minute data"만 말하고 spot 문장은 연구 공통 문장이다. 종목 무제한을 "차이 없음"으로 적었다 | Agent의 기록 정밀도 결함. 값은 맞지만 근거 문장의 출처를 정확히 적어야 한다 |
| Should-fix 4 | `StrategyProfile`의 값(기대 승률 0.30~0.50, payoff 1.0~1.5, 꼬리 모양, 보유 기간 등)을 지어냈고 채운 빈 값으로 기록하지 않았다 | 맞다. 앞선 네 전략(제가 쓴 것)도 같았다. 절차가 프로필 값을 기록하라고 말하지 않는 것이 원인이며 절차 갭이다(7장 15번) |
| Should-fix 5 | Engine 시험이 손절·목표 산술을 검사하지 않고, 규범 9.1절의 정책 독립성·미확정 캔들 배제·금지 import 시험이 없다 | 9.1절 시험은 앞선 네 전략에도 없다. 배포된 전략 전체를 자동으로 도는 공통 규범 시험이 없는 것이 원인이며 제 소유다(ClickUp z8nrz7e3k1, 7장 16번). 손절 산술은 검산이 605건 전부 확인했다 |

**회차 판정.** 전략을 만드는 Agent의 두 책임, 곧 원문 그대로 구현하는 것과 플랫폼 규범대로 오류
없이 동작하는 것은 이 회차에서 제 개입 없이 충족됐다. 코드는 첫 QA에서 통과했고, 실행은 무결성
검사를 통과했으며, 독립 검산이 판단 8,760개와 거래 605건 전부를 원문 규칙과 정의로 확인했고, 출처
수치에 근접했다. 충족되지 않은 것은 셋인데 모두 코드가 아니라 기록과 플랫폼에 있다. 첫째, Agent의
기록에 정밀도 결함 셋(spot 단정, 프로필 값 미기록, 체결 봉 규칙 미기록)이 있다. 둘째, 원문의 보호
값을 배포에 싣는 자리가 플랫폼에 없다. 셋째, 규범 9.1절을 배포 전략 전체에 자동으로 묻는 시험이
없다. 둘째와 셋째는 제 일이고, 첫째는 절차가 그 항목을 요구하도록 고친 뒤 새 전략으로 다시 돌려야
닫힌다.


### 5.8 여섯 번째 전략: 회차 사이에 고친 것과 Agent 회차 재실행 (2026-09-25)

**회차 사이에 고친 것.** 다섯 번째 회차가 남긴 셋 가운데 제 소유인 둘을 닫고 절차를 보강했다.
첫째, 능력 목록에 보호 검사 시점 둘(`execution.protection_checked_from_bar_after_fill`,
`execution.simultaneous_stop_and_target`)을 넣고 목표·강제청산이 체결 봉에서 건너뛰어지는 시험을
더했다(커밋 84d081b). 둘째, 절차 `author-strategy`에 프로필 값 기록, 플랫폼 고정 규칙 기록, 출처
문장 위치 인용, 선언 범위 제한, 보호 값의 `default_settings` 선언 규칙을 더했다(2d16374). 셋째,
전략이 정책 설정의 기본값을 선언하는 자리 `MoneyManagementSupport.default_settings`를 설계
(`docs/fullspec/policy_default_settings_and_record_rules_design.md`, Codex 설계 검토 두 번)하고
구현했다(d376163). 해석 순서는 사용자 값, 전략 선언, 정책 기본값이며 실행 설정 검증기와
`create_runtime`이 같은 규칙을 적용한다. Evidence 판 1.11.0과 해석 판 1.2.0으로 올렸고, 화면 기본값과
`facts declaration`·`catalog_precheck`가 선언을 다룬다. Donchian과 MACD에 원문 값을 선언했다(0093d04).
세 봉 전략은 Agent 산출물이라 손대지 않았다. 규범 9.1절 공통 시험(z8nrz7e3k1)은 아직 남아 있다.

**전략 선정.** Secuora 목록에서 Bollinger 밴드 되돌림(`docs/samples_for_strategy_agent/06.Bollinger_Band_Bounce.md`)을
골랐다. 하단 밴드에 닿으면 롱, 상단 밴드에 닿으면 숏, 20기간 2 표준편차, 1.5×ATR 손절, 1.5R 목표,
1시간봉이다. 다섯 번째와 달리 등록된 series(`bollinger_bands:multiplier=2,period=20@1h`)를 읽어야
하므로 series 선언과 현재 봉 값 비교가 시험되고, 출처가 한 문장뿐이라 "touch"의 정의, ATR 기간,
재진입이 비어 있어 새 절차 규칙(프로필 값, 플랫폼 규칙, 문장 위치, `default_settings`)이 모두 쓰일
자리가 있다. 세 번째 전략(Bollinger + RSI, 중간 밴드 청산)과는 규칙이 다르다.

**실행 규칙.** 다섯 번째 회차와 같다. 입력 문서는 출처 원문만 인용했고, sub-agent는 절차의 새 규칙까지
따르며 산출물은 제가 손대지 않는다.

**sub-agent의 산출물.** 전략 모듈 `services/trading-plugins/trading_plugins/strategies/bollinger_band_bounce.py`
(식별자 `bollinger-band-bounce`, `Bollinger Bands period=20, multiplier=2.0` 선언, `min_history` 1, `1h` 하나,
manual만 지원, `default_settings` = manual {`atr_stop_multiple` 1.5, `reward_risk` 1.5}), 단위 시험
`services/trading-plugins/tests/test_bollinger_band_bounce.py`(18개 함수, 25건), Engine 시험
`services/backtest-service/tests/test_bollinger_band_bounce_engine.py`(4개), 등록 SQL
`init-scripts/signal-service/20260923/07-register-bollinger-band-bounce.sql`과 include 한 줄, 배포 목록 수를
고정한 기존 시험 둘의 갱신, 입력 문서에 덧붙인 5절(규칙의 빈 값 9항목, 프로필 값 열두 필드와 뒷받침,
플랫폼이 고정한 규칙 8항목과 능력 id)과 6절(차이 기록표 20행). 저는 이 파일들을 한 글자도 고치지
않았다. 새 절차 규칙 넷이 모두 쓰였다. 출처 문장의 위치를 절마다 적고 연구 공통 문장을 구분했고,
프로필 값마다 원문의 결과가 뒷받침하는지 아닌지를 적었으며(예: `expected_payoff` (0.5, 1.5)는 4절의
Profit Factor와 승률에서 역산한 0.53~1.26을 감싼다), 플랫폼 규칙을 능력 id로 가리켰고, 원문의 1.5×ATR과
1.5R을 `default_settings`로 선언해 화면의 처음 값이 그 값으로 채워졌다.

**sub-agent의 QA 보고.** 첫 실행에서 넷이 실패했고 모두 자기 시험 코드의 문제였다(4시간봉 Candle의
`close_time` 계산, 100자 넘는 줄, 형식, mypy 형 오류 둘). 한 번의 수정으로 고쳤고 두 번째 실행부터
전부 통과했다. 전략 코드는 한 번도 고치지 않았다. 변이 아홉(등호 제거 둘, 밴드 폭 0 분기 제거, spot 숏
거부 제거, `reward_risk` 기본값 변경, `min_history` 변경, 사유 바꿔치기, 보유 중 보류 제거, 중심선 읽기)이
모두 시험에 잡혔다고 보고했다.

**제가 다시 돌린 QA.** 루트 pytest 2229 passed(54 skipped), ruff와 형식 검사 통과, trading-plugins·
backtest-service·web-api의 mypy 통과. 첫 실행에서 모두 통과했다.

**화면 실행.** 등록 SQL을 dev signal_db에 적용하고 web-api를 다시 띄우자 전략이 목록에 나타났고, 자금관리
칸의 처음 값이 **전략 선언대로 손익비 1.5, ATR 손절 배수 1.5**로 채워져 있었다(회차 사이에 만든 자리가
화면까지 닿은 것을 처음 확인). 출처와 같은 기간(2025-06-01 00:00부터 2026-06-01 00:00 UTC), BTC/USDT 선물
1시간봉, 자본 10,000, 위험 1%, 수수료 편도 0.05%, slippage 0, funding 대체율 0으로 돌렸다. 실행
`BT_20260925_001552_bt-bollinger-band-bounce`는 83초 만에 EVALUATED로 끝났고 무결성 검사 여섯 항목이
모두 통과했으며, Evidence의 `money_management_json`에 `declared_by_strategy` {1.5, 1.5}와 해석 판 1.2.0이
기록됐다.

| 지표 | 플랫폼 실행 | 출처(BTC) |
|---|---|---|
| 거래 수 | 509 (롱 251, 숏 258) | 773 |
| 승률 | 41.1% | 39.5% |
| Profit factor | 0.823 | 0.79 |
| 최대 낙폭 | 46.5% | 73.3% |
| 순손익 | −42.7% | −70.3% |

거래 수가 출처보다 적은 것은 Agent가 "touch"를 종가로 읽었기 때문이며, 기록표가 "저가 읽기보다 진입이
적은 쪽"이라고 미리 적은 그대로다. 검산은 저가·고가가 밴드를 찔렀으나 종가가 안으로 돌아온 봉이 546개
있었고 그중 진입이 0건임을 확인했다. 출처의 "touch"가 저가·고가 기준이면 이 봉들이 진입에 더해진다.
이것은 원문이 비워 둔 값이며 Agent가 정하고 기록한 것이다.

**독립 검산(`verify-strategy` 절차, 별도 sub-agent).** 다섯 항목 모두 통과했다. Bollinger 밴드와 ATR(14)의
스냅샷 8,760개씩이 표준대로 재계산한 값과 일치했고(밴드 상대 오차 4e-12, ATR 2e-13), 8,760봉의 판단
전부가 문서 규칙과 일치했으며(롱 251건 모두 종가 ≤ 하단, 숏 258건 모두 종가 ≥ 상단, 밴드 안 3,749봉과
보유 중 598봉에서 진입 0건), 509건 전부의 진입가·수수료·보호가격·손익·R 배수·funding 정산 620건이 정의와
맞고 순손익 합이 최종 자본과 같다. 판단 시각은 모두 판단 봉 마감이고 체결은 다음 봉 시가다. 클래스,
등록 행, Evidence의 `declared_by_strategy`가 모두 일치한다. 결정성 부검사는 선행 실행이 없어 못 했다.
검산이 남긴 관찰 하나는 재진입 문구다. 5.1절의 "손절이나 목표로 나온 뒤 다음 봉의 종가"는 실제로는
"청산이 일어난 봉의 종가"(254건이 그 봉 마감에서 재진입)이므로 문구를 그렇게 못 박는 편이 낫다.

**Codex 검토.** 코드 리뷰는 아직 돌리지 않았고 충실도 검토는 Blocking 둘과 Should-fix 다섯, Nit 하나를
냈다. 제가 저장소와 대조한 판정은 다음과 같다.

| 지적 | 내용 | 판정과 소유 |
|---|---|---|
| Blocking 1 | 빈 값 다섯(touch 가격, ATR 기간, 체결 시점, 손절 기준, 재진입)을 묻지 않고 정했다 | 다섯 번째 회차와 같다. 이 회차의 실행 규칙이 시킨 것이고 기록은 빠짐없다. 실제 서비스에서는 절차 5단계대로 묻는다 |
| Blocking 2 | 출처는 네 시장·spot인데 전략은 모든 종목과 두 시장을 받고 spot 숏만 보류하므로 출처보다 넓은 전략을 광고한다 | 맞는 관찰이나 전략이 시장 종류와 종목 범위를 선언할 자리가 플랫폼에 없다(7장 17번, ClickUp z8nrz7e41h, 지금은 GitHub #71). Agent는 기록표에 실행 단위와 자료 원천의 차이로 적었다 |
| Should-fix 3 | "20-period / 2 SD"와 "1.5x ATR stop" 행이 정의(계산 가격·표준편차, ATR 기간·기준)를 채웠는데 "차이 없음"으로 분류됐다 | 맞다. 행의 근거 칸에는 채운 사실이 적혀 있으나 분류가 "빈 값을 정함"이어야 한다. Agent의 기록 분류 결함 |
| Should-fix 4 | Engine 시험이 출처의 기간·자료를 쓰지 않는다 | 받아들이지 않는다. 기록표의 "차이 없음"은 재현 실행의 설정을 말하며, 그 실행은 화면에서 출처와 같은 기간으로 돌렸다. Engine 시험은 구조 시험이다 |
| Should-fix 5 | `tail_shape` "symmetric"의 근거(손실 1R, 이익 1.5R)는 대칭이 아니다 | 맞다. 기록은 뒷받침 없음으로 표시했으나 붙인 이유가 틀렸다. Agent의 기록 결함(경미) |
| Should-fix 6 | Engine 시험의 배포 행 픽스처가 선언 필드를 비워 등록 대조를 하지 못한다 | 맞다. 등록 대조는 단위 시험이 SQL을 읽어 한다. 시험 서술의 과장(경미) |
| Should-fix 7 | 규범 9.1절의 정책 독립성 시험이 없고 4시간봉으로 클래스를 직접 부르는 시험이 있다 | 9.1절 공통 시험 부재는 7장 16번(z8nrz7e3k1). 4시간봉 시험은 키 생성 규칙의 시험이며 광고가 아니다 |
| Nit 8 | "이번 봉의 series 값만 온다"를 `run.strategy_inputs`로 가리켰는데 그 항목은 입력 키 여섯을 말할 뿐이다 | 맞다. 이력 깊이를 말하는 능력 항목(`series.history_depth`)이 아직 없어 가장 가까운 항목을 인용했다. 승인된 설계 changeset 1이 넣는다(7장 18번) |

**회차 판정.** Agent의 두 책임은 이 회차에서도 제 개입 없이 충족됐다. 코드는 첫 QA에서 통과했고
등록·화면·실행·무결성이 모두 통과했으며, 독립 검산이 판단 8,760개와 거래 509건 전부를 원문 규칙과 표준
정의로 확인했다. 다섯 번째 회차에서 남긴 기록 결함 셋(spot 단정, 프로필 값 미기록, 플랫폼 규칙 미기록)은
절차 규칙을 더한 뒤 이 회차에서 모두 사라졌고, 원문의 보호 값은 선언으로 배포에 실려 화면과 실행에
닿았다. 남은 것은 기록의 분류·문구 결함 셋(부분 채움 행의 분류, `tail_shape` 근거, 재진입 문구)과 플랫폼
갭 둘(시장·종목 범위 선언 자리, `series.history_depth` 능력 항목)이며, 코드 결함은 없다.


### 5.9 일곱째 전략: 검증 층 위의 확인 회차, 구현 불가 보고로 끝난 회차 (2026-09-28)

**목적과 입력.** 지난 스프린트에 세운 도구(초안 생성기, 배포 전 검사 명령 아홉 단계, 차이 기록표 규칙,
공통 규범 검사 두 층, `verify-strategy`의 행별 확인)가 실제 회차에서 닫히는지 보려고 일곱째 회차를
돌렸다(OBJECTIVE 2026-09-28판). 입력은 사용자가 준 글, 가브리엘 레이바의 "오렌지 매매 지표(Orange
Web3)"를 쓰는 5분봉 밴드 돌파·리테스트 시스템이며, 문서 07(`docs/samples_for_strategy_agent/07.Orange_Web3_Band_Retest.md`)의
1절부터 5절에 그대로 옮겼다(scratchpad 원문과 diff 없음, 커밋 847cce8). 회차 규칙은 다섯째·여섯째와
같다. sub-agent는 질문 없이 진행하고 git·데이터베이스 쓰기·서비스 조작을 하지 않으며, 저는 그 산출물을
한 글자도 고치지 않는다.

**Agent의 결과.** 전략을 만들지 않고 "전체도 일부도 만들 수 없음"을 보고했다(커밋 a8b4c8b, 문서 07의
6절과 7절, Agent가 쓴 그대로). 갈래는 셋이다. 재료 부재는 중앙 추세선(색상 상태 포함), 두 단계 편차 밴드
네 줄, 연동형 RSI 게이지로, registry에 없고 계산식이 원문에 없다(`series.sources`,
`series.registration_unit`, `registry.name_does_not_fix_definition`). 능력 부재는 분할 청산(`exit.partial`),
돌파 뒤 리테스트(`series.history_depth`), 의사코드의 `partial_tp_done` 상태(`run.strategy_inputs`), 중앙
추세선 가격의 손절(`money_management.volatility_inputs_per_policy`)이다. 빈 값은 22항목이다. 기록표는
34행이고 승인이 필요한 종류 20행(능력 부재로 강제됨 19, 근사함 1)에 "승인 대기(지시에 따라 진행)"를
적었다. `author_check`는 모듈이 없으므로 1단계 discovery 실패와 2단계부터 9단계 "stage-not-run"으로
끝났고, 그것이 올바른 결과다. 저장소 루트 pytest는 2,538 통과였다.

**제 확인.** 등록 목록을 직접 대조하니 Agent의 주장이 맞았다. Bollinger Bands는 기간 20·배수 2.0 한
조합, RSI는 14, Keltner Channel과 Acceleration Bands는 한 쌍, 선형회귀 채널 지표는 없다. Codex 충실도
검토(`gpt-5.6-terra`)는 Blocking 0이었다. Major 하나는 "일부도 만들 수 없다"가 지나치게 단정적이며,
skill 4장이 요구하는 부분 답(등록된 Bollinger 20/2.0과 RSI 14로 중앙선·색상·문턱의 정의를 사람이 정하고,
리테스트를 빼거나 근사하고, 분할 청산 대신 정책의 전량 청산을 쓰는 승인 필요 근사안)을 별도 범위로
제시했어야 한다는 것이다. 지표를 대신 쓰지 않은 판단 자체는 규범 4.7절대로 옳다고 봤다. Minor 하나는
5분봉이 확정 1분봉의 재집계로 가능한데 능력 목록이 그 사실을 적지 않는다는 것이고, 기록표의 원문 인용과
능력 id 인용은 모두 맞다고 봤다.

**개입 여부.** 없다. 제가 쓴 전략 관련 문서는 07의 1절부터 5절(원문 그대로)뿐이고, Agent의 6절·7절은
그대로 커밋했다. Codex가 지적한 단정적 결론도 문서를 고치지 않고 이 절과 절차 보완으로 남긴다.

**도구가 잡은 것과 잡지 못한 것.** 이번 회차는 초안 생성기와 배포 전 검사 명령에 이르지 못했다. 막힘이
재료 부재 판정에서 났고 그 판정은 절차(skill 3장)와 사실 조회(`facts series`, `facts capabilities`)가
맡았기 때문이다. 도구가 그 판정을 프로그램으로 잡는 자리는 둘이다. 초안 생성기는 입력의 series마다
registry 해석을 파일을 쓰기 전에 요구하므로(`ScaffoldSpec.validate_against_the_platform`), Agent가
오렌지 지표를 series로 선언해 초안을 만들려 했다면 그 자리에서 거부됐을 것이다. `author_check` 2단계는
전략 파일이 있어야 돈다. 등록된 이름의 정의가 원문과 다르다는 판정(`registry.name_does_not_fix_definition`)
만은 어느 도구도 잡지 않으며 사람이 읽는 절차가 한다. 회차가 드러낸 빈자리는 넷이다. 첫째, 능력 목록이 실행 timeframe의 자료
가능 여부를 말하지 않아 Agent가 5분봉을 "확인하지 않음"으로 남겼다. `candles.resampled_timeframes`
항목(값은 timeframe 형식, 확정 1분봉을 다시 묶어 어떤 분 단위 timeframe이든 만든다)과 그것을 증명하는
시험(`test_any_whole_minute_timeframe_is_built_from_1m_rows`)을 더했다. 둘째, 규범 6.6절의 종류 여섯에
"등록되지 않은 지표 때문에 아예 표현하지 못함"이 없어 Agent가 "능력 부재로 강제됨"에 "재료 부재"를 덧붙여
적어야 했다. 일곱째 종류 "재료 부재"를 규범과 skill과 설계에 더했다. 셋째, skill 4장의 부분 답 규칙이
"만들 수 없을 때도 승인 필요 근사안을 별도 범위로 적는다"를 명시하지 않아 Codex의 Major가 났다. 그 문장을
skill에 더했다. 넷째, `facts series`는 이름과 고정 정의를 나열만 하므로 "두 단계 밴드"나 "회귀 채널"의
유무를 개념으로 찾을 길이 없다는 것과, 종목별 자료 유무는 재고라 능력 목록이 말하지 않는다는 것은
도구 개선 항목으로 올렸다(ClickUp z8nrz7e6hb, 지금은 GitHub #74. 그 항목은 개념·계열 검색만 다루고 종목별
자료 유무 확인은 데이터 조회 도구의 일로 범위 밖에 둔다). 능력 목록에 없는 제약은 첫째 하나였다.

**승인이 필요한 것.** 전략이 만들어지지 않았으므로 20행의 승인은 실제로는 두 결정으로 모인다. 오렌지
지표 셋의 정의를 어디서 얻어 등록할지(재료 부재의 해소, 플랫폼 작업), 그리고 그때까지 Codex가 말한 승인
필요 근사안을 별도 전략 작업으로 진행할지다. 둘 다 사용자가 정한다.

**회차의 판정.** Agent는 제 개입 없이 회차를 끝냈고, 결과는 OBJECTIVE 완료 조건의 (b) "정확한 막힘
보고"에 해당한다. 절차와 도구가 재료 부재 앞에서 어떻게 멈추는지, 그리고 능력 목록·규범·skill의 빈자리
셋이 어디인지가 이 회차의 산출물이다.

### 5.10 여덟째 전략: 볼린저 밴드 돌파(50, 1σ, 4h), 작성 Agent를 네 번 돌리고 아홉 번 실행한 회차 (2026-12-17 ~ 2026-12-20)

이 절은 이 저장소와 개발 데이터베이스에서 확인한 사실만 적는다. 수익성에 대한 결론은 쓰지 않는다. 결과는
BTC, ETH, SOL, XRP 네 종목(USDT 무기한 선물)과 2022-01-01부터 2024-12-31까지, 2025-01-01부터
2026-12-03까지 두 기간에서 본 것이고, 다른 종목이나 기간으로 넓혀 말하지 않는다.

**목적과 입력.** 이슈 #69의 여덟째 회차다. 수익이 아니라 글 한 편에서 실행 가능한 전략까지 절차와 도구가
닫히는지 보는 것이 목적이다. 입력은 문서 08(`docs/samples_for_strategy_agent/08.Bollinger_Band_Breakout_4h.md`,
볼린저 밴드 돌파, 기간 50, 1σ, 4시간봉)이다. 문서의 1절부터 5절은 승인된 원문과 같다(sha256
`4f129c9c13ca4ed9ab33e370f49223083bbe88ac3acf859acad7406c4f95598a`, 커밋 e9d0488과 앞부분이 같다). 6절과 7절은
작성 Agent가 썼고 저는 한 글자도 고치지 않았다. 마지막 산출물(커밋 68eff63)과 지금 브랜치의 Agent 산출물은
차이가 없다(`git diff`가 비어 있음).

**작성 Agent를 몇 번 돌렸고 각각 무엇 때문이었나.** 새 general-purpose Agent(Opus 5.5, effort high, `author-strategy`
절차)를 네 번 돌렸다. 산출물은 네 커밋이다.

| 회차 | 커밋 | 돌린 까닭 | 이어진 Codex 충실도 검토 |
|---|---|---|---|
| 1 | 86fe3c4 | 첫 회차. `author_check` 6단계(합성 실행)가 1시간봉으로 고정돼 4시간봉 전략을 돌리지 못해 실패했다. | 받지 않았다. 6단계가 막혀 있었다. |
| 2 | 06d2fe5 | 합성 실행이 선언한 시간대로 돌게 고친 뒤 그 지적만 주고 다시 돌렸다. | Blocking 2 |
| 3 | cc40e47 | 위 검토의 지적 둘을 고치게 했다. | Blocking 5 |
| 4 | 68eff63 | 사용자가 한 번만 더 돌리라고 정했다(2026-12-17). 위 검토의 지적 다섯을 고치게 했고, 승인된 다섯 행에 승인 문구를 적었다. | Blocking 0 |

**6단계의 1시간봉 고정이 드러난 경위.** 회차 1에서 `author_check`의 6단계(`synthetic_dry_run.py`)가 모든
전략을 1시간봉으로 돌렸다. Agent는 전략이 4시간봉만 지원한다고 선언한 채 1시간봉으로 선언을 바꿔 통과시키지
않고, 6단계가 실패한다는 사실과 원인을 보고했다. 사용자가 합성 실행이 선언한 시간대로 돌게 고치는 쪽(선택지 A)을
2026-12-17에 정했고, HARNESS의 2단계부터 7단계를 따라 고쳤다(설계 `docs/design-issue-69-dry-run-declared-timeframe.md`,
인수 시험 `docs/acceptance-issue-69.md`). 기존 일곱 전략의 1시간봉 결과와 Evidence 해시는 그대로다(시험이
확인했다).

**관리자의 지시 잘못.** 처음 지시서가 `services/core-lib/core_lib/capabilities.py`를 Agent의 파일 범위에서 뺐다.
`author-strategy` 절차는 능력 목록에 없는 규칙을 같은 changeset에서 항목으로 더하라고 한다. 둘이 어긋났고, 이것은
지시를 낸 쪽의 잘못이다. Agent는 범위를 지켜 항목을 더하지 않고 빠진 규칙을 보고했다. 항목은 제가 플랫폼 변경으로
더했다. 사용자가 처음 정한 셋은 보호 가격을 판단 봉 종가에 두기, funding을 UTC 00·08·16시 경계에서만 정산하고 측정값이
없으면 대체값을 쓰기, 데이터 끝과 데이터 공백에서 마지막 종가로 닫기다(체결 봉의 손절 검사를 건너뛰는 규칙은 목록에 이미
있었다). 넷째는 사용자가 이어서 정한 것으로, 지표 시리즈를 가장 긴 warm-up 요구 길이로만 데운다는 항목이다. 이름은 `money_management.protection_anchored_at_decision_price`,
`costs.funding_settlement`, `exit.forced_close_at_last_close`, `series.warmup_is_the_longest_requirement`다.

**scaffold가 만든 `analyze`의 `read_inputs`가 공통 규범 검사의 열거 검사에 걸린 것.** Agent가 보고했다.
scaffold(`services/trading-plugins/trading_plugins/scaffold.py`)가 만드는 `analyze`는 첫 줄에서
`self.read_inputs(market_data)`를 부르고, `StrategyBase.read_inputs`(`services/core-lib/core_lib/strategy/base.py`)는
`indicators` 매핑을 열거한다. 공통 규범 시험(`services/trading-plugins/tests/test_strategy_contract_suite.py`)의 열거
검사(`AccessTracer`)가 이것을 막는다. 이번에는 고치지 않았다. 재현 명령과 결과는 아래다.

```
cd services/trading-plugins && ../../.venv/bin/python <scratch>/repro_read_inputs.py
```

스크립트는 `AccessTracer({"Bollinger Breakout(50,1.0)": 1.0})`를 `indicators`로 넣은 `market_data`를
`StrategyBase.read_inputs`에 넘기고 `tracer.enumerated`를 본다. 결과는 `enumerated = True`이고, 시험의 검사문
`assert not tracer.enumerated, "<클래스> enumerated the series mapping instead of reading declared keys"`가
`AssertionError`로 실패한다. scaffold 본문을 그대로 둔 전략은 이 검사에서 실패한다. Agent는 입력을 읽는 코드를
따로 썼다.

**승인 행.** 승인이 필요한 행은 다섯이다. 보호 가격의 기준점(손절가는 진입가가 아니라 판단 봉 종가), 체결 봉의
손절 검사, funding 정산, 손절 봉 마감과 데이터 끝의 funding 경계(ROW A), 지표 warm-up 51봉(ROW B). 사용자가
2026-12-17에 모두 이 회차에 한해 승인했고, 플랫폼 동작은 바꾸지 않았다. 문서 7절과 모듈 docstring에
"승인: 2026-12-17, 사용자"가 적혀 있고 검산이 다섯 행에서 이 문구를 확인했다(승인 사실 자체는 저장소 밖
일이라 검산이 확인하지 못했다). 손절가의 기준점을 바꿀지는 기존 이슈 #93에서 다룬다.

**Codex 판정(회차별 Blocking 수, 출력의 마지막 줄 그대로).**

| 검토 | 회차별 Blocking 수 |
|---|---|
| 합성 실행 변경의 설계 검토(`gpt-6.2-sol`) | 첫 판 9와 10(같은 시각에 끝난 두 출력 파일의 값. 설계서는 9로 기록), 이후 4, 2, 2, 0 |
| 같은 변경의 코드 리뷰 | 3, 1, 0 |
| warm-up 능력 항목의 설계 검토 | 6, 2, 1, 0 |
| warm-up 능력 항목의 코드 확인 | 0 |
| 전략의 충실도와 코드 리뷰(xhigh) | Agent 산출물 2회차 뒤 2, 3회차 뒤 5, 4회차 뒤 0 |
| main(#104) 병합 확인 | 0 |

main(#106) 병합은 충돌이 `.claude/OBJECTIVE.md` 하나뿐이라 지시에 따라 Codex 확인을 하지 않았다.

**도구가 잡은 것과 잡지 못한 것.** 잡은 것: 합성 실행의 시간대 고정(`author_check` 6단계가 4시간봉 전략에서 실패),
능력 목록에 없는 규칙 넷(Agent가 보고), scaffold의 `read_inputs`(Agent가 공통 규범 시험으로 확인), 체결가 기록과
slippage 검사의 불일치(Agent가 보고). 마지막 것은 이 회차의 시험이 드러냈고 #104(PR #105)에서 고쳤다. 원인은
기록과 검사가 서로 다르게 반올림한 것이다. 인수 시험에서는 합성 실행 변경의 파괴 30건 가운데 29건을 시험이
잡았고 한 건(M28c)은 기준값 대조의 알려진 한계로 잡지 못했다. warm-up 항목의 파괴 12건 가운데 10건을 잡았고
M37c는 알려진 한계로 못 잡았으며 M33은 파괴 자체가 유효하지 않았다(`docs/acceptance-issue-69.md`). 잡지 못한 것: 표본 외
기간의 데이터베이스 잠금 한도 초과는 어떤 시험도 잡지 못했고 실제 실행에서 처음 드러났다(아래 "실행"의 실패 기록).
화면의 실행 버튼이 종료일이 데이터가 있는 마지막 날이면 막히는 결함도 시험에서는 드러나지 않았다.

**제가 한 개입.** Agent 산출물(전략 모듈, 시험, 등록 SQL, 문서 6절과 7절)은 고치지 않았다. 제가 쓴 것은 문서 08의
1절부터 5절(원문 그대로), 플랫폼 변경(합성 실행, 능력 목록 항목 넷, 그 설계와 시험과 인수 기록), main 병합 두 번
(54f86cf와 f5c0d82, 충돌은 `.claude/OBJECTIVE.md`와 `test_engine_and_harness.py`뿐이고 후자는 양쪽 시험을 모두 남겼으며
시험 함수 242개, 기준 220개에서 빠진 것과 겹친 것이 없다), `_BASELINE_1H_RESULTS`의 "1.13.0" 키(main 54f86cf의 코드로 잰
값, "1.12.0"은 그대로)다.

**QA(합친 코드, f5c0d82 병합 뒤).** 저장소 루트 pytest `services -q`는 2,925 통과, 65 건너뜀이다. `scripts/research/tests`는
77 통과다. `ruff check`와 `ruff format --check`는 깨끗하고, mypy는 core-lib, backtest-service, trading-plugins,
web-api, signal-service에서 모두 통과했다. `apps/web`의 `npm test`는 139 통과, `npm run typecheck`는 통과다.
`python -m backtest_service.author_check bollinger-band-breakout`은 9단계 모두 passed이고 9단계(통합 시험)까지
돌았다. 모두 종료 코드 0이다.

**실행(아홉 번).** 등록 SQL(`init-scripts/signal-service/20261216/01-register-bollinger-band-breakout.sql`)을 개발
`signal_db`에 적용해 `strategy_registry`가 7행에서 8행이 됐다. 실행 조건은 모든 실행이 같다. 4시간봉, 자본 10,000,
거래당 위험 1%, 편도 수수료 0.05%, 진입 slippage 0.05%, 청산 slippage 0.01%, 실측 funding(없으면 0.0001),
정책 `signal-exit-atr`(atr_period 14, atr_stop_multiple 2, leverage_cap 5). 결과를 보고 파라미터, 종목, 기간을
바꾸지 않았다. 앞 다섯 개(2026-12-17)는 화면에서 시작했고 표본 외 네 개(2026-12-20)는 화면의 실행 버튼이 막혀
`POST /api/v1/runs`로 같은 본문을 보냈다(아래 참고). 모든 실행의 `integrity_status`는 passed이고
`data_gap_exit_count`는 0이다.

| 행 | 종목 | 기간 | 거래 수 | 최종 평가액 | Evidence 해시 |
|---|---|---|---|---|---|
| 1 | BTC | 표본 내 | 165 | 11407.11007866 | 51c41fa4715bf13b5fda722e0baf565ff45ab6fb895cb9aed8b55505f84b15a8 |
| 2 | ETH | 표본 내 | 162 | 11972.82244946 | ca9cc72ee5a3c7c2800ca0c6e540035f306a6ed3e2a141eb971a8bb7d0de7485 |
| 3 | SOL | 표본 내 | 144 | 18237.39981985 | 1b8d671aa805c2b1130761e3abfbdfcdc0a43994ae1c7a02af9482bf0f861152 |
| 4 | XRP | 표본 내 | 173 | 16910.65065288 | 24106262e6f2d2658229669aaa1fbd4b8a47d5892a0b6aeb799d777a9bccabad |
| 5 | BTC 반복 | 표본 내 | 165 | 11407.11007866 | 51c41fa4715bf13b5fda722e0baf565ff45ab6fb895cb9aed8b55505f84b15a8 |
| 6 | BTC | 표본 외 | 120 | 8742.26549804 | b60bc6f0774a11c4c389c748387a3134d6cfe6ef3ef1d96afa4730718d4a7dfe |
| 7 | ETH | 표본 외 | 112 | 10618.14564849 | 2486cf4b86d5386811827f0386d917067b97c6b7ac647f6614823c47444ee160 |
| 8 | SOL | 표본 외 | 107 | 10094.23554915 | c5e2f435768f2e7e1460f2543ebe759e7d687f2065c9b59d4573b7e43ace7919 |
| 9 | XRP | 표본 외 | 110 | 11714.17044028 | 8a6824aee378c5070973cc0295ea854afb84aed6b334d54c52c005b4c31f03ea |

행 5는 행 1과 같은 설정을 다시 돌린 것이고 Evidence 해시와 최종 평가액이 같다(같은 설정의 반복이 같은 결과).
표본 외 기간은 2025-01-01부터 2026-12-04 00:00(UTC)까지이고 마지막 봉은 2026-12-03 20:00에 열린 봉이다. 행 1부터 4의
해시는 병합한 코드(f5c0d82)에서 데이터베이스에 쓰지 않고 `runner._engine`과 메모리 catalog로 다시 돌려 저장된
해시와 같음을 확인했다. 행 6의 해시는 관리자가 #106 병합 전에 쓰지 않고 돌려 본 값(b60bc6f0...)과 같다.

**지원 대상 제외 기준(#104).** 실행에 쓴 4시간봉의 저가 최솟값은 아래이고 모두 0.001 USDT보다 크다. 기준은 1분봉 저가의
최솟값이고 4시간봉 저가의 최솟값은 1분봉 저가의 최솟값 이상이라 이 표는 1분봉 값을 직접 본 것이 아니다. 가격이 0.001보다
훨씬 위라 결론은 같다고 판단하지만, 1분봉 값을 확인한 것은 아니다. `ohlcv_futures` 전체 집계는 하지 않았고 종목과 구간을 지정해 읽었다. 체결 하나의 최대
수량(Evidence `EXECUTION.quantity`를 1e-8 단위로 환산)은 모두 67,108,864개보다 훨씬 작다.

| 종목 | 표본 내 저가 최솟값 | 표본 외 저가 최솟값 | 표본 내 최대 수량 | 표본 외 최대 수량 |
|---|---|---|---|---|
| BTC | 15443.2 | 50818.9 | 0.51829837 | 0.09695678 |
| ETH | 878.04 | 1384.0 | 4.55169262 | 3.05669162 |
| SOL | 7.777 | 60.03 | 324.59492293 | 87.23389453 |
| XRP | 0.2868 | 0.8354 | 13608.96475256 | 4672.36141793 |

**표본 외 BTC 실행의 실패와 #106.** 2026-12-17에 표본 외 BTC 실행을 API로 보내자 실패했다(`out of shared memory`,
`max_locks_per_transaction`을 올리라는 PostgreSQL 오류). 카탈로그에 행이 남지 않았다. 처음에 저는 같은 시각에 돈
화면의 coverage 조회와 겹쳐 잠금이 모자랐다고 추정했는데, 확인 결과 **틀렸다**. coverage 조회는
`ohlcv_futures`의 chunk를 읽지 않고 종목당 한 행인 `ohlcv_futures_inventory`만 읽는다. 관리자가 화면 없이 다른 조회가 없는 상태에서 DB에
쓰지 않고 돌려도 첫 캔들 조회에서 같은 오류가 남을 확인했다. 실제 원인은 `runner.py`의 `_engine`이 시계를 만들려고 부른 `feed.candles(symbol, timeframe, config.end)`가 시작 시각
조건 없이(`_CANDLES_SQL`) 2021-07-01부터 종료 시각까지 하루 단위 chunk를 모두 잠근 것이다. 관리자가 잰 값으로 chunk 하나에
잠금이 약 8개이고 약 12,700개에서 실패한다. 표본 외는 chunk가 1,982개라 넘고, 표본 내는 1,280개라 넘지 않는다. 사용자가
고치기로 정했고 #106(PR #107, main f5c0d82)이 1분봉 조회를 7일 이하 구간으로 나누고 시계 조회에 `config.start` 하한을
두었다. 고친 뒤 표본 내 네 종목의 해시는 그대로이고(위), 표본 외 BTC가 passed로 끝났다(조회 하나의 잠금 최댓값은 관리자가
잰 값으로 61). 이 실패 기록은 지우지 않고 남긴다. 화면의 실행 버튼은 종료 시각이 마지막 1분봉의 시작 시각보다 늦으면
막힌다(`run-management-page.tsx`). 표본 외 종료 시각이 데이터의 마지막 1분봉(2026-12-03 23:59) 한 분 뒤라 버튼이 막혔다.
별도 결함이고 이 브랜치에서 고치지 않았다.

**연구 거래와의 비교(조합 `4h-A-50-G1-D1-X3`, `docs/research/orange-trades-is-4h.tsv.gz`, `orange-trades-oos-4h.tsv.gz`).**
방향, 진입 시각, 청산 시각만 견줬다(수량, 손익, 레버리지는 견주지 않았다. 우리 시각은 봉 시작 1밀리초 뒤라 밀리초를 버려
견줬다). 행 5(반복)는 뺐다.

| 구분 | 표본 내(연구 645, 우리 644) | 표본 외(연구 451, 우리 449) |
|---|---|---|
| 방향·진입·청산이 모두 같음 | 638 | 447 |
| 진입은 같고 청산 시각이 다름 | 4 | 2 |
| 연구에만 있음 | 3 | 2 |
| 우리에게만 있음 | 2 | 0 |

종목별로는 표본 내 BTC 연구 164·우리 165(같음 161), ETH 163·162(161), SOL 144·144(144), XRP 174·173(172)이고, 표본 외
BTC 120·120(119), ETH 113·112(111), SOL 107·107(107), XRP 111·110(110)이다.

원인으로 가르면 열세 건이 모두 둘로 설명된다. 설명되지 않는 차이는 없다.

| 원인 | 건수 | 내용 |
|---|---|---|
| 손절 검사를 시작하는 봉(승인 행) | 12 | 연구는 진입한 봉부터 손절을 검사하고, 이 구현은 체결한 다음 봉부터 검사한다(`execution.protection_checked_from_bar_after_fill`). 청산 시각이 다른 다섯 건(BTC 표본 내 2024-08-14, ETH 표본 내 2022-07-14, XRP 표본 내 2023-10-04, BTC 표본 외 2026-10-13, ETH 표본 외 2026-05-10)은 연구의 청산이 진입한 봉의 마감(진입 4시간 뒤)이다. 연구에만 있는 다섯 건(BTC 표본 내 2024-02-26 16:00 진입, ETH 표본 내 2023-06-30, XRP 표본 내 2023-08-29, ETH 표본 외 2025-01-19, XRP 표본 외 2026-04-27)은 모두 앞선 거래를 연구가 진입한 봉에서 손절하고 같은 시각에 반대 방향으로 다시 들어간 것이다. 우리는 그 시점에 앞선 거래를 들고 있어 같은 시각의 신호가 신호 청산이 됐고 진입하지 않았다(그 청산 시각은 연구의 손절 시각과 같다). 우리에게만 있는 두 건(BTC 표본 내 2024-03-03, 2024-03-06)은 위 BTC 건 때문에 우리가 무포지션이던 동안 생긴 진입이다(연구는 2024-02-26부터 3월 14일까지 그 포지션을 들고 있었다). 이 마지막 둘의 인과는 시각의 일치로 본 것이고 신호를 한 건씩 되짚지는 않았다. |
| 손절가의 기준점(승인 행) | 1 | BTC 표본 내 2024-09-17 16:00 진입의 연구 손절은 2024-09-18 12:00(연구 손절가 59367.94 = 진입 기준가 61111 − 손절 거리 1743.06)이고 우리는 16:00이다. 우리 손절가는 판단 봉 종가 61103 − 1743.06 = 59359.94이고 12:00 봉의 저가가 59360.1이라 닿지 않았다. |

연구 거래 가운데 진입한 봉에서 손절된 것(청산 시각이 진입 시각 4시간 뒤인 `STOP` `INTRABAR`)을 제가 직접 센 수는 표본 내
9건, 표본 외 7건이다. 관리자가 계산한 수와 같다. 그 열여섯 건 가운데 우리와 청산 시각이 다른 것은 위 다섯 건이고, 나머지
열한 건은 우리도 같은 시각에 청산했다.

**검산(`verify-strategy`, 새 general-purpose Agent, Sonnet 5.5, effort xhigh).** 기록표 아홉 행 모두 "확인됨"이다. 봉을
1분봉에서 4시간봉으로 직접 묶어 만든 것의 해시가 아홉 실행의 `SOURCE_DATA_SNAPSHOT`과 같고, 지표 시리즈와 판단과 체결가·
수수료·slippage·funding 정산·카탈로그 값을 문서의 규칙으로 따로 계산해 Evidence와 맞췄다(표본 내 BTC 165건 전부, 판단 6,576개
전부 일치. 행 5는 행 1과 22개 표 56,759행이 식별자와 시각을 빼고 같음). 문서 7절의 차이 기록표 38행도 행마다 판정을 적었다.
기록해 둘 발견은 다음과 같다. (1) 표 20행(체결 봉에서 손절을 검사하지 않음)의 영향이 표에 적힌 것보다 크다. 표본 내 BTC에서
문서대로면 손절됐을 거래가 신호 청산으로 닫히며 같은 봉의 반대 방향 진입이 사라졌고, 이것이 연구의 +14.57R 거래(위
비교의 BTC 2024-02-26 연구에만 있는 거래)를 놓친 일이다. 이것이 BTC 표본 내 평균 R이 문서의 0.2114보다 낮은 0.1145인
가장 큰 이유로 보인다(나머지 일곱 구간은 문서와 0.009R 안). (2) 21행(손절이 신호 청산보다 먼저)에는 표에 없는 예외가 열 건
있다. 이전 봉 마감에 정해 둔 신호 청산이 이미 손절가를 넘은 시가에서 체결되어 `SIGNAL_EXIT`과 보통 slippage로 기록된 것이다.
손절로 읽으면 slippage가 두 배라 합계 약 4.04 USDT가 달라진다. 플랫폼의 순서는 연구 계획 919행과 같고 코드 결함이 아니라
문서와 표의 서술이 비어 있는 것이다. (3) SOL과 XRP에서 진입 수량이 정책 요청 수량보다 작은 거래가 47, 86, 40, 51건 있다
(상대 차이 최대 4.4e-7). 일부는 수량 단위까지 재현하지 못했다. (4) RSI 필터는 어느 실행에서도 돌파를 막지 않아 그 분기는 구현
자체의 단위 시험으로만 보인다. (5) 행 3의 마지막 봉은 `DECISION`에 `skip`(`end_of_data`)으로 남고 `SIGNAL`에는 청산 신호가 있다.
포지션은 어느 쪽이든 같은 종가에서 닫혔다. 확인하지 못한 것: 사용자 승인 자체, Evidence 해시 알고리즘의 재계산, 연구 문서의 R
수치의 재현, 실행에서 일어나지 않은 경로(현물, `DATA_GAP`, 청산, 레버리지 한도 도달). 한계: 검산이 문서 해석과 구현 읽기를
한 세션이 했으므로 같은 해석을 공유했을 수 있고, 독립 관문은 교차 모델 코드 리뷰다.

**회차의 판정.** 절차와 도구는 글 한 편에서 아홉 번의 통과한 실행까지 닫혔다. 닫히는 동안 도구가 드러낸 빈자리는 합성 실행의
시간대 고정, 능력 목록의 규칙 넷, 기록과 검사의 반올림 불일치(#104), 데이터베이스 잠금 한도(#106), scaffold의 `read_inputs`(고치지
않음), 화면 실행 버튼의 종료일 조건(고치지 않음)이다. 이 회차의 결과로 전략의 수익성에 대해 말할 수 있는 것은 없다.

## 6. 하지 못한 것과 그 이유

- **작업 첫날에는 로컬 PostgreSQL이 내려가 있었다.** `localhost:5432` 연결이 거부됐고, Docker
  데몬도 떠 있지 않았으며, 프로젝트 설정이 Docker 명령을 거부한다(`permissions.deny`의
  `Bash(docker:*)`). 서비스를 띄우는 일은 절차가 권한을 묻도록 정한 자리이므로 하지 않았다. 이튿날
  사용자가 데이터베이스를 올린 뒤 등록 적용, 실데이터 백테스트, 화면 실행을 모두 마쳤다(4장 10·11번,
  5.2절, 5.5절).
- **다른 모델 계열의 코드 리뷰를 받지 못했다.** `mcp__codex-cli__review`를 한 번 불렀으나
  "The 'gpt-5.3-codex' model is not supported when using Codex with a ChatGPT account"로
  거부됐다(하네스 문서가 적어 둔 것과 같은 상태). Orca 워커 경로는 열지 않았다. 그러므로 push
  관문은 지나지 않았고 커밋은 브랜치에만 있다.
- **ClickUp 항목은 갱신하지 않았다.** 지시 범위 밖이다.

## 7. 플랫폼에 대한 발견

1. **능력 목록에 "전략은 이번 봉의 series 값만 받는다"가 없다.** 교차 규칙은 온라인 전략의
   대다수가 쓰는 표현인데, 지금은 `capabilities.py`를 읽어도 이것이 안 된다는 사실을 알 수 없다.
   `run.strategy_inputs`에 한 문장을 더하거나 별도 항목(예: `series.history_depth = 1`)을 두는 것이
   맞다. 이 갭 때문에 이번 전략 셋이 4장 1번의 결정을 필요로 했다.
2. **규범 5.3.1절의 예시 정책은 `requires_signal_exit`를 선언하지 않는다.** 규범 5.3.2절은
   목표가를 두지 않는 정책이 그것을 참으로 선언하라고 하는데, 예시 코드에는 없다. 발견 검사는
   base class의 기본값(거짓)도 bool이라 통과시키므로 예시를 그대로 배포하면 청산을 못 내는 전략과
   조합될 수 있다. 예시에 한 줄을 더해야 한다.
3. **`init-scripts/06-init-signal-registry.sql`이 자금관리 등록 표를 만들지 않았다.** 새
   프로비저닝에서는 표가 없어 발견된 정책 전부가 허용되는 상태로 떴다. 이번에 포함시켰다.
4. **`services/trading-plugins/pyproject.toml`에 `integration` 마커 등록이 빠져 있었다.** 패키지
   단독 실행이 수집 오류로 멈췄다. 이 브랜치의 첫 커밋으로 고쳤다.
5. **배포 목록을 고정한 시험이 다섯 파일에 있었다.** 전략이나 정책을 하나 더할 때마다 깨진다.
   이번에 고친 방식(이름으로 고르기)이 앞으로도 유지되어야 한다.
6. **정책을 배포하면 `apps/web/src/api/openapi.json`을 다시 생성해야 한다.** `test_openapi.py`가
   이것을 막아 주며, `npm run generate:api`가 그 일을 한다. 등록 절차 문서에 이 한 줄이 있어야 한다.
7. **Evidence 검산에 쓸 값의 단위.** 가격·수량·손익 열은 10^8 배 정수이고 `PORTFOLIO_PNL`의
   `total_equity`도 같다. 검산 절차 문서에는 이 사실이 없어 처음 한 번 헤맸다.
8. **규범 5.3.1절 예시의 정책 id `signal_exit_atr`는 등록 표에 들어가지 않는다.**
   `money_management_registry`의 `mode`는 `^[a-z0-9]+(-[a-z0-9]+)*$`(kebab-case)만 받는데
   예시 id에는 밑줄이 있다. 코드와 사전 점검은 이것을 잡지 못했고(둘 다 데이터베이스를
   모른다), 실제 데이터베이스에 적용할 때 검사 제약 위반으로 드러났다. 정책 id를
   `signal-exit-atr`로 바꾸고, 규범 5.3.1절의 예시 id와 6.4절의 규칙 문장을 함께 고쳤다. 사전
   점검(`catalog_precheck`)이 이 형식 규칙도 보게 하면 적용 전에 잡을 수 있다.
9. **규범 5.3.1절 예시 정책은 등록되지 않은 ATR 기간을 받고, 청산가가 손절보다 먼저 닿는 계획을
   거부하지 않는다(Codex 코드 리뷰, 2026-09-25).** 예시를 그대로 배포한 `signal-exit-atr`이
   `atr_period` 20 같은 값을 받아들이면 실행이 series 해석 단계에서야 실패했고, 가용 현금이 자본보다
   훨씬 적은 계좌에서는 높은 leverage로 청산가가 손절 안쪽에 놓이는 계획을 `liquidation_safe:
   True`로 기록했다. 또 파일로 배포된 정책의 설정 범위는 실행 설정 검증이 보지 않아 잘못된 값이
   제출 뒤에야 거부됐다. 정책이 생성 시점에 registry에 없는 ATR 조합을 거부하고 Turtle과 같은
   청산가 검사로 위험한 계획을 거부하게 고쳤으며, 실행 설정의 생성 모델이 검증 시점에 정책을
   실제로 만들어 `__post_init__`의 거부를 422로 내게 했다. 규범 예시도 같은 검사를 갖도록 고쳤다.
10. **체결 뒤에는 아무도 청산 안전성을 다시 보지 않는다(Codex 재검토, 2026-09-25).** 정책은 판단
    봉의 참조가로 청산가를 계산해 거부하지만, 체결은 다음 봉에서 다른 가격으로 일어나고 Engine은
    체결가로 청산가를 다시 계산해 저장하면서 손절은 계획 그대로 둔다. 5배 롱을 100에서 계획해
    손절 85로 통과한 뒤 110에 체결되면 청산가 88.44가 손절보다 먼저 닿는다. Turtle 정책도 같은
    구조라 정책이 아니라 실행 계층의 일이며, 이 브랜치 범위 밖으로 두고 ClickUp 항목으로 남겼다(z8nrz7e3k8, 지금은 GitHub #70).
11. **설정 해석 판(`config_schema_version` 1.1.0)은 올리지 않았다.** 재검토는 ATR 기간 제한이
    해석을 바꾼다고 보았으나, 이 정책은 이 브랜치에서 처음 생겼고 병합된 적이 없어 제한 이전에
    저장된 설정이 없다. 정책의 판(1.0.0)이 첫 배포 판이다. 생성 모델이 검증 시점에 정책을 만드는
    변경은 받는 값의 집합을 바꾸지 않고 거부 시점만 당기므로 해석의 변경이 아니다.
12. **새 파일을 둔 뒤 서비스를 다시 띄우지 않으면 화면은 "배포된 코드 없음"을 보인다.** 규범
    6.5절이 이미 적은 규칙이지만, 절차의 완료 정의에 재기동을 넣지 않으면 놓친다(5.6절).
13. **전략은 원문의 보호 값을 고정하지 못한다(Codex 리뷰, 네 번째 전략 커밋).** 원문이 "1.5×ATR
    손절, 2R 익절"이라고 정해도 전략은 정책을 이름(`manual`)으로만 지원하고 정책 설정의 기본값을
    밝힐 자리가 `MoneyManagementSupport`에 없다. 설정 없이 돌리면 manual의 기본값(2.0, 2.0)이 쓰여
    원문과 다른 전략이 된다. MACD 전략(2.5, 1.5)도 같다. 이번에는 차이 기록표와 등록 설명에 "실행
    설정에서 주어야 한다"고 적었고, 전략이 mode별 설정 기본값을 선언하는 자리를 규범 4.3절에 여는
    일은 별도 항목으로 남겼다. 같은 리뷰가 지적한 `4h` 광고는 출처가 1시간봉만 시험했으므로
    `1h`로 좁혔다.
14. **체결 봉에서 손절·목표를 검사하지 않는 Engine 규칙이 능력 목록에 없다(다섯 번째 회차 검산).**
    설계서는 이 규칙을 정하고 있지만 `facts capabilities`가 말하지 않아, Agent가 입력 문서의
    "플랫폼이 고정한 값" 자리에 적을 근거가 없었다. 세 봉 전략에서는 66건(순손익의 약 45%)의 결과를
    바꿨다. 능력 목록에 문장으로 넣어야 Agent가 인용하고 출처와의 차이로 기록할 수 있다.
15. **`StrategyProfile`의 열두 값은 Agent가 채우는 빈 값인데 절차가 기록을 요구하지 않는다(Codex).**
    기대 승률·payoff·꼬리 모양·보유 기간·기본 지표는 플랫폼 평가에 쓰이는데, 출처의 관측 결과에서
    가져왔는지 지어냈는지가 문서에 남지 않는다. 앞선 네 전략도 같았다. 절차 2단계의 구조화 항목과
    차이 기록표에 프로필 값과 그 근거를 넣게 고쳐야 한다.
16. **규범 9.1절의 공통 시험은 전략마다 손으로 써야 하고, Agent 산출물에는 빠진다(Codex).** 정책
    독립성, 미확정 캔들 배제, 금지 import, 선언과 실제 접근의 일치는 전략마다 같은 검사이므로 배포된
    전략을 자동으로 도는 공통 시험이어야 한다. 앞선 네 전략에도 없었다. 층별 공통 규범 시험(ClickUp
    z8nrz7e3k1)이 이것을 닫는다.
17. **전략이 시장 종류와 종목 범위를 선언할 자리가 없다(여섯 번째 회차, Codex).** 출처가 네 시장과
    spot을 정해도 `StrategyMetadata`에는 `supported_timeframes`만 있어 모든 종목과 두 시장이 받아들여지고,
    spot에서는 숏만 보류된다. Agent는 차이로 기록할 수 있을 뿐 선언하지 못한다(ClickUp z8nrz7e41h, 지금은 GitHub #71).
18. **series 이력 깊이를 말하는 능력 항목이 아직 없다.** Agent가 "이번 봉의 값만 온다"를 가장 가까운
    `run.strategy_inputs`로 가리켰다. 승인된 배포 전 검사 설계의 changeset 1(`series.history_depth`)이
    넣는다.

**2026-09-28 덧붙임(changeset 6).** 규범 6.6절이 차이 기록표의 행을 전략 모듈 docstring에 옮겨 적으라고
정했다. 플랫폼이 쓴 전략 넷(01부터 04)의 모듈에는 옮겨 적었으나, Agent가 쓴 다섯째(`three-bar-reversion`)와
여섯째(`bollinger-band-bounce`)의 모듈은 플랫폼이 고치지 않는다는 원칙대로 두었다. 두 모듈의 docstring
복사는 다음 Agent 회차에서 그 전략을 다시 다룰 때 채우거나 사용자 지시로 채운다. 그때까지 10장
체크리스트의 그 항목은 두 전략에 대해 열려 있다.
