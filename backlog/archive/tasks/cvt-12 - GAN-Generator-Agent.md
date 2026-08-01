---
id: CVT-12
title: 'GAN: Generator Agent'
status: To Do
assignee: []
created_date: '2026-07-20 23:39'
labels:
  - gan
  - generator
  - agent
dependencies: []
priority: high
ordinal: 16000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Create a Generator Agent that takes Critic feedback and produces an improved ResolvedContent.

**Requirements:**
- Input: ParsedJD, MasterExperience, previous ResolvedContent, CritiqueReport
- Output: Improved ResolvedContent
- Actions based on critic suggestions:
  - rephrase: rewrite weak bullets with metrics/impact
  - add_experience: select relevant experience from Master
  - reorder: reorder experiences/projects by JD relevance
  - enhance_bullets: add keywords, quantify results
  - add_section: include missing section (projects, skills, summary)
- Must preserve grounding: only use content from MasterExperience
- Reuses SelectionAgent scoring logic

**Implementation:**
- New file: src/infra/generator_agent.py
- Implements GeneratorPort (new port in application/ports.py)
- Uses LLM (configurable, default LM Studio)
- Applies grounding guard to all new/rewritten content

**Acceptance:**
- GeneratorAgent class implements GeneratorPort
- Output validates against ResolvedContent schema
- Grounding guard passes on all modifications
- Unit tests with mocked LLM and critic output
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 GeneratorAgent class implements GeneratorPort
- [ ] #2 Output validates against ResolvedContent schema
- [ ] #3 All modifications pass grounding guard
- [ ] #4 Unit tests pass with mocked LLM
<!-- AC:END -->
