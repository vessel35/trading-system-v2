# 이슈 #70 설계: 진입 체결 뒤 실제 체결가로 청산가와 손절을 다시 견준다

- 이슈: GitHub issue #70 `[03] 체결 뒤 실제 체결가로 청산 안전성을 다시 검사한다(실행 계층)`
- 브랜치: `fix/70-post-fill-liquidation-safety`
- 단계: 2(설계) 작성 2026-12-04, 3(Codex 설계 검토) 반영 2026-12-04, Codex 확인 검토(2차) 반영 2026-12-04, 3차 확인 검토 반영 2026-12-04(마지막 설계 회차). 줄 번호는 모두
  HEAD `95a8533` 기준이며, 인용은 파일 이름과 함수 이름을 먼저 쓴다.
- 분류: **money-path**(`.claude/OBJECTIVE.md`). 진입 체결 처리, 진입 거부, Evidence 기록과 감사가 바뀐다.
- 처리 방식: **안 A(진입 거부)**. 사람이 2026-12-04에 골랐다(선택 기록). 본문의 다이어그램, pseudo code, DDL, 시험은 안 A만
  다룬다. 안 B(손절을 청산가로 당김)는 4절의 비교와 부록 B에 비교 기록으로만 남고 구현하지 않는다.
- `<S>`는 이 단계의 scratch 디렉터리
  `/private/tmp/claude-501/-Users-vincent-Projects-trading-system-v2/c272a819-7131-4d96-b88c-72716d5fe8e1/scratchpad`다.
  저장소 파일은 이 문서 말고는 읽기만 했다. 시제품은 `<S>/probe/`의 스크립트가 HEAD 코드를 한 프로세스 안에서 감싸 돌린
  것이고, 어떤 명령도 PostgreSQL에 연결하지 않았다. 검토 반영의 시제품은 `<S>/probe/revA.py`(고친 안 A의 판단, DDL, 감사),
  `<S>/probe/scen.py`(시나리오 실행), `<S>/probe/audit_probe.py`(감사 변조 사례), `<S>/probe/extra.py`(현물, funding 경계,
  불변식), `<S>/probe/revA_plugin.py`(기본 시험 층 전체에 거는 pytest plugin)다. 2차 반영의 시제품은 `<S>/probe/revA2.py`(이
  문서의 최종 DDL, 기록, 감사), `<S>/probe/audit_probe2.py`(감사 변조 사례), `<S>/probe/hugeprice.py`(전략이 준 큰 가격),
  `<S>/probe/revA2_plugin.py`다. `scen.py`는 `REVA_MODULE=revA2`로 2차 시제품을 쓴다. 3차 반영의 시제품은 `<S>/probe/revA3.py`(이 문서의 최종 감사 SQL),
  `<S>/probe/audit_probe3.py`, `<S>/probe/revA3_plugin.py`다.

## 선택 기록

- **선택: 안 A(진입 거부).** 2026-12-04, 사람이 골랐고 관리자 세션이 전달했다. `.claude/OBJECTIVE.md`의 **Decision** 줄에
  기록되어 있다. 4.4절의 제안과 같은 안이다.
- **승인:** 데이터베이스 층 시험 5건(V15, 10.2절)을 개발 `backtest_db`에서 실행하는 것을 사용자가 승인했고, 같은 Decision
  줄에 기록되어 있다. 범위는 그 5건이 실행 중에 남기는 카탈로그 행에 한한다. 남은 행의 run 식별자는 QA 기록과
  `worker_done` 보고에 적는다. 그 밖의 DB 쓰기는 승인 범위 밖이다.
- 구현은 0~12절만 따른다. 부록 B는 구현 대상이 아니다.

## 0. 분류와 범위

| 항목 | 판정 | 근거 |
|---|---|---|
| money-path | 맞음 | `Engine._apply_fill`의 진입 처리, 진입 거부, `CANDIDATE_EVENT`, 새 Evidence 엔티티, 감사(`evidence_complete`, `timestamp_order`)가 바뀐다. |
| 바뀌는 판단 | 하나 | 새로 연 선물 포지션이 체결가 기준 청산가 앞에서 보호되는가. 보호의 두 조건은 D4(손절이 청산보다 먼저 이긴다)와 D9(체결가 자체가 청산가에 닿지 않았다)다. 보호되지 않으면 진입을 거부한다. |
| 범위 밖 | OBJECTIVE 그대로 | 정책의 계획 단계 검사, 라이브·페이퍼 경로, 강제청산 수신, 1분 집행 피드, 의존성, 시험 fixture 예외 밖의 DB 쓰기. |

## 1. 지금 잘못된 것

| # | 내용 | 근거 |
|---|---|---|
| P1 | `Engine._apply_fill`은 진입 체결의 청산가를 `fill.price`로 다시 계산해 포지션에 저장하지만, 손절은 신호의 값 그대로 두고 둘을 견주지 않는다. | `services/backtest-service/backtest_service/engine/engine.py` `_apply_fill`(1297~1315행 청산가, 1349~1353행 `_stop_price`) |
| P2 | 이슈 예시가 HEAD에서 그대로 재현된다. 5배 롱, 판단 봉 종가 100, 손절 85(계획 청산가 80.4), 다음 봉 시가 110 체결이면 청산가 88.44가 손절 85보다 먼저 닿아 거래가 `LIQUIDATION`으로 끝난다. 그런데 최초 위험 금액(R0, `TRADE.r0`)은 닿지 않는 손절 85로 계산된 166.66666675이고 Evidence 어디에도 "손절을 지킬 수 없었다"는 사실이 없다. | V10 |
| P3 | 계획 단계 검사는 Turtle과 signal-exit-atr에만 있다. manual 정책은 검사 없이 `liquidation_safe: True`를 적고, 정책을 거치지 않는 `TradingSignal` 전략은 검사 자체가 없다. 실행 계층의 검사가 유일한 공통 관문이어야 한다. | V6 |
| P4 | 체결가가 이미 청산가에 닿았거나 넘은 진입도 열린다(롱이면 체결가 ≤ 청산가). 롱의 청산가 대 체결가 비율은 `1 − 1/leverage + mmr`이므로, 8자리 반올림을 빼면 `mmr ≥ 1/leverage`일 때 늘 그렇다. 기본 mmr 0.004에서는 leverage 250 이상이다. HEAD는 그런 포지션을 연다. 300배 롱(판단 100, 손절 85, 체결 80)은 청산가 80.05333333이 체결가 위에 있는데도 손절 규칙(D4)만으로는 통과하고, mmr 0.99999999999999999인 5배 롱(체결 110)은 진입가보다 높은 청산가 198에서 순이익 586.66666696의 `LIQUIDATION`으로 끝난다. | V22 |

## 2. 확인한 사실

| # | 확인 내용 | 근거(파일·함수) | 결과 |
|---|---|---|---|
| V1 | 청산가 수식과 반올림 | `services/core-lib/core_lib/costs/liquidation.py` `price` | 롱 `entry × (1 − 1/leverage + mmr)`, 숏 `entry × (1 + 1/leverage − mmr)`. Decimal 계산 뒤 `quantize_price`(소수 8자리, `ROUND_HALF_EVEN`). `entry`와 `mmr`이 Decimal이 아니면 `TypeError`, `entry ≤ 0`이나 `mmr`이 `[0, 1)` 밖이면 `ValueError`, `PositionSide.BOTH`면 `ValueError`. 결과는 0 이상이다(1배·mmr 0 롱이면 0). |
| V2 | 유지 증거금률(maintenance margin rate, 아래 mmr)의 값 | `services/backtest-service/backtest_service/adapters/cost_model.py` `_DEFAULTS`, `BacktestCostModel._validate`, `liq_params`; `engine.py` `Engine._maintenance_margin_rate` | 기본 `Decimal("0.004")`, run 설정 `cost_values`로 덮을 수 있다. 비용 모형은 음수만 거부하고, Engine은 `[0, 1)` 밖이면 `ValueError`. 정밀도 제한은 없다(V26). |
| V3 | 진입 체결가가 정해지는 곳 | `services/core-lib/core_lib/execution/matcher.py` `match`, `_execution_price`, `recompute_qty_and_stop`, `_fill`; `services/backtest-service/backtest_service/adapters/broker.py` `BacktestBroker.submit` | 지원되는 백테스트 경로는 다음 봉 시가의 시장가 주문이다. 기준가(`fill.reference_price`)는 다음 봉 시가를 `quantize_price`한 값이다. `match`는 수량 절삭 반복 안에서 체결가를 미리 계산(preview)하고, 최종 체결가는 `quantize_price(기준가 + 부호 있는 슬리피지 / 수량)`이다. 수수료도 이때 계산되고, 로컬 `Order`는 체결 상태로 표시된다. `Fill.__post_init__`가 가격을 다시 8자리로 맞추고 기준가와 체결가가 양수가 아니면 `ValueError`. 체결 시각은 `max(다음 봉 open_time, 판단 봉 close_time + 1ms)`. |
| V4 | 체결이 적용되는 곳과 순서 | `engine.py` `Engine.step_open`(569~625행), `Engine._apply_fill`(1249~1396행); `services/core-lib/core_lib/costs/funding.py` `boundaries_between` | `step_open`: 시가 경계 funding 정산, 보류 주문마다 `configure_execution`과 `submit`, `exit_reason` 교체, 시각 순서 검사, `_apply_fill`, 그다음 `(open_time, close_time]`의 funding 경계(**닫는 시각 경계 포함**), 트리거 검사. reversal이면 청산 다리가 진입 다리보다 먼저 `_apply_fill`된다. `_apply_fill`의 진입 분기: 현금 예상(`projected_entry_cash`, 음수면 `ValueError`), `EXECUTION` 기록, `PositionBook.apply(liquidation_price=청산가)`, 실제 현금이 예상과 같은지 확인(다르면 `RuntimeError`), 현금 갱신, `_ActiveTrade` 생성(R0), `_stop_price`·`_take_profit_price` 설정. |
| V5 | R0와 손절의 값 | `engine.py` `_apply_fill` 1327~1353행 | 손절 `to_decimal(signal.stop_loss, quantizer=quantize_price)`(float를 `str`로 한 번 거쳐 8자리, half-even). R0 `quantize_amount(abs(fill.reference_price − 손절) × fill.quantity)`. R0는 슬리피지 전 기준가를 쓰고 청산가는 슬리피지 뒤 체결가를 쓴다. |
| V6 | 정책의 계획 단계 검사 | `services/trading-plugins/trading_plugins/money_management/turtle.py` `plan_entry`; `signal_exit_atr.py` `plan_entry`; `manual.py` `plan_entry` | Turtle·signal-exit-atr는 판단 봉 참조가로 float 청산가를 구해 `liquidation_price < stop_loss`(롱)·`>`(숏)일 때만 통과시킨다. 같은 값이면 거부한다. 둘 다 leverage를 `ceil(명목 / 가용 현금)`으로 정하므로 손절 거리가 청산 거리보다 훨씬 짧다. manual은 설정의 leverage를 그대로 쓰고 검사 없이 `"liquidation_safe": True`를 적는다. |
| V7 | 트리거 판정의 우선순위와 체결 가격 | `matcher.py` `resolve_triggers`(447~520행), `_protection_reference` | `invalid_stop`은 롱 `stop_price < liquidation_level`, 숏 `stop_price > liquidation_level`(엄격 비교). 같은 봉에서 손절과 청산이 함께 닿고 `invalid_stop`이 참일 때만 `LIQUIDATION`, 아니면 `STOP_LOSS`. **손절가가 청산가와 같으면 손절이 이긴다. 이 규칙은 청산 사유의 이름만 정한다.** 체결 기준가는 따로 정해진다: 청산은 시가가 넘어가도 청산가 수준, 손절은 시가가 넘어가면 그 시가(불리한 쪽)이고, 그 기준가에 `_fill`이 청산 슬리피지와 수수료를 더 얹는다. 그래서 같은 값의 손절도 갭이 난 봉에서는 청산가보다 나쁜 가격에 체결될 수 있다. 진입 봉은 트리거를 건너뛴다(`PositionBook.skip_first_sl_check`, `entry_time` 비교). |
| V8 | matcher가 다시 계산한 손절은 버려진다 | `matcher.py` `recompute_qty_and_stop`(259·261행), `match`(347행) | matcher는 체결가 기준으로 손절을 옮긴 값을 `order.stop_price`에 넣지만 `Fill`에 그 필드가 없고 Engine은 신호의 손절을 쓴다. 수량의 위험 절삭도 계획 거리(`order.price`와 `order.stop_price`의 차)로 한다. |
| V9 | 기존 진입 거부의 선례 | `engine.py` `_handle_signal`(924~970행), `_record_blocked_candidate`(2790~2810행), `_handle_money_management_error`(669~683행), `_complete_trade`(1492~1508행) | 모두 **판단 시점** 거부다. `exposure_limit`·`next_candle_gap`·`end_of_data`는 `DECISION`(`action='skip'`, `skip_reason`)과 같은 `candidate_id`의 `CANDIDATE_EVENT`(`blocked_by`, `realized=0`)를 남긴다. `pyramiding_disabled`와 `money_management_rejected`는 `_record_blocked_candidate`로 새 `candidate_id`를 쓴다. 체결된 후보는 `_complete_trade`가 `passed_filters_json=["exposure_limit"]`, `would_be_qty=entry_fill.quantity`, `realized=1`로 한 행을 쓴다. **체결 시점 거부의 선례는 없다.** |
| V10 | 이슈 예시를 HEAD에서 재현 | `<S>/probe/issue_example.py`, `<S>/probe/prototype.py HEAD ...` (`test_engine_and_harness.py`의 `_config()` 비용: 수수료·슬리피지·funding 0) | 롱: 계획 청산가 80.40000000, 체결 110.00000000, 수량 6.66666667, `POSITION.liquidation_price` 88.44000000, `TRADE` `LIQUIDATION`, `liquidated=1`, 청산 88.44, R0 166.66666675, `r_multiple` −0.8624000000288, 순손익 −143.73333341. 숏(손절 115, 체결 90): 청산가 107.64000000, `LIQUIDATION`, R0 166.66666675, 순손익 −117.60000006. 손절 88.44(청산가와 같음)면 HEAD도 `STOP_LOSS` 88.44로 끝난다. |
| V11 | 기본 시험 층에서 이 상황이 있는가 | `<S>/probe/liqprobe.py`를 pytest plugin으로 걸어 `services/backtest-service`에서 `../../.venv/bin/python -m pytest -q -p liqprobe` | 진입 체결 542건, 모두 선물이며 모두 손절이 있다. 체결가 청산가가 손절에 닿거나 넘는 경우 0건, 같은 값 0건, 계획가 기준으로도 0건. 현물 진입과 목표가만 있는 진입은 0건. 체결가가 청산가에 닿은 진입(D9)도 V28의 실행에서 0건이다. |
| V12 | 첫 시제품의 범위 | `<S>/probe/prototype.py`, `prototype_rev.py`, `prototype_tp.py`, `proto_plugin.py` | `proto_plugin.py`는 Engine의 진입 처리와 sink 모듈의 테이블 목록·DDL만 바꿨고, 스키마 판과 `evidence_schema.BASIC_TABLES`와 감사는 바꾸지 않았다. 그래서 그 plugin의 `2 failed, 277 passed`는 시제품 결과일 뿐 제안한 기록기와 감사를 함께 검증한 것이 아니다. 기본 시험 층에서는 거부가 한 건도 없어 감사가 거부를 만난 적도 없다. 고친 안 A의 실행은 V28이다. |
| V13 | 감사가 실행 없는 판단을 실패로 본다 | `services/backtest-service/backtest_service/adapters/evidence_sink.py` `BacktestEvidenceSink.audit`(399~407행) | `action <> 'skip'`인 `DECISION`에 `EXECUTION`이 하나도 없으면 `missing_executions`에 들어가 `evidence_complete`가 거짓이 된다. 다리별로 보지 않으므로 `reverse`는 청산 다리의 `EXECUTION`만 있어도 걸리지 않는다. |
| V14 | Evidence 스키마의 고정 장치 | `evidence_schema.py`(13행 `EVIDENCE_SCHEMA_VERSION = "1.11.0"`, `BASIC_TABLES` 14개, `ENTITY_SORT_KEYS`, `HASH_EXCLUDED_COLUMNS`), `evidence_sink.py` `record`·`normalized_bytes`; `tests/test_engine_and_harness.py` `test_hashed_evidence_content_is_pinned_to_its_schema_version`, `test_previous_evidence_schema_hashes_remain_pinned`; `tests/test_evidence_schema.py` | 테이블은 STRICT이고 `record`는 선언되지 않은 열을 `ValueError`로 거부한다. `normalized_bytes`는 `HASH_TABLES`마다 한 묶음을 구분자로 이어 붙이므로, **해시되는 테이블을 더하면 비어 있어도 구분자가 하나 늘어 모든 해시가 바뀐다.** 열을 더하면 그 테이블에 행이 있을 때만 바이트가 바뀐다. `BACKTEST_RUN_LOCAL.evidence_schema_version`도 해시되므로 판을 올리는 것만으로도 모든 run 해시가 바뀐다. 고정 해시 표는 판마다 새 항목을 더하는 방식이고, `test_previous_evidence_schema_hashes_remain_pinned`는 지금 `1.6.0`~`1.9.0` 항목만 단언한다. 스키마 시험은 테이블 수(기본 14, 확장 7), 판 문자열(`test_schema_creates_14_basic_and_7_extension_strict_tables`), 테이블마다의 열 순서를 고정한다. |
| V15 | 데이터베이스 층 시험의 "닿지 않는 손절" | `tests/test_integration_postgres_adapters.py` `_FundingExhaustionProbe`, `_RealDataReversalProbe`; `tests/test_acceptance_e2e.py` `_FundingProbe`, `_ReversalProbe` | 롱은 `close × 0.01`, 숏은 `close × 10.0`에 손절을 두고 39배·3배로 진입한다. 판단 종가 기준 청산가 비율은 39배 롱 0.978359, 39배 숏 1.021641, 3배 롱 0.670667, 3배 숏 1.329333이다. **이 비율은 판단 가격의 정적 계산이고, 체결과 가격 경로에 따른 결과는 실행해야 확정된다.** 손절이 청산가에서 이만큼 멀어 안 A에서 다섯 모두 거부될 것으로 본다(10.2). 이 시험들은 `-m integration`·`-m acceptance`로만 돌고 `backtest_db`에 카탈로그 행을 남긴다. 통합 시험은 `_connect_writer`, 인수 시험 fixture는 `backtest_service/runner.py` `run_backtest`로 쓴다. 다섯 모두 손절 말고 목표가도 있다. |
| V16 | 목표가만 있는 진입은 위험 기반 사이징에서 실패한다 | `<S>/probe/prototype_tp.py`, `matcher.py` `recompute_qty_and_stop` | `stop_loss=None`, `take_profit`만 있는 신호를 `risk_based`로 돌리면 matcher가 `ValueError: risk truncation requires an initial stop`으로 run을 멈춘다. `pct` 사이징이면 돌고, 손절이 없으니 청산가 88.44에서 `LIQUIDATION`으로 끝난다. |
| V17 | 현물 포지션의 저장 값 | `engine.py` `_apply_fill` 1305~1314행, `_position_record`(1672행) | 현물은 `liquidation_price=ZERO`로 포지션을 연다. `POSITION.liquidation_price`는 0 이하면 `None`으로 기록된다. 트리거 판정은 V23. |
| V18 | funding이 청산가를 옮긴다 | `services/core-lib/core_lib/execution/position_book.py` `PositionBook.apply_funding`, `liquidation.py` `price_from_margin` | 정산마다 격리 증거금이 줄거나 늘고, 비용이 0이어도 청산가를 `price_from_margin`으로 다시 계산한다. 불리한 정산은 청산가를 진입가 쪽으로 옮긴다. 증거금이 0이 되면 `_settle_at_boundary`가 `exit` 판단과 `LIQUIDATION` 체결을 직접 만든다(트리거 판정을 거치지 않음). |
| V19 | 증가 체결 | `engine.py` `_handle_signal` 926~934행, `_apply_fill` 1359~1365행 | 같은 방향 재진입은 `pyramiding_disabled`로 판단 시점에 막히고 reversal은 청산 다리가 먼저 거래를 닫는다. 그래서 활성 거래가 있는 상태의 진입 체결(`_apply_fill`의 `else` 분기)은 지금 흐름에서 생기지 않는다. `PositionBook.weighted_average`는 청산가를 다시 계산하지 않는다. |
| V20 | 도구 기준선 | `services/backtest-service`에서 `../../.venv/bin/mypy` | `Success: no issues found in 43 source files`. |
| V21 | 백테스트 브로커의 동작 방식 | `broker.py` `BacktestBroker.submit`; `backtest_service/runner.py` `_engine` | 주문 번호는 브로커마다의 순번 `bt-order-NNNNNNNN`이고 `submit`마다 하나 소비된다. 체결 뒤 주문은 열린 목록에서 빠지고, 브로커는 포지션이나 현금 장부를 갖지 않는다. run마다 새 브로커가 만들어진다. HEAD도 같은 `submit`에서 같은 번호를 소비하므로, 거부 뒤의 번호가 HEAD보다 밀리지 않는다. 거부된 주문의 번호는 `EXECUTION.order_id`에 나타나지 않는 빈 번호가 된다(V32의 순서 시험). |
| V22 | 체결가가 이미 청산가에 닿은 진입(P4) | `<S>/probe/scen.py HEAD gapdown-300 gapdown-250 gapdown-249 gapup-300 gapup-250 gapup-249 mmr` | 판단 종가 100, 롱 손절 85, 다음 봉 시가 80(체결 80). 300배: 청산가 80.05333333, 250배: 80.00000000(체결가와 같음), 249배: 79.99871486. HEAD는 셋 모두 진입하고 다음 봉 시가 80에서 `STOP_LOSS`(손절 85가 체결가 위에 있어 시가로 체결), 순손익 0. 숏 거울(손절 115, 시가 120): 300배 119.92000000, 250배 120.00000000, 249배 120.00192771, HEAD는 셋 모두 `STOP_LOSS` 120. mmr 0.99999999999999999, 5배 롱, 손절 85, 체결 110: 청산가 198.00000000, HEAD는 `LIQUIDATION` 198, 순손익 +586.66666696, `r_multiple` 3.52. |
| V23 | 현물의 트리거 판정 | `matcher.py` `resolve_triggers`(455~471행); `<S>/probe/extra.py HEAD` | 저장된 청산가가 0 이하이면 시장 유형을 보지 않고 `liquidation.price(entry, position.leverage, mmr)`로 다시 계산한다. HEAD에서 현물 5배 롱(손절 85, 체결 110.11, 현물 진입 슬리피지 기본값 0.001)은 `POSITION.liquidation_price`가 NULL인데도 88.52844에서 `LIQUIDATION`으로 끝난다. 현물 1배 롱은 청산 수준이 진입가의 0.004배라 이 fixture에서 영향이 없다. 안 A 이전부터 있던 동작이다. |
| V24 | 진입 다리의 후보 번호 | `engine.py` `_handle_signal` 944~1004행, `step_open` 592~597행, 610~625행, `_close_at_data_gap`, `_settle_at_boundary` | 진입·reversal 판단은 진입 보류 주문을 만들기 전에 `_next("candidate")`로 새 번호를 받아 그 보류 주문에 싣는다. 청산 보류 주문은 `candidate_id`가 없지만 `reduce_only`다. 트리거·데이터 갭·funding 청산은 신호 없이 `reduce_only` 체결로 `_apply_fill`을 부른다. 그래서 지금 흐름에서 검사 대상인 진입 체결은 언제나 정수 `candidate_id`와 `decision_id`를 갖는다. reversal의 청산 다리는 앞 거래의 후보를 `_complete_trade`가 완료하고, 진입 다리의 새 번호는 따로다. |
| V25 | sink의 기록 단위와 연결 | `evidence_sink.py` `BacktestEvidenceSink.record`, `bind`; `evidence_schema.py` `initialize_evidence_schema`, `CANDIDATE_EVENT` DDL | `record`는 행마다 `INSERT` 뒤 바로 `commit`한다. `PRAGMA foreign_keys = ON`이라 외래키는 행을 넣는 즉시 검사된다. `CANDIDATE_EVENT`에는 판단 번호 열이 없고, 후보의 `ts`는 `signal.timestamp`, `DECISION.decision_ts`는 판단 봉 `close_time`이라 시각으로 둘을 잇는 것은 믿을 수 없다. 모든 Evidence 파일은 기본·확장 테이블을 모두 만든다. |
| V26 | mmr의 정밀도 | `cost_model.py` `BacktestCostModel._validate`; `engine.py` `_maintenance_margin_rate`; `evidence_schema.py` `_plain_decimal` | `Decimal("0.99999999999999999")`는 비용 모형과 Engine 검증을 통과하고 청산가 계산(198.00000000)도 된다. `float(Decimal("0.99999999999999999"))`는 `1.0`이라, 검토 전 설계의 REAL 열 `CHECK (maintenance_margin_rate < 1.0)`이 그 행을 거부해 run이 멈췄을 것이다. `_plain_decimal`은 정확한 10진 문자열 `"0.99999999999999999"`를 만들고 끝의 0을 지운다(`Decimal("0.0040")`은 `"0.004"`). |
| V27 | 0으로 반올림되는 손절 | `services/core-lib/core_lib/types/signal.py` `TradingSignal.__post_init__`; `services/core-lib/core_lib/execution/normalizer.py` `to_decimal`, `normalize_order`; `<S>/probe/scen.py HEAD stop0` | `TradingSignal`은 양수 float 손절이면 받는다. `to_decimal(0.000000004, quantizer=quantize_price)`는 `0E-8`이다. HEAD에서 5배 롱 손절 `0.000000004`, 체결 110은 `_stop_price`가 0(실제로 닿지 않는 손절)이고 R0가 110인 채 88.44에서 `LIQUIDATION`으로 끝난다. 검토 전 설계의 `CHECK (stop_price > 0)`은 이 거부 행을 거부해 run을 멈췄을 것이다. |
| V28 | 고친 안 A의 기본 시험 층 실행 | `<S>/probe/revA_plugin.py`를 걸어 `services/backtest-service`에서 `../../.venv/bin/python -m pytest -q -p revA_plugin`, `services/web-api`에서 같은 방식 | backtest-service `2 failed, 277 passed, 2 skipped, 33 deselected`, 실패는 `test_hashed_evidence_content_is_pinned_to_its_schema_version`과 `test_schema_creates_14_basic_and_7_extension_strict_tables`뿐이다(10.2에서 고치는 대상). 감사 호출 216번 모두에서 HEAD의 `missing_executions`와 새 쿼리의 결과가 같았고(모두 빈 목록), 거부 행은 0건, 모든 검사 행이 `safe`였다. 하나의 예외는 `test_execution_lag_over_one_timeframe_fails_timestamp_integrity`로, 이 시험이 `EXECUTION.execution_ts`를 2시간 밀어 놓아 `safe` 행의 `checked_at`과 어긋나므로 `entry_check_failures`에 그 행이 올라온다. 이 시험은 `timestamp_order`만 단언하므로 결과는 같다. web-api 전체는 `150 passed, 32 deselected`. 이 plugin도 스키마 판과 `evidence_schema.BASIC_TABLES`는 바꾸지 않았다. |
| V29 | 감사 변조 사례와 파괴 | `<S>/probe/audit_probe.py`(`REVA_MUTATION` 없음, `M7_drop_outcome`, `M7_drop_decision`, `M6_no_exception`, `M11_old_query`) | 10.1 T-A5의 기대값이 이 실행의 출력이다. 검토 전 쿼리(M8)는 `exit` 판단의 거부 행, 청산 다리 없는 `reverse`, 진입 다리와 거부 행이 모두 없는 `reverse`를 통과시켰다. `outcome` 조건을 지운 쿼리는 실행 없는 `enter` 판단의 `safe` 행을 면제했다. |
| V30 | 손절 순서와 1% 위험 상한은 별개다 | `matcher.py` `recompute_qty_and_stop`(271행, `quantize_amount`는 half-even); `engine.py` `_size`, `_apply_fill`의 R0 | matcher는 계획 거리로 수량을 자르고 half-even으로 반올림해 수량이 올라갈 수 있다. V32의 manual 사례는 `100 / 19.58 = 5.1072522983…`가 5.10725230으로 올라 R0 100.00000003이 위험 예산 100을 넘는다. 계획 100, 손절 90, 수량 10, 체결 105면 손절에서 잃는 금액은 150으로 예산 100을 넘는다(산술). 롱은 높은 체결, 숏은 낮은 체결이 불리한 쪽이다. |
| V31 | funding 경계에 닫히는 봉의 거부 | `<S>/probe/extra.py HEAD`, `<S>/probe/extra.py A` | 판단 봉 06:00~07:00, 진입 봉 07:00~08:00(시가 110), 5배 롱 손절 85, `funding_fallback_rate` 0.001. HEAD는 08:00 경계에서 −0.73333333을 정산한 뒤 `LIQUIDATION`. 고친 안 A는 거부하고 `FUNDING_SETTLEMENT` 0행, 현금 10000 유지. |
| V32 | 슬리피지가 있는 manual 정책 진입 | `<S>/probe/scen.py HEAD managed`, `<S>/probe/scen.py A managed`, `REVA_MUTATION=M14_reference_price` | DecisionIntent 전략, manual 정책 leverage 5, 진입 슬리피지 0.0005, ATR(14)이 9.79인 봉. 계획 손절 80.42(`DECISION.stop_price` 80.42000000000002, 8자리로 80.42000000), 판단 가격 100 기준 청산가 80.40이라 엄격한 계획 검사도 통과한다. 체결 기준가 100, 체결가 100.05, 수량 5.10725230, 슬리피지 0.25536262, 체결가 청산가 80.4402. HEAD는 다음 봉 저가 80.43에서 `LIQUIDATION` 80.4402, 순손익 −100.15219616. 고친 안 A는 거부한다. 청산가를 기준가로 계산하는 파괴(M9)는 80.40으로 `safe`를 만들고 HEAD와 같은 거래를 남긴다. 슬리피지 0인 이슈 예시는 같은 파괴에서도 거부되므로 이 파괴를 잡지 못한다. 거부 뒤 유효한 진입이 이어지는 순서 실행(`seq`) 두 번은 같은 Evidence 해시를 냈고, `EXECUTION.order_id`는 `bt-order-00000002`부터다. |
| V33 | 경계와 half-even | `<S>/probe/scen.py A long-88.43999999 short-107.64000001 long-88.439999995 long-88.439999985 short-107.640000005 short-107.640000015` | 한 틱(0.00000001) 너머는 거부, 같은 값은 `safe`. float 손절 88.439999995는 half-even으로 88.44000000이 되어 `safe`, 88.439999985는 88.43999998이 되어 거부, 107.640000005는 107.64000000이 되어 `safe`, 107.640000015는 107.64000002가 되어 거부. 비교하는 값은 반올림한 손절이다. |
| V34 | HEAD가 받아들이는 가격의 범위 | `engine.py` `_apply_fill`의 `EXECUTION` 기록, `_mark_grid`(1546~1567행), `_complete_trade`의 `TRADE.r0`; `normalizer.py` `normalize_order`; `evidence_schema.py` `scale_decimal`, `MAX_SQLITE_INTEGER`; `<S>/probe/scen.py HEAD bigstop biglong bigshortliq`, `<S>/probe/hugeprice.py` | 8자리 스케일 정수의 상한은 92233720368.54775807이다. HEAD는 진입 체결의 기준가·체결가·수량을 `EXECUTION`에, 평가 봉마다 종가를 `POSITION` 표시가에 스케일 정수로 쓰므로 이 값들이 상한을 넘으면 HEAD도 `OverflowError`로 멈춘다(`biglong`, `bigshortliq`). 손절은 그렇지 않다. `TradingSignal.price`는 전략이 정하고 숏 손절은 가격 위에 있으므로, 손절은 `normalize_order`의 반올림이 가능한 1e20 미만(Decimal 정밀도 28)까지 들어오고, 최소 수량 0.00000001에서 `TRADE.r0`가 들어가는 약 9.22e18까지 run이 끝난다. `bigstop`(1배 숏, 가격 100, 손절 1e11, `position_size_pct` 0.001): HEAD는 수량 0.1로 진입해 `END_OF_DATA`, R0 9999999990, 통합 검사 통과. 1차 반영 설계는 거부 행의 `stop_price`를 스케일하다 `OverflowError`. `hugeprice`(전략 가격 2e11, 롱 손절 1.5e11, 5배, 시가 110, `position_size_pct` 0.2): HEAD는 `STOP_LOSS`, R0 1499.9999989, 통합 검사 통과. 1차 반영 설계는 `safe` 경로에서도 `OverflowError`. 청산가는 체결가의 최대 2배라 체결가가 약 4.6e10을 넘으면 상한을 넘을 수 있고, HEAD는 그 값을 첫 `POSITION` 기록에서 쓰지만 진입 봉 닫는 시각의 funding이 그 전에 청산가를 옮기면 쓰지 않을 수 있다. |
| V35 | HEAD 감사가 보는 것 | `evidence_sink.py` 전체 | HEAD 감사는 `CANDIDATE_EVENT`와 `EXECUTION.position_side`를 읽지 않는다. 실현된 후보가 맞는 거래를 가리키는지도 보지 않는다. |
| V36 | 2차 시제품의 기본 시험 층 실행 | `<S>/probe/revA2_plugin.py`, backtest-service와 web-api | backtest-service `2 failed, 277 passed, 2 skipped, 33 deselected`(V28과 같은 두 실패). 감사 216번에서 HEAD와 다르게 표시된 것은 V28과 같은 변조 시험 하나뿐이고, `unchecked_entry_executions`는 모두 빈 목록이었다. web-api `150 passed, 32 deselected`. 목표가만 있는 진입과 현물 진입은 검사 행 0, 세 목록 모두 빈 목록으로 통합 검사를 통과했다. |
| V37 | 2차 감사 변조 사례와 파괴 | `<S>/probe/audit_probe2.py`(`REVA_MUTATION` 없음, `R2_no_side`, `R2_no_count`, `R2_no_candidate_match`, `R2_no_inverse`) | 10.1 T-A5의 기대값이 이 실행의 출력이다(넣는 체결의 시각을 그 판단 시각 + 1ms로 둔 `audit_probe2b.py` 포함). 청산 다리 방향 조건을 지우면 (r1)이, 다리 수 조건을 지우면 (r2)가, 후보 일치 조건을 지우면 (f2)가, 역방향 완성도를 지우면 (a2)가 통과한다. |
| V38 | DDL의 경계 동작 | `<S>/probe/revA2.py` DDL에 직접 넣기 | `'0.004\x00junk'`는 `GLOB` 검사를 통과하지만 `length(CAST(x AS BLOB)) = length(x)` 검사에서 거부된다. 한 후보를 두 거부가 가리키면 `UNIQUE`로 거부된다. 범위를 넘은 값을 NULL로 둔 행: 롱 손절 NULL `safe` 받아들임, 숏 손절 NULL `safe` 거부, 숏 둘 다 NULL `safe` 받아들임, 롱 청산가 NULL `safe` 거부, 숏 청산가 NULL·손절 있음 `safe` 받아들임, 롱 둘 다 NULL `safe` 거부. 손절과 청산가가 모두 0으로 반올림되는 1배 롱(mmr 0, 손절 0.000000004)은 `safe`이고 거래가 HEAD와 같다. |
| V39 | 3차 시제품의 기본 시험 층 실행과 변조 사례 | `<S>/probe/revA3_plugin.py`, `<S>/probe/audit_probe3.py`(`REVA_MUTATION` 없음, `R3_not_equal`, `R3_skip_filter`, `R3_no_null_stop_rule`) | backtest-service `2 failed, 277 passed`(같은 두 실패), web-api `150 passed`. 감사 216번 중 111번에 `skip` 판단이 있었고(모두 18009행), 54번에 판단 없는 `END_OF_DATA` 체결이, 2번에 `reverse`가 있었다. HEAD와 다르게 표시된 것은 V28과 같은 변조 시험 하나뿐이다. 그래서 HEAD는 `skip` 판단에 체결을 붙이지 않는다. 코드도 같다: `_record_skip_decision`과 `_record_hold_decision`을 부른 경로는 보류 주문을 만들지 않고 돌아가고(`engine.py` `_handle_signal`, `step_close`), finalize의 `END_OF_DATA` 청산은 판단 없이 기록된다. T-A5의 (r3), (s1), (s2), (n1) 기대값이 이 실행의 출력이고, 각 파괴는 자기 사례만 통과시킨다. 2차 사례 13건의 결과는 바뀌지 않았다. |
| V40 | NULL 손절 규칙의 경계 | 상한 근처의 double 4001개(상한 리터럴 아래위 2000개씩)에 대해 `to_decimal(x, quantizer=quantize_price) > MAX_SCALED_DECIMAL`(NULL로 기록됨)과 SQLite의 `x < 92233720368.54775807`(감사가 표시함)을 비교 | 둘이 동시에 참인 경우(거짓 양성) 0, 둘 다 거짓인 경우(놓침) 0. SQLite가 읽는 리터럴은 `float(MAX_SCALED_DECIMAL)`과 같은 double이다(간격 1.5e-5). 이 크기의 double은 `str`이 소수 다섯째 자리 안에서 끝나므로 8자리 반올림이 값을 바꾸지 않고, 그래서 "NULL로 기록됨"과 "결정의 손절이 리터럴 이상"이 정확히 같은 조건이다. 1e11과 1.5e11(T-A16, T-A17)은 NULL이고 표시되지 않으며, 50과 85를 NULL로 바꾸면 표시된다. |
| V41 | HEAD 감사가 다른 기록과 맞춰 보는 것 | `evidence_sink.py` `audit`, `_slippage_failures`, `_funding_failures` | HEAD 감사는 덧셈 항등식(현금과 평가액, 거래 비용 합과 체결 비용, 순손익), 체결 행 안의 슬리피지 재계산, funding 정산 합을 본다. 설정 값(mmr, leverage, 수수료율)이나 다른 테이블에 있는 같은 입력(결정의 손절)과 맞춰 보지 않고, 청산가와 R0를 입력에서 다시 계산하지도 않는다. `DECISION`은 연결과 시각 검사에만 쓴다. 예를 들어 `POSITION.liquidation_price`나 `TRADE.r0`를 다른 값으로 고쳐도 HEAD 감사는 통과한다. |

