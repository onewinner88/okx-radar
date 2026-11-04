"""Market data sources.

Normalized symbol format: BASE-QUOTE (e.g. AKE-USDT).
Bars: {ts, o, h, l, c, v, closed} with v = quote-currency volume.

Priority: OKX (native) -> Gate.io -> Binance Vision.  The app automatically
falls back when a source is unreachable, which is common on mainland networks.
"""
from __future__ import annotations

import gzip
import http.client
import json
import queue
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

from .config import Settings


class SourceError(RuntimeError):
    pass


class _RateLimiter:
    def __init__(self, min_interval: float = 0.06):
        self.min_interval = min_interval
        self._lock = threading.Lock()
        self._next = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            delay = self._next - now
            if delay > 0:
                time.sleep(delay)
                now = time.monotonic()
            self._next = max(now, self._next) + self.min_interval


class HttpClient:
    """Keep-alive HTTPS client.

    Gate's TLS handshake takes seconds on some networks, so reusing sockets is
    the difference between a 60s scan and a ~15s scan.
    """

    def __init__(
        self,
        proxy: str = "",
        timeout: float = 20.0,
        retries: int = 2,
        min_interval: float = 0.06,
        max_conns: int = 14,
    ):
        self.proxy = (proxy or "").strip()
        if self.proxy and "://" not in self.proxy:
            self.proxy = "http://" + self.proxy
        self.timeout = timeout
        self.retries = retries
        self.rate = _RateLimiter(min_interval)
        self.max_conns = max_conns
        self._ssl = ssl.create_default_context()
        self._pools: dict[str, queue.LifoQueue] = {}
        self._pool_lock = threading.Lock()
        self._proxy_parts = urllib.parse.urlparse(self.proxy) if self.proxy else None

    def _pool(self, host: str) -> queue.LifoQueue:
        with self._pool_lock:
            pool = self._pools.get(host)
            if pool is None:
                pool = queue.LifoQueue()
                self._pools[host] = pool
            return pool

    def _new_conn(self, host: str, timeout: float) -> http.client.HTTPSConnection:
        if self._proxy_parts:
            phost = self._proxy_parts.hostname or "127.0.0.1"
            pport = self._proxy_parts.port or 8080
            conn = http.client.HTTPSConnection(
                phost, pport, timeout=timeout, context=self._ssl
            )
            conn.set_tunnel(host, 443)
        else:
            conn = http.client.HTTPSConnection(
                host, 443, timeout=timeout, context=self._ssl
            )
        return conn

    def _acquire(self, host: str, timeout: float) -> http.client.HTTPSConnection:
        pool = self._pool(host)
        try:
            return pool.get_nowait()
        except queue.Empty:
            return self._new_conn(host, timeout)

    def _release(self, host: str, conn: http.client.HTTPSConnection) -> None:
        pool = self._pool(host)
        if pool.qsize() < self.max_conns:
            pool.put(conn)
        else:
            try:
                conn.close()
            except Exception:
                pass

    def get_json(self, url: str, timeout: Optional[float] = None) -> object:
        parsed = urllib.parse.urlparse(url)
        host = parsed.hostname or ""
        if not host:
            raise SourceError(f"bad url: {url}")
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query
        last_error: Optional[Exception] = None
        for attempt in range(self.retries + 1):
            self.rate.wait()
            conn = self._acquire(host, timeout or self.timeout)
            try:
                conn.request(
                    "GET",
                    path,
                    headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36",
                        "Accept": "application/json, text/plain, */*",
                        "Accept-Encoding": "gzip",
                        "Connection": "keep-alive",
                    },
                )
                resp = conn.getresponse()
                raw = resp.read()
                status = resp.status
                encoding = (resp.getheader("Content-Encoding") or "").lower()
                keep = not resp.will_close and (resp.getheader("Connection") or "").lower() != "close"
                if keep:
                    self._release(host, conn)
                else:
                    conn.close()
                if encoding == "gzip":
                    raw = gzip.decompress(raw)
                if status in (429, 418):
                    last_error = SourceError(f"HTTP {status} rate limited")
                    time.sleep(1.2 * (attempt + 1))
                    continue
                if 500 <= status < 600:
                    last_error = SourceError(f"HTTP {status} server error")
                    time.sleep(0.7 * (attempt + 1))
                    continue
                if status >= 400:
                    detail = raw.decode("utf-8", "replace")[:200]
                    raise SourceError(f"HTTP {status} {host}{path} {detail}")
                return json.loads(raw.decode("utf-8"))
            except SourceError:
                raise
            except (http.client.HTTPException, OSError, ssl.SSLError, json.JSONDecodeError) as exc:
                last_error = exc
                try:
                    conn.close()
                except Exception:
                    pass
                if attempt < self.retries:
                    time.sleep(0.5 * (attempt + 1))
                    continue
        raise SourceError(f"request failed: {url} ({last_error})")


