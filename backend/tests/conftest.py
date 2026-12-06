"""Shared Pytest fixtures for backend unit and API tests."""

import os

# Isolate automated tests from developer .env overrides before importing app modules.
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["APP_ENV"] = "test"

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.v1.routes.evaluation import get_storage_service as get_evaluation_storage
from app.api.v1.routes.exports import get_storage_service as get_exports_storage
from app.api.v1.routes.jobs import get_storage_service as get_jobs_storage
from app.api.v1.routes.projects import get_storage_service as get_projects_storage
from app.api.v1.routes.resumes import get_storage_service as get_resumes_storage
from app.core.rate_limit import rate_limiter
from app.db.database import create_engine_for_url, get_db
from app.db.models import Base
from app.main import create_app
from app.services.storage import StorageService


@pytest.fixture(autouse=True)
def _reset_rate_limiter() -> None:
    """Clear in-memory rate limits between tests for deterministic execution."""
    rate_limiter.reset()


@pytest.fixture()
async def test_db_session(tmp_path: Path) -> AsyncGenerator[AsyncSession, None]:
    """Yield an isolated async SQLite session with foreign keys enabled."""
    db_file = tmp_path / "test.db"
    engine = create_engine_for_url(f"sqlite+aiosqlite:///{db_file}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session

    await engine.dispose()


@pytest.fixture()
def test_storage(tmp_path: Path) -> StorageService:
    """Return an isolated temporary StorageService."""
    storage = StorageService(base_path=tmp_path / "storage")
    storage.ensure_base_dirs()
    return storage


def _build_test_app(
    test_db_session: AsyncSession,
    test_storage: StorageService,
):
    app = create_app()

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield test_db_session

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_projects_storage] = lambda: test_storage
    app.dependency_overrides[get_resumes_storage] = lambda: test_storage
    app.dependency_overrides[get_jobs_storage] = lambda: test_storage
    app.dependency_overrides[get_exports_storage] = lambda: test_storage
    app.dependency_overrides[get_evaluation_storage] = lambda: test_storage
    return app


@pytest.fixture()
def test_app(
    test_db_session: AsyncSession,
    test_storage: StorageService,
):
    """Return a shared FastAPI test application wired to isolated DB and storage."""
    return _build_test_app(test_db_session, test_storage)


@pytest.fixture()
async def anon_client(test_app) -> AsyncGenerator[AsyncClient, None]:
    """Return an unauthenticated httpx AsyncClient wired to the FastAPI test app."""
    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
        yield client


@pytest.fixture()
async def api_client(test_app) -> AsyncGenerator[AsyncClient, None]:
    """Return an authenticated httpx AsyncClient wired to the FastAPI app."""
    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
        reg_resp = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "testuser@example.com",
                "full_name": "Test User",
                "password": "TestPassword123!",
            },
        )
        assert reg_resp.status_code == 201, reg_resp.text
        token = reg_resp.json()["access_token"]
        client.cookies.clear()
        client.headers["Authorization"] = f"Bearer {token}"
        yield client


@pytest.fixture()
async def second_user_client(test_app) -> AsyncGenerator[AsyncClient, None]:
    """Return a second isolated authenticated tenant client for IDOR testing."""
    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
        reg_resp = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "seconduser@example.com",
                "full_name": "Second User",
                "password": "TestPassword123!",
            },
        )
        assert reg_resp.status_code == 201, reg_resp.text
        token = reg_resp.json()["access_token"]
        client.cookies.clear()
        client.headers["Authorization"] = f"Bearer {token}"
        yield client
