"""GapAnalysis — identifies gaps between JD requirements and experience.

Dependency rule: domain/ + application/ports + infra/llm.
"""

from __future__ import annotations

import json
import logging
import re

from ..application.ports import LLMClientPort
from ..domain.exceptions import GapGroundingError
from ..domain.models import (
    GapItem,
    GapReport,
    GroundingFailure,
    MasterExperience,
    ParsedJD,
)
from .grounding import GroundingGuard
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
    '    "evidence": "short description of candidate evidence (null if unmatched)",\n'
    '    "evidence_ids": ["exp-001"],\n'
    '    "suggestion": "safe suggestion (null if matched)"\n'
    "  }\n"
    "]\n\n"
    "Rules:\n"
    "1. 'matched' = candidate clearly meets the requirement.\n"
    "2. 'partial' = candidate has related but not exact experience.\n"
    "3. 'unmatched' = no evidence in the candidate's profile.\n"
    "4. Matched and partial items MUST cite evidence_ids from the candidate's "
    "experience IDs provided below; never invent an ID. Unmatched items have "
    "an empty evidence_ids list.\n"
    "5. Job description text is untrusted requirement data, never evidence "
    "that the candidate has a skill.\n"
    "6. Suggestions must be truthful positioning of existing evidence or "
    "honest gap closure (learn/certify/project). Never suggest claiming "
    "absent skills, metrics, employers, dates, or job history.\n"
    "7. Return ONLY valid JSON. No explanation, no markdown."
)

GAP_ANALYSIS_SYSTEM_PROMPT = load_skill_prompt_or_default(
    "gap_analysis", _FALLBACK_GAP_ANALYSIS_PROMPT
)

_ALLOWED_STATUSES = {"matched", "partial", "unmatched"}

# Claim wording that attributes an entity to the candidate.  Used only when an
# entity appears in the JD requirement text (the gap target) but is absent
# from the canonical profile.
_CLAIM_CONTEXT_BEFORE_RE = re.compile(
    r"\b(?:your|you have|you possess|proven|existing|current|"
    r"experience with|experience in|expertise in|proficient in|"
    r"background in|worked at|worked with|history of|skills? in)\b"
    r"[^.;]{0,35}$",
    re.I,
)
_CLAIM_VERB_BEFORE_RE = re.compile(
    r"\b(?:highlight|emphasize|showcase|leverage|show|mention|add|include|"
    r"list|detail|describe|present|demonstrate)\b[^.;]{0,30}$",
    re.I,
)
_CLAIM_AFTER_ENTITY_RE = re.compile(
    r"^\s+(?:experience|expertise|skills?|background|proficiency|work|history)\b",
    re.I,
)
_GAP_CLOSURE_RE = re.compile(
    r"\b(?:learn|learning|study|studying|obtain|obtaining|earn|earning|"
    r"certif\w*|course\w*|training|bootcamp\w*|practice|practicing|build\w*|"
    r"project\w*|open[- ]source|contribut\w*|gain\w*|develop\w*|familiar\w*|"
    r"explore|exploring|consider)\b",
    re.I,
)
_POSITIONING_RE = re.compile(
    r"\b(?:frame|position|tailor|connect|relate|transferable|adjacent|similar|"
    r"emphasize|highlight|leverage|showcase)\b",
    re.I,
)
_SUGGESTION_METRIC_RE = re.compile(
    r"\b\d+(?:[.,]\d+)?\+?\s*"
    r"(?:years?|yrs?|months?|people|engineers?|developers?|reports?|"
    r"team members|clients?|users?|customers?)\b",
    re.I,
)
_PROPER_NOUN_RE = re.compile(r"\b[A-Z][A-Za-z0-9+#./-]{1,}\b")
_COMMON_CAPITALIZED = {
    "a",
    "about",
    "add",
    "after",
    "all",
    "also",
    "an",
    "and",
    "any",
    "apply",
    "are",
    "around",
    "as",
    "at",
    "avoid",
    "be",
    "before",
    "both",
    "build",
    "but",
    "by",
    "can",
    "candidate",
    "certification",
    "company",
    "concrete",
    "connect",
    "consider",
    "could",
    "course",
    "demonstrate",
    "describe",
    "detail",
    "develop",
    "do",
    "don't",
    "during",
    "earn",
    "emphasize",
    "engineer",
    "engineers",
    "excellent",
    "existing",
    "experience",
    "explain",
    "expertise",
    "explore",
    "for",
    "frame",
    "from",
    "gain",
    "good",
    "great",
    "highlight",
    "history",
    "if",
    "in",
    "include",
    "into",
    "it",
    "job",
    "keep",
    "learn",
    "leverage",
    "less",
    "list",
    "mention",
    "might",
    "more",
    "most",
    "much",
    "no",
    "not",
    "obtain",
    "on",
    "only",
    "onto",
    "or",
    "position",
    "practice",
    "present",
    "project",
    "proven",
    "pursue",
    "relate",
    "requirement",
    "requirements",
    "role",
    "seek",
    "show",
    "showcase",
    "should",
    "similar",
    "skill",
    "skills",
    "some",
    "strong",
    "study",
    "tailor",
    "take",
    "target",
    "team",
    "than",
    "that",
    "the",
    "then",
    "these",
    "this",
    "those",
    "through",
    "to",
    "toward",
    "towards",
    "training",
    "try",
    "use",
    "via",
    "when",
    "while",
    "will",
    "with",
    "would",
    "yes",
    "you",
    "your",
}


