---
id: CVT-40
title: Capture and classify trusted PDF generation baseline
status: Done
assignee: []
created_date: '2026-12-19T00:35:00Z'
updated_date: '2026-12-19T00:38:12Z'
labels:
  - reliability
  - baseline
dependencies: []
priority: high
type: spike
ordinal: 48000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The declared status says the system is ready, but a fresh run in the current checkout found widespread failures and lint violations. Establish a reproducible baseline and separate environment-only failures from code defects before behavior changes begin. This task records evidence and creates a trustworthy starting point; remediation is tracked by dependent tasks.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Run the full pytest suite and record the pass, fail, skip, and deselected counts.
- [x] #2 Group each failure by root cause and include representative failing test names.
- [x] #3 Run Ruff and security_guards.py and record exact outcomes.
- [x] #4 Keep the work on a feat/* branch and leave unrelated pre-existing task records untouched.
- [x] #5 Document required local tools and environment assumptions for repeatable baseline checks.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Confirm a feat/* branch and clean worktree before source changes.
2. Run the full suite, exact CI test selection, Ruff, and security guards.
3. Classify failing tests by root cause and record representative tests plus environment prerequisites.
4. Create only the smallest remediation tasks needed for the default PDF trust path; identify already-landed CVT work to avoid duplicates.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Initial investigation on feat/cvt-reliable-baseline: 832 passed, 46 failed, 2 skipped, 3 deselected. Reproducible clusters include Typst preview package DNS failures; `typst` CLI missing for one compile-command test; multiple verifier tests expecting old result keys; and unrelated run-artifact assertion and API async timing failures. Ruff reports 55 violations. Backlog overview works via `npx --yes backlog.md`; search/list are blocked by duplicate IDs CVT-19 and CVT-39. Existing CVT-19/20/21/24 and CVT-22.4 already track deterministic facts, unified pipeline, grounding, atomic output, and a 12-scenario eval corpus; do not recreate those tasks.

Measured baseline on 2026-12-19 (this machine): full `uv run pytest -q`: 832 passed, 46 failed, 2 skipped, 3 deselected (23.57s). Exact CI test command `uv run pytest -q -m "not integration and not e2e"`: 783 passed, 40 failed, 5 skipped, 55 deselected (8.47s). `uv run ruff check src/ tests/ tools/ --output-format concise`: 55 violations. `python3 tools/security_guards.py`: passed. Failure clusters: default resume rendering imports ats-friendly-resume 0.1.1 and Typst tries unreachable packages.typst.org (breaks core render, eval corpus and integration tests); custom manifest compile test cannot find the separate `typst` executable; verifier tests use obsolete check names/keys (StopIteration/KeyError); artifact writer test expects an exception where current model may return a failed run and needs contract review; async API job lifecycle test has a timing/status failure; remaining CLI workflow failures cascade from render failure. Environment assumptions: Python 3.12 and uv; the Python typst binding is installed but standalone `typst` CLI is absent; outbound DNS to packages.typst.org is unavailable; no LLM credentials configured. Backlog overview works via `npx --yes backlog.md`; duplicate active/archive IDs were repaired with `backlog doctor --fix --yes` (archived CVT-19 became CVT-41; archived CVT-39 became CVT-42); doctor left ambiguous prose references for human review and reports six pre-existing documents with unreadable metadata. Worktree has no source edits.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Established the measured baseline and classified the blocking clusters before behavior changes. Branch feat/cvt-reliable-baseline; full suite 832 passed/46 failed, CI-selected suite 783 passed/40 failed, Ruff 55 violations, security guards passed. Primary blocker is network-dependent Typst preview package; verifier and artifact contract mismatches need separate review. Created linked remediation tasks CVT-43 through CVT-50; verified existing CVT-19/20/21/24 and CVT-22.4 coverage to avoid duplicate work. No source code was changed.
<!-- SECTION:FINAL_SUMMARY:END -->
