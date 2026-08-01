# Implementation Plan: CV Typist - GAN-Style CV Optimization & Telegram/CLI Alignment

## Overview
Transform CV Typist from a "one-shot" generator into an **iterative GAN-style optimizer** that critiques, defends, and refines CVs against a specific JD. Simultaneously fix Telegram/CLI misalignment so both interfaces work reliably with proper user feedback.

---

## Current Architecture Analysis

### What Works (Keep)
- **Deterministic pipeline**: SelectionAgent → HeuristicLoop/AgenticLoop → Renderer
- **Grounding guard**: Prevents hallucination in bullet rephrasing
- **Template selection**: Rule-based template picking
- **CLI master editor**: Working conversational editor
- **Pipeline modularity**: Clean ports/adapters separation

### What's Broken (Fix)
| Component | Problem |
|-----------|---------|
| **SelectionAgent** | Scores experiences but doesn't reorder/optimize for JD fit; no section-level strategy |
| **AgenticLoop** | Only does layout fitting (spacing/font/pruning), not content strategy iteration |
| **Telegram /edit** | LLM parsing fails silently → falls back to regex; no confirmation feedback on parse |
| **Telegram text/JD handling** | `/generate` and raw text work, but no "send JD file" or multi-message JD support |
| **Telegram feedback** | No progress updates during generation; no error details |
| **CLI vs Telegram parity** | CLI has `edit-master --command`; Telegram has `/edit` but no single-command mode |
| **No iteration loop** | One-shot generation; no critique → improve → verify cycle |

### Missing Entirely (Build)
- **GAN-style Critic Agent**: Scores CV against JD, identifies weak sections, suggests specific fixes
- **Generator Agent**: Takes critic feedback + master profile → produces improved ResolvedContent
- **Orchestrator**: Runs Critic → Generator → Critic until convergence or max iterations
- **JD ingestion via Telegram**: File upload, multi-message, progress updates

---

## Requirements

### Core: GAN-Style CV Optimization
1. **Critic Agent**: Given (JD, Master, current ResolvedContent) → returns structured critique (section scores, missing keywords, weak bullets, ordering issues)
2. **Generator Agent**: Given (JD, Master, previous ResolvedContent, critic feedback) → returns improved ResolvedContent
3. **Orchestrator**: Iterates Critic → Generator until score ≥ threshold OR max iterations
4. **Deterministic fallback**: If LLM fails, fall back to current SelectionAgent + HeuristicLoop

### Telegram/CLI Alignment
5. **Telegram /edit single-command mode**: `/edit "Add experience at Google..."` (parity with CLI)
6. **Telegram JD file upload**: Accept document/text file as JD
7. **Telegram multi-message JD**: Accumulate messages until `/done` or timeout
8. **Telegram progress notifications**: Phase updates during generation
9. **Telegram error details**: Show actual error, not generic "failed"

### Experience/Project Ordering (Deterministic + LLM)
10. **SectionOrderer**: Already exists but rule-based → enhance with JD-aware LLM ordering
11. **Priority rebalancing**: After Critic feedback, re-score and reorder experiences
12. **Project relevance scoring**: Score projects against JD, not just experiences

---

## Architecture Changes

### New Components (src/infra/)
```
src/infra/
├── critic_agent.py          # NEW: GAN Critic - scores CV vs JD, finds gaps
├── generator_agent.py       # NEW: GAN Generator - produces improved ResolvedContent
├── gan_orchestrator.py      # NEW: Iteration controller (Critic↔Generator loop)
├── jd_ingestion.py          # NEW: Handles file upload, multi-message, parsing
├── section_orderer.py       # ENHANCE: Add LLM-powered JD-aware ordering
└── progress.py              # ENHANCE: Add Telegram progress callback support
```

