"""Phase 6 job description upload/paste, requirement extraction, and matching routes."""

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import (
    enforce_ai_guardrails,
    enforce_general_rate_limit,
    get_owned_project_or_404,
)
from app.core.errors import AppError, ConflictError, NotFoundError
from app.core.logging import audit_event
from app.core.rate_limit import resolve_client_ip
from app.core.security import safe_resolve_within, sanitize_filename
from app.db.database import get_db
from app.db.models.base import WorkflowStage
from app.db.models.document import ResumeDocument
from app.db.models.feedback import ResumeFeedback
from app.db.models.job import JobDescription
from app.db.models.project import ResumeProject
from app.db.models.user import User
from app.schemas.document import ParsedResume
from app.schemas.feedback import ImprovementProposal
from app.schemas.job import (
    ConfirmUnmentionedSkillsRequest,
    JobAlignmentReport,
    JobDescriptionListResponse,
    JobDescriptionResponse,
    JobPasteRequest,
)
from app.services.ai.router import AIRouter
from app.services.documents.extractor import extract_document_text
from app.services.documents.validator import read_upload_bounded, validate_upload_bytes
from app.services.job_matcher import (
    apply_skill_confirmations,
    extract_jd_requirements,
    match_resume_to_jd,
)
from app.services.locks import project_lock_manager
from app.services.storage import StorageService

router = APIRouter(prefix="/projects/{project_id}/jobs", tags=["jobs"])


def get_ai_router() -> AIRouter:
    """FastAPI dependency returning the centralized AIRouter."""
    return AIRouter()


def get_storage_service() -> StorageService:
    """FastAPI dependency returning local storage service."""
    return StorageService()


async def _get_job_or_404(project_id: str, job_id: str, db: AsyncSession) -> JobDescription:
    job = (
        await db.execute(
            select(JobDescription).where(
                JobDescription.id == job_id,
                JobDescription.project_id == project_id,
            )
        )
    ).scalar_one_or_none()
    if job is None:
        raise NotFoundError(
            f"Job description '{job_id}' was not found.",
            code="JOB_NOT_FOUND",
        )
    return job


def _derive_title_from_text(raw_text: str, fallback: str = "Target Role") -> str:
    for line in raw_text.splitlines():
        cleaned = line.strip().lstrip("#").strip()
        if cleaned:
            return cleaned[:180]
    return fallback


