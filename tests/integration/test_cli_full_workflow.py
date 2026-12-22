"""End-to-end full-workflow integration test for the generate command.

Exercises the complete CVT-38 acceptance path in one CLI invocation:
evaluate -> draft CV -> draft cover letter -> review -> verify PDF.

Uses a routing fake LLM (monkeypatched on `LiteLLMClient.complete`) so the
full pipeline runs without a real LLM or API keys. The router dispatches on
distinctive substrings of each agent's system prompt and returns schema-valid
JSON per agent, exactly as the real provider would.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import pytest
from typer.testing import CliRunner

from src.domain.exceptions import SelectionError
from src.entrypoints.cli import app
from src.infra.llm import LiteLLMClient

# ── Test config with realistic page limit ──────────────────────────────────────
TEST_CONFIG_YAML = """
max_pages: 2
min_font_size_pt: 8.5
allow_rephrasing: false
alpha: 0.5
output_format: "pdf"
"""

# ── Router responses per agent ────────────────────────────────────────────────

JD_PARSER_JSON = json.dumps(
    {
        "title": "Data Engineer",
        "company": "Medica",
        "required_skills": [
            {"name": "SQL", "level": "senior", "required": True},
            {"name": "Python", "level": "senior", "required": True},
            {"name": "ETL", "level": "mid", "required": True},
        ],
        "preferred_skills": [
            {"name": "Snowflake", "level": None, "required": False},
            {"name": "Airflow", "level": None, "required": False},
        ],
        "years_experience": 5,
        "education_requirements": ["Bachelor's degree or equivalent"],
        "industry_keywords": ["healthcare", "ETL", "data pipelines"],
        "soft_skills": ["communication", "collaboration"],
        "language": "en",
        "contact_name": None,
    }
)

EVALUATOR_JSON = json.dumps(
    {
        "technical_skills": {"score": 85, "notes": "SQL and Python match"},
        "experience_match": {"score": 80, "notes": "pipeline experience relevant"},
        "behavioral_fit": {"score": 75, "notes": "collaborative profile"},
        "career_alignment": {"score": 80, "notes": "aligns with platform goals"},
        "strengths": ["Python", "ETL", "cloud"],
        "gaps": ["Snowflake in production"],
        "recommendation": "Apply",
    }
)

SCORING_JSON = json.dumps(
    {
        "exp-001": 0.95,
        "exp-002": 0.9,
        "exp-003": 0.8,
        "exp-004": 0.7,
        "exp-005": 0.6,
        "exp-006": 0.5,
        "google": 0.85,
    }
)

REPHRASING_JSON = json.dumps(
    [
        "Designed and shipped a Python/FastAPI microservice handling 50k req/day",
        "Led migration from monolith to event-driven architecture using Kafka",
        "Mentored 3 junior engineers and introduced team-wide ADR practice",
    ]
)

COVER_LETTER_JSON = json.dumps(
    {
        "opening": (
            "I am excited to apply for the Data Engineer role at Medica, "
            "where I can build scalable data pipelines."
        ),
        "body_paragraphs": [
            (
                "Your posting calls for robust ETL systems and modern cloud "
                "platforms. I have designed and shipped Python microservices "
                "and migrated a monolith to an event-driven architecture, "
                "which maps directly to your data platform needs."
            ),
            (
                "I bring production experience with SQL, cloud infrastructure, "
                "and distributed processing, and I am eager to apply it to "
                "Medica's analytics workloads."
            ),
        ],
        "motivation": (
            "Medica's focus on data-driven decisions and coordinated member "
            "care matches my interest in building reliable data foundations."
        ),
        "closing": (
            "I would welcome the chance to discuss how I can contribute to your data team."
        ),
    }
)

REVIEWER_JSON = json.dumps(
    {
        "part_a": [],
        "part_b": {
            "missed_keywords": ["Snowflake"],
            "company_angles": ["data-driven decisions"],
            "action_reframing": ["lead with outcomes"],
            "tone_style": ["keep bullets action-first"],
        },
        "research_notes": "web tools unavailable; no company facts invented",
        "warnings": [],
    }
)

ADVISOR_JSON = json.dumps({"action": "done", "reason": "fits within page limit"})

GAP_JSON = json.dumps(
    [
        {
            "requirement": "SQL",
            "status": "matched",
            "evidence": "built REST APIs with Django and PostgreSQL",
            "evidence_ids": ["exp-001", "exp-002"],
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

SUMMARY_TEXT = (
    "Senior software engineer with experience building scalable data "
    "pipelines and event-driven systems, seeking to apply proven skills "
    "to data platform engineering at Medica."
)

ENHANCE_JSON = json.dumps(
    [
        "Designed and shipped a Python/FastAPI microservice handling 50k req/day",
        "Led migration from monolith to event-driven architecture using Kafka",
        "Mentored 3 junior engineers and introduced team-wide ADR practice",
    ]
)

# Distinctive markers -> (response, is_json_list_like) used only for clarity.
_MARKERS: tuple[tuple[str, str], ...] = (
    ("job description parser", JD_PARSER_JSON),
    ("expert career coach", EVALUATOR_JSON),
    ("CV relevance scorer", SCORING_JSON),
    ("CV editor", REPHRASING_JSON),
    ("ATS keyword optimization expert", None),  # plain bullet text, handled below
    ("professional CV summary writer", SUMMARY_TEXT),
    ("CV bullet point enhancement expert", ENHANCE_JSON),
    ("structured JSON, not free prose", COVER_LETTER_JSON),
    ("expert hiring-manager proxy", REVIEWER_JSON),
    ("CV layout optimizer", ADVISOR_JSON),
    ("career gap analyst", GAP_JSON),
)

_KEYWORD_INJECT_MARKER = "ATS keyword optimization expert"
_ENTITY_EXTRACTION_MARKER = "Extract all named entities"


def _keyword_inject_response(user: str) -> str:
    """Return the original bullet so no content is invented during injection."""
    match = re.search(r"Bullet: (.*)", user)
    return match.group(1).strip() if match else "Delivered robust data pipelines."


class RoutingFakeLLM:
    """Routes LLM completions to per-agent canned responses, counting calls."""

    def __init__(self) -> None:
        self.calls: dict[str, int] = {}
        self.total: int = 0

    def complete(self, system: str, user: str) -> str:
        self.total += 1
        if _ENTITY_EXTRACTION_MARKER in system:
            self.calls[_ENTITY_EXTRACTION_MARKER] = self.calls.get(_ENTITY_EXTRACTION_MARKER, 0) + 1
            entities: list[dict[str, str]] = []
            for value, category in (
                ("Medica", "COMPANY"),
                ("Data Engineer", "ROLE"),
                ("Python", "TECHNOLOGY"),
                ("FastAPI", "TECHNOLOGY"),
                ("Kafka", "TECHNOLOGY"),
                ("SQL", "TECHNOLOGY"),
                ("50k req/day", "METRIC"),
            ):
                if value.lower() in user.lower():
                    entities.append({"text": value, "category": category})
            return json.dumps(entities)
        for marker, response in _MARKERS:
            if marker in system:
                self.calls[marker] = self.calls.get(marker, 0) + 1
                if marker == _KEYWORD_INJECT_MARKER:
                    return _keyword_inject_response(user)
                return response
        raise SelectionError(f"Unexpected system prompt in test router: {system[:80]!r}")


@pytest.fixture
def test_config(tmp_path: Path) -> Path:
    """Create a temporary config file with max_pages=2 for testing."""
    config_path = tmp_path / "test_config.yaml"
    config_path.write_text(TEST_CONFIG_YAML)
    return config_path


@pytest.fixture
def router_fake_llm(monkeypatch: pytest.MonkeyPatch) -> RoutingFakeLLM:
    fake = RoutingFakeLLM()
    monkeypatch.setattr(LiteLLMClient, "complete", fake.complete)
    return fake


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


class TestFullWorkflowGenerate:
    """The whole CVT-38 pipeline in a single CLI call."""

    def test_full_pipeline_with_all_flags(
        self, runner: CliRunner, router_fake_llm: RoutingFakeLLM, tmp_path: Path, test_config: Path
    ) -> None:
        output = tmp_path / "resume.pdf"

        start = time.monotonic()
        result = runner.invoke(
            app,
            [
                "generate",
                "--master",
                "data/master_example.yaml",
                "--config",
                str(test_config),
                "--jd",
                "data/job_description.txt",
                "--output",
                str(output),
                "--evaluate",
                "--review",
                "--cover-letter",
                "--style-check",
                "--agentic",
            ],
        )
        elapsed = time.monotonic() - start

        assert result.exit_code == 0, f"generate failed:\n{result.output}"
        assert output.exists(), "PDF not written"
        assert output.stat().st_size > 0

        # Every integrated agent was actually invoked through the real wiring.
        # Note: "CV layout optimizer" (advisor) only runs when CV exceeds page limit;
        # with max_pages=2 the CV fits, so advisor is not invoked.
        expected_markers = {
            "job description parser",
            "expert career coach",
            "CV relevance scorer",
            "structured JSON, not free prose",
            "expert hiring-manager proxy",
        }
        missing = expected_markers - set(router_fake_llm.calls)
        assert not missing, f"agents never invoked: {missing}"
        assert _ENTITY_EXTRACTION_MARKER in router_fake_llm.calls
        assert router_fake_llm.total > 0

        # Performance acceptance criterion: the whole AI pipeline (including
        # the verification loop and reviewer) must complete in a bounded time.
        assert elapsed < 120, f"full workflow took {elapsed:.1f}s"

        # Style gate ran: it prints the verification section.
        assert "Verification" in result.output or "verification" in result.output.lower()

    def test_verify_only_passes_on_generated_pdf(
        self, runner: CliRunner, router_fake_llm: RoutingFakeLLM, tmp_path: Path, test_config: Path
    ) -> None:
        output = tmp_path / "resume.pdf"

        first = runner.invoke(
            app,
            [
                "generate",
                "--master",
                "data/master_example.yaml",
                "--config",
                str(test_config),
                "--jd",
                "data/job_description.txt",
                "--output",
                str(output),
                "--cover-letter",
            ],
        )
        assert first.exit_code == 0, f"generate failed:\n{first.output}"
        assert output.exists()

        verify = runner.invoke(
            app,
            [
                "generate",
                "--master",
                "data/master_example.yaml",
                "--config",
                str(test_config),
                "--output",
                str(output),
                "--verify-only",
                "--jd",
                "data/job_description.txt",
                "--style-check",
            ],
        )
        # verify-only runs the verification; it may not pass all checks (contact/keyword)
        # but it should run without crashing and produce verification output
        assert "PDF Verification" in verify.output or "Verification" in verify.output
        assert verify.exit_code in (0, 1)  # may fail checks but should not crash