### Modified Components
```
src/application/
├── pipeline.py              # ADD: gan_mode config, wire GAN orchestrator
├── agentic_loop.py          # REFACTOR: Extract layout loop; GAN handles content
src/entrypoints/
├── api.py                   # ADD: /gan-generate endpoint, progress SSE
├── telegram_bot.py          # FIX: /edit single-cmd, JD upload, progress, errors
└── cli.py                   # ENHANCE: gan flag for cv-typist generate
src/domain/
├── models.py                # ADD: CritiqueReport, IterationState, GANConfig
└── ports.py                 # ADD: CriticPort, GeneratorPort, GANOrchestratorPort
```

---

## Implementation Steps

### Phase 1: Domain Models & Ports (Foundation)
**Files**: 3 new, 2 modified | **Risk**: Low | **Dependencies**: None

| Step | File | Action | Why |
|------|------|--------|-----|
| 1.1 | `src/domain/models.py` | Add `CritiqueReport`, `IterationState`, `GANConfig`, `SectionCritique`, `BulletCritique` | Structured critic output; iteration state |
| 1.2 | `src/domain/ports.py` | Add `CriticPort`, `GeneratorPort`, `GANOrchestratorPort` | Dependency inversion for agents |
| 1.3 | `src/domain/models.py` | Add `match_score` to `ProjectItem`, `EducationItem` | Enable project/education scoring |
| 1.4 | `src/application/pipeline.py` | Add `gan_config` to `TailoredConfig` | Config propagation |
| 1.5 | `src/infra/progress.py` | Add `ProgressCallback` protocol + Telegram impl | Phase notifications |

### Phase 2: Critic Agent (The "Discriminator")
**Files**: 1 new | **Risk**: Medium | **Dependencies**: Phase 1

| Step | File | Action | Why |
|------|------|--------|-----|
| 2.1 | `src/infra/critic_agent.py` | Create `CriticAgent` class implementing `CriticPort` | Core GAN discriminator |
| 2.2 | `src/infra/critic_agent.py` | Implement `critique()`: scores sections, finds missing keywords, flags weak bullets, suggests reorder | Structured feedback for Generator |
| 2.3 | `src/infra/critic_agent.py` | Add grounding check: verify claims against master profile | Prevent hallucination in critique |
| 2.4 | `tests/infra/test_critic_agent.py` | Unit tests with mocked LLM | Verify critique structure |

**Critic Output Schema**:
```python
class CritiqueReport(BaseModel):
    overall_score: float  # 0-100
    section_scores: dict[str, float]  # experience, skills, projects, education, summary
    missing_keywords: list[str]
    weak_bullets: list[BulletCritique]  # experience_id, bullet_index, issue, suggestion
    reorder_suggestions: list[ReorderSuggestion]  # from_id, to_position, reason
    section_gaps: list[SectionGap]  # section, missing_requirements
    suggestions: list[str]  # high-level actionable advice
```

### Phase 3: Generator Agent (The "Generator")
**Files**: 1 new | **Risk**: Medium | **Dependencies**: Phase 1, 2

| Step | File | Action | Why |
|------|------|--------|-----|
| 3.1 | `src/infra/generator_agent.py` | Create `GeneratorAgent` implementing `GeneratorPort` | Core GAN generator |
| 3.2 | `src/infra/generator_agent.py` | Implement `generate()`: takes critique + master + prev content → improved ResolvedContent | Iterative improvement |
| 3.3 | `src/infra/generator_agent.py` | Reuse SelectionAgent scoring + add critique-driven reordering, bullet rewrite, section add/remove | Leverage existing infra |
| 3.4 | `src/infra/generator_agent.py` | Apply grounding guard to all new/rewritten content | Safety |

### Phase 4: GAN Orchestrator (The Loop)
**Files**: 1 new | **Risk**: High | **Dependencies**: Phase 2, 3

| Step | File | Action | Why |
|------|------|--------|-----|
| 4.1 | `src/infra/gan_orchestrator.py` | Create `GANOrchestrator` implementing `GANOrchestratorPort` | Controller |
| 4.2 | `src/infra/gan_orchestrator.py` | Implement `run()`: Critic → check threshold → Generator → repeat | Iteration loop |
| 4.3 | `src/infra/gan_orchestrator.py` | Add convergence detection (score delta < ε), max iterations, timeout | Termination |
| 4.4 | `src/infra/gan_orchestrator.py` | Emit progress events per iteration (for Telegram/API) | Observability |
| 4.5 | `tests/infra/test_gan_orchestrator.py` | Integration test with mocked Critic/Generator | Verify loop logic |

