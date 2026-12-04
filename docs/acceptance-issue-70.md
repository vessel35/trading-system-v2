# 이슈 #70 인수 시험(7단계) 기록

- 브랜치: `fix/70-post-fill-liquidation-safety`
- 기준 스냅숏: 1차 HEAD `6ba1a5a`(검토를 마친 diff를 작업 세션이 로컬에 커밋한 것), 2차 HEAD `fd1122f`(1차가 찾은 빠진 시험을 더한 시험 전용 커밋)
- 설계: `docs/design-issue-70-post-fill-liquidation-safety.md` 10.1(경로·분기별 시험)과 10.3(인수 시험용 파괴 M1~M25)
- 수행: 7단계 stage agent(Opus 5.5, effort high), 2026-12-04, 두 차례(아래 "2차 인수 시험" 참조)

## 방법

파괴(mutation)는 한 번에 하나만 Edit 도구로 정확한 문자열 치환으로 넣었다. 넣은 뒤 아래 시험 묶음을 돌렸고, 결과를 적은 다음 원래 문자열로 되돌리는 Edit을 바로 했다. 되돌린 뒤에는 `git diff HEAD`로 차이가 없는지 확인하고 다음 파괴로 넘어갔다.

시험 묶음은 `services/backtest-service` 디렉터리에서 다음 명령으로 돌렸다.

```
../../.venv/bin/python -m pytest tests/test_engine_and_harness.py tests/test_evidence_schema.py \
  -q -p no:cacheprovider --tb=line -rf \
  -k "entry_check or entry_liquidation_check or canonical_decimal_text"
```

이 묶음은 변경 전 상태에서 93건이 통과한다(`test_engine_and_harness.py`의 `entry_check` 시험 75건과 `test_evidence_schema.py`의 T-D1·T-D2 18건). 설계 11절 Q1이 적은 69건보다 많은 것은 T-A5에 감사 변조 사례(n2, n3, f3~f6)가 더해졌기 때문이다. 묶음이 잡지 못한 파괴는 같은 서비스의 기본 시험 층 전체(`../../.venv/bin/python -m pytest -q`, 372 passed, 2 skipped, 33 deselected)로 다시 돌려 다른 시험도 잡지 못하는지 확인했다.

데이터베이스 층(`integration`, `acceptance` 표시) 시험은 돌리지 않았다. 7단계 작업 범위에서 금지되어 있기 때문이다.

파괴 이름에서 `-L`은 롱 쪽, `-S`는 숏 쪽만 바꾼 것이다. 10.3에 없는 파괴는 번호를 M26부터 새로 붙였고, 10.3 항목의 변형은 같은 번호에 `b`, `c` 같은 접미사를 붙였다.

## 결과 요약

### 두 차례를 합친 최종 집계

- 시도한 파괴(서로 다른 것): 53건. 2차에서 새 파괴는 없었고, 1차에서 잡히지 않은 8건과 필수 파괴 7건(M1, M2-L, M2-S, M10-inv-L, M10-inv-S, M10, M4)을 다시 돌렸다.
- 시험이 잡은 파괴: 52건
- 시험이 잡지 못한 파괴: 1건(M27). 동작을 바꾸지 못하는 무효한 파괴이며, 판정은 1차와 같다.
- 시험이 빠진 파괴: 0건. 1차에서 시험 누락으로 판정한 8건(M21b, M26, M28, M29, M29b, M29c, M29d, M30)은 커밋 `fd1122f`가 더한 시험이 모두 잡는다.

### 1차(HEAD `6ba1a5a`) 집계

- 시도한 파괴: 53건
- 시험이 잡은 파괴: 44건
- 시험이 잡지 못한 파괴: 9건. 이 가운데 1건(M27)은 동작을 바꾸지 못하는 무효한 파괴였고, 8건(M21b, M26, M28, M29, M29b, M29c, M29d, M30)은 시험이 빠진 경우다.
- 설계 10.3의 M1~M25(M7a, M7b 포함 26개 항목)는 모두 시도했고 모두 잡혔다. OBJECTIVE가 요구한 세 파괴(새 검사 삭제 M1, 비교 방향 뒤집기 M2·M10, Evidence 기록 제거 M4)도 모두 잡혔다.
- 잡지 못한 8건은 모두 설계 10.3에 없는 추가 파괴이고, 7건은 감사 SQL(`evidence_sink.py`), 1건은 상한 경계(`engine.py` `_within_evidence_range`)에 있다. 시험 추가는 코드 변경이므로 이 단계에서 하지 않았다. 4단계로 돌릴지는 작업 세션이 판단한다.

