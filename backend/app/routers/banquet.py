from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit import log_audit
from app.database import db_transaction, get_db
from app.models import (
    BanquetHall,
    Employee,
    EventBooking,
    EventEnquiry,
    EventExpense,
    EventPackage,
    EventQuotation,
    HotelProfile,
    Payment,
)
from app.security import require_permission
from app.services.automation import emit_event
from app.services.tax_billing import compute_gst, money, next_sequence_code

router = APIRouter(prefix="/banquet", tags=["Banquet & Events"])


class EnquiryPayload(BaseModel):
    contact_name: str
    contact_phone: str
    contact_email: str = ""
    event_type: str
    preferred_date: date
    time_slot: str = "evening"
    expected_guests: int = Field(ge=10, default=100)
    package_id: Optional[str] = None
    budget: Optional[Decimal] = None
    notes: str = ""


class BookingPayload(BaseModel):
    hall_id: str
    package_id: Optional[str] = None
    enquiry_id: Optional[str] = None
    client_name: str
    client_phone: str
    client_email: str = ""
    event_type: str
    event_date: date
    time_slot: str  # morning, evening, full_day
    guest_count: int = Field(ge=10)
    seating_style: str = "Round Table"
    include_decoration: bool = False
    include_dj: bool = False
    advance_paid: Decimal = Decimal("0.00")
    payment_method: str = "upi"
    notes: str = ""
    idempotency_key: Optional[str] = None


class EventExpensePayload(BaseModel):
    category: str
    description: str
    amount: Decimal
    expense_date: Optional[date] = None


@router.get("/halls")
def list_halls(db: Session = Depends(get_db)):
    rows = db.execute(select(BanquetHall)).scalars().all()
    return [
        {
            "id": h.id, "name": h.name, "description": h.description,
            "capacity_seated": h.capacity_seated, "capacity_floating": h.capacity_floating,
            "base_rental_half_day": float(h.base_rental_half_day),
            "base_rental_full_day": float(h.base_rental_full_day),
            "seating_configurations": h.seating_configurations,
            "facilities": h.facilities, "time_slots": h.time_slots,
        }
        for h in rows
    ]


@router.get("/packages")
def list_packages(db: Session = Depends(get_db)):
    rows = db.execute(select(EventPackage)).scalars().all()
    return [
        {
            "id": p.id, "name": p.name, "description": p.description,
            "price_per_person": float(p.price_per_person), "min_guests": p.min_guests,
            "menu_summary": p.menu_summary,
            "decoration_addon_price": float(p.decoration_addon_price),
            "dj_addon_price": float(p.dj_addon_price),
        }
        for p in rows
    ]


@router.get("/enquiries")
def list_enquiries(db: Session = Depends(get_db), user: Employee = Depends(require_permission("banquet.view"))):
    rows = db.execute(select(EventEnquiry).order_by(EventEnquiry.created_at.desc())).scalars().all()
    return [
        {
            "id": e.id, "enquiry_number": e.enquiry_number, "contact_name": e.contact_name,
            "contact_phone": e.contact_phone, "contact_email": e.contact_email,
            "event_type": e.event_type, "preferred_date": str(e.preferred_date),
            "time_slot": e.time_slot, "expected_guests": e.expected_guests,
            "package_id": e.package_id, "budget": float(e.budget) if e.budget else None,
            "status": e.status, "notes": e.notes,
        }
        for e in rows
    ]


@router.post("/enquiries")
def create_enquiry(payload: EnquiryPayload, db: Session = Depends(get_db), user: Employee = Depends(require_permission("banquet.view"))):
    enq = EventEnquiry(
        enquiry_number=next_sequence_code(db, EventEnquiry, "enquiry_number", "ENQ"),
        **payload.model_dump(),
    )
    db.add(enq)
    db.flush()
    emit_event(
        db,
        trigger_event="banquet.enquiry_created",
        event_key=enq.id,
        payload={
            "enquiry_id": enq.id, "enquiry_number": enq.enquiry_number,
            "event_type": enq.event_type, "guest_count": enq.expected_guests,
            "event_date": str(enq.preferred_date), "entity_type": "event_enquiry", "entity_id": enq.id,
        },
    )
    db.commit()
    return {"id": enq.id, "enquiry_number": enq.enquiry_number}


@router.get("/bookings")
def list_bookings(db: Session = Depends(get_db), user: Employee = Depends(require_permission("banquet.view"))):
    rows = db.execute(select(EventBooking).order_by(EventBooking.event_date.asc())).scalars().all()
    out = []
    for b in rows:
        exp_sum = db.execute(
            select(func.coalesce(func.sum(EventExpense.amount), 0)).where(EventExpense.booking_id == b.id)
        ).scalar_one()
        out.append({
            "id": b.id, "booking_number": b.booking_number, "hall_id": b.hall_id,
            "hall_name": b.hall.name if b.hall else "",
            "client_name": b.client_name, "client_phone": b.client_phone,
            "event_type": b.event_type, "event_date": str(b.event_date), "time_slot": b.time_slot,
            "guest_count": b.guest_count, "seating_style": b.seating_style,
            "hall_rental": float(b.hall_rental), "catering_total": float(b.catering_total),
            "addons_total": float(b.addons_total), "tax_amount": float(b.tax_amount),
            "grand_total": float(b.grand_total), "advance_paid": float(b.advance_paid),
            "balance_due": float(max(Decimal("0.00"), money(b.grand_total - b.advance_paid))),
            "expenses_total": float(money(exp_sum)),
            "estimated_profit": float(money(b.grand_total - b.tax_amount - money(exp_sum))),
            "status": b.status, "notes": b.notes,
        })
    return out


