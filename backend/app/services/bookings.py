from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Iterable, Optional

from fastapi import HTTPException, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.audit import log_audit
from app.database import lock_rows_for_update
from app.models import (
    BookingHold,
    CheckIn,
    CheckOut,
    Employee,
    FolioCharge,
    Guest,
    GuestFolio,
    HotelSettings,
    HousekeepingTask,
    Payment,
    Reservation,
    ReservationRoom,
    Role,
    Room,
)
from app.realtime import ws_manager
from app.services.automation import create_notification, emit_event
from app.services.tax_billing import (
    compute_gst,
    generate_folio_invoice,
    money,
    next_sequence_code,
    recalculate_folio,
)

ACTIVE_RES_STATUSES = ("hold", "confirmed", "checked_in")


def expire_stale_holds(db: Session) -> int:
    now = datetime.now(timezone.utc)
    stale_holds = (
        db.execute(
            select(BookingHold).where(BookingHold.status == "active", BookingHold.expires_at < now)
        )
        .scalars()
        .all()
    )
    count = 0
    for hold in stale_holds:
        hold.status = "expired"
        count += 1
        if hold.reservation_id:
            res = db.get(Reservation, hold.reservation_id)
            if res and res.status == "hold":
                res.status = "cancelled"
    if count:
        db.flush()
    return count


def compute_room_stay_total(room: Room, check_in: date, check_out: date) -> tuple[int, Decimal, Decimal]:
    nights = (check_out - check_in).days
    if nights <= 0:
        raise HTTPException(status_code=400, detail="Check-out date must be after check-in date.")
    total = Decimal("0.00")
    curr = check_in
    while curr < check_out:
        if room.seasonal_rate is not None and curr.month in (10, 11, 12, 1):
            rate = money(room.seasonal_rate)
        elif curr.weekday() in (4, 5, 6):  # Fri, Sat, Sun
            rate = money(room.weekend_rate)
        else:
            rate = money(room.base_rate)
        total += rate
        curr += timedelta(days=1)
    avg_nightly = money(total / Decimal(nights))
    return nights, avg_nightly, money(total)


def check_room_available(
    db: Session,
    room_id: str,
    check_in: date,
    check_out: date,
    exclude_reservation_id: Optional[str] = None,
) -> bool:
    """Strictly verify no overlapping active reservation or unexpired booking hold."""
    expire_stale_holds(db)

    q = (
        select(ReservationRoom.id)
        .join(Reservation, Reservation.id == ReservationRoom.reservation_id)
        .where(
            ReservationRoom.room_id == room_id,
            ReservationRoom.status == "active",
            Reservation.status.in_(ACTIVE_RES_STATUSES),
            Reservation.check_in_date < check_out,
            Reservation.check_out_date > check_in,
        )
    )
    if exclude_reservation_id:
        q = q.where(Reservation.id != exclude_reservation_id)
    if db.execute(q).first() is not None:
        return False

    now = datetime.now(timezone.utc)
    hold_q = select(BookingHold.id).where(
        BookingHold.room_id == room_id,
        BookingHold.status == "active",
        BookingHold.expires_at > now,
        BookingHold.check_in_date < check_out,
        BookingHold.check_out_date > check_in,
    )
    if exclude_reservation_id:
        hold_q = hold_q.where(
            or_(BookingHold.reservation_id.is_(None), BookingHold.reservation_id != exclude_reservation_id)
        )
    if db.execute(hold_q).first() is not None:
        return False
    return True


def find_available_rooms(
    db: Session,
    check_in: date,
    check_out: date,
    guests: int = 1,
    room_type_id: Optional[str] = None,
) -> list[Room]:
    if check_out <= check_in:
        raise HTTPException(status_code=400, detail="Check-out date must be after check-in date.")
    q = select(Room).where(
        Room.status.notin_(["maintenance", "out_of_service"]),
        Room.max_occupancy >= max(1, guests),
    )
    if room_type_id:
        q = q.where(Room.room_type_id == room_type_id)
    candidates = db.execute(q.order_by(Room.room_number.asc())).scalars().all()
    return [r for r in candidates if check_room_available(db, r.id, check_in, check_out)]