## 파괴별 결과

파일 경로는 모두 `services/backtest-service/backtest_service/` 아래다. 시험 이름의 `test_entry_check_` 접두사는 표에서 생략했다(T-D1, T-D2는 `test_evidence_schema.py`). T-A5는 `audit_flags_tampered_refusal_evidence`이고 괄호 안은 변조 사례다.

| ID | 무엇을 깨뜨렸나(파일, 함수, 정확한 변경) | 잡은 시험과 실패 내용 | 되돌림 |
|---|---|---|---|
| M1 | `engine/engine.py` `Engine._entry_liquidation_check` 첫 줄에 `return None`을 넣어 검사를 없앰 | 55건 실패. T-S4 넷(행 수 `0 == 1`), T-S5 둘(`bind must be called before Evidence writes`, 예외 대신 정상 경로로 감), T-A1, T-A2와 T-A3 여섯 건(거래가 생김), T-A4(`END_OF_DATA` 대 `REVERSAL`), T-A5 바탕 run 전부(감사 `unchecked_entry_executions == [1]`로 `evidence_complete` 거짓), T-A6~T-A17 전부(검사 행이 없음, T-A13은 `Regex pattern did not match`) | 예 |
| M2-L | `engine.py` `_stop_survives_liquidation` 롱 `stop >= liquidation`을 `stop <= liquidation`으로 | 40건 실패. T-S1a long-beyond·long-inside(판단과 `resolve_triggers` 불일치), 실제 run 35건은 DDL CHECK가 검사 행을 거부(`IntegrityError: CHECK constraint failed`), T-A13은 정규식 불일치 | 예 |
| M2-S | 같은 함수 숏 `stop <= liquidation`을 `stop >= liquidation`으로 | 18건 실패. T-S1a short-beyond·short-inside, T-A2·T-A3 숏 셋·T-A4·T-A7·T-A10 숏 셋·T-A16과 T-A5 일부 바탕 run이 DDL CHECK `IntegrityError` | 예 |
| M3-L | 롱 `stop >= liquidation`을 `stop > liquidation`으로(같은 값 빼기) | 4건 실패. T-S1a long-equal, T-S4 long-equal·long-half-even(`IntegrityError`), T-A15(청산가 0과 손절 0이 같은 1배 롱) | 예 |
| M3-S | 숏 `stop <= liquidation`을 `stop < liquidation`으로 | 3건 실패. T-S1a short-equal, T-S4 short-equal·short-half-even(`IntegrityError`) | 예 |
| M10-inv-L | `_fill_clears_liquidation` 롱 `fill_price > liquidation`을 `fill_price < liquidation`으로 | 18건 실패. T-S1b long-below·long-above, T-S4 롱 둘, T-A4, T-A9, T-A10 long-300·long-249, T-A15, T-A17, T-A7과 T-A5 바탕 run 일부(`IntegrityError`) | 예 |
| M10-inv-S | 같은 함수 숏 `fill_price < liquidation`을 `fill_price > liquidation`으로 | 6건 실패. T-S1b short-below·short-above, T-S4 숏 둘, T-A10 short-300·short-249(`IntegrityError`) | 예 |
| M10 | `_EntryLiquidationCheck.entry_is_protected`를 `return self.stop_is_kept`로(체결가 규칙 삭제) | 4건 실패. T-A10 long-300·long-250·short-300·short-250이 DDL CHECK `IntegrityError`. T-S1b는 판단 함수를 직접 부르므로 이 파괴(조합에서 빼기)와 무관하고, 판단 함수 자체를 바꾼 M10-inv와 M11에서 잡힌다 | 예 |
| M11-L | 롱 `fill_price > liquidation`을 `fill_price >= liquidation`으로 | 2건 실패. T-S1b long-equal(`assert True is not True`), T-A10 long-250(`IntegrityError`) | 예 |
| M11-S | 숏 `fill_price < liquidation`을 `fill_price <= liquidation`으로 | 2건 실패. T-S1b short-equal, T-A10 short-250(`IntegrityError`) | 예 |
| M4 | `Engine._record_entry_liquidation_check` 첫 줄에 `return`을 넣어 `ENTRY_LIQUIDATION_CHECK` 기록 제거 | 52건 실패. T-A1 바탕 run의 감사가 `(False, True, [1], [], [])`(설계가 적은 `missing_executions == [1]`), T-A4 바탕은 `[2]`와 `unchecked_entry_executions == [1]`, T-S4는 행 없음(`0 == 1`), T-A3·T-A6~T-A17은 검사 행 목록이 `[]` | 예 |
| M5 | `Engine._record_refused_candidate` 첫 줄에 `return`을 넣어 차단 후보 기록 제거 | 43건 실패. 모든 거부 run이 `IntegrityError: FOREIGN KEY constraint failed`(검사 행의 `candidate_id` 외래키). T-A1·T-A4 포함 | 예 |
| M12 | `Engine._apply_fill` 거부 분기에서 `_record_entry_liquidation_check`를 `_record_refused_candidate`보다 먼저 호출 | 43건 실패. M5와 같은 `FOREIGN KEY constraint failed`. T-A1 포함 | 예 |
| M13 | 거부 분기의 `return` 바로 앞에 `self._cash = quantize_amount(self._cash - fill.fee)`를 넣음 | 2건 실패. T-A6(`PORTFOLIO_PNL.cash_balance` 집합이 `{10000}`이 아님), T-A7(마지막 현금 `9979.39271794 == 9979.691959` 실패) | 예 |
| M14 | 후보 없는 거부의 `raise RuntimeError(...)`를 `return`으로 | 1건 실패. T-A13 `DID NOT RAISE RuntimeError` | 예 |
| M9 | `_entry_liquidation_check`의 `liquidation_price(fill.price, ...)`를 `liquidation_price(fill.reference_price, ...)`로 | 3건 실패. T-A8(`DECISION.stop_price` 행 둘, 거부 대신 진입해 거래가 생김), T-A6(청산가 `88.44`가 기대 `88.48422`와 다름), T-A7(`107.64` 대 `107.58618`). 설계가 적은 대로 슬리피지 0인 T-A1~T-A3은 잡지 못한다 | 예 |
| M21 | `_within_evidence_range`를 `return value`로(상한을 넘어도 NULL 대신 그대로) | 4건 실패. T-A16, T-A17, T-A5 (n2)·(n3)이 `OverflowError: scaled Evidence value exceeds SQLite INTEGER range` | 예 |
| M21b | 같은 함수 `value <= MAX_SCALED_DECIMAL`을 `value < MAX_SCALED_DECIMAL`로(상한과 정확히 같은 값을 NULL로) | 잡히지 않음. 묶음 93 passed, 서비스 기본 층 372 passed. 아래 "잡지 못한 파괴" 참조 | 예 |
| M6 | `adapters/evidence_sink.py` `MISSING_EXECUTIONS_SQL`에서 `entry_rejected` 검사 행을 진입 다리로 세는 `+ (SELECT COUNT(*) FROM ENTRY_LIQUIDATION_CHECK ...)` 항 삭제 | 33건 실패. T-A1·T-A2 등 거부 run의 감사가 `(False, True, [1], [], [])`, T-A4 바탕은 `[2]`, 감사 결과 `'diagnostic_only' == 'passed'` 실패 11건. T-A1~T-A4 포함 | 예 |
| M7a | 같은 항에서 `AND c.outcome = 'entry_rejected'` 삭제 | 17건 실패. T-A5 (b)가 `missing_executions` `[]`(기대 `[99]`), `safe` 행이 있는 run(T-A4, T-A9 바탕 등)이 진입 다리 2개로 세어져 실패 | 예 |
| M7b | 같은 항에서 `c.decision_id = d.decision_id` 삭제(`WHERE c.outcome = 'entry_rejected'`만 남김) | 13건 실패. T-A5 (b)가 `[]`(기대 `[99]`), (e)가 `(True, True, [], [], [])`(기대 `[96]`), (c)·(d)도 목록이 다름 | 예 |
| M8 | `MISSING_EXECUTIONS_SQL` 전체를 검토 전 쿼리(실행 하나라도 있으면 통과, `entry_rejected` 행이 있으면 면제)로 교체 | 9건 실패. T-A5 (c)(`[98]` 대신 `[]`), (d)(`[97]` 대신 `[]`), (e)(`[96]` 대신 `[]`), (d2), (r1), (r2), (r3), (s1), (s2) | 예 |
| M17 | `MISSING_EXECUTIONS_SQL`의 청산 다리 방향 조건 블록 `d.action IN ('exit', 'reverse') AND NOT EXISTS (...)`의 앞 조건을 `0`으로 | 2건 실패. T-A5 (r1), (r3)이 `(True, True, [], [], [])`(기대 `[2]`) | 예 |
| M18 | 청산 다리 수 조건 `(SELECT COUNT(*) ... reduce_only = 1) <> (d.action IN ('exit', 'reverse'))`를 `0`으로 | 2건 실패. T-A5 (r2)(기대 `[2]`), (s1)(기대 `[93]`) | 예 |
| M18b | 같은 조건의 `<>`를 `<`로(정확히 하나를 "하나 이상"으로) | 2건 실패. T-A5 (r2), (s1) | 예 |
| M23 | `reverse` 청산 다리 조건 `x.position_side = CASE d.intended_side ... END`를 `x.position_side <> d.intended_side`로 | 1건 실패. T-A5 (r3)(기대 `[2]`) | 예 |
| M24 | `MISSING_EXECUTIONS_SQL`의 `WHERE (`를 `WHERE d.action <> 'skip' AND (`로 | 2건 실패. T-A5 (s1)(기대 `[93]`), (s2)(기대 `[94]`) | 예 |
| M26 | `MISSING_EXECUTIONS_SQL`의 진입 다리 방향 조건 `AND n.position_side IS NOT d.intended_side`를 `AND 0`으로 | 잡히지 않음. 묶음 93 passed, 서비스 기본 층 372 passed | 예 |
| M15a | `adapters/evidence_schema.py` `TIMESTAMP_ORDER_AUDIT_SQL`의 검사 행 부분 `WHERE d.decision_ts >= c.checked_at`을 `WHERE 0`으로 | 1건 실패. T-A5 (g)가 `(True, True, ...)`(기대 `timestamp_order` 거짓) | 예 |
| M15b | `evidence_sink.py` `ENTRY_CHECK_LAG_SQL`의 `WHERE`를 `WHERE 0 AND ...`로 | 1건 실패. T-A5 (g2)(기대 `timestamp_order` 거짓과 `['entry_check_lag', 1, 1, 7200001]`) | 예 |
| M16 | `BacktestEvidenceSink.audit`의 `evidence_complete` 식에서 `and not entry_check_failures` 삭제 | 9건 실패. T-A5 (f), (f2), (f3)~(f6), (n1)~(n3)이 `(True, True, [], [1], [])`(기대 `evidence_complete` 거짓) | 예 |
| M19 | `ENTRY_CHECK_FAILURES_SQL`의 후보 일치 조건 네 줄(`would_be_qty`, `symbol`, `trigger_rule`, `ts`) 삭제 | 5건 실패. T-A5 (f2), (f3), (f4), (f5), (f6)이 `entry_check_failures` `[]`(기대 `[1]`) | 예 |
| M19-qty | 그중 `OR k.would_be_qty IS NOT c.fill_quantity`만 삭제 | 1건 실패. T-A5 (f3) | 예 |
| M19-symbol | `OR k.symbol IS NOT s.symbol`만 삭제 | 1건 실패. T-A5 (f4) | 예 |
| M19-rule | `OR k.trigger_rule IS NOT s.reason`만 삭제 | 1건 실패. T-A5 (f5) | 예 |
| M19-ts | `OR k.ts > d.decision_ts`만 삭제 | 1건 실패. T-A5 (f6) | 예 |
| M27 | `ENTRY_CHECK_FAILURES_SQL`의 `OR k.realized IS NOT 0` 삭제 | 잡히지 않음(묶음 93 passed). 무효한 파괴, 아래 참조 | 예 |
| M28 | `ENTRY_CHECK_FAILURES_SQL`의 `OR k.would_be_side IS NOT c.position_side` 삭제 | 잡히지 않음. 묶음 93 passed, 서비스 기본 층 372 passed | 예 |
| M29 | `safe` 행 일치 조건 `AND n.price = c.fill_price` 삭제 | 잡히지 않음(묶음 93 passed) | 예 |
| M29b | `safe` 행 일치 조건 `AND n.execution_ts = c.checked_at` 삭제 | 잡히지 않음(묶음 93 passed) | 예 |
| M29c | `safe` 행 일치 조건 `AND n.reference_price = c.reference_price` 삭제 | 잡히지 않음(묶음 93 passed) | 예 |
| M29d | `safe` 행 일치 조건 `AND n.quantity = c.fill_quantity` 삭제 | 잡히지 않음(묶음 93 passed). 네 조건을 한꺼번에 지운 상태로도 서비스 기본 층 372 passed | 예 |
| M30 | `ENTRY_CHECK_FAILURES_SQL`의 `OR d.intended_side IS NOT c.position_side` 삭제 | 잡히지 않음. 묶음 93 passed, 서비스 기본 층 372 passed | 예 |
| M31 | `ENTRY_CHECK_FAILURES_SQL`의 `d.action NOT IN ('enter', 'reverse')`를 `0`으로 | 1건 실패. T-A5 (c)가 `entry_check_failures` `[]`(기대 `[2]`) | 예 |
| M20a | `evidence_complete` 식에서 `and not unchecked_entry_executions` 삭제 | 1건 실패. T-A5 (a2)가 `(True, True, [], [], [1])`(기대 `evidence_complete` 거짓) | 예 |
| M20b | `UNCHECKED_ENTRY_EXECUTIONS_SQL`의 `WHERE`를 `WHERE 0 AND ...`로 | 1건 실패. T-A5 (a2)가 `unchecked_entry_executions` `[]`(기대 `[1]`) | 예 |
| M25 | `ENTRY_CHECK_FAILURES_SQL`의 NULL 손절 규칙 블록 `OR (c.stop_price IS NULL AND (...))` 삭제 | 3건 실패. T-A5 (n1), (n2), (n3)이 `entry_check_failures` `[]`(기대 `[1]`) | 예 |
| M25b | 같은 블록에서 `d.stop_price IS NULL OR`만 삭제 | 2건 실패. T-A5 (n2), (n3) | 예 |
| M22 | `evidence_schema.py` DDL `ENTRY_LIQUIDATION_CHECK.maintenance_margin_rate`의 `length(CAST(maintenance_margin_rate AS BLOB)) = length(maintenance_margin_rate) AND` 삭제 | 1건 실패. T-D1 (s) `s_rate_with_nul`이 `DID NOT RAISE IntegrityError` | 예 |
| M32 | DDL의 `CHECK ((outcome = 'entry_rejected') = (candidate_id IS NOT NULL))` 삭제 | 1건 실패. T-D1 (i) `i_refusal_without_candidate`이 `DID NOT RAISE IntegrityError` | 예 |
| M33 | DDL의 `AND maintenance_margin_rate NOT GLOB '*0'` 삭제 | 1건 실패. T-D1 (k) `k_trailing_zero_rate`이 `DID NOT RAISE IntegrityError` | 예 |
| M34 | `_entry_liquidation_check`의 `if fill.reduce_only or self._active_trade is not None:`을 `if fill.reduce_only:`로 | 1건 실패. T-S2 `active_trade`(검사 대신 `_EntryLiquidationCheck`가 돌아옴) | 예 |
| M35 | `_entry_liquidation_check`의 `if self._market_type() is not MarketType.FUTURES: return None` 두 줄 삭제 | 2건 실패. T-S2 `spot`, T-S3b `is_absent_for_a_spot_entry`(검사 행 `1 == 0`) | 예 |

