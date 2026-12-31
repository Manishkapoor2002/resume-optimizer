"""Tests for Phase 8 Jinja2 HTML preview, WeasyPrint PDF export, PyMuPDF QA, and downloads."""

from io import BytesIO
from pathlib import Path

import pymupdf  # type: ignore[import-untyped]
import pytest
from docx import Document as DocxDocument
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import hash_password
from app.db.models import ResumeProject, ResumeVersion, User
from app.schemas.document import (
    CertificationItem,
    ContactInfo,
    EducationItem,
    ExperienceItem,
    ParsedResume,
    ProjectItem,
    SkillCategory,
    SkillsSection,
)
from app.services.pdf_generator import generate_resume_pdf
from app.services.pdf_qa import inspect_generated_pdf
from app.services.resume_markdown import structured_to_markdown
from app.services.storage import StorageService


def _build_sample_resume(*, include_script: bool = False) -> ParsedResume:
    summary = (
        "Staff backend engineer scaling distributed Python APIs and Kubernetes data pipelines."
    )
    if include_script:
        summary += " <script>alert(1)</script>"
    return ParsedResume(
        contact=ContactInfo(
            full_name="Jane Doe",
            email="jane@example.com",
            phone="+1-555-234-5678",
            location="Seattle, WA",
            linkedin="linkedin.com/in/janedoe",
            github="github.com/janedoe",
        ),
        professional_summary=summary,
        skills=SkillsSection(
            categories=[
                SkillCategory(name="Languages", items=["Python", "Go", "SQL"]),
                SkillCategory(name="Systems", items=["FastAPI", "PostgreSQL", "Kafka", "Redis"]),
            ],
            uncategorized=["Docker", "Kubernetes"],
        ),
        experience=[
            ExperienceItem(
                id="exp-1",
                company="CloudCo",
                job_title="Staff Backend Engineer",
                start_date="2022-01",
                is_current=True,
                location="Remote",
                responsibilities=[
                    "Architected low-latency FastAPI microservices serving 12,000 req/s.",
                    "Reduced PostgreSQL query latency by 48% through index and batch tuning.",
                ],
                technologies=["Python", "FastAPI", "PostgreSQL"],
            )
        ],
        projects=[
            ProjectItem(
                id="proj-1",
                name="StreamRouter",
                role="Lead Maintainer",
                date_range="2024",
                description="Built deterministic event routing worker in Python and Redis.",
                highlights=["Handled 50k events/min at 99.98% delivery SLA."],
                technologies=["Python", "Redis"],
            )
        ],
        education=[
            EducationItem(
                id="edu-1",
                institution="University of Washington",
                degree="B.S.",
                field_of_study="Computer Science",
                start_date="2015",
                end_date="2019",
            )
        ],
        certifications=[
            CertificationItem(
                name="AWS Solutions Architect",
                issuer="Amazon Web Services",
                date="2023",
            )
        ],
    )


async def _seed_project_and_version(
    session: AsyncSession,
    *,
    approval_status: str = "draft",
    include_script: bool = False,
) -> tuple[ResumeProject, ResumeVersion, ParsedResume]:
    parsed = _build_sample_resume(include_script=include_script)
    markdown = structured_to_markdown(parsed)
    owner = (await session.execute(select(User).limit(1))).scalar_one_or_none()
    if owner is None:
        owner = User(
            email="exports-seed@example.com",
            full_name="Seed Owner",
            password_hash=hash_password("StrongPass123!"),
        )
        session.add(owner)
        await session.flush()

    project = ResumeProject(
        owner_id=owner.id,
        title="Backend Optimization",
        target_role="Staff Backend Engineer",
        target_seniority="Staff",
        current_stage="rewritten",
    )
    session.add(project)
    await session.flush()

    version = ResumeVersion(
        project_id=project.id,
        version_number=1,
        structured_json=parsed.model_dump(mode="json"),
        markdown_content=markdown,
        change_summary_json=[],
        approval_status=approval_status,
    )
    session.add(version)
    await session.commit()
    return project, version, parsed


