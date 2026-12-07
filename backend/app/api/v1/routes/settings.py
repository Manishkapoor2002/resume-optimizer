"""Settings, encrypted user Gemini API keys, and connection testing routes."""

import time
from typing import Literal

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import enforce_ai_guardrails, enforce_general_rate_limit
from app.core.auth import get_current_user
from app.core.config import settings
from app.core.crypto import encrypt_secret, format_key_hint
from app.core.logging import audit_event
from app.core.rate_limit import resolve_client_ip
from app.db.database import get_db
from app.db.models.base import utc_now
from app.db.models.user import User
from app.schemas.settings import (
    GeminiTestRequest,
    GeminiTestResponse,
    ModelRegistryResponse,
    TaskModelInfo,
    UserGeminiKeyRequest,
)
from app.services.ai.model_config import ModelRegistry
from app.services.ai.router import AIRouter

router = APIRouter(prefix="/settings", tags=["settings"])


def get_ai_router() -> AIRouter:
    """FastAPI dependency returning the centralized AIRouter."""
    return AIRouter()


def _build_registry_response(current_user: User) -> ModelRegistryResponse:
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
    user_has_key = bool(current_user.gemini_api_key_encrypted)
    server_has_key = settings.gemini_configured
    active_source: Literal["user", "server", "none"] = (
        "user" if user_has_key else ("server" if server_has_key else "none")
    )
    return ModelRegistryResponse(
        api_key_configured=user_has_key or server_has_key,
        user_api_key_configured=user_has_key,
        user_api_key_hint=current_user.gemini_key_hint if user_has_key else None,
        user_api_key_updated_at=current_user.gemini_key_updated_at if user_has_key else None,
        server_api_key_configured=server_has_key,
        active_key_source=active_source,
        default_model=settings.gemini_default_model,
        timeout_seconds=settings.gemini_timeout_seconds,
        max_retries=settings.gemini_max_retries,
        tasks=tasks,
    )


@router.get("/models", response_model=ModelRegistryResponse)
async def get_model_registry(
    current_user: User = Depends(get_current_user),
) -> ModelRegistryResponse:
    """Return non-secret Gemini settings, active key source, and per-task resolved models."""
    return _build_registry_response(current_user)


@router.put("/gemini-key", response_model=ModelRegistryResponse)
async def save_personal_gemini_key(
    payload: UserGeminiKeyRequest,
    request: Request,
    current_user: User = Depends(enforce_general_rate_limit),
    db: AsyncSession = Depends(get_db),
) -> ModelRegistryResponse:
    """Encrypt and store a personal Gemini API key scoped strictly to the current user."""
    current_user.gemini_api_key_encrypted = encrypt_secret(payload.api_key)
    current_user.gemini_key_hint = format_key_hint(payload.api_key)
    current_user.gemini_key_updated_at = utc_now()
    await db.commit()
    await db.refresh(current_user)
    audit_event(
        "user_gemini_key_updated",
        user_id=current_user.id,
        ip_address=resolve_client_ip(request),
        outcome="success",
    )
    return _build_registry_response(current_user)


@router.delete("/gemini-key", response_model=ModelRegistryResponse)
async def delete_personal_gemini_key(
    request: Request,
    current_user: User = Depends(enforce_general_rate_limit),
    db: AsyncSession = Depends(get_db),
) -> ModelRegistryResponse:
    """Remove the user's stored personal Gemini API key."""
    current_user.gemini_api_key_encrypted = None
    current_user.gemini_key_hint = None
    current_user.gemini_key_updated_at = None
    await db.commit()
    await db.refresh(current_user)
    audit_event(
        "user_gemini_key_deleted",
        user_id=current_user.id,
        ip_address=resolve_client_ip(request),
        outcome="success",
    )
    return _build_registry_response(current_user)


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
