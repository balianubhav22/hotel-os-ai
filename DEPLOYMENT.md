# Deployment, Environment & Integrations

See `docker-compose.yml` for single-command deployment with PostgreSQL 15 + Redis 7 + FastAPI + Next.js.
Copy `backend/.env.example` → `backend/.env` and `frontend/.env.example` → `frontend/.env.local`.
Run backups regularly via `cd backend && python -m app.backup`.
For local development without Docker, SQLite WAL mode and in-process WebSocket/rate-limit fallbacks run automatically while accurately reporting `database_engine: "sqlite"` and `redis_status: "not_configured"` on `/api/v1/system/health`.
