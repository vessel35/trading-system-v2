# Current Objective

**Goal:** GitHub issue #65 [08] 를 닫는다(범위 변경 2026-12-08). "볼린저 밴드 돌파(50, 1σ)" 전략이 판단 봉에서 읽을 값을
내는 지표 하나를 지표 계산 표준(`docs/references/technical_indicators_calc_spec.md`)에 절로 더하고, core-lib 지표 registry에
이름과 매개변수 조합(기간 50, 배수 1.0) 하나로 등록한다. 출력은 `middle`, `upper`, `lower`, `trend`, `breakout`이며 정의는 issue
본문의 표와 연구 코드(`scripts/research/orange/features.py`의 `build_features` 계열 A와 `trend_colors`,
`scripts/research/orange/signals.py`의 `breakout`)와 같다. 이름과 출력 형태는 설계가 정하고 이름에 "오렌지"를 쓰지 않는다.

**Classification (reclassified at stage 2, 2026-12-08): money-path, not mechanical.** 1단계에서는 money-path 아님으로 분류했으나, 설계
검토(Codex 지적 2, 직접 확인)에서 `indicator_mode = "all"` 인 기존 run은 새 registry 항목이 더해져 `resolved_indicators_json`, `config_hash`,
`INDICATOR_SNAPSHOT`의 순번이 달라짐이 확인되었다(what Evidence records에 해당). 주문·체결·사이징은 바뀌지 않는다. HARNESS 규칙에 따라
money-path로 올린다. 단계별 모델·effort: 설계 Opus 5.5 xhigh(stage agent), Codex(`gpt-6.2-sol`) 설계 검토와 코드 리뷰 xhigh(각각 전체
한 번, 그 뒤는 지적 항목 확인만), 구현 Opus 5.5 stage agent high, QA Haiku 5.5 low, 인수 시험
Opus 5.5 high.

**Fixed conditions:** 이미 등록된 series의 값, 기존 시험 결과, Evidence 골든 값은 바뀌지 않는다(바뀌면 멈추고 보고).
`scripts/research/`와 `docs/research/`는 바꾸지 않는다(`scripts/research/tests`에 대조 시험을 더하는 것만 허용). `services/`의
시험은 `scripts/research`를 import하지 않는다. `trend`의 같은 값 규칙, `breakout`의 등호 방향, warm-up 값은 연구 코드와 같고
설계가 표로 적는다. 데이터베이스는 읽기 전용이다.

**In scope:** (설계 0.1절에 따라 시험만 `services/backtest-service`, `services/signal-service`, `services/trading-plugins`의 시험 파일에도 더한다. 제품 코드는 core-lib 두 파일만.) 지표 표준의 새 절, core-lib 지표 구현과 registry 등록, golden 시험, `python -m trading_plugins.facts series` 노출,
연구 코드와의 대조 시험(합성 자료, DB 없음), 설계 문서, 인수 시험 기록. **Out of scope:** 전략 작성(#69), 능력 변경
(#66, #67, #68), 2배 밴드, 회귀선 계열, 연구 코드 변경.

**Done when (transcript-verifiable, turn-capped):**

- 설계 문서가 mermaid UML과 시험 계획 표로 작성되어 Codex 설계 검토(전체 한 번 + 지적 항목 확인)가 Blocking 0이다.
- `python -m trading_plugins.facts series`의 출력에 새 지표가 보인다.
- 연구 코드와의 대조 시험이 통과하고, 저장소 루트 `.venv/bin/python -m pytest services -q`와 `ruff check services scripts/research`,
  `ruff format --check services scripts/research`와 변경한 서비스의 mypy가 exit 0이며, 기존 시험·골든 값은 그대로다.
- Codex 코드 리뷰가 Blocking 0이다.
- 인수 시험에서 모든 파괴가 시험에 잡히고 되돌려지며, 잡지 못한 유효한 파괴는 시험을 더한 뒤 재확인한다.
- `git diff --stat main...HEAD`에 1MB가 넘는 파일이 없고, PR이 열려 있으며 병합하지 않는다.
- Turn budget: ≤ 140 worker turns(2026-12-14 사용자 승인: 전체 xhigh 설계 검토의 Blocking 처리). 초과하면 중단하고 보고한다.

**Register with /goal:**

```
/goal Close GitHub issue #65: add one Bollinger-breakout(50, 1 sigma) indicator (outputs middle, upper, lower, trend, breakout; no "Orange" in the name) to the indicator standard doc and the core-lib registry, matching scripts/research build_features/trend_colors/breakout; UML design reviewed by Codex with zero Blocking; `python -m trading_plugins.facts series` lists it; parity test passes; root pytest services -q, ruff check/format --check on services scripts/research, mypy exit 0 with existing results and golden values unchanged; Codex code review zero Blocking; acceptance mutations all caught and reverted; no file over 1MB in diff; PR open, not merged. Hard stop at 140 turns.
```
