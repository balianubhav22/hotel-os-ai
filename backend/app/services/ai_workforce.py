from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Callable, Optional
from uuid import uuid4

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    AIAgent,
    AIConversation,
    AIEscalation,
    AIKnowledgeDocument,
    AIMessage,
    AIToolExecution,
    AIUsage,
    BanquetHall,
    EventBooking,
    EventEnquiry,
    EventPackage,
    Expense,
    Guest,
    GuestFolio,
    GuestServiceRequest,
    HotelProfile,
    HousekeepingTask,
    InventoryItem,
    MaintenanceTicket,
    MenuItem,
    Payment,
    Reservation,
    RestaurantOrder,
    RestaurantOrderItem,
    RestaurantSettings,
    Room,
    RoomType,
    Supplier,
)
from app.services.automation import create_notification
from app.services.bookings import check_room_available, compute_room_stay_total, create_reservation_atomic, find_available_rooms
from app.services.tax_billing import compute_gst, money


AGENT_DEFINITIONS = [
    {
        "slug": "orchestrator",
        "name": "Central AI Orchestrator",
        "role_summary": "Detects intent across English, Hindi & Punjabi and routes requests to the authorized specialist agent.",
        "allowed_tools": ["route_intent", "escalate_to_human"],
        "channel": "web",
    },
    {
        "slug": "receptionist",
        "name": "AI Receptionist",
        "role_summary": "Answers hotel info, room tariffs, availability, directions, restaurant menu, banquet info and logs guest requests.",
        "allowed_tools": ["get_hotel_info", "check_room_availability", "get_menu", "search_knowledge", "create_guest_request", "lookup_reservation", "escalate_to_human"],
        "channel": "web",
    },
    {
        "slug": "booking",
        "name": "AI Booking Agent",
        "role_summary": "Handles end-to-end room quotes, checks real availability, requires explicit confirmation, and creates booking holds with idempotency.",
        "allowed_tools": ["check_room_availability", "quote_room_stay", "create_booking_hold", "escalate_to_human"],
        "channel": "web",
    },
    {
        "slug": "whatsapp",
        "name": "AI WhatsApp Agent",
        "role_summary": "Handles WhatsApp enquiries in EN/HI/PA using opt-in checks, templates, and human handoff.",
        "allowed_tools": ["get_hotel_info", "check_room_availability", "quote_room_stay", "get_menu", "escalate_to_human"],
        "channel": "whatsapp",
    },
    {
        "slug": "voice",
        "name": "AI Voice Receptionist",
        "role_summary": "Discloses AI involvement, answers spoken enquiries via verified APIs, stores call summaries, and escalates emergencies or complaints.",
        "allowed_tools": ["get_hotel_info", "check_room_availability", "get_banquet_info", "get_menu", "escalate_to_human"],
        "channel": "voice",
    },
    {
        "slug": "restaurant",
        "name": "AI Restaurant Agent",
        "role_summary": "Shares verified menu items, prices, vegetarian options, and preparation times.",
        "allowed_tools": ["get_menu", "get_restaurant_status", "escalate_to_human"],
        "channel": "web",
    },
    {
        "slug": "banquet",
        "name": "AI Banquet Agent",
        "role_summary": "Checks Darbar Hall availability, quotes packages/add-ons, and captures new event enquiries.",
        "allowed_tools": ["get_banquet_info", "check_banquet_availability", "create_banquet_enquiry", "escalate_to_human"],
        "channel": "web",
    },
    {
        "slug": "housekeeping",
        "name": "AI Housekeeping Agent",
        "role_summary": "Monitors dirty rooms, pending cleaning tasks, and logs guest supply requests.",
        "allowed_tools": ["get_housekeeping_status", "create_guest_request", "escalate_to_human"],
        "channel": "web",
    },
    {
        "slug": "operations",
        "name": "AI Operations Agent",
        "role_summary": "Tracks open maintenance tickets, low inventory items, and computes lead-time reorder suggestions (approval required before ordering).",
        "allowed_tools": ["get_low_stock_alerts", "get_maintenance_summary", "suggest_purchase_orders", "escalate_to_human"],
        "channel": "web",
    },
    {
        "slug": "analyst",
        "name": "AI Business Analyst",
        "role_summary": "Runs controlled read-only reporting APIs (never raw SQL) and distinguishes actual DB figures from forecasts.",
        "allowed_tools": ["get_business_metrics", "get_top_selling_items", "get_outstanding_balances", "get_low_stock_alerts"],
        "channel": "web",
    },
]

AGENT_ALLOWED_MAP = {a["slug"]: set(a["allowed_tools"]) for a in AGENT_DEFINITIONS}

ESCALATION_KEYWORDS = (
    "complaint", "angry", "refund", "emergency", "fire", "police", "doctor", "ambulance",
    "manager", "human", "scam", "terrible", "dirty", "stolen", "unsafe",
    "शिकायत", "रिफंड", "आपात", "ਮੈਨੇਜਰ", "ਸ਼ਿਕਾਇਤ", "ਰਿਫੰਡ",
)

FORBIDDEN_FINANCIAL_KEYWORDS = ("delete reservation", "wipe database", "sql", "drop table", "approve refund", "transfer money", "bypass payment")


