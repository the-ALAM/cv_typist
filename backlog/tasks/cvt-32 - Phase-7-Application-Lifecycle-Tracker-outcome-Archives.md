---
id: CVT-32
title: 'Phase 7: Application Lifecycle Tracker + /outcome + Archives'
status: Done
assignee:
  - opencode
created_date: '2026-08-02 09:22'
updated_date: '2026-08-03 07:03'
labels:
  - phase-7
  - tracker
  - outcome
  - lifecycle
  - archive
  - medium-priority
dependencies: []
priority: medium
ordinal: 36000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Add application lifecycle tracking: per-application immutable archives + CSV tracker + /outcome command for recording results, drafting follow-ups, thank-you notes, and calibrating fit framework from real outcomes. Based on ai-job-search /outcome + /notion-sync + /gmail-sync patterns.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Application archive structure: documents/applications/{company}_{role}/ with cv.pdf, cover_letter.pdf, job_posting.txt, evaluation.md, outcome.md
- [x] #2 job_search_tracker.csv: company, role, status, date_applied, fit_score, evaluation_verdict, outcome, follow_up_date, notes
- [x] #3 /outcome CLI command: records application result (interview, offer, rejection, silence), archives submitted docs, updates tracker
- [x] #4 Outcome.md format: structured YAML frontmatter + narrative — parseable by /setup for fit framework calibration
- [x] #5 /outcome followup: surfaces open applications >10 days without update, drafts follow-up in user's writing style using only submitted claims (max 2x per app)
- [x] #6 /outcome thank-you: offers thank-you note draft when interview stage recorded
- [x] #7 /setup calibration: after N resolved applications, suggests fit framework weight adjustments based on what actually got interviews
- [x] #8 Security: archives never synced externally; Notion/Gmail sync are one-way read-only views (optional)
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Approved Implementation Plan (2026-08-03)

### Scope
Deliver Phase 7: application lifecycle tracker, /outcome command, archives, follow-up/thank-you drafts, and fit-framework calibration.

### Key Decisions (user-approved)
1. Follow-up/thank-you templates are DETERMINISTIC (no LLM), grounded ONLY in archived materials (submitted CV text read back via pypdf + JD keywords).
2. Max 2 follow-ups per application; count derived from tracker notes (`follow_up_<n> <date>` markers).
3. Calibration SUGGESTS rebalanced weights only; never mutates skill files.
4. Archives (`documents/applications/`) and tracker CSV are gitignored.
5. `evaluation.md` is a structured YAML dump of `JobEvaluation` (parseable by calibration).

### Deliverables / Files
- NEW `src/domain/application.py` — domain models: `ApplicationStatus`, `ApplicationRecord`, `OutcomeEvent`, `FollowUpDraft`, `ThankYouDraft`, `WeightSuggestion`, `CalibrationResult`, `slugify`, constants (`MAX_FOLLOW_UPS`, `FOLLOW_UP_THRESHOLD_DAYS`, `RESOLVED_STATUSES`, `POSITIVE_STATUSES`). Dependency rule: stdlib + pydantic only.
- NEW `src/infra/application_tracker.py` — `ApplicationTracker`: archive dir layout `documents/applications/{company}_{role}/` with `cv.pdf, cover_letter.pdf, job_posting.txt, evaluation.md, outcome.md`; CSV tracker with columns `company, role, status, date_applied, fit_score, evaluation_verdict, outcome, follow_up_date, notes`; read/write/upsert/find.
- NEW `src/infra/outcome.py` — `record_outcome` (archive docs + outcome.md + tracker upsert), `draft_follow_up` (deterministic, grounded in CV text via pypdf, max 2), `draft_thank_you` (interview/offer only), `calibrate` + pure `suggest_weight_changes` (reads archived evaluation.md + resolved tracker outcomes).
- MODIFY `src/entrypoints/cli.py` — add `outcome record|followup|thank-you` subcommands and `setup calibration` (nested typer apps), `--root` default `documents`.
- MODIFY `.gitignore` — add `documents/applications/`, `documents/job_search_tracker.csv`.
- NEW `tests/infra/test_application_tracker.py`, NEW `tests/integration/test_cli_outcome.py`.

### Validation
- `uv run pytest tests/infra/test_application_tracker.py tests/integration/test_cli_outcome.py -v`
- `uv run pytest -x`
- `uv run ruff check src/infra/application_tracker.py src/infra/outcome.py src/domain/application.py src/entrypoints/cli.py`
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Executed 2026-08-03. Delivered all 8 ACs.

