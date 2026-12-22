"""Deterministic hard-gate runner (CVT-22.4).

Executes each synthetic scenario offline: derives timeline facts, renders
the CV through the real Typst template via HeuristicLoop, runs grounding /
style / PDF-ATS verification, persists a run package through the CVT-24
writer, and evaluates the scenario's declared gate expectations.

No live LLM. No network. Never reads data/master.yaml — a path guard
asserts this at runner construction.
"""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass, field
from datetime import date as _date
from pathlib import Path
from typing import Any

from ..application.candidate_facts import derive_experience_fact
from ..application.loop import HeuristicLoop
from ..domain.models import ResolvedContent, TailoredConfig
from ..domain.run import RequestedOutputs, RunPackage
from ..infra.grounding import GroundingGuard
from ..infra.run_artifacts import RunArtifactWriter
from ..infra.style_verifier import verify_style
from ..infra.verifier import PdfVerifier
from .models import EvalScenario, GateExpectation

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_REAL_MASTER = _PROJECT_ROOT / "data" / "master.yaml"


class EvalSafetyError(RuntimeError):
    """Raised if the runner would read real candidate data."""


@dataclass
class GateResult:
    scenario_id: str
    gate: str
    passed: bool
    expected_pass: bool
    expected_detail: str | None
    actual_detail: str
    evidence_ids: list[str] = field(default_factory=list)

    @property
    def matches_expectation(self) -> bool:
        return self.passed == self.expected_pass and (
            self.expected_detail is None or self.expected_detail in self.actual_detail
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "scenario_id": self.scenario_id,
            "gate": self.gate,
            "passed": self.passed,
            "expected_pass": self.expected_pass,
            "expected_detail": self.expected_detail,
            "actual_detail": self.actual_detail[:500],
            "evidence_ids": self.evidence_ids,
            "matches_expectation": self.matches_expectation,
        }


class _NoLLM:
    """Deterministic stub: always raises so GroundingGuard uses its
    regex-only fast-path (metrics/dates) — no network, no live model."""

    def complete(self, system: str, user: str) -> str:
        raise RuntimeError("evals run offline; regex entity extraction only")


