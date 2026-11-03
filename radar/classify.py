"""Coin taxonomy: sector / narrative, market-cap tier and risk tags.

The sector map is curated for the symbols most often traded on OKX / Gate.
Unknown symbols fall back to "山寨/其他" and are still classified by
liquidity, age and volatility, so every coin gets a useful type label.
"""
from __future__ import annotations

import time
from typing import Optional

from .stocks import COUNTRY_LABELS, STOCK_SECTOR_LABELS, stock_meta
from .stocks import COMMODITIES, company_meta

SECTOR_LABELS: dict[str, str] = {
    "major": "主流币",
    "l1": "公链 L1",
    "l2": "Layer2",
    "defi": "DeFi",
    "meme": "Meme",
    "ai": "AI",
    "gamefi": "GameFi",
    "depin": "DePIN",
    "rwa": "RWA",
    "nft": "NFT",
    "exchange": "平台币",
    "payment": "支付/隐私",
    "oracle": "预言机/跨链",
    "modular": "模块化",
    "stocks": "代币化股票",
    "commodity": "商品",
    "cn_company": "中国公司币",
    "alt": "山寨/其他",
}

SECTOR_ORDER = list(SECTOR_LABELS.keys())

_GROUPS: dict[str, list[str]] = {
    "major": ["BTC", "ETH"],
    "l1": [
        "SOL", "ADA", "AVAX", "DOT", "TRX", "TON", "NEAR", "APT", "SUI", "SEI",
        "ICP", "ALGO", "EOS", "ATOM", "INJ", "KAS", "KSM", "FTM", "S", "RON",
        "VET", "HBAR", "EGLD", "FLOW", "XTZ", "ZIL", "ONE", "CELO", "KAVA",
        "OSMO", "CFX", "ASTR", "GLMR", "MOVR", "WAVES", "NEO", "QTUM", "IOTA",
        "XEC", "ETC", "LUNC", "LUNA", "USTC", "KLAY", "KAIA", "XDC", "XPR",
        "ROSE", "QNT", "ZETA", "CORE", "BERA", "SOPH", "IP", "NEWT",
        "HYPE", "PLASMA", "MON", "XPL", "MEGA",
    ],
    "l2": [
        "ARB", "OP", "POL", "MATIC", "STRK", "ZK", "MANTA", "BLAST", "LINEA",
        "SCROLL", "TAIKO", "METIS", "BOBA", "LRC", "STX", "IMX", "MNT", "BASE",
        "ZORA", "MODE", "KROMA", "BOB", "CAMP", "HEMI", "UNICHAIN", "LSK", "SOON",
    ],
    "defi": [
        "UNI", "AAVE", "CRV", "MKR", "LDO", "PENDLE", "SUSHI", "COMP", "SNX",
        "GMX", "DYDX", "JUP", "RAY", "ORCA", "CAKE", "BAL", "1INCH", "ETHFI",
        "ENA", "EIGEN", "AERO", "VELO", "DRIFT", "JTO", "KMNO", "RPL", "SSV",
        "FXS", "FRAX", "CVX", "YFI", "SUSDS", "USUAL", "MORPHO", "FLUID",
        "LISTA", "THE", "ALPACA", "DOLO", "RESOLV", "STURDY", "SPARK", "MAPO",
        "KAVA", "ANC", "MIR", "BOND", "DODO", "PERP", "GNS", "CAP", "WILD",
        "HFT", "POLY", "SWELL", "PUMP", "LAUNCHCOIN", "BELIEVE", "BANK",
        "HUMA", "OGN", "SKY", "IPOR", "GEAR", "RBN", "ARCX", "ALCX", "BADGER",
        "RUNE", "COW", "ASTER", "HAEDAL", "EVAA", "FLUID", "MORPHO",
    ],
    "meme": [
        "DOGE", "SHIB", "PEPE", "WIF", "BONK", "FLOKI", "BOME", "MEW", "POPCAT",
        "FARTCOIN", "TRUMP", "MELANIA", "PNUT", "GOAT", "MOODENG", "CHILLGUY",
        "DOGS", "NOT", "TURBO", "LADYS", "BRETT", "MOG", "COQ", "WOJAK",
        "BABYDOGE", "AKITA", "KISHU", "SAITAMA", "ELON", "MAGA", "TREMP",
        "BODEN", "DADDY", "RETARDIO", "GIGA", "MICHI", "FWOG", "PONKE",
        "BAN", "ACT", "LUCE", "NEIRO", "HIPPO", "SUNDOG", "BUBBLE", "ANDY",
        "NPC", "MEMEFI", "MEME", "CAT", "TOSHI", "MASK", "DOG", "RATS",
        "SATS", "ORDI", "PIZZA", "BEEG", "MUBARAK", "TST", "BROCCOLI",
        "LIBRA", "VINE", "AIDOGE", "PEPECOIN", "SPX", "APU", "MOG", "BOBO",
        "HOPPY", "DEGEN", "HIGHER", "MFER", "NORMIE", "KEYCAT", "TOSHI",
        "HOGE", "SAMO", "SLERF", "WEN", "MYRO", "SILLY", "BONK",
        "USELESS", "KOMA", "STONK", "PYBOBO", "CASHCAT",
    ],
    "ai": [
        "FET", "AGIX", "OCEAN", "RENDER", "RNDR", "TAO", "WLD", "ARKM",
        "AI16Z", "VIRTUAL", "GRT", "GLM", "PHB", "NMT", "CGPT", "AI", "AIOZ",
        "NMR", "ALI", "ORAI", "AGENT", "AIXBT", "GRIFFAIN", "ZEREBRO",
        "BULLY", "SWARMS", "ARC", "ELIZA", "AVA", "COOKIE", "BUZZ", "TRISIG",
        "DEGENAI", "OLAS", "VADER", "FET", "SERV", "PAAL", "KOII", "NODL",
        "TAO", "AIT", "AIM", "AIC", "AGI", "XAI", "SORA", "QAI", "DMAIL",
        "FLOCK", "UAI", "AIXBT", "GRIFFAIN", "ZEREBRO", "SWARMS", "ARC",
        "VVV", "ELIZAOS", "ARIA", "DGAI", "BIO", "AIN",
    ],
    "gamefi": [
        "AXS", "SAND", "MANA", "GALA", "APE", "ILV", "PRIME", "GODS", "YGG",
        "MC", "PIXEL", "PORTAL", "XAI", "BIGTIME", "MAGIC", "HIGH", "ALICE",
        "TLM", "AKE", "GMT", "GMT", "STEPN", "VOXEL", "HERO", "PYR", "ATLAS",
        "POLIS", "STARL", "GHST", "ULTI", "WEMIX", "PLA", "NAKA", "RAIDER",
        "MBOX", "CGG", "TLOS", "GAME", "BEAM", "ANIME", "SERAPH", "PROMPT",
        "NYAN", "TREASURE", "MUD", "CROWN", "GUILD", "NFT", "EMBERS", "BEAMX",
        "IDOL", "ESPORTS", "HOOK",
    ],
    "depin": [
        "HNT", "IOTX", "AR", "FIL", "STORJ", "AKT", "LPT", "GRASS", "IO",
        "ATH", "THETA", "TFUEL", "NOS", "PEAQ", "IRYS", "SC", "BLZ", "DENT",
        "HOT", "ANKR", "CQT", "POKT", "RENDER", "HONEY", "GEOD", "WIFI",
        "DIMO", "NATIX", "SLC", "HNT", "MOBILE", "IOT", "LORA", "AIOZ",
        "BLESS", "XPIN",
    ],
    "rwa": [
        "ONDO", "POLYX", "CFG", "OM", "MPL", "TRU", "RSR", "GFI", "RIO",
        "LAND", "RWA", "PROPC", "TREX", "USDR", "STBU", "DLY", "CREDI",
        "IXS", "PST", "BACON", "ALBT", "DAG", "ELAND",
    ],
    "nft": ["BLUR", "LOOKS", "X2Y2", "NFTX", "RARI", "SUDO", "TNSR", "MOCA", "MPLX"],
    "exchange": [
        "BNB", "OKB", "GT", "KCS", "HT", "CRO", "LEO", "MX", "WBT", "BGB",
        "BKEX", "ZB", "LBK", "BIT", "GT", "OKT", "FTT", "WOO", "DEXE", "BTR",
    ],
    "payment": [
        "XRP", "XLM", "LTC", "BCH", "DASH", "XMR", "ZEC", "DCR", "ZEN",
        "DGB", "XVG", "NANO", "BTG", "RVN", "FIRO", "PIVX", "PART", "GRS",
        "XRD", "XNO", "BCHA", "BSV", "BCD", "MONA", "SYS", "VTC", "NAV",
        "STRAT", "GAME", "PINK", "CKB", "PHB", "WPAY", "ALEO",
    ],
    "oracle": [
        "LINK", "PYTH", "API3", "BAND", "WORM", "AXL", "ZETA", "DIA",
        "TRB", "UMA", "FLUX", "ORCL", "SUPRA", "REDSTONE", "CHR", "CELR",
        "XCAD", "POLY", "SYN", "ROUTER", "WAN", "BTCB", "renBTC", "ZRO", "ZEUS",
    ],
    "modular": ["TIA", "DYM", "ALT", "SAGA", "EIGEN", "AVAIL", "SYRUP", "OMNI", "REZ", "ZRC", "LA", "MOVEMENT", "MOVE", "INIT"],
}

