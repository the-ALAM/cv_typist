---
id: CVT-8.2
title: CVT-8.2 - CLI Master Profile Editor
status: Done
assignee: []
created_date: '2026-07-19 18:53'
updated_date: '2026-07-19 19:01'
labels:
  - cli
  - ux
milestone: m-01
dependencies:
  - CVT-8.1
parent_task_id: CVT-8
priority: high
ordinal: 10000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Add an `edit-master` command to the CLI for interactive profile editing. This enables terminal-based conversational editing.

## Why
- Provides immediate value for CLI users
- Can be implemented independently of Telegram bot
- Enables testing of the domain service

## What
1. Add `edit-master` command to `src/entrypoints/cli.py`
2. Implement interactive prompt loop that:
   - Shows current profile summary
   - Accepts natural language commands
   - Shows preview of changes before applying
   - Confirms and saves changes
3. Handle common operations: add/remove/modify experience, skills, achievements

## How
- Use existing CLI framework (click or similar)
- Integrate with `master_profile_service.py`
- Provide helpful prompts and error messages
- Support both single-command and interactive modes

## Dependencies
- Requires CVT-8.1 (Domain Service and NLU Parser)
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Add `edit-master` command to CLI
- [x] #2 Implement interactive prompt loop
- [x] #3 Show current profile summary
- [x] #4 Accept natural language commands
- [x] #5 Show preview of changes before applying
- [x] #6 Confirm and save changes
- [x] #7 Handle common editing operations
- [x] #8 Write integration tests for CLI flow
- [x] #9 Error handling and user feedback
<!-- AC:END -->
