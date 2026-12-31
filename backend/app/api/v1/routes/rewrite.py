"""Phase 7 resume rewriting, synchronized editing, regeneration, and approval routes."""

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import (
    enforce_ai_guardrails,
    enforce_general_rate_limit,
    get_owned_project_or_404,
)
from app.core.errors import ConflictError, NotFoundError
from app.db.database import get_db
from app.db.models.analysis import ResumeAnalysis
from app.db.models.base import WorkflowStage, utc_now
from app.db.models.document import ResumeDocument
from app.db.models.feedback import ResumeFeedback
from app.db.models.job import JobDescription
from app.db.models.project import ResumeProject
from app.db.models.score import ResumeScore
from app.db.models.user import User
from app.db.models.version import ResumeVersion
from app.schemas.analysis import ResumeAnalysisReport
from app.schemas.document import ParsedResume
from app.schemas.feedback import ImprovementProposal
from app.schemas.score import ResumeScoreReport
from app.schemas.version import (
    GenerateRewriteRequest,
    RegenerateSectionRequest,
    ResumeVersionListResponse,
    ResumeVersionResponse,
    UpdateVersionContentRequest,
)
from app.services.ai.router import AIRouter
from app.services.locks import project_lock_manager
from app.services.resume_markdown import markdown_to_structured, structured_to_markdown
from app.services.resume_writer import regenerate_resume_section, rewrite_full_resume

router = APIRouter(prefix="/projects/{project_id}/versions", tags=["rewrite"])


def get_ai_router() -> AIRouter:
    """FastAPI dependency returning the centralized AIRouter."""
    return AIRouter()


async def _get_version_or_404(
    project_id: str,
    version_id: str,
    db: AsyncSession,
) -> ResumeVersion:
    ver = (
        await db.execute(
            select(ResumeVersion).where(
                ResumeVersion.id == version_id,
                ResumeVersion.project_id == project_id,
            )
        )
    ).scalar_one_or_none()
    if ver is None:
        raise NotFoundError(
            f"Resume version '{version_id}' was not found.",
            code="VERSION_NOT_FOUND",
        )
    return ver


async def _next_version_number(project_id: str, db: AsyncSession) -> int:
    max_num = (
        await db.execute(
            select(func.max(ResumeVersion.version_number)).where(
                ResumeVersion.project_id == project_id
            )
        )
    ).scalar()
    return int(max_num or 0) + 1


