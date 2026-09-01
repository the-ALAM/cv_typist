"""Unit tests for the application tracker: archives + CSV round-trips.

No external tools required (no Typst, no LLM). A fake PDF is a bytes blob;
pypdf extraction is not exercised here (covered in tests/infra/test_outcome.py
via monkeypatch).
"""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

import pytest

from src.domain.application import (
    ApplicationRecord,
    ApplicationStatus,
    ArchiveLayout,
    OutcomeEvent,
    slugify,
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
    evaluation_to_yaml,
    load_evaluation_from_yaml,
    write_outcome_md,
)

FAKE_PDF = b"%PDF-1.4\n% fake pdf bytes for archive copying tests\n"


@pytest.fixture
def tracker(tmp_path: Path) -> ApplicationTracker:
    return ApplicationTracker(tmp_path)


def _evaluation() -> JobEvaluation:
    return JobEvaluation(
        role="Backend Engineer",
        company="Acme Corp",
        eligibility=EligibilityResult(eligible=True, checks=[]),
        dimensions=[
            DimensionScore(name="technical_skills", score=85.0, weight=0.30),
            DimensionScore(name="experience_match", score=70.0, weight=0.25),
            DimensionScore(name="behavioral_fit", score=60.0, weight=0.15),
            DimensionScore(name="career_alignment", score=80.0, weight=0.30),
        ],
        location=LocationCheck(passed=True),
        overall_score=75.0,
        verdict="Strong Fit",
    )


class TestSlugify:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("Acme Corp", "acme-corp"),
            ("Google", "google"),
            ("Deutsche Telekom AG", "deutsche-telekom-ag"),
            ("ACME!", "acme"),
            ("", "unnamed"),
            ("   ", "unnamed"),
        ],
    )
    def test_slugs(self, value: str, expected: str) -> None:
        assert slugify(value) == expected

    def test_archive_name(self) -> None:
        record = ApplicationRecord(company="Acme Corp", role="Backend Engineer")
        assert record.archive_name == "acme-corp_backend-engineer"


class TestArchiveLayout:
    def test_layout_paths(self, tracker: ApplicationTracker) -> None:
        layout = tracker.layout("Acme Corp", "Backend Engineer")
        assert layout.dir == tracker.archives_dir / "acme-corp_backend-engineer"
        assert layout.cv_pdf == layout.dir / "cv.pdf"
        assert layout.cover_letter_pdf == layout.dir / "cover_letter.pdf"
        assert layout.job_posting == layout.dir / "job_posting.txt"
        assert layout.evaluation_md == layout.dir / "evaluation.md"
        assert layout.outcome_md == layout.dir / "outcome.md"
        assert isinstance(layout, ArchiveLayout)

    def test_archive_exists(self, tracker: ApplicationTracker) -> None:
        assert not tracker.archive_exists("Acme Corp", "Backend Engineer")
        tracker.layout("Acme Corp", "Backend Engineer").dir.mkdir(parents=True)
        assert tracker.archive_exists("Acme Corp", "Backend Engineer")


