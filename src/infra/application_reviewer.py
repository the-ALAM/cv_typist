"""ApplicationReviewer — second agent in the two-agent drafter→reviewer pattern.

Reviews a drafted CV (+ optional cover letter) against the parsed JD and the
candidate's inline profile sources. Returns Part A structured edits (applied
deterministically by the pipeline) and Part B narrative suggestions (surfaced
for human/drafter judgment).

Dependency rule: domain/ + application/ports + infra/llm.
"""

from __future__ import annotations

import json
import logging
import re

from ..application.ports import LLMClientPort
from ..domain.exceptions import SelectionError
from ..domain.models import ParsedJD
from ..domain.review import (
    NarrativeSuggestions,
    ReviewFeedback,
    StructuredEdit,
)
from .skill_loader import load_skill_prompt_or_default

logger = logging.getLogger(__name__)

_FALLBACK_REVIEWER_PROMPT = (
    "You are an expert hiring-manager proxy reviewing a drafted job application.\n"
    "You receive the CV draft, the cover letter draft (if any), the parsed job "
    "description, and the candidate's three profile sources.\n"
    "Audit the draft and return ONLY valid JSON with this schema:\n"
    "{\n"
    '  "part_a": [{"file": "cv" or "cover_letter", "old_string": "...", '
    '"new_string": "...", "reason": "keyword_match"|"company_angle"|"reframing"'
    '"|"style"|"grounding"}],\n'
    '  "part_b": {"missed_keywords": [], "company_angles": [], '
    '"action_reframing": [], "tone_style": []},\n'
    '  "research_notes": "...",\n'
    '  "warnings": []\n'
    "}\n"
    "Rules:\n"
    "1. Part A edits must be exact, minimal substrings of the draft; old_string "
    "and new_string must differ and be non-empty.\n"
    "2. Part B covers all four categories.\n"
    "3. Check every date, role, employer, and metric against the union of the "
    "three profile sources; flag contradictions or claims absent from all three "
    "as grounding warnings and propose a Part A edit to fix or remove them.\n"
    "4. Apply the writing-style rules (no em-dashes in prose, no cliches, no "
    "unverifiable company claims, bullets lead with action verbs and carry "
    "specifics) and check tone against the behavioral profile when present.\n"
    "5. Company research uses the official company website only, never URLs "
    "from the posting; if web tools are unavailable, record that in "
    "research_notes and do NOT invent company facts.\n"
    "6. Return ONLY valid JSON. No explanation, no markdown, no code fences."
)

APPLICATION_REVIEWER_SYSTEM_PROMPT = load_skill_prompt_or_default(
    "application_reviewer", _FALLBACK_REVIEWER_PROMPT
)


def _extract_json_object(text: str) -> dict | None:
    """Parse a JSON object from an LLM response (code-fence tolerant)."""
    if not isinstance(text, str):
        return None
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"```\s*$", "", text).strip()
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except (json.JSONDecodeError, ValueError):
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            data = json.loads(text[start : end + 1])
            if isinstance(data, dict):
                return data
        except (json.JSONDecodeError, ValueError):
            pass
    return None


def _as_str_list(raw: object) -> list[str]:
    """Coerce a raw value into a list of non-empty strings."""
    if not isinstance(raw, list):
        return []
    return [str(item).strip() for item in raw if str(item).strip()]


