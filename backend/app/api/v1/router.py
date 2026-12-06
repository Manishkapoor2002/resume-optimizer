"""Root API v1 router aggregating domain route modules."""

from fastapi import APIRouter

from app.api.v1.routes import (
    analysis,
    auth,
    evaluation,
    exports,
    feedback,
    health,
    jobs,
    projects,
    resumes,
    rewrite,
    scoring,
    settings,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(projects.router)
api_router.include_router(resumes.router)
api_router.include_router(analysis.router)
api_router.include_router(scoring.router)
api_router.include_router(feedback.router)
api_router.include_router(jobs.router)
api_router.include_router(rewrite.router)
api_router.include_router(exports.router)
api_router.include_router(evaluation.router)
api_router.include_router(settings.router)
