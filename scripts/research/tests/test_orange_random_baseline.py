"""Random-entry exact null on a grid random walk, all three exits, real features (plan 6.17)."""

from __future__ import annotations

import random

import pytest

from orange.bars import Bar
from orange.config import CostParams, Window
from orange.features import build_features
from orange.signals import random_signals
from orange.simulator import SimParams, simulate

TF = 900_000
COSTS = CostParams(0.0005, 0.0005, 0.0001, 2.0)


def grid_walk(seed: str, n: int) -> list[Bar]:
    rng = random.Random(seed)
    px = 10000.0
    out = []
    for i in range(n):
        o = px
        c = o + (10.0 if rng.random() < 0.5 else -10.0)
        out.append(Bar(i * TF, o, max(o, c), min(o, c), c, 1.0))
        px = c
    return out


@pytest.mark.parametrize("exit_rule", ["X1", "X2", "X3"])
def test_gross_is_zero_on_average_and_net_is_minus_cost(exit_rule: str) -> None:
    n = 600
    gross: list[float] = []
    cost: list[float] = []
    net: list[float] = []
    for path in range(200):
        bars = grid_walk(f"path{path}", n)
        f = build_features(bars, "S", "15m", TF, "A", 20)
        win = Window("T", 60 * TF, n * TF)
        sig = random_signals(bars, win, TF, f"key{path}", 0.05)
        res = simulate(bars, TF, f, sig, SimParams(exit_rule), win, [], COSTS, "S")
        for t in res.trades:
            gross.append(t.r_gross)
            cost.append(t.cost_r)
            net.append(t.r_net)
    k = len(gross)
    assert k > 500
    m = sum(gross) / k
    sd = (sum((x - m) ** 2 for x in gross) / (k - 1)) ** 0.5
    assert abs(m) <= 4 * sd / k**0.5
    assert all(abs(g - c - nn) <= 1e-12 for g, c, nn in zip(gross, cost, net, strict=True))
    assert sum(net) / k < 0  # costs make the average strictly negative
