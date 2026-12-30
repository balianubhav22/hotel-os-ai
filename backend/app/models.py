from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Optional
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def new_uuid() -> str:
    return str(uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


# ---------------------------------------------------------------------------
# Association tables
# ---------------------------------------------------------------------------
role_permission = Table(
    "role_permission",
    Base.metadata,
    Column("role_id", String(36), ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    Column("permission_id", String(36), ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True),
)

employee_role = Table(
    "employee_role",
    Base.metadata,
    Column("employee_id", String(36), ForeignKey("employees.id", ondelete="CASCADE"), primary_key=True),
    Column("role_id", String(36), ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
)


# ---------------------------------------------------------------------------
# 1. HOTEL CONFIGURATION
# ---------------------------------------------------------------------------
class HotelProfile(Base, TimestampMixin):
    __tablename__ = "hotel_profile"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    legal_name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    tagline: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    phone: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    email: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    website: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    address_line1: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    city: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    state: Mapped[str] = mapped_column(String(100), default="Punjab", nullable=False)
    postal_code: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    country: Mapped[str] = mapped_column(String(80), default="India", nullable=False)
    gstin: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    pan: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    check_in_time: Mapped[str] = mapped_column(String(10), default="13:00", nullable=False)
    check_out_time: Mapped[str] = mapped_column(String(10), default="11:00", nullable=False)
    directions: Mapped[str] = mapped_column(Text, default="", nullable=False)
    policies: Mapped[str] = mapped_column(Text, default="", nullable=False)
    logo_url: Mapped[str] = mapped_column(String(300), default="", nullable=False)


class HotelSettings(Base, TimestampMixin):
    __tablename__ = "hotel_settings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata", nullable=False)
    default_language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    supported_languages: Mapped[list] = mapped_column(JSON, default=lambda: ["en", "hi", "pa"], nullable=False)
    booking_hold_minutes: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    require_room_inspection: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    auto_assign_housekeeping: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    auto_deduct_inventory: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    late_checkout_hourly_rate: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("500.00"), nullable=False)
    early_checkin_charge: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("700.00"), nullable=False)
    data_retention_days: Mapped[int] = mapped_column(Integer, default=1095, nullable=False)
    business_hours: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    invoice_prefix: Mapped[str] = mapped_column(String(20), default="INV", nullable=False)
    quotation_prefix: Mapped[str] = mapped_column(String(20), default="QTN", nullable=False)


class TaxConfiguration(Base, TimestampMixin):
    __tablename__ = "tax_configurations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    applies_to: Mapped[str] = mapped_column(String(40), nullable=False)  # room, restaurant, banquet, service
    hsn_sac: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    min_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    max_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    cgst_rate: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0.00"), nullable=False)
    sgst_rate: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0.00"), nullable=False)
    igst_rate: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0.00"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class RoomType(Base, TimestampMixin):
    __tablename__ = "room_types"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    bed_type: Mapped[str] = mapped_column(String(60), default="Queen", nullable=False)
    max_occupancy: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    base_rate: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    weekend_rate: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    seasonal_rate: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    area_sqft: Mapped[int] = mapped_column(Integer, default=260, nullable=False)
    amenities: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    images: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    rooms: Mapped[list["Room"]] = relationship(back_populates="room_type")


