from __future__ import annotations

from pathlib import Path

import pytest

from src.domain.exceptions import ConfigError
from src.domain.feedback import CandidateCorrection, FeedbackSource
from src.domain.models import MasterEnvelope, MasterEnvelopeMeta, MasterExperience, PersonalInfo
from src.domain.run import GenerationRun, RequestedOutputs, RunStatus
from src.domain.services.master_profile_service import MasterProfileService
from src.evals.feedback import CorrectionDecision, FeedbackService
from src.evals.storage import JsonlFeedbackStore
from src.infra.master_yaml import load_master_envelope, save_master_envelope


def _write_run(runs_dir: Path, run_id: str = "run-1") -> None:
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
    (run_dir / "generation_manifest.json").write_text(
        manifest.model_dump_json(), encoding="utf-8"
    )


def _service(tmp_path: Path) -> tuple[FeedbackService, Path, JsonlFeedbackStore]:
    master_path = tmp_path / "data" / "master.yaml"
    save_master_envelope(
        MasterEnvelope(
            metadata=MasterEnvelopeMeta(created="2026-09-01T00:00:00+00:00"),
            provenance={"identity:email": "document_ingest"},
            master_experience=MasterExperience(
                experiences=[],
                personal=PersonalInfo(name="Test User", email="old@example.com"),
            ),
        ),
        master_path,
    )
    runs_dir = tmp_path / "runs"
    _write_run(runs_dir)
    store = JsonlFeedbackStore(tmp_path / "feedback", runs_dir)
    service = FeedbackService(
        store=store,
        master_path=master_path,
        profile_service=MasterProfileService(),
    )
    return service, master_path, store


def _correction() -> CandidateCorrection:
    return CandidateCorrection(
        fact_path="identity.email",
        current_value="old@example.com",
        proposed_value="new@example.com",
        evidence="Candidate supplied the corrected address",
    )


def test_confirmed_correction_previews_then_updates_master_and_audit(tmp_path: Path) -> None:
    service, master_path, store = _service(tmp_path)
    preview = service.preview_correction(_correction())
    original = load_master_envelope(master_path)

    event = service.record_correction(
        run_id="run-1",
        preview=preview,
        decision=CorrectionDecision.CONFIRM,
        source=FeedbackSource.CLI,
        actor="candidate",
        audit={"channel_message_id": "42"},
    )

    updated = load_master_envelope(master_path)
    assert preview.rendered_before == "identity.email: old@example.com"
    assert preview.rendered_after == "identity.email: new@example.com"
    assert original.master_experience.personal.email == "old@example.com"
    assert updated.master_experience.personal.email == "new@example.com"
    assert updated.provenance_for("identity:email") == "user_confirmed"
    assert updated.metadata.updated is not None
    assert event.confirmed is True
    assert event.audit == {"channel_message_id": "42"}
    assert store.read_events(run_id="run-1") == [event]


def test_rejected_correction_appends_event_without_touching_master(tmp_path: Path) -> None:
    service, master_path, store = _service(tmp_path)
    before = master_path.read_bytes()

    event = service.record_correction(
        run_id="run-1",
        preview=service.preview_correction(_correction()),
        decision=CorrectionDecision.REJECT,
        source=FeedbackSource.TELEGRAM,
        actor="candidate",
    )

    assert master_path.read_bytes() == before
    assert event.confirmed is False
    assert event.outcome.value == "rejected"
    assert store.read_events() == [event]


def test_invalid_run_fails_before_master_write(tmp_path: Path) -> None:
    service, master_path, _ = _service(tmp_path)
    before = master_path.read_bytes()

    with pytest.raises(ConfigError, match="Unknown run_id"):
        service.record_correction(
            run_id="missing",
            preview=service.preview_correction(_correction()),
            decision=CorrectionDecision.CONFIRM,
            source=FeedbackSource.API,
            actor="candidate",
        )

    assert master_path.read_bytes() == before
