"""Explainable pump / dump scoring for a 1-2 hour horizon.

The model is a weighted, rule-based ensemble of momentum, volume, structure,
trend, oscillator, relative-strength and liquidity features.  It is deliberately
transparent: every point has a component and a human-readable reason.
"""
from __future__ import annotations

import math
from typing import Optional

from .config import clamp


def _f(value: Optional[float], default: float = 0.0) -> float:
    return default if value is None else float(value)


def _part(parts: list[dict], key: str, label: str, value: float, maxv: float) -> None:
    parts.append(
        {
            "key": key,
            "label": label,
            "value": round(max(0.0, value), 1),
            "max": maxv,
        }
    )


def _reason(
    reasons: list[dict],
    text: str,
    sentiment: str = "info",
    weight: float = 1.0,
) -> None:
    for item in reasons:
        if item["text"] == text:
            return
    reasons.append({"text": text, "sentiment": sentiment, "weight": weight})


def _pump(f: dict) -> tuple[float, list[dict], list[dict], list[dict]]:
    parts: list[dict] = []
    reasons: list[dict] = []
    penalties: list[dict] = []
    score = 0.0

    r5, r15, r1h = _f(f.get("r5")), _f(f.get("r15")), _f(f.get("r1h"))
    vr, vol24 = _f(f.get("vol_ratio")), _f(f.get("vol24"))
    rsi = _f(f.get("rsi"), 50)
    bp = _f(f.get("buy_pressure"), 0.5)
    spread = _f(f.get("spread"))

    mom = clamp(r5 / 3.0, 0, 1) * 8 + clamp(r15 / 6.0, 0, 1) * 8 + clamp(r1h / 12.0, 0, 1) * 6
    _part(parts, "momentum", "短线动量", mom, 22)
    score += mom
    if r5 >= 1.2:
        _reason(reasons, f"5分钟拉升 +{r5:.2f}%", "up", 3.0)
    if r15 >= 3.0:
        _reason(reasons, f"15分钟 +{r15:.2f}%，短线加速", "up", 2.6)
    if r1h >= 5.0:
        _reason(reasons, f"1小时 +{r1h:.1f}%，趋势向上", "up", 2.2)

    vol_pts = clamp((vr - 1.0) / 4.0, 0, 1) * 18
    _part(parts, "volume", "量能放大", vol_pts, 18)
    score += vol_pts
    if vr >= 1.8:
        _reason(reasons, f"成交量放大至均量的 {vr:.1f} 倍", "up", 2.8)
    if _f(f.get("vol_z")) >= 2.0:
        _reason(reasons, f"量能 Z-Score {_f(f.get('vol_z')):.1f}，异常放量", "up", 1.8)

    if f.get("breakout"):
        bo = 10 + clamp(_f(f.get("dist_hh")) / 3.0, 0, 1) * 4
        _part(parts, "breakout", "突破结构", bo, 14)
        score += bo
        _reason(reasons, f"向上突破 20 周期高点 {_fmt_price(f.get('hh20'))}", "up", 3.2)
    elif _f(f.get("dist_hh")) > -0.8 and f.get("ready"):
        _part(parts, "breakout", "逼近前高", 5, 14)
        score += 5
        _reason(reasons, "价格逼近 20 周期高点，等待突破确认", "info", 1.2)

    trend = 0.0
    ema9, ema21, ema50 = f.get("ema9"), f.get("ema21"), f.get("ema50")
    if ema9 and f["price"] > ema9:
        trend += 2
    if ema9 and ema21 and ema9 > ema21:
        trend += 3
    if ema21 and ema50 and ema21 > ema50:
        trend += 3
    if _f(f.get("ema21_slope")) > 0:
        trend += 2
    _part(parts, "trend", "均线趋势", trend, 10)
    score += trend
    if trend >= 8:
        _reason(reasons, "EMA9/21/50 多头排列", "up", 1.6)

    if rsi is not None:
        if 52 <= rsi <= 70:
            rsi_pts = 8
        elif 45 <= rsi < 52:
            rsi_pts = 4
        elif 70 < rsi <= 80:
            rsi_pts = 4
        elif rsi > 80:
            rsi_pts = 0
        else:
            rsi_pts = 1
        _part(parts, "rsi", "RSI 位置", rsi_pts, 8)
        score += rsi_pts
        if 52 <= rsi <= 68:
            _reason(reasons, f"RSI {rsi:.0f}，仍有上行空间", "up", 1.0)
        if rsi > 80:
            score -= 6
            penalties.append({"text": f"RSI {rsi:.0f} 严重超买，追高易吃回撤", "value": -6})

    hist, prev = f.get("macd_hist"), f.get("macd_prev")
    if hist is not None:
        if hist > 0 and prev is not None and hist > prev:
            macd_pts = 8
        elif hist > 0:
            macd_pts = 4
        elif prev is not None and hist > prev:
            macd_pts = 2
        else:
            macd_pts = 0
        _part(parts, "macd", "MACD 动能", macd_pts, 8)
        score += macd_pts
        if macd_pts >= 6:
            _reason(reasons, "MACD 红柱放大，动能增强", "up", 1.4)

    press = clamp((bp - 0.5) * 12.0, 0, 6)
    _part(parts, "pressure", "主动买盘", press, 6)
    score += press
    if bp >= 0.62:
        _reason(reasons, f"近 3 根 5m K 线买盘占比 {bp * 100:.0f}%", "up", 1.5)

    rel = clamp(_f(f.get("rel15")) / 4.0, -1, 1) * 3 + clamp(_f(f.get("rel1h")) / 8.0, -1, 1) * 3
    _part(parts, "relative", "相对 BTC", rel, 6)
    score += rel
    if _f(f.get("rel15")) >= 2.0:
        _reason(reasons, f"15分钟跑赢 BTC {_f(f.get('rel15')):.1f}%", "up", 1.4)

    liq = 0.0
    if vol24 >= 5_000_000 and spread <= 0.5:
        liq = 4
    elif vol24 >= 1_000_000 and spread <= 1.0:
        liq = 3
    elif vol24 >= 300_000:
        liq = 2
    _part(parts, "liquidity", "流动性", liq, 4)
    score += liq
    if spread > 1.0:
        penalties.append({"text": f"买卖价差 {spread:.2f}%，盘口偏薄", "value": -2})

    if _f(f.get("bb_width_pct"), 50) <= 20 and f.get("breakout"):
        _part(parts, "squeeze", "布林收口突破", 4, 4)
        score += 4
        _reason(reasons, "布林带收口后向上突破，波动率扩张", "up", 2.0)

    chg24 = _f(f.get("chg24"))
    bg = clamp(chg24 / 20.0, 0, 1) * 5
    _part(parts, "background", "24h 背景", bg, 5)
    score += bg
    if chg24 >= 8:
        _reason(reasons, f"24h +{chg24:.1f}%，处于强势背景", "up", 1.2)

    # penalties / risk controls
    if r1h > 25:
        score -= 8
        penalties.append({"text": f"1小时已涨 {r1h:.0f}%，追高回撤风险大", "value": -8})
    if _f(f.get("upper_wick")) > 0.55 and r5 > 2:
        score -= 4
        penalties.append({"text": "最新 K 线上影线过长，上方抛压明显", "value": -4})
    if chg24 <= -30 and r15 < 1:
        score -= 6
        penalties.append({"text": "24h 深度下跌，逆势抄底胜率偏低", "value": -6})
    if f.get("stale"):
        score -= 6
        penalties.append({"text": "行情数据延迟，信号可信度下降", "value": -6})

    return clamp(score, 0, 100), parts, reasons, penalties


