"""Trade metrics, daily R sums, Sharpe score, date-block bootstrap (plan 6.9 to 6.11, 6.15)."""

from __future__ import annotations

import math
import random
import statistics
from dataclasses import dataclass
from math import ceil, floor, inf, isfinite, isnan, sqrt

from .config import (
    ACCOUNT_LEV_CAP,
    ACCOUNT_RISK,
    BOOT_B,
    BOOT_BLOCK_DAYS,
    DAY_MS,
    DAYS_PER_YEAR,
    MIN_TRADES_TEST,
    SYMBOLS,
    Window,
)
from .simulator import Trade

NAN = float("nan")


def day_of(tr: Trade, win: Window) -> int:
    return (tr.exit_bar_open_ms - win.start_ms) // DAY_MS


def daily_sums(trades: list[Trade], win: Window) -> tuple[list[float], list[int]]:
    sums = [0.0] * win.days
    counts = [0] * win.days
    for tr in trades:
        d = day_of(tr, win)
        sums[d] += tr.r_net
        counts[d] += 1
    return sums, counts


def block_indices(rng: random.Random, d: int, length: int) -> list[int]:
    idx: list[int] = []
    for _ in range(ceil(d / length)):
        u = rng.randrange(0, d - length + 1)
        idx.extend(range(u, u + length))
    return idx[:d]


def bootstrap_ci(
    sums: list[float], counts: list[int], key: str, b: int = BOOT_B, length: int = BOOT_BLOCK_DAYS
) -> tuple[float, float]:
    d = len(sums)
    rng = random.Random(key)
    draws: list[float] = []
    attempts = 0
    while len(draws) < b:
        attempts += 1
        if attempts > 10 * b:
            return NAN, NAN
        idx = block_indices(rng, d, length)
        n = sum(counts[i] for i in idx)
        if n == 0:
            continue
        draws.append(sum(sums[i] for i in idx) / n)
    draws.sort()
    return draws[floor(0.025 * b)], draws[ceil(0.975 * b) - 1]


def block_pvalue(
    r: list[float], n_trades: int, key: str, b: int = 10_000, length: int = BOOT_BLOCK_DAYS
) -> tuple[float, str]:
    if n_trades < MIN_TRADES_TEST:
        return NAN, "sparse"
    if all(x == r[0] for x in r):
        return NAN, "zero_variance"
    d = len(r)
    m = sum(r) / d
    z = [x - m for x in r]
    rng = random.Random(key)
    hits = 0
    for _ in range(b):
        if abs(sum(z[i] for i in block_indices(rng, d, length)) / d) >= abs(m):
            hits += 1
    return (1 + hits) / (b + 1), "tested"


@dataclass(frozen=True)
class TradeStats:
    n: int
    win_rate: float
    mean_r_gross: float
    mean_r_net: float
    mean_cost_r: float
    profit_factor: float
    cum_r: float
    annual_r: float
    max_dd_r: float
    mean_hold_h: float


def trade_stats(trades: list[Trade], win: Window) -> TradeStats:
    n = len(trades)
    if n == 0:
        return TradeStats(0, NAN, NAN, NAN, NAN, NAN, 0.0, 0.0, 0.0, NAN)
    rn = [t.r_net for t in trades]
    gp = sum(x for x in rn if x > 0)
    gl = abs(sum(x for x in rn if x < 0))
    pf = gp / gl if gl > 0 else (inf if gp > 0 else NAN)
    cum = peak = 0.0
    mdd = 0.0
    side_key = lambda t: (t.exit_ms, t.entry_ms, t.symbol, t.side)  # noqa: E731
    for t in sorted(trades, key=side_key):
        cum += t.r_net
        peak = max(peak, cum)
        mdd = max(mdd, peak - cum)
    return TradeStats(
        n,
        sum(1 for x in rn if x > 0) / n,
        sum(t.r_gross for t in trades) / n,
        sum(rn) / n,
        sum(t.cost_r for t in trades) / n,
        pf,
        sum(rn),
        sum(rn) * DAYS_PER_YEAR / win.days,
        mdd,
        sum(t.holding_hours for t in trades) / n,
    )


def sharpe(trades: list[Trade], win: Window) -> float:
    sums, _ = daily_sums(trades, win)
    d = win.days
    if all(x == sums[0] for x in sums):
        return 0.0
    mean = sum(sums) / d
    sd = sqrt(sum((x - mean) ** 2 for x in sums) / (d - 1))
    return 0.0 if sd == 0 else mean / sd * sqrt(DAYS_PER_YEAR)


def is_nan(x: float) -> bool:
    return isnan(x)


class AccountInputError(Exception):
    pass


def account_returns(r: list[float], days: int) -> tuple[float, float]:
    """Fixed 1 percent risk per trade: simple annual return and maximum drawdown (plan 6.19)."""
    cum = peak = mdd = 0.0
    for x in r:
        cum += ACCOUNT_RISK * x
        peak = max(peak, cum)
        mdd = max(mdd, peak - cum)
    return cum * DAYS_PER_YEAR / days, mdd


def entry_multiple(tr: Trade) -> float:
    m = ACCOUNT_RISK * tr.entry_ref / tr.stop_distance
    if not isfinite(m):
        raise AccountInputError(tr)
    return m


def leverage_stats(trades: list[Trade]) -> tuple[int, float, float, float, int]:
    v = sorted(entry_multiple(tr) for tr in trades)
    n = len(v)
    if n == 0:
        return 0, NAN, NAN, NAN, 0
    over = sum(1 for m in v if m > ACCOUNT_LEV_CAP)
    return n, statistics.median(v), v[ceil(0.95 * n) - 1], v[-1], over


def leverage_walk(trades: list[Trade], win: Window) -> tuple[float, float]:
    ev: list[tuple[int, int, int, int, float]] = []
    for i, tr in enumerate(trades):
        m = entry_multiple(tr)
        sym = SYMBOLS.index(tr.symbol)
        exit_rank = 2 if tr.exit_ms == tr.entry_ms else 0
        ev.append((tr.entry_ms, 1, sym, i, m))
        ev.append((tr.exit_ms, exit_rank, sym, i, m))
    ev.sort(key=lambda e: e[:3])
    open_: dict[int, float] = {}
    s_max = 0.0
    over_ms = 0
    for k, (t, rank, _, i, m) in enumerate(ev):
        if rank == 1:
            open_[i] = m
        else:
            del open_[i]
        s = math.fsum(open_.values())
        s_max = max(s_max, s)
        if k + 1 < len(ev) and ev[k + 1][0] > t and s > ACCOUNT_LEV_CAP:
            over_ms += ev[k + 1][0] - t
    return s_max, over_ms / (win.end_ms - win.start_ms)
