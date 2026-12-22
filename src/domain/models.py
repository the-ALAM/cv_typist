"""Domain models — pure Pydantic schemas.

Dependency rule: stdlib + pydantic only. No imports from acte.*.
"""

from __future__ import annotations

from datetime import date as _date
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from .cover_letter import CoverLetterContent
from .review import ReviewFeedback
from .verification import VerificationResult


class ExperienceItem(BaseModel):
    id: str
    role: str
    company: str
    date: str
    bullets: list[str]
    keywords: list[str] = Field(default_factory=list)
    priority: float = Field(ge=0.0, le=1.0)
    match_score: float | None = Field(default=None, ge=0.0, le=1.0)


class PersonalInfo(BaseModel):
    name: str
    location: str | None = None
    email: str | None = None
    phone: str | None = None
    linkedin: str | None = None
    github: str | None = None
    portfolio: str | None = None


class ProjectItem(BaseModel):
    name: str
    date: str
    bullets: list[str]
    tech_used: str | None = None
    url: str | None = None


class EducationItem(BaseModel):
    institution: str
    location: str
    degree: str
    date: str


class MasterExperience(BaseModel):
    experiences: list[ExperienceItem]
    summary: str | None = None
    personal: PersonalInfo | None = None
    skills: dict[str, list[str]] | None = None
    projects: list[ProjectItem] | None = None
    education: list[EducationItem] | None = None

    @model_validator(mode="after")
    def unique_ids(self) -> MasterExperience:
        ids = [e.id for e in self.experiences]
        if len(ids) != len(set(ids)):
            raise ValueError("ExperienceItem IDs must be unique")
        return self


class LayoutParams(BaseModel):
    margin_pt: float = Field(default=30.0, ge=20.0, le=80.0)
    gutter_pt: float = Field(default=6.0, ge=2.0, le=16.0)
    font_size_pt: float = Field(default=12.0, ge=7.0, le=14.0)
    item_spacing_pt: float = Field(default=6.25, ge=1.0, le=10.0)


class TailoredConfig(BaseModel):
    max_pages: int = Field(default=1, ge=1, le=4)
    min_font_size_pt: float = Field(default=8.5, ge=7.0, le=10.0)
    allow_rephrasing: bool = False
    enhance_bullets: bool = False
    alpha: float = Field(default=0.5, ge=0.0, le=1.0)
    output_format: str = "pdf"
    agentic_loop: bool = False
    auto_template: bool = False
    active_template: str | None = Field(
        default=None,
        description=(
            "Registered template name (see templates/<name>/manifest.toml). When set, "
            "the renderer compiles with the template's compile_cmd and verification "
            "reads its style_rules and known_pitfalls."
        ),
    )
    section_order: list[str] | None = (
        None  # e.g., ["skills", "experience", "projects", "education"]
    )
    generate_summary: bool = False
    generate_cover_letter: bool = False
    gap_report: bool = False
    model: str | None = Field(
        default=None,
        description="Override the LLM model name (e.g. 'gpt-4o-mini', 'openai/gpt-oss-20b')",
    )
    provider: str | None = Field(
        default=None,
        description="Override the LLM provider (e.g. 'lmstudio', 'openai', 'anthropic')",
    )
    review: bool = False
    optimization_level: Literal["standard", "optimize"] = Field(
        default="standard",
        description=(
            "Generation mode. 'standard' uses the default LLM-assisted flow; "
            "'optimize' adds the adversarial optimizer pass (CVT-25) after the "
            "standard draft. The standard draft is always preserved."
        ),
    )
    optimize_max_iterations: int = Field(
        default=2, ge=1, le=5, description="Optimizer revision-iteration cap (CVT-25)."
    )
    optimize_timeout_s: float = Field(
        default=120.0, ge=10.0, le=600.0, description="Optimizer total time budget (CVT-25)."
    )
    consolidated_drafting: bool = Field(
        default=True,
        description=(
            "Try the one-call consolidated drafter first in the JD path. On any "
            "validation failure the Pipeline falls back to the specialist "
            "agents (SelectionAgent + SummaryWriter + BulletEnhancer + "
            "CoverLetterAgent). Set false to always use the specialist path."
        ),
    )