class Room(Base, TimestampMixin):
    __tablename__ = "rooms"
    __table_args__ = (
        CheckConstraint(
            "status IN ('available','reserved','occupied','cleaning','dirty','maintenance','out_of_service')",
            name="ck_room_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    room_number: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)
    room_type_id: Mapped[str] = mapped_column(String(36), ForeignKey("room_types.id"), nullable=False)
    floor: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    bed_type: Mapped[str] = mapped_column(String(60), default="Queen", nullable=False)
    max_occupancy: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    base_rate: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    weekend_rate: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    seasonal_rate: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    amenities: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="available", nullable=False, index=True)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    last_cleaned_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    room_type: Mapped[RoomType] = relationship(back_populates="rooms")


class BanquetHall(Base, TimestampMixin):
    __tablename__ = "banquet_halls"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    capacity_seated: Mapped[int] = mapped_column(Integer, default=180, nullable=False)
    capacity_floating: Mapped[int] = mapped_column(Integer, default=300, nullable=False)
    base_rental_half_day: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("35000.00"), nullable=False)
    base_rental_full_day: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("65000.00"), nullable=False)
    seating_configurations: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    facilities: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    time_slots: Mapped[list] = mapped_column(
        JSON, default=lambda: ["morning", "evening", "full_day"], nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class RestaurantSettings(Base, TimestampMixin):
    __tablename__ = "restaurant_settings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(140), default="Saffron Courtyard", nullable=False)
    cuisine: Mapped[str] = mapped_column(String(160), default="North Indian, Punjabi & Continental", nullable=False)
    open_time: Mapped[str] = mapped_column(String(10), default="07:00", nullable=False)
    close_time: Mapped[str] = mapped_column(String(10), default="23:00", nullable=False)
    room_service_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    room_service_charge_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0.00"), nullable=False)
    takeaway_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    delivery_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    fssai_number: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    kitchen_printer_name: Mapped[str] = mapped_column(String(80), default="KDS-Screen-1", nullable=False)


# ---------------------------------------------------------------------------
# 2. RBAC, STAFF, SESSIONS, AUDIT, IDEMPOTENCY
# ---------------------------------------------------------------------------
class Permission(Base):
    __tablename__ = "permissions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    module: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str] = mapped_column(String(200), default="", nullable=False)


class Role(Base, TimestampMixin):
    __tablename__ = "roles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    is_system: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    permissions: Mapped[list[Permission]] = relationship(secondary=role_permission, lazy="selectin")


class Employee(Base, TimestampMixin):
    __tablename__ = "employees"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    employee_code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    phone: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    department: Mapped[str] = mapped_column(String(60), default="Management", nullable=False)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    preferred_language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    shift_label: Mapped[str] = mapped_column(String(40), default="General", nullable=False)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    roles: Mapped[list[Role]] = relationship(secondary=employee_role, lazy="selectin")


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    employee_id: Mapped[str] = mapped_column(String(36), ForeignKey("employees.id", ondelete="CASCADE"), nullable=False)
    jti: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    ip_address: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    user_agent: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class StaffShift(Base, TimestampMixin):
    __tablename__ = "staff_shifts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    employee_id: Mapped[str] = mapped_column(String(36), ForeignKey("employees.id", ondelete="CASCADE"), nullable=False)
    shift_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    start_time: Mapped[str] = mapped_column(String(10), nullable=False)
    end_time: Mapped[str] = mapped_column(String(10), nullable=False)
    label: Mapped[str] = mapped_column(String(40), default="Morning", nullable=False)
    notes: Mapped[str] = mapped_column(String(240), default="", nullable=False)


class StaffAttendance(Base, TimestampMixin):
    __tablename__ = "staff_attendance"
    __table_args__ = (UniqueConstraint("employee_id", "attendance_date", name="uq_emp_att_date"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    employee_id: Mapped[str] = mapped_column(String(36), ForeignKey("employees.id", ondelete="CASCADE"), nullable=False)
    attendance_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(24), default="present", nullable=False)  # present, absent, leave, late
    clock_in_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    clock_out_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str] = mapped_column(String(200), default="", nullable=False)


class StaffTask(Base, TimestampMixin):
    __tablename__ = "staff_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    department: Mapped[str] = mapped_column(String(60), default="Operations", nullable=False)
    priority: Mapped[str] = mapped_column(String(20), default="medium", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    assigned_to_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)
    due_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    actor_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    actor_name: Mapped[str] = mapped_column(String(120), default="system", nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    entity_id: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    ip_address: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    key: Mapped[str] = mapped_column(String(140), unique=True, nullable=False, index=True)
    scope: Mapped[str] = mapped_column(String(80), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_status: Mapped[int] = mapped_column(Integer, default=200, nullable=False)
    response_body: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# ---------------------------------------------------------------------------
# 3. GUEST MANAGEMENT
# ---------------------------------------------------------------------------
class Guest(Base, TimestampMixin):
    __tablename__ = "guests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    phone: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    address: Mapped[str] = mapped_column(Text, default="", nullable=False)
    city: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    state: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    nationality: Mapped[str] = mapped_column(String(80), default="India", nullable=False)
    is_foreign_national: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    c_form_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    c_form_status: Mapped[str] = mapped_column(String(30), default="not_required", nullable=False)
    passport_number_enc: Mapped[str] = mapped_column(Text, default="", nullable=False)
    visa_details_enc: Mapped[str] = mapped_column(Text, default="", nullable=False)
    preferred_language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    whatsapp_opt_in: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    vip_tier: Mapped[str] = mapped_column(String(20), default="standard", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    consent_recorded_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    documents: Mapped[list["GuestDocument"]] = relationship(back_populates="guest", cascade="all, delete-orphan")


class GuestDocument(Base, TimestampMixin):
    __tablename__ = "guest_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    guest_id: Mapped[str] = mapped_column(String(36), ForeignKey("guests.id", ondelete="CASCADE"), nullable=False)
    document_type: Mapped[str] = mapped_column(String(40), nullable=False)  # aadhaar, passport, voter_id, dl, visa
    number_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    number_masked: Mapped[str] = mapped_column(String(40), nullable=False)
    verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    verified_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)
    file_path: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    expiry_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    guest: Mapped[Guest] = relationship(back_populates="documents")


class GuestPreference(Base, TimestampMixin):
    __tablename__ = "guest_preferences"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    guest_id: Mapped[str] = mapped_column(String(36), ForeignKey("guests.id", ondelete="CASCADE"), nullable=False)
    category: Mapped[str] = mapped_column(String(40), default="room", nullable=False)
    preference: Mapped[str] = mapped_column(String(200), nullable=False)


class GuestFeedback(Base, TimestampMixin):
    __tablename__ = "guest_feedback"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    guest_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("guests.id"), nullable=True)
    reservation_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("reservations.id"), nullable=True)
    room_number: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    source: Mapped[str] = mapped_column(String(30), default="qr_portal", nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    category: Mapped[str] = mapped_column(String(40), default="overall", nullable=False)
    comment: Mapped[str] = mapped_column(Text, default="", nullable=False)


class GuestCommunication(Base, TimestampMixin):
    __tablename__ = "guest_communications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    guest_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("guests.id"), nullable=True)
    channel: Mapped[str] = mapped_column(String(30), nullable=False)  # whatsapp, email, sms, voice, web
    direction: Mapped[str] = mapped_column(String(20), nullable=False)  # inbound, outbound
    recipient: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    template_name: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    message_body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="queued", nullable=False)
    external_message_id: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)


