# Global Stock Simulator v1.2.0 — Pro market terminal and rich market data
Runnable development backend for public registration, role-based administration, configurable virtual capital, market-data catalogue and a cash-equity paper-trading engine. Python 3.10+. SQLite is available for local development; psycopg v3 is used when `GSS_DATABASE_URL` selects PostgreSQL.

## v0.7.0 security operations candidate
See `docs/SECURITY_OPERATIONS_V0.7.md`. Cookie sessions, CSRF enforcement and `/ready` are integrated; persisted MFA/email workflows, shared rate limiting and staging acceptance remain outstanding.

## Public deployment
Live demo: <https://global-stock-simulator.onrender.com>

See `docs/DEPLOYMENT_RENDER.md` for a free Render web service plus PostgreSQL blueprint (`render.yaml`). The free Render database expires after 30 days; use Supabase or a paid database for durability. Do not expose a local development server directly to the public internet.

## Run locally
Set `GSS_OWNER_EMAIL`, `GSS_OWNER_PASSWORD` (at least 16 characters in production) and a strong `GSS_TOKEN_SECRET`, then run `python -m gss.server`. Default URL: `http://127.0.0.1:8080`. Set `GSS_HOST`, `GSS_PORT`, `GSS_DB` as needed. Do not expose this development server directly to the public internet.

Default new-user capital is `GSS_DEFAULT_CAPITAL_MINOR=100000000` (CNY fen = ¥1,000,000.00). This is virtual money only. Changing the default affects future accounts, not existing accounts.

## Database backends
- Local development defaults to SQLite (`GSS_DB=data/gss.sqlite3`).
- Set `GSS_DATABASE_URL` to a PostgreSQL connection URI to select PostgreSQL; install dependencies with `python -m pip install -r requirements.txt`.
- Startup applies the idempotent schema steps tracked in `schema_migrations`. Production mode (`GSS_ENV=production`) requires `GSS_DATABASE_URL` and refuses SQLite fallback.
- Do not commit database URLs or passwords. Use the Supabase connection string from its dashboard and store it as a protected hosting secret.
- The adapter and schema migrations are tested in CI against PostgreSQL 17. A one-time, fail-closed SQLite historical-data transfer utility is provided at `scripts/migrate_sqlite_to_postgres.py`; its transfer path is exercised by PostgreSQL 17 CI. Actual import into the project's Supabase instance and production staging validation have not been performed.

## SQLite to PostgreSQL transfer
Back up the source SQLite file first. Set `GSS_DATABASE_URL` to a fresh, empty PostgreSQL target, then run `python -m scripts.migrate_sqlite_to_postgres /path/to/gss.sqlite3`. The utility aborts if business tables in the target already contain rows or migration history exists; it is not an incremental merge tool.

## Tests
`python -m unittest discover -s tests -v`

## Phase 3 trading scope
- Market and limit orders; order list and cancellation.
- Immediate fills only when a current quote crosses; open limit orders are stored but are not automatically matched on future quote ticks yet.
- Positions, cash ledger, fees (default 10 bps), trade history and realized P/L on sells.
- Public trading API rejects `demo` and other untrusted quote statuses. The internal test suite can explicitly opt into demo fixtures.
- Cross-currency trading and portfolio consolidation are disabled until licensed FX rates are available. Current portfolio market value/unrealized P&L are only calculated for CNY-denominated holdings.

## Important limitations
Public best-effort adapters are available: Tencent public QT for supported China/Hong Kong/US symbols labelled `unverified` (display only; excluded from normal paper-trade fills), Yahoo Finance chart for other mapped markets labelled `delayed`, plus Yahoo Finance and Google News RSS. These are public unofficial sources, not exchange-authorized feeds or an SLA-backed service. Demo fixture quotes are synthetic and must never be represented as live prices. The instrument catalogue is only a starter sample. No continuous limit-order matching, market-hours/holiday calendar, corporate actions, short selling, margin, derivatives, WebSocket feed, licensed market/news provider or production deployment is included.

API reference: `docs/API.md`; phase details: `docs/PHASE3.md`; architecture and production gates: `docs/ARCHITECTURE.md`.

