from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from src.domain.run import GenerationRun, RequestedOutputs, RunStatus


@pytest.mark.asyncio
async def test_feedback_records_against_latest_chat_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from src.entrypoints.telegram_bot import feedback_command

    runs_dir = tmp_path / "runs"
    run_dir = runs_dir / "20260902T120000Z_latest"
    run_dir.mkdir(parents=True)
    manifest = GenerationRun(
        run_id="latest",
        status=RunStatus.COMPLETE,
        run_dir=str(run_dir),
        created_at="2026-09-02T12:00:00+00:00",
        updated_at="2026-09-02T12:00:00+00:00",
        requested=RequestedOutputs(),
    )
    (run_dir / "generation_manifest.json").write_text(manifest.model_dump_json())
    monkeypatch.setenv("ACTE_RUNS_DIR", str(runs_dir))
    monkeypatch.setenv("ACTE_FEEDBACK_DIR", str(tmp_path / "feedback"))

    update = AsyncMock()
    update.message.text = "/feedback 5 excellent"
    update.effective_user.id = 42
    context = AsyncMock()
    context.user_data = {"history": [{"job_id": "latest"}]}

    await feedback_command(update, context)

    event = json.loads((tmp_path / "feedback" / "events.jsonl").read_text())
    assert event["run_id"] == "latest"
    assert event["rating"] == 5
    assert event["source"] == "telegram"


@pytest.mark.asyncio
async def test_feedback_correction_requires_callback_confirmation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from src.domain.models import MasterEnvelope, MasterEnvelopeMeta, MasterExperience, PersonalInfo
    from src.entrypoints.telegram_bot import feedback_command, feedback_correction_callback
    from src.infra.master_yaml import save_master_envelope

    runs_dir = tmp_path / "runs"
    run_dir = runs_dir / "20260902T120000Z_latest"
    run_dir.mkdir(parents=True)
    manifest = GenerationRun(
        run_id="latest",
        status=RunStatus.COMPLETE,
        run_dir=str(run_dir),
        created_at="2026-09-02T12:00:00+00:00",
        updated_at="2026-09-02T12:00:00+00:00",
        requested=RequestedOutputs(),
    )
    (run_dir / "generation_manifest.json").write_text(manifest.model_dump_json())
    master = tmp_path / "master.yaml"
    save_master_envelope(
        MasterEnvelope(
            metadata=MasterEnvelopeMeta(created="2026-09-02T00:00:00+00:00"),
            master_experience=MasterExperience(
                experiences=[], personal=PersonalInfo(name="Test", email="old@example.com")
            ),
        ),
        master,
    )
    monkeypatch.setenv("ACTE_RUNS_DIR", str(runs_dir))
    monkeypatch.setenv("ACTE_FEEDBACK_DIR", str(tmp_path / "feedback"))
    monkeypatch.setenv("ACTE_MASTER_PATH", str(master))
    update = AsyncMock()
    update.message.text = (
        "/feedback correct identity.email | old@example.com | "
        "new@example.com | candidate supplied it"
    )
    context = AsyncMock()
    context.user_data = {"history": [{"job_id": "latest"}]}

    await feedback_command(update, context)
    before = master.read_bytes()
    callback = AsyncMock()
    callback.callback_query.data = "feedback_correct_reject"
    callback.callback_query.from_user.id = 42
    await feedback_correction_callback(callback, context)

    assert master.read_bytes() == before
    event = json.loads((tmp_path / "feedback" / "events.jsonl").read_text())
    assert event["confirmed"] is False
