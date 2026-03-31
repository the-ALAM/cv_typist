# Phase 5: Agent Skills — Implementation Record

> Implemented 2026-03-31. Nine agent skills added to the ACTE system.

## What Was Built

Nine new agent skills that extend the CV generation pipeline with AI-powered and rules-based capabilities. These agents are **optional enhancements** — the core pipeline (Phases 1–4) continues to work without them.

### Agent Inventory

| # | Agent | File | LLM? | Purpose |
|---|-------|------|------|---------|
| 0 | **IngestionAgent** | `infra/ingestion.py` | Yes | Parse PDF/text → `MasterExperience` YAML |
| 1 | **JDParserAgent** | `infra/jd_parser.py` | Yes | Parse raw JD → structured `ParsedJD` |
| 2 | **SummaryWriter** | `infra/summary_writer.py` | Yes | Generate 2–3 sentence professional summary |
| 3 | **KeywordOptimizer** | `infra/keyword_optimizer.py` | Yes | ATS keyword coverage audit + injection |
| 4 | **TemplateSelector** | `infra/template_selector.py` | **No** | Auto-select template by JD signals |
| 5 | **CoverLetterAgent** | `infra/cover_letter.py` | Yes | Generate tailored cover letter |
| 6 | **GapAnalysisAgent** | `infra/gap_analysis.py` | Yes | Identify requirement gaps + suggestions |
| 7 | **BulletEnhancer** | `infra/bullet_enhancer.py` | Yes | STAR format + action verbs + quantification |
| 8 | **SectionOrderer** | `infra/section_orderer.py` | **No** | Optimize section order by role type |

---

## How It Was Built

### Approach: Inside-Out Layer Expansion

Following the project's existing hexagonal architecture, changes were made from the innermost layer outward:

```
1. domain/models.py      — new Pydantic models (ParsedJD, KeywordCoverage, etc.)
2. domain/exceptions.py  — new exception types (IngestionError, JDParseError)
3. application/ports.py  — 9 new Protocol interfaces
4. infra/*.py             — 9 concrete agent implementations
5. application/pipeline.py — extended with optional DI for all agents
6. entrypoints/cli.py    — new 'ingest' command + 5 new flags
7. entrypoints/api.py    — 4 new endpoints
8. templates/resume.typ.j2 — summary section + dynamic section ordering
9. tests/                 — 62 new tests across 4 test files
```

### Key Implementation Patterns

**1. Constructor Dependency Injection (Pipeline)**

All new agents are injected as optional parameters into `Pipeline.__init__()`. This preserves backward compatibility — existing code that constructs `Pipeline(llm=..., renderer=...)` still works. New agents activate only when injected:

```python
class Pipeline:
    def __init__(
        self,
        llm: LLMClientPort,
        renderer: RendererPort,
        cache: CachePort | None = None,
        # ... existing params ...
        jd_parser: JDParserPort | None = None,        # NEW
        summary_writer: SummaryWriterPort | None = None,  # NEW
        keyword_optimizer: KeywordOptimizerPort | None = None,  # NEW
        # ... etc ...
    ) -> None:
```

**2. Graceful Degradation**

Every agent call is wrapped in try/except at the pipeline level. If an agent fails, the pipeline logs a warning and continues without that enhancement. This means a flaky LLM doesn't break the entire generation:

```python
if config.generate_summary and self._summary_writer is not None:
    try:
        summary = self._summary_writer.write(resolved, parsed_jd)
        resolved = resolved.model_copy(update={"summary": summary})
    except Exception as exc:
        logger.warning("Summary generation failed: %s", exc)
```

**3. LLM Response Sanitization**

All LLM-backed agents follow the same pattern:
- System prompt defines output schema precisely (JSON-only, no markdown)
- Response cleaning strips markdown code fences (```` ```json ... ``` ````)
- Retry on first parse failure with fresh LLM call
- Raise domain-specific exception after second failure (or degrade gracefully)

