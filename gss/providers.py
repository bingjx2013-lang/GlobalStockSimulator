"""Best-effort public market/news adapters.

These adapters use public endpoints that do not require an API key. They are
not exchange-authorized feeds: Tencent QT is marked unverified because it is
an unofficial public endpoint without a verified exchange entitlement. Yahoo
Finance is marked delayed. Demo fixtures must never be presented as live prices.
"""
import json
import os
import threading
import time
from . import twelvedata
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
_TWELVE_DATA_CURSOR = 0
_NEWS_CACHE = {"at": 0.0, "items": []}
_CATALOG_CACHE = {}
_MARKET_STATE_CACHE = {}
_EXCHANGE_CATALOG_CACHE = {}
_CANDLE_CACHE = {}
_ONE_QUOTE_CACHE = {}
_USAGE_CACHE = {"at": 0.0, "value": None}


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
    fields = text.split('="', 1)[-1].split('";', 1)[0].split("~")
    if len(fields) < 5:
        return None
    price, previous = float(fields[3]), float(fields[4])
    if price <= 0:
        return None
    return {
        "price": price, "bid": fields[9] or None if len(fields) > 9 else None,
        "ask": fields[19] or None if len(fields) > 19 else None,
        "volume": float(fields[6] or 0), "change_pct": ((price - previous) / previous * 100) if previous else None,
        "currency": row["currency"], "data_status": "unverified", "source": "tencent-public-qt",
        "observed_at": datetime.now(timezone.utc).isoformat(),
    }


def _quote_yahoo(row):
    symbol = _yahoo_symbol(row)
    data = json.loads(_get("https://query1.finance.yahoo.com/v8/finance/chart/" +
        urllib.parse.quote(symbol, safe="") + "?range=1d&interval=1m"))
    result, = data["chart"]["result"]
    meta = result["meta"]
    price = meta.get("regularMarketPrice")
    if price is None:
        raise ValueError("Yahoo chart has no regular market price")
    previous = meta.get("chartPreviousClose") or meta.get("previousClose")
    return {
        "price": float(price), "volume": float(meta.get("regularMarketVolume") or 0),
        "change_pct": ((float(price) - float(previous)) / float(previous) * 100) if previous else None,
        "currency": meta.get("currency") or row["currency"], "data_status": "delayed",
        "source": "yahoo-finance-chart",
        "observed_at": datetime.fromtimestamp(int(meta.get("regularMarketTime") or time.time()), timezone.utc).isoformat(),
    }


def _fetch_one(row):
    provider_error = None
    if twelvedata.configured():
        try:
            item = twelvedata.quote(row)
            if item is not None:
                return row, item, None
        except Exception as exc:
            provider_error = "twelve-data: " + str(exc)[:100]
    try:
        item = _quote_tencent(row) if row["exchange_code"] in ("XSHG", "XSHE", "XHKG", "XNAS", "XNYS") else None
        if item is None:
            item = _quote_yahoo(row)
        return row, item, None
    except Exception as exc:
        detail = str(exc)[:100]
        if provider_error:
            detail = provider_error + "; fallback: " + detail
        return row, None, detail[:180]


def _quote_refresh_ttl():
    if twelvedata.configured():
        try:
            return max(300, int(os.getenv("GSS_TWELVE_DATA_POLL_SECONDS", "2400")))
        except ValueError:
            return 2400
    return _QUOTE_TTL_SECONDS


def _quote_batch_limit():
    if twelvedata.configured():
        try:
            return min(max(int(os.getenv("GSS_TWELVE_DATA_MAX_QUOTES_PER_REFRESH", "16")), 1), 500)
        except ValueError:
            return 16
    return 500


