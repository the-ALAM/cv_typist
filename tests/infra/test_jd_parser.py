"""Tests for JDParserAgent — parses JD into structured ParsedJD."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest

from src.domain.exceptions import JDParseError
from src.infra.jd_parser import JDParserAgent


@pytest.fixture
def mock_llm() -> MagicMock:
    return MagicMock()


@pytest.fixture
def agent(mock_llm: MagicMock) -> JDParserAgent:
    return JDParserAgent(llm=mock_llm)


VALID_RESPONSE = json.dumps(
    {
        "title": "Senior Data Engineer",
        "company": "Medica",
        "required_skills": [
            {"name": "Python", "level": "senior", "required": True},
            {"name": "SQL", "level": "mid", "required": True},
            {"name": "Snowflake", "level": None, "required": True},
        ],
        "preferred_skills": [
            {"name": "Kubernetes", "level": None, "required": False},
            {"name": "Spark", "level": None, "required": False},
        ],
        "years_experience": 5,
        "education_requirements": ["Bachelor's in CS or equivalent"],
        "industry_keywords": ["healthcare", "data engineering", "ETL"],
        "soft_skills": ["leadership", "communication"],
    }
)


class TestJDParserInterface:
    def test_instantiates(self, mock_llm: MagicMock) -> None:
        agent = JDParserAgent(llm=mock_llm)
        assert agent is not None

    def test_empty_text_raises(self, agent: JDParserAgent) -> None:
        with pytest.raises(JDParseError, match="Empty"):
            agent.parse("")

    def test_whitespace_only_raises(self, agent: JDParserAgent) -> None:
        with pytest.raises(JDParseError, match="Empty"):
            agent.parse("   \n  ")


class TestJDParserParsing:
    def test_parses_valid_response(self, agent: JDParserAgent, mock_llm: MagicMock) -> None:
        mock_llm.complete.return_value = VALID_RESPONSE
        parsed = agent.parse("Some job description text")

        assert parsed.title == "Senior Data Engineer"
        assert parsed.company == "Medica"
        assert len(parsed.required_skills) == 3
        assert parsed.required_skills[0].name == "Python"
        assert parsed.required_skills[0].level == "senior"
        assert len(parsed.preferred_skills) == 2
        assert parsed.years_experience == 5
        assert "healthcare" in parsed.industry_keywords
        assert "leadership" in parsed.soft_skills

    def test_preserves_raw_text(self, agent: JDParserAgent, mock_llm: MagicMock) -> None:
        mock_llm.complete.return_value = VALID_RESPONSE
        parsed = agent.parse("  Original JD text  ")
        assert parsed.raw_text == "Original JD text"

    def test_handles_null_years(self, agent: JDParserAgent, mock_llm: MagicMock) -> None:
        response = json.dumps(
            {
                "title": "Engineer",
                "required_skills": [],
                "years_experience": None,
            }
        )
        mock_llm.complete.return_value = response
        parsed = agent.parse("JD text")
        assert parsed.years_experience is None

    def test_strips_markdown_fences(self, agent: JDParserAgent, mock_llm: MagicMock) -> None:
        mock_llm.complete.return_value = "```json\n" + VALID_RESPONSE + "\n```"
        parsed = agent.parse("JD text")
        assert parsed.title == "Senior Data Engineer"

    def test_retries_on_parse_failure(self, agent: JDParserAgent, mock_llm: MagicMock) -> None:
        mock_llm.complete.side_effect = [
            "not valid json",
            VALID_RESPONSE,
        ]
        parsed = agent.parse("JD text")
        assert parsed.title == "Senior Data Engineer"
        assert mock_llm.complete.call_count == 2

    def test_raises_after_retry_failure(self, agent: JDParserAgent, mock_llm: MagicMock) -> None:
        mock_llm.complete.side_effect = [
            "invalid",
            "still invalid",
        ]
        with pytest.raises(JDParseError, match="after retry"):
            agent.parse("JD text")

    def test_handles_minimal_response(self, agent: JDParserAgent, mock_llm: MagicMock) -> None:
        mock_llm.complete.return_value = json.dumps({})
        parsed = agent.parse("JD text")
        assert parsed.title is None
        assert parsed.required_skills == []
        assert parsed.years_experience is None
