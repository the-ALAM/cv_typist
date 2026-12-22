"""Tests for the PDF verifier — unit tests use hand-built minimal PDFs
(no Typst required); one integration test renders a real resume via Typst.

pdftotext (poppler) is used for text-layer extraction. If it is missing the
degraded-mode path is exercised via monkeypatch.
"""

from __future__ import annotations

import io
import shutil

import pytest
from pypdf import PdfReader

from src.domain.models import LayoutParams, PersonalInfo, ResolvedContent
from src.domain.verification import (
    CheckStatus,
    KeywordStatus,
)
from src.infra.verifier import (
    PdfVerifier,
    _extract_with_pdftotext,
    extract_text,
    verify_pdf_output,
)

PDFTOTEXT_AVAILABLE = shutil.which("pdftotext") is not None


def build_pdf(texts: list[str]) -> bytes:
    """Build a minimal valid single/multi-page PDF whose text layer is *texts*.

    Each entry becomes one page drawing a single line of text. Uses a standard
    Helvetica base-14 font so both pypdf and pdftotext can extract the text.
    """
    n = len(texts)
    objs: list[str] = []
    objs.append("<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{3 + i} 0 R" for i in range(n))
    objs.append(f"<< /Type /Pages /Kids [{kids}] /Count {n} >>")
    for i in range(n):
        content_id = 3 + n + i
        font_id = 3 + 2 * n + i
        objs.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Contents {content_id} 0 R /Resources << /Font << /F1 {font_id} 0 R >> >> >>"
        )
    for text in texts:
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET"
        objs.append(f"<< /Length {len(stream.encode())} >>\nstream\n{stream}\nendstream")
    for _ in range(n):
        objs.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for idx, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += f"{idx} 0 obj\n{body}\nendobj\n".encode()
    xref_pos = len(out)
    count = 3 + 3 * n
    out += f"xref\n0 {count}\n".encode()
    out += b"0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {count} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
    return bytes(out)


SIMPLE_CONTACT = PersonalInfo(name="Jane", email="jane@example.com", phone="555-1234")
CONTACT_HEADER = "Jane Doe jane@example.com 555-1234"


# ── page count ────────────────────────────────────────────────────────────────


class TestPageCount:
    def test_within_limit_passes(self) -> None:
        result = verify_pdf_output(build_pdf(["hello"]), expected_pages=1)
        check = next(c for c in result.checks if c.name == "page_count")
        assert check.status == CheckStatus.PASSED

    def test_multiple_pages_within_limit(self) -> None:
        result = verify_pdf_output(build_pdf(["a", "b"]), expected_pages=2)
        check = next(c for c in result.checks if c.name == "page_count")
        assert check.status == CheckStatus.PASSED

    def test_over_limit_fails(self) -> None:
        result = verify_pdf_output(build_pdf(["a", "b", "c"]), expected_pages=1)
        check = next(c for c in result.checks if c.name == "page_count")
        assert check.status == CheckStatus.FAILED
        assert result.passed is False


# ── contact check ─────────────────────────────────────────────────────────────


class TestContact:
    def test_contact_present_passes(self) -> None:
        result = verify_pdf_output(
            build_pdf([CONTACT_HEADER]), expected_pages=1, contact=SIMPLE_CONTACT
        )
        check = next(c for c in result.checks if c.name == "contact")
        assert check.status == CheckStatus.PASSED

    def test_contact_missing_fails(self) -> None:
        result = verify_pdf_output(
            build_pdf(["No contact here"]), expected_pages=1, contact=SIMPLE_CONTACT
        )
        check = next(c for c in result.checks if c.name == "contact")
        assert check.status == CheckStatus.FAILED
        assert "email" in check.details and "phone" in check.details

    def test_contact_skipped_when_none(self) -> None:
        result = verify_pdf_output(build_pdf([CONTACT_HEADER]), expected_pages=1, contact=None)
        check = next(c for c in result.checks if c.name == "contact")
        assert check.status == CheckStatus.SKIPPED
        assert result.passed is True

    def test_international_phone_passes(self) -> None:
        """International phone with '+' prefix must match as literal text."""
        phone = "+49 30 1234 5678"
        contact = PersonalInfo(name="Hans", email="hans@example.com", phone=phone)
        text = f"Hans {phone} hans@example.com"
        result = verify_pdf_output(build_pdf([text]), expected_pages=1, contact=contact)
        check = next(c for c in result.checks if c.name == "contact")
        assert check.status == CheckStatus.PASSED

    def test_parenthesized_phone_passes(self) -> None:
        """Parenthesized phone format must match as literal text."""
        phone = "(555) 123-4567"
        contact = PersonalInfo(name="Jane", email="jane@example.com", phone=phone)
        text = f"Jane {phone} jane@example.com"
        result = verify_pdf_output(build_pdf([text]), expected_pages=1, contact=contact)
        check = next(c for c in result.checks if c.name == "contact")
        assert check.status == CheckStatus.PASSED


