"""Real PostgreSQL integration tests; enabled when GSS_DATABASE_URL is set."""
import os
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor

from gss.database import Database, _PostgresConnection
from gss.marketdata import init_market_db, ingest_demo
from gss.trading import init_trading, submit_order, cancel_order, portfolio
from gss.news import init_news, create_source, set_source_status, create_article, moderate_article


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
        init_market_db(cls.db)
        init_trading(cls.db)
        init_news(cls.db)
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


if __name__ == "__main__":
    unittest.main()