class BaseSource:
    name = "base"
    label = "Base"

    def __init__(self, settings: Settings):
        self.settings = settings
        self.http = HttpClient(
            proxy=settings.proxy,
            timeout=12.0,
            retries=2,
            min_interval=0.07,
        )

    def ping(self) -> bool:
        raise NotImplementedError

    def tickers(self) -> dict[str, dict]:
        raise NotImplementedError

    def candles(self, symbol: str, interval: str = "5m", limit: int = 288) -> list[dict]:
        raise NotImplementedError

    def instruments(self) -> dict[str, dict]:
        return {}


class GateSource(BaseSource):
    name = "gate"
    label = "Gate.io"

    BASE = "https://api.gateio.ws/api/v4"

    def _pair(self, symbol: str) -> str:
        base, quote = symbol.split("-", 1)
        return f"{base}_{quote}"

    def ping(self) -> bool:
        data = self.http.get_json(f"{self.BASE}/spot/time", timeout=7.0)
        return bool(data and ("server_time" in data or "serverTime" in data))

    def tickers(self) -> dict[str, dict]:
        data = self.http.get_json(f"{self.BASE}/spot/tickers", timeout=18.0)
        if not isinstance(data, list):
            raise SourceError("unexpected Gate tickers payload")
        quote = self.settings.quote.upper()
        suffix = "_" + quote
        now = time.time()
        out: dict[str, dict] = {}
        for d in data:
            pair = str(d.get("currency_pair") or "")
            if not pair.endswith(suffix):
                continue
            base = pair[: -len(suffix)]
            try:
                last = float(d.get("last") or 0)
                if last <= 0:
                    continue
                out[f"{base}-{quote}"] = {
                    "symbol": f"{base}-{quote}",
                    "base": base,
                    "quote": quote,
                    "last": last,
                    "chg24": float(d.get("change_percentage") or 0),
                    "high24": float(d.get("high_24h") or last),
                    "low24": float(d.get("low_24h") or last),
                    "vol24": float(d.get("quote_volume") or 0),
                    "base_vol24": float(d.get("base_volume") or 0),
                    "bid": float(d.get("highest_bid") or 0),
                    "ask": float(d.get("lowest_ask") or 0),
                    "ts": now,
                }
            except (TypeError, ValueError):
                continue
        if not out:
            raise SourceError("Gate returned no USDT tickers")
        return out

    def candles(self, symbol: str, interval: str = "5m", limit: int = 288) -> list[dict]:
        pair = self._pair(symbol)
        url = (
            f"{self.BASE}/spot/candlesticks?currency_pair={pair}"
            f"&interval={interval}&limit={min(int(limit), 1000)}"
        )
        data = self.http.get_json(url, timeout=15.0)
        if not isinstance(data, list):
            raise SourceError(f"unexpected Gate candles payload for {symbol}")
        bars: list[dict] = []
        for row in data:
            if not isinstance(row, (list, tuple)) or len(row) < 8:
                continue
            try:
                bars.append(
                    {
                        "ts": int(row[0]),
                        "o": float(row[5]),
                        "h": float(row[3]),
                        "l": float(row[4]),
                        "c": float(row[2]),
                        "v": float(row[1]),
                        "closed": str(row[7]).lower() == "true",
                    }
                )
            except (TypeError, ValueError):
                continue
        bars.sort(key=lambda b: b["ts"])
        return bars

    def instruments(self) -> dict[str, dict]:
        data = self.http.get_json(f"{self.BASE}/spot/currency_pairs", timeout=25.0)
        if not isinstance(data, list):
            return {}
        quote = self.settings.quote.upper()
        out: dict[str, dict] = {}
        for d in data:
            pair = str(d.get("id") or "")
            if not pair.endswith("_" + quote):
                continue
            base = pair[: -len(quote) - 1]
            list_time = d.get("list_time")
            try:
                list_time = int(list_time) if list_time else None
            except (TypeError, ValueError):
                list_time = None
            out[f"{base}-{quote}"] = {
                "list_time": list_time,
                "trade_status": d.get("trade_status") or "",
                "base": base,
            }
        return out


