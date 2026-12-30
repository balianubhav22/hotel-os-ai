from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.audit import log_audit
from app.database import get_db
from app.models import (
    Employee,
    HousekeepingTask,
    InventoryItem,
    MaintenanceAsset,
    MaintenanceTicket,
    PurchaseOrder,
    PurchaseOrderItem,
    Role,
    Room,
    StaffAttendance,
    StaffShift,
    StaffTask,
    StockMovement,
    Supplier,
)
from app.realtime import ws_manager
from app.security import hash_password, require_any_permission, require_permission
from app.services.automation import create_notification
from app.services.tax_billing import money, next_sequence_code

router = APIRouter(tags=["Housekeeping, Maintenance, Inventory & Staff"])


# ---------------------------------------------------------------------------
# Housekeeping
# ---------------------------------------------------------------------------
class HKCreatePayload(BaseModel):
    room_id: str
    task_type: str = "manual_clean"
    priority: str = "normal"
    notes: str = ""


class HKActionPayload(BaseModel):
    action: str  # start, complete, approve, reject
    checklist: Optional[list[dict]] = None
    notes: str = ""


@router.get("/housekeeping/tasks")
def list_hk_tasks(db: Session = Depends(get_db), user: Employee = Depends(require_permission("housekeeping.view"))):
    rows = db.execute(select(HousekeepingTask).order_by(HousekeepingTask.created_at.desc())).scalars().all()
    emp_names = {e.id: e.full_name for e in db.execute(select(Employee)).scalars().all()}
    return [
        {
            "id": t.id, "room_id": t.room_id, "room_number": t.room.room_number if t.room else "",
            "room_status": t.room.status if t.room else "",
            "task_type": t.task_type, "priority": t.priority, "status": t.status,
            "assigned_to_id": t.assigned_to_id,
            "assigned_to_name": emp_names.get(t.assigned_to_id, "Unassigned") if t.assigned_to_id else "Unassigned",
            "checklist": t.checklist, "inspection_passed": t.inspection_passed,
            "notes": t.notes, "created_at": t.created_at.isoformat(),
        }
        for t in rows
    ]


@router.post("/housekeeping/tasks")
def create_hk_task(payload: HKCreatePayload, db: Session = Depends(get_db), user: Employee = Depends(require_permission("housekeeping.operate"))):
    rm = db.get(Room, payload.room_id)
    if not rm:
        raise HTTPException(status_code=404, detail="Room not found.")
    t = HousekeepingTask(
        room_id=rm.id, task_type=payload.task_type, priority=payload.priority,
        checklist=[
            {"item": "Clean & disinfect bathroom", "done": False},
            {"item": "Change linen & restock towels", "done": False},
            {"item": "Sweep/mop floors & wipe surfaces", "done": False},
        ],
        notes=payload.notes,
    )
    rm.status = "dirty"
    db.add(t)
    db.commit()
    return {"id": t.id}


@router.post("/housekeeping/tasks/{task_id}/action")
def hk_task_action(
    task_id: str,
    payload: HKActionPayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("housekeeping.operate")),
):
    t = db.get(HousekeepingTask, task_id)
    if not t:
        raise HTTPException(status_code=404, detail="Housekeeping task not found.")
    rm = db.get(Room, t.room_id)
    if payload.checklist is not None:
        t.checklist = payload.checklist
    if payload.notes:
        t.notes = payload.notes

    if payload.action == "start":
        t.status = "in_progress"
        if not t.assigned_to_id:
            t.assigned_to_id = user.id
        if rm:
            rm.status = "cleaning"
    elif payload.action == "complete":
        t.status = "inspection"
    elif payload.action == "approve":
        t.status = "completed"
        t.inspection_passed = True
        t.inspected_by_id = user.id
        t.completed_at = datetime.now(timezone.utc)
        if rm:
            rm.status = "available"
            rm.last_cleaned_at = datetime.now(timezone.utc)
            create_notification(
                db,
                title=f"Room {rm.room_number} ready",
                message=f"Housekeeping inspection passed by {user.full_name}. Room is now available.",
                category="housekeeping",
                target_role="Receptionist",
                entity_type="room",
                entity_id=rm.id,
            )
    elif payload.action == "reject":
        t.status = "in_progress"
        t.inspection_passed = False
        if rm:
            rm.status = "cleaning"
    else:
        raise HTTPException(status_code=400, detail="Unknown action.")

    log_audit(db, f"housekeeping.{payload.action}", "housekeeping_task", t.id, {"room": rm.room_number if rm else ""}, actor=user)
    db.commit()
    ws_manager.broadcast_sync("room.updated", {"room_id": t.room_id, "status": rm.status if rm else ""}, channel="global")
    return {"id": t.id, "status": t.status, "room_status": rm.status if rm else ""}


