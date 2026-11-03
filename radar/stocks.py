"""Stock / equity-perp metadata for the stock board.

OKX and Gate list tokenized equities and equity perpetuals under a mix of
plain tickers, trailing-G tickers and a few venue-specific aliases.  This
registry gives every known stock a name, a country bucket and a sub-sector.
Unknown tickers are never guessed as stocks.
"""
from __future__ import annotations

from typing import Optional

COUNTRY_LABELS = {
    "CN": "中国",
    "HK": "中国香港",
    "TW": "中国台湾",
    "US": "美国",
    "JP": "日本",
    "KR": "韩国",
    "NL": "荷兰",
    "DE": "德国",
    "GB": "英国",
    "CH": "瑞士",
    "CA": "加拿大",
    "FI": "芬兰",
    "SG": "新加坡",
    "AU": "澳大利亚",
    "OTHER": "其他海外",
}
REGION_LABELS = {"CN": "国内", "FOREIGN": "海外"}
DOMESTIC_COUNTRIES = {"CN", "HK", "TW"}


def region_of(country: str) -> str:
    return "CN" if country in DOMESTIC_COUNTRIES else "FOREIGN"

STOCK_SECTOR_LABELS = {
    "semiconductor": "半导体",
    "tech": "科技/软件",
    "internet": "互联网",
    "ai": "AI",
    "ev": "新能源车",
    "finance": "金融",
    "healthcare": "医疗",
    "consumer": "消费",
    "etf": "ETF/指数",
    "energy": "能源",
    "media": "传媒",
    "space": "航天/卫星",
    "logistics": "物流",
    "realestate": "房产服务",
    "robotics": "机器人",
    "materials": "材料/稀土",
    "other": "其他",
}

STOCKS: dict[str, dict] = {}


def _register(codes: list[str], name: str, country: str, sector: str) -> None:
    for code in codes:
        STOCKS[code.upper()] = {
            "name": name,
            "country": country,
            "country_label": COUNTRY_LABELS.get(country, country),
            "region": region_of(country),
            "region_label": REGION_LABELS[region_of(country)],
            "sector": sector,
            "sector_label": STOCK_SECTOR_LABELS.get(sector, sector),
        }


# ---------------- United States: semiconductors ----------------
_register(["NVDA"], "英伟达", "US", "semiconductor")
_register(["AMD"], "超威半导体", "US", "semiconductor")
_register(["INTC"], "英特尔", "US", "semiconductor")
_register(["MU", "MUU"], "美光科技", "US", "semiconductor")
_register(["MRVL", "MVLL", "XMRVL"], "迈威尔科技", "US", "semiconductor")
_register(["AVGO"], "博通", "US", "semiconductor")
_register(["QCOM"], "高通", "US", "semiconductor")
_register(["ARM"], "Arm", "US", "semiconductor")
_register(["AMAT"], "应用材料", "US", "semiconductor")
_register(["LRCX"], "泛林集团", "US", "semiconductor")
_register(["KLAC"], "科磊", "US", "semiconductor")
_register(["ADI"], "亚德诺", "US", "semiconductor")
_register(["TXN"], "德州仪器", "US", "semiconductor")
_register(["ON"], "安森美", "US", "semiconductor")
_register(["MCHP"], "微芯科技", "US", "semiconductor")
_register(["SOXL"], "半导体 3× 做多 ETF", "US", "etf")
_register(["SOXS"], "半导体 3× 做空 ETF", "US", "etf")
_register(["DRAM"], "存储芯片 ETF", "US", "etf")
_register(["SNDK"], "SanDisk", "US", "semiconductor")

# Commodity proxies are neither stocks nor crypto; label them separately.
COMMODITIES = {"XAU", "XAG", "XPT", "XPD", "CL", "WTI", "BRENT", "NG", "PAXG", "XAUT"}

