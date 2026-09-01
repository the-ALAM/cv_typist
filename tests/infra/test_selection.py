"""Tests for SelectionAgent — uses LLM mock (no live calls)."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest

from src.domain.models import (
    ExperienceItem,
    MasterExperience,
    TailoredConfig,
)
from src.infra.selection import SelectionAgent


def _make_master(*items: ExperienceItem) -> MasterExperience:
    return MasterExperience(experiences=list(items))


def _make_llm_with_scores(scores: dict[str, float]) -> MagicMock:
    llm = MagicMock()
    llm.complete.return_value = json.dumps(scores)
    return llm


class TestSelectionAgentInterface:
    def test_instantiates(self, mock_llm) -> None:
        agent = SelectionAgent(llm=mock_llm)
        assert agent is not None


class TestSelectionAgentScoring:
    def test_scores_all_items(self) -> None:
        exp1 = ExperienceItem(
            id="exp-001",
            role="Engineer",
            company="Co",
            date="2022",
            bullets=["Built APIs"],
            priority=0.9,
        )
        exp2 = ExperienceItem(
            id="exp-002",
            role="Intern",
            company="Co2",
            date="2021",
            bullets=["Wrote tests"],
            priority=0.3,
        )
        master = _make_master(exp1, exp2)
        llm = _make_llm_with_scores({"exp-001": 0.95, "exp-002": 0.4})
        agent = SelectionAgent(llm=llm)
        resolved = agent.select(master, "Python engineer", TailoredConfig())
        for exp in resolved.experiences:
            assert exp.match_score is not None
            assert 0.0 <= exp.match_score <= 1.0

    def test_orders_by_score_descending(self) -> None:
        exp1 = ExperienceItem(
            id="exp-001",
            role="Engineer",
            company="Co",
            date="2022",
            bullets=["Built APIs"],
            priority=0.5,
        )
        exp2 = ExperienceItem(
            id="exp-002",
            role="Senior",
            company="Co2",
            date="2023",
            bullets=["Led team"],
            priority=0.5,
        )
        master = _make_master(exp1, exp2)
        llm = _make_llm_with_scores({"exp-001": 0.3, "exp-002": 0.9})
        agent = SelectionAgent(llm=llm)
        resolved = agent.select(master, "Senior engineer", TailoredConfig())
        assert resolved.experiences[0].id == "exp-002"
        assert resolved.experiences[0].match_score >= resolved.experiences[-1].match_score

    def test_handles_parse_failure_gracefully(self) -> None:
        """Total scoring failure raises SelectionError (CVT-20 AC #7).

        Silent all-zero scores used to bypass the designed degraded
        fallback and surface as a valid-looking unranked CV; the caller
        (pipeline → entrypoint) now catches this and falls back with an
        explicit degraded warning.
        """
        exp = ExperienceItem(
            id="exp-001",
            role="Engineer",
            company="Co",
            date="2022",
            bullets=["Built APIs"],
            priority=0.5,
        )
        master = _make_master(exp)
        llm = MagicMock()
        llm.complete.return_value = "not valid json"
        agent = SelectionAgent(llm=llm)
        from src.domain.exceptions import SelectionError

        with pytest.raises(SelectionError):
            agent.select(master, "Python engineer", TailoredConfig())

    def test_clamps_scores_to_valid_range(self) -> None:
        exp = ExperienceItem(
            id="exp-001",
            role="Engineer",
            company="Co",
            date="2022",
            bullets=["Built APIs"],
            priority=0.5,
        )
        master = _make_master(exp)
        llm = _make_llm_with_scores({"exp-001": 1.5})
        agent = SelectionAgent(llm=llm)
        resolved = agent.select(master, "Python role", TailoredConfig())
        assert resolved.experiences[0].match_score == 1.0


class TestSelectionAgentRephrasing:
    def test_rephrasing_calls_llm_twice(self) -> None:
        """One call for scoring, one for rephrasing."""
        exp = ExperienceItem(
            id="exp-001",
            role="Engineer",
            company="Co",
            date="2022",
            bullets=["Built scalable APIs"],
            priority=0.5,
        )
        master = _make_master(exp)
        config = TailoredConfig(allow_rephrasing=True)

        llm = MagicMock()
        # First call: scoring. Second call: rephrasing. Third+: entity extraction
        llm.complete.side_effect = [
            json.dumps({"exp-001": 0.8}),
            json.dumps(["Built highly scalable APIs"]),
            json.dumps([]),  # entity extraction for original
            json.dumps([]),  # entity extraction for rephrased
        ]
        agent = SelectionAgent(llm=llm)
        agent.select(master, "Python role", config)
        assert llm.complete.call_count >= 2

    def test_rephrasing_disabled_no_extra_calls(self) -> None:
        exp = ExperienceItem(
            id="exp-001",
            role="Engineer",
            company="Co",
            date="2022",
            bullets=["Built APIs"],
            priority=0.5,
        )
        master = _make_master(exp)
        config = TailoredConfig(allow_rephrasing=False)
        llm = _make_llm_with_scores({"exp-001": 0.8})
        agent = SelectionAgent(llm=llm)
        agent.select(master, "Python role", config)
        assert llm.complete.call_count == 1  # only scoring

    def test_grounding_failure_keeps_original(self) -> None:
        exp = ExperienceItem(
            id="exp-001",
            role="Engineer",
            company="Co",
            date="2022",
            bullets=["Reduced latency by 30ms"],
            priority=0.5,
        )
        master = _make_master(exp)
        config = TailoredConfig(allow_rephrasing=True)
        llm = MagicMock()
        llm.complete.side_effect = [
            json.dumps({"exp-001": 0.8}),
            # Rephrased: invented new metric
            json.dumps(["Reduced latency by 80ms"]),
            # Entity extraction: original bullet
            json.dumps([{"text": "30ms", "category": "METRIC"}]),
            # Entity extraction: rephrased bullet
            json.dumps([{"text": "80ms", "category": "METRIC"}]),
        ]
        agent = SelectionAgent(llm=llm)
        resolved = agent.select(master, "Python role", config)
        # Original bullet should be kept since metric changed
        assert resolved.experiences[0].bullets == ["Reduced latency by 30ms"]

    def test_preserves_personal_and_sections(self) -> None:
        """SelectionAgent should pass through personal, skills, etc."""
        from src.domain.models import PersonalInfo

        exp = ExperienceItem(
            id="exp-001",
            role="Engineer",
            company="Co",
            date="2022",
            bullets=["Built APIs"],
            priority=0.5,
        )
        personal = PersonalInfo(name="Jordan", email="j@example.com")
        master = MasterExperience(
            experiences=[exp],
            personal=personal,
            skills={"Languages": ["Python"]},
        )
        llm = _make_llm_with_scores({"exp-001": 0.8})
        agent = SelectionAgent(llm=llm)
        resolved = agent.select(master, "Python role", TailoredConfig())
        assert resolved.personal is not None
        assert resolved.personal.name == "Jordan"
        assert resolved.skills == {"Languages": ["Python"]}
        assert resolved.job_description == "Python role"
