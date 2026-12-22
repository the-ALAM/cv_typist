"""Structured telemetry formatting, context fields, and file-load events."""

from __future__ import annotations

import io
import json
import logging
from pathlib import Path

from src.infra.loader import load_config, load_master
from src.infra.telemetry import (
    StructuredFormatter,
    fingerprint_file,
    log_context,
    log_event,
    log_file_loaded,
)


def test_structured_formatter_json_lines_includes_context_and_fields() -> None:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(StructuredFormatter("json"))
    test_logger = logging.getLogger("tests.telemetry.json")
    test_logger.handlers = [handler]
    test_logger.propagate = False
    test_logger.setLevel(logging.DEBUG)

    with log_context(run_id="run-123"):
        log_event(
            test_logger,
            logging.INFO,
            "llm_request",
            "Sending LLM request",
            provider="opencode_go",
            model="openai/deepseek-v4.1-flash",
            attempt=1,
        )

    payload = json.loads(stream.getvalue().strip())
    assert payload["event"] == "llm_request"
    assert payload["message"] == "Sending LLM request"
    assert payload["level"] == "info"
    assert payload["run_id"] == "run-123"
    assert payload["provider"] == "opencode_go"
    assert payload["attempt"] == 1
    assert payload["ts"].endswith("Z")


def test_structured_formatter_text_is_parseable_key_value() -> None:
    record = logging.LogRecord(
        name="src.infra.llm",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="LLM response received",
        args=(),
        exc_info=None,
    )
    record.event = "llm_response"  # type: ignore[attr-defined]
    record.fields = {  # type: ignore[attr-defined]
        "provider": "opencode_go",
        "latency_ms": 42.5,
        "request_id": "abc123",
    }

    line = StructuredFormatter("text").format(record)

    assert "event=llm_response" in line
    assert 'msg="LLM response received"' in line
    assert 'provider="opencode_go"' in line
    assert "latency_ms=42.5" in line
    assert 'request_id="abc123"' in line


def test_log_file_loaded_emits_hash_and_metadata(tmp_path: Path, caplog) -> None:
    file_path = tmp_path / "sample.yaml"
    file_path.write_text("hello: world\n", encoding="utf-8")

    with caplog.at_level(logging.INFO, logger="tests.telemetry.file"):
        log_file_loaded(
            logging.getLogger("tests.telemetry.file"),
            "config",
            file_path,
            max_pages=1,
        )

    record = caplog.records[-1]
    assert record.event == "file_loaded"  # type: ignore[attr-defined]
    fields = record.fields  # type: ignore[attr-defined]
    assert fields["kind"] == "config"
    assert fields["path"] == str(file_path)
    assert fields["max_pages"] == 1
    assert fields["size_bytes"] == file_path.stat().st_size
    assert fields["sha256"] == fingerprint_file(file_path)
    assert fields["sha256"]


def test_loader_emits_structured_file_loaded_events(tmp_path: Path, caplog) -> None:
    master_path = tmp_path / "master.yaml"
    master_path.write_text("experiences: []\n", encoding="utf-8")
    config_path = tmp_path / "config.yaml"
    config_path.write_text("max_pages: 1\n", encoding="utf-8")

    with caplog.at_level(logging.INFO, logger="src.infra.loader"):
        master = load_master(master_path)
        config = load_config(config_path)

    assert master.experiences == []
    assert config.max_pages == 1
    events = [r for r in caplog.records if getattr(r, "event", None) == "file_loaded"]
    kinds = {r.fields["kind"] for r in events if hasattr(r, "fields")}  # type: ignore[attr-defined]
    assert {"master_profile", "config"} <= kinds
    master_event = next(r for r in events if r.fields["kind"] == "master_profile")  # type: ignore[attr-defined]
    assert master_event.fields["experiences"] == 0  # type: ignore[attr-defined]
    assert "sha256" in master_event.fields  # type: ignore[attr-defined]