_SECTOR_BY_SYMBOL: dict[str, str] = {}
for _sector, _symbols in _GROUPS.items():
    for _sym in _symbols:
        _SECTOR_BY_SYMBOL.setdefault(_sym.upper(), _sector)

# Gate lists tokenized equities with a trailing G (GOOGLG, NVDA G, ...).
# Recognising them keeps "代币化股票" out of the crypto-narrative buckets.
_STOCK_TICKERS = {
    "GOOGL", "AMZN", "AAPL", "MSFT", "NVDA", "TSLA", "MRVL", "AMAT", "ARM",
    "SKHY", "IVV", "LLY", "AVGO", "CBRS", "GLW", "SPCX", "ORCL", "KORU",
    "META", "NFLX", "AMD", "INTC", "PLTR", "COIN", "MSTR", "HOOD", "BABA",
    "JPM", "V", "MA", "DIS", "BA", "KO", "PEP", "WMT", "XOM", "CVX", "TSM",
    "QCOM", "MU", "SMCI", "DELL", "IBM", "CSCO", "ADBE", "CRM", "UBER",
    "LYFT", "PYPL", "SHOP", "SNAP", "RBLX", "SPOT", "ZM", "DOCU", "CRWD",
    "PANW", "SNOW", "DDOG", "NET", "MDB", "OKTA", "TWLO", "EA", "TTWO",
    "NKE", "SBUX", "MCD", "JNJ", "PFE", "MRK", "ABBV", "UNH", "LITE", "GE",
    "SPY", "QQQ", "IWM", "TLT", "GLD", "SLV", "USO", "VIX",
}

