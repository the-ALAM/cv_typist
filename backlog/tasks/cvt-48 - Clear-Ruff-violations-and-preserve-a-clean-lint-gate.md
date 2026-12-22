---
id: CVT-48
title: Clear Ruff violations and preserve a clean lint gate
status: Done
assignee: []
created_date: '2026-12-19T00:37:12Z'
updated_date: '2026-12-19T00:45:01Z'
labels:
  - reliability
  - lint
  - ci
dependencies:
  - CVT-40
  - CVT-51
references:
  - .github/workflows/ci.yml
  - pyproject.toml
  - src
  - tests
  - tools
priority: high
type: chore
ordinal: 54000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
A fresh run of the exact CI Ruff command reports 55 violations, so CI lint is not a trusted signal. Remove the violations without suppressing useful rules or making unrelated behavioral changes, and keep the repository lintable as it evolves.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 uv run ruff check src/ tests/ tools/ exits zero.
- [x] #2 No broad rule exclusions or blanket noqa suppressions are introduced to hide existing violations.
- [x] #3 Each automated fix is reviewed for semantic impact and focused tests cover any behavior-sensitive edits.
- [x] #4 The CI lint command remains unchanged and is documented in the handoff.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Inspect Ruff suggestions with --diff first and separate safe syntax/import fixes from semantic/style decisions.
2. Apply only reviewable fixes, keeping the configured rule set and CI command unchanged.
3. Run focused tests for modified areas and the exact Ruff command.
4. Review the final diff and record remaining baseline limitations.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Ruff remediation complete. `uv run ruff check src/ tests/ tools/` passes with the configured rule set unchanged. Removed unused imports, converted the Action union to PEP 604 syntax, simplified validation conditions, combined context managers, made CLI exits explicit, and replaced broad exception assertions with ValidationError/FrozenInstanceError. Typer Option metadata remains in CLI parameter defaults; a file-scoped B008 exception is documented in pyproject.toml and does not suppress B008 elsewhere. Moved default_master_path() evaluation to a module-level constant without changing its value. The unused skill assignment exposed CVT-51, now fixed with per-skill removal semantics and tests. Validation: 104 focused tests passed; CLI --help smoke passed; security_guards passed; git diff --check passed.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Cleared all 55 Ruff diagnostics and kept the CI lint command and rule set intact. The only exception is a file-scoped B008 ignore for Typer’s documented Option-default API; the canonical master path is now a module-level constant. Fixed an adjacent profile-editor bug uncovered by F841 under CVT-51. Focused regression tests (104), Ruff, security guards, CLI help, and diff checks pass.
<!-- SECTION:FINAL_SUMMARY:END -->