**Orchestrator Config**:
```python
class GANConfig(BaseModel):
    enabled: bool = False
    max_iterations: int = 5
    target_score: float = 85.0  # critic overall_score target
    convergence_delta: float = 2.0  # stop if improvement < this
    timeout_seconds: int = 120
```

### Phase 5: Pipeline Integration
**Files**: 1 modified | **Risk**: Medium | **Dependencies**: Phase 4

| Step | File | Action | Why |
|------|------|--------|-----|
| 5.1 | `src/application/pipeline.py` | Add `gan_orchestrator` to Pipeline constructor | Dependency injection |
| 5.2 | `src/application/pipeline.py` | In `run()`: if `config.gan_mode` and orchestrator exists → run GAN instead of SelectionAgent | Feature flag |
| 5.3 | `src/application/pipeline.py` | GAN output feeds into HeuristicLoop/AgenticLoop for layout | Reuse layout logic |
| 5.4 | `src/entrypoints/api.py` | Add `/gan-generate` endpoint with SSE progress | API access |

### Phase 6: Section Orderer Enhancement (LLM-Aware)
**Files**: 1 modified | **Risk**: Low | **Dependencies**: Phase 1

| Step | File | Action | Why |
|------|------|--------|-----|
| 6.1 | `src/infra/section_orderer.py` | Add `LLMSectionOrderer` implementing `SectionOrdererPort` | JD-aware ordering |
| 6.2 | `src/infra/section_orderer.py` | LLM prompt: given JD + sections → optimal order for this role | Better than rules |
| 6.3 | `src/application/pipeline.py` | Wire LLMSectionOrderer when GAN mode enabled | Integration |

### Phase 7: Telegram Bot Fixes & Alignment
**Files**: 1 modified | **Risk**: High | **Dependencies**: Phase 1, 5

| Step | File | Action | Why |
|------|------|--------|-----|
| 7.1 | `src/entrypoints/telegram_bot.py` | Add `/edit "command"` single-command mode (parity with CLI `--command`) | CLI/Telegram parity |
| 7.2 | `src/entrypoints/telegram_bot.py` | Add document handler: accept .txt/.pdf/.md as JD | JD file upload |
| 7.3 | `src/entrypoints/telegram_bot.py` | Add multi-message JD accumulation (`/jd_start`, `/jd_done` or timeout) | Long JDs |
| 7.4 | `src/entrypoints/telegram_bot.py` | Add progress callbacks: "Parsing JD…", "Scoring experiences…", "Iteration 2/5: score 78→84" | User feedback |
| 7.5 | `src/entrypoints/telegram_bot.py` | Improve error messages: show actual API error, not generic | Debuggability |
| 7.6 | `src/entrypoints/telegram_bot.py` | In `/edit`: show LLM parse result before confirmation ("I understood: Add X at Y") | Transparency |
| 7.7 | `src/entrypoints/telegram_bot.py` | Add `/gan` toggle in `/settings` | Feature access |

### Phase 8: CLI Enhancements
**Files**: 1 modified | **Risk**: Low | **Dependencies**: Phase 5

| Step | File | Action | Why |
|------|------|--------|-----|
| 8.1 | `src/entrypoints/cli.py` | Add `--gan` / `--no-gan` flag to `generate` command | CLI access |
| 8.2 | `src/entrypoints/cli.py` | Add `--gan-iterations`, `--gan-target-score` options | Configurability |
| 8.3 | `src/entrypoints/cli.py` | Show iteration progress in CLI (reuse PhaseTracker) | Visibility |

### Phase 9: Testing & Validation
**Files**: 4 new test files | **Risk**: Medium | **Dependencies**: All above

