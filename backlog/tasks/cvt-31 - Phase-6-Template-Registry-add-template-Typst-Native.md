---
id: CVT-31
title: 'Phase 6: Template Registry + /add-template (Typst-Native)'
status: Done
assignee:
  - alam
created_date: '2026-08-02 09:22'
updated_date: '2026-08-02 23:29'
labels:
  - phase-6
  - template
  - registry
  - typst
  - add-template
  - medium-priority
dependencies: []
priority: medium
ordinal: 35000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Add swappable template registry for Typst (and LaTeX) templates. /add-template interviews for compile command, fonts, style rules, page limit, known pitfalls → runs mandatory test compile → registers. Active template overrides renderer compile command. Based on ai-job-search /add-template but Typst-native.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 TemplateManifest dataclass in domain/template.py: source_ext, compile_cmd, fonts_dir, style_rules, page_limit, known_pitfalls
- [x] #2 Template registry in infra/template_registry.py: discover templates in templates/, load manifest.toml per template
- [x] #3 /add-template CLI command: interviews for manifest fields, runs test compile, saves template with [PLACEHOLDER] tokens
- [x] #4 Active template stored in TailoredConfig.active_template (name) — overrides default compile command in renderer
- [x] #5 Typst templates supported natively (compile_cmd: 'typst compile {file}'), LaTeX templates supported (compile_cmd: 'lualatex {file}')
- [x] #6 Manifest includes known_pitfalls (e.g., 'bullet font must match body font', 'orphaned entry titles need 
eedspace')
- [x] #7 Verification loop reads active template's style_rules and known_pitfalls for targeted checks
- [x] #8 Templates safe to commit/share: personal data replaced with [PLACEHOLDER] tokens
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
# Phase 6: Template Registry + /add-template — Approved Plan

## Key decisions (user-approved)
- `tomllib` in stdlib (Python 3.12) for domain models (manifest parsing).
- `compile_cmd` uses `{file}` placeholder; run from template/scratch dir.
- Active template overrides compile command + feeds verification.
- Mandatory test compile with placeholder substitution before save.
- `[PLACEHOLDER]` token substitution for personal-data redaction (safe to commit/share).
- LaTeX = `compile_cmd: 'lualatex {file}'` + `source_ext: '.tex'`; NO LaTeX-specific logic in core.

## Files
1. `src/domain/template.py` — NEW: `TemplateManifest` dataclass (name, source_ext, compile_cmd, fonts_dir, style_rules, page_limit, known_pitfalls) + `load_template_manifest(path)` using tomllib.
2. `src/infra/template_registry.py` — NEW: `TemplateRegistry` (discover templates/<name>/manifest.toml, load manifest, source_path), placeholder helpers (`redact_personal_data`, `substitute_placeholders`, dummy values), `run_compile(compile_cmd, source_path, workdir)` returning produced PDF path (subprocess, {file} substitution, cwd=template/scratch dir).
3. `src/infra/verifier.py` — extend template_manifest handling: read `style_rules` (required:/absent:/regex:/advisory) + `known_pitfalls` for targeted checks.
4. `src/domain/models.py` — add `active_template: str | None` to TailoredConfig.
5. `src/infra/renderer.py` — accept optional TemplateManifest; when set, override compile command (run compile_cmd via run_compile instead of typst binding).
6. `src/entrypoints/cli.py` — NEW `add-template` command: interviews manifest fields (interactive or flags), redacts personal data → [PLACEHOLDER] tokens, mandatory test compile, saves templates/<name>/ + manifest.toml; `--config` sets active_template.
7. Tests — NEW `tests/infra/test_template_registry.py`, `tests/integration/test_cli_add_template.py`.

## Test strategy
- Registry unit tests: manifest load/validation, discover, redact/substitute placeholders, run_compile with fake `cp {file} out.pdf` (no typst needed).
- CLI integration: add-template with flags + fake compile cmd; verify manifest.toml + sanitized source saved; active_template written when --config given.
- Verifier: targeted style_rules / known_pitfalls checks with hand-built PDFs.

## Verification
- `uv run pytest tests/infra/test_template_registry.py tests/integration/test_cli_add_template.py -v`
- `uv run pytest -x`
- `uv run ruff check src/domain/template.py src/infra/template_registry.py src/infra/verifier.py src/entrypoints/cli.py`

## Completion work (2026-08-03) — manifest.toml for 5 existing templates + template_selector skill

### Reconciliation with implemented schema

The manifest.toml schema in src/domain/template.py (enforced by tests/test_template_registry.py) uses: name, source_ext, compile_cmd, fonts_dir, style_rules (dict name->spec with required:/absent:/regex:/advisory prefixes), page_limit, known_pitfalls (list of forbidden phrases). The requested spec differs in three ways, resolved as:

- `source_file` + `section_headings` are NOT yet fields — this work ADDS them (backward-compatible). The verifier already consumes template_manifest['section_headings'] (verifier.py:127) but nothing wires it through; and source_path() glob-picks alphabetically-first .typ, which for clickworthy-resume returns cover-letter.typ instead of the main CV.

- `known_pitfalls` stays list[str] (verifier contract + CLI --pitfall + tests all use strings); typed required/absent/regex/advisory checks are expressed via style_rules specs.

- `fonts_dir` omitted when no custom fonts (schema default None); page_limit set to 2 (CV default).

### Files

1. src/domain/template.py — add optional fields source_file (str|None) + section_headings (dict[str,str]); wire into from_toml / to_toml / to_verifier_dict; validate source_file is a relative path without '..'.

2. src/infra/template_registry.py — source_path() prefers manifest.source_file, falls back to existing glob.

