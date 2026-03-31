# CV Typist — Architecture & Design

This document describes the architecture, design, and data flow of **CV Typist** (ACTE — Agentic CV Tailoring Engine) at two levels of detail:

- [**Part 1: High-Level Overview**](#part-1-high-level-overview) — system context, layered architecture, and end-to-end data flow for anyone onboarding or evaluating the project.
- [**Part 2: Low-Level Component Reference**](#part-2-low-level-component-reference) — every module, model, protocol, and agent with exact fields, methods, and relationships for implementers.

---

# Part 1: High-Level Overview

## 1.1 What CV Typist Does

CV Typist takes a **master experience** (a comprehensive YAML/JSON of all your career history) and a **job description**, then:

1. **Selects & ranks** the most relevant experiences using an LLM
2. **Enhances** bullets, generates summaries, and optimises ATS keywords
3. **Fits** the content into a page-count constraint via a heuristic or AI-guided loop
4. **Renders** a typeset PDF resume using Jinja2 templates + Typst

Optional companion outputs include cover letters and gap analysis reports.

## 1.2 Layered Hexagonal Architecture

The codebase enforces a strict four-layer dependency rule. Each inner layer knows nothing about the layers outside it.

```mermaid
graph TB
    subgraph "Entrypoints"
        CLI["CLI<br/>(Typer)"]
        API["API<br/>(FastAPI)"]
    end

    subgraph "Infrastructure"
        LLM["LiteLLM<br/>Client"]
        REN["Renderer<br/>(Jinja2 + Typst)"]
        CACHE["File<br/>Cache"]
        SEL["Selection<br/>Agent"]
        GRD["Grounding<br/>Guard"]
        AGENTS["9 Skill<br/>Agents"]
        LOADER["Skill<br/>Loader"]
    end

    subgraph "Application"
        PIPE["Pipeline<br/>(Orchestrator)"]
        HLOOP["Heuristic<br/>Loop"]
        ALOOP["Agentic<br/>Loop"]
        PORTS["13 Port<br/>Protocols"]
    end

    subgraph "Domain"
        MODELS["Pydantic<br/>Models"]
        STATE["Generation<br/>State"]
        ACTIONS["Action<br/>Classes"]
        EXCEP["Exceptions"]
    end

    CLI --> PIPE
    API --> PIPE
    PIPE --> HLOOP
    PIPE --> ALOOP
    PIPE --> PORTS
    HLOOP --> PORTS
    ALOOP --> PORTS

    LLM -.implements.-> PORTS
    REN -.implements.-> PORTS
    CACHE -.implements.-> PORTS
    SEL -.implements.-> PORTS
    AGENTS -.implements.-> PORTS

    PIPE --> MODELS
    HLOOP --> STATE
    ALOOP --> STATE
    STATE --> ACTIONS
    STATE --> MODELS

    style CLI fill:#4a9eff,color:#fff
    style API fill:#4a9eff,color:#fff
    style PIPE fill:#f5a623,color:#fff
    style HLOOP fill:#f5a623,color:#fff
    style ALOOP fill:#f5a623,color:#fff
    style PORTS fill:#f5a623,color:#fff
    style MODELS fill:#7ed321,color:#fff
    style STATE fill:#7ed321,color:#fff
    style ACTIONS fill:#7ed321,color:#fff
    style EXCEP fill:#7ed321,color:#fff
    style LLM fill:#bd10e0,color:#fff
    style REN fill:#bd10e0,color:#fff
    style CACHE fill:#bd10e0,color:#fff
    style SEL fill:#bd10e0,color:#fff
    style GRD fill:#bd10e0,color:#fff
    style AGENTS fill:#bd10e0,color:#fff
    style LOADER fill:#bd10e0,color:#fff
```

### Dependency Rule

| Layer | May import | Forbidden |
|---|---|---|
| `domain/` | stdlib, pydantic | anything in `src.*` |
| `application/` | `domain/`, stdlib | `infra/`, external libs |
| `infra/` | `domain/`, `application/ports`, external libs | `entrypoints/` |
| `entrypoints/` | all layers | business logic |

## 1.3 The Hard Boundary: ResolvedContent

The single most important architectural concept is `ResolvedContent` — the boundary object that separates the **AI layer** (what to put on the resume) from the **layout layer** (how to fit it on the page).

```mermaid
graph LR
    MASTER["MasterExperience<br/>(all career data)"] --> AI["AI Selection<br/>& Enhancement"]
    JD["Job Description"] --> AI
    AI --> RC["ResolvedContent<br/>⬛ HARD BOUNDARY"]
    RC --> LOOP["Layout Loop<br/>(Heuristic or Agentic)"]
    LOOP --> PDF["GenerationArtifact<br/>(PDF + audit log)"]

    CACHE["Cache"] <-.-> RC

    style RC fill:#e74c3c,color:#fff,stroke-width:3px
    style AI fill:#bd10e0,color:#fff
    style LOOP fill:#f5a623,color:#fff
    style PDF fill:#7ed321,color:#fff
```

Everything **above** ResolvedContent is AI/selection (runs once, cached). Everything **below** it is deterministic layout fitting (may run many iterations). The cache stores ResolvedContent, allowing the entire AI phase to be skipped on repeat runs.

## 1.4 End-to-End Data Flow

```mermaid
sequenceDiagram
    participant User
    participant CLI as CLI / API
    participant Pipeline
    participant JDP as JD Parser
    participant Sel as Selection Agent
    participant Enh as Enhancement Agents
    participant Loop as Layout Loop
    participant Ren as Renderer

    User->>CLI: master.yaml + config.yaml + jd.txt
    CLI->>Pipeline: run(master, jd, config)

    Note over Pipeline: Phase 1 — Parse JD
    Pipeline->>JDP: parse(raw_jd)
    JDP-->>Pipeline: ParsedJD

    Note over Pipeline: Phase 2 — AI Selection
    Pipeline->>Pipeline: Check cache
    alt Cache miss
        Pipeline->>Sel: select(master, jd, config)
        Sel->>Sel: LLM scores experiences
        Sel->>Sel: LLM rephrases bullets (optional)
        Sel->>Sel: GroundingGuard validates
        Sel-->>Pipeline: ResolvedContent
        Pipeline->>Pipeline: Cache result
    else Cache hit
        Pipeline->>Pipeline: Return cached ResolvedContent
    end

    Note over Pipeline: Phase 3 — Enhancements
    Pipeline->>Enh: enhance bullets, summary, keywords, section order
    Enh-->>Pipeline: Enhanced ResolvedContent

    Note over Pipeline: Phase 4 — Layout Fitting
    Pipeline->>Loop: run(resolved, config, tmp_dir)
    loop Until fits or exhausted
        Loop->>Ren: render(content, layout)
        Ren-->>Loop: (pdf_bytes, page_count)
        Loop->>Loop: Adjust spacing / font / prune
    end
    Loop-->>Pipeline: GenerationArtifact

    Pipeline-->>CLI: GenerationArtifact
    CLI-->>User: resume.pdf + warnings
```

## 1.5 Layout Fitting Strategies

Two interchangeable loop strategies share the same interface:

```mermaid
graph TD
    START["Initial Render"] --> CHECK{Pages ≤ max?}
    CHECK -->|Yes| DONE["Return PDF"]
    CHECK -->|No| CHOOSE{Loop type?}

    CHOOSE -->|Heuristic| A["Step A: Reduce Spacing<br/>(−4pt margin, −1pt gutter × 3)"]
    A --> B["Step B: Font Binary Search<br/>(down to min_font_size)"]
    B --> C["Step C: Prune Sections<br/>(skills → projects → education)"]
    C --> D["Step C-item: Prune Experiences<br/>(lowest score first)"]
    D --> WARN["Step D: Oversized Warning"]

    CHOOSE -->|Agentic| ADV["LLM Advisor picks action"]
    ADV --> EXEC["Execute: spacing / font /<br/>rephrase / prune_section /<br/>prune_experience"]
    EXEC --> RECHECK{Pages ≤ max?}
    RECHECK -->|Yes| DONE
    RECHECK -->|No, iter < 15| ADV
    RECHECK -->|No, iter ≥ 15| WARN

    style DONE fill:#7ed321,color:#fff
    style WARN fill:#e74c3c,color:#fff
```

## 1.6 Agent Skill Ecosystem

All agents load prompts from `skills/*.md` files at runtime — editable without code changes.

```mermaid
graph LR
    subgraph "Onboarding"
        ING["Ingestion<br/>Agent"]
    end
    subgraph "Understanding"
        JDP2["JD Parser<br/>Agent"]
    end
    subgraph "Core AI"
        SEL2["Selection<br/>Agent"]
        GRD2["Grounding<br/>Guard"]
    end
    subgraph "Enhancement"
        SUM["Summary<br/>Writer"]
        KEY["Keyword<br/>Optimizer"]
        BUL["Bullet<br/>Enhancer"]
    end
    subgraph "Layout"
        TMP["Template<br/>Selector"]
        SEC["Section<br/>Orderer"]
        ADV2["Loop<br/>Advisor"]
    end
    subgraph "Companion"
        COV["Cover Letter<br/>Agent"]
        GAP["Gap Analysis<br/>Agent"]
    end

    ING -->|produces| MASTER2["MasterExperience"]
    JDP2 -->|produces| PJD["ParsedJD"]
    SEL2 -->|produces| RC2["ResolvedContent"]
    GRD2 -.validates.-> SEL2
    GRD2 -.validates.-> BUL
    SUM -->|enriches| RC2
    KEY -->|enriches| RC2
    BUL -->|enriches| RC2
    SEC -->|orders| RC2
    TMP -->|selects| TMPL["Template"]
    ADV2 -->|guides| LOOP2["Agentic Loop"]
    COV -->|produces| CL["CoverLetterContent"]
    GAP -->|produces| GR["GapReport"]
    PJD --> SEL2
    PJD --> KEY
    PJD --> SEC
    PJD --> COV
    PJD --> GAP
```

---

# Part 2: Low-Level Component Reference

## 2.1 Project Structure

```
cv_typist/
├── src/
│   ├── domain/                    # Pure models — no src.* imports
│   │   ├── models.py              # 15 Pydantic models
│   │   ├── state.py               # GenerationState (frozen dataclass)
│   │   ├── actions.py             # 7 action dataclasses
│   │   ├── types.py               # Type aliases
│   │   └── exceptions.py          # ACTEError hierarchy (9 exceptions)
│   ├── application/               # Orchestration — domain/ + ports only
│   │   ├── ports.py               # 13 Protocol interfaces
│   │   ├── loop.py                # HeuristicLoop (deterministic)
│   │   ├── agentic_loop.py        # AgenticLoop (AI-guided)
│   │   └── pipeline.py            # Pipeline (top-level orchestrator)
│   ├── infra/                     # Implementations — ports + external libs
│   │   ├── llm.py                 # LiteLLMClient
│   │   ├── renderer.py            # Jinja2 + Typst renderer
│   │   ├── cache.py               # File-based ContentCache
│   │   ├── loader.py              # YAML/JSON file loader
│   │   ├── skill_loader.py        # Markdown prompt loader (LRU-cached)
│   │   ├── selection.py           # SelectionAgent (scoring + rephrasing)
│   │   ├── grounding.py           # GroundingGuard (hallucination check)
│   │   ├── loop_advisor.py        # LoopAdvisor (AI layout decisions)
│   │   ├── ingestion.py           # IngestionAgent (PDF/text → YAML)
│   │   ├── jd_parser.py           # JDParserAgent (JD → ParsedJD)
│   │   ├── summary_writer.py      # SummaryWriter
│   │   ├── keyword_optimizer.py   # KeywordOptimizer (ATS audit)
│   │   ├── bullet_enhancer.py     # BulletEnhancer (STAR format)
│   │   ├── cover_letter.py        # CoverLetterAgent
│   │   ├── gap_analysis.py        # GapAnalysisAgent
│   │   ├── template_selector.py   # TemplateSelector (rules-based)
│   │   └── section_orderer.py     # SectionOrderer (rules-based)
│   └── entrypoints/
│       ├── cli.py                 # Typer CLI (generate + ingest commands)
│       └── api.py                 # FastAPI (6 endpoints)
├── skills/                        # Markdown skill files (runtime prompts)
├── templates/                     # Jinja2 + Typst templates
├── tests/                         # 219 tests across 18 files
├── data/                          # Example YAML/JSON data
└── output/                        # Generated PDFs + cache
```

## 2.2 Domain Models

```mermaid
classDiagram
    class PersonalInfo {
        +name: str
        +location: str | None
        +email: str | None
        +phone: str | None
        +linkedin: str | None
        +github: str | None
        +portfolio: str | None
    }

    class ExperienceItem {
        +id: str
        +role: str
        +company: str
        +date: str
        +bullets: list~str~
        +keywords: list~str~
        +priority: float [0-1]
        +match_score: float | None
    }

    class ProjectItem {
        +name: str
        +date: str
        +bullets: list~str~
        +tech_used: str | None
        +url: str | None
    }

    class EducationItem {
        +institution: str
        +location: str
        +degree: str
        +date: str
    }

    class MasterExperience {
        +experiences: list~ExperienceItem~
        +personal: PersonalInfo | None
        +skills: dict | None
        +projects: list~ProjectItem~ | None
        +education: list~EducationItem~ | None
        +unique_ids() validator
    }

    class LayoutParams {
        +margin_pt: float = 56.0
        +gutter_pt: float = 6.0
        +font_size_pt: float = 10.5
        +item_spacing_pt: float = 4.0
    }

    class TailoredConfig {
        +max_pages: int = 1
        +min_font_size_pt: float = 8.5
        +allow_rephrasing: bool
        +enhance_bullets: bool
        +alpha: float = 0.5
        +agentic_loop: bool
        +generate_summary: bool
        +generate_cover_letter: bool
        +auto_template: bool
        +section_order: list~str~ | None
    }

    class ResolvedContent {
        +experiences: list~ExperienceItem~
        +personal: PersonalInfo | None
        +skills: dict | None
        +projects: list~ProjectItem~ | None
        +education: list~EducationItem~ | None
        +job_description: str | None
        +summary: str | None
        +section_order: list~str~ | None
        +metadata: dict
        +without_section(section) ResolvedContent
        +without_bullet(exp_id, idx) ResolvedContent
    }

    class GenerationArtifact {
        +pdf_bytes: bytes
        +final_page_count: int
        +final_layout: LayoutParams
        +action_log: list~dict~
        +warnings: list~str~
    }

    MasterExperience --> PersonalInfo
    MasterExperience --> ExperienceItem
    MasterExperience --> ProjectItem
    MasterExperience --> EducationItem
    ResolvedContent --> ExperienceItem
    ResolvedContent --> PersonalInfo
    ResolvedContent --> ProjectItem
    ResolvedContent --> EducationItem
    GenerationArtifact --> LayoutParams
```

### AI / Analysis Models

```mermaid
classDiagram
    class SkillRequirement {
        +name: str
        +level: str | None
        +required: bool = True
    }

    class ParsedJD {
        +title: str | None
        +company: str | None
        +required_skills: list~SkillRequirement~
        +preferred_skills: list~SkillRequirement~
        +years_experience: int | None
        +education_requirements: list~str~
        +industry_keywords: list~str~
        +soft_skills: list~str~
        +raw_text: str
    }

    class KeywordCoverage {
        +coverage_pct: float [0-100]
        +matched_keywords: list~str~
        +missing_keywords: list~str~
    }

    class GapItem {
        +requirement: str
        +status: str
        +evidence: str | None
        +suggestion: str | None
    }

    class GapReport {
        +items: list~GapItem~
        +overall_match_pct: float [0-100]
    }

    class CoverLetterContent {
        +body: str
        +company: str | None
        +role: str | None
    }

    ParsedJD --> SkillRequirement
    GapReport --> GapItem
```

## 2.3 Immutable State & Actions

`GenerationState` is a **frozen dataclass** — every adjustment returns a new instance. This enables clean audit trails and prevents mutation bugs in the loop.

```mermaid
classDiagram
    class GenerationState {
        <<frozen>>
        +layout: LayoutParams
        +content: ResolvedContent
        +page_count: int
        +actions: tuple~Action~
        +warnings: tuple~str~
        +apply_action(action, pages, content?) GenerationState
        +add_warning(msg) GenerationState
        +pruning_score(exp_id, alpha) float
    }

    class SpacingAction {
        <<frozen>>
        +kind: "spacing"
        +delta_margin_pt: float
        +delta_gutter_pt: float
    }

    class FontAction {
        <<frozen>>
        +kind: "font"
        +new_font_size_pt: float
    }

    class PruneAction {
        <<frozen>>
        +kind: "prune"
        +pruned_experience_id: str
        +pruning_score: float
    }

    class PruneSectionAction {
        <<frozen>>
        +kind: "prune_section"
        +section: str
        +pruning_score: float
    }

    class PruneBulletAction {
        <<frozen>>
        +kind: "prune_bullet"
        +experience_id: str
        +bullet_index: int
        +reason: str
    }

    class RephraseBulletAction {
        <<frozen>>
        +kind: "rephrase_bullet"
        +experience_id: str
        +bullet_index: int
        +original: str
        +rephrased: str
    }

    class NoOpAction {
        <<frozen>>
        +kind: "noop"
        +reason: str
    }

    GenerationState --> SpacingAction
    GenerationState --> FontAction
    GenerationState --> PruneAction
    GenerationState --> PruneSectionAction
    GenerationState --> PruneBulletAction
    GenerationState --> RephraseBulletAction
    GenerationState --> NoOpAction
```

## 2.4 Port Protocols

Every infrastructure concern is abstracted behind a Protocol. The application layer depends only on these interfaces.

```mermaid
classDiagram
    class RendererPort {
        <<protocol>>
        +render(content, layout, tmp_dir) tuple~bytes, int~
    }
    class LLMClientPort {
        <<protocol>>
        +complete(system, user) str
    }
    class CachePort {
        <<protocol>>
        +get(key) ResolvedContent | None
        +set(key, value) None
    }
    class LoopAdvisorPort {
        <<protocol>>
        +suggest_action(content, layout, pages, max, taken) str
    }
    class IngestionPort {
        <<protocol>>
        +ingest(text) MasterExperience
    }
    class JDParserPort {
        <<protocol>>
        +parse(raw_jd) ParsedJD
    }
    class SummaryWriterPort {
        <<protocol>>
        +write(content, parsed_jd?) str
    }
    class KeywordOptimizerPort {
        <<protocol>>
        +optimize(content, parsed_jd) tuple~ResolvedContent, KeywordCoverage~
    }
    class TemplateSelectorPort {
        <<protocol>>
        +select(parsed_jd) str
    }
    class CoverLetterPort {
        <<protocol>>
        +generate(content, parsed_jd?) CoverLetterContent
    }
    class GapAnalysisPort {
        <<protocol>>
        +analyze(master, parsed_jd) GapReport
    }
    class BulletEnhancerPort {
        <<protocol>>
        +enhance(content, parsed_jd?) ResolvedContent
    }
    class SectionOrdererPort {
        <<protocol>>
        +order(parsed_jd) list~str~
    }

    class Renderer { }
    class LiteLLMClient { }
    class ContentCache { }
    class LoopAdvisor { }
    class IngestionAgent { }
    class JDParserAgent { }
    class SummaryWriter { }
    class KeywordOptimizer { }
    class TemplateSelector { }
    class CoverLetterAgent { }
    class GapAnalysisAgent { }
    class BulletEnhancer { }
    class SectionOrderer { }

    Renderer ..|> RendererPort
    LiteLLMClient ..|> LLMClientPort
    ContentCache ..|> CachePort
    LoopAdvisor ..|> LoopAdvisorPort
    IngestionAgent ..|> IngestionPort
    JDParserAgent ..|> JDParserPort
    SummaryWriter ..|> SummaryWriterPort
    KeywordOptimizer ..|> KeywordOptimizerPort
    TemplateSelector ..|> TemplateSelectorPort
    CoverLetterAgent ..|> CoverLetterPort
    GapAnalysisAgent ..|> GapAnalysisPort
    BulletEnhancer ..|> BulletEnhancerPort
    SectionOrderer ..|> SectionOrdererPort
```

## 2.5 Pipeline Orchestration (Detailed)

The `Pipeline` class is the top-level orchestrator. All agents are injected via optional constructor parameters — backward compatible and testable with mocks.

```mermaid
flowchart TD
    START["Pipeline.run(master, jd, config)"] --> P1

    subgraph P1["Phase 1: Parse JD"]
        JDP3["JDParserAgent.parse(raw_jd)"] --> PJD2["ParsedJD"]
    end

    P1 --> P2

    subgraph P2["Phase 2: AI Selection"]
        CKEY["cache_key = SHA256(master + jd + allow_rephrasing)"]
        CKEY --> CHIT{Cache hit?}
        CHIT -->|Yes| CACHED["Return cached ResolvedContent"]
        CHIT -->|No| SCORE["SelectionAgent: LLM scores all experiences"]
        SCORE --> REPH{allow_rephrasing?}
        REPH -->|Yes| REWRITE["LLM rephrases bullets per experience"]
        REWRITE --> GROUND["GroundingGuard validates each bullet"]
        GROUND --> SORT["Sort by match_score desc"]
        REPH -->|No| SORT
        SORT --> CSET["cache.set(key, resolved)"]
    end

    P2 --> P3

    subgraph P3["Phase 3: Enhancements"]
        ENH1{"enhance_bullets?"} -->|Yes| BUL2["BulletEnhancer.enhance()"]
        ENH2{"generate_summary?"} -->|Yes| SUM2["SummaryWriter.write()"]
        ENH3{"parsed_jd available?"} -->|Yes| KEY2["KeywordOptimizer.optimize()"]
        KEY2 --> SEC2["SectionOrderer.order()"]
    end

    P3 --> P4

    subgraph P4["Phase 4: Layout Fitting"]
        LCHOOSE{agentic_loop?}
        LCHOOSE -->|Yes| ALOOP2["AgenticLoop.run()"]
        LCHOOSE -->|No| HLOOP2["HeuristicLoop.run()"]
        ALOOP2 --> ART["GenerationArtifact"]
        HLOOP2 --> ART
    end

    style START fill:#4a9eff,color:#fff
    style ART fill:#7ed321,color:#fff
    style CACHED fill:#f5a623,color:#fff
```

### Pipeline Constructor (Dependency Injection)

```python
Pipeline(
    llm: LLMClientPort,                     # required
    renderer: RendererPort,                  # required
    cache: CachePort | None = None,
    advisor: LoopAdvisorPort | None = None,
    jd_parser: JDParserPort | None = None,
    summary_writer: SummaryWriterPort | None = None,
    keyword_optimizer: KeywordOptimizerPort | None = None,
    template_selector: TemplateSelectorPort | None = None,
    cover_letter: CoverLetterPort | None = None,
    gap_analysis: GapAnalysisPort | None = None,
    bullet_enhancer: BulletEnhancerPort | None = None,
    section_orderer: SectionOrdererPort | None = None,
)
```

### Pipeline Public Methods

| Method | Signature | Purpose |
|--------|-----------|---------|
| `run` | `(master, job_description, config, tmp_dir) → GenerationArtifact` | Full CV generation |
| `parse_jd` | `(raw_jd) → ParsedJD \| None` | Parse JD independently |
| `generate_cover_letter` | `(content, parsed_jd?) → CoverLetterContent \| None` | Cover letter generation |
| `analyze_gaps` | `(master, parsed_jd) → GapReport \| None` | Gap analysis |

## 2.6 HeuristicLoop — Step-by-Step

```mermaid
flowchart TD
    INIT["render(content, default layout)"] --> FIT0{pages ≤ max?}
    FIT0 -->|Yes| RET["Return artifact"]

    FIT0 -->|No| SA["STEP A: Spacing Reduction"]
    SA --> SA_ITER["margin −4pt, gutter −1pt<br/>up to 3 iterations"]
    SA_ITER --> STALL{Stall detected?<br/>same page count × 2}
    STALL -->|No| FIT_A{pages ≤ max?}
    FIT_A -->|Yes| RET
    FIT_A -->|No, iter < 3| SA_ITER
    FIT_A -->|No, iter = 3| SB
    STALL -->|Yes| SB

    SB["STEP B: Font Binary Search"] --> BS["Binary search: min_font → current<br/>up to 8 iterations"]
    BS --> MONO{Monotonicity violated?}
    MONO -->|Yes| LINEAR["Linear descent −0.5pt"]
    MONO -->|No| FIT_B{pages ≤ max?}
    LINEAR --> FIT_B
    FIT_B -->|Yes| RET
    FIT_B -->|No| SC

    SC["STEP C: Prune Sections"] --> PRUNE_S["Remove: skills → projects → education"]
    PRUNE_S --> FIT_C{pages ≤ max?}
    FIT_C -->|Yes| RET
    FIT_C -->|No| SC_ITEM

    SC_ITEM["STEP C-item: Prune Experiences"] --> LOWEST["Remove exp with lowest<br/>α·match_score + (1−α)·priority"]
    LOWEST --> FIT_CI{pages ≤ max?}
    FIT_CI -->|Yes| RET
    FIT_CI -->|No, ≥2 exps left| LOWEST
    FIT_CI -->|No, 1 exp left| SD

    SD["STEP D: Oversized Warning"] --> WARN["Add warning, return oversized PDF"]

    style RET fill:#7ed321,color:#fff
    style WARN fill:#e74c3c,color:#fff
```

### Constants

| Constant | Value | Purpose |
|----------|-------|---------|
| `SPACING_MAX_ITERATIONS` | 3 | Max spacing reduction passes |
| `SPACING_MARGIN_DELTA_PT` | −4.0 | Margin reduction per pass |
| `SPACING_GUTTER_DELTA_PT` | −1.0 | Gutter reduction per pass |
| `FONT_BINARY_SEARCH_MAX_ITER` | 8 | Max font search iterations |
| `STALL_DETECTION_WINDOW` | 2 | Consecutive same page counts to detect stall |

## 2.7 AgenticLoop — AI-Guided

```mermaid
flowchart TD
    INIT2["render(content, default layout)"] --> FIT2{pages ≤ max?}
    FIT2 -->|Yes| RET2["Return artifact"]

    FIT2 -->|No| ITER["iteration = 0"]
    ITER --> ASK["LoopAdvisor.suggest_action(<br/>content, layout, pages, max, history)"]
    ASK --> FAIL{Advisor failed?}
    FAIL -->|Yes| FALLBACK["Fallback: deterministic rules<br/>margin > 24 → spacing<br/>font > min+0.5 → font<br/>has sections → prune_section<br/>else → prune_experience"]

    FAIL -->|No| DISPATCH{Action?}
    FALLBACK --> DISPATCH

    DISPATCH -->|spacing| DO_SP["−4pt margin, −1pt gutter"]
    DISPATCH -->|font| DO_FN["−0.5pt font size"]
    DISPATCH -->|rephrase_bullet| DO_RP["LLM shortens longest bullet"]
    DISPATCH -->|prune_section| DO_PS["Remove first of skills/projects/education"]
    DISPATCH -->|prune_experience| DO_PE["Remove lowest-scored experience"]
    DISPATCH -->|done| RET2

    DO_SP --> RERENDER["Re-render + check"]
    DO_FN --> RERENDER
    DO_RP --> RERENDER
    DO_PS --> RERENDER
    DO_PE --> RERENDER

    RERENDER --> FIT3{pages ≤ max?}
    FIT3 -->|Yes| RET2
    FIT3 -->|No, iter < 15| ASK
    FIT3 -->|No, iter = 15| WARN2["Oversized warning"]

    style RET2 fill:#7ed321,color:#fff
    style WARN2 fill:#e74c3c,color:#fff
```

## 2.8 Rendering Pipeline

```mermaid
flowchart LR
    RC3["ResolvedContent<br/>+ LayoutParams"] --> J2["Jinja2<br/>renders .typ.j2"]
    J2 --> TYP[".typ source"]
    TYP --> TC["typst.compile()"]
    TC --> PDF2["PDF bytes"]
    PDF2 --> PP["pypdf<br/>counts pages"]
    PP --> OUT["(bytes, page_count)"]

    J2 -.-> TE["| te filter<br/>escapes \\ \" #"]

    style TE fill:#f5a623,color:#000
```

### Typst Escape Filter (`| te`)

Every user-supplied string in the template **must** use `{{ value | te }}`. The filter escapes:

| Character | Escaped to | Reason |
|-----------|-----------|--------|
| `\` | `\\` | Typst escape character |
| `"` | `\"` | String delimiter |
| `#` | `\#` | Typst control character |

## 2.9 Skill Loading System

```mermaid
flowchart TD
    AGENT["Agent module<br/>(e.g. ingestion.py)"] --> LOAD["load_skill_prompt_or_default(<br/>'ingestion', FALLBACK)"]
    LOAD --> CHECK{skills/ingestion.md<br/>exists?}
    CHECK -->|Yes| EXTRACT["_extract_section(markdown,<br/>'System Prompt')"]
    EXTRACT --> FOUND{Section found?}
    FOUND -->|Yes| LRU["Return text<br/>(LRU cached, maxsize=32)"]
    FOUND -->|No| FB["Return FALLBACK string"]
    CHECK -->|No| FB

    AI_ASST["AI Coding Assistant<br/>(Claude Code, Cursor)"] --> READ["@skills/ingestion.md"]
    READ --> CONTEXT["Uses as context for<br/>code generation"]

    style LRU fill:#7ed321,color:#fff
    style FB fill:#f5a623,color:#fff
    style CONTEXT fill:#4a9eff,color:#fff
```

Each `skills/*.md` file follows a consistent structure:

```markdown
# Skill: <Name>
> Agent: `ClassName` · File: `src/infra/filename.py`
## Purpose
## System Prompt       ← extracted at runtime
## Output Schema
## Error Handling
```

## 2.10 Infrastructure Agent Reference

| Agent | File | Port | LLM? | Produces | Key Behaviour |
|-------|------|------|------|----------|--------------|
| **IngestionAgent** | `ingestion.py` | `IngestionPort` | ✅ | `MasterExperience` | PDF text extraction via pypdf; sequential IDs |
| **JDParserAgent** | `jd_parser.py` | `JDParserPort` | ✅ | `ParsedJD` | Separates required vs preferred skills |
| **SelectionAgent** | `selection.py` | — | ✅ | `ResolvedContent` | Two-pass: scoring → rephrasing; uses GroundingGuard |
| **GroundingGuard** | `grounding.py` | — | ✅ | — (validator) | Regex fast-path for metrics/dates; LLM for entities |
| **SummaryWriter** | `summary_writer.py` | `SummaryWriterPort` | ✅ | `str` (summary) | 50–80 words, no first-person |
| **KeywordOptimizer** | `keyword_optimizer.py` | `KeywordOptimizerPort` | ✅ | `(ResolvedContent, KeywordCoverage)` | Injects 1–2 keywords per bullet |
| **BulletEnhancer** | `bullet_enhancer.py` | `BulletEnhancerPort` | ✅ | `ResolvedContent` | STAR format, action verbs; GroundingGuard validates |
| **CoverLetterAgent** | `cover_letter.py` | `CoverLetterPort` | ✅ | `CoverLetterContent` | 3–4 paragraphs, 200–300 words |
| **GapAnalysisAgent** | `gap_analysis.py` | `GapAnalysisPort` | ✅ | `GapReport` | matched/partial/unmatched per requirement |
| **LoopAdvisor** | `loop_advisor.py` | `LoopAdvisorPort` | ✅ | `str` (action name) | Deterministic fallback on LLM failure |
| **TemplateSelector** | `template_selector.py` | `TemplateSelectorPort` | ❌ | `str` (template name) | Rules-based on industry keywords |
| **SectionOrderer** | `section_orderer.py` | `SectionOrdererPort` | ❌ | `list[str]` | Rules-based on role type |

## 2.11 Exception Hierarchy

```mermaid
classDiagram
    class ACTEError {
        <<base>>
    }
    class LayoutError
    class RenderError
    class TemplateNotFoundError
    class SelectionError
    class GroundingError
    class CacheError
    class ConfigError
    class IngestionError
    class JDParseError

    ACTEError <|-- LayoutError
    ACTEError <|-- RenderError
    RenderError <|-- TemplateNotFoundError
    ACTEError <|-- SelectionError
    ACTEError <|-- GroundingError
    ACTEError <|-- CacheError
    ACTEError <|-- ConfigError
    ACTEError <|-- IngestionError
    ACTEError <|-- JDParseError
```

## 2.12 Entrypoints

### CLI Commands

```
cv-typist generate
    --master PATH         Master experience YAML/JSON (required)
    --config PATH         Tailored config YAML/JSON (required)
    --output PATH         Output PDF (default: output/resume.pdf)
    --jd PATH             Job description text file (optional)
    --model STR           LLM model (default: gpt-4o-mini)
    --agentic             Use AgenticLoop instead of HeuristicLoop
    --generate-summary    Generate professional summary
    --enhance-bullets     Enhance bullet points
    --cover-letter        Generate cover letter
    --gap-report          Generate gap analysis
    --auto-template       Auto-select template

cv-typist ingest
    --input PATH          PDF or text file (required)
    --output PATH         Output YAML (default: data/master.yaml)
    --model STR           LLM model (default: gpt-4o-mini)
```

### API Endpoints

| Method | Path | Request Body | Response | Purpose |
|--------|------|-------------|----------|---------|
| POST | `/generate` | `{master, config, job_description?}` | PDF bytes | Synchronous generation |
| POST | `/tailor` | `{master, config, job_description?}` | `{job_id, status}` | Async job start |
| GET | `/status/{job_id}` | — | `{job_id, status, artifact_path?, warnings}` | Poll async job |
| GET | `/history` | `?limit=20&offset=0` | `{items[], total}` | List past runs |
| POST | `/ingest` | `{text, source_type}` | `{master, experience_count}` | Parse text → master |
| GET | `/preview` | — | 501 | Not yet implemented |

## 2.13 Caching Strategy

```mermaid
flowchart LR
    INPUT["master.json + jd_text + allow_rephrasing"] --> SHA["SHA256 hash"]
    SHA --> KEY3["Cache key"]
    KEY3 --> LOOKUP["cache.get(key)"]
    LOOKUP --> HIT{Hit?}
    HIT -->|Yes| SKIP["Skip entire AI phase<br/>return ResolvedContent"]
    HIT -->|No| RUN["Run SelectionAgent"]
    RUN --> STORE["cache.set(key, result)"]

    style SKIP fill:#7ed321,color:#fff
```

The `allow_rephrasing` flag is included in the cache key because a rephrased result differs materially from an unrephrased one — serving the wrong variant would silently skip or include rephrasing.

## 2.14 Test Coverage

| Directory | Focus | Test Files |
|-----------|-------|------------|
| `tests/domain/` | Model validation, unique IDs, `without_*` methods | 2 files |
| `tests/application/` | Loop state transitions, pipeline orchestration | 3 files |
| `tests/infra/` | Renderer, selection, grounding, all agents, skill loader | 8 files |
| `tests/e2e/` | Phase 1–4 integration gates | 4 files |
| **Total** | **219 tests across 18 files** | |
