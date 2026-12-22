"""Unit tests for the template registry + manifest (no Typst required).

Compile-command tests use a fake command (e.g. ``cp {file} out.pdf``) so the
test suite does not depend on a Typst/LaTeX binary.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from src.domain.exceptions import TemplateCompileError, TemplateManifestError
from src.domain.template import TemplateManifest, load_template_manifest
from src.infra.template_registry import (
    DEFAULT_COMPILE_CMDS,
    TemplateRegistry,
    dummy_placeholder_values,
    find_placeholders,
    redact_personal_data,
    run_compile,
    substitute_placeholders,
)

MANIFEST_TOML = """\
name = "ats"
source_ext = ".typ"
compile_cmd = "typst compile {file}"
fonts_dir = "assets/fonts"
page_limit = 1

known_pitfalls = [
    "orphaned entry titles need a hanging indent",
    "links must be visible",
]

[style_rules]
"bullet font must match body font" = "required: Typst"
"""


class TestTemplateManifest:
    def test_load_valid_manifest(self, tmp_path: Path) -> None:
        manifest_path = tmp_path / "manifest.toml"
        manifest_path.write_text(MANIFEST_TOML, encoding="utf-8")
        manifest = load_template_manifest(manifest_path)

        assert manifest.name == "ats"
        assert manifest.source_ext == ".typ"
        assert manifest.compile_cmd == "typst compile {file}"
        assert manifest.fonts_dir == "assets/fonts"
        assert manifest.page_limit == 1
        assert "bullet font must match body font" in manifest.style_rules
        assert len(manifest.known_pitfalls) == 2

    def test_load_uses_dir_name_when_name_missing(self, tmp_path: Path) -> None:
        template_dir = tmp_path / "my-template"
        template_dir.mkdir()
        (template_dir / "manifest.toml").write_text(
            'compile_cmd = "typst compile {file}"\n', encoding="utf-8"
        )
        manifest = load_template_manifest(template_dir / "manifest.toml")
        assert manifest.name == "my-template"

    def test_load_missing_file_raises(self, tmp_path: Path) -> None:
        with pytest.raises(TemplateManifestError):
            load_template_manifest(tmp_path / "nope.toml")

    def test_load_malformed_toml_raises(self, tmp_path: Path) -> None:
        bad = tmp_path / "manifest.toml"
        bad.write_text("name = [unclosed\n", encoding="utf-8")
        with pytest.raises(TemplateManifestError):
            load_template_manifest(bad)

    def test_validate_rejects_empty_name(self) -> None:
        with pytest.raises(TemplateManifestError):
            TemplateManifest(name="  ").validate()

    def test_validate_rejects_bad_source_ext(self) -> None:
        with pytest.raises(TemplateManifestError):
            TemplateManifest(name="t", source_ext="typ").validate()

    def test_validate_rejects_compile_cmd_without_file_placeholder(self) -> None:
        with pytest.raises(TemplateManifestError):
            TemplateManifest(name="t", compile_cmd="typst compile").validate()

    def test_validate_rejects_page_limit_zero(self) -> None:
        with pytest.raises(TemplateManifestError):
            TemplateManifest(name="t", page_limit=0).validate()

    def test_defaults(self) -> None:
        manifest = TemplateManifest(name="t")
        manifest.validate()
        assert manifest.source_ext == ".typ"
        assert manifest.compile_cmd == DEFAULT_COMPILE_CMDS[".typ"]
        assert manifest.fonts_dir is None
        assert manifest.style_rules == {}
        assert manifest.known_pitfalls == []
        assert manifest.page_limit == 1

    def test_to_toml_round_trip(self, tmp_path: Path) -> None:
        manifest = TemplateManifest(
            name="t",
            source_ext=".tex",
            compile_cmd="lualatex {file}",
            style_rules={"required: footer": "required: contact"},
            known_pitfalls=["orphaned titles"],
        )
        manifest_path = tmp_path / "manifest.toml"
        manifest_path.write_text(manifest.to_toml(), encoding="utf-8")
        loaded = load_template_manifest(manifest_path)
        assert loaded == manifest

    def test_to_verifier_dict(self) -> None:
        manifest = TemplateManifest(
            name="t",
            style_rules={"a": "required: x"},
            known_pitfalls=["p1"],
        )
        verifier_dict = manifest.to_verifier_dict()
        assert verifier_dict["style_rules"] == {"a": "required: x"}
        assert verifier_dict["known_pitfalls"] == ["p1"]

    def test_source_file_round_trip(self, tmp_path: Path) -> None:
        manifest = TemplateManifest(name="t", source_file="cv.typ")
        manifest_path = tmp_path / "manifest.toml"
        manifest_path.write_text(manifest.to_toml(), encoding="utf-8")
        assert load_template_manifest(manifest_path).source_file == "cv.typ"

    def test_section_headings_round_trip(self, tmp_path: Path) -> None:
        manifest = TemplateManifest(
            name="t",
            section_headings={"experience": "Work Experience", "skills": "Skills"},
        )
        manifest_path = tmp_path / "manifest.toml"
        manifest_path.write_text(manifest.to_toml(), encoding="utf-8")
        loaded = load_template_manifest(manifest_path)
        assert loaded.section_headings == {
            "experience": "Work Experience",
            "skills": "Skills",
        }

    def test_to_verifier_dict_includes_section_headings(self) -> None:
        manifest = TemplateManifest(
            name="t",
            style_rules={"a": "absent: x"},
            known_pitfalls=["p1"],
            section_headings={"experience": "Work Experience"},
        )
        verifier_dict = manifest.to_verifier_dict()
        assert verifier_dict["style_rules"] == {"a": "absent: x"}
        assert verifier_dict["known_pitfalls"] == ["p1"]
        assert verifier_dict["section_headings"] == {"experience": "Work Experience"}

    def test_to_verifier_dict_omits_empty_section_headings(self) -> None:
        assert "section_headings" not in TemplateManifest(name="t").to_verifier_dict()

    def test_validate_rejects_absolute_source_file(self) -> None:
        with pytest.raises(TemplateManifestError):
            TemplateManifest(name="t", source_file="/etc/passwd").validate()

    def test_validate_rejects_parent_traversal(self) -> None:
        with pytest.raises(TemplateManifestError):
            TemplateManifest(name="t", source_file="../escape.typ").validate()


class TestTemplateRegistry:
    def _write_template(self, root: Path, name: str, source_ext: str = ".typ") -> Path:
        template_dir = root / name
        template_dir.mkdir(parents=True, exist_ok=True)
        (template_dir / "manifest.toml").write_text(
            f'name = "{name}"\nsource_ext = "{source_ext}"\ncompile_cmd = "typst compile {{file}}"\n',
            encoding="utf-8",
        )
        (template_dir / f"main{source_ext}").write_text("= Hello", encoding="utf-8")
        return template_dir

    def test_discover_returns_only_manifest_dirs(self, tmp_path: Path) -> None:
        self._write_template(tmp_path, "ats")
        self._write_template(tmp_path, "modern")
        (tmp_path / "naked").mkdir()  # no manifest.toml

        registry = TemplateRegistry(tmp_path)
        assert registry.discover() == ["ats", "modern"]

    def test_discover_empty_dir(self, tmp_path: Path) -> None:
        assert TemplateRegistry(tmp_path).discover() == []

    def test_load_returns_manifest(self, tmp_path: Path) -> None:
        self._write_template(tmp_path, "ats")
        manifest = TemplateRegistry(tmp_path).load("ats")
        assert manifest.name == "ats"

    def test_load_missing_raises(self, tmp_path: Path) -> None:
        with pytest.raises(TemplateManifestError):
            TemplateRegistry(tmp_path).load("missing")

    def test_source_path_finds_main(self, tmp_path: Path) -> None:
        self._write_template(tmp_path, "ats")
        source = TemplateRegistry(tmp_path).source_path("ats")
        assert source.name == "main.typ"
        assert source.parent.name == "ats"

    def test_source_path_honors_source_file(self, tmp_path: Path) -> None:
        template_dir = tmp_path / "multi"
        template_dir.mkdir(parents=True)
        for name in ("cover-letter.typ", "cv.typ", "resume.typ"):
            (template_dir / name).write_text("= x", encoding="utf-8")
        (template_dir / "manifest.toml").write_text(
            'name = "multi"\nsource_ext = ".typ"\nsource_file = "cv.typ"\n'
            'compile_cmd = "typst compile {file}"\n',
            encoding="utf-8",
        )
        source = TemplateRegistry(tmp_path).source_path("multi")
        assert source.name == "cv.typ"

    def test_source_path_missing_source_file_raises(self, tmp_path: Path) -> None:
        template_dir = tmp_path / "ghost"
        template_dir.mkdir(parents=True)
        (template_dir / "manifest.toml").write_text(
            'name = "ghost"\nsource_ext = ".typ"\nsource_file = "nope.typ"\n'
            'compile_cmd = "typst compile {file}"\n',
            encoding="utf-8",
        )
        with pytest.raises(TemplateManifestError):
            TemplateRegistry(tmp_path).source_path("ghost")

    def test_source_path_tex(self, tmp_path: Path) -> None:
        self._write_template(tmp_path, "latex", source_ext=".tex")
        source = TemplateRegistry(tmp_path).source_path("latex")
        assert source.name == "main.tex"

    def test_active_none_for_missing(self, tmp_path: Path) -> None:
        assert TemplateRegistry(tmp_path).active(None) is None
        with pytest.raises(TemplateManifestError, match="Template manifest not found"):
            TemplateRegistry(tmp_path).active("ghost")

    def test_active_returns_manifest(self, tmp_path: Path) -> None:
        self._write_template(tmp_path, "ats")
        manifest = TemplateRegistry(tmp_path).active("ats")
        assert manifest is not None
        assert manifest.name == "ats"


class TestPlaceholders:
    def test_find_placeholders(self) -> None:
        source = "Name: [NAME]\nEmail: [EMAIL] [NAME]"
        assert find_placeholders(source) == ["EMAIL", "NAME"]

    def test_find_placeholders_empty(self) -> None:
        assert find_placeholders("no tokens here") == []

    def test_redact_personal_data(self) -> None:
        source = "Jane Doe\njane.doe@example.com\n+1 555 0100"
        redacted = redact_personal_data(
            source, {"Jane Doe": "NAME", "jane.doe@example.com": "EMAIL"}
        )
        assert "Jane Doe" not in redacted
        assert "[NAME]" in redacted
        assert "[EMAIL]" in redacted
        assert "+1 555 0100" in redacted  # untouched

    def test_redact_longest_value_first(self) -> None:
        source = "jane.doe@example.com (Jane)"
        redacted = redact_personal_data(source, {"Jane": "NAME", "jane.doe@example.com": "EMAIL"})
        assert "[EMAIL]" in redacted
        assert "Jane Doe" not in redacted

    def test_substitute_placeholders(self) -> None:
        source = "Hi [NAME], email [EMAIL]"
        assert substitute_placeholders(source, {"NAME": "Jane", "EMAIL": "j@x.io"}) == (
            "Hi Jane, email j@x.io"
        )

    def test_substitute_leaves_unknown_untouched(self) -> None:
        source = "[NAME] [UNKNOWN]"
        assert substitute_placeholders(source, {"NAME": "Jane"}) == "Jane [UNKNOWN]"

    def test_dummy_placeholder_values(self) -> None:
        values = dummy_placeholder_values("A: [NAME], B: [EMAIL], C: [NOPE]")
        assert values["NAME"] == "Jane Doe"
        assert values["EMAIL"] == "jane.doe@example.com"
        assert values["NOPE"] == "[NOPE]"


class TestRunCompile:
    def test_success_returns_pdf(self, tmp_path: Path) -> None:
        source = tmp_path / "main.typ"
        source.write_text("= Hello", encoding="utf-8")
        pdf = run_compile("cp {file} out.pdf", source, tmp_path)
        assert pdf == tmp_path / "out.pdf"
        assert pdf.read_bytes() == b"= Hello"

    def test_missing_file_placeholder_raises(self, tmp_path: Path) -> None:
        source = tmp_path / "main.typ"
        source.write_text("x", encoding="utf-8")
        with pytest.raises(TemplateManifestError):
            run_compile("typst compile", source, tmp_path)

    def test_failure_exit_code_raises(self, tmp_path: Path) -> None:
        source = tmp_path / "main.typ"
        source.write_text("x", encoding="utf-8")
        with pytest.raises(TemplateCompileError):
            run_compile("false {file}", source, tmp_path)

    def test_no_pdf_produced_raises(self, tmp_path: Path) -> None:
        source = tmp_path / "main.typ"
        source.write_text("x", encoding="utf-8")
        with pytest.raises(TemplateCompileError):
            run_compile("echo {file}", source, tmp_path)

    def test_default_typst_command_uses_bundled_binding(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        source = tmp_path / "main.typ"
        source.write_text("= Hello\n\nOffline compile.", encoding="utf-8")

        def fail_subprocess(*args, **kwargs):
            raise AssertionError("default typst compile must not shell out")

        monkeypatch.setattr(subprocess, "run", fail_subprocess)
        pdf = run_compile("typst compile {file}", source, tmp_path)
        assert pdf == tmp_path / "main.pdf"
        assert pdf.read_bytes().startswith(b"%PDF")
