from __future__ import annotations

import hashlib
import json
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, IdempotencyKey


def log_audit(
    db: Session,
    action: str,
    entity_type: str,
    entity_id: str = "",
    details: Optional[dict[str, Any]] = None,
    actor=None,
    ip_address: str = "",
) -> AuditLog:
    entry = AuditLog(
        actor_id=getattr(actor, "id", None),
        actor_name=getattr(actor, "full_name", None) or getattr(actor, "username", None) or "system",
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        details=details or {},
        ip_address=ip_address,
    )
    db.add(entry)
    return entry


def check_idempotency(db: Session, key: Optional[str], scope: str, payload: dict[str, Any]) -> Optional[dict[str, Any]]:
    if not key:
        return None
    full_key = f"{scope}:{key}"
    existing = db.execute(select(IdempotencyKey).where(IdempotencyKey.key == full_key)).scalar_one_or_none()
    if existing:
        return existing.response_body
    return None


def save_idempotency(
    db: Session,
    key: Optional[str],
    scope: str,
    payload: dict[str, Any],
    response_body: dict[str, Any],
    status_code: int = 200,
) -> None:
    if not key:
        return
    full_key = f"{scope}:{key}"
    req_hash = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()
    existing = db.execute(select(IdempotencyKey).where(IdempotencyKey.key == full_key)).scalar_one_or_none()
    if not existing:
        db.add(
            IdempotencyKey(
                key=full_key,
                scope=scope,
                request_hash=req_hash,
                response_status=status_code,
                response_body=response_body,
            )
        )