## 잡지 못한 파괴와 판정

이 표는 1차의 판정이다. M27을 뺀 여덟 건은 2차에서 새 시험이 잡았다(아래 "2차 인수 시험" 참조).

| ID | 판정 | 근거 |
|---|---|---|
| M27 | 무효한 파괴(동작이 같음) | `CANDIDATE_EVENT` DDL의 CHECK가 `realized = 1`이면 `blocked_by IS NULL`을 요구한다. 그런 후보는 바로 앞의 `k.blocked_by IS NOT 'liquidation_before_stop'` 조건에 이미 걸린다. 후보가 아예 없을 때도 `k.blocked_by`가 NULL이라 같은 조건에 걸린다. 그래서 `k.realized IS NOT 0`을 지워도 감사 결과가 바뀌는 입력이 없다. |
| M26 | 시험이 빠졌다 | 진입 체결이 판단의 `intended_side`와 반대 방향이면 이 조건만 잡는다. 손절 있는 선물 진입은 검사 행의 `safe` 일치 조건이 방향을 함께 묶지만, 손절 없는 진입이나 현물 진입에는 검사 행이 없어 다른 조건이 없다. T-A5에는 진입 체결의 `position_side`만 바꾸는 변조가 없다(예: T-S3이나 T-S3b 바탕 run에서 진입 `EXECUTION.position_side`를 반대로 바꾸고 `missing_executions == [판단 번호]`를 단언하는 사례). 설계 10.3에는 이 파괴가 없었다. |
| M28 | 시험이 빠졌다 | 거부 행이 가리키는 후보의 `would_be_side`만 다르면 이 조건만 잡는다. T-A5 (f2)의 후보 42는 롱이라 방향이 같고, (f3)~(f6)은 수량·종목·규칙·시각만 하나씩 바꾼다. 후보 1의 `would_be_side`만 `SHORT`로 바꾸는 사례(기대 `entry_check_failures == [1]`)가 없다. M19가 열거한 네 조건에 방향이 빠져 있었다. |
| M29, M29b, M29c, M29d | 시험이 빠졌다 | `safe` 행이 자기가 검사한 진입 체결과 체결가·시각·기준가·수량이 같은지는 이 네 조건만 본다. T-A5에서 `safe` 행을 건드리는 변조는 (b)(실행 없는 판단에 `safe` 행 추가, 일치 조건 전체가 아니라 `NOT EXISTS`로 잡힘), (a2)(행 삭제), (n1)(손절 NULL)뿐이다. 실제 run의 `safe` 행 하나(예: T-A4 바탕의 검사 행 1)에서 `fill_price`, `checked_at`, `reference_price`, `fill_quantity`를 하나씩 바꿔 `entry_check_failures == [1]`을 단언하는 사례가 필요하다. 바꾼 값은 DDL의 `safe` CHECK(롱이면 체결가가 청산가보다 큼)와 `ENTRY_CHECK_LAG_SQL`의 시각 한도를 넘지 않게 골라야 다른 검사가 대신 잡지 않는다. 설계 10.3에는 이 파괴가 없었다. |
| M30 | 시험이 빠졌다 | `safe` 행은 `n.position_side = c.position_side` 조건과 M26의 진입 방향 조건이 함께 판단 방향에 묶으므로 이 조건이 겹친다. 그러나 `entry_rejected` 행은 진입 체결이 없어서, 검사 행과 후보의 방향을 함께 반대로 바꾸면 이 조건만 잡는다. 예를 들어 T-A1 바탕에서 검사 행 1의 `position_side`와 후보 1의 `would_be_side`를 모두 `SHORT`로 바꾸면 DDL CHECK는 통과한다(체결가 110이 청산가 88.44보다 커서 숏으로는 `entry_rejected`가 맞다). 이 사례가 T-A5에 없다. |
| M21b | 시험이 빠졌다(실제로 닿기 어려운 경계) | 상한 `MAX_SCALED_DECIMAL`(92233720368.54775807)과 정확히 같은 값이면 원래 코드는 그 값을 기록하고 파괴된 코드는 NULL을 기록한다. 손절은 float에서 오므로 이 값에 정확히 닿을 수 없음을 확인했다(가장 가까운 float 둘을 8자리로 반올림하면 92233720368.54774475와 92233720368.54776001이다). 청산가는 체결가, 레버리지, 유지 증거금률(mmr)로 계산한 Decimal이라 특수한 설정에서는 이론상 닿을 수 있다. `_within_evidence_range(MAX_SCALED_DECIMAL)`이 그 값을 돌려주는지 보는 단위 시험이 없다. 위험은 낮지만 함수가 정한 경계를 지키는 시험이 없다는 점에서 시험 누락으로 판정한다. |

