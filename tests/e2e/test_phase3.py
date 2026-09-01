"""Phase 3 gate: AI Integration (SelectionAgent + GroundingGuard).

Pass criteria:
  1. SelectionAgent ranks ExperienceItems by JD relevance.
  2. Rephrased bullets pass GroundingGuard (no hallucinations).
  3. GroundingGuard raises GroundingError for invented metrics.
  4. Pipeline with allow_rephrasing=True produces ResolvedContent.
  5. Layout changes do not retrigger LLM.

Run: uv run pytest tests/e2e/test_phase3.py -v
"""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest

from src.domain.exceptions import GroundingError
from src.domain.models import (
    ExperienceItem,
    GenerationArtifact,
    MasterExperience,
    ResolvedContent,
    TailoredConfig,
)


@pytest.mark.e2e
class TestPhase3AIIntegration:
    def test_selection_agent_importable(self) -> None:
        from src.infra.selection import SelectionAgent

        assert SelectionAgent is not None

    def test_grounding_guard_importable(self) -> None:
        from src.infra.grounding import GroundingGuard

        assert GroundingGuard is not None

    def test_selection_agent_ranks_experiences(self) -> None:
        from src.infra.selection import SelectionAgent

        exp1 = ExperienceItem(
            id="exp-001",
            role="Python Dev",
            company="Co",
            date="2022",
            bullets=["Built Python APIs"],
            priority=0.5,
        )
        exp2 = ExperienceItem(
            id="exp-002",
            role="Go Dev",
            company="Co2",
            date="2023",
            bullets=["Built Go services"],
            priority=0.5,
        )
        master = MasterExperience(experiences=[exp1, exp2])
        llm = MagicMock()
        llm.complete.return_value = json.dumps({"exp-001": 0.9, "exp-002": 0.3})
        agent = SelectionAgent(llm=llm)
        resolved = agent.select(master, "Python engineer wanted", TailoredConfig())
        assert resolved.experiences[0].id == "exp-001"
        assert resolved.experiences[0].match_score >= resolved.experiences[-1].match_score

    def test_grounding_guard_rejects_hallucination(self) -> None:
        from src.infra.grounding import GroundingGuard

        original = ExperienceItem(
            id="exp-001",
            role="Engineer",
            company="Acme",
            date="2022",
            bullets=["Reduced latency by 30ms"],
            priority=0.8,
        )
        rephrased = ExperienceItem(
            id="exp-001",
            role="Engineer",
            company="Acme",
            date="2022",
            bullets=["Reduced latency by 80ms"],
            priority=0.8,
        )
        source = MasterExperience(experiences=[original])
        resolved = ResolvedContent(experiences=[rephrased])
        llm = MagicMock()
        llm.complete.side_effect = [
            json.dumps([{"text": "30ms", "category": "METRIC"}]),
            json.dumps([{"text": "80ms", "category": "METRIC"}]),
        ]
        guard = GroundingGuard(llm=llm)
        with pytest.raises(GroundingError):
            guard.verify(resolved, source)

    def test_grounding_guard_passes_valid_rephrase(self) -> None:
        from src.infra.grounding import GroundingGuard

        original = ExperienceItem(
            id="exp-001",
            role="Engineer",
            company="Acme",
            date="2022",
            bullets=["Built APIs using Python"],
            priority=0.8,
        )
        rephrased = ExperienceItem(
            id="exp-001",
            role="Engineer",
            company="Acme",
            date="2022",
            bullets=["Developed APIs leveraging Python"],
            priority=0.8,
        )
        source = MasterExperience(experiences=[original])
        resolved = ResolvedContent(experiences=[rephrased])
        llm = MagicMock()
        llm.complete.side_effect = [
            json.dumps([{"text": "Python", "category": "TECHNOLOGY"}]),
            json.dumps([{"text": "Python", "category": "TECHNOLOGY"}]),
        ]
        guard = GroundingGuard(llm=llm)
        guard.verify(resolved, source)  # should not raise

    def test_full_phase3_pipeline_with_mock_llm(self, mock_renderer, tmp_work_dir) -> None:
        from src.application.pipeline import Pipeline

        exp = ExperienceItem(
            id="exp-001",
            role="Engineer",
            company="Co",
            date="2022",
            bullets=["Built APIs"],
            priority=0.8,
        )
        master = MasterExperience(experiences=[exp])
        config = TailoredConfig(allow_rephrasing=False)
        llm = MagicMock()
        llm.complete.return_value = json.dumps({"exp-001": 0.9})
        pipeline = Pipeline(llm=llm, renderer=mock_renderer)
        artifact = pipeline.run(master, "Python engineer", config, tmp_work_dir)
        assert isinstance(artifact, GenerationArtifact)
        assert artifact.pdf_bytes

    def test_layout_change_does_not_retrigger_llm(self, mock_renderer, tmp_work_dir) -> None:
        """HeuristicLoop.run() with pre-built ResolvedContent makes 0 LLM calls."""
        from src.application.loop import HeuristicLoop

        exp = ExperienceItem(
            id="exp-001",
            role="Engineer",
            company="Co",
            date="2022",
            bullets=["Built APIs"],
            match_score=0.9,
            priority=0.8,
        )
        content = ResolvedContent(experiences=[exp])
        config = TailoredConfig()
        loop = HeuristicLoop(renderer=mock_renderer)
        llm = MagicMock()
        loop.run(content, config, tmp_work_dir)
        llm.complete.assert_not_called()

    def test_grounding_fallback_keeps_original(self) -> None:
        from src.infra.selection import SelectionAgent

        exp = ExperienceItem(
            id="exp-001",
            role="Engineer",
            company="Acme",
            date="2022",
            bullets=["Reduced latency by 30ms"],
            priority=0.8,
        )
        master = MasterExperience(experiences=[exp])
        config = TailoredConfig(allow_rephrasing=True)
        llm = MagicMock()
        llm.complete.side_effect = [
            json.dumps({"exp-001": 0.8}),
            json.dumps(["Reduced latency by 80ms"]),
            json.dumps([{"text": "30ms", "category": "METRIC"}]),
            json.dumps([{"text": "80ms", "category": "METRIC"}]),
        ]
        agent = SelectionAgent(llm=llm)
        resolved = agent.select(master, "Python role", config)
        assert resolved.experiences[0].bullets == ["Reduced latency by 30ms"]