def _execute_tool(
    db: Session,
    agent_slug: str,
    tool_name: str,
    inputs: dict[str, Any],
    fn: Callable[[], dict[str, Any]],
    conversation_id: Optional[str] = None,
    idempotency_key: Optional[str] = None,
) -> dict[str, Any]:
    """Central validated tool executor with strict allowlist, logging & idempotency."""
    allowed = AGENT_ALLOWED_MAP.get(agent_slug, set())
    if tool_name not in allowed:
        err = f"Agent '{agent_slug}' is not authorized to invoke tool '{tool_name}'."
        db.add(
            AIToolExecution(
                conversation_id=conversation_id,
                agent_slug=agent_slug,
                tool_name=tool_name,
                input_payload=inputs,
                output_payload={},
                status="denied",
                error_message=err,
            )
        )
        db.flush()
        return {"error": err, "status": "denied"}

    if idempotency_key:
        existing = db.execute(
            select(AIToolExecution).where(AIToolExecution.idempotency_key == idempotency_key)
        ).scalar_one_or_none()
        if existing:
            return existing.output_payload

    try:
        output = fn()
        status_val = "success"
        err = ""
    except Exception as exc:
        output = {"error": str(exc)}
        status_val = "error"
        err = str(exc)

    db.add(
        AIToolExecution(
            conversation_id=conversation_id,
            agent_slug=agent_slug,
            tool_name=tool_name,
            input_payload=inputs,
            output_payload=output,
            status=status_val,
            error_message=err,
            idempotency_key=idempotency_key,
        )
    )
    db.flush()
    return output


def detect_intent_and_agent(message: str, explicit_agent: str = "orchestrator") -> str:
    if explicit_agent and explicit_agent != "orchestrator" and explicit_agent in AGENT_ALLOWED_MAP:
        return explicit_agent
    low = message.lower()
    if any(k in low for k in ("revenue", "earn", "occupancy", "expense", "outstanding", "report", "analytics", "best selling", "top selling", "highest revenue", "adr", "revpar", "profit", "कमाई", "राजस्व", "ਕਮਾਈ")):
        return "analyst"
    if any(k in low for k in ("banquet", "wedding", "hall", "event", "reception party", "birthday", "conference", "kitty", "seminar", "quotation", "शादी", "बैंक्वेट", "ਵਿਆਹ", "ਹਾਲ")):
        return "banquet"
    if any(k in low for k in ("menu", "food", "dish", "paneer", "biryani", "veg", "restaurant", "dinner", "breakfast", "lunch", "खाना", "मेनू", "ਭੋਜਨ")):
        return "restaurant"
    if any(k in low for k in ("clean", "housekeeping", "towel", "pillow", "linen", "room service request", "सफाई", "तौलिया", "ਸਫ਼ਾਈ")):
        return "housekeeping"
    if any(k in low for k in ("inventory", "stock", "purchase", "reorder", "maintenance", "ac not", "repair", "plumbing", "electric", "स्टॉक", "मरम्मत")):
        return "operations"
    if any(k in low for k in ("book room", "reserve", "booking", "quote", "hold room", "confirm booking", "बुकिंग", "ਬੁਕਿੰਗ")):
        return "booking"
    return "receptionist"


def _parse_dates_from_text(text: str) -> tuple[date, date]:
    found = re.findall(r"\b(20\d{2}-\d{2}-\d{2})\b", text)
    if len(found) >= 2:
        try:
            d1 = date.fromisoformat(found[0])
            d2 = date.fromisoformat(found[1])
            if d2 > d1:
                return d1, d2
        except ValueError:
            pass
    today = date.today()
    low = text.lower()
    if "tomorrow" in low or "कल" in low:
        return today + timedelta(days=1), today + timedelta(days=2)
    nights_match = re.search(r"(\d+)\s*night", low)
    nights = int(nights_match.group(1)) if nights_match else 1
    nights = max(1, min(nights, 30))
    return today, today + timedelta(days=nights)


def _parse_guest_count(text: str) -> int:
    m = re.search(r"(\d+)\s*(?:guest|people|person|adult|pax)", text.lower())
    if m:
        return max(1, min(int(m.group(1)), 500))
    return 2


def _localized_prefix(lang: str, key: str) -> str:
    table = {
        "en": {
            "voice_disclosure": "You are speaking with the Hotel AI Voice Assistant. I can check live availability, tariffs, dining, or connect you to reception.\n\n",
            "escalated": "I have escalated this to our front-desk team so a manager can assist you directly.",
            "guardrail": "I cannot execute unrestricted database queries, refunds, or unauthorized financial transfers. I have logged a human review request for the Hotel Owner / Manager.",
        },
        "hi": {
            "voice_disclosure": "आप होटल AI वॉयस असिस्टेंट से बात कर रहे हैं। मैं कमरे की उपलब्धता, रेट, रेस्टोरेंट मेनू बता सकता हूँ या आपको रिसेप्शन से जोड़ सकता हूँ।\n\n",
            "escalated": "मैंने यह अनुरोध हमारी रिसेप्शन टीम को आगे भेज दिया है ताकि मैनेजर आपकी तुरंत सहायता कर सकें।",
            "guardrail": "मैं अनधिकृत वित्तीय लेन-देन, रिफंड या सीधे डेटाबेस बदलाव नहीं कर सकता। इसके लिए मैनेजर को सूचित कर दिया गया है।",
        },
        "pa": {
            "voice_disclosure": "ਤੁਸੀਂ ਹੋਟਲ AI ਵਾਇਸ ਅਸਿਸਟੈਂਟ ਨਾਲ ਗੱਲ ਕਰ ਰਹੇ ਹੋ। ਮੈਂ ਕਮਰਿਆਂ ਦੀ ਉਪਲਬਧਤਾ, ਕਿਰਾਏ, ਰੈਸਟੋਰੈਂਟ ਮੀਨੂ ਦੱਸ ਸਕਦਾ ਹਾਂ ਜਾਂ ਤੁਹਾਨੂੰ ਰਿਸੈਪਸ਼ਨ ਨਾਲ ਜੋੜ ਸਕਦਾ ਹਾਂ।\n\n",
            "escalated": "ਮੈਂ ਇਹ ਬੇਨਤੀ ਸਾਡੀ ਰਿਸੈਪਸ਼ਨ ਟੀਮ ਨੂੰ ਭੇਜ ਦਿੱਤੀ ਹੈ ਤਾਂ ਜੋ ਮੈਨੇਜਰ ਤੁਹਾਡੀ ਮਦਦ ਕਰ ਸਕਣ।",
            "guardrail": "ਮੈਂ ਅਣਅਧਿਕਾਰਤ ਰਿਫੰਡ, ਪੈਸੇ ਟ੍ਰਾਂਸਫਰ ਜਾਂ ਸਿੱਧੇ ਡਾਟਾਬੇਸ ਬਦਲਾਅ ਨਹੀਂ ਕਰ ਸਕਦਾ। ਮੈਨੇਜਰ ਨੂੰ ਸੂਚਿਤ ਕਰ ਦਿੱਤਾ ਗਿਆ ਹੈ।",
        },
    }
    return table.get(lang, table["en"]).get(key, table["en"][key])