## 2차 인수 시험(HEAD `fd1122f`)

### 무엇이 바뀌었나

작업 세션은 1차가 시험 누락으로 판정한 여덟 건을 4단계로 돌려, 시험 전용 커밋 `fd1122f`로 `services/backtest-service/tests/test_engine_and_harness.py`에 시험을 더했다. 제품 코드는 바뀌지 않았다. 더한 시험은 다음과 같다.

- T-A5(`test_entry_check_audit_flags_tampered_refusal_evidence`)에 변조 사례 일곱 개: (f7) 거부 후보의 `would_be_side`만 `SHORT`로, (f8) 거부 검사 행의 `position_side`와 후보의 `would_be_side`를 함께 `SHORT`로, (m1)~(m4) 반전 run의 `safe` 검사 행 1에서 `fill_price`, `checked_at`, `reference_price`, `fill_quantity`를 하나씩 1 올림, (o1) 손절 없이 목표가만 있는 진입(T-S3 바탕, 검사 행 없음)의 진입 체결 `position_side`를 `SHORT`로.
- 단위 시험 `test_entry_check_records_a_price_exactly_at_the_evidence_integer_limit`: `_within_evidence_range`가 상한과 같은 값은 그대로 돌려주고, 상한보다 한 틱 큰 값은 `None`으로 돌려주는지 본다.

