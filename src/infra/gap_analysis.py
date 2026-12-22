"""GapAnalysis — identifies gaps between JD requirements and experience.

Dependency rule: domain/ + application/ports + infra/llm.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import date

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
    "4. Matched and partial items MUST cite evidence_ids using ONLY the "
    "bracketed experience IDs from Candidate Experiences (e.g. [exp-001] -> "
    "[\"exp-001\"]). Never put role/company/date descriptions in evidence_ids "
    "and never invent an ID. For education-only matches, use an empty "
    "evidence_ids list. Unmatched items have an empty evidence_ids list.\n"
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
    r"\b(?:your|you have|you possess|proven|"
    r"experience with|experience in|expertise in|proficient in|"
    r"background in|worked at|worked with|history of|skills? in)\b"
    r"[^.;]{0,35}$",
    re.I,
)
_WEAK_CLAIM_CONTEXT_BEFORE_RE = re.compile(
    r"\b(?:existing|current)\s+"
    r"(?:(?:experience|background|skills?)\s+(?:with|in)\s+)?$",
    re.I,
)
_CLAIM_VERB_BEFORE_RE = re.compile(
    r"\b(?:highlight|emphasize|showcase|leverage|show|mention|"
    r"detail|describe|present|demonstrate)\b[^.;]{0,30}$",
    re.I,
)
_CLAIM_ADD_BEFORE_RE = re.compile(
    r"\b(?:add|include|list)\b[^.;]{0,30}$",
    re.I,
)
_ADD_GAP_CLOSURE_AFTER_RE = re.compile(
    r"^\s*(?:-based)?\s*(?:[a-z][a-z -]{0,25}\s)?(?:certification|course|"
    r"training|project|notebook|examples?|exposure|experiment|demo|portfolio|"
    r"fundamentals|refresher|practice|case\s+study|study|assignment|report|"
    r"prototype)\b",
    re.I,
)
_CONDITIONAL_RE = re.compile(
    r"\b(?:if applicable|if truthful|if needed|if you have|only if|"
    r"if actually used|if genuinely used|if genuinely performed|if used|if available|"
    r"where truthful|where available|as applicable|when applicable|"
    r"where applicable|do not claim|without actual use|do not overstate|"
    r"any existing)\b",
    re.I,
)
_MONTH_NAMES = {
    "jan": "January",
    "feb": "February",
    "mar": "March",
    "apr": "April",
    "may": "May",
    "jun": "June",
    "jul": "July",
    "aug": "August",
    "sep": "September",
    "sept": "September",
    "oct": "October",
    "nov": "November",
    "dec": "December",
}
_MONTH_ABBREV_RE = re.compile(
    r"\b(Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\b", re.I
)
_REQUIREMENT_METRIC_BEFORE_RE = re.compile(
    r"\b(?:requir\w*|target(?:ing)?(?:\s+roles?)?|roles?\s+(?:requiring|asking)|"
    r"jobs?\s+(?:requiring|asking)|minimum(?:\s+of)?|at\s+least|"
    r"if\s+(?:under|below|fewer|less)|under|fewer\s+than|less\s+than)\b"
    r"[^.;]{0,35}$",
    re.I,
)
_CLAIM_AFTER_ENTITY_RE = re.compile(
    r"^\s+(?:(?:experience|expertise|background|proficiency|history)\b"
    r"|skills?\b(?!\s+(?:refresher|refresh|training|course|certification|"
    r"project|gap|learning|practice|development|upskilling|reskilling)))",
    re.I,
)
_GAP_CLOSURE_RE = re.compile(
    r"\b(?:learn|learning|study|studying|obtain|obtaining|earn|earning|"
    r"certif\w*|course\w*|training|bootcamp\w*|practice|practicing|build\w*|"
    r"project\w*|complete\w*|refresh\w*|upskill\w*|reskill\w*|open[- ]source|"
    r"contribut\w*|gain\w*|develop\w*|familiar\w*|explore|exploring|consider|"
    r"add\w*|document\w*|notebook\w*)\b",
    re.I,
)
_GAIN_VERB_BEFORE_RE = re.compile(
    r"\b(?:gain|gaining|build|building|develop|developing|obtain|obtaining|"
    r"earn|earning|acquire|acquiring|accumulate|accumulating|get|getting|"
    r"add|adding)\b[^.;]{0,35}$",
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
_YEARS_METRIC_RE = re.compile(r"\b(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)\b", re.I)
_DATE_ENDPOINT_RE = re.compile(
    r"(?:(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|"
    r"Dec(?:ember)?)\s+)?(\d{4})(?:-(\d{1,2}))?",
    re.I,
)
_PRESENT_RE = re.compile(r"\b(?:present|current|now)\b", re.I)
_NEGATION_BEFORE_RE = re.compile(
    r"\b(?:no|not|without|lack(?:s|es|ed|ing)?|missing|absent|none|neither|nor|"
    r"never|zero)\b[^.;]{0,40}$",
    re.I,
)
_NEGATION_AFTER_RE = re.compile(
    r"^\s*(?:is|are|was|were|remains?)?\s*(?:absent|missing|lacking|none)\b"
    r"|^\s*(?:[^.;]{0,35}\b)?(?:is|are|was|were|remains?)?\s*not\s+"
    r"(?:explicitly\s+|directly\s+)?(?:present|evidenced|shown|listed|"
    r"mentioned|included|documented|described|covered|demonstrated|proven|"
    r"verified|used|held)\b"
    r"|^\s*(?:is|are|was|were|remains?)?\s*not\s+in\b",
    re.I,
)
_GENERIC_DESCRIPTOR_WORDS = frozenset(
    {
        "analysis",
        "analytics",
        "architecture",
        "automation",
        "cloud",
        "data",
        "development",
        "engineering",
        "integration",
        "management",
        "modeling",
        "monitoring",
        "optimization",
        "pipelines",
        "platform",
        "platforms",
        "processing",
        "reporting",
        "security",
        "tools",
        "transformation",
        "visualization",
        "visualizations",
        "workflows",
    }
)
_PROPER_NOUN_RE = re.compile(r"\b[A-Z][A-Za-z0-9+#./-]{1,}\b")
_SENTENCE_INITIAL_PREFIX_RE = re.compile(r"(?:^|[.!?]\s+|\n)\s*$")
_COMMON_SENTENCE_SUFFIX_RE = re.compile(
    r"(?:ly|ed|ing|ive|ous|ful|able|ible|al|ant|ent|ic)$"
)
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
    "professional",
    "project",
    "relevant",
    "extensive",
    "skilled",
    "familiar",
    "successful",
    "significant",
    "various",
    "multiple",
    "cumulative",
    "approximately",
    "continue",
    "roles",
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
    "jan",
    "feb",
    "mar",
    "apr",
    "jun",
    "jul",
    "aug",
    "sep",
    "sept",
    "oct",
    "nov",
    "dec",
    "trained",
    "built",
    "designed",
    "led",
    "developed",
    "implemented",
    "managed",
    "created",
    "engineered",
    "architected",
    "spearheaded",
    "used",
    "using",
    "worked",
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


def _normalize_quotes(text: str) -> str:
    return text.replace("\u2019", "'").replace("\u2018", "'").replace('"', "'")


def _contains_token(text: str, token: str) -> bool:
    """Case-insensitive whole-token containment for entity checks."""
    if not token or not text:
        return False
    normalized_text = _normalize_quotes(text).lower()
    normalized_token = _normalize_quotes(token).lower()
    pattern = r"(?<!\w)" + re.escape(normalized_token) + r"(?!\w)"
    return re.search(pattern, normalized_text) is not None


def _expand_month_abbreviations(text: str) -> str:
    def _replace(match: re.Match[str]) -> str:
        return _MONTH_NAMES.get(match.group(1).lower(), match.group(1))

    return _MONTH_ABBREV_RE.sub(_replace, text)


def _normalize_date_for_match(text: str) -> str:
    expanded = _expand_month_abbreviations(text)
    return re.sub(r"\s*[-–—]\s*", "-", expanded)


_MONTH_NUMBERS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


def _month_number(name: str | None) -> int | None:
    if not name:
        return None
    return _MONTH_NUMBERS.get(name[:3].lower())


def _is_requirement_metric_context(text: str, entity: str) -> bool:
    """Return True when a metric mentions a target requirement, not a candidate claim."""
    lowered = text.lower()
    entity_lower = entity.lower()
    occurrences = list(re.finditer(re.escape(entity_lower), lowered))
    if not occurrences:
        return False
    for match in occurrences:
        before = lowered[max(0, match.start() - 55) : match.start()]
        if not _REQUIREMENT_METRIC_BEFORE_RE.search(before):
            return False
    return True


def _canonical_candidate_text(master: MasterExperience) -> str:
    """All canonical candidate facts — never includes untrusted JD text."""
    parts: list[str] = []
    for exp in master.experiences:
        parts.extend([exp.id, exp.role, exp.company, exp.date])
        parts.extend(exp.bullets)
        parts.extend(exp.keywords)
    if master.skills:
        for category, items in master.skills.items():
            parts.append(category)
            parts.extend(items)
    for proj in master.projects or []:
        parts.extend([proj.name, proj.date, proj.tech_used or ""])
        parts.extend(proj.bullets)
    for edu in master.education or []:
        parts.extend([edu.institution, edu.location, edu.degree, edu.date])
    return " ".join(p for p in parts if p)


def _month_index(year: str, month: str | None, default_month: int) -> int:
    parsed_year = int(year)
    parsed_month = int(month) if month else default_month
    parsed_month = min(12, max(1, parsed_month))
    return parsed_year * 12 + (parsed_month - 1)


def _experience_intervals(master: MasterExperience) -> list[tuple[int, int]]:
    """Return merged non-overlapping month intervals derived from experience dates."""
    intervals: list[tuple[int, int]] = []
    today = date.today()
    current_month = today.year * 12 + (today.month - 1)
    for exp in master.experiences:
        raw_date = exp.date or ""
        endpoints = list(_DATE_ENDPOINT_RE.finditer(raw_date))
        present = _PRESENT_RE.search(raw_date)
        if not endpoints:
            continue
        first = endpoints[0]
        start_month = _month_number(first.group(1))
        start = _month_index(first.group(2), str(start_month or first.group(3) or 1), 1)
        if len(endpoints) >= 2:
            last = endpoints[1]
            end_month = _month_number(last.group(1))
            end = _month_index(
                last.group(2), str(end_month or last.group(3) or 12), 12
            )
        elif present and present.start() > first.end():
            end = current_month
        else:
            continue
        if end >= start:
            intervals.append((start, end))
    intervals.sort()
    merged: list[tuple[int, int]] = []
    for start, end in intervals:
        if merged and start <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _experience_span_years(master: MasterExperience) -> float:
    """Return total non-overlapping experience years derived from date ranges."""
    merged = _experience_intervals(master)
    months = sum(end - start + 1 for start, end in merged)
    return months / 12.0


def _parse_date_range_interval(text: str) -> tuple[int, int] | None:
    raw = _expand_month_abbreviations(text)
    endpoints = list(_DATE_ENDPOINT_RE.finditer(raw))
    if not endpoints:
        return None
    first = endpoints[0]
    start_month = _month_number(first.group(1))
    start = _month_index(first.group(2), str(start_month or first.group(3) or 1), 1)
    present = _PRESENT_RE.search(raw)
    if len(endpoints) >= 2:
        last = endpoints[1]
        end_month = _month_number(last.group(1))
        end = _month_index(last.group(2), str(end_month or last.group(3) or 12), 12)
    elif present and present.start() > first.end():
        today = date.today()
        end = today.year * 12 + (today.month - 1)
    else:
        return None
    return (start, end) if end >= start else None


def _interval_covered(
    candidate: tuple[int, int], intervals: list[tuple[int, int]]
) -> bool:
    start, end = candidate
    cursor = start
    for iv_start, iv_end in intervals:
        if iv_end < cursor:
            continue
        if iv_start > cursor:
            return False
        cursor = max(cursor, iv_end + 1)
        if cursor > end:
            return True
    return cursor > end


def _is_education_requirement(requirement: str) -> bool:
    return bool(
        re.search(
            r"\b(?:education|degree|bachelor|master|b\.?sc|m\.?sc|phd|doctorate)\b",
            requirement,
            re.I,
        )
    )


def _is_sentence_initial_common_word(text: str, start: int, token: str) -> bool:
    """Filter sentence-starting capitalized words (e.g. 'Approximately')."""
    if not token.isalpha() or not token[:1].isupper() or not token[1:].islower():
        return False
    if not _SENTENCE_INITIAL_PREFIX_RE.search(text[:start]):
        return False
    lower = token.lower()
    if lower in _COMMON_CAPITALIZED:
        return True
    return bool(_COMMON_SENTENCE_SUFFIX_RE.search(lower))


def _occurrence_is_negated(before: str, after: str) -> bool:
    return bool(_NEGATION_BEFORE_RE.search(before) or _NEGATION_AFTER_RE.search(after))


def _is_negated_mention(text: str, entity: str) -> bool:
    """Return True if every occurrence of *entity* is explicitly negated."""
    lowered = text.lower()
    entity_lower = entity.lower()
    occurrences = list(re.finditer(re.escape(entity_lower), lowered))
    if not occurrences:
        return False
    for match in occurrences:
        before = lowered[max(0, match.start() - 45) : match.start()]
        after = lowered[match.end() : match.end() + 40]
        if not _occurrence_is_negated(before, after):
            return False
    return True


def _expand_slash_entity(entity_text: str, canonical_text: str) -> list[str]:
    """Split slash composites unless the whole token is already canonical."""
    if "/" not in entity_text or _contains_token(canonical_text, entity_text):
        return [entity_text]
    parts = [part.strip(" .,;:-") for part in entity_text.split("/")]
    parts = [part for part in parts if part]
    if len(parts) < 2:
        return [entity_text]
    meaningful = [
        part
        for part in parts
        if not (part.islower() and part in _GENERIC_DESCRIPTOR_WORDS)
    ]
    return meaningful or [entity_text]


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
        experience_intervals = _experience_intervals(master)
        experience_years = _experience_span_years(master)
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
                education_requirement = bool(master.education) and _is_education_requirement(
                    item.requirement
                )
                education_grounded = not evidence_ids and education_requirement
                if not evidence_ids and not education_grounded:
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
                    if eid in canonical_ids:
                        continue
                    # Education-only matches have no experience ID; tolerate a
                    # descriptive label (never an unknown exp-* ID) when the
                    # canonical profile actually has education.
                    if education_requirement and not eid.startswith("exp-"):
                        continue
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
                        experience_years=experience_years,
                        experience_intervals=experience_intervals,
                    )
                )
            if item.suggestion:
                suggestion_failures = self._validate_claim_text(
                    item.suggestion,
                    canonical_text,
                    canonical_by_cat,
                    requirement_text=item.requirement,
                    allow_requirement_entities=True,
                    context="suggestion",
                    experience_years=experience_years,
                    experience_intervals=experience_intervals,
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
        experience_years: float = 0.0,
        experience_intervals: list[tuple[int, int]] | None = None,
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
            if _is_sentence_initial_common_word(text, match.start(), token):
                continue
            entities.setdefault(token.lower(), (token, "TECHNOLOGY"))

        failures: list[GroundingFailure] = []
        gap_closure = bool(_GAP_CLOSURE_RE.search(text))

        for entity_text, category in entities.values():
            if (
                category not in {"METRIC", "DATE"}
                and entity_text.lower() in _GENERIC_DESCRIPTOR_WORDS
            ):
                continue
            for candidate_entity in _expand_slash_entity(entity_text, canonical_text):
                if (
                    category not in {"METRIC", "DATE"}
                    and candidate_entity.lower() in _GENERIC_DESCRIPTOR_WORDS
                ):
                    continue
                if category == "ROLE" and re.search(
                    r"\broles?\b", candidate_entity, re.I
                ):
                    # Generic market phrasing ("cloud engineering roles") is
                    # not a job-history claim.
                    continue
                if _is_negated_mention(text, candidate_entity):
                    continue
                if category in {"METRIC", "DATE"}:
                    if category == "METRIC" and _is_requirement_metric_context(
                        text, candidate_entity
                    ):
                        continue
                    grounded = (
                        _contains_token(canonical_text, candidate_entity)
                        or candidate_entity.lower() in canonical_by_cat.get(category, set())
                    )
                    if category == "DATE":
                        grounded = grounded or _contains_token(
                            _normalize_date_for_match(canonical_text),
                            _normalize_date_for_match(candidate_entity),
                        )
                        if not grounded and experience_intervals:
                            date_interval = _parse_date_range_interval(candidate_entity)
                            grounded = bool(
                                date_interval
                                and _interval_covered(date_interval, experience_intervals)
                            )
                    if category == "METRIC":
                        years_match = _YEARS_METRIC_RE.search(candidate_entity)
                        if (
                            years_match
                            and float(years_match.group(1)) <= experience_years + 0.75
                        ):
                            grounded = True
                    if not grounded:
                        failures.append(
                            GroundingFailure(
                                kind=f"invented_{category.lower()}",
                                category=category,
                                text=candidate_entity,
                                source_bullet=text,
                                message=(
                                    f"Gap {context} invents {category} {candidate_entity!r} "
                                    "not present in canonical profile"
                                ),
                            )
                        )
                    continue

                if _contains_token(canonical_text, candidate_entity) or (
                    candidate_entity.lower() in canonical_by_cat.get(category, set())
                ):
                    continue
                component_words = [
                    word
                    for word in re.split(r"[\s/]+", candidate_entity)
                    if word
                    and word.lower() not in _GENERIC_DESCRIPTOR_WORDS
                    and len(word) > 1
                ]
                if len(component_words) > 1 and all(
                    _contains_token(canonical_text, word)
                    or word.lower() in canonical_by_cat.get(category, set())
                    for word in component_words
                ):
                    continue

                # Untrusted JD requirement text is never candidate evidence. It
                # may be named as the gap target only when not attributed to the
                # candidate; gap-closure recommendations may also name it.
                in_requirement = allow_requirement_entities and _contains_token(
                    requirement_text, candidate_entity
                )
                claim = self._claim_context(text, candidate_entity)
                if in_requirement:
                    if claim:
                        failures.append(
                            GroundingFailure(
                                kind=f"invented_{category.lower()}",
                                category=category,
                                text=candidate_entity,
                                source_bullet=text,
                                message=(
                                    f"Gap {context} implies candidate has "
                                    f"{candidate_entity!r}, which is only a JD requirement"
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
                        text=candidate_entity,
                        source_bullet=text,
                        message=(
                            f"Gap {context} claims {category} {candidate_entity!r} not in "
                            "canonical profile"
                        ),
                    )
                )

        return failures

    @staticmethod
    def _claim_context(text: str, entity_text: str) -> bool:
        """Return True when *entity_text* is attributed to the candidate."""
        lowered = text.lower()
        entity = _normalize_quotes(entity_text).lower()
        conditional = bool(_CONDITIONAL_RE.search(text))
        for match in re.finditer(re.escape(entity), lowered):
            before = lowered[max(0, match.start() - 55) : match.start()]
            after = lowered[match.end() : match.end() + 40]
            if _occurrence_is_negated(
                lowered[max(0, match.start() - 45) : match.start()],
                lowered[match.end() : match.end() + 40],
            ):
                continue
            # A target direction ("toward Snowflake") positions existing
            # evidence instead of claiming the entity itself.
            if re.search(r"\b(?:toward|towards|into|for|to)\s*$", before):
                continue
            if _CLAIM_CONTEXT_BEFORE_RE.search(before):
                return True
            if conditional:
                continue
            if _WEAK_CLAIM_CONTEXT_BEFORE_RE.search(before):
                return True
            if _CLAIM_VERB_BEFORE_RE.search(before):
                return True
            if _CLAIM_ADD_BEFORE_RE.search(before) and not _ADD_GAP_CLOSURE_AFTER_RE.search(
                after
            ):
                return True
            if _CLAIM_AFTER_ENTITY_RE.search(after):
                if _GAIN_VERB_BEFORE_RE.search(before):
                    continue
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
                f"- [{exp.id}] {exp.role} at {exp.company} ({exp.date}): "
                f"{bullets} [Keywords: {keywords}]"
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
