"""Integration tests for the CLI add-template command.

Uses a fake compile command (``cp {file} out.pdf``) so no Typst/LaTeX binary
is required in the test environment.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest
from typer.testing import CliRunner

from src.entrypoints.cli import app

FAKE_COMPILE = "cp {file} out.pdf"
SOURCE_TYP = """\
#set document(title: "[NAME]")
#set page(paper: "us-letter")
[PHONE_NUMBER]
"""


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


class TestAddTemplate:
    def test_help(self, runner: CliRunner) -> None:
        result = runner.invoke(app, ["add-template", "--help"])
        assert result.exit_code == 0
        assert "Register a template" in result.output

    def test_registers_template_with_manifest_and_source(
        self, runner: CliRunner, tmp_path: Path
    ) -> None:
        source = tmp_path / "main.typ"
        source.write_text(SOURCE_TYP, encoding="utf-8")
        templates_dir = tmp_path / "templates"

        result = runner.invoke(
            app,
            [
                "add-template",
                "--source",
                str(source),
                "--name",
                "ats",
                "--compile-cmd",
                FAKE_COMPILE,
                "--style-rule",
                "bullet font must match body font=required: Typst",
                "--pitfall",
                "orphaned entry titles need a hanging indent",
                "--page-limit",
                "2",
                "--redact",
                "Jane Doe=NAME",
                "--templates-dir",
                str(templates_dir),
            ],
        )

        assert result.exit_code == 0, result.output
        assert "Test compile OK" in result.output
        assert "Registered template" in result.output

        manifest_path = templates_dir / "ats" / "manifest.toml"
        assert manifest_path.is_file()
        with manifest_path.open("rb") as fh:
            manifest = tomllib.load(fh)
        assert manifest["name"] == "ats"
        assert manifest["compile_cmd"] == FAKE_COMPILE
        assert manifest["source_ext"] == ".typ"
        assert manifest["page_limit"] == 2
        assert manifest["known_pitfalls"] == ["orphaned entry titles need a hanging indent"]
        assert manifest["style_rules"]["bullet font must match body font"] == "required: Typst"

        saved_source = (templates_dir / "ats" / "main.typ").read_text(encoding="utf-8")
        assert "[NAME]" in saved_source
        assert "Jane Doe" not in saved_source

    def test_default_compile_cmd_by_extension(self, runner: CliRunner, tmp_path: Path) -> None:
        source = tmp_path / "main.typ"
        source.write_text(SOURCE_TYP, encoding="utf-8")
        templates_dir = tmp_path / "templates"

        result = runner.invoke(
            app,
            [
                "add-template",
                "--source",
                str(source),
                "--name",
                "default-typ",
                "--templates-dir",
                str(templates_dir),
            ],
        )

        assert result.exit_code == 0, result.output
        manifest_path = templates_dir / "default-typ" / "manifest.toml"
        assert manifest_path.is_file()
        with manifest_path.open("rb") as fh:
            manifest = tomllib.load(fh)
        assert manifest["compile_cmd"] == "typst compile {file}"

    def test_test_compile_failure_exits_1(self, runner: CliRunner, tmp_path: Path) -> None:
        source = tmp_path / "main.typ"
        source.write_text(SOURCE_TYP, encoding="utf-8")
        templates_dir = tmp_path / "templates"

        result = runner.invoke(
            app,
            [
                "add-template",
                "--source",
                str(source),
                "--name",
                "broken",
                "--compile-cmd",
                "false {file}",
                "--templates-dir",
                str(templates_dir),
            ],
        )

        assert result.exit_code == 1
        assert "Test compile FAILED" in result.output
        assert not (templates_dir / "broken").exists()

    def test_config_active_template_written(self, runner: CliRunner, tmp_path: Path) -> None:
        source = tmp_path / "main.typ"
        source.write_text(SOURCE_TYP, encoding="utf-8")
        config = tmp_path / "config.yaml"
        config.write_text("max_pages: 1\n", encoding="utf-8")
        templates_dir = tmp_path / "templates"

        result = runner.invoke(
            app,
            [
                "add-template",
                "--source",
                str(source),
                "--name",
                "active-ats",
                "--compile-cmd",
                FAKE_COMPILE,
                "--config",
                str(config),
                "--templates-dir",
                str(templates_dir),
            ],
        )

        assert result.exit_code == 0, result.output
        config_text = config.read_text(encoding="utf-8")
        assert "active_template" in config_text
        assert "active-ats" in config_text
