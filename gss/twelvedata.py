"""Twelve Data REST adapter.

A key does not prove real-time exchange entitlement. Status stays delayed
unless the operator explicitly asserts verified exchange rights.
"""
import json
import os
import urllib.parse
import urllib.request
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

BASE = "https://api.twelvedata.com"
_DATA_CACHE = {}
EXCHANGE_NAMES = {
    "XNAS": "NASDAQ", "XNYS": "NYSE", "XHKG": "HKEX", "XSHG": "SSE",
    "XSHE": "SZSE", "XJPX": "JPX", "XLON": "LSE", "XETR": "XETRA",
    "XASX": "ASX", "XNSE": "NSE",
}
EXCHANGE_TIMEZONES = {
    "XNAS": "America/New_York", "XNYS": "America/New_York",
    "XHKG": "Asia/Hong_Kong", "XSHG": "Asia/Shanghai",
    "XSHE": "Asia/Shanghai", "XJPX": "Asia/Tokyo",
    "XLON": "Europe/London", "XETR": "Europe/Berlin",
    "XASX": "Australia/Sydney", "XNSE": "Asia/Kolkata",
}


def configured():
    return bool(os.getenv("GSS_TWELVE_DATA_API_KEY", "").strip())


def entitlement_status():
    value = os.getenv("GSS_TWELVE_DATA_ENTITLEMENT", "delayed").strip().lower()
    return value if value in ("real_time", "delayed") else "delayed"


def _request(path, params):
    key = os.getenv("GSS_TWELVE_DATA_API_KEY", "").strip()
    if not key:
        raise RuntimeError("Twelve Data API key is not configured")
    url = BASE + path + "?" + urllib.parse.urlencode(dict(params))
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "GlobalStockSimulator/1.2",
            "Accept": "application/json",
            "Authorization": "apikey " + key,
        },
    )
    with urllib.request.urlopen(req, timeout=12) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if isinstance(payload, dict) and payload.get("status") == "error":
        # Never echo the URL or credential in exception text.
        raise ValueError(str(payload.get("message") or "Twelve Data API error")[:160])
    return payload


def _as_float(value):
    if value in (None, "", "None"):
        return None
    return float(value)


def _provider_time(value, timezone_name="UTC"):
    if not value:
        return datetime.now(timezone.utc).isoformat()
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            try:
                parsed = parsed.replace(tzinfo=ZoneInfo(timezone_name))
            except ZoneInfoNotFoundError:
                parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).isoformat()
    except (TypeError, ValueError):
        return datetime.now(timezone.utc).isoformat()


def quote(row):
    if not configured():
        return None
    symbol = row["symbol"]
    exchange = row.get("provider_exchange") or EXCHANGE_NAMES.get(row["exchange_code"], row["exchange_code"])
    payload = _request("/quote", {"symbol": symbol, "exchange": exchange})
    price = _as_float(payload.get("close") or payload.get("price"))
    if price is None or price <= 0:
        raise ValueError("Twelve Data quote has no valid close price")
    previous = _as_float(payload.get("previous_close"))
    timestamp = payload.get("timestamp")
    if timestamp:
        observed = datetime.fromtimestamp(int(timestamp), timezone.utc).isoformat()
    else:
        observed = _provider_time(payload.get("datetime"), EXCHANGE_TIMEZONES.get(row["exchange_code"], "UTC"))
    week = payload.get("fifty_two_week") or {}
    return {
        "price": price, "bid": _as_float(payload.get("bid")), "ask": _as_float(payload.get("ask")),
        "volume": _as_float(payload.get("volume")) or 0.0,
        "change_pct": _as_float(payload.get("percent_change")) if payload.get("percent_change") is not None else (((price - previous) / previous * 100) if previous else None),
        "currency": payload.get("currency") or row["currency"],
        "day_open": _as_float(payload.get("open")), "day_high": _as_float(payload.get("high")),
        "day_low": _as_float(payload.get("low")), "previous_close": previous,
        "average_volume": _as_float(payload.get("average_volume")),
        "fifty_two_week_low": _as_float(week.get("low")), "fifty_two_week_high": _as_float(week.get("high")),
        "data_status": entitlement_status(), "source": "twelve-data",
        "observed_at": observed,
    }


