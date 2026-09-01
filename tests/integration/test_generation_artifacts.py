"""Integration: CLI generate persists a CVT-24 run package."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from src.entrypoints.cli import app
from src.infra.llm import LiteLLMClient
from tests.integration.test_cli_full_workflow import RoutingFakeLLM

CLI_HERMETIC_CONFIG = """
max_pages: 2
min_font_size_pt: 8.5
"""


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


@pytest.fixture
def router_fake_llm(monkeypatch: pytest.MonkeyPatch) -> RoutingFakeLLM:
    fake = RoutingFakeLLM()
    monkeypatch.setattr(LiteLLMClient, "complete", fake.complete)
    return fake


class TestGenerateRunPackage:
    def test_generate_persists_run_package(
        self,
        runner: CliRunner,
        router_fake_llm: RoutingFakeLLM,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        config = tmp_path / "config.yaml"
        config.write_text(CLI_HERMETIC_CONFIG)
        output = tmp_path / "resume.pdf"
        runs_dir = tmp_path / "runs"
        monkeypatch.setenv("ACTE_RUNS_DIR", str(runs_dir))

        result = runner.invoke(
            app,
            [
                "generate",
                "--master",
                "data/master_example.yaml",
                "--config",
                str(config),
                "--jd",
                "data/job_description.txt",
                "--output",
                str(output),
            ],
        )
        assert result.exit_code == 0, f"generate failed:\n{result.output}"
        assert output.exists()

        # CVT-24: a timestamped run package exists with a typed manifest.
        assert runs_dir.exists()
        run_dirs = [d for d in runs_dir.iterdir() if d.is_dir()]
        assert len(run_dirs) == 1
        run_dir = run_dirs[0]
        assert (run_dir / "cv.pdf").exists()
        manifest = json.loads(
            (run_dir / "generation_manifest.json").read_text(encoding="utf-8")
        )
        assert manifest["status"] == "complete"
        assert manifest["schema_version"] == "1.0"
        assert manifest["jd_sha256"]
        assert manifest["profile_sha256"]
        # No master snapshot or credentials (AC #6).
        assert "master.json" not in {p.name for p in run_dir.iterdir()}

    def test_llm_failure_falls_back_with_degraded_warning_in_manifest(
        self,
        runner: CliRunner,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """AC #7 (CVT-20): LLM failure → deterministic fallback render with an
        explicit degraded warning persisted in the run manifest."""
        from src.infra.llm import LiteLLMClient

        def _boom(system: str, user: str) -> str:
            raise RuntimeError("LLM unavailable")

        monkeypatch.setattr(LiteLLMClient, "complete", _boom)

        config = tmp_path / "config.yaml"
        config.write_text(CLI_HERMETIC_CONFIG)
        output = tmp_path / "resume.pdf"
        runs_dir = tmp_path / "runs"
        monkeypatch.setenv("ACTE_RUNS_DIR", str(runs_dir))

        result = runner.invoke(
            app,
            [
                "generate",
                "--master",
                "data/master_example.yaml",
                "--config",
                str(config),
                "--jd",
                "data/job_description.txt",
                "--output",
                str(output),
            ],
        )
        # Fallback keeps the CLI usable: exit 0 with a rendered CV.
        assert result.exit_code == 0, f"generate failed:\n{result.output}"
        assert output.exists()

        run_dirs = [d for d in runs_dir.iterdir() if d.is_dir()]
        assert len(run_dirs) == 1
        manifest = json.loads(
            (run_dirs[0] / "generation_manifest.json").read_text(encoding="utf-8")
        )
        # Explicit degraded warning recorded (AC #7).
        assert any("Degraded run" in w for w in manifest["warnings"])
        assert manifest["degradation"], "degradation list must capture the fallback"
        assert manifest["status"] == "complete"  # fallback CV is a valid artifact
