"""TemplateSelector — picks the best template for the context.

Rules-based, no LLM required. Selects template based on parsed JD
industry and role keywords.

Dependency rule: domain/ + application/ports.
"""

from __future__ import annotations

import logging

from ..domain.models import ParsedJD

logger = logging.getLogger(__name__)

# Template mapping: keyword patterns → template name
_TEMPLATE_RULES: list[tuple[set[str], str]] = [
    # ATS-friendly for corporate, enterprise, traditional industries
    (
        {
            "enterprise",
            "corporate",
            "bank",
            "finance",
            "insurance",
            "compliance",
            "government",
            "healthcare",
            "pharmaceutical",
            "legal",
            "consulting",
            "ats",
            "applicant tracking",
        },
        "ats-friendly-resume/main.typ",
    ),
    # Finely-crafted for creative, design-focused roles
    (
        {
            "design",
            "creative",
            "ux",
            "ui",
            "product design",
            "brand",
            "graphic",
            "art director",
            "visual",
        },
        "finely-crafted-cv/main.typ",
    ),
    # Clickworthy for startup, marketing, growth roles
    (
        {
            "startup",
            "growth",
            "marketing",
            "social media",
            "content",
            "evangelist",
            "community",
            "developer relations",
        },
        "clickworthy-resume/resume.typ",
    ),
    # Basic resume for academic, research roles
    (
        {
            "research",
            "academic",
            "professor",
            "phd",
            "postdoc",
            "scientist",
            "laboratory",
            "university",
            "publication",
        },
        "basic-resume/main.typ",
    ),
]

DEFAULT_TEMPLATE = "resume.typ.j2"


class TemplateSelector:
    """Selects the best template variant based on ParsedJD signals.

    Rules-based — no LLM calls required.

    Example::

        selector = TemplateSelector()
        template_name = selector.select(parsed_jd)
    """

    def select(self, parsed_jd: ParsedJD) -> str:
        """Return the best template filename for the given JD context."""
        jd_terms = self._extract_terms(parsed_jd)

        best_score = 0
        best_template = DEFAULT_TEMPLATE

        for keywords, template in _TEMPLATE_RULES:
            score = len(jd_terms & keywords)
            if score > best_score:
                best_score = score
                best_template = template

        logger.debug("Template selection: score=%d, template=%s", best_score, best_template)
        return best_template

    def _extract_terms(self, parsed_jd: ParsedJD) -> set[str]:
        """Collect all terms from the parsed JD for matching."""
        terms: set[str] = set()

        if parsed_jd.title:
            terms.update(parsed_jd.title.lower().split())
        if parsed_jd.company:
            terms.update(parsed_jd.company.lower().split())
        for kw in parsed_jd.industry_keywords:
            terms.add(kw.lower())
        for skill in parsed_jd.required_skills:
            terms.add(skill.name.lower())
        for skill in parsed_jd.preferred_skills:
            terms.add(skill.name.lower())
        if parsed_jd.raw_text:
            # Extract significant words from raw text
            words = parsed_jd.raw_text.lower().split()
            for word in words:
                cleaned = word.strip(".,;:!?()[]{}\"'")
                if len(cleaned) > 3:
                    terms.add(cleaned)

        return terms
