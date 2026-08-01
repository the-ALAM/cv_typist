---
id: CVT-22
title: Golden Dataset & Regression Tests
status: To Do
assignee: []
created_date: '2026-07-21 00:56'
labels:
  - testing
  - regression
  - golden-dataset
dependencies: []
priority: high
ordinal: 26000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Create a golden dataset of (JD, Master, Expected_CV) triples for regression testing.

**Requirements:**
- 20-30 diverse JDs: startup, enterprise, academic, remote, hybrid, different seniorities
- For each: master profile, expected selected experiences, expected section order, expected years match
- Test runner: executes fast_path, compares selection/ordering/scores to expected
- CI integration: runs on every PR, fails on regression
- Metrics: selection accuracy, years calculation accuracy, section order correctness, render success

**Implementation:**
- New: tests/golden/ dataset (YAML files)
- New: tests/test_fast_path_golden.py
- CI: GitHub Action runs golden tests

**Acceptance:**
- 20+ golden cases covering variety
- Test runner validates selection, ordering, years, rendering
- CI passes on main, catches regressions
- Easy to add new cases
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 20+ golden test cases
- [ ] #2 Tests validate selection, ordering, years
- [ ] #3 CI runs on every PR
- [ ] #4 Easy to add new cases
<!-- AC:END -->
