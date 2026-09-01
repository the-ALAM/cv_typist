"""Tests for CVT-35 AC #7 — bounded official-source company research."""

from __future__ import annotations

import json

from src.domain.models import ParsedJD
from src.infra.company_researcher import (
    CompanyResearcher,
    _PageFetchResult,
    html_to_text,
)


def _fetch_ok(html: str):
    def _fetch(url: str, timeout: float, max_bytes: int) -> _PageFetchResult:
        return _PageFetchResult(True, 200, html, "", url)

    return _fetch


def _fetch_fail(reason: str):
    def _fetch(url: str, timeout: float, max_bytes: int) -> _PageFetchResult:
        return _PageFetchResult(False, 0, "", reason, url)

    return _fetch


_ABOUT_HTML = """
<html><head><title>About Medica</title></head><body>
<script>alert('ignore me'); fetch('https://evil.example');</script>
<p>Medica is a nonprofit health plan serving more than a million members
with coordinated, quality care across the Midwest.</p>
<p>Careers at Medica: join our data-driven team.</p>
</body></html>
"""


class TestHtmlToText:
    def test_strips_scripts_and_tags(self) -> None:
        text = html_to_text(_ABOUT_HTML)
        assert "alert" not in text
        assert "<" not in text
        assert "nonprofit health plan" in text

    def test_collapses_whitespace(self) -> None:
        assert html_to_text("<p>a\n  b</p>") == "a b"


class TestDeriveOfficialDomain:
    def test_in_jd_url_matching_company(self) -> None:
        jd = ParsedJD(
            company="Medica",
            raw_text="Apply at https://www.medica.com/careers today. Also see https://jobs.other.org.",
        )
        assert CompanyResearcher().derive_official_domain(jd) == "medica.com"

    def test_no_matching_url_returns_empty(self) -> None:
        jd = ParsedJD(company="Medica", raw_text="See https://example.com/posting.")
        assert CompanyResearcher().derive_official_domain(jd) == ""

    def test_no_company_returns_empty(self) -> None:
        assert CompanyResearcher().derive_official_domain(ParsedJD(raw_text="x")) == ""


class TestResearch:
    def test_success_provides_quoted_citations(self) -> None:
        researcher = CompanyResearcher(fetch=_fetch_ok(_ABOUT_HTML))
        report = researcher.research("Medica", "medica.com", keywords=["Medica", "health plan"])
        assert report.has_citations
        block = report.evidence_block()
        assert "medica.com" in block
        assert '"nonprofit health plan' in block or "nonprofit health plan" in block
        # Embedded instructions are inert: quoted as plain text only.
        assert "evil.example" not in block

    def test_fetch_failure_degrades_to_no_citations(self) -> None:
        researcher = CompanyResearcher(fetch=_fetch_fail("network error: ConnectError"))
        report = researcher.research("Medica", "medica.com")
        assert not report.has_citations
        assert all(not a.ok for a in report.attempts)

    def test_no_domain_is_no_research(self) -> None:
        report = CompanyResearcher().research("Medica", "")
        assert not report.has_citations
        assert report.notes

    def test_off_domain_path_is_refused(self) -> None:
        fetched_urls: list[str] = []

        def fetch(url: str, timeout: float, max_bytes: int) -> _PageFetchResult:
            fetched_urls.append(url)
            return _PageFetchResult(True, 200, "<p>ok</p>", "", url)

        researcher = CompanyResearcher(fetch=fetch)
        # Only paths under the official domain are fetched; none off-domain.
        report = researcher.research("Medica", "medica.com", paths=("/about",))
        assert fetched_urls and all("medica.com" in u for u in fetched_urls)
        assert report.attempts

    def test_byte_cap_and_timeout_forwarded(self) -> None:
        seen: dict[str, object] = {}

        def fetch(url: str, timeout: float, max_bytes: int) -> _PageFetchResult:
            seen["timeout"], seen["max_bytes"] = timeout, max_bytes
            return _PageFetchResult(
                True, 200, "<p>Medica health plan quality care for members everywhere</p>", "", url
            )

        CompanyResearcher(timeout=3.0, max_bytes=1000, fetch=fetch).research(
            "Medica", "medica.com", paths=("/",)
        )
        assert seen["timeout"] == 3.0
        assert seen["max_bytes"] == 1000