## 3. 결정

| # | 결정 | 이유 | 버린 선택지 |
|---|---|---|---|
| D1 | 검사는 `Engine._apply_fill`의 진입 분기 맨 앞, **들어오는 진입 다리의** 현금 예상·`EXECUTION` 기록·`PositionBook.apply`보다 먼저 한다. `step_open`은 바꾸지 않는다. | 그 시점에 실제 체결(체결가, 반올림, 수량, 수수료)이 정해져 있고, 들어오는 다리의 현금·증거금·포지션·`EXECUTION`은 아직 바뀌지 않았다. 그 앞에서 이미 일어난 일은 그대로다: 브로커 순번 소비, matcher의 체결 계산과 로컬 `Order` 체결 표시, `SIGNAL`·`DECISION` 기록, 시가 경계 funding 정산, reversal이면 청산 다리의 체결과 거래 완료(V3, V4). | `submit` 전에 체결가를 미리 계산하는 검사(matcher의 슬리피지·절삭을 복제하게 되어 이중 계산 위험). |
| D2 | 검사 대상은 **포지션을 새로 여는 선물 체결이면서 신호에 손절이 있는 경우**뿐이다. 감소 체결, 활성 거래가 있는 증가 체결(V19), 현물, 신호 없음, 손절 없음은 검사하지 않고 Evidence 행도 남기지 않는다. 신호가 없는 진입은 기존 코드가 `ValueError("entry fills require their originating signal")`를 그대로 낸다. | 현물 포지션은 청산가 0으로 열리고 증거금이 명목 전액이다. `resolve_triggers`가 현물에도 청산 수준을 다시 계산하는 것은 안 A 이전의 결함이며(V23) 이 변경의 범위 밖이다(N10). 손절이 없으면 견줄 손절이 없고, 청산은 기존 `resolve_triggers`가 처리한다(V16). | 증가 체결에도 검사(지금 도달 불가, 가중평균 청산가가 정의되지 않음). 현물에도 검사(현물 청산 자체가 고칠 대상이라 그것을 기준으로 거부하면 결함을 굳힌다). |
| D3 | 비교 값: 청산가 = `liquidation_price(fill.price, self._leverage(signal), self._maintenance_margin_rate(), side=fill.position_side)`, 손절 = `to_decimal(signal.stop_loss, quantizer=quantize_price)`, 체결가 = `fill.price`. 모두 8자리 Decimal이고 그대로 비교한다. 추가 반올림은 없다. | `PositionBook.apply`에 넘기는 청산가, `_stop_price`에 넣는 손절과 같은 식·같은 인자다(V1, V5). 거래가 실제로 쓸 값을 비교하므로 0으로 반올림된 손절도 0으로 비교한다(D12). 정책의 float 계획값은 쓰지 않는다. 검사 행의 청산가와 `POSITION.liquidation_price`가 같다는 것은 **청산가가 양수이고 첫 포지션 기록 전에 funding 재계산이 없는 경우에만** 성립한다(V4, V17, V18). | 기준가(`reference_price`)로 청산가 계산(포지션에 저장되는 값과 달라지고, 슬리피지만큼 위험을 놓친다, V32). |
| D4 | **손절 규칙**: 롱 `stop_price >= liquidation_price`, 숏 `stop_price <= liquidation_price`면 손절이 청산보다 먼저 이긴다. 같은 값은 이긴다. | `resolve_triggers`의 `invalid_stop`이 정하는 사유 이름과 정확히 같다(V7). 이 규칙은 사유 이름만 정하고 손실 상한을 보장하지 않는다(갭 체결, 슬리피지, 진입 봉 건너뜀, V7, N11). | 정책과 같은 엄격 부등식(V6): 같은 값에서 HEAD가 이미 손절로 끝내는 거래까지 거부하게 된다. |
| D5 | 검사한 모든 진입마다 새 Evidence 엔티티 `ENTRY_LIQUIDATION_CHECK`에 한 행을 남긴다(7절). 보호되면 `outcome='safe'`, 아니면 `'entry_rejected'`. 기본 구성 엔티티(15번째)로 둔다. | 기존 열로는 체결가·청산가·손절의 비교를 기록할 자리가 없다(V14). 안전한 경우도 남기면 검사가 실제로 돌았다는 사실이 Evidence로 남고, 고정 해시 fixture가 이 테이블을 쓴다. 계산 검산(두 번째 판단)을 떠받치는 기록이라 기본 구성이다. | 거부만 기록(검사가 빠져도 Evidence가 같음). 기존 테이블에 열 추가(`DECISION`은 판단값, `EXECUTION`은 거부에서 없음). |
| D6 | `EVIDENCE_SCHEMA_VERSION`을 `"1.12.0"`으로 올리고 고정 해시 표에 새 항목을 더한다. 기존 항목은 고치지 않는다. | 해시되는 테이블 추가와 판 문자열로 모든 해시가 바뀐다(V14). 보호되지 않던 진입이 있던 run은 내용도 바뀌므로 같은 판의 재실행이 결정성 불일치로 보이면 안 된다. | 판 유지. |
| D7 | 현금, 수수료, 증거금, `PositionBook.apply`의 청산가 계산, `step_open`의 순서, 판단 시점 기록(`SIGNAL`, `DECISION`)은 바꾸지 않는다. 거부는 브로커가 만든 **모의 체결**(`Fill`)을 버린다. | 거부는 그것들보다 앞에서 돌아간다. `BacktestBroker`는 포지션·현금 장부가 없고 체결된 주문을 열린 목록에서 이미 뺐으므로, 모의 체결을 버려도 브로커와 Engine의 회계가 어긋나지 않는다(V21). 이 판단은 `BacktestBroker`의 동작 방식에 기대며 라이브 브로커에는 적용되지 않는다(N8). | — |
| D8 | 판단 함수는 `engine.py`의 모듈 함수 `_stop_survives_liquidation(side, liquidation, stop)`과 `_fill_clears_liquidation(side, fill_price, liquidation)`로 둔다. `resolve_triggers`와 `liquidation.is_triggered`는 바꾸지 않는다. | core-lib 리팩터를 섞지 않는다(묶음 하나에 한 관심사). 두 판정이 core-lib 판정과 같다는 것은 시험으로 묶는다(T-S1a, T-S1b). | core-lib에 공용 판정 함수를 두고 `resolve_triggers`가 쓰게 바꾸기. |
| D9 | **체결가 규칙**: 롱 `fill_price > liquidation_price`, 숏 `fill_price < liquidation_price`여야 한다. **같은 값은 거부한다.** 진입은 D4와 D9를 모두 만족할 때만 보호된다(`entry_is_protected`). 결과 값은 하나(`entry_rejected`)이고 `CANDIDATE_EVENT.blocked_by`도 하나(`liquidation_before_stop`)다. 어느 조건이 깨졌는지는 행의 체결가·청산가·손절로 다시 계산된다. | `liquidation.is_triggered`는 롱 `market_price <= liquidation_price`, 숏 `>=`면 청산으로 본다. 체결가가 청산가에 닿았으면 포지션은 연 순간 청산 대상이라 어떤 손절도 먼저 작동할 수 없다(P4, V22). D4만으로는 손절이 체결가 위(롱)에 있는 경우를 `safe`로 표시한다. 두 경우 모두 "손절보다 청산이 먼저"라 같은 이름이 맞다. | 결과 값을 둘로 나누기(행의 수치로 이미 구별되고, DDL과 감사의 분기만 늘어난다). D9를 leverage 상한 검사로 쓰기(반올림 경계에서 저장 값과 어긋날 수 있다). |
| D10 | 거부는 **차단 후보 행과 검사 행을 한 결과로 묶는다.** `ENTRY_LIQUIDATION_CHECK.candidate_id`(외래키 `CANDIDATE_EVENT`, `UNIQUE`)를 두고, `outcome='entry_rejected'`일 때만 채운다(`CHECK`). 기록 순서는 `CANDIDATE_EVENT` 먼저, 검사 행 나중이다. `decision_id`는 `UNIQUE`다. 거부할 진입에 `candidate_id`가 없으면 아무것도 쓰기 전에 `RuntimeError("a refused entry requires the candidate its decision opened")`, 검사 대상 진입에 `decision_id`가 없으면 아무것도 쓰기 전에 `ValueError("an entry liquidation check requires its decision")`를 낸다. 검사 행에 체결 수량 `fill_quantity`를 두고, 감사는 거부의 후보가 그 판단에서 나올 수 있는 값인지 본다: `blocked_by='liquidation_before_stop'`, `realized=0`, `would_be_side`가 검사 행의 방향, `would_be_qty`가 `fill_quantity`, `symbol`과 `trigger_rule`이 그 판단의 `SIGNAL.symbol`·`SIGNAL.reason`, `ts`가 판단 시각 이하(엔진은 판단 봉보다 늦은 신호를 거부한다, `engine.py` `step_close`). | 후보 번호는 판단 시점에 할당되어 진입 보류 주문에 실려 오고(V24), 거부는 그 번호를 재사용한다. 외래키가 즉시 검사되므로(V25) 검사 행은 후보 행 없이 존재할 수 없다. 후보 행만 남고 검사 행이 빠지면(중간 실패) 그 판단은 감사에서 실행 누락으로 잡힌다. 판단마다 진입 다리는 하나라 `UNIQUE(decision_id)`가 중복·모순 행을 스키마에서 막는다. `None`을 건너뛰면 후보 없는 거부가 생기므로 불변식 위반으로 멈춘다. 엔진이 쓰는 다른 후보 행은 모두 `blocked_by`가 다르거나 `realized=1`이고, 다른 거부의 후보는 `UNIQUE`로 묶여 있으므로, 엔진이 쓴 행 사이에서 검사 행을 다른 후보로 옮기면 감사나 스키마가 잡는다. 남는 것은 모든 파생 가능한 열을 맞춘 후보 행을 손으로 만들어 넣는 경우이고, HEAD 감사는 후보를 전혀 보지 않으므로(V35) 그 수준의 위조 방지는 이 변경의 범위 밖이다(N17). | `None`이면 후보 행을 건너뛰기(검토 전 설계, 후보 없는 거부를 감사가 통과시킨다). `CANDIDATE_EVENT`에 판단 번호 열 추가(기존 확장 테이블과 기존 기록기 넷을 바꾼다). 시각으로 잇기(V25). sink에 묶음 commit 추가(core-lib `EvidenceSink` 포트를 바꾼다). |
| D11 | `maintenance_margin_rate` 열은 **TEXT**로, `evidence_schema.canonical_decimal_text(mmr)`(정준 JSON 숫자와 같은 정확한 10진 문자열)를 담는다. `CHECK`는 그 문자열이 `[0, 1)`의 정준 형태(`'0'` 또는 `'0.'` 뒤 숫자만, 끝자리 0 없음)인지 본다. | Engine이 받는 모든 Decimal을 손실 없이 되살린다(V26). 정준 형태라 같은 설정값이 늘 같은 바이트가 되어 해시가 결정적이다. REAL은 정밀도를 잃고 `< 1.0` 검사가 유효한 값을 거부한다. | REAL에서 `< 1.0`만 풀기(되살릴 수 없다). 8자리 스케일 정수(정밀도 제한이 없는 값을 자른다). 열 삭제(행만으로 청산가를 다시 계산할 수 없다). |
| D12 | 스키마 `CHECK`는 **검사가 실제로 비교한 값**을 받아야 한다. `stop_price`는 `>= 0`(0으로 반올림된 손절 허용)이거나 NULL(D14), `liquidation_price`는 `>= 0`이거나 NULL(D14), `reference_price`·`fill_price`는 `> 0`, `leverage`는 `>= 1`이다. 이 값들은 각각 상위에서 이미 보장되거나(7.6) 검사의 비교 결과와 일관된다. | 거부 행이 `CHECK`로 실패하면 거부가 run 실패로 바뀐다(V27). 0 손절 롱은 양수 청산가보다 늘 아래라 거부되고, 청산가도 0(1배·mmr 0)이면 같은 값이라 손절 규칙은 통과하고 체결가 규칙으로 판정된다. | 0으로 반올림된 손절을 "손절 없음"으로 보고 검사를 건너뛰기(HEAD의 거래가 쓰는 값과 달라진다, V27). 그 신호를 `ValueError`로 멈추기(HEAD가 받는 입력에서 새 실패를 만든다). |
| D13 | 감사는 **다리별로, 정확히 하나씩, 방향까지** 본다. `exit`은 `reduce_only` 체결이 정확히 하나이고 그 방향이 `DECISION.intended_side`이며 사유가 `REVERSAL`이 아니어야 한다. `reverse`는 `reduce_only` 체결이 정확히 하나이고 사유가 `REVERSAL`, 방향이 `intended_side`의 정확한 반대(`LONG`이면 `SHORT`, `SHORT`이면 `LONG`, 닫히는 옛 포지션)여야 한다. 같음으로 비교하므로 `BOTH`는 어느 다리에서도 받지 않는다. `enter`와 `reverse`의 진입 다리는 `reduce_only`가 아닌 체결과 그 판단의 `entry_rejected` 검사 행을 합쳐 정확히 하나이고, 진입 체결의 방향은 `intended_side`다. `exit`에는 진입 다리가 없어야 한다. **`skip` 판단에는 어느 다리도 없어야 한다**(체결도, 거부 행도 없다). 쿼리는 `skip`을 미리 빼지 않고 같은 수 조건(기대 0)으로 본다. 검사 행마다 판단 행동(`enter`·`reverse`), 방향, 결과와 진입 체결(시각, 기준가, 체결가, 수량)의 일치, 거부면 연결된 후보의 상태(D10)를 본다. 검사 행의 `checked_at`은 판단 시각보다 뒤이고 지연이 한 주기 안이어야 한다(`timestamp_order`). 상세 키 `missing_executions`는 다리가 빠졌거나, 겹쳤거나, 방향이 틀렸거나, 있으면 안 되는 다리가 붙은 판단(`skip` 포함)을 담는다. | 판단의 존재는 외래키가 보장하지만 검토 전 쿼리는 `exit` 판단의 거부 행, 청산 다리 없는 `reverse`, 진입 다리 기록이 모두 없는 `reverse`를 통과시켰다(V29). 1차 반영 쿼리는 청산 다리의 방향과 수를 보지 않아, 옛 롱을 닫는 `REVERSAL` 체결의 방향을 `SHORT`로 바꾸거나 같은 다리를 하나 더 넣어도 통과했다(V37). 2차 반영 쿼리는 `reverse`의 청산 다리를 `<>`로 견주어 `BOTH`를 받았고, `skip`을 미리 빼서 `skip`에 붙인 체결을 보지 않았다(V39). HEAD는 `skip`에 체결을 붙이지 않고 `BOTH` 방향의 체결을 만들지 않는다(V39). 엔진의 모든 판단은 다리마다 체결을 많아야 하나 만들고(`_handle_signal`, `step_open`의 트리거, `_close_at_data_gap`, `_settle_at_boundary`), 청산 다리의 방향은 닫는 포지션의 방향이다(`_exit_request`, `_synthetic_exit_order`). HEAD가 만드는 모든 판단은 이 규칙을 이미 만족한다(V28, V36). 이 감사는 기록의 일관성 검사이고 위조 방지가 아니다(N18). | 실행 없는 판단 중 거부 행이 있는 것만 면제(검토 전 설계). 다리의 존재만 보기(1차 반영). |
| D14 | `stop_price`와 `liquidation_price`는 8자리 스케일 정수의 상한(`evidence_schema.MAX_SCALED_DECIMAL`, 92233720368.54775807)을 넘으면 **NULL로 기록한다.** NULL은 "그 값이 상한보다 크다"를 뜻한다. 판단은 엔진이 Decimal로 정확히 하고(D3), 기록된 결과는 7.2의 `CHECK`가 NULL의 뜻대로 검산한다. 숏에서 둘 다 NULL이면 SQL로 비교할 수 없어 어느 결과든 받는다. 정확한 값은 다른 기록에서 다시 계산된다: 손절은 `DECISION.stop_price`(신호의 float 그대로)에 D3의 반올림을, 청산가는 `fill_price`·`leverage`·`maintenance_margin_rate`에 `liquidation.price`를 적용한다. `reference_price`, `fill_price`, `fill_quantity`는 NULL이 되지 않는다. 감사는 NULL 손절이 그 판단의 `DECISION.stop_price`가 상한 리터럴 이상일 때만 나오는지 본다(`ENTRY_CHECK_FAILURES_SQL`의 한 줄, 경계에서 거짓 양성이 없음을 V40에서 확인). NULL 청산가와 그 밖의 행 값(mmr, leverage, NULL 아닌 손절의 값)을 다른 기록과 맞춰 보는 것은 하지 않는다(N19). | HEAD는 상한을 넘는 손절로도 run을 끝내므로(V34의 `bigstop`, `hugeprice`), 손절을 스케일 정수로만 담으면 HEAD가 받는 입력에서 거부(또는 `safe` 기록)가 run 실패로 바뀐다. 체결 값은 HEAD가 `EXECUTION`에 같은 스케일로 쓰므로 HEAD의 범위 안에서는 늘 들어간다. 청산가는 체결가의 최대 2배라 드물게 넘을 수 있다(V34). | 모든 가격을 TEXT로 저장(Evidence의 스케일 정수 저장 규약과 다르고 SQL 비교가 깨진다). 상한으로 잘라 저장(거짓 값). REAL 저장(정확하지 않다). 정확한 문자열 열을 따로 두기(이미 다른 기록에서 다시 계산된다). |
| D15 | **역방향 완성도**: 거래의 진입 체결이면서(`TRADE.entry_execution_id`), 선물 거래이고(`TRADE.market_type='FUTURES'`), 그 판단에 손절이 있는(`DECISION.stop_price IS NOT NULL`) `reduce_only`가 아닌 체결은 그 판단의 검사 행이 있어야 한다. 없으면 새 상세 키 `unchecked_entry_executions`에 체결 번호를 담고 `evidence_complete`가 거짓이다. 검사 행이 `safe`이고 그 체결과 맞는지는 D13의 검사 행 일관성이 본다. | 검사 행에서 시작하는 쿼리만으로는 `safe` 행을 지운 기록이 통과한다. 이 조건은 엔진의 검사 대상 조건(D2)을 기록으로 옮긴 것이다: 여는 체결은 거래의 진입 체결이고(증가 체결은 V19로 생기지 않으며, 생겨도 거래의 진입 체결이 아니라 제외된다), 현물과 손절 없는 진입은 제외된다. 판단 종류별 거짓 양성 검토: `skip`은 체결이 없다. `exit`(신호, 트리거, 데이터 갭, funding 청산)과 `reverse`의 청산 다리는 `reduce_only`이고, `exit` 판단에는 `stop_price`도 없다. 판단 없는 `END_OF_DATA` 체결은 `reduce_only`이고 판단과 이어지지 않는다. 거부된 진입은 체결이 없다. 남는 `enter`·`reverse`의 진입 체결은 엔진이 언제나 `safe` 행을 쓴다. 기본 시험 층 216번의 감사, 목표가만 있는 진입, 현물 진입에서 거짓 양성이 없었다(V36). | 검사 행이 없는 체결을 `missing_executions`에 섞기(체결 번호와 판단 번호가 섞인다). |

