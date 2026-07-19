---
name: roadmap
description: Milestone status and future plans
metadata:
  type: project
  updated: 2026-07-19
  commit: initial
---

# Roadmap

## Current milestone: M0 — All Phases Complete

**Status:** ✅ Complete

**Exit gate:** Pipeline produces tailored PDFs from CLI and API with all 5 phases active. 218 tests passing.

### Completed

- [x] Phase 1: CLI & Templating — YAML → Pydantic → Jinja2 → Typst → PDF
- [x] Phase 2: Constraint Engine — HeuristicLoop with A→B→C→D fitting
- [x] Phase 3: AI Integration — SelectionAgent + GroundingGuard + LiteLLM
- [x] Phase 4: API & Persistence — FastAPI with async generation, history, cache
- [x] Phase 5: Agent Skills — 9 agents (Ingestion, JD Parser, Summary, Keywords, Template, Cover Letter, Gap Analysis, Bullets, Section Order)
- [x] Agentic Loop — LLM-guided layout controller
- [x] .memory/ knowledge bundle — this directory

## Next milestone: M1 — Production Hardening

**Status:** Not started

**Goal:** Make ACTE reliable for regular use with multiple LLM providers and a basic web UI.

### Tasks

- [ ] Add `.claude/hooks/` (session-canary, memory-reminder)
- [ ] Multi-provider LLM support (OpenRouter, Anthropic via litellm)
- [ ] Web UI / real-time preview (GET /preview from 501 → functional)
- [ ] Enhanced error handling & user-facing progress feedback
- [ ] `backlog` MCP integration tracking

## Future considerations (M2+)

- Template marketplace / plugin architecture for community templates
- Performance & caching improvements (Redis cache backend, render caching)
- CI/CD pipeline with GitHub Actions
- Docker containerization
- Multi-language CV support
- PDF generation queue / rate limiting

## Deferred

- Auto-update checking for skills/ prompts
- Analytics on selection effectiveness
- A/B testing for template variants

## See Also

- [project.md](project.md) — current state
- [docs/STATUS.md](../docs/STATUS.md) — detailed component inventory
