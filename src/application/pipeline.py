"""Pipeline — top-level coordinator for the full CV generation workflow.

Wires: SelectionAgent (infra) → HeuristicLoop (application) → artifact bytes.

Both cli.py and api.py call Pipeline.run(); no business logic lives in the
entrypoints.

Dependency rule: domain/ + application/ports only.
Concrete infra implementations are injected via constructor.
"""

from __future__ import annotations

import hashlib
import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date as _date
from pathlib import Path
from typing import TYPE_CHECKING

from ..domain.exceptions import GapGroundingError
from ..domain.models import (
    CoverLetterContent,
    GapReport,
    GenerationArtifact,
    GroundingFailure,
    MasterExperience,
    ParsedJD,
    ResolvedContent,
    TailoredConfig,
)
from ..domain.optimization import (
    DerivedFacts,
    JDContext,
    OptimizationEvidence,
    OptimizerBudgets,
    OptimizerStatus,
    SourceEvidence,
    StandardDraftPackage,
)
from ..domain.review import StructuredEdit
from .loop import HeuristicLoop
from .ports import (
    ApplicationOptimizerPort,
    BulletEnhancerPort,
    CachePort,
    ConsolidatedDrafterPort,
    CoverLetterPort,
    GapAnalysisPort,
    JDParserPort,
    KeywordOptimizerPort,
    LLMClientPort,
    LoopAdvisorPort,
    RendererPort,
    ReviewerPort,
    SectionOrdererPort,
    SummaryWriterPort,
    TemplateSelectorPort,
    VerifierPort,
)

if TYPE_CHECKING:
    from ..infra.progress import PhaseTracker

logger = logging.getLogger(__name__)


class _CountingLLM:
    """LLM proxy that records call counts and prompt hashes (CVT-20 telemetry).

    Wraps any LLMClientPort; never touches the response. Raw prompt text is
    only hashed (sha256[:16]) — never stored or logged.
    """

    def __init__(self, inner: LLMClientPort) -> None:
        self._inner = inner
        self.call_count = 0
        self.prompt_hashes: list[str] = []

    def reset(self) -> None:
        """Reset per-run counters (called at the start of Pipeline.run)."""
        self.call_count = 0
        self.prompt_hashes = []

    def complete(self, system: str, user: str) -> str:
        self.call_count += 1
        self.prompt_hashes.append(hashlib.sha256(system.encode("utf-8")).hexdigest()[:16])
        return self._inner.complete(system, user)

    def __getattr__(self, name: str):  # noqa: ANN204
        # Transparent proxy for model/api_base attrs etc.
        return getattr(self._inner, name)


def _llm_model_identity(llm: LLMClientPort | None) -> str | None:
    """Best-effort safe model identity for telemetry; never a key."""
    for attr in ("_model", "model"):
        value = getattr(llm, attr, None)
        if isinstance(value, str) and value:
            return value
    return None


def _llm_provider_identity(llm: LLMClientPort | None) -> str | None:
    """Best-effort provider string (e.g. 'openai', 'lmstudio')."""
    value = getattr(llm, "_provider", None) or getattr(llm, "provider", None)
    if isinstance(value, str) and value:
        # Model strings like 'openai/gpt-4o-mini' reveal the provider prefix.
        return value.split("/")[0] if "/" in value else value
    model = _llm_model_identity(llm)
    if model and "/" in model:
        return model.split("/")[0]
    return None


@contextmanager
def _timed(timings: dict[str, float], label: str) -> Iterator[None]:
    """Record a phase duration in ms under *label* (min 1 sample)."""
    start = time.perf_counter()
    try:
        yield
    finally:
        elapsed = (time.perf_counter() - start) * 1000.0
        # Multiple visits to the same label keep the total.
        timings[label] = round(timings.get(label, 0.0) + elapsed, 3)


# Lazy import to avoid pulling infra into application at module level.
# SelectionAgent is constructed only when an LLM path is actually used.
def _make_selection_agent(  # noqa: ANN202
    llm: LLMClientPort,
    progress_tracker: PhaseTracker | None = None,
):
    from ..infra.selection import SelectionAgent

    return SelectionAgent(llm=llm, progress_tracker=progress_tracker)


def _make_effective_llm(  # noqa: ANN202
    base_llm: LLMClientPort,
    model: str | None = None,
    provider: str | None = None,
    api_base: str | None = None,
) -> LLMClientPort:
    """Return an overridden LLM client if *model* or *provider* is set,
    otherwise return *base_llm* unchanged.

    Lazy-imports ``LiteLLMClient`` so this function stays safe in the
    ``application/`` layer at module level.
    """
    if model is None and provider is None and api_base is None:
        return base_llm
    from ..infra.llm import LiteLLMClient

    return LiteLLMClient(
        model=model or "gpt-4o-mini",
        provider=provider,
        api_base=api_base,
        api_key=getattr(base_llm, "_api_key", None),
        env_var_name=getattr(base_llm, "_env_var_name", None),
        timeout=getattr(base_llm, "_timeout", 30.0),
        progress_tracker=getattr(base_llm, "_progress", None),
    )


@contextmanager
def _noop_phase() -> Iterator[None]:
    """No-op phase context manager for when no progress tracker is configured."""
    yield


# ── Review draft helpers ────────────────────────────────────────────────────────


