---
id: CVT-44
title: Reconcile PDF verification and artifact failure tests with runtime contracts
status: To Do
assignee: []
created_date: '2026-12-19T00:36:24Z'
labels:
  - reliability
  - verification
  - tests
dependencies:
  - CVT-43
references:
  - src/infra/verifier.py
  - src/infra/run_artifacts.py
  - tests/infra/test_verifier.py
  - tests/infra/test_run_artifacts.py
priority: high
type: bug
ordinal: 50000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
After rendering is deterministic, the verifier and run-artifact tests still need to establish one current contract. The observed suite includes missing legacy check names, manifest KeyError assertions, and a CV-write failure test that expects an exception despite the run writer’s complete/partial/failed result model. Determine whether production behavior or obsolete tests are wrong, then fix only the authoritative contract.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Every verification check emitted by the current verifier has a documented stable name and structured outcome.
- [ ] #2 Verifier tests assert actual page, contact, reading-order, text-integrity, keyword, style, and template-rule outcomes without legacy-key assumptions.
- [ ] #3 Run-writer write failures yield the documented failed or partial status and preserve truthful manifests.
- [ ] #4 Focused verifier and artifact tests pass with a fresh temporary directory.
- [ ] #5 The full selected offline test suite has no failures attributable to verifier or run-artifact contract drift.
<!-- AC:END -->
