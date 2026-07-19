---
id: CVT-5
title: Real-Time PDF Preview
status: To Do
assignee: []
created_date: '2026-07-19 16:30'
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