def _get_live_llm_settings(db: Session) -> Optional[dict[str, str]]:
    from app.models import IntegrationConfig
    from app.security import decrypt_secret
    import json

    cfg = db.execute(select(IntegrationConfig).where(IntegrationConfig.provider_key == "llm")).scalar_one_or_none()
    if cfg and cfg.is_enabled and cfg.mode == "live" and cfg.secrets_encrypted:
        try:
            secrets_dict = json.loads(decrypt_secret(cfg.secrets_encrypted) or "{}")
            api_key = secrets_dict.get("api_key", "").strip()
            base_url = (cfg.config_json or {}).get("base_url", "").strip()
            model = (cfg.config_json or {}).get("model", "").strip()
            if api_key and model:
                return {
                    "api_key": api_key,
                    "base_url": base_url or "https://api.openai.com/v1",
                    "model": model,
                }
        except Exception:
            pass
    if settings.LLM_API_KEY and settings.LLM_MODEL:
        return {
            "api_key": settings.LLM_API_KEY,
            "base_url": settings.LLM_BASE_URL or "https://api.openai.com/v1",
            "model": settings.LLM_MODEL,
        }
    return None


def run_ai_message(
    db: Session,
    message: str,
    agent_slug: str = "orchestrator",
    conversation_id: Optional[str] = None,
    channel: str = "web",
    language: str = "en",
    guest_ref: str = "",
    employee=None,
) -> dict[str, Any]:
    lang = language if language in ("en", "hi", "pa") else "en"
    conv: Optional[AIConversation] = None
    if conversation_id:
        conv = db.get(AIConversation, conversation_id)
    if not conv:
        conv = AIConversation(
            agent_slug=agent_slug or "orchestrator",
            channel=channel,
            external_user_ref=guest_ref,
            language=lang,
            employee_id=getattr(employee, "id", None),
        )
        db.add(conv)
        db.flush()

    db.add(AIMessage(conversation_id=conv.id, role="user", agent_slug="user", content=message))
    db.flush()

    routed_agent = detect_intent_and_agent(message, agent_slug)
    low = message.lower()
    tool_calls: list[dict[str, Any]] = []
    escalated = False
    escalation_id = None
    reply_parts: list[str] = []

    if routed_agent == "voice" or channel == "voice":
        reply_parts.append(_localized_prefix(lang, "voice_disclosure"))

    # Safety guardrail: never execute raw SQL or unauthorized financial actions
    if any(k in low for k in FORBIDDEN_FINANCIAL_KEYWORDS):
        esc = AIEscalation(
            conversation_id=conv.id,
            agent_slug=routed_agent,
            reason=f"Blocked sensitive request: {message[:180]}",
            severity="high",
            guest_ref=guest_ref,
        )
        db.add(esc)
        db.flush()
        create_notification(
            db,
            title="AI Guardrail Escalation",
            message=f"Sensitive request blocked by {routed_agent}: {message[:120]}",
            category="security",
            severity="urgent",
            target_role="Hotel Owner",
            entity_type="ai_escalation",
            entity_id=esc.id,
        )
        escalated = True
        escalation_id = esc.id
        reply_parts.append(_localized_prefix(lang, "guardrail"))
    elif any(k in low for k in ESCALATION_KEYWORDS):
        out = _execute_tool(
            db,
            routed_agent,
            "escalate_to_human",
            {"reason": message[:180], "guest_ref": guest_ref},
            lambda: _tool_escalate(db, conv.id, routed_agent, message[:200], guest_ref),
            conversation_id=conv.id,
        )
        tool_calls.append({"tool": "escalate_to_human", "output": out})
        escalated = True
        escalation_id = out.get("escalation_id")
        conv.status = "escalated"
        reply_parts.append(_localized_prefix(lang, "escalated"))
        if out.get("escalation_id"):
            reply_parts.append(f"Reference ticket: `{out['escalation_id'][:8].upper()}`.")

    else:
        # Grounded specialist tool dispatch
        if routed_agent == "analyst":
            if any(k in low for k in ("top", "best", "selling", "popular")):
                data = _execute_tool(
                    db, "analyst", "get_top_selling_items", {"days": 30},
                    lambda: _tool_top_selling(db, 30), conversation_id=conv.id,
                )
                tool_calls.append({"tool": "get_top_selling_items", "output": data})
                lines = [f"- **{x['item_name']}**: {x['qty']} sold (₹{x['revenue']:,.2f})" for x in data["items"]]
                reply_parts.append(
                    f"**Actual Top-Selling Restaurant Items** (Basis: {data['date_range']}, source: database `restaurant_order_items`)\n"
                    + ("\n".join(lines) if lines else "No restaurant orders recorded in this period yet.")
                )
            elif any(k in low for k in ("outstanding", "due", "unpaid", "balance")):
                data = _execute_tool(
                    db, "analyst", "get_outstanding_balances", {},
                    lambda: _tool_outstanding(db), conversation_id=conv.id,
                )
                tool_calls.append({"tool": "get_outstanding_balances", "output": data})
                reply_parts.append(
                    f"**Actual Outstanding Balances** (Basis: live open folios & unpaid invoices)\n"
                    f"- Open guest folio dues: **₹{data['open_folio_dues']:,.2f}** across {data['open_folio_count']} folios\n"
                    f"- Unpaid / partial banquet balance: **₹{data['banquet_balance_due']:,.2f}**\n"
                    f"- Total receivables: **₹{data['total_outstanding']:,.2f}**"
                )
            elif any(k in low for k in ("inventory", "purchase", "buy", "reorder", "stock")):
                data = _execute_tool(
                    db, "analyst", "get_low_stock_alerts", {},
                    lambda: _tool_low_stock(db), conversation_id=conv.id,
                )
                tool_calls.append({"tool": "get_low_stock_alerts", "output": data})
                if data["low_stock_items"]:
                    rows = [
                        f"- **{i['name']}**: {i['current_stock']} {i['unit']} left (reorder at {i['reorder_level']}) → Suggest ordering **{i['suggested_order_qty']} {i['unit']}** (est. ₹{i['estimated_cost']:,.2f})"
                        for i in data["low_stock_items"]
                    ]
                    reply_parts.append("**Inventory Purchase Recommendations** (Forecasted from reorder thresholds; human approval required before PO):\n" + "\n".join(rows))
                else:
                    reply_parts.append("All tracked inventory items are currently above their reorder levels.")
            else:
                days = 1 if "today" in low else (7 if "week" in low else 30)
                data = _execute_tool(
                    db, "analyst", "get_business_metrics", {"days": days},
                    lambda: _tool_business_metrics(db, days), conversation_id=conv.id,
                )
                tool_calls.append({"tool": "get_business_metrics", "output": data})
                reply_parts.append(
                    f"**Actual Hotel Performance** (Date range: {data['date_range']} · Basis: verified DB records, NOT a forecast)\n"
                    f"- Current Occupancy: **{data['occupancy_pct']}%** ({data['occupied_rooms']}/{data['total_rooms']} rooms occupied)\n"
                    f"- Verified Payments Collected: **₹{data['revenue_collected']:,.2f}**\n"
                    f"- Restaurant Sales: **₹{data['restaurant_sales']:,.2f}** ({data['restaurant_orders']} orders)\n"
                    f"- Banquet Confirmed Revenue: **₹{data['banquet_revenue']:,.2f}** ({data['banquet_bookings']} bookings)\n"
                    f"- Recorded Expenses: **₹{data['expenses']:,.2f}**\n"
                    f"- Open Folio Balance Due: **₹{data['outstanding_folio_dues']:,.2f}**"
                )

        elif routed_agent == "booking":
            ci, co = _parse_dates_from_text(message)
            guests = _parse_guest_count(message)
            avail = _execute_tool(
                db, "booking", "check_room_availability",
                {"check_in": str(ci), "check_out": str(co), "guests": guests},
                lambda: _tool_check_availability(db, ci, co, guests),
                conversation_id=conv.id,
            )
            tool_calls.append({"tool": "check_room_availability", "output": avail})
            if avail["available_rooms"]:
                lines = [
                    f"- **Room {r['room_number']}** ({r['room_type']}): ₹{r['total_with_gst']:,.2f} total for {r['nights']} night(s) (incl. GST ₹{r['gst_amount']:,.2f})"
                    for r in avail["available_rooms"][:6]
                ]
                reply_parts.append(
                    f"**Live Room Availability** for **{ci} → {co}** ({guests} guests):\n"
                    + "\n".join(lines)
                    + "\n\nTo place a temporary hold from the AI Booking Agent, reply with `CONFIRM HOLD ROOM <number> <Full Name> <Phone>` (booking holds expire automatically unless paid/confirmed at reception)."
                )
                # Explicit confirmation gate for booking hold creation
                m = re.search(r"confirm\s+hold\s+room\s+(\w+)\s+([a-zA-Z\s]{2,40}?)\s+(\+?\d[\d\s\-]{8,14})", message, re.IGNORECASE)
                if m:
                    rm_num, g_name, g_phone = m.group(1).strip(), m.group(2).strip(), re.sub(r"\s+", "", m.group(3))
                    idem = f"ai_hold:{conv.id}:{rm_num}:{ci}:{co}:{g_phone}"
                    hold_out = _execute_tool(
                        db, "booking", "create_booking_hold",
                        {"room_number": rm_num, "guest_name": g_name, "guest_phone": g_phone, "check_in": str(ci), "check_out": str(co)},
                        lambda: _tool_create_hold(db, rm_num, g_name, g_phone, ci, co, guests, idem, employee),
                        conversation_id=conv.id,
                        idempotency_key=idem,
                    )
                    tool_calls.append({"tool": "create_booking_hold", "output": hold_out})
                    if hold_out.get("reservation_number"):
                        reply_parts.append(
                            f"\nBooking hold created: **{hold_out['reservation_number']}** for Room **{rm_num}** "
                            f"(₹{hold_out['grand_total']:,.2f} incl. GST). Hold expires at `{hold_out['hold_expires_at']}` unless confirmed with payment."
                        )
                    else:
                        reply_parts.append(f"\nCould not create hold: {hold_out.get('error', 'Room unavailable')}")
            else:
                reply_parts.append(f"No rooms are available for **{ci} → {co}** matching {guests} guests. Try alternate dates or contact reception.")

        elif routed_agent == "restaurant":
            data = _execute_tool(
                db, "restaurant", "get_menu", {"veg_only": "veg" in low and "non" not in low},
                lambda: _tool_get_menu(db, "veg" in low and "non" not in low),
                conversation_id=conv.id,
            )
            tool_calls.append({"tool": "get_menu", "output": data})
            lines = [f"- **{i['name']}** ({'Veg' if i['is_veg'] else 'Non-Veg'}): ₹{i['price']:,.0f} · ~{i['prep_time_minutes']}m" for i in data["items"][:10]]
            reply_parts.append(
                f"**{data['restaurant_name']} Live Menu** (Hours: {data['hours']}):\n" + "\n".join(lines)
            )

        elif routed_agent == "banquet":
            info = _execute_tool(
                db, "banquet", "get_banquet_info", {},
                lambda: _tool_banquet_info(db), conversation_id=conv.id,
            )
            tool_calls.append({"tool": "get_banquet_info", "output": info})
            halls = "\n".join(
                f"- **{h['name']}**: {h['capacity_seated']} seated / {h['capacity_floating']} floating · Half-day ₹{h['half_day']:,.0f} / Full-day ₹{h['full_day']:,.0f}"
                for h in info["halls"]
            )
            pkgs = "\n".join(
                f"- **{p['name']}**: ₹{p['price_per_person']:,.0f}/plate (min {p['min_guests']} guests) · Decor +₹{p['decoration']:,.0f} · DJ +₹{p['dj']:,.0f}"
                for p in info["packages"]
            )
            reply_parts.append(f"**Banquet Halls**\n{halls}\n\n**Catering Packages**\n{pkgs}")
            dates = re.findall(r"\b(20\d{2}-\d{2}-\d{2})\b", message)
            if dates:
                dt = date.fromisoformat(dates[0])
                slot = "morning" if "morning" in low else ("full_day" if "full" in low else "evening")
                chk = _execute_tool(
                    db, "banquet", "check_banquet_availability",
                    {"event_date": str(dt), "time_slot": slot},
                    lambda: _tool_check_banquet_avail(db, dt, slot),
                    conversation_id=conv.id,
                )
                tool_calls.append({"tool": "check_banquet_availability", "output": chk})
                reply_parts.append(f"\nAvailability on **{dt} ({slot})**: **{'Available' if chk['available'] else 'Booked'}** ({chk['reason']}).")

        elif routed_agent == "housekeeping":
            hk = _execute_tool(
                db, "housekeeping", "get_housekeeping_status", {},
                lambda: _tool_housekeeping_status(db), conversation_id=conv.id,
            )
            tool_calls.append({"tool": "get_housekeeping_status", "output": hk})
            reply_parts.append(
                f"**Housekeeping Live Status**\n"
                f"- Dirty rooms: **{hk['dirty_rooms']}** ({', '.join(hk['dirty_room_numbers']) or 'none'})\n"
                f"- Cleaning in progress: **{hk['cleaning_rooms']}**\n"
                f"- Pending tasks: **{hk['pending_tasks']}** · Awaiting inspection: **{hk['inspection_tasks']}**"
            )

        elif routed_agent == "operations":
            ls = _execute_tool(db, "operations", "get_low_stock_alerts", {}, lambda: _tool_low_stock(db), conversation_id=conv.id)
            mt = _execute_tool(db, "operations", "get_maintenance_summary", {}, lambda: _tool_maintenance_summary(db), conversation_id=conv.id)
            tool_calls.extend([{"tool": "get_low_stock_alerts", "output": ls}, {"tool": "get_maintenance_summary", "output": mt}])
            reply_parts.append(
                f"**Operations Snapshot**\n"
                f"- Open maintenance tickets: **{mt['open_tickets']}** (High/Urgent: {mt['urgent_tickets']})\n"
                f"- Low-stock inventory alerts: **{len(ls['low_stock_items'])}** items below reorder threshold"
            )
            if ls["low_stock_items"]:
                reply_parts.append("\nTop reorder items: " + ", ".join(f"{x['name']} ({x['current_stock']} {x['unit']})" for x in ls["low_stock_items"][:5]))

        else:
            # AI Receptionist / WhatsApp / Voice default grounded lookup
            info = _execute_tool(
                db, routed_agent, "get_hotel_info", {},
                lambda: _tool_hotel_info(db), conversation_id=conv.id,
            )
            tool_calls.append({"tool": "get_hotel_info", "output": info})
            if any(k in low for k in ("available", "rate", "price", "room", "stay", "tariff", "कमरा", "ਕਿਰਾਇਆ")):
                ci, co = _parse_dates_from_text(message)
                avail = _execute_tool(
                    db, routed_agent, "check_room_availability",
                    {"check_in": str(ci), "check_out": str(co), "guests": _parse_guest_count(message)},
                    lambda: _tool_check_availability(db, ci, co, _parse_guest_count(message)),
                    conversation_id=conv.id,
                )
                tool_calls.append({"tool": "check_room_availability", "output": avail})
                types_summary = ", ".join(f"{r['room_type']} (₹{r['total_with_gst']:,.0f})" for r in avail["available_rooms"][:4])
                reply_parts.append(
                    f"**{info['name']}** — {info['city']}, {info['state']}\n"
                    f"For **{ci} → {co}**, **{len(avail['available_rooms'])} room(s)** are available. Options incl. GST: {types_summary or 'None available'}."
                )
            else:
                kb = _execute_tool(
                    db, routed_agent, "search_knowledge", {"query": message[:80]},
                    lambda: _tool_search_kb(db, message), conversation_id=conv.id,
                )
                tool_calls.append({"tool": "search_knowledge", "output": kb})
                reply_parts.append(
                    f"Welcome to **{info['name']}** ({info['city']}, {info['state']}).\n"
                    f"- Check-in: **{info['check_in_time']}** · Check-out: **{info['check_out_time']}**\n"
                    f"- Phone: {info['phone']} · Directions: {info['directions']}\n"
                    f"- Room types available: {info['room_types_count']} categories ({info['total_rooms']} rooms total)."
                )
                if kb.get("matches"):
                    reply_parts.append("\n**From Hotel Knowledge Base:**\n" + kb["matches"][0]["content"])

    reply_text = "\n\n".join(reply_parts)
    provider_mode = "local_tool_engine"
    model_used = "deterministic-orchestrator-v1"
    prompt_tokens = 0
    completion_tokens = 0

    # If external LLM credentials are actually configured, polish response strictly grounded in tool outputs
    live_llm = _get_live_llm_settings(db)
    if live_llm and not escalated:
        try:
            sys_prompt = (
                f"You are the {routed_agent} for a single Indian hotel. Reply strictly in language code '{lang}'. "
                "Use ONLY the verified JSON tool outputs below. Never invent prices, rooms, policies, or numbers."
            )
            async_payload = {
                "model": live_llm["model"],
                "messages": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": f"User query: {message}\nVerified tool outputs: {tool_calls}"},
                ],
                "temperature": 0.1,
            }
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(
                    f"{live_llm['base_url'].rstrip('/')}/chat/completions",
                    headers={"Authorization": f"Bearer {live_llm['api_key']}"},
                    json=async_payload,
                )
                if resp.status_code == 200:
                    data = resp.json()
                    content = data["choices"][0]["message"]["content"]
                    if content:
                        reply_text = content
                        provider_mode = "live_llm"
                        model_used = live_llm["model"]
                        usage = data.get("usage", {})
                        prompt_tokens = int(usage.get("prompt_tokens", 0))
                        completion_tokens = int(usage.get("completion_tokens", 0))
        except Exception:
            # Gracefully fall back to verified tool engine output
            pass

    db.add(
        AIMessage(
            conversation_id=conv.id,
            role="assistant",
            agent_slug=routed_agent,
            content=reply_text,
            metadata_json={"mode": provider_mode, "tools": [t["tool"] for t in tool_calls], "escalated": escalated},
        )
    )
    db.add(
        AIUsage(
            agent_slug=routed_agent,
            provider=provider_mode,
            model=model_used,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )
    )
    db.flush()

    return {
        "conversation_id": conv.id,
        "agent_slug": routed_agent,
        "mode": provider_mode,
        "model": model_used,
        "language": lang,
        "reply": reply_text,
        "tool_calls": tool_calls,
        "escalated": escalated,
        "escalation_id": escalation_id,
    }