class OkxSource(BaseSource):
    name = "okx"
    label = "OKX"

    BASE = "https://www.okx.com/api/v5"

    def __init__(self, settings: Settings):
        super().__init__(settings)
        self._inst_map: dict[str, str] = {}

    def ping(self) -> bool:
        # Test an actual market-data endpoint, not just /public/time: some
        # proxies can reach the time API while failing on market endpoints.
        data = self.http.get_json(
            f"{self.BASE}/market/ticker?instId=BTC-USDT", timeout=6.0
        )
        return isinstance(data, dict) and data.get("code") == "0" and bool(data.get("data"))

    def tickers(self) -> dict[str, dict]:
        quote = self.settings.quote.upper()
        suffix = "-" + quote
        now = time.time()
        out: dict[str, dict] = {}
        inst_map: dict[str, str] = {}

        # SPOT first, then USDT-margined perpetuals for coins that have no spot
        # market on OKX (for example AKE-USDT-SWAP).  This keeps the universe
        # familiar while still covering OKX-only perpetual names.
        for inst_type in ("SPOT", "SWAP"):
            try:
                data = self.http.get_json(
                    f"{self.BASE}/market/tickers?instType={inst_type}", timeout=18.0
                )
            except SourceError:
                if inst_type == "SPOT":
                    raise
                continue
            rows = data.get("data") if isinstance(data, dict) else None
            if not rows:
                continue
            for d in rows:
                inst = str(d.get("instId") or "")
                if inst_type == "SPOT":
                    if not inst.endswith(suffix):
                        continue
                    base = inst[: -len(suffix)]
                    symbol = inst
                    market = "spot"
                else:
                    if not inst.endswith(suffix + "-SWAP"):
                        continue
                    base = inst.split("-")[0]
                    symbol = f"{base}-{quote}"
                    market = "swap"
                    if symbol in out:  # spot takes precedence
                        continue
                try:
                    last = float(d.get("last") or 0)
                    open24 = float(d.get("open24h") or 0)
                    if last <= 0:
                        continue
                    vol_ccy = float(d.get("volCcy24h") or 0)
                    if market == "swap":
                        # For SWAP, volCcy24h is base-coin volume; convert to USDT.
                        vol24 = vol_ccy * last
                        base_vol = vol_ccy
                    else:
                        vol24 = vol_ccy
                        base_vol = float(d.get("vol24h") or 0)
                    out[symbol] = {
                        "symbol": symbol,
                        "base": base,
                        "quote": quote,
                        "last": last,
                        "chg24": ((last / open24 - 1) * 100) if open24 else 0.0,
                        "high24": float(d.get("high24h") or last),
                        "low24": float(d.get("low24h") or last),
                        "vol24": vol24,
                        "base_vol24": base_vol,
                        "bid": float(d.get("bidPx") or 0),
                        "ask": float(d.get("askPx") or 0),
                        "market": market,
                        "inst_id": inst,
                        "ts": now,
                    }
                    inst_map[symbol] = inst
                except (TypeError, ValueError):
                    continue
        if not out:
            raise SourceError("OKX returned no tickers")
        self._inst_map = inst_map
        return out

    def candles(self, symbol: str, interval: str = "5m", limit: int = 288) -> list[dict]:
        inst = self._inst_map.get(symbol, symbol)
        url = (
            f"{self.BASE}/market/candles?instId={inst}"
            f"&bar={interval}&limit={min(int(limit), 300)}"
        )
        data = self.http.get_json(url, timeout=15.0)
        rows = data.get("data") if isinstance(data, dict) else None
        if not rows:
            raise SourceError(f"unexpected OKX candles payload for {symbol}")
        bars: list[dict] = []
        for row in rows:
            try:
                bars.append(
                    {
                        "ts": int(row[0]) // 1000,
                        "o": float(row[1]),
                        "h": float(row[2]),
                        "l": float(row[3]),
                        "c": float(row[4]),
                        "v": float(row[7] or 0),
                        "closed": str(row[8]) == "1",
                    }
                )
            except (TypeError, ValueError, IndexError):
                continue
        bars.sort(key=lambda b: b["ts"])
        return bars

    def instruments(self) -> dict[str, dict]:
        out: dict[str, dict] = {}
        for inst_type in ("SPOT", "SWAP"):
            try:
                data = self.http.get_json(
                    f"{self.BASE}/public/instruments?instType={inst_type}", timeout=25.0
                )
            except SourceError:
                continue
            rows = data.get("data") if isinstance(data, dict) else None
            if not rows:
                continue
            for d in rows:
                inst = str(d.get("instId") or "")
                if inst_type == "SPOT":
                    if not inst.endswith("-USDT"):
                        continue
                    symbol = inst
                    market = "spot"
                else:
                    if not inst.endswith("-USDT-SWAP"):
                        continue
                    symbol = inst.split("-")[0] + "-USDT"
                    market = "swap"
                    if symbol in out:
                        continue
                try:
                    list_time = int(d.get("listTime") or 0) or None
                except (TypeError, ValueError):
                    list_time = None
                out[symbol] = {
                    "list_time": list_time,
                    "trade_status": d.get("state") or "",
                    "base": symbol.split("-")[0],
                    "market": market,
                    "inst_id": inst,
                }
        return out


