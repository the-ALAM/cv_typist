# ACTE — Current System Status

> Last updated after Phase 5 (Agent Skills) completion.

## What's Working

All five implementation phases are complete, plus the agentic loop enhancement.

### Phase 1: CLI & Templating ✅

The foundational pipeline:

```
YAML files → Pydantic validation → Jinja2 template → Typst compilation → PDF
```

```bash
uv run python -m src.entrypoints.cli \
  --master data/master_example.yaml \
  --config data/config_example.yaml \
  --output output/resume.pdf
```

### Phase 2: Constraint Engine ✅

The **HeuristicLoop** fits content to page limits via iterative adjustments:

1. **Step A (Spacing)** — reduce margins + gutters (up to 3 iterations, stall detection)
2. **Step B (Font)** — binary search from current size down to `min_font_size_pt` (monotone guard with linear fallback)
3. **Step C (Section Pruning)** — removes skills → projects → education sections
4. **Step C-item (Experience Pruning)** — removes lowest-scored experiences (`alpha * match_score + (1-alpha) * priority`)
5. **Step D** — emits oversized warning if still over

### Phase 3: AI Integration ✅

```bash
uv run python -m src.entrypoints.cli \
  --master data/master_example.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt \
  --output output/resume.pdf
```

- **SelectionAgent** — scores experiences by JD relevance via LLM, optional bullet rephrasing
- **GroundingGuard** — validates no hallucinated entities (regex fast-path + LLM fallback)
- **LiteLLMClient** — wraps litellm with exponential backoff retries
- **Pipeline** — orchestrates: cache check → AI selection → heuristic loop → PDF

### Phase 4: API & Persistence ✅

```bash
uvicorn src.entrypoints.api:app --reload
```

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/generate` | POST | Synchronous PDF generation |
| `/tailor` | POST | Async background generation |
| `/status/{job_id}` | GET | Check job status |
| `/history` | GET | Paginated generation history |
| `/preview` | GET | 501 (deferred) |

- **ContentCache** — file-based JSON cache keyed by `SHA256(master + jd + allow_rephrasing)`
- **History layer** — saves master, config, JD, PDF, action log, and warnings per run

### Agentic Loop ✅

```bash
uv run python -m src.entrypoints.cli \
  --master data/master_example.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt \
  --agentic \
  --output output/resume.pdf
```

Alternative to the fixed HeuristicLoop — an LLM advisor chooses the best adjustment per iteration:

| Strategy | Description |
|----------|-------------|
| `spacing` | Reduce margins/gutters |
| `font` | Reduce font size by 0.5pt |
| `rephrase_bullet` | AI shortens the longest bullet |
| `prune_section` | Remove skills/projects/education |
| `prune_experience` | Remove lowest-scored experience |

Falls back to deterministic pruning if the advisor fails. Max 15 iterations.

### Phase 5: Agent Skills ✅

Nine new agent skills extending the pipeline with AI-powered and rules-based capabilities:

```bash
# Ingest a resume to create master YAML
uv run python -m src.entrypoints.cli ingest --input resume.pdf --output data/master.yaml

# Generate with all enhancements
uv run python -m src.entrypoints.cli generate \
  --master data/master.yaml --config data/config.yaml --jd data/jd.txt \
  --generate-summary --enhance-bullets --cover-letter --gap-report --auto-template \
  --output output/resume.pdf
