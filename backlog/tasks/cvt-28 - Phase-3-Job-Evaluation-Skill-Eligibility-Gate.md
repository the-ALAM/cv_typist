---
id: CVT-28
title: 'Phase 3: Job Evaluation Skill + Eligibility Gate'
status: To Do
assignee: []
created_date: '2026-08-02 09:21'
labels:
  - phase-3
  - evaluation
  - skill
  - job-fit
  - high-priority
dependencies: []
priority: high
ordinal: 32000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Add structured job evaluation framework as a skill: eligibility gate → 5-dimension weighted scoring → salary benchmark → verdict + recommendation. Based on ai-job-search 04-job-evaluation.md but adapted for cv_typist's profile structure (master YAML + skills/*.md).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Job evaluation skill file created at skills/job_evaluation.md with 5-dimension scoring + eligibility gate
- [ ] #2 Eligibility gate: citizenship/permanent residency, security clearance, visa class, silence=unverified (hard filter before scoring)
- [ ] #3 Technical Skills (30%), Experience Match (25%), Behavioral Fit (15%), Career Alignment (30%), Location (Pass/Fail)
- [ ] #4 Behavioral fit scored against 02-behavioral-profile.md (PI/DISC/self-assessment)
- [ ] #5 Career alignment scored against candidate goals, energizing/draining tasks, life constraints
- [ ] #6 Salary benchmark optional: salary_lookup.py integration with BYO data (union stats, Glassdoor, personal research)
- [ ] #7 Output: evaluation table + overall weighted score + verdict (Strong/Good/Moderate/Weak/Poor Fit) + recommendation
- [ ] #8 CLI command --evaluate to run evaluation before generation
- [ ] #9 Pre-application call guidance: when to suggest calling employer, good questions to ask, rules for the call
<!-- AC:END -->
