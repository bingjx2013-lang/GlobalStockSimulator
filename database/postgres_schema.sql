-- LEGACY REFERENCE SNAPSHOT ONLY (pre-v0.6.0); not applied by the application.
-- Runtime schema source of truth: gss/database.py + gss/migrations.py.
-- Do not apply this file to a v0.6.0 database.
CREATE TABLE users(id BIGSERIAL PRIMARY KEY,email TEXT NOT NULL UNIQUE,password_hash TEXT NOT NULL,role TEXT NOT NULL CHECK(role IN ('owner','super_admin','admin','user')),status TEXT NOT NULL DEFAULT 'active',created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT NOT NULL,updated_by BIGINT REFERENCES users(id),updated_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE virtual_accounts(id BIGSERIAL PRIMARY KEY,user_id BIGINT NOT NULL UNIQUE REFERENCES users(id),currency CHAR(3) NOT NULL DEFAULT 'CNY',cash_minor BIGINT NOT NULL CHECK(cash_minor>=0),created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE ledger(id BIGSERIAL PRIMARY KEY,account_id BIGINT NOT NULL REFERENCES virtual_accounts(id),event_type TEXT NOT NULL,amount_minor BIGINT NOT NULL,currency CHAR(3) NOT NULL,balance_after_minor BIGINT NOT NULL,actor_user_id BIGINT REFERENCES users(id),reason TEXT NOT NULL,created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX idx_ledger_account ON ledger(account_id,id DESC);
INSERT INTO settings(key,value) VALUES('default_capital_minor','100000000') ON CONFLICT(key) DO NOTHING;

-- Phase 2 market-data reference and quote storage
CREATE TABLE exchanges(code TEXT PRIMARY KEY,name TEXT NOT NULL,country TEXT NOT NULL,timezone TEXT NOT NULL,currency CHAR(3) NOT NULL,status TEXT NOT NULL DEFAULT 'planned');
CREATE TABLE instruments(id BIGSERIAL PRIMARY KEY,symbol TEXT NOT NULL,name TEXT NOT NULL,exchange_code TEXT NOT NULL REFERENCES exchanges(code),asset_type TEXT NOT NULL DEFAULT 'equity',currency CHAR(3) NOT NULL,country TEXT NOT NULL,is_active BOOLEAN NOT NULL DEFAULT TRUE,UNIQUE(exchange_code,symbol));
CREATE INDEX idx_instruments_symbol ON instruments(symbol);
CREATE TABLE market_quotes(id BIGSERIAL PRIMARY KEY,instrument_id BIGINT NOT NULL REFERENCES instruments(id),price NUMERIC(24,8) NOT NULL,bid NUMERIC(24,8),ask NUMERIC(24,8),volume NUMERIC(28,4),change_pct NUMERIC(12,6),currency CHAR(3) NOT NULL,data_status TEXT NOT NULL,source TEXT NOT NULL,observed_at TIMESTAMPTZ NOT NULL,received_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX idx_quotes_instrument_time ON market_quotes(instrument_id,observed_at DESC);
CREATE TABLE market_candles(id BIGSERIAL PRIMARY KEY,instrument_id BIGINT NOT NULL REFERENCES instruments(id),interval TEXT NOT NULL,open NUMERIC(24,8) NOT NULL,high NUMERIC(24,8) NOT NULL,low NUMERIC(24,8) NOT NULL,close NUMERIC(24,8) NOT NULL,volume NUMERIC(28,4) NOT NULL,currency CHAR(3) NOT NULL,source TEXT NOT NULL,data_status TEXT NOT NULL,candle_time TIMESTAMPTZ NOT NULL,UNIQUE(instrument_id,interval,candle_time));
CREATE TABLE fx_rates(id BIGSERIAL PRIMARY KEY,base_currency CHAR(3) NOT NULL,quote_currency CHAR(3) NOT NULL,rate NUMERIC(24,12) NOT NULL CHECK(rate>0),source TEXT NOT NULL,data_status TEXT NOT NULL,observed_at TIMESTAMPTZ NOT NULL);
CREATE TABLE data_sources(id BIGSERIAL PRIMARY KEY,name TEXT NOT NULL UNIQUE,provider_type TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'disabled',entitlement TEXT NOT NULL DEFAULT 'unverified',last_success_at TIMESTAMPTZ,last_error TEXT);

-- Phase 3 paper-trading tables
CREATE TABLE trading_settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
INSERT INTO trading_settings(key,value) VALUES('fee_bps','10') ON CONFLICT(key) DO NOTHING;
CREATE TABLE positions(id BIGSERIAL PRIMARY KEY,account_id BIGINT NOT NULL REFERENCES virtual_accounts(id),instrument_id BIGINT NOT NULL REFERENCES instruments(id),quantity BIGINT NOT NULL CHECK(quantity>=0),avg_cost_minor BIGINT NOT NULL DEFAULT 0,updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),UNIQUE(account_id,instrument_id));
CREATE TABLE orders(id BIGSERIAL PRIMARY KEY,account_id BIGINT NOT NULL REFERENCES virtual_accounts(id),user_id BIGINT NOT NULL REFERENCES users(id),instrument_id BIGINT NOT NULL REFERENCES instruments(id),side TEXT NOT NULL CHECK(side IN ('buy','sell')),order_type TEXT NOT NULL CHECK(order_type IN ('market','limit')),quantity BIGINT NOT NULL CHECK(quantity>0),limit_price NUMERIC(24,8),status TEXT NOT NULL,filled_quantity BIGINT NOT NULL DEFAULT 0,avg_fill_price NUMERIC(24,8),fee_minor BIGINT NOT NULL DEFAULT 0,reject_reason TEXT,created_at TIMESTAMPTZ NOT NULL DEFAULT now(),updated_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX idx_orders_user ON orders(user_id,id DESC);
CREATE TABLE trades(id BIGSERIAL PRIMARY KEY,order_id BIGINT NOT NULL REFERENCES orders(id),account_id BIGINT NOT NULL REFERENCES virtual_accounts(id),instrument_id BIGINT NOT NULL REFERENCES instruments(id),side TEXT NOT NULL,quantity BIGINT NOT NULL,price NUMERIC(24,8) NOT NULL,gross_minor BIGINT NOT NULL,fee_minor BIGINT NOT NULL,net_minor BIGINT NOT NULL,realized_pnl_minor BIGINT NOT NULL DEFAULT 0,currency CHAR(3) NOT NULL,data_status TEXT NOT NULL,source TEXT NOT NULL,executed_at TIMESTAMPTZ NOT NULL);
CREATE INDEX idx_trades_account ON trades(account_id,id DESC);

CREATE TABLE IF NOT EXISTS admin_audit (id BIGSERIAL PRIMARY KEY, actor_user_id BIGINT REFERENCES users(id), action TEXT NOT NULL, target_user_id BIGINT REFERENCES users(id), details JSONB NOT NULL DEFAULT '{}'::jsonb, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS idx_admin_audit_time ON admin_audit(id DESC);
