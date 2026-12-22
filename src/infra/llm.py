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
import uuid
from typing import TYPE_CHECKING

import litellm

from ..domain.exceptions import SelectionError
from .telemetry import fingerprint, log_event

if TYPE_CHECKING:
    from .progress import PhaseTracker

logger = logging.getLogger(__name__)

# ── LiteLLM compat patches ────────────────────────────────────────────────

_MONKEY_PATCHED = False

# OpenCode Zen (pay-as-you-go) and OpenCode Go (subscription) expose an
# OpenAI-compatible Chat Completions API. LiteLLM has no built-in provider for
# them, so LiteLLMClient routes these aliases through ``openai/<model>`` with
# the gateway base URL and the shared OPENCODE_API_KEY.
_OPENCODE_BASE_URLS = {
    "opencode": "https://opencode.ai/zen/v1",
    "opencode_zen": "https://opencode.ai/zen/v1",
    "opencode_go": "https://opencode.ai/zen/go/v1",
    "opencode-go": "https://opencode.ai/zen/go/v1",
}
_OPENCODE_BASE_ENV_VARS = {
    "opencode": "OPENCODE_ZEN_API_URL",
    "opencode_zen": "OPENCODE_ZEN_API_URL",
    "opencode_go": "OPENCODE_GO_API_URL",
    "opencode-go": "OPENCODE_GO_API_URL",
}
_OPENCODE_MODEL_PREFIXES = ("opencode_go/", "opencode-go/", "opencode_zen/", "opencode/")
_OPENCODE_SESSION_ENV = "OPENCODE_SESSION_ID"
_DEFAULT_USER_AGENT = "cv-typist/0.1.0"
_PROVIDER_KEY_ENV = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "groq": "GROQ_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
}


