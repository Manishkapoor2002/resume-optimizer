"""Phase 4 resume critic and scoring API routes."""

from fastapi import APIRouter, Depends
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.db.database import get_db
from app.db.models.analysis import ResumeAnalysis
from app.db.models.base import WorkflowStage
from app.db.models.document import ResumeDocument
from app.db.models.project import ResumeProject
from app.db.models.score import ResumeScore
from app.schemas.analysis import DeterministicSignals, ResumeAnalysisReport
from app.schemas.document import ParsedResume
from app.schemas.score import ResumeScoreResponse
from app.services.ai.router import AIRouter
from app.services.locks import project_lock_manager
from app.services.resume_scoring import score_resume

router = APIRouter(prefix="/projects/{project_id}/score", tags=["scoring"])


def get_ai_router() -> AIRouter:
    """FastAPI dependency returning the centralized AIRouter."""
    return AIRouter()


async def _get_project_or_404(project_id: str, db: AsyncSession) -> ResumeProject:
    result = await db.execute(select(ResumeProject).where(ResumeProject.id == project_id))
    project = result.scalar_one_or_none()
    if project is None:
        raise NotFoundError(f"Project '{project_id}' was not found.", code="PROJECT_NOT_FOUND")
    return project


async def _get_latest_document_or_404(project_id: str, db: AsyncSession) -> ResumeDocument:
    result = await db.execute(
        select(ResumeDocument)
        .where(ResumeDocument.project_id == project_id)
        .order_by(ResumeDocument.created_at.desc())
        .limit(1)
    )
    doc = result.scalar_one_or_none()
    if doc is None:
        raise NotFoundError(
            "Upload and parse a resume before running critic scoring.",
            code="DOCUMENT_NOT_FOUND",
        )
    return doc


@router.post("", response_model=ResumeScoreResponse)
async def run_resume_scoring(
    project_id: str,
    db: AsyncSession = Depends(get_db),
    ai_router: AIRouter = Depends(get_ai_router),
) -> ResumeScoreResponse:
    """Score the original uploaded resume across 9 canonical categories and 3 reviewer personas."""
    project = await _get_project_or_404(project_id, db)
    doc = await _get_latest_document_or_404(project_id, db)

    if project.privacy_acknowledged_at is None:
        raise ConflictError(
            "Please review and acknowledge external AI data disclosure before running scoring.",
            code="PRIVACY_NOT_ACKNOWLEDGED",
        )

    profile_dict = doc.enriched_profile_json or doc.parsed_json
    if not profile_dict or not doc.extracted_text:
        raise ConflictError(
            "Resume must have extracted text and structured data before scoring.",
            code="RESUME_NOT_PARSED",
        )

    parsed_resume = ParsedResume.model_validate(profile_dict)
    meta = doc.processing_metadata or {}
    page_count = int(meta.get("page_count", 1) or 1)
    extraction_method = str(doc.extraction_method or meta.get("extraction_method", "text"))

    # Reuse latest non-stale analysis signals & report when available
    analysis_row = (
        await db.execute(
            select(ResumeAnalysis)
            .where(
                ResumeAnalysis.project_id == project.id,
                ResumeAnalysis.is_stale.is_(False),
            )
            .order_by(ResumeAnalysis.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    signals = (
        DeterministicSignals.model_validate(analysis_row.deterministic_signals_json)
        if analysis_row and analysis_row.deterministic_signals_json
        else None
    )
    analysis_report = (
        ResumeAnalysisReport.model_validate(analysis_row.analysis_json)
        if analysis_row and analysis_row.analysis_json
        else None
    )

    async with project_lock_manager.acquire(project_id, "resume scoring"):
        report, _model_used = await score_resume(
            parsed=parsed_resume,
            extracted_text=doc.extracted_text,
            signals=signals,
            analysis_report=analysis_report,
            target_role=project.target_role,
            target_seniority=project.target_seniority,
            page_count=page_count,
            extraction_method=extraction_method,
            ai_router=ai_router,
            db=db,
            project_id=project.id,
        )

        await db.execute(
            update(ResumeScore)
            .where(
                ResumeScore.project_id == project.id,
                ResumeScore.evaluation_target == "original",
            )
            .values(is_stale=False)
        )

        score_record = ResumeScore(
            project_id=project.id,
            version_id=None,
            evaluation_target="original",
            overall_score=report.overall_score,
            categories_json=[c.model_dump() for c in report.categories],
            reviewer_perspectives_json=report.reviewer_perspectives.model_dump(),
            full_report_json=report.model_dump(),
            is_stale=False,
        )
        db.add(score_record)
        project.is_score_stale = False

        if project.current_stage in (
            WorkflowStage.CREATED,
            WorkflowStage.UPLOADED,
            WorkflowStage.PARSED,
            WorkflowStage.ANALYZED,
        ):
            project.current_stage = WorkflowStage.SCORED

        await db.commit()
        await db.refresh(score_record)
        return ResumeScoreResponse.from_orm_record(score_record)


@router.get("", response_model=ResumeScoreResponse)
async def get_latest_score(
    project_id: str,
    db: AsyncSession = Depends(get_db),
) -> ResumeScoreResponse:
    """Return the latest Phase 4 critic score report for a project."""
    await _get_project_or_404(project_id, db)
    record = (
        await db.execute(
            select(ResumeScore)
            .where(
                ResumeScore.project_id == project_id,
                ResumeScore.evaluation_target == "original",
            )
            .order_by(ResumeScore.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if record is None:
        raise NotFoundError(
            "No critic score has been generated for this project yet.",
            code="SCORE_NOT_FOUND",
        )
    return ResumeScoreResponse.from_orm_record(record)