# ---------------- United States: tech / internet / AI ----------------
_register(["AAPL"], "苹果", "US", "tech")
_register(["MSFT"], "微软", "US", "tech")
_register(["GOOGL", "GOOG"], "谷歌", "US", "internet")
_register(["AMZN"], "亚马逊", "US", "internet")
_register(["META"], "Meta", "US", "internet")
_register(["ORCL"], "甲骨文", "US", "tech")
_register(["ADBE"], "Adobe", "US", "tech")
_register(["CRM"], "Salesforce", "US", "tech")
_register(["NOW"], "ServiceNow", "US", "tech")
_register(["SNOW"], "Snowflake", "US", "tech")
_register(["DDOG", "XDDOG"], "Datadog", "US", "tech")
_register(["CRWD"], "CrowdStrike", "US", "tech")
_register(["PLTR"], "Palantir", "US", "ai")
_register(["ANTHROPIC"], "Anthropic", "US", "ai")
_register(["OPENAI"], "OpenAI", "US", "ai")
_register(["SPCX", "SPACEX"], "SpaceX", "US", "space")
_register(["NET"], "Cloudflare", "US", "tech")
_register(["SHOP"], "Shopify", "US", "tech")
_register(["UBER"], "优步", "US", "tech")
_register(["NFLX"], "奈飞", "US", "media")
_register(["SPOT"], "Spotify", "US", "media")
_register(["RBLX"], "Roblox", "US", "media")
_register(["DIS"], "迪士尼", "US", "media")

# ---------------- United States: EV / finance / healthcare / consumer / energy
_register(["TSLA"], "特斯拉", "US", "ev")
_register(["RIVN"], "Rivian", "US", "ev")
_register(["LCID"], "Lucid", "US", "ev")
_register(["COIN"], "Coinbase", "US", "finance")
_register(["MSTR"], "Strategy（MicroStrategy）", "US", "finance")
_register(["HOOD"], "Robinhood", "US", "finance")
_register(["JPM"], "摩根大通", "US", "finance")
_register(["GS"], "高盛", "US", "finance")
_register(["MS"], "摩根士丹利", "US", "finance")
_register(["V"], "Visa", "US", "finance")
_register(["MA"], "万事达", "US", "finance")
_register(["BAC"], "美国银行", "US", "finance")
_register(["LLY"], "礼来", "US", "healthcare")
_register(["UNH"], "联合健康", "US", "healthcare")
_register(["JNJ"], "强生", "US", "healthcare")
_register(["PFE"], "辉瑞", "US", "healthcare")
_register(["MRK"], "默沙东", "US", "healthcare")
_register(["ABBV"], "艾伯维", "US", "healthcare")
_register(["ISRG", "XISRG"], "直觉外科", "US", "healthcare")
_register(["WMT"], "沃尔玛", "US", "consumer")
_register(["COST"], "好市多", "US", "consumer")
_register(["KO"], "可口可乐", "US", "consumer")
_register(["PEP"], "百事", "US", "consumer")
_register(["MCD"], "麦当劳", "US", "consumer")
_register(["SBUX"], "星巴克", "US", "consumer")
_register(["NKE"], "耐克", "US", "consumer")
_register(["XOM"], "埃克森美孚", "US", "energy")
_register(["CEG"], "Constellation Energy", "US", "energy")
_register(["DKNG", "XDKNG"], "DraftKings", "US", "consumer")

