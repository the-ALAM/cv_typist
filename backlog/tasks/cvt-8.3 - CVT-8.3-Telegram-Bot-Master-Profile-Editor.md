---
id: CVT-8.3
title: CVT-8.3 - Telegram Bot Master Profile Editor
status: Done
assignee: []
created_date: '2026-07-19 18:53'
updated_date: '2026-07-19 20:50'
labels:
  - telegram-bot
  - ux
milestone: m-01
dependencies:
  - CVT-8.1
  - CVT-7
modified_files:
  - src/entrypoints/telegram_bot.py
  - tests/e2e/test_telegram_bot.py
parent_task_id: CVT-8
priority: high
ordinal: 11000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Add `/edit` command to the Telegram bot for mobile profile editing. This enables users to update their profiles from anywhere.

## Why
- Provides mobile access to profile editing
- Leverages existing Telegram bot infrastructure
- Enables natural conversation flow

## What
1. Add `/edit` command to `src/entrypoints/telegram_bot.py`
2. Implement conversation handler that:
   - Manages user state across messages
   - Accepts natural language commands
   - Shows preview of changes before applying
   - Confirms and saves changes
3. Handle common operations via Telegram interface

## How
- Use `python-telegram-bot` ConversationHandler
- Integrate with `master_profile_service.py`
- Provide Telegram-specific UI (inline keyboards, confirmations)
- Handle session persistence

## Dependencies
- Requires CVT-8.1 (Domain Service and NLU Parser)
- Requires CVT-7 (Telegram Bot Gateway)
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Add /edit command with ConversationHandler
- [x] #2 Accept natural language commands via Telegram
- [x] #3 Show preview of changes before applying
- [x] #4 Inline keyboard for confirm/cancel
- [x] #5 Save changes via save_master()
- [x] #6 Add /view command showing profile summary
- [x] #7 Handle multiple concurrent user sessions
- [x] #8 Error handling and user feedback
- [x] #9 Integration tests for /edit flow
- [x] #10 Integration tests for /view command
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
## Summary

Implemented the Telegram Bot Master Profile Editor (`/edit` and `/view` commands) in `src/entrypoints/telegram_bot.py`.

### Files Changed

- **`src/entrypoints/telegram_bot.py`** (+209 lines):
  - Added `DEFAULT_MASTER_PATH` constant and `EDITING/CONFIRMING` conversation states
  - Added `/view` command handler showing formatted profile summary (name, email, location, experience count, skill categories, projects, education)
  - Added `/edit` command with full `ConversationHandler` flow:
    - **Entry** (`/edit`): loads master profile, stores in `context.user_data`, sends welcome with examples
    - **EDITING state**: parses NL text via `MasterProfileService.parse_update_command()`, shows preview with inline keyboard (Apply/Cancel)
    - **CONFIRMING state**: handles callback — saves via `save_master()` on apply, discards on cancel
    - **Fallback** (`/cancel`): exits editor gracefully
  - Updated `/help` to list new commands
  - Registered `ConversationHandler` **before** the generic text handler in `main()` to avoid conflicts

- **`tests/e2e/test_telegram_bot.py`** (+220 lines):
  - 13 new tests covering: `/view` (success + load failure), `/edit` entry (success + load failure), text parsing (valid + invalid), confirm apply (success + save failure), confirm cancel, and `/cancel` during editing

### Design Decisions

- Inline imports (`from src.infra.loader import load_master`) inside handlers to match CLI pattern and avoid circular dependencies
- Patching `src.infra.loader.load_master` / `src.infra.loader.save_master` in tests (not the module-level name) since these are imported inside function bodies
- Conversation ends after each apply/cancel; user types `/edit` again for further edits

### Test Results

All 271 tests pass (no regressions).
<!-- SECTION:FINAL_SUMMARY:END -->
