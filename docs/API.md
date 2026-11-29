# Global Stock Simulator API v1.2.0
Base URL `http://127.0.0.1:8080`; JSON; protected routes require `Authorization: Bearer <token>`.

- `GET /health` — public health/version status.
- `POST /auth/register` — body `{"email":"user@example.com","password":"at-least-12-characters"}`. Creates role `user`, independent CNY account and initial funding ledger entry; returns bearer token.
- `POST /auth/login` — body `{"email":"...","password":"..."}`; returns bearer token.
- `GET /me` — current user and own account.
- `GET /account` — own account only.
- `GET /ledger` — up to 100 newest entries for own account.
- `GET /admin/config/capital` — owner only; returns default capital in CNY fen.
- `POST /admin/config/capital` — owner only; body `{"amount_minor":100000000}`. 100,000,000 fen = CNY 1,000,000.00. Applies to future accounts only.
- `GET /admin/users` — admin or higher; lists up to 500 user profiles.
- `POST /admin/users/adjust-cash` — admin or higher; body `{"user_id":12,"amount_minor":50000,"reason":"approved simulation grant"}`. Integer fen; all changes ledgered; positive grants owner-only.

Errors: 400 invalid input, 401 authentication failure, 403 insufficient role, 404 missing resource, 409 duplicate registration. Roles: owner > super_admin > admin > user. Public registration always yields user. No public role escalation.

Money is integer minor units (CNY fen), never floating point. The service has subsequent market, paper-trading, news and client modules documented below. MFA, email verification, rate limiting and password recovery are not yet implemented.

\n# Phase 2 — Market Data API\n\n- `GET /markets/exchanges` — seeded exchange reference list.\n- `GET /markets/instruments?q=AAPL&exchange=XNAS&limit=100` — starter catalogue; not a complete global security master.\n- `GET /markets/quotes` — latest provider/fixture quotes with `data_status`, `source`, `observed_at` and refresh status. Public sources are best-effort; fixtures remain labelled `demo`.\n- `GET /markets/quote/AAPL` — latest stored quote for a symbol.\n- `GET /markets/candles?symbol=AAPL&interval=1d` — candles for `1m`, `5m` or `1d`; Yahoo Finance fallback is labelled `delayed`.\n- `GET /markets/fx` — FX rates (empty until provider ingestion).\n- `GET /markets/providers` — provider and entitlement state, including safe provider diagnostics.\n- `POST /admin/marketdata/demo-ingest` — owner-only synthetic fixture ingestion; responses are always labelled `demo`.\n- `GET /admin/marketdata/providers` — owner-only provider status.\n\nNo exchange-specific real-time entitlements or redistribution rights have been verified. Twelve Data can be configured with an API key, but its quotes default to `delayed` until the operator verifies each exchange entitlement. Tencent public QT is used for currently mapped A/HK/US quote symbols and labelled `unverified`; these quotes are display-only and cannot be used for normal paper-trade fills. Yahoo Finance Chart is used as a delayed fallback for supported mapped exchanges. Coverage is not a complete global security master and these public sources have no SLA. This version offers polling APIs, not an operational WebSocket stream. Synthetic demo quotes are not real prices and must not be used for financial decisions or as real-market simulation fills.\n

# Phase 3 — Paper Trading
All routes below require a bearer token unless marked owner-only. Amounts are integer minor units; `quantity` is a positive integer number of shares.

- `POST /trading/orders` — body `{"symbol":"600519","side":"buy","quantity":10,"order_type":"market"}`. Limit example adds `"order_type":"limit","limit_price":"1500.00"`. Public API rejects synthetic `demo` quotes and all untrusted statuses. Returns fill details or `status=open` for a non-crossing limit.
- `GET /trading/orders` — current user's latest 100 orders.
- `POST /trading/orders/cancel` — body `{"order_id":123}`; only own open orders can be cancelled.
- `GET /trading/trades` — current user's latest 200 executions, including source/status, fees and realized P/L.
- `GET /trading/portfolio` — cash and positions. Multi-currency totals are not consolidated.
- `GET /admin/trading/config` — owner-only fee and trading capability configuration.
- `POST /admin/trading/config` — owner-only body `{"fee_bps":10}`. 10 bps = 0.10%; allowed range 0–1000 bps.

