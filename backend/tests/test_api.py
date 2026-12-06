"""API endpoint, error envelope, lock, and storage cleanup tests."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from httpx import AsyncClient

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
    assert data["foreign_keys_enabled"] is True
    assert "gemini_api_key" not in str(data)
    assert data["gemini"]["default_model"] == "gemini-3.5-flash-lite"
    assert "capabilities" in data
    assert isinstance(data["capabilities"]["weasyprint_available"], bool)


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
    assert len(models_data["tasks"]) == 7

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