@pytest.mark.asyncio
async def test_templates_preview_escapes_html_and_approval_gate_blocks_draft(
    api_client: AsyncClient,
    test_db_session: AsyncSession,
) -> None:
    tpl_resp = await api_client.get("/api/v1/exports/templates")
    assert tpl_resp.status_code == 200
    templates = tpl_resp.json()["templates"]
    assert {t["id"] for t in templates} == {
        "classic_professional",
        "modern_technical",
        "executive_professional",
        "software_engineer",
        "tech_lead",
        "product_manager",
        "data_analyst",
        "fresher_entry",
        "experienced_pro",
    }

    project, version, _ = await _seed_project_and_version(
        test_db_session, approval_status="draft", include_script=True
    )

    preview_resp = await api_client.post(
        f"/api/v1/projects/{project.id}/exports/preview",
        json={
            "version_id": version.id,
            "template_id": "modern_technical",
            "page_size": "a4",
            "ats_mode": False,
        },
    )
    assert preview_resp.status_code == 200
    html = preview_resp.json()["html_content"]
    assert "Jane Doe" in html
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    # Strict single-column ATS checks (Rule 1, Rule 3, Rule 4)
    assert "<table" not in html.lower()
    assert "<img" not in html.lower()
    assert "flex: 1 1 45%" not in html
    assert "<h2>Skills</h2>" in html
    assert "<h2>Work Experience</h2>" in html
    assert "Jan 2022 \u2013 Present" in html
    assert "font-size: 10.5pt;" in html
    plain_text = preview_resp.json()["plain_text_preview"]
    assert "WORK EXPERIENCE" in plain_text
    assert "SKILLS" in plain_text

    # Custom section order reorders both HTML and plain-text ATS preview
    reordered_resp = await api_client.post(
        f"/api/v1/projects/{project.id}/exports/preview",
        json={
            "version_id": version.id,
            "template_id": "fresher_entry",
            "page_size": "letter",
            "ats_mode": True,
            "section_order": ["skills", "education", "experience"],
        },
    )
    assert reordered_resp.status_code == 200
    reordered_html = reordered_resp.json()["html_content"]
    assert reordered_html.index("<h2>Skills</h2>") < reordered_html.index(
        "<h2>Work Experience</h2>"
    )
    reordered_txt = reordered_resp.json()["plain_text_preview"]
    assert reordered_txt.index("SKILLS") < reordered_txt.index("WORK EXPERIENCE")

    draft_gen = await api_client.post(
        f"/api/v1/projects/{project.id}/exports/generate",
        json={
            "version_id": version.id,
            "template_id": "classic_professional",
            "page_size": "letter",
            "ats_mode": True,
        },
    )
    assert draft_gen.status_code == 409
    assert draft_gen.json()["error"]["code"] == "VERSION_NOT_APPROVED"