# ── reading order ─────────────────────────────────────────────────────────────


class TestReadingOrder:
    def test_in_order_passes(self) -> None:
        text = "\n".join(
            ["Technical Skills", "Python", "Experience", "Senior Engineer", "Education", "MIT"]
        )
        result = verify_pdf_output(
            build_pdf([text]),
            expected_pages=1,
            section_order=["skills", "experience", "education"],
        )
        check = next(c for c in result.checks if c.name == "reading_order")
        assert check.status == CheckStatus.PASSED

    def test_out_of_order_fails(self) -> None:
        text = "\n".join(
            ["Education", "MIT", "Experience", "Senior Engineer", "Technical Skills", "Python"]
        )
        result = verify_pdf_output(
            build_pdf([text]),
            expected_pages=1,
            section_order=["skills", "experience", "education"],
        )
        check = next(c for c in result.checks if c.name == "reading_order")
        assert check.status == CheckStatus.FAILED

    def test_skipped_without_section_order(self) -> None:
        result = verify_pdf_output(build_pdf(["hello"]), expected_pages=1)
        check = next(c for c in result.checks if c.name == "reading_order")
        assert check.status == CheckStatus.SKIPPED


# ── text integrity ────────────────────────────────────────────────────────────


class TestTextIntegrity:
    def test_cid_marker_fails(self) -> None:
        result = verify_pdf_output(build_pdf(["Some (cid:12) glyph"]), expected_pages=1)
        check = next(c for c in result.checks if c.name == "text_integrity")
        assert check.status == CheckStatus.FAILED

    def test_replacement_char_fails(self, monkeypatch) -> None:
        # pdftotext mangles U+FFFD, so exercise the check with a direct
        # extraction stub (this is what the pypdf fallback path produces).
        monkeypatch.setattr(
            "src.infra.verifier._extract_with_pdftotext",
            lambda pdf: "Broken \ufffd char",
        )
        result = verify_pdf_output(build_pdf(["placeholder"]), expected_pages=1)
        check = next(c for c in result.checks if c.name == "text_integrity")
        assert check.status == CheckStatus.FAILED

    def test_clean_text_passes(self) -> None:
        result = verify_pdf_output(build_pdf(["Clean text"]), expected_pages=1)
        check = next(c for c in result.checks if c.name == "text_integrity")
        assert check.status == CheckStatus.PASSED


# ── keyword coverage ──────────────────────────────────────────────────────────


class TestKeywordCoverage:
    def test_keyword_covered(self) -> None:
        result = verify_pdf_output(
            build_pdf(["Python and FastAPI experience"]),
            expected_pages=1,
            jd_keywords=["Python", "FastAPI"],
        )
        statuses = {m.keyword: m.status for m in result.keyword_matches}
        assert statuses["Python"] == KeywordStatus.COVERED
        assert statuses["FastAPI"] == KeywordStatus.COVERED

    def test_keyword_synonym_only(self) -> None:
        result = verify_pdf_output(
            build_pdf(["Proficient in JS"]),
            expected_pages=1,
            jd_keywords=["JavaScript"],
            synonym_map={"JavaScript": ["JS"]},
        )
        match = result.keyword_matches[0]
        assert match.status == KeywordStatus.SYNONYM_ONLY

    def test_keyword_missing_have(self) -> None:
        result = verify_pdf_output(
            build_pdf(["Python"]),
            expected_pages=1,
            jd_keywords=["Python", "Kubernetes"],
            candidate_skills=["Python", "Kubernetes"],
        )
        by_keyword = {m.keyword: m.status for m in result.keyword_matches}
        assert by_keyword["Kubernetes"] == KeywordStatus.MISSING_HAVE

    def test_keyword_missing_gap(self) -> None:
        result = verify_pdf_output(
            build_pdf(["Python"]),
            expected_pages=1,
            jd_keywords=["Python", "Rust"],
            candidate_skills=["Python"],
        )
        by_keyword = {m.keyword: m.status for m in result.keyword_matches}
        assert by_keyword["Rust"] == KeywordStatus.MISSING_GAP

    def test_keyword_word_boundary_no_false_positive(self) -> None:
        result = verify_pdf_output(
            build_pdf(["I know JavaScript"]),
            expected_pages=1,
            jd_keywords=["Java"],
        )
        assert result.keyword_matches[0].status == KeywordStatus.MISSING_GAP

    def test_priority_from_tuples(self) -> None:
        result = verify_pdf_output(
            build_pdf(["Python"]),
            expected_pages=1,
            jd_keywords=[("Python", 1.0), ("Kubernetes", 0.5)],
            candidate_skills=["Python"],
        )
        by_keyword = {m.keyword: m for m in result.keyword_matches}
        assert by_keyword["Kubernetes"].priority == 0.5

    def test_keyword_coverage_check_fails_when_missing(self) -> None:
        result = verify_pdf_output(
            build_pdf(["Python"]),
            expected_pages=1,
            jd_keywords=["Python", "Rust"],
            candidate_skills=["Python"],
        )
        check = next(c for c in result.checks if c.name == "keyword_coverage")
        assert check.status == CheckStatus.FAILED
        assert result.passed is False

    def test_skipped_without_keywords(self) -> None:
        result = verify_pdf_output(build_pdf(["Python"]), expected_pages=1)
        check = next(c for c in result.checks if c.name == "keyword_coverage")
        assert check.status == CheckStatus.SKIPPED