def _dump(f: dict) -> tuple[float, list[dict], list[dict], list[dict]]:
    parts: list[dict] = []
    reasons: list[dict] = []
    penalties: list[dict] = []
    score = 0.0

    r5, r15, r1h = _f(f.get("r5")), _f(f.get("r15")), _f(f.get("r1h"))
    vr, vol24 = _f(f.get("vol_ratio")), _f(f.get("vol24"))
    rsi = _f(f.get("rsi"), 50)
    bp = _f(f.get("buy_pressure"), 0.5)
    spread = _f(f.get("spread"))

    mom = clamp(-r5 / 3.0, 0, 1) * 8 + clamp(-r15 / 6.0, 0, 1) * 8 + clamp(-r1h / 12.0, 0, 1) * 6
    _part(parts, "momentum", "短线动量", mom, 22)
    score += mom
    if r5 <= -1.2:
        _reason(reasons, f"5分钟 {r5:.2f}%", "down", 3.0)
    if r15 <= -3.0:
        _reason(reasons, f"15分钟 {r15:.2f}%，跌势加速", "down", 2.6)
    if r1h <= -5.0:
        _reason(reasons, f"1小时 {r1h:.1f}%，趋势向下", "down", 2.2)

    vol_pts = clamp((vr - 1.0) / 4.0, 0, 1) * 18
    _part(parts, "volume", "放量下杀", vol_pts, 18)
    score += vol_pts
    if vr >= 1.8:
        _reason(reasons, f"下跌伴随 {vr:.1f} 倍放量，抛压真实", "down", 2.8)

    if f.get("breakdown"):
        bd = 10 + clamp(-_f(f.get("dist_ll")) / 3.0, 0, 1) * 4
        _part(parts, "breakdown", "破位结构", bd, 14)
        score += bd
        _reason(reasons, f"向下跌破 20 周期低点 {_fmt_price(f.get('ll20'))}", "down", 3.2)
    elif abs(_f(f.get("dist_ll"))) < 0.8 and f.get("ready"):
        _part(parts, "breakdown", "逼近前低", 5, 14)
        score += 5
        _reason(reasons, "价格逼近 20 周期低点，注意破位风险", "warn", 1.2)

    trend = 0.0
    ema9, ema21, ema50 = f.get("ema9"), f.get("ema21"), f.get("ema50")
    if ema9 and f["price"] < ema9:
        trend += 2
    if ema9 and ema21 and ema9 < ema21:
        trend += 3
    if ema21 and ema50 and ema21 < ema50:
        trend += 3
    if _f(f.get("ema21_slope")) < 0:
        trend += 2
    _part(parts, "trend", "均线趋势", trend, 10)
    score += trend
    if trend >= 8:
        _reason(reasons, "EMA9/21/50 空头排列", "down", 1.6)

    if rsi is not None:
        if 30 <= rsi <= 48:
            rsi_pts = 8
        elif 48 < rsi <= 55:
            rsi_pts = 4
        elif 22 <= rsi < 30:
            rsi_pts = 4
        elif rsi < 18:
            rsi_pts = 0
        else:
            rsi_pts = 1
        _part(parts, "rsi", "RSI 位置", rsi_pts, 8)
        score += rsi_pts
        if 32 <= rsi <= 48:
            _reason(reasons, f"RSI {rsi:.0f}，下行空间尚未耗尽", "down", 1.0)
        if rsi < 20:
            score -= 8
            penalties.append({"text": f"RSI {rsi:.0f} 严重超卖，随时可能技术性反抽", "value": -8})

    hist, prev = f.get("macd_hist"), f.get("macd_prev")
    if hist is not None:
        if hist < 0 and prev is not None and hist < prev:
            macd_pts = 8
        elif hist < 0:
            macd_pts = 4
        elif prev is not None and hist < prev:
            macd_pts = 2
        else:
            macd_pts = 0
        _part(parts, "macd", "MACD 动能", macd_pts, 8)
        score += macd_pts
        if macd_pts >= 6:
            _reason(reasons, "MACD 绿柱放大，下行动能增强", "down", 1.4)

    press = clamp((0.5 - bp) * 12.0, 0, 6)
    _part(parts, "pressure", "主动卖盘", press, 6)
    score += press
    if bp <= 0.38:
        _reason(reasons, f"近 3 根 5m K 线卖盘占比 {100 - bp * 100:.0f}%", "down", 1.5)

    rel = clamp(-_f(f.get("rel15")) / 4.0, -1, 1) * 3 + clamp(-_f(f.get("rel1h")) / 8.0, -1, 1) * 3
    _part(parts, "relative", "相对 BTC", rel, 6)
    score += rel
    if _f(f.get("rel15")) <= -2.0:
        _reason(reasons, f"15分钟跑输 BTC {abs(_f(f.get('rel15'))):.1f}%", "down", 1.4)

    liq = 0.0
    if vol24 >= 5_000_000 and spread <= 0.5:
        liq = 4
    elif vol24 >= 1_000_000 and spread <= 1.0:
        liq = 3
    elif vol24 >= 300_000:
        liq = 2
    _part(parts, "liquidity", "流动性", liq, 4)
    score += liq
    if spread > 1.0:
        penalties.append({"text": f"买卖价差 {spread:.2f}%，盘口偏薄", "value": -2})

    if _f(f.get("bb_width_pct"), 50) <= 20 and f.get("breakdown"):
        _part(parts, "squeeze", "布林收口破位", 4, 4)
        score += 4
        _reason(reasons, "布林带收口后向下破位，波动率扩张", "down", 2.0)

    chg24 = _f(f.get("chg24"))
    bg = clamp(-chg24 / 20.0, 0, 1) * 5
    _part(parts, "background", "24h 背景", bg, 5)
    score += bg
    if chg24 <= -8:
        _reason(reasons, f"24h {chg24:.1f}%，处于弱势背景", "down", 1.2)

    regime = 0.0
    if chg24 <= -20 and r1h <= -2:
        regime += 8
        _reason(reasons, f"24h {chg24:.1f}% 且 1 小时仍跌 {abs(r1h):.1f}%，下跌趋势未止", "down", 3.0)
    if chg24 <= -15 and _f(f.get("range_pos24"), 50) <= 25:
        regime += 4
        _reason(reasons, "价格处于 24h 低位区，反弹乏力", "warn", 1.8)
    if regime:
        _part(parts, "regime", "瀑布背景", regime, 12)
        score += regime

    if chg24 <= -20 and r15 <= -2 and vr >= 2:
        score += 8
        _reason(reasons, "24h 暴跌后仍在放量下杀，瀑布延续形态", "warn", 3.4)
    if -1.5 <= _f(f.get("dist_hh")) <= 0.5 and _f(f.get("upper_wick")) > 0.4 and r5 < 0:
        score += 4
        _reason(reasons, "冲高回落，前高附近出现拒绝", "down", 1.8)
    if _f(f.get("lower_wick")) > 0.55 and r5 < -2:
        score -= 4
        penalties.append({"text": "最新 K 线下影线过长，低位有承接盘", "value": -4})
    if chg24 <= -35 and r5 > 2:
        score -= 10
        penalties.append({"text": "24h 已暴跌，出现超跌反抽，追空风险高", "value": -10})
    if f.get("stale"):
        score -= 6
        penalties.append({"text": "行情数据延迟，信号可信度下降", "value": -6})

    return clamp(score, 0, 100), parts, reasons, penalties


