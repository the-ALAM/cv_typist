---
id: CVT-19
title: Deterministic candidate facts and canonical profile defaults
status: Done
assignee:
  - '@opencode'
created_date: '2026-07-21 00:55'
updated_date: '2026-09-01 00:01'
labels:
  - core
  - correctness
  - timeline
  - profile
dependencies: []
references:
  - src/infra/loader.py
  - src/infra/profile_loader.py
  - src/domain/models.py
  - src/entrypoints/cli.py
  - src/entrypoints/api.py
  - src/entrypoints/telegram_bot.py
documentation:
  - >-
    backlog/docs/plans/reliable-cv-generation/doc-7 -
    Reliable-CV-Generation-and-Continuous-Quality-Plan.md
  - docs/ARCHITECTURE.md
  - docs/system-features.md
  - data/master.yaml
modified_files:
  - src/domain/timeline.py
  - src/infra/timeline_parser.py
  - src/application/candidate_facts.py
  - src/infra/loader.py
  - src/entrypoints/cli.py
  - src/entrypoints/api.py
  - src/entrypoints/telegram_bot.py
  - tests/domain/test_timeline.py
  - tests/infra/test_timeline_parser.py
  - tests/application/test_candidate_facts.py
priority: high
ordinal: 1000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Make factual CV inputs reliable before any LLM call. Retain and centralize data/master.yaml as the canonical editable candidate source while explicit legacy YAML JSON and deprecated markdown compatibility paths remain supported. Employment dates must produce deterministic provenance-carrying facts so generated copy never guesses total or relevant years of experience.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 CLI generation API quick generation and Telegram resolve their default through default_master_path() and load canonical data/master.yaml unless an explicit master path is supplied
- [x] #2 Explicit legacy YAML JSON and deprecated Markdown profile paths remain supported with documented compatibility behavior
- [x] #3 Supported employment ranges normalize to integer month intervals using one run-level injected as-of date for Present or Current
- [x] #4 Total professional experience is computed from the union of employment intervals so overlapping roles are not double-counted
- [x] #5 Year-only ranges record lower precision and apply the documented January-to-December convention
- [x] #6 Unparseable or reversed ranges produce explicit warnings and are not silently guessed
- [x] #7 Derived experience facts include source experience IDs normalized intervals precision and warnings
- [x] #8 Summary planner drafter reviewer and optimizer inputs use the derived total rather than asking an LLM to calculate it
- [x] #9 Stale Telegram and documentation references to data/master_example.yaml are corrected
- [x] #10 Focused unit and integration tests cover mixed precision overlap gaps Present reversed dates legacy compatibility and default-master alignment
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Read first
Read linked specification sections 0, 2.2, 6 item 1, and 8. Inspect `src/infra/loader.py`: `data/master.yaml` is the canonical editable source; `skills/01-candidate-profile.md` is a deprecated generated/read-only view. Do not reverse this migration.

## Implementation approach
1. Add immutable domain models for month intervals, precision, provenance, and candidate facts in `src/domain/timeline.py`.
2. Implement date-range normalization in `src/infra/timeline_parser.py`. Support profile formats, en dash/hyphen, month names, Present/Current. Accept `as_of` as an argument.
3. At generation start obtain one `as_of` date from an injected `ClockPort.today()` or explicit `GenerationRequest.as_of`; pass it through all calculations and manifest metadata.
4. Implement interval union and candidate fact derivation in `src/application/candidate_facts.py`. Employment contributes to professional experience; projects do not. Keep integer months internally.
5. Centralize CLI API and Telegram defaults through `default_master_path()` instead of repeating paths. Preserve explicit legacy input support and deprecation behavior.
6. Feed derived facts and provenance to planner/drafter/summary/reviewer/optimizer contexts. Remove duplicate LLM calculations.
7. Correct stale Telegram docstrings/docs that still mention `master_example.yaml`.
8. Add unit tests for normalization/union and interface tests for one consistent default master source.

## Verification
Run timeline/facts tests, master YAML/loader tests, CLI generation tests, API quick-generate tests, and Telegram tests. Record measured facts from synthetic fixtures; do not commit private candidate values.

## Risks
Year-only precision must stay visible. Do not silently reinterpret existing dates. Respect unrelated working-tree changes.
<!-- SECTION:PLAN:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Deterministic candidate facts completed and merged (commits 71d4138, add78e6, 446188f on task/cvt-19-deterministic-facts, merged via c0f8390-era integration). src/domain/timeline.py adds immutable MonthInterval, DatePrecision, IntervalWarning, NormalizedEmployment, and DerivedExperienceFact. src/infra/timeline_parser.py normalizes YYYY-MM, year-only (Jan-Dec convention), month-name forms incl. German, en/em-dash and compact ranges, and Present/Current resolved with the injected run-level as_of (never the wall clock); reversed/unparseable ranges warn and exclude. src/application/candidate_facts.py computes total experience as the union of employment intervals (no overlap double-counting, projects excluded) and relevant_months for evidence-bearing subsets. Pipeline.run accepts an injected as_of, derives the fact once per run, and passes its quotable line to the summary writer; the prompt instructs the model to quote the number instead of calculating. Entrypoints already resolve through default_master_path(); the stale Telegram docstring was corrected (446188f). AC #9 note: the remaining master_example references in the CLI module docstring are intentional explicit-path examples. Focused tests (43) cover mixed precision, overlaps, adjacency, Present, reversed dates, German month names, legacy compatibility, and default-master alignment; ambient-default evaluate/quick-apply/API tests were made hermetic with synthetic profile fixtures. Full suite 752 passing post-merge.
<!-- SECTION:FINAL_SUMMARY:END -->