3. templates/<name>/manifest.toml × 5 — ats-friendly-resume, basic-resume, clickworthy-resume (source_file=cv.typ), finely-crafted-cv, guided-resume-starter-cgc. Each: name, source_ext='.typ', source_file, compile_cmd='typst compile {file}', page_limit=2, style_rules, known_pitfalls, section_headings.

4. skills/template_selector.md — rewrite to registry-driven selection: read available templates from TemplateRegistry (discover), JD-signal rules (role type / seniority / industry), fallback to default resume.typ.j2.

5. Tests — extend tests/infra/test_template_registry.py (source_file priority in source_path(), section_headings round-trip + verifier dict); run registry + agent-skills suites + full suite.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Completion work executed (2026-08-03):

- Added optional source_file + section_headings fields to TemplateManifest (domain/template.py); wired into from_toml/to_toml/to_verifier_dict; validate() rejects absolute/parent-traversal source_file.

- TemplateRegistry.source_path() now honors manifest.source_file, falling back to glob — fixes clickworthy-resume resolving to cover-letter.typ (alphabetically first) instead of cv.typ.

- Created manifest.toml for all 5 existing templates (ats-friendly-resume, basic-resume, clickworthy-resume, finely-crafted-cv, guided-resume-starter-cgc): name, source_ext='.typ', source_file, compile_cmd='typst compile {file}', page_limit=2, style_rules (advisory + absent em-dash), known_pitfalls (list[str]), section_headings.

- Rewrote skills/template_selector.md to describe registry-driven selection (discover from TemplateRegistry, JD-signal rules incl. seniority, fallback to resume.typ.j2).

- known_pitfalls kept as list[str] (verifier/CLI/test contract) rather than object form; typed required/absent/regex/advisory checks are expressed via style_rules specs.

- Added 8 registry unit tests (source_file priority + missing-file raise, section_headings/source_file round-trip, verifier dict inclusion/omission, absolute/.. source_file rejection).
<!-- SECTION:NOTES:END -->

## Comments

<!-- COMMENTS:BEGIN -->
created: 2026-08-02 23:18
---
Verification run (2026-08-03): all Phase 6 acceptance criteria complete. `uv run pytest -x` → 525 passed. Targeted: 30 registry unit tests, 5 add-template integration tests, 35 verifier tests, 9 renderer tests, 16 models tests — all green. New code is ruff-clean; only pre-existing repo-wide violations remain (B008 Typer idiom across cli.py, baseline 43 errors — unchanged class, CI lint red pre-existing).

Fixes during verification:
- `tests/infra/test_template_registry.py` fixture had `known_pitfalls` after `[style_rules]` — TOML nesting bug made top-level list parse empty; reordered to match serializer order.
- `src/domain/template.py:82` UP037 — removed quotes from return annotation.
- `src/entrypoints/cli.py:1565` B904 — `raise typer.Exit(1) from None` in add-template test-compile failure path.
- Added missing `tests/integration/test_cli_add_template.py` (5 tests) and `TestTemplateRules` (9 tests) in `tests/infra/test_verifier.py` covering required:/absent:/regex:/advisory style rules and known_pitfalls. Both files were required by the approved plan but absent.
---
<!-- COMMENTS:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Completed Phase 6 by shipping manifest.toml files for all 5 existing templates and updating the template_selector skill to registry-driven selection.

## What changed
- `templates/{ats-friendly-resume,basic-resume,clickworthy-resume,finely-crafted-cv,guided-resume-starter-cgc}/manifest.toml` — each declares name, source_ext=".typ", source_file (cv.typ for clickworthy), compile_cmd="typst compile {file}", page_limit=2, style_rules (advisory + absent em-dash), known_pitfalls, and section_headings for reading-order verification.
- `src/domain/template.py` — added optional `source_file` and `section_headings` fields to TemplateManifest; wired into from_toml/to_toml/to_verifier_dict; validate() rejects absolute or parent-traversal source_file.
- `src/infra/template_registry.py` — `source_path()` now honors manifest.source_file (falling back to glob). Fixes clickworthy-resume resolving to cover-letter.typ instead of cv.typ.
- `skills/template_selector.md` — rewritten to describe reading available templates from the TemplateRegistry (not a hardcoded list), JD-signal selection rules (role type/seniority/industry), and fallback to resume.typ.j2.
- `tests/infra/test_template_registry.py` — +8 tests: source_file priority + missing-file raise, source_file/section_headings TOML round-trip, verifier-dict inclusion/omission, absolute/.. source_file rejection.

## Reconciliation with requested spec
- `known_pitfalls` kept as list[str] (verifier contract, CLI --pitfall, and existing tests all use strings); typed required/absent/regex/advisory checks are expressed via style_rules specs.
- `source_file` and `section_headings` were not previously manifest fields — added backward-compatibly (verifier already consumed template_manifest["section_headings"] but nothing wired it through).

## Verification
- `uv run pytest -x` → 542 passed (was 525; +17 tests). Registry suite 38, agent-skills 24, verifier 35, add-template integration 5 — all green.
- `uv run ruff check src/domain/template.py src/infra/template_registry.py tests/infra/test_template_registry.py` → clean.
- Runtime sanity: TemplateRegistry discovers all 5 templates; source_path resolves clickworthy-resume → cv.typ.

## Follow-ups (not in scope)
- `src/infra/template_selector.py` still uses static rule→path mappings; a registry-driven refactor (return name + resolve via manifest source_file) would fully match the updated skill doc.
- `add-template` CLI doesn't yet accept --source-file/--section-heading flags.
<!-- SECTION:FINAL_SUMMARY:END -->
