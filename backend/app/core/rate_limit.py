"""In-memory sliding-window rate limiting and per-user daily AI quota enforcement."""

import asyncio
import ipaddress
import time
from collections import defaultdict, deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

from fastapi import Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import AppError
from app.core.logging import audit_event
from app.db.models.usage import AIUsageLog


class SlidingWindowRateLimiter:
    """Thread-safe asyncio sliding-window rate limiter keyed by scope + identifier."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._inflight_ai: dict[str, int] = defaultdict(int)
        self._quota_locks: dict[str, asyncio.Lock] = {}

    def reset(self) -> None:
        """Clear recorded hits and quota locks (primarily for isolated automated tests)."""
        self._hits.clear()
        self._inflight_ai.clear()
        self._quota_locks.clear()

    def quota_lock(self, user_id: str) -> asyncio.Lock:
        """Return the per-user asyncio lock serializing daily AI quota reservations."""
        lock = self._quota_locks.get(user_id)
        if lock is None:
            lock = asyncio.Lock()
            self._quota_locks[user_id] = lock
        return lock

    def inflight_ai(self, user_id: str) -> int:
        """Return the number of currently reserved in-flight AI calls for user_id."""
        return self._inflight_ai.get(user_id, 0)

    def increment_inflight_ai(self, user_id: str) -> None:
        """Reserve one in-flight AI quota slot."""
        self._inflight_ai[user_id] += 1

    def decrement_inflight_ai(self, user_id: str) -> None:
        """Release one in-flight AI quota slot."""
        remaining = self._inflight_ai.get(user_id, 0) - 1
        if remaining <= 0:
            self._inflight_ai.pop(user_id, None)
        else:
            self._inflight_ai[user_id] = remaining

    def check(self, key: str, *, limit: int, window_seconds: int = 60) -> None:
        """Raise 429 RATE_LIMIT_EXCEEDED if key exceeds limit inside the time window."""
        now = time.monotonic()
        cutoff = now - window_seconds
        bucket = self._hits[key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            retry_after = max(1, int(bucket[0] + window_seconds - now) + 1)
            raise AppError(
                code="RATE_LIMIT_EXCEEDED",
                message="Too many requests. Please wait before trying again.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                retryable=True,
                details={"retry_after_seconds": retry_after},
            )
        bucket.append(now)


rate_limiter = SlidingWindowRateLimiter()


def _is_trusted_proxy(peer_ip: str) -> bool:
    """Return True if peer_ip matches an explicit trusted proxy IP, CIDR, or '*'."""
    if "*" in settings.trusted_proxies:
        return True
    if peer_ip in settings.trusted_proxies:
        return True
    try:
        peer_addr = ipaddress.ip_address(peer_ip)
    except ValueError:
        return False
    for entry in settings.trusted_proxies:
        if "/" not in entry:
            continue
        try:
            if peer_addr in ipaddress.ip_network(entry, strict=False):
                return True
        except ValueError:
            continue
    return False


def resolve_client_ip(request: Request) -> str:
    """Resolve client IP from X-Forwarded-For right-to-left when behind trusted proxies."""
    peer_ip = request.client.host if request.client else "unknown"
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for and _is_trusted_proxy(peer_ip):
        hops = [hop.strip() for hop in forwarded_for.split(",") if hop.strip()]
        wildcard_proxy = "*" in settings.trusted_proxies
        for hop in reversed(hops):
            try:
                ipaddress.ip_address(hop)
            except ValueError:
                return peer_ip
            if wildcard_proxy:
                if hop not in settings.trusted_proxies:
                    return hop
            elif not _is_trusted_proxy(hop):
                return hop
    return peer_ip


def enforce_rate_limit(
    request: Request,
    *,
    scope: str,
    limit: int,
    user_id: str | None = None,
) -> None:
    """Apply rate limit check for the caller IP and optional authenticated user."""
    ip = resolve_client_ip(request)
    try:
        rate_limiter.check(f"{scope}:ip:{ip}", limit=limit)
        if user_id:
            rate_limiter.check(f"{scope}:user:{user_id}", limit=limit)
    except AppError:
        audit_event(
            "rate_limited",
            user_id=user_id,
            ip_address=ip,
            outcome="denied",
            detail=f"scope={scope}",
        )
        raise


async def enforce_daily_ai_quota(db: AsyncSession, user_id: str) -> None:
    """Fail closed when authenticated user exceeds daily AI call quota."""
    since = datetime.now(UTC) - timedelta(hours=24)
    count = (
        await db.execute(
            select(func.count(AIUsageLog.id)).where(
                AIUsageLog.user_id == user_id,
                AIUsageLog.created_at >= since,
            )
        )
    ).scalar_one()
    used = int(count or 0) + rate_limiter.inflight_ai(user_id)
    if used >= settings.ai_daily_user_quota:
        audit_event(
            "ai_quota_exceeded",
            user_id=user_id,
            outcome="denied",
            detail=f"daily_limit={settings.ai_daily_user_quota}",
        )
        raise AppError(
            code="AI_QUOTA_EXCEEDED",
            message="Daily AI usage quota reached for this account.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            retryable=False,
            details={"daily_limit": settings.ai_daily_user_quota},
        )


@asynccontextmanager
async def reserve_daily_ai_quota(db: AsyncSession, user_id: str) -> AsyncIterator[None]:
    """Atomically check and reserve an in-flight daily AI quota slot per user."""
    async with rate_limiter.quota_lock(user_id):
        await enforce_daily_ai_quota(db, user_id)
        rate_limiter.increment_inflight_ai(user_id)
    try:
        yield
    finally:
        rate_limiter.decrement_inflight_ai(user_id)
