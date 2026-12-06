"""Health and system capabilities endpoint."""

import shutil

import spacy.util
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.database import check_database_health, get_db
from app.schemas.health import HealthResponse, OpenRouterStatus, SystemCapabilities
from app.services.ai.model_config import ModelRegistry

router = APIRouter(tags=["health"])


def _check_weasyprint_available() -> bool:
    try:
        import weasyprint  # type: ignore[import-untyped]  # noqa: F401
    except Exception:
        return False
    return True


def _check_tesseract_available() -> bool:
    return shutil.which(settings.tesseract_cmd) is not None


def _check_spacy_model_available() -> bool:
    try:
        return spacy.util.is_package(settings.spacy_model)
    except Exception:
        return False


@router.get("/health", response_model=HealthResponse)
async def get_health(db: AsyncSession = Depends(get_db)) -> HealthResponse:
    """Return database health, non-secret OpenRouter status, and OS capabilities."""
    db_connected = False
    fk_enabled = False
    try:
        db_connected, fk_enabled = await check_database_health(db)
    except Exception:
        db_connected = False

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
        openrouter=OpenRouterStatus(
            api_key_configured=settings.openrouter_configured,
            base_url=settings.openrouter_base_url,
            default_model=settings.openrouter_default_model,
            task_models=registry.get_task_model_map(),
        ),
        capabilities=capabilities,
    )
