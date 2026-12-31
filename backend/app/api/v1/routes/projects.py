"""Project management CRUD and privacy acknowledgment routes."""

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_owned_project_or_404
from app.core.auth import get_current_user
from app.core.config import settings
from app.core.errors import ConflictError
from app.core.logging import audit_event
from app.core.rate_limit import enforce_rate_limit, resolve_client_ip
from app.db.database import get_db
from app.db.models.base import utc_now
from app.db.models.project import ResumeProject
from app.db.models.user import User
from app.schemas.project import (
    ProjectCreate,
    ProjectListResponse,
    ProjectResponse,
    ProjectUpdate,
)
from app.services.locks import project_lock_manager
from app.services.storage import StorageService

router = APIRouter(prefix="/projects", tags=["projects"])


def get_storage_service() -> StorageService:
    """FastAPI dependency returning the local storage service."""
    return StorageService()


@router.get("", response_model=ProjectListResponse)
async def list_projects(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectListResponse:
    """List resume optimization projects owned by the authenticated user."""
    enforce_rate_limit(
        request,
        scope="general",
        limit=settings.rate_limit_general_per_minute,
        user_id=current_user.id,
    )
    stmt = (
        select(ResumeProject)
        .where(ResumeProject.owner_id == current_user.id)
        .order_by(ResumeProject.updated_at.desc())
    )
    projects = list((await db.execute(stmt)).scalars().all())
    return ProjectListResponse(
        projects=[ProjectResponse.model_validate(project) for project in projects],
        total=len(projects),
    )


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    storage: StorageService = Depends(get_storage_service),
) -> ProjectResponse:
    """Create a new resume optimization project owned by current_user."""
    enforce_rate_limit(
        request,
        scope="general",
        limit=settings.rate_limit_general_per_minute,
        user_id=current_user.id,
    )
    project = ResumeProject(
        owner_id=current_user.id,
        title=payload.title.strip(),
        target_role=payload.target_role.strip() if payload.target_role else None,
        target_seniority=payload.target_seniority.strip() if payload.target_seniority else None,
    )
    db.add(project)
    await db.commit()
    await db.refresh(project)
    storage.get_project_dir(project.id).mkdir(parents=True, exist_ok=True)
    return ProjectResponse.model_validate(project)


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project: ResumeProject = Depends(get_owned_project_or_404),
) -> ProjectResponse:
    """Fetch a single owned resume project by ID."""
    return ProjectResponse.model_validate(project)


@router.patch("/{project_id}", response_model=ProjectResponse)
async def update_project(
    payload: ProjectUpdate,
    project: ResumeProject = Depends(get_owned_project_or_404),
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    """Update owned project title, target role, or target seniority."""
    if payload.title is not None:
        project.title = payload.title.strip()
    if payload.target_role is not None:
        project.target_role = payload.target_role.strip() or None
    if payload.target_seniority is not None:
        project.target_seniority = payload.target_seniority.strip() or None
    await db.commit()
    await db.refresh(project)
    return ProjectResponse.model_validate(project)


@router.post("/{project_id}/acknowledge-privacy", response_model=ProjectResponse)
async def acknowledge_privacy(
    project: ResumeProject = Depends(get_owned_project_or_404),
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    """Record explicit user acknowledgment that extracted text is sent to Gemini API."""
    if project.privacy_acknowledged_at is None:
        project.privacy_acknowledged_at = utc_now()
        await db.commit()
        await db.refresh(project)
    return ProjectResponse.model_validate(project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    request: Request,
    project: ResumeProject = Depends(get_owned_project_or_404),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    storage: StorageService = Depends(get_storage_service),
) -> Response:
    """Delete an owned project, cascading all DB rows and removing all local files."""
    pid = project.id
    async with project_lock_manager.acquire(pid, "project deletion"):
        try:
            storage.delete_project_files(pid)
        except OSError as exc:
            raise ConflictError(
                "File cleanup failed. Retry project deletion.",
                code="PROJECT_DELETE_RETRY",
                retryable=True,
            ) from exc
        await db.delete(project)
        await db.commit()
    audit_event(
        "project_deleted",
        user_id=current_user.id,
        resource_id=pid,
        ip_address=resolve_client_ip(request),
        outcome="success",
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
