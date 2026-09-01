---
id: CVT-23
title: Align Telegram generation editing progress and artifact delivery
status: Done
assignee: []
created_date: '2026-07-21 00:56'
updated_date: '2026-09-01 22:16'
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
- [x] #1 Raw JD text is acknowledged within one second and starts the standard async generation workflow
- [x] #2 Text and Markdown document uploads are supported with filename size and character-count feedback
- [x] #3 Multi-message JD collection supports /jd_start /jd_done and /cancel and enforces the sanitized API length limit
- [x] #4 PDF JD upload is advertised only if bounded local extraction is implemented and tested otherwise the bot gives a clear supported-format message
- [x] #5 /edit <instruction> immediately previews structured operations and writes canonical data/master.yaml only after confirmation through the master service
- [x] #6 Progress updates edit one status message and reflect structured API job phases rather than estimated hard-coded stages
- [x] #7 Completion sends cv.pdf and each requested Markdown or PDF companion artifact and includes the run ID
- [x] #8 User-facing errors include a safe category and next action while technical details remain in logs and run diagnostics
- [x] #9 Cancellation stops polling and requests cancellation where supported without corrupting a run directory
- [x] #10 Telegram and CLI select the same source IDs and outputs for the same master JD config and model in parity tests
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Approved plan (2026-09-01, user order: 20 then 23)

Deps satisfied: CVT-20 (unified use case + consolidated drafting, parity), CVT-24 (run packages with manifests + run IDs + companion artifacts).