def create_reservation_atomic(
    db: Session,
    guest_id: str,
    room_ids: Iterable[str],
    check_in_date: date,
    check_out_date: date,
    num_adults: int = 2,
    num_children: int = 0,
    source: str = "walk_in",
    group_name: str = "",
    special_requests: str = "",
    discount_amount: Decimal = Decimal("0.00"),
    as_hold: bool = False,
    idempotency_key: Optional[str] = None,
    actor=None,
) -> Reservation:
    if check_out_date <= check_in_date:
        raise HTTPException(status_code=400, detail="Check-out date must be after check-in date.")
    room_id_list = list(dict.fromkeys(room_ids))
    if not room_id_list:
        raise HTTPException(status_code=400, detail="At least one room must be selected.")

    # Idempotency check
    if idempotency_key:
        existing = db.execute(
            select(Reservation).where(Reservation.idempotency_key == idempotency_key)
        ).scalar_one_or_none()
        if existing:
            return existing

    guest = db.get(Guest, guest_id)
    if not guest:
        raise HTTPException(status_code=404, detail="Guest not found.")

    # Lock candidate rooms
    rooms_q = lock_rows_for_update(select(Room).where(Room.id.in_(room_id_list)).order_by(Room.id))
    rooms = db.execute(rooms_q).scalars().all()
    if len(rooms) != len(room_id_list):
        raise HTTPException(status_code=404, detail="One or more selected rooms do not exist.")

    for rm in rooms:
        if rm.status in ("maintenance", "out_of_service"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Room {rm.room_number} is currently {rm.status} and cannot be booked.",
            )
        if not check_room_available(db, rm.id, check_in_date, check_out_date):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Room {rm.room_number} is already reserved or held for {check_in_date} to {check_out_date}.",
            )

    hotel_settings = db.execute(select(HotelSettings)).scalars().first()
    hold_mins = hotel_settings.booking_hold_minutes if hotel_settings else 30

    is_interstate = guest.state.strip().lower() not in ("", "punjab")
    total_room_amount = Decimal("0.00")
    total_tax = Decimal("0.00")
    room_lines = []

    for rm in rooms:
        nights, avg_rate, subtotal = compute_room_stay_total(rm, check_in_date, check_out_date)
        gst = compute_gst(db, "room", subtotal, unit_rate_for_slab=avg_rate, is_interstate=is_interstate)
        total_room_amount += subtotal
        total_tax += gst["total_tax"]
        room_lines.append((rm, nights, avg_rate, subtotal, gst))

    disc = money(discount_amount)
    grand_total = max(Decimal("0.00"), money(total_room_amount + total_tax - disc))
    hold_exp = datetime.now(timezone.utc) + timedelta(minutes=hold_mins) if as_hold else None

    res = Reservation(
        reservation_number=next_sequence_code(db, Reservation, "reservation_number", "RES"),
        guest_id=guest.id,
        source=source,
        group_name=group_name,
        check_in_date=check_in_date,
        check_out_date=check_out_date,
        num_adults=num_adults,
        num_children=num_children,
        status="hold" if as_hold else "confirmed",
        special_requests=special_requests,
        total_room_amount=money(total_room_amount),
        tax_amount=money(total_tax),
        discount_amount=disc,
        grand_total=grand_total,
        idempotency_key=idempotency_key,
        hold_expires_at=hold_exp,
        created_by_id=getattr(actor, "id", None),
    )
    db.add(res)
    db.flush()

    folio = GuestFolio(
        folio_number=next_sequence_code(db, GuestFolio, "folio_number", "FOL"),
        reservation_id=res.id,
        guest_id=guest.id,
        status="open",
    )
    db.add(folio)
    db.flush()

    for rm, nights, avg_rate, subtotal, gst in room_lines:
        db.add(
            ReservationRoom(
                reservation_id=res.id,
                room_id=rm.id,
                nightly_rate=avg_rate,
                nights=nights,
                subtotal=subtotal,
            )
        )
        db.add(
            FolioCharge(
                folio_id=folio.id,
                charge_type="room",
                description=f"Room {rm.room_number} ({nights} night{'s' if nights != 1 else ''}: {check_in_date} to {check_out_date})",
                amount=subtotal,
                tax_amount=gst["total_tax"],
                hsn_sac=gst["hsn_sac"],
                source_type="reservation_room",
                source_id=f"{res.id}:{rm.id}",
                posted_by_id=getattr(actor, "id", None),
            )
        )
        if as_hold:
            db.add(
                BookingHold(
                    room_id=rm.id,
                    check_in_date=check_in_date,
                    check_out_date=check_out_date,
                    guest_name=guest.full_name,
                    guest_phone=guest.phone,
                    reservation_id=res.id,
                    expires_at=hold_exp,
                    status="active",
                )
            )
        if check_in_date == date.today() and rm.status == "available" and not as_hold:
            rm.status = "reserved"

    if disc > Decimal("0.00"):
        db.add(
            FolioCharge(
                folio_id=folio.id,
                charge_type="discount",
                description="Reservation discount",
                amount=disc,
                tax_amount=Decimal("0.00"),
                hsn_sac="",
                source_type="reservation_discount",
                source_id=res.id,
                posted_by_id=getattr(actor, "id", None),
            )
        )

    recalculate_folio(db, folio)
    log_audit(
        db,
        action="reservation.created",
        entity_type="reservation",
        entity_id=res.id,
        details={
            "reservation_number": res.reservation_number,
            "rooms": [rm.room_number for rm, *_ in room_lines],
            "status": res.status,
            "grand_total": float(grand_total),
        },
        actor=actor,
    )
    create_notification(
        db,
        title=f"New booking {res.reservation_number}",
        message=f"{guest.full_name} booked {', '.join(rm.room_number for rm, *_ in room_lines)} ({check_in_date} → {check_out_date}).",
        category="reservation",
        severity="info",
        target_role="Receptionist",
        entity_type="reservation",
        entity_id=res.id,
    )
    ws_manager.broadcast_sync(
        "reservation.created",
        {"id": res.id, "reservation_number": res.reservation_number, "status": res.status},
        channel="global",
    )
    return res


