---
id: CVT-18
title: 'Telegram: JD Upload, Multi-Message & Progress'
status: To Do
assignee: []
created_date: '2026-07-20 23:41'
labels:
  - telegram
  - ux
  - jd
dependencies: []
priority: high
ordinal: 22000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Fix Telegram bot JD handling and add progress notifications.

**Requirements:**
1. **JD File Upload**: Accept .txt, .md, .pdf documents as JD
2. **Multi-Message JD**: /jd_start -> accumulate messages -> /jd_done (or 60s timeout) -> generate
3. **Progress Notifications**: Edit single status message with phases:
   - "🔄 Parsing JD..."
   - "🔄 Scoring experiences..."
   - "🔄 GAN Iteration 1/5: Critic 72% → Generator → 78%"
   - "🔄 Fitting layout..."
   - "🔄 Rendering PDF..."
   - "✅ Done!" (then send PDF)

4. **Error Details**: Show actual error ("LLM timeout after 30s" not "Generation failed")
5. **/edit Single-Command**: /edit "Add experience at Google as SWE" (parity with CLI)

**Implementation:**
- Modify: src/entrypoints/telegram_bot.py
- Add document handler for JD files
- Add ConversationHandler for multi-message JD
- Add progress callback using edit_message_text
- Improve error handling in process_job_description
- Add single-command /edit mode

**Acceptance:**
- Send .txt file -> generates CV
- Multi-message JD works
- Progress updates in single message
- Errors show details
- /edit "cmd" works like CLI
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 JD file upload works
- [ ] #2 Multi-message JD works
- [ ] #3 Progress updates in single message
- [ ] #4 Errors show actual details
- [ ] #5 /edit single-command works
<!-- AC:END -->
