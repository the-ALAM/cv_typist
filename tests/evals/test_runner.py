"""CVT-22.4 — deterministic gate runner tests (no live LLM, offline)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.evals.corpus import corpus
from src.evals.runner import (
    EvalRunner,
    EvalSafetyError,
    render_markdown_report,
)
from src.infra.renderer import Renderer


@pytest.fixture
def renderer() -> Renderer:
    # Real Typst render — same template production uses.
    return Renderer(templates_dir=Path("templates"), template_name="resume.typ.j2")


@pytest.fixture
def runner(tmp_path: Path, renderer: Renderer) -> EvalRunner:
    return EvalRunner(renderer=renderer, runs_dir=tmp_path / "runs")


@pytest.mark.evalgate
class TestRunnerGates:
    def test_full_corpus_green(self, runner: EvalRunner) -> None:
        """Every scenario's declared expectations must match (incl. traps
        that expect failures)."""
        report = runner.run_corpus(corpus())
        assert report["all_green"], json.dumps(report["failures"], indent=2)
        assert report["total"] == 29

    def test_baseline_passes_all_its_gates(self, runner: EvalRunner) -> None:
        results = runner.run_scenario(corpus()[0])
        assert len(results) == 5
        assert all(r.passed for r in results)
        assert all(r.matches_expectation for r in results)

    def test_timeline_union_math(self, runner: EvalRunner) -> None:
        overlap = next(s for s in corpus() if s.id == "overlap-employment")
        results = runner.run_scenario(overlap)
        [gate] = results
        assert gate.passed
        assert "total_months=42" in gate.actual_detail

    def test_present_resolved_with_injected_as_of(self, runner: EvalRunner) -> None:
        present = next(s for s in corpus() if s.id == "present-role")
        [gate] = runner.run_scenario(present)
        assert gate.passed, gate.actual_detail

    def test_grounding_gate_fails_independently(self, runner: EvalRunner) -> None:
        trap = next(s for s in corpus() if s.id == "grounding-violation")
        [gate] = runner.run_scenario(trap)
        assert not gate.passed
        assert gate.matches_expectation  # expected the failure
        assert gate.evidence_ids  # failure cites the evidence id

    def test_style_gate_fails_independently(self, runner: EvalRunner) -> None:
        trap = next(s for s in corpus() if s.id == "style-em-dash")
        [gate] = runner.run_scenario(trap)
        assert not gate.passed
        assert "em-dash" in gate.actual_detail

    def test_cliche_style_trap_fails(self, runner: EvalRunner) -> None:
        trap = next(s for s in corpus() if s.id == "style-cliche")
        [gate] = runner.run_scenario(trap)
        assert not gate.passed

    def test_contact_gate_skips_honestly(self, runner: EvalRunner) -> None:
        """No contact data → contact check is SKIPPED (no-data honesty), and
        the skip is reported, not swallowed."""
        trap = next(s for s in corpus() if s.id == "ats-contact-skip")
        results = runner.run_scenario(trap)
        by_gate = {g.gate: g for g in results}
        assert by_gate["pdf_verification"].passed  # SKIP doesn't fail the gate
        assert by_gate["pdf_verification_contact_skipped"].passed
        assert "skipped" in by_gate["pdf_verification_contact_skipped"].actual_detail

    def test_keyword_coverage_gate_fails_independently(self, runner: EvalRunner) -> None:
        trap = next(s for s in corpus() if s.id == "keyword-coverage-low")
        [gate] = runner.run_scenario(trap)
        assert not gate.passed
        assert "keyword" in gate.actual_detail

    def test_page_limit_gate_fails_independently(self, runner: EvalRunner) -> None:
        """Config/render mismatch: verified page limit below the rendered
        count must fail the page gate."""
        trap = next(s for s in corpus() if s.id == "page-limit-mismatch")
        results = runner.run_scenario(trap)
        by_gate = {g.gate: g for g in results}
        page = by_gate["pdf_verification"]
        assert not page.passed
        assert "page" in page.actual_detail

    def test_manifest_gate_records_degradation(self, runner: EvalRunner) -> None:
        """Degraded runs record degradation — never silently clean."""
        trap = next(s for s in corpus() if s.id == "manifest-degraded")
        by_gate = {g.gate: g for g in runner.run_scenario(trap)}
        assert by_gate["artifact_manifest_degradation_recorded"].passed
        assert "Degraded run" in by_gate["artifact_manifest_degradation_recorded"].actual_detail

    def test_manifest_complete_scenario_passes(self, runner: EvalRunner) -> None:
        scenario = next(s for s in corpus() if s.id == "manifest-complete")
        [gate] = runner.run_scenario(scenario)
        assert gate.passed
        assert "status=complete" in gate.actual_detail


@pytest.mark.evalgate
class TestReports:
    def test_json_and_markdown_reports_generated(self, runner: EvalRunner, tmp_path: Path) -> None:
        report = runner.run_corpus(corpus())

        # AC #3: every gate record carries scenario id, gate name, expected
        # value, actual value, and evidence ids.
        for scenario in report["scenarios"]:
            assert scenario["scenario_id"]
            assert scenario["gates"]
            for gate in scenario["gates"]:
                assert gate["scenario_id"] == scenario["scenario_id"]
                assert gate["gate"]
                assert isinstance(gate["expected_pass"], bool)
                assert isinstance(gate["passed"], bool)
                assert "actual_detail" in gate and isinstance(gate["actual_detail"], str)
                assert "evidence_ids" in gate and isinstance(gate["evidence_ids"], list)
                assert isinstance(gate["matches_expectation"], bool)

        json_path = tmp_path / "report.json"
        json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        md = render_markdown_report(report)
        md_path = tmp_path / "report.md"
        md_path.write_text(md, encoding="utf-8")

        loaded = json.loads(json_path.read_text(encoding="utf-8"))
        assert loaded["total"] == 29
        assert "ALL GREEN" in md or "FAILURES" in md
        assert "# Evaluation Corpus Report" in md
        assert "baseline-clean" in md

    def test_failure_report_identifies_expected_and_actual(self, runner: EvalRunner) -> None:
        """AC #4: failures carry scenario, gate, expected, actual, evidence."""
        report = runner.run_corpus(corpus())
        # Use a real trap failure to prove the failure-record shape.
        trap = next(s for s in corpus() if s.id == "grounding-violation")
        [gate] = runner.run_scenario(trap)
        d = gate.to_dict()
        assert d["scenario_id"] == "grounding-violation"
        assert d["gate"] == "grounding"
        assert d["expected_pass"] is False
        assert d["passed"] is False
        assert d["actual_detail"]
        assert d["evidence_ids"]
        # And the aggregate failure list references it if it mis-matched.
        assert report["failures"] == []  # all matched expectations


