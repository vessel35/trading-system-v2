"""Shared synthetic-data helpers for the research tests."""

from __future__ import annotations

import random

from orange.bars import Bar
from orange.config import CostParams, Window
from orange.features import Color, SeriesFeatures

TF = 900_000
COSTS = CostParams(0.0005, 0.0005, 0.0001, 2.0)


def mk_bars(n: int, seed: int = 1, tf: int = TF) -> list[Bar]:
    rng = random.Random(seed)
    px = 100.0
    out = []
    for i in range(n):
        o = px
        c = o * (1 + rng.uniform(-0.01, 0.01))
        out.append(Bar(i * tf, o, max(o, c) * 1.002, min(o, c) * 0.998, c, 1.0))
        px = c
    return out


def flat_features(bars: list[Bar], atr: float = 1.0) -> SeriesFeatures:
    n = len(bars)
    z = [100.0] * n
    return SeriesFeatures(
        z,
        [110.0] * n,
        [90.0] * n,
        [120.0] * n,
        [80.0] * n,
        [atr] * n,
        [50.0] * n,
        [Color.GREEN] * n,
        [Color.GREEN] * n,
        [Color.GREEN] * n,
    )


def win_for(bars: list[Bar]) -> Window:
    return Window("T", bars[0].open_ms, bars[-1].open_ms + TF)
