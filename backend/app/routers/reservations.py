from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import log_audit
from app.database import db_transaction, get_db
from app.models import (
    BookingHold,
    Employee,
    FolioCharge,
    Guest,
    GuestFolio,
    Payment,
    Reservation,
    ReservationRoom,
    Room,
)
from app.realtime import ws_manager
from app.security import require_permission
from app.services.bookings import (
    check_room_available,
    compute_room_stay_total,
    create_reservation_atomic,
    expire_stale_holds,
    find_available_rooms,
    perform_check_in,
    perform_check_out,
)
from app.services.tax_billing import compute_gst, money, next_sequence_code, recalculate_folio

router = APIRouter(prefix="/reservations", tags=["Reservations & Reception"])


class CreateReservationPayload(BaseModel):
    guest_id: Optional[str] = None
    guest_name: Optional[str] = None
    guest_phone: Optional[str] = None
    guest_email: str = ""
    guest_state: str = "Punjab"
    room_ids: list[str]
    check_in_date: date
    check_out_date: date
    num_adults: int = Field(ge=1, default=2)
    num_children: int = Field(ge=0, default=0)
    source: str = "walk_in"
    group_name: str = ""
    special_requests: str = ""
    discount_amount: Decimal = Decimal("0.00")
    as_hold: bool = False
    idempotency_key: Optional[str] = None


class CheckInPayload(BaseModel):
    id_verified: bool = True
    deposit_amount: Decimal = Decimal("0.00")
    deposit_method: str = "upi"
    early_check_in: bool = False
    notes: str = ""


class CheckOutPayload(BaseModel):
    late_check_out: bool = False
    allow_balance_due: bool = False
    notes: str = ""


class TransferPayload(BaseModel):
    new_room_id: str
    reason: str = ""


class FolioChargePayload(BaseModel):
    charge_type: str = "service"
    description: str
    amount: Decimal
    source_id: Optional[str] = None


class FolioPaymentPayload(BaseModel):
    amount: Decimal
    method: str = "upi"
    external_ref: str = ""
    notes: str = ""
    idempotency_key: Optional[str] = None


class CreateHoldPayload(BaseModel):
    room_ids: list[str]
    check_in_date: date
    check_out_date: date
    expires_at: datetime
    guest_name: str = ""
    guest_phone: str = ""


def _serialize_reservation(r: Reservation, db: Session) -> dict:
    folio = db.execute(select(GuestFolio).where(GuestFolio.reservation_id == r.id)).scalar_one_or_none()
    return {
        "id": r.id,
        "reservation_number": r.reservation_number,
        "guest_id": r.guest_id,
        "guest_name": r.guest.full_name if r.guest else "",
        "guest_phone": r.guest.phone if r.guest else "",
        "is_foreign_national": r.guest.is_foreign_national if r.guest else False,
        "c_form_status": r.guest.c_form_status if r.guest else "not_required",
        "source": r.source,
        "group_name": r.group_name,
        "check_in_date": str(r.check_in_date),
        "check_out_date": str(r.check_out_date),
        "num_adults": r.num_adults,
        "num_children": r.num_children,
        "status": r.status,
        "special_requests": r.special_requests,
        "total_room_amount": float(r.total_room_amount),
        "tax_amount": float(r.tax_amount),
        "discount_amount": float(r.discount_amount),
        "grand_total": float(r.grand_total),
        "advance_paid": float(r.advance_paid),
        "folio_id": folio.id if folio else None,
        "folio_number": folio.folio_number if folio else None,
        "balance_due": float(folio.balance_due) if folio else float(r.grand_total),
        "hold_expires_at": r.hold_expires_at.isoformat() if r.hold_expires_at else None,
        "rooms": [
            {
                "room_id": rr.room_id,
                "room_number": rr.room.room_number if rr.room else "",
                "room_type": rr.room.room_type.name if rr.room and rr.room.room_type else "",
                "nightly_rate": float(rr.nightly_rate),
                "nights": rr.nights,
                "subtotal": float(rr.subtotal),
                "status": rr.status,
            }
            for rr in r.reservation_rooms
        ],
    }


