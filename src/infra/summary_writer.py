"""SummaryWriter — generates a tailored professional summary.

Dependency rule: domain/ + application/ports + infra/llm.
"""

from __future__ import annotations

import logging

from ..application.ports import LLMClientPort
from ..domain.exceptions import SelectionError
from ..domain.models import GroundingFailure, ParsedJD, ResolvedContent
from .grounding import GroundingGuard
from .skill_loader import load_skill_prompt_or_default

logger = logging.getLogger(__name__)
MAX_SUMMARY_CHARS = 170


def clamp_summary(text: str, max_chars: int = MAX_SUMMARY_CHARS) -> str:
    """Clamp a summary to at most two rendered CV lines (~170 chars)."""
    cleaned = " ".join(text.strip().strip('"').strip("'").split())
    if len(cleaned) <= max_chars:
        return cleaned
    cut = cleaned[:max_chars].rsplit(" ", 1)[0].rstrip(" ,;:-")
    if cut and cut[-1] not in ".!?":
        cut += "."
    return cut


_FALLBACK_SUMMARY_PROMPT = (
    "You are a professional CV summary writer. You will receive a candidate's "
    "experiences and optionally a job description.\n"
    "Write a concise professional summary of at most 2 sentences and 2 rendered "
    "lines (20-30 words, at most 170 characters total).\n\n"
    "Rules:\n"
    "1. Highlight the candidate's strongest qualifications relevant to the role.\n"
    "2. When quoting years of experience, use the rounded-up whole-year number "
    "from the experience fact line (never decimals like 4.9).\n"
    "3. Do NOT invent facts, metrics, or skills not present in the provided data.\n"
    "4. Use active, confident tone without first-person pronouns.\n"
    "5. Return ONLY the summary text. No explanation, no quotes, no markdown."
)

SUMMARY_SYSTEM_PROMPT = load_skill_prompt_or_default("summary_writer", _FALLBACK_SUMMARY_PROMPT)


class SummaryWriter:
    """Generates a tailored professional summary from ResolvedContent.

    Validates the generated summary against canonical/selected content using
    GroundingGuard. If ungrounded entities are detected, fails closed by
    returning None (omission) so the pipeline preserves the prior state.

    Example::

        writer = SummaryWriter(llm=llm_client)
        summary = writer.write(resolved_content, parsed_jd)
        failures = writer.grounding_failures  # structured failure data
    """

    def __init__(self, llm: LLMClientPort) -> None:
        self._llm = llm
        self._guard = GroundingGuard(llm=llm)
        self._grounding_failures: list[GroundingFailure] = []

    @property
    def grounding_failures(self) -> list[GroundingFailure]:
        """Return grounding failures collected during the last write() call."""
        return list(self._grounding_failures)

    def write(
        self,
        content: ResolvedContent,
        parsed_jd: ParsedJD | None = None,
        experience_fact_line: str | None = None,
    ) -> str | None:
        """Return a 2-3 sentence professional summary, or None if ungrounded.

        The summary is validated against canonical experience data. If the LLM
        invents metrics, technologies, employers, roles, or dates not present
        in the source content, the summary is rejected (fail closed) and None
        is returned so the pipeline omits it.

        Args:
            experience_fact_line: deterministic, code-computed experience
                total (CVT-19). When provided, the prompt instructs the model
                to quote this number instead of estimating experience.

        Returns:
            The summary string, or None when grounding validation fails.

        Raises:
            SelectionError: on LLM failure.
        """
        self._grounding_failures = []
        user_msg = self._build_user_message(content, parsed_jd, experience_fact_line)

        try:
            response = self._llm.complete(
                system=SUMMARY_SYSTEM_PROMPT,
                user=user_msg,
            )
            summary = clamp_summary(response)
            if not summary:
                raise SelectionError("LLM returned empty summary")

            # Validate against canonical content
            is_valid, failures = self._validate_summary(summary, content)
            if not is_valid:
                self._grounding_failures.extend(failures)
                logger.warning("Summary failed grounding validation; omitting (fail closed)")
                return None

            return summary
        except SelectionError:
            raise
        except Exception as exc:
            raise SelectionError(f"Summary generation failed: {exc}") from exc

    def _validate_summary(
        self, summary: str, content: ResolvedContent
    ) -> tuple[bool, list[GroundingFailure]]:
        """Validate a generated summary against canonical content.

        Builds a composite 'original' text from all experience bullets, skills,
        and other canonical fields. Then checks that every protected entity in
        the summary also appears in the canonical text.
        """
        # Build canonical text from all source content
        canonical_parts: list[str] = []
        for exp in content.experiences:
            canonical_parts.append(exp.role)
            canonical_parts.append(exp.company)
            canonical_parts.extend(exp.bullets)
            canonical_parts.extend(exp.keywords)
        if content.skills:
            for items in content.skills.values():
                canonical_parts.extend(items)
        if content.projects:
            for proj in content.projects:
                canonical_parts.append(proj.name)
                canonical_parts.extend(proj.bullets)
                if proj.tech_used:
                    canonical_parts.append(proj.tech_used)
        if content.education:
            for edu in content.education:
                canonical_parts.append(edu.institution)
                canonical_parts.append(edu.degree)

        canonical_text = " ".join(canonical_parts)

        # Extract entities from both summary and canonical
        summary_entities = self._guard._extract_entities(summary)
        canonical_entities = self._guard._extract_entities(canonical_text)

        canonical_by_cat: dict[str, set[str]] = {}
        for text, cat in canonical_entities:
            canonical_by_cat.setdefault(cat, set()).add(text.lower())

        failures: list[GroundingFailure] = []
        for text, cat in summary_entities:
            canonical_set = canonical_by_cat.get(cat, set())
            if text.lower() not in canonical_set:
                failures.append(
                    GroundingFailure(
                        kind=f"invented_{cat.lower()}",
                        category=cat,
                        text=text,
                        source_bullet=summary,
                        message=f"Summary contains {cat} entity not in canonical content: {text!r}",
                    )
                )

        return len(failures) == 0, failures

    def _build_user_message(
        self,
        content: ResolvedContent,
        parsed_jd: ParsedJD | None,
        experience_fact_line: str | None = None,
    ) -> str:
        """Build user prompt from content and JD."""
        parts: list[str] = []

        if experience_fact_line:
            parts.append(
                "Deterministic experience fact (computed by code from the "
                "candidate's employment intervals; quote this number exactly, "
                "do not estimate or calculate experience yourself):\n"
                f"{experience_fact_line}"
            )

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
            exp_summaries.append(f"- {exp.role} at {exp.company} ({exp.date}): {bullets_str}")
        if exp_summaries:
            parts.append("Key Experiences:\n" + "\n".join(exp_summaries))

        if content.skills:
            all_skills = []
            for skills_list in content.skills.values():
                all_skills.extend(skills_list)
            if all_skills:
                parts.append(f"Skills: {', '.join(all_skills[:20])}")

        return "\n\n".join(parts)
