---
name: philosophy
description: Core design principles for cv_typist — read before any architectural decision
metadata:
  type: project
  updated: 2026-09-02
  commit: 0584a21
---

# Philosophy

## Core principles

1. **Strict layering with dependency enforcement.** `application/` must never import from `infra/`. This is enforced by tests and is the single most important architectural invariant. Ports & Adapters (Protocol classes) keep the boundary clean.

2. **Immutable state.** `GenerationState` is a frozen dataclass. All mutations produce new instances via `apply_action()` and `add_warning()`. This makes the audit trail trivial (every action is appended) and eliminates mutation bugs.

3. **ResolvedContent as the AI↔Layout boundary.** The selection/boundary is the hard separation between AI concerns and layout concerns. No AI data reaches the layout without passing through this typed boundary. Never bypass it.

4. **Heuristic before agentic.** The deterministic HeuristicLoop comes first. The AgenticLoop is an alternative for users who want LLM-guided adjustments, but the fallback is always deterministic. The baseline must work without any LLM.

5. **Lazy imports for layer purity.** The pipeline uses lazy imports (import inside methods) to maintain layer separation at runtime. `entrypoints/` may import everything; `application/` may not touch `infra/`.

6. **Protocol-based testing.** All port dependencies are `Protocol` classes. A 3-line mock renderer can test the full HeuristicLoop. External dependencies (LLM, filesystem, Typst binary) are always injected, never imported directly.

7. **Prompt externalization.** All agent prompts live in `skills/*.md` files, loaded at runtime by `skill_loader.py`. Changing behavior means editing markdown, not Python. Prompts are dual-purpose: runtime source + AI assistant reference.

8. **Audit trail by design.** Every adjustment to page layout emits a frozen action dataclass appended to `GenerationState.actions`. The full decision history is available in the `GenerationArtifact.action_log`.

9. **No speculative abstractions.** Ports were added when a real second implementation existed. The cache layer exists because Phase 4 needed it. No interfaces for hypothetical future requirements.

10. **Learning is controlled, auditable, reversible — never self-modifying.** The eval flywheel (CVT-22) may propose prompt/skill/config improvements, but proposals never self-promote: promotion requires hard gates + aggregate W/L/T gain + protected-scenario tolerance + an explicit human approval token, every step lands in append-only audit logs, and rollback is a first-class operation. Candidate corrections from user feedback are the only automated write path into `data/master.yaml`, and only through `MasterProfileService` with provenance after an explicit confirmation. Same model may never be sole generator and judge.

11. **Optimizer is an optional enhancement, never a replacement.** The critic/defender/reviser pass (CVT-25) runs only AFTER the standard draft+review completes, must beat the standard draft through the same hard gates to be kept, and any failure/timeout/invalid output preserves the standard draft verbatim with degradation recorded. The default workflow must work identically with the optimizer absent.

## When to break the rules

- **Lazy import overhead**: if the pipeline becomes a performance bottleneck, consider a DI container instead of manual wiring
- **More than two loop strategies**: if a third loop type is needed, extract a LoopStrategy interface instead of adding more `if` branches
- **Prompt files too numerous**: if `skills/` exceeds 20 files, consider subdirectories by agent category

## See Also

- [architecture.md](architecture.md) — how these principles manifest
- [domain.md](domain.md) — domain-specific rules that follow from these principles
