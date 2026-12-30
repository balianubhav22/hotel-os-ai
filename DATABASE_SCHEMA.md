# Database Schema Summary

Managed via SQLAlchemy 2.x (`backend/app/models.py`) and Alembic (`backend/alembic/versions/daafcd025e86_initial_hotel_os_schema.py`).
Supports both **PostgreSQL 15** (Docker/production) and **SQLite WAL** (local dev).

Key integrity guarantees:
- UUID string primary keys across all entities.
- `Numeric(12, 2)` precision for all INR financial columns (`Numeric(12, 3)` for inventory quantities).
- `CheckConstraint` on room statuses, reservation date ordering (`check_out_date > check_in_date`), order types/statuses.
- `UniqueConstraint("source_type", "source_id")` on `folio_charges` preventing duplicate room-service or room billing charges.
- Unique `idempotency_key` columns on `reservations`, `restaurant_orders`, `event_bookings`, `payments`, `stock_movements`, and `ai_tool_executions`.
- Fernet-encrypted sensitive ID fields (`guest_documents.number_encrypted`) and encrypted integration credentials (`integration_configs.secrets_encrypted`).
