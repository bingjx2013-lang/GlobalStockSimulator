-- LEGACY REFERENCE SNAPSHOT ONLY (pre-v0.6.0); not applied by the application.
-- Runtime schema source of truth: gss/database.py + gss/migrations.py.
-- Do not apply this file to a v0.6.0 database.
-- PostgreSQL target schema for Phase 2
CREATE TABLE exchanges(code TEXT PRIMARY KEY,name TEXT NOT NULL,country TEXT NOT NULL,timezone TEXT NOT NULL,currency CHAR(3) NOT NULL,status TEXT NOT NULL DEFAULT 'planned');
CREATE TABLE instruments(id BIGSERIAL PRIMARY KEY,symbol TEXT NOT NULL,name TEXT NOT NULL,exchange_code TEXT NOT NULL REFERENCES exchanges(code),asset_type TEXT NOT NULL DEFAULT 'equity',currency CHAR(3) NOT NULL,country TEXT NOT NULL,is_active BOOLEAN NOT NULL DEFAULT TRUE,UNIQUE(exchange_code,symbol));
CREATE INDEX idx_instruments_symbol ON instruments(symbol);
CREATE TABLE market_quotes(id BIGSERIAL PRIMARY KEY,instrument_id BIGINT NOT NULL REFERENCES instruments(id),price NUMERIC(24,8) NOT NULL,bid NUMERIC(24,8),ask NUMERIC(24,8),volume NUMERIC(28,4),change_pct NUMERIC(12,6),currency CHAR(3) NOT NULL,data_status TEXT NOT NULL,source TEXT NOT NULL,observed_at TIMESTAMPTZ NOT NULL,received_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX idx_quotes_instrument_time ON market_quotes(instrument_id,observed_at DESC);
CREATE TABLE market_candles(id BIGSERIAL PRIMARY KEY,instrument_id BIGINT NOT NULL REFERENCES instruments(id),interval TEXT NOT NULL,open NUMERIC(24,8) NOT NULL,high NUMERIC(24,8) NOT NULL,low NUMERIC(24,8) NOT NULL,close NUMERIC(24,8) NOT NULL,volume NUMERIC(28,4) NOT NULL,currency CHAR(3) NOT NULL,source TEXT NOT NULL,data_status TEXT NOT NULL,candle_time TIMESTAMPTZ NOT NULL,UNIQUE(instrument_id,interval,candle_time));
CREATE TABLE fx_rates(id BIGSERIAL PRIMARY KEY,base_currency CHAR(3) NOT NULL,quote_currency CHAR(3) NOT NULL,rate NUMERIC(24,12) NOT NULL CHECK(rate>0),source TEXT NOT NULL,data_status TEXT NOT NULL,observed_at TIMESTAMPTZ NOT NULL);
CREATE TABLE data_sources(id BIGSERIAL PRIMARY KEY,name TEXT NOT NULL UNIQUE,provider_type TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'disabled',entitlement TEXT NOT NULL DEFAULT 'unverified',last_success_at TIMESTAMPTZ,last_error TEXT);


-- Phase 4: Global financial news center (PostgreSQL reference schema)
CREATE TABLE IF NOT EXISTS news_sources (
 id BIGSERIAL PRIMARY KEY, name VARCHAR(160) NOT NULL, homepage_url TEXT NOT NULL,
 license_status VARCHAR(20) NOT NULL DEFAULT 'unverified' CHECK(license_status IN ('unverified','licensed','public_domain','restricted')),
 active BOOLEAN NOT NULL DEFAULT FALSE, notes TEXT NOT NULL DEFAULT '', created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS news_articles (
 id BIGSERIAL PRIMARY KEY, source_id BIGINT REFERENCES news_sources(id), title VARCHAR(300) NOT NULL,
 summary TEXT NOT NULL DEFAULT '', body TEXT NOT NULL DEFAULT '', canonical_url TEXT NOT NULL UNIQUE,
 category VARCHAR(80) NOT NULL DEFAULT 'market_news', article_type VARCHAR(32) NOT NULL DEFAULT 'news'
 CHECK(article_type IN ('news','company_announcement','earnings','macro','analysis')),
 symbol VARCHAR(32) NOT NULL DEFAULT '', exchange_code VARCHAR(16) NOT NULL DEFAULT '',
 published_at TIMESTAMPTZ, retrieved_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
 status VARCHAR(16) NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','published','rejected','archived')),
 source_verification VARCHAR(16) NOT NULL DEFAULT 'unverified' CHECK(source_verification IN ('unverified','verified')),
 created_by BIGINT REFERENCES users(id), reviewed_by BIGINT REFERENCES users(id), reviewed_at TIMESTAMPTZ,
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_news_published ON news_articles(status,published_at DESC,id DESC);
CREATE INDEX IF NOT EXISTS idx_news_symbol ON news_articles(symbol,status,published_at DESC);
