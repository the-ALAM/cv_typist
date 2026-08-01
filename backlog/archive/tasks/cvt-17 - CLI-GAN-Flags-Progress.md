---
id: CVT-17
title: 'CLI: GAN Flags & Progress'
status: To Do
assignee: []
created_date: '2026-07-20 23:41'
labels:
  - cli
  - gan
  - ux
dependencies: []
priority: medium
ordinal: 21000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Add GAN mode flags and progress display to CLI.

**Requirements:**
-  - enable GAN mode
- 
- Progress output using existing PhaseTracker: "🔄 Iteration 2/5: Critic 78% → Generator → Critic 83%"
- 
-  - show last 10 eval runs with scores

**Implementation:**
- Modify: src/entrypoints/cli.py
- Add GAN flags to generate command
- Add eval command with subcommands
- Reuse PhaseTracker for progress

**Acceptance:**
- --gan flag works end-to-end
- Progress shows iteration scores
- eval command runs test suite
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 CLI --gan flag works
- [ ] #2 Progress shows iteration scores
- [ ] #3 eval command runs suite
<!-- AC:END -->
