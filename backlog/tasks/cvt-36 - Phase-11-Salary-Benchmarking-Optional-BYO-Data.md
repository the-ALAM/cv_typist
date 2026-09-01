---
id: CVT-36
title: 'Phase 11: Salary Benchmarking (Optional, BYO Data)'
status: To Do
assignee: []
created_date: '2026-08-02 09:23'
updated_date: '2026-09-01 12:49'
labels:
  - phase-11
  - salary
  - benchmark
  - optional
  - low-priority
dependencies: []
priority: low
ordinal: 40000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Finish the optional salary-benchmark feature already partially implemented in CVT-28 (`src/infra/salary_lookup.py` and evaluation integration). This task is now limited to a documented canonical BYO data contract, standalone CLI ergonomics, fixture coverage, and real-data validation; it must not duplicate existing evaluator integration.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Document a versioned data/salary_data.json schema with metadata baseline definition and company role city records
- [ ] #2 Provide a standalone salary lookup CLI interface with JSON output and company plus optional city filtering
- [ ] #3 Job evaluation uses the configured data when present and degrades gracefully when it is absent invalid or has no match
- [ ] #4 Add representative fixture data and regression tests for exact company city fallback and malformed data
- [ ] #5 Keep real salary data gitignored and document supported sources and attribution expectations
- [ ] #6 Validate the feature once with a real user-supplied data sample before marking Done
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Staleness review 2026-09-01: not stale — this task already received a scope correction (see Description: CVT-28 already implemented SalaryLookup + evaluation integration; remaining work is BYO data contract documentation, standalone CLI, fixtures, one real-data validation). No change needed; it stays a valid optional Low task.
<!-- SECTION:NOTES:END -->
