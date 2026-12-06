"""Phase 3 resume analysis API routes."""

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
from app.schemas.analysis import ResumeAnalysisResponse, ResumeAnalysisRunRequest
from app.schemas.document import ParsedResume
from app.services.ai.router import AIRouter
from app.services.locks import project_lock_manager
from app.services.resume_analyzer import analyze_resume

router = APIRouter(prefix="/projects/{project_id}/analysis", tags=["analysis"])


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
            "Upload and parse a resume before running analysis.",
            code="DOCUMENT_NOT_FOUND",
        )
    return doc


@router.post("", response_model=ResumeAnalysisResponse)
async def run_resume_analysis(
    project_id: str,
    payload: ResumeAnalysisRunRequest | None = None,
    db: AsyncSession = Depends(get_db),
    ai_router: AIRouter = Depends(get_ai_router),
) -> ResumeAnalysisResponse:
    """Run deterministic, spaCy NLP, and OpenRouter analysis on the project's resume."""
    project = await _get_project_or_404(project_id, db)
    doc = await _get_latest_document_or_404(project_id, db)

    if project.privacy_acknowledged_at is None:
        raise ConflictError(
            "Please review and acknowledge external AI data disclosure before running analysis.",
            code="PRIVACY_NOT_ACKNOWLEDGED",
        )

    profile_dict = doc.enriched_profile_json or doc.parsed_json
    if not profile_dict or not doc.extracted_text:
        raise ConflictError(
            "Resume must have extracted text and structured data before analysis.",
            code="RESUME_NOT_PARSED",
        )

    parsed_resume = ParsedResume.model_validate(profile_dict)

    if payload is not None:
        if "target_role" in payload.model_fields_set:
            project.target_role = payload.target_role.strip() if payload.target_role else None
        if "target_seniority" in payload.model_fields_set:
            project.target_seniority = (
                payload.target_seniority.strip() if payload.target_seniority else None
            )

    async with project_lock_manager.acquire(project_id, "resume analysis"):
        signals, report, model_used = await analyze_resume(
            parsed=parsed_resume,
            extracted_text=doc.extracted_text,
            target_role=project.target_role,
            target_seniority=project.target_seniority,
            ai_router=ai_router,
            db=db,
            project_id=project.id,
        )

        # Mark prior analyses superseded/not stale? Keep latest non-stale
        await db.execute(
            update(ResumeAnalysis)
            .where(ResumeAnalysis.project_id == project.id)
            .values(is_stale=False)
        )

        analysis_record = ResumeAnalysis(
            project_id=project.id,
            document_id=doc.id,
            deterministic_signals_json=signals.model_dump(),
            analysis_json=report.model_dump(),
            model_used=model_used,
            is_stale=False,
        )
        db.add(analysis_record)
        project.is_analysis_stale = False

        if project.current_stage in (
            WorkflowStage.CREATED,
            WorkflowStage.UPLOADED,
            WorkflowStage.PARSED,
        ):
            project.current_stage = WorkflowStage.ANALYZED

        score_exists = (
            await db.execute(
                select(ResumeScore.id).where(ResumeScore.project_id == project.id).limit(1)
            )
        ).scalar_one_or_none()
        if score_exists is not None:
            await db.execute(
                update(ResumeScore)
                .where(ResumeScore.project_id == project.id)
                .values(is_stale=True)
            )
            project.is_score_stale = True

        await db.commit()
        await db.refresh(analysis_record)
        return ResumeAnalysisResponse.from_orm_record(analysis_record)


@router.get("", response_model=ResumeAnalysisResponse)
async def get_latest_analysis(
    project_id: str,
    db: AsyncSession = Depends(get_db),
) -> ResumeAnalysisResponse:
    """Return the most recent Phase 3 resume analysis report for a project."""
    await _get_project_or_404(project_id, db)
    result = await db.execute(
        select(ResumeAnalysis)
        .where(ResumeAnalysis.project_id == project_id)
        .order_by(ResumeAnalysis.created_at.desc())
        .limit(1)
    )
    record = result.scalar_one_or_none()
    if record is None:
        raise NotFoundError(
            "No resume analysis has been run for this project yet.",
            code="ANALYSIS_NOT_FOUND",
        )
    return ResumeAnalysisResponse.from_orm_record(record)
