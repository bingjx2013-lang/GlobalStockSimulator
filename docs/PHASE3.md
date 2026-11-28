# Phase 3 — Paper Trading Engine

## Implemented
- SQLite trading schema: `trading_settings`, `orders`, `trades`, `positions`; transaction execution uses `BEGIN IMMEDIATE`.
- Buy/sell market orders; when bid/ask are supplied, buys execute against ask and sells against bid. Limit orders fill immediately only when crossing the relevant side of the latest quote, otherwise remain open.
- Order cancellation, user-scoped order history and trade history.
- Integer minor-unit cash accounting, configurable commission in basis points (default 10 bps), buy-side average cost and sell-side realized P/L including fees.
- Quote provenance/status is recorded on every trade. Only `real_time`, `delayed`, and `end_of_day` are accepted by the public order endpoint.
- Public API never enables demo matching. Test-only internal flag is used by unit tests.

## Explicit constraints
- Only cash equities; no shorting, margin, leverage or derivatives.
- Cross-currency orders are rejected until licensed FX conversion is available.
- Existing account currency is CNY; therefore non-CNY equities cannot currently be purchased from that account.
- No reservation of cash/shares for resting limit orders. No automatic re-evaluation when a new quote arrives. Cancel is available.
- Portfolio valuation and unrealized P/L currently only calculate for CNY-denominated holdings; multi-currency NAV awaits licensed FX rates.
- Trading calendar, lot-size/tick-size rules, venue-specific fees/taxes, corporate actions and market impact/slippage are not yet modeled.

## API
See `API.md` for request/response contracts.


## Database migration
SQLite migration is automatic at server startup: `init_trading()` creates missing trading tables and default fee setting without resetting existing users or cash balances. PostgreSQL target DDL is consolidated in `database/postgres_schema.sql`; apply it to a fresh target database in file order.
