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

import litellm

from ..domain.exceptions import SelectionError

logger = logging.getLogger(__name__)


class LiteLLMClient:
    """LLMClientPort implementation backed by LiteLLM.

    Example::

        llm = LiteLLMClient(model="gpt-4o-mini")
        response = llm.complete(system="You are...", user="Rank these...")
    """

    def __init__(
        self,
        model: str = "gpt-4o-mini",
        timeout: float = 30.0,
        max_retries: int = 2,
        _sleep_fn: callable | None = None,
        provider: str | None = None,
        api_key: str | None = None,
        env_var_name: str | None = None,
    ) -> None:
        self._api_key = api_key
        if env_var_name is not None and api_key is None:
            self._api_key = os.environ.get(env_var_name)
        self._model = model
        if provider is not None and "/" not in model:
            self._model = f"{provider}/{model}"
        self._timeout = timeout
        self._max_retries = max_retries
        self._sleep = _sleep_fn or time.sleep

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
            try:
                kwargs = dict(
                    model=self._model,
                    messages=messages,
                    timeout=self._timeout,
                )
                if self._api_key is not None:
                    kwargs["api_key"] = self._api_key
                response = litellm.completion(**kwargs)
                content = response.choices[0].message.content
                if not content or not content.strip():
                    raise SelectionError("LLM returned empty response")
                return content.strip()
            except SelectionError:
                raise
            except Exception as exc:
                last_error = exc
                if attempt < self._max_retries:
                    wait = 2**attempt
                    logger.warning(
                        "LLM call failed (attempt %d/%d): %s — retrying in %ds",
                        attempt + 1,
                        self._max_retries + 1,
                        exc,
                        wait,
                    )
                    self._sleep(wait)

        raise SelectionError(
            f"LLM call failed after {self._max_retries + 1} attempts: {last_error}"
        ) from last_error
