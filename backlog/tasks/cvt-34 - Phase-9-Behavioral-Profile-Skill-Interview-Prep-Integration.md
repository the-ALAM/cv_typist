---
id: CVT-34
title: 'Phase 9: Behavioral Profile Skill + Interview Prep Integration'
status: To Do
assignee: []
created_date: '2026-08-02 09:23'
updated_date: '2026-08-31 20:13'
labels:
  - phase-9
  - behavioral
  - profile
  - skill
  - interview-prep
  - medium-priority
dependencies: []
priority: medium
ordinal: 38000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Finish behavioral-profile capability already partially scaffolded by CVT-28. `skills/02-behavioral-profile.md` exists, but this task must make YAML-backed candidate facts authoritative and complete behavioral-profile editing, runtime wiring, reviewer/cover-letter tone behavior, and interview-prep artifacts. Do not make the Markdown file a competing SSOT.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Behavioral profile schema is modeled in data/master.yaml as the canonical source for traits strengths growth areas ideal environment energizing tasks draining tasks and management preferences
- [ ] #2 skills/02-behavioral-profile.md is generated from YAML or a read-only view and cannot diverge from data/master.yaml
- [ ] #3 JobEvaluatorAgent reads the behavioral profile and records evidence for the behavioral-fit score
- [ ] #4 ApplicationReviewer and CoverLetterAgent receive behavioral tone guidance from the canonical profile
- [ ] #5 Style verifier enforces applicable tone checks from the canonical behavioral profile
- [ ] #6 Interview-prep output maps likely role questions to grounded STAR examples and relevant behavioral traits
- [ ] #7 CLI profile-edit supports validated behavioral-profile updates and a read-only behavioral-profile view
- [ ] #8 Regression tests cover YAML validation runtime wiring CLI edits and graceful absence of optional fields
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Task corrected to align with the master-YAML SSOT decision. The Phase 3 scaffold created a Markdown behavioral profile, but its remaining work must use YAML as canonical data and generate/read a view rather than synchronize two editable files.
<!-- SECTION:NOTES:END -->
