from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest

from src.application.pipeline import serialize_review_draft
from src.application.ports import LLMClientPort, RendererPort, VerifierPort
from src.domain.models import GenerationArtifact, LayoutParams, ParsedJD, SkillRequirement
from src.domain.optimization import (
    DefenseReason,
    DerivedFacts,
    JDContext,
    OptimizationEvidence,
    OptimizerBudgets,
    OptimizerStatus,
    SourceEvidence,
    StandardDraftPackage,
)
from src.domain.verification import CheckStatus, VerificationCheck, VerificationResult
from src.infra.application_optimizer import ApplicationOptimizer
from src.infra.run_artifacts import RunArtifactWriter

DIMENSIONS = {
    "requirement_coverage": 80,
    "evidence_specificity": 80,
    "grounding": 100,
    "ordering": 80,
    "career_narrative": 80,
    "breadth_vs_myopia": 80,
    "writing_quality": 80,
    "ats_readability": 80,
    "layout": 80,
}


def _finding(old: str = "Built scalable APIs in Python", impact: str = "high") -> dict:
    return {
        "id": "f1",
        "dimension": "writing_quality",
        "target_ref": "experiences.0.bullets.0",
        "source_id": "exp-001",
        "quoted_draft_text": old,
        "issue": "Weak verb",
        "suggested_fix": "Use a stronger grounded verb",
        "impact": impact,
    }


def _decision(verdict: str = "accept", reason: str = "other") -> dict:
    return {"finding_id": "f1", "verdict": verdict, "reason": reason, "note": "checked"}


def _patch(old: str, new: str) -> dict:
    return {
        "finding_id": "f1",
        "target_ref": "experiences.0.bullets.0",
        "source_id": "exp-001",
        "old_string": old,
        "new_string": new,
    }


@pytest.fixture
def standard_package(sample_resolved, default_config, tmp_path) -> StandardDraftPackage:
    artifact = GenerationArtifact(
        pdf_bytes=b"standard",
        final_page_count=1,
        final_layout=LayoutParams(),
        resolved_content=sample_resolved,
    )
    return StandardDraftPackage(
        draft=serialize_review_draft(sample_resolved),
        resolved_content=sample_resolved,
        artifact=artifact,
        config=default_config,
        tailoring_plan={},
        tmp_dir=str(tmp_path),
    )


@pytest.fixture
def optimizer_context(sample_master) -> tuple[JDContext, DerivedFacts, OptimizationEvidence]:
    jd = JDContext(
        parsed=ParsedJD(required_skills=[SkillRequirement(name="Python")]),
        raw_text="Python role",
    )
    evidence = OptimizationEvidence(
        master=sample_master,
        sources=[SourceEvidence(source_id="exp-001", text="Built scalable APIs in Python")],
    )
    return jd, DerivedFacts(facts={"experience": "2 years"}), evidence


@pytest.fixture
def gates() -> tuple[RendererPort, VerifierPort, MagicMock]:
    renderer = MagicMock(spec=RendererPort)
    renderer.render.return_value = (b"optimized", 1)
    verifier = MagicMock(spec=VerifierPort)
    verifier.verify_pdf_output.return_value = VerificationResult(
        checks=[VerificationCheck(name="page_count", status=CheckStatus.PASSED)],
        style_checks=[VerificationCheck(name="style", status=CheckStatus.PASSED)],
    )
    grounding = MagicMock()
    return renderer, verifier, grounding


def _optimizer(llm: LLMClientPort, gates, **kwargs) -> ApplicationOptimizer:
    renderer, verifier, grounding = gates
    return ApplicationOptimizer(llm, renderer, verifier, grounding, **kwargs)


def _separate_responses(old: str, new: str, scores: dict | None = None) -> list[str]:
    metrics = scores or DIMENSIONS
    return [
        json.dumps({"findings": [_finding(old)], "metrics": metrics}),
        json.dumps({"decisions": [_decision()]}),
        json.dumps({"patches": [_patch(old, new)], "metrics": metrics}),
    ]


def test_separate_mode_converges_then_stops_without_high_impact(
    standard_package, optimizer_context, gates
) -> None:
    llm = MagicMock(spec=LLMClientPort)
    first = _separate_responses("Built scalable APIs in Python", "Architected scalable APIs in Python")
    second = [
        json.dumps({"findings": [_finding("Architected scalable APIs in Python", "medium")], "metrics": DIMENSIONS}),
        json.dumps({"decisions": [_decision()]}),
        json.dumps({"patches": [], "metrics": DIMENSIONS}),
    ]
    llm.complete.side_effect = first + second

    outcome = _optimizer(llm, gates).optimize(
        standard_package, *optimizer_context, OptimizerBudgets(role_mode="separate")
    )

    assert outcome.status == OptimizerStatus.IMPROVED
    assert outcome.best_iteration == 1
    assert len(outcome.iterations) == 2


