"""Integration tests for the /outcome + /setup CLI commands (no LLM, no Typst).

Uses a fake archived CV PDF that pypdf can parse, so deterministic follow-up
claims are grounded in real extracted text.
"""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

import pytest
from typer.testing import CliRunner

from src.entrypoints.cli import app
from src.infra.application_tracker import ApplicationTracker

REPORTLAB_PDF = b"""\
%PDF-1.4
1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj
2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj
3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>endobj
4 0 obj<</Length 44>>stream
BT /F1 12 Tf 72 720 Td (Built scalable APIs with FastAPI and PostgreSQL.) Tj ET
endstream
endobj
5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj
xref
0 6
0000000000 65535 f
0000000009 00000 n
0000000052 00000 n
0000000101 00000 n
0000000223 00000 n
0000000312 00000 n
trailer<</Size 6/Root 1 0 R>>
startxref
371
%%EOF
"""


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


@pytest.fixture
def tracker(tmp_path: Path) -> ApplicationTracker:
    return ApplicationTracker(tmp_path)


def _write_cv(tmp_path: Path) -> Path:
    path = tmp_path / "cv.pdf"
    path.write_bytes(REPORTLAB_PDF)
    return path


def _write_jd(tmp_path: Path) -> Path:
    path = tmp_path / "job.txt"
    path.write_text(
        "Backend Engineer at Acme Corp. Requires FastAPI, PostgreSQL, Python.",
        encoding="utf-8",
    )
    return path


class TestOutcomeRecord:
    def test_help(self, runner: CliRunner) -> None:
        result = runner.invoke(app, ["outcome", "--help"])
        assert result.exit_code == 0
        assert "Record application results" in result.output

    def test_record_archives_and_updates_tracker(
        self, runner: CliRunner, tmp_path: Path
    ) -> None:
        cv = _write_cv(tmp_path)
        jd = _write_jd(tmp_path)
        root = tmp_path / "documents"

        result = runner.invoke(
            app,
            [
                "outcome",
                "record",
                "Acme Corp",
                "Backend Engineer",
                "interview",
                "--date-applied",
                "2026-07-20",
                "--notes",
                "Recruiter screen",
                "--cv",
                str(cv),
                "--jd",
                str(jd),
                "--root",
                str(root),
            ],
        )

        assert result.exit_code == 0, result.output
        assert "Recorded interview" in result.output

        layout = ApplicationTracker(root).layout("Acme Corp", "Backend Engineer")
        assert layout.dir.exists()
        assert layout.cv_pdf.exists()
        assert layout.job_posting.exists()
        assert layout.outcome_md.exists()

        tracker = ApplicationTracker(root)
        record = tracker.find("Acme Corp", "Backend Engineer")
        assert record is not None
        assert record.status.value == "interview"
        assert record.date_applied == date(2026, 7, 20)

    def test_invalid_status_exits_1(self, runner: CliRunner, tmp_path: Path) -> None:
        result = runner.invoke(
            app,
            [
                "outcome",
                "record",
                "Acme",
                "Dev",
                "ghosted",
                "--root",
                str(tmp_path),
            ],
        )
        assert result.exit_code == 1
        assert "status must be one of" in result.output

    def test_rejection_records_outcome(self, runner: CliRunner, tmp_path: Path) -> None:
        result = runner.invoke(
            app,
            ["outcome", "record", "Acme", "Dev", "rejection", "--root", str(tmp_path)],
        )
        assert result.exit_code == 0
        tracker = ApplicationTracker(tmp_path)
        record = tracker.find("Acme", "Dev")
        assert record is not None
        assert record.status.value == "rejection"


