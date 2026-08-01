---
id: CVT-14
title: 'Pipeline: GAN Mode Integration'
status: To Do
assignee: []
created_date: '2026-07-20 23:40'
labels:
  - gan
  - pipeline
  - application
dependencies: []
priority: high
ordinal: 18000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Wire GAN Orchestrator into the main Pipeline as an optional mode.

**Requirements:**
- Add gan_orchestrator to Pipeline constructor (optional)
- Add GANConfig to TailoredConfig (model, provider, max_iterations, target_score, convergence_delta, timeout_seconds)
- In Pipeline.run(): if config.gan_mode and gan_orchestrator exists -> run GAN loop instead of SelectionAgent
- GAN output (best ResolvedContent) feeds into existing enhancement chain (bullets, summary, keywords, section_order) then HeuristicLoop/AgenticLoop for layout
- Add /gan-generate endpoint in API with SSE progress stream

**Implementation:**
- Modify: src/application/pipeline.py
- Modify: src/domain/models.py (add GANConfig, IterationState)
- Modify: src/application/ports.py (add CriticPort, GeneratorPort, GANOrchestratorPort)
- Modify: src/entrypoints/api.py (add /gan-generate endpoint)
- Modify: src/entrypoints/cli.py (add --gan flag)

**Acceptance:**
- Pipeline.run() with gan_mode=True uses GAN orchestrator
- Non-GAN mode unchanged (backward compatible)
- /gan-generate endpoint returns PDF + iteration metadata
- CLI: cv-typist generate --gan --gan-iterations 3 "JD"
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Pipeline accepts gan_orchestrator dependency
- [ ] #2 GANConfig in TailoredConfig
- [ ] #3 GAN mode produces PDF via existing layout loop
- [ ] #4 /gan-generate endpoint with SSE progress
- [ ] #5 CLI --gan flag works
<!-- AC:END -->
