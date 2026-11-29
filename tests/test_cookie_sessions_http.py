import http.client, json, os, tempfile, threading, unittest
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from urllib.parse import urlparse

from gss.database import Database
from gss.migrations import migrate
from gss.security import hash_password, issue_token
import gss.server as server

class CookieSessionHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.old_db=server.DB
        cls.old_env=server.ENV
        server.ENV="development"
        server.DB=Database(path=os.path.join(cls.tmp.name,"http.sqlite3"))
        migrate(server.DB)
        cls.http=ThreadingHTTPServer(("127.0.0.1",0),server.Handler)
        cls.thread=threading.Thread(target=cls.http.serve_forever,daemon=True); cls.thread.start()
        cls.host,cls.port=cls.http.server_address
    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown(); cls.http.server_close(); cls.thread.join(timeout=3)
        server.DB=cls.old_db; server.ENV=cls.old_env; cls.tmp.cleanup()
    def request(self,method,path,body=None,headers=None):
        c=http.client.HTTPConnection(self.host,self.port,timeout=5)
        raw=json.dumps(body).encode() if body is not None else None
        h={"Content-Type":"application/json"}
        h.update(headers or {})
        c.request(method,path,body=raw,headers=h)
        r=c.getresponse(); data=r.read(); result=(r.status,r.getheaders(),data)
        c.close(); return result
    def test_cookie_session_csrf_and_readiness(self):
        status,headers,body=self.request("POST","/auth/register",{"email":"cookie@example.invalid","password":"long-password-123"})
        self.assertEqual(status,201)
        set_cookies=[v for k,v in headers if k.lower()=="set-cookie"]
        self.assertTrue(any("gss_session=" in v and "HttpOnly" in v for v in set_cookies))
        csrf_cookie=next(v.split(";",1)[0] for v in set_cookies if v.startswith("gss_csrf="))
        session_cookie=next(v.split(";",1)[0] for v in set_cookies if v.startswith("gss_session="))
        status,_,_=self.request("POST","/auth/logout",headers={"Cookie":session_cookie+"; "+csrf_cookie})
        self.assertEqual(status,403)
        status,_,_=self.request("POST","/auth/logout",headers={"Cookie":session_cookie+"; "+csrf_cookie,"X-CSRF-Token":csrf_cookie.split("=",1)[1]})
        self.assertEqual(status,204)
    def test_health_readiness(self):
        status,_,body=self.request("GET","/ready")
        self.assertEqual(status,200); self.assertEqual(json.loads(body)["status"],"ready")
    def test_quote_endpoint_reports_actual_provenance(self):
        sample=[{"symbol":"AAPL","data_status":"delayed"},{"symbol":"600519","data_status":"real_time"}]
        user=server.DB.register("quote-public@example.invalid",hash_password("long-password-quote"))
        token=issue_token(user["id"],user["role"],server.SECRET,server.TTL)
        no_provider={"twelve_data":{"configured":False}}
        with patch.object(server,"provider_health",return_value=no_provider), patch.object(server,"refresh_quotes",return_value={"status":"ok","refreshed_at":"2026-11-28T09:00:00Z"}), patch.object(server,"latest",return_value=sample):
            status,_,body=self.request("GET","/markets/quotes",headers={"Authorization":"Bearer "+token})
        self.assertEqual(status,200)
        payload=json.loads(body)
        self.assertEqual(payload["data_status"],"mixed")
        self.assertEqual(payload["items"],sample)
        self.assertEqual(payload["refresh"]["status"],"ok")

    def test_candles_endpoint_passes_requested_interval(self):
        user=server.DB.register("candles@example.invalid",hash_password("long-password-789"))
        token=issue_token(user["id"],user["role"],server.SECRET,server.TTL)
        sample=[{"time":"2026-11-28T09:30:00+00:00","open":100,"high":102,"low":99,"close":101,"volume":123,"source":"yahoo-finance-chart","data_status":"delayed"}]
        with patch.object(server,"provider_health",return_value={"twelve_data":{"configured":False}}), patch.object(server,"yahoo_candles",return_value=sample) as provider:
            status,_,body=self.request("GET","/markets/candles?symbol=AAPL&interval=5m",headers={"Authorization":"Bearer "+token})
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body)["items"],sample)
        provider.assert_called_once_with("AAPL","XNAS","5m")

    def test_bearer_api_remains_supported(self):
        user=server.DB.register("bearer@example.invalid",hash_password("long-password-456"))
        token=issue_token(user["id"],user["role"],server.SECRET,server.TTL)
        status,_,body=self.request("GET","/me",headers={"Authorization":"Bearer "+token})
        self.assertEqual(status,200); self.assertEqual(json.loads(body)["user"]["email"],"bearer@example.invalid")

    def test_global_symbol_search_endpoint(self):
        user=server.DB.register("search-market@example.invalid",hash_password("long-password-search"))
        token=issue_token(user["id"],user["role"],server.SECRET,server.TTL)
        sample=[{"symbol":"AAPL","name":"Apple Inc","exchange":"NASDAQ","exchange_code":"XNAS","currency":"USD","data_status":"reference","source":"twelve-data-symbol-search"}]
        health={"twelve_data":{"configured":True}}
        with patch.object(server,"provider_health",return_value=health), patch.object(server,"search_catalog",return_value=sample):
            status,_,body=self.request("GET","/markets/search?q=Apple&limit=10",headers={"Authorization":"Bearer "+token})
        self.assertEqual(status,200)
        payload=json.loads(body)
        self.assertEqual(payload["items"],sample)
        self.assertFalse(payload["complete_universe"])

    def test_market_state_endpoint(self):
        user=server.DB.register("market-state@example.invalid",hash_password("long-password-state"))
        token=issue_token(user["id"],user["role"],server.SECRET,server.TTL)
        sample=[{"name":"NASDAQ","code":"XNAS","is_market_open":True}]
        with patch.object(server,"provider_health",return_value={"twelve_data":{"configured":True}}), patch.object(server,"exchange_market_state",return_value=sample) as provider:
            status,_,body=self.request("GET","/markets/market-state?exchange=XNAS",headers={"Authorization":"Bearer "+token})
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body)["items"],sample)
        provider.assert_called_once_with("XNAS",None)

    def test_symbol_search_rejects_empty_and_oversized_terms(self):
        status,_,_=self.request("GET","/markets/search?q=")
        self.assertEqual(status,400)
        status,_,_=self.request("GET","/markets/search?q="+"A"*81)
        self.assertEqual(status,400)

    def test_authenticated_provider_symbol_import(self):
        user=server.DB.register("market-import@example.invalid",hash_password("long-password-12345"))
        token=issue_token(user["id"],user["role"],server.SECRET,server.TTL)
        sample={"symbol":"ORCL","name":"Oracle Corporation","exchange":"NYSE","exchange_code":"XNYS","country":"United States","timezone":"America/New_York","asset_type":"Common Stock","currency":"USD","source":"twelve-data-symbol-search","data_status":"reference"}
        with patch.object(server,"search_catalog",return_value=[sample]), patch.object(server,"refresh_instrument_quote",return_value={"status":"ok","symbol":"ORCL"}) as refresh:
            status,_,body=self.request("POST","/markets/instruments/import",{"symbol":"ORCL","exchange_code":"XNYS"},headers={"Authorization":"Bearer "+token})
        self.assertEqual(status,201)
        payload=json.loads(body)
        self.assertEqual(payload["instrument"]["symbol"],"ORCL")
        refresh.assert_called_once()

    def test_provider_symbol_import_rejects_ambiguous_listing(self):
        user=server.DB.register("market-import-ambiguous@example.invalid",hash_password("long-password-12345"))
        token=issue_token(user["id"],user["role"],server.SECRET,server.TTL)
        sample=[
            {"symbol":"ABC","name":"ABC Inc","exchange":"NYSE","exchange_code":"XNYS","country":"United States","timezone":"America/New_York","asset_type":"Common Stock","currency":"USD"},
            {"symbol":"ABC","name":"ABC Ltd","exchange":"LSE","exchange_code":"XLON","country":"United Kingdom","timezone":"Europe/London","asset_type":"Common Stock","currency":"GBP"}
        ]
        with patch.object(server,"search_catalog",return_value=sample):
            status,_,body=self.request("POST","/markets/instruments/import",{"symbol":"ABC"},headers={"Authorization":"Bearer "+token})
        self.assertEqual(status,409)
        self.assertIn("matches",json.loads(body))

    def test_candles_endpoint_forwards_exchange_mic(self):
        user=server.DB.register("candles-mic@example.invalid",hash_password("long-password-7890"))
        token=issue_token(user["id"],user["role"],server.SECRET,server.TTL)
        sample=[{"time":"2026-11-28T09:30:00+00:00","open":100,"high":102,"low":99,"close":101,"volume":123,"source":"twelve-data","data_status":"delayed"}]
        with patch.object(server,"yahoo_candles",return_value=sample) as provider:
            status,_,body=self.request("GET","/markets/candles?symbol=AAPL&exchange=XNAS&interval=1m",headers={"Authorization":"Bearer "+token})
        self.assertEqual(status,200)
        payload=json.loads(body)
        self.assertEqual(payload["source"],"twelve-data")
        provider.assert_called_once_with("AAPL","XNAS","1m")

    def test_quote_endpoint_passes_exchange_mic(self):
        sample={"symbol":"DUP","exchange_code":"XSHE","data_status":"delayed"}
        with patch.object(server,"provider_health",return_value={"twelve_data":{"configured":False}}), patch.object(server,"quote",return_value=sample) as lookup:
            status,_,body=self.request("GET","/markets/quote/DUP?exchange=XSHE")
        self.assertEqual(status,200,body.decode())
        self.assertEqual(json.loads(body)["quote"],sample)
        lookup.assert_called_once_with(server.DB,"DUP","XSHE")

    def test_existing_local_instrument_can_be_opened_without_provider_key(self):
        user=server.DB.register("local-import@example.invalid",hash_password("long-password-7890"))
        token=issue_token(user["id"],user["role"],server.SECRET,server.TTL)
        with patch.object(server,"search_catalog",return_value=[]), patch.object(server,"refresh_instrument_quote",return_value={"status":"unavailable","symbol":"AAPL"}):
            status,_,body=self.request("POST","/markets/instruments/import",{"symbol":"AAPL","exchange_code":"XNAS"},headers={"Authorization":"Bearer "+token})
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body)["instrument"]["symbol"],"AAPL")

    def test_global_exchange_catalog_endpoint(self):
        user=server.DB.register("exchange-catalog@example.invalid",hash_password("long-password-exchange"))
        token=issue_token(user["id"],user["role"],server.SECRET,server.TTL)
        sample=[{"code":"XNAS","name":"NASDAQ","country":"United States","data_status":"reference"}]
        with patch.object(server,"provider_health",return_value={"twelve_data":{"configured":True}}), patch.object(server,"global_exchange_catalog",return_value=sample):
            status,_,body=self.request("GET","/markets/exchanges?country=United%20States",headers={"Authorization":"Bearer "+token})
        self.assertEqual(status,200)
        payload=json.loads(body)
        self.assertEqual(payload["items"],sample)
        self.assertEqual(payload["source"],"twelve-data-exchanges")
        self.assertTrue(payload["complete_universe"])

    def test_provider_search_requires_authentication_when_provider_key_is_configured(self):
        sample=[{"symbol":"AAPL","exchange_code":"XNAS"}]
        with patch.object(server,"provider_health",return_value={"twelve_data":{"configured":True}}), patch.object(server,"search_catalog",return_value=sample) as provider:
            status,_,body=self.request("GET","/markets/search?q=AAPL")
        self.assertEqual(status,401)
        self.assertEqual(json.loads(body)["error"],"Authentication required")
        provider.assert_not_called()

    def test_provider_market_state_failure_returns_unavailable_not_http_error(self):
        user=server.DB.register("market-state-failure@example.invalid",hash_password("long-password-state-fail"))
        token=issue_token(user["id"],user["role"],server.SECRET,server.TTL)
        with patch.object(server,"provider_health",return_value={"twelve_data":{"configured":True}}), patch.object(server,"exchange_market_state",side_effect=RuntimeError("provider offline")):
            status,_,body=self.request("GET","/markets/market-state?exchange=XNAS",headers={"Authorization":"Bearer "+token})
        self.assertEqual(status,200)
        payload=json.loads(body)
        self.assertEqual(payload["data_status"],"unavailable")
        self.assertEqual(payload["provider_error"],"provider offline")

    def test_candle_provider_failure_returns_unavailable_not_http_error(self):
        user=server.DB.register("candle-failure@example.invalid",hash_password("long-password-candle-fail"))
        token=issue_token(user["id"],user["role"],server.SECRET,server.TTL)
        with patch.object(server,"provider_health",return_value={"twelve_data":{"configured":False}}), patch.object(server,"yahoo_candles",side_effect=RuntimeError("no feed")):
            status,_,body=self.request("GET","/markets/candles?symbol=AAPL&interval=1d",headers={"Authorization":"Bearer "+token})
        self.assertEqual(status,200)
        payload=json.loads(body)
        self.assertEqual(payload["data_status"],"unavailable")
        self.assertEqual(payload["provider_error"],"no feed")


    def test_snapshot_endpoint_returns_bid_ask_and_source_metadata(self):
        user=server.DB.register("snapshot-terminal@example.invalid",hash_password("long-password-snapshot"))
        token=issue_token(user["id"],user["role"],server.SECRET,server.TTL)
        sample={"status":"ok","quote":{"price":210.0,"bid":209.9,"ask":210.1,"day_high":212.0,"day_low":205.0,"source":"twelve-data","data_status":"delayed","observed_at":"2026-11-28T10:00:00Z","received_at":"2026-11-28T10:00:01Z"}}
        with patch.object(server,"provider_health",return_value={"twelve_data":{"configured":True}}), patch.object(server,"refresh_instrument_quote",return_value=sample):
            status,_,body=self.request("GET","/markets/snapshot?symbol=AAPL&exchange=XNAS",headers={"Authorization":"Bearer "+token})
        self.assertEqual(status,200)
        payload=json.loads(body)
        self.assertEqual(payload["quote"]["bid"],209.9)
        self.assertEqual(payload["quote"]["ask"],210.1)
        self.assertFalse(payload["market_depth"]["level2_supported"])

    def test_technical_indicator_endpoint_is_exchange_qualified(self):
        user=server.DB.register("technical-terminal@example.invalid",hash_password("long-password-technical"))
        token=issue_token(user["id"],user["role"],server.SECRET,server.TTL)
        sample={"symbol":"AAPL","exchange_code":"XNAS","indicator":"RSI","items":[{"time":"2026-11-28T10:00:00Z","rsi":55.2}],"source":"twelve-data","data_status":"delayed"}
        with patch.object(server,"provider_health",return_value={"twelve_data":{"configured":True}}), patch.object(server,"technical_indicator",return_value=sample) as provider:
            status,_,body=self.request("GET","/markets/technicals?symbol=AAPL&exchange=XNAS&indicator=rsi&period=14",headers={"Authorization":"Bearer "+token})
        self.assertEqual(status,200)
        self.assertTrue(json.loads(body)["available"])
        provider.assert_called_once_with("AAPL","XNAS","1d","rsi",14)

    def test_fundamentals_endpoint_returns_unavailable_when_plan_rejects_dataset(self):
        user=server.DB.register("fundamentals-terminal@example.invalid",hash_password("long-password-fundamentals"))
        token=issue_token(user["id"],user["role"],server.SECRET,server.TTL)
        with patch.object(server,"provider_health",return_value={"twelve_data":{"configured":True}}), patch.object(server,"fundamental_data",side_effect=ValueError("Insufficient credits or plan access")):
            status,_,body=self.request("GET","/markets/fundamentals?symbol=AAPL&exchange=XNAS&type=income_statement",headers={"Authorization":"Bearer "+token})
        self.assertEqual(status,200)
        payload=json.loads(body)
        self.assertFalse(payload["available"])
        self.assertEqual(payload["data_status"],"unavailable")
        self.assertIn("plan",payload["note"])

    def test_market_depth_does_not_invent_level_two_sizes(self):
        user=server.DB.register("depth-terminal@example.invalid",hash_password("long-password-depth"))
        with server.DB.connect() as conn:
            instrument=conn.execute("SELECT id FROM instruments WHERE symbol='AAPL' AND exchange_code='XNAS'").fetchone()
            conn.execute("INSERT INTO market_quotes(instrument_id,price,bid,ask,volume,currency,data_status,source,observed_at) VALUES(?,200,199.9,200.1,1000,'USD','delayed','test-feed','2026-11-28T10:00:00Z')",(instrument["id"],))
        token=issue_token(user["id"],user["role"],server.SECRET,server.TTL)
        status,_,body=self.request("GET","/markets/depth?symbol=AAPL&exchange=XNAS",headers={"Authorization":"Bearer "+token})
        self.assertEqual(status,200)
        payload=json.loads(body)
        self.assertFalse(payload["level2_supported"])
        self.assertIsNone(payload["bids"][0]["size"])

if __name__=="__main__": unittest.main()
