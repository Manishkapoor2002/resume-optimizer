"""Settings, encrypted user API keys, and connection testing routes."""

import time
from typing import Literal

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import enforce_ai_guardrails, enforce_general_rate_limit
from app.api.v1.routes.health import get_system_capabilities
from app.core.auth import get_current_user, require_admin
from app.core.config import settings
from app.core.crypto import encrypt_secret, format_key_hint
from app.core.errors import AppError
from app.core.logging import audit_event
from app.core.rate_limit import resolve_client_ip
from app.db.database import check_database_health, get_db
from app.db.models.base import utc_now
from app.db.models.user import User
from app.schemas.settings import (
    AdminSettingsResponse,
    AIProviderTestRequest,
    AIProviderTestResponse,
    ModelRegistryResponse,
    TaskModelInfo,
    UserDefaultProviderRequest,
    UserGeminiKeyRequest,
    UserNemotronKeyRequest,
)
from app.services.ai.model_config import ModelRegistry
from app.services.ai.router import AIRouter

router = APIRouter(prefix="/settings", tags=["settings"])


def get_ai_router() -> AIRouter:
    """FastAPI dependency returning the centralized AIRouter."""
    return AIRouter()


def _build_registry_response(current_user: User) -> ModelRegistryResponse:
    user_has_gemini = bool(current_user.gemini_api_key_encrypted)
    user_has_nemotron = bool(current_user.nemotron_api_key_encrypted)
    server_has_gemini = settings.gemini_configured
    server_has_nemotron = settings.nemotron_configured

    gemini_source: Literal["user", "server", "none"] = (
        "user" if user_has_gemini else ("server" if server_has_gemini else "none")
    )
    nemotron_source: Literal["user", "server", "none"] = (
        "user" if user_has_nemotron else ("server" if server_has_nemotron else "none")
    )

    default_provider = current_user.default_ai_provider or settings.ai_default_provider
    if default_provider == "nemotron":
        user_has_key = user_has_nemotron
        server_has_key = server_has_nemotron
        active_source = nemotron_source
    else:
        user_has_key = user_has_gemini
        server_has_key = server_has_gemini
        active_source = gemini_source

    is_admin = current_user.role == "admin"
    tasks: list[TaskModelInfo] = []
    if is_admin:
        registry = ModelRegistry(settings)
        tasks = [
            TaskModelInfo(
                task=cfg.task.value,
                provider=cfg.provider,
                model=cfg.model,
                is_override=cfg.is_override,
                temperature=cfg.temperature,
            )
            for cfg in registry.list_task_configs()
        ]

    return ModelRegistryResponse(
        is_admin_view=is_admin,
        api_key_configured=user_has_key or server_has_key,
        user_api_key_configured=user_has_key,
        user_api_key_hint=(
            current_user.nemotron_key_hint
            if default_provider == "nemotron" and user_has_nemotron
            else (current_user.gemini_key_hint if user_has_gemini else None)
        ),
        user_api_key_updated_at=(
            current_user.nemotron_key_updated_at
            if default_provider == "nemotron" and user_has_nemotron
            else (current_user.gemini_key_updated_at if user_has_gemini else None)
        ),
        server_api_key_configured=server_has_key if is_admin else False,
        active_key_source=active_source,
        provider=default_provider,
        default_model=settings.get_model_for_task("extraction", provider=default_provider)
        if is_admin
        else None,
        timeout_seconds=(
            settings.nemotron_timeout_seconds
            if default_provider == "nemotron"
            else settings.gemini_timeout_seconds
        )
        if is_admin
        else None,
        max_retries=(
            settings.nemotron_max_retries
            if default_provider == "nemotron"
            else settings.gemini_max_retries
        )
        if is_admin
        else None,
        tasks=tasks,
        gemini_api_key_configured=user_has_gemini or server_has_gemini,
        gemini_user_key_configured=user_has_gemini,
        gemini_user_key_hint=current_user.gemini_key_hint if user_has_gemini else None,
        gemini_active_source=gemini_source,
        nemotron_api_key_configured=user_has_nemotron or server_has_nemotron,
        nemotron_user_key_configured=user_has_nemotron,
        nemotron_user_key_hint=current_user.nemotron_key_hint if user_has_nemotron else None,
        nemotron_active_source=nemotron_source,
    )


@router.get("/models", response_model=ModelRegistryResponse)
async def get_model_registry(
    current_user: User = Depends(get_current_user),
) -> ModelRegistryResponse:
    """Return user key settings, plus server model routing only for admins."""
    return _build_registry_response(current_user)


