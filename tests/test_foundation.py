import tempfile,unittest
from pathlib import Path
from gss.database import Database
from gss.security import hash_password,verify_password,issue_token,read_token
class Tests(unittest.TestCase):
 def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.db=Database(str(Path(self.tmp.name)/'t.db'))
 def tearDown(self):self.tmp.cleanup()
 def test_password(self):
  h=hash_password('long-password-123');self.assertTrue(verify_password('long-password-123',h));self.assertFalse(verify_password('bad-password',h))
 def test_default_capital(self):
  u=self.db.register('a@example.com',hash_password('password-123456'));self.assertEqual(self.db.account(u['id'])['cash_minor'],100000000);self.assertEqual(len(self.db.ledger(u['id'])),1)
 def test_existing_accounts_unchanged(self):
  a=self.db.register('a@example.com',hash_password('password-123456'));self.db.set_default(250000000,a['id']);b=self.db.register('b@example.com',hash_password('password-123456'))
  self.assertEqual(self.db.account(a['id'])['cash_minor'],100000000);self.assertEqual(self.db.account(b['id'])['cash_minor'],250000000)
 def test_isolation_and_adjustment(self):
  a=self.db.register('a@example.com',hash_password('password-123456'));b=self.db.register('b@example.com',hash_password('password-123456'));self.db.adjust(a['id'],5000,1,'audit test')
  self.assertEqual(self.db.account(b['id'])['cash_minor'],100000000);self.assertEqual(self.db.ledger(a['id'])[0]['reason'],'audit test')
 def test_token(self):
  t=issue_token(3,'user','secret',60);self.assertEqual(read_token(t,'secret')['sub'],3);self.assertIsNone(read_token(t,'wrong'))
if __name__=='__main__':unittest.main()
