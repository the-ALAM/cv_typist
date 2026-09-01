"""JD ingestion helpers for the Telegram adapter (CVT-23).

Pure functions: sanitize, validate, and classify job-description input before
it reaches the API. The bot must never paste raw untrusted bytes into a
request — these helpers are the adapter-side choke point, mirroring the
API's own ``sanitize_jd_text`` validation so limits match exactly.
"""

from __future__ import annotations

from dataclasses import dataclass

# Must match the API's ParseJDRequest.max_length (src/entrypoints/api.py).
MAX_JD_CHARS = 200_000
# Document upload cap (bytes) — bounds bot memory + API payload.
MAX_DOCUMENT_BYTES = 1_000_000

TEXT_EXTENSIONS = frozenset({".txt", ".md", ".text", ".markdown"})

_ERROR_VALIDATION = (
    "❌ That job description is too long ({chars} characters after "
    "sanitization; limit is {limit}). Split it into parts with /jd_start, "
    "or shorten it and try again."
)
_ERROR_UNSUPPORTED = (
    "❌ Unsupported file type: {name}\n"
    "Supported formats: .txt and .md (plain text or Markdown).\n"
    "For PDFs, copy the job posting text and send it as a message instead."
)
_ERROR_EMPTY = (
    "❌ The job description came out empty after sanitization. "
    "Send the posting text as a plain message."
)


@dataclass
class JDIngestionResult:
    """Outcome of JD ingestion: sanitized text or a safe user-facing error.

    For ``classify_document`` an accepted file has ``text=""`` (content is
    read later by the caller); ``ok`` then means "format and size accepted".
    """

    text: str | None = None
    error: str | None = None
    chars: int = 0
    filename: str | None = None
    bytes_size: int | None = None
    supported: bool = False

    @property
    def ok(self) -> bool:
        if self.error is not None:
            return False
        return self.text is not None or self.supported


def sanitize_and_validate_jd(text: str, *, chars_used: int | None = None) -> JDIngestionResult:
    """Sanitize JD text and enforce the shared length limit.

    ``chars_used`` lets multi-message collection pre-check the accumulated
    total before appending (so the user learns before hitting /jd_done).
    """
    from ..infra.jd_parser import sanitize_jd_text

    clean = sanitize_jd_text(text)
    if not clean or not clean.strip():
        return JDIngestionResult(error=_ERROR_EMPTY, chars=0)
    if len(clean) > MAX_JD_CHARS:
        return JDIngestionResult(
            error=_ERROR_VALIDATION.format(chars=len(clean), limit=MAX_JD_CHARS),
            chars=len(clean),
        )
    if chars_used is not None and chars_used + len(clean) > MAX_JD_CHARS:
        return JDIngestionResult(
            error=_ERROR_VALIDATION.format(
                chars=chars_used + len(clean), limit=MAX_JD_CHARS
            ),
            chars=chars_used + len(clean),
        )
    return JDIngestionResult(text=clean, chars=len(clean))


def classify_document(filename: str | None, size_bytes: int) -> JDIngestionResult:
    """Classify an uploaded document for JD ingestion.

    Text formats are accepted; PDF and everything else get a clear
    supported-format message (bounded local PDF extraction is not
    implemented, so it is not advertised).
    """
    name = filename or "(no filename)"
    ext = ""
    if "." in name:
        ext = "." + name.rsplit(".", 1)[1].lower()
    if ext not in TEXT_EXTENSIONS:
        return JDIngestionResult(error=_ERROR_UNSUPPORTED.format(name=name))
    if size_bytes > MAX_DOCUMENT_BYTES:
        return JDIngestionResult(
            error=(
                f"❌ File too large ({size_bytes:,} bytes; limit "
                f"{MAX_DOCUMENT_BYTES:,}). Send a smaller .txt/.md file."
            ),
            bytes_size=size_bytes,
            filename=name,
        )
    return JDIngestionResult(
        text="", filename=name, bytes_size=size_bytes, supported=True, chars=0
    )


def format_upload_feedback(result: JDIngestionResult, text: str) -> str:
    """Filename + size + character-count feedback for an accepted upload."""
    size = result.bytes_size if result.bytes_size is not None else len(text.encode("utf-8"))
    return (
        f"📄 Received {result.filename} ({size:,} bytes, "
        f"{len(text):,} characters). Starting generation... (use /stop to cancel)"
    )


def summarize_jd_progress(accumulated_chars: int, messages: int) -> str:
    """Character-count feedback during multi-message collection."""
    remaining = MAX_JD_CHARS - accumulated_chars
    return (
        f"📋 JD collection: {messages} message(s), {accumulated_chars:,} "
        f"characters so far ({remaining:,} left). Send more text, or "
        "/jd_done when finished, or /cancel to abort."
    )


__all__ = [
    "JDIngestionResult",
    "MAX_DOCUMENT_BYTES",
    "MAX_JD_CHARS",
    "TEXT_EXTENSIONS",
    "classify_document",
    "format_upload_feedback",
    "sanitize_and_validate_jd",
    "summarize_jd_progress",
]
