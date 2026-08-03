---
name: project
description: Current state, open issues, key files — update every session with meaningful changes
metadata:
  type: project
  updated: 2026-08-03
  commit: c61c0ab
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
| **Phase 1 (Integration) — PDF Verification + ATS** | ✅ Complete (CVT-26) |
| **Phase 2 (Integration) — Drafter-Reviewer** | ✅ Complete (CVT-27) |
| **Phase 3 (Integration) — Job Evaluation + Eligibility** | ✅ Complete (CVT-28) |
| **Phase 4 (Integration) — Profile Consolidation (SSOT)** | ✅ Complete (CVT-29) |
| **Phase 5 (Integration) — Writing Style Guardrails** | ✅ Complete (CVT-30) |
| **Phase 6 (Integration) — Template Registry + /add-template** | ✅ Complete (CVT-31) |
| **Phase 7 (Integration) — Application Tracker + /outcome** | ✅ Complete (CVT-32) |
| **Phase 8 (Integration) — Security Model** | ✅ Complete (CVT-33) |
| **Phase 10 (Integration) — Cover Letter (Typst)** | ✅ Complete (CVT-35) |
| Tests passing | ✅ 640 tests |
| .memory/ knowledge bundle | ✅ Updated |

## Key files

| File | Purpose |
|------|---------|
| `CLAUDE.md` | Hard rules, session canary, task/commit/branch discipline |
| `.memory/index.md` | Entry point for all project context |
| `src/domain/models.py` | MasterExperience, TailoredConfig, ResolvedContent, ParsedJD |
| `src/domain/state.py` | GenerationState (frozen dataclass with apply_action) |
| `src/domain/actions.py` | Action types: SpacingAction, FontAction, PruneAction, etc. |
| `src/domain/exceptions.py` | ACTEError hierarchy |
| `src/domain/verification.py` | VerificationResult, VerificationCheck, KeywordMatch |
| `src/domain/template.py` | TemplateManifest, ActiveTemplate |
| `src/domain/application.py` | TrackerEntry, Outcome, ApplicationArchive |
| `src/application/ports.py` | Protocol classes: RendererPort, LLMClientPort, CachePort, LoopAdvisorPort, VerifierPort, ReviewerPort |
| `src/application/loop.py` | HeuristicLoop — deterministic A→B→C→D page fitting |
| `src/application/agentic_loop.py` | AgenticLoop — AI-guided adjustments |
| `src/application/pipeline.py` | Full orchestration pipeline |
| `src/infra/renderer.py` | Jinja2 + Typst + `\| te` filter |
| `src/infra/verifier.py` | PDF verification + ATS text-layer + style checks |
| `src/infra/style_verifier.py` | Deterministic writing-style checks |
| `src/infra/template_registry.py` | Template manifest registry + test compile |
| `src/infra/application_tracker.py` | Application archive + CSV ledger |
| `src/infra/job_evaluator.py` | Eligibility gate + fit scoring |
| `src/infra/application_reviewer.py` | Drafter→reviewer pass |
| `src/infra/cover_letter.py` | CoverLetterAgent + CoverLetterRenderer |
| `src/infra/llm.py` | LiteLLMClient with exponential backoff |
| `src/infra/selection.py` | SelectionAgent — AI experience scoring |
| `src/infra/grounding.py` | GroundingGuard — hallucination detection |
| `src/infra/cache.py` | ContentCache — file-based JSON cache |
| `src/infra/loader.py` | MasterExperience loader (YAML + MD profile) |
| `src/entrypoints/cli.py` | CLI with typer (evaluate, review, cover-letter, outcome, template, profile-edit) |
| `src/entrypoints/api.py` | FastAPI with 13+ endpoints |
| `skills/*.md` | Externalized agent prompts + candidate profile (10+ files) |
| `templates/resume.typ.j2` | Typst template with `\| te` escaping |
| `templates/cover_letter/main.typ` | Typst cover-letter template |
| `templates/*/manifest.toml` | Template manifests |
| `docs/STATUS.md` | Detailed component and test status |
| `docs/system-features.md` | Feature inventory (this section) |
| `SETUP.md` | Comprehensive setup guide |

## Open issues

- `.memory/` integration is new — needs hooks (session-canary, memory-reminder)
- Multi-provider LLM support beyond OpenAI (OpenRouter, Anthropic)
- Web UI / real-time preview (GET /preview returns 501)
- Enhanced error handling and progress feedback for long operations
- Template marketplace / plugin architecture (speculative)
- Performance and caching improvements
- **Phase 9 (Integration) — Behavioral Profile Skill** (CVT-34) — PI/DISC, energizing/draining tasks, feeds evaluation tone check
- **Phase 11 (Integration) — Salary Benchmarking** (CVT-36) — optional, BYO data
- **Phase 12 (Integration) — Upstream Update Preview** (CVT-37) — check_upstream_updates.py
- **CVT-21 Grounding Guard: Strengthen LLM Output Validation**
- **CVT-22 Golden Dataset & Regression Tests**
- **CVT-18/20/23/24 Telegram/CLI parity, fast-path endpoints, output folders**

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
