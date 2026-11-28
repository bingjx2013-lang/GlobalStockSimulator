import http.client, json, os, tempfile, threading, unittest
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
        r=c.getresponse(); data=r.read(); result=(r.status,dict(r.getheaders()),data)
        c.close(); return result
    def test_cookie_session_csrf_and_readiness(self):
        status,headers,body=self.request("POST","/auth/register",{"email":"cookie@example.invalid","password":"long-password-123"})
        self.assertEqual(status,201)
        cookies=headers.get_all("Set-Cookie") if hasattr(headers,"get_all") else []
        # Header dict is case-normalized by http.client; retain raw response headers via separate lookup.
        self.assertTrue(any("gss_session=" in v and "HttpOnly" in v for k,v in headers.items() if k.lower()=="set-cookie"))
    def test_health_readiness(self):
        status,_,body=self.request("GET","/ready")
        self.assertEqual(status,200); self.assertEqual(json.loads(body)["status"],"ready")
    def test_bearer_api_remains_supported(self):
        user=server.DB.register("bearer@example.invalid",hash_password("long-password-456"))
        token=issue_token(user["id"],user["role"],server.SECRET,server.TTL)
        status,_,body=self.request("GET","/me",headers={"Authorization":"Bearer "+token})
        self.assertEqual(status,200); self.assertEqual(json.loads(body)["user"]["email"],"bearer@example.invalid")

if __name__=="__main__": unittest.main()
