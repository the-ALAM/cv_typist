CV Typist - Architecture Overview
Architecture & Tech Stack
Languages & Core Stack:
- Python 3.12+ - Main implementation
- Pydantic 2.x - Domain models and validation
- Jinja2 + Typst-py - Template rendering and PDF generation
- Litellm - LLM interface abstraction
- FastAPI - Web API layer
- Typer - CLI framework
- PyYAML - YAML file parsing
- pypdf - PDF text extraction
- uv - Package manager and dependency management
Architecture Pattern:
- Layered Hexagonal Architecture (strict dependency order):
- domain/ - Pure Pydantic models, frozen dataclasses, exceptions (no src.* imports)
- application/ - Business logic using only domain objects (NO infra imports)
- infra/ - External dependencies, adapters, utilities
- entrypoints/ - CLI/API wiring layers
Key Design Patterns:
- Ports & Adapters - Protocol-based interfaces for testability
- Immutable State - Frozen dataclasses with apply_action() and add_warning()
- Heuristic Loop - Fixed-step layout constraint solver
- Agentic Loop - AI-guided alternative with human-in-the-loop advisors
- Selection Boundary - ResolvedContent separates AI/selection from layout
Entry Points
CLI Entry Point
src/entrypoints/cli.py
├── generate() - Main CV generation (AI + non-AI paths)
│   ├── With --jd: Full Pipeline with SelectionAgent
│   └── Without --jd: Priority-sorted direct rendering
└── ingest() - Parse PDF/text into master YAML
API Entry Point
src/entrypoints/api.py
├── FastAPI app with endpoints:
│   ├── POST /generate - Synchronous generation
│   ├── POST /tailor - Long-running job submission
│   ├── GET /status/{job_id} - Job status polling
│   ├── GET /history - Past runs listing
│   ├── New agent endpoints: /ingest, /parse-jd, /cover-letter, /gap-analysis
Core Data Flow
Typical AI-Enabled Flow (with --jd):
1. Input: Master YAML + Job Description file
2. Parsing: 
- load_master() → MasterExperience (via infra/loader.py)
- JDParserAgent → ParsedJD (Phase 3)
3. Selection Boundary (infra/selection.py → ResolvedContent):
- _score_experiences() - LLM ranks experiences against JD
- GroundingGuard - Validates rephrased bullets against source
- Creates ResolvedContent with matched experiences
4. Optional Enhancements (Phase 5):
- BulletEnhancer - STAR format, quantification, action verbs
- SummaryWriter - Professional summary generation
- KeywordOptimizer - ATS keyword coverage
- CoverLetterAgent - Tailored cover letter
- GapAnalysisAgent - Requirement analysis
- SectionOrderer - Optimal section ordering
5. Layout Layer (application/loop.py → infra/renderer.py):
- HeuristicLoop fits content within max_pages:
- Step A: Reduce margins/gutters (3 iterations max)
- Step B: Font binary search (8 iterations max)
- Step C: Prune sections (skills → projects → education)
- Step C-item: Prune lowest-priority experiences
- Falls back with warning if still oversized
6. Rendering:
- Jinja2 renders Typst source (| te filter for escaping)
- typst-py compiles to PDF
- pypdf counts pages
7. Output: PDF bytes + GenerationArtifact (action log, warnings, final layout)
Non-AI Flow (no --jd):
1. Input: Master YAML only
2. Prioritization: Experiences sorted by priority
3. Direct Rendering: HeuristicLoop only (no AI selection)
Key Dependencies
External Libraries (critical):
- typst-py - PDF compilation engine (core)
- litellm - LLM abstraction (Phase 3+)
- pypdf - PDF text extraction (Phase 1)
- fastapi - Web API (Phase 4)
- uv - Package management
- pydantic - Data validation
- jinja2 - Template rendering
Internal Agents (Phase 5):
- IngestionAgent - Resume → MasterExperience
- JDParserAgent - Raw JD → ParsedJD  
- SummaryWriter - Professional summary generation
- KeywordOptimizer - ATS keyword audit + injection
- TemplateSelector - Auto-select template by role/industry
- CoverLetterAgent - Generate tailored cover letters
- GapAnalysisAgent - JD vs experience gap analysis
- BulletEnhancer - STAR format, impact optimization
- SectionOrderer - Optimize section ordering
Internal Services:
- SelectionAgent - Core AI ranking/rephrasing (Phase 3)
- GroundingGuard - Validates bullets against source
- LoopAdvisor - AI-guided adjustment recommendations
- Renderer - Jinja2 + Typst rendering
- ContentCache - LRU caching for ResolvedContent
State & Storage
State Management:
- Immutable Frozen Dataclasses (domain/state.py):
- GenerationState - Track actions, layout, warnings
- ResolvedContent - AI layer boundary (experiences + JD + summary + section_order)
- LayoutParams - Margin, gutter, font size, spacing
- GenerationArtifact - Final output (PDF bytes, action log, warnings)
Storage:
- File System:
- YAML/JSON files - Master experience and config
- Templates directory - Typst templates (.typ.j2)
- PDF outputs - Generated resumes
- History directory (output/history/) - Job run artifacts
- Cache (infra/cache.py):
- LRU cache for ResolvedContent
- Key: (master JSON + JD + allow_rephrasing)
- Cold fallback to SelectionAgent
- In-Process State:
- FastAPI job store (_JOBS) - Long-running task tracking
- Global Pipeline instance - Singleton pattern for API
Notable Patterns & Technical Debt
Strengths:
✅ Strict layering - Dependency rules enforced by tests ✅ Protocol-based testing - 3-line mock renderer ✅ Immutable state - Predictable, audit-friendly ✅ Phase architecture - Incremental complexity build ✅ Skill-based prompts - Runtime prompt management
Watch Out For:
⚠️ Always use | te filter - Typst injection security critical  
⚠️ Never import infra→application - Breaking change risk
⚠️ Stall detection - Font binary search monotonicity checks
⚠️ Cache key complexity - Includes allow_rephrasing flag
Potential Issues:
- SelectionAgent import lazy - Circular dependency risk
- Phase 5 circular dependencies - Agents may import each other
- LLM-dependent path blocking - No JD → skip entire AI stack
- Temporary directory leaks - Multiple TemporaryDirectory usages
- Global mutable state - _PIPELINE singleton in API
This architecture successfully creates a "human in the loop" system where AI does the heavy lifting of selection and enhancement, while deterministic heuristics ensure the output meets strict formatting and space constraints. The phased approach allows progressive adoption of capabilities.