def serialize_review_draft(content: ResolvedContent) -> str:
    """Render a ResolvedContent as a plain-text CV draft for the reviewer.

    Every field is emitted verbatim (no reformatting) so Part A edits that use
    an exact substring of this draft map back onto the structured fields.
    """
    parts: list[str] = []

    personal = content.personal
    if personal:
        header = [v for v in (personal.name, personal.location, personal.email) if v]
        if header:
            parts.append("PROFILE\n" + "\n".join(header))

    if content.summary:
        parts.append("SUMMARY\n" + content.summary)

    if content.experiences:
        exp_lines: list[str] = []
        for exp in content.experiences:
            exp_lines.append(f"{exp.role} | {exp.company} | {exp.date}")
            for bullet in exp.bullets:
                exp_lines.append(f"  - {bullet}")
        parts.append("EXPERIENCE\n" + "\n".join(exp_lines))

    if content.skills:
        skill_lines = [
            f"{category}: {', '.join(skills)}" for category, skills in content.skills.items()
        ]
        parts.append("SKILLS\n" + "\n".join(skill_lines))

    if content.projects:
        proj_lines: list[str] = []
        for proj in content.projects:
            proj_lines.append(f"{proj.name} | {proj.date}")
            for bullet in proj.bullets:
                proj_lines.append(f"  - {bullet}")
        parts.append("PROJECTS\n" + "\n".join(proj_lines))

    if content.education:
        edu_lines = [f"{edu.degree} | {edu.institution} | {edu.date}" for edu in content.education]
        parts.append("EDUCATION\n" + "\n".join(edu_lines))

    return "\n\n".join(parts)


def _cv_locations(content: ResolvedContent) -> list[tuple[str, str]]:
    """Collect (path, text) pairs for every editable CV string field."""
    locations: list[tuple[str, str]] = []
    if content.summary:
        locations.append(("summary", content.summary))
    for i, exp in enumerate(content.experiences):
        for field, value in (("role", exp.role), ("company", exp.company), ("date", exp.date)):
            locations.append((f"experiences.{i}.{field}", value))
        for j, bullet in enumerate(exp.bullets):
            locations.append((f"experiences.{i}.bullets.{j}", bullet))
    for i, proj in enumerate(content.projects or []):
        for field, value in (
            ("name", proj.name),
            ("date", proj.date),
            ("tech_used", proj.tech_used),
        ):
            if value:
                locations.append((f"projects.{i}.{field}", value))
        for j, bullet in enumerate(proj.bullets):
            locations.append((f"projects.{i}.bullets.{j}", bullet))
    for i, edu in enumerate(content.education or []):
        for field, value in (
            ("institution", edu.institution),
            ("degree", edu.degree),
            ("date", edu.date),
        ):
            locations.append((f"education.{i}.{field}", value))
    if content.skills:
        for category, skills in content.skills.items():
            for j, skill in enumerate(skills):
                locations.append((f"skills.{category}.{j}", skill))
    return locations


def _replace_at_path(content: ResolvedContent, path: str, old: str, new: str) -> ResolvedContent:
    """Return a copy of content with `old` → `new` applied at a dot path.

    Paths look like ``experiences.0.bullets.2`` or ``skills.Languages.0``.
    The leaf is a string; intermediate nodes are pydantic models, lists, or
    dicts.
    """
    parts = path.split(".")

    def walk(node: object, idx: int) -> object:
        if idx == len(parts):
            return node.replace(old, new)  # type: ignore[union-attr]
        head = parts[idx]
        if isinstance(node, list):
            new_list = list(node)
            new_list[int(head)] = walk(node[int(head)], idx + 1)
            return new_list
        if isinstance(node, dict):
            new_dict = dict(node)
            new_dict[head] = walk(node[head], idx + 1)
            return new_dict
        return node.model_copy(update={head: walk(getattr(node, head), idx + 1)})  # type: ignore[union-attr]

    return walk(content, 0)  # type: ignore[return-value]


def _apply_cv_edit(
    content: ResolvedContent,
    edit: StructuredEdit,
) -> tuple[ResolvedContent | None, str | None]:
    """Apply a single 'cv' edit. Returns (new_content, note) or (None, note)."""
    matches = [(path, value) for path, value in _cv_locations(content) if edit.old_string in value]
    if not matches:
        return None, f"Skipped CV edit (unmatched): {edit.old_string[:40]!r}"
    if len(matches) > 1:
        return None, f"Skipped CV edit (ambiguous): {edit.old_string[:40]!r}"
    path, value = matches[0]
    if value.count(edit.old_string) > 1:
        return None, f"Skipped CV edit (ambiguous): {edit.old_string[:40]!r}"
    new_content = _replace_at_path(content, path, edit.old_string, edit.new_string)
    return new_content, f"Applied CV edit [{edit.reason.value}]: {edit.old_string[:40]!r}"


