"""Exponential backoff retry policy for transient Gemini API failures."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

from app.core.errors import AppError
from app.core.logging import get_logger

T = TypeVar("T")
logger = get_logger(__name__)


def is_retryable_exception(exc: Exception) -> bool:
    """Return True if an exception represents a transient retryable provider failure."""
    if isinstance(exc, AppError):
        return exc.retryable
    status_code = getattr(exc, "status_code", None)
    return isinstance(status_code, int) and (status_code == 429 or status_code >= 500)


async def retry_async(
    fn: Callable[[], Awaitable[T]],
    *,
    max_retries: int = 3,
    base_delay_seconds: float = 0.5,
    max_delay_seconds: float = 8.0,
) -> T:
    """Execute an async callable with exponential backoff on transient failures."""
    attempt = 0
    while True:
        try:
            return await fn()
        except Exception as exc:
            if attempt >= max_retries or not is_retryable_exception(exc):
                raise
            delay = min(base_delay_seconds * (2**attempt), max_delay_seconds)
            attempt += 1
            logger.warning(
                "Retrying transient Gemini API failure",
                attempt=attempt,
                max_retries=max_retries,
                delay_seconds=delay,
                error_type=type(exc).__name__,
                error_code=getattr(exc, "code", None),
                status_code=getattr(exc, "status_code", None),
            )
            await asyncio.sleep(delay)
