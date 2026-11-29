import json, os, re, mimetypes, time, threading, secrets, hashlib, hmac
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlparse
from .database import Database
from .migrations import migrate
from .security import hash_password,verify_password,issue_token,read_token
from .marketdata import instruments, ingest_demo, latest, quote, sources, upsert_discovered_instruments
from .trading import submit_order, cancel_order, orders, portfolio, set_fee_bps, trade_history
from .providers import refresh_quotes, yahoo_candles, rss_news, provider_health, search_catalog, exchange_market_state, provider_usage, refresh_instrument_quote, global_exchange_catalog, technical_indicator, fundamental_data
from .news import create_source, list_sources, set_source_status, create_article, moderate_article, get_articles, get_article
ENV=os.getenv('GSS_ENV','development').lower()
SECRET=os.getenv('GSS_TOKEN_SECRET','')
if ENV=='production':
 if len(SECRET)<32 or SECRET in ('INSECURE-LOCAL-DEV-ONLY-CHANGE-ME','REPLACE_WITH_LONG_RANDOM_SECRET'):
  raise RuntimeError('Production requires GSS_TOKEN_SECRET with at least 32 characters')
 if not os.getenv('GSS_DATABASE_URL'):
  raise RuntimeError('Production requires GSS_DATABASE_URL; SQLite is local-development only')
 if not os.getenv('GSS_OWNER_EMAIL') or len(os.getenv('GSS_OWNER_PASSWORD',''))<16:
  raise RuntimeError('Production requires GSS_OWNER_EMAIL and GSS_OWNER_PASSWORD (16+ characters)')
if not SECRET:
 SECRET='LOCAL-ONLY-SECRET-CHANGE-ME'
TTL=int(os.getenv('GSS_TOKEN_TTL_SECONDS','86400'))
DB=Database(); migrate(DB)
ALLOWED_ORIGINS={x.strip() for x in os.getenv('GSS_ALLOWED_ORIGINS','').split(',') if x.strip()}
RATE_LIMIT=int(os.getenv('GSS_RATE_LIMIT_PER_MINUTE','120'))
_RATE_LOCK=threading.Lock(); _RATE_BUCKETS={}
RANK={'user':1,'admin':2,'super_admin':3,'owner':4}
WEB_ROOT=Path(__file__).resolve().parent.parent/'web'
VERSION=(Path(__file__).resolve().parent.parent/'VERSION.txt').read_text().strip()
def send(h,status,obj):
 raw=json.dumps(obj,ensure_ascii=False).encode(); h.send_response(status); h.send_header('Content-Type','application/json; charset=utf-8'); h.send_header('Content-Length',str(len(raw)))
 origin=h.headers.get('Origin')
 if ENV!='production' and not ALLOWED_ORIGINS: h.send_header('Access-Control-Allow-Origin','*')
 elif origin and (origin in ALLOWED_ORIGINS or origin==f"{'https' if h.headers.get('X-Forwarded-Proto')=='https' else 'http'}://{h.headers.get('Host','')}"):
  h.send_header('Access-Control-Allow-Origin',origin); h.send_header('Vary','Origin')
 h.send_header('Access-Control-Allow-Headers','Authorization, Content-Type, X-CSRF-Token'); h.send_header('Access-Control-Allow-Methods','GET, POST, OPTIONS'); h.send_header('X-Content-Type-Options','nosniff'); h.send_header('Referrer-Policy','strict-origin-when-cross-origin'); h.end_headers()
 if status!=204: h.wfile.write(raw)