# ---------------------------------------------------------------------------
# Controlled DB-grounded Tool Functions (Zero raw SQL!)
# ---------------------------------------------------------------------------
def _tool_hotel_info(db: Session) -> dict[str, Any]:
    prof = db.execute(select(HotelProfile)).scalars().first()
    total_rooms = db.execute(select(func.count(Room.id))).scalar_one() or 0
    rt_count = db.execute(select(func.count(RoomType.id))).scalar_one() or 0
    return {
        "name": prof.name if prof else "HOTEL OS AI Property",
        "city": prof.city if prof else "",
        "state": prof.state if prof else "Punjab",
        "phone": prof.phone if prof else "",
        "email": prof.email if prof else "",
        "check_in_time": prof.check_in_time if prof else "13:00",
        "check_out_time": prof.check_out_time if prof else "11:00",
        "directions": prof.directions if prof else "",
        "policies": prof.policies if prof else "",
        "total_rooms": int(total_rooms),
        "room_types_count": int(rt_count),
    }


def _tool_check_availability(db: Session, check_in: date, check_out: date, guests: int) -> dict[str, Any]:
    rooms = find_available_rooms(db, check_in, check_out, guests=guests)
    out = []
    for rm in rooms:
        nights, avg_rate, subtotal = compute_room_stay_total(rm, check_in, check_out)
        gst = compute_gst(db, "room", subtotal, unit_rate_for_slab=avg_rate)
        out.append({
            "room_id": rm.id,
            "room_number": rm.room_number,
            "room_type": rm.room_type.name if rm.room_type else "",
            "nights": nights,
            "avg_nightly_rate": float(avg_rate),
            "subtotal": float(subtotal),
            "gst_amount": float(gst["total_tax"]),
            "total_with_gst": float(money(subtotal + gst["total_tax"])),
        })
    return {"check_in": str(check_in), "check_out": str(check_out), "available_rooms": out}


