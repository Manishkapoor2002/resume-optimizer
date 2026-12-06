"""Isolated FastAPI backend runner for Playwright E2E tests (mocked Gemini API only)."""

from __future__ import annotations

import atexit
import os
import shutil
import sys
import tempfile
from collections.abc import AsyncGenerator
from pathlib import Path
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

TMP_ROOT = Path(tempfile.mkdtemp(prefix="resume_opt_e2e_"))
atexit.register(lambda: shutil.rmtree(TMP_ROOT, ignore_errors=True))

os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TMP_ROOT / 'e2e.db'}"
os.environ["STORAGE_PATH"] = str(TMP_ROOT / "storage")
os.environ["CORS_ORIGINS"] = "http://127.0.0.1:5174,http://localhost:5174"

import uvicorn  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker  # noqa: E402

from app.api.v1.routes import (  # noqa: E402
    analysis,
    evaluation,
    exports,
    feedback,
    jobs,
    projects,
    resumes,
    rewrite,
    scoring,
    settings as settings_route,
)
from app.db.database import create_engine_for_url, get_db  # noqa: E402
from app.db.models import Base  # noqa: E402
from app.main import create_app  # noqa: E402
from app.schemas.analysis import (  # noqa: E402
    AnalysisStrength,
    AnalysisWeakness,
    CandidateProfile,
    ExperienceSummary,
    ImprovementOpportunity,
    MissingInformationItem,
    ResumeAnalysisReport,
    TechnicalCompetencies,
)
from app.schemas.document import (  # noqa: E402
    ContactInfo,
    EducationItem,
    ExperienceItem,
    ParsedResume,
    SkillCategory,
    SkillsSection,
)
from app.schemas.feedback import (  # noqa: E402
    FeedbackQuestion,
    ImprovementProposal,
    ProposalsAndEnrichmentAIOutput,
    QuestionBatchAIOutput,
)
from app.schemas.job import (  # noqa: E402
    AlignmentCategoryScore,
    JobAlignmentReport,
    ParsedJobDescription,
    RequirementMatch,
)
from app.schemas.score import (  # noqa: E402
    CANONICAL_CATEGORIES,
    AICategoryAssessment,
    AIScoreRawOutput,
    PriorityImprovement,
    ReviewerPerspective,
    ReviewerPerspectives,
)
from app.schemas.version import ChangeSummaryItem, RewriteAIOutput  # noqa: E402
from app.services.ai.model_config import AITask  # noqa: E402
from app.services.ai.router import AIRouter  # noqa: E402
from app.services.storage import StorageService  # noqa: E402


def _e2e_parsed_resume() -> ParsedResume:
    return ParsedResume(
        contact=ContactInfo(
            full_name="Alex Rivera",
            email="alex.rivera@example.com",
            phone="+1-555-310-9988",
            location="Austin, TX",
        ),
        professional_summary=(
            "Senior Software Engineer with 7 years scaling Python, FastAPI, and PostgreSQL APIs."
        ),
        skills=SkillsSection(
            categories=[
                SkillCategory(name="Languages", items=["Python", "TypeScript", "SQL"]),
                SkillCategory(name="Backend", items=["FastAPI", "PostgreSQL", "Redis", "Docker"]),
            ],
            uncategorized=["Kubernetes", "React"],
        ),
        experience=[
            ExperienceItem(
                id="exp_1",
                company="CloudScale Inc",
                job_title="Senior Software Engineer",
                start_date="2021-01",
                is_current=True,
                location="Austin, TX",
                responsibilities=[
                    "Cut backend API p95 latency by 45% across 15,000 req/s using Redis caching.",
                    "Built automated CI/CD checks reducing production rollbacks by 60%.",
                ],
                technologies=["Python", "FastAPI", "PostgreSQL", "Redis"],
            )
        ],
        education=[
            EducationItem(
                id="edu_1",
                institution="University of Texas at Austin",
                degree="B.S.",
                field_of_study="Computer Science",
                start_date="2014",
                end_date="2018",
            )
        ],
    )


