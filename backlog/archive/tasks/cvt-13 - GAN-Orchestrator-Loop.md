---
id: CVT-13
title: 'GAN: Orchestrator Loop'
status: To Do
assignee: []
created_date: '2026-07-20 23:39'
labels:
  - gan
  - orchestrator
  - agent
dependencies: []
priority: high
ordinal: 17000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Create the GAN Orchestrator that runs the Critic -> Generator iteration loop until convergence.

**Requirements:**
- Input: ParsedJD, MasterExperience, GANConfig, initial ResolvedContent (from SelectionAgent or priority sort)
- Loop:
  1. Critic: critique(current_content) -> CritiqueReport
  2. Check convergence: if overall_score >= target_score OR iterations >= max_iter OR score_delta < convergence_delta -> break
  3. Generator: generate(critique, current_content) -> new ResolvedContent
  4. Repeat
- Output: Best ResolvedContent + IterationState (all critiques, scores, content per iteration)
- Config: GANConfig(max_iterations=5, target_score=85.0, convergence_delta=2.0, timeout_seconds=120)
- Progress events: emit phase updates for Telegram/API (parsing, scoring, iteration_1, iteration_2, ...)

**Implementation:**
- New file: src/infra/gan_orchestrator.py
- Implements GANOrchestratorPort (new port in application/ports.py)
- Inject CriticPort, GeneratorPort
- Async iteration with timeout

**Acceptance:**
- Orchestrator runs full loop with mocked Critic/Generator
- Convergence criteria work (score target, max iter, delta)
- Timeout enforced
- Progress events emitted per iteration
- Falls back to best iteration on failure
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Orchestrator runs Critic->Generator loop
- [ ] #2 Convergence criteria: target score, max iterations, delta
- [ ] #3 Timeout enforced (120s default)
- [ ] #4 Progress events per iteration
- [ ] #5 Fallback to best iteration on error
<!-- AC:END -->