**4. Jinja2 Macros for Section Ordering**

The template uses Jinja2 macros to enable dynamic section ordering without code duplication:

```jinja2
{% macro render_skills() %}...{% endmacro %}
{% macro render_experience() %}...{% endmacro %}
{% macro render_projects() %}...{% endmacro %}
{% macro render_education() %}...{% endmacro %}

{% if section_order %}
{% for section in section_order %}
{% if section == "skills" %}{{ render_skills() }}{% endif %}
...
{% endfor %}
{% else %}
{{ render_skills() }}{{ render_experience() }}...
{% endif %}
```

**5. Rules-Based Where Possible**

`TemplateSelector` and `SectionOrderer` use keyword matching — no LLM calls. This keeps them fast, free, and deterministic:

```python
# SectionOrderer heuristics:
# - parsed_jd.years_experience >= 7 → experience first
# - parsed_jd.years_experience <= 2 → education first
# - len(required_skills) >= 8 → skills first
# - title contains "research" → education first
```

---

## Design Decisions

### D1: ParsedJD as the Keystone

**Decision:** Create a structured `ParsedJD` model and make it the primary input for all downstream agents (instead of raw JD text).

**Why:** Raw JD text forces every agent to parse the same information independently, wasting LLM calls and introducing inconsistency. By parsing once and passing structured data, we get:
- Cheaper: 1 LLM call for parsing vs N calls per agent
- Consistent: all agents see the same skill list and requirements
- Cacheable: `ParsedJD` is deterministic per input text
- Testable: agents can be tested with synthetic `ParsedJD` objects

**Trade-off:** Adds one extra LLM call to the pipeline. But this is amortized across all downstream agents.

### D2: Optional Agents via Constructor DI (Not Config Flags)

**Decision:** Agents are injected into Pipeline at construction time, not toggled by config flags.

**Why:** Config flags would mean the Pipeline knows about every agent type — violating the open/closed principle. With DI, the Pipeline doesn't know or care what the concrete agents do. The entrypoints (CLI/API) decide which agents to construct and inject based on user flags.

**Trade-off:** Slightly more verbose construction in entrypoints. But the application layer stays clean.

### D3: GroundingGuard for All Text Mutations

**Decision:** Both `BulletEnhancer` and `KeywordOptimizer` validate changes through `GroundingGuard` (or per-bullet validation using the same entity-extraction approach).

**Why:** Any agent that modifies user-facing text risks hallucinating facts. The existing GroundingGuard infrastructure (regex + LLM entity extraction) already handles this. Reusing it for new agents maintains the same safety guarantees.

**Trade-off:** More LLM calls per enhancement cycle. Acceptable because factual accuracy is non-negotiable for a CV.

### D4: Cover Letter as a Separate Pipeline Branch

**Decision:** Cover letter generation is a method on Pipeline (`generate_cover_letter()`), not part of the main `run()` flow.

**Why:** A cover letter has different page constraints, a different template, and is optional. Mixing it into the main layout loop would complicate the HeuristicLoop's page-fitting algorithm. Keeping it separate means:
- Independent failure modes
- Can be called after PDF generation without re-running the loop
- Future: could have its own template and rendering pipeline

### D5: Summary Goes Into ResolvedContent, Not a Separate Model

**Decision:** The professional summary is a `str | None` field on `ResolvedContent`, not a separate output.

**Why:** The summary needs to be rendered inside the same PDF by the same Jinja2 template. Putting it on `ResolvedContent` means the renderer doesn't need to know about a separate data source — it just checks `if summary`.

### D6: Section Order as a List of Strings

**Decision:** Section order is expressed as `list[str]` (e.g., `["experience", "skills", "projects", "education"]`) rather than an enum or ordered dict.

**Why:** Maximum flexibility with minimum ceremony. The Jinja2 template iterates over the list and renders macros by name. New sections can be added without changing the ordering model.

