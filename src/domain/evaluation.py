"""Job evaluation domain models + deterministic eligibility gate.

Dependency rule: stdlib + pydantic only. No imports from src.*.

The eligibility gate is deliberately LLM-free: deterministic, fail-closed rules
so the hard filter is reliable and unit-testable. Scoring happens against four
weighted dimensions (Technical 30%, Experience 25%, Behavioral 15%, Career 30%);
Location is Pass/Fail and not weighted.
"""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

NEUTRAL_SCORE = 50.0

DIMENSION_WEIGHTS: dict[str, float] = {
    "technical_skills": 0.30,
    "experience_match": 0.25,
    "behavioral_fit": 0.15,
    "career_alignment": 0.30,
}

# ── Eligibility gate ────────────────────────────────────────────────────────────


class EligibilityStatus(StrEnum):
    FAIL = "fail"
    PASS = "pass"
    UNVERIFIED = "unverified"


class EligibilityCheck(BaseModel):
    """A single gate criterion result with the quoted source wording."""

    criterion: str
    status: EligibilityStatus
    detail: str | None = None


class EligibilityResult(BaseModel):
    """Outcome of the deterministic eligibility gate.

    ``eligible`` is True unless at least one check FAILs. A role that fails the
    gate is not scored and not drafted.
    """

    eligible: bool
    checks: list[EligibilityCheck] = Field(default_factory=list)
    unverified: list[str] = Field(
        default_factory=list, description="Criteria the posting was silent on"
    )

    @property
    def failed_checks(self) -> list[EligibilityCheck]:
        return [c for c in self.checks if c.status == EligibilityStatus.FAIL]


class CandidateEligibility(BaseModel):
    """Declared eligibility facts about the candidate.

    Values are lower-cased/normalized on input by the caller. ``citizenship``
    also covers permanent residency (both grant full work rights).
    """

    citizenship: list[str] = Field(
        default_factory=list, description="Countries where the candidate is a citizen or PR"
    )
    visa_classes: list[str] = Field(default_factory=list, description="Work visas/permits held")
    security_clearances: list[str] = Field(default_factory=list, description="Clearances held")


class JDRequirements(BaseModel):
    """Eligibility/work-rights requirements classified from a posting.

    Produced deterministically by :func:`classify_eligibility` — never by an LLM.
    """

    citizenship_required: bool = False
    citizenship_countries: list[str] = Field(default_factory=list)
    clearance_required: bool = False
    clearance_level: str | None = None
    work_rights_required: bool = False
    named_visa_class: list[str] = Field(default_factory=list)
    welcomes_international: bool = False
    explicit: bool = Field(
        default=False, description="Posting said anything about eligibility/work rights"
    )


_COUNTRY_TOKENS = {
    "us": {"us", "usa", "united states", "american"},
    "united kingdom": {"uk", "united kingdom", "british"},
    "eu": {"eu", "european", "european union"},
    "germany": {"german", "germany"},
    "denmark": {"danish", "denmark"},
    "sweden": {"swedish", "sweden"},
    "norway": {"norwegian", "norway"},
    "finland": {"finnish", "finland"},
    "france": {"french", "france"},
    "netherlands": {"dutch", "netherlands"},
    "ireland": {"irish", "ireland"},
    "poland": {"polish", "poland"},
    "spain": {"spanish", "spain"},
    "italy": {"italian", "italy"},
    "australia": {"australian", "australia"},
    "canada": {"canadian", "canada"},
    "austria": {"austrian", "austria"},
    "switzerland": {"swiss", "switzerland"},
    "belgium": {"belgian", "belgium"},
    "portugal": {"portuguese", "portugal"},
    "czech republic": {"czech"},
    "japan": {"japanese", "japan"},
    "india": {"indian", "india"},
    "singapore": {"singaporean", "singapore"},
    "new zealand": {"new zealander", "new zealand"},
}
_COUNTRY_TOKEN_SET = frozenset(token for group in _COUNTRY_TOKENS.values() for token in group)