class ResolvedContent(BaseModel):
    """Boundary object between the AI layer (infra) and the layout layer (application).

    HeuristicLoop consumes ResolvedContent. SelectionAgent produces it.
    Nothing in domain/ creates ResolvedContent — callers assemble it.
    """

    experiences: list[ExperienceItem]
    personal: PersonalInfo | None = None
    skills: dict[str, list[str]] | None = None
    projects: list[ProjectItem] | None = None
    education: list[EducationItem] | None = None
    job_description: str | None = None
    summary: str | None = None
    section_order: list[str] | None = None
    metadata: dict[str, str] = Field(default_factory=dict)

    _SECTION_FIELDS = {"experiences", "projects", "education", "skills"}

    def without_section(self, section: str) -> ResolvedContent:
        """Return a copy with the named section cleared.

        section must be one of: projects, education, skills, experiences.
        Raises ValueError for unknown section names.
        """
        if section not in self._SECTION_FIELDS:
            raise ValueError(
                f"Unknown section {section!r}; must be one of {sorted(self._SECTION_FIELDS)}"
            )
        empty: list | dict | None = [] if section == "experiences" else None
        return self.model_copy(update={section: empty})

    def without_bullet(self, experience_id: str, bullet_index: int) -> ResolvedContent:
        """Return a copy with bullet_index removed from the named experience.

        Raises ValueError if experience_id not found or bullet_index out of range.
        """
        new_experiences: list[ExperienceItem] = []
        found = False
        for exp in self.experiences:
            if exp.id == experience_id:
                found = True
                if bullet_index < 0 or bullet_index >= len(exp.bullets):
                    raise ValueError(
                        f"bullet_index {bullet_index} out of range for experience "
                        f"{experience_id!r} (has {len(exp.bullets)} bullets)"
                    )
                new_bullets = exp.bullets[:bullet_index] + exp.bullets[bullet_index + 1 :]
                new_experiences.append(exp.model_copy(update={"bullets": new_bullets}))
            else:
                new_experiences.append(exp)
        if not found:
            raise ValueError(f"Experience {experience_id!r} not found")
        return self.model_copy(update={"experiences": new_experiences})


class GroundingFailure(BaseModel):
    """Structured record of a grounding rejection.

    Captures which entity type was invented/removed, the offending text,
    and the source context so the pipeline can collect and serialize
    grounding outcomes for the run manifest and evaluation harness.
    """

    kind: str  # "invented_metric", "invented_technology", "removed_company", etc.
    category: str  # METRIC, TECHNOLOGY, COMPANY, ROLE, DATE
    text: str  # the offending entity text
    source_experience_id: str | None = None
    source_bullet: str | None = None
    message: str = ""


class GenerationArtifact(BaseModel):
    pdf_bytes: bytes
    final_page_count: int
    final_layout: LayoutParams
    action_log: list[dict] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    cover_letter: CoverLetterContent | None = None
    gap_report: GapReport | None = None
    verification: VerificationResult | None = None
    review_feedback: ReviewFeedback | None = None
    grounding_failures: list[GroundingFailure] = Field(default_factory=list)
    # CVT-20: final content + selection evidence + telemetry carried on the
    # artifact so every entrypoint can persist a complete run package.
    resolved_content: ResolvedContent | None = None
    tailoring_plan: dict[str, Any] | None = None
    telemetry: dict[str, Any] | None = None


# ── Agent skill models ────────────────────────────────────────────────────────


class SkillRequirement(BaseModel):
    """A single skill extracted from a job description."""

    name: str
    level: str | None = None  # "senior", "mid", "junior", None
    required: bool = True  # True = required, False = preferred/nice-to-have


class ParsedJD(BaseModel):
    """Structured representation of a job description.

    Produced by JDParserAgent; consumed by SelectionAgent, SummaryWriter,
    KeywordOptimizer, and other downstream agents.
    """

    title: str | None = None
    company: str | None = None
    required_skills: list[SkillRequirement] = Field(default_factory=list)
    preferred_skills: list[SkillRequirement] = Field(default_factory=list)
    years_experience: int | None = None
    education_requirements: list[str] = Field(default_factory=list)
    industry_keywords: list[str] = Field(default_factory=list)
    soft_skills: list[str] = Field(default_factory=list)
    language: str = "en"
    contact_name: str | None = None
    raw_text: str = ""


class KeywordCoverage(BaseModel):
    """Result of ATS keyword audit."""

    coverage_pct: float = Field(ge=0.0, le=100.0)
    matched_keywords: list[str] = Field(default_factory=list)
    missing_keywords: list[str] = Field(default_factory=list)


class GapItem(BaseModel):
    """A single requirement gap."""

    requirement: str
    status: str  # "matched", "partial", "unmatched"
    evidence: str | None = None  # which experience/skill covers it
    evidence_ids: list[str] = Field(default_factory=list)  # canonical experience IDs
    suggestion: str | None = None  # how to address the gap