| Step | File | Action | Why |
|------|------|--------|-----|
| 9.1 | `tests/infra/test_critic_agent.py` | Unit tests: critique structure, grounding, edge cases | Critic reliability |
| 9.2 | `tests/infra/test_generator_agent.py` | Unit tests: applies critique, preserves grounding | Generator reliability |
| 9.3 | `tests/infra/test_gan_orchestrator.py` | Integration: convergence, timeout, max iter, fallback | Loop correctness |
| 9.4 | `tests/e2e/test_gan_flow.py` | E2E: master + JD → GAN → PDF (with mocked LLM) | Full pipeline |
| 9.5 | `tests/e2e/test_telegram_edit.py` | E2E: `/edit` single-cmd, JD upload, progress | Telegram fixes |
| 9.6 | `tests/application/test_pipeline_gan.py` | Pipeline: GAN mode vs normal mode parity | Regression |

---

## Testing Strategy

| Layer | Tools | Coverage Target |
|-------|-------|-----------------|
| Unit | pytest + pytest-mock | 90% on Critic, Generator, Orchestrator |
| Integration | pytest + httpx (test API) | GAN loop convergence, fallback |
| E2E | Playwright (optional) or mocked Telegram bot | Telegram commands, progress flow |
| Property | hypothesis | Critique/Generator round-trip invariants |

**Key Test Scenarios**:
- Critic finds missing required skill → Generator adds relevant experience bullet
- Critic flags weak bullet → Generator rewrites with metrics
- Critic suggests reorder → Generator reorders experiences
- Convergence: score plateaus → loop exits
- Timeout: 120s → fallback to best iteration
- LLM failure → fallback to SelectionAgent path

---

## Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| GAN loop diverges (oscillates) | Medium | High | Convergence delta + max iterations + score history tracking |
| LLM hallucinates in Critic | Medium | High | Grounding guard on critic claims; require evidence citations |
| Generator ignores critique | Medium | Medium | Structured critique schema; validation in Generator |
| Telegram progress spam | Low | Medium | Batch updates: only notify on phase change or >10% score delta |
| API timeout on GAN (120s+) | High | Medium | Async with SSE; Telegram polls or uses webhook |
| Token cost explosion | Medium | Medium | Max iterations=5; cache Critic prompts; use cheaper model for Critic |
| Regression in non-GAN mode | Low | High | Feature flag; full test parity in CI |

---

## Success Criteria

- [ ] **GAN Mode**: `/generate --gan "JD"` produces CV with Critic score ≥ 85 in ≤ 5 iterations
- [ ] **Ordering**: Experiences/projects reordered by JD relevance (verified by Critic section scores)
- [ ] **Telegram `/edit "cmd"`**: Works identically to `cv-typist edit-master --command "cmd"`
- [ ] **Telegram JD Upload**: Send .txt file → generates tailored CV
- [ ] **Telegram Progress**: User sees "Iteration 3/5: 82% → 87%" during GAN generation
- [ ] **Telegram Errors**: Shows actual error (e.g., "LLM timeout" not "Generation failed")
- [ ] **CLI Parity**: `cv-typist generate --gan --gan-iterations 3 "JD"` works
- [ ] **Fallback**: If GAN fails, falls back to SelectionAgent + HeuristicLoop silently
- [ ] **Tests**: All new code >85% coverage; E2E tests pass in CI
- [ ] **Cost**: GAN mode ≤ 5x normal generation cost (track tokens)

---

## Phasing & Delivery Order

```
Week 1: Phase 1 (Models/Ports) + Phase 2 (Critic) + Phase 3 (Generator)
Week 2: Phase 4 (Orchestrator) + Phase 5 (Pipeline) + Phase 6 (SectionOrderer)
Week 3: Phase 7 (Telegram) + Phase 8 (CLI) + Phase 9 (Tests)
```

**MVP (Week 1-2)**: GAN loop working end-to-end via API/CLI
**Polish (Week 3)**: Telegram UX, progress, error handling, test coverage