_CITIZENSHIP_RE = re.compile(
    r"\bcitizens?(?:hip)?\b"
    r"|\bpermanent\s+resident\b"
    r"|\bnationals?\b"
    r"|\bpr\s+required\b"
)
_CITIZENSHIP_REQUIRED_RE = re.compile(
    r"\bmust\s+be\s+(?:a\s+)?(?:us|uk|eu|american|british|german|danish|swedish|norwegian|"
    r"finnish|french|dutch|irish|polish|spanish|italian|australian|canadian|austrian|swiss|"
    r"belgian|portuguese|japanese|indian|singaporean)\s+(?:citizen|national)"
    r"|\bcitizens?\s+(?:is\s+)?required"
    r"|\bcitizens\s+only"
    r"|\bpermanent\s+residents?\s+(?:is\s+)?required"
    r"|\bpermanent\s+residents?\s+only"
    r"|\bpr\s+required"
    r"|\b(?:citizenship|nationality)\s+(?:is\s+)?required"
    r"|\b(?:must\s+hold|requires?)\s+(?:a\s+)?(?:us|uk|eu|american|british|german|danish|"
    r"swedish|norwegian|finnish|french|dutch|irish|polish|spanish|italian|australian|canadian|"
    r"austrian|swiss|belgian|portuguese|japanese|indian|singaporean)\s+(?:citizenship|passport)"
)
_CLEARANCE_RE = re.compile(
    r"\bsecurity\s+clearance\b"
    r"|\bclearance\s+(?:is\s+)?(?:required|needed|mandatory)\b"
    r"|\b(?:must|able\s+to)\s+(?:hold|obtain|maintain)\s+(?:an?\s+)?clearance\b"
    r"|\b(?:sc\s+cleared|ts/sci|developed\s+vetting)\b"
)
_CLEARANCE_LEVEL_RE = re.compile(
    r"\b(?:ts/sci|top\s+secret|secret|confidential|sc\s+cleared|developed\s+vetting)\b"
)
_WORK_RIGHTS_RE = re.compile(
    r"\bright\s+to\s+work\b"
    r"|\bwork\s+(?:authorization|permit)\s+(?:is\s+)?(?:required|needed)\b"
    r"|\b(?:must|already|currently)\s+hold\s+(?:a\s+)?valid\s+(?:work\s+permit|visa)\b"
    r"|\bvalid\s+work\s+permit\b"
    r"|\bfull\s+working\s+rights\b"
    r"|\bwork\s+authorization\s+required\b"
)
_NAMED_VISA_RE = re.compile(
    r"\b(eu\s+blue\s+card|blue\s+card|h-1b|h1b|j-1|j1|l-1|l1|o-1|o1|"
    r"tn\s+visa|skilled\s+worker(?:.\s+visa)?|tier\s+2|green\s+card)\b"
)
_SPONSOR_RE = re.compile(
    r"\b(?:we\s+|can\s+)?(?:offer|provide|do)\s+visa\s+sponsorship\b"
    r"|\bvisa\s+sponsorship\s+(?:is\s+)?available\b"
    r"|\binternational\s+applicants?\s+(?:are\s+)?welcome\b"
    r"|\b(?:will|we)\s+sponsor\b"
    r"|\bvisa\s+holders?\s+(?:are\s+)?considered\b"
    r"|\bopen\s+to\s+(?:international\s+)?candidates\b"
)

_SENTENCE_SPLIT_RE = re.compile(r"[.!?\n]+\s*")


