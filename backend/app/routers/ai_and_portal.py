from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import log_audit
from app.config import settings
from app.database import get_db
from app.models import (
    AIAgent,
    AIConversation,
    AIEscalation,
    AIKnowledgeDocument,
    AIMessage,
    AIToolExecution,
    AutomationExecution,
    AutomationWorkflow,
    Employee,
    GuestCommunication,
    GuestFeedback,
    GuestServiceRequest,
    GuestSession,
    HotelProfile,
    IntegrationConfig,
    MenuCategory,
    MenuItem,
    QRCode,
    RestaurantTable,
    Room,
)
from app.security import generate_secure_token, require_permission, verify_hmac_sha256
from app.services.ai_workforce import run_ai_message
from app.services.automation import create_notification
from app.services.integrations import check_system_runtime_status, get_integration_secret_map, update_integration_config
from app.services.qr_utils import make_qr_svg
from app.services.restaurant import create_restaurant_order

router = APIRouter(tags=["AI Workforce, Automation, Integrations & QR Portal"])


# ---------------------------------------------------------------------------
# AI Workforce
# ---------------------------------------------------------------------------
class AIChatPayload(BaseModel):
    message: str
    agent_slug: str = "orchestrator"
    conversation_id: Optional[str] = None
    channel: str = "web"
    language: str = "en"


class KBPayload(BaseModel):
    title: str
    category: str = "policy"
    language: str = "en"
    content: str


class EscalationUpdate(BaseModel):
    status: str
    resolution_notes: str = ""


class IntegrationUpdatePayload(BaseModel):
    mode: str = "adapter_only"
    is_enabled: bool = False
    config_json: dict[str, Any] = {}
    secrets: dict[str, str] = {}


@router.get("/ai/agents")
def list_agents(db: Session = Depends(get_db), user: Employee = Depends(require_permission("ai.use"))):
    rows = db.execute(select(AIAgent)).scalars().all()
    return [
        {
            "id": a.id, "slug": a.slug, "name": a.name, "role_summary": a.role_summary,
            "allowed_tools": a.allowed_tools, "is_enabled": a.is_enabled, "channel": a.channel,
        }
        for a in rows
    ]


@router.post("/ai/chat")
def ai_chat(
    payload: AIChatPayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("ai.use")),
):
    result = run_ai_message(
        db=db,
        message=payload.message,
        agent_slug=payload.agent_slug,
        conversation_id=payload.conversation_id,
        channel=payload.channel,
        language=payload.language,
        guest_ref=user.username,
        employee=user,
    )
    db.commit()
    return result


@router.get("/ai/tool-executions")
def list_tool_executions(db: Session = Depends(get_db), user: Employee = Depends(require_permission("ai.use"))):
    rows = db.execute(select(AIToolExecution).order_by(AIToolExecution.created_at.desc()).limit(50)).scalars().all()
    return [
        {
            "id": t.id, "agent_slug": t.agent_slug, "tool_name": t.tool_name,
            "input_payload": t.input_payload, "status": t.status,
            "error_message": t.error_message, "created_at": t.created_at.isoformat(),
        }
        for t in rows
    ]


@router.get("/ai/escalations")
def list_escalations(db: Session = Depends(get_db), user: Employee = Depends(require_permission("ai.use"))):
    rows = db.execute(select(AIEscalation).order_by(AIEscalation.created_at.desc())).scalars().all()
    return [
        {
            "id": e.id, "agent_slug": e.agent_slug, "reason": e.reason,
            "severity": e.severity, "guest_ref": e.guest_ref, "status": e.status,
            "resolution_notes": e.resolution_notes, "created_at": e.created_at.isoformat(),
        }
        for e in rows
    ]


@router.patch("/ai/escalations/{esc_id}")
def resolve_escalation(
    esc_id: str,
    payload: EscalationUpdate,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("ai.use")),
):
    e = db.get(AIEscalation, esc_id)
    if not e:
        raise HTTPException(status_code=404, detail="Escalation not found.")
    e.status = payload.status
    e.resolution_notes = payload.resolution_notes
    db.commit()
    return {"id": e.id, "status": e.status}


@router.get("/ai/knowledge")
def list_kb(db: Session = Depends(get_db), user: Employee = Depends(require_permission("ai.use"))):
    rows = db.execute(select(AIKnowledgeDocument).order_by(AIKnowledgeDocument.created_at.desc())).scalars().all()
    return [{"id": d.id, "title": d.title, "category": d.category, "language": d.language, "content": d.content} for d in rows]


@router.post("/ai/knowledge")
def add_kb(payload: KBPayload, db: Session = Depends(get_db), user: Employee = Depends(require_permission("ai.configure"))):
    d = AIKnowledgeDocument(**payload.model_dump())
    db.add(d)
    db.commit()
    return {"id": d.id, "title": d.title}


