import tempfile,unittest
from pathlib import Path
from gss.database import Database
from gss.marketdata import init_market_db,instruments,ingest_demo,latest,quote,sources
class MarketDataTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.db=Database(str(Path(self.tmp.name)/"m.sqlite3")); init_market_db(self.db)
 def tearDown(self): self.tmp.cleanup()
 def test_reference_catalogue(self): self.assertGreaterEqual(len(instruments(self.db)),15)
 def test_symbol_filter(self): self.assertEqual(instruments(self.db,q="Apple")[0]["symbol"],"AAPL")
 def test_demo_quotes_explicitly_labelled(self):
  self.assertGreater(ingest_demo(self.db),0); self.assertEqual(quote(self.db,"AAPL")["data_status"],"demo")
  self.assertEqual(latest(self.db)[0]["source"],"demo-fixtures")
 def test_no_fabricated_fx(self):
  with self.db.connect() as c: self.assertEqual(c.execute("SELECT COUNT(*) FROM fx_rates").fetchone()[0],0)
 def test_licensed_feed_not_claimed_connected(self):
  x=[s for s in sources(self.db) if s["provider_type"]=="licensed-adapter"][0]
  self.assertEqual(x["status"],"disabled"); self.assertEqual(x["entitlement"],"unverified")
if __name__=="__main__": unittest.main()