def _validate_edit_grounding(
    edit: StructuredEdit,
    source: MasterExperience,
    parsed_jd: ParsedJD | None = None,
) -> tuple[bool, str]:
    """Check that a Part A edit's new_string is grounded in source data.

    Returns (is_valid, reason). An edit is invalid if new_string introduces
    protected entities (metrics, technologies, companies, roles, dates) that
    do not appear anywhere in the source MasterExperience.
    """
    # Build canonical text from source
    canonical_parts: list[str] = []
    for exp in source.experiences:
        canonical_parts.append(exp.role)
        canonical_parts.append(exp.company)
        canonical_parts.append(exp.date)
        canonical_parts.extend(exp.bullets)
        canonical_parts.extend(exp.keywords)
    if source.skills:
        for items in source.skills.values():
            canonical_parts.extend(items)
    if source.projects:
        for proj in source.projects:
            canonical_parts.append(proj.name)
            canonical_parts.extend(proj.bullets)
            if proj.tech_used:
                canonical_parts.append(proj.tech_used)
    canonical_text = " ".join(canonical_parts)
    if edit.file == "cover_letter" and parsed_jd is not None:
        canonical_text = " ".join(
            part
            for part in (
                canonical_text,
                parsed_jd.title or "",
                parsed_jd.company or "",
                parsed_jd.raw_text,
            )
            if part
        )

    # Extract protected entities from new_string using simple heuristics
    # (company names, role titles, technologies, metrics, dates)
    new_text = edit.new_string

    # Check if the new_string contains any substring that looks like a
    # protected entity not present in the canonical text.
    canonical_lower = canonical_text.lower()

    # Simple heuristic: split new_string into words/phrases and check
    # against canonical. Focus on entities that appear in quotes or
    # are clearly proper nouns.
    import re as _re

    # Check for quoted strings or clearly new proper nouns
    quoted = _re.findall(r'"([^"]+)"', new_text)
    for q in quoted:
        if q.lower() not in canonical_lower:
            return False, f'Edit introduces ungrounded quoted entity: "{q}"'

    # Check specific entity patterns
    from ..infra.grounding import _DATE_RE, _METRIC_RE

    for match in _METRIC_RE.finditer(new_text):
        metric = match.group()
        if metric.lower() not in canonical_lower:
            return False, f"Edit introduces ungrounded metric: {metric!r}"

    for match in _DATE_RE.finditer(new_text):
        date_str = match.group()
        if date_str.lower() not in canonical_lower:
            return False, f"Edit introduces ungrounded date: {date_str!r}"

    return True, ""


def apply_structured_edits(
    content: ResolvedContent,
    cover_letter_body: str | None,
    edits: list[StructuredEdit],
    source: MasterExperience | None = None,
    parsed_jd: ParsedJD | None = None,
) -> tuple[ResolvedContent, str | None, list[str], list[GroundingFailure]]:
    """Apply Part A edits to the CV content and/or cover letter body.

    Returns ``(new_content, new_cover_letter_body, notes, grounding_failures)``.
    Edits are matched as exact substrings of the serialized draft; ambiguous or
    unmatched edits are skipped with a note. When *source* is provided, each
    edit's new_string is validated against canonical data; ungrounded edits are
    skipped and recorded as grounding failures.
    """
    new_content = content
    new_cl_body = cover_letter_body
    notes: list[str] = []
    grounding_failures: list[GroundingFailure] = []

    for edit in edits:
        # Grounding validation when source is provided
        if source is not None:
            is_valid, reason = _validate_edit_grounding(edit, source, parsed_jd)
            if not is_valid:
                grounding_failures.append(
                    GroundingFailure(
                        kind="ungrounded_edit",
                        category="EDIT",
                        text=edit.new_string[:80],
                        source_bullet=edit.old_string,
                        message=reason,
                    )
                )
                notes.append(f"Skipped ungrounded edit: {edit.old_string[:40]!r} — {reason}")
                continue

        if edit.file == "cover_letter":
            if new_cl_body is None:
                notes.append(
                    f"Skipped cover-letter edit (no cover letter draft): {edit.old_string[:40]!r}"
                )
                continue
            count = new_cl_body.count(edit.old_string)
            if count == 0:
                notes.append(f"Skipped cover-letter edit (unmatched): {edit.old_string[:40]!r}")
            elif count > 1:
                notes.append(f"Skipped cover-letter edit (ambiguous): {edit.old_string[:40]!r}")
            else:
                new_cl_body = new_cl_body.replace(edit.old_string, edit.new_string)
                notes.append(
                    f"Applied cover-letter edit [{edit.reason.value}]: {edit.old_string[:40]!r}"
                )
            continue

        replaced, note = _apply_cv_edit(new_content, edit)
        if replaced is not None:
            new_content = replaced
        notes.append(note)  # type: ignore[arg-type]

    return new_content, new_cl_body, notes, grounding_failures


