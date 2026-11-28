"""Best-effort public market/news adapters.

These adapters use public endpoints that do not require an API key. They are
not exchange-authorized feeds: Tencent QT is treated as real-time for the
supported mainland/HK/US symbols, while Yahoo Finance is marked delayed. The
application must keep those labels visible to users and must never present
demo fixtures as live prices.
"""
import json
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

UA = "GlobalStockSimulator/1.0 (+https://github.com/bingjx2013-lang/GlobalStockSimulator)"
_QUOTE_TTL_SECONDS = 60
_NEWS_TTL_SECONDS = 300
_LOCK = threading.Lock()
_LAST_QUOTES_REFRESH = 0.0
_LAST_REFRESH_STATE = {"status": "not_started", "updated": [], "errors": [], "refreshed_at": None}
_NEWS_CACHE = {"at": 0.0, "items": []}


def _get(url, timeout=10):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read()


def _yahoo_symbol(row):
    symbol = row["symbol"]
    exchange = row["exchange_code"]
    suffix = {
        "XSHG": ".SS", "XSHE": ".SZ", "XHKG": ".HK", "XJPX": ".T",
        "XLON": ".L", "XETR": ".DE", "XASX": ".AX", "XNSE": ".NS",
    }.get(exchange, "")
    return symbol + suffix


def _tencent_code(row):
    prefix = {
        "XSHG": "sh", "XSHE": "sz", "XHKG": "hk", "XNAS": "us", "XNYS": "us",
    }.get(row["exchange_code"])
    return (prefix + row["symbol"]) if prefix else None


def _quote_tencent(row):
    code = _tencent_code(row)
    if not code:
        return None
    raw = _get("https://qt.gtimg.cn/q=" + urllib.parse.quote(code, safe=""))
    text = raw.decode("gb18030", "replace")
    if '="' not in text:
        return None
    payload = text.split('="', 1)[-1].split('";', 1)[0]
    fields = payload.split("~")
    if len(fields) < 5:
        return None
    price = float(fields[3])
    previous = float(fields[4])
    volume = float(fields[6] or 0)
    if price <= 0:
        return None
    return {
        "price": price,
        "bid": (fields[9] or None) if len(fields) > 9 else None,
        "ask": (fields[19] or None) if len(fields) > 19 else None,
        "volume": volume,
        "change_pct": ((price - previous) / previous * 100) if previous else None,
        "currency": row["currency"],
        "data_status": "real_time",
        "source": "tencent-qt",
        "observed_at": datetime.now(timezone.utc).isoformat(),
    }


def _quote_yahoo(row):
    symbol = _yahoo_symbol(row)
    data = json.loads(_get(
        "https://query1.finance.yahoo.com/v8/finance/chart/"
        + urllib.parse.quote(symbol, safe="") + "?range=1d&interval=1m"
    ))
    result = data["chart"]["result"][0]
    meta = result["meta"]
    price = meta.get("regularMarketPrice")
    if price is None:
        raise ValueError("Yahoo chart has no regular market price")
    previous = meta.get("chartPreviousClose") or meta.get("previousClose")
    return {
        "price": float(price),
        "volume": float(meta.get("regularMarketVolume") or 0),
        "change_pct": ((float(price) - float(previous)) / float(previous) * 100) if previous else None,
        "currency": meta.get("currency") or row["currency"],
        "data_status": "delayed",
        "source": "yahoo-finance-chart",
        "observed_at": datetime.fromtimestamp(
            int(meta.get("regularMarketTime") or time.time()), timezone.utc
        ).isoformat(),
    }


def _fetch_one(row):
    try:
        item = _quote_tencent(row) if row["exchange_code"] in ("XSHG", "XSHE", "XHKG", "XNAS", "XNYS") else None
        if item is None:
            item = _quote_yahoo(row)
        return row, item, None
    except Exception as exc:  # network/parse failure is reported per symbol
        return row, None, str(exc)[:180]


def refresh_quotes(db, force=False):
    global _LAST_QUOTES_REFRESH, _LAST_REFRESH_STATE
    now = time.time()
    with _LOCK:
        if not force and now - _LAST_QUOTES_REFRESH < _QUOTE_TTL_SECONDS:
            return _LAST_REFRESH_STATE
        _LAST_QUOTES_REFRESH = now
    with db.connect() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM instruments WHERE is_active=1 ORDER BY id")]

    updated, errors = [], []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for row, item, error in pool.map(_fetch_one, rows):
            if item is None:
                errors.append({"symbol": row["symbol"], "error": error or "unavailable"})
                continue
            with db.connect() as c:
                c.execute(
                    "INSERT INTO market_quotes(instrument_id,price,bid,ask,volume,change_pct,currency,data_status,source,observed_at) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (row["id"], item["price"], item.get("bid"), item.get("ask"), item["volume"],
                     item["change_pct"], item["currency"], item["data_status"], item["source"],
                     item["observed_at"]),
                )
            updated.append(row["symbol"])

    _LAST_REFRESH_STATE = {
        "updated": updated,
        "errors": errors,
        "refreshed_at": datetime.now(timezone.utc).isoformat(),
        "status": "ok" if updated else "unavailable",
    }
    return _LAST_REFRESH_STATE


def yahoo_candles(symbol, exchange, interval="1d"):
    row = {"symbol": symbol, "exchange_code": exchange}
    ticker = _yahoo_symbol(row)
    range_value = "1mo" if interval == "1d" else "1d"
    yahoo_interval = "1d" if interval == "1d" else ("5m" if interval in ("5m", "1m") else "15m")
    data = json.loads(_get(
        "https://query1.finance.yahoo.com/v8/finance/chart/"
        + urllib.parse.quote(ticker, safe="")
        + "?range=" + range_value + "&interval=" + yahoo_interval
    ))
    result = data["chart"]["result"][0]
    quote = result["indicators"]["quote"][0]
    stamps = result.get("timestamp") or []
    out = []
    for index, stamp in enumerate(stamps):
        if quote["close"][index] is None:
            continue
        out.append({
            "time": datetime.fromtimestamp(stamp, timezone.utc).isoformat(),
            "open": quote["open"][index],
            "high": quote["high"][index],
            "low": quote["low"][index],
            "close": quote["close"][index],
            "volume": quote["volume"][index],
            "source": "yahoo-finance-chart",
            "data_status": "delayed",
        })
    return out


def _parse_rss(source_name, url):
    root = ET.fromstring(_get(url))
    items = []
    for node in root.findall(".//item")[:40]:
        title = (node.findtext("title") or "").strip()
        link = (node.findtext("link") or "").strip()
        published = (node.findtext("pubDate") or "").strip()
        if title and link:
            items.append({
                "title": title,
                "canonical_url": link,
                "source": source_name,
                "published_at": published,
                "data_status": "delayed",
                "observed_at": datetime.now(timezone.utc).isoformat(),
            })
    return items


def rss_news():
    global _NEWS_CACHE
    now = time.time()
    if now - _NEWS_CACHE["at"] < _NEWS_TTL_SECONDS and _NEWS_CACHE["items"]:
        return _NEWS_CACHE["items"]

    feeds = [
        ("Yahoo Finance RSS", "https://finance.yahoo.com/news/rssindex"),
        ("Google News RSS", "https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en"),
    ]
    items = []
    for source, url in feeds:
        try:
            items.extend(_parse_rss(source, url))
        except Exception:
            continue

    seen = set()
    unique = []
    for item in items:
        if item["canonical_url"] not in seen:
            seen.add(item["canonical_url"])
            unique.append(item)
    _NEWS_CACHE = {"at": now, "items": unique}
    return unique
