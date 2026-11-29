# Global Stock Simulator v1.1.0 — Native Android + Twelve Data quote preview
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
Twelve Data REST quotes are preferred when `GSS_TWELVE_DATA_API_KEY` is configured; the default entitlement is `delayed`. The UI shows the source and the provider observation time. A real-time label requires both `GSS_TWELVE_DATA_ENTITLEMENT=real_time` and `GSS_TWELVE_DATA_REALTIME_ENTITLEMENT_VERIFIED=true`, after exchange-by-exchange entitlement and display rights have been verified. A key alone never establishes real-time access or redistribution rights.
The default REST quote budget is 5 instruments per 15 minutes, rotating through the starter catalogue; this is a current-price preview, not a WebSocket stream. Quote refresh and provider access are server-side; the API key is never embedded in the Android APK. If Twelve Data is unavailable, Tencent public QT is labelled `unverified` and Yahoo Finance chart is labelled `delayed`. These public sources do not provide an exchange-authorized feed or SLA. Demo fixture quotes are synthetic and must never be represented as live prices. The instrument catalogue is only a starter sample. No continuous limit-order matching, market-hours/holiday calendar, corporate actions, short selling, margin, derivatives, licensed news provider or production deployment is included.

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


## v1.1.0 latest-available quote preview
- The backend uses Twelve Data `GET /quote` with the instrument MIC code when the server-side key is configured.
- Default entitlement is `delayed`; this accurately labels the latest available vendor quote unless real-time exchange permissions and display rights are independently verified.
- Real-time labelling requires both `GSS_TWELVE_DATA_ENTITLEMENT=real_time` and `GSS_TWELVE_DATA_REALTIME_ENTITLEMENT_VERIFIED=true`.
- Default polling is 5 instruments every 900 seconds (15 minutes), rotating the active starter catalogue. This is REST polling, not streaming.
- The API key stays in the hosting secret store and is sent in the provider Authorization header; it is never placed in the Android app or returned by diagnostics.
- The Android market list shows price, change, source, provider-observed time, and the data-status label.
