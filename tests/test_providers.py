import unittest
from unittest.mock import patch
from gss import providers

class ProviderParsingTests(unittest.TestCase):
    @patch("gss.providers._get", return_value=b'v_sh600519="1~Moutai~600519~1500.00~1490.00~1495.00~12345~0";')
    def test_tencent_quote_is_marked_unverified(self, _):
        item=providers._quote_tencent({"symbol":"600519","exchange_code":"XSHG","currency":"CNY"})
        self.assertEqual(item["data_status"],"unverified")
        self.assertEqual(item["source"],"tencent-public-qt")
        self.assertEqual(item["price"],1500.0)

    @patch("gss.providers._get", return_value=b'{"chart":{"result":[{"meta":{"regularMarketPrice":100,"regularMarketTime":1700000000,"currency":"USD","chartPreviousClose":95},"timestamp":[1700000000],"indicators":{"quote":[{"open":[95],"high":[101],"low":[94],"close":[100],"volume":[123]}]}}],"error":null}}')
    def test_yahoo_candles_mark_delayed(self, mocked_get):
        rows=providers.yahoo_candles("AAPL","XNAS","1d")
        self.assertEqual(rows[0]["data_status"],"delayed")
        self.assertEqual(rows[0]["close"],100)
        self.assertIn("range=1mo&interval=1d", mocked_get.call_args.args[0])

    @patch("gss.providers._get", return_value=b'{"chart":{"result":[{"timestamp":[1700000000],"indicators":{"quote":[{"open":[95],"high":[101],"low":[94],"close":[100],"volume":[123]}]}}],"error":null}}')
    def test_yahoo_intraday_intervals_are_not_substituted(self, mocked_get):
        providers.yahoo_candles("AAPL","XNAS","1m")
        self.assertIn("range=1d&interval=1m", mocked_get.call_args.args[0])
        providers.yahoo_candles("AAPL","XNAS","5m")
        self.assertIn("range=5d&interval=5m", mocked_get.call_args.args[0])

    @patch("gss.providers._get", side_effect=OSError("feed unavailable"))
    def test_empty_rss_result_is_cached_to_avoid_retry_storm(self, mocked_get):
        with patch.object(providers, "_NEWS_CACHE", {"at": 0.0, "items": []}), \
             patch("gss.providers.time.time", side_effect=[1000.0, 1001.0]):
            first = providers.rss_news()
            second = providers.rss_news()
        self.assertEqual(first, [])
        self.assertEqual(second, [])
        self.assertEqual(mocked_get.call_count, 2)

    @patch("gss.providers.twelvedata.configured", return_value=True)
    @patch("gss.providers.twelvedata.quote", return_value={
        "price": 200.0, "bid": None, "ask": None, "volume": 123.0,
        "change_pct": 1.5, "currency": "USD", "data_status": "delayed",
        "source": "twelve-data", "observed_at": "2026-11-29T01:00:00+00:00"
    })
    def test_twelve_data_is_preferred_over_unverified_public_fallback(self, quote_mock, _):
        row = {"symbol": "AAPL", "exchange_code": "XNAS", "currency": "USD"}
        actual_row, item, error = providers._fetch_one(row)
        self.assertEqual(actual_row, row)
        self.assertEqual(item["source"], "twelve-data")
        self.assertEqual(item["data_status"], "delayed")
        self.assertIsNone(error)

    @patch.dict("os.environ", {
        "GSS_TWELVE_DATA_API_KEY": "test-key",
        "GSS_TWELVE_DATA_POLL_SECONDS": "900",
        "GSS_TWELVE_DATA_MAX_QUOTES_PER_REFRESH": "5"
    })
    def test_twelve_data_polling_budget_is_conservative(self):
        self.assertEqual(providers._quote_refresh_ttl(), 900)
        self.assertEqual(providers._quote_batch_limit(), 5)

    @patch.dict("os.environ", {"GSS_TWELVE_DATA_API_KEY": "do-not-return"})
    def test_provider_health_never_exposes_api_key(self):
        value = providers.provider_health()
        self.assertTrue(value["twelve_data"]["configured"])
        self.assertNotIn("do-not-return", repr(value))

    def test_yahoo_rejects_unknown_candle_interval(self):
        with self.assertRaises(ValueError):
            providers.yahoo_candles("AAPL","XNAS","15m")

    @patch("gss.providers._get", return_value=b'<?xml version="1.0"?><rss><channel><item><title>Market story</title><link>https://example.invalid/story</link><pubDate>Sat, 28 Nov 2026 09:00:00 GMT</pubDate></item></channel></rss>')
    def test_rss_keeps_original_source_link_and_delayed_label(self, _):
        items=providers._parse_rss("Example RSS","https://example.invalid/feed")
        self.assertEqual(items[0]["canonical_url"],"https://example.invalid/story")
        self.assertEqual(items[0]["source"],"Example RSS")
        self.assertEqual(items[0]["data_status"],"delayed")
        self.assertIn("observed_at",items[0])

if __name__=="__main__": unittest.main()