STABLES = {
    "USDT", "USDC", "DAI", "TUSD", "FDUSD", "USDD", "PYUSD", "USDE", "USDS",
    "RLUSD", "GUSD", "EURC", "EURT", "USTC", "FRAX", "LUSD", "BUSD", "USDP",
    "USDB", "CRVUSD", "GHO", "USD1", "USDX", "USDJ", "SUSD", "ALUSD", "MIM",
    "DOLA", "USDD", "XAUT", "PAXG", "UST", "USDN", "VAI", "USDF", "CUSD",
    "USDY", "USDL", "USDR", "EURCV", "AUSD", "USDG",
}

LEVERAGED_SUFFIXES = ("3L", "3S", "5L", "5S", "2L", "2S", "4L", "4S")

_TIER_LABELS = {"large": "大盘", "mid": "中盘", "small": "小盘", "micro": "微盘"}


def is_stable(base: str) -> bool:
    return base.upper() in STABLES


def is_leveraged(base: str) -> bool:
    b = base.upper()
    return b.endswith(LEVERAGED_SUFFIXES) or b.endswith("BULL") or b.endswith("BEAR")


def sector_of(base: str) -> str:
    b = base.upper()
    if stock_meta(b):
        return "stocks"
    if b.endswith("G") and len(b) >= 3 and b[:-1] in _STOCK_TICKERS:
        return "stocks"
    if b in _SECTOR_BY_SYMBOL:
        return _SECTOR_BY_SYMBOL[b]
    # light-weight name heuristics for unlisted meme coins
    if any(h in b for h in ("DOGE", "SHIB", "PEPE", "INU", "BONK", "FLOKI", "WIF", "MEME")):
        return "meme"
    return "alt"


