"""Tiny HTTP server: JSON API + static dashboard."""
from __future__ import annotations

import json
import logging
import math
import mimetypes
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from .config import STATIC_DIR, Settings
from .engine import RadarEngine

log = logging.getLogger("radar.server")


def _safe_json(value):
    """Replace non-finite floats so JSON.parse() never sees NaN/Infinity."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {str(k): _safe_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_safe_json(v) for v in value]
    return value


class RadarHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr, handler, engine: RadarEngine):
        super().__init__(addr, handler)
        self.engine = engine

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionResetError, BrokenPipeError, ConnectionAbortedError)):
            return
        super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    server_version = "OKXRadar/1.0"
    protocol_version = "HTTP/1.1"

    @property
    def engine(self) -> RadarEngine:
        return self.server.engine  # type: ignore[attr-defined]

    def log_message(self, fmt: str, *args) -> None:
        log.debug("%s - %s", self.address_string(), fmt % args)

    def _json(self, obj, status: int = 200) -> None:
        body = json.dumps(
            _safe_json(obj), ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store, max-age=0")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _error(self, status: int, message: str) -> None:
        self._json({"ok": False, "error": message}, status)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            if path == "/api/state":
                self._json(self.engine.state())
            elif path == "/api/market":
                qs = parse_qs(parsed.query)
                def arg(key: str, default: str) -> str:
                    return (qs.get(key) or [default])[0]
                try:
                    page = int(arg("page", "1") or 1)
                except ValueError:
                    page = 1
                try:
                    size = int(arg("size", "50") or 50)
                except ValueError:
                    size = 50
                self._json(
                    self.engine.market_page(
                        page=page,
                        size=size,
                        q=arg("q", ""),
                        kind=arg("kind", "all"),
                        sort=arg("sort", "vol"),
                    )
                )
            elif path == "/api/health":
                self._json(self.engine.health())
            elif path == "/api/performance":
                qs = parse_qs(parsed.query)
                raw_days = (qs.get("days") or ["7"])[0]
                try:
                    days = int(raw_days)
                except ValueError:
                    days = 7
                self._json(self.engine.performance(days))
            elif path == "/api/price-alerts":
                self._json(
                    {
                        "alerts": self.engine.price_alerts_view(),
                        "events": list(self.engine.price_events),
                    }
                )
            elif path == "/api/settings":
                s = self.engine.settings
                self._json(
                    {
                        "source": s.source,
                        "proxy": s.proxy,
                        "min_quote_volume": s.min_quote_volume,
                        "max_pairs": s.max_pairs,
                        "scan_interval": s.scan_interval,
                        "ticker_interval": s.ticker_interval,
                        "signal_threshold": s.signal_threshold,
                        "alert_move_5m": s.alert_move_5m,
                        "alert_vol_mult": s.alert_vol_mult,
                        "alert_min_vol_5m": s.alert_min_vol_5m,
                        "account_equity": s.account_equity,
                        "risk_pct": s.risk_pct,
                        "leverage": s.leverage,
                        "sound": s.sound,
                    }
                )
            elif path.startswith("/api/coin/"):
                symbol = unquote(path[len("/api/coin/") :])
                data = self.engine.detail(symbol)
                if data is None:
                    self._error(404, f"未找到 {symbol}")
                else:
                    self._json(data)
            elif path == "/api/alerts":
                state = self.engine.state()
                self._json({"alerts": state["alerts"]})
            elif path == "/api/sectors":
                state = self.engine.state()
                self._json({"sectors": state["sectors"]})
            elif path in ("/", "/index.html"):
                self._serve_static("index.html")
            elif path.startswith("/static/"):
                self._serve_static(path[len("/static/") :])
            elif path == "/favicon.ico":
                self._json({"ok": True})
            else:
                self._error(404, "not found")
        except Exception as exc:
            log.exception("GET %s failed", path)
            self._error(500, str(exc))

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length > 1_000_000:
                self._error(413, "payload too large")
                return
            raw = self.rfile.read(length) if length else b"{}"
            try:
                payload = json.loads(raw.decode("utf-8") or "{}")
            except json.JSONDecodeError:
                self._error(400, "invalid json")
                return
            if path == "/api/refresh":
                self.engine.refresh()
                self._json({"ok": True})
            elif path == "/api/price-alerts":
                result = self.engine.add_price_alert(
                    payload.get("symbol"),
                    payload.get("target"),
                    payload.get("condition"),
                    payload.get("note", ""),
                )
                self._json(result, 200 if result.get("ok") else 400)
            elif path in ("/api/price-alerts/delete", "/api/price-alerts/reset", "/api/price-alerts/toggle"):
                try:
                    alert_id = int(payload.get("id"))
                except (TypeError, ValueError):
                    self._error(400, "invalid alert id")
                    return
                if path.endswith("/delete"):
                    result = self.engine.delete_price_alert(alert_id)
                elif path.endswith("/reset"):
                    result = self.engine.reset_price_alert(alert_id)
                else:
                    result = self.engine.toggle_price_alert(alert_id)
                self._json(result, 200 if result.get("ok") else 400)
            elif path == "/api/settings":
                result = self.engine.update_settings(payload)
                self._json(result)
            else:
                self._error(404, "not found")
        except Exception as exc:
            log.exception("POST %s failed", path)
            self._error(500, str(exc))

    def _serve_static(self, rel: str) -> None:
        rel = rel.lstrip("/").replace("\\", "/")
        target = (STATIC_DIR / rel).resolve()
        root = STATIC_DIR.resolve()
        if root not in target.parents and target != root:
            self._error(403, "forbidden")
            return
        if not target.exists() or not target.is_file():
            self._error(404, "not found")
            return
        data = target.read_bytes()
        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        try:
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass


def serve(engine: RadarEngine, host: str, port: int) -> RadarHTTPServer:
    httpd = RadarHTTPServer((host, port), Handler, engine)
    return httpd
