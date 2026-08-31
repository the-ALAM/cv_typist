---
id: CVT-22.2
title: Immutable user feedback and candidate memory
status: To Do
assignee: []
created_date: '2026-08-31 20:46'
updated_date: '2026-08-31 20:47'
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
- [ ] #1 Feedback events support accepted rejected edited rated and reported-error outcomes linked to run artifact and optional target path
- [ ] #2 Feedback storage is append-only or otherwise immutable and is excluded from version control by default
- [ ] #3 CLI and Telegram adapters can record a rating rejection acceptance correction or error against a run ID
- [ ] #4 Candidate factual corrections show a structured preview and require explicit confirmation before write
- [ ] #5 Confirmed candidate corrections update canonical data/master.yaml through the master service and preserve provenance and audit metadata
- [ ] #6 System-quality feedback never directly modifies candidate facts prompts skills or production config
- [ ] #7 Tests cover concurrent events invalid run references confirmation rejection and audit reconstruction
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
