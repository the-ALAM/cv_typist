---
id: CVT-32
title: 'Phase 7: Application Lifecycle Tracker + /outcome + Archives'
status: To Do
assignee: []
created_date: '2026-08-02 09:22'
labels:
  - phase-7
  - tracker
  - outcome
  - lifecycle
  - archive
  - medium-priority
dependencies: []
priority: medium
ordinal: 36000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Add application lifecycle tracking: per-application immutable archives + CSV tracker + /outcome command for recording results, drafting follow-ups, thank-you notes, and calibrating fit framework from real outcomes. Based on ai-job-search /outcome + /notion-sync + /gmail-sync patterns.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Application archive structure: documents/applications/{company}_{role}/ with cv.pdf, cover_letter.pdf, job_posting.txt, evaluation.md, outcome.md
- [ ] #2 job_search_tracker.csv: company, role, status, date_applied, fit_score, evaluation_verdict, outcome, follow_up_date, notes
- [ ] #3 /outcome CLI command: records application result (interview, offer, rejection, silence), archives submitted docs, updates tracker
- [ ] #4 Outcome.md format: structured YAML frontmatter + narrative — parseable by /setup for fit framework calibration
- [ ] #5 /outcome followup: surfaces open applications >10 days without update, drafts follow-up in user's writing style using only submitted claims (max 2x per app)
- [ ] #6 /outcome thank-you: offers thank-you note draft when interview stage recorded
- [ ] #7 /setup calibration: after N resolved applications, suggests fit framework weight adjustments based on what actually got interviews
- [ ] #8 Security: archives never synced externally; Notion/Gmail sync are one-way read-only views (optional)
<!-- AC:END -->
