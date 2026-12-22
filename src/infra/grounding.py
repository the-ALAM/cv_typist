"""GroundingGuard — verifies that AI-rewritten bullets don't hallucinate.

Compares ResolvedContent bullets against the source MasterExperience.
Flags any bullet that introduces roles, companies, dates, or tech stack
items not present in the original.

MUST NOT be imported by HeuristicLoop or anything in application/.
All LLM calls go through llm.py.

Dependency rule: domain/ + application/ports + infra/llm.
"""

from __future__ import annotations

import json
import logging
import re

from ..application.ports import LLMClientPort
from ..domain.exceptions import GroundingError
from ..domain.models import GroundingFailure, MasterExperience, ResolvedContent
from .skill_loader import load_skill_prompt_or_default

logger = logging.getLogger(__name__)

_FALLBACK_ENTITY_EXTRACTION_PROMPT = (
    "Extract all named entities from the provided text.\n"
    "Categories: COMPANY (organization names), DATE (any time expression), "
    "ROLE (job titles), TECHNOLOGY (programming languages, frameworks, tools), "
    "METRIC (any number with unit or %).\n"
    'Return ONLY a valid JSON array: [{"text": "...", "category": "..."}].\n'
    "No explanation, no markdown."
)

ENTITY_EXTRACTION_PROMPT = load_skill_prompt_or_default(
    "grounding", _FALLBACK_ENTITY_EXTRACTION_PROMPT, "System Prompt: Entity Extraction"
)

PROTECTED_CATEGORIES = {"COMPANY", "DATE", "ROLE", "TECHNOLOGY", "METRIC"}

# Regex patterns for fast-path entity extraction (avoids LLM calls)
_METRIC_RE = re.compile(
    r"\b\d+[\d,.]*\s*(?:%|ms|s|x|k|M|GB|TB|MB|KB|hrs?|hours?)\b"
    r"|\b\d+[\d,.]*\s*%",
    re.I,
)
_MONTH_PATTERN = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|"
    r"Nov(?:ember)?|Dec(?:ember)?)"
)
_DATE_RE = re.compile(
    rf"\b{_MONTH_PATTERN}(?:\s+\d{{1,4}})?"
    rf"(?:\s*[–\-]\s*{_MONTH_PATTERN}(?:\s+\d{{1,4}})?)?\b"
    r"|\b\d{4}\s*[–\-]\s*\d{4}\b"
    r"|\b\d{4}\s*[–\-]\s*(?:present|current)\b",
    re.I,
)


