"""Query available models from each configured LLM provider.

Dependency rule: domain/ + infra (httpx only, no litellm dependency).
"""

from __future__ import annotations

import logging
import os

import httpx

logger = logging.getLogger(__name__)

# Base URLs for each provider's models endpoint
_PROVIDER_URLS = {
    "openai": "https://api.openai.com/v1/models",
    "openrouter": "https://openrouter.ai/api/v1/models",
    "groq": "https://api.groq.com/openai/v1/models",
    "anthropic": "https://api.anthropic.com/v1/models",
    "lmstudio": "http://localhost:1234/v1/models",
}

# Map provider names to their API key env var names
_PROVIDER_ENV_VARS = {
    "openai": "OPENAI_API_KEY",
    "groq": "GROQ_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    # openrouter does not need a key for listing
}

# Providers where the base URL is configurable (instead of an API key)
_PROVIDER_BASE_URL_ENV_VARS = {
    "lmstudio": "LM_STUDIO_BASE_URL",
}

# Some providers return lots of models — cap how many we return
_MAX_MODELS_PER_PROVIDER = 100


class ProviderModelsResult:
    """Result for a single provider's model list."""

    def __init__(self, configured: bool, models: list[str], error: str | None = None) -> None:
        self.configured = configured
        self.models = models
        self.error = error

    def to_dict(self) -> dict:
        d: dict = {"configured": self.configured, "models": self.models}
        if self.error:
            d["error"] = self.error
        return d


def _query_openai(key: str) -> ProviderModelsResult:
    """Query OpenAI models endpoint."""
    if not key:
        return ProviderModelsResult(configured=False, models=[])
    try:
        resp = httpx.get(
            _PROVIDER_URLS["openai"],
            headers={"Authorization": f"Bearer {key}"},
            timeout=10.0,
        )
        resp.raise_for_status()
        data = resp.json()
        models = sorted(m["id"] for m in data.get("data", []) if "id" in m)
        return ProviderModelsResult(configured=True, models=models[:_MAX_MODELS_PER_PROVIDER])
    except Exception as exc:
        logger.warning("Failed to fetch OpenAI models: %s", exc)
        return ProviderModelsResult(configured=True, models=[], error=str(exc))


def _query_openrouter() -> ProviderModelsResult:
    """Query OpenRouter models endpoint. No API key needed for listing."""
    try:
        resp = httpx.get(_PROVIDER_URLS["openrouter"], timeout=10.0)
        resp.raise_for_status()
        data = resp.json()
        models = sorted(m["id"] for m in data.get("data", []) if "id" in m)
        return ProviderModelsResult(configured=True, models=models[:_MAX_MODELS_PER_PROVIDER])
    except Exception as exc:
        logger.warning("Failed to fetch OpenRouter models: %s", exc)
        return ProviderModelsResult(configured=True, models=[], error=str(exc))


def _query_groq(key: str) -> ProviderModelsResult:
    """Query Groq models endpoint."""
    if not key:
        return ProviderModelsResult(configured=False, models=[])
    try:
        resp = httpx.get(
            _PROVIDER_URLS["groq"],
            headers={"Authorization": f"Bearer {key}"},
            timeout=10.0,
        )
        resp.raise_for_status()
        data = resp.json()
        models = sorted(m["id"] for m in data.get("data", []) if "id" in m)
        return ProviderModelsResult(configured=True, models=models[:_MAX_MODELS_PER_PROVIDER])
    except Exception as exc:
        logger.warning("Failed to fetch Groq models: %s", exc)
        return ProviderModelsResult(configured=True, models=[], error=str(exc))


def _query_anthropic(key: str) -> ProviderModelsResult:
    """Query Anthropic models endpoint."""
    if not key:
        return ProviderModelsResult(configured=False, models=[])
    try:
        resp = httpx.get(
            _PROVIDER_URLS["anthropic"],
            headers={
                "x-api-key": key,
                "anthropic-version": "2023-06-01",
            },
            timeout=10.0,
        )
        resp.raise_for_status()
        data = resp.json()
        models = sorted(m["id"] for m in data.get("data", []) if "id" in m)
        return ProviderModelsResult(configured=True, models=models[:_MAX_MODELS_PER_PROVIDER])
    except Exception as exc:
        logger.warning("Failed to fetch Anthropic models: %s", exc)
        return ProviderModelsResult(configured=True, models=[], error=str(exc))


def _query_lmstudio() -> ProviderModelsResult:
    """Query LM Studio (or any OpenAI-compatible local server) models endpoint."""
    base_url = os.environ.get("LM_STUDIO_BASE_URL", "http://localhost:1234/v1")
    models_url = base_url.rstrip("/") + "/models"
    try:
        resp = httpx.get(models_url, timeout=5.0)
        resp.raise_for_status()
        data = resp.json()
        models = sorted(m["id"] for m in data.get("data", []) if "id" in m)
        return ProviderModelsResult(configured=True, models=models[:_MAX_MODELS_PER_PROVIDER])
    except Exception as exc:
        logger.debug("Failed to fetch LM Studio models: %s", exc)
        return ProviderModelsResult(configured=False, models=[], error=str(exc))


# Map provider names to query functions
_PROVIDER_QUERIES = {
    "openai": _query_openai,
    "openrouter": _query_openrouter,
    "groq": _query_groq,
    "anthropic": _query_anthropic,
    "lmstudio": _query_lmstudio,
}


def get_available_models() -> dict[str, dict]:
    """Query all configured providers for their available models.

    Returns:
        dict mapping provider name to ProviderModelsResult.to_dict().
    """
    results: dict[str, dict] = {}

    # OpenRouter first — no key needed
    results["openrouter"] = _query_openrouter().to_dict()

    # LM Studio — local server, always query (no key needed)
    results["lmstudio"] = _query_lmstudio().to_dict()

    # Other providers need their API keys
    for provider in ("openai", "groq", "anthropic"):
        env_var = _PROVIDER_ENV_VARS[provider]
        key = os.environ.get(env_var, "")
        query_fn = _PROVIDER_QUERIES[provider]
        results[provider] = query_fn(key).to_dict()

    return results
