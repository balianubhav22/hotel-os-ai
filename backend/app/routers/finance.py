from __future__ import annotations

import csv
import io
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit import log_audit
from app.config import settings
from app.database import get_db
from app.models import (
    DailySettlement,
    Employee,
    EventBooking,
    Expense,
    GuestFolio,
    HotelProfile,
    Invoice,
    Payment,
    PaymentGatewayTransaction,
    Refund,
    RestaurantOrder,
    RestaurantOrderItem,
    Room,
)
from app.security import require_permission, verify_hmac_sha256
from app.services.integrations import get_integration_secret_map
from app.services.tax_billing import money, next_sequence_code, verify_razorpay_payment_signature

router = APIRouter(tags=["Finance, GST, Payments & Reports"])


class ExpensePayload(BaseModel):
    category: str
    vendor: str = ""
    description: str
    amount: Decimal
    tax_amount: Decimal = Decimal("0.00")
    payment_method: str = "bank_transfer"
    expense_date: Optional[date] = None


class RefundPayload(BaseModel):
    payment_id: str
    amount: Decimal
    reason: str


class SettlementPayload(BaseModel):
    opening_cash: Decimal = Decimal("0.00")
    closing_cash_counted: Decimal
    notes: str = ""


class RazorpayOrderPayload(BaseModel):
    reference_type: str
    reference_id: str
    amount: Decimal


class RazorpayVerifyPayload(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


@router.get("/finance/invoices")
def list_invoices(db: Session = Depends(get_db), user: Employee = Depends(require_permission("finance.view"))):
    rows = db.execute(select(Invoice).order_by(Invoice.created_at.desc())).scalars().all()
    return [
        {
            "id": i.id, "invoice_number": i.invoice_number, "invoice_type": i.invoice_type,
            "customer_name": i.customer_name, "customer_gstin": i.customer_gstin,
            "subtotal": float(i.subtotal), "discount_amount": float(i.discount_amount),
            "cgst_amount": float(i.cgst_amount), "sgst_amount": float(i.sgst_amount),
            "igst_amount": float(i.igst_amount), "total_tax": float(i.total_tax),
            "grand_total": float(i.grand_total), "paid_amount": float(i.paid_amount),
            "balance_due": float(i.balance_due), "status": i.status,
            "created_at": i.created_at.isoformat(),
        }
        for i in rows
    ]


@router.get("/finance/invoices/{invoice_id}/print", response_class=HTMLResponse)
def print_gst_invoice(invoice_id: str, db: Session = Depends(get_db)):
    inv = db.get(Invoice, invoice_id)
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    prof = db.execute(select(HotelProfile)).scalars().first()
    items_html = "".join(
        f"<tr><td>{it.description}</td><td>{it.hsn_sac}</td><td>₹{float(it.taxable_amount):,.2f}</td>"
        f"<td>₹{float(it.cgst_amount + it.sgst_amount + it.igst_amount):,.2f}</td><td>₹{float(it.line_total):,.2f}</td></tr>"
        for it in inv.items
    )
    html = f"""<!doctype html><html><head><meta charset='utf-8'><title>Tax Invoice {inv.invoice_number}</title>
    <style>body{{font-family:system-ui,sans-serif;max-width:780px;margin:28px auto;padding:24px;border:1px solid #d1d5db;border-radius:8px;color:#172030}}
    table{{width:100%;border-collapse:collapse;margin:16px 0}}th,td{{padding:8px;border-bottom:1px solid #e5e7eb;text-align:left}}th:nth-child(n+3),td:nth-child(n+3){{text-align:right}}
    .btn{{background:#121a26;color:#fff;border:0;padding:8px 14px;border-radius:6px;cursor:pointer}}@media print{{.btn{{display:none}}}}</style></head>
    <body><button class='btn' onclick='window.print()' style='float:right'>Print Tax Invoice</button>
    <h2>{prof.name if prof else 'HOTEL OS AI'} — TAX INVOICE</h2>
    <p>{prof.address_line1 if prof else ''}, {prof.city if prof else ''}, {prof.state if prof else ''} · GSTIN: {prof.gstin if prof else ''}</p>
    <hr/><p><strong>Invoice #:</strong> {inv.invoice_number} · <strong>Guest:</strong> {inv.customer_name} · <strong>Place of Supply:</strong> {inv.place_of_supply}</p>
    <table><thead><tr><th>Description</th><th>HSN/SAC</th><th>Taxable</th><th>GST</th><th>Total</th></tr></thead><tbody>{items_html}</tbody></table>
    <p style='text-align:right'>CGST: ₹{float(inv.cgst_amount):,.2f} | SGST: ₹{float(inv.sgst_amount):,.2f} | IGST: ₹{float(inv.igst_amount):,.2f}<br>
    <strong>Grand Total: ₹{float(inv.grand_total):,.2f}</strong><br>Paid: ₹{float(inv.paid_amount):,.2f} | Balance: ₹{float(inv.balance_due):,.2f}</p></body></html>"""
    return HTMLResponse(content=html)


@router.get("/finance/payments")
def list_payments(db: Session = Depends(get_db), user: Employee = Depends(require_permission("finance.view"))):
    rows = db.execute(select(Payment).order_by(Payment.created_at.desc()).limit(200)).scalars().all()
    return [
        {
            "id": p.id, "payment_number": p.payment_number, "reference_type": p.reference_type,
            "reference_id": p.reference_id, "amount": float(p.amount), "method": p.method,
            "status": p.status, "external_ref": p.external_ref, "notes": p.notes,
            "created_at": p.created_at.isoformat(),
        }
        for p in rows
    ]


@router.post("/finance/refunds")
def process_refund(
    payload: RefundPayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("finance.manage")),
):
    pay = db.get(Payment, payload.payment_id)
    if not pay:
        raise HTTPException(status_code=404, detail="Payment not found.")
    if money(payload.amount) <= Decimal("0.00") or money(payload.amount) > money(pay.amount):
        raise HTTPException(status_code=400, detail="Refund amount must be positive and cannot exceed original payment.")
    ref = Refund(payment_id=pay.id, amount=money(payload.amount), reason=payload.reason, approved_by_id=user.id)
    pay.status = "refunded" if money(payload.amount) == money(pay.amount) else pay.status
    db.add(ref)
    log_audit(db, "finance.refund_processed", "payment", pay.id, {"amount": float(payload.amount), "reason": payload.reason}, actor=user)
    db.commit()
    return {"id": ref.id, "status": "processed"}


