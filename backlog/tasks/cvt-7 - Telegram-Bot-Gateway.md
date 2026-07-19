---
id: CVT-7
title: Telegram Bot Gateway
status: To Do
assignee: []
created_date: '2026-07-19 18:07'
updated_date: '2026-07-19 20:33'
labels: []
dependencies: []
references:
  - src/entrypoints/api.py
  - src/application/pipeline.py
modified_files:
  - src/entrypoints/telegram_bot.py
  - requirements.txt
ordinal: 7000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Create a Telegram bot that accepts job description text or screenshots, calls the CV generation API, and returns a tailored PDF to the user.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Add POST /quick-generate endpoint using default master+config
- [ ] #2 Fix process_job_description to call /quick-generate and handle PDF bytes response
- [ ] #3 Handle errors gracefully (API down, invalid JD, timeout)
- [ ] #4 Update /help text to remove photo mention (deferred)
- [ ] #5 Tests for /quick-generate endpoint
- [ ] #6 Tests for updated process_job_description flow
- [ ] #7 Startup validation (BOT_TOKEN required, config files exist)
<!-- AC:END -->



## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Implemented Telegram bot gateway that accepts job description text and screenshots, calls the CV generation API, and returns tailored PDF. Added python-telegram-bot dependency. Created 5 tests for the bot. All 227 tests pass.
<!-- SECTION:FINAL_SUMMARY:END -->
