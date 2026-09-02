"""Strict records for live model evaluation and blinded comparisons."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

RUBRIC_DIMENSIONS = (
    "requirement_coverage",
    "evidence_specificity",
    "ordering",
    "career_narrative",
    "seniority_fit",
    "breadth_vs_myopia",
    "clarity",
    "redundancy",
    "gap_report_usefulness",
)
type RubricDimension = Literal[
    "requirement_coverage",
    "evidence_specificity",
    "ordering",
    "career_narrative",
    "seniority_fit",
    "breadth_vs_myopia",
    "clarity",
    "redundancy",
    "gap_report_usefulness",
]
type Verdict = Literal["A", "B", "tie"]


class StrictRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class VariantDescriptor(StrictRecord):
    name: str
    model: str
    optimization_level: str
    config_hash: str
    config_overrides: dict[str, str] = Field(default_factory=dict)


class LiveCallTelemetry(StrictRecord):
    provider: str
    model: str
    prompt_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    latency_ms: float = Field(ge=0)
    retries: int = Field(default=0, ge=0)
    call_index: int = Field(ge=1)
    prompt_tokens: int | None = Field(default=None, ge=0)
    completion_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)
    cost_usd: float | None = Field(default=None, ge=0)


class HardGateSummary(StrictRecord):
    passed: int = Field(ge=0)
    failed: int = Field(ge=0)
    regressions: list[str] = Field(default_factory=list)


class LiveRunRecord(StrictRecord):
    run_id: str
    scenario_id: str
    variant: VariantDescriptor
    telemetry: list[LiveCallTelemetry]
    artifact_refs: list[str]
    started_at: datetime
    completed_at: datetime
    hard_gates: HardGateSummary


class DimensionVerdict(StrictRecord):
    dimension: RubricDimension
    winner: Verdict
    evidence: list[str] = Field(min_length=1)


class BlindedMetadata(StrictRecord):
    randomized: bool = True
    identities_hidden_from_prompt: bool = True


class PairwiseComparisonRecord(StrictRecord):
    scenario_id: str
    side_a: str
    side_b: str
    judge_model: str
    dimensions: list[DimensionVerdict]
    overall_winner: Verdict | None
    blinded: BlindedMetadata = Field(default_factory=BlindedMetadata)
    valid: bool
    rejection_reason: str | None = None
