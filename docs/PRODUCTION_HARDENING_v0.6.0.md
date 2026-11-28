# Global Stock Simulator v0.6.0 — PostgreSQL persistence and production hardening candidate

## Deployment target
- Render region: Singapore
- Initial plan: Free only
- No paid resources may be provisioned without explicit user approval.

## Security changes in this branch
- Production startup rejects missing/weak token secrets.
- Production startup requires a bootstrap owner email and a 16+ character owner password.
- Production startup requires `GSS_DATABASE_URL` and refuses SQLite fallback.
- PostgreSQL adapter, row-level trading locks and versioned schema migrations are implemented and pass CI integration against PostgreSQL 17.
- CORS is no longer wildcarded in production; configure GSS_ALLOWED_ORIGINS as a comma-separated allow-list. Same-origin requests remain supported.
- Basic per-IP/per-route request throttling is applied.
- Security response headers are added.
- Render's PORT is honored and the service binds to 0.0.0.0 in Render.

## Explicit production blockers
This branch is not deployable to the public internet until all of the following are completed:
1. Run and independently reconcile the SQLite historical-data transfer utility against the actual Supabase target, then perform staging acceptance.
2. Production-grade rate limiting shared across instances (the in-process limiter here is only a safety baseline).
3. Secure browser session/token storage, email verification, password recovery and privileged-account MFA.
4. Automated tests on the exact final release commit and a successful staging health/auth/trading smoke test.
5. Backup/restore and monitoring validation.

## Data truthfulness
No licensed market-data or news provider is configured. No synthetic quote or news fixture may be presented as live data. A public deployment is a paper-trading application only until licensed feeds are integrated.

## Release status
Candidate only. Do not approve public deployment yet. PostgreSQL adapter and schema-migration CI pass, but historical data transfer, security hardening, backup/restore, monitoring and staging acceptance remain incomplete.
