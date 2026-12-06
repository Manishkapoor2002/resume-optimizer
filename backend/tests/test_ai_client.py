"""Tests for centralized GeminiClient, RetryHandler, ResponseParser, and AIRouter."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from google.genai import errors as genai_errors
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import (
    GeminiAuthError,
    GeminiMalformedResponseError,
    GeminiModelUnavailableError,
    GeminiNotConfiguredError,
    GeminiTimeoutError,
)
from app.db.models import AIUsageLog
from app.services.ai.client import GeminiClient
from app.services.ai.model_config import AITask, ModelRegistry
from app.services.ai.router import AIRouter


class SampleStructuredOutput(BaseModel):
    summary: str
    score: int


def _fake_gemini_response(content: str, model: str = "gemini-3.5-flash-lite") -> SimpleNamespace:
    return SimpleNamespace(
        model=model,
        status="completed",
        output_text=content,
        steps=None,
        usage=SimpleNamespace(
            total_input_tokens=15,
            total_output_tokens=25,
            total_tokens=40,
        ),
    )


def _mock_genai_sdk(create_mock: AsyncMock) -> SimpleNamespace:
    return SimpleNamespace(
        aio=SimpleNamespace(
            interactions=SimpleNamespace(create=create_mock),
        )
    )


def _client_error(status_code: int, message: str = "error") -> genai_errors.ClientError:
    return genai_errors.ClientError(
        status_code,
        {"error": {"message": message}},
        None,
    )


async def test_missing_api_key_raises_not_configured() -> None:
    client = GeminiClient(app_settings=Settings(gemini_api_key=""))
    with pytest.raises(GeminiNotConfiguredError):
        await client.complete(
            model="gemini-3.5-flash-lite",
            system_prompt="sys",
            user_prompt="user",
        )


async def test_ai_router_parses_fenced_json_passes_schema_and_logs_usage(
    test_db_session: AsyncSession,
) -> None:
    generate_mock = AsyncMock(
        return_value=_fake_gemini_response(
            '```json\n{"summary": "Strong", "score": 85}\n```',
            model="gemini-4-hydrogen",
        )
    )
    app_settings = Settings(_env_file=None, gemini_api_key="AIzaSyTestKey123", gemini_max_retries=1)  # type: ignore[call-arg]
    client = GeminiClient(
        app_settings=app_settings,
        sdk_client=_mock_genai_sdk(generate_mock),  # type: ignore[arg-type]
    )
    router = AIRouter(app_settings=app_settings, client=client)

    parsed, result = await router.generate_structured(
        task=AITask.ANALYSIS,
        system_prompt="Return JSON",
        user_prompt="Analyze resume",
        response_schema=SampleStructuredOutput,
        db=test_db_session,
    )

    assert parsed.summary == "Strong"
    assert parsed.score == 85
    assert result.total_tokens == 40

    call_kwargs = generate_mock.call_args.kwargs
    assert call_kwargs["api_version"] == "v1beta"
    assert call_kwargs["model"] == "gemini-4-hydrogen"
    assert call_kwargs["response_mime_type"] == "application/json"
    assert call_kwargs["response_format"] == SampleStructuredOutput.model_json_schema()
    assert call_kwargs["generation_config"]["temperature"] == 1.0

    logs = (await test_db_session.execute(select(AIUsageLog))).scalars().all()
    assert len(logs) == 1
    assert logs[0].success is True
    assert logs[0].total_tokens == 40
    assert logs[0].task_type == "analysis"


async def test_response_schema_rejected_falls_back_gracefully() -> None:
    bad_req = _client_error(400, "response_schema not supported for this experimental model")
    generate_mock = AsyncMock(
        side_effect=[
            bad_req,
            _fake_gemini_response('{"summary": "Fallback ok", "score": 70}'),
        ]
    )
    app_settings = Settings(gemini_api_key="AIzaSyTestKey123")
    client = GeminiClient(
        app_settings=app_settings,
        sdk_client=_mock_genai_sdk(generate_mock),  # type: ignore[arg-type]
    )

    result = await client.complete(
        model="gemini-custom",
        system_prompt="Return JSON",
        user_prompt="Ping",
        expect_json=True,
        response_schema=SampleStructuredOutput,
    )

    assert generate_mock.call_count == 2
    first_call = generate_mock.call_args_list[0].kwargs
    second_call = generate_mock.call_args_list[1].kwargs
    assert first_call["response_format"] == SampleStructuredOutput.model_json_schema()
    assert "response_format" not in second_call
    assert second_call["response_mime_type"] == "application/json"
    assert "Fallback ok" in result.content


async def test_rate_limit_retries_then_succeeds(test_db_session: AsyncSession) -> None:
    rate_err = _client_error(429, "Quota exceeded")
    recovered = _fake_gemini_response(
        '{"summary": "Recovered", "score": 90}',
        model="gemini-decision-1",
    )
    generate_mock = AsyncMock(side_effect=[rate_err, recovered])
    app_settings = Settings(gemini_api_key="AIzaSyTestKey123", gemini_max_retries=2)
    client = GeminiClient(
        app_settings=app_settings,
        sdk_client=_mock_genai_sdk(generate_mock),  # type: ignore[arg-type]
    )
    router = AIRouter(app_settings=app_settings, client=client)

    parsed, _ = await router.generate_structured(
        task=AITask.SCORING,
        system_prompt="Score",
        user_prompt="Resume",
        response_schema=SampleStructuredOutput,
        db=test_db_session,
    )
    assert parsed.score == 90
    assert generate_mock.call_count == 2
    assert generate_mock.call_args_list[0].kwargs["model"] == "gemini-decision-1"


async def test_auth_error_fails_fast_and_logs_error(test_db_session: AsyncSession) -> None:
    auth_err = _client_error(403, "API key not valid")
    generate_mock = AsyncMock(side_effect=auth_err)
    app_settings = Settings(gemini_api_key="AIzaSyInvalidKey", gemini_max_retries=3)
    client = GeminiClient(
        app_settings=app_settings,
        sdk_client=_mock_genai_sdk(generate_mock),  # type: ignore[arg-type]
    )
    router = AIRouter(app_settings=app_settings, client=client)

    with pytest.raises(GeminiAuthError):
        await router.generate_structured(
            task=AITask.ANALYSIS,
            system_prompt="Analyze",
            user_prompt="Resume",
            response_schema=SampleStructuredOutput,
            db=test_db_session,
        )

    assert generate_mock.call_count == 1
    logs = (await test_db_session.execute(select(AIUsageLog))).scalars().all()
    assert len(logs) == 1
    assert logs[0].success is False
    assert logs[0].error_code == "GEMINI_AUTH_FAILED"


async def test_unavailable_model_timeout_and_malformed_json() -> None:
    app_settings = Settings(gemini_api_key="AIzaSyTestKey123", gemini_max_retries=0)

    not_found = _client_error(404, "Model not found")
    client_404 = GeminiClient(
        app_settings=app_settings,
        sdk_client=_mock_genai_sdk(AsyncMock(side_effect=not_found)),  # type: ignore[arg-type]
    )
    with pytest.raises(GeminiModelUnavailableError):
        await client_404.complete(model="gemini-missing", system_prompt="s", user_prompt="u")

    timeout_err = httpx.ReadTimeout("timeout")
    client_timeout = GeminiClient(
        app_settings=app_settings,
        sdk_client=_mock_genai_sdk(AsyncMock(side_effect=timeout_err)),  # type: ignore[arg-type]
    )
    with pytest.raises(GeminiTimeoutError):
        await client_timeout.complete(
            model="gemini-3.5-flash-lite", system_prompt="s", user_prompt="u"
        )

    router = AIRouter(
        app_settings=app_settings,
        client=GeminiClient(
            app_settings=app_settings,
            sdk_client=_mock_genai_sdk(
                AsyncMock(return_value=_fake_gemini_response("not json at all"))
            ),  # type: ignore[arg-type]
        ),
    )
    with pytest.raises(GeminiMalformedResponseError):
        await router.generate_structured(
            task=AITask.EXTRACTION,
            system_prompt="s",
            user_prompt="u",
            response_schema=SampleStructuredOutput,
        )


def test_task_model_registry_matches_user_gemini_defaults() -> None:
    registry = ModelRegistry(Settings(_env_file=None, gemini_api_key="AIzaTest"))  # type: ignore[call-arg]
    models = registry.get_task_model_map()
    assert models == {
        "extraction": "gemini-3.5-flash-lite",
        "analysis": "gemini-4-hydrogen",
        "scoring": "gemini-decision-1",
        "feedback": "gemini-3.8-flash",
        "jd_matching": "gemini-3.8-flash",
        "rewrite": "gemini-4-hydrogen",
        "evaluation": "gemini-4-hydrogen",
    }
    assert registry.get_task_config(AITask.ANALYSIS).temperature == 1.0
    assert registry.get_task_config(AITask.SCORING).temperature == 0.0
    assert registry.get_task_config(AITask.REWRITE).temperature == 1.0


async def test_client_hits_v1beta_interactions_endpoint() -> None:
    """Verify real genai.Client transport hits POST /v1beta/interactions."""
    from google import genai
    from google.genai import types as genai_types

    captured_urls: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        captured_urls.append(str(request.url))
        return httpx.Response(
            200,
            json={
                "id": "int_1",
                "model": "gemini-3.8-flash",
                "status": "completed",
                "steps": [
                    {
                        "type": "model_output",
                        "content": [{"type": "text", "text": '{"summary": "Ok", "score": 88}'}],
                    }
                ],
                "usage": {"total_input_tokens": 9, "total_output_tokens": 6, "total_tokens": 15},
            },
        )

    async_http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    sdk = genai.Client(
        api_key="AIzaDummyKey123",
        http_options=genai_types.HttpOptions(api_version="v1beta", httpx_async_client=async_http),
    )
    client = GeminiClient(app_settings=Settings(gemini_api_key="AIzaDummyKey123"), sdk_client=sdk)
    res = await client.complete(
        model="gemini-3.8-flash",
        system_prompt="Return JSON",
        user_prompt="Ping",
        response_schema=SampleStructuredOutput,
    )
    assert captured_urls == ["https://generativelanguage.googleapis.com/v1beta/interactions"]
    assert res.total_tokens == 15
    assert '"score": 88' in res.content
