"""Resume upload, extraction, preview, and structured editing routes (Phase 2)."""

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Request, UploadFile, status
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import (
    ai_guardrails_context,
    enforce_general_rate_limit,
    get_owned_project_or_404,
)
from app.core.auth import get_current_user
from app.core.errors import AppError, ConflictError, NotFoundError
from app.core.logging import audit_event
from app.core.rate_limit import resolve_client_ip
from app.core.security import safe_resolve_within, sanitize_filename
from app.db.database import get_db
from app.db.models.analysis import ResumeAnalysis
from app.db.models.base import WorkflowStage
from app.db.models.document import ResumeDocument
from app.db.models.project import ResumeProject
from app.db.models.score import ResumeScore
from app.db.models.user import User
from app.schemas.document import (
    ResumeDocumentResponse,
    ResumeParsedUpdateRequest,
    ResumeParseRequest,
)
from app.services.ai.router import AIRouter
from app.services.documents.extractor import extract_document_text
from app.services.documents.parser import deterministic_parse_resume, normalize_resume_with_ai
from app.services.documents.validator import read_upload_bounded, validate_upload_bytes
from app.services.locks import project_lock_manager
from app.services.storage import StorageService

router = APIRouter(prefix="/projects/{project_id}/resume", tags=["resumes"])


def get_storage_service() -> StorageService:
    """FastAPI dependency returning local storage service."""
    return StorageService()


def get_ai_router() -> AIRouter:
    """FastAPI dependency returning centralized AI router."""
    return AIRouter()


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
            "No resume has been uploaded for this project yet.",
            code="DOCUMENT_NOT_FOUND",
        )
    return doc


async def _mark_downstream_stale(project: ResumeProject, db: AsyncSession) -> None:
    """Flag existing downstream analysis/scores as stale when resume content changes."""
    analysis_exists = (
        await db.execute(
            select(ResumeAnalysis.id).where(ResumeAnalysis.project_id == project.id).limit(1)
        )
    ).scalar_one_or_none()
    score_exists = (
        await db.execute(
            select(ResumeScore.id).where(ResumeScore.project_id == project.id).limit(1)
        )
    ).scalar_one_or_none()

    if analysis_exists is not None:
        await db.execute(
            update(ResumeAnalysis)
            .where(ResumeAnalysis.project_id == project.id)
            .values(is_stale=True)
        )
        project.is_analysis_stale = True
    if score_exists is not None:
        await db.execute(
            update(ResumeScore).where(ResumeScore.project_id == project.id).values(is_stale=True)
        )
        project.is_score_stale = True


@router.post("/upload", response_model=ResumeDocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    request: Request,
    project: ResumeProject = Depends(get_owned_project_or_404),
    _user: User = Depends(enforce_general_rate_limit),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    storage: StorageService = Depends(get_storage_service),
) -> ResumeDocumentResponse:
    """Validate, persist immutably, and extract raw text from an uploaded resume."""
    filename = file.filename or "resume.txt"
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

    async with project_lock_manager.acquire(project.id, "resume upload"):
        stored_path = storage.allocate_upload_path(project.id, filename)
        stored_path.write_bytes(content)

        try:
            extraction = extract_document_text(stored_path, validated.extension)
        except Exception as exc:
            if stored_path.exists():
                stored_path.unlink()
            if isinstance(exc, AppError):
                audit_event(
                    "upload_rejected",
                    user_id=project.owner_id,
                    resource_id=project.id,
                    ip_address=resolve_client_ip(request),
                    outcome="rejected",
                    detail=exc.code,
                )
            raise

        initial_parsed = deterministic_parse_resume(extraction.text).model_dump()
        metadata_dict = extraction.metadata.model_dump()
        metadata_dict["ai_normalized"] = False

        doc = ResumeDocument(
            project_id=project.id,
            original_filename=Path(filename).name,
            stored_path=str(stored_path),
            mime_type=validated.mime_type,
            file_size_bytes=validated.size_bytes,
            file_content=content,
            extraction_method=extraction.extraction_method,
            extracted_text=extraction.text,
            parsed_json=initial_parsed,
            enriched_profile_json=initial_parsed,
            extraction_status="completed",
            processing_metadata=metadata_dict,
        )
        db.add(doc)
        project.current_stage = WorkflowStage.UPLOADED
        await _mark_downstream_stale(project, db)
        await db.commit()
        await db.refresh(doc)
        return ResumeDocumentResponse.model_validate(doc)


