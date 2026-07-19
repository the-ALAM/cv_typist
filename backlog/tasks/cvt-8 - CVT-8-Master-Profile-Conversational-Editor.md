---
id: CVT-8
title: CVT-8 - Master Profile Conversational Editor
status: To Do
assignee: []
created_date: '2026-07-19 18:51'
labels:
  - cross
  - backend
  - telegram-bot
  - ux
milestone: m-01
dependencies:
  - CVT-1
  - CVT-6
  - CVT-7
references:
  - data/master_example.yaml
  - src/infra/loader.py
  - src/entrypoints/cli.py
  - src/entrypoints/telegram_bot.py
priority: high
ordinal: 8000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Build a conversational editor that allows users to update their master profile via natural language. This enables non-technical users to maintain their CV profiles without manually editing YAML files.

## Why
- Users currently must manually edit YAML files to update their experience, skills, and achievements
- A conversational interface enables regular profile maintenance from any device (CLI or Telegram)
- Reduces friction for generating tailored CVs as experience evolves

## What
1. Domain service that parses natural language updates and applies them to the master profile YAML
2. CLI command `edit-master` for interactive terminal updates
3. Telegram bot `/edit` command for mobile updates
4. Basic NLU layer that interprets common update patterns (add/remove/modify experience, skills, achievements)

## How
- Extend existing loader.py with `save_master()` function
- Create `src/domain/services/master_profile_service.py` for business logic
- Add regex/keyword-based NLU parser (v1)
- Ensure YAML preservation (comments, ordering)
- Write comprehensive tests (unit, integration, E2E)

## Dependencies
- Requires CVT-1 (multi-provider LLM support) - DONE
- Requires CVT-6 (quick-apply CLI) - DONE
- Requires CVT-7 (Telegram bot gateway) - DONE
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Service can parse natural language updates to master profile
- [ ] #2 CLI command `edit-master` provides interactive editing flow
- [ ] #3 Telegram bot `/edit` command works on mobile
- [ ] #4 YAML comments and ordering are preserved after updates
- [ ] #5 Unit tests for parsing logic with 90%+ coverage
- [ ] #6 Integration tests for CLI and bot flows
- [ ] #7 E2E test for complete edit cycle (natural language → YAML update)
- [ ] #8 Error handling for invalid inputs and edge cases
<!-- AC:END -->