def perform_check_in(
    db: Session,
    reservation_id: str,
    id_verified: bool = False,
    deposit_amount: Decimal = Decimal("0.00"),
    deposit_method: str = "upi",
    early_check_in: bool = False,
    notes: str = "",
    actor=None,
) -> Reservation:
    res = db.get(Reservation, reservation_id)
    if not res:
        raise HTTPException(status_code=404, detail="Reservation not found.")
    if res.status not in ("confirmed", "hold"):
        raise HTTPException(status_code=400, detail=f"Cannot check in reservation in status '{res.status}'.")

    res.status = "checked_in"
    res.early_check_in = early_check_in
    for rr in res.reservation_rooms:
        if rr.status == "active":
            rm = db.get(Room, rr.room_id)
            if rm:
                rm.status = "occupied"

    # Mark holds converted
    holds = db.execute(select(BookingHold).where(BookingHold.reservation_id == res.id)).scalars().all()
    for h in holds:
        h.status = "converted"

    ci = CheckIn(
        reservation_id=res.id,
        checked_in_by_id=getattr(actor, "id", None),
        id_verified=id_verified,
        deposit_amount=money(deposit_amount),
        notes=notes,
    )
    db.add(ci)

    folio = db.execute(select(GuestFolio).where(GuestFolio.reservation_id == res.id)).scalar_one()
    if early_check_in:
        hs = db.execute(select(HotelSettings)).scalars().first()
        fee = money(hs.early_checkin_charge if hs else Decimal("700.00"))
        gst = compute_gst(db, "service", fee)
        existing_charge = db.execute(
            select(FolioCharge).where(
                FolioCharge.source_type == "early_checkin", FolioCharge.source_id == res.id
            )
        ).scalar_one_or_none()
        if not existing_charge:
            db.add(
                FolioCharge(
                    folio_id=folio.id,
                    charge_type="service",
                    description="Early check-in charge",
                    amount=fee,
                    tax_amount=gst["total_tax"],
                    hsn_sac=gst["hsn_sac"],
                    source_type="early_checkin",
                    source_id=res.id,
                    posted_by_id=getattr(actor, "id", None),
                )
            )

    if money(deposit_amount) > Decimal("0.00"):
        db.add(
            Payment(
                payment_number=next_sequence_code(db, Payment, "payment_number", "PAY"),
                reference_type="folio",
                reference_id=folio.id,
                amount=money(deposit_amount),
                method=deposit_method,
                status="verified",
                notes="Check-in deposit",
                received_by_id=getattr(actor, "id", None),
            )
        )
        res.advance_paid = money(res.advance_paid + money(deposit_amount))

    recalculate_folio(db, folio)
    log_audit(db, "reservation.checked_in", "reservation", res.id, {"id_verified": id_verified}, actor=actor)
    ws_manager.broadcast_sync("room.updated", {"reservation_id": res.id, "status": "occupied"}, channel="global")
    return res


def _pick_housekeeping_assignee(db: Session) -> Optional[str]:
    staff = (
        db.execute(
            select(Employee)
            .join(Employee.roles)
            .where(
                Employee.is_active.is_(True),
                Role.name.in_(["Housekeeping Staff", "Housekeeping Supervisor"]),
            )
        )
        .unique()
        .scalars()
        .all()
    )
    if not staff:
        return None
    # Pick staff member with fewest open tasks
    best_id = None
    best_count = 10**9
    for emp in staff:
        cnt = (
            db.execute(
                select(func.count(HousekeepingTask.id)).where(
                    HousekeepingTask.assigned_to_id == emp.id,
                    HousekeepingTask.status.in_(["pending", "in_progress"]),
                )
            ).scalar_one()
            or 0
        )
        if cnt < best_count:
            best_count = cnt
            best_id = emp.id
    return best_id


