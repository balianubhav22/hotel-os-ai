from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import log_audit
from app.database import get_db
from app.models import (
    Employee,
    KitchenTicket,
    MenuCategory,
    MenuItem,
    Payment,
    RestaurantOrder,
    RestaurantSettings,
    RestaurantTable,
)
from app.realtime import ws_manager
from app.security import require_any_permission, require_permission
from app.services.restaurant import create_restaurant_order, post_order_to_guest_folio
from app.services.tax_billing import money, next_sequence_code

router = APIRouter(prefix="/restaurant", tags=["Restaurant POS & KDS"])


class TablePayload(BaseModel):
    table_number: str
    section: str = "Main Hall"
    capacity: int = 4


class MenuItemPayload(BaseModel):
    category_id: str
    name: str
    name_hi: str = ""
    name_pa: str = ""
    description: str = ""
    price: Decimal
    is_veg: bool = True
    prep_time_minutes: int = 15
    is_available: bool = True


class OrderItemInput(BaseModel):
    menu_item_id: str
    quantity: int = 1
    modifiers_selected: list[dict] = []
    notes: str = ""


class CreateOrderPayload(BaseModel):
    order_type: str  # dine_in, takeaway, delivery, room_service
    table_id: Optional[str] = None
    room_id: Optional[str] = None
    guest_name: str = "Walk-in Guest"
    items: list[OrderItemInput]
    instructions: str = ""
    discount_amount: Decimal = Decimal("0.00")
    post_to_room_folio: bool = False
    idempotency_key: Optional[str] = None


class OrderStatusPayload(BaseModel):
    status: str


class OrderPaymentPayload(BaseModel):
    method: str = "upi"
    external_ref: str = ""


def _serialize_order(o: RestaurantOrder, db: Session) -> dict:
    kt = db.execute(select(KitchenTicket).where(KitchenTicket.order_id == o.id)).scalar_one_or_none()
    return {
        "id": o.id,
        "order_number": o.order_number,
        "ticket_number": kt.ticket_number if kt else "",
        "order_type": o.order_type,
        "table_id": o.table_id,
        "table_number": o.table.table_number if o.table else "",
        "room_id": o.room_id,
        "room_number": o.room.room_number if o.room else "",
        "reservation_id": o.reservation_id,
        "guest_name": o.guest_name,
        "status": o.status,
        "payment_status": o.payment_status,
        "subtotal": float(o.subtotal),
        "discount_amount": float(o.discount_amount),
        "tax_amount": float(o.tax_amount),
        "total_amount": float(o.total_amount),
        "instructions": o.instructions,
        "source": o.source,
        "posted_to_folio": o.posted_to_folio,
        "inventory_deducted": o.inventory_deducted,
        "created_at": o.created_at.isoformat(),
        "items": [
            {
                "id": it.id,
                "menu_item_id": it.menu_item_id,
                "item_name": it.item_name,
                "quantity": it.quantity,
                "unit_price": float(it.unit_price),
                "line_total": float(it.line_total),
                "notes": it.notes,
            }
            for it in o.items
        ],
    }


@router.get("/settings")
def get_rest_settings(db: Session = Depends(get_db)):
    rs = db.execute(select(RestaurantSettings)).scalars().first()
    if not rs:
        return {"name": "Saffron Courtyard", "open_time": "07:00", "close_time": "23:00"}
    return {
        "id": rs.id, "name": rs.name, "cuisine": rs.cuisine,
        "open_time": rs.open_time, "close_time": rs.close_time,
        "room_service_enabled": rs.room_service_enabled,
        "takeaway_enabled": rs.takeaway_enabled,
        "delivery_enabled": rs.delivery_enabled,
        "fssai_number": rs.fssai_number,
    }


@router.get("/tables")
def list_tables(db: Session = Depends(get_db)):
    rows = db.execute(select(RestaurantTable).order_by(RestaurantTable.table_number.asc())).scalars().all()
    return [{"id": t.id, "table_number": t.table_number, "section": t.section, "capacity": t.capacity, "status": t.status} for t in rows]


@router.post("/tables")
def create_table(
    payload: TablePayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("menu.manage")),
):
    if db.execute(select(RestaurantTable).where(RestaurantTable.table_number == payload.table_number)).scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Table number already exists.")
    t = RestaurantTable(**payload.model_dump())
    db.add(t)
    db.commit()
    return {"id": t.id, "table_number": t.table_number}


@router.patch("/tables/{table_id}/status")
def update_table_status(
    table_id: str,
    status_val: str = Query(..., alias="status"),
    db: Session = Depends(get_db),
    user: Employee = Depends(require_any_permission("pos.operate", "menu.manage")),
):
    t = db.get(RestaurantTable, table_id)
    if not t:
        raise HTTPException(status_code=404, detail="Table not found.")
    t.status = status_val
    db.commit()
    return {"id": t.id, "status": t.status}


@router.get("/categories")
def list_categories(db: Session = Depends(get_db)):
    rows = db.execute(select(MenuCategory).order_by(MenuCategory.sort_order.asc())).scalars().all()
    return [{"id": c.id, "name": c.name, "name_hi": c.name_hi, "name_pa": c.name_pa, "sort_order": c.sort_order} for c in rows]