# ---------------------------------------------------------------------------
# 4. RESERVATIONS, HOLDS, CHECK-IN/OUT, GUEST FOLIO
# ---------------------------------------------------------------------------
class Reservation(Base, TimestampMixin):
    __tablename__ = "reservations"
    __table_args__ = (
        CheckConstraint("check_out_date > check_in_date", name="ck_reservation_dates"),
        CheckConstraint(
            "status IN ('hold','confirmed','checked_in','checked_out','cancelled','no_show')",
            name="ck_reservation_status",
        ),
        Index("ix_res_dates_status", "check_in_date", "check_out_date", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    reservation_number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    guest_id: Mapped[str] = mapped_column(String(36), ForeignKey("guests.id"), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(30), default="walk_in", nullable=False)  # walk_in, phone, advance, online, ai_booking, group
    group_name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    check_in_date: Mapped[date] = mapped_column(Date, nullable=False)
    check_out_date: Mapped[date] = mapped_column(Date, nullable=False)
    num_adults: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    num_children: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="confirmed", nullable=False, index=True)
    special_requests: Mapped[str] = mapped_column(Text, default="", nullable=False)
    total_room_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    grand_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    advance_paid: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(140), unique=True, nullable=True)
    hold_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    early_check_in: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    late_check_out: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)

    guest: Mapped[Guest] = relationship(lazy="joined")
    reservation_rooms: Mapped[list["ReservationRoom"]] = relationship(
        back_populates="reservation", cascade="all, delete-orphan", lazy="selectin"
    )
    folio: Mapped[Optional["GuestFolio"]] = relationship(back_populates="reservation", uselist=False)


class ReservationRoom(Base, TimestampMixin):
    __tablename__ = "reservation_rooms"
    __table_args__ = (
        Index("ix_res_room_room_id", "room_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    reservation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("reservations.id", ondelete="CASCADE"), nullable=False
    )
    room_id: Mapped[str] = mapped_column(String(36), ForeignKey("rooms.id"), nullable=False)
    nightly_rate: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    nights: Mapped[int] = mapped_column(Integer, nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)  # active, transferred, released

    reservation: Mapped[Reservation] = relationship(back_populates="reservation_rooms")
    room: Mapped[Room] = relationship(lazy="joined")


class BookingHold(Base, TimestampMixin):
    __tablename__ = "booking_holds"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    room_id: Mapped[str] = mapped_column(String(36), ForeignKey("rooms.id"), nullable=False, index=True)
    check_in_date: Mapped[date] = mapped_column(Date, nullable=False)
    check_out_date: Mapped[date] = mapped_column(Date, nullable=False)
    guest_name: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    guest_phone: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    reservation_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("reservations.id"), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)  # active, converted, expired, released


