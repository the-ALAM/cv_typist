---
id: CVT-3
title: Progress Feedback for Long-Running Operations
status: Done
assignee:
  - Sisyphus-Junior
created_date: '2026-07-19 16:30'
updated_date: '2026-09-02 03:05'
labels: []
dependencies: []
modified_files:
  - src/entrypoints/cli.py
  - src/entrypoints/api.py
  - src/entrypoints/telegram_bot.py
  - src/infra/progress.py
  - tests/integration/test_cli_progress.py
  - tests/integration/test_api_sse.py
  - tests/integration/test_entrypoint_wiring.py
  - tests/integration/test_telegram_feedback.py
priority: low
ordinal: 3000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
AI-powered operations (ingestion, selection, enhancement) can take 10-60 seconds with no feedback. Add:\n- Progress bars or spinners for CLI operations\n- Streaming status updates for API /tailor endpoint\n- Better error messages with actionable suggestions
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 CLI shows progress bars for multi-step AI operations
- [x] #2 API /tailor endpoint streams status updates via SSE
- [x] #3 Timeout errors suggest checking API key or network
- [x] #4 Rate-limit errors suggest retry with backoff
- [x] #5 Tests verify progress callback/streaming behavior
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Extend `PhaseTracker` with a transport-neutral callback that emits phase start/completion/failure and LLM lifecycle events while preserving CLI output and `--quiet` behavior.
2. Add an in-process typed API job/event seam: attach a callback-enabled tracker to each `/tailor` and `/quick-tailor` pipeline execution, retain bounded event history, expose `/events/{job_id}` as standards-compliant SSE with replay, heartbeat, and terminal closure, and preserve polling/download routes.
3. Centralize actionable timeout/rate-limit hints in the entrypoint surface and apply them to CLI fallback notices, API job errors, and Telegram API-error messages.
4. Wire wave-1 optimization through `TailoredConfig.optimization_level` in CLI `--optimize`, API request fields, and Telegram persisted settings, constructing the committed optimizer in each real pipeline factory.
5. Add thin CLI and Telegram feedback adapters over `FeedbackService`/`JsonlFeedbackStore`, including structured correction preview and explicit confirm/reject semantics against configurable paths.
6. Add offline integration coverage for progress callbacks, SSE replay/terminal behavior, optimization propagation, feedback event/correction recording, and Telegram latest-run feedback.
7. Run targeted and full pytest suites, Ruff, security guards, and manual CLI/API surface checks; then record AC evidence and finalize CVT-3.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Staleness review 2026-09-01: /tailor endpoint in src/entrypoints/api.py already returns a JobStatusResponse and has /status/{job_id} + /download/{job_id}; job model is async already, so SSE streaming (AC #2) is a natural extension, not new architecture. CLI progress (AC #1): generation is now a pipeline with JD parse → facts → selection → drafting → review → verify; adding Typer progress callbacks is still incremental work. Timeout/rate-limit error hints (AC #3/#4) may be partially covered by LiteLLM error mapping — verify before scoping. Still valid but Low; candidate to fold into CVT-23 (Telegram progress parity) since both are "progress feedback" work.

Implemented callback-capable `PhaseTracker` events and replayable per-job SSE streams. API pipeline copies isolate progress trackers between concurrent jobs; event publishing crosses the background-task thread boundary with `loop.call_soon_threadsafe`.

Wired committed CVT-25 `ApplicationOptimizer` and shared `optimization_level` contract into CLI, API, and Telegram. Wired committed CVT-22.2 feedback service/store into CLI and Telegram, including explicit correction preview confirmation/rejection.

Verification: `uv run pytest tests/integration/ tests/unit/ -q` passed 103 tests; `uv run pytest tests/ -q --ignore=tests/benchmarks` passed 957 tests; requested Ruff command passed; `python3 tools/security_guards.py` passed. Manual CLI help and FastAPI TestClient SSE usage passed. LSP diagnostics could not run because basedpyright is not installed and installation was previously declined.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Implemented CVT-3 progress feedback across entrypoints and completed wave-1 optimizer/feedback wiring.

- Extended `PhaseTracker` with transport-neutral stage and LLM lifecycle callbacks while preserving terminal output and quiet mode.
- Added `GET /events/{job_id}` SSE with event replay, live thread-safe delivery, event IDs, retry hints, heartbeats, and clean terminal closure for completion/error/cancellation. Existing polling and download endpoints remain compatible.
- Added centralized actionable timeout and rate-limit guidance used by CLI, API job failures, and Telegram.
- Added CLI `--optimize`, API `optimization_level`, and Telegram optimize setting, all flowing into `TailoredConfig.optimization_level`; real pipeline factories construct the committed optimizer.
- Added CLI and Telegram feedback recording against run IDs plus structured correction preview and explicit confirm/reject flows using the committed service/store.
- Added offline integration tests for progress callbacks, SSE, optimizer propagation, feedback events/corrections, and Telegram latest-run behavior.

Verification: 103 integration/unit tests passed, 957 full non-benchmark tests passed, Ruff passed on all requested files, and security guards passed. Manual CLI and SSE surface checks also passed.
<!-- SECTION:FINAL_SUMMARY:END -->
