"""LiteLLM wrapper — single seam for all LLM calls.

Both SelectionAgent and GroundingGuard import from here.
Nothing in the codebase imports litellm directly except this file.

Swapping LLM provider, adding logging, rate limiting, or mocking in tests
requires touching only this file.

Dependency rule: domain/ + application/ports + litellm.
"""

from __future__ import annotations

import logging
import os
import time
from typing import TYPE_CHECKING

import litellm

from ..domain.exceptions import SelectionError

if TYPE_CHECKING:
    from .progress import PhaseTracker

logger = logging.getLogger(__name__)

# ── LiteLLM compat patches ────────────────────────────────────────────────

_MONKEY_PATCHED = False


def _patch_openrouter_usage_bug() -> None:
    """Fix LiteLLM OpenRouter handler that puts ``usage`` in the top-level
    request dict instead of ``extra_body``.

    The OpenAI SDK's ``completions.create(**data)`` rejects ``usage`` as an
    unexpected keyword argument.  OpenRouter expects it as a JSON body field,
    so we move it into ``extra_body`` where the SDK forwards it untouched.
    """
    try:
        from litellm.llms.openrouter.chat.transformation import (
            OpenrouterConfig,
        )

        _orig = OpenrouterConfig.transform_request

        def _patched(  # type: ignore[no-untyped-def]
            self,
            model,
            messages,
            optional_params,
            litellm_params,
            headers,
        ) -> dict:
            # Invoke the parent (OpenAIGPTConfig) transform_request first.
            # extra_body is popped before the super call to prevent it being
            # interpreted as a model kwarg by the parent handler.
            extra_body = optional_params.pop("extra_body", {})
            response = _orig(self, model, messages, optional_params, litellm_params, headers)
            # Merge any caller-provided extra_body fields back in.
            response.setdefault("extra_body", {}).update(extra_body)

            # The upstream bug: "usage" is written at top-level in response
            # instead of inside extra_body.  Remove it from top-level and
            # place it inside extra_body so the OpenAI SDK passes it through
            # as a JSON body field.
            usage = response.pop("usage", None)
            if usage is not None:
                response.setdefault("extra_body", {}).setdefault("usage", usage)

            return response

        OpenrouterConfig.transform_request = _patched
    except ImportError:
        pass  # older LiteLLM version without OpenRouter support — no issue


def _ensure_patches_applied() -> None:
    """Apply monkey-patches once, lazily, on first use."""
    global _MONKEY_PATCHED
    if not _MONKEY_PATCHED:
        _patch_openrouter_usage_bug()
        _MONKEY_PATCHED = True


class LiteLLMClient:
    """LLMClientPort implementation backed by LiteLLM.

    Example::

        llm = LiteLLMClient(model="gpt-4o-mini")
        response = llm.complete(system="You are...", user="Rank these...")
    """

    def __init__(
        self,
        model: str | None = None,
        timeout: float = 30.0,
        max_retries: int = 2,
        _sleep_fn: callable | None = None,  # noqa: ANN401
        provider: str | None = None,
        api_key: str | None = None,
        env_var_name: str | None = None,
        api_base: str | None = None,
        progress_tracker: PhaseTracker | None = None,
    ) -> None:
        _ensure_patches_applied()
        self._env_var_name = env_var_name
        self._api_key = api_key
        if env_var_name is not None and api_key is None:
            self._api_key = os.environ.get(env_var_name)

        # Resolve model/provider from arg → env var → hardcoded default
        resolved_model: str = model or os.environ.get("ACTE_DEFAULT_MODEL") or "gpt-4o-mini"
        resolved_provider: str | None = provider or os.environ.get("ACTE_DEFAULT_PROVIDER")

        # API base — use explicit override, then LM Studio default if provider matches
        self._api_base = api_base
        if resolved_provider == "lmstudio" and self._api_base is None:
            self._api_base = "http://localhost:1234/v1"
        # LM Studio uses the OpenAI SDK which requires a non-None api_key.
        if resolved_provider == "lmstudio" and self._api_key is None:
            self._api_key = "not-needed"

        self._model = resolved_model
        if resolved_provider is not None and "/" not in resolved_model:
            # LM Studio uses OpenAI-compatible API — prefix with openai/
            # so LiteLLM routes correctly with the custom api_base.
            _prefix = "openai" if resolved_provider == "lmstudio" else resolved_provider
            self._model = f"{_prefix}/{resolved_model}"
        self._timeout = timeout
        self._max_retries = max_retries
        self._sleep = _sleep_fn or time.sleep
        self._progress = progress_tracker

    def complete(self, system: str, user: str) -> str:
        """Send a chat-completion request. Returns raw assistant message text.

        Retries use exponential back-off: wait = 2 ** attempt seconds.
        After all retries are exhausted, raises SelectionError.

        Raises:
            SelectionError: on LLM API failure or empty/malformed response.
        """
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]

        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            # Heartbeat before call
            if self._progress is not None:
                self._progress.llm_request(attempt + 1, self._max_retries)
            call_start = time.monotonic()
            try:
                kwargs = dict(
                    model=self._model,
                    messages=messages,
                    timeout=self._timeout,
                )
                if self._api_key is not None:
                    kwargs["api_key"] = self._api_key
                if self._api_base is not None:
                    kwargs["api_base"] = self._api_base
                response = litellm.completion(**kwargs)
                content = response.choices[0].message.content
                if not content or not content.strip():
                    raise SelectionError("LLM returned empty response")

                # Success
                if self._progress is not None:
                    self._progress.llm_response(success=True)
                elapsed = time.monotonic() - call_start
                logger.info(
                    "LLM call succeeded in %.1fs (model=%s)",
                    elapsed,
                    self._model,
                )
                return content.strip()

            except SelectionError:
                if self._progress is not None:
                    self._progress.llm_response(success=False)
                raise
            except Exception as exc:
                last_error = exc
                elapsed = time.monotonic() - call_start
                logger.warning(
                    "LLM call failed after %.1fs (attempt %d/%d): %s",
                    elapsed,
                    attempt + 1,
                    self._max_retries + 1,
                    exc,
                )
                if self._progress is not None:
                    self._progress.llm_response(success=False)
                if attempt < self._max_retries:
                    wait = 2**attempt
                    if self._progress is not None:
                        self._progress.llm_retry(attempt + 1, self._max_retries, wait)
                    self._sleep(wait)

        raise SelectionError(
            f"LLM call failed after {self._max_retries + 1} attempts: {last_error}"
        ) from last_error