DEFAULT_CHECKLIST = [
    {"item": "Strip used linen & replace with fresh sheets", "done": False},
    {"item": "Sanitize bathroom, mirror, shower & replenish toiletries", "done": False},
    {"item": "Vacuum/mop floor & dust all furniture surfaces", "done": False},
    {"item": "Check AC, TV, lights, Wi-Fi & minibar", "done": False},
    {"item": "Restock towels, kettle tray & water bottles", "done": False},
]


def perform_check_out(
    db: Session,
    reservation_id: str,
    late_check_out: bool = False,
    allow_balance_due: bool = False,
    notes: str = "",
    actor=None,
) -> dict:
    """Atomic checkout: close folio, generate GST invoice, set room dirty, auto-assign housekeeping, emit automation."""
    res = db.get(Reservation, reservation_id)
    if not res:
        raise HTTPException(status_code=404, detail="Reservation not found.")
    if res.status != "checked_in":
        raise HTTPException(status_code=400, detail=f"Only checked-in reservations can check out (current: {res.status}).")

    folio = db.execute(select(GuestFolio).where(GuestFolio.reservation_id == res.id)).scalar_one()
    hs = db.execute(select(HotelSettings)).scalars().first()

    if late_check_out:
        res.late_check_out = True
        fee = money(hs.late_checkout_hourly_rate if hs else Decimal("500.00"))
        gst = compute_gst(db, "service", fee)
        exists = db.execute(
            select(FolioCharge).where(FolioCharge.source_type == "late_checkout", FolioCharge.source_id == res.id)
        ).scalar_one_or_none()
        if not exists:
            db.add(
                FolioCharge(
                    folio_id=folio.id,
                    charge_type="late_checkout",
                    description="Late checkout charge",
                    amount=fee,
                    tax_amount=gst["total_tax"],
                    hsn_sac=gst["hsn_sac"],
                    source_type="late_checkout",
                    source_id=res.id,
                    posted_by_id=getattr(actor, "id", None),
                )
            )

    recalculate_folio(db, folio)
    if folio.balance_due > Decimal("0.00") and not allow_balance_due:
        raise HTTPException(
            status_code=400,
            detail=f"Guest folio still has balance due of ₹{folio.balance_due}. Collect payment or confirm settlement on credit.",
        )

    res.status = "checked_out"
    folio.status = "closed"
    folio.closed_at = datetime.now(timezone.utc)

    invoice = generate_folio_invoice(
        db,
        folio=folio,
        customer_name=res.guest.full_name,
        customer_phone=res.guest.phone,
        place_of_supply=res.guest.state or "Punjab",
    )

    co = CheckOut(
        reservation_id=res.id,
        checked_out_by_id=getattr(actor, "id", None),
        final_amount=invoice.grand_total,
        balance_remaining=folio.balance_due,
        notes=notes,
    )
    db.add(co)

    auto_assign = hs.auto_assign_housekeeping if hs else True
    created_tasks = []
    room_nums = []
    for rr in res.reservation_rooms:
        if rr.status == "active":
            rm = db.get(Room, rr.room_id)
            if rm:
                rm.status = "dirty"
                room_nums.append(rm.room_number)
                assignee = _pick_housekeeping_assignee(db) if auto_assign else None
                task = HousekeepingTask(
                    room_id=rm.id,
                    reservation_id=res.id,
                    task_type="checkout_clean",
                    priority="high",
                    status="pending",
                    assigned_to_id=assignee,
                    checklist=[dict(c) for c in DEFAULT_CHECKLIST],
                    notes=f"Auto-created on checkout of {res.reservation_number}",
                )
                db.add(task)
                db.flush()
                created_tasks.append(task.id)

    automation_results = emit_event(
        db,
        trigger_event="guest.checked_out",
        event_key=res.id,
        payload={
            "reservation_id": res.id,
            "reservation_number": res.reservation_number,
            "guest_name": res.guest.full_name,
            "rooms": ", ".join(room_nums),
            "invoice_number": invoice.invoice_number,
            "entity_type": "reservation",
            "entity_id": res.id,
        },
    )

    log_audit(
        db,
        "reservation.checked_out",
        "reservation",
        res.id,
        {"invoice_number": invoice.invoice_number, "balance_remaining": float(folio.balance_due), "hk_tasks": created_tasks},
        actor=actor,
    )
    ws_manager.broadcast_sync(
        "checkout.completed",
        {"reservation_id": res.id, "rooms": room_nums, "housekeeping_tasks": created_tasks},
        channel="global",
    )
    return {
        "reservation_id": res.id,
        "reservation_number": res.reservation_number,
        "invoice_id": invoice.id,
        "invoice_number": invoice.invoice_number,
        "grand_total": float(invoice.grand_total),
        "balance_due": float(folio.balance_due),
        "housekeeping_task_ids": created_tasks,
        "automation_results": automation_results,
    }
