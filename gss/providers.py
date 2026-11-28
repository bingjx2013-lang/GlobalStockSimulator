"""Public-source market/news adapters. Public endpoints are best-effort, not exchange-authorized feeds."""
import json, time, urllib.request, urllib.parse, xml.etree.ElementTree as ET
from datetime import datetime, timezone

UA="GlobalStockSimulator/1.0 (+https://github.com/bingjx2013-lang/GlobalStockSimulator)"\n_LAST_QUOTES_REFRESH=0\n_LAST_REFRESH_STATE={"status":"not_started","updated":[],"errors":[]}
def _get(url):
    req=urllib.request.Request(url,headers={"User-Agent":UA})
    with urllib.request.urlopen(req,timeout=10) as response: return response.read()

def _yahoo_symbol(row):
    sym=row["symbol"]; ex=row["exchange_code"]
    suffix={"XSHG":".SS","XSHE":".SZ","XHKG":".HK","XJPX":".T","XLON":".L","XETR":".DE","XASX":".AX","XNSE":".NS"}.get(ex,"")
    return sym+suffix

def _tencent_code(row):
    ex=row["exchange_code"]; sym=row["symbol"]
    prefix={"XSHG":"sh","XSHE":"sz","XHKG":"hk","XNAS":"us","XNYS":"us"}.get(ex)
    return (prefix+sym) if prefix else None

def _quote_tencent(row):
    code=_tencent_code(row)
    if not code:return None
    raw=_get("https://qt.gtimg.cn/q="+urllib.parse.quote(code,safe=""))
    text=raw.decode("gb18030","replace")
    payload=text.split('="',1)[-1].split('";',1)[0]
    f=payload.split("~")
    if len(f)<32:return None
    # Tencent field 3 is current price; 4 previous close; 5 open; 6 volume (shares)
    price=float(f[3]); prev=float(f[4]); volume=float(f[6] or 0)
    if price<=0:return None
    return {"price":price,"volume":volume,"change_pct":((price-prev)/prev*100 if prev else None),
            "currency":row["currency"],"data_status":"real_time","source":"tencent-qt","observed_at":datetime.now(timezone.utc).isoformat()}

def _quote_yahoo(row):
    symbol=_yahoo_symbol(row)
    data=json.loads(_get("https://query1.finance.yahoo.com/v8/finance/chart/"+urllib.parse.quote(symbol,safe="")+
        "?range=1d&interval=1m"))
    result=data["chart"]["result"][0]; meta=result["meta"]
    price=meta.get("regularMarketPrice")
    if price is None: raise ValueError("Yahoo chart has no regular market price")
    prev=meta.get("chartPreviousClose") or meta.get("previousClose")
    return {"price":float(price),"volume":float(meta.get("regularMarketVolume") or 0),
            "change_pct":((float(price)-float(prev))/float(prev)*100 if prev else None),
            "currency":meta.get("currency") or row["currency"],"data_status":"delayed","source":"yahoo-finance-chart",
            "observed_at":datetime.fromtimestamp(int(meta.get("regularMarketTime") or time.time()),timezone.utc).isoformat()}

def refresh_quotes(db, force=False):
    with db.connect() as c:
        rows=[dict(r) for r in c.execute("SELECT * FROM instruments WHERE is_active=1 ORDER BY id")]
    updated=[]; errors=[]
    for row in rows:
        try:
            item=_quote_tencent(row) if row["exchange_code"] in ("XSHG","XSHE","XHKG","XNAS","XNYS") else _quote_yahoo(row)
            if item is None: item=_quote_yahoo(row)
            with db.connect() as c:
                c.execute("INSERT INTO market_quotes(instrument_id,price,volume,change_pct,currency,data_status,source,observed_at) VALUES(?,?,?,?,?,?,?,?)",
                    (row["id"],item["price"],item["volume"],item["change_pct"],item["currency"],item["data_status"],item["source"],item["observed_at"]))
            updated.append(row["symbol"])
        except Exception as exc: errors.append({"symbol":row["symbol"],"error":str(exc)[:180]})
    _LAST_QUOTES_REFRESH=time.time()\n    _LAST_REFRESH_STATE={"updated":updated,"errors":errors,"refreshed_at":datetime.now(timezone.utc).isoformat(),"status":"ok" if updated else "unavailable"}\n    return _LAST_REFRESH_STATE

def yahoo_candles(symbol, exchange):
    row={"symbol":symbol,"exchange_code":exchange}
    ticker=_yahoo_symbol(row)
    data=json.loads(_get("https://query1.finance.yahoo.com/v8/finance/chart/"+urllib.parse.quote(ticker,safe="")+"?range=1mo&interval=1d"))
    result=data["chart"]["result"][0]; quote=result["indicators"]["quote"][0]; stamps=result["timestamp"]
    out=[]
    for i,stamp in enumerate(stamps):
        if quote["close"][i] is None: continue
        out.append({"time":datetime.fromtimestamp(stamp,timezone.utc).isoformat(),"open":quote["open"][i],"high":quote["high"][i],"low":quote["low"][i],"close":quote["close"][i],"volume":quote["volume"][i],"source":"yahoo-finance-chart","data_status":"delayed"})
    return out

def rss_news():
    feeds=[("Yahoo Finance","https://finance.yahoo.com/news/rssindex"),("Google News","https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en")]
    items=[]
    for source,url in feeds:
        try:
            root=ET.fromstring(_get(url))
            for node in root.findall(".//item")[:40]:
                title=node.findtext("title") or ""; link=node.findtext("link") or ""; pub=node.findtext("pubDate") or ""
                if title and link: items.append({"title":title,"canonical_url":link,"source":source,"published_at":pub,"data_status":"delayed","observed_at":datetime.now(timezone.utc).isoformat()})
        except Exception: continue
    seen=set(); unique=[]
    for item in items:
        if item["canonical_url"] not in seen: seen.add(item["canonical_url"]); unique.append(item)
    return unique
