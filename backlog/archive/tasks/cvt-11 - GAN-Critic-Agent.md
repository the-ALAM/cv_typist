---
id: CVT-11
title: 'GAN: Critic Agent'
status: To Do
assignee: []
created_date: '2026-07-20 23:39'
labels:
  - gan
  - critic
  - agent
dependencies: []
priority: high
ordinal: 15000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Create a Critic Agent that scores a generated CV against a JD and identifies specific weaknesses.

**Requirements:**
- Input: ParsedJD, ResolvedContent (generated CV), MasterExperience (ground truth)
- Output: CritiqueReport with:
  - overall_score (0-100)
  - section_scores: dict[section_name, score]
  - missing_keywords: list[str]
  - weak_bullets: list[{experience_id, bullet_index, issue, suggestion}]
  - section_gaps: list[{section, missing_content, priority}]
  - suggested_actions: list[{action_type, target, details}]  # e.g., rephrase, add_experience, reorder, enhance_bullets

**Implementation:**
- New file: src/infra/critic_agent.py
- Implements CriticPort (new port in application/ports.py)
- Uses LLM (configurable, default to LM Studio gpt-oss-20b)
- Grounded in MasterExperience (no hallucination)
- Returns structured JSON, validated via Pydantic

**Acceptance:**
- Unit test with mock LLM returns expected critique structure
- Integration test: critic finds real gaps in generated CV
- Works with LM Studio local model
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 CriticAgent class implements CriticPort
- [ ] #2 Output validates against CritiqueReport schema
- [ ] #3 Unit tests pass with mocked LLM
- [ ] #4 Works with LM Studio gpt-oss-20b
<!-- AC:END -->