## 4. 두 처리 안과 비교(선택 전의 비교 기록)

### 4.1 정의

| 안 | 진입이 보호되지 않을 때 | 한 줄 요약 |
|---|---|---|
| A. 진입 거부(선택) | 체결을 적용하지 않는다. `EXECUTION`, 포지션, 현금, 수수료, 거래가 생기지 않고, 그 후보는 `CANDIDATE_EVENT.blocked_by='liquidation_before_stop'`로 남고 검사 행이 그 후보를 가리킨다. 감사는 이 거부로 진입 다리의 체결이 없는 판단을 실패로 보지 않는다. | 체결 시점의 사전 가드. 브로커가 만든 모의 체결은 버려진다. |
| B. 손절을 청산가로 당김(비교만) | 체결은 그대로 적용하고, 손절을 체결가 기준 청산가와 **같은 값**으로 바꾼다. R0는 바뀐 손절로 계산한다. 청산가가 진입 쪽 손실 방향에 있지 않으면(손절을 둘 자리가 없으면) `ValueError`로 run을 멈춘다. | 같은 값이면 `resolve_triggers`가 손절을 고르므로(D4) 여유 폭은 0이다. 부록 B. |

### 4.2 이슈 예시와 경계에서의 결과

비용은 `_config()`(수수료·슬리피지·funding 0), 5배, mmr 0.004. 판단 봉 종가 100, 다음 봉 시가 110(롱)·90(숏), 그다음 봉이 청산가에 닿는다. 안 A 열은 고친 시제품(`<S>/probe/scen.py A`)의 출력이다. 안 B 열은 검토 전 시제품의 출력이고 다시 확인하지 않았다.

| 경우 | 청산가 | HEAD | 안 A | 안 B |
|---|---|---|---|---|
| 롱, 손절 85 | 88.44 | `LIQUIDATION` 88.44, R0 166.66666675, 순손익 −143.73333341 | 거래 없음, 현금 10000 유지, 후보 `blocked_by='liquidation_before_stop'`, `would_be_qty` 6.66666667 | `STOP_LOSS` 88.44, `liquidated=0`, R0 143.73333341, `r_multiple` −1.0, 순손익 −143.73333341 |
| 숏, 손절 115 | 107.64 | `LIQUIDATION` 107.64, R0 166.66666675, 순손익 −117.60000006 | 거래 없음, `would_be_qty` 6.66666667 | `STOP_LOSS` 107.64, R0 117.60000006, 순손익 −117.60000006 |
| 롱, 손절 88.44(같음) | 88.44 | `STOP_LOSS` 88.44 | `safe`, HEAD와 같음 | `safe`, HEAD와 같음 |
| 롱, 손절 88.43 | 88.44 | `LIQUIDATION` | 거부, `would_be_qty` 8.64304235 | `STOP_LOSS` 88.44, R0 186.34399307 |
| 숏, 손절 107.64(같음) | 107.64 | `STOP_LOSS` 107.64 | `safe`, HEAD와 같음 | `safe`, HEAD와 같음 |
| 숏, 손절 107.65 | 107.64 | `LIQUIDATION` | 거부, `would_be_qty` 13.07189542 | `STOP_LOSS` 107.64, R0 230.58823521 |
| reversal(롱 1배 보유 뒤 숏 5배 손절 115, 시가 90) | 107.64 | 청산 다리 `REVERSAL`, 숏 진입 | 청산 다리 `REVERSAL`만, 숏 거부, 이후 무포지션 | 청산 다리 `REVERSAL`, 숏 손절 107.64 |
| 롱 300배, 손절 85, 시가 110 | 110.07333333(진입가 위) | 다음 봉에 진입가보다 높은 110.07333333에서 `LIQUIDATION`, 순손익 +0.48888887 | 거부(D4와 D9 모두 깨짐) | `ValueError`, run 실패 |
| 롱 300배, 손절 85, 시가 80(갭 하락) | 80.05333333(체결가 위) | 다음 봉 시가 80에서 `STOP_LOSS`, 순손익 0 | 거부(D9, V22) | 확인하지 않음 |
| 롱 250배, 손절 85, 시가 80 | 80.00000000(체결가와 같음) | 같음 | 거부(D9의 같은 값) | 확인하지 않음 |

### 4.3 비교

| 항목 | 안 A | 안 B |
|---|---|---|
| 거래 | 해당 진입이 없어진다. 거래 수가 줄고 그 후보의 위험 예산은 쓰이지 않는다. | 거래 수는 같다. 청산가에서 끝나는 거래가 `LIQUIDATION`에서 `STOP_LOSS`로 바뀌고 `liquidated`가 1에서 0이 된다. 갭이 없으면 청산 가격과 순손익은 HEAD와 같다. |
| 거래당 위험 상한(1%) | **이 검사는 손절 순서만 본다.** 위험 상한은 별개의 성질이다(V30): matcher의 half-even 수량 반올림이 수량을 올릴 수 있고, 불리한 체결 갭(롱은 높은 체결, 숏은 낮은 체결)은 실제 손실을 예산 위로 밀 수 있다. 보호되는 진입에서도 그대로다(N3). | 당긴 손절로도 넘을 수 있다. 예시의 R0 143.73은 위험 예산 100을 넘는다. |
| R 배수와 파생값 | 해당 없음. | R0가 작아져 `r_multiple`, `TRADE_FEATURE_SNAPSHOT.excursion_r`, `OUTCOME_BUCKET`, 요약의 `expectancy_r` 등이 바뀐다. |
| funding | 거부된 진입에는 포지션이 없어 정산도 없다(V31). | 첫 불리한 정산이 청산가를 손절 안쪽으로 옮기면(V18) `resolve_triggers`가 다시 `LIQUIDATION`을 고른다. 당긴 손절은 그때까지만 지켜진다. |
| 갭 | 해당 없음. | 청산가를 넘는 시가 갭에서 손절 체결은 그 시가(V7)라 격리 증거금보다 큰 손실이 기록된다. HEAD의 `LIQUIDATION`은 청산가 수준이다. |
| 손절 자리가 없거나 체결가가 이미 청산가에 닿음 | 거부한다(D9). 검토 전 설계는 D4만 있어 체결가가 청산가를 넘고 손절이 체결가 위에 있는 경우를 `safe`로 표시했다(V22). | `ValueError`로 run이 멈춘다(정책 없는 신호의 큰 leverage나 큰 mmr). |
| Evidence | `CANDIDATE_EVENT`(blocked)와 그 후보를 가리키는 `ENTRY_LIQUIDATION_CHECK`(`entry_rejected`) 한 행씩. 판단 시점의 `DECISION`(`enter`·`reverse`)은 진입 다리의 실행 없이 남는다. 거부된 `submit`이 소비한 주문 번호는 `EXECUTION.order_id`에 나타나지 않는 빈 번호다. HEAD도 같은 번호를 소비하므로 뒤의 번호는 HEAD보다 밀리지 않는다(V21). | `ENTRY_LIQUIDATION_CHECK`(`stop_pulled`, 원래 손절과 조정 손절). 나머지 행의 모양은 그대로이고 값(`TRADE` 사유, R0)만 바뀐다. |
| 감사 | `evidence_sink.py` `audit`의 `missing_executions`를 다리별·방향별로 바꾸고, 검사 행 일관성(`entry_check_failures`), 검사 행 시각, 역방향 완성도(`unchecked_entry_executions`)를 더한다(D13, D15). | 변경 없음. |
| 기본 시험 층 | 공통 변경만(10.2). 기존 시험 결과는 바뀌지 않는다(V11, V28). | 같음(검토 전 시제품 기준). |
| 데이터베이스 층 시험 5건(V15) | 진입이 거부되어 다섯 모두 실패할 것으로 본다. 탐침 전략 넷과 설정 다섯을 바꾼다(8절). 실행은 사용자가 승인했다(선택 기록). | 통과한다고 볼 근거가 없다. 39배 롱은 당긴 손절에서 405번째 정산 전에 끝날 수 있고, 그 시험은 405번 정산을 단언한다. |
| look-ahead | 없다. 거부는 체결 시각의 체결가로 정하고 `checked_at`은 체결 시각이다. 판단 시점 기록은 바뀌지 않는다. | 없다. 조정 손절은 체결 시각에 정해지고 다음 봉부터 쓰인다. |
| 이중 계산 | 없다. 들어오는 다리의 현금·수수료·증거금·`EXECUTION`이 쓰이기 전에 돌아간다. 브로커 주문 번호 하나와 matcher의 체결 계산은 이미 소비되었고, 모의 체결은 버려진다(D1, D7). | 없다. 현금·수수료·증거금 계산은 그대로이고 R0를 한 번 계산한다. |
| 규범과의 정합 | `docs/strategy-authoring-contract.md` 5.1.4 "값을 짜맞추지 않고 거부한다", `docs/fullspec/backtest_v2_detailed_design.md`의 "손절가가 청산가 바깥인 설정 오류"와 라이브의 "진입 전 가드레일"과 같은 방향이다. | 같은 문서 5.1.3 "실행 계층이 … 청산 안전성을 적용한 뒤의 최종값은 따로 기록된다"를 최종값 조정 허용으로 읽을 수 있다. |
| manual·정책 없는 신호 | 높은 leverage에서 손절이 청산가 너머이거나 체결가가 청산가에 닿은 진입은 거부된다. | 손절이 청산가로 당겨진다. |

### 4.4 제안과 선택

**안 A를 제안했고, 사람이 안 A를 골랐다(선택 기록).** 이유: 손절을 지킬 수 없는 진입에서 거래를 남기지 않는 쪽은 A뿐이다. B의 손절은 첫 불리한 funding 정산까지만 지켜지고, 청산가 너머 갭에서 격리 증거금보다 큰 손실을 기록하며, 청산을 손절로 이름만 바꿔 계획이 실패했다는 사실을 거래 통계에서 지운다. 규범 문서도 계획할 수 없으면 값을 맞추지 말고 거부하라고 적는다. A의 대가는 감사의 다리별 규칙과 데이터베이스 층 탐침 fixture 다섯 건의 재설계이며, 후자의 실행은 승인되었다.

## 5. 다이어그램

범례: 클래스 다이어그램은 `<<existing>>`·`<<changed>>`·`<<new>>` stereotype과 멤버 뒤의 `new`·`changed` 표시를 쓴다. 표시가 없는 멤버는 existing이다. 매개변수 목록의 `*`는 Python처럼 그 뒤가 키워드 전용임을 뜻한다. sequence diagram과 순서도는 참여자·노드 이름 끝에 같은 표시를 괄호로 붙인다. 분기 이름(K, R, E1~E4, A1~A4)은 10.1의 시험 표가 가리킨다.

### 5.1 클래스 다이어그램

```mermaid
classDiagram
    direction LR
    class Engine {
        <<changed>>
        -_sequence: dict[str, int]  changed, adds entry_check
        -_active_trade: _ActiveTrade | None
        -_stop_price: Decimal | None
        -_cash: Decimal
        +step_open(candle: Candle) None
        +finalize() RunResult
        -_apply_fill(fill: Fill, *, decision_id: int | None, signal: TradingSignal | None = None, candidate_id: int | None = None) None  changed
        -_entry_liquidation_check(fill: Fill, signal: TradingSignal | None) _EntryLiquidationCheck | None  new
        -_record_entry_liquidation_check(check: _EntryLiquidationCheck, *, decision_id: int, checked_at: datetime, candidate_id: int | None) None  new
        -_record_refused_candidate(fill: Fill, signal: TradingSignal, candidate_id: int) None  new
        -_leverage(signal: TradingSignal | None) int  staticmethod
        -_maintenance_margin_rate() Decimal
        -_market_type() MarketType
    }
    class _EntryLiquidationCheck {
        <<new frozen dataclass>>
        +side: PositionSide
        +leverage: int
        +maintenance_margin_rate: Decimal
        +reference_price: Decimal
        +fill_price: Decimal
        +fill_quantity: Decimal  new in round 2
        +liquidation_price: Decimal
        +stop_price: Decimal
        +stop_is_kept: bool  property
        +fill_clears_liquidation: bool  property
        +entry_is_protected: bool  property
        +outcome: str  property
    }
    class engine_module_functions {
        <<new>>
        +_stop_survives_liquidation(side: PositionSide, liquidation: Decimal, stop: Decimal) bool
        +_fill_clears_liquidation(side: PositionSide, fill_price: Decimal, liquidation: Decimal) bool
        +_within_evidence_range(value: Decimal) Decimal | None
    }
    class _PendingOrder {
        <<existing>>
        +request: OrderRequest
        +decision_id: int
        +decision_candle: Candle
        +exit_reason: ExitReason | None
        +signal: TradingSignal | None
        +candidate_id: int | None
    }
    class Fill {
        <<existing core_lib.types.fill>>
        +order_id: str
        +reference_price: Decimal
        +price: Decimal
        +quantity: Decimal
        +fee: Decimal
        +slippage: Decimal
        +timestamp: datetime
        +position_side: PositionSide
        +reduce_only: bool
    }
    class TradingSignal {
        <<existing core_lib.types.signal>>
        +symbol: str
        +timestamp: datetime
        +price: float
        +stop_loss: float | None
        +take_profit: float | None
        +leverage: int | None
        +reason: str
    }
    class liquidation {
        <<existing core_lib.costs.liquidation>>
        +price(entry: Decimal, leverage: int, mmr: Decimal, *, side: PositionSide) Decimal
        +is_triggered(position: Position, market_price: Decimal) bool
    }
    class matcher {
        <<existing core_lib.execution.matcher>>
        +match(order: Order, candle: Candle, history: list, cost_model: CostModel, fill_timing: str = next_bar, *, risk_budget: Decimal | None = None, available_margin: Decimal | None = None, leverage: int = 1) Fill
        +resolve_triggers(position: Position, candles: list, cost_model: CostModel, *, stop_price: Decimal | None = None, take_profit_price: Decimal | None = None, entry_time: datetime | None = None) Fill | None
    }
    class BacktestBroker {
        <<existing>>
        -_next_order_sequence: int
        +submit(request: OrderRequest) Fill
    }
    class PositionBook {
        <<existing>>
        +apply(fill: Fill, *, leverage: int | None = None, margin_type: MarginType | None = None, market_type: MarketType = FUTURES, liquidation_price: Decimal = ZERO) None
        +apply_funding(position: Position, theoretical_cost: Decimal, *, maintenance_margin_rate: Decimal) FundingMarginResult
    }
    class BacktestEvidenceSink {
        <<changed>>
        +record(entity: object) None
        +audit(*, require_eval_decision: bool = False) dict[str, bool]  changed
        +finalize(run_id: str) str
    }
    class evidence_schema {
        <<changed>>
        +EVIDENCE_SCHEMA_VERSION = 1.12.0  changed
        +BASIC_TABLES: 15 names  changed
        +SCHEMA_DDL  changed
        +ENTITY_SORT_KEYS  changed
        +TIMESTAMP_ORDER_AUDIT_SQL  changed
        +MAX_SCALED_DECIMAL: Decimal  new
        +MAX_SQLITE_INTEGER: int
        +DECIMAL_SCALE: Decimal
        +canonical_decimal_text(value: Decimal) str  new
        -_plain_decimal(value: Decimal) str
    }
    class ENTRY_LIQUIDATION_CHECK {
        <<new Evidence table>>
        +entry_check_id: INTEGER PK
        +run_id: TEXT FK
        +decision_id: INTEGER FK UNIQUE
        +candidate_id: INTEGER FK UNIQUE NULL
        +checked_at: INTEGER
        +position_side: TEXT
        +leverage: INTEGER
        +maintenance_margin_rate: TEXT
        +reference_price: INTEGER
        +fill_price: INTEGER
        +fill_quantity: INTEGER  new in round 2
        +liquidation_price: INTEGER NULL above range
        +stop_price: INTEGER NULL above range
        +outcome: TEXT
    }
    class DECISION {
        <<existing Evidence table>>
        +decision_id: INTEGER PK
        +signal_id: INTEGER FK
        +decision_ts: INTEGER
        +action: TEXT
        +intended_side: TEXT
        +stop_price: REAL
    }
    class SIGNAL {
        <<existing Evidence table>>
        +signal_id: INTEGER PK
        +symbol: TEXT
        +reason: TEXT
    }
    class EXECUTION {
        <<existing Evidence table>>
        +execution_id: INTEGER PK
        +decision_id: INTEGER FK
        +execution_ts: INTEGER
        +position_side: TEXT
        +quantity: INTEGER
        +reduce_only: INTEGER
        +exit_reason: TEXT
    }
    class TRADE {
        <<existing Evidence table>>
        +trade_id: INTEGER PK
        +entry_execution_id: INTEGER FK
        +market_type: TEXT
    }
    class CANDIDATE_EVENT {
        <<existing Evidence table>>
        +candidate_id: INTEGER PK
        +ts: INTEGER
        +symbol: TEXT
        +trigger_rule: TEXT
        +blocked_by: TEXT
        +would_be_side: TEXT
        +would_be_qty: INTEGER
        +realized: INTEGER
    }
    Engine "1" o-- "0..*" _PendingOrder : pending
    Engine ..> _EntryLiquidationCheck : builds
    Engine ..> engine_module_functions : calls
    Engine ..> liquidation : price
    Engine ..> BacktestBroker : submit
    Engine ..> PositionBook : apply
    Engine ..> BacktestEvidenceSink : record
    Engine ..> evidence_schema : canonical_decimal_text
    BacktestBroker ..> matcher : match
    matcher ..> Fill : creates
    _EntryLiquidationCheck ..> engine_module_functions : properties
    ENTRY_LIQUIDATION_CHECK --> DECISION : decision_id
    ENTRY_LIQUIDATION_CHECK --> CANDIDATE_EVENT : candidate_id, entry_rejected only
    EXECUTION --> DECISION : decision_id
    DECISION --> SIGNAL : signal_id
    TRADE --> EXECUTION : entry_execution_id
    BacktestEvidenceSink ..> ENTRY_LIQUIDATION_CHECK : audit reads
    BacktestEvidenceSink ..> EXECUTION : audit reads
    BacktestEvidenceSink ..> TRADE : audit reads, inverse completeness
    BacktestEvidenceSink ..> SIGNAL : audit reads, candidate consistency
```

### 5.2 sequence diagram