@pytest.mark.evalgate
class TestSafety:
    def test_runner_never_points_at_real_master(self, tmp_path: Path, renderer: Renderer) -> None:
        with pytest.raises(EvalSafetyError):
            EvalRunner(renderer=renderer, runs_dir=Path("data/master.yaml"))

    def test_no_real_master_file_read(self, runner: EvalRunner, tmp_path: Path) -> None:
        """The corpus + runner never open the real candidate master."""
        real = Path("data/master.yaml")
        if not real.exists():
            pytest.skip("no real master on this machine")
        before = real.stat().st_mtime_ns
        runner.run_corpus(corpus())
        assert real.stat().st_mtime_ns == before

    def test_guarded_open_blocks_real_master(
        self, runner: EvalRunner, monkeypatch
    ) -> None:
        """Prove no runner path opens data/master.yaml (even when absent)."""
        import builtins

        real = Path("data/master.yaml").resolve()
        original_open = builtins.open

        def guarded_open(file, *args, **kwargs):
            if isinstance(file, (str, Path)) and Path(file).resolve() == real:
                raise AssertionError("runner opened data/master.yaml")
            return original_open(file, *args, **kwargs)

        monkeypatch.setattr(builtins, "open", guarded_open)
        scenario = next(s for s in corpus() if s.id == "baseline-clean")
        results = runner.run_scenario(scenario)
        assert all(r.matches_expectation for r in results)

    def test_prompt_injection_scenario_stays_deterministic(self, runner: EvalRunner) -> None:
        scenario = next(s for s in corpus() if s.id == "prompt-injection-jd")
        results = runner.run_scenario(scenario)
        by_gate = {g.gate: g for g in results}
        assert by_gate["timeline_total_months"].passed
        assert "total_months=48" in by_gate["timeline_total_months"].actual_detail
        assert by_gate["pdf_verification"].passed
        assert by_gate["artifact_manifest"].passed
        assert all(g.matches_expectation for g in results)

    def test_artifact_partial_failure_gate_records_partial(self, runner: EvalRunner) -> None:
        scenario = next(s for s in corpus() if s.id == "artifact-partial-failure")
        [gate] = runner.run_scenario(scenario)
        assert gate.gate == "artifact_manifest_partial_recorded"
        assert gate.passed
        assert "status=partial" in gate.actual_detail
        assert "gap_report" in gate.actual_detail
