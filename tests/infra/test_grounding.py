"""Tests for GroundingGuard — uses LLM mock (no live calls)."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest

from src.domain.exceptions import GroundingError
from src.domain.models import ExperienceItem, MasterExperience, ResolvedContent
from src.infra.grounding import GroundingGuard


def _make_exp(
    exp_id: str = "exp-001",
    bullets: list[str] | None = None,
) -> ExperienceItem:
    return ExperienceItem(
        id=exp_id,
        role="Engineer",
        company="Acme Corp",
        date="2022-01 – 2024-01",
        bullets=bullets or ["Built scalable APIs in Python"],
        priority=0.8,
    )


class TestGroundingGuardInterface:
    def test_instantiates(self, mock_llm) -> None:
        guard = GroundingGuard(llm=mock_llm)
        assert guard is not None


class TestGroundingGuardValidation:
    def test_identical_bullets_pass(self) -> None:
        """Unchanged bullets always pass."""
        exp = _make_exp()
        source = MasterExperience(experiences=[exp])
        resolved = ResolvedContent(experiences=[exp])
        llm = MagicMock()
        guard = GroundingGuard(llm=llm)
        guard.verify(resolved, source)
        llm.complete.assert_not_called()

    def test_rejects_invented_metric(self) -> None:
        original = _make_exp(bullets=["Reduced latency by 30ms"])
        rephrased = _make_exp(bullets=["Reduced latency by 80ms"])
        source = MasterExperience(experiences=[original])
        resolved = ResolvedContent(experiences=[rephrased])

        llm = MagicMock()
        llm.complete.side_effect = [
            json.dumps([{"text": "30ms", "category": "METRIC"}]),
            json.dumps([{"text": "80ms", "category": "METRIC"}]),
        ]
        guard = GroundingGuard(llm=llm)
        with pytest.raises(GroundingError, match="METRIC"):
            guard.verify(resolved, source)

    def test_rejects_removed_company(self) -> None:
        original = _make_exp(bullets=["Led project at Acme Corp"])
        rephrased = _make_exp(bullets=["Led a major project"])
        source = MasterExperience(experiences=[original])
        resolved = ResolvedContent(experiences=[rephrased])

        llm = MagicMock()
        llm.complete.side_effect = [
            json.dumps([{"text": "Acme Corp", "category": "COMPANY"}]),
            json.dumps([]),
        ]
        guard = GroundingGuard(llm=llm)
        with pytest.raises(GroundingError, match="COMPANY"):
            guard.verify(resolved, source)

    def test_passes_valid_rephrase(self) -> None:
        original = _make_exp(bullets=["Built APIs using Python"])
        rephrased = _make_exp(bullets=["Developed APIs leveraging Python"])
        source = MasterExperience(experiences=[original])
        resolved = ResolvedContent(experiences=[rephrased])

        llm = MagicMock()
        llm.complete.side_effect = [
            json.dumps([{"text": "Python", "category": "TECHNOLOGY"}]),
            json.dumps([{"text": "Python", "category": "TECHNOLOGY"}]),
        ]
        guard = GroundingGuard(llm=llm)
        guard.verify(resolved, source)  # should not raise

    def test_rejects_unknown_experience_id(self) -> None:
        original = _make_exp(exp_id="exp-001")
        rogue = _make_exp(exp_id="exp-999")
        source = MasterExperience(experiences=[original])
        resolved = ResolvedContent(experiences=[rogue])

        llm = MagicMock()
        guard = GroundingGuard(llm=llm)
        with pytest.raises(GroundingError, match="not found"):
            guard.verify(resolved, source)

    def test_rejects_bullet_count_mismatch(self) -> None:
        original = _make_exp(bullets=["Bullet 1", "Bullet 2"])
        modified = _make_exp(bullets=["Bullet 1"])
        source = MasterExperience(experiences=[original])
        resolved = ResolvedContent(experiences=[modified])

        llm = MagicMock()
        guard = GroundingGuard(llm=llm)
        with pytest.raises(GroundingError, match="bullet count"):
            guard.verify(resolved, source)


class TestGroundingGuardEntityExtraction:
    def test_regex_catches_metrics(self) -> None:
        llm = MagicMock()
        llm.complete.return_value = json.dumps([])
        guard = GroundingGuard(llm=llm)
        entities = guard._extract_entities("Reduced latency by 30ms and improved throughput 50%")
        texts = {e[0] for e in entities}
        assert any("30ms" in t for t in texts) or any("50%" in t for t in texts)

    def test_regex_catches_percentages(self) -> None:
        llm = MagicMock()
        llm.complete.return_value = json.dumps([])
        guard = GroundingGuard(llm=llm)
        entities = guard._extract_entities("Improved accuracy by 95% and reduced costs by 30%")
        metric_texts = {e[0] for e in entities if e[1] == "METRIC"}
        assert any("95%" in t for t in metric_texts)
        assert any("30%" in t for t in metric_texts)

    def test_llm_fallback_on_regex_failure(self) -> None:
        llm = MagicMock()
        llm.complete.return_value = json.dumps(
            [
                {"text": "React", "category": "TECHNOLOGY"},
            ]
        )
        guard = GroundingGuard(llm=llm)
        entities = guard._extract_entities("Built frontend with React")
        assert ("React", "TECHNOLOGY") in entities