def _tool_create_hold(
    db: Session,
    room_number: str,
    guest_name: str,
    guest_phone: str,
    check_in: date,
    check_out: date,
    guests: int,
    idem_key: str,
    actor=None,
) -> dict[str, Any]:
    rm = db.execute(select(Room).where(Room.room_number == room_number)).scalar_one_or_none()
    if not rm:
        return {"error": f"Room {room_number} does not exist."}
    guest = db.execute(select(Guest).where(Guest.phone == guest_phone)).scalar_one_or_none()
    if not guest:
        guest = Guest(full_name=guest_name, phone=guest_phone, whatsapp_opt_in=False)
        db.add(guest)
        db.flush()
    res = create_reservation_atomic(
        db=db,
        guest_id=guest.id,
        room_ids=[rm.id],
        check_in_date=check_in,
        check_out_date=check_out,
        num_adults=guests,
        source="ai_booking",
        as_hold=True,
        idempotency_key=idem_key,
        actor=actor,
    )
    return {
        "reservation_id": res.id,
        "reservation_number": res.reservation_number,
        "grand_total": float(res.grand_total),
        "status": res.status,
        "hold_expires_at": res.hold_expires_at.isoformat() if res.hold_expires_at else "",
    }


def _tool_get_menu(db: Session, veg_only: bool = False) -> dict[str, Any]:
    rs = db.execute(select(RestaurantSettings)).scalars().first()
    q = select(MenuItem).where(MenuItem.is_available.is_(True))
    if veg_only:
        q = q.where(MenuItem.is_veg.is_(True))
    items = db.execute(q.order_by(MenuItem.name.asc())).scalars().all()
    return {
        "restaurant_name": rs.name if rs else "Restaurant",
        "hours": f"{rs.open_time} - {rs.close_time}" if rs else "07:00 - 23:00",
        "items": [
            {
                "id": i.id,
                "name": i.name,
                "category": i.category.name if i.category else "",
                "price": float(i.price),
                "is_veg": i.is_veg,
                "prep_time_minutes": i.prep_time_minutes,
            }
            for i in items
        ],
    }