@router.get("/ai/communications")
def list_communications(db: Session = Depends(get_db), user: Employee = Depends(require_permission("ai.use"))):
    rows = db.execute(select(GuestCommunication).order_by(GuestCommunication.created_at.desc()).limit(50)).scalars().all()
    return [
        {
            "id": c.id, "channel": c.channel, "direction": c.direction,
            "recipient": c.recipient, "language": c.language, "message_body": c.message_body,
            "status": c.status, "created_at": c.created_at.isoformat(),
        }
        for c in rows
    ]


# ---------------------------------------------------------------------------
# Automation Engine
# ---------------------------------------------------------------------------
@router.get("/automation/workflows")
def list_workflows(db: Session = Depends(get_db), user: Employee = Depends(require_permission("dashboard.view"))):
    wfs = db.execute(select(AutomationWorkflow)).scalars().all()
    execs = db.execute(select(AutomationExecution).order_by(AutomationExecution.executed_at.desc()).limit(30)).scalars().all()
    return {
        "workflows": [
            {"id": w.id, "code": w.code, "name": w.name, "trigger_event": w.trigger_event, "description": w.description, "is_active": w.is_active}
            for w in wfs
        ],
        "executions": [
            {"id": e.id, "trigger_event": e.trigger_event, "status": e.status, "attempts": e.attempts, "executed_at": e.executed_at.isoformat()}
            for e in execs
        ],
    }


@router.patch("/automation/workflows/{wf_id}/toggle")
def toggle_workflow(wf_id: str, db: Session = Depends(get_db), user: Employee = Depends(require_permission("settings.manage"))):
    w = db.get(AutomationWorkflow, wf_id)
    if not w:
        raise HTTPException(status_code=404, detail="Workflow not found.")
    w.is_active = not w.is_active
    db.commit()
    return {"id": w.id, "is_active": w.is_active}


# ---------------------------------------------------------------------------
# Integrations & System Health
# ---------------------------------------------------------------------------
@router.get("/system/health")
def system_health(db: Session = Depends(get_db)):
    return {"status": "ok", **check_system_runtime_status()}


@router.get("/integrations")
def list_integrations(db: Session = Depends(get_db), user: Employee = Depends(require_permission("settings.manage"))):
    rows = db.execute(select(IntegrationConfig)).scalars().all()
    return [
        {
            "provider_key": c.provider_key,
            "display_name": c.display_name,
            "mode": c.mode,
            "is_enabled": c.is_enabled,
            "config_json": c.config_json,
            "has_secrets": bool(c.secrets_encrypted),
            "last_status_message": c.last_status_message,
        }
        for c in rows
    ]


@router.put("/integrations/{provider_key}")
def save_integration(
    provider_key: str,
    payload: IntegrationUpdatePayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("settings.manage")),
):
    try:
        cfg = update_integration_config(db, provider_key, payload.mode, payload.is_enabled, payload.config_json, payload.secrets)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    log_audit(db, "integration.updated", "integration_config", cfg.id, {"provider": provider_key, "mode": payload.mode}, actor=user)
    db.commit()
    return {"provider_key": cfg.provider_key, "mode": cfg.mode, "last_status_message": cfg.last_status_message}


# ---------------------------------------------------------------------------
# WhatsApp Cloud API Webhook (Verification + Inbound AI Agent Routing)
# ---------------------------------------------------------------------------
@router.get("/webhooks/whatsapp")
def whatsapp_verify(
    hub_mode: str = Query("", alias="hub.mode"),
    hub_verify_token: str = Query("", alias="hub.verify_token"),
    hub_challenge: str = Query("", alias="hub.challenge"),
    db: Session = Depends(get_db),
):
    secrets_map = get_integration_secret_map(db, "whatsapp")
    expected = secrets_map.get("verify_token") or settings.WHATSAPP_VERIFY_TOKEN
    if expected and hub_mode == "subscribe" and hub_verify_token == expected:
        return Response(content=hub_challenge, media_type="text/plain")
    raise HTTPException(status_code=403, detail="WhatsApp webhook verify token mismatch or not configured.")


