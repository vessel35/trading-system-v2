# 이슈 #104 인수 시험(7단계) 기록: 슬리피지 기록과 `cost_once` 검사를 일부러 깨뜨리고 시험이 잡는지 확인한다

- 브랜치: `fix/issue-104-slippage-record-and-audit`
- 기준 스냅숏: HEAD `3513b9d`(코드 리뷰를 마친 diff를 작업 세션이 로컬에 커밋한 것)
- 설계: `docs/design-issue-104-slippage-record-and-audit.md` 6.1절(새 시험), 6.2절(시험 계획 표), 6.4절(변이 M1~M5와 판 되돌리기), 6.4절 끝 문단(7단계에서 더 깨뜨릴 것)
- 분류: money-path
- 수행: 7단계 stage agent(Opus 5.5, effort high), 2026-12-17

## 1. 방법

| 항목 | 값 |
|---|---|
| 시작 시 `git status --porcelain --untracked-files=all` | `?? .env.bak-m4pro` 한 줄이다. 세션 scratch 디렉터리의 `accept/baseline_status.txt`에 저장했다. |
| 원본 보관 | 깨뜨릴 여섯 파일(`matcher.py`, `evidence_sink.py`, `evidence_schema.py`, `engine.py`, wallet-service의 `service.py`, `wallet_repository.py`)을 시작 전에 `accept/orig/`로 복사하고 SHA-256을 `accept/orig/SHA256`에 적었다. |
| 파괴 적용 | `accept/mutate.py`가 파괴 하나마다 대상 파일이 원본 사본과 같은지 확인하고, 정확한 문자열 치환(일치 1회를 단언)으로 파괴를 넣고, 적용된 diff를 `accept/diff_<id>.txt`로 남겼다. 한 번에 파괴 하나만 넣었다. |
| 파괴마다 돌린 시험 | 깨뜨린 파일이 속한 서비스의 기본 시험 층 전체를 서비스 디렉터리에서 `../../.venv/bin/python -m pytest -q -p no:cacheprovider --no-header -rf tests`로 돌렸다. `matcher.py`는 core-lib, backtest-service, wallet-service 세 서비스 모두, backtest-service의 파일은 backtest-service, wallet-service의 파일은 wallet-service를 돌렸다. 서비스의 `pyproject.toml`이 `-m "not integration and not acceptance"`를 넣으므로 `integration`과 `acceptance` 시험은 돌리지 않았다. |
| 기준 결과(파괴 전) | core-lib 1683 passed, backtest-service 408 passed, 2 skipped, 33 deselected, wallet-service 34 passed, 2 deselected(`accept/out_baseline_all.txt`). |
| bytecode | 파괴마다 다른 `PYTHONPYCACHEPREFIX`(`accept/pyc_<id>`)를 썼다. 같은 초, 같은 크기의 편집이 옛 bytecode를 다시 쓰는 일을 막기 위해서다. |
| 되돌리기 | 시험이 끝나면 `accept/orig/`의 사본을 원래 자리로 복사하고, 복사 직후 SHA-256이 파괴 전 값과 같음을 확인했다(38건 모두 같음, `accept/results.jsonl`의 `restored`). 마지막에 여섯 파일 모두 `shasum -a 256 -c`가 OK였고, `git hash-object`가 `git rev-parse HEAD:<파일>`과 같았다. `git checkout`, `git reset --hard`, `git stash`는 쓰지 않았다. |
| 데이터베이스 | 쓰지 않았다. 위 시험 층은 PostgreSQL에 닿지 않고, Engine 시험은 `tmp_path`의 일회용 SQLite Evidence 파일만 쓴다. |

파괴 번호의 머리글자는 대상의 종류를 뜻한다. R은 `matcher._fill`의 기록 식과 피연산자, P는 체결 경로별 파괴, A는 `_slippage_failures`의 허용치와 비교와 반올림, G는 검사 결과가 `cost_once`, 저장된 상세, Hard Gate, `integrity_status`로 전달되는 길, V는 판 상수, W는 페이퍼 경로다.
설계 6.4절의 변이와의 대응은 M1이 R01, M2가 A01, M3이 A04, M4가 A08, M5가 R06, "판만 `1.12.0`으로 되돌림"이 V01, "`abs(P − R8)` 대신 `P − R8`"이 R04, "기록을 모형 금액으로 되돌리기"가 R05, "`delta > 0`은 무효"가 A02다.