class TestArchiveDocument:
    def test_copies_provided_docs(self, tracker: ApplicationTracker, tmp_path: Path) -> None:
        cv = tmp_path / "cv.pdf"
        cv.write_bytes(FAKE_PDF)
        cover = tmp_path / "cover.pdf"
        cover.write_bytes(FAKE_PDF)
        jd = tmp_path / "job.txt"
        jd.write_text("Senior Python engineer with FastAPI and PostgreSQL.", encoding="utf-8")

        layout = archive_document(
            tracker,
            company="Acme Corp",
            role="Backend Engineer",
            cv_pdf=cv,
            cover_letter_pdf=cover,
            job_posting=jd,
            evaluation=_evaluation(),
        )

        assert layout.cv_pdf.read_bytes() == FAKE_PDF
        assert layout.cover_letter_pdf.read_bytes() == FAKE_PDF
        assert "PostgreSQL" in layout.job_posting.read_text(encoding="utf-8")
        assert layout.evaluation_md.exists()

    def test_writes_evaluation_yaml_from_object(self, tracker: ApplicationTracker) -> None:
        layout = archive_document(tracker, company="Acme", role="Dev", evaluation=_evaluation())
        text = layout.evaluation_md.read_text(encoding="utf-8")
        assert "technical_skills" in text
        assert "Strong Fit" in text

    def test_evaluation_md_file_wins_over_object(
        self, tracker: ApplicationTracker, tmp_path: Path
    ) -> None:
        md = tmp_path / "eval.md"
        md.write_text("company: Override\nrole: Role\n", encoding="utf-8")
        layout = archive_document(
            tracker,
            company="Acme",
            role="Dev",
            evaluation=_evaluation(),
            evaluation_md=md,
        )
        assert "Override" in layout.evaluation_md.read_text(encoding="utf-8")

    def test_missing_docs_are_skipped(self, tracker: ApplicationTracker) -> None:
        layout = archive_document(
            tracker, company="Acme", role="Dev", cv_pdf=Path("/does/not/exist.pdf")
        )
        assert not layout.cv_pdf.exists()
        assert layout.dir.exists()


