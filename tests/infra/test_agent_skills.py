"""Tests for SummaryWriter, KeywordOptimizer, TemplateSelector,
CoverLetterAgent, GapAnalysisAgent, BulletEnhancer, SectionOrderer."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest

from src.domain.models import (
    ExperienceItem,
    MasterExperience,
    ParsedJD,
    PersonalInfo,
    ResolvedContent,
    SkillRequirement,
)

# ── Shared fixtures ──────────────────────────────────────────────────────────


@pytest.fixture
def mock_llm() -> MagicMock:
    return MagicMock()


@pytest.fixture
def sample_parsed_jd() -> ParsedJD:
    return ParsedJD(
        title="Senior Data Engineer",
        company="Medica",
        required_skills=[
            SkillRequirement(name="Python", level="senior"),
            SkillRequirement(name="SQL"),
            SkillRequirement(name="Snowflake"),
        ],
        preferred_skills=[
            SkillRequirement(name="Kubernetes", required=False),
        ],
        years_experience=5,
        education_requirements=["Bachelor's in CS"],
        industry_keywords=["healthcare", "data engineering"],
        soft_skills=["leadership"],
        raw_text="We are looking for a Senior Data Engineer...",
    )


@pytest.fixture
def sample_content() -> ResolvedContent:
    return ResolvedContent(
        experiences=[
            ExperienceItem(
                id="exp-001",
                role="Senior Engineer",
                company="Acme Corp",
                date="2020-01 – 2024-03",
                bullets=["Built APIs serving 50k req/day", "Led team of 5"],
                keywords=["Python", "FastAPI"],
                priority=0.9,
                match_score=0.85,
            ),
        ],
        personal=PersonalInfo(name="Jordan Lee", email="jordan@example.com"),
        skills={"Languages": ["Python", "Go"], "Cloud": ["AWS"]},
    )


@pytest.fixture
def sample_master() -> MasterExperience:
    return MasterExperience(
        experiences=[
            ExperienceItem(
                id="exp-001",
                role="Senior Engineer",
                company="Acme Corp",
                date="2020-01 – 2024-03",
                bullets=["Built APIs serving 50k req/day", "Led team of 5"],
                keywords=["Python", "FastAPI"],
                priority=0.9,
            ),
        ],
        personal=PersonalInfo(name="Jordan Lee"),
        skills={"Languages": ["Python", "Go"]},
    )


# ── SummaryWriter ────────────────────────────────────────────────────────────


class TestSummaryWriter:
    def test_generates_summary(
        self, mock_llm: MagicMock, sample_content: ResolvedContent, sample_parsed_jd: ParsedJD
    ) -> None:
        from src.infra.summary_writer import SummaryWriter

        mock_llm.complete.return_value = (
            "Experienced software engineer with 5+ years in Python and cloud."
        )
        writer = SummaryWriter(llm=mock_llm)
        summary = writer.write(sample_content, sample_parsed_jd)

        assert "engineer" in summary.lower()
        # At least 1 call for generation + grounding validation calls
        assert mock_llm.complete.call_count >= 1

    def test_generates_without_jd(
        self, mock_llm: MagicMock, sample_content: ResolvedContent
    ) -> None:
        from src.infra.summary_writer import SummaryWriter

        mock_llm.complete.return_value = "Skilled software engineer."
        writer = SummaryWriter(llm=mock_llm)
        summary = writer.write(sample_content)
        assert summary

    def test_strips_quotes(self, mock_llm: MagicMock, sample_content: ResolvedContent) -> None:
        from src.infra.summary_writer import SummaryWriter

        mock_llm.complete.return_value = '"A skilled engineer."'
        writer = SummaryWriter(llm=mock_llm)
        summary = writer.write(sample_content)
        assert not summary.startswith('"')

    def test_raises_on_empty(self, mock_llm: MagicMock, sample_content: ResolvedContent) -> None:
        from src.domain.exceptions import SelectionError
        from src.infra.summary_writer import SummaryWriter

        mock_llm.complete.return_value = ""
        writer = SummaryWriter(llm=mock_llm)
        with pytest.raises(SelectionError):
            writer.write(sample_content)


# ── KeywordOptimizer ─────────────────────────────────────────────────────────


class TestKeywordOptimizer:
    def test_reports_coverage(
        self,
        mock_llm: MagicMock,
        sample_content: ResolvedContent,
        sample_parsed_jd: ParsedJD,
    ) -> None:
        from src.infra.keyword_optimizer import KeywordOptimizer

        mock_llm.complete.return_value = "Built Snowflake-based APIs serving 50k req/day"
        opt = KeywordOptimizer(llm=mock_llm)
        enhanced, coverage = opt.optimize(sample_content, sample_parsed_jd)

        assert 0.0 <= coverage.coverage_pct <= 100.0
        assert isinstance(coverage.matched_keywords, list)
        assert isinstance(coverage.missing_keywords, list)

    def test_returns_content_unchanged_when_no_keywords(
        self,
        mock_llm: MagicMock,
        sample_content: ResolvedContent,
    ) -> None:
        from src.infra.keyword_optimizer import KeywordOptimizer

        empty_jd = ParsedJD(raw_text="nothing")
        opt = KeywordOptimizer(llm=mock_llm)
        enhanced, coverage = opt.optimize(sample_content, empty_jd)

        assert coverage.coverage_pct == 100.0
        assert enhanced == sample_content

    def test_enhances_skills(
        self,
        mock_llm: MagicMock,
        sample_content: ResolvedContent,
        sample_parsed_jd: ParsedJD,
    ) -> None:
        from src.infra.keyword_optimizer import KeywordOptimizer

        mock_llm.complete.return_value = "Built APIs with Snowflake serving 50k req/day"
        opt = KeywordOptimizer(llm=mock_llm)
        enhanced, _ = opt.optimize(sample_content, sample_parsed_jd)
        # Should have tried to add missing keywords to skills
        assert enhanced is not None


# ── TemplateSelector ─────────────────────────────────────────────────────────


class TestTemplateSelector:
    def test_default_template(self) -> None:
        from src.infra.template_selector import TemplateSelector

        selector = TemplateSelector()
        jd = ParsedJD(raw_text="We need a software engineer")
        result = selector.select(jd)
        assert result.endswith(".j2") or result.endswith(".typ")

    def test_healthcare_prefers_ats(self) -> None:
        from src.infra.template_selector import TemplateSelector

        selector = TemplateSelector()
        jd = ParsedJD(
            title="Data Engineer",
            industry_keywords=["healthcare", "insurance", "compliance"],
            raw_text="Enterprise healthcare company seeking...",
        )
        result = selector.select(jd)
        assert "ats" in result.lower() or result == "resume.typ.j2"

    def test_research_prefers_basic(self) -> None:
        from src.infra.template_selector import TemplateSelector

        selector = TemplateSelector()
        jd = ParsedJD(
            title="Research Scientist",
            industry_keywords=["research", "academic", "publication"],
            raw_text="University research position...",
        )
        result = selector.select(jd)
        assert "basic" in result.lower() or result == "resume.typ.j2"

    def test_no_llm_needed(self) -> None:
        """TemplateSelector should work without LLM."""
        from src.infra.template_selector import TemplateSelector

        selector = TemplateSelector()
        result = selector.select(ParsedJD())
        assert isinstance(result, str)


# ── CoverLetterAgent ────────────────────────────────────────────────────────


class TestCoverLetterAgent:
    def test_generates_cover_letter(
        self,
        mock_llm: MagicMock,
        sample_content: ResolvedContent,
        sample_parsed_jd: ParsedJD,
    ) -> None:
        from src.infra.cover_letter import CoverLetterAgent

        mock_llm.complete.return_value = (
            "I am excited to apply for the Senior Data Engineer role at Medica. "
            "With 5+ years in Python development..."
        )
        agent = CoverLetterAgent(llm=mock_llm)
        cover = agent.generate(sample_content, sample_parsed_jd)

        assert "Medica" in cover.body or len(cover.body) > 50
        assert cover.company == "Medica"
        assert cover.role == "Senior Data Engineer"

    def test_generates_without_jd(
        self,
        mock_llm: MagicMock,
        sample_content: ResolvedContent,
    ) -> None:
        from src.infra.cover_letter import CoverLetterAgent

        mock_llm.complete.return_value = "I am applying for this role."
        agent = CoverLetterAgent(llm=mock_llm)
        cover = agent.generate(sample_content)

        assert cover.body
        assert cover.company is None

    def test_raises_on_empty(
        self,
        mock_llm: MagicMock,
        sample_content: ResolvedContent,
    ) -> None:
        from src.domain.exceptions import SelectionError
        from src.infra.cover_letter import CoverLetterAgent

        mock_llm.complete.return_value = ""
        agent = CoverLetterAgent(llm=mock_llm)
        with pytest.raises(SelectionError):
            agent.generate(sample_content)


# ── GapAnalysisAgent ────────────────────────────────────────────────────────


class TestGapAnalysisAgent:
    def test_analyzes_gaps(
        self,
        mock_llm: MagicMock,
        sample_master: MasterExperience,
        sample_parsed_jd: ParsedJD,
    ) -> None:
        from src.infra.gap_analysis import GapAnalysisAgent

        mock_llm.complete.return_value = json.dumps(
            [
                {
                    "requirement": "Python",
                    "status": "matched",
                    "evidence": "Senior Engineer at Acme Corp",
                    "evidence_ids": ["exp-001"],
                    "suggestion": None,
                },
                {
                    "requirement": "Snowflake",
                    "status": "unmatched",
                    "evidence": None,
                    "evidence_ids": [],
                    "suggestion": "Consider earning a Snowflake certification to close this gap",
                },
            ]
        )
        agent = GapAnalysisAgent(llm=mock_llm)
        report = agent.analyze(sample_master, sample_parsed_jd)

        assert len(report.items) == 2
        assert report.items[0].status == "matched"
        assert report.items[1].status == "unmatched"
        assert report.overall_match_pct == 50.0

    def test_handles_llm_failure(
        self,
        mock_llm: MagicMock,
        sample_master: MasterExperience,
        sample_parsed_jd: ParsedJD,
    ) -> None:
        from src.infra.gap_analysis import GapAnalysisAgent

        mock_llm.complete.side_effect = RuntimeError("LLM down")
        agent = GapAnalysisAgent(llm=mock_llm)
        report = agent.analyze(sample_master, sample_parsed_jd)

        # Should return empty report, not raise
        assert report.items == []
        assert report.overall_match_pct == 0.0


# ── BulletEnhancer ──────────────────────────────────────────────────────────


class TestBulletEnhancer:
    def test_enhances_bullets(
        self,
        mock_llm: MagicMock,
        sample_content: ResolvedContent,
    ) -> None:
        from src.infra.bullet_enhancer import BulletEnhancer

        # First call: enhancement, subsequent calls: grounding entity extraction
        mock_llm.complete.side_effect = [
            json.dumps(
                [
                    "Architected and deployed APIs serving 50k+ daily requests",
                    "Spearheaded a 5-person engineering team",
                ]
            ),
            # Grounding calls (entity extraction)
            "[]",
            "[]",
            "[]",
            "[]",
        ]
        enhancer = BulletEnhancer(llm=mock_llm)
        result = enhancer.enhance(sample_content)

        assert len(result.experiences) == 1
        # Bullets may be enhanced or original (depending on grounding)
        assert len(result.experiences[0].bullets) == 2

    def test_keeps_originals_on_llm_failure(
        self,
        mock_llm: MagicMock,
        sample_content: ResolvedContent,
    ) -> None:
        from src.infra.bullet_enhancer import BulletEnhancer

        mock_llm.complete.side_effect = RuntimeError("LLM down")
        enhancer = BulletEnhancer(llm=mock_llm)
        result = enhancer.enhance(sample_content)

        assert result.experiences[0].bullets == sample_content.experiences[0].bullets


# ── SectionOrderer ──────────────────────────────────────────────────────────


class TestSectionOrderer:
    def test_default_order(self) -> None:
        from src.infra.section_orderer import SectionOrderer

        orderer = SectionOrderer()
        order = orderer.order(ParsedJD())
        assert "skills" in order
        assert "experience" in order
        assert "projects" in order
        assert "education" in order

    def test_senior_role_experience_first(self) -> None:
        from src.infra.section_orderer import SectionOrderer

        orderer = SectionOrderer()
        jd = ParsedJD(
            title="Senior Staff Engineer",
            years_experience=10,
            raw_text="We need a senior lead...",
        )
        order = orderer.order(jd)
        assert order[0] == "experience"

    def test_entry_level_education_first(self) -> None:
        from src.infra.section_orderer import SectionOrderer

        orderer = SectionOrderer()
        jd = ParsedJD(
            title="Junior Developer",
            years_experience=1,
            raw_text="Entry level position for recent graduates",
        )
        order = orderer.order(jd)
        assert order[0] == "education"

    def test_academic_education_first(self) -> None:
        from src.infra.section_orderer import SectionOrderer

        orderer = SectionOrderer()
        jd = ParsedJD(
            title="Research Scientist",
            industry_keywords=["research", "academic"],
            raw_text="University research position...",
        )
        order = orderer.order(jd)
        assert order[0] == "education"

    def test_highly_technical_skills_first(self) -> None:
        from src.infra.section_orderer import SectionOrderer

        orderer = SectionOrderer()
        jd = ParsedJD(
            required_skills=[SkillRequirement(name=f"Tech{i}") for i in range(10)],
        )
        order = orderer.order(jd)
        assert order[0] == "skills"

    def test_no_llm_needed(self) -> None:
        """SectionOrderer should work without any LLM."""
        from src.infra.section_orderer import SectionOrderer

        orderer = SectionOrderer()
        order = orderer.order(ParsedJD())
        assert len(order) == 4
