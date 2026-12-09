"""Provider registry for managing AI provider instances."""

from typing import Any

from app.core.config import Settings, settings
from app.services.ai.providers.base import AIProvider
from app.services.ai.providers.gemini import GeminiProvider
from app.services.ai.providers.nemotron import NemotronProvider

logger = __import__("logging").getLogger(__name__)


class ProviderRegistry:
    """Registry for AI provider instances with per-task resolution."""

    def __init__(self, app_settings: Settings | None = None) -> None:
        self._settings = app_settings or settings
        self._providers: dict[str, AIProvider] = {}
        self._initialized = False

    def _initialize_providers(self) -> None:
        """Lazy initialization of provider instances."""
        if self._initialized:
            return

        # Initialize Gemini provider
        self._providers["gemini"] = GeminiProvider(app_settings=self._settings)

        # Initialize Nemotron provider if configured
        if self._settings.nemotron_api_key and self._settings.nemotron_api_key.strip():
            self._providers["nemotron"] = NemotronProvider(app_settings=self._settings)
            logger.info("Nemotron provider initialized")
        else:
            logger.debug("Nemotron provider not configured (no API key)")

        self._initialized = True

    def get_provider(self, name: str) -> AIProvider | None:
        """Get a provider by name."""
        self._initialize_providers()
        return self._providers.get(name)

    def get_default_provider(self) -> AIProvider:
        """Get the default provider (Gemini)."""
        provider = self.get_provider("gemini")
        if provider is None:
            raise RuntimeError("Default provider (Gemini) not available")
        return provider

    def get_provider_for_task(self, task_provider: str | None) -> AIProvider:
        """Resolve provider for a specific task."""
        self._initialize_providers()

        if task_provider:
            provider = self._providers.get(task_provider)
            if provider:
                return provider
            logger.warning(
                "Task-specified provider not available, falling back to default",
                requested=task_provider,
            )

        return self.get_default_provider()

    def list_available_providers(self) -> list[str]:
        """List names of all initialized providers."""
        self._initialize_providers()
        return list(self._providers.keys())

    async def test_all_providers(
        self,
        model_overrides: dict[str, str] | None = None,
    ) -> dict[str, dict[str, Any]]:
        """Test connectivity for all available providers."""
        self._initialize_providers()
        results = {}
        for name, provider in self._providers.items():
            model = model_overrides.get(name) if model_overrides else None
            try:
                result = await provider.test_connection(model or self._get_default_model(name))
                results[name] = {
                    "success": True,
                    "model": result.model,
                    "latency_ms": 0,  # Could be enhanced with timing
                    "prompt_tokens": result.prompt_tokens,
                    "completion_tokens": result.completion_tokens,
                }
            except Exception as exc:
                results[name] = {
                    "success": False,
                    "error": str(exc),
                    "error_code": getattr(exc, "code", "UNKNOWN"),
                }
        return results

    def _get_default_model(self, provider_name: str) -> str:
        """Get default model for a provider."""
        if provider_name == "gemini":
            return self._settings.gemini_default_model
        if provider_name == "nemotron":
            return self._settings.nemotron_default_model
        return ""


# Global registry instance
_provider_registry: ProviderRegistry | None = None


def get_provider_registry(app_settings: Settings | None = None) -> ProviderRegistry:
    """Get or create the global provider registry."""
    global _provider_registry
    if _provider_registry is None:
        _provider_registry = ProviderRegistry(app_settings)
    return _provider_registry


def reset_provider_registry() -> None:
    """Reset the global registry (useful for testing)."""
    global _provider_registry
    _provider_registry = None
