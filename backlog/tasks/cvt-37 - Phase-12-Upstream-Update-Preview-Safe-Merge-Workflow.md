---
id: CVT-37
title: 'Phase 12: Upstream Update Preview + Safe Merge Workflow'
status: Done
assignee:
  - Sisyphus-Junior
created_date: '2026-08-02 09:23'
updated_date: '2026-09-02 00:23'
labels:
  - phase-12
  - upstream
  - updates
  - maintenance
  - low-priority
dependencies: []
priority: low
ordinal: 41000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Add upstream update preview script from ai-job-search: shows exact diff on personalized files before merging upstream tagged releases. Protects user customizations while keeping framework code current.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 check_upstream_updates.py script: compares local personalized files vs upstream tagged release
- [x] #2 Personalized files list: CLAUDE.md, skills/01-candidate-profile.md, skills/02-behavioral-profile.md, skills/03-writing-style.md, data/master.yaml, templates/ (custom), documents/
- [x] #3 Output: table showing file, local hash, upstream hash, status (unchanged/modified/conflict/new)
- [x] #4 Interactive prompt: for each conflict, show diff and ask: keep local / take upstream / merge manually
- [x] #5 Safe merge: non-personalized files (src/, skills/*.md core, tests/) auto-updated from upstream
- [x] #6 Tagged releases only (not main branch) — user chooses version to merge
- [x] #7 Documented in SETUP.md with workflow: fork → personalize → pull updates via script → merge
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Define the tag-only Git comparison model and status classification using HEAD, the selected tag, and their merge-base. 2. Add offline CLI tests with local throwaway Git repositories covering preview, safety refusal, non-personalized apply, personalized conflict choices, no-tag handling, and reject files. 3. Implement the stdlib CLI with fetch/tag selection, hash table output, safe writes/deletes, interactive conflict handling, and summaries. 4. Document the fork/personalize/update workflow and safety guarantees in SETUP.md. 5. Verify targeted tests, Ruff, LSP diagnostics, security guards, and a read-only actual-repository no-tag smoke test.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Implemented a three-way tag comparison using HEAD, the selected tag, and merge-base. Personalized paths are retained unless the user explicitly takes upstream during a conflict; framework paths apply upstream blobs directly to the working tree.

Verification: 8 offline Git fixture tests passed; Ruff passed; security_guards.py exited 0; actual-repo --dry-run fetched tags and gracefully reported that none exist; source reduced to the 250 pure-line ceiling.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Implemented the CVT-37 tagged-release update workflow. Added a stdlib CLI that fetches tags, rejects branches, compares local/upstream/base blobs, prints hash/status previews, protects personalized paths, applies framework files only to the working tree, and supports keep/take/manual/abort conflict handling. Added offline throwaway-repository tests for status classification, tag enforcement, dirty-tree refusal, safe apply, interactive choices, reject files, and no-tag behavior. Documented fork, personalization, preview, apply, and safety guarantees in SETUP.md.

Verification: `uv run pytest tests/unit/test_check_upstream_updates.py -v` (8 passed), `uv run ruff check tools/check_upstream_updates.py tests/unit/test_check_upstream_updates.py` (clean), `python3 tools/security_guards.py` (exit 0), real repository `python3 tools/check_upstream_updates.py --dry-run` (graceful zero-tag result), and `git diff --check` (clean).
<!-- SECTION:FINAL_SUMMARY:END -->
