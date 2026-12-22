---
name: architecture
description: Hexagonal layered architecture, data flow, loop strategies, entry points
metadata:
  type: project
  updated: 2026-12-22
  commit: 6d425b0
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

## Entry Points

### CLI (`entrypoints/cli.py`)
- `cv-typist` command with `--master`, `--config`, `--jd`, `--model`, `--agentic` flags
- `ingest` subcommand for resume parsing
- `generate` subcommand combining all Phase 5 features

### API (`entrypoints/api.py`)
- `POST /generate` — synchronous PDF generation
- `POST /tailor` — async background generation
- `GET /status/{job_id}` — check async job status
- `GET /history` — paginated generation history
- `GET /preview` — returns 501 (deferred)
- `POST /ingest`, `/parse-jd`, `/cover-letter`, `/gap-analysis`

## Repo structure

```
cv_typist/
├── .memory/                  ← Knowledge bundle (this directory)
├── src/
│   ├── domain/               ← Pure models, no dependencies
│   ├── application/          ← Ports, loops, pipeline
│   ├── infra/                ← Renderer, LLM, cache, 13 agents
│   │   ├── job_evaluator.py  # Eligibility gate + fit scoring
│   │   ├── application_reviewer.py  # Drafter→reviewer pass
│   │   ├── verifier.py   # ATS text-layer + style verification
│   │   ├── style_verifier.py     # Deterministic writing-style checks
│   │   ├── template_registry.py  # Template manifest registry
│   │   ├── application_tracker.py # Application archive + CSV ledger
│   │   └── cover_letter.py       # CoverLetterAgent + CoverLetterRenderer
│   └── entrypoints/          ← Thin wrappers (CLI, API, Telegram bot)
├── skills/                   ← Externalized prompts + generated profile view
│   ├── 01-candidate-profile.md  # Generated read-only view from data/master.yaml
│   ├── 02-behavioral-profile.md
│   ├── 03-writing-style.md
│   ├── job_evaluation.md
│   ├── application_reviewer.md
│   └── cover_letter.md
├── templates/                ← Typst templates with | te filter
│   ├── resume.typ.j2         # Jinja2 + Typst CV template
│   ├── cover_letter/         # Typst cover-letter template
│   └── <name>/               # Registered templates (add-template)
├── documents/                ← Application archives + job_search_tracker.csv (outcome)
├── tests/                    ← 916 full tests (offline gate 24, CI-selected 859); domain/app/infra/evals/regression/e2e
├── data/                     ← Example master/config; private gitignored master.yaml
├── output/                   ← Generated PDFs, cache, history, atomic run packages
└── docs/                     ← Status, architecture, phase docs; docs/legacy archived malformed Backlog docs
```

## See Also

- [philosophy.md](philosophy.md) — design principles behind this architecture
- [domain.md](domain.md) — domain-specific rules and failure patterns
- [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md) — original architecture document
