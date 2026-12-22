---
name: project
description: Current state, open issues, key files — update every session with meaningful changes
metadata:
  type: project
  updated: 2026-12-22
  commit: 6d425b0
---

# Project

## What this is

**Agentic CV Tailoring Engine (ACTE).** Selects and fits experiences from a master YAML into a PDF resume via Jinja2 + Typst, enforcing a page-count constraint through a heuristic loop. Supports AI-powered selection, agentic layout control, and a full REST API with async generation.

## Current state

Reliability baseline (CVT-40, CVT-43–49, CVT-51) is landed on branch
`feat/cvt-reliable-baseline`; CVT-50 publishes the verified status/handoff.

| Item | Status |
|------|--------|
| Phase 1 — CLI & Templating | ✅ Complete |
| Phase 2 — Constraint Engine | ✅ Complete |
| Phase 3 — AI Integration | ✅ Complete |
| Phase 4 — API & Persistence | ✅ Complete |
| Phase 5 — Agent Skills | ✅ Complete |
| Agentic Loop enhancement | ✅ Complete |
| **Phase 1 (Integration) — PDF Verification + ATS** | ✅ Complete (CVT-26, hardened CVT-44) |
| **Phase 2 (Integration) — Drafter-Reviewer** | ✅ Complete (CVT-27) |
| **Phase 3 (Integration) — Job Evaluation + Eligibility** | ✅ Complete (CVT-28) |
| **Phase 4 (Integration) — Profile Consolidation (SSOT)** | ✅ Complete (CVT-29) |
| **Phase 5 (Integration) — Writing Style Guardrails** | ✅ Complete (CVT-30) |
| **Phase 6 (Integration) — Template Registry + /add-template** | ✅ Complete (CVT-31) |
| **Phase 7 (Integration) — Application Tracker + /outcome** | ✅ Complete (CVT-32) |
| **Phase 8 (Integration) — Security Model** | ✅ Complete (CVT-33) |
| **Phase 10 (Integration) — Cover Letter (Typst)** | ✅ Complete (CVT-35) |
| **Reliability baseline (CVT-40, 43–51)** | ✅ Complete: offline self-contained Typst render, verifier/run-writer contracts, grounded gap analysis, 21-scenario evals, golden PDF regression suite, required CI PDF gate |
| Tests passing | ✅ Required offline gate 24 passed / 1 skipped / 12 deselected; CI-selected 858 passed / 5 skipped / 57 deselected; full local 915 passed / 2 skipped / 3 deselected |
| .memory/ knowledge bundle | ✅ Updated |

See `docs/STATUS.md` and Backlog doc-8
(`backlog/docs/plans/reliable-cv-generation/Verified-Reliability-Status-and-Agent-Handoff.md`)
for measured commands and handoff details.

## Operational setup

User profile is private at `data/master.yaml` (gitignored). Create from
`data/master_example.yaml` and edit, or seed via `ingest`. Config examples use
`data/config_example.yaml`; `.env` is optional for deterministic runs and needed
only for AI-provider features. Every run can emit an atomic package under
`output/runs/<UTC>_<run_id>/` via `RunArtifactWriter`.

## Key files

