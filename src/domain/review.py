"""Review domain models — Part A structured edits + Part B narrative suggestions.

Produced by the ApplicationReviewer (drafter→reviewer pattern) and consumed by
the pipeline to apply deterministic edits and surface narrative guidance.

Dependency rule: stdlib + pydantic only. No imports from acte.*.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class ReviewEditReason(StrEnum):
    """Why a Part A edit is proposed."""

    KEYWORD_MATCH = "keyword_match"
    COMPANY_ANGLE = "company_angle"
    REFRAMING = "reframing"
    STYLE = "style"
    GROUNDING = "grounding"


class StructuredEdit(BaseModel):
    """A single deterministic Part A edit applied before verification.

    `file` selects which artifact the edit targets: the CV draft ('cv') or the
    cover letter ('cover_letter'). `old_string` is an exact substring of the
    serialized draft so the pipeline can map it back onto structured fields.
    """

    file: Literal["cv", "cover_letter"]
    old_string: str
    new_string: str
    reason: ReviewEditReason

    @model_validator(mode="after")
    def _non_empty(self) -> StructuredEdit:
        if not self.old_string.strip():
            raise ValueError("old_string must be non-empty")
        if not self.new_string.strip():
            raise ValueError("new_string must be non-empty")
        if self.old_string == self.new_string:
            raise ValueError("old_string and new_string must differ")
        return self


class NarrativeSuggestions(BaseModel):
    """Part B narrative guidance across four categories (human/drafter judgment)."""

    missed_keywords: list[str] = Field(default_factory=list)
    company_angles: list[str] = Field(default_factory=list)
    action_reframing: list[str] = Field(default_factory=list)
    tone_style: list[str] = Field(default_factory=list)


class ReviewFeedback(BaseModel):
    """Aggregate reviewer output: Part A edits + Part B narrative + audit trail.

    `degraded=True` means the reviewer could not produce a valid review (LLM
    failure or unparseable response); the pipeline then preserves the drafter
    output and surfaces the warning.
    """

    part_a: list[StructuredEdit] = Field(default_factory=list)
    part_b: NarrativeSuggestions = Field(default_factory=NarrativeSuggestions)
    research_notes: str = ""
    warnings: list[str] = Field(default_factory=list)
    degraded: bool = False
