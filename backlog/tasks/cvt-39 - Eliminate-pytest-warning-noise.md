---
id: CVT-39
title: Eliminate pytest warning noise
status: Done
assignee: []
created_date: '2026-09-01 23:12'
updated_date: '2026-09-01 23:15'
labels:
  - bug
  - tests
dependencies: []
modified_files:
  - tests/e2e/test_telegram_bot.py
  - tests/infra/test_profile_loader.py
ordinal: 47000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Fix the unawaited coroutine warning in the Telegram cancellation test and capture intentional Markdown migration deprecations in profile-loader tests so the suite runs without unexpected warnings.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Telegram server-side cancellation test emits no unawaited coroutine warning
- [x] #2 Legacy Markdown tests explicitly assert their expected DeprecationWarnings
- [x] #3 Targeted tests and full pytest suite pass without warnings
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Reproduce warnings as errors.
2. Correct mock type and capture intentional warnings at test boundaries.
3. Run targeted and full verification.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Root cause: AsyncMock modeled synchronous asyncio.Task.cancel() as a coroutine; intentional Markdown migration warnings were left uncaptured in legacy-path tests.

Validation: 12 warning-focused tests passed with -W error; user-targeted 45 tests passed with -W error; full suite passed with -W error (880 passed, 3 deselected); Ruff passed on both changed test files.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Replaced the fake task with MagicMock so cancel() remains synchronous, and asserted intentional DeprecationWarnings in legacy Markdown tests. Verified the targeted and full suites under strict warning handling.
<!-- SECTION:FINAL_SUMMARY:END -->
