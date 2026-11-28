# v0.7.0 Security & Operations baseline

## Added, testable primitives
- TOTP generation and verification, CSRF token comparison, provider-neutral one-time token issuing with a console-only development provider, and a replaceable fixed-window rate-limiter interface.
- PostgreSQL custom-format logical backup and restore wrappers around pg_dump / pg_restore. Restore is destructive only with explicit --clean.
- Unit tests cover TOTP, CSRF, provider contract, limiter windows, and backup command construction.

## Production integration gates
These primitives alone do not complete production identity management. Before public production use, persist TOTP secrets encrypted at rest, add recovery codes and administrator enrollment/revocation UX, persist and transactionally consume email tokens, bind cookie sessions to server-side revocation, and enforce CSRF on every cookie-authenticated mutation. Bearer Authorization remains a separate API authentication mechanism.
- Console provider is development-only; it does not send email. A real provider adapter and verified sender domain are external dependencies.
- Backups require PostgreSQL client tools and GSS_DATABASE_URL. CI mocks command execution; it cannot prove a managed database restore. Run encrypted backups and restore drills in staging.
- In-memory limiter is single-process only. Multi-instance production requires a shared Redis/Valkey or PostgreSQL implementation.
- Health/readiness endpoints and their database semantics require live service acceptance tests before production.
- No real market/news feeds, public deployment, or paid infrastructure are included.
