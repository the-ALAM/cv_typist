"""Template registry — discover and load registered CV templates.

A registered template is a directory under ``templates/<name>/`` containing a
``manifest.toml`` plus a source file. This module:

  * discovers registered templates
  * loads/validates their manifest via :func:`load_template_manifest`
  * helps redact personal data into ``[PLACEHOLDER]`` tokens so templates are
    safe to commit/share, and substitutes real values at render time
  * runs a template's compile command (``{file}`` placeholder substituted)
    from the template/scratch dir and returns the produced PDF

Dependency rule: domain/ + stdlib only.
"""

from __future__ import annotations

import logging
import re
import shlex
import subprocess
from collections.abc import Mapping
from pathlib import Path

from ..domain.exceptions import TemplateCompileError, TemplateManifestError
from ..domain.template import TemplateManifest, load_template_manifest

logger = logging.getLogger(__name__)

MANIFEST_FILENAME = "manifest.toml"
COMPILE_TIMEOUT_S = 120.0

# Default compile commands by source extension. LaTeX is just another
# (compile_cmd, source_ext) pair — no LaTeX-specific logic lives in core.
DEFAULT_COMPILE_CMDS: dict[str, str] = {
    ".typ": "typst compile {file}",
    ".tex": "lualatex {file}",
}

# Safe dummy values used during the mandatory test compile so a template with
# [PLACEHOLDER] tokens still produces a valid PDF before it is registered.
DUMMY_PLACEHOLDER_VALUES: dict[str, str] = {
    "NAME": "Jane Doe",
    "EMAIL": "jane.doe@example.com",
    "PHONE": "+1 555 0100",
    "LOCATION": "Berlin, Germany",
    "LINKEDIN": "linkedin.com/in/jane-doe",
    "GITHUB": "github.com/jane-doe",
    "ROLE": "Software Engineer",
    "SUMMARY": "Experienced software engineer.",
}

_PLACEHOLDER_RE = re.compile(r"\[([A-Z][A-Z0-9_]*)\]")


def find_placeholders(source: str) -> list[str]:
    """Return sorted unique ``[NAME]`` placeholder tokens found in *source*."""
    return sorted({m for m in _PLACEHOLDER_RE.findall(source)})


def redact_personal_data(source: str, mapping: Mapping[str, str]) -> str:
    """Replace personal-data *values* with ``[PLACEHOLDER]`` tokens.

    ``mapping`` maps a concrete personal-data value (e.g. ``"Jane Doe"``) to
    the placeholder name it should become (e.g. ``"NAME"``). Any occurrence of
    the value in *source* is replaced with ``[NAME]`` so the template is safe
    to commit/share. Longer values are replaced first to avoid partial
    matches shadowing longer ones.
    """
    result = source
    for value in sorted(mapping, key=len, reverse=True):
        placeholder = mapping[value]
        token = f"[{placeholder.strip('[]')}]"
        if value:
            result = result.replace(value, token)
    return result


def substitute_placeholders(source: str, values: Mapping[str, str]) -> str:
    """Replace ``[NAME]`` tokens in *source* with concrete *values*.

    ``values`` maps a placeholder name (e.g. ``"NAME"``) to its replacement.
    Tokens with no provided value are left untouched.
    """
    result = source
    for placeholder, value in values.items():
        result = result.replace(f"[{placeholder.strip('[]')}]", value)
    return result


def dummy_placeholder_values(source: str) -> dict[str, str]:
    """Build a placeholder->value map with safe dummy values for *source*."""
    return {
        name: DUMMY_PLACEHOLDER_VALUES.get(name, f"[{name}]") for name in find_placeholders(source)
    }