class BinanceSource(BaseSource):
    name = "binance"
    label = "Binance"

    BASE = "https://data-api.binance.vision"

    def ping(self) -> bool:
        data = self.http.get_json(f"{self.BASE}/api/v3/time", timeout=8.0)
        return isinstance(data, dict) and "serverTime" in data

    def tickers(self) -> dict[str, dict]:
        data = self.http.get_json(f"{self.BASE}/api/v3/ticker/24hr", timeout=25.0)
        if not isinstance(data, list):
            raise SourceError("unexpected Binance tickers payload")
        now = time.time()
        out: dict[str, dict] = {}
        for d in data:
            sym = str(d.get("symbol") or "")
            if not sym.endswith("USDT"):
                continue
            base = sym[:-4]
            try:
                last = float(d.get("lastPrice") or 0)
                if last <= 0:
                    continue
                out[f"{base}-USDT"] = {
                    "symbol": f"{base}-USDT",
                    "base": base,
                    "quote": "USDT",
                    "last": last,
                    "chg24": float(d.get("priceChangePercent") or 0),
                    "high24": float(d.get("highPrice") or last),
                    "low24": float(d.get("lowPrice") or last),
                    "vol24": float(d.get("quoteVolume") or 0),
                    "base_vol24": float(d.get("volume") or 0),
                    "bid": float(d.get("bidPrice") or 0),
                    "ask": float(d.get("askPrice") or 0),
                    "ts": now,
                }
            except (TypeError, ValueError):
                continue
        return out

    def candles(self, symbol: str, interval: str = "5m", limit: int = 288) -> list[dict]:
        sym = symbol.replace("-", "")
        url = (
            f"{self.BASE}/api/v3/klines?symbol={sym}&interval={interval}"
            f"&limit={min(int(limit), 1000)}"
        )
        data = self.http.get_json(url, timeout=20.0)
        if not isinstance(data, list):
            raise SourceError(f"unexpected Binance candles payload for {symbol}")
        bars: list[dict] = []
        for row in data:
            try:
                bars.append(
                    {
                        "ts": int(row[0]) // 1000,
                        "o": float(row[1]),
                        "h": float(row[2]),
                        "l": float(row[3]),
                        "c": float(row[4]),
                        "v": float(row[7] or 0),
                        "closed": True,
                    }
                )
            except (TypeError, ValueError, IndexError):
                continue
        return bars


