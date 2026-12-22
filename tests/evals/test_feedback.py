from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.domain.exceptions import ConfigError
from src.domain.feedback import (
    CandidateCorrection,
    FeedbackEvent,
    FeedbackOutcome,
    FeedbackSource,
    SystemQualityEvent,
)
from src.domain.run import GenerationRun, RequestedOutputs, RunStatus
from src.evals.storage import JsonlFeedbackStore


def _write_run(runs_dir: Path, run_id: str = "run-1") -> Path:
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
    (run_dir / "cv.pdf").write_bytes(b"pdf")
    return run_dir


def _event(run_id: str = "run-1", note: str = "useful") -> FeedbackEvent:
    return FeedbackEvent(
        run_id=run_id,
        artifact_ref="cv.pdf",
        outcome=FeedbackOutcome.ACCEPTED,
        note=note,
        source=FeedbackSource.CLI,
        actor="candidate",
    )


def test_rated_event_requires_rating() -> None:
    with pytest.raises(ValidationError, match="rating"):
        FeedbackEvent(
            run_id="run-1",
            outcome=FeedbackOutcome.RATED,
            source=FeedbackSource.API,
            actor="candidate",
        )


def test_rating_is_only_valid_for_rated_outcome() -> None:
    with pytest.raises(ValidationError, match="only valid"):
        FeedbackEvent(
            run_id="run-1",
            outcome=FeedbackOutcome.ACCEPTED,
            rating=5,
            source=FeedbackSource.API,
            actor="candidate",
        )


def test_system_quality_event_cannot_carry_correction() -> None:
    correction = CandidateCorrection(
        fact_path="identity.email",
        current_value="old@example.com",
        proposed_value="new@example.com",
        evidence="Candidate supplied the corrected address",
    )
    with pytest.raises(ValidationError, match="correction"):
        SystemQualityEvent.model_validate(
            {
                "run_id": "run-1",
                "outcome": "rejected",
                "note": "summary was generic",
                "source": "system",
                "actor": "quality-evaluator",
                "correction": correction.model_dump(mode="json"),
            }
        )


def test_edited_correction_requires_explicit_confirmation() -> None:
    correction = CandidateCorrection(
        fact_path="identity.email",
        current_value="old@example.com",
        proposed_value="new@example.com",
        evidence="Confirmed by candidate",
    )
    with pytest.raises(ValidationError, match="explicit confirmation"):
        FeedbackEvent(
            run_id="run-1",
            outcome=FeedbackOutcome.EDITED,
            correction=correction,
            source=FeedbackSource.CLI,
            actor="candidate",
        )


def test_store_rejects_invalid_run_reference(tmp_path: Path) -> None:
    store = JsonlFeedbackStore(tmp_path / "feedback", tmp_path / "runs")
    with pytest.raises(ConfigError, match="Unknown run_id"):
        store.append(_event(run_id="missing"))


def test_store_has_no_mutation_operations(tmp_path: Path) -> None:
    store = JsonlFeedbackStore(tmp_path / "feedback", tmp_path / "runs")
    assert not hasattr(store, "update")
    assert not hasattr(store, "delete")
    assert not hasattr(store, "rewrite")


def test_concurrent_appends_keep_every_jsonl_record_intact(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    _write_run(runs_dir)
    store = JsonlFeedbackStore(tmp_path / "feedback", runs_dir)

    with ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(lambda index: store.append(_event(note=f"event-{index}")), range(40)))

    events = store.read_events()
    assert len(events) == 40
    assert {event.note for event in events} == {f"event-{index}" for index in range(40)}


def test_schema_round_trip_preserves_event_type(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    _write_run(runs_dir)
    store = JsonlFeedbackStore(tmp_path / "feedback", runs_dir)
    stored = store.append(
        SystemQualityEvent(
            run_id="run-1",
            outcome=FeedbackOutcome.REJECTED,
            note="summary was generic",
            source=FeedbackSource.SYSTEM,
            actor="quality-evaluator",
            quality_target="summary",
        )
    )

    loaded = store.read_events()
    assert loaded == [stored]
    assert isinstance(loaded[0], SystemQualityEvent)


def test_read_rejects_tampered_schema_version(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    _write_run(runs_dir)
    store = JsonlFeedbackStore(tmp_path / "feedback", runs_dir)
    store.append(_event())
    line = json.loads(store.path.read_text(encoding="utf-8"))
    line["schema_version"] = "999"
    store.path.write_text(json.dumps(line) + "\n", encoding="utf-8")

    with pytest.raises(ConfigError, match="schema version"):
        store.read_events()


def test_audit_reconstruction_filters_run_and_outcome(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    _write_run(runs_dir, "run-1")
    _write_run(runs_dir, "run-2")
    store = JsonlFeedbackStore(tmp_path / "feedback", runs_dir)
    correction = CandidateCorrection(
        fact_path="identity.email",
        current_value="old@example.com",
        proposed_value="new@example.com",
        evidence="Confirmed by candidate",
    )
    store.append(
        FeedbackEvent(
            run_id="run-1",
            outcome=FeedbackOutcome.EDITED,
            correction=correction,
            source=FeedbackSource.CLI,
            actor="candidate",
            confirmed=True,
        )
    )
    store.append(_event(run_id="run-2"))

    history = store.read_events(run_id="run-1", outcome=FeedbackOutcome.EDITED)
    assert len(history) == 1
    assert isinstance(history[0], FeedbackEvent)
    assert history[0].correction == correction
