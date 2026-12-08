"""Report tables come from result files only; limitation text and per-window counts (ACC-7)."""

from __future__ import annotations

from pathlib import Path

from orange.artifacts import tsv
from orange.report import explore_block, level_means

HEADER = [
    "tag", "label", "window", "symbol", "n_entries", "annual_return", "max_drawdown",
    "m_median", "m_p95", "m_max", "n_m_over_cap", "sum_m_max", "frac_time_sum_over_cap",
]  # fmt: skip


def rows(over_is: int, over_oos: int) -> list[list[object]]:
    out: list[list[object]] = []
    for w, over in (("IS", over_is), ("OOS", over_oos)):
        for coin in ("BTC", "ETH", "SOL", "XRP", "ALL"):
            all_row = coin == "ALL"
            out.append(["탐색", "1h-A-20-G1-D1-X1", w, coin, 3, 0.1, 0.02, 2.0, 3.0, 9.0,
                        over if all_row else 0, 9.0 if all_row else None,
                        0.01 if all_row else None])  # fmt: skip
    return out


def test_account_block_has_limitations_and_window_counts(tmp_path: Path) -> None:
    (tmp_path / "orange-explore-account.tsv").write_bytes(tsv(HEADER, rows(2, 1)))
    text = "\n".join(explore_block(tmp_path))
    assert "표본 내 2건, 표본 외 1건" in text
    for n in ("1. 상한 5배가", "2. m은 고정된", "3. 네 종목 합이", "4. 강제청산"):
        assert n in text
    assert text == "\n".join(explore_block(tmp_path))


def test_no_selection_gives_one_line(tmp_path: Path) -> None:
    (tmp_path / "orange-explore-account.tsv").write_text("해당 없음: 선택 없음\n", encoding="utf-8")
    assert "해당 없음: 선택 없음" in "\n".join(explore_block(tmp_path))


def test_level_means_only_eligible() -> None:
    h = ["combo_id", "label", "score", "eligible"]
    r = [["0", "15m-A-20-G1-D1-X1", "1.0", "true"], ["1", "4h-A-20-G1-D1-X1", "5.0", "false"]]
    m = level_means(h, r)
    assert m["tf"] == {"15m": (1.0, 1)}