## Phase 5 clients and administration
- Open `/` for the responsive Web client; `/admin-ui` for the management console.
- Android client in `android/` is a native Kotlin + Jetpack Compose Material 3 app. Android screens do not embed WebView. API tokens are stored with EncryptedSharedPreferences. Default server: `https://global-stock-simulator.onrender.com`.
- Owner role can grant/revoke `owner`, `super_admin`, `admin`, and `user` roles. The service prevents demoting or suspending the last active owner and writes role/status changes to `admin_audit`.
- Public users register and authenticate through the existing API; Web clients use HttpOnly cookie sessions; external API clients may continue using Bearer tokens. The cookie session includes CSRF protection for POST requests.

## Phase 4 news center
See `docs/PHASE4.md` for API and moderation details. The news module is provider-neutral and currently accepts attributed admin-entered drafts; it does not scrape websites or claim a live news feed.

Phase 5 details: `docs/PHASE5.md`. Web client: `/`; administration console: `/admin-ui`; Android Studio project: `android/`.


## v1.0.0 native Android
- Kotlin + Jetpack Compose + Material 3, portrait-friendly dp layouts, navy/cyan visual system; WebView removed from Android.
- Bearer API compatibility with encrypted local token storage; configurable API base URL.
- Public quote/news provider adapters return source, data_status, observed_at and refresh status. Provider availability and symbol coverage are best-effort.
- Build: `gradle --no-daemon -p android assembleDebug`.


## v1.1.0 global market-data integration
- Optional Twelve Data REST quote, 1m/5m/1d candle, global symbol-search, exchange-catalog and market-state adapters. Configure `GSS_TWELVE_DATA_API_KEY` as a Render/server secret; never commit credentials.
- `GET /markets/search?q=...` searches the provider's global symbol directory; without a key it searches only the starter catalogue. `POST /markets/instruments/import` (authenticated) imports an exact symbol + exchange MIC into the shared database and attempts a single-symbol quote refresh.
- Android markets screen now supports global symbol lookup and import. It passes the exchange MIC through chart and paper-order APIs to prevent duplicate-ticker mix-ups.
- Quote snapshots and 1m/5m/1d candles are normalized into the simulator schema. Provider failures fall back to Tencent/Yahoo for quotes and Yahoo for candles.
- Twelve Data defaults to `delayed`. Set `GSS_TWELVE_DATA_ENTITLEMENT=real_time` only after independently confirming exchange-specific real-time entitlements and data-display rights; a key alone is not proof.
- `GET /markets/exchanges` returns the provider exchange directory when configured; `GET /markets/market-state` returns provider market state. `GET /admin/marketdata/usage` is owner-only and never returns API credentials.
- The local catalogue is expanded on demand, not mirrored in full. With Twelve Data configured, REST quote polling defaults to one batch of up to 16 instruments every 40 minutes, rotating through larger catalogues to conserve API credits. This is not tick-by-tick streaming; WebSocket access is a separate plan-gated follow-up. Paper-trade fills reject quotes older than their configured receive-age threshold. Continuous limit-order matching, licensed redistribution and live brokerage execution are not included.


## v1.2.0 — Pro market terminal and detailed analytics

- Android security detail is now a multi-panel market terminal: overview, interactive OHLC candlesticks, volume columns, MA5/MA20 overlays, selected-candle OHLCV values, technical indicators, company profile/statistics and financial statement tabs.
- New authenticated APIs: `GET /markets/snapshot`, `GET /markets/depth`, `GET /markets/movers`, `GET /markets/technicals`, and `GET /markets/fundamentals`.
- Quote snapshots expose available day open/high/low, previous close, bid/ask, volume, average volume and 52-week range fields supplied by the configured provider.
- Candle interval options are 1m, 5m, 15m, 1h, 1d and 1w when the configured provider/account supports them. Unsupported provider intervals return unavailable; they are not fabricated.
- Provider technical indicators include SMA, EMA, RSI, MACD, Bollinger Bands and ATR. Company data includes profile, statistics, dividends, earnings, price target/recommendations and income statement, balance sheet and cash-flow datasets when the vendor plan supports them.
- Gainers/losers are calculated only from locally imported instruments with available quotes; they are not presented as a complete exchange-wide leaderboard.
- The depth endpoint displays only available best bid/ask quotes. A complete Level 2 order book, queue sizes, time-and-sales tape and exchange-authorized depth feed are not connected in this release. The UI explicitly marks this limitation.
- All detail pages carry source, data status and observation time where supplied. Twelve Data defaults to delayed; public Tencent quotes remain unverified/display-only; Yahoo Finance remains delayed. No unverified or fabricated price/depth data is used for normal simulated fills.
