"""Root API v1 router aggregating domain route modules."""

from fastapi import APIRouter

from app.api.v1.routes import (
    health,
    projects,
    resumes,
    settings,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(projects.router)
api_router.include_router(resumes.router)
api_router.include_router(settings.router)
