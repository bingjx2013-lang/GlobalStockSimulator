"""Idempotent schema migrations for account, market, trading and news modules."""
from .marketdata import init_market_db
from .trading import init_trading
from .news import init_news

MIGRATIONS = (
    ("0001_core_accounts", None),  # Core tables are initialized by Database.
    ("0002_global_market_data", init_market_db),
    ("0003_paper_trading", init_trading),
    ("0004_news_center", init_news),
)


def migrate(db):
    """Apply unapplied schema steps and record each completed version."""
    with db.connect() as connection:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations("
            "version TEXT PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
        )

    for version, apply in MIGRATIONS:
        with db.connect() as connection:
            row = connection.execute(
                "SELECT version FROM schema_migrations WHERE version=?", (version,)
            ).fetchone()
        if row:
            continue
        if apply is not None:
            apply(db)
        with db.connect() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO schema_migrations(version) VALUES(?)", (version,)
            )

    with db.connect() as connection:
        return [row["version"] for row in connection.execute(
            "SELECT version FROM schema_migrations ORDER BY version"
        )]
