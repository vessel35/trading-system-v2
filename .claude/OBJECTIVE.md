# Current Objective

**Goal:** GitHub issue #64 를 선물 거래용 비교 연구로 닫는다(사용자 승인 수정, 2026-12-07). 오렌지 지표의 공개 정의를 찾지 못했으므로
뼈대(중앙 추세선, 1차·2차 밴드, RSI 게이지, 돌파와 리테스트)만 유지한 근사안 144개 조합(주기 3 × 중앙선·밴드 계열 2 × 기간 2 ×
RSI 게이지 2 × 진입 2 × 청산 3)을 BTC·ETH·SOL·XRP 무기한 선물 자료로 비교해, 사전 등록한 규칙대로 효과가 좋아 보이는 근사안(또는
"효과 없음")을 제안한다. 주기는 15분·1시간·4시간이고 5분봉은 참고 분석으로만 둔다. 산출물은 연구 계획서, 재현 가능한 스크립트
(`scripts/research/`), 시험, 결과 파일(거래 목록 포함), 보고서다. 제품 코드(`services/`)는 바꾸지 않고, 지표 등록(#65)과 전략
작성(#69)은 하지 않는다. 최종 선택과 지표 이름은 사용자가 고른다.

**Stage 0 (사용자 승인 쓰기):** `services/collector`의 backfill과 funding-backfill로 orca-m1 개발 DB `crypto_data`에 쓴다. SOL·XRP는
2021-07-01~2026-12-04(끝 제외), BTC·ETH는 2021-07-01~2024-12-04(끝 제외)의 1분봉과 funding rate. backfill 고유의 쓰기(`config_db.symbols`
등록, 보유 현황 갱신)만 포함하고 retention 변경과 그 밖의 쓰기는 범위 밖이다. 끝나면 종목별 범위·행 수·빠진 분을 확인해 계획서와
보고에 적는다. 구간을 거부하거나 종목이 없으면 관리자에게 `ask`한다.

**Classification (stage 1): not money-path, not mechanical.** `services/`를 바꾸지 않는다(0단계의 승인된 DB 쓰기는 제품 코드 변경이
아니다). 단계별 모델·effort: 설계 Opus 5.5 high(stage agent), Codex(`gpt-6.2-sol`) 설계 검토와 코드 리뷰 high, 구현·실행 이 세션
Sonnet 5.5 high, QA Haiku 5.5 low, 인수 시험 Opus 5.5 high. 설계(연구 계획서)는 어떤 결과도 계산하기 전에 쓰고, 표본 내 선택을 로컬
커밋으로 기록한 뒤에만 표본 외를 연다.

**Fixed protocol (결과를 본 뒤 바꾸지 않는다):** 표본 내 2022-01-01~2024-12-31, 표본 외 2025-01-01~2026-12-03. 점수는 종목별 일별 비용
후 R 합계의 연율 Sharpe를 네 종목 평균한 값(표본 내 종목당 거래 30건 미만이면 제외). 선택은 단일 최댓값이 아니라 요인 수준 평균으로
하며(주기, 청산, 나머지 네 요인 순; 평균 차 0.05 미만이면 단순한 쪽), 단일 최댓값은 "낙관적 참고"로 적는다. 판정은 "효과 있음",
"양수이나 불확실", "효과 없음" 셋 중 하나. 연구 DB 접근은 읽기 전용이며, 쓰기는 0단계의 승인 범위뿐이다.

**In scope:** 0단계 자료 확장, `scripts/research/` 스크립트, 그 시험(인과성 시험, 무작위 진입 기준선 포함), `docs/` 아래 연구 계획서·결과
파일·보고서·인수 시험 기록. **Out of scope:** `services/` 변경, 지표 registry 등록, 전략 작성, retention 변경, 결과를 보고 후보·구간·규칙을
고치는 일.

**Done when (transcript-verifiable, turn-capped):**

- 0단계 자료 확장이 끝나 종목별 범위·행 수·빠진 분이 기록된다.
- 연구 계획서가 결과 계산 전에 작성되어 Codex 설계 검토 Blocking 0이고, 표본 내 선택이 표본 외를 열기 전에 로컬 커밋으로 기록된다.
- 스크립트 시험(인과성 시험, 무작위 진입 기준선 포함)과 저장소 루트 `.venv/bin/python -m pytest services -q`, `ruff check`,
  `ruff format --check`가 exit 0이다.
- 보고서의 모든 수치가 결과 파일에서 나오고, Codex 코드 리뷰가 Blocking 0이다.
- 인수 시험에서 신호 한 봉 앞당김, 비용 0, 같은 봉 목표가 우선, 표본 구간 경계 이동을 각각 시험이 잡고 모든 파괴가 되돌려진다.
- PR이 열려 있고 병합하지 않는다.
- Turn budget: ≤ 120 worker turns. 초과하면 중단하고 보고한다.

**Register with /goal:**

```
/goal Close GitHub issue #64 as a pre-registered futures comparison study of 144 approximated Orange-indicator combinations (15m/1h/4h x 2 band families x N 20/50 x 2 RSI gauges x 2 entries x 3 exits) on BTC/ETH/SOL/XRP perpetuals: finish the approved collector backfill and record per-symbol ranges, row counts and gaps; write the research plan before computing any result; Codex design and code reviews return zero Blocking; record the in-sample selection in a local commit before opening out-of-sample; script tests (causality, random-entry baseline), repository-root pytest services -q, ruff check and ruff format --check exit 0; every report number comes from the result files; acceptance mutations (signal one bar early, zero cost, same-bar target priority, sample boundary shift) are each caught and reverted; services/ unchanged; PR open, not merged. Hard stop at 120 turns.
```
