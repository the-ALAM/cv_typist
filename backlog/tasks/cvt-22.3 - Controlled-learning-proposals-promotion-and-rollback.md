---
id: CVT-22.3
title: Controlled learning proposals promotion and rollback
status: To Do
assignee: []
created_date: '2026-08-31 20:46'
updated_date: '2026-08-31 20:47'
labels:
  - learning
  - promotion
  - rollback
dependencies:
  - CVT-22.1
  - CVT-22.2
references:
  - skills/README.md
documentation:
  - >-
    backlog/docs/plans/reliable-cv-generation/doc-7 -
    Reliable-CV-Generation-and-Continuous-Quality-Plan.md
modified_files:
  - src/evals/learning.py
  - src/evals/promotion.py
  - src/evals/versions.py
  - src/evals/report.py
  - tests/evals/test_learning.py
  - tests/evals/test_promotion.py
parent_task_id: CVT-22
priority: medium
ordinal: 45000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Turn clusters of repeated evaluation failures into versioned improvement proposals and evaluate them in shadow mode. Promotion requires hard gates aggregate quality gain protected-scenario tolerance and explicit human approval; rollback must be operational and auditable.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Failures are classified into date fact grounding selection/order copy layout interface persistence provider and timeout categories
- [ ] #2 Improvement proposals cite supporting run IDs and identify the affected code skill prompt rubric or config
- [ ] #3 Candidate versions run in shadow mode without replacing user-visible production output
- [ ] #4 Promotion is blocked when any hard gate fails aggregate quality does not improve or a protected scenario exceeds regression tolerance
- [ ] #5 Promotion requires explicit human approval and records old and new version hashes
- [ ] #6 Rollback restores the prior active version and subsequent generation manifests record that version
- [ ] #7 Tests cover blocked promotion approved promotion interrupted promotion rollback and repeated rollback
- [ ] #8 Proposal and promotion reports include evidence regressions and a clear recommended decision
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Read first
Read specification Failure Loop and consume reports/events from CVT-22.1 and CVT-22.2.

## Implementation
1. Classify and cluster repeated failures with supporting run IDs.
2. Produce immutable versioned improvement proposals naming affected prompt/skill/code/config.
3. Execute candidate versions in shadow mode through the established evaluation runner.
4. Gate promotion on hard gates aggregate gain protected-scenario tolerance and explicit approval.
5. Record active/previous version hashes and implement rollback.
6. Ensure manifests record promoted or rolled-back versions.

## Verification
Test blocked approved interrupted and repeated promotions plus operational rollback where the next generation uses the restored version.
<!-- SECTION:PLAN:END -->