def test_single_mode_parses_all_roles(standard_package, optimizer_context, gates) -> None:
    llm = MagicMock(spec=LLMClientPort)
    llm.complete.return_value = json.dumps(
        {
            "findings": [_finding()],
            "decisions": [_decision()],
            "patches": [_patch("Built scalable APIs in Python", "Architected scalable APIs in Python")],
            "metrics": DIMENSIONS,
        }
    )

    outcome = _optimizer(llm, gates).optimize(
        standard_package,
        *optimizer_context,
        OptimizerBudgets(max_iterations=1, role_mode="single"),
    )

    assert outcome.status == OptimizerStatus.IMPROVED
    assert llm.complete.call_count == 1


def test_regression_stops_and_retains_first_iteration(
    standard_package, optimizer_context, gates
) -> None:
    llm = MagicMock(spec=LLMClientPort)
    worse = {key: 10 for key in DIMENSIONS}
    llm.complete.side_effect = _separate_responses(
        "Built scalable APIs in Python", "Architected scalable APIs in Python"
    ) + _separate_responses("Architected scalable APIs in Python", "Led scalable APIs in Python", worse)

    outcome = _optimizer(llm, gates).optimize(
        standard_package, *optimizer_context, OptimizerBudgets(role_mode="separate")
    )

    assert outcome.best_iteration == 1
    assert outcome.iterations[-1].verdict == "regressed"
    assert "Architected" in outcome.final_artifact_ref.draft


def test_oscillation_hash_repeat_stops(standard_package, optimizer_context, gates) -> None:
    llm = MagicMock(spec=LLMClientPort)
    llm.complete.side_effect = _separate_responses(
        "Built scalable APIs in Python", "Architected scalable APIs in Python"
    ) + _separate_responses("Architected scalable APIs in Python", "Built scalable APIs in Python")

    outcome = _optimizer(llm, gates).optimize(
        standard_package, *optimizer_context, OptimizerBudgets(role_mode="separate")
    )

    assert len(outcome.iterations) == 2
    assert any("oscillation" in item.reason for item in outcome.iterations[-1].rejected_patches)


@pytest.mark.parametrize("reason", ["unsupported_claim", "keyword_stuffing"])
def test_defender_rejects_harmful_critic_advice(
    reason, standard_package, optimizer_context, gates
) -> None:
    llm = MagicMock(spec=LLMClientPort)
    llm.complete.side_effect = [
        json.dumps({"findings": [_finding()], "metrics": DIMENSIONS}),
        json.dumps({"decisions": [_decision("reject", reason)]}),
        json.dumps({"patches": [], "metrics": DIMENSIONS}),
    ]

    outcome = _optimizer(llm, gates).optimize(
        standard_package, *optimizer_context, OptimizerBudgets(max_iterations=1)
    )

    assert outcome.status == OptimizerStatus.DECLINED_TO_CHANGE
    assert outcome.iterations[0].defense[0].reason == DefenseReason(reason)


def test_ambiguous_patch_is_rejected(standard_package, optimizer_context, gates) -> None:
    duplicate = standard_package.draft + "\nBuilt scalable APIs in Python"
    package = standard_package.model_copy(update={"draft": duplicate})
    llm = MagicMock(spec=LLMClientPort)
    llm.complete.side_effect = _separate_responses(
        "Built scalable APIs in Python", "Architected scalable APIs in Python"
    )

    outcome = _optimizer(llm, gates).optimize(
        package, *optimizer_context, OptimizerBudgets(max_iterations=1)
    )

    assert outcome.status == OptimizerStatus.DECLINED_TO_CHANGE
    assert "ambiguous" in outcome.iterations[0].rejected_patches[0].reason


def test_time_budget_preserves_standard(standard_package, optimizer_context, gates) -> None:
    llm = MagicMock(spec=LLMClientPort)
    times = iter([0.0, 121.0, 121.0])

    outcome = _optimizer(llm, gates, clock=lambda: next(times)).optimize(
        standard_package, *optimizer_context, OptimizerBudgets(time_budget_s=120)
    )

    assert outcome.status == OptimizerStatus.DEGRADED
    assert outcome.final_artifact_ref.artifact.pdf_bytes == b"standard"
    assert "time budget" in (outcome.degradation_note or "")


def test_invalid_json_single_fallback_failure_preserves_standard(
    standard_package, optimizer_context, gates
) -> None:
    llm = MagicMock(spec=LLMClientPort)
    llm.complete.return_value = "not-json"

    outcome = _optimizer(llm, gates).optimize(
        standard_package,
        *optimizer_context,
        OptimizerBudgets(max_iterations=1, role_mode="single"),
    )

    assert outcome.status == OptimizerStatus.DEGRADED
    assert outcome.final_artifact_ref.draft == standard_package.draft
    assert llm.complete.call_count == 3


def test_iteration_artifact_is_persisted(
    tmp_path, standard_package, optimizer_context, gates
) -> None:
    llm = MagicMock(spec=LLMClientPort)
    llm.complete.side_effect = _separate_responses(
        "Built scalable APIs in Python", "Architected scalable APIs in Python"
    )
    writer = RunArtifactWriter(tmp_path / "runs")

    _optimizer(llm, gates, artifact_writer=writer).optimize(
        standard_package, *optimizer_context, OptimizerBudgets(max_iterations=1)
    )

    assert list(writer.runs_dir.glob("*_optimizer/iteration-1.json"))
