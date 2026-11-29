"""Phase 2 market-data foundation. Demo fixtures are synthetic, never live data."""
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS exchanges(code TEXT PRIMARY KEY,name TEXT NOT NULL,country TEXT NOT NULL,timezone TEXT NOT NULL,currency TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'planned');
CREATE TABLE IF NOT EXISTS instruments(id INTEGER PRIMARY KEY AUTOINCREMENT,symbol TEXT NOT NULL,name TEXT NOT NULL,exchange_code TEXT NOT NULL REFERENCES exchanges(code),asset_type TEXT NOT NULL DEFAULT 'equity',currency TEXT NOT NULL,country TEXT NOT NULL,is_active INTEGER NOT NULL DEFAULT 1,UNIQUE(exchange_code,symbol));
CREATE INDEX IF NOT EXISTS idx_instruments_symbol ON instruments(symbol);
CREATE TABLE IF NOT EXISTS market_quotes(id INTEGER PRIMARY KEY AUTOINCREMENT,instrument_id INTEGER NOT NULL REFERENCES instruments(id),price REAL NOT NULL,bid REAL,ask REAL,volume REAL,change_pct REAL,currency TEXT NOT NULL,data_status TEXT NOT NULL,source TEXT NOT NULL,observed_at TEXT NOT NULL,received_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')));
CREATE INDEX IF NOT EXISTS idx_quotes_instrument_time ON market_quotes(instrument_id,id DESC);
CREATE TABLE IF NOT EXISTS market_candles(id INTEGER PRIMARY KEY AUTOINCREMENT,instrument_id INTEGER NOT NULL REFERENCES instruments(id),interval TEXT NOT NULL,open REAL NOT NULL,high REAL NOT NULL,low REAL NOT NULL,close REAL NOT NULL,volume REAL NOT NULL,currency TEXT NOT NULL,source TEXT NOT NULL,data_status TEXT NOT NULL,candle_time TEXT NOT NULL,UNIQUE(instrument_id,interval,candle_time));
CREATE TABLE IF NOT EXISTS fx_rates(id INTEGER PRIMARY KEY AUTOINCREMENT,base_currency TEXT NOT NULL,quote_currency TEXT NOT NULL,rate REAL NOT NULL CHECK(rate>0),source TEXT NOT NULL,data_status TEXT NOT NULL,observed_at TEXT NOT NULL,UNIQUE(base_currency,quote_currency,observed_at));
CREATE TABLE IF NOT EXISTS data_sources(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL UNIQUE,provider_type TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'disabled',entitlement TEXT NOT NULL DEFAULT 'unverified',last_success_at TEXT,last_error TEXT);
"""
EXCHANGES = [
("XNYS","New York Stock Exchange","United States","America/New_York","USD"),("XNAS","Nasdaq Stock Market","United States","America/New_York","USD"),
("XHKG","Hong Kong Exchanges","Hong Kong","Asia/Hong_Kong","HKD"),("XSHG","Shanghai Stock Exchange","China","Asia/Shanghai","CNY"),
("XSHE","Shenzhen Stock Exchange","China","Asia/Shanghai","CNY"),("XJPX","Japan Exchange Group","Japan","Asia/Tokyo","JPY"),
("XLON","London Stock Exchange","United Kingdom","Europe/London","GBP"),("XETR","Xetra","Germany","Europe/Berlin","EUR"),
("XASX","Australian Securities Exchange","Australia","Australia/Sydney","AUD"),("XNSE","National Stock Exchange of India","India","Asia/Kolkata","INR")]
INSTRUMENTS = [
("AAPL","Apple Inc.","XNAS","USD","United States"),("MSFT","Microsoft Corporation","XNAS","USD","United States"),("NVDA","NVIDIA Corporation","XNAS","USD","United States"),
("AMZN","Amazon.com Inc.","XNAS","USD","United States"),("GOOGL","Alphabet Inc.","XNAS","USD","United States"),("TSLA","Tesla Inc.","XNAS","USD","United States"),
("0700","Tencent Holdings Ltd.","XHKG","HKD","Hong Kong"),("9988","Alibaba Group Holding Ltd.","XHKG","HKD","Hong Kong"),
("000001","Ping An Bank","XSHE","CNY","China"),("600519","Kweichow Moutai","XSHG","CNY","China"),
("7203","Toyota Motor Corporation","XJPX","JPY","Japan"),("6758","Sony Group Corporation","XJPX","JPY","Japan"),
("HSBA","HSBC Holdings plc","XLON","GBP","United Kingdom"),("SAP","SAP SE","XETR","EUR","Germany"),
("BHP","BHP Group Limited","XASX","AUD","Australia"),("RELIANCE","Reliance Industries Limited","XNSE","INR","India")]
def init_market_db(db):
    with db.connect() as c:
        c.executescript(SCHEMA)
        c.executemany("INSERT OR IGNORE INTO exchanges(code,name,country,timezone,currency) VALUES(?,?,?,?,?)",EXCHANGES)
        c.executemany("INSERT OR IGNORE INTO instruments(symbol,name,exchange_code,currency,country) VALUES(?,?,?,?,?)",INSTRUMENTS)
        c.execute("INSERT OR IGNORE INTO data_sources(name,provider_type,status,entitlement) VALUES('demo-fixtures','fixture','enabled','not-market-data')")
        c.execute("INSERT OR IGNORE INTO data_sources(name,provider_type,status,entitlement) VALUES('licensed-provider-placeholder','licensed-adapter','disabled','unverified')")
def instruments(db,q=None,exchange=None,limit=100):
    sql="SELECT i.*,e.name exchange_name FROM instruments i JOIN exchanges e ON e.code=i.exchange_code WHERE i.is_active=1"; args=[]
    if q: sql+=" AND (i.symbol LIKE ? OR i.name LIKE ?)"; args += [f"%{q}%",f"%{q}%"]
    if exchange: sql+=" AND i.exchange_code=?"; args.append(exchange.upper())
    sql+=" ORDER BY i.exchange_code,i.symbol LIMIT ?"; args.append(min(max(int(limit),1),500))
    with db.connect() as c: return [dict(x) for x in c.execute(sql,args).fetchall()]
def ingest_demo(db):
    now=datetime.now(timezone.utc).isoformat(); rows=instruments(db,limit=500)
    with db.connect() as c:
        for i in rows:
            seed=sum(map(ord,i["symbol"])); price=round(20+(seed%18000)/100,2)
            c.execute("""INSERT INTO market_quotes(instrument_id,price,bid,ask,volume,change_pct,currency,data_status,source,observed_at)
            VALUES(?,?,?,?,?,?,?,?,?,?)""",(i["id"],price,round(price-.01,2),round(price+.01,2),seed*100,round(((seed%401)-200)/100,2),i["currency"],"demo","demo-fixtures",now))
    return len(rows)
def latest(db,limit=100):
    with db.connect() as c:
        return [dict(r) for r in c.execute("""SELECT q.*,i.symbol,i.name,i.exchange_code FROM market_quotes q
        JOIN (SELECT instrument_id,MAX(id) max_id FROM market_quotes GROUP BY instrument_id) x ON x.max_id=q.id
        JOIN instruments i ON i.id=q.instrument_id ORDER BY i.exchange_code,i.symbol LIMIT ?""",(min(max(int(limit),1),500),))]
def quote(db,symbol,exchange=None):
    with db.connect() as c:
        sql="""SELECT q.*,i.symbol,i.name,i.exchange_code FROM market_quotes q JOIN instruments i ON i.id=q.instrument_id
        WHERE i.symbol=?"""
        args=[symbol.upper()]
        if exchange:
            sql+=" AND i.exchange_code=?";args.append(exchange.upper())
        sql+=" ORDER BY q.id DESC LIMIT 1"
        r=c.execute(sql,args).fetchone()
        return dict(r) if r else None
def sources(db):
    with db.connect() as c: return [dict(r) for r in c.execute("SELECT * FROM data_sources ORDER BY id")]


def upsert_discovered_instruments(db, items):
    """Persist verified provider symbol-search results for quotes and paper trading."""
    accepted = []
    with db.connect() as c:
        for item in items:
            symbol = str(item.get("symbol") or "").strip().upper()
            mic = str(item.get("exchange_code") or "").strip().upper()
            name = str(item.get("name") or symbol).strip()
            currency = str(item.get("currency") or "").strip().upper()
            country = str(item.get("country") or "").strip()
            timezone_name = str(item.get("timezone") or "UTC").strip()
            exchange_name = str(item.get("exchange") or mic).strip()
            raw_type = str(item.get("asset_type") or "Common Stock").strip()
            if not symbol or len(symbol) > 32 or len(mic) != 4 or not mic.isalpha():
                continue
            if len(currency) != 3 or not currency.isalpha():
                continue
            if not country:
                country = "Unknown"
            exchange = c.execute("SELECT code FROM exchanges WHERE code=?", (mic,)).fetchone()
            if not exchange:
                c.execute(
                    "INSERT INTO exchanges(code,name,country,timezone,currency,status) VALUES(?,?,?,?,?,'provider_catalog')",
                    (mic, exchange_name, country, timezone_name, currency),
                )
            existing = c.execute(
                "SELECT id FROM instruments WHERE exchange_code=? AND symbol=?", (mic, symbol)
            ).fetchone()
            if existing:
                instrument_id = existing["id"]
                c.execute(
                    "UPDATE instruments SET name=?,asset_type=?,currency=?,country=?,is_active=1 WHERE id=?",
                    (name, raw_type, currency, country, instrument_id),
                )
            else:
                c.execute(
                    "INSERT INTO instruments(symbol,name,exchange_code,asset_type,currency,country,is_active) VALUES(?,?,?,?,?,?,1)",
                    (symbol, name, mic, raw_type, currency, country),
                )
                row = c.execute(
                    "SELECT id FROM instruments WHERE exchange_code=? AND symbol=?", (mic, symbol)
                ).fetchone()
                instrument_id = row["id"]
            accepted.append({
                "id": instrument_id, "symbol": symbol, "name": name,
                "exchange_code": mic, "currency": currency, "country": country,
                "asset_type": raw_type, "source": "twelve-data-symbol-search",
            })
    return accepted