class CheckIn(Base):
    __tablename__ = "check_ins"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    reservation_id: Mapped[str] = mapped_column(String(36), ForeignKey("reservations.id"), unique=True, nullable=False)
    checked_in_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    checked_in_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)
    id_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    deposit_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)


class CheckOut(Base):
    __tablename__ = "check_outs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    reservation_id: Mapped[str] = mapped_column(String(36), ForeignKey("reservations.id"), unique=True, nullable=False)
    checked_out_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    checked_out_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)
    final_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    balance_remaining: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)


class GuestFolio(Base, TimestampMixin):
    __tablename__ = "guest_folios"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    folio_number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    reservation_id: Mapped[str] = mapped_column(String(36), ForeignKey("reservations.id"), unique=True, nullable=False)
    guest_id: Mapped[str] = mapped_column(String(36), ForeignKey("guests.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="open", nullable=False)  # open, closed
    total_charges: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    total_tax: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    total_discounts: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    total_payments: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    balance_due: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    reservation: Mapped[Reservation] = relationship(back_populates="folio")
    charges: Mapped[list["FolioCharge"]] = relationship(back_populates="folio", cascade="all, delete-orphan")


class FolioCharge(Base):
    __tablename__ = "folio_charges"
    __table_args__ = (
        UniqueConstraint("source_type", "source_id", name="uq_folio_charge_source"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    folio_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("guest_folios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    charge_type: Mapped[str] = mapped_column(String(30), nullable=False)  # room, restaurant, room_service, service, late_checkout, discount
    description: Mapped[str] = mapped_column(String(240), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    hsn_sac: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    source_id: Mapped[str] = mapped_column(String(80), nullable=False)
    posted_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)
    posted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    folio: Mapped[GuestFolio] = relationship(back_populates="charges")


# ---------------------------------------------------------------------------
# 5. RESTAURANT POS & KITCHEN DISPLAY SYSTEM
# ---------------------------------------------------------------------------
class RestaurantTable(Base, TimestampMixin):
    __tablename__ = "restaurant_tables"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    table_number: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    section: Mapped[str] = mapped_column(String(60), default="Main Hall", nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, default=4, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="available", nullable=False)  # available, occupied, reserved, cleaning


class MenuCategory(Base, TimestampMixin):
    __tablename__ = "menu_categories"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    name_hi: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    name_pa: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class MenuItem(Base, TimestampMixin):
    __tablename__ = "menu_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    category_id: Mapped[str] = mapped_column(String(36), ForeignKey("menu_categories.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    name_hi: Mapped[str] = mapped_column(String(140), default="", nullable=False)
    name_pa: Mapped[str] = mapped_column(String(140), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    is_veg: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    prep_time_minutes: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    hsn_sac: Mapped[str] = mapped_column(String(20), default="996331", nullable=False)
    image_url: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    modifiers: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    category: Mapped[MenuCategory] = relationship(lazy="joined")


class RestaurantOrder(Base, TimestampMixin):
    __tablename__ = "restaurant_orders"
    __table_args__ = (
        CheckConstraint(
            "order_type IN ('dine_in','takeaway','delivery','room_service')",
            name="ck_order_type",
        ),
        CheckConstraint(
            "status IN ('new','accepted','preparing','ready','served','completed','cancelled')",
            name="ck_order_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    order_number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    order_type: Mapped[str] = mapped_column(String(20), nullable=False)
    table_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("restaurant_tables.id"), nullable=True)
    room_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("rooms.id"), nullable=True)
    reservation_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("reservations.id"), nullable=True)
    guest_name: Mapped[str] = mapped_column(String(160), default="Walk-in Guest", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="new", nullable=False, index=True)
    payment_status: Mapped[str] = mapped_column(String(20), default="unpaid", nullable=False)  # unpaid, paid, posted_to_folio
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    instructions: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source: Mapped[str] = mapped_column(String(30), default="pos", nullable=False)  # pos, qr_portal, ai_agent
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(140), unique=True, nullable=True)
    inventory_deducted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    posted_to_folio: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)

    items: Mapped[list["RestaurantOrderItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", lazy="selectin"
    )
    table: Mapped[Optional[RestaurantTable]] = relationship(lazy="joined")
    room: Mapped[Optional[Room]] = relationship(lazy="joined")


class RestaurantOrderItem(Base):
    __tablename__ = "restaurant_order_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    order_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("restaurant_orders.id", ondelete="CASCADE"), nullable=False
    )
    menu_item_id: Mapped[str] = mapped_column(String(36), ForeignKey("menu_items.id"), nullable=False)
    item_name: Mapped[str] = mapped_column(String(140), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    modifiers_selected: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    notes: Mapped[str] = mapped_column(String(200), default="", nullable=False)

    order: Mapped[RestaurantOrder] = relationship(back_populates="items")


class KitchenTicket(Base, TimestampMixin):
    __tablename__ = "kitchen_tickets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    ticket_number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    order_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("restaurant_orders.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), default="new", nullable=False, index=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    ready_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class Recipe(Base, TimestampMixin):
    __tablename__ = "recipes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    menu_item_id: Mapped[str] = mapped_column(String(36), ForeignKey("menu_items.id"), unique=True, nullable=False)
    notes: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    ingredients: Mapped[list["RecipeIngredient"]] = relationship(
        back_populates="recipe", cascade="all, delete-orphan", lazy="selectin"
    )


class RecipeIngredient(Base):
    __tablename__ = "recipe_ingredients"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    recipe_id: Mapped[str] = mapped_column(String(36), ForeignKey("recipes.id", ondelete="CASCADE"), nullable=False)
    inventory_item_id: Mapped[str] = mapped_column(String(36), ForeignKey("inventory_items.id"), nullable=False)
    quantity_per_serving: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)

    recipe: Mapped[Recipe] = relationship(back_populates="ingredients")


# ---------------------------------------------------------------------------
# 6. BANQUET & EVENTS
# ---------------------------------------------------------------------------
class EventPackage(Base, TimestampMixin):
    __tablename__ = "event_packages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    price_per_person: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    min_guests: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    menu_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    decoration_addon_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("15000.00"), nullable=False)
    dj_addon_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("12000.00"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class EventEnquiry(Base, TimestampMixin):
    __tablename__ = "event_enquiries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    enquiry_number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    contact_name: Mapped[str] = mapped_column(String(160), nullable=False)
    contact_phone: Mapped[str] = mapped_column(String(40), nullable=False)
    contact_email: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    event_type: Mapped[str] = mapped_column(String(60), nullable=False)  # wedding, birthday, corporate, reception...
    preferred_date: Mapped[date] = mapped_column(Date, nullable=False)
    time_slot: Mapped[str] = mapped_column(String(20), default="evening", nullable=False)
    expected_guests: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    package_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("event_packages.id"), nullable=True)
    budget: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    source: Mapped[str] = mapped_column(String(30), default="direct", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="new", nullable=False)  # new, quoted, negotiated, converted, lost
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)


class EventBooking(Base, TimestampMixin):
    __tablename__ = "event_bookings"
    __table_args__ = (
        Index("ix_event_hall_date_slot", "hall_id", "event_date", "time_slot"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    booking_number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    enquiry_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("event_enquiries.id"), nullable=True)
    hall_id: Mapped[str] = mapped_column(String(36), ForeignKey("banquet_halls.id"), nullable=False)
    package_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("event_packages.id"), nullable=True)
    client_name: Mapped[str] = mapped_column(String(160), nullable=False)
    client_phone: Mapped[str] = mapped_column(String(40), nullable=False)
    client_email: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    event_type: Mapped[str] = mapped_column(String(60), nullable=False)
    event_date: Mapped[date] = mapped_column(Date, nullable=False)
    time_slot: Mapped[str] = mapped_column(String(20), nullable=False)  # morning, evening, full_day
    guest_count: Mapped[int] = mapped_column(Integer, nullable=False)
    seating_style: Mapped[str] = mapped_column(String(60), default="Round Table", nullable=False)
    include_decoration: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    include_dj: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    hall_rental: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    catering_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    addons_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    grand_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    advance_paid: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="confirmed", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(140), unique=True, nullable=True)

    hall: Mapped[BanquetHall] = relationship(lazy="joined")