_SOURCE_CLASSES = {
    "okx": OkxSource,
    "gate": GateSource,
    "binance": BinanceSource,
}


def build_source(name: str, settings: Settings) -> BaseSource:
    cls = _SOURCE_CLASSES.get(name)
    if cls is None:
        raise ValueError(f"unknown source: {name}")
    return cls(settings)


def detect_source(settings: Settings) -> tuple[BaseSource, str]:
    """Pick a reachable source and return (source, note)."""
    if settings.source in _SOURCE_CLASSES:
        src = build_source(settings.source, settings)
        try:
            if not src.ping():
                raise SourceError("ping failed")
        except Exception as exc:
            raise RuntimeError(f"无法连接 {src.label}：{exc}") from exc
        return src, f"已手动锁定 {src.label} 数据源"

    errors: list[str] = []
    # OKX first, but with a short timeout so startup never hangs on a blocked network.
    try:
        okx = build_source("okx", settings)
        saved_retries = okx.http.retries
        okx.http.retries = 0
        try:
            ok = okx.ping()
        finally:
            okx.http.retries = saved_retries
        if ok:
            return okx, "OKX 原生行情已连接（现货 + USDT 永续）"
    except Exception as exc:
        errors.append(f"OKX: {exc}")

    try:
        gate = build_source("gate", settings)
        saved_retries = gate.http.retries
        gate.http.retries = 1
        try:
            ok = gate.ping()
        finally:
            gate.http.retries = saved_retries
        if ok:
            note = "OKX 直连不可用，已自动切换到 Gate.io 公开行情（币种与 OKX 高度重合）"
            return gate, note
    except Exception as exc:
        errors.append(f"Gate: {exc}")

    try:
        binance = build_source("binance", settings)
        saved_retries = binance.http.retries
        binance.http.retries = 1
        try:
            ok = binance.ping()
        finally:
            binance.http.retries = saved_retries
        if ok:
            return binance, "OKX / Gate 均不可用，已切换到 Binance Vision 行情"
    except Exception as exc:
        errors.append(f"Binance: {exc}")

    # The proxy itself may be down while direct Gate/Binance still works.
    # Retry those two without the proxy before giving up at startup.
    if settings.proxy:
        direct = Settings.from_dict(settings.to_dict())
        direct.proxy = ""
        for name in ("gate", "binance"):
            try:
                src = build_source(name, direct)
                saved_retries = src.http.retries
                src.http.retries = 1
                try:
                    ok = src.ping()
                finally:
                    src.http.retries = saved_retries
                if ok:
                    return src, f"代理不可用，已切换到 {src.label} 直连行情"
            except Exception as exc:
                errors.append(f"{name} direct: {exc}")

    raise RuntimeError("没有可用的行情源：" + " | ".join(errors))
