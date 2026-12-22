"""Application lifecycle domain models — tracker rows, outcomes, drafts, calibration.

Dependency rule: stdlib + pydantic only. No imports from src.*.

This module owns the vocabulary of the application tracker and /outcome command:
- :class:`ApplicationRecord` — one row of ``job_search_tracker.csv``.
- :class:`OutcomeEvent` — a recorded application result (interview/offer/rejection/
  silence) with an archive write.
- :class:`FollowUpDraft` / :class:`ThankYouDraft` — deterministic, grounded drafts.
- :class:`WeightSuggestion` / :class:`CalibrationResult` — fit-framework
  calibration output (suggestions only; never mutates skill files).

Follow-ups are capped at ``MAX_FOLLOW_UPS`` per application. The follow-up count
is derived from tracker ``notes`` entries carrying a ``follow_up_<n> <date>``
marker, so it survives CSV round-trips without an extra column.
"""

from __future__ import annotations

import re
from datetime import date
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, Field

MAX_FOLLOW_UPS = 2
FOLLOW_UP_THRESHOLD_DAYS = 10
FOLLOW_UP_GAP_DAYS = 7
FOLLOW_UP_NOTE_PREFIX = "follow_up_"

# Statuses recorded through the /outcome command.
OUTCOME_STATUSES = ("interview", "offer", "rejection", "silence")

# A status is "resolved" when it is a final/milestone result usable by
# calibration (the application stopped being merely open).
RESOLVED_STATUSES = frozenset({"interview", "offer", "rejection", "silence", "withdrawn"})

# Statuses that count as a positive signal for calibration ("got interviews").
POSITIVE_STATUSES = frozenset({"interview", "offer"})

_SAFE_SLUG_RE = re.compile(r"[^a-z0-9]+")


def slugify(value: str) -> str:
    """Filesystem-safe slug for archive directory names.

    ``"Acme Corp"`` → ``acme-corp``. Empty results fall back to ``"unnamed"``
    so a missing company/role never collides into a shared directory.
    """
    slug = _SAFE_SLUG_RE.sub("-", (value or "").lower()).strip("-")
    return slug or "unnamed"


class ApplicationStatus(StrEnum):
    OPEN = "open"
    APPLIED = "applied"
    INTERVIEW = "interview"
    OFFER = "offer"
    REJECTION = "rejection"
    SILENCE = "silence"
    WITHDRAWN = "withdrawn"


class OptimizationLevel(StrEnum):
    STANDARD = "standard"
    OPTIMIZE = "optimize"


class ApplicationRecord(BaseModel):
    """One row of ``job_search_tracker.csv``.

    ``notes`` is a list of free-text log lines; follow-up markers
    (``follow_up_<n> <date>``) are stored here so the count survives CSV
    round-trips. ``follow_up_date`` is the next scheduled contact date.
    """

    company: str
    role: str
    status: ApplicationStatus = ApplicationStatus.OPEN
    date_applied: date | None = None
    fit_score: float | None = Field(default=None, ge=0.0, le=100.0)
    evaluation_verdict: str | None = None
    outcome: str | None = None
    follow_up_date: date | None = None
    notes: list[str] = Field(default_factory=list)

    @property
    def archive_name(self) -> str:
        """Slug pair used as the archive directory name (``{company}_{role}``)."""
        return f"{slugify(self.company)}_{slugify(self.role)}"

    @property
    def is_resolved(self) -> bool:
        return self.status.value in RESOLVED_STATUSES

    @property
    def is_positive(self) -> bool:
        return self.status.value in POSITIVE_STATUSES

    def follow_up_count(self) -> int:
        """Number of follow-ups sent, derived from ``notes`` markers."""
        return sum(1 for note in self.notes if note.startswith(FOLLOW_UP_NOTE_PREFIX))

    def can_follow_up(self) -> bool:
        """True when this application may receive another deterministic follow-up."""
        return (
            not self.is_resolved
            and self.follow_up_count() < MAX_FOLLOW_UPS
            and self.date_applied is not None
        )

    def days_since_last_contact(self, today: date) -> int | None:
        """Days since the last contact (latest follow-up marker, else applied date)."""
        anchor = self.date_applied
        for note in self.notes:
            if not note.startswith(FOLLOW_UP_NOTE_PREFIX):
                continue
            try:
                marker = date.fromisoformat(note.split()[1])
            except (IndexError, ValueError):
                continue
            if anchor is None or marker > anchor:
                anchor = marker
        if anchor is None:
            return None
        return (today - anchor).days


class OutcomeEvent(BaseModel):
    """A single recorded application result."""

    company: str
    role: str
    status: ApplicationStatus
    occurred_on: date
    notes: str | None = None


class FollowUpDraft(BaseModel):
    """Deterministic follow-up draft grounded in archived materials."""

    company: str
    role: str
    attempt: int
    subject: str
    body: str
    grounded_claims: list[str] = Field(default_factory=list)


class ThankYouDraft(BaseModel):
    """Deterministic thank-you note draft for an interview/offer milestone."""

    company: str
    role: str
    subject: str
    body: str


class WeightSuggestion(BaseModel):
    """A proposed rebalance of one dimension's weight (never applied to files)."""

    dimension: str
    current_weight: float
    suggested_weight: float
    rationale: str


class CalibrationResult(BaseModel):
    """Calibration output: per-dimension weight suggestions, or a skip reason."""

    n_resolved: int
    n_positive: int
    suggestions: list[WeightSuggestion] = Field(default_factory=list)
    message: str = ""


class ArchiveLayout(BaseModel):
    """Resolved paths for one application archive."""

    dir: Path
    cv_pdf: Path
    cover_letter_pdf: Path
    job_posting: Path
    evaluation_md: Path
    outcome_md: Path