---

## Implementation Notes for Agents

### Critic Agent Prompt Strategy
```
System: You are an expert technical recruiter. Score this CV against the JD.
Output: JSON with section_scores, missing_keywords, weak_bullets, reorder_suggestions, section_gaps
Grounding: Every claim must reference specific experience/skill in master profile.
```

### Generator Agent Prompt Strategy
```
System: You are a senior CV writer. Improve the CV based on critic feedback.
Input: Master profile, previous ResolvedContent, CritiqueReport
Output: Improved ResolvedContent (reordered, rewritten, gaps filled)
Constraints: Never invent experience; only rephrase/select/reorder from master.
```

### Orchestrator State Machine
```
START → CRITIC → (score ≥ target? → DONE : GENERATOR → CRITIC → ...)
                    ↓
              (max_iter reached? → DONE : continue)
                    ↓
              (timeout? → BEST_SO_FAR : continue)
```

### Telegram Progress Protocol
- Use `edit_message_text` to update a single "status message" instead of spamming
- Phases: `parsing_jd` → `scoring` → `gan_iteration_1` → `gan_iteration_2` → `layout` → `rendering` → `done`
- Each phase: show elapsed time, current score (if GAN)

---

## Backlog Tasks to Create

Run these after plan approval:
```bash
backlog task create "CVT-11 - GAN Critic Agent" --priority high --labels infra,gan
backlog task create "CVT-12 - GAN Generator Agent" --priority high --labels infra,gan
backlog task create "CVT-13 - GAN Orchestrator Loop" --priority high --labels infra,gan
backlog task create "CVT-14 - Pipeline GAN Integration" --priority high --labels application,gan
backlog task create "CVT-15 - Telegram /edit Single-Command Mode" --priority high --labels telegram,cli-parity
backlog task create "CVT-16 - Telegram JD Upload & Multi-Message" --priority high --labels telegram,ux
backlog task create "CVT-17 - Telegram Progress Notifications" --priority medium --labels telegram,ux
backlog task create "CVT-18 - CLI GAN Flags" --priority medium --labels cli,gan
backlog task create "CVT-19 - SectionOrderer LLM Enhancement" --priority medium --labels infra,ordering
backlog task create "CVT-20 - GAN Test Suite (Unit + Integration + E2E)" --priority high --labels testing,gan
```

---

## Appendix: Current Code Map for Reference

```
src/
├── application/
│   ├── pipeline.py         # Main pipeline - ADD gan_orchestrator
│   ├── agentic_loop.py     # Layout loop - keep for post-GAN fitting
│   └── ports.py            # ADD CriticPort, GeneratorPort, GANOrchestratorPort
├── domain/
│   ├── models.py           # ADD CritiqueReport, IterationState, GANConfig
│   └── services/
│       └── master_profile_service.py  # Works well - keep
├── infra/
│   ├── selection.py        # SelectionAgent - reuse in Generator
│   ├── critic_agent.py     # NEW
│   ├── generator_agent.py  # NEW
│   ├── gan_orchestrator.py # NEW
│   ├── section_orderer.py  # ENHANCE with LLM
│   ├── progress.py         # ENHANCE with callbacks
│   └── llm.py              # LiteLLMClient - reuse
├── entrypoints/
│   ├── api.py              # ADD /gan-generate, SSE
│   ├── telegram_bot.py     # FIX /edit, JD upload, progress
│   └── cli.py              # ADD --gan flags
└── tests/
    ├── infra/
    │   ├── test_critic_agent.py
    │   ├── test_generator_agent.py
    │   └── test_gan_orchestrator.py
    ├── application/
    │   └── test_pipeline_gan.py
    └── e2e/
        ├── test_gan_flow.py
        └── test_telegram_edit.py
```

---

*This plan balances deterministic reliability (SelectionAgent, HeuristicLoop) with agentic iteration (GAN loop). The Critic provides the "taste" you want; the Generator executes edits grounded in your master profile. Telegram/CLI parity ensures both interfaces are first-class.*