"""Optional live Gemini API integration test (skipped by default)."""

import os

import pytest

from app.core.config import Settings
from app.services.ai.router import AIRouter

_RUN_LIVE = (
    os.getenv("RUN_LIVE_AI_TESTS") == "1"
    and bool(os.getenv("GEMINI_API_KEY", "").strip())
)


@pytest.mark.integration
@pytest.mark.skipif(
    not _RUN_LIVE,
    reason="Set RUN_LIVE_AI_TESTS=1 and GEMINI_API_KEY to run live Gemini API tests.",
)
@pytest.mark.asyncio
async def test_live_gemini_smoke_connection() -> None:
    """Verify real connectivity and structured JSON completion against Google Gemini API."""
    settings = Settings()
    router = AIRouter(app_settings=settings)
    result = await router.test_connection()
    assert result.total_tokens >= 1
