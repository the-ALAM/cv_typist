"""Tests for AgenticLoop — AI-guided layout constraint controller.

All RendererPort, LoopAdvisorPort, and LLMClientPort are mocked.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.application.agentic_loop import AgenticLoop
from src.application.ports import LoopAdvisorPort
from src.domain.models import (
    EducationItem,
    ExperienceItem,
    ProjectItem,
    ResolvedContent,
    TailoredConfig,
)


@pytest.fixture
def mock_advisor() -> LoopAdvisorPort:
    return MagicMock(spec=LoopAdvisorPort)


@pytest.fixture
def two_exp_content() -> ResolvedContent:
    exp1 = ExperienceItem(
        id="exp-1",
        role="Senior Engineer",
        company="BigCo",
        date="2023-01 – 2024-01",
        bullets=["Built scalable microservices in Python using FastAPI and PostgreSQL"],
        keywords=["Python", "FastAPI"],
        priority=0.9,
        match_score=0.8,
    )
    exp2 = ExperienceItem(
        id="exp-2",
        role="Junior Dev",
        company="SmallCo",
        date="2021-06 – 2022-12",
        bullets=["Wrote unit tests for legacy codebase"],
        keywords=["Python"],
        priority=0.3,
        match_score=0.4,
    )
    return ResolvedContent(
        experiences=[exp1, exp2],
        skills={"Languages": ["Python", "Go"]},
        projects=[ProjectItem(name="Side project", date="2024", bullets=["Built it"])],
        education=[EducationItem(institution="MIT", location="MA", degree="BS CS", date="2020")],
    )


class TestAgenticLoopFitsImmediately:
    def test_returns_immediately_if_fits(
        self,
        mock_renderer,
        mock_advisor,
        mock_llm,
        sample_resolved,
        tmp_work_dir,
    ):
        """If initial render fits, no advisor calls and empty action log."""
        mock_renderer.render.return_value = (b"%PDF", 1)
        config = TailoredConfig(max_pages=1, agentic_loop=True)
        loop = AgenticLoop(renderer=mock_renderer, advisor=mock_advisor, llm=mock_llm)
        artifact = loop.run(sample_resolved, config, tmp_work_dir)
        assert artifact.final_page_count == 1
        assert artifact.action_log == []
        mock_advisor.suggest_action.assert_not_called()


class TestAgenticLoopSpacing:
    def test_applies_spacing_when_advised(
        self,
        mock_renderer,
        mock_advisor,
        mock_llm,
        two_exp_content,
        tmp_work_dir,
    ):
        """Advisor says 'spacing' → loop applies SpacingAction and re-renders."""
        mock_renderer.render.side_effect = [(b"%PDF", 2), (b"%PDF-ok", 1)]
        mock_advisor.suggest_action.return_value = "spacing"
        config = TailoredConfig(max_pages=1, agentic_loop=True)
        loop = AgenticLoop(renderer=mock_renderer, advisor=mock_advisor, llm=mock_llm)
        artifact = loop.run(two_exp_content, config, tmp_work_dir)
        assert artifact.final_page_count == 1
        kinds = [a["kind"] for a in artifact.action_log]
        assert "spacing" in kinds


class TestAgenticLoopFont:
    def test_applies_font_when_advised(
        self,
        mock_renderer,
        mock_advisor,
        mock_llm,
        two_exp_content,
        tmp_work_dir,
    ):
        """Advisor says 'font' → loop applies FontAction."""
        mock_renderer.render.side_effect = [(b"%PDF", 2), (b"%PDF-ok", 1)]
        mock_advisor.suggest_action.return_value = "font"
        config = TailoredConfig(max_pages=1, agentic_loop=True)
        loop = AgenticLoop(renderer=mock_renderer, advisor=mock_advisor, llm=mock_llm)
        artifact = loop.run(two_exp_content, config, tmp_work_dir)
        assert artifact.final_page_count == 1
        kinds = [a["kind"] for a in artifact.action_log]
        assert "font" in kinds


class TestAgenticLoopRephrase:
    def test_rephrase_shortens_longest_bullet(
        self,
        mock_renderer,
        mock_advisor,
        mock_llm,
        two_exp_content,
        tmp_work_dir,
    ):
        """Advisor says 'rephrase_bullet' → LLM shortens the longest bullet."""
        mock_renderer.render.side_effect = [(b"%PDF", 2), (b"%PDF-ok", 1)]
        mock_advisor.suggest_action.return_value = "rephrase_bullet"
        mock_llm.complete.return_value = "Built microservices with FastAPI"
        config = TailoredConfig(max_pages=1, agentic_loop=True)
        loop = AgenticLoop(renderer=mock_renderer, advisor=mock_advisor, llm=mock_llm)
        artifact = loop.run(two_exp_content, config, tmp_work_dir)
        assert artifact.final_page_count == 1
        kinds = [a["kind"] for a in artifact.action_log]
        assert "rephrase_bullet" in kinds
        # Verify the rephrase details
        rephrase = [a for a in artifact.action_log if a["kind"] == "rephrase_bullet"][0]
        assert rephrase["experience_id"] == "exp-1"
        assert rephrase["rephrased"] == "Built microservices with FastAPI"

    def test_rephrase_noop_when_not_shorter(
        self,
        mock_renderer,
        mock_advisor,
        mock_llm,
        two_exp_content,
        tmp_work_dir,
    ):
        """If LLM returns a longer or equal string, emit NoOpAction."""
        mock_renderer.render.side_effect = [(b"%PDF", 2), (b"%PDF", 2)]
        # LLM returns something longer → noop, then advisor says "done"
        mock_llm.complete.return_value = (
            "Built even more scalable microservices using Python FastAPI and PostgreSQL database"
        )
        mock_advisor.suggest_action.side_effect = ["rephrase_bullet", "done"]
        config = TailoredConfig(max_pages=1, agentic_loop=True)
        loop = AgenticLoop(renderer=mock_renderer, advisor=mock_advisor, llm=mock_llm)
        artifact = loop.run(two_exp_content, config, tmp_work_dir)
        kinds = [a["kind"] for a in artifact.action_log]
        assert "noop" in kinds
        noop = [a for a in artifact.action_log if a["kind"] == "noop"][0]
        assert "not-shorter" in noop["reason"]


class TestAgenticLoopPruneSection:
    def test_prune_section_removes_skills_first(
        self,
        mock_renderer,
        mock_advisor,
        mock_llm,
        two_exp_content,
        tmp_work_dir,
    ):
        """Advisor says 'prune_section' → removes skills (first in order)."""
        mock_renderer.render.side_effect = [(b"%PDF", 2), (b"%PDF-ok", 1)]
        mock_advisor.suggest_action.return_value = "prune_section"
        config = TailoredConfig(max_pages=1, agentic_loop=True)
        loop = AgenticLoop(renderer=mock_renderer, advisor=mock_advisor, llm=mock_llm)
        artifact = loop.run(two_exp_content, config, tmp_work_dir)
        kinds = [a["kind"] for a in artifact.action_log]
        assert "prune_section" in kinds


class TestAgenticLoopPruneExperience:
    def test_prune_experience_removes_lowest_score(
        self,
        mock_renderer,
        mock_advisor,
        mock_llm,
        two_exp_content,
        tmp_work_dir,
    ):
        """Advisor says 'prune_experience' → removes lowest-scored exp."""
        mock_renderer.render.side_effect = [(b"%PDF", 2), (b"%PDF-ok", 1)]
        mock_advisor.suggest_action.return_value = "prune_experience"
        config = TailoredConfig(max_pages=1, agentic_loop=True)
        loop = AgenticLoop(renderer=mock_renderer, advisor=mock_advisor, llm=mock_llm)
        artifact = loop.run(two_exp_content, config, tmp_work_dir)
        kinds = [a["kind"] for a in artifact.action_log]
        assert "prune" in kinds
        prune = [a for a in artifact.action_log if a["kind"] == "prune"][0]
        assert prune["pruned_experience_id"] == "exp-2"


class TestAgenticLoopFallback:
    def test_advisor_failure_falls_back(
        self,
        mock_renderer,
        mock_advisor,
        mock_llm,
        two_exp_content,
        tmp_work_dir,
    ):
        """If advisor raises, falls back to prune_experience."""
        mock_renderer.render.side_effect = [(b"%PDF", 2), (b"%PDF-ok", 1)]
        mock_advisor.suggest_action.side_effect = RuntimeError("LLM down")
        config = TailoredConfig(max_pages=1, agentic_loop=True)
        loop = AgenticLoop(renderer=mock_renderer, advisor=mock_advisor, llm=mock_llm)
        artifact = loop.run(two_exp_content, config, tmp_work_dir)
        assert artifact.final_page_count == 1
        kinds = [a["kind"] for a in artifact.action_log]
        assert "prune" in kinds

    def test_advisor_done_stops_loop(
        self,
        mock_renderer,
        mock_advisor,
        mock_llm,
        two_exp_content,
        tmp_work_dir,
    ):
        """Advisor says 'done' → loop stops and emits oversized warning."""
        mock_renderer.render.return_value = (b"%PDF", 2)
        mock_advisor.suggest_action.return_value = "done"
        config = TailoredConfig(max_pages=1, agentic_loop=True)
        loop = AgenticLoop(renderer=mock_renderer, advisor=mock_advisor, llm=mock_llm)
        artifact = loop.run(two_exp_content, config, tmp_work_dir)
        assert artifact.final_page_count == 2
        assert any("oversized" in w.lower() for w in artifact.warnings)


class TestAgenticLoopMaxIterations:
    def test_terminates_after_max_iterations(
        self,
        mock_renderer,
        mock_advisor,
        mock_llm,
        two_exp_content,
        tmp_work_dir,
    ):
        """Loop terminates after MAX_ITERATIONS even if not fitting."""
        mock_renderer.render.return_value = (b"%PDF", 2)
        mock_advisor.suggest_action.return_value = "spacing"
        config = TailoredConfig(max_pages=1, agentic_loop=True)
        loop = AgenticLoop(renderer=mock_renderer, advisor=mock_advisor, llm=mock_llm)
        artifact = loop.run(two_exp_content, config, tmp_work_dir)
        # Should have action log entries ≤ MAX_ITERATIONS
        assert len(artifact.action_log) <= 15
        assert any("oversized" in w.lower() or "cannot" in w.lower() for w in artifact.warnings)