**S1. 진입 체결 공통 흐름(보호되는 진입, 검사 대상이 아닌 진입).**

```mermaid
sequenceDiagram
    participant SO as Engine.step_open (existing)
    participant BR as BacktestBroker.submit (existing)
    participant M as matcher.match (existing)
    participant AF as Engine._apply_fill (changed)
    participant CK as Engine._entry_liquidation_check (new)
    participant LQ as costs.liquidation.price (existing)
    participant RC as Engine._record_entry_liquidation_check (new)
    participant EV as BacktestEvidenceSink.record (existing)
    participant PB as PositionBook.apply (existing)

    SO->>SO: _settle_at_boundary at candle open
    SO->>BR: configure_execution then submit entry request
    BR->>BR: consume order number bt-order-NNNNNNNN, normalize_order
    BR->>M: match order against next bar
    M->>M: preview price inside quantity truncation loop
    M->>M: price is reference plus signed slippage over quantity, fee, order marked filled
    M-->>BR: Fill
    BR-->>SO: Fill, order removed from open list
    SO->>SO: feature_ts not after decision_ts, decision_ts before execution_ts, else ValueError
    Note over SO: already done before the guard - SIGNAL and DECISION rows, open boundary funding, a reversal exit leg
    SO->>AF: _apply_fill with decision_id, signal, candidate_id
    AF->>CK: fill, signal
    alt active trade, spot, signal None or stop_loss None (N2 to N5)
        CK-->>AF: None
    else opening futures fill with a stop
        CK->>LQ: fill.price, leverage, mmr, side
        LQ-->>CK: liquidation price quantized to 8 places
        CK-->>AF: check with stop from to_decimal and quantize_price
        AF->>AF: decision_id present, else ValueError before any write (E3)
        AF->>AF: entry_is_protected - fill rule and stop rule both hold (K)
        AF->>RC: check, decision_id, checked_at fill.timestamp, candidate_id None
        RC->>EV: ENTRY_LIQUIDATION_CHECK row outcome safe, stop or liquidation above the integer range as NULL (D14)
    end
    AF->>AF: projected_entry_cash, ValueError if negative
    AF->>EV: EXECUTION row
    AF->>PB: apply with liquidation_price from fill.price
    AF->>AF: actual cash equals projection or RuntimeError, then cash update
    AF->>AF: _ActiveTrade with r0 from reference_price and stop, set _stop_price
    AF-->>SO: None
    SO->>SO: funding boundaries in open to close including close, trigger walk skips the fill bar
```

**S2. 보호되지 않는 진입을 거부한다.**

```mermaid
sequenceDiagram
    participant SO as Engine.step_open (existing)
    participant AF as Engine._apply_fill (changed)
    participant CK as Engine._entry_liquidation_check (new)
    participant RF as Engine._record_refused_candidate (new)
    participant RC as Engine._record_entry_liquidation_check (new)
    participant EV as BacktestEvidenceSink.record (existing)

    SO->>AF: _apply_fill with opening futures fill
    AF->>CK: fill, signal
    CK-->>AF: check, fill rule or stop rule broken (U)
    AF->>AF: decision_id present, else ValueError before any write (E3)
    alt candidate_id None (E4)
        AF-->>SO: RuntimeError a refused entry requires the candidate its decision opened, nothing written
    else candidate_id present (R)
        AF->>RF: fill, signal, candidate_id
        RF->>EV: CANDIDATE_EVENT blocked_by liquidation_before_stop, realized 0, would_be_qty fill.quantity
        AF->>RC: check, decision_id, checked_at fill.timestamp, candidate_id
        RC->>EV: ENTRY_LIQUIDATION_CHECK row outcome entry_rejected, foreign key to that candidate, fill_quantity, NULL above the integer range (D14)
        AF-->>SO: return before cash projection, EXECUTION, PositionBook and _ActiveTrade
        SO->>SO: no position, so no funding charge and no trigger walk
        Note over SO: simulated fill discarded, its order number stays consumed as under HEAD
    end
```

**S3. reversal의 진입 다리가 거부된다.**

```mermaid
sequenceDiagram
    participant SO as Engine.step_open (existing)
    participant AF as Engine._apply_fill (changed)
    participant CT as Engine._complete_trade (existing)
    participant EV as BacktestEvidenceSink.record (existing)

    Note over SO: pending holds exit REVERSAL then entry, both with the reverse decision_id
    SO->>AF: reduce_only exit fill, exit_reason REVERSAL
    AF->>EV: EXECUTION exit_reason REVERSAL with the close fee and slippage
    AF->>CT: position closed
    CT->>EV: TRADE, POSITION, FUNDING_SETTLEMENT, CANDIDATE_EVENT realized for the first trade
    SO->>AF: opening entry fill of the opposite side with the new candidate_id
    AF->>EV: CANDIDATE_EVENT blocked, then ENTRY_LIQUIDATION_CHECK entry_rejected
    AF-->>SO: return, run continues flat
    Note over EV: the reverse decision has its REVERSAL exit leg and its refused entry leg, so the audit passes
```

**S4. finalize의 감사.**

```mermaid
sequenceDiagram
    participant FN as Engine.finalize (existing)
    participant FS as BacktestEvidenceSink.finalize (existing)
    participant AU as BacktestEvidenceSink.audit (changed)
    participant DB as Evidence SQLite (existing)

    FN->>AU: audit for the preliminary integrity
    FN->>FS: finalize with run_id
    FS->>AU: audit with require_eval_decision True
    AU->>DB: TIMESTAMP_ORDER_AUDIT_SQL including the check row union (changed)
    AU->>DB: execution lag query, then entry check lag query (new)
    AU->>DB: missing_executions query over every decision including skip, one leg each with its exact side (changed)
    AU->>DB: entry_check_failures query, joins SIGNAL and CANDIDATE_EVENT (new)
    AU->>DB: unchecked_entry_executions query, joins TRADE (new)
    alt every leg accounted for, every check row consistent, every checked entry has its row (A1, A3)
        AU-->>FS: evidence_complete true
    else a leg missing, doubled or on the wrong side (A2), a check row inconsistent (A4), or a checked entry without its row (A6)
        AU-->>FS: evidence_complete false, ids in missing_executions, entry_check_failures or unchecked_entry_executions
    end
    opt a check row at or before its decision, or later than one timeframe (A5)
        AU-->>FS: timestamp_order false with entry_liquidation_check or entry_check_lag failures
    end
```

### 5.3 순서도

**F1. 진입 검사와 처리.**

```mermaid
flowchart TD
    S(["Engine._apply_fill(fill, *, decision_id, signal, candidate_id) (changed)"])
    Q1{"fill.reduce_only? (existing)"}
    X1["existing exit branch (N1)"]
    Q2{"self._active_trade is not None? (new)"}
    Q3{"market type is FUTURES? (new)"}
    Q4{"signal is None? (new)"}
    Q5{"signal.stop_loss is None? (new)"}
    NC["no check, no row (N2 to N5)"]
    E1["existing path, later ValueError entry fills require their originating signal (existing, E1)"]
    C["liq = liquidation.price(fill.price, leverage, mmr, side), stop = to_decimal(stop_loss, quantize_price) (new)"]
    QD{"decision_id is None? (new)"}
    ED["ValueError an entry liquidation check requires its decision, nothing written (new, E3)"]
    Q6{"side is LONG? (new)"}
    QFL{"fill.price above liq? (new, fill rule)"}
    QFS{"fill.price below liq? (new, fill rule)"}
    QL{"stop at or above liq? (new, stop rule)"}
    QS{"stop at or below liq? (new, stop rule)"}
    K["record ENTRY_LIQUIDATION_CHECK outcome safe, candidate_id NULL (new, K)"]
    EX["existing entry path: cash projection, EXECUTION, PositionBook.apply, cash, _ActiveTrade with r0, _stop_price (existing)"]
    QC{"candidate_id is None? (new)"}
    EC["RuntimeError a refused entry requires the candidate its decision opened, nothing written (new, E4)"]
    R["record CANDIDATE_EVENT blocked, then ENTRY_LIQUIDATION_CHECK entry_rejected with candidate_id, return (new, R)"]
    S --> Q1
    Q1 -- yes --> X1
    Q1 -- no --> Q2
    Q2 -- yes --> NC
    Q2 -- no --> Q3
    Q3 -- no --> NC
    Q3 -- yes --> Q4
    Q4 -- yes --> E1
    Q4 -- no --> Q5
    Q5 -- yes --> NC
    Q5 -- no --> C --> QD
    QD -- yes --> ED
    QD -- no --> Q6
    NC --> EX
    Q6 -- yes --> QFL
    Q6 -- no --> QFS
    QFL -- "yes (F-L)" --> QL
    QFL -- "no, equality refused (UF-L)" --> QC
    QFS -- "yes (F-S)" --> QS
    QFS -- "no, equality refused (UF-S)" --> QC
    QL -- "yes, equality kept (K-L)" --> K
    QL -- "no (US-L)" --> QC
    QS -- "yes, equality kept (K-S)" --> K
    QS -- "no (US-S)" --> QC
    K --> EX
    QC -- yes --> EC
    QC -- no --> R
```

신호가 없는 진입은 검사 여부와 무관하게 기존 경로에서 `E1`로 끝난다(현물이면 `NC`를 거쳐 같은 곳). `E1`은 `EXECUTION`, 포지션, 현금이 바뀐 뒤에 나는 기존 예외이고 지금 흐름에서는 도달하지 않는다(V24, N13).

**F2. 감사: 판단마다 다리가 갖춰졌는가(`missing_executions`).**

```mermaid
flowchart TD
    D(["each DECISION row, skip included (changed)"])
    QXC{"count of reduce_only EXECUTION rows of the decision is 1 for exit or reverse, 0 for enter or skip? (new)"}
    QX{"action is exit or reverse? (new)"}
    QXL{"that exit leg has position_side equal to intended_side and reason not REVERSAL for exit, or position_side equal to the exact opposite of intended_side and reason REVERSAL for reverse, BOTH never matches? (new)"}
    QNC{"non reduce_only EXECUTION rows plus entry_rejected check rows of the decision is 1 for enter or reverse, 0 for exit or skip? (new)"}
    QNS{"every non reduce_only EXECUTION of the decision has position_side equal to intended_side? (new)"}
    QNR{"the entry leg is an entry_rejected check row? (new)"}
    OK["not listed (A1)"]
    EXM["not listed, refused entry leg (A3)"]
    MISS["listed in missing_executions, evidence_complete false (A2)"]
    D --> QXC
    QXC -- no --> MISS
    QXC -- yes --> QX
    QX -- yes --> QXL
    QX -- no --> QNC
    QXL -- no --> MISS
    QXL -- yes --> QNC
    QNC -- no --> MISS
    QNC -- yes --> QNS
    QNS -- no --> MISS
    QNS -- yes --> QNR
    QNR -- yes --> EXM
    QNR -- no --> OK
```

**F3. 감사: 검사 행마다 일관된가(`entry_check_failures`, `timestamp_order`).**

```mermaid
flowchart TD
    C(["each ENTRY_LIQUIDATION_CHECK row (new)"])
    Q1{"its DECISION action is enter or reverse? (new)"}
    Q2{"DECISION.intended_side equals position_side? (new)"}
    QN{"stop_price is NULL while DECISION.stop_price is below the integer limit literal? (new, D14)"}
    Q3{"outcome is safe? (new)"}
    Q4{"a non reduce_only EXECUTION of the decision with the same side, execution_ts equal to checked_at, reference_price, price and quantity equal to the row? (new)"}
    Q5{"no non reduce_only EXECUTION of the decision? (new)"}
    Q6{"linked CANDIDATE_EVENT has blocked_by liquidation_before_stop, realized 0, the same side, would_be_qty equal to fill_quantity, symbol and trigger_rule equal to the decision's SIGNAL symbol and reason, ts not after decision_ts? (new)"}
    OK["not listed"]
    FAIL["listed in entry_check_failures, evidence_complete false (A4)"]
    QT{"DECISION.decision_ts before checked_at? (new)"}
    QG{"checked_at minus decision_ts within one timeframe? (new)"}
    TOK["no timestamp failure"]
    TS["timestamp_order false, entry_liquidation_check or entry_check_lag failure (A5)"]
    C --> Q1
    Q1 -- no --> FAIL
    Q1 -- yes --> Q2
    Q2 -- no --> FAIL
    Q2 -- yes --> QN
    QN -- yes --> FAIL
    QN -- no --> Q3
    Q3 -- yes --> Q4
    Q4 -- yes --> OK
    Q4 -- no --> FAIL
    Q3 -- no --> Q5
    Q5 -- no --> FAIL
    Q5 -- yes --> Q6
    Q6 -- yes --> OK
    Q6 -- no --> FAIL
    C --> QT
    QT -- no --> TS
    QT -- yes --> QG
    QG -- no --> TS
    QG -- yes --> TOK
```

**F4. 감사: 검사 대상 진입마다 검사 행이 있는가(`unchecked_entry_executions`, D15).**

```mermaid
flowchart TD
    E(["each EXECUTION row (existing)"])
    Q1{"reduce_only is 0? (new)"}
    Q2{"it is some TRADE's entry_execution_id? (new)"}
    Q3{"that TRADE.market_type is FUTURES? (new)"}
    Q4{"its DECISION.stop_price is not NULL? (new)"}
    Q5{"an ENTRY_LIQUIDATION_CHECK row has its decision_id? (new)"}
    OUT["not a checked entry, not listed"]
    OK["not listed, F3 checks the row"]
    UN["listed in unchecked_entry_executions, evidence_complete false (A6)"]
    E --> Q1
    Q1 -- no --> OUT
    Q1 -- yes --> Q2
    Q2 -- no --> OUT
    Q2 -- yes --> Q3
    Q3 -- no --> OUT
    Q3 -- yes --> Q4
    Q4 -- no --> OUT
    Q4 -- yes --> Q5
    Q5 -- yes --> OK
    Q5 -- no --> UN
```

스키마가 먼저 막는 것(감사까지 가지 않음): 한 판단의 두 번째 검사 행(`UNIQUE(decision_id)`), 후보 없는 거부와 후보 있는 `safe`(`CHECK`), 없는 후보를 가리키는 거부(외래키), 두 거부가 한 후보를 가리키는 것(`UNIQUE(candidate_id)`), 결과와 D4·D9가 모순인 행(NULL은 상한보다 큰 값으로 읽는다, `CHECK`), 정준 형태가 아니거나 NUL 문자가 든 mmr(`CHECK`).

### 5.4 engine 사건 순서(진입 봉의 `step_open`)

| 순서 | 사건 | 상태 |
|---|---|---|
| 1 | `_settle_at_boundary(candle.open_time)` | existing. 새 포지션은 아직 없어 정산 대상이 아니다. |
| 2 | 보류 주문마다 `configure_execution`, `submit`(주문 번호 소비, matcher 체결 계산), `exit_reason` 교체, 시각 순서 검사 | existing |
| 3 | reversal이면 청산 다리의 `_apply_fill`(체결, 현금, 거래 완료) | existing |
| 4 | 진입 다리 `_apply_fill` 맨 앞의 검사. 보호되면 `safe` 행, 아니면 후보 행과 `entry_rejected` 행을 쓰고 반환 | new |
| 5 | 현금 예상, `EXECUTION`, `PositionBook.apply`, 현금 갱신, `_ActiveTrade`(R0), `_stop_price`, `_take_profit_price` | existing(거부면 일어나지 않음) |
| 6 | `(open_time, close_time]`의 funding 경계(닫는 시각 포함), 트리거 검사(진입 봉은 건너뜀) | existing(거부면 포지션이 없어 아무것도 하지 않음) |

## 6. pseudo code

### 6.1 판단과 기록(`services/backtest-service/backtest_service/engine/engine.py`)

```python
from backtest_service.adapters.evidence_schema import (
    EVIDENCE_SCHEMA_VERSION,
    MAX_SCALED_DECIMAL,                                                         # new import
    canonical_decimal_text,                                                     # new import
    canonical_json,
    encode_eval_decision,
)


@dataclass(frozen=True, slots=True)
class _EntryLiquidationCheck:
    """The planned stop and the fill price compared with the fill's liquidation price."""

    side: PositionSide
    leverage: int
    maintenance_margin_rate: Decimal
    reference_price: Decimal
    fill_price: Decimal
    fill_quantity: Decimal
    liquidation_price: Decimal
    stop_price: Decimal

    @property
    def stop_is_kept(self) -> bool:
        return _stop_survives_liquidation(self.side, self.liquidation_price, self.stop_price)

    @property
    def fill_clears_liquidation(self) -> bool:
        return _fill_clears_liquidation(self.side, self.fill_price, self.liquidation_price)

    @property
    def entry_is_protected(self) -> bool:
        return self.fill_clears_liquidation and self.stop_is_kept

    @property
    def outcome(self) -> str:
        return "safe" if self.entry_is_protected else "entry_rejected"


def _stop_survives_liquidation(side: PositionSide, liquidation: Decimal, stop: Decimal) -> bool:
    """Mirror resolve_triggers: liquidation wins only when the stop lies beyond it."""
    if side is PositionSide.LONG:
        return stop >= liquidation
    if side is PositionSide.SHORT:
        return stop <= liquidation
    raise ValueError("entry direction is ambiguous for PositionSide.BOTH")


def _fill_clears_liquidation(side: PositionSide, fill_price: Decimal, liquidation: Decimal) -> bool:
    """Mirror liquidation.is_triggered: a price at the liquidation price is already liquidated."""
    if side is PositionSide.LONG:
        return fill_price > liquidation
    if side is PositionSide.SHORT:
        return fill_price < liquidation
    raise ValueError("entry direction is ambiguous for PositionSide.BOTH")


def _within_evidence_range(value: Decimal) -> Decimal | None:
    """Return a non-negative price that fits the 1e8-scaled Evidence integer, or None above it."""
    return value if value <= MAX_SCALED_DECIMAL else None


class Engine:
    def __init__(...):
        ...
        self._sequence = {..., "source_snapshot": 0, "entry_check": 0}   # changed: one key added

    def _entry_liquidation_check(
        self, fill: Fill, signal: TradingSignal | None
    ) -> _EntryLiquidationCheck | None:
        if fill.reduce_only or self._active_trade is not None:
            return None
        if self._market_type() is not MarketType.FUTURES:
            return None
        if signal is None or signal.stop_loss is None:
            return None
        leverage = self._leverage(signal)
        mmr = self._maintenance_margin_rate()
        return _EntryLiquidationCheck(
            side=fill.position_side,
            leverage=leverage,
            maintenance_margin_rate=mmr,
            reference_price=fill.reference_price,
            fill_price=fill.price,
            fill_quantity=fill.quantity,
            liquidation_price=liquidation_price(fill.price, leverage, mmr, side=fill.position_side),
            stop_price=to_decimal(signal.stop_loss, quantizer=quantize_price),
        )

    def _record_entry_liquidation_check(
        self,
        check: _EntryLiquidationCheck,
        *,
        decision_id: int,
        checked_at: datetime,
        candidate_id: int | None,
    ) -> None:
        self.evidence.record(
            EvidenceRecord(
                "ENTRY_LIQUIDATION_CHECK",
                {
                    "entry_check_id": self._next("entry_check"),
                    "decision_id": decision_id,
                    "candidate_id": candidate_id,
                    "checked_at": checked_at,
                    "position_side": check.side.name,
                    "leverage": check.leverage,
                    "maintenance_margin_rate": canonical_decimal_text(check.maintenance_margin_rate),
                    "reference_price": check.reference_price,
                    "fill_price": check.fill_price,
                    "fill_quantity": check.fill_quantity,
                    "liquidation_price": _within_evidence_range(check.liquidation_price),   # D14
                    "stop_price": _within_evidence_range(check.stop_price),                 # D14
                    "outcome": check.outcome,
                },
            )
        )
```

`PositionBook.apply`에 넘기는 기존 청산가 식(`_apply_fill` 1305~1314행)은 그대로 둔다. 같은 순수 함수에 같은 인자이므로, 청산가가 양수이고 첫 포지션 기록 전에 funding 재계산이 없으면 검사 행의 `liquidation_price`와 `POSITION.liquidation_price`가 같다(T-S4).

### 6.2 진입 거부(`engine.py` `Engine._apply_fill`, `Engine._record_refused_candidate`)

```python
    def _apply_fill(
        self,
        fill: Fill,
        *,
        decision_id: int | None,
        signal: TradingSignal | None = None,
        candidate_id: int | None = None,
    ) -> None:
        position_before = self._current_position()
        projected_entry_cash: Decimal | None = None
        if not fill.reduce_only:
            check = self._entry_liquidation_check(fill, signal)                      # new
            if check is not None:                                                    # new
                if decision_id is None:
                    raise ValueError("an entry liquidation check requires its decision")
                if not check.entry_is_protected:
                    if candidate_id is None:
                        raise RuntimeError(
                            "a refused entry requires the candidate its decision opened"
                        )
                    assert signal is not None  # a check exists only with a signal
                    self._record_refused_candidate(fill, signal, candidate_id)      # foreign key target first
                    self._record_entry_liquidation_check(
                        check,
                        decision_id=decision_id,
                        checked_at=fill.timestamp,
                        candidate_id=candidate_id,
                    )
                    return                                                          # simulated fill discarded
                self._record_entry_liquidation_check(
                    check,
                    decision_id=decision_id,
                    checked_at=fill.timestamp,
                    candidate_id=None,
                )
            leverage = self._leverage(signal)                                        # existing from here
            ...  # unchanged through the end of the method

    def _record_refused_candidate(
        self, fill: Fill, signal: TradingSignal, candidate_id: int
    ) -> None:
        """Close the candidate the decision opened, as _complete_trade does for a trade."""
        self.evidence.record(
            EvidenceRecord(
                "CANDIDATE_EVENT",
                {
                    "candidate_id": candidate_id,
                    "ts": signal.timestamp,
                    "symbol": signal.symbol,
                    "trigger_rule": signal.reason,
                    "passed_filters_json": ["exposure_limit"],
                    "blocked_by": "liquidation_before_stop",
                    "would_be_side": fill.position_side.name,
                    "would_be_qty": fill.quantity,
                    "realized": False,
                },
            )
        )
```

두 불변식 검사(`decision_id`, `candidate_id`)는 어떤 Evidence 행도 쓰기 전에 돈다(`<S>/probe/extra.py A`에서 `entry_check`·`execution` 순번 0, 현금 그대로, 포지션 없음을 확인).

### 6.3 `services/backtest-service/backtest_service/adapters/evidence_schema.py`

```python
EVIDENCE_SCHEMA_VERSION: Final = "1.12.0"                                        # changed

BASIC_TABLES: Final = (..., "CHART_SUMMARY", "ENTRY_LIQUIDATION_CHECK")          # changed: 15 names

ENTITY_SORT_KEYS = {..., "ENTRY_LIQUIDATION_CHECK": ("checked_at", "entry_check_id")}   # changed

SCHEMA_DDL = ... + 7.2 DDL                                                       # changed

TIMESTAMP_ORDER_AUDIT_SQL = ... + 7.4 union before ORDER BY                      # changed

MAX_SCALED_DECIMAL: Final = Decimal(MAX_SQLITE_INTEGER) / DECIMAL_SCALE           # new: 92233720368.54775807


def canonical_decimal_text(value: Decimal) -> str:                               # new
    """Return the exact canonical JSON number text of a finite Decimal."""
    if not isinstance(value, Decimal):
        raise TypeError("canonical decimal text requires a Decimal")
    return _plain_decimal(value)


def initialize_evidence_schema(connection: sqlite3.Connection) -> None:
    """Enable foreign keys and create all 22 STRICT Evidence entities."""     # docstring changed
```

### 6.4 `services/backtest-service/backtest_service/adapters/evidence_sink.py` `BacktestEvidenceSink.audit`

```python
        timestamp_failures = connection.execute(TIMESTAMP_ORDER_AUDIT_SQL).fetchall()   # now includes check rows
        if local_timeframe is not None:
            ...
            timestamp_failures.extend(("execution_lag", *row) for row in lag_failures)  # existing
            check_lag_failures = connection.execute(ENTRY_CHECK_LAG_SQL, (max_execution_lag,)).fetchall()   # new, 7.4
            timestamp_failures.extend(("entry_check_lag", *row) for row in check_lag_failures)           # new
        ...
        missing_executions = connection.execute(MISSING_EXECUTIONS_SQL).fetchall()        # changed, 7.4
        entry_check_failures = connection.execute(ENTRY_CHECK_FAILURES_SQL).fetchall()    # new, 7.4
        unchecked_entry_executions = connection.execute(
            UNCHECKED_ENTRY_EXECUTIONS_SQL
        ).fetchall()                                                                     # new, 7.4, D15
        ...
        evidence_complete = (
            ...
            and not missing_executions
            and not entry_check_failures                                                 # new
            and not unchecked_entry_executions                                           # new
            and not grid_failures
            ...
        )
        ...
            "evidence_complete": {
                ...
                "missing_executions": [row[0] for row in missing_executions],
                "entry_check_failures": [row[0] for row in entry_check_failures],         # new key
                "unchecked_entry_executions": [
                    row[0] for row in unchecked_entry_executions
                ],                                                                       # new key
                ...
            },
```