def candles(symbol, exchange, interval="1d"):
    if not configured():
        return []
    intervals = {"1m": "1min", "5m": "5min", "15m": "15min", "30m": "30min", "1h": "1h", "4h": "4h", "1d": "1day", "1w": "1week"}
    if interval not in intervals:
        raise ValueError("Unsupported candle interval; use 1m, 5m, 15m, 30m, 1h, 4h, 1d or 1w")
    payload = _request("/time_series", {
        "symbol": symbol, "exchange": EXCHANGE_NAMES.get(exchange, exchange),
        "interval": intervals[interval], "outputsize": "500",
        "format": "JSON", "timezone": "UTC",
    })
    values = payload.get("values") or []
    result = []
    for item in reversed(values):
        try:
            timestamp = item.get("timestamp") or item.get("unix_time")
            when = (
                datetime.fromtimestamp(int(timestamp), timezone.utc).isoformat()
                if timestamp else _provider_time(item["datetime"], "UTC")
            )
            close = _as_float(item.get("close"))
            if close is None:
                continue
            result.append({
                "time": when, "open": _as_float(item.get("open")),
                "high": _as_float(item.get("high")), "low": _as_float(item.get("low")),
                "close": close, "volume": _as_float(item.get("volume")) or 0.0,
                "source": "twelve-data", "data_status": entitlement_status(),
            })
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    return result


def symbol_search(query, outputsize=30):
    """Search the provider's global security catalog (one weighted API request)."""
    if not configured():
        return []
    query = str(query or "").strip()
    if len(query) < 1:
        return []
    limit = min(max(int(outputsize), 1), 120)
    payload = _request("/symbol_search", {"symbol": query, "outputsize": limit})
    rows = payload.get("data") or []
    result = []
    for row in rows:
        symbol = str(row.get("symbol") or "").strip()
        mic = str(row.get("mic_code") or "").strip().upper()
        if not symbol or not mic:
            continue
        result.append({
            "symbol": symbol,
            "name": row.get("instrument_name") or symbol,
            "exchange": row.get("exchange") or "",
            "exchange_code": mic,
            "country": row.get("country") or "",
            "timezone": row.get("exchange_timezone") or "UTC",
            "asset_type": row.get("instrument_type") or "equity",
            "currency": row.get("currency") or "",
            "source": "twelve-data-symbol-search",
            "data_status": "reference",
        })
    return result



FUNDAMENTAL_ENDPOINTS = {
    "profile": ("/profile", 21600),
    "statistics": ("/statistics", 21600),
    "income_statement": ("/income_statement", 86400),
    "balance_sheet": ("/balance_sheet", 86400),
    "cash_flow": ("/cash_flow", 86400),
    "dividends": ("/dividends", 21600),
    "earnings": ("/earnings", 21600),
    "recommendations": ("/recommendations", 21600),
    "price_target": ("/price_target", 21600),
}

TECHNICAL_ENDPOINTS = {
    "sma": "/sma",
    "ema": "/ema",
    "rsi": "/rsi",
    "macd": "/macd",
    "bbands": "/bbands",
    "atr": "/atr",
    "adx": "/adx",
    "obv": "/obv",
    "vwap": "/vwap",
}


def _cached_data(endpoint, params, ttl):
    key = (endpoint, tuple(sorted((str(k), str(v)) for k, v in params.items())))
    now = time.time()
    cached = _DATA_CACHE.get(key)
    if cached and now - cached["at"] < ttl:
        return cached["payload"]
    payload = _request(endpoint, params)
    _DATA_CACHE[key] = {"at": now, "payload": payload}
    return payload


def technical_indicator(symbol, exchange, interval="1d", indicator="sma", period=14):
    """Fetch a documented Twelve Data technical indicator, cached to control credits."""
    indicator = str(indicator or "").lower()
    if indicator not in TECHNICAL_ENDPOINTS:
        raise ValueError("Unsupported indicator")
    intervals = {"1m": "1min", "5m": "5min", "15m": "15min", "30m": "30min",
                 "1h": "1h", "4h": "4h", "1d": "1day", "1w": "1week"}
    if interval not in intervals:
        raise ValueError("Unsupported interval")
    params = {
        "symbol": symbol,
        "exchange": EXCHANGE_NAMES.get(exchange, exchange),
        "interval": intervals[interval],
        "outputsize": "100",
        "series_type": "close",
    }
    if indicator in ("sma", "ema", "rsi", "atr", "adx", "obv", "vwap"):
        params["time_period"] = min(max(int(period), 2), 200)
    if indicator == "macd":
        params.update({"fast_period": 12, "slow_period": 26, "signal_period": 9})
    if indicator == "bbands":
        params.update({"time_period": min(max(int(period), 2), 200), "sd": 2})
    payload = _cached_data(TECHNICAL_ENDPOINTS[indicator], params, 300)
    values = payload.get("values") or []
    points = []
    for row in reversed(values):
        point = {"time": row.get("datetime") or row.get("timestamp")}
        for key, value in row.items():
            if key == "datetime":
                continue
            number = _as_float(value)
            if number is not None:
                point[key] = number
        if len(point) > 1:
            points.append(point)
    return {
        "symbol": symbol, "exchange_code": exchange, "indicator": indicator.upper(),
        "interval": interval, "period": period, "items": points,
        "source": "twelve-data", "data_status": entitlement_status(),
        "meta": payload.get("meta") or {}, "observed_at": datetime.now(timezone.utc).isoformat(),
    }


