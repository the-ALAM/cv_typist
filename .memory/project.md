---
name: project
description: Current state, open issues, key files — update every session with meaningful changes
metadata:
  type: project
  updated: 2026-09-02
  commit: 0584a21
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
| **Eval Flywheel — CVT-22 parent (corpus, live compare, feedback, learning/promotion)** | ✅ Complete (CVT-22.1–22.4 + CVT-25) |
| **CVT-3 — Progress feedback (CLI bars, SSE, error hints)** | ✅ Complete |
| **CVT-37 — Upstream update preview** | ✅ Complete |
| Tests passing | ✅ 957 tests |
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
| `src/evals/` | Evaluation flywheel subsystem (see below) |
| `src/evals/corpus.py` + `models.py` | 20 synthetic profile-safe scenarios + typed schema (CVT-22.4/22.1) |
| `src/evals/runner.py` | Deterministic hard-gate runner (offline, no LLM) |
| `src/evals/live_runner.py` + `judge.py` | Live LM Studio smoke/compare + blinded pairwise judge |
| `src/evals/feedback.py` + `storage.py` | FeedbackService + append-only JSONL store (gitignored) |
| `src/evals/learning.py` + `promotion.py` + `versions.py` | Failure clustering, proposals, human-gated promotion, rollback registry |
| `src/infra/application_optimizer.py` | Critic/defender/reviser optimizer (CVT-25, `--optimize`) |
| `src/domain/optimization.py` + `feedback.py` | Frozen optimizer + feedback domain models |
| `tools/check_upstream_updates.py` | Tag-only upstream update preview + safe merge (CVT-37) |
| `src/entrypoints/cli.py` | CLI with typer (evaluate, review, cover-letter, outcome, template, profile-edit, feedback, --optimize) |
| `src/entrypoints/api.py` | FastAPI with 13+ endpoints |
| `skills/*.md` | Externalized agent prompts + candidate profile (10+ files) |
| `templates/resume.typ.j2` | Typst template with `\| te` escaping |
| `templates/cover_letter/main.typ` | Typst cover-letter template |
| `templates/*/manifest.toml` | Template manifests |
| `docs/STATUS.md` | Detailed component and test status |
| `docs/system-features.md` | Feature inventory (this section) |
| `SETUP.md` | Comprehensive setup guide |

## Open issues

- `.memory/` integration is new — needs hooks (session-canary, memory-reminder); session-canary.sh does not exist yet
- Web UI / real-time preview (CVT-2 parked; GET /preview returns 501)
- **Deferred: live LM Studio pairwise comparison** — host wedged (24GB; gpt-oss-20b/qwen3.8/qwen3.6 frozen, only qwen3-14b responds). Retry procedure + one-model-at-a-time constraint recorded in CVT-22.1 notes. Not a blocker — code verified via 37 mocked tests
- **Parked backlog:** CVT-2 (Web UI), CVT-4 (LLM caching), CVT-34 (Phase 9 Behavioral Profile), CVT-36 (Phase 11 Salary), CVT-5 (PDF preview)
- Template marketplace / plugin architecture (speculative)
- Performance and caching improvements (CVT-4)
- 54 pre-existing ruff errors in `src/domain/actions.py`, `models.py`, entrypoints (B008 etc.) — untouched, predate this work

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