class GroundingGuard:
    """Checks that ResolvedContent bullets are grounded in MasterExperience.

    Performs entity-level comparison: extracts protected entities from both
    original and rephrased bullets, then rejects any rephrase that removes
    or invents protected entities.

    Example::

        guard = GroundingGuard(llm=llm_client)
        guard.verify(resolved, source_master)  # raises GroundingError or returns None
    """

    def __init__(self, llm: LLMClientPort) -> None:
        self._llm = llm

    def verify(self, resolved: ResolvedContent, source: MasterExperience) -> None:
        """Raise GroundingError if any bullet cannot be traced to source data.

        Raises:
            GroundingError: with details of the offending bullet and item id.
        """
        source_map = {exp.id: exp for exp in source.experiences}

        for exp in resolved.experiences:
            original = source_map.get(exp.id)
            if original is None:
                raise GroundingError(f"Experience {exp.id!r} not found in source master")
            if len(exp.bullets) != len(original.bullets):
                raise GroundingError(
                    f"Experience {exp.id!r}: bullet count changed from "
                    f"{len(original.bullets)} to {len(exp.bullets)}"
                )
            for i, (orig_bullet, new_bullet) in enumerate(
                zip(original.bullets, exp.bullets, strict=True)
            ):
                if orig_bullet == new_bullet:
                    continue
                is_valid, reason = self.validate_bullet(orig_bullet, new_bullet)
                if not is_valid:
                    raise GroundingError(f"Experience {exp.id!r}, bullet {i}: {reason}")

    def validate_bullet(self, original: str, rephrased: str) -> tuple[bool, str]:
        """Validate a single bullet rephrase.

        Returns (is_valid, reason). is_valid=False means the rephrased
        bullet must be discarded and original kept.
        """
        orig_entities = self._extract_entities(original)
        new_entities = self._extract_entities(rephrased)

        orig_by_cat: dict[str, set[str]] = {}
        for text, cat in orig_entities:
            orig_by_cat.setdefault(cat, set()).add(text.lower())

        new_by_cat: dict[str, set[str]] = {}
        for text, cat in new_entities:
            new_by_cat.setdefault(cat, set()).add(text.lower())

        for cat in PROTECTED_CATEGORIES:
            orig_set = orig_by_cat.get(cat, set())
            new_set = new_by_cat.get(cat, set())

            removed = orig_set - new_set
            if removed:
                return False, (f"Protected {cat} entity removed: {removed!r}")

            invented = new_set - orig_set
            if invented:
                return False, (f"Protected {cat} entity invented: {invented!r}")

        return True, ""

    def validate_bullet_structured(
        self,
        original: str,
        rephrased: str,
        experience_id: str | None = None,
    ) -> tuple[bool, list[GroundingFailure]]:
        """Validate a bullet rephrase and return structured failure data.

        Returns (is_valid, failures). Each failure captures the category,
        entity text, and source context for pipeline collection.
        """
        orig_entities = self._extract_entities(original)
        new_entities = self._extract_entities(rephrased)

        orig_by_cat: dict[str, set[str]] = {}
        for text, cat in orig_entities:
            orig_by_cat.setdefault(cat, set()).add(text.lower())

        new_by_cat: dict[str, set[str]] = {}
        for text, cat in new_entities:
            new_by_cat.setdefault(cat, set()).add(text.lower())

        failures: list[GroundingFailure] = []

        for cat in PROTECTED_CATEGORIES:
            orig_set = orig_by_cat.get(cat, set())
            new_set = new_by_cat.get(cat, set())

            removed = orig_set - new_set
            if removed:
                for entity in removed:
                    failures.append(
                        GroundingFailure(
                            kind=f"removed_{cat.lower()}",
                            category=cat,
                            text=entity,
                            source_experience_id=experience_id,
                            source_bullet=original,
                            message=f"Protected {cat} entity removed: {entity!r}",
                        )
                    )

            invented = new_set - orig_set
            if invented:
                for entity in invented:
                    failures.append(
                        GroundingFailure(
                            kind=f"invented_{cat.lower()}",
                            category=cat,
                            text=entity,
                            source_experience_id=experience_id,
                            source_bullet=original,
                            message=f"Protected {cat} entity invented: {entity!r}",
                        )
                    )

        is_valid = len(failures) == 0
        return is_valid, failures

    def verify_collecting(
        self,
        resolved: ResolvedContent,
        source: MasterExperience,
    ) -> list[GroundingFailure]:
        """Verify bullets and collect structured failures instead of raising.

        Returns a list of all grounding failures found. An empty list means
        all bullets are grounded.
        """
        source_map = {exp.id: exp for exp in source.experiences}
        all_failures: list[GroundingFailure] = []

        for exp in resolved.experiences:
            original = source_map.get(exp.id)
            if original is None:
                all_failures.append(
                    GroundingFailure(
                        kind="unknown_experience",
                        category="EXPERIENCE",
                        text=exp.id,
                        source_experience_id=exp.id,
                        message=f"Experience {exp.id!r} not found in source master",
                    )
                )
                continue
            if len(exp.bullets) != len(original.bullets):
                all_failures.append(
                    GroundingFailure(
                        kind="bullet_count_mismatch",
                        category="EXPERIENCE",
                        text=exp.id,
                        source_experience_id=exp.id,
                        message=(
                            f"Experience {exp.id!r}: bullet count changed from "
                            f"{len(original.bullets)} to {len(exp.bullets)}"
                        ),
                    )
                )
                continue
            for _i, (orig_bullet, new_bullet) in enumerate(
                zip(original.bullets, exp.bullets, strict=True)
            ):
                if orig_bullet == new_bullet:
                    continue
                is_valid, failures = self.validate_bullet_structured(
                    orig_bullet, new_bullet, experience_id=exp.id
                )
                if not is_valid:
                    all_failures.extend(failures)

        return all_failures

    def _extract_entities(self, text: str) -> set[tuple[str, str]]:
        """Extract entities using regex fast-path + LLM fallback.

        Returns set of (entity_text, category) tuples.
        """
        entities: set[tuple[str, str]] = set()

        # Fast-path: regex-based extraction for METRIC and DATE
        for match in _METRIC_RE.finditer(text):
            entities.add((match.group(), "METRIC"))

        for match in _DATE_RE.finditer(text):
            entities.add((match.group(), "DATE"))

        # LLM-based extraction for full coverage
        try:
            response = self._llm.complete(
                system=ENTITY_EXTRACTION_PROMPT,
                user=text,
            )
            parsed = json.loads(response)
            if isinstance(parsed, list):
                for item in parsed:
                    if isinstance(item, dict) and "text" in item and "category" in item:
                        cat = item["category"].upper()
                        if cat in PROTECTED_CATEGORIES:
                            entities.add((item["text"], cat))
        except Exception as exc:
            logger.warning("LLM entity extraction failed, using regex-only: %s", exc)

        return entities