@router.post("/bookings")
def create_booking(
    payload: BookingPayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("banquet.manage")),
):
    with db_transaction(db):
        if payload.idempotency_key:
            dup = db.execute(select(EventBooking).where(EventBooking.idempotency_key == payload.idempotency_key)).scalar_one_or_none()
            if dup:
                return {"id": dup.id, "booking_number": dup.booking_number, "duplicate_prevented": True}

        hall = db.get(BanquetHall, payload.hall_id)
        if not hall:
            raise HTTPException(status_code=404, detail="Banquet hall not found.")

        # Strict overlap prevention across morning / evening / full_day slots
        existing = db.execute(
            select(EventBooking).where(
                EventBooking.hall_id == hall.id,
                EventBooking.event_date == payload.event_date,
                EventBooking.status != "cancelled",
            )
        ).scalars().all()
        for ex in existing:
            if ex.time_slot == "full_day" or payload.time_slot == "full_day" or ex.time_slot == payload.time_slot:
                raise HTTPException(
                    status_code=409,
                    detail=f"{hall.name} is already booked on {payload.event_date} ({ex.time_slot}: {ex.booking_number}).",
                )

        rental = money(hall.base_rental_full_day if payload.time_slot == "full_day" else hall.base_rental_half_day)
        catering = Decimal("0.00")
        addons = Decimal("0.00")
        line_items = [{"description": f"{hall.name} Rental ({payload.time_slot.replace('_', ' ')})", "amount": float(rental)}]

        if payload.package_id:
            pkg = db.get(EventPackage, payload.package_id)
            if pkg:
                catering = money(pkg.price_per_person * payload.guest_count)
                line_items.append({"description": f"{pkg.name} ({payload.guest_count} guests × ₹{pkg.price_per_person})", "amount": float(catering)})
                if payload.include_decoration:
                    addons += money(pkg.decoration_addon_price)
                    line_items.append({"description": "Floral & stage decoration add-on", "amount": float(pkg.decoration_addon_price)})
                if payload.include_dj:
                    addons += money(pkg.dj_addon_price)
                    line_items.append({"description": "DJ & sound system add-on", "amount": float(pkg.dj_addon_price)})

        subtotal = money(rental + catering + addons)
        gst = compute_gst(db, "banquet", subtotal)
        grand = money(subtotal + gst["total_tax"])

        booking = EventBooking(
            booking_number=next_sequence_code(db, EventBooking, "booking_number", "EVT"),
            enquiry_id=payload.enquiry_id,
            hall_id=hall.id,
            package_id=payload.package_id,
            client_name=payload.client_name,
            client_phone=payload.client_phone,
            client_email=payload.client_email,
            event_type=payload.event_type,
            event_date=payload.event_date,
            time_slot=payload.time_slot,
            guest_count=payload.guest_count,
            seating_style=payload.seating_style,
            include_decoration=payload.include_decoration,
            include_dj=payload.include_dj,
            hall_rental=rental,
            catering_total=catering,
            addons_total=addons,
            tax_amount=gst["total_tax"],
            grand_total=grand,
            advance_paid=money(payload.advance_paid),
            status="confirmed",
            notes=payload.notes,
            idempotency_key=payload.idempotency_key,
        )
        db.add(booking)
        db.flush()

        # Auto-generate quotation record
        qtn = EventQuotation(
            quotation_number=next_sequence_code(db, EventQuotation, "quotation_number", "QTN"),
            enquiry_id=payload.enquiry_id,
            booking_id=booking.id,
            client_name=booking.client_name,
            client_phone=booking.client_phone,
            event_date=booking.event_date,
            time_slot=booking.time_slot,
            guest_count=booking.guest_count,
            line_items=line_items,
            subtotal=subtotal,
            tax_amount=gst["total_tax"],
            grand_total=grand,
            valid_until=date.today() + timedelta(days=7),
            status="accepted",
        )
        db.add(qtn)

        if payload.advance_paid > Decimal("0.00"):
            db.add(
                Payment(
                    payment_number=next_sequence_code(db, Payment, "payment_number", "PAY"),
                    reference_type="banquet_booking",
                    reference_id=booking.id,
                    amount=money(payload.advance_paid),
                    method=payload.payment_method,
                    status="verified",
                    notes=f"Banquet advance {booking.booking_number}",
                    received_by_id=user.id,
                )
            )
        if payload.enquiry_id:
            enq = db.get(EventEnquiry, payload.enquiry_id)
            if enq:
                enq.status = "converted"

        log_audit(db, "banquet.booking_created", "event_booking", booking.id, {"booking_number": booking.booking_number, "grand_total": float(grand)}, actor=user)
    return {"id": booking.id, "booking_number": booking.booking_number, "grand_total": float(grand), "quotation_id": qtn.id}


