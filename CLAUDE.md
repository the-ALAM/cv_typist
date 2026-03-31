# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# Install dependencies
uv sync --group dev

# Run tests
uv run pytest                                      # all tests
uv run pytest tests/domain/ -v                     # fast unit tests (zero I/O)
uv run pytest tests/application/ -v               # loop tests (mocked ports)
uv run pytest tests/infra/ -v -m "not integration" # infra tests
uv run pytest tests/e2e/test_phase1.py -v          # Phase 1 gate
uv run pytest tests/e2e/test_phase2.py -v          # Phase 2 gate
uv run pytest tests/application/test_loop.py::TestHeuristicLoopInterface -v  # single class

# Lint
uv run ruff check src/ tests/        # check
uv run ruff check src/ tests/ --fix  # auto-fix

# Run CLI
uv run python -m src.entrypoints.cli \
  --master data/master_example.yaml \
  --config data/config_example.yaml \
  --output output/resume.pdf

# Run CLI with AI selection
uv run python -m src.entrypoints.cli \
  --master data/master_example.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt \
  --output output/resume.pdf

# Run CLI with agentic loop
uv run python -m src.entrypoints.cli \
  --master data/master_example.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt \
  --agentic \
  --output output/resume.pdf
```

## Architecture

**CV Typist** is an Agentic CV Tailoring Engine (ACTE). It selects and fits experiences from a master YAML into a PDF resume via Jinja2 + Typst, enforcing a page-count constraint through a heuristic loop.

### Layered Hexagonal Architecture (strict dependency order)

```
domain/       ← no src.* imports; pure Pydantic models, frozen dataclasses, exceptions
application/  ← domain/ only; NO infra imports (enforced by tests)
infra/        ← domain/ + application/ports + external libs
entrypoints/  ← wiring layer; may import all layers
```

`application/ports.py` defines `RendererPort`, `LLMClientPort`, `CachePort`, `LoopAdvisorPort` as `Protocol` classes. The `HeuristicLoop` depends only on these protocols, making it fully testable with a 3-line mock renderer.

### HeuristicLoop (`application/loop.py`) — Phase 2, fully implemented

The loop fits `ResolvedContent` into `TailoredConfig.max_pages`:

1. **Initial render** — return early if already fits
2. **Step A (Spacing)** — reduce margins + gutters up to 3 iterations; stall detection fast-forwards to Step B
3. **Step B (Font Binary Search)** — binary search from current size down to `min_font_size_pt`; falls back to linear descent if monotonicity is violated
4. **Step C (Section Pruning)** — removes whole sections (skills, projects, education)
5. **Step C-item (Experience Pruning)** — removes lowest-priority experiences; score = `alpha * match_score + (1-alpha) * priority`
6. **Step D** — if still oversized, emit warning and return anyway

Every adjustment emits a frozen action dataclass (`SpacingAction`, `FontAction`, `PruneAction`, etc.) appended to `GenerationState.actions` for the audit trail.

### AgenticLoop (`application/agentic_loop.py`) — AI-guided layout controller

Alternative to `HeuristicLoop` that asks an LLM advisor which adjustment to make per iteration. Enabled via `TailoredConfig.agentic_loop = True` and `--agentic` CLI flag.

Available adjustment strategies: spacing, font, rephrase_bullet (AI-shortens longest bullet), prune_section, prune_experience. Falls back to deterministic pruning if the advisor fails. Max 15 iterations.

### Immutable State (`domain/state.py`)

`GenerationState` is a frozen dataclass. Never mutate; always call `state.apply_action(action, new_page_count)` or `state.add_warning(msg)` to get a new instance.

### Rendering (`infra/renderer.py`)

Jinja2 renders Typst source; `typst-py` compiles it to PDF; `pypdf` counts pages. **Every user-supplied string in the template must use the `| te` filter** (escapes `\`, `"`, `#` for Typst). Skipping `| te` causes injection bugs.

### Key data flow