@router.post("/webhooks/whatsapp")
async def whatsapp_receive(
    request: Request,
    x_hub_signature_256: str = Header("", alias="X-Hub-Signature-256"),
    db: Session = Depends(get_db),
):
    raw_body = await request.body()
    secrets_map = get_integration_secret_map(db, "whatsapp")
    app_secret = secrets_map.get("app_secret") or settings.WHATSAPP_APP_SECRET
    if app_secret and not verify_hmac_sha256(raw_body, x_hub_signature_256, app_secret):
        raise HTTPException(status_code=401, detail="Invalid WhatsApp webhook signature.")
    data = await request.json()
    sender = str(data.get("from", "unknown"))
    text_body = str(data.get("text", "")).strip()
    if text_body:
        db.add(GuestCommunication(channel="whatsapp", direction="inbound", recipient=sender, message_body=text_body, status="received"))
        res = run_ai_message(db, message=text_body, agent_slug="whatsapp", channel="whatsapp", guest_ref=sender)
        db.add(GuestCommunication(channel="whatsapp", direction="outbound", recipient=sender, message_body=res["reply"], status="queued_adapter"))
        db.commit()
        return {"status": "processed", "agent": res["agent_slug"], "reply": res["reply"]}
    return {"status": "ignored"}


# ---------------------------------------------------------------------------
# QR Code Management & Public Mobile Guest Portal (Zero private guest leaks!)
# ---------------------------------------------------------------------------
class PortalServiceRequestPayload(BaseModel):
    request_type: str
    details: str = ""


class PortalFeedbackPayload(BaseModel):
    rating: int
    category: str = "overall"
    comment: str = ""


class PortalOrderPayload(BaseModel):
    items: list[dict]
    instructions: str = ""
    guest_name: str = "QR Guest"


class PortalChatPayload(BaseModel):
    message: str
    language: str = "en"


@router.get("/qr-codes")
def list_qr_codes(db: Session = Depends(get_db), user: Employee = Depends(require_permission("rooms.view"))):
    rows = db.execute(select(QRCode).order_by(QRCode.qr_type, QRCode.label)).scalars().all()
    return [
        {
            "id": q.id, "token": q.token, "qr_type": q.qr_type, "label": q.label,
            "target_id": q.target_id, "scan_count": q.scan_count,
            "portal_url": f"{settings.FRONTEND_URL}/portal/{q.token}",
        }
        for q in rows
    ]


@router.get("/qr-codes/{token}/svg")
def get_qr_svg(token: str, db: Session = Depends(get_db)):
    q = db.execute(select(QRCode).where(QRCode.token == token)).scalar_one_or_none()
    if not q:
        raise HTTPException(status_code=404, detail="QR code not found.")
    svg = make_qr_svg(f"{settings.FRONTEND_URL}/portal/{q.token}")
    return Response(content=svg, media_type="image/svg+xml")


@router.get("/portal/{token}")
def portal_bootstrap(token: str, db: Session = Depends(get_db)):
    """Public QR entry point — exposes ONLY hotel info, room/table label & digital menu. Zero private guest PII."""
    qr = db.execute(select(QRCode).where(QRCode.token == token, QRCode.is_active.is_(True))).scalar_one_or_none()
    if not qr:
        raise HTTPException(status_code=404, detail="Invalid or inactive QR code.")
    qr.scan_count += 1
    sess = GuestSession(
        session_token=generate_secure_token("gs"),
        qr_code_id=qr.id,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=12),
    )
    db.add(sess)
    prof = db.execute(select(HotelProfile)).scalars().first()
    cats = db.execute(select(MenuCategory).order_by(MenuCategory.sort_order)).scalars().all()
    items = db.execute(select(MenuItem).where(MenuItem.is_available.is_(True)).order_by(MenuItem.name)).scalars().all()
    room_number = ""
    table_number = ""
    if qr.qr_type == "room" and qr.target_id:
        rm = db.get(Room, qr.target_id)
        room_number = rm.room_number if rm else ""
    if qr.qr_type == "restaurant_table" and qr.target_id:
        tb = db.get(RestaurantTable, qr.target_id)
        table_number = tb.table_number if tb else ""
    db.commit()
    return {
        "session_token": sess.session_token,
        "qr": {"token": qr.token, "type": qr.qr_type, "label": qr.label, "room_number": room_number, "table_number": table_number},
        "hotel": {
            "name": prof.name if prof else "Hotel Surya Heritage",
            "phone": prof.phone if prof else "",
            "check_in_time": prof.check_in_time if prof else "13:00",
            "check_out_time": prof.check_out_time if prof else "11:00",
            "directions": prof.directions if prof else "",
        },
        "categories": [{"id": c.id, "name": c.name, "name_hi": c.name_hi, "name_pa": c.name_pa} for c in cats],
        "menu": [
            {
                "id": i.id, "category_id": i.category_id, "name": i.name,
                "name_hi": i.name_hi, "name_pa": i.name_pa, "description": i.description,
                "price": float(i.price), "is_veg": i.is_veg, "prep_time_minutes": i.prep_time_minutes,
            }
            for i in items
        ],
    }


