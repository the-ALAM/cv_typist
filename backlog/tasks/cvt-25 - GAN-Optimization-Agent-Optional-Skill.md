---
id: CVT-25
title: GAN Optimization Agent (Optional Skill)
status: To Do
assignee: []
created_date: '2026-07-21 09:06'
labels:
  - gan
  - agent
  - optional
  - enhancement
dependencies: []
priority: medium
ordinal: 29000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
GAN-style Critic->Generator loop as an OPTIONAL agent/skill. Not in fast path.

**Context:** This runs after fast path, only if 
- Critic Agent: scores CV vs JD, identifies gaps, suggests actions
- Generator Agent: applies critic feedback (reorder, rewrite, select different experiences)
- Orchestrator: runs iterations until convergence or max_iter
- Falls back to fast path output if GAN fails

**Implementation:**
- New files: src/infra/gan_critic.py, src/infra/gan_generator.py, src/infra/gan_orchestrator.py
- New ports: CriticPort, GeneratorPort, GANOrchestratorPort in src/application/ports.py
- Config: GANConfig(max_iterations=5, target_score=85, convergence_delta=2, timeout=120)
- Pipeline: if config.gan_mode and orchestrator exists -> run GAN loop
- Uses LM Studio (gpt-oss-20b) by default via EDIT_LLM_MODEL / LLM_MODEL env

**Key difference from earlier plan:** This is an ADDITIONAL layer on top of fast path, not a replacement. Fast path gives deterministic baseline; GAN tries to improve it.

**Acceptance:**
- GAN loop runs after fast path when enabled
- Critic produces structured critique (scores, gaps, suggestions)
- Generator applies critique preserving grounding
- Orchestrator converges or times out gracefully
- Falls back to fast path output on any failure
- Configurable via --gan flag and env vars
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 GAN loop runs after fast path when enabled
- [ ] #2 Critic produces structured critique
- [ ] #3 Generator applies critique with grounding
- [ ] #4 Orchestrator converges or falls back
- [ ] #5 Configurable via --gan flag
<!-- AC:END -->
