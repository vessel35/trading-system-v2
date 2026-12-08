"""Tests that fail when the named behaviour is removed (review findings of stage 6)."""

from __future__ import annotations

import ast
from pathlib import Path

from orange.bars import Bar
from orange.config import CostParams, Window, enumerate_combos
from orange.features import build_features
from orange.metrics import sharpe
from orange.selection import select
from orange.signals import SignalParams, d1_signals, d2_signals
from orange.simulator import Kind, SimParams, Trade, simulate

from .helpers import TF, flat_features, mk_bars, win_for


def test_selection_follows_the_factor_means_not_combo_zero() -> None:
    combos = enumerate_combos()
    # reward 4h, X3, family B, n 50, gauge G2, entry D2 on every level
    scores = {}
    for c in combos:
        s = 0.0
        s += {"4h": 2.0, "1h": 0.0, "15m": 0.0}[c.tf]
        s += {"X3": 1.0, "X1": 0.0, "X2": 0.0}[c.exit_rule]
        s += {"B": 0.5, "A": 0.0}[c.family] + (0.5 if c.n == 50 else 0.0)
        s += (0.5 if c.gauge == "G2" else 0.0) + (0.5 if c.entry == "D2" else 0.0)
        scores[c.combo_id] = s
    sel = select(combos, scores, set(scores))
    assert sel.selected is not None and sel.selected.label == "4h-B-50-G2-D2-X3"
    assert sel.optimistic is not None and sel.optimistic.label == "4h-B-50-G2-D2-X3"
    assert not sel.fallback_used


def test_tie_prefers_the_simpler_level() -> None:
    combos = enumerate_combos()
    scores = {c.combo_id: (1.0 if c.tf == "4h" else 0.97) for c in combos}  # diff 0.03 < 0.05
    sel = select(combos, scores, set(scores))
    assert sel.selected is not None and sel.selected.tf == "4h"
    scores = {c.combo_id: (1.0 if c.tf == "4h" else 0.9) for c in combos}  # diff 0.10 > 0.05
    scores = {c.combo_id: (0.9 if c.tf == "4h" else 1.0) for c in combos}
    sel = select(combos, scores, set(scores))
    assert sel.selected is not None and sel.selected.tf in ("1h", "15m")


def test_d2_needs_the_current_band_not_only_the_touch_high() -> None:
    f = flat_features(mk_bars(8))
    b = [Bar(i * TF, 100, 101, 99, 100.0, 1.0) for i in range(8)]
    b[1] = Bar(TF, 100, 112, 100, 111.0, 1.0)
    b[2] = Bar(2 * TF, 111, 112, 109, 109.5, 1.0)
    # above the touch high 112 but not above U1 would need U1 above 112: raise the band
    u1 = [110.0] * 8
    u1[3] = 115.0  # only the current band at bar 3 is raised; the breakout at bar 1 still holds
    f2 = type(f)(f.center, u1, f.l1, f.u2, f.l2, f.atr, f.rsi, f.trend, f.gauge_g1, f.gauge_g2)
    b[3] = Bar(3 * TF, 109.5, 113.5, 109, 113.0, 1.0)
    assert d2_signals(b, f, SignalParams())[3] == 1  # same bar passes when U1 = 110
    assert d2_signals(b, f2, SignalParams())[3] == 0  # 113 > 112 but not above U1 = 115


def test_zero_cost_check_is_not_vacuous() -> None:
    bars = mk_bars(400, seed=3)
    f = build_features(bars, "S", "15m", TF, "A", 20)
    sig = d1_signals(bars, f, SignalParams())
    win = win_for(bars)
    zero = CostParams(0.0, 0.0, 0.0, 2.0)
    res = simulate(bars, TF, f, sig, SimParams("X1"), win, [], zero, "S")
    assert len(res.trades) >= 3
    assert all(t.r_net == t.r_gross and t.cost_r == 0.0 for t in res.trades)
    paid = simulate(
        bars, TF, f, sig, SimParams("X1"), win, [], CostParams(0.0005, 0.0005, 0.0001, 2.0), "S"
    )
    assert all(t.cost_r > 0 for t in paid.trades)


def test_constant_daily_returns_give_zero_sharpe() -> None:
    day = 86_400_000
    win = Window("T", 0, 1096 * day)
    trades = [
        Trade("S", 1, d * day, 1.0, d * day, 1.0, 1.0, d * day, d * day, "x", Kind.OPEN_FILL, 1.0,
              False, 0.0, 0.0, 0.0, 0, 0.0, (), 0.015, 0.0, 0.015, 0.0)
        for d in range(1096)
    ]  # fmt: skip
    assert sharpe(trades, win) == 0.0


def test_only_the_gate_imports_the_oos_opener() -> None:
    root = Path(__file__).resolve().parents[1] / "orange"
    for path in root.glob("*.py"):
        if path.name in ("oos_gate.py", "cache_read.py"):
            continue
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == "cache_read":
                assert not any(a.name.startswith("_") for a in node.names), path.name
