"""Outcome recording, deterministic follow-up/thank-you drafting, calibration.

This module implements the /outcome command's brain:
- :func:`record_outcome` — archive submitted docs, write outcome.md, update tracker.
- :func:`draft_follow_up` — DETERMINISTIC follow-up (no LLM) grounded only in
  the archived CV text (via pypdf) and the archived job posting; max 2 per app.
- :func:`draft_thank_you` — deterministic thank-you note for interview/offer.
- :func:`calibrate` / :func:`suggest_weight_changes` — read resolved
  applications' archived evaluations and *suggest* rebalanced dimension weights
  based on which dimensions separated interviews from non-interviews. Never
  mutates skill files.

Dependency rule: domain/ + infra/application_tracker + stdlib (re, csv, yaml).
"""

from __future__ import annotations

import logging
import re
from datetime import date
from pathlib import Path

from ..domain.application import (
    FOLLOW_UP_NOTE_PREFIX,
    MAX_FOLLOW_UPS,
    ApplicationRecord,
    ApplicationStatus,
    CalibrationResult,
    FollowUpDraft,
    OutcomeEvent,
    ThankYouDraft,
    WeightSuggestion,
)
from ..domain.evaluation import DIMENSION_WEIGHTS, JobEvaluation
from ..infra.application_tracker import (
    ApplicationTracker,
    archive_document,
    extract_archived_cv_text,
    load_evaluation_from_yaml,
    write_outcome_md,
)

logger = logging.getLogger(__name__)

_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "you",
        "your",
        "our",
        "have",
        "from",
        "are",
        "was",
        "were",
        "been",
        "will",
        "would",
        "can",
        "could",
        "should",
        "about",
        "into",
        "over",
        "under",
        "also",
        "than",
        "then",
        "them",
        "they",
        "their",
        "there",
        "what",
        "which",
        "when",
        "where",
        "who",
        "whom",
        "its",
        "has",
        "had",
        "but",
        "not",
        "all",
        "any",
        "each",
        "some",
        "such",
        "only",
        "own",
        "same",
        "so",
        "very",
        "just",
        "through",
        "during",
        "before",
        "after",
        "above",
        "below",
    }
)


def record_outcome(
    tracker: ApplicationTracker,
    *,
    company: str,
    role: str,
    status: ApplicationStatus,
    occurred_on: date,
    notes: str | None = None,
    cv_pdf: Path | None = None,
    cover_letter_pdf: Path | None = None,
    job_posting: Path | None = None,
    evaluation: JobEvaluation | None = None,
    evaluation_md: Path | None = None,
) -> ApplicationRecord:
    """Record an application result: archive docs, write outcome.md, update tracker.

    Returns the merged tracker row after the update.
    """
    event = OutcomeEvent(
        company=company,
        role=role,
        status=status,
        occurred_on=occurred_on,
        notes=notes,
    )
    layout = archive_document(
        tracker,
        company=company,
        role=role,
        cv_pdf=cv_pdf,
        cover_letter_pdf=cover_letter_pdf,
        job_posting=job_posting,
        evaluation=evaluation,
        evaluation_md=evaluation_md,
    )
    record = tracker.apply_outcome(event)

    if record.fit_score is None and evaluation is not None:
        record = record.model_copy(update={"fit_score": evaluation.overall_score})
    if record.evaluation_verdict is None and evaluation is not None:
        record = record.model_copy(update={"evaluation_verdict": evaluation.verdict})
    tracker.upsert(record)

    write_outcome_md(layout, record)
    return record


# ── follow-up drafting (deterministic) ─────────────────────────────────────────


def draft_follow_up(
    tracker: ApplicationTracker,
    *,
    company: str,
    role: str,
    today: date,
    threshold_days: int = 10,
) -> FollowUpDraft | None:
    """Draft a follow-up for an open application, or None if not yet due.

    Rules (all deterministic):
    - Only open (non-resolved) applications are eligible.
    - Never more than ``MAX_FOLLOW_UPS`` (2) per application.
    - Only when ``threshold_days`` have passed since the last contact.
    - Claims come ONLY from the archived CV text + job posting keywords.
    """
    record = tracker.find(company, role)
    if record is None:
        return None
    if not record.can_follow_up():
        return None

    since = record.days_since_last_contact(today)
    if since is None or since < threshold_days:
        return None

    attempt = record.follow_up_count() + 1
    layout = tracker.layout(company, role)
    cv_text = extract_archived_cv_text(layout)
    keywords = _jd_keywords(layout.job_posting)
    claims = _grounded_claims(cv_text, keywords)

    subject = _follow_up_subject(record, attempt)
    body = _follow_up_body(record, attempt, since, claims)
    return FollowUpDraft(
        company=company,
        role=role,
        attempt=attempt,
        subject=subject,
        body=body,
        grounded_claims=[c.text for c in claims],
    )


