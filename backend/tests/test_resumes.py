"""Tests for Phase 2 resume upload, validation, PDF/DOCX/OCR extraction, parsing, and editing."""

import hashlib
import io
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import docx
import pymupdf
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.routes.resumes import get_ai_router
from app.core.config import Settings
from app.db.models import ResumeAnalysis, ResumeDocument, ResumeScore
from app.services.ai.client import GeminiClient
from app.services.ai.router import AIRouter
from app.services.documents.extractor import extract_document_text
from app.services.storage import StorageService


def _build_text_pdf(lines: list[str]) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    y = 72
    for line in lines:
        page.insert_text((72, y), line, fontsize=11)
        y += 18
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _build_two_column_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    # Full-width header spanning across page middle (mid_x = 306)
    page.insert_text((180, 50), "JANE DOE - STAFF ENGINEER", fontsize=14)
    # Left column blocks
    page.insert_text((50, 120), "SKILLS", fontsize=11)
    page.insert_text((50, 145), "Python, FastAPI, SQLite", fontsize=10)
    # Right column blocks
    page.insert_text((350, 120), "EXPERIENCE", fontsize=11)
    page.insert_text((350, 145), "Lead Engineer at Acme Corp", fontsize=10)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _build_scanned_pdf() -> bytes:
    """Create a PDF containing an embedded raster image and zero embedded text."""
    doc = pymupdf.open()
    page = doc.new_page(width=300, height=300)
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 100, 100), False)
    pix.set_rect(pix.irect, (255, 255, 255))
    page.insert_image(pymupdf.Rect(50, 50, 250, 250), pixmap=pix)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _build_docx_bytes(
    paragraphs: list[str], table_rows: list[tuple[str, str]] | None = None
) -> bytes:
    document = docx.Document()
    for p in paragraphs:
        document.add_paragraph(p)
    if table_rows:
        table = document.add_table(rows=len(table_rows), cols=2)
        for idx, (col_a, col_b) in enumerate(table_rows):
            table.cell(idx, 0).text = col_a
            table.cell(idx, 1).text = col_b
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


async def _create_project(api_client: AsyncClient) -> str:
    resp = await api_client.post("/api/v1/projects", json={"title": "Phase 2 Test Project"})
    assert resp.status_code == 201
    return str(resp.json()["id"])