def refresh_quotes(db, force=False):
    global _LAST_QUOTES_REFRESH, _LAST_REFRESH_STATE, _TWELVE_DATA_CURSOR
    now = time.time()
    with _LOCK:
        if not force and now - _LAST_QUOTES_REFRESH < _quote_refresh_ttl():
            return _LAST_REFRESH_STATE
        _LAST_QUOTES_REFRESH = now
    with db.connect() as c:
        all_rows = [dict(r) for r in c.execute("SELECT * FROM instruments WHERE is_active=1 ORDER BY id")]
    rows = all_rows
    skipped = 0
    if twelvedata.configured() and len(all_rows) > _quote_batch_limit():
        limit = _quote_batch_limit()
        start = _TWELVE_DATA_CURSOR % len(all_rows)
        rotated = all_rows[start:] + all_rows[:start]
        rows = rotated[:limit]
        _TWELVE_DATA_CURSOR = (start + len(rows)) % len(all_rows)
        skipped = len(all_rows) - len(rows)
    updated, errors = [], []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for row, item, error in pool.map(_fetch_one, rows):
            if item is None:
                errors.append({"symbol": row["symbol"], "error": error or "unavailable"})
                continue
            with db.connect() as c:
                c.execute(
                    "INSERT INTO market_quotes(instrument_id,price,bid,ask,volume,change_pct,currency,data_status,source,observed_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (row["id"], item["price"], item.get("bid"), item.get("ask"), item["volume"],
                     item["change_pct"], item["currency"], item["data_status"], item["source"], item["observed_at"]),
                )
            updated.append(row["symbol"])
    _LAST_REFRESH_STATE = {
        "updated": updated, "errors": errors,
        "refreshed_at": datetime.now(timezone.utc).isoformat(),
        "status": "ok" if updated else "unavailable",
        "requested_instruments": len(rows),
        "total_active_instruments": len(all_rows),
        "skipped_this_cycle": skipped,
        "poll_interval_seconds": _quote_refresh_ttl(),
    }
    return _LAST_REFRESH_STATE


def yahoo_candles(symbol, exchange, interval="1d"):
    """Return cached preferred-provider candles; intervals are never silently substituted."""
    settings = {
        "1m": ("1d", "1m", 45),
        "5m": ("5d", "5m", 120),
        "1d": ("1mo", "1d", 900),
    }
    if interval not in settings:
        raise ValueError("Unsupported candle interval; use 1m, 5m or 1d")
    range_value, yahoo_interval, ttl = settings[interval]
    key = (str(symbol).upper(), str(exchange).upper(), interval)
    now = time.time()
    cached = _CANDLE_CACHE.get(key)
    if cached and now - cached["at"] < ttl:
        return cached["rows"]

    rows = []
    provider_error = None
    if twelvedata.configured():
        try:
            rows = twelvedata.candles(symbol, exchange, interval)
        except Exception as exc:
            provider_error = str(exc)[:120]

    if not rows:
        try:
            ticker = _yahoo_symbol({"symbol": symbol, "exchange_code": exchange})
            url = ("https://query1.finance.yahoo.com/v8/finance/chart/" +
                urllib.parse.quote(ticker, safe="") + "?range=" + range_value + "&interval=" + yahoo_interval)
            data = json.loads(_get(url))
            result, = data["chart"]["result"]
            quote_data = result["indicators"]["quote"][0]
            stamps = result.get("timestamp") or []
            rows = []
            for index, stamp in enumerate(stamps):
                close = quote_data.get("close", [])[index]
                if close is None:
                    continue
                rows.append({
                    "time": datetime.fromtimestamp(stamp, timezone.utc).isoformat(),
                    "open": quote_data.get("open", [])[index],
                    "high": quote_data.get("high", [])[index],
                    "low": quote_data.get("low", [])[index],
                    "close": close,
                    "volume": quote_data.get("volume", [])[index],
                    "source": "yahoo-finance-chart", "data_status": "delayed",
                })
        except Exception:
            if cached and cached.get("rows"):
                return cached["rows"]
            raise

    _CANDLE_CACHE[key] = {"at": now, "rows": rows}
    return rows


