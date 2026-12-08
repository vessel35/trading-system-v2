"""Indicator features: bands, ATR, RSI, trend and gauge colors (plan 6.2 to 6.4, 8)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import Enum
from math import isfinite, isnan, sqrt

from core_lib.indicators.momentum import rsi
from core_lib.indicators.primitives import linreg
from core_lib.indicators.volatility import atr, bollinger_bands
from core_lib.types import Candle

from .bars import Bar
from .config import (
    ATR_PERIOD,
    BAND1_K,
    BAND2_K,
    EXCHANGE,
    G1_LEVEL,
    G2_HIGH,
    G2_LOW,
    RSI_PERIOD,
    Window,
)

NAN = float("nan")


class FeatureError(Exception):
    pass


class Color(Enum):
    NONE = 0
    GREEN = 1
    PURPLE = 2


@dataclass(frozen=True)
class SeriesFeatures:
    center: list[float]
    u1: list[float]
    l1: list[float]
    u2: list[float]
    l2: list[float]
    atr: list[float]
    rsi: list[float]
    trend: list[Color]
    gauge_g1: list[Color]
    gauge_g2: list[Color]


def to_candles(bars: list[Bar], symbol: str, tf: str, tf_ms: int) -> list[Candle]:
    out = []
    for b in bars:
        t0 = datetime.fromtimestamp(b.open_ms / 1000, tz=UTC)
        out.append(
            Candle(
                symbol=symbol,
                exchange=EXCHANGE,
                timeframe=tf,
                open_time=t0,
                close_time=t0 + timedelta(milliseconds=tf_ms),
                open=b.open,
                high=b.high,
                low=b.low,
                close=b.close,
                volume=b.volume,
                quote_volume=None,
                trade_count=None,
            )
        )
    return out


def trend_colors(m: list[float]) -> list[Color]:
    out = [Color.NONE]
    state = Color.NONE
    for i in range(1, len(m)):
        if not (isnan(m[i]) or isnan(m[i - 1])):
            d = m[i] - m[i - 1]
            if d > 0:
                state = Color.GREEN
            elif d < 0:
                state = Color.PURPLE
        out.append(state)
    return out[: len(m)] if m else []


def gauge_g1(r: list[float]) -> list[Color]:
    return [Color.NONE if isnan(x) else (Color.GREEN if x >= G1_LEVEL else Color.PURPLE) for x in r]


def gauge_g2(r: list[float]) -> list[Color]:
    out: list[Color] = []
    state = Color.NONE
    for x in r:
        if not isnan(x):
            if x <= G2_LOW:
                state = Color.GREEN
            elif x >= G2_HIGH:
                state = Color.PURPLE
        out.append(state)
    return out


def residual_std(values: list[float], n: int) -> list[float]:
    sx = n * (n - 1) / 2
    sxx = n * (n - 1) * (2 * n - 1) / 6
    den = n * sxx - sx * sx
    out: list[float] = []
    for i in range(len(values)):
        if i + 1 < n or any(isnan(v) for v in values[i - n + 1 : i + 1]):
            out.append(NAN)
            continue
        y = values[i - n + 1 : i + 1]
        b = (n * sum(x * y[x] for x in range(n)) - sx * sum(y)) / den if n > 1 else 0.0
        a = (sum(y) - b * sx) / n
        out.append(sqrt(sum((y[x] - (a + b * x)) ** 2 for x in range(n)) / n))
    return out


def build_features(
    bars: list[Bar], symbol: str, tf: str, tf_ms: int, family: str, n: int
) -> SeriesFeatures:
    candles = to_candles(bars, symbol, tf, tf_ms)
    closes = [c.close for c in candles]
    if family == "A":
        bb1 = bollinger_bands(candles, period=n, multiplier=BAND1_K)
        bb2 = bollinger_bands(candles, period=n, multiplier=BAND2_K)
        center = [float(v["middle"]) for v in bb1]
        u1 = [float(v["upper"]) for v in bb1]
        l1 = [float(v["lower"]) for v in bb1]
        u2 = [float(v["upper"]) for v in bb2]
        l2 = [float(v["lower"]) for v in bb2]
    else:
        center = [float(v) for v in linreg(closes, n)]
        sd = residual_std(closes, n)
        u1 = [m + BAND1_K * s for m, s in zip(center, sd, strict=True)]
        l1 = [m - BAND1_K * s for m, s in zip(center, sd, strict=True)]
        u2 = [m + BAND2_K * s for m, s in zip(center, sd, strict=True)]
        l2 = [m - BAND2_K * s for m, s in zip(center, sd, strict=True)]
    atr_ = [float(v) for v in atr(candles, ATR_PERIOD)]
    rsi_ = [float(v) for v in rsi(candles, RSI_PERIOD)]
    return SeriesFeatures(
        center, u1, l1, u2, l2, atr_, rsi_, trend_colors(center), gauge_g1(rsi_), gauge_g2(rsi_)
    )


def check_active_window(f: SeriesFeatures, bars: list[Bar], win: Window, tf_ms: int) -> None:
    for i, b in enumerate(bars):
        if win.start_ms <= b.open_ms and b.open_ms + tf_ms <= win.end_ms:
            series = (f.center, f.u1, f.l1, f.u2, f.l2, f.atr, f.rsi)
            if not all(isfinite(v[i]) for v in series):
                raise FeatureError(i)
