# Phase 2 — Global market data centre (v0.2.0)

## Implemented
- Exchange reference catalogue for 10 major venues across North America, Asia, Europe and Australia.
- Starter sample instrument catalogue for API integration.
- Quote, candle, FX-rate and provider registry persistence.
- Public exchange, instrument, quote, candle, FX and provider read APIs.
- Owner-only synthetic demo quote ingestion. All rows are labelled `data_status=demo`, `source=demo-fixtures`.
- PostgreSQL target schema for market-data tables.

## Not yet implemented
- Licensed vendor integration: no provider contract, credentials or exchange display entitlements supplied.
- Complete global security master and full exchange listings.
- Real-time/delayed quote ingestion, FX ingestion and historical candle ingestion.
- Operational WebSocket streaming.
- News and company announcements.

## Licensed feed activation checklist
Select a vendor and confirm per-exchange real-time/delayed rights, redistribution/display rights, historical data rights, rate limits and commercial terms. Supply credentials through a secret manager, never source code. Implement a provider adapter that preserves source, observation timestamp and entitlement status.

## Verification
Run `python -m unittest discover -s tests -v`.
