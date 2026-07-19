---
name: project
description: Current state, open issues, key files — update every session with meaningful changes
metadata:
  type: project
  updated: 2026-07-19
  commit: initial
---

# Project

## What this is

**Agentic CV Tailoring Engine (ACTE).** Selects and fits experiences from a master YAML into a PDF resume via Jinja2 + Typst, enforcing a page-count constraint through a heuristic loop. Supports AI-powered selection, agentic layout control, and a full REST API with async generation.

## Current state

| Item | Status |
|------|--------|
| Phase 1 — CLI & Templating | ✅ Complete |
| Phase 2 — Constraint Engine | ✅ Complete |
| Phase 3 — AI Integration | ✅ Complete |
| Phase 4 — API & Persistence | ✅ Complete |
| Phase 5 — Agent Skills | ✅ Complete |
| Agentic Loop enhancement | ✅ Complete |
| Tests passing | ✅ 218 tests (197 reported in STATUS.md + 21 Phase 5) |
| .memory/ knowledge bundle | ✅ Scaffolded |

## Key files

| File | Purpose |
|------|---------|
| `CLAUDE.md` | Hard rules, session canary, task/commit/branch discipline |
| `.memory/index.md` | Entry point for all project context |
| `src/domain/models.py` | MasterExperience, TailoredConfig, ResolvedContent, ParsedJD |
| `src/domain/state.py` | GenerationState (frozen dataclass with apply_action) |
| `src/domain/actions.py` | Action types: SpacingAction, FontAction, PruneAction, etc. |
| `src/domain/exceptions.py` | ACTEError hierarchy |
| `src/application/ports.py` | Protocol classes: RendererPort, LLMClientPort, CachePort, LoopAdvisorPort |
| `src/application/loop.py` | HeuristicLoop — deterministic A→B→C→D page fitting |
| `src/application/agentic_loop.py` | AgenticLoop — AI-guided adjustments |
| `src/application/pipeline.py` | Full orchestration pipeline |
| `src/infra/renderer.py` | Jinja2 + Typst + `\| te` filter |
| `src/infra/llm.py` | LiteLLMClient with exponential backoff |
| `src/infra/selection.py` | SelectionAgent — AI experience scoring |
| `src/infra/grounding.py` | GroundingGuard — hallucination detection |
| `src/infra/cache.py` | ContentCache — file-based JSON cache |
| `src/entrypoints/cli.py` | CLI with typer |
| `src/entrypoints/api.py` | FastAPI with 9 endpoints |
| `skills/*.md` | Externalized agent prompts (13 files) |
| `templates/resume.typ.j2` | Typst template with `\| te` escaping |
| `docs/STATUS.md` | Detailed component and test status |

## Open issues

- `.memory/` integration is new — needs hooks (session-canary, memory-reminder)
- Multi-provider LLM support beyond OpenAI (OpenRouter, Anthropic)
- Web UI / real-time preview (GET /preview returns 501)
- Enhanced error handling and progress feedback for long operations
- Template marketplace / plugin architecture (speculative)
- Performance and caching improvements

## Environment Variables

| Variable | Required | Default | Purpose |
|----------|----------|---------|---------|
| `OPENAI_API_KEY` | For AI features | — | LLM provider key |
| `ACTE_CACHE_DIR` | No | `output/cache` | Content cache directory |
| `ACTE_HISTORY_DIR` | No | `output/history` | History storage |
| `ACTE_TEMPLATES_DIR` | No | `templates` | Templates directory |
| `ACTE_TEMPLATE_NAME` | No | `resume.typ.j2` | Template filename |

## See Also

- [roadmap.md](roadmap.md) — milestone status
- [philosophy.md](philosophy.md) — design principles
- [docs/STATUS.md](../docs/STATUS.md) — detailed component inventory
