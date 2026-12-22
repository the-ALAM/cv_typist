"""All custom exceptions for ACTE.

Dependency rule: stdlib only. Import from nowhere in acte.*.

Usage:
    from src.domain.exceptions import LayoutError, RenderError
"""

from __future__ import annotations


class ACTEError(Exception):
    """Base exception. Catch this to handle any ACTE-specific error."""


# ── Layout / loop ──────────────────────────────────────────────────────────────


class LayoutError(ACTEError):
    """Raised when the heuristic loop exhausts all adjustment steps and still
    cannot fit the content within TailoredConfig.max_pages."""


# ── Rendering / compilation ────────────────────────────────────────────────────


class RenderError(ACTEError):
    """Raised when Jinja2 templating or Typst compilation fails."""


class TemplateNotFoundError(RenderError):
    """Raised when the requested .typ.j2 template cannot be located."""


class TemplateManifestError(ACTEError):
    """Raised when a template manifest.toml is missing, malformed, or invalid."""


class TemplateCompileError(ACTEError):
    """Raised when a registered template's compile command fails."""


# ── AI / selection ─────────────────────────────────────────────────────────────


class SelectionError(ACTEError):
    """Raised when the SelectionAgent fails to rank or return valid content."""


class GroundingError(ACTEError):
    """Raised when the GroundingGuard detects a hallucinated bullet or role."""


class GapGroundingError(ACTEError):
    """Raised when gap-analysis evidence or suggestions fail grounding.

    Carries structured ``GroundingFailure`` records so callers can preserve
    the prior validated gap report and record actionable warnings.
    """

    def __init__(self, message: str, failures: list | None = None) -> None:
        super().__init__(message)
        self.failures: list = list(failures or [])


# ── Persistence / cache ────────────────────────────────────────────────────────


class CacheError(ACTEError):
    """Raised on cache read/write failures."""


# ── Input validation ───────────────────────────────────────────────────────────


class ConfigError(ACTEError):
    """Raised for invalid TailoredConfig values that pass Pydantic but are
    semantically wrong (e.g. min_font_size > initial font_size)."""


# ── Ingestion / parsing ───────────────────────────────────────────────────────


class IngestionError(ACTEError):
    """Raised when experience ingestion from PDF/text fails."""


class JDParseError(ACTEError):
    """Raised when job description parsing fails."""
