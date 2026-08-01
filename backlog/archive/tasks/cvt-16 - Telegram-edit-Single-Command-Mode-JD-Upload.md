---
id: CVT-16
title: 'Telegram: /edit Single-Command Mode & JD Upload'
status: To Do
assignee: []
created_date: '2026-07-20 23:41'
labels:
  - telegram
  - cli-parity
  - ux
dependencies: []
priority: high
ordinal: 20000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Fix Telegram /edit to match CLI parity and add JD file upload / multi-message support.

**Requirements:**

**1. /edit Single-Command Mode (CLI Parity)**
-  works like 
- Shows LLM-parsed operations before confirmation: "I understood: Add experience at Google as Software Engineer (2022-2024)"
- Inline keyboard: [✅ Apply] [❌ Cancel]

**2. JD File Upload**
- Accept document uploads (.txt, .md, .pdf) as job description
- Extract text, send to /quick-generate or /gan-generate
- Show filename confirmation before processing

**3. Multi-Message JD Accumulation**
-  -> enter JD collection mode
- Accumulate text messages until  or 60s timeout
- Combine into single JD, then generate

**4. Progress Notifications**
- Single status message updated in-place (edit_message_text)
- Phases: "📄 Parsing JD..." → "🎯 Scoring experiences..." → "🔄 Iteration 1/5: 72% → 78%" → "📐 Layout fitting..." → "✅ Done"
- Show elapsed time per phase

**5. Error Details**
- Show actual error: "LLM timeout after 30s" not "Generation failed"
- Include actionable hint: "Try --no-gan or increase timeout"

**Implementation:**
- Modify: src/entrypoints/telegram_bot.py
- Add document handler for JD files
- Add ConversationHandler for /jd_start flow
- Add progress callback integration (reuse PhaseTracker + new TelegramProgressCallback)
- Improve error handling in process_job_description()

**Acceptance:**
- /edit "cmd" works identically to CLI --command
- Upload .txt file -> generates tailored CV
- /jd_start -> send 3 messages -> /jd_done -> generates CV
- Progress updates in single message during generation
- Errors show specific failure reason
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 /edit single-command mode works
- [ ] #2 JD file upload (.txt, .md, .pdf) works
- [ ] #3 Multi-message JD accumulation works
- [ ] #4 Progress updates in single message
- [ ] #5 Errors show specific failure details
<!-- AC:END -->
