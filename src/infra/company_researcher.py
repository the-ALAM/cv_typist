"""CompanyResearcher — bounded official-source company research with citations.

CVT-35 AC #7: cover-letter company claims must be either (a) JD-derived
context, (b) backed by a structured citation from the company's own official
domain, or (c) marked with the unverified-company placeholder. This adapter
performs (b): it fetches a small, sanitized excerpt from the company's
official website only.

Security contract:
- Fetching is restricted to a caller-supplied official company domain; the
  researcher never follows off-domain redirects or links.
- Bounded: one page, short timeout, byte cap, no JavaScript, no binaries.
- Fetched HTML is stripped to plain text; embedded instructions (prompt
  injection payloads) are inert because the excerpt is only ever used as
  quoted evidence with a URL, never executed or trusted as commands.
- No citation means no externally asserted company fact: failures return an
  empty report and the cover letter falls back to the placeholder.

Dependency rule: domain/ + httpx + stdlib only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

import httpx

# ── Domain models ─────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class CompanyCitation:
    """One verifiable quote from an official company source."""

    url: str
    title: str
    quote: str  # short sanitized plain-text excerpt


@dataclass(frozen=True)
class ResearchAttempt:
    """Outcome of one bounded fetch attempt."""

    url: str
    ok: bool
    reason: str  # "" on success; e.g. "timeout", "off-domain redirect", "too large"


@dataclass
class CompanyResearchReport:
    """Structured result of company research.

    ``citations`` carries every verifiable official-source quote. An empty
    list means NO externally asserted company fact may appear in the letter;
    the placeholder path applies.
    """

    company: str
    official_domain: str
    citations: list[CompanyCitation] = field(default_factory=list)
    attempts: list[ResearchAttempt] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def has_citations(self) -> bool:
        return bool(self.citations)

    def evidence_block(self) -> str:
        """Render citations as a prompt-ready quoted evidence block."""
        if not self.citations:
            return ""
        lines = [f"Official-source research for {self.company}:"]
        for c in self.citations:
            lines.append(f'- "{c.quote}" (source: {c.url})')
        return "\n".join(lines)


# ── Fetcher boundary (subclass/stub for tests; no live web in CI) ────────────


class _PageFetchResult:
    __slots__ = ("ok", "status_code", "text", "reason", "final_url")

    def __init__(
        self,
        ok: bool,
        status_code: int,
        text: str,
        reason: str = "",
        final_url: str = "",
    ) -> None:
        self.ok = ok
        self.status_code = status_code
        self.text = text
        self.reason = reason
        self.final_url = final_url


def _default_fetch(url: str, timeout: float, max_bytes: int) -> _PageFetchResult:
    """Perform one bounded GET of *url* via httpx."""
    try:
        with httpx.Client(
            follow_redirects=False,
            timeout=timeout,
            headers={"User-Agent": "CVTypistCompanyResearch/1.0"},
        ) as client:
            resp = client.get(url)
    except httpx.HTTPError as exc:
        return _PageFetchResult(False, 0, "", f"network error: {type(exc).__name__}")

    if resp.status_code in (301, 302, 303, 307, 308):
        return _PageFetchResult(
            False,
            resp.status_code,
            "",
            "redirect (not followed)",
            str(resp.headers.get("location", "")),
        )
    if resp.status_code != 200:
        return _PageFetchResult(False, resp.status_code, "", f"http status {resp.status_code}")
    if len(resp.content) > max_bytes:
        return _PageFetchResult(False, resp.status_code, "", "response exceeds byte cap")
    return _PageFetchResult(True, resp.status_code, resp.text, "", url)


# ── Sanitization ──────────────────────────────────────────────────────────────


def _domain_of(url: str) -> str:
    """Return the registrable host (last two labels) of *url*, lowercase."""
    try:
        host = urlparse(url).hostname or ""
    except ValueError:
        return ""
    host = host.lower().rstrip(".")
    labels = host.split(".")
    # Naive public-suffix handling: keep the last two labels (three when the
    # second-to-last is a known short TLD like co.uk).
    if len(labels) >= 3 and labels[-2] in {"co", "com", "org", "gov", "ac"}:
        return ".".join(labels[-3:])
    if len(labels) >= 2:
        return ".".join(labels[-2:])
    return host


_TAG_RE = re.compile(r"<(script|style)\b.*?</\1>", re.S | re.I)
_ANY_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)


def html_to_text(html: str) -> str:
    """Strip HTML to sanitized plain text (no tags, no scripts, collapsed WS).

    All markup is removed, so any instructions embedded in the fetched page
    cannot change structure or masquerade as system content; downstream, the
    text is only ever quoted with a URL.
    """
    text = _COMMENT_RE.sub(" ", html)
    text = _TAG_RE.sub(" ", text)
    text = _ANY_TAG_RE.sub(" ", text)
    text = (
        text.replace("&nbsp;", " ")
        .replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
        .replace("&#39;", "'")
    )
    return _WS_RE.sub(" ", text).strip()


def _title_of(html: str, fallback: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
    if not m:
        return fallback
    title = html_to_text(m.group(1))
    return title[:120] if title else fallback


def _quotes_from_text(text: str, keywords: list[str], max_quotes: int = 3) -> list[str]:
    """Select up to *max_quotes* short sentences relevant to *keywords*."""
    sentences = re.split(r"(?<=[.!?])\s+", text)
    scored: list[tuple[float, str]] = []
    for sentence in sentences:
        s = sentence.strip()
        if not (40 <= len(s) <= 300):
            continue
        score = sum(1.0 for kw in keywords if kw.lower() in s.lower())
        if score <= 0:
            continue
        scored.append((score, s))
    scored.sort(key=lambda pair: (-pair[0], len(pair[1])))
    return [s for _, s in scored[:max_quotes]]


# ── Researcher ───────────────────────────────────────────────────────────────


class CompanyResearcher:
    """Bounded official-domain researcher producing structured citations.

    Example::

        researcher = CompanyResearcher()
        report = researcher.research("Acme Corp", official_domain="acme.com")
        if report.has_citations:
            block = report.evidence_block()  # quoted, URL-attributed evidence
    """

    def __init__(
        self,
        timeout: float = 5.0,
        max_bytes: int = 512_000,
        fetch=None,
    ) -> None:
        self._timeout = timeout
        self._max_bytes = max_bytes
        self._fetch = fetch or _default_fetch

    def derive_official_domain(self, parsed_jd) -> str:
        """Derive the company's official domain from a ParsedJD.

        Only URLs already present in the job description are considered, and
        a candidate URL is accepted only when the company name matches the
        domain's labels (e.g. "Medica" ~ medica.com). When no in-JD URL
        matches the company, an empty string is returned and no research is
        performed — the researcher never guesses a domain from the name.
        """
        company = (getattr(parsed_jd, "company", "") or "").strip().lower()
        raw = getattr(parsed_jd, "raw_text", "") or ""
        if not company:
            return ""
        # Normalize to alphanumeric token list for label matching.
        token = re.sub(r"[^a-z0-9]", "", company)
        if not token:
            return ""

        seen: set[str] = set()
        for m in re.finditer(r"https?://([a-z0-9.-]+\.[a-z]{2,})", raw, re.I):
            host = m.group(1).lower()
            domain = _domain_of(f"https://{host}")
            if not domain or domain in seen:
                continue
            seen.add(domain)
            # Accept when the domain's registrable labels contain the company
            # token (medica.com ~ "medica") or vice versa.
            registrable = domain.split(".")[0]
            registrable_token = re.sub(r"[^a-z0-9]", "", registrable)
            if (
                token
                and (token in registrable_token or registrable_token in token)
                and len(token) >= 3
            ):
                return domain
        return ""

    def research(
        self,
        company: str,
        official_domain: str,
        keywords: list[str] | None = None,
        paths: tuple[str, ...] = ("/", "/about", "/company"),
    ) -> CompanyResearchReport:
        """Fetch bounded pages from *official_domain* and build citations.

        Only the supplied *official_domain* is contacted. Any redirect or
        off-domain result aborts that attempt. All failures degrade to an
        empty-citation report (never invented facts).
        """
        report = CompanyResearchReport(company=company, official_domain=official_domain)
        if not official_domain or "." not in official_domain:
            report.notes.append("no official domain provided; no research performed")
            return report

        domain_clean = official_domain.strip().lower()
        domain_clean = re.sub(r"^https?://", "", domain_clean).rstrip("/")
        base = f"https://{domain_clean}"
        if _domain_of(base) != domain_clean:
            report.notes.append("invalid official domain; no research performed")
            return report

        kws = keywords or [company]

        for path in paths:
            url = urljoin(base + "/", path.lstrip("/"))
            if _domain_of(url) != official_domain.strip().lower():
                report.attempts.append(ResearchAttempt(url, False, "off-domain path"))
                continue
            result = self._fetch(url, self._timeout, self._max_bytes)
            if not result.ok:
                report.attempts.append(ResearchAttempt(url, False, result.reason or "fetch failed"))
                continue
            report.attempts.append(ResearchAttempt(url, True, ""))
            text = html_to_text(result.text)
            title = _title_of(result.text, company)
            for quote in _quotes_from_text(text, kws):
                report.citations.append(CompanyCitation(url=url, title=title, quote=quote[:300]))

        if not report.has_citations and not report.attempts:
            report.notes.append("research produced no attempts")
        return report
