"""API endpoint, error envelope, lock, and storage cleanup tests."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

import app.core.errors as errors_module
from app.api.v1.routes.settings import get_ai_router
from app.core.config import Settings
from app.core.errors import GeminiAuthError, OperationInProgressError
from app.services.ai.client import GeminiClient
from app.services.ai.router import AIRouter
from app.services.locks import ProjectLockManager
from app.services.storage import StorageService


async def test_health_endpoint_returns_capabilities_without_secrets(
    api_client: AsyncClient,
) -> None:
    response = await api_client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()

    assert data["status"] == "ok"
    assert data["database_connected"] is True
    assert data["foreign_keys_enabled"] is False
    assert "gemini_api_key" not in str(data)
    assert data["gemini"]["default_model"] == ""
    assert data["gemini"]["task_models"] == {}
    assert "capabilities" in data
    assert data["capabilities"]["weasyprint_available"] is False


async def test_project_crud_privacy_and_storage_cleanup(
    api_client: AsyncClient,
    test_storage: StorageService,
) -> None:
    # Create
    create_resp = await api_client.post(
        "/api/v1/projects",
        json={
            "title": "Senior Backend Role",
            "target_role": "Staff Engineer",
            "target_seniority": "staff",
        },
    )
    assert create_resp.status_code == 201
    project = create_resp.json()
    project_id = project["id"]
    assert project["current_stage"] == "created"
    assert project["privacy_acknowledged_at"] is None
    assert test_storage.get_project_dir(project_id).exists()

    # List
    list_resp = await api_client.get("/api/v1/projects")
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1

    # Acknowledge privacy
    priv_resp = await api_client.post(f"/api/v1/projects/{project_id}/acknowledge-privacy")
    assert priv_resp.status_code == 200
    assert priv_resp.json()["privacy_acknowledged_at"] is not None

    # Update
    patch_resp = await api_client.patch(
        f"/api/v1/projects/{project_id}",
        json={"title": "Updated Title"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["title"] == "Updated Title"

    # Delete removes DB + storage folder
    del_resp = await api_client.delete(f"/api/v1/projects/{project_id}")
    assert del_resp.status_code == 204
    assert not test_storage.get_project_dir(project_id).exists()

    # Fetch after delete returns standardized error envelope
    get_resp = await api_client.get(f"/api/v1/projects/{project_id}")
    assert get_resp.status_code == 404
    err_body = get_resp.json()
    assert err_body["error"]["code"] == "PROJECT_NOT_FOUND"
    assert err_body["error"]["retryable"] is False


async def test_validation_error_uses_standard_envelope(api_client: AsyncClient) -> None:
    resp = await api_client.post("/api/v1/projects", json={"title": ""})
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"


async def test_settings_models_and_gemini_test_endpoint(
    api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    models_resp = await api_client.get("/api/v1/settings/models")
    assert models_resp.status_code == 200
    models_data = models_resp.json()
    assert models_data["provider"] == "google-gemini"
    assert models_data["is_admin_view"] is False
    assert models_data["tasks"] == []
    assert models_data["default_model"] is None

    admin_resp = await api_client.get("/api/v1/settings/admin")
    assert admin_resp.status_code == 403
    assert admin_resp.json()["error"]["code"] == "ADMIN_REQUIRED"

    model_override_resp = await api_client.post(
        "/api/v1/settings/test-gemini",
        json={"model": "gemini-4-hydrogen"},
    )
    assert model_override_resp.status_code == 403
    assert model_override_resp.json()["error"]["code"] == "ADMIN_REQUIRED"

    # Mock AIRouter on FastAPI app
    mock_sdk = SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(
                generate_content=AsyncMock(
                    return_value=SimpleNamespace(
                        model_version="gemini-3.5-flash-lite",
                        text='{"status": "ok"}',
                        parsed=None,
                        usage_metadata=SimpleNamespace(
                            prompt_token_count=5,
                            candidates_token_count=5,
                            total_token_count=10,
                        ),
                    )
                )
            )
        )
    )
    app_settings = Settings(gemini_api_key="AIzaSyTestKey")
    mock_router = AIRouter(
        app_settings=app_settings,
        client=GeminiClient(app_settings=app_settings, sdk_client=mock_sdk),  # type: ignore[arg-type]
    )

    transport_app = api_client._transport.app  # type: ignore[attr-defined]
    transport_app.dependency_overrides[get_ai_router] = lambda: mock_router

    test_resp = await api_client.post("/api/v1/settings/test-gemini", json={})
    assert test_resp.status_code == 200
    assert test_resp.json()["success"] is True
    assert test_resp.json()["total_tokens"] == 10

    # Auth failure returns standard error envelope
    failing_router = AsyncMock()
    failing_router.test_connection.side_effect = GeminiAuthError()
    transport_app.dependency_overrides[get_ai_router] = lambda: failing_router

    log_mock = Mock()
    monkeypatch.setattr(errors_module, "logger", log_mock)
    fail_resp = await api_client.post("/api/v1/settings/test-gemini", json={})
    assert fail_resp.status_code == 502
    assert fail_resp.json()["error"]["code"] == "GEMINI_AUTH_FAILED"
    logged_response = log_mock.warning.call_args.kwargs["response"]
    assert logged_response == fail_resp.json()


async def test_project_lock_manager_blocks_concurrent_runs() -> None:
    manager = ProjectLockManager()
    async with manager.acquire("proj-1", "analysis"):
        with pytest.raises(OperationInProgressError) as exc_info:
            async with manager.acquire("proj-1", "analysis"):
                pass
        assert exc_info.value.code == "OPERATION_IN_PROGRESS"
        assert exc_info.value.retryable is True


async def test_user_personal_gemini_key_encrypted_isolated_and_routed(
    api_client: AsyncClient,
    second_user_client: AsyncClient,
    test_db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """User personal Gemini key is encrypted at rest, masked in responses, and isolated."""
    from sqlalchemy import select

    from app.core.config import settings
    from app.db.models.user import User

    monkeypatch.setattr(settings, "gemini_api_key", "")
    personal_secret = "AIzaSyPersonalUserKeySecret1234567890"

    # Invalid whitespace key fails closed
    bad_resp = await api_client.put(
        "/api/v1/settings/gemini-key",
        json={"api_key": "AIza invalid key with spaces"},
    )
    assert bad_resp.status_code == 422

    # Save valid personal key
    save_resp = await api_client.put(
        "/api/v1/settings/gemini-key",
        json={"api_key": personal_secret},
    )
    assert save_resp.status_code == 200
    body = save_resp.json()
    assert body["api_key_configured"] is True
    assert body["user_api_key_configured"] is True
    assert body["active_key_source"] == "user"
    assert body["user_api_key_hint"] == "...7890"
    assert personal_secret not in save_resp.text

    # Stored ciphertext is encrypted at rest (no plaintext key in DB)
    users = (await test_db_session.execute(select(User))).scalars().all()
    user_a = next(u for u in users if u.email == "testuser@example.com")
    assert user_a.gemini_api_key_encrypted is not None
    assert personal_secret not in user_a.gemini_api_key_encrypted

    # User A's health shows configured while User B remains isolated
    health_a = await api_client.get("/api/v1/health")
    assert health_a.json()["gemini"]["api_key_configured"] is True

    models_b = await second_user_client.get("/api/v1/settings/models")
    assert models_b.status_code == 200
    assert models_b.json()["user_api_key_configured"] is False
    assert models_b.json()["active_key_source"] == "none"

    # AIRouter resolves User A's decrypted personal key and leaves User B unconfigured
    router = AIRouter()
    client_a = await router._resolve_client_for_call(
        db=test_db_session,
        user_id=user_a.id,
        project_id=None,
    )
    assert client_a._api_key_override == personal_secret

    user_b = next(u for u in users if u.email == "seconduser@example.com")
    client_b = await router._resolve_client_for_call(
        db=test_db_session,
        user_id=user_b.id,
        project_id=None,
    )
    assert client_b._api_key_override is None

    # Delete clears stored credentials cleanly
    del_resp = await api_client.delete("/api/v1/settings/gemini-key")
    assert del_resp.status_code == 200
    assert del_resp.json()["user_api_key_configured"] is False
    assert del_resp.json()["active_key_source"] == "none"


async def test_admin_role_allows_full_settings_and_prevents_register_escalation(
    api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import settings

    # Public registration must reject self-assigned role field (extra="forbid")
    escalation = await api_client.post(
        "/api/v1/auth/register",
        json={
            "email": "attacker@example.com",
            "full_name": "Attacker",
            "password": "StrongPassword123!",
            "role": "admin",
        },
    )
    assert escalation.status_code == 422

    # Allowlisted admin email receives admin role and full settings/health diagnostics
    monkeypatch.setattr(settings, "admin_emails", ["boss@example.com"])
    reg_admin = await api_client.post(
        "/api/v1/auth/register",
        json={
            "email": "boss@example.com",
            "full_name": "Platform Admin",
            "password": "StrongPassword123!",
        },
    )
    assert reg_admin.status_code == 201
    admin_payload = reg_admin.json()
    assert admin_payload["user"]["role"] == "admin"

    headers = {"Authorization": f"Bearer {admin_payload['access_token']}"}
    admin_settings = await api_client.get("/api/v1/settings/admin", headers=headers)
    assert admin_settings.status_code == 200
    admin_data = admin_settings.json()
    assert admin_data["is_admin_view"] is True
    assert len(admin_data["tasks"]) == 7
    assert admin_data["foreign_keys_enabled"] is True
    assert isinstance(admin_data["capabilities"]["weasyprint_available"], bool)

    admin_health = await api_client.get("/api/v1/health", headers=headers)
    assert admin_health.status_code == 200
    assert admin_health.json()["foreign_keys_enabled"] is True
    assert admin_health.json()["gemini"]["default_model"] == "gemini-3.5-flash-lite"