class EventQuotation(Base, TimestampMixin):
    __tablename__ = "event_quotations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    quotation_number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    enquiry_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("event_enquiries.id"), nullable=True)
    booking_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("event_bookings.id"), nullable=True)
    client_name: Mapped[str] = mapped_column(String(160), nullable=False)
    client_phone: Mapped[str] = mapped_column(String(40), nullable=False)
    event_date: Mapped[date] = mapped_column(Date, nullable=False)
    time_slot: Mapped[str] = mapped_column(String(20), nullable=False)
    guest_count: Mapped[int] = mapped_column(Integer, nullable=False)
    line_items: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    grand_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    valid_until: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="draft", nullable=False)  # draft, sent, accepted, expired


class EventExpense(Base, TimestampMixin):
    __tablename__ = "event_expenses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    booking_id: Mapped[str] = mapped_column(String(36), ForeignKey("event_bookings.id", ondelete="CASCADE"), nullable=False)
    category: Mapped[str] = mapped_column(String(60), nullable=False)
    description: Mapped[str] = mapped_column(String(240), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    expense_date: Mapped[date] = mapped_column(Date, default=date.today, nullable=False)


# ---------------------------------------------------------------------------
# 7. HOUSEKEEPING & MAINTENANCE
# ---------------------------------------------------------------------------
class HousekeepingTask(Base, TimestampMixin):
    __tablename__ = "housekeeping_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    room_id: Mapped[str] = mapped_column(String(36), ForeignKey("rooms.id"), nullable=False, index=True)
    reservation_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("reservations.id"), nullable=True)
    task_type: Mapped[str] = mapped_column(String(30), default="checkout_clean", nullable=False)
    priority: Mapped[str] = mapped_column(String(20), default="normal", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)  # pending, in_progress, inspection, completed
    assigned_to_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)
    checklist: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    inspected_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)
    inspection_passed: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    room: Mapped[Room] = relationship(lazy="joined")


