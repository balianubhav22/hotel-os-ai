# Security, Deployment & Integrations Guide

## Security Controls Implemented
- Passwords hashed with OWASP `scrypt` (`n=16384, r=8, p=1`, random 16-byte salt, constant-time compare).
- Revocable server-side sessions (`user_sessions.jti`) checked on every authenticated request.
- Role-based permission checks on every private API endpoint (`403 Forbidden` enforced server-side).
- Public self-registration (`/auth/register`) locked automatically once the first employee exists.
- Sensitive guest ID numbers encrypted with Fernet symmetric encryption; masked when displayed; hidden from non-authorized roles.
- Razorpay payment verification requires server-side HMAC-SHA256 signature verification; frontend success messages are never trusted.
- AI agents cannot run raw SQL, delete records, or execute refunds.
- **Action required before production**: Replace all default seed passwords, set strong random `SECRET_KEY` and `ENCRYPTION_KEY`, switch `DATABASE_URL` to PostgreSQL 15, enable HTTPS/TLS reverse proxy, and configure automated backups (`python -m app.backup`).

## External Integrations (Honest Adapter Status)
Configure credentials via `.env` or Settings → Integrations (stored Fernet-encrypted):
- `LLM_API_KEY` / `LLM_MODEL` / `LLM_BASE_URL` (OpenAI-compatible endpoint)
- `RAZORPAY_KEY_ID` / `RAZORPAY_KEY_SECRET` / `RAZORPAY_WEBHOOK_SECRET`
- `WHATSAPP_ACCESS_TOKEN` / `WHATSAPP_PHONE_NUMBER_ID` / `WHATSAPP_VERIFY_TOKEN` / `WHATSAPP_APP_SECRET`
- `VOICE_PROVIDER` / `VOICE_API_KEY` / `VOICE_WEBHOOK_SECRET`
- `SMTP_HOST` / `SMTP_PORT` / `SMTP_USERNAME` / `SMTP_PASSWORD` / `SMTP_FROM_EMAIL`
- `SMS_PROVIDER` / `SMS_API_KEY` / `SMS_SENDER_ID`