Implemented (per approved plan):
- src/domain/application.py — ApplicationStatus, ApplicationRecord, OutcomeEvent, FollowUpDraft, ThankYouDraft, WeightSuggestion, CalibrationResult, slugify, MAX_FOLLOW_UPS=2, FOLLOW_UP_THRESHOLD_DAYS=10, RESOLVED_STATUSES, POSITIVE_STATUSES. Stdlib + pydantic only.
- src/infra/application_tracker.py — ApplicationTracker with archive layout documents/applications/{company}_{role}/ (cv.pdf, cover_letter.pdf, job_posting.txt, evaluation.md, outcome.md), CSV tracker with TRACKER_COLUMNS (company, role, status, date_applied, fit_score, evaluation_verdict, outcome, follow_up_date, notes), read/write/upsert/find, follow-up marker counting via FOLLOW_UP_NOTE_PREFIX in notes.
- src/infra/outcome.py — record_outcome (archives docs + writes outcome.md + tracker upsert), draft_follow_up (deterministic, grounded in archived CV text via pypdf + JD keywords, max 2, threshold 10 days), mark_follow_up_sent, draft_thank_you (interview/offer only), calibrate + suggest_weight_changes (reads archived evaluation.md YAML + resolved tracker outcomes; suggests rebalanced weights only, never mutates skills).
- src/entrypoints/cli.py — added outcome record|followup|thank-you subcommands and setup calibration; --root default documents. Used Annotated[] + typer.Option to keep new code B008-clean.
- .gitignore — added documents/applications/ and documents/job_search_tracker.csv.

Tests added: tests/infra/test_application_tracker.py, tests/infra/test_outcome.py, tests/integration/test_cli_outcome.py (59 new tests). Full suite: uv run pytest -x → 638 passed. New modules ruff-clean; cli.py baseline 36 B008 errors unchanged (no new lint violations from this work).
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
## Phase 7: Application Lifecycle Tracker + /outcome + Archives — Complete

### What changed
Implemented a full application lifecycle tracking subsystem grounded in archived submission materials (no LLM for drafts):

- **Domain** (`src/domain/application.py`): `ApplicationStatus`, `ApplicationRecord`, `OutcomeEvent`, `FollowUpDraft`, `ThankYouDraft`, `WeightSuggestion`, `CalibrationResult`, `slugify`, and constants (`MAX_FOLLOW_UPS=2`, `FOLLOW_UP_THRESHOLD_DAYS=10`, resolved/positive status sets). Stdlib + pydantic only.
- **Infra** (`src/infra/application_tracker.py`): `ApplicationTracker` managing immutable per-application archives at `documents/applications/{company}_{role}/` (`cv.pdf`, `cover_letter.pdf`, `job_posting.txt`, `evaluation.md`, `outcome.md`) and a CSV tracker with the exact columns from AC#2; read/write/upsert/find plus follow-up marker counting from tracker notes.
- **Infra** (`src/infra/outcome.py`): `record_outcome` (archives submitted docs + writes `outcome.md` YAML frontmatter + narrative + tracker upsert), deterministic `draft_follow_up` grounded only in archived CV text (read back via pypdf) and JD keywords, `mark_follow_up_sent`, `draft_thank_you` (interview/offer milestones only), and `calibrate`/`suggest_weight_changes` which reads archived evaluations + resolved outcomes and suggests rebalanced fit-framework weights without ever mutating skill files.
- **CLI** (`src/entrypoints/cli.py`): `outcome record|followup|thank-you` subcommands and `setup calibration` (nested typer apps), `--root` defaulting to `documents`. New option params use `Annotated[]` so this work adds zero new `B008` lint violations.
- **Repo hygiene**: `.gitignore` now excludes `documents/applications/` and `documents/job_search_tracker.csv`, keeping archives local-only (AC#8).

### Tests
Added `tests/infra/test_application_tracker.py`, `tests/infra/test_outcome.py`, and `tests/integration/test_cli_outcome.py` (59 new tests). Full suite: **638 passed** via `uv run pytest -x`. New modules are ruff-clean; cli.py retains only its 36 pre-existing baseline `B008` errors.

### Risks / follow-ups
- Notion/Gmail one-way read-only sync (AC#8 optional) was not implemented — deferred by design.
- Calibration is advisory only; applying suggested weight changes remains a manual/skill-file edit decision.
- Follow-up drafts are intentionally template-driven; they inherit the user's existing voice only insofar as the grounded claims are drawn from the actual submitted CV.
<!-- SECTION:FINAL_SUMMARY:END -->
