"""Health and system capabilities endpoint."""

import spacy.util
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import authenticate_request
from app.core.config import settings
from app.core.errors import AppError
from app.db.database import check_database_health, get_db
from app.schemas.health import GeminiStatus, HealthResponse, SystemCapabilities
from app.services.ai.model_config import ModelRegistry
from app.services.documents.extractor import resolve_tesseract_cmd

router = APIRouter(tags=["health"])


def _check_weasyprint_available() -> bool:
    try:
        import weasyprint  # type: ignore[import-untyped]  # noqa: F401
    except Exception:
        return False
    return True


def _check_tesseract_available() -> bool:
    return resolve_tesseract_cmd() is not None


def _check_spacy_model_available() -> bool:
    try:
        return spacy.util.is_package(settings.spacy_model)
    except Exception:
        return False


@router.get("/health", response_model=HealthResponse)
async def get_health(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> HealthResponse:
    """Return database health, non-secret Gemini status, and OS capabilities."""
    db_connected = False
    fk_enabled = False
    user_has_key = False
    try:
        db_connected, fk_enabled = await check_database_health(db)
    except Exception:
        db_connected = False

    if db_connected:
        try:
            user, _ = await authenticate_request(request, db, enforce_csrf=False)
            user_has_key = bool(user.gemini_api_key_encrypted)
        except AppError:
            user_has_key = False

    registry = ModelRegistry(settings)
    capabilities = SystemCapabilities(
        tesseract_available=_check_tesseract_available(),
        weasyprint_available=_check_weasyprint_available(),
        spacy_model_loaded=_check_spacy_model_available(),
    )

    return HealthResponse(
        status="ok" if db_connected else "degraded",
        app_name=settings.app_name,
        app_version=settings.app_version,
        database_connected=db_connected,
        foreign_keys_enabled=fk_enabled,
        gemini=GeminiStatus(
            api_key_configured=settings.gemini_configured or user_has_key,
            default_model=settings.gemini_default_model,
            task_models=registry.get_task_model_map(),
        ),
        capabilities=capabilities,
    )