class Handler(BaseHTTPRequestHandler):
 def log_message(self,fmt,*args): print('[GSS]',fmt%args)
 def _limited(self):
  now=time.time(); path=urlparse(self.path).path; key=(self.client_address[0],path); window=int(now//60)
  provider_paths=('/markets/search','/markets/market-state','/markets/exchanges','/markets/candles','/markets/quotes','/markets/instruments/import','/markets/snapshot','/markets/technicals','/markets/fundamentals')
  limit=RATE_LIMIT
  if path in provider_paths and provider_health()['twelve_data']['configured']:
   try: limit=min(RATE_LIMIT,max(1,int(os.getenv('GSS_PROVIDER_API_PER_MINUTE','20'))))
   except ValueError: limit=min(RATE_LIMIT,20)
  with _RATE_LOCK:
   for k,v in list(_RATE_BUCKETS.items()):
    if v[0]<window-1: _RATE_BUCKETS.pop(k,None)
   bucket=_RATE_BUCKETS.get(key,(window,0))
   if bucket[0]!=window: bucket=(window,0)
   if bucket[1]>=limit: return True
   _RATE_BUCKETS[key]=(window,bucket[1]+1)
  return False
 def _guard(self):
  if self._limited(): send(self,429,{'error':'Rate limit exceeded'}); return False
  return True
 def do_OPTIONS(self):
  origin=self.headers.get('Origin')
  if ENV=='production' and origin and ALLOWED_ORIGINS and origin not in ALLOWED_ORIGINS:
   return send(self,403,{'error':'Origin not allowed'})
  send(self,204,{})
 def body(self):
  n=int(self.headers.get('Content-Length','0'))
  if n>1000000:raise ValueError('Body too large')
  return json.loads(self.rfile.read(n) or b'{}')
 def current(self):
  h=self.headers.get('Authorization','')
  if h.startswith('Bearer '):
   claim=read_token(h[7:],SECRET); u=DB.user(int(claim['sub'])) if claim else None
   return u if u and u['status']=='active' else None
  session=''
  for part in self.headers.get('Cookie','').split(';'):
   k,sep,v=part.strip().partition('=')
   if sep and k=='gss_session': session=v
  if not session:return None
  digest=hashlib.sha256(session.encode()).hexdigest()
  with DB.connect() as c:
   row=c.execute("SELECT user_id,expires_at FROM web_sessions WHERE token_hash=?",(digest,)).fetchone()
   if not row:return None
   if int(row['expires_at'])<int(time.time()):
    c.execute("DELETE FROM web_sessions WHERE token_hash=?",(digest,));return None
  u=DB.user(int(row['user_id']))
  return u if u and u['status']=='active' else None
 def _cookie_session(self,user_id):
  raw=secrets.token_urlsafe(32); csrf=secrets.token_urlsafe(32); now=int(time.time())
  with DB.connect() as c:
   c.execute("INSERT INTO web_sessions(token_hash,user_id,expires_at,created_at) VALUES(?,?,?,?)",(hashlib.sha256(raw.encode()).hexdigest(),user_id,now+TTL,now))
  secure='; Secure' if ENV=='production' or self.headers.get('X-Forwarded-Proto')=='https' else ''
  self.send_header('Set-Cookie',f'gss_session={raw}; Path=/; HttpOnly; SameSite=Lax; Max-Age={TTL}'+secure)
  self.send_header('Set-Cookie',f'gss_csrf={csrf}; Path=/; SameSite=Lax; Max-Age={TTL}'+secure)
 def _csrf_ok(self):
  csrf=''
  for part in self.headers.get('Cookie','').split(';'):
   k,sep,v=part.strip().partition('=')
   if sep and k=='gss_csrf': csrf=v
  supplied=self.headers.get('X-CSRF-Token','')
  return bool(csrf and supplied and hmac.compare_digest(csrf,supplied))
 def require(self,role='user'):
  u=self.current()
  if not u:raise PermissionError('Authentication required')
  if RANK[u['role']]<RANK[role]:raise PermissionError('Insufficient role')
  return u
 def do_GET(self):
  if not self._guard(): return
  try:
   p=urlparse(self.path).path
   provider_backed_paths=('/markets/search','/markets/market-state','/markets/exchanges','/markets/candles','/markets/quotes','/markets/snapshot','/markets/technicals','/markets/fundamentals')
   if p in provider_backed_paths and provider_health()['twelve_data']['configured']:
    self.require()
   if p in ('/','/app','/admin-ui') or p.startswith('/assets/'):
    rel='admin.html' if p=='/admin-ui' else ('index.html' if p in ('/','/app') else p.lstrip('/'))
    target=(WEB_ROOT/rel).resolve()
    root=WEB_ROOT.resolve()
    if root not in target.parents or not target.is_file(): return send(self,404,{'error':'Static file not found'})
    raw=target.read_bytes(); self.send_response(200); self.send_header('Content-Type',mimetypes.guess_type(str(target))[0] or 'application/octet-stream'); self.send_header('Content-Length',str(len(raw))); self.send_header('Cache-Control','no-cache'); self.end_headers(); self.wfile.write(raw); return
   if p=='/ready':
    try:
     with DB.connect() as c:c.execute('SELECT 1').fetchone()
     return send(self,200,{'status':'ready','database':'ok','version':VERSION})
    except Exception:return send(self,503,{'status':'not_ready','database':'unavailable'})
   if p=='/health':return send(self,200,{'status':'ok','service':'Global Stock Simulator','version':VERSION,'phase':'multiplatform-clients-admin','licensed_feed_connected':False,'news_provider_connected':False})
   if p=='/markets/exchanges':
    from urllib.parse import parse_qs
    q=parse_qs(urlparse(self.path).query)
    provider_error=None
    try: provider_rows=global_exchange_catalog(q.get('country',[None])[0])
    except Exception as exc:
     provider_rows=[];provider_error=str(exc)[:140]
    if provider_rows:
     return send(self,200,{'items':provider_rows,'source':'twelve-data-exchanges','data_status':'reference','complete_universe':True,'provider_error':None})
    with DB.connect() as c: rows=[dict(x) for x in c.execute('SELECT * FROM exchanges ORDER BY code')]
    if q.get('country',[None])[0]:
     country=q['country'][0].casefold()
     rows=[x for x in rows if country in x['country'].casefold()]
    return send(self,200,{'items':rows,'source':'local-starter-catalogue','data_status':'reference','complete_universe':False,'provider_error':provider_error})
   if p=='/markets/instruments':
    from urllib.parse import parse_qs
    q=parse_qs(urlparse(self.path).query)
    return send(self,200,{'items':instruments(DB,q.get('q',[None])[0],q.get('exchange',[None])[0],q.get('limit',[100])[0]),'complete_universe':False})
   if p=='/markets/search':
    from urllib.parse import parse_qs
    q=parse_qs(urlparse(self.path).query)
    term=str(q.get('q',[''])[0]).strip()
    if not term or len(term)>80: return send(self,400,{'error':'q must contain 1 to 80 characters'})
    limit=min(max(int(q.get('limit',[30])[0]),1),120)
    provider_error=None
    try: items=search_catalog(term,limit)
    except Exception as exc:
     items=[];provider_error=str(exc)[:140]
    if not items:
     items=[dict(x,source='local-starter-catalogue',data_status='reference') for x in instruments(DB,term,limit=limit)]
    source='twelve-data-symbol-search' if items and items[0].get('source')=='twelve-data-symbol-search' else 'local-starter-catalogue'
    return send(self,200,{'items':items,'source':source,'provider_error':provider_error,'complete_universe':False,'query':term})
   if p=='/markets/market-state':
    from urllib.parse import parse_qs
    q=parse_qs(urlparse(self.path).query)
    provider_error=None
    try: rows=exchange_market_state(q.get('exchange',[None])[0],q.get('country',[None])[0])
    except Exception as exc:
     rows=[];provider_error=str(exc)[:140]
    return send(self,200,{'items':rows,'data_status':'reference' if rows else 'unavailable','source':'twelve-data-market-state' if rows else None,'provider_error':provider_error,'complete':False})
   if p=='/markets/quotes':
    state=refresh_quotes(DB)
    items=latest(DB,500)
    statuses={x.get('data_status','unavailable') for x in items}
    data_status=(next(iter(statuses)) if len(statuses)==1 else ('mixed' if statuses else 'unavailable'))
    return send(self,200,{'items':items,'data_status':data_status,'source':'provider-adapters','observed_at':state.get('refreshed_at'),'refresh':state,'licensed_live_feed_connected':False})
   if p=='/markets/movers':
    from urllib.parse import parse_qs
    q=parse_qs(urlparse(self.path).query)
    direction=q.get('direction',['gainers'])[0].lower()
    if direction not in ('gainers','losers'):
     return send(self,400,{'error':'direction must be gainers or losers'})
    limit=min(max(int(q.get('limit',[20])[0]),1),100)
    rows=[x for x in latest(DB,500) if x.get('change_pct') is not None and x.get('data_status') not in ('demo','unavailable')]
    rows.sort(key=lambda x: float(x.get('change_pct') or 0),reverse=(direction=='gainers'))
    return send(self,200,{'items':rows[:limit],'direction':direction,'source':'local-covered-instruments','data_status':'mixed','complete_universe':False,'note':'仅统计本地已导入且已有报价的证券，不代表全市场排行'})
   if p=='/markets/snapshot':
    from urllib.parse import parse_qs
    q=parse_qs(urlparse(self.path).query)
    symbol=str(q.get('symbol',[''])[0]).strip().upper()
    exchange=str(q.get('exchange',[''])[0]).strip().upper() or None
    if not symbol:
     return send(self,400,{'error':'symbol is required'})
    rows=instruments(DB,symbol,exchange,limit=5)
    matched=[x for x in rows if x.get('symbol','').upper()==symbol and (not exchange or x.get('exchange_code','').upper()==exchange)]
    if not matched:
     return send(self,404,{'error':'Instrument not found; import the exact symbol and exchange first'})
    instrument=matched[0]
    result=refresh_instrument_quote(DB,instrument)
    item=result.get('quote') if result.get('status')=='ok' else quote(DB,symbol,exchange)
    if not item:
     return send(self,200,{'available':False,'instrument':instrument,'quote':None,'provider_error':result.get('error'),'data_status':'unavailable'})
    return send(self,200,{'available':True,'instrument':instrument,'quote':item,'refresh':{'status':result.get('status'),'error':result.get('error')},'market_depth':{'available':False,'level2_supported':False,'note':'当前供应商未提供可用的 Level 2 逐档盘口；仅可显示最佳买卖价'},'observed_at':item.get('observed_at'),'received_at':item.get('received_at')})
   if p=='/markets/depth':
    from urllib.parse import parse_qs
    q=parse_qs(urlparse(self.path).query)
    symbol=str(q.get('symbol',[''])[0]).strip().upper()
    exchange=str(q.get('exchange',[''])[0]).strip().upper() or None
    item=quote(DB,symbol,exchange) if symbol else None
    if not item:
     return send(self,200,{'available':False,'symbol':symbol,'exchange':exchange,'bids':[],'asks':[],'level2_supported':False,'note':'暂无可信最佳报价；未接入 Level 2 深度行情'})
    bids=[{'price':item.get('bid'),'size':None}] if item.get('bid') is not None else []
    asks=[{'price':item.get('ask'),'size':None}] if item.get('ask') is not None else []
    return send(self,200,{'available':bool(bids or asks),'symbol':symbol,'exchange':exchange,'bids':bids,'asks':asks,'level2_supported':False,'source':item.get('source'),'data_status':item.get('data_status'),'observed_at':item.get('observed_at'),'note':'仅最佳买卖报价；不代表完整 Level 2 盘口或挂单队列'})
   if p=='/markets/technicals':
    from urllib.parse import parse_qs
    q=parse_qs(urlparse(self.path).query)
    symbol=str(q.get('symbol',[''])[0]).strip().upper()
    exchange=str(q.get('exchange',[''])[0]).strip().upper()
    indicator=str(q.get('indicator',['sma'])[0]).lower()
    interval=str(q.get('interval',['1d'])[0]).lower()
    period=min(max(int(q.get('period',[14])[0]),2),200)
    if not symbol or not exchange:
     return send(self,400,{'error':'symbol and exchange are required'})
    try:
     data=technical_indicator(symbol,exchange,interval,indicator,period)
     return send(self,200,{'available':True,**data})
    except Exception as exc:
     return send(self,200,{'available':False,'symbol':symbol,'exchange_code':exchange,'indicator':indicator.upper(),'interval':interval,'items':[],'source':'twelve-data','data_status':'unavailable','provider_error':str(exc)[:160],'note':'供应商套餐、交易所覆盖或请求额度可能不支持此指标'})
   if p=='/markets/fundamentals':
    from urllib.parse import parse_qs
    q=parse_qs(urlparse(self.path).query)
    symbol=str(q.get('symbol',[''])[0]).strip().upper()
    exchange=str(q.get('exchange',[''])[0]).strip().upper()
    dataset=str(q.get('type',['profile'])[0]).lower()
    period=str(q.get('period',['quarterly'])[0]).lower()
    outputsize=min(max(int(q.get('limit',[8])[0]),1),20)
    if not symbol or not exchange:
     return send(self,400,{'error':'symbol and exchange are required'})
    try:
     data=fundamental_data(symbol,exchange,dataset,period,outputsize)
     available=bool(data.get('data'))
     return send(self,200,{'available':available,**data,'note':None if available else '该证券/交易所/账户套餐当前没有返回此项数据'})
    except Exception as exc:
     return send(self,200,{'available':False,'symbol':symbol,'exchange_code':exchange,'dataset':dataset,'period':period,'data':[],'source':'twelve-data','data_status':'unavailable','provider_error':str(exc)[:160],'note':'该数据集可能未包含在当前供应商套餐或交易所覆盖中'})
   if p.startswith('/markets/quote/'):
    from urllib.parse import parse_qs
    q=parse_qs(urlparse(self.path).query)
    item=quote(DB,p.rsplit('/',1)[-1],q.get('exchange',[None])[0])
    return send(self,200 if item else 404,{'quote':item} if item else {'error':'Quote not found'})
   if p=='/markets/candles':
    from urllib.parse import parse_qs
    q=parse_qs(urlparse(self.path).query)
    with DB.connect() as c:
     sql='SELECT mc.*,i.symbol,i.exchange_code FROM market_candles mc JOIN instruments i ON i.id=mc.instrument_id WHERE i.symbol=? AND mc.interval=?'
     args=[q.get('symbol',[''])[0].upper(),q.get('interval',['1d'])[0]]
     if q.get('exchange',[None])[0]:
      sql+=' AND i.exchange_code=?';args.append(q.get('exchange',[None])[0].upper())
     sql+=' ORDER BY mc.candle_time DESC LIMIT 500'
     rows=[dict(x, time=x['candle_time']) for x in c.execute(sql,args)]
    rows.reverse()
    provider_error=None
    if not rows:
     instrument=instruments(DB,q.get('symbol',[''])[0],q.get('exchange',[None])[0],limit=1)
     if instrument:
      try: rows=yahoo_candles(instrument[0]['symbol'],instrument[0]['exchange_code'],q.get('interval',['1d'])[0])
      except Exception as exc:
       rows=[];provider_error=str(exc)[:140]
    statuses={x.get('data_status','unavailable') for x in rows}
    data_status=next(iter(statuses)) if len(statuses)==1 else ('mixed' if statuses else 'unavailable')
    provider_names=sorted({x.get('source','') for x in rows if x.get('source')})
    return send(self,200,{'items':rows,'data_status':data_status,'source':'+'.join(provider_names) if provider_names else None,'observed_at':rows[-1].get('time') if rows else None,'provider_error':provider_error})
   if p=='/markets/fx':
    with DB.connect() as c: rows=[dict(x) for x in c.execute('SELECT * FROM fx_rates ORDER BY id DESC LIMIT 100')]
    return send(self,200,{'items':rows,'note':'No FX feed configured; no synthetic rates are created'})
   if p=='/markets/providers':return send(self,200,{'items':sources(DB),'licensed_provider_configured':False,'provider_health':provider_health()})
   if p=='/news/articles':
    from urllib.parse import parse_qs
    q=parse_qs(urlparse(self.path).query)
    items=get_articles(DB,'published',q.get('symbol',[None])[0],q.get('category',[None])[0],q.get('article_type',[None])[0],q.get('q',[None])[0],q.get('limit',[50])[0],True)
    live=rss_news()
    seen={x.get('canonical_url') for x in items}
    items += [x for x in live if x['canonical_url'] not in seen]
    return send(self,200,{'items':items[:100],'data_status':'delayed' if live else 'unavailable','source':'yahoo-finance-rss+google-news-rss' if live else None,'observed_at':live[0]['observed_at'] if live else None,'refresh':{'status':'ok' if live else 'unavailable','items':len(live)}})
   if p.startswith('/news/article/'):
    item=get_article(DB,int(p.rsplit('/',1)[-1]))
    return send(self,200 if item else 404,{'article':item} if item else {'error':'Article not found'})
   if p in ['/admin/news/articles','/admin/news/sources']:
    self.require('admin')
    if p.endswith('/sources'): return send(self,200,{'items':list_sources(DB)})
    from urllib.parse import parse_qs
    q=parse_qs(urlparse(self.path).query); status=q.get('status',['draft'])[0]
    if status not in ('draft','published','rejected','archived'): return send(self,400,{'error':'Invalid status'})
    return send(self,200,{'items':get_articles(DB,status,limit=q.get('limit',[100])[0],include_source=True)})
   if p in ['/me','/account','/ledger','/trading/orders','/trading/portfolio','/trading/trades']:
    u=self.require()
    if p=='/me':return send(self,200,{'user':u,'account':DB.account(u['id'])})
    if p=='/account':return send(self,200,{'account':DB.account(u['id'])})
    if p=='/ledger':return send(self,200,{'items':DB.ledger(u['id'])})
    if p=='/trading/orders':return send(self,200,{'items':orders(DB,u['id'])})
    if p=='/trading/portfolio':return send(self,200,portfolio(DB,u['id']))
    if p=='/trading/trades':return send(self,200,{'items':trade_history(DB,u['id'])})
   if p=='/admin/marketdata/demo-ingest':
    self.require('owner')
    return send(self,200,{'inserted_quotes':ingest_demo(DB),'data_status':'demo','warning':'Synthetic fixtures only; not real market prices'})
   if p=='/admin/marketdata/providers':
    self.require('owner');return send(self,200,{'items':sources(DB)})
   if p=='/admin/marketdata/usage':
    self.require('owner')
    return send(self,200,provider_usage())
   if p=='/admin/config/capital':
    self.require('owner');return send(self,200,{'default_capital_minor':DB.default_capital(),'currency':'CNY'})
   if p=='/admin/trading/config':
    self.require('owner')
    with DB.connect() as c: fee=int(c.execute("SELECT value FROM trading_settings WHERE key='fee_bps'").fetchone()[0])
    return send(self,200,{'fee_bps':fee,'fee_percent':fee/100,'cross_currency_enabled':False,'demo_matching_enabled':False})
   if p=='/admin/users':
    self.require('admin')
    with DB.connect() as c:rows=[dict(x) for x in c.execute('SELECT id,email,role,status,created_at FROM users ORDER BY id DESC LIMIT 500')]
    return send(self,200,{'items':rows,'owner_multi':True})
   if p=='/admin/owners':
    self.require('owner')
    with DB.connect() as c: rows=[dict(x) for x in c.execute("SELECT id,email,status,created_at FROM users WHERE role='owner' ORDER BY id")]
    return send(self,200,{'items':rows})
   if p=='/admin/audit':
    self.require('owner')
    with DB.connect() as c: rows=[dict(x) for x in c.execute('SELECT * FROM admin_audit ORDER BY id DESC LIMIT 200')]
    return send(self,200,{'items':rows})
   return send(self,404,{'error':'Not found'})
  except PermissionError as e:return send(self,401 if 'Authentication required' in str(e) else 403,{'error':str(e)})
  except Exception as e:return send(self,400,{'error':str(e)})
 def do_POST(self):
  if not self._guard(): return
  try:
   p=urlparse(self.path).path; d=self.body()
   auth=self.headers.get('Authorization','')
   if p not in ('/auth/login','/auth/register') and not auth.startswith('Bearer ') and 'gss_session=' in self.headers.get('Cookie','') and not self._csrf_ok():
    return send(self,403,{'error':'CSRF validation failed'})
   if p=='/auth/logout':
    raw=''
    for part in self.headers.get('Cookie','').split(';'):
     k,sep,v=part.strip().partition('=')
     if sep and k=='gss_session': raw=v
    if raw:
     with DB.connect() as c:c.execute('DELETE FROM web_sessions WHERE token_hash=?',(hashlib.sha256(raw.encode()).hexdigest(),))
    self.send_response(204); self.send_header('Set-Cookie','gss_session=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0'); self.send_header('Set-Cookie','gss_csrf=; Path=/; SameSite=Lax; Max-Age=0'); self.end_headers(); return
   if p=='/auth/register':
    email=str(d.get('email','')).strip().lower(); pw=str(d.get('password',''))
    if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',email):return send(self,400,{'error':'Valid email required'})
    ph=hash_password(pw)
    try:u=DB.register(email,ph)
    except Exception:return send(self,409,{'error':'Email already registered'})
    self.send_response(201); self.send_header('Content-Type','application/json; charset=utf-8'); self._cookie_session(u['id'])
    raw=json.dumps({'user':u,'account':DB.account(u['id']),'access_token':issue_token(u['id'],u['role'],SECRET,TTL),'token_type':'Bearer+Cookie'},ensure_ascii=False).encode()
    self.send_header('Content-Length',str(len(raw))); self.end_headers(); self.wfile.write(raw); return
   if p=='/auth/login':
    u=DB.by_email(str(d.get('email','')))
    if not u or u['status']!='active' or not verify_password(str(d.get('password','')),u['password_hash']):return send(self,401,{'error':'Invalid credentials'})
    self.send_response(200); self.send_header('Content-Type','application/json; charset=utf-8'); self._cookie_session(u['id'])
    raw=json.dumps({'user':DB.user(u['id']),'access_token':issue_token(u['id'],u['role'],SECRET,TTL),'token_type':'Bearer+Cookie'},ensure_ascii=False).encode()
    self.send_header('Content-Length',str(len(raw))); self.end_headers(); self.wfile.write(raw); return
   if p=='/admin/users/role':
    actor=self.require('owner'); uid=int(d.get('user_id',0)); role=str(d.get('role',''))
    if role not in RANK: return send(self,400,{'error':'Invalid role'})
    with DB.connect() as c:
     c.execute('BEGIN IMMEDIATE'); target=c.execute('SELECT id,role FROM users WHERE id=?',(uid,)).fetchone()
     if not target: raise LookupError('User not found')
     if target['role']=='owner' and role!='owner' and c.execute("SELECT COUNT(*) FROM users WHERE role='owner' AND status='active'").fetchone()[0]<=1: raise ValueError('Cannot demote the last active owner')
     if uid==actor['id'] and role!='owner': raise ValueError('Owner cannot remove their own owner role')
     c.execute('UPDATE users SET role=? WHERE id=?',(role,uid)); c.execute('INSERT INTO admin_audit(actor_user_id,action,target_user_id,details) VALUES(?,?,?,?)',(actor['id'],'USER_ROLE_CHANGED',uid,json.dumps({'from':target['role'],'to':role})))
     row=c.execute('SELECT id,email,role,status FROM users WHERE id=?',(uid,)).fetchone()
    return send(self,200,{'user':dict(row)})
   if p=='/admin/users/status':
    actor=self.require('admin'); uid=int(d.get('user_id',0)); status=str(d.get('status',''))
    if status not in ('active','suspended'): return send(self,400,{'error':'Invalid status'})
    with DB.connect() as c:
     c.execute('BEGIN IMMEDIATE'); target=c.execute('SELECT id,role,status FROM users WHERE id=?',(uid,)).fetchone()
     if not target: raise LookupError('User not found')
     if target['role']!='user' and actor['role']!='owner': raise PermissionError('Only owner can manage privileged accounts')
     if uid==actor['id'] and status!='active': raise ValueError('Cannot suspend your own account')
     if target['role']=='owner' and status!='active' and c.execute("SELECT COUNT(*) FROM users WHERE role='owner' AND status='active'").fetchone()[0]<=1: raise ValueError('Cannot suspend the last active owner')
     c.execute('UPDATE users SET status=? WHERE id=?',(status,uid)); c.execute('INSERT INTO admin_audit(actor_user_id,action,target_user_id,details) VALUES(?,?,?,?)',(actor['id'],'USER_STATUS_CHANGED',uid,json.dumps({'from':target['status'],'to':status})))
     row=c.execute('SELECT id,email,role,status FROM users WHERE id=?',(uid,)).fetchone()
    return send(self,200,{'user':dict(row)})
   if p=='/admin/news/sources':
    actor=self.require('admin'); item=create_source(DB,d.get('name'),d.get('homepage_url'),d.get('license_status','unverified'),d.get('notes',''))
    return send(self,201,{'source':item})
   if p=='/admin/news/sources/status':
    actor=self.require('admin'); item=set_source_status(DB,int(d.get('source_id',0)),d.get('active',False),d.get('license_status'))
    return send(self,200,{'source':item})
   if p=='/admin/news/articles':
    actor=self.require('admin'); item=create_article(DB,d,actor['id'])
    return send(self,201,{'article':item,'note':'Draft only; publication requires cleared source license and explicit verification'})
   if p=='/admin/news/articles/moderate':
    actor=self.require('admin'); item=moderate_article(DB,int(d.get('article_id',0)),d.get('status'),actor['id'],bool(d.get('verify_source',False)))
    return send(self,200,{'article':item})
   if p=='/admin/trading/config':
    actor=self.require('owner'); fee=d.get('fee_bps')
    set_fee_bps(DB,fee); return send(self,200,{'fee_bps':fee,'fee_percent':fee/100})
   if p=='/markets/instruments/import':
    self.require()
    symbol=str(d.get('symbol','')).strip().upper()
    exchange_code=str(d.get('exchange_code','')).strip().upper()
    if not symbol or len(symbol)>32:return send(self,400,{'error':'Valid symbol required'})
    try: matches=[x for x in search_catalog(symbol,120) if x['symbol'].upper()==symbol]
    except Exception: matches=[]
    if exchange_code: matches=[x for x in matches if x['exchange_code']==exchange_code]
    if not matches:
     local=[x for x in instruments(DB,symbol,exchange_code,120) if x['symbol'].upper()==symbol]
     if len(local)==1:
      quote_state=refresh_instrument_quote(DB,local[0])
      item=dict(local[0],source='local-starter-catalogue')
      return send(self,200,{'instrument':item,'quote_refresh':quote_state,'note':'Local catalogue item; no provider security-master import was required'})
     if len(local)>1:return send(self,409,{'error':'Symbol exists on multiple exchanges; specify exchange_code','matches':local[:20]})
     return send(self,404,{'error':'No exact provider or local symbol match; verify symbol and exchange'})
    if len(matches)>1:return send(self,409,{'error':'Symbol exists on multiple exchanges; specify exchange_code','matches':matches[:20]})
    imported=upsert_discovered_instruments(DB,matches)
    if not imported:return send(self,400,{'error':'Provider symbol record failed validation'})
    quote_state=refresh_instrument_quote(DB,imported[0])
    return send(self,201,{'instrument':imported[0],'quote_refresh':quote_state,'note':'A provider quote may be unavailable outside the supported entitlement or market session'})
   if p=='/trading/orders':
    u=self.require(); result=submit_order(DB,u['id'],str(d.get('symbol','')),d.get('side'),d.get('quantity'),d.get('order_type','market'),d.get('limit_price'),exchange_code=d.get('exchange_code'))
    return send(self,201,result)
   if p=='/admin/config/capital':
    actor=self.require('owner'); amount=d.get('amount_minor')
    if not isinstance(amount,int) or isinstance(amount,bool) or amount<=0:return send(self,400,{'error':'amount_minor must be positive integer CNY fen'})
    DB.set_default(amount,actor['id']);return send(self,200,{'default_capital_minor':amount,'currency':'CNY','existing_accounts_affected':False})
   if p=='/admin/users/adjust-cash':
    actor=self.require('admin'); amount=d.get('amount_minor'); reason=str(d.get('reason','')).strip()
    if not isinstance(amount,int) or isinstance(amount,bool) or not reason:return send(self,400,{'error':'amount_minor and reason required'})
    if amount>0 and actor['role']!='owner':return send(self,403,{'error':'Only owner may issue positive funding'})
    bal=DB.adjust(int(d.get('user_id',0)),amount,actor['id'],reason);return send(self,200,{'cash_minor':bal,'currency':'CNY'})
   if p=='/trading/orders/cancel':
    u=self.require(); return send(self,200,cancel_order(DB,u['id'],int(d.get('order_id',0))))
   return send(self,404,{'error':'Not found'})
  except PermissionError as e:return send(self,401 if 'Authentication required' in str(e) else 403,{'error':str(e)})
  except ValueError as e:return send(self,400,{'error':str(e)})
  except LookupError as e:return send(self,404,{'error':str(e)})
  except Exception as e:return send(self,400,{'error':str(e)})
def main():
 pw=os.getenv('GSS_OWNER_PASSWORD'); DB.bootstrap_owner(os.getenv('GSS_OWNER_EMAIL'),hash_password(pw) if pw else None)
 host=os.getenv('GSS_HOST','0.0.0.0' if os.getenv('RENDER') else '127.0.0.1');port=int(os.getenv('PORT',os.getenv('GSS_PORT','8080')));print(f'Global Stock Simulator v{VERSION} on http://{host}:{port}')
 ThreadingHTTPServer((host,port),Handler).serve_forever()
if __name__=='__main__':main()
