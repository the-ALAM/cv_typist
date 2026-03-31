"""CoverLetterAgent — generates tailored cover letters.

Dependency rule: domain/ + application/ports + infra/llm.
"""

from __future__ import annotations

import logging

from ..application.ports import LLMClientPort
from ..domain.exceptions import SelectionError
from ..domain.models import CoverLetterContent, ParsedJD, ResolvedContent
from .skill_loader import load_skill_prompt_or_default

logger = logging.getLogger(__name__)

_FALLBACK_COVER_LETTER_PROMPT = (
    "You are a professional cover letter writer. You will receive a candidate's "
    "key experiences and a job description.\n"
    "Write a compelling cover letter body (3-4 paragraphs, 200-300 words).\n\n"
    "Structure:\n"
    "Paragraph 1: Express interest in the role and company. Hook with a strong opening.\n"
    "Paragraph 2: Highlight 2-3 most relevant experiences/achievements with specifics.\n"
    "Paragraph 3: Connect skills to what the company needs. Show cultural fit.\n"
    "Paragraph 4: Strong closing with enthusiasm and call to action.\n\n"
    "Rules:\n"
    "1. Do NOT invent achievements, metrics, or experiences not in the provided data.\n"
    "2. Use professional but warm tone. Avoid clichés.\n"
    "3. Reference specific company name and role title if provided.\n"
    "4. Do NOT include salutation or sign-off — just the body paragraphs.\n"
    "5. Return ONLY the cover letter body text. No markdown, no headers."
)

COVER_LETTER_SYSTEM_PROMPT = load_skill_prompt_or_default(
    "cover_letter", _FALLBACK_COVER_LETTER_PROMPT
)


class CoverLetterAgent:
    """Generates a tailored cover letter from CV content and JD context.

    Example::

        agent = CoverLetterAgent(llm=llm_client)
        cover = agent.generate(resolved_content, parsed_jd)
    """

    def __init__(self, llm: LLMClientPort) -> None:
        self._llm = llm

    def generate(
        self,
        content: ResolvedContent,
        parsed_jd: ParsedJD | None = None,
    ) -> CoverLetterContent:
        """Return generated cover letter content.

        Raises:
            SelectionError: on LLM failure.
        """
        user_msg = self._build_user_message(content, parsed_jd)

        try:
            response = self._llm.complete(
                system=COVER_LETTER_SYSTEM_PROMPT,
                user=user_msg,
            )
            body = response.strip()
            if not body:
                raise SelectionError("LLM returned empty cover letter")

            return CoverLetterContent(
                body=body,
                company=parsed_jd.company if parsed_jd else None,
                role=parsed_jd.title if parsed_jd else None,
            )
        except SelectionError:
            raise
        except Exception as exc:
            raise SelectionError(f"Cover letter generation failed: {exc}") from exc

    def _build_user_message(
        self,
        content: ResolvedContent,
        parsed_jd: ParsedJD | None,
    ) -> str:
        """Build user prompt from content and JD."""
        parts: list[str] = []

        # Candidate info
        if content.personal:
            parts.append(f"Candidate: {content.personal.name}")

        # Job context
        if parsed_jd:
            jd_parts = []
            if parsed_jd.title:
                jd_parts.append(f"Role: {parsed_jd.title}")
            if parsed_jd.company:
                jd_parts.append(f"Company: {parsed_jd.company}")
            required = [s.name for s in parsed_jd.required_skills[:10]]
            if required:
                jd_parts.append(f"Key Requirements: {', '.join(required)}")
            if parsed_jd.industry_keywords:
                jd_parts.append(
                    f"Industry: {', '.join(parsed_jd.industry_keywords[:5])}"
                )
            if jd_parts:
                parts.append("Job:\n" + "\n".join(jd_parts))
        elif content.job_description:
            parts.append(f"Job Description:\n{content.job_description[:500]}")

        # Key experiences
        exp_summaries = []
        for exp in content.experiences[:4]:
            bullets_str = "; ".join(exp.bullets[:2])
            exp_summaries.append(
                f"- {exp.role} at {exp.company}: {bullets_str}"
            )
        if exp_summaries:
            parts.append("Key Experiences:\n" + "\n".join(exp_summaries))

        # Skills
        if content.skills:
            all_skills = []
            for skills_list in content.skills.values():
                all_skills.extend(skills_list)
            if all_skills:
                parts.append(f"Skills: {', '.join(all_skills[:15])}")

        return "\n\n".join(parts)
