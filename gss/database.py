"""SQLite + PostgreSQL database adapter for Global Stock Simulator."""
import os
import re
import sqlite3
from pathlib import Path
from contextlib import contextmanager


class _CompatRow(dict):
    """Mapping row that also supports SQLite's numeric indexing convention."""
    def __getitem__(self, key):
        if isinstance(key, int):
            try:
                return list(self.values())[key]
            except IndexError:
                raise IndexError(key) from None
        return super().__getitem__(key)


class _PostgresCursor:
    def __init__(self, cursor, lastrowid=None):
        self._cursor = cursor
        self.lastrowid = lastrowid

    @property
    def rowcount(self):
        return self._cursor.rowcount

    @property
    def description(self):
        return self._cursor.description

    def fetchone(self):
        row = self._cursor.fetchone()
        return _CompatRow(row) if row is not None else None

    def fetchall(self):
        return [_CompatRow(row) for row in self._cursor.fetchall()]

    def __iter__(self):
        for row in self._cursor:
            yield _CompatRow(row)


class _PostgresConnection:
    _ID_TABLES = {"users", "virtual_accounts", "orders", "news_sources", "news_articles"}

    def __init__(self, connection):
        self._connection = connection

    @staticmethod
    def _translate(sql):
        statement = sql.strip()
        if not statement:
            return None
        if statement.upper().startswith("PRAGMA "):
            return None
        statement = re.sub(r"^BEGIN\s+IMMEDIATE\b", "BEGIN", statement, flags=re.I)
        statement = re.sub(r"INTEGER\s+PRIMARY\s+KEY\s+AUTOINCREMENT", "BIGSERIAL PRIMARY KEY", statement, flags=re.I)
        statement = re.sub(r"\bINTEGER\b", "BIGINT", statement, flags=re.I)
        statement = re.sub(r"\s+COLLATE\s+NOCASE\b", "", statement, flags=re.I)
        statement = re.sub(r"DEFAULT\s*\(\s*strftime\([^)]*\)\s*\)", "DEFAULT CURRENT_TIMESTAMP", statement, flags=re.I)
        ignored_insert = bool(re.match(r"INSERT\s+OR\s+IGNORE\s+INTO\b", statement, flags=re.I))
        if ignored_insert:
            statement = re.sub(r"^INSERT\s+OR\s+IGNORE\s+INTO", "INSERT INTO", statement, flags=re.I)
            statement = statement.rstrip(";") + " ON CONFLICT DO NOTHING"
        statement = statement.replace("?", "%s")
        return statement, ignored_insert

    def execute(self, sql, params=()):
        translated = self._translate(sql)
        if translated is None:
            return _PostgresCursor(self._connection.cursor())
        statement, ignored_insert = translated
        match = re.match(r"INSERT\s+INTO\s+([a-z_][a-z0-9_]*)", statement, flags=re.I)
        returns_id = bool(match and match.group(1).lower() in self._ID_TABLES and not ignored_insert and " RETURNING " not in statement.upper())
        if returns_id:
            statement = statement.rstrip(";") + " RETURNING id"
        cursor = self._connection.cursor()
        cursor.execute(statement, tuple(params or ()))
        lastrowid = None
        if returns_id:
            row = cursor.fetchone()
            if row:
                lastrowid = next(iter(row.values()))
        return _PostgresCursor(cursor, lastrowid)

    def executemany(self, sql, seq_of_params):
        translated = self._translate(sql)
        if translated is None:
            return _PostgresCursor(self._connection.cursor())
        statement, _ = translated
        cursor = self._connection.cursor()
        cursor.executemany(statement, seq_of_params)
        return _PostgresCursor(cursor)

    def executescript(self, script):
        # Project schema strings contain ordinary DDL/DML statements, not procedural blocks.
        for statement in script.split(";"):
            if statement.strip():
                self.execute(statement)


