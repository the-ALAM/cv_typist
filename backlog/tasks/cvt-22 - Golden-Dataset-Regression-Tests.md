---
id: CVT-22
title: Build automated agentic evaluation feedback and learning flywheel
status: To Do
assignee: []
created_date: '2026-07-21 00:56'
updated_date: '2026-09-01 23:25'
labels:
  - evaluation
  - agentic-testing
  - feedback
  - learning
dependencies:
  - CVT-19
  - CVT-20
  - CVT-21
  - CVT-24
  - CVT-25
references:
  - tests/infra/test_job_evaluator.py
  - tests/integration/test_cli_evaluate.py
  - src/domain/verification.py
  - src/domain/review.py
documentation:
  - >-
    backlog/docs/plans/reliable-cv-generation/doc-7 -
    Reliable-CV-Generation-and-Continuous-Quality-Plan.md
  - docs/system-features.md
  - skills/README.md
modified_files:
  - src/evals/models.py
  - src/evals/dataset.py
  - src/evals/runner.py
  - src/evals/metrics.py
  - src/evals/storage.py
  - src/evals/feedback.py
  - src/evals/learning.py
  - src/evals/report.py
  - tests/evals/cases
  - tests/evals/test_runner.py
  - tests/evals/test_feedback.py
  - tests/evals/test_promotion.py
priority: high
ordinal: 7000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Create a versioned quality system that sends representative JDs through standard and optimize modes checks deterministic truth and application quality captures failures and user corrections and proposes evaluated prompt or configuration improvements. The flywheel must be controlled auditable and reversible rather than self-modifying production prompts.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 All four child tasks CVT-22.4 CVT-22.1 CVT-22.2 and CVT-22.3 meet their acceptance criteria
- [ ] #2 A versioned corpus contains at least twenty scenarios covering the linked specification
- [ ] #3 PR evaluation runs deterministic hard gates and mocked LLM contracts
- [ ] #4 Live comparison records model prompt telemetry and uses blinded pairwise evidence-backed judgments
- [ ] #5 Feedback events capture accepted rejected edited rated and reported-error outcomes
- [ ] #6 Confirmed candidate factual corrections update data/master.yaml with provenance and audit metadata
- [ ] #7 System-learning proposals cite recurring failures and never self-promote
- [ ] #8 Promotion requires hard gates aggregate improvement protected-scenario tolerance and human approval
- [ ] #9 Prompt skill and config versions are recorded and rollback is operational
- [ ] #10 The same model is not the sole generator and judge for promotion decisions
- [ ] #11 Reports show wins losses regressions latency call counts and failure clusters
- [ ] #12 Evaluation and feedback stores containing personal data are excluded from version control by default
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Execution Plan (revised 2026-09-02)

### Sequence
1. **CVT-22.1** — Live LM Studio comparison (depends on CVT-22.4 done)
2. **CVT-25** — Adversarial critic skill (depends on CVT-22.1, decoupled from CVT-22.1)
3. **CVT-22.2** — Immutable feedback + memory (depends on CVT-24 done)
4. **CVT-22.3** — Learning proposals + promotion (depends on CVT-22.1, CVT-22.2)
5. **CVT-22** — Close parent, verify all 12 ACs

### Critical Path
CVT-22.1 → CVT-25 → CVT-22.3 → CVT-22 close

### Parallel Work
CVT-3, CVT-37, CVT-5 are independent and can run alongside the flywheel phases.

### Key Decisions
- CVT-25 decoupled from CVT-22.1: the live runner's judge doesn't need the adversarial critic
- CVT-25 added to sequence: optimizer needs the measuring stick (CVT-22.4 + CVT-22.1) to validate quality
- Storage for feedback: JSONL append-only (simplest, gitignored)
- Shadow mode for proposals: separate eval pass, not inline with production
<!-- SECTION:PLAN:END -->