class MaintenanceAsset(Base, TimestampMixin):
    __tablename__ = "maintenance_assets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False)  # ac, electrical, plumbing, furniture, appliance, kitchen, internet, building
    location: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    serial_number: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    last_serviced_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    next_service_due: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="operational", nullable=False)


class MaintenanceTicket(Base, TimestampMixin):
    __tablename__ = "maintenance_tickets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    ticket_number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    category: Mapped[str] = mapped_column(String(50), default="general", nullable=False)
    room_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("rooms.id"), nullable=True)
    asset_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("maintenance_assets.id"), nullable=True)
    priority: Mapped[str] = mapped_column(String(20), default="medium", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="open", nullable=False)  # open, assigned, in_progress, resolved, closed
    assigned_to_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)
    reported_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)
    repair_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


# ---------------------------------------------------------------------------
# 8. INVENTORY & PURCHASING
# ---------------------------------------------------------------------------
class InventoryCategory(Base):
    __tablename__ = "inventory_categories"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)


class Supplier(Base, TimestampMixin):
    __tablename__ = "suppliers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(140), unique=True, nullable=False)
    contact_person: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    phone: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    email: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    gstin: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    lead_time_days: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    category: Mapped[str] = mapped_column(String(60), default="General", nullable=False)
    address: Mapped[str] = mapped_column(Text, default="", nullable=False)


class InventoryItem(Base, TimestampMixin):
    __tablename__ = "inventory_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    sku: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    category_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("inventory_categories.id"), nullable=True)
    supplier_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("suppliers.id"), nullable=True)
    location: Mapped[str] = mapped_column(String(60), default="Main Store", nullable=False)
    unit: Mapped[str] = mapped_column(String(20), default="kg", nullable=False)
    current_stock: Mapped[Decimal] = mapped_column(Numeric(12, 3), default=Decimal("0.000"), nullable=False)
    reorder_level: Mapped[Decimal] = mapped_column(Numeric(12, 3), default=Decimal("5.000"), nullable=False)
    reorder_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), default=Decimal("20.000"), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    expiry_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)


class StockMovement(Base):
    __tablename__ = "stock_movements"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    item_id: Mapped[str] = mapped_column(String(36), ForeignKey("inventory_items.id"), nullable=False, index=True)
    movement_type: Mapped[str] = mapped_column(String(30), nullable=False)  # purchase_in, recipe_deduct, waste, adjustment, goods_receipt
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)  # positive in, negative out
    reference_type: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    reference_id: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(160), unique=True, nullable=True)
    notes: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    actor_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class PurchaseOrder(Base, TimestampMixin):
    __tablename__ = "purchase_orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    po_number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    supplier_id: Mapped[str] = mapped_column(String(36), ForeignKey("suppliers.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="draft", nullable=False)  # draft, pending_approval, approved, received, cancelled
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)
    approved_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)
    received_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    items: Mapped[list["PurchaseOrderItem"]] = relationship(
        back_populates="purchase_order", cascade="all, delete-orphan", lazy="selectin"
    )
    supplier: Mapped[Supplier] = relationship(lazy="joined")


