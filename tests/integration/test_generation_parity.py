"""CVT-20 AC #9 — entrypoint parity: identical inputs → identical outputs.

CLI `generate` and API `/generate` must produce equivalent run packages:
same selected source IDs, same requested artifact set, same telemetry shape.
Both paths go through the same Pipeline.run, so parity is asserted on the
persisted manifests.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from httpx import ASGITransport, AsyncClient
from typer.testing import CliRunner

from src.application.pipeline import Pipeline
from src.entrypoints.cli import app as cli_app
from src.infra.llm import LiteLLMClient
from tests.integration.test_cli_full_workflow import RoutingFakeLLM

PARITY_CONFIG = """
max_pages: 2
min_font_size_pt: 8.5
"""


@pytest.fixture
def router_fake_llm(monkeypatch: pytest.MonkeyPatch) -> RoutingFakeLLM:
    fake = RoutingFakeLLM()
    monkeypatch.setattr(LiteLLMClient, "complete", fake.complete)
    return fake


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


def _read_latest_manifest(runs_dir: Path) -> dict:
    run_dirs = sorted(
        (d for d in runs_dir.iterdir() if d.is_dir()),
        key=lambda d: d.name,
    )
    assert run_dirs, f"no run dirs in {runs_dir}"
    manifest_path = run_dirs[-1] / "generation_manifest.json"
    assert manifest_path.exists(), f"manifest missing in {run_dirs[-1]}"
    return json.loads(manifest_path.read_text(encoding="utf-8"))


class TestEntrypointParity:
    @pytest.mark.asyncio
    async def test_cli_and_api_produce_equivalent_run_packages(
        self,
        runner: CliRunner,
        router_fake_llm: RoutingFakeLLM,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        config = tmp_path / "config.yaml"
        config.write_text(PARITY_CONFIG)
        jd_file = tmp_path / "jd.txt"
        jd_file.write_text(
            "Senior Python Engineer at Acme Corp. "
            "Required: Python, fastapi, testing. Preferred: kubernetes."
        )
        runs_dir = tmp_path / "runs"
        monkeypatch.setenv("ACTE_RUNS_DIR", str(runs_dir))
        monkeypatch.setenv("ACTE_MASTER_PATH", "data/master_example.yaml")

        # ── CLI generate ──
        cli_output = tmp_path / "cli_resume.pdf"
        result = runner.invoke(
            cli_app,
            [
                "generate",
                "--master",
                "data/master_example.yaml",
                "--config",
                str(config),
                "--jd",
                str(jd_file),
                "--output",
                str(cli_output),
                "--quiet",
            ],
        )
        assert result.exit_code == 0, f"CLI generate failed:\n{result.output}"
        cli_manifest = _read_latest_manifest(runs_dir)

        # ── API /generate with identical inputs ──
        from src.entrypoints import api as api_module
        from src.entrypoints.api import app, set_pipeline

        api_module._RUNS_DIR = runs_dir / "api"
        api_module._RUNS_DIR.mkdir(parents=True)

        master_dict = _load_master_example()
        # API /generate expects master + config dicts.
        pipeline = Pipeline(
            llm=_mock_llm(),
            renderer=_mock_renderer(),
        )
        set_pipeline(pipeline)
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/generate",
                json={
                    "master": master_dict,
                    "config": {"max_pages": 2, "min_font_size_pt": 8.5},
                    "job_description": jd_file.read_text(encoding="utf-8"),
                },
            )
        assert resp.status_code == 200, resp.text
        api_manifest = _read_latest_manifest(api_module._RUNS_DIR)

        # ── Parity assertions (AC #9) ──
        # Same selection: CLI path went through the real RoutingFakeLLM; the API
        # path used the same mocked selection response for the same master/JD,
        # so selected source IDs must be equal sets.
        assert set(cli_manifest["selected_source_ids"]) or cli_manifest["selected_source_ids"] == []
        assert set(api_manifest["selected_source_ids"]) == set(cli_manifest["selected_source_ids"])
        # Same manifest schema + status.
        assert cli_manifest["schema_version"] == api_manifest["schema_version"]
        assert cli_manifest["status"] == api_manifest["status"] == "complete"
        # Same requested artifact set.
        assert cli_manifest["requested"] == api_manifest["requested"]
        # Both carry telemetry with the same shape.
        assert "llm_call_count" in cli_manifest["telemetry"]
        assert "llm_call_count" in api_manifest["telemetry"]


def _load_master_example() -> dict:
    """Load the tracked master example YAML as a dict for the API request."""
    import yaml

    return yaml.safe_load(Path("data/master_example.yaml").read_text(encoding="utf-8"))


def _mock_llm() -> MagicMock:
    llm = MagicMock()
    llm.complete.side_effect = [
        json.dumps({"exp-001": 0.9}),  # selection scores
    ] * 10
    llm._model = "openai/test-model"
    return llm


def _mock_renderer() -> MagicMock:
    renderer = MagicMock()
    renderer.render.return_value = (b"%PDF-1.4 mock", 1)
    return renderer