# ---------------- Additional tokenized equities / pre-IPO ----------------
_register(["LITE", "XLITE"], "Lumentum", "US", "semiconductor")
_register(["AAOI"], "Applied Optoelectronics", "US", "semiconductor")
_register(["AXTI"], "AXT", "US", "semiconductor")
_register(["COHR"], "Coherent", "US", "semiconductor")
_register(["CRDO"], "Credo", "US", "semiconductor")
_register(["AEHR"], "Aehr Test Systems", "US", "semiconductor")
_register(["SMCI"], "Super Micro", "US", "tech")
_register(["WDC"], "西部数据", "US", "tech")
_register(["DELL"], "戴尔", "US", "tech")
_register(["GLW"], "康宁", "US", "tech")
_register(["FLEX"], "Flex", "SG", "tech")
_register(["NOK"], "诺基亚", "FI", "tech")
_register(["BB"], "BlackBerry", "CA", "tech")
_register(["GPRO"], "GoPro", "US", "consumer")
_register(["CRCL", "XCRCL"], "Circle", "US", "finance")
_register(["CRWV"], "CoreWeave", "US", "ai")
_register(["NBIS", "XNBIS"], "Nebius", "NL", "ai")
_register(["CBRS", "XCBRS"], "Cerebras", "US", "semiconductor")
_register(["DNA"], "Ginkgo Bioworks", "US", "healthcare")
_register(["MRNA"], "Moderna", "US", "healthcare")
_register(["TEM"], "Tempus AI", "US", "ai")
_register(["BE"], "Bloom Energy", "US", "energy")
_register(["FLNC"], "Fluence", "US", "energy")
_register(["USAR"], "USA Rare Earth", "US", "materials")
_register(["RKLB"], "Rocket Lab", "US", "space")
_register(["ASTS"], "AST SpaceMobile", "US", "space")
_register(["IREN"], "IREN", "AU", "finance")
_register(["BMNR"], "BitMine", "US", "finance")
_register(["TQQQ"], "纳指 3× 做多 ETF", "US", "etf")
_register(["SQQQ"], "纳指 3× 做空 ETF", "US", "etf")
_register(["UVXY"], "VIX 1.5× 做多 ETF", "US", "etf")
_register(["MSTU"], "MSTR 2× 做多 ETF", "US", "etf")
_register(["TSLL"], "TSLA 2× 做多 ETF", "US", "etf")
_register(["US100"], "纳斯达克 100 指数", "US", "etf")
_register(["SNXX"], "SNDK 2× 做多 ETF", "US", "etf")
_register(["SKUU"], "SK 海力士 ETF", "KR", "etf")
_register(["KSTR"], "中国科创板 50 ETF", "CN", "etf")
_register(["STRC"], "Strategy 优先股", "US", "finance")

# ---------------- China: additional pre-IPO / A-share proxies ----------------
_register(["BZ"], "BOSS直聘", "CN", "internet")
_register(["UNITREE"], "宇树科技", "CN", "robotics")
_register(["ZHONGJI"], "中际旭创", "CN", "semiconductor")
_register(["ZHIPU"], "智谱 AI", "CN", "ai")
_register(["CXMT"], "长鑫存储", "CN", "semiconductor")
_register(["MINIMAX"], "MiniMax", "CN", "ai")
_register(["GIGADEV"], "兆易创新", "CN", "semiconductor")

# ---------------- Japan: additional ----------------
_register(["KIOXIA"], "铠侠", "JP", "semiconductor")

# ---------------- ETFs / indices ----------------
_register(["SPY"], "标普 500 ETF", "US", "etf")
_register(["QQQ"], "纳斯达克 100 ETF", "US", "etf")
_register(["IVV"], "标普 500 ETF（iShares）", "US", "etf")
_register(["IWM"], "罗素 2000 ETF", "US", "etf")
_register(["TLT"], "20 年美债 ETF", "US", "etf")
_register(["GLD"], "黄金 ETF", "US", "etf")
_register(["SLV"], "白银 ETF", "US", "etf")
_register(["USO"], "原油 ETF", "US", "etf")
_register(["KORU"], "韩国 3× 做多 ETF", "KR", "etf")
_register(["EWY"], "韩国 ETF", "KR", "etf")
_register(["EWJ"], "日本 ETF", "JP", "etf")
_register(["KWEB"], "中概互联网 ETF", "CN", "etf")
_register(["FXI"], "中国大盘 ETF", "CN", "etf")
_register(["MCHI"], "中国 ETF（MSCI）", "CN", "etf")
_register(["ARKK"], "ARK 创新 ETF", "US", "etf")