@router.post("/portal/{token}/request")
def portal_service_request(token: str, payload: PortalServiceRequestPayload, db: Session = Depends(get_db)):
    qr = db.execute(select(QRCode).where(QRCode.token == token, QRCode.is_active.is_(True))).scalar_one_or_none()
    if not qr:
        raise HTTPException(status_code=404, detail="Invalid QR code.")
    rm_num = ""
    tb_num = ""
    room_id = qr.target_id if qr.qr_type == "room" else None
    if room_id:
        rm = db.get(Room, room_id)
        rm_num = rm.room_number if rm else ""
    if qr.qr_type == "restaurant_table" and qr.target_id:
        tb = db.get(RestaurantTable, qr.target_id)
        tb_num = tb.table_number if tb else ""
    req = GuestServiceRequest(
        qr_type=qr.qr_type, room_id=room_id, room_number=rm_num, table_number=tb_num,
        request_type=payload.request_type, details=payload.details,
    )
    db.add(req)
    create_notification(
        db,
        title=f"Guest QR request ({qr.label})",
        message=f"{payload.request_type.replace('_', ' ').title()}: {payload.details or 'Requested from portal'}",
        category="guest_request",
        severity="info",
        target_role="Housekeeping Staff" if payload.request_type in ("towels", "housekeeping", "water") else "Receptionist",
    )
    db.commit()
    return {"id": req.id, "status": "received"}


@router.post("/portal/{token}/order")
def portal_place_order(token: str, payload: PortalOrderPayload, db: Session = Depends(get_db)):
    qr = db.execute(select(QRCode).where(QRCode.token == token, QRCode.is_active.is_(True))).scalar_one_or_none()
    if not qr:
        raise HTTPException(status_code=404, detail="Invalid QR code.")
    order_type = "room_service" if qr.qr_type == "room" else "dine_in"
    order = create_restaurant_order(
        db=db,
        order_type=order_type,
        items_input=payload.items,
        table_id=qr.target_id if qr.qr_type == "restaurant_table" else None,
        room_id=qr.target_id if qr.qr_type == "room" else None,
        guest_name=payload.guest_name,
        instructions=payload.instructions,
        source="qr_portal",
        post_to_room_folio=False,
    )
    db.commit()
    return {"order_number": order.order_number, "total_amount": float(order.total_amount), "status": order.status}


@router.post("/portal/{token}/feedback")
def portal_feedback(token: str, payload: PortalFeedbackPayload, db: Session = Depends(get_db)):
    qr = db.execute(select(QRCode).where(QRCode.token == token, QRCode.is_active.is_(True))).scalar_one_or_none()
    if not qr:
        raise HTTPException(status_code=404, detail="Invalid QR code.")
    rm_num = ""
    if qr.qr_type == "room" and qr.target_id:
        rm = db.get(Room, qr.target_id)
        rm_num = rm.room_number if rm else ""
    fb = GuestFeedback(room_number=rm_num, source="qr_portal", rating=max(1, min(5, payload.rating)), category=payload.category, comment=payload.comment)
    db.add(fb)
    db.commit()
    return {"id": fb.id, "status": "thank_you"}


@router.post("/portal/{token}/chat")
def portal_ai_chat(token: str, payload: PortalChatPayload, db: Session = Depends(get_db)):
    qr = db.execute(select(QRCode).where(QRCode.token == token, QRCode.is_active.is_(True))).scalar_one_or_none()
    if not qr:
        raise HTTPException(status_code=404, detail="Invalid QR code.")
    res = run_ai_message(
        db=db, message=payload.message, agent_slug="receptionist",
        channel="qr_portal", language=payload.language, guest_ref=qr.label,
    )
    db.commit()
    return {"reply": res["reply"], "agent_slug": res["agent_slug"], "escalated": res["escalated"]}


@router.get("/guest-requests")
def list_guest_requests(db: Session = Depends(get_db), user: Employee = Depends(require_permission("dashboard.view"))):
    rows = db.execute(select(GuestServiceRequest).order_by(GuestServiceRequest.created_at.desc()).limit(50)).scalars().all()
    return [
        {
            "id": r.id, "qr_type": r.qr_type, "room_number": r.room_number,
            "table_number": r.table_number, "request_type": r.request_type,
            "details": r.details, "status": r.status, "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.patch("/guest-requests/{req_id}")
def resolve_guest_request(req_id: str, status_val: str = Query("resolved", alias="status"), db: Session = Depends(get_db), user: Employee = Depends(require_permission("dashboard.view"))):
    r = db.get(GuestServiceRequest, req_id)
    if not r:
        raise HTTPException(status_code=404, detail="Request not found.")
    r.status = status_val
    db.commit()
    return {"id": r.id, "status": r.status}
