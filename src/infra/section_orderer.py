"""SectionOrderer — determines optimal section order.

Rules-based, no LLM required. Uses JD signals to pick the best
section ordering for the resume.

Dependency rule: domain/ + application/ports.
"""

from __future__ import annotations

import logging

from ..domain.models import ParsedJD

logger = logging.getLogger(__name__)

DEFAULT_ORDER = ["skills", "experience", "projects", "education"]


class SectionOrderer:
    """Determines optimal section order based on ParsedJD signals.

    Rules-based — no LLM calls required.

    Example::

        orderer = SectionOrderer()
        order = orderer.order(parsed_jd)
    """

    def order(self, parsed_jd: ParsedJD) -> list[str]:
        """Return ordered list of section names."""
        # Academic / research roles → education first
        if self._is_academic(parsed_jd):
            return ["education", "experience", "projects", "skills"]

        # Entry-level / junior roles → education + projects first
        if self._is_entry_level(parsed_jd):
            return ["education", "skills", "projects", "experience"]

        # Highly technical roles → skills first
        if self._is_highly_technical(parsed_jd):
            return ["skills", "experience", "projects", "education"]

        # Senior / leadership roles → experience first
        if self._is_senior(parsed_jd):
            return ["experience", "skills", "projects", "education"]

        return DEFAULT_ORDER

    def _is_academic(self, parsed_jd: ParsedJD) -> bool:
        """Check if the role is academic/research."""
        academic_terms = {
            "research",
            "academic",
            "professor",
            "scientist",
            "phd",
            "postdoc",
            "laboratory",
            "university",
            "publication",
        }
        return self._has_terms(parsed_jd, academic_terms)

    def _is_entry_level(self, parsed_jd: ParsedJD) -> bool:
        """Check if the role is entry-level."""
        if parsed_jd.years_experience is not None and parsed_jd.years_experience <= 2:
            return True
        entry_terms = {"junior", "entry", "graduate", "intern", "associate"}
        return self._has_terms(parsed_jd, entry_terms)

    def _is_highly_technical(self, parsed_jd: ParsedJD) -> bool:
        """Check if the role emphasizes technical skills heavily."""
        total_skills = len(parsed_jd.required_skills) + len(parsed_jd.preferred_skills)
        return total_skills >= 8

    def _is_senior(self, parsed_jd: ParsedJD) -> bool:
        """Check if the role is senior/leadership."""
        if parsed_jd.years_experience is not None and parsed_jd.years_experience >= 7:
            return True
        senior_terms = {
            "senior",
            "lead",
            "principal",
            "staff",
            "director",
            "manager",
            "head",
            "vp",
            "architect",
        }
        return self._has_terms(parsed_jd, senior_terms)

    def _has_terms(self, parsed_jd: ParsedJD, terms: set[str]) -> bool:
        """Check if parsed JD contains any of the given terms."""
        search_text = ""
        if parsed_jd.title:
            search_text += " " + parsed_jd.title.lower()
        for kw in parsed_jd.industry_keywords:
            search_text += " " + kw.lower()
        for skill in parsed_jd.required_skills:
            if skill.level:
                search_text += " " + skill.level.lower()
        if parsed_jd.raw_text:
            search_text += " " + parsed_jd.raw_text[:500].lower()

        return bool(terms & set(search_text.split()))
