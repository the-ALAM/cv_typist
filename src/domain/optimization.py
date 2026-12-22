"""Domain contracts for bounded adversarial application optimization."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .models import GenerationArtifact, MasterExperience, ParsedJD, ResolvedContent, TailoredConfig


class OptimizeDimension(StrEnum):
    REQUIREMENT_COVERAGE = "requirement_coverage"
    EVIDENCE_SPECIFICITY = "evidence_specificity"
    GROUNDING = "grounding"
    ORDERING = "ordering"
    CAREER_NARRATIVE = "career_narrative"
    BREADTH_VS_MYOPIA = "breadth_vs_myopia"
    WRITING_QUALITY = "writing_quality"
    ATS_READABILITY = "ats_readability"
    LAYOUT = "layout"


class FindingImpact(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class CriticFinding(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(min_length=1)
    dimension: OptimizeDimension
    target_ref: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    quoted_draft_text: str = Field(min_length=1)
    issue: str = Field(min_length=1)
    suggested_fix: str = Field(min_length=1)
    impact: FindingImpact


class DefenseReason(StrEnum):
    UNSUPPORTED_CLAIM = "unsupported_claim"
    KEYWORD_STUFFING = "keyword_stuffing"
    FALSE_SPECIFICITY = "false_specificity"
    CHRONOLOGY_LOSS = "chronology_loss"
    HARMFUL_NARROWING = "harmful_narrowing"
    GROUNDING_RISK = "grounding_risk"
    NO_BENEFIT = "no_benefit"
    OTHER = "other"


class DefenseDecision(BaseModel):
    """A verdict only; extra fields forbid the defender from smuggling edits."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    finding_id: str = Field(min_length=1)
    verdict: Literal["accept", "reject"]
    reason: DefenseReason
    note: str = ""


class RevisionPatch(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    finding_id: str = Field(min_length=1)
    target_ref: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    old_string: str
    new_string: str

    @model_validator(mode="after")
    def _valid_replacement(self) -> RevisionPatch:
        if not self.old_string.strip() or not self.new_string.strip():
            raise ValueError("patch strings must be non-empty")
        if self.old_string == self.new_string:
            raise ValueError("patch strings must differ")
        return self


class RejectedPatch(BaseModel):
    model_config = ConfigDict(frozen=True)

    patch: RevisionPatch | None = None
    reason: str = Field(min_length=1)


class IterationVerdict(StrEnum):
    IMPROVED = "improved"
    REGRESSED = "regressed"
    NEUTRAL = "neutral"
    DECLINED = "declined"


class IterationResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    iteration: int = Field(ge=1)
    critique: list[CriticFinding] = Field(default_factory=list)
    defense: list[DefenseDecision] = Field(default_factory=list)
    accepted_patches: list[RevisionPatch] = Field(default_factory=list)
    rejected_patches: list[RejectedPatch] = Field(default_factory=list)
    applied: bool = False
    draft_hash: str = Field(min_length=64, max_length=64)
    metrics: dict[OptimizeDimension, float] = Field(default_factory=dict)
    verdict: IterationVerdict
    duration_s: float = Field(ge=0.0)


class OptimizedArtifactRef(BaseModel):
    model_config = ConfigDict(frozen=True)

    draft: str
    resolved_content: ResolvedContent
    artifact: GenerationArtifact


class OptimizerStatus(StrEnum):
    IMPROVED = "improved"
    DECLINED_TO_CHANGE = "declined_to_change"
    DEGRADED = "degraded"
    FAILED = "failed"


class OptimizerOutcome(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: OptimizerStatus
    best_iteration: int | None = None
    iterations: list[IterationResult] = Field(default_factory=list)
    final_artifact_ref: OptimizedArtifactRef
    degradation_note: str | None = None
    budgets_used: dict[str, int | float | str] = Field(default_factory=dict)


class OptimizerBudgets(BaseModel):
    model_config = ConfigDict(frozen=True)

    max_iterations: int = Field(default=2, ge=1, le=5)
    time_budget_s: float = Field(default=120.0, gt=0.0, le=600.0)
    role_mode: Literal["separate", "single"] = "separate"


class StandardDraftPackage(BaseModel):
    model_config = ConfigDict(frozen=True)

    draft: str
    resolved_content: ResolvedContent
    artifact: GenerationArtifact
    config: TailoredConfig
    tailoring_plan: dict
    tmp_dir: str


class JDContext(BaseModel):
    model_config = ConfigDict(frozen=True)

    parsed: ParsedJD
    raw_text: str = ""


class DerivedFacts(BaseModel):
    model_config = ConfigDict(frozen=True)

    facts: dict[str, str] = Field(default_factory=dict)


class SourceEvidence(BaseModel):
    model_config = ConfigDict(frozen=True)

    source_id: str
    text: str


class OptimizationEvidence(BaseModel):
    model_config = ConfigDict(frozen=True)

    master: MasterExperience
    sources: list[SourceEvidence] = Field(default_factory=list)