def mark_follow_up_sent(
    tracker: ApplicationTracker,
    *,
    company: str,
    role: str,
    sent_on: date,
) -> ApplicationRecord | None:
    """Record a sent follow-up on the tracker (increments the note marker)."""
    record = tracker.find(company, role)
    if record is None:
        return None
    if record.follow_up_count() >= MAX_FOLLOW_UPS:
        return record
    marker = f"{FOLLOW_UP_NOTE_PREFIX}{record.follow_up_count() + 1} {sent_on.isoformat()}"
    updated = record.model_copy(
        update={
            "notes": record.notes + [marker],
            "follow_up_date": sent_on,  # last-contact anchor
        }
    )
    tracker.upsert(updated)
    write_outcome_md(tracker.layout(company, role), updated)
    return updated


def _follow_up_subject(record: ApplicationRecord, attempt: int) -> str:
    label = "Follow-up" if attempt == 1 else "Second follow-up"
    return f"{label}: {record.role} at {record.company}"


def _follow_up_body(
    record: ApplicationRecord,
    attempt: int,
    since_days: int,
    claims: list[_Claim],
) -> str:
    lines: list[str] = []
    if attempt == 1:
        lines.append(
            f"Hi there, I applied for the {record.role} role at {record.company} "
            f"{since_days} days ago and wanted to briefly follow up."
        )
    else:
        lines.append(
            f"Hi there, I wanted to check back once more on the {record.role} role "
            f"at {record.company}. I understand you may still be reviewing candidates."
        )

    if claims:
        top = ", ".join(claims[0].keywords[:3])
        lines.append(
            f"As noted in my application, my experience with {claims[0].text.strip()} "
            f"maps directly to your need for {top}."
        )
        if len(claims) > 1:
            second = ", ".join(claims[1].keywords[:3])
            lines.append(
                f"I also highlighted {claims[1].text.strip()} for your {second} requirements."
            )
    else:
        lines.append(
            "I remain very interested in the position and happy to provide any "
            "additional information that would help your decision."
        )

    lines.append(
        "If you need anything from my side, please don't hesitate to reach out. "
        "Thank you for your time."
    )
    return "\n\n".join(lines)


# ── thank-you drafting (deterministic) ────────────────────────────────────────


def draft_thank_you(
    tracker: ApplicationTracker,
    *,
    company: str,
    role: str,
) -> ThankYouDraft | None:
    """Draft a thank-you note when an interview/offer milestone was recorded."""
    record = tracker.find(company, role)
    if record is None or not record.is_positive:
        return None
    return ThankYouDraft(
        company=company,
        role=role,
        subject=f"Thank you — {role} at {company}",
        body=(
            f"Thank you for the opportunity to speak about the {role} role at "
            f"{company}. I appreciated learning more about the team and the work. "
            "I remain very interested in moving forward and am happy to provide "
            "anything further that would help."
        ),
    )


# ── calibration ───────────────────────────────────────────────────────────────


def calibrate(
    tracker: ApplicationTracker,
    *,
    min_resolved: int = 5,
    today: date | None = None,
) -> CalibrationResult:
    """Suggest fit-framework weight rebalancing from resolved applications.

    Reads every archive's ``evaluation.md`` + tracker status. Applications that
    reached interview/offer are "positive"; rejection/silence/withdrawn are
    "negative". Returns suggestions (never writes skill files) when enough
    resolved evaluations exist, else a skip message.
    """
    del today  # reserved for future time-windowed calibration
    samples: list[_Sample] = []
    for record in tracker.read_records():
        if not record.is_resolved:
            continue
        evaluation = load_evaluation_from_yaml(
            tracker.layout(record.company, record.role).evaluation_md
        )
        if evaluation is None or not evaluation.dimensions:
            continue
        scores = {d.name: d.score for d in evaluation.dimensions}
        samples.append(_Sample(scores=scores, positive=record.is_positive))

    n_resolved = len(samples)
    n_positive = sum(1 for s in samples if s.positive)
    if n_resolved < min_resolved:
        return CalibrationResult(
            n_resolved=n_resolved,
            n_positive=n_positive,
            message=(
                f"Not enough resolved applications yet: {n_resolved}/{min_resolved} "
                "with archived evaluations. Keep recording outcomes with /outcome."
            ),
        )
    if n_positive == 0 or n_positive == n_resolved:
        return CalibrationResult(
            n_resolved=n_resolved,
            n_positive=n_positive,
            message="No contrast between positive and negative outcomes to calibrate against.",
        )

    suggestions = suggest_weight_changes(samples, dict(DIMENSION_WEIGHTS))
    message = (
        "Suggestions only — apply them in skills/job_evaluation.md yourself. "
        "This command never edits skill files."
    )
    return CalibrationResult(
        n_resolved=n_resolved,
        n_positive=n_positive,
        suggestions=suggestions,
        message=message,
    )


