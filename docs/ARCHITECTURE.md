# 架构设计 · OKX Radar

本文说明「链币雷达 / OKX Radar」的运行架构、数据流、关键模块和设计取舍。README 面向使用者，本文面向开发者和维护者。

## 1. 目标与非目标

### 目标

- 本地运行，不依赖云服务；
- 覆盖 OKX 全量 USDT 现货、USDT 永续、股票代币/股票永续和商品；
- 用 5m K 线 + 多因子规则，输出未来 1–2 小时的拉升/下砸方向、强度、关键价位和交易计划；
- 对每个方向信号做前向验证（1h/2h 回填），让“强度”可以被真实结果检验；
- 数据源异常时自动切换，桌面进程异常时自动恢复；
- 只用 Python 标准库 + 原生 JavaScript，零第三方依赖。

### 非目标

- 不连接私有账户，不保存 API Key/Secret；
- 不自动下单，不构成投资建议；
- 不是 tick 级高频系统，不追求毫秒级延迟；
- 不做完整回测平台（当前以“前向验证”为主）。

## 2. 总体数据流

```mermaid
flowchart LR
    A[OKX Public REST] --> D[Source Adapter]
    B[Gate.io] --> D
    C[Binance Vision] --> D
    D --> E[Radar Engine]
    E --> F[(SQLite WAL)]
    E --> G[In-memory State]
    G --> H[ThreadingHTTPServer]
    H --> I[Vanilla JS Dashboard]
    E --> J[Signal Outcome Evaluator]
    J --> F
    K[Watchdog] --> E
```

- **采集层**：`radar/sources.py` 把不同交易所的 ticker / candle 统一成 `symbol, base, last, chg24, vol24, ts, o/h/l/c/v`。
- **计算层**：`engine.py` 编排 ticker、扫描、元数据、指数、验证、健康检查线程。
- **展示层**：`server.py` 提供 JSON API 和静态文件，`static/` 为无构建步骤的 HTML/CSS/JS。
- **持久化**：SQLite WAL 保存告警、信号快照和验证事件；行情状态只在内存。
- **桌面层**：VBS + `pythonw` + Edge App 模式 + PowerShell watchdog。

## 3. 模块划分

| 文件 | 职责 |
| --- | --- |
| `run.py` | 启动入口；加载配置、探测行情源、启动引擎和 HTTP 服务 |
| `radar/config.py` | 配置数据类、路径、SQLite 文件、目录初始化 |
| `radar/sources.py` | OKX/Gate/Binance 适配器、HTTP keep-alive 连接池、代理、限速、重试、行情源探测 |
| `radar/indicators.py` | EMA、RSI、MACD、ATR、布林带、OBV、重采样等纯函数 |
| `radar/features.py` | 从 5m K 线提取收益、量比、波动、结构、相对强度等特征 |
| `radar/scoring.py` | 规则化拉升/下砸评分、理由、关键位、市场状态 |
| `radar/planner.py` | 入场区、止损、TP1/TP2、R:R、仓位/保证金和观察计划 |
| `radar/classify.py` | 币种叙事、市值层级、风险标签、股票/公司币归属 |
| `radar/stocks.py` | 股票注册表、国家/地区/国内外、行业、国内公司币表 |
| `radar/indices.py` | 新浪财经指数行情（纳指、标普、上证、恒生、日经、KOSPI） |
| `radar/engine.py` | 线程编排、候选池、扫描、状态序列化、SQLite、验证、故障切换 |
| `radar/server.py` | JSON API、静态文件服务、CORS、错误处理 |
| `static/` | 原生 JS 仪表盘、主题、分页、图表、设置、交易计划 |
| `启动雷达.vbs` | 健康检查 → 启动 `pythonw` → 启动 watchdog → 打开 Edge App 窗口 |
| `watchdog.ps1` | 连续 3 次健康检查失败自动重启；`stopped.flag` 防止误拉起 |

## 4. 线程与调度

`RadarEngine.start()` 启动以下 daemon 线程：

| 线程 | 周期 | 作用 |
| --- | --- | --- |
| ticker-loop | 20s | 全市场 ticker、滚动报价历史、微观异动、市场宽度 |
| scan-loop | 120s（默认） | 选候选、拉 5m K 线、计算特征/评分/计划 |
| meta-loop | 600s | CoinLore 市值/排名，失败时降级 |
| index-loop | 60s | 中美日韩指数 |
| eval-loop | 60s | 回填 1h/2h 信号结果 |
| health-loop | 30s | ticker 延迟监控、自动切换数据源 |
| price-alert-loop | 5s | 检查用户标记的目标价，触发提醒 |

扫描内部使用 `ThreadPoolExecutor(max_workers=14)` 并发请求 K 线；HTTP 层使用 keep-alive 连接池和最小请求间隔，降低 TLS 握手和限频成本。

## 5. 行情源与故障切换

### 5.1 统一接口

`BaseSource` 定义：

```python
ping() -> bool
tickers() -> dict[str, Ticker]
candles(symbol, bar="5m", limit=288) -> list[Candle]
```

