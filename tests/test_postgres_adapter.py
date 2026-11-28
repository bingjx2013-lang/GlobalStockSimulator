"""Real PostgreSQL integration tests; enabled when GSS_DATABASE_URL is set."""
import os
import unittest
import uuid
import tempfile
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
from concurrent.futures import ThreadPoolExecutor

import psycopg

from gss.database import Database, _PostgresConnection
from gss.marketdata import ingest_demo
from gss.trading import submit_order, cancel_order, portfolio
from gss.news import create_source, set_source_status, create_article, moderate_article
from gss.migrations import migrate
from scripts.migrate_sqlite_to_postgres import migrate_sqlite_to_postgres


class PostgreSQLSQLTranslationTests(unittest.TestCase):
    def test_schema_and_sqlite_dml_translation(self):
        translated, ignored = _PostgresConnection._translate(
            "CREATE TABLE sample(id INTEGER PRIMARY KEY AUTOINCREMENT, value INTEGER)"
        )
        self.assertIn("BIGSERIAL PRIMARY KEY", translated)
        self.assertIn("value BIGINT", translated)
        self.assertFalse(ignored)

        translated, ignored = _PostgresConnection._translate(
            "INSERT OR IGNORE INTO sample(value) VALUES(?)"
        )
        self.assertIn("ON CONFLICT DO NOTHING", translated)
        self.assertIn("%s", translated)
        self.assertTrue(ignored)

    def test_begin_immediate_translation(self):
        translated, _ = _PostgresConnection._translate("BEGIN IMMEDIATE")
        self.assertEqual(translated, "BEGIN")


@unittest.skipUnless(os.getenv("GSS_DATABASE_URL"), "GSS_DATABASE_URL is not configured")
class PostgreSQLStackIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = Database()
        if not cls.db.is_postgres:
            raise RuntimeError("PostgreSQL integration job did not select PostgreSQL")
        versions = migrate(cls.db)
        if len(versions) != 4:
            raise AssertionError('Not all schema migrations were applied')
        cls.user = cls.db.register(
            "pg-test-" + uuid.uuid4().hex + "@example.invalid",
            "integration-test-hash",
        )
        ingest_demo(cls.db)

    def test_account_trading_concurrency_news_and_rollback(self):
        user_id = self.user["id"]
        initial = self.db.account(user_id)["cash_minor"]

        bought = submit_order(self.db, user_id, "000001", "buy", 2, allow_demo=True)
        self.assertEqual(bought["status"], "filled")
        after_first = self.db.account(user_id)["cash_minor"]
        self.assertLess(after_first, initial)

        def buy_one(_):
            return submit_order(self.db, user_id, "000001", "buy", 1, allow_demo=True)

        with ThreadPoolExecutor(max_workers=4) as pool:
            concurrent = list(pool.map(buy_one, range(4)))
        self.assertTrue(all(row["status"] == "filled" for row in concurrent))

        positions = portfolio(self.db, user_id)["positions"]
        held = next(row for row in positions if row["symbol"] == "000001")
        self.assertEqual(held["quantity"], 6)

        resting = submit_order(
            self.db, user_id, "000001", "buy", 1,
            order_type="limit", limit_price="0.01", allow_demo=True,
        )
        self.assertEqual(resting["status"], "open")
        cancelled = cancel_order(self.db, user_id, resting["order_id"])
        self.assertEqual(cancelled["status"], "cancelled")

        cash_before_bad_order = self.db.account(user_id)["cash_minor"]
        with self.assertRaises(ValueError):
            submit_order(self.db, user_id, "000001", "sell", 10_000_000, allow_demo=True)
        self.assertEqual(self.db.account(user_id)["cash_minor"], cash_before_bad_order)

        source = create_source(
            self.db, "PostgreSQL test source", "https://example.invalid/",
            license_status="public_domain",
        )
        set_source_status(self.db, source["id"], True)
        article = create_article(
            self.db,
            {"source_id": source["id"], "title": "Integration test article",
             "canonical_url": "https://example.invalid/" + uuid.uuid4().hex},
            user_id,
        )
        published = moderate_article(self.db, article["id"], "published", user_id, verify_source=True)
        self.assertEqual(published["status"], "published")

    def test_sqlite_data_transfer_into_isolated_postgres_schema(self):
        schema = "gss_migration_" + uuid.uuid4().hex[:12]
        base_url = os.environ["GSS_DATABASE_URL"]
        with psycopg.connect(base_url, autocommit=True) as admin:
            admin.execute(f'CREATE SCHEMA "{schema}"')
        try:
            parts = urlsplit(base_url)
            query = dict(parse_qsl(parts.query, keep_blank_values=True))
            query["options"] = f"-c search_path={schema}"
            isolated_url = urlunsplit((
                parts.scheme, parts.netloc, parts.path,
                urlencode(query), parts.fragment,
            ))
            with tempfile.TemporaryDirectory() as tmp:
                sqlite_path = Path(tmp) / "legacy.sqlite3"
                source = Database(path=str(sqlite_path), database_url='')
                migrate(source)
                email = "transfer-" + uuid.uuid4().hex + "@example.invalid"
                user = source.register(email, "legacy-password-hash")
                ingest_demo(source)
                submit_order(source, user["id"], "000001", "buy", 1, allow_demo=True)
                news_source = create_source(
                    source, "Legacy public source", "https://example.invalid/",
                    license_status="public_domain",
                )
                set_source_status(source, news_source["id"], True)
                article = create_article(
                    source,
                    {"source_id": news_source["id"], "title": "Legacy article",
                     "canonical_url": "https://example.invalid/" + uuid.uuid4().hex},
                    user["id"],
                )
                moderate_article(source, article["id"], "published", user["id"], verify_source=True)

                target = Database(database_url=isolated_url)
                copied = migrate_sqlite_to_postgres(sqlite_path, target)
                self.assertEqual(copied["users"], 1)
                self.assertEqual(target.user(user["id"])["email"], email)
                self.assertEqual(
                    target.account(user["id"])["cash_minor"],
                    source.account(user["id"])["cash_minor"],
                )
                self.assertEqual(len(portfolio(target, user["id"])["positions"]), 1)
                with target.connect() as connection:
                    versions = connection.execute(
                        "SELECT COUNT(*) FROM schema_migrations"
                    ).fetchone()[0]
                    article_count = connection.execute(
                        "SELECT COUNT(*) FROM news_articles WHERE status='published'"
                    ).fetchone()[0]
                self.assertEqual(versions, 4)
                self.assertEqual(article_count, 1)

                next_user = target.register(
                    "after-transfer-" + uuid.uuid4().hex + "@example.invalid",
                    "another-password-hash",
                )
                self.assertGreater(next_user["id"], user["id"])
        finally:
            with psycopg.connect(base_url, autocommit=True) as admin:
                admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')


if __name__ == "__main__":
    unittest.main()
