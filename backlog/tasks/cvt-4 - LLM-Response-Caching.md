---
id: CVT-4
title: LLM Response Caching
status: To Do
assignee: []
created_date: '2026-07-19 16:30'
updated_date: '2026-09-01 12:46'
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

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Staleness review 2026-09-01: premise "only ResolvedContent is cached" is stale. Since CVT-21/CVT-29, generation is grounded and deterministic-input-driven; LLMResponseCache (tests/infra/test_cache.py) already covers selection results keyed by (master, jd) hash. JD parsing now goes through the deterministic detect_language fallback and prompt-schema; caching ParsedJD per (jd, model) is still real but small. Priority: with reviewer+optimizer in the pipeline, repeated drafts dominate cost, so if revisited, scope to (a) JD parse cache and (b) reviewer/optimizer result cache keyed by content hash — skip scoring/enhancement caches as separate items. Keep Low; low urgency while local-model generation via LM Studio is free.
<!-- SECTION:NOTES:END -->