def _fmt_price(value: Optional[float]) -> str:
    if not value:
        return "-"
    value = float(value)
    if value >= 1000:
        return f"{value:,.0f}"
    if value >= 1:
        return f"{value:.3f}"
    if value >= 0.01:
        return f"{value:.5f}"
    return f"{value:.7f}"


def _levels(f: dict, direction: str, expected: float) -> dict:
    price = _f(f.get("price"))
    atr = _f(f.get("atr_pct"))
    if direction in ("pump", "watch_up"):
        invalidation = _f(f.get("recent_low"))
        if not invalidation or invalidation >= price:
            invalidation = price * (1 - max(atr * 0.8, 0.8) / 100.0)
        t1 = price * (1 + expected / 100.0 * 0.55)
        t2 = price * (1 + expected / 100.0)
        risk = (price - invalidation) / price * 100.0 if price else 0.0
        reward = (t1 - price) / price * 100.0 if price else 0.0
        return {
            "side": "up",
            "invalidation": invalidation,
            "target1": t1,
            "target2": t2,
            "stop_pct": round(risk, 2),
            "target_pct": round(expected, 2),
            "rr": round(reward / risk, 2) if risk > 0 else None,
        }
    if direction in ("dump", "watch_down"):
        invalidation = _f(f.get("recent_high"))
        if not invalidation or invalidation <= price:
            invalidation = price * (1 + max(atr * 0.8, 0.8) / 100.0)
        t1 = price * (1 - expected / 100.0 * 0.55)
        t2 = price * (1 - expected / 100.0)
        risk = (invalidation - price) / price * 100.0 if price else 0.0
        reward = (price - t1) / price * 100.0 if price else 0.0
        return {
            "side": "down",
            "invalidation": invalidation,
            "target1": t1,
            "target2": t2,
            "stop_pct": round(risk, 2),
            "target_pct": round(expected, 2),
            "rr": round(reward / risk, 2) if risk > 0 else None,
        }
    sigma = max(atr * math.sqrt(24), 0.8)
    return {
        "side": "flat",
        "invalidation": None,
        "target1": price * (1 + sigma / 100.0),
        "target2": price * (1 - sigma / 100.0),
        "stop_pct": None,
        "target_pct": round(sigma, 2),
        "rr": None,
    }


