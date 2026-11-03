"""Small, dependency-free technical indicator library.

Bars are dicts: {ts, o, h, l, c, v, closed}
`v` is quote-currency volume (USDT), `ts` is unix seconds.
"""
from __future__ import annotations

import math
from typing import Optional, Sequence


def pct_change(a: float, b: float) -> float:
    if not b:
        return 0.0
    return (a / b - 1.0) * 100.0


def sma(values: Sequence[float], period: int) -> Optional[float]:
    if len(values) < period or period <= 0:
        return None
    return sum(values[-period:]) / period


def ema_series(values: Sequence[float], period: int) -> list[Optional[float]]:
    out: list[Optional[float]] = [None] * len(values)
    if len(values) < period or period <= 0:
        return out
    seed = sum(values[:period]) / period
    out[period - 1] = seed
    k = 2.0 / (period + 1.0)
    prev = seed
    for i in range(period, len(values)):
        prev = values[i] * k + prev * (1.0 - k)
        out[i] = prev
    return out


def ema_last(values: Sequence[float], period: int) -> Optional[float]:
    series = ema_series(values, period)
    for v in reversed(series):
        if v is not None:
            return v
    return None


def rsi(closes: Sequence[float], period: int = 14) -> Optional[float]:
    if len(closes) < period + 1:
        return None
    gains: list[float] = []
    losses: list[float] = []
    for i in range(1, len(closes)):
        delta = closes[i] - closes[i - 1]
        gains.append(max(delta, 0.0))
        losses.append(max(-delta, 0.0))
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
    if avg_loss <= 1e-12:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - 100.0 / (1.0 + rs)


def macd(
    closes: Sequence[float], fast: int = 12, slow: int = 26, signal: int = 9
) -> tuple[list[Optional[float]], list[Optional[float]], list[Optional[float]]]:
    ef = ema_series(closes, fast)
    es = ema_series(closes, slow)
    dif: list[Optional[float]] = [
        None if (a is None or b is None) else a - b for a, b in zip(ef, es)
    ]
    start = next((i for i, v in enumerate(dif) if v is not None), None)
    if start is None:
        return dif, [None] * len(closes), [None] * len(closes)
    compact = [v for v in dif[start:] if v is not None]
    dea_compact = ema_series(compact, signal)
    dea: list[Optional[float]] = [None] * len(closes)
    for j, v in enumerate(dea_compact):
        if v is not None:
            dea[start + j] = v
    hist: list[Optional[float]] = [
        None if (d is None or e is None) else (d - e) * 2.0 for d, e in zip(dif, dea)
    ]
    return dif, dea, hist


def atr(bars: Sequence[dict], period: int = 14) -> Optional[float]:
    if len(bars) < period + 1:
        return None
    trs: list[float] = []
    for i in range(1, len(bars)):
        h, l, pc = bars[i]["h"], bars[i]["l"], bars[i - 1]["c"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    value = sum(trs[:period]) / period
    for tr in trs[period:]:
        value = (value * (period - 1) + tr) / period
    return value


def bollinger(closes: Sequence[float], period: int = 20, mult: float = 2.0) -> Optional[dict]:
    if len(closes) < period:
        return None
    window = list(closes[-period:])
    mid = sum(window) / period
    var = sum((x - mid) ** 2 for x in window) / period
    sd = math.sqrt(var)
    upper = mid + mult * sd
    lower = mid - mult * sd
    width = (upper - lower) / mid * 100.0 if mid else 0.0
    percent_b = (closes[-1] - lower) / (upper - lower) if upper > lower else 0.5
    return {
        "mid": mid,
        "upper": upper,
        "lower": lower,
        "sd": sd,
        "width": width,
        "percent_b": percent_b,
    }


def bollinger_widths(closes: Sequence[float], period: int = 20, mult: float = 2.0) -> list[float]:
    out: list[float] = []
    if len(closes) < period:
        return out
    for i in range(period - 1, len(closes)):
        window = closes[i - period + 1 : i + 1]
        mid = sum(window) / period
        if not mid:
            continue
        var = sum((x - mid) ** 2 for x in window) / period
        out.append((2.0 * mult * math.sqrt(var)) / mid * 100.0)
    return out


def percentile_rank(values: Sequence[float], target: float) -> float:
    if not values:
        return 50.0
    below = sum(1 for v in values if v <= target)
    return below / len(values) * 100.0


def obv(bars: Sequence[dict]) -> list[float]:
    out = [0.0]
    for i in range(1, len(bars)):
        if bars[i]["c"] > bars[i - 1]["c"]:
            out.append(out[-1] + bars[i]["v"])
        elif bars[i]["c"] < bars[i - 1]["c"]:
            out.append(out[-1] - bars[i]["v"])
        else:
            out.append(out[-1])
    return out


def linreg_slope(values: Sequence[float]) -> float:
    n = len(values)
    if n < 2:
        return 0.0
    x_mean = (n - 1) / 2.0
    y_mean = sum(values) / n
    num = sum((i - x_mean) * (v - y_mean) for i, v in enumerate(values))
    den = sum((i - x_mean) ** 2 for i in range(n))
    return num / den if den else 0.0


def obv_slope(bars: Sequence[dict], period: int = 12) -> float:
    if len(bars) < period + 1:
        return 0.0
    line = obv(bars)
    slope = linreg_slope(line[-period:])
    avg_vol = sum(b["v"] for b in bars[-period:]) / period
    return slope / avg_vol if avg_vol else 0.0


def resample(bars: Sequence[dict], factor: int) -> list[dict]:
    """Aggregate 5m bars into a larger interval (factor=3 -> 15m)."""
    if factor <= 1 or not bars:
        return list(bars)
    bucket_seconds = 300 * factor
    buckets: dict[int, dict] = {}
    order: list[int] = []
    for b in bars:
        key = int(b["ts"]) // bucket_seconds
        cur = buckets.get(key)
        if cur is None:
            buckets[key] = {
                "ts": key * bucket_seconds,
                "o": b["o"],
                "h": b["h"],
                "l": b["l"],
                "c": b["c"],
                "v": b["v"],
                "closed": bool(b.get("closed", True)),
            }
            order.append(key)
        else:
            cur["h"] = max(cur["h"], b["h"])
            cur["l"] = min(cur["l"], b["l"])
            cur["c"] = b["c"]
            cur["v"] += b["v"]
            cur["closed"] = cur["closed"] and bool(b.get("closed", True))
    return [buckets[k] for k in sorted(order)]


def consecutive(closes: Sequence[float]) -> tuple[int, int]:
    up = down = 0
    for i in range(len(closes) - 1, 0, -1):
        if closes[i] > closes[i - 1]:
            if down:
                break
            up += 1
        elif closes[i] < closes[i - 1]:
            if up:
                break
            down += 1
        else:
            break
    return up, down


def swing_levels(bars: Sequence[dict], lookback: int = 20) -> tuple[float, float]:
    if len(bars) < 2:
        return 0.0, 0.0
    window = bars[-lookback - 1 : -1] if len(bars) > lookback else bars[:-1]
    if not window:
        window = bars
    return max(b["h"] for b in window), min(b["l"] for b in window)


def median(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    return ordered[mid] if n % 2 else (ordered[mid - 1] + ordered[mid]) / 2.0
