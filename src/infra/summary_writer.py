"""SummaryWriter — generates a tailored professional summary.

Dependency rule: domain/ + application/ports + infra/llm.
"""

from __future__ import annotations

import logging

from ..application.ports import LLMClientPort
from ..domain.exceptions import SelectionError
from ..domain.models import ParsedJD, ResolvedContent
from .skill_loader import load_skill_prompt_or_default

logger = logging.getLogger(__name__)

_FALLBACK_SUMMARY_PROMPT = (
    "You are a professional CV summary writer. You will receive a candidate's "
    "experiences and optionally a job description.\n"
    "Write a compelling professional summary in 2-3 sentences (50-80 words).\n\n"
    "Rules:\n"
    "1. Highlight the candidate's strongest qualifications relevant to the role.\n"
    "2. Mention years of experience and key technical strengths.\n"
    "3. Do NOT invent facts, metrics, or skills not present in the provided data.\n"
    "4. Use active, confident tone without first-person pronouns.\n"
    "5. Return ONLY the summary text. No explanation, no quotes, no markdown."
)

SUMMARY_SYSTEM_PROMPT = load_skill_prompt_or_default(
    "summary_writer", _FALLBACK_SUMMARY_PROMPT
)


class SummaryWriter:
    """Generates a tailored professional summary from ResolvedContent.

    Example::

        writer = SummaryWriter(llm=llm_client)
        summary = writer.write(resolved_content, parsed_jd)
    """

    def __init__(self, llm: LLMClientPort) -> None:
        self._llm = llm

    def write(
        self,
        content: ResolvedContent,
        parsed_jd: ParsedJD | None = None,
    ) -> str:
        """Return a 2-3 sentence professional summary.

        Raises:
            SelectionError: on LLM failure.
        """
        user_msg = self._build_user_message(content, parsed_jd)

        try:
            response = self._llm.complete(
                system=SUMMARY_SYSTEM_PROMPT,
                user=user_msg,
            )
            summary = response.strip().strip('"').strip("'")
            if not summary:
                raise SelectionError("LLM returned empty summary")
            return summary
        except SelectionError:
            raise
        except Exception as exc:
            raise SelectionError(f"Summary generation failed: {exc}") from exc

    def _build_user_message(
        self,
        content: ResolvedContent,
        parsed_jd: ParsedJD | None,
    ) -> str:
        """Build user prompt from content and JD."""
        parts: list[str] = []

        if parsed_jd:
            jd_info = []
            if parsed_jd.title:
                jd_info.append(f"Target Role: {parsed_jd.title}")
            if parsed_jd.company:
                jd_info.append(f"Company: {parsed_jd.company}")
            required = [s.name for s in parsed_jd.required_skills]
            if required:
                jd_info.append(f"Key Requirements: {', '.join(required)}")
            if jd_info:
                parts.append("Job Context:\n" + "\n".join(jd_info))

        exp_summaries = []
        for exp in content.experiences[:5]:  # top 5 most relevant
            bullets_str = "; ".join(exp.bullets[:3])
            exp_summaries.append(
                f"- {exp.role} at {exp.company} ({exp.date}): {bullets_str}"
            )
        if exp_summaries:
            parts.append("Key Experiences:\n" + "\n".join(exp_summaries))

        if content.skills:
            all_skills = []
            for skills_list in content.skills.values():
                all_skills.extend(skills_list)
            if all_skills:
                parts.append(f"Skills: {', '.join(all_skills[:20])}")

        return "\n\n".join(parts)
