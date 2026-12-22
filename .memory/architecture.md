---
name: architecture
description: Hexagonal layered architecture, data flow, loop strategies, entry points
metadata:
  type: project
  updated: 2026-12-23
  commit: fc58e1e
---

# Architecture

## Hexagonal Layered Architecture (strict dependency order)

```
domain/       ← no src.* imports; pure Pydantic models, frozen dataclasses, exceptions
application/  ← domain/ only; NO infra imports (enforced by tests)
infra/        ← domain/ + application/ports + external libs
entrypoints/  ← wiring layer; may import all layers
```

### Layer responsibilities

| Layer | Contains | Imports from |
|-------|----------|-------------|
| `domain/` | Models, state, actions, exceptions | Nothing in `src/` |
| `application/` | Port protocols, loops, pipeline | `domain/` only |
| `infra/` | Renderer, LLM, cache, agents | `domain/` + `application/ports` |
| `entrypoints/` | CLI, API, wiring | All layers |

## Ports & Adapters (Protocol classes)

Defined in `application/ports.py`:

- **RendererPort** — `render(content, config) -> PageCount`
- **LLMClientPort** — `complete(messages, model, max_tokens) -> str`
- **CachePort** — `get(key) -> Optional[ResolvedContent]`, `set(key, content)`
- **LoopAdvisorPort** — `advise(state, context) -> Action` (agentic loop only)
- **VerifierPort** — `verify_pdf_output(pdf_bytes, expected_pages, jd_keywords, template_manifest) -> VerificationResult` (Phase 1; stable check contract + pypdf degraded fallback)
- **ReviewerPort** — `review(cv_draft, cover_draft, parsed_jd, profile_sources) -> ReviewFeedback` (Phase 2)
- **ArtifactWriterPort** — writes atomic generation/run packages with truthful manifest/status (`COMPLETE`, `PARTIAL`, `FAILED`)

All are `Protocol` classes. The loops consume protocols, never concrete infra types. A 3-line mock renderer can test the full HeuristicLoop.

## HeuristicLoop vs AgenticLoop

### HeuristicLoop (`application/loop.py`)

Deterministic page-fitting state machine. Phases:

1. Initial render — early exit if fits
2. Step A — reduce margins/gutters (up to 3 iterations, stall → Step B)
3. Step B — binary search font size down to `min_font_size_pt` (linear fallback if non-monotonic)
4. Step C — prune sections (skills → projects → education)
5. Step C-item — prune experiences by score (`alpha * match_score + (1-alpha) * priority`)
6. Step D — emit oversized warning, return anyway

### AgenticLoop (`application/agentic_loop.py`)

LLM-guided alternative. Per iteration:
1. Ask LoopAdvisor which adjustment to make
2. Apply it (spacing / font / rephrase_bullet / prune_section / prune_experience)
3. Re-render, check progress
4. Deterministic fallback if advisor fails
5. Max 15 iterations

Enabled via `TailoredConfig.agentic_loop = True` or `--agentic` CLI flag.

## ResolvedContent Boundary

`ResolvedContent` is the hard AI↔layout boundary:

```
  [AI Side]                              [Layout Side]
  SelectionAgent                          HeuristicLoop / AgenticLoop
  GroundingGuard                          RendererPort
  JDParserAgent                           infra/renderer.py
  SummaryWriter                           GenerationState
  BulletEnhancer                          Action types
         ↓                                       ↑
         → → → ResolvedContent ← ← ←
```

- Never bypass ResolvedContent to pass AI data into layout
- Cache key includes `allow_rephrasing` to prevent stale content

## Data Flow

```
YAML files
  → infra/loader.py (Pydantic validation)
  → MasterExperience + TailoredConfig
  → infra/selection.py → ResolvedContent   ← AI boundary
  → application/loop.py (HeuristicLoop)
  → infra/renderer.py (Jinja2 + Typst)
  → GenerationArtifact (pdf_bytes, action_log, warnings)
```

With AI selection (Phase 3+):

```
MasterExperience + ParsedJD
  → SelectionAgent (LLM scoring)
  → GroundingGuard (hallucination check)
  → BulletEnhancer (optional STAR rewrite)
  → ResolvedContent
```

With agent skills (Phase 5):

```
Resume PDF / raw text
  → IngestionAgent → MasterExperience
Raw JD text
  → JDParserAgent → ParsedJD
Pipeline (optional):
  → SummaryWriter → professional summary
  → KeywordOptimizer → ATS keywords
  → TemplateSelector → template choice
  → SectionOrderer → section order
  → CoverLetterAgent → cover letter
  → GapAnalysisAgent → grounded gap report (canonical evidence_ids)
```

Every generate/quick-apply/API/Telegram run also persists an atomic run package
via `RunArtifactWriter` under `output/runs/<UTC>_<run_id>/` (cv.pdf, manifest,
verification, resolved content, tailoring plan, requested companion reports).
The default renderer uses self-contained Typst markup (`#text(...)` for user
strings) and does not fetch external packages.

