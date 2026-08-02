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
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from ..domain.models import (
    CoverLetterContent,
    GapReport,
    GenerationArtifact,
    MasterExperience,
    ParsedJD,
    ResolvedContent,
    TailoredConfig,
)
from .loop import HeuristicLoop
from .ports import (
    BulletEnhancerPort,
    CachePort,
    CoverLetterPort,
    GapAnalysisPort,
    JDParserPort,
    KeywordOptimizerPort,
    LLMClientPort,
    LoopAdvisorPort,
    RendererPort,
    SectionOrdererPort,
    SummaryWriterPort,
    TemplateSelectorPort,
    VerifierPort,
)

if TYPE_CHECKING:
    from ..infra.progress import PhaseTracker

logger = logging.getLogger(__name__)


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
        progress_tracker: PhaseTracker | None = None,
    ) -> None:
        self._llm = llm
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
        self._progress = progress_tracker
        self._loop = HeuristicLoop(renderer, progress_tracker=progress_tracker, verifier=verifier)

    def run(
        self,
        master: MasterExperience,
        job_description: str | None,
        config: TailoredConfig,
        tmp_dir: Path,
    ) -> GenerationArtifact:
        """Run the full pipeline. Returns GenerationArtifact.

        Flow:
          1. If JD provided: parse JD, compute cache key, check cache.
          2. Cache hit  → skip AI, go straight to HeuristicLoop.
          3. Cache miss → SelectionAgent, store result, then HeuristicLoop.
          4. No JD → build ResolvedContent from master sorted by priority.
          5. Apply optional enhancements (summary, keywords, bullet enhancement).
          6. Return GenerationArtifact.

        Raises:
            SelectionError: AI selection fails.
            RenderError: Typst compilation fails.
        """
        p = self._progress
        parsed_jd: ParsedJD | None = None

        if job_description and job_description.strip():
            # Parse JD if parser available
            if self._jd_parser is not None:
                with p.phase("Parsing job description") if p is not None else _noop_phase():
                    try:
                        parsed_jd = self._jd_parser.parse(job_description.strip())
                        logger.info(
                            "JD parsed: title=%s, company=%s", parsed_jd.title, parsed_jd.company
                        )
                    except Exception as exc:
                        logger.warning("JD parsing failed, using raw text: %s", exc)

            # AI path: score and optionally rephrase
            with p.phase("Selecting and scoring experiences") if p is not None else _noop_phase():
                resolved = self._resolve_with_ai(master, job_description.strip(), config)
        else:
            # Non-AI path: no JD provided (or empty/whitespace-only), sort by priority
            if job_description is not None:
                logger.debug("Empty job_description provided; using non-AI path")
            sorted_experiences = sorted(master.experiences, key=lambda e: e.priority, reverse=True)
            resolved = ResolvedContent(
                experiences=sorted_experiences,
                personal=master.personal,
                skills=master.skills,
                projects=master.projects,
                education=master.education,
            )

        # Apply optional enhancements
        resolved = self._apply_enhancements(resolved, parsed_jd, config)

        # JD skill names (with priority) for ATS keyword verification.
        # None → loops fall back to content-derived keywords.
        jd_keywords = None
        if parsed_jd is not None:
            jd_keywords = [
                *( (skill.name, 1.0) for skill in parsed_jd.required_skills if skill.name ),
                *( (skill.name, 0.5) for skill in parsed_jd.preferred_skills if skill.name ),
            ]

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
                artifact = agentic.run(resolved, config, tmp_dir, jd_keywords=jd_keywords)
        else:
            with p.phase("Fitting layout (heuristic loop)") if p is not None else _noop_phase():
                artifact = self._loop.run(resolved, config, tmp_dir, jd_keywords=jd_keywords)

        # Cover letter
        if config.generate_cover_letter and self._cover_letter is not None:
            with p.phase("Generating cover letter") if p is not None else _noop_phase():
                try:
                    cl = self._cover_letter.generate(resolved, parsed_jd)
                    artifact = artifact.model_copy(update={"cover_letter": cl})
                    logger.info("Cover letter generated")
                except Exception as exc:
                    logger.warning("Cover letter generation failed: %s", exc)

        # Gap report
        if config.gap_report and self._gap_analysis is not None and parsed_jd is not None:
            with p.phase("Running gap analysis") if p is not None else _noop_phase():
                try:
                    report = self._gap_analysis.analyze(master, parsed_jd)
                    artifact = artifact.model_copy(update={"gap_report": report})
                    logger.info("Gap analysis complete: %.1f%% match", report.overall_match_pct)
                except Exception as exc:
                    logger.warning("Gap analysis failed: %s", exc)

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

    def _apply_enhancements(
        self,
        resolved: ResolvedContent,
        parsed_jd: ParsedJD | None,
        config: TailoredConfig,
    ) -> ResolvedContent:
        """Apply optional agent enhancements to ResolvedContent."""
        p = self._progress

        # Bullet enhancement
        if config.enhance_bullets and self._bullet_enhancer is not None:
            with p.phase("Enhancing bullet points") if p is not None else _noop_phase():
                try:
                    resolved = self._bullet_enhancer.enhance(resolved, parsed_jd)
                    logger.info("Bullets enhanced")
                except Exception as exc:
                    logger.warning("Bullet enhancement failed: %s", exc)

        # Summary generation
        if config.generate_summary and self._summary_writer is not None:
            with p.phase("Generating professional summary") if p is not None else _noop_phase():
                try:
                    summary = self._summary_writer.write(resolved, parsed_jd)
                    resolved = resolved.model_copy(update={"summary": summary})
                    logger.info("Summary generated")
                except Exception as exc:
                    logger.warning("Summary generation failed: %s", exc)

        # Keyword optimization
        if parsed_jd is not None and self._keyword_optimizer is not None:
            with p.phase("Optimizing keywords") if p is not None else _noop_phase():
                try:
                    resolved, coverage = self._keyword_optimizer.optimize(resolved, parsed_jd)
                    logger.info("Keyword coverage: %.1f%%", coverage.coverage_pct)
                except Exception as exc:
                    logger.warning("Keyword optimization failed: %s", exc)

        # Section ordering
        if parsed_jd is not None and self._section_orderer is not None:
            with p.phase("Ordering sections") if p is not None else _noop_phase():
                try:
                    order = self._section_orderer.order(parsed_jd)
                    resolved = resolved.model_copy(update={"section_order": order})
                    logger.info("Section order: %s", order)
                except Exception as exc:
                    logger.warning("Section ordering failed: %s", exc)

        return resolved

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
