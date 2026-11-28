import os, sqlite3
from pathlib import Path
from contextlib import contextmanager
SCHEMA='''
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT,email TEXT NOT NULL UNIQUE COLLATE NOCASE,password_hash TEXT NOT NULL,role TEXT NOT NULL CHECK(role IN ('owner','super_admin','admin','user')),status TEXT NOT NULL DEFAULT 'active',created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL,updated_by INTEGER REFERENCES users(id),updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS virtual_accounts(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER NOT NULL UNIQUE REFERENCES users(id),currency TEXT NOT NULL DEFAULT 'CNY',cash_minor INTEGER NOT NULL CHECK(cash_minor>=0),created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS ledger(id INTEGER PRIMARY KEY AUTOINCREMENT,account_id INTEGER NOT NULL REFERENCES virtual_accounts(id),event_type TEXT NOT NULL,amount_minor INTEGER NOT NULL,currency TEXT NOT NULL,balance_after_minor INTEGER NOT NULL,actor_user_id INTEGER REFERENCES users(id),reason TEXT NOT NULL,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS idx_ledger_account ON ledger(account_id,id);
CREATE TABLE IF NOT EXISTS admin_audit(id INTEGER PRIMARY KEY AUTOINCREMENT,actor_user_id INTEGER REFERENCES users(id),action TEXT NOT NULL,target_user_id INTEGER REFERENCES users(id),details TEXT NOT NULL DEFAULT '{}',created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS idx_admin_audit_time ON admin_audit(id DESC);
'''
class Database:
 def __init__(self,path=None):
  self.path=path or os.getenv('GSS_DB','data/gss.sqlite3'); Path(self.path).parent.mkdir(parents=True,exist_ok=True)
  with self.connect() as c:
   c.executescript(SCHEMA); c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('default_capital_minor',?)",(os.getenv('GSS_DEFAULT_CAPITAL_MINOR','100000000'),))
 @contextmanager
 def connect(self):
  c=sqlite3.connect(self.path,timeout=20); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON')
  try:
   yield c; c.commit()
  except Exception:
   c.rollback(); raise
  finally:
   c.close()
 def _create_account(self,c,uid,actor,reason):
  cap=int(c.execute("SELECT value FROM settings WHERE key='default_capital_minor'").fetchone()[0]); cur=c.execute("INSERT INTO virtual_accounts(user_id,currency,cash_minor) VALUES(?,'CNY',?)",(uid,cap))
  c.execute("INSERT INTO ledger(account_id,event_type,amount_minor,currency,balance_after_minor,actor_user_id,reason) VALUES(?,'INITIAL_FUNDING',?,'CNY',?,?,?)",(cur.lastrowid,cap,cap,actor,reason))
 def bootstrap_owner(self,email,pwhash):
  if not email or not pwhash:return
  with self.connect() as c:
   if c.execute("SELECT COUNT(*) FROM users WHERE role='owner'").fetchone()[0]==0:
    cur=c.execute("INSERT INTO users(email,password_hash,role) VALUES(?,?,'owner')",(email.lower(),pwhash)); self._create_account(c,cur.lastrowid,None,'Bootstrap owner initial funding')
 def register(self,email,pwhash):
  with self.connect() as c:
   cur=c.execute("INSERT INTO users(email,password_hash,role) VALUES(?,?,'user')",(email.lower(),pwhash)); self._create_account(c,cur.lastrowid,None,'New user default virtual capital')
   row=c.execute('SELECT id,email,role,status,created_at FROM users WHERE id=?',(cur.lastrowid,)).fetchone(); return dict(row)
 def user(self,uid):
  with self.connect() as c:
   r=c.execute('SELECT id,email,role,status,created_at FROM users WHERE id=?',(uid,)).fetchone(); return dict(r) if r else None
 def by_email(self,email):
  with self.connect() as c:
   r=c.execute('SELECT * FROM users WHERE email=? COLLATE NOCASE',(email,)).fetchone(); return dict(r) if r else None
 def account(self,uid):
  with self.connect() as c:
   r=c.execute('SELECT id,user_id,currency,cash_minor,created_at FROM virtual_accounts WHERE user_id=?',(uid,)).fetchone(); return dict(r) if r else None
 def ledger(self,uid):
  with self.connect() as c:return [dict(r) for r in c.execute('SELECT l.* FROM ledger l JOIN virtual_accounts a ON a.id=l.account_id WHERE a.user_id=? ORDER BY l.id DESC LIMIT 100',(uid,))]
 def default_capital(self):
  with self.connect() as c:return int(c.execute("SELECT value FROM settings WHERE key='default_capital_minor'").fetchone()[0])
 def set_default(self,amount,actor):
  with self.connect() as c:c.execute("INSERT INTO settings(key,value,updated_by) VALUES('default_capital_minor',?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value,updated_by=excluded.updated_by,updated_at=CURRENT_TIMESTAMP",(str(amount),actor))
 def adjust(self,uid,amount,actor,reason):
  with self.connect() as c:
   c.execute('BEGIN IMMEDIATE'); a=c.execute('SELECT * FROM virtual_accounts WHERE user_id=?',(uid,)).fetchone()
   if not a:raise LookupError('Account not found')
   bal=a['cash_minor']+amount
   if bal<0:raise ValueError('Adjustment would make balance negative')
   c.execute('UPDATE virtual_accounts SET cash_minor=? WHERE id=?',(bal,a['id']))
   c.execute("INSERT INTO ledger(account_id,event_type,amount_minor,currency,balance_after_minor,actor_user_id,reason) VALUES(?,'ADMIN_ADJUSTMENT',?,'CNY',?,?,?)",(a['id'],amount,bal,actor,reason)); return bal
