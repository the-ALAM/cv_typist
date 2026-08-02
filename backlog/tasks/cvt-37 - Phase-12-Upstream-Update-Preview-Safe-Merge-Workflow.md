---
id: CVT-37
title: 'Phase 12: Upstream Update Preview + Safe Merge Workflow'
status: To Do
assignee: []
created_date: '2026-08-02 09:23'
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
- [ ] #1 check_upstream_updates.py script: compares local personalized files vs upstream tagged release
- [ ] #2 Personalized files list: CLAUDE.md, skills/01-candidate-profile.md, skills/02-behavioral-profile.md, skills/03-writing-style.md, data/master.yaml, templates/ (custom), documents/
- [ ] #3 Output: table showing file, local hash, upstream hash, status (unchanged/modified/conflict/new)
- [ ] #4 Interactive prompt: for each conflict, show diff and ask: keep local / take upstream / merge manually
- [ ] #5 Safe merge: non-personalized files (src/, skills/*.md core, tests/) auto-updated from upstream
- [ ] #6 Tagged releases only (not main branch) — user chooses version to merge
- [ ] #7 Documented in SETUP.md with workflow: fork → personalize → pull updates via script → merge
<!-- AC:END -->