Limit orders are not automatically matched on later quote updates and do not reserve cash/shares. Cross-currency orders are disabled. The system is simulation-only and has no real-money brokerage execution.

## Global financial news center (v0.4.0)

Public (published records only):
- `GET /news/articles?symbol=AAPL&category=market_news&article_type=news&q=...&limit=50`
- `GET /news/article/{id}`

Admin (`admin`, `super_admin`, or `owner`):
- `GET /admin/news/articles?status=draft` — list records by moderation state
- `GET /admin/news/sources` — list registered sources
- `POST /admin/news/sources` — create an attributed source
- `POST /admin/news/sources/status` — activate/deactivate and/or update license status
- `POST /admin/news/articles` — create a draft with `title`, `canonical_url`, optional `source_id`, `summary`, `body`, `category`, `article_type`, `symbol`, `exchange_code`, `published_at`.
- `POST /admin/news/articles/moderate` — `{ "article_id": 1, "status": "published", "verify_source": true }`

Publishing is blocked unless the source is active, its license status is `licensed` or `public_domain`, and the reviewer explicitly sets `verify_source=true`. This is an application control, not legal verification. No live news provider is configured.


# Phase 5 — Multiplatform Clients & Admin Console

Static same-origin pages: `GET /` (Web client), `GET /admin-ui` (management console), `/assets/*` (CSS/JS). The clients call the existing JSON API and use bearer tokens.

Additional administration routes:
- `GET /admin/owners` — owner-only list of active and inactive owner accounts.
- `POST /admin/users/role` — owner-only body `{"user_id":12,"role":"owner|super_admin|admin|user"}`. Role changes are written to `admin_audit`. The service blocks demoting the last active owner and prevents an owner removing their own owner role.
- `POST /admin/users/status` — admin or higher body `{"user_id":12,"status":"active|suspended"}`. Non-owner admins may only manage ordinary user accounts. The service blocks suspending the last active owner and self-suspension.
- `GET /admin/audit` — owner-only latest administrative role/status events.

Android project: `android/` (Kotlin + Jetpack Compose Material 3, JDK 17, compile SDK 34). It is a native client without WebView. Bearer tokens are stored with EncryptedSharedPreferences; the API base URL is configurable. Build with `gradle --no-daemon -p android assembleDebug`.

Design system: deep navy institutional-finance layout, cyan accent, compact data tables, restrained status colors and responsive mobile breakpoints. The same-origin clients are a functional development UI, not a final audited production frontend.
\n\n## v1.0.0 provider response semantics\n\n- Quote and candle records carry source and `data_status`; public provider records are not exchange-authorized.\n- `real_time` is reserved for Twelve Data only after exchange-specific entitlement verification; Tencent public QT is `unverified`; Yahoo Finance data is `delayed`; synthetic fixtures remain `demo`.\n- News RSS records preserve `canonical_url`, provider source, `published_at`, `observed_at` and `data_status=delayed`. RSS fetch results are cached for five minutes.\n- Candle fallback supports `1m` (Yahoo 1-day range), `5m` (5-day range) and `1d` (1-month range); Yahoo availability and intraday history limits apply.\n

## v1.1.0 — Optional global market-data provider

- Configure `GSS_TWELVE_DATA_API_KEY` as a hosting secret to enable Twelve Data REST quote and candle requests. The key is never returned by the API.
- Quote snapshots and `1m`, `5m`, `1d` candles are normalized to the simulator schema. Unsupported intervals are rejected.
- `GSS_TWELVE_DATA_ENTITLEMENT` defaults to `delayed`. Set it to `real_time` only after verifying the vendor account's exchange-by-exchange real-time entitlement and display rights; an API key alone is not proof of entitlement.
- Twelve Data failures on quote snapshots fall back to the existing Tencent/Yahoo adapters. Candle requests fall back to Yahoo if Twelve Data returns no bars.
- `GET /markets/providers` includes `provider_health.twelve_data.configured`, `entitlement`, `transport`, plus explicit false flags for WebSocket and licensed global feed status.
- This integration does not yet synchronize a complete global security master or provide WebSocket streaming. Provider coverage, quotas and redistribution rights depend on the account and contract.