@router.get("/finance/expenses")
def list_expenses(db: Session = Depends(get_db), user: Employee = Depends(require_permission("finance.view"))):
    rows = db.execute(select(Expense).order_by(Expense.expense_date.desc())).scalars().all()
    return [
        {
            "id": e.id, "category": e.category, "vendor": e.vendor, "description": e.description,
            "amount": float(e.amount), "tax_amount": float(e.tax_amount),
            "payment_method": e.payment_method, "expense_date": str(e.expense_date),
        }
        for e in rows
    ]


@router.post("/finance/expenses")
def create_expense(
    payload: ExpensePayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("finance.manage")),
):
    exp = Expense(
        category=payload.category, vendor=payload.vendor, description=payload.description,
        amount=money(payload.amount), tax_amount=money(payload.tax_amount),
        payment_method=payload.payment_method, expense_date=payload.expense_date or date.today(),
        recorded_by_id=user.id,
    )
    db.add(exp)
    db.flush()
    log_audit(db, "finance.expense_recorded", "expense", exp.id, {"category": exp.category, "amount": float(exp.amount)}, actor=user)
    db.commit()
    return {"id": exp.id}


@router.post("/finance/settlement")
def close_daily_settlement(
    payload: SettlementPayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("finance.manage")),
):
    today = date.today()
    d_start = datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc)
    pays = db.execute(select(Payment).where(Payment.status == "verified", Payment.created_at >= d_start)).scalars().all()
    buckets = {"cash": Decimal("0"), "upi": Decimal("0"), "card": Decimal("0"), "razorpay": Decimal("0")}
    for p in pays:
        if p.method in buckets:
            buckets[p.method] += money(p.amount)
    expected_cash = money(payload.opening_cash + buckets["cash"])
    variance = money(payload.closing_cash_counted - expected_cash)
    row = db.execute(select(DailySettlement).where(DailySettlement.settlement_date == today)).scalar_one_or_none()
    if not row:
        row = DailySettlement(settlement_date=today)
        db.add(row)
    row.opening_cash = money(payload.opening_cash)
    row.cash_collected = buckets["cash"]
    row.upi_collected = buckets["upi"]
    row.card_collected = buckets["card"]
    row.razorpay_collected = buckets["razorpay"]
    row.closing_cash_counted = money(payload.closing_cash_counted)
    row.variance = variance
    row.notes = payload.notes
    row.closed_by_id = user.id
    db.commit()
    return {"date": str(today), "expected_cash": float(expected_cash), "variance": float(variance)}


