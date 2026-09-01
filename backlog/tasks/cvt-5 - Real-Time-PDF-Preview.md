---
id: CVT-5
title: Real-Time PDF Preview
status: To Do
assignee: []
created_date: '2026-07-19 16:30'
updated_date: '2026-09-01 12:49'
labels: []
dependencies: []
priority: low
ordinal: 5000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Currently users must generate and open the file. Add:\n- PNG preview generation (already defined as POST /preview returning 501)\n- Side-by-side comparison of before/after\n- Config visualizer showing what layout changes were made
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 POST /preview returns a PNG preview image
- [ ] #2 Preview renders within 3 seconds for a typical CV
- [ ] #3 Side-by-side comparison shows original vs tailored CV
- [ ] #4 Config visualizer highlights layout changes
- [ ] #5 Preview works in browser and CLI
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Staleness review 2026-09-01: API surface changed. The original POST /preview returning 501 is gone; current routes are GET /preview (in src/entrypoints/api.py) plus /quick-generate, /tailor, /status, /download. Any preview work must be scoped against the current routes, not the 501 stub. PNG preview per se is a nice-to-have; before building, check whether CVT-24 (timestamped application packages) already delivers the before/after comparison via archived packages — likely makes AC #3/#4 redundant. Keep Low; revisit after CVT-24 lands or archive if packages + open-PDF ergonomics suffice.
<!-- SECTION:NOTES:END -->