줄 번호는 HEAD 파일 기준이다. `M`은 `services/core-lib/core_lib/execution/matcher.py`, `S`는 `services/backtest-service/backtest_service/adapters/evidence_sink.py`, `E`는 `services/backtest-service/backtest_service/engine/engine.py`다.

시험 이름은 다음처럼 줄여 쓴다.

| 줄임 | 시험 |
|---|---|
| T-path[경우] | `services/core-lib/tests/test_execution.py::test_every_fill_path_records_the_slippage_its_price_implies`(13경우) |
| T-low | 같은 파일 `test_a_price_too_low_to_move_records_no_slippage` |
| T-half | 같은 파일 `test_a_half_unit_record_rounds_to_even` |
| T-offgrid | 같은 파일 `test_an_off_grid_reference_records_from_the_stored_reference` |
| L[전략-가격대] | `services/backtest-service/tests/test_slippage_record_engine.py::test_fills_at_four_price_levels_record_the_slippage_their_price_implies`(9건) |
| INJ[±1] | 같은 파일 `test_a_one_unit_fill_slippage_error_fails_the_persisted_check_and_the_run` |
| TRADE | 같은 파일 `test_cost_once_fails_a_trade_slippage_total_one_unit_off` |
| AHALF | 같은 파일 `test_the_audit_rounds_a_half_unit_to_even` |
| EXIT[경우] | `services/backtest-service/tests/test_engine_and_harness.py::test_engine_exit_paths_record_the_slippage_their_price_implies`(reversal, data-gap, intrabar-liquidation, funding-liquidation) |
| FAILCLOSED | 같은 파일 `test_integrity_audit_is_fail_closed_for_grid_indicator_source_and_slippage`(기존, 바꾸지 않은 시험) |
| PIN | 같은 파일 `test_hashed_evidence_content_is_pinned_to_its_schema_version` |
| SCHEMA | `services/backtest-service/tests/test_evidence_schema.py::test_schema_creates_15_basic_and_7_extension_strict_tables` |
| W-REV | `services/wallet-service/tests/test_paper_adapters.py::test_paper_reversal_persists_the_slippage_its_prices_imply` |

## 2. 파괴별 결과