네 쿼리는 `evidence_sink.py`의 모듈 상수(`MISSING_EXECUTIONS_SQL`, `ENTRY_CHECK_FAILURES_SQL`, `UNCHECKED_ENTRY_EXECUTIONS_SQL`, `ENTRY_CHECK_LAG_SQL`, 모두 `Final`)로 둔다. 기존 상세 키의 이름은 바꾸지 않고(`missing_executions`의 뜻은 D13대로 넓어진다) `entry_check_failures`와 `unchecked_entry_executions` 둘을 더한다. 상세는 `INTEGRITY_CHECK.detail_json`으로 저장되고 web-api와 화면은 이 JSON을 그대로 보여 주므로 키 추가가 소비자를 깨지 않는다.

## 7. Evidence 정의

### 7.1 열(열 순서가 해시에 들어가므로 이 순서를 지킨다)

| 열 | 형식·제약 | 값 |
|---|---|---|
| `entry_check_id` | 정수 기본키 | `Engine._next("entry_check")`, run마다 1부터 |
| `run_id` | `BACKTEST_RUN_LOCAL` 외래키 | 기록기가 채움(해시 제외) |
| `decision_id` | `DECISION` 외래키, 널 불가, `UNIQUE` | 진입 보류 주문의 `decision_id`(`enter` 또는 `reverse`) |
| `candidate_id` | `CANDIDATE_EVENT` 외래키, `UNIQUE`, `entry_rejected`일 때만 널 아님 | 거부면 진입 보류 주문의 `candidate_id`(판단 시점에 할당된 것), `safe`면 NULL. `safe` 진입의 후보는 거래가 끝날 때 `_complete_trade`가 기록하므로 행을 넣는 시점에 참조할 수 없다. 그 후보는 `TRADE`와 `CANDIDATE_EVENT.linked_trade_id`로 이어진다. |
| `checked_at` | 정수(epoch ms) | `fill.timestamp` |
| `position_side` | `LONG`·`SHORT` | `fill.position_side.name` |
| `leverage` | 정수 ≥ 1 | `Engine._leverage(signal)` |
| `maintenance_margin_rate` | TEXT, `[0, 1)`의 정준 10진 문자열, NUL 없음 | `canonical_decimal_text(Engine._maintenance_margin_rate())`(D11) |
| `reference_price` | 스케일 정수 > 0 | `fill.reference_price` |
| `fill_price` | 스케일 정수 > 0 | `fill.price` |
| `fill_quantity` | 스케일 정수 > 0 | `fill.quantity`(거부면 후보의 `would_be_qty`와 같다, D10) |
| `liquidation_price` | 스케일 정수 ≥ 0, 상한을 넘으면 NULL | D3의 청산가(1배·mmr 0 롱이면 0), D14 |
| `stop_price` | 스케일 정수 ≥ 0, 상한을 넘으면 NULL | D3의 손절(신호의 값을 8자리로 반올림한 것, 0일 수 있다), D14 |
| `outcome` | `safe`·`entry_rejected` | `_EntryLiquidationCheck.outcome` |

정렬 키(`ENTITY_SORT_KEYS`): `("checked_at", "entry_check_id")`. `UNIQUE` 열이 자동 색인을 만들므로 따로 `CREATE INDEX`를 두지 않는다.

### 7.2 DDL

```sql
CREATE TABLE IF NOT EXISTS ENTRY_LIQUIDATION_CHECK (
    entry_check_id INTEGER PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES BACKTEST_RUN_LOCAL(run_id),
    decision_id INTEGER NOT NULL UNIQUE REFERENCES DECISION(decision_id),
    candidate_id INTEGER UNIQUE REFERENCES CANDIDATE_EVENT(candidate_id),
    checked_at INTEGER NOT NULL,
    position_side TEXT NOT NULL CHECK (position_side IN ('LONG', 'SHORT')),
    leverage INTEGER NOT NULL CHECK (leverage >= 1),
    maintenance_margin_rate TEXT NOT NULL CHECK (
        length(CAST(maintenance_margin_rate AS BLOB)) = length(maintenance_margin_rate)
        AND (
            maintenance_margin_rate = '0'
            OR (
                maintenance_margin_rate GLOB '0.[0-9]*'
                AND maintenance_margin_rate NOT GLOB '0.*[^0-9]*'
                AND maintenance_margin_rate NOT GLOB '*0'
            )
        )
    ),
    reference_price INTEGER NOT NULL CHECK (reference_price > 0),
    fill_price INTEGER NOT NULL CHECK (fill_price > 0),
    fill_quantity INTEGER NOT NULL CHECK (fill_quantity > 0),
    liquidation_price INTEGER CHECK (liquidation_price >= 0),
    stop_price INTEGER CHECK (stop_price >= 0),
    outcome TEXT NOT NULL CHECK (outcome IN ('safe', 'entry_rejected')),
    CHECK ((outcome = 'entry_rejected') = (candidate_id IS NOT NULL)),
    CHECK (
        (position_side = 'SHORT' AND stop_price IS NULL AND liquidation_price IS NULL)
        OR (outcome = 'safe') = (
            CASE position_side
                WHEN 'LONG' THEN
                    coalesce(fill_price > liquidation_price, 0)
                    AND coalesce(stop_price >= liquidation_price, stop_price IS NULL)
                ELSE
                    coalesce(fill_price < liquidation_price, 1)
                    AND coalesce(stop_price <= liquidation_price, liquidation_price IS NULL)
            END
        )
    )
) STRICT;
```

SQLite의 `GLOB`에서 `.`은 글자 그대로의 점이다. `GLOB`은 NUL 문자 뒤를 보지 않으므로, 글자 수와 바이트 수가 같다는 조건으로 NUL이 든 문자열을 막는다(정준 문자열은 ASCII다, V38). NULL인 `stop_price`·`liquidation_price`는 상한보다 큰 값으로 읽는다(D14): 비교가 NULL이 되면 `coalesce`가 그 뜻의 결과를 넣는다. 숏에서 둘 다 NULL인 행만 SQL로 판정할 수 없어 어느 결과든 받는다. 롱에서 청산가가 NULL이면 청산가가 체결가보다 크므로 거부만 받는다. 기본 엔티티가 확장 엔티티(`CANDIDATE_EVENT`)를 참조하는 첫 관계다. 모든 Evidence 파일이 22개 테이블을 모두 만들므로 참조 대상 테이블이 없는 파일은 없다(V25).

### 7.3 `CANDIDATE_EVENT`(기존 테이블, 새 `blocked_by` 값)

| 열 | 값 |
|---|---|
| `candidate_id` | 보류 주문의 `candidate_id`(판단 시점에 할당된 것, 새로 할당하지 않음) |
| `ts` | `signal.timestamp` |
| `symbol` | `signal.symbol` |
| `trigger_rule` | `signal.reason` |
| `passed_filters_json` | `["exposure_limit"]` |
| `blocked_by` | `"liquidation_before_stop"` |
| `would_be_side` | `fill.position_side.name` |
| `would_be_qty` | `fill.quantity` |
| `realized` | `0` |
| `linked_trade_id` | 없음 |

### 7.4 감사 SQL

`MISSING_EXECUTIONS_SQL`(changed, `evidence_sink.py`, D13). SQLite에서 `d.action IN (...)`은 0 또는 1이다.

```sql
SELECT d.decision_id
FROM DECISION AS d
WHERE (
      (
          SELECT COUNT(*)
          FROM EXECUTION AS x
          WHERE x.decision_id = d.decision_id
            AND x.reduce_only = 1
      ) <> (d.action IN ('exit', 'reverse'))
      OR (
          d.action IN ('exit', 'reverse')
          AND NOT EXISTS (
              SELECT 1
              FROM EXECUTION AS x
              WHERE x.decision_id = d.decision_id
                AND x.reduce_only = 1
                AND (
                    (
                        d.action = 'exit'
                        AND x.position_side = d.intended_side
                        AND x.exit_reason IS NOT 'REVERSAL'
                    )
                    OR (
                        d.action = 'reverse'
                        AND x.position_side = CASE d.intended_side
                            WHEN 'LONG' THEN 'SHORT'
                            WHEN 'SHORT' THEN 'LONG'
                        END
                        AND x.exit_reason = 'REVERSAL'
                    )
                )
          )
      )
      OR (
          SELECT COUNT(*)
          FROM EXECUTION AS n
          WHERE n.decision_id = d.decision_id
            AND n.reduce_only = 0
      ) + (
          SELECT COUNT(*)
          FROM ENTRY_LIQUIDATION_CHECK AS c
          WHERE c.decision_id = d.decision_id
            AND c.outcome = 'entry_rejected'
      ) <> (d.action IN ('enter', 'reverse'))
      OR EXISTS (
          SELECT 1
          FROM EXECUTION AS n
          WHERE n.decision_id = d.decision_id
            AND n.reduce_only = 0
            AND n.position_side IS NOT d.intended_side
      )
  )
ORDER BY d.decision_id
```

`ENTRY_CHECK_FAILURES_SQL`(new, `evidence_sink.py`, D10·D13):

```sql
SELECT c.entry_check_id
FROM ENTRY_LIQUIDATION_CHECK AS c
JOIN DECISION AS d ON d.decision_id = c.decision_id
LEFT JOIN SIGNAL AS s ON s.signal_id = d.signal_id
LEFT JOIN CANDIDATE_EVENT AS k ON k.candidate_id = c.candidate_id
WHERE d.action NOT IN ('enter', 'reverse')
   OR d.intended_side IS NOT c.position_side
   OR (
       c.outcome = 'safe'
       AND NOT EXISTS (
           SELECT 1
           FROM EXECUTION AS n
           WHERE n.decision_id = c.decision_id
             AND n.reduce_only = 0
             AND n.position_side = c.position_side
             AND n.execution_ts = c.checked_at
             AND n.reference_price = c.reference_price
             AND n.price = c.fill_price
             AND n.quantity = c.fill_quantity
       )
   )
   OR (
       c.outcome = 'entry_rejected'
       AND (
           EXISTS (
               SELECT 1
               FROM EXECUTION AS n
               WHERE n.decision_id = c.decision_id
                 AND n.reduce_only = 0
           )
           OR k.blocked_by IS NOT 'liquidation_before_stop'
           OR k.realized IS NOT 0
           OR k.would_be_side IS NOT c.position_side
           OR k.would_be_qty IS NOT c.fill_quantity
           OR k.symbol IS NOT s.symbol
           OR k.trigger_rule IS NOT s.reason
           OR k.ts > d.decision_ts
       )
   )
   OR (
       c.stop_price IS NULL
       AND (d.stop_price IS NULL OR d.stop_price < 92233720368.54775807)
   )
ORDER BY c.entry_check_id
```

`UNCHECKED_ENTRY_EXECUTIONS_SQL`(new, `evidence_sink.py`, D15):

```sql
SELECT n.execution_id
FROM EXECUTION AS n
JOIN DECISION AS d ON d.decision_id = n.decision_id
JOIN TRADE AS t ON t.entry_execution_id = n.execution_id
WHERE n.reduce_only = 0
  AND t.market_type = 'FUTURES'
  AND d.stop_price IS NOT NULL
  AND NOT EXISTS (
      SELECT 1
      FROM ENTRY_LIQUIDATION_CHECK AS c
      WHERE c.decision_id = n.decision_id
  )
ORDER BY n.execution_id
```

`TRADE.market_type`은 엔진이 `trade.market_type.name`(`FUTURES`·`SPOT`)으로 쓴다(`engine.py` `_complete_trade`).

`TIMESTAMP_ORDER_AUDIT_SQL`(changed, `evidence_schema.py`)의 마지막 `ORDER BY` 앞에 더하는 부분:

```sql
UNION ALL
SELECT 'entry_liquidation_check', c.entry_check_id
FROM ENTRY_LIQUIDATION_CHECK AS c
JOIN DECISION AS d ON d.decision_id = c.decision_id
WHERE d.decision_ts >= c.checked_at
```

`ENTRY_CHECK_LAG_SQL`(new, `evidence_sink.py`, 인자는 기존 체결 지연 검사와 같은 `max_execution_lag`):

```sql
SELECT c.entry_check_id, d.decision_id, c.checked_at - d.decision_ts AS lag_ms
FROM ENTRY_LIQUIDATION_CHECK AS c
JOIN DECISION AS d ON d.decision_id = c.decision_id
WHERE c.checked_at - d.decision_ts > ?
ORDER BY c.entry_check_id
```

### 7.5 판과 고정 해시

| 항목 | 값 |
|---|---|
| `EVIDENCE_SCHEMA_VERSION` | `"1.12.0"` |
| `BASIC_TABLES` | 끝에 `"ENTRY_LIQUIDATION_CHECK"`를 더해 15개 |
| `initialize_evidence_schema` docstring | "all 22 STRICT Evidence entities" |
| 고정 해시 표 | `_EVIDENCE_GOLDEN_HASHES["1.12.0"]`을 새로 더한다. 네 값은 구현 뒤 시험을 돌려 얻는다. 해시된 바이트가 바뀌는 이유는 넷뿐이어야 한다: 판 문자열(`BACKTEST_RUN_LOCAL.evidence_schema_version`), 새 테이블 묶음의 구분자, legacy·managed·funding fixture의 `safe` 행, 그리고 `INTEGRITY_CHECK.detail_json`의 `evidence_complete` 상세에 새로 들어가는 두 키(`entry_check_failures: []`, `unchecked_entry_executions: []`). 마지막 것은 진입이 없는 hold fixture의 해시도 바꾼다(`deterministic` 행만 해시에서 빠진다). |
| `_EVIDENCE_PINS_DO_NOT_REACH` | 바꾸지 않는다(legacy fixture가 새 테이블에 `safe` 행을 쓴다). |

### 7.6 스키마 경계의 값(D12, D14)

HEAD가 끝내는 run의 입력 범위는 V34에서 확인했다. 아래는 그 범위의 모든 입력에서 검사 행의 기록이 실패하지 않는 이유다.

| 열 | 검사가 비교하거나 쓰는 값 | 기록이 실패할 수 있는가 |
|---|---|---|
| `stop_price` | 8자리로 반올림한 손절. 0일 수 있고(V27), HEAD는 1e20 미만까지 받는다(V34) | 아니다. 상한 이하면 `>= 0`인 스케일 정수, 넘으면 NULL(D14). 음수는 `TradingSignal`이 막는다. 1e20 이상은 HEAD에서도 `normalize_order`가 `InvalidOperation`을 낸다. |
| `liquidation_price` | `liquidation.price`의 결과, 0 이상(V1), 체결가의 최대 2배 | 아니다. 상한을 넘으면 NULL(D14). |
| `reference_price`, `fill_price`, `fill_quantity` | `Fill`의 값, `Fill.__post_init__`가 양수를 보장(V3) | 아니다. HEAD는 같은 값을 같은 스케일로 `EXECUTION`에 쓰므로 HEAD가 끝내는 run에서는 상한 안이다(V34). |
| `leverage` | `Engine._leverage(signal)`, `TradingSignal`이 양의 정수를 보장 | 아니다. |
| `maintenance_margin_rate` | `[0, 1)`의 Decimal, Engine이 보장(V2) | 아니다. 정준 문자열로 정확히 담는다(D11). |
| `outcome`, `candidate_id` | `check.outcome`, D10의 불변식 | 아니다. 결과와 판단식이 같은 값을 쓰고(NULL은 D14의 뜻), `candidate_id`는 거부에서만 채운다. |

## 8. 바뀌는 파일과 함수

| 파일 | 바뀌는 것 |
|---|---|
| `services/backtest-service/backtest_service/engine/engine.py` | `_EntryLiquidationCheck`(new), `_stop_survives_liquidation`(new), `_fill_clears_liquidation`(new), `Engine.__init__`의 `_sequence`에 `"entry_check": 0`(changed), `Engine._entry_liquidation_check`(new), `Engine._record_entry_liquidation_check`(new), `Engine._record_refused_candidate`(new), `Engine._apply_fill`(changed, 6.2), `_within_evidence_range`(new), `evidence_schema`에서 `canonical_decimal_text`·`MAX_SCALED_DECIMAL` import(changed) |
| `services/backtest-service/backtest_service/adapters/evidence_schema.py` | `EVIDENCE_SCHEMA_VERSION`, `BASIC_TABLES`, `SCHEMA_DDL`(7.2), `ENTITY_SORT_KEYS`, `TIMESTAMP_ORDER_AUDIT_SQL`(7.4), `MAX_SCALED_DECIMAL`(new), `canonical_decimal_text`(new), `initialize_evidence_schema` docstring |
| `services/backtest-service/backtest_service/adapters/evidence_sink.py` | `MISSING_EXECUTIONS_SQL`·`ENTRY_CHECK_FAILURES_SQL`·`UNCHECKED_ENTRY_EXECUTIONS_SQL`·`ENTRY_CHECK_LAG_SQL`(new 모듈 상수), `BacktestEvidenceSink.audit`(changed, 6.4) |
| `services/backtest-service/tests/test_evidence_schema.py` | `EXPECTED_COLUMNS`에 새 테이블(7.1 순서), `test_schema_creates_14_basic_and_7_extension_strict_tables`를 `test_schema_creates_15_basic_and_7_extension_strict_tables`로 바꾸고 `len(BASIC_TABLES) == 15`와 `EVIDENCE_SCHEMA_VERSION == "1.12.0"`, 10.1의 T-D1·T-D2와 도우미 |
| `services/backtest-service/tests/test_engine_and_harness.py` | 고정 해시 표에 `"1.12.0"` 항목과 docstring 한 문장("Version 1.12.0 adds ENTRY_LIQUIDATION_CHECK, one row per opening futures fill that carries a stop"), 10.1의 T-S·T-A 시험과 도우미 |
| `services/backtest-service/tests/test_integration_postgres_adapters.py` | `_FundingExhaustionProbe.analyze`와 `_RealDataReversalProbe.analyze`의 `stop_loss`를 `None`으로(`take_profit`은 그대로, 방향은 목표가에서 나온다), `test_measured_funding_exhaustion_liquidates_a_natural_real_data_position`·`test_negative_measured_funding_debits_a_high_leverage_short`·`test_real_data_matrix_reversal_closes_before_opposite_entry`의 `RunConfig`를 `sizing_method="pct"`, `position_size_pct=0.2`, `risk_per_trade=None`으로(목표가만 있는 진입은 위험 기반 사이징에서 돌지 않는다, V16) |
| `services/backtest-service/tests/test_acceptance_e2e.py` | `_FundingProbe.analyze`와 `_ReversalProbe.analyze`의 `stop_loss`를 `None`으로, `funding_run`·`reversal_run` fixture의 `RunConfig`를 같은 pct 설정으로 |
| `docs/fullspec/backtest_v2_detailed_design_database.md` | §5.3 서두와 목차 표의 개수(기본 15, 합계 22), "기본 구성이 14개인 이유" 단락에 15번째 이유, §5.3.1 정렬 키 표, §5.3.2 ERD(`ENTRY_LIQUIDATION_CHECK`와 `DECISION`·`CANDIDATE_EVENT` 관계, 기본 엔티티가 확장 엔티티를 참조하는 첫 관계라는 설명), §5.3.3 새 엔티티 정의(7.1 표), `timestamp_order` 규칙 행에 검사 행 시각 규칙, "기록 완성도가 보는 규칙 목록"의 "진입·청산·리버설로 결정한 판단마다 체결이 있거나, 건너뛴 이유가 적혀 있다"를 다리별·방향별 규칙(D13)과 거부 행으로 바꾸고 검사 행 일관성 규칙(후보 일치 포함)과 역방향 완성도 규칙(D15) 추가, §5.3.1 저장 규약에 상한을 넘는 손절·청산가를 NULL로 두는 예외(D14), 개수를 말하는 문장(125, 903~904, 947, 1038, 1147, 1423, 2147, 2635, 2643행 부근) |
| `docs/fullspec/backtest_v2_detailed_design.md` | 4172행 부근 "1.11.0 … 14개 … 21개"를 "1.12.0 … 15개 … 22개"로 |

## 9. 하지 않는 것

| # | 하지 않는 것 | 이유 |
|---|---|---|
| N1 | 정책(`turtle.py`, `signal_exit_atr.py`, `manual.py`)의 계획 단계 검사 변경, manual의 `liquidation_safe: True` 수정 | OBJECTIVE 범위 밖. 실행 계층 검사가 모든 정책과 정책 없는 신호를 덮는다. |
| N2 | `resolve_triggers`와 `_protection_reference` 변경(갭 체결가, 같은 값 우선순위) | core-lib 리팩터를 섞지 않는다(D8). |
| N3 | matcher가 다시 계산한 손절(V8)을 Engine이 쓰게 하는 것, 체결 갭에 맞춘 수량 재절삭, half-even 수량 반올림을 내림으로 바꾸는 것 | 별도 결정이다. 손절 순서와 위험 상한은 별개의 성질이고(V30), 보호되는 진입에서도 실제 위험이 예산을 넘는 문제는 이 이슈와 별개로 남는다. |
| N4 | 계획 단계에서 안전했던 진입만 검사하는 규칙 | 더 나쁜 계획(계획부터 손절이 청산가 너머)이 통과하는 모순이 생긴다. |
| N5 | funding 정산 뒤 청산가가 손절을 넘는 경우의 재검사, 같은 값으로 받아들인 손절이 진입 봉의 닫는 시각 정산으로 바로 청산가 안쪽이 되는 경우 | 진입 뒤의 일이고 `resolve_triggers`가 청산 우선으로 처리한다(V7, V18). 시험도 두지 않는다. 그 동작은 이 변경과 무관하게 HEAD와 같다. |
| N6 | 목표가만 있는 진입이 위험 기반 사이징에서 멈추는 문제(V16) | 별개 결함. 이 설계의 검사는 손절이 없으면 돌지 않는다. |
| N7 | web-api와 화면에 새 테이블 노출, `core_lib/capabilities.py`에 실행 규칙 항목 추가 | 범위 밖. `CANDIDATE_EVENT.blocked_by`와 `INTEGRITY_CHECK.detail_json`은 지금 화면에 이미 보인다. 능력 목록 항목은 후속 항목으로 남긴다. |
| N8 | 라이브·페이퍼 경로(signal-service, wallet-service), 라이브 브로커의 체결 취소 | OBJECTIVE 범위 밖. 모의 체결을 버리는 것은 `BacktestBroker`의 동작 방식에서만 옳다(D7). |
| N9 | 안 B의 0이 아닌 여유 폭 | 안 B를 구현하지 않는다(4.1, 부록 B). |
| N10 | 현물에서 `resolve_triggers`가 청산 수준을 다시 계산해 `LIQUIDATION`을 내는 동작(V23) | 안 A 이전의 결함이고 core-lib 변경이다. 후속 issue로 올릴 것을 작업 세션 보고에 적는다. 이 변경의 검사는 현물을 보지 않는다(D2, T-S3b). |
| N11 | 진입 봉의 트리거 건너뜀(`PositionBook.skip_first_sl_check`) | 진입 봉의 저가가 청산가를 넘어도 그 봉에서는 청산하지 않는 기존 동작이다. 검사는 체결 시각의 값만 보며, 봉 안의 경로를 보면 look-ahead가 된다. |
| N12 | `safe` 진입 뒤 기존 현금 예상의 음수(`ValueError`)와 예상 불일치(`RuntimeError`)에 대한 새 단언 | 바뀌지 않은 기존 방어 경로이고 matcher의 증거금 절삭 때문에 지금 흐름에서 도달하지 않는다. 도달하면 run이 실패해 무결성 판정이 남지 않는다. 그때 `safe` 행이 실행 없이 남지만 실패한 run의 기록이다. |
| N13 | 신호 없는 진입(`E1`)의 직접 시험 | 기존 코드가 내는 예외이고 바뀌지 않는다. 검사가 `None`을 돌려주는 것은 T-S2가 고정한다. 직접 시험은 sink 바인딩과 run 행이 필요하고, 바뀌지 않은 코드를 고정할 뿐이다. |
| N14 | 기준가·체결가·수량이 8자리 스케일 정수 범위를 넘는 경우의 처리 | HEAD도 같은 값에서 `EXECUTION` 기록이 `OverflowError`를 낸다(V34). 손절과 청산가는 이 항목이 아니라 D14가 다룬다. 1차 반영 설계는 손절도 이 항목에 넣었는데 틀렸다(R2-3). |
| N15 | 거부된 주문 번호를 되돌리거나 다시 쓰는 것 | 번호는 HEAD와 같은 순서로 소비되고, run마다 새 브로커라 빈 번호는 결정적이다(V21, T-A9). |
| N16 | 안 B의 구현과 시험 | 선택되지 않았다. 부록 B는 비교 기록이다. |
| N17 | 파생 가능한 모든 열(방향, 수량, 종목, 규칙 이름, 시각 상한, 차단 사유, 미실현)을 맞춘 후보 행을 손으로 만들어 거부 행이 가리키게 바꾸는 경우의 탐지 | 판단과 후보를 잇는 독립 기록이 Evidence에 없고, 만들려면 기존 확장 테이블과 기록기 넷을 바꿔야 한다(D10의 버린 선택지). 엔진이 쓴 행 사이의 바꿔치기는 잡힌다(D10). HEAD 감사는 후보를 전혀 보지 않는다(V35). |
| N18 | 감사를 위조 방지 장치로 만드는 것(행을 서로 맞춰 고친 기록의 탐지, 서명, 해시 연쇄) | 감사는 엔진이 쓴 기록의 일관성 검사다. 이 변경은 새 기록이 서로, 그리고 판단·체결과 맞는지를 엔진이 만들 수 있는 모든 경우에 대해 본다. 해시와 결정성 비교가 기록 변경을 따로 드러낸다. |
| N19 | 검사 행의 입력 값을 다른 기록과 맞춰 보는 것: mmr과 leverage를 설정이나 신호와 대조, NULL 청산가가 정말 상한을 넘는지 확인, NULL 아닌 손절이 `DECISION.stop_price`와 같은지 확인, 청산가를 입력에서 다시 계산 | 3차 검토의 사례(둘 다 NULL인 `safe` 숏 행의 mmr을 0.004에서 0.02로 고침)는 기록 하나를 다른 기록과 어긋나게 손으로 고친 위조 수준이다. 청산가 식은 1/leverage와 8자리 half-even 반올림 때문에 SQL로 정확히 다시 계산할 수 없고, float와 스케일 정수의 같음 비교도 정확하지 않아 새 장치가 필요하다. HEAD 감사도 어떤 테이블의 이런 입력 값을 다른 기록과 맞춰 보거나 청산가·R0를 다시 계산하지 않는다(V41). 정확하게 증명되는 한 줄, 곧 NULL 손절은 결정의 손절이 상한 이상일 때만이라는 규칙만 더했다(D14, V40). |