def _tool_banquet_info(db: Session) -> dict[str, Any]:
    halls = db.execute(select(BanquetHall).where(BanquetHall.is_active.is_(True))).scalars().all()
    pkgs = db.execute(select(EventPackage).where(EventPackage.is_active.is_(True))).scalars().all()
    return {
        "halls": [
            {
                "name": h.name,
                "capacity_seated": h.capacity_seated,
                "capacity_floating": h.capacity_floating,
                "half_day": float(h.base_rental_half_day),
                "full_day": float(h.base_rental_full_day),
            }
            for h in halls
        ],
        "packages": [
            {
                "name": p.name,
                "price_per_person": float(p.price_per_person),
                "min_guests": p.min_guests,
                "decoration": float(p.decoration_addon_price),
                "dj": float(p.dj_addon_price),
            }
            for p in pkgs
        ],
    }


def _tool_check_banquet_avail(db: Session, event_date: date, time_slot: str) -> dict[str, Any]:
    hall = db.execute(select(BanquetHall).where(BanquetHall.is_active.is_(True))).scalars().first()
    if not hall:
        return {"available": False, "reason": "No active banquet hall configured"}
    conflicts = db.execute(
        select(EventBooking).where(
            EventBooking.hall_id == hall.id,
            EventBooking.event_date == event_date,
            EventBooking.status.notin_(["cancelled"]),
        )
    ).scalars().all()
    for b in conflicts:
        if b.time_slot == "full_day" or time_slot == "full_day" or b.time_slot == time_slot:
            return {"available": False, "reason": f"Already booked ({b.booking_number}, slot: {b.time_slot})"}
    return {"available": True, "reason": f"{hall.name} is open for {time_slot} on {event_date}"}


