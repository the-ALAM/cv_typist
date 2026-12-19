---
id: CVT-42
title: >-
  CVT-21: Grounding enforcement across all AI outputs (summary, cover letter,
  reviewer edits)
status: To Do
assignee: []
created_date: '2026-08-31 21:33'
labels:
  - grounding
  - cvt-21
dependencies: []
priority: high
ordinal: 47000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Smallest high-ROI path to meet all 5 ACs using existing GroundingGuard as foundation. No new models/ports, no broad rewrites.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Bullet rewrites preserve technology, metric, employer/role/date facts; fail closed to original bullet (already done in BulletEnhancer via GroundingGuard)
- [ ] #2 Summaries only use facts available in canonical master YAML / ResolvedContent
- [ ] #3 Cover-letter candidate claims trace to source material; fail closed to deterministic conservative output or omission
- [ ] #4 Reviewer structured edits cannot introduce ungrounded claims
- [ ] #5 Grounding failures are logged and attached to existing GenerationArtifact in the least disruptive structured form
<!-- AC:END -->