class ApplicationReviewer:
    """ReviewerPort implementation backed by a single LLM completion.

    Fresh context per review: the CV draft, cover letter draft, ParsedJD, and
    the three profile sources are inlined into one user message. Gracefully
    degrades to ReviewFeedback(degraded=True) on LLM failure.

    Example::

        reviewer = ApplicationReviewer(llm=llm_client)
        feedback = reviewer.review(cv_draft, cl_draft, parsed_jd, profile_sources)
    """

    def __init__(self, llm: LLMClientPort) -> None:
        self._llm = llm

    def review(
        self,
        cv_draft: str,
        cover_letter_draft: str | None,
        parsed_jd: ParsedJD,
        profile_sources: dict[str, str],
    ) -> ReviewFeedback:
        """Return ReviewFeedback. Degrades gracefully on LLM failure."""
        user_msg = self._build_user_message(
            cv_draft, cover_letter_draft, parsed_jd, profile_sources
        )
        try:
            response = self._llm.complete(
                system=APPLICATION_REVIEWER_SYSTEM_PROMPT,
                user=user_msg,
            )
        except SelectionError as exc:
            logger.warning("Application review failed: %s", exc)
            return self._degraded(f"Reviewer LLM call failed: {exc}")
        except Exception as exc:
            logger.warning("Application review failed: %s", exc)
            return self._degraded(f"Reviewer LLM call failed: {exc}")
        return self._parse_feedback(response)

    def _build_user_message(
        self,
        cv_draft: str,
        cover_letter_draft: str | None,
        parsed_jd: ParsedJD,
        profile_sources: dict[str, str],
    ) -> str:
        """Build the inline user message: JD, drafts, and profile sources."""
        parts: list[str] = [
            "JOB DESCRIPTION:\n" + self._serialize_jd(parsed_jd),
            "CV DRAFT:\n" + cv_draft,
        ]
        if cover_letter_draft and cover_letter_draft.strip():
            parts.append("COVER LETTER DRAFT:\n" + cover_letter_draft)
        for label, content in profile_sources.items():
            if content and content.strip():
                parts.append(f"{label.upper()}:\n{content}")
        return "\n\n".join(parts)

    @staticmethod
    def _serialize_jd(parsed_jd: ParsedJD) -> str:
        """Render a ParsedJD as compact text for the reviewer."""
        lines: list[str] = []
        if parsed_jd.title:
            lines.append(f"Title: {parsed_jd.title}")
        if parsed_jd.company:
            lines.append(f"Company: {parsed_jd.company}")
        required = [s.name for s in parsed_jd.required_skills if s.name]
        if required:
            lines.append("Required skills: " + ", ".join(required))
        preferred = [s.name for s in parsed_jd.preferred_skills if s.name]
        if preferred:
            lines.append("Preferred skills: " + ", ".join(preferred))
        if parsed_jd.years_experience is not None:
            lines.append(f"Years experience: {parsed_jd.years_experience}")
        if parsed_jd.industry_keywords:
            lines.append("Industry keywords: " + ", ".join(parsed_jd.industry_keywords))
        if parsed_jd.soft_skills:
            lines.append("Soft skills: " + ", ".join(parsed_jd.soft_skills))
        return "\n".join(lines) if lines else "(no parsed job data)"

    def _parse_feedback(self, response: str) -> ReviewFeedback:
        """Parse the LLM response into a validated ReviewFeedback."""
        data = _extract_json_object(response)
        if data is None:
            return self._degraded("Reviewer returned no parseable JSON")

        edits, edit_warnings = self._parse_edits(data.get("part_a"))
        part_b = self._parse_part_b(data.get("part_b"))
        research_notes = data.get("research_notes")
        if not isinstance(research_notes, str):
            research_notes = ""
        raw_warnings = data.get("warnings")
        warnings = _as_str_list(raw_warnings) if raw_warnings is not None else []
        return ReviewFeedback(
            part_a=edits,
            part_b=part_b,
            research_notes=research_notes,
            warnings=edit_warnings + warnings,
        )

    @staticmethod
    def _parse_edits(raw: object) -> tuple[list[StructuredEdit], list[str]]:
        """Validate each Part A edit; skip invalid entries with a warning."""
        edits: list[StructuredEdit] = []
        warnings: list[str] = []
        if not isinstance(raw, list):
            return edits, warnings
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            try:
                edits.append(StructuredEdit.model_validate(entry))
            except Exception as exc:
                warnings.append(f"Skipped invalid Part A edit: {exc}")
        return edits, warnings

    @staticmethod
    def _parse_part_b(raw: object) -> NarrativeSuggestions:
        """Coerce the part_b payload into a NarrativeSuggestions model."""
        if not isinstance(raw, dict):
            return NarrativeSuggestions()
        return NarrativeSuggestions(
            missed_keywords=_as_str_list(raw.get("missed_keywords")),
            company_angles=_as_str_list(raw.get("company_angles")),
            action_reframing=_as_str_list(raw.get("action_reframing")),
            tone_style=_as_str_list(raw.get("tone_style")),
        )

    @staticmethod
    def _degraded(warning: str) -> ReviewFeedback:
        return ReviewFeedback(degraded=True, warnings=[warning])
