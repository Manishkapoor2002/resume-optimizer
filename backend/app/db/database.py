"""Async SQLAlchemy engine, session management, and SQLite pragmas."""

from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

from sqlalchemy import event, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings


def _ensure_sqlite_parent_dir(database_url: str) -> None:
    """Create parent directory for file-backed SQLite databases if missing."""
    url = make_url(database_url)
    if url.drivername.startswith("sqlite") and url.database and url.database != ":memory:":
        db_path = Path(url.database)
        db_path.parent.mkdir(parents=True, exist_ok=True)


def create_engine_for_url(database_url: str, *, echo: bool = False) -> AsyncEngine:
    """Create an AsyncEngine configured for SQLite WAL or pooled PostgreSQL."""
    _ensure_sqlite_parent_dir(database_url)
    url = make_url(database_url)
    is_sqlite = url.drivername.startswith("sqlite")

    engine_kwargs: dict[str, Any] = {"echo": echo, "future": True}
    if not is_sqlite:
        engine_kwargs.update(
            pool_pre_ping=True,
            pool_recycle=300,
            pool_size=5,
            max_overflow=10,
        )

    engine = create_async_engine(database_url, **engine_kwargs)

    if is_sqlite:

        @event.listens_for(engine.sync_engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA synchronous=NORMAL;")
            cursor.close()

    return engine


engine = create_engine_for_url(settings.database_url, echo=settings.database_echo)
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding an async database session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def check_database_health(session: AsyncSession) -> tuple[bool, bool]:
    """Verify database connectivity and foreign_keys pragma status."""
    await session.execute(text("SELECT 1"))
    result = await session.execute(text("PRAGMA foreign_keys"))
    fk_enabled = bool(result.scalar())
    return True, fk_enabled
