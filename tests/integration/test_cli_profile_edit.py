"""Integration tests for the CLI profile-edit command."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from src.entrypoints.cli import app
from src.infra import profile_loader as pl

SAMPLE_PROFILE = """---
framework_version: 1.0.0
updated: 2026-08-02
---

## Identity
- **Name:** Jane Doe [source: user_confirmed]

## Experience
### exp-001 — Engineer @ Acme
- **Company:** Acme
- **Role:** Engineer
- **Date:** 2020-01 – 2022-01
- **Priority:** 0.9
- **Keywords:** Python
- **Bullets:**
  - Built APIs
  [source: document_ingest]

## Skills
### Languages
- Python
"""


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


@pytest.fixture
def profile_path(tmp_path: Path) -> Path:
    path = tmp_path / "profile.md"
    path.write_text(SAMPLE_PROFILE, encoding="utf-8")
    return path


class TestProfileEditCommand:
    def test_help(self, runner: CliRunner) -> None:
        result = runner.invoke(app, ["profile-edit", "--help"])
        assert result.exit_code == 0
        assert "single source of truth" in result.output

    def test_validate_clean_profile(self, runner: CliRunner, profile_path: Path) -> None:
        result = runner.invoke(app, ["profile-edit", "--profile", str(profile_path), "--validate"])
        assert result.exit_code == 0
        assert "consistent" in result.output

    def test_validate_warns_on_empty_bullets(
        self, runner: CliRunner, profile_path: Path
    ) -> None:
        editor = pl.load_profile(profile_path)
        editor.master.experiences[0].bullets = []
        pl.save_profile(editor, profile_path)
        result = runner.invoke(app, ["profile-edit", "--profile", str(profile_path), "--validate"])
        assert result.exit_code == 1
        assert "no bullets" in result.output

    def test_single_command_set(self, runner: CliRunner, profile_path: Path) -> None:
        result = runner.invoke(
            app,
            ["profile-edit", "--profile", str(profile_path), "--command", "set identity.email x@y.com"],
        )
        assert result.exit_code == 0
        reloaded = pl.load_profile(profile_path)
        assert reloaded.master.personal.email == "x@y.com"
        assert reloaded.source_for("identity:email") == "user_confirmed"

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
        reloaded = pl.load_profile(profile_path)
        assert "Rust" in reloaded.master.skills["Languages"]

    def test_single_command_add_experience(
        self, runner: CliRunner, profile_path: Path
    ) -> None:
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
        reloaded = pl.load_profile(profile_path)
        assert any(e.company == "FizzBuzz Co" for e in reloaded.master.experiences)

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
