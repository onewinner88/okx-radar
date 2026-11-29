"""OKX 链币雷达 - entrypoint."""
from __future__ import annotations

import argparse
import atexit
import logging
import os
import sys
import threading
import time
import webbrowser

from radar.config import APP_NAME, APP_SUB, DATA_DIR, LOG_FILE, VERSION, Settings, ensure_dirs
from radar.engine import RadarEngine
from radar.server import serve

BANNER = r"""
   ____  _  __ __  __    ____             _
  / __ \| |/ // / / /   / __ \___  ____ _
 / / / /|   // /_/ /   / /_/ / _ \/ __ `/
/ /_/ / /|  / __  /   / _, _/  __/ /_/ /
\____/ /_/ /_/ /_/   /_/ |_|\___/\__,_/
"""


def setup_logging(level: str = "INFO") -> None:
    ensure_dirs()
    fmt = "%(asctime)s %(levelname)s %(name)s | %(message)s"
    handlers: list[logging.Handler] = [
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ]
    logging.basicConfig(level=getattr(logging, level.upper(), logging.INFO), format=fmt, handlers=handlers)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def main() -> int:
    parser = argparse.ArgumentParser(description="OKX 链币雷达 - 1~2 小时拉升/下砸预警")
    parser.add_argument("--host", default=None, help="监听地址，默认 127.0.0.1")
    parser.add_argument("--port", type=int, default=None, help="端口，默认 8770")
    parser.add_argument("--source", choices=["auto", "okx", "gate", "binance"], default=None)
    parser.add_argument("--proxy", default=None, help="HTTP 代理，例如 http://127.0.0.1:7890")
    parser.add_argument("--min-volume", type=float, default=None, help="最小 24h 成交额（USDT）")
    parser.add_argument("--max-pairs", type=int, default=None, help="每轮扫描币种数上限")
    parser.add_argument("--scan-interval", type=float, default=None, help="扫描间隔（秒）")
    parser.add_argument("--no-browser", action="store_true", help="不自动打开浏览器")
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args()

    setup_logging(args.log_level)
    settings = Settings.load()
    if args.host:
        settings.host = args.host
    if args.port:
        settings.port = args.port
    if args.source:
        settings.source = args.source
    if args.proxy is not None:
        settings.proxy = args.proxy
    if args.min_volume is not None:
        settings.min_quote_volume = args.min_volume
    if args.max_pairs is not None:
        settings.max_pairs = args.max_pairs
    if args.scan_interval is not None:
        settings.scan_interval = args.scan_interval
    settings.save()

    print(BANNER)
    print(f"  {APP_NAME}  v{VERSION}  ·  {APP_SUB}")
    print("  " + "-" * 58)
    print("  正在检测行情源（无代理：Gate → Binance；有代理：OKX → Gate → Binance）...")
    try:
        engine = RadarEngine(settings)
    except Exception as exc:
        print(f"  [启动失败] {exc}")
        print("  提示：可配置代理后重试，例如  python run.py --proxy http://127.0.0.1:7890")
        return 1

    print(f"  数据源：{engine.source.label}")
    print(f"  说明：{engine.source_note}")
    print(f"  正在启动扫描器，请稍候...")

    engine.start()
    httpd = None
    port = settings.port
    for attempt in range(6):
        try:
            httpd = serve(engine, settings.host, port)
            break
        except OSError as exc:
            print(f"  端口 {port} 不可用（{exc}），尝试 {port + 1}")
            port += 1
    if httpd is None:
        print("  [启动失败] 没有可用端口")
        return 1
    settings.port = port
    settings.save()

    url = f"http://{settings.host}:{port}"
    try:
        (DATA_DIR / "radar.pid").write_text(str(os.getpid()), encoding="utf-8")
        (DATA_DIR / "desktop_url.txt").write_text(url, encoding="utf-8")
        atexit.register(lambda: (DATA_DIR / "radar.pid").unlink(missing_ok=True))
    except OSError:
        pass
    print("  " + "-" * 58)
    print(f"  控制台：{url}")
    print("  按 Ctrl+C 停止")
    print("  " + "-" * 58)

    if not args.no_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n  正在停止...")
    finally:
        engine.stop()
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
