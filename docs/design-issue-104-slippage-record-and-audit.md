# 이슈 #104 설계: 체결 슬리피지를 확정된 체결가에서 기록하고 `cost_once`는 정확히 일치를 요구한다(방식 1)

- 이슈: GitHub issue #104 `[33] 체결 슬리피지의 기록 방식과 무결성 검사의 계산 방식을 맞춘다`
- 브랜치: `fix/issue-104-slippage-record-and-audit`
- 단계: 2(설계) 구간 2, 2026-12-17. 사용자가 구간 1의 비교에서 방식 1(기록을 정의에 맞춘다)을 골랐다(0절). 이 문서는
  방식 1의 최종 구현 설계이고, Codex 설계 검토(14절)를 반영한 판이다. 구간 1의 비교 측정과 방식 2는 12절에 짧은 기록으로만
  남긴다. 구간 1의 전체 비교는 커밋 `80c82dc`의 이 파일에 있다(`git show 80c82dc:docs/design-issue-104-slippage-record-and-audit.md`).
- 분류: **money-path**(`.claude/OBJECTIVE.md`). 체결 기록(`Fill.slippage`)과 Evidence 무결성 검사(`cost_once`)가 바뀐다.
  설계는 Opus 5.5 xhigh, 구현은 Opus 5.5다.
- 줄 번호는 HEAD `80c82dc` 기준이다. 제품 코드는 `db8602d`와 같다. 인용은 파일 이름과 함수 이름을 먼저 쓴다.
- scratch 디렉터리: `<S>`는 `/private/tmp/claude-501/s/948627105303/scratchpad`(구간 1), `<S2>`는 `<S>/seg2`(구간 2), `<R2>`는
  `<S2>/r2`(검토 반영)다. 실험은 제품 코드 세 파일을 잠시 고쳤다가 `<S2>/orig/`의 사본으로 되돌렸고, 되돌릴 때마다
  `shasum -a 256 -c <S2>/orig/sha256.txt`가 세 파일 모두 OK였다. PostgreSQL에는 연결하지 않았고, `-m integration`이나
  `-m acceptance`로 돌린 시험은 없다.
- 낱말: Evidence는 금액, 가격, 수량을 10^8을 곱한 정수로 저장한다. 이 문서에서 **단위**는 그 정수의 1, 곧 0.00000001이다.
  **모형 금액**은 `slippage.apply`가 낸 슬리피지 금액의 크기다. **저장 피연산자**는 `Fill`이 저장하는 값, 곧
  `quantize_price(reference_price)`, 체결가 `price`, `quantize_amount(quantity)`다. **체결가가 정하는 금액**은 저장 피연산자로
  구한 `quantize_amount(abs(price − reference_price) × quantity)`다.

## 0. 사용자 결정과 범위

| # | 결정(사용자, 2026-12-17, 다시 열지 않는다) | 이 설계에서의 자리 |
|---|---|---|
| 1 | `Fill.slippage = quantize_amount(abs(price − reference_price) × quantity)`로 기록하고, `_slippage_failures`의 허용치는 0(정확히 일치)이다. `EVIDENCE_SCHEMA_VERSION`을 `1.13.0`으로 올리고 새 판의 고정 해시 네 개를 더한다(계획된 변경, 이전 판 항목은 그대로 둔다). paper 지갑의 슬리피지 기록도 같은 식으로 바뀐다(사용자에게 알렸다). 그 밖의 골든 값이나 기존 시험 결과가 바뀌면 멈추고 보고한다. | 3절, 6절 |
| 2 | 두 설계서에 지원 대상에서 빼는 경우를 적는다. (a) 실행 구간 1분봉 저가의 최솟값이 0.001 USDT 이하인 종목, (b) 체결 하나의 수량이 67,108,864개(2^26)를 넘는 실행. 근거를 함께 적고, 프로그램이 자동으로 막지 않는다고 적는다. 코드 장치와 새 이슈는 만들지 않는다. | 4.8절, 8절, 9.2절 |
| 3 | 구간 1 판 8절의 "별도 이슈 제안" 문장을 지원 범위 규칙으로 바꾸고 수량 문제를 더한다. 8.1절 3번(ETH 1/89와 0/89)은 경계 거래 하나의 수량 처리 차이로 적는다. | 9절 |

결정 1의 식은 `Fill`에 저장되는 피연산자로 계산한다(3.1절). 가격이 소수 8자리보다 긴 기준가가 들어오면 `Fill`은 그 기준가를
8자리로 반올림해 저장하므로, 저장 전의 기준가로 계산하면 같은 행의 검사와 어긋난다(14절의 17번). 체결가 계산은 바꾸지 않는다.
조정자가 이 해석이 결정 1 안이라고 확인했다.