class TestOutcomeFollowup:
    def _seed_open_application(
        self, tmp_path: Path, *, applied_days_ago: int, notes: list[str] | None = None
    ) -> Path:
        root = tmp_path / "documents"
        tracker = ApplicationTracker(root)
        cv = _write_cv(tmp_path)
        jd = _write_jd(tmp_path)
        from src.domain.application import ApplicationRecord, ApplicationStatus
        from src.infra.application_tracker import archive_document

        archive_document(
            tracker,
            company="Acme Corp",
            role="Backend Engineer",
            cv_pdf=cv,
            job_posting=jd,
        )
        today = date(2026, 8, 3)
        applied = date.fromordinal(today.toordinal() - applied_days_ago)
        tracker.upsert(
            ApplicationRecord(
                company="Acme Corp",
                role="Backend Engineer",
                status=ApplicationStatus.APPLIED,
                date_applied=applied,
                notes=notes or [],
            )
        )
        return root

    def test_no_due_when_within_threshold(
        self, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr("src.entrypoints.cli._today", lambda: date(2026, 8, 3))
        root = self._seed_open_application(tmp_path, applied_days_ago=5)
        result = runner.invoke(
            app, ["outcome", "followup", "--root", str(root), "--days", "10"]
        )
        assert result.exit_code == 0
        assert "No applications are due" in result.output

    def test_drafts_follow_up_grounded_in_cv(self, runner: CliRunner, tmp_path: Path) -> None:
        root = self._seed_open_application(tmp_path, applied_days_ago=15)
        result = runner.invoke(
            app, ["outcome", "followup", "--root", str(root), "--days", "10"]
        )
        assert result.exit_code == 0, result.output
        assert "due for follow-up" in result.output
        assert "Backend Engineer at Acme Corp" in result.output
        assert "FastAPI" in result.output or "PostgreSQL" in result.output
        assert "Built scalable APIs" in result.output

    def test_resolved_application_not_drafted(self, runner: CliRunner, tmp_path: Path) -> None:
        root = self._seed_open_application(tmp_path, applied_days_ago=20)
        tracker = ApplicationTracker(root)
        record = tracker.find("Acme Corp", "Backend Engineer")
        from src.domain.application import ApplicationStatus

        tracker.upsert(record.model_copy(update={"status": ApplicationStatus.REJECTION}))
        result = runner.invoke(app, ["outcome", "followup", "--root", str(root)])
        assert "No applications are due" in result.output

    def test_max_two_follow_ups_enforced(self, runner: CliRunner, tmp_path: Path) -> None:
        root = self._seed_open_application(
            tmp_path,
            applied_days_ago=30,
            notes=["follow_up_1 2026-07-15", "follow_up_2 2026-07-25"],
        )
        result = runner.invoke(app, ["outcome", "followup", "--root", str(root)])
        assert "No applications are due" in result.output

    def test_send_records_follow_up_note(self, runner: CliRunner, tmp_path: Path) -> None:
        root = self._seed_open_application(tmp_path, applied_days_ago=15)
        result = runner.invoke(
            app, ["outcome", "followup", "--root", str(root), "--send"]
        )
        assert result.exit_code == 0
        record = ApplicationTracker(root).find("Acme Corp", "Backend Engineer")
        assert record is not None
        assert record.follow_up_count() == 1


class TestOutcomeThankYou:
    def _record_interview(self, tmp_path: Path, status: str = "interview") -> Path:
        root = tmp_path / "documents"
        from src.infra.application_tracker import ApplicationTracker as _Tracker

        tracker = _Tracker(root)
        from src.domain.application import ApplicationRecord, ApplicationStatus

        tracker.upsert(
            ApplicationRecord(
                company="Acme",
                role="Dev",
                status=ApplicationStatus(status),
                date_applied=date(2026, 7, 1),
            )
        )
        return root

    def test_drafts_thank_you_for_interview(self, runner: CliRunner, tmp_path: Path) -> None:
        root = self._record_interview(tmp_path)
        result = runner.invoke(app, ["outcome", "thank-you", "Acme", "Dev", "--root", str(root)])
        assert result.exit_code == 0, result.output
        assert "Thank you" in result.output
        assert "Dev at Acme" in result.output

    def test_rejects_when_no_positive_stage(self, runner: CliRunner, tmp_path: Path) -> None:
        root = self._record_interview(tmp_path, status="applied")
        result = runner.invoke(app, ["outcome", "thank-you", "Acme", "Dev", "--root", str(root)])
        assert result.exit_code == 1
        assert "No interview/offer recorded" in result.output


class TestSetupCalibration:
    def test_help(self, runner: CliRunner) -> None:
        result = runner.invoke(app, ["setup", "--help"])
        assert result.exit_code == 0

    def test_skips_with_too_few_resolved(self, runner: CliRunner, tmp_path: Path) -> None:
        root = tmp_path / "documents"
        tracker = ApplicationTracker(root)
        from src.domain.application import ApplicationRecord, ApplicationStatus

        tracker.upsert(
            ApplicationRecord(
                company="Acme",
                role="Dev",
                status=ApplicationStatus.REJECTION,
                date_applied=date(2026, 7, 1),
            )
        )
        result = runner.invoke(
            app, ["setup", "calibration", "--root", str(root), "--min-resolved", "5"]
        )
        assert result.exit_code == 0
        assert "Not enough resolved applications" in result.output

    def test_suggests_weights_after_enough_resolved(
        self, runner: CliRunner, tmp_path: Path
    ) -> None:
        root = tmp_path / "documents"
        tracker = ApplicationTracker(root)
        from src.domain.application import ApplicationRecord, ApplicationStatus
        from src.domain.evaluation import (
            DimensionScore,
            EligibilityResult,
            JobEvaluation,
            LocationCheck,
        )
        from src.infra.application_tracker import archive_document

        def _seed(company: str, status: str, technical: float, career: float) -> None:
            evaluation = JobEvaluation(
                role="Dev",
                company=company,
                eligibility=EligibilityResult(eligible=True, checks=[]),
                dimensions=[
                    DimensionScore(name="technical_skills", score=technical, weight=0.30),
                    DimensionScore(name="experience_match", score=70.0, weight=0.25),
                    DimensionScore(name="behavioral_fit", score=60.0, weight=0.15),
                    DimensionScore(name="career_alignment", score=career, weight=0.30),
                ],
                location=LocationCheck(passed=True),
                overall_score=75.0,
                verdict="Strong Fit",
            )
            archive_document(tracker, company=company, role="Dev", evaluation=evaluation)
            tracker.upsert(
                ApplicationRecord(
                    company=company,
                    role="Dev",
                    status=ApplicationStatus(status),
                    date_applied=date(2026, 7, 1),
                )
            )

        _seed("Pos1", "interview", technical=95, career=90)
        _seed("Pos2", "offer", technical=90, career=85)
        _seed("Pos3", "interview", technical=88, career=80)
        _seed("Neg1", "rejection", technical=40, career=55)
        _seed("Neg2", "rejection", technical=35, career=50)
        _seed("Neg3", "silence", technical=45, career=60)

        result = runner.invoke(
            app, ["setup", "calibration", "--root", str(root), "--min-resolved", "5"]
        )
        assert result.exit_code == 0, result.output
        assert "Suggested weight rebalance" in result.output
        assert "technical skills" in result.output
        assert "→" in result.output
        assert "never edits skill files" in result.output


class TestTrackerCsvColumns:
    def test_tracker_csv_has_spec_columns(self, runner: CliRunner, tmp_path: Path) -> None:
        root = tmp_path / "documents"
        runner.invoke(app, ["outcome", "record", "Acme", "Dev", "silence", "--root", str(root)])
        csv_path = root / "job_search_tracker.csv"
        assert csv_path.exists()
        with csv_path.open("r", newline="", encoding="utf-8") as fh:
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
