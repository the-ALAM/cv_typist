"""Tests for Renderer — requires Typst binary and Jinja2 installed.

Mark: @pytest.mark.integration — skipped in CI without Typst.
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from pypdf import PdfReader

from src.domain.exceptions import RenderError
from src.domain.models import (
    EducationItem,
    ExperienceItem,
    LayoutParams,
    PersonalInfo,
    ProjectItem,
    ResolvedContent,
)
from src.domain.template import TemplateManifest
from src.infra.renderer import Renderer, _typst_escape


class TestTypstEscapeFilter:
    """Unit tests for the `te` filter — no I/O, no Typst binary needed."""

    def test_escapes_hash(self) -> None:
        escaped = _typst_escape("hello #world")
        assert escaped == "hello \\u{23}world"
        assert "#" not in escaped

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
        escaped = _typst_escape("jane@example.com")
        assert escaped == "jane\\u{40}example.com"
        assert "@" not in escaped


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
        assert "\\u{23}" in typ_source
        assert "\\u{40}" in typ_source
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
        assert 'Jane "Q" # Doe' in text
        assert "Summary" in text
        assert 'Built a "safe" #system' in text
        assert "Technical Skills" in text
        assert "C#" in text
        assert "Experience" in text
        assert "Engineer #1" in text
        assert 'Acme "Labs"' in text
        assert "Projects" in text
        assert 'Project "One"' in text
        assert "Education" in text
        assert "University" in text
        assert "\\#" not in text
        assert "\\u{23}" not in text
        assert "\u201c" not in text and "\u201d" not in text

    def test_render_template_standalone(self, sample_resolved) -> None:
        renderer = Renderer(templates_dir=Path("templates"))
        typ_source = renderer._render_template(sample_resolved, LayoutParams())
        assert '@preview/' not in typ_source
        assert "#section([Experience])" in typ_source
        assert "#experience_block(" in typ_source
        assert "10.5pt" in typ_source  # default font_size_pt

    def test_manifest_missing_package_reports_clearly_without_fallback(
        self, sample_resolved, tmp_path
    ) -> None:
        templates = tmp_path / "templates"
        templates.mkdir()
        (templates / "resume.typ.j2").write_text(
            '#import "@preview/missing-package:0.1.0": *\n= Hello\n', encoding="utf-8"
        )
        (tmp_path / "fail_compile.py").write_text(
            "import sys\n"
            "sys.stderr.write('error: package not found: @preview/missing-package:0.1.0\\n')\n"
            "sys.exit(1)\n",
            encoding="utf-8",
        )
        manifest = TemplateManifest(
            name="needs-external-package",
            compile_cmd=f"python3 {tmp_path / 'fail_compile.py'} {{file}}",
        )
        renderer = Renderer(templates_dir=templates, manifest=manifest)
        with pytest.raises(RenderError) as excinfo:
            renderer.render(sample_resolved, LayoutParams(), tmp_path)
        message = str(excinfo.value)
        assert "Template compile failed" in message
        assert "package not found: @preview/missing-package:0.1.0" in message
