---
id: CVT-36
title: 'Phase 11: Salary Benchmarking (Optional, BYO Data)'
status: To Do
assignee: []
created_date: '2026-08-02 09:23'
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
Port salary benchmarking from ai-job-search: BYO data (union stats, Glassdoor, personal research), JSON format, CLI tool, integrated into job evaluation as optional dimension. Graceful skip if not configured.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Salary lookup tool adapted from ai-job-search salary_lookup.py: works with BYO data (union stats, Glassdoor exports, personal research)
- [ ] #2 Data format: JSON with company/role/city indices, metadata with baseline definition
- [ ] #3 CLI: python salary_lookup.py "<Company Name>" --json [--city "<City>"]
- [ ] #4 Integration: job evaluation skill calls salary lookup if data file exists, includes benchmark in evaluation output
- [ ] #5 Graceful degradation: if tool not configured or data missing, evaluation continues without salary benchmark
- [ ] #6 Data file at data/salary_data.json (gitignored) — user provides own data
<!-- AC:END -->
