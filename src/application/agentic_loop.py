"""AgenticLoop — AI-guided layout constraint controller.

Unlike HeuristicLoop which follows a fixed A→B→C→D order, AgenticLoop
asks an LLM advisor to choose the best adjustment strategy per iteration.

The advisor can suggest:
  - spacing: reduce margins/gutters
  - font: reduce font size
  - rephrase_bullet: shorten a specific bullet (AI-driven)
  - prune_section: remove a section (skills/projects/education)
  - prune_experience: remove lowest-priority experience

Falls back to deterministic HeuristicLoop if the advisor fails.

Dependency rule: domain/ and application/ports ONLY.
MUST NOT import from infra/, selection.py, grounding.py, or litellm.
"""

from __future__ import annotations

import dataclasses
import logging
from pathlib import Path
from typing import TYPE_CHECKING

from ..domain.actions import (
    FontAction,
    NoOpAction,
    PruneAction,
    PruneSectionAction,
    RephraseBulletAction,
    SpacingAction,
)
from ..domain.models import GenerationArtifact, LayoutParams, ResolvedContent, TailoredConfig
from ..domain.state import GenerationState
from .loop import derive_candidate_skills, derive_fallback_keywords
from .ports import LLMClientPort, LoopAdvisorPort, RendererPort, VerifierPort

if TYPE_CHECKING:
    from ..infra.progress import PhaseTracker

logger = logging.getLogger(__name__)

MAX_ITERATIONS = 15
SPACING_MARGIN_DELTA_PT = -4.0
SPACING_GUTTER_DELTA_PT = -1.0
SECTION_PRUNE_ORDER = ["skills", "projects", "education"]


