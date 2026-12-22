"""Structured operational telemetry for CLI/API logs.

Every event is emitted at INFO/WARNING through the standard ``logging`` module
with a stable ``event`` name and flat structured fields.  Two terminal formats
are supported:

* ``text`` (default): human-readable ``key=value`` line with JSON-encoded values
* ``json``: one JSON object per line (JSON Lines) for easy ingestion

No prompt contents, API keys, or private profile values are logged — only
metadata, counts, hashes, paths, and request identifiers.

Dependency rule: stdlib only.
"""

from __future__ import annotations

import contextvars
import hashlib
import json
import logging
import sys
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TextIO

_CONTEXT: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar(
    "acte_log_context", default=None
)
_RESERVED_KEYS = frozenset({"ts", "time", "level", "logger", "event", "message"})
_TEXT_LOG_LEVELS = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
    "CRITICAL": logging.CRITICAL,
}
_NOISY_LOGGERS = {
    "LiteLLM": logging.CRITICAL,
    "litellm": logging.WARNING,
    "httpx": logging.WARNING,
    "httpcore": logging.WARNING,
    "urllib3": logging.WARNING,
}


def _json_default(value: Any) -> str:
    if isinstance(value, Path):
        return str(value)
    return str(value)


def _json_safe(value: Any) -> Any:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Mapping):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_json_safe(v) for v in value]
    return str(value)


def fingerprint(value: str | bytes) -> str:
    """Return a short, non-reversible content fingerprint for telemetry."""
    raw = value.encode("utf-8") if isinstance(value, str) else value
    return hashlib.sha256(raw).hexdigest()[:16]


def fingerprint_file(path: Path, *, max_bytes: int = 10 * 1024 * 1024) -> str | None:
    """Best-effort short content hash; returns None for missing/large/unreadable files."""
    try:
        if not path.is_file() or path.stat().st_size > max_bytes:
            return None
        return fingerprint(path.read_bytes())
    except OSError:
        return None


def normalize_log_format(value: str | None) -> str:
    """Validate/normalize log format (``text`` or ``json``)."""
    normalized = (value or "text").strip().lower()
    if normalized not in {"text", "json"}:
        raise ValueError("log_format must be 'text' or 'json'")
    return normalized


def resolve_log_level(
    *,
    verbose: bool = False,
    quiet: bool = False,
    explicit: str | None = None,
) -> int:
    """Resolve the effective logging level from CLI flags/env."""
    import os

    if explicit:
        key = explicit.strip().upper()
        if key not in _TEXT_LOG_LEVELS:
            raise ValueError("log_level must be DEBUG, INFO, WARNING, ERROR, or CRITICAL")
        return _TEXT_LOG_LEVELS[key]

    env_level = os.environ.get("ACTE_LOG_LEVEL")
    if env_level and env_level.strip().upper() in _TEXT_LOG_LEVELS:
        return _TEXT_LOG_LEVELS[env_level.strip().upper()]
    if verbose:
        return logging.DEBUG
    if quiet:
        return logging.WARNING
    return logging.INFO


class _DynamicStderrHandler(logging.StreamHandler):
    """StreamHandler that resolves ``sys.stderr`` at emit time.

    Avoids holding a reference to a pytest/CLI captured stream that may be
    closed later while the handler remains installed on the root logger.
    """

    def __init__(self) -> None:
        super().__init__()

    @property
    def stream(self) -> TextIO:
        return sys.stderr

    @stream.setter
    def stream(self, value: TextIO | None) -> None:
        # StreamHandler.__init__ assigns self.stream; ignore the stored value.
        pass