class TestCoverLetterIntegration:
    def test_researcher_evidence_reaches_prompt_and_report_exposed(self, tmp_path) -> None:
        from src.domain.models import ResolvedContent
        from src.infra.cover_letter import CoverLetterAgent

        content = ResolvedContent(
            experiences=[],
            personal=None,
            skills={"Languages": ["Python"]},
            projects=[],
            education=[],
        )
        captured: dict[str, str] = {}
        letter = json.dumps(
            {
                "opening": "I am excited about the Data Engineer role at Medica.",
                "body_paragraphs": [
                    "Your posting calls for ETL systems. I bring Python pipelines."
                ],
                "motivation": "Medica's nonprofit mission of coordinated care resonates with me.",
                "closing": "I would welcome the chance to discuss the role.",
            }
        )

        class FakeLLM:
            def complete(self, system: str, user: str) -> str:
                if "Extract all named entities" in system:
                    return "[]"
                captured["user"] = user
                return letter

        agent = CoverLetterAgent(
            llm=FakeLLM(), researcher=CompanyResearcher(fetch=_fetch_ok(_ABOUT_HTML))
        )
        parsed = ParsedJD(
            title="Data Engineer",
            company="Medica",
            raw_text="Medica hiring. See https://medica.com/careers. Python required.",
            required_skills=[],
        )
        cover = agent.generate(content, parsed)

        # Prompt contains quoted, URL-attributed official evidence.
        assert "medica.com" in captured["user"]
        # Report exposes structured citations.
        assert agent.research_report is not None
        assert agent.research_report.has_citations
        # Letter retained (grounded candidate terms + JD context).
        assert "Medica" in cover.body

    def test_without_researcher_placeholder_path_unchanged(self) -> None:
        from src.domain.models import ResolvedContent
        from src.infra.cover_letter import CoverLetterAgent

        content = ResolvedContent(
            experiences=[], personal=None, skills={}, projects=[], education=[]
        )
        letter = json.dumps(
            {
                "opening": "Excited about the role.",
                "body_paragraphs": [],
                "motivation": "Their mission aligns with my values. [Company claim: verify independently]",
                "closing": "Looking forward.",
            }
        )

        class FakeLLM:
            def complete(self, system: str, user: str) -> str:
                if "Extract all named entities" in system:
                    return "[]"
                return letter

        agent = CoverLetterAgent(llm=FakeLLM())
        cover = agent.generate(content, ParsedJD(company="Medica"))
        assert "verify independently" in cover.motivation
        assert agent.research_report is None

    def test_research_failure_degrades_gracefully(self) -> None:
        from src.domain.models import ResolvedContent
        from src.infra.cover_letter import CoverLetterAgent

        content = ResolvedContent(
            experiences=[], personal=None, skills={}, projects=[], education=[]
        )
        letter = json.dumps(
            {
                "opening": "Excited.",
                "body_paragraphs": [],
                "motivation": "The mission matters. [Company claim: verify independently]",
                "closing": "Thanks.",
            }
        )

        class FakeLLM:
            def complete(self, system: str, user: str) -> str:
                if "Extract all named entities" in system:
                    return "[]"
                return letter

        agent = CoverLetterAgent(
            llm=FakeLLM(), researcher=CompanyResearcher(fetch=_fetch_fail("timeout"))
        )
        cover = agent.generate(content, ParsedJD(company="Medica", raw_text="https://medica.com x"))
        # No citations -> placeholder path, generation still succeeds.
        assert cover.opening == "Excited."
        assert agent.research_report is not None
        assert not agent.research_report.has_citations