# ---------------- China / China ADRs ----------------
_register(["BABA", "BABAG"], "阿里巴巴", "CN", "internet")
_register(["JD", "JDG"], "京东", "CN", "internet")
_register(["PDD", "PDDG"], "拼多多", "CN", "internet")
_register(["BIDU", "BIDUG"], "百度", "CN", "ai")
_register(["TCOM", "TCOMG"], "携程", "CN", "internet")
_register(["FUTU", "FUTUG"], "富途", "CN", "finance")
_register(["TIGR", "TIGRG"], "老虎证券", "CN", "finance")
_register(["BILI", "BILIG"], "哔哩哔哩", "CN", "media")
_register(["IQ", "IQG"], "爱奇艺", "CN", "media")
_register(["NTES", "NTESG"], "网易", "CN", "internet")
_register(["TME", "TMEG"], "腾讯音乐", "CN", "media")
_register(["YUMC", "YUMCG"], "百胜中国", "CN", "consumer")
_register(["ZTO", "ZTOG"], "中通快递", "CN", "logistics")
_register(["BEKE", "BEKEG"], "贝壳", "CN", "realestate")
_register(["TENCENT", "TCEHY"], "腾讯", "CN", "internet")
_register(["MEITUAN"], "美团", "CN", "internet")
_register(["XIAOMI", "XXIAOMI", "XIAOMIG"], "小米", "CN", "tech")
_register(["BYD", "BYDDY", "BYDG"], "比亚迪", "CN", "ev")
_register(["NIO", "NIOG"], "蔚来", "CN", "ev")
_register(["XPEV", "XPEVG", "XPENG"], "小鹏汽车", "CN", "ev")
_register(["LI", "LIG"], "理想汽车", "CN", "ev")

# ---------------- Japan ----------------
_register(["SONY", "SONYG", "SONYUSD"], "索尼", "JP", "tech")
_register(["TOYOTA", "TOYOTAG", "TM"], "丰田汽车", "JP", "ev")
_register(["HONDA", "HONDAG", "HMC"], "本田汽车", "JP", "ev")
_register(["NINTENDO", "NINTENDOG", "NTDOY"], "任天堂", "JP", "media")
_register(["SOFTBANK", "SOFTBANKG", "SFTBY"], "软银", "JP", "tech")
_register(["TOKYOELECTRON", "TOKYOELECTRONG"], "东京电子", "JP", "semiconductor")
_register(["ADVANTEST", "ADVANTESTG"], "爱德万测试", "JP", "semiconductor")
_register(["RENESAS", "RENESASG"], "瑞萨电子", "JP", "semiconductor")
_register(["KEYENCE", "KEYENCEG"], "基恩士", "JP", "tech")
_register(["FAST RETAIL", "FASTRETAIL"], "迅销", "JP", "consumer")

# ---------------- Korea ----------------
_register(["SAMSUNG", "SAMSUNGG"], "三星电子", "KR", "semiconductor")
_register(["SKHYNIX", "SKHYNIXG", "SKHY", "SKHYG", "SKDD"], "SK 海力士", "KR", "semiconductor")
_register(["HYUNDAI", "HYUNDAIG"], "现代汽车", "KR", "ev")
_register(["NAVER", "NAVERG"], "Naver", "KR", "internet")
_register(["KAKAO", "KAKAOG"], "Kakao", "KR", "internet")
_register(["LG", "LGG"], "LG", "KR", "tech")

# ---------------- Other / Europe ----------------
_register(["ASML", "ASMLG"], "阿斯麦", "NL", "semiconductor")
_register(["TSM", "TSMG"], "台积电 ADR", "TW", "semiconductor")
_register(["NXPI", "NXPIG"], "恩智浦", "NL", "semiconductor")
_register(["SAP", "SAPG"], "SAP", "DE", "tech")
_register(["TM"], "丰田 ADR", "JP", "ev")

# Venue-specific products with the same company name but different contract
# sizes / leverage get explicit labels so the board doesn't look duplicated.
STOCKS["MVLL"] = {
    "name": "迈威尔（衍生）", "country": "US", "country_label": "美国",
    "region": "FOREIGN", "region_label": "海外",
    "sector": "semiconductor", "sector_label": "半导体",
}
STOCKS["MUU"] = {
    "name": "美光（衍生）", "country": "US", "country_label": "美国",
    "region": "FOREIGN", "region_label": "海外",
    "sector": "semiconductor", "sector_label": "半导体",
}
STOCKS["SKHY"] = {
    "name": "SK 海力士（USD）", "country": "KR", "country_label": "韩国",
    "region": "FOREIGN", "region_label": "海外",
    "sector": "semiconductor", "sector_label": "半导体",
}
STOCKS["SKDD"] = {
    "name": "SK 海力士（衍生）", "country": "KR", "country_label": "韩国",
    "region": "FOREIGN", "region_label": "海外",
    "sector": "semiconductor", "sector_label": "半导体",
}

