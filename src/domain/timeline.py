"""Timeline domain models — immutable intervals, precision, provenance, derived facts.

CVT-19: deterministic candidate facts. Employment date strings normalize to
integer-month intervals using one run-level injected ``as_of`` date. Total
professional experience is the union of employment intervals so overlapping
roles are not double-counted. Projects never add to the professional total.

Dependency rule: stdlib + pydantic only. No imports from acte.*.
"""

from __future__ import annotations

import math
from enum import StrEnum

from pydantic import BaseModel, Field


class DatePrecision(StrEnum):
    """Precision of a parsed date boundary."""

    MONTH = "month"  # e.g. 2021-03, March 2021
    YEAR = "year"  # e.g. 2021 (January-to-December convention)


class IntervalWarning(BaseModel):
    """A non-fatal problem detected while normalizing a date range."""

    experience_id: str
    raw: str
    reason: str  # e.g. "unparseable", "reversed", "empty"


class MonthInterval(BaseModel):
    """A normalized employment interval in integer months since year 0."""

    start: int  # inclusive, months since year 0 (e.g. 2021-03 -> 2021*12 + 2)
    end: int  # inclusive
    precision: DatePrecision
    source_experience_id: str

    @property
    def months(self) -> int:
        """Total months covered by this interval (inclusive bounds)."""
        return self.end - self.start + 1

    def overlaps(self, other: MonthInterval) -> bool:
        return self.start <= other.end and other.start <= self.end


class NormalizedEmployment(BaseModel):
    """One normalized employment record with its interval and warnings."""

    experience_id: str
    role: str
    company: str
    interval: MonthInterval | None = None  # None when unparseable/reversed
    warnings: list[IntervalWarning] = Field(default_factory=list)
    raw_date: str = ""


class DerivedExperienceFact(BaseModel):
    """Deterministic experience fact for prompts, manifests, and evaluation.

    All values are computed by code from normalized intervals — never by an
    LLM. Source IDs, normalized intervals, precision, and warnings are
    carried so downstream consumers can audit every number.
    """

    as_of: str  # ISO date of the run-level reference date
    total_months: int
    total_years_display: str  # rounded-up whole years, e.g. "5"
    employment: list[NormalizedEmployment] = Field(default_factory=list)
    excluded_warnings: list[IntervalWarning] = Field(default_factory=list)

    @property
    def total_years(self) -> float:
        return round(self.total_months / 12.0, 1)

    @property
    def total_years_rounded(self) -> int:
        """Approximate experience in whole years, rounding up (ceil)."""
        return math.ceil(self.total_months / 12.0)

    def summary_line(self) -> str:
        """Human-readable line for prompts and manifests."""
        return (
            f"Total professional experience: {self.total_years_display} years "
            f"({self.total_months} months, union of "
            f"{len(self.employment)} employment intervals, "
            f"{len(self.excluded_warnings)} excluded with warnings, as of {self.as_of}; "
            "always use this rounded-up whole-year figure, never decimals)"
        )
