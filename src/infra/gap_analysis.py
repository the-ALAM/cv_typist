"""GapAnalysis — identifies gaps between JD requirements and experience.

Dependency rule: domain/ + application/ports + infra/llm.
"""

from __future__ import annotations

import json
import logging
import re

from ..application.ports import LLMClientPort
from ..domain.models import GapItem, GapReport, MasterExperience, ParsedJD
from .skill_loader import load_skill_prompt_or_default

logger = logging.getLogger(__name__)

_FALLBACK_GAP_ANALYSIS_PROMPT = (
    "You are a career gap analyst. You will receive job requirements and a "
    "candidate's experience.\n"
    "For each requirement, determine if the candidate meets it.\n\n"
    "Return a JSON array of objects:\n"
    "[\n"
    "  {\n"
    '    "requirement": "description of the requirement",\n'
    '    "status": "matched" | "partial" | "unmatched",\n'
    '    "evidence": "which experience/skill covers it (null if unmatched)",\n'
    '    "suggestion": "how to address the gap (null if matched)"\n'
    "  }\n"
    "]\n\n"
    "Rules:\n"
    "1. 'matched' = candidate clearly meets the requirement.\n"
    "2. 'partial' = candidate has related but not exact experience.\n"
    "3. 'unmatched' = no evidence in the candidate's profile.\n"
    "4. For 'partial', suggest how to frame existing experience to address the gap.\n"
    "5. Return ONLY valid JSON. No explanation, no markdown."
)

GAP_ANALYSIS_SYSTEM_PROMPT = load_skill_prompt_or_default(
    "gap_analysis", _FALLBACK_GAP_ANALYSIS_PROMPT
)


class GapAnalysisAgent:
    """Analyzes skill/experience gaps between JD and candidate profile.

    Example::

        agent = GapAnalysisAgent(llm=llm_client)
        report = agent.analyze(master, parsed_jd)
    """

    def __init__(self, llm: LLMClientPort) -> None:
        self._llm = llm

    def analyze(
        self,
        master: MasterExperience,
        parsed_jd: ParsedJD,
    ) -> GapReport:
        """Return gap analysis report.

        Raises:
            SelectionError: on LLM failure.
        """
        user_msg = self._build_user_message(master, parsed_jd)

        try:
            response = self._llm.complete(
                system=GAP_ANALYSIS_SYSTEM_PROMPT,
                user=user_msg,
            )
            cleaned = self._clean_json_response(response)
            items_data = json.loads(cleaned)
            if not isinstance(items_data, list):
                items_data = [items_data]

            items = [GapItem.model_validate(item) for item in items_data]

            matched = sum(1 for i in items if i.status == "matched")
            total = len(items) if items else 1
            overall = round(matched / total * 100, 1)

            return GapReport(items=items, overall_match_pct=overall)
        except Exception as exc:
            logger.warning("Gap analysis failed: %s — returning empty report", exc)
            return GapReport(items=[], overall_match_pct=0.0)

    def _clean_json_response(self, response: str) -> str:
        """Strip markdown code fences if present."""
        text = response.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*\n?", "", text)
            text = re.sub(r"\n?```\s*$", "", text)
        return text.strip()

    def _build_user_message(
        self, master: MasterExperience, parsed_jd: ParsedJD
    ) -> str:
        """Build user prompt from master experience and parsed JD."""
        parts: list[str] = []

        # Requirements
        reqs = []
        for skill in parsed_jd.required_skills:
            level = f" ({skill.level})" if skill.level else ""
            reqs.append(f"- Required: {skill.name}{level}")
        for skill in parsed_jd.preferred_skills:
            level = f" ({skill.level})" if skill.level else ""
            reqs.append(f"- Preferred: {skill.name}{level}")
        if parsed_jd.years_experience:
            reqs.append(f"- {parsed_jd.years_experience}+ years experience")
        for edu in parsed_jd.education_requirements:
            reqs.append(f"- Education: {edu}")
        if reqs:
            parts.append("Job Requirements:\n" + "\n".join(reqs))

        # Candidate profile
        exp_summaries = []
        for exp in master.experiences:
            keywords = ", ".join(exp.keywords) if exp.keywords else "N/A"
            bullets = "; ".join(exp.bullets[:2])
            exp_summaries.append(
                f"- {exp.role} at {exp.company} ({exp.date}): {bullets} "
                f"[Keywords: {keywords}]"
            )
        if exp_summaries:
            parts.append("Candidate Experiences:\n" + "\n".join(exp_summaries))

        if master.skills:
            skills_str = "; ".join(
                f"{cat}: {', '.join(items)}" for cat, items in master.skills.items()
            )
            parts.append(f"Skills: {skills_str}")

        if master.education:
            edu_str = "; ".join(
                f"{e.degree} from {e.institution}" for e in master.education
            )
            parts.append(f"Education: {edu_str}")

        return "\n\n".join(parts)
