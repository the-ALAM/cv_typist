"""BulletEnhancer — rewrites bullets for maximum impact.

Applies STAR format, quantification, and action verb optimization.
GroundingGuard validates all changes.

Dependency rule: domain/ + application/ports + infra/llm + infra/grounding.
"""

from __future__ import annotations

import json
import logging

from ..application.ports import LLMClientPort
from ..domain.models import (
    ExperienceItem,
    ParsedJD,
    ResolvedContent,
)
from .grounding import GroundingGuard
from .skill_loader import load_skill_prompt_or_default

logger = logging.getLogger(__name__)

_FALLBACK_ENHANCE_PROMPT = (
    "You are a CV bullet point enhancement expert. You will receive bullet points "
    "from a work experience and optionally a job description.\n"
    "Rewrite each bullet to maximize impact using these techniques:\n"
    "1. Start with a strong action verb (Designed, Led, Built, Reduced, etc.)\n"
    "2. Apply STAR format where appropriate (Situation, Task, Action, Result)\n"
    "3. Quantify achievements where numbers already exist (do NOT invent metrics)\n"
    "4. Emphasize aspects most relevant to the job description if provided\n\n"
    "Rules:\n"
    "1. Do NOT invent new metrics, percentages, or facts.\n"
    "2. Do NOT change company names, job titles, or dates.\n"
    "3. Do NOT add technologies not mentioned in the original.\n"
    "4. Keep the same number of bullets as input.\n"
    "5. Each bullet should be 1-2 lines maximum.\n"
    "6. Return ONLY a valid JSON array of strings. No explanation, no markdown."
)

ENHANCE_SYSTEM_PROMPT = load_skill_prompt_or_default(
    "bullet_enhancer", _FALLBACK_ENHANCE_PROMPT
)


class BulletEnhancer:
    """Enhances bullet points for maximum impact with grounding validation.

    Example::

        enhancer = BulletEnhancer(llm=llm_client)
        enhanced = enhancer.enhance(content, parsed_jd)
    """

    def __init__(self, llm: LLMClientPort) -> None:
        self._llm = llm
        self._guard = GroundingGuard(llm=llm)

    def enhance(
        self,
        content: ResolvedContent,
        parsed_jd: ParsedJD | None = None,
    ) -> ResolvedContent:
        """Return content with enhanced bullets. Falls back to originals on failure."""
        enhanced_experiences: list[ExperienceItem] = []

        for exp in content.experiences:
            new_bullets = self._enhance_bullets(exp, parsed_jd)
            if new_bullets is not None:
                candidate = exp.model_copy(update={"bullets": new_bullets})
                # Validate via GroundingGuard
                if self._validate_grounding(exp, candidate):
                    enhanced_experiences.append(candidate)
                else:
                    logger.warning(
                        "Enhanced bullets for %s failed grounding; keeping originals",
                        exp.id,
                    )
                    enhanced_experiences.append(exp)
            else:
                enhanced_experiences.append(exp)

        return content.model_copy(update={"experiences": enhanced_experiences})

    def _enhance_bullets(
        self, exp: ExperienceItem, parsed_jd: ParsedJD | None
    ) -> list[str] | None:
        """Enhance bullets for a single experience. Returns None on failure."""
        bullets_json = json.dumps(exp.bullets)
        user_parts = [
            f"Experience: {exp.role} at {exp.company}",
            f"Original bullets (JSON array):\n{bullets_json}",
        ]
        if parsed_jd and parsed_jd.raw_text:
            user_parts.insert(
                0, f"Job Description Context:\n{parsed_jd.raw_text[:300]}"
            )

        user_msg = "\n\n".join(user_parts)

        for attempt in range(2):
            try:
                response = self._llm.complete(
                    system=ENHANCE_SYSTEM_PROMPT,
                    user=user_msg,
                )
                # Strip markdown code fences
                text = response.strip()
                if text.startswith("```"):
                    import re
                    text = re.sub(r"^```(?:json)?\s*\n?", "", text)
                    text = re.sub(r"\n?```\s*$", "", text)

                enhanced = json.loads(text.strip())
                if not isinstance(enhanced, list):
                    raise ValueError(f"Expected JSON array, got {type(enhanced).__name__}")
                if len(enhanced) != len(exp.bullets):
                    raise ValueError(
                        f"Bullet count mismatch: got {len(enhanced)}, "
                        f"expected {len(exp.bullets)}"
                    )
                return [str(b) for b in enhanced]
            except Exception as exc:
                if attempt == 0:
                    logger.warning(
                        "Bullet enhancement failed for %s, retrying: %s", exp.id, exc
                    )
                    continue
                logger.warning(
                    "Bullet enhancement failed for %s after retry: %s", exp.id, exc
                )
                return None

        return None

    def _validate_grounding(
        self, original: ExperienceItem, enhanced: ExperienceItem
    ) -> bool:
        """Check that enhanced bullets pass grounding validation."""
        for orig_bullet, new_bullet in zip(
            original.bullets, enhanced.bullets, strict=True
        ):
            if orig_bullet == new_bullet:
                continue
            try:
                is_valid, reason = self._guard.validate_bullet(orig_bullet, new_bullet)
                if not is_valid:
                    logger.warning("Grounding check failed: %s", reason)
                    return False
            except Exception as exc:
                logger.warning("Grounding check error: %s", exc)
                return False
        return True
