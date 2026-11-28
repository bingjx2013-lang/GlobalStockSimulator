"""News and issuer-disclosure center. Stores source attribution; does not scrape or invent news."""
from urllib.parse import urlparse

SCHEMA = '''
CREATE TABLE IF NOT EXISTS news_sources (
 id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, homepage_url TEXT NOT NULL,
 license_status TEXT NOT NULL DEFAULT 'unverified' CHECK(license_status IN ('unverified','licensed','public_domain','restricted')),
 active INTEGER NOT NULL DEFAULT 0, notes TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS news_articles (
 id INTEGER PRIMARY KEY AUTOINCREMENT, source_id INTEGER REFERENCES news_sources(id),
 title TEXT NOT NULL, summary TEXT NOT NULL DEFAULT '', body TEXT NOT NULL DEFAULT '',
 canonical_url TEXT NOT NULL UNIQUE, category TEXT NOT NULL DEFAULT 'market_news',
 article_type TEXT NOT NULL DEFAULT 'news' CHECK(article_type IN ('news','company_announcement','earnings','macro','analysis')),
 symbol TEXT NOT NULL DEFAULT '', exchange_code TEXT NOT NULL DEFAULT '',
 published_at TEXT, retrieved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','published','rejected','archived')),
 source_verification TEXT NOT NULL DEFAULT 'unverified' CHECK(source_verification IN ('unverified','verified')),
 created_by INTEGER REFERENCES users(id), reviewed_by INTEGER REFERENCES users(id), reviewed_at TEXT,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_news_published ON news_articles(status,published_at DESC,id DESC);
CREATE INDEX IF NOT EXISTS idx_news_symbol ON news_articles(symbol,status,published_at DESC);
'''

def init_news(db):
    with db.connect() as c: c.executescript(SCHEMA)

def _valid_url(url):
    p=urlparse(url)
    if p.scheme not in ('http','https') or not p.netloc: raise ValueError('A valid http(s) source URL is required')
    return url

def create_source(db, name, homepage_url, license_status='unverified', notes=''):
    name=str(name).strip(); homepage_url=_valid_url(str(homepage_url).strip())
    if not name or len(name)>160: raise ValueError('Source name is required (max 160 chars)')
    if license_status not in ('unverified','licensed','public_domain','restricted'): raise ValueError('Invalid license_status')
    with db.connect() as c:
        cur=c.execute('INSERT INTO news_sources(name,homepage_url,license_status,notes) VALUES(?,?,?,?)',(name,homepage_url,license_status,str(notes)[:2000]))
        return dict(c.execute('SELECT * FROM news_sources WHERE id=?',(cur.lastrowid,)).fetchone())

def list_sources(db, active_only=False):
    with db.connect() as c:
        q='SELECT * FROM news_sources'+(' WHERE active=1' if active_only else '')+' ORDER BY name'
        return [dict(r) for r in c.execute(q)]

def set_source_status(db, source_id, active, license_status=None):
    if license_status is not None and license_status not in ('unverified','licensed','public_domain','restricted'): raise ValueError('Invalid license_status')
    with db.connect() as c:
        row=c.execute('SELECT id FROM news_sources WHERE id=?',(source_id,)).fetchone()
        if not row: raise LookupError('News source not found')
        if license_status is None: c.execute('UPDATE news_sources SET active=? WHERE id=?',(int(bool(active)),source_id))
        else: c.execute('UPDATE news_sources SET active=?,license_status=? WHERE id=?',(int(bool(active)),license_status,source_id))
        return dict(c.execute('SELECT * FROM news_sources WHERE id=?',(source_id,)).fetchone())

def create_article(db, data, actor_id):
    title=str(data.get('title','')).strip(); url=_valid_url(str(data.get('canonical_url','')).strip())
    if not title or len(title)>300: raise ValueError('Title is required (max 300 chars)')
    category=str(data.get('category','market_news')).strip()[:80]
    article_type=str(data.get('article_type','news'))
    if article_type not in ('news','company_announcement','earnings','macro','analysis'): raise ValueError('Invalid article_type')
    source_id=data.get('source_id')
    if source_id is not None:
        with db.connect() as c:
            src=c.execute('SELECT * FROM news_sources WHERE id=?',(int(source_id),)).fetchone()
            if not src: raise LookupError('News source not found')
            # New records from disabled or unlicensed sources remain draft and unverified.
    symbol=str(data.get('symbol','')).strip().upper()[:32]
    exchange=str(data.get('exchange_code','')).strip().upper()[:16]
    with db.connect() as c:
        cur=c.execute('''INSERT INTO news_articles(source_id,title,summary,body,canonical_url,category,article_type,symbol,exchange_code,published_at,created_by)
        VALUES(?,?,?,?,?,?,?,?,?,?,?)''',(source_id,title,str(data.get('summary',''))[:2000],str(data.get('body',''))[:50000],url,category,article_type,symbol,exchange,data.get('published_at'),actor_id))
        return dict(c.execute('SELECT * FROM news_articles WHERE id=?',(cur.lastrowid,)).fetchone())

def moderate_article(db, article_id, status, reviewer_id, verify_source=False):
    if status not in ('published','rejected','archived','draft'): raise ValueError('Invalid article status')
    with db.connect() as c:
        row=c.execute('SELECT * FROM news_articles WHERE id=?',(article_id,)).fetchone()
        if not row: raise LookupError('Article not found')
        if status=='published':
            if not row['source_id']: raise ValueError('Cannot publish without an attributed source')
            src=c.execute('SELECT * FROM news_sources WHERE id=?',(row['source_id'],)).fetchone()
            if not src or not src['active']: raise ValueError('Source must be active before publication')
            if src['license_status'] not in ('licensed','public_domain'): raise ValueError('Source license is not cleared; publication blocked')
            if not verify_source: raise ValueError('Explicit source verification is required')
        c.execute('UPDATE news_articles SET status=?,source_verification=?,reviewed_by=?,reviewed_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP WHERE id=?',(status,'verified' if verify_source else 'unverified',reviewer_id,article_id))
        return dict(c.execute('SELECT * FROM news_articles WHERE id=?',(article_id,)).fetchone())

def get_articles(db, status='published', symbol=None, category=None, article_type=None, q=None, limit=50, include_source=False):
    limit=max(1,min(int(limit),100)); clauses=['a.status=?']; args=[status]
    for col,val in [('symbol',symbol),('category',category),('article_type',article_type)]:
        if val: clauses.append('a.'+col+'=?'); args.append(str(val).upper() if col=='symbol' else str(val))
    if q:
        clauses.append('(a.title LIKE ? OR a.summary LIKE ?)'); args.extend(['%'+str(q)[:100]+'%','%'+str(q)[:100]+'%'])
    sql='SELECT a.*'+(',s.name AS source_name,s.homepage_url AS source_homepage,s.license_status AS source_license' if include_source else '')+' FROM news_articles a LEFT JOIN news_sources s ON s.id=a.source_id WHERE '+' AND '.join(clauses)+' ORDER BY COALESCE(a.published_at,a.created_at) DESC,a.id DESC LIMIT ?'
    args.append(limit)
    with db.connect() as c: return [dict(r) for r in c.execute(sql,args)]

def get_article(db, article_id, include_unpublished=False):
    with db.connect() as c:
        where='' if include_unpublished else " AND a.status='published'"
        r=c.execute('SELECT a.*,s.name AS source_name,s.homepage_url AS source_homepage,s.license_status AS source_license FROM news_articles a LEFT JOIN news_sources s ON s.id=a.source_id WHERE a.id=?'+where,(article_id,)).fetchone()
        return dict(r) if r else None
