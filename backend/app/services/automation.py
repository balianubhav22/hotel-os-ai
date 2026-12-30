from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AutomationExecution,
    AutomationWorkflow,
    InventoryItem,
    Notification,
    ScheduledJob,
)
from app.realtime import ws_manager


def create_notification(
    db: Session,
    title: str,
    message: str,
    category: str = "operations",
    severity: str = "info",
    target_role: str = "all",
    entity_type: str = "",
    entity_id: str = "",
) -> Notification:
    n = Notification(
        title=title,
        message=message,
        category=category,
        severity=severity,
        target_role=target_role,
        entity_type=entity_type,
        entity_id=str(entity_id),
    )
    db.add(n)
    db.flush()
    ws_manager.broadcast_sync(
        "notification.created",
        {"id": n.id, "title": title, "message": message, "severity": severity, "category": category},
        channel="global",
    )
    return n


def emit_event(
    db: Session,
    trigger_event: str,
    event_key: str,
    payload: dict[str, Any],
) -> list[dict[str, Any]]:
    """Run all active automation workflows subscribed to trigger_event with idempotency protection."""
    workflows = (
        db.execute(
            select(AutomationWorkflow).where(
                AutomationWorkflow.trigger_event == trigger_event,
                AutomationWorkflow.is_active.is_(True),
            )
        )
        .scalars()
        .all()
    )

    results: list[dict[str, Any]] = []
    for wf in workflows:
        scoped_key = f"{wf.code}:{event_key}"
        existing = db.execute(
            select(AutomationExecution).where(AutomationExecution.event_key == scoped_key)
        ).scalar_one_or_none()
        if existing:
            results.append({"workflow": wf.code, "status": "skipped_duplicate"})
            continue

        action_outcomes = []
        status = "completed"
        err = ""
        try:
            for action in wf.actions:
                kind = action.get("type", "")
                if kind == "notify":
                    msg_tmpl = action.get("message", f"Automation triggered: {trigger_event}")
                    try:
                        rendered = msg_tmpl.format(**payload)
                    except Exception:
                        rendered = msg_tmpl
                    create_notification(
                        db,
                        title=action.get("title", wf.name),
                        message=rendered,
                        category=action.get("category", "automation"),
                        severity=action.get("severity", "info"),
                        target_role=action.get("target_role", "all"),
                        entity_type=str(payload.get("entity_type", "")),
                        entity_id=str(payload.get("entity_id", "")),
                    )
                    action_outcomes.append({"type": "notify", "status": "ok"})
                elif kind == "schedule_feedback":
                    delay_hrs = int(action.get("delay_hours", 2))
                    db.add(
                        ScheduledJob(
                            job_type="send_feedback_request",
                            target_id=str(payload.get("reservation_id", "")),
                            run_at=datetime.now(timezone.utc) + timedelta(hours=delay_hrs),
                            payload=payload,
                        )
                    )
                    action_outcomes.append({"type": "schedule_feedback", "status": "scheduled"})
                elif kind == "schedule_followup":
                    delay_hrs = int(action.get("delay_hours", 24))
                    db.add(
                        ScheduledJob(
                            job_type="banquet_enquiry_followup",
                            target_id=str(payload.get("enquiry_id", "")),
                            run_at=datetime.now(timezone.utc) + timedelta(hours=delay_hrs),
                            payload=payload,
                        )
                    )
                    action_outcomes.append({"type": "schedule_followup", "status": "scheduled"})
                elif kind == "flag_reorder":
                    item_id = payload.get("item_id")
                    if item_id:
                        item = db.get(InventoryItem, item_id)
                        if item:
                            suggested = max(Decimal("1"), item.reorder_quantity)
                            action_outcomes.append(
                                {"type": "flag_reorder", "item": item.name, "suggested_qty": float(suggested)}
                            )
                else:
                    action_outcomes.append({"type": kind, "status": "logged"})
        except Exception as exc:
            status = "failed"
            err = str(exc)

        exec_row = AutomationExecution(
            workflow_id=wf.id,
            trigger_event=trigger_event,
            event_key=scoped_key,
            status=status,
            attempts=1,
            payload=payload,
            result={"actions": action_outcomes},
            error_message=err,
        )
        db.add(exec_row)
        db.flush()
        results.append({"workflow": wf.code, "status": status, "actions": action_outcomes})

    return results
