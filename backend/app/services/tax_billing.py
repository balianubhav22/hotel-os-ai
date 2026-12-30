from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    FolioCharge,
    GuestFolio,
    HotelProfile,
    HotelSettings,
    Invoice,
    InvoiceItem,
    Payment,
    TaxConfiguration,
)

TWO_PLACES = Decimal("0.01")


def money(val: Decimal | float | int | str) -> Decimal:
    return Decimal(str(val)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def compute_gst(
    db: Session,
    applies_to: str,
    taxable_amount: Decimal,
    unit_rate_for_slab: Optional[Decimal] = None,
    is_interstate: bool = False,
) -> dict:
    """Compute GST purely from TaxConfiguration rows — zero hardcoded rates."""
    amt = money(taxable_amount)
    check_rate = money(unit_rate_for_slab if unit_rate_for_slab is not None else amt)
    configs = (
        db.execute(
            select(TaxConfiguration)
            .where(
                TaxConfiguration.applies_to == applies_to,
                TaxConfiguration.is_active.is_(True),
            )
            .order_by(TaxConfiguration.min_amount.asc())
        )
        .scalars()
        .all()
    )

    matched = None
    for cfg in configs:
        upper_ok = cfg.max_amount is None or check_rate <= cfg.max_amount
        if check_rate >= cfg.min_amount and upper_ok:
            matched = cfg
            break

    if not matched or amt <= Decimal("0.00"):
        return {
            "hsn_sac": matched.hsn_sac if matched else "",
            "cgst_rate": Decimal("0.00"),
            "sgst_rate": Decimal("0.00"),
            "igst_rate": Decimal("0.00"),
            "cgst_amount": Decimal("0.00"),
            "sgst_amount": Decimal("0.00"),
            "igst_amount": Decimal("0.00"),
            "total_tax": Decimal("0.00"),
            "config_code": matched.code if matched else "",
        }

    if is_interstate:
        igst_rate = matched.igst_rate or (matched.cgst_rate + matched.sgst_rate)
        igst_amt = money(amt * igst_rate / Decimal("100"))
        return {
            "hsn_sac": matched.hsn_sac,
            "cgst_rate": Decimal("0.00"),
            "sgst_rate": Decimal("0.00"),
            "igst_rate": igst_rate,
            "cgst_amount": Decimal("0.00"),
            "sgst_amount": Decimal("0.00"),
            "igst_amount": igst_amt,
            "total_tax": igst_amt,
            "config_code": matched.code,
        }

    cgst_amt = money(amt * matched.cgst_rate / Decimal("100"))
    sgst_amt = money(amt * matched.sgst_rate / Decimal("100"))
    return {
        "hsn_sac": matched.hsn_sac,
        "cgst_rate": matched.cgst_rate,
        "sgst_rate": matched.sgst_rate,
        "igst_rate": Decimal("0.00"),
        "cgst_amount": cgst_amt,
        "sgst_amount": sgst_amt,
        "igst_amount": Decimal("0.00"),
        "total_tax": money(cgst_amt + sgst_amt),
        "config_code": matched.code,
    }


def next_sequence_code(db: Session, model, field_name: str, prefix: str) -> str:
    year_tag = datetime.now(timezone.utc).strftime("%y%m")
    count = db.execute(select(func.count(model.id))).scalar_one() or 0
    return f"{prefix}-{year_tag}-{count + 1:04d}"


def recalculate_folio(db: Session, folio: GuestFolio) -> GuestFolio:
    charges = (
        db.execute(select(FolioCharge).where(FolioCharge.folio_id == folio.id)).scalars().all()
    )
    total_charges = Decimal("0.00")
    total_tax = Decimal("0.00")
    total_discounts = Decimal("0.00")

    for ch in charges:
        if ch.charge_type == "discount":
            total_discounts += abs(money(ch.amount))
        else:
            total_charges += money(ch.amount)
            total_tax += money(ch.tax_amount)

    payments_sum = db.execute(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.reference_type.in_(["folio", "reservation"]),
            Payment.reference_id.in_([folio.id, folio.reservation_id]),
            Payment.status == "verified",
        )
    ).scalar_one()

    total_payments = money(payments_sum)
    balance_due = money(total_charges + total_tax - total_discounts - total_payments)

    folio.total_charges = money(total_charges)
    folio.total_tax = money(total_tax)
    folio.total_discounts = money(total_discounts)
    folio.total_payments = total_payments
    folio.balance_due = max(Decimal("0.00"), balance_due)
    db.flush()
    return folio


