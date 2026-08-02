---
id: CVT-34
title: 'Phase 9: Behavioral Profile Skill + Interview Prep Integration'
status: To Do
assignee: []
created_date: '2026-08-02 09:23'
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
Add behavioral profile skill (02-behavioral-profile.md) for PI/DISC/self-assessment. Used by job evaluation (behavioral fit dimension), reviewer agent (tone/style alignment), cover letter (voice matching), and interview prep (STAR examples mapped to traits).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Behavioral profile skill created at skills/02-behavioral-profile.md with PI/DISC/self-assessment sections
- [ ] #2 Sections: traits with descriptions, strengths, growth areas, ideal environment, energizing tasks, draining tasks
- [ ] #3 Used by: job evaluation (behavioral fit scoring), reviewer agent (tone/style check), cover letter generation (voice alignment)
- [ ] #4 Integration: TailoredConfig.behavioral_profile references skill file; agents load it via skill_loader
- [ ] #5 Interview prep: STAR examples linked to behavioral traits (e.g., 'Collaborator' trait → teamwork STAR)
- [ ] #6 CLI command --behavioral-profile to view/edit profile
<!-- AC:END -->