# ---------------------------------------------------------------------------
# Razorpay server-side order & HMAC verification (NEVER trusts frontend success!)
# ---------------------------------------------------------------------------
@router.post("/payments/razorpay/create-order")
def create_razorpay_order(
    payload: RazorpayOrderPayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("finance.view")),
):
    secrets_map = get_integration_secret_map(db, "razorpay")
    key_id = secrets_map.get("key_id") or settings.RAZORPAY_KEY_ID
    gateway_order_id = f"order_local_{uuid4().hex[:14]}"
    tx = PaymentGatewayTransaction(
        provider="razorpay",
        gateway_order_id=gateway_order_id,
        reference_type=payload.reference_type,
        reference_id=payload.reference_id,
        amount=money(payload.amount),
        status="created",
    )
    db.add(tx)
    db.commit()
    return {
        "gateway_order_id": gateway_order_id,
        "amount_paise": int(money(payload.amount) * 100),
        "currency": "INR",
        "mode": "live" if key_id else "test_adapter",
        "note": "Configure Razorpay Key ID & Secret in Settings → Integrations for live checkout.",
    }


@router.post("/payments/razorpay/verify")
def verify_razorpay_payment(payload: RazorpayVerifyPayload, db: Session = Depends(get_db)):
    """Strictly verifies HMAC-SHA256 signature on the server before marking any payment verified."""
    secrets_map = get_integration_secret_map(db, "razorpay")
    key_secret = secrets_map.get("key_secret") or settings.RAZORPAY_KEY_SECRET
    if not key_secret:
        raise HTTPException(
            status_code=400,
            detail="Razorpay key_secret is not configured on the server; refusing unverified payment confirmation.",
        )
    if not verify_razorpay_payment_signature(
        payload.razorpay_order_id, payload.razorpay_payment_id, payload.razorpay_signature, key_secret
    ):
        raise HTTPException(status_code=400, detail="Invalid Razorpay signature. Payment rejected.")
    tx = db.execute(
        select(PaymentGatewayTransaction).where(
            PaymentGatewayTransaction.gateway_order_id == payload.razorpay_order_id
        )
    ).scalar_one_or_none()
    if not tx:
        raise HTTPException(status_code=404, detail="Gateway order not found.")
    if tx.status == "verified":
        return {"status": "already_verified"}
    tx.gateway_payment_id = payload.razorpay_payment_id
    tx.signature_verified = True
    tx.status = "verified"
    db.add(
        Payment(
            payment_number=next_sequence_code(db, Payment, "payment_number", "PAY"),
            reference_type=tx.reference_type,
            reference_id=tx.reference_id,
            amount=tx.amount,
            method="razorpay",
            status="verified",
            external_ref=payload.razorpay_payment_id,
            idempotency_key=f"rzp:{payload.razorpay_payment_id}",
        )
    )
    db.commit()
    return {"status": "verified", "gateway_payment_id": payload.razorpay_payment_id}


@router.post("/webhooks/razorpay")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: str = Header("", alias="X-Razorpay-Signature"),
    db: Session = Depends(get_db),
):
    body = await request.body()
    secrets_map = get_integration_secret_map(db, "razorpay")
    webhook_secret = secrets_map.get("webhook_secret") or settings.RAZORPAY_WEBHOOK_SECRET
    if not webhook_secret or not verify_hmac_sha256(body, x_razorpay_signature, webhook_secret):
        raise HTTPException(status_code=401, detail="Invalid or missing Razorpay webhook signature.")
    return {"status": "accepted"}