# ── degraded mode ─────────────────────────────────────────────────────────────


class TestDegradedMode:
    def test_pdftotext_missing_degrades(self, monkeypatch) -> None:
        monkeypatch.setattr("src.infra.verifier._extract_with_pdftotext", lambda pdf: None)
        result = verify_pdf_output(
            build_pdf(["Python"]),
            expected_pages=1,
            jd_keywords=["Python"],
            contact=SIMPLE_CONTACT,
            section_order=["skills"],
        )
        assert result.degraded is True
        names = {c.name for c in result.checks}
        assert "text_layer" in names
        text_layer = next(c for c in result.checks if c.name == "text_layer")
        assert text_layer.status == CheckStatus.SKIPPED
        # Stable check contract: every text-layer check is still emitted
        # against the pypdf fallback text, never silently dropped.
        assert {"contact", "reading_order", "text_integrity"} <= names
        # pypdf fallback still runs keyword checks
        assert any(m.status == KeywordStatus.COVERED for m in result.keyword_matches)
        assert any("pdftotext unavailable" in w for w in result.warnings)

    @pytest.mark.skipif(not PDFTOTEXT_AVAILABLE, reason="pdftotext not installed")
    def test_real_pdftotext_extraction(self) -> None:
        pdf = build_pdf(["Jane Doe jane@example.com 555-1234"])
        text = _extract_with_pdftotext(pdf)
        assert text is not None
        assert "jane@example.com" in text


# ── template style rules / known pitfalls ──────────────────────────────────


class TestTemplateRules:
    MANIFEST = {
        "style_rules": {
            "bullet font must match body font": "required: Typst",
            "links must be visible": "absent: hidden links",
            "two-column layout": "advisory: keep contact compact",
            "email format": "regex: jane@example\\.com",
        },
        "known_pitfalls": [
            "orphaned entry titles need a hanging indent",
            "links must be visible",
        ],
    }

    def test_required_rule_pass(self) -> None:
        result = verify_pdf_output(
            build_pdf(["Typst bullet with matching font"]),
            expected_pages=1,
            template_manifest=self.MANIFEST,
        )
        by_name = {c.name: c.status for c in result.checks}
        assert by_name["style_rule_bullet font must match body font"] == CheckStatus.PASSED

    def test_required_rule_fail(self) -> None:
        result = verify_pdf_output(
            build_pdf(["no required token here"]),
            expected_pages=1,
            template_manifest=self.MANIFEST,
        )
        by_name = {c.name: c.status for c in result.checks}
        assert by_name["style_rule_bullet font must match body font"] == CheckStatus.FAILED

    def test_absent_rule_pass(self) -> None:
        result = verify_pdf_output(
            build_pdf(["clean text, no forbidden phrase"]),
            expected_pages=1,
            template_manifest=self.MANIFEST,
        )
        by_name = {c.name: c.status for c in result.checks}
        assert by_name["style_rule_links must be visible"] == CheckStatus.PASSED

    def test_absent_rule_fail(self) -> None:
        result = verify_pdf_output(
            build_pdf(["hidden links in this text"]),
            expected_pages=1,
            template_manifest=self.MANIFEST,
        )
        by_name = {c.name: c.status for c in result.checks}
        assert by_name["style_rule_links must be visible"] == CheckStatus.FAILED

    def test_advisory_rule_always_passes(self) -> None:
        result = verify_pdf_output(
            build_pdf(["whatever"]),
            expected_pages=1,
            template_manifest=self.MANIFEST,
        )
        by_name = {c.name: c.status for c in result.checks}
        assert by_name["style_rule_two-column layout"] == CheckStatus.PASSED

    def test_regex_rule(self) -> None:
        result = verify_pdf_output(
            build_pdf(["email: jane@example.com"]),
            expected_pages=1,
            template_manifest=self.MANIFEST,
        )
        by_name = {c.name: c.status for c in result.checks}
        assert by_name["style_rule_email format"] == CheckStatus.PASSED

    def test_known_pitfalls_present_fails(self) -> None:
        result = verify_pdf_output(
            build_pdf(["orphaned entry titles need a hanging indent"]),
            expected_pages=1,
            template_manifest=self.MANIFEST,
        )
        by_name = {c.name: c.status for c in result.checks}
        assert by_name["known_pitfalls"] == CheckStatus.FAILED

    def test_known_pitfalls_absent_passes(self) -> None:
        result = verify_pdf_output(
            build_pdf(["clean well-formatted output"]),
            expected_pages=1,
            template_manifest=self.MANIFEST,
        )
        by_name = {c.name: c.status for c in result.checks}
        assert by_name["known_pitfalls"] == CheckStatus.PASSED

    def test_no_manifest_skips_template_rules(self) -> None:
        result = verify_pdf_output(build_pdf(["clean text"]), expected_pages=1)
        names = {c.name for c in result.checks}
        assert not any(n.startswith("style_rule_") or n == "known_pitfalls" for n in names)


