---
id: CVT-35
title: 'Phase 10: Cover Letter Generation (Typst) + Integration'
status: To Do
assignee: []
created_date: '2026-08-02 09:23'
labels:
  - phase-10
  - cover-letter
  - typst
  - generation
  - medium-priority
dependencies: []
priority: medium
ordinal: 39000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Add cover letter generation as a first-class output alongside CV. Typst-based template (not LaTeX), 1-page hard limit, task-solving focus, company-specific motivation, behavioral voice alignment. Integrates with job evaluation and reviewer agent.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Cover letter agent in infra/cover_letter.py generates tailored cover letter from ParsedJD + profile + evaluation
- [ ] #2 Typst template in templates/cover_letter/ with 1-page limit, variable font sizes, proper typography
- [ ] #3 Structure: opening (role + connection) → body (task-solving focus, 3-5 bullets) → motivation/why this company → company-specific → closing
- [ ] #4 Language matches job posting language (detected from JD)
- [ ] #5 Bullet font matches body font (Typst: same font family, weight medium)
- [ ] #6 Forward-looking framing: focuses on tasks you'll solve, not past duties
- [ ] #7 Company claims independently verified via WebFetch/WebSearch from official site (not posting URLs)
- [ ] #8 No em-dashes, no cliches, interview backtrack test on all claims
- [ ] #9 Addressed to named person if available, otherwise 'Dear Hiring Team' (localized)
- [ ] #10 CLI flag --cover-letter to generate cover letter alongside CV
<!-- AC:END -->
