---
id: CVT-45
title: Ground gap-analysis evidence and positioning suggestions
status: To Do
assignee: []
created_date: '2026-12-19T00:36:31Z'
labels:
  - grounding
  - trust
  - gap-analysis
dependencies:
  - CVT-44
references:
  - CVT-21
  - src/infra/gap_analysis.py
  - src/infra/run_artifacts.py
priority: high
type: enhancement
ordinal: 51000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
CVT-21’s final acceptance criterion remains unchecked: generated gap-report evidence and suggestions must not imply experience the candidate lacks. Close that trust boundary before treating the gap report as a safe companion artifact in a production application package.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Each matched or partial requirement cites candidate evidence IDs that exist in the canonical profile.
- [ ] #2 Suggestions for unmatched requirements are framed as gaps or truthful positioning and never recommend implying absent experience.
- [ ] #3 Untrusted JD text is escaped and is never treated as evidence about the candidate.
- [ ] #4 Grounding failures preserve the prior validated report and surface structured warnings in the run artifact.
- [ ] #5 Tests exercise invented skills, metrics, and job-history claims in gap suggestions.
<!-- AC:END -->
