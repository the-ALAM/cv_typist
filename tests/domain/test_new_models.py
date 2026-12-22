"""Tests for new domain models added for agent skills."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.domain.models import (
    CoverLetterContent,
    GapItem,
    GapReport,
    KeywordCoverage,
    ParsedJD,
    ResolvedContent,
    SkillRequirement,
    TailoredConfig,
)


class TestParsedJD:
    def test_defaults(self) -> None:
        jd = ParsedJD()
        assert jd.title is None
        assert jd.company is None
        assert jd.required_skills == []
        assert jd.years_experience is None
        assert jd.raw_text == ""

    def test_with_skills(self) -> None:
        jd = ParsedJD(
            title="Engineer",
            required_skills=[
                SkillRequirement(name="Python", level="senior"),
            ],
            preferred_skills=[
                SkillRequirement(name="Go", required=False),
            ],
        )
        assert len(jd.required_skills) == 1
        assert jd.required_skills[0].name == "Python"
        assert jd.required_skills[0].level == "senior"
        assert jd.preferred_skills[0].required is False

    def test_json_round_trip(self) -> None:
        jd = ParsedJD(
            title="Data Engineer",
            company="Acme",
            required_skills=[SkillRequirement(name="SQL")],
            years_experience=5,
        )
        data = jd.model_dump(mode="json")
        restored = ParsedJD.model_validate(data)
        assert restored.title == "Data Engineer"
        assert restored.years_experience == 5


class TestSkillRequirement:
    def test_defaults(self) -> None:
        skill = SkillRequirement(name="Python")
        assert skill.required is True
        assert skill.level is None

    def test_with_level(self) -> None:
        skill = SkillRequirement(name="Python", level="senior", required=True)
        assert skill.level == "senior"


class TestKeywordCoverage:
    def test_valid_coverage(self) -> None:
        cov = KeywordCoverage(
            coverage_pct=75.0,
            matched_keywords=["Python", "SQL"],
            missing_keywords=["Go"],
        )
        assert cov.coverage_pct == 75.0

    def test_coverage_bounds(self) -> None:
        with pytest.raises(ValidationError):
            KeywordCoverage(coverage_pct=101.0)
        with pytest.raises(ValidationError):
            KeywordCoverage(coverage_pct=-1.0)


class TestGapReport:
    def test_with_items(self) -> None:
        report = GapReport(
            items=[
                GapItem(requirement="Python", status="matched", evidence="5 years"),
                GapItem(requirement="Go", status="unmatched", suggestion="Learn Go"),
            ],
            overall_match_pct=50.0,
        )
        assert len(report.items) == 2
        assert report.overall_match_pct == 50.0

    def test_defaults(self) -> None:
        report = GapReport()
        assert report.items == []
        assert report.overall_match_pct == 0.0


class TestCoverLetterContent:
    def test_with_all_fields(self) -> None:
        cl = CoverLetterContent(body="Dear Hiring Manager...", company="Acme", role="Engineer")
        assert cl.body.startswith("Dear")
        assert cl.company == "Acme"

    def test_minimal(self) -> None:
        cl = CoverLetterContent(body="Cover letter body")
        assert cl.company is None
        assert cl.role is None


class TestTailoredConfigNewFields:
    def test_new_defaults(self) -> None:
        config = TailoredConfig()
        assert config.enhance_bullets is False
        assert config.auto_template is False
        assert config.section_order is None
        assert config.generate_summary is False
        assert config.generate_cover_letter is False

    def test_enable_new_features(self) -> None:
        config = TailoredConfig(
            enhance_bullets=True,
            generate_summary=True,
            section_order=["experience", "skills", "education", "projects"],
        )
        assert config.enhance_bullets is True
        assert config.generate_summary is True
        assert config.section_order[0] == "experience"


class TestResolvedContentNewFields:
    def test_summary_field(self) -> None:
        content = ResolvedContent(
            experiences=[],
            summary="Experienced engineer with 5+ years in Python.",
        )
        assert content.summary is not None
        assert "Python" in content.summary

    def test_section_order_field(self) -> None:
        content = ResolvedContent(
            experiences=[],
            section_order=["education", "skills", "experience", "projects"],
        )
        assert content.section_order[0] == "education"

    def test_backward_compatible(self) -> None:
        """New fields should be optional — existing code should still work."""
        content = ResolvedContent(experiences=[])
        assert content.summary is None
        assert content.section_order is None
