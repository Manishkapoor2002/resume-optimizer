"""Argon2id password hashing, JWT verification, CSRF protection, and signed download URLs."""

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import AppError
from app.core.logging import audit_event
from app.core.rate_limit import resolve_client_ip
from app.db.database import get_db
from app.db.models.user import User, UserSession

_PASSWORD_HASHER = PasswordHasher()
_JWT_ALGORITHM = "HS256"
_JWT_ISSUER = "resume-optimizer"
_JWT_AUDIENCE = "resume-optimizer-api"
_SAFE_HTTP_METHODS = {"GET", "HEAD", "OPTIONS"}


def hash_password(plain_password: str) -> str:
    """Hash a password using Argon2id."""
    return _PASSWORD_HASHER.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a password against its stored Argon2id hash."""
    try:
        return bool(_PASSWORD_HASHER.verify(password_hash, plain_password))
    except (VerificationError, InvalidHashError):
        return False


def hash_csrf_token(csrf_token: str) -> str:
    """Hash a CSRF token deterministically using SHA-256."""
    return hashlib.sha256(csrf_token.encode("utf-8")).hexdigest()


def ensure_utc(dt: datetime) -> datetime:
    """Normalize SQLite naive/aware datetimes into UTC aware datetimes."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def create_access_token(
    *,
    user_id: str,
    session_id: str,
    role: str,
    expires_delta: timedelta | None = None,
) -> str:
    """Mint a signed short-lived HS256 JWT bound to a server-side session JTI."""
    now = datetime.now(UTC)
    exp = now + (expires_delta or timedelta(minutes=settings.access_token_expire_minutes))
    payload = {
        "sub": user_id,
        "jti": session_id,
        "role": role,
        "iss": _JWT_ISSUER,
        "aud": _JWT_AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, settings.effective_auth_secret, algorithm=_JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and strictly verify signature, algorithm, issuer, audience, and claims."""
    try:
        payload = jwt.decode(
            token,
            settings.effective_auth_secret,
            algorithms=[_JWT_ALGORITHM],
            issuer=_JWT_ISSUER,
            audience=_JWT_AUDIENCE,
            options={"require": ["sub", "jti", "iss", "aud", "iat", "exp"]},
        )
    except jwt.PyJWTError as exc:
        raise AppError(
            code="INVALID_CREDENTIALS",
            message="Authentication token is invalid or expired.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            retryable=False,
        ) from exc
    return dict(payload)


def create_signed_download_token(
    *,
    user_id: str,
    project_id: str,
    export_id: str,
    ttl_seconds: int = 300,
) -> str:
    """Mint a short-lived signed download token scoped to a single exported artifact."""
    now = datetime.now(UTC)
    payload = {
        "purpose": "export_download",
        "sub": user_id,
        "project_id": project_id,
        "export_id": export_id,
        "jti": uuid.uuid4().hex,
        "iss": _JWT_ISSUER,
        "aud": _JWT_AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=ttl_seconds)).timestamp()),
    }
    return jwt.encode(payload, settings.effective_auth_secret, algorithm=_JWT_ALGORITHM)


def verify_signed_download_token(
    token: str,
    *,
    expected_project_id: str,
    expected_export_id: str,
) -> str:
    """Verify signed export download token and return authorized owner user_id."""
    try:
        payload = jwt.decode(
            token,
            settings.effective_auth_secret,
            algorithms=[_JWT_ALGORITHM],
            issuer=_JWT_ISSUER,
            audience=_JWT_AUDIENCE,
            options={"require": ["purpose", "sub", "project_id", "export_id", "exp"]},
        )
    except jwt.PyJWTError as exc:
        raise AppError(
            code="INVALID_DOWNLOAD_TOKEN",
            message="Download token is invalid or expired.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from exc

    if (
        payload.get("purpose") != "export_download"
        or payload.get("project_id") != expected_project_id
        or payload.get("export_id") != expected_export_id
    ):
        raise AppError(
            code="INVALID_DOWNLOAD_TOKEN",
            message="Download token does not match requested resource.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return str(payload["sub"])


def generate_csrf_token() -> str:
    """Generate a high-entropy CSRF token bound to the current session."""
    return secrets.token_urlsafe(32)


def _extract_raw_token(request: Request) -> tuple[str | None, bool]:
    auth_header = request.headers.get("authorization")
    if auth_header:
        parts = auth_header.split(" ", 1)
        if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
            return parts[1].strip(), False
        raise AppError(
            code="INVALID_CREDENTIALS",
            message="Malformed Authorization header.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    cookie_token = request.cookies.get(settings.session_cookie_name)
    if cookie_token:
        return cookie_token, True
    return None, False


async def authenticate_request(
    request: Request,
    db: AsyncSession,
    *,
    enforce_csrf: bool = True,
) -> tuple[User, UserSession]:
    """Authenticate caller from Bearer token or HttpOnly session cookie."""
    ip = resolve_client_ip(request)
    raw_token, used_cookie = _extract_raw_token(request)
    if not raw_token:
        raise AppError(
            code="AUTHENTICATION_REQUIRED",
            message="Authentication is required to access this resource.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    payload = decode_access_token(raw_token)
    user_id = str(payload["sub"])
    session_id = str(payload["jti"])

    session = (
        await db.execute(
            select(UserSession).where(
                UserSession.id == session_id,
                UserSession.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if session is None or session.revoked_at is not None:
        audit_event(
            "auth_denied",
            user_id=user_id,
            ip_address=ip,
            outcome="denied",
            detail="revoked",
        )
        raise AppError(
            code="SESSION_REVOKED",
            message="Session has been revoked or does not exist.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if ensure_utc(session.expires_at) <= datetime.now(UTC):
        raise AppError(
            code="SESSION_EXPIRED",
            message="Session has expired. Please sign in again.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if used_cookie and enforce_csrf and request.method.upper() not in _SAFE_HTTP_METHODS:
        csrf_header = request.headers.get("x-csrf-token") or ""
        if not csrf_header or not hmac.compare_digest(
            hash_csrf_token(csrf_header), session.csrf_token_hash
        ):
            audit_event(
                "csrf_denied",
                user_id=user_id,
                ip_address=ip,
                outcome="denied",
                detail="missing_or_mismatch",
            )
            raise AppError(
                code="CSRF_VALIDATION_FAILED",
                message="Invalid or missing CSRF token.",
                status_code=status.HTTP_403_FORBIDDEN,
            )

    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None or not user.is_active:
        raise AppError(
            code="USER_INACTIVE",
            message="User account is inactive or missing.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    return user, session


async def get_current_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> User:
    """FastAPI dependency returning the authenticated User."""
    user, _ = await authenticate_request(request, db, enforce_csrf=True)
    return user


async def require_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    """FastAPI dependency enforcing server-side admin role authorization."""
    if current_user.role != "admin":
        audit_event(
            "admin_access_denied",
            user_id=current_user.id,
            outcome="denied",
            detail=f"role={current_user.role}",
        )
        raise AppError(
            code="ADMIN_REQUIRED",
            message="Administrator privileges are required to access this resource.",
            status_code=status.HTTP_403_FORBIDDEN,
            retryable=False,
        )
    return current_user
