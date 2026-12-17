# 이슈 #104 설계(구간 1, 비교): 체결 슬리피지의 기록 방식과 `cost_once` 검사의 계산 방식을 맞춘다

- 이슈: GitHub issue #104 `[33] 체결 슬리피지의 기록 방식과 무결성 검사의 계산 방식을 맞춘다`
- 브랜치: `fix/issue-104-slippage-record-and-audit`
- 단계: 2(설계) 구간 1, 2026-12-17. 이 문서는 두 방식을 같은 기준으로 **실측 비교**하는 문서다. 사용자가 방식을 고른 뒤
  구간 2에서 고른 방식만 남겨 시험 계획과 함께 확정한다. 따라서 이 문서의 시험 계획 표(10절)는 초안이다.
- 분류: **money-path**(`.claude/OBJECTIVE.md`). 체결 기록(방식 1) 또는 Evidence 무결성 검사(방식 2)가 바뀐다.
- 줄 번호는 모두 HEAD `db8602d` 기준이고, 인용은 파일 이름과 함수 이름을 먼저 쓴다.
- `<S>`는 이 단계의 scratch 디렉터리 `/private/tmp/claude-501/s/948627105303/scratchpad`다. 실험 스크립트와 출력이 모두
  여기에 있다(9절). 제품 코드는 실험 동안 잠시 고쳤다가 `<S>/orig/`의 사본으로 되돌렸고, 되돌린 뒤의 SHA-256이 원본과 같음을
  확인했다(`<S>/orig/sha256.txt`). 어떤 명령도 데이터베이스에 연결하지 않았다. 저장소 루트 pytest에서 데이터베이스 fixture를
  쓰는 시험은 모두 integration 표시로 건너뛰어졌다(`<S>/baseline_after/pytest_services.txt`의 SKIPPED 줄).
- 금액 단위: Evidence는 금액, 가격, 수량을 10^8을 곱한 정수로 저장한다. 이 문서에서 **단위**는 그 정수의 1, 곧
  0.00000001이다. 돈으로 적을 때는 USDT 소수로 쓴다.

## 0. 분류와 범위