def run_compile(
    compile_cmd: str,
    source_path: Path,
    workdir: Path,
    *,
    timeout: float = COMPILE_TIMEOUT_S,
) -> Path:
    """Run *compile_cmd* with ``{file}`` replaced by *source_path*.

    Executes in *workdir* (the template/scratch dir) so relative asset/font
    references resolve. Returns the path of the produced PDF.

    Runs built-in ``typst compile {file}`` commands through the bundled
    Python ``typst`` binding so offline generation never depends on an
    external Typst binary. Other commands run as subprocesses.

    Raises:
        TemplateManifestError: compile_cmd lacks the ``{file}`` placeholder.
        TemplateCompileError: the command fails or produces no PDF.
    """
    if "{file}" not in compile_cmd:
        raise TemplateManifestError(
            f"compile_cmd must contain the '{{file}}' placeholder, got {compile_cmd!r}"
        )
    if compile_cmd.strip() == "typst compile {file}":
        return _run_typst_binding(source_path, workdir, timeout=timeout)
    command = compile_cmd.format(file=str(source_path))
    try:
        proc = subprocess.run(
            shlex.split(command),
            cwd=str(workdir),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise TemplateCompileError(f"Compile command failed to start: {exc}") from exc
    if proc.returncode != 0:
        stderr = proc.stderr.strip() or proc.stdout.strip()
        raise TemplateCompileError(
            f"Compile command exited {proc.returncode}: {stderr or '(no output)'}"
        )
    pdfs = sorted(workdir.glob("*.pdf"), key=lambda p: p.stat().st_mtime)
    if not pdfs:
        raise TemplateCompileError("Compile command succeeded but produced no PDF")
    return pdfs[-1]


def _run_typst_binding(source_path: Path, workdir: Path, *, timeout: float) -> Path:
    """Compile *source_path* with the bundled Typst binding into *workdir*."""
    import typst

    output_path = workdir / f"{source_path.stem}.pdf"
    try:
        typst.compile(str(source_path), output=str(output_path))
    except Exception as exc:
        raise TemplateCompileError(f"Compile command failed to start: {exc}") from exc
    if not output_path.is_file():
        raise TemplateCompileError("Compile command succeeded but produced no PDF")
    return output_path


class TemplateRegistry:
    """Discovers and loads registered templates from a templates directory.

    Example::

        registry = TemplateRegistry(Path("templates"))
        for name in registry.discover():
            manifest = registry.load(name)
    """

    def __init__(self, templates_dir: Path | str) -> None:
        self._templates_dir = Path(templates_dir)

    @property
    def templates_dir(self) -> Path:
        return self._templates_dir

    def discover(self) -> list[str]:
        """Return sorted names of directories containing a manifest.toml."""
        if not self._templates_dir.is_dir():
            return []
        names: list[str] = []
        for child in sorted(self._templates_dir.iterdir()):
            if child.is_dir() and (child / MANIFEST_FILENAME).is_file():
                names.append(child.name)
        return names

    def load(self, name: str) -> TemplateManifest:
        """Load and validate the manifest for a registered template.

        Raises:
            TemplateManifestError: template not found or manifest invalid.
        """
        manifest_path = self._templates_dir / name / MANIFEST_FILENAME
        return load_template_manifest(manifest_path)

    def source_path(self, name: str) -> Path:
        """Return the manifest's source file for a registered template.

        Honors the manifest's explicit ``source_file`` (relative to the
        template dir) so multi-file templates resolve their main CV instead of
        the alphabetically-first match. Falls back to globbing for the first
        file matching the manifest's source_ext.

        Raises:
            TemplateManifestError: template missing or no source file found.
        """
        manifest = self.load(name)
        if manifest.source_file:
            candidate = self._templates_dir / name / manifest.source_file
            if candidate.is_file():
                return candidate
            raise TemplateManifestError(
                f"Template {name!r} source_file {manifest.source_file!r} not found"
            )
        matches = sorted(self._templates_dir.glob(f"{name}/*{manifest.source_ext}"))
        if not matches:
            raise TemplateManifestError(
                f"Template {name!r} has no source file with extension {manifest.source_ext!r}"
            )
        return matches[0]

    def active(self, name: str | None) -> TemplateManifest | None:
        """Load the named template, or None when *name* is empty/missing.

        Raises TemplateManifestError when a named template is unknown or
        unusable. Named templates must never silently fall back to defaults.
        """
        if not name:
            return None
        return self.load(name)
