# HOTEL OS AI

Single-property Hotel Management & Full AI Automation Operating System tailored for an Indian boutique hotel (up to 20 rooms, 1 restaurant, 1 banquet hall, INR currency, `Asia/Kolkata` timezone, English / हिंदी / ਪੰਜਾਬੀ).

Default seeded property: **Hotel Surya Heritage, Amritsar, Punjab** (fully editable in Settings).

## Stack
- **Frontend**: Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS, Lucide Icons, Recharts, TanStack Query
- **Backend**: Python 3.12, FastAPI, SQLAlchemy 2.x, Alembic, WebSockets, PyJWT, Fernet encryption, scrypt password hashing
- **Database**: PostgreSQL 15 (Docker / production) & SQLite WAL mode (zero-setup local Windows runtime)
- **AI Workforce**: Central Orchestrator + 9 specialized agents (all strictly tool-grounded, zero raw SQL, honest `local_tool_engine` vs `live_llm` mode)

## Quick Start (Local, No Docker Required)
### Backend (http://localhost:8000)
```powershell
cd backend
alembic upgrade head
python -m app.seed
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
OpenAPI docs: `http://localhost:8000/api/docs`

### Frontend (http://localhost:3000)
```powershell
cd frontend
pnpm install
pnpm dev
```

## Quick Start (Docker Compose — PostgreSQL + Redis)
```bash
docker compose up -d --build
```

## Local Dev Seed Accounts (Rotate Before Production!)
- **Hotel Owner**: `owner` / `HotelOS@2026`
- **General Manager**: `manager` / `Mgr@2026`
- **Receptionist**: `reception` / `Recep@2026`
- **Chef (KDS)**: `chef` / `Chef@2026`
- **Restaurant Manager**: `restaurant` / `Rest@2026`
- **Housekeeping Staff**: `hk` / `House@2026`
- **Accountant**: `accountant` / `Acct@2026`
