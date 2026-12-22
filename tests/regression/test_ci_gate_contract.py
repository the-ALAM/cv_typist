"""CVT-49 — CI contract for the required offline PDF quality gate."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.evalgate

WORKFLOW = Path(".github/workflows/ci.yml")


def _pdf_gate_steps() -> list[dict]:
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    steps: list[dict] = []
    for job in (workflow.get("jobs") or {}).values():
        for step in job.get("steps") or []:
            run = str(step.get("run") or "")
            if "tests/regression/test_golden_pdf_regression.py" in run:
                steps.append(step)
    return steps


class TestOfflinePdfGateInCI:
    def test_ci_runs_real_renderer_verifier_pdf_gate(self) -> None:
        steps = _pdf_gate_steps()
        assert steps, "CI must run tests/regression/test_golden_pdf_regression.py"
        gate = steps[0]
        run = str(gate["run"])
        assert "tests/evals" in run
        assert "-m evalgate" in run

    def test_gate_is_required_and_cannot_be_skipped(self) -> None:
        workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
        matching_jobs = [
            (name, job)
            for name, job in (workflow.get("jobs") or {}).items()
            if any(
                "tests/regression/test_golden_pdf_regression.py" in str(step.get("run") or "")
                for step in (job.get("steps") or [])
            )
        ]
        assert matching_jobs
        for name, job in matching_jobs:
            assert name == "pdf-quality-gate"
            assert job.get("if") in (None, "")
            assert not job.get("continue-on-error")
            for step in job.get("steps") or []:
                assert not step.get("continue-on-error")
                assert step.get("if") in (None, "")

    def test_ci_runs_offline_e2e_suite(self) -> None:
        workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
        e2e_jobs = [
            (name, job)
            for name, job in (workflow.get("jobs") or {}).items()
            if any("pytest tests/e2e" in str(step.get("run") or "") for step in (job.get("steps") or []))
        ]
        assert e2e_jobs, "CI must run tests/e2e"
        for name, job in e2e_jobs:
            assert name == "e2e"
            assert not job.get("continue-on-error")
            for step in job.get("steps") or []:
                assert step.get("if") in (None, "")
                assert not str(step.get("uses") or "").startswith("actions/setup-uv")

    def test_gate_requires_no_live_provider_or_real_profile(self) -> None:
        workflow_text = WORKFLOW.read_text(encoding="utf-8")
        # The required gate job must not depend on live provider secrets or the
        # private candidate profile.
        for forbidden in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "data/master.yaml"):
            assert forbidden not in workflow_text

    def test_broken_pdf_assertion_fails_pytest_gate(self, tmp_path: Path) -> None:
        """A deliberately broken PDF expectation exits non-zero (CI gate fails)."""
        broken = tmp_path / "test_deliberately_broken_pdf_gate.py"
        broken.write_text(
            "def test_broken_pdf_contract():\n"
            "    assert 'missing required pdf text' in 'actual PDF text'\n",
            encoding="utf-8",
        )
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                str(broken),
                "-q",
                "-o",
                "addopts=",
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert proc.returncode != 0
        assert "missing required pdf text" in proc.stdout
