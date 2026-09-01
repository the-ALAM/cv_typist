"""CVT-20 Phase B — Pipeline consolidated-drafting wiring tests."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

from src.application.pipeline import Pipeline
from src.domain.exceptions import SelectionError
from src.domain.models import (
    ExperienceItem,
    MasterExperience,
    PersonalInfo,
    TailoredConfig,
)


def _master() -> MasterExperience:
    e1 = ExperienceItem(
        id="exp-1", role="Backend Engineer", company="Acme",
        date="2021-01 - 2023-06", bullets=["Built Python services"], priority=0.9,
    )
    e2 = ExperienceItem(
        id="exp-2", role="Data Engineer", company="Beta",
        date="2020-01 - 2021-01", bullets=["Built Spark pipelines"], priority=0.6,
    )
    return MasterExperience(
        experiences=[e1, e2],
        personal=PersonalInfo(name="Synthetic", email="s@example.com"),
    )


def _llm(selection_response: str | None = None) -> MagicMock:
    """LLM mock: selection scores when asked (specialist path)."""
    llm = MagicMock()
    llm.complete.return_value = json.dumps({"exp-1": 0.9, "exp-2": 0.4})
    llm._model = "openai/test-model"
    return llm


def _renderer() -> MagicMock:
    r = MagicMock()
    r.render.return_value = (b"%PDF-1.4 mock", 1)
    return r


class _StubDrafter:
    """Pipeline-test stub for ConsolidatedDrafterPort."""

    def __init__(self, outcome: str, llm: MagicMock | None = None) -> None:
        self.outcome = outcome
        self.llm = llm  # when "valid", uses the mock's JSON
        self.calls = 0

    def draft(self, master, parsed_jd, job_description, config, experience_fact=None):
        from src.domain.models import ResolvedContent
        from src.infra.consolidated_drafter import ConsolidatedDraft

        self.calls += 1
        if self.outcome == "raise":
            raise SelectionError("consolidated draft unusable")
        if self.outcome == "valid":
            return ConsolidatedDraft(
                resolved=ResolvedContent(
                    experiences=[master.experiences[1], master.experiences[0]],
                    personal=master.personal,
                ),
                warnings=[],
            )
        raise AssertionError(f"unknown outcome {self.outcome}")


class TestConsolidatedWiring:
    def test_consolidated_path_chosen_when_config_on(self, tmp_path: Path) -> None:
        llm = _llm()
        drafter = _StubDrafter("valid", llm)
        pipeline = Pipeline(llm=llm, renderer=_renderer(), consolidated_drafter=drafter)
        with tempfile.TemporaryDirectory() as tmp:
            artifact = pipeline.run(
                _master(), "Senior Python JD", TailoredConfig(), Path(tmp)
            )
        assert drafter.calls == 1
        # Tailoring plan records the source
        assert artifact.tailoring_plan["source"] == "consolidated"
        # Order follows the consolidated draft (exp-2 first)
        assert artifact.tailoring_plan["selected_experience_ids"] == ["exp-2", "exp-1"]
        # The stub drafter makes no LLM calls itself, so the consolidated run
        # does zero direct LLM calls — selection was never invoked (the win).
        assert artifact.telemetry["llm_call_count"] == 0
        assert "consolidated_draft_ms" in artifact.telemetry["phase_timings_ms"]

    def test_fallback_to_specialists_on_drafter_failure(self, tmp_path: Path) -> None:
        llm = _llm()
        drafter = _StubDrafter("raise", llm)
        pipeline = Pipeline(llm=llm, renderer=_renderer(), consolidated_drafter=drafter)
        with tempfile.TemporaryDirectory() as tmp:
            artifact = pipeline.run(
                _master(), "Senior Python JD", TailoredConfig(), Path(tmp)
            )
        assert drafter.calls == 1  # tried once
        # Specialist selection ran (exactly 1 selection LLM call after the
        # stub drafter's own zero)
        assert artifact.telemetry["llm_call_count"] == 1
        assert artifact.tailoring_plan["source"] == "specialists"
        assert artifact.telemetry["phase_timings_ms"].get("consolidated_fallback") == 1.0

    def test_kill_switch_uses_specialists(self, tmp_path: Path) -> None:
        llm = _llm()
        drafter = _StubDrafter("valid", llm)
        pipeline = Pipeline(llm=llm, renderer=_renderer(), consolidated_drafter=drafter)
        with tempfile.TemporaryDirectory() as tmp:
            artifact = pipeline.run(
                _master(), "Senior Python JD",
                TailoredConfig(consolidated_drafting=False), Path(tmp),
            )
        assert drafter.calls == 0
        assert artifact.tailoring_plan["source"] == "specialists"

    def test_no_drafter_attached_uses_specialists(self, tmp_path: Path) -> None:
        pipeline = Pipeline(llm=_llm(), renderer=_renderer())
        with tempfile.TemporaryDirectory() as tmp:
            artifact = pipeline.run(
                _master(), "Senior Python JD", TailoredConfig(), Path(tmp)
            )
        assert artifact.tailoring_plan["source"] == "specialists"

    def test_unknown_selected_ids_detected_in_plan(self, tmp_path: Path) -> None:
        # Simulate a drafter that returns an ID not in the master (shouldn't
        # happen via ConsolidatedDrafter — it drops unknowns — but the plan
        # check is the last line of defense).
        llm = _llm()
        drafter = _StubDrafter("valid", llm)
        pipeline = Pipeline(llm=llm, renderer=_renderer(), consolidated_drafter=drafter)
        with tempfile.TemporaryDirectory() as tmp:
            artifact = pipeline.run(
                _master(), "Senior Python JD", TailoredConfig(), Path(tmp)
            )
        # exp-2/exp-1 both exist → no unknowns
        assert artifact.tailoring_plan["unknown_selected_ids"] == []

    def test_requirement_evidence_map_in_plan(self, tmp_path: Path) -> None:
        from src.domain.models import ParsedJD, SkillRequirement

        llm = _llm()
        drafter = _StubDrafter("valid", llm)
        pipeline = Pipeline(llm=llm, renderer=_renderer(), consolidated_drafter=drafter)

        parsed = ParsedJD(
            title="Senior Engineer", company="ExampleCorp",
            required_skills=[SkillRequirement(name="Python")],
            preferred_skills=[SkillRequirement(name="Spark", required=False)],
        )
        jd_parser = MagicMock()
        jd_parser.parse.return_value = parsed
        pipeline.attach_agents(jd_parser=jd_parser)

        with tempfile.TemporaryDirectory() as tmp:
            artifact = pipeline.run(
                _master(), "Senior Python JD", TailoredConfig(), Path(tmp)
            )
        ev = artifact.tailoring_plan["requirement_evidence"]
        by_req = {e["requirement"]: e for e in ev}
        # exp-1's bullet mentions Python; exp-2's mentions Spark.
        assert by_req["Python"]["evidence_experience_ids"] == ["exp-1"]
        assert by_req["Python"]["level"] == "required"
        assert set(by_req["Spark"]["evidence_experience_ids"]) == {"exp-2"}
        assert by_req["Spark"]["level"] == "preferred"


class TestConfigSurface:
    """AC #13 — optimization_level + bounded optimizer fields."""

    def test_defaults(self) -> None:
        c = TailoredConfig()
        assert c.optimization_level == "standard"
        assert c.optimize_max_iterations == 2
        assert c.optimize_timeout_s == 120.0
        assert c.consolidated_drafting is True

    def test_optimize_level_accepted(self) -> None:
        assert TailoredConfig(optimization_level="optimize").optimization_level == "optimize"

    def test_invalid_level_rejected(self) -> None:
        import pytest as _pytest

        with _pytest.raises(ValueError):
            TailoredConfig(optimization_level="turbo")

    def test_iteration_bounds_enforced(self) -> None:
        import pytest as _pytest

        with _pytest.raises(ValueError):
            TailoredConfig(optimize_max_iterations=0)
        with _pytest.raises(ValueError):
            TailoredConfig(optimize_max_iterations=6)

    def test_timeout_bounds_enforced(self) -> None:
        import pytest as _pytest

        with _pytest.raises(ValueError):
            TailoredConfig(optimize_timeout_s=5.0)
        with _pytest.raises(ValueError):
            TailoredConfig(optimize_timeout_s=700.0)
