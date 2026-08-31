---
id: CVT-23
title: Align Telegram generation editing progress and artifact delivery
status: To Do
assignee: []
created_date: '2026-07-21 00:56'
updated_date: '2026-08-31 20:47'
labels:
  - telegram
  - ux
  - parity
  - progress
dependencies:
  - CVT-20
  - CVT-24
references:
  - src/entrypoints/telegram_bot.py
  - tests/e2e/test_telegram_bot.py
  - 'src/entrypoints/api.py::tailor'
  - 'src/entrypoints/api.py::status'
documentation:
  - >-
    backlog/docs/plans/reliable-cv-generation/doc-7 -
    Reliable-CV-Generation-and-Continuous-Quality-Plan.md
  - docs/system-features.md
  - data/master.yaml
modified_files:
  - src/entrypoints/telegram_bot.py
  - src/application/jd_ingestion.py
  - src/application/progress.py
  - src/entrypoints/api.py
  - tests/e2e/test_telegram_bot.py
  - tests/application/test_jd_ingestion.py
priority: high
ordinal: 5000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Make Telegram a first-class adapter over the unified application package workflow. Users must be able to paste upload or compose long JDs edit the canonical profile with confirmation observe progress and receive all requested artifacts or an actionable failure.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Raw JD text is acknowledged within one second and starts the standard async generation workflow
- [ ] #2 Text and Markdown document uploads are supported with filename size and character-count feedback
- [ ] #3 Multi-message JD collection supports /jd_start /jd_done and /cancel and enforces the sanitized API length limit
- [ ] #4 PDF JD upload is advertised only if bounded local extraction is implemented and tested otherwise the bot gives a clear supported-format message
- [ ] #5 /edit <instruction> immediately previews structured operations and writes canonical data/master.yaml only after confirmation through the master service
- [ ] #6 Progress updates edit one status message and reflect structured API job phases rather than estimated hard-coded stages
- [ ] #7 Completion sends cv.pdf and each requested Markdown or PDF companion artifact and includes the run ID
- [ ] #8 User-facing errors include a safe category and next action while technical details remain in logs and run diagnostics
- [ ] #9 Cancellation stops polling and requests cancellation where supported without corrupting a run directory
- [ ] #10 Telegram and CLI select the same source IDs and outputs for the same master JD config and model in parity tests
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Read first
Read specification section 4 Telegram. The canonical editable source is `data/master.yaml`; the markdown profile is deprecated. The Telegram file is already large so move reusable ingestion/progress behavior into small application services.

## Implementation approach
1. Make Telegram use the unified async API/use case and `default_master_path()`.
2. Implement safe JD collection for raw text `.txt` and `.md`; enforce size/character limits and sanitize at the shared choke point. Add PDF only with bounded extraction and tests.
3. Add `/jd_start` `/jd_done` and `/cancel` states with accumulated character feedback.
4. Rework `/edit` command arguments to show structured diffs and persist confirmed operations through the canonical master YAML service with provenance/audit semantics.
5. Poll structured async job progress and edit one status message while handling Telegram rate/unchanged-message errors.
6. Resolve the run manifest and send requested artifacts.
7. Map internal errors to stable safe categories with run ID correlation.
8. Test handler order state transitions cancellation progress partial packages edits and CLI parity.

## Verification
Run Telegram E2E tests with mocked API and a local API smoke run covering long JD unsupported file provider failure partial package edit confirmation and cancellation.

## Risks
Ordinary text/file flows are primary because commands have limits. Never expose credentials or stack traces. Preserve handler precedence.
<!-- SECTION:PLAN:END -->