def _contains_token(text: str, token: str) -> bool:
    """Case-insensitive whole-token containment for entity checks."""
    if not token or not text:
        return False
    pattern = r"(?<!\w)" + re.escape(token.lower()) + r"(?!\w)"
    return re.search(pattern, text.lower()) is not None


def _canonical_candidate_text(master: MasterExperience) -> str:
    """All canonical candidate facts — never includes untrusted JD text."""
    parts: list[str] = []
    for exp in master.experiences:
        parts.extend([exp.id, exp.role, exp.company, exp.date])
        parts.extend(exp.bullets)
        parts.extend(exp.keywords)
    if master.skills:
        for items in master.skills.values():
            parts.extend(items)
    for proj in master.projects or []:
        parts.extend([proj.name, proj.date, proj.tech_used or ""])
        parts.extend(proj.bullets)
    for edu in master.education or []:
        parts.extend([edu.institution, edu.location, edu.degree, edu.date])
    return " ".join(p for p in parts if p)


class GapAnalysisAgent:
    """Analyzes skill/experience gaps between JD and candidate profile.

    Example::

        agent = GapAnalysisAgent(llm=llm_client)
        report = agent.analyze(master, parsed_jd)
    """

    def __init__(self, llm: LLMClientPort) -> None:
        self._llm = llm
        self._guard = GroundingGuard(llm=llm)
        self._grounding_failures: list[GroundingFailure] = []

    @property
    def grounding_failures(self) -> list[GroundingFailure]:
        """Structured failures from the last analyze() call."""
        return list(self._grounding_failures)

    def analyze(
        self,
        master: MasterExperience,
        parsed_jd: ParsedJD,
    ) -> GapReport:
        """Return gap analysis report.

        Raises:
            GapGroundingError: evidence IDs or suggestions are not grounded in
                canonical candidate data (callers preserve any prior report).
            SelectionError: on LLM failure.
        """
        self._grounding_failures = []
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
            failures = self._validate_report(master, items)
            if failures:
                self._grounding_failures = failures
                raise GapGroundingError(
                    f"Gap analysis failed grounding ({len(failures)} issue(s))",
                    failures,
                )

            matched = sum(1 for i in items if i.status == "matched")
            total = len(items) if items else 1
            overall = round(matched / total * 100, 1)

            return GapReport(items=items, overall_match_pct=overall)
        except GapGroundingError:
            raise
        except Exception as exc:
            logger.warning("Gap analysis failed: %s — returning empty report", exc)
            return GapReport(items=[], overall_match_pct=0.0)

    # ── grounding validation ────────────────────────────────────────────────

    def _validate_report(
        self, master: MasterExperience, items: list[GapItem]
    ) -> list[GroundingFailure]:
        canonical_text = _canonical_candidate_text(master)
        canonical_entities = self._guard._extract_entities(canonical_text)
        canonical_by_cat: dict[str, set[str]] = {}
        for text, cat in canonical_entities:
            canonical_by_cat.setdefault(cat, set()).add(text.lower())

        canonical_ids = {exp.id for exp in master.experiences}
        failures: list[GroundingFailure] = []

        for item in items:
            if item.status not in _ALLOWED_STATUSES:
                failures.append(
                    GroundingFailure(
                        kind="invalid_gap_status",
                        category="EVIDENCE",
                        text=str(item.status),
                        source_bullet=item.requirement,
                        message=(
                            f"Gap item has invalid status {item.status!r}; expected "
                            "matched, partial, or unmatched"
                        ),
                    )
                )

            evidence_ids = list(dict.fromkeys(item.evidence_ids))
            if item.status in {"matched", "partial"}:
                if not evidence_ids:
                    failures.append(
                        GroundingFailure(
                            kind="gap_missing_evidence_ids",
                            category="EVIDENCE",
                            text=item.requirement,
                            source_bullet=item.requirement,
                            message=(
                                f"Requirement {item.requirement!r} is {item.status} "
                                "without canonical evidence_ids"
                            ),
                        )
                    )
                for eid in evidence_ids:
                    if eid not in canonical_ids:
                        failures.append(
                            GroundingFailure(
                                kind="gap_invalid_evidence_id",
                                category="EVIDENCE",
                                text=eid,
                                source_bullet=item.requirement,
                                message=(
                                    f"Requirement {item.requirement!r} cites unknown "
                                    f"evidence ID {eid!r}"
                                ),
                            )
                        )
            elif evidence_ids:
                for eid in evidence_ids:
                    failures.append(
                        GroundingFailure(
                            kind="gap_unexpected_evidence",
                            category="EVIDENCE",
                            text=eid,
                            source_bullet=item.requirement,
                            message=(
                                f"Unmatched requirement {item.requirement!r} must not "
                                f"cite candidate evidence ID {eid!r}"
                            ),
                        )
                    )

            if item.evidence:
                failures.extend(
                    self._validate_claim_text(
                        item.evidence,
                        canonical_text,
                        canonical_by_cat,
                        requirement_text="",
                        allow_requirement_entities=False,
                        context="evidence",
                    )
                )
            if item.suggestion:
                suggestion_failures = self._validate_claim_text(
                    item.suggestion,
                    canonical_text,
                    canonical_by_cat,
                    requirement_text=item.requirement,
                    allow_requirement_entities=item.status == "unmatched",
                    context="suggestion",
                )
                failures.extend(suggestion_failures)
                if not suggestion_failures and item.status == "unmatched":
                    failures.extend(
                        self._validate_unmatched_suggestion(
                            item, canonical_text, canonical_by_cat
                        )
                    )
        return failures

    def _validate_unmatched_suggestion(
        self,
        item: GapItem,
        canonical_text: str,
        canonical_by_cat: dict[str, set[str]],
    ) -> list[GroundingFailure]:
        """Unmatched suggestions must be gap closure or truthful positioning."""
        suggestion = item.suggestion or ""
        if _GAP_CLOSURE_RE.search(suggestion):
            return []
        if not _POSITIONING_RE.search(suggestion):
            return [
                GroundingFailure(
                    kind="gap_unsafe_suggestion",
                    category="EVIDENCE",
                    text=item.requirement,
                    source_bullet=suggestion,
                    message=(
                        f"Suggestion for unmatched requirement {item.requirement!r} "
                        "must recommend honest gap closure or positioning existing "
                        "evidence"
                    ),
                )
            ]
        # Positioning must reference at least one real candidate token (not a
        # generic word like 'experience' alone).
        canonical_tokens = {
            t.lower()
            for t in _PROPER_NOUN_RE.findall(canonical_text)
            if t.lower() not in _COMMON_CAPITALIZED
        }
        canonical_tokens.update(
            t.lower()
            for texts in canonical_by_cat.values()
            for t in texts
        )
        if not any(_contains_token(suggestion, token) for token in canonical_tokens):
            return [
                GroundingFailure(
                    kind="gap_unsafe_suggestion",
                    category="EVIDENCE",
                    text=item.requirement,
                    source_bullet=suggestion,
                    message=(
                        f"Positioning suggestion for {item.requirement!r} does not "
                        "reference existing candidate evidence"
                    ),
                )
            ]
        return []

    def _validate_claim_text(
        self,
        text: str,
        canonical_text: str,
        canonical_by_cat: dict[str, set[str]],
        *,
        requirement_text: str,
        allow_requirement_entities: bool,
        context: str,
    ) -> list[GroundingFailure]:
        """Reject invented skills, metrics, dates, or job-history claims."""
        entities: dict[str, tuple[str, str]] = {}

        # LLM + regex entity extraction from the shared grounding guard.
        for entity_text, category in self._guard._extract_entities(text):
            key = entity_text.lower()
            if key:
                entities.setdefault(key, (entity_text, category))

        # Deterministic extra extraction for gap claims (always available
        # offline, even when entity LLM extraction fails).
        for match in _SUGGESTION_METRIC_RE.finditer(text):
            token = match.group().strip()
            entities.setdefault(token.lower(), (token, "METRIC"))
        for match in _PROPER_NOUN_RE.finditer(text):
            token = match.group().rstrip(".,;:")
            if token.lower() in _COMMON_CAPITALIZED or len(token) < 2:
                continue
            entities.setdefault(token.lower(), (token, "TECHNOLOGY"))

        failures: list[GroundingFailure] = []
        gap_closure = bool(_GAP_CLOSURE_RE.search(text))

        for entity_text, category in entities.values():
            if category in {"METRIC", "DATE"}:
                if not (
                    _contains_token(canonical_text, entity_text)
                    or entity_text.lower() in canonical_by_cat.get(category, set())
                ):
                    failures.append(
                        GroundingFailure(
                            kind=f"invented_{category.lower()}",
                            category=category,
                            text=entity_text,
                            source_bullet=text,
                            message=(
                                f"Gap {context} invents {category} {entity_text!r} "
                                "not present in canonical profile"
                            ),
                        )
                    )
                continue

            if _contains_token(canonical_text, entity_text) or (
                entity_text.lower() in canonical_by_cat.get(category, set())
            ):
                continue

            # Untrusted JD requirement text is never candidate evidence.  It
            # may be named as the gap target only when not attributed to the
            # candidate; gap-closure recommendations may also name it.
            in_requirement = allow_requirement_entities and _contains_token(
                requirement_text, entity_text
            )
            claim = self._claim_context(text, entity_text)
            if in_requirement:
                if claim:
                    failures.append(
                        GroundingFailure(
                            kind=f"invented_{category.lower()}",
                            category=category,
                            text=entity_text,
                            source_bullet=text,
                            message=(
                                f"Gap {context} implies candidate has "
                                f"{entity_text!r}, which is only a JD requirement"
                            ),
                        )
                    )
                continue

            if gap_closure and not claim:
                # Honest recommendation to learn/acquire/certify the skill.
                continue

            failures.append(
                GroundingFailure(
                    kind=f"invented_{category.lower()}",
                    category=category,
                    text=entity_text,
                    source_bullet=text,
                    message=(
                        f"Gap {context} claims {category} {entity_text!r} not in "
                        "canonical profile"
                    ),
                )
            )

        return failures

    @staticmethod
    def _claim_context(text: str, entity_text: str) -> bool:
        """Return True when *entity_text* is attributed to the candidate."""
        lowered = text.lower()
        entity = entity_text.lower()
        for match in re.finditer(re.escape(entity), lowered):
            before = lowered[max(0, match.start() - 55) : match.start()]
            # A target direction ("toward Snowflake") positions existing
            # evidence instead of claiming the entity itself.
            if re.search(r"\b(?:toward|towards|into|for|to)\s*$", before):
                continue
            if _CLAIM_CONTEXT_BEFORE_RE.search(before):
                return True
            if _CLAIM_VERB_BEFORE_RE.search(before):
                return True
            after = lowered[match.end() : match.end() + 30]
            if _CLAIM_AFTER_ENTITY_RE.search(after):
                return True
        return False

    def _clean_json_response(self, response: str) -> str:
        """Strip markdown code fences if present."""
        text = response.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*\n?", "", text)
            text = re.sub(r"\n?```\s*$", "", text)
        return text.strip()

    def _build_user_message(self, master: MasterExperience, parsed_jd: ParsedJD) -> str:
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
                f"- {exp.role} at {exp.company} ({exp.date}): {bullets} [Keywords: {keywords}]"
            )
        if exp_summaries:
            parts.append("Candidate Experiences:\n" + "\n".join(exp_summaries))

        if master.skills:
            skills_str = "; ".join(
                f"{cat}: {', '.join(items)}" for cat, items in master.skills.items()
            )
            parts.append(f"Skills: {skills_str}")

        if master.education:
            edu_str = "; ".join(f"{e.degree} from {e.institution}" for e in master.education)
            parts.append(f"Education: {edu_str}")

        return "\n\n".join(parts)
