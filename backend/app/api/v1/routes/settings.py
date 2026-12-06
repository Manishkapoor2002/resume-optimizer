"""Settings, model registry inspection, and Gemini API connection testing routes."""

import time

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import enforce_ai_guardrails
from app.core.auth import get_current_user
from app.core.config import settings
from app.db.database import get_db
from app.db.models.user import User
from app.schemas.settings import (
    GeminiTestRequest,
    GeminiTestResponse,
    ModelRegistryResponse,
    TaskModelInfo,
)
from app.services.ai.model_config import ModelRegistry
from app.services.ai.router import AIRouter

router = APIRouter(prefix="/settings", tags=["settings"])


def get_ai_router() -> AIRouter:
    """FastAPI dependency returning the centralized AIRouter."""
    return AIRouter()


@router.get("/models", response_model=ModelRegistryResponse)
async def get_model_registry(
    _current_user: User = Depends(get_current_user),
) -> ModelRegistryResponse:
    """Return non-secret Gemini settings and per-task resolved models."""
    registry = ModelRegistry(settings)
    tasks = [
        TaskModelInfo(
            task=cfg.task.value,
            model=cfg.model,
            is_override=cfg.is_override,
            temperature=cfg.temperature,
        )
        for cfg in registry.list_task_configs()
    ]
    return ModelRegistryResponse(
        api_key_configured=settings.gemini_configured,
        default_model=settings.gemini_default_model,
        timeout_seconds=settings.gemini_timeout_seconds,
        max_retries=settings.gemini_max_retries,
        tasks=tasks,
    )


@router.post("/test-gemini", response_model=GeminiTestResponse)
async def test_gemini_connection(
    request: Request,
    payload: GeminiTestRequest | None = None,
    current_user: User = Depends(enforce_ai_guardrails),
    db: AsyncSession = Depends(get_db),
    ai_router: AIRouter = Depends(get_ai_router),
) -> GeminiTestResponse:
    """Verify live Google Gemini API connectivity through the centralized AI router."""
    _ = request
    model_override = payload.model.strip() if payload and payload.model else None
    start = time.perf_counter()
    result = await ai_router.test_connection(
        db=db,
        user_id=current_user.id,
        model_override=model_override,
    )
    latency_ms = int((time.perf_counter() - start) * 1000)
    return GeminiTestResponse(
        success=True,
        model_tested=result.model,
        latency_ms=latency_ms,
        prompt_tokens=result.prompt_tokens,
        completion_tokens=result.completion_tokens,
        total_tokens=result.total_tokens,
        message=f"Connected cleanly to Gemini API using model '{result.model}'.",
    )
