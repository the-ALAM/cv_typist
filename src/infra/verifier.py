"""PDF verification — ATS text-layer checks.

Runs post-render verification on generated PDF bytes:
  * page count vs expected (config.max_pages)
  * contact details present as literal text (not only icons/hyperlinks)
  * section reading order
  * no (cid:NNN) markers or replacement characters
  * JD keyword coverage
  * writing-style guardrails (advisory, via skills/03-writing-style.md)

pdftotext (poppler) is the preferred text-layer extractor. If it is missing
or fails, the verifier falls back to pypdf's extract_text(), marks the result
degraded, and records a warning — but still emits every check below against
the fallback text so callers can rely on one stable check contract.

Stable ``VerificationCheck.name`` values:
  * ``page_count`` — rendered PDF pages within the expected limit
  * ``text_layer`` — extractor availability (PASSED or SKIPPED if degraded)
  * ``contact`` — email/phone present literally (SKIPPED if no contact data)
  * ``reading_order`` — section headings appear in the requested order
  * ``text_integrity`` — no (cid:NNN) markers or replacement characters
  * ``style_rule_<rule>`` — one per template style rule (PASSED/FAILED/SKIPPED)
  * ``known_pitfalls`` — no template-known pitfall phrases present
  * ``keyword_coverage`` — JD keyword coverage (SKIPPED if no keywords)
Style guardrails are returned separately in ``VerificationResult.style_checks``.

Dependency rule: domain/ + pypdf + stdlib (subprocess, shutil, re) only.
"""

from __future__ import annotations

import io
import logging
import re
import shutil
import subprocess
from collections.abc import Sequence

from pypdf import PdfReader

from ..domain.models import PersonalInfo
from ..domain.verification import (
    CheckStatus,
    KeywordMatch,
    KeywordStatus,
    VerificationCheck,
    VerificationResult,
)
from .style_verifier import verify_style
from .telemetry import log_event

logger = logging.getLogger(__name__)

_PDFTOTEXT_BIN = "pdftotext"
_EXTRACT_TIMEOUT_S = 30.0

# section key (content.section_order) -> heading text as rendered by templates.
# Templates may override via template_manifest["section_headings"].
DEFAULT_SECTION_HEADINGS: dict[str, str] = {
    "summary": "Summary",
    "skills": "Skills",
    "experience": "Work Experience",
    "projects": "Projects",
    "education": "Education",
}

_CID_MARKER = re.compile(r"\(cid:\d+\)")
_REPLACEMENT_CHAR = "\ufffd"


# ── text extraction ──────────────────────────────────────────────────────────


