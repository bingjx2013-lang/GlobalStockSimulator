import os
import unittest
from unittest.mock import patch
from gss import twelvedata


class TwelveDataAdapterTests(unittest.TestCase):
    @patch.dict(os.environ, {"GSS_TWELVE_DATA_API_KEY": "test-key", "GSS_TWELVE_DATA_ENTITLEMENT": "delayed"})
    @patch("gss.twelvedata._request", return_value={
        "close": "123.45", "previous_close": "120.00", "volume": "9000",
        "datetime": "2026-11-28 10:30:00", "currency": "USD"
    })
    def test_quote_is_delayed_by_default_and_normalized(self, request):
        item = twelvedata.quote({"symbol": "AAPL", "exchange_code": "XNAS", "currency": "USD"})
        self.assertEqual(item["price"], 123.45)
        self.assertEqual(item["data_status"], "delayed")
        self.assertEqual(item["source"], "twelve-data")
        self.assertAlmostEqual(item["change_pct"], 2.875)
        self.assertEqual(request.call_args.args[1]["exchange"], "NASDAQ")

    @patch.dict(os.environ, {"GSS_TWELVE_DATA_API_KEY": "test-key", "GSS_TWELVE_DATA_ENTITLEMENT": "real_time"})
    @patch("gss.twelvedata._request", return_value={
        "close": "10", "previous_close": "9", "datetime": "2026-11-28 10:30:00"
    })
    def test_real_time_requires_explicit_entitlement_setting(self, _):
        item = twelvedata.quote({"symbol": "7203", "exchange_code": "XJPX", "currency": "JPY"})
        self.assertEqual(item["data_status"], "real_time")

    @patch.dict(os.environ, {"GSS_TWELVE_DATA_API_KEY": "test-key", "GSS_TWELVE_DATA_ENTITLEMENT": "delayed"})
    @patch("gss.twelvedata._request", return_value={"values": [
        {"datetime": "2026-11-28 10:02:00", "open": "10", "high": "12", "low": "9", "close": "11", "volume": "100"},
        {"datetime": "2026-11-28 10:01:00", "open": "9", "high": "11", "low": "8", "close": "10", "volume": "80"}
    ]})
    def test_candles_are_chronological_and_interval_mapped(self, request):
        rows = twelvedata.candles("AAPL", "XNAS", "1m")
        self.assertEqual([x["close"] for x in rows], [10.0, 11.0])
        self.assertEqual(rows[0]["data_status"], "delayed")
        self.assertEqual(request.call_args.args[1]["interval"], "1min")
        self.assertEqual(request.call_args.args[1]["exchange"], "NASDAQ")

    def test_unsupported_interval_rejected(self):
        with patch.dict(os.environ, {"GSS_TWELVE_DATA_API_KEY": "test-key"}):
            with self.assertRaises(ValueError):
                twelvedata.candles("AAPL", "XNAS", "13m")

    @patch.dict(os.environ, {}, clear=True)
    def test_not_configured_without_api_key(self):
        self.assertFalse(twelvedata.configured())
        self.assertEqual(twelvedata.entitlement_status(), "delayed")

    @patch.dict(os.environ, {"GSS_TWELVE_DATA_API_KEY": "test-key"})
    @patch("gss.twelvedata._request", return_value={"data": [{
        "code": "XNAS", "name": "NASDAQ", "title": "Nasdaq Stock Market",
        "country": "United States", "timezone": "America/New_York",
        "access": {"global": "Basic", "plan": "Basic"}
    }]})
    def test_exchange_catalog_normalizes_mic_and_access(self, request):
        rows = twelvedata.exchange_catalog("United States")
        self.assertEqual(rows[0]["code"], "XNAS")
        self.assertEqual(rows[0]["country"], "United States")
        self.assertEqual(rows[0]["access"]["global"], "Basic")
        self.assertEqual(request.call_args.args[0], "/exchanges")
        self.assertEqual(request.call_args.args[1]["country"], "United States")


