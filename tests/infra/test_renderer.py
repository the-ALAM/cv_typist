"""Tests for Renderer — requires Typst binary and Jinja2 installed.

Mark: @pytest.mark.integration — skipped in CI without Typst.
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from pypdf import PdfReader

from src.domain.models import (
    EducationItem,
    ExperienceItem,
    LayoutParams,
    PersonalInfo,
    ProjectItem,
    ResolvedContent,
)
from src.infra.renderer import Renderer, _typst_escape


class TestTypstEscapeFilter:
    """Unit tests for the `te` filter — no I/O, no Typst binary needed."""

    def test_escapes_hash(self) -> None:
        assert "\\#" in _typst_escape("hello #world")

    def test_escapes_backslash(self) -> None:
        assert "\\\\" in _typst_escape("path\\to")

    def test_escapes_quote(self) -> None:
        assert '\\"' in _typst_escape('say "hello"')

    def test_plain_text_unchanged(self) -> None:
        assert _typst_escape("hello world") == "hello world"

    def test_empty_string(self) -> None:
        assert _typst_escape("") == ""

    def test_does_not_escape_dash(self) -> None:
        assert _typst_escape("2022-01 – 2024-03") == "2022-01 – 2024-03"

    def test_escapes_email_at_sign(self) -> None:
        assert "\\@" in _typst_escape("jane@example.com")


class TestRendererConstruction:
    def test_instantiates(self, tmp_path) -> None:
        renderer = Renderer(templates_dir=tmp_path)
        assert renderer is not None

    def test_default_template_render_covers_all_sections_and_escapes_strings(self) -> None:
        content = ResolvedContent(
            personal=PersonalInfo(
                name='Jane "Q" # Doe',
                location="Berlin #1",
                email="jane@example.com",
                phone="+49 123",
                linkedin="linkedin.example/jane",
                github="github.example/jane",
                portfolio="example.com/jane",
            ),
            summary='Built a "safe" #system',
            skills={"Languages": ["C#", "Rust"]},
            experiences=[
                ExperienceItem(
                    id="exp-1",
                    role="Engineer #1",
                    company='Acme "Labs"',
                    date="2024 - Present",
                    bullets=['Reduced cost by 30\\% using "safe" #APIs'],
                    priority=1.0,
                )
            ],
            projects=[
                ProjectItem(
                    name='Project "One"',
                    date="2023",
                    bullets=['Built a \\safe # prototype'],
                    tech_used='Python, "C#"',
                    url="example.com/project",
                )
            ],
            education=[
                EducationItem(
                    institution='University "A"',
                    location="Berlin",
                    degree='B.Sc. "Computer Science"',
                    date="2020",
                )
            ],
            section_order=["summary", "skills", "experience", "projects", "education"],
        )
        renderer = Renderer(templates_dir=Path("templates"))
        typ_source = renderer._render_template(content, LayoutParams())

        assert "@preview/" not in typ_source
        assert "#section([Summary])" in typ_source
        assert "#section([Technical Skills])" in typ_source
        assert "#section([Experience])" in typ_source
        assert "#section([Projects])" in typ_source
        assert "#section([Education])" in typ_source
        assert '\\"' in typ_source
        assert "\\#" in typ_source
        assert "\\\\" in typ_source


@pytest.mark.integration
class TestRendererRender:
    def test_render_produces_pdf(self, sample_resolved, tmp_path) -> None:
        renderer = Renderer(templates_dir=Path("templates"))
        pdf_bytes, page_count = renderer.render(sample_resolved, LayoutParams(), tmp_path)
        assert len(pdf_bytes) > 0
        assert page_count >= 1

    def test_render_all_sections_with_special_chars(self, tmp_path) -> None:
        content = ResolvedContent(
            personal=PersonalInfo(name='Jane "Q" # Doe', email="jane@example.com"),
            summary='Built a "safe" #system',
            skills={"Languages": ["C#", "Rust"]},
            experiences=[
                ExperienceItem(
                    id="exp-1",
                    role="Engineer #1",
                    company='Acme "Labs"',
                    date="2024 - Present",
                    bullets=['Reduced cost using "safe" #APIs'],
                    priority=1.0,
                )
            ],
            projects=[
                ProjectItem(
                    name='Project "One"',
                    date="2023",
                    bullets=["Built a prototype"],
                    tech_used='Python, "C#"',
                    url="example.com/project",
                )
            ],
            education=[
                EducationItem(
                    institution='University "A"',
                    location="Berlin",
                    degree='B.Sc. "Computer Science"',
                    date="2020",
                )
            ],
            section_order=["summary", "skills", "experience", "projects", "education"],
        )
        renderer = Renderer(templates_dir=Path("templates"))
        pdf_bytes, page_count = renderer.render(content, LayoutParams(), tmp_path)

        reader = PdfReader(io.BytesIO(pdf_bytes))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        assert page_count == len(reader.pages)
        assert "Jane" in text
        assert "Summary" in text
        assert "Technical Skills" in text
        assert "Experience" in text
        assert "Projects" in text
        assert "Education" in text
        assert "Engineer #1" in text

    def test_render_template_standalone(self, sample_resolved) -> None:
        renderer = Renderer(templates_dir=Path("templates"))
        typ_source = renderer._render_template(sample_resolved, LayoutParams())
        assert '@preview/' not in typ_source
        assert "#section([Experience])" in typ_source
        assert "#experience_block(" in typ_source
        assert "10.5pt" in typ_source  # default font_size_pt
