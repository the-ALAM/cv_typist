# ACTE — Current System Status

> Last updated after all phases + agentic loop completion.

## What's Working

All four implementation phases are complete, plus the agentic loop enhancement.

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
| CLI | `src/entrypoints/cli.py` | ✅ `--jd`, `--model`, `--agentic` flags |
| API | `src/entrypoints/api.py` | ✅ 5 endpoints + history layer |

## Test Suite

```
140 passed, 0 skipped
```

| Test group | Count | Description |
|------------|-------|-------------|
| `tests/domain/` | 29 | Pure unit tests (zero I/O) |
| `tests/application/` | 31 | Loop + agentic loop + pipeline (mocked ports) |
| `tests/infra/` | 34 | Renderer, cache, selection, grounding, advisor |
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