그래서 1차와 같은 시험 묶음이 변경 전 상태에서 101건 통과한다(1차 93건에 새 시험 8건). 서비스 기본 시험 층 전체는 380 passed, 2 skipped, 33 deselected다.

### 방법

1차와 같다. 파괴는 한 번에 하나만 Edit 도구로 넣고, 같은 시험 묶음을 돌린 뒤 곧바로 Edit으로 원래 문자열을 되돌렸다. 되돌릴 때마다 `git diff HEAD --stat`이 아무것도 출력하지 않음을 확인했다. 시작 전에 `engine/engine.py`와 `adapters/evidence_sink.py` 사본을 떠 두었다. 파괴의 정의(바꾼 위치와 문자열)는 1차 표와 같다.

### 파괴별 결과

| ID | 무엇을 깨뜨렸나 | 잡은 시험과 실패 내용 | 되돌림 |
|---|---|---|---|
| M26 | `evidence_sink.py` `MISSING_EXECUTIONS_SQL`의 `AND n.position_side IS NOT d.intended_side`를 `AND 0`으로 | 1건 실패(묶음 100 passed). T-A5 (o1)이 `(True, True, [], [], [])`(기대 `(False, True, [1], [], [])`) | 예 |
| M28 | `ENTRY_CHECK_FAILURES_SQL`의 `OR k.would_be_side IS NOT c.position_side` 삭제 | 1건 실패. T-A5 (f7)이 `(True, True, [], [], [])`(기대 `entry_check_failures == [1]`) | 예 |
| M29 | `safe` 행 일치 조건 `AND n.price = c.fill_price` 삭제 | 1건 실패. T-A5 (m1)이 `(True, True, [], [], [])`(기대 `entry_check_failures == [1]`) | 예 |
| M29b | `safe` 행 일치 조건 `AND n.execution_ts = c.checked_at` 삭제 | 1건 실패. T-A5 (m2), 실패 내용은 M29와 같다 | 예 |
| M29c | `safe` 행 일치 조건 `AND n.reference_price = c.reference_price` 삭제 | 1건 실패. T-A5 (m3), 실패 내용은 M29와 같다 | 예 |
| M29d | `safe` 행 일치 조건 `AND n.quantity = c.fill_quantity` 삭제 | 1건 실패. T-A5 (m4), 실패 내용은 M29와 같다 | 예 |
| M30 | `ENTRY_CHECK_FAILURES_SQL`의 `OR d.intended_side IS NOT c.position_side` 삭제 | 1건 실패. T-A5 (f8)이 `(True, True, [], [], [])`(기대 `entry_check_failures == [1]`) | 예 |
| M21b | `engine.py` `_within_evidence_range`의 `value <= MAX_SCALED_DECIMAL`을 `value < MAX_SCALED_DECIMAL`로 | 1건 실패. `test_entry_check_records_a_price_exactly_at_the_evidence_integer_limit`이 `assert None == Decimal('92233720368.54775807')` | 예 |
| M1 | `Engine._entry_liquidation_check` 독스트링 다음 첫 줄에 `return None` | 61건 실패(1차 55건에 새 사례 (f7), (f8), (m1)~(m4) 여섯 건이 더해짐). 새 사례는 바탕 run에 검사 행이 없어 감사가 기대와 다르다. (o1)과 상한 단위 시험은 검사를 거치지 않으므로 통과하는 것이 맞다 | 예 |
| M2-L | `_stop_survives_liquidation` 롱 `stop >= liquidation`을 `stop <= liquidation`으로 | 46건 실패(1차 40건에 (f7), (f8), (m1)~(m4)). 바탕 run이 DDL CHECK에서 `IntegrityError: CHECK constraint failed` | 예 |
| M2-S | 같은 함수 숏 `stop <= liquidation`을 `stop >= liquidation`으로 | 22건 실패(1차 18건에 (m1)~(m4)). 반전 바탕 run의 숏 진입이 `IntegrityError` | 예 |
| M10-inv-L | `_fill_clears_liquidation` 롱 `fill_price > liquidation`을 `fill_price < liquidation`으로 | 22건 실패(1차 18건에 (m1)~(m4)) | 예 |
| M10-inv-S | 같은 함수 숏 `fill_price < liquidation`을 `fill_price > liquidation`으로 | 6건 실패(1차와 같음, 새 시험은 영향 없음) | 예 |
| M10 | `_EntryLiquidationCheck.entry_is_protected`를 `return self.stop_is_kept`로 | 4건 실패(1차와 같음, T-A10 넷) | 예 |
| M4 | `Engine._record_entry_liquidation_check` 첫 줄에 `return` | 58건 실패(1차 52건에 (f7), (f8), (m1)~(m4)). 감사가 `(False, True, [1], [], [])` 또는 `(False, True, [2], [], [1])`, T-S4는 `0 == 1`, T-A3 등은 검사 행 목록이 `[]` | 예 |

