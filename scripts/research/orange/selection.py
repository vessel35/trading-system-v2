"""Eligibility, factor-level selection with tie rule, optimistic reference (plan 6.13)."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from .config import (
    EN_ORDER,
    EX_ORDER,
    FAM_ORDER,
    GA_ORDER,
    N_ORDER,
    TF_ORDER,
    TIE_DECIMALS,
    TIE_MARGIN,
    Combo,
)


def q(x: float) -> Decimal:
    return Decimal(repr(round(x, TIE_DECIMALS)))


def choose(
    means: dict[object, float], pref: tuple[object, ...]
) -> tuple[object | None, dict[str, str]]:
    if not means:
        return None, {}
    best = max(means.values())
    cands = {lvl for lvl, m in means.items() if q(best) - q(m) < TIE_MARGIN}
    picked = next(lvl for lvl in pref if lvl in cands)
    return picked, {str(lvl): str(q(m)) for lvl, m in means.items()}


@dataclass
class Selection:
    status: str
    selected: Combo | None
    optimistic: Combo | None
    fallback_used: bool = False
    steps: list[dict[str, object]] = field(default_factory=list)


def _level_means(combos: list[Combo], scores: dict[int, float], attr: str) -> dict[object, float]:
    groups: dict[object, list[float]] = {}
    for c in combos:
        groups.setdefault(getattr(c, attr), []).append(scores[c.combo_id])
    return {k: sum(v) / len(v) for k, v in groups.items()}


def select(combos: list[Combo], scores: dict[int, float], eligible: set[int]) -> Selection:
    pool = [c for c in combos if c.combo_id in eligible]
    if not pool:
        return Selection("none_eligible", None, None, False, [])
    pref_tf = tuple(reversed(TF_ORDER))
    pref_ex = ("X1", "X3", "X2")
    steps: list[dict[str, object]] = []
    tf, qs = choose(_level_means(pool, scores, "tf"), pref_tf)
    steps.append({"factor": "tf", "chosen": tf, "levels": qs})
    e1 = [c for c in pool if c.tf == tf]
    ex, qs = choose(_level_means(e1, scores, "exit_rule"), pref_ex)
    steps.append({"factor": "exit", "chosen": ex, "levels": qs})
    e2 = [c for c in e1 if c.exit_rule == ex]
    picks: dict[str, object] = {}
    for attr, pref in (
        ("family", FAM_ORDER),
        ("n", N_ORDER),
        ("gauge", GA_ORDER),
        ("entry", EN_ORDER),
    ):
        lvl, qs = choose(_level_means(e2, scores, attr), pref)
        picks[attr] = lvl
        steps.append({"factor": attr, "chosen": lvl, "levels": qs})
    cand = next(
        (
            c
            for c in e2
            if (c.family, c.n, c.gauge, c.entry)
            == (picks["family"], picks["n"], picks["gauge"], picks["entry"])
        ),
        None,
    )
    fallback = cand is None
    if cand is None:

        def key(c: Combo) -> tuple[int, int, int, int, int]:
            match_n = sum(getattr(c, a) == picks[a] for a in ("family", "n", "gauge", "entry"))
            return (
                -match_n,
                FAM_ORDER.index(c.family),
                N_ORDER.index(c.n),
                GA_ORDER.index(c.gauge),
                EN_ORDER.index(c.entry),
            )

        cand = sorted(e2, key=key)[0]
    opt = sorted(
        pool,
        key=lambda c: (
            -scores[c.combo_id],
            tuple(reversed(TF_ORDER)).index(c.tf),
            ("X1", "X3", "X2").index(c.exit_rule),
            FAM_ORDER.index(c.family),
            N_ORDER.index(c.n),
            GA_ORDER.index(c.gauge),
            EN_ORDER.index(c.entry),
        ),
    )[0]
    return Selection("selected", cand, opt, fallback, steps)


_ = EX_ORDER


def sha256_bytes(b: bytes) -> str:
    import hashlib

    return hashlib.sha256(b).hexdigest()


CODE_EXTRA = (
    "services/core-lib/core_lib/indicators/primitives.py",
    "services/core-lib/core_lib/indicators/volatility.py",
    "services/core-lib/core_lib/indicators/momentum.py",
    "services/core-lib/core_lib/types/candle.py",
    "services/backtest-service/backtest_service/adapters/cost_model.py",
)


def compute_binding(
    repo: object, is_files_sha256: dict[str, str], is_manifest_sha256: str
) -> dict[str, object]:
    from pathlib import Path

    from .config import MANIFEST_OOS_FILE
    from .config import CostParams as _CP

    root = Path(str(repo))
    code_paths = sorted(
        [str(p.relative_to(root)) for p in (root / "scripts/research/orange").glob("*.py")]
        + list(CODE_EXTRA)
    )
    code = "".join(f"{p}\t{sha256_bytes((root / p).read_bytes())}\n" for p in code_paths).encode()
    from backtest_service.adapters.cost_model import BacktestCostModel

    params = BacktestCostModel().params
    cost = "".join(f"{k}\t{params[k]}\n" for k in sorted(params)).encode()
    _ = _CP
    return {
        "plan_sha256": sha256_bytes(
            (root / "docs/research/orange-approximation-plan.md").read_bytes()
        ),
        "code_sha256": sha256_bytes(code),
        "cost_params_sha256": sha256_bytes(cost),
        "is_manifest_sha256": is_manifest_sha256,
        "oos_manifest_sha256": sha256_bytes(
            (root / "docs/research" / MANIFEST_OOS_FILE).read_bytes()
        ),
        "is_files_sha256": dict(sorted(is_files_sha256.items())),
    }