# Tokens/projects with a clear Chinese company or founding-team link. This
# keeps them out of the generic "alt" bucket and gives the UI a domestic tag.
CN_COMPANY_COINS: dict[str, dict] = {
    "OKB": {"company": "OKX / OK 集团", "sector": "exchange"},
    "HT": {"company": "火币 / HTX", "sector": "exchange"},
    "GT": {"company": "Gate.io", "sector": "exchange"},
    "KCS": {"company": "KuCoin", "sector": "exchange"},
    "BGB": {"company": "Bitget", "sector": "exchange"},
    "MX": {"company": "MEXC", "sector": "exchange"},
    "NEO": {"company": "NEO / 中国社区", "sector": "l1"},
    "GAS": {"company": "NEO GAS", "sector": "l1"},
    "ONT": {"company": "本体 Ontology", "sector": "l1"},
    "ONG": {"company": "本体 Gas", "sector": "l1"},
    "QTUM": {"company": "量子链 Qtum", "sector": "l1"},
    "CFX": {"company": "Conflux 树图", "sector": "l1"},
    "TRX": {"company": "波场 TRON", "sector": "l1"},
    "BTT": {"company": "BitTorrent / TRON", "sector": "depin"},
    "JST": {"company": "JUST / TRON", "sector": "defi"},
    "SUN": {"company": "SunSwap / TRON", "sector": "defi"},
    "WIN": {"company": "WINkLink / TRON", "sector": "gamefi"},
    "IOST": {"company": "IOST", "sector": "l1"},
    "VET": {"company": "唯链 VeChain", "sector": "l1"},
    "VTHO": {"company": "VeThor", "sector": "l1"},
    "ELF": {"company": "aelf", "sector": "l1"},
    "CKB": {"company": "Nervos CKB", "sector": "l1"},
    "NKN": {"company": "NKN", "sector": "depin"},
    "NULS": {"company": "NULS", "sector": "l1"},
    "NAS": {"company": "星云链 Nebulas", "sector": "l1"},
    "NEW": {"company": "Newton", "sector": "l1"},
    "ABT": {"company": "ArcBlock", "sector": "l1"},
    "HPB": {"company": "HPB 芯链", "sector": "l1"},
    "GXC": {"company": "公信宝", "sector": "l1"},
    "IRIS": {"company": "IRISnet", "sector": "l1"},
    "IOTX": {"company": "IoTeX", "sector": "depin"},
}


def company_meta(base: str) -> Optional[dict]:
    item = CN_COMPANY_COINS.get((base or "").upper())
    if not item:
        return None
    return {
        **item,
        "country": "CN",
        "country_label": "中国",
        "region": "CN",
        "region_label": "国内",
        "company_region": "CN",
        "company_label": "中国公司",
    }


def stock_meta(base: str) -> Optional[dict]:
    """Return stock metadata for a base symbol, or None for crypto."""
    b = (base or "").upper()
    meta = STOCKS.get(b)
    if meta:
        return dict(meta)
    if b.endswith("G"):
        meta = STOCKS.get(b[:-1])
        if meta:
            return dict(meta)
    if b.startswith("X"):
        meta = STOCKS.get(b[1:])
        if meta:
            return dict(meta)
    return None


def is_stock(base: str) -> bool:
    return stock_meta(base) is not None


MAJOR_COINS = ["BTC", "ETH", "ZEC", "SOL", "XRP", "BNB", "DOGE", "ADA", "AVAX", "LINK"]

# Small user-requested names kept in the scan pool even when they fall outside
# the top-N crypto activity ranking.
WATCH_COINS = ["AKE", "IRYS"]

COIN_LABELS = {
    "BTC": "比特币",
    "ETH": "以太坊",
    "ZEC": "Zcash",
    "SOL": "Solana",
    "XRP": "XRP",
    "BNB": "BNB",
    "DOGE": "狗狗币",
    "ADA": "Cardano",
    "AVAX": "Avalanche",
    "LINK": "Chainlink",
}
