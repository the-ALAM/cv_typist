"""SelectionAgent — ranks and optionally rephrases experience items.

Input:  MasterExperience + JobDescription text
Output: ResolvedContent (filtered, ranked, bullets optionally rewritten)

MUST NOT be imported by HeuristicLoop or anything in application/.
All LLM calls go through llm.py, never directly to litellm.

Dependency rule: domain/ + application/ports + infra/llm + infra/grounding.
"""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING

from ..application.ports import LLMClientPort
from ..domain.exceptions import SelectionError
from ..domain.models import (
    ExperienceItem,
    MasterExperience,
    ResolvedContent,
    TailoredConfig,
)
from .grounding import GroundingGuard
from .skill_loader import load_skill_prompt_or_default

if TYPE_CHECKING:
    from .progress import PhaseTracker

logger = logging.getLogger(__name__)

_FALLBACK_SCORING_PROMPT = (
    "You are a CV relevance scorer. You will receive a job description and a list of "
    "work experiences.\n"
    "Score each experience on a scale from 0.0 to 1.0 based on how relevant it is to "
    "the job description.\n"
    "1.0 = highly relevant, 0.0 = irrelevant.\n"
    "Return ONLY a valid JSON object mapping experience ID to score. "
    "No explanation, no markdown."
)

_FALLBACK_REPHRASING_PROMPT = (
    "You are a CV editor. You will receive a set of bullet points from a work "
    "experience and a job description.\n"
    "Rewrite each bullet point to better highlight its relevance to the job description.\n"
    "Rules you must follow:\n"
    "1. Do NOT invent new metrics, percentages, or numbers that are not in the original.\n"
    "2. Do NOT change the company name, job title, or employment dates.\n"
    "3. Do NOT add new technologies or skills that are not mentioned in the original bullet.\n"
    "4. Keep the same number of bullets as the input.\n"
    "5. Return ONLY a valid JSON array of strings. No explanation, no markdown, no extra fields."
)

SCORING_SYSTEM_PROMPT = load_skill_prompt_or_default(
    "selection", _FALLBACK_SCORING_PROMPT, "System Prompt: Scoring"
)

REPHRASING_SYSTEM_PROMPT = load_skill_prompt_or_default(
    "selection", _FALLBACK_REPHRASING_PROMPT, "System Prompt: Rephrasing"
)


