"""LLM provider wiring tests (OpenCode Zen/Go + CLI dotenv loading)."""

from __future__ import annotations

from typing import Any

import pytest

import src.entrypoints.cli as cli_module
from src.infra import llm as llm_module
from src.infra.llm import LiteLLMClient


class _Message:
    content = "pong"


class _Choice:
    message = _Message()


class _Response:
    choices = [_Choice()]


def _capture_completion(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    captured: dict[str, Any] = {}

    def fake_completion(**kwargs: Any) -> _Response:
        captured.update(kwargs)
        return _Response()

    monkeypatch.setattr(llm_module.litellm, "completion", fake_completion)
    monkeypatch.delenv("ACTE_DEFAULT_PROVIDER", raising=False)
    monkeypatch.delenv("ACTE_DEFAULT_MODEL", raising=False)
    monkeypatch.delenv("OPENCODE_ZEN_API_URL", raising=False)
    monkeypatch.delenv("OPENCODE_GO_API_URL", raising=False)
    return captured


def test_opencode_go_uses_openai_compatible_chat_completion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured = _capture_completion(monkeypatch)
    monkeypatch.setenv("OPENCODE_API_KEY", "oc-test-key")

    client = LiteLLMClient(model="deepseek-v4.1-flash", provider="opencode_go")
    assert client.complete("system", "user") == "pong"

    assert captured["model"] == "openai/deepseek-v4.1-flash"
    assert captured["api_base"] == "https://opencode.ai/zen/go/v1"
    assert captured["api_key"] == "oc-test-key"
    assert captured["extra_headers"]["x-opencode-session"]
    assert captured["extra_headers"]["User-Agent"].startswith("cv-typist/")
    assert client.connection_info["provider"] == "opencode_go"
    assert client.connection_info["api_key_present"] is True


def test_opencode_session_header_stable_and_overridable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured = _capture_completion(monkeypatch)
    monkeypatch.setenv("OPENCODE_API_KEY", "oc-test-key")
    monkeypatch.setenv("OPENCODE_SESSION_ID", "stable-session-123")

    client = LiteLLMClient(model="deepseek-v4.1-flash", provider="opencode_go")
    assert client.complete("system", "user") == "pong"

    headers = captured["extra_headers"]
    assert headers["x-opencode-session"] == "stable-session-123"
    assert headers["User-Agent"].startswith("cv-typist/")
    assert client.connection_info["session_id"] == "stable-session-123"


def test_non_opencode_provider_does_not_send_opencode_headers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured = _capture_completion(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "openai-test-key")

    client = LiteLLMClient(model="gpt-4o-mini", provider="openai")
    assert client.complete("system", "user") == "pong"

    assert "extra_headers" not in captured
    assert client.connection_info["api_key_present"] is True


def test_opencode_model_prefix_infers_zen_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    captured = _capture_completion(monkeypatch)
    monkeypatch.setenv("OPENCODE_API_KEY", "oc-test-key")

    client = LiteLLMClient(model="opencode/deepseek-v4-flash")
    assert client.complete("system", "user") == "pong"

    assert captured["model"] == "openai/deepseek-v4-flash"
    assert captured["api_base"] == "https://opencode.ai/zen/v1"
    assert captured["api_key"] == "oc-test-key"


def test_opencode_go_model_prefix_and_api_base_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured = _capture_completion(monkeypatch)
    monkeypatch.setenv("OPENCODE_API_KEY", "oc-env-key")
    monkeypatch.setenv("OPENCODE_GO_API_URL", "https://gateway.example/v1")

    client = LiteLLMClient(
        model="opencode_go/deepseek-v4.1-flash",
        api_key="explicit-key",
    )
    assert client.complete("system", "user") == "pong"

    assert captured["model"] == "openai/deepseek-v4.1-flash"
    assert captured["api_base"] == "https://gateway.example/v1"
    assert captured["api_key"] == "explicit-key"


def test_cli_main_loads_dotenv_before_app(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def fake_load_dotenv() -> bool:
        calls.append("dotenv")
        return True

    def fake_app() -> None:
        calls.append("app")

    monkeypatch.setattr(cli_module, "_ENV_BOOTSTRAP_INFO", None)
    monkeypatch.setattr("dotenv.find_dotenv", lambda **kw: "/tmp/test.env")
    monkeypatch.setattr("dotenv.load_dotenv", fake_load_dotenv)
    monkeypatch.setattr(cli_module, "app", fake_app)

    cli_module.main()

    assert calls == ["dotenv", "app"]
    assert cli_module._ENV_BOOTSTRAP_INFO is not None
    assert cli_module._ENV_BOOTSTRAP_INFO["path"] == "/tmp/test.env"