class AgenticLoop:
    """AI-guided loop that asks an advisor which adjustment to make next.

    Example::

        loop = AgenticLoop(renderer=renderer, advisor=advisor, llm=llm)
        artifact = loop.run(content, config, tmp_dir)
    """

    def __init__(
        self,
        renderer: RendererPort,
        advisor: LoopAdvisorPort,
        llm: LLMClientPort,
        progress_tracker: PhaseTracker | None = None,
        verifier: VerifierPort | None = None,
    ) -> None:
        self._renderer = renderer
        self._advisor = advisor
        self._llm = llm
        self._progress = progress_tracker
        self._verifier = verifier

    def run(
        self,
        content: ResolvedContent,
        config: TailoredConfig,
        tmp_dir: Path,
        jd_keywords: list[str] | list[tuple[str, float]] | None = None,
    ) -> GenerationArtifact:
        """Run the agentic loop."""
        pdf_bytes, page_count = self._renderer.render(content, LayoutParams(), tmp_dir)
        state = GenerationState(
            layout=LayoutParams(),
            content=content,
            page_count=page_count,
            actions=(),
            warnings=(),
        )
        if state.page_count <= config.max_pages:
            return self._finish(state, pdf_bytes, config, jd_keywords)

        p = self._progress
        _iter = p.iter("Advisor iterations", range(MAX_ITERATIONS)) if p else range(MAX_ITERATIONS)
        for _ in _iter:
            actions_taken = [a.kind for a in state.actions]
            try:
                suggestion = self._advisor.suggest_action(
                    content=state.content,
                    layout=state.layout,
                    page_count=state.page_count,
                    max_pages=config.max_pages,
                    actions_taken=actions_taken,
                )
            except Exception as exc:
                logger.warning("Advisor failed: %s — falling back to prune", exc)
                suggestion = "prune_experience"

            if suggestion == "done":
                break
            elif suggestion == "spacing":
                pdf_bytes, state = self._apply_spacing(state, tmp_dir)
            elif suggestion == "font":
                pdf_bytes, state = self._apply_font(state, config, tmp_dir)
            elif suggestion == "rephrase_bullet":
                pdf_bytes, state = self._apply_rephrase(state, tmp_dir)
            elif suggestion == "prune_section":
                pdf_bytes, state = self._apply_prune_section(state, tmp_dir)
            elif suggestion == "prune_experience":
                pdf_bytes, state = self._apply_prune_experience(state, config, tmp_dir)
            else:
                logger.warning("Unknown suggestion %r, treating as noop", suggestion)
                noop = NoOpAction(reason=f"unknown-suggestion: {suggestion}")
                state = state.apply_action(noop, state.page_count)

            if state.page_count <= config.max_pages:
                return self._finish(state, pdf_bytes, config, jd_keywords)

        if state.page_count > config.max_pages:
            state = state.add_warning(
                "Agentic loop: cannot fit within max_pages; emitting oversized PDF"
            )

        return self._finish(state, pdf_bytes, config, jd_keywords)

    # ── adjustment strategies ────────────────────────────────────────────────

    def _apply_spacing(
        self,
        state: GenerationState,
        tmp_dir: Path,
    ) -> tuple[bytes, GenerationState]:
        action = SpacingAction(
            delta_margin_pt=SPACING_MARGIN_DELTA_PT,
            delta_gutter_pt=SPACING_GUTTER_DELTA_PT,
        )
        candidate_layout = state._apply_layout(action)
        pdf_bytes, page_count = self._renderer.render(
            state.content,
            candidate_layout,
            tmp_dir,
        )
        return pdf_bytes, state.apply_action(action, page_count)

    def _apply_font(
        self,
        state: GenerationState,
        config: TailoredConfig,
        tmp_dir: Path,
    ) -> tuple[bytes, GenerationState]:
        new_size = max(config.min_font_size_pt, state.layout.font_size_pt - 0.5)
        action = FontAction(new_font_size_pt=new_size)
        candidate_layout = state._apply_layout(action)
        pdf_bytes, page_count = self._renderer.render(
            state.content,
            candidate_layout,
            tmp_dir,
        )
        return pdf_bytes, state.apply_action(action, page_count)

    def _apply_rephrase(
        self,
        state: GenerationState,
        tmp_dir: Path,
    ) -> tuple[bytes, GenerationState]:
        """Ask LLM to shorten the longest bullet, then re-render."""
        longest_exp_id = ""
        longest_idx = 0
        longest_len = 0
        for exp in state.content.experiences:
            for i, bullet in enumerate(exp.bullets):
                if len(bullet) > longest_len:
                    longest_len = len(bullet)
                    longest_exp_id = exp.id
                    longest_idx = i

        if not longest_exp_id or longest_len < 20:
            noop = NoOpAction(reason="no-bullet-to-shorten")
            return b"", state.apply_action(noop, state.page_count)

        # Find the original bullet
        original = ""
        for exp in state.content.experiences:
            if exp.id == longest_exp_id:
                original = exp.bullets[longest_idx]
                break

        try:
            shortened = self._llm.complete(
                system=(
                    "You are a concise CV editor. Shorten the following bullet point "
                    "to be more concise while preserving all key facts, metrics, and "
                    "technologies. Return ONLY the shortened text, no quotes or explanation."
                ),
                user=original,
            ).strip()
            if len(shortened) >= len(original) or not shortened:
                noop = NoOpAction(reason="rephrase-not-shorter")
                return b"", state.apply_action(noop, state.page_count)
        except Exception as exc:
            logger.warning("Rephrase failed: %s", exc)
            noop = NoOpAction(reason=f"rephrase-failed: {exc}")
            return b"", state.apply_action(noop, state.page_count)

        # Apply the rephrase
        new_experiences = []
        for exp in state.content.experiences:
            if exp.id == longest_exp_id:
                new_bullets = list(exp.bullets)
                new_bullets[longest_idx] = shortened
                new_experiences.append(exp.model_copy(update={"bullets": new_bullets}))
            else:
                new_experiences.append(exp)
        new_content = state.content.model_copy(update={"experiences": new_experiences})

        action = RephraseBulletAction(
            experience_id=longest_exp_id,
            bullet_index=longest_idx,
            original=original,
            rephrased=shortened,
        )
        pdf_bytes, page_count = self._renderer.render(
            new_content,
            state.layout,
            tmp_dir,
        )
        return pdf_bytes, state.apply_action(action, page_count, new_content)

    def _apply_prune_section(
        self,
        state: GenerationState,
        tmp_dir: Path,
    ) -> tuple[bytes, GenerationState]:
        for section in SECTION_PRUNE_ORDER:
            section_data = getattr(state.content, section, None)
            if not section_data:
                continue
            action = PruneSectionAction(section=section, pruning_score=0.3)
            new_content = state.content.without_section(section)
            pdf_bytes, page_count = self._renderer.render(
                new_content,
                state.layout,
                tmp_dir,
            )
            return pdf_bytes, state.apply_action(action, page_count, new_content)
        noop = NoOpAction(reason="no-sections-left")
        return b"", state.apply_action(noop, state.page_count)

    def _apply_prune_experience(
        self,
        state: GenerationState,
        config: TailoredConfig,
        tmp_dir: Path,
    ) -> tuple[bytes, GenerationState]:
        if len(state.content.experiences) <= 1:
            noop = NoOpAction(reason="only-one-experience")
            return b"", state.apply_action(noop, state.page_count)

        scores = {
            exp.id: state.pruning_score(exp.id, config.alpha) for exp in state.content.experiences
        }
        worst_id = min(scores, key=scores.__getitem__)
        action = PruneAction(
            pruned_experience_id=worst_id,
            pruning_score=scores[worst_id],
        )
        new_experiences = [e for e in state.content.experiences if e.id != worst_id]
        new_content = state.content.model_copy(update={"experiences": new_experiences})
        pdf_bytes, page_count = self._renderer.render(
            new_content,
            state.layout,
            tmp_dir,
        )
        return pdf_bytes, state.apply_action(action, page_count, new_content)

    # ── helpers ──────────────────────────────────────────────────────────────

    def _finish(
        self,
        state: GenerationState,
        pdf_bytes: bytes,
        config: TailoredConfig,
        jd_keywords: list[str] | list[tuple[str, float]] | None,
    ) -> GenerationArtifact:
        """Final gate: verify the rendered PDF, then build the artifact."""
        artifact = self._make_artifact(state, pdf_bytes)
        if self._verifier is None:
            return artifact
        content = state.content
        result = self._verifier.verify_pdf_output(
            pdf_bytes,
            expected_pages=config.max_pages,
            jd_keywords=jd_keywords
            if jd_keywords is not None
            else derive_fallback_keywords(content),
            contact=content.personal,
            section_order=content.section_order,
            candidate_skills=derive_candidate_skills(content),
        )
        artifact = artifact.model_copy(update={"verification": result})
        if result.warnings:
            artifact = artifact.model_copy(
                update={"warnings": artifact.warnings + list(result.warnings)}
            )
        return artifact

    def _make_artifact(
        self,
        state: GenerationState,
        pdf_bytes: bytes,
    ) -> GenerationArtifact:
        return GenerationArtifact(
            pdf_bytes=pdf_bytes,
            final_page_count=state.page_count,
            final_layout=state.layout,
            action_log=[dataclasses.asdict(a) for a in state.actions],
            warnings=list(state.warnings),
        )
