"""Blinded pairwise judging with strict evidence-bearing verdicts."""

from __future__ import annotations

import json
import random
import re
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from ..domain.exceptions import SelectionError
from .live_models import (
    RUBRIC_DIMENSIONS,
    BlindedMetadata,
    DimensionVerdict,
    PairwiseComparisonRecord,
    Verdict,
)


class LLMClient(Protocol):
    def complete(self, system: str, user: str) -> str: ...


class _JudgePayload(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    dimensions: list[DimensionVerdict] = Field(min_length=len(RUBRIC_DIMENSIONS))
    overall_winner: Verdict

    @model_validator(mode="after")
    def complete_rubric(self) -> _JudgePayload:
        dimensions = [verdict.dimension for verdict in self.dimensions]
        if len(dimensions) != len(set(dimensions)) or set(dimensions) != set(RUBRIC_DIMENSIONS):
            raise ValueError("judge verdict must contain every rubric dimension exactly once")
        if any(not citation.strip() for verdict in self.dimensions for citation in verdict.evidence):
            raise ValueError("every rubric verdict needs concrete artifact evidence")
        return self


def assert_distinct_judge(generator_models: set[str], judge_model: str) -> None:
    """Reject a promotion decision where one model judges only itself."""
    if generator_models == {judge_model}:
        raise SelectionError("promotion judging requires a distinct judge model")


class PairwiseJudge:
    def __init__(
        self,
        llm: LLMClient,
        judge_model: str,
        rng: random.Random | None = None,
    ) -> None:
        self._llm = llm
        self._judge_model = judge_model
        self._rng = rng or random.SystemRandom()

    def compare(
        self,
        scenario_id: str,
        left_identity: str,
        right_identity: str,
        left_artifact: str,
        right_artifact: str,
    ) -> PairwiseComparisonRecord:
        """Randomize artifacts, hide identities, and parse a strict judge verdict."""
        swapped = bool(self._rng.randrange(2))
        side_a = right_identity if swapped else left_identity
        side_b = left_identity if swapped else right_identity
        artifact_a = right_artifact if swapped else left_artifact
        artifact_b = left_artifact if swapped else right_artifact
        system = (
            "Compare two anonymized CV artifacts. Return JSON only with dimensions and "
            "overall_winner. winner values are A, B, or tie. Every dimension requires a "
            "non-empty evidence array containing quoted artifact text or a check id. "
            f"Dimensions: {', '.join(RUBRIC_DIMENSIONS)}."
        )
        user = f"SCENARIO: {scenario_id}\n\nARTIFACT A:\n{artifact_a}\n\nARTIFACT B:\n{artifact_b}"
        try:
            response = self._llm.complete(system=system, user=user)
            payload = _JudgePayload.model_validate_json(_strip_fences(response))
        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            return PairwiseComparisonRecord(
                scenario_id=scenario_id,
                side_a=side_a,
                side_b=side_b,
                judge_model=self._judge_model,
                dimensions=[],
                overall_winner=None,
                blinded=BlindedMetadata(),
                valid=False,
                rejection_reason=str(exc),
            )
        return PairwiseComparisonRecord(
            scenario_id=scenario_id,
            side_a=side_a,
            side_b=side_b,
            judge_model=self._judge_model,
            dimensions=payload.dimensions,
            overall_winner=payload.overall_winner,
            blinded=BlindedMetadata(),
            valid=True,
        )


def _strip_fences(response: str) -> str:
    text = response.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text