## v1.1.0 — Global catalog discovery and exchange-aware data

- `GET /markets/exchanges?country=United%20States` — provider exchange reference catalog when Twelve Data is configured; otherwise returns the local starter exchanges. Response includes `source`, `data_status=reference`, and `complete_universe`.
- `GET /markets/search?q=Apple&limit=40` — search Twelve Data's global symbol directory (1 provider search request, cached for up to six hours). Without a configured key, searches only the local starter catalog. Search results are reference data, not quotes.
- `POST /markets/instruments/import` — authenticated user route; body `{"symbol":"AAPL","exchange_code":"XNAS"}`. Requires an exact symbol and exchange match, imports the instrument into the shared security master, and attempts a one-symbol quote refresh. If the provider returns multiple listings for the symbol, the caller must choose the exchange MIC. Existing starter symbols can be opened without a provider key.
- `GET /markets/market-state?exchange=XNAS` — provider exchange state when configured; results are cached for 60 seconds. Unavailable provider state is returned as unavailable; the server does not infer market-open status from local time.
- `GET /markets/quote/{symbol}?exchange=XNAS` — optional MIC qualifier for duplicate tickers.
- `GET /markets/candles?symbol=AAPL&exchange=XNAS&interval=1m` — optional MIC qualifier; response preserves per-candle source and data status, and returns chronological points.
- `GET /admin/marketdata/usage` — owner-only provider usage and plan diagnostic. The API key is never returned.
- `POST /trading/orders` accepts optional `exchange_code` so identical tickers on different exchanges resolve to the selected instrument.

Twelve Data is called with its documented `Authorization: apikey …` header; the key is not placed in URLs or returned in responses. REST quote and candle access requires `GSS_TWELVE_DATA_API_KEY`. The adapter defaults to `GSS_TWELVE_DATA_ENTITLEMENT=delayed`. Set it to `real_time` only after verifying the specific exchange real-time entitlement and data-display rights in the provider account. A successful API call or API key does not itself prove entitlement.

The provider's exchange list includes symbols and exchanges allowed by the account plan. Global search is demand-driven, not a full local mirror: only selected/imported securities are added to the simulator's local database. This build still uses REST polling, not a connected WebSocket stream. It does not provide universal global coverage, quote redistribution rights, continuous matching of resting limit orders, or real-money brokerage execution.


### Polling budget and stale-trade protection

- When Twelve Data is configured, quote polling defaults to 2,400 seconds (40 minutes) and 16 securities per refresh batch. The batch rotates through the active instrument catalogue so a large imported universe is refreshed over multiple cycles. Override with `GSS_TWELVE_DATA_POLL_SECONDS` and `GSS_TWELVE_DATA_MAX_QUOTES_PER_REFRESH` after checking the plan's API credits.
- This is a conservative REST-polling default for limited plans, not a real-time stream. Basic plan daily request limits and endpoint weights still apply to symbol search, candles, exchange state and exchange catalog requests.
- Paper trading checks the quote's server receive timestamp. Defaults: real-time quotes max age 3,600 seconds, delayed quotes 86,400 seconds, end-of-day quotes 604,800 seconds. Older or timestamp-less quotes are rejected before a fill. Tune with `GSS_REALTIME_MAX_AGE_SECONDS`, `GSS_DELAYED_MAX_AGE_SECONDS`, and `GSS_EOD_MAX_AGE_SECONDS`.
- The exchange-qualified `exchange_code` is used for import, quote lookup, K-line lookup and paper-order selection so duplicate symbols across venues do not accidentally resolve to the first record.


### Provider endpoint protection and request caching

When Twelve Data is configured, provider-backed catalog search, exchange catalog, exchange market state, quotes and candles require an authenticated user session or Bearer token. Provider endpoints are throttled per client IP by `GSS_PROVIDER_API_PER_MINUTE` (default 20 requests/minute); the normal API limiter still applies. Local starter-catalog search and exchange-list fallback remain available without a vendor key.