```
YAML files
  → infra/loader.py (Pydantic validation)
  → MasterExperience + TailoredConfig
  → [Phase 3] infra/selection.py → ResolvedContent   ← AI boundary
  → application/loop.py (HeuristicLoop)
  → infra/renderer.py (Jinja2 + Typst)
  → GenerationArtifact (pdf_bytes, action_log, warnings)
```

`ResolvedContent` is the hard boundary: everything above it is AI/selection; everything below is layout.

## Implementation Phases

| Phase | Status | Notes |
|-------|--------|-------|
| 1 — CLI & Templating | ✅ Complete | All 5 gate tests pass |
| 2 — Constraint Engine | ✅ Complete | 11 gate tests pass |
| 3 — AI Integration | ✅ Complete | 8 e2e gate tests pass (mocked LLM) |
| 4 — API & Persistence | ✅ Complete | 14 e2e gate tests pass |
| 5 — Agent Skills | ✅ Complete | 9 agents, 62 new tests (218 total) |

## Skill Files (Externalized Prompts)

Agent prompts live in `skills/*.md` as reusable markdown. Each file serves dual purpose:

1. **Runtime prompt source** — loaded by `src/infra/skill_loader.py` at startup
2. **AI assistant context** — reference with `@skills/ingestion.md` in Claude Code / Cursor

To change an agent's behavior, edit the `## System Prompt` section in the skill file — no Python changes needed. See `skills/README.md` for the full inventory.

## Key constraints / invariants

- `application/loop.py` must **never** import from `selection.py`, `grounding.py`, `llm.py`, or `litellm`
- All custom exceptions inherit from `ACTEError` in `domain/exceptions.py`
- `MasterExperience` validates that all experience `id` fields are unique
- `LayoutParams` fields have explicit min/max bounds enforced by Pydantic
- Ruff line length is 100; target Python 3.12+

## Phase 5 — Agent Skills

### New Agents (all in `infra/`)

| Agent | File | LLM? | Purpose |
|-------|------|------|---------|
| **IngestionAgent** | `infra/ingestion.py` | Yes | Parse PDF/text → MasterExperience YAML |
| **JDParserAgent** | `infra/jd_parser.py` | Yes | Parse raw JD → structured `ParsedJD` |
| **SummaryWriter** | `infra/summary_writer.py` | Yes | Generate tailored professional summary |
| **KeywordOptimizer** | `infra/keyword_optimizer.py` | Yes | ATS keyword coverage audit + injection |
| **TemplateSelector** | `infra/template_selector.py` | No | Auto-select template by JD signals |
| **CoverLetterAgent** | `infra/cover_letter.py` | Yes | Generate tailored cover letter |
| **GapAnalysisAgent** | `infra/gap_analysis.py` | Yes | Identify requirement gaps with suggestions |
| **BulletEnhancer** | `infra/bullet_enhancer.py` | Yes | Rewrite bullets for impact (STAR format) |
| **SectionOrderer** | `infra/section_orderer.py` | No | Optimize section order by role type |

### New CLI Commands & Flags

```bash
# Ingest a resume to generate master YAML
uv run python -m src.entrypoints.cli ingest --input resume.pdf --output data/master.yaml

# Generate with new agent features
uv run python -m src.entrypoints.cli generate \
  --master data/master.yaml --config data/config.yaml --jd data/jd.txt \
  --generate-summary --enhance-bullets --cover-letter --gap-report --auto-template \
  --output output/resume.pdf
```

### New API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/ingest` | Parse text → MasterExperience JSON |
| POST | `/parse-jd` | Parse raw JD → structured ParsedJD |
| POST | `/cover-letter` | Generate tailored cover letter |
| POST | `/gap-analysis` | Analyze JD vs experience gaps |

### New Domain Models

- `ParsedJD`, `SkillRequirement` — structured job description
- `KeywordCoverage` — ATS keyword audit result
- `GapReport`, `GapItem` — gap analysis output
- `CoverLetterContent` — generated cover letter
- `TailoredConfig` new fields: `enhance_bullets`, `generate_summary`, `generate_cover_letter`, `auto_template`, `section_order`
- `ResolvedContent` new fields: `summary`, `section_order`