class PurchaseOrderItem(Base):
    __tablename__ = "purchase_order_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    po_id: Mapped[str] = mapped_column(String(36), ForeignKey("purchase_orders.id", ondelete="CASCADE"), nullable=False)
    item_id: Mapped[str] = mapped_column(String(36), ForeignKey("inventory_items.id"), nullable=False)
    item_name: Mapped[str] = mapped_column(String(140), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    purchase_order: Mapped[PurchaseOrder] = relationship(back_populates="items")


# ---------------------------------------------------------------------------
# 9. FINANCE, GST, PAYMENTS, REFUNDS, EXPENSES
# ---------------------------------------------------------------------------
class Invoice(Base, TimestampMixin):
    __tablename__ = "invoices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    invoice_number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    invoice_type: Mapped[str] = mapped_column(String(30), nullable=False)  # room_folio, restaurant, banquet, combined
    reference_type: Mapped[str] = mapped_column(String(40), nullable=False)
    reference_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    customer_name: Mapped[str] = mapped_column(String(160), nullable=False)
    customer_phone: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    customer_gstin: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    place_of_supply: Mapped[str] = mapped_column(String(80), default="Punjab", nullable=False)
    is_interstate: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    cgst_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    sgst_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    igst_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    total_tax: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    grand_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    paid_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    balance_due: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="issued", nullable=False)  # issued, partial, paid, refunded, cancelled

    items: Mapped[list["InvoiceItem"]] = relationship(
        back_populates="invoice", cascade="all, delete-orphan", lazy="selectin"
    )


class InvoiceItem(Base):
    __tablename__ = "invoice_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    invoice_id: Mapped[str] = mapped_column(String(36), ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False)
    description: Mapped[str] = mapped_column(String(240), nullable=False)
    hsn_sac: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("1.00"), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    taxable_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    cgst_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    sgst_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    igst_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    invoice: Mapped[Invoice] = relationship(back_populates="items")


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    payment_number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    reference_type: Mapped[str] = mapped_column(String(40), nullable=False)  # reservation, folio, restaurant_order, banquet_booking, invoice
    reference_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    invoice_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("invoices.id"), nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    method: Mapped[str] = mapped_column(String(30), nullable=False)  # upi, cash, card, bank_transfer, razorpay
    status: Mapped[str] = mapped_column(String(24), default="verified", nullable=False)  # pending, verified, failed, refunded
    external_ref: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(140), unique=True, nullable=True)
    notes: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    received_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class Refund(Base):
    __tablename__ = "refunds"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    payment_id: Mapped[str] = mapped_column(String(36), ForeignKey("payments.id"), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    reason: Mapped[str] = mapped_column(String(240), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="processed", nullable=False)
    approved_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Expense(Base, TimestampMixin):
    __tablename__ = "expenses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    category: Mapped[str] = mapped_column(String(60), nullable=False)
    vendor: Mapped[str] = mapped_column(String(140), default="", nullable=False)
    description: Mapped[str] = mapped_column(String(240), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(30), default="bank_transfer", nullable=False)
    expense_date: Mapped[date] = mapped_column(Date, default=date.today, nullable=False, index=True)
    recorded_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)


class DailySettlement(Base, TimestampMixin):
    __tablename__ = "daily_settlements"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    settlement_date: Mapped[date] = mapped_column(Date, unique=True, nullable=False)
    opening_cash: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    cash_collected: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    upi_collected: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    card_collected: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    razorpay_collected: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    closing_cash_counted: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    variance: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    closed_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)


class PaymentGatewayTransaction(Base, TimestampMixin):
    __tablename__ = "payment_gateway_transactions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    provider: Mapped[str] = mapped_column(String(30), default="razorpay", nullable=False)
    gateway_order_id: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    gateway_payment_id: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    reference_type: Mapped[str] = mapped_column(String(40), nullable=False)
    reference_id: Mapped[str] = mapped_column(String(64), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="created", nullable=False)  # created, verified, failed
    signature_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    raw_webhook_payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)


# ---------------------------------------------------------------------------
# 10. AI WORKFORCE
# ---------------------------------------------------------------------------
class AIAgent(Base, TimestampMixin):
    __tablename__ = "ai_agents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    slug: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    role_summary: Mapped[str] = mapped_column(Text, nullable=False)
    allowed_tools: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    channel: Mapped[str] = mapped_column(String(30), default="web", nullable=False)


class AIConversation(Base, TimestampMixin):
    __tablename__ = "ai_conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    agent_slug: Mapped[str] = mapped_column(String(50), default="orchestrator", nullable=False)
    channel: Mapped[str] = mapped_column(String(30), default="web", nullable=False)
    external_user_ref: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)  # active, escalated, closed
    pending_action: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    employee_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)


