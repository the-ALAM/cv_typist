"""Renderer — implements RendererPort using Jinja2 + Typst.

Every string injected into .typ templates MUST pass through the `| te` filter
(Typst escape) defined here to prevent injection and encoding bugs.

Dependency rule: domain/ + application/ports + jinja2 + typst + pypdf.
"""

from __future__ import annotations

import io
import logging
from pathlib import Path

import typst
from jinja2 import Environment, FileSystemLoader, StrictUndefined, TemplateNotFound
from pypdf import PdfReader

from ..domain.exceptions import RenderError, TemplateNotFoundError
from ..domain.models import LayoutParams, ResolvedContent
from ..domain.template import TemplateManifest
from ..domain.verification import VerificationResult
from .telemetry import log_event, log_file_loaded
from .template_registry import run_compile
from .verifier import verify_pdf_output

logger = logging.getLogger(__name__)

# Typst string-literal escapes.  `#` and `@` need no escaping inside a
# string literal, but `\#` is not a valid Typst string escape and would
# render a literal backslash.  Unicode escapes are valid in both string
# literals and markup text, so they stay safe even if a template ever
# interpolates a value outside quotes.
_TYPST_ESCAPE: dict[str, str] = {
    "\\": "\\\\",
    '"': '\\"',
    "#": "\\u{23}",
    "@": "\\u{40}",
}


def _typst_escape(value: str) -> str:
    """Jinja2 `te` filter: escape a string for safe inclusion in a Typst double-quoted string literal."""
    for char, replacement in _TYPST_ESCAPE.items():
        value = value.replace(char, replacement)
    return value


class TypstCompilationError(RenderError):
    """Wraps typst stderr output on compilation failure."""


class TypstMonotoneViolation(RenderError):
    """Raised when binary search detects non-monotone page-count behavior."""


class Renderer:
    """Renders ResolvedContent to PDF bytes via Jinja2 + Typst.

    All LayoutParams are passed as template variables, so Python fully controls
    the physical dimensions — no magic numbers live inside .typ files.
    """

    def __init__(
        self,
        templates_dir: Path,
        template_name: str = "resume.typ.j2",
        manifest: TemplateManifest | None = None,
    ) -> None:
        self._template_name = template_name
        self._templates_dir = templates_dir
        self._manifest = manifest
        self._template_logged = False
        self._env = Environment(
            loader=FileSystemLoader(str(templates_dir)),
            undefined=StrictUndefined,
            autoescape=False,
        )
        self._env.filters["te"] = _typst_escape

    def render(
        self,
        content: ResolvedContent,
        layout: LayoutParams,
        tmp_dir: Path,
    ) -> tuple[bytes, int]:
        """Render content with layout. Returns (pdf_bytes, page_count).

        When a registered template manifest is configured, its compile command
        overrides the default (typst binding) compilation.

        Raises:
            TemplateNotFoundError: template file cannot be found.
            RenderError: Jinja2 or template compilation fails.
        """
        typ_source = self._render_template(content, layout)
        if self._manifest is not None:
            pdf_bytes = self._compile_via_manifest(typ_source, tmp_dir)
            compiler = f"manifest:{self._manifest.compile_cmd}"
        else:
            pdf_bytes = self._compile_typst(typ_source, tmp_dir)
            compiler = "typst-binding"
        page_count = self._count_pages(pdf_bytes)
        log_event(
            logger,
            logging.INFO,
            "render_completed",
            "Resume PDF rendered",
            template=self._template_name,
            compiler=compiler,
            pages=page_count,
            pdf_bytes=len(pdf_bytes),
            source_chars=len(typ_source),
        )
        return pdf_bytes, page_count

    def _render_template(self, content: ResolvedContent, layout: LayoutParams) -> str:
        """Returns the rendered .typ string. Independently testable without Typst."""
        try:
            template = self._env.get_template(self._template_name)
        except TemplateNotFound as exc:
            raise TemplateNotFoundError(
                f"Template {self._template_name!r} not found in {self._templates_dir}"
            ) from exc
        if not self._template_logged:
            template_path = Path(
                getattr(template, "filename", None)
                or (Path(self._templates_dir) / self._template_name)
            )
            log_file_loaded(
                logger,
                "template",
                template_path,
                template_name=self._template_name,
            )
            self._template_logged = True
        try:
            personal = content.personal.model_dump() if content.personal is not None else None
            projects = (
                [proj.model_dump() for proj in content.projects]
                if content.projects is not None
                else None
            )
            education = (
                [edu.model_dump() for edu in content.education]
                if content.education is not None
                else None
            )
            return template.render(
                layout=layout,
                experiences=content.experiences,
                personal=personal,
                skills=content.skills,
                projects=projects,
                education=education,
                summary=content.summary,
                section_order=content.section_order,
            )
        except Exception as exc:
            raise RenderError(f"Jinja2 rendering failed: {exc}") from exc

    def _compile_typst(self, typ_source: str, tmp_dir: Path) -> bytes:
        """Writes .typ to disk, calls typst.compile(), returns PDF bytes."""
        typ_path = tmp_dir / "resume.typ"
        typ_path.write_text(typ_source, encoding="utf-8")
        try:
            pdf_bytes = typst.compile(str(typ_path))
        except Exception as exc:
            raise TypstCompilationError(f"Typst compilation failed: {exc}") from exc
        return pdf_bytes

    def _compile_via_manifest(self, source: str, tmp_dir: Path) -> bytes:
        """Compile rendered source using the active template's compile_cmd.

        The source is written to tmp_dir with the manifest's source_ext, then
        compiled from that (scratch) dir so relative asset/font references
        resolve. The manifest's compile_cmd overrides the default typst path.
        """
        assert self._manifest is not None
        source_path = tmp_dir / f"resume{self._manifest.source_ext}"
        source_path.write_text(source, encoding="utf-8")
        try:
            pdf_path = run_compile(self._manifest.compile_cmd, source_path, tmp_dir)
        except Exception as exc:
            raise RenderError(f"Template compile failed: {exc}") from exc
        return pdf_path.read_bytes()

    def _count_pages(self, pdf_bytes: bytes) -> int:
        """Uses pypdf to count pages from PDF bytes."""
        reader = PdfReader(io.BytesIO(pdf_bytes))
        return len(reader.pages)

    def verify(
        self,
        pdf_bytes: bytes,
        expected_pages: int,
        jd_keywords: list[str] | list[tuple[str, float]] | None = None,
        template_manifest: dict | None = None,
        *,
        contact=None,
        section_order: list[str] | None = None,
        candidate_skills: list[str] | None = None,
        synonym_map: dict[str, list[str]] | None = None,
    ) -> VerificationResult:
        """Convenience wrapper around :func:`verify_pdf_output`.

        When the renderer has an active template manifest and no explicit
        template_manifest is passed, the manifest's style_rules and
        known_pitfalls are fed to verification automatically.
        """
        if template_manifest is None and self._manifest is not None:
            template_manifest = self._manifest.to_verifier_dict()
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
