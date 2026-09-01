"""CVT-20 Phase A — pipeline telemetry + entrypoint parity tests."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.application.pipeline import Pipeline
from src.domain.models import (
    ExperienceItem,
    MasterExperience,
    PersonalInfo,
    ResolvedContent,
    TailoredConfig,
)


def _llm(responses: list[str]) -> MagicMock:
    llm = MagicMock()
    llm.complete.side_effect = responses
    llm._model = "openai/test-model"
    return llm


def _master() -> MasterExperience:
    exp = ExperienceItem(
        id="exp-001",
        company="Acme",
        role="Engineer",
        date="2020-01 - 2022-01",
        bullets=["Built a thing"],
        priority=0.8,
    )
    return MasterExperience(experiences=[exp], personal=PersonalInfo(name="Test"))


def _renderer() -> MagicMock:
    renderer = MagicMock()
    renderer.render.return_value = (b"%PDF-1.4 mock", 1)
    return renderer


class TestPipelineTelemetry:
    def test_run_records_llm_call_count_and_prompt_hashes(self, tmp_path: Path) -> None:
        llm = _llm([json.dumps({"exp-001": 0.9})])
        pipeline = Pipeline(llm=llm, renderer=_renderer())
        with tempfile.TemporaryDirectory() as tmp:
            artifact = pipeline.run(
                _master(), "Senior engineer JD", TailoredConfig(), Path(tmp)
            )
        assert artifact.telemetry is not None
        assert artifact.telemetry["llm_call_count"] >= 1
        assert len(artifact.telemetry["prompt_hashes"]) == artifact.telemetry["llm_call_count"]
        # Hashes are 16-hex-char sha prefixes, never raw prompts.
        for h in artifact.telemetry["prompt_hashes"]:
            assert len(h) == 16
            int(h, 16)  # valid hex

    def test_run_records_model_identity_and_phase_timings(self, tmp_path: Path) -> None:
        llm = _llm([json.dumps({"exp-001": 0.9})])
        pipeline = Pipeline(llm=llm, renderer=_renderer())
        with tempfile.TemporaryDirectory() as tmp:
            artifact = pipeline.run(
                _master(), "Senior engineer JD", TailoredConfig(), Path(tmp)
            )
        t = artifact.telemetry
        assert t is not None
        assert t["model"] == "openai/test-model"
        assert t["provider"] == "openai"
        assert t["phase_timings_ms"]["total_ms"] >= 0
        assert "selection_ms" in t["phase_timings_ms"]
        assert "layout_ms" in t["phase_timings_ms"]

    def test_run_without_llm_calls_counts_zero(self, tmp_path: Path) -> None:
        pipeline = Pipeline(llm=_llm([]), renderer=_renderer())
        with tempfile.TemporaryDirectory() as tmp:
            artifact = pipeline.run(_master(), None, TailoredConfig(), Path(tmp))
        assert artifact.telemetry is not None
        assert artifact.telemetry["llm_call_count"] == 0

    def test_counters_reset_between_runs(self, tmp_path: Path) -> None:
        llm = _llm([json.dumps({"exp-001": 0.9}), json.dumps({"exp-001": 0.9})])
        pipeline = Pipeline(llm=llm, renderer=_renderer())
        with tempfile.TemporaryDirectory() as tmp:
            a1 = pipeline.run(_master(), "JD one", TailoredConfig(), Path(tmp))
            a2 = pipeline.run(_master(), "JD two", TailoredConfig(), Path(tmp))
        assert a1.telemetry["llm_call_count"] == 1
        assert a2.telemetry["llm_call_count"] == 1

    def test_run_carries_resolved_content_and_tailoring_plan(self, tmp_path: Path) -> None:
        llm = _llm([json.dumps({"exp-001": 0.9})])
        pipeline = Pipeline(llm=llm, renderer=_renderer())
        with tempfile.TemporaryDirectory() as tmp:
            artifact = pipeline.run(
                _master(), "Senior engineer JD", TailoredConfig(), Path(tmp)
            )
        assert artifact.resolved_content is not None
        assert [e.id for e in artifact.resolved_content.experiences] == ["exp-001"]
        assert artifact.tailoring_plan is not None
        assert artifact.tailoring_plan["selected_experience_ids"] == ["exp-001"]
        assert artifact.tailoring_plan["experience_fact_line"]

    def test_llm_restored_after_run(self, tmp_path: Path) -> None:
        # Pipeline stays reusable: the raw client must be back in place.
        llm = _llm([json.dumps({"exp-001": 0.9})])
        pipeline = Pipeline(llm=llm, renderer=_renderer())
        original = pipeline.instrumented_llm._inner
        with tempfile.TemporaryDirectory() as tmp:
            pipeline.run(_master(), "JD", TailoredConfig(), Path(tmp))
        assert pipeline.instrumented_llm._inner is original

    def test_attach_agents_rejects_unknown_slot(self) -> None:
        pipeline = Pipeline(llm=_llm([]), renderer=_renderer())
        with pytest.raises(ValueError, match="Unknown agent slot"):
            pipeline.attach_agents(nonsense=MagicMock())

    def test_attach_agents_wires_agent_calls_into_telemetry(self, tmp_path: Path) -> None:

        llm = _llm(
            [
                json.dumps({"exp-001": 0.9}),  # selection
                "SUMMARY",  # summary writer
            ]
        )
        pipeline = Pipeline(llm=llm, renderer=_renderer())

        # Build a summary agent from the instrumented LLM, attach it.
        class _StubSummaryWriter:
            def __init__(self, llm_client) -> None:
                self._llm = llm_client

            def write(
                self, content: ResolvedContent, parsed_jd=None, experience_fact_line=None
            ) -> str:
                return self._llm.complete("write summary", "context")

        pipeline.attach_agents(summary_writer=_StubSummaryWriter(pipeline.instrumented_llm))
        with tempfile.TemporaryDirectory() as tmp:
            artifact = pipeline.run(
                _master(),
                "Senior JD",
                TailoredConfig(generate_summary=True),
                Path(tmp),
            )
        assert artifact.telemetry["llm_call_count"] == 2
        assert len(artifact.telemetry["prompt_hashes"]) == 2
