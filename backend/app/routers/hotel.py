from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import log_audit
from app.database import get_db
from app.models import (
    Employee,
    Guest,
    GuestDocument,
    GuestPreference,
    HotelProfile,
    HotelSettings,
    Room,
    RoomType,
    TaxConfiguration,
)
from app.realtime import ws_manager
from app.security import encrypt_secret, has_permission, mask_sensitive, require_permission

router = APIRouter(tags=["Hotel Configuration & Guests"])


# ---------------------------------------------------------------------------
# Hotel Profile & Settings
# ---------------------------------------------------------------------------
class HotelProfileUpdate(BaseModel):
    name: str
    legal_name: str = ""
    tagline: str = ""
    phone: str = ""
    email: str = ""
    website: str = ""
    address_line1: str = ""
    city: str = ""
    state: str = "Punjab"
    postal_code: str = ""
    gstin: str = ""
    pan: str = ""
    check_in_time: str = "13:00"
    check_out_time: str = "11:00"
    directions: str = ""
    policies: str = ""


class HotelSettingsUpdate(BaseModel):
    booking_hold_minutes: int = Field(ge=5, le=1440)
    require_room_inspection: bool
    auto_assign_housekeeping: bool
    auto_deduct_inventory: bool
    late_checkout_hourly_rate: Decimal
    early_checkin_charge: Decimal
    default_language: str = "en"
    data_retention_days: int = 1095


@router.get("/hotel/profile")
def get_hotel_profile(db: Session = Depends(get_db)):
    prof = db.execute(select(HotelProfile)).scalars().first()
    hs = db.execute(select(HotelSettings)).scalars().first()
    return {
        "profile": {
            "id": prof.id if prof else "",
            "name": prof.name if prof else "Hotel Surya Heritage",
            "legal_name": prof.legal_name if prof else "",
            "tagline": prof.tagline if prof else "",
            "phone": prof.phone if prof else "",
            "email": prof.email if prof else "",
            "website": prof.website if prof else "",
            "address_line1": prof.address_line1 if prof else "",
            "city": prof.city if prof else "",
            "state": prof.state if prof else "Punjab",
            "postal_code": prof.postal_code if prof else "",
            "country": prof.country if prof else "India",
            "gstin": prof.gstin if prof else "",
            "pan": prof.pan if prof else "",
            "check_in_time": prof.check_in_time if prof else "13:00",
            "check_out_time": prof.check_out_time if prof else "11:00",
            "directions": prof.directions if prof else "",
            "policies": prof.policies if prof else "",
        },
        "settings": {
            "currency": hs.currency if hs else "INR",
            "timezone": hs.timezone if hs else "Asia/Kolkata",
            "default_language": hs.default_language if hs else "en",
            "supported_languages": hs.supported_languages if hs else ["en", "hi", "pa"],
            "booking_hold_minutes": hs.booking_hold_minutes if hs else 30,
            "require_room_inspection": hs.require_room_inspection if hs else True,
            "auto_assign_housekeeping": hs.auto_assign_housekeeping if hs else True,
            "auto_deduct_inventory": hs.auto_deduct_inventory if hs else True,
            "late_checkout_hourly_rate": float(hs.late_checkout_hourly_rate) if hs else 500.0,
            "early_checkin_charge": float(hs.early_checkin_charge) if hs else 700.0,
            "data_retention_days": hs.data_retention_days if hs else 1095,
        },
    }


@router.put("/hotel/profile")
def update_hotel_profile(
    payload: HotelProfileUpdate,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("settings.manage")),
):
    prof = db.execute(select(HotelProfile)).scalars().first()
    if not prof:
        prof = HotelProfile(name=payload.name)
        db.add(prof)
    for k, v in payload.model_dump().items():
        setattr(prof, k, v)
    log_audit(db, "hotel.profile_updated", "hotel_profile", prof.id, {"name": prof.name}, actor=user)
    db.commit()
    return {"status": "updated"}


@router.put("/hotel/settings")
def update_hotel_settings(
    payload: HotelSettingsUpdate,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("settings.manage")),
):
    hs = db.execute(select(HotelSettings)).scalars().first()
    if not hs:
        hs = HotelSettings()
        db.add(hs)
    for k, v in payload.model_dump().items():
        setattr(hs, k, v)
    log_audit(db, "hotel.settings_updated", "hotel_settings", hs.id, actor=user)
    db.commit()
    return {"status": "updated"}


# ---------------------------------------------------------------------------
# Tax Configurations (GST)
# ---------------------------------------------------------------------------
class TaxConfigPayload(BaseModel):
    code: str
    name: str
    applies_to: str
    hsn_sac: str = ""
    min_amount: Decimal = Decimal("0.00")
    max_amount: Optional[Decimal] = None
    cgst_rate: Decimal
    sgst_rate: Decimal
    igst_rate: Decimal
    is_active: bool = True


