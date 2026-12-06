"""Tests for Phase 3 deterministic/spaCy signals, PII masking, and analysis API routes."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.routes.analysis import get_ai_router
from app.core.config import Settings
from app.db.models import AIUsageLog, ResumeAnalysis
from app.schemas.document import ContactInfo, ExperienceItem, ParsedResume, SkillsSection
from app.services.ai.client import GeminiClient
from app.services.ai.router import AIRouter
from app.services.resume_analyzer import compute_deterministic_signals, mask_parsed_resume_pii


def test_deterministic_signals_and_spacy_nlp_checks() -> None:
    parsed = ParsedResume(
        contact=ContactInfo(
            full_name="Jane Doe",
            email="jane@example.com",
            phone="+1-555-234-5678",
        ),
        professional_summary="Backend engineer specializing in distributed APIs.",
        experience=[
            ExperienceItem(
                id="exp_1",
                company="CloudCo",
                job_title="Senior Engineer",
                start_date="2023-06",
                end_date="Present",
                is_current=True,
                responsibilities=[
                    "Worked on API performance improvements across core services.",
                    "Architected FastAPI services reducing p95 latency by 45% for 200k users.",
                ],
                achievements=[],
                technologies=["Python", "FastAPI"],
            ),
            ExperienceItem(
                id="exp_2",
                company="WebInc",
                job_title="Software Engineer",
                start_date="01/2020",
                end_date="09/2022",
                is_current=False,
                responsibilities=[
                    "I managed database migrations and helped with deployments.",
                    "The migration pipeline was maintained by my team every week.",
                ],
                achievements=[],
                technologies=["PostgreSQL"],
            ),
        ],
        skills=SkillsSection(uncategorized=["Python", "FastAPI", "PostgreSQL"]),
    )
    raw_text = (
        "Jane Doe\njane@example.com\n+1-555-234-5678\n"
        "Backend engineer specializing in distributed APIs.\n"
        "CloudCo Senior Engineer 2023-06 Present\n"
        "Worked on API performance improvements across core services.\n"
        "Architected FastAPI services reducing p95 latency by 45% for 200k users.\n"
        "WebInc Software Engineer 01/2020 09/2022\n"
        "I managed database migrations and helped with deployments.\n"
        "The migration pipeline was maintained by my team every week."
    )

    signals = compute_deterministic_signals(parsed, raw_text)

    assert signals.total_bullets == 4
    assert signals.quantified_bullet_count == 1
    assert len(signals.weak_verb_matches) >= 2
    assert len(signals.first_person_pronouns) >= 1
    assert len(signals.passive_voice_bullets) >= 1
    assert signals.date_format_consistent is False
    assert set(signals.date_formats_detected) == {"YYYY-MM", "MM/YYYY"}
    assert len(signals.detected_gaps) == 1
    assert signals.detected_gaps[0].duration_months == 9
    assert signals.nlp_mode == "spacy_en_core_web_sm"


def test_mask_parsed_resume_pii_redacts_email_and_phone() -> None:
    parsed = ParsedResume(
        contact=ContactInfo(
            full_name="Jane Doe",
            email="secret@example.com",
            phone="555-999-1234",
            location="Seattle, WA",
        )
    )
    masked = mask_parsed_resume_pii(parsed)
    assert masked["contact"]["email"] == "[EMAIL_REDACTED]"
    assert masked["contact"]["phone"] == "[PHONE_REDACTED]"
    assert masked["contact"]["full_name"] == "Jane Doe"


async def test_analysis_api_privacy_gate_pii_masking_and_persistence(
    api_client: AsyncClient,
    test_db_session: AsyncSession,
) -> None:
    # 1. Create project and upload resume
    proj_resp = await api_client.post(
        "/api/v1/projects",
        json={"title": "Analysis Flow", "target_role": "Backend Engineer"},
    )
    project_id = proj_resp.json()["id"]

    resume_bytes = (
        b"Jane Doe\njane.secret@example.com | 555-123-4567\n\n"
        b"Summary\nBackend engineer building Python microservices.\n\n"
        b"Experience\nSenior Engineer - CloudCo\n"
        b"- Worked on API development.\n"
        b"- Reduced latency by 35% across 10k req/s.\n"
    )
    up_resp = await api_client.post(
        f"/api/v1/projects/{project_id}/resume/upload",
        files={"file": ("resume.txt", resume_bytes, "text/plain")},
    )
    assert up_resp.status_code == 201

    # 2. Blocked until privacy acknowledged
    blocked = await api_client.post(f"/api/v1/projects/{project_id}/analysis", json={})
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "PRIVACY_NOT_ACKNOWLEDGED"

    # 3. Acknowledge privacy
    await api_client.post(f"/api/v1/projects/{project_id}/acknowledge-privacy")

    # 4. Mock OpenRouter analysis output
    sample_report = {
        "candidate_profile": {
            "headline": "Backend Software Engineer",
            "inferred_seniority": "senior",
            "primary_domain": "Backend Systems",
            "positioning_summary": "Solid API performance results paired with one generic bullet.",
        },
        "experience_summary": {
            "total_years_estimate": 4.0,
            "career_progression_notes": "Consistent progression in backend engineering.",
            "detected_gaps": [],
        },
        "technical_competencies": {
            "core_skills": ["Python", "APIs"],
            "supporting_tools": [],
            "skills_mentioned_in_experience_only": ["APIs"],
            "skills_listed_without_experience_evidence": [],
        },
        "strengths": [
            {
                "id": "str_1",
                "section": "experience",
                "item_id": "exp_1",
                "quote": "Reduced latency by 35% across 10k req/s.",
                "title": "Quantified performance impact",
                "explanation": "Clearly communicates measurable latency improvement and scale.",
            }
        ],
        "weaknesses": [
            {
                "id": "weak_1",
                "section": "experience",
                "item_id": "exp_1",
                "quote": "Worked on API development.",
                "issue_type": "responsibility_not_achievement",
                "severity": "high",
                "problem": "Describes a responsibility rather than an outcome.",
                "recommendation": (
                    "Explain the API's purpose, your contribution, and measurable impact."
                ),
            }
        ],
        "missing_information": [
            {
                "id": "miss_1",
                "section": "experience",
                "item_id": "exp_1",
                "quote": "Worked on API development.",
                "missing_detail": "API domain, scale, and frameworks used.",
                "why_it_matters": "Helps recruiters assess technical complexity.",
            }
        ],
        "improvement_opportunities": [
            {
                "id": "opp_1",
                "priority": "high",
                "section": "experience",
                "summary": "Replace passive duty phrasing with concrete engineering outcomes.",
            }
        ],
    }

    mock_create = AsyncMock(
        return_value=SimpleNamespace(
            model_version="gemini-4-hydrogen",
            text=json.dumps(sample_report),
            parsed=None,
            usage_metadata=SimpleNamespace(
                prompt_token_count=200,
                candidates_token_count=150,
                total_token_count=350,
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

    run_resp = await api_client.post(
        f"/api/v1/projects/{project_id}/analysis",
        json={"target_role": "Staff Backend Engineer", "target_seniority": "staff"},
    )
    assert run_resp.status_code == 200
    data = run_resp.json()

    assert data["is_stale"] is False
    assert data["deterministic_signals"]["total_bullets"] == 2
    assert data["analysis"]["weaknesses"][0]["quote"] == "Worked on API development."
    assert data["model_used"] == "gemini-4-hydrogen"

    # Confirm PII was masked in the prompt sent to Gemini API
    sent_prompt = mock_create.call_args.kwargs["contents"]
    assert "jane.secret@example.com" not in sent_prompt
    assert "555-123-4567" not in sent_prompt
    assert "[EMAIL_REDACTED]" in sent_prompt

    # Confirm project updated with target_role and analyzed stage
    proj = (await api_client.get(f"/api/v1/projects/{project_id}")).json()
    assert proj["target_role"] == "Staff Backend Engineer"
    assert proj["current_stage"] == "analyzed"
    assert proj["is_analysis_stale"] is False

    # Confirm GET /analysis returns persisted record & AIUsageLog recorded
    get_resp = await api_client.get(f"/api/v1/projects/{project_id}/analysis")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == data["id"]

    logs = (await test_db_session.execute(select(AIUsageLog))).scalars().all()
    assert len(logs) == 1
    assert logs[0].task_type == "analysis"

    analyses = (await test_db_session.execute(select(ResumeAnalysis))).scalars().all()
    assert len(analyses) == 1
