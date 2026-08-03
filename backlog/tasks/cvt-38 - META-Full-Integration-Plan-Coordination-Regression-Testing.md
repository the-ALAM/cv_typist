---
id: CVT-38
title: 'META: Full Integration Plan Coordination + Regression Testing'
status: In Progress
assignee:
  - opencode
created_date: '2026-08-02 09:24'
updated_date: '2026-08-03 07:51'
labels:
  - meta
  - integration
  - coordination
  - high-priority
dependencies: []
priority: high
ordinal: 42000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Master integration task: coordinate all phases, ensure cv_typist strengths preserved (Typst, hexagonal arch, immutable state, API/Telegram, agent skills), ai-job-search features integrated without LaTeX/Danish coupling. End-to-end workflow tested.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 All Phase 1-12 tasks created and linked with dependencies
- [ ] #2 Integration test: full workflow /apply-equivalent runs: evaluate → draft CV → draft cover letter → review → verify PDF → present
- [ ] #3 Regression tests: existing CLI, API, Telegram bot, HeuristicLoop, AgenticLoop all pass
- [ ] #4 Documentation updated: CLAUDE.md, README.md, SETUP.md reflect new features
- [ ] #5 Performance: verification loop adds <30s to generation (pdftotext optional), reviewer agent adds <60s
- [ ] #6 Security: all new code passes security_guards.py CI checks
<!-- AC:END -->
