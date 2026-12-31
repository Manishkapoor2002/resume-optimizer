"""Tests for Phase 9 final PDF evaluation, before/after comparison deltas, and JD alignment."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.routes.evaluation import get_ai_router
from app.core.auth import hash_password
from app.db.models import (
    GeneratedDocument,
    JobDescription,
    ResumeProject,
    ResumeScore,
    ResumeVersion,
    User,
)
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
from app.schemas.job import (
    AlignmentCategoryScore,
    JobAlignmentReport,
    ParsedJobDescription,
    RequirementMatch,
)
from app.schemas.score import (
    CANONICAL_CATEGORIES,
    AICategoryAssessment,
    AIScoreRawOutput,
    CategoryScore,
    PriorityImprovement,
    ResumeScoreReport,
    ReviewerPerspective,
    ReviewerPerspectives,
)
from app.services.ai.model_config import AITask
from app.services.ai.router import AIRouter
from app.services.pdf_generator import generate_resume_pdf
from app.services.pdf_qa import inspect_generated_pdf
from app.services.resume_markdown import structured_to_markdown
from app.services.storage import StorageService


def _build_resume() -> ParsedResume:
    return ParsedResume(
        contact=ContactInfo(
            full_name="Jane Doe",
            email="jane@example.com",
            phone="+1-555-234-5678",
            location="Seattle, WA",
            github="github.com/janedoe",
        ),
        professional_summary=(
            "Staff backend engineer scaling distributed Python APIs and Kubernetes data systems."
        ),
        skills=SkillsSection(
            categories=[
                SkillCategory(name="Languages", items=["Python", "Go", "SQL"]),
                SkillCategory(name="Platform", items=["FastAPI", "PostgreSQL", "Kafka", "Redis"]),
            ],
            uncategorized=["Kubernetes", "Docker"],
        ),
        experience=[
            ExperienceItem(
                id="exp-1",
                company="CloudCo",
                job_title="Staff Backend Engineer",
                start_date="2021-03",
                is_current=True,
                location="Remote",
                responsibilities=[
                    "Architected low-latency FastAPI microservices serving 12,000 req/s.",
                    "Cut PostgreSQL query p95 latency by 48% via index redesign and batching.",
                ],
                technologies=["Python", "FastAPI", "PostgreSQL"],
            )
        ],
        projects=[
            ProjectItem(
                id="proj-1",
                name="StreamRouter",
                role="Creator",
                date_range="2024",
                description="Built reliable event routing engine handling 50k events/min.",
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
            CertificationItem(name="AWS Solutions Architect", issuer="AWS", date="2023")
        ],
    )


def _build_baseline_score_report() -> ResumeScoreReport:
    cats = []
    for spec in CANONICAL_CATEGORIES:
        det = max(0, spec.deterministic_max - 2)
        ai_val = max(0, spec.ai_max - 2)
        cats.append(
            CategoryScore(
                key=spec.key,
                name=spec.name,
                score=det + ai_val,
                max_score=spec.max_score,
                deterministic_score=det,
                ai_score=ai_val,
                reason=f"Baseline assessment for {spec.name}.",
            )
        )
    persp = ReviewerPerspective(summary="Solid baseline", top_findings=["Add more metrics."])
    return ResumeScoreReport(
        overall_score=sum(c.score for c in cats),
        max_possible_score=100,
        categories=cats,
        reviewer_perspectives=ReviewerPerspectives(
            ats_specialist=persp,
            technical_recruiter=persp,
            hiring_manager=persp,
        ),
        strengths=["Clean background"],
        critical_weaknesses=["Few quantified impacts"],
        recruiter_concerns=[],
        priority_improvements=[],
    )


def _build_final_ai_raw_output() -> AIScoreRawOutput:
    cats = [
        AICategoryAssessment(
            key=spec.key,
            ai_score=spec.ai_max,
            reason=f"Strong final performance in {spec.name}.",
            evidence=[f"Verified in generated PDF for {spec.name}."],
            recommendations=[],
        )
        for spec in CANONICAL_CATEGORIES
    ]
    persp = ReviewerPerspective(
        summary="Strong ATS readability and quantified impact.",
        top_findings=["Clear achievements and structured skills."],
    )
    return AIScoreRawOutput(
        categories=cats,
        reviewer_perspectives=ReviewerPerspectives(
            ats_specialist=persp,
            technical_recruiter=persp,
            hiring_manager=persp,
        ),
        strengths=["Quantified latency reduction and clear ownership."],
        critical_weaknesses=["Consider highlighting cross-region failover SLA."],
        recruiter_concerns=[],
        priority_improvements=[
            PriorityImprovement(
                priority="low",
                category_key="achievements_impact",
                action="Add exact uptime SLA percentage for multi-region rollout.",
            )
        ],
    )


def _build_final_jd_report() -> JobAlignmentReport:
    return JobAlignmentReport(
        overall_alignment_score=88,
        categories=[
            AlignmentCategoryScore(
                key="required_skills",
                name="Required Skills & Technologies",
                score=36,
                max_score=40,
                explanation="Strong match across Python, FastAPI, PostgreSQL.",
            ),
            AlignmentCategoryScore(
                key="experience_fit",
                name="Experience & Responsibilities Fit",
                score=26,
                max_score=30,
                explanation="Staff microservice experience directly aligns.",
            ),
            AlignmentCategoryScore(
                key="preferred_terminology",
                name="Preferred Skills & Domain Terminology",
                score=16,
                max_score=20,
                explanation="Matches distributed backend terminology.",
            ),
            AlignmentCategoryScore(
                key="education_certifications",
                name="Education & Certifications",
                score=10,
                max_score=10,
                explanation="B.S. in CS and AWS certification verified.",
            ),
        ],
        requirement_matches=[
            RequirementMatch(
                id="req_1",
                requirement="Python & FastAPI microservices",
                category="required_skills",
                importance="required",
                status="strong_match",
                evidence=["Architected low-latency FastAPI microservices."],
            )
        ],
        keyword_placement_suggestions=[],
        experience_prioritization=[],
        genuine_gaps=[],
        skill_confirmations=[],
    )


@pytest.mark.asyncio
async def test_final_evaluation_reads_real_pdf_computes_deltas_and_preserves_history(
    api_client: AsyncClient,
    test_db_session: AsyncSession,
    test_storage: StorageService,
) -> None:
    parsed = _build_resume()
    baseline_report = _build_baseline_score_report()

    owner = (await test_db_session.execute(select(User).limit(1))).scalar_one_or_none()
    if owner is None:
        owner = User(
            email="eval-seed@example.com",
            full_name="Seed Owner",
            password_hash=hash_password("StrongPass123!"),
        )
        test_db_session.add(owner)
        await test_db_session.flush()

    project = ResumeProject(
        owner_id=owner.id,
        title="Staff Backend Resume",
        target_role="Staff Backend Engineer",
        target_seniority="Staff",
        current_stage="exported",
        privacy_acknowledged_at=None,
    )
    test_db_session.add(project)
    await test_db_session.flush()

    job = JobDescription(
        project_id=project.id,
        title="Staff Backend Engineer",
        company="Example AI",
        raw_text="Need Python, FastAPI, PostgreSQL, Kubernetes.",
        source_type="pasted",
        parsed_requirements_json=ParsedJobDescription(
            job_title="Staff Backend Engineer",
            required_skills=["Python", "FastAPI", "PostgreSQL"],
        ).model_dump(mode="json"),
        alignment_score=62,
    )
    test_db_session.add(job)
    await test_db_session.flush()

    version = ResumeVersion(
        project_id=project.id,
        job_description_id=job.id,
        version_number=1,
        structured_json=parsed.model_dump(mode="json"),
        markdown_content=structured_to_markdown(parsed),
        change_summary_json=[],
        approval_status="approved",
    )
    test_db_session.add(version)
    await test_db_session.flush()

    orig_score = ResumeScore(
        project_id=project.id,
        version_id=None,
        evaluation_target="original",
        overall_score=baseline_report.overall_score,
        categories_json=[c.model_dump(mode="json") for c in baseline_report.categories],
        reviewer_perspectives_json=baseline_report.reviewer_perspectives.model_dump(mode="json"),
        full_report_json=baseline_report.model_dump(mode="json"),
        is_stale=False,
    )
    test_db_session.add(orig_score)

    pdf_path = test_storage.allocate_export_path(
        project.id, version.version_number, "classic_professional", "letter", "pdf"
    )
    pdf_bytes = generate_resume_pdf(parsed, pdf_path, "classic_professional", "letter", True)
    qa_report, qa_status = inspect_generated_pdf(pdf_bytes, parsed, "letter")

    export_row = GeneratedDocument(
        project_id=project.id,
        version_id=version.id,
        template_id="classic_professional",
        page_size="letter",
        ats_mode=True,
        pdf_path=str(pdf_path),
        qa_report_json=qa_report.model_dump(mode="json"),
        qa_status=qa_status,
    )
    test_db_session.add(export_row)
    await test_db_session.commit()

    # Privacy gate blocks evaluation before acknowledgment
    blocked_resp = await api_client.post(
        f"/api/v1/projects/{project.id}/evaluations",
        json={"export_id": export_row.id},
    )
    assert blocked_resp.status_code == 409
    assert blocked_resp.json()["error"]["code"] == "PRIVACY_NOT_ACKNOWLEDGED"

    project.privacy_acknowledged_at = datetime.now(UTC)
    await test_db_session.commit()

    mock_router = AsyncMock(spec=AIRouter)
    final_raw = _build_final_ai_raw_output()
    final_jd = _build_final_jd_report()

    async def _fake_generate_structured(**kwargs: object) -> tuple[object, object]:
        task = kwargs.get("task")
        if task == AITask.JD_MATCHING:
            return final_jd, SimpleNamespace(model="fake-jd-model")
        return final_raw, SimpleNamespace(model="fake-eval-model")

    mock_router.generate_structured.side_effect = _fake_generate_structured

    app = api_client._transport.app  # type: ignore[attr-defined]
    app.dependency_overrides[get_ai_router] = lambda: mock_router

    eval_resp = await api_client.post(
        f"/api/v1/projects/{project.id}/evaluations",
        json={"export_id": export_row.id},
    )
    assert eval_resp.status_code == 201
    data = eval_resp.json()

    assert data["original_overall_score"] == baseline_report.overall_score
    assert data["overall_score"] > baseline_report.overall_score
    assert data["overall_delta"] == data["overall_score"] - baseline_report.overall_score
    assert len(data["category_comparisons"]) == 9
    for cmp_item in data["category_comparisons"]:
        assert cmp_item["delta"] == cmp_item["final_score"] - cmp_item["original_score"]

    assert data["pdf_layout_diagnostics"]["qa_status"] == "passed"
    assert data["pdf_layout_diagnostics"]["extracted_char_count"] > 100
    assert data["pdf_layout_diagnostics"]["extraction_method"] == "pymupdf"
    assert data["jd_alignment"]["original_alignment_score"] == 62
    assert data["jd_alignment"]["final_alignment_score"] == 88
    assert data["jd_alignment"]["delta"] == 26
    assert "does not guarantee interviews" in data["disclaimer"]

    # Ensure second cycle appends without overwriting original or first evaluation
    eval_resp_2 = await api_client.post(
        f"/api/v1/projects/{project.id}/evaluations",
        json={"export_id": export_row.id},
    )
    assert eval_resp_2.status_code == 201

    list_resp = await api_client.get(f"/api/v1/projects/{project.id}/evaluations")
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 2

    # Verify original Phase 4 score row remained untouched
    orig_rows = list(
        (
            await test_db_session.execute(
                select(ResumeScore).where(
                    ResumeScore.project_id == project.id,
                    ResumeScore.evaluation_target == "original",
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(orig_rows) == 1
    assert orig_rows[0].overall_score == baseline_report.overall_score

    # A stale baseline must not appear in a new comparison.
    orig_rows[0].is_stale = True
    await test_db_session.commit()
    response = await api_client.post(
        f"/api/v1/projects/{project.id}/evaluations", json={"export_id": export_row.id}
    )
    assert response.status_code == 201
    assert response.json()["original_overall_score"] is None
    assert response.json()["overall_delta"] is None
