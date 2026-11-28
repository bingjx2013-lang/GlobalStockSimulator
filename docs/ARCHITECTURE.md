# Phase 1 architecture
Runnable API: Python standard library HTTP server; password hashing: PBKDF2-HMAC-SHA256; signed expiring bearer token: HMAC-SHA256; local persistence: SQLite. PostgreSQL target schema is supplied separately.

Money is integer fen. New-user account creation and initial funding ledger write share a transaction. Every user account is isolated by authenticated identity. Default starting capital changes affect future registrations only. Admin cash adjustments require a reason and are recorded with actor and resulting balance.

Before public production launch: deploy behind HTTPS/reverse proxy; replace dev HTTP server with hardened production stack; migrate to PostgreSQL; set secret manager-backed keys; add rate limiting, email verification, MFA for privileged users, role invitation lifecycle, audit export, monitoring, backups/PITR, penetration test, legal/privacy review, and licensed market-data contracts.

## v0.5.0 client architecture

The responsive Web client and admin console are same-origin static assets served by `gss.server`. Both consume the existing REST API and share the same account/identity model. The Android application is a native WebView host with a configurable base URL; it does not fork the business logic or hold separate account state. The existing role enum supports multiple owner accounts; role changes are owner-only and recorded in `admin_audit`.
