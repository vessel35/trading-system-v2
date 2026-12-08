"""Builds orange-report-tables.md from result files only (plan 6.19, 6.20)."""

from __future__ import annotations

import json
from pathlib import Path

from .config import SELECTION_FILE, VERDICT_FILE
from .evaluate import COINS


def read_tsv(path: Path) -> tuple[list[str], list[list[str]]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or "\t" not in lines[0]:
        return [], [[ln] for ln in lines]
    return lines[0].split("\t"), [ln.split("\t") for ln in lines[1:]]


def md_table(header: list[str], rows: list[list[str]], cols: list[str] | None = None) -> str:
    if cols is not None:
        idx = [header.index(c) for c in cols]
        header = cols
        rows = [[r[i] for i in idx] for r in rows]
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(out)


def short(x: str) -> str:
    try:
        v = float(x)
    except ValueError:
        return x
    return x if x in ("nan", "inf", "-inf") or x.lstrip("-").isdigit() else f"{v:.4g}"


def shorten(rows: list[list[str]]) -> list[list[str]]:
    return [[short(c) for c in r] for r in rows]


def level_means(
    header: list[str], rows: list[list[str]]
) -> dict[str, dict[str, tuple[float, int]]]:
    """Mean score per factor level over eligible combinations."""
    names = ["tf", "family", "n", "gauge", "entry", "exit"]
    li, si, ei = header.index("label"), header.index("score"), header.index("eligible")
    acc: dict[str, dict[str, list[float]]] = {n: {} for n in names}
    for r in rows:
        if r[ei] != "true":
            continue
        for n, lvl in zip(names, r[li].split("-"), strict=True):
            acc[n].setdefault(lvl, []).append(float(r[si]))
    return {n: {k: (sum(v) / len(v), len(v)) for k, v in d.items()} for n, d in acc.items()}


def build(docs: Path) -> bytes:
    out: list[str] = ["# 오렌지 근사안 비교 연구 결과 표 (결과 파일에서 자동 생성)\n"]
    h, rows = read_tsv(docs / "orange-data-check.tsv")
    per: dict[str, list[int]] = {}
    for r in rows:
        d = per.setdefault(r[0], [0, 0, 0])
        d[0] += int(r[2])
        d[1] += int(r[3])
        d[2] += int(r[5])
    out.append("## 자료 점검(0단계)\n")
    out.append(
        md_table(
            ["symbol", "expected_minutes", "rows", "missing", "funding_rows"],
            [[s, str(v[0]), str(v[1]), str(v[0] - v[1]), str(v[2])] for s, v in per.items()],
        )
    )
    sel = json.loads((docs / SELECTION_FILE).read_text(encoding="utf-8"))
    out.append("\n## 표본 내 선택\n")
    out.append(f"상태: {sel['status']}, 대체 규칙 사용: {sel['fallback_used']}\n")
    out.append(f"선택: {sel['selected']['label'] if sel['selected'] else '없음'}")
    out.append(f"낙관적 참고: {sel['optimistic']['label'] if sel['optimistic'] else '없음'}\n")
    for st in sel["steps"]:
        lv = ", ".join(f"{k}={v}" for k, v in st["levels"].items())
        out.append(f"- {st['factor']}: 선택 {st['chosen']} (수준별 평균 {lv})")
    sh, sr = read_tsv(docs / "orange-scores-is.tsv")
    elig = sum(1 for r in sr if r[sh.index("eligible")] == "true")
    out.append(f"\n적격 조합 수: {elig} / {len(sr)}\n")
    out.append("### 표본 내 점수 상위 10(적격만)\n")
    top = sorted(
        (r for r in sr if r[sh.index("eligible")] == "true"),
        key=lambda r: -float(r[sh.index("score")]),
    )[:10]
    out.append(md_table(sh, shorten(top)))
    out.append("\n### 요인 수준별 평균 점수(적격 조합)\n")
    lm = level_means(sh, sr)
    out.append(
        md_table(
            ["factor", "level", "mean_score", "n_combos"],
            [[f, k, short(str(m)), str(n)] for f, d in lm.items() for k, (m, n) in d.items()],
        )
    )
    bh, br = read_tsv(docs / "orange-baseline-is.tsv")
    out.append("\n### 실제 자료 무작위 진입 기준선(표본 내)\n")
    out.append(md_table(bh, shorten(br)))
    mh, mr = read_tsv(docs / "orange-metrics-is.tsv")
    if sel["selected"]:
        lab = sel["selected"]["label"]
        out.append(f"\n### 선택 조합 {lab}: 표본 내 지표(side both)\n")
        out.append(
            md_table(
                mh,
                shorten([r for r in mr if r[2] == lab and r[5] == "both"]),
                ["symbol", "n", "win_rate", "mean_r_net", "profit_factor", "cum_r", "annual_r",
                 "max_dd_r", "ci_lo", "ci_hi", "sharpe"],
            )
        )  # fmt: skip
    ver = docs / VERDICT_FILE
    if ver.exists():
        v = json.loads(ver.read_text(encoding="utf-8"))
        out.append("\n## 표본 외 판정\n")
        for k in ("label", "pooled_mean_r_net", "ci_lo", "ci_hi", "positive_symbols",
                  "n_trades", "underpowered", "oos_rank"):  # fmt: skip
            out.append(f"- {k}: {v[k]}")
        dh, dr = read_tsv(docs / "orange-oos-distribution.tsv")
        pi, mi, bi = dh.index("p_value"), dh.index("mean_r_net_all"), dh.index("p_bonferroni")
        pos = sum(1 for r in dr if r[mi] not in ("nan",) and float(r[mi]) > 0)
        sig = sum(1 for r in dr if r[bi] != "nan" and float(r[bi]) < 0.05)
        tested = sum(1 for r in dr if r[pi] != "nan")
        out.append(
            f"\n표본 외 144개 분포: 평균 R_net이 양수인 조합 {pos}개, "
            f"p 값을 계산한 조합 {tested}개, "
            f"Bonferroni 보정 뒤 0.05 미만 {sig}개(근사 p 값)\n"
        )
        om, orows = read_tsv(docs / "orange-metrics-oos.tsv")
        if sel["selected"]:
            lab = sel["selected"]["label"]
            out.append(f"### 선택 조합 {lab}: 표본 외 지표(side both)\n")
            out.append(
                md_table(
                    om,
                    shorten([r for r in orows if r[2] == lab and r[5] == "both"]),
                    ["symbol", "n", "win_rate", "mean_r_net", "profit_factor", "cum_r",
                     "annual_r", "max_dd_r", "ci_lo", "ci_hi", "sharpe"],
                )
            )  # fmt: skip
        out += explore_block(docs)
    return ("\n".join(out) + "\n").encode("utf-8")


def explore_block(docs: Path) -> list[str]:
    out: list[str] = ["\n## 탐색(선택에 쓰지 않음)\n"]
    acc = docs / "orange-explore-account.tsv"
    if not acc.exists():
        return out
    h, rows = read_tsv(acc)
    if not h:
        out.append(rows[0][0] if rows else "해당 없음: 선택 없음")
        return out
    out.append("### 계좌 기준 단순 분석(위험 1% 고정)\n")
    out.append(md_table(h, shorten(rows)))
    wi, si, ni = h.index("window"), h.index("symbol"), h.index("n_m_over_cap")
    counts = {r[wi]: r[ni] for r in rows if r[si] == "ALL"}
    out.append("\n**한계**\n")
    out.append(
        "1. 상한 5배가 걸리는 진입은 실제로는 수량이 줄어 손익 크기가 작아진다. "
        f"m > 5인 진입 수(네 종목 합): 표본 내 {counts.get('IS')}건, 표본 외 {counts.get('OOS')}건."
    )
    out.append(
        "2. m은 고정된 시작 자본(1)을 기준으로 잰 값이다. 그래서 이 개수는 진입이 그 기준(5배)을 "
        "넘은 횟수이고, 자본이 변하는 실제 계좌에서 상한이 걸렸을 진입 수와 정확히 같지 않다."
    )
    out.append(
        "3. 네 종목 합이 5를 넘은 시간 비율(`frac_time_sum_over_cap`)도 같은 기준의 값이고 "
        "실제 계좌의 동시 상한과 다르다."
    )
    out.append(
        "4. 강제청산, 증거금 부족, 파산, 복리는 모델링하지 않았다. 낙폭은 일별 실현 R 기준이라 "
        "보유 중 평가손익을 반영하지 않는다."
    )
    for name, title in (
        ("cost15", "비용 1.5배"), ("ablation", "요소 제거"), ("params", "값 주변"),
        ("center-stop", "중앙선 손절"), ("partial", "분할 청산"), ("5m", "5분봉"),
    ):  # fmt: skip
        p = docs / f"orange-explore-{name}.tsv"
        if p.exists():
            eh, er = read_tsv(p)
            out.append(f"\n### {title}(ALL, side both)\n")
            out.append(
                md_table(
                    eh,
                    shorten([r for r in er if r[eh.index("symbol")] == "ALL"
                             and r[eh.index("side")] == "both"]),
                    ["tag", "window", "n", "win_rate", "mean_r_net", "cum_r", "annual_r",
                     "max_dd_r", "ci_lo", "ci_hi"],
                )
            )  # fmt: skip
    p = docs / "orange-explore-yearly.tsv"
    if p.exists():
        eh, er = read_tsv(p)
        out.append("\n### 연도별(ALL)\n")
        out.append(md_table(eh, shorten([r for r in er if r[3] == "ALL"])))
    return out


def write(docs: Path) -> bytes:
    data = build(docs)
    (docs / "orange-report-tables.md").write_bytes(data)
    return data


_ = COINS