## Integrated Apply Workflow (ai-job-search integration)

The full apply-equivalent flow chains these stages:

```
evaluate  →  draft  →  reviewer  →  verify  →  outcome
```

1. **evaluate** — `JobEvaluatorAgent`: eligibility gate (citizenship/visa/clearance) + LLM fit scoring (Technical 30%, Experience 25%, Behavioral 15%, Career 30%, Location pass/fail). Blocks generation (exit 1) if eligibility fails.
2. **draft** — `SelectionAgent` + `CoverLetterAgent` + `TemplateSelector`: select/rank experiences, apply enhancements, fit layout via HeuristicLoop/AgenticLoop, generate Typst cover letter.
3. **review** — `ApplicationReviewer`: critiques CV + cover letter against JD and grounding sources (`data/master.yaml` plus approved submitted-application archives). Part A: structured JSON edits applied deterministically. Part B: narrative suggestions surfaced.
4. **verify** — `PDFVerifier`: compiles Typst → page count → text extraction (`pdftotext`, pypdf fallback in degraded mode) → contact details, reading order, text integrity, keyword coverage, style guardrails (no em-dashes, no clichés, cited company claims), template rules. Stable check names: `page_count`, `text_layer`, `contact`, `reading_order`, `text_integrity`, `style_rule_<rule>`, `known_pitfalls`, `keyword_coverage`. `--verify-only` checks existing PDF.
5. **outcome** — `ApplicationTracker`: archives submitted docs to `documents/applications/{company}_{role}/`, updates `job_search_tracker.csv`, supports follow-up/thank-you drafts and fit-framework calibration.

## Template Registry & Cover Letters

- **TemplateRegistry** (`infra/template_registry.py`): discovers `templates/*/manifest.toml`, mandatory test compile, active template overrides compile command in renderer.
- **CoverLetterRenderer** (`infra/cover_letter.py`): Typst template at `templates/cover_letter/main.typ`, 1-page limit, language detection from JD, bullet font = body font.

## Evaluation Flywheel (`src/evals/`) — CVT-22 family

A quality subsystem beside the four layers: `evals/` imports domain + application + infra (same direction as entrypoints). `infra/run_artifacts.py` imports back into `evals.promotion` **lazily** (call time) to avoid an import cycle.

- **Corpus + hard gates** (`corpus.py`, `models.py`, `runner.py`) — 29 synthetic profile-safe scenarios (example.com emails enforced at schema level); offline deterministic runner renders real Typst PDFs via HeuristicLoop and evaluates gates: timeline, grounding, style, pdf_verification, artifact manifest. Never reads `data/master.yaml` (path guard). `evalgate` pytest marker runs in CI; `lmstudio_live` is opt-in.
- **Structured logging/telemetry** (`src/infra/telemetry.py`, `entrypoints/cli.py`) — stdlib formatter with `text` or pure JSONL stderr, `log_event`/`log_context`/`log_file_loaded`, CLI `.env` bootstrap, and `test-llm` key/connectivity probe. Events carry file hashes, provider/model/session/request metadata, and never log API keys/prompts/profile content.
- **OpenCode provider** (`src/infra/llm.py`) — `opencode_go`/`opencode_zen` map to LiteLLM `openai/<model>` with the OpenCode base URL, `x-opencode-session` (env or generated) + `cv-typist` User-Agent, and structured LLM lifecycle events.
- **Reference CV layout** — default `templates/resume.typ.j2` matches the LaTeX-style reference (New Computer Modern 12pt, 30pt margins, blue contact icons, small-caps rule headings, `–`/`•` bullets, inline skills, 2-page config) and `data/master_example.yaml` reflects the reference profile including its 2-line default `summary`. `tests/regression/test_reference_cv_parity.py` is the offline ground-truth scenario (reference token recall/precision, required facts, summary, 2 pages); `data/job_description.txt` targets that profile. Professional experience totals use ceil()-rounded whole years for prompts/manifests; generated summaries clamp to <=170 chars/2 lines.
- **Live comparison** (`live_runner.py`, `live_models.py`, `judge.py`, `report.py`) — smoke + two-variant compare via `LiteLLMClient`; telemetry per call (provider, model, prompt sha256, latency, retries); blinded pairwise judging (randomized sides, model identity hidden from judge prompt, every rubric verdict must cite artifact evidence); `assert_distinct_judge` forbids same-model generator+judge for promotion decisions.
- **Feedback** (`feedback.py`, `storage.py`, `domain/feedback.py`) — immutable append-only JSONL at `output/feedback/` (gitignored, fcntl-locked); candidate corrections flow preview → explicit confirm → `MasterProfileService` → `data/master.yaml` with `user_confirmed` provenance + audit linkage; system-quality events are a separate frozen type that structurally cannot carry corrections.
- **Learning / promotion / rollback** (`learning.py`, `promotion.py`, `versions.py`) — 10-category failure classification → clusters (≥2 occurrences, cited run IDs) → immutable proposals → shadow evaluation (isolated output, never touches production prompts/skills/config) → human-gated promotion (hard gates + aggregate W/L/T gain + protected-scenario tolerance + explicit approval token) → durable intent + interrupted-promotion detection → idempotent rollback. Active versions are recorded in every generation manifest (`GenerationRun.skill_versions`).
- **Optimizer (CVT-25)** — `Pipeline.run` accepts `optimization_level` (`standard` default | `optimize`); optimize runs AFTER the standard draft+review completes: critic → defender (cannot emit edits, model-level `extra="forbid"`) → reviser (unique-match patches only) → grounding/style/PDF gates per candidate → best **verified** draft retained (not last iteration). Failure/timeout/invalid output always preserves the standard draft and records degradation. Budgets: 2 iterations / 120s default, configurable.