@router.get("/hotel/taxes")
def list_taxes(db: Session = Depends(get_db), user: Employee = Depends(require_permission("finance.view"))):
    rows = db.execute(select(TaxConfiguration).order_by(TaxConfiguration.applies_to, TaxConfiguration.min_amount)).scalars().all()
    return [
        {
            "id": t.id, "code": t.code, "name": t.name, "applies_to": t.applies_to,
            "hsn_sac": t.hsn_sac, "min_amount": float(t.min_amount),
            "max_amount": float(t.max_amount) if t.max_amount is not None else None,
            "cgst_rate": float(t.cgst_rate), "sgst_rate": float(t.sgst_rate),
            "igst_rate": float(t.igst_rate), "is_active": t.is_active,
        }
        for t in rows
    ]


@router.post("/hotel/taxes")
def create_or_update_tax(
    payload: TaxConfigPayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("finance.manage")),
):
    existing = db.execute(select(TaxConfiguration).where(TaxConfiguration.code == payload.code)).scalar_one_or_none()
    if existing:
        for k, v in payload.model_dump().items():
            setattr(existing, k, v)
        row = existing
    else:
        row = TaxConfiguration(**payload.model_dump())
        db.add(row)
    db.flush()
    log_audit(db, "tax.saved", "tax_configuration", row.id, {"code": row.code}, actor=user)
    db.commit()
    return {"id": row.id, "code": row.code}


# ---------------------------------------------------------------------------
# Room Types & Rooms
# ---------------------------------------------------------------------------
class RoomTypePayload(BaseModel):
    code: str
    name: str
    description: str = ""
    bed_type: str = "Queen"
    max_occupancy: int = Field(ge=1, le=10, default=2)
    base_rate: Decimal
    weekend_rate: Decimal
    seasonal_rate: Optional[Decimal] = None
    area_sqft: int = 260
    amenities: list[str] = []


class RoomPayload(BaseModel):
    room_number: str
    room_type_id: str
    floor: int = 1
    bed_type: str = "Queen"
    max_occupancy: int = 2
    base_rate: Decimal
    weekend_rate: Decimal
    seasonal_rate: Optional[Decimal] = None
    amenities: list[str] = []
    status: str = "available"
    notes: str = ""


class RoomStatusPatch(BaseModel):
    status: str
    notes: Optional[str] = None


@router.get("/room-types")
def list_room_types(db: Session = Depends(get_db)):
    rows = db.execute(select(RoomType).order_by(RoomType.base_rate.asc())).scalars().all()
    return [
        {
            "id": rt.id, "code": rt.code, "name": rt.name, "description": rt.description,
            "bed_type": rt.bed_type, "max_occupancy": rt.max_occupancy,
            "base_rate": float(rt.base_rate), "weekend_rate": float(rt.weekend_rate),
            "seasonal_rate": float(rt.seasonal_rate) if rt.seasonal_rate is not None else None,
            "area_sqft": rt.area_sqft, "amenities": rt.amenities, "room_count": len(rt.rooms),
        }
        for rt in rows
    ]


@router.post("/room-types")
def create_room_type(
    payload: RoomTypePayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("rooms.manage")),
):
    if db.execute(select(RoomType).where(RoomType.code == payload.code.upper())).scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Room type code already exists.")
    rt = RoomType(**{**payload.model_dump(), "code": payload.code.upper()})
    db.add(rt)
    db.flush()
    log_audit(db, "room_type.created", "room_type", rt.id, {"code": rt.code}, actor=user)
    db.commit()
    return {"id": rt.id, "code": rt.code}


@router.get("/rooms")
def list_rooms(
    floor: Optional[int] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("rooms.view")),
):
    q = select(Room).order_by(Room.floor.asc(), Room.room_number.asc())
    if floor is not None:
        q = q.where(Room.floor == floor)
    if status:
        q = q.where(Room.status == status)
    rows = db.execute(q).scalars().all()
    return [
        {
            "id": r.id, "room_number": r.room_number, "room_type_id": r.room_type_id,
            "room_type_name": r.room_type.name if r.room_type else "",
            "floor": r.floor, "bed_type": r.bed_type, "max_occupancy": r.max_occupancy,
            "base_rate": float(r.base_rate), "weekend_rate": float(r.weekend_rate),
            "seasonal_rate": float(r.seasonal_rate) if r.seasonal_rate is not None else None,
            "amenities": r.amenities, "status": r.status, "notes": r.notes,
            "last_cleaned_at": r.last_cleaned_at.isoformat() if r.last_cleaned_at else None,
        }
        for r in rows
    ]


@router.post("/rooms")
def create_room(
    payload: RoomPayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("rooms.manage")),
):
    if db.execute(select(Room).where(Room.room_number == payload.room_number)).scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Room number already exists.")
    rm = Room(**payload.model_dump())
    db.add(rm)
    db.flush()
    log_audit(db, "room.created", "room", rm.id, {"room_number": rm.room_number}, actor=user)
    db.commit()
    return {"id": rm.id, "room_number": rm.room_number}


