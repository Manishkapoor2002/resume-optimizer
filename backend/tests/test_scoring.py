"""Tests for Phase 4 hybrid scoring math, clamping, reviewer personas, and routes."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from httpx import AsyncClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.routes.scoring import get_ai_router
from app.core.config import Settings
from app.db.models import AIUsageLog, ResumeScore
from app.schemas.document import (
    ContactInfo,
    EducationItem,
    ExperienceItem,
    ParsedResume,
    SkillsSection,
)
from app.schemas.score import CANONICAL_CATEGORIES, CategoryScore, ResumeScoreReport
from app.services.ai.client import GeminiClient
from app.services.ai.router import AIRouter
from app.services.resume_analyzer import compute_deterministic_signals
from app.services.resume_scoring import compute_deterministic_subscores


def _sample_ai_score_payload(*, inflate_ai_scores: bool = False) -> dict[str, object]:
    ai_scores = {
        "ats_compatibility": 99 if inflate_ai_scores else 6,
        "professional_summary": 7,
        "work_experience": 15,
        "technical_skills": 8,
        "achievements_impact": 10,
        "formatting_readability": 4,
        "grammar_language": 2,
        "career_progression": 8,
        "overall_competitiveness": 4,
    }
    return {
        "categories": [
            {
                "key": spec.key,
                "ai_score": ai_scores[spec.key],
                "reason": f"Evaluated {spec.name} against verified resume evidence.",
                "evidence": [f"Evidence observed for {spec.name}."],
                "recommendations": [f"Improve {spec.name}."],
            }
            for spec in CANONICAL_CATEGORIES
        ],
        "reviewer_perspectives": {
            "ats_specialist": {
                "summary": "Clean standard headings with selectable text.",
                "top_findings": ["Skills could be grouped by domain."],
            },
            "technical_recruiter": {
                "summary": "Solid Python/FastAPI background aligned with backend roles.",
                "top_findings": ["Add scale context for older role."],
            },
            "hiring_manager": {
                "summary": "Strong latency win; one bullet lacks outcome.",
                "top_findings": ["Quantify API throughput where true."],
            },
        },
        "strengths": ["Clear 45% p95 latency improvement."],
        "critical_weaknesses": ["One experience bullet describes duties instead of impact."],
        "recruiter_concerns": ["Older role lacks explicit metrics."],
        "priority_improvements": [
            {
                "priority": "high",
                "category_key": "achievements_impact",
                "action": "Clarify measurable outcome on API development bullet.",
            }
        ],
    }


def test_canonical_weights_sum_to_100_and_clamp_bounds() -> None:
    assert sum(spec.max_score for spec in CANONICAL_CATEGORIES) == 100

    cat = CategoryScore(
        key="ats_compatibility",
        name="Wrong Name",
        score=999,
        max_score=999,
        deterministic_score=10,
        ai_score=99,
        reason="Test clamp",
    )
    assert cat.name == "ATS Compatibility"
    assert cat.max_score == 15
    assert cat.deterministic_score == 7
    assert cat.ai_score == 8
    assert cat.score == 15

    with pytest.raises(ValidationError):
        ResumeScoreReport(
            overall_score=50,
            categories=[cat],
            reviewer_perspectives={
                "ats_specialist": {"summary": "s", "top_findings": []},
                "technical_recruiter": {"summary": "s", "top_findings": []},
                "hiring_manager": {"summary": "s", "top_findings": []},
            },
        )


def test_deterministic_subscores_evaluate_ats_formatting_and_grammar() -> None:
    parsed = ParsedResume(
        contact=ContactInfo(full_name="Jane Doe", email="jane@example.com"),
        professional_summary="Backend engineer.",
        experience=[
            ExperienceItem(
                id="exp_1",
                company="CloudCo",
                job_title="Senior Engineer",
                start_date="2022-01",
                end_date="Present",
                is_current=True,
                responsibilities=["Built FastAPI services handling 10k req/s."],
            )
        ],
        skills=SkillsSection(uncategorized=["Python", "FastAPI", "PostgreSQL", "Docker"]),
        education=[EducationItem(id="edu_1", institution="State University", degree="BS CS")],
    )
    raw = "Jane Doe\njane@example.com\nSummary\nBackend engineer.\n" + (
        "Experience Built FastAPI services handling 10k req/s. " * 45
    )
    signals = compute_deterministic_signals(parsed, raw)
    subscores = compute_deterministic_subscores(
        parsed, raw, signals, page_count=1, extraction_method="text"
    )

    assert subscores["ats_compatibility"][0] == 7
    assert subscores["formatting_readability"][0] == 5
    assert subscores["grammar_language"][0] == 2


async def test_scoring_api_enforces_math_clamping_and_persists_report(
    api_client: AsyncClient,
    test_db_session: AsyncSession,
) -> None:
    proj_resp = await api_client.post(
        "/api/v1/projects",
        json={"title": "Scoring Test", "target_role": "Backend Engineer"},
    )
    project_id = proj_resp.json()["id"]

    resume_bytes = (
        b"Jane Doe\njane@example.com\n\nSummary\nBackend engineer.\n\n"
        b"Skills\nPython, FastAPI, PostgreSQL, Docker\n\n"
        b"Experience\nSenior Engineer - CloudCo (2022-01 - Present)\n"
        b"- Reduced p95 latency by 45% across 10k req/s.\n"
        b"- Worked on API development.\n\n"
        b"Education\nState University - BS CS\n"
    )
    await api_client.post(
        f"/api/v1/projects/{project_id}/resume/upload",
        files={"file": ("resume.txt", resume_bytes, "text/plain")},
    )

    # Blocked until privacy acknowledged
    blocked = await api_client.post(f"/api/v1/projects/{project_id}/score")
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "PRIVACY_NOT_ACKNOWLEDGED"

    await api_client.post(f"/api/v1/projects/{project_id}/acknowledge-privacy")

    # Mock AI output with deliberately inflated ats_compatibility ai_score=99 to verify clamping
    inflated_payload = _sample_ai_score_payload(inflate_ai_scores=True)
    mock_create = AsyncMock(
        return_value=SimpleNamespace(
            model_version="gemini-decision-1",
            text=json.dumps(inflated_payload),
            parsed=None,
            usage_metadata=SimpleNamespace(
                prompt_token_count=250,
                candidates_token_count=220,
                total_token_count=470,
            ),
        )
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

    score_resp = await api_client.post(f"/api/v1/projects/{project_id}/score")
    assert score_resp.status_code == 200
    body = score_resp.json()
    report = body["report"]

    assert len(report["categories"]) == 9
    ats_cat = next(c for c in report["categories"] if c["key"] == "ats_compatibility")
    # ai_score clamped to 8 max, plus deterministic score <= 7 -> max 15
    assert ats_cat["ai_score"] == 8
    assert ats_cat["score"] <= 15
    assert body["overall_score"] == report["overall_score"]
    assert report["overall_score"] == sum(c["score"] for c in report["categories"])
    assert "ats_specialist" in report["reviewer_perspectives"]
    assert "technical_recruiter" in report["reviewer_perspectives"]
    assert "hiring_manager" in report["reviewer_perspectives"]

    # Confirm stage advanced to scored and GET /score returns persisted record
    proj = (await api_client.get(f"/api/v1/projects/{project_id}")).json()
    assert proj["current_stage"] == "scored"
    assert proj["is_score_stale"] is False

    get_resp = await api_client.get(f"/api/v1/projects/{project_id}/score")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == body["id"]

    logs = (await test_db_session.execute(select(AIUsageLog))).scalars().all()
    assert any(log.task_type == "scoring" and log.success for log in logs)
    scores = (await test_db_session.execute(select(ResumeScore))).scalars().all()
    assert len(scores) == 1
