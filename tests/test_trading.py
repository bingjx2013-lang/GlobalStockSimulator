import tempfile, unittest
from pathlib import Path
from gss.database import Database
from gss.marketdata import init_market_db, ingest_demo
from gss.trading import init_trading, submit_order, cancel_order, orders, portfolio, set_fee_bps

class TradingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.db=Database(str(Path(self.tmp.name)/'trade.sqlite3'))
        init_market_db(self.db); init_trading(self.db)
        self.user=self.db.register('trader@example.com','test-hash')
        ingest_demo(self.db)
    def tearDown(self): self.tmp.cleanup()
    def test_demo_quote_rejected_by_default(self):
        with self.assertRaisesRegex(ValueError,'Untrusted quote'):
            submit_order(self.db,self.user['id'],'600519','buy',1)
    def test_buy_sell_ledger_position_and_realized_pnl(self):
        buy=submit_order(self.db,self.user['id'],'600519','buy',10,allow_demo=True)
        self.assertEqual(buy['status'],'filled')
        p=portfolio(self.db,self.user['id']); self.assertEqual(p['positions'][0]['quantity'],10)
        sell=submit_order(self.db,self.user['id'],'600519','sell',4,allow_demo=True)
        self.assertEqual(sell['status'],'filled'); self.assertLess(sell['realized_pnl_minor'],0)  # buy/sell fees are included
        self.assertEqual(portfolio(self.db,self.user['id'])['positions'][0]['quantity'],6)
        self.assertEqual(len(orders(self.db,self.user['id'])),2)
    def test_insufficient_cash_rolls_back_order(self):
        with self.db.connect() as c: c.execute('UPDATE virtual_accounts SET cash_minor=1 WHERE user_id=?',(self.user['id'],))
        with self.assertRaisesRegex(ValueError,'Insufficient available cash'):
            submit_order(self.db,self.user['id'],'600519','buy',1,allow_demo=True)
        self.assertEqual(len(orders(self.db,self.user['id'])),0)
    def test_limit_resting_and_cancel(self):
        result=submit_order(self.db,self.user['id'],'600519','buy',1,'limit','0.01',allow_demo=True)
        self.assertEqual(result['status'],'open')
        self.assertEqual(cancel_order(self.db,self.user['id'],result['order_id'])['status'],'cancelled')
    def test_cross_currency_rejected(self):
        with self.assertRaisesRegex(ValueError,'Cross-currency'):
            submit_order(self.db,self.user['id'],'AAPL','buy',1,allow_demo=True)
    def test_fee_configuration(self):
        self.assertEqual(set_fee_bps(self.db,25),25)
        with self.assertRaises(ValueError): set_fee_bps(self.db,1001)

    def test_exchange_qualified_order_uses_correct_duplicate_symbol(self):
        with self.db.connect() as conn:
            conn.execute("INSERT INTO instruments(symbol,name,exchange_code,asset_type,currency,country,is_active) VALUES('DUPX','Duplicate XNYS','XNYS','Common Stock','CNY','China',1)")
            first=conn.execute("SELECT id FROM instruments WHERE symbol='DUPX' AND exchange_code='XNYS'").fetchone()["id"]
            conn.execute("INSERT INTO instruments(symbol,name,exchange_code,asset_type,currency,country,is_active) VALUES('DUPX','Duplicate XSHE','XSHE','Common Stock','CNY','China',1)")
            second=conn.execute("SELECT id FROM instruments WHERE symbol='DUPX' AND exchange_code='XSHE'").fetchone()["id"]
            conn.execute("INSERT INTO market_quotes(instrument_id,price,volume,currency,data_status,source,observed_at) VALUES(?,10,100,'CNY','delayed','test-provider','2026-11-28T10:00:00Z')",(first,))
            conn.execute("INSERT INTO market_quotes(instrument_id,price,volume,currency,data_status,source,observed_at) VALUES(?,20,100,'CNY','delayed','test-provider','2026-11-28T10:00:00Z')",(second,))
        result=submit_order(self.db,self.user["id"],"DUPX","buy",1,exchange_code="XSHE")
        self.assertEqual(result["status"],"filled")
        with self.db.connect() as conn:
            row=conn.execute("SELECT i.exchange_code,t.price FROM trades t JOIN instruments i ON i.id=t.instrument_id WHERE t.order_id=?",(result["order_id"],)).fetchone()
        self.assertEqual(row["exchange_code"],"XSHE")
        self.assertEqual(row["price"],"20.0")

    def test_stale_quote_rejected_before_fill(self):
        with self.db.connect() as conn:
            instrument=conn.execute("SELECT id FROM instruments WHERE symbol='600519'").fetchone()
            conn.execute("UPDATE market_quotes SET data_status='delayed',received_at='2000-01-01T00:00:00Z' WHERE instrument_id=?",(instrument["id"],))
        with self.assertRaisesRegex(ValueError,"Quote is stale"):
            submit_order(self.db,self.user["id"],"600519","buy",1)

if __name__=='__main__': unittest.main()
