"""Tests for Phase 5 interactive questioning, profile enrichment, and proposal approvals."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from httpx import AsyncClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.routes.feedback import get_ai_router
from app.core.config import Settings
from app.db.models import ResumeDocument, ResumeFeedback
from app.schemas.feedback import ImprovementProposal
from app.services.ai.client import GeminiClient
from app.services.ai.router import AIRouter


def test_modified_proposal_requires_user_modified_content() -> None:
    with pytest.raises(ValidationError):
        ImprovementProposal(
            id="prop_1",
            section="experience",
            target_item_id="exp_1",
            original_content="Worked on APIs.",
            problem="Generic.",
            recommended_content="Built FastAPI services.",
            status="modified",
            user_modified_content=None,
        )


async def test_feedback_qa_skip_enrichment_and_proposal_decisions(
    api_client: AsyncClient,
    test_db_session: AsyncSession,
) -> None:
    proj_resp = await api_client.post(
        "/api/v1/projects",
        json={"title": "Feedback Flow", "target_role": "Backend Engineer"},
    )
    project_id = proj_resp.json()["id"]

    resume_bytes = (
        b"Jane Doe\njane@example.com\n\nSummary\nBackend engineer.\n\n"
        b"Experience\nSenior Engineer - CloudCo\n"
        b"- Improved application performance.\n"
        b"- Worked on API development.\n"
    )
    up_resp = await api_client.post(
        f"/api/v1/projects/{project_id}/resume/upload",
        files={"file": ("resume.txt", resume_bytes, "text/plain")},
    )
    doc_id = up_resp.json()["id"]
    original_parsed = up_resp.json()["parsed_json"]

    # Blocked until privacy acknowledged
    blocked = await api_client.post(
        f"/api/v1/projects/{project_id}/feedback/questions",
        json={"follow_up": False},
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "PRIVACY_NOT_ACKNOWLEDGED"

    await api_client.post(f"/api/v1/projects/{project_id}/acknowledge-privacy")

    batch1_payload = {
        "questions": [
            {
                "id": "q_1",
                "batch_number": 1,
                "section": "experience",
                "target_item_id": "exp_1",
                "quoted_statement": "Improved application performance.",
                "question": "Which bottleneck did you resolve and what tools did you use?",
                "why_it_matters": "Adds concrete technical context.",
                "answer": None,
                "status": "pending",
            },
            {
                "id": "q_2",
                "batch_number": 1,
                "section": "experience",
                "target_item_id": "exp_1",
                "quoted_statement": "Worked on API development.",
                "question": "What was the API domain and scale?",
                "why_it_matters": "Clarifies ownership and complexity.",
                "answer": None,
                "status": "pending",
            },
        ]
    }
    batch2_payload = {
        "questions": [
            {
                "id": "q_3",
                "batch_number": 2,
                "section": "summary",
                "target_item_id": "summary",
                "quoted_statement": "Backend engineer.",
                "question": "Which primary backend domains would you like highlighted?",
                "why_it_matters": "Sharpens headline positioning.",
                "answer": None,
                "status": "pending",
            }
        ]
    }
    proposals_payload = {
        "enriched_profile": {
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
            "professional_summary": "Backend engineer focused on distributed Python APIs.",
            "experience": [
                {
                    "id": "exp_1",
                    "company": "CloudCo",
                    "job_title": "Senior Engineer",
                    "start_date": None,
                    "end_date": None,
                    "is_current": False,
                    "location": None,
                    "responsibilities": [
                        "Reduced API p95 latency using PostgreSQL indexes and Redis caching.",
                        "Worked on API development.",
                    ],
                    "achievements": [],
                    "technologies": ["PostgreSQL", "Redis"],
                }
            ],
            "skills": {"categories": [], "uncategorized": ["PostgreSQL", "Redis"]},
            "projects": [],
            "education": [],
            "certifications": [],
            "achievements": [],
            "publications": [],
            "additional_sections": [],
        },
        "proposals": [
            {
                "id": "prop_1",
                "section": "experience",
                "target_item_id": "exp_1",
                "original_content": "Improved application performance.",
                "problem": "Generic claim lacking bottleneck and technologies.",
                "recommended_content": (
                    "Optimized API latency by tuning PostgreSQL indexes and adding Redis caching."
                ),
                "user_modified_content": None,
                "required_information": ["Bottleneck", "Technologies"],
                "grounded_in_question_ids": ["q_1"],
                "priority": "high",
                "status": "pending",
            },
            {
                "id": "prop_2",
                "section": "experience",
                "target_item_id": "exp_1",
                "original_content": "Worked on API development.",
                "problem": "Responsibility without outcome.",
                "recommended_content": "Built and maintained backend REST APIs.",
                "user_modified_content": None,
                "required_information": [],
                "grounded_in_question_ids": [],
                "priority": "medium",
                "status": "pending",
            },
        ],
    }

    mock_create = AsyncMock(
        side_effect=[
            SimpleNamespace(
                model_version="gemini-3.8-flash",
                text=json.dumps(batch1_payload),
                parsed=None,
                usage_metadata=SimpleNamespace(
                    prompt_token_count=100, candidates_token_count=80, total_token_count=180
                ),
            ),
            SimpleNamespace(
                model_version="gemini-3.8-flash",
                text=json.dumps(batch2_payload),
                parsed=None,
                usage_metadata=SimpleNamespace(
                    prompt_token_count=100, candidates_token_count=60, total_token_count=160
                ),
            ),
            SimpleNamespace(
                model_version="gemini-3.8-flash",
                text=json.dumps(proposals_payload),
                parsed=None,
                usage_metadata=SimpleNamespace(
                    prompt_token_count=150, candidates_token_count=150, total_token_count=300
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

    # 1. Generate Batch 1 questions
    q1_resp = await api_client.post(
        f"/api/v1/projects/{project_id}/feedback/questions",
        json={"follow_up": False},
    )
    assert q1_resp.status_code == 200
    assert len(q1_resp.json()["questions"]) == 2

    # 2. Answer q_1 and skip q_2
    ans_resp = await api_client.put(
        f"/api/v1/projects/{project_id}/feedback/answers",
        json={
            "answers": [
                {
                    "id": "q_1",
                    "answer": "Added PostgreSQL composite indexes and Redis query caching.",
                    "status": "answered",
                },
                {"id": "q_2", "answer": None, "status": "skipped"},
            ]
        },
    )
    assert ans_resp.status_code == 200
    assert ans_resp.json()["questions"][0]["status"] == "answered"
    assert ans_resp.json()["questions"][1]["status"] == "skipped"

    # 3. Generate follow-up batch 2
    q2_resp = await api_client.post(
        f"/api/v1/projects/{project_id}/feedback/questions",
        json={"follow_up": True},
    )
    assert q2_resp.status_code == 200
    assert q2_resp.json()["current_batch"] == 2
    assert len(q2_resp.json()["questions"]) == 3
    assert q2_resp.json()["questions"][2]["id"] == "q_3"

    # 4. Generate proposals & enrich profile
    prop_resp = await api_client.post(f"/api/v1/projects/{project_id}/feedback/proposals")
    assert prop_resp.status_code == 200
    prop_data = prop_resp.json()
    assert len(prop_data["proposals"]) == 2
    assert all(p["status"] == "pending" for p in prop_data["proposals"])
    # Real contact email restored locally (not [EMAIL_REDACTED])
    assert prop_data["enriched_profile"]["contact"]["email"] == "jane@example.com"

    # Confirm original parsed_json remains untouched in DB
    db_doc = (
        await test_db_session.execute(select(ResumeDocument).where(ResumeDocument.id == doc_id))
    ).scalar_one()
    assert db_doc.parsed_json == original_parsed
    assert db_doc.enriched_profile_json != original_parsed

    # 5. Approve prop_1 (or modify) and reject prop_2
    dec_resp = await api_client.put(
        f"/api/v1/projects/{project_id}/feedback/proposals",
        json={
            "decisions": [
                {
                    "id": "prop_1",
                    "status": "modified",
                    "user_modified_content": (
                        "Cut API p95 latency via PostgreSQL indexing and Redis caching."
                    ),
                },
                {"id": "prop_2", "status": "rejected", "user_modified_content": None},
            ]
        },
    )
    assert dec_resp.status_code == 200
    assert dec_resp.json()["status"] == "completed"
    assert dec_resp.json()["proposals"][0]["status"] == "modified"
    assert (
        dec_resp.json()["proposals"][0]["user_modified_content"]
        == "Cut API p95 latency via PostgreSQL indexing and Redis caching."
    )
    assert dec_resp.json()["proposals"][1]["status"] == "rejected"

    fb_rows = (await test_db_session.execute(select(ResumeFeedback))).scalars().all()
    assert len(fb_rows) == 1