| 항목 | 판정 | 근거 |
|---|---|---|
| money-path | 맞음 | 방식 1은 `Fill.slippage`, `Trade.slippage`, `Trade.net_pnl`을 바꾸고, 방식 2는 `cost_once` 판정과 그 결과로 실행의 `integrity_status`를 바꾼다. |
| 이 문서가 하는 일 | 비교만 | 두 방식의 정확한 변경, 지켜지는 정의, 실측 영향(a~f), 비전문가용 비교표, 추천. |
| 이 문서가 하지 않는 일 | 최종 구현 계획 | 사용자의 선택 뒤 구간 2에서 쓴다. |
| 범위 밖 | OBJECTIVE 그대로 | 손절 기준점(#93), 호가 단위 반올림, #69의 작업. |

## 1. 지금 잘못된 것

체결 하나의 슬리피지가 **기록될 때**와 **검사될 때** 서로 다른 식으로 구해진다.

| 자리 | 코드 | 하는 일 |
|---|---|---|
| 기록 1 | `services/core-lib/core_lib/execution/matcher.py` `_execution_price`(151~178행), 167행 | 기준 거래 금액을 먼저 8자리로 반올림한다: `reference_notional = quantize_amount(reference_price * quantity)`. 이슈 본문에는 이 반올림이 빠져 있다. |
| 기록 2 | `services/core-lib/core_lib/costs/slippage.py` `apply`(65~87행), 86행 | `quantize_amount(notional * rate)`로 크기를 8자리 반올림한 뒤 매수면 +, 매도면 −를 붙인다. |
| 기록 3 | `matcher.py` `_execution_price` 175행 | 체결가 `quantize_price(reference_price + signed_slippage / quantity)`를 8자리로 반올림한다. |
| 기록 4 | `matcher.py` `_fill`(96~148행), 141행 | `Fill.slippage = abs(signed_slippage)`. 체결가가 아니라 반올림 전 모형 값(위 기록 2)을 기록한다. |
| 검사 | `services/backtest-service/backtest_service/adapters/evidence_sink.py` `BacktestEvidenceSink._slippage_failures`(697~723행), 714행 | 저장된 정수로 `expected = round_half_even(abs(price − reference_price) × quantity / 10^8)`를 구하고, `abs(stored − expected) > 1`이면 실패로 센다. |
| 정의 1 | `docs/fullspec/backtest_v2_detailed_design.md` 1364~1368행(`Fill.reference_price`) | `slippage = abs(price − reference_price) × quantity`가 체결가에서 **구성적으로** 성립해야 한다. |
| 정의 2 | `docs/fullspec/backtest_v2_detailed_design_database.md` 2108행(`cost_once`) | 각 체결의 슬리피지가 체결가와 기준가의 차이의 절댓값에 수량을 곱한 값과 **일치**해야 한다. 허용 오차는 적혀 있지 않다. |

이 차이가 돈에 닿는 자리가 하나 더 있다. 현금과 평가액은 체결가로 움직이고(`services/backtest-service/backtest_service/engine/engine.py`
`Engine._apply_fill` 1344~1350행과 1401~1405행의 진입, 1453~1471행의 청산), 순손익은 기준가로 낸 총손익에서 **기록된**
슬리피지를 뺀다(`Engine._complete_trade` 1563~1570행). 그래서 기록된 슬리피지와 체결가가 실제로 만든 슬리피지가 다르면 그
차이만큼 `최종 평가액 − (초기 자본 + 순손익 합)`이 0에서 벗어난다(7.2절에서 실측).

## 2. 확인한 사실(실측)

| # | 사실 | 근거 |
|---|---|---|
| F1 | 이슈의 표가 재현된다. 호가 단위로 반올림한 합성 시세에서 `donchian-breakout-atr`(`manual`)은 체결 28건 가운데 SOL 12건, XRP 13건이 실패하고 모두 `STOP_LOSS`나 `TAKE_PROFIT`이다. BTC와 ETH는 `passed`다. `supertrend-ema200-flip`은 체결 수가 42건이고 SOL 13건, XRP 16건이 실패한다(이슈의 28건, 8건, 8건과 다르다. 이슈는 이 전략의 설정을 적지 않았다). `signal-exit-atr` 정책에 슬리피지 0이면 BTC와 XRP 모두 `passed`다. | `<S>/baseline/runs.txt`, `<S>/baseline/runs_zero.json` |
| F2 | 가격을 호가 단위로 반올림하지 않은 8자리 합성 시세(시험 fixture가 쓰는 모양)에서는 진입, 신호 청산, `END_OF_DATA` 체결도 실패한다(XRP 42건 중 42건). | `<S>/baseline/runs.txt`의 `raw-` 줄 |
| F3 | 검사가 보는 차이는 어떤 체결에서도 `T(Q) = ⌊(Q + 10^8) / (2·10^8)⌋` 단위를 넘지 않고, 이 한계에 정확히 닿는 체결이 실제로 있다(3절). | `<S>/bound/bound.json`, `<S>/bound/bound_extreme.json` |
| F4 | 두 방식 모두 기존 시험 결과와 Evidence 골든 값을 하나도 바꾸지 않는다. 바꿔 말하면 지금의 시험은 반올림이 생기는 슬리피지를 한 번도 시험하지 않는다. | 7.1절 |
| F5 | 두 방식 모두 체결가, 수량, 기준가, 현금, 최종 평가액을 바꾸지 않는다. | 7.2절, 7.6절 |
| F6 | 가격이 아주 낮은 종목(합성 PEPE, 약 0.0000089)에서는 체결가가 기준가에서 전혀 움직이지 않는데(슬리피지가 가격 한 단위의 절반보다 작다), 지금은 슬리피지 57.53 USDT를 순손익에서 뺀다. 평가액은 그 돈을 낸 적이 없다. | 7.2절, 7.4절 |

## 3. 방식 2의 허용 한계 유도

### 3.1 기호

검사가 보는 그대로 모두 정수 단위로 쓴다. `R`=`EXECUTION.reference_price`, `P`=`EXECUTION.price`, `Q`=`EXECUTION.quantity`,
`S`=`EXECUTION.slippage`, `σ`는 매수면 +1, 매도면 −1. `round_half_even(x)`는 x를 가장 가까운 정수로, 한가운데면 짝수 쪽으로
반올림한다(`ROUND_HALF_EVEN`).

### 3.2 기록 경로와 검사 경로(pseudo code)

```python
# 기록: matcher._execution_price, slippage.apply, matcher._fill
N = round_half_even(R * Q / 10**8)          # reference_notional (matcher.py 167행)
S = round_half_even(N * rate)               # apply의 크기, 부호를 붙이기 전에 반올림 (slippage.py 86행)
P = round_half_even(R + sigma * S * 10**8 / Q)   # quantize_price(reference + signed / quantity) (matcher.py 175행)
recorded = S                                # Fill.slippage = abs(signed_slippage) (matcher.py 141행)

# 검사: evidence_sink._slippage_failures
E = round_half_even(abs(P - R) * Q / 10**8)
delta = abs(recorded - E)
fail = delta > 1                            # 지금 (evidence_sink.py 714행)
```

### 3.3 유도

1. `e = P − (R + σ·S·10^8/Q)`로 둔다. `P`는 정수 격자로의 반올림이므로 `|e| ≤ 1/2`이다.
2. `|P − R| = |σ·S·10^8/Q + e|`이므로 역삼각 부등식으로 `||P − R| − S·10^8/Q| ≤ |e| ≤ 1/2`이다. 이 줄은 σ의 값과 상관없이
   성립한다. 그래서 `apply`가 크기를 먼저 반올림한 뒤 부호를 붙이는 순서는 한계에 영향을 주지 않는다.
3. `x = |P − R|·Q/10^8`(검사가 반올림하기 전의 값)로 두면 `|x − S| = (Q/10^8)·||P − R| − S·10^8/Q| ≤ Q/(2·10^8)`이다.
4. `E = round_half_even(x)`이므로 `|E − x| ≤ 1/2`이다.
5. `δ = |S − E| ≤ |S − x| + |x − E| ≤ Q/(2·10^8) + 1/2`이다.
6. `δ`는 정수이므로 `δ ≤ ⌊Q/(2·10^8) + 1/2⌋ = ⌊(Q + 10^8)/(2·10^8)⌋`이다. 이것을 **T(Q)**라 한다.

```python
def allowed_units(quantity_units: int) -> int:
    """T(Q): 체결가 반올림이 검사에 만들 수 있는 최대 차이(단위)."""
    return (quantity_units + 10**8) // (2 * 10**8)
```

유도에 쓰이지 않은 것과 그 뜻:

- `N`과 `S`의 반올림, 비율의 값(고정 비율, 스프레드와 충격, 갭 배수)은 유도에 쓰이지 않는다. `S`가 어떤 정수이든 `P`가
  3.2절의 식으로 만들어졌으면 한계가 성립한다. 따라서 갭 체결, 수량이 깎인 진입, 강제청산, 현물에도 같은 식이 맞는다(7.6절에서
  실측).
- 나눗셈 `S/Q`와 덧셈 `R + …`은 Decimal 기본 문맥(유효숫자 28자리)에서 한 번씩 더 반올림된다. 이 오차는 단위로 환산하면
  대략 `가격 × 10^−19` 이하이고 수량을 곱하면 `거래 금액 × 10^−19` 이하다. `T(Q)`가 계단처럼 바뀌는 간격은 `1/(2·10^8)`이므로,
  이론상 한 체결의 거래 금액이 5×10^10을 넘을 때만 이 오차가 한계를 1 넘길 여지가 생긴다. Evidence 정수 상한(약
  9.22×10^18 단위, 금액 약 9.22×10^10)에 가까운 거래 금액 10^9~9.22×10^10에서 한가운데 값을 겨눈 120만 건을 돌렸고 위반이
  없었다(`<S>/bound/bound_extreme.json`, `max_delta_minus_T = 0`).
- 지금의 허용치 1과의 관계: `Q < 10^8`(1개 미만)이면 `T = 0`, `10^8 ≤ Q < 3·10^8`이면 `T = 1`, 그 뒤로 2개마다 1씩 는다. 지금
  규칙은 수량 3개 미만에서만 항상 성립한다. BTC와 ETH 실행이 통과하는 까닭이다.

### 3.4 수치 검증

| 시험 | 건수 | 한계 위반 | `δ = T(Q)`에 닿은 건수 | 출력 |
|---|---|---|---|---|
| 실제 비율(0.0005, 0.0001, 0.001, 0.002, 0.00037, 0.0000123)과 `matcher.py`의 반올림 식, 가격 10^−5~2×10^5, 거래 금액 1~8×10^9 | 276,714 | 0 | 5,422 | `<S>/bound/bound.json` `random_matcher` |
| `S·10^8/Q`가 반 단위 근처가 되도록 고른 값(양쪽 부호, 기준가의 홀짝 둘 다)과 작은 수량의 모든 `S` | 1,551,914(위 포함) | 0 | 246,302 | `<S>/bound/bound.json` |
| 실제 비율(0.0005, 0.0001)로 수량 10^3~10^9개, 가격 10^−5~0.1 | 200,000 | 0 | 112, 가장 큰 `T`는 500,000,000 | `<S>/bound/bound_extreme.json` `large_quantity`, `largest_T_reached` |
| 거래 금액 10^9~9.22×10^10, 반 단위 근처 | 1,200,000 | 0 | (최대 `δ − T` = 0) | `<S>/bound/bound_extreme.json` `extreme` |
| 실제 `BacktestEvidenceSink._slippage_failures`에 20,000행을 넣어 위 식과 대조 | 20,000 | 식과 어긋난 행 0 | 해당 없음 | `<S>/bound/bound.json` `sink_cross_check` |
| 실제 `Engine` 실행(합성 DOGE, 자본 1,000,000, 레버리지 5) | 28 | 0 | 5(모두 진입 체결, 예: `Q`=382,932,624,304,873에서 `δ = T` = 1,914,663) | `<S>/baseline/runs.json` |

한계는 위반되지 않고, 실제 비율과 실제 `Engine` 체결에서도 정확히 닿는다. 그러므로 `Q`만의 함수로는 `T(Q)`보다 낮출 수 없다.

## 4. 두 방식의 정확한 변경

### 4.1 방식 1: 기록을 정의에 맞춘다

```python
# services/core-lib/core_lib/execution/matcher.py  _fill
actual_price, _modelled = _execution_price(order, reference_price, quantity, cost_model,
                                           gap_filled=gap_filled)   # 그대로: 체결가는 모형 슬리피지로 정한다
recorded = quantize_amount(abs(actual_price - reference_price) * quantity)  # 바뀜: 기록은 체결가에서 구한다
return Fill(..., price=actual_price, quantity=quantity, slippage=recorded, ...)

# services/backtest-service/backtest_service/adapters/evidence_sink.py  _slippage_failures
fail = delta > 0     # 선택: 기록과 검사가 같은 정수를 내므로 정확히 일치를 요구할 수 있다(지금의 1을 남겨도 된다)
```

| 항목 | 방식 1에서 |
|---|---|
| 바뀌는 코드 | `matcher._fill` 141행 한 줄. 검사의 허용치를 0으로 좁힐지는 선택(실측은 0과 1 둘 다, 7.1절). |
| 체결가, 수량, 기준가 | 그대로. 세 변형에서 모든 경로의 (체결가, 수량, 기준가) digest가 같다(`<S>/*/paths.json`의 `price_digest` `1321e655…`). |
| 기록되는 슬리피지 | `quantize_amount(abs(price − reference_price) × quantity)`. 수량이 1개 미만인 체결은 3.3절의 `T = 0` 때문에 지금과 같은 값이 나오고, 1개 이상이면 반올림 차이만큼 바뀐다. |
| 부호와 방향 | `Fill.slippage`는 지금처럼 0 이상의 크기다. 매수 체결가가 기준가보다 낮아지거나 매도 체결가가 높아지는 일은 반올림 단조성 때문에 지금도 없고 방식 1도 같다. 검사는 지금처럼 방향을 보지 않는다. |
| 체결가가 움직이지 않는 체결 | 기록이 0이 된다(F6의 PEPE). 정의와는 맞지만 모형 비율이 체결에 닿지 않았다는 사실이 기록에 드러난다(8.2절). |
| 거래의 합 검사(`execution_total_failures`) | 성립한다. `Engine._apply_fill`이 `fill.slippage`를 더해 `Trade.slippage`를 만들기 때문이다(실측 실패 0). |
| `net_of_cost` | 성립한다(`Trade.__post_init__`과 `audit`의 등식, 실측 실패 0). |
| 갭 체결 | 기준가가 갭 시가라는 정의는 그대로이고, 슬리피지는 그 기준가에서 잰다. |
| 수량이 깎인 진입 | `_fill`은 깎인 수량 하나로 체결가와 기록을 함께 만든다. `order.filled_quantity`는 충격 비율 계산(`priced_order`)과 평균가에만 쓰이고 기록 식에는 들어가지 않는다. |
| 강제청산, 현물 | 같은 `_fill`을 지나므로 같다. |
| 페이퍼 지갑 | `wallet-service`의 `PaperBroker.submit`이 같은 `match`를 부르므로 페이퍼 체결의 `slippage`와 `slippage_total`도 같이 바뀐다. 현금은 체결가로 움직이므로 바뀌지 않는다. |
| 설계서 | `backtest_v2_detailed_design.md` `Fill`: 기록 식과 반올림(8자리 `ROUND_HALF_EVEN`)을 적는다. `backtest_v2_detailed_design_database.md` `cost_once`: "일치"가 같은 반올림으로 구한 정수의 같음(허용 0, 또는 1)이라고 적는다. |
| Evidence 판 | `EVIDENCE_SCHEMA_VERSION`을 올려야 한다(7.3절). |

### 4.2 방식 2: 허용 오차를 수량에 맞춘다

```python
# services/backtest-service/backtest_service/adapters/evidence_sink.py  _slippage_failures
expected = round_half_even(abs(price - reference_price) * quantity / 10**8)
delta = abs(stored - expected)
allowed = (quantity + 10**8) // (2 * 10**8)          # T(Q), 3절
if delta > allowed:
    failures.append({"execution_id": ..., "stored": stored, "expected": expected,
                     "scaled_unit_delta": delta, "allowed_scaled_unit_delta": allowed})
# 선택: allowed = max(1, T(Q))로 두면 1개 미만 수량에서 지금보다 엄격해지지 않는다(차이는 1단위).
```

| 항목 | 방식 2에서 |
|---|---|
| 바뀌는 코드 | `_slippage_failures`의 허용치 한 줄과 실패 상세의 키 하나. |
| 체결가, 수량, 기준가, 기록, 손익 | 모두 그대로(7.2절). |
| 순손익 합과 최종 평가액의 차이 | 지금 그대로 남는다(XRP 실행에서 0.00004 USDT, 큰 자본 DOGE 0.03 USDT, PEPE 57.53 USDT). |
| 부호와 방향 | 바뀌지 않는다. 검사는 방향을 보지 않는다. |
| 거래의 합 검사, `net_of_cost` | 바뀌지 않는다. |
| 갭 체결, 수량이 깎인 진입, 강제청산, 현물 | 3.3절의 유도가 `S`의 출처를 쓰지 않으므로 모두 같은 한계로 맞는다. 검사는 저장된 `Q`(깎인 수량)를 쓴다. |
| 페이퍼 지갑, 라이브 | 바뀌지 않는다(검사는 backtest-service에만 있다). |
| 설계서 | `cost_once`에 허용 한계 `T(Q)`와 그 근거를 적고, `Fill` 정의의 "구성적으로 성립"을 "체결가 반올림 한계 안에서 성립"으로 고친다. `Fill.slippage`가 모형 값이라는 점도 적는다. |
| Evidence 판 | `EVIDENCE_SCHEMA_VERSION`을 올려야 한다(7.3절). 바뀌는 해시는 `cost_once`가 뒤집힌 실행의 것뿐이다. |
| 미래 의존 | 체결가를 호가 단위로 반올림하게 되면(범위 밖) 한계는 금액으로 대략 `수량(개) × 호가 단위 / 2`가 되어 다시 유도해야 하고 매우 커진다(BTC 호가 0.1, 1개면 0.05 USDT). 방식 1은 기록이 체결가를 따르므로 다시 유도할 것이 없다. |

## 5. 다이어그램

요소 표시: `<<기존>>`은 바뀌지 않는 것, `<<방식 1에서 변경>>`, `<<방식 2에서 변경>>`, `<<두 방식 모두 변경>>`. 다이어그램의 이름과
실제 위치는 아래 표와 같다.

| 다이어그램 이름 | 실제 위치 |
|---|---|
| `Fill` | `services/core-lib/core_lib/types/fill.py` `Fill` |
| `Trade` | `services/core-lib/core_lib/types/trade.py` `Trade` |
| `CostModel` | `services/core-lib/core_lib/ports/cost_model.py` `CostModel` |
| `SlippageModule` | `services/core-lib/core_lib/costs/slippage.py`(`apply`, `effective_rate`) |
| `Matcher` | `services/core-lib/core_lib/execution/matcher.py`(`match`, `resolve_triggers`, `liquidation_fill`, `_execution_price`, `_fill`) |
| `BacktestBroker` | `services/backtest-service/backtest_service/adapters/broker.py` `BacktestBroker` |
| `PaperBroker` | `services/wallet-service/wallet_service/infrastructure/paper_broker.py` `PaperBroker` |
| `Engine` | `services/backtest-service/backtest_service/engine/engine.py` `Engine` |
| `BacktestEvidenceSink` | `services/backtest-service/backtest_service/adapters/evidence_sink.py` `BacktestEvidenceSink` |
| `EvidenceSchema` | `services/backtest-service/backtest_service/adapters/evidence_schema.py`(모듈 상수) |
| `CatalogStore` | `services/backtest-service/backtest_service/adapters/catalog_store.py` `BacktestCatalogStore.determinism_reference` |

### 5.1 클래스 다이어그램

```mermaid
classDiagram
    direction TB
    class Fill {
        <<기존>>
        +Decimal reference_price
        +Decimal price
        +Decimal quantity
        +Decimal fee
        +Decimal slippage
        +bool reduce_only
        +ExitReason exit_reason
        +bool gap_filled
        +bool qty_truncated
    }
    class Trade {
        <<기존>>
        +Decimal gross_pnl
        +Decimal total_fee
        +Decimal slippage
        +Decimal funding_cost
        +Decimal liquidation_penalty
        +Decimal net_pnl
    }
    class CostModel {
        <<기존>>
        +slippage(order, context) Decimal
        +fee(symbol, notional) Decimal
    }
    class SlippageModule {
        <<기존>>
        +apply(notional, side, cost_model, order, context) Decimal
        +effective_rate(params, order, context) Decimal
    }
    class Matcher {
        <<방식 1에서 변경>>
        +match(order, candle, history, cost_model, fill_timing, risk_budget, available_margin, leverage) Fill
        +resolve_triggers(position, candles, cost_model, stop_price, take_profit_price, entry_time) Fill
        +liquidation_fill(position, reference_price, timestamp, cost_model) Fill
        -_execution_price(order, reference_price, quantity, cost_model, gap_filled) tuple
        -_fill(order, reference_price, quantity, timestamp, cost_model, gap_filled, qty_truncated, exit_reason) Fill
    }
    class BacktestBroker {
        <<기존>>
        +submit(request) Fill
    }
    class PaperBroker {
        <<기존>>
        +submit(request) Fill
    }
    class Engine {
        <<기존>>
        -_apply_fill(fill, decision_id, signal, candidate_id) None
        -_complete_trade(active, exit_fill, exit_execution_id) None
        +finalize() RunResult
    }
    class BacktestEvidenceSink {
        <<방식 2에서 변경>>
        +record(entity) None
        +audit(require_eval_decision) dict
        +finalize(run_id) str
        -_slippage_failures() list
    }
    class EvidenceSchema {
        <<두 방식 모두 변경>>
        +EVIDENCE_SCHEMA_VERSION str
        +HASH_TABLES tuple
        +HASH_EXCLUDED_ROWS mapping
    }
    class CatalogStore {
        <<기존>>
        +determinism_reference(run_id, config_hash, source_data_hash, evidence_schema_version) DeterminismReference
    }
    Engine --> BacktestBroker : submit
    BacktestBroker ..> Matcher : match
    PaperBroker ..> Matcher : match
    Engine ..> Matcher : resolve_triggers, liquidation_fill
    Matcher ..> SlippageModule : apply
    SlippageModule ..> CostModel : slippage
    Matcher --> Fill : 만든다
    Engine ..> Fill : 현금은 price, 거래 합은 slippage
    Engine --> Trade : 만든다
    Engine --> BacktestEvidenceSink : record, finalize
    Engine ..> CatalogStore : determinism_reference
    BacktestEvidenceSink ..> EvidenceSchema : 해시 대상과 판
```

`BacktestEvidenceSink`는 방식 1에서도 허용치를 0으로 좁히기로 하면 바뀐다(선택). `EvidenceSchema`의 변경은 판 문자열 하나다.

### 5.2 sequence diagram: 체결 하나가 기록되고 검사되기까지

```mermaid
sequenceDiagram
    autonumber
    participant EN as Engine
    participant BR as BacktestBroker
    participant MA as Matcher
    participant SL as SlippageModule
    participant CM as CostModel
    participant SK as BacktestEvidenceSink
    participant CA as CatalogStore
    alt 신호 진입, 신호 청산, END_OF_DATA
        EN->>BR: submit(request)
        BR->>MA: match(order, candle, history, cost_model, next_bar)
    else 손절, 익절, 봉 안의 강제청산
        EN->>MA: resolve_triggers(position, candles, cost_model, stop, take)
    else 펀딩으로 증거금이 바닥난 강제청산
        EN->>MA: liquidation_fill(position, reference_price, timestamp, cost_model)
    end
    MA->>MA: _execution_price, N = round_half_even(R × Q)
    MA->>SL: apply(N, side, cost_model, order, context)
    SL->>CM: slippage(order, context)
    CM-->>SL: rate (갭이면 gap_multiplier 배)
    SL-->>MA: 부호 있는 S = ±round_half_even(N × rate)
    MA->>MA: P = round_half_even(R ± S / Q)
    alt 지금과 방식 2
        MA->>MA: Fill.slippage = S
    else 방식 1
        MA->>MA: Fill.slippage = round_half_even(abs(P − R) × Q)
    end
    MA-->>EN: Fill
    EN->>EN: _apply_fill, 현금과 증거금은 P로 움직인다
    EN->>SK: record(EXECUTION)
    EN->>EN: _complete_trade, gross는 R로, net = gross − fee − slippage − funding − penalty
    EN->>SK: record(TRADE)
    EN->>CA: determinism_reference(config_hash, source_data_hash, EVIDENCE_SCHEMA_VERSION)
    CA-->>EN: 같은 설정, 원천, 판의 이전 run 해시 또는 없음
    EN->>SK: finalize(run_id)
    SK->>SK: audit, _slippage_failures
    alt δ가 허용치 이하 (지금 1, 방식 1은 0 또는 1, 방식 2는 T(Q))
        SK->>SK: cost_once 통과
    else δ가 허용치를 넘음
        SK->>SK: cost_once 실패, 상세에 execution_id, stored, expected, δ
    end
    SK->>SK: INTEGRITY_CHECK 기록 후 Evidence 해시 (deterministic 행만 해시 밖)
    alt 이전 run 해시가 있고 같다
        SK->>SK: deterministic = matched
    else 이전 run 해시가 있고 다르다
        SK->>SK: deterministic = mismatched, 실패
    else 이전 run 해시가 없다
        SK->>SK: no_prior_config_run, evidence_schema_changed, source_changed 가운데 하나, 통과
    end
    SK-->>EN: evidence_hash
    EN->>EN: integrity_status = passed 또는 diagnostic_only
```

### 5.3 순서도: 체결에 기록할 슬리피지(`Matcher._fill`)

```mermaid
flowchart TD
    A["_fill(order, R, Q, ...)"] --> B["_execution_price: 모형 S와 체결가 P"]
    B --> C{"어느 방식인가"}
    C -->|지금과 방식 2, 기존| D["slippage = abs(S)"]
    C -->|방식 1, 변경| E["slippage = quantize_amount(abs(P − R) × Q)"]
    D --> F["Fill(price = P, quantity = Q, slippage)"]
    E --> F
    E --> G{"P = R 인가 (슬리피지가 가격 반 단위보다 작음)"}
    G -->|예| H["slippage = 0, 정의와 같고 모형 비율이 체결에 닿지 않았음이 드러남"]
    G -->|아니오| F
```

### 5.4 순서도: 체결 하나의 `cost_once` 판정(`BacktestEvidenceSink._slippage_failures`)

```mermaid
flowchart TD
    A["EXECUTION 행: R, P, Q, S (정수 단위)"] --> B["E = round_half_even(abs(P − R) × Q / 10^8)"]
    B --> C["δ = abs(S − E)"]
    C --> D{"어느 규칙인가"}
    D -->|지금, 기존| K1{"δ > 1"}
    D -->|방식 1, 선택적 변경| K2{"δ > 0, 또는 1을 남기면 δ > 1"}
    D -->|방식 2, 변경| K3{"δ > T(Q) = (Q + 10^8) // (2 × 10^8)"}
    K1 -->|예| X["실패 목록에 더함, cost_once 실패"]
    K1 -->|아니오| Y["통과"]
    K2 -->|예| X
    K2 -->|아니오| Y
    K3 -->|예| X2["실패 목록에 더함, allowed_scaled_unit_delta도 남김"]
    K3 -->|아니오| Y
    X --> Z["integrity_status = diagnostic_only"]
    X2 --> Z
```

### 5.5 순서도: 다시 돌린 실행의 결정성 판정(기존, `EVIDENCE_SCHEMA_VERSION`의 역할)

```mermaid
flowchart TD
    A["finalize: 현재 Evidence 해시"] --> B{"같은 config_hash, source_data_hash, EVIDENCE_SCHEMA_VERSION의 완료 run이 있는가"}
    B -->|있음| C{"해시가 같은가"}
    C -->|같음| M["matched, 통과"]
    C -->|다름| MM["mismatched, deterministic 실패"]
    B -->|없음| D{"같은 config_hash의 다른 판 run이 있는가"}
    D -->|있음| ES["evidence_schema_changed, 통과"]
    D -->|없음| NP["no_prior_config_run 또는 source_changed, 통과"]
```

config_hash에는 `engine_version`과 `core_lib_version`이 들어가지만(`catalog_store.py` `_CONFIG_HASH_FIELDS` 21~45행) 이 둘은
설치된 패키지 메타데이터에서 읽힌다(`backtest_service/__init__.py`, `core_lib/__init__.py`). editable 설치에서는 `pyproject.toml`의
판을 올려도 다시 설치하기 전에는 값이 바뀌지 않는다. 코드 상수인 `EVIDENCE_SCHEMA_VERSION`(`evidence_schema.py` 13행, 지금
`1.12.0`)이 믿을 수 있는 수단이다.

## 6. 실험 방법

| 항목 | 값 |
|---|---|
| 코드 | HEAD `db8602d`, Python 3.12.16(`.venv`), Decimal 기본 문맥(28자리) |
| 변형 | 기준(원본), 방식 1(`<S>/patches/matcher_method1.patch`), 방식 1 + 허용 0(위 + `<S>/patches/evidence_sink_method1_exact.patch`), 방식 2(`<S>/patches/evidence_sink_method2.patch`) |
| bytecode | 변형마다 다른 `PYTHONPYCACHEPREFIX`(`<S>/pyc/<변형>`). pytest는 `-p no:cacheprovider` |
| 실행 | 실제 `Engine`, `BacktestBroker`, `BacktestEvidenceSink`, `BacktestCostModel`과 `backtest_service.diagnostics.synthetic_dry_run`의 합성 feed, 메모리 카탈로그, 발견 기반 등록 행. 데이터베이스 없음 |
| 비용 | 수수료 0.0005, 진입 슬리피지 0.0005, 청산 슬리피지 0.0001, 펀딩 0, 갭 배수 2(기본값) |
| 자금 관리 | `manual`, 레버리지 1, `reward_risk` 2.0, `atr_stop_multiple` 1.5, 자본 10,000, 위험 1% |
| 가격대 | 합성 경로(시작 100)에 곱한 배수: BTC 950(약 95,000), ETH 33(약 3,300), SOL 1.8(약 180), XRP 0.023(약 2.3), DOGE 0.0015(약 0.15), PEPE 10^−7(약 0.00001) |
| 가격 모양 | `tick`: OHLC를 호가 단위(BTC 0.1, ETH 0.01, SOL 0.01, XRP 0.0001, DOGE 0.00001, PEPE 0.00000001)로 반올림. `raw`: 8자리 그대로 |
| 추가 시나리오 | 큰 수량(XRP와 DOGE는 자본 1,000,000에 레버리지 5, PEPE는 자본 10,000), 수량 절삭(`atr_stop_multiple` 0.3, XRP와 SOL), 이슈 셋째 줄(`signal-exit-atr`, 슬리피지 0, BTC와 XRP) |
| 결정성 | 시나리오마다 같은 변형으로 두 번 돌려 해시를 비교했다. 저장된 run과의 비교는 기준 변형의 해시를 "저장된 run"으로 보고 각 방식의 해시와 견주었다 |

## 7. 기준별 측정 결과

### 7.1 (a) 바뀌는 기존 시험과 Evidence 골든 값

| 변형 | `pytest services -q` | `pytest scripts/research/tests -q` | 바뀐 시험 | 바뀐 골든 값 |
|---|---|---|---|---|
| 기준 | 2719 passed, 64 skipped, 17 deselected, exit 0 | 77 passed, exit 0 | 해당 없음 | 해당 없음 |
| 기준(되돌린 뒤 다시) | 2719 passed, 64 skipped, 17 deselected, exit 0 | 실행 안 함(연구 시험은 두 제품 파일을 쓰지 않는다) | 해당 없음 | 해당 없음 |
| 방식 1 | 2719 passed, 64 skipped, 17 deselected, exit 0 | 77 passed, exit 0 | 0건 | 0건 |
| 방식 1 + 허용 0 | 2719 passed, 64 skipped, 17 deselected, exit 0 | 실행 안 함 | 0건 | 0건 |
| 방식 2 | 2719 passed, 64 skipped, 17 deselected, exit 0 | 77 passed, exit 0 | 0건 | 0건 |

- 기준에서 실패하던 시험은 없다. 건너뛴 64건은 `-m integration`이 필요한 시험과 `test_strategy_contract_engine_layer.py`의
  조건부 건너뜀이다(`<S>/baseline_after/pytest_services.txt`).
- 골든 값이 바뀌지 않는 까닭: `test_hashed_evidence_content_is_pinned_to_its_schema_version`(`test_engine_and_harness.py`)의 네
  fixture와 `_config()`는 슬리피지 비율이 0이고, `test_trade_money_golden.py`는 반올림이 생기지 않는 값(100.05, 103.9896)을 쓴다.
  `test_wallet_service.py`의 `fill.slippage > 0`도 그대로 성립한다.
- 기존 시험 `test_integrity_audit_is_fail_closed_for_grid_indicator_source_and_slippage`는 체결 1(수량 10개, `Q` = 10^9)의
  슬리피지를 100단위로 바꾼다. `expected`가 0이므로 방식 2에서도 `δ = 100 > T(Q) = 5`로 잡힌다. 방식 2에서 이 시험의 여유는
  100에서 5를 뺀 만큼으로 줄어든다.

### 7.2 (b) 슬리피지, 순손익, 최종 평가액과 그 차이

금액은 USDT. "차이"는 `최종 평가액 − (초기 자본 + 순손익 합)`이다. 최종 평가액의 변화는 모든 시나리오에서 두 방식 모두 0이다.
방식 2는 기록이 그대로이므로 슬리피지와 순손익의 변화가 0이고 차이도 기준과 같다(`<S>/compare.txt`).

| 시나리오(`tick`) | 기준 상태 | 실패 체결(전체) | 방식 1의 슬리피지 합 변화 | 방식 1의 순손익 합 변화 | 차이: 기준 | 차이: 방식 1 | 차이: 방식 2 |
|---|---|---|---|---|---|---|---|
| supertrend BTC | passed | 0 (42) | 0 | 0 | 0 | 0 | 0 |
| supertrend ETH | passed | 0 (42) | −0.00000001 | +0.00000001 | 0 | −0.00000001 | 0 |
| supertrend SOL | diagnostic_only | 13 (42) | +0.00000034 | −0.00000034 | −0.00000036 | −0.00000002 | −0.00000036 |
| supertrend XRP | diagnostic_only | 16 (42) | +0.00003604 | −0.00003604 | −0.00003601 | +0.00000003 | −0.00003601 |
| donchian BTC | passed | 0 (28) | 0 | 0 | +0.00000001 | +0.00000001 | +0.00000001 |
| donchian ETH | passed | 0 (28) | +0.00000001 | −0.00000001 | −0.00000005 | −0.00000004 | −0.00000005 |
| donchian SOL | diagnostic_only | 12 (28) | +0.00000056 | −0.00000056 | −0.00000055 | +0.00000001 | −0.00000055 |
| donchian XRP | diagnostic_only | 13 (28) | +0.00004212 | −0.00004212 | −0.00004209 | +0.00000003 | −0.00004209 |
| 큰 수량 XRP(1,000,000 × 5) | diagnostic_only | 13 (28) | +0.00421386 | −0.00421386 | −0.00421385 | +0.00000001 | −0.00421385 |
| 큰 수량 DOGE(1,000,000 × 5) | diagnostic_only | 18 (28) | −0.02834069 | +0.02834069 | +0.02834071 | +0.00000002 | +0.02834071 |
| PEPE(10,000) | diagnostic_only | 28 (28) | −57.52729695 | +57.52729695 | +57.52729695 | 0 | +57.52729695 |
| 수량 절삭 XRP | diagnostic_only | 9 (48) | +0.00009849 | −0.00009849 | −0.00009841 | +0.00000008 | −0.00009841 |
| 수량 절삭 SOL | diagnostic_only | 27 (152) | +0.00000018 | −0.00000018 | −0.00000018 | 0 | −0.00000018 |

- 방식 1과 방식 2에서 위 모든 시나리오가 `passed`다(`raw` 여덟 시나리오 포함). 방식 1은 모든 체결에서 `δ = 0`이다.
- `raw` 시나리오: 기준의 차이는 최대 +0.00007322(supertrend XRP), 방식 1의 차이는 절댓값 0.00000001 이하다.
- 방식 1에서 기록이 바뀐 체결은 844건 중 341건이다. BTC 시나리오는 모든 체결의 수량이 1개 미만이라 한 건도 바뀌지 않았다.
- 방식 1에서도 차이가 정확히 0은 아니다. 총손익, 실현 손익, 증거금 반환이 각각 8자리로 반올림되기 때문이며, 측정한 최대는
  0.00000008(체결 48건)이다.
- 기준가 대비 비율로 보면 XRP 실행의 슬리피지 변화는 합계 57.155의 0.00007%다. PEPE만 예외로, 기준의 기록 57.53이 방식 1에서
  0이 된다(8.2절).

### 7.3 (c) 이미 저장된 실행과 다시 돌린 실행의 비교

같은 변형으로 두 번 돌린 해시는 모든 시나리오에서 같았다(직렬화 결정성은 두 방식 모두 유지). 아래는 기준 해시를 저장된 run으로
보았을 때의 결과다.

| 저장된 run의 종류 | 방식 1(판을 올리지 않으면) | 방식 2(판을 올리지 않으면) | 판을 올리면(두 방식 같음) |
|---|---|---|---|
| 모든 체결의 수량이 1개 미만(BTC 시나리오 4개) | 해시 같음, `matched` | 해시 같음, `matched` | 이전 run이 비교 대상에서 빠지고 `evidence_schema_changed`, 통과 |
| 수량 1개 이상 체결이 있고 기준에서 통과(ETH 시나리오 4개) | 해시 다름, `mismatched`, `deterministic` 실패로 `diagnostic_only`가 된다 | 해시 같음, `matched` | 같음 |
| 기준에서 `cost_once` 실패(SOL, XRP, 큰 수량, 절삭, PEPE 13개) | 해시 다름, `mismatched` | 해시 다름(`INTEGRITY_CHECK`의 `cost_once` 행이 해시 대상이다, `evidence_schema.py` `HASH_EXCLUDED_ROWS`는 `deterministic` 행만 뺀다), `mismatched`라서 여전히 `diagnostic_only` | 같음 |

- 두 방식 모두 `EVIDENCE_SCHEMA_VERSION`을 올려야 거짓 `mismatched`가 생기지 않는다. 방식 2는 고치려는 바로 그 실행들(예전에
  실패한 SOL, XRP 설정)을 다시 돌릴 때 판을 올리지 않으면 계속 실패한다. 이슈 본문은 방식 2에서 "Evidence 해시가 바뀐다"는
  점을 적지 않았다(8.1절).
- 판을 올리는 비용은 두 방식이 같다. 모든 설정의 이전 run이 결정성 비교 대상에서 빠지고, `test_evidence_schema.py` 232행의
  판 단언과 `_EVIDENCE_GOLDEN_HASHES`의 새 판 항목(고정 해시 네 개, `BACKTEST_RUN_LOCAL.evidence_schema_version`이 해시 대상이라
  값이 새로 나온다)을 함께 바꾼다. 이것은 계획된 골든 변경이다.
- 기존 고정 해시 시험은 어느 방식에서도 실패하지 않으므로 판 올림을 강제하지 않는다. 그 시험의 docstring이 정한 규칙(같은
  판에서 해시 대상 내용이 바뀌면 판을 올린다)에 따라 설계가 판 올림을 명시해야 한다.
- web-api의 `/api/v1/runs:compare`(`repository.py` `compare_runs`)는 저장된 요약을 나란히 보여 줄 뿐 해시를 비교하거나 다시
  계산하지 않는다. 방식 1에서는 같은 설정의 옛 run과 새 run이 `net_pnl_total`, `total_slippage`에서 아주 조금 다르게 보이고, 방식
  2에서는 예전에 실패한 run의 무결성 상태만 다르게 보인다.

### 7.4 (d) 실제로 틀린 슬리피지를 얼마나 놓치는가

틀린 값을 체결 기록에 넣고 각 방식의 검사가 통과시키는지 셌다(`<S>/exp_missed.py`, 출력 `<S>/missed/missed.json`). 방식 1의 올바른
기록은 `E`, 방식 2의 올바른 기록은 모형 값 `S`다. 놓친 양은 `|넣은 값 − 올바른 기록|`이다. 대상은 7.2절의 21개 시나리오(`tick` 8,
`raw` 8, 큰 수량 3, 절삭 2), 체결 844건이다. 넣은 값이 올바른 기록과 같아지는 경우(예: 방식 1에서 기록이 이미 0인 PEPE 체결에
0을 넣는 경우)는 오류가 아니므로 세지 않았다.

| 넣은 오류 | 방식 1, 허용 0 | 방식 1, 허용 1 | 방식 2, 허용 `T(Q)` |
|---|---|---|---|
| 슬리피지 빠뜨림(0) | 놓침 0 | 놓침 0 | PEPE 28건 모두 놓침, 최대 3.80911086 |
| 두 배로 기록 | 놓침 0 | 놓침 0 | PEPE 14건 놓침, 최대 1.38242266 |
| 수량 5% 많게 잡음 | 놓침 0 | 놓침 0 | PEPE 26건 놓침, 최대 0.19045554 |
| 수량 0.1% 많게 잡음 | 놓침 0 | 놓침 0 | PEPE 28건 놓침, 최대 0.00380911 |
| 청산에 진입 비율(5배) | 놓침 0 | 놓침 0 | PEPE 13건 놓침, 최대 3.12506172 |
| 0.000001 더함(100단위) | 놓침 0 | 놓침 0 | 267건 놓침(XRP, 큰 수량, 절삭, PEPE) |
| 0.0001 더함(10,000단위) | 놓침 0 | 놓침 0 | 81건 놓침(큰 수량 XRP, DOGE, PEPE) |

방식 2가 한 체결에서 놓칠 수 있는 최대 금액은 `T(Q) × 0.00000001`, 곧 수량 1개당 0.000000005다.

| 경우(가정) | 가장 큰 수량 | `T(Q)` | 놓칠 수 있는 최대 금액 | 그 체결의 슬리피지 |
|---|---|---|---|---|
| XRP 약 2.0, 자본 10,000, 레버리지 1(실측, `supertrend-ema200-flip` 진입) | 4,040.69개 | 2,020 | 0.0000202 | 4.04553824 |
| XRP, 자본 1,000,000, 레버리지 5(실측) | 376,139.48개 | 188,070 | 0.0018807 | 372.69780811 |
| DOGE 약 0.13, 자본 1,000,000, 레버리지 5(실측) | 5,767,065.61개 | 2,883,533 | 0.02883533 | 372.67 |
| PEPE 약 0.0000089, 자본 10,000, 레버리지 1(실측) | 883,784,423.12개 | 441,892,212 | 4.41892212 | 기록 3.80911086, 체결가로는 0 |
| Evidence 정수 상한의 수량(이론) | 92,233,720,368.5개 | 46,116,860,184 | 461.17 | 해당 없음 |

- 방식 2의 놓침은 수량에 비례한다. 1개당 가격 반 단위(0.000000005)이므로, 가격 × 비율이 그보다 작은 종목(진입 비율 0.0005면
  가격 약 0.00001 이하, 청산 비율 0.0001이면 약 0.00005 이하)에서는 슬리피지 전체가 허용 오차 안에 들어가 빠뜨림을 잡지 못한다.
- 방식 1은 기록과 검사가 같은 정수를 내므로 허용 0이면 1단위 오류도 잡는다. 허용 1을 남기면 체결마다 최대 0.00000001을 놓친다.
- 두 방식 모두 비율 자체가 틀린 경우(모형이 처음부터 잘못된 비율로 체결가와 기록을 함께 만든 경우)는 잡지 못한다. 검사는 기록
  사이의 정합만 본다.

### 7.5 (e) 체결을 쓰는 다른 곳

| 소비자 | 방식 1 | 방식 2 |
|---|---|---|
| `Broker` 포트(`core_lib/ports`의 `submit` 반환형 `Fill`) | 형은 그대로, `Fill.slippage` 값만 체결가 기준이 된다 | 바뀌지 않음 |
| core-lib `Fill`, `Trade` 형 | 필드와 검증(`slippage ≥ 0`, `net_pnl` 등식) 그대로 | 바뀌지 않음 |
| 백테스트(`BacktestBroker`, `resolve_triggers`, `liquidation_fill`) | 기록이 바뀐다(7.2절) | 검사만 바뀐다 |
| 페이퍼(`wallet-service` `PaperBroker.submit`이 `execution.match`를 부른다) | 페이퍼 체결 행의 `slippage`(`wallet_repository.py` 163행)와 `AccountingSnapshot.slippage_total`(`service.py` `_snapshot` 392행)이 같은 규칙으로 바뀐다. 현금은 체결가로 움직이므로 그대로다. 정의서의 "회계 경로는 하나"와 맞는다 | 바뀌지 않음. 백테스트와 페이퍼의 기록 의미는 지금처럼 모형 값으로 같다 |
| 라이브 | 아직 구현되지 않았다(wallet-service의 Broker는 `PaperBroker`뿐이다). 설계서의 라이브 강제청산 규칙(`reference_price = price`, `slippage = 0`, `backtest_v2_detailed_design.md` 4538~4540행)은 방식 1의 식과 그대로 맞는다 | 같음(`δ = 0`) |
| web-api(`models.py`의 `slippage`, `slippage_cum`, `total_slippage`는 `DecimalString` 전달), web 화면(`trade-drawer.tsx`, `integrity-cost-tab.tsx`는 값을 그대로 보여 준다) | 새 run의 표시 값이 조금 바뀐다. 계산은 없다 | 무결성 상세 JSON에 `allowed_scaled_unit_delta`가 보인다(그대로 출력) |
| 연구 코드(`scripts/research/orange/simulator.py`) | 자체 float 슬리피지를 쓰고 두 제품 파일을 import하지 않는다. 영향 없음(시험 77건 그대로) | 같음 |

npm 시험은 돌리지 않았다. web 코드에 슬리피지 계산이 없음을 검색으로 확인했다(`apps/web/src`에서 슬리피지는 표시와 도움말뿐).

### 7.6 (f) 강제청산, 갭 체결, 수량이 깎인 체결, 현물

`<S>/exp_paths.py`가 `matcher`의 모든 체결 경로를 경로마다 4,000번(진입은 매수와 매도 8,000번) 돌렸다. 가격 0.00001234~98,765.4,
거래 금액 10^3~10^7, 8자리 기준가다.

| 경로 | 체결 수 | 기준: `δ > 1` | 기준: `δ > T(Q)` | 방식 1: 최대 `δ` | 방식 2: 실패 |
|---|---|---|---|---|---|
| 선물 시장가 진입(매수, 매도) | 8,000 | 6,428 | 0 | 0 | 0 |
| 증거금으로 수량이 깎인 진입(`qty_truncated` 4,000건 모두) | 4,000 | 3,035 | 0 | 0 | 0 |
| 현물 진입(비율 0.001) | 4,000 | 3,232 | 0 | 0 | 0 |
| 손절, 봉 안(롱, 숏) | 8,000 | 6,468 | 0 | 0 | 0 |
| 손절, 갭(`gap_filled` 모두, 비율 2배) | 8,000 | 6,463 | 0 | 0 | 0 |
| 익절, 봉 안(롱, 숏) | 8,000 | 6,476 | 0 | 0 | 0 |
| 익절, 갭 | 8,000 | 6,465 | 0 | 0 | 0 |
| `resolve_triggers`의 강제청산(롱, 숏) | 8,000 | 6,453 | 0 | 0 | 0 |
| 펀딩 소진 강제청산 `liquidation_fill` | 4,000 | 3,223 | 0 | 0 | 0 |

- 세 변형에서 (경로, 체결가, 수량, 기준가)의 digest가 같다. 두 방식 모두 체결가를 바꾸지 않는다.
- 실제 `Engine` 실행에서도 갭 체결(시나리오당 1~43건)과 수량 절삭(최대 76건)이 있었고 두 방식 모두 `passed`였다. 진입 거부
  (`entry_rejected`)는 어느 시나리오에서도 생기지 않았다.

## 8. 이슈 본문에서 부정확했던 것과 새로 드러난 것

### 8.1 이슈 본문과 다른 점

| # | 이슈의 내용 | 확인한 사실 |
|---|---|---|
| 1 | 기록은 `apply`가 `거래 금액 × 비율`을 반올림한 값이고 "반올림하지 않은 값과 0.000000005 이내로 같다" | 그 앞에서 `_execution_price`가 거래 금액 자체를 먼저 반올림한다(matcher.py 167행). 그래서 모형 값과의 차이는 최대 `0.5 + 0.5 × 비율` 단위, 곧 0.000000005 × (1 + 비율)이다. 결론에는 영향이 없다. |
| 2 | "기준가와 비율의 곱이 소수 8자리 안에 드는 체결(호가 단위 가격에 체결되는 진입과 신호 청산)에서는 반올림이 없어 드러나지 않는다", "실패한 체결은 모두 `STOP_LOSS`나 `TAKE_PROFIT`이다" | 호가 단위의 소수 자릿수와 비율의 소수 자릿수 합이 8 이하일 때만 맞다. 호가가 0.00001인 DOGE에서는 진입 5건이 실패했고(7.2절), 8자리 가격(`raw`)에서는 진입, 신호 청산, `END_OF_DATA`도 실패한다. 표준 슬리피지 경로(스프레드와 충격)는 비율 자체가 긴 소수라 진입도 걸린다. |
| 3 | 연구 거래 목록에 같은 식을 적용하면 "ETH 89건 중 1건" | 같은 조합(`4h-A-50-G1-D1-X3`), 자본 10,000, 위험 1%로 다시 세면 BTC 0/91, SOL 59/73, XRP 93/94는 같고 ETH는 0/89다. ETH의 최대 `δ`는 1이다(`<S>/research/research_trades.json`, 갭 배수 1과 2 모두). |
| 4 | "#69의 새 전략(`signal-exit-atr`)" | `signal-exit-atr`는 전략이 아니라 자금 관리 정책의 id다(`trading_plugins/money_management/signal_exit_atr.py`). 이 브랜치에 #69의 전략은 없어 재현에는 `supertrend-ema200-flip`을 이 정책으로 돌렸다. |
| 5 | 방식 2는 "기록되는 슬리피지와 손익은 그대로" | 맞다. 다만 `cost_once`가 뒤집히는 실행의 Evidence 해시는 바뀐다(7.3절). 판을 올리지 않으면 그 실행을 다시 돌릴 때 `mismatched`가 된다. |
| 6 | 표의 `supertrend-ema200-flip` "체결 28건", "8, 8건 실패" | 기록된 설정으로는 42건, 13건과 16건이다. 이슈가 이 전략의 자금 관리 설정을 적지 않아 재현할 수 없다. `donchian-breakout-atr`의 28건, 12건, 13건은 그대로 재현된다. |

### 8.2 새로 드러난 것(이 이슈의 범위 밖)

가격 × 비율이 가격 한 단위(0.00000001)의 절반보다 작으면 `_execution_price`의 체결가가 기준가에서 움직이지 않는다. 합성 PEPE
실행에서는 28건 모두 그랬다(예: 기준가 0.00000894, 수량 695,198,081.26개, 모형 슬리피지 3.10753542, 체결가는 기준가와 같다).
지금은 순손익이 이 모형 슬리피지를 빼지만 평가액은 낸 적이 없어서, 실행 하나에서 57.53 USDT가 어긋난다. 방식 1은 기록을 0으로
만들어 장부를 맞추지만 모형 비율이 체결에 닿지 않았다는 사실 자체는 고치지 않는다. 방식 2는 기록에 낸 적 없는 비용을 남긴다.
바이낸스 선물은 이런 종목을 `1000PEPEUSDT`처럼 1,000배 묶음으로 상장하므로 선물에서는 드물지만, 현물이나 다른 거래소에서는 생긴다.
가격 격자와 호가 단위의 문제이므로 별도 이슈로 다루기를 제안한다.

## 9. 실험 파일

| 파일 | 내용 |
|---|---|
| `<S>/exp_runs.py` | 실제 `Engine`과 `BacktestEvidenceSink`로 시나리오 실행, 실행마다 두 번 돌려 해시 비교 |
| `<S>/exp_bound.py`, `<S>/exp_bound_extreme.py` | 3절 한계의 무작위, 적대적, 극단 검증과 실제 `_slippage_failures` 대조 |
| `<S>/exp_paths.py` | `matcher`의 모든 체결 경로 |
| `<S>/exp_missed.py` | 7.4절 오류 주입 |
| `<S>/exp_research_trades.py` | 8.1절 3번 재계산 |
| `<S>/compare.py`, `<S>/compare.txt` | 7.2절과 7.3절의 변형 간 비교 |
| `<S>/baseline/`, `<S>/method1/`, `<S>/method1_exact/`, `<S>/method2/`, `<S>/baseline_after/` | 변형별 pytest 출력, 실행 결과 JSON과 요약 |
| `<S>/patches/` | 실험에 쓴 세 수정의 patch |
| `<S>/orig/` | 되돌림에 쓴 원본 사본과 SHA-256 |

## 10. 시험 계획 초안(구간 2에서 고른 방식만 남겨 확정)

| 경로 또는 분기 | 방식 1의 시험 | 방식 2의 시험 | 기대 결과 |
|---|---|---|---|
| 5.2절 체결 경로 전부, 5.3절 "방식 1" 분기 | 새 core-lib 시험: 진입, 절삭 진입, 현물, 손절과 익절(봉 안, 갭), 두 강제청산에서 `slippage == quantize_amount(abs(price − reference_price) × quantity)` | 해당 없음 | 모든 경로에서 같음 |
| 5.3절 `P = R` 분기 | 새 시험: 비율 × 가격 < 반 단위일 때 기록 0 | 해당 없음 | 기록 0 |
| 5.4절 통과 분기, SOL과 XRP의 손절과 익절 | 새 회귀 시험: 실제 `Engine`, 호가 단위 합성 시세, SOL·XRP·BTC·ETH | 같음 | `passed` |
| 5.4절 실패 분기 | 기존 `test_integrity_audit_is_fail_closed_for_grid_indicator_source_and_slippage`, 새 시험: `E ± 1`이면 실패(허용 0) | 기존 시험, 새 시험: `E ± T(Q)`는 통과, `E ± (T(Q) + 1)`은 실패, 상세에 `allowed_scaled_unit_delta` | 경계 안은 통과, 밖은 실패 |
| 3절 한계 | 해당 없음 | 새 성질 시험: 무작위 `R, S, Q`에서 `δ ≤ T(Q)`, 그리고 `δ = T(Q)`인 고정 사례 | 위반 0 |
| 평가액 대조 | 새 시험: `abs(최종 평가액 − (초기 자본 + 순손익 합))`이 작은 상한 이하 | 해당 없음(차이가 남는다) | 상한 이하 |
| 5.5절 판 | `test_evidence_schema.py`의 판 단언과 `_EVIDENCE_GOLDEN_HASHES`의 새 판 항목 | 같음 | 새 판에서 고정 해시 일치 |
| 기존 골든 | `test_trade_money_golden.py`, 고정 해시의 이전 판 항목 | 같음 | 그대로 |

## 11. 하지 않는 것

- 손절 기준점(#93), 호가 단위 반올림, #69의 작업.
- 8.2절의 가격 격자 문제를 고치는 일(별도 이슈 제안).
- 검사에 방향 검사(매수 체결가 ≥ 기준가)를 더하는 일. 두 방식 모두 지금처럼 방향을 보지 않는다.
- `slippage.apply`의 식이나 반올림 순서를 바꾸는 일. 체결가는 두 방식 모두 지금과 같다.
- 데이터베이스에 저장된 run을 다시 쓰거나 다시 검사하는 일.

## 12. 닫는 조건(구간 1)

- 이 문서가 두 방식을 같은 기준(a~f)으로 실측 비교하고 추천을 적는다.
- 실험용 제품 코드 변경이 모두 되돌려져 `git status --porcelain --untracked-files=all`에 이 문서, `.claude/OBJECTIVE.md`,
  `.env.bak-m4pro`만 보인다.
- 사용자가 방식을 고른다. 고른 뒤의 닫는 조건은 `.claude/OBJECTIVE.md`의 구간 2를 따른다.

## 13. 비교표(비개발자용)

| 물어볼 것 | 방식 1: 기록을 정의에 맞춘다 | 방식 2: 허용 오차를 수량에 맞춘다 |
|---|---|---|
| 무엇을 고치나 | 체결 하나에 적는 슬리피지를, 실제 체결 가격이 기준 가격에서 벌어진 만큼으로 적는다. | 적는 값은 그대로 두고, 검사가 수량이 많을수록 조금 더 너그럽게 본다. |
| SOL, XRP 실행이 통과하나 | 통과한다. | 통과한다. |
| 지금 있는 시험이 깨지나 | 깨지지 않는다(0건). | 깨지지 않는다(0건). |
| 최종 자산 금액이 바뀌나 | 바뀌지 않는다. | 바뀌지 않는다. |
| 거래별 손익 숫자가 바뀌나 | 수량이 1개 이상인 체결에서 아주 조금 바뀐다. XRP 실행 하나에서 0.00004달러쯤이다. 아주 싼 코인(PEPE 같은)은 크게 바뀐다(57달러). | 바뀌지 않는다. |
| "손익을 다 더한 값"과 "최종 자산"이 맞아떨어지나 | 맞아떨어진다(어긋남 0.00000008달러 이하). | 지금처럼 어긋난다. XRP 0.00004달러, 큰 자본 DOGE 0.03달러, PEPE 57.53달러. |
| 잘못 적힌 슬리피지를 잡아내나 | 가장 작은 단위(0.00000001달러) 오류까지 다 잡는다. | 보통 코인에서는 아주 작은 오류만 놓친다(XRP 체결 하나에 최대 0.0000202달러). 아주 싼 코인에서는 슬리피지를 통째로 빠뜨려도 놓친다(PEPE 3.81달러). |
| 예전에 돌린 실행을 다시 돌려 비교하면 | 수량 1개 이상 체결이 있던 실행은 숫자가 달라져 "결과가 다르다"고 나온다. 기록 형식 번호를 올려야 한다. | 예전에 실패했던 실행만 달라진다. 이것도 기록 형식 번호를 올려야 한다. |
| 다른 곳에 미치는 영향 | 모의 투자(페이퍼) 지갑 기록의 슬리피지 숫자도 같은 규칙으로 바뀐다. | 백테스트 검사만 바뀐다. |
| 나중에 호가 단위 반올림을 넣을 때 | 그대로 맞는다. | 허용 오차를 다시 계산해야 하고, 그때는 오차가 너무 커져 검사가 거의 쓸모없어진다. |
| 설계서에 적을 것 | 슬리피지를 체결 가격에서 구한다는 한 줄, 검사의 "일치"는 정확히 같음이라는 한 줄. | 허용 오차 식과 그 근거, 기록이 모형 값이라는 설명. |

## 14. 추천

**방식 1을 추천한다. 검사는 정확히 일치(허용 0)로 좁히고, `EVIDENCE_SCHEMA_VERSION`을 `1.13.0`으로 올린다.**

까닭:

1. 두 설계서의 정의(`slippage = |price − reference_price| × quantity`가 체결가에서 구성적으로 성립)를 그대로 지킨다. 방식 2는
   정의 쪽을 "근사"로 고쳐야 한다.
2. 장부가 맞는다. 순손익 합과 최종 평가액의 어긋남이 반올림 수준(측정 최대 0.00000008)으로 줄고, 방식 2에서는 수량에 비례해
   남는다(PEPE 57.53).
3. 사각지대가 없다. 기록과 검사가 같은 정수를 내므로 허용 0이 성립하고, 주입한 오류를 하나도 놓치지 않았다. 방식 2는 아주 싼
   종목에서 슬리피지 전체를 놓친다. 수수료, 슬리피지, 펀딩 합은 정확히 맞아야 한다는 `decimal-arithmetic-discipline`의 원칙과도
   맞는다.
4. 앞으로의 변경에 강하다. 호가 단위 반올림이 들어와도 기록이 체결가를 따르므로 다시 유도할 것이 없다.
5. 기존 시험과 골든 값이 하나도 바뀌지 않았고, 바꾸는 코드는 한 줄이다.

치르는 비용:

- 수량 1개 이상인 체결의 슬리피지와 순손익이 반올림 차이만큼 바뀐다(XRP 실행에서 0.00004, PEPE 같은 종목은 크게).
  최종 평가액은 바뀌지 않는다.
- 판을 올려야 한다. 모든 설정의 이전 run이 결정성 비교에서 빠진다. 이 비용은 방식 2도 같다.
- 페이퍼 지갑의 슬리피지 기록도 같이 바뀐다. 회계 경로를 하나로 둔다는 설계와 맞는 변화다.
- 8.2절의 가격 격자 문제가 기록에 0으로 드러난다. 이것은 숨기던 사실이 보이는 것이고, 별도 이슈로 다루기를 제안한다.

방식 2가 나은 경우: 이미 저장된 실행의 순손익을 한 자리도 바꾸지 않는 것이 가장 중요하고, 아주 싼 종목을 다루지 않으며,
호가 단위 반올림을 넣을 계획이 없다면 방식 2가 변경이 더 좁다. 이 경우 허용치는 `T(Q)`를 그대로 쓰고, 1개 미만 수량에서 지금보다
엄격해지지 않게 하려면 `max(1, T(Q))`를 쓴다.
