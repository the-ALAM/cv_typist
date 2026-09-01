#!/usr/bin/env python3
"""Supply-chain guards for CV Typist's riskiest surfaces.

Run from anywhere: python tools/security_guards.py

This repo ships pre-approved Claude Code permissions and skill/template files
that every contributor and AI agent executes. These guards make the dangerous
changes LOUD, not impossible: a PR that intentionally needs one of them must
update the allowlists in this file in the same diff, so the change is explicit
and reviewable rather than buried.

Checks:
1. .claude/settings.json — every permissions.allow entry must be in the exact
   allowlist below. Catches permission widening (e.g. Bash(*), Bash(curl:*)),
   which would auto-approve commands without prompting.
2. skills/ + templates/ — undeclared network calls (requests/httpx/urllib/
   curl/fetch), file writes outside the dir (path traversal via open(...,"w"),
   .write_text/.write_bytes, os.remove, ...), and suspicious code patterns
   (eval/exec/__import__/subprocess). These folders are content-only; any
   executable code there must be reviewed, not smuggled in.
3. **/package.json — no npm/bun lifecycle scripts (preinstall, install,
   postinstall, prepare, prepack) and no trustedDependencies. Catches code
   execution smuggled into `npm install`/`bun install`.

Stdlib only. Exit 0 on success, 1 with a failure list otherwise.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
errors: list[str] = []

# The exact permission entries the repo ships. A PR that adds or changes an
# entry must add it here too — that is the point: the diff shows both.
ALLOWED_PERMISSIONS = {
    "Bash(typst:*)",
    "Bash(pdftotext:*)",
    "Bash(python salary_lookup.py:*)",
    "Bash(python3 salary_lookup.py:*)",
}

FORBIDDEN_SCRIPTS = {"preinstall", "install", "postinstall", "prepare", "prepack"}

# ── skills/ + templates/ code-pattern scanners ────────────────────────────────
# skills/ and templates/ are content directories (markdown prompts, Typst/Jinja
# templates). Any code-like pattern below is undeclared executable surface and
# must be reviewed by a human (see [AUDIT-GATE] in CLAUDE.md) before running.

# Undeclared network calls. Verb-call syntax is matched so prose like
# "handles 50k daily requests" does not trip the scanner.
NETWORK_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bimport\s+requests\b"), "import requests"),
    (re.compile(r"\bimport\s+httpx\b"), "import httpx"),
    (re.compile(r"\b(?:import|from)\s+urllib"), "import/from urllib"),
    (re.compile(r"\brequests\.(?:get|post|put|delete|patch|request)\s*\("), "requests.*("),
    (
        re.compile(r"\bhttpx\.(?:get|post|put|delete|patch|stream|Client|AsyncClient)\s*\("),
        "httpx.*(",
    ),
    (re.compile(r"\bcurl\s+(?:-[^\s]+)?\s*(?:https?|ftp)://"), "curl <url>"),
    (re.compile(r"\bfetch\s*\("), "fetch("),
    (re.compile(r"\bwebsocket\s*\("), "websocket("),
]

# File writes outside the dir (path traversal).
WRITE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"\bopen\s*\([^)]*(?:['\"][wa][b+]?['\"]|['\"][^'\"]*['\"]\s*,\s*['\"][wa])\s*\)"
        ),
        "open(..., w/a)",
    ),
    (re.compile(r"\.write_text\s*\("), ".write_text("),
    (re.compile(r"\.write_bytes\s*\("), ".write_bytes("),
    (re.compile(r"\bos\.remove\s*\("), "os.remove("),
    (re.compile(r"\bos\.unlink\s*\("), "os.unlink("),
    (re.compile(r"\bos\.rmdir\s*\("), "os.rmdir("),
    (re.compile(r"\bshutil\.rmtree\s*\("), "shutil.rmtree("),
]

# Suspicious code patterns.
SUSPICIOUS_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\beval\s*\("), "eval("),
    (re.compile(r"\bexec\s*\("), "exec("),
    (re.compile(r"__import__\s*\("), "__import__("),
    (re.compile(r"\bsubprocess\b"), "subprocess"),
    (re.compile(r"\bos\.system\s*\("), "os.system("),
]

SCAN_DIRS = ("skills", "templates")


def check_permissions() -> None:
    path = ROOT / ".claude" / "settings.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f".claude/settings.json: unreadable or invalid JSON: {exc}")
        return
    if not isinstance(data, dict):
        errors.append(".claude/settings.json: top-level JSON value must be an object")
        return
    permissions = data.get("permissions", {})
    if not isinstance(permissions, dict):
        errors.append(".claude/settings.json: permissions must be an object")
        return
    allow = permissions.get("allow", [])
    if not isinstance(allow, list) or not all(isinstance(entry, str) for entry in allow):
        errors.append(".claude/settings.json: permissions.allow must be a list of strings")
        return
    for entry in allow:
        if entry not in ALLOWED_PERMISSIONS:
            errors.append(
                f".claude/settings.json: permission not in the reviewed allowlist: {entry!r}. "
                "Pre-approved permissions run without prompting. If this entry is intentional, "
                "add it to ALLOWED_PERMISSIONS in tools/security_guards.py in the same PR so "
                "the widening is explicit and reviewable."
            )
    for entry in sorted(ALLOWED_PERMISSIONS - set(allow)):
        # Not an error: settings may legitimately drop an entry. But an
        # allowlist entry that no longer exists should be pruned.
        print(f"note: allowlisted permission not present in settings.json: {entry!r}")


def check_skills_templates() -> None:
    found_any = False
    for dirname in SCAN_DIRS:
        base = ROOT / dirname
        if not base.exists():
            errors.append(f"{dirname}/: directory missing — scanner root is wrong or tree moved")
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            if any(
                part == ".git" or part == "__pycache__" or part == "node_modules"
                for part in path.parts
            ):
                continue
            found_any = True
            _scan_file(path)
    if not found_any:
        errors.append(
            "skills/ + templates/: no files found — scanner roots are wrong or the tree moved"
        )


def _scan_file(path: Path) -> None:
    relpath = path.relative_to(ROOT)
    try:
        content = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        errors.append(f"{relpath}: unreadable: {exc}")
        return

    for lineno, line in enumerate(content.splitlines(), start=1):
        for pattern, label in NETWORK_PATTERNS:
            if pattern.search(line):
                errors.append(
                    f"{relpath}:{lineno}: undeclared network call ({label}): {line.strip()!r}. "
                    "skills/ and templates/ are content-only; network access must go through "
                    "a reviewed infra module, never inline scaffolded code."
                )
        for pattern, label in WRITE_PATTERNS:
            if pattern.search(line):
                errors.append(
                    f"{relpath}:{lineno}: file write outside content dir ({label}): {line.strip()!r}. "
                    "Scaffolded skills/templates must not write files; this is path-traversal "
                    "surface. Read the generated code before executing (see [AUDIT-GATE])."
                )
        for pattern, label in SUSPICIOUS_PATTERNS:
            if pattern.search(line):
                errors.append(
                    f"{relpath}:{lineno}: suspicious code pattern ({label}): {line.strip()!r}. "
                    "This executes or evaluates dynamic code and must be human-reviewed."
                )


def check_package_manifests() -> None:
    manifests = [p for p in ROOT.glob("**/package.json") if "node_modules" not in p.parts]
    if not manifests:
        print("note: no **/package.json manifests found to scan")
    for manifest in manifests:
        relpath = manifest.relative_to(ROOT)
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"{relpath}: unreadable or invalid JSON: {exc}")
            continue
        if not isinstance(data, dict):
            errors.append(f"{relpath}: top-level JSON value must be an object")
            continue
        scripts = data.get("scripts", {})
        if not isinstance(scripts, dict):
            errors.append(f"{relpath}: scripts must be an object")
            continue
        bad = FORBIDDEN_SCRIPTS & set(scripts)
        if bad:
            errors.append(
                f"{relpath}: lifecycle script(s) {sorted(bad)} are forbidden — they execute "
                "arbitrary code during `npm install`/`bun install` on every contributor's machine."
            )
        if "trustedDependencies" in data:
            errors.append(
                f"{relpath}: trustedDependencies is forbidden — it re-enables dependency "
                "lifecycle scripts that npm/bun block by default."
            )


def main() -> int:
    check_permissions()
    check_skills_templates()
    check_package_manifests()
    if errors:
        print(f"security_guards: {len(errors)} failure(s)")
        for err in errors:
            print(f"  - {err}")
        return 1
    print("security_guards: OK (permissions allowlist, skills/templates scan, package manifests)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