| id | 파괴 | 파일과 줄 | 잡은 시험(실패한 것) | 결과 | 비고 |
|---|---|---|---|---|---|
| R01 | 기록을 저장 전 기준가와 수량으로 계산(`abs(actual_price - reference_price) * quantity`) | M 120 | T-offgrid | 잡힘 | 설계 M1의 예측과 같다. |
| R02 | 수량만 저장 전 값으로(`* quantity`) | M 120 | 없음 | 무효 | 같은 뜻의 변이다. 아래 3.1절. |
| R03 | 저장 기준가를 `quantize_price` 대신 `ROUND_DOWN`으로 8자리 자름 | M 118 | 없음 | 살아남음(시험 없음) | 아래 3.2절. |
| R04 | `abs`를 뺌(`(actual_price - stored_reference) * stored_quantity`) | M 120 | core 9건(T-path 일곱, T-half, T-offgrid), backtest 20건 실패와 7건 오류(L 9건, INJ 둘, TRADE, AHALF, EXIT 넷, `test_entry_check_refused_reversal_with_costs_charges_only_the_close`, `test_all_mode_strategy_input_and_broker_requests_match_with_costs`, `test_all_mode_full_registry_with_reference_symbol_keeps_fills_and_costs`), wallet 5건(W-REV, `test_runner.py` 둘, `test_wallet_service.py` 둘) | 잡힘 | 체결가가 기준가보다 낮은 체결에서 음수 기록이 `Fill.__post_init__`의 "fee and slippage must be non-negative"로 거부된다. 설계 6.4절의 예측과 같다. |
| R05 | 기록을 모형 금액 `abs(signed_slippage)`로 되돌림 | M 107, 148 | core 14건(T-path 13경우 모두, T-low), backtest 11건(EXIT 넷, L 일곱: BTC 둘을 뺀 전부), wallet 1건(W-REV) | 잡힘 | 고치기 전 코드로 되돌리는 파괴다. BTC 가격대 L 둘이 통과하는 것은 설계 6.1절 표의 "모형 금액과 기록의 최대 차이 0"과 같다. |
| R06 | 기록의 반올림을 `ROUND_HALF_UP`으로 | M 120 | T-half | 잡힘 | 설계 M5의 예측과 같다. |
| R07 | 기록의 반올림을 `ROUND_DOWN`(절사)으로 | M 120 | core 6건(T-path의 market buy, market sell, spot buy, stop-market buy gap, long target gap, funding liquidation), backtest 16건(L 9건, INJ 둘, TRADE, AHALF, EXIT[reversal], `test_entry_check_refusal_with_costs_charges_nothing`, `test_entry_check_refused_reversal_with_costs_charges_only_the_close`), wallet 1건(W-REV) | 잡힘 | |
| R08 | 기록의 바깥 `quantize_amount`를 뺌 | M 120 | 없음 | 무효 | 같은 뜻의 변이다. 아래 3.1절. |
| P01 | 갭 체결(`gap_filled`)만 모형 금액을 기록 | M 107, 148 | T-path[stop-market buy, gap], T-path[long stop, gap], T-path[long target, gap], L[supertrend-ema200-flip-XRP-off-grid] | 잡힘 | |
| P02 | 수량이 깎인 체결(`qty_truncated`)만 모형 금액을 기록 | M 107, 148 | T-path[margin-truncated buy], EXIT[reversal], L[supertrend-ema200-flip-XRP-off-grid] | 잡힘 | |
| P03 | 강제청산(`ExitReason.LIQUIDATION`)만 모형 금액을 기록 | M 107, 148 | T-path[liquidation, in bar], T-path[funding liquidation], EXIT[intrabar-liquidation], EXIT[funding-liquidation] | 잡힘 | 봉 안 강제청산과 펀딩 소진 강제청산 두 경로가 모두 잡힌다. |
| P04 | 펀딩 소진 강제청산(`liquidation_fill`)만 모형 금액을 기록(`_fill` 결과를 `replace(fill, slippage=abs(model))`로 바꿈) | M 547~556 | T-path[funding liquidation], T-half, T-offgrid, 기존 `test_funding_exhaustion_liquidation_fill_is_deterministic`, EXIT[funding-liquidation], 기존 `test_funding_margin_exhaustion_liquidates_without_negative_cash` | 잡힘 | 봉 안 강제청산은 이 파괴의 영향을 받지 않으므로 펀딩 경로만 따로 잡히는지 본 것이다. |
| P05 | 손절(`STOP_LOSS`)만 모형 금액을 기록 | M 107, 148 | T-path[long stop, in bar], T-path[short stop, in bar], T-path[long stop, gap], L 일곱(BTC 둘 제외) | 잡힘 | |
| P06 | 익절(`TAKE_PROFIT`)만 모형 금액을 기록 | M 107, 148 | T-path[long target, in bar], T-path[long target, gap], T-path[short target, in bar], L 일곱(BTC 둘 제외) | 잡힘 | |
| P07 | 브로커 경로의 청산(`order.reduce_only`이고 `exit_reason`이 없는 체결: 신호 청산, 구간 종료, 결측 직전 정리, 반전 청산)만 모형 금액을 기록 | M 107, 148 | EXIT[reversal], EXIT[data-gap], L[supertrend-ema200-flip-XRP-off-grid], W-REV | 잡힘 | core-lib 시험은 이 경로를 부르지 않으므로 통과했고, Engine과 페이퍼 시험이 잡았다. |
| P08 | 진입 체결만 모형 금액을 기록 | M 107, 148 | core 6건(T-path의 market buy, market sell, margin-truncated buy, spot buy, stop-market buy gap, T-low), EXIT 넷, L[supertrend-ema200-flip-XRP-off-grid], W-REV | 잡힘 | |
| P09 | 매도 체결만 모형 금액을 기록 | M 107, 148 | core 7건(T-path의 market sell, long stop 둘, long target 둘, liquidation in bar, funding liquidation), EXIT 넷, L 일곱(BTC 둘 제외), W-REV | 잡힘 | |
| P10 | 갭 체결의 체결가 계산에 `gap_filled=False`를 넘김(갭 배수 2를 잃음) | M 112 | T-path[stop-market buy, gap], T-path[long stop, gap], T-path[long target, gap] | 잡힘 | 기록 식은 그대로라 Engine 시험의 기록 대조는 통과하고, 기대 체결가를 고정한 core-lib 표가 잡는다. |
| A01 | 검사 허용치를 `delta > 1`로 되돌림 | S 720 | INJ[1], INJ[-1] | 잡힘 | 설계 M2의 예측과 같다. |
| A02 | `delta != 0`을 `delta > 0`으로 | S 720 | 없음 | 무효 | 같은 뜻의 변이다. 아래 3.1절. |
| A03 | 비교를 뒤집음(`delta == 0`) | S 720 | backtest 61건(L 9건, INJ 둘, TRADE, AHALF, EXIT 넷, PIN, 결정성 시험, 진입 검사 시험, 전략별 Engine 시험 등) | 잡힘 | 깨끗한 모든 실행이 `cost_once` 실패가 된다. |
| A04 | 검사의 반올림을 `ROUND_HALF_UP`으로 | S 718 | AHALF | 잡힘 | 설계 M3의 예측과 같다. |
| A05 | 검사의 반올림을 `ROUND_DOWN`으로 | S 718 | backtest 14건(L 9건, INJ 둘, TRADE, AHALF, EXIT[reversal]) | 잡힘 | |
| A06 | 검사에서 `abs`를 뺌(`Decimal(price - reference_price)`) | S 714 | backtest 18건(L 9건, INJ 둘, TRADE, AHALF, EXIT 넷, `test_entry_check_refused_reversal_with_costs_charges_only_the_close`) | 잡힘 | |
| A07 | 허용치를 수량에 맞춤(`delta > (quantity + 10**8) // (2 * 10**8)`, 구간 1의 방식 2) | S 720 | 없음 | 살아남음(시험 없음) | 아래 3.3절. |
| A08 | 거래 합 SQL에서 슬리피지 비교를 뺌 | S 507 | TRADE | 잡힘 | 설계 M4의 예측과 같다. |
| A09 | 검사가 진입 체결만 봄(`WHERE reduce_only = 0`) | S 708 | 없음 | 살아남음(시험 없음) | 아래 3.4절. |
| G01 | `cost_once`가 체결별 슬리피지 실패를 무시 | S 513 | FAILCLOSED, INJ[1], INJ[-1] | 잡힘 | |
| G02 | 저장되는 상세의 `slippage_failures`를 빈 목록으로 | S 589 | INJ[1], INJ[-1], AHALF | 잡힘 | |
| G03 | 저장되는 상세의 `slippage_failure_count`를 0으로 | S 586 | FAILCLOSED | 잡힘 | 새 시험은 이 개수를 보지 않고 기존 시험이 잡는다. |
| G04 | 실패 항목의 `expected`에 `stored`를 넣음 | S 725 | INJ[1], INJ[-1], AHALF | 잡힘 | |
| G05 | 실패 항목의 `scaled_unit_delta`를 부호 있는 차이로 | S 726 | INJ[-1] | 잡힘 | 기록이 1단위 작은 경우만 부호가 달라지므로 −1 경우 하나가 잡는다. |
| G06 | Hard Gate가 예비 무결성 결과를 무시(`if not coverage_failed:`) | E 819 | INJ[1], INJ[-1] | 잡힘 | 두 시험의 `rationale == "hard gate failed: cost_once"` 단언이 잡는다. |
| G07 | `integrity_status`를 늘 `"passed"`로 | E 876 | INJ[1], INJ[-1], 기존 `test_deterministic_check_fails_on_catalog_config_or_previous_hash_mismatch` | 잡힘 | |
| V01 | `EVIDENCE_SCHEMA_VERSION`을 `"1.12.0"`으로 되돌림 | `evidence_schema.py` 13 | SCHEMA | 잡힘 | 설계 6.4절과 2절 사실 2의 예측대로 판 단언 하나만 잡는다. PIN은 옛 항목을 골라 통과한다. |
| V02 | `EVIDENCE_SCHEMA_VERSION`을 `"1.13.1"`로 | `evidence_schema.py` 13 | SCHEMA, PIN | 잡힘 | 고정 해시 표에 없는 판이라 PIN도 실패한다. |
| W01 | 페이퍼 스냅숏의 `slippage_total`이 마지막 체결만 셈 | `services/wallet-service/wallet_service/application/service.py` 392 | W-REV | 잡힘 | 반전의 두 체결 합(11.77793847)을 고정한 단언이 잡는다. |
| W02 | 페이퍼 `fills` 행의 `slippage` 자리에 `fill.fee`를 넣음 | `services/wallet-service/wallet_service/infrastructure/wallet_repository.py` 163 | W-REV | 잡힘 | |