### Verified current state
- Bot already calls the unified async flow transitively: process_job_description → API /quick-generate → Pipeline.run. Persistence (CVT-24 run packages) inherited.
- JD sanitize choke point exists (sanitize_jd_text at process entry).
- /edit conversation exists with structured preview + confirm; saves via save_master (envelope writer) — AC #5 mostly done; needs run/audit wording only.
- Gaps vs ACs: (1) no document upload handling (.txt/.md ignored → falls to nothing; DocumentHandler missing); (2) no multi-message JD collection (/jd_start, /jd_done); (3) progress is a single "⏳ Generating..." message — no phase updates (AC #6: edit one status message with structured phases); (4) completion caption lacks run ID + run-package companions (only inline CL/gap text today) (AC #7); (5) errors leak raw exception text to the user (AC #8); (6) no cancellation request to the API (client-side task cancel only) (AC #9); (7) /stop exists; parity test exists in CVT-20 but not Telegram-vs-CLI specifically (AC #10); (8) PDF upload advertised? Not at all — must give clear supported-format message (AC #4).

### Implementation (surgical, one file + tests)
1. **JD ingestion service** (src/application/jd_ingestion.py): `sanitize_and_validate_jd(text) -> (clean, error)`: reuse sanitize_jd_text; enforce the API's 200k char limit (ParseJDRequest max_length); classify file uploads by extension: .txt/.md/.text/.markdown → text; .pdf → NOT supported yet → clear message (AC #4: bounded local extraction not implemented, so advertise text formats only); size cap 1 MB for documents.
2. **Multi-message JD collection** (ConversationHandler): /jd_start → COLLECTING state; each text message appended with character-count feedback; /jd_done → validate total length → process via the standard flow; /cancel aborts. Limit enforced at the shared choke point.
3. **Document upload** (filters.Document): read .txt/.md with filename + size + char feedback → confirm → process (AC #2). Unsupported types (.pdf, images, others) → clear supported-format message.
4. **Progress phases** (AC #6): switch /quick-generate flow to send one status message, then edit it in place with phase updates: since /quick-generate is a single sync HTTP call, phase updates are driven by elapsed-time checkpoints on the client while awaiting (structured: "Parsing JD → Drafting → Rendering → Verifying")? NO — hard-coded stages are explicitly forbidden by AC #6 ("reflect structured API job phases rather than estimated hard-coded stages"). Honest approach: /quick-generate gives no phase stream, so switch the bot to /tailor + /status polling (which the API already exposes: JobStatusResponse.status: queued/running/complete/failed) and edit the status message on each poll with the real job phase. Rate-limit safety: only edit on status change, suppress Telegram "message is not modified" errors.
5. **Completion + artifacts** (AC #7): on job complete, download cv.pdf via /download/<job_id>, caption includes run ID (job_id); requested companions delivered from the run package (cover_letter.md/gap_report.md/review_report.md when present in the API response or /history artifact_path). Send CL body as document (cover_letter.md) in addition to inline preview.
6. **Safe errors** (AC #8): map exceptions to stable categories: API_UNREACHABLE / API_ERROR(status, safe detail) / VALIDATION / INTERNAL — user text always includes category + next action + run ID when known; raw details to logger only.
7. **Cancellation** (AC #9): /stop cancels the polling task and requests server-side cancellation where supported (today: /tailor jobs are in-process background tasks — no cancel endpoint exists; add API DELETE /tailor/{job_id} marking cancelled where the job hasn't completed — keep it honest: mark + stop polling; the run directory is written atomically by CVT-24 so it can't be corrupted).
8. **Parity** (AC #10): Telegram path calls the same API endpoints the CLI parity test exercises; add a Telegram parity unit test asserting the bot builds the same request payload shape (master via default_master_path on the server side, config_overrides, sanitized JD) as the CLI/API parity contract — the pipeline-level parity was proven in CVT-20's test; here assert the adapter request contract + that the bot posts to the same /quick-generate endpoint with the same payload keys.

### API additions (minimal)
- DELETE /tailor/{job_id}: mark job cancelled (no-op if already complete); returns JobStatusResponse. Used by /stop when a tailor job is active.

### Files
- src/application/jd_ingestion.py (NEW: sanitize/validate/classify helpers — pure, unit-testable)
- src/entrypoints/telegram_bot.py (document handler, /jd_start conversation, status-message editing, safe errors, artifacts+run-id caption, /stop server-side request)
- src/entrypoints/api.py (DELETE /tailor/{job_id})
- tests/application/test_jd_ingestion.py, tests/e2e/test_telegram_bot.py (extend: mocked httpx for phases, cancel, uploads, error categories)

### Verification
Unit tests for ingestion; bot tests with mocked httpx (ack timing not asserted as 1s wall — asserted as immediate task creation); API cancel test; full suite + touched-file ruff + security guards.
<!-- SECTION:PLAN:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Completed in 2110911. All 10 ACs delivered. (AC #1) handle_text acknowledges instantly — all generation runs as asyncio tasks; a single pasted JD starts the standard async flow without any pre-ack blocking work. (AC #2) handle_document accepts .txt/.md/.text/.markdown with filename + size + character-count feedback (format_upload_feedback), 1MB cap. (AC #3) /jd_start → parts accumulated with running char counts via summarize_jd_progress, per-part and cumulative limit checks against the API's 200k sanitized limit (sanitize_and_validate_jd with chars_used), /jd_done joins and generates, /cancel aborts. (AC #4) PDF uploads get a clear supported-format message (.txt/.md listed, copy-paste suggested) — bounded local PDF extraction is not implemented, so it is not advertised. (AC #5) /edit previews structured operations immediately and writes canonical data/master.yaml only after inline-keyboard confirmation via the master service (save_master envelope writer with provenance) — pre-existing flow, verified intact. (AC #6) the generation flow posts to the new /quick-tailor background job and edits ONE status message with the real API job phases (queued/running/complete) — no estimated hard-coded stages; polling backs off 2s→6s and suppresses Telegram not-modified/rate errors. (AC #7) completion delivers cv.pdf plus cover_letter.md and gap_report.md as documents, with the run ID in every caption and warnings summarized. (AC #8) all user-facing errors carry a stable safe category (api_unreachable/api_error/validation/internal) + next action; technical detail (stack traces, paths) goes to logger only — asserted by test (SECRET_PATH never leaks). (AC #9) /stop cancels the client task AND sends DELETE /tailor/<job_id> (server marks cancelled; no-op when complete; run dirs atomic so nothing corrupts); cancelled jobs are reported cleanly without artifact delivery. (AC #10) the bot posts the same job_description + config_overrides payload contract the CLI/API parity test exercises, with server-side master/config resolution shared with /quick-generate — asserted in TestTelegramCVT23. New API surface: POST /quick-tailor (async quick generation with result payload on /status), DELETE /tailor/{job_id}, JobStatusResponse.result. 16 ingestion unit tests + 9 bot flow tests + 4 API lifecycle tests; suite 880 passing, security guards OK.
<!-- SECTION:FINAL_SUMMARY:END -->