`build_source(name, settings)` 构造具体适配器；`detect_source(settings)` 在启动时探测：无代理按 `Gate → Binance → OKX`，有代理按 `OKX → Gate → Binance`。

### 5.2 启动探测

`detect_source` 会：

1. 如果配置指定了 `source=okx/gate/binance`，优先该源；
2. `source=auto` 时：
   - 代理留空（不翻墙）：Gate → Binance → OKX；
   - 填了代理：OKX → Gate → Binance；
3. 返回数据源对象和 `source_note`，在 UI 顶部显示。

### 5.3 运行时切换

`health-loop` 根据 `last_ticker_ok` 和连续失败次数判断：

- `ticker_age > 35s`：`degraded`；
- `ticker_age > 75s` 或连续失败 ≥3：`down`，触发 `_try_failover`；
- 依次尝试其他源（同一代理配置），再尝试 Gate/Binance 直连；
- 切换成功后清空旧 ticker/信号/K 线缓存，避免混源；
- 记录 `failover_events`，UI 显示最近一次切换原因。

### 5.4 局限

- 代理挂了且所有直连都不可用时，只能显示 `down`，无法变出数据；
- Gate 的股票标的少于 OKX，切换后股票覆盖会变化；
- 不同交易所的 symbol 命名/合约规格不完全一致，当前以 `BASE-USDT` 归一化。

## 6. 候选池与全量扫描

`_select_candidates()`：

1. 主流币（BTC/ETH/ZEC/SOL/XRP/BNB/DOGE/ADA/AVAX/LINK）强制加入；
2. `WATCH_COINS`（AKE/IRYS）强制加入；
3. 所有股票/股票永续（`stock_meta` 命中）强制加入；
4. 按 24h 成交额、涨跌幅、量比、5m 动量计算活动度，补足 `max_pairs`；
5. 默认 `max_pairs=1500`、`min_quote_volume=0`，因此一轮可以覆盖 OKX 当前全部约 760 个、Gate 约 1080 个非稳定币/非杠杆标的。

扫描结果写入 `self.signals`；状态接口只序列化精简字段，交易计划保留摘要。

## 7. 特征、评分与计划

### 7.1 特征

`features.compute()` 从 5m K 线提取：

- 多周期收益：5m/15m/30m/1h/2h；
- 量能：当前量 / 均量、1h 量比、成交额；
- 波动：ATR%、布林带位置、24h 高低点；
- 结构：20 根高低点、突破/跌破、趋势；
- 动量：RSI、MACD、EMA 排列；
- 相对强度：相对 BTC 的 1h/24h 表现；
- 微观：ticker 滚动历史里的 1m/5m/15m 变化和量比。

### 7.2 评分

`scoring.score()` 输出：

```text
direction: pump / dump / watch / neutral
score: 0–100
pump/dump: 分项分
reasons: 解释列表
levels: 关键位
regime: 市场状态
```

评分是**规则加权**，不是机器学习模型。优势是可解释、零依赖、易调参；劣势是权重来自人工经验，需要前向验证校准。

### 7.3 计划

`planner.build()` 生成：

- 方向、setup、入场区（entry_low/entry_mid/entry_high）；
- 结构止损、TP1/TP2、R:R；
- 按 `account_equity × risk_pct` 计算风险金额；
- 按 `entry/stop` 距离计算数量、名义价值、保证金；
- 观察信号给条件计划；现货下砸给减仓/规避计划。

> 当前仓位按“币数量”计算，尚未接入 OKX `ctVal/lotSz/minSz` 等合约规格；实盘前必须自行核对。

## 8. 信号验证

### 8.1 事件生成

每次扫描中，满足以下条件的信号写入 `signal_events`：

- `direction in (pump, dump)`；
- `score >= 55`；
- 计划有有效的 `entry/stop/tp1`；
- 同一 `(symbol, direction)` 在 90 分钟内视为同一事件，只更新峰值分数，避免每 60 秒重复建事件。

### 8.2 回填

`eval-loop` 每 60 秒：

- 取 5 分钟前及更早的 open 事件；
- 用内存 K 线或按需拉取 5m K 线；
- 计算 1h/2h 方向收益、MFE、MAE；
- 按时间顺序判断先触发 TP1 还是先触发止损；
- 结果写回 `status=win/loss/expired`；
- `ret_2h` 只在满 2h 后写入，避免进行中样本污染。

### 8.3 指标

- 胜率 = wins / (wins + losses)；
- 平均 2h 收益（方向性，做空时取反）；
- 盈亏因子 R = 正 R 总和 / 负 R 绝对值；
- R = 以止损距离为 1 的风险单位；
- 按强度、方向、板块、市值层级分组。

### 8.4 价格提醒

用户通过详情抽屉或「价格提醒」页创建：

```text
symbol + target + condition(above/below) + note
```

