"""Phase 9 final PDF evaluation API routes."""

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.db.database import get_db
from app.db.models.analysis import ResumeAnalysis
from app.db.models.generated import GeneratedDocument
from app.db.models.job import JobDescription
from app.db.models.project import ResumeProject
from app.db.models.score import ResumeScore
from app.db.models.version import ResumeVersion
from app.schemas.evaluation import (
    FinalEvaluationItem,
    FinalEvaluationListResponse,
    FinalEvaluationRequest,
)
from app.services.ai.router import AIRouter
from app.services.final_evaluator import evaluate_final_export, to_final_evaluation_item
from app.services.locks import project_lock_manager
from app.services.storage import StorageService

router = APIRouter(prefix="/projects/{project_id}/evaluations", tags=["evaluation"])


def get_ai_router() -> AIRouter:
    """FastAPI dependency providing centralized AIRouter."""
    return AIRouter()


def get_storage_service() -> StorageService:
    """FastAPI dependency providing StorageService."""
    return StorageService()


async def _get_project_or_404(project_id: str, db: AsyncSession) -> ResumeProject:
    project = (
        await db.execute(select(ResumeProject).where(ResumeProject.id == project_id))
    ).scalar_one_or_none()
    if project is None:
        raise NotFoundError(f"Project '{project_id}' was not found.", code="PROJECT_NOT_FOUND")
    return project


@router.get("", response_model=FinalEvaluationListResponse)
async def list_final_evaluations(
    project_id: str,
    db: AsyncSession = Depends(get_db),
) -> FinalEvaluationListResponse:
    """List all Phase 9 final evaluation cycles for a project ordered newest first."""
    await _get_project_or_404(project_id, db)
    rows = list(
        (
            await db.execute(
                select(ResumeScore)
                .where(
                    ResumeScore.project_id == project_id,
                    ResumeScore.evaluation_target == "final",
                )
                .order_by(ResumeScore.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    items = [to_final_evaluation_item(row) for row in rows]
    return FinalEvaluationListResponse(evaluations=items, total=len(items))


@router.post("", response_model=FinalEvaluationItem, status_code=status.HTTP_201_CREATED)
async def run_final_evaluation(
    project_id: str,
    payload: FinalEvaluationRequest,
    db: AsyncSession = Depends(get_db),
    ai_router: AIRouter = Depends(get_ai_router),
    storage: StorageService = Depends(get_storage_service),
) -> FinalEvaluationItem:
    """Re-score an exported PDF using Phase 2 extraction and Phase 4 scoring rubric."""
    project = await _get_project_or_404(project_id, db)

    if project.privacy_acknowledged_at is None:
        raise ConflictError(
            "Please acknowledge external AI data disclosure before running final evaluation.",
            code="PRIVACY_NOT_ACKNOWLEDGED",
        )

    export_record = (
        await db.execute(
            select(GeneratedDocument).where(
                GeneratedDocument.id == payload.export_id,
                GeneratedDocument.project_id == project.id,
            )
        )
    ).scalar_one_or_none()
    if export_record is None:
        raise NotFoundError(
            f"Exported document '{payload.export_id}' was not found.",
            code="EXPORT_NOT_FOUND",
        )

    version = (
        await db.execute(
            select(ResumeVersion).where(
                ResumeVersion.id == export_record.version_id,
                ResumeVersion.project_id == project.id,
            )
        )
    ).scalar_one_or_none()
    if version is None:
        raise NotFoundError("Linked resume version was not found.", code="VERSION_NOT_FOUND")

    original_score_record = (
        await db.execute(
            select(ResumeScore)
            .where(
                ResumeScore.project_id == project.id,
                ResumeScore.evaluation_target == "original",
            )
            .order_by(ResumeScore.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    linked_job = (
        (
            await db.execute(
                select(JobDescription).where(
                    JobDescription.id == version.job_description_id,
                    JobDescription.project_id == project.id,
                )
            )
        ).scalar_one_or_none()
        if version.job_description_id
        else None
    )

    analysis_record = (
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

    async with project_lock_manager.acquire(project_id, "final evaluation"):
        return await evaluate_final_export(
            project=project,
            export_record=export_record,
            version=version,
            original_score_record=original_score_record,
            linked_job=linked_job,
            analysis_record=analysis_record,
            storage=storage,
            ai_router=ai_router,
            db=db,
        )
