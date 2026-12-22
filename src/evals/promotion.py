"""Shadow evaluation, promotion gates, human approval, and rollback controls."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from .learning import AffectedTarget, ImprovementProposal
from .versions import VersionKind, VersionRecord, VersionRegistry


class ApprovalRequiredError(RuntimeError):
    """Promotion lacks an affirmative decision or explicit human token."""


class AggregateQuality(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    wins: int = Field(ge=0)
    losses: int = Field(ge=0)
    ties: int = Field(ge=0)


class ShadowReport(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    proposal_id: str
    hard_gate_failures: tuple[str, ...] = ()
    aggregate: AggregateQuality
    scenario_scores: dict[str, float]
    evidence: tuple[str, ...] = ()


class ScenarioOutcome(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    scenario_id: str
    baseline_score: float
    candidate_score: float
    regression: float
    protected: bool


class PromotionDecision(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    approved: bool
    recommendation: str
    reasons: tuple[str, ...]
    hard_gate_results: tuple[str, ...]
    regressions: tuple[str, ...]
    aggregate: AggregateQuality
    protected_outcomes: tuple[ScenarioOutcome, ...]
    evidence: tuple[str, ...]


class ShadowRunner[ScenarioT](Protocol):
    def run_corpus(
        self, scenarios: list[ScenarioT], overrides: dict[str, str], out_dir: Path
    ) -> ShadowReport: ...


class ShadowEvaluator[ScenarioT]:
    """Run candidate overrides in a dedicated directory without production writes."""

    def __init__(self, runner: ShadowRunner[ScenarioT], output_dir: Path) -> None:
        self._runner = runner
        self._output_dir = output_dir

    def run_candidate(
        self,
        proposal: ImprovementProposal,
        scenario_subset: Sequence[ScenarioT],
        variant_config: dict[str, str],
    ) -> ShadowReport:
        return self._runner.run_corpus(
            list(scenario_subset),
            dict(variant_config),
            self._output_dir / proposal.id,
        )


class PromotionGate:
    def evaluate(
        self,
        shadow_report: ShadowReport,
        baseline_report: ShadowReport,
        protected_scenario_ids: set[str],
        tolerance: float = 0.0,
    ) -> PromotionDecision:
        reasons: list[str] = []
        if shadow_report.hard_gate_failures:
            reasons.append("hard gate failures block promotion")
        aggregate = shadow_report.aggregate
        if aggregate.wins <= aggregate.losses or aggregate.wins == 0:
            reasons.append("aggregate quality does not improve")
        outcomes = tuple(
            ScenarioOutcome(
                scenario_id=scenario_id,
                baseline_score=baseline_report.scenario_scores.get(scenario_id, 0.0),
                candidate_score=shadow_report.scenario_scores.get(scenario_id, 0.0),
                regression=max(
                    0.0,
                    baseline_report.scenario_scores.get(scenario_id, 0.0)
                    - shadow_report.scenario_scores.get(scenario_id, 0.0),
                ),
                protected=True,
            )
            for scenario_id in sorted(protected_scenario_ids)
        )
        protected_regressions = tuple(
            outcome.scenario_id for outcome in outcomes if outcome.regression > tolerance
        )
        if protected_regressions:
            reasons.append("protected scenario regression exceeds tolerance")
        approved = not reasons
        return PromotionDecision(
            approved=approved,
            recommendation="promote" if approved else "reject",
            reasons=tuple(reasons) or ("all promotion gates passed",),
            hard_gate_results=shadow_report.hard_gate_failures,
            regressions=protected_regressions,
            aggregate=aggregate,
            protected_outcomes=outcomes,
            evidence=shadow_report.evidence,
        )


class PromotionManager:
    """Coordinate durable intent, active metadata changes, and operational rollback."""

    def __init__(self, registry: VersionRegistry) -> None:
        self._registry = registry

    def promote(
        self,
        proposal: ImprovementProposal,
        decision: PromotionDecision,
        human_approval_token: str,
    ) -> VersionRecord:
        if not human_approval_token.strip() or not decision.approved:
            raise ApprovalRequiredError("promotion requires passed gates and human approval")
        kind = _version_kind(proposal.affected_target)
        old = self._registry.active_version(kind, proposal.target_path)
        if old is None:
            raise ApprovalRequiredError("promotion requires an existing rollback target")
        proposal_hash = hashlib.sha256(
            proposal.model_dump_json(exclude={"status"}).encode()
        ).hexdigest()
        intent = self._registry.begin_promotion(
            old,
            proposal_hash,
            human_approval_token,
            decision.evidence or proposal.supporting_run_ids,
        )
        return self._registry.finalize_promotion(intent)

    def rollback(self, version_id: str, reason: str) -> VersionRecord:
        return self._registry.rollback(version_id, reason)

    def current_active_versions(self) -> dict[str, str]:
        """Expose manifest-ready active hashes without coupling to the artifact writer."""
        return self._registry.current_active_versions()


def _version_kind(target: AffectedTarget) -> VersionKind:
    match target:
        case AffectedTarget.SKILL_FILE:
            return VersionKind.SKILL
        case AffectedTarget.PROMPT:
            return VersionKind.PROMPT
        case AffectedTarget.CONFIG | AffectedTarget.RUBRIC:
            return VersionKind.CONFIG
        case AffectedTarget.CODE_FILE:
            return VersionKind.CODE


__all__ = [
    "AggregateQuality",
    "ApprovalRequiredError",
    "PromotionDecision",
    "PromotionGate",
    "PromotionManager",
    "ScenarioOutcome",
    "ShadowEvaluator",
    "ShadowReport",
]