class AIMessage(Base):
    __tablename__ = "ai_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    conversation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("ai_conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user, assistant, tool, system
    agent_slug: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AIToolExecution(Base):
    __tablename__ = "ai_tool_executions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    conversation_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("ai_conversations.id"), nullable=True)
    agent_slug: Mapped[str] = mapped_column(String(50), nullable=False)
    tool_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    input_payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    output_payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="success", nullable=False)
    error_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(160), unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AIKnowledgeDocument(Base, TimestampMixin):
    __tablename__ = "ai_knowledge_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(50), default="policy", nullable=False)
    language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class AIEscalation(Base, TimestampMixin):
    __tablename__ = "ai_escalations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    conversation_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("ai_conversations.id"), nullable=True)
    agent_slug: Mapped[str] = mapped_column(String(50), nullable=False)
    reason: Mapped[str] = mapped_column(String(240), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), default="normal", nullable=False)
    guest_ref: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="open", nullable=False)  # open, acknowledged, resolved
    assigned_to_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)
    resolution_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)


class AIUsage(Base):
    __tablename__ = "ai_usage"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    agent_slug: Mapped[str] = mapped_column(String(50), nullable=False)
    provider: Mapped[str] = mapped_column(String(40), default="local_tool_engine", nullable=False)
    model: Mapped[str] = mapped_column(String(80), default="deterministic-orchestrator-v1", nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# ---------------------------------------------------------------------------
# 11. AUTOMATION ENGINE
# ---------------------------------------------------------------------------
class AutomationWorkflow(Base, TimestampMixin):
    __tablename__ = "automation_workflows"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    trigger_event: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    actions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class AutomationExecution(Base):
    __tablename__ = "automation_executions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    workflow_id: Mapped[str] = mapped_column(String(36), ForeignKey("automation_workflows.id"), nullable=False)
    trigger_event: Mapped[str] = mapped_column(String(80), nullable=False)
    event_key: Mapped[str] = mapped_column(String(180), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="completed", nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    result: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    error_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ScheduledJob(Base, TimestampMixin):
    __tablename__ = "scheduled_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    job_type: Mapped[str] = mapped_column(String(60), nullable=False)
    target_id: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


# ---------------------------------------------------------------------------
# 12. QR GUEST PORTAL & NOTIFICATIONS
# ---------------------------------------------------------------------------
class QRCode(Base, TimestampMixin):
    __tablename__ = "qr_codes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    token: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    qr_type: Mapped[str] = mapped_column(String(30), nullable=False)  # room, restaurant_table, reception, banquet
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    target_id: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    scan_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class GuestSession(Base):
    __tablename__ = "guest_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    session_token: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    qr_code_id: Mapped[str] = mapped_column(String(36), ForeignKey("qr_codes.id"), nullable=False)
    language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class GuestServiceRequest(Base, TimestampMixin):
    __tablename__ = "guest_service_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    qr_type: Mapped[str] = mapped_column(String(30), default="room", nullable=False)
    room_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("rooms.id"), nullable=True)
    room_number: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    table_number: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    request_type: Mapped[str] = mapped_column(String(50), nullable=False)  # towels, housekeeping, water, assistance, checkout_request
    details: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="open", nullable=False)  # open, in_progress, resolved
    assigned_to_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(40), default="operations", nullable=False)
    severity: Mapped[str] = mapped_column(String(20), default="info", nullable=False)  # info, warning, urgent
    target_role: Mapped[str] = mapped_column(String(60), default="all", nullable=False)
    target_employee_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("employees.id"), nullable=True)
    entity_type: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class NotificationTemplate(Base, TimestampMixin):
    __tablename__ = "notification_templates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    channel: Mapped[str] = mapped_column(String(30), nullable=False)
    language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    subject: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)


# ---------------------------------------------------------------------------
# 13. EXTERNAL INTEGRATION CONFIGURATIONS
# ---------------------------------------------------------------------------
class IntegrationConfig(Base, TimestampMixin):
    __tablename__ = "integration_configs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    provider_key: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)  # llm, razorpay, whatsapp, voice, smtp, sms
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    mode: Mapped[str] = mapped_column(String(30), default="adapter_only", nullable=False)  # adapter_only, test_mode, live
    config_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # non-secret settings
    secrets_encrypted: Mapped[str] = mapped_column(Text, default="", nullable=False)  # Fernet-encrypted JSON
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_status_message: Mapped[str] = mapped_column(String(240), default="Credentials not configured", nullable=False)
