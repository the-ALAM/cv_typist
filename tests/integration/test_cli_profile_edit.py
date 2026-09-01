"""Integration tests for the CLI profile-edit command."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from src.entrypoints.cli import app
from src.infra import profile_loader as pl
from src.infra.master_yaml import load_master_envelope

SAMPLE_MASTER_YAML = {
    "metadata": {"version": "1.0"},
    "provenance": {
        "identity:name": "user_confirmed",
        "experience:exp-001:company": "document_ingest",
        "experience:exp-001:role": "document_ingest",
        "experience:exp-001:date": "document_ingest",
        "experience:exp-001:priority": "document_ingest",
        "experience:exp-001:keywords": "document_ingest",
        "skills:Languages:Python": "document_ingest",
    },
    "master_experience": {
        "personal": {"name": "Jane Doe"},
        "experiences": [
            {
                "id": "exp-001",
                "role": "Engineer",
                "company": "Acme",
                "date": "2020-01 – 2022-01",
                "priority": 0.9,
                "keywords": ["Python"],
                "bullets": ["Built APIs"],
            }
        ],
        "skills": {"Languages": ["Python"]},
    },
}


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


@pytest.fixture
def profile_path(tmp_path: Path) -> Path:
    path = tmp_path / "master.yaml"
    path.write_text(yaml.dump(SAMPLE_MASTER_YAML), encoding="utf-8")
    return path


class TestProfileEditCommand:
    def test_help(self, runner: CliRunner) -> None:
        result = runner.invoke(app, ["profile-edit", "--help"])
        assert result.exit_code == 0
        assert "source of truth" in result.output

    def test_validate_clean_profile(self, runner: CliRunner, profile_path: Path) -> None:
        result = runner.invoke(app, ["profile-edit", "--profile", str(profile_path), "--validate"])
        assert result.exit_code == 0
        assert "consistent" in result.output

    def test_validate_warns_on_empty_bullets(self, runner: CliRunner, profile_path: Path) -> None:
        env = load_master_envelope(profile_path)
        env.master_experience.experiences[0].bullets = []
        from src.infra.master_yaml import save_master_envelope

        save_master_envelope(env, profile_path)
        result = runner.invoke(app, ["profile-edit", "--profile", str(profile_path), "--validate"])
        assert result.exit_code == 1
        assert "no bullets" in result.output

    def test_single_command_set(self, runner: CliRunner, profile_path: Path) -> None:
        result = runner.invoke(
            app,
            [
                "profile-edit",
                "--profile",
                str(profile_path),
                "--command",
                "set identity.email x@y.com",
            ],
        )
        assert result.exit_code == 0
        envelope = load_master_envelope(profile_path)
        assert envelope.master_experience.personal.email == "x@y.com"
        assert envelope.provenance_for("identity:email") == "user_confirmed"

    def test_single_command_add_skill(self, runner: CliRunner, profile_path: Path) -> None:
        result = runner.invoke(
            app,
            [
                "profile-edit",
                "--profile",
                str(profile_path),
                "--command",
                "add skill Rust to Languages",
            ],
        )
        assert result.exit_code == 0
        envelope = load_master_envelope(profile_path)
        assert "Rust" in envelope.master_experience.skills["Languages"]

    def test_single_command_add_experience(self, runner: CliRunner, profile_path: Path) -> None:
        result = runner.invoke(
            app,
            [
                "profile-edit",
                "--profile",
                str(profile_path),
                "--command",
                "add experience FizzBuzz Co as Lead Dev",
            ],
        )
        assert result.exit_code == 0
        envelope = load_master_envelope(profile_path)
        assert any(e.company == "FizzBuzz Co" for e in envelope.master_experience.experiences)

    def test_invalid_command_exits_nonzero(self, runner: CliRunner, profile_path: Path) -> None:
        result = runner.invoke(
            app,
            [
                "profile-edit",
                "--profile",
                str(profile_path),
                "--command",
                "frobnicate the profile",
            ],
        )
        assert result.exit_code == 1
        assert "Error" in result.output