# ── PdfVerifier port adapter ─────────────────────────────────────────────────


class TestPdfVerifierAdapter:
    def test_delegates_to_function(self) -> None:
        verifier = PdfVerifier()
        pdf = build_pdf(["Python"])
        result = verifier.verify_pdf_output(pdf, expected_pages=1, jd_keywords=["Python"])
        assert isinstance(result.checks, list)
        assert any(c.name == "page_count" for c in result.checks)
        assert any(m.keyword == "Python" for m in result.keyword_matches)

    def test_matches_verifier_port(self) -> None:
        from src.application.ports import VerifierPort

        assert isinstance(PdfVerifier(), VerifierPort)


# ── integration: real Typst render ────────────────────────────────────────────


@pytest.mark.integration
class TestIntegrationRealPdf:
    def test_rendered_resume_verifies(self, tmp_path) -> None:
        from pathlib import Path

        from src.domain.models import ExperienceItem
        from src.infra.renderer import Renderer

        phone_intl = "+49 30 1234 5678"
        content = ResolvedContent(
            experiences=[
                ExperienceItem(
                    id="exp-1",
                    role="Senior Engineer",
                    company="Acme",
                    date="2023-01 – 2024-01",
                    bullets=["Built scalable APIs in Python using FastAPI"],
                    keywords=["Python", "FastAPI"],
                    priority=0.9,
                )
            ],
            personal=PersonalInfo(name="Jane Doe", email="jane@example.com", phone=phone_intl),
            skills={"Languages": ["Python", "Go"]},
            section_order=["skills", "experience"],
        )
        renderer = Renderer(templates_dir=Path("templates"))
        pdf_bytes, page_count = renderer.render(content, LayoutParams(), tmp_path)
        assert page_count >= 1

        # Confirm email and phone are extractable as literal text via the
        # production extractor (pdftotext when available, pypdf fallback).
        extracted, _degraded = extract_text(pdf_bytes)
        assert "jane@example.com" in extracted
        assert phone_intl in extracted

        result = verify_pdf_output(
            pdf_bytes,
            expected_pages=1,
            jd_keywords=["Python", "FastAPI", "Go", "Kubernetes"],
            contact=content.personal,
            section_order=content.section_order,
            candidate_skills=["Python", "Go", "FastAPI"],
        )
        # contact + reading order should pass on a real render
        by_name = {c.name: c.status for c in result.checks}
        assert by_name["page_count"] in (CheckStatus.PASSED, CheckStatus.FAILED)
        assert by_name["contact"] == CheckStatus.PASSED
        assert by_name["reading_order"] == CheckStatus.PASSED
        assert by_name["text_integrity"] == CheckStatus.PASSED

    def test_reader_can_parse_built_pdf(self) -> None:
        pdf = build_pdf(["one"])
        assert len(PdfReader(io.BytesIO(pdf)).pages) == 1
