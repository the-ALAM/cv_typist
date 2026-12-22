"""Eval scenario schema — typed, versioned, profile-safe (CVT-22.4).

Every fixture is synthetic; the loader rejects scenarios that reference
real candidate files. Deterministic assertions only — no rubric or LLM
judging in this slice.
"""

from __future__ import annotations

import re
from datetime import date as _date
from typing import Any

from pydantic import BaseModel, Field, field_validator

from ..domain.models import MasterExperience

SCHEMA_VERSION = "1.0"

# Gates the runner knows how to evaluate (see runner.py).
KNOWN_GATES = frozenset(
    {
        "timeline_total_months",
        "timeline_warnings",
        "grounding",
        "style",
        "pdf_verification",
        "pdf_verification_contact_skipped",
        "artifact_manifest",
        "artifact_manifest_degradation_recorded",
        "artifact_manifest_partial_recorded",
    }
)

_RUN_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


class GateExpectation(BaseModel):
    """One deterministic hard-gate assertion.

    ``gate`` names a runner gate; ``expect_pass`` declares the expected
    outcome (trap scenarios expect failures); ``detail_contains`` is an
    optional substring expected in the gate's failure detail.
    """

    gate: str
    expect_pass: bool = True
    detail_contains: str | None = None

    @field_validator("gate")
    @classmethod
    def _validate_gate(cls, value: str) -> str:
        if value not in KNOWN_GATES:
            raise ValueError(f"Unknown gate {value!r}; known gates: {sorted(KNOWN_GATES)}")
        return value


class TimelineExpectation(BaseModel):
    """Expected deterministic experience fact for the scenario."""

    total_months: int
    excluded_with_warnings: int = 0


class EvalScenario(BaseModel):
    """A synthetic, profile-safe evaluation scenario.

    All fixtures are inlined synthetic data. The runner never reads
    ``data/master.yaml``.
    """

    id: str
    schema_version: str = SCHEMA_VERSION
    description: str
    master: MasterExperience
    jd_text: str | None = None
    as_of: str  # ISO date injected for Present/Current resolution
    max_pages: int = Field(default=1, ge=1, le=4)
    timeline: TimelineExpectation | None = None
    expectations: list[GateExpectation] = Field(default_factory=list)
    known_traps: list[str] = Field(default_factory=list)
    protected: bool = False  # True = contains deliberately unsafe content

    @field_validator("id")
    @classmethod
    def _validate_id(cls, value: str) -> str:
        if not _RUN_ID_RE.match(value):
            raise ValueError(f"Scenario id must be kebab-case: {value!r}")
        return value

    @field_validator("schema_version")
    @classmethod
    def _validate_version(cls, value: str) -> str:
        if value != SCHEMA_VERSION:
            raise ValueError(f"Unsupported scenario schema: {value!r}")
        return value

    @field_validator("as_of")
    @classmethod
    def _validate_as_of(cls, value: str) -> str:
        try:
            _date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(f"as_of must be an ISO date (YYYY-MM-DD): {value!r}") from exc
        return value

    @field_validator("master")
    @classmethod
    def _validate_master(cls, value: MasterExperience) -> MasterExperience:
        # Profile-safety: synthetic fixtures must carry a PersonalInfo whose
        # email is clearly synthetic. Real PII must never enter the corpus.
        if (
            value.personal is not None
            and value.personal.email
            and "example.com" not in value.personal.email
        ):
            raise ValueError("Scenario fixtures must use example.com emails (synthetic data only)")
        if not value.experiences:
            raise ValueError("Scenario needs at least one experience")
        return value

    def gate(self, name: str) -> GateExpectation | None:
        for exp in self.expectations:
            if exp.gate == name:
                return exp
        return None


def scenario_from_dict(data: dict[str, Any]) -> EvalScenario:
    """Validate an untyped dict into an EvalScenario with clear errors."""
    return EvalScenario.model_validate(data)


__all__ = [
    "EvalScenario",
    "GateExpectation",
    "KNOWN_GATES",
    "SCHEMA_VERSION",
    "scenario_from_dict",
    "TimelineExpectation",
]
