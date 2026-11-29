# Global Stock Simulator API v1.1.0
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

\n# Phase 2 — Market Data API\n\n- `GET /markets/exchanges` — seeded exchange reference list.\n- `GET /markets/instruments?q=AAPL&exchange=XNAS&limit=100` — starter catalogue; not a complete global security master.\n- `GET /markets/quotes` — latest provider/fixture quotes with `data_status`, `source`, `observed_at` and refresh status. Public sources are best-effort; fixtures remain labelled `demo`.\n- `GET /markets/quote/AAPL` — latest stored quote for a symbol.\n- `GET /markets/candles?symbol=AAPL&interval=1d` — candles for `1m`, `5m` or `1d`; Yahoo Finance fallback is labelled `delayed`.\n- `GET /markets/fx` — FX rates (empty until provider ingestion).\n- `GET /markets/providers` — provider and entitlement state.\n- `POST /admin/marketdata/demo-ingest` — owner-only synthetic fixture ingestion; responses are always labelled `demo`.\n- `GET /admin/marketdata/providers` — owner-only provider status.\n\nNo licensed vendor credentials or exchange entitlements have been provided. Tencent QT is used for the currently mapped A/HK/US quote symbols and labelled `real_time`; Yahoo Finance Chart is used as a delayed fallback for supported mapped exchanges. Coverage is not a complete global security master and these public sources have no SLA. This version offers polling APIs, not an operational WebSocket stream. Synthetic demo quotes are not real prices and must not be used for financial decisions or as real-market simulation fills.\n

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
\n\n## v1.0.0 provider response semantics\n\n- Quote and candle records carry source and `data_status`; public provider records are not exchange-authorized.\n- Tencent public QT data is labelled `unverified` because exchange entitlement and redistribution rights are not established; it is rejected for normal paper-trade fills. Yahoo Finance data is `delayed`; synthetic fixtures remain `demo`.\n- News RSS records preserve `canonical_url`, provider source, `published_at`, `observed_at` and `data_status=delayed`. RSS fetch results are cached for five minutes.\n- Candle fallback supports `1m` (Yahoo 1-day range), `5m` (5-day range) and `1d` (1-month range); Yahoo availability and intraday history limits apply.\n

## v1.1.0 latest-available quotes

- `GET /markets/quotes` — refreshes a conservative batch and returns current stored quote snapshots. When Twelve Data is configured, the route requires a Bearer token or valid web session. The response includes `data_status`, `source`, `observed_at`, `refresh` and safe `provider_health` details.
- `GET /markets/providers` — returns provider configuration and entitlement diagnostics without returning credentials. Provider-backed calls require authentication when the Twelve Data key is configured.
- Twelve Data `/quote` requests are qualified by the instrument's four-character MIC code. The API key is sent in the `Authorization: apikey …` header, never in the URL.
- Default status is `delayed`. `real_time` is only permitted when both `GSS_TWELVE_DATA_ENTITLEMENT=real_time` and `GSS_TWELVE_DATA_REALTIME_ENTITLEMENT_VERIFIED=true` are set after verifying the exact exchange entitlement and display rights.
- Default polling is 5 quotes every 900 seconds; the batch rotates through active starter instruments. Configure `GSS_TWELVE_DATA_POLL_SECONDS` and `GSS_TWELVE_DATA_MAX_QUOTES_PER_REFRESH` only after reviewing the vendor plan and quota.
- REST polling is not a WebSocket stream. A successful API key or response does not prove permission to display or redistribute real-time exchange data.
