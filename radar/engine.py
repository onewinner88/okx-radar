"""Background scanner, alert engine and in-memory state."""
from __future__ import annotations

import json
import logging
import math
import sqlite3
import threading
import time
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional

from . import classify, features, planner, scoring
from .config import DB_FILE, Settings, ensure_dirs, now_ms
from .indices import IndexFeed
from .sources import BaseSource, SourceError, build_source, detect_source
from .stocks import MAJOR_COINS, WATCH_COINS, stock_meta

log = logging.getLogger("radar.engine")

DISCLAIMER = (
    "本工具基于公开行情做统计与规则化预警，不构成任何投资建议。"
    "加密资产波动极大，1–2 小时级别的信号只是概率优势，不是保证；请严格控制仓位与止损。"
)

_KIND_LABELS = {
    "pump": "突发拉升",
    "dump": "突发下砸",
    "crash": "瀑布下跌",
    "melt": "垂直拉升",
    "signal_pump": "拉升预警",
    "signal_dump": "下砸预警",
}


class RadarEngine:
    def __init__(self, settings: Settings):
        self.settings = settings
        ensure_dirs()
        self.source: BaseSource
        self.source, self.source_note = detect_source(settings)
        log.info("data source: %s (%s)", self.source.label, self.source_note)

        self.lock = threading.RLock()
        self._stop = threading.Event()
        self._refresh = threading.Event()
        self._scan_lock = threading.Lock()
        self._db_lock = threading.Lock()

        self.tickers: dict[str, dict] = {}
        self.meta: dict[str, dict] = {}
        self.mcap: dict[str, dict] = {}
        self.hist: dict[str, deque] = defaultdict(lambda: deque(maxlen=180))
        self.signals: dict[str, dict] = {}
        self.bars_cache: dict[str, list[dict]] = {}
        self.btc_bars: list[dict] = []
        self.alerts: deque = deque(maxlen=400)
        self._alert_keys: dict[str, float] = {}
        self._alert_seq = 1
        self._saved_signals: dict[str, float] = {}

        self.scanning = False
        self.scan_progress = 0
        self.scan_total = 0
        self.last_scan = 0.0
        self.last_scan_seconds = 0.0
        self.next_scan = 0.0
        self.started_at = time.time()
        self.errors: deque = deque(maxlen=20)
        self.day_events: dict[str, list] = {"up": [], "down": []}
        self.indices: list[dict] = []
        self.index_feed = IndexFeed()
        self._broad = {"up": 0, "down": 0, "flat": 0, "pct_up": 50.0, "avg_chg24": 0.0}

        # signal outcome tracking
        self._open_events: dict[tuple[str, str], tuple[int, int, float]] = {}
        self._event_write_at: dict[tuple[str, str], float] = {}
        self._last_eval = 0.0

        # source health / failover
        self.last_ticker_ok = 0.0
        self.source_failures = 0
        self.source_health = "ok"
        self.failover_events: deque = deque(maxlen=10)
        self._source_lock = threading.Lock()
        self._last_failover = 0.0
        self._hist_since = time.time()

        # user price alerts
        self.price_alerts: dict[int, dict] = {}
        self.price_events: deque = deque(maxlen=50)

        self._init_db()
        self._load_recent_alerts()
        self._load_open_events()
        self._load_price_alerts()

    # ---------------------------------------------------------------- db
    def _init_db(self) -> None:
        self.db = sqlite3.connect(str(DB_FILE), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY, ts INTEGER, symbol TEXT, kind TEXT,
                kind_label TEXT, price REAL, move5 REAL, vol_mult REAL, detail TEXT
            )"""
        )
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS signals (
                id INTEGER PRIMARY KEY, ts INTEGER, symbol TEXT, direction TEXT,
                score REAL, pump REAL, dump REAL, price REAL, expected REAL, detail TEXT
            )"""
        )
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS signal_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT, base TEXT, direction TEXT, side TEXT,
                first_ts INTEGER, last_ts INTEGER,
                entry REAL, stop REAL, tp1 REAL, tp2 REAL,
                score REAL, max_score REAL,
                sector TEXT, tier TEXT, market TEXT, plan_action TEXT,
                status TEXT DEFAULT 'open',
                ret_1h REAL, ret_2h REAL, mfe REAL, mae REAL,
                hit_tp INTEGER DEFAULT 0, hit_stop INTEGER DEFAULT 0,
                resolved_ts INTEGER, detail TEXT,
                UNIQUE(symbol, direction, first_ts)
            )"""
        )
        self.db.execute(
            "CREATE INDEX IF NOT EXISTS idx_events_status ON signal_events(status, first_ts)"
        )
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS price_alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL, base TEXT, target REAL NOT NULL,
                condition TEXT NOT NULL, note TEXT,
                created_ts INTEGER, triggered_ts INTEGER,
                triggered_price REAL, active INTEGER DEFAULT 1
            )"""
        )
        self.db.execute(
            "CREATE INDEX IF NOT EXISTS idx_price_alerts_active ON price_alerts(active, triggered_ts)"
        )
        self.db.commit()

    def _load_open_events(self) -> None:
        try:
            rows = self.db.execute(
                "SELECT id, symbol, direction, last_ts, max_score FROM signal_events WHERE status='open'"
            ).fetchall()
        except Exception:
            return
        for event_id, symbol, direction, last_ts, max_score in rows:
            self._open_events[(symbol, direction)] = (
                int(event_id),
                int(last_ts or 0),
                float(max_score or 0),
            )

    def _load_price_alerts(self) -> None:
        try:
            rows = self.db.execute(
                "SELECT * FROM price_alerts ORDER BY created_ts DESC LIMIT 200"
            ).fetchall()
        except Exception:
            return
        for row in rows:
            item = dict(row)
            item["active"] = bool(item.get("active"))
            self.price_alerts[int(item["id"])] = item
        self._refresh_price_events()

    def _refresh_price_events(self) -> None:
        events = []
        for item in self.price_alerts.values():
            if not item.get("triggered_ts"):
                continue
            events.append(
                {
                    "id": int(item["id"]),
                    "symbol": item["symbol"],
                    "base": item.get("base"),
                    "target": item.get("target"),
                    "price": item.get("triggered_price"),
                    "condition": item.get("condition"),
                    "note": item.get("note"),
                    "ts": int(item["triggered_ts"]),
                }
            )
        events.sort(key=lambda x: x["ts"], reverse=True)
        self.price_events = deque(events[:50], maxlen=50)

    def _load_recent_alerts(self) -> None:
        try:
            rows = self.db.execute(
                "SELECT id, ts, detail FROM alerts ORDER BY id DESC LIMIT 40"
            ).fetchall()
        except Exception:
            return
        for alert_id, ts, detail in reversed(rows):
            try:
                item = json.loads(detail)
                base = str(item.get("base") or item.get("symbol", "").split("-")[0])
                if classify.is_leveraged(base) or classify.is_stable(base):
                    continue
                item["id"] = alert_id
                item["ts"] = ts
                self.alerts.appendleft(item)
                self._alert_keys[f"{item.get('symbol')}:{item.get('kind')}"] = ts
                self._alert_seq = max(self._alert_seq, alert_id + 1)
            except Exception:
                continue

    def _insert_alert(self, item: dict) -> None:
        try:
            with self._db_lock:
                self.db.execute(
                    "INSERT INTO alerts(ts,symbol,kind,kind_label,price,move5,vol_mult,detail)"
                    " VALUES(?,?,?,?,?,?,?,?)",
                    (
                        item["ts"],
                        item["symbol"],
                        item["kind"],
                        item.get("kind_label", ""),
                        item.get("price", 0),
                        item.get("r5", 0),
                        item.get("vol_mult") or 0,
                        json.dumps(item, ensure_ascii=False),
                    ),
                )
                self.db.commit()
        except Exception as exc:
            log.warning("alert db write failed: %s", exc)

    def _insert_signal(self, sig: dict) -> None:
        try:
            with self._db_lock:
                self.db.execute(
                    "INSERT INTO signals(ts,symbol,direction,score,pump,dump,price,expected,detail)"
                    " VALUES(?,?,?,?,?,?,?,?,?)",
                    (
                        int(sig["updated"]),
                        sig["symbol"],
                        sig["direction"],
                        sig["score"],
                        sig["pump"],
                        sig["dump"],
                        sig["price"],
                        sig["expected"],
                        json.dumps(
                            {
                                "reasons": sig.get("reasons"),
                                "sector": sig.get("sector"),
                                "tier": sig.get("tier"),
                            },
                            ensure_ascii=False,
                        ),
                    ),
                )
                self.db.commit()
        except Exception as exc:
            log.warning("signal db write failed: %s", exc)

    # ------------------------------------------------------------- lifecycle
    def start(self) -> None:
        threading.Thread(target=self._ticker_loop, name="ticker-loop", daemon=True).start()
        threading.Thread(target=self._scan_loop, name="scan-loop", daemon=True).start()
        threading.Thread(target=self._meta_loop, name="meta-loop", daemon=True).start()
        threading.Thread(target=self._index_loop, name="index-loop", daemon=True).start()
        threading.Thread(target=self._evaluate_loop, name="eval-loop", daemon=True).start()
        threading.Thread(target=self._health_loop, name="health-loop", daemon=True).start()
        threading.Thread(target=self._price_alert_loop, name="price-alert-loop", daemon=True).start()
        log.info("engine started")

    def stop(self) -> None:
        self._stop.set()

    # --------------------------------------------------------------- ticker
    def _ticker_loop(self) -> None:
        while not self._stop.is_set():
            started = time.time()
            try:
                tickers = self.source.tickers()
                with self.lock:
                    if self.tickers:
                        # merge to keep coins that briefly disappear from the feed
                        self.tickers.update(tickers)
                    else:
                        self.tickers = tickers
                    self._update_histories(tickers)
                    self._detect_micro_alerts(tickers)
                    self._compute_breadth()
                self.last_ticker_ok = time.time()
                self.source_failures = 0
                self.source_health = "ok"
            except Exception as exc:
                self.source_failures += 1
                if self.source_failures >= 2:
                    self.source_health = "degraded"
                self._record_error(f"ticker: {exc}")
                log.warning("ticker fetch failed: %s", exc)
                time.sleep(4)
                continue
            elapsed = time.time() - started
            wait = max(1.0, float(self.settings.ticker_interval) - elapsed)
            self._stop.wait(wait)

    def _health_loop(self) -> None:
        time.sleep(12)
        while not self._stop.is_set():
            now = time.time()
            if not self.tickers and now - self.started_at < 60:
                self._stop.wait(5)
                continue
            age = (now - self.last_ticker_ok) if self.last_ticker_ok else 999.0
            if age > 75 or self.source_failures >= 3:
                self.source_health = "down"
                self._try_failover(age)
            elif age > 35:
                self.source_health = "degraded"
            else:
                self.source_health = "ok"
            self._stop.wait(30)

    def _try_failover(self, age: float) -> None:
        if self.settings.source != "auto":
            return
        if time.time() - self._last_failover < 90:
            return
        with self._source_lock:
            if time.time() - self._last_failover < 90:
                return
            self._last_failover = time.time()
            current = self.source.name
            attempts: list[tuple[str, Settings]] = []
            failover_order = ("okx", "gate", "binance") if self.settings.proxy else ("binance", "gate", "okx")
            for name in failover_order:
                if name != current:
                    attempts.append((name, self.settings))
            if self.settings.proxy:
                direct = Settings.from_dict(self.settings.to_dict())
                direct.proxy = ""
                for name in ("gate", "binance"):
                    if name != current:
                        attempts.append((name, direct))
            for name, cfg in attempts:
                try:
                    candidate = build_source(name, cfg)
                    saved = candidate.http.retries
                    candidate.http.retries = 0
                    try:
                        ok = candidate.ping()
                    finally:
                        candidate.http.retries = saved
                    if not ok:
                        continue
                    with self.lock:
                        self.source = candidate
                        via = "直连" if not cfg.proxy and self.settings.proxy else "代理"
                        self.source_note = (
                            f"数据源异常（{current} 延迟 {age:.0f}s），已自动切换到 {candidate.label}（{via}）"
                        )
                        self.tickers = {}
                        self.hist.clear()
                        self._hist_since = time.time()
                        self.signals = {}
                        self.bars_cache = {}
                        self.btc_bars = []
                        self.source_failures = 0
                        self.source_health = "ok"
                        self.last_ticker_ok = 0
                        self.failover_events.appendleft(
                            {
                                "ts": int(time.time()),
                                "from": current,
                                "to": candidate.name,
                                "reason": f"行情延迟 {age:.0f}s，{via}",
                            }
                        )
                    log.warning("failover %s -> %s via %s (age %.0fs)", current, candidate.name, via, age)
                    return
                except Exception as exc:
                    log.debug("failover candidate %s failed: %s", name, exc)
            self._record_error(f"数据源异常，自动切换失败（{current}）")

    def _update_histories(self, tickers: dict[str, dict]) -> None:
        # Keep a 1m price/volume history for small coins too; the old 50k
        # floor silently excluded many low-cap symbols from 异动 detection.
        threshold = max(1_000.0, float(self.settings.min_quote_volume) * 0.5)
        now = time.time()
        for sym, t in tickers.items():
            if t.get("vol24", 0) < threshold:
                continue
            base = t.get("base", "")
            if classify.is_stable(base) or classify.is_leveraged(base):
                continue
            self.hist[sym].append((now, float(t["last"]), float(t.get("vol24") or 0)))

    def _sample(self, sym: str, seconds_ago: float) -> Optional[tuple[float, float]]:
        h = self.hist.get(sym)
        if not h:
            return None
        target = h[-1][0] - seconds_ago
        for ts, price, vol in reversed(h):
            if ts <= target + 0.5:
                return price, vol
        return None

    def _micro(self, sym: str) -> dict:
        h = self.hist.get(sym)
        if not h or len(h) < 6:
            return {}
        last_ts, last_price, last_vol = h[-1]
        out: dict = {}
        p1 = self._sample(sym, 60)
        p5 = self._sample(sym, 300)
        p20 = self._sample(sym, 1200)
        if p1 and p1[0] > 0:
            out["r1m"] = (last_price / p1[0] - 1.0) * 100.0
        if p5 and p5[0] > 0:
            out["r5m"] = (last_price / p5[0] - 1.0) * 100.0
            vol5 = max(last_vol - p5[1], 0.0)
            out["vol_5m"] = vol5
            if p20 and p5[1] > p20[1]:
                base_rate = (p5[1] - p20[1]) / 900.0
                if base_rate > 0:
                    out["vol_mult"] = (vol5 / 300.0) / base_rate
        return out

    def _detect_micro_alerts(self, tickers: dict[str, dict]) -> None:
        now = time.time()
        move_th = float(self.settings.alert_move_5m)
        mult_th = float(self.settings.alert_vol_mult)
        min_vol = float(self.settings.alert_min_vol_5m)
        for sym, t in tickers.items():
            h = self.hist.get(sym)
            if not h or len(h) < 10:
                continue
            if classify.is_stable(str(t.get("base") or "")) or classify.is_leveraged(str(t.get("base") or "")):
                continue
            price = float(t.get("last") or 0)
            p5 = self._sample(sym, 300)
            if not p5 or p5[0] <= 0:
                continue
            r5 = (price / p5[0] - 1.0) * 100.0
            vol5 = max(h[-1][2] - p5[1], 0.0)
            mult = self._micro(sym).get("vol_mult")
            p1 = self._sample(sym, 60)
            r1 = (price / p1[0] - 1.0) * 100.0 if p1 and p1[0] > 0 else 0.0
            vol1 = max(h[-1][2] - p1[1], 0.0) if p1 else 0.0
            p15 = self._sample(sym, 900)
            r15 = (price / p15[0] - 1.0) * 100.0 if p15 and p15[0] > 0 else 0.0
            vol24 = float(t.get("vol24") or 0)
            eff_min = min(min_vol, max(2_000.0, vol24 * 0.005))
            # Endpoint-to-endpoint move misses a spike that fully retraces
            # inside the 5m window. Use the high/low of the sampled window as
            # well, and report both values.
            now_ts = h[-1][0]
            win5 = [x[1] for x in h if x[0] >= now_ts - 300]
            r5_high = (max(win5) / p5[0] - 1.0) * 100.0 if win5 else r5
            r5_low = (min(win5) / p5[0] - 1.0) * 100.0 if win5 else r5
            win1 = [x[1] for x in h if x[0] >= now_ts - 60]
            r1_high = (max(win1) / p1[0] - 1.0) * 100.0 if (win1 and p1 and p1[0] > 0) else r1
            r1_low = (min(win1) / p1[0] - 1.0) * 100.0 if (win1 and p1 and p1[0] > 0) else r1
            up_move = max(r5, r5_high)
            down_move = min(r5, r5_low)
            up1 = max(r1, r1_high)
            down1 = min(r1, r1_low)

            kind = None
            note = ""
            if up_move >= max(move_th, 5.0) and vol5 >= eff_min and (mult is None or mult >= 2.0):
                kind, note = "melt", f"5分钟内最高拉升 +{up_move:.1f}%（现 {r5:+.1f}%）"
            elif down_move <= -max(move_th, 5.0) and vol5 >= eff_min:
                kind, note = "crash", f"5分钟内最大下砸 {down_move:.1f}%（现 {r5:+.1f}%）"
            elif up_move >= move_th and vol5 >= eff_min:
                if mult is not None and mult >= mult_th:
                    kind, note = "pump", f"5分钟急拉 +{up_move:.1f}%，量能 {mult:.1f}×"
                else:
                    kind, note = "pump", (f"5分钟最高 +{up_move:.1f}%（现 {r5:+.1f}%，量能 {mult:.1f}×）" if mult else f"5分钟最高 +{up_move:.1f}%（现 {r5:+.1f}%）")
            elif down_move <= -move_th and vol5 >= eff_min:
                if mult is not None and mult >= mult_th:
                    kind, note = "dump", f"5分钟跳水 {down_move:.1f}%，量能 {mult:.1f}×"
                else:
                    kind, note = "dump", (f"5分钟最低 {down_move:.1f}%（现 {r5:+.1f}%，量能 {mult:.1f}×）" if mult else f"5分钟最低 {down_move:.1f}%（现 {r5:+.1f}%）")
            elif up1 >= 2.5 and vol1 >= max(1_000.0, eff_min / 5.0):
                kind, note = "pump", f"1分钟内最高急拉 +{up1:.1f}%，量能脉冲"
            elif down1 <= -2.5 and vol1 >= max(1_000.0, eff_min / 5.0):
                kind, note = "dump", f"1分钟内最大下砸 {down1:.1f}%，量能脉冲"
            elif r15 <= -8.0 and vol5 >= eff_min * 1.5 and (mult is None or mult >= 2.0):
                kind, note = "crash", f"15分钟瀑布 {r15:.1f}%"
            elif r15 >= 8.0 and vol5 >= eff_min * 1.5 and (mult is None or mult >= 2.0):
                kind, note = "melt", f"15分钟暴拉 +{r15:.1f}%"
            if not kind:
                continue
            self._emit_alert(
                sym,
                kind,
                {
                    "r1": round(r1, 2),
                    "r5": round(r5, 2),
                    "r5_high": round(r5_high, 2),
                    "r5_low": round(r5_low, 2),
                    "r15": round(r15, 2),
                    "vol_mult": round(mult, 2) if mult else None,
                    "vol_5m": round(vol5, 0),
                    "price": price,
                    "note": note,
                },
                now,
            )

    def _emit_alert(self, sym: str, kind: str, payload: dict, now: float) -> None:
        with self.lock:
            self._emit_alert_locked(sym, kind, payload, now)

    def _emit_alert_locked(self, sym: str, kind: str, payload: dict, now: float) -> None:
        key = f"{sym}:{kind}"
        prev = self._alert_keys.get(key, 0.0)
        t = self.tickers.get(sym, {})
        base = t.get("base", sym.split("-")[0])
        info = classify.classify(base, t, self.meta.get(sym))
        if now - prev < 900:
            for item in list(self.alerts):
                if item.get("symbol") == sym and item.get("kind") == kind:
                    try:
                        self.alerts.remove(item)
                    except ValueError:
                        pass
                    item.update(payload)
                    item["ts"] = int(now)
                    item["count"] = int(item.get("count", 1)) + 1
                    item["sector"] = info["sector"]
                    item["sector_label"] = info["sector_label"]
                    item["tier_label"] = info["tier_label"]
                    item["market"] = t.get("market") or "spot"
                    item["market_label"] = "永续" if item["market"] == "swap" else "现货"
                    item["kind_label"] = _KIND_LABELS.get(kind, kind)
                    self._alert_keys[key] = now
                    self.alerts.appendleft(item)
                    return
        item = {
            "id": self._alert_seq,
            "ts": int(now),
            "symbol": sym,
            "base": base,
            "kind": kind,
            "kind_label": _KIND_LABELS.get(kind, kind),
            "sector": info["sector"],
            "sector_label": info["sector_label"],
            "tier_label": info["tier_label"],
            "market": t.get("market") or "spot",
            "market_label": "永续" if (t.get("market") or "spot") == "swap" else "现货",
            "count": 1,
            **payload,
        }
        self._alert_seq += 1
        self._alert_keys[key] = now
        self.alerts.appendleft(item)
        self._insert_alert(item)

    def _price_alert_loop(self) -> None:
        time.sleep(4)
        while not self._stop.is_set():
            try:
                self._check_price_alerts()
            except Exception as exc:
                log.debug("price alert check failed: %s", exc)
            self._stop.wait(5)

    def _normalize_symbol(self, raw: str) -> str:
        symbol = str(raw or "").upper().strip().replace("_", "-")
        if not symbol:
            raise ValueError("symbol required")
        with self.lock:
            if symbol not in self.tickers and symbol not in self.signals and "-" not in symbol:
                symbol += "-USDT"
            if symbol not in self.tickers and symbol not in self.signals:
                raise ValueError(f"未找到标的 {symbol}")
        return symbol

    def _price_alert_view(self, item: dict) -> dict:
        ticker = self.tickers.get(item.get("symbol"), {})
        current = float(ticker.get("last") or 0)
        target = float(item.get("target") or 0)
        triggered_ts = item.get("triggered_ts")
        if triggered_ts:
            status = "triggered"
            status_label = "已触发"
        elif not item.get("active"):
            status = "paused"
            status_label = "已暂停"
        else:
            status = "active"
            status_label = "监控中"
        distance_pct = ((target / current - 1.0) * 100.0) if current > 0 else None
        condition = item.get("condition")
        return {
            "id": int(item["id"]),
            "symbol": item.get("symbol"),
            "base": item.get("base"),
            "target": target,
            "condition": condition,
            "condition_label": "突破/到达上方" if condition == "above" else "跌破/到达下方",
            "note": item.get("note") or "",
            "created_ts": int(item.get("created_ts") or 0),
            "triggered_ts": int(triggered_ts) if triggered_ts else None,
            "triggered_price": item.get("triggered_price"),
            "active": bool(item.get("active")),
            "status": status,
            "status_label": status_label,
            "current": current or None,
            "distance_pct": round(distance_pct, 3) if distance_pct is not None else None,
            "market_label": "永续" if (ticker.get("market") or "spot") == "swap" else "现货",
        }

    def price_alerts_view(self) -> list[dict]:
        with self.lock:
            items = [self._price_alert_view(x) for x in self.price_alerts.values()]
        items.sort(key=lambda x: (0 if x["status"] == "triggered" else 1, -(x["created_ts"] or 0)))
        return items

    def add_price_alert(self, raw_symbol: str, target, condition: str, note: str = "") -> dict:
        try:
            target = float(target)
        except (TypeError, ValueError):
            return {"ok": False, "error": "目标价必须是数字"}
        if target <= 0:
            return {"ok": False, "error": "目标价必须大于 0"}
        condition = str(condition or "").lower()
        if condition not in ("above", "below"):
            return {"ok": False, "error": "condition 必须是 above 或 below"}
        try:
            symbol = self._normalize_symbol(raw_symbol)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        with self.lock:
            for existing in self.price_alerts.values():
                if (
                    existing.get("symbol") == symbol
                    and existing.get("condition") == condition
                    and not existing.get("triggered_ts")
                    and existing.get("active")
                    and abs(float(existing.get("target") or 0) - target) < 1e-12
                ):
                    return {"ok": False, "error": "已存在相同目标价的提醒"}
            ticker = self.tickers.get(symbol, {})
            base = ticker.get("base") or symbol.split("-")[0]
            now = int(time.time())
            with self._db_lock:
                cur = self.db.execute(
                    """INSERT INTO price_alerts(symbol, base, target, condition, note, created_ts, active)
                       VALUES(?,?,?,?,?,?,1)""",
                    (symbol, base, target, condition, str(note or "")[:160], now),
                )
                self.db.commit()
                alert_id = int(cur.lastrowid)
            item = {
                "id": alert_id,
                "symbol": symbol,
                "base": base,
                "target": target,
                "condition": condition,
                "note": str(note or "")[:160],
                "created_ts": now,
                "triggered_ts": None,
                "triggered_price": None,
                "active": True,
            }
            self.price_alerts[alert_id] = item
            return {"ok": True, "alert": self._price_alert_view(item)}

    def delete_price_alert(self, alert_id: int) -> dict:
        with self.lock:
            self.price_alerts.pop(int(alert_id), None)
            self.price_events = deque(
                (e for e in self.price_events if int(e.get("id", -1)) != int(alert_id)),
                maxlen=50,
            )
        with self._db_lock:
            self.db.execute("DELETE FROM price_alerts WHERE id=?", (int(alert_id),))
            self.db.commit()
        return {"ok": True}

    def reset_price_alert(self, alert_id: int) -> dict:
        with self.lock:
            item = self.price_alerts.get(int(alert_id))
            if not item:
                return {"ok": False, "error": "提醒不存在"}
            item["active"] = True
            item["triggered_ts"] = None
            item["triggered_price"] = None
            with self._db_lock:
                self.db.execute(
                    "UPDATE price_alerts SET active=1, triggered_ts=NULL, triggered_price=NULL WHERE id=?",
                    (int(alert_id),),
                )
                self.db.commit()
            return {"ok": True, "alert": self._price_alert_view(item)}

    def toggle_price_alert(self, alert_id: int) -> dict:
        with self.lock:
            item = self.price_alerts.get(int(alert_id))
            if not item:
                return {"ok": False, "error": "提醒不存在"}
            item["active"] = not bool(item.get("active"))
            if item["active"]:
                item["triggered_ts"] = None
                item["triggered_price"] = None
            with self._db_lock:
                self.db.execute(
                    "UPDATE price_alerts SET active=?, triggered_ts=?, triggered_price=? WHERE id=?",
                    (
                        1 if item["active"] else 0,
                        item.get("triggered_ts"),
                        item.get("triggered_price"),
                        int(alert_id),
                    ),
                )
                self.db.commit()
            return {"ok": True, "alert": self._price_alert_view(item)}

    def _check_price_alerts(self) -> None:
        with self.lock:
            pending = [
                dict(item)
                for item in self.price_alerts.values()
                if item.get("active") and not item.get("triggered_ts")
            ]
            tickers = {item["symbol"]: self.tickers.get(item["symbol"], {}) for item in pending}
        for item in pending:
            ticker = tickers.get(item["symbol"]) or {}
            price = float(ticker.get("last") or 0)
            if price <= 0:
                continue
            target = float(item.get("target") or 0)
            hit = (item.get("condition") == "above" and price >= target) or (
                item.get("condition") == "below" and price <= target
            )
            if not hit:
                continue
            now = int(time.time())
            with self.lock:
                live = self.price_alerts.get(int(item["id"]))
                if not live or not live.get("active") or live.get("triggered_ts"):
                    continue
                live["active"] = False
                live["triggered_ts"] = now
                live["triggered_price"] = price
                event = {
                    "id": int(item["id"]),
                    "symbol": item["symbol"],
                    "base": item.get("base"),
                    "target": target,
                    "price": price,
                    "condition": item.get("condition"),
                    "note": item.get("note") or "",
                    "ts": now,
                }
                self.price_events.appendleft(event)
            with self._db_lock:
                self.db.execute(
                    "UPDATE price_alerts SET active=0, triggered_ts=?, triggered_price=? WHERE id=?",
                    (now, price, int(item["id"])),
                )
                self.db.commit()
            log.info("price alert triggered: %s %s target=%s price=%s", item["symbol"], item["condition"], target, price)

    def _compute_breadth(self) -> None:
        up = down = flat = 0
        total_chg = 0.0
        n = 0
        for t in self.tickers.values():
            if t.get("vol24", 0) < 50_000:
                continue
            if classify.is_stable(t.get("base", "")):
                continue
            chg = float(t.get("chg24") or 0)
            if chg > 0.05:
                up += 1
            elif chg < -0.05:
                down += 1
            else:
                flat += 1
            total_chg += chg
            n += 1
        pct = up / (up + down) * 100.0 if (up + down) else 50.0
        self._broad = {
            "up": up,
            "down": down,
            "flat": flat,
            "pct_up": round(pct, 1),
            "avg_chg24": round(total_chg / n, 2) if n else 0.0,
        }

    # ---------------------------------------------------------------- meta
    def _index_loop(self) -> None:
        time.sleep(2)
        while not self._stop.is_set():
            try:
                data = self.index_feed.fetch()
                if data:
                    with self.lock:
                        self.indices = data
            except Exception as exc:
                log.debug("index feed unavailable: %s", exc)
            self._stop.wait(60)

    def _meta_loop(self) -> None:        # wait for the first scan to finish so startup is fast
        time.sleep(8)
        while not self._stop.is_set():
            try:
                pairs = self.source.instruments()
                if pairs:
                    with self.lock:
                        self.meta = pairs
                self._fetch_mcap()
            except Exception as exc:
                self._record_error(f"meta: {exc}")
                log.warning("metadata refresh failed: %s", exc)
            self._stop.wait(float(self.settings.meta_interval))

    def _fetch_mcap(self) -> None:
        out: dict[str, dict] = {}
        try:
            for start in range(0, 600, 100):
                payload = self.source.http.get_json(
                    f"https://api.coinlore.net/api/tickers/?start={start}&limit=100",
                    timeout=15.0,
                )
                rows = payload.get("data") if isinstance(payload, dict) else None
                if not rows:
                    break
                for row in rows:
                    sym = str(row.get("symbol") or "").upper()
                    if not sym:
                        continue
                    try:
                        rank = int(row.get("rank") or 0)
                    except (TypeError, ValueError):
                        rank = 0
                    try:
                        mcap = float(row.get("market_cap_usd") or 0)
                    except (TypeError, ValueError):
                        mcap = 0.0
                    prev = out.get(sym)
                    if prev is None or (rank and rank < prev.get("rank", 999999)):
                        out[sym] = {"rank": rank or None, "mcap": mcap or None, "name": row.get("name")}
                time.sleep(0.15)
        except Exception as exc:
            log.info("coinlore unavailable: %s", exc)
            return
        if out:
            with self.lock:
                self.mcap = out

    def _meta_for(self, sym: str) -> dict:
        base = sym.split("-")[0]
        m = dict(self.meta.get(sym) or {})
        cap = self.mcap.get(base)
        if cap:
            m["rank"] = cap.get("rank")
            m["mcap"] = cap.get("mcap")
            m["name"] = cap.get("name")
        return m

    # ---------------------------------------------------------------- scan
    def _scan_loop(self) -> None:
        # wait for tickers
        for _ in range(30):
            if self._stop.is_set():
                return
            with self.lock:
                if self.tickers:
                    break
            time.sleep(0.5)
        while not self._stop.is_set():
            started = time.time()
            try:
                self._run_scan()
            except Exception as exc:
                self._record_error(f"scan: {exc}")
                log.exception("scan failed")
            self.next_scan = time.time() + float(self.settings.scan_interval)
            self._refresh.wait(max(5.0, float(self.settings.scan_interval) - (time.time() - started)))
            self._refresh.clear()

    def _select_candidates(self) -> list[str]:
        min_vol = float(self.settings.min_quote_volume)
        max_pairs = max(20, int(self.settings.max_pairs))
        pool: list[tuple[float, str]] = []
        for sym, t in self.tickers.items():
            base = t.get("base", "")
            if classify.is_stable(base) or classify.is_leveraged(base):
                continue
            vol = float(t.get("vol24") or 0)
            chg = abs(float(t.get("chg24") or 0))
            if vol < min_vol:
                continue
            activity = math.log10(max(vol, 1.0)) * 10.0 + min(chg, 40.0) * 0.7
            micro = self._micro(sym)
            if micro.get("vol_mult"):
                activity += min(float(micro["vol_mult"]), 10.0) * 0.8
            if micro.get("r5m") is not None:
                activity += min(abs(float(micro["r5m"])), 10.0) * 0.5
            pool.append((activity, sym))
        pool.sort(reverse=True)

        selected: list[str] = []
        seen: set[str] = set()
        forced: set[str] = set()

        def add(sym: str, force: bool = False) -> None:
            if sym not in seen:
                seen.add(sym)
                selected.append(sym)
            if force:
                forced.add(sym)
            return

        # mainstream coins always stay on the board (BTC/ETH/ZEC/...)
        for base in MAJOR_COINS:
            sym = f"{base}-USDT"
            if sym in self.tickers:
                add(sym, True)
        # user-requested names (AKE / IRYS) stay in the pool even if activity dips
        for base in WATCH_COINS:
            sym = f"{base}-USDT"
            if sym in self.tickers:
                add(sym, True)

        # every available stock / equity perp, even small-volume ones
        stock_added = 0
        for sym, t in self.tickers.items():
            if stock_added >= 200:
                break
            if not stock_meta(t.get("base", "")):
                continue
            if classify.is_stable(t.get("base", "")) or classify.is_leveraged(t.get("base", "")):
                continue
            add(sym, True)
            stock_added += 1

        # most liquid
        for t, sym in sorted(
            (
                (t, s)
                for s, t in self.tickers.items()
                if float(t.get("vol24") or 0) >= min_vol
                and not classify.is_stable(t.get("base", ""))
                and not classify.is_leveraged(t.get("base", ""))
            ),
            key=lambda x: -float(x[0].get("vol24") or 0),
        )[:30]:
            add(sym)
        # biggest 24h movers
        movers = sorted(
            (
                (t, s)
                for s, t in self.tickers.items()
                if float(t.get("vol24") or 0) >= min_vol
                and not classify.is_stable(t.get("base", ""))
                and not classify.is_leveraged(t.get("base", ""))
            ),
            key=lambda x: -abs(float(x[0].get("chg24") or 0)),
        )[:35]
        for _, sym in movers:
            add(sym)
        # highest recent volume multiple
        by_mult = sorted(
            ((self._micro(s).get("vol_mult") or 0, s) for s in self.hist.keys()),
            key=lambda x: -x[0],
        )[:25]
        for mult, sym in by_mult:
            if mult >= 2.0 and sym in self.tickers:
                t = self.tickers.get(sym, {})
                if classify.is_stable(t.get("base", "")) or classify.is_leveraged(t.get("base", "")):
                    continue
                add(sym)
        # fill by composite activity
        for _, sym in pool:
            if len(selected) >= max_pairs + len(forced):
                break
            add(sym)
        forced_list = [s for s in selected if s in forced]
        rest = [s for s in selected if s not in forced][:max_pairs]
        return forced_list + rest

    def _run_scan(self) -> None:
        if self.scanning:
            return
        with self._scan_lock:
            self.scanning = True
            self.scan_progress = 0
            started = time.time()
            with self.lock:
                candidates = self._select_candidates()
                self.scan_total = len(candidates)
                tickers = {s: self.tickers.get(s) for s in candidates if self.tickers.get(s)}
            try:
                btc_bars = self.source.candles("BTC-USDT", "5m", self.settings.candle_limit)
                if btc_bars:
                    self.btc_bars = btc_bars
            except Exception as exc:
                log.info("BTC candles failed: %s", exc)
                btc_bars = self.btc_bars

            results: dict[str, list[dict]] = {}
            errors = 0
            with ThreadPoolExecutor(max_workers=14, thread_name_prefix="candles") as pool:
                futures = {
                    pool.submit(self._safe_candles, sym): sym for sym in candidates
                }
                for fut in as_completed(futures):
                    sym = futures[fut]
                    try:
                        bars = fut.result()
                    except Exception as exc:
                        bars = None
                        errors += 1
                        log.debug("candles %s: %s", sym, exc)
                    if bars:
                        results[sym] = bars
                    with self.lock:
                        self.scan_progress += 1

            new_signals: dict[str, dict] = {}
            new_bars: dict[str, list[dict]] = {}
            day_up: list[dict] = []
            day_down: list[dict] = []
            now = time.time()
            with self.lock:
                for sym, bars in results.items():
                    t = tickers.get(sym)
                    if not t:
                        continue
                    micro = self._micro(sym)
                    meta = self._meta_for(sym)
                    try:
                        f = features.compute(t, bars, btc_bars, micro, meta)
                    except Exception as exc:
                        log.debug("features %s: %s", sym, exc)
                        continue
                    if not f.get("ready"):
                        continue
                    sc = scoring.score(f, self.settings.signal_threshold, self.settings.watch_threshold)
                    sig = self._make_signal(f, sc, bars)
                    new_signals[sym] = sig
                    new_bars[sym] = bars
                    du = f.get("day_up") or {}
                    dd = f.get("day_down") or {}
                    if du.get("move", 0) >= 3.0:
                        day_up.append(
                            {
                                "symbol": sym,
                                "base": f["base"],
                                "sector": f["sector"],
                                "sector_label": f["sector_label"],
                                "tier_label": f["tier_label"],
                                "move": round(du["move"], 2),
                                "ts": du["ts"],
                                "price": du["price"],
                                "vol_mult": round(du["vol_mult"], 1),
                            }
                        )
                    if dd.get("move", 0) <= -3.0:
                        day_down.append(
                            {
                                "symbol": sym,
                                "base": f["base"],
                                "sector": f["sector"],
                                "sector_label": f["sector_label"],
                                "tier_label": f["tier_label"],
                                "move": round(dd["move"], 2),
                                "ts": dd["ts"],
                                "price": dd["price"],
                                "vol_mult": round(dd["vol_mult"], 1),
                            }
                        )

                # keep the previous snapshot for coins whose fetch failed this round
                for sym, old in self.signals.items():
                    if sym not in new_signals and sym not in results:
                        old = dict(old)
                        old["stale"] = True
                        new_signals[sym] = old

                self.signals = new_signals
                self.bars_cache = new_bars
                day_up.sort(key=lambda x: -x["move"])
                day_down.sort(key=lambda x: x["move"])
                self.day_events = {"up": day_up[:15], "down": day_down[:15]}
                self.last_scan = now
                self.last_scan_seconds = round(time.time() - started, 1)
                self.scanning = False
                self.scan_progress = self.scan_total

            # signal-change alerts (outside the big lock)
            for sym, sig in list(new_signals.items()):
                if sig["direction"] in ("pump", "dump") and sig["score"] >= 60:
                    self._emit_signal_alert(sig)
            self._track_signals(list(new_signals.values()), now)

            # persist a compact signal history
            for sym, sig in new_signals.items():
                if sig["direction"] == "neutral":
                    continue
                key = f"{sym}:{sig['direction']}"
                if now - self._saved_signals.get(key, 0) < 600:
                    continue
                self._saved_signals[key] = now
                self._insert_signal(sig)

            log.info(
                "scan done: %d/%d pairs, %d errors, %.1fs, pump=%d dump=%d",
                len(results),
                len(candidates),
                errors,
                self.last_scan_seconds,
                sum(1 for s in new_signals.values() if s["direction"] == "pump"),
                sum(1 for s in new_signals.values() if s["direction"] == "dump"),
            )

    def _safe_candles(self, sym: str) -> Optional[list[dict]]:
        try:
            return self.source.candles(sym, "5m", int(self.settings.candle_limit))
        except SourceError:
            return None
        except Exception:
            return None

    def _make_signal(self, f: dict, sc: dict, bars: list[dict]) -> dict:
        spark = [float(b["c"]) for b in bars[-36:]]
        sig = {
            "symbol": f["symbol"],
            "base": f["base"],
            "price": f["price"],
            "chg24": f["chg24"],
            "r5": f.get("r5"),
            "r15": f.get("r15"),
            "r30": f.get("r30"),
            "r1h": f.get("r1h"),
            "r2h": f.get("r2h"),
            "vol24": f["vol24"],
            "vol_ratio": f.get("vol_ratio"),
            "vol_ratio_1h": f.get("vol_ratio_1h"),
            "atr_pct": f.get("atr_pct"),
            "rsi": f.get("rsi"),
            "spread": f.get("spread"),
            "sector": f["sector"],
            "sector_label": f["sector_label"],
            "tier": f["tier"],
            "tier_label": f["tier_label"],
            "tags": f.get("tags") or [],
            "market": f.get("market") or "spot",
            "market_label": f.get("market_label") or "现货",
            "asset_class": f.get("asset_class") or "crypto",
            "stock_name": f.get("stock_name"),
            "country": f.get("country"),
            "country_label": f.get("country_label"),
            "region": f.get("region"),
            "region_label": f.get("region_label"),
            "company": f.get("company"),
            "company_region": f.get("company_region"),
            "company_label": f.get("company_label"),
            "stock_sector": f.get("stock_sector"),
            "stock_sector_label": f.get("stock_sector_label"),
            "rank": f.get("rank"),
            "mcap": f.get("mcap"),
            "age_days": f.get("age_days"),
            "trend": f.get("trend"),
            "hh20": f.get("hh20"),
            "ll20": f.get("ll20"),
            "dist_hh": f.get("dist_hh"),
            "dist_ll": f.get("dist_ll"),
            "breakout": f.get("breakout"),
            "breakdown": f.get("breakdown"),
            "high24": f.get("high24"),
            "low24": f.get("low24"),
            "day_up": f.get("day_up"),
            "day_down": f.get("day_down"),
            "spark": spark,
            "stale": f.get("stale"),
            "bar_age": f.get("bar_age"),
            "updated": int(time.time()),
        }
        sig.update(sc)
        try:
            sig["plan"] = planner.build(f, sc, self.settings)
        except Exception as exc:
            log.debug("plan %s: %s", f.get("symbol"), exc)
            sig["plan"] = None
        return sig

    def _emit_signal_alert(self, sig: dict) -> None:
        now = time.time()
        kind = "signal_pump" if sig["direction"] == "pump" else "signal_dump"
        sym = sig["symbol"]
        key = f"{sym}:{kind}"
        if now - self._alert_keys.get(key, 0.0) < 1800:
            return
        reason = ""
        if sig.get("reasons"):
            reason = sig["reasons"][0]["text"]
        self._emit_alert(
            sym,
            kind,
            {
                "r5": sig.get("r5") or 0,
                "r15": sig.get("r15") or 0,
                "vol_mult": sig.get("vol_ratio"),
                "price": sig["price"],
                "note": f"{sig['signal_label']}：强度 {sig['score']:.0f}，{reason}",
                "score": sig["score"],
            },
            now,
        )

    def _track_signals(self, signals: list[dict], now: float) -> None:
        """Record directional signals as forward-validation events."""
        with self._db_lock:
            for sig in signals:
                direction = sig.get("direction")
                if direction not in ("pump", "dump"):
                    continue
                score = float(sig.get("score") or 0)
                if score < 55:
                    continue
                plan = sig.get("plan") or {}
                entry = float(plan.get("entry_mid") or sig.get("price") or 0)
                stop = float(plan.get("stop") or 0)
                tp1 = float(plan.get("tp1") or 0)
                tp2 = float(plan.get("tp2") or 0)
                if not entry or not stop or not tp1:
                    continue
                if direction == "pump" and not (stop < entry < tp1):
                    continue
                if direction == "dump" and not (tp1 < entry < stop):
                    continue
                key = (sig["symbol"], direction)
                existing = self._open_events.get(key)
                if existing:
                    event_id, last_ts, max_score = existing
                    # Same episode: update the running peak score, but don't
                    # create a new event on every 60s scan.
                    if now - last_ts < 5400:
                        new_max = max(max_score, score)
                        if new_max > max_score + 0.5 or now - self._event_write_at.get(key, 0) > 180:
                            self.db.execute(
                                "UPDATE signal_events SET last_ts=?, max_score=?, score=? WHERE id=?",
                                (int(now), new_max, score, event_id),
                            )
                            self.db.commit()
                            self._event_write_at[key] = now
                        self._open_events[key] = (event_id, int(now), new_max)
                        continue
                first_ts = int(sig.get("updated") or now)
                side = "long" if direction == "pump" else "short"
                detail = {
                    "sector": sig.get("sector"),
                    "tier": sig.get("tier"),
                    "market": sig.get("market"),
                    "setup": plan.get("setup"),
                    "reasons": [r.get("text") for r in (sig.get("reasons") or [])][:3],
                }
                cur = self.db.execute(
                    """INSERT OR IGNORE INTO signal_events
                       (symbol, base, direction, side, first_ts, last_ts, entry, stop, tp1, tp2,
                        score, max_score, sector, tier, market, plan_action, status, detail)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?, 'open', ?)""",
                    (
                        sig["symbol"], sig.get("base", ""), direction, side,
                        first_ts, int(now), entry, stop, tp1, tp2,
                        score, score, sig.get("sector"), sig.get("tier"),
                        sig.get("market"), plan.get("action"), json.dumps(detail, ensure_ascii=False),
                    ),
                )
                if cur.rowcount:
                    event_id = int(cur.lastrowid)
                else:
                    row = self.db.execute(
                        "SELECT id FROM signal_events WHERE symbol=? AND direction=? AND first_ts=?",
                        (sig["symbol"], direction, first_ts),
                    ).fetchone()
                    event_id = int(row["id"]) if row else 0
                self.db.commit()
                if event_id:
                    self._open_events[key] = (event_id, int(now), score)

    def _evaluate_loop(self) -> None:
        time.sleep(15)
        while not self._stop.is_set():
            try:
                self._evaluate_events()
            except Exception as exc:
                log.debug("evaluate events failed: %s", exc)
            self._stop.wait(60)

    def _evaluate_events(self) -> None:
        cutoff = int(time.time()) - 300
        with self._db_lock:
            rows = self.db.execute(
                """SELECT id, symbol, direction, side, first_ts, entry, stop, tp1
                   FROM signal_events WHERE status='open' AND first_ts <= ?
                   ORDER BY first_ts LIMIT 300""",
                (cutoff,),
            ).fetchall()
        if not rows:
            return
        now = time.time()
        for row in rows:
            event_id = int(row["id"])
            symbol = row["symbol"]
            direction = row["direction"]
            first_ts = int(row["first_ts"])
            entry = float(row["entry"] or 0)
            stop = float(row["stop"] or 0)
            tp1 = float(row["tp1"] or 0)
            if entry <= 0 or stop <= 0 or tp1 <= 0:
                continue
            with self.lock:
                bars = list(self.bars_cache.get(symbol) or [])
            if not bars:
                try:
                    bars = self.source.candles(symbol, "5m", 300)
                    with self.lock:
                        self.bars_cache[symbol] = bars
                except Exception:
                    continue
            after = [b for b in bars if int(b["ts"]) > first_ts]
            if not after:
                continue
            t1 = first_ts + 3600
            t2 = first_ts + 7200

            def close_at(target: int) -> Optional[float]:
                found = None
                for b in after:
                    if int(b["ts"]) <= target:
                        found = float(b["c"])
                    else:
                        break
                return found

            c1 = close_at(t1) if now >= t1 else None
            c2 = close_at(t2) if now >= t2 else None
            long = direction == "pump"
            ret1 = ((c1 / entry - 1) * 100) if c1 else None
            ret2 = ((c2 / entry - 1) * 100) if c2 else None
            if not long:
                ret1 = -ret1 if ret1 is not None else None
                ret2 = -ret2 if ret2 is not None else None
            window = [b for b in after if int(b["ts"]) <= t2]
            if not window:
                continue
            highs = [float(b["h"]) for b in window]
            lows = [float(b["l"]) for b in window]
            if long:
                mfe = (max(highs) / entry - 1) * 100
                mae = (min(lows) / entry - 1) * 100
            else:
                mfe = (entry - min(lows)) / entry * 100
                mae = (entry - max(highs)) / entry * 100
            hit_tp = hit_stop = 0
            for b in window:
                if long:
                    if float(b["l"]) <= stop:
                        hit_stop = 1
                        break
                    if float(b["h"]) >= tp1:
                        hit_tp = 1
                        break
                else:
                    if float(b["h"]) >= stop:
                        hit_stop = 1
                        break
                    if float(b["l"]) <= tp1:
                        hit_tp = 1
                        break
            if hit_stop:
                status = "loss"
            elif hit_tp:
                status = "win"
            elif now > t2:
                status = "expired"
            else:
                status = "open"
            with self._db_lock:
                self.db.execute(
                    """UPDATE signal_events SET status=?, last_ts=?, ret_1h=?, ret_2h=?,
                       mfe=?, mae=?, hit_tp=?, hit_stop=?, resolved_ts=?
                       WHERE id=?""",
                    (
                        status,
                        int(now),
                        round(ret1, 4) if ret1 is not None else None,
                        round(ret2, 4) if ret2 is not None else None,
                        round(mfe, 4),
                        round(mae, 4),
                        hit_tp,
                        hit_stop,
                        int(now) if status != "open" else None,
                        event_id,
                    ),
                )
                self.db.commit()
            if status != "open":
                self._open_events.pop((symbol, direction), None)

    def performance(self, days: int = 7) -> dict:
        days = max(1, min(90, int(days or 7)))
        cutoff = int(time.time()) - days * 86400
        with self._db_lock:
            rows = [
                dict(r)
                for r in self.db.execute(
                    "SELECT * FROM signal_events WHERE first_ts >= ? ORDER BY first_ts DESC",
                    (cutoff,),
                ).fetchall()
            ]

        def agg(items: list[dict]) -> dict:
            wins = sum(1 for r in items if r.get("status") == "win")
            losses = sum(1 for r in items if r.get("status") == "loss")
            expired = sum(1 for r in items if r.get("status") == "expired")
            opened = sum(1 for r in items if r.get("status") == "open")
            resolved = wins + losses + expired
            closed = [r for r in items if r.get("status") != "open"]
            rets1 = [float(r["ret_1h"]) for r in closed if r.get("ret_1h") is not None]
            rets2 = [float(r["ret_2h"]) for r in closed if r.get("ret_2h") is not None]
            mfes = [float(r["mfe"]) for r in closed if r.get("mfe") is not None]
            maes = [float(r["mae"]) for r in closed if r.get("mae") is not None]
            win_rate = (wins / (wins + losses) * 100.0) if (wins + losses) else None
            r_multiples: list[float] = []
            for r in closed:
                entry = float(r.get("entry") or 0)
                risk = abs(entry - float(r.get("stop") or 0))
                reward = abs(float(r.get("tp1") or 0) - entry)
                if risk <= 0 or entry <= 0:
                    continue
                if r.get("status") == "win":
                    r_multiples.append(reward / risk)
                elif r.get("status") == "loss":
                    r_multiples.append(-1.0)
                elif r.get("ret_2h") is not None:
                    r_multiples.append((float(r["ret_2h"]) / 100.0 * entry) / risk)
            pos = sum(x for x in r_multiples if x > 0)
            neg = abs(sum(x for x in r_multiples if x < 0))
            pf = (pos / neg) if neg else (None if not pos else 99.0)
            avg_r = (sum(r_multiples) / len(r_multiples)) if r_multiples else None
            return {
                "total": len(items),
                "resolved": resolved,
                "open": opened,
                "wins": wins,
                "losses": losses,
                "expired": expired,
                "win_rate": round(win_rate, 1) if win_rate is not None else None,
                "avg_ret_1h": round(sum(rets1) / len(rets1), 2) if rets1 else None,
                "avg_ret_2h": round(sum(rets2) / len(rets2), 2) if rets2 else None,
                "avg_mfe": round(sum(mfes) / len(mfes), 2) if mfes else None,
                "avg_mae": round(sum(maes) / len(maes), 2) if maes else None,
                "avg_r": round(avg_r, 2) if avg_r is not None else None,
                "profit_factor": round(pf, 2) if pf is not None else None,
            }

        summary = agg(rows)

        def group_by(key: str) -> list[dict]:
            groups: dict[str, list[dict]] = {}
            for r in rows:
                val = str(r.get(key) or "其他")
                groups.setdefault(val, []).append(r)
            out = []
            for val, items in groups.items():
                a = agg(items)
                out.append({"key": val, "label": val, **a})
            out.sort(key=lambda x: (-x["total"], x["label"]))
            return out

        buckets: dict[str, list[dict]] = {
            "50–59": [], "60–69": [], "70–79": [], "80+": []
        }
        for r in rows:
            score = float(r.get("max_score") or r.get("score") or 0)
            if score >= 80:
                buckets["80+"].append(r)
            elif score >= 70:
                buckets["70–79"].append(r)
            elif score >= 60:
                buckets["60–69"].append(r)
            else:
                buckets["50–59"].append(r)
        by_score = [{"key": k, "label": k, **agg(v)} for k, v in buckets.items()]
        direction_label = {"pump": "拉升", "dump": "下砸"}
        by_direction = group_by("direction")
        for item in by_direction:
            item["label"] = direction_label.get(item["key"], item["key"])
        by_sector = group_by("sector")
        for item in by_sector:
            item["label"] = classify.SECTOR_LABELS.get(item["key"], item["key"])
        tier_labels = {"large": "大盘", "mid": "中盘", "small": "小盘", "micro": "微盘"}
        by_tier = group_by("tier")
        for item in by_tier:
            item["label"] = tier_labels.get(item["key"], item["key"])
        market_labels = {"spot": "现货", "swap": "永续"}
        by_market = group_by("market")
        for item in by_market:
            item["label"] = market_labels.get(item["key"], item["key"])
        recent = rows[:30]
        return {
            "since_days": days,
            "summary": summary,
            "by_score": by_score,
            "by_direction": by_direction,
            "by_sector": by_sector[:10],
            "by_tier": by_tier[:10],
            "by_market": by_market[:10],
            "recent": recent,
            "failovers": list(self.failover_events),
        }

    def _record_error(self, text: str) -> None:
        self.errors.appendleft({"ts": int(time.time()), "text": text[:300]})

    # ---------------------------------------------------------------- state
    def health(self) -> dict:
        with self.lock:
            missing = sum(
                1
                for sym, t in self.tickers.items()
                if sym not in self.signals
                and not classify.is_stable(str(t.get("base") or ""))
                and not classify.is_leveraged(str(t.get("base") or ""))
            )
            return {
                "ok": True,
                "source": self.source.name,
                "source_label": self.source.label,
                "signals": len(self.signals),
                "tickers": len(self.tickers),
                "missing_signals": missing,
                "price_alerts": len(self.price_alerts),
                "alerts": len(self.alerts),
                "scanning": self.scanning,
                "last_scan": int(self.last_scan),
                "uptime": int(time.time() - self.started_at),
                "ticker_age": int(time.time() - self.last_ticker_ok) if self.last_ticker_ok else None,
                "source_health": self.source_health,
                "alert_warmup": int(max(0, 300 - (time.time() - self._hist_since))),
                "errors": list(self.errors)[:3],
            }

    def state(self) -> dict:
        with self.lock:
            signals = list(self.signals.values())
            now_ts = time.time()
            raw_alerts = [
                a
                for a in sorted(
                    list(self.alerts),
                    key=lambda x: int(x.get("ts") or 0),
                    reverse=True,
                )
                if not classify.is_leveraged(str(a.get("base") or ""))
                and not classify.is_stable(str(a.get("base") or ""))
            ]
            sudden = sum(
                1
                for a in raw_alerts
                if a.get("ts", 0) >= now_ts - 1800
                and a.get("kind") in ("pump", "dump", "crash", "melt", "signal_pump", "signal_dump")
            )
            alerts = raw_alerts[:60]
            day_events = self.day_events
            broad = dict(self._broad)
            tickers_count = len(self.tickers)
            meta_count = len(self.meta)
            scanning = self.scanning
            progress = self.scan_progress
            total = self.scan_total
            last_scan = self.last_scan
            last_scan_seconds = self.last_scan_seconds
            next_scan = self.next_scan
            errors = list(self.errors)[:3]
            btc_sig = self.signals.get("BTC-USDT")
            indices = list(self.indices)
            last_ticker_ok = self.last_ticker_ok
            source_health = self.source_health
            failovers = list(self.failover_events)
            hist_since = self._hist_since
            price_alerts = [
                self._price_alert_view(item) for item in self.price_alerts.values()
            ]
            price_alert_events = list(self.price_events)

        priority = {"pump": 4, "dump": 4, "watch": 2, "neutral": 1}
        signals.sort(key=lambda s: (priority.get(s.get("direction"), 0), s.get("score", 0)), reverse=True)

        sectors: dict[str, dict] = {}
        for s in signals:
            key = s.get("sector") or "alt"
            item = sectors.setdefault(
                key,
                {
                    "key": key,
                    "label": s.get("sector_label") or "山寨/其他",
                    "count": 0,
                    "pump": 0,
                    "dump": 0,
                    "chg_sum": 0.0,
                    "score_sum": 0.0,
                    "top": None,
                },
            )
            item["count"] += 1
            if s.get("direction") == "pump":
                item["pump"] += 1
            elif s.get("direction") == "dump":
                item["dump"] += 1
            item["chg_sum"] += float(s.get("chg24") or 0)
            item["score_sum"] += float(s.get("score") or 0)
            if item["top"] is None or s.get("score", 0) > item["top"].get("score", 0):
                item["top"] = {"base": s["base"], "score": s.get("score"), "direction": s.get("direction")}
        sector_list = []
        for item in sectors.values():
            item["avg_chg24"] = round(item["chg_sum"] / item["count"], 2) if item["count"] else 0.0
            item["avg_score"] = round(item["score_sum"] / item["count"], 1) if item["count"] else 0.0
            item.pop("chg_sum", None)
            item.pop("score_sum", None)
            sector_list.append(item)
        sector_list.sort(key=lambda x: (-x["count"], -x["avg_chg24"]))

        counts = {
            "pump": sum(1 for s in signals if s.get("direction") == "pump"),
            "dump": sum(1 for s in signals if s.get("direction") == "dump"),
            "watch": sum(1 for s in signals if s.get("direction") == "watch"),
            "neutral": sum(1 for s in signals if s.get("direction") == "neutral"),
        }

        btc = {
            "price": btc_sig["price"] if btc_sig else 0,
            "chg24": btc_sig["chg24"] if btc_sig else 0,
            "r15": btc_sig.get("r15") if btc_sig else 0,
            "r1h": btc_sig.get("r1h") if btc_sig else 0,
        }
        if not btc["price"]:
            t = self.tickers.get("BTC-USDT") if not scanning else None
            if t:
                btc["price"] = t.get("last", 0)
                btc["chg24"] = t.get("chg24", 0)

        hot = max(sector_list, key=lambda x: x["avg_chg24"]) if sector_list else None
        cold = min(sector_list, key=lambda x: x["avg_chg24"]) if sector_list else None

        return {
            "meta": {
                "app": "OKX 链币雷达",
                "version": "1.0.0",
                "source": self.source.name,
                "source_label": self.source.label,
                "source_note": self.source_note,
                "source_health": source_health,
                "ticker_age": int(time.time() - last_ticker_ok) if last_ticker_ok else None,
                "alert_warmup": int(max(0, 300 - (time.time() - hist_since))),
                "failovers": failovers,
                "proxy": bool(self.settings.proxy),
                "updated": int(last_scan),
                "server_time": int(time.time()),
                "scanning": scanning,
                "progress": progress,
                "total": total,
                "last_scan_seconds": last_scan_seconds,
                "next_scan_in": max(0, int(next_scan - time.time())) if next_scan else 0,
                "universe": tickers_count,
                "meta_pairs": meta_count,
                "tracked": len(signals),
                "counts": counts,
                "sudden": sudden,
                "market": {
                    "btc": btc,
                    "breadth": broad,
                    "hot_sector": hot,
                    "cold_sector": cold,
                },
                "errors": errors,
                "settings": {
                    "min_quote_volume": self.settings.min_quote_volume,
                    "max_pairs": self.settings.max_pairs,
                    "scan_interval": self.settings.scan_interval,
                    "signal_threshold": self.settings.signal_threshold,
                    "source": self.settings.source,
                    "proxy_set": bool(self.settings.proxy),
                    "account_equity": self.settings.account_equity,
                    "risk_pct": self.settings.risk_pct,
                    "leverage": self.settings.leverage,
                },
            },
            "signals": [self._lite_signal(s) for s in signals],
            "alerts": alerts,
            "price_alerts": price_alerts,
            "price_alert_events": price_alert_events,
            "day_events": day_events,
            "sectors": sector_list,
            "indices": indices,
            "disclaimer": DISCLAIMER,
        }

    _LITE_DROP = {
        "pump_parts", "dump_parts", "parts", "penalties", "levels",
        "narrative", "day_up", "day_down", "hh20", "ll20",
        "dist_hh", "dist_ll", "breakout", "breakdown", "high24", "low24",
        "threshold",
    }

    def _lite_signal(self, sig: dict) -> dict:
        out = {k: v for k, v in sig.items() if k not in self._LITE_DROP}
        if out.get("reasons"):
            out["reasons"] = out["reasons"][:3]
        plan = out.get("plan")
        if isinstance(plan, dict):
            plan = dict(plan)
            if plan.get("notes"):
                plan["notes"] = plan["notes"][:3]
            out["plan"] = plan
        return out

    def market_page(
        self,
        page: int = 1,
        size: int = 50,
        q: str = "",
        kind: str = "all",
        sort: str = "vol",
    ) -> dict:
        with self.lock:
            tickers = dict(self.tickers)
            signals = dict(self.signals)
            meta = dict(self.meta)
            mcap = dict(self.mcap)
        q = (q or "").strip().upper()
        page = max(1, int(page or 1))
        size = max(10, min(100, int(size or 50)))
        kind = kind if kind in ("all", "stock", "crypto", "cn") else "all"
        items: list[dict] = []
        counts = {"all": 0, "stock": 0, "crypto": 0, "commodity": 0, "cn": 0, "foreign": 0}
        for sym, t in tickers.items():
            base = str(t.get("base") or "")
            if not base or classify.is_stable(base) or classify.is_leveraged(base):
                continue
            m = dict(meta.get(sym) or {})
            cap = mcap.get(base)
            if cap:
                m["rank"] = cap.get("rank")
                m["mcap"] = cap.get("mcap")
                m["name"] = cap.get("name")
            info = classify.classify(base, t, m)
            asset = info.get("asset_class", "crypto")
            is_cn_company = info.get("region") == "CN" or info.get("company_region") == "CN"
            if kind == "cn":
                if not is_cn_company:
                    continue
            elif kind in ("stock", "crypto", "commodity") and asset != kind:
                continue
            counts["all"] += 1
            counts[asset] = counts.get(asset, 0) + 1
            counts["cn" if is_cn_company else "foreign"] += 1
            name = info.get("stock_name") or info.get("company") or base
            if q and q not in sym.upper() and q not in base.upper() and q not in str(name).upper():
                continue
            sig = signals.get(sym) or {}
            direction = sig.get("direction") or "unscanned"
            direction_label = (
                sig.get("direction_label")
                if sig
                else "未深度扫描"
            )
            plan = sig.get("plan") or {}
            items.append(
                {
                    "symbol": sym,
                    "base": base,
                    "name": name,
                    "asset_class": asset,
                    "region": info.get("region"),
                    "region_label": info.get("region_label"),
                    "company": info.get("company"),
                    "company_region": info.get("company_region"),
                    "company_label": info.get("company_label"),
                    "sector": info.get("sector"),
                    "sector_label": info.get("sector_label"),
                    "tier_label": info.get("tier_label"),
                    "country_label": info.get("country_label"),
                    "stock_sector_label": info.get("stock_sector_label"),
                    "market_label": "永续" if t.get("market") == "swap" else "现货",
                    "price": t.get("last"),
                    "chg24": t.get("chg24"),
                    "vol24": t.get("vol24"),
                    "direction": direction,
                    "direction_label": direction_label,
                    "score": sig.get("score"),
                    "plan_label": plan.get("action_label"),
                    "plan_action": plan.get("action") or "wait",
                    "has_signal": bool(sig),
                }
            )
        if sort == "chg":
            items.sort(key=lambda x: float(x.get("chg24") or 0), reverse=True)
        elif sort == "score":
            items.sort(key=lambda x: float(x.get("score") or -1), reverse=True)
        elif sort == "symbol":
            items.sort(key=lambda x: x["symbol"])
        else:
            items.sort(key=lambda x: float(x.get("vol24") or 0), reverse=True)
        total = len(items)
        pages = max(1, (total + size - 1) // size)
        page = min(page, pages)
        start = (page - 1) * size
        return {
            "total": total,
            "page": page,
            "size": size,
            "pages": pages,
            "counts": counts,
            "items": items[start : start + size],
            "updated": int(time.time()),
        }

    def detail(self, symbol: str) -> Optional[dict]:
        symbol = symbol.upper().replace("_", "-")
        # Allow /api/coin/BTC as a convenience; the dashboard always uses
        # the full OKX instId, but external clients often pass just the base.
        with self.lock:
            if symbol not in self.signals and symbol not in self.tickers and "-" not in symbol:
                symbol = symbol + "-USDT"
            sig = self.signals.get(symbol)
            bars = self.bars_cache.get(symbol)
            ticker = self.tickers.get(symbol)
        if not bars:
            try:
                bars = self.source.candles(symbol, "5m", 200)
            except Exception as exc:
                log.info("detail candles %s unavailable: %s", symbol, exc)
                bars = None
        if sig is None and bars:
            # On-demand analysis for coins outside the deep-scan candidate set.
            ticker = ticker or self.tickers.get(symbol)
            if ticker:
                try:
                    f = features.compute(
                        ticker,
                        bars,
                        self.btc_bars,
                        self._micro(symbol),
                        self._meta_for(symbol),
                    )
                    if f.get("ready"):
                        sc = scoring.score(
                            f,
                            self.settings.signal_threshold,
                            self.settings.watch_threshold,
                        )
                        sig = self._make_signal(f, sc, bars)
                        with self.lock:
                            self.signals[symbol] = sig
                            self.bars_cache[symbol] = bars
                except Exception as exc:
                    log.debug("on-demand analysis %s: %s", symbol, exc)
        quote = None
        if ticker:
            quote = {
                "symbol": symbol,
                "base": ticker.get("base"),
                "price": ticker.get("last"),
                "chg24": ticker.get("chg24"),
                "vol24": ticker.get("vol24"),
                "market": ticker.get("market") or "spot",
                "market_label": "永续" if (ticker.get("market") or "spot") == "swap" else "现货",
            }
        if not bars:
            # Keep the drawer usable for a newly listed / temporarily
            # unavailable symbol: return the live quote instead of a bare 404.
            if ticker or sig:
                return {
                    "signal": sig,
                    "chart": {"candles": [], "ema9": [], "ema21": []},
                    "quote": quote,
                    "message": "该标的 K 线暂不可用，已返回最新报价；稍后重试或查看其它周期。",
                    "disclaimer": DISCLAIMER,
                }
            return None
        closes = [b["c"] for b in bars]
        ema9 = _ema_chart(closes, 9)
        ema21 = _ema_chart(closes, 21)
        candles = [
            [b["ts"], b["o"], b["h"], b["l"], b["c"], b["v"], 1 if b.get("closed", True) else 0]
            for b in bars[-160:]
        ]
        offset = max(0, len(bars) - 160)
        chart = {
            "candles": candles,
            "ema9": ema9[offset:],
            "ema21": ema21[offset:],
        }
        message = None
        if sig is None:
            message = "历史 K 线不足，暂时无法生成完整信号；K 线仍可查看。"
        return {
            "signal": sig,
            "chart": chart,
            "quote": quote,
            "message": message,
            "disclaimer": DISCLAIMER,
        }

    def refresh(self) -> bool:
        self._refresh.set()
        return True

    def update_settings(self, update: dict) -> dict:
        if not isinstance(update, dict):
            return {"ok": False, "error": "invalid payload"}
        restart_needed = False
        with self.lock:
            for key in (
                "min_quote_volume",
                "max_pairs",
                "scan_interval",
                "ticker_interval",
                "signal_threshold",
                "alert_move_5m",
                "alert_vol_mult",
                "alert_min_vol_5m",
                "account_equity",
                "risk_pct",
                "leverage",
                "sound",
            ):
                if key in update:
                    try:
                        if key == "sound":
                            setattr(self.settings, key, bool(update[key]))
                        elif key in ("max_pairs",):
                            setattr(self.settings, key, max(20, min(2000, int(update[key]))))
                        elif key == "account_equity":
                            setattr(self.settings, key, max(0.0, min(1_000_000_000.0, float(update[key]))))
                        elif key == "risk_pct":
                            setattr(self.settings, key, max(0.1, min(5.0, float(update[key]))))
                        elif key == "leverage":
                            setattr(self.settings, key, max(1.0, min(20.0, float(update[key]))))
                        else:
                            setattr(self.settings, key, float(update[key]))
                    except (TypeError, ValueError):
                        pass
            for key in ("source", "proxy"):
                if key in update and update[key] != getattr(self.settings, key):
                    setattr(self.settings, key, str(update[key]))
                    restart_needed = True
        self.settings.save()
        return {"ok": True, "restart_needed": restart_needed}


def _ema_chart(values: list[float], period: int) -> list[Optional[float]]:
    out: list[Optional[float]] = [None] * len(values)
    if len(values) < period:
        return out
    seed = sum(values[:period]) / period
    out[period - 1] = seed
    k = 2.0 / (period + 1.0)
    prev = seed
    for i in range(period, len(values)):
        prev = values[i] * k + prev * (1.0 - k)
        out[i] = round(prev, 10)
    return out