각 파괴의 전체 출력은 세션 scratch 디렉터리의 `accept/out_<id>.txt`, 적용한 diff는 `accept/diff_<id>.txt`, 요약은 `accept/results.jsonl`에 있다.

## 3. 잡히지 않은 파괴의 판단

### 3.1 무효(같은 뜻의 변이) 3건

- **R02.** `_fill`에 들어오는 수량은 모두 이미 8자리 격자 위에 있다. `match`는 `Order.remaining_quantity()`(`services/core-lib/core_lib/types/order.py` 179~181행, `quantize_amount`)나 `recompute_qty_and_stop`의 `quantize_amount` 결과를 넘기고, `resolve_triggers`와 `liquidation_fill`은 `Position.quantity`를 넘기는데 `Position.__post_init__`이 수량을 반올림한다. 그래서 `quantity`와 `quantize_amount(quantity)`는 늘 같고, 행동이 달라지는 입력이 없다. 3.2절의 탐침을 이 파괴에도 돌려 기록이 HEAD와 같음(`MATCH`)을 확인했다(`accept/probe/probe_R02.txt`).
- **R08.** `Fill.__post_init__`(`services/core-lib/core_lib/types/fill.py` 41행)이 `slippage`를 같은 `quantize_amount`로 다시 반올림하므로 바깥 반올림을 빼도 저장되는 값은 같다.
- **A02.** `delta = abs(stored - expected)`이고 정수이므로 `delta != 0`과 `delta > 0`은 같은 뜻이다. 설계 6.4절도 무효로 적었다.

