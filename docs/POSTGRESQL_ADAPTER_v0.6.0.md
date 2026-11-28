# PostgreSQL adapter and schema migrations — v0.6.0 candidate

## Runtime selection
- Without `GSS_DATABASE_URL`, the application uses SQLite for local development.
- With `GSS_DATABASE_URL`, it loads psycopg v3 and uses PostgreSQL.
- `GSS_ENV=production` requires `GSS_DATABASE_URL`; SQLite fallback is rejected.
- Install the optional database driver with `python -m pip install -r requirements.txt`.

Use the exact PostgreSQL URI supplied by the Supabase Dashboard. Keep credentials in the hosting provider's secret/environment-variable manager. Require TLS (for Supabase connection URIs, use the dashboard-provided SSL configuration); do not place passwords in source control, build logs, or this document.

## Schema migration model
The application starts with the core account schema from `gss/database.py`, then runs the idempotent steps in `gss/migrations.py`:
1. `0001_core_accounts`
2. `0002_global_market_data`
3. `0003_paper_trading`
4. `0004_news_center`

Applied steps are recorded in `schema_migrations`. A step is marked complete only after its module initialization succeeds. Re-running completed steps is skipped; module schema creation itself uses idempotent DDL and seed inserts.

## Transaction and row-lock behavior
PostgreSQL paper-trading and administrator adjustment paths lock the affected account row. Position rows and cancellable order rows are locked during their respective transactions. This serializes balance changes for the same account and prevents concurrent buy/sell requests from acting on stale account/position state.

## Validation
GitHub Actions runs the existing SQLite suite and a separate PostgreSQL 17 service job. The PostgreSQL integration job exercises migration initialization, account creation and virtual funding, demo-only CNY stock fills, concurrent buys, open-limit cancellation, transaction rollback behavior, and news source/article moderation.

This candidate does not connect a licensed real-time market or news feed. Demo prices remain synthetic and are prohibited from normal public order matching.

## Not yet complete
- A one-time transfer utility now exists at `scripts/migrate_sqlite_to_postgres.py`; CI validates a legacy SQLite dataset copied into an isolated PostgreSQL 17 schema. Take a backup and use a fresh empty target; the utility is not an incremental merge tool.
- The actual Supabase project has not yet received the schema or any historical data; the transfer utility has not been run against the user's Supabase project.
- Production shared rate limiting, secure session/token storage, email verification, password recovery, privileged-account MFA, backup/restore validation, monitoring and staging acceptance remain blockers.
- No Render service has been created or deployed.
