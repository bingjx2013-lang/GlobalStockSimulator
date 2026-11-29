"""Deterministic cash-equity paper trading. All cash is integer minor units."""
from decimal import Decimal, ROUND_HALF_UP
import os
from datetime import datetime, timezone

TRADING_SCHEMA = '''
CREATE TABLE IF NOT EXISTS trading_settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
INSERT OR IGNORE INTO trading_settings(key,value) VALUES('fee_bps','10');
CREATE TABLE IF NOT EXISTS positions(id INTEGER PRIMARY KEY AUTOINCREMENT,account_id INTEGER NOT NULL REFERENCES virtual_accounts(id),instrument_id INTEGER NOT NULL REFERENCES instruments(id),quantity INTEGER NOT NULL CHECK(quantity>=0),avg_cost_minor INTEGER NOT NULL DEFAULT 0,updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,UNIQUE(account_id,instrument_id));
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY AUTOINCREMENT,account_id INTEGER NOT NULL REFERENCES virtual_accounts(id),user_id INTEGER NOT NULL REFERENCES users(id),instrument_id INTEGER NOT NULL REFERENCES instruments(id),side TEXT NOT NULL CHECK(side IN ('buy','sell')),order_type TEXT NOT NULL CHECK(order_type IN ('market','limit')),quantity INTEGER NOT NULL CHECK(quantity>0),limit_price TEXT,status TEXT NOT NULL CHECK(status IN ('filled','rejected','cancelled','open','partially_filled')),filled_quantity INTEGER NOT NULL DEFAULT 0,avg_fill_price TEXT,fee_minor INTEGER NOT NULL DEFAULT 0,reject_reason TEXT,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id,id DESC);
CREATE TABLE IF NOT EXISTS trades(id INTEGER PRIMARY KEY AUTOINCREMENT,order_id INTEGER NOT NULL REFERENCES orders(id),account_id INTEGER NOT NULL REFERENCES virtual_accounts(id),instrument_id INTEGER NOT NULL REFERENCES instruments(id),side TEXT NOT NULL,quantity INTEGER NOT NULL,price TEXT NOT NULL,gross_minor INTEGER NOT NULL,fee_minor INTEGER NOT NULL,net_minor INTEGER NOT NULL,realized_pnl_minor INTEGER NOT NULL DEFAULT 0,currency TEXT NOT NULL,data_status TEXT NOT NULL,source TEXT NOT NULL,executed_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_trades_account ON trades(account_id,id DESC);
'''
TRUSTED = {'real_time', 'delayed', 'end_of_day'}
def init_trading(db):
    with db.connect() as c: c.executescript(TRADING_SCHEMA)
def _minor(price):
    return int((Decimal(str(price))*100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))

def _quote_age_seconds(quote):
    ages = []
    for field in ('received_at', 'observed_at'):
        try:
            value = quote[field]
        except (KeyError, IndexError, TypeError):
            value = None
        if not value:
            continue
        try:
            stamp = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            ages.append(max(0.0, (datetime.now(timezone.utc) - stamp.astimezone(timezone.utc)).total_seconds()))
        except (TypeError, ValueError):
            return None
    return max(ages) if ages else None


def _max_quote_age(status):
    env_key, default = {
        'real_time': ('GSS_REALTIME_MAX_AGE_SECONDS', 3600),
        'delayed': ('GSS_DELAYED_MAX_AGE_SECONDS', 86400),
        'end_of_day': ('GSS_EOD_MAX_AGE_SECONDS', 604800),
        'demo': ('GSS_DEMO_MAX_AGE_SECONDS', 86400),
    }.get(status, ('GSS_UNTRUSTED_MAX_AGE_SECONDS', 0))
    try:
        return max(0, int(os.getenv(env_key, str(default))))
    except ValueError:
        return default
