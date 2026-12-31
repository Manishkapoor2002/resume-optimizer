"""Phase 8 template preview, PDF export, QA inspection, and download routes."""

import asyncio

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import enforce_general_rate_limit, get_owned_project_or_404
from app.core.auth import (
    authenticate_request,
    create_signed_download_token,
    get_current_user,
    verify_signed_download_token,
)
from app.core.config import settings
from app.core.errors import ConflictError, NotFoundError
from app.core.logging import audit_event
from app.core.rate_limit import resolve_client_ip
from app.db.database import get_db
from app.db.models.base import WorkflowStage
from app.db.models.generated import GeneratedDocument
from app.db.models.project import ResumeProject
from app.db.models.user import User
from app.db.models.version import ResumeVersion
from app.schemas.auth import SignedUrlResponse
from app.schemas.document import ParsedResume
from app.schemas.export import (
    ExportPreviewRequest,
    ExportPreviewResponse,
    GeneratedDocumentListResponse,
    GeneratedDocumentResponse,
    GenerateExportRequest,
    PageSize,
    TemplateId,
    TemplateListResponse,
)
from app.services.docx_generator import generate_resume_docx
from app.services.locks import project_lock_manager
from app.services.pdf_generator import (
    coerce_page_size,
    coerce_template_id,
    ensure_export_pdf_file,
    generate_resume_pdf,
    list_templates,
    render_resume_html,
    render_resume_plain_text,
)
from app.services.pdf_qa import inspect_generated_pdf
from app.services.storage import StorageService

router = APIRouter(tags=["exports"])

_STAGE_ORDER = [
    WorkflowStage.CREATED.value,
    WorkflowStage.UPLOADED.value,
    WorkflowStage.PARSED.value,
    WorkflowStage.ANALYZED.value,
    WorkflowStage.SCORED.value,
    WorkflowStage.FEEDBACK.value,
    WorkflowStage.JD_MATCHED.value,
    WorkflowStage.REWRITTEN.value,
    WorkflowStage.EXPORTED.value,
    WorkflowStage.EVALUATED.value,
]


def get_storage_service() -> StorageService:
    """FastAPI dependency providing StorageService."""
    return StorageService()


async def _authorize_export_access(
    *,
    project_id: str,
    export_id: str,
    token: str | None,
    request: Request,
    db: AsyncSession,
) -> ResumeProject:
    """Authorize export file download via short-lived signed token or authenticated session."""
    project = (
        await db.execute(select(ResumeProject).where(ResumeProject.id == project_id))
    ).scalar_one_or_none()
    if token:
        token_user_id = verify_signed_download_token(
            token,
            expected_project_id=project_id,
            expected_export_id=export_id,
        )
        if project is None or project.owner_id != token_user_id:
            audit_event(
                "idor_or_missing_project",
                user_id=token_user_id,
                resource_id=project_id,
                ip_address=resolve_client_ip(request),
                outcome="denied",
            )
            raise NotFoundError(f"Project '{project_id}' was not found.", code="PROJECT_NOT_FOUND")
        return project

    user, _session = await authenticate_request(request, db)
    if project is None or project.owner_id != user.id:
        audit_event(
            "idor_or_missing_project",
            user_id=user.id,
            resource_id=project_id,
            ip_address=resolve_client_ip(request),
            outcome="denied",
        )
        raise NotFoundError(f"Project '{project_id}' was not found.", code="PROJECT_NOT_FOUND")
    return project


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


async def _get_export_or_404(
    project_id: str,
    export_id: str,
    db: AsyncSession,
) -> GeneratedDocument:
    record = (
        await db.execute(
            select(GeneratedDocument).where(
                GeneratedDocument.id == export_id,
                GeneratedDocument.project_id == project_id,
            )
        )
    ).scalar_one_or_none()
    if record is None:
        raise NotFoundError(
            f"Exported document '{export_id}' was not found.",
            code="EXPORT_NOT_FOUND",
        )
    return record


def _advance_stage(project: ResumeProject, target: WorkflowStage) -> None:
    try:
        current_idx = _STAGE_ORDER.index(str(project.current_stage))
    except ValueError:
        current_idx = 0
    if current_idx < _STAGE_ORDER.index(target.value):
        project.current_stage = target


@router.get("/exports/templates", response_model=TemplateListResponse)
async def get_export_templates(_user: User = Depends(get_current_user)) -> TemplateListResponse:
    """List available resume design templates."""
    return TemplateListResponse(templates=list_templates())