### D7: Ingestion as a Standalone Command

**Decision:** `IngestionAgent` gets its own CLI command (`cv-typist ingest`) rather than being part of `generate`.

**Why:** Ingestion is a one-time onboarding step, not part of the per-application generation flow. The user runs it once to create their master YAML, then uses that file repeatedly for generations. Mixing it into `generate` would conflate two different workflows.

### D8: No New External Dependencies

**Decision:** All new agents use only `pypdf` (already a dependency) for PDF text extraction and `litellm` (already a dependency) for LLM calls.

**Why:** Adding dependencies increases maintenance burden and attack surface. The existing stack (Pydantic + Jinja2 + Typst + LiteLLM + PyPDF) is sufficient for all new agent capabilities.

---

## Test Coverage

### New Tests: 62 (total: 197)

| File | Tests | What's Covered |
|------|-------|----------------|
| `tests/domain/test_new_models.py` | 16 | ParsedJD, SkillRequirement, KeywordCoverage, GapReport, CoverLetterContent, new TailoredConfig/ResolvedContent fields |
| `tests/infra/test_ingestion.py` | 12 | Valid parsing, ID assignment, priority clamping, markdown stripping, retry logic, empty/no-experiences errors |
| `tests/infra/test_jd_parser.py` | 10 | Valid parsing, raw text preservation, null handling, retry logic, minimal responses |
| `tests/infra/test_agent_skills.py` | 24 | SummaryWriter (4), KeywordOptimizer (3), TemplateSelector (4), CoverLetterAgent (3), GapAnalysisAgent (2), BulletEnhancer (2), SectionOrderer (6) |

### Backward Compatibility

All 135 existing tests continue to pass. The new fields on `TailoredConfig` and `ResolvedContent` have default values, so existing test fixtures don't need updating.

---

## File Change Summary

### New Files (13)

| File | Lines | Purpose |
|------|-------|---------|
| `src/infra/ingestion.py` | 187 | IngestionAgent implementation |
| `src/infra/jd_parser.py` | 122 | JDParserAgent implementation |
| `src/infra/summary_writer.py` | 103 | SummaryWriter implementation |
| `src/infra/keyword_optimizer.py` | 205 | KeywordOptimizer implementation |
| `src/infra/template_selector.py` | 100 | TemplateSelector (rules-based) |
| `src/infra/cover_letter.py` | 126 | CoverLetterAgent implementation |
| `src/infra/gap_analysis.py` | 137 | GapAnalysisAgent implementation |
| `src/infra/bullet_enhancer.py` | 149 | BulletEnhancer implementation |
| `src/infra/section_orderer.py` | 94 | SectionOrderer (rules-based) |
| `tests/domain/test_new_models.py` | 153 | Domain model tests |
| `tests/infra/test_ingestion.py` | 202 | Ingestion tests |
| `tests/infra/test_jd_parser.py` | 128 | JD parser tests |
| `tests/infra/test_agent_skills.py` | 405 | All other agent tests |

### Modified Files (9)

| File | Change |
|------|--------|
| `src/domain/models.py` | +68 lines: 7 new models + 2 new fields on existing models |
| `src/domain/exceptions.py` | +10 lines: `IngestionError`, `JDParseError` |
| `src/application/ports.py` | +142 lines: 9 new Protocol interfaces |
| `src/application/pipeline.py` | +136 lines: agent DI + enhancement pipeline + helper methods |
| `src/entrypoints/cli.py` | +167 lines: `ingest` command + 5 new generate flags |
| `src/entrypoints/api.py` | +147 lines: 4 new endpoints + agent wiring |
| `src/infra/renderer.py` | +2 lines: pass `summary` and `section_order` to template |
| `templates/resume.typ.j2` | +27 lines: summary section + macro-based section ordering |
| `CLAUDE.md` | +48 lines: Phase 5 documentation |