### 3.2 R03: 살아남음, 시험이 없다

저장 기준가를 반올림 대신 절사로 구하면, 9번째 자리 이하가 올림 쪽인 기준가에서 기록이 `Fill`이 저장하는 기준가와 어긋난다. 탐침(`accept/probe/probe_ref.py`)으로 T-offgrid와 같은 포지션과 비용에 기준가 `Decimal("1.000000006")`을 주었다. HEAD에서는 저장 기준가 1.00000001, 체결가 0.99990001, 기록 0.00040000으로 검사 식과 같았다. R03에서는 기록이 0.00039996이 되어 검사 식(0.00040000)과 4단위 다르다(`accept/probe/probe_R03.txt`). 따라서 유효한 파괴이고, 시험이 빠져 있다. T-offgrid의 기준가 1.000000004는 반올림과 절사가 같은 값(1.00000000)을 내므로 이 둘을 가르지 못한다.

영향 범위: 설계 2절 사실 9대로 내장 Engine은 보호 수준과 펀딩 정산 가격을 8자리로 넣으므로 표준 Engine 실행에서는 이 차이가 생기지 않는다. 8자리보다 긴 기준가는 `liquidation_fill`이나 `resolve_triggers`(손절, 익절 가격 인자)를 직접 부르는 경우에만 들어온다. 빠진 시험: T-offgrid에 9번째 자리가 올림 쪽인 기준가(예: 1.000000006, 기대 기록 0.00040000) 경우를 더한다.

### 3.3 A07: 살아남음, 시험이 없다

검사 허용치를 수량에 맞추는 식(구간 1에서 사용자가 고르지 않은 방식 2)으로 바꾸어도 어떤 시험도 실패하지 않았다. 1단위 오차를 넣는 시험(INJ)은 BTC 가격대 실행의 첫 체결에 오차를 넣는데, 그 실행(`donchian-breakout-atr`)의 수량이 모두 1개 미만(설계 6.1절 표의 최대 0.09104741개)이라 수량 허용치가 0이 되어 이 파괴와 정답 코드를 가르지 못한다. FAILCLOSED의 100단위 오차와 AHALF의 98단위 오차도 수량 허용치보다 크다.

탐침(`accept/probe/probe_audit.py`)으로 XRP 가격대 `donchian-breakout-atr` 실행(HEAD에서 `passed`)의 첫 청산 체결(execution_id 2, 수량 3200.35220397개)에 ±1단위 오차를 넣고 `_slippage_failures()`를 불렀다. HEAD에서는 두 경우 모두 그 행이 실패로 나왔고, A07에서는 실패 목록이 비었다(`accept/probe/probe_A07.txt`). 따라서 유효한 파괴이고, 시험이 빠져 있다. 사용자 결정 1의 "허용치 0(정확히 일치)"으로 되돌아오는 회귀를 지금 시험은 잡지 못한다. 빠진 시험: 수량이 1개 이상인 체결(XRP나 SOL 가격대)에 1단위 오차를 넣고 `cost_once` 실패와 그 행의 상세를 단언한다.

### 3.4 A09: 살아남음, 시험이 없다

