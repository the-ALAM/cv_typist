"""Deterministic writing-style verification against skills/03-writing-style.md.

No LLM. Parses rule lists (cliche deny-list, company-claim markers, superlative
phrases) from the skill file and runs string/regex checks over document text:

  * style_em_dash            — em-dash / word-range en-dash
  * style_cliche             — deny-list phrases (parsed from the skill file)
  * style_company_claims     — employer claims missing a source citation
  * style_bullets            — action-verb or bold-label, with specifics
  * style_cover_letter_structure — opening -> motivation -> closing
  * style_tone               — behavioral profile alignment (degraded to
                               SKIPPED when skills/02-behavioral-profile.md is absent)

Dependency rule: domain/ + stdlib only.
"""

from __future__ import annotations

import logging
import re
from functools import lru_cache
from pathlib import Path

from ..domain.verification import CheckStatus, VerificationCheck

logger = logging.getLogger(__name__)

_DEFAULT_SKILLS_DIR = Path(__file__).resolve().parent.parent.parent / "skills"
_STYLE_SKILL = "03-writing-style.md"
_BEHAVIORAL_PROFILE = "02-behavioral-profile.md"

_EM_DASH = "\u2014"
_EN_DASH = "\u2013"

_CITATION_RE = re.compile(r"(?:\[source:[^\]]*\]|\(source:[^)]*\))")

_COMBATIVE_WORDS = (
    "hostile",
    "aggressive",
    "combative",
    "arrogant",
    "defensive",
    "ruthless",
)

_OVERHEDGE_PHRASES = (
    "i think i could",
    "maybe i can",
    "i'm not sure",
    "i might be able to",
    "hopefully",
)

_ACTION_VERBS = frozenset(
    {
        "accelerated",
        "added",
        "applied",
        "completed",
        "documented",
        "eliminated",
        "empowered",
        "enabled",
        "ensured",
        "facilitated",
        "mitigated",
        "orchestrated",
        "partnered",
        "spearheaded",
        "analyzed",
        "architected",
        "automated",
        "built",
        "coordinated",
        "created",
        "cut",
        "delivered",
        "deployed",
        "designed",
        "developed",
        "drove",
        "engineered",
        "enhanced",
        "established",
        "founded",
        "generated",
        "grew",
        "implemented",
        "improved",
        "increased",
        "initiated",
        "integrated",
        "introduced",
        "launched",
        "led",
        "maintained",
        "managed",
        "mentored",
        "migrated",
        "negotiated",
        "operated",
        "optimized",
        "owned",
        "produced",
        "refactored",
        "reduced",
        "saved",
        "scaled",
        "secured",
        "shipped",
        "streamlined",
        "taught",
        "trained",
        "transitioned",
        "wrote",
    }
)

_TEXT_SUFFIXES = (".txt", ".md", ".text", ".markdown")


def _normalise(text: str) -> str:
    """Lowercase + collapse whitespace for robust substring matching."""
    return re.sub(r"\s+", " ", text).lower().strip()


def _extract_section(markdown: str, heading: str) -> str:
    """Extract text between `## <heading>` and the next `##` heading."""
    match = re.search(rf"^## {re.escape(heading)}\s*$", markdown, re.MULTILINE)
    if match is None:
        return ""
    start = match.end()
    next_heading = re.search(r"^## ", markdown[start:], re.MULTILINE)
    end = start + next_heading.start() if next_heading else len(markdown)
    return markdown[start:end].strip()


def _extract_bullets(section_text: str) -> list[str]:
    """Pull `- item` / `* item` bullets out of a markdown section."""
    items: list[str] = []
    for line in section_text.splitlines():
        match = re.match(r"^\s*[-*]\s+(.+)$", line)
        if match:
            items.append(match.group(1).strip())
    return items


@lru_cache(maxsize=32)
def _rule_lists(markdown: str) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    """Parse cliche deny-list, company reference markers, superlative phrases.

    Keyed by the full skill-file content so distinct test fixtures cache
    independently. Returns tuples (hashable, cache-friendly).
    """
    deny = tuple(_extract_bullets(_extract_section(markdown, "Cliche Deny-List")))
    refs = tuple(_extract_bullets(_extract_section(markdown, "Company Reference Markers")))
    claims = tuple(_extract_bullets(_extract_section(markdown, "Superlative Claim Phrases")))
    return deny, refs, claims


def load_rule_lists(skill_path: Path) -> tuple[list[str], list[str], list[str]]:
    """Load rule lists from a style skill file. Empty lists if file absent."""
    if not skill_path.exists():
        logger.warning("Style skill file not found: %s", skill_path)
        return [], [], []
    try:
        deny, refs, claims = _rule_lists(skill_path.read_text(encoding="utf-8"))
    except OSError as exc:
        logger.warning("Failed to read style skill %s: %s", skill_path, exc)
        return [], [], []
    return list(deny), list(refs), list(claims)