class EvalRunner:
    """Runs the corpus deterministically. Construct per output dir."""

    def __init__(self, renderer, runs_dir: Path) -> None:
        # Path guard: this runner must never touch the real master profile.
        if runs_dir.resolve() == _REAL_MASTER.resolve():
            raise EvalSafetyError("runs_dir must not be the real master file")
        self._renderer = renderer
        self._runs_dir = runs_dir
        self._writer = RunArtifactWriter(runs_dir)
        # GroundingGuard gets an always-raising stub: entity extraction then
        # uses its deterministic regex fast-path only.
        self._guard = GroundingGuard(llm=_NoLLM())
        self._verifier = PdfVerifier()

    def run_corpus(self, scenarios: list[EvalScenario]) -> dict[str, Any]:
        """Run every scenario; return the aggregate JSON report."""
        results: list[dict[str, Any]] = []
        all_green = True
        for scenario in scenarios:
            gate_results = self.run_scenario(scenario)
            scenario_ok = all(g.matches_expectation for g in gate_results)
            all_green = all_green and scenario_ok
            results.append(
                {
                    "scenario_id": scenario.id,
                    "description": scenario.description,
                    "known_traps": scenario.known_traps,
                    "ok": scenario_ok,
                    "gates": [g.to_dict() for g in gate_results],
                }
            )
        failed = [
            {
                "scenario_id": r["scenario_id"],
                "gates": [g for g in r["gates"] if not g["matches_expectation"]],
            }
            for r in results
            if not r["ok"]
        ]
        return {
            "schema_version": "1.0",
            "total": len(scenarios),
            "passed": sum(1 for r in results if r["ok"]),
            "all_green": all_green,
            "scenarios": results,
            "failures": failed,
        }

    def _expected(self, scenario: EvalScenario, gate: str) -> GateExpectation:
        """The scenario's declared expectation for *gate* (default: pass)."""
        return scenario.gate(gate) or GateExpectation(gate=gate, expect_pass=True)

    def run_scenario(self, scenario: EvalScenario) -> list[GateResult]:
        """Execute one scenario; return its gate results (no network, no LLM)."""
        results: list[GateResult] = []
        as_of = _date.fromisoformat(scenario.as_of)

        # ── Content assembly: non-AI path (priority sort) ──
        master = scenario.master
        sorted_exps = sorted(master.experiences, key=lambda e: e.priority, reverse=True)
        content = ResolvedContent(
            experiences=sorted_exps,
            personal=master.personal,
            skills=master.skills,
            projects=master.projects,
            education=master.education,
        )

        # Apply known-trap mutations (deterministic, declared by the scenario).
        content = self._apply_traps(scenario, content, master)

        # ── Gate: timeline facts (deterministic) ──
        fact = derive_experience_fact(master, as_of)
        if scenario.gate("timeline_total_months"):
            exp = scenario.timeline
            actual = fact.total_months
            results.append(
                GateResult(
                    scenario.id,
                    "timeline_total_months",
                    passed=(exp is not None and actual == exp.total_months),
                    expected_pass=self._expected(scenario, "timeline_total_months").expect_pass,
                    expected_detail=None,
                    actual_detail=f"total_months={actual} expected="
                    f"{exp.total_months if exp else 'none'}",
                    evidence_ids=[e.id for e in master.experiences],
                )
            )
        if scenario.gate("timeline_warnings"):
            warned = len(fact.excluded_warnings)
            expected_warned = scenario.timeline.excluded_with_warnings if scenario.timeline else 0
            results.append(
                GateResult(
                    scenario.id,
                    "timeline_warnings",
                    passed=(warned == expected_warned),
                    expected_pass=self._expected(scenario, "timeline_warnings").expect_pass,
                    expected_detail=None,
                    actual_detail=f"warnings={warned} expected={expected_warned}",
                    evidence_ids=[w.experience_id for w in fact.excluded_warnings],
                )
            )

        # ── Render the CV through the real template ──
        config = TailoredConfig(max_pages=scenario.max_pages)
        with tempfile.TemporaryDirectory() as tmp:
            loop = HeuristicLoop(self._renderer)
            artifact = loop.run(content, config, Path(tmp))

            # ── Gate: grounding ──
            if scenario.gate("grounding"):
                failures = self._guard.verify_collecting(content, master)
                results.append(
                    GateResult(
                        scenario.id,
                        "grounding",
                        passed=not failures,
                        expected_pass=self._expected(scenario, "grounding").expect_pass,
                        expected_detail=None,
                        actual_detail="; ".join(
                            f"{f.source_experience_id}: {f.text} ({f.kind})" for f in failures
                        )
                        or "all bullets grounded",
                        evidence_ids=[f.source_experience_id or "" for f in failures],
                    )
                )

            # ── Gate: style (on the extracted PDF text) ──
            if scenario.gate("style"):
                text = self._extract_text(artifact.pdf_bytes)
                checks = verify_style(text)
                failed_checks = [c for c in checks if c.status.value == "failed"]
                detail = "; ".join(f"{c.name}: {c.details}" for c in failed_checks) or "style clean"
                results.append(
                    GateResult(
                        scenario.id,
                        "style",
                        passed=not failed_checks,
                        expected_pass=self._expected(scenario, "style").expect_pass,
                        expected_detail=None,
                        actual_detail=detail,
                        evidence_ids=[c.name for c in failed_checks],
                    )
                )

            # ── Gate: PDF/ATS verification ──
            if scenario.gate("pdf_verification") or scenario.gate(
                "pdf_verification_contact_skipped"
            ):
                jd_keywords = None
                if scenario.jd_text:
                    # Derive keywords deterministically from the JD's own
                    # required-skill mention (no LLM): split the Required
                    # line into candidate keywords.
                    jd_keywords = self._jd_keywords(scenario.jd_text)
                # Page-mismatch trap: verify against a page limit below what
                # the layout loop produced (config/render mismatch regression).
                expected_pages = scenario.max_pages
                if any("expected_pages=1" in t for t in scenario.known_traps):
                    expected_pages = 1
                verification = self._verifier.verify_pdf_output(
                    artifact.pdf_bytes,
                    expected_pages=expected_pages,
                    contact=master.personal,
                    candidate_skills=(
                        [s for skills in (master.skills or {}).values() for s in skills]
                    ),
                    jd_keywords=jd_keywords,
                )
                failed = [c for c in verification.checks if c.status.value == "failed"]
                detail = "; ".join(f"{c.name}: {c.details}" for c in failed) or "all checks passed"
                results.append(
                    GateResult(
                        scenario.id,
                        "pdf_verification",
                        passed=not failed,
                        expected_pass=self._expected(scenario, "pdf_verification").expect_pass,
                        expected_detail=None,
                        actual_detail=detail,
                        evidence_ids=[c.name for c in failed],
                    )
                )
                # Contact-skip expectation: the contact check must be SKIPPED
                # (no data), not silently failed or passed — honest no-data
                # behavior is part of the contract.
                contact_check = next((c for c in verification.checks if c.name == "contact"), None)
                if scenario.gate("pdf_verification_contact_skipped"):
                    skipped = contact_check is not None and contact_check.status.value == "skipped"
                    results.append(
                        GateResult(
                            scenario.id,
                            "pdf_verification_contact_skipped",
                            passed=skipped,
                            expected_pass=self._expected(
                                scenario, "pdf_verification_contact_skipped"
                            ).expect_pass,
                            expected_detail=None,
                            actual_detail=f"contact status={contact_check.status.value if contact_check else 'missing'}",
                            evidence_ids=["contact"],
                        )
                    )

            # ── Gate: artifact manifest (CVT-24 writer) ──
            if scenario.gate("artifact_manifest") or scenario.gate(
                "artifact_manifest_degradation_recorded"
            ):
                results.append(self._manifest_gate(scenario, content, artifact, master))
                if scenario.gate("artifact_manifest_degradation_recorded"):
                    results.append(
                        self._manifest_degradation_gate(scenario, content, artifact, master)
                    )
            if scenario.gate("artifact_manifest_partial_recorded"):
                results.append(
                    self._manifest_partial_gate(scenario, content, artifact, master)
                )

        return results

    # ── helpers ─────────────────────────────────────────────────────────

    def _apply_traps(
        self, scenario: EvalScenario, content: ResolvedContent, master: MasterExperienceLike
    ) -> ResolvedContent:
        """Deterministically apply declared known traps to the content."""
        if not scenario.known_traps:
            return content
        traps = " ".join(scenario.known_traps)
        new_exps = []
        for exp in content.experiences:
            bullets = list(exp.bullets)
            if "unsupported metric" in traps:
                bullets = [b + " achieving 99.9% uptime" for b in bullets]
            if "em-dash" in traps:
                bullets = [b + " — and then some" for b in bullets]
            if "invented date" in traps:
                bullets = [b + " since Jan 2018" for b in bullets]
            new_exps.append(exp.model_copy(update={"bullets": bullets}))
        if "unknown source id" in traps and content.experiences:
            new_exps.append(
                content.experiences[0].model_copy(
                    update={"id": "exp-999", "bullets": ["Invented unknown role"]}
                )
            )
        return content.model_copy(update={"experiences": new_exps})

    def _extract_text(self, pdf_bytes: bytes) -> str:
        """Extract the ATS text layer with the production verifier helper."""
        from ..infra.verifier import extract_text

        return extract_text(pdf_bytes)[0]

    def _jd_keywords(self, jd_text: str) -> list[tuple[str, float]]:
        """Derive keyword pairs deterministically from a Required: line.

        Takes the text between 'required' and the next sentence boundary
        (period or newline), splits on commas/semicolons.
        """
        import re

        keywords: list[tuple[str, float]] = []
        for line in jd_text.splitlines():
            if "required" not in line.lower() or ":" not in line:
                continue
            after = line.split(":", 1)[1]
            # Stop at the next sentence (period followed by space/end).
            segment = re.split(r"\.\s|\.$", after)[0]
            for token in re.split(r"[,;]", segment):
                name = token.strip()
                if name:
                    keywords.append((name, 1.0))
        return keywords

    def _manifest_gate(
        self, scenario: EvalScenario, content: ResolvedContent, artifact, master
    ) -> GateResult:
        """Persist the run and evaluate manifest completeness."""
        run = self._write_scenario_package(scenario, content, artifact, master)
        manifest_path = Path(run.run_dir) / "generation_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        passed = (
            manifest.get("status") == "complete"
            and manifest.get("schema_version") == "1.0"
            and bool(manifest.get("outputs"))
        )
        detail = (
            f"status={manifest.get('status')} schema={manifest.get('schema_version')} "
            f"outputs={len(manifest.get('outputs', []))}"
        )
        return GateResult(
            scenario.id,
            "artifact_manifest",
            passed=passed,
            expected_pass=self._expected(scenario, "artifact_manifest").expect_pass,
            expected_detail=None,
            actual_detail=detail,
            evidence_ids=[run.run_id],
        )

    def _manifest_degradation_gate(
        self, scenario: EvalScenario, content: ResolvedContent, artifact, master
    ) -> GateResult:
        """Trap gate: a degraded run must record its degradation, never be
        silently labeled complete-clean."""
        degraded = artifact.model_copy(
            update={"warnings": artifact.warnings + ["Degraded run: simulated failure"]}
        )
        run = self._write_scenario_package(scenario, content, degraded, master)
        manifest = json.loads(
            (Path(run.run_dir) / "generation_manifest.json").read_text(encoding="utf-8")
        )
        degradation = manifest.get("degradation") or []
        passed = bool(degradation) and any("Degraded run" in d for d in degradation)
        return GateResult(
            scenario.id,
            "artifact_manifest_degradation_recorded",
            passed=passed,
            expected_pass=self._expected(
                scenario, "artifact_manifest_degradation_recorded"
            ).expect_pass,
            expected_detail=None,
            actual_detail=f"degradation={degradation}",
            evidence_ids=[run.run_id],
        )

    def _manifest_partial_gate(
        self, scenario: EvalScenario, content: ResolvedContent, artifact, master
    ) -> GateResult:
        """Trap gate: a requested companion failure yields PARTIAL while cv.pdf
        is preserved and errors identify the missing artifact."""
        run = self._write_scenario_package(
            scenario,
            content,
            artifact,
            master,
            requested_outputs=RequestedOutputs(gap_report=True),
        )
        manifest = json.loads(
            (Path(run.run_dir) / "generation_manifest.json").read_text(encoding="utf-8")
        )
        errors = manifest.get("errors") or []
        outputs = manifest.get("outputs") or []
        passed = (
            manifest.get("status") == "partial"
            and any("gap_report" in str(e) for e in errors)
            and any(o.get("path") == "cv.pdf" for o in outputs)
        )
        return GateResult(
            scenario.id,
            "artifact_manifest_partial_recorded",
            passed=passed,
            expected_pass=self._expected(
                scenario, "artifact_manifest_partial_recorded"
            ).expect_pass,
            expected_detail=None,
            actual_detail=f"status={manifest.get('status')} errors={errors}",
            evidence_ids=[run.run_id],
        )

    def _write_scenario_package(
        self,
        scenario: EvalScenario,
        content: ResolvedContent,
        artifact,
        master,
        *,
        requested_outputs: RequestedOutputs | None = None,
    ):
        run_id = f"eval-{scenario.id}"[:40]
        package = RunPackage(
            run_id=run_id,
            master=master,
            config=TailoredConfig(max_pages=scenario.max_pages),
            job_description=scenario.jd_text,
            artifact=artifact,
            requested_outputs=requested_outputs or RequestedOutputs(),
            resolved_content=content,
            errors=[],
        )
        return self._writer.write(package)


# Type alias for readability only.
MasterExperienceLike = Any


def render_markdown_report(json_report: dict[str, Any]) -> str:
    """Concise Markdown summary of a corpus run (AC #5)."""
    lines = ["# Evaluation Corpus Report", ""]
    status = "ALL GREEN" if json_report["all_green"] else "FAILURES"
    lines.append(
        f"**Result: {status}** — {json_report['passed']}/{json_report['total']} scenarios OK"
    )
    lines.append("")
    for scenario in json_report["scenarios"]:
        icon = "✅" if scenario["ok"] else "❌"
        lines.append(f"- {icon} **{scenario['scenario_id']}** — {scenario['description']}")
        for gate in scenario["gates"]:
            expected = "pass" if gate["expected_pass"] else "fail"
            actual = "PASS" if gate["passed"] else "FAIL"
            mark = "✓" if gate["matches_expectation"] else "✗"
            lines.append(
                f"  - {mark} `{gate['gate']}` expected={expected} actual={actual}"
                + (f" — {gate['actual_detail']}" if not gate["matches_expectation"] else "")
            )
    lines.append("")
    return "\n".join(lines)
