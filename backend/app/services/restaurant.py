from __future__ import annotations

from decimal import Decimal
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import log_audit
from app.models import (
    FolioCharge,
    GuestFolio,
    HotelSettings,
    InventoryItem,
    KitchenTicket,
    MenuItem,
    Recipe,
    Reservation,
    ReservationRoom,
    RestaurantOrder,
    RestaurantOrderItem,
    RestaurantTable,
    StockMovement,
)
from app.realtime import ws_manager
from app.services.automation import create_notification, emit_event
from app.services.tax_billing import compute_gst, money, next_sequence_code, recalculate_folio


def create_restaurant_order(
    db: Session,
    order_type: str,
    items_input: list[dict],
    table_id: Optional[str] = None,
    room_id: Optional[str] = None,
    guest_name: str = "Walk-in Guest",
    instructions: str = "",
    discount_amount: Decimal = Decimal("0.00"),
    source: str = "pos",
    post_to_room_folio: bool = False,
    idempotency_key: Optional[str] = None,
    actor=None,
) -> RestaurantOrder:
    if idempotency_key:
        existing = db.execute(
            select(RestaurantOrder).where(RestaurantOrder.idempotency_key == idempotency_key)
        ).scalar_one_or_none()
        if existing:
            return existing

    if not items_input:
        raise HTTPException(status_code=400, detail="Order must contain at least one item.")

    reservation_id: Optional[str] = None
    if order_type == "room_service" or post_to_room_folio:
        if not room_id:
            raise HTTPException(status_code=400, detail="Room service orders require a room.")
        active_rr = (
            db.execute(
                select(ReservationRoom)
                .join(Reservation, Reservation.id == ReservationRoom.reservation_id)
                .where(
                    ReservationRoom.room_id == room_id,
                    ReservationRoom.status == "active",
                    Reservation.status == "checked_in",
                )
            )
            .scalars()
            .first()
        )
        if active_rr:
            reservation_id = active_rr.reservation_id
            res = db.get(Reservation, reservation_id)
            if res and guest_name == "Walk-in Guest":
                guest_name = res.guest.full_name
        elif post_to_room_folio:
            raise HTTPException(status_code=400, detail="No active checked-in guest found for that room.")

    subtotal = Decimal("0.00")
    order_lines = []
    for line in items_input:
        menu_item = db.get(MenuItem, line["menu_item_id"])
        if not menu_item:
            raise HTTPException(status_code=404, detail=f"Menu item {line['menu_item_id']} not found.")
        if not menu_item.is_available:
            raise HTTPException(status_code=400, detail=f"'{menu_item.name}' is currently sold out.")
        qty = int(line.get("quantity", 1))
        if qty <= 0:
            raise HTTPException(status_code=400, detail="Item quantity must be greater than zero.")
        mods = line.get("modifiers_selected", []) or []
        mod_total = sum((money(m.get("price", 0)) for m in mods if isinstance(m, dict)), Decimal("0.00"))
        unit_price = money(menu_item.price + mod_total)
        line_total = money(unit_price * qty)
        subtotal += line_total
        order_lines.append((menu_item, qty, unit_price, mods, line_total, line.get("notes", "")))

    disc = money(discount_amount)
    taxable = max(Decimal("0.00"), money(subtotal - disc))
    gst = compute_gst(db, "restaurant", taxable)
    total_amount = money(taxable + gst["total_tax"])

    order = RestaurantOrder(
        order_number=next_sequence_code(db, RestaurantOrder, "order_number", "ORD"),
        order_type=order_type,
        table_id=table_id,
        room_id=room_id,
        reservation_id=reservation_id,
        guest_name=guest_name,
        status="new",
        payment_status="unpaid",
        subtotal=money(subtotal),
        discount_amount=disc,
        tax_amount=gst["total_tax"],
        total_amount=total_amount,
        instructions=instructions,
        source=source,
        idempotency_key=idempotency_key,
        created_by_id=getattr(actor, "id", None),
    )
    db.add(order)
    db.flush()

    for menu_item, qty, unit_price, mods, line_total, note in order_lines:
        db.add(
            RestaurantOrderItem(
                order_id=order.id,
                menu_item_id=menu_item.id,
                item_name=menu_item.name,
                quantity=qty,
                unit_price=unit_price,
                modifiers_selected=mods,
                line_total=line_total,
                notes=note,
            )
        )

    if table_id and order_type == "dine_in":
        tbl = db.get(RestaurantTable, table_id)
        if tbl:
            tbl.status = "occupied"

    # Kitchen ticket
    ticket = KitchenTicket(
        ticket_number=next_sequence_code(db, KitchenTicket, "ticket_number", "KOT"),
        order_id=order.id,
        status="new",
    )
    db.add(ticket)
    db.flush()

    # Optional automatic recipe inventory deduction (idempotent)
    hs = db.execute(select(HotelSettings)).scalars().first()
    if not hs or hs.auto_deduct_inventory:
        deduct_inventory_for_order(db, order, actor=actor)

    if post_to_room_folio:
        post_order_to_guest_folio(db, order, actor=actor)

    emit_event(
        db,
        trigger_event="restaurant.order_created",
        event_key=order.id,
        payload={
            "order_id": order.id,
            "order_number": order.order_number,
            "order_type": order.order_type,
            "total": float(order.total_amount),
            "entity_type": "restaurant_order",
            "entity_id": order.id,
        },
    )
    ws_manager.broadcast_sync(
        "kds.ticket_created",
        {
            "order_id": order.id,
            "order_number": order.order_number,
            "ticket_number": ticket.ticket_number,
            "order_type": order.order_type,
            "status": "new",
        },
        channel="kitchen",
    )
    log_audit(db, "restaurant.order_created", "restaurant_order", order.id, {"order_number": order.order_number, "total": float(total_amount)}, actor=actor)
    return order