@router.get("/availability")
def check_availability(
    check_in: date,
    check_out: date,
    guests: int = 1,
    room_type_id: Optional[str] = None,
    db: Session = Depends(get_db),
):
    rooms = find_available_rooms(db, check_in, check_out, guests=guests, room_type_id=room_type_id)
    out = []
    for rm in rooms:
        nights, avg, subtotal = compute_room_stay_total(rm, check_in, check_out)
        gst = compute_gst(db, "room", subtotal, unit_rate_for_slab=avg)
        out.append({
            "id": rm.id, "room_number": rm.room_number, "floor": rm.floor,
            "room_type_id": rm.room_type_id,
            "room_type_name": rm.room_type.name if rm.room_type else "",
            "max_occupancy": rm.max_occupancy, "status": rm.status,
            "nights": nights, "avg_nightly_rate": float(avg),
            "subtotal": float(subtotal), "gst_amount": float(gst["total_tax"]),
            "total_with_gst": float(money(subtotal + gst["total_tax"])),
        })
    return {"check_in": str(check_in), "check_out": str(check_out), "available_rooms": out}


@router.get("")
def list_reservations(
    status: Optional[str] = None,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("reservations.view")),
):
    q = select(Reservation).order_by(Reservation.created_at.desc())
    if status:
        q = q.where(Reservation.status == status)
    rows = db.execute(q.limit(200)).scalars().all()
    return [_serialize_reservation(r, db) for r in rows]


@router.post("")
def create_reservation(
    payload: CreateReservationPayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("reservations.manage")),
):
    with db_transaction(db):
        guest_id = payload.guest_id
        if not guest_id:
            if not payload.guest_name or not payload.guest_phone:
                raise HTTPException(status_code=400, detail="Provide guest_id or guest_name + guest_phone.")
            existing_g = db.execute(select(Guest).where(Guest.phone == payload.guest_phone.strip())).scalar_one_or_none()
            if existing_g:
                guest_id = existing_g.id
            else:
                g = Guest(
                    full_name=payload.guest_name.strip(),
                    phone=payload.guest_phone.strip(),
                    email=payload.guest_email.strip(),
                    state=payload.guest_state,
                )
                db.add(g)
                db.flush()
                guest_id = g.id

        res = create_reservation_atomic(
            db=db,
            guest_id=guest_id,
            room_ids=payload.room_ids,
            check_in_date=payload.check_in_date,
            check_out_date=payload.check_out_date,
            num_adults=payload.num_adults,
            num_children=payload.num_children,
            source=payload.source,
            group_name=payload.group_name,
            special_requests=payload.special_requests,
            discount_amount=payload.discount_amount,
            as_hold=payload.as_hold,
            idempotency_key=payload.idempotency_key,
            actor=user,
        )
    db.refresh(res)
    return _serialize_reservation(res, db)


@router.get("/holds")
def list_holds(
    active_only: bool = True,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("reservations.view")),
):
    expire_stale_holds(db)
    db.commit()
    q = select(BookingHold).order_by(BookingHold.expires_at.asc())
    if active_only:
        q = q.where(BookingHold.status == "active")
    rows = db.execute(q.limit(100)).scalars().all()
    room_nums = {r.id: r.room_number for r in db.execute(select(Room)).scalars().all()}
    return [
        {
            "id": h.id,
            "room_id": h.room_id,
            "room_number": room_nums.get(h.room_id, ""),
            "check_in_date": str(h.check_in_date),
            "check_out_date": str(h.check_out_date),
            "guest_name": h.guest_name,
            "guest_phone": h.guest_phone,
            "reservation_id": h.reservation_id,
            "expires_at": h.expires_at.isoformat(),
            "status": h.status,
        }
        for h in rows
    ]


