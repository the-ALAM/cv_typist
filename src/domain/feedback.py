"""Immutable user-feedback and candidate-correction domain events."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

type AuditMetadata = dict[str, JsonValue]


class FeedbackOutcome(StrEnum):
    """User-observable outcome recorded against a generation run."""

    ACCEPTED = "accepted"
    REJECTED = "rejected"
    EDITED = "edited"
    RATED = "rated"
    REPORTED_ERROR = "reported_error"


class FeedbackSource(StrEnum):
    """Adapter or subsystem that captured the feedback."""

    CLI = "cli"
    TELEGRAM = "telegram"
    API = "api"
    SYSTEM = "system"


class CandidateCorrection(BaseModel):
    """A proposed candidate fact change that always needs confirmation."""

    model_config = ConfigDict(frozen=True)

    fact_path: str = Field(min_length=1)
    current_value: JsonValue
    proposed_value: JsonValue
    evidence: str = Field(min_length=1)
    requires_confirmation: Literal[True] = True


class CorrectionPreview(BaseModel):
    """Structured before/after presentation for a candidate correction."""

    model_config = ConfigDict(frozen=True)

    correction: CandidateCorrection
    rendered_before: str
    rendered_after: str


class FeedbackEvent(BaseModel):
    """Immutable candidate feedback, optionally carrying a factual correction."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    event_type: Literal["candidate_feedback"] = "candidate_feedback"
    schema_version: Literal["1.0"] = "1.0"
    id: UUID = Field(default_factory=uuid4)
    run_id: str = Field(min_length=1)
    artifact_ref: str | None = None
    outcome: FeedbackOutcome
    rating: int | None = Field(default=None, ge=1, le=5)
    target_path: str | None = None
    note: str = ""
    correction: CandidateCorrection | None = None
    confirmed: bool | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    source: FeedbackSource
    actor: str = Field(min_length=1)
    provenance: str = "user_feedback"
    audit: AuditMetadata = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_event(self) -> FeedbackEvent:
        if self.outcome is FeedbackOutcome.RATED and self.rating is None:
            raise ValueError("rated feedback requires a rating from 1 to 5")
        if self.outcome is not FeedbackOutcome.RATED and self.rating is not None:
            raise ValueError("rating is only valid for rated feedback")
        correction_outcomes = {FeedbackOutcome.EDITED, FeedbackOutcome.REJECTED}
        if self.correction is not None and self.outcome not in correction_outcomes:
            raise ValueError("correction is only valid for edited or rejected feedback")
        if (
            self.correction is not None
            and self.outcome is FeedbackOutcome.EDITED
            and self.confirmed is not True
        ):
            raise ValueError("edited correction requires explicit confirmation")
        if (
            self.correction is not None
            and self.outcome is FeedbackOutcome.REJECTED
            and self.confirmed is not False
        ):
            raise ValueError("rejected correction requires an explicit rejection")
        if self.confirmed is True and self.outcome is not FeedbackOutcome.EDITED:
            raise ValueError("only edited feedback can confirm a correction")
        if self.artifact_ref is not None:
            path = PurePosixPath(self.artifact_ref)
            if path.is_absolute() or ".." in path.parts or self.artifact_ref == "":
                raise ValueError("artifact_ref must be a relative path inside the run package")
        return self


class SystemQualityEvent(BaseModel):
    """Evaluation-only quality signal that cannot represent candidate facts."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    event_type: Literal["system_quality"] = "system_quality"
    schema_version: Literal["1.0"] = "1.0"
    id: UUID = Field(default_factory=uuid4)
    run_id: str = Field(min_length=1)
    artifact_ref: str | None = None
    outcome: FeedbackOutcome
    rating: int | None = Field(default=None, ge=1, le=5)
    target_path: str | None = None
    note: str = ""
    quality_target: str = Field(min_length=1)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    source: FeedbackSource = FeedbackSource.SYSTEM
    actor: str = Field(min_length=1)
    provenance: str = "system_evaluation"
    audit: AuditMetadata = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_event(self) -> SystemQualityEvent:
        if self.outcome is FeedbackOutcome.RATED and self.rating is None:
            raise ValueError("rated feedback requires a rating from 1 to 5")
        if self.outcome is not FeedbackOutcome.RATED and self.rating is not None:
            raise ValueError("rating is only valid for rated feedback")
        if self.artifact_ref is not None:
            path = PurePosixPath(self.artifact_ref)
            if path.is_absolute() or ".." in path.parts or self.artifact_ref == "":
                raise ValueError("artifact_ref must be a relative path inside the run package")
        return self


StoredFeedbackEvent = Annotated[
    FeedbackEvent | SystemQualityEvent,
    Field(discriminator="event_type"),
]


__all__ = [
    "AuditMetadata",
    "CandidateCorrection",
    "CorrectionPreview",
    "FeedbackEvent",
    "FeedbackOutcome",
    "FeedbackSource",
    "JsonValue",
    "StoredFeedbackEvent",
    "SystemQualityEvent",
]