async def test_upload_all_supported_formats_and_preserve_originals(
    api_client: AsyncClient,
    test_db_session: AsyncSession,
    test_storage: StorageService,
) -> None:
    project_id = await _create_project(api_client)

    # 1. Markdown upload & preview
    md_bytes = b"# Jane Doe\njane@example.com\n\n## Experience\n- Built REST APIs\n"
    md_resp = await api_client.post(
        f"/api/v1/projects/{project_id}/resume/upload",
        files={"file": ("resume.md", md_bytes, "text/markdown")},
    )
    assert md_resp.status_code == 201
    assert md_resp.json()["extraction_method"] == "markdown"

    # 2. TXT upload
    txt_bytes = b"John Smith\njohn@example.com\nExperience\nSoftware Engineer - Beta Inc\n"
    txt_resp = await api_client.post(
        f"/api/v1/projects/{project_id}/resume/upload",
        files={"file": ("resume.txt", txt_bytes, "text/plain")},
    )
    assert txt_resp.status_code == 201
    assert txt_resp.json()["extraction_method"] == "text"

    # 3. DOCX upload (paragraphs + table)
    docx_bytes = _build_docx_bytes(
        ["Alice Lee", "alice@example.com", "Summary", "Backend developer"],
        table_rows=[("Python", "5 years")],
    )
    docx_resp = await api_client.post(
        f"/api/v1/projects/{project_id}/resume/upload",
        files={
            "file": (
                "resume.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert docx_resp.status_code == 201
    assert "Python | 5 years" in docx_resp.json()["extracted_text"]

    # 4. PDF upload + immutable hash verification + PDF inline preview
    pdf_bytes = _build_text_pdf(
        [
            "Jane Doe",
            "jane@example.com",
            "Experience",
            "Senior Engineer - CloudCo",
            "- Reduced p99 latency by 40%",
        ]
    )
    expected_hash = hashlib.sha256(pdf_bytes).hexdigest()
    pdf_resp = await api_client.post(
        f"/api/v1/projects/{project_id}/resume/upload",
        files={"file": ("my_resume.pdf", pdf_bytes, "application/pdf")},
    )
    assert pdf_resp.status_code == 201
    doc_data = pdf_resp.json()
    assert doc_data["extraction_method"] == "pymupdf"
    assert "Reduced p99 latency by 40%" in doc_data["extracted_text"]

    # Confirm original file on disk is byte-identical
    db_doc = (
        await test_db_session.execute(
            select(ResumeDocument).where(ResumeDocument.id == doc_data["id"])
        )
    ).scalar_one()
    stored_path = Path(db_doc.stored_path)
    assert stored_path.exists()
    assert test_storage.get_original_dir(project_id) in stored_path.parents
    assert hashlib.sha256(stored_path.read_bytes()).hexdigest() == expected_hash

    # Preview returns PDF stream
    preview_resp = await api_client.get(f"/api/v1/projects/{project_id}/resume/preview")
    assert preview_resp.status_code == 200
    assert preview_resp.headers["content-type"] == "application/pdf"
    assert preview_resp.content == pdf_bytes


async def test_upload_validation_rejects_invalid_oversized_spoofed_and_corrupt(
    api_client: AsyncClient,
) -> None:
    project_id = await _create_project(api_client)

    # Unsupported extension
    bad_ext = await api_client.post(
        f"/api/v1/projects/{project_id}/resume/upload",
        files={"file": ("malware.exe", b"MZ1234", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400
    assert bad_ext.json()["error"]["code"] == "INVALID_FILE_TYPE"

    # Empty file
    empty_resp = await api_client.post(
        f"/api/v1/projects/{project_id}/resume/upload",
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert empty_resp.status_code == 400
    assert empty_resp.json()["error"]["code"] == "EMPTY_FILE"

    # Oversized > 10 MB
    big_resp = await api_client.post(
        f"/api/v1/projects/{project_id}/resume/upload",
        files={"file": ("big.txt", b"a" * (10 * 1024 * 1024 + 1), "text/plain")},
    )
    assert big_resp.status_code == 413
    assert big_resp.json()["error"]["code"] == "FILE_TOO_LARGE"

    # Magic-byte spoofed PDF
    spoof_pdf = await api_client.post(
        f"/api/v1/projects/{project_id}/resume/upload",
        files={"file": ("fake.pdf", b"not actually a pdf", "application/pdf")},
    )
    assert spoof_pdf.status_code == 400
    assert spoof_pdf.json()["error"]["code"] == "MAGIC_BYTE_MISMATCH"

    # Corrupted PDF header
    corrupt_pdf = await api_client.post(
        f"/api/v1/projects/{project_id}/resume/upload",
        files={"file": ("broken.pdf", b"%PDF-1.7\n%%broken-body", "application/pdf")},
    )
    assert corrupt_pdf.status_code == 400
    assert corrupt_pdf.json()["error"]["code"] == "CORRUPTED_FILE"


def test_two_column_pdf_preserves_column_reading_order(tmp_path: Path) -> None:
    pdf_path = tmp_path / "two_col.pdf"
    pdf_path.write_bytes(_build_two_column_pdf())

    result = extract_document_text(pdf_path, ".pdf")
    text = result.text

    # Header first, then entire left column, then right column
    assert text.index("JANE DOE") < text.index("SKILLS") < text.index("Python, FastAPI")
    assert text.index("Python, FastAPI") < text.index("EXPERIENCE") < text.index("Lead Engineer")


async def test_scanned_pdf_triggers_ocr_or_reports_unavailable(
    api_client: AsyncClient,
) -> None:
    project_id = await _create_project(api_client)
    scanned_bytes = _build_scanned_pdf()

    # Case 1: Tesseract missing -> clear OCR_UNAVAILABLE error
    with patch("app.services.documents.extractor.shutil.which", return_value=None):
        no_ocr_resp = await api_client.post(
            f"/api/v1/projects/{project_id}/resume/upload",
            files={"file": ("scanned.pdf", scanned_bytes, "application/pdf")},
        )
    assert no_ocr_resp.status_code == 503
    assert no_ocr_resp.json()["error"]["code"] == "OCR_UNAVAILABLE"

    # Case 2: Tesseract available -> OCR succeeds and metadata records OCR page
    with (
        patch("app.services.documents.extractor.shutil.which", return_value="/usr/bin/tesseract"),
        patch(
            "app.services.documents.extractor.pytesseract.image_to_string",
            return_value="Scanned Resume\nJane Doe\nPython Developer",
        ),
    ):
        ok_resp = await api_client.post(
            f"/api/v1/projects/{project_id}/resume/upload",
            files={"file": ("scanned.pdf", scanned_bytes, "application/pdf")},
        )
    assert ok_resp.status_code == 201
    data = ok_resp.json()
    assert data["extraction_method"] == "ocr"
    assert data["processing_metadata"]["ocr_pages"] == [1]
    assert "Scanned Resume" in data["extracted_text"]


async def test_ai_parse_privacy_gate_edit_and_downstream_stale_marking(
    api_client: AsyncClient,
    test_db_session: AsyncSession,
) -> None:
    project_id = await _create_project(api_client)
    resume_text = (
        b"Jane Doe\njane@example.com\n\nSummary\nPlatform engineer.\n\n"
        b"Experience\nSenior Engineer - Acme\n- Scaled APIs\n"
    )
    upload_resp = await api_client.post(
        f"/api/v1/projects/{project_id}/resume/upload",
        files={"file": ("resume.txt", resume_text, "text/plain")},
    )
    assert upload_resp.status_code == 201
    doc_id = upload_resp.json()["id"]

    # AI parse blocked until privacy acknowledged
    blocked_resp = await api_client.post(
        f"/api/v1/projects/{project_id}/resume/parse",
        json={"use_ai": True},
    )
    assert blocked_resp.status_code == 409
    assert blocked_resp.json()["error"]["code"] == "PRIVACY_NOT_ACKNOWLEDGED"

    # Acknowledge privacy
    ack_resp = await api_client.post(f"/api/v1/projects/{project_id}/acknowledge-privacy")
    assert ack_resp.status_code == 200

    # Mock OpenRouter structured extraction
    ai_json = """{
      "contact": {"full_name": "Jane Doe", "email": "jane@example.com", "other_links": []},
      "professional_summary": "Platform engineer.",
      "experience": [{
        "id": "exp_1",
        "company": "Acme",
        "job_title": "Senior Engineer",
        "start_date": "2022-01",
        "end_date": null,
        "is_current": true,
        "location": "Remote",
        "responsibilities": ["Scaled APIs"],
        "achievements": [],
        "technologies": ["Python", "FastAPI"]
      }],
      "skills": {"categories": [{"name": "Backend", "items": ["Python"]}], "uncategorized": []},
      "projects": [],
      "education": [],
      "certifications": [],
      "achievements": [],
      "publications": [],
      "additional_sections": []
    }"""
    mock_sdk = SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(
                generate_content=AsyncMock(
                    return_value=SimpleNamespace(
                        model_version="gemini-3.5-flash-lite",
                        text=ai_json,
                        parsed=None,
                        usage_metadata=SimpleNamespace(
                            prompt_token_count=100,
                            candidates_token_count=80,
                            total_token_count=180,
                        ),
                    )
                )
            )
        )
    )
    app_settings = Settings(gemini_api_key="AIzaSyTestKey")
    mock_router = AIRouter(
        app_settings=app_settings,
        client=GeminiClient(app_settings=app_settings, sdk_client=mock_sdk),  # type: ignore[arg-type]
    )
    transport_app = api_client._transport.app  # type: ignore[attr-defined]
    transport_app.dependency_overrides[get_ai_router] = lambda: mock_router

    parse_resp = await api_client.post(
        f"/api/v1/projects/{project_id}/resume/parse",
        json={"use_ai": True},
    )
    assert parse_resp.status_code == 200
    parsed = parse_resp.json()["parsed_json"]
    assert parsed["contact"]["full_name"] == "Jane Doe"
    assert parsed["experience"][0]["company"] == "Acme"
    assert parse_resp.json()["processing_metadata"]["ai_normalized"] is True

    # Project stage advanced to parsed
    proj_resp = await api_client.get(f"/api/v1/projects/{project_id}")
    assert proj_resp.json()["current_stage"] == "parsed"

    # Seed downstream analysis and score, then edit parsed_json and verify stale flags flip
    test_db_session.add(ResumeAnalysis(project_id=project_id, document_id=doc_id, is_stale=False))
    test_db_session.add(
        ResumeScore(
            project_id=project_id,
            overall_score=75,
            categories_json=[],
            reviewer_perspectives_json={},
            full_report_json={},
            is_stale=False,
        )
    )
    await test_db_session.commit()

    parsed["professional_summary"] = "Staff platform engineer specializing in distributed APIs."
    edit_resp = await api_client.put(
        f"/api/v1/projects/{project_id}/resume/parsed",
        json={"parsed_json": parsed},
    )
    assert edit_resp.status_code == 200
    assert (
        edit_resp.json()["parsed_json"]["professional_summary"]
        == "Staff platform engineer specializing in distributed APIs."
    )
    assert (
        edit_resp.json()["enriched_profile_json"]["professional_summary"]
        == "Staff platform engineer specializing in distributed APIs."
    )

    updated_proj = (await api_client.get(f"/api/v1/projects/{project_id}")).json()
    assert updated_proj["is_analysis_stale"] is True
    assert updated_proj["is_score_stale"] is True


def test_asymmetric_sidebar_pdf_and_hyperlink_recovery(tmp_path: Path) -> None:
    """Verify asymmetric 32/68 sidebars stay ordered and clickable link URIs are recovered."""
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    page.insert_text((40, 50), "PRIYA SHARMA", fontsize=16)
    # 32% left sidebar (x ~ 40..175)
    page.insert_text((40, 110), "SKILLS", fontsize=11)
    page.insert_text((40, 130), "Python, Playwright, SQL", fontsize=9)
    page.insert_text((40, 160), "CERTIFICATIONS", fontsize=11)
    page.insert_text((40, 180), "ISTQB Foundation | 2023", fontsize=9)
    # Right main panel starting at x=210 (before mid_x=306!) extending to 560
    page.insert_text((210, 110), "EXPERIENCE", fontsize=11)
    page.insert_text(
        (210, 130),
        "Lead SDET | FinGrid Technologies | Jan 2022 - Present | Bengaluru, India",
        fontsize=10,
    )
    page.insert_text((210, 150), "- Built resilient API automation frameworks", fontsize=9)
    # Clickable hyperlink whose visible text omits the actual URI
    rect = pymupdf.Rect(40, 70, 120, 88)
    page.insert_textbox(rect, "LinkedIn Profile", fontsize=9)
    page.insert_link(
        {
            "kind": pymupdf.LINK_URI,
            "from": rect,
            "uri": "https://linkedin.com/in/priyasharma-qa",
        }
    )
    pdf_path = tmp_path / "sidebar_links.pdf"
    pdf_path.write_bytes(doc.tobytes())
    doc.close()

    extracted = extract_document_text(pdf_path, ".pdf")
    text = extracted.text
    assert text.index("SKILLS") < text.index("CERTIFICATIONS") < text.index("EXPERIENCE")
    assert "https://linkedin.com/in/priyasharma-qa" in text


def test_docx_header_and_rich_deterministic_section_parsing(tmp_path: Path) -> None:
    """Verify DOCX header extraction and accurate structured parsing across all sections."""
    document = docx.Document()
    header = document.sections[0].header
    header.paragraphs[0].text = "Rohan Kulkarni | rohan@example.org | +91 98765 43210 | Pune, India"
    document.add_paragraph("CAREER PROFILE: Staff QA architect focused on reliable platforms.")
    document.add_paragraph("TECHNICAL PROFICIENCIES: Python, FastAPI, Docker, PostgreSQL")
    document.add_paragraph("WORK HISTORY")
    document.add_paragraph("CloudScale Systems — Bengaluru, India")
    document.add_paragraph("Staff SDET | May 2021 - Present")
    document.add_paragraph("- Automated contract test suites cutting regression time by 60%.")
    document.add_paragraph("Technologies: Python, Playwright, Pytest")
    document.add_paragraph("ACADEMIC BACKGROUND")
    document.add_paragraph(
        "Pune Institute of Technology | B.Tech | Computer Engineering | 2015 - 2019 | GPA: 8.9/10"
    )
    document.add_paragraph("CERTIFICATIONS")
    document.add_paragraph(
        "AWS Certified Developer | Amazon Web Services | 2024 | Credential ID: AWS-12345"
    )
    document.add_paragraph("PUBLICATIONS")
    document.add_paragraph("Zero-Flake CI Pipelines | TestConf Journal | 2023 | https://example.org/paper")

    docx_path = tmp_path / "rich_resume.docx"
    document.save(str(docx_path))

    extracted = extract_document_text(docx_path, ".docx")
    from app.services.documents.parser import deterministic_parse_resume

    parsed = deterministic_parse_resume(extracted.text)
    assert parsed.contact.full_name == "Rohan Kulkarni"
    assert parsed.contact.email == "rohan@example.org"
    assert parsed.contact.phone and "98765" in parsed.contact.phone
    assert parsed.contact.location == "Pune, India"
    assert "Staff QA architect" in (parsed.professional_summary or "")
    assert "Python" in parsed.skills.uncategorized
    assert len(parsed.experience) == 1
    assert parsed.experience[0].company == "CloudScale Systems"
    assert parsed.experience[0].job_title == "Staff SDET"
    assert parsed.experience[0].is_current is True
    assert parsed.experience[0].start_date == "May 2021"
    assert "Playwright" in parsed.experience[0].technologies
    assert len(parsed.education) == 1
    assert parsed.education[0].gpa == "8.9/10"
    assert parsed.education[0].degree == "B.Tech"
    assert len(parsed.certifications) == 1
    assert parsed.certifications[0].credential_id == "AWS-12345"
    assert len(parsed.publications) == 1
    assert parsed.publications[0].title == "Zero-Flake CI Pipelines"