| File | Purpose |
|------|---------|
| `CLAUDE.md` | Hard rules, session canary, task/commit/branch discipline |
| `.memory/index.md` | Entry point for all project context |
| `src/domain/models.py` | MasterExperience, TailoredConfig, ResolvedContent, ParsedJD, GapItem (`evidence_ids`) |
| `src/domain/state.py` | GenerationState (frozen dataclass with apply_action) |
| `src/domain/actions.py` | Action types: SpacingAction, FontAction, PruneAction, etc. |
| `src/domain/exceptions.py` | ACTEError hierarchy (incl. `GapGroundingError`) |
| `src/domain/verification.py` | VerificationResult, VerificationCheck, KeywordMatch |
| `src/domain/run.py` | GenerationRun manifest/status models incl. `grounding_failures` |
| `src/domain/template.py` | TemplateManifest, ActiveTemplate |
| `src/domain/application.py` | TrackerEntry, Outcome, ApplicationArchive |
| `src/application/ports.py` | Protocol classes: RendererPort, LLMClientPort, CachePort, LoopAdvisorPort, VerifierPort, ReviewerPort, ArtifactWriterPort |
| `src/application/loop.py` | HeuristicLoop — deterministic A→B→C→D page fitting |
| `src/application/agentic_loop.py` | AgenticLoop — AI-guided adjustments |
| `src/application/pipeline.py` | Full orchestration, gap grounding preservation/failures |
| `src/infra/renderer.py` | Jinja2 + Typst + `\| te` with real Typst literal escaping |
| `src/infra/verifier.py` | Stable PDF check contract + pypdf degraded fallback |
| `src/infra/style_verifier.py` | Deterministic writing-style checks incl. pypdf cover-letter parsing |
| `src/infra/run_artifacts.py` | Atomic run packages, FAILED/PARTIAL manifests, grounded gap report Markdown |
| `src/infra/gap_analysis.py` | GapAnalysisAgent + evidence-ID/suggestion grounding |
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
| `src/evals/{models,corpus,runner}.py` | 21-scenario deterministic evaluation corpus + gates |
| `src/entrypoints/cli.py` | CLI (`generate`, `quick-apply`, `evaluate`, `review`, `cover-letter`, `outcome`, `profile-edit`, `add-template`) |
| `src/entrypoints/api.py` | FastAPI endpoints |
| `skills/*.md` | Externalized agent prompts (incl. updated `gap_analysis.md`) |
| `templates/resume.typ.j2` | Self-contained Typst template with `\| te` + `#text(...)` insertion |
| `templates/cover_letter/main.typ` | Typst cover-letter template |
| `tests/evals/` | 21-scenario deterministic gate tests |
| `tests/regression/` | Golden PDF/package regression fixtures, tests, retained golden output |
| `.github/workflows/ci.yml` | Required `pdf-quality-gate` job |
| `docs/STATUS.md` | Current verified component/test status |
| `SETUP.md` | Setup and usage guide |
| `README.md` | Project overview and exact commands |

## Open issues / optional work

- `.memory/` hooks (session-canary, memory-reminder) not yet added.
- Web UI / real-time preview (GET `/preview` returns 501).
- Optional live-provider eval tasks and future phases: CVT-22.1/22.2/22.3, CVT-25,
  CVT-34 (behavioral profile), CVT-36 (salary benchmarking), CVT-37 (upstream preview).
- `pdftotext` absent → degraded pypdf verification still runs checks with warning;
  install poppler for preferred extraction.
- Custom registered non-default templates with external Typst packages may have
  their own prerequisites; missing packages fail clearly with RenderError.
- Real `data/master.yaml` must be populated privately by the user.

## Environment Variables

| Variable | Required | Default | Purpose |
|----------|----------|---------|---------|
| `OPENAI_API_KEY` | For AI features | — | LLM provider key |
| `ACTE_CACHE_DIR` | No | `output/cache` | Content cache directory |
| `ACTE_HISTORY_DIR` | No | `output/history` | History storage |
| `ACTE_RUNS_DIR` | No | `output/runs` | Atomic run package directory |
| `ACTE_TEMPLATES_DIR` | No | `templates` | Templates directory |
| `ACTE_TEMPLATE_NAME` | No | `resume.typ.j2` | Template filename |
| `ACTE_MASTER_PATH` / `ACTE_CONFIG_PATH` | No | `data/master.yaml` / `data/config_example.yaml` | CLI defaults |

## See Also

- [roadmap.md](roadmap.md) — milestone status
- [philosophy.md](philosophy.md) — design principles
- [docs/STATUS.md](../docs/STATUS.md) — detailed component inventory
