"""Shared FastAPI dependencies for authentication, project ownership, rate limits, and quotas."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_current_user
from app.core.config import settings
from app.core.errors import NotFoundError
from app.core.logging import audit_event
from app.core.rate_limit import enforce_rate_limit, reserve_daily_ai_quota, resolve_client_ip
from app.db.database import get_db
from app.db.models.project import ResumeProject
from app.db.models.user import User


async def get_owned_project_or_404(
    project_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ResumeProject:
    """Fetch a project strictly owned by current_user, preventing cross-tenant IDOR."""
    project = (
        await db.execute(select(ResumeProject).where(ResumeProject.id == project_id))
    ).scalar_one_or_none()
    if project is None:
        raise NotFoundError(f"Project '{project_id}' was not found.", code="PROJECT_NOT_FOUND")
    if project.owner_id != current_user.id and current_user.role != "admin":
        audit_event(
            "authorization_denied",
            user_id=current_user.id,
            resource_id=project_id,
            ip_address=resolve_client_ip(request),
            outcome="denied",
        )
        raise NotFoundError(f"Project '{project_id}' was not found.", code="PROJECT_NOT_FOUND")
    return project


@asynccontextmanager
async def ai_guardrails_context(
    request: Request,
    *,
    current_user: User,
    db: AsyncSession,
) -> AsyncIterator[User]:
    """Enforce per-user rate limit and atomic daily AI quota reservation."""
    enforce_rate_limit(
        request,
        scope="ai",
        limit=settings.rate_limit_ai_per_minute,
        user_id=current_user.id,
    )
    async with reserve_daily_ai_quota(db, current_user.id):
        yield current_user


async def enforce_ai_guardrails(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AsyncIterator[User]:
    """FastAPI dependency enforcing per-user rate limit and daily AI quota reservation."""
    async with ai_guardrails_context(request, current_user=current_user, db=db) as user:
        yield user


def enforce_general_rate_limit(
    request: Request,
    current_user: User = Depends(get_current_user),
) -> User:
    """Enforce general per-IP and per-user rate limit on protected API calls."""
    enforce_rate_limit(
        request,
        scope="general",
        limit=settings.rate_limit_general_per_minute,
        user_id=current_user.id,
    )
    return current_user