def post_order_to_guest_folio(db: Session, order: RestaurantOrder, actor=None) -> FolioCharge:
    if order.posted_to_folio:
        existing = db.execute(
            select(FolioCharge).where(
                FolioCharge.source_type == "restaurant_order", FolioCharge.source_id == order.id
            )
        ).scalar_one_or_none()
        if existing:
            return existing
    if not order.reservation_id:
        raise HTTPException(status_code=400, detail="Order is not linked to an active room reservation.")
    folio = db.execute(
        select(GuestFolio).where(GuestFolio.reservation_id == order.reservation_id, GuestFolio.status == "open")
    ).scalar_one_or_none()
    if not folio:
        raise HTTPException(status_code=400, detail="Guest folio is closed or unavailable.")

    existing = db.execute(
        select(FolioCharge).where(
            FolioCharge.source_type == "restaurant_order", FolioCharge.source_id == order.id
        )
    ).scalar_one_or_none()
    if existing:
        order.posted_to_folio = True
        order.payment_status = "posted_to_folio"
        return existing

    charge = FolioCharge(
        folio_id=folio.id,
        charge_type="room_service" if order.order_type == "room_service" else "restaurant",
        description=f"Restaurant order {order.order_number} ({order.order_type.replace('_', ' ')})",
        amount=max(Decimal("0.00"), money(order.subtotal - order.discount_amount)),
        tax_amount=money(order.tax_amount),
        hsn_sac="996331",
        source_type="restaurant_order",
        source_id=order.id,
        posted_by_id=getattr(actor, "id", None),
    )
    db.add(charge)
    order.posted_to_folio = True
    order.payment_status = "posted_to_folio"
    db.flush()
    recalculate_folio(db, folio)
    log_audit(
        db,
        "folio.restaurant_charge_posted",
        "guest_folio",
        folio.id,
        {"order_number": order.order_number, "total": float(order.total_amount)},
        actor=actor,
    )
    return charge


def deduct_inventory_for_order(db: Session, order: RestaurantOrder, actor=None) -> list[dict]:
    """Idempotent recipe-based stock deduction; fires low-stock alerts automatically."""
    if order.inventory_deducted:
        return []
    deductions = []
    for line in order.items:
        recipe = db.execute(
            select(Recipe).where(Recipe.menu_item_id == line.menu_item_id)
        ).scalar_one_or_none()
        if not recipe:
            continue
        for ing in recipe.ingredients:
            idem_key = f"recipe:{order.id}:{line.id}:{ing.inventory_item_id}"
            already = db.execute(
                select(StockMovement).where(StockMovement.idempotency_key == idem_key)
            ).scalar_one_or_none()
            if already:
                continue
            inv_item = db.get(InventoryItem, ing.inventory_item_id)
            if not inv_item:
                continue
            used_qty = (Decimal(str(ing.quantity_per_serving)) * Decimal(line.quantity))
            inv_item.current_stock = max(Decimal("0.000"), inv_item.current_stock - used_qty)
            db.add(
                StockMovement(
                    item_id=inv_item.id,
                    movement_type="recipe_deduct",
                    quantity=-used_qty,
                    reference_type="restaurant_order",
                    reference_id=order.id,
                    idempotency_key=idem_key,
                    notes=f"Auto-deducted for {order.order_number} ({line.item_name} x{line.quantity})",
                    actor_id=getattr(actor, "id", None),
                )
            )
            deductions.append({"item": inv_item.name, "deducted": float(used_qty), "remaining": float(inv_item.current_stock)})

            if inv_item.current_stock <= inv_item.reorder_level:
                create_notification(
                    db,
                    title=f"Low stock: {inv_item.name}",
                    message=f"Remaining stock is {inv_item.current_stock} {inv_item.unit} (reorder level: {inv_item.reorder_level}).",
                    category="inventory",
                    severity="warning",
                    target_role="General Manager",
                    entity_type="inventory_item",
                    entity_id=inv_item.id,
                )
                emit_event(
                    db,
                    trigger_event="inventory.low_stock",
                    event_key=f"{inv_item.id}:{order.id}",
                    payload={
                        "item_id": inv_item.id,
                        "item_name": inv_item.name,
                        "current_stock": float(inv_item.current_stock),
                        "reorder_level": float(inv_item.reorder_level),
                        "entity_type": "inventory_item",
                        "entity_id": inv_item.id,
                    },
                )
    order.inventory_deducted = True
    db.flush()
    return deductions