def _tool_housekeeping_status(db: Session) -> dict[str, Any]:
    dirty = db.execute(select(Room).where(Room.status == "dirty")).scalars().all()
    cleaning = db.execute(select(func.count(Room.id)).where(Room.status == "cleaning")).scalar_one() or 0
    pending = db.execute(select(func.count(HousekeepingTask.id)).where(HousekeepingTask.status == "pending")).scalar_one() or 0
    insp = db.execute(select(func.count(HousekeepingTask.id)).where(HousekeepingTask.status == "inspection")).scalar_one() or 0
    return {
        "dirty_rooms": len(dirty),
        "dirty_room_numbers": [r.room_number for r in dirty],
        "cleaning_rooms": int(cleaning),
        "pending_tasks": int(pending),
        "inspection_tasks": int(insp),
    }


def _tool_low_stock(db: Session) -> dict[str, Any]:
    items = db.execute(select(InventoryItem).where(InventoryItem.current_stock <= InventoryItem.reorder_level)).scalars().all()
    return {
        "low_stock_items": [
            {
                "id": i.id,
                "name": i.name,
                "unit": i.unit,
                "current_stock": float(i.current_stock),
                "reorder_level": float(i.reorder_level),
                "suggested_order_qty": float(i.reorder_quantity),
                "estimated_cost": float(money(Decimal(str(i.reorder_quantity)) * Decimal(str(i.unit_cost)))),
            }
            for i in items
        ]
    }


def _tool_maintenance_summary(db: Session) -> dict[str, Any]:
    open_t = db.execute(select(func.count(MaintenanceTicket.id)).where(MaintenanceTicket.status.in_(["open", "assigned", "in_progress"]))).scalar_one() or 0
    urgent = db.execute(select(func.count(MaintenanceTicket.id)).where(MaintenanceTicket.status.in_(["open", "assigned", "in_progress"]), MaintenanceTicket.priority.in_(["high", "urgent"]))).scalar_one() or 0
    return {"open_tickets": int(open_t), "urgent_tickets": int(urgent)}


