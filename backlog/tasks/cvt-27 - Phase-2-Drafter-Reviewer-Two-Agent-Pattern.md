---
id: CVT-27
title: 'Phase 2: Drafter-Reviewer Two-Agent Pattern'
status: To Do
assignee: []
created_date: '2026-08-02 09:21'
labels:
  - phase-2
  - agent
  - reviewer
  - drafter-reviewer
  - high-priority
dependencies: []
priority: high
ordinal: 31000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Implement two-agent drafter-reviewer pattern: Drafter generates CV + cover letter → Reviewer (fresh context) researches company, audits facts against 3 sources, returns structured Part A edits + Part B narrative suggestions → Drafter applies → Verification loop. Modeled on ai-job-search /apply Step 3-4.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 ApplicationReviewer agent implemented in infra/reviewer_agent.py with fresh context per review
- [ ] #2 Reviewer receives CV draft, cover letter draft, ParsedJD, and three profile sources inline
- [ ] #3 Part A: Structured JSON edits returned (file, old_string, new_string, reason: keyword_match|company_angle|reframing|style|grounding)
- [ ] #4 Part B: Narrative suggestions returned for all 4 categories (missed_keywords, company_angles, action_reframing, tone_style)
- [ ] #5 Factual grounding audit: every date, role, employer, metric checked against union of (01-candidate-profile.md, master YAML, CLAUDE.md)
- [ ] #6 Company research: WebSearch/WebFetch from official company website only (never from posting URLs)
- [ ] #7 Tone/style checked against 03-writing-style.md AND behavioral profile from 02-behavioral-profile.md
- [ ] #8 CLI flag --review to enable reviewer after drafter pass
- [ ] #9 Reviewer feedback applied automatically (Part A via Edit tool, Part B via judgment) before verification step
<!-- AC:END -->
