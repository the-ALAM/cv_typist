"""JDParserAgent — parses raw job descriptions into structured ParsedJD.

Dependency rule: domain/ + application/ports + infra/llm.
"""

from __future__ import annotations

import json
import logging
import re

from ..application.ports import LLMClientPort
from ..domain.exceptions import JDParseError
from ..domain.models import ParsedJD, SkillRequirement
from .skill_loader import load_skill_prompt_or_default

logger = logging.getLogger(__name__)

_FALLBACK_JD_PARSER_PROMPT = (
    "You are a job description parser. You will receive a raw job posting.\n"
    "Parse it into a structured JSON object with this schema:\n"
    "{\n"
    '  "title": "Job Title or null",\n'
    '  "company": "Company Name or null",\n'
    '  "required_skills": [\n'
    '    {"name": "Python", "level": "senior", "required": true}\n'
    "  ],\n"
    '  "preferred_skills": [\n'
    '    {"name": "Kubernetes", "level": null, "required": false}\n'
    "  ],\n"
    '  "years_experience": 5,\n'
    '  "education_requirements": ["Bachelor\'s in CS or equivalent"],\n'
    '  "industry_keywords": ["fintech", "healthcare", "e-commerce"],\n'
    '  "soft_skills": ["leadership", "communication"]\n'
    "}\n\n"
    "Rules:\n"
    "1. Separate required vs preferred/nice-to-have skills.\n"
    "2. For years_experience, extract the minimum number. null if not stated.\n"
    "3. level can be: 'senior', 'mid', 'junior', or null if unspecified.\n"
    "4. industry_keywords: domain terms that describe the business context.\n"
    "5. Return ONLY valid JSON. No explanation, no markdown."
)

JD_PARSER_SYSTEM_PROMPT = load_skill_prompt_or_default(
    "jd_parser", _FALLBACK_JD_PARSER_PROMPT
)


class JDParserAgent:
    """Parses raw job descriptions into structured ParsedJD models.

    Example::

        parser = JDParserAgent(llm=llm_client)
        parsed = parser.parse(raw_jd_text)
    """

    def __init__(self, llm: LLMClientPort) -> None:
        self._llm = llm

    def parse(self, raw_jd: str) -> ParsedJD:
        """Parse raw JD text into structured form.

        Raises:
            JDParseError: if parsing fails.
        """
        if not raw_jd or not raw_jd.strip():
            raise JDParseError("Empty job description text")

        for attempt in range(2):
            try:
                response = self._llm.complete(
                    system=JD_PARSER_SYSTEM_PROMPT,
                    user=raw_jd.strip(),
                )
                cleaned = self._clean_json_response(response)
                data = json.loads(cleaned)
                return self._build_parsed_jd(data, raw_jd.strip())
            except JDParseError:
                raise
            except Exception as exc:
                if attempt == 0:
                    logger.warning("JD parse failed, retrying: %s", exc)
                    continue
                raise JDParseError(
                    f"Failed to parse job description after retry: {exc}"
                ) from exc

        raise JDParseError("JD parsing failed after all attempts")  # unreachable

    def _clean_json_response(self, response: str) -> str:
        """Strip markdown code fences if present."""
        text = response.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*\n?", "", text)
            text = re.sub(r"\n?```\s*$", "", text)
        return text.strip()

    def _build_parsed_jd(self, data: dict, raw_text: str) -> ParsedJD:
        """Build ParsedJD from parsed JSON."""
        try:
            required_skills = [
                SkillRequirement.model_validate(s)
                for s in data.get("required_skills", [])
            ]
            preferred_skills = [
                SkillRequirement.model_validate(s)
                for s in data.get("preferred_skills", [])
            ]

            years_exp = data.get("years_experience")
            if years_exp is not None:
                years_exp = int(years_exp)

            return ParsedJD(
                title=data.get("title"),
                company=data.get("company"),
                required_skills=required_skills,
                preferred_skills=preferred_skills,
                years_experience=years_exp,
                education_requirements=data.get("education_requirements", []),
                industry_keywords=data.get("industry_keywords", []),
                soft_skills=data.get("soft_skills", []),
                raw_text=raw_text,
            )
        except Exception as exc:
            raise JDParseError(f"Failed to build ParsedJD: {exc}") from exc
