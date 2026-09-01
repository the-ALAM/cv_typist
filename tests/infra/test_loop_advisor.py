"""Tests for LoopAdvisor — LLM-backed loop advisory."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest

from src.application.ports import LLMClientPort
from src.domain.models import (
    EducationItem,
    ExperienceItem,
    LayoutParams,
    ProjectItem,
    ResolvedContent,
)
from src.infra.loop_advisor import LoopAdvisor


@pytest.fixture
def mock_llm() -> LLMClientPort:
    return MagicMock(spec=LLMClientPort)


@pytest.fixture
def sample_content() -> ResolvedContent:
    exp = ExperienceItem(
        id="exp-1",
        role="Engineer",
        company="Co",
        date="2024",
        bullets=["Did things"],
        priority=0.9,
    )
    return ResolvedContent(
        experiences=[exp],
        skills={"Languages": ["Python"]},
        projects=[ProjectItem(name="P", date="2024", bullets=["Did stuff"])],
        education=[EducationItem(institution="U", location="X", degree="BS", date="2020")],
    )


class TestLoopAdvisorSuggestions:
    def test_returns_valid_action(self, mock_llm, sample_content):
        mock_llm.complete.return_value = json.dumps(
            {"action": "spacing", "reason": "margins are large"}
        )
        advisor = LoopAdvisor(llm=mock_llm)
        result = advisor.suggest_action(
            content=sample_content,
            layout=LayoutParams(),
            page_count=2,
            max_pages=1,
            actions_taken=[],
        )
        assert result == "spacing"

    def test_returns_font_action(self, mock_llm, sample_content):
        mock_llm.complete.return_value = json.dumps(
            {"action": "font", "reason": "try smaller font"}
        )
        advisor = LoopAdvisor(llm=mock_llm)
        result = advisor.suggest_action(
            content=sample_content,
            layout=LayoutParams(),
            page_count=2,
            max_pages=1,
            actions_taken=[],
        )
        assert result == "font"

    def test_returns_rephrase_bullet(self, mock_llm, sample_content):
        mock_llm.complete.return_value = json.dumps(
            {"action": "rephrase_bullet", "reason": "shorten longest"}
        )
        advisor = LoopAdvisor(llm=mock_llm)
        result = advisor.suggest_action(
            content=sample_content,
            layout=LayoutParams(),
            page_count=2,
            max_pages=1,
            actions_taken=[],
        )
        assert result == "rephrase_bullet"

    def test_returns_done(self, mock_llm, sample_content):
        mock_llm.complete.return_value = json.dumps(
            {"action": "done", "reason": "nothing left to try"}
        )
        advisor = LoopAdvisor(llm=mock_llm)
        result = advisor.suggest_action(
            content=sample_content,
            layout=LayoutParams(),
            page_count=2,
            max_pages=1,
            actions_taken=[],
        )
        assert result == "done"


class TestLoopAdvisorFallback:
    def test_fallback_on_llm_error(self, mock_llm, sample_content):
        """When LLM fails, use deterministic fallback."""
        mock_llm.complete.side_effect = RuntimeError("LLM down")
        advisor = LoopAdvisor(llm=mock_llm)
        result = advisor.suggest_action(
            content=sample_content,
            layout=LayoutParams(),
            page_count=2,
            max_pages=1,
            actions_taken=[],
        )
        # With default layout (margin 36pt > 24pt), spacing should be suggested
        assert result == "spacing"

    def test_fallback_on_invalid_json(self, mock_llm, sample_content):
        mock_llm.complete.return_value = "not valid json"
        advisor = LoopAdvisor(llm=mock_llm)
        result = advisor.suggest_action(
            content=sample_content,
            layout=LayoutParams(),
            page_count=2,
            max_pages=1,
            actions_taken=[],
        )
        assert result in {"spacing", "font", "prune_section", "prune_experience", "done"}

    def test_fallback_on_invalid_action_name(self, mock_llm, sample_content):
        mock_llm.complete.return_value = json.dumps({"action": "invalid_action", "reason": "test"})
        advisor = LoopAdvisor(llm=mock_llm)
        result = advisor.suggest_action(
            content=sample_content,
            layout=LayoutParams(),
            page_count=2,
            max_pages=1,
            actions_taken=[],
        )
        # Should return a valid fallback
        assert result in {"spacing", "font", "prune_section", "prune_experience", "done"}

    def test_fallback_progresses_through_strategies(self, mock_llm):
        """Fallback should prefer spacing, then font, then prune."""
        mock_llm.complete.side_effect = RuntimeError("LLM down")
        advisor = LoopAdvisor(llm=mock_llm)

        # No sections, 1 exp → should return "done"
        content = ResolvedContent(
            experiences=[
                ExperienceItem(
                    id="e",
                    role="R",
                    company="C",
                    date="D",
                    bullets=["b"],
                    priority=0.5,
                ),
            ],
        )
        layout = LayoutParams(margin_pt=20.0, font_size_pt=8.5)
        result = advisor.suggest_action(
            content=content,
            layout=layout,
            page_count=2,
            max_pages=1,
            actions_taken=["spacing"] * 3 + ["font"] * 4,
        )
        assert result == "done"