## 10. 시험 계획

새 시험은 T-D1·T-D2를 빼고 모두 `services/backtest-service/tests/test_engine_and_harness.py`에 둔다(이 서비스는 `--import-mode=importlib`라 도우미를 다른 시험 모듈에서 가져올 수 없다). 엔진 시험 이름은 모두 `test_entry_check_`로 시작한다. 도우미(new):

```python
def _liquidation_probe_candles(side: PositionSide, *, flat_before: int = 0) -> list[Candle]:
    """Nine preload bars (100, 101, 99, 100), flat_before bars (100, 100.5, 99.5, 100), then:
    long:  (100, 100.5, 99.5, 100), (110, 111, 109, 110), (110, 110.5, 86, 87), (87, 88, 86.5, 87.5)
    short: (100, 100.5, 99.5, 100), (90, 91, 89, 90), (90, 109, 89.5, 108), (108, 108.5, 107, 108)"""


def _gap_probe_candles(side: PositionSide) -> list[Candle]:
    """Nine preload bars, then:
    long:  (100, 100.5, 99.5, 100), (80, 81, 60, 80), (80, 86, 79, 85.5), (85.5, 86, 85, 85.5)
    short: (100, 100.5, 99.5, 100), (120, 121, 119, 120), (120, 121, 114, 114.5), (114.5, 115, 114, 114.5)"""


def _liquidation_probe(signals: Mapping[int, tuple[float | None, float | None, int]],
                       *, market_type: MarketType = MarketType.FUTURES,
                       price: float | None = None) -> type:
    """A _HoldStrategy subclass emitting one TradingSignal per hour offset from _BASE:
    (stop, target, leverage), price = close unless price is given, reason "issue-70-example"."""


def _flat_candles() -> list[Candle]:
    """Nine preload bars and four evaluation bars, all (100, 100.5, 99.5, 100)."""


class _ManagedLiquidationStrategy:
    """DecisionIntent ENTER_LONG at _BASE with reason "issue-70-managed"; supports only the
    manual policy (MoneyManagementSupport(supported=("manual",), default="manual", ...))."""


def _run_liquidation_probe(
    tmp_path: Path, adaptee: type, candles: list[Candle], **config_update: object
) -> tuple[RunResult, _Broker, BacktestEvidenceSink]:
    """Run like _contract_engine with _config() costs updated by config_update
    (cost_values are merged into _config().cost_values) and strategy_id "hold-fixture"."""


def _entry_fill(stop: float, *, price: str = "110") -> tuple[Fill, TradingSignal]:
    """A LONG opening Fill (order bt-order-00000001, quantity 6.66666667, zero fee and
    slippage, timestamp _BASE + 1h + 1ms) and its 5x TradingSignal at price 100."""
```

reversal 시험의 봉은 판단 봉 셋이 모두 `(100, 100.5, 99.5, 100)`이고 마지막 봉이 `(90, 91, 89, 90)`이다. 첫 신호는 `_BASE`에서 롱 1배 손절 50, 둘째 신호는 `_BASE + 2h`에서 숏 5배 손절 115다. 순서 시험(T-A9)의 봉은 판단 `(100, 100.5, 99.5, 100)`, `(110, 111, 109, 110)`, `(110, 110.5, 108, 109)`, `(109, 110, 108, 109)`이고 신호는 `_BASE`에서 롱 5배 손절 85, `_BASE + 1h`에서 롱 1배 손절 50이다. manual 시험(T-A8)의 봉은 preload 20개와 판단 봉이 모두 `(100, 104.895, 95.105, 100)`(참 범위 9.79)이고, 그다음 `(100, 100.5, 99.5, 100)`, `(100, 100.2, 80.43, 80.5)`, `(80.5, 81, 80, 80.5)`다. 비용 표기 "비용 있음"은 `futures_taker_fee_rate` 0.0005, `futures_entry_slippage_rate` 0.0005, `exit_slippage_rate` 0.0001이다.

### 10.1 경로·분기별 시험

| ID | 경로·분기 | 시험(pytest 항목 수) | 기대 결과 |
|---|---|---|---|
| T-S1a | D4와 `resolve_triggers`의 일치, F1 `QL`·`QS`의 같은 값 포함 | `test_entry_check_stop_rule_mirrors_the_trigger_resolver`(6). LONG(진입 110, 청산가 88.44)·SHORT(진입 90, 청산가 107.64) 각각 손절을 청산가보다 0.00000001 너머, 같음, 0.00000001 안쪽에 둔다. `PositionBook().apply(fill, leverage=5, margin_type=MarginType.ISOLATED, liquidation_price=청산가)`로 포지션을 만들고, 두 값 모두 닿는 봉 하나(롱 low 80, 숏 high 120)와 `entry_time=None`으로 `resolve_triggers`를 부른다. | 여섯 경우 모두 `_stop_survives_liquidation(...)`이 참일 때만 `STOP_LOSS`, 거짓일 때만 `LIQUIDATION`. 같은 값은 참. |
| T-S1b | D9와 `liquidation.is_triggered`의 일치, F1 `QFL`·`QFS`의 같은 값 거부 | `test_entry_check_fill_rule_mirrors_the_liquidation_trigger`(6). LONG 청산가 88.44, SHORT 청산가 107.64인 포지션에 시장가를 청산가 −0.00000001, 같음, +0.00000001로 둔다. | 여섯 경우 모두 `_fill_clears_liquidation(side, 가격, 청산가)`가 참일 때만 `liquidation.is_triggered(position, 가격)`가 거짓. 같은 값은 거짓(거부). |
| T-S1c | 두 판단 함수의 `BOTH` | `test_entry_check_rules_reject_an_ambiguous_side`(1) | 두 함수 모두 `ValueError("entry direction is ambiguous for PositionSide.BOTH")`. |
| T-S2 | F1 N1~N5(검사 대상 아님) | `test_entry_check_is_skipped_when_it_does_not_apply`(5: 감소 체결, 활성 거래 있음, 현물 설정, 신호 없음, 손절 없음) | `engine._entry_liquidation_check(fill, signal)`이 `None`. |
| T-S3 | 손절 없음의 실제 run(F1 N5에서 `EX`로), 목표가만 있는 진입 | `test_entry_check_is_absent_for_a_take_profit_only_entry_that_still_liquidates`(1). 롱 5배, `stop=None`, `take_profit=200.0`, `sizing_method="pct"`, `position_size_pct=0.2`, `risk_per_trade=None`. | `ENTRY_LIQUIDATION_CHECK` 0행. `TRADE` 한 행 `LIQUIDATION` 88.44, `r0` NULL. 통합 검사 여섯 통과. |
| T-S3b | 현물의 실제 run(F1 `Q3` no에서 `EX`로) | `test_entry_check_is_absent_for_a_spot_entry`(1). `market_type="spot"`, 신호 `MarketType.SPOT` 롱 1배 손절 85, 롱 봉. | `ENTRY_LIQUIDATION_CHECK` 0행. `TRADE` 한 행 `END_OF_DATA`, `liquidated=0`. 통합 검사 여섯 통과. |
| T-S4 | 보호되는 진입의 경계(S1 K, F1 K-L·K-S), half-even으로 청산가에 올라앉는 손절 | `test_entry_check_records_one_safe_row_for_a_kept_stop`(4: 롱 88.44, 숏 107.64, 롱 88.439999995, 숏 107.640000005). 양수 청산가에 첫 포지션 기록 전 funding 경계가 없는 fixture(진입 봉 02:00~03:00). | 검사 행 하나, `outcome='safe'`, `candidate_id` NULL, `liquidation_price` 88.44·107.64, `stop_price` 88.44·107.64(넷 모두 반올림 뒤 같은 값), 그 청산가가 `POSITION.liquidation_price`와 같음. `TRADE` `STOP_LOSS` 청산 88.44·107.64, R0 186.50519029·230.89005243·186.50519029·230.89005226. 통합 검사 여섯 통과. |
| T-S5 | 검사 대상 진입의 판단 번호 없음(F1 E3) | `test_entry_check_without_a_decision_is_an_invariant_error`(2: 손절 88.44, 손절 85). `_engine(...)`에 `engine.config = _config()`, `engine._cash = Decimal("10000")`을 두고 `_entry_fill`로 `engine._apply_fill(fill, decision_id=None, signal=signal, candidate_id=1)`. | `ValueError("an entry liquidation check requires its decision")`. `engine._sequence["entry_check"]`와 `["execution"]`이 0, 현금 10000, 포지션 없음. |
| T-S6 | 감소 체결, funding 청산, reversal 청산 다리(S1 N1) | 기존 `test_reversal_closes_then_enters_with_separate_once_only_costs_and_margin`, `test_funding_margin_exhaustion_liquidates_without_negative_cash` | 그대로 통과(V28). |
| T-A1 | 이슈 예시(S2 R, F1 US-L) | `test_entry_check_refuses_the_issue_70_long_example`(1). 롱 5배 손절 85. | `broker.fills`에 체결가 110, 수량 6.66666667의 진입 `Fill` 하나. `EXECUTION`·`TRADE` 0행. 검사 행 `(1, run, decision_id 1, candidate_id 1, checked_at = _BASE + 1h + 1ms, 'LONG', 5, '0.004', 110, 110, 88.44, 85, 'entry_rejected')`. `CANDIDATE_EVENT` `(1, ts = _BASE + 1h, 'issue-70-example', ["exposure_limit"], 'liquidation_before_stop', 'LONG', 6.66666667, 0, NULL)`. `PORTFOLIO_PNL.cash_balance`는 모두 10000. 통합 검사 여섯 통과, `missing_executions`와 `entry_check_failures`가 빈 목록. |
| T-A2 | 숏(F1 US-S) | `test_entry_check_refuses_the_mirrored_short`(1). 숏 5배 손절 115. | T-A1과 같은 모양. 체결가 90, 청산가 107.64, 손절 115, `would_be_qty` 6.66666667. |
| T-A3 | 손절 경계 바로 너머, 한 틱, half-even | `test_entry_check_refuses_a_stop_just_beyond_liquidation`(6: 롱 88.43, 숏 107.65, 롱 88.43999999, 숏 107.64000001, 롱 88.439999985, 숏 107.640000015) | 모두 거부. 기록된 `stop_price` 88.43·107.65·88.43999999·107.64000001·88.43999998·107.64000002, `would_be_qty` 8.64304235·13.07189542·8.65051902·13.08900522·8.65051902·13.08900520. T-S4와 함께 같은 값, 한 틱, half-even 반올림을 가른다. |
| T-A4 | reversal(S3) | `test_entry_check_refuses_a_reversal_entry_and_leaves_the_position_flat`(1) | `EXECUTION` 둘(롱 진입, `REVERSAL` 청산), `TRADE` 하나(`REVERSAL`). 검사 행 둘(`safe` 롱 1배 청산가 0.4 손절 50 `candidate_id` NULL, `entry_rejected` 숏 청산가 107.64 손절 115 `candidate_id` 2). 둘째 후보 `blocked_by='liquidation_before_stop'`, `would_be_qty` 6.65333333. 마지막 `PORTFOLIO_PNL.open_positions` 0. 통합 검사 여섯 통과. |
| T-A5 | 감사(S4, F2 A2·A3, F3 A4·A5, F4 A6) | `test_entry_check_audit_flags_tampered_refusal_evidence`(17). 바탕 run은 T-A1(거부), T-A4(reversal), T-A9의 한 run(거부 뒤 진입, `END_OF_DATA` 청산 있음) 가운데 하나이고, 그 run 뒤 `sink.connection`으로 변조하고 `commit`한 다음 `sink.audit(require_eval_decision=True)`. 앞선 `test_execution_lag_over_one_timeframe_fails_timestamp_integrity`가 쓰는 방식과 같다. 넣는 판단은 `signal_id` 1을 가리키고, 넣는 후보와 검사 행은 종목 `BTCUSDT`, 규칙 `issue-70-example`, 시각 판단 시각, 수량 6.66666667이며, 넣는 체결의 시각은 그 판단 시각 + 1ms다(다른 검사가 함께 실패하지 않게). T-A1 바탕: (a) 검사 행 삭제, (b) `enter` 판단 99와 그 `safe` 행 추가(실행 없음), (c) `exit` 판단 98과 차단 후보 98, 그 `entry_rejected` 행 추가, (d) `reverse` 판단 97과 차단 후보 97, `entry_rejected` 행만 추가(청산 다리 없음), (e) `reverse` 판단 96(`SHORT`)과 롱 `REVERSAL` 체결만 추가(진입 다리 기록 없음), (f) 후보 1의 `blocked_by`를 `exposure_limit`으로, (f2) 후보 42(`ETHUSDT`, 시각 2시간 뒤, 규칙 `unrelated`, 수량 NULL, 차단·미실현·롱)를 넣고 검사 행 1을 42로 옮긴 뒤 후보 1 삭제, (g) 검사 행 1의 `checked_at`을 판단 시각과 같게, (g2) 검사 행 1의 `checked_at`을 2시간 늦게, (d2) 판단 1에 롱 진입 체결 추가(거부와 진입 체결이 함께 있음). T-A4 바탕: (a2) `safe` 검사 행 1 삭제, (r1) `REVERSAL` 체결 2의 `position_side`를 `SHORT`로, (r2) 판단 2에 롱 `REVERSAL` 체결 하나 더, (r3) `REVERSAL` 체결 2의 `position_side`를 `BOTH`로, (n1) `safe` 검사 행 1(롱 손절 50)의 `stop_price`를 NULL로. T-A1 바탕 추가: (s2) `skip` 판단 94(`skip_reason='no_position'`, 판단 시각 `_BASE + 1h`)와 그 판단에 붙인 롱 진입 체결. T-A9 바탕: (s1) `skip` 판단 93(판단 시각 = `END_OF_DATA` 체결 시각 − 1ms)을 넣고 실제 `END_OF_DATA` 체결의 `decision_id`를 93으로 | (`evidence_complete`, `timestamp_order`, `missing_executions`, `entry_check_failures`, `unchecked_entry_executions`)가 (a) (거짓, 참, [1], [], []), (b) (거짓, 참, [99], [2], []), (c) (거짓, 참, [98], [2], []), (d) (거짓, 참, [97], [], []), (e) (거짓, 참, [96], [], []), (f) (거짓, 참, [], [1], []), (f2) (거짓, 참, [], [1], []), (g) (참, 거짓, [], [], [])이고 실패 목록에 `['entry_liquidation_check', 1]`, (g2) (참, 거짓, [], [], [])이고 실패 목록에 `['entry_check_lag', 1, 1, 7200001]`, (d2) (거짓, 참, [1], [1], []), (a2) (거짓, 참, [], [], [1]), (r1) (거짓, 참, [2], [], []), (r2) (거짓, 참, [2], [], []), (r3) (거짓, 참, [2], [], []), (n1) (거짓, 참, [], [1], []), (s2) (거짓, 참, [94], [], []), (s1) (거짓, 참, [93], [], []). 변조 전의 세 바탕 run은 (참, 참, [], [], [])이다. 목록은 정확히 같아야 한다(`evidence_complete`만으로는 M7a를 못 잡는다, V29, V37, V39). |
| T-A6 | 비용 있는 거부(수수료 누수) | `test_entry_check_refusal_with_costs_charges_nothing`(1). T-A1과 같고 비용 있음. | 버려진 `Fill`은 체결가 110.055, 수수료 0.36685, 슬리피지 0.36666667. 검사 행 `(…, 'LONG', 5, '0.004', 110, 110.055, 88.48422, 85, 'entry_rejected')`. `PORTFOLIO_PNL.cash_balance`는 모두 10000. 통합 검사 여섯 통과. |
| T-A7 | 비용 있는 reversal 거부 | `test_entry_check_refused_reversal_with_costs_charges_only_the_close`(1). T-A4와 같고 비용 있음. | `EXECUTION` 둘: 진입(기준가 100, 체결가 100.05, 수수료 0.10005, 슬리피지 0.1), `REVERSAL`(기준가 90, 체결가 89.991, 수수료 0.089991, 슬리피지 0.018). `TRADE` `total_fee` 0.190041, `slippage` 0.118, `gross_pnl` −20, `net_pnl` −20.308041. 검사 행 둘째 `(…, 'SHORT', 5, '0.004', 90, 89.955, 107.58618, 115, 'entry_rejected', candidate 2)`, 후보 2 `would_be_qty` 6.65312797. 마지막 현금 9979.691959. 버려진 숏의 수수료 0.29924106과 슬리피지 0.29939076은 어디에도 없다. 통합 검사 여섯 통과. |
| T-A8 | 기준가와 체결가가 다른 거부(D3), 정책이 통과시킨 계획 | `test_entry_check_refuses_a_managed_plan_at_the_fill_price_not_the_reference`(1). `_ManagedLiquidationStrategy`, `money_management={"mode": "manual", "leverage": 5}`, `futures_entry_slippage_rate` 0.0005, manual 봉. | `DECISION.stop_price` 80.42000000000002(float). 검사 행 `(…, 'LONG', 5, '0.004', 100, 100.05, 80.4402, 80.42, 'entry_rejected', candidate 1)`. 후보 `trigger_rule` `issue-70-managed`, `would_be_qty` 5.10725230. `EXECUTION`·`TRADE` 0행. 판단 가격 100 기준 청산가 80.40은 손절 80.42보다 아래라 계획 검사로는 통과하는 경우임을 주석으로 적는다. 통합 검사 여섯 통과. |
| T-A9 | 거부 뒤 유효한 진입, 두 run 비교 | `test_entry_check_refusal_then_valid_entry_is_deterministic`(1). 순서 시험 봉과 신호로 `tmp_path / "first"`, `tmp_path / "second"`에서 각각 새 엔진·새 브로커로 두 번 돌린다. | 두 run의 `evidence_hash`가 같다. 각 run: 검사 행 `(1, decision 1, candidate 1, 'entry_rejected', 손절 85, 청산가 88.44)`, `(2, decision 2, NULL, 'safe', 손절 50, 청산가 0.44)`. `EXECUTION` `(1, decision 2, 'bt-order-00000002', 진입)`, `(2, NULL, 'bt-order-00000003', END_OF_DATA)`, `bt-order-00000001`은 없다. 후보 1 blocked, 후보 2 `realized=1`, `linked_trade_id` 1. `CANDIDATE_EVENT`의 번호는 정확히 {1, 2}이고 엔진의 `_sequence["candidate"]`는 2다(거부가 판단의 번호를 다시 쓰고 새 번호를 만들지 않는다). 두 번째 판단까지 현금 10000. 통합 검사 여섯 통과. |
| T-A10 | 체결가가 청산가에 닿은 진입(D9, F1 UF-L·UF-S, F-L·F-S) | `test_entry_check_refuses_a_fill_at_or_beyond_its_liquidation_price`(6: 롱 300·250·249배, 숏 300·250·249배). gap 봉, 롱 손절 85, 숏 손절 115. | 300배: 거부, 청산가 80.05333333·119.92. 250배: 거부, 청산가 80·120(체결가와 같음). 249배: `safe`, 청산가 79.99871486·120.00192771, `TRADE` `STOP_LOSS`(다음 봉 시가 80·120에서), 순손익 0. 거부 넷 모두 `stop_price`가 손절 규칙은 만족한다(85 ≥ 청산가, 115 ≤ 청산가). |
| T-A11 | 0으로 반올림되는 손절(D12) | `test_entry_check_refuses_and_records_a_stop_that_quantizes_to_zero`(1). 롱 5배 손절 `0.000000004`. | 거부. 검사 행 `stop_price` 0, 청산가 88.44, 체결가 110. 후보 `would_be_qty` 1.00000000. 통합 검사 여섯 통과(HEAD는 88.44에서 `LIQUIDATION`, R0 110, V27). |
| T-A12 | 정확한 mmr(D11) | `test_entry_check_records_an_exact_maintenance_margin_rate`(1). 롱 5배 손절 85, `cost_values`에 `maintenance_margin_rate` `Decimal("0.99999999999999999")`. | 거부. 검사 행 `maintenance_margin_rate` `'0.99999999999999999'`, 청산가 198, 체결가 110. `Decimal(행의 문자열)`이 설정값과 같다. 통합 검사 여섯 통과(HEAD는 198에서 이익 난 `LIQUIDATION`, V22). |
| T-A13 | 거부할 진입의 후보 없음(F1 E4) | `test_entry_check_refusal_without_its_candidate_is_an_invariant_error`(1). T-S5와 같은 준비, 손절 85, `decision_id=1`, `candidate_id=None`. | `RuntimeError("a refused entry requires the candidate its decision opened")`. 순번 0, 현금 10000, 포지션 없음. |
| T-A14 | funding 경계에 닫히는 봉의 거부 | `test_entry_check_refusal_at_a_funding_boundary_charges_no_funding`(1). `_liquidation_probe_candles(LONG, flat_before=5)`, 신호 `_BASE + 5h`에서 롱 5배 손절 85, `funding_fallback_rate` 0.001, `end=_BASE + 9h`. | 진입 봉 07:00~08:00에서 거부. `FUNDING_SETTLEMENT` 0행, `TRADE` 0행, 현금 모두 10000. 통합 검사 여섯 통과(HEAD는 08:00에 −0.73333333 정산 뒤 `LIQUIDATION`, V31). |
| T-A15 | 손절과 청산가가 모두 0으로 반올림되는 1배 롱(D12, F1 K-L의 같은 값) | `test_entry_check_keeps_a_one_x_long_whose_stop_and_liquidation_round_to_zero`(1). 롱 1배 손절 `0.000000004`, `maintenance_margin_rate` 0, 롱 봉. | 검사 행 `(…, 'LONG', 1, '0', 110, 110, 수량 1, 청산가 0, 손절 0, 'safe')`. `TRADE` `END_OF_DATA` 청산 87.5, R0 110으로 HEAD와 같다. 청산가 0이라 `POSITION.liquidation_price`는 NULL이다(T-S4의 같음 단언은 적용하지 않는다). 통합 검사 여섯 통과. |
| T-A16 | 상한을 넘는 숏 손절의 거부(D14) | `test_entry_check_refuses_and_records_a_stop_beyond_the_evidence_integer_range`(1). `_flat_candles()`, 숏 1배 손절 `100000000000.0`, `sizing_method="pct"`, `position_size_pct=0.001`, `risk_per_trade=None`. | 거부. 검사 행 `(…, 'SHORT', 1, '0.004', 100, 100, 수량 0.1, 청산가 199.6, 손절 NULL, 'entry_rejected', candidate 1)`, 후보 `would_be_qty` 0.1. `DECISION.stop_price` 1e11(REAL). 통합 검사 여섯 통과. HEAD는 같은 입력으로 `END_OF_DATA`, R0 9999999990, 통합 검사 통과(V34). |
| T-A17 | 상한을 넘는 롱 손절의 `safe` 기록(D14) | `test_entry_check_records_a_safe_stop_beyond_the_evidence_integer_range`(1). 롱 봉, `_liquidation_probe({0: (150000000000.0, None, 5)}, price=200000000000.0)`, `sizing_method="pct"`, `position_size_pct=0.2`, `risk_per_trade=None`. | 검사 행 `(…, 'LONG', 5, '0.004', 110, 110, 수량 0.00000001, 청산가 88.44, 손절 NULL, 'safe')`. `TRADE` `STOP_LOSS`, R0 1499.9999989로 HEAD와 같다. 통합 검사 여섯 통과. |
| T-D1 | 스키마의 막음(5.3 F3 아래 목록, D10~D14) | `services/backtest-service/tests/test_evidence_schema.py` `test_entry_liquidation_check_constraints`(17). `evidence_db`와 `_insert_run`에 판단·후보 행을 더한 뒤 한 행씩 넣는다. 사례: (h) 같은 판단의 두 번째 행, (i) 후보 없는 `entry_rejected`, (j) 없는 후보 555를 가리키는 `entry_rejected`, (k) mmr `'0.0040'`, (l) mmr `'1'`, (m) 손절 0인 롱 `entry_rejected`, (n) mmr `'0.99999999999999999'`인 `safe`, (o) 손절이 청산가 아래인 롱 `safe`, (p) 체결가가 청산가와 같은 롱 `safe`, (q) 다른 판단의 `entry_rejected`가 이미 쓰인 후보를 가리킴, (s) mmr `'0.004\x00junk'`, (t) 손절 NULL인 롱 `safe`(청산가 88.44, 체결가 110), (u) 손절 NULL인 숏 `safe`(청산가 107.64, 체결가 90), (v) 손절·청산가 모두 NULL인 숏 `safe`, (w) 청산가 NULL인 롱 `safe`, (x) 청산가 NULL, 손절 115인 숏 `safe`, (y) 둘 다 NULL인 롱 `safe` | (h) `IntegrityError` UNIQUE, (i) `IntegrityError` CHECK, (j) `IntegrityError` FOREIGN KEY, (k)·(l) `IntegrityError` CHECK, (m)·(n) 들어간다, (o)·(p) `IntegrityError` CHECK, (q) `IntegrityError` UNIQUE, (s) `IntegrityError` CHECK, (t)·(v)·(x) 들어간다, (u)·(w)·(y) `IntegrityError` CHECK(V38). |
| T-D2 | 정준 문자열(D11) | `test_evidence_schema.py` `test_canonical_decimal_text_is_exact`(1) | `Decimal("0.004")`과 `Decimal("0.0040")`은 `"0.004"`, `Decimal("0.99999999999999999")`는 `"0.99999999999999999"`, `Decimal("0")`은 `"0"`. float이면 `TypeError`. |

