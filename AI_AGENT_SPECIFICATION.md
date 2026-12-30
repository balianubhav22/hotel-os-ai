# AI Agent Specification

The Central AI Orchestrator routes EN/HI/PA requests across 9 specialized agents:
1. `receptionist` — hotel info, tariffs, availability, directions, KB docs, guest requests
2. `booking` — availability check, GST-inclusive quotes, explicit confirmation gate (`CONFIRM HOLD ROOM ...`), idempotent temporary holds
3. `whatsapp` — inbound/outbound WhatsApp Cloud API adapter with opt-in & shared inbox logging
4. `voice` — AI disclosure prefix, verified API answers, emergency/complaint human escalation
5. `restaurant` — menu, veg/non-veg filters, prep times
6. `banquet` — hall capacities, packages, date/slot availability
7. `housekeeping` — dirty rooms & turnover queue
8. `operations` — maintenance tickets & reorder thresholds
9. `analyst` — controlled read-only reporting APIs (explicitly distinguishes actual DB figures from forecasts)

All tool invocations are validated against per-agent allowlists and recorded in `ai_tool_executions`. Raw SQL and unauthorized financial actions are unconditionally blocked and escalated via `ai_escalations`.
