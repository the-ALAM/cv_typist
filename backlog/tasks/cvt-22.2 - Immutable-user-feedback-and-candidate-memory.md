---
id: CVT-22.2
title: Immutable user feedback and candidate memory
status: In Progress
assignee:
  - Sisyphus-Junior
created_date: '2026-08-31 20:46'
updated_date: '2026-09-02 00:51'
labels:
  - feedback
  - memory
  - profile
dependencies:
  - CVT-24
references:
  - src/domain/services/master_profile_service.py
  - src/infra/master_yaml.py
  - data/master.yaml
documentation:
  - >-
    backlog/docs/plans/reliable-cv-generation/doc-7 -
    Reliable-CV-Generation-and-Continuous-Quality-Plan.md
modified_files:
  - src/evals/feedback.py
  - src/evals/storage.py
  - src/domain/feedback.py
  - src/domain/services/master_profile_service.py
  - tests/evals/test_feedback.py
  - tests/integration/test_candidate_feedback.py
parent_task_id: CVT-22
priority: medium
ordinal: 44000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Capture user reactions and corrections as immutable local feedback events. Confirmed factual corrections may update canonical data/master.yaml through the master service with provenance; system-quality feedback remains separate and does not directly change prompts.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Feedback events support accepted rejected edited rated and reported-error outcomes linked to run artifact and optional target path
- [x] #2 Feedback storage is append-only or otherwise immutable and is excluded from version control by default
- [ ] #3 CLI and Telegram adapters can record a rating rejection acceptance correction or error against a run ID
- [x] #4 Candidate factual corrections show a structured preview and require explicit confirmation before write
- [x] #5 Confirmed candidate corrections update canonical data/master.yaml through the master service and preserve provenance and audit metadata
- [x] #6 System-quality feedback never directly modifies candidate facts prompts skills or production config
- [x] #7 Tests cover concurrent events invalid run references confirmation rejection and audit reconstruction
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Read first
Read specification Feedback Events and inspect canonical `data/master.yaml` write/provenance services.

## Implementation
1. Add immutable feedback domain events and append-only local storage.
2. Add run/artifact validation and concurrency-safe appends.
3. Add transport-neutral feedback service; CLI/Telegram adapters remain thin.
4. Route candidate factual corrections through preview confirmation and canonical master service.
5. Keep system-quality events separate from candidate facts.

## Verification
Test storage immutability concurrency invalid references confirmation rejection and provenance/audit reconstruction. Confirm feedback data is gitignored.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Implemented the core on `feat/eval-flywheel` within the assigned ownership surface. Candidate feedback and system-quality signals use separate frozen Pydantic event types, making corrections impossible on system-quality events. `JsonlFeedbackStore` validates exactly one typed run manifest, validates optional artifact paths, serializes schema-versioned JSONL, and uses a lockfile plus `O_APPEND` under `fcntl` for concurrent append integrity. `FeedbackService` builds previews, requires an explicit confirm/reject decision, validates the run before writes, routes confirmed changes through `MasterProfileService`, atomically saves the envelope, then appends the linked event. Candidate provenance is set to `user_confirmed`; immutable event audit metadata carries actor, run ID, and feedback event ID. AC #3 remains intentionally unchecked because CLI and Telegram adapters are assigned to the later entry-point agent.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
## Core feedback and candidate memory

- Added immutable, schema-versioned candidate feedback and structurally separate system-quality event models.
- Added a concurrency-safe append-only JSONL store under `output/feedback/`, with typed manifest/run validation, artifact validation, integrity checking on reads, and no update/delete/rewrite API.
- Added a transport-neutral feedback service with structured previews and explicit confirm/reject decisions.
- Extended `MasterProfileService` with narrow dotted-path correction support for identity and experience facts/bullets. Confirmed corrections produce a new validated envelope, preserve all other fields, update `user_confirmed` provenance and envelope update time, and link actor/audit data through the immutable feedback event.
- Added offline unit and integration tests using only `tmp_path`; no test reads or writes real `data/master.yaml`.

Verification: 13 required focused tests pass; 77 focused plus master-profile regression tests pass; Ruff passes on all assigned Python files; 16 security guard tests pass; `git check-ignore -v output/feedback/events.jsonl` resolves to the explicit `output/feedback/` rule; a manual temporary-data driver confirmed preview -> confirmed write -> provenance -> event reconstruction. LSP diagnostics could not run because basedpyright is not installed and prior installation was declined.

AC #3 remains deferred by design to the separately assigned CLI/Telegram entry-point agent, so the task remains In Progress.
<!-- SECTION:FINAL_SUMMARY:END -->
