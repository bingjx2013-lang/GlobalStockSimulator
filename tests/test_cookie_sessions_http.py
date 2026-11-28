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
        with patch.object(server,"refresh_quotes",return_value={"status":"ok","refreshed_at":"2026-11-28T09:00:00Z"}), patch.object(server,"latest",return_value=sample):
            status,_,body=self.request("GET","/markets/quotes")
        self.assertEqual(status,200)
        payload=json.loads(body)
        self.assertEqual(payload["data_status"],"mixed")
        self.assertEqual(payload["items"],sample)
        self.assertEqual(payload["refresh"]["status"],"ok")

    def test_candles_endpoint_passes_requested_interval(self):
        user=server.DB.register("candles@example.invalid",hash_password("long-password-789"))
        token=issue_token(user["id"],user["role"],server.SECRET,server.TTL)
        sample=[{"time":"2026-11-28T09:30:00+00:00","open":100,"high":102,"low":99,"close":101,"volume":123,"source":"yahoo-finance-chart","data_status":"delayed"}]
        with patch.object(server,"yahoo_candles",return_value=sample) as provider:
            status,_,body=self.request("GET","/markets/candles?symbol=AAPL&interval=5m",headers={"Authorization":"Bearer "+token})
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body)["items"],sample)
        provider.assert_called_once_with("AAPL","XNAS","5m")

    def test_bearer_api_remains_supported(self):
        user=server.DB.register("bearer@example.invalid",hash_password("long-password-456"))
        token=issue_token(user["id"],user["role"],server.SECRET,server.TTL)
        status,_,body=self.request("GET","/me",headers={"Authorization":"Bearer "+token})
        self.assertEqual(status,200); self.assertEqual(json.loads(body)["user"]["email"],"bearer@example.invalid")

if __name__=="__main__": unittest.main()