def _parse_rss(source_name, url):
    root = ET.fromstring(_get(url))
    items = []
    for node in root.findall(".//item")[:40]:
        title = (node.findtext("title") or "").strip()
        link = (node.findtext("link") or "").strip()
        published = (node.findtext("pubDate") or "").strip()
        if title and link:
            items.append({
                "title": title, "canonical_url": link, "source": source_name,
                "published_at": published, "data_status": "delayed",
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
    seen, unique = set(), []
    for item in items:
        if item["canonical_url"] not in seen:
            seen.add(item["canonical_url"])
            unique.append(item)
    _NEWS_CACHE = {"at": now, "items": unique}
    return unique


def provider_health():
    """Safe provider diagnostics; never returns credentials."""
    return {
        "twelve_data": {
            "configured": twelvedata.configured(),
            "entitlement": twelvedata.entitlement_status() if twelvedata.configured() else "not_configured",
            "transport": "rest_polling",
            "poll_interval_seconds": _quote_refresh_ttl(),
            "max_quotes_per_refresh": _quote_batch_limit(),
        },
        "public_fallbacks": [
            {"name": "tencent-public-qt", "data_status": "unverified", "coverage": "mapped A/HK/US starter symbols; display only"},
            {"name": "yahoo-finance-chart", "data_status": "delayed", "coverage": "mapped exchanges"},
        ],
        "symbol_search": "twelve-data" if twelvedata.configured() else "local-starter-catalogue-only",
        "market_state": "twelve-data" if twelvedata.configured() else "unavailable",
        "exchange_catalog": "twelve-data" if twelvedata.configured() else "local-starter-catalogue",
        "websocket_connected": False,
        "licensed_global_feed_connected": False,
    }


def search_catalog(query, outputsize=30):
    """Provider-backed global symbol search with a short query cache."""
    query = str(query or "").strip()
    if not query:
        return []
    key = (query.casefold(), min(max(int(outputsize), 1), 120))
    now = time.time()
    cached = _CATALOG_CACHE.get(key)
    if cached and now - cached["at"] < 21600:
        return cached["items"]
    items = twelvedata.symbol_search(query, key[1])
    _CATALOG_CACHE[key] = {"at": now, "items": items}
    return items


def exchange_market_state(exchange_code=None, country=None):
    """Provider market-state data; no synthetic open/closed guesses."""
    key = (str(exchange_code or "").upper(), str(country or "").strip())
    now = time.time()
    cached = _MARKET_STATE_CACHE.get(key)
    if cached and now - cached["at"] < 60:
        return cached["items"]
    items = twelvedata.market_state(exchange_code, country)
    _MARKET_STATE_CACHE[key] = {"at": now, "items": items}
    return items



def technical_indicator(symbol, exchange, interval="1d", indicator="sma", period=14):
    """Call the allow-listed vendor technical indicator adapter."""
    return twelvedata.technical_indicator(symbol, exchange, interval, indicator, period)


def fundamental_data(symbol, exchange, dataset, period="quarterly", outputsize=8):
    """Call a company fundamentals endpoint only when a user opens that tab."""
    return twelvedata.fundamental_data(symbol, exchange, dataset, period, outputsize)


def provider_usage():
    now = time.time()
    if _USAGE_CACHE["value"] is not None and now - _USAGE_CACHE["at"] < 600:
        return _USAGE_CACHE["value"]
    value = twelvedata.api_usage()
    _USAGE_CACHE.update({"at": now, "value": value})
    return value


def refresh_instrument_quote(db, instrument):
    """Refresh one imported security with a short per-instrument cooldown."""
    row = dict(instrument)
    key = int(row["id"])
    now = time.time()
    cached = _ONE_QUOTE_CACHE.get(key)
    if cached and now - cached["at"] < 60:
        return cached["result"]
    fetched_row, item, error = _fetch_one(row)
    if item is None:
        result = {"status": "unavailable", "symbol": row["symbol"], "error": error or "unavailable"}
        _ONE_QUOTE_CACHE[key] = {"at": now, "result": result}
        return result
    received_at = datetime.now(timezone.utc).isoformat()
    with db.connect() as connection:
        connection.execute(
            "INSERT INTO market_quotes(instrument_id,price,bid,ask,volume,change_pct,currency,data_status,source,observed_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (row["id"], item["price"], item.get("bid"), item.get("ask"), item["volume"],
             item["change_pct"], item["currency"], item["data_status"], item["source"], item["observed_at"]),
        )
    item["received_at"] = received_at
    result = {"status": "ok", "symbol": row["symbol"], "quote": item}
    _ONE_QUOTE_CACHE[key] = {"at": now, "result": result}
    return result


def global_exchange_catalog(country=None):
    key = str(country or "").strip().casefold()
    now = time.time()
    cached = _EXCHANGE_CATALOG_CACHE.get(key)
    if cached and now - cached["at"] < 86400:
        return cached["items"]
    items = twelvedata.exchange_catalog(country)
    _EXCHANGE_CATALOG_CACHE[key] = {"at": now, "items": items}
    return items
