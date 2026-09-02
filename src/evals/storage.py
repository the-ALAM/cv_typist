"""Concurrency-safe append-only JSONL storage for immutable feedback events."""

from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
from typing import Final

from pydantic import TypeAdapter, ValidationError

from ..domain.exceptions import ConfigError
from ..domain.feedback import FeedbackOutcome, StoredFeedbackEvent
from ..domain.run import GenerationRun

_MANIFEST_NAME: Final = "generation_manifest.json"
_EVENTS_NAME: Final = "events.jsonl"
_SCHEMA_VERSION: Final = "1.0"
_EVENT_ADAPTER: Final = TypeAdapter(StoredFeedbackEvent)


class JsonlFeedbackStore:
    """Append and reconstruct feedback without exposing mutation operations."""

    def __init__(
        self,
        feedback_dir: Path | str = Path("output/feedback"),
        runs_dir: Path | str = Path("output/runs"),
    ) -> None:
        self._feedback_dir = Path(feedback_dir)
        self._runs_dir = Path(runs_dir)
        self._path = self._feedback_dir / _EVENTS_NAME
        self._lock_path = self._feedback_dir / ".append.lock"

    @property
    def path(self) -> Path:
        """Return the immutable event-log path."""
        return self._path

    def validate_reference(self, event: StoredFeedbackEvent) -> Path:
        """Resolve and validate the event's run manifest and optional artifact."""
        run_dir = self._find_run_dir(event.run_id)
        if event.artifact_ref is not None:
            artifact = run_dir / event.artifact_ref
            if not artifact.is_file():
                raise ConfigError(
                    f"Artifact {event.artifact_ref!r} does not exist in run {event.run_id!r}"
                )
        return run_dir

    def append(self, event: StoredFeedbackEvent) -> StoredFeedbackEvent:
        """Validate and atomically append one complete JSON record."""
        self.validate_reference(event)
        self._feedback_dir.mkdir(parents=True, exist_ok=True)
        record = event.model_dump_json() + "\n"
        payload = record.encode("utf-8")
        with self._lock_path.open("a+b") as lock_file:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                descriptor = os.open(
                    self._path,
                    os.O_APPEND | os.O_CREAT | os.O_WRONLY,
                    0o600,
                )
                with os.fdopen(descriptor, "ab") as event_file:
                    event_file.write(payload)
                    event_file.flush()
                    os.fsync(event_file.fileno())
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
        return event

    def read_events(
        self,
        run_id: str | None = None,
        outcome: FeedbackOutcome | None = None,
    ) -> list[StoredFeedbackEvent]:
        """Read and validate every record, optionally filtering the audit history."""
        if not self._path.exists():
            return []
        events: list[StoredFeedbackEvent] = []
        with self._lock_path.open("a+b") as lock_file:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_SH)
            try:
                lines = self._path.read_text(encoding="utf-8").splitlines()
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
        for line_number, line in enumerate(lines, start=1):
            event = self._parse_line(line, line_number)
            if run_id is not None and event.run_id != run_id:
                continue
            if outcome is not None and event.outcome is not outcome:
                continue
            events.append(event)
        return events

    def _find_run_dir(self, run_id: str) -> Path:
        if not self._runs_dir.is_dir():
            raise ConfigError(f"Unknown run_id {run_id!r}: runs directory does not exist")
        matches: list[Path] = []
        for candidate in self._runs_dir.iterdir():
            manifest_path = candidate / _MANIFEST_NAME
            if not manifest_path.is_file():
                continue
            try:
                manifest = GenerationRun.model_validate_json(
                    manifest_path.read_text(encoding="utf-8")
                )
            except (OSError, ValidationError):
                continue
            if manifest.run_id == run_id:
                matches.append(candidate)
        if len(matches) != 1:
            raise ConfigError(f"Unknown run_id {run_id!r}: expected exactly one run manifest")
        return matches[0]

    @staticmethod
    def _parse_line(line: str, line_number: int) -> StoredFeedbackEvent:
        try:
            raw = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ConfigError(f"Corrupt feedback JSONL record at line {line_number}") from exc
        if not isinstance(raw, dict) or raw.get("schema_version") != _SCHEMA_VERSION:
            raise ConfigError(f"Unsupported feedback schema version at line {line_number}")
        try:
            return _EVENT_ADAPTER.validate_python(raw)
        except ValidationError as exc:
            raise ConfigError(f"Invalid feedback event at line {line_number}: {exc}") from exc


__all__ = ["JsonlFeedbackStore"]
