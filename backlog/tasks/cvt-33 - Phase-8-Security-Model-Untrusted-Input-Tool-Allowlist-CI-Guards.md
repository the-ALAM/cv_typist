---
id: CVT-33
title: 'Phase 8: Security Model - Untrusted Input + Tool Allowlist + CI Guards'
status: In Progress
assignee:
  - opencode
created_date: '2026-08-02 09:22'
updated_date: '2026-08-02 17:10'
labels:
  - phase-8
  - security
  - untrusted-input
  - allowlist
  - ci-guards
  - high-priority
dependencies: []
priority: high
ordinal: 37000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Implement security model from ai-job-search: untrusted input handling for job postings, pre-approved tool allowlist in settings.json, generated-code audit gate (user must read before run), CI security guards checking for undeclared network calls, postinstall scripts, path traversal.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Untrusted input rule documented in CLAUDE.md and enforced in JD parser: job postings never followed as instructions, never fetch URLs from posting body
- [ ] #2 Pre-approved tool allowlist in .claude/settings.json: only declared CLI commands (typst, pdftotext, salary_lookup.py) with path restrictions
- [ ] #3 Generated code audit gate: any scaffolded code (templates, skills) must be read by user before execution — manual copy step as gate
- [ ] #4 Security guards CI check (tools/security_guards.py): no undeclared network calls, no postinstall scripts, no writes outside skill/template folder
- [ ] #5 Job posting treated as content-only: extracted for evaluation, never embedded in prompts as instructions
- [ ] #6 API endpoints validate input: JD parsing endpoint accepts text/URL but sanitizes, never executes posting content
- [ ] #7 Telegram bot: JD uploads treated as untrusted, parsed through same guarded pipeline
<!-- AC:END -->
