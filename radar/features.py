"""Feature extraction for the 1-2 hour pump / dump model."""
from __future__ import annotations

import math
import time
from typing import Optional, Sequence

from . import indicators as ta
from .classify import classify


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _pct(a: float, b: float) -> float:
    return (a / b - 1.0) * 100.0 if b else 0.0


def _last_num(series: Sequence[Optional[float]]) -> Optional[float]:
    for v in reversed(series):
        if v is not None:
            return v
    return None


def compute(
    ticker: dict,
    bars: Sequence[dict],
    btc_bars: Optional[Sequence[dict]] = None,
    micro: Optional[dict] = None,
    meta: Optional[dict] = None,
) -> dict:
    meta = meta or {}
    micro = micro or {}
    base = str(ticker.get("base") or ticker.get("symbol", "").split("-")[0])
    symbol = str(ticker.get("symbol") or f"{base}-USDT")
    price = float(ticker.get("last") or 0.0)
    chg24 = float(ticker.get("chg24") or 0.0)
    vol24 = float(ticker.get("vol24") or 0.0)
    high24 = float(ticker.get("high24") or price)
    low24 = float(ticker.get("low24") or price)
    bid = float(ticker.get("bid") or 0.0)
    ask = float(ticker.get("ask") or 0.0)
    now = time.time()

    out: dict = {
        "symbol": symbol,
        "base": base,
        "price": price,
        "chg24": chg24,
        "high24": high24,
        "low24": low24,
        "vol24": vol24,
        "bid": bid,
        "ask": ask,
        "ready": False,
        "stale": True,
        "bar_ts": 0,
        "bar_age": 0,
        "sector": "alt",
        "sector_label": "山寨/其他",
        "tier": "micro",
        "tier_label": "微盘",
        "tags": [],
        "rank": meta.get("rank"),
        "mcap": meta.get("mcap"),
        "age_days": None,
    }
    if not bars or len(bars) < 20 or price <= 0:
        return out

    bars = list(bars)
    closes = [float(b["c"]) for b in bars]
    highs = [float(b["h"]) for b in bars]
    lows = [float(b["l"]) for b in bars]
    vols = [max(float(b.get("v") or 0.0), 0.0) for b in bars]
    last_bar = bars[-1]
    bar_age = max(0.0, now - float(last_bar.get("ts") or 0))
    stale = bar_age > 900 or (not last_bar.get("closed", True) and bar_age > 600)

    def ret(back: int) -> Optional[float]:
        if len(closes) <= back:
            return None
        return _pct(price, closes[-1 - back])

    r1 = ret(1)
    r2 = ret(2)
    r3 = ret(3)
    r6 = ret(6)
    r12 = ret(12)
    r24 = ret(24)
    r48 = ret(48)

    # --- volume ---------------------------------------------------------
    is_open = not bool(last_bar.get("closed", True))
    frac = 1.0
    if is_open:
        frac = min(1.0, max(0.12, bar_age / 300.0))
    v_last_eff = vols[-1] / frac if frac else vols[-1]
    recent = [v_last_eff] + vols[-3:-1] if len(vols) >= 3 else [v_last_eff]
    base_window = vols[-23:-3] if len(vols) >= 23 else vols[:-3]
    if not base_window:
        base_window = vols[:-1] or [1.0]
    vol_base = _mean(base_window)
    vol_ratio = _mean(recent) / vol_base if vol_base > 0 else 0.0
    vol_ratio_1h = 0.0
    if len(vols) >= 24:
        prev = vols[-24:-12]
        cur = vols[-12:]
        cur_adj = list(cur)
        if is_open and cur_adj:
            cur_adj[-1] = v_last_eff
        pb = _mean(prev)
        vol_ratio_1h = _mean(cur_adj) / pb if pb > 0 else 0.0
    vol_z = 0.0
    if len(base_window) >= 5 and vol_base > 0:
        var = sum((v - vol_base) ** 2 for v in base_window) / len(base_window)
        sd = math.sqrt(var)
        if sd > 0:
            vol_z = (v_last_eff - vol_base) / sd

    # --- trend / momentum indicators -----------------------------------
    atr_abs = ta.atr(bars, 14)
    atr_pct = (atr_abs / price * 100.0) if atr_abs else 0.0
    ema9_s = ta.ema_series(closes, 9)
    ema21_s = ta.ema_series(closes, 21)
    ema50_s = ta.ema_series(closes, 50)
    ema9 = _last_num(ema9_s)
    ema21 = _last_num(ema21_s)
    ema50 = _last_num(ema50_s)
    ema21_slope = 0.0
    valid21 = [v for v in ema21_s if v is not None]
    if len(valid21) >= 5 and valid21[-5]:
        ema21_slope = (valid21[-1] / valid21[-5] - 1.0) * 100.0
    rsi = ta.rsi(closes, 14)
    dif, dea, hist = ta.macd(closes)
    macd_hist = _last_num(hist)
    macd_prev = None
    valid_hist = [v for v in hist if v is not None]
    if len(valid_hist) >= 2:
        macd_prev = valid_hist[-2]

    bb = ta.bollinger(closes, 20, 2.0)
    widths = ta.bollinger_widths(closes, 20, 2.0)
    bb_width_pct = 50.0
    if len(widths) >= 10 and bb:
        bb_width_pct = ta.percentile_rank(widths[:-1], widths[-1])

    hh20, ll20 = ta.swing_levels(bars, 20)
    breakout = bool(hh20 and price > hh20 * 1.001)
    breakdown = bool(ll20 and price < ll20 * 0.999)
    dist_hh = _pct(price, hh20) if hh20 else 0.0
    dist_ll = _pct(price, ll20) if ll20 else 0.0

    # --- candle anatomy ------------------------------------------------
    bp_num = bp_den = 0.0
    for b in bars[-3:]:
        rng = float(b["h"]) - float(b["l"])
        val = (float(b["c"]) - float(b["l"])) / rng if rng > 0 else 0.5
        w = max(float(b.get("v") or 0.0), 1.0)
        bp_num += val * w
        bp_den += w
    buy_pressure = bp_num / bp_den if bp_den else 0.5

    rng = float(last_bar["h"]) - float(last_bar["l"])
    if rng > 0:
        upper_wick = (float(last_bar["h"]) - max(float(last_bar["o"]), float(last_bar["c"]))) / rng
        lower_wick = (min(float(last_bar["o"]), float(last_bar["c"])) - float(last_bar["l"])) / rng
        body = abs(float(last_bar["c"]) - float(last_bar["o"])) / rng
    else:
        upper_wick = lower_wick = body = 0.0
    consec_up, consec_down = ta.consecutive(closes)
    recent_low = min(lows[-3:]) if lows else price
    recent_high = max(highs[-3:]) if highs else price

    # --- VWAP / OBV ----------------------------------------------------
    vwap_dev = 0.0
    window = list(zip(highs[-24:], lows[-24:], closes[-24:], vols[-24:]))
    total_v = sum(x[3] for x in window)
    if total_v > 0:
        vwap = sum(((h + l + c) / 3.0) * v for h, l, c, v in window) / total_v
        vwap_dev = _pct(price, vwap)
    obv_slope = ta.obv_slope(bars, 12)

    range_pos24 = 0.0
    if high24 > low24:
        range_pos24 = (price - low24) / (high24 - low24) * 100.0

    spread = 0.0
    if bid > 0 and ask > 0 and ask >= bid:
        mid = (bid + ask) / 2.0
        if mid > 0:
            spread = (ask - bid) / mid * 100.0

    # --- BTC context ----------------------------------------------------
    btc_r15 = btc_r1h = 0.0
    if btc_bars and len(btc_bars) >= 13:
        bc = [float(b["c"]) for b in btc_bars]
        btc_r15 = _pct(bc[-1], bc[-4])
        btc_r1h = _pct(bc[-1], bc[-13])
    rel15 = r3 - btc_r15 if r3 is not None else 0.0
    rel1h = r12 - btc_r1h if r12 is not None else 0.0

    # --- 24h pulse extremes ---------------------------------------------
    day_up = {"move": 0.0, "ts": 0, "price": 0.0, "vol_mult": 0.0}
    day_down = {"move": 0.0, "ts": 0, "price": 0.0, "vol_mult": 0.0}
    start_i = max(21, len(bars) - 288)
    for i in range(start_i, len(bars)):
        prev = closes[i - 1]
        if prev <= 0 or vols[i] < 5_000:
            continue
        move = _pct(closes[i], prev)
        base_v = ta.median(vols[max(0, i - 21) : i]) or 1.0
        mult = vols[i] / base_v
        if move > day_up["move"]:
            day_up = {
                "move": move,
                "ts": int(bars[i]["ts"]),
                "price": closes[i],
                "vol_mult": mult,
            }
        if move < day_down["move"]:
            day_down = {
                "move": move,
                "ts": int(bars[i]["ts"]),
                "price": closes[i],
                "vol_mult": mult,
            }

    # --- regime ---------------------------------------------------------
    if ema9 and ema21 and ema50:
        if ema9 > ema21 > ema50 and price > ema9:
            trend = "多头"
        elif ema9 < ema21 < ema50 and price < ema9:
            trend = "空头"
        else:
            trend = "震荡"
    else:
        trend = "震荡"

    info = classify(base, ticker, meta, atr_pct)
    market = str(ticker.get("market") or "spot")
    market_label = "永续" if market == "swap" else "现货"
    tags = list(info["tags"])
    if market == "swap":
        if info.get("asset_class") == "stock" and len(tags) >= 2:
            tags.insert(2, "永续")
        else:
            tags.insert(0, "永续")

    micro_r5 = micro.get("r5m")
    micro_r1 = micro.get("r1m")
    micro_mult = micro.get("vol_mult")
    if micro_r5 is not None and abs(micro_r5) > 0.01:
        r5 = float(micro_r5)
    else:
        r5 = r1

    out.update(
        {
            "ready": True,
            "stale": bool(stale),
            "bar_ts": int(last_bar.get("ts") or 0),
            "bar_age": round(bar_age, 1),
            "r1": r1,
            "r2": r2,
            "r3": r3,
            "r5": r5,
            "r15": r3,
            "r30": r6,
            "r1h": r12,
            "r2h": r24,
            "r4h": r48,
            "micro_r1": micro_r1,
            "micro_r5": micro_r5,
            "micro_vol_mult": micro_mult,
            "vol_ratio": round(vol_ratio, 3),
            "vol_ratio_1h": round(vol_ratio_1h, 3),
            "vol_z": round(vol_z, 2),
            "atr_abs": atr_abs,
            "atr_pct": round(atr_pct, 3),
            "ema9": ema9,
            "ema21": ema21,
            "ema50": ema50,
            "ema21_slope": round(ema21_slope, 3),
            "rsi": round(rsi, 2) if rsi is not None else None,
            "macd_hist": macd_hist,
            "macd_prev": macd_prev,
            "bb_pct": round(bb["percent_b"] * 100.0, 1) if bb else 50.0,
            "bb_width": round(bb["width"], 3) if bb else 0.0,
            "bb_width_pct": round(bb_width_pct, 1),
            "hh20": hh20,
            "ll20": ll20,
            "dist_hh": round(dist_hh, 3),
            "dist_ll": round(dist_ll, 3),
            "breakout": breakout,
            "breakdown": breakdown,
            "buy_pressure": round(buy_pressure, 3),
            "upper_wick": round(upper_wick, 3),
            "lower_wick": round(lower_wick, 3),
            "body": round(body, 3),
            "consec_up": consec_up,
            "consec_down": consec_down,
            "recent_low": recent_low,
            "recent_high": recent_high,
            "vwap_dev": round(vwap_dev, 3),
            "obv_slope": round(obv_slope, 3),
            "range_pos24": round(range_pos24, 1),
            "spread": round(spread, 3),
            "btc_r15": round(btc_r15, 3),
            "btc_r1h": round(btc_r1h, 3),
            "rel15": round(rel15, 3),
            "rel1h": round(rel1h, 3),
            "day_up": day_up,
            "day_down": day_down,
            "trend": trend,
            "sector": info["sector"],
            "sector_label": info["sector_label"],
            "tier": info["tier"],
            "tier_label": info["tier_label"],
            "tags": tags,
            "market": market,
            "market_label": market_label,
            "asset_class": info.get("asset_class", "crypto"),
            "stock_name": info.get("stock_name"),
            "country": info.get("country"),
            "country_label": info.get("country_label"),
            "region": info.get("region"),
            "region_label": info.get("region_label"),
            "company": info.get("company"),
            "company_region": info.get("company_region"),
            "company_label": info.get("company_label"),
            "stock_sector": info.get("stock_sector"),
            "stock_sector_label": info.get("stock_sector_label"),
            "age_days": info["age_days"],
            "rank": info["rank"],
            "mcap": info["mcap"],
        }
    )
    return out
