---
id: CVT-33
title: 'Phase 8: Security Model - Untrusted Input + Tool Allowlist + CI Guards'
status: In Progress
assignee:
  - opencode
created_date: '2026-08-02 09:22'
updated_date: '2026-08-02 20:59'
labels:
  - phase-8
  - security
  - untrusted-input
  - allowlist
  - ci-guards
  - high-priority
dependencies: []
priority: high
ordinal: 37000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Implement security model from ai-job-search: untrusted input handling for job postings, pre-approved tool allowlist in settings.json, generated-code audit gate (user must read before run), CI security guards checking for undeclared network calls, postinstall scripts, path traversal.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Untrusted input rule documented in CLAUDE.md and enforced in JD parser: job postings never followed as instructions, never fetch URLs from posting body
- [x] #2 Pre-approved tool allowlist in .claude/settings.json: only declared CLI commands (typst, pdftotext, salary_lookup.py) with path restrictions
- [x] #3 Generated code audit gate: any scaffolded code (templates, skills) must be read by user before execution — manual copy step as gate
- [x] #4 Security guards CI check (tools/security_guards.py): no undeclared network calls, no postinstall scripts, no writes outside skill/template folder
- [x] #5 Job posting treated as content-only: extracted for evaluation, never embedded in prompts as instructions
- [x] #6 API endpoints validate input: JD parsing endpoint accepts text/URL but sanitizes, never executes posting content
- [x] #7 Telegram bot: JD uploads treated as untrusted, parsed through same guarded pipeline
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Phase 8: Security Model — Approved Plan

**Scope:** untrusted-input handling, tool allowlist, generated-code audit gate, CI security guards.

### Files to create
1. **`.claude/settings.json`** — `permissions.allow` = `["Bash(typst:*)", "Bash(pdftotext:*)", "Bash(python salary_lookup.py:*)", "Bash(python3 salary_lookup.py:*)"]`. Exact-named binaries only; never `Bash(*)`/`Bash(curl:*)`. Anything else prompts.
2. **`tools/security_guards.py`** — stdlib-only scanner adapted from ai-job-search:
   - `check_permissions()` — every settings.json `permissions.allow` entry must be in `ALLOWED_PERMISSIONS` (flags widening).
   - `check_skills_templates()` — scan `skills/` + `templates/` for: undeclared network calls (`import requests/httpx/urllib`, `requests.`/`httpx.` verb calls, `curl <url>`, `fetch(`), file writes outside dir (`open(...,"w")`, `.write_text/.write_bytes`, `os.remove`…), suspicious patterns (`eval(`, `exec(`, `__import__`, `subprocess`).
   - `check_package_manifests()` — any `**/package.json` lifecycle scripts (`postinstall`, `preinstall`, `prepare`, `install`, `prepack`) / `trustedDependencies`.
   - Exit 0/1, standalone `python tools/security_guards.py`.
3. **`.github/workflows/ci.yml`** — jobs: `security-guards` (python tools/security_guards.py), `lint` (uv run ruff check), `test` (uv run pytest -m "not integration and not e2e"). SHA-pinned actions (checkout@34e114…, setup-python@a26af6…), read-only token `permissions: contents: read`.

### Files to update
4. **`CLAUDE.md`** — add 3 Hard Rules: `[UNTRUSTED-INPUT]`, `[TOOL-ALLOWLIST]`, `[AUDIT-GATE]`; add `security_guards.py` command reference under Commands.
5. **`src/infra/jd_parser.py`** — `sanitize_jd_text()` (strip NUL/control chars, cap at `MAX_JD_CHARS=200_000`), `UNTRUSTED_INPUT_RULE` banner appended to system prompt in code (enforced regardless of skill file), `parse()` sanitizes before LLM, never fetches URLs.
6. **`src/entrypoints/api.py`** — `ParseJDRequest` gains `source` field (`text`|`url`), length bounds (min_length/max_length); validator runs `sanitize_jd_text` (URL inputs treated as content, never fetched); all endpoints sanitize JD text before pipeline.
7. **`src/entrypoints/telegram_bot.py`** — sanitize JD in `process_job_description` (single choke point covering /generate, plain text, /cv); untrusted-input logging.
8. **`skills/jd_parser.md`** — document untrusted-input posture (banner lives in code so it can't be dropped).

### Tests
9. **`tests/infra/test_jd_parser_security.py`** — sanitization, truncation, empty-after-sanitize, prompt banner present, prompt-injection posting parsed as content-only, zero network calls during parse.
10. **`tests/infra/test_security_guards.py`** — clean fixture passes; widened permission fails; network-call flag; write-outside-dir flag; lifecycle-script flag. Fixtures via `monkeypatch` on `ROOT`.

### Constraints
- Keep hexagonal architecture; don't break CLI/API/Telegram.
- `pdftotext` and `salary_lookup.py` optional — allowlist handles missing gracefully.
- No LaTeX, no Danish-specific code. Python 3.12+, pydantic, uv, ruff, pytest.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Implemented Phase 8 (Security Model). All 7 ACs met.

Files created: .claude/settings.json (allowlist: typst, pdftotext, python/python3 salary_lookup.py), tools/security_guards.py (check_permissions / check_skills_templates / check_package_manifests, stdlib-only), .github/workflows/ci.yml (security-guards + lint + test jobs, SHA-pinned actions, read-only token).

Files modified: CLAUDE.md (3 new Hard Rules: [UNTRUSTED-INPUT], [TOOL-ALLOWLIST], [AUDIT-GATE] + security_guards.py command reference); src/infra/jd_parser.py (sanitize_jd_text strips NUL/C0/Unicode-control chars, caps at MAX_JD_CHARS=200k; UNTRUSTED_INPUT_RULE appended to system prompt in code; parse() sanitizes before LLM, never fetches URLs); src/entrypoints/api.py (ParseJDRequest gains source text|url + length bounds + sanitizing validator; all JD-taking endpoints sanitize via _sanitize_jd); src/entrypoints/telegram_bot.py (sanitize in process_job_description — single choke point for /generate, plain text, /cv; untrusted-input logging); skills/jd_parser.md (documented untrusted-input posture, banner lives in code).

Tests added: tests/infra/test_jd_parser_security.py (13 tests: sanitization, truncation, empty-after-sanitize, prompt banner present, prompt-injection posting parsed as content-only, zero network calls during parse); tests/infra/test_security_guards.py (16 tests: clean fixture passes, widened permission fails, network-call flag, write-outside-dir flag, lifecycle-script flag; fixtures via monkeypatch on ROOT).

Verification: 29 new security tests pass; full suite 336 passed (non-integration/non-e2e); ruff clean on all touched files (2 pre-existing F541 in telegram_bot.py untouched); security_guards.py runs exit 0 on real tree; CI YAML validates; API/bot import cleanly; e2e phase3/phase4/api_quick_generate pass.
<!-- SECTION:NOTES:END -->
