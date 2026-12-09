"""Tests for centralized GeminiClient, RetryHandler, ResponseParser, and AIRouter."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from google.genai import errors as genai_errors
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import (
    GeminiAuthError,
    GeminiError,
    GeminiMalformedResponseError,
    GeminiModelUnavailableError,
    GeminiNotConfiguredError,
    GeminiRateLimitError,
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
        model_version=model,
        text=content,
        parsed=None,
        usage_metadata=SimpleNamespace(
            prompt_token_count=15,
            candidates_token_count=25,
            total_token_count=40,
        ),
    )


def _mock_genai_sdk(generate_mock: AsyncMock) -> SimpleNamespace:
    return SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(generate_content=generate_mock),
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
            model="gemini-3-flash-preview",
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
    assert call_kwargs["model"] == "gemini-3-flash-preview"
    assert call_kwargs["config"].response_mime_type == "application/json"
    assert call_kwargs["config"].response_schema is SampleStructuredOutput
    assert call_kwargs["config"].temperature == 1.0

    logs = (await test_db_session.execute(select(AIUsageLog))).scalars().all()
    assert len(logs) == 1
    assert logs[0].success is True
    assert logs[0].total_tokens == 40
    assert logs[0].task_type == "analysis"


async def test_ai_router_repairs_invalid_json_once_and_aggregates_usage(
    test_db_session: AsyncSession,
) -> None:
    malformed = '{"summary": "Broken" "score": 85}'
    generate_mock = AsyncMock(
        side_effect=[
            _fake_gemini_response(malformed, model="gemini-4-hydrogen"),
            _fake_gemini_response(
                '{"summary": "Repaired", "score": 85}',
                model="gemini-4-hydrogen",
            ),
        ]
    )
    app_settings = Settings(gemini_api_key="AIzaSyTestKey123", gemini_max_retries=0)
    router = AIRouter(
        app_settings=app_settings,
        client=GeminiClient(
            app_settings=app_settings,
            sdk_client=_mock_genai_sdk(generate_mock),  # type: ignore[arg-type]
        ),
    )

    parsed, completion = await router.generate_structured(
        task=AITask.ANALYSIS,
        system_prompt="Return a summary and score.",
        user_prompt="Analyze the resume.",
        response_schema=SampleStructuredOutput,
        db=test_db_session,
    )

    assert parsed.summary == "Repaired"
    assert parsed.score == 85
    assert generate_mock.call_count == 2
    assert malformed in generate_mock.call_args_list[1].kwargs["contents"]
    assert completion.prompt_tokens == 30
    assert completion.completion_tokens == 50
    assert completion.total_tokens == 80

    usage = (await test_db_session.execute(select(AIUsageLog))).scalars().one()
    assert usage.success is True
    assert usage.total_tokens == 80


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
    first_cfg = generate_mock.call_args_list[0].kwargs["config"]
    second_cfg = generate_mock.call_args_list[1].kwargs["config"]
    assert first_cfg.response_schema is SampleStructuredOutput
    assert second_cfg.response_schema is None
    assert second_cfg.response_mime_type == "application/json"
    assert "Fallback ok" in result.content


async def test_rate_limit_retries_then_succeeds(test_db_session: AsyncSession) -> None:
    rate_err = _client_error(429, "Quota exceeded")
    recovered = _fake_gemini_response(
        '{"summary": "Recovered", "score": 90}',
        model="gemini-3.5-flash-lite",
    )
    generate_mock = AsyncMock(side_effect=[rate_err, recovered])
    app_settings = Settings(_env_file=None, gemini_api_key="AIzaSyTestKey123", gemini_max_retries=2)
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
    assert generate_mock.call_args_list[0].kwargs["model"] == "gemini-3.5-flash-lite"


async def test_router_falls_back_to_default_model_after_provider_503() -> None:
    provider_error = GeminiError(
        code="GEMINI_PROVIDER_ERROR",
        message="Gemini API returned a transient server error.",
        status_code=503,
        retryable=True,
    )
    generate_mock = AsyncMock(
        side_effect=[
            provider_error,
            _fake_gemini_response(
                '{"summary": "Recovered", "score": 90}',
                model="gemini-3.5-flash-lite",
            ),
        ]
    )
    app_settings = Settings(
        gemini_api_key="AIzaSyTestKey123",
        gemini_analysis_model="gemini-4-hydrogen",
        gemini_default_model="gemini-3.5-flash-lite",
        gemini_max_retries=0,
    )
    router = AIRouter(
        app_settings=app_settings,
        client=GeminiClient(
            app_settings=app_settings,
            sdk_client=_mock_genai_sdk(generate_mock),  # type: ignore[arg-type]
        ),
    )

    parsed, completion = await router.generate_structured(
        task=AITask.ANALYSIS,
        system_prompt="Return a summary and score.",
        user_prompt="Analyze the resume.",
        response_schema=SampleStructuredOutput,
    )

    assert parsed.summary == "Recovered"
    assert completion.model == "gemini-3.5-flash-lite"
    assert [call.kwargs["model"] for call in generate_mock.call_args_list] == [
        "gemini-4-hydrogen",
        "gemini-3.5-flash-lite",
    ]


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

    malformed_mock = AsyncMock(
        return_value=_fake_gemini_response("not json at all")
    )
    router = AIRouter(
        app_settings=app_settings,
        client=GeminiClient(
            app_settings=app_settings,
            sdk_client=_mock_genai_sdk(malformed_mock),  # type: ignore[arg-type]
        ),
    )
    with pytest.raises(GeminiMalformedResponseError):
        await router.generate_structured(
            task=AITask.EXTRACTION,
            system_prompt="s",
            user_prompt="u",
            response_schema=SampleStructuredOutput,
        )
    assert malformed_mock.call_count == 2


def test_task_model_registry_matches_user_gemini_defaults() -> None:
    registry = ModelRegistry(Settings(_env_file=None, gemini_api_key="AIzaTest"))  # type: ignore[call-arg]
    models = registry.get_task_model_map()
    assert models == {
        "extraction": {"provider": "gemini", "model": "gemini-3.5-flash-lite"},
        "analysis": {"provider": "gemini", "model": "gemini-3-flash-preview"},
        "scoring": {"provider": "gemini", "model": "gemini-3.5-flash-lite"},
        "feedback": {"provider": "gemini", "model": "gemini-3-flash-preview"},
        "jd_matching": {"provider": "gemini", "model": "gemini-3-flash-preview"},
        "rewrite": {"provider": "gemini", "model": "gemini-3-flash-preview"},
        "evaluation": {"provider": "gemini", "model": "gemini-3-flash-preview"},
    }
    assert registry.get_task_config(AITask.ANALYSIS).temperature == 1.0
    assert registry.get_task_config(AITask.SCORING).temperature == 0.0
    assert registry.get_task_config(AITask.REWRITE).temperature == 1.0


async def test_client_hits_v1beta_generate_content_endpoint() -> None:
    """Verify real genai.Client transport hits POST /v1beta/models/{model}:generateContent."""
    from google import genai
    from google.genai import types as genai_types

    captured_urls: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        captured_urls.append(str(request.url))
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": '{"summary": "Ok", "score": 88}'}]}}
                ],
                "usageMetadata": {
                    "promptTokenCount": 9,
                    "candidatesTokenCount": 6,
                    "totalTokenCount": 15,
                },
            },
        )

    async_http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    sdk = genai.Client(
        api_key="AIzaDummyKey123",
        http_options=genai_types.HttpOptions(api_version="v1beta", httpx_async_client=async_http),
    )
    client = GeminiClient(app_settings=Settings(gemini_api_key="AIzaDummyKey123"), sdk_client=sdk)
    res = await client.complete(
        model="gemini-flash-latest",
        system_prompt="Return JSON",
        user_prompt="Ping",
        response_schema=SampleStructuredOutput,
    )
    assert captured_urls == [
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent"
    ]
    assert res.total_tokens == 15
    assert '"score": 88' in res.content


async def test_client_logs_masked_truncated_response_preview(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.services.ai.client as client_module

    log_mock = Mock()
    monkeypatch.setattr(client_module, "logger", log_mock)
    content = "jane.doe@example.com +1-555-234-5678 " + ("resume content " * 120)
    client = GeminiClient(
        app_settings=Settings(gemini_api_key="AIzaSyTestKey123"),
        sdk_client=_mock_genai_sdk(AsyncMock(return_value=_fake_gemini_response(content))),
    )

    result = await client.complete(
        model="gemini-test",
        system_prompt="sys",
        user_prompt="user",
    )

    assert result.content == content
    log_mock.info.assert_called_once()
    log_mock.debug.assert_called_once()
    log_data = log_mock.debug.call_args.kwargs
    assert "jane.doe@example.com" not in log_data["response_preview"]
    assert "555-234-5678" not in log_data["response_preview"]
    assert log_data["response_truncated"] is True
    assert len(log_data["response_preview"]) == 1200


def test_empty_gemini_response_logs_finish_and_block_reasons(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.services.ai.client as client_module

    log_mock = Mock()
    monkeypatch.setattr(client_module, "logger", log_mock)
    response = SimpleNamespace(
        model_version="gemini-test",
        text=None,
        parsed=None,
        candidates=[SimpleNamespace(finish_reason="SAFETY")],
        prompt_feedback=SimpleNamespace(block_reason="SAFETY"),
    )

    with pytest.raises(GeminiMalformedResponseError):
        client_module._extract_text_content(response)

    log_mock.warning.assert_called_once()
    logged = log_mock.warning.call_args.kwargs
    assert logged["candidate_count"] == 1
    assert logged["finish_reasons"] == ["SAFETY"]
    assert logged["block_reason"] == "SAFETY"


async def test_daily_quota_429_fails_fast_and_falls_back_to_default_model() -> None:
    daily_quota_err = _client_error(
        429,
        "Quota exceeded for metric GenerateRequestsPerDayPerProjectPerModel-FreeTier, "
        "limit: 20. Please retry in 14h.",
    )
    app_settings = Settings(
        _env_file=None,
        gemini_api_key="AIzaSyTestKey123",
        gemini_analysis_model="gemini-3-flash-preview",
        gemini_default_model="gemini-3.5-flash-lite",
        gemini_max_retries=3,
    )

    direct_client = GeminiClient(
        app_settings=app_settings,
        sdk_client=_mock_genai_sdk(AsyncMock(side_effect=[daily_quota_err])),  # type: ignore[arg-type]
    )
    with pytest.raises(GeminiRateLimitError) as exc_info:
        await direct_client.complete(
            model="gemini-3-flash-preview",
            system_prompt="Analyze",
            user_prompt="Resume",
        )
    assert exc_info.value.retryable is False

    fallback_response = _fake_gemini_response(
        '{"summary": "Fallback ok", "score": 88}',
        model="gemini-3.5-flash-lite",
    )
    generate_mock = AsyncMock(side_effect=[daily_quota_err, fallback_response])
    router = AIRouter(
        app_settings=app_settings,
        client=GeminiClient(
            app_settings=app_settings,
            sdk_client=_mock_genai_sdk(generate_mock),  # type: ignore[arg-type]
        ),
    )

    parsed, completion = await router.generate_structured(
        task=AITask.ANALYSIS,
        system_prompt="Return JSON",
        user_prompt="Resume",
        response_schema=SampleStructuredOutput,
    )
    assert parsed.score == 88
    assert completion.model == "gemini-3.5-flash-lite"
    assert [call.kwargs["model"] for call in generate_mock.call_args_list] == [
        "gemini-3-flash-preview",
        "gemini-3.5-flash-lite",
    ]


@pytest.mark.parametrize(
    ("primary_failures", "expected_models"),
    [
        (
            [_client_error(404, "models/gemini-missing is not found")],
            ["gemini-3-flash-preview", "gemini-3.5-flash-lite"],
        ),
        (
            [httpx.ReadTimeout("timed out")],
            ["gemini-3-flash-preview", "gemini-3.5-flash-lite"],
        ),
        (
            [
                _fake_gemini_response('{"summary": "cut', model="gemini-3-flash-preview"),
                _fake_gemini_response('{"summary": "still cut', model="gemini-3-flash-preview"),
            ],
            ["gemini-3-flash-preview", "gemini-3-flash-preview", "gemini-3.5-flash-lite"],
        ),
    ],
)
async def test_router_falls_back_on_eligible_failure_modes(
    primary_failures: list[object],
    expected_models: list[str],
) -> None:
    fallback_response = _fake_gemini_response(
        '{"summary": "Recovered", "score": 91}',
        model="gemini-3.5-flash-lite",
    )
    generate_mock = AsyncMock(side_effect=[*primary_failures, fallback_response])
    app_settings = Settings(
        _env_file=None,
        gemini_api_key="AIzaSyTestKey123",
        gemini_analysis_model="gemini-3-flash-preview",
        gemini_default_model="gemini-3.5-flash-lite",
        gemini_max_retries=0,
    )
    router = AIRouter(
        app_settings=app_settings,
        client=GeminiClient(
            app_settings=app_settings,
            sdk_client=_mock_genai_sdk(generate_mock),  # type: ignore[arg-type]
        ),
    )

    parsed, completion = await router.generate_structured(
        task=AITask.ANALYSIS,
        system_prompt="Return JSON",
        user_prompt="Resume",
        response_schema=SampleStructuredOutput,
    )
    assert parsed.score == 91
    assert completion.model == "gemini-3.5-flash-lite"
    assert [call.kwargs["model"] for call in generate_mock.call_args_list] == expected_models


async def test_400_thinking_config_rejection_retries_without_thinking_keeps_schema() -> None:
    thinking_err = _client_error(400, "Thinking level is not supported for this model.")
    ok_response = _fake_gemini_response(
        '{"summary": "Clean", "score": 93}',
        model="gemini-3.5-flash-lite",
    )
    generate_mock = AsyncMock(side_effect=[thinking_err, ok_response])
    app_settings = Settings(
        _env_file=None,
        gemini_api_key="AIzaSyTestKey123",
        gemini_max_retries=0,
        ai_thinking_level="LOW",
    )
    client = GeminiClient(
        app_settings=app_settings,
        sdk_client=_mock_genai_sdk(generate_mock),  # type: ignore[arg-type]
    )

    result = await client.complete(
        model="gemini-3.5-flash-lite",
        system_prompt="Return JSON",
        user_prompt="Resume",
        expect_json=True,
        response_schema=SampleStructuredOutput,
    )
    assert '"score": 93' in result.content
    assert generate_mock.call_count == 2

    first_cfg = generate_mock.call_args_list[0].kwargs["config"]
    second_cfg = generate_mock.call_args_list[1].kwargs["config"]
    assert first_cfg.automatic_function_calling.disable is True
    assert str(first_cfg.thinking_config.thinking_level).endswith("LOW")
    assert first_cfg.response_schema is SampleStructuredOutput
    assert second_cfg.automatic_function_calling.disable is True
    assert second_cfg.thinking_config is None
    assert second_cfg.response_schema is SampleStructuredOutput
