import unittest
from gss.security_controls import new_totp_secret,totp_code,verify_totp,csrf_token,verify_csrf,TokenService,InMemoryRateLimiter
class SecurityControlsTests(unittest.TestCase):
    def test_totp_and_window(self):
        secret=new_totp_secret(); code=totp_code(secret,at=600)
        self.assertTrue(verify_totp(secret,code,at=600))
        self.assertFalse(verify_totp(secret,"000000",at=600))
    def test_csrf(self):
        token=csrf_token(); self.assertTrue(verify_csrf(token,token)); self.assertFalse(verify_csrf(token,"bad"))
    def test_provider_contract(self):
        class Capture:
            def issue(self,*args): self.args=args
        provider=Capture(); svc=TokenService(provider); token,expires=svc.issue("verify_email","a@example.invalid")
        self.assertEqual(provider.args[0],"verify_email"); self.assertEqual(len(svc.digest(token)),64); self.assertGreater(expires,0)
    def test_replaceable_limiter(self):
        limiter=InMemoryRateLimiter()
        self.assertTrue(limiter.allow("ip",1,now=60)); self.assertFalse(limiter.allow("ip",1,now=61)); self.assertTrue(limiter.allow("ip",1,now=120))
if __name__=="__main__": unittest.main()