class StructuredFormatter(logging.Formatter):
    """Format log records as structured key=value text or JSON Lines."""

    def __init__(self, log_format: str = "text") -> None:
        super().__init__()
        self.log_format = normalize_log_format(log_format)

    def format(self, record: logging.LogRecord) -> str:
        fields: dict[str, Any] = {}
        fields.update(_CONTEXT.get() or {})
        record_fields = getattr(record, "fields", None)
        if isinstance(record_fields, Mapping):
            fields.update(record_fields)

        message = record.getMessage()
        event = getattr(record, "event", None) or "log"
        ts = (
            datetime.fromtimestamp(record.created, tz=UTC)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z")
        )

        if self.log_format == "json":
            payload: dict[str, Any] = {
                "ts": ts,
                "level": record.levelname.lower(),
                "logger": record.name,
                "event": event,
                "message": message,
            }
            for key, value in fields.items():
                if key in _RESERVED_KEYS:
                    continue
                payload[str(key)] = _json_safe(value)
            if record.exc_info:
                payload["exception"] = self.formatException(record.exc_info)
            return json.dumps(payload, ensure_ascii=False, default=_json_default)

        # Text format: stable prefix + JSON-encoded values so it stays parseable.
        line = (
            f"{ts} {record.levelname:<7} {record.name} "
            f"event={event} msg={json.dumps(message, ensure_ascii=False)}"
        )
        for key, value in fields.items():
            if key in _RESERVED_KEYS:
                continue
            encoded = json.dumps(_json_safe(value), ensure_ascii=False, default=_json_default)
            line += f" {key}={encoded}"
        if record.exc_info:
            line += "\n" + self.formatException(record.exc_info)
        return line


def configure_logging(
    *,
    level: str | int | None = None,
    log_format: str | None = None,
    verbose: bool = False,
    quiet: bool = False,
    stream: TextIO | None = None,
) -> None:
    """Install the structured stderr handler on the root logger.

    Idempotent: replaces only handlers previously installed by this function so
    pytest/caplog handlers are preserved.  Noisy third-party SDK loggers are
    quieted because we emit our own structured LLM events.
    """
    if isinstance(level, str):
        resolved_level = resolve_log_level(explicit=level, verbose=verbose, quiet=quiet)
    elif isinstance(level, int):
        resolved_level = level
    else:
        resolved_level = resolve_log_level(verbose=verbose, quiet=quiet)

    import os

    resolved_format = normalize_log_format(log_format or os.environ.get("ACTE_LOG_FORMAT"))
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, "_acte_structured_handler", False):
            root.removeHandler(handler)

    handler: logging.Handler = (
        logging.StreamHandler(stream) if stream is not None else _DynamicStderrHandler()
    )
    handler._acte_structured_handler = True
    handler.setFormatter(StructuredFormatter(resolved_format))
    root.addHandler(handler)
    root.setLevel(resolved_level)
    for logger_name, logger_level in _NOISY_LOGGERS.items():
        logging.getLogger(logger_name).setLevel(logger_level)


def _coerce_level(level: str | int) -> int:
    if isinstance(level, int):
        return level
    return _TEXT_LOG_LEVELS.get(str(level).strip().upper(), logging.INFO)


def log_event(
    logger: logging.Logger,
    level: str | int,
    event: str,
    message: str = "",
    **fields: Any,
) -> None:
    """Emit one structured event with flat fields."""
    logger.log(
        _coerce_level(level),
        message or event,
        extra={"event": event, "fields": fields},
    )


@contextmanager
def log_context(**fields: Any) -> Iterator[None]:
    """Temporarily bind fields (e.g. request_id) to every emitted log record."""
    current = dict(_CONTEXT.get() or {})
    current.update(fields)
    token = _CONTEXT.set(current)
    try:
        yield
    finally:
        _CONTEXT.reset(token)


def log_file_loaded(
    logger: logging.Logger,
    kind: str,
    path: Path | str,
    **details: Any,
) -> None:
    """Emit a standard ``file_loaded`` event for an input/manifest/template file."""
    path_obj = Path(path)
    fields: dict[str, Any] = {
        "kind": kind,
        "path": str(path_obj),
        "exists": path_obj.exists(),
        "suffix": path_obj.suffix.lower(),
    }
    try:
        if path_obj.is_file():
            fields["size_bytes"] = path_obj.stat().st_size
            fields["sha256"] = fingerprint_file(path_obj)
    except OSError:
        pass
    fields.update(details)
    log_event(logger, logging.INFO, "file_loaded", f"Loaded {kind}", **fields)
