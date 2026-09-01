"""Tests for IngestionAgent — parses PDF/text into MasterExperience."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest

from src.domain.exceptions import IngestionError
from src.infra.ingestion import IngestionAgent


@pytest.fixture
def mock_llm() -> MagicMock:
    return MagicMock()


@pytest.fixture
def agent(mock_llm: MagicMock) -> IngestionAgent:
    return IngestionAgent(llm=mock_llm)


VALID_RESPONSE = json.dumps(
    {
        "personal": {
            "name": "Jane Doe",
            "email": "jane@example.com",
            "location": "Berlin, Germany",
        },
        "experiences": [
            {
                "id": "exp-001",
                "role": "Senior Engineer",
                "company": "Acme Corp",
                "date": "2020-01 – 2023-12",
                "bullets": ["Built APIs serving 10k req/day", "Led team of 5"],
                "keywords": ["Python", "FastAPI"],
                "priority": 0.9,
            },
            {
                "id": "exp-002",
                "role": "Junior Developer",
                "company": "StartupX",
                "date": "2018-01 – 2019-12",
                "bullets": ["Maintained web applications"],
                "keywords": ["JavaScript"],
                "priority": 0.4,
            },
        ],
        "skills": {
            "Languages": ["Python", "JavaScript"],
            "Cloud": ["AWS"],
        },
        "education": [
            {
                "institution": "TUM",
                "location": "Munich",
                "degree": "M.Sc. CS",
                "date": "2015 – 2018",
            }
        ],
        "projects": [
            {
                "name": "Open Source Tool",
                "date": "2022",
                "bullets": ["Built a CLI tool"],
            }
        ],
    }
)


class TestIngestionAgentInterface:
    def test_instantiates(self, mock_llm: MagicMock) -> None:
        agent = IngestionAgent(llm=mock_llm)
        assert agent is not None

    def test_empty_text_raises(self, agent: IngestionAgent) -> None:
        with pytest.raises(IngestionError, match="Empty input"):
            agent.ingest("")

    def test_whitespace_only_raises(self, agent: IngestionAgent) -> None:
        with pytest.raises(IngestionError, match="Empty input"):
            agent.ingest("   \n\t  ")


class TestIngestionAgentParsing:
    def test_parses_valid_response(self, agent: IngestionAgent, mock_llm: MagicMock) -> None:
        mock_llm.complete.return_value = VALID_RESPONSE
        master = agent.ingest("Some resume text")

        assert len(master.experiences) == 2
        assert master.experiences[0].role == "Senior Engineer"
        assert master.experiences[1].company == "StartupX"
        assert master.personal is not None
        assert master.personal.name == "Jane Doe"
        assert master.skills is not None
        assert "Languages" in master.skills
        assert master.education is not None
        assert len(master.education) == 1
        assert master.projects is not None
        assert len(master.projects) == 1

    def test_assigns_ids_when_missing(self, agent: IngestionAgent, mock_llm: MagicMock) -> None:
        response = json.dumps(
            {
                "experiences": [
                    {
                        "role": "Engineer",
                        "company": "Corp",
                        "date": "2020-2023",
                        "bullets": ["Did things"],
                    }
                ]
            }
        )
        mock_llm.complete.return_value = response
        master = agent.ingest("Resume text")

        assert master.experiences[0].id == "exp-001"

    def test_assigns_priority_when_missing(
        self, agent: IngestionAgent, mock_llm: MagicMock
    ) -> None:
        response = json.dumps(
            {
                "experiences": [
                    {
                        "role": "Engineer",
                        "company": "Corp",
                        "date": "2020",
                        "bullets": ["Built things"],
                    }
                ]
            }
        )
        mock_llm.complete.return_value = response
        master = agent.ingest("Resume text")

        assert 0.0 <= master.experiences[0].priority <= 1.0

    def test_clamps_priority(self, agent: IngestionAgent, mock_llm: MagicMock) -> None:
        response = json.dumps(
            {
                "experiences": [
                    {
                        "id": "exp-001",
                        "role": "Engineer",
                        "company": "Corp",
                        "date": "2020",
                        "bullets": ["Built things"],
                        "priority": 1.5,
                    }
                ]
            }
        )
        mock_llm.complete.return_value = response
        master = agent.ingest("Resume text")

        assert master.experiences[0].priority == 1.0

    def test_strips_markdown_fences(self, agent: IngestionAgent, mock_llm: MagicMock) -> None:
        mock_llm.complete.return_value = "```json\n" + VALID_RESPONSE + "\n```"
        master = agent.ingest("Resume text")
        assert len(master.experiences) == 2

    def test_retries_on_first_failure(self, agent: IngestionAgent, mock_llm: MagicMock) -> None:
        mock_llm.complete.side_effect = [
            "invalid json!!!",
            VALID_RESPONSE,
        ]
        master = agent.ingest("Resume text")
        assert len(master.experiences) == 2
        assert mock_llm.complete.call_count == 2

    def test_raises_after_retry_failure(self, agent: IngestionAgent, mock_llm: MagicMock) -> None:
        mock_llm.complete.side_effect = [
            "invalid json!!!",
            "still invalid",
        ]
        with pytest.raises(IngestionError, match="after retry"):
            agent.ingest("Resume text")

    def test_no_experiences_raises(self, agent: IngestionAgent, mock_llm: MagicMock) -> None:
        mock_llm.complete.return_value = json.dumps({"experiences": []})
        with pytest.raises(IngestionError, match="No experiences"):
            agent.ingest("Resume text")

    def test_unique_ids_enforced(self, agent: IngestionAgent, mock_llm: MagicMock) -> None:
        mock_llm.complete.return_value = VALID_RESPONSE
        master = agent.ingest("Resume text")
        ids = [e.id for e in master.experiences]
        assert len(ids) == len(set(ids))