class SelectionAgent:
    """Ranks MasterExperience items against a JD and produces ResolvedContent.

    If config.allow_rephrasing is True, bullet points are rewritten to
    highlight JD keywords — but GroundingGuard must verify the result before
    it is returned.

    Example::

        agent = SelectionAgent(llm=llm_client)
        resolved = agent.select(master, jd_text, config)
    """

    def __init__(
        self,
        llm: LLMClientPort,
        progress_tracker: PhaseTracker | None = None,
    ) -> None:
        self._llm = llm
        self._guard = GroundingGuard(llm=llm)
        self._progress = progress_tracker

    def select(
        self,
        master: MasterExperience,
        job_description: str,
        config: TailoredConfig,
    ) -> ResolvedContent:
        """Return ranked/rephrased content ready for the HeuristicLoop.

        Raises:
            SelectionError: if the LLM fails or returns unparseable JSON.
        """
        # Step 1: Score all experiences against the JD
        scores = self._score_experiences(master.experiences, job_description)

        # Step 2: Assign match_scores to experiences
        scored_items: list[ExperienceItem] = []
        for exp in master.experiences:
            score = scores.get(exp.id, 0.0)
            scored_items.append(exp.model_copy(update={"match_score": score}))

        # Step 3: Optionally rephrase bullets
        warnings: list[str] = []
        if config.allow_rephrasing:
            rephrased_items: list[ExperienceItem] = []
            p = self._progress
            _items = p.iter("Rephrasing bullets", scored_items) if p else scored_items
            for item in _items:
                new_bullets = self._rephrase_bullets(item, job_description)
                if new_bullets is not None:
                    candidate = item.model_copy(update={"bullets": new_bullets})
                    # Step 4: Grounding check per item
                    try:
                        source_for_check = MasterExperience(
                            experiences=[exp for exp in master.experiences if exp.id == item.id]
                        )
                        resolved_check = ResolvedContent(experiences=[candidate])
                        self._guard.verify(resolved_check, source_for_check)
                        rephrased_items.append(candidate)
                    except Exception as exc:
                        logger.warning(
                            "Grounding failed for %s, keeping original: %s", item.id, exc
                        )
                        warnings.append(
                            f"Grounding failed for {item.id}: {exc}; kept original bullets"
                        )
                        rephrased_items.append(item)
                else:
                    rephrased_items.append(item)
            scored_items = rephrased_items

        # Step 5: Sort by match_score descending
        scored_items.sort(
            key=lambda e: e.match_score if e.match_score is not None else 0.0,
            reverse=True,
        )

        return ResolvedContent(
            experiences=scored_items,
            personal=master.personal,
            skills=master.skills,
            projects=master.projects,
            education=master.education,
            job_description=job_description,
            metadata={"warnings": "; ".join(warnings)} if warnings else {},
        )

    def _score_experiences(self, experiences: list[ExperienceItem], jd: str) -> dict[str, float]:
        """Score each experience against the JD via LLM.

        Returns dict mapping experience ID to score in [0.0, 1.0].
        Raises SelectionError after one retry: silent all-zero scores would
        bypass the designed degraded fallback (AC #7 CVT-20) and surface as
        a valid-looking but unranked CV.
        """
        exp_summaries = []
        for exp in experiences:
            summary = f"ID: {exp.id} | Role: {exp.role} at {exp.company} | "
            summary += "Bullets: " + "; ".join(exp.bullets)
            exp_summaries.append(summary)

        user_msg = f"Job Description:\n{jd}\n\nExperiences:\n" + "\n".join(exp_summaries)

        last_exc: Exception | None = None
        for attempt in range(2):
            try:
                response = self._llm.complete(
                    system=SCORING_SYSTEM_PROMPT,
                    user=user_msg,
                )
                scores = json.loads(response)
                if not isinstance(scores, dict):
                    raise ValueError(f"Expected JSON object, got {type(scores).__name__}")
                result: dict[str, float] = {}
                for exp_id, score in scores.items():
                    result[exp_id] = max(0.0, min(1.0, float(score)))
                return result
            except Exception as exc:
                last_exc = exc
                if attempt == 0:
                    logger.warning("Scoring parse failed, retrying: %s", exc)
                    continue
                logger.warning("Scoring failed after retry: %s", exc)

        raise SelectionError(
            f"Scoring failed after retry: {last_exc}"
        )

    def _rephrase_bullets(self, item: ExperienceItem, jd: str) -> list[str] | None:
        """Rephrase bullets for a single experience item.

        Returns rephrased bullets list, or None if rephrasing fails.
        """
        bullets_json = json.dumps(item.bullets)
        user_msg = (
            f"Job Description:\n{jd}\n\n"
            f"Experience: {item.role} at {item.company}\n"
            f"Original bullets (JSON array):\n{bullets_json}"
        )

        for attempt in range(2):
            try:
                response = self._llm.complete(
                    system=REPHRASING_SYSTEM_PROMPT,
                    user=user_msg,
                )
                rephrased = json.loads(response)
                if not isinstance(rephrased, list):
                    raise ValueError(f"Expected JSON array, got {type(rephrased).__name__}")
                if len(rephrased) != len(item.bullets):
                    raise ValueError(
                        f"Bullet count mismatch: got {len(rephrased)}, expected {len(item.bullets)}"
                    )
                return [str(b) for b in rephrased]
            except Exception as exc:
                if attempt == 0:
                    logger.warning("Rephrasing parse failed for %s, retrying: %s", item.id, exc)
                    continue
                logger.warning(
                    "Rephrasing failed for %s after retry: %s — keeping originals",
                    item.id,
                    exc,
                )
                return None

        return None