# ── per-rule checks ───────────────────────────────────────────────────────────


def _check_em_dash(text: str) -> VerificationCheck:
    problems: list[str] = []
    if _EM_DASH in text:
        problems.append("em-dash (\u2014) present")
    for match in re.finditer(rf"[A-Za-z]{_EN_DASH}[A-Za-z]", text):
        problems.append(f"en-dash in word range: {match.group()!r}")
    if problems:
        return VerificationCheck(
            name="style_em_dash",
            status=CheckStatus.FAILED,
            details="; ".join(problems),
        )
    return VerificationCheck(
        name="style_em_dash",
        status=CheckStatus.PASSED,
        details="no em-dashes or word-range en-dashes",
    )


def _check_cliches(text: str, deny_list: list[str]) -> VerificationCheck:
    if not deny_list:
        return VerificationCheck(
            name="style_cliche",
            status=CheckStatus.SKIPPED,
            details="no deny-list parsed from skill file",
        )
    norm_text = _normalise(text)
    found = [phrase for phrase in deny_list if _normalise(phrase) in norm_text]
    if found:
        return VerificationCheck(
            name="style_cliche",
            status=CheckStatus.FAILED,
            details="deny-list phrases: " + ", ".join(found),
        )
    return VerificationCheck(
        name="style_cliche",
        status=CheckStatus.PASSED,
        details=f"{len(deny_list)} deny-list phrases checked, none found",
    )


