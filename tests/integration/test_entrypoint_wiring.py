from __future__ import annotations

import json
import re
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from typer.testing import CliRunner

from src.domain.run import GenerationRun, RequestedOutputs, RunStatus
from src.entrypoints import api as api_module
from src.entrypoints.cli import app


def _write_run(runs_dir: Path, run_id: str) -> None:
    run_dir = runs_dir / f"20260902T120000Z_{run_id}"
    run_dir.mkdir(parents=True)
    manifest = GenerationRun(
        run_id=run_id,
        status=RunStatus.COMPLETE,
        run_dir=str(run_dir),
        created_at="2026-09-02T12:00:00+00:00",
        updated_at="2026-09-02T12:00:00+00:00",
        requested=RequestedOutputs(),
    )
    (run_dir / "generation_manifest.json").write_text(manifest.model_dump_json())


def test_generate_help_exposes_optimize_flag() -> None:
    result = CliRunner().invoke(app, ["generate", "--help"])
    output = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", result.output)
    assert result.exit_code == 0
    assert "--optimize" in output


def test_api_generate_optimization_level_reaches_pipeline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fastapi.testclient import TestClient

    pipeline = MagicMock()
    pipeline.run.return_value.pdf_bytes = b"%PDF"
    pipeline.run.return_value.final_page_count = 1
    api_module.set_pipeline(pipeline)
    api_module._RUNS_DIR = tmp_path / "runs"
    monkeypatch.setattr(api_module, "_write_history", MagicMock())
    master = {"experiences": []}

    response = TestClient(api_module.app).post(
        "/generate",
        json={
            "master": master,
            "config": {},
            "job_description": None,
            "optimization_level": "optimize",
        },
    )

    assert response.status_code == 200
    config = pipeline.run.call_args.args[2]
    assert config.optimization_level == "optimize"


def test_feedback_command_records_real_event(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    feedback_dir = tmp_path / "feedback"
    _write_run(runs_dir, "run-1")

    result = CliRunner().invoke(
        app,
        [
            "feedback",
            "--run-id",
            "run-1",
            "--outcome",
            "accepted",
            "--note",
            "useful",
            "--runs-dir",
            str(runs_dir),
            "--feedback-dir",
            str(feedback_dir),
        ],
    )

    assert result.exit_code == 0, result.output
    event = json.loads((feedback_dir / "events.jsonl").read_text())
    assert event["run_id"] == "run-1"
    assert event["outcome"] == "accepted"


def test_feedback_correction_rejects_without_changing_master(tmp_path: Path) -> None:
    from src.domain.models import MasterEnvelope, MasterEnvelopeMeta, MasterExperience, PersonalInfo
    from src.infra.master_yaml import save_master_envelope

    runs_dir = tmp_path / "runs"
    feedback_dir = tmp_path / "feedback"
    master = tmp_path / "master.yaml"
    _write_run(runs_dir, "run-2")
    save_master_envelope(
        MasterEnvelope(
            metadata=MasterEnvelopeMeta(created="2026-09-02T00:00:00+00:00"),
            master_experience=MasterExperience(
                experiences=[], personal=PersonalInfo(name="Test User", email="old@example.com")
            ),
        ),
        master,
    )
    before = master.read_bytes()

    result = CliRunner().invoke(
        app,
        [
            "feedback",
            "correct",
            "--run-id",
            "run-2",
            "--fact-path",
            "identity.email",
            "--current",
            "old@example.com",
            "--proposed",
            "new@example.com",
            "--evidence",
            "candidate supplied it",
            "--master",
            str(master),
            "--runs-dir",
            str(runs_dir),
            "--feedback-dir",
            str(feedback_dir),
        ],
        input="n\n",
    )

    assert result.exit_code == 0, result.output
    assert "Before:" in result.output and "After:" in result.output
    assert master.read_bytes() == before
