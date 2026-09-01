"""KeywordOptimizer — audits and improves ATS keyword coverage.

Dependency rule: domain/ + application/ports + infra/llm.
"""

from __future__ import annotations

import logging

from ..application.ports import LLMClientPort
from ..domain.models import (
    ExperienceItem,
    KeywordCoverage,
    MasterExperience,
    ParsedJD,
    ResolvedContent,
)
from .skill_loader import load_skill_prompt_or_default

logger = logging.getLogger(__name__)

_FALLBACK_KEYWORD_INJECT_PROMPT = (
    "You are an ATS keyword optimization expert. You will receive a bullet point "
    "from a CV and a list of missing ATS keywords that should be present.\n"
    "Naturally integrate ONE or TWO of the most relevant missing keywords into the bullet "
    "without changing the meaning or inventing new facts.\n\n"
    "Rules:\n"
    "1. Do NOT add keywords that are unrelated to the bullet's content.\n"
    "2. Do NOT invent new achievements, metrics, or technologies.\n"
    "3. Only add keywords where they fit naturally.\n"
    "4. If no keyword fits naturally, return the original bullet unchanged.\n"
    "5. Return ONLY the rewritten bullet text. No explanation, no markdown."
)

KEYWORD_INJECT_SYSTEM_PROMPT = load_skill_prompt_or_default(
    "keyword_optimizer",
    _FALLBACK_KEYWORD_INJECT_PROMPT,
    "System Prompt (for bullet injection)",
)


