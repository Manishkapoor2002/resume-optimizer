"""Async SQLAlchemy engine, session management, SQLite pragmas, and cloud PostgreSQL support."""

from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import event, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings

_UNSUPPORTED_ASYNCPG_QUERY_PARAMS = {
    "sslmode",
    "channel_binding",
    "gssencmode",
    "target_session_attrs",
    "pgbouncer",
}


def _ensure_sqlite_parent_dir(database_url: str) -> None:
    """Create parent directory for file-backed SQLite databases if missing."""
    url = make_url(database_url)
    if url.drivername.startswith("sqlite") and url.database and url.database != ":memory:":
        db_path = Path(url.database)
        db_path.parent.mkdir(parents=True, exist_ok=True)


_POSTGRES_SCHEME_PREFIXES = (
    "postgres://",
    "postgresql://",
    "postgresql+psycopg2://",
    "postgresql+psycopg://",
)
_SSLMODE_VALUES = {"disable", "allow", "prefer", "require", "verify-ca", "verify-full"}


def _rewrite_asyncpg_scheme(database_url: str) -> str:
    cleaned = database_url.strip()
    for prefix in _POSTGRES_SCHEME_PREFIXES:
        if cleaned.startswith(prefix):
            return "postgresql+asyncpg://" + cleaned[len(prefix) :]
    return cleaned


def _extract_asyncpg_connect_args(
    hostname: str | None,
    query_items: list[tuple[str, str]],
) -> dict[str, Any]:
    query_dict = {k.lower(): v.strip().lower() for k, v in query_items}
    connect_args: dict[str, Any] = {}

    sslmode = query_dict.get("sslmode", "")
    if sslmode in _SSLMODE_VALUES:
        connect_args["ssl"] = sslmode
    elif query_dict.get("ssl") in {"true", "1", "yes"}:
        connect_args["ssl"] = "require"
    elif query_dict.get("ssl") in {"false", "0", "no"}:
        connect_args["ssl"] = "disable"

    if "-pooler" in (hostname or "").lower() or query_dict.get("pgbouncer") in {"true", "1", "yes"}:
        connect_args["statement_cache_size"] = 0
    return connect_args


def normalize_async_database_url(database_url: str) -> tuple[str, dict[str, Any], bool]:
    """Normalize SQLite or cloud PostgreSQL (Neon/Supabase/Render) URLs for async engines."""
    cleaned = _rewrite_asyncpg_scheme(database_url)
    parsed = urlsplit(cleaned)
    scheme = parsed.scheme.lower()
    if scheme.startswith("sqlite"):
        return cleaned, {}, True

    if not scheme.startswith("postgresql+asyncpg"):
        return cleaned, {}, False

    query_items = parse_qsl(parsed.query, keep_blank_values=True)
    connect_args = _extract_asyncpg_connect_args(parsed.hostname, query_items)
    filtered_query = [
        (k, v)
        for k, v in query_items
        if k.lower() not in _UNSUPPORTED_ASYNCPG_QUERY_PARAMS and k.lower() != "ssl"
    ]
    normalized = urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path, urlencode(filtered_query), parsed.fragment)
    )
    return normalized, connect_args, False


def create_engine_for_url(database_url: str, *, echo: bool = False) -> AsyncEngine:
    """Create an AsyncEngine configured for SQLite WAL/FK or serverless PostgreSQL."""
    normalized_url, connect_args, is_sqlite = normalize_async_database_url(database_url)
    if is_sqlite:
        _ensure_sqlite_parent_dir(normalized_url)
        engine = create_async_engine(normalized_url, echo=echo, future=True)

        @event.listens_for(engine.sync_engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA synchronous=NORMAL;")
            cursor.close()

        return engine

    return create_async_engine(
        normalized_url,
        echo=echo,
        future=True,
        connect_args=connect_args,
        pool_pre_ping=True,
        pool_recycle=300,
        pool_size=5,
        max_overflow=5,
    )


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
    """Verify database connectivity and foreign-key enforcement across SQLite/PostgreSQL."""
    await session.execute(text("SELECT 1"))
    dialect_name = session.get_bind().dialect.name if session.bind is not None else ""
    if dialect_name == "sqlite":
        result = await session.execute(text("PRAGMA foreign_keys"))
        fk_enabled = bool(result.scalar())
        return True, fk_enabled
    return True, True
