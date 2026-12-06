"""Optional live OpenRouter API integration test (skipped by default)."""

import os

import pytest

from app.core.config import Settings
from app.services.ai.client import OpenRouterClient

_RUN_LIVE = (
    os.getenv("RUN_LIVE_AI_TESTS") == "1"
    and bool(os.getenv("OPENROUTER_API_KEY", "").strip())
)


@pytest.mark.integration
@pytest.mark.skipif(
    not _RUN_LIVE,
    reason="Set RUN_LIVE_AI_TESTS=1 and OPENROUTER_API_KEY to run live OpenRouter tests.",
)
@pytest.mark.asyncio
async def test_live_openrouter_smoke_connection() -> None:
    """Verify real connectivity and schema-free chat completion against OpenRouter."""
    settings = Settings()
    client = OpenRouterClient(settings)
    result = await client.test_connection(model=settings.openrouter_default_model)
    assert result["success"] is True
    assert result["total_tokens"] >= 1
