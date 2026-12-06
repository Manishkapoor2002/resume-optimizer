"""Settings, model registry inspection, and OpenRouter connection testing routes."""

import time

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.database import get_db
from app.schemas.settings import (
    ModelRegistryResponse,
    OpenRouterTestRequest,
    OpenRouterTestResponse,
    TaskModelInfo,
)
from app.services.ai.model_config import ModelRegistry
from app.services.ai.router import AIRouter

router = APIRouter(prefix="/settings", tags=["settings"])


def get_ai_router() -> AIRouter:
    """FastAPI dependency returning the centralized AIRouter."""
    return AIRouter()


@router.get("/models", response_model=ModelRegistryResponse)
async def get_model_registry() -> ModelRegistryResponse:
    """Return non-secret OpenRouter settings and per-task resolved models."""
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
        api_key_configured=settings.openrouter_configured,
        base_url=settings.openrouter_base_url,
        default_model=settings.openrouter_default_model,
        timeout_seconds=settings.openrouter_timeout_seconds,
        max_retries=settings.openrouter_max_retries,
        tasks=tasks,
    )


@router.post("/test-openrouter", response_model=OpenRouterTestResponse)
async def test_openrouter_connection(
    payload: OpenRouterTestRequest | None = None,
    db: AsyncSession = Depends(get_db),
    ai_router: AIRouter = Depends(get_ai_router),
) -> OpenRouterTestResponse:
    """Verify live OpenRouter connectivity through the centralized AI router."""
    model_override = payload.model.strip() if payload and payload.model else None
    start = time.perf_counter()
    result = await ai_router.test_connection(db=db, model_override=model_override)
    latency_ms = int((time.perf_counter() - start) * 1000)
    return OpenRouterTestResponse(
        success=True,
        model_tested=result.model,
        latency_ms=latency_ms,
        prompt_tokens=result.prompt_tokens,
        completion_tokens=result.completion_tokens,
        total_tokens=result.total_tokens,
        message=f"Connected cleanly to OpenRouter using model '{result.model}'.",
    )