Candle responses are cached by symbol, exchange MIC and interval (45 seconds for 1m, 120 seconds for 5m, and 900 seconds for 1d). Single-instrument import quote refresh has a 60-second cooldown. Owner-only API usage diagnostics are cached for 10 minutes. These controls reduce accidental quota exhaustion but do not replace vendor-plan limits or a production distributed cache.


# Phase 6 — Pro market terminal and detailed market data (v1.2.0)

All market-detail routes below require an authenticated Bearer token when a Twelve Data key is configured. Supply the exact exchange MIC so duplicate tickers cannot be confused.

- `GET /markets/snapshot?symbol=AAPL&exchange=XNAS` — one-instrument snapshot and refresh. Returns instrument identity, the latest quote and available provider fields: price, bid/ask, day open/high/low, previous close, volume, average volume, 52-week range, source, data status, observed timestamp and server receive timestamp. A provider failure returns an unavailable state and error detail, not a fabricated quote.
- `GET /markets/candles?symbol=AAPL&exchange=XNAS&interval=1d` — chronological OHLCV series. Supported Twelve Data mappings are 1m, 5m, 15m, 30m, 1h, 4h, 1d and 1w; Yahoo fallback is limited to its supported intervals. Unsupported intervals are returned unavailable and are never silently substituted.
- `GET /markets/technicals?symbol=AAPL&exchange=XNAS&interval=1d&indicator=rsi&period=14` — on-demand indicator series. Allow-listed indicators: `sma`, `ema`, `rsi`, `macd`, `bbands`, `atr`, `adx`, `obv`, and `vwap`. Response includes the provider series, source, data status, observation timestamp and availability. Provider plan/endpoint errors produce `available=false`.
- `GET /markets/fundamentals?symbol=AAPL&exchange=XNAS&type=profile` — on-demand company datasets. Supported types: `profile`, `statistics`, `income_statement`, `balance_sheet`, `cash_flow`, `dividends`, `earnings`, `recommendations`, and `price_target`. Statements accept `period=quarterly|annual` and `limit=1..20`. Data is cached by endpoint/query; source, availability and provider error are preserved. Availability is dependent on vendor plan, exchange and instrument coverage.
- `GET /markets/depth?symbol=AAPL&exchange=XNAS` — best bid/ask snapshot only when the quote provider supplies bid/ask. `level2_supported=false` is always explicit in this release; sizes are null and no order-book queue is invented. This endpoint is not a full Level 2 order book.
- `GET /markets/movers?direction=gainers&limit=20` or `direction=losers` — rank by change percentage only among locally imported instruments with a latest quote. Returns `complete_universe=false`; it is not a full exchange-wide or global ranking.
- `GET /markets/quotes`, `GET /markets/quote/{symbol}?exchange=XNAS`, `GET /markets/exchanges`, `GET /markets/search`, and `GET /markets/market-state` remain available from earlier phases.

The Android market detail screen uses these routes for quote summary, candlestick OHLC/volume visualization, MA overlays, selected-candle values, technical indicator series, company profile/statistics and financial tabs. Local MA/RSI summaries are labelled as calculations from retrieved candle data; they are not a provider recommendation or a trading signal.

## Data integrity limits

- Twelve Data quote status defaults to `delayed`. Set `GSS_TWELVE_DATA_ENTITLEMENT=real_time` only after verifying exchange-specific real-time entitlement and display rights with the provider.
- Tencent public QT remains `unverified` and display-only; Yahoo Finance remains `delayed`. Unverified data cannot be used for ordinary simulated fills.
- No full Level 2 order book, depth-by-price queue, order-by-order tape, exchange-authorized live depth, broker execution, or WebSocket streaming is enabled in v1.2.0.
- Fundamentals and technical indicators may be unavailable under the current provider plan. The API and client show an explicit unavailable state rather than filling gaps with sample values.
- Market movers cover only locally imported instruments; they do not represent a complete global market universe.
