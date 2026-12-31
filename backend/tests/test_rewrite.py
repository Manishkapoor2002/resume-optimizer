"""Tests for Phase 7 resume rewriting, Markdown<->JSON sync, regeneration, and approval."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.routes.rewrite import get_ai_router
from app.core.config import Settings
from app.core.errors import AppError
from app.db.models import ResumeVersion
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
from app.services.ai.client import GeminiClient
from app.services.ai.router import AIRouter
from app.services.resume_markdown import markdown_to_structured, structured_to_markdown


def test_markdown_structured_round_trip_and_validation_errors() -> None:
    parsed = ParsedResume(
        contact=ContactInfo(
            full_name="Jane Doe",
            email="jane@example.com",
            phone="+1-555-234-5678",
            location="Seattle, WA",
            linkedin="https://linkedin.com/in/janedoe",
            github="https://github.com/janedoe",
        ),
        professional_summary="Senior backend engineer specializing in distributed Python APIs.",
        experience=[
            ExperienceItem(
                id="exp_1",
                company="CloudCo",
                job_title="Senior Engineer",
                start_date="2022-01",
                end_date=None,
                is_current=True,
                location="Remote",
                responsibilities=["Reduced API p95 latency by 45% across 10k req/s."],
                technologies=["Python", "FastAPI", "Redis"],
            )
        ],
        skills=SkillsSection(
            categories=[SkillCategory(name="Backend", items=["Python", "FastAPI"])],
            uncategorized=["Docker"],
        ),
        projects=[
            ProjectItem(
                id="proj_1",
                name="Resume Optimizer",
                role="Creator",
                highlights=["Built local-first ATS pipeline."],
                technologies=["FastAPI", "React"],
            )
        ],
        education=[
            EducationItem(
                id="edu_1",
                institution="State University",
                degree="BS",
                field_of_study="Computer Science",
                start_date="2016",
                end_date="2020",
                gpa="3.9",
            )
        ],
        certifications=[
            CertificationItem(name="AWS Solutions Architect", issuer="AWS", date="2024")
        ],
        achievements=["Published open-source async cache library."],
    )

    md = structured_to_markdown(parsed)
    assert "# Jane Doe" in md
    assert "## Professional Summary" in md
    assert "## Skills" in md
    assert "## Work Experience" in md
    assert "### Senior Engineer — CloudCo | Jan 2022 \u2013 Present | Remote" in md

    round_tripped = markdown_to_structured(md)
    assert round_tripped.contact.full_name == "Jane Doe"
    assert round_tripped.contact.email == "jane@example.com"
    assert round_tripped.experience[0].company == "CloudCo"
    assert round_tripped.experience[0].start_date == "Jan 2022"
    assert round_tripped.experience[0].is_current is True
    assert round_tripped.experience[0].technologies == ["Python", "FastAPI", "Redis"]
    assert round_tripped.skills.categories[0].name == "Backend"
    assert round_tripped.education[0].gpa == "3.9"
    assert round_tripped.certifications[0].issuer == "AWS"
    assert round_tripped.achievements == ["Published open-source async cache library."]

    # Verify mixed input date notations normalize uniformly
    mixed_md = md.replace("Jan 2022 \u2013 Present", "01/2022 - Present").replace("2024", "May '24")
    mixed_parsed = markdown_to_structured(mixed_md)
    assert mixed_parsed.experience[0].start_date == "Jan 2022"
    assert mixed_parsed.certifications[0].date == "May 2024"

    with pytest.raises(AppError) as exc_info:
        markdown_to_structured("Missing top heading\n\n## Summary\nHi")
    assert exc_info.value.code == "MARKDOWN_SYNC_ERROR"


async def test_rewrite_sync_section_regen_restore_and_approval_gate(
    api_client: AsyncClient,
    test_db_session: AsyncSession,
) -> None:
    proj_resp = await api_client.post(
        "/api/v1/projects",
        json={"title": "Rewrite Flow", "target_role": "Backend Engineer"},
    )
    project_id = proj_resp.json()["id"]

    resume_bytes = (
        b"Jane Doe\njane@example.com\n\nSummary\nBackend engineer.\n\n"
        b"Experience\nSenior Engineer - CloudCo\n- Worked on API development.\n"
    )
    await api_client.post(
        f"/api/v1/projects/{project_id}/resume/upload",
        files={"file": ("resume.txt", resume_bytes, "text/plain")},
    )
    await api_client.post(f"/api/v1/projects/{project_id}/acknowledge-privacy")

    rewrite_payload = {
        "structured_json": {
            "contact": {
                "full_name": "Jane Doe",
                "email": "[EMAIL_REDACTED]",
                "phone": None,
                "location": None,
                "linkedin": None,
                "github": None,
                "portfolio": None,
                "other_links": [],
            },
            "professional_summary": "Backend engineer experienced in high-throughput Python APIs.",
            "experience": [
                {
                    "id": "exp_1",
                    "company": "CloudCo",
                    "job_title": "Senior Engineer",
                    "start_date": "2022-01",
                    "end_date": None,
                    "is_current": True,
                    "location": "Remote",
                    "responsibilities": [
                        "Engineered FastAPI REST endpoints serving production traffic."
                    ],
                    "achievements": [],
                    "technologies": ["Python", "FastAPI"],
                }
            ],
            "skills": {"categories": [], "uncategorized": ["Python", "FastAPI"]},
            "projects": [],
            "education": [],
            "certifications": [],
            "achievements": [],
            "publications": [],
            "additional_sections": [],
        },
        "change_summary": [
            {
                "section": "experience",
                "item_id": "exp_1",
                "original_content": "Worked on API development.",
                "revised_content": "Engineered FastAPI REST endpoints serving production traffic.",
                "reason": "Replaced weak verb with active ownership.",
                "improvement_achieved": "Clearer technical scope.",
            }
        ],
    }

    regen_payload = {
        "section_data": "Principal backend engineer focused on resilient FastAPI platforms.",
        "change_summary": [
            {
                "section": "professional_summary",
                "item_id": "summary",
                "original_content": "Backend engineer experienced in high-throughput Python APIs.",
                "revised_content": (
                    "Principal backend engineer focused on resilient FastAPI platforms."
                ),
                "reason": "Sharpened positioning.",
                "improvement_achieved": "Stronger headline summary.",
            }
        ],
    }

    mock_create = AsyncMock(
        side_effect=[
            SimpleNamespace(
                model_version="gemini-4-hydrogen",
                text=json.dumps(rewrite_payload),
                parsed=None,
                usage_metadata=SimpleNamespace(
                    prompt_token_count=200, candidates_token_count=180, total_token_count=380
                ),
            ),
            SimpleNamespace(
                model_version="gemini-4-hydrogen",
                text=json.dumps(regen_payload),
                parsed=None,
                usage_metadata=SimpleNamespace(
                    prompt_token_count=100, candidates_token_count=60, total_token_count=160
                ),
            ),
        ]
    )
    mock_sdk = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=mock_create))
    )
    app_settings = Settings(gemini_api_key="AIzaSyTestKey")
    mock_router = AIRouter(
        app_settings=app_settings,
        client=GeminiClient(app_settings=app_settings, sdk_client=mock_sdk),  # type: ignore[arg-type]
    )
    transport_app = api_client._transport.app  # type: ignore[attr-defined]
    transport_app.dependency_overrides[get_ai_router] = lambda: mock_router

    # Confirm the facts used by the mock rewrite before generation.
    verified = dict(rewrite_payload["structured_json"])
    verified["contact"] = {"full_name": "Jane Doe", "email": "jane@example.com"}
    verified_response = await api_client.put(
        f"/api/v1/projects/{project_id}/resume/parsed", json={"parsed_json": verified}
    )
    assert verified_response.status_code == 200

    # 1. Generate v1 (general resume)
    gen_resp = await api_client.post(
        f"/api/v1/projects/{project_id}/versions/generate",
        json={"job_description_id": None, "include_pending_proposals": False},
    )
    assert gen_resp.status_code == 201
    v1 = gen_resp.json()
    assert v1["version_number"] == 1
    assert v1["approval_status"] == "draft"
    # Local email restored
    assert v1["structured_json"]["contact"]["email"] == "jane@example.com"
    assert "[jane@example.com](mailto:jane@example.com)" in v1["markdown_content"]

    # 2. Approve v1
    app_resp = await api_client.post(f"/api/v1/projects/{project_id}/versions/{v1['id']}/approve")
    assert app_resp.status_code == 200
    assert app_resp.json()["approval_status"] == "approved"

    # 3. Direct Markdown edit syncs structured_json AND resets approval_status to draft
    edited_md = v1["markdown_content"].replace(
        "Engineered FastAPI REST endpoints serving production traffic.",
        "Architected FastAPI REST endpoints with strict Pydantic validation.",
    )
    edit_resp = await api_client.put(
        f"/api/v1/projects/{project_id}/versions/{v1['id']}",
        json={"mode": "markdown", "markdown_content": edited_md},
    )
    assert edit_resp.status_code == 200
    edited = edit_resp.json()
    assert edited["approval_status"] == "draft"
    assert (
        edited["structured_json"]["experience"][0]["responsibilities"][0]
        == "Architected FastAPI REST endpoints with strict Pydantic validation."
    )

    # 4. Regenerate professional_summary -> creates v2 preserving v1's manual experience edit
    regen_resp = await api_client.post(
        f"/api/v1/projects/{project_id}/versions/{v1['id']}/regenerate-section",
        json={"section": "professional_summary", "instructions": "Make it crisp"},
    )
    assert regen_resp.status_code == 201
    v2 = regen_resp.json()
    assert v2["version_number"] == 2
    assert v2["parent_version_id"] == v1["id"]
    assert (
        v2["structured_json"]["professional_summary"]
        == "Principal backend engineer focused on resilient FastAPI platforms."
    )
    assert (
        v2["structured_json"]["experience"][0]["responsibilities"][0]
        == "Architected FastAPI REST endpoints with strict Pydantic validation."
    )

    # 5. Restore v1 -> creates v3
    rest_resp = await api_client.post(f"/api/v1/projects/{project_id}/versions/{v1['id']}/restore")
    assert rest_resp.status_code == 201
    assert rest_resp.json()["version_number"] == 3

    versions = (
        (
            await test_db_session.execute(
                select(ResumeVersion).where(ResumeVersion.project_id == project_id)
            )
        )
        .scalars()
        .all()
    )
    assert len(versions) == 3