class KeywordOptimizer:
    """Audits ATS keyword coverage and suggests enhancements.

    Only injects keywords that have evidence in the master experience.
    Unsupported JD requirements remain explicit gaps, not CV content.

    Example::

        optimizer = KeywordOptimizer(llm=llm_client)
        enhanced, coverage = optimizer.optimize(content, parsed_jd)
    """

    def __init__(self, llm: LLMClientPort) -> None:
        self._llm = llm

    def optimize(
        self,
        content: ResolvedContent,
        parsed_jd: ParsedJD,
        master: MasterExperience | None = None,
    ) -> tuple[ResolvedContent, KeywordCoverage]:
        """Return enhanced content and keyword coverage report.

        When *master* is provided, only keywords with evidence are injected
        into skills/bullets. Unsupported JD requirements remain as explicit
        gaps in the coverage report.
        """
        import re as _re

        jd_keywords = self._extract_jd_keywords(parsed_jd)
        if not jd_keywords:
            return content, KeywordCoverage(
                coverage_pct=100.0, matched_keywords=[], missing_keywords=[]
            )

        # Audit current coverage using word-boundary matching
        cv_text = self._extract_cv_text(content)
        missing = [
            k
            for k in jd_keywords
            if not _re.search(r"\b" + _re.escape(k) + r"\b", cv_text, _re.IGNORECASE)
        ]

        # Filter to only keywords with evidence in master (if provided)
        if master is not None:
            evidenced_keywords = self._find_evidenced_keywords(missing, master)
            # Keywords without evidence stay as gaps (not injected)
            missing = evidenced_keywords

        # Enhance skills section with missing keywords
        enhanced_content = self._enhance_skills(content, missing)

        # Enhance bullets with missing keywords (LLM-assisted)
        if missing:
            enhanced_content = self._enhance_bullets(enhanced_content, missing)

        # Recalculate coverage after enhancement using word-boundary matching
        new_cv_text = self._extract_cv_text(enhanced_content)
        final_matched = [
            k
            for k in jd_keywords
            if _re.search(r"\b" + _re.escape(k) + r"\b", new_cv_text, _re.IGNORECASE)
        ]
        final_missing = [
            k
            for k in jd_keywords
            if not _re.search(r"\b" + _re.escape(k) + r"\b", new_cv_text, _re.IGNORECASE)
        ]
        final_pct = (len(final_matched) / len(jd_keywords) * 100) if jd_keywords else 100.0

        coverage = KeywordCoverage(
            coverage_pct=round(final_pct, 1),
            matched_keywords=final_matched,
            missing_keywords=final_missing,
        )
        return enhanced_content, coverage

    def _find_evidenced_keywords(self, keywords: list[str], master: MasterExperience) -> list[str]:
        """Return only keywords that have evidence in the master experience.

        A keyword is evidenced if it appears as a whole word in any experience's
        keywords, bullets, role, company, or in the master skills section.
        """
        import re as _re

        # Build evidence set from master
        evidence_parts: list[str] = []
        for exp in master.experiences:
            evidence_parts.append(exp.role)
            evidence_parts.append(exp.company)
            for bullet in exp.bullets:
                evidence_parts.append(bullet)
            for kw in exp.keywords:
                evidence_parts.append(kw)
        if master.skills:
            for items in master.skills.values():
                for item in items:
                    evidence_parts.append(item)

        evidenced: list[str] = []
        for keyword in keywords:
            # Use word-boundary regex to avoid substring false positives
            pattern = _re.compile(r"\b" + _re.escape(keyword) + r"\b", _re.IGNORECASE)
            found = any(pattern.search(part) for part in evidence_parts)
            if found:
                evidenced.append(keyword)
        return evidenced

    def _extract_jd_keywords(self, parsed_jd: ParsedJD) -> list[str]:
        """Collect all keywords from parsed JD."""
        keywords: list[str] = []
        for skill in parsed_jd.required_skills:
            keywords.append(skill.name)
        for skill in parsed_jd.preferred_skills:
            keywords.append(skill.name)
        keywords.extend(parsed_jd.industry_keywords)
        # Deduplicate preserving order
        seen: set[str] = set()
        unique: list[str] = []
        for k in keywords:
            if k.lower() not in seen:
                seen.add(k.lower())
                unique.append(k)
        return unique

    def _extract_cv_text(self, content: ResolvedContent) -> str:
        """Extract all text from CV content for keyword matching."""
        parts: list[str] = []
        for exp in content.experiences:
            parts.append(exp.role)
            parts.append(exp.company)
            parts.extend(exp.bullets)
            parts.extend(exp.keywords)
        if content.skills:
            for category, items in content.skills.items():
                parts.append(category)
                parts.extend(items)
        if content.projects:
            for proj in content.projects:
                parts.append(proj.name)
                parts.extend(proj.bullets)
                if proj.tech_used:
                    parts.append(proj.tech_used)
        if content.summary:
            parts.append(content.summary)
        return " ".join(parts)

    def _enhance_skills(self, content: ResolvedContent, missing: list[str]) -> ResolvedContent:
        """Add missing keywords to skills section where they fit."""
        if not content.skills or not missing:
            return content

        # Try to categorize missing keywords into existing skill categories
        skills = {k: list(v) for k, v in content.skills.items()}
        tech_keywords = {"Languages", "Frameworks", "Cloud", "Data", "Testing", "Tools"}

        added: set[str] = set()
        for keyword in missing:
            keyword_lower = keyword.lower()
            # Check if already present
            all_skills_lower = {s.lower() for items in skills.values() for s in items}
            if keyword_lower in all_skills_lower:
                continue

            # Find best category
            best_cat = None
            for cat in skills:
                if cat in tech_keywords:
                    best_cat = cat
                    break
            if best_cat and len(added) < 5:
                skills[best_cat].append(keyword)
                added.add(keyword)

        if added:
            return content.model_copy(update={"skills": skills})
        return content

    def _enhance_bullets(self, content: ResolvedContent, missing: list[str]) -> ResolvedContent:
        """Use LLM to inject missing keywords into bullets where natural."""
        if not missing or not content.experiences:
            return content

        # Pick top 3 missing keywords and try to inject into relevant bullets
        top_missing = missing[:3]
        enhanced_experiences: list[ExperienceItem] = []
        injected = 0

        for exp in content.experiences:
            if injected >= 3:
                enhanced_experiences.append(exp)
                continue

            new_bullets = list(exp.bullets)
            for i, bullet in enumerate(exp.bullets):
                if injected >= 3:
                    break
                remaining_missing = [k for k in top_missing if k.lower() not in bullet.lower()]
                if not remaining_missing:
                    continue

                try:
                    user_msg = f"Bullet: {bullet}\nMissing keywords: {', '.join(remaining_missing)}"
                    response = self._llm.complete(
                        system=KEYWORD_INJECT_SYSTEM_PROMPT,
                        user=user_msg,
                    )
                    enhanced = response.strip()
                    if enhanced and enhanced != bullet:
                        new_bullets[i] = enhanced
                        injected += 1
                except Exception as exc:
                    logger.warning("Keyword injection failed for bullet: %s", exc)

            enhanced_experiences.append(exp.model_copy(update={"bullets": new_bullets}))

        return content.model_copy(update={"experiences": enhanced_experiences})
