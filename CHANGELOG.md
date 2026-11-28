## v0.7.0 — Cookie session & operations baseline (candidate)
- Added persistent server-side web sessions with HttpOnly, SameSite=Lax cookies and database expiry/revocation; the raw session secret is never stored.
- Added double-submit CSRF cookie/header validation for cookie-authenticated POST routes; Bearer API authentication remains supported without CSRF changes.
- Switched the public Web client and admin console away from localStorage bearer-token storage to same-origin cookie sessions.
- Added /ready database connectivity probe and HTTP integration tests for cookie flags, CSRF rejection/acceptance, readiness and Bearer compatibility.
- Retained provider-neutral TOTP/email primitives and PostgreSQL backup tooling. Persistent MFA enrollment/challenge and persisted one-time email workflows are deferred to v0.8.0.

## v0.6.0 — PostgreSQL persistence candidate
- Added an optional psycopg v3 adapter while retaining SQLite for local development.
- Added compatibility translation for project schema initialization, placeholders, generated IDs and idempotent inserts.
- Added account, position and order row locks for PostgreSQL trading/adjustment transactions.
- Added versioned, idempotent schema migration tracking (`schema_migrations`).
- Added CI integration tests against a real PostgreSQL 17 service; SQLite tests remain enabled.
- Production mode now requires `GSS_DATABASE_URL` and refuses SQLite fallback.
- Added a one-time, fail-closed SQLite-to-PostgreSQL data transfer utility and PostgreSQL 17 CI coverage for historical account, ledger, quote, trade and news migration.
- Candidate is still not approved for public deployment: actual Supabase import/staging, shared rate limiting, session hardening, account verification/MFA, backups and monitoring remain outstanding.

## v0.5.1 — Production hardening candidate
- Added production fail-closed checks for strong token secrets and bootstrap owner credentials.
- Added configurable CORS allow-list, basic per-IP/per-route throttling, and security response headers.
- Honored Render PORT and public service binding.
- Added production deployment gates; PostgreSQL support and migration are still required before any public deployment.
- Added GitHub Actions Python compilation and unit/integration test workflow.
- Candidate is not approved for public deployment until CI passes and PostgreSQL adapter/migration are implemented and tested.

# Changelog
## v0.3.0 — Phase 3 paper trading engine
- Added atomic cash-equity market/limit order submission and order ownership checks.
- Added positions, trade executions, fee accounting, realized P/L on sells, cash ledger entries and portfolio/order/trade APIs.
- Fixed SQLite connection lifecycle to commit/rollback and close connections reliably.
- Added owner-configurable commission in basis points (default 10 bps = 0.10%).
- Normal matching rejects demo/untrusted quotes; explicit test-only flag exists only in the internal service function and is not exposed through public API.
- Cross-currency trading remains disabled until licensed FX rates are connected.
- Limit orders can rest and be cancelled; continuous matching on subsequent quote ticks is not yet implemented.

## v0.2.0 — Phase 2 global market data foundation
- Added 10 exchange references and a starter instrument catalogue.
- Added quote, candle, FX and provider tables.
- Added market read APIs and owner-only labelled demo ingestion.
- Licensed live feeds, full global security master and WebSocket streaming remain pending provider selection and entitlements.

## v0.1.0
- Initial runnable API foundation, public registration/login, role hierarchy, configurable CNY 1,000,000 virtual capital, isolated accounts and audited cash ledger.

## v0.4.0 — Phase 4: Global Financial News Center
- Added attributed news-source registry and license-status controls.
- Added news, company-announcement, earnings, macro and analysis article records.
- Added symbol association, canonical URL deduplication, moderation workflow and public read APIs.
- Publication requires active source, cleared license status and explicit reviewer verification.
- No external news provider or crawler is connected; no synthetic news is presented as real.


## v0.5.0 — Multiplatform Clients & Admin Console
- Added responsive same-origin Web client for account, market catalogue, news, paper orders, portfolio and order history.
- Added owner/admin console for user roles, virtual-capital defaults, source registration and news moderation.
- Added owner_multi role-management endpoints, active-owner guardrails and administrative audit events.
- Added Android WebView client shell with configurable server URL and Android Studio project.
- Added static asset serving from the backend.
- Licensed market feed remains disconnected; demo fixtures remain clearly labelled and cannot be used for public trading fills.