검사가 진입 체결(`reduce_only = 0`)만 보도록 바꾸어도 어떤 시험도 실패하지 않았다. 체결 기록을 변조하는 시험(INJ, AHALF, FAILCLOSED)이 모두 execution_id 1, 곧 첫 진입 체결만 바꾸기 때문이다. 청산 체결의 기록 오차는 거래 합(`TRADE.slippage`)에도 같이 실리므로 거래 합 대조도 잡지 못한다. 3.3절과 같은 탐침에서 A09는 청산 체결의 ±1단위 오차를 놓쳤다(`accept/probe/probe_A09.txt`). 따라서 유효한 파괴이고, 시험이 빠져 있다. 3.3절에 적은 시험을 청산 체결에 넣으면 A07과 A09를 함께 잡는다.

## 4. 합계

| 구분 | 건수 | id |
|---|---|---|
| 파괴 | 38 | R01~R08, P01~P10, A01~A09, G01~G07, V01~V02, W01~W02 |
| 잡힘 | 32 | 위 표에서 "잡힘"인 것 |
| 무효(같은 뜻의 변이) | 3 | R02, R08, A02 |
| 살아남음(시험 없음) | 3 | R03, A07, A09 |

설계 6.4절이 이름 붙인 변이(M1~M5, 판 되돌리기, `P − R8`, 모형 금액으로 되돌리기)는 모두 설계가 예측한 시험에 잡혔고, `delta > 0`은 설계대로 무효였다.

## 5. 빠진 시험(작업 세션에 넘긴다)

이 단계는 시험이나 제품 코드를 바꾸지 않는다. 아래는 4단계에서 더할 시험이다.

1. **수량이 1개 이상인 청산 체결의 1단위 오차(A07, A09).** `services/backtest-service/tests/test_slippage_record_engine.py`에 XRP 가격대 실행의 첫 청산 체결(수량이 1개 이상)에 ±1단위 오차를 넣는 시험을 더한다. INJ처럼 `_fill`을 감싸 넣거나, 실행 뒤 `EXECUTION` 행을 바꾸고 `audit`을 부른 뒤 `cost_once`가 거짓이고 `slippage_failures`가 그 행 하나인지 단언한다.
2. **올림 쪽 격자 밖 기준가(R03).** `services/core-lib/tests/test_execution.py`의 T-offgrid에 기준가 `Decimal("1.000000006")` 경우를 더해 `fill.reference_price == 1.00000001`, `fill.slippage == 0.00040000`을 단언한다.

## 6. 끝난 뒤의 작업 트리

`git status --porcelain --untracked-files=all`은 시작 때의 `?? .env.bak-m4pro`에 이 기록 파일 `?? docs/acceptance-issue-104.md`만 더한 두 줄이다. 깨뜨린 여섯 파일은 모두 HEAD blob과 같다.

## 7. 빠진 시험을 더한 뒤(4단계)

5절의 두 시험을 4단계에서 더했다. 제품 코드는 바꾸지 않았다.

| 더한 시험 | 파일 |
|---|---|
| `test_a_one_unit_error_on_a_multi_unit_exit_fill_fails_cost_once`(`delta`가 +1과 −1) | `services/backtest-service/tests/test_slippage_record_engine.py` |
| `test_an_off_grid_reference_that_rounds_up_records_from_the_stored_reference` | `services/core-lib/tests/test_execution.py` |

살아남았던 세 파괴를 같은 diff(`accept/diff_<id>.txt`)로 하나씩 다시 넣고 새 시험을 돌린 뒤 되돌렸다. 파괴마다
`PYTHONPYCACHEPREFIX`를 따로 두었고, 되돌린 뒤 `evidence_sink.py`와 `matcher.py`의 SHA-256이 파괴 전과 같았다.

| 파괴 | 실패한 시험 | 판정 |
|---|---|---|
| A07(허용치를 수량에 맞춤) | `test_a_one_unit_error_on_a_multi_unit_exit_fill_fails_cost_once[1]`, `[-1]` | 잡힘 |
| A09(검사가 진입 체결만 봄) | `test_a_one_unit_error_on_a_multi_unit_exit_fill_fails_cost_once[1]`, `[-1]` | 잡힘 |
| R03(저장 기준가를 절사로 구함) | `test_an_off_grid_reference_that_rounds_up_records_from_the_stored_reference`(기록 0.00039996, 기대 0.00040000) | 잡힘 |

고친 합계는 파괴 38건 가운데 잡힘 35건, 무효 3건(R02, R08, A02), 살아남음 0건이다.
