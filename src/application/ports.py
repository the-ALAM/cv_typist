"""Abstract port interfaces — the architecture enforcer.

`application/` depends on these Protocols, never on concrete infra/ classes.
This means:
  - HeuristicLoop is testable with a 3-line mock renderer
  - Swapping LLM providers requires touching only infra/llm.py
  - Type checkers enforce the boundary at import time

Dependency rule: stdlib + domain/models only.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

from ..domain.models import (
    CoverLetterContent,
    GapReport,
    KeywordCoverage,
    LayoutParams,
    MasterExperience,
    ParsedJD,
    PersonalInfo,
    ResolvedContent,
    TailoredConfig,
)
from ..domain.optimization import (
    DerivedFacts,
    JDContext,
    OptimizationEvidence,
    OptimizerBudgets,
    OptimizerOutcome,
    StandardDraftPackage,
)
from ..domain.review import ReviewFeedback
from ..domain.run import GenerationRun, RunPackage
from ..domain.verification import VerificationResult


@runtime_checkable
class RendererPort(Protocol):
    """Renders ResolvedContent + LayoutParams to a compiled document."""

    def render(
        self,
        content: ResolvedContent,
        layout: LayoutParams,
        tmp_dir: Path,
    ) -> tuple[bytes, int]:
        """Return (document_bytes, page_count).

        Raises:
            RenderError: if Jinja2 or Typst compilation fails.
        """
        ...


@runtime_checkable
class VerifierPort(Protocol):
    """Verifies generated PDF bytes against ATS text-layer checks."""

    def verify_pdf_output(
        self,
        pdf_bytes: bytes,
        expected_pages: int,
        jd_keywords: list[str] | list[tuple[str, float]] | None = None,
        template_manifest: dict | None = None,
        *,
        contact: PersonalInfo | None = None,
        section_order: list[str] | None = None,
        candidate_skills: list[str] | None = None,
        synonym_map: dict[str, list[str]] | None = None,
    ) -> VerificationResult:
        """Return a VerificationResult with per-check and keyword outcomes."""
        ...


@runtime_checkable
class LLMClientPort(Protocol):
    """Single seam for all LLM calls."""

    def complete(self, system: str, user: str) -> str:
        """Send a chat-completion request. Returns the raw assistant message.

        Raises:
            SelectionError: on LLM API failure or malformed response.
        """
        ...


@runtime_checkable
class CachePort(Protocol):
    """Key/value store for ResolvedContent, keyed by (master, jd) hash."""

    def get(self, key: str) -> ResolvedContent | None:
        """Return cached content, or None on cache miss."""
        ...

    def set(self, key: str, value: ResolvedContent) -> None:
        """Persist content under key.

        Raises:
            CacheError: on write failure.
        """
        ...


@runtime_checkable
class LoopAdvisorPort(Protocol):
    """AI advisor that chooses the next adjustment action for the heuristic loop.

    Used by AgenticLoop to replace the fixed A→B→C step order with
    LLM-guided decisions. Falls back to deterministic behavior on failure.
    """

    def suggest_action(
        self,
        content: ResolvedContent,
        layout: LayoutParams,
        page_count: int,
        max_pages: int,
        actions_taken: list[str],
    ) -> str:
        """Suggest next action given current state.

        Returns one of: "spacing", "font", "rephrase_bullet", "prune_section",
        "prune_experience", "done".

        Args:
            content: current CV content
            layout: current layout parameters
            page_count: current page count
            max_pages: target page count
            actions_taken: list of action kinds already applied
        """
        ...


@runtime_checkable
class IngestionPort(Protocol):
    """Parses unstructured text (from PDF or text file) into MasterExperience."""

    def ingest(self, text: str) -> MasterExperience:
        """Parse raw text into a validated MasterExperience.

        Raises:
            IngestionError: if parsing fails or output is invalid.
        """
        ...


@runtime_checkable
class JDParserPort(Protocol):
    """Parses a raw job description into a structured ParsedJD."""

    def parse(self, raw_jd: str) -> ParsedJD:
        """Parse raw JD text into structured form.

        Raises:
            JDParseError: if parsing fails.
        """
        ...


@runtime_checkable
class SummaryWriterPort(Protocol):
    """Generates a tailored professional summary."""

    def write(
        self,
        content: ResolvedContent,
        parsed_jd: ParsedJD | None = None,
        experience_fact_line: str | None = None,
    ) -> str:
        """Return a 2-3 sentence professional summary.

        Args:
            experience_fact_line: deterministic, code-computed experience
                total (CVT-19) the summary must quote instead of estimating.

        Raises:
            SelectionError: on LLM failure.
        """
        ...


@runtime_checkable
class KeywordOptimizerPort(Protocol):
    """Audits and optimizes ATS keyword coverage."""

    def optimize(
        self,
        content: ResolvedContent,
        parsed_jd: ParsedJD,
        master: MasterExperience | None = None,
    ) -> tuple[ResolvedContent, KeywordCoverage]:
        """Return enhanced content and coverage report.

        When master is provided, only keywords with evidence are injected.
        Unsupported JD requirements remain as explicit gaps.

        Raises:
            SelectionError: on LLM failure.
        """
        ...


@runtime_checkable
class TemplateSelectorPort(Protocol):
    """Selects the best template for the given context."""

    def select(self, parsed_jd: ParsedJD) -> str:
        """Return the template filename (e.g. 'resume.typ.j2')."""
        ...


@runtime_checkable
class CoverLetterPort(Protocol):
    """Generates a tailored cover letter."""

    def generate(
        self,
        content: ResolvedContent,
        parsed_jd: ParsedJD | None = None,
    ) -> CoverLetterContent:
        """Return generated cover letter content.

        Raises:
            SelectionError: on LLM failure.
        """
        ...


@runtime_checkable
class GapAnalysisPort(Protocol):
    """Analyzes gaps between JD requirements and master experience."""

    def analyze(
        self,
        master: MasterExperience,
        parsed_jd: ParsedJD,
    ) -> GapReport:
        """Return gap analysis report.

        Raises:
            SelectionError: on LLM failure.
        """
        ...


@runtime_checkable
class BulletEnhancerPort(Protocol):
    """Enhances bullet points for maximum impact."""

    def enhance(
        self,
        content: ResolvedContent,
        parsed_jd: ParsedJD | None = None,
    ) -> ResolvedContent:
        """Return content with enhanced bullet points.

        Raises:
            SelectionError: on LLM failure.
        """
        ...


@runtime_checkable
class ReviewerPort(Protocol):
    """Reviews a drafted CV (+ cover letter) against the JD and candidate profile.

    The reviewer operates with a fresh context: drafts, ParsedJD, and the three
    profile sources are inlined into a single completion. Returns Part A
    structured edits (applied deterministically) and Part B narrative
    suggestions (surfaced for human/drafter judgment).
    """

    def review(
        self,
        cv_draft: str,
        cover_letter_draft: str | None,
        parsed_jd: ParsedJD,
        profile_sources: dict[str, str],
    ) -> ReviewFeedback:
        """Return Part A edits + Part B suggestions.

        Raises:
            SelectionError: on LLM failure. Implementations may degrade to
            ReviewFeedback(degraded=True) instead of raising.
        """
        ...


@runtime_checkable
class ApplicationOptimizerPort(Protocol):
    """Safely improves a completed standard application draft."""

    def optimize(
        self,
        standard_draft_package: StandardDraftPackage,
        jd_context: JDContext,
        derived_facts: DerivedFacts,
        evidence: OptimizationEvidence,
        budgets: OptimizerBudgets,
    ) -> OptimizerOutcome:
        """Return the best verified draft, or the unchanged standard draft."""
        ...


@runtime_checkable
class SectionOrdererPort(Protocol):
    """Determines optimal section order."""

    def order(self, parsed_jd: ParsedJD) -> list[str]:
        """Return ordered list of section names.

        Example: ["skills", "experience", "projects", "education"]
        """
        ...


@runtime_checkable
class ConsolidatedDrafterPort(Protocol):
    """Produces the whole application draft in one validated LLM call (CVT-20).

    Raises SelectionError when the draft is unusable; the Pipeline then
    falls back to the specialist agents.
    """

    def draft(
        self,
        master: MasterExperience,
        parsed_jd: ParsedJD | None,
        job_description: str,
        config: TailoredConfig,
        experience_fact: object | None = None,
    ) -> object:  # ConsolidatedDraft — typed loosely to avoid infra import here
        """Return a validated ConsolidatedDraft (resolved + warnings [+ cl])."""
        ...


@runtime_checkable
class ArtifactWriterPort(Protocol):
    """Persists one generation run as an atomic timestamped package.

    Implementations write a run directory (manifest + artifacts) via a
    same-filesystem temporary directory and atomic rename, so a run is
    either fully visible or absent — never half-written.
    """

    def write(self, package: RunPackage) -> GenerationRun:
        """Persist *package*; return the run manifest result.

        Primary CV write failures are preserved as a ``FAILED`` manifest;
        companion failures yield ``PARTIAL``.

        Raises:
            ArtifactWriteError: the run directory could not be staged or
                finalized atomically.
        """
        ...