| 항목 | 내용 |
|---|---|
| 범위 밖 | 손절 기준점(#93), 호가 단위 반올림, #69의 작업 |
| 데이터베이스 | PostgreSQL 쓰기 없음. 새 시험은 PostgreSQL에 연결하지 않는다. Engine 시험은 `tmp_path`의 일회용 SQLite Evidence 파일을 만들고 지운다. |
| push | 코드 리뷰와 인수 시험 뒤 push 승인 요청 단계에서 멈춘다. |

## 1. 지금 잘못된 것

체결 하나의 슬리피지가 기록될 때와 검사될 때 서로 다른 식으로 구해진다.

| 자리 | 코드 | 하는 일 |
|---|---|---|
| 기록 1 | `services/core-lib/core_lib/execution/matcher.py` `_execution_price`(151~178행), 167행 | 기준 거래 금액을 8자리로 반올림한다(`reference_notional = quantize_amount(reference_price * quantity)`). |
| 기록 2 | `services/core-lib/core_lib/costs/slippage.py` `apply`(65~87행), 86~87행 | 모형 금액 `quantize_amount(notional * rate)`에 매수면 +, 매도면 −를 붙인다. |
| 기록 3 | `matcher.py` `_execution_price` 175행 | 체결가를 `quantize_price(reference_price + signed_slippage / quantity)`로 확정한다. |
| 기록 4 | `matcher.py` `_fill`(96~148행), 141행 | `Fill.slippage = abs(signed_slippage)`. 확정된 체결가가 아니라 모형 금액을 기록한다. |
| 검사 | `services/backtest-service/backtest_service/adapters/evidence_sink.py` `BacktestEvidenceSink._slippage_failures`(697~723행), 714행 | 저장된 스케일 정수로 `expected = round_half_even(abs(p − r) × q / 10^8)`를 구하고 `abs(stored − expected) > 1`이면 실패로 센다. |

모형 금액과 체결가가 정하는 금액은 따로 반올림되므로, 수량이 몇 개 이상인 체결에서는 1단위보다 크게 벌어질 수 있고 SOL과 XRP
가격대의 정상 실행이 `diagnostic_only`가 된다. 현금과 평가액은 체결가로 움직이고(`services/backtest-service/backtest_service/engine/engine.py`
`Engine._apply_fill`) 순손익은 기록된 슬리피지를 빼므로(`Engine._complete_trade` 1570행), 같은 차이만큼
`최종 평가액 − (초기 자본 + 순손익 합)`도 0에서 벗어난다.

설계서는 이미 방식 1을 정하고 있다. 코드가 설계서와 다르다.

| 설계서 자리 | 지금 적힌 내용 |
|---|---|
| `docs/fullspec/backtest_v2_detailed_design_database.md` §5.3.3 `EXECUTION`의 `slippage` 열(1757행) | 확정된 체결가와 기준가의 차이에 절대값을 취해 수량을 곱한 값이며 이 관계가 구성적으로 성립한다. |
| 같은 문서 §5.3.3 `EXECUTION` "무엇이 1차값인가"(1792~1796행) | 장부에 남는 슬리피지는 모형 금액이 아니라 확정된 체결가에서 다시 계산한 값이고, 모형의 산출은 체결가를 만드는 입력으로만 쓴다. |
| 같은 문서 §5.3.1 저장 규약(1002~1003행) | 등식 비교의 허용 오차는 최하위 한 단위(10^−8)로 둔다. 지금 코드의 허용치 1이 이 일반 규칙과 맞는다. |
| 같은 문서 §5.3.3 `INTEGRITY_CHECK`의 `cost_once`(2108행) | 각 체결의 슬리피지가 체결가와 기준가의 차이의 절대값에 수량을 곱한 값과 일치해야 한다. |
| `docs/fullspec/backtest_v2_detailed_design.md` §4.1.1 `Fill`의 `reference_price`(1364~1368행) | `slippage = |price − reference_price| × quantity`가 체결가에서 구성적으로 성립해야 한다. |
| 같은 문서 §4.1.1 `Fill`의 불변식(1378행) | "없음" |

**구간 1 판이 틀린 것.** 구간 1 판 1절은 두 설계서의 정의에 "허용 오차는 적혀 있지 않다"고 적었다. 이것은 불완전했다.
데이터베이스 설계서 §5.3.1(1002~1003행)에 한 단위 허용 오차의 일반 규칙이 있고, 같은 문서의 `EXECUTION` 정의(1757행,
1792~1796행)는 이미 방식 1을 적고 있다. 결정 1의 허용 0은 §5.3.1과 다르므로 4단계에서 예외를 적는다(8.2절).

## 2. 확인한 사실

| # | 사실 | 근거 |
|---|---|---|
| 1 | 3절의 제품 코드 변경(검토 반영판)을 넣고 저장소 루트 `.venv/bin/python -m pytest services -q`를 돌리면 2,717건 통과, 2건 실패, 64건 건너뜀, 17건 선택 해제다. 실패한 둘은 판을 말하는 시험뿐이다: `test_engine_and_harness.py::test_hashed_evidence_content_is_pinned_to_its_schema_version`(새 판의 고정 해시 항목이 아직 없다)과 `test_evidence_schema.py::test_schema_creates_15_basic_and_7_extension_strict_tables`(232행의 판 단언). 검토 전 초안(저장 전 기준가로 계산)도 같은 결과였다. | `<R2>/pytest_services_planned2.txt`, `<S2>/pytest_services_planned.txt` |
| 2 | 같은 변경에서 판만 `1.12.0`으로 두면 판 고정 해시 시험, 이전 판 고정 해시 시험, `test_integrity_audit_is_fail_closed_for_grid_indicator_source_and_slippage`가 모두 통과한다. 네 고정 fixture는 슬리피지 비율이 0이라 해시 대상 내용이 바뀌지 않는다. | 실행 출력 "3 passed" |
| 3 | 판을 `1.13.0`으로 올리면 네 해시는 6.1절의 값이다. 제품 코드를 HEAD로 두고 판만 올려도 같은 값이 나온다. | `<S2>/plugin/pinprobe.py` |
| 4 | 6절의 새 시험 34건을 scratch 원형으로 만들어 HEAD, 변경 뒤, 이름 붙인 변이 여섯에서 돌렸다. 결과는 6.4절이다. 변경 뒤에는 34건 모두 통과한다. | `<R2>/out_*.txt` |
| 5 | 기록 식과 검사 식이 같은 정수를 내는지 무작위로 비교했다. 300,000쌍을 만들어 거래 금액 한도를 넘는 386쌍을 건너뛰고 299,614쌍을 비교했으며 불일치는 0이었다. 곱 `abs(p − r) × q`의 자릿수는 관찰된 최댓값이 26이다. 이 표본은 상한까지의 전 범위를 덮지 않으므로, 일치의 근거는 3.4절의 증명이다. | `<S2>/identity.py`, `<R2>/identity_count.py` |
| 6 | 제품 코드에서 `Fill`을 만드는 곳은 `matcher._fill`(132행) 하나다. Engine은 `replace(fill, exit_reason=pending.exit_reason)`(`engine.py` 645행)과 구간 종료 정리의 `replace`(790~793행)로 청산 사유만 바꾼다. 그러므로 백테스트 Evidence의 모든 `EXECUTION.slippage`는 `_fill`에서 온다. | `git grep "Fill("` |
| 7 | 저장소 어디에서도 Decimal 문맥을 바꾸지 않는다(`getcontext`, `localcontext`, `setcontext`, `decimal.Context` 검색 결과 없음). | 검색 |
| 8 | 실행 중에 주문, 수량, 현금을 정하는 판단은 거래의 순손익이나 슬리피지를 읽지 않는다. 그래서 방식 1은 체결가, 수량, 현금, 평가액, 뒤의 체결을 바꾸지 않는다(구간 1에서 세 변형의 체결 digest가 같았다). 순손익에서 나오는 값들(5절)은 바뀔 수 있다. | 검색, 구간 1 판 7.2절 |
| 9 | `_fill`이 받는 기준가는 8자리가 아닐 수 있다. 내보낸 `liquidation_fill`에 롱 수량 4개, 기준가 1.000000004, 청산 비율 0.0001을 주면 체결가는 0.99990000이고 `Fill`은 기준가를 1.00000000으로 저장한다. 저장 전 기준가로 계산하면 0.00040002, 저장된 값으로 검사하면 0.00040000이다. 내장 Engine은 보호 수준과 펀딩 정산 가격을 8자리로 넣으므로 표준 Engine 실행에서는 재현되지 않는다. | 조정자 재현, `<R2>/test_matcher_r2.py`의 원형과 변이 M1 |
| 10 | 가격 격자의 예시. 1개당 체결가 반올림 오차는 최대 0.000000005이고 1개당 모형 슬리피지(가격 × 비율)에 대한 비율은 `0.000000005 ÷ (가격 × 비율)`이다. 무작위 표본에서 가격 0.001의 최대는 청산 5.26%(표본 가격 0.00095), 진입 1.05%였다. 다만 모형 금액은 거래 금액 전체에서 따로 반올림되므로 이 값은 상한이 아니다. 기준가 0.00100001, 수량 1.05개, 청산 비율 0.0001에서 모형은 11단위, 기록은 10단위(9.09%)이고, 기준가 0.00004999, 수량 1.9개에서는 모형이 1단위로 올라가 체결가가 한 단위 움직이고 기록은 2단위다. 기준가 100, 수량 0.00000001개, 진입 비율 0.0005에서는 모형 금액이 0으로 반올림되어 체결가가 움직이지 않고 기록도 0이다. | `<S2>/low_price.json`, `<R2>/grid_examples_annotated.txt` |
| 11 | 관리자가 본 수량 문제를 재현했다. 호가 단위로 반올림한 합성 경로를 10^−7배 해 시작가를 0.00001로 두고 `supertrend-ema200-flip`을 `manual`(레버리지 1, `reward_risk` 2.0, `atr_stop_multiple` 1.5), 자본 10,000, 위험 1%로 돌리면, 진입 836,609,029.16666667개가 신호 청산에서 836,609,029.16666660개로 체결되어 0.00000007개가 남는다. 그 잔량이 기준가 0.00000859의 `STOP_LOSS`로 체결될 때 `EXECUTION.notional`이 0이 되어 `sqlite3.IntegrityError: CHECK constraint failed: notional > 0`(`evidence_schema.py` 383행)로 실행이 멈춘다. `float(836609029.16666667)`의 `str`은 `"836609029.1666666"`이다. | `<S2>/repro_2p26.py`, `<S2>/repro_2p26.json` |
| 12 | `to_decimal(float(q))`가 8자리 수량 `q`를 바꾸는지 셌다. 2^24 이상 2^26 미만의 무작위 400,000건과 2^26 바로 아래 1,000,000개 전부는 하나도 바뀌지 않았고, 2^26 자체도 그대로 돌아온다. 2^26 바로 위 1,000,000개 가운데 328,911개가 1단위 바뀌었고(위로도 아래로도), 2^27 이상 2^30 미만에서는 최대 11단위 바뀌었다. float 간격은 2^26 이상 2^27 미만에서 2^−26(약 0.0000000149)이고 그 위로 갈수록 커진다. | `<S2>/float_bound.json` |
| 13 | 위로 바뀐 청산 주문(보유 67,108,864.57646459개, 주문 67,108,864.57646460개)은 `PositionBook.apply`에서 `ValueError: cannot reduce more than the position quantity`(`services/core-lib/core_lib/types/position.py` `Position.reduce_quantity` 104~105행)가 된다. PositionBook 수준에서 확인했다. | `<S2>/round_up.txt` |
| 14 | 8.1절 3번의 ETH 경계 거래를 다시 셌다(9.1절). | `<S2>/eth_recount.txt` |
| 15 | 가격 하한이나 수량 상한을 검사하는 코드는 없다(`services`에서 `67108864`, `2 ** 26`, `1 << 26`, `min_price`, `max_quantity` 검색 결과 없음). 지원 범위 규칙은 문서로만 존재한다. | 검색 |

## 3. 바꾸는 것: 제품 코드

### 3.1 `matcher._fill`(변경)

```python
# services/core-lib/core_lib/execution/matcher.py  _fill (96~148행)
    actual_price, _ = _execution_price(        # 변경: 두 번째 값(부호 있는 모형 금액)은 쓰지 않는다
        order,
        reference_price,                       # 그대로: 체결가는 지금처럼 받은 기준가로 계산한다
        quantity,
        cost_model,
        gap_filled=gap_filled,
    )
    # The model's amount only moves the price. The record is what the settled price implies,
    # computed from the reference price and quantity exactly as Fill stores them, so
    # abs(price - reference_price) * quantity holds exactly for every recorded fill.
    stored_reference = quantize_price(reference_price)                                        # 신규
    stored_quantity = quantize_amount(quantity)                                               # 신규
    slippage_cost = quantize_amount(abs(actual_price - stored_reference) * stored_quantity)   # 신규
    fee = ...                                  # 그대로
    ...
    return Fill(
        ...,
        reference_price=reference_price,       # 그대로: Fill.__post_init__이 quantize_price로 저장한다
        price=actual_price,                    # 그대로: 이미 quantize_price의 결과다
        quantity=quantity,                     # 그대로
        slippage=slippage_cost,                # 변경: 지금은 abs(signed_slippage) (141행)
        ...,
    )
```

- `quantize_price`와 `quantize_amount`는 `matcher.py`가 이미 import한다(23행). 둘 다 `services/core-lib/core_lib/types/money.py`의
  소수 8자리 `ROUND_HALF_EVEN`이다. `Fill.__post_init__`(`services/core-lib/core_lib/types/fill.py` 36~40행)은 같은 함수로
  기준가, 체결가, 수량, 슬리피지를 다시 반올림하므로 저장 피연산자는 위 계산의 피연산자와 같다.
- `_execution_price`의 반환형과 `match`의 두 호출(320~326행, 349~355행)은 그대로다.

### 3.2 `BacktestEvidenceSink._slippage_failures`(변경)

```python
# services/backtest-service/backtest_service/adapters/evidence_sink.py  _slippage_failures (697~723행)
    def _slippage_failures(self) -> list[dict[str, int]]:
        """List fills whose stored slippage is not the amount their price implies.      # 신규 docstring

        The matcher records ``quantize_amount(abs(price - reference_price) * quantity)``
        from the stored operands, the same half-even rounding of the same values, so the
        two agree exactly and a difference of even one scaled unit is a failure.
        """
        ...                                                     # 질의와 expected 계산은 그대로
            delta = abs(stored - expected)
            if delta != 0:                                      # 변경: 지금은 delta > 1 (714행)
                failures.append({...})                          # 키 네 개 그대로
        return failures
```

### 3.3 `EVIDENCE_SCHEMA_VERSION`(변경)

```python
# services/backtest-service/backtest_service/adapters/evidence_schema.py  13행
EVIDENCE_SCHEMA_VERSION: Final = "1.13.0"     # 변경: "1.12.0"
```

판 문자열은 해시 대상(`BACKTEST_RUN_LOCAL.evidence_schema_version`)이라 판을 올리면 모든 run의 해시가 바뀐다. 해시 대상
내용은 체결가가 정하는 금액이 모형 금액과 다른 체결이 하나라도 있거나 검사 결과가 달라지는 run에서만 바뀐다. 기준가가 소수
8자리인 체결(내장 Engine의 체결)에서 수량 1개 이상은 그런 체결이 생길 수 있는 조건일 뿐이다(`services/backtest-service/tests/test_trade_money_golden.py`는 50개를 거래하지만 두 식
모두 3.02다). 판을 올리지 않으면 내용이 바뀐 설정을 다시 돌릴 때 옛 run과 비교되어 `deterministic`이 실패한다.

### 3.4 불변식과 증명

- **기록 불변식.** 모든 체결에서 `Fill.slippage = quantize_amount(abs(Fill.price − Fill.reference_price) × Fill.quantity)`다.
  세 피연산자는 `Fill`이 저장한 값이다. 모형 금액은 체결가를 정하는 입력으로만 쓴다.
- **기록과 검사가 같은 정수를 내는 까닭.** `p`, `r`, `q`를 저장 피연산자의 스케일 정수라 하자. `_fill`의
  `abs(P − R) × Q`는 계수가 `abs(p − r) × q`이고 지수가 −16인 Decimal이며, `_slippage_failures`의
  `Decimal(abs(p − r)) × Decimal(q) / Decimal(10^8)`은 같은 계수를 10의 거듭제곱으로 정확히 나눈 값이다. 둘 다 그 값을 단위
  격자에 `ROUND_HALF_EVEN`으로 한 번 반올림한다. 남는 조건은 곱이 Decimal 기본 문맥의 28자리 안에서 정확한가이다.
  Evidence는 스케일 정수가 `MAX_SQLITE_INTEGER = 2^63 − 1`을 넘으면 기록하지 않는다(`evidence_schema.py` 17행,
  `scale_decimal` 970~981행). 기록된 슬리피지가 이 한도 안이면 정확한 값 `abs(p − r) × q / 10^8`은 2^63보다 작고, 따라서
  `abs(p − r) × q`는 2^63 × 10^8(약 9.2 × 10^26)보다 작아 27자리 이하다. 곱은 반올림 없이 정확하고, 어떤 코드도 Decimal 문맥을
  바꾸지 않는다(2절의 사실 7). 그러므로 Evidence에 기록되는 모든 체결에서 차이는 0이고, 이 일치는 가격대나 지원 범위와
  상관없다. 매도 체결은 체결가가 정하는 금액이 체결 금액보다 클 수 있으므로 증명의 한도는 체결 금액이 아니라 기록된 슬리피지다.
- **기준가가 소수 8자리인 체결의 차이 한도.** 내장 Engine은 모든 기준가를 소수 8자리로 넣는다(2절의 사실 9). 이때 모형 금액과
  체결가가 정하는 금액의 차이는 `⌊(Q + 10^8) / (2·10^8)⌋` 단위 이하이고(구간 1 판 3.3절), `Q < 10^8`(1개 미만)이면 0이다.
  BTC 가격대 Engine 실행의 기록이 바뀌지 않는 까닭이다. 이 한도는 8자리가 아닌 기준가를 내보낸 matcher 함수에 직접 넣는 경우에는
  성립하지 않는다(`liquidation_fill`에 롱 수량 0.8개, 기준가 0.001062516, 청산 비율 0.0001을 주면 모형 9단위, 기록 10단위,
  `<R2>/sub_one_offgrid.txt`).
- **방향.** `Fill.slippage`는 지금처럼 0 이상의 크기다. 검사는 지금처럼 방향을 보지 않는다.

### 3.5 판과 규칙을 말하는 곳의 전체 목록(4단계에서)

| 파일과 줄 | 지금 | 4단계에서 |
|---|---|---|
| `services/backtest-service/backtest_service/adapters/evidence_schema.py` 13행 | `"1.12.0"` | `"1.13.0"` |
| `services/backtest-service/tests/test_evidence_schema.py` 232행 | `assert EVIDENCE_SCHEMA_VERSION == "1.12.0"` | `"1.13.0"` |
| `services/backtest-service/tests/test_engine_and_harness.py` 3810~3853행(`_EVIDENCE_GOLDEN_HASHES`) | `"1.6.0"`~`"1.12.0"` | `"1.13.0"` 항목을 더한다(6.1절). 기존 항목은 고치지 않는다. |
| 같은 파일 3909~3910행(`test_hashed_evidence_content_is_pinned_to_its_schema_version` docstring) | "Version 1.12.0 adds ENTRY_LIQUIDATION_CHECK, …" | 뒤에 더한다: "Version 1.13.0 records each fill's slippage from its settled price and audits it exactly; the pinned fixtures charge no slippage, so only the recorded version string moves these pins." |
| `docs/fullspec/backtest_v2_detailed_design.md` 4172행 | "현재 Evidence 스키마 판은 `1.12.0`이며" | `1.13.0`(15, 7, 22개는 그대로) |
| 같은 문서 4132~4136행(`EvidenceSQLite` 클래스 다이어그램) | `+evidence_schema_version 1.5.0`, `+basic_tables 14` | `1.13.0`, `15`(`+extension_tables 7`은 그대로) |
| `docs/fullspec/backtest_v2_detailed_design_database.md` 1496행(`evidence_schema_version` 열) | "현재 `1.3.0`이며, 이 버전에서 …" | "현재 `1.13.0`이며(판 이력은 `services/backtest-service/tests/test_engine_and_harness.py`의 고정 해시 표가 갖는다), `1.3.0`은 … 추가한 판이고 직전 `1.2.0`은 …"로 바꾼다. 옛 판의 설명은 이력으로 남긴다. |
| `docs/fullspec/backtest_v2_detailed_design.md` 4885행, 4904행 | `1.5.0` | 고치지 않는다(변경 이력) |
| `services/core-lib/core_lib/execution/matcher.py` `_fill` | 규칙 주석 없음 | 3.1절의 주석 |
| `services/backtest-service/backtest_service/adapters/evidence_sink.py` `_slippage_failures` | docstring 없음 | 3.2절의 docstring |
| `apps/web/src/lib/summary-help.ts` 312행(Slippage 도움말 `reading`) | "값이 0이면 비용을 0으로 설정하고 돌린 것이므로, 실전 성적을 낙관적으로 보고 있다는 뜻입니다." | 이 한 문장을 "값이 0이면 기록된 슬리피지 비용이 없다는 뜻입니다."로 바꾼다. 비율이 0이 아니어도 거래 금액이 아주 작으면 기록이 0이 될 수 있다(2절의 사실 10). 이 문장을 고정하는 web 시험은 없다(`apps/web/src/pages/run-summary-help.test.tsx`는 길이만 본다). |
| `docs/research/orange-approximation-plan.md` 32행 | "체결: 슬리피지 금액은 기준가 명목금액 × 비율이고 …" | 끝에 한 문장을 더한다: "장부(`Fill.slippage`)에는 이 금액이 아니라 확정된 체결가에서 다시 구한 `quantize_amount(abs(price − reference_price) × quantity)`가 남는다(#104). 연구 시뮬레이터의 근사는 모형 금액을 쓴다." |
| 두 fullspec의 `Fill`, `cost_once`, §5.3.1, "무엇이 1차값인가" | 8절 | 8절 |
| `services/core-lib/core_lib/costs/slippage.py` `apply` docstring | 모형 금액을 낸다는 설명 | 고치지 않는다(여전히 맞다) |
| `docs/design-issue-70-post-fill-liquidation-safety.md`의 `1.12.0` | 이력 | 고치지 않는다 |
| 패키지 판(`pyproject.toml`) | core-lib 0.2.0, backtest-service 1.5.0, wallet-service 0.1.0 | 고치지 않는다(#70과 같은 처리). 실행을 가르는 수단은 `EVIDENCE_SCHEMA_VERSION`이다. |

## 4. 다이어그램

표시: `<<기존>>`과 `[기존]`은 바뀌지 않는 것, `<<변경>>`과 `[변경]`은 이 이슈에서 바뀌는 것, `[문서 규칙]`은 코드 없이 설계서에만
있는 규칙이다. 새 타입, 새 필드, 새 메서드는 없다.

| 다이어그램 이름 | 실제 위치 |
|---|---|
| `Fill` | `services/core-lib/core_lib/types/fill.py` `Fill` |
| `Money` | `services/core-lib/core_lib/types/money.py`(`quantize_amount`, `quantize_price`) |
| `Normalizer` | `services/core-lib/core_lib/execution/normalizer.py`(`to_decimal`, `normalize_order`) |
| `SlippageModule` | `services/core-lib/core_lib/costs/slippage.py`(`apply`, `effective_rate`) |
| `CostModel` | `services/core-lib/core_lib/ports/cost_model.py` `CostModel` |
| `Matcher` | `services/core-lib/core_lib/execution/matcher.py` |
| `PositionBook` | `services/core-lib/core_lib/execution/position_book.py` `PositionBook` |
| `BacktestBroker` | `services/backtest-service/backtest_service/adapters/broker.py` `BacktestBroker` |
| `PaperExecutionBroker`, `PaperBroker` | `services/wallet-service/wallet_service/application/ports.py`, `wallet_service/infrastructure/paper_broker.py` |
| `WalletService` | `services/wallet-service/wallet_service/application/service.py` `WalletService` |
| `PostgresWalletRepository` | `services/wallet-service/wallet_service/infrastructure/wallet_repository.py` |
| `Engine` | `services/backtest-service/backtest_service/engine/engine.py` `Engine` |
| `BacktestEvidenceSink` | `services/backtest-service/backtest_service/adapters/evidence_sink.py` |
| `EvidenceSchema` | `services/backtest-service/backtest_service/adapters/evidence_schema.py`(모듈 상수) |
| `CatalogStore` | `services/backtest-service/backtest_service/adapters/catalog_store.py` `BacktestCatalogStore` |

### 4.1 클래스 다이어그램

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
        +Optional~ExitReason~ exit_reason
        +bool gap_filled
        +bool qty_truncated
    }
    class Money {
        <<기존>>
        +quantize_amount(value) Decimal
        +quantize_price(value) Decimal
    }
    class Normalizer {
        <<기존>>
        +to_decimal(value, *, quantizer) Decimal
        +normalize_order(request, *, order_id, client_order_id, wallet_id, signal_id) Order
    }
    class SlippageModule {
        <<기존>>
        +apply(notional, side, cost_model, *, order, context) Decimal
        +effective_rate(params, *, order, context) Decimal
    }
    class CostModel {
        <<기존>>
        +slippage(order, context) Decimal
        +fee(symbol, notional) Decimal
    }
    class Matcher {
        <<변경>>
        +match(order, candle, history, cost_model, fill_timing, *, risk_budget, available_margin, leverage) Fill
        +resolve_triggers(position, candles, cost_model, *, stop_price, take_profit_price, entry_time) Optional~Fill~
        +liquidation_fill(position, reference_price, timestamp, cost_model) Fill
        -_execution_price(order, reference_price, quantity, cost_model, *, gap_filled) tuple
        -_fill(order, reference_price, quantity, timestamp, cost_model, *, gap_filled, qty_truncated, exit_reason) Fill
    }
    class PositionBook {
        <<기존>>
        +apply(fill, *, leverage, margin_type, market_type, liquidation_price) None
    }
    class BacktestBroker {
        <<기존>>
        +submit(request) Fill
    }
    class PaperExecutionBroker {
        <<기존>>
        +configure_execution(decision_candle, execution_candle, *, wallet_id, signal_id, equity, available_margin, leverage, risk_fraction) None
        +submit(request) Fill
    }
    class PaperBroker {
        <<기존>>
    }
    class WalletService {
        <<기존>>
        +process(message) Optional~WalletExecution~
        -_snapshot(cash, position, fills tuple) AccountingSnapshot
    }
    class PostgresWalletRepository {
        <<기존>>
        +store(execution) bool
    }
    class Engine {
        <<기존>>
        -_exit_request(position) OrderRequest
        -_apply_fill(fill, *, decision_id, signal, candidate_id) None
        -_complete_trade(active, exit_fill, exit_execution_id) None
        +finalize() RunResult
    }
    class BacktestEvidenceSink {
        <<변경>>
        +record(entity) None
        +set_eval_decision(eval_decision_json) None
        +set_determinism_reference(*, catalog_config_matches, catalog_source_matches, same_config_run_exists, same_schema_run_exists, source_data_hash, evidence_schema_version, comparison_run_id, comparison_hash) None
        +audit(*, require_eval_decision) dict
        +finalize(run_id) str
        -_slippage_failures() list
    }
    class EvidenceSchema {
        <<변경>>
        +EVIDENCE_SCHEMA_VERSION 1.13.0
        +MAX_SQLITE_INTEGER
        +HASH_EXCLUDED_TABLES
        +HASH_EXCLUDED_ROWS
        +scale_decimal(value) int
    }
    class CatalogStore {
        <<기존>>
        +determinism_reference(run_id, config_hash, source_data_hash, evidence_schema_version) DeterminismReference
    }
    PaperBroker ..|> PaperExecutionBroker
    WalletService --> PaperExecutionBroker : configure_execution, submit
    WalletService --> PostgresWalletRepository : store
    WalletService ..> Fill : slippage_total 합계
    BacktestBroker ..> Normalizer : normalize_order
    PaperBroker ..> Normalizer : normalize_order
    BacktestBroker ..> Matcher : match
    PaperBroker ..> Matcher : match
    Engine --> BacktestBroker : submit
    Engine ..> Matcher : resolve_triggers, liquidation_fill
    Matcher ..> SlippageModule : apply
    SlippageModule ..> CostModel : slippage
    Matcher ..> CostModel : fee
    Matcher ..> Money : quantize_amount, quantize_price
    Matcher --> Fill : 만든다, slippage는 저장 피연산자에서
    Engine ..> PositionBook : apply
    Engine --> BacktestEvidenceSink : record, audit, set_eval_decision, set_determinism_reference, finalize
    Engine ..> CatalogStore : determinism_reference
    BacktestEvidenceSink ..> EvidenceSchema : scale_decimal, 해시 대상, 판
```

### 4.2 sequence diagram: 백테스트 체결이 기록되고 검사되기까지

```mermaid
sequenceDiagram
    autonumber
    participant EN as Engine [기존]
    participant BB as BacktestBroker [기존]
    participant NO as Normalizer [기존]
    participant MA as Matcher [변경]
    participant SL as SlippageModule [기존]
    participant CM as CostModel [기존]
    participant PB as PositionBook [기존]
    participant SK as BacktestEvidenceSink [변경]
    participant CA as CatalogStore [기존]
    alt 신호 진입, 신호 청산, 반전의 두 체결, 결측 직전 정리, 구간 종료 정리
        EN->>BB: submit(request)
        BB->>NO: normalize_order(request, order_id)
        NO-->>BB: Order
        BB->>MA: match(order, candle, history, cost_model, fill_timing, ...)
    else 손절, 익절, 봉 안의 강제청산
        EN->>MA: resolve_triggers(position, candles, cost_model, stop_price, take_profit_price, entry_time)
    else 펀딩 소진 강제청산
        EN->>MA: liquidation_fill(position, 정산 가격, timestamp, cost_model)
    end
    MA->>MA: _execution_price, N = quantize_amount(R × Q)
    MA->>SL: apply(N, side, cost_model, order, context)
    SL->>CM: slippage(order, context)
    CM-->>SL: 비율, 갭이면 gap_multiplier 배
    SL-->>MA: 부호 있는 모형 금액 S
    MA->>MA: P = quantize_price(R + S / Q)
    Note over MA: [변경] slippage = quantize_amount(abs(P − quantize_price(R)) × quantize_amount(Q)), S는 기록하지 않는다
    MA->>CM: fee(symbol, quantize_amount(P × Q))
    alt 브로커 경로
        MA-->>BB: Fill, exit_reason 없음
        BB-->>EN: Fill
        EN->>EN: 청산 주문이면 replace(fill, exit_reason)
    else 직접 호출
        MA-->>EN: Fill, exit_reason 있음
    end
    alt 진입을 진입 청산가 검사가 거부한다
        EN->>SK: record(거부된 후보, ENTRY_LIQUIDATION_CHECK)
        Note over EN: 체결을 버린다. EXECUTION, 현금, 증거금, 포지션은 바뀌지 않는다
    else 받아들인 체결
        EN->>SK: record(EXECUTION, slippage = fill.slippage)
        EN->>PB: apply(fill)
        EN->>EN: 현금과 증거금은 P로 움직인다. 청산이면 거래의 slippage에 fill.slippage를 더한다
        opt 청산 뒤 포지션이 남지 않았다
            EN->>EN: _complete_trade, gross는 기준가와 이 청산 체결의 수량으로, net = gross − fee − slippage − funding − penalty
            EN->>SK: record(TRADE)
        end
    end
    Note over EN,CA: 구간이 끝난 뒤
    EN->>SK: audit()
    SK-->>EN: 예비 검사 사실
    EN->>EN: check_integrity, 통과면 Hard Gate와 판정, 실패면 Gate를 실패로 둔다
    EN->>SK: set_eval_decision(eval_decision_json)
    EN->>CA: determinism_reference(run_id, config_hash, source_data_hash, 1.13.0)
    CA-->>EN: DeterminismReference
    EN->>SK: set_determinism_reference(...)
    EN->>SK: finalize(run_id)
    SK->>SK: audit(require_eval_decision), _slippage_failures가 모든 EXECUTION 행을 스케일 정수 p, r, q로 대조
    SK->>SK: INTEGRITY_CHECK 기록, Evidence 해시
    SK-->>EN: evidence_hash
    EN->>EN: check_integrity, 모두 통과면 passed, 하나라도 실패면 diagnostic_only
```

### 4.3 sequence diagram: 페이퍼 체결이 기록되기까지

```mermaid
sequenceDiagram
    autonumber
    participant WS as WalletService [기존]
    participant PB as PaperBroker [기존]
    participant NO as Normalizer [기존]
    participant MA as Matcher [변경]
    participant RE as PostgresWalletRepository [기존]
    opt intent가 EXIT 또는 REVERSE
        WS->>PB: configure_execution, submit(청산 OrderRequest, quantity = float(position.quantity))
        PB->>NO: normalize_order
        PB->>MA: match(order, decision_candle, history, cost_model, next_bar)
        MA-->>PB: Fill, slippage는 저장 피연산자에서 [변경]
        PB-->>WS: 청산 Fill
        WS->>WS: 현금은 P로 움직인다
    end
    opt intent가 ENTER 또는 REVERSE
        WS->>PB: configure_execution, submit(진입 OrderRequest)
        PB->>NO: normalize_order
        PB->>MA: match(...)
        MA-->>PB: Fill [변경]
        PB-->>WS: 진입 Fill
    end
    WS->>WS: _snapshot(cash, position, fills 튜플), slippage_total = 이번 신호의 모든 체결 slippage 합
    WS->>RE: store(WalletExecution)
    RE->>RE: 한 트랜잭션에서 체결마다 fills 행(slippage 열), accounting_snapshots 행(slippage_total 열), 포지션, 잔고
    alt 저장했다
        RE-->>WS: true
        WS->>WS: 현금, 포지션, 위험을 확정한다
    else 삽입이 행을 돌려주지 않았다
        RE->>RE: rollback
        RE-->>WS: false
        WS-->>WS: None을 돌려주고 상태를 바꾸지 않는다
    else 저장 중 예외
        RE->>RE: rollback 후 같은 예외를 다시 던진다
        RE-->>WS: 예외
        Note over WS: process는 예외를 잡지 않으므로 호출자에게 그대로 나간다
    end
```

### 4.4 sequence diagram: 수량이 2^26을 넘는 포지션의 청산 주문(기존, 바뀌지 않음, 지원 범위 밖)

이 흐름은 이 이슈에서 바꾸지 않는다. 지원 범위 규칙 (b)의 근거로만 그린다. `_exit_request`를 쓰는 청산은 구간 종료
정리(`engine.py` 782행), 신호 청산(969행), 반전(1041행), 결측 직전 정리(1107행)다. 손절, 익절, 강제청산은
`position.quantity`(Decimal)를 그대로 쓰므로(`matcher.py` 514행, 543행) 이 흐름을 타지 않는다.

```mermaid
sequenceDiagram
    autonumber
    participant EN as Engine [기존]
    participant BB as BacktestBroker [기존]
    participant NO as Normalizer [기존]
    participant MA as Matcher [기존]
    participant PB as PositionBook [기존]
    participant SK as BacktestEvidenceSink [기존]
    EN->>EN: _exit_request(position), quantity = float(position.quantity)
    EN->>BB: submit(request)
    BB->>NO: normalize_order, to_decimal은 str(float)를 거친다
    BB->>MA: match(order, ...)
    MA-->>BB: Fill, exit_reason 없음
    BB-->>EN: Fill
    EN->>EN: replace(fill, exit_reason)
    EN->>SK: record(EXECUTION)
    alt 수량이 그대로 돌아왔다 (2^26 이하에서는 항상)
        EN->>PB: apply(fill), 포지션이 닫힌다
    else 수량이 늘었다
        EN->>PB: apply(fill)
        PB-->>EN: ValueError, cannot reduce more than the position quantity
        Note over EN: PositionBook 수준에서 확인함, 2절의 사실 13
    else 수량이 줄었다
        EN->>PB: apply(fill), 잔량이 남고 _complete_trade가 불리지 않는다
        Note over EN,SK: 확인한 귀결은 하나다. 잔량을 닫는 다음 체결(STOP_LOSS)의 금액이 0으로 반올림되어 record가 sqlite3.IntegrityError(CHECK notional > 0)로 멈췄다, 2절의 사실 11. 다른 귀결은 확인하지 않았다.
    end
```

구간 종료 정리도 `_exit_request`를 쓰므로(`engine.py` 759~793행, 청산 주문 하나), 잔량에 다음 체결이 온다는 보장은 없다.

### 4.5 순서도: 체결에 기록할 슬리피지(`Matcher._fill`)

`_fill`에 새 코드 분기는 없다. 아래 마름모는 같은 식이 내는 값의 경우이고, 6.2절의 시험이 각 경우를 덮는다.

```mermaid
flowchart TD
    A["[기존] _fill(order, R, Q, timestamp, cost_model, gap_filled, qty_truncated, exit_reason)"] --> B["[기존] _execution_price: 모형 금액 S, 체결가 P = quantize_price(R + S / Q)"]
    B --> C["[변경] R8 = quantize_price(R), Q8 = quantize_amount(Q)"]
    C --> D{"P = R8 인가"}
    D -->|예| E["[변경] 같은 식이 기록 0을 낸다"]
    D -->|아니오| F{"abs(P − R8) × Q8이 단위의 정확히 절반에 걸리는가 (금액 반올림의 동점)"}
    F -->|예| G["[변경] 짝수 쪽 단위로 반올림"]
    F -->|아니오| H["[변경] 가장 가까운 단위로 반올림"]
    E --> I["[기존] Fill(reference_price = R8, price = P, quantity = Q8, slippage)"]
    G --> I
    H --> I
```

`P = R8`은 모형 금액이 0일 때(비율이 0이거나 거래 금액이 아주 작을 때) 어느 가격대에서나 생기고, `S / Q`가 가격 반 단위보다
작거나 정확히 반 단위라 체결가 반올림이 기준가로 돌아올 때도 생긴다. 체결가 반올림의 동점은 `_execution_price`(바뀌지 않음)의
일이고, 위 순서도의 동점은 기록 금액 반올림의 동점이다.

### 4.6 순서도: 체결별 슬리피지 대조(`BacktestEvidenceSink.audit`와 `_slippage_failures`)

```mermaid
flowchart TD
    A["[기존] audit: EXECUTION 행 전체를 읽는다"] --> L{"[기존] 대조하지 않은 행이 남았는가 (0행이면 바로 아니오)"}
    L -->|예| B["[기존] 스케일 정수 r, p, q, s로 E = round_half_even(abs(p − r) × q / 10^8)"]
    B --> D{"[변경] abs(s − E) ≠ 0 인가 (지금은 > 1)"}
    D -->|예| X["[기존] slippage_failures에 execution_id, stored, expected, scaled_unit_delta를 더한다"]
    D -->|아니오| L
    X --> L
    L -->|아니오| T{"[기존] slippage_failures, 거래 합 실패, 펀딩 실패가 모두 비었는가"}
    T -->|예| P1["[기존] cost_once = 참"]
    T -->|아니오| F1["[기존] cost_once = 거짓, 실패 수와 상세를 남긴다"]
    P1 --> R["[기존] audit는 사실과 상세만 낸다. finalize가 INTEGRITY_CHECK에 쓰고 Engine이 passed 또는 diagnostic_only를 정한다"]
    F1 --> R
```

거래 합 대조는 `TRADE.slippage`와 `TRADE.total_fee`가 진입 체결과 마지막 청산 체결의 같은 열 합과 같은지를 본다
(`evidence_sink.py` 497~510행). 이 이슈는 바꾸지 않는다.

### 4.7 순서도: 다시 돌린 실행의 결정성 판정(기존, 판 문자열만 바뀐다)

```mermaid
flowchart TD
    A["[기존] Engine: determinism_reference(run_id, config_hash, source_data_hash, EVIDENCE_SCHEMA_VERSION)"] --> B["[기존] 적격 run: 다른 run_id, 판이 unknown이 아님, evidence_hash 있음, 상태 COMPLETED 또는 EVALUATED"]
    B --> C["[기존] finalize: Evidence 해시. INTEGRITY_CHECK의 deterministic 행과 FINDING_CLAIM 테이블은 해시 밖"]
    C --> D{"[기존] 같은 config_hash, source_data_hash, 판의 적격 run이 있는가 (가장 최근 하나가 비교 대상)"}
    D -->|있음| M{"[기존] 해시가 같은가"}
    M -->|같음| S1["[기존] status matched"]
    M -->|다름| S2["[기존] status mismatched"]
    D -->|없음| E{"[기존] 같은 config_hash와 같은 판의 적격 run이 있는가"}
    E -->|예| S3["[기존] status source_changed"]
    E -->|아니오| F{"[기존] 판과 상관없이 같은 config_hash의 적격 run이 있는가"}
    F -->|예| S4["[기존] status evidence_schema_changed. 1.13.0으로 올린 뒤 옛 판 run만 있는 설정이 여기로 온다"]
    F -->|아니오| S5["[기존] status no_prior_config_run"]
    S1 --> J{"[기존] deterministic = 직렬화 안정 그리고 카탈로그 설정 일치 그리고 카탈로그 원천 일치 그리고 이전 해시 일치(비교 대상이 없으면 참)"}
    S2 --> J
    S3 --> J
    S4 --> J
    S5 --> J
    J -->|참| OK["[기존] 통과"]
    J -->|거짓| NG["[기존] 실패"]
```

status는 판정이 아니라 설명이다. 판정은 마지막 마름모의 네 조건이 모두 참인지로 정한다(`evidence_sink.py` `finalize` 630~635행,
적격 조건은 `catalog_store.py` `determinism_reference` 554~610행).

### 4.8 순서도: 지원 범위(문서 규칙, 프로그램에는 이 분기가 없다)

```mermaid
flowchart TD
    A["[문서 규칙] 백테스트 결과를 쓰기 전에 실행하는 사람이 확인한다"] --> B{"실행 구간 1분봉 저가의 최솟값이 0.001 USDT 이하인가"}
    B -->|예| X["지원 대상 아님: 돌리지 않거나 결과를 쓰지 않는다"]
    B -->|아니오| C{"EXECUTION.quantity 가운데 67,108,864개를 넘는 체결이 있는가"}
    C -->|예| X
    C -->|아니오| OK["지원 범위 안"]
```

체결별 슬리피지 대조의 정확한 일치는 이 규칙과 상관없이 Evidence에 기록되는 모든 체결에서 성립한다(3.4절). 규칙 (a)는 기록된
슬리피지가 모형에서 얼마나 벗어날 수 있는가에 관한 것이고, 규칙 (b)는 청산 주문 수량이 float를 거치며 바뀌는 문제에 관한 것이다
(9.2절). 규칙 (b)는 수량이 사이징 뒤에 정해지므로 실행 뒤에 Evidence로 확인한다.

## 5. 영향

| 대상 | 방식 1에서 | 근거 |
|---|---|---|
| 체결가, 수량, 기준가, 수수료, 현금, 증거금, 평가액, 뒤의 체결 | 바뀌지 않는다. | 2절의 사실 8 |
| `Fill.slippage`, `EXECUTION.slippage` | 체결가가 정하는 금액이 모형 금액과 다른 체결에서만 바뀐다. 기준가가 소수 8자리인 체결(내장 Engine)에서는 수량 1개 미만이면 같고, 1개 이상이면 최대 `⌊(Q + 10^8) / (2·10^8)⌋` 단위 바뀔 수 있다. | 3.4절 |
| `TRADE.slippage`, `TRADE.net_pnl`, `PORTFOLIO_PNL.slippage_cum` | 체결 차이의 합만큼 바뀐다(합성 XRP 실행에서 약 0.00004 USDT). | 구간 1 판 7.2절 |
| `TRADE.r_multiple`(`net_pnl ÷ r0`, `engine.py` 1607행) | 순손익과 같은 비율로 아주 조금 바뀐다. | 코드 |
| `TRADE.return_pct` | 순손익 ÷ 진입 기준 금액 × 100을 소수 둘째 자리로 반올림한 값이라(`engine.py` 1572행), 그 반올림 경계를 넘을 때만 바뀐다. | 코드 |
| `OUTCOME_BUCKET`(`evidence_sink.py` `_derive_outcome_buckets` 1205행) | 행이 `r_multiple`을 저장하므로 `r_multiple`이 바뀐 거래의 행은 바뀐다. 분류는 손익의 부호와 `r_multiple`의 기준값(2.0, −1.0)으로 정하므로 그 경계 근처의 거래는 분류도 바뀔 수 있다. | 코드 |
| 실행 요약, 성과 지표(PF, 승률, 기대 R 등) | 같은 크기로 바뀐다. 순손익이 0 근처인 거래는 승패가 뒤집힐 수 있다. | `engine.py` 2980~2987행, `core_lib/eval/metrics.py` |
| 예비 무결성, Hard Gate, 판정, `BACKTEST_RUN_LOCAL.eval_decision_json` | 지금 `cost_once` 하나 때문에 `diagnostic_only`이던 실행(합성 SOL, XRP 등)은 예비 무결성을 통과해 Gate와 판정을 받는다. 이것이 의도한 효과다. 다른 실행은 순손익에서 나온 지표가 기준값 근처일 때만 판정이 바뀔 수 있다. | `engine.py` 796~849행 |
| harness(walk-forward, IS/OOS, Monte Carlo) | 실행 상태와 상관없이 돌려받은 모든 실행의 PF와 마지막 fold의 R 배수를 쓰므로, 입력이 위의 작은 차이만큼 바뀐다. 어느 실행을 쓰는지는 바뀌지 않는다. | `harness/harness.py` 73~74행, 155행, 200행 |
| `최종 평가액 − (초기 자본 + 순손익 합)` | 거래 하나에 2단위 이하로 줄어든다(아래). 측정 최대 4단위(거래 14~21건). 지금 코드에서는 합성 XRP 실행에서 3,601~4,209단위다. | 6.1절, 구간 1 판 7.2절 |
| Evidence 해시 | 판 문자열 때문에 모든 run의 해시가 바뀐다. 내용은 위 행들이 바뀐 run에서만 바뀐다. | 3.3절 |
| 저장된 run과의 결정성 비교 | 같은 설정의 옛 판 run은 비교 대상에서 빠지고, 첫 재실행은 `evidence_schema_changed`로 설명된다(4.7절). | `catalog_store.py` |
| paper 지갑 | `PaperBroker.submit`이 같은 `match`를 부르므로 `fills.slippage`(`wallet_repository.py` 149~168행)와 `accounting_snapshots.slippage_total`(205~217행)이 같은 규칙으로 바뀐다. 반전은 청산과 진입 두 체결의 합을 한 스냅샷에 남긴다(`service.py` `process` 170~231행). 현금은 체결가로 움직이므로 바뀌지 않는다. 6.1절 시험의 반전에서 스냅샷 합은 11.77793833에서 11.77793847이 된다. 이미 저장된 페이퍼 행은 바뀌지 않는다. | 2절의 사실 4 |
| web 화면 | 저장된 값을 보여 줄 뿐이다. Slippage 도움말 한 문장만 고친다(3.5절). | 코드 |
| 연구 코드(`scripts/research/orange/simulator.py`) | 자체 float 슬리피지를 쓰고 바뀌는 모듈을 import하지 않는다. 연구 계획 문서의 제품 설명 한 줄만 보탠다(3.5절). | 검색 |
| 라이브 | 아직 구현되지 않았다. 설계서의 라이브 강제청산 규칙(`reference_price = price`, `slippage = 0`, `docs/fullspec/backtest_v2_detailed_design.md` 4538~4540행)은 방식 1의 식과 맞는다. | 문서 |

**평가액 차이의 상한(거래 하나).** 진입 하나와 청산 하나로 이루어진 롱 거래에서 `A = (R_x − R_e) × Q`,
`B = (P_e − R_e) × Q`, `C = (R_x − P_x) × Q`라 하면 `(P_x − P_e) × Q = A − B − C`가 정확히 성립한다. 현금은
`quantize_amount(A − B − C)`만큼 움직이고, 순손익은 `quantize_amount(A) − quantize_amount(B) − quantize_amount(C)`를 쓴다.
수수료와 증거금은 거래와 현금에 같은 값이 오가므로 상쇄된다. 반올림 하나의 오차가 0.5단위 이하이므로 차이는 2단위 이하다.
숏도 같다. 펀딩이 0이고 부분 청산이 없는 실행에서 `abs(최종 평가액 − (초기 자본 + 순손익 합))`은 `2 × 거래 수` 단위를 넘지 않는다.

## 6. 시험 계획

### 6.1 새 시험과 바뀌는 시험

새 시험은 37건이다(설계 때 34건, 7단계 인수 시험이 찾은 빈자리를 메우려고 4단계에서 3건을 더했다). 어느 것도 PostgreSQL에 연결하지 않는다. Engine 시험은 `tmp_path`의 일회용 SQLite Evidence 파일을 쓰고,
wallet 시험은 `test_paper_adapters.py`의 가짜 연결을 쓴다. `integration`이나 `acceptance` 표시가 없으므로 저장소 루트
`pytest services -q`에 들어간다. 세 서비스의 mypy는 `tests`도 strict로 검사하므로 형 표기를 단다. backtest-service는
`--import-mode=importlib`라 시험 모듈끼리 import할 수 없으므로, 기존 fixture를 쓰는 시험은 그 fixture가 있는 파일에 둔다.

**(1) core-lib 체결 경로 17건.** `services/core-lib/tests/test_execution.py`에 더한다. 같은 파일의 `FakeCostModel`, `make_candle`,
`make_position`을 쓴다. 비용은 `FakeCostModel(fee_rate=Decimal("0.0004"), fixed_slippage=Decimal("0.0005"), gap_multiplier=Decimal("2"))`다.
포지션은 수량 4040.69개, 진입가 2.3457, 레버리지 5, 격리 증거금의 `Position`이다(롱 청산가 1.9, 숏 2.8, 봉 안 강제청산 경우만
2.29012345). 결정 캔들은 `make_candle(0, open_price=2.3, high=2.4, low=2.2, close=2.35)`, 다음 캔들은
`make_candle(1, open_price=2.34567891, high=2.41, low=2.29, close=2.38)`, 발동 캔들은
`make_candle(1, open_price=2.3457, high=2.4012, low=2.2873, close=2.36)`, 아래 갭 캔들은 시가 2.28734567, 위 갭 캔들은 시가
2.40123457이다.

| 경우 | 부르는 함수와 입력 | 기대 체결가 | 기대 수량 | 기대 기록 | HEAD 기록(모형 금액) |
|---|---|---|---|---|---|
| 시장가 매수 | `match`, 다음 캔들 | 2.34685175 | 4040.69 | 4.73908286 | 4.73908066 |
| 시장가 매도(숏 진입) | `match`, 다음 캔들 | 2.34450607 | 4040.69 | 4.73908286 | 4.73908066 |
| 증거금으로 깎인 매수 | `match`, `available_margin=5000`, `leverage=1` | 2.34685175 | 2128.81073439 | 2.49675438 | 2.49675322 |
| 현물 매수 | `match`, `MarketType.SPOT` | 2.34685175 | 4040.69 | 4.73908286 | 4.73908066 |
| 스탑 시장가 매수, 갭 | `match`, `STOP_MARKET`, `stop_price=2.3311` | 2.34802459 | 4040.69 | 9.47816572 | 9.47816131 |
| 롱 손절, 봉 안 | `resolve_triggers`, 발동 캔들, `stop_price=2.29876543` | 2.29761605 | 4040.69 | 4.64428827 | 4.64429924 |
| 숏 손절, 봉 안 | `resolve_triggers`, 발동 캔들, `stop_price=2.39876543` | 2.39996481 | 4040.69 | 4.84632277 | 4.84633374 |
| 롱 손절, 갭 | `resolve_triggers`, 아래 갭 캔들, `stop_price=2.29876543` | 2.28505832 | 4040.69 | 9.24247227 | 9.24245478 |
| 롱 익절, 봉 안 | `resolve_triggers`, 발동 캔들, `take_profit_price=2.39876543` | 2.39756605 | 4040.69 | 4.84632277 | 4.84633374 |
| 롱 익절, 갭 | `resolve_triggers`, 위 갭 캔들, `take_profit_price=2.39876543` | 2.39883334 | 4040.69 | 9.70262605 | 9.70264451 |
| 숏 익절, 봉 안 | `resolve_triggers`, 발동 캔들, `take_profit_price=2.29876543` | 2.29991481 | 4040.69 | 4.64428827 | 4.64429924 |
| 봉 안 강제청산 | `resolve_triggers`, 발동 캔들, 청산가 2.29012345 | 2.28897839 | 4040.69 | 4.62683249 | 4.62683946 |
| 펀딩 소진 강제청산 | `liquidation_fill`, 기준가 2.10987654 | 2.10882160 | 4040.69 | 4.26268551 | 4.26267852 |

- `test_every_fill_path_records_the_slippage_its_price_implies`(위 13경우): 체결가, 수량, 기록을 표의 값과 비교하고
  `fill.slippage == quantize_amount(abs(fill.price − fill.reference_price) × fill.quantity)`도 본다.
- `test_a_price_too_low_to_move_records_no_slippage`: OHLC가 0.00000894 근처인 두 캔들, 수량 100,000,000개의 시장가 매수.
  모형 금액은 0.447이지만 `fill.price == fill.reference_price == 0.00000894`이고 `fill.slippage == 0`이다.
- `test_a_half_unit_record_rounds_to_even`: 수량 2.5개, 진입가와 기준가 0.0001인 롱 포지션의 `liquidation_fill`을
  `FakeCostModel(fixed_slippage=Decimal("0.0001"))`로 부른다. `fill.price == 0.00009999`, `fill.slippage == 0.00000002`다.
- `test_an_off_grid_reference_records_from_the_stored_reference`: `replace(make_position(), quantity=4, total_cost=400, margin=40)`의
  `liquidation_fill`을 기준가 `Decimal("1.000000004")`와 `FakeCostModel(fixed_slippage=Decimal("0.0001"))`로 부른다.
  `fill.reference_price == 1.00000000`, `fill.price == 0.99990000`, `fill.slippage == 0.00040000`이다.
- `test_an_off_grid_reference_that_rounds_up_records_from_the_stored_reference`(인수 시험 뒤 추가): 같은 포지션과 비용에
  기준가 `Decimal("1.000000006")`을 준다. `fill.reference_price == 1.00000001`, `fill.price == 0.99990001`,
  `fill.slippage == 0.00040000`이다. 저장 기준가를 반올림 대신 절사로 구하는 변이(`docs/acceptance-issue-104.md`의 R03)를 잡는다.

**(2) backtest-service 회귀 15건.** 새 파일 `services/backtest-service/tests/test_slippage_record_engine.py`다. 제품 코드의
`backtest_service.diagnostics.synthetic_dry_run`에서 `MemoryCatalog`, `SyntheticFeed`, `manager`, `run_config`,
`synthetic_hourly_candles`, `synthetic_daily_candles`를 쓴다(모두 `__all__`에 있다).

```python
# services/backtest-service/tests/test_slippage_record_engine.py  (신규)
_STRATEGIES = ("donchian-breakout-atr", "supertrend-ema200-flip")
_MONEY_MANAGEMENT = {"mode": "manual", "leverage": 1, "reward_risk": 2.0, "atr_stop_multiple": 1.5}
_COSTS = {"futures_taker_fee_rate": Decimal("0.0005"), "futures_entry_slippage_rate": Decimal("0.0005"),
          "exit_slippage_rate": Decimal("0.0001"), "funding_fallback_rate": Decimal("0")}
# 호가 위의 시가에서도 체결가 반올림이 생기도록 비율의 소수 자릿수를 늘린다.
_OFF_GRID_COSTS = {**_COSTS, "futures_entry_slippage_rate": Decimal("0.000512345678"),
                   "exit_slippage_rate": Decimal("0.000123456789")}
_LEVELS = {"BTC": (950.0, Decimal("0.1")), "ETH": (33.0, Decimal("0.01")),        # 시작가 100에 곱할 배수, 호가 단위
           "SOL": (1.8, Decimal("0.01")), "XRP": (0.023, Decimal("0.0001"))}
_REASONS = {"donchian-breakout-atr": {"STOP_LOSS", "TAKE_PROFIT"},
            "supertrend-ema200-flip": {"STOP_LOSS", "TAKE_PROFIT", "SIGNAL_EXIT", "END_OF_DATA"}}

def _level_candles(candles, level) -> list[Candle]:
    # 각 OHLC에 배수를 곱해 호가 단위로 짝수 반올림하고, high와 low를 네 값의 최대와 최소로 맞춘다.

def _run(level, root, sinks, strategy="donchian-breakout-atr", costs=_COSTS) -> RunResult:
    # run_config(strategy, _MONEY_MANAGEMENT, run_name=f"slippage-{strategy}-{level.lower()}")에 costs를 넣고
    # Engine(SyntheticFeed, BacktestBroker, BacktestClock.from_candles, BacktestCostModel,
    #        BacktestEvidenceSink(root), MemoryCatalog(), manager(), prereg=...).run(config)

def _price_implied(reference: int, price: int, quantity: int) -> int:   # 검사와 같은 정수 식
def _model_amount(row, costs=_COSTS) -> int:                            # 시험용 모형 금액(옛 기록)
```

- `test_fills_at_four_price_levels_record_the_slippage_their_price_implies`(9건: 두 전략 × 네 가격대는 `_COSTS`, 그리고
  `supertrend-ema200-flip` XRP는 `_OFF_GRID_COSTS`).
  1. `result.integrity_status == "passed"`이고 `cost_once` 상세의 `slippage_failures == []`이다.
  2. 청산 사유에 `_REASONS[strategy]`가 모두 있다.
  3. 모든 `EXECUTION` 행에서 `slippage == _price_implied(reference_price, price, quantity)`이다.
  4. `abs(최종 평가액 − (초기 자본 + 순손익 합)) ≤ 2 × 거래 수` 단위다.
  5. `_COSTS`의 SOL과 XRP에서는 손절과 익절마다 모형 금액과 기록이 다른 체결이 있고, 어딘가에 1단위보다 크게 다른 체결이 있다.
     `_OFF_GRID_COSTS` 경우에서는 네 청산 사유마다 그런 체결이 있다. 기본 비율에서는 신호 청산과 구간 종료 정리가 호가 위의 다음
     봉 시가에 체결되어 두 금액이 같으므로(9.1절의 2번) 소수 자릿수가 긴 비율로 따로 덮는다.
- `test_a_one_unit_fill_slippage_error_fails_the_persisted_check_and_the_run`(`delta`가 +1과 −1): `monkeypatch`로
  `core_lib.execution.matcher._fill`을 감싸 첫 체결의 슬리피지만 `delta` 단위 바꾸고 BTC 가격대 실행을 끝까지 돌린다. 거래와
  자산곡선은 그 체결 값을 그대로 쓰므로 다른 대조는 통과로 남는다. `result.integrity_status == "diagnostic_only"`, 저장된
  `INTEGRITY_CHECK`에서 실패한 검사는 `cost_once` 하나, 그 상세의 `slippage_failures`는
  `[{"execution_id": 1, "stored": s, "expected": s − delta, "scaled_unit_delta": 1}]`이다.
- `test_cost_once_fails_a_trade_slippage_total_one_unit_off`: BTC 실행 뒤 첫 거래의 `TRADE.slippage`에 1을 더하고
  `net_pnl`에서 1을 뺀다(체결과 펀딩은 그대로). `audit` 결과 `cost_once`는 거짓, `net_of_cost`는 참,
  `execution_total_failure_count == 1`, `slippage_failure_count == 0`, `funding_failure_count == 0`이다.
- `test_the_audit_rounds_a_half_unit_to_even`: BTC 실행(모든 행이 깨끗하다) 뒤 첫 `EXECUTION` 행을 `reference_price = 10000`,
  `price = 9999`, `quantity = 250000000`(정확히 2.5단위)으로 바꾼다. `slippage = 2`이면 실패 목록이 비고, `slippage = 100`이면
  그 행 하나가 `expected == 2`로 실패한다. 두 번째 단언은 허용치와 상관없이 검사의 반올림 방식을 본다.
- `test_a_one_unit_error_on_a_multi_unit_exit_fill_fails_cost_once`(`delta`가 +1과 −1, 인수 시험 뒤 추가): XRP 가격대 실행 뒤
  수량이 1개 이상인 첫 청산 체결의 `slippage`에 `delta`를 더하고, 그 체결로 끝나는 거래의 `slippage`와 `net_pnl`도 같이 맞춘다.
  `audit` 결과 `cost_once`는 거짓, `net_of_cost`는 참, `execution_total_failure_count == 0`이고 `slippage_failures`는 그 행
  하나다. 수량에 맞춘 허용치와 진입 체결만 보는 검사(`docs/acceptance-issue-104.md`의 A07, A09)를 잡는다.

8개 기본 비율 실행을 잰 값이다(`<S2>/proto2_planned.txt`, 검토 반영판 기록에서도 같은 값, `<R2>/proto2_planned_matcher2.txt`).

| 전략 | 가격대 | 청산 사유 | 체결, 거래 | 평가액 차이(단위) | 모형 금액과 기록의 최대 차이(단위) | 최대 수량 |
|---|---|---|---|---|---|---|
| `donchian-breakout-atr` | BTC | 손절, 익절 | 28, 14 | 1 | 0 | 0.09104741 |
| `donchian-breakout-atr` | ETH | 손절, 익절 | 28, 14 | −4 | 1 | 2.62097042 |
| `donchian-breakout-atr` | SOL | 손절, 익절 | 28, 14 | 1 | 23 | 48.05129796 |
| `donchian-breakout-atr` | XRP | 손절, 익절 | 28, 14 | 3 | 1,571 | 3761.39484395 |
| `supertrend-ema200-flip` | BTC | 손절, 익절, 신호 청산, 구간 종료 | 42, 21 | 0 | 0 | 0.09777616 |
| `supertrend-ema200-flip` | ETH | 손절, 익절, 신호 청산, 구간 종료 | 42, 21 | −1 | 1 | 2.81464584 |
| `supertrend-ema200-flip` | SOL | 손절, 익절, 신호 청산, 구간 종료 | 42, 21 | −2 | 25 | 51.60725502 |
| `supertrend-ema200-flip` | XRP | 손절, 익절, 신호 청산, 구간 종료 | 42, 21 | 3 | 1,319 | 4040.68941301 |

**(3) backtest-service Engine 청산 경로 4건.** `services/backtest-service/tests/test_engine_and_harness.py`에
`test_engine_exit_paths_record_the_slippage_their_price_implies`를 더한다. 비율은 `_OFF_GRID_SLIPPAGE`
(진입 0.000512345678, 청산 0.000123456789)다. 이 파일의 fixture 가격이 정수라 기본 비율로는 두 금액이 같기 때문이다.

| 경우 | 재사용하는 fixture | 모형과 기록이 달라야 하는 체결 |
|---|---|---|
| 반전 | `_run_liquidation_probe(tmp_path, _ReversalStrategy, _reversal_candles(), cost_values=_OFF_GRID_SLIPPAGE)` | `REVERSAL` 청산, 반전 진입(두 번째 진입), `END_OF_DATA` |
| 결측 직전 정리 | `_run_liquidation_probe(tmp_path, _Strategy, _candles()에서 _BASE + 2시간 봉을 뺀 목록, cost_values=...)` | `DATA_GAP` |
| 봉 안 강제청산 | `_run_liquidation_probe(tmp_path, _liquidation_probe({0: (None, 200.0, 5)}), _liquidation_probe_candles(PositionSide.LONG), sizing_method="pct", position_size_pct=0.2, risk_per_trade=None, cost_values=...)` | `LIQUIDATION` |
| 펀딩 소진 강제청산 | `_daily_engine(tmp_path, _Catalog(), [], funding_rate=Decimal("2"), cost_update=_OFF_GRID_SLIPPAGE)` | `LIQUIDATION` |

- `_daily_engine`에 키워드 `cost_update: Mapping[str, Decimal] | None = None`을 더하고 `cost_values`에 합친다. 기본값이면
  지금과 같다.
- 단언: `integrity_status == "passed"`, 모든 `EXECUTION` 행이 검사 식과 같고, 위 표의 체결마다 기록이 그 체결의 모형 금액
  (`quantize_amount(quantize_amount(R × Q) × 비율)`, 갭이면 비율 2배)과 다르다.

**(4) wallet-service 1건.** `services/wallet-service/tests/test_paper_adapters.py`에
`test_paper_reversal_persists_the_slippage_its_prices_imply`를 더한다. 같은 파일의 `_Connection`과 `_Result`, `tests.conftest`의
`QueueDouble`과 `paper_signal`을 쓴다. `WalletService(..., PaperBroker(PaperCostModel()), PostgresWalletRepository(_Connection(...)), RiskPolicy(frozenset({"BTCUSDT"})), initial_cash=Decimal("100000"))`로
진입(`execution_open=102.34567891`)과 숏 반전(`execution_open=98.76543219`, 손절 105, 목표 90)을 처리한다. 가짜 연결이 받은
인자에서 세 `fills` 행의 `slippage`가 10.23456800, 1.97530800, 9.80263047이고 각각 저장 피연산자로 구한 값과 같으며, 두
`accounting_snapshots` 행의 `slippage_total`이 10.23456800, 11.77793847(반전의 두 체결 합)이다. HEAD에서는 10.23456789,
1.97530864, 9.80262969와 합 11.77793833이다. 기존 `test_wallet_service.py::test_mock_queue_runs_core_sizing_matcher_book_costs_and_accounting`의
`fill.slippage > 0`은 그 체결(체결가 102.051, 수량 2)의 두 금액이 같아 그대로 통과한다.

**(5) 바뀌는 기존 시험(계획된 골든 변경 둘).** `test_evidence_schema.py` 232행을 `"1.13.0"`으로, `_EVIDENCE_GOLDEN_HASHES`에 아래
항목과 3.5절의 docstring 문장을 더한다.

```python
    "1.13.0": {
        "legacy": "df382e3f12f5b84da6a96c0f34d1ad06250ad14bc2ba2702f7f18e6e28d7b5b9",
        "managed": "917c2d91e2031325b5ce480b6776db60f66d34f83fa0a5bf0e75e3687838dd68",
        "funding": "e970af88f4bf52ef2bfb971a21a71257b872443b9452b9806f97d439b0898f43",
        "hold": "37925ced47938498e27680c1d1e89c168f3f8b3bdf8d02f602e15cdbcab23f21",
    },
```

**(6) 그대로 두는 기존 시험.** `test_engine_and_harness.py::test_integrity_audit_is_fail_closed_for_grid_indicator_source_and_slippage`
(2192~2235행)는 고치지 않는다. 체결 1의 기록을 100단위로 바꾸며 그 체결의 `expected`는 0이므로 허용 0에서도 지금처럼
`slippage_failure_count == 1`이다. 판의 전달은 기존 `test_different_evidence_schema_is_not_a_determinism_target`(1756행)이 덮는다.
그 시험의 `_Catalog.determinism_reference`는 판 인자로 비교 대상을 거른다. `MemoryCatalog`는 판 인자를 버리므로 새 시험은 판
전달을 증명하지 않는다.

### 6.2 시험 계획 표

| 경로 또는 분기 | 시험 | HEAD에서 | 변경 뒤 |
|---|---|---|---|
| 4.2절 브로커 경로: 신호 진입, 진입 매도, 깎인 진입, 현물, 스탑 시장가 | (1) `match` 다섯 경우, (2)의 진입 체결 | 실패 | 통과 |
| 4.2절 브로커 경로: 신호 청산, 구간 종료 정리 | (2)의 `_OFF_GRID_COSTS` 경우, (3) 반전의 `END_OF_DATA` | 실패 | 통과 |
| 4.2절 브로커 경로: 반전의 두 체결 | (3) 반전 | 실패 | 통과 |
| 4.2절 브로커 경로: 결측 직전 정리 | (3) 결측 | 실패 | 통과 |
| 4.2절 직접 호출: 손절, 익절, 봉 안 강제청산 | (1) 일곱 경우, (2)의 손절과 익절, (3) 봉 안 강제청산 | 실패 | 통과 |
| 4.2절 직접 호출: 펀딩 소진 강제청산 | (1) 펀딩 경우, (3) 펀딩 | 실패 | 통과 |
| 4.2절 진입 청산가 검사가 진입을 거부한다 | 기존 `test_entry_check_refused_reversal_with_costs_charges_only_the_close` 등(바뀌지 않음, 버린 체결은 기록되지 않는다) | 통과 | 통과 |
| 4.2절 예비 검사, 판정, `finalize`, 최종 상태 | (2)의 9건(`passed`), 주입 시험(`diagnostic_only`와 저장된 상세) | 7건 실패, 주입 2건 실패 | 통과 |
| 4.3절 페이퍼 청산과 진입, 스냅샷 합, 저장 인자 | (4) | 실패 | 통과 |
| 4.4절 수량 그대로 | 2^26 이하의 모든 기존 시험 | 통과 | 통과 |
| 4.4절 수량이 늘었다, 줄었다(잔량과 금액 0) | 자동 시험 없음. 코드를 바꾸지 않는 문서 규칙의 근거다. 재현 기록은 `<S2>/repro_2p26.json`, `<S2>/round_up.txt`이다. 확인하지 않은 귀결은 그리지 않았다. | 해당 없음 | 해당 없음 |
| 4.5절 `P ≠ R8`, 가장 가까운 단위 | (1)~(4) | 실패 | 통과 |
| 4.5절 `P = R8`, 기록 0 | (1) 너무 낮은 가격 | 실패 | 통과 |
| 4.5절 금액 반올림의 동점 | (1) 반 단위 | 통과 | 통과 |
| 4.5절 저장 피연산자(가격이 8자리보다 긴 기준가) | (1) 격자 밖 기준가 | 통과(HEAD는 모형 금액을 기록하며 여기서는 같다) | 통과 |
| 4.6절 0행 | 시험 없음(행이 없으면 목록이 비는 기존 동작) | 해당 없음 | 해당 없음 |
| 4.6절 차이 0 | (2)의 9건 | SOL, XRP 실패 | 통과 |
| 4.6절 기록이 1단위 큼, 1단위 작음 | (2) 주입 시험 두 건 | 실패(허용 1이라 `passed`) | 통과 |
| 4.6절 차이가 큼(100단위) | 기존 fail-closed 시험 | 통과 | 통과 |
| 4.6절 검사의 반올림 방식 | (2) 검사의 반 단위 | 통과 | 통과 |
| 4.6절 거래 합만 어긋남 | (2) 거래 합 | 통과 | 통과 |
| 4.6절 펀딩만 어긋남 | 기존 `test_engine_and_harness.py::test_coarse_candle_funding_charges_every_crossed_boundary_with_payment_sign`(2489~2528행)의 펀딩 변조 단언(바뀌지 않음) | 통과 | 통과 |
| 4.7절 다섯 status와 판정 | 기존 결정성 시험(1680~1786행, 바뀌지 않음), 판 전달은 1756행 시험 | 통과 | 통과 |
| 4.7절 판 문자열 | (5) 두 판 시험 | 실패 | 통과 |
| 4.8절 지원 범위 | 자동 시험 없음. 프로그램에 없는 문서 규칙이다. | 해당 없음 | 해당 없음 |
| 5절 평가액 차이 상한 | (2)의 9건 4번 단언 | SOL, XRP는 `passed` 단언에서 먼저 실패 | 통과(측정 최대 4단위) |

### 6.3 QA 명령과 기대 결과

| 명령(저장소 루트, 또는 표시한 디렉터리) | 기대 |
|---|---|
| `.venv/bin/python -m pytest services -q` | exit 0. 2,756건 통과(지금 2,719건에 새 시험 37건: core-lib 17, backtest 19, wallet 1), 64건 건너뜀, 17건 선택 해제 |
| `.venv/bin/python -m pytest scripts/research/tests -q` | exit 0(77건 수집, 바뀌는 모듈을 import하지 않는다) |
| `.venv/bin/ruff check services scripts/research`, `.venv/bin/ruff format --check services scripts/research` | exit 0 |
| `services/core-lib`, `services/backtest-service`, `services/wallet-service` 각 디렉터리에서 `../../.venv/bin/mypy` | exit 0 |
| `apps/web`에서 `npm test`, `npm run typecheck` | exit 0(도움말 한 문장을 고친다) |

### 6.4 HEAD와 변이에서의 측정(scratch 원형)

새 시험 34건의 원형을 `<R2>`에서 돌렸다. 변이 M1~M5는 변경 뒤 코드에서 한 곳만 바꾼 것이다.

| 대상 | 실패한 새 시험 | 기록 |
|---|---|---|
| HEAD(기록과 검사 모두 지금) | core-lib 14건(반 단위와 격자 밖 기준가 제외), wallet 1건, (2)의 7건과 주입 2건, (3) 4건. 통과: BTC 실행 둘, 거래 합, 검사의 반 단위 | `<R2>/out_head2.txt` |
| 변경 뒤 | 없음(34건 통과) | `<R2>/out_planned.txt` |
| M1: 기록을 저장 전 기준가와 수량으로 계산 | 격자 밖 기준가 하나 | `<R2>/out_m1.txt` |
| M2: 검사를 `delta > 1`로 되돌림 | 주입 시험 두 건 | `<R2>/out_m2.txt` |
| M3: 검사의 반올림을 `ROUND_HALF_UP`으로 | 검사의 반 단위 하나 | `<R2>/out_m3.txt` |
| M4: 거래 합 SQL에서 슬리피지 비교를 뺌 | 거래 합 하나 | `<R2>/out_m4.txt` |
| M5: 기록의 반올림을 `ROUND_HALF_UP`으로 | core-lib 반 단위 하나 | `<R2>/out_m5.txt` |
| 판만 `1.12.0`으로 되돌림 | 새 시험은 잡지 않는다. 판 고정 해시 시험은 옛 항목을 골라 통과하고(2절의 사실 2), `test_evidence_schema.py` 232행의 판 단언 하나가 잡는다. | 2절의 사실 2 |

7단계 인수 시험은 위 변이와 함께 `abs(P − R8)` 대신 `P − R8`(매도 쪽 음수로 `Fill` 생성 실패), 기록을 모형 금액으로 되돌리기를
깨뜨려 본다. `delta != 0`을 `delta > 0`으로 바꾸는 것은 `delta`가 절댓값이라 같은 뜻이므로 무효한 변이다.

## 7. 지원 범위 규칙의 위치

결정 2에 따라 지원 범위의 전체 글은 `backtest_v2_detailed_design.md`의 `Fill`에 두고, 데이터베이스 설계서는 그것을 가리킨다.
`Fill`에 두는 까닭은 두 근거(체결가의 8자리 격자, 청산 주문 수량의 float 변환)가 모두 체결을 만드는 쪽의 사정이기 때문이다.

## 8. 설계서 변경(4단계에서)

### 8.1 `docs/fullspec/backtest_v2_detailed_design.md` §4.1.1 `Fill`(1351~1378행)

- `reference_price` 항목(1364~1368행)의 기준가 설명과 식을 다음으로 바꾼다.

  > 체결 종류에 따라 신호 체결이면 다음 캔들 시가, 손절이면 손절가와 발동 캔들 시가 중 불리한 쪽, 익절이면 목표가와 시가 중
  > 유리한 쪽(시가가 목표를 넘어 열렸을 때만 시가), 봉 안 강제청산이면 청산가, 펀딩 소진 강제청산이면 그 정산 시각의 가격이다
  > (§4.3.1 `Matcher`와 Engine이 세팅). 두 값을 함께 남겨야 슬리피지 비용(아래 불변식)이 체결가에서 구성적으로 성립하고, …

- 1378행 "- **불변식** — 없음."을 다음으로 바꾼다.

  > - **불변식** — `slippage = quantize_amount(|price − reference_price| × quantity)`(소수 8자리, `ROUND_HALF_EVEN`)이고, 세
  >   피연산자는 이 `Fill`이 저장한 값이다. `Matcher`는 슬리피지 모형이 낸 금액으로 체결가를 소수 8자리로 확정한 뒤 이 식으로
  >   기록한다. 모형이 낸 금액은 체결가를 정하는 입력으로만 쓴다. Evidence에 기록되는 모든 체결에서 이 등식은 정확히 성립하고,
  >   Evidence의 `cost_once`는 허용 오차 없이 검사한다(`docs/fullspec/backtest_v2_detailed_design_database.md` §5.3.3
  >   `INTEGRITY_CHECK`).

- 그 뒤에 다음 항목을 더한다.

  > - **지원 범위(프로그램이 자동으로 막지 않는다)** — 아래 두 경우는 백테스트 지원 대상이 아니다. 실행 설정 검증, Engine,
  >   카탈로그 어디에도 이 검사가 없으므로 실행하는 사람이 확인한다.
  >     - **값싼 종목.** 실행 구간 1분봉 저가의 최솟값이 0.001 USDT 이하인 종목은 대상이 아니다. 체결가는 소수 8자리로
  >       반올림되므로 1개당 최대 0.000000005 USDT의 오차가 생기고, 1개당 모형 슬리피지(가격 × 비율)에 대한 그 비율은
  >       `0.000000005 ÷ (가격 × 비율)`이다. 청산 비율 0.0001과 진입 비율 0.0005에서 가격 0.001이면 5%와 1%, 가격 0.00005면
  >       100%와 20%다. 수량 1개 기준으로 1개당 모형 슬리피지가 가격 반 단위보다 작으면 체결가가 기준가에서 움직이지 않으며, 그
  >       경계는 청산 0.00005, 진입 0.00001 근처다. 이 수치들은 가격 격자 하나만 본 예시이고 보장이 아니다. 모형 금액은 거래 금액
  >       전체에서 따로 반올림되므로 실제 차이는 이 비율을 넘을 수 있고(기준가 0.00100001, 수량 1.05개, 청산 비율 0.0001에서 모형
  >       11단위, 기록 10단위), 경계 아래에서도 체결가가 움직일 수 있다(기준가 0.00004999, 수량 1.9개에서 한 단위). 다른 비율은 같은
  >       식으로 다시 구한다.
  >     - **큰 수량.** 체결 하나의 수량이 67,108,864개(2^26)를 넘는 실행은 가격이 0.001 USDT보다 높아도 대상이 아니다(가격
  >       0.001이면 약 67,109 USDT어치다). 신호 청산, 반전, 결측 직전 정리, 구간 종료 정리의 주문은 `Engine._exit_request`가 포지션
  >       수량을 float로 바꿔 만들고 `normalizer`가 소수 8자리로 되돌린다. 2^26 이상 2^27 미만에서 float 간격은 2^−26(약
  >       0.0000000149)이라 0.00000001보다 크고, 그 위로 갈수록 커지므로 소수 8자리 수량이 그대로 돌아오지 않을 수 있다. 수량이
  >       줄면 포지션에 잔량이 남는다(시작가 0.00001의 합성 실행에서는 그 잔량의 다음 체결이 Evidence의 `notional > 0` 제약에
  >       걸려 멈췄다). 수량이 늘면 포지션보다 큰 청산이 되어 `PositionBook`이 거부한다.

- 4172행의 판을 `1.13.0`으로, 4132~4136행 `EvidenceSQLite` 다이어그램의 판과 기본 테이블 수를 `1.13.0`과 `15`로 바꾼다.

### 8.2 `docs/fullspec/backtest_v2_detailed_design_database.md`

- §5.3.1 저장 규약(1002~1003행) 뒤에 한 문장을 더한다.

  > 다만 체결별 슬리피지 대조(`INTEGRITY_CHECK`의 `cost_once` 가운데 각 체결의 슬리피지와 체결가의 대조)는 예외로 완전
  > 일치를 요구한다. 기록(`Fill.slippage`)과 검사가 같은 저장 값의 정확한 곱에 같은 짝수 반올림을 한 번 적용하므로 차이가
  > 0이기 때문이다.

- §5.3.3 `BACKTEST_RUN_LOCAL`의 `evidence_schema_version` 열(1496행)을 3.5절대로 고친다.
- §5.3.3 `EXECUTION`의 `slippage` 열(1757행)의 "확정된 체결가와 기준가의 차이에 절대값을 취해 수량을 곱한 값"을
  "확정된 체결가와 기준가의 차이에 절대값을 취해 수량을 곱하고 소수부 8자리로 짝수 반올림한 값"으로 바꾼다.
- §5.3.3 기준가 규약 표(1783~1790행)에서 1786~1788행의 세 행(갭 체결, 트리거 체결, 강제청산)을 아래 네 행으로 바꾼다. 갭은 네
  행이 각각 다룬다. 1785행(신호 체결), 1789행(`DATA_GAP`), 1790행(`END_OF_DATA`)은 코드와 맞으므로 그대로 둔다(`engine.py`
  1085~1110행과 759~793행이 만드는 청산용 캔들의 시가는 마지막 확정 캔들의 종가다). 근거는 `matcher.py`
  `_protection_reference`(379~400행)와 `engine.py` `_funding_price`(1915~1928행)다. 트레일링은 `matcher.py` 93행에서 예약만 되어
  있으므로(`NotImplementedError`) 표에서 뺀다.

  > | 체결 종류 | 기준가 |
  > |---|---|
  > | 손절 체결 | 손절가와 발동한 하위 캔들 시가 중 **불리한 쪽**(롱이면 더 낮은 쪽, 숏이면 더 높은 쪽). 시가가 손절가 너머로 열렸으면 그 시가이고, 갭 여부는 별도 플래그로 남긴다 |
  > | 익절 체결 | 목표가. 시가가 목표가 너머로 열렸으면 그 시가(**유리한 쪽**, 롱이면 더 높은 쪽, 숏이면 더 낮은 쪽)이고, 갭 여부는 별도 플래그로 남긴다 |
  > | 봉 안 강제청산 | 청산 가격. 시가가 청산 가격 너머로 열렸어도 청산 가격이며, 갭 여부는 별도 플래그로 남긴다 |
  > | 펀딩 소진 강제청산 | 그 정산 시각의 가격: 그 시각에 열린 캔들의 시가. 없으면 1분봉(없으면 전략 캔들) 가운데 그 시각까지 닫힌 마지막 캔들의 종가, 그것도 없으면 그 시각 전에 열린 마지막 전략 캔들의 종가(그 캔들은 정산 시각 뒤에 닫힐 수 있다) |
- "무엇이 1차값인가"(1792~1796행)의 "그 확정된 체결가와 기준가의 차이에 수량을 곱해 장부에 달 슬리피지를 낸다"를
  "그 확정된 체결가와 기준가(둘 다 소수부 8자리)의 차이의 절대값에 수량을 곱하고 소수부 8자리로 짝수 반올림해 장부에 달
  슬리피지를 낸다"로 바꾼다.
- §5.3.3 `INTEGRITY_CHECK`의 `cost_once` 행(2108행)의 "각 체결의 슬리피지가 체결가와 기준가의 차이의 절대값에 수량을 곱한 값과
  일치하며"를 "각 체결의 슬리피지가 체결가와 기준가의 차이의 절대값에 수량을 곱해 소수부 8자리로 짝수 반올림한 값과 **정확히**
  일치하며(허용 오차 0, §5.3.1의 예외)"로 바꾼다.
- 검사 표 바로 뒤(2112행 `trailing_parity` 행 다음)에 한 문단을 더한다.

  > **지원 범위.** 실행 구간 1분봉 저가의 최솟값이 0.001 USDT 이하인 종목과 체결 하나의 수량이 67,108,864개(2^26)를 넘는 실행은
  > 백테스트 지원 대상이 아니며, 프로그램은 이를 자동으로 막지 않는다. 근거는 `docs/fullspec/backtest_v2_detailed_design.md`
  > §4.1.1 `Fill`의 지원 범위 항목에 있다. 체결별 슬리피지 대조의 정확한 일치는 이 범위와 상관없이 성립한다.

## 9. 이슈 본문과 구간 1 판에서 바로잡은 것, 그리고 지원 범위

### 9.1 이슈 본문과 다른 점

| # | 이슈의 내용 | 확인한 사실 |
|---|---|---|
| 1 | 기록은 `apply`가 `거래 금액 × 비율`을 반올림한 값이고 "반올림하지 않은 값과 0.000000005 이내로 같다" | 그 앞에서 `_execution_price`가 거래 금액 자체를 먼저 반올림한다(`matcher.py` 167행). 결론에는 영향이 없다. |
| 2 | "호가 단위 가격에 체결되는 진입과 신호 청산에서는 드러나지 않는다" | 호가 단위의 소수 자릿수와 비율의 소수 자릿수 합이 8 이하일 때만 맞다. 호가가 0.00001인 DOGE에서는 진입도 실패했고, 8자리 가격이나 소수 자릿수가 긴 비율에서는 진입, 신호 청산, `END_OF_DATA`도 실패한다(구간 1 판 7.2절, 6.1절 (2)). |
| 3 | 연구 거래 목록에 같은 식을 적용하면 "ETH 89건 중 1건" | 걸리는 것은 경계 거래 하나다(`signal_open_ms` 1690848000000, 숏, 손절, 손절 거리 29.16844406166704). 관리자의 재계산처럼 손절가를 1854.78844406(신호 종가 1825.62 + 손절 거리)으로 두면, 수량 `100 ÷ 손절 거리`를 반올림했을 때(3.42836251) 차이가 2단위로 실패하고, 버렸을 때(3.42836250) 1단위로 통과한다. 이 손절가에서 1/89와 0/89를 가르는 것은 수량 처리다. 구간 1 판은 손절가로 거래 목록의 `exit_ref` 1854.79844406(진입 기준가 1825.63 + 손절 거리)을 썼고, 이때는 두 수량 처리 모두 1단위라 0/89였다. 두 계산 모두 틀리지 않았다. 어느 손절가가 Engine에 가까운지는 #93의 주제라 여기서 판정하지 않는다. BTC 0/91, SOL 59/73, XRP 93/94는 네 조합 모두 같다. |
| 4 | "#69의 새 전략(`signal-exit-atr`)" | `signal-exit-atr`는 자금 관리 정책의 id다(`services/trading-plugins/trading_plugins/money_management/signal_exit_atr.py`). |
| 5 | 표의 `supertrend-ema200-flip` "체결 28건", "8, 8건 실패" | 구간 1의 설정으로는 42건, 13건과 16건이다. 이슈가 이 전략의 자금 관리 설정을 적지 않아 그대로 재현할 수 없다. `donchian-breakout-atr`의 28건, 12건, 13건은 그대로 재현된다. |

### 9.2 지원 범위 밖의 종목과 수량(문서 규칙, 프로그램이 자동으로 막지 않는다)

구간 1 판은 아래 첫째 문제를 "별도 이슈로 다루기를 제안한다"고 적었다. 결정 2에 따라 그 문장을 지원 범위 규칙으로 바꾼다.
설계서에 넣을 글은 8.1절에 있다.

**첫째, 가격 격자.** 방식 1에서는 기록이 체결가를 따르므로 장부와 검사는 어느 가격에서나 맞는다. 다만 체결가가 소수 8자리
격자 위에 있으므로 실제로 매긴 슬리피지가 모형에서 벗어날 수 있고, 가격이 낮을수록 그 폭이 커진다. 1개당 예시는 다음과 같다.

| 가격(USDT) | 청산 비율 0.0001 | 진입 비율 0.0005 |
|---|---|---|
| 0.001 | 1개당 격자 오차 비율 5% | 1% |
| 0.00005 | 100%(1개 기준으로 체결가가 움직이지 않는 경계) | 20% |
| 0.00001 | 500% | 100%(1개 기준 경계) |

이 표는 가격 격자 하나만 본 예시다. 모형 금액이 거래 금액 전체에서 따로 반올림되므로 실제 차이는 이보다 클 수 있고, 경계
아래에서도 수량에 따라 체결가가 움직일 수 있다(2절의 사실 10). 그래서 (a) 실행 구간 1분봉 저가의 최솟값이 0.001 USDT 이하인
종목을 지원 대상에서 뺀다.

**조정자 문구에 대해.** 결정 2의 근거 문구("청산은 0.00005, 진입은 0.00001 아래에서 체결가가 기준가에서 움직이지 않는다",
"가격 0.001에서 5%와 1%")는 수량 1개를 기준으로 한 1개당 가격 격자 예시로는 맞지만, 보장으로 쓰면 틀린다. 반례가 2절의
사실 10에 있다(14절의 18번). 두 제외 한도는 그대로 두고 설계서 글은 예시로 적는다.

**둘째, 청산 주문의 수량.** `Engine._exit_request`(`engine.py` 1290~1303행)는 청산 주문의 수량을 `float(position.quantity)`
(1295행)로 만들고, `normalize_order`가 `to_decimal`로 `str`을 거쳐 소수 8자리로 되돌린다(`normalizer.py` 13~21행). 2^26을 넘으면
소수 8자리 수량이 그대로 돌아오지 않을 수 있다(2절의 사실 12). 줄어든 경우는 잔량이 남고, 합성 실행 하나에서 그 잔량 때문에
실행이 멈췄다(사실 11). 늘어난 경우는 `PositionBook`에서 `ValueError`가 된다(사실 13). 다른 귀결은 확인하지 않았다(4.4절).
그래서 (b) 체결 하나의 수량이 67,108,864개를 넘는 실행을 가격과 상관없이 지원 대상에서 뺀다.

**페이퍼.** 페이퍼 청산도 `float(position.quantity)`를 거친다(`services/wallet-service/wallet_service/application/service.py`
324행). 결정 2는 백테스트 규칙이므로 이 설계는 페이퍼에 넓히지 않는다. 페이퍼에도 같은 한도를 적을지는 남은 결정이다.

두 규칙은 문서에만 있다. 프로그램은 이를 자동으로 막지 않는다(2절의 사실 15).

## 10. 하지 않는 것

- 손절 기준점(#93), 호가 단위 반올림, #69의 작업.
- 지원 범위 규칙을 코드로 강제하는 일과 새 이슈를 만드는 일(결정 2).
- `Engine._exit_request`와 페이퍼 청산의 float 변환을 고치는 일.
- `slippage.apply`의 식, 반올림 순서, `_execution_price`의 체결가 계산을 바꾸는 일. 체결가는 지금과 같다.
- `_execution_price`의 반환형을 줄이는 일. 정리는 동작 변경과 섞지 않는다.
- 검사에 방향 검사(매수 체결가 ≥ 기준가)를 더하는 일.
- 거래 합 대조가 부분 청산을 더하지 않는 기존 동작을 바꾸는 일(4.4절, 지원 범위 안에서는 부분 청산이 생기지 않는다).
- 데이터베이스에 저장된 run이나 페이퍼 체결을 다시 쓰거나 다시 검사하는 일.
- 패키지 판(`pyproject.toml`)을 올리는 일.
- `EXECUTION.notional`의 기준을 맞추는 일. 데이터베이스 설계서 §5.3.3 `EXECUTION`의 `notional` 열(1755행)은 기준가 × 수량이라고
  적지만 코드는 체결가 × 수량을 기록한다(`engine.py` `_apply_fill` 1368행). 이 차이는 이 이슈 전부터 있었고 슬리피지 기록과
  검사에 쓰이지 않는다.

## 11. 닫는 조건(구간 2)

- 3절의 제품 코드 변경, 6.1절의 시험, 3.5절과 8절의 문서와 web 도움말 변경이 들어가 있다.
- 6.1절 (2)의 실행(SOL, XRP, BTC, ETH 가격대, 손절과 익절 포함)이 `passed`이고, 주입 시험에서 1단위 크거나 작은 기록이 저장된
  `cost_once`와 실행 상태를 실패로 만든다.
- `test_integrity_audit_is_fail_closed_for_grid_indicator_source_and_slippage`가 고치지 않은 채 통과한다.
- 바뀌는 기존 시험은 6.1절 (5)의 둘뿐이고, 새 판 `1.13.0`의 고정 해시가 6.1절의 네 값과 같다. 그 밖의 골든 값이나 기존 시험
  결과가 바뀌면 멈추고 보고한다.
- 6.3절의 QA 명령이 모두 exit 0이다.
- Codex 설계 검토(14절)와 코드 리뷰가 Blocking 0이고, `docs/acceptance-issue-104.md`의 모든 변이가 잡히고 되돌려졌다.
- `Closes #104` PR이 열려 있고 병합하지 않는다.

## 12. 기록: 구간 1의 비교와 방식 2

구간 1은 두 방식을 같은 기준으로 실측했다(커밋 `80c82dc`의 이 파일). 사용자는 방식 1을 골랐다.

- **방식 2(허용 오차를 수량에 맞춘다).** 기록은 그대로 두고 `_slippage_failures`의 허용치를
  `T(Q) = ⌊(Q + 10^8) / (2·10^8)⌋` 단위로 넓히는 안이었다. 이 한계는 유도되었고 1,551,914건과 실제 `Engine` 체결에서 위반이
  없었다.
- **비교 결과 요약.** 두 방식 모두 SOL과 XRP 실행을 `passed`로 만들고 체결가와 최종 평가액을 바꾸지 않는다. 방식 1은 순손익 합과
  평가액의 어긋남을 반올림 수준으로 줄이고, 방식 2는 그것을 그대로 둔다(XRP 0.00004, 큰 자본 DOGE 0.03, 합성 PEPE 57.53 USDT).
  주입한 오류를 방식 1은 하나도 놓치지 않았고, 방식 2는 값싼 종목에서 슬리피지를 통째로 빠뜨려도 놓쳤다. 두 방식 모두 판을
  올려야 거짓 `mismatched`가 생기지 않는다. 방식 1은 paper 지갑의 기록도 바꾸고, 방식 2는 백테스트 검사만 바꾼다.

## 13. 실험 파일

| 파일 | 내용 |
|---|---|
| `<R2>/planned_matcher2.py`, `<S2>/planned_evidence_sink.py`, `<S2>/planned_evidence_schema.py` | 3절 변경을 넣은 제품 파일 사본(검토 반영판) |
| `<R2>/pytest_services_planned2.txt` | 그 변경에서의 `pytest services -q` 출력 |
| `<R2>/test_matcher_r2.py`, `<R2>/test_paper_r2.py`, `<R2>/test_slippage_record_engine_r2.py`, `<R2>/test_engine_and_harness_r2.py` | 6.1절 시험 34건의 원형(마지막 파일은 기존 시험 파일의 사본에 4건을 더한 것) |
| `<R2>/run_protos.sh`, `<R2>/out_*.txt`, `<R2>/matcher_m5.py`, `<R2>/sink_m3.py`, `<R2>/sink_m4.py` | HEAD, 변경 뒤, 변이에서의 실행과 출력(6.4절) |
| `<R2>/identity_count.py`, `<R2>/grid_examples_annotated.txt`, `<R2>/paper_explore.py` | 2절의 사실 5와 10, 페이퍼 fixture 탐색 |
| `<R2>/sub_one_offgrid.py`, `<R2>/sub_one_offgrid.txt` | 3.4절의 8자리가 아닌 기준가 반례(HEAD에서 실행, 제품 코드 변경 없음) |
| `<S2>/proto2_planned.txt`, `<R2>/proto2_planned_matcher2.txt` | 6.1절 (2)의 측정 표 |
| `<S2>/plugin/pinprobe.py` | 새 판의 실제 해시를 읽는 pytest plugin |
| `<S2>/identity.py`, `<S2>/low_price.json`, `<S2>/repro_2p26.json`, `<S2>/float_bound.json`, `<S2>/round_up.txt`, `<S2>/eth_recount.txt` | 2절의 사실들 |
| `<S2>/orig/` | 되돌림에 쓴 원본 사본과 SHA-256 |

## 14. Codex 설계 검토

### 14.1 1차 검토

Codex(`gpt-6.2-sol`, reasoning xhigh)의 검토는 20건, 그중 Blocking 17건이었다. 각 지적을 코드와 실행으로 다시 확인했고 모두
받아들였다. 거부한 지적은 없다. 판 전달 시험(16번의 마지막 부분)과 페이퍼 한도(13번)는 받아들이되 처리 방식을 아래처럼 정했다.

| # | 등급 | 무엇이 틀렸나 | 어떻게 맞췄나(절) | 설계의 잘못인가 |
|---|---|---|---|---|
| 1 | Blocking | 판 목록이 데이터베이스 설계서 1496행(`1.3.0`)과 본 설계서 4132~4136행 다이어그램(`1.5.0`, 기본 14개)을 빠뜨렸다. | 3.5절, 8.1절, 8.2절에 더했다. 4885행과 4904행은 이력이라 둔다. | 예 |
| 2 | Blocking | "수량 1개 이상이면 내용이 바뀐다"고 썼다. 수량은 조건일 뿐이다(돈 골든은 50개인데 두 식 모두 3.02). `return_pct`의 성격도 구분하지 않았다. | 3.3절, 5절 | 예 |
| 3 | Blocking | web 도움말이 지원 범위 안에서 맞다고 썼다. 기준가 100, 수량 0.00000001개에서 비율이 0이 아니어도 기록이 0이다. | 3.5절에서 한 문장을 고치고 6.3절에 `npm test`와 `npm run typecheck`를 더했다. 그 문장을 고정한 web 시험은 없다. 고친 문장에 들어간 실행 설정 주장은 2차에서 지웠다(14.2절의 3번). | 예 |
| 4 | Blocking | "데이터베이스를 쓰지 않는다"고 썼지만 Engine 시험은 SQLite Evidence 파일을 만든다. | 0절, 6.1절: PostgreSQL 연결 없음, 일회용 SQLite | 예 |
| 5 | Non-blocking | 일치 실험은 299,614쌍을 비교했고 26자리는 관찰 최댓값이었다. | 2절의 사실 5, 증명은 3.4절 | 예 |
| 6 | Non-blocking | 클래스 다이어그램의 nullable, 키워드 전용 인자, `normalize_order` 인자, `PaperExecutionBroker` 의존, 직접 `fee` 호출이 틀리거나 빠졌다. | 4.1절 | 예 |
| 7 | Blocking | sequence의 순서가 틀렸다(브로커 반환, 진입 거부, EXECUTION 기록 뒤 장부와 현금, 평평할 때만 거래 완료, 예비 검사). | 4.2절 | 예 |
| 8 | Blocking | 2^26 sequence가 재현 하나를 일반 흐름처럼 그렸다. 수량 그대로, 반전, 다음 체결, 거래 합 실패 경로가 빠졌다. | 4.4절. 1차에서 더한 반전과 거래 합 경로는 2차 검토에서 틀린 것으로 확인되어 지웠다(14.2절의 1번). | 예 |
| 9 | Blocking | `P = R`의 조건을 "1개당 모형 금액이 반 단위보다 작을 때"로 썼다. 모형 금액 0과 체결가 반올림 동점도 있다. | 4.5절. 금액 동점과 체결가 동점을 나눴다. | 예 |
| 10 | Blocking | 순서도가 한 행만 보고 `cost_once`를 참으로 만들었고 상태를 audit가 정하는 것처럼 그렸다. | 4.6절. 모든 행 반복과 0행, 상태는 Engine이 정한다. | 예 |
| 11 | Blocking | status를 판정처럼 그렸다. 판정은 네 조건의 논리곱이고 적격 조건이 빠졌다. 해시 제외도 부정확했다. | 4.7절 | 예 |
| 12 | Blocking | 영향 목록이 `r_multiple`, `OUTCOME_BUCKET`, `eval_decision_json`, Gate와 판정, harness, 연구 계획 문서를 빠뜨렸다. | 5절, 3.5절(연구 계획 한 줄) | 예 |
| 13 | Blocking | 페이퍼의 반전 두 체결, 저장되는 스냅샷, 페이퍼 청산의 float 변환을 빠뜨렸다. | 4.3절, 5절, 9.2절. 결정 2는 백테스트 규칙이라 페이퍼에 넓히지 않고 남은 결정으로 보고한다. | 예 |
| 14 | Blocking | 신호 청산, 구간 종료 정리, 반전, 결측 정리, 봉 안과 펀딩 강제청산이 Engine을 통해 두 식을 가르는 시험이 없었다. | 6.1절 (2)의 `_OFF_GRID_COSTS` 경우, 6.1절 (3) 4건. 원형이 HEAD에서 실패하고 변경 뒤 통과한다(6.4절). | 예 |
| 15 | Blocking | 페이퍼 시험이 `PaperBroker.submit`에서 멈춰 저장 값과 스냅샷 합을 보지 않았다. | 6.1절 (4): `WalletService.process`의 반전, 가짜 연결이 받은 인자 | 예 |
| 16 | Blocking | 검사 시험이 실행 뒤 `audit()`만 불러 저장된 결과와 실행 상태를 보지 않았고, 거래 합만 어긋나는 경우가 없었다. 판 전달은 `MemoryCatalog`로 증명되지 않는다. | 6.1절 (2)의 주입 시험(종료 전 1단위, 저장된 상세와 상태)과 거래 합 시험. 판 전달은 기존 1756행 시험이 덮는다고 적고 새 시험은 두지 않았다. | 예 |
| 17 | Blocking | 기록 식을 저장 전 기준가로 계산하면 격자 밖 기준가에서 검사와 어긋난다(0.00040002와 0.00040000). 3.4절 증명은 체결 금액을 한도로 써서 틀렸다. | 3.1절(저장 피연산자), 3.4절(기록된 슬리피지 한도), 6.1절 (1)의 격자 밖 기준가 시험(변이 M1이 잡는다). 조정자가 결정 1 안이라고 확인했다. | 예 |
| 18 | Blocking | 가격 하한이 "모형과 5% 이내"를 보장하고 경계 아래 체결은 모두 움직이지 않는다고 썼다. 반례가 있다(9.09%, 경계 아래 한 단위). | 4.8절, 8.1절, 9.2절. 두 한도는 그대로 두고 수치를 1개당 예시로 적었다. 조정자 문구가 근사였다는 점도 적었다. | 예. 결정의 근거 문구를 보장처럼 옮긴 것이 이 설계의 잘못이다. |
| 19 | Blocking | `reference_price` 항목에 반올림 없는 등식이 남았고, 기준가 설명이 펀딩 강제청산(정산 가격)과 익절 갭(유리한 시가)을 틀리게 적었다. | 8.1절, 8.2절("무엇이 1차값인가" 포함). 데이터베이스 설계서의 기준가 규약 표는 2차에서 더했다(14.2절의 2번). | 예 |
| 20 | Non-blocking | 판만 되돌리는 변이를 두 판 시험이 잡는다고 썼다(판 단언 하나만 잡는다). 검사 반 단위 시험의 HEAD 실패가 다른 XRP 행에 섞였다. 자동 시험이 없는 분기를 표시하지 않았다. float 간격 설명이 부정확했다. | 6.4절, 6.1절 (2)(BTC 실행으로 옮기고 `expected`를 따로 단언), 6.2절, 2절의 사실 12, 8.1절 | 예 |

네 해시는 형식이 맞고 기존 fixture 키를 쓴다는 Codex의 확인은 2절의 사실 3과 맞는다.

### 14.2 2차 검토(확인)

Codex(`gpt-6.2-sol`, reasoning xhigh)의 확인은 1차의 18건이 해결되었고 8번과 19번이 남았으며 새 사실 오류가 다섯 건이라고
했다. 일곱 건 모두 Blocking이다. 각 지적을 코드와 실행으로 다시 확인했고 모두 받아들였다. 거부한 지적은 없다. 일곱 건 모두
이 설계가 쓴 문장의 잘못이다. 구현이 쓰지 않는 주장은 늘려 쓰지 않고 지웠다.

| # | 등급 | 무엇이 틀렸나 | 어떻게 맞췄나(절) | 설계의 잘못인가 |
|---|---|---|---|---|
| 1 | Blocking | (1차 8번) 2^26 sequence가 "다음 체결 없이 실행이 끝나는 경우는 없다"고 썼다. 구간 종료 정리도 `_exit_request`로 청산 주문 하나를 내므로(`engine.py` 759~793행) 그 주문이 줄면 잔량이 남은 채 끝날 수 있다. 금액이 남는 잔량 청산에서 `cost_once` 실패를 장담했지만, 앞선 부분 청산의 수수료와 슬리피지가 0이면 거래 합은 맞는다. | 4.4절은 확인한 귀결(수량이 늘면 `ValueError`, 줄면 잔량과 재현된 `IntegrityError`)만 그리고 나머지는 확인하지 않았다고 적었다. 같은 주장을 반복한 8.1절 "큰 수량", 9.2절, 6.2절 표도 줄였다. | 예 |
| 2 | Blocking | (1차 19번) 8.2절이 데이터베이스 설계서의 기준가 규약 표를 그대로 두었다. 그 표는 익절까지 불리한 쪽으로 적고 강제청산을 한 줄로 적는다. | 8.2절에 그 표(1783~1790행)의 세 행을 손절, 익절, 봉 안 강제청산, 펀딩 소진 강제청산 네 행으로 바꾸는 편집을 더했다. 근거는 `matcher.py` `_protection_reference`, `engine.py` `_funding_price`다. 신호 체결, `DATA_GAP`, `END_OF_DATA` 행은 코드와 맞아 그대로 둔다. | 예 |
| 3 | Blocking | web 도움말 새 문장이 적용 비율이 실행 설정에 저장된다고 썼다. Evidence는 `dict(config.cost_values)`만 저장하고(`engine.py` 2483행), 비율이 빠질 수 있으며, `BacktestCostModel.slippage`(`cost_model.py` 89행)는 기본값을 쓰거나 표준 모형으로 주문마다 비율을 구한다. | 3.5절의 새 문장을 "값이 0이면 기록된 슬리피지 비용이 없다는 뜻입니다." 하나로 줄였다. | 예 |
| 4 | Blocking | "수량 1개 미만이면 기록이 바뀌지 않는다"를 기준가 조건 없이 썼다. 이 한도는 8자리 기준가를 전제한다. 내보낸 `liquidation_fill`에 기준가 0.001062516, 수량 0.8개, 청산 비율 0.0001을 주면 모형 9단위, 새 규칙 10단위다(`<R2>/sub_one_offgrid.txt`에서 재현). | 3.3절, 3.4절, 5절에서 "기준가가 소수 8자리인 체결(내장 Engine)"로 한정하고 반례를 적었다. 내장 Engine의 기준가는 모두 8자리다(2절의 사실 9, `liquidation.py`의 `quantize_price`). | 예 |
| 5 | Blocking | 페이퍼 sequence가 `false` 반환과 예외 뒤 되돌림을 한 분기로 그렸다. 삽입이 행을 돌려주지 않으면 rollback 뒤 `False`이고, 예외는 rollback 뒤 다시 던져져(`wallet_repository.py` 233~235행) `process` 밖으로 나간다(`service.py` 226행). | 4.3절의 분기를 둘로 나눴다. | 예 |
| 6 | Blocking | `OUTCOME_BUCKET`이 손익 부호로만 나뉜다고 썼다. 분류는 `r_multiple >= 2.0`, `r_multiple <= -1.0`도 쓰고, 행이 `r_multiple`을 저장하므로 분류가 같아도 행은 바뀐다. | 5절의 행을 짧게 고쳤다. | 예 |
| 7 | Blocking | harness에서 "통과하게 된 fold가 평가 대상이 된다"고 썼다. IS/OOS와 walk-forward는 상태와 상관없이 모든 실행의 PF를 쓰고, Monte Carlo는 마지막 fold의 R 배수를 쓴다(`harness.py` 73~74행, 155행, 200행, `sweep`은 상태로 거르지 않는다). | 5절의 행을 "입력이 작은 차이만큼 바뀌고 어느 실행을 쓰는지는 바뀌지 않는다"로 고쳤다. | 예 |

### 14.3 셋째 확인(Blocking 1건)

8.2절의 펀딩 소진 강제청산 행이 `Engine._funding_price`의 마지막 대체 경로(정산 시각까지 닫힌 캔들이 없으면 그 시각 전에 열린 마지막 전략 캔들의 종가)를 빠뜨렸다. 설계의 잘못이며 그 행을 고쳤다.
