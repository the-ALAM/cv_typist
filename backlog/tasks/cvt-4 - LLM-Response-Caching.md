---
id: CVT-4
title: LLM Response Caching
status: To Do
assignee: []
created_date: '2026-07-19 16:30'
updated_date: '2026-07-19 19:20'
labels: []
dependencies: []
priority: low
ordinal: 4000
---
## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Currently only ResolvedContent is cached. Add caching for:\n- JD parsing results (same JD → same ParsedJD)\n- Experience scoring (same JD + same experience list → same scores)\n- Bullet enhancement requests\n- This can be file-based or in-memory LRU
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Identical JD parsing requests return cached ParsedJD (no API call)
- [ ] #2 Identical scoring requests return cached scores
- [ ] #3 Identical enhancement requests return cached enhanced bullets
- [ ] #4 Cache has configurable TTL and max size
- [ ] #5 Cache can be disabled for testing
- [ ] #6 Tests verify cache hits/misses
<!-- AC:END -->
