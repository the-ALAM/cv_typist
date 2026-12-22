"""Run package models — one generation run, its artifacts, and its manifest.

A ``RunPackage`` aggregates everything a generation entrypoint knows after a
run; the shared ``ArtifactWriterPort`` turns it into an atomic timestamped run
directory (see ``src/infra/run_artifacts.py``). ``GenerationRun`` is the
write result returned to callers and serialized as ``generation_manifest.json``.

Dependency rule: domain/ + Pydantic only.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator

from .models import (
    GenerationArtifact,
    GroundingFailure,
    MasterExperience,
    ResolvedContent,
    TailoredConfig,
)
from .timeline import DerivedExperienceFact


class RunStatus(StrEnum):
    """Outcome of a persisted run.

    - COMPLETE: every requested artifact was written.
    - PARTIAL: some requested companion artifact failed; written files remain.
    - FAILED: the run could not produce its primary CV artifact.
    """

    COMPLETE = "complete"
    PARTIAL = "partial"
    FAILED = "failed"


class OutputRecord(BaseModel):
    """One written file inside a run directory."""

    path: str
    sha256: str
    bytes: int


class RequestedOutputs(BaseModel):
    """Which companion outputs the caller asked for.

    The cv is always requested; companions are opt-in.
    """

    cover_letter: bool = False
    gap_report: bool = False
    review_report: bool = False
    summary: bool = False


class Telemetry(BaseModel):
    """Safe per-run telemetry recorded in the manifest.

    Raw prompt text and API keys are never included — only hashes and
    safe identity strings.
    """

    model: str | None = None
    provider: str | None = None
    prompt_hashes: list[str] = Field(default_factory=list)
    llm_call_count: int = 0
    phase_timings_ms: dict[str, float] = Field(default_factory=dict)


class RunPackage(BaseModel):
    """Typed aggregation of one generation run, input to ArtifactWriterPort.

    Everything the writer needs, nothing it doesn't: no untyped kwargs, no
    credentials, no raw prompts.
    """

    run_id: str
    master: MasterExperience
    config: TailoredConfig
    job_description: str | None = None
    artifact: GenerationArtifact
    requested_outputs: RequestedOutputs = Field(default_factory=RequestedOutputs)
    telemetry: Telemetry = Field(default_factory=Telemetry)
    resolved_content: ResolvedContent | None = None
    tailoring_plan: dict[str, Any] | None = None
    experience_fact: DerivedExperienceFact | None = None
    cover_letter_pdf_bytes: bytes | None = None
    errors: list[str] = Field(default_factory=list)

    @field_validator("run_id")
    @classmethod
    def _validate_run_id(cls, value: str) -> str:
        # Run IDs become directory-name components; keep them path-safe.
        if not value or any(c in value for c in "/\\.. \t\n"):
            raise ValueError(f"Unsafe run_id: {value!r}")
        return value


class GenerationRun(BaseModel):
    """Result of persisting a run: the manifest content + filesystem location."""

    run_id: str
    schema_version: str = "1.0"
    status: RunStatus
    run_dir: str
    created_at: str
    updated_at: str
    requested: RequestedOutputs
    outputs: list[OutputRecord] = Field(default_factory=list)
    profile_sha256: str | None = None
    jd_sha256: str | None = None
    telemetry: Telemetry = Field(default_factory=Telemetry)
    selected_source_ids: list[str] = Field(default_factory=list)
    experience_fact: dict[str, Any] | None = None
    verification_summary: dict[str, Any] | None = None
    grounding_failures: list[GroundingFailure] = Field(default_factory=list)
    skill_versions: dict[str, str] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    degradation: list[str] = Field(default_factory=list)


def utc_now_compact() -> str:
    """UTC compact timestamp ``YYYYMMDDTHHMMSSZ`` used for run dir names."""
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


__all__ = [
    "GenerationRun",
    "OutputRecord",
    "RequestedOutputs",
    "RunPackage",
    "RunStatus",
    "Telemetry",
    "utc_now_compact",
    "utc_now_iso",
]