## Entry Points

### CLI (`entrypoints/cli.py`)
- `generate` subcommand with `--master`, `--config`, `--jd`, `--model`, `--agentic`, `--optimize`, `--generate-summary`, `--cover-letter`, `--gap-report`, `--review`, `--style-check`, `--evaluate`, `--verify-only`
- `quick-apply`, `evaluate`, `ingest`, `outcome`, `profile-edit`, `template`, `add-template`
- `feedback` + `feedback correct` — record ratings/outcomes/corrections against run IDs; corrections show preview + explicit confirmation
- Default Typst compile uses bundled `typst-py`; exact default `typst compile {file}` in `run_compile` routed through binding; custom commands subprocess

### API (`entrypoints/api.py`)
- `POST /generate` — synchronous PDF generation
- `POST /tailor` — async background generation
- `GET /status/{job_id}` — check async job status
- `GET /events/{job_id}` — **SSE** progress streaming (replayable event history + live queue, heartbeats, terminal closure; CVT-3)
- `GET /history` — paginated generation history
- `GET /preview` — returns 501 (deferred)
- `POST /ingest`, `/parse-jd`, `/cover-letter`, `/gap-analysis`
- Requests accept `optimization_level: standard|optimize` (shared contract)

## Repo structure

```
cv_typist/
├── .memory/                  ← Knowledge bundle (this directory)
├── src/
│   ├── domain/               ← Pure models, no dependencies
│   │   ├── optimization.py   # Frozen optimizer contracts (CVT-25)
│   │   └── feedback.py       # Immutable feedback events (CVT-22.2)
│   ├── application/          ← Ports, loops, pipeline
│   ├── infra/                ← Renderer, LLM, cache, 13 agents
│   │   ├── job_evaluator.py  # Eligibility gate + fit scoring
│   │   ├── application_reviewer.py  # Drafter→reviewer pass
│   │   ├── application_optimizer.py # Critic/defender/reviser (CVT-25)
│   │   ├── verifier.py   # ATS text-layer + style verification
│   │   ├── style_verifier.py     # Deterministic writing-style checks
│   │   ├── template_registry.py  # Template manifest registry
│   │   ├── application_tracker.py # Application archive + CSV ledger
│   │   └── cover_letter.py       # CoverLetterAgent + CoverLetterRenderer
│   ├── evals/                ← Evaluation flywheel (CVT-22 family)
│   │   ├── corpus.py, models.py, runner.py   # 29-scenario corpus + hard gates
│   │   ├── live_runner.py, judge.py, report.py  # Live compare + blinded judging
│   │   ├── feedback.py, storage.py           # Feedback service + JSONL store
│   │   └── learning.py, promotion.py, versions.py  # Proposals, gates, rollback
│   └── entrypoints/          ← Thin wrappers (CLI, API, Telegram bot)
├── skills/                   ← Externalized prompts + generated profile view
│   ├── 01-candidate-profile.md  # Generated read-only view from data/master.yaml
│   ├── 02-behavioral-profile.md
│   ├── 03-writing-style.md
│   ├── application_optimizer.md  # Optimizer skill contract (CVT-25)
│   ├── job_evaluation.md
│   ├── application_reviewer.md
│   └── cover_letter.md
├── templates/                ← Typst templates with | te filter
│   ├── resume.typ.j2         # Jinja2 + Typst CV template
│   ├── cover_letter/         # Typst cover-letter template
│   └── <name>/               # Registered templates (add-template)
├── documents/                ← Application archives + job_search_tracker.csv (outcome)
├── tools/                    ← security_guards.py, check_upstream_updates.py (CVT-37)
├── tests/                    ← 1028 full (offline evalgate 25, CI-selected 971); domain/app/infra/evals/regression/e2e
├── data/                     ← Example master/config; private gitignored master.yaml
├── output/                   ← Generated PDFs, cache, history, atomic run packages, evals, feedback (gitignored)
└── docs/                     ← Status, architecture, phase docs, how-to-use, usage workflows; docs/legacy archived malformed Backlog docs
```

## See Also

- [philosophy.md](philosophy.md) — design principles behind this architecture
- [domain.md](domain.md) — domain-specific rules and failure patterns
- [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md) — original architecture document
