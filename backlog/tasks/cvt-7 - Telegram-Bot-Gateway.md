---
id: CVT-7
title: Telegram Bot Gateway
status: Done
assignee: []
created_date: '2026-07-19 18:07'
updated_date: '2026-07-19 20:45'
labels: []
dependencies: []
references:
  - src/entrypoints/api.py
  - src/application/pipeline.py
modified_files:
  - src/entrypoints/api.py
  - src/entrypoints/telegram_bot.py
  - tests/e2e/test_api_quick_generate.py
  - tests/e2e/test_telegram_bot.py
ordinal: 7000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Create a Telegram bot that accepts job description text or screenshots, calls the CV generation API, and returns a tailored PDF to the user.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Add POST /quick-generate endpoint using default master+config, returning X-Job-Id header
- [ ] #2 Fix process_job_description to call /quick-generate and handle PDF bytes + X-Job-Id
- [ ] #3 Add GET /download/{job_id} endpoint to re-download past PDFs from history
- [ ] #4 Add /history command to Telegram bot showing past generations with inline keyboard
- [ ] #5 Store generation metadata in context.user_data per chat (job_id, timestamp, jd_preview)
- [ ] #6 Handle errors gracefully (API down, invalid JD, timeout, stale job_id)
- [ ] #7 Update /help text
- [ ] #8 Tests for /quick-generate endpoint
- [ ] #9 Tests for /download/{job_id} endpoint
- [ ] #10 Tests for /history command
- [ ] #11 Tests for user_data history tracking
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
All three additions from the postmortem are now in scope:

1. **POST /quick-generate** — simplified endpoint using default master+config + returns X-Job-Id
2. **GET /download/{job_id}** — re-download past PDFs from history directory
3. **/history command** — Telegram bot lists past generations with inline keyboard for re-download

Multiple generations in a session are now tracked via context.user_data['history'], and users can browse and re-download past CVs.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Implemented Telegram Bot Gateway (CVT-7):

**API changes** (`src/entrypoints/api.py`):
- Added `POST /quick-generate` — simplified endpoint that loads default master+config from `data/` YAML files and returns PDF bytes with `X-Job-Id` and `X-Page-Count` headers
- Added `GET /download/{job_id}` — serves previously generated PDFs from `output/history/`
- Added `QuickGenerateRequest` Pydantic model

**Bot changes** (`src/entrypoints/telegram_bot.py`):
- Rewrote `process_job_description` to call `/quick-generate` instead of `/generate`, extract `X-Job-Id` from headers, and store entry in `context.user_data['history']`
- Added `/history` command with inline keyboard download buttons
- Added `history_callback` handler for button presses (calls `/download/{job_id}`)
- Updated `/help` text to include `/history` and remove photo/screenshot mentions
- Registered new handlers in `main()`

**New tests** (`tests/e2e/test_api_quick_generate.py` — 6 tests):
- `POST /quick-generate` returns PDF bytes with headers, writes history, validates request
- `GET /download/{job_id}` serves existing PDF, returns 404 for missing job, routes exist

**Updated tests** (`tests/e2e/test_telegram_bot.py` — 6 new tests):
- `/history` with empty history, with entries
- Callback handler for download button
- User_data history tracking in process_job_description
- Help text mentions /history

All 261 tests pass.
<!-- SECTION:FINAL_SUMMARY:END -->