async def _get_verified_profile(project_id: str, db: AsyncSession) -> ParsedResume:
    doc = (
        await db.execute(
            select(ResumeDocument)
            .where(ResumeDocument.project_id == project_id)
            .order_by(ResumeDocument.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if doc is None or not (doc.enriched_profile_json or doc.parsed_json):
        raise ConflictError(
            "Upload and parse a resume before generating a rewrite.",
            code="RESUME_NOT_PARSED",
        )
    return ParsedResume.model_validate(doc.enriched_profile_json or doc.parsed_json)


@router.get("", response_model=ResumeVersionListResponse)
async def list_versions(
    project: ResumeProject = Depends(get_owned_project_or_404),
    db: AsyncSession = Depends(get_db),
) -> ResumeVersionListResponse:
    """List all rewritten resume versions for a project ordered newest first."""
    rows = list(
        (
            await db.execute(
                select(ResumeVersion)
                .where(ResumeVersion.project_id == project.id)
                .order_by(ResumeVersion.version_number.desc())
            )
        )
        .scalars()
        .all()
    )
    return ResumeVersionListResponse(
        versions=[ResumeVersionResponse.from_orm_record(r) for r in rows],
        total=len(rows),
    )


@router.post(
    "/generate",
    response_model=ResumeVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def generate_rewritten_resume(
    payload: GenerateRewriteRequest | None = None,
    project: ResumeProject = Depends(get_owned_project_or_404),
    _user: User = Depends(enforce_ai_guardrails),
    db: AsyncSession = Depends(get_db),
    ai_router: AIRouter = Depends(get_ai_router),
) -> ResumeVersionResponse:
    """Generate a complete rewritten resume version (general or tailored to a target JD)."""
    if project.privacy_acknowledged_at is None:
        raise ConflictError(
            "Please review and acknowledge external AI data disclosure before rewriting.",
            code="PRIVACY_NOT_ACKNOWLEDGED",
        )

    verified_profile = await _get_verified_profile(project.id, db)
    req = payload or GenerateRewriteRequest()

    job_context_source = None
    if req.job_description_id:
        jd = (
            await db.execute(
                select(JobDescription).where(
                    JobDescription.id == req.job_description_id,
                    JobDescription.project_id == project.id,
                )
            )
        ).scalar_one_or_none()
        if jd is None:
            raise NotFoundError(
                f"Job description '{req.job_description_id}' was not found.",
                code="JOB_NOT_FOUND",
            )
        job_context_source = {
            "job_title": jd.title,
            "company": jd.company,
            "raw_text": jd.raw_text,
            "parsed_requirements": jd.parsed_requirements_json,
            "match_results": jd.match_results_json,
        }

    analysis_row = (
        await db.execute(
            select(ResumeAnalysis)
            .where(ResumeAnalysis.project_id == project.id, ResumeAnalysis.is_stale.is_(False))
            .order_by(ResumeAnalysis.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    score_row = (
        await db.execute(
            select(ResumeScore)
            .where(
                ResumeScore.project_id == project.id,
                ResumeScore.evaluation_target == "original",
                ResumeScore.is_stale.is_(False),
            )
            .order_by(ResumeScore.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    fb_row = (
        await db.execute(
            select(ResumeFeedback)
            .where(ResumeFeedback.project_id == project.id)
            .order_by(ResumeFeedback.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    analysis_report = (
        ResumeAnalysisReport.model_validate(analysis_row.analysis_json)
        if analysis_row and analysis_row.analysis_json
        else None
    )
    score_report = (
        ResumeScoreReport.model_validate(score_row.full_report_json)
        if score_row and score_row.full_report_json
        else None
    )
    proposals = (
        [ImprovementProposal.model_validate(p) for p in (fb_row.proposals_json or [])]
        if fb_row
        else []
    )

    async with project_lock_manager.acquire(project.id, "resume rewriting"):
        structured, markdown, change_summary = await rewrite_full_resume(
            verified_profile=verified_profile,
            analysis_report=analysis_report,
            score_report=score_report,
            proposals=proposals,
            include_pending_proposals=req.include_pending_proposals,
            job_context_source=job_context_source,
            target_role=project.target_role,
            ai_router=ai_router,
            db=db,
            project_id=project.id,
        )

        ver_num = await _next_version_number(project.id, db)
        version = ResumeVersion(
            project_id=project.id,
            job_description_id=req.job_description_id,
            parent_version_id=None,
            version_number=ver_num,
            structured_json=structured.model_dump(),
            markdown_content=markdown,
            change_summary_json=[item.model_dump() for item in change_summary],
            approval_status="draft",
            approved_at=None,
        )
        db.add(version)

        if project.current_stage in (
            WorkflowStage.CREATED,
            WorkflowStage.UPLOADED,
            WorkflowStage.PARSED,
            WorkflowStage.ANALYZED,
            WorkflowStage.SCORED,
            WorkflowStage.FEEDBACK,
            WorkflowStage.JD_MATCHED,
        ):
            project.current_stage = WorkflowStage.REWRITTEN

        await db.commit()
        await db.refresh(version)
        return ResumeVersionResponse.from_orm_record(version)


@router.get("/{version_id}", response_model=ResumeVersionResponse)
async def get_version(
    version_id: str,
    project: ResumeProject = Depends(get_owned_project_or_404),
    db: AsyncSession = Depends(get_db),
) -> ResumeVersionResponse:
    """Fetch a single rewritten resume version."""
    version = await _get_version_or_404(project.id, version_id, db)
    return ResumeVersionResponse.from_orm_record(version)


@router.put("/{version_id}", response_model=ResumeVersionResponse)
async def update_version_content(
    version_id: str,
    payload: UpdateVersionContentRequest,
    project: ResumeProject = Depends(get_owned_project_or_404),
    _user: User = Depends(enforce_general_rate_limit),
    db: AsyncSession = Depends(get_db),
) -> ResumeVersionResponse:
    """Save edits in structured or Markdown mode, syncing both and resetting approval."""
    async with project_lock_manager.acquire(project.id, "version editing"):
        version = await _get_version_or_404(project.id, version_id, db)
        current_structured = ParsedResume.model_validate(version.structured_json)

        if payload.mode == "structured":
            assert payload.structured_json is not None
            synced_structured = payload.structured_json
            synced_markdown = structured_to_markdown(synced_structured)
        else:
            assert payload.markdown_content is not None
            synced_structured = markdown_to_structured(
                payload.markdown_content,
                fallback_contact=current_structured.contact,
            )
            synced_markdown = payload.markdown_content.rstrip() + "\n"

        version.structured_json = synced_structured.model_dump()
        version.markdown_content = synced_markdown
        version.approval_status = "draft"
        version.approved_at = None

        await db.commit()
        await db.refresh(version)
        return ResumeVersionResponse.from_orm_record(version)


@router.post(
    "/{version_id}/regenerate-section",
    response_model=ResumeVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def regenerate_section(
    version_id: str,
    payload: RegenerateSectionRequest,
    project: ResumeProject = Depends(get_owned_project_or_404),
    _user: User = Depends(enforce_ai_guardrails),
    db: AsyncSession = Depends(get_db),
    ai_router: AIRouter = Depends(get_ai_router),
) -> ResumeVersionResponse:
    """Regenerate one section of an existing version, preserving all other edits."""
    if project.privacy_acknowledged_at is None:
        raise ConflictError(
            "Please review and acknowledge external AI data disclosure before regenerating.",
            code="PRIVACY_NOT_ACKNOWLEDGED",
        )

    parent = await _get_version_or_404(project.id, version_id, db)
    verified_profile = await _get_verified_profile(project.id, db)
    current_structured = ParsedResume.model_validate(parent.structured_json)

    async with project_lock_manager.acquire(project.id, "section regeneration"):
        merged_structured, merged_markdown, delta_summary = await regenerate_resume_section(
            current_structured=current_structured,
            verified_profile=verified_profile,
            section=payload.section,
            item_id=payload.item_id,
            instructions=payload.instructions,
            ai_router=ai_router,
            db=db,
            project_id=project.id,
        )

        ver_num = await _next_version_number(project.id, db)
        prior_summary = list(parent.change_summary_json or [])
        new_version = ResumeVersion(
            project_id=project.id,
            job_description_id=parent.job_description_id,
            parent_version_id=parent.id,
            version_number=ver_num,
            structured_json=merged_structured.model_dump(),
            markdown_content=merged_markdown,
            change_summary_json=[
                *prior_summary,
                *[item.model_dump() for item in delta_summary],
            ],
            approval_status="draft",
            approved_at=None,
        )
        db.add(new_version)
        await db.commit()
        await db.refresh(new_version)
        return ResumeVersionResponse.from_orm_record(new_version)


@router.post(
    "/{version_id}/restore",
    response_model=ResumeVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def restore_version(
    version_id: str,
    project: ResumeProject = Depends(get_owned_project_or_404),
    _user: User = Depends(enforce_general_rate_limit),
    db: AsyncSession = Depends(get_db),
) -> ResumeVersionResponse:
    """Restore an earlier resume version as a new draft version."""
    async with project_lock_manager.acquire(project.id, "version restoration"):
        source = await _get_version_or_404(project.id, version_id, db)
        ver_num = await _next_version_number(project.id, db)

        restored = ResumeVersion(
            project_id=project.id,
            job_description_id=source.job_description_id,
            parent_version_id=source.id,
            version_number=ver_num,
            structured_json=source.structured_json,
            markdown_content=source.markdown_content,
            change_summary_json=source.change_summary_json,
            approval_status="draft",
            approved_at=None,
        )
        db.add(restored)
        await db.commit()
        await db.refresh(restored)
        return ResumeVersionResponse.from_orm_record(restored)


@router.post("/{version_id}/approve", response_model=ResumeVersionResponse)
async def approve_version(
    version_id: str,
    project: ResumeProject = Depends(get_owned_project_or_404),
    _user: User = Depends(enforce_general_rate_limit),
    db: AsyncSession = Depends(get_db),
) -> ResumeVersionResponse:
    """Approve a rewritten resume version for Phase 8 PDF export."""
    version = await _get_version_or_404(project.id, version_id, db)
    version.approval_status = "approved"
    version.approved_at = utc_now()
    await db.commit()
    await db.refresh(version)
    return ResumeVersionResponse.from_orm_record(version)