```

| Agent | What it does | LLM? |
|-------|-------------|------|
| **IngestionAgent** | Parse PDF/text → MasterExperience YAML | Yes |
| **JDParserAgent** | Parse raw JD → structured `ParsedJD` model | Yes |
| **SummaryWriter** | Generate tailored professional summary | Yes |
| **KeywordOptimizer** | ATS keyword coverage audit + injection | Yes |
| **TemplateSelector** | Auto-select template by JD signals | No |
| **CoverLetterAgent** | Generate tailored cover letter | Yes |
| **GapAnalysisAgent** | Identify requirement gaps + suggestions | Yes |
| **BulletEnhancer** | STAR format + action verbs + quantification | Yes |
| **SectionOrderer** | Optimize section order by role type | No |

All agents are **optional** — injected via constructor DI. The core pipeline works without them.

New API endpoints: `POST /ingest`, `POST /parse-jd`, `POST /cover-letter`, `POST /gap-analysis`.

## Implemented Components

| Component | File | Status |
|-----------|------|--------|
| `ExperienceItem` | `src/domain/models.py` | ✅ |
| `MasterExperience` | `src/domain/models.py` | ✅ With `unique_ids` validator |
| `LayoutParams` | `src/domain/models.py` | ✅ With min/max bounds |
| `TailoredConfig` | `src/domain/models.py` | ✅ Includes `agentic_loop` flag |
| `ResolvedContent` | `src/domain/models.py` | ✅ AI↔layout boundary |
| `GenerationArtifact` | `src/domain/models.py` | ✅ Output container |
| `GenerationState` | `src/domain/state.py` | ✅ Immutable with `apply_action`, `pruning_score` |
| Action types | `src/domain/actions.py` | ✅ Spacing, Font, Prune, PruneSection, PruneBullet, RephraseBullet, NoOp |
| Exception hierarchy | `src/domain/exceptions.py` | ✅ All inherit `ACTEError` |
| Port protocols | `src/application/ports.py` | ✅ Renderer, LLMClient, Cache, LoopAdvisor |
| HeuristicLoop | `src/application/loop.py` | ✅ Deterministic A→B→C→D |
| AgenticLoop | `src/application/agentic_loop.py` | ✅ AI-guided adjustments |
| Pipeline | `src/application/pipeline.py` | ✅ Full orchestration |
| Renderer | `src/infra/renderer.py` | ✅ Jinja2 + Typst + `\| te` filter |
| Loader | `src/infra/loader.py` | ✅ YAML/JSON with Pydantic validation |
| LiteLLMClient | `src/infra/llm.py` | ✅ With retries + injectable sleep |
| SelectionAgent | `src/infra/selection.py` | ✅ Scoring + rephrasing + grounding |
| GroundingGuard | `src/infra/grounding.py` | ✅ Regex + LLM entity extraction |
| LoopAdvisor | `src/infra/loop_advisor.py` | ✅ LLM-backed with deterministic fallback |
| ContentCache | `src/infra/cache.py` | ✅ File-based JSON |
| CLI | `src/entrypoints/cli.py` | ✅ `--jd`, `--model`, `--agentic`, `--generate-summary`, `--enhance-bullets`, `--cover-letter`, `--gap-report`, `--auto-template` flags + `ingest` command |
| API | `src/entrypoints/api.py` | ✅ 9 endpoints + history layer |
| IngestionAgent | `src/infra/ingestion.py` | ✅ PDF/text → MasterExperience |
| JDParserAgent | `src/infra/jd_parser.py` | ✅ Raw JD → ParsedJD |
| SummaryWriter | `src/infra/summary_writer.py` | ✅ Professional summary |
| KeywordOptimizer | `src/infra/keyword_optimizer.py` | ✅ ATS keyword audit + injection |
| TemplateSelector | `src/infra/template_selector.py` | ✅ Rules-based template selection |
| CoverLetterAgent | `src/infra/cover_letter.py` | ✅ Tailored cover letter |
| GapAnalysisAgent | `src/infra/gap_analysis.py` | ✅ Requirement gap analysis |
| BulletEnhancer | `src/infra/bullet_enhancer.py` | ✅ STAR format + impact optimization |
| SectionOrderer | `src/infra/section_orderer.py` | ✅ Rules-based section ordering |

## Test Suite

```
197 passed, 0 failures
```

| Test group | Count | Description |
|------------|-------|-------------|
| `tests/domain/` | 45 | Pure unit tests (zero I/O) — original + new models |
| `tests/application/` | 31 | Loop + agentic loop + pipeline (mocked ports) |
| `tests/infra/` | 75 | Renderer, cache, selection, grounding, advisor + 9 new agents |
| `tests/e2e/` | 46 | Phase 1-4 gate tests |

## Architecture Invariants

1. **HeuristicLoop/AgenticLoop import nothing from `infra/`** — they consume `ResolvedContent` via port protocols
2. **Typst escape filter is mandatory** — every user string in `.typ` templates passes through `| te`
3. **GenerationState is immutable** — `apply_action()` and `add_warning()` return new instances
4. **Cache key includes `allow_rephrasing`** — prevents serving stale rephrased/unrephrased content
5. **No circular imports** — strict acyclic: `domain/ ← application/ ← infra/ ← entrypoints/`

## Environment Variables

| Variable | Required | Default | Purpose |
|----------|----------|---------|---------|
| `OPENAI_API_KEY` | For AI features | — | LLM provider key |
| `ACTE_CACHE_DIR` | No | `output/cache` | Content cache directory |
| `ACTE_HISTORY_DIR` | No | `output/history` | History storage |
| `ACTE_TEMPLATES_DIR` | No | `templates` | Templates directory |
| `ACTE_TEMPLATE_NAME` | No | `resume.typ.j2` | Template filename |