@pytest.mark.asyncio
async def test_generate_pdf_qa_across_templates_sizes_and_downloads(
    api_client: AsyncClient,
    test_db_session: AsyncSession,
    test_storage: StorageService,
) -> None:
    project, version, _ = await _seed_project_and_version(
        test_db_session, approval_status="approved"
    )

    combos = [
        ("classic_professional", "letter", True),
        ("modern_technical", "a4", False),
        ("executive_professional", "letter", True),
    ]
    created_ids: list[str] = []

    for template_id, page_size, ats_mode in combos:
        resp = await api_client.post(
            f"/api/v1/projects/{project.id}/exports/generate",
            json={
                "version_id": version.id,
                "template_id": template_id,
                "page_size": page_size,
                "ats_mode": ats_mode,
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        created_ids.append(data["id"])
        assert data["qa_status"] == "passed"
        qa = data["qa_report"]
        assert qa["page_count"] >= 1
        assert qa["page_dimensions_ok"] is True
        assert qa["selectable_text"] is True
        assert qa["word_recall_ratio"] >= 0.95
        assert qa["fonts_embedded_ok"] is True
        assert qa["clipped_blocks_count"] == 0
        assert qa["overlapping_blocks_count"] == 0

    exports_dir = test_storage.get_exports_dir(project.id)
    assert len(list(exports_dir.glob("*.pdf"))) == 3

    list_resp = await api_client.get(f"/api/v1/projects/{project.id}/exports")
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 3

    target_id = created_ids[0]
    pdf_resp = await api_client.get(
        f"/api/v1/projects/{project.id}/exports/{target_id}/pdf?download=true"
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert "attachment" in pdf_resp.headers["content-disposition"]
    assert pdf_resp.content.startswith(b"%PDF-")

    md_resp = await api_client.get(f"/api/v1/projects/{project.id}/exports/{target_id}/markdown")
    assert md_resp.status_code == 200
    assert "text/markdown" in md_resp.headers["content-type"]
    assert "# Jane Doe" in md_resp.text

    ver_md_resp = await api_client.get(
        f"/api/v1/projects/{project.id}/exports/versions/{version.id}/markdown"
    )
    assert ver_md_resp.status_code == 200
    assert Path(test_storage.get_exports_dir(project.id)).exists()
    assert "# Jane Doe" in ver_md_resp.text
    assert "## Skills" in ver_md_resp.text
    assert "## Work Experience" in ver_md_resp.text

    # Editing the live version must not change historical export downloads.
    version.markdown_content = "# Changed after export\n"
    version.structured_json = {"contact": {"full_name": "Changed after export"}}
    await test_db_session.commit()
    frozen_md = await api_client.get(f"/api/v1/projects/{project.id}/exports/{target_id}/markdown")
    assert "# Jane Doe" in frozen_md.text
    assert "Changed after export" not in frozen_md.text

    # Verify text-based single-column DOCX export (Rule 5)
    docx_resp = await api_client.get(f"/api/v1/projects/{project.id}/exports/{target_id}/docx")
    assert docx_resp.status_code == 200
    assert "wordprocessingml.document" in docx_resp.headers["content-type"]
    docx_doc = DocxDocument(BytesIO(docx_resp.content))
    assert len(docx_doc.tables) == 0
    assert docx_doc.sections[0].header.paragraphs[0].text == ""
    docx_text = "\n".join(p.text for p in docx_doc.paragraphs if p.text.strip())
    assert "Jane Doe" in docx_text
    assert "SKILLS" in docx_text
    assert "WORK EXPERIENCE" in docx_text
    assert "Jan 2022 \u2013 Present" in docx_text

    ver_docx_resp = await api_client.get(
        f"/api/v1/projects/{project.id}/exports/versions/{version.id}/docx"
    )
    assert ver_docx_resp.status_code == 200
    ver_docx_doc = DocxDocument(BytesIO(ver_docx_resp.content))
    assert len(ver_docx_doc.tables) == 0


def test_pdf_qa_flags_sparse_overflow_and_missing_text() -> None:
    resume = _build_sample_resume()

    blank_doc = pymupdf.open()
    blank_doc.new_page(width=612, height=792)
    blank_bytes = blank_doc.tobytes()
    blank_doc.close()

    report, status = inspect_generated_pdf(blank_bytes, resume, "letter")
    assert status == "failed"
    assert report.selectable_text is False
    assert report.word_recall_ratio == 0.0

    sparse_doc = pymupdf.open()
    p1 = sparse_doc.new_page(width=612, height=792)
    p1.insert_text((72, 72), "Jane Doe Python Go SQL FastAPI PostgreSQL Kafka Redis")
    p2 = sparse_doc.new_page(width=612, height=792)
    p2.insert_text((72, 72), "Trailing bullet line only.")
    sparse_bytes = sparse_doc.tobytes()
    sparse_doc.close()

    sparse_report, sparse_status = inspect_generated_pdf(sparse_bytes, resume, "letter")
    assert sparse_report.sparse_last_page is True
    assert sparse_report.page_count == 2
    assert any("single-page" in err.lower() for err in sparse_report.errors)
    assert sparse_status == "failed"


def test_generate_pdf_adapts_layout_to_fit_single_page(tmp_path: Path) -> None:
    dense_resume = ParsedResume(
        contact=ContactInfo(
            full_name="Morgan Patel",
            email="morgan.patel@example.com",
            phone="+1-555-398-4410",
            location="Austin, TX",
            linkedin="linkedin.com/in/morganpatel",
            github="github.com/morganpatel",
        ),
        professional_summary=(
            "Staff distributed systems engineer with 10+ years architecting fault-tolerant "
            "Python, Go, and Kubernetes infrastructure supporting 150k+ requests per second "
            "across global cloud regions with strict observability and cost efficiency."
        ),
        skills=SkillsSection(
            categories=[
                SkillCategory(name="Languages", items=["Python", "Go", "SQL", "TypeScript"]),
                SkillCategory(
                    name="Infrastructure",
                    items=["Kubernetes", "PostgreSQL", "Kafka", "Redis", "Terraform", "gRPC"],
                ),
            ]
        ),
        experience=[
            ExperienceItem(
                id=f"exp-{i}",
                company=f"CloudScale Systems {i}",
                job_title="Senior Backend Engineer",
                start_date=f"20{17 + i}-01",
                end_date=f"20{18 + i}-12" if i < 4 else None,
                is_current=(i == 4),
                location="Remote",
                responsibilities=[
                    "Architected asynchronous ingestion pipelines reducing tail latency by 42% "
                    "across 80M daily production requests and multi-region failover clusters.",
                    "Automated CI/CD deployment gates and schema checks cutting release "
                    "rollbacks by 65% across 18 microservices.",
                    "Optimized PostgreSQL connection pooling and partitioning saving $180k/yr "
                    "in managed compute overhead.",
                    "Mentored 6 engineers through architecture reviews, observability rollouts, "
                    "and incident response improvements.",
                ],
                technologies=["Python", "FastAPI", "PostgreSQL", "Kafka", "Kubernetes"],
            )
            for i in range(1, 5)
        ],
        projects=[
            ProjectItem(
                id="proj-1",
                name="ZeroDowntime Migrator",
                role="Lead Author",
                date_range="2024",
                highlights=[
                    "Built online table shadow-copy tool transferring 12TB with zero packet loss."
                ],
                technologies=["Go", "PostgreSQL"],
            )
        ],
        education=[
            EducationItem(
                id="edu-1",
                institution="University of Texas at Austin",
                degree="B.S.",
                field_of_study="Computer Science",
                start_date="2012",
                end_date="2016",
            )
        ],
        certifications=[
            CertificationItem(name="Certified Kubernetes Administrator (CKA)", issuer="CNCF")
        ],
    )

    uncalibrated = generate_resume_pdf(
        dense_resume,
        tmp_path / "uncalibrated.pdf",
        template_id="classic_professional",
        page_size="letter",
        ats_mode=True,
        single_page=False,
    )
    uncal_report, _ = inspect_generated_pdf(uncalibrated, dense_resume, "letter")
    assert uncal_report.page_count >= 2

    single_page_pdf = generate_resume_pdf(
        dense_resume,
        tmp_path / "single_page.pdf",
        template_id="classic_professional",
        page_size="letter",
        ats_mode=True,
        single_page=True,
    )
    report, status = inspect_generated_pdf(single_page_pdf, dense_resume, "letter")
    assert report.page_count == 1
    assert report.clipped_blocks_count == 0
    assert report.overlapping_blocks_count == 0
    assert report.word_recall_ratio >= 0.95
    assert status == "passed"


def test_pdf_renders_clickable_safe_links_and_blocks_unsafe_schemes(tmp_path: Path) -> None:
    import pymupdf

    from app.schemas.document import ProjectItem
    from app.services.pdf_generator import render_resume_html

    resume = ParsedResume(
        contact=ContactInfo(
            full_name="Alex Rivera",
            email="alex@example.com",
            phone="+1-555-0199",
            location="Austin, TX",
            linkedin="https://www.linkedin.com/in/alex-rivera/",
            github="github.com/alexrivera",
            portfolio="javascript:alert(1)",
        ),
        projects=[
            ProjectItem(
                id="proj-1",
                name="OpenResume",
                technologies=["Python", "FastAPI"],
                url="https://github.com/alexrivera/openresume",
                highlights=["Built single-page ATS PDF generator."],
            )
        ],
    )

    html = render_resume_html(resume, template_id="classic_professional")
    assert 'href="mailto:alex@example.com"' in html
    assert 'href="https://www.linkedin.com/in/alex-rivera/"' in html
    assert ">LinkedIn</a>" in html
    assert 'href="https://github.com/alexrivera"' in html
    assert ">GitHub</a>" in html
    assert 'href="https://github.com/alexrivera/openresume"' in html
    assert 'href="javascript:' not in html.lower()

    pdf_bytes = generate_resume_pdf(
        resume,
        tmp_path / "links.pdf",
        template_id="classic_professional",
        page_size="letter",
    )
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        uris = {link.get("uri") for link in doc[0].get_links() if link.get("uri")}
    finally:
        doc.close()

    assert "mailto:alex@example.com" in uris
    assert "https://www.linkedin.com/in/alex-rivera/" in uris
    assert "https://github.com/alexrivera" in uris
    assert "https://github.com/alexrivera/openresume" in uris


def test_contact_links_deduplicate_and_embed_hyperlinks_in_md_and_html() -> None:
    from app.schemas.document import ContactInfo, ParsedResume
    from app.services.pdf_generator import render_resume_html
    from app.services.resume_markdown import markdown_to_structured, structured_to_markdown

    resume = ParsedResume(
        contact=ContactInfo(
            full_name="Manish Kapoor",
            email="kapoor.manish200@gmail.com",
            phone="+91 85100 04631",
            location="Delhi, India",
            linkedin="linkedin.com/in/manish-kapoor-04a423212",
            github="github.com/Manishkapoor2002",
            portfolio="https://www.linkedin.com/in/manish-kapoor-04a423212/",
            other_links=[
                "https://www.linkedin.com/in/manish-kapoor-04a423212/",
                "https://github.com/Manishkapoor2002",
                "https://learn.microsoft.com/en-us/users/manishkapoor-5477/credentials/6aa6393e641071b3",
                "https://learn.microsoft.com/en-us/users/manishkapoor-5477/credentials/6ac0fe19d011b2b4",
                "https://www.credly.com/badges/65d10f7c-69e8-436e-a867-fdb344383fcb/public_url",
            ],
        ),
        professional_summary="Cloud engineer.",
    )

    md = structured_to_markdown(resume)
    assert "[kapoor.manish200@gmail.com](mailto:kapoor.manish200@gmail.com)" in md
    assert "[LinkedIn](https://linkedin.com/in/manish-kapoor-04a423212)" in md
    assert "[GitHub](https://github.com/Manishkapoor2002)" in md
    assert "[Microsoft Learn](https://learn.microsoft.com/" in md
    assert "[Microsoft Learn (2)](https://learn.microsoft.com/" in md
    assert "[Credly](https://www.credly.com/" in md
    assert "Portfolio:" not in md
    assert "Email:" not in md
    assert md.count("manish-kapoor-04a423212") == 1
    assert md.count("Manishkapoor2002") == 1

    round_tripped = markdown_to_structured(md)
    assert round_tripped.contact.email == "kapoor.manish200@gmail.com"
    assert round_tripped.contact.phone == "+91 85100 04631"
    assert round_tripped.contact.location == "Delhi, India"
    assert round_tripped.contact.linkedin == "https://linkedin.com/in/manish-kapoor-04a423212"
    assert round_tripped.contact.github == "https://github.com/Manishkapoor2002"
    assert len(round_tripped.contact.other_links) == 3

    html = render_resume_html(resume, template_id="modern_technical", ats_mode=False)
    assert ">LinkedIn</a>" in html
    assert ">GitHub</a>" in html
    assert ">Microsoft Learn</a>" in html
    assert ">Microsoft Learn (2)</a>" in html
    assert ">Credly</a>" in html
    assert html.count("manish-kapoor-04a423212") == 1
