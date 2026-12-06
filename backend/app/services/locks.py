"""Per-project asynchronous operation locking to prevent duplicate concurrent AI runs."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from app.core.errors import OperationInProgressError


class ProjectLockManager:
    """In-memory per-project lock registry guarding long-running mutations."""

    def __init__(self) -> None:
        self._locks: dict[str, asyncio.Lock] = {}

    def _get_lock(self, project_id: str) -> asyncio.Lock:
        lock = self._locks.get(project_id)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[project_id] = lock
        return lock

    @asynccontextmanager
    async def acquire(self, project_id: str, operation: str = "operation") -> AsyncIterator[None]:
        """Acquire a non-blocking lock for the given project, or raise 409 conflict."""
        lock = self._get_lock(project_id)
        if lock.locked():
            raise OperationInProgressError(project_id=project_id, operation=operation)
        async with lock:
            yield


project_lock_manager = ProjectLockManager()
