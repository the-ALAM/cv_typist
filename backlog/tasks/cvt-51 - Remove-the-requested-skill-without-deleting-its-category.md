---
id: CVT-51
title: Remove the requested skill without deleting its category
status: Done
assignee: []
created_date: '2026-12-19T00:41:03Z'
updated_date: '2026-12-19T00:42:10Z'
labels:
  - profile
  - correctness
  - trust
dependencies:
  - CVT-40
references:
  - src/domain/services/master_profile_service.py
  - tests/unit/test_master_profile_service.py
priority: high
type: bug
ordinal: 57000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
A lint warning exposed that the natural-language command parser extracts a skill name but the operation handler discards it and removes the entire skill category. This can unexpectedly delete supported candidate evidence from the canonical profile. Make the command’s action match its wording while preserving compatibility for explicit category removal.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Parsing “remove skill X from Y” retains both the requested skill and category in a typed operation.
- [x] #2 Applying a specific-skill removal deletes only that skill and preserves other skills in the category.
- [x] #3 Removing the final skill leaves a consistent profile representation.
- [x] #4 Existing category-removal operations without a specific skill retain their documented behavior.
- [x] #5 Focused tests cover parser output, specific removal, final-item removal, and category removal.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Add a parser test for “remove skill Rust from programming” and carry both values in EditOperation.
2. Apply specific removals by case-insensitive exact match; preserve other skills and remove an empty category.
3. Keep the existing category-only removal behavior when value is absent.
4. Run the focused master-profile service tests and Ruff on the changed files.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Implemented the parser and handler fix: natural-language specific removals carry the skill value and category, match case-insensitively, preserve remaining skills, and remove empty categories. Legacy category removal with no value remains unchanged. Validation: `uv run pytest tests/unit/test_master_profile_service.py -q` (34 passed); `uv run ruff check src/domain/services/master_profile_service.py tests/unit/test_master_profile_service.py` (passed). No candidate profile data was read or changed.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Fixed the profile editor so “remove skill X from Y” removes only X rather than deleting the entire category. Added focused parser, case-insensitive removal, final-item, and compatibility tests. 34 focused tests and Ruff pass.
<!-- SECTION:FINAL_SUMMARY:END -->