def classify_eligibility(jd_text: str) -> JDRequirements:
    """Deterministically classify a posting's eligibility/work-rights signals.

    The classifier is conservative: only explicit wording trips a requirement.
    Silence on a criterion is recorded as ``explicit=False`` so callers can mark
    it unverified rather than assume permission.
    """
    text = (jd_text or "").lower()
    if not text.strip():
        return JDRequirements()

    citizenship_required = bool(_CITIZENSHIP_REQUIRED_RE.search(text))
    countries = _extract_citizenship_countries(text) if citizenship_required else []

    clearance_match = _CLEARANCE_RE.search(text)
    clearance_required = clearance_match is not None
    level_match = _CLEARANCE_LEVEL_RE.search(text)
    clearance_level = level_match.group(0) if level_match else None

    work_rights = bool(_WORK_RIGHTS_RE.search(text))
    named_visa = list({m.group(1) for m in _NAMED_VISA_RE.finditer(text) if m.group(1)})
    sponsors = bool(_SPONSOR_RE.search(text))

    explicit = any(
        (
            citizenship_required,
            clearance_required,
            work_rights,
            bool(named_visa),
            sponsors,
        )
    )

    return JDRequirements(
        citizenship_required=citizenship_required,
        citizenship_countries=countries,
        clearance_required=clearance_required,
        clearance_level=clearance_level,
        work_rights_required=work_rights,
        named_visa_class=named_visa,
        welcomes_international=sponsors,
        explicit=explicit,
    )


def _extract_citizenship_countries(text: str) -> list[str]:
    """Extract country names from citizenship-context sentences.

    Only sentences that mention citizenship/PR wording are scanned, so a
    separate "US-based company" mention does not count as a requirement.
    """
    countries: list[str] = []
    for sentence in _SENTENCE_SPLIT_RE.split(text):
        if not _CITIZENSHIP_RE.search(sentence):
            continue
        for country, tokens in _COUNTRY_TOKENS.items():
            if any(_has_token(sentence, t) for t in tokens):
                countries.append(country)
    # De-duplicate while preserving order.
    seen: set[str] = set()
    return [c for c in countries if not (c in seen or seen.add(c))]


def _has_token(text: str, token: str) -> bool:
    """True when ``token`` appears at word boundaries (supports multi-word phrases)."""
    return re.search(rf"(?<![a-z]){re.escape(token)}(?![a-z])", text) is not None


def evaluate_eligibility(
    candidate: CandidateEligibility,
    reqs: JDRequirements,
) -> EligibilityResult:
    """Run the deterministic hard-filter gate.

    Fail-closed: a required criterion the candidate cannot demonstrate is a FAIL.
    A posting that is silent on a criterion yields UNVERIFIED (proceed, flagged).
    """
    checks: list[EligibilityCheck] = []

    if reqs.citizenship_required:
        if _candidate_covers_countries(candidate, reqs.citizenship_countries):
            checks.append(
                EligibilityCheck(
                    criterion="citizenship",
                    status=EligibilityStatus.PASS,
                    detail="Candidate is a citizen/permanent resident",
                )
            )
        else:
            checks.append(
                EligibilityCheck(
                    criterion="citizenship",
                    status=EligibilityStatus.FAIL,
                    detail="Posting requires citizenship/permanent residency",
                )
            )

    if reqs.clearance_required:
        if candidate.security_clearances:
            checks.append(
                EligibilityCheck(
                    criterion="security_clearance",
                    status=EligibilityStatus.PASS,
                    detail=f"Holds: {', '.join(candidate.security_clearances)}",
                )
            )
        else:
            checks.append(
                EligibilityCheck(
                    criterion="security_clearance",
                    status=EligibilityStatus.FAIL,
                    detail="Posting requires a security clearance"
                    + (f" ({reqs.clearance_level})" if reqs.clearance_level else ""),
                )
            )

    if reqs.work_rights_required and not reqs.welcomes_international:
        if candidate.citizenship or candidate.visa_classes:
            checks.append(
                EligibilityCheck(
                    criterion="work_rights",
                    status=EligibilityStatus.PASS,
                    detail="Candidate has declared right-to-work facts",
                )
            )
        else:
            checks.append(
                EligibilityCheck(
                    criterion="work_rights",
                    status=EligibilityStatus.FAIL,
                    detail="Posting requires existing right to work (valid permit/visa)",
                )
            )

    if reqs.named_visa_class:
        if _holds_named_visa(candidate, reqs.named_visa_class):
            checks.append(
                EligibilityCheck(
                    criterion="visa",
                    status=EligibilityStatus.PASS,
                    detail=f"Holds one of: {', '.join(reqs.named_visa_class)}",
                )
            )
        else:
            checks.append(
                EligibilityCheck(
                    criterion="visa",
                    status=EligibilityStatus.FAIL,
                    detail=f"Posting requires a specific permit: {', '.join(reqs.named_visa_class)}",
                )
            )

    if reqs.welcomes_international:
        checks.append(
            EligibilityCheck(
                criterion="international_welcome",
                status=EligibilityStatus.PASS,
                detail="Posting welcomes international applicants / offers sponsorship",
            )
        )

    if not reqs.explicit:
        checks.append(
            EligibilityCheck(
                criterion="eligibility_silence",
                status=EligibilityStatus.UNVERIFIED,
                detail="Posting is silent on citizenship/residency/work rights",
            )
        )

    failed = [c for c in checks if c.status == EligibilityStatus.FAIL]
    unverified = [c.criterion for c in checks if c.status == EligibilityStatus.UNVERIFIED]
    return EligibilityResult(eligible=not failed, checks=checks, unverified=unverified)