class GapReport(BaseModel):
    """Full gap analysis between JD requirements and master experience."""

    items: list[GapItem] = Field(default_factory=list)
    overall_match_pct: float = Field(default=0.0, ge=0.0, le=100.0)


# ── Edit operation models ──────────────────────────────────────────────────────


class EditOperation(BaseModel):
    """A single edit operation to be applied to the master profile."""

    operation: str  # "add", "remove", "modify"
    target: str  # "experience", "skill", "project", "education", "personal"
    target_id: str | None = None  # ID of item to modify/remove (for experience, project, education)
    field: str | None = None  # Field to modify (for modify operations)
    value: Any = None  # New value (for add/modify operations)
    details: dict[str, Any] = Field(
        default_factory=dict
    )  # Additional details for complex operations

    @model_validator(mode="after")
    def validate_operation(self) -> EditOperation:
        """Validate operation based on type and target."""
        if self.operation not in ("add", "remove", "modify"):
            raise ValueError(f"Invalid operation: {self.operation}")

        if self.target not in ("experience", "skill", "project", "education", "personal"):
            raise ValueError(f"Invalid target: {self.target}")

        # Validate required fields based on operation
        if self.operation == "add" and self.target != "personal":
            if self.target == "skill":
                if not self.value or not isinstance(self.value, dict):
                    raise ValueError("Add skill requires value with 'category' and 'skills' keys")
            elif self.target == "experience":
                if not self.value or not isinstance(self.value, dict):
                    raise ValueError("Add experience requires value with experience details")
            elif self.target == "project":
                if not self.value or not isinstance(self.value, dict):
                    raise ValueError("Add project requires value with project details")
            elif self.target == "education" and (
                not self.value or not isinstance(self.value, dict)
            ):
                raise ValueError("Add education requires value with education details")

        if (
            self.operation in ("remove", "modify")
            and self.target != "personal"
            and not self.target_id
        ):
            raise ValueError(f"{self.operation} {self.target} requires target_id")

        if self.operation == "modify" and not self.field:
            raise ValueError("Modify operation requires field")

        return self


# ── Master YAML envelope models ──────────────────────────────────────────────

ALLOWED_PROVENANCE = frozenset({"user_confirmed", "document_ingest", "imported"})


def _as_iso(value: object) -> str | None:
    """Coerce scalar YAML values (dates, ints) to their canonical string form."""
    if value is None:
        return None
    if isinstance(value, _date):
        return value.isoformat()
    return str(value)


class MasterEnvelopeMeta(BaseModel):
    """Metadata for the master YAML envelope."""

    version: str = "1.0"
    created: str | None = None
    updated: str | None = None
    framework_version: str | None = None


class MasterEnvelope(BaseModel):
    """Wrapper carrying metadata, provenance, and the MasterExperience payload.

    ``data/master.yaml`` is the sole editable, canonical candidate-facts source.
    The envelope wraps the existing ``MasterExperience`` so downstream consumers
    continue to work unchanged — they simply read ``.master_experience``.

    Provenance is a flat dict keyed by fact path (e.g. ``experience:exp-001:company``)
    whose value is one of ``user_confirmed | document_ingest | imported``.

    CandidateProfile-level fields (behavioral, career, etc.) are stored here
    so the YAML envelope is the full source of truth — not just MasterExperience.
    """

    metadata: MasterEnvelopeMeta = Field(default_factory=MasterEnvelopeMeta)
    provenance: dict[str, str] = Field(default_factory=dict)
    master_experience: MasterExperience

    # CandidateProfile-level fields (carried in envelope for full SSOT)
    certifications: list[dict[str, str]] = Field(default_factory=list)
    publications: list[dict[str, str]] = Field(default_factory=list)
    awards: list[dict[str, str]] = Field(default_factory=list)
    behavioral_profile_ref: str | None = None
    behavioral_notes: list[str] = Field(default_factory=list)
    career_goals: list[str] = Field(default_factory=list)
    target_sectors: list[str] = Field(default_factory=list)
    deal_breakers: list[str] = Field(default_factory=list)
    identity_extra: dict[str, str] = Field(default_factory=dict)

    def provenance_for(self, path: str) -> str:
        """Return the provenance tag for a fact path (defaults to ``imported``)."""
        return self.provenance.get(path, "imported")

    @model_validator(mode="after")
    def _validate_provenance(self) -> MasterEnvelope:
        bad = {k: v for k, v in self.provenance.items() if v not in ALLOWED_PROVENANCE}
        if bad:
            bad_preview = dict(list(bad.items())[:5])
            raise ValueError(
                f"Invalid provenance values: {bad_preview}; "
                f"expected one of {sorted(ALLOWED_PROVENANCE)}"
            )
        return self