# ---------------------------------------------------------------------------
# Reports & CSV Export
# ---------------------------------------------------------------------------
@router.get("/reports/overview")
def reports_overview(
    days: int = 30,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("reports.view")),
):
    start_date = date.today() - timedelta(days=days - 1)
    start_dt = datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc)
    total_rooms = db.execute(select(func.count(Room.id))).scalar_one() or 1
    occ_rooms = db.execute(select(func.count(Room.id)).where(Room.status == "occupied")).scalar_one() or 0
    rev = db.execute(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.status == "verified", Payment.created_at >= start_dt)
    ).scalar_one()
    rest_sales = db.execute(
        select(func.coalesce(func.sum(RestaurantOrder.total_amount), 0)).where(RestaurantOrder.status != "cancelled", RestaurantOrder.created_at >= start_dt)
    ).scalar_one()
    rest_count = db.execute(
        select(func.count(RestaurantOrder.id)).where(RestaurantOrder.status != "cancelled", RestaurantOrder.created_at >= start_dt)
    ).scalar_one() or 0
    banquet_rev = db.execute(
        select(func.coalesce(func.sum(EventBooking.grand_total), 0)).where(EventBooking.status != "cancelled")
    ).scalar_one()
    exp_sum = db.execute(
        select(func.coalesce(func.sum(Expense.amount), 0)).where(Expense.expense_date >= start_date)
    ).scalar_one()
    top_items = db.execute(
        select(RestaurantOrderItem.item_name, func.sum(RestaurantOrderItem.quantity), func.sum(RestaurantOrderItem.line_total))
        .group_by(RestaurantOrderItem.item_name)
        .order_by(func.sum(RestaurantOrderItem.quantity).desc())
        .limit(10)
    ).all()
    gst_summary = db.execute(
        select(
            func.coalesce(func.sum(Invoice.cgst_amount), 0),
            func.coalesce(func.sum(Invoice.sgst_amount), 0),
            func.coalesce(func.sum(Invoice.igst_amount), 0),
        )
    ).one()

    adr = money(money(rev) / Decimal(max(1, occ_rooms * days))) if occ_rooms else Decimal("0.00")
    revpar = money(money(rev) / Decimal(total_rooms * max(1, days)))
    return {
        "date_range": f"{start_date} to {date.today()}",
        "hotel": {
            "total_rooms": int(total_rooms),
            "occupied_rooms": int(occ_rooms),
            "occupancy_pct": round((occ_rooms / total_rooms) * 100, 1),
            "adr": float(adr),
            "revpar": float(revpar),
        },
        "restaurant": {
            "total_sales": float(money(rest_sales)),
            "order_count": int(rest_count),
            "avg_order_value": float(money(money(rest_sales) / Decimal(max(1, rest_count)))),
            "top_items": [{"name": r[0], "qty": int(r[1]), "revenue": float(money(r[2]))} for r in top_items],
        },
        "banquet": {"confirmed_revenue": float(money(banquet_rev))},
        "finance": {
            "collected_revenue": float(money(rev)),
            "expenses": float(money(exp_sum)),
            "net_cashflow": float(money(money(rev) - money(exp_sum))),
            "cgst_collected": float(money(gst_summary[0])),
            "sgst_collected": float(money(gst_summary[1])),
            "igst_collected": float(money(gst_summary[2])),
        },
    }


@router.get("/reports/export-payments-csv")
def export_payments_csv(db: Session = Depends(get_db), user: Employee = Depends(require_permission("reports.view"))):
    rows = db.execute(select(Payment).order_by(Payment.created_at.desc())).scalars().all()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Payment Number", "Reference Type", "Method", "Amount (INR)", "Status", "Created At"])
    for p in rows:
        w.writerow([p.payment_number, p.reference_type, p.method, float(p.amount), p.status, p.created_at.isoformat()])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=hotel_os_payments.csv"},
    )
