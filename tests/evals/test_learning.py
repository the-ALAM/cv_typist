from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.evals.learning import (
    FailureCategory,
    FailureRecord,
    ProposalStatus,
    build_proposals,
    classify_failure,
    cluster_failures,
)
from src.evals.runner import GateResult


@pytest.mark.parametrize(
    ("gate", "detail", "expected"),
    [
        ("timeline_total_months", "wrong date range", FailureCategory.DATE),
        ("derived_facts", "experience total mismatch", FailureCategory.FACT),
        ("grounding", "unsupported claim", FailureCategory.GROUNDING),
        ("pdf_verification", "keyword coverage low", FailureCategory.SELECTION_ORDER),
        ("style", "cliche detected", FailureCategory.COPY),
        ("pdf_verification", "page limit exceeded", FailureCategory.LAYOUT),
        ("telegram_delivery", "interface response malformed", FailureCategory.INTERFACE),
        ("artifact_manifest", "failed to persist output", FailureCategory.PERSISTENCE),
        ("generation", "provider connection unavailable", FailureCategory.PROVIDER),
        ("latency", "timeout exceeded", FailureCategory.TIMEOUT),
    ],
)
def test_classify_failure_covers_control_plane_categories(
    gate: str,
    detail: str,
    expected: FailureCategory,
) -> None:
    failure = GateResult("run-1", gate, False, True, None, detail)

    assert classify_failure(failure) is expected


def test_cluster_failures_only_returns_repeated_categories() -> None:
    first_seen = datetime(2026, 9, 1, tzinfo=UTC)
    failures = [
        FailureRecord(
            run_id="run-1",
            gate="grounding",
            detail="unsupported metric",
            observed_at=first_seen,
        ),
        FailureRecord(
            run_id="run-2",
            gate="grounding",
            detail="invented claim",
            observed_at=first_seen + timedelta(hours=1),
        ),
        FailureRecord(
            run_id="run-3",
            gate="style",
            detail="em-dash",
            observed_at=first_seen,
        ),
    ]

    clusters = cluster_failures(failures)

    assert len(clusters) == 1
    assert clusters[0].category is FailureCategory.GROUNDING
    assert clusters[0].occurrences == 2
    assert clusters[0].supporting_run_ids == ("run-1", "run-2")
    assert clusters[0].first_seen == first_seen
    assert clusters[0].last_seen == first_seen + timedelta(hours=1)


def test_proposal_cites_runs_names_target_and_remains_draft(tmp_path: Path) -> None:
    production_path = tmp_path / "skills" / "grounding.md"
    production_path.parent.mkdir()
    production_path.write_text("production", encoding="utf-8")
    observed_at = datetime(2026, 9, 1, tzinfo=UTC)
    clusters = cluster_failures(
        [
            FailureRecord(
                run_id="run-1",
                gate="grounding",
                detail="unsupported metric",
                observed_at=observed_at,
            ),
            FailureRecord(
                run_id="run-2",
                gate="grounding",
                detail="invented claim",
                observed_at=observed_at,
            ),
        ]
    )

    [proposal] = build_proposals(clusters, max_per_category=1)

    assert proposal.status is ProposalStatus.DRAFT
    assert proposal.affected_target.value == "skill_file"
    assert proposal.target_path == "skills/grounding.md"
    assert proposal.supporting_run_ids == ("run-1", "run-2")
    assert production_path.read_text(encoding="utf-8") == "production"
    with pytest.raises(ValidationError):
        proposal.status = ProposalStatus.PROMOTED
