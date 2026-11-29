"""Configuration and shared constants for the OKX Radar app."""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, asdict, fields
from pathlib import Path

APP_NAME = "OKX 链币雷达"
APP_SUB = "CRYPTO PULSE RADAR"
VERSION = "1.0.0"

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
STATIC_DIR = BASE_DIR / "static"
CONFIG_FILE = DATA_DIR / "config.json"
DB_FILE = DATA_DIR / "radar.db"
LOG_FILE = DATA_DIR / "radar.log"


@dataclass
class Settings:
    # data source: auto | okx | gate | binance
    source: str = "auto"
    proxy: str = ""
    quote: str = "USDT"

    # universe
    min_quote_volume: float = 0.0
    max_pairs: int = 1500
    candle_limit: int = 288          # 24h of 5m candles

    # timing (seconds)
    ticker_interval: float = 20.0
    scan_interval: float = 180.0
    meta_interval: float = 600.0

    # signal thresholds
    signal_threshold: float = 55.0
    watch_threshold: float = 45.0
    alert_move_5m: float = 2.0       # percent
    alert_vol_mult: float = 3.0
    alert_min_vol_5m: float = 50_000.0

    # position planning
    account_equity: float = 10_000.0   # USDT
    risk_pct: float = 1.0              # % of equity per trade
    leverage: float = 1.0              # used for USDT-margined perpetuals

    # server
    host: str = "127.0.0.1"
    port: int = 8770

    # ui
    sound: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict) -> "Settings":
        known = {f.name for f in fields(cls)}
        data = {k: v for k, v in (raw or {}).items() if k in known}
        out = cls()
        for k, v in data.items():
            cur = getattr(out, k)
            try:
                if isinstance(cur, bool):
                    v = bool(v)
                elif isinstance(cur, int) and not isinstance(cur, bool):
                    v = int(v)
                elif isinstance(cur, float):
                    v = float(v)
            except (TypeError, ValueError):
                continue
            setattr(out, k, v)
        return out

    @classmethod
    def load(cls) -> "Settings":
        ensure_dirs()
        if CONFIG_FILE.exists():
            try:
                return cls.from_dict(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
            except Exception:
                pass
        return cls()

    def save(self) -> None:
        ensure_dirs()
        tmp = CONFIG_FILE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, CONFIG_FILE)


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def now_ms() -> int:
    return int(time.time() * 1000)


def now_s() -> int:
    return int(time.time())


def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else hi if v > hi else v
