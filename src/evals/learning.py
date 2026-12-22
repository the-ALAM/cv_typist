"""Deterministic failure classification, clustering, and proposal generation."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime
from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field


class FailureCategory(StrEnum):
    DATE = "date"
    FACT = "fact"
    GROUNDING = "grounding"
    SELECTION_ORDER = "selection_order"
    COPY = "copy"
    LAYOUT = "layout"
    INTERFACE = "interface"
    PERSISTENCE = "persistence"
    PROVIDER = "provider"
    TIMEOUT = "timeout"


class ProposalStatus(StrEnum):
    DRAFT = "draft"
    SHADOW = "shadow"
    PROMOTED = "promoted"
    REJECTED = "rejected"
    ROLLED_BACK = "rolled_back"


class AffectedTarget(StrEnum):
    CODE_FILE = "code_file"
    SKILL_FILE = "skill_file"
    PROMPT = "prompt"
    RUBRIC = "rubric"
    CONFIG = "config"


class FailureLike(Protocol):
    scenario_id: str
    gate: str
    actual_detail: str


class FailureRecord(BaseModel):
    """Normalized failed observation accepted by the learning pipeline."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str = Field(min_length=1)
    gate: str = Field(min_length=1)
    detail: str
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class FailureCluster(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    category: FailureCategory
    occurrences: int = Field(ge=2)
    supporting_run_ids: tuple[str, ...]
    sample_evidence: tuple[str, ...]
    first_seen: datetime
    last_seen: datetime


class ImprovementProposal(BaseModel):
    """Immutable recommendation that can only be applied by promotion controls."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    version: int = Field(ge=1)
    created_at: datetime
    clusters: tuple[FailureCluster, ...]
    supporting_run_ids: tuple[str, ...]
    affected_target: AffectedTarget
    target_path: str
    proposed_change: str
    rationale: str
    status: ProposalStatus = ProposalStatus.DRAFT


_CATEGORY_KEYWORDS: tuple[tuple[FailureCategory, tuple[str, ...]], ...] = (
    (FailureCategory.TIMEOUT, ("timeout", "timed out", "latency", "deadline")),
    (FailureCategory.PROVIDER, ("provider", "connection", "rate limit", "model unavailable")),
    (FailureCategory.PERSISTENCE, ("persist", "manifest", "artifact", "storage", "write failed")),
    (FailureCategory.INTERFACE, ("interface", "telegram", " api ", " cli ", "response malformed")),
    (FailureCategory.LAYOUT, ("page", "layout", "font", "margin", "overflow")),
    (FailureCategory.SELECTION_ORDER, ("keyword", "selection", "ordering", "source order")),
    (FailureCategory.COPY, ("style", "copy", "cliche", "em-dash", "clarity")),
    (FailureCategory.GROUNDING, ("grounding", "unsupported", "invented", "hallucination")),
    (FailureCategory.DATE, ("timeline", "date", "chronology", "present", "month")),
    (FailureCategory.FACT, ("fact", "experience total", "provenance", "derived")),
)

_TARGETS: dict[FailureCategory, tuple[AffectedTarget, str]] = {
    FailureCategory.DATE: (AffectedTarget.CODE_FILE, "src/application/candidate_facts.py"),
    FailureCategory.FACT: (AffectedTarget.CODE_FILE, "src/application/candidate_facts.py"),
    FailureCategory.GROUNDING: (AffectedTarget.SKILL_FILE, "skills/grounding.md"),
    FailureCategory.SELECTION_ORDER: (AffectedTarget.SKILL_FILE, "skills/selection.md"),
    FailureCategory.COPY: (AffectedTarget.SKILL_FILE, "skills/03-writing-style.md"),
    FailureCategory.LAYOUT: (AffectedTarget.CONFIG, "layout"),
    FailureCategory.INTERFACE: (AffectedTarget.CODE_FILE, "src/entrypoints"),
    FailureCategory.PERSISTENCE: (AffectedTarget.CODE_FILE, "src/infra/run_artifacts.py"),
    FailureCategory.PROVIDER: (AffectedTarget.CONFIG, "provider"),
    FailureCategory.TIMEOUT: (AffectedTarget.CONFIG, "timeouts"),
}


def classify_failure(failure: FailureLike | FailureRecord) -> FailureCategory:
    """Classify a failed gate or normalized record using stable keyword precedence."""
    if isinstance(failure, FailureRecord):
        text = f"{failure.gate} {failure.detail}".lower()
    else:
        text = f"{failure.gate} {failure.actual_detail}".lower()
    for category, keywords in _CATEGORY_KEYWORDS:
        if any(keyword in text for keyword in keywords):
            return category
    return FailureCategory.FACT


def cluster_failures(
    failures: Sequence[FailureLike | FailureRecord], min_occurrences: int = 2
) -> list[FailureCluster]:
    """Group repeated failures by category while retaining cited evidence."""
    grouped: dict[FailureCategory, list[FailureRecord]] = defaultdict(list)
    for failure in failures:
        record = (
            failure
            if isinstance(failure, FailureRecord)
            else FailureRecord(
                run_id=failure.scenario_id,
                gate=failure.gate,
                detail=failure.actual_detail,
            )
        )
        grouped[classify_failure(record)].append(record)
    clusters = []
    for category in FailureCategory:
        records = grouped[category]
        if len(records) < min_occurrences:
            continue
        ordered = sorted(records, key=lambda item: (item.observed_at, item.run_id))
        clusters.append(
            FailureCluster(
                category=category,
                occurrences=len(ordered),
                supporting_run_ids=tuple(dict.fromkeys(item.run_id for item in ordered)),
                sample_evidence=tuple(item.detail for item in ordered[:3]),
                first_seen=ordered[0].observed_at,
                last_seen=ordered[-1].observed_at,
            )
        )
    return clusters


def build_proposals(
    clusters: Sequence[FailureCluster], max_per_category: int = 1
) -> list[ImprovementProposal]:
    """Build draft-only proposals; this function performs no file writes."""
    proposals: list[ImprovementProposal] = []
    counts: dict[FailureCategory, int] = defaultdict(int)
    for cluster in clusters:
        if counts[cluster.category] >= max_per_category:
            continue
        counts[cluster.category] += 1
        target, path = _TARGETS[cluster.category]
        fingerprint = "|".join((cluster.category, *cluster.supporting_run_ids, path))
        proposal_id = f"proposal-{hashlib.sha256(fingerprint.encode()).hexdigest()[:12]}"
        proposals.append(
            ImprovementProposal(
                id=proposal_id,
                version=counts[cluster.category],
                created_at=cluster.last_seen,
                clusters=(cluster,),
                supporting_run_ids=cluster.supporting_run_ids,
                affected_target=target,
                target_path=path,
                proposed_change=f"Address repeated {cluster.category.value} failures in {path}",
                rationale=f"{cluster.occurrences} failures recur across cited evaluation runs",
            )
        )
    return proposals


__all__ = [
    "AffectedTarget",
    "FailureCategory",
    "FailureCluster",
    "FailureRecord",
    "ImprovementProposal",
    "ProposalStatus",
    "build_proposals",
    "classify_failure",
    "cluster_failures",
]