class MockE2EAIRouter(AIRouter):
    """Deterministic Gemini AIRouter stand-in for E2E browser validation."""

    async def generate_structured(  # type: ignore[override]
        self,
        *,
        task: AITask,
        response_schema: type,
        **kwargs: object,
    ) -> tuple[object, object]:
        meta = SimpleNamespace(model="e2e-deterministic-mock")
        schema_name = response_schema.__name__

        if task == AITask.EXTRACTION:
            return _e2e_parsed_resume(), meta

        if task == AITask.ANALYSIS:
            return (
                ResumeAnalysisReport(
                    candidate_profile=CandidateProfile(
                        headline="Senior Backend Engineer",
                        inferred_seniority="senior",
                        primary_domain="Distributed Systems",
                        positioning_summary="Strong Python and API performance record.",
                    ),
                    experience_summary=ExperienceSummary(
                        total_years_estimate=7.0,
                        career_progression_notes="Consistent backend ownership.",
                    ),
                    technical_competencies=TechnicalCompetencies(
                        core_skills=["Python", "FastAPI", "PostgreSQL", "Redis"],
                        supporting_tools=["Docker", "Kubernetes"],
                    ),
                    strengths=[
                        AnalysisStrength(
                            id="str_1",
                            section="experience",
                            item_id="exp_1",
                            quote="Cut backend API p95 latency by 45%",
                            title="Quantified Latency Improvement",
                            explanation="Clear measurable latency reduction.",
                        )
                    ],
                    weaknesses=[
                        AnalysisWeakness(
                            id="weak_1",
                            section="professional_summary",
                            item_id="summary",
                            quote="Senior Software Engineer with 7 years",
                            issue_type="missing_context",
                            severity="medium",
                            problem="Summary lacks concrete throughput scale.",
                            recommendation="Highlight 15,000 req/s distributed API scale.",
                        )
                    ],
                    missing_information=[
                        MissingInformationItem(
                            id="miss_1",
                            section="experience",
                            item_id="exp_1",
                            missing_detail="Team size and architecture ownership scope.",
                            why_it_matters="Shows senior leadership depth.",
                        )
                    ],
                    improvement_opportunities=[
                        ImprovementOpportunity(
                            id="opp_1",
                            priority="high",
                            section="professional_summary",
                            summary="Add measurable throughput scale in summary.",
                        )
                    ],
                ),
                meta,
            )

        if task in {AITask.SCORING, AITask.EVALUATION}:
            is_final = task == AITask.EVALUATION
            cats = [
                AICategoryAssessment(
                    key=spec.key,
                    ai_score=spec.ai_max if is_final else max(0, spec.ai_max - 2),
                    reason=f"{'Final' if is_final else 'Initial'} review of {spec.name}.",
                    evidence=["Verified metrics and structured layout."],
                    recommendations=[] if is_final else ["Clarify team leadership scope."],
                )
                for spec in CANONICAL_CATEGORIES
            ]
            persp = ReviewerPerspective(
                summary="Clean ATS parsing and quantified engineering impact.",
                top_findings=["Latency reduction 45% clearly quantified."],
            )
            return (
                AIScoreRawOutput(
                    categories=cats,
                    reviewer_perspectives=ReviewerPerspectives(
                        ats_specialist=persp,
                        technical_recruiter=persp,
                        hiring_manager=persp,
                    ),
                    strengths=["Strong quantified latency and reliability wins."],
                    critical_weaknesses=[] if is_final else ["Add system scale context."],
                    recruiter_concerns=[],
                    priority_improvements=(
                        []
                        if is_final
                        else [
                            PriorityImprovement(
                                priority="high",
                                category_key="achievements_impact",
                                action="Highlight CI/CD rollback reduction cleanly.",
                            )
                        ]
                    ),
                ),
                meta,
            )

        if task == AITask.FEEDBACK:
            if schema_name == "QuestionBatchAIOutput":
                return (
                    QuestionBatchAIOutput(
                        questions=[
                            FeedbackQuestion(
                                id="q_1",
                                batch_number=1,
                                section="experience",
                                target_item_id="exp_1",
                                quoted_statement="Cut backend API p95 latency by 45%",
                                question="How many engineers did you mentor or coordinate on this caching rollout?",
                                why_it_matters="Clarifies senior leadership scope.",
                            )
                        ]
                    ),
                    meta,
                )
            return (
                ProposalsAndEnrichmentAIOutput(
                    enriched_profile=_e2e_parsed_resume(),
                    proposals=[
                        ImprovementProposal(
                            id="prop_1",
                            section="professional_summary",
                            target_item_id="summary",
                            original_content="Senior Software Engineer with 7 years scaling Python, FastAPI, and PostgreSQL APIs.",
                            problem="Summary lacks peak traffic metric.",
                            recommended_content=(
                                "Senior Software Engineer with 7+ years scaling distributed Python, "
                                "FastAPI, and PostgreSQL platforms handling 15,000+ req/s."
                            ),
                            priority="high",
                        )
                    ],
                ),
                meta,
            )

        if task == AITask.JD_MATCHING:
            if schema_name == "ParsedJobDescription":
                return (
                    ParsedJobDescription(
                        job_title="Staff Python Engineer",
                        company="Acme Systems",
                        required_skills=["Python", "FastAPI", "PostgreSQL", "Redis"],
                        preferred_skills=["Kubernetes"],
                    ),
                    meta,
                )
            return (
                JobAlignmentReport(
                    overall_alignment_score=86,
                    categories=[
                        AlignmentCategoryScore(
                            key="required_skills",
                            name="Required Skills & Technologies",
                            score=36,
                            max_score=40,
                            explanation="Direct Python, FastAPI, PostgreSQL, Redis match.",
                        ),
                        AlignmentCategoryScore(
                            key="experience_fit",
                            name="Experience & Responsibilities Fit",
                            score=25,
                            max_score=30,
                            explanation="Latency and reliability metrics align.",
                        ),
                        AlignmentCategoryScore(
                            key="preferred_terminology",
                            name="Preferred Skills & Domain Terminology",
                            score=16,
                            max_score=20,
                            explanation="Kubernetes verified in skills.",
                        ),
                        AlignmentCategoryScore(
                            key="education_certifications",
                            name="Education & Certifications",
                            score=9,
                            max_score=10,
                            explanation="B.S. Computer Science verified.",
                        ),
                    ],
                    requirement_matches=[
                        RequirementMatch(
                            id="req_1",
                            requirement="Python and FastAPI distributed services",
                            category="required_skills",
                            importance="required",
                            status="strong_match",
                            evidence=["Cut backend API p95 latency by 45% across 15,000 req/s."],
                        )
                    ],
                    keyword_placement_suggestions=[],
                    experience_prioritization=[],
                    genuine_gaps=[],
                    skill_confirmations=[],
                ),
                meta,
            )

        # AITask.REWRITE
        rewritten = _e2e_parsed_resume().model_copy(
            update={
                "professional_summary": (
                    "Senior Software Engineer with 7+ years scaling distributed Python, "
                    "FastAPI, and PostgreSQL platforms handling 15,000+ req/s."
                )
            }
        )
        return (
            RewriteAIOutput(
                structured_json=rewritten,
                change_summary=[
                    ChangeSummaryItem(
                        section="professional_summary",
                        item_id="summary",
                        original_content="Senior Software Engineer with 7 years...",
                        revised_content=rewritten.professional_summary or "",
                        reason="Incorporated verified throughput scale from approved proposal.",
                        improvement_achieved="Clear senior scale positioning",
                    )
                ],
            ),
            meta,
        )


def build_e2e_app():
    storage = StorageService(base_path=TMP_ROOT / "storage")
    storage.ensure_base_dirs()
    engine = create_engine_for_url(os.environ["DATABASE_URL"])
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    import asyncio

    async def _init_db() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(_init_db())

    app = create_app()

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            yield session

    mock_ai = MockE2EAIRouter()
    app.dependency_overrides[get_db] = _override_get_db

    for mod in (projects, resumes, jobs, exports, evaluation):
        app.dependency_overrides[mod.get_storage_service] = lambda: storage
    for mod in (resumes, analysis, scoring, feedback, jobs, rewrite, evaluation, settings_route):
        app.dependency_overrides[mod.get_ai_router] = lambda: mock_ai

    return app


app = build_e2e_app()

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8011, log_level="warning")