def fundamental_data(symbol, exchange, dataset, period="quarterly", outputsize=8):
    """Fetch an allow-listed company dataset; entitlement errors are passed to the API layer."""
    dataset = str(dataset or "").lower()
    if dataset not in FUNDAMENTAL_ENDPOINTS:
        raise ValueError("Unsupported fundamentals dataset")
    endpoint, ttl = FUNDAMENTAL_ENDPOINTS[dataset]
    params = {"symbol": symbol, "exchange": EXCHANGE_NAMES.get(exchange, exchange)}
    if dataset in ("income_statement", "balance_sheet", "cash_flow"):
        if period not in ("quarterly", "annual"):
            raise ValueError("period must be quarterly or annual")
        params["period"] = period
        params["outputsize"] = min(max(int(outputsize), 1), 20)
    elif dataset in ("dividends", "earnings"):
        params["outputsize"] = min(max(int(outputsize), 1), 100)
    payload = _cached_data(endpoint, params, ttl)
    values = payload.get("data") or payload.get("values") or []
    if not isinstance(values, list):
        values = []
    if not values:
        for key in (dataset, "income_statement", "balance_sheet", "cash_flow", "dividends", "earnings", "recommendations", "price_target"):
            candidate = payload.get(key) if isinstance(payload, dict) else None
            if isinstance(candidate, list):
                values = candidate
                break
    record = payload if isinstance(payload, dict) and not payload.get("status") else []
    return {
        "symbol": symbol, "exchange_code": exchange, "dataset": dataset,
        "period": period, "data": values if values else record,
        "meta": payload.get("meta") or {}, "source": "twelve-data",
        "data_status": "reference", "observed_at": datetime.now(timezone.utc).isoformat(),
    }

def _as_bool(value):
    """Normalize provider booleans without treating the string 'false' as true."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in ("true", "1", "yes", "open"):
            return True
        if normalized in ("false", "0", "no", "closed"):
            return False
    return None


def market_state(exchange_code=None, country=None):
    """Return exchange market states using a MIC, country or the full provider list."""
    if not configured():
        return []
    params = {}
    if exchange_code:
        params["code"] = str(exchange_code).upper()
    if country:
        params["country"] = country
    payload = _request("/market_state", params)
    if isinstance(payload, list):
        rows = payload
    elif isinstance(payload, dict):
        rows = payload.get("data") or []
    else:
        rows = []
    return [{
        "name": row.get("name") or "",
        "code": row.get("code") or "",
        "country": row.get("country") or "",
        "is_market_open": _as_bool(row.get("is_market_open")),
        "time_after_open": row.get("time_after_open") or "00:00:00",
        "time_to_open": row.get("time_to_open") or "00:00:00",
        "time_to_close": row.get("time_to_close") or "00:00:00",
        "source": "twelve-data-market-state",
        "observed_at": datetime.now(timezone.utc).isoformat(),
    } for row in rows]


def api_usage():
    """Return quota diagnostics only; never expose the API key."""
    if not configured():
        return {"configured": False}
    payload = _request("/api_usage", {})
    return {
        "configured": True,
        "plan": payload.get("plan"),
        "current_usage": payload.get("current_usage"),
        "available_credits": payload.get("available_credits"),
        "daily_usage": payload.get("daily_usage"),
        "daily_limit": payload.get("daily_limit"),
    }


def exchange_catalog(country=None):
    """Fetch the vendor's daily exchange reference catalog."""
    if not configured():
        return []
    params = {}
    if country:
        params["country"] = country
    payload = _request("/exchanges", params)
    rows = payload.get("data") or []
    result = []
    for row in rows:
        code = str(row.get("code") or "").strip().upper()
        if len(code) != 4:
            continue
        result.append({
            "code": code,
            "name": row.get("name") or row.get("title") or code,
            "title": row.get("title") or row.get("name") or code,
            "country": row.get("country") or "",
            "timezone": row.get("timezone") or "UTC",
            "access": row.get("access") or {},
            "source": "twelve-data-exchanges",
            "data_status": "reference",
        })
    return result