# ---------------------------------------------------------------------------
# Maintenance
# ---------------------------------------------------------------------------
class MaintTicketPayload(BaseModel):
    title: str
    description: str = ""
    category: str = "general"
    room_id: Optional[str] = None
    priority: str = "medium"
    repair_cost: Decimal = Decimal("0.00")


@router.get("/maintenance/tickets")
def list_maint_tickets(db: Session = Depends(get_db), user: Employee = Depends(require_any_permission("maintenance.view", "maintenance.operate"))):
    rows = db.execute(select(MaintenanceTicket).order_by(MaintenanceTicket.created_at.desc())).scalars().all()
    rooms = {r.id: r.room_number for r in db.execute(select(Room)).scalars().all()}
    return [
        {
            "id": m.id, "ticket_number": m.ticket_number, "title": m.title,
            "description": m.description, "category": m.category,
            "room_number": rooms.get(m.room_id, "") if m.room_id else "Common Area",
            "priority": m.priority, "status": m.status, "repair_cost": float(m.repair_cost),
            "created_at": m.created_at.isoformat(),
        }
        for m in rows
    ]


@router.post("/maintenance/tickets")
def create_maint_ticket(
    payload: MaintTicketPayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("maintenance.operate")),
):
    mt = MaintenanceTicket(
        ticket_number=next_sequence_code(db, MaintenanceTicket, "ticket_number", "MNT"),
        title=payload.title, description=payload.description, category=payload.category,
        room_id=payload.room_id, priority=payload.priority, repair_cost=money(payload.repair_cost),
        reported_by_id=user.id,
    )
    db.add(mt)
    if payload.room_id and payload.priority in ("high", "urgent"):
        rm = db.get(Room, payload.room_id)
        if rm and rm.status != "occupied":
            rm.status = "maintenance"
    db.commit()
    return {"id": mt.id, "ticket_number": mt.ticket_number}


@router.patch("/maintenance/tickets/{ticket_id}")
def update_maint_ticket(
    ticket_id: str,
    status_val: str = Query(..., alias="status"),
    repair_cost: Decimal = Query(Decimal("0.00")),
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("maintenance.operate")),
):
    mt = db.get(MaintenanceTicket, ticket_id)
    if not mt:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    mt.status = status_val
    if repair_cost > 0:
        mt.repair_cost = money(repair_cost)
    if status_val in ("resolved", "closed"):
        mt.resolved_at = datetime.now(timezone.utc)
        if mt.room_id:
            rm = db.get(Room, mt.room_id)
            if rm and rm.status == "maintenance":
                rm.status = "available"
    db.commit()
    return {"id": mt.id, "status": mt.status}


@router.get("/maintenance/assets")
def list_assets(db: Session = Depends(get_db), user: Employee = Depends(require_permission("maintenance.view"))):
    rows = db.execute(select(MaintenanceAsset)).scalars().all()
    return [
        {
            "id": a.id, "name": a.name, "category": a.category, "location": a.location,
            "status": a.status, "next_service_due": str(a.next_service_due) if a.next_service_due else None,
        }
        for a in rows
    ]


# ---------------------------------------------------------------------------
# Inventory, Suppliers & Purchase Orders
# ---------------------------------------------------------------------------
class InventoryAdjustPayload(BaseModel):
    movement_type: str  # purchase_in, waste, adjustment
    quantity: Decimal
    notes: str = ""
    idempotency_key: Optional[str] = None


class SupplierPayload(BaseModel):
    name: str
    contact_person: str = ""
    phone: str = ""
    email: str = ""
    gstin: str = ""
    lead_time_days: int = 2
    category: str = "General"


class CreatePOPayload(BaseModel):
    supplier_id: str
    items: list[dict]  # [{item_id, quantity}]
    notes: str = ""


