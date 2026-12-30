from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.audit import log_audit
from app.database import get_db
from app.models import Employee, Role, UserSession
from app.security import (
    create_access_token,
    get_current_user,
    get_user_permissions,
    hash_password,
    rate_limiter,
    require_permission,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


class LoginJson(BaseModel):
    username: str
    password: str


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=6)


class RegisterRequest(BaseModel):
    full_name: str = "Hotel Owner"
    email: str
    username: str = Field(min_length=3, max_length=60)
    password: str = Field(min_length=6)
    phone: str = ""
    role_name: str = "Receptionist"


def _serialize_employee(emp: Employee) -> dict:
    perms = sorted(list(get_user_permissions(emp)))
    return {
        "id": emp.id,
        "employee_code": emp.employee_code,
        "full_name": emp.full_name,
        "email": emp.email,
        "username": emp.username,
        "phone": emp.phone,
        "department": emp.department,
        "preferred_language": emp.preferred_language,
        "is_active": emp.is_active,
        "roles": [r.name for r in emp.roles],
        "permissions": perms,
        "last_login_at": emp.last_login_at.isoformat() if emp.last_login_at else None,
    }


def _issue_session_token(db: Session, emp: Employee, request: Request) -> dict:
    roles = [r.name for r in emp.roles]
    perms = sorted(list(get_user_permissions(emp)))
    token, jti, exp = create_access_token(emp.id, roles, perms)
    db.add(
        UserSession(
            employee_id=emp.id,
            jti=jti,
            ip_address=request.client.host if request.client else "",
            user_agent=(request.headers.get("user-agent") or "")[:240],
            expires_at=exp,
        )
    )
    emp.last_login_at = datetime.now(timezone.utc)
    log_audit(db, "auth.login", "employee", emp.id, {"username": emp.username}, actor=emp)
    db.commit()
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_at": exp.isoformat(),
        "user": _serialize_employee(emp),
    }


@router.post("/login")
def login_form(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    ip = request.client.host if request.client else "unknown"
    if not rate_limiter.check(f"login:{ip}"):
        raise HTTPException(status_code=429, detail="Too many login attempts. Please try again in a minute.")
    emp = (
        db.execute(
            select(Employee)
            .options(joinedload(Employee.roles).joinedload(Role.permissions))
            .where((Employee.username == username.strip()) | (Employee.email == username.strip()))
        )
        .unique()
        .scalar_one_or_none()
    )
    if not emp or not emp.is_active or not verify_password(password, emp.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password.")
    return _issue_session_token(db, emp, request)


@router.post("/login/json")
def login_json(payload: LoginJson, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "unknown"
    if not rate_limiter.check(f"login:{ip}"):
        raise HTTPException(status_code=429, detail="Too many login attempts. Please try again in a minute.")
    emp = (
        db.execute(
            select(Employee)
            .options(joinedload(Employee.roles).joinedload(Role.permissions))
            .where((Employee.username == payload.username.strip()) | (Employee.email == payload.username.strip()))
        )
        .unique()
        .scalar_one_or_none()
    )
    if not emp or not emp.is_active or not verify_password(payload.password, emp.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password.")
    return _issue_session_token(db, emp, request)


@router.post("/register")
def register_first_owner_or_forbidden(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    """Open ONLY when no employee exists yet (first-time bootstrap); otherwise requires admin staff creation."""
    emp_count = db.execute(select(func.count(Employee.id))).scalar_one() or 0
    if emp_count > 0:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Public self-registration is disabled. Sign in as Hotel Owner/GM to invite staff.",
        )
    owner_role = db.execute(select(Role).where(Role.name == "Hotel Owner")).scalar_one_or_none()
    if not owner_role:
        owner_role = Role(name="Hotel Owner", description="Property owner", is_system=True)
        db.add(owner_role)
        db.flush()
    emp = Employee(
        employee_code="EMP-001",
        full_name=payload.full_name,
        email=payload.email.strip().lower(),
        username=payload.username.strip(),
        phone=payload.phone,
        department="Management",
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    emp.roles = [owner_role]
    db.add(emp)
    db.flush()
    return _issue_session_token(db, emp, request)


@router.post("/logout")
def logout(user: Employee = Depends(get_current_user), db: Session = Depends(get_db)):
    jti = getattr(user, "_current_jti", None)
    if jti:
        sess = db.execute(select(UserSession).where(UserSession.jti == jti)).scalar_one_or_none()
        if sess:
            sess.revoked_at = datetime.now(timezone.utc)
    log_audit(db, "auth.logout", "employee", user.id, actor=user)
    db.commit()
    return {"status": "signed_out"}


@router.get("/me")
def get_me(user: Employee = Depends(get_current_user)):
    return _serialize_employee(user)


@router.post("/change-password")
def change_password(
    payload: PasswordChange,
    user: Employee = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    user.password_hash = hash_password(payload.new_password)
    log_audit(db, "auth.password_changed", "employee", user.id, actor=user)
    db.commit()
    return {"status": "password_updated"}


@router.get("/sessions")
def list_sessions(
    user: Employee = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sessions = (
        db.execute(
            select(UserSession)
            .where(UserSession.employee_id == user.id)
            .order_by(UserSession.created_at.desc())
            .limit(15)
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": s.id,
            "ip_address": s.ip_address,
            "user_agent": s.user_agent,
            "created_at": s.created_at.isoformat(),
            "expires_at": s.expires_at.isoformat(),
            "revoked": s.revoked_at is not None,
            "current": s.jti == getattr(user, "_current_jti", ""),
        }
        for s in sessions
    ]