class TwelveDataDiscoveryTests(unittest.TestCase):
    @patch.dict(os.environ, {"GSS_TWELVE_DATA_API_KEY": "test-key"})
    @patch("gss.twelvedata._request", return_value={"data": [{
        "symbol": "AAPL", "instrument_name": "Apple Inc", "exchange": "NASDAQ",
        "mic_code": "XNAS", "country": "United States",
        "exchange_timezone": "America/New_York", "instrument_type": "Common Stock",
        "currency": "USD"
    }]})
    def test_symbol_search_normalizes_security_master_fields(self, request):
        rows = twelvedata.symbol_search("Apple", 20)
        self.assertEqual(rows[0]["symbol"], "AAPL")
        self.assertEqual(rows[0]["exchange_code"], "XNAS")
        self.assertEqual(rows[0]["currency"], "USD")
        self.assertEqual(rows[0]["data_status"], "reference")
        self.assertEqual(request.call_args.args[0], "/symbol_search")
        self.assertEqual(request.call_args.args[1]["outputsize"], 20)

    @patch.dict(os.environ, {"GSS_TWELVE_DATA_API_KEY": "test-key"})
    @patch("gss.twelvedata._request", return_value=[{
        "name": "NASDAQ", "code": "XNAS", "country": "United States",
        "is_market_open": True
    }])
    def test_market_state_keeps_exchange_state(self, _):
        rows = twelvedata.market_state("XNAS")
        self.assertEqual(rows[0]["code"], "XNAS")
        self.assertTrue(rows[0]["is_market_open"])

    @patch.dict(os.environ, {"GSS_TWELVE_DATA_API_KEY": "test-key"})
    @patch("gss.twelvedata._request", return_value=[{
        "name": "NASDAQ", "code": "XNAS", "country": "United States",
        "is_market_open": "false"
    }])
    def test_market_state_parses_string_false_as_closed(self, _):
        rows = twelvedata.market_state("XNAS")
        self.assertIs(rows[0]["is_market_open"], False)

    @patch.dict(os.environ, {"GSS_TWELVE_DATA_API_KEY": "test-key"})
    @patch("gss.twelvedata._request", return_value=[{
        "name": "NASDAQ", "code": "XNAS", "country": "United States",
        "is_market_open": "true"
    }])
    def test_market_state_parses_string_true_as_open(self, _):
        rows = twelvedata.market_state("XNAS")
        self.assertIs(rows[0]["is_market_open"], True)

    @patch.dict(os.environ, {"GSS_TWELVE_DATA_API_KEY": "test-key"})
    @patch("gss.twelvedata._request", return_value=[{
        "name": "NASDAQ", "code": "XNAS", "country": "United States",
        "is_market_open": "unknown"
    }])
    def test_market_state_keeps_unknown_state_unknown(self, _):
        rows = twelvedata.market_state("XNAS")
        self.assertIsNone(rows[0]["is_market_open"])

    @patch.dict(os.environ, {"GSS_TWELVE_DATA_API_KEY": "test-key"})
    @patch("gss.twelvedata._request", return_value={
        "plan": "Basic", "current_usage": 10, "available_credits": 50,
        "daily_usage": 10, "daily_limit": 800, "apikey": "must-not-be-returned"
    })
    def test_api_usage_response_does_not_expose_credentials(self, _):
        data = twelvedata.api_usage()
        self.assertEqual(data["plan"], "Basic")
        self.assertNotIn("apikey", data)

    @patch("gss.twelvedata.urllib.request.urlopen")
    @patch.dict(os.environ, {"GSS_TWELVE_DATA_API_KEY": "private-secret"})
    def test_api_key_uses_authorization_header_not_query_string(self, urlopen):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return b'{"status":"ok","data":[]}'
        urlopen.return_value = Response()
        twelvedata._request("/symbol_search", {"symbol": "ABC"})
        request = urlopen.call_args.args[0]
        self.assertEqual(request.headers["Authorization"], "apikey private-secret")
        self.assertNotIn("private-secret", request.full_url)



class TwelveDataProfessionalDataTests(unittest.TestCase):
    def setUp(self):
        twelvedata._DATA_CACHE.clear()

    @patch.dict(os.environ, {"GSS_TWELVE_DATA_API_KEY": "test-key", "GSS_TWELVE_DATA_ENTITLEMENT": "delayed"})
    @patch("gss.twelvedata._request", return_value={
        "meta": {"symbol": "AAPL"},
        "values": [
            {"datetime": "2026-11-28 10:02:00", "sma": "102.5"},
            {"datetime": "2026-11-28 10:01:00", "sma": "101.5"}
        ]
    })
    def test_sma_indicator_is_normalized_to_chronological_numeric_points(self, request):
        result = twelvedata.technical_indicator("AAPL", "XNAS", "1d", "sma", 20)
        self.assertEqual(result["indicator"], "SMA")
        self.assertEqual([x["sma"] for x in result["items"]], [101.5, 102.5])
        self.assertEqual(request.call_args.args[0], "/sma")
        self.assertEqual(request.call_args.args[1]["time_period"], 20)

    @patch.dict(os.environ, {"GSS_TWELVE_DATA_API_KEY": "test-key"})
    @patch("gss.twelvedata._request", return_value={
        "meta": {"symbol": "AAPL"},
        "income_statement": [
            {"fiscal_date": "2026-09-30", "revenue": "1000000", "net_income": "250000"}
        ]
    })
    def test_income_statement_payload_variant_is_extracted(self, request):
        result = twelvedata.fundamental_data("AAPL", "XNAS", "income_statement", "quarterly", 8)
        self.assertEqual(result["data"][0]["revenue"], "1000000")
        self.assertEqual(request.call_args.args[0], "/income_statement")
        self.assertEqual(request.call_args.args[1]["period"], "quarterly")

    @patch.dict(os.environ, {"GSS_TWELVE_DATA_API_KEY": "test-key"})
    @patch("gss.twelvedata._request", return_value={"meta": {"symbol": "AAPL"}, "name": "Apple Inc", "sector": "Technology"})
    def test_company_profile_object_is_preserved(self, _):
        result = twelvedata.fundamental_data("AAPL", "XNAS", "profile")
        self.assertEqual(result["data"]["name"], "Apple Inc")
        self.assertEqual(result["data_status"], "reference")

    def test_unsupported_indicator_and_fundamental_dataset_rejected(self):
        with self.assertRaises(ValueError):
            twelvedata.technical_indicator("AAPL", "XNAS", "1d", "made_up", 14)
        with self.assertRaises(ValueError):
            twelvedata.fundamental_data("AAPL", "XNAS", "secret_dataset")

if __name__ == "__main__":
    unittest.main()
