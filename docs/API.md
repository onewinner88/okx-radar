# HTTP API · OKX Radar

服务默认监听 `127.0.0.1:8770`，端口被占用时自动递增。所有接口返回 JSON，开发时可直接用浏览器或 `curl` 调试。

> 这是本地只读行情接口，不包含下单、账户、API Key 相关能力。

## 1. 约定

- Base URL：`http://127.0.0.1:8770`
- Content-Type：`application/json; charset=utf-8`
- 成功响应：HTTP 200 + JSON
- 错误响应：HTTP 4xx/5xx

```json
{ "ok": false, "error": "not found" }
```

- 默认只绑定 `127.0.0.1`，不要暴露到公网。
- 响应带 `Cache-Control: no-store`。

## 2. 接口总览

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/state` | 全量仪表盘状态：信号、告警、板块、指数、元信息 |
| GET | `/api/market` | 全市场分页检索 |
| GET | `/api/health` | 健康检查、数据源延迟、扫描状态 |
| GET | `/api/performance` | 信号验证统计 |
| GET | `/api/settings` | 读取当前设置 |
| POST | `/api/settings` | 修改设置 |
| GET | `/api/coin/{symbol}` | 单个标的详情；未扫描标的按需计算 |
| GET | `/api/price-alerts` | 价格提醒列表 + 触发事件 |
| POST | `/api/price-alerts` | 新建价格提醒 |
| POST | `/api/price-alerts/{delete,reset,toggle}` | 删除 / 重新监控 / 暂停恢复 |
| GET | `/api/alerts` | 最近告警 |
| GET | `/api/sectors` | 板块聚合 |
| POST | `/api/refresh` | 立即触发一次扫描 |
| GET | `/`、`/static/*` | 仪表盘与静态资源 |

## 3. `GET /api/state`

返回当前内存状态。数据量较大（约 1.5–1.8 MB），前端默认 8 秒轮询一次。

响应主要字段：

```json
{
  "meta": {
    "source": "okx",
    "source_label": "OKX",
    "source_note": "OKX 原生行情已连接（现货 + USDT 永续）",
    "source_health": "ok",
    "ticker_age": 3,
    "alert_warmup": 0,
    "tracked": 761,
    "universe": 771,
    "scanning": false,
    "progress": 761,
    "total": 761,
    "last_scan_seconds": 62.1,
    "next_scan_in": 58,
    "counts": { "pump": 1, "dump": 4, "watch": 29 },
    "updated": 1790000000
  },
  "signals": [
    {
      "symbol": "BTC-USDT",
      "base": "BTC",
      "price": 76000.0,
      "chg24": -1.2,
      "direction": "neutral",
      "score": 37.1,
      "sector": "major",
      "sector_label": "主流币",
      "asset_class": "crypto",
      "region": null,
      "company_label": null,
      "plan": { "action": "wait", "action_label": "观望" },
      "reasons": [{ "text": "..." }],
      "spark": [75900.0, 76010.0]
    }
  ],
  "alerts": [],
  "price_alerts": [],
  "price_alert_events": [],
  "sectors": [],
  "indices": [],
  "counts": {},
  "disclaimer": "..."
}
```

### 信号对象关键字段

| 字段 | 说明 |
| --- | --- |
| `direction` | `pump` / `dump` / `watch` / `neutral` |
| `score` | 0–100 规则强度 |
| `asset_class` | `crypto` / `stock` / `commodity` |
| `region` | 股票/公司币所属：`CN` 国内、`FOREIGN` 海外 |
| `region_label` | `国内` / `海外` |
| `country` / `country_label` | 具体国家/地区，如 `TW` / `中国台湾` |
| `company_label` | 国内公司币的「中国公司」标记 |
| `stock_sector_label` | 股票细分行业 |
| `plan` | 交易计划摘要 |
| `reasons` | 信号解释 |
| `spark` | 最近 36 根 5m 收盘价缩略图 |

## 4. `GET /api/market`

全市场分页接口，数据来自当前 ticker 快照 + 分类信息。

### 参数

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `page` | `1` | 页码 |
| `size` | `50` | 每页条数，10–100 |
| `q` | 空 | 搜索代码、公司名、项目名 |
| `kind` | `all` | `all` / `stock` / `crypto` / `cn` |
| `sort` | `vol` | `vol` / `chg` / `score` / `symbol` |

`kind=cn` 表示“国内公司”：国内股票 + 有中国公司/团队关联的代币。

### 示例

```bash
curl "http://127.0.0.1:8770/api/market?kind=cn&page=1&size=10"
```

```json
{
  "total": 24,
  "page": 1,
  "size": 10,
  "pages": 3,
  "counts": { "all": 24, "stock": 15, "crypto": 9, "commodity": 0, "cn": 24, "foreign": 0 },
  "items": [
    {
      "symbol": "TSM-USDT",
      "base": "TSM",
      "name": "台积电 ADR",
      "asset_class": "stock",
      "region": "CN",
      "region_label": "国内",
      "country_label": "中国台湾",
      "company_label": null,
      "sector": "stocks",
      "sector_label": "代币化股票",
      "tier_label": "中盘",
      "market_label": "永续",
      "price": 398.56,
      "chg24": -3.85,
      "vol24": 3320000,
      "direction": "neutral",
      "score": 44.2,
      "plan_label": "观望",
      "plan_action": "wait",
      "has_signal": true
    }
  ],
  "updated": 1790000000
}
```

## 5. `GET /api/health`

```json
{
  "ok": true,
  "source": "okx",
  "source_label": "OKX",
  "signals": 761,
  "tickers": 771,
  "missing_signals": 0,
  "alerts": 37,
  "last_scan": 1790000000,
  "uptime": 3600,
  "ticker_age": 4,
  "source_health": "ok",
  "alert_warmup": 0,
  "errors": []
}
```

`ticker_age` 超过 60 秒会触发前端延迟提示；超过 75 秒/连续失败会触发自动切换。

## 6. `GET /api/performance`

参数：`days`，默认 7，范围 1–90。

```json
{
  "since_days": 7,
  "summary": {
    "total": 254,
    "resolved": 100,
    "open": 154,
    "wins": 68,
    "losses": 24,
    "expired": 8,
    "win_rate": 73.9,
    "avg_ret_1h": 2.01,
    "avg_ret_2h": 2.25,
    "avg_mfe": 5.92,
    "avg_mae": 3.83,
    "avg_r": 1.02,
    "profit_factor": 5.22
  },
  "by_score": [],
  "by_direction": [],
  "by_sector": [],
  "by_tier": [],
  "by_market": [],
  "recent": [],
  "failovers": []
}
```

口径：

- `win_rate = wins / (wins + losses)`，不含 expired；
- `avg_ret_2h` 是方向性收益（做空取反）；
- `profit_factor` 使用 R 倍数：正 R 总和 / 负 R 绝对值；
- `ret_2h` 只在满 2 小时后写入。

## 7. `GET /api/coin/{symbol}`

示例：`/api/coin/BTC-USDT`、`/api/coin/AKE-USDT`。

返回：

```json
{
  "signal": { "...": "同 /api/state 的信号对象" },
  "chart": {
    "candles": [[ts, o, h, l, c, v]],
    "ema9": [],
    "ema21": []
  },
  "quote": {
    "symbol": "BTC-USDT",
    "price": 76000.0,
    "chg24": -1.2,
    "vol24": 123456789,
    "market_label": "现货"
  },
  "message": null
}
```

- 已扫描标的直接返回内存信号；
- 未深度扫描的标的会按需拉 5m K 线，计算特征/评分/计划后返回；
- **K 线拉取失败但 ticker 存在时仍返回 HTTP 200**：`chart.candles=[]`、`message` 说明原因、`quote` 给出最新报价；
- 标的完全不存在时返回 404；
- 支持 `BTC` 简写，会自动补 `-USDT`。

## 7.1 价格提醒

### `GET /api/price-alerts`

```json
{
  "alerts": [
    {
      "id": 4,
      "symbol": "TSM-USDT",
      "base": "TSM",
      "target": 433.48,
      "condition": "above",
      "condition_label": "突破/到达上方",
      "note": "突破前高观察",
      "created_ts": 1793798600,
      "triggered_ts": null,
      "triggered_price": null,
      "active": true,
      "status": "active",
      "status_label": "监控中",
      "current": 401.4,
      "distance_pct": 7.99,
      "market_label": "永续"
    }
  ],
  "events": []
}
```

### `POST /api/price-alerts`

```json
{ "symbol": "TSM-USDT", "target": 433.48, "condition": "above", "note": "突破前高观察" }
```

- `condition`：`above`（价格 ≥ 目标）或 `below`（价格 ≤ 目标）；
- 后台每 5 秒检查一次；
- 触发后 `active=0`、`triggered_ts/triggered_price` 写入，并出现在 `events`；
- 同一个标的 + 条件 + 目标价的未触发提醒不允许重复创建。

### `POST /api/price-alerts/delete|reset|toggle`

```json
{ "id": 4 }
```

- `delete`：删除提醒；
- `reset`：重新监控（清除触发状态）；
- `toggle`：暂停 / 恢复。

## 8. `GET /api/settings` / `POST /api/settings`

GET 返回可修改字段：

```json
{
  "source": "auto",
  "proxy": "http://127.0.0.1:7897",
  "min_quote_volume": 0,
  "max_pairs": 1500,
  "scan_interval": 120,
  "ticker_interval": 20,
  "signal_threshold": 55,
  "alert_move_5m": 2,
  "alert_vol_mult": 3,
  "alert_min_vol_5m": 50000,
  "account_equity": 10000,
  "risk_pct": 1,
  "leverage": 1,
  "sound": false
}
```

POST 只更新传入字段：

```bash
curl -X POST http://127.0.0.1:8770/api/settings \
  -H "Content-Type: application/json" \
  -d '{"max_pairs":1500,"min_quote_volume":0,"scan_interval":120}'
```

返回：

```json
{ "ok": true, "updated": { "...": "..." } }
```

注意：

- `source`/`proxy` 修改后通常需要重启才能重新探测；
- 设置写入 `data/config.json`，该文件不进入 Git；
- 不保存 API Key/Secret。

## 9. 其他

### `GET /api/alerts`

```json
{ "alerts": [ { "id": 1, "kind": "pump", "symbol": "AKE-USDT" } ] }
```

### `GET /api/sectors`

```json
{ "sectors": [ { "key": "l1", "label": "公链 L1", "count": 20 } ] }
```

### `POST /api/refresh`

触发一次扫描，立即返回：

```json
{ "ok": true }
```

## 10. 静态资源

- `/`、`/index.html` → `static/index.html`
- `/static/app.js`、`/static/style.css`、图片等
- 服务端做了路径穿越检查，只允许 `static/` 下的文件。

## 11. curl 示例

```bash
curl http://127.0.0.1:8770/api/health
curl "http://127.0.0.1:8770/api/market?kind=cn&size=5"
curl "http://127.0.0.1:8770/api/performance?days=7"
curl "http://127.0.0.1:8770/api/coin/TSM-USDT"
curl -X POST http://127.0.0.1:8770/api/refresh
```