class Database:
    def __init__(self, path=None, database_url=None):
        raw_database_url = os.getenv("GSS_DATABASE_URL", "") if database_url is None else database_url
        self.database_url = str(raw_database_url).strip()
        self.is_postgres = bool(self.database_url)
        if self.is_postgres:
            try:
                import psycopg
                from psycopg.rows import dict_row
            except ImportError as exc:
                raise RuntimeError("GSS_DATABASE_URL is set but psycopg v3 is not installed; install requirements.txt") from exc
            self._psycopg = psycopg
            self._dict_row = dict_row
            self.path = None
            with self.connect() as connection:
                connection.executescript(SCHEMA)
                connection.execute(
                    "INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)",
                    ("default_capital_minor", os.getenv("GSS_DEFAULT_CAPITAL_MINOR", "100000000")),
                )
        else:
            self.path = path or os.getenv("GSS_DB", "data/gss.sqlite3")
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
            with self.connect() as connection:
                connection.executescript(SCHEMA)
                connection.execute(
                    "INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)",
                    ("default_capital_minor", os.getenv("GSS_DEFAULT_CAPITAL_MINOR", "100000000")),
                )

    @contextmanager
    def connect(self):
        if self.is_postgres:
            connection = self._psycopg.connect(self.database_url, row_factory=self._dict_row)
            adapter = _PostgresConnection(connection)
            try:
                yield adapter
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                connection.close()
            return

        connection = sqlite3.connect(self.path, timeout=20)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _create_account(self, connection, user_id, actor, reason):
        capital = int(connection.execute(
            "SELECT value FROM settings WHERE key='default_capital_minor'"
        ).fetchone()[0])
        cursor = connection.execute(
            "INSERT INTO virtual_accounts(user_id,currency,cash_minor) VALUES(?,'CNY',?)",
            (user_id, capital),
        )
        connection.execute(
            "INSERT INTO ledger(account_id,event_type,amount_minor,currency,balance_after_minor,actor_user_id,reason) "
            "VALUES(?,'INITIAL_FUNDING',?,'CNY',?,?,?)",
            (cursor.lastrowid, capital, capital, actor, reason),
        )

    def bootstrap_owner(self, email, password_hash):
        if not email or not password_hash:
            return
        with self.connect() as connection:
            if connection.execute("SELECT COUNT(*) FROM users WHERE role='owner'").fetchone()[0] == 0:
                cursor = connection.execute(
                    "INSERT INTO users(email,password_hash,role) VALUES(?,?,'owner')",
                    (email.lower(), password_hash),
                )
                self._create_account(connection, cursor.lastrowid, None, "Bootstrap owner initial funding")

    def register(self, email, password_hash):
        with self.connect() as connection:
            cursor = connection.execute(
                "INSERT INTO users(email,password_hash,role) VALUES(?,?,'user')",
                (email.lower(), password_hash),
            )
            self._create_account(connection, cursor.lastrowid, None, "New user default virtual capital")
            row = connection.execute(
                "SELECT id,email,role,status,created_at FROM users WHERE id=?",
                (cursor.lastrowid,),
            ).fetchone()
            return dict(row)

    def user(self, user_id):
        with self.connect() as connection:
            row = connection.execute(
                "SELECT id,email,role,status,created_at FROM users WHERE id=?", (user_id,)
            ).fetchone()
            return dict(row) if row else None

    def by_email(self, email):
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM users WHERE LOWER(email)=LOWER(?)", (email,)
            ).fetchone()
            return dict(row) if row else None

    def account(self, user_id):
        with self.connect() as connection:
            row = connection.execute(
                "SELECT id,user_id,currency,cash_minor,created_at FROM virtual_accounts WHERE user_id=?",
                (user_id,),
            ).fetchone()
            return dict(row) if row else None

    def ledger(self, user_id):
        with self.connect() as connection:
            return [dict(row) for row in connection.execute(
                "SELECT l.* FROM ledger l JOIN virtual_accounts a ON a.id=l.account_id "
                "WHERE a.user_id=? ORDER BY l.id DESC LIMIT 100", (user_id,)
            )]

    def default_capital(self):
        with self.connect() as connection:
            return int(connection.execute(
                "SELECT value FROM settings WHERE key='default_capital_minor'"
            ).fetchone()[0])

    def set_default(self, amount, actor):
        with self.connect() as connection:
            connection.execute(
                "INSERT INTO settings(key,value,updated_by) VALUES(?,?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value,updated_by=excluded.updated_by,updated_at=CURRENT_TIMESTAMP",
                ( "default_capital_minor", str(amount), actor),
            )

    def adjust(self, user_id, amount, actor, reason):
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            query = "SELECT * FROM virtual_accounts WHERE user_id=?"
            if self.is_postgres:
                query += " FOR UPDATE"
            account = connection.execute(query, (user_id,)).fetchone()
            if not account:
                raise LookupError("Account not found")
            balance = account["cash_minor"] + amount
            if balance < 0:
                raise ValueError("Adjustment would make balance negative")
            connection.execute("UPDATE virtual_accounts SET cash_minor=? WHERE id=?", (balance, account["id"]))
            connection.execute(
                "INSERT INTO ledger(account_id,event_type,amount_minor,currency,balance_after_minor,actor_user_id,reason) "
                "VALUES(?,'ADMIN_ADJUSTMENT',?,'CNY',?,?,?)",
                (account["id"], amount, balance, actor, reason),
            )
            return balance


SCHEMA = '''
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT,email TEXT NOT NULL UNIQUE COLLATE NOCASE,password_hash TEXT NOT NULL,role TEXT NOT NULL CHECK(role IN ('owner','super_admin','admin','user')),status TEXT NOT NULL DEFAULT 'active',created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL,updated_by INTEGER REFERENCES users(id),updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS virtual_accounts(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER NOT NULL UNIQUE REFERENCES users(id),currency TEXT NOT NULL DEFAULT 'CNY',cash_minor INTEGER NOT NULL CHECK(cash_minor>=0),created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS ledger(id INTEGER PRIMARY KEY AUTOINCREMENT,account_id INTEGER NOT NULL REFERENCES virtual_accounts(id),event_type TEXT NOT NULL,amount_minor INTEGER NOT NULL,currency TEXT NOT NULL,balance_after_minor INTEGER NOT NULL,actor_user_id INTEGER REFERENCES users(id),reason TEXT NOT NULL,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS idx_ledger_account ON ledger(account_id,id);
CREATE TABLE IF NOT EXISTS admin_audit(id INTEGER PRIMARY KEY AUTOINCREMENT,actor_user_id INTEGER REFERENCES users(id),action TEXT NOT NULL,target_user_id INTEGER REFERENCES users(id),details TEXT NOT NULL DEFAULT '{}',created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS idx_admin_audit_time ON admin_audit(id DESC);
CREATE TABLE IF NOT EXISTS web_sessions(token_hash TEXT PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,expires_at BIGINT NOT NULL,created_at BIGINT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_web_sessions_expiry ON web_sessions(expires_at);
'''