### 10.2 기존 시험과 고정 값에 대한 영향

| 시험 | 영향 | 이유 |
|---|---|---|
| `tests/test_engine_and_harness.py::test_hashed_evidence_content_is_pinned_to_its_schema_version` | 새 `"1.12.0"` 항목 | D6, 7.5. V28의 plugin 실행에서도 실패했다. |
| `tests/test_engine_and_harness.py::test_previous_evidence_schema_hashes_remain_pinned` | 변화 없음 | 이 시험은 `1.6.0`~`1.9.0`만 단언한다. 이 변경은 어떤 기존 항목도 고치지 않는다(`1.10.0`, `1.11.0` 포함). |
| `tests/test_evidence_schema.py::test_schema_creates_14_basic_and_7_extension_strict_tables` | 이름과 수(15)와 판 문자열 | 8절 |
| `tests/test_evidence_schema.py::test_declared_column_order_matches_database_design` | `EXPECTED_COLUMNS` 항목 추가 | 시제품은 이 시험 모듈의 목록을 바꾸지 않아 통과했지만 실제 변경에서는 항목이 필요하다. |
| `tests/test_engine_and_harness.py::test_execution_lag_over_one_timeframe_fails_timestamp_integrity` | 결과 불변 | 변조된 run에서 `entry_check_failures`에도 `safe` 행이 올라오지만 시험은 `timestamp_order`만 단언한다(V28). 올바른 탐지다. |
| 그 밖의 기본 시험 층 전부(`pytest services -q`가 고르는 것) | 결과 불변 | V11, V28, V36(2차 설계에서도 감사 216번 모두 HEAD와 같은 결과, 거부 0건, 검사 행 없는 검사 대상 진입 0건, web-api 150건 통과). |
| `tests/test_integration_postgres_adapters.py::test_measured_funding_exhaustion_liquidates_a_natural_real_data_position` | 진입 거부로 실패하므로 8절의 fixture 변경 | V15. 39배 롱 손절 0.01배. 바꾼 뒤에는 손절이 없어 검사가 돌지 않고 거래 경로는 HEAD와 같을 것으로 본다. 다만 pct 20% 사이징은 위험 기반 사이징보다 처음 명목을 롱 약 20배(위험 기반은 손절 거리 0.99배라 명목 약 101), 숏 약 180배(거리 9배라 약 11)로 키운다. funding 정산 대 증거금 비율은 수량과 무관하지만 8자리 반올림이 경계를 옮길 수 있으므로, 405번 정산과 정산 시각 같은 단언은 승인된 실행으로 확인한다. |
| `tests/test_integration_postgres_adapters.py::test_negative_measured_funding_debits_a_high_leverage_short` | 같음 | 39배 숏 손절 10배. |
| `tests/test_integration_postgres_adapters.py::test_real_data_matrix_reversal_closes_before_opposite_entry` | 같음 | 3배 양방향. |
| `tests/test_acceptance_e2e.py::test_d1_measured_funding_exhaustion_liquidates_once` | 같음(`funding_run`) | 39배 롱. |
| `tests/test_acceptance_e2e.py::test_d2_reversal_closes_before_the_opposite_entry` | 같음(`reversal_run`) | 3배 양방향. |
| 데이터베이스 층의 나머지(Vessel, route probe) | 결과 불변으로 본다 | 1배다. 1배 롱의 청산가는 체결가의 0.004배라 손절(0.5배)이 늘 위에 있다. 1배 숏의 청산가는 체결가의 1.996배라, 손절 1.5배가 넘으려면 다음 봉 시가가 판단 종가보다 약 25% 낮아야 한다. 이 판정은 정적 계산이다. |

데이터베이스 층 다섯 건은 저장소 루트 `pytest services -q`에 들어가지 않는다(`services/backtest-service/pyproject.toml`의 `-m "not integration and not acceptance"`). 사용자가 승인한 대로 PR 전에 이 다섯 건만 Q7로 돌리고, 남은 run 식별자를 QA 기록과 `worker_done` 보고에 적는다. 결과가 이 표와 다르면 2단계로 돌아온다.

### 10.3 인수 시험(7단계)용 파괴

| # | 파괴 | 잡아야 하는 시험 |
|---|---|---|
| M1 | 검사 삭제(`_entry_liquidation_check`가 항상 `None`) | T-A1~T-A4(거래가 생긴다), T-S4(행 없음), T-A6~T-A14. |
| M2 | 손절 규칙 방향 뒤집기(`>=`를 `<=`로, `<=`를 `>=`로) | T-S1a. run 시험에서는 DDL의 `CHECK`가 기록을 거부해 `IntegrityError`가 난다(T-A1, T-S4). |
| M3 | 손절 규칙의 같은 값 빼기(`>=`를 `>`로) | T-S1a의 같은 값, T-S4(`IntegrityError`, V29). |
| M4 | 검사 행 기록 제거 | T-A1(감사 `missing_executions == [1]`), T-S4(행 없음). |
| M5 | 차단 후보 기록 제거 | T-A1(검사 행의 외래키로 `IntegrityError`), T-A4. |
| M6 | 감사 예외 제거(`entry_rejected` 행이 진입 다리를 대신하지 못함) | T-A1(`missing_executions == [1]`), T-A2~T-A4. |
| M7a | `MISSING_EXECUTIONS_SQL`의 `outcome` 조건 삭제 | T-A5 (b)(99가 빠진다, V29). |
| M7b | `MISSING_EXECUTIONS_SQL`의 `decision_id` 조건 삭제 | T-A5 (b), (e). |
| M8 | 검토 전 쿼리(실행 하나라도 있으면 통과, 거부 행이면 면제)로 되돌림 | T-A5 (c), (d), (e). |
| M9 | 청산가를 `fill.reference_price`로 계산 | T-A8(`safe`가 되고 거래가 생긴다). T-A1~T-A3은 슬리피지 0이라 잡지 못한다(V32). |
| M10 | 체결가 규칙 삭제 | T-S1b, T-A10(300배·250배에서 `IntegrityError`). |
| M11 | 체결가 규칙의 같은 값 허용(`>`를 `>=`로) | T-S1b의 같은 값, T-A10 250배. |
| M12 | 기록 순서 바꾸기(검사 행을 후보보다 먼저) | T-A1(외래키 `IntegrityError`). |
| M13 | 거부 전에 진입 수수료를 현금에서 빼기 | T-A6(현금 10000이 아니다). |
| M14 | 후보 없는 거부를 예외 대신 건너뛰기 | T-A13. |
| M15 | `TIMESTAMP_ORDER_AUDIT_SQL`의 검사 행 부분이나 `ENTRY_CHECK_LAG_SQL` 삭제 | T-A5 (g), (g2). |
| M16 | `evidence_complete`에서 `entry_check_failures` 빼기 | T-A5 (f)(`evidence_complete`가 참이 된다). |
| M17 | `MISSING_EXECUTIONS_SQL`의 청산 다리 방향 조건 삭제 | T-A5 (r1)(V37). |
| M18 | `MISSING_EXECUTIONS_SQL`의 청산 다리 수 조건 삭제 | T-A5 (r2)(V37). |
| M19 | `ENTRY_CHECK_FAILURES_SQL`의 후보 일치 조건(수량, 종목, 규칙 이름, 시각) 삭제 | T-A5 (f2)(V37). |
| M20 | `UNCHECKED_ENTRY_EXECUTIONS_SQL` 삭제나 `evidence_complete`에서 그 목록 빼기 | T-A5 (a2)(V37). |
| M21 | 상한을 넘는 값도 NULL 대신 그대로 기록 | T-A16, T-A17(`OverflowError`, V34). |
| M22 | DDL에서 NUL 검사(`length(CAST(... AS BLOB))`) 삭제 | T-D1 (s). |
| M23 | `reverse` 청산 다리의 방향 조건을 정확한 반대 대신 `x.position_side <> d.intended_side`로 | T-A5 (r3)(V39). |
| M24 | `MISSING_EXECUTIONS_SQL`에 `WHERE d.action <> 'skip'`을 되돌림 | T-A5 (s1), (s2)(V39). |
| M25 | `ENTRY_CHECK_FAILURES_SQL`에서 NULL 손절 규칙 한 줄 삭제 | T-A5 (n1)(V39). |

OBJECTIVE의 세 파괴(새 검사 삭제, 비교 방향 뒤집기, Evidence 기록 제거)는 M1, M2, M4다.

## 11. 검증 명령과 기대 출력

| # | 명령(저장소 루트, 따로 적은 경우 제외) | 기대 출력 |
|---|---|---|
| Q1 | `.venv/bin/python -m pytest services/backtest-service/tests/test_engine_and_harness.py -q -k entry_check` | 69 passed, exit 0. T-S1a 6, T-S1b 6, T-S1c 1, T-S2 5, T-S3 1, T-S3b 1, T-S4 4, T-S5 2(T-S 합 26), T-A1 1, T-A2 1, T-A3 6, T-A4 1, T-A5 17, T-A6 1, T-A7 1, T-A8 1, T-A9 1, T-A10 6, T-A11 1, T-A12 1, T-A13 1, T-A14 1, T-A15 1, T-A16 1, T-A17 1(T-A 합 43). HEAD의 이 파일에 `entry_check`가 이름에 든 시험은 없다(확인함). |
| Q1b | `.venv/bin/python -m pytest services/backtest-service/tests/test_evidence_schema.py -q -k "entry_liquidation_check or canonical_decimal_text"` | 18 passed(T-D1 17, T-D2 1), exit 0. |
| Q2 | `.venv/bin/python -m pytest services -q`(개발 DB 127.0.0.1:55432 켠 상태) | exit 0. passed가 변경 전보다 87 많다(69 + 18, 이름을 바꾼 스키마 시험은 수에 변화가 없다). |
| Q3 | `cd services/backtest-service && ../../.venv/bin/mypy` | `Success: no issues found in 43 source files`(새 파일 없음). |
| Q4 | `.venv/bin/ruff check services` | `All checks passed!` |
| Q5 | `.venv/bin/ruff format --check services` | exit 0 |
| Q6 | `git diff --stat HEAD -- services/core-lib services/trading-plugins services/web-api apps` | 출력 없음. |
| Q7 | `cd services/backtest-service && ../../.venv/bin/python -m pytest -q -m "integration or acceptance" -k "test_measured_funding_exhaustion_liquidates_a_natural_real_data_position or test_negative_measured_funding_debits_a_high_leverage_short or test_real_data_matrix_reversal_closes_before_opposite_entry or test_d1_measured_funding_exhaustion_liquidates_once or test_d2_reversal_closes_before_the_opposite_entry"`(승인된 다섯 건만) | 5 passed. 남은 카탈로그 행의 run 식별자를 기록한다. |

## 12. 닫는 조건

- 10.1의 시험이 모두 있고 통과한다. 이슈 예시(T-A1), 숏(T-A2), 손절의 같은 값(T-S4)과 한 틱·0.01 너머(T-A3), 체결가의 같은 값(T-A10 250배)의 경계 시험이 있다.
- Evidence에 `ENTRY_LIQUIDATION_CHECK` 행이 7절의 이름과 값으로 남고, 거부면 그 행이 가리키는 `CANDIDATE_EVENT.blocked_by='liquidation_before_stop'`도 남는다.
- 감사가 `skip`을 포함한 모든 판단의 다리별·정확한 방향 규칙, 검사 행 일관성(후보 일치와 NULL 손절 규칙 포함), 검사 행 시각, 역방향 완성도를 본다(T-A5).
- 상한을 넘는 손절이나 청산가가 있어도 검사 행 기록이 run을 멈추지 않는다(T-A16, T-A17).
- `EVIDENCE_SCHEMA_VERSION`이 `1.12.0`이고 고정 해시 표에 새 항목이 있으며 기존 항목은 그대로다.
- 11절의 Q1~Q6이 기대대로다. 10.2의 기존 시험 변화가 표와 같고, 다르면 2단계로 돌아온다.
- 승인된 데이터베이스 층 다섯 건(Q7)이 통과하고 남은 run 식별자가 QA 기록과 `worker_done` 보고에 있다.
- 7단계에서 10.3의 파괴가 표대로 잡히고 모두 되돌려진다.

## 부록 B. 안 B 비교 기록(구현하지 않음)

이 부록은 검토 전 설계의 안 B를 비교 기록으로 남긴다. 검토 결과를 반영하지 않았다. 안 B를 다시 고른다면 D9~D15, 7.2의 TEXT mmr과 `stop_price >= 0`·NULL, 다리별 감사, 역방향 완성도를 같은 방식으로 다시 설계해야 한다. 4.3의 데이터베이스 층 주장(통과)은 근거가 없다고 정정되었다.

**S5(검토 전). 손절을 청산가로 당긴다.**

```mermaid
sequenceDiagram
    participant SO as Engine.step_open (existing)
    participant AF as Engine._apply_fill (changed, B)
    participant CK as Engine._entry_liquidation_check (new)
    participant PL as _stop_pulled_to_liquidation (new, B)
    participant RC as Engine._record_entry_liquidation_check (new)
    participant EV as BacktestEvidenceSink.record (existing)
    participant PB as PositionBook.apply (existing)
    participant RT as matcher.resolve_triggers (existing)

    SO->>AF: _apply_fill with opening futures fill
    AF->>CK: fill, signal
    CK-->>AF: check, stop not kept (U)
    AF->>PL: check
    alt liq not strictly on the loss side of min or max of price and reference_price (E2)
        PL-->>AF: ValueError entry liquidation price leaves no stop on the loss side of the fill
        AF-->>SO: ValueError, nothing recorded, run fails
    else room for the stop (P)
        PL-->>AF: adjusted stop equal to liquidation price
        AF->>RC: outcome stop_pulled with adjusted_stop_price
        RC->>EV: ENTRY_LIQUIDATION_CHECK row
        AF->>AF: projected_entry_cash unchanged
        AF->>EV: EXECUTION row unchanged
        AF->>PB: apply unchanged
        AF->>AF: r0 from reference_price and adjusted stop, _stop_price is adjusted stop
        AF-->>SO: None
        SO->>RT: later bars, stop_price equals liquidation_level
        RT-->>SO: STOP_LOSS label when both are touched, invalid_stop is false
    end
```

**pseudo code(검토 전).**

```python
def _stop_pulled_to_liquidation(check: _EntryLiquidationCheck) -> Decimal:
    """Return the liquidation price as the stop when it still lies on the loss side of the entry."""
    adjusted = check.liquidation_price
    if check.side is PositionSide.LONG:
        room = adjusted < min(check.fill_price, check.reference_price)
    else:
        room = adjusted > max(check.fill_price, check.reference_price)
    if not room:
        raise ValueError("entry liquidation price leaves no stop on the loss side of the fill")
    return adjusted

# Engine._apply_fill: pulled_stop = _stop_pulled_to_liquidation(check) when the stop is not kept,
# record outcome "stop_pulled" with adjusted_stop_price, then the existing entry path with
# stop = pulled_stop and r0 = quantize_amount(abs(fill.reference_price - stop) * fill.quantity).
```

**DDL(검토 전, 검토 전 A의 DDL에서 결과 부분만 바꿈).**

```sql
    outcome TEXT NOT NULL CHECK (outcome IN ('safe', 'stop_pulled')),
    adjusted_stop_price INTEGER CHECK (adjusted_stop_price > 0),
    CHECK ((outcome = 'stop_pulled') = (adjusted_stop_price IS NOT NULL)),
    CHECK (adjusted_stop_price IS NULL OR adjusted_stop_price = liquidation_price),
```

**시험과 파괴(검토 전).** T-B1 이슈 예시(`STOP_LOSS` 88.44, R0 143.73333341, `r_multiple` −1.0), T-B2 숏(107.64, R0 117.60000006), T-B3 0.01 너머(R0 186.34399307·230.58823521), T-B4 300배 손절 자리 없음(`ValueError`). 파괴 MB1 R0를 원래 손절로, MB2 조정 손절을 `_stop_price`에 넣지 않음, MB3 자리 검사 제거. 검토는 이 기록에 숏의 자리 없음, 자리 없음의 같은 값, reversal 전체 run의 시험이 없음을 지적했다. 안 B를 구현하지 않으므로 더하지 않는다(N16).

## 설계 검토(Codex gpt-6.2-sol, xhigh) 결과와 처리

검토 입력은 HEAD `95a8533`의 이 문서였고, 검토 결과는 `<S>/codex/design_review.out`의 마지막 답이다. Blocking 7건, Non-blocking 12건이다. **Blocking 7건은 모두 사실로 확인되어 받아들였고 모두 이 문서에서 해결했다. 거부한 Blocking은 없다.** Non-blocking 12건 중 11건은 받아들였고, 1건(R15)은 일부만 받아들였다. 검토는 나머지 V1~V20 주장(V5, V6, V9, V13, V16, V19 포함)이 코드와 맞는다고 확인했고, V11의 542행과 V20의 mypy 결과를 따로 재현했다.

**내가 틀린 주장.** 아래는 모두 이 문서의 작성자인 내 주장이었고, 각 행의 "확인 결과"가 맞는 사실이다: D4만으로 결과를 정한 판단식과 4.3의 "손절 자리가 없으면 거부한다"(R7), 검토 전 감사 예외(R1), 후보가 없으면 건너뛰는 분기(R2), REAL mmr 열(R3), `stop_price > 0` 검사(R4), M7을 잡는다고 한 T-A5(R5), 체결가 규칙을 증명한다고 본 슬리피지 0 시험(R6), 선택·승인이 아직 남았다는 서술(R8), 5.1의 위치 인자 서명(R9), D1·V3·V4·S1의 "아무것도 바뀌지 않았다"와 funding 경계 범위(R10), V7·D2의 보장 서술과 "현물은 청산이 없다"(R11), V12·V14의 시제품·해시 서술(R12), V15를 넘어선 10.2의 결과 예측과 안 B의 통과 주장(R13), "이후 주문 번호가 하나 밀린다"(R14).

