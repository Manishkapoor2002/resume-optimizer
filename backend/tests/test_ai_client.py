"""Tests for centralized OpenRouterClient, RetryHandler, ResponseParser, and AIRouter."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from openai import (
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    NotFoundError,
    RateLimitError,
)
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import (
    OpenRouterAuthError,
    OpenRouterMalformedResponseError,
    OpenRouterModelUnavailableError,
    OpenRouterNotConfiguredError,
    OpenRouterTimeoutError,
)
from app.db.models import AIUsageLog
from app.services.ai.client import OpenRouterClient
from app.services.ai.model_config import AITask
from app.services.ai.router import AIRouter


class SampleStructuredOutput(BaseModel):
    summary: str
    score: int


def _fake_openai_response(content: str, model: str = "openai/gpt-4o-mini") -> SimpleNamespace:
    return SimpleNamespace(
        model=model,
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=SimpleNamespace(prompt_tokens=15, completion_tokens=25, total_tokens=40),
    )


def _httpx_response(status_code: int) -> httpx.Response:
    return httpx.Response(
        status_code=status_code,
        request=httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions"),
    )


async def test_missing_api_key_raises_not_configured() -> None:
    client = OpenRouterClient(app_settings=Settings(openrouter_api_key=""))
    with pytest.raises(OpenRouterNotConfiguredError):
        await client.complete(
            model="openai/gpt-4o-mini",
            system_prompt="sys",
            user_prompt="user",
        )


async def test_ai_router_parses_fenced_json_and_logs_usage(test_db_session: AsyncSession) -> None:
    mock_sdk = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=AsyncMock(
                    return_value=_fake_openai_response(
                        '```json\n{"summary": "Strong", "score": 85}\n```'
                    )
                )
            )
        )
    )
    app_settings = Settings(openrouter_api_key="sk-or-test", openrouter_max_retries=1)
    client = OpenRouterClient(app_settings=app_settings, sdk_client=mock_sdk)  # type: ignore[arg-type]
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

    logs = (await test_db_session.execute(select(AIUsageLog))).scalars().all()
    assert len(logs) == 1
    assert logs[0].success is True
    assert logs[0].total_tokens == 40
    assert logs[0].task_type == "analysis"


async def test_response_format_unsupported_falls_back_gracefully() -> None:
    bad_req = BadRequestError(
        message="response_format json_object is not supported for this model",
        response=_httpx_response(400),
        body=None,
    )
    mock_create = AsyncMock(
        side_effect=[bad_req, _fake_openai_response('{"summary": "Fallback ok", "score": 70}')]
    )
    mock_sdk = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=mock_create))
    )
    app_settings = Settings(openrouter_api_key="sk-or-test")
    client = OpenRouterClient(app_settings=app_settings, sdk_client=mock_sdk)  # type: ignore[arg-type]

    result = await client.complete(
        model="custom/model",
        system_prompt="Return JSON",
        user_prompt="Ping",
        expect_json=True,
    )

    assert mock_create.call_count == 2
    assert "response_format" in mock_create.call_args_list[0].kwargs
    assert "response_format" not in mock_create.call_args_list[1].kwargs
    assert "Fallback ok" in result.content


async def test_rate_limit_retries_then_succeeds(test_db_session: AsyncSession) -> None:
    rate_err = RateLimitError(message="429", response=_httpx_response(429), body=None)
    mock_create = AsyncMock(
        side_effect=[rate_err, _fake_openai_response('{"summary": "Recovered", "score": 90}')]
    )
    mock_sdk = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=mock_create))
    )
    app_settings = Settings(openrouter_api_key="sk-or-test", openrouter_max_retries=2)
    client = OpenRouterClient(app_settings=app_settings, sdk_client=mock_sdk)  # type: ignore[arg-type]
    router = AIRouter(app_settings=app_settings, client=client)

    parsed, _ = await router.generate_structured(
        task=AITask.SCORING,
        system_prompt="Score",
        user_prompt="Resume",
        response_schema=SampleStructuredOutput,
        db=test_db_session,
    )
    assert parsed.score == 90
    assert mock_create.call_count == 2


async def test_auth_error_fails_fast_and_logs_error(test_db_session: AsyncSession) -> None:
    auth_err = AuthenticationError(message="Invalid key", response=_httpx_response(401), body=None)
    mock_create = AsyncMock(side_effect=auth_err)
    mock_sdk = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=mock_create))
    )
    app_settings = Settings(openrouter_api_key="sk-or-invalid", openrouter_max_retries=3)
    client = OpenRouterClient(app_settings=app_settings, sdk_client=mock_sdk)  # type: ignore[arg-type]
    router = AIRouter(app_settings=app_settings, client=client)

    with pytest.raises(OpenRouterAuthError):
        await router.generate_structured(
            task=AITask.ANALYSIS,
            system_prompt="Analyze",
            user_prompt="Resume",
            response_schema=SampleStructuredOutput,
            db=test_db_session,
        )

    assert mock_create.call_count == 1
    logs = (await test_db_session.execute(select(AIUsageLog))).scalars().all()
    assert len(logs) == 1
    assert logs[0].success is False
    assert logs[0].error_code == "OPENROUTER_AUTH_FAILED"


async def test_unavailable_model_timeout_and_malformed_json() -> None:
    app_settings = Settings(openrouter_api_key="sk-or-test", openrouter_max_retries=0)

    not_found = NotFoundError(message="model missing", response=_httpx_response(404), body=None)
    sdk_404 = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=AsyncMock(side_effect=not_found)))
    )
    client_404 = OpenRouterClient(app_settings=app_settings, sdk_client=sdk_404)  # type: ignore[arg-type]
    with pytest.raises(OpenRouterModelUnavailableError):
        await client_404.complete(model="bad/model", system_prompt="s", user_prompt="u")

    timeout_err = APITimeoutError(
        request=httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")
    )
    sdk_timeout = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=AsyncMock(side_effect=timeout_err)))
    )
    client_timeout = OpenRouterClient(app_settings=app_settings, sdk_client=sdk_timeout)  # type: ignore[arg-type]
    with pytest.raises(OpenRouterTimeoutError):
        await client_timeout.complete(
            model="openai/gpt-4o-mini", system_prompt="s", user_prompt="u"
        )

    sdk_bad_json = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=AsyncMock(return_value=_fake_openai_response("not json at all"))
            )
        )
    )
    router = AIRouter(
        app_settings=app_settings,
        client=OpenRouterClient(app_settings=app_settings, sdk_client=sdk_bad_json),  # type: ignore[arg-type]
    )
    with pytest.raises(OpenRouterMalformedResponseError):
        await router.generate_structured(
            task=AITask.EXTRACTION,
            system_prompt="s",
            user_prompt="u",
            response_schema=SampleStructuredOutput,
        )
