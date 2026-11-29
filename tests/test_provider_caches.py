import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gss.database import Database
from gss.marketdata import init_market_db, instruments
from gss import providers


class ProviderCacheTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Database(str(Path(self.temp.name) / "providers.sqlite3"))
        init_market_db(self.db)
        providers._CANDLE_CACHE.clear()
        providers._ONE_QUOTE_CACHE.clear()
        providers._USAGE_CACHE.update({"at": 0.0, "value": None})

    def tearDown(self):
        self.temp.cleanup()

    def test_candles_are_cached_by_symbol_exchange_and_interval(self):
        rows = [{"time": "2026-11-28T10:00:00+00:00", "close": 100.0, "source": "twelve-data", "data_status": "delayed"}]
        with patch.object(providers.twelvedata, "configured", return_value=True), patch.object(providers.twelvedata, "candles", return_value=rows) as source:
            first = providers.yahoo_candles("AAPL", "XNAS", "1m")
            second = providers.yahoo_candles("AAPL", "XNAS", "1m")
        self.assertEqual(first, rows)
        self.assertEqual(second, rows)
        source.assert_called_once_with("AAPL", "XNAS", "1m")

    def test_single_instrument_quote_refresh_has_cooldown(self):
        instrument = next(x for x in instruments(self.db, limit=100) if x["symbol"] == "AAPL")
        quote = {
            "price": 100.0, "bid": 99.9, "ask": 100.1, "volume": 1000.0,
            "change_pct": 1.0, "currency": "USD", "data_status": "delayed",
            "source": "twelve-data", "observed_at": "2026-11-28T10:00:00+00:00",
        }
        with patch.object(providers, "_fetch_one", return_value=(instrument, quote, None)) as fetch:
            first = providers.refresh_instrument_quote(self.db, instrument)
            second = providers.refresh_instrument_quote(self.db, instrument)
        self.assertEqual(first["status"], "ok")
        self.assertEqual(second["status"], "ok")
        fetch.assert_called_once()
        with self.db.connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM market_quotes WHERE instrument_id=?", (instrument["id"],)).fetchone()[0]
        self.assertEqual(count, 1)

    def test_usage_endpoint_is_cached_for_ten_minutes(self):
        sample = {"configured": True, "plan": "Basic", "daily_limit": 800}
        with patch.object(providers.twelvedata, "api_usage", return_value=sample) as usage:
            first = providers.provider_usage()
            second = providers.provider_usage()
        self.assertEqual(first, sample)
        self.assertEqual(second, sample)
        usage.assert_called_once()

    def test_yahoo_fallback_runs_when_twelve_data_candles_fail(self):
        payload=b'{"chart":{"result":[{"timestamp":[1700000000],"indicators":{"quote":[{"open":[95],"high":[101],"low":[94],"close":[100],"volume":[123]}]}}],"error":null}}'
        with patch.object(providers.twelvedata, "configured", return_value=True), patch.object(providers.twelvedata, "candles", side_effect=ValueError("provider unavailable")), patch.object(providers, "_get", return_value=payload) as yahoo:
            rows = providers.yahoo_candles("AAPL", "XNAS", "1d")
        self.assertEqual(rows[0]["source"], "yahoo-finance-chart")
        self.assertEqual(rows[0]["data_status"], "delayed")
        yahoo.assert_called_once()


if __name__ == "__main__":
    unittest.main()
