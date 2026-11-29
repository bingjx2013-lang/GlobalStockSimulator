import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gss.database import Database
from gss.marketdata import init_market_db
from gss import providers


class ProviderBudgetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Database(str(Path(self.temp.name) / "quotes.sqlite3"))
        init_market_db(self.db)
        providers._TWELVE_DATA_CURSOR = 0
        providers._LAST_QUOTES_REFRESH = 0.0

    def tearDown(self):
        self.temp.cleanup()

    @patch.dict(os.environ, {
        "GSS_TWELVE_DATA_API_KEY": "test-key",
        "GSS_TWELVE_DATA_POLL_SECONDS": "2400",
        "GSS_TWELVE_DATA_MAX_QUOTES_PER_REFRESH": "2",
    })
    def test_quote_refresh_rotates_through_universe_in_bounded_batches(self):
        calls = []

        def fake_fetch(row):
            calls.append(row["symbol"])
            item = {
                "price": 100.0, "bid": None, "ask": None, "volume": 10.0,
                "change_pct": 1.0, "currency": row["currency"],
                "data_status": "delayed", "source": "twelve-data",
                "observed_at": "2026-11-28T10:00:00+00:00",
            }
            return row, item, None

        with patch.object(providers, "_fetch_one", side_effect=fake_fetch):
            first = providers.refresh_quotes(self.db, force=True)
            first_symbols = set(calls)
            self.assertEqual(first["requested_instruments"], 2)
            self.assertEqual(first["skipped_this_cycle"], 14)
            self.assertEqual(first["poll_interval_seconds"], 2400)
            second = providers.refresh_quotes(self.db, force=True)

        self.assertEqual(second["requested_instruments"], 2)
        self.assertEqual(len(calls), 4)
        self.assertEqual(len(first_symbols), 2)
        self.assertTrue(first_symbols.isdisjoint(set(calls[2:])))
        with self.db.connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM market_quotes WHERE source='twelve-data'").fetchone()[0]
        self.assertEqual(count, 4)


if __name__ == "__main__":
    unittest.main()
