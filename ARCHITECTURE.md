# Architecture

Three interconnected experiences share one FastAPI backend and relational database:
1. **Hotel Management Dashboard** (`/dashboard`, `/rooms`, `/reservations`, `/reception`, `/guests`, `/housekeeping`, `/maintenance`, `/pos`, `/kitchen`, `/inventory`, `/banquet`, `/finance`, `/reports`, `/staff`, `/qr`, `/settings`)
2. **Central AI Workforce** (`/ai`) — Intent orchestrator + 9 specialist agents invoking allowlisted, logged, idempotent Python tool functions.
3. **QR Code Guest Portal** (`/portal/[token]`) — Public mobile web experience exposing zero guest PII.

Real-time updates flow over `/api/v1/ws/{channel}` (`global`, `kitchen`) with automatic client query invalidation.
