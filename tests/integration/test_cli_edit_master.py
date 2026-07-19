"""Integration tests for CLI edit-master command."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest
from typer.testing import CliRunner

from src.entrypoints.cli import app


@pytest.fixture
def runner() -> CliRunner:
    """Create a CLI runner."""
    return CliRunner()


class TestEditMasterCommand:
    def test_edit_master_help(self, runner: CliRunner) -> None:
        """Test edit-master command help."""
        result = runner.invoke(app, ["edit-master", "--help"])
        assert result.exit_code == 0
        assert "Edit master profile" in result.output

    def test_edit_master_single_command(self, runner: CliRunner) -> None:
        """Test edit-master with single command."""
        with tempfile.TemporaryDirectory() as temp_dir:
            # Create a test master file
            master_path = Path(temp_dir) / "master.yaml"
            master_path.write_text(
                """
personal:
  name: "Test User"
experiences: []
skills: {}
""",
                encoding="utf-8",
            )

            # Run command
            result = runner.invoke(
                app,
                [
                    "edit-master",
                    "--master",
                    str(master_path),
                    "--command",
                    "Add experience at TestCorp as Developer",
                ],
            )

            assert result.exit_code == 0
            assert "Applied" in result.output

            # Verify file was updated
            content = master_path.read_text(encoding="utf-8")
            assert "Testcorp" in content  # Company name is title-cased

    def test_edit_master_invalid_command(self, runner: CliRunner) -> None:
        """Test edit-master with invalid command."""
        with tempfile.TemporaryDirectory() as temp_dir:
            master_path = Path(temp_dir) / "master.yaml"
            master_path.write_text(
                """
personal:
  name: "Test User"
experiences: []
skills: {}
""",
                encoding="utf-8",
            )

            result = runner.invoke(
                app,
                [
                    "edit-master",
                    "--master",
                    str(master_path),
                    "--command",
                    "This is not a valid command",
                ],
            )

            assert result.exit_code == 1
            assert "Error" in result.output

    def test_edit_master_add_skill(self, runner: CliRunner) -> None:
        """Test edit-master adding a skill."""
        with tempfile.TemporaryDirectory() as temp_dir:
            master_path = Path(temp_dir) / "master.yaml"
            master_path.write_text(
                """
personal:
  name: "Test User"
experiences: []
skills: {}
""",
                encoding="utf-8",
            )

            result = runner.invoke(
                app,
                [
                    "edit-master",
                    "--master",
                    str(master_path),
                    "--command",
                    "Add skill Python to languages",
                ],
            )

            assert result.exit_code == 0
            assert "Applied" in result.output

            content = master_path.read_text(encoding="utf-8")
            assert "Python" in content

    def test_edit_master_update_personal(self, runner: CliRunner) -> None:
        """Test edit-master updating personal info."""
        with tempfile.TemporaryDirectory() as temp_dir:
            master_path = Path(temp_dir) / "master.yaml"
            master_path.write_text(
                """
personal:
  name: "Test User"
experiences: []
skills: {}
""",
                encoding="utf-8",
            )

            result = runner.invoke(
                app,
                [
                    "edit-master",
                    "--master",
                    str(master_path),
                    "--command",
                    "Update name to Jane Doe",
                ],
            )

            assert result.exit_code == 0
            assert "Applied" in result.output

            content = master_path.read_text(encoding="utf-8")
            assert "Jane Doe" in content