def _check_company_claims(
    text: str,
    ref_markers: list[str],
    claim_phrases: list[str],
) -> VerificationCheck:
    if not ref_markers or not claim_phrases:
        return VerificationCheck(
            name="style_company_claims",
            status=CheckStatus.SKIPPED,
            details="company-claim markers not defined in skill file",
        )
    norm_refs = [_normalise(m) for m in ref_markers]
    norm_claims = [_normalise(c) for c in claim_phrases]
    flagged: list[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        norm = _normalise(sentence)
        references_company = any(r in norm for r in norm_refs)
        asserts_claim = any(c in norm for c in norm_claims)
        if references_company and asserts_claim and not _CITATION_RE.search(sentence):
            flagged.append(sentence.strip())
    if flagged:
        details = "; ".join(f[:120] for f in flagged[:3])
        return VerificationCheck(
            name="style_company_claims",
            status=CheckStatus.FAILED,
            details=f"unverified company claims (need [source: ...]): {details}",
        )
    return VerificationCheck(
        name="style_company_claims",
        status=CheckStatus.PASSED,
        details="company claims carry source citations",
    )


def _check_bullets(text: str) -> VerificationCheck:
    bullet_lines = [
        line for line in text.splitlines() if re.match(r"^\s*[-–•*·]\s+", line)
    ]
    if not bullet_lines:
        return VerificationCheck(
            name="style_bullets",
            status=CheckStatus.SKIPPED,
            details="no bullet lines found",
        )
    weak: list[str] = []
    for line in bullet_lines:
        body = re.sub(r"^\s*[-–•*·]\s+", "", line).strip()
        words = _normalise(body).split()
        first_word = words[0] if words else ""
        has_verb = first_word in _ACTION_VERBS
        if (
            not has_verb
            and len(words) > 1
            and first_word.endswith("ly")
            and words[1] in _ACTION_VERBS
        ):
            # Allow a leading -ly adverb ("Significantly improved ...").
            has_verb = True
        has_specifics = re.search(r"\d|%|\*\*|→|:", body) is not None
        if not (has_verb or has_specifics):
            weak.append(body[:80])
    if weak:
        return VerificationCheck(
            name="style_bullets",
            status=CheckStatus.FAILED,
            details="bullets lacking action verb or specifics: " + "; ".join(weak[:3]),
        )
    return VerificationCheck(
        name="style_bullets",
        status=CheckStatus.PASSED,
        details=f"{len(bullet_lines)} bullet(s) with action verbs or specifics",
    )


def _split_paragraphs(text: str) -> list[str]:
    """Split prose paragraphs from source text or extracted PDF text.

    PDF extraction (pypdf) collapses inter-paragraph spacing to single
    newlines, so when no blank-line paragraph breaks exist fall back to
    non-empty lines as paragraph units.
    """
    blocks = [p.strip() for p in text.split("\n\n") if p.strip()]
    if len(blocks) > 1:
        return blocks
    return [line.strip() for line in text.splitlines() if line.strip()]


def _looks_like_cover_letter(text: str) -> bool:
    if re.search(r"\bDear\b", text):
        return True
    lowered = _normalise(text)
    # A resume can contain first-person summary phrases ("I build ..."); do
    # not misclassify it as a cover letter just because it has no salutation.
    resume_sections = sum(
        1
        for heading in (
            "summary",
            "work experience",
            "technical skills",
            "skills",
            "projects",
            "education",
        )
        if re.search(rf"\b{re.escape(heading)}\b", lowered)
    )
    if resume_sections >= 2:
        return False
    paragraphs = _split_paragraphs(text)
    has_first_person = re.search(r"\b(I|my|me|we)\b", text) is not None
    return len(paragraphs) >= 2 and has_first_person and len(text) > 120


def _check_cover_letter_structure(text: str) -> VerificationCheck:
    if not _looks_like_cover_letter(text):
        return VerificationCheck(
            name="style_cover_letter_structure",
            status=CheckStatus.SKIPPED,
            details="text does not look like a cover letter",
        )
    paragraphs = _split_paragraphs(text)
    # A rendered letter may begin with a salutation paragraph; the opening
    # check applies to the first prose paragraph after it.
    prose = list(paragraphs)
    if prose and (prose[0].lower().startswith(("dear ", "sehr ", "hi ", "hello ")) or (
        prose[0].endswith(",") and len(prose[0]) <= 60
    )):
        prose = prose[1:]
    if len(paragraphs) < 3:
        return VerificationCheck(
            name="style_cover_letter_structure",
            status=CheckStatus.FAILED,
            details="cover letter has fewer than 3 paragraphs",
        )
    if not prose:
        return VerificationCheck(
            name="style_cover_letter_structure",
            status=CheckStatus.FAILED,
            details="cover letter has no opening paragraph",
        )
    first = _normalise(prose[0])
    # Check last few paragraphs for closing (template may add sign-off/author after body)
    closing_candidates = " ".join(_normalise(p) for p in paragraphs[-3:])
    opening_ok = any(
        k in first
        for k in ("role", "position", "opportunity", "company", "apply", "excited", "writing")
    )
    motivation_ok = any(
        k in _normalise(text)
        for k in (
            "why",
            "motivated",
            "inspired",
            "admire",
            "values",
            "mission",
            "culture",
            "focus",
            "interest",
            "match",
            "align",
            "drawn",
        )
    )
    closing_ok = any(
        k in closing_candidates
        for k in (
            "look forward",
            "thank you",
            "sincerely",
            "best regards",
            "would welcome",
            "eager to",
            "would love to",
        )
    )
    missing: list[str] = []
    if not opening_ok:
        missing.append("opening (interest in role/company)")
    if not motivation_ok:
        missing.append("motivation / why-this-company")
    if not closing_ok:
        missing.append("closing (call to action)")
    if missing:
        return VerificationCheck(
            name="style_cover_letter_structure",
            status=CheckStatus.FAILED,
            details="missing: " + "; ".join(missing),
        )
    return VerificationCheck(
        name="style_cover_letter_structure",
        status=CheckStatus.PASSED,
        details="opening -> body -> motivation/why-company -> closing present",
    )


def _check_tone(text: str, profile_path: Path | None) -> VerificationCheck:
    if profile_path is None or not profile_path.exists():
        return VerificationCheck(
            name="style_tone",
            status=CheckStatus.SKIPPED,
            details="02-behavioral-profile.md absent; tone alignment checks skipped (Phase 9)",
        )
    norm = _normalise(text)
    issues = [w for w in _COMBATIVE_WORDS if w in norm]
    issues += [p for p in _OVERHEDGE_PHRASES if p in norm]
    if issues:
        return VerificationCheck(
            name="style_tone",
            status=CheckStatus.FAILED,
            details="tone violations: " + ", ".join(issues),
        )
    return VerificationCheck(
        name="style_tone",
        status=CheckStatus.PASSED,
        details="no combative or over-hedged phrasing detected",
    )


# ── public API ───────────────────────────────────────────────────────────────


def verify_style(
    text: str,
    *,
    skill_path: Path | None = None,
    profile_path: Path | None = None,
) -> list[VerificationCheck]:
    """Run all writing-style checks over *text*.

    Args:
        text: document text to validate (CV extraction, cover letter, ...).
        skill_path: style skill file; defaults to skills/03-writing-style.md.
        profile_path: behavioral profile file; defaults to
            skills/02-behavioral-profile.md (tone checks skip when absent).

    Returns:
        One VerificationCheck per rule. Style checks are advisory — a FAILED
        status here does not fail the ATS gate unless the caller opts in.
    """
    if skill_path is None:
        skill_path = _DEFAULT_SKILLS_DIR / _STYLE_SKILL
    if profile_path is None:
        profile_path = _DEFAULT_SKILLS_DIR / _BEHAVIORAL_PROFILE

    if not text or not text.strip():
        return [
            VerificationCheck(
                name="style",
                status=CheckStatus.SKIPPED,
                details="empty document",
            )
        ]

    deny_list, ref_markers, claim_phrases = load_rule_lists(skill_path)
    return [
        _check_em_dash(text),
        _check_cliches(text, deny_list),
        _check_company_claims(text, ref_markers, claim_phrases),
        _check_bullets(text),
        _check_cover_letter_structure(text),
        _check_tone(text, profile_path),
    ]
