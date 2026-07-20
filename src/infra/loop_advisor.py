"""LoopAdvisor — LLM-backed implementation of LoopAdvisorPort.

Asks the LLM to choose the best adjustment strategy given current CV state.

Dependency rule: domain/ + application/ports + infra/llm.
"""

from __future__ import annotations

import json
import logging

from ..application.ports import LLMClientPort
from ..domain.models import LayoutParams, ResolvedContent
from .skill_loader import load_skill_prompt_or_default

logger = logging.getLogger(__name__)

_FALLBACK_ADVISOR_PROMPT = """\
You are a CV layout optimizer. Given a CV's current state, suggest the BEST single \
adjustment to fit it within the page limit.

Available actions:
- "spacing": Reduce margins and gutters (good when slightly over, preserves readability)
- "font": Reduce font size by 0.5pt (moderate space savings, slight readability cost)
- "rephrase_bullet": Shorten the longest bullet point (good when a few lines over)
- "prune_section": Remove skills/projects/education section (significant space savings)
- "prune_experience": Remove the least relevant work experience (last resort)
- "done": Stop trying (only if nothing else can help)

Rules:
1. Prefer rephrase_bullet over font/spacing when the CV is only 1-2 lines over.
2. Prefer spacing over font reduction when margins are still large.
3. Prefer prune_section over prune_experience.
4. Don't suggest the same action repeatedly if it hasn't helped.
5. Return ONLY a valid JSON object: {"action": "<action_name>", "reason": "<brief reason>"}
"""

ADVISOR_SYSTEM_PROMPT = load_skill_prompt_or_default("loop_advisor", _FALLBACK_ADVISOR_PROMPT)


class LoopAdvisor:
    """LLM-backed LoopAdvisorPort implementation.

    Example::

        advisor = LoopAdvisor(llm=llm_client)
        action = advisor.suggest_action(content, layout, 2, 1, [])
    """

    def __init__(self, llm: LLMClientPort) -> None:
        self._llm = llm

    def suggest_action(
        self,
        content: ResolvedContent,
        layout: LayoutParams,
        page_count: int,
        max_pages: int,
        actions_taken: list[str],
    ) -> str:
        """Ask the LLM which adjustment to make next."""
        # Build a concise state summary for the LLM
        exp_summary = []
        for exp in content.experiences:
            bullet_lens = [len(b) for b in exp.bullets]
            exp_summary.append(
                f"  - {exp.id}: {exp.role} ({len(exp.bullets)} bullets, "
                f"longest={max(bullet_lens) if bullet_lens else 0} chars)"
            )

        sections_present = []
        if content.skills:
            sections_present.append("skills")
        if content.projects:
            sections_present.append(f"projects ({len(content.projects)})")
        if content.education:
            sections_present.append(f"education ({len(content.education)})")

        user_msg = (
            f"Current state:\n"
            f"- Pages: {page_count} (target: {max_pages})\n"
            f"- Font: {layout.font_size_pt}pt, Margin: {layout.margin_pt}pt, "
            f"Gutter: {layout.gutter_pt}pt\n"
            f"- Experiences ({len(content.experiences)}):\n" + "\n".join(exp_summary) + "\n"
            f"- Sections present: {', '.join(sections_present) or 'none'}\n"
            f"- Actions already taken: {actions_taken or 'none'}\n"
            f"\nWhat single adjustment should I make?"
        )

        try:
            response = self._llm.complete(
                system=ADVISOR_SYSTEM_PROMPT,
                user=user_msg,
            )
            parsed = json.loads(response)
            if isinstance(parsed, dict) and "action" in parsed:
                action = parsed["action"]
                reason = parsed.get("reason", "")
                logger.info("Advisor suggests %r: %s", action, reason)
                valid_actions = {
                    "spacing",
                    "font",
                    "rephrase_bullet",
                    "prune_section",
                    "prune_experience",
                    "done",
                }
                if action in valid_actions:
                    return action
                logger.warning("Advisor returned invalid action %r", action)
        except Exception as exc:
            logger.warning("Advisor LLM call failed: %s", exc)

        # Fallback: simple heuristic based on actions taken
        return self._fallback(layout, content, actions_taken)

    def _fallback(
        self,
        layout: LayoutParams,
        content: ResolvedContent,
        actions_taken: list[str],
    ) -> str:
        """Deterministic fallback when LLM advisor fails."""
        spacing_count = actions_taken.count("spacing")
        font_count = actions_taken.count("font")

        if spacing_count < 3 and layout.margin_pt > 24.0:
            return "spacing"
        if font_count < 4 and layout.font_size_pt > 8.5:
            return "font"
        for section in ["skills", "projects", "education"]:
            if getattr(content, section, None):
                return "prune_section"
        if len(content.experiences) > 1:
            return "prune_experience"
        return "done"
