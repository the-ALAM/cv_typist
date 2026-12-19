---
id: CVT-50
title: Publish verified reliability status and agent handoff conventions
status: To Do
assignee: []
created_date: '2026-12-19T00:37:47Z'
labels:
  - documentation
  - handoff
  - reliability
dependencies:
  - CVT-49
documentation:
  - docs/STATUS.md
  - .memory/project.md
priority: high
type: docs
ordinal: 56000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Multiple project documents currently report stale test totals or pre-unification architecture. Once the offline PDF release gate is established, maintain one concise Backlog project document that records verified landed work, open risks, exact commands, and repository conventions so the next contributor can continue without relying on this conversation.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 A Backlog-managed handoff document distinguishes verified landed behavior from remaining tasks.
- [ ] #2 The document records exact commands for targeted and full verification and states whether live network/provider access is required.
- [ ] #3 It records layer boundaries, safe handling of data/master.yaml, Typst escaping, untrusted-JD rules, branch/Backlog workflow, and test-before-Done conventions.
- [ ] #4 README, docs/STATUS.md, and .memory status counts agree with the measured final gate.
- [ ] #5 The Backlog task records files, acceptance criteria, test outcomes, and unresolved limitations for the next agent.
<!-- AC:END -->