@router.patch("/rooms/{room_id}/status")
def update_room_status(
    room_id: str,
    payload: RoomStatusPatch,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("rooms.view")),
):
    valid = {"available", "reserved", "occupied", "cleaning", "dirty", "maintenance", "out_of_service"}
    if payload.status not in valid:
        raise HTTPException(status_code=400, detail=f"Invalid room status. Must be one of {sorted(valid)}.")
    rm = db.get(Room, room_id)
    if not rm:
        raise HTTPException(status_code=404, detail="Room not found.")
    old = rm.status
    rm.status = payload.status
    if payload.notes is not None:
        rm.notes = payload.notes
    if payload.status == "available" and old in ("cleaning", "dirty"):
        rm.last_cleaned_at = datetime.now(timezone.utc)
    log_audit(db, "room.status_changed", "room", rm.id, {"room_number": rm.room_number, "from": old, "to": rm.status}, actor=user)
    db.commit()
    ws_manager.broadcast_sync("room.updated", {"room_id": rm.id, "room_number": rm.room_number, "status": rm.status}, channel="global")
    return {"id": rm.id, "room_number": rm.room_number, "status": rm.status}


# ---------------------------------------------------------------------------
# Guests & Protected Identity Documents
# ---------------------------------------------------------------------------
class GuestPayload(BaseModel):
    full_name: str
    phone: str
    email: str = ""
    address: str = ""
    city: str = ""
    state: str = "Punjab"
    nationality: str = "India"
    is_foreign_national: bool = False
    preferred_language: str = "en"
    whatsapp_opt_in: bool = False
    vip_tier: str = "standard"
    notes: str = ""


class GuestDocPayload(BaseModel):
    document_type: str  # aadhaar, passport, voter_id, dl, visa
    document_number: str
    verified: bool = True


@router.get("/guests")
def list_guests(
    search: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("guests.view")),
):
    q = select(Guest).order_by(Guest.created_at.desc())
    if search:
        s = f"%{search.strip()}%"
        q = q.where((Guest.full_name.ilike(s)) | (Guest.phone.ilike(s)) | (Guest.email.ilike(s)))
    rows = db.execute(q.limit(100)).scalars().all()
    can_view_docs = has_permission(user, "guests.id_access")
    return [
        {
            "id": g.id, "full_name": g.full_name, "phone": g.phone, "email": g.email,
            "city": g.city, "state": g.state, "nationality": g.nationality,
            "is_foreign_national": g.is_foreign_national,
            "c_form_required": g.c_form_required, "c_form_status": g.c_form_status,
            "preferred_language": g.preferred_language, "whatsapp_opt_in": g.whatsapp_opt_in,
            "vip_tier": g.vip_tier, "notes": g.notes,
            "documents": [
                {
                    "id": d.id, "document_type": d.document_type,
                    "number_masked": d.number_masked, "verified": d.verified,
                }
                for d in g.documents
            ] if can_view_docs else [],
        }
        for g in rows
    ]


@router.post("/guests")
def create_guest(
    payload: GuestPayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("guests.view")),
):
    is_foreign = payload.is_foreign_national or payload.nationality.strip().lower() not in ("india", "indian", "")
    g = Guest(
        **{**payload.model_dump(), "is_foreign_national": is_foreign},
        c_form_required=is_foreign,
        c_form_status="pending" if is_foreign else "not_required",
        consent_recorded_at=datetime.now(timezone.utc),
    )
    db.add(g)
    db.flush()
    log_audit(db, "guest.created", "guest", g.id, {"name": g.full_name, "foreign": is_foreign}, actor=user)
    db.commit()
    return {"id": g.id, "full_name": g.full_name, "c_form_required": g.c_form_required}


@router.post("/guests/{guest_id}/documents")
def add_guest_document(
    guest_id: str,
    payload: GuestDocPayload,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("guests.id_access")),
):
    g = db.get(Guest, guest_id)
    if not g:
        raise HTTPException(status_code=404, detail="Guest not found.")
    doc = GuestDocument(
        guest_id=g.id,
        document_type=payload.document_type,
        number_encrypted=encrypt_secret(payload.document_number.strip()),
        number_masked=mask_sensitive(payload.document_number.strip()),
        verified=payload.verified,
        verified_by_id=user.id if payload.verified else None,
    )
    db.add(doc)
    log_audit(db, "guest.document_added", "guest", g.id, {"type": payload.document_type, "masked": doc.number_masked}, actor=user)
    db.commit()
    return {"id": doc.id, "document_type": doc.document_type, "number_masked": doc.number_masked, "verified": doc.verified}


@router.patch("/guests/{guest_id}/c-form")
def update_c_form_status(
    guest_id: str,
    status_val: str = Query(..., alias="status"),
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("guests.id_access")),
):
    g = db.get(Guest, guest_id)
    if not g:
        raise HTTPException(status_code=404, detail="Guest not found.")
    g.c_form_status = status_val
    log_audit(db, "guest.c_form_updated", "guest", g.id, {"status": status_val}, actor=user)
    db.commit()
    return {"id": g.id, "c_form_status": g.c_form_status}
