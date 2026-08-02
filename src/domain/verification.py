"""PDF / ATS verification domain models.

Dependency rule: stdlib + pydantic only. No imports from acte.*.

These models describe the outcome of verifying a rendered PDF's text layer
against expected page count, contact details, reading order, and JD keywords.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field


class CheckStatus(StrEnum):
    """Result of a single verification check."""

    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"


class VerificationCheck(BaseModel):
    """One named check with a pass/fail/skip outcome."""

    name: str
    status: CheckStatus
    details: str = ""


class KeywordStatus(StrEnum):
    """Coverage status of a single JD keyword against the extracted text."""

    COVERED = "covered"
    SYNONYM_ONLY = "synonym-only"
    MISSING_HAVE = "missing(have)"
    MISSING_GAP = "missing(gap)"


class KeywordMatch(BaseModel):
    """Per-keyword ATS coverage result."""

    keyword: str
    priority: float = Field(default=1.0, ge=0.0, le=1.0)
    status: KeywordStatus
    note: str = ""


class VerificationResult(BaseModel):
    """Aggregate outcome of PDF verification.

    `passed` is True when every check that ran passed; SKIPPED checks
    (graceful degradation, missing optional data) do not fail the gate.

    `style_checks` are advisory: they surface writing-style violations
    (em-dashes, clichés, unverified company claims) without failing the
    ATS gate. Use `style_passed` when the caller wants to gate on style.
    """

    checks: list[VerificationCheck] = Field(default_factory=list)
    keyword_matches: list[KeywordMatch] = Field(default_factory=list)
    style_checks: list[VerificationCheck] = Field(default_factory=list)
    extracted_text: str = ""
    degraded: bool = False
    warnings: list[str] = Field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(c.status != CheckStatus.FAILED for c in self.checks)

    @property
    def style_passed(self) -> bool:
        return all(c.status != CheckStatus.FAILED for c in self.style_checks)

    @property
    def failed_checks(self) -> list[VerificationCheck]:
        return [c for c in self.checks if c.status == CheckStatus.FAILED]

    @property
    def coverage_pct(self) -> float:
        """Percentage of keywords covered (COVERED or SYNONYM_ONLY)."""
        if not self.keyword_matches:
            return 0.0
        covered = sum(
            1
            for m in self.keyword_matches
            if m.status in (KeywordStatus.COVERED, KeywordStatus.SYNONYM_ONLY)
        )
        return round(100.0 * covered / len(self.keyword_matches), 1)