@router.post("/holds")
def create_hold(
    payload: CreateHoldPayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("reservations.manage")),
):
    exp = payload.expires_at if payload.expires_at.tzinfo else payload.expires_at.replace(tzinfo=timezone.utc)
    if exp <= datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Hold expiry must be in the future.")
    if payload.check_out_date <= payload.check_in_date:
        raise HTTPException(status_code=400, detail="Check-out date must be after check-in date.")
    room_ids = list(dict.fromkeys(payload.room_ids))
    if not room_ids:
        raise HTTPException(status_code=400, detail="Select at least one room to hold.")

    with db_transaction(db):
        created = []
        for rid in room_ids:
            rm = db.get(Room, rid)
            if not rm:
                raise HTTPException(status_code=404, detail=f"Room {rid} not found.")
            if rm.status in ("maintenance", "out_of_service"):
                raise HTTPException(status_code=409, detail=f"Room {rm.room_number} is {rm.status}.")
            if not check_room_available(db, rm.id, payload.check_in_date, payload.check_out_date):
                raise HTTPException(
                    status_code=409,
                    detail=f"Room {rm.room_number} is unavailable for {payload.check_in_date} to {payload.check_out_date}.",
                )
            h = BookingHold(
                room_id=rm.id,
                check_in_date=payload.check_in_date,
                check_out_date=payload.check_out_date,
                guest_name=payload.guest_name.strip(),
                guest_phone=payload.guest_phone.strip(),
                expires_at=exp,
                status="active",
            )
            db.add(h)
            db.flush()
            created.append({"id": h.id, "room_id": rm.id, "room_number": rm.room_number, "expires_at": h.expires_at.isoformat(), "status": h.status})
        log_audit(db, "booking_hold.created", "booking_hold", created[0]["id"], {"rooms": [c["room_number"] for c in created]}, actor=user)
    return {"holds": created}


@router.post("/{reservation_id}/confirm")
def confirm_hold_reservation(
    reservation_id: str,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("reservations.manage")),
):
    with db_transaction(db):
        expire_stale_holds(db)
        res = db.get(Reservation, reservation_id)
        if not res:
            raise HTTPException(status_code=404, detail="Reservation not found.")
        if res.status != "hold":
            raise HTTPException(status_code=400, detail=f"Only hold reservations can be confirmed (current: '{res.status}').")

        for rr in res.reservation_rooms:
            if rr.status == "active" and not check_room_available(
                db, rr.room_id, res.check_in_date, res.check_out_date, exclude_reservation_id=res.id
            ):
                rm = db.get(Room, rr.room_id)
                raise HTTPException(status_code=409, detail=f"Room {rm.room_number if rm else rr.room_id} is no longer available.")

        res.status = "confirmed"
        res.hold_expires_at = None
        holds = db.execute(select(BookingHold).where(BookingHold.reservation_id == res.id, BookingHold.status == "active")).scalars().all()
        for h in holds:
            h.status = "converted"
        if res.check_in_date == date.today():
            for rr in res.reservation_rooms:
                rm = db.get(Room, rr.room_id)
                if rm and rm.status == "available":
                    rm.status = "reserved"
        log_audit(db, "reservation.hold_confirmed", "reservation", res.id, {"reservation_number": res.reservation_number}, actor=user)
    ws_manager.broadcast_sync("reservation.confirmed", {"id": res.id, "reservation_number": res.reservation_number}, channel="global")
    db.refresh(res)
    return _serialize_reservation(res, db)


@router.post("/{reservation_id}/check-in")
def check_in(
    reservation_id: str,
    payload: CheckInPayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("reception.operate")),
):
    with db_transaction(db):
        res = perform_check_in(
            db=db,
            reservation_id=reservation_id,
            id_verified=payload.id_verified,
            deposit_amount=payload.deposit_amount,
            deposit_method=payload.deposit_method,
            early_check_in=payload.early_check_in,
            notes=payload.notes,
            actor=user,
        )
    db.refresh(res)
    return _serialize_reservation(res, db)


