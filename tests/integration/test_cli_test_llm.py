"""CLI test-llm command + structured JSON logging/OpenCode header contracts."""

from __future__ import annotations

import json
from typing import Any

import pytest
from typer.testing import CliRunner

import src.entrypoints.cli as cli_module
import src.infra.llm as llm_module
from src.entrypoints.cli import app


@pytest.fixture(autouse=True)
def _isolate_env_bootstrap(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli_module, "_ENV_BOOTSTRAP_INFO", None)


class _Message:
    content = "pong"


class _Choice:
    message = _Message()
    finish_reason = "stop"


class _Usage:
    prompt_tokens = 7
    completion_tokens = 1
    total_tokens = 8


class _Response:
    id = "resp-test-1"
    choices = [_Choice()]
    usage = _Usage()


def _capture(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    captured: dict[str, Any] = {}

    def fake_completion(**kwargs: Any) -> _Response:
        captured.update(kwargs)
        return _Response()

    monkeypatch.setattr(llm_module.litellm, "completion", fake_completion)
    monkeypatch.delenv("ACTE_DEFAULT_PROVIDER", raising=False)
    monkeypatch.delenv("ACTE_DEFAULT_MODEL", raising=False)
    monkeypatch.delenv("OPENCODE_GO_API_URL", raising=False)
    monkeypatch.delenv("OPENCODE_SESSION_ID", raising=False)
    return captured


def test_test_llm_command_success_with_opencode_headers_and_json_logs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured = _capture(monkeypatch)
    monkeypatch.setenv("OPENCODE_API_KEY", "oc-test-secret-key")
    runner = CliRunner()

    result = runner.invoke(
        app,
        [
            "test-llm",
            "--provider",
            "opencode_go",
            "--model",
            "deepseek-v4.1-flash",
            "--log-format",
            "json",
        ],
    )

    assert result.exit_code == 0, result.output
    assert "LLM connectivity OK" in result.output
    assert "oc-test-secret-key" not in result.output
    assert captured["model"] == "openai/deepseek-v4.1-flash"
    assert captured["extra_headers"]["x-opencode-session"]
    assert captured["extra_headers"]["User-Agent"].startswith("cv-typist/")
    assert captured["api_key"] == "oc-test-secret-key"

    log_lines = [line for line in result.output.splitlines() if line.strip().startswith("{")]
    events = [json.loads(line) for line in log_lines]
    event_names = {entry["event"] for entry in events}
    assert {"llm_client_configured", "llm_api_key_check", "llm_request", "llm_response", "llm_test_passed"} <= event_names
    request_event = next(entry for entry in events if entry["event"] == "llm_request")
    assert request_event["provider"] == "opencode_go"
    assert request_event["model"] == "openai/deepseek-v4.1-flash"
    assert request_event["session_id"]
    assert request_event["request_id"]
    assert request_event["system_chars"] > 0
    assert "system_sha256" in request_event
    assert "oc-test-secret-key" not in json.dumps(events)


def test_test_llm_command_missing_opencode_key_fails_clearly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _capture(monkeypatch)
    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
    runner = CliRunner()

    result = runner.invoke(
        app,
        ["test-llm", "--provider", "opencode_go", "--model", "deepseek-v4.1-flash"],
    )

    assert result.exit_code == 1
    assert "OPENCODE_API_KEY is not set" in result.output


def test_test_llm_command_reports_failure_and_request_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _capture(monkeypatch)
    monkeypatch.setenv("OPENCODE_API_KEY", "oc-test-key")

    def fail_completion(**kwargs: Any) -> Any:
        raise RuntimeError("network unreachable")

    monkeypatch.setattr(llm_module.litellm, "completion", fail_completion)
    runner = CliRunner()

    result = runner.invoke(
        app,
        [
            "test-llm",
            "--provider",
            "opencode_go",
            "--model",
            "deepseek-v4.1-flash",
            "--log-format",
            "json",
        ],
    )

    assert result.exit_code == 1
    assert "LLM connectivity test failed" in result.output
    events = [
        json.loads(line)
        for line in result.output.splitlines()
        if line.strip().startswith("{")
    ]
    failed = next(entry for entry in events if entry["event"] == "llm_test_failed")
    assert failed["error_type"] == "SelectionError"
    assert failed["cause_type"] == "RuntimeError"
    assert "network unreachable" in failed["error"]
