from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    AuditLog,
    Employee,
    EventBooking,
    EventEnquiry,
    Expense,
    GuestFolio,
    HousekeepingTask,
    InventoryItem,
    MaintenanceTicket,
    Notification,
    Payment,
    Reservation,
    RestaurantOrder,
    Room,
)
from app.security import get_current_user, require_permission
from app.services.tax_billing import money

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/summary")
def dashboard_summary(
    period: str = Query("today", pattern="^(today|week|month)$"),
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("dashboard.view")),
):
    today = date.today()
    days = 1 if period == "today" else (7 if period == "week" else 30)
    start_date = today - timedelta(days=days - 1)
    start_dt = datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc)

    rooms = db.execute(select(Room).order_by(Room.room_number.asc())).scalars().all()
    status_counts = {
        "total": len(rooms),
        "available": 0,
        "reserved": 0,
        "occupied": 0,
        "cleaning": 0,
        "dirty": 0,
        "maintenance": 0,
        "out_of_service": 0,
    }
    for r in rooms:
        status_counts[r.status] = status_counts.get(r.status, 0) + 1

    arrivals_today = (
        db.execute(
            select(Reservation).where(
                Reservation.check_in_date == today,
                Reservation.status.in_(["confirmed", "hold", "checked_in"]),
            )
        )
        .scalars()
        .all()
    )
    departures_today = (
        db.execute(
            select(Reservation).where(
                Reservation.check_out_date == today,
                Reservation.status.in_(["checked_in", "checked_out"]),
            )
        )
        .scalars()
        .all()
    )

    rest_orders = (
        db.execute(
            select(RestaurantOrder).where(
                RestaurantOrder.created_at >= start_dt,
                RestaurantOrder.status != "cancelled",
            )
        )
        .scalars()
        .all()
    )
    rest_sales = sum((money(o.total_amount) for o in rest_orders), Decimal("0.00"))
    active_kds = (
        db.execute(
            select(func.count(RestaurantOrder.id)).where(
                RestaurantOrder.status.in_(["new", "accepted", "preparing", "ready"])
            )
        ).scalar_one()
        or 0
    )

    upcoming_events = (
        db.execute(
            select(EventBooking).where(
                EventBooking.event_date >= today, EventBooking.status != "cancelled"
            ).order_by(EventBooking.event_date.asc())
        )
        .scalars()
        .all()
    )
    banquet_enquiries_open = (
        db.execute(
            select(func.count(EventEnquiry.id)).where(EventEnquiry.status.in_(["new", "quoted", "negotiated"]))
        ).scalar_one()
        or 0
    )

    payments_in_period = db.execute(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.status == "verified", Payment.created_at >= start_dt
        )
    ).scalar_one()
    expenses_in_period = db.execute(
        select(func.coalesce(func.sum(Expense.amount), 0)).where(Expense.expense_date >= start_date)
    ).scalar_one()
    outstanding_folios = db.execute(
        select(func.coalesce(func.sum(GuestFolio.balance_due), 0)).where(GuestFolio.status == "open")
    ).scalar_one()
    pending_hk = (
        db.execute(
            select(func.count(HousekeepingTask.id)).where(
                HousekeepingTask.status.in_(["pending", "in_progress", "inspection"])
            )
        ).scalar_one()
        or 0
    )
    open_maint = (
        db.execute(
            select(func.count(MaintenanceTicket.id)).where(
                MaintenanceTicket.status.in_(["open", "assigned", "in_progress"])
            )
        ).scalar_one()
        or 0
    )
    low_stock_count = (
        db.execute(
            select(func.count(InventoryItem.id)).where(InventoryItem.current_stock <= InventoryItem.reorder_level)
        ).scalar_one()
        or 0
    )

    # Revenue series (last 7 days from actual verified DB records)
    chart_series = []
    for offset in range(6, -1, -1):
        d = today - timedelta(days=offset)
        d_start = datetime.combine(d, datetime.min.time(), tzinfo=timezone.utc)
        d_end = d_start + timedelta(days=1)
        pay_d = db.execute(
            select(func.coalesce(func.sum(Payment.amount), 0)).where(
                Payment.status == "verified", Payment.created_at >= d_start, Payment.created_at < d_end
            )
        ).scalar_one()
        rest_d = db.execute(
            select(func.coalesce(func.sum(RestaurantOrder.total_amount), 0)).where(
                RestaurantOrder.status != "cancelled",
                RestaurantOrder.created_at >= d_start,
                RestaurantOrder.created_at < d_end,
            )
        ).scalar_one()
        exp_d = db.execute(
            select(func.coalesce(func.sum(Expense.amount), 0)).where(Expense.expense_date == d)
        ).scalar_one()
        # Room occupancy snapshot via active reservations overlapping date d
        occ_d = (
            db.execute(
                select(func.count(Reservation.id)).where(
                    Reservation.status.in_(["confirmed", "checked_in", "checked_out"]),
                    Reservation.check_in_date <= d,
                    Reservation.check_out_date > d,
                )
            ).scalar_one()
            or 0
        )
        occ_pct = round(min(100.0, (occ_d / max(1, len(rooms))) * 100), 1)
        chart_series.append({
            "date": d.strftime("%d %b"),
            "revenue": float(money(pay_d)),
            "restaurant": float(money(rest_d)),
            "expenses": float(money(exp_d)),
            "occupancy": occ_pct,
        })

    recent_payments = (
        db.execute(select(Payment).order_by(Payment.created_at.desc()).limit(6)).scalars().all()
    )
    recent_audit = (
        db.execute(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(8)).scalars().all()
    )

    occupancy_pct = round((status_counts["occupied"] / max(1, status_counts["total"])) * 100, 1)
    banquet_rev = sum((money(b.grand_total) for b in upcoming_events), Decimal("0.00"))

    return {
        "period": period,
        "date_range": f"{start_date} to {today}",
        "rooms": status_counts,
        "room_grid": [
            {
                "id": r.id,
                "room_number": r.room_number,
                "floor": r.floor,
                "status": r.status,
                "room_type": r.room_type.name if r.room_type else "",
                "base_rate": float(r.base_rate),
            }
            for r in rooms
        ],
        "kpis": {
            "occupancy_pct": occupancy_pct,
            "arrivals_today": len(arrivals_today),
            "departures_today": len(departures_today),
            "restaurant_orders": len(rest_orders),
            "restaurant_sales": float(money(rest_sales)),
            "active_kds_orders": int(active_kds),
            "banquet_bookings": len(upcoming_events),
            "banquet_enquiries_open": int(banquet_enquiries_open),
            "banquet_pipeline_value": float(banquet_rev),
            "revenue_collected": float(money(payments_in_period)),
            "outstanding_payments": float(money(outstanding_folios)),
            "expenses": float(money(expenses_in_period)),
            "pending_housekeeping": int(pending_hk),
            "open_maintenance": int(open_maint),
            "low_stock_alerts": int(low_stock_count),
        },
        "arrivals_list": [
            {
                "id": r.id,
                "reservation_number": r.reservation_number,
                "guest_name": r.guest.full_name,
                "status": r.status,
                "rooms": [rr.room.room_number for rr in r.reservation_rooms if rr.room],
            }
            for r in arrivals_today
        ],
        "departures_list": [
            {
                "id": r.id,
                "reservation_number": r.reservation_number,
                "guest_name": r.guest.full_name,
                "status": r.status,
                "rooms": [rr.room.room_number for rr in r.reservation_rooms if rr.room],
            }
            for r in departures_today
        ],
        "upcoming_events": [
            {
                "id": e.id,
                "booking_number": e.booking_number,
                "client_name": e.client_name,
                "event_type": e.event_type,
                "event_date": str(e.event_date),
                "time_slot": e.time_slot,
                "guest_count": e.guest_count,
                "grand_total": float(e.grand_total),
            }
            for e in upcoming_events[:5]
        ],
        "chart_series": chart_series,
        "recent_transactions": [
            {
                "id": p.id,
                "payment_number": p.payment_number,
                "reference_type": p.reference_type,
                "method": p.method,
                "amount": float(p.amount),
                "status": p.status,
                "created_at": p.created_at.isoformat(),
            }
            for p in recent_payments
        ],
        "recent_activity": [
            {
                "id": a.id,
                "actor_name": a.actor_name,
                "action": a.action,
                "entity_type": a.entity_type,
                "created_at": a.created_at.isoformat(),
            }
            for a in recent_audit
        ],
        "ai_insights": [
            f"Occupancy is {occupancy_pct}% ({status_counts['occupied']} of {status_counts['total']} rooms occupied; {status_counts['dirty']} dirty awaiting turnover).",
            f"{low_stock_count} inventory item(s) are below reorder level — check Inventory to review suggested POs." if low_stock_count else "All tracked inventory items are above reorder thresholds.",
            f"₹{float(money(outstanding_folios)):,.0f} open across active guest folios; {len(upcoming_events)} upcoming banquet event(s) confirmed.",
        ],
    }


@router.get("/notifications")
def list_notifications(
    unread_only: bool = False,
    db: Session = Depends(get_db),
    user: Employee = Depends(get_current_user),
):
    q = select(Notification).order_by(Notification.created_at.desc()).limit(50)
    if unread_only:
        q = q.where(Notification.is_read.is_(False))
    rows = db.execute(q).scalars().all()
    return [
        {
            "id": n.id,
            "title": n.title,
            "message": n.message,
            "category": n.category,
            "severity": n.severity,
            "target_role": n.target_role,
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat(),
        }
        for n in rows
    ]


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    db: Session = Depends(get_db),
    user: Employee = Depends(get_current_user),
):
    n = db.get(Notification, notification_id)
    if n:
        n.is_read = True
        db.commit()
    return {"status": "ok"}


@router.post("/notifications/read-all")
def mark_all_notifications_read(
    db: Session = Depends(get_db),
    user: Employee = Depends(get_current_user),
):
    rows = db.execute(select(Notification).where(Notification.is_read.is_(False))).scalars().all()
    for n in rows:
        n.is_read = True
    db.commit()
    return {"updated": len(rows)}
