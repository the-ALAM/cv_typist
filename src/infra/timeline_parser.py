"""Timeline parser — normalize employment date strings to integer-month intervals.

CVT-19: deterministic date-range normalization. Supports:

- ``YYYY-MM`` (e.g. ``2021-03``)
- ``YYYY`` (year-only; January-to-December convention, precision ``year``)
- Common month-name forms (``March 2021``, ``Mar 2021``, ``Mrz 2021``)
- En dash / hyphen / em dash separators (``2020-01 – 2022-06``)
- ``Present`` / ``Current`` as the end boundary, resolved with the injected
  ``as_of`` date — never the wall clock.

Unparseable or reversed ranges produce explicit warnings and are excluded;
they are never silently guessed.

Dependency rule: domain/ + stdlib only.
"""

from __future__ import annotations

import re
from datetime import date

from ..domain.models import MasterExperience
from ..domain.timeline import (
    DatePrecision,
    IntervalWarning,
    MonthInterval,
    NormalizedEmployment,
)

# Month-name lookup: English full + 3-letter abbreviations + common German.
_MONTH_NAMES: dict[str, int] = {}
for _i, (_full, _abbr) in enumerate(
    [
        ("january", "jan"), ("february", "feb"), ("march", "mar"),
        ("april", "apr"), ("may", "may"), ("june", "jun"),
        ("july", "jul"), ("august", "aug"), ("september", "sep"),
        ("october", "oct"), ("november", "nov"), ("december", "dec"),
    ]
):
    _MONTH_NAMES[_full] = _i
    _MONTH_NAMES[_abbr] = _i
    if _abbr == "mar":  # German March
        _MONTH_NAMES["mrz"] = _i
    if _full == "may":  # German Mai
        _MONTH_NAMES["mai"] = _i
    if _full == "june":  # German Juni
        _MONTH_NAMES["juni"] = _i
    if _full == "july":  # German Juli
        _MONTH_NAMES["juli"] = _i
# Other German months (full names) share stems with English; add explicit ones.
for _de, _idx in (
    ("januar", 0), ("februar", 1), ("april", 3), ("august", 7),
    ("oktober", 9), ("dezember", 11),
):
    _MONTH_NAMES[_de] = _idx

# Range separator: en/em dash anywhere; "to"/"bis" and hyphen(s) need
# surrounding whitespace so the internal "YYYY-MM" hyphen never splits.
_SEP_RE = re.compile(r"\s*(?:–|—|-(?=\s)|\s-\s|\s+to\s+|\s+bis\s+)\s*", re.I)
_YM_RE = re.compile(r"^(\d{4})[-/](\d{1,2})$")
_YEAR_RE = re.compile(r"^(\d{4})$")
_MONTH_YEAR_RE = re.compile(r"^([a-zä]+\.?)\s+(\d{4})$", re.I)
_YEAR_MONTH_RE = re.compile(r"^(\d{4})[-/\s]+([a-zä]+\.?)$", re.I)
_CURRENT_RE = re.compile(r"^(present|current|heute|aktuell)$", re.I)


class _Boundary:
    """Parsed boundary: month index 0-11 and year, or a marker for Present."""

    __slots__ = ("year", "month", "precision", "is_present")

    def __init__(
        self,
        year: int | None,
        month: int | None,
        precision: DatePrecision,
        is_present: bool = False,
    ) -> None:
        self.year = year
        self.month = month
        self.precision = precision
        self.is_present = is_present


def _month_from_name(token: str) -> int | None:
    """Return 0-based month index for a month-name token, else None."""
    key = token.lower().rstrip(".").strip()
    if not key:
        return None
    # Try exact then prefix match (e.g. "sept").
    if key in _MONTH_NAMES:
        return _MONTH_NAMES[key]
    for name, idx in _MONTH_NAMES.items():
        if len(key) >= 3 and name.startswith(key):
            return idx
    return None


def _parse_boundary(token: str) -> _Boundary | None:
    """Parse a single date boundary token. Returns None when unparseable."""
    token = token.strip().rstrip(",").strip()
    if not token:
        return None

    if _CURRENT_RE.match(token):
        return _Boundary(None, None, DatePrecision.MONTH, is_present=True)

    m = _YM_RE.match(token)
    if m:
        year, month = int(m.group(1)), int(m.group(2))
        if 1 <= month <= 12:
            return _Boundary(year, month - 1, DatePrecision.MONTH)
        return None

    m = _MONTH_YEAR_RE.match(token)
    if m:
        month = _month_from_name(m.group(1))
        if month is not None:
            return _Boundary(int(m.group(2)), month, DatePrecision.MONTH)
        return None

    m = _YEAR_MONTH_RE.match(token)
    if m:
        month = _month_from_name(m.group(2))
        if month is not None:
            return _Boundary(int(m.group(1)), month, DatePrecision.MONTH)
        return None

    m = _YEAR_RE.match(token)
    if m:
        # Year-only: January-to-December convention (month=0/11 set by caller).
        return _Boundary(int(m.group(1)), None, DatePrecision.YEAR)

    return None


