"""One-time, fail-closed transfer from an existing SQLite database to an empty PostgreSQL database."""
import argparse
import os
import sqlite3
from pathlib import Path

from gss.database import Database
from gss.marketdata import SCHEMA as MARKET_SCHEMA
from gss.trading import TRADING_SCHEMA
from gss.news import SCHEMA as NEWS_SCHEMA
from gss.migrations import MIGRATIONS

TABLES = (
    "users", "settings", "virtual_accounts", "ledger", "admin_audit",
    "exchanges", "instruments", "market_quotes", "market_candles", "fx_rates",
    "data_sources", "trading_settings", "positions", "orders", "trades",
    "news_sources", "news_articles",
)
SEEDED_TABLES = {"settings", "trading_settings"}
SERIAL_TABLES = {
    "users", "virtual_accounts", "ledger", "admin_audit", "instruments",
    "market_quotes", "market_candles", "fx_rates", "data_sources", "positions",
    "orders", "trades", "news_sources", "news_articles",
}


def migrate_sqlite_to_postgres(sqlite_path, target):
    """Copy all known rows and IDs into a fresh PostgreSQL schema.

    The target may contain only the default settings/trading-settings seed rows
    created during adapter initialization. Any other existing data aborts the
    operation; this command never merges into a live database.
    """
    if not target.is_postgres:
        raise RuntimeError("Target Database must use GSS_DATABASE_URL (PostgreSQL)")
    source_path = Path(sqlite_path)
    if not source_path.is_file():
        raise FileNotFoundError(str(source_path))

    with sqlite3.connect(str(source_path)) as source:
        source.row_factory = sqlite3.Row
        available = {
            row["name"] for row in source.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        known_source_tables = set(TABLES).intersection(available)
        if "users" not in known_source_tables:
            raise RuntimeError("Source SQLite database has no users table")

        # Build the destination schema without adding market catalogue fixtures.
        with target.connect() as destination:
            destination.executescript(MARKET_SCHEMA)
            destination.executescript(TRADING_SCHEMA)
            destination.executescript(NEWS_SCHEMA)
            destination.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations("
                "version TEXT PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
            )

        with target.connect() as destination:
            for table in TABLES:
                if table not in known_source_tables or table in SEEDED_TABLES:
                    continue
                count = destination.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                if count:
                    raise RuntimeError(
                        f"Target table '{table}' is not empty; refusing to merge or overwrite data"
                    )
            migration_count = destination.execute(
                "SELECT COUNT(*) FROM schema_migrations"
            ).fetchone()[0]
            if migration_count:
                raise RuntimeError("Target already has schema migration history; use a fresh database")

        copied = {}
        for table in TABLES:
            if table not in known_source_tables:
                copied[table] = 0
                continue
            columns = [row["name"] for row in source.execute(f"PRAGMA table_info({table})")]
            if not columns:
                copied[table] = 0
                continue
            column_sql = ",".join(columns)
            placeholders = ",".join("?" for _ in columns)
            if table == "settings":
                suffix = " ON CONFLICT(key) DO UPDATE SET value=excluded.value,updated_by=excluded.updated_by,updated_at=excluded.updated_at"
            elif table == "trading_settings":
                suffix = " ON CONFLICT(key) DO UPDATE SET value=excluded.value"
            else:
                suffix = ""
            insert_sql = f"INSERT INTO {table}({column_sql}) VALUES({placeholders}){suffix}"
            order_sql = " ORDER BY id" if "id" in columns else ""
            cursor = source.execute(f"SELECT * FROM {table}{order_sql}")
            copied[table] = 0
            while True:
                batch = cursor.fetchmany(500)
                if not batch:
                    break
                values = [tuple(row[column] for column in columns) for row in batch]
                with target.connect() as destination:
                    destination.executemany(insert_sql, values)
                copied[table] += len(values)

        with target.connect() as destination:
            for table in SERIAL_TABLES.intersection(known_source_tables):
                destination.execute(
                    "SELECT setval(pg_get_serial_sequence(%s, 'id'), "
                    f"COALESCE((SELECT MAX(id) FROM {table}), 1), "
                    f"EXISTS(SELECT 1 FROM {table}))",
                    (table,),
                )
            for version, _apply in MIGRATIONS:
                destination.execute(
                    "INSERT OR IGNORE INTO schema_migrations(version) VALUES(?)",
                    (version,),
                )

        # Count validation after commit. Settings tables may include the adapter's
        # defaults when the source version did not yet contain those keys.
        for table, expected in copied.items():
            if table not in known_source_tables:
                continue
            with target.connect() as destination:
                actual = destination.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            if table in SEEDED_TABLES:
                if actual < expected:
                    raise RuntimeError(f"Post-copy count mismatch for {table}: {expected} -> {actual}")
            elif actual != expected:
                raise RuntimeError(f"Post-copy count mismatch for {table}: {expected} -> {actual}")

    return copied


def main():
    parser = argparse.ArgumentParser(
        description="Transfer a SQLite Global Stock Simulator database into an empty PostgreSQL target."
    )
    parser.add_argument("sqlite_path", help="Path to the source SQLite database file")
    args = parser.parse_args()
    if not os.getenv("GSS_DATABASE_URL"):
        parser.error("GSS_DATABASE_URL must point to the empty PostgreSQL target")
    target = Database()
    counts = migrate_sqlite_to_postgres(args.sqlite_path, target)
    print("SQLite to PostgreSQL transfer completed.")
    for table, count in counts.items():
        if count:
            print(f"{table}: {count} rows")


if __name__ == "__main__":
    main()
