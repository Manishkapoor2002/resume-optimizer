"""Database schema, Alembic migration, and foreign key cascade tests."""

import subprocess
import sys
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import hash_password
from app.db.models import AIUsageLog, ResumeDocument, ResumeProject, User


def test_alembic_upgrade_head_on_fresh_sqlite(tmp_path: Path) -> None:
    """Verify Alembic migrations run cleanly from scratch on an empty SQLite database."""
    db_path = tmp_path / "alembic_test.db"
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_bin = Path(sys.executable).parent / "alembic"

    result = subprocess.run(
        [
            str(alembic_bin),
            "-x",
            f"sqlalchemy.url=sqlite+aiosqlite:///{db_path}",
            "upgrade",
            "head",
        ],
        cwd=str(backend_dir),
        env={
            "PATH": str(Path(sys.executable).parent),
            "DATABASE_URL": f"sqlite+aiosqlite:///{db_path}",
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"Alembic failed: {result.stderr}"
    assert db_path.exists()


def test_alembic_upgrade_head_recovers_partial_ownership_migration(tmp_path: Path) -> None:
    """Verify upgrading from bd108ee7b356 handles existing projects and leftover batch tables."""
    import sqlite3

    db_path = tmp_path / "alembic_partial.db"
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_bin = Path(sys.executable).parent / "alembic"
    env = {
        "PATH": str(Path(sys.executable).parent),
        "DATABASE_URL": f"sqlite+aiosqlite:///{db_path}",
    }

    init_res = subprocess.run(
        [
            str(alembic_bin),
            "-x",
            f"sqlalchemy.url=sqlite+aiosqlite:///{db_path}",
            "upgrade",
            "bd108ee7b356",
        ],
        cwd=str(backend_dir),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert init_res.returncode == 0, init_res.stderr

    con = sqlite3.connect(db_path)
    try:
        con.execute(
            "INSERT INTO resume_projects "
            "(id, title, current_stage, is_analysis_stale, is_score_stale, created_at, updated_at) "
            "VALUES ('proj-legacy', 'Existing Resume', 'parsed', 0, 0, "
            "'2026-12-05 12:00:00', '2026-12-05 12:00:00')"
        )
        con.execute("CREATE TABLE _alembic_tmp_resume_projects (id TEXT)")
        con.commit()
    finally:
        con.close()

    upgrade_res = subprocess.run(
        [
            str(alembic_bin),
            "-x",
            f"sqlalchemy.url=sqlite+aiosqlite:///{db_path}",
            "upgrade",
            "head",
        ],
        cwd=str(backend_dir),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upgrade_res.returncode == 0, f"Alembic recovery failed: {upgrade_res.stderr}"

    con = sqlite3.connect(db_path)
    try:
        tables = {
            r[0]
            for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        assert "_alembic_tmp_resume_projects" not in tables
        owner_row = con.execute(
            "SELECT owner_id FROM resume_projects WHERE id = 'proj-legacy'"
        ).fetchone()
        assert owner_row is not None and owner_row[0]
    finally:
        con.close()


async def test_foreign_keys_and_cascade_delete(test_db_session: AsyncSession) -> None:
    """Verify PRAGMA foreign_keys=ON and cascading deletion from ResumeProject."""
    fk_res = await test_db_session.execute(text("PRAGMA foreign_keys"))
    assert fk_res.scalar() == 1

    user = User(
        email="owner@example.com",
        full_name="Owner User",
        password_hash=hash_password("StrongPass123!"),
    )
    test_db_session.add(user)
    await test_db_session.flush()

    project = ResumeProject(owner_id=user.id, title="Backend Engineer Resume")
    test_db_session.add(project)
    await test_db_session.flush()

    doc = ResumeDocument(
        project_id=project.id,
        original_filename="resume.pdf",
        stored_path="/tmp/resume.pdf",
        mime_type="application/pdf",
        file_size_bytes=1234,
    )
    usage = AIUsageLog(
        project_id=project.id,
        task_type="analysis",
        model="openai/gpt-4o-mini",
        prompt_tokens=10,
        completion_tokens=20,
        total_tokens=30,
        latency_ms=100,
        success=True,
    )
    test_db_session.add_all([doc, usage])
    await test_db_session.commit()

    await test_db_session.delete(project)
    await test_db_session.commit()

    remaining_docs = (await test_db_session.execute(select(ResumeDocument))).scalars().all()
    remaining_logs = (await test_db_session.execute(select(AIUsageLog))).scalars().all()
    assert remaining_docs == []
    assert remaining_logs == []
