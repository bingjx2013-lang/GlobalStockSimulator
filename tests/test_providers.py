import unittest
from unittest.mock import patch
from gss import providers

class ProviderParsingTests(unittest.TestCase):
    @patch("gss.providers._get", return_value=b'v_sh600519="1~Moutai~600519~1500.00~1490.00~1495.00~12345~0";')
    def test_tencent_quote_is_marked_real_time(self, _):
        item=providers._quote_tencent({"symbol":"600519","exchange_code":"XSHG","currency":"CNY"})
        self.assertEqual(item["data_status"],"real_time")
        self.assertEqual(item["source"],"tencent-qt")
        self.assertEqual(item["price"],1500.0)

    @patch("gss.providers._get", return_value=b'{"chart":{"result":[{"meta":{"regularMarketPrice":100,"regularMarketTime":1700000000,"currency":"USD","chartPreviousClose":95},"timestamp":[1700000000],"indicators":{"quote":[{"open":[95],"high":[101],"low":[94],"close":[100],"volume":[123]}]}}],"error":null}}')
    def test_yahoo_candles_mark_delayed(self, _):
        rows=providers.yahoo_candles("AAPL","XNAS")
        self.assertEqual(rows[0]["data_status"],"delayed")
        self.assertEqual(rows[0]["close"],100)

    @patch("gss.providers._get", return_value=b'<?xml version="1.0"?><rss><channel><item><title>Market story</title><link>https://example.invalid/story</link><pubDate>Sat, 28 Nov 2026 09:00:00 GMT</pubDate></item></channel></rss>')
    def test_rss_keeps_original_source_link_and_delayed_label(self, _):
        items=providers._parse_rss("Example RSS","https://example.invalid/feed")
        self.assertEqual(items[0]["canonical_url"],"https://example.invalid/story")
        self.assertEqual(items[0]["source"],"Example RSS")
        self.assertEqual(items[0]["data_status"],"delayed")
        self.assertIn("observed_at",items[0])

if __name__=="__main__": unittest.main()
