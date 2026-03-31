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
from pathlib import Path

from ..domain.models import (
    GenerationArtifact,
    MasterExperience,
    ResolvedContent,
    TailoredConfig,
)
from .loop import HeuristicLoop
from .ports import CachePort, LLMClientPort, LoopAdvisorPort, RendererPort

logger = logging.getLogger(__name__)


# Lazy import to avoid pulling infra into application at module level.
# SelectionAgent is constructed only when an LLM path is actually used.
def _make_selection_agent(llm: LLMClientPort):  # noqa: ANN202
    from ..infra.selection import SelectionAgent

    return SelectionAgent(llm=llm)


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
    ) -> None:
        self._llm = llm
        self._renderer = renderer
        self._cache = cache
        self._advisor = advisor
        self._loop = HeuristicLoop(renderer)

    def run(
        self,
        master: MasterExperience,
        job_description: str | None,
        config: TailoredConfig,
        tmp_dir: Path,
    ) -> GenerationArtifact:
        """Run the full pipeline. Returns GenerationArtifact.

        Flow:
          1. If JD provided: compute cache key, check cache.
          2. Cache hit  → skip AI, go straight to HeuristicLoop.
          3. Cache miss → SelectionAgent, store result, then HeuristicLoop.
          4. No JD → build ResolvedContent from master sorted by priority.
          5. Return GenerationArtifact.

        Raises:
            SelectionError: AI selection fails.
            RenderError: Typst compilation fails.
        """
        if job_description and job_description.strip():
            # AI path: score and optionally rephrase
            resolved = self._resolve_with_ai(master, job_description.strip(), config)
        else:
            # Non-AI path: no JD provided (or empty/whitespace-only), sort by priority
            if job_description is not None:
                logger.debug("Empty job_description provided; using non-AI path")
            sorted_experiences = sorted(
                master.experiences, key=lambda e: e.priority, reverse=True
            )
            resolved = ResolvedContent(
                experiences=sorted_experiences,
                personal=master.personal,
                skills=master.skills,
                projects=master.projects,
                education=master.education,
            )

        if config.agentic_loop and self._advisor is not None:
            from .agentic_loop import AgenticLoop
            agentic = AgenticLoop(
                renderer=self._renderer, advisor=self._advisor, llm=self._llm,
            )
            return agentic.run(resolved, config, tmp_dir)
        return self._loop.run(resolved, config, tmp_dir)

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

        # Cache miss — run SelectionAgent
        agent = _make_selection_agent(self._llm)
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
        master: MasterExperience, job_description: str, config: TailoredConfig | None = None,
    ) -> str:
        """Stable hash of (master JSON, job_description, allow_rephrasing).

        allow_rephrasing MUST be part of the key: a cache entry produced with
        rephrasing disabled contains original bullets. Serving it for an
        allow_rephrasing=True request would silently skip rephrasing.
        """
        allow_rephrasing = config.allow_rephrasing if config else False
        payload = master.model_dump_json() + job_description + str(allow_rephrasing)
        return hashlib.sha256(payload.encode()).hexdigest()