@router.get("/projects/{project_id}/exports", response_model=GeneratedDocumentListResponse)
async def list_project_exports(
    project: ResumeProject = Depends(get_owned_project_or_404),
    db: AsyncSession = Depends(get_db),
) -> GeneratedDocumentListResponse:
    """List generated PDF exports for a project ordered newest first."""
    rows = list(
        (
            await db.execute(
                select(GeneratedDocument)
                .where(GeneratedDocument.project_id == project.id)
                .order_by(GeneratedDocument.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return GeneratedDocumentListResponse(
        exports=[GeneratedDocumentResponse.from_orm_record(r) for r in rows],
        total=len(rows),
    )


@router.post("/projects/{project_id}/exports/preview", response_model=ExportPreviewResponse)
async def preview_export_html(
    payload: ExportPreviewRequest,
    project: ResumeProject = Depends(get_owned_project_or_404),
    _user: User = Depends(enforce_general_rate_limit),
    db: AsyncSession = Depends(get_db),
) -> ExportPreviewResponse:
    """Render an auto-escaped HTML preview of a resume version for sandboxed iframe display."""
    version = await _get_version_or_404(project.id, payload.version_id, db)
    parsed = ParsedResume.model_validate(version.structured_json)
    html = render_resume_html(
        parsed,
        template_id=payload.template_id,
        page_size=payload.page_size,
        ats_mode=payload.ats_mode,
        include_local_font_faces=False,
        section_order=payload.section_order,
    )
    plain_text = render_resume_plain_text(
        parsed,
        template_id=payload.template_id,
        section_order=payload.section_order,
    )
    return ExportPreviewResponse(
        html_content=html,
        plain_text_preview=plain_text,
        template_id=payload.template_id,
        page_size=payload.page_size,
        ats_mode=payload.ats_mode,
    )


@router.post(
    "/projects/{project_id}/exports/generate",
    response_model=GeneratedDocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def generate_pdf_export(
    request: Request,
    payload: GenerateExportRequest,
    project: ResumeProject = Depends(get_owned_project_or_404),
    _user: User = Depends(enforce_general_rate_limit),
    db: AsyncSession = Depends(get_db),
    storage: StorageService = Depends(get_storage_service),
) -> GeneratedDocumentResponse:
    """Generate a PDF file from an approved ResumeVersion and run automated PyMuPDF QA checks."""
    async with project_lock_manager.acquire(project.id):
        version = await _get_version_or_404(project.id, payload.version_id, db)

        if version.approval_status != "approved":
            raise ConflictError(
                "Approve this resume version before generating a PDF export.",
                code="VERSION_NOT_APPROVED",
                details={"version_id": version.id, "approval_status": version.approval_status},
            )

        parsed = ParsedResume.model_validate(version.structured_json)

        output_path = storage.allocate_export_path(
            project.id,
            version.version_number,
            payload.template_id,
            payload.page_size,
            extension="pdf",
        )
        pdf_bytes = await asyncio.to_thread(
            generate_resume_pdf,
            parsed,
            output_path,
            payload.template_id,
            payload.page_size,
            payload.ats_mode,
            section_order=payload.section_order,
        )
        qa_report, qa_status = await asyncio.to_thread(
            inspect_generated_pdf,
            pdf_bytes,
            parsed,
            payload.page_size,
        )

        record = GeneratedDocument(
            project_id=project.id,
            version_id=version.id,
            structured_snapshot=parsed.model_dump(mode="json"),
            markdown_snapshot=version.markdown_content,
            template_id=payload.template_id,
            page_size=payload.page_size,
            ats_mode=payload.ats_mode,
            pdf_path=str(output_path),
            qa_report_json=qa_report.model_dump(mode="json"),
            qa_status=qa_status,
        )
        db.add(record)
        _advance_stage(project, WorkflowStage.EXPORTED)
        await db.commit()
        await db.refresh(record)
        audit_event(
            "export_generated",
            user_id=project.owner_id,
            resource_id=record.id,
            ip_address=resolve_client_ip(request),
        )
        return GeneratedDocumentResponse.from_orm_record(record)


@router.post(
    "/projects/{project_id}/exports/{export_id}/signed-url",
    response_model=SignedUrlResponse,
)
async def create_export_signed_url(
    export_id: str,
    project: ResumeProject = Depends(get_owned_project_or_404),
    db: AsyncSession = Depends(get_db),
) -> SignedUrlResponse:
    """Issue short-lived signed URLs for previewing/downloading a specific export."""
    record = await _get_export_or_404(project.id, export_id, db)
    ttl_seconds = 300
    token = create_signed_download_token(
        user_id=project.owner_id,
        project_id=project.id,
        export_id=record.id,
        ttl_seconds=ttl_seconds,
    )
    base = f"{settings.api_prefix}/projects/{project.id}/exports/{record.id}"
    return SignedUrlResponse(
        pdf_preview_url=f"{base}/pdf?token={token}",
        pdf_download_url=f"{base}/pdf?download=true&token={token}",
        markdown_download_url=f"{base}/markdown?token={token}",
        docx_download_url=f"{base}/docx?token={token}",
        expires_in_seconds=ttl_seconds,
    )


@router.get("/projects/{project_id}/exports/{export_id}/pdf")
async def download_exported_pdf(
    project_id: str,
    export_id: str,
    request: Request,
    download: bool = Query(default=False),
    token: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    storage: StorageService = Depends(get_storage_service),
) -> FileResponse:
    """Serve or download a persisted generated PDF file safely."""
    await _authorize_export_access(
        project_id=project_id,
        export_id=export_id,
        token=token,
        request=request,
        db=db,
    )
    record = await _get_export_or_404(project_id, export_id, db)
    version = await _get_version_or_404(project_id, record.version_id, db)
    exports_dir = storage.get_exports_dir(project_id)
    safe_path = await asyncio.to_thread(
        ensure_export_pdf_file,
        exports_dir=exports_dir,
        pdf_path=record.pdf_path,
        structured_json=record.structured_snapshot or version.structured_json,
        template_id=record.template_id,
        page_size=record.page_size,
        ats_mode=record.ats_mode,
    )
    if safe_path is None or not safe_path.exists():
        raise NotFoundError("Generated PDF file is missing on disk.", code="EXPORT_FILE_MISSING")

    disposition = "attachment" if download else "inline"
    filename = f"resume_{record.template_id}_{record.page_size}.pdf"
    return FileResponse(
        path=safe_path,
        media_type="application/pdf",
        headers={"Content-Disposition": f'{disposition}; filename="{filename}"'},
    )


@router.get("/projects/{project_id}/exports/{export_id}/markdown")
async def download_exported_markdown(
    project_id: str,
    export_id: str,
    request: Request,
    token: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Download canonical Markdown corresponding to an exported resume version."""
    await _authorize_export_access(
        project_id=project_id,
        export_id=export_id,
        token=token,
        request=request,
        db=db,
    )
    record = await _get_export_or_404(project_id, export_id, db)
    version = await _get_version_or_404(project_id, record.version_id, db)
    filename = f"resume_v{version.version_number}.md"
    return Response(
        content=record.markdown_snapshot
        if record.markdown_snapshot is not None
        else version.markdown_content,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/projects/{project_id}/exports/versions/{version_id}/markdown")
async def download_version_markdown(
    version_id: str,
    project: ResumeProject = Depends(get_owned_project_or_404),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Download canonical Markdown directly for a resume version."""
    version = await _get_version_or_404(project.id, version_id, db)
    filename = f"resume_v{version.version_number}.md"
    return Response(
        content=version.markdown_content,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


_DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@router.get("/projects/{project_id}/exports/{export_id}/docx")
async def download_exported_docx(
    project_id: str,
    export_id: str,
    request: Request,
    token: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Download a text-based single-column ATS DOCX corresponding to an exported resume."""
    await _authorize_export_access(
        project_id=project_id,
        export_id=export_id,
        token=token,
        request=request,
        db=db,
    )
    record = await _get_export_or_404(project_id, export_id, db)
    version = await _get_version_or_404(project_id, record.version_id, db)
    parsed = ParsedResume.model_validate(record.structured_snapshot or version.structured_json)
    safe_template = coerce_template_id(record.template_id)
    safe_size = coerce_page_size(record.page_size)
    docx_bytes = await asyncio.to_thread(
        generate_resume_docx,
        parsed,
        template_id=safe_template,
        page_size=safe_size,
    )
    filename = f"resume_{record.template_id}_{record.page_size}.docx"
    return Response(
        content=docx_bytes,
        media_type=_DOCX_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/projects/{project_id}/exports/versions/{version_id}/docx")
async def download_version_docx(
    version_id: str,
    template_id: TemplateId = Query(default="classic_professional"),
    page_size: PageSize = Query(default="letter"),
    project: ResumeProject = Depends(get_owned_project_or_404),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Download a text-based single-column ATS DOCX directly for a resume version."""
    version = await _get_version_or_404(project.id, version_id, db)
    parsed = ParsedResume.model_validate(version.structured_json)
    docx_bytes = await asyncio.to_thread(
        generate_resume_docx,
        parsed,
        template_id=template_id,
        page_size=page_size,
    )
    filename = f"resume_v{version.version_number}.docx"
    return Response(
        content=docx_bytes,
        media_type=_DOCX_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
