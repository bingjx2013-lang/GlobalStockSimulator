import tempfile,unittest
from pathlib import Path
from gss.database import Database
from gss.marketdata import init_market_db,instruments,ingest_demo,latest,quote,sources,upsert_discovered_instruments
class MarketDataTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.db=Database(str(Path(self.tmp.name)/"m.sqlite3")); init_market_db(self.db)
 def tearDown(self): self.tmp.cleanup()
 def test_reference_catalogue(self): self.assertGreaterEqual(len(instruments(self.db)),15)
 def test_symbol_filter(self): self.assertEqual(instruments(self.db,q="Apple")[0]["symbol"],"AAPL")
 def test_demo_quotes_explicitly_labelled(self):
  self.assertGreater(ingest_demo(self.db),0); self.assertEqual(quote(self.db,"AAPL")["data_status"],"demo")
  self.assertEqual(latest(self.db)[0]["source"],"demo-fixtures")

 def test_quote_can_select_market_for_duplicate_symbol(self):
  with self.db.connect() as conn:
   conn.execute("INSERT INTO instruments(symbol,name,exchange_code,asset_type,currency,country,is_active) VALUES('DUPQ','Duplicate A','XNYS','Common Stock','USD','United States',1)")
   a=conn.execute("SELECT id FROM instruments WHERE symbol='DUPQ' AND exchange_code='XNYS'").fetchone()["id"]
   conn.execute("INSERT INTO instruments(symbol,name,exchange_code,asset_type,currency,country,is_active) VALUES('DUPQ','Duplicate B','XSHE','Common Stock','CNY','China',1)")
   b=conn.execute("SELECT id FROM instruments WHERE symbol='DUPQ' AND exchange_code='XSHE'").fetchone()["id"]
   conn.execute("INSERT INTO market_quotes(instrument_id,price,volume,currency,data_status,source,observed_at) VALUES(?,10,1,'USD','delayed','test','2026-11-28T10:00:00Z')",(a,))
   conn.execute("INSERT INTO market_quotes(instrument_id,price,volume,currency,data_status,source,observed_at) VALUES(?,20,1,'CNY','delayed','test','2026-11-28T10:00:00Z')",(b,))
  self.assertEqual(quote(self.db,"DUPQ","XSHE")["price"],20)

 def test_no_fabricated_fx(self):
  with self.db.connect() as c: self.assertEqual(c.execute("SELECT COUNT(*) FROM fx_rates").fetchone()[0],0)

 def test_provider_discovered_instrument_is_persisted_and_idempotent(self):
  item={"symbol":"ORCL","name":"Oracle Corporation","exchange":"NYSE","exchange_code":"XNYS","country":"United States","timezone":"America/New_York","asset_type":"Common Stock","currency":"USD"}
  first=upsert_discovered_instruments(self.db,[item])
  second=upsert_discovered_instruments(self.db,[item])
  self.assertEqual(len(first),1); self.assertEqual(len(second),1)
  self.assertEqual(first[0]["id"],second[0]["id"])
  self.assertEqual(instruments(self.db,q="Oracle")[0]["exchange_code"],"XNYS")
 def test_provider_discovery_rejects_invalid_market_identity(self):
  rows=upsert_discovered_instruments(self.db,[{"symbol":"BAD","exchange_code":"INVALID","currency":"USD"}])
  self.assertEqual(rows,[])

 def test_licensed_feed_not_claimed_connected(self):
  x=[s for s in sources(self.db) if s["provider_type"]=="licensed-adapter"][0]
  self.assertEqual(x["status"],"disabled"); self.assertEqual(x["entitlement"],"unverified")
if __name__=="__main__": unittest.main()