def _extract_with_pdftotext(pdf_bytes: bytes) -> str | None:
    """Extract the text layer via poppler pdftotext. None if unavailable/failed."""
    if shutil.which(_PDFTOTEXT_BIN) is None:
        logger.debug("pdftotext not found; text layer extraction unavailable")
        return None
    try:
        proc = subprocess.run(
            [_PDFTOTEXT_BIN, "-layout", "-", "-"],
            input=pdf_bytes,
            capture_output=True,
            timeout=_EXTRACT_TIMEOUT_S,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.warning("pdftotext failed: %s", exc)
        return None
    if proc.returncode != 0:
        logger.warning(
            "pdftotext exited %d: %s",
            proc.returncode,
            proc.stderr.decode("utf-8", errors="replace").strip(),
        )
        return None
    return proc.stdout.decode("utf-8", errors="replace")


def _extract_with_pypdf(pdf_bytes: bytes) -> str:
    """Best-effort text extraction via pypdf (degraded-mode fallback)."""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _count_pages(pdf_bytes: bytes) -> int:
    return len(PdfReader(io.BytesIO(pdf_bytes)).pages)


def extract_text(pdf_bytes: bytes) -> tuple[str, bool]:
    """Extract the ATS text layer, preferring pdftotext.

    Returns ``(text, degraded)``. ``degraded`` is True when pdftotext was
    unavailable/failed and the pypdf fallback was used.
    """
    text = _extract_with_pdftotext(pdf_bytes)
    if text is not None:
        return text, False
    return _extract_with_pypdf(pdf_bytes), True


# ── matching helpers ─────────────────────────────────────────────────────────


def _normalise(text: str) -> str:
    """Lowercase + collapse whitespace for robust substring matching."""
    return re.sub(r"\s+", " ", text).lower().strip()


def _keyword_in_text(keyword: str, norm_text: str) -> bool:
    """Word-boundary, case-insensitive literal match."""
    pattern = r"\b" + re.escape(_normalise(keyword)) + r"\b"
    return re.search(pattern, norm_text) is not None


def _normalise_keywords(
    jd_keywords: Sequence[str] | Sequence[tuple[str, float]] | None,
) -> list[tuple[str, float]]:
    result: list[tuple[str, float]] = []
    for item in jd_keywords or ():
        if isinstance(item, (tuple, list)) and len(item) == 2:
            result.append((str(item[0]), float(item[1])))
        else:
            result.append((str(item), 1.0))
    return result


def _section_headings(
    section_order: Sequence[str] | None,
    template_manifest: dict | None,
) -> list[str]:
    mapping = DEFAULT_SECTION_HEADINGS
    if template_manifest and isinstance(template_manifest.get("section_headings"), dict):
        mapping = {**DEFAULT_SECTION_HEADINGS, **template_manifest["section_headings"]}
    return [
        mapping.get(section, section.replace("_", " ").title()) for section in (section_order or ())
    ]


# ── check builders ───────────────────────────────────────────────────────────


def _check_page_count(pdf_bytes: bytes, expected_pages: int) -> VerificationCheck:
    actual = _count_pages(pdf_bytes)
    if actual <= expected_pages:
        return VerificationCheck(
            name="page_count",
            status=CheckStatus.PASSED,
            details=f"{actual} page(s) within limit of {expected_pages}",
        )
    return VerificationCheck(
        name="page_count",
        status=CheckStatus.FAILED,
        details=f"{actual} page(s) exceed limit of {expected_pages}",
    )


def _check_contact(text: str, contact: PersonalInfo | None) -> VerificationCheck:
    if contact is None or (not contact.email and not contact.phone):
        return VerificationCheck(
            name="contact",
            status=CheckStatus.SKIPPED,
            details="no contact details provided to verify",
        )
    norm_text = _normalise(text)
    missing: list[str] = []
    for label, value in (("email", contact.email), ("phone", contact.phone)):
        if value and _normalise(value) not in norm_text:
            missing.append(f"{label} {value!r} not found as literal text")
    if missing:
        return VerificationCheck(
            name="contact",
            status=CheckStatus.FAILED,
            details="; ".join(missing),
        )
    return VerificationCheck(
        name="contact",
        status=CheckStatus.PASSED,
        details="email/phone present as literal text",
    )


def _check_reading_order(
    text: str,
    section_order: Sequence[str] | None,
    template_manifest: dict | None,
    warnings: list[str],
) -> VerificationCheck:
    if not section_order:
        return VerificationCheck(
            name="reading_order",
            status=CheckStatus.SKIPPED,
            details="no section_order provided",
        )
    headings = _section_headings(section_order, template_manifest)
    norm_text = _normalise(text)
    positions: list[int | None] = []
    for heading in headings:
        idx = norm_text.find(_normalise(heading))
        positions.append(idx if idx >= 0 else None)

    missing = [h for h, p in zip(headings, positions, strict=False) if p is None]
    if missing:
        warnings.append(f"section headings not found in extraction: {missing}")

    violations: list[str] = []
    last = -1
    for heading, pos in zip(headings, positions, strict=False):
        if pos is None:
            continue
        if pos < last:
            violations.append(f"{heading!r} appears out of order")
        last = max(last, pos)

    if violations:
        return VerificationCheck(
            name="reading_order",
            status=CheckStatus.FAILED,
            details="; ".join(violations),
        )
    return VerificationCheck(
        name="reading_order",
        status=CheckStatus.PASSED,
        details=f"headings in order: {', '.join(headings)}",
    )


def _check_text_integrity(text: str) -> VerificationCheck:
    cid_matches = _CID_MARKER.findall(text)
    replacement_count = text.count(_REPLACEMENT_CHAR)
    problems: list[str] = []
    if cid_matches:
        problems.append(f"{len(cid_matches)} (cid:NNN) marker(s)")
    if replacement_count:
        problems.append(f"{replacement_count} replacement character(s)")
    if problems:
        return VerificationCheck(
            name="text_integrity",
            status=CheckStatus.FAILED,
            details="; ".join(problems),
        )
    return VerificationCheck(
        name="text_integrity",
        status=CheckStatus.PASSED,
        details="clean text layer, no (cid:NNN) markers or replacement chars",
    )


def _apply_style_rule(rule: str, spec: str, norm_text: str) -> VerificationCheck:
    """Interpret a single style-rule spec against normalised text.

    Spec prefixes:
        required:<text>  — text must appear
        absent:<text>    — text must NOT appear
        regex:<pattern>  — regex must match
        anything else    — advisory only (PASSED, surfaced as info)
    """
    stripped = spec.strip()
    if stripped.lower().startswith("required:"):
        needle = _normalise(stripped[len("required:") :])
        if needle and needle in norm_text:
            return VerificationCheck(
                name=f"style_rule_{rule}",
                status=CheckStatus.PASSED,
                details=f"required text {needle!r} present",
            )
        return VerificationCheck(
            name=f"style_rule_{rule}",
            status=CheckStatus.FAILED,
            details=f"required text {needle!r} missing",
        )
    if stripped.lower().startswith("absent:"):
        needle = _normalise(stripped[len("absent:") :])
        if needle and needle in norm_text:
            return VerificationCheck(
                name=f"style_rule_{rule}",
                status=CheckStatus.FAILED,
                details=f"forbidden text {needle!r} present",
            )
        return VerificationCheck(
            name=f"style_rule_{rule}",
            status=CheckStatus.PASSED,
            details=f"forbidden text {needle!r} absent",
        )
    if stripped.lower().startswith("regex:"):
        pattern = stripped[len("regex:") :].strip()
        try:
            matched = re.search(pattern, norm_text) is not None
        except re.error as exc:
            return VerificationCheck(
                name=f"style_rule_{rule}",
                status=CheckStatus.SKIPPED,
                details=f"invalid regex {pattern!r}: {exc}",
            )
        return VerificationCheck(
            name=f"style_rule_{rule}",
            status=CheckStatus.PASSED if matched else CheckStatus.FAILED,
            details=f"regex {pattern!r} matched" if matched else f"regex {pattern!r} did not match",
        )
    return VerificationCheck(
        name=f"style_rule_{rule}",
        status=CheckStatus.PASSED,
        details=f"advisory: {spec}",
    )


def _check_template_rules(text: str, template_manifest: dict | None) -> list[VerificationCheck]:
    """Run targeted checks from the active template's style_rules/known_pitfalls."""
    if not template_manifest:
        return []
    norm_text = _normalise(text)
    checks: list[VerificationCheck] = []

    style_rules = template_manifest.get("style_rules")
    if isinstance(style_rules, dict):
        for rule, spec in style_rules.items():
            checks.append(_apply_style_rule(str(rule), str(spec), norm_text))

    pitfalls = template_manifest.get("known_pitfalls")
    if isinstance(pitfalls, list) and pitfalls:
        present = [p for p in pitfalls if _normalise(str(p)) in norm_text]
        if present:
            checks.append(
                VerificationCheck(
                    name="known_pitfalls",
                    status=CheckStatus.FAILED,
                    details="known pitfalls present: " + "; ".join(str(p) for p in present),
                )
            )
        else:
            checks.append(
                VerificationCheck(
                    name="known_pitfalls",
                    status=CheckStatus.PASSED,
                    details=f"{len(pitfalls)} known pitfalls checked, none present",
                )
            )
    return checks


def _build_keyword_matches(
    text: str,
    jd_keywords: Sequence[str] | Sequence[tuple[str, float]] | None,
    candidate_skills: Sequence[str] | None,
    synonym_map: dict[str, list[str]] | None,
) -> tuple[list[KeywordMatch], VerificationCheck]:
    keywords = _normalise_keywords(jd_keywords)
    if not keywords:
        return [], VerificationCheck(
            name="keyword_coverage",
            status=CheckStatus.SKIPPED,
            details="no jd_keywords provided",
        )

    norm_text = _normalise(text)
    candidate_set = {_normalise(s) for s in candidate_skills or ()}
    synonyms_by_key = {
        _normalise(k): [_normalise(s) for s in v] for k, v in (synonym_map or {}).items()
    }

    matches: list[KeywordMatch] = []
    for keyword, priority in keywords:
        key = _normalise(keyword)
        if _keyword_in_text(keyword, norm_text):
            matches.append(
                KeywordMatch(keyword=keyword, priority=priority, status=KeywordStatus.COVERED)
            )
            continue
        synonyms = synonyms_by_key.get(key, [])
        found = next((s for s in synonyms if _keyword_in_text(s, norm_text)), None)
        if found is not None:
            matches.append(
                KeywordMatch(
                    keyword=keyword,
                    priority=priority,
                    status=KeywordStatus.SYNONYM_ONLY,
                    note=f"found synonym {found!r}",
                )
            )
            continue
        if key in candidate_set or any(s in candidate_set for s in synonyms):
            matches.append(
                KeywordMatch(
                    keyword=keyword,
                    priority=priority,
                    status=KeywordStatus.MISSING_HAVE,
                    note="candidate has this skill but it is absent from the PDF",
                )
            )
        else:
            matches.append(
                KeywordMatch(
                    keyword=keyword,
                    priority=priority,
                    status=KeywordStatus.MISSING_GAP,
                    note="not found in candidate skills (genuine gap)",
                )
            )

    covered = sum(
        1 for m in matches if m.status in (KeywordStatus.COVERED, KeywordStatus.SYNONYM_ONLY)
    )
    missing = len(matches) - covered
    details = f"{covered}/{len(matches)} covered ({100 * covered // len(matches)}%)"
    if missing:
        return matches, VerificationCheck(
            name="keyword_coverage", status=CheckStatus.FAILED, details=details
        )
    return matches, VerificationCheck(
        name="keyword_coverage", status=CheckStatus.PASSED, details=details
    )


# ── public API ───────────────────────────────────────────────────────────────


def verify_pdf_output(
    pdf_bytes: bytes,
    expected_pages: int,
    jd_keywords: Sequence[str] | Sequence[tuple[str, float]] | None = None,
    template_manifest: dict | None = None,
    *,
    contact: PersonalInfo | None = None,
    section_order: Sequence[str] | None = None,
    candidate_skills: Sequence[str] | None = None,
    synonym_map: dict[str, list[str]] | None = None,
) -> VerificationResult:
    """Verify generated PDF bytes against page limit and ATS text-layer checks.

    Args:
        pdf_bytes: rendered PDF document bytes.
        expected_pages: maximum acceptable page count (config.max_pages).
        jd_keywords: JD skill names to check coverage for. Each item may be a
            plain name (priority 1.0) or a ``(name, priority)`` tuple.
        template_manifest: optional ``{"section_headings": {...},
            "style_rules": {rule: spec}, "known_pitfalls": [...]}`` override.
            style_rules specs may be prefixed ``required:``/``absent:``/``regex:``;
            other values are advisory. known_pitfalls phrases must be absent.
        contact: expected personal contact details (email/phone).
        section_order: ordered section keys to verify reading order.
        candidate_skills: skills the candidate actually has (for missing-have
            vs missing-gap classification).
        synonym_map: keyword -> list of accepted synonyms.

    Returns:
        VerificationResult with per-check outcomes and keyword matches.
    """
    warnings: list[str] = []

    checks = [_check_page_count(pdf_bytes, expected_pages)]

    text, degraded = extract_text(pdf_bytes)
    if degraded:
        warnings.append(
            "pdftotext unavailable; using pypdf fallback for text-layer verification"
        )
        log_event(
            logger,
            logging.WARNING,
            "verification_degraded",
            "pdftotext unavailable; using pypdf fallback for verification",
            extractor="pypdf",
            preferred_extractor="pdftotext",
            fallback=True,
        )
        checks.append(
            VerificationCheck(
                name="text_layer",
                status=CheckStatus.SKIPPED,
                details="pdftotext unavailable; pypdf fallback used",
            )
        )
    else:
        checks.append(
            VerificationCheck(
                name="text_layer",
                status=CheckStatus.PASSED,
                details=f"extracted {len(text)} chars",
            )
        )
    checks.append(_check_contact(text, contact))
    checks.append(_check_reading_order(text, section_order, template_manifest, warnings))
    checks.append(_check_text_integrity(text))
    checks.extend(_check_template_rules(text, template_manifest))

    keyword_matches, keyword_check = _build_keyword_matches(
        text, jd_keywords, candidate_skills, synonym_map
    )
    checks.append(keyword_check)

    return VerificationResult(
        checks=checks,
        keyword_matches=keyword_matches,
        style_checks=verify_style(text),
        extracted_text=text,
        degraded=degraded,
        warnings=warnings,
    )


class PdfVerifier:
    """VerifierPort implementation delegating to :func:`verify_pdf_output`."""

    def verify_pdf_output(
        self,
        pdf_bytes: bytes,
        expected_pages: int,
        jd_keywords: Sequence[str] | Sequence[tuple[str, float]] | None = None,
        template_manifest: dict | None = None,
        *,
        contact: PersonalInfo | None = None,
        section_order: Sequence[str] | None = None,
        candidate_skills: Sequence[str] | None = None,
        synonym_map: dict[str, list[str]] | None = None,
    ) -> VerificationResult:
        return verify_pdf_output(
            pdf_bytes,
            expected_pages,
            jd_keywords,
            template_manifest,
            contact=contact,
            section_order=section_order,
            candidate_skills=candidate_skills,
            synonym_map=synonym_map,
        )
