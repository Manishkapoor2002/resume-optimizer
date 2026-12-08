"""Tests for forgot-password and reset-password flows."""

from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.base import utc_now
from app.db.models.user import PasswordResetToken, User, UserSession


@pytest.mark.asyncio
async def test_forgot_and_reset_password_flow(
    anon_client: AsyncClient,
    test_db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent_emails: list[tuple[str, str]] = []

    async def fake_send_reset_email(to_email: str, reset_url: str) -> None:
        sent_emails.append((to_email, reset_url))

    monkeypatch.setattr(
        "app.api.v1.routes.auth.send_password_reset_email",
        fake_send_reset_email,
    )

    # 1. Anti-enumeration: unknown email still returns 200 and sends nothing
    unknown_resp = await anon_client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "nobody@example.com"},
    )
    assert unknown_resp.status_code == 200
    assert sent_emails == []

    # 2. Register user (creates an active session)
    reg_resp = await anon_client.post(
        "/api/v1/auth/register",
        json={
            "email": "reset.user@example.com",
            "full_name": "Reset User",
            "password": "OldPassword123!",
        },
    )
    assert reg_resp.status_code == 201

    user = (
        await test_db_session.execute(select(User).where(User.email == "reset.user@example.com"))
    ).scalar_one()

    # 3. Request password reset
    forgot_resp = await anon_client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "reset.user@example.com"},
    )
    assert forgot_resp.status_code == 200
    assert len(sent_emails) == 1
    to_addr, reset_url = sent_emails[0]
    assert to_addr == "reset.user@example.com"

    token = parse_qs(urlparse(reset_url).query)["token"][0]
    assert len(token) >= 16

    # Raw token must NOT be stored in DB
    token_row = (
        await test_db_session.execute(
            select(PasswordResetToken).where(PasswordResetToken.user_id == user.id)
        )
    ).scalar_one()
    assert token_row.token_hash != token
    assert token_row.used_at is None

    # 4. Complete password reset
    reset_resp = await anon_client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "NewStrongPassword123!"},
    )
    assert reset_resp.status_code == 200

    # Prior session should be revoked
    user_id = user.id
    test_db_session.expire_all()
    sessions = (
        await test_db_session.execute(select(UserSession).where(UserSession.user_id == user_id))
    ).scalars().all()
    assert all(s.revoked_at is not None for s in sessions)

    # Reusing the same token must fail
    reuse_resp = await anon_client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "AnotherPassword123!"},
    )
    assert reuse_resp.status_code == 400
    assert reuse_resp.json()["error"]["code"] == "INVALID_RESET_TOKEN"

    # Old password fails, new password succeeds
    old_login = await anon_client.post(
        "/api/v1/auth/login",
        json={"email": "reset.user@example.com", "password": "OldPassword123!"},
    )
    assert old_login.status_code == 401

    new_login = await anon_client.post(
        "/api/v1/auth/login",
        json={"email": "reset.user@example.com", "password": "NewStrongPassword123!"},
    )
    assert new_login.status_code == 200


@pytest.mark.asyncio
async def test_expired_reset_token_is_rejected(
    anon_client: AsyncClient,
    test_db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent_emails: list[tuple[str, str]] = []

    async def fake_send_reset_email(to_email: str, reset_url: str) -> None:
        sent_emails.append((to_email, reset_url))

    monkeypatch.setattr(
        "app.api.v1.routes.auth.send_password_reset_email",
        fake_send_reset_email,
    )

    await anon_client.post(
        "/api/v1/auth/register",
        json={
            "email": "expired.user@example.com",
            "full_name": "Expired User",
            "password": "OldPassword123!",
        },
    )
    await anon_client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "expired.user@example.com"},
    )
    token = parse_qs(urlparse(sent_emails[0][1]).query)["token"][0]

    user = (
        await test_db_session.execute(select(User).where(User.email == "expired.user@example.com"))
    ).scalar_one()
    token_row = (
        await test_db_session.execute(
            select(PasswordResetToken).where(PasswordResetToken.user_id == user.id)
        )
    ).scalar_one()
    token_row.expires_at = utc_now() - timedelta(minutes=1)
    await test_db_session.commit()

    resp = await anon_client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "NewStrongPassword123!"},
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "RESET_TOKEN_EXPIRED"
