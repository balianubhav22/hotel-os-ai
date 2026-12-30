# API Documentation

Interactive OpenAPI / Swagger UI is served live at `http://localhost:8000/api/docs` (ReDoc at `/api/redoc`).

Key endpoint groups under `/api/v1`:
- `/auth/*` — login, logout (session revocation), `/me`, password change, active sessions
- `/dashboard/*` — live KPIs, chart series, notifications
- `/hotel/*`, `/room-types`, `/rooms`, `/guests` — property config, GST slabs, room statuses, encrypted guest IDs
- `/reservations/*` — availability, atomic bookings, holds, check-in, check-out, room transfer, unified folio
- `/restaurant/*` — tables, categories, menu, POS orders, KDS status, post-to-folio, payment settlement
- `/banquet/*` — halls, packages, enquiries, overlap-proof bookings, printable quotations, expenses
- `/housekeeping/*`, `/maintenance/*`, `/inventory/*`, `/suppliers`, `/purchase-orders`, `/staff/*`
- `/finance/*`, `/payments/razorpay/*`, `/webhooks/razorpay`, `/reports/*`
- `/ai/*`, `/automation/*`, `/integrations`, `/webhooks/whatsapp`, `/qr-codes/*`, `/portal/*`, `/system/health`