### 2차 집계

- 시도한 파괴: 15건(1차에서 잡히지 않은 8건과 필수 파괴 7건의 재실행)
- 시험이 잡은 파괴: 15건
- 시험이 잡지 못한 파괴: 0건
- 1차에서 잡히지 않은 여덟 건은 각각 그 파괴를 겨냥해 더한 시험 하나만 실패시켰다. 즉 새 시험은 다른 조건이 대신 잡아 주는 경우가 아니라, 해당 술어 하나에만 기대어 통과한다. OBJECTIVE가 요구한 세 파괴(M1, M2와 M10, M4)는 새 HEAD에서도 모두 잡힌다.
- M27은 다시 돌리지 않았다. 1차 판정(무효한 파괴)은 DDL CHECK와 바로 앞 조건의 관계에서 나온 것이고, 2차 커밋은 그 둘을 바꾸지 않았다.

## 데이터베이스 층 시험

설계 10.2와 11절 Q7이 정한 데이터베이스 층 다섯 건(`test_integration_postgres_adapters.py`의 세 건과 `test_acceptance_e2e.py`의 `test_d1_measured_funding_exhaustion_liquidates_once`, `test_d2_reversal_closes_before_the_opposite_entry`)은 이 변경에서 fixture가 바뀌었지만 실행되지 않았다. 개발 데이터베이스의 `crypto_data.ohlcv_futures`가 0행이라, 다섯 건 모두 데이터를 불러오는 단계에서 `simulation schedule must not be empty`로 멈추기 때문이다. 그 시도 뒤에도 `backtest_db`에는 남은 데이터가 없고 `backtest_run`은 0행 그대로다.

