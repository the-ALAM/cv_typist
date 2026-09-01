---
id: CVT-22.4
title: Evaluation corpus and deterministic quality gates
status: To Do
assignee: []
created_date: '2026-08-31 20:46'
updated_date: '2026-09-01 13:49'
labels:
  - evaluation
  - tests
  - hard-gates
dependencies:
  - CVT-19
  - CVT-21
  - CVT-24
references:
  - src/domain/verification.py
  - src/infra/style_verifier.py
  - src/infra/grounding.py
documentation:
  - >-
    backlog/docs/plans/reliable-cv-generation/doc-7 -
    Reliable-CV-Generation-and-Continuous-Quality-Plan.md
modified_files:
  - src/evals/models.py
  - src/evals/dataset.py
  - src/evals/runner.py
  - src/evals/metrics.py
  - tests/evals/cases
  - tests/evals/test_dataset.py
  - tests/evals/test_runner.py
parent_task_id: CVT-22
priority: high
ordinal: 46000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Create the first shippable slice of the CV generation quality system: a versioned synthetic scenario corpus and deterministic hard-gate runner. This task does not implement live LLM judging feedback memory or prompt promotion.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 A documented scenario schema represents candidate fixture JD requested outputs optimization level deterministic assertions rubric expectations and known traps
- [ ] #2 At least twenty synthetic profile-safe scenarios cover the minimum cases in specification section 5
- [ ] #3 The PR runner executes timeline grounding artifact manifest PDF ATS style and safe-gap hard gates without a live LLM
- [ ] #4 Failures identify scenario gate expected value actual value and relevant run or evidence IDs
- [ ] #5 Runner produces machine-readable JSON and concise Markdown reports
- [ ] #6 Tests prove malformed scenarios are rejected and each hard-gate category can fail independently
- [ ] #7 The corpus and runner execute in CI without reading the real candidate master file
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Read first
Read specification section 5 and hard-gate definitions. Use only synthetic/profile-safe fixtures; never read real `data/master.yaml` in CI.

## Scenario schema
Each case declares ID description synthetic master fixture JD requested outputs optimization level injected as-of deterministic expectations rubric expectations known traps and protected/non-protected status.

## Implementation
1. Add typed case loader with clear validation errors.
2. Add at least 20 minimum scenarios listed in the specification.
3. Reuse timeline grounding safe-gap artifact-manifest PDF/ATS and style checks as deterministic hard gates.
4. Produce per-failure evidence plus aggregate JSON and Markdown reports.
5. Wire the deterministic runner into CI.

## Verification
Test malformed schema each independent hard-gate failure and a fully passing corpus. Confirm no real candidate source is opened.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Rationale review 2026-09-01: KEEP as designed, dependency now correct. All three deps (CVT-19, CVT-21, CVT-24) — with 19/21 done, only CVT-24 blocks it. The task explicitly says it does NOT implement live judging, feedback memory, or prompt promotion — it is purely the deterministic hard-gate corpus and runner. It reuses existing checks (timeline, grounding, style, PDF/ATS, gap, artifact-manifest) that all exist post Wave 0/1, so no new risky machinery. Its genuine value: it is the measuring stick the deferred CVT-20 Phase B and CVT-25 need — neither quality judgment can be trusted without it. Order note: it now unblocks as soon as CVT-24 lands, and doing it before CVT-20 Phase B is the whole point (measure baseline → change core flow → compare). One scope trim: AC #2's "at least twenty synthetic scenarios" is heavy for a first slice; 10-12 well-chosen ones covering all gate categories plus edge cases would deliver the same signal for half the effort — consider starting there.
<!-- SECTION:NOTES:END -->
