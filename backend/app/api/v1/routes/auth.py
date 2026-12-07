"""Authentication, registration, login, and session revocation routes."""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import (
    authenticate_request,
    create_access_token,
    generate_csrf_token,
    hash_csrf_token,
    hash_password,
    verify_password,
)
from app.core.config import settings
from app.core.errors import AppError, ConflictError
from app.core.logging import audit_event
from app.core.rate_limit import enforce_rate_limit, resolve_client_ip
from app.db.database import get_db
from app.db.models.base import utc_now
from app.db.models.user import User, UserSession
from app.schemas.auth import (
    AuthSessionResponse,
    LoginRequest,
    RegisterRequest,
    UserResponse,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_auth_cookies(response: Response, access_token: str, csrf_token: str) -> None:
    max_age = settings.access_token_expire_minutes * 60
    response.set_cookie(
        key=settings.session_cookie_name,
        value=access_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.session_cookie_samesite,
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.session_cookie_samesite,
        max_age=max_age,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.session_cookie_samesite,
    )
    response.delete_cookie(
        key=settings.csrf_cookie_name,
        path="/",
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.session_cookie_samesite,
    )


async def _issue_session(
    *,
    user: User,
    request: Request,
    response: Response,
    db: AsyncSession,
) -> AuthSessionResponse:
    session_id = uuid.uuid4().hex
    csrf_token = generate_csrf_token()
    expires_at = datetime.now(UTC) + timedelta(minutes=settings.access_token_expire_minutes)
    session = UserSession(
        id=session_id,
        user_id=user.id,
        csrf_token_hash=hash_csrf_token(csrf_token),
        expires_at=expires_at,
        user_agent=(request.headers.get("user-agent") or "")[:255] or None,
        ip_address=resolve_client_ip(request),
    )
    db.add(session)
    await db.commit()

    access_token = create_access_token(
        user_id=user.id,
        session_id=session_id,
        role=user.role,
    )
    _set_auth_cookies(response, access_token, csrf_token)
    return AuthSessionResponse(
        user=UserResponse.model_validate(user),
        csrf_token=csrf_token,
        access_token=access_token,
        expires_at=expires_at,
    )


@router.post("/register", response_model=AuthSessionResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> AuthSessionResponse:
    """Create a new user account with Argon2id password hash and signed session."""
    enforce_rate_limit(request, scope="auth_register", limit=settings.rate_limit_auth_per_minute)
    normalized_email = payload.email.strip().lower()
    existing = (
        await db.execute(select(User).where(User.email == normalized_email))
    ).scalar_one_or_none()
    if existing is not None:
        raise ConflictError(
            "An account with that email already exists.",
            code="EMAIL_ALREADY_REGISTERED",
        )

    assigned_role = "admin" if normalized_email in settings.admin_emails else "user"
    user = User(
        email=normalized_email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=assigned_role,
        is_active=True,
    )
    db.add(user)
    await db.flush()
    audit_event(
        "auth_register",
        user_id=user.id,
        ip_address=resolve_client_ip(request),
        outcome="success",
    )
    return await _issue_session(user=user, request=request, response=response, db=db)


@router.post("/login", response_model=AuthSessionResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> AuthSessionResponse:
    """Verify credentials against Argon2id hash and establish an HttpOnly session."""
    enforce_rate_limit(request, scope="auth_login", limit=settings.rate_limit_auth_per_minute)
    ip = resolve_client_ip(request)
    normalized_email = payload.email.strip().lower()
    user = (
        await db.execute(select(User).where(User.email == normalized_email))
    ).scalar_one_or_none()

    if (
        user is None
        or not verify_password(payload.password, user.password_hash)
        or not user.is_active
    ):
        audit_event("auth_login_failed", ip_address=ip, outcome="denied")
        raise AppError(
            code="INVALID_CREDENTIALS",
            message="Invalid email or password.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    audit_event("auth_login_success", user_id=user.id, ip_address=ip, outcome="success")
    return await _issue_session(user=user, request=request, response=response, db=db)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Revoke the current server-side session and clear auth cookies."""
    user, session = await authenticate_request(request, db, enforce_csrf=True)
    session.revoked_at = utc_now()
    await db.commit()
    audit_event(
        "auth_logout",
        user_id=user.id,
        ip_address=resolve_client_ip(request),
        outcome="success",
    )
    _clear_auth_cookies(response)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=AuthSessionResponse)
async def get_me(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> AuthSessionResponse:
    """Return the authenticated user and refresh CSRF token if needed."""
    user, session = await authenticate_request(request, db, enforce_csrf=False)
    csrf_cookie = request.cookies.get(settings.csrf_cookie_name)
    if csrf_cookie and hash_csrf_token(csrf_cookie) == session.csrf_token_hash:
        csrf_token = csrf_cookie
    else:
        csrf_token = generate_csrf_token()
        session.csrf_token_hash = hash_csrf_token(csrf_token)
        await db.commit()
        response.set_cookie(
            key=settings.csrf_cookie_name,
            value=csrf_token,
            httponly=False,
            secure=settings.cookie_secure,
            samesite=settings.session_cookie_samesite,
            max_age=settings.access_token_expire_minutes * 60,
            path="/",
        )
    return AuthSessionResponse(
        user=UserResponse.model_validate(user),
        csrf_token=csrf_token,
        expires_at=session.expires_at,
    )
