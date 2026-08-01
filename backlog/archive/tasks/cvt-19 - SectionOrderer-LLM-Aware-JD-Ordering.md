---
id: CVT-19
title: 'SectionOrderer: LLM-Aware JD Ordering'
status: To Do
assignee: []
created_date: '2026-07-20 23:42'
labels:
  - infra
  - ordering
  - llm
dependencies: []
priority: medium
ordinal: 23000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Enhance SectionOrderer with LLM-powered JD-aware section ordering.

**Requirements:**
- Current: Rule-based keyword matching (template_selector.py style)
- New: LLMSectionOrderer that takes ParsedJD + available sections -> optimal order
- Prompt: "Given this JD and these CV sections, what order best highlights fit? Return JSON array of section names."
- Sections: experience, skills, projects, education, summary
- Fallback to rule-based if LLM fails
- Config: orderer = "llm" | "rule" (default: "rule", GAN mode uses "llm")

**Implementation:**
- Modify: src/infra/section_orderer.py
- Add LLMSectionOrderer class implementing SectionOrdererPort
- Wire in pipeline.py when config.orderer == "llm" or gan_mode

**Acceptance:**
- LLM orderer produces different (better) order for different JD types
- Falls back gracefully
- GAN mode uses LLM orderer by default
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 LLM orderer produces JD-specific orders
- [ ] #2 Falls back to rule-based
- [ ] #3 GAN mode uses LLM orderer
<!-- AC:END -->