def submit_order(db, user_id, symbol, side, quantity, order_type='market', limit_price=None, allow_demo=False, exchange_code=None):
    side, order_type = str(side).lower(), str(order_type).lower()
    if side not in ('buy','sell') or order_type not in ('market','limit'): raise ValueError('Invalid side or order_type')
    if isinstance(quantity,bool) or not isinstance(quantity,int) or quantity<1 or quantity>10000000: raise ValueError('quantity must be an integer from 1 to 10000000')
    limit = None
    if order_type == 'limit':
        if limit_price is None or Decimal(str(limit_price)) <= 0: raise ValueError('Positive limit_price required')
        limit = Decimal(str(limit_price))
    with db.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        account_sql='SELECT * FROM virtual_accounts WHERE user_id=?'
        if db.is_postgres: account_sql += ' FOR UPDATE'
        acct=c.execute(account_sql,(user_id,)).fetchone()
        if exchange_code:
            inst=c.execute('SELECT * FROM instruments WHERE symbol=? AND exchange_code=? AND is_active=1 ORDER BY id LIMIT 1',(symbol.upper(),str(exchange_code).upper())).fetchone()
        else:
            inst=c.execute('SELECT * FROM instruments WHERE symbol=? AND is_active=1 ORDER BY id LIMIT 1',(symbol.upper(),)).fetchone()
        if not acct: raise LookupError('Account not found')
        if not inst: raise LookupError('Instrument not found')
        q=c.execute('SELECT * FROM market_quotes WHERE instrument_id=? ORDER BY id DESC LIMIT 1',(inst['id'],)).fetchone()
        if not q: raise ValueError('No quote available; order not accepted')
        if q['data_status'] not in TRUSTED and not (allow_demo and q['data_status']=='demo'):
            raise ValueError('Untrusted quote status; demo/test quotes cannot be used in normal trading')
        age = _quote_age_seconds(q)
        max_age = _max_quote_age(q['data_status'])
        if age is None or max_age <= 0 or age > max_age:
            raise ValueError('Quote is stale or has no trusted receive timestamp; refresh market data before trading')
        execution_quote = q['ask'] if side=='buy' and q['ask'] is not None else (q['bid'] if side=='sell' and q['bid'] is not None else q['price'])
        price=Decimal(str(execution_quote))
        if price<=0: raise ValueError('Invalid quote price')
        crossed=(order_type=='market' or (side=='buy' and price<=limit) or (side=='sell' and price>=limit))
        fee_bps=int(c.execute("SELECT value FROM trading_settings WHERE key='fee_bps'").fetchone()[0])
        oid=c.execute("INSERT INTO orders(account_id,user_id,instrument_id,side,order_type,quantity,limit_price,status) VALUES(?,?,?,?,?,?,?,'open')",(acct['id'],user_id,inst['id'],side,order_type,quantity,str(limit) if limit is not None else None)).lastrowid
        if not crossed:
            return {'order_id':oid,'status':'open','filled_quantity':0,'message':'Limit order resting; automatic matching on later quote ingestion is not enabled in this phase'}
        if acct['currency'] != inst['currency']:
            raise ValueError('Cross-currency trading is disabled until licensed FX rates are available')
        gross=_minor(price*quantity); fee=(gross*fee_bps+9999)//10000
        position_sql='SELECT * FROM positions WHERE account_id=? AND instrument_id=?'
        if db.is_postgres: position_sql += ' FOR UPDATE'
        pos=c.execute(position_sql,(acct['id'],inst['id'])).fetchone()
        realized=0
        if side=='buy':
            total=gross+fee
            if acct['cash_minor']<total: raise ValueError('Insufficient available cash')
            oldq=pos['quantity'] if pos else 0; oldcost=pos['avg_cost_minor'] if pos else 0
            newq=oldq+quantity; avg=(oldcost*oldq+gross+fee)//newq
            c.execute('UPDATE virtual_accounts SET cash_minor=cash_minor-? WHERE id=?',(total,acct['id']))
            c.execute("INSERT INTO ledger(account_id,event_type,amount_minor,currency,balance_after_minor,actor_user_id,reason) VALUES(?,'TRADE_BUY',?,?,(SELECT cash_minor FROM virtual_accounts WHERE id=?),?,'Paper trade buy')",(acct['id'],-total,acct['currency'],acct['id'],user_id))
            c.execute("INSERT INTO positions(account_id,instrument_id,quantity,avg_cost_minor) VALUES(?,?,?,?) ON CONFLICT(account_id,instrument_id) DO UPDATE SET quantity=excluded.quantity,avg_cost_minor=excluded.avg_cost_minor,updated_at=CURRENT_TIMESTAMP",(acct['id'],inst['id'],newq,avg))
            net=-(gross+fee)
        else:
            if not pos or pos['quantity']<quantity: raise ValueError('Insufficient position quantity')
            proceeds=gross-fee; remaining=pos['quantity']-quantity
            realized=proceeds-pos['avg_cost_minor']*quantity
            c.execute('UPDATE virtual_accounts SET cash_minor=cash_minor+? WHERE id=?',(proceeds,acct['id']))
            c.execute("INSERT INTO ledger(account_id,event_type,amount_minor,currency,balance_after_minor,actor_user_id,reason) VALUES(?,'TRADE_SELL',?,?,(SELECT cash_minor FROM virtual_accounts WHERE id=?),?,'Paper trade sell')",(acct['id'],proceeds,acct['currency'],acct['id'],user_id))
            if remaining: c.execute('UPDATE positions SET quantity=?,updated_at=CURRENT_TIMESTAMP WHERE id=?',(remaining,pos['id']))
            else: c.execute('DELETE FROM positions WHERE id=?',(pos['id'],))
            net=proceeds
        now=datetime.now(timezone.utc).isoformat()
        c.execute('INSERT INTO trades(order_id,account_id,instrument_id,side,quantity,price,gross_minor,fee_minor,net_minor,realized_pnl_minor,currency,data_status,source,executed_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(oid,acct['id'],inst['id'],side,quantity,str(price),gross,fee,net,realized,inst['currency'],q['data_status'],q['source'],now))
        c.execute("UPDATE orders SET status='filled',filled_quantity=?,avg_fill_price=?,fee_minor=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",(quantity,str(price),fee,oid))
        return {'order_id':oid,'status':'filled','filled_quantity':quantity,'fill_price':str(price),'gross_minor':gross,'fee_minor':fee,'realized_pnl_minor':realized,'currency':inst['currency'],'data_status':q['data_status'],'source':q['source']}
def cancel_order(db,user_id,order_id):
    with db.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        order_sql='SELECT * FROM orders WHERE id=? AND user_id=?'
        if db.is_postgres: order_sql += ' FOR UPDATE'
        r=c.execute(order_sql,(order_id,user_id)).fetchone()
        if not r: raise LookupError('Order not found')
        if r['status']!='open': raise ValueError('Only open orders can be cancelled')
        c.execute("UPDATE orders SET status='cancelled',updated_at=CURRENT_TIMESTAMP WHERE id=?",(order_id,))
        return {'order_id':order_id,'status':'cancelled'}
def orders(db,user_id):
    with db.connect() as c:return [dict(x) for x in c.execute('SELECT o.*,i.symbol,i.name,i.currency FROM orders o JOIN instruments i ON i.id=o.instrument_id WHERE o.user_id=? ORDER BY o.id DESC LIMIT 100',(user_id,))]
def portfolio(db,user_id):
    with db.connect() as c:
        a=c.execute('SELECT * FROM virtual_accounts WHERE user_id=?',(user_id,)).fetchone()
        if not a: raise LookupError('Account not found')
        rows=[dict(x) for x in c.execute('''SELECT p.quantity,p.avg_cost_minor,i.symbol,i.name,i.currency,i.id instrument_id,q.price,q.data_status,q.source FROM positions p JOIN instruments i ON i.id=p.instrument_id LEFT JOIN market_quotes q ON q.id=(SELECT MAX(id) FROM market_quotes WHERE instrument_id=i.id) WHERE p.account_id=? ORDER BY i.symbol''',(a['id'],))]
        for r in rows:
            r['market_value_minor']=_minor(r['price'])*r['quantity'] if r['price'] is not None and r['currency']=='CNY' else None
            r['unrealized_pnl_minor']=(r['market_value_minor']-r['avg_cost_minor']*r['quantity']) if r['market_value_minor'] is not None else None
        return {'cash_minor':a['cash_minor'],'cash_currency':a['currency'],'positions':rows,'note':'Portfolio totals across currencies are not consolidated; licensed FX rates are required.'}
def set_fee_bps(db,value):
    if isinstance(value,bool) or not isinstance(value,int) or value<0 or value>1000: raise ValueError('fee_bps must be 0..1000')
    with db.connect() as c:c.execute("INSERT INTO trading_settings(key,value) VALUES('fee_bps',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(str(value),))
    return value

def trade_history(db,user_id):
    with db.connect() as c:
        return [dict(x) for x in c.execute("SELECT t.*,i.symbol,i.name FROM trades t JOIN instruments i ON i.id=t.instrument_id WHERE t.account_id=(SELECT id FROM virtual_accounts WHERE user_id=?) ORDER BY t.id DESC LIMIT 200",(user_id,))]
