from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Deque, Dict, Optional, Set
from uuid import uuid4

import jwt
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.database import get_db

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.API_V1_STR}/auth/login", auto_error=False)

ALGORITHM = "HS256"


# Password hashing (OWASP scrypt — zero native bcrypt/passlib version traps)
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
    return f"scrypt$16384$8$1${base64.b64encode(salt).decode()}${base64.b64encode(derived).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        parts = stored_hash.split("$")
        if len(parts) != 6 or parts[0] != "scrypt":
            return False
        n, r, p = int(parts[1]), int(parts[2]), int(parts[3])
        salt = base64.b64decode(parts[4])
        expected = base64.b64decode(parts[5])
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=len(expected))
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


# Symmetric encryption for sensitive guest IDs & stored integration secrets
def _get_fernet() -> Fernet:
    raw = settings.ENCRYPTION_KEY or settings.effective_secret_key
    key = base64.urlsafe_b64encode(hashlib.sha256(raw.encode("utf-8")).digest())
    return Fernet(key)


def encrypt_secret(plaintext: str) -> str:
    if not plaintext:
        return ""
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    if not ciphertext:
        return ""
    try:
        return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return ""


def mask_sensitive(value: str, visible_tail: int = 4) -> str:
    if not value:
        return ""
    if len(value) <= visible_tail:
        return "*" * len(value)
    return f"{'*' * max(4, len(value) - visible_tail)}{value[-visible_tail:]}"


# JWT access/refresh tokens
def create_access_token(
    subject: str,
    roles: list[str],
    permissions: list[str],
    session_jti: Optional[str] = None,
    expires_minutes: Optional[int] = None,
) -> tuple[str, str, datetime]:
    jti = session_jti or str(uuid4())
    exp = datetime.now(timezone.utc) + timedelta(minutes=expires_minutes or settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": subject,
        "jti": jti,
        "type": "access",
        "roles": roles,
        "perms": permissions,
        "iat": datetime.now(timezone.utc),
        "exp": exp,
    }
    token = jwt.encode(payload, settings.effective_secret_key, algorithm=ALGORITHM)
    return token, jti, exp


def decode_token(token: str) -> Dict[str, Any]:
    try:
        return jwt.decode(token, settings.effective_secret_key, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired. Please sign in again.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token.")


def verify_hmac_sha256(payload_bytes: bytes, signature: str, secret: str) -> bool:
    if not secret or not signature:
        return False
    cleaned = signature.replace("sha256=", "").strip()
    expected = hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, cleaned)


def generate_secure_token(prefix: str = "hos") -> str:
    return f"{prefix}_{secrets.token_urlsafe(24)}"


# Lightweight in-memory rate limiter (replaced by Redis sliding window when REDIS_URL is live)
class RateLimiter:
    def __init__(self, limit_per_minute: int = 240):
        self.limit = limit_per_minute
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    def check(self, key: str) -> bool:
        now = time.time()
        window_start = now - 60.0
        dq = self._hits[key]
        while dq and dq[0] < window_start:
            dq.popleft()
        if len(dq) >= self.limit:
            return False
        dq.append(now)
        return True


rate_limiter = RateLimiter(limit_per_minute=settings.RATE_LIMIT_PER_MINUTE)


# FastAPI authentication & RBAC dependencies
def get_user_permissions(employee) -> Set[str]:
    perms: Set[str] = set()
    for role in employee.roles:
        for perm in role.permissions:
            perms.add(perm.code)
        if role.name in ("Hotel Owner",):
            perms.add("*")
    return perms


def get_current_user(
    request: Request,
    token: Optional[str] = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    from app.models import Employee, Role, UserSession

    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:].strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_token(token)
    employee_id = payload.get("sub")
    jti = payload.get("jti")
    if not employee_id or not jti:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token payload.")

    sess = db.execute(select(UserSession).where(UserSession.jti == jti)).scalar_one_or_none()
    if sess is None or sess.revoked_at is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session revoked or expired.")
    if sess.expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired.")

    emp = (
        db.execute(
            select(Employee)
            .options(joinedload(Employee.roles).joinedload(Role.permissions))
            .where(Employee.id == employee_id)
        )
        .unique()
        .scalar_one_or_none()
    )
    if not emp or not emp.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account is inactive or missing.")

    emp._current_jti = jti
    emp._permissions_cache = get_user_permissions(emp)
    return emp


def has_permission(user, permission_code: str) -> bool:
    perms = getattr(user, "_permissions_cache", None)
    if perms is None:
        perms = get_user_permissions(user)
    return "*" in perms or permission_code in perms


def require_permission(permission_code: str) -> Callable:
    def _checker(user=Depends(get_current_user)):
        if not has_permission(user, permission_code):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: requires '{permission_code}'.",
            )
        return user

    return _checker


def require_any_permission(*permission_codes: str) -> Callable:
    def _checker(user=Depends(get_current_user)):
        if any(has_permission(user, code) for code in permission_codes):
            return user
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Permission denied: requires one of {list(permission_codes)}.",
        )

    return _checker