def score(f: dict, threshold: float = 55.0, watch: float = 45.0) -> dict:
    pump, p_parts, p_reasons, p_pen = _pump(f)
    dump, d_parts, d_reasons, d_pen = _dump(f)

    # In a confirmed crash regime, a slightly lower bar is appropriate:
    # a -25% day that is still making lower lows is a persistent dump.
    crash_regime = _f(f.get("chg24")) <= -20 and _f(f.get("r1h")) <= -2
    pump_regime = _f(f.get("chg24")) >= 20 and _f(f.get("r1h")) >= 2
    dump_bar = threshold - 5 if crash_regime else threshold
    pump_bar = threshold - 3 if pump_regime else threshold

    if pump >= pump_bar and pump >= dump + 8:
        direction = "pump"
        tone = "up"
        label = "拉升预警"
    elif dump >= dump_bar and dump >= pump + 8:
        direction = "dump"
        tone = "down"
        label = "下砸预警"
    elif max(pump, dump) >= watch:
        direction = "watch"
        tone = "warn"
        label = "观察"
    else:
        direction = "neutral"
        tone = "muted"
        label = "中性"

    top_score = max(pump, dump)
    atr = _f(f.get("atr_pct"))
    sigma = atr * math.sqrt(24) if atr else 1.0
    expected = clamp(0.45 * sigma + 0.55 * abs(_f(f.get("r1h"))), 0.6, 15.0)
    if direction == "watch":
        expected *= 0.8

    if direction == "pump":
        reasons = p_reasons + d_reasons[:1]
        parts = p_parts
        penalties = p_pen + d_pen
    elif direction == "dump":
        reasons = d_reasons + p_reasons[:1]
        parts = d_parts
        penalties = d_pen + p_pen
    else:
        reasons = (p_reasons if pump >= dump else d_reasons)[:]
        parts = p_parts if pump >= dump else d_parts
        penalties = p_pen + d_pen

    # background tags as reasons
    if f.get("age_days") is not None and f["age_days"] <= 30:
        _reason(reasons, f"上市仅 {f['age_days']:.0f} 天，盘口薄，容易出现急拉急砸", "warn", 2.4)
    elif f.get("age_days") is not None and f["age_days"] <= 90:
        _reason(reasons, f"次新币（上市 {f['age_days']:.0f} 天），波动通常偏大", "info", 1.0)
    if f.get("tier") in ("micro", "small") and _f(f.get("vol24")) < 500_000:
        _reason(reasons, "成交额偏低，滑点与插针风险较高", "warn", 1.8)
    if f.get("sector") == "meme":
        _reason(reasons, "Meme 板块由情绪与资金驱动，脉冲行情多", "info", 0.9)
    if f.get("sector") in ("ai", "depin", "rwa"):
        _reason(reasons, f"{f.get('sector_label')} 叙事板块，易受消息面脉冲影响", "info", 0.7)

    reasons.sort(key=lambda x: -x["weight"])
    reasons = reasons[:6]
    for r in reasons:
        r["weight"] = round(r["weight"], 1)

    side = direction
    if direction == "watch":
        side = "watch_up" if pump >= dump else "watch_down"
    levels = _levels(f, side, expected)

    if direction == "pump":
        narrative = (
            f"短线上行动能占优，现价 {_fmt_price(f.get('price'))}。"
            f"若守住 {_fmt_price(levels['invalidation'])}，未来 1–2 小时有望上探 "
            f"{_fmt_price(levels['target1'])}–{_fmt_price(levels['target2'])}。"
        )
    elif direction == "dump":
        narrative = (
            f"短线抛压占优，现价 {_fmt_price(f.get('price'))}。"
            f"若反抽不过 {_fmt_price(levels['invalidation'])}，未来 1–2 小时可能下探 "
            f"{_fmt_price(levels['target1'])}–{_fmt_price(levels['target2'])}。"
        )
    elif direction == "watch":
        narrative = (
            f"多空信号接近（拉升 {pump:.0f} / 下砸 {dump:.0f}），暂未形成方向性优势。"
            f"等待放量突破 {_fmt_price(f.get('hh20'))} 或跌破 {_fmt_price(f.get('ll20'))} 再确认。"
        )
    else:
        narrative = "当前动量与量能都不足以形成 1–2 小时级别的方向信号，建议观望。"

    risk = "低"
    if f.get("tier") in ("micro", "small") or _f(f.get("vol24")) < 1_000_000:
        risk = "高"
    elif _f(f.get("atr_pct")) >= 3 or abs(_f(f.get("chg24"))) >= 15:
        risk = "中高"
    elif _f(f.get("atr_pct")) >= 1.5:
        risk = "中"

    return {
        "pump": round(pump, 1),
        "dump": round(dump, 1),
        "score": round(top_score, 1),
        "direction": direction,
        "direction_label": {"pump": "拉升", "dump": "下砸", "watch": "观察", "neutral": "中性"}[direction],
        "signal_label": label,
        "tone": tone,
        "bias": "up" if pump > dump else "down" if dump > pump else "flat",
        "expected": round(expected, 2),
        "horizon": "1–2 小时",
        "reasons": reasons,
        "pump_parts": p_parts,
        "dump_parts": d_parts,
        "parts": parts,
        "penalties": penalties,
        "levels": levels,
        "narrative": narrative,
        "risk": risk,
        "threshold": threshold,
    }