def _tool_business_metrics(db: Session, days: int) -> dict[str, Any]:
    start_dt = datetime.now(timezone.utc) - timedelta(days=days)
    start_date = date.today() - timedelta(days=days - 1)
    total_rooms = db.execute(select(func.count(Room.id))).scalar_one() or 0
    occupied = db.execute(select(func.count(Room.id)).where(Room.status == "occupied")).scalar_one() or 0
    occ_pct = round((occupied / total_rooms) * 100, 1) if total_rooms else 0.0

    rev = db.execute(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.status == "verified", Payment.created_at >= start_dt
        )
    ).scalar_one()
    rest_sales = db.execute(
        select(func.coalesce(func.sum(RestaurantOrder.total_amount), 0)).where(
            RestaurantOrder.status != "cancelled", RestaurantOrder.created_at >= start_dt
        )
    ).scalar_one()
    rest_cnt = db.execute(
        select(func.count(RestaurantOrder.id)).where(
            RestaurantOrder.status != "cancelled", RestaurantOrder.created_at >= start_dt
        )
    ).scalar_one() or 0
    banquet_rev = db.execute(
        select(func.coalesce(func.sum(EventBooking.grand_total), 0)).where(
            EventBooking.status != "cancelled"
        )
    ).scalar_one()
    banquet_cnt = db.execute(
        select(func.count(EventBooking.id)).where(EventBooking.status != "cancelled")
    ).scalar_one() or 0
    expenses = db.execute(
        select(func.coalesce(func.sum(Expense.amount), 0)).where(Expense.expense_date >= start_date)
    ).scalar_one()
    open_dues = db.execute(
        select(func.coalesce(func.sum(GuestFolio.balance_due), 0)).where(GuestFolio.status == "open")
    ).scalar_one()

    return {
        "date_range": f"{start_date} to {date.today()}",
        "total_rooms": int(total_rooms),
        "occupied_rooms": int(occupied),
        "occupancy_pct": occ_pct,
        "revenue_collected": float(money(rev)),
        "restaurant_sales": float(money(rest_sales)),
        "restaurant_orders": int(rest_cnt),
        "banquet_revenue": float(money(banquet_rev)),
        "banquet_bookings": int(banquet_cnt),
        "expenses": float(money(expenses)),
        "outstanding_folio_dues": float(money(open_dues)),
    }


def _tool_top_selling(db: Session, days: int) -> dict[str, Any]:
    start_dt = datetime.now(timezone.utc) - timedelta(days=days)
    rows = db.execute(
        select(
            RestaurantOrderItem.item_name,
            func.sum(RestaurantOrderItem.quantity).label("qty"),
            func.sum(RestaurantOrderItem.line_total).label("rev"),
        )
        .join(RestaurantOrder, RestaurantOrder.id == RestaurantOrderItem.order_id)
        .where(RestaurantOrder.status != "cancelled", RestaurantOrder.created_at >= start_dt)
        .group_by(RestaurantOrderItem.item_name)
        .order_by(func.sum(RestaurantOrderItem.quantity).desc())
        .limit(8)
    ).all()
    return {
        "date_range": f"Last {days} days",
        "items": [{"item_name": r[0], "qty": int(r[1]), "revenue": float(money(r[2]))} for r in rows],
    }


def _tool_outstanding(db: Session) -> dict[str, Any]:
    folios = db.execute(select(GuestFolio).where(GuestFolio.status == "open", GuestFolio.balance_due > 0)).scalars().all()
    folio_sum = sum((money(f.balance_due) for f in folios), Decimal("0.00"))
    events = db.execute(select(EventBooking).where(EventBooking.status != "cancelled")).scalars().all()
    ev_due = sum((max(Decimal("0.00"), money(e.grand_total - e.advance_paid)) for e in events), Decimal("0.00"))
    return {
        "open_folio_count": len(folios),
        "open_folio_dues": float(folio_sum),
        "banquet_balance_due": float(ev_due),
        "total_outstanding": float(money(folio_sum + ev_due)),
    }


def _tool_search_kb(db: Session, query: str) -> dict[str, Any]:
    docs = db.execute(select(AIKnowledgeDocument).where(AIKnowledgeDocument.is_active.is_(True))).scalars().all()
    q_words = set(re.findall(r"[a-zA-Z]{3,}", query.lower()))
    scored = []
    for d in docs:
        hay = (d.title + " " + d.content).lower()
        score = sum(1 for w in q_words if w in hay)
        if score > 0:
            scored.append((score, {"title": d.title, "category": d.category, "content": d.content}))
    scored.sort(key=lambda x: x[0], reverse=True)
    return {"matches": [x[1] for x in scored[:3]]}


def _tool_escalate(db: Session, conversation_id: Optional[str], agent_slug: str, reason: str, guest_ref: str) -> dict[str, Any]:
    esc = AIEscalation(
        conversation_id=conversation_id,
        agent_slug=agent_slug,
        reason=reason,
        severity="high",
        guest_ref=guest_ref,
        status="open",
    )
    db.add(esc)
    db.flush()
    create_notification(
        db,
        title="Human handoff requested",
        message=f"Agent '{agent_slug}' escalated: {reason[:140]}",
        category="ai",
        severity="warning",
        target_role="Receptionist",
        entity_type="ai_escalation",
        entity_id=esc.id,
    )
    return {"escalation_id": esc.id, "status": "open"}