@router.get("/admin", response_model=AdminSettingsResponse)
async def get_admin_settings(
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminSettingsResponse:
    """Return full server AI configuration and native system diagnostics (admin-only)."""
    base = _build_registry_response(current_user)
    db_connected = False
    fk_enabled = False
    try:
        db_connected, fk_enabled = await check_database_health(db)
    except Exception:
        db_connected = False
    return AdminSettingsResponse(
        **base.model_dump(),
        database_connected=db_connected,
        foreign_keys_enabled=fk_enabled,
        capabilities=get_system_capabilities(),
    )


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


@router.put("/nemotron-key", response_model=ModelRegistryResponse)
async def save_personal_nemotron_key(
    payload: UserNemotronKeyRequest,
    request: Request,
    current_user: User = Depends(enforce_general_rate_limit),
    db: AsyncSession = Depends(get_db),
) -> ModelRegistryResponse:
    """Encrypt and store a personal Nemotron API key scoped strictly to the current user."""
    current_user.nemotron_api_key_encrypted = encrypt_secret(payload.api_key)
    current_user.nemotron_key_hint = format_key_hint(payload.api_key)
    current_user.nemotron_key_updated_at = utc_now()
    await db.commit()
    await db.refresh(current_user)
    audit_event(
        "user_nemotron_key_updated",
        user_id=current_user.id,
        ip_address=resolve_client_ip(request),
        outcome="success",
    )
    return _build_registry_response(current_user)


@router.delete("/nemotron-key", response_model=ModelRegistryResponse)
async def delete_personal_nemotron_key(
    request: Request,
    current_user: User = Depends(enforce_general_rate_limit),
    db: AsyncSession = Depends(get_db),
) -> ModelRegistryResponse:
    """Remove the user's stored personal Nemotron API key."""
    current_user.nemotron_api_key_encrypted = None
    current_user.nemotron_key_hint = None
    current_user.nemotron_key_updated_at = None
    await db.commit()
    await db.refresh(current_user)
    audit_event(
        "user_nemotron_key_deleted",
        user_id=current_user.id,
        ip_address=resolve_client_ip(request),
        outcome="success",
    )
    return _build_registry_response(current_user)


@router.post("/test-connection", response_model=AIProviderTestResponse)
@router.post("/test-gemini", response_model=AIProviderTestResponse, include_in_schema=False)
async def test_ai_connection(
    request: Request,
    payload: AIProviderTestRequest | None = None,
    current_user: User = Depends(enforce_ai_guardrails),
    db: AsyncSession = Depends(get_db),
    ai_router: AIRouter = Depends(get_ai_router),
) -> AIProviderTestResponse:
    """Verify live AI API connectivity through the centralized AI router."""
    _ = request
    provider = payload.provider if payload else "gemini"
    model_override = payload.model.strip() if payload and payload.model else None
    if model_override and current_user.role != "admin":
        raise AppError(
            code="ADMIN_REQUIRED",
            message="Only administrators can override the test model.",
            status_code=status.HTTP_403_FORBIDDEN,
            retryable=False,
        )
    start = time.perf_counter()
    result = await ai_router.test_connection(
        db=db,
        user_id=current_user.id,
        provider=provider,
        model_override=model_override,
    )
    latency_ms = int((time.perf_counter() - start) * 1000)
    return AIProviderTestResponse(
        success=True,
        provider=provider,
        model_tested=result.model,
        latency_ms=latency_ms,
        prompt_tokens=result.prompt_tokens,
        completion_tokens=result.completion_tokens,
        total_tokens=result.total_tokens,
        message=f"Connected cleanly to {provider.upper()} API using model '{result.model}'.",
    )


@router.put("/default-provider", response_model=ModelRegistryResponse)
async def update_default_provider(
    payload: UserDefaultProviderRequest,
    request: Request,
    current_user: User = Depends(enforce_general_rate_limit),
    db: AsyncSession = Depends(get_db),
) -> ModelRegistryResponse:
    """Update the user's default AI provider preference."""
    current_user.default_ai_provider = payload.provider
    await db.commit()
    await db.refresh(current_user)
    audit_event(
        "user_default_provider_updated",
        user_id=current_user.id,
        ip_address=resolve_client_ip(request),
        outcome="success",
        detail=f"provider={payload.provider}",
    )
    return _build_registry_response(current_user)
