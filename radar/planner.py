"""Plausible order levels: entry zone, stop, targets and position size.

The output is a *reference plan* derived from the signal, ATR, structure and
the user's risk settings.  It is not investment advice and it does not know
the user's full portfolio, taxes, funding costs or liquidation rules.
"""
from __future__ import annotations

from typing import Optional

from .config import Settings, clamp

_STOP_MIN = 0.6   # percent, avoids absurd position size on a 0.1% stop


def _f(value, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _safe_price(value: float) -> Optional[float]:
    if value is None or value <= 0:
        return None
    return float(value)


def _long_stop(entry_low: float, candidates: list[float]) -> float:
    valid = [c for c in candidates if c and 0 < c < entry_low]
    return max(valid) if valid else entry_low * 0.99


def _short_stop(entry_high: float, candidates: list[float]) -> float:
    valid = [c for c in candidates if c and c > entry_high]
    return min(valid) if valid else entry_high * 1.01


def _spot_reduce(
    plan: dict,
    price: float,
    atr: float,
    levels: dict,
    ema9: float,
    hh20: float,
    ll20: float,
    notes: list[str],
) -> None:
    """A spot holder cannot short; show a rebound-reduce zone and downside refs."""
    anchor = ema9 if ema9 > price * 1.002 else price * 1.01
    entry_low = min(max(price * 1.006, anchor), price * 1.035)
    upper = hh20 if hh20 > price * 1.01 else price * 1.04
    entry_high = max(entry_low * 1.012, min(price * 1.045, max(upper, entry_low * 1.01)))
    if entry_high <= entry_low:
        entry_high = entry_low * 1.012
    stop = max(
        entry_high * 1.018,
        hh20 * 1.005 if hh20 > entry_high else entry_high * 1.025,
    )
    target1 = _f(levels.get("target1"))
    target2 = _f(levels.get("target2"))
    tp1 = target1 if 0 < target1 < price * 0.995 else price * (1 - max(atr * 1.2, 1.5) / 100.0)
    tp2 = target2 if 0 < target2 < tp1 * 0.995 else tp1 * (1 - max(atr * 1.2, 1.5) / 100.0)
    plan.update(
        {
            "entry_low": round(entry_low, 10),
            "entry_high": round(entry_high, 10),
            "entry_mid": round((entry_low + entry_high) / 2.0, 10),
            "stop": round(stop, 10),
            "tp1": round(tp1, 10),
            "tp2": round(tp2, 10),
            "tp3": None,
            "stop_pct": round((stop - price) / price * 100.0, 2) if price else None,
        }
    )
    plan["trigger"] = (
        f"反弹到 {entry_low:.8g}–{entry_high:.8g} 分批减仓；"
        f"跌破 {ll20:.8g} 直接减仓，不补仓" if ll20 > 0 else
        f"反弹到 {entry_low:.8g}–{entry_high:.8g} 分批减仓；跌破结构直接减仓"
    )
    notes.append("现货不能开空；这里的“止损”是反弹失效/持仓离场参考")


def _targets_long(entry: float, stop: float, levels: dict, expected: float) -> tuple[float, float, float]:
    risk = max(entry - stop, entry * 0.002)
    structural1 = _f(levels.get("target1"))
    structural2 = _f(levels.get("target2"))
    tp1 = max(structural1, entry + risk * 1.4)
    tp2 = max(structural2, entry + risk * 2.4, tp1 * 1.004)
    tp3 = max(entry + risk * 3.4, tp2 * 1.004)
    if expected > 0:
        tp2 = max(tp2, entry * (1 + expected / 100.0 * 0.9))
    return tp1, tp2, tp3


def _targets_short(entry: float, stop: float, levels: dict, expected: float) -> tuple[float, float, float]:
    risk = max(stop - entry, entry * 0.002)
    structural1 = _f(levels.get("target1"), entry * 2)
    structural2 = _f(levels.get("target2"), entry * 2)
    tp1 = min(structural1 if structural1 > 0 else entry - risk * 1.4, entry - risk * 1.4)
    tp2 = min(structural2 if structural2 > 0 else entry - risk * 2.4, entry - risk * 2.4, tp1 * 0.996)
    tp3 = min(entry - risk * 3.4, tp2 * 0.996)
    if expected > 0:
        tp2 = min(tp2, entry * (1 - expected / 100.0 * 0.9))
    return tp1, tp2, tp3


def _risk_quality(score: float, rr1: float, risk_tag: str) -> str:
    if score >= 70 and rr1 >= 1.5 and risk_tag in ("低", "中"):
        return "A"
    if score >= 60 and rr1 >= 1.2:
        return "B"
    return "C"


def build(f: dict, sc: dict, settings: Settings) -> dict:
    market = str(f.get("market") or "spot")
    is_swap = market == "swap"
    price = _f(f.get("price"))
    atr = max(_f(f.get("atr_pct"), 0.8), 0.3)
    levels = sc.get("levels") or {}
    score = _f(sc.get("score"))
    expected = _f(sc.get("expected"))
    direction = sc.get("direction") or "neutral"
    risk_tag = sc.get("risk") or "中"
    equity = max(0.0, _f(settings.account_equity))
    risk_pct = clamp(_f(settings.risk_pct, 1.0), 0.1, 5.0)
    leverage = clamp(_f(settings.leverage, 1.0), 1.0, 20.0) if is_swap else 1.0
    hh20 = _f(f.get("hh20"))
    ll20 = _f(f.get("ll20"))
    ema9 = _f(f.get("ema9"))
    ema21 = _f(f.get("ema21"))
    recent_low = _f(f.get("recent_low"))
    recent_high = _f(f.get("recent_high"))
    rsi = _f(f.get("rsi"), 50)
    r1h = _f(f.get("r1h"))
    vol_ratio = _f(f.get("vol_ratio"))
    notes: list[str] = []

    plan: dict = {
        "action": "wait",
        "action_label": "观望",
        "side": "none",
        "setup": "等待确认",
        "order_type": "不下单",
        "quality": "C",
        "entry_low": None,
        "entry_high": None,
        "entry_mid": None,
        "stop": None,
        "tp1": None,
        "tp2": None,
        "tp3": None,
        "rr1": None,
        "rr2": None,
        "stop_pct": None,
        "risk_amount": 0.0,
        "position_usdt": 0.0,
        "qty": 0.0,
        "margin_usdt": 0.0,
        "leverage": round(leverage, 2),
        "trigger": "",
        "invalidation": "",
        "time_stop": "2 小时内未按预期运行则退出，不扛单",
        "notes": notes,
        "account_equity": round(equity, 2),
        "risk_pct": round(risk_pct, 2),
        "conditional": False,
    }

    if price <= 0 or direction in ("neutral",):
        plan["trigger"] = "等待多空信号形成共振"
        plan["invalidation"] = "无"
        notes.append("当前没有足够的方向优势，空仓等待也是仓位")
        return _finish(plan, f, sc)

    if direction == "watch":
        bias = sc.get("bias") or "flat"
        if bias == "up":
            plan["action_label"] = "观望/等突破"
            plan["setup"] = "突破后做多（条件单）"
            plan["order_type"] = "条件单：突破确认后执行"
            plan["side"] = "long"
            trigger_level = hh20 if hh20 > 0 else price * 1.01
            entry_low = trigger_level * 0.998
            entry_high = trigger_level * 1.004
            stop = _long_stop(
                entry_low,
                [
                    recent_low,
                    trigger_level * (1 - max(atr * 0.8, 0.9) / 100.0),
                ],
            )
            entry_mid = (entry_low + entry_high) / 2.0
            stop = min(stop, entry_mid * (1 - _STOP_MIN / 100.0))
            tp1, tp2, tp3 = _targets_long(entry_mid, stop, levels, expected)
            _fill_position(
                plan, market, equity, risk_pct, leverage,
                entry_low, entry_high, entry_mid, stop, tp1, tp2, tp3, notes,
            )
            plan["conditional"] = True
            plan["trigger"] = (
                f"5m 收盘站上 {trigger_level:.8g} 且量比 ≥1.5；"
                f"回踩 {entry_low:.8g} 不破再进"
            )
            plan["invalidation"] = f"5m 收盘跌回 {stop:.8g} 下方，条件失效"
            notes.append("当前仍是观察信号：以上是触发后的条件计划，未触发不要提前下单")
        elif bias == "down" and is_swap:
            plan["action_label"] = "观望/等破位"
            plan["setup"] = "跌破后做空（条件单）"
            plan["order_type"] = "条件单：跌破确认后执行"
            plan["side"] = "short"
            trigger_level = ll20 if ll20 > 0 else price * 0.99
            entry_low = trigger_level * 0.996
            entry_high = trigger_level * 1.002
            stop = _short_stop(
                entry_high,
                [
                    recent_high,
                    trigger_level * (1 + max(atr * 0.8, 0.9) / 100.0),
                ],
            )
            entry_mid = (entry_low + entry_high) / 2.0
            stop = max(stop, entry_mid * (1 + _STOP_MIN / 100.0))
            tp1, tp2, tp3 = _targets_short(entry_mid, stop, levels, expected)
            _fill_position(
                plan, market, equity, risk_pct, leverage,
                entry_low, entry_high, entry_mid, stop, tp1, tp2, tp3, notes,
            )
            plan["conditional"] = True
            plan["trigger"] = (
                f"5m 收盘跌破 {trigger_level:.8g} 且量比 ≥1.5；"
                f"反抽 {entry_high:.8g} 不过再进"
            )
            plan["invalidation"] = f"5m 收盘站回 {stop:.8g} 上方，条件失效"
            notes.append("当前仍是观察信号：以上是触发后的条件计划，未触发不要提前下单")
        elif bias == "down":
            plan["action"] = "avoid"
            plan["action_label"] = "观望/减仓"
            plan["setup"] = "跌破后减仓"
            plan["order_type"] = "不下单，管理已有持仓"
            _spot_reduce(plan, price, atr, levels, ema9, hh20, ll20, notes)
            trigger_level = ll20 if ll20 > 0 else price * 0.99
            plan["trigger"] = (
                f"5m 收盘跌破 {trigger_level:.8g} 且量比 ≥1.5，持有现货应减仓；"
                f"反弹到 {plan['entry_low']:.8g}–{plan['entry_high']:.8g} 也减仓；现货不能直接做空"
            )
            plan["invalidation"] = f"重新站上 {hh20:.8g}" if hh20 else "结构反转"
            notes.append("现货不能直接做空；下跌信号只用于减仓和止损管理")
        else:
            plan["trigger"] = "等待放量突破 20 周期高点或跌破 20 周期低点"
            plan["invalidation"] = "无明确方向"
            notes.append("当前多空接近，空仓等待也是仓位")
        return _finish(plan, f, sc)

    if direction == "dump" and not is_swap:
        plan["action"] = "avoid"
        plan["action_label"] = "观望/减仓"
        plan["side"] = "none"
        plan["setup"] = "反弹减仓"
        plan["order_type"] = "不下单，管理已有持仓"
        _spot_reduce(plan, price, atr, levels, ema9, hh20, ll20, notes)
        plan["invalidation"] = f"重新站上 {hh20:.8g} 才解除弱势" if hh20 else "结构反转"
        notes.append("现货不能直接做空；这个信号只用于持仓风险管理")
        notes.append("若想做空，需要 USDT 永续合约，并自行承担资金费率与强平风险")
        return _finish(plan, f, sc)

    if direction == "pump":
        plan["action"] = "long"
        plan["side"] = "long"
        plan["action_label"] = "做多"
        breakout = bool(f.get("breakout")) or (hh20 and price >= hh20 * 0.998)
        overextended = rsi > 78 or r1h > 18
        if breakout and not overextended:
            plan["setup"] = "突破追多"
            plan["order_type"] = "突破确认后限价/市价"
            trigger_level = hh20 if hh20 else price
            entry_low = max(price * 0.996, trigger_level * 0.998)
            entry_high = price * 1.003
            stop = _long_stop(
                entry_low,
                [
                    recent_low,
                    trigger_level * (1 - max(atr * 0.8, 0.9) / 100.0),
                ],
            )
            plan["trigger"] = (
                f"5m 收盘站稳 {trigger_level:.8g} 上方且量比 ≥1.5；"
                f"回踩 {entry_low:.8g} 不破再进，不追第一根"
            )
        else:
            plan["setup"] = "回踩接多" if not overextended else "不追高，等回踩"
            plan["order_type"] = "限价分批"
            anchor = ema9 if ema9 > 0 else price * 0.99
            entry_high = min(price * 0.998, anchor * 1.004)
            entry_low = max(
                entry_high * (1 - max(atr * 0.55, 0.6) / 100.0),
                ema21 * 0.998 if ema21 > 0 else entry_high * 0.985,
            )
            if entry_low >= entry_high:
                entry_low = entry_high * (1 - max(atr * 0.4, 0.5) / 100.0)
            stop = _long_stop(
                entry_low,
                [
                    recent_low,
                    entry_low * (1 - max(atr * 0.8, 0.9) / 100.0),
                ],
            )
            plan["trigger"] = (
                f"回踩 {entry_low:.8g}–{entry_high:.8g} 区间止跌，"
                f"5m 收阳 + 买盘回升；跌破止损区不接"
            )
            if overextended:
                notes.append("RSI/短线涨幅偏热，不建议追高，等回踩 EMA 再考虑")
        entry_mid = (entry_low + entry_high) / 2.0
        stop = min(stop, entry_mid * (1 - _STOP_MIN / 100.0))
        tp1, tp2, tp3 = _targets_long(entry_mid, stop, levels, expected)
        _fill_position(plan, market, equity, risk_pct, leverage, entry_low, entry_high, entry_mid, stop, tp1, tp2, tp3, notes)
        plan["invalidation"] = f"5m 收盘跌破 {stop:.8g}，或 2 小时不涨反跌"
        return _finish(plan, f, sc)

    if direction == "dump":
        plan["action"] = "short"
        plan["side"] = "short"
        plan["action_label"] = "做空"
        setup_breakdown = bool(f.get("breakdown")) or (ll20 and price <= ll20 * 1.002)
        overextended = rsi < 20 or r1h < -18
        if setup_breakdown and not overextended:
            plan["setup"] = "跌破追空"
            plan["order_type"] = "跌破确认后限价/市价"
            trigger_level = ll20 if ll20 else price
            entry_low = price * 0.997
            entry_high = max(price * 1.003, trigger_level * 1.002)
            stop = _short_stop(
                entry_high,
                [
                    recent_high,
                    trigger_level * (1 + max(atr * 0.8, 0.9) / 100.0),
                ],
            )
            plan["trigger"] = (
                f"5m 收盘跌破 {trigger_level:.8g} 且量比 ≥1.5；"
                f"反抽 {entry_high:.8g} 不过再进"
            )
        else:
            plan["setup"] = "反弹做空" if not overextended else "不追空，等反抽"
            plan["order_type"] = "限价分批"
            anchor = ema9 if ema9 > 0 else price * 1.01
            entry_low = max(price * 1.001, anchor * 0.999)
            entry_high = max(
                entry_low * 1.003,
                price * (1 + max(atr * 0.6, 0.6) / 100.0),
            )
            if ema21 > 0:
                entry_high = min(entry_high, ema21 * 1.006)
            if entry_high <= entry_low:
                entry_high = entry_low * 1.004
            stop = _short_stop(
                entry_high,
                [
                    recent_high,
                    entry_high * (1 + max(atr * 0.8, 0.9) / 100.0),
                ],
            )
            plan["trigger"] = (
                f"反弹到 {entry_low:.8g}–{entry_high:.8g} 出现上影线/卖盘，"
                f"5m 收阴再进；突破止损区不追"
            )
            if overextended:
                notes.append("RSI 超卖/跌幅过大，追空容易吃反抽，等反弹再看")
        entry_mid = (entry_low + entry_high) / 2.0
        stop = max(stop, entry_mid * (1 + _STOP_MIN / 100.0))
        tp1, tp2, tp3 = _targets_short(entry_mid, stop, levels, expected)
        _fill_position(plan, market, equity, risk_pct, leverage, entry_low, entry_high, entry_mid, stop, tp1, tp2, tp3, notes)
        plan["invalidation"] = f"5m 收盘站上 {stop:.8g}，或 2 小时不跌反涨"
        return _finish(plan, f, sc)

    return _finish(plan, f, sc)


def _fill_position(
    plan: dict,
    market: str,
    equity: float,
    risk_pct: float,
    leverage: float,
    entry_low: float,
    entry_high: float,
    entry_mid: float,
    stop: float,
    tp1: float,
    tp2: float,
    tp3: float,
    notes: list[str],
) -> None:
    is_swap = market == "swap"
    risk_amount = equity * risk_pct / 100.0
    stop_dist = abs(entry_mid - stop)
    stop_pct = stop_dist / entry_mid * 100.0 if entry_mid else 0.0
    if stop_dist <= 0:
        notes.append("止损距离为 0，计划无效")
        return
    qty = risk_amount / stop_dist
    notional = qty * entry_mid
    cap = equity * (leverage if is_swap else 1.0)
    capped = False
    if cap > 0 and notional > cap:
        notional = cap
        qty = notional / entry_mid
        capped = True
    actual_risk = qty * stop_dist
    margin = notional / leverage if is_swap else notional
    long = plan["side"] == "long"
    rr1 = ((tp1 - entry_mid) / stop_dist) if long else ((entry_mid - tp1) / stop_dist)
    rr2 = ((tp2 - entry_mid) / stop_dist) if long else ((entry_mid - tp2) / stop_dist)
    plan.update(
        {
            "entry_low": round(entry_low, 10),
            "entry_high": round(entry_high, 10),
            "entry_mid": round(entry_mid, 10),
            "stop": round(stop, 10),
            "tp1": round(tp1, 10),
            "tp2": round(tp2, 10),
            "tp3": round(tp3, 10),
            "rr1": round(max(rr1, 0), 2),
            "rr2": round(max(rr2, 0), 2),
            "stop_pct": round(stop_pct, 2),
            "risk_amount": round(actual_risk, 2),
            "position_usdt": round(notional, 2),
            "qty": round(qty, 8),
            "margin_usdt": round(margin, 2),
            "capped": capped,
        }
    )
    if capped:
        notes.append("按杠杆/资金上限压缩了仓位，实际风险低于设定值")
    if stop_pct > 8:
        notes.append(f"止损距离 {stop_pct:.1f}%，仓位已自动缩小；确认能承受再进")
    if rr1 < 1.2:
        notes.append(f"TP1 盈亏比仅 {rr1:.1f}，位置不够理想，可等更好的回踩/反抽")
    if entry_mid and (entry_high - entry_low) / entry_mid * 100 > 2.5:
        notes.append("入场区间较宽，建议分两批挂单，不要一次打满")
    if is_swap:
        notes.append("永续合约：留意资金费率、强平价格与滑点")


def _finish(plan: dict, f: dict, sc: dict) -> dict:
    plan["quality"] = _risk_quality(
        _f(sc.get("score")), _f(plan.get("rr1")), sc.get("risk") or "中"
    )
    if f.get("stale"):
        plan["notes"].append("行情数据延迟，点位可能已失效")
    if f.get("tier") in ("micro", "small") and _f(f.get("vol24")) < 500_000:
        plan["notes"].append("低流动性标的：盘口薄，实际成交可能偏离点位")
    if f.get("age_days") is not None and f["age_days"] <= 30:
        plan["notes"].append("新币波动极大，建议把单笔风险降到 0.5% 以下")
    if sc.get("risk") == "高":
        plan["notes"].append("高风险标的：建议单笔风险不超过总资金的 1%")
    plan["notes"] = list(dict.fromkeys(plan["notes"]))
    plan["config"] = {
        "account_equity": plan["account_equity"],
        "risk_pct": plan["risk_pct"],
        "leverage": plan["leverage"],
        "market": "swap" if f.get("market") == "swap" else "spot",
    }
    return plan