@router.get("/menu")
def list_menu(
    category_id: Optional[str] = None,
    veg_only: bool = False,
    db: Session = Depends(get_db),
):
    q = select(MenuItem).order_by(MenuItem.name.asc())
    if category_id:
        q = q.where(MenuItem.category_id == category_id)
    if veg_only:
        q = q.where(MenuItem.is_veg.is_(True))
    rows = db.execute(q).scalars().all()
    return [
        {
            "id": i.id, "category_id": i.category_id,
            "category_name": i.category.name if i.category else "",
            "name": i.name, "name_hi": i.name_hi, "name_pa": i.name_pa,
            "description": i.description, "price": float(i.price),
            "is_veg": i.is_veg, "prep_time_minutes": i.prep_time_minutes,
            "is_available": i.is_available, "hsn_sac": i.hsn_sac,
        }
        for i in rows
    ]


@router.post("/menu")
def create_menu_item(
    payload: MenuItemPayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("menu.manage")),
):
    mi = MenuItem(**payload.model_dump())
    db.add(mi)
    db.flush()
    log_audit(db, "menu.item_created", "menu_item", mi.id, {"name": mi.name, "price": float(mi.price)}, actor=user)
    db.commit()
    return {"id": mi.id, "name": mi.name}


@router.patch("/menu/{item_id}/toggle")
def toggle_menu_availability(
    item_id: str,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_any_permission("menu.manage", "kds.operate")),
):
    mi = db.get(MenuItem, item_id)
    if not mi:
        raise HTTPException(status_code=404, detail="Menu item not found.")
    mi.is_available = not mi.is_available
    db.commit()
    return {"id": mi.id, "is_available": mi.is_available}


@router.get("/orders")
def list_orders(
    status: Optional[str] = None,
    kds_active: bool = False,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_any_permission("pos.operate", "kds.operate")),
):
    q = select(RestaurantOrder).order_by(RestaurantOrder.created_at.desc())
    if kds_active:
        q = q.where(RestaurantOrder.status.in_(["new", "accepted", "preparing", "ready"]))
    elif status:
        q = q.where(RestaurantOrder.status == status)
    rows = db.execute(q.limit(100)).scalars().all()
    return [_serialize_order(o, db) for o in rows]


@router.post("/orders")
def create_order(
    payload: CreateOrderPayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("pos.operate")),
):
    order = create_restaurant_order(
        db=db,
        order_type=payload.order_type,
        items_input=[i.model_dump() for i in payload.items],
        table_id=payload.table_id,
        room_id=payload.room_id,
        guest_name=payload.guest_name,
        instructions=payload.instructions,
        discount_amount=payload.discount_amount,
        source="pos",
        post_to_room_folio=payload.post_to_room_folio,
        idempotency_key=payload.idempotency_key,
        actor=user,
    )
    db.commit()
    db.refresh(order)
    return _serialize_order(order, db)


@router.patch("/orders/{order_id}/status")
def update_order_status(
    order_id: str,
    payload: OrderStatusPayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_any_permission("pos.operate", "kds.operate")),
):
    allowed = {"new", "accepted", "preparing", "ready", "served", "completed", "cancelled"}
    if payload.status not in allowed:
        raise HTTPException(status_code=400, detail=f"Invalid order status. Allowed: {sorted(allowed)}")
    order = db.get(RestaurantOrder, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found.")
    order.status = payload.status
    kt = db.execute(select(KitchenTicket).where(KitchenTicket.order_id == order.id)).scalar_one_or_none()
    if kt:
        kt.status = payload.status
        if payload.status == "preparing" and not kt.started_at:
            kt.started_at = datetime.now(timezone.utc)
        if payload.status == "ready" and not kt.ready_at:
            kt.ready_at = datetime.now(timezone.utc)
    if payload.status in ("completed", "cancelled") and order.table_id:
        t = db.get(RestaurantTable, order.table_id)
        if t:
            t.status = "available"
    db.commit()
    ws_manager.broadcast_sync(
        "kds.ticket_updated",
        {"order_id": order.id, "order_number": order.order_number, "status": order.status},
        channel="kitchen",
    )
    return _serialize_order(order, db)


@router.post("/orders/{order_id}/post-to-folio")
def post_order_folio(
    order_id: str,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("pos.operate")),
):
    order = db.get(RestaurantOrder, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found.")
    ch = post_order_to_guest_folio(db, order, actor=user)
    db.commit()
    return {"status": "posted_to_folio", "folio_charge_id": ch.id, "order_number": order.order_number}


@router.post("/orders/{order_id}/pay")
def settle_order_payment(
    order_id: str,
    payload: OrderPaymentPayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("pos.operate")),
):
    order = db.get(RestaurantOrder, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found.")
    if order.payment_status == "paid":
        return {"status": "already_paid", "order_number": order.order_number}
    if order.posted_to_folio:
        raise HTTPException(status_code=400, detail="Order is already posted to the guest room folio. Collect payment via Reception folio.")
    pay = Payment(
        payment_number=next_sequence_code(db, Payment, "payment_number", "PAY"),
        reference_type="restaurant_order",
        reference_id=order.id,
        amount=money(order.total_amount),
        method=payload.method,
        status="verified",
        external_ref=payload.external_ref,
        idempotency_key=f"ord_pay:{order.id}",
        notes=f"Restaurant bill {order.order_number}",
        received_by_id=user.id,
    )
    db.add(pay)
    order.payment_status = "paid"
    order.status = "completed"
    if order.table_id:
        t = db.get(RestaurantTable, order.table_id)
        if t:
            t.status = "available"
    log_audit(db, "restaurant.order_paid", "restaurant_order", order.id, {"amount": float(order.total_amount), "method": payload.method}, actor=user)
    db.commit()
    return {"status": "paid", "payment_number": pay.payment_number}
