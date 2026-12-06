"""Project management CRUD and privacy acknowledgment routes."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.db.database import get_db
from app.db.models.base import utc_now
from app.db.models.project import ResumeProject
from app.schemas.project import (
    ProjectCreate,
    ProjectListResponse,
    ProjectResponse,
    ProjectUpdate,
)
from app.services.storage import StorageService

router = APIRouter(prefix="/projects", tags=["projects"])


def get_storage_service() -> StorageService:
    """FastAPI dependency returning the local storage service."""
    return StorageService()


@router.get("", response_model=ProjectListResponse)
async def list_projects(db: AsyncSession = Depends(get_db)) -> ProjectListResponse:
    """List all resume optimization projects ordered by most recently updated."""
    result = await db.execute(select(ResumeProject).order_by(ResumeProject.updated_at.desc()))
    projects = list(result.scalars().all())
    return ProjectListResponse(
        projects=[ProjectResponse.model_validate(project) for project in projects],
        total=len(projects),
    )


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectCreate,
    db: AsyncSession = Depends(get_db),
    storage: StorageService = Depends(get_storage_service),
) -> ProjectResponse:
    """Create a new resume optimization project and allocate its local storage directory."""
    project = ResumeProject(
        title=payload.title.strip(),
        target_role=payload.target_role.strip() if payload.target_role else None,
        target_seniority=payload.target_seniority.strip() if payload.target_seniority else None,
    )
    db.add(project)
    await db.commit()
    await db.refresh(project)
    storage.get_project_dir(project.id).mkdir(parents=True, exist_ok=True)
    return ProjectResponse.model_validate(project)


async def _get_project_or_404(project_id: str, db: AsyncSession) -> ResumeProject:
    result = await db.execute(select(ResumeProject).where(ResumeProject.id == project_id))
    project = result.scalar_one_or_none()
    if project is None:
        raise NotFoundError(f"Project '{project_id}' was not found.", code="PROJECT_NOT_FOUND")
    return project


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: str,
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    """Fetch a single resume project by ID."""
    project = await _get_project_or_404(project_id, db)
    return ProjectResponse.model_validate(project)


@router.patch("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: str,
    payload: ProjectUpdate,
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    """Update project title, target role, or target seniority."""
    project = await _get_project_or_404(project_id, db)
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
    project_id: str,
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    """Record explicit user acknowledgment that extracted text is sent to OpenRouter."""
    project = await _get_project_or_404(project_id, db)
    if project.privacy_acknowledged_at is None:
        project.privacy_acknowledged_at = utc_now()
        await db.commit()
        await db.refresh(project)
    return ProjectResponse.model_validate(project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: str,
    db: AsyncSession = Depends(get_db),
    storage: StorageService = Depends(get_storage_service),
) -> Response:
    """Delete a project, cascading all DB rows and removing all local files."""
    project = await _get_project_or_404(project_id, db)
    await db.delete(project)
    await db.commit()
    storage.delete_project_files(project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
