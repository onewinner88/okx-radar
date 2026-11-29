# 开发与维护指南 · OKX Radar

## 1. 环境要求

- Python **3.9+**（推荐 3.11/3.12/3.15）
- Windows 10/11（桌面窗口和 watchdog 依赖 Windows；核心服务和网页可跨平台）
- 无需 pip 依赖，标准库即可运行
- 浏览器：Edge / Chrome（桌面版使用 Edge App 模式）

检查：

```bat
python --version
```

## 2. 获取与启动

```bat
git clone https://github.com/<your-account>/okx-radar.git
cd okx-radar
python run.py
```

打开 <http://127.0.0.1:8770>。

首次启动会：

1. 读 `data/config.json`（不存在则用默认值）；
2. 探测数据源：
   - 代理留空（默认，不翻墙）：Gate → Binance → OKX；
   - 填了代理：OKX → Gate → Binance；
3. 启动扫描器；
4. 启动 HTTP 服务。

端口被占用会自动 +1，以控制台/`data/desktop_url.txt` 为准。

## 3. 目录结构

```text
okx-radar/
├─ run.py
├─ radar/
│  ├─ config.py
│  ├─ sources.py
│  ├─ indicators.py
│  ├─ features.py
│  ├─ scoring.py
│  ├─ planner.py
│  ├─ classify.py
│  ├─ stocks.py
│  ├─ indices.py
│  ├─ engine.py
│  └─ server.py
├─ static/
│  ├─ index.html
│  ├─ style.css
│  └─ app.js
├─ docs/
│  ├─ ARCHITECTURE.md
│  ├─ API.md
│  ├─ DEVELOPMENT.md
│  └─ *.png
├─ data/                 # 运行时数据，不提交
├─ assets/               # 图标
├─ 启动雷达.vbs
├─ 停止雷达.vbs
├─ stop_radar.ps1
├─ watchdog.ps1
├─ create_shortcut.ps1
└─ README.md
```

## 4. 配置

配置对象在 `radar/config.py`，运行时覆盖文件为 `data/config.json`。

常用字段：

| 字段 | 默认 | 说明 |
| --- | --- | --- |
| `source` | `auto` | `auto` / `okx` / `gate` / `binance` |
| `proxy` | 空 | HTTP CONNECT 代理；**留空=不翻墙直连 Gate/Binance** |
| `min_quote_volume` | `0` | 0 = 覆盖全部标的 |
| `max_pairs` | `1500` | 每轮最多扫描数 |
| `scan_interval` | `180` | 扫描间隔（秒） |
| `ticker_interval` | `20` | ticker 刷新间隔 |
| `signal_threshold` | `55` | 拉升/下砸信号阈值 |
| `watch_threshold` | `45` | 观察阈值 |
| `account_equity` | `10000` | 计划用的账户权益 |
| `risk_pct` | `1` | 单笔风险 % |
| `leverage` | `1` | 计划用的杠杆 |
| `host` / `port` | `127.0.0.1` / `8770` | 服务监听 |

示例配置见根目录 `config.example.json`。**不要提交自己的 `data/config.json`**（可能含代理地址）。

## 5. 修改分类

### 5.1 增加股票/股票代币

编辑 `radar/stocks.py`：

```python
_register(["NVDA"], "英伟达", "US", "semiconductor")
_register(["BABA", "BABAG"], "阿里巴巴", "CN", "internet")
```

字段：

- `codes`：基础代码；`stock_meta` 会自动兼容 `X` 前缀和 `G` 后缀；
- `name`：公司名；
- `country`：`CN` / `HK` / `TW` / `US` / `JP` / `KR` / `NL` / `DE` / `GB` / `CH` / `CA` / `FI` / `SG` / `AU` / `OTHER`；
- `sector`：`semiconductor` / `tech` / `internet` / `ai` / `ev` / `finance` / `healthcare` / `consumer` / `etf` / `energy` / `media` / `space` / `logistics` / `realestate` / `robotics` / `materials` / `other`。

`country` 在 `DOMESTIC_COUNTRIES`（CN/HK/TW）内会自动得到 `region=CN`（国内），否则 `FOREIGN`（海外）。

### 5.2 增加国内公司币

编辑 `radar/stocks.py` 的 `CN_COMPANY_COINS`：

```python
"OKB": {"company": "OKX / OK 集团", "sector": "exchange"},
"ONT": {"company": "本体 Ontology", "sector": "l1"},
```

分类结果会带：

- `company_label="中国公司"`；
- `region="CN"` / `region_label="国内"`；
- 若原来会落到 `alt`，优先使用这里的 `sector`，不再归入山寨。

### 5.3 增加叙事分类

编辑 `radar/classify.py` 的 `_GROUPS` 或 `SECTOR_LABELS`。新增类型后，前端会自动从 `/api/sectors` 读取并显示筛选。

## 6. 前端开发

无构建步骤。修改 `static/index.html`、`static/style.css`、`static/app.js` 后刷新浏览器。

