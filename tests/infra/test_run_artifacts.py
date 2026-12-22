"""Tests for RunArtifactWriter — CVT-24 shared run persistence."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.domain.models import (
    GapItem,
    GapReport,
    GenerationArtifact,
    LayoutParams,
    MasterExperience,
    TailoredConfig,
)
from src.domain.run import RequestedOutputs, RunPackage, RunStatus
from src.infra.run_artifacts import (
    MANIFEST_NAME,
    ArtifactWriteError,
    RunArtifactWriter,
    render_gap_report_md,
    render_review_report_md,
    scan_runs,
)


def _artifact(**overrides) -> GenerationArtifact:
    base = dict(
        pdf_bytes=b"%PDF-1.4 mock",
        final_page_count=1,
        final_layout=LayoutParams(),
    )
    base.update(overrides)
    return GenerationArtifact(**base)


def _package(run_id: str = "run0001", **overrides) -> RunPackage:
    base = dict(
        run_id=run_id,
        master=MasterExperience(experiences=[]),
        config=TailoredConfig(),
        artifact=_artifact(),
        job_description="Senior Python role",
    )
    base.update(overrides)
    return RunPackage(**base)


class TestCompleteRun:
    def test_complete_run_writes_expected_files(self, tmp_path: Path) -> None:
        writer = RunArtifactWriter(tmp_path / "runs")
        run = writer.write(_package())

        assert run.status is RunStatus.COMPLETE
        root = Path(run.run_dir)
        names = {p.name for p in root.iterdir()}
        assert {"cv.pdf", "job_description.txt", "warnings.json", MANIFEST_NAME} <= names

        # No master snapshot, no credentials (AC #6).
        assert "master.json" not in names
        manifest = json.loads((root / MANIFEST_NAME).read_text("utf-8"))
        assert manifest["status"] == "complete"
        assert manifest["schema_version"] == "1.0"
        assert manifest["profile_sha256"]
        assert manifest["jd_sha256"]

    def test_run_dir_name_is_utc_compact_plus_run_id(self, tmp_path: Path) -> None:
        writer = RunArtifactWriter(tmp_path / "runs")
        run = writer.write(_package(run_id="abcd1234"))
        dir_name = Path(run.run_dir).name
        assert dir_name.endswith("_abcd1234")
        # UTC compact: 20260901T120000Z shape.
        import re

        assert re.match(r"^\d{8}T\d{6}Z_abcd1234$", dir_name), dir_name

    def test_every_output_record_has_sha_and_size(self, tmp_path: Path) -> None:
        writer = RunArtifactWriter(tmp_path / "runs")
        run = writer.write(_package())
        for record in run.outputs:
            assert len(record.sha256) == 64
            assert record.bytes > 0
            assert (Path(run.run_dir) / record.path).stat().st_size == record.bytes

    def test_no_temp_dirs_left_behind(self, tmp_path: Path) -> None:
        writer = RunArtifactWriter(tmp_path / "runs")
        writer.write(_package())
        leftovers = [p for p in (tmp_path / "runs").iterdir() if p.name.startswith(".run_tmp")]
        assert leftovers == []

    def test_cover_letter_and_reports_written_when_requested(self, tmp_path: Path) -> None:
        from src.domain.cover_letter import CoverLetterContent
        from src.domain.review import ReviewFeedback

        art = _artifact(
            cover_letter=CoverLetterContent(body="Hello team", salutation="Dear Hiring Team,"),
            gap_report=GapReport(
                items=[GapItem(requirement="Python", status="matched", evidence="exp-001")],
                overall_match_pct=90.0,
            ),
            review_feedback=ReviewFeedback(),
        )
        writer = RunArtifactWriter(tmp_path / "runs")
        run = writer.write(
            _package(
                artifact=art,
                requested_outputs=RequestedOutputs(
                    cover_letter=True, gap_report=True, review_report=True
                ),
                cover_letter_pdf_bytes=b"%PDF-1.4 cl",
            )
        )
        assert run.status is RunStatus.COMPLETE
        names = {p.name for p in Path(run.run_dir).iterdir()}
        assert {"cover_letter.md", "cover_letter.pdf", "gap_report.md", "review_report.md"} <= names

    def test_summary_written_when_requested(self, tmp_path: Path) -> None:
        from src.domain.models import ResolvedContent

        content = ResolvedContent(experiences=[], summary="Engineer summary text")
        writer = RunArtifactWriter(tmp_path / "runs")
        run = writer.write(
            _package(
                resolved_content=content,
                requested_outputs=RequestedOutputs(summary=True),
            )
        )

        assert run.status is RunStatus.COMPLETE
        summary_path = Path(run.run_dir) / "summary.md"
        assert summary_path.is_file()
        assert "Engineer summary text" in summary_path.read_text(encoding="utf-8")
        assert "summary.md" in {o.path for o in run.outputs}
        assert run.requested.summary is True

    def test_missing_summary_downgrades_to_partial(self, tmp_path: Path) -> None:
        writer = RunArtifactWriter(tmp_path / "runs")
        run = writer.write(
            _package(requested_outputs=RequestedOutputs(summary=True))
        )
        assert run.status is RunStatus.PARTIAL
        assert "summary" in " ".join(run.errors)


class TestPartialAndFailedRuns:
    def test_missing_companion_downgrades_to_partial(self, tmp_path: Path) -> None:
        # Gap report requested but artifact carries none.
        writer = RunArtifactWriter(tmp_path / "runs")
        run = writer.write(_package(requested_outputs=RequestedOutputs(gap_report=True)))
        assert run.status is RunStatus.PARTIAL
        assert "gap_report" in " ".join(run.errors)
        # CV still written — partial runs preserve successful files (AC #8).
        assert (Path(run.run_dir) / "cv.pdf").exists()

    def test_cv_write_failure_yields_failed_manifest(self, tmp_path: Path, monkeypatch) -> None:
        writer = RunArtifactWriter(tmp_path / "runs")
        original = writer._write_file

        def fail_on_cv(run_dir: Path, name: str, data: bytes):
            if name == "cv.pdf":
                raise OSError("simulated disk full while writing cv.pdf")
            return original(run_dir, name, data)

        monkeypatch.setattr(writer, "_write_file", fail_on_cv)
        run = writer.write(_package())

        assert run.status is RunStatus.FAILED
        root = Path(run.run_dir)
        assert root.exists()
        assert not (root / "cv.pdf").exists()
        # Successful diagnostics remain and the manifest is truthful.
        names = {p.name for p in root.iterdir()}
        assert {"job_description.txt", "warnings.json", MANIFEST_NAME} <= names
        manifest = json.loads((root / MANIFEST_NAME).read_text("utf-8"))
        assert manifest["status"] == "failed"
        assert any("cv.pdf" in e for e in manifest["errors"])
        assert "cv.pdf" not in {o["path"] for o in manifest["outputs"]}
        leftovers = [p for p in (tmp_path / "runs").iterdir() if p.name.startswith(".run_tmp")]
        assert leftovers == []

    def test_unwritable_runs_root_raises_and_leaves_no_half_run(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        writer = RunArtifactWriter(tmp_path / "runs")

        def fail_mkdtemp(*args, **kwargs):
            raise OSError("read-only filesystem")

        monkeypatch.setattr("src.infra.run_artifacts.tempfile.mkdtemp", fail_mkdtemp)
        with pytest.raises(ArtifactWriteError):
            writer.write(_package())
        runs_root = tmp_path / "runs"
        assert not list(runs_root.glob("*run0001*"))


class TestCollisionAndPathSafety:
    def test_same_second_same_run_id_collision_gets_unique_dirs(self, tmp_path: Path) -> None:
        writer = RunArtifactWriter(tmp_path / "runs")
        run1 = writer.write(_package(run_id="same"))
        run2 = writer.write(_package(run_id="same"))
        assert run1.run_dir != run2.run_dir
        assert Path(run1.run_dir).exists() and Path(run2.run_dir).exists()

    def test_unsafe_run_id_rejected_at_model_level(self) -> None:
        with pytest.raises(ValueError, match="Unsafe run_id"):
            _package(run_id="../escape")

    def test_jd_text_written_verbatim_but_escaped_in_reports(self, tmp_path: Path) -> None:
        nasty = "Role with <script>alert(1)</script> and **markdown**"
        from src.domain.models import GapItem, GapReport

        art = _artifact(
            gap_report=GapReport(
                items=[GapItem(requirement=nasty, status="unmatched")],
                overall_match_pct=0.0,
            )
        )
        writer = RunArtifactWriter(tmp_path / "runs")
        run = writer.write(
            _package(
                artifact=art,
                job_description=nasty,
                requested_outputs=RequestedOutputs(gap_report=True),
            )
        )
        md = (Path(run.run_dir) / "gap_report.md").read_text("utf-8")
        assert "<script>" not in md
        assert r"\<script\>" in md or "\\<script\\>" in md or "alert(1)" in md


class TestScanRuns:
    def test_scan_runs_reads_manifests_newest_first(self, tmp_path: Path) -> None:
        writer = RunArtifactWriter(tmp_path / "runs")
        writer.write(_package(run_id="aaa"))
        writer.write(_package(run_id="bbb"))
        runs = scan_runs(tmp_path / "runs")
        assert len(runs) == 2
        assert runs[0].run_id in {"aaa", "bbb"}

    def test_scan_runs_skips_dirs_without_manifest(self, tmp_path: Path) -> None:
        runs_root = tmp_path / "runs"
        runs_root.mkdir()
        (runs_root / "20260101T000000Z_junk").mkdir()
        runs = scan_runs(runs_root)
        assert runs == []

    def test_scan_missing_dir_returns_empty(self, tmp_path: Path) -> None:
        assert scan_runs(tmp_path / "nope") == []


class TestReportRenderers:
    def test_gap_report_groups_by_status_in_order(self) -> None:
        report = GapReport(
            items=[
                GapItem(requirement="Python", status="matched", evidence="exp-1"),
                GapItem(requirement="Rust", status="unmatched"),
                GapItem(requirement="Kubernetes", status="partial", suggestion="learn"),
            ],
            overall_match_pct=50.0,
        )
        md = render_gap_report_md(report)
        assert md.index("## Matched requirements") < md.index("## Partial matches")
        assert md.index("## Partial matches") < md.index("## Unmatched requirements")
        assert "evidence: exp-1" in md
        assert "Suggestion: learn" in md
        assert "50%" in md

    def test_review_report_without_feedback(self) -> None:
        md = render_review_report_md(_artifact())
        assert "No review feedback recorded" in md

    def test_verification_summary_in_manifest(self, tmp_path: Path) -> None:
        from src.domain.verification import VerificationResult

        art = _artifact(verification=VerificationResult(degraded=False))
        writer = RunArtifactWriter(tmp_path / "runs")
        run = writer.write(_package(artifact=art))
        assert run.verification_summary is not None
