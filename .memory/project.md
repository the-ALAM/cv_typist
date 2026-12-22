---
name: project
description: Current state, open issues, key files — update every session with meaningful changes
metadata:
  type: project
  updated: 2026-12-23
  commit: fc58e1e
---

# Project

## What this is

**Agentic CV Tailoring Engine (ACTE).** Selects and fits experiences from a master YAML into a PDF resume via Jinja2 + Typst, enforcing a page-count constraint through a heuristic loop. Supports AI-powered selection, agentic layout control, and a full REST API with async generation.

## Current state

Reliability baseline (CVT-40, CVT-43–49, CVT-51) and the evaluation flywheel/
UX work (CVT-22 family, CVT-25, CVT-3, CVT-37) are merged into `master`
(`fc58e1e`); `feat/eval-flywheel-merge` consolidates the eval-flywheel branch
onto that SSOT after resolving integration conflicts and re-verifying gates.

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
| **Reliability baseline (CVT-40, 43–51)** | ✅ Complete: offline self-contained Typst render, verifier/run-writer contracts, grounded gap analysis, 29-scenario evals, golden PDF/package regression suite, required CI PDF gate |
| **Eval Flywheel — CVT-22 parent (corpus, live compare, feedback, learning/promotion)** | ✅ Complete (CVT-22.1–22.4 + CVT-25), merged with reliability baseline |
| **CVT-3 — Progress feedback (CLI bars, SSE, error hints)** | ✅ Complete |
| **CVT-37 — Upstream update preview** | ✅ Complete |
| Tests passing | ✅ **1028 passed, 2 skipped, 3 deselected** full; **971 passed, 5 skipped, 57 deselected** CI-selected; **25 passed, 1 skipped, 54 deselected** required offline PDF gate |
| .memory/ knowledge bundle | ✅ Updated |

See `docs/STATUS.md`, `.memory/agent-playbook.md`, and Backlog doc-10
(`backlog/docs/plans/reliable-cv-generation/doc-10 - Verified-Reliability-Status-and-Agent-Handoff.md`)
for measured commands, agent workflow, and handoff details.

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
| `.memory/agent-playbook.md` | Agent orientation, verified commands, invariants, editing/merge recipes |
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
| `src/infra/llm.py` | LiteLLMClient with exponential backoff, OpenCode Go/Zen headers/session, structured LLM events |
| `src/infra/summary_writer.py` | 2-line/170-char summary clamp, whole-year ceil prompt facts, master summary default |
| `src/infra/telemetry.py` | Structured text/JSONL logging, context fields, file-load hashes |
| `src/infra/selection.py` | SelectionAgent — AI experience scoring |
| `src/infra/grounding.py` | GroundingGuard — hallucination detection |
| `src/infra/cache.py` | ContentCache — file-based JSON cache |
| `src/infra/loader.py` | MasterExperience loader (YAML + MD profile) |
| `src/evals/{models,corpus,runner}.py` | 29-scenario deterministic evaluation corpus + hard gates |
| `src/evals/live_runner.py` + `judge.py` | Live LM Studio smoke/compare + blinded pairwise judge |
| `src/evals/feedback.py` + `storage.py` | FeedbackService + append-only JSONL store (gitignored) |
| `src/evals/learning.py` + `promotion.py` + `versions.py` | Failure clustering, proposals, human-gated promotion, rollback registry |
| `src/infra/application_optimizer.py` | Critic/defender/reviser optimizer (CVT-25, `--optimize`) |
| `src/domain/optimization.py` + `feedback.py` | Frozen optimizer + feedback domain models |
| `tools/check_upstream_updates.py` | Tag-only upstream update preview + safe merge (CVT-37) |
| `src/entrypoints/cli.py` | CLI (`generate`, `quick-apply`, `evaluate`, `review`, `cover-letter`, `feedback`, `outcome`, `profile-edit`, `add-template`, `--optimize`) |
| `src/entrypoints/api.py` | FastAPI endpoints incl. SSE `/events/{job_id}` and `optimization_level` |
| `skills/*.md` | Externalized agent prompts incl. updated `gap_analysis.md` + `application_optimizer.md` |
| `templates/resume.typ.j2` | Self-contained Typst template matching reference CV layout with `\| te` + `#text(...)` insertion |
| `templates/cover_letter/main.typ` | Typst cover-letter template |
| `tests/evals/` | 29-scenario deterministic gate tests |
| `tests/regression/` | Golden PDF/package regression fixtures, reference-CV ground-truth parity scenario, retained golden output |
| `.github/workflows/ci.yml` | Required `pdf-quality-gate` (incl. reference parity) + CI-selected offline tests + offline E2E job |
| `.claude/settings.json` | Tool allowlist (unsafe binaries disallowed by security guards) |
| `docs/STATUS.md` | Current verified component/test status |
| `SETUP.md` | Setup and usage guide |
| `README.md` | Project overview and exact commands |

## Open issues / optional work

- `.memory/` hooks (session-canary, memory-reminder) are not configured in this checkout; rules live in `CLAUDE.md`.
- Note: `data/config.yaml` is a private copy of `data/config_example.yaml`; tracked docs/examples must reference `data/config_example.yaml` so fresh clones work.
- Web UI / real-time preview (CVT-2 parked; GET `/preview` returns 501).
- **Deferred: live LM Studio pairwise comparison** — host wedged (24GB; gpt-oss-20b/qwen3.8/qwen3.6 frozen, only qwen3-14b responds). Retry procedure + one-model-at-a-time constraint recorded in CVT-22.1 notes. Code verified via mocked contract tests.
- Optional/future backlog: CVT-4 (LLM caching), CVT-34 (Phase 9 Behavioral Profile), CVT-36 (Phase 11 Salary), CVT-5 (PDF preview), template marketplace/plugin architecture.
- `pdftotext` absent → degraded pypdf verification still runs checks with warning; install poppler for preferred extraction.
- Custom registered non-default templates with external Typst packages may have their own prerequisites; missing packages fail clearly with RenderError.
- Real `data/master.yaml` must be populated privately by the user.

## Environment Variables

| Variable | Required | Default | Purpose |
|----------|----------|---------|---------|
| `OPENAI_API_KEY` | For AI features | — | LLM provider key |
| `OPENCODE_API_KEY` | For OpenCode Go/Zen | — | OpenCode API key (`--provider opencode_go|opencode_zen`) |
| `OPENCODE_SESSION_ID` | No | generated | Stable `x-opencode-session` header for OpenCode |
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