@router.post("/{reservation_id}/check-out")
def check_out(
    reservation_id: str,
    payload: CheckOutPayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("reception.operate")),
):
    with db_transaction(db):
        result = perform_check_out(
            db=db,
            reservation_id=reservation_id,
            late_check_out=payload.late_check_out,
            allow_balance_due=payload.allow_balance_due,
            notes=payload.notes,
            actor=user,
        )
    return result


@router.post("/{reservation_id}/cancel")
def cancel_reservation(
    reservation_id: str,
    reason: str = Query(""),
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("reservations.manage")),
):
    res = db.get(Reservation, reservation_id)
    if not res:
        raise HTTPException(status_code=404, detail="Reservation not found.")
    if res.status in ("checked_in", "checked_out"):
        raise HTTPException(status_code=400, detail=f"Cannot cancel a reservation in status '{res.status}'.")
    res.status = "cancelled"
    for rr in res.reservation_rooms:
        rm = db.get(Room, rr.room_id)
        if rm and rm.status == "reserved":
            rm.status = "available"
    log_audit(db, "reservation.cancelled", "reservation", res.id, {"reason": reason}, actor=user)
    db.commit()
    return {"id": res.id, "status": res.status}


@router.post("/{reservation_id}/transfer-room")
def transfer_room(
    reservation_id: str,
    payload: TransferPayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("reception.operate")),
):
    with db_transaction(db):
        res = db.get(Reservation, reservation_id)
        if not res or res.status not in ("confirmed", "checked_in"):
            raise HTTPException(status_code=400, detail="Reservation not eligible for room transfer.")
        new_room = db.get(Room, payload.new_room_id)
        if not new_room:
            raise HTTPException(status_code=404, detail="Target room not found.")
        if not check_room_available(db, new_room.id, res.check_in_date, res.check_out_date, exclude_reservation_id=res.id):
            raise HTTPException(status_code=409, detail=f"Room {new_room.room_number} is not available for these dates.")

        old_rr = next((x for x in res.reservation_rooms if x.status == "active"), None)
        if old_rr:
            old_rm = db.get(Room, old_rr.room_id)
            if old_rm and old_rm.status == "occupied":
                old_rm.status = "dirty"
            old_rr.status = "transferred"

        nights, avg_rate, subtotal = compute_room_stay_total(new_room, res.check_in_date, res.check_out_date)
        db.add(
            ReservationRoom(
                reservation_id=res.id, room_id=new_room.id,
                nightly_rate=avg_rate, nights=nights, subtotal=subtotal, status="active",
            )
        )
        if res.status == "checked_in":
            new_room.status = "occupied"
        log_audit(db, "reservation.room_transferred", "reservation", res.id, {"new_room": new_room.room_number, "reason": payload.reason}, actor=user)
    return {"status": "transferred", "new_room_number": new_room.room_number}


@router.get("/{reservation_id}/folio")
def get_folio(
    reservation_id: str,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("reception.operate")),
):
    folio = db.execute(select(GuestFolio).where(GuestFolio.reservation_id == reservation_id)).scalar_one_or_none()
    if not folio:
        raise HTTPException(status_code=404, detail="Folio not found.")
    recalculate_folio(db, folio)
    charges = db.execute(select(FolioCharge).where(FolioCharge.folio_id == folio.id).order_by(FolioCharge.posted_at)).scalars().all()
    payments = (
        db.execute(
            select(Payment).where(
                Payment.reference_type.in_(["folio", "reservation"]),
                Payment.reference_id.in_([folio.id, reservation_id]),
            ).order_by(Payment.created_at)
        )
        .scalars()
        .all()
    )
    return {
        "id": folio.id,
        "folio_number": folio.folio_number,
        "reservation_id": folio.reservation_id,
        "status": folio.status,
        "total_charges": float(folio.total_charges),
        "total_tax": float(folio.total_tax),
        "total_discounts": float(folio.total_discounts),
        "total_payments": float(folio.total_payments),
        "balance_due": float(folio.balance_due),
        "charges": [
            {
                "id": c.id, "charge_type": c.charge_type, "description": c.description,
                "amount": float(c.amount), "tax_amount": float(c.tax_amount),
                "hsn_sac": c.hsn_sac, "source_type": c.source_type, "posted_at": c.posted_at.isoformat(),
            }
            for c in charges
        ],
        "payments": [
            {
                "id": p.id, "payment_number": p.payment_number, "amount": float(p.amount),
                "method": p.method, "status": p.status, "external_ref": p.external_ref,
                "created_at": p.created_at.isoformat(),
            }
            for p in payments
        ],
    }


