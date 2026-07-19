---
name: architecture
description: Hexagonal layered architecture, data flow, loop strategies, entry points
metadata:
  type: project
  updated: 2026-07-19
  commit: initial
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

All four are `Protocol` classes. The loops consume protocols, never concrete infra types. A 3-line mock renderer can test the full HeuristicLoop.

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
  → GapAnalysisAgent → gap report
```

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
│   ├── infra/                ← Renderer, LLM, cache, 9 agents
│   └── entrypoints/          ← CLI + API
├── skills/                   ← 13 externalized prompt files
├── templates/                ← Typst templates with | te filter
├── tests/                    ← 218 tests across domain/app/infra/e2e
├── data/                     ← Example master YAML + config
├── output/                   ← Generated PDFs, cache, history
└── docs/                     ← Status, architecture, phase docs
```

## See Also

- [philosophy.md](philosophy.md) — design principles behind this architecture
- [domain.md](domain.md) — domain-specific rules and failure patterns
- [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md) — original architecture document