@router.get("/inventory/items")
def list_inventory_items(db: Session = Depends(get_db), user: Employee = Depends(require_permission("inventory.view"))):
    rows = db.execute(select(InventoryItem).order_by(InventoryItem.name.asc())).scalars().all()
    suppliers = {s.id: s for s in db.execute(select(Supplier)).scalars().all()}
    return [
        {
            "id": i.id, "sku": i.sku, "name": i.name, "location": i.location, "unit": i.unit,
            "current_stock": float(i.current_stock), "reorder_level": float(i.reorder_level),
            "reorder_quantity": float(i.reorder_quantity), "unit_cost": float(i.unit_cost),
            "low_stock": i.current_stock <= i.reorder_level,
            "supplier_id": i.supplier_id,
            "supplier_name": suppliers[i.supplier_id].name if i.supplier_id in suppliers else "",
            "lead_time_days": suppliers[i.supplier_id].lead_time_days if i.supplier_id in suppliers else 2,
        }
        for i in rows
    ]


@router.post("/inventory/items/{item_id}/adjust")
def adjust_inventory(
    item_id: str,
    payload: InventoryAdjustPayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("inventory.manage")),
):
    if payload.idempotency_key:
        if db.execute(select(StockMovement).where(StockMovement.idempotency_key == payload.idempotency_key)).scalar_one_or_none():
            return {"status": "duplicate_prevented"}
    item = db.get(InventoryItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Inventory item not found.")
    qty = Decimal(str(payload.quantity))
    delta = -abs(qty) if payload.movement_type == "waste" else qty
    item.current_stock = max(Decimal("0.000"), item.current_stock + delta)
    db.add(
        StockMovement(
            item_id=item.id, movement_type=payload.movement_type, quantity=delta,
            idempotency_key=payload.idempotency_key, notes=payload.notes, actor_id=user.id,
        )
    )
    log_audit(db, "inventory.adjusted", "inventory_item", item.id, {"delta": float(delta), "type": payload.movement_type}, actor=user)
    db.commit()
    return {"id": item.id, "current_stock": float(item.current_stock)}


@router.get("/suppliers")
def list_suppliers(db: Session = Depends(get_db), user: Employee = Depends(require_permission("inventory.view"))):
    rows = db.execute(select(Supplier).order_by(Supplier.name.asc())).scalars().all()
    return [
        {
            "id": s.id, "name": s.name, "contact_person": s.contact_person,
            "phone": s.phone, "email": s.email, "gstin": s.gstin,
            "lead_time_days": s.lead_time_days, "category": s.category,
        }
        for s in rows
    ]


@router.post("/suppliers")
def create_supplier(payload: SupplierPayload, db: Session = Depends(get_db), user: Employee = Depends(require_permission("inventory.manage"))):
    s = Supplier(**payload.model_dump())
    db.add(s)
    db.commit()
    return {"id": s.id, "name": s.name}


@router.get("/purchase-orders")
def list_pos(db: Session = Depends(get_db), user: Employee = Depends(require_permission("inventory.view"))):
    rows = db.execute(select(PurchaseOrder).order_by(PurchaseOrder.created_at.desc())).scalars().all()
    return [
        {
            "id": p.id, "po_number": p.po_number, "supplier_name": p.supplier.name if p.supplier else "",
            "status": p.status, "total_amount": float(p.total_amount), "notes": p.notes,
            "items": [{"item_name": i.item_name, "quantity": float(i.quantity), "line_total": float(i.line_total)} for i in p.items],
            "created_at": p.created_at.isoformat(),
        }
        for p in rows
    ]


@router.post("/purchase-orders")
def create_po(payload: CreatePOPayload, db: Session = Depends(get_db), user: Employee = Depends(require_permission("inventory.manage"))):
    sup = db.get(Supplier, payload.supplier_id)
    if not sup:
        raise HTTPException(status_code=404, detail="Supplier not found.")
    po = PurchaseOrder(
        po_number=next_sequence_code(db, PurchaseOrder, "po_number", "PO"),
        supplier_id=sup.id, status="pending_approval", notes=payload.notes, created_by_id=user.id,
    )
    db.add(po)
    db.flush()
    total = Decimal("0.00")
    for line in payload.items:
        it = db.get(InventoryItem, line["item_id"])
        if not it:
            continue
        qty = Decimal(str(line["quantity"]))
        lt = money(qty * it.unit_cost)
        total += lt
        db.add(PurchaseOrderItem(po_id=po.id, item_id=it.id, item_name=it.name, quantity=qty, unit_cost=it.unit_cost, line_total=lt))
    po.total_amount = money(total)
    db.commit()
    return {"id": po.id, "po_number": po.po_number, "total_amount": float(po.total_amount)}


@router.post("/purchase-orders/{po_id}/receive")
def receive_po(po_id: str, db: Session = Depends(get_db), user: Employee = Depends(require_permission("inventory.manage"))):
    po = db.get(PurchaseOrder, po_id)
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found.")
    if po.status == "received":
        return {"status": "already_received"}
    po.status = "received"
    po.approved_by_id = user.id
    po.received_at = datetime.now(timezone.utc)
    for line in po.items:
        it = db.get(InventoryItem, line.item_id)
        if it:
            it.current_stock += line.quantity
            db.add(
                StockMovement(
                    item_id=it.id, movement_type="goods_receipt", quantity=line.quantity,
                    reference_type="purchase_order", reference_id=po.id,
                    idempotency_key=f"po_rcpt:{po.id}:{it.id}", notes=f"Received {po.po_number}", actor_id=user.id,
                )
            )
    db.commit()
    return {"status": "received", "po_number": po.po_number}


# ---------------------------------------------------------------------------
# Staff, Roles, Attendance & Shifts
# ---------------------------------------------------------------------------
class InviteStaffPayload(BaseModel):
    full_name: str
    email: str
    username: str
    password: str = Field(min_length=6)
    phone: str = ""
    department: str = "Operations"
    role_name: str


@router.get("/staff/roles")
def list_roles(db: Session = Depends(get_db), user: Employee = Depends(require_any_permission("staff.view", "settings.manage"))):
    rows = db.execute(select(Role)).scalars().all()
    return [{"id": r.id, "name": r.name, "description": r.description, "permissions": [p.code for p in r.permissions]} for r in rows]


@router.get("/staff/employees")
def list_employees(db: Session = Depends(get_db), user: Employee = Depends(require_any_permission("staff.view", "staff.manage"))):
    rows = db.execute(select(Employee).options(joinedload(Employee.roles)).order_by(Employee.employee_code.asc())).unique().scalars().all()
    return [
        {
            "id": e.id, "employee_code": e.employee_code, "full_name": e.full_name,
            "email": e.email, "username": e.username, "phone": e.phone,
            "department": e.department, "shift_label": e.shift_label,
            "is_active": e.is_active, "roles": [r.name for r in e.roles],
            "last_login_at": e.last_login_at.isoformat() if e.last_login_at else None,
        }
        for e in rows
    ]


@router.post("/staff/employees")
def create_employee(
    payload: InviteStaffPayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("staff.manage")),
):
    if db.execute(select(Employee).where((Employee.username == payload.username) | (Employee.email == payload.email))).scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Username or email already exists.")
    role = db.execute(select(Role).where(Role.name == payload.role_name)).scalar_one_or_none()
    if not role:
        raise HTTPException(status_code=400, detail=f"Unknown role '{payload.role_name}'.")
    emp = Employee(
        employee_code=next_sequence_code(db, Employee, "employee_code", "EMP"),
        full_name=payload.full_name, email=payload.email.strip().lower(),
        username=payload.username.strip(), phone=payload.phone, department=payload.department,
        password_hash=hash_password(payload.password), is_active=True,
    )
    emp.roles = [role]
    db.add(emp)
    db.flush()
    log_audit(db, "staff.created", "employee", emp.id, {"username": emp.username, "role": role.name}, actor=user)
    db.commit()
    return {"id": emp.id, "employee_code": emp.employee_code}


@router.post("/staff/attendance/{employee_id}")
def mark_attendance(
    employee_id: str,
    status_val: str = Query("present", alias="status"),
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("staff.manage")),
):
    today = date.today()
    row = db.execute(select(StaffAttendance).where(StaffAttendance.employee_id == employee_id, StaffAttendance.attendance_date == today)).scalar_one_or_none()
    if not row:
        row = StaffAttendance(employee_id=employee_id, attendance_date=today, status=status_val, clock_in_at=datetime.now(timezone.utc))
        db.add(row)
    else:
        row.status = status_val
    db.commit()
    return {"status": row.status, "date": str(today)}
