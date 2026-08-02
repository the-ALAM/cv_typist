"""Template manifest — schema + TOML loading for registered CV templates.

Dependency rule: stdlib (tomllib, dataclasses) only. No imports from acte.*.

A registered template is a directory under ``templates/<name>/`` containing a
``manifest.toml`` plus a source file. The manifest records how to compile it,
where fonts live, page-limit guidance, style rules, and known pitfalls so the
verification loop can run targeted checks against the rendered PDF.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .exceptions import TemplateManifestError

DEFAULT_COMPILE_CMD = "typst compile {file}"


def _esc(value: str) -> str:
    """Escape a value for inclusion in a double-quoted TOML basic string."""
    return value.replace("\\", "\\\\").replace('"', '\\"')


@dataclass
class TemplateManifest:
    """Declarative description of a registered CV template.

    Attributes:
        name: registry name (must match the templates/<name>/ directory).
        source_ext: template source extension, e.g. ``.typ`` or ``.tex``.
        source_file: optional explicit source file, relative to the template
            dir (e.g. ``"cv.typ"`` for a multi-file template). When set, the
            registry resolves the source path from this instead of globbing.
        compile_cmd: shell command used to compile the source into a PDF. Must
            contain the ``{file}`` placeholder (absolute source path); run from
            the template/scratch dir. No LaTeX-specific logic lives in core —
            a LaTeX template is just ``compile_cmd='lualatex {file}'`` with
            ``source_ext='.tex'``.
        fonts_dir: optional path (relative to the template dir) of font assets.
        style_rules: mapping of rule name -> spec. A spec may be prefixed with
            ``required:`` / ``absent:`` / ``regex:`` for machine checks, or a
            bare advisory description that only surfaces in verification.
        page_limit: recommended maximum page count (default 1).
        known_pitfalls: phrases that must NOT appear in the rendered text
            (e.g. 'bullet font must match body font', 'orphaned entry titles
            need a hanging indent').
        section_headings: overrides for the reading-order heading mapping.
            Maps content section keys (summary/skills/experience/projects/
            education) to the heading text the template actually renders.
    """

    name: str
    source_ext: str = ".typ"
    source_file: str | None = None
    compile_cmd: str = DEFAULT_COMPILE_CMD
    fonts_dir: str | None = None
    style_rules: dict[str, str] = field(default_factory=dict)
    page_limit: int = 1
    known_pitfalls: list[str] = field(default_factory=list)
    section_headings: dict[str, str] = field(default_factory=dict)

    def validate(self) -> None:
        """Raise TemplateManifestError when the manifest is semantically invalid."""
        if not self.name or not self.name.strip():
            raise TemplateManifestError("TemplateManifest.name must not be empty")
        if not self.source_ext.startswith(".") or len(self.source_ext) < 2:
            raise TemplateManifestError(
                f"TemplateManifest.source_ext must start with '.', got {self.source_ext!r}"
            )
        if self.source_file and self.source_file.strip() and (
            Path(self.source_file).is_absolute() or ".." in Path(self.source_file).parts
        ):
            raise TemplateManifestError(
                f"TemplateManifest.source_file must be a relative path, got {self.source_file!r}"
            )
        if "{file}" not in self.compile_cmd:
            raise TemplateManifestError(
                f"compile_cmd must contain the '{{file}}' placeholder, got {self.compile_cmd!r}"
            )
        if self.page_limit < 1:
            raise TemplateManifestError(
                f"TemplateManifest.page_limit must be >= 1, got {self.page_limit}"
            )

    def to_verifier_dict(self) -> dict:
        """Return the subset consumed by :func:`src.infra.verifier.verify_pdf_output`."""
        verifier_dict = {
            "style_rules": dict(self.style_rules),
            "known_pitfalls": list(self.known_pitfalls),
        }
        if self.section_headings:
            verifier_dict["section_headings"] = dict(self.section_headings)
        return verifier_dict

    @classmethod
    def from_toml(cls, data: dict, default_name: str) -> TemplateManifest:
        """Build a manifest from parsed TOML dict (unknown keys ignored)."""
        manifest = cls(
            name=str(data.get("name") or default_name),
            source_ext=str(data.get("source_ext", ".typ")),
            source_file=data.get("source_file"),
            compile_cmd=str(data.get("compile_cmd", DEFAULT_COMPILE_CMD)),
            fonts_dir=data.get("fonts_dir"),
            style_rules=dict(data.get("style_rules") or {}),
            page_limit=int(data.get("page_limit", 1)),
            known_pitfalls=list(data.get("known_pitfalls") or []),
            section_headings=dict(data.get("section_headings") or {}),
        )
        manifest.validate()
        return manifest

    def to_toml(self) -> str:
        """Serialize back to a manifest.toml string."""
        lines = [
            f'name = "{_esc(self.name)}"',
            f'source_ext = "{_esc(self.source_ext)}"',
        ]
        if self.source_file:
            lines.append(f'source_file = "{_esc(self.source_file)}"')
        lines.append(f'compile_cmd = "{_esc(self.compile_cmd)}"')
        if self.fonts_dir:
            lines.append(f'fonts_dir = "{_esc(self.fonts_dir)}"')
        lines.append(f"page_limit = {self.page_limit}")
        lines.append(
            "known_pitfalls = ["
            + ", ".join(f'"{_esc(p)}"' for p in self.known_pitfalls)
            + "]"
        )
        if self.style_rules:
            lines.append("[style_rules]")
            lines.extend(
                f'"{_esc(key)}" = "{_esc(value)}"'
                for key, value in self.style_rules.items()
            )
        if self.section_headings:
            lines.append("[section_headings]")
            lines.extend(
                f'"{_esc(key)}" = "{_esc(value)}"'
                for key, value in self.section_headings.items()
            )
        return "\n".join(lines) + "\n"


def load_template_manifest(path: Path) -> TemplateManifest:
    """Parse a manifest.toml file into a validated TemplateManifest.

    Raises:
        TemplateManifestError: file missing, TOML malformed, or schema invalid.
    """
    if not Path(path).is_file():
        raise TemplateManifestError(f"Template manifest not found: {path}")
    try:
        with open(path, "rb") as fh:
            data = tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise TemplateManifestError(f"Failed to parse template manifest {path}: {exc}") from exc
    return TemplateManifest.from_toml(data, default_name=Path(path).parent.name)
