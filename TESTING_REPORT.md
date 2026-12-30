# Testing Report

Date: `2026-12-30` · Environment: Local Windows Python 3.12 + isolated temp SQLite DB (`backend/tests/test_hotel_os.py`).

## Automated End-to-End API Tests (9 / 9 Passed)
- `test_health_and_dashboard_real_data` — PASS (INR health check, live 18-room DB summary & 7-day chart series)
- `test_rbac_enforcement_and_session_logout` — PASS (Housekeeping blocked from Finance/Guests `403`, Chef blocked from Guests `403`, logout revokes JWT immediately `401`)
- `test_double_booking_prevention_and_idempotency` — PASS (Retry with same key returns same booking; overlapping dates return `409 Conflict`)
- `test_booking_hold_and_confirm_flow` — PASS (Room-scoped hold blocks overlapping booking `409`; hold reservation promoted cleanly via `POST /api/v1/reservations/{id}/confirm`)
- `test_full_checkin_room_service_folio_checkout_housekeeping_flow` — PASS (Check-in → room service posted once to folio → paneer recipe stock deducted accurately by `0.400 kg` → checkout blocked while balance due → paid → invoice generated → housekeeping task auto-created → inspected → room returns `available`)
- `test_banquet_overlap_prevention` — PASS (Full-day vs evening blocked `409`; morning same-day allowed `200`)
- `test_razorpay_hmac_verification` — PASS (Forged signature rejected `400`; genuine HMAC-SHA256 verified `200`)
- `test_ai_workforce_grounding_and_guardrails` — PASS (Business Analyst cites live DB and explicitly distinguishes actuals from forecasts; SQL/refund prompt blocked and escalated)
- `test_whatsapp_webhook_and_qr_portal_privacy` — PASS (Webhook verify token challenge works; Room 204 QR portal leaks zero guest names/IDs; QR towel request saved)

## Known Unverified / Pending External Tests
- PostgreSQL 15 multi-worker concurrency (`SELECT ... FOR UPDATE`) has not been executed locally because Docker/PostgreSQL are not installed on this machine.
- Live Razorpay, WhatsApp Business Cloud API, SIP Voice, SMTP, SMS, and external LLM calls await real API keys.