class Pipeline:
    """Orchestrates: cache check → AI selection → heuristic layout → bytes.

    Construct once; call run() for each generation request.

    Example::

        pipeline = Pipeline(llm=llm_client, renderer=renderer, cache=cache)
        artifact = pipeline.run(master, jd_text, config, tmp_dir)
    """

    def __init__(
        self,
        llm: LLMClientPort,
        renderer: RendererPort,
        cache: CachePort | None = None,
        advisor: LoopAdvisorPort | None = None,
        jd_parser: JDParserPort | None = None,
        summary_writer: SummaryWriterPort | None = None,
        keyword_optimizer: KeywordOptimizerPort | None = None,
        template_selector: TemplateSelectorPort | None = None,
        cover_letter: CoverLetterPort | None = None,
        gap_analysis: GapAnalysisPort | None = None,
        bullet_enhancer: BulletEnhancerPort | None = None,
        section_orderer: SectionOrdererPort | None = None,
        verifier: VerifierPort | None = None,
        reviewer: ReviewerPort | None = None,
        progress_tracker: PhaseTracker | None = None,
        consolidated_drafter: ConsolidatedDrafterPort | None = None,
        optimizer: ApplicationOptimizerPort | None = None,
    ) -> None:
        # CVT-20: wrap the LLM once here; entrypoints construct agents from
        # pipeline.instrumented_llm so every agent call is counted and its
        # system prompt hashed (telemetry, AC #8).
        self._counting_llm = _CountingLLM(llm)
        self._llm: LLMClientPort = self._counting_llm
        self._renderer = renderer
        self._cache = cache
        self._advisor = advisor
        self._jd_parser = jd_parser
        self._summary_writer = summary_writer
        self._keyword_optimizer = keyword_optimizer
        self._template_selector = template_selector
        self._cover_letter = cover_letter
        self._gap_analysis = gap_analysis
        self._bullet_enhancer = bullet_enhancer
        self._section_orderer = section_orderer
        self._verifier = verifier
        self._reviewer = reviewer
        self._consolidated_drafter = consolidated_drafter
        self._optimizer = optimizer
        self._progress = progress_tracker
        self._loop = HeuristicLoop(renderer, progress_tracker=progress_tracker, verifier=verifier)

    @property
    def instrumented_llm(self) -> LLMClientPort:
        """The counting LLM proxy — build agents from this so their calls
        are captured in run telemetry."""
        return self._counting_llm

    _AGENT_SLOTS = frozenset(
        {
            "advisor",
            "jd_parser",
            "summary_writer",
            "keyword_optimizer",
            "template_selector",
            "cover_letter",
            "gap_analysis",
            "bullet_enhancer",
            "section_orderer",
            "reviewer",
            "consolidated_drafter",
            "optimizer",
        }
    )

    def attach_agents(self, **agents: object) -> None:
        """Attach optional agents after construction (CVT-20 telemetry).

        Entrypoints construct the Pipeline first, build agents from
        ``pipeline.instrumented_llm``, then attach them — so every agent's
        LLM calls are counted in run telemetry.
        """
        for name, agent in agents.items():
            if name not in self._AGENT_SLOTS:
                raise ValueError(f"Unknown agent slot: {name!r}")
            setattr(self, f"_{name}", agent)

    def run(
        self,
        master: MasterExperience,
        job_description: str | None,
        config: TailoredConfig,
        tmp_dir: Path,
        profile_sources: dict[str, str] | None = None,
        as_of: _date | None = None,
    ) -> GenerationArtifact:
        """Run the full pipeline. Returns GenerationArtifact.

        Flow:
          1. If JD provided: parse JD, compute cache key, check cache.
          2. Cache hit  → skip AI, go straight to HeuristicLoop.
          3. Cache miss → SelectionAgent, store result, then HeuristicLoop.
          4. No JD → build ResolvedContent from master sorted by priority.
          5. Apply optional enhancements (summary, keywords, bullet enhancement).
          6. Optionally run the drafter→reviewer pass: review the drafted CV
             (+ cover letter), apply Part A edits, re-render when CV edits were
             applied, and attach `review_feedback` to the artifact.
          7. Return GenerationArtifact.

        Args:
            profile_sources: mapping of label → source text (e.g.
                candidate_profile / master_profile / project_context) inlined
                into the reviewer's fresh context. Required for the review pass.
            as_of: run-level reference date for deterministic timeline facts
                (CVT-19). Defaults to today; injected by callers/tests for
                reproducibility.

        Raises:
            SelectionError: AI selection fails.
            RenderError: Typst compilation fails.
        """
        # CVT-20: telemetry — the counting proxy installed in __init__ counts
        # every LLM call made through the pipeline and its agents (agents are
        # constructed by entrypoints from pipeline.instrumented_llm). Reset
        # per-run counters and time the whole run.
        self._counting_llm.reset()
        run_started = time.perf_counter()
        phase_timings: dict[str, float] = {}
        try:
            artifact = self._run_instrumented(
                master,
                job_description,
                config,
                tmp_dir,
                profile_sources=profile_sources,
                as_of=as_of,
                phase_timings=phase_timings,
            )
        finally:
            elapsed_ms = (time.perf_counter() - run_started) * 1000.0
            phase_timings["total_ms"] = round(elapsed_ms, 3)
            telemetry = {
                "model": _llm_model_identity(self._counting_llm._inner),
                "provider": _llm_provider_identity(self._counting_llm._inner),
                "prompt_hashes": self._counting_llm.prompt_hashes,
                "llm_call_count": self._counting_llm.call_count,
                "phase_timings_ms": phase_timings,
            }
            self._telemetry = telemetry

        return artifact.model_copy(update={"telemetry": telemetry})

    def _run_instrumented(
        self,
        master: MasterExperience,
        job_description: str | None,
        config: TailoredConfig,
        tmp_dir: Path,
        profile_sources: dict[str, str] | None = None,
        as_of: _date | None = None,
        phase_timings: dict[str, float] | None = None,
    ) -> GenerationArtifact:
        """Run the pipeline with per-phase timing. Internal — call run()."""
        timings = phase_timings if phase_timings is not None else {}
        p = self._progress
        parsed_jd: ParsedJD | None = None

        # CVT-19: derive deterministic experience facts once per run with the
        # injected as_of. Downstream prompts quote these numbers instead of
        # asking the LLM to calculate experience.
        from .candidate_facts import derive_experience_fact

        run_as_of = as_of or _date.today()
        experience_fact = derive_experience_fact(master, run_as_of)

        # CVT-20 Phase B: consolidated one-call drafting with specialist
        # fallback. draft_source records which path produced the content.
        consolidated_warnings: list[str] = []
        draft_source = "specialists"
        resolved: ResolvedContent | None = None
        consolidated_cl: CoverLetterContent | None = None
        consolidated_summary_done = False

        if job_description and job_description.strip():
            # Parse JD if parser available
            if self._jd_parser is not None:
                with (
                    _timed(timings, "parse_jd_ms"),
                    p.phase("Parsing job description") if p is not None else _noop_phase(),
                ):
                    try:
                        parsed_jd = self._jd_parser.parse(job_description.strip())
                        logger.info(
                            "JD parsed: title=%s, company=%s", parsed_jd.title, parsed_jd.company
                        )
                    except Exception as exc:
                        logger.warning("JD parsing failed, using raw text: %s", exc)

            # Consolidated path first (one structured call for selection +
            # rephrase + summary + cover letter). Kill-switch: config flag.
            if config.consolidated_drafting and self._consolidated_drafter is not None:
                with _timed(timings, "consolidated_draft_ms"):
                    try:
                        draft = self._consolidated_drafter.draft(
                            master,
                            parsed_jd,
                            job_description.strip(),
                            config,
                            experience_fact=experience_fact,
                        )
                        resolved = draft.resolved
                        consolidated_cl = draft.cover_letter
                        consolidated_summary_done = resolved.summary is not None
                        consolidated_warnings = list(draft.warnings)
                        draft_source = "consolidated"
                        for w in draft.warnings:
                            logger.info("Consolidated draft: %s", w)
                    except Exception as exc:
                        logger.warning(
                            "Consolidated draft failed, falling back to specialists: %s", exc
                        )
                        timings["consolidated_fallback"] = 1.0

            if resolved is None:
                # Specialist path: score and optionally rephrase
                with (
                    _timed(timings, "selection_ms"),
                    p.phase("Selecting and scoring experiences")
                    if p is not None
                    else _noop_phase(),
                ):
                    resolved = self._resolve_with_ai(master, job_description.strip(), config)
        else:
            # Non-AI path: no JD provided (or empty/whitespace-only), sort by priority
            if job_description is not None:
                logger.debug("Empty job_description provided; using non-AI path")
            sorted_experiences = sorted(master.experiences, key=lambda e: e.priority, reverse=True)
            resolved = ResolvedContent(
                summary=master.summary,
                experiences=sorted_experiences,
                personal=master.personal,
                skills=master.skills,
                projects=master.projects,
                education=master.education,
            )

        # Preserve the master profile summary as the default (AI may replace it).
        if resolved.summary is None and master.summary:
            resolved = resolved.model_copy(update={"summary": master.summary})

        # Apply optional enhancements — only what the consolidated draft did
        # not already deliver (summary), plus keyword optimization (never
        # covered by the consolidated call).
        with _timed(timings, "enhancements_ms"):
            if not (draft_source == "consolidated" and config.allow_rephrasing):
                # Rephrasing was not done (or not requested) — enhancements
                # still may rephrase when enabled and not already done.
                resolved, enhancement_grounding_failures = self._apply_enhancements(
                    resolved,
                    parsed_jd,
                    config,
                    master=master,
                    skip_summary=consolidated_summary_done,
                    experience_fact_line=experience_fact.summary_line(),
                )
            else:
                # Consolidated path already rephrased; only fill the summary
                # if it is still missing.
                resolved, enhancement_grounding_failures = self._apply_enhancements(
                    resolved,
                    parsed_jd,
                    config,
                    master=master,
                    skip_rephrase=True,
                    skip_summary=consolidated_summary_done,
                    experience_fact_line=experience_fact.summary_line(),
                )

        # JD skill names (with priority) for ATS keyword verification.
        # None → loops fall back to content-derived keywords.
        jd_keywords = None
        if parsed_jd is not None:
            jd_keywords = [
                *((skill.name, 1.0) for skill in parsed_jd.required_skills if skill.name),
                *((skill.name, 0.5) for skill in parsed_jd.preferred_skills if skill.name),
            ]

        with _timed(timings, "layout_ms"):
            artifact = self._run_layout_loop(resolved, config, tmp_dir, jd_keywords)

        # Attach grounding failures from enhancements
        if enhancement_grounding_failures:
            artifact = artifact.model_copy(
                update={"grounding_failures": enhancement_grounding_failures}
            )

        # Cover letter — use the consolidated draft's letter when the one
        # call already delivered a valid one; otherwise the specialist agent.
        if config.generate_cover_letter:
            if consolidated_cl is not None:
                artifact = artifact.model_copy(update={"cover_letter": consolidated_cl})
                logger.info("Cover letter from consolidated draft")
            elif self._cover_letter is not None:
                with (
                    _timed(timings, "cover_letter_ms"),
                    p.phase("Generating cover letter") if p is not None else _noop_phase(),
                ):
                    try:
                        cl = self._cover_letter.generate(resolved, parsed_jd)
                        artifact = artifact.model_copy(update={"cover_letter": cl})
                        # Collect grounding failures from cover letter agent
                        if hasattr(self._cover_letter, "grounding_failures"):
                            cl_failures = self._cover_letter.grounding_failures
                            if cl_failures:
                                artifact = artifact.model_copy(
                                    update={
                                        "grounding_failures": (
                                            artifact.grounding_failures + cl_failures
                                        )
                                    }
                                )
                        logger.info("Cover letter generated")
                    except Exception as exc:
                        logger.warning("Cover letter generation failed: %s", exc)

        # Application review: drafter → reviewer → apply Part A → re-render → verify.
        # The review runs after the cover letter exists so both drafts are audited;
        # CV edits re-run the layout loop so the final PDF + verification reflect
        # the reviewed content. A degraded/failed reviewer preserves the drafter
        # output and surfaces a warning.
        if (
            config.review
            and self._reviewer is not None
            and parsed_jd is not None
            and profile_sources
        ):
            with (
                _timed(timings, "review_ms"),
                p.phase("Reviewing application draft") if p is not None else _noop_phase(),
            ):
                try:
                    cl_draft = (
                        artifact.cover_letter.body if artifact.cover_letter is not None else None
                    )
                    feedback = self._reviewer.review(
                        cv_draft=serialize_review_draft(resolved),
                        cover_letter_draft=cl_draft,
                        parsed_jd=parsed_jd,
                        profile_sources=profile_sources,
                    )
                    edited_resolved, edited_cl_body, notes, review_grounding_failures = (
                        apply_structured_edits(
                            resolved,
                            cl_draft,
                            feedback.part_a,
                            source=master,
                            parsed_jd=parsed_jd,
                        )
                    )
                    for note in notes:
                        logger.info("Review edit: %s", note)

                    if edited_resolved != resolved:
                        logger.info("Review applied CV edits; re-rendering")
                        artifact = self._run_layout_loop(
                            edited_resolved, config, tmp_dir, jd_keywords
                        )
                        resolved = edited_resolved

                    if edited_cl_body is not None and artifact.cover_letter is not None:
                        artifact = artifact.model_copy(
                            update={
                                "cover_letter": artifact.cover_letter.model_copy(
                                    update={"body": edited_cl_body}
                                )
                            }
                        )

                    artifact = artifact.model_copy(update={"review_feedback": feedback})

                    extra_warnings = [note for note in notes if note.startswith("Skipped")]
                    if feedback.degraded:
                        extra_warnings.extend(feedback.warnings)
                    if extra_warnings:
                        artifact = artifact.model_copy(
                            update={"warnings": artifact.warnings + extra_warnings}
                        )

                    # Collect grounding failures from review edits
                    if review_grounding_failures:
                        artifact = artifact.model_copy(
                            update={
                                "grounding_failures": (
                                    artifact.grounding_failures + review_grounding_failures
                                )
                            }
                        )
                except Exception as exc:
                    logger.warning("Application review failed: %s", exc)
                    artifact = artifact.model_copy(
                        update={
                            "warnings": artifact.warnings + [f"Application review failed: {exc}"]
                        }
                    )

        optimizer_summary: dict[str, object] | None = None
        if config.optimization_level == "optimize" and self._optimizer is None:
            optimizer_summary = {
                "status": "degraded",
                "degradation_note": "optimizer is not configured",
            }
            artifact = artifact.model_copy(
                update={"warnings": artifact.warnings + ["Optimizer degraded: not configured"]}
            )
        elif config.optimization_level == "optimize" and self._optimizer is not None:
            if parsed_jd is None:
                optimizer_summary = {
                    "status": "degraded",
                    "degradation_note": "optimizer requires a parsed job description",
                }
            else:
                with _timed(timings, "optimization_ms"):
                    standard_artifact = artifact.model_copy(update={"resolved_content": resolved})
                    standard_plan = {
                        "selected_experience_ids": [item.id for item in resolved.experiences],
                        "section_order": resolved.section_order,
                        "has_summary": resolved.summary is not None,
                        "experience_fact_line": experience_fact.summary_line(),
                        "source": draft_source,
                    }
                    sources = [
                        SourceEvidence(
                            source_id=experience.id,
                            text="\n".join(
                                [
                                    experience.role,
                                    experience.company,
                                    experience.date,
                                    *experience.bullets,
                                    *experience.keywords,
                                ]
                            ),
                        )
                        for experience in master.experiences
                    ]
                    try:
                        outcome = self._optimizer.optimize(
                            StandardDraftPackage(
                                draft=serialize_review_draft(resolved),
                                resolved_content=resolved,
                                artifact=standard_artifact,
                                config=config,
                                tailoring_plan=standard_plan,
                                tmp_dir=str(tmp_dir),
                            ),
                            JDContext(parsed=parsed_jd, raw_text=job_description or ""),
                            DerivedFacts(
                                facts={"experience_fact_line": experience_fact.summary_line()}
                            ),
                            OptimizationEvidence(master=master, sources=sources),
                            OptimizerBudgets(
                                max_iterations=config.optimize_max_iterations,
                                time_budget_s=config.optimize_timeout_s,
                            ),
                        )
                        optimizer_summary = outcome.model_dump(
                            mode="json", exclude={"final_artifact_ref"}
                        )
                        if outcome.status == OptimizerStatus.IMPROVED:
                            resolved = outcome.final_artifact_ref.resolved_content
                            artifact = outcome.final_artifact_ref.artifact
                        elif outcome.status in {
                            OptimizerStatus.DEGRADED,
                            OptimizerStatus.FAILED,
                        }:
                            note = outcome.degradation_note or outcome.status.value
                            artifact = artifact.model_copy(
                                update={"warnings": artifact.warnings + [f"Optimizer degraded: {note}"]}
                            )
                    except Exception as exc:
                        optimizer_summary = {
                            "status": "failed",
                            "degradation_note": str(exc),
                        }
                        artifact = artifact.model_copy(
                            update={
                                "warnings": artifact.warnings
                                + [f"Optimizer failed; standard draft preserved: {exc}"]
                            }
                        )

        # Gap report
        if config.gap_report and self._gap_analysis is not None and parsed_jd is not None:
            with (
                _timed(timings, "gap_analysis_ms"),
                p.phase("Running gap analysis") if p is not None else _noop_phase(),
            ):
                try:
                    report = self._gap_analysis.analyze(master, parsed_jd)
                    artifact = artifact.model_copy(update={"gap_report": report})
                    logger.info("Gap analysis complete: %.1f%% match", report.overall_match_pct)
                except GapGroundingError as exc:
                    failures = list(exc.failures)
                    warnings = [
                        f"Gap report grounding failure: {f.message}" for f in failures
                    ] or [f"Gap report grounding failure: {exc}"]
                    logger.warning(
                        "Gap analysis grounding failed; preserving prior report: %s", exc
                    )
                    # Preserve any prior validated gap_report; surface structured
                    # grounding failures and readable warnings on the artifact.
                    artifact = artifact.model_copy(
                        update={
                            "warnings": artifact.warnings + warnings,
                            "grounding_failures": artifact.grounding_failures + failures,
                        }
                    )
                except Exception as exc:
                    logger.warning("Gap analysis failed: %s", exc)

        # CVT-20: attach final content, selection evidence, and telemetry so
        # every entrypoint persists a complete run package (CVT-24 writer
        # fills resolved_content.json + tailoring_plan.json from these).
        # CVT-20 AC #3: validated tailoring plan — every selected ID must
        # exist in the master profile (deterministic check, never trusted
        # from the LLM), plus a code-built requirement→evidence mapping.
        master_ids = {e.id for e in master.experiences}
        unknown_ids = [eid for eid in (e.id for e in resolved.experiences) if eid not in master_ids]
        evidence_map = self._requirement_evidence_map(parsed_jd, resolved)

        used_jd_path = bool(job_description and job_description.strip())
        tailoring_plan = {
            "selected_experience_ids": [e.id for e in resolved.experiences],
            "selected_experience_count": len(resolved.experiences),
            "section_order": resolved.section_order,
            "has_summary": resolved.summary is not None,
            "experience_fact_line": experience_fact.summary_line(),
            "source": draft_source if used_jd_path else "priority-sort",
            "unknown_selected_ids": unknown_ids,
            "requirement_evidence": evidence_map,
            "draft_warnings": consolidated_warnings,
            "optimizer": optimizer_summary,
        }
        if unknown_ids:
            logger.warning("Tailoring plan contains unknown experience IDs: %s", unknown_ids)
        artifact = artifact.model_copy(
            update={
                "resolved_content": resolved,
                "tailoring_plan": tailoring_plan,
            }
        )
        return artifact

    def parse_jd(self, raw_jd: str) -> ParsedJD | None:
        """Parse a JD and return structured result. None if no parser available."""
        if self._jd_parser is None:
            return None
        try:
            return self._jd_parser.parse(raw_jd)
        except Exception as exc:
            logger.warning("JD parsing failed: %s", exc)
            return None

    def generate_cover_letter(
        self,
        content: ResolvedContent,
        parsed_jd: ParsedJD | None = None,
    ) -> CoverLetterContent | None:
        """Generate a cover letter. None if no agent available."""
        if self._cover_letter is None:
            return None
        try:
            return self._cover_letter.generate(content, parsed_jd)
        except Exception as exc:
            logger.warning("Cover letter generation failed: %s", exc)
            return None

    def analyze_gaps(
        self,
        master: MasterExperience,
        parsed_jd: ParsedJD,
    ) -> GapReport | None:
        """Run gap analysis. None if no agent available."""
        if self._gap_analysis is None:
            return None
        try:
            return self._gap_analysis.analyze(master, parsed_jd)
        except Exception as exc:
            logger.warning("Gap analysis failed: %s", exc)
            return None

    def _run_layout_loop(
        self,
        resolved: ResolvedContent,
        config: TailoredConfig,
        tmp_dir: Path,
        jd_keywords: list[str] | list[tuple[str, float]] | None,
    ) -> GenerationArtifact:
        """Run the layout loop (heuristic or agentic) and return the artifact.

        Re-invoked after the review pass applies CV edits so verification
        reflects the reviewed content.
        """
        p = self._progress
        if config.agentic_loop and self._advisor is not None:
            from .agentic_loop import AgenticLoop

            effective_llm = _make_effective_llm(
                self._llm,
                model=config.model,
                provider=config.provider,
            )
            agentic = AgenticLoop(
                renderer=self._renderer,
                advisor=self._advisor,
                llm=effective_llm,
                progress_tracker=self._progress,
                verifier=self._verifier,
            )
            with p.phase("Agentic layout loop") if p is not None else _noop_phase():
                return agentic.run(resolved, config, tmp_dir, jd_keywords=jd_keywords)
        with p.phase("Fitting layout (heuristic loop)") if p is not None else _noop_phase():
            return self._loop.run(resolved, config, tmp_dir, jd_keywords=jd_keywords)

    def _apply_enhancements(
        self,
        resolved: ResolvedContent,
        parsed_jd: ParsedJD | None,
        config: TailoredConfig,
        master: MasterExperience | None = None,
        experience_fact_line: str | None = None,
        skip_rephrase: bool = False,
        skip_summary: bool = False,
    ) -> tuple[ResolvedContent, list[GroundingFailure]]:
        """Apply optional agent enhancements to ResolvedContent.

        ``skip_rephrase``/``skip_summary`` let the consolidated-draft path
        skip work its one call already delivered (CVT-20 B).

        Returns ``(resolved, grounding_failures)`` so the pipeline can attach
        structured failure data to the GenerationArtifact.
        """
        p = self._progress
        grounding_failures: list[GroundingFailure] = []

        # Bullet enhancement
        if not skip_rephrase and config.enhance_bullets and self._bullet_enhancer is not None:
            with p.phase("Enhancing bullet points") if p is not None else _noop_phase():
                try:
                    resolved = self._bullet_enhancer.enhance(resolved, parsed_jd)
                    grounding_failures.extend(self._bullet_enhancer.grounding_failures)
                    logger.info("Bullets enhanced")
                except Exception as exc:
                    logger.warning("Bullet enhancement failed: %s", exc)

        # Summary generation
        if not skip_summary and config.generate_summary and self._summary_writer is not None:
            with p.phase("Generating professional summary") if p is not None else _noop_phase():
                try:
                    summary = self._summary_writer.write(
                        resolved, parsed_jd, experience_fact_line=experience_fact_line
                    )
                    grounding_failures.extend(self._summary_writer.grounding_failures)
                    if summary is not None:
                        resolved = resolved.model_copy(update={"summary": summary})
                    logger.info("Summary generated")
                except Exception as exc:
                    logger.warning("Summary generation failed: %s", exc)

        # Keyword optimization
        if parsed_jd is not None and self._keyword_optimizer is not None:
            with p.phase("Optimizing keywords") if p is not None else _noop_phase():
                try:
                    resolved, coverage = self._keyword_optimizer.optimize(
                        resolved, parsed_jd, master=master
                    )
                    logger.info("Keyword coverage: %.1f%%", coverage.coverage_pct)
                except Exception as exc:
                    logger.warning("Keyword optimization failed: %s", exc)

        # Section ordering
        if config.section_order:
            resolved = resolved.model_copy(
                update={"section_order": list(config.section_order)}
            )
            logger.info("Section order: %s", list(config.section_order))
        elif parsed_jd is not None and self._section_orderer is not None:
            with p.phase("Ordering sections") if p is not None else _noop_phase():
                try:
                    order = self._section_orderer.order(parsed_jd)
                    resolved = resolved.model_copy(update={"section_order": order})
                    logger.info("Section order: %s", order)
                except Exception as exc:
                    logger.warning("Section ordering failed: %s", exc)

        return resolved, grounding_failures

    def _requirement_evidence_map(
        self,
        parsed_jd: ParsedJD | None,
        resolved: ResolvedContent,
    ) -> list[dict[str, object]]:
        """Deterministically map each JD requirement to covering evidence.

        Each parsed-JD skill maps to the experience IDs whose role, company,
        keywords, or bullets mention the skill (case-insensitive substring).
        Built entirely in code — never by the LLM (CVT-20 AC #3).
        """
        if parsed_jd is None:
            return []
        mapping: list[dict[str, object]] = []
        requirements = [
            (skill.name, "required") for skill in parsed_jd.required_skills if skill.name
        ] + [(skill.name, "preferred") for skill in parsed_jd.preferred_skills if skill.name]
        for name, level in requirements:
            needle = name.lower()
            evidence: list[str] = []
            for exp in resolved.experiences:
                haystack = " ".join(
                    [exp.role, exp.company, *(exp.keywords or []), *exp.bullets]
                ).lower()
                if needle in haystack:
                    evidence.append(exp.id)
            mapping.append(
                {"requirement": name, "level": level, "evidence_experience_ids": evidence}
            )
        return mapping

    def _resolve_with_ai(
        self,
        master: MasterExperience,
        job_description: str,
        config: TailoredConfig,
    ) -> ResolvedContent:
        """Check cache, then fall back to SelectionAgent."""
        cache_key = self._cache_key(master, job_description, config)

        # Try cache
        if self._cache is not None:
            try:
                cached = self._cache.get(cache_key)
                if cached is not None:
                    logger.info("Cache hit for key %s", cache_key[:12])
                    return cached
            except Exception as exc:
                logger.warning("Cache read failed: %s", exc)

        # Cache miss — run SelectionAgent with effective LLM (may override model/provider)
        effective_llm = _make_effective_llm(
            self._llm,
            model=config.model,
            provider=config.provider,
        )
        agent = _make_selection_agent(effective_llm, progress_tracker=self._progress)
        resolved = agent.select(master, job_description, config)

        # Store in cache
        if self._cache is not None:
            try:
                self._cache.set(cache_key, resolved)
            except Exception as exc:
                logger.warning("Cache write failed: %s", exc)

        return resolved

    # ── helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _cache_key(
        master: MasterExperience,
        job_description: str,
        config: TailoredConfig | None = None,
    ) -> str:
        """Stable hash of (master JSON, job_description, allow_rephrasing).

        allow_rephrasing MUST be part of the key: a cache entry produced with
        rephrasing disabled contains original bullets. Serving it for an
        allow_rephrasing=True request would silently skip rephrasing.
        """
        allow_rephrasing = config.allow_rephrasing if config else False
        payload = master.model_dump_json() + job_description + str(allow_rephrasing)
        return hashlib.sha256(payload.encode()).hexdigest()
