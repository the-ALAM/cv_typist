---
id: CVT-8.3
title: CVT-8.3 - Telegram Bot Master Profile Editor
status: To Do
assignee: []
created_date: '2026-07-19 18:53'
updated_date: '2026-07-19 20:33'
labels:
  - telegram-bot
  - ux
milestone: m-01
dependencies:
  - CVT-8.1
  - CVT-7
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
- [ ] #1 Add /edit command with ConversationHandler
- [ ] #2 Accept natural language commands via Telegram
- [ ] #3 Show preview of changes before applying
- [ ] #4 Inline keyboard for confirm/cancel
- [ ] #5 Save changes via save_master()
- [ ] #6 Add /view command showing profile summary
- [ ] #7 Handle multiple concurrent user sessions
- [ ] #8 Error handling and user feedback
- [ ] #9 Integration tests for /edit flow
- [ ] #10 Integration tests for /view command
<!-- AC:END -->