def generate_folio_invoice(
    db: Session,
    folio: GuestFolio,
    customer_name: str,
    customer_phone: str = "",
    customer_gstin: str = "",
    place_of_supply: str = "Punjab",
) -> Invoice:
    existing = db.execute(
        select(Invoice).where(Invoice.reference_type == "folio", Invoice.reference_id == folio.id)
    ).scalar_one_or_none()
    if existing:
        return existing

    profile = db.execute(select(HotelProfile)).scalars().first()
    hotel_settings = db.execute(select(HotelSettings)).scalars().first()
    home_state = profile.state if profile else "Punjab"
    is_interstate = place_of_supply.strip().lower() != home_state.strip().lower()
    prefix = hotel_settings.invoice_prefix if hotel_settings else "INV"

    recalculate_folio(db, folio)
    charges = db.execute(select(FolioCharge).where(FolioCharge.folio_id == folio.id)).scalars().all()

    inv = Invoice(
        invoice_number=next_sequence_code(db, Invoice, "invoice_number", prefix),
        invoice_type="combined",
        reference_type="folio",
        reference_id=folio.id,
        customer_name=customer_name,
        customer_phone=customer_phone,
        customer_gstin=customer_gstin,
        place_of_supply=place_of_supply,
        is_interstate=is_interstate,
        subtotal=folio.total_charges,
        discount_amount=folio.total_discounts,
        cgst_amount=Decimal("0.00"),
        sgst_amount=Decimal("0.00"),
        igst_amount=Decimal("0.00"),
        total_tax=folio.total_tax,
        grand_total=money(folio.total_charges + folio.total_tax - folio.total_discounts),
        paid_amount=folio.total_payments,
        balance_due=folio.balance_due,
        status="paid" if folio.balance_due <= Decimal("0.00") else ("partial" if folio.total_payments > 0 else "issued"),
    )
    db.add(inv)
    db.flush()

    cgst_sum = Decimal("0.00")
    sgst_sum = Decimal("0.00")
    igst_sum = Decimal("0.00")

    for ch in charges:
        tax = money(ch.tax_amount)
        if is_interstate:
            c_amt = Decimal("0.00")
            s_amt = Decimal("0.00")
            i_amt = tax
        else:
            c_amt = money(tax / Decimal("2"))
            s_amt = money(tax - c_amt)
            i_amt = Decimal("0.00")
        cgst_sum += c_amt
        sgst_sum += s_amt
        igst_sum += i_amt

        db.add(
            InvoiceItem(
                invoice_id=inv.id,
                description=ch.description,
                hsn_sac=ch.hsn_sac,
                quantity=Decimal("1.00"),
                unit_price=money(ch.amount),
                taxable_amount=money(ch.amount),
                cgst_amount=c_amt,
                sgst_amount=s_amt,
                igst_amount=i_amt,
                line_total=money(money(ch.amount) + tax),
            )
        )

    inv.cgst_amount = money(cgst_sum)
    inv.sgst_amount = money(sgst_sum)
    inv.igst_amount = money(igst_sum)
    db.flush()
    return inv


def verify_razorpay_payment_signature(order_id: str, payment_id: str, signature: str, key_secret: str) -> bool:
    if not key_secret or not order_id or not payment_id or not signature:
        return False
    body = f"{order_id}|{payment_id}".encode("utf-8")
    expected = hmac.new(key_secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip())