def suggest_weight_changes(
    samples: list[_Sample],
    current_weights: dict[str, float],
) -> list[WeightSuggestion]:
    """Rebalance dimension weights so dimensions that predicted interviews matter more.

    For each dimension compute the mean score among positive vs negative
    samples. The proposed weight is the current weight scaled by the ratio of
    means, then normalized so weights sum to 1. Pure function — testable and
    deterministic; it never mutates anything.
    """
    positive = [s for s in samples if s.positive]
    negative = [s for s in samples if not s.positive]
    if not positive or not negative:
        return []

    suggestions: list[WeightSuggestion] = []
    scaled: dict[str, float] = {}
    for name, weight in current_weights.items():
        pos_mean = _mean(_scores(positive, name))
        neg_mean = _mean(_scores(negative, name))
        if pos_mean <= 0 or neg_mean <= 0:
            scaled[name] = weight
            continue
        scaled[name] = weight * (pos_mean / neg_mean)

    total = sum(scaled.values()) or 1.0
    for name, weight in current_weights.items():
        suggested = round(scaled[name] / total, 4)
        if abs(suggested - weight) > 0.005:
            pos_mean = _mean(_scores(positive, name))
            neg_mean = _mean(_scores(negative, name))
            rationale = (
                f"interviews averaged {pos_mean:.0f} vs {neg_mean:.0f} for non-interviews "
                f"({name.replace('_', ' ')}), so weight moves from "
                f"{weight * 100:.0f}% to {suggested * 100:.0f}%"
            )
            suggestions.append(
                WeightSuggestion(
                    dimension=name,
                    current_weight=round(weight, 4),
                    suggested_weight=suggested,
                    rationale=rationale,
                )
            )
    return suggestions


class _Sample:
    __slots__ = ("scores", "positive")

    def __init__(self, scores: dict[str, float], positive: bool) -> None:
        self.scores = scores
        self.positive = positive


class _Claim:
    __slots__ = ("text", "keywords")

    def __init__(self, text: str, keywords: list[str]) -> None:
        self.text = text
        self.keywords = keywords


def _scores(samples: list[_Sample], name: str) -> list[float]:
    return [s.scores.get(name, 0.0) for s in samples]


def _mean(values: list[float]) -> float:
    if not values:
        return 0.0
    return sum(values) / len(values)


def _jd_keywords(path: Path) -> list[str]:
    """Deterministic keyword extraction from the archived job posting."""
    if not path.exists():
        return []
    try:
        text = path.read_text(encoding="utf-8").lower()
    except OSError:
        return []
    tokens = re.findall(r"[a-z][a-z0-9+#.-]{2,}", text)
    counts: dict[str, int] = {}
    for token in tokens:
        if token in _STOPWORDS or len(token) < 3:
            continue
        counts[token] = counts.get(token, 0) + 1
    # Most frequent tokens are usually stopword-adjacent noise; prefer tokens
    # that also appear in the CV so claims stay grounded in submitted content.
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return [token for token, _ in ranked[:30]]


def _grounded_claims(cv_text: str, keywords: list[str]) -> list[_Claim]:
    """Pull the CV lines that best match the JD keywords, in match order.

    Returns an empty list when the CV text has no keyword overlap, in which
    case the follow-up falls back to a generic (still grounded) closing.
    """
    if not cv_text:
        return []
    keyword_set = set(keywords)
    scored: list[tuple[int, str, list[str]]] = []
    for raw_line in cv_text.splitlines():
        line = " ".join(raw_line.strip().split())
        if len(line) < 12:
            continue
        hits = [k for k in keyword_set if k in line.lower()]
        if not hits:
            continue
        scored.append((len(hits), line, hits[:4]))
    scored.sort(key=lambda item: (-item[0], item[1].lower()))
    return [_Claim(text=line, keywords=hits) for _, line, hits in scored[:2]]
