"""Phase 10 security, failure-mode, fixture, and performance verification tests."""

import time
from pathlib import Path

import pytest
from httpx import AsyncClient

from app.core.logging import redact_secrets
from app.schemas.document import ContactInfo, ExperienceItem, ParsedResume, SkillsSection
from app.services.documents.extractor import extract_document_text
from app.services.pdf_generator import generate_resume_pdf
from app.services.pdf_qa import inspect_generated_pdf

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.mark.asyncio
async def test_fixture_formats_extraction_failures_and_performance(
    api_client: AsyncClient,
) -> None:
    """Verify fixture uploads, error envelopes, and non-AI / extraction performance budgets."""
    proj_t0 = time.perf_counter()
    create_resp = await api_client.post(
        "/api/v1/projects",
        json={"title": "Security & Perf Project", "target_role": "Backend Engineer"},
    )
    crud_elapsed = time.perf_counter() - proj_t0
    assert create_resp.status_code == 201
    assert crud_elapsed < 0.5
    project_id = create_resp.json()["id"]

    # Valid fixtures extract cleanly under 2s budget
    for fname in ("text.pdf", "multicolumn.pdf", "sample.docx", "sample.txt", "sample.md"):
        fpath = FIXTURES_DIR / fname
        t0 = time.perf_counter()
        result = extract_document_text(fpath, fpath.suffix)
        elapsed = time.perf_counter() - t0
        assert elapsed < 2.0, f"{fname} extraction exceeded 2s budget ({elapsed:.2f}s)"
        assert "Alex Rivera" in result.text

    # Corrupt PDF returns structured envelope without crashing
    corrupt_bytes = (FIXTURES_DIR / "corrupt.pdf").read_bytes()
    corrupt_resp = await api_client.post(
        f"/api/v1/projects/{project_id}/resume/upload",
        files={"file": ("corrupt.pdf", corrupt_bytes, "application/pdf")},
    )
    assert corrupt_resp.status_code in {400, 422}
    assert "error" in corrupt_resp.json()
    assert corrupt_resp.json()["error"]["code"]

    # Empty resume returns structured error envelope
    empty_bytes = (FIXTURES_DIR / "empty.txt").read_bytes()
    empty_resp = await api_client.post(
        f"/api/v1/projects/{project_id}/resume/upload",
        files={"file": ("empty.txt", empty_bytes, "text/plain")},
    )
    assert empty_resp.status_code == 422
    assert empty_resp.json()["error"]["code"] == "EMPTY_RESUME_CONTENT"


@pytest.mark.asyncio
async def test_security_secret_redaction_storage_isolation_and_path_traversal(
    api_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify keys never leak in endpoints/logs, storage isn't exposed, and traversal fails."""
    secret_key = "sk-or-v1-test-super-secret-key-999999999"
    monkeypatch.setenv("OPENROUTER_API_KEY", secret_key)

    redacted = redact_secrets(f"Authorization: Bearer {secret_key}")
    assert secret_key not in redacted

    health_resp = await api_client.get("/api/v1/health")
    assert health_resp.status_code == 200
    assert secret_key not in health_resp.text

    models_resp = await api_client.get("/api/v1/settings/models")
    assert models_resp.status_code == 200
    assert secret_key not in models_resp.text

    # storage/ must never be exposed as an unauthenticated static mount
    static_probe = await api_client.get("/storage/projects")
    assert static_probe.status_code == 404

    # Path traversal in invalid upload or export URLs returns clean 4xx error
    proj = (
        await api_client.post("/api/v1/projects", json={"title": "Traversal Check"})
    ).json()
    traversal_resp = await api_client.get(
        f"/api/v1/projects/{proj['id']}/exports/../../secret/pdf"
    )
    assert traversal_resp.status_code in {400, 404}


def test_pdf_generation_and_qa_performance_budget(tmp_path: Path) -> None:
    """Ensure WeasyPrint PDF generation + PyMuPDF QA inspection complete well under 4 seconds."""
    resume = ParsedResume(
        contact=ContactInfo(
            full_name="Alex Rivera",
            email="alex@example.com",
            phone="555-0199",
            location="Austin, TX",
        ),
        professional_summary="Senior Python & FastAPI engineer.",
        skills=SkillsSection(uncategorized=["Python", "FastAPI", "PostgreSQL"]),
        experience=[
            ExperienceItem(
                id="exp-1",
                company="CloudScale",
                job_title="Senior Engineer",
                start_date="2021-01",
                is_current=True,
                responsibilities=["Reduced API p95 latency by 45% across production workloads."],
            )
        ],
    )
    out_pdf = tmp_path / "perf_resume.pdf"
    t0 = time.perf_counter()
    pdf_bytes = generate_resume_pdf(resume, out_pdf, "classic_professional", "letter", True)
    report, status = inspect_generated_pdf(pdf_bytes, resume, "letter")
    elapsed = time.perf_counter() - t0
    assert status == "passed"
    assert report.word_recall_ratio >= 0.95
    assert elapsed < 4.0, f"PDF + QA exceeded 4s budget ({elapsed:.2f}s)"
