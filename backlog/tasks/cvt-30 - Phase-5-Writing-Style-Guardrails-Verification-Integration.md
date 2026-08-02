---
id: CVT-30
title: 'Phase 5: Writing Style Guardrails + Verification Integration'
status: To Do
assignee: []
created_date: '2026-08-02 09:22'
labels:
  - phase-5
  - style
  - guardrails
  - writing
  - verification
  - medium-priority
dependencies: []
priority: medium
ordinal: 34000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Add writing style guardrails as a skill file (skills/03-writing-style.md) and integrate into verification loop. Rules from ai-job-search 03-writing-style.md: no em-dashes, no cliches, no unverified company claims, interview backtrack test, forward-looking framing, behavioral profile alignment.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Writing style skill created at skills/03-writing-style.md with rules: no em-dashes, no cliches (deny-list), no unverified company claims, interview backtrack test, forward-looking framing
- [ ] #2 Cliche deny-list maintained in skill file (passionate about, leverage, hit the ground running, drive results, synergies, I believe I would be a great fit)
- [ ] #3 Verification loop checks: no em-dashes in output, no deny-list phrases, company claims have verification source cited
- [ ] #4 Behavioral profile integration: tone checked against 02-behavioral-profile.md (e.g., Collaborator PI ≠ combative tone, Persuader ≠ over-hedged)
- [ ] #5 Cover letter structure enforced: opening → body (task-solving focus) → motivation/why this company → company-specific → closing
- [ ] #6 Bullet style: action verb or bold label, specific numbers/tools/outcomes, varied structure
- [ ] #7 CLI flag --style-check to run style validation on existing documents
<!-- AC:END -->
