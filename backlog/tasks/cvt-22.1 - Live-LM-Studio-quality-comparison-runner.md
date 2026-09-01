---
id: CVT-22.1
title: Live LM Studio quality comparison runner
status: To Do
assignee: []
created_date: '2026-08-31 20:46'
updated_date: '2026-09-01 23:24'
labels:
  - evaluation
  - lmstudio
  - quality
dependencies:
  - CVT-22.4
references:
  - src/infra/llm.py
  - skills/README.md
documentation:
  - >-
    backlog/docs/plans/reliable-cv-generation/doc-7 -
    Reliable-CV-Generation-and-Continuous-Quality-Plan.md
modified_files:
  - src/evals/live_runner.py
  - src/evals/judge.py
  - src/evals/report.py
  - tests/evals/test_live_runner.py
  - tests/evals/test_judge.py
parent_task_id: CVT-22
priority: medium
ordinal: 43000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Add live-model smoke and pairwise quality comparison on top of the deterministic evaluation corpus. Use configurable LM Studio models such as gpt-oss-20b while preventing one model from being the sole judge of its own output.

**Note:** CVT-25 (adversarial critic) dependency removed 2026-09-02 — the live runner's judge is independent. CVT-25 is now sequenced as a separate task after the core flywheel.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 A local smoke command runs three to five chosen scenarios through a configurable LM Studio model and records model provider prompt hashes latency retries and call counts
- [ ] #2 A full command compares baseline candidate and optimize outputs with pairwise randomized ordering and hidden model identity
- [ ] #3 Judge output cites artifact evidence for every rubric decision and is rejected when evidence is missing
- [ ] #4 Promotion-quality reports combine hard gates with requirement coverage evidence specificity ordering narrative seniority breadth clarity redundancy and gap-report usefulness
- [ ] #5 The same model is not accepted as the sole generator and judge for a promotion decision
- [ ] #6 Reports show wins losses ties regressions latency call counts and available cost data
- [ ] #7 Live tests are opt-in and mocked contract tests run in CI
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Read first
Read specification section 5 and CVT-22.4 outputs. This task consumes the versioned corpus and hard-gate reports; it does not redefine them.

## Implementation
1. Add an opt-in local smoke runner for selected scenarios and configurable LM Studio provider/model.
2. Persist run/model/prompt hashes and telemetry through the shared run models.
3. Implement blinded pairwise comparison with randomized side ordering and evidence-citing rubric output.
4. Reject unsupported judge conclusions and prevent same-model-only promotion decisions.
5. Generate Markdown and JSON comparison reports.

## Verification
CI runs judge contract tests only. Manually run 3–5 LM Studio scenarios with gpt-oss-20b and record results in task notes.
<!-- SECTION:PLAN:END -->