class TestTrackerCsv:
    def test_upsert_then_read(self, tracker: ApplicationTracker) -> None:
        record = ApplicationRecord(
            company="Acme Corp",
            role="Backend Engineer",
            status=ApplicationStatus.APPLIED,
            date_applied=date(2026, 7, 20),
            fit_score=82.0,
            evaluation_verdict="Strong Fit",
        )
        tracker.upsert(record)

        loaded = tracker.read_records()
        assert len(loaded) == 1
        assert loaded[0].company == "Acme Corp"
        assert loaded[0].status == ApplicationStatus.APPLIED
        assert loaded[0].fit_score == 82.0
        assert loaded[0].date_applied == date(2026, 7, 20)

    def test_upsert_replaces_same_company_role(self, tracker: ApplicationTracker) -> None:
        tracker.upsert(ApplicationRecord(company="Acme", role="Dev", status=ApplicationStatus.OPEN))
        tracker.upsert(
            ApplicationRecord(company="Acme", role="Dev", status=ApplicationStatus.INTERVIEW)
        )
        records = tracker.read_records()
        assert len(records) == 1
        assert records[0].status == ApplicationStatus.INTERVIEW

    def test_preserves_other_rows_on_upsert(self, tracker: ApplicationTracker) -> None:
        tracker.upsert(ApplicationRecord(company="Acme", role="Dev"))
        tracker.upsert(ApplicationRecord(company="Beta", role="QA"))
        assert len(tracker.read_records()) == 2

    def test_find(self, tracker: ApplicationTracker) -> None:
        assert tracker.find("Acme", "Dev") is None
        tracker.upsert(ApplicationRecord(company="Acme", role="Dev"))
        found = tracker.find("Acme", "Dev")
        assert found is not None
        assert found.role == "Dev"

    def test_csv_headers_match_spec(self, tracker: ApplicationTracker) -> None:
        tracker.upsert(ApplicationRecord(company="Acme", role="Dev"))
        with tracker.tracker_path.open("r", newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            assert reader.fieldnames == [
                "company",
                "role",
                "status",
                "date_applied",
                "fit_score",
                "evaluation_verdict",
                "outcome",
                "follow_up_date",
                "notes",
            ]

    def test_notes_with_newlines_survive_roundtrip(self, tracker: ApplicationTracker) -> None:
        tracker.upsert(
            ApplicationRecord(
                company="Acme",
                role="Dev",
                notes=[
                    "2026-07-20: outcome=applied — applied via portal",
                    "follow_up_1 2026-07-30",
                ],
            )
        )
        loaded = tracker.read_records()[0]
        assert loaded.notes == [
            "2026-07-20: outcome=applied — applied via portal",
            "follow_up_1 2026-07-30",
        ]
        assert loaded.follow_up_count() == 1

    def test_unknown_status_falls_back_to_open(self, tracker: ApplicationTracker) -> None:
        tracker.upsert(ApplicationRecord(company="Acme", role="Dev"))
        tracker.tracker_path.write_text(
            "company,role,status\nAcme,Dev,bogus-status\n", encoding="utf-8"
        )
        loaded = tracker.read_records()[0]
        assert loaded.status == ApplicationStatus.OPEN


class TestApplyOutcome:
    def test_creates_record_with_status_and_note(self, tracker: ApplicationTracker) -> None:
        record = tracker.apply_outcome(
            OutcomeEvent(
                company="Acme",
                role="Dev",
                status=ApplicationStatus.INTERVIEW,
                occurred_on=date(2026, 7, 25),
                notes="Recruiter screen booked",
            )
        )
        assert record.status == ApplicationStatus.INTERVIEW
        assert record.date_applied == date(2026, 7, 25)
        assert tracker.find("Acme", "Dev") is not None
        assert any("outcome=interview" in n for n in record.notes)

    def test_preserves_existing_status_when_applied_earlier(
        self, tracker: ApplicationTracker
    ) -> None:
        tracker.apply_outcome(
            OutcomeEvent(
                company="Acme",
                role="Dev",
                status=ApplicationStatus.APPLIED,
                occurred_on=date(2026, 7, 20),
            )
        )
        updated = tracker.apply_outcome(
            OutcomeEvent(
                company="Acme",
                role="Dev",
                status=ApplicationStatus.OFFER,
                occurred_on=date(2026, 8, 1),
            )
        )
        assert updated.status == ApplicationStatus.OFFER
        assert updated.date_applied == date(2026, 7, 20)


class TestOutcomeMd:
    def test_writes_frontmatter_and_timeline(self, tracker: ApplicationTracker) -> None:
        record = ApplicationRecord(
            company="Acme",
            role="Dev",
            status=ApplicationStatus.INTERVIEW,
            date_applied=date(2026, 7, 20),
            fit_score=82.0,
            evaluation_verdict="Strong Fit",
            notes=["2026-07-25: outcome=interview"],
        )
        path = write_outcome_md(tracker.layout("Acme", "Dev"), record)
        text = path.read_text(encoding="utf-8")
        assert text.startswith("---\n")
        assert "company: Acme" in text
        assert "status: interview" in text
        assert "fit_score: 82.0" in text
        assert "## Timeline" in text
        assert "outcome=interview" in text

    def test_frontmatter_is_valid_yaml(self, tracker: ApplicationTracker) -> None:
        import yaml

        record = ApplicationRecord(company="Acme", role="Dev")
        path = write_outcome_md(tracker.layout("Acme", "Dev"), record)
        raw = path.read_text(encoding="utf-8")
        frontmatter = raw.split("---\n")[1]
        data = yaml.safe_load(frontmatter)
        assert data["company"] == "Acme"
        assert data["status"] == "open"
        assert data["follow_up_count"] == 0


class TestEvaluationRoundTrip:
    def test_yaml_dump_load(self, tmp_path: Path) -> None:
        evaluation = _evaluation()
        text = evaluation_to_yaml(evaluation)
        path = tmp_path / "evaluation.md"
        path.write_text(text, encoding="utf-8")
        loaded = load_evaluation_from_yaml(path)
        assert loaded is not None
        assert loaded.overall_score == 75.0
        assert loaded.verdict == "Strong Fit"
        assert {d.name: d.score for d in loaded.dimensions} == {
            "technical_skills": 85.0,
            "experience_match": 70.0,
            "behavioral_fit": 60.0,
            "career_alignment": 80.0,
        }

    def test_load_missing_file_returns_none(self, tmp_path: Path) -> None:
        assert load_evaluation_from_yaml(tmp_path / "nope.md") is None