@router.get("/quotations")
def list_quotations(db: Session = Depends(get_db), user: Employee = Depends(require_permission("banquet.view"))):
    rows = db.execute(select(EventQuotation).order_by(EventQuotation.created_at.desc())).scalars().all()
    return [
        {
            "id": q.id, "quotation_number": q.quotation_number, "booking_id": q.booking_id,
            "client_name": q.client_name, "client_phone": q.client_phone,
            "event_date": str(q.event_date), "time_slot": q.time_slot,
            "guest_count": q.guest_count, "line_items": q.line_items,
            "subtotal": float(q.subtotal), "tax_amount": float(q.tax_amount),
            "grand_total": float(q.grand_total), "valid_until": str(q.valid_until), "status": q.status,
        }
        for q in rows
    ]


@router.get("/bookings/{booking_id}/quotation-html", response_class=HTMLResponse)
def render_branded_quotation(booking_id: str, db: Session = Depends(get_db)):
    b = db.get(EventBooking, booking_id)
    if not b:
        raise HTTPException(status_code=404, detail="Booking not found.")
    prof = db.execute(select(HotelProfile)).scalars().first()
    hname = prof.name if prof else "Hotel Surya Heritage"
    addr = f"{prof.address_line1}, {prof.city}, {prof.state}" if prof else ""
    gstin = prof.gstin if prof else ""
    html = f"""<!doctype html><html><head><meta charset='utf-8'><title>Quotation {b.booking_number}</title>
    <style>body{{font-family:system-ui,sans-serif;max-width:760px;margin:32px auto;color:#172030;padding:24px;border:1px solid #e2e6ed;border-radius:10px}}
    h1{{margin:0 0 4px}}.sub{{color:#5a6679;font-size:13px}}table{{width:100%;border-collapse:collapse;margin:20px 0}}
    th,td{{padding:10px;border-bottom:1px solid #e2e6ed;text-align:left}}th:last-child,td:last-child{{text-align:right}}
    .tot td{{font-weight:700;font-size:16px}}.btn{{background:#121a26;color:#fff;border:0;padding:8px 16px;border-radius:6px;cursor:pointer}}@media print{{.btn{{display:none}}}}</style></head>
    <body><button class='btn' onclick='window.print()' style='float:right'>Print / Save PDF</button>
    <h1>{hname}</h1><div class='sub'>{addr} · GSTIN: {gstin}</div><hr style='margin:16px 0;border:none;border-top:2px solid #c68b2e'/>
    <h3>Banquet Quotation & Confirmation · {b.booking_number}</h3>
    <p><strong>Client:</strong> {b.client_name} ({b.client_phone})<br>
    <strong>Event:</strong> {b.event_type} · <strong>Date:</strong> {b.event_date} ({b.time_slot}) · <strong>Guests:</strong> {b.guest_count}</p>
    <table><thead><tr><th>Description</th><th>Amount (INR)</th></tr></thead><tbody>
    <tr><td>Banquet Hall Rental ({b.hall.name if b.hall else 'Hall'})</td><td>₹{float(b.hall_rental):,.2f}</td></tr>
    <tr><td>Catering Package ({b.guest_count} guests)</td><td>₹{float(b.catering_total):,.2f}</td></tr>
    <tr><td>Decoration / DJ Add-ons</td><td>₹{float(b.addons_total):,.2f}</td></tr>
    <tr><td>GST (18% - HSN 996334)</td><td>₹{float(b.tax_amount):,.2f}</td></tr>
    <tr class='tot'><td>Grand Total</td><td>₹{float(b.grand_total):,.2f}</td></tr>
    <tr><td>Advance Paid</td><td>₹{float(b.advance_paid):,.2f}</td></tr>
    <tr><td>Balance Payable</td><td>₹{float(max(Decimal('0'), b.grand_total - b.advance_paid)):,.2f}</td></tr>
    </tbody></table></body></html>"""
    return HTMLResponse(content=html)


@router.post("/bookings/{booking_id}/expenses")
def add_event_expense(
    booking_id: str,
    payload: EventExpensePayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("banquet.manage")),
):
    b = db.get(EventBooking, booking_id)
    if not b:
        raise HTTPException(status_code=404, detail="Booking not found.")
    exp = EventExpense(
        booking_id=b.id,
        category=payload.category,
        description=payload.description,
        amount=money(payload.amount),
        expense_date=payload.expense_date or date.today(),
    )
    db.add(exp)
    db.commit()
    return {"id": exp.id}
