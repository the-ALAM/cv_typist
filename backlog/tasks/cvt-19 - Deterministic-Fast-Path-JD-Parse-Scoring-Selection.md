---
id: CVT-19
title: Deterministic candidate facts and canonical profile defaults
status: To Do
assignee: []
created_date: '2026-07-21 00:55'
updated_date: '2026-08-31 20:47'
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
- [ ] #1 CLI generation API quick generation and Telegram resolve their default through default_master_path() and load canonical data/master.yaml unless an explicit master path is supplied
- [ ] #2 Explicit legacy YAML JSON and deprecated Markdown profile paths remain supported with documented compatibility behavior
- [ ] #3 Supported employment ranges normalize to integer month intervals using one run-level injected as-of date for Present or Current
- [ ] #4 Total professional experience is computed from the union of employment intervals so overlapping roles are not double-counted
- [ ] #5 Year-only ranges record lower precision and apply the documented January-to-December convention
- [ ] #6 Unparseable or reversed ranges produce explicit warnings and are not silently guessed
- [ ] #7 Derived experience facts include source experience IDs normalized intervals precision and warnings
- [ ] #8 Summary planner drafter reviewer and optimizer inputs use the derived total rather than asking an LLM to calculate it
- [ ] #9 Stale Telegram and documentation references to data/master_example.yaml are corrected
- [ ] #10 Focused unit and integration tests cover mixed precision overlap gaps Present reversed dates legacy compatibility and default-master alignment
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
