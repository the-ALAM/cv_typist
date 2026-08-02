"""Integration tests for the CLI evaluate command."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from src.domain.exceptions import SelectionError
from src.domain.models import ParsedJD
from src.entrypoints.cli import app
from src.infra.jd_parser import JDParserAgent
from src.infra.llm import LiteLLMClient

SCORING_JSON = """{
  "technical_skills": {"score": 90, "notes": "core skills match"},
  "experience_match": {"score": 80, "notes": "related domain"},
  "behavioral_fit": {"score": 70, "notes": "culture aligned"},
  "career_alignment": {"score": 80, "notes": "builds toward goals"},
  "strengths": ["Python", "FastAPI"],
  "gaps": ["Kafka in production"],
  "recommendation": "Apply"
}"""


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


@pytest.fixture
def mock_llm_success(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        LiteLLMClient, "complete", lambda self, system, user: SCORING_JSON
    )


@pytest.fixture
def mock_llm_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fail(self, system: str, user: str) -> str:
        raise SelectionError("no api key in tests")

    monkeypatch.setattr(LiteLLMClient, "complete", _fail)


@pytest.fixture
def mock_jd_parser(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        JDParserAgent,
        "parse",
        lambda self, raw: ParsedJD(title="Backend Engineer", company="Acme Corp"),
    )


def _write_jd(tmp_path: Path, text: str) -> Path:
    jd = tmp_path / "job.txt"
    jd.write_text(text, encoding="utf-8")
    return jd


class TestEvaluateCommand:
    def test_evaluate_help(self, runner: CliRunner) -> None:
        result = runner.invoke(app, ["evaluate", "--help"])
        assert result.exit_code == 0
        assert "Evaluate a job posting" in result.output

    def test_eligibility_fail_exits_1(self, runner: CliRunner, mock_llm_failure) -> None:
        """Eligibility FAIL is a hard stop: exit 1, no scoring, no generation."""
        with runner.isolated_filesystem():
            jd = _write_jd(Path.cwd(), "Must be a US citizen. Python required.")
            result = runner.invoke(app, ["evaluate", "--jd-file", str(jd)])

        assert result.exit_code == 1
        assert "Eligibility Gate" in result.output
        assert "citizenship" in result.output
        assert "Eligibility gate FAILED" in result.output

    def test_eligibility_pass_with_citizenship_flag(self, runner: CliRunner, mock_llm_success) -> None:
        with runner.isolated_filesystem():
            jd = _write_jd(Path.cwd(), "Must be a US citizen. Python required.")
            result = runner.invoke(
                app, ["evaluate", "--jd-file", str(jd), "--citizenship", "United States"]
            )

        assert result.exit_code == 0
        assert "Eligibility Gate" in result.output
        assert "Overall score" in result.output

    def test_pass_path_prints_evaluation(self, runner: CliRunner, mock_llm_success, mock_jd_parser) -> None:
        with runner.isolated_filesystem():
            jd = _write_jd(Path.cwd(), "We welcome all applicants. Python required.")
            result = runner.invoke(app, ["evaluate", "--jd-file", str(jd)])

        assert result.exit_code == 0
        assert "Backend Engineer" in result.output
        assert "Acme Corp" in result.output
        assert "Overall score: 82/100" in result.output
        assert "Verdict: Strong Fit" in result.output
        assert "Key Strengths" in result.output
        assert "Gaps to Address" in result.output
        assert "Recommendation" in result.output
        assert "Calling the Employer" in result.output

    def test_salary_graceful_skip_when_no_data(self, runner: CliRunner, mock_llm_success, mock_jd_parser) -> None:
        with runner.isolated_filesystem():
            jd = _write_jd(Path.cwd(), "We welcome all applicants. Python required.")
            result = runner.invoke(app, ["evaluate", "--jd-file", str(jd)])

        assert result.exit_code == 0
        assert "Salary benchmark" not in result.output

    def test_salary_benchmark_when_data_present(self, runner: CliRunner, mock_llm_success, mock_jd_parser) -> None:
        with runner.isolated_filesystem():
            data = {
                "metadata": {"source": "test", "index_baseline": 100, "index_label": "Index"},
                "companies": [
                    {
                        "company": "Acme Corp",
                        "city": "Berlin",
                        "categories": {"all_employees": {"index": 108.5}},
                    }
                ],
            }
            Path("salary_data.json").write_text(json.dumps(data), encoding="utf-8")
            jd = _write_jd(Path.cwd(), "We welcome all applicants. Python required.")
            result = runner.invoke(
                app, ["evaluate", "--jd-file", str(jd), "--salary-data", "salary_data.json"]
            )

        assert result.exit_code == 0
        assert "Salary benchmark" in result.output
        assert "108.5" in result.output

    def test_quiet_suppresses_call_guidance(self, runner: CliRunner, mock_llm_success, mock_jd_parser) -> None:
        with runner.isolated_filesystem():
            jd = _write_jd(Path.cwd(), "We welcome all applicants. Python required.")
            result = runner.invoke(app, ["evaluate", "--jd-file", str(jd), "--quiet"])

        assert result.exit_code == 0
        assert "Calling the Employer" not in result.output

    def test_generate_evaluate_blocks_on_failure(self, runner: CliRunner, mock_llm_failure) -> None:
        with runner.isolated_filesystem():
            jd = _write_jd(Path.cwd(), "Must be a US citizen. Python required.")
            master = Path("master.yaml")
            master.write_text("personal:\n  name: Test\n  location: Berlin\nexperiences: []\n", encoding="utf-8")
            config = Path("config.yaml")
            config.write_text("max_pages: 1\n", encoding="utf-8")

            result = runner.invoke(
                app,
                [
                    "generate",
                    "--master",
                    str(master),
                    "--config",
                    str(config),
                    "--jd",
                    str(jd),
                    "--evaluate",
                ],
            )

        assert result.exit_code == 1
        assert "Eligibility gate FAILED" in result.output
        assert "generation blocked" in result.output
        assert "Written" not in result.output
