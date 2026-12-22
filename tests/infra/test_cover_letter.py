"""Tests for the cover letter agent, language detection, and renderer."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.domain.cover_letter import CoverLetterContent
from src.domain.exceptions import SelectionError, TemplateNotFoundError
from src.domain.models import ExperienceItem, ParsedJD, PersonalInfo, ResolvedContent
from src.infra.cover_letter import (
    CoverLetterAgent,
    CoverLetterRenderer,
    _escape_paragraph,
    build_salutation,
    build_sign_off,
)
from src.infra.jd_parser import detect_language


def _resolved_content() -> ResolvedContent:
    return ResolvedContent(
        experiences=[
            ExperienceItem(
                id="exp-001",
                role="Backend Engineer",
                company="Acme",
                date="2022-01 – 2024-01",
                bullets=["Built APIs in Python", "Led a team"],
                keywords=["Python"],
                priority=0.9,
            )
        ],
        personal=PersonalInfo(name="Ada Lovelace"),
        skills={"programming": ["Python", "FastAPI"]},
    )


class TestDetectLanguage:
    def test_default_english(self) -> None:
        assert detect_language("We are looking for a Python developer") == "en"

    def test_empty(self) -> None:
        assert detect_language("") == "en"
        assert detect_language(None) == "en"

    def test_japanese_script(self) -> None:
        assert detect_language("Pythonの開発者を募集しています。") == "ja"

    def test_chinese_script(self) -> None:
        assert detect_language("我们正在招聘一名 Python 开发工程师。") == "zh"

    def test_cyrillic(self) -> None:
        assert detect_language("Мы ищем Python разработчика.") == "ru"

    def test_arabic(self) -> None:
        assert detect_language("نحن نبحث عن مطور بايثون.") == "ar"

    def test_hebrew(self) -> None:
        assert detect_language("אנחנו מחפשים מפתח Python.") == "he"

    def test_german_umlaut(self) -> None:
        assert (
            detect_language("Wir suchen einen erfahrenen Software-Entwickler für München.") == "de"
        )

    def test_french_word_corpus(self) -> None:
        assert (
            detect_language("Nous recherchons un développeur Python pour rejoindre notre équipe.")
            == "fr"
        )

    def test_spanish_word_corpus(self) -> None:
        assert (
            detect_language("Buscamos un desarrollador de Python con experiencia en equipo.")
            == "es"
        )


class TestSalutationLocalization:
    def test_named_english(self) -> None:
        assert build_salutation("en", "Dr. Jane Smith") == "Dear Dr. Jane Smith,"

    def test_team_english(self) -> None:
        assert build_salutation("en", None) == "Dear Hiring Team,"

    def test_team_empty_addressee(self) -> None:
        assert build_salutation("en", "   ") == "Dear Hiring Team,"

    def test_german_named(self) -> None:
        assert build_salutation("de", "Dr. Schmidt") == "Sehr geehrte:r Dr. Schmidt,"

    def test_german_team(self) -> None:
        assert build_salutation("de", None) == "Sehr geehrtes Team,"

    def test_japanese_named(self) -> None:
        assert build_salutation("ja", "山田") == "山田 様"

    def test_unknown_language_falls_back_to_english(self) -> None:
        assert build_salutation("zz", None) == "Dear Hiring Team,"


class TestSignOffLocalization:
    def test_english(self) -> None:
        assert build_sign_off("en") == "Best regards,"

    def test_german(self) -> None:
        assert build_sign_off("de") == "Mit freundlichen Grüßen,"

    def test_unknown_language_falls_back_to_english(self) -> None:
        assert build_sign_off("zz") == "Best regards,"


class TestParagraphEscape:
    def test_escapes_hash(self) -> None:
        assert _escape_paragraph("Use #hashtags") == "Use \\#hashtags"

    def test_escapes_dollar(self) -> None:
        assert _escape_paragraph("Costs $50") == "Costs \\$50"

    def test_escapes_backslash(self) -> None:
        assert _escape_paragraph("C:\\path") == "C:\\\\path"

    def test_plain_text_unchanged(self) -> None:
        assert _escape_paragraph("hello world") == "hello world"

    def test_does_not_escape_quote(self) -> None:
        assert _escape_paragraph('say "hi"') == 'say "hi"'
        assert _escape_paragraph("email dev@example.com") == "email dev\\@example.com"
        assert _escape_paragraph("<dev@example.com>") == "\\<dev\\@example.com\\>"
        assert _escape_paragraph("*bold* _em_ `code`") == "\\*bold\\* \\_em\\_ \\`code\\`"


class TestCoverLetterAgent:
    def _agent(self, response: str) -> tuple[CoverLetterAgent, MagicMock]:
        llm = MagicMock()
        llm.complete.return_value = response
        return CoverLetterAgent(llm=llm), llm

    def test_generates_structured_content(self) -> None:
        response = (
            '{"opening": "I am excited to join Acme as Backend Engineer.",'
            ' "body_paragraphs": ["I will build reliable APIs for your fintech platform.",'
            ' "I have shipped Python services in production."],'
            ' "motivation": "Acme\'s fintech focus matches my experience.",'
            ' "closing": "I would welcome a conversation."}'
        )
        agent, _ = self._agent(response)
        parsed_jd = ParsedJD(
            title="Backend Engineer", company="Acme", language="en", contact_name=None
        )
        cover = agent.generate(_resolved_content(), parsed_jd)
        assert isinstance(cover, CoverLetterContent)
        assert cover.language == "en"
        assert cover.company == "Acme"
        assert cover.role == "Backend Engineer"
        assert cover.salutation == "Dear Hiring Team,"
        assert cover.sign_off == "Best regards,"
        assert cover.opening.startswith("I am excited")
        assert len(cover.body_paragraphs) == 2
        assert cover.motivation.startswith("Acme's fintech")
        assert "Best regards" not in cover.body

    def test_language_matches_jd(self) -> None:
        response = '{"opening": "Ich freue mich.", "body_paragraphs": [], "motivation": "Weil", "closing": "Tschüss."}'
        agent, _ = self._agent(response)
        parsed_jd = ParsedJD(language="de", contact_name="Dr. Schmidt")
        cover = agent.generate(_resolved_content(), parsed_jd)
        assert cover.language == "de"
        assert cover.salutation == "Sehr geehrte:r Dr. Schmidt,"
        assert cover.sign_off == "Mit freundlichen Grüßen,"

    def test_em_dash_normalised(self) -> None:
        response = '{"opening": "Ready to go \u2014 now.", "body_paragraphs": [], "motivation": "", "closing": ""}'
        agent, _ = self._agent(response)
        cover = agent.generate(_resolved_content(), ParsedJD())
        assert "\u2014" not in cover.body
        assert cover.body == "Ready to go, now."

    def test_plain_prose_fallback(self) -> None:
        response = "Dear Hiring Team,\n\nI am a great fit for this role.\n\nPlease contact me."
        agent, _ = self._agent(response)
        cover = agent.generate(_resolved_content(), ParsedJD())
        assert "I am a great fit" in cover.body
        assert cover.opening.startswith("Dear Hiring Team")

    def test_empty_response_raises(self) -> None:
        agent, _ = self._agent("")
        with pytest.raises(SelectionError):
            agent.generate(_resolved_content(), ParsedJD())

    def test_malformed_json_falls_back_to_prose(self) -> None:
        agent, _ = self._agent("this is not json at all")
        cover = agent.generate(_resolved_content(), ParsedJD())
        assert "this is not json at all" in cover.body

    def test_retry_on_parse_failure_then_succeeds(self) -> None:
        llm = MagicMock()
        # First call: malformed JSON → retry
        # Second call: valid JSON → success
        # Additional calls: grounding validation entity extraction (returns empty)
        llm.complete.side_effect = [
            '{"opening": "oops", "body_paragraphs": 5, "motivation": "", "closing": ""}',
            '{"opening": "ok", "body_paragraphs": [], "motivation": "", "closing": ""}',
            "[]",  # entity extraction for grounding validation
        ]
        agent = CoverLetterAgent(llm=llm)
        cover = agent.generate(_resolved_content(), ParsedJD())
        assert cover.opening == "ok"
        # At least 2 calls for the LLM generation + grounding calls
        assert llm.complete.call_count >= 2


class TestCoverLetterRenderer:
    def test_render_template_standalone(self, tmp_path: Path) -> None:
        renderer = CoverLetterRenderer(templates_dir=Path("templates"))
        content = CoverLetterContent(
            body="I am a great fit.\n\nI will deliver value.",
            language="en",
            salutation="Dear Hiring Team,",
            sign_off="Best regards,",
            author_name="Ada Lovelace",
        )
        typ_source = renderer._render_template(content)
        assert '#set page(paper: "a4"' in typ_source
        assert "Dear Hiring Team," in typ_source
        assert "I am a great fit." in typ_source
        assert "Best regards," in typ_source
        assert "Ada Lovelace" in typ_source

    def test_missing_template_raises(self, tmp_path: Path) -> None:
        renderer = CoverLetterRenderer(templates_dir=tmp_path)
        content = CoverLetterContent(body="hello")
        with pytest.raises(TemplateNotFoundError):
            renderer._render_template(content)

    def test_manifest_defaults_when_missing(self, tmp_path: Path) -> None:
        renderer = CoverLetterRenderer(templates_dir=tmp_path)
        assert renderer.page_limit == 1

    def test_manifest_loads_from_template_dir(self) -> None:
        renderer = CoverLetterRenderer(templates_dir=Path("templates"))
        assert renderer.manifest.name == "cover_letter"
        assert renderer.page_limit == 1

    def test_render_missing_paragraph_still_renders(self, tmp_path: Path) -> None:
        renderer = CoverLetterRenderer(templates_dir=Path("templates"))
        content = CoverLetterContent(
            body="Single line.",
            salutation="Dear Hiring Team,",
            sign_off="Best regards,",
        )
        typ_source = renderer._render_template(content)
        assert "Single line." in typ_source
