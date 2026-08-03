"""Unit tests for src/infra/outcome.py — deterministic drafts + calibration math.

No LLM, no Typst. The archived CV extraction is mocked so tests are fast.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest

from src.domain.application import (
    ApplicationRecord,
    ApplicationStatus,
    OutcomeEvent,
)
from src.domain.evaluation import (
    DimensionScore,
    EligibilityResult,
    JobEvaluation,
    LocationCheck,
)
from src.infra.application_tracker import (
    ApplicationTracker,
    archive_document,
    write_outcome_md,
)
from src.infra.outcome import (
    _grounded_claims,
    _jd_keywords,
    calibrate,
    draft_follow_up,
    draft_thank_you,
    mark_follow_up_sent,
    record_outcome,
    suggest_weight_changes,
)


@pytest.fixture
def tracker(tmp_path: Path) -> ApplicationTracker:
    return ApplicationTracker(tmp_path)


class TestGroundedClaims:
    def test_picks_lines_matching_keywords(self) -> None:
        cv_text = (
            "Built scalable APIs with FastAPI and PostgreSQL.\n"
            "Led a team of three engineers on a Python microservices platform.\n"
            "Wrote documentation for internal tooling."
        )
        keywords = ["fastapi", "postgresql", "python", "microservices"]
        claims = _grounded_claims(cv_text, keywords)
        assert claims, "expected at least one grounded claim"
        assert "FastAPI" in claims[0].text
        assert any("fastapi" in k for k in claims[0].keywords)

    def test_returns_empty_when_no_overlap(self) -> None:
        claims = _grounded_claims("Only unrelated prose here.", ["kafka", "rust"])
        assert claims == []

    def test_short_lines_ignored(self) -> None:
        claims = _grounded_claims("FastAPI\nand PostgreSQL", ["fastapi"])
        assert claims == []

    def test_jd_keywords_are_deterministic(self, tmp_path: Path) -> None:
        jd = tmp_path / "job.txt"
        jd.write_text(
            "Senior Python engineer. Requires FastAPI, PostgreSQL, Kafka, gRPC.",
            encoding="utf-8",
        )
        first = _jd_keywords(jd)
        second = _jd_keywords(jd)
        assert first == second
        assert "fastapi" in first


class TestRecordOutcome:
    def test_sets_fit_score_from_evaluation(self, tracker: ApplicationTracker) -> None:
        evaluation = _evaluation(overall=74.0, verdict="Good Fit")
        record = record_outcome(
            tracker,
            company="Acme",
            role="Dev",
            status=ApplicationStatus.INTERVIEW,
            occurred_on=date(2026, 7, 25),
            evaluation=evaluation,
        )
        assert record.fit_score == 74.0
        assert record.evaluation_verdict == "Good Fit"

    def test_writes_archive_and_outcome_md(self, tracker: ApplicationTracker) -> None:
        record = record_outcome(
            tracker,
            company="Acme",
            role="Dev",
            status=ApplicationStatus.OFFER,
            occurred_on=date(2026, 7, 25),
            notes="Offer received by email",
            evaluation=_evaluation(overall=80.0, verdict="Strong Fit"),
        )
        layout = tracker.layout("Acme", "Dev")
        assert layout.evaluation_md.exists()
        assert layout.outcome_md.exists()
        assert "offer" in layout.outcome_md.read_text(encoding="utf-8")


class TestDraftFollowUp:
    def _seed(self, tracker: ApplicationTracker, *, days_ago: int) -> None:
        applied = date(2026, 8, 3) - timedelta(days=days_ago)
        tracker.upsert(
            ApplicationRecord(
                company="Acme",
                role="Dev",
                status=ApplicationStatus.APPLIED,
                date_applied=applied,
            )
        )
        archive_document(tracker, company="Acme", role="Dev")

    def test_returns_none_when_not_due(self, tracker: ApplicationTracker) -> None:
        self._seed(tracker, days_ago=3)
        draft = draft_follow_up(
            tracker, company="Acme", role="Dev", today=date(2026, 8, 3)
        )
        assert draft is None

    def test_draft_without_archived_cv_falls_back(self, tracker: ApplicationTracker) -> None:
        self._seed(tracker, days_ago=20)
        draft = draft_follow_up(
            tracker, company="Acme", role="Dev", today=date(2026, 8, 3)
        )
        assert draft is not None
        assert draft.attempt == 1
        assert "Acme" in draft.subject
        assert draft.grounded_claims == []

    def test_resolved_application_never_drafted(self, tracker: ApplicationTracker) -> None:
        tracker.upsert(
            ApplicationRecord(
                company="Acme",
                role="Dev",
                status=ApplicationStatus.REJECTION,
                date_applied=date(2026, 7, 1),
            )
        )
        draft = draft_follow_up(
            tracker, company="Acme", role="Dev", today=date(2026, 8, 3)
        )
        assert draft is None

    def test_max_two_follow_ups(self, tracker: ApplicationTracker) -> None:
        tracker.upsert(
            ApplicationRecord(
                company="Acme",
                role="Dev",
                status=ApplicationStatus.APPLIED,
                date_applied=date(2026, 6, 1),
                notes=["follow_up_1 2026-06-15", "follow_up_2 2026-07-01"],
            )
        )
        draft = draft_follow_up(
            tracker, company="Acme", role="Dev", today=date(2026, 8, 3)
        )
        assert draft is None

    def test_second_attempt_when_one_sent(self, tracker: ApplicationTracker) -> None:
        tracker.upsert(
            ApplicationRecord(
                company="Acme",
                role="Dev",
                status=ApplicationStatus.APPLIED,
                date_applied=date(2026, 6, 1),
                notes=["follow_up_1 2026-07-01"],
            )
        )
        draft = draft_follow_up(
            tracker, company="Acme", role="Dev", today=date(2026, 8, 3)
        )
        assert draft is not None
        assert draft.attempt == 2
        assert "Second follow-up" in draft.subject


class TestMarkFollowUpSent:
    def test_increments_marker(self, tracker: ApplicationTracker) -> None:
        tracker.upsert(
            ApplicationRecord(
                company="Acme",
                role="Dev",
                status=ApplicationStatus.APPLIED,
                date_applied=date(2026, 7, 1),
            )
        )
        mark_follow_up_sent(
            tracker, company="Acme", role="Dev", sent_on=date(2026, 8, 3)
        )
        record = tracker.find("Acme", "Dev")
        assert record is not None
        assert record.follow_up_count() == 1
        assert any("follow_up_1" in n for n in record.notes)

    def test_refuses_beyond_max(self, tracker: ApplicationTracker) -> None:
        tracker.upsert(
            ApplicationRecord(
                company="Acme",
                role="Dev",
                status=ApplicationStatus.APPLIED,
                date_applied=date(2026, 6, 1),
                notes=["follow_up_1 2026-06-15", "follow_up_2 2026-07-01"],
            )
        )
        record = mark_follow_up_sent(
            tracker, company="Acme", role="Dev", sent_on=date(2026, 8, 3)
        )
        assert record is not None
        assert record.follow_up_count() == 2


class TestDraftThankYou:
    def test_positive_only(self, tracker: ApplicationTracker) -> None:
        tracker.upsert(
            ApplicationRecord(
                company="Acme",
                role="Dev",
                status=ApplicationStatus.INTERVIEW,
            )
        )
        draft = draft_thank_you(tracker, company="Acme", role="Dev")
        assert draft is not None
        assert "Thank you" in draft.subject

        tracker.upsert(tracker.find("Acme", "Dev").model_copy(update={"status": ApplicationStatus.REJECTION}))
        assert draft_thank_you(tracker, company="Acme", role="Dev") is None


class _Sample:
    def __init__(self, scores: dict[str, float], positive: bool) -> None:
        self.scores = scores
        self.positive = positive


class TestCalibration:
    def test_insufficient_resolved(self, tracker: ApplicationTracker) -> None:
        result = calibrate(tracker, min_resolved=5)
        assert result.n_resolved == 0
        assert "Not enough resolved applications" in result.message
        assert result.suggestions == []

    def test_skips_when_no_contrast(self, tracker: ApplicationTracker) -> None:
        for name in ("A", "B", "C", "D", "E"):
            tracker.upsert(
                ApplicationRecord(
                    company=name,
                    role="Dev",
                    status=ApplicationStatus.REJECTION,
                    date_applied=date(2026, 7, 1),
                )
            )
        result = calibrate(tracker, min_resolved=5)
        assert result.n_resolved == 0  # no archived evaluations → no samples
        assert result.suggestions == []

    def test_suggest_weight_changes_shifts_predictive_dimension(self) -> None:
        samples = [
            _Sample({"technical_skills": 95, "career_alignment": 60}, positive=True),
            _Sample({"technical_skills": 90, "career_alignment": 55}, positive=True),
            _Sample({"technical_skills": 40, "career_alignment": 85}, positive=False),
            _Sample({"technical_skills": 35, "career_alignment": 80}, positive=False),
        ]
        weights = {"technical_skills": 0.30, "career_alignment": 0.30}
        suggestions = suggest_weight_changes(samples, weights)
        assert len(suggestions) == 2
        technical = next(s for s in suggestions if s.dimension == "technical_skills")
        career = next(s for s in suggestions if s.dimension == "career_alignment")
        assert technical.suggested_weight > technical.current_weight
        assert career.suggested_weight < career.current_weight
        total = sum(s.suggested_weight for s in suggestions)
        assert abs(total - 1.0) < 0.01

    def test_no_suggestions_without_contrast(self) -> None:
        samples = [
            _Sample({"technical_skills": 80}, positive=True),
            _Sample({"technical_skills": 80}, positive=False),
        ]
        assert suggest_weight_changes(samples, {"technical_skills": 1.0}) == []


def _evaluation(*, overall: float, verdict: str) -> JobEvaluation:
    return JobEvaluation(
        role="Dev",
        company="Acme",
        eligibility=EligibilityResult(eligible=True, checks=[]),
        dimensions=[
            DimensionScore(name="technical_skills", score=85.0, weight=0.30),
            DimensionScore(name="experience_match", score=70.0, weight=0.25),
            DimensionScore(name="behavioral_fit", score=60.0, weight=0.15),
            DimensionScore(name="career_alignment", score=80.0, weight=0.30),
        ],
        location=LocationCheck(passed=True),
        overall_score=overall,
        verdict=verdict,
    )
