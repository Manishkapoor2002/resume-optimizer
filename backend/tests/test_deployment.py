"""Tests for cloud PostgreSQL URLs, proxy IPs, ephemeral recovery, and SPA mode."""

from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.rate_limit import resolve_client_ip
from app.db.database import check_database_health, normalize_async_database_url
from app.db.models import GeneratedDocument, ResumeDocument
from app.main import create_app
from app.services.storage import StorageService


def test_normalize_async_database_url_handles_neon_pooler_and_sslmode() -> None:
    neon_pooled = (
        "postgres://neondb_owner:secret@ep-cool-host-pooler.us-east-2.aws.neon.tech/"
        "neondb?sslmode=require&channel_binding=require"
    )
    normalized, connect_args, is_sqlite = normalize_async_database_url(neon_pooled)
    assert is_sqlite is False
    assert normalized == (
        "postgresql+asyncpg://neondb_owner:secret@ep-cool-host-pooler.us-east-2.aws.neon.tech/neondb"
    )
    assert connect_args["ssl"] == "require"
    assert connect_args["statement_cache_size"] == 0

    neon_direct = (
        "postgresql://neondb_owner:secret@ep-direct.us-east-2.aws.neon.tech/"
        "neondb?sslmode=verify-full"
    )
    direct_url, direct_args, direct_sqlite = normalize_async_database_url(neon_direct)
    assert direct_sqlite is False
    assert direct_url == (
        "postgresql+asyncpg://neondb_owner:secret@ep-direct.us-east-2.aws.neon.tech/neondb"
    )
    assert direct_args == {"ssl": "verify-full"}

    sqlite_url, sqlite_args, is_sqlite_flag = normalize_async_database_url(
        "sqlite+aiosqlite:///./data/resume_optimizer.db"
    )
    assert is_sqlite_flag is True
    assert sqlite_url == "sqlite+aiosqlite:///./data/resume_optimizer.db"
    assert sqlite_args == {}


def test_resolve_client_ip_supports_cidr_and_wildcard(monkeypatch: pytest.MonkeyPatch) -> None:
    class _Client:
        def __init__(self, host: str) -> None:
            self.host = host

    class _Request:
        def __init__(self, host: str, forwarded: str) -> None:
            self.client = _Client(host)
            self.headers = {"x-forwarded-for": forwarded}

    monkeypatch.setattr(settings, "trusted_proxies", ["10.0.0.0/8", "100.64.0.0/10"])
    assert resolve_client_ip(_Request("10.24.5.9", "203.0.113.42, 10.24.5.9")) == "203.0.113.42"
    assert resolve_client_ip(_Request("192.0.2.5", "203.0.113.42")) == "192.0.2.5"

    monkeypatch.setattr(settings, "trusted_proxies", ["*"])
    assert resolve_client_ip(_Request("172.16.0.5", "198.51.100.7")) == "198.51.100.7"


async def test_check_database_health_works_on_sqlite(test_db_session: AsyncSession) -> None:
    connected, fk_enabled = await check_database_health(test_db_session)
    assert connected is True
    assert fk_enabled is True


@pytest.mark.asyncio
async def test_ephemeral_disk_recovery_for_uploaded_and_exported_pdfs(
    api_client: AsyncClient,
    test_db_session: AsyncSession,
    test_storage: StorageService,
) -> None:
    """Missing files on ephemeral container disks recover transparently from database state."""
    proj_resp = await api_client.post(
        "/api/v1/projects",
        json={"title": "Cloud Recovery Test", "target_role": "Backend Engineer"},
    )
    assert proj_resp.status_code == 201
    project_id = proj_resp.json()["id"]

    await api_client.post(f"/api/v1/projects/{project_id}/acknowledge-privacy")

    fixture_pdf = Path(__file__).parent / "fixtures" / "text.pdf"
    upload_resp = await api_client.post(
        f"/api/v1/projects/{project_id}/resume/upload",
        files={"file": ("resume.pdf", fixture_pdf.read_bytes(), "application/pdf")},
    )
    assert upload_resp.status_code == 201

    doc = (
        await test_db_session.execute(
            select(ResumeDocument).where(ResumeDocument.project_id == project_id)
        )
    ).scalar_one()
    assert doc.file_content is not None
    stored_file = Path(doc.stored_path)
    assert stored_file.exists()
    stored_file.unlink()
    assert not stored_file.exists()

    recovered_preview = await api_client.get(f"/api/v1/projects/{project_id}/resume/preview")
    assert recovered_preview.status_code == 200
    assert recovered_preview.headers["content-type"].startswith("application/pdf")
    assert stored_file.exists()

    await api_client.post(f"/api/v1/projects/{project_id}/resume/parse", json={"use_ai": False})

    # Seed an approved version by updating parsed resume then calling restore/update?
    # Better: insert a ResumeVersion directly or use existing flow via fixtures.
    from app.db.models import ResumeVersion

    version = ResumeVersion(
        project_id=project_id,
        version_number=1,
        structured_json=doc.parsed_json or {"contact": {"full_name": "Alex Rivera"}},
        markdown_content="# Alex Rivera\n\n## Professional Summary\n\nBackend Engineer.",
        change_summary_json=[],
        approval_status="approved",
    )
    test_db_session.add(version)
    await test_db_session.commit()
    await test_db_session.refresh(version)

    export_resp = await api_client.post(
        f"/api/v1/projects/{project_id}/exports/generate",
        json={
            "version_id": version.id,
            "template_id": "classic_professional",
            "page_size": "letter",
            "ats_mode": True,
        },
    )
    assert export_resp.status_code == 201
    export_id = export_resp.json()["id"]

    exp_rec = (
        await test_db_session.execute(
            select(GeneratedDocument).where(GeneratedDocument.id == export_id)
        )
    ).scalar_one()
    pdf_on_disk = test_storage.get_exports_dir(project_id) / Path(exp_rec.pdf_path).name
    assert pdf_on_disk.exists()
    pdf_on_disk.unlink()
    assert not pdf_on_disk.exists()

    recovered_export = await api_client.get(
        f"/api/v1/projects/{project_id}/exports/{export_id}/pdf?download=true"
    )
    assert recovered_export.status_code == 200
    assert recovered_export.headers["content-type"].startswith("application/pdf")
    assert recovered_export.content.startswith(b"%PDF")
    assert pdf_on_disk.exists()


@pytest.mark.asyncio
async def test_serve_frontend_spa_keeps_api_and_storage_routes_isolated(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dist_dir = tmp_path / "dist"
    (dist_dir / "assets").mkdir(parents=True)
    (dist_dir / "index.html").write_text("<html><body>SPA Shell</body></html>", encoding="utf-8")
    (dist_dir / "assets" / "app.js").write_text("console.log('ok');", encoding="utf-8")

    monkeypatch.setattr(settings, "serve_frontend", True)
    monkeypatch.setattr(settings, "frontend_dist_dir", dist_dir)
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(
        settings,
        "auth_secret_key",
        "production-secret-key-at-least-32-characters-long",
    )

    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="https://app.test") as client:
        root_resp = await client.get("/")
        assert root_resp.status_code == 200
        assert "SPA Shell" in root_resp.text

        route_resp = await client.get("/projects/abc-123")
        assert route_resp.status_code == 200
        assert "SPA Shell" in route_resp.text

        asset_resp = await client.get("/assets/app.js")
        assert asset_resp.status_code == 200
        assert "console.log('ok')" in asset_resp.text

        assert (await client.get("/storage/projects")).status_code == 404
        assert (await client.get("/api/v1/does-not-exist")).status_code == 404
        assert (await client.get("/docs")).status_code == 404