@router.get("", response_model=JobDescriptionListResponse)
async def list_job_descriptions(
    project: ResumeProject = Depends(get_owned_project_or_404),
    db: AsyncSession = Depends(get_db),
) -> JobDescriptionListResponse:
    """List all target job descriptions attached to a project."""
    rows = list(
        (
            await db.execute(
                select(JobDescription)
                .where(JobDescription.project_id == project.id)
                .order_by(JobDescription.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return JobDescriptionListResponse(
        jobs=[JobDescriptionResponse.from_orm_record(row) for row in rows],
        total=len(rows),
    )


@router.post("", response_model=JobDescriptionResponse, status_code=status.HTTP_201_CREATED)
async def create_pasted_job_description(
    payload: JobPasteRequest,
    project: ResumeProject = Depends(get_owned_project_or_404),
    _user: User = Depends(enforce_general_rate_limit),
    db: AsyncSession = Depends(get_db),
) -> JobDescriptionResponse:
    """Add a target job description from pasted text."""
    raw_text = payload.raw_text.strip()
    title = (payload.title or "").strip() or _derive_title_from_text(raw_text)
    company = payload.company.strip() if payload.company else None

    job = JobDescription(
        project_id=project.id,
        title=title,
        company=company,
        raw_text=raw_text,
        source_type="pasted",
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)
    return JobDescriptionResponse.from_orm_record(job)


@router.post(
    "/upload",
    response_model=JobDescriptionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_job_description(
    request: Request,
    project: ResumeProject = Depends(get_owned_project_or_404),
    _user: User = Depends(enforce_general_rate_limit),
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    company: str | None = Form(default=None),
    db: AsyncSession = Depends(get_db),
    storage: StorageService = Depends(get_storage_service),
) -> JobDescriptionResponse:
    """Upload a JD document (PDF, DOCX, TXT, MD) and extract its raw text."""
    filename = file.filename or "job_description.txt"
    try:
        content = await read_upload_bounded(file)
        validated = validate_upload_bytes(filename, content)
    except AppError as exc:
        audit_event(
            "upload_rejected",
            user_id=project.owner_id,
            resource_id=project.id,
            ip_address=resolve_client_ip(request),
            outcome="rejected",
            detail=exc.code,
        )
        raise

    jd_dir = storage.get_project_dir(project.id) / "jds"
    jd_dir.mkdir(parents=True, exist_ok=True)
    temp_path = safe_resolve_within(jd_dir, f"{uuid.uuid4().hex}_{sanitize_filename(filename)}")
    temp_path.write_bytes(content)

    try:
        extraction = extract_document_text(temp_path, validated.extension)
    except AppError as exc:
        audit_event(
            "upload_rejected",
            user_id=project.owner_id,
            resource_id=project.id,
            ip_address=resolve_client_ip(request),
            outcome="rejected",
            detail=exc.code,
        )
        raise
    finally:
        if temp_path.exists():
            temp_path.unlink()

    resolved_title = (title or "").strip() or _derive_title_from_text(
        extraction.text, fallback=Path(filename).stem
    )
    job = JobDescription(
        project_id=project.id,
        title=resolved_title,
        company=company.strip() if company else None,
        raw_text=extraction.text,
        source_type="uploaded",
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)
    return JobDescriptionResponse.from_orm_record(job)


@router.post("/{job_id}/analyze", response_model=JobDescriptionResponse)
async def analyze_job_match(
    job_id: str,
    project: ResumeProject = Depends(get_owned_project_or_404),
    _user: User = Depends(enforce_ai_guardrails),
    db: AsyncSession = Depends(get_db),
    ai_router: AIRouter = Depends(get_ai_router),
) -> JobDescriptionResponse:
    """Extract JD requirements and compute evidence-based Job Alignment Score."""
    job = await _get_job_or_404(project.id, job_id, db)

    if project.privacy_acknowledged_at is None:
        raise ConflictError(
            "Please review and acknowledge external AI data disclosure before matching jobs.",
            code="PRIVACY_NOT_ACKNOWLEDGED",
        )

    doc = (
        await db.execute(
            select(ResumeDocument)
            .where(ResumeDocument.project_id == project.id)
            .order_by(ResumeDocument.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if doc is None or not (doc.enriched_profile_json or doc.parsed_json):
        raise ConflictError(
            "Upload and parse a resume before matching against a job description.",
            code="RESUME_NOT_PARSED",
        )

    verified_profile = ParsedResume.model_validate(doc.enriched_profile_json or doc.parsed_json)

    fb = (
        await db.execute(
            select(ResumeFeedback)
            .where(ResumeFeedback.project_id == project.id)
            .order_by(ResumeFeedback.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    proposals = (
        [ImprovementProposal.model_validate(p) for p in (fb.proposals_json or [])]
        if fb is not None
        else []
    )

    async with project_lock_manager.acquire(project.id, "job matching"):
        parsed_jd = await extract_jd_requirements(
            raw_text=job.raw_text,
            ai_router=ai_router,
            db=db,
            project_id=project.id,
        )
        alignment_report = await match_resume_to_jd(
            verified_profile=verified_profile,
            proposals=proposals,
            parsed_jd=parsed_jd,
            ai_router=ai_router,
            db=db,
            project_id=project.id,
        )

        job.parsed_requirements_json = parsed_jd.model_dump()
        job.match_results_json = alignment_report.model_dump()
        job.alignment_score = alignment_report.overall_alignment_score
        if parsed_jd.company and not job.company:
            job.company = parsed_jd.company

        if project.current_stage in (
            WorkflowStage.CREATED,
            WorkflowStage.UPLOADED,
            WorkflowStage.PARSED,
            WorkflowStage.ANALYZED,
            WorkflowStage.SCORED,
            WorkflowStage.FEEDBACK,
        ):
            project.current_stage = WorkflowStage.JD_MATCHED

        await db.commit()
        await db.refresh(job)
        return JobDescriptionResponse.from_orm_record(job)


@router.put("/{job_id}/confirmations", response_model=JobDescriptionResponse)
async def save_unmentioned_skill_confirmations(
    job_id: str,
    payload: ConfirmUnmentionedSkillsRequest,
    project: ResumeProject = Depends(get_owned_project_or_404),
    _user: User = Depends(enforce_general_rate_limit),
    db: AsyncSession = Depends(get_db),
) -> JobDescriptionResponse:
    """Confirm unmentioned JD skills or explicitly leave them as gaps for Phase 7."""
    job = await _get_job_or_404(project.id, job_id, db)

    if not job.match_results_json:
        raise ConflictError(
            "Analyze the job description before confirming unmentioned requirements.",
            code="JD_NOT_ANALYZED",
        )

    current_report = JobAlignmentReport.model_validate(job.match_results_json)
    updated_report = apply_skill_confirmations(current_report, payload.confirmations)
    job.match_results_json = updated_report.model_dump()

    await db.commit()
    await db.refresh(job)
    return JobDescriptionResponse.from_orm_record(job)


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_job_description(
    job_id: str,
    project: ResumeProject = Depends(get_owned_project_or_404),
    _user: User = Depends(enforce_general_rate_limit),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Remove a target job description from the project."""
    job = await _get_job_or_404(project.id, job_id, db)
    await db.delete(job)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
