import json, os, socket, subprocess, sys, tempfile, time, unittest, urllib.request, urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
class Phase5HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        sock = socket.socket(); sock.bind(('127.0.0.1', 0)); cls.port = sock.getsockname()[1]; sock.close()
        env = os.environ.copy(); env.update({
            'GSS_DB': str(Path(cls.tmp.name)/'phase5.sqlite3'), 'GSS_HOST':'127.0.0.1',
            'GSS_PORT':str(cls.port), 'GSS_OWNER_EMAIL':'owner@example.com',
            'GSS_OWNER_PASSWORD':'owner-password-12345', 'GSS_TOKEN_SECRET':'phase5-test-secret'
        })
        cls.proc = subprocess.Popen([sys.executable, '-m', 'gss.server'], cwd=ROOT, env=env,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.base = f'http://127.0.0.1:{cls.port}'
        for _ in range(60):
            try: cls.request('GET','/health'); break
            except Exception: time.sleep(.15)
        else: raise RuntimeError('server did not start')
        _, login = cls.request('POST','/auth/login',{'email':'owner@example.com','password':'owner-password-12345'})
        cls.owner_token = login['access_token']
    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        try: cls.proc.wait(timeout=5)
        except subprocess.TimeoutExpired: cls.proc.kill()
        cls.tmp.cleanup()
    @classmethod
    def request(cls, method, path, data=None, token=None, expect_error=False):
        raw = None if data is None else json.dumps(data).encode()
        req = urllib.request.Request(cls.base+path, data=raw, method=method,
              headers={'Content-Type':'application/json', **({'Authorization':'Bearer '+token} if token else {})})
        try:
            with urllib.request.urlopen(req, timeout=3) as r:
                raw = r.read() or b'{}'
                try: payload = json.loads(raw)
                except Exception: payload = raw.decode(errors='replace')
                return r.status, payload
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b'{}')
    def test_health_and_web_entrypoints(self):
        s,d=self.request('GET','/health'); self.assertEqual(s,200); self.assertEqual(d['version'],'1.1.0')
        s,_=self.request('GET','/'); self.assertEqual(s,200)
        s,_=self.request('GET','/admin-ui'); self.assertEqual(s,200)
        s,_=self.request('GET','/assets/app.js'); self.assertEqual(s,200)
    def test_owner_multi_and_last_owner_guard(self):
        s,d=self.request('POST','/auth/register',{'email':'second@example.com','password':'user-password-12345'}); self.assertEqual(s,201)
        uid=d['user']['id']
        s,d=self.request('POST','/admin/users/role',{'user_id':uid,'role':'owner'},self.owner_token); self.assertEqual(s,200); self.assertEqual(d['user']['role'],'owner')
        s,d=self.request('GET','/admin/owners',token=self.owner_token); self.assertEqual(s,200); self.assertEqual(len(d['items']),2)
        s,d=self.request('POST','/admin/users/role',{'user_id':uid,'role':'user'},self.owner_token); self.assertEqual(s,200)
        s,d=self.request('POST','/admin/users/role',{'user_id':1,'role':'user'},self.owner_token); self.assertEqual(s,400); self.assertIn('last active owner',d['error'])
    def test_admin_access_requires_auth(self):
        s,_=self.request('GET','/admin/users'); self.assertEqual(s,401)
        s,d=self.request('GET','/admin/users',token=self.owner_token); self.assertEqual(s,200); self.assertTrue(d['owner_multi'])

    def test_admin_status_scope_and_audit(self):
        _, admin = self.request('POST','/auth/register',{'email':'admin2@example.com','password':'user-password-12345'})
        admin_id=admin['user']['id']
        self.request('POST','/admin/users/role',{'user_id':admin_id,'role':'admin'},self.owner_token)
        _, login = self.request('POST','/auth/login',{'email':'admin2@example.com','password':'user-password-12345'})
        admin_token=login['access_token']
        _, user = self.request('POST','/auth/register',{'email':'regular2@example.com','password':'user-password-12345'})
        uid=user['user']['id']
        s,d=self.request('POST','/admin/users/status',{'user_id':uid,'status':'suspended'},admin_token); self.assertEqual(s,200); self.assertEqual(d['user']['status'],'suspended')
        s,d=self.request('POST','/admin/users/status',{'user_id':admin_id,'status':'suspended'},admin_token); self.assertEqual(s,403)
        s,d=self.request('GET','/admin/audit',token=self.owner_token); self.assertEqual(s,200); self.assertTrue(any(x['action']=='USER_STATUS_CHANGED' and x['target_user_id']==uid for x in d['items']))

    def test_audit_records_role_changes(self):
        s,d=self.request('POST','/auth/register',{'email':'third@example.com','password':'user-password-12345'}); uid=d['user']['id']
        self.request('POST','/admin/users/role',{'user_id':uid,'role':'admin'},self.owner_token)
        s,d=self.request('GET','/admin/audit',token=self.owner_token); self.assertEqual(s,200); self.assertTrue(any(x['target_user_id']==uid for x in d['items']))

if __name__=='__main__': unittest.main()