@router.post("/{reservation_id}/folio/charges")
def post_folio_charge(
    reservation_id: str,
    payload: FolioChargePayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("reception.operate")),
):
    folio = db.execute(select(GuestFolio).where(GuestFolio.reservation_id == reservation_id, GuestFolio.status == "open")).scalar_one_or_none()
    if not folio:
        raise HTTPException(status_code=400, detail="Open guest folio not found.")
    import uuid
    src_id = payload.source_id or str(uuid.uuid4())
    existing = db.execute(
        select(FolioCharge).where(FolioCharge.source_type == "manual_service", FolioCharge.source_id == src_id)
    ).scalar_one_or_none()
    if existing:
        return {"id": existing.id, "duplicate_prevented": True}
    tax_amt = Decimal("0.00")
    hsn = ""
    if payload.charge_type != "discount":
        gst = compute_gst(db, "service", payload.amount)
        tax_amt = gst["total_tax"]
        hsn = gst["hsn_sac"]
    ch = FolioCharge(
        folio_id=folio.id,
        charge_type=payload.charge_type,
        description=payload.description,
        amount=money(payload.amount),
        tax_amount=tax_amt,
        hsn_sac=hsn,
        source_type="manual_service",
        source_id=src_id,
        posted_by_id=user.id,
    )
    db.add(ch)
    db.flush()
    recalculate_folio(db, folio)
    log_audit(db, "folio.charge_posted", "guest_folio", folio.id, {"desc": payload.description, "amount": float(payload.amount)}, actor=user)
    db.commit()
    return {"id": ch.id, "balance_due": float(folio.balance_due)}


@router.post("/{reservation_id}/folio/payments")
def record_folio_payment(
    reservation_id: str,
    payload: FolioPaymentPayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("reception.operate")),
):
    if payload.idempotency_key:
        dup = db.execute(select(Payment).where(Payment.idempotency_key == payload.idempotency_key)).scalar_one_or_none()
        if dup:
            return {"id": dup.id, "payment_number": dup.payment_number, "duplicate_prevented": True}
    if money(payload.amount) <= Decimal("0.00"):
        raise HTTPException(status_code=400, detail="Payment amount must be greater than zero.")
    folio = db.execute(select(GuestFolio).where(GuestFolio.reservation_id == reservation_id)).scalar_one_or_none()
    if not folio:
        raise HTTPException(status_code=404, detail="Folio not found.")
    pay = Payment(
        payment_number=next_sequence_code(db, Payment, "payment_number", "PAY"),
        reference_type="folio",
        reference_id=folio.id,
        amount=money(payload.amount),
        method=payload.method,
        status="verified",
        external_ref=payload.external_ref,
        idempotency_key=payload.idempotency_key,
        notes=payload.notes,
        received_by_id=user.id,
    )
    db.add(pay)
    db.flush()
    recalculate_folio(db, folio)
    res = db.get(Reservation, reservation_id)
    if res:
        res.advance_paid = folio.total_payments
    log_audit(db, "payment.recorded", "guest_folio", folio.id, {"amount": float(pay.amount), "method": pay.method}, actor=user)
    db.commit()
    return {"id": pay.id, "payment_number": pay.payment_number, "balance_due": float(folio.balance_due)}