@router.post("/parse", response_model=ResumeDocumentResponse)
async def parse_resume_structure(
    request: Request,
    payload: ResumeParseRequest | None = None,
    project: ResumeProject = Depends(get_owned_project_or_404),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    ai_router: AIRouter = Depends(get_ai_router),
) -> ResumeDocumentResponse:
    """Structure extracted resume text via Gemini AI (or deterministic parser)."""
    doc = await _get_latest_document_or_404(project.id, db)
    use_ai = payload.use_ai if payload is not None else True

    if not doc.extracted_text:
        raise ConflictError(
            "Document has no extracted text to structure.",
            code="NO_EXTRACTED_TEXT",
        )

    if use_ai and project.privacy_acknowledged_at is None:
        raise ConflictError(
            "Please review and acknowledge external AI data disclosure before AI extraction.",
            code="PRIVACY_NOT_ACKNOWLEDGED",
        )

    async with project_lock_manager.acquire(project.id, "resume extraction"):
        if use_ai:
            async with ai_guardrails_context(request, current_user=current_user, db=db):
                parsed = await normalize_resume_with_ai(
                    extracted_text=doc.extracted_text,
                    ai_router=ai_router,
                    db=db,
                    project_id=project.id,
                )
            ai_normalized = True
        else:
            parsed = deterministic_parse_resume(doc.extracted_text)
            ai_normalized = False

        parsed_dict = parsed.model_dump()
        meta: dict[str, Any] = dict(doc.processing_metadata or {})
        meta["ai_normalized"] = ai_normalized

        doc.parsed_json = parsed_dict
        doc.enriched_profile_json = parsed_dict
        doc.processing_metadata = meta
        doc.extraction_status = "completed"

        if project.current_stage in (WorkflowStage.CREATED, WorkflowStage.UPLOADED):
            project.current_stage = WorkflowStage.PARSED

        await _mark_downstream_stale(project, db)
        await db.commit()
        await db.refresh(doc)
        return ResumeDocumentResponse.model_validate(doc)


@router.get("", response_model=ResumeDocumentResponse)
async def get_resume_document(
    project: ResumeProject = Depends(get_owned_project_or_404),
    db: AsyncSession = Depends(get_db),
) -> ResumeDocumentResponse:
    """Fetch the latest uploaded and parsed resume document for a project."""
    doc = await _get_latest_document_or_404(project.id, db)
    return ResumeDocumentResponse.model_validate(doc)


@router.put("/parsed", response_model=ResumeDocumentResponse)
async def update_parsed_resume(
    payload: ResumeParsedUpdateRequest,
    project: ResumeProject = Depends(get_owned_project_or_404),
    _user: User = Depends(enforce_general_rate_limit),
    db: AsyncSession = Depends(get_db),
) -> ResumeDocumentResponse:
    """Persist user edits to the structured ParsedResume JSON."""
    doc = await _get_latest_document_or_404(project.id, db)

    parsed_dict = payload.parsed_json.model_dump()
    doc.parsed_json = parsed_dict
    doc.enriched_profile_json = parsed_dict

    if project.current_stage in (WorkflowStage.CREATED, WorkflowStage.UPLOADED):
        project.current_stage = WorkflowStage.PARSED

    await _mark_downstream_stale(project, db)
    await db.commit()
    await db.refresh(doc)
    return ResumeDocumentResponse.model_validate(doc)


@router.get("/preview", response_model=None)
async def preview_resume_document(
    project: ResumeProject = Depends(get_owned_project_or_404),
    db: AsyncSession = Depends(get_db),
    storage: StorageService = Depends(get_storage_service),
) -> FileResponse | JSONResponse:
    """Safely stream PDF binary inline or return sanitized text preview for DOCX/TXT/MD."""
    doc = await _get_latest_document_or_404(project.id, db)

    if doc.mime_type == "application/pdf":
        original_dir = storage.get_original_dir(project.id)
        try:
            safe_path = safe_resolve_within(original_dir, doc.stored_path)
        except AppError:
            safe_path = safe_resolve_within(original_dir, Path(doc.stored_path).name)
        if not safe_path.exists() and doc.file_content is not None:
            safe_path.parent.mkdir(parents=True, exist_ok=True)
            safe_path.write_bytes(doc.file_content)
        if not safe_path.exists():
            raise NotFoundError("Stored PDF file could not be found.", code="FILE_NOT_FOUND")
        safe_name = sanitize_filename(doc.original_filename)
        return FileResponse(
            path=safe_path,
            media_type="application/pdf",
            headers={"Content-Disposition": f'inline; filename="{safe_name}"'},
        )

    preview_type = "markdown" if doc.original_filename.lower().endswith(".md") else "text"
    return JSONResponse(
        content={
            "preview_type": preview_type,
            "filename": doc.original_filename,
            "mime_type": doc.mime_type,
            "content": doc.extracted_text or "",
        }
    )
