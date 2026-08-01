---
id: CVT-23
title: 'Telegram/CLI Parity: /edit Single-Command, JD Upload, Progress'
status: To Do
assignee: []
created_date: '2026-07-21 00:56'
labels:
  - telegram
  - cli
  - ux
  - parity
dependencies: []
priority: high
ordinal: 27000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Fix Telegram to match CLI capabilities and add missing UX.

**Requirements:**
- /edit "command" single-command mode (like CLI --command)
- Show LLM-parsed operations before confirmation
- JD file upload (.txt, .md, .pdf) -> extract text -> generate
- Multi-message JD: /jd_start -> accumulate -> /jd_done
- Progress updates: single message edited in-place with phases
- Errors show actual failure (not generic)

**Implementation:**
- Modify: src/entrypoints/telegram_bot.py
- Add document handler, ConversationHandler for JD accumulation
- Progress callback integration with PhaseTracker
- Better error propagation from API

**Acceptance:**
- /edit "Add experience at Google..." works like CLI
- Upload .txt JD -> generates CV
- /jd_start + 3 messages + /jd_done -> generates CV
- Progress: "Parsing JD..." -> "Selecting experiences..." -> "Rendering..." -> "Done"
- Errors: "LLM timeout after 30s" not "Generation failed"
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 /edit single-command works
- [ ] #2 JD file upload works
- [ ] #3 Multi-message JD works
- [ ] #4 Progress updates in single message
- [ ] #5 Errors show actual failure
<!-- AC:END -->