_NAME_HINTS: list[tuple[str, tuple[str, ...]]] = [
    ("meme", ("doge", "shiba", "pepe", "meme", "inu", "frog", "ponke", "wojak", "mog")),
    ("ai", ("artificial intelligence", "ai agent", "ai16z", " ai ", "gpt", "neural")),
    ("gamefi", ("gaming", "game", "metaverse", "play-to-earn", "arena", "quest")),
    ("defi", ("finance", "swap", "lend", "yield", "vault", "staking", "liquidity", "dex", "dao")),
    ("depin", ("storage", "cloud", "depin", "wireless", "node network")),
    ("rwa", ("real world", "real-world", "treasury", "rwa", "tokenized")),
    ("nft", ("nft", "collectible")),
    ("oracle", ("oracle", "price feed")),
    ("l2", ("layer 2", "layer-2", "rollup", "zk-rollup")),
    ("l1", ("layer 1", "layer-1", "blockchain", "smart contract platform")),
]


def sector_from_name(name: str) -> str:
    n = " " + (name or "").lower() + " "
    for sector, keys in _NAME_HINTS:
        if any(k in n for k in keys):
            return sector
    return "alt"


def tier_of(rank: Optional[int], vol24: float, chg24: float) -> str:
    if rank:
        if rank <= 30:
            return "large"
        if rank <= 120:
            return "mid"
        if rank <= 400:
            return "small"
        return "micro"
    if vol24 >= 150_000_000:
        return "large"
    if vol24 >= 15_000_000:
        return "mid"
    if vol24 >= 1_500_000:
        return "small"
    return "micro"


def classify(
    base: str,
    ticker: dict,
    meta: Optional[dict] = None,
    atr_pct: float = 0.0,
) -> dict:
    meta = meta or {}
    base = base.upper()
    stock = stock_meta(base)
    company = company_meta(base) if not stock else None
    is_commodity = base in COMMODITIES
    asset_class = "stock" if stock else ("commodity" if is_commodity else "crypto")
    sector = "stocks" if stock else ("commodity" if is_commodity else sector_of(base))
    if sector == "alt" and meta.get("name"):
        sector = sector_from_name(str(meta.get("name")))
    if company and not stock:
        if sector == "alt":
            sector = company.get("sector") or "cn_company"
    if sector == "alt" and company:
        sector = "cn_company"
    rank = meta.get("rank")
    mcap = meta.get("mcap")
    vol24 = float(ticker.get("vol24") or 0)
    chg24 = float(ticker.get("chg24") or 0)
    tier = tier_of(rank, vol24, chg24)

    list_time = meta.get("list_time")
    age_days: Optional[float] = None
    if list_time:
        ts = float(list_time)
        if ts > 1e12:
            ts /= 1000.0
        if ts > 1_000_000_000:
            age_days = max(0.0, (time.time() - ts) / 86400.0)

    tags: list[str] = []
    if stock:
        tags.append(stock["region_label"])
        tags.append(stock["country_label"])
        tags.append(stock["sector_label"])
    if company:
        tags.append("中国公司")
    if is_commodity:
        tags.append("商品")
    if age_days is not None:
        if age_days <= 30:
            tags.append("新币")
        elif age_days <= 90:
            tags.append("次新")
    if vol24 and vol24 < 300_000:
        tags.append("低流动性")
    if atr_pct >= 3.0 or abs(chg24) >= 12:
        tags.append("高波动")
    if chg24 >= 12:
        tags.append("今日强势")
    if chg24 <= -12:
        tags.append("今日弱势")
    if chg24 <= -25:
        tags.append("超跌")
    if mcap and mcap < 20_000_000:
        tags.append("微市值")

    return {
        "sector": sector,
        "sector_label": SECTOR_LABELS.get(sector, "山寨/其他"),
        "tier": tier,
        "tier_label": _TIER_LABELS.get(tier, "微盘"),
        "tags": tags,
        "age_days": round(age_days, 1) if age_days is not None else None,
        "rank": rank,
        "mcap": mcap,
        "asset_class": asset_class,
        "stock_name": stock["name"] if stock else None,
        "country": (stock or company or {}).get("country"),
        "country_label": (stock or company or {}).get("country_label"),
        "region": (stock or company or {}).get("region"),
        "region_label": (stock or company or {}).get("region_label"),
        "company": company.get("company") if company else None,
        "company_region": company.get("company_region") if company else None,
        "company_label": company.get("company_label") if company else None,
        "stock_sector": stock["sector"] if stock else None,
        "stock_sector_label": stock["sector_label"] if stock else None,
    }
