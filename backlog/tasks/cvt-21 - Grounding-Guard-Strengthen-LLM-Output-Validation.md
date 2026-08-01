---
id: CVT-21
title: 'Grounding Guard: Strengthen LLM Output Validation'
status: To Do
assignee: []
created_date: '2026-07-21 00:55'
labels:
  - core
  - grounding
  - trust
dependencies: []
priority: high
ordinal: 25000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Make LLM enhancements trustworthy: every bullet rewrite, summary, cover letter must be grounded in master profile.

**Requirements:**
- GroundingGuard.verify() checks every claim in LLM output against master experience
- Bullet rewrite: must preserve all technologies, metrics, scope from original
- Summary: every skill/role mentioned must exist in master
- Cover letter: every claim traceable to master
- Fail closed: if grounding fails, use original (not LLM output)
- Log grounding failures for analysis

**Implementation:**
- Modify: src/infra/grounding.py
- Add: citation tracking in LLM prompts (cite experience IDs)
- Add: grounding report in GenerationArtifact.metadata

**Acceptance:**
- Bullet enhancer never invents new tech stack
- Summary never mentions skills not in master
- Cover letter never claims experience not in master
- Grounding failures logged and original content used
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Bullet enhancer preserves all tech/metrics from original
- [ ] #2 Summary only references skills in master
- [ ] #3 Cover letter claims traceable to master
- [ ] #4 Grounding failures logged
<!-- AC:END -->