def _client_user_agent() -> str:
    """Identify this client per OpenCode Go's validated-client guidance."""
    try:
        from importlib.metadata import version

        return f"cv-typist/{version('cv-typist')}"
    except Exception:
        return _DEFAULT_USER_AGENT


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
        self._api_key_source: str | None = None
        if self._api_key is not None:
            self._api_key_source = "explicit"
        elif env_var_name is not None:
            self._api_key = os.environ.get(env_var_name)
            if self._api_key:
                self._api_key_source = f"env:{env_var_name}"

        # Resolve model/provider from arg → env var → hardcoded default
        resolved_model: str = model or os.environ.get("ACTE_DEFAULT_MODEL") or "gpt-4o-mini"
        resolved_provider: str | None = provider or os.environ.get("ACTE_DEFAULT_PROVIDER")

        # Accept OpenCode-prefixed model names (e.g. ``opencode_go/deepseek-v4.1-flash``)
        # even when --provider was omitted.
        if resolved_provider is None:
            lowered_model = resolved_model.lower()
            for opencode_prefix in _OPENCODE_MODEL_PREFIXES:
                if lowered_model.startswith(opencode_prefix):
                    resolved_provider = opencode_prefix[:-1]
                    resolved_model = resolved_model.split("/", 1)[1]
                    break

        provider_key = resolved_provider.lower() if resolved_provider else None
        self._provider = provider_key
        self._api_base = api_base
        self._model = resolved_model
        self._is_opencode = provider_key in _OPENCODE_BASE_URLS
        self._session_id: str | None = None
        self._extra_headers: dict[str, str] = {}

        if provider_key in _OPENCODE_BASE_URLS:
            self._model = self._strip_opencode_model_prefix(self._model)
            self._model = f"openai/{self._model}"
            self._api_base = (
                self._api_base
                or os.environ.get(_OPENCODE_BASE_ENV_VARS[provider_key])
                or _OPENCODE_BASE_URLS[provider_key]
            )
            if self._api_key is None:
                self._api_key = os.environ.get("OPENCODE_API_KEY")
                if self._api_key:
                    self._api_key_source = "env:OPENCODE_API_KEY"
            # OpenCode Go requires a stable session header and client UA for
            # routing/caching. Zen accepts the same OpenAI-compatible headers.
            self._session_id = os.environ.get(_OPENCODE_SESSION_ENV) or uuid.uuid4().hex
            self._extra_headers = {
                "x-opencode-session": self._session_id,
                "User-Agent": _client_user_agent(),
            }
        else:
            # API base — use explicit override, then LM Studio default if provider matches
            if resolved_provider == "lmstudio" and self._api_base is None:
                self._api_base = "http://localhost:1234/v1"
            # LM Studio uses the OpenAI SDK which requires a non-None api_key.
            if resolved_provider == "lmstudio" and self._api_key is None:
                self._api_key = "not-needed"
                self._api_key_source = "local-placeholder"
            if resolved_provider is not None and "/" not in resolved_model:
                # LM Studio uses OpenAI-compatible API — prefix with openai/
                # so LiteLLM routes correctly with the custom api_base.
                _prefix = "openai" if resolved_provider == "lmstudio" else resolved_provider
                self._model = f"{_prefix}/{resolved_model}"

        self._timeout = timeout
        self._max_retries = max_retries
        self._sleep = _sleep_fn or time.sleep
        self._progress = progress_tracker

        self._api_key_present = bool(self._api_key)
        if not self._api_key_present and self._provider in _PROVIDER_KEY_ENV:
            self._api_key_present = bool(os.environ.get(_PROVIDER_KEY_ENV[self._provider]))

        log_event(
            logger,
            logging.INFO,
            "llm_client_configured",
            "LLM client configured",
            provider=self._provider or "litellm-default",
            model=self._model,
            api_base=self._api_base or "litellm-default",
            timeout_s=self._timeout,
            max_attempts=self._max_retries + 1,
            api_key_present=self._api_key_present,
            api_key_source=self._api_key_source or ("litellm-env" if self._api_key_present else "missing"),
            session_id=self._session_id,
            headers=sorted(self._extra_headers),
            user_agent=self._extra_headers.get("User-Agent"),
        )

    @property
    def connection_info(self) -> dict[str, object]:
        """Safe connection metadata for diagnostics (never includes secrets)."""
        return {
            "provider": self._provider,
            "model": self._model,
            "api_base": self._api_base,
            "timeout_s": self._timeout,
            "max_attempts": self._max_retries + 1,
            "api_key_present": self._api_key_present,
            "api_key_source": self._api_key_source,
            "is_opencode": self._is_opencode,
            "session_id": self._session_id,
            "headers": sorted(self._extra_headers),
        }

    @property
    def needs_api_key(self) -> bool:
        """True when this client is configured for OpenCode without a key."""
        return self._is_opencode and not self._api_key_present

    @property
    def session_id(self) -> str | None:
        return self._session_id

    @staticmethod
    def _strip_opencode_model_prefix(model: str) -> str:
        """Remove provider prefixes that LiteLLM should not see twice."""
        if "/" not in model:
            return model
        prefix, rest = model.split("/", 1)
        if prefix.lower() in (
            "openai",
            "opencode",
            "opencode_go",
            "opencode-go",
            "opencode_zen",
        ):
            return rest
        return model

    @staticmethod
    def _usage_value(response: object, name: str) -> int | None:
        usage = getattr(response, "usage", None)
        if usage is None:
            return None
        value = usage.get(name) if isinstance(usage, dict) else getattr(usage, name, None)
        return int(value) if isinstance(value, (int, float)) else None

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
        request_id = uuid.uuid4().hex[:12]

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
                if self._extra_headers:
                    kwargs["extra_headers"] = dict(self._extra_headers)
                log_event(
                    logger,
                    logging.INFO,
                    "llm_request",
                    "Sending LLM request",
                    request_id=request_id,
                    attempt=attempt + 1,
                    max_attempts=self._max_retries + 1,
                    model=self._model,
                    provider=self._provider or "litellm-default",
                    api_base=self._api_base or "litellm-default",
                    timeout_s=self._timeout,
                    messages=len(messages),
                    system_chars=len(system),
                    user_chars=len(user),
                    system_sha256=fingerprint(system),
                    user_sha256=fingerprint(user),
                    session_id=self._session_id,
                    headers=sorted(self._extra_headers),
                )
                response = litellm.completion(**kwargs)
                content = response.choices[0].message.content
                if not content or not content.strip():
                    raise SelectionError("LLM returned empty response")

                elapsed = time.monotonic() - call_start
                if self._progress is not None:
                    self._progress.llm_response(success=True)
                usage = getattr(response, "usage", None)
                log_event(
                    logger,
                    logging.INFO,
                    "llm_response",
                    "LLM response received",
                    request_id=request_id,
                    attempt=attempt + 1,
                    model=self._model,
                    provider=self._provider or "litellm-default",
                    api_base=self._api_base or "litellm-default",
                    latency_ms=round(elapsed * 1000.0, 2),
                    response_chars=len(content),
                    response_id=getattr(response, "id", None),
                    finish_reason=getattr(response.choices[0], "finish_reason", None),
                    prompt_tokens=self._usage_value(response, "prompt_tokens"),
                    completion_tokens=self._usage_value(response, "completion_tokens"),
                    total_tokens=self._usage_value(response, "total_tokens"),
                    has_usage=usage is not None,
                    session_id=self._session_id,
                )
                return content.strip()

            except SelectionError as exc:
                if self._progress is not None:
                    self._progress.llm_response(success=False)
                elapsed = time.monotonic() - call_start
                log_event(
                    logger,
                    logging.WARNING,
                    "llm_error",
                    f"LLM response invalid after {elapsed:.2f}s: {exc}",
                    request_id=request_id,
                    attempt=attempt + 1,
                    model=self._model,
                    provider=self._provider or "litellm-default",
                    api_base=self._api_base or "litellm-default",
                    latency_ms=round(elapsed * 1000.0, 2),
                    error_type=type(exc).__name__,
                    error=str(exc),
                    status_code=None,
                    session_id=self._session_id,
                )
                raise
            except Exception as exc:
                last_error = exc
                elapsed = time.monotonic() - call_start
                log_event(
                    logger,
                    logging.WARNING,
                    "llm_error",
                    f"LLM call failed after {elapsed:.2f}s "
                    f"(attempt {attempt + 1}/{self._max_retries + 1}): {exc}",
                    request_id=request_id,
                    attempt=attempt + 1,
                    max_attempts=self._max_retries + 1,
                    model=self._model,
                    provider=self._provider or "litellm-default",
                    api_base=self._api_base or "litellm-default",
                    latency_ms=round(elapsed * 1000.0, 2),
                    error_type=type(exc).__name__,
                    error=str(exc)[:500],
                    status_code=getattr(exc, "status_code", None),
                    session_id=self._session_id,
                )
                if self._progress is not None:
                    self._progress.llm_response(success=False)
                if attempt < self._max_retries:
                    wait = 2**attempt
                    if self._progress is not None:
                        self._progress.llm_retry(attempt + 1, self._max_retries, wait)
                    log_event(
                        logger,
                        logging.WARNING,
                        "llm_retry",
                        f"Retrying LLM request in {wait}s",
                        request_id=request_id,
                        attempt=attempt + 1,
                        max_attempts=self._max_retries + 1,
                        wait_s=wait,
                        model=self._model,
                        provider=self._provider or "litellm-default",
                    )
                    self._sleep(wait)

        raise SelectionError(
            f"LLM call failed after {self._max_retries + 1} attempts: {last_error}"
        ) from last_error