约定：

- 所有用户输入进 HTML 前用 `esc()` / `escAttr()`；
- 主雷达分页 100 条/页；
- 全市场分页 50 条/页；
- 主题用 `html[data-theme]` + CSS 变量；
- 图表用 Canvas，颜色优先读 `cssVar('--...')`。

调试：

- 浏览器 DevTools → Network 看 `/api/state` 大小；
- `?tab=stocks`、`?tab=market`、`?tab=perf` 直接打开对应页；
- `?theme=ocean` 测试主题；
- `?symbol=BTC-USDT` 直接打开详情。

## 7. 数据源适配

新增交易所：

1. 继承 `BaseSource`，实现 `ping` / `tickers` / `candles`；
2. 在 `_SOURCE_CLASSES` 注册；
3. 在 `build_source` 加分支；
4. 归一化 ticker 字段：`symbol, base, last, chg24, vol24, market`；
5. 归一化 K 线：`ts, o, h, l, c, v`（秒级时间戳）。

当前实现：

- OKX：现货 + USDT 永续；
- Gate：现货；
- Binance Vision：日线/历史兜底。

## 8. 本地校验

```bat
python -m compileall -q radar run.py
node --check static/app.js
```

如果安装了 Node；没有 Node 可跳过 JS 检查。

手动冒烟：

```bat
python run.py --no-browser
curl http://127.0.0.1:8770/api/health
curl "http://127.0.0.1:8770/api/market?kind=cn&size=5"
curl "http://127.0.0.1:8770/api/performance?days=7"
```

## 9. 桌面版

```bat
create_shortcut.ps1
```

会为当前桌面创建：

- 链币雷达
- 停止链币雷达

运行链：

```text
启动雷达.vbs → pythonw run.py --no-browser → watchdog.ps1 → Edge --app
```

停止：

```text
停止雷达.vbs → stop_radar.ps1 → 写 stopped.flag → 杀服务/watchdog
```

注意：

- 移动目录后必须重新运行 `create_shortcut.ps1`；
- 关闭窗口不会停后台；
- `data/desktop.log` 是启动日志；
- 不要把 `data/` 提交到 Git。

## 10. 代理与网络

**不需要翻墙时，把 `proxy` 留空**：

- 程序按 Gate → Binance → OKX 探测；
- Gate/Binance 直连可用；
- OKX 通常被 DNS/SNI 阻断，不参与优先探测。

需要 OKX 原生行情时：

1. Clash Verge / Mihomo 开启混合端口（常见 7897）；
2. 设置 `data/config.json`：

```json
{ "source": "auto", "proxy": "http://127.0.0.1:7897" }
```

3. 重启程序。

程序会优先 OKX；失败后 Gate；运行中 ticker 延迟超过阈值会尝试自动切换。

## 11. 常见问题

### 端口被占用

`run.py` 会自动 8770 → 8775 递增，查看控制台或 `data/desktop_url.txt`。

### 启动后没有信号

- 首次扫描需要 45–75 秒；
- 看 `/api/health` 的 `signals`、`scanning`、`missing_signals`；
- 看 `data/radar.log`；
- 若 `source_health=down`，检查代理/节点。

### 个别币种详情打不开

- 先确认 `/api/health` 的 `missing_signals` 是否为 0；
- `max_pairs` 默认 1500，可覆盖 Gate 约 1080 个标的；不要降到 1000 以下；
- `/api/coin` 在 K 线失败时会返回 `quote` 和 `message`，前端会用状态缓存兜底；
- 仍失败时看 `data/radar.log` 的 `detail candles ... unavailable`；
- 新上市/已下架标的可能暂时没有 5m K 线，等下一轮 ticker 或切换数据源后重试。

### 桌面快捷方式失效

项目移动后运行：

```bat
powershell -ExecutionPolicy Bypass -File create_shortcut.ps1
```

### watchdog 不断重启

- 看 `data/desktop.log` / `data/radar.log`；
- 确认 8770 端口没有被别的程序占用；
- 双击“停止链币雷达”会写 `stopped.flag`，阻止重启。

### API Key 相关

公开行情不需要 API Key。项目不保存 Key/Secret；不要把自己的密钥提交到仓库。

## 12. 代码风格

- Python 3.9+ 类型标注，标准库优先；
- 不要把大块计算放进 `with self.lock`；
- 网络请求必须可失败、可重试、可降级；
- 新功能至少补一个 `curl` 冒烟路径；
- 前端不要引入 CDN/构建工具。

## 13. 发布

当前发布方式：

```bat
python run.py
```

桌面版依赖本机 Python。若要做单文件 exe，可用 PyInstaller：

```bat
pip install pyinstaller
pyinstaller --noconsole --onefile --add-data "static;static" --add-data "assets;assets" run.py
```

注意：PyInstaller 不是项目依赖，打包后需要验证 `static/`、`data/` 路径和 VBS 启动逻辑。
