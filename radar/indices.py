"""Major equity-index quotes for the stock board (Sina Finance).

This is a lightweight, read-only market-context feed.  It is deliberately
separate from the OKX/Gate signal engine: indices are display context, not
1-2h trading signals.
"""
from __future__ import annotations

import re
import time
import urllib.request
from typing import Optional

_INDICES = [
    ("int_nasdaq", "纳斯达克", "US", "美国"),
    ("int_sp500", "标普 500", "US", "美国"),
    ("int_sh000001", "上证指数", "CN", "中国"),
    ("int_hangseng", "恒生指数", "CN", "中国香港"),
    ("int_nikkei", "日经 225", "JP", "日本"),
    ("b_KOSPI", "KOSPI", "KR", "韩国"),
]

_URL = "https://hq.sinajs.cn/list=" + ",".join(code for code, *_ in _INDICES)


class IndexFeed:
    def __init__(self) -> None:
        self._last: list[dict] = []

    def fetch(self) -> list[dict]:
        req = urllib.request.Request(
            _URL,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                "Referer": "https://finance.sina.com.cn/",
                "Accept": "*/*",
            },
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read()
        text = raw.decode("gbk", errors="replace")
        found: dict[str, str] = {}
        for m in re.finditer(r'hq_str_([A-Za-z0-9_]+)="([^"]*)"', text):
            found[m.group(1)] = m.group(2)
        out: list[dict] = []
        for code, name, country, country_label in _INDICES:
            raw_value = found.get(code, "")
            fields = raw_value.split(",")
            if len(fields) < 4:
                continue
            try:
                price = float(fields[1])
                change = float(fields[2])
                pct = float(fields[3])
            except (TypeError, ValueError):
                continue
            if price <= 0:
                continue
            out.append(
                {
                    "code": code,
                    "name": name,
                    "country": country,
                    "country_label": country_label,
                    "price": price,
                    "change": change,
                    "pct": pct,
                    "ts": int(time.time()),
                }
            )
        if out:
            self._last = out
        return out or list(self._last)