- `price-alert-loop` 每 5 秒遍历 active 且未触发的提醒；
- 用当前 ticker `last` 判断 `above: price >= target` / `below: price <= target`；
- 触发后写 `triggered_ts/triggered_price`，`active=0`，加入 `price_events`；
- 重置后重新 armed，暂停/恢复只改 `active`；
- 前端轮询 `/api/state`，对比 `price_alert_events` 的 `id:ts`，新事件才弹 Toast / Notification；
- 首次页面加载会把已有事件标记为已读，避免重复弹旧提醒。

## 9. 数据库

SQLite 文件：`data/radar.db`，WAL 模式。

```sql
alerts(id, ts, symbol, kind, kind_label, price, move5, vol_mult, detail)
signals(id, ts, symbol, direction, score, pump, dump, price, expected, detail)
signal_events(
  id, symbol, base, direction, side, first_ts, last_ts,
  entry, stop, tp1, tp2, score, max_score,
  sector, tier, market, plan_action, status,
  ret_1h, ret_2h, mfe, mae, hit_tp, hit_stop, resolved_ts, detail
)
price_alerts(
  id, symbol, base, target, condition, note,
  created_ts, triggered_ts, triggered_price, active
)
```

数据库不进入 Git；`data/*.db*` 已在 `.gitignore`。

## 10. HTTP 与前端

- `ThreadingHTTPServer`，`HTTP/1.1` keep-alive；
- JSON 使用紧凑分隔符，`ensure_ascii=False`；
- 静态文件只允许 `static/` 目录，防止路径穿越；
- API 文档见 [API.md](API.md)。

前端无构建步骤：

- `app.js` 单文件，约 1800 行；
- 每 8 秒拉 `/api/state`；
- 主雷达 100 条/页，全市场 50 条/页，股票板块按集团分组；
- 主题通过 `html[data-theme]` + CSS 变量 + `localStorage`；
- 图表用 Canvas 手绘 K 线、EMA、成交量、sparkline。

### 10.1 详情加载兜底

- 详情请求 15 秒超时；
- K 线失败但 ticker 存在时，后端返回 HTTP 200 + `quote` + `message`，不返回裸 404；
- 前端失败时优先用 `/api/state` 中已有信号/报价渲染，再给重试按钮；
- `/api/coin/BTC` 自动补全为 `BTC-USDT`；
- JSON 序列化过滤 `NaN/Infinity`，避免浏览器 `JSON.parse` 整页失败。

### 10.2 异动检测

- ticker-loop 每 20 秒为每个非稳定币/非杠杆标的追加一条 `(ts, price, vol24)`；
- 5m 阈值 2%，1m 阈值 2.5%，5m ≥5% 记为 melt/crash，15m ≥8% 记为大脉冲；
- 使用采样窗口的最高/最低，而不是只看当前价与 5 分钟前价格，能抓到冲高回落/插针收回；
- 5m 成交额门槛在 `alert_min_vol_5m` 与 `24h 成交额 × 0.5%` 之间取小值，避免小市值永远达不到 5 万；
- 同一 `(symbol, kind)` 15 分钟去重，重复触发会更新计数并移动到列表顶部；
- 启动/切换数据源会清空 ticker 历史，需要约 5 分钟暖机，`state.meta.alert_warmup` 暴露剩余秒数。

## 11. 桌面与恢复

```text
桌面快捷方式
  → wscript.exe 启动雷达.vbs
    → 检查 /api/health
    → 若未运行：cmd /c pythonw run.py --no-browser >> data/desktop.log 2>&1
    → 启动 powershell watchdog.ps1（命名互斥锁，防重复）
    → Edge --app=http://127.0.0.1:8770
```

- 关闭 Edge 窗口不会停止后台；
- 「停止链币雷达」写 `data/stopped.flag`，停止服务 + watchdog；
- watchdog 连续 3 次健康检查失败才重启，避免启动期误判；
- 移动目录后运行 `create_shortcut.ps1` 重建快捷方式。

## 12. 性能与容量

当前 OKX 约 760 个标的：

- 全量扫描约 55–70 秒（14 并发、keep-alive）；
- 扫描间隔 180 秒；
- `/api/state` 约 1.7 MB，前端 8 秒轮询；
- 主雷达 100 条/页，避免 700+ 行 DOM + Canvas 同时渲染。

进一步优化方向：

- WebSocket/SSE 增量推送；
- 热/温/冷分层扫描；
- 主表虚拟滚动；
- 合约规格接入；
- 真实回测与参数校准。

## 13. 已知限制

1. 规则评分没有经过长期样本验证，胜率会随市场状态变化；
2. 股票代币/股票永续不是真实股票订单簿，存在溢价、资金费率和流动性差异；
3. 股票注册表和国内公司币表是人工维护的，新标的可能暂时落到“山寨/其他”；
4. 未接入账户，不执行下单；
5. 依赖本机 Python；桌面版不是单文件 exe；
6. OKX 直连依赖代理节点，节点质量会影响稳定性；
7. `CORS: *` 且默认只绑定 `127.0.0.1`，不要直接暴露到公网。

---

最后更新：2026-11-03
