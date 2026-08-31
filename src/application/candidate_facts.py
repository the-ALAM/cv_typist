"""Candidate facts — deterministic experience derivation from MasterExperience.

CVT-19: total professional experience is the union of employment intervals
(overlapping roles counted once). Projects never add to the professional
total. All derived numbers carry source experience IDs, normalized intervals,
precision, and warnings so downstream prompts, manifests, and evaluation
harnesses quote them instead of recalculating.

Dependency rule: domain/ + infra/ + stdlib only (no entrypoints).
"""

from __future__ import annotations

from datetime import date as _date

from ..domain.models import MasterExperience
from ..domain.timeline import (
    DerivedExperienceFact,
    IntervalWarning,
    MonthInterval,
    NormalizedEmployment,
)
from ..infra.timeline_parser import normalize_employment


def union_months(intervals: list[MonthInterval]) -> int:
    """Return the total covered months of the union of *intervals*.

    Overlapping intervals are merged before counting, so concurrent roles
    are not double-counted.
    """
    if not intervals:
        return 0
    sorted_ivs = sorted(intervals, key=lambda iv: (iv.start, iv.end))
    total = 0
    cur_start = sorted_ivs[0].start
    cur_end = sorted_ivs[0].end
    for iv in sorted_ivs[1:]:
        if iv.start <= cur_end + 1:
            # Adjacent (gap of zero months) or overlapping — merge.
            cur_end = max(cur_end, iv.end)
        else:
            total += cur_end - cur_start + 1
            cur_start, cur_end = iv.start, iv.end
    total += cur_end - cur_start + 1
    return total


def derive_experience_fact(
    master: MasterExperience, as_of: _date
) -> DerivedExperienceFact:
    """Derive the deterministic total-experience fact for a master profile.

    Employment intervals are normalized with the injected *as_of* (Present /
    Current resolve to it); unparseable or reversed ranges are excluded with
    explicit warnings and never guessed.
    """
    normalized, warnings = normalize_employment(master, as_of)

    valid = [n for n in normalized if n.interval is not None]
    intervals = [n.interval for n in valid if n.interval is not None]
    total_months = union_months(intervals)

    return DerivedExperienceFact(
        as_of=as_of.isoformat(),
        total_months=total_months,
        total_years_display=f"{round(total_months / 12.0, 1):.1f}",
        employment=valid,
        excluded_warnings=warnings,
    )


def relevant_months(
    master: MasterExperience,
    as_of: _date,
    evidence_experience_ids: list[str],
) -> int:
    """Union months over only the evidence-bearing employment intervals.

    Used for requirement-specific "relevant experience" claims: only
    experiences whose IDs appear in *evidence_experience_ids* contribute.
    """
    normalized, _ = normalize_employment(master, as_of)
    id_set = set(evidence_experience_ids)
    intervals = [
        n.interval
        for n in normalized
        if n.interval is not None and n.experience_id in id_set
    ]
    return union_months(intervals)


__all__ = [
    "DerivedExperienceFact",
    "IntervalWarning",
    "NormalizedEmployment",
    "derive_experience_fact",
    "relevant_months",
    "union_months",
]