이 내용은 작업 세션이 QA 단계 결과로 전달한 것이다. 7단계는 데이터베이스 층 시험을 돌리거나 데이터베이스에 접속하는 것이 금지되어 있어서, 이 단계에서 다시 확인하지 않았다. 따라서 다섯 건의 fixture 변경에 대해서는 인수 시험의 파괴 확인도 하지 못했다.

2차에서도 이 상태는 같다. 다섯 건은 여전히 실행되지 않았고(`crypto_data.ohlcv_futures` 0행), `backtest_run`은 0행 그대로다. 다섯 건은 이슈 #62의 backfill로 `ohlcv_futures`에 데이터가 들어온 뒤에 실행해 확인한다.

## 1차 마지막 상태

마지막 파괴를 되돌린 뒤 `engine/engine.py`, `adapters/evidence_sink.py`, `adapters/evidence_schema.py` 세 파일이 시작 전에 떠 둔 사본과 바이트 단위로 같음을 `cmp`로 확인했고, 시험 묶음이 다시 93 passed였다.

`git diff HEAD`의 출력(비어 있음):

```
```

`git status --porcelain --untracked-files=all`의 출력:

```
?? .env.bak-m4pro
?? docs/acceptance-issue-70.md
```

`?? .env.bak-m4pro`는 기준 상태에 이미 있던 파일이고, 나머지 한 줄은 이 기록 파일이다.

## 2차 마지막 상태

마지막 파괴(M4)를 되돌린 뒤 `engine/engine.py`와 `adapters/evidence_sink.py`가 2차 시작 전에 떠 둔 사본과 바이트 단위로 같음을 `cmp`로 확인했다. 시험 묶음은 다시 101 passed였고, 서비스 기본 시험 층은 380 passed, 2 skipped, 33 deselected였다.

`git diff HEAD --stat`의 출력(비어 있음, 이 기록 파일은 추적되지 않으므로 나타나지 않는다):

```
```

`git status --porcelain --untracked-files=all`의 출력:

```
?? .env.bak-m4pro
?? docs/acceptance-issue-70.md
```

`?? .env.bak-m4pro`는 기준 상태에 이미 있던 파일이고, 나머지 한 줄은 이 기록 파일이다.
