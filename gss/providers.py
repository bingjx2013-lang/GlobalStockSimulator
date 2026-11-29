"""Best-effort public market/news adapters.

These adapters use public endpoints that do not require an API key. They are
not exchange-authorized feeds: Tencent QT is marked unverified, while Yahoo
Finance is marked delayed. Neither adapter proves exchange redistribution rights. Demo
fixtures must never be presented as live prices.
"""
import json
import os
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from . import twelvedata

UA = "GlobalStockSimulator/1.0 (+https://github.com/bingjx2013-lang/GlobalStockSimulator)"
_QUOTE_TTL_SECONDS = 60
_NEWS_TTL_SECONDS = 300
_LOCK = threading.Lock()
_LAST_QUOTES_REFRESH = 0.0
_LAST_REFRESH_STATE = {"status": "not_started", "updated": [], "errors": [], "refreshed_at": None}
_TWELVE_DATA_CURSOR = 0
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
        return row, item, provider_error
    except Exception as exc:
        detail = str(exc)[:100]
        if provider_error:
            detail = provider_error + "; fallback: " + detail
        return row, None, detail[:180]


def _quote_refresh_ttl():
    if twelvedata.configured():
        try:
            return min(max(int(os.getenv("GSS_TWELVE_DATA_POLL_SECONDS", "900")), 300), 86400)
        except ValueError:
            return 900
    return _QUOTE_TTL_SECONDS


def _quote_batch_limit():
    if twelvedata.configured():
        try:
            return min(max(int(os.getenv("GSS_TWELVE_DATA_MAX_QUOTES_PER_REFRESH", "5")), 1), 50)
        except ValueError:
            return 5
    return 500


def provider_health():
    configured = twelvedata.configured()
    return {
        "twelve_data": {
            "configured": configured,
            "entitlement": twelvedata.entitlement_status() if configured else "not_configured",
            "transport": "rest_polling",
            "poll_interval_seconds": _quote_refresh_ttl(),
            "max_quotes_per_refresh": _quote_batch_limit(),
            "realtime_entitlement_verified": (
                os.getenv("GSS_TWELVE_DATA_ENTITLEMENT", "delayed").strip().lower() == "real_time"
                and os.getenv("GSS_TWELVE_DATA_REALTIME_ENTITLEMENT_VERIFIED", "").strip().lower()
                in ("1", "true", "yes", "verified")
            ) if configured else False,
        },
        "public_fallbacks": [
            {"name": "tencent-public-qt", "data_status": "unverified"},
            {"name": "yahoo-finance-chart", "data_status": "delayed"},
        ],
        "websocket_connected": False,
        "licensed_live_feed_connected": False,
    }


def refresh_quotes(db, force=False):
    global _LAST_QUOTES_REFRESH, _LAST_REFRESH_STATE, _TWELVE_DATA_CURSOR
    now = time.time()
    ttl = _quote_refresh_ttl()
    with _LOCK:
        if not force and now - _LAST_QUOTES_REFRESH < ttl:
            return _LAST_REFRESH_STATE
        _LAST_QUOTES_REFRESH = now
    with db.connect() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT * FROM instruments WHERE is_active=1 "
            "ORDER BY CASE WHEN symbol IN ('AAPL','MSFT','NVDA','TSLA','600519') THEN 0 ELSE 1 END, id"
        )]
    skipped = 0
    if twelvedata.configured() and len(rows) > _quote_batch_limit():
        limit = _quote_batch_limit()
        start = _TWELVE_DATA_CURSOR % len(rows)
        rotated = rows[start:] + rows[:start]
        rows = rotated[:limit]
        _TWELVE_DATA_CURSOR = (start + len(rows)) % (len(rotated) if rotated else 1)
        skipped = max(0, len(rotated) - len(rows))
    updated, errors, provider_warnings = [], [], []
    with ThreadPoolExecutor(max_workers=min(5, max(1, len(rows)))) as pool:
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
            if error:
                provider_warnings.append({"symbol": row["symbol"], "warning": error})
    _LAST_REFRESH_STATE = {
        "updated": updated, "errors": errors, "provider_warnings": provider_warnings,
        "refreshed_at": datetime.now(timezone.utc).isoformat(),
        "status": "ok" if updated else "unavailable",
        "requested_instruments": len(rows),
        "total_active_instruments": len(rows) + skipped,
        "skipped_this_cycle": skipped,
        "poll_interval_seconds": ttl,
        "data_provider": "twelve-data" if twelvedata.configured() else "public-fallbacks",
    }
    return _LAST_REFRESH_STATE


def yahoo_candles(symbol, exchange, interval="1d"):
    """Return Yahoo chart candles; intervals are explicit and never silently substituted."""
    settings = {
        "1m": ("1d", "1m"),
        "5m": ("5d", "5m"),
        "1d": ("1mo", "1d"),
    }
    if interval not in settings:
        raise ValueError("Unsupported candle interval; use 1m, 5m or 1d")
    range_value, yahoo_interval = settings[interval]
    ticker = _yahoo_symbol({"symbol": symbol, "exchange_code": exchange})
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/" +
        urllib.parse.quote(ticker, safe="") + "?range=" + range_value + "&interval=" + yahoo_interval)
    data = json.loads(_get(url))
    result, = data["chart"]["result"]
    quote = result["indicators"]["quote"][0]
    stamps = result.get("timestamp") or []
    out = []
    for index, stamp in enumerate(stamps):
        close = quote.get("close", [])[index]
        if close is None:
            continue
        out.append({
            "time": datetime.fromtimestamp(stamp, timezone.utc).isoformat(),
            "open": quote.get("open", [])[index], "high": quote.get("high", [])[index],
            "low": quote.get("low", [])[index], "close": close,
            "volume": quote.get("volume", [])[index],
            "source": "yahoo-finance-chart", "data_status": "delayed",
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
                "title": title, "canonical_url": link, "source": source_name,
                "published_at": published, "data_status": "delayed",
                "observed_at": datetime.now(timezone.utc).isoformat(),
            })
    return items


def rss_news():
    global _NEWS_CACHE
    now = time.time()
    if now - _NEWS_CACHE["at"] < _NEWS_TTL_SECONDS:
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
