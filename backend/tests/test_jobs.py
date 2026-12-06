"""Tests for Phase 6 JD paste/upload, alignment scoring math, and skill confirmations."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from httpx import AsyncClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.routes.jobs import get_ai_router
from app.core.config import Settings
from app.db.models import JobDescription, ResumeDocument
from app.schemas.job import JobAlignmentReport, UnmentionedSkillConfirmation
from app.services.ai.client import GeminiClient
from app.services.ai.router import AIRouter


def test_job_alignment_math_and_confirmation_validation() -> None:
    report = JobAlignmentReport(
        overall_alignment_score=999,  # Server recomputes from categories
        categories=[
            {
                "key": "required_skills",
                "name": "Wrong",
                "score": 99,  # Clamped to 40
                "max_score": 40,
                "explanation": "Strong Python/FastAPI fit.",
            },
            {
                "key": "experience_fit",
                "name": "Experience & Responsibilities Fit",
                "score": 24,
                "max_score": 30,
                "explanation": "Solid API delivery.",
            },
            {
                "key": "preferred_terminology",
                "name": "Preferred Skills & Domain Terminology",
                "score": 12,
                "max_score": 20,
                "explanation": "Docker present; Kubernetes unmentioned.",
            },
            {
                "key": "education_certifications",
                "name": "Education & Certifications",
                "score": 8,
                "max_score": 10,
                "explanation": "BS CS degree matches.",
            },
        ],
    )
    assert report.categories[0].score == 40
    assert report.overall_alignment_score == 40 + 24 + 12 + 8

    with pytest.raises(ValidationError):
        UnmentionedSkillConfirmation(
            requirement_id="req_2",
            requirement="Kubernetes",
            decision="confirmed",
            user_context="   ",
        )


async def test_jd_paste_upload_analyze_confirmations_and_delete(
    api_client: AsyncClient,
    test_db_session: AsyncSession,
) -> None:
    proj_resp = await api_client.post("/api/v1/projects", json={"title": "JD Match Project"})
    project_id = proj_resp.json()["id"]

    resume_bytes = (
        b"Jane Doe\njane@example.com\n\nSummary\nBackend engineer.\n\n"
        b"Skills\nPython, FastAPI, PostgreSQL\n\n"
        b"Experience\nSenior Engineer - CloudCo\n- Built async FastAPI microservices.\n"
    )
    up_resp = await api_client.post(
        f"/api/v1/projects/{project_id}/resume/upload",
        files={"file": ("resume.txt", resume_bytes, "text/plain")},
    )
    doc_id = up_resp.json()["id"]
    original_parsed = up_resp.json()["parsed_json"]

    # 1. Paste JD
    paste_resp = await api_client.post(
        f"/api/v1/projects/{project_id}/jobs",
        json={
            "title": "Senior Backend Engineer",
            "company": "Acme AI",
            "raw_text": (
                "We are looking for a Senior Backend Engineer skilled in Python, FastAPI, "
                "PostgreSQL, and Kubernetes for distributed APIs."
            ),
        },
    )
    assert paste_resp.status_code == 201
    pasted_job_id = paste_resp.json()["id"]

    # 2. Upload second JD as Markdown
    jd_md = (
        b"# Staff Platform Engineer\n\nRequirements:\n"
        b"- Python & FastAPI\n- Kubernetes\n- 5+ years backend systems\n"
    )
    upload_jd_resp = await api_client.post(
        f"/api/v1/projects/{project_id}/jobs/upload",
        files={"file": ("staff_jd.md", jd_md, "text/markdown")},
        data={"company": "BetaCloud"},
    )
    assert upload_jd_resp.status_code == 201
    assert upload_jd_resp.json()["source_type"] == "uploaded"
    uploaded_job_id = upload_jd_resp.json()["id"]

    # 3. Privacy gate before JD matching
    blocked = await api_client.post(f"/api/v1/projects/{project_id}/jobs/{pasted_job_id}/analyze")
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "PRIVACY_NOT_ACKNOWLEDGED"

    await api_client.post(f"/api/v1/projects/{project_id}/acknowledge-privacy")

    # 4. Mock JD extraction + alignment report
    extracted_jd = {
        "job_title": "Senior Backend Engineer",
        "company": "Acme AI",
        "seniority_level": "Senior",
        "required_skills": ["Python", "FastAPI", "PostgreSQL"],
        "preferred_skills": ["Kubernetes"],
        "technologies": ["Python", "FastAPI", "PostgreSQL", "Kubernetes"],
        "experience_requirements": ["Distributed APIs"],
        "responsibilities": ["Design scalable backend services"],
        "industry_terminology": ["Microservices"],
        "education_certifications": [],
    }
    alignment_json = {
        "overall_alignment_score": 82,
        "categories": [
            {
                "key": "required_skills",
                "name": "Required Skills & Technologies",
                "score": 36,
                "max_score": 40,
                "explanation": "Python, FastAPI, and PostgreSQL verified.",
            },
            {
                "key": "experience_fit",
                "name": "Experience & Responsibilities Fit",
                "score": 25,
                "max_score": 30,
                "explanation": "Async FastAPI microservices directly demonstrated.",
            },
            {
                "key": "preferred_terminology",
                "name": "Preferred Skills & Domain Terminology",
                "score": 13,
                "max_score": 20,
                "explanation": "Kubernetes not demonstrated in resume.",
            },
            {
                "key": "education_certifications",
                "name": "Education & Certifications",
                "score": 8,
                "max_score": 10,
                "explanation": "No mandatory degree blocker.",
            },
        ],
        "requirement_matches": [
            {
                "id": "req_1",
                "requirement": "Python & FastAPI",
                "category": "required_skills",
                "importance": "required",
                "status": "strong_match",
                "evidence": ["exp_1: Built async FastAPI microservices."],
                "recommendation": None,
            },
            {
                "id": "req_2",
                "requirement": "Kubernetes",
                "category": "preferred_terminology",
                "importance": "preferred",
                "status": "not_demonstrated",
                "evidence": [],
                "recommendation": "Confirm if you deployed services on Kubernetes.",
            },
        ],
        "keyword_placement_suggestions": ["Include 'Distributed APIs' in summary if accurate."],
        "experience_prioritization": ["Lead with FastAPI microservices bullet."],
        "genuine_gaps": ["Kubernetes"],
        "skill_confirmations": [],
    }

    mock_create = AsyncMock(
        side_effect=[
            SimpleNamespace(
                model_version="gemini-3.8-flash",
                text=json.dumps(extracted_jd),
                parsed=None,
                usage_metadata=SimpleNamespace(
                    prompt_token_count=100, candidates_token_count=80, total_token_count=180
                ),
            ),
            SimpleNamespace(
                model_version="gemini-3.8-flash",
                text=json.dumps(alignment_json),
                parsed=None,
                usage_metadata=SimpleNamespace(
                    prompt_token_count=150, candidates_token_count=130, total_token_count=280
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

    analyze_resp = await api_client.post(
        f"/api/v1/projects/{project_id}/jobs/{pasted_job_id}/analyze"
    )
    assert analyze_resp.status_code == 200
    body = analyze_resp.json()
    assert body["alignment_score"] == 82
    assert body["parsed_requirements"]["job_title"] == "Senior Backend Engineer"
    assert body["alignment_report"]["requirement_matches"][1]["status"] == "not_demonstrated"

    # 5. Confirm unmentioned skill without mutating original resume
    conf_resp = await api_client.put(
        f"/api/v1/projects/{project_id}/jobs/{pasted_job_id}/confirmations",
        json={
            "confirmations": [
                {
                    "requirement_id": "req_2",
                    "requirement": "Kubernetes",
                    "decision": "confirmed",
                    "user_context": "Deployed FastAPI containers to EKS Kubernetes clusters.",
                }
            ]
        },
    )
    assert conf_resp.status_code == 200
    assert conf_resp.json()["alignment_report"]["skill_confirmations"][0]["decision"] == "confirmed"

    # Confirm original resume remains unchanged
    db_doc = (
        await test_db_session.execute(select(ResumeDocument).where(ResumeDocument.id == doc_id))
    ).scalar_one()
    assert db_doc.parsed_json == original_parsed

    # 6. Delete uploaded JD while keeping pasted JD
    del_resp = await api_client.delete(f"/api/v1/projects/{project_id}/jobs/{uploaded_job_id}")
    assert del_resp.status_code == 204
    remaining_jobs = (
        (
            await test_db_session.execute(
                select(JobDescription).where(JobDescription.project_id == project_id)
            )
        )
        .scalars()
        .all()
    )
    assert len(remaining_jobs) == 1