| # | 지적 요약 | 구분 | 확인 결과 | 문서에서 바뀐 곳 |
|---|---|---|---|---|
| R1 | 감사 예외가 `exit` 판단의 거부 행, 청산 다리 없는 `reverse`, 진입 체결과 거부 행이 모두 없는 `reverse`를 통과시킨다. 다리별 기대 기록과 `checked_at` 대 판단 시각 검사가 없다. | Blocking | 수용. `<S>/probe/audit_probe.py`에서 검토 전 쿼리(M8)가 (c) `missing_executions` 빈 목록, (d)·(e) `evidence_complete` 참을 냈다(V29). 기존 시각 감사는 체결만 본다(`evidence_schema.py` `TIMESTAMP_ORDER_AUDIT_SQL`). | D13, 5.2 S4, 5.3 F2·F3, 6.4, 7.4(`MISSING_EXECUTIONS_SQL`, `ENTRY_CHECK_FAILURES_SQL`, 시각 union, `ENTRY_CHECK_LAG_SQL`), T-A5 (c)~(g2), 10.3 M7a·M7b·M8·M15·M16, 8절, V13 |
| R2 | 거부가 후보 없이 완료로 표시될 수 있다. `None` 분기가 후보를 조용히 버리고, 두 `record` 호출은 따로 commit되며, 스키마는 거부와 후보의 연결을 증명하지 못하고, 시각으로 잇는 것은 믿을 수 없다. | Blocking | 수용. `engine.py` `_handle_signal`이 진입 보류 주문마다 새 번호를 주고(V24), `evidence_sink.py` `record`가 행마다 commit하며, `CANDIDATE_EVENT`에 판단 열이 없다(V25). 검토 전 6.2는 `None`이면 아무것도 쓰지 않고 검사 행만 남겼다. | D10(`candidate_id` 열, 외래키, `UNIQUE`, `CHECK`, 후보 먼저 기록, `None`이면 `RuntimeError`), 5.1, 5.2 S2, 5.3 F1 E4, 6.2, 7.1, 7.2, T-A13, T-D1 (h)(i)(j), M5·M12·M14 |
| R3 | REAL mmr 열이 Engine이 받는 값을 되살리지 못하고 `< 1.0` 검사가 유효한 거부를 멈춘다. | Blocking | 수용. `float(Decimal("0.99999999999999999")) == 1.0`, 비용 모형과 Engine 검증 통과(V26). 고친 시제품에서 TEXT 열로 거부가 기록되었다(`scen.py A mmr`). | D11, 6.1, 6.3 `canonical_decimal_text`, 7.1, 7.2, 7.6, T-A12, T-D1 (k)(l)(n), T-D2 |
| R4 | 받아들여진 양수 손절이 0으로 반올림되어 `CHECK (stop_price > 0)`에서 거부 기록 전에 run이 멈춘다. | Blocking | 수용. `to_decimal(0.000000004, quantizer=quantize_price)`가 0이고 HEAD는 그 진입을 연다(V27). 고친 시제품은 `stop_price` 0으로 거부를 기록했다. | D12, 7.1, 7.2, 7.6(열마다 거부가 멈추지 않는 이유), T-A11, T-D1 (m) |
| R5 | T-A5가 M7의 `outcome` 조건 삭제를 잡지 못한다. 실행 없는 판단의 `safe` 행 사례가 필요하다. | Blocking | 수용. 검토 전 T-A5의 두 상태에서 그 조건을 지워도 결과가 같다. 고친 쿼리에서 `outcome` 조건을 지우면 (b)의 99가 빠지고, `evidence_complete`는 `entry_check_failures` 때문에 여전히 거짓이라 목록을 정확히 단언해야 한다(V29). | T-A5 (b)와 "목록은 정확히 같아야 한다", M7a·M7b |
| R6 | 새 시험이 모두 슬리피지 0이라 `fill.price`를 `fill.reference_price`로 바꾸는 파괴를 구별하지 못한다. 정책이 계획을 통과시키고 Engine이 체결을 거부하는 managed 사례가 필요하다(5배 롱, 시가 100, 체결 100.05, 손절 80.42). | Blocking | 수용. 수치 확인: 기준가 청산가 80.40, 체결가 청산가 80.4402. 배포된 정책 중 Turtle·signal-exit-atr는 leverage를 명목에서 정해 5배에서 손절이 청산가 근처에 올 수 없으므로(V6), 계획 검사가 없는 manual(leverage 5)을 썼다. 파괴 M9는 이슈 예시에서 살아남고 manual 사례에서 잡힌다(V32). | D3, T-A8, T-A6·T-A7(비용 있음), M9, V32 |
| R7 | 판단식이 이미 청산 대상인 진입을 `safe`로 표시한다(판단 100, 손절 85, 체결 80, 300배, 청산가 80.05333333). 체결가가 청산가에 닿거나 넘을 때의 결과와 같은 값을 정해야 하고, DDL이 D4를 전체 결과 규칙으로 고정했다. | Blocking | 수용. HEAD에서 재현(V22): 300배·250배 모두 진입하고 다음 봉 시가 80에서 `STOP_LOSS`. 체결가 규칙(D9)을 더하고 같은 값은 `liquidation.is_triggered`와 같이 거부로 정했다. 250배에서 청산가가 체결가와 정확히 같다. | P4, D9, 4.2·4.3, 5.1, 5.3 F1(UF-L·UF-S), 6.1 `_fill_clears_liquidation`, 7.2 `CHECK`, T-S1b, T-A10, T-D1 (p), M10·M11 |
| R8 | 선택과 승인 기록이 낡았다(머리말, 4.3, 10.2, 12절). | Non-blocking | 수용. `.claude/OBJECTIVE.md`의 Decision 줄에 안 A와 다섯 건 승인이 있다. | 머리말, 선택 기록, 4.3, 4.4, 10.2 끝 단락, 12절, Q7 |
| R9 | 5.1의 기존 서명이 틀렸다(`_apply_fill`, `liquidation.price`, `match`, `resolve_triggers`, `PositionBook.apply`·`apply_funding`, `audit`의 키워드 전용 인자, 새 기록기의 키워드 인자, `stop_is_kept`가 property). | Non-blocking | 수용. 각 정의를 읽어 확인했다. | 5.1(범례에 `*` 설명, 모든 서명), 6.1·6.2 |
| R10 | V3·V4·D1·S1이 체결 계산과 적용을 섞었다. 검사 시점에는 브로커 순번, `SIGNAL`·`DECISION`, 시가 경계 funding, reversal 청산 다리가 이미 지나갔고, 체결가는 부호 있는 슬리피지를 수량으로 나눠 더한다. funding 경계는 닫는 시각을 포함한다. | Non-blocking | 수용. `matcher.py` `match`·`_execution_price`, `broker.py` `submit`, `engine.py` `step_open`, `funding.py` `boundaries_between`("`(start, end]`")으로 확인. | V3, V4, D1, 5.2 S1, 5.4 |
| R11 | V7·D2가 보장을 과장했다. 같은 값은 사유 이름만 정하고, 가격은 기준가에 슬리피지·수수료가 더해진다. 현물도 `resolve_triggers`가 청산 수준을 다시 계산해 `LIQUIDATION`이 난다. | Non-blocking | 수용. 현물 5배 롱에서 `POSITION.liquidation_price` NULL인 채 88.52844 `LIQUIDATION`을 재현했다(V23). 안 A 이전 동작이다. | V7, V17, V23, D2, D4, N10, T-S3b |
| R12 | V12·V14가 시제품과 해시 시험의 증명 범위를 과장했다. | Non-blocking | 수용. `proto_plugin.py`는 판과 감사를 바꾸지 않았다. 빈 테이블도 구분자를 더하고, 열은 행이 있을 때만 바이트를 바꾸며, 판 문자열이 따로 모든 해시를 바꾼다. 과거 고정 시험은 1.6.0~1.9.0만 단언한다. | V12, V14, V28, 10.2 |
| R13 | V15는 판단 가격의 비율을 세웠을 뿐인데 10.2가 체결 시점 결과(다섯 실패, 1배 무영향, 안 B 통과)를 예측했다. 안 B는 405번째 정산 전에 끝날 수 있다. 인수 fixture는 `run_backtest`로 쓴다. | Non-blocking | 수용. `test_integration_postgres_adapters.py`의 `(405, 405)` 단언과 `test_acceptance_e2e.py`의 `run_backtest` 호출을 확인했다. | V15, 4.3 데이터베이스 층 행, 10.2(예측과 확인 대상 구분, 1배의 정적 근거), 부록 B 머리말 |
| R14 | 백테스트 브로커는 모의 체결을 버려도 회계가 맞지만, HEAD도 같은 번호를 소비하므로 "뒤 번호가 하나 밀린다"는 틀렸다. 버리는 것을 모의 체결이라 부르고 그 브로커의 동작 방식에 묶어야 한다. | Non-blocking | 수용. `broker.py` `submit`의 순번과 열린 목록, `runner.py`의 run별 브로커를 확인했고, 순서 실행에서 `EXECUTION.order_id`가 `bt-order-00000002`부터임을 보았다(V21, V32). | V21, D7, 4.3 Evidence·이중 계산 행, 5.2 S2 Note, T-A9, N8, N15 |
| R15 | 그린 분기 여럿이 도우미 수준 시험뿐이거나 직접 시험이 없다(S1 계속 진행, F1·E1의 실제 예외, S1의 음수 예상과 불일치, S2의 후보 없음, `BOTH`, 감사의 다리 누락·중복·모순·후보 누락, S5의 공백). | Non-blocking | 일부 수용. 더한 시험: T-S1c(`BOTH`), T-S3b(현물 계속 진행), T-S5(판단 없음, 직접 호출 둘), T-A13(후보 없음), T-A5와 T-D1(다리 누락, 중복, 모순, 후보 누락). S1의 손절 없는 계속 진행은 T-S3, 보호되는 계속 진행은 T-S4가 run으로 덮는다. 더하지 않은 것: E1의 직접 시험(N13)과 음수 예상·불일치 단언(N12), 바뀌지 않았고 지금 흐름에서 도달하지 않는 기존 경로다. S5의 공백은 안 B를 구현하지 않아 해당 없다(N16). | 10.1 T-S1c·T-S3b·T-S5·T-A5·T-A13·T-D1, 9절 N12·N13·N16, 5.3 F1 설명 |
| R16 | 비용 0 거부 시험으로는 회계와 재현 주장이 정해지지 않는다. 비용 있는 거부, 비용 있는 reversal, 두 run 비교와 거부 뒤 유효한 진입이 필요하다. | Non-blocking | 수용. 시제품으로 수치를 확인했다: 비용 있는 거부에서 현금 10000 유지, reversal에서 청산 수수료가 한 번만 들어가고 버려진 숏의 수수료 0.29924106이 없음, 두 run 해시 같음(V32). | T-A6, T-A7, T-A9, M13 |
| R17 | 같은 값의 우선순위는 손절이 포지션을 보호한다는 보장보다 좁다(진입 봉 건너뜀, 갭 시가와 슬리피지). T-A3의 0.01은 내부 가격 단위로 100만 틱이다. 0.00000001과 half-even 동점 사례가 필요하다. | Non-blocking | 수용. `matcher.py` `resolve_triggers`의 진입 봉 건너뜀과 `_protection_reference`를 확인했고, 한 틱과 half-even 동점의 결과를 시제품으로 얻었다(V33). | V7, D4, N11, T-S1a·T-S1b(한 틱), T-S4(동점 둘), T-A3(한 틱 둘, 동점 둘) |
| R18 | D3의 `POSITION.liquidation_price`와의 같음은 조건부다. funding이 첫 포지션 기록 전에 다시 계산할 수 있고, funding 고갈은 트리거를 거치지 않고 청산하며, 0 청산가는 NULL로 저장된다. 진입 봉에서 재계산되는 경계 손절과 funding 경계를 걸친 거부는 시험이 없다. | Non-blocking | 수용. `position_book.py` `apply_funding`이 비용 0에도 청산가를 다시 계산하고, 진입 봉의 닫는 시각 경계가 첫 기록 전에 정산된다(V4, V18). funding 경계에 닫히는 봉의 거부를 시제품으로 확인했다(V31). 진입 봉에서 재계산되는 경계 손절은 HEAD와 같은 진입 뒤 동작이라 시험하지 않는다. | D3, 6.1 끝 문단, V18, T-S4(조건 명시), T-A14, N5 |
| R19 | 손절 순서와 1% 위험 상한은 별개다(계획 거리로 자른 수량의 half-even 반올림, 기준가 R0, 불리한 체결 갭). 20% 현금 사이징은 39배 탐침의 처음 명목을 롱 약 20배, 숏 약 180배로 키우므로 정산 횟수와 반올림은 실행으로 확인해야 한다. | Non-blocking | 수용. manual 사례에서 수량 5.10725230이 `100 / 19.58`보다 커서 R0 100.00000003이 예산 100을 넘었다. 150 손실 예시는 산술로 확인했다. 명목 비율은 손절 거리 0.99배·9배에서 나온다(V30). | 4.3 위험 상한 행, V30, N3, 10.2 데이터베이스 층 행 |

### 2차 확인 검토(Codex gpt-6.2-sol) 결과와 처리

검토 입력은 1차 반영 뒤의 이 문서였고, 결과는 `<S>/codex/design_review2.out`의 `### Confirmation of the seven prior findings`부터 끝까지다. Codex는 1차의 R3~R7을 해결로 판정했고(R7은 D2가 덮는 진입에 대해), R1과 R2를 아직 열린 것으로 판정했으며, 새 Blocking 2건을 더했다. **2차의 Blocking은 4건이고 모두 사실로 확인해 받아들였다. 4건 모두 이 문서에서 해결했고, 거부한 Blocking은 없다.** R2-2는 Codex가 제안한 방법 가운데 판단과 후보를 잇는 독립 기록만 받아들이지 않았고, 그 이유와 남는 범위를 적었다. Non-blocking은 4건이며 1건은 확인이라 바꿀 것이 없고 3건은 받아들였다.

**내가 틀린 주장(2차).** 아래는 1차 반영에서 내가 쓴 주장이었다: R1과 R2를 해결했다는 판정(청산 다리의 방향·수와 후보의 내용을 보지 않았다), 7.6과 N14의 "스케일 정수 범위를 넘는 값은 HEAD도 같은 곳에서 멈춘다"(손절은 그렇지 않다, V34), 7.5의 해시 변화 원인 목록(`INTEGRITY_CHECK.detail_json`을 빠뜨렸다), 검사 행에서 시작하는 감사로 검사 행의 누락까지 잡힌다는 암묵적 가정(D15 전에는 `safe` 행을 지워도 통과했다).

| # | 지적 요약 | 구분 | 확인 결과 | 문서에서 바뀐 곳 |
|---|---|---|---|---|
| R2-1 | (1차 R1의 잔여) 감사가 다리의 존재만 보아, 옛 롱을 닫는 `REVERSAL` 체결의 `position_side`를 `SHORT`로 바꾼 기록과 같은 다리를 하나 더 넣은 기록을 통과시킨다. | Blocking | 수용. 1차 쿼리에서 (r1)·(r2)가 통과하는 것을 재현했다. 엔진은 다리마다 체결을 많아야 하나 만들고 청산 다리의 방향은 닫는 포지션의 방향이라(`engine.py` `_exit_request`, `matcher.py` `_synthetic_exit_order`), 정확히 하나와 방향 조건을 더해도 HEAD 기록 216번에서 거짓 양성이 없었다(V36). 방향 조건이나 수 조건을 지우는 파괴는 각각 (r1)·(r2)가 잡는다(V37). | D13, 5.3 F2, 7.4 `MISSING_EXECUTIONS_SQL`, T-A5 (r1)(r2)(d2), 10.3 M17·M18 |
| R2-2 | (1차 R2의 잔여) 거부 행을 종목·시각·규칙·수량이 다른 후보로 옮겨도 감사가 통과한다. 판단과 후보의 연결을 독립적으로 기록하고 감사하라. | Blocking | 부분 수용. Codex의 사례(후보 42: `ETHUSDT`, 2시간 뒤, 다른 규칙, 수량 NULL)를 재현했다. 판단에서 나올 수 있는 값과의 일치(방향, `fill_quantity`, 종목과 규칙 이름은 판단의 `SIGNAL`, 시각은 판단 시각 이하)를 더해 그 사례를 잡는다(V37 (f2)). 엔진이 쓴 다른 후보 행은 `blocked_by`가 다르거나 실현되었거나 다른 거부에 `UNIQUE`로 묶여 있어, 엔진이 쓴 행 사이의 바꿔치기도 모두 잡힌다. 받아들이지 않은 것: 판단과 후보를 잇는 독립 기록(기존 확장 테이블과 기록기 넷을 바꾼다). 남는 것은 모든 파생 가능한 열을 맞춘 후보를 손으로 만드는 경우이고, HEAD 감사는 후보를 전혀 읽지 않으므로(V35) 그 수준은 이 변경의 범위 밖이다. | D10, 7.1·7.2 `fill_quantity`, 6.1, 5.3 F3, 7.4 `ENTRY_CHECK_FAILURES_SQL`, T-A5 (f2), 10.3 M19, N17, N18 |
| R2-3 | HEAD가 끝내는 run(자본 10000, `pct` 0.001, 1배 숏 가격 100, 손절 1e11)에서 거부 행이 손절을 스케일하다 `OverflowError`로 멈춘다. 7.6과 N14의 범위 논거가 틀렸다. | Blocking | 수용. `bigstop`을 재현했다: HEAD는 `END_OF_DATA`, R0 9999999990으로 통과하고 1차 설계는 `OverflowError`. 범위를 확인했다: 체결 값과 평가 봉 종가는 HEAD가 같은 스케일로 쓰므로 HEAD 범위 안에서 들어가지만, 손절은 전략이 정한 가격 위아래로 1e20 미만까지 들어온다(V34). 같은 원인으로 `safe` 경로도 멈추는 사례(`hugeprice`, 롱 손절 1.5e11)를 더 찾았다. 손절과 청산가를 상한 위에서 NULL로 기록하고, `CHECK`가 NULL을 "상한보다 큼"으로 읽어 검산하게 했다(D14). 두 사례 모두 2차 시제품에서 기록되고 통합 검사를 통과했으며, 거래는 HEAD와 같다. | D14, V34, 6.1 `_within_evidence_range`, 6.3 `MAX_SCALED_DECIMAL`, 7.1, 7.2, 7.6, N14, T-A16, T-A17, T-D1 (t)~(y), 10.3 M21 |
| R2-4 | 검사 대상인 선물 진입의 하나뿐인 `safe` 행을 지워도 `evidence_complete`가 참이다. 역방향 완성도 검사와 삭제 사례가 필요하다. | Blocking | 수용. 1차 감사에서 (a2)가 통과하는 것을 재현했다. 거래의 진입 체결이면서 선물이고 판단에 손절이 있는 체결마다 검사 행을 요구한다(D15). 판단 종류마다 거짓 양성을 검토했고(`skip`, 네 종류의 `exit`, `reverse`의 두 다리, 판단 없는 `END_OF_DATA`, 거부), 기본 시험 층 216번의 감사, 목표가만 있는 진입, 현물 진입에서 거짓 양성이 없었다(V36). | D15, 5.2 S4, 5.3 F4, 6.4, 7.4 `UNCHECKED_ENTRY_EXECUTIONS_SQL`, T-A5 (a2), 10.3 M20 |
| R2-5 | 혼합 외래키와 정상 판단 경로의 확인: 외래키는 22개 STRICT 테이블에서 동작하고, 정상 진입·청산·reversal·skip·funding 청산·갭 청산·`END_OF_DATA`에서 거짓 실패가 없다. | Non-blocking | 확인. 바꿀 것이 없다. 2차 설계로 다시 돌려도 같다(V36). | 없음 |
| R2-6 | 7.5가 네 번째 해시 입력 변화를 빠뜨렸다: `INTEGRITY_CHECK.detail_json`에 `entry_check_failures: []`가 들어가 hold fixture의 바이트도 바뀐다. | Non-blocking | 수용. `deterministic` 행만 해시에서 빠지고(`evidence_schema.py` `HASH_EXCLUDED_ROWS`), 나머지 다섯 검사 행의 `detail_json`은 해시된다. 2차에서 `unchecked_entry_executions`도 더해진다. | 7.5 |
| R2-7 | `'0.004\x00junk'`가 mmr의 `GLOB` 검사를 통과한다. | Non-blocking | 수용. 재현했고, 글자 수와 바이트 수가 같다는 조건이 막는다(V38). | 7.1, 7.2, T-D1 (s), 10.3 M22 |
| R2-8 | 시험 공백: 후보 번호 재사용, 거부와 여는 체결이 함께 있는 기록, 손절과 청산가가 모두 0으로 반올림되는 1배 롱, 겹친 체결 다리. | Non-blocking | 수용. 1배 롱의 `safe`는 맞는 판정이다: 손절 0과 청산가 0은 같은 값이라 손절 규칙을 만족하고 체결가 110이 청산가 위에 있다. 둘 다 0이라 어느 트리거도 닿지 않으며 거래는 HEAD와 같다(V38). | T-A9(후보 번호 {1, 2}와 `_sequence["candidate"] == 2`), T-D1 (q), T-A5 (d2), T-A15, T-A5 (r2) |

### 3차 확인 검토(Codex gpt-6.2-sol) 결과와 처리

검토 입력은 2차 반영 뒤의 이 문서였고, 결과는 `<S>/codex/design_review3.out`의 `### Prior findings`부터 끝까지다. 이 회차가 마지막 설계 회차이므로 새 장치를 더하지 않고, 지적된 구멍을 닫는 가장 작은 변경만 했다. Codex는 2차의 R2-2, R2-3, R2-4를 해결로 판정했고, R2-1을 아직 열린 것으로 판정했으며, 새 Blocking 2건을 더했다. **3차의 Blocking은 3건이다. R3-1과 R3-5는 받아들여 해결했고, R3-6은 일부만 받아들였다.** 결정의 손절과 어긋나는 NULL 손절은 증명된 한 줄로 막았다. 다른 기록과 어긋나게 고친 mmr과 그 밖의 행 값은 위조 수준이라 이유를 적고 거부했다.

**내가 틀린 주장(3차).** 아래는 2차 반영에서 내가 쓴 주장이었다: R2-1을 해결했다는 판정(`reverse` 청산 다리를 `<>`로 견주어 `BOTH`를 받았다), D13과 D15의 거짓 양성 검토에서 "`skip`에는 체결이 없다"를 HEAD의 사실로만 적고 감사가 그것을 검사하지 않은 채 `skip`을 미리 뺀 것.

| # | 지적 요약 | 구분 | 확인 결과 | 문서에서 바뀐 곳 |
|---|---|---|---|---|
| R3-1 | (R2-1의 잔여) `REVERSAL` 청산 체결의 방향을 `BOTH`로 바꾸면 감사가 통과한다. `x.position_side <> d.intended_side`가 `BOTH`를 `SHORT`의 반대로 받는다. HEAD의 `EXECUTION`은 `BOTH`를 허용한다. | Blocking | 수용. 2차 쿼리에서 재현했다(파괴 M23이 같은 결과). 청산 다리의 방향을 `intended_side`의 정확한 반대(`CASE`로 `LONG`과 `SHORT`를 맞바꾼 값)와 같음으로 비교한다. `exit`의 청산 다리와 진입 다리는 이미 같음 비교라 `BOTH`를 받지 않는다. HEAD는 `BOTH` 방향 체결을 만들지 않으며 기본 시험 층에서 거짓 양성이 없다(V39). | D13, 5.3 F2, 7.4 `MISSING_EXECUTIONS_SQL`, T-A5 (r3), 10.3 M23 |
| R3-2 | (R2-2) 후보 바꿔치기: 해결. 네 불일치 각각도 따로 실패한다. | 확인 | 바꿀 것이 없다. | 없음 |
| R3-3 | (R2-3) 상한을 넘는 손절: 해결. NULL 손절, 청산가 199.6, `entry_rejected`, 여섯 검사 통과. | 확인 | 바꿀 것이 없다. | 없음 |
| R3-4 | (R2-4) 지운 `safe` 행: 해결. `unchecked_entry_executions=[1]`. | 확인 | 바꿀 것이 없다. | 없음 |
| R3-5 | `skip` 판단에 붙인 체결(실제 `END_OF_DATA` 청산이나 여는 체결)이 감사를 통과한다. 바깥 `WHERE d.action <> 'skip'`이 두 다리를 모두 감사에서 뺀다. | Blocking | 수용. 먼저 HEAD에 `skip` 판단에 체결을 붙이는 정상 경로가 없음을 확인했다: `skip`·HOLD 기록 뒤에는 보류 주문이 생기지 않고, `END_OF_DATA` 청산은 판단 없이 기록된다. 3차 시제품의 감사 216번 중 111번에 `skip` 판단(모두 18009행)이, 54번에 판단 없는 `END_OF_DATA` 체결이 있었고 거짓 양성이 없었다(V39). 바깥 필터를 지우고 `skip`도 같은 수 조건(두 다리 모두 0)으로 본다. 그래서 `skip`에 붙은 체결이나 거부 행은 `missing_executions`에 오른다(`skip`의 `safe` 행은 이미 `entry_check_failures`가 잡는다). | D13, 5.2 S4, 5.3 F2, 7.4 `MISSING_EXECUTIONS_SQL`, T-A5 (s1)(s2), 10.3 M24 |
| R3-6 | 입력이 거부를 요구하는 `safe` 행이 통과한다: 둘 다 NULL인 `safe` 숏 행(체결 5e10, 손절 9.95e10, mmr 0.004)의 mmr만 0.02로 고치면 다시 계산한 청산가가 손절 아래로 내려가 거부여야 하는데 DDL과 감사가 통과시킨다. 따로, 보통의 손절 50을 NULL로 바꾼 행도 `DECISION.stop_price`가 50인 채 통과한다. | Blocking | 일부 수용. NULL 손절 사례는 받아들였다: NULL 손절은 그 판단의 `DECISION.stop_price`가 상한 리터럴 이상일 때만 정당하다는 한 줄을 더했고, 상한 근처 double 4001개에서 거짓 양성과 놓침이 모두 0임을 확인했다(V40). 거부한 것: mmr 변경과 그 밖의 행 값(leverage, NULL 청산가의 정당성, NULL 아닌 손절의 값)을 다른 기록과 맞춰 보는 것. 이것은 한 기록을 다른 기록과 어긋나게 손으로 고친 위조 수준이다. 청산가 식은 1/leverage와 8자리 half-even 반올림 때문에 SQL로 정확히 다시 계산할 수 없어 새 장치가 필요하고, HEAD 감사도 어떤 테이블의 이런 입력 값을 다른 기록과 맞춰 보거나 청산가·R0를 다시 계산하지 않는다(V41). | D14, 5.3 F3, 7.4 `ENTRY_CHECK_FAILURES_SQL`, T-A5 (n1), 10.3 M25, N19 |
| R3-7 | 회귀 근거: 변조하지 않은 진입·청산·reversal·skip·funding 청산·데이터 갭 청산·`END_OF_DATA`·현물·목표가만·큰 손절·거부 뒤 진입 run이 통과한다. 경계 조합 216개 중 저장 값이 결과를 정하는 204개에서 DDL과 Decimal 판단이 같고, 둘 다 NULL인 숏 12개는 두 결과를 모두 받는다. 큰 손절과 거부 뒤 진입의 반복 run은 같은 해시 바이트를 낸다. 메모리 기본 시험 비교에서 HEAD 274 통과, 설계 271 통과이고 바뀐 셋은 스키마 수, 열 목록, 새 판 고정값이다. `1.11.0` 고정값 넷이 재현되고 `1.12.0`에서는 HOLD를 포함해 넷 모두 바뀌며 고정 fixture의 체결·거래·자산·funding 행은 HEAD와 같다. | 확인 | 이 문서의 예측과 같다: 둘 다 NULL인 숏의 처리(7.2), 바뀌는 기존 시험 셋(10.2의 스키마 수, `EXPECTED_COLUMNS`, 고정 해시), HOLD 해시가 `detail_json` 때문에 바뀌는 것(7.5). 바꿀 것이 없다. | 없음 |

### 4차 확인 검토(Codex gpt-6.2-sol, xhigh, 마지막) 결과

검토 입력은 3차 반영 뒤의 이 문서이고, 결과는 `<S>/codex/design_review4.out`의 끝부분이다. 질문은 세 항목으로 한정했다: 3차에서 고친 두 건(reversal 쪽 검사, skip 판단 검사)과 NULL 손절 조건이 해결됐는지, 거부한 한 건(N19)이 Blocking인지.

| 항목 | 판정 | 근거 |
|---|---|---|
| A. `REVERSAL` 청산 체결의 `position_side`를 `BOTH`로 바꾼 기록 | 해결 | `missing_executions = [2]`. M23이 되돌리면 통과한다. |
| B. `skip` 판단에 붙은 체결(`END_OF_DATA` 청산, 여는 체결) | 해결 | `missing_executions = [93]`, `[94]`. M24가 되돌리면 통과한다. |
| C. `safe` 행의 손절을 NULL로 바꾼 기록(판단의 손절은 50.0) | 해결 | `entry_check_failures = [1]`. M25. |
| C. 손으로 바꾼 `maintenance_margin_rate`(N19) | **Blocking 아님** | 엔진이 닿을 수 있는 불일치가 없다. 같은 mmr 한 값이 청산가 계산과 기록에 함께 쓰이고, HEAD 감사도 입력값을 교차 검증하지 않는다. |
| 거짓 양성 | 없음 | 정상 run 16종(진입, 청산, reversal 성공·거부, skip, funding 청산, 데이터 공백 청산, `END_OF_DATA`, 현물, 목표가만, 큰 손절, 거부 뒤 진입)에서 통합 검사 여섯이 모두 통과했다. |

**Blocking 수: 0.** 설계 검토(3단계)는 1~3차 확인과 이 마지막 확인을 거쳐 Blocking 0으로 끝났다.

**후속 issue 후보(이 변경의 범위 밖):** 현물 포지션에서 `resolve_triggers`가 청산 수준을 다시 계산하는 결함(V23), matcher가 체결가로 다시 계산한 손절을 Engine이 버려 체결 갭에서 위험 예산(1%)을 넘는 문제(N3), manual 정책의 `liquidation_safe: True` 무조건 기록(N1), 목표가만 있는 진입이 위험 기반 사이징에서 멈추는 문제(N6), 레버리지 약 250배 이상에서 청산가가 진입가 위로 올라가는 기존 동작의 정리, 손으로 고친 Evidence 행을 잡는 감사 강화(N19).

### 코드 리뷰 반영(7.4의 한 줄)

코드 리뷰(Codex, 6단계)가 지적했다: `d.stop_price`가 NULL이면 `d.stop_price < 상한`이 NULL이 되어 NULL 검사 손절이 표시되지 않는다. 위 7.4의 쿼리는 내 설계의 오류였고(`d.stop_price IS NULL OR`가 빠졌다), 이 문서의 7.4와 구현을 함께 고쳤다. NULL 검사 손절은 판단의 손절이 있고 상한 리터럴 이상일 때만 통과한다.