def _candidate_covers_countries(
    candidate: CandidateEligibility, required_countries: list[str]
) -> bool:
    if not candidate.citizenship:
        return False
    if not required_countries:
        return True
    required = {_canonical_country(r) for r in required_countries}
    declared = {_canonical_country(d) for d in candidate.citizenship}
    for req in required:
        if req is None:
            continue
        if req in declared:
            return True
        for d in declared:
            if d and (req in d or d in req):
                return True
    return False


def _canonical_country(value: str) -> str | None:
    """Resolve a country name/adjective to its canonical key in ``_COUNTRY_TOKENS``."""
    v = _normalize(value)
    for country, tokens in _COUNTRY_TOKENS.items():
        if _has_token(v, country) or any(_has_token(v, t) for t in tokens):
            return country
    return None


def _holds_named_visa(candidate: CandidateEligibility, named: list[str]) -> bool:
    if candidate.citizenship:
        return True
    for cls in named:
        c = _normalize(cls)
        for held in candidate.visa_classes:
            if c in _normalize(held) or _normalize(held) in c:
                return True
    return False


def _normalize(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


# ── Scoring ─────────────────────────────────────────────────────────────────────


class DimensionScore(BaseModel):
    """A single scored dimension (0-100) with its weight."""

    name: str
    score: float = Field(ge=0.0, le=100.0)
    weight: float = Field(ge=0.0, le=1.0)
    notes: str | None = None
    neutral: bool = Field(
        default=False,
        description="True when defaulted to neutral due to missing context or LLM failure",
    )


class LocationCheck(BaseModel):
    """Deterministic Pass/Fail location assessment (not weighted)."""

    passed: bool
    note: str | None = None


class SalaryBenchmark(BaseModel):
    """Optional salary benchmark result (BYO data). ``found=False`` = graceful skip."""

    found: bool = False
    company: str | None = None
    city: str | None = None
    source: str | None = None
    index_label: str | None = None
    index_baseline: float | None = None
    baseline_description: str | None = None
    categories: dict[str, dict[str, Any]] = Field(default_factory=dict)
    summary: str | None = None


class JobEvaluation(BaseModel):
    """Complete evaluation for a single role."""

    role: str | None = None
    company: str | None = None
    eligibility: EligibilityResult
    dimensions: list[DimensionScore] = Field(default_factory=list)
    location: LocationCheck
    overall_score: float | None = Field(default=None, ge=0.0, le=100.0)
    verdict: str = ""
    strengths: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    recommendation: str = ""
    salary: SalaryBenchmark | None = None
    warnings: list[str] = Field(default_factory=list)


def weighted_score(dimensions: list[DimensionScore]) -> float:
    """Weighted overall score across the four scored dimensions (weights sum to 1)."""
    if not dimensions:
        return 0.0
    total = sum(d.score * d.weight for d in dimensions)
    return round(total, 1)


def verdict_for(score: float | None) -> str:
    """Map an overall score to a fit verdict."""
    if score is None:
        return "Ineligible"
    if score >= 75:
        return "Strong Fit"
    if score >= 60:
        return "Good Fit"
    if score >= 45:
        return "Moderate Fit"
    if score >= 30:
        return "Weak Fit"
    return "Poor Fit"