def parse_date_range(raw: str, as_of: date) -> tuple[MonthInterval | None, list[IntervalWarning]]:
    """Normalize one date-range string to a :class:`MonthInterval`.

    Returns ``(interval, warnings)``. The interval is ``None`` when the range
    is unparseable or reversed; warnings explain why.
    """
    warnings: list[IntervalWarning] = []
    raw = (raw or "").strip()
    if not raw:
        return None, [IntervalWarning(experience_id="", raw=raw, reason="empty")]

    # "2020 - Present" style: split on the separator once.
    parts = _SEP_RE.split(raw, maxsplit=1)
    if len(parts) != 2 and "-" in raw:
        # No-space "2020-2022" / "2020-01-2022-06": split at a hyphen whose
        # left side still parses as a date boundary. Prefer the LAST such
        # hyphen so the internal "YYYY-MM" hyphen is not chosen.
        for cut in range(len(raw) - 1, 0, -1):
            if raw[cut] != "-":
                continue
            lb_probe = _parse_boundary(raw[:cut])
            if lb_probe is not None and not lb_probe.is_present:
                parts = [raw[:cut], raw[cut + 1 :]]
                break

    if len(parts) != 2:
        # Single boundary: treat as a one-month range only if month-precision.
        b = _parse_boundary(raw)
        if b is None or b.precision != DatePrecision.MONTH or b.is_present:
            return None, [IntervalWarning(experience_id="", raw=raw, reason="unparseable")]
        start = b.year * 12 + b.month
        interval = MonthInterval(
            start=start,
            end=start,
            precision=DatePrecision.MONTH,
            source_experience_id="",
        )
        return interval, warnings

    left, right = parts
    lb = _parse_boundary(left)
    rb = _parse_boundary(right)
    if lb is None or rb is None:
        return None, [IntervalWarning(experience_id="", raw=raw, reason="unparseable")]

    # Precision: year if either boundary is year-only.
    precision = (
        DatePrecision.YEAR
        if DatePrecision.YEAR in (lb.precision, rb.precision)
        else DatePrecision.MONTH
    )

    # Start month: January when year-only.
    start_month = lb.month if lb.month is not None else 0
    # End: December when year-only; Present resolves to as_of month.
    if rb.is_present:
        end_year, end_month = as_of.year, as_of.month - 1
    else:
        end_year = rb.year
        end_month = rb.month if rb.month is not None else 11

    if lb.year is None:  # "Present" as start — nonsensical; unparseable.
        return None, [IntervalWarning(experience_id="", raw=raw, reason="unparseable")]

    start = lb.year * 12 + start_month
    end = end_year * 12 + end_month
    if end < start:
        return None, [IntervalWarning(experience_id="", raw=raw, reason="reversed")]

    interval = MonthInterval(
        start=start,
        end=end,
        precision=precision,
        source_experience_id="",
    )
    return interval, warnings


def normalize_employment(
    master: MasterExperience, as_of: date
) -> tuple[list[NormalizedEmployment], list[IntervalWarning]]:
    """Normalize all employment experiences of a master profile.

    Returns ``(normalized, all_warnings)``. Experiences whose date range is
    unparseable or reversed get ``interval=None`` plus a warning and are
    excluded from the union in :mod:`candidate_facts`.
    """
    normalized: list[NormalizedEmployment] = []
    warnings: list[IntervalWarning] = []

    for exp in master.experiences:
        interval, warns = parse_date_range(exp.date, as_of)
        record = NormalizedEmployment(
            experience_id=exp.id,
            role=exp.role,
            company=exp.company,
            raw_date=exp.date,
        )
        if interval is not None:
            record = record.model_copy(
                update={
                    "interval": interval.model_copy(
                        update={"source_experience_id": exp.id}
                    ),
                    "warnings": [
                        w.model_copy(update={"experience_id": exp.id}) for w in warns
                    ],
                }
            )
        else:
            record = record.model_copy(
                update={
                    "warnings": [
                        w.model_copy(
                            update={"experience_id": exp.id, "raw": exp.date}
                        )
                        for w in warns
                    ]
                }
            )
            warnings.extend(record.warnings)
        normalized.append(record)

    return normalized, warnings
