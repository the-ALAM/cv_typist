# CV Typist — Agentic CV Tailoring Engine (ACTE)

A Python-based system that generates highly configurable CVs using **Typst** and **Jinja2** — **Typst-native, no LaTeX required**. It selects experiences from a master list, applies AI-driven tailoring based on a job description, and enforces strict physical constraints (page count) via a heuristic feedback loop.

The codebase follows a **layered hexagonal architecture** with strict dependency rules and immutable state (see [Architecture](#architecture)).

## Features

- **AI selection & tailoring** — score/reorder experiences against a job description, rephrase bullets, add a 2-line professional summary with whole-year rounded experience, optimize ATS keywords, order sections.
- **Optimizer (`--optimize`)** — optional critic/defender/reviser pass after the standard draft; only verified improvements are kept, and failures preserve the baseline draft.
- **Evaluation flywheel** — 29-scenario deterministic hard-gate corpus, opt-in LM Studio pairwise comparison with blinded judging, append-only feedback, and human-approved prompt/skill promotion with rollback.
- **Progress + streaming** — CLI/tqdm progress, SSE job events, and shared error hints across CLI/API/Telegram.
- **Upstream update safety** — tag-only preview/apply tool that protects personalized profile, config, templates, and docs.
- **Job Evaluation** — deterministic eligibility gate (citizenship / visa / clearance) plus LLM fit scoring bundled into the `evaluate` command and `generate --evaluate`.
- **Drafter-Reviewer** — an application reviewer critiques the drafted CV + cover letter against the JD and your profile, applies structured edits, re-renders, and re-verifies.
- **PDF Verification + ATS** — verify the compiled PDF's text layer (page count, contact, reading order, text integrity, keyword coverage) via `pdftotext`, with a pypdf fallback that keeps running the same checks in degraded mode. `--verify-only` checks an existing PDF.
- **Grounded Gap Reports** — matched/partial requirements cite canonical experience IDs; suggestions cannot invent skills, metrics, or job history or treat JD text as candidate evidence.
- **Style Guardrails** — deterministic writing checks (no em-dashes, no clichés, source-cited company claims); runs in the verification loop and hard-fails `--style-check`.
- **Template Registry (Typst)** — register templates with a manifest + mandatory test compile; auto-select by JD signals.
- **Cover Letters** — tailor and render Typst cover letters (`--cover-letter`, `--cover-letter-only`).
- **Application Tracker** — archive submitted materials and record outcomes (`outcome record/followup/thank-you`), with fit-framework calibration (`setup calibration`).
- **Heuristic & agentic layout loops**, FastAPI REST API, and a Telegram bot.

## Quick Start

```bash
# Install dependencies
uv sync --group dev

# Copy and configure environment
cp .env.example .env
# Edit .env with your LLM API keys (only needed for AI features)
```

### Set up your master profile (private, gitignored)

```bash
cp data/master_example.yaml data/master.yaml
# Edit data/master.yaml and replace the synthetic example with your real experience,
# projects, skills, and education. Never commit data/master.yaml.

# Optional: draft a master profile from an existing resume PDF/text
uv run python -m src.entrypoints.cli ingest --input resume.pdf --output data/master.yaml
```

### CLI: Generate a CV

```bash
# Deterministic PDF (no AI — sorts by priority)
uv run python -m src.entrypoints.cli generate \
  --master data/master.yaml \
  --config data/config_example.yaml \
  --output output/resume.pdf

# AI-tailored CV from a job description (requires LLM API key; falls back
# deterministically with a degradation warning if the LLM is unavailable)
uv run python -m src.entrypoints.cli generate \
  --master data/master.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt \
  --output output/resume.pdf

# Full application package: summary, cover letter, grounded gap report, review
uv run python -m src.entrypoints.cli generate \
  --master data/master.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt \
  --output output/resume.pdf \
  --generate-summary --cover-letter --gap-report --review --style-check

# One-command quick apply (defaults to data/master.yaml + data/config_example.yaml)
uv run python -m src.entrypoints.cli quick-apply --jd-file job.txt --output-dir output

# Optional optimizer pass; feedback and outcome close the quality loop
uv run python -m src.entrypoints.cli generate \
  --master data/master.yaml --config data/config_example.yaml \
  --jd data/job_description.txt --optimize --output output/resume.pdf
uv run python -m src.entrypoints.cli feedback --run-id <run_id> --rating 3
uv run python -m src.entrypoints.cli outcome record "Acme" "Data Engineer" interview \
  --cv output/resume.pdf --jd data/job_description.txt
```

Each run also writes an atomic package under `output/runs/<timestamp>_<run_id>/`
containing `cv.pdf`, `generation_manifest.json`, `verification.json`,
requested reports/cover letter, and reproducibility hashes (never the profile
snapshot itself).

### Dev Server: API + Telegram Bot (auto-reload)

```bash
# Start both API server and Telegram bot with file-watch auto-restart
BOT_TOKEN=your_telegram_bot_token uv run python run.py
```

The generated PDF appears in `output/resume.pdf`.

## How It Works

1. **Load** a master experience list (YAML/JSON) and a tailoring config
2. **Score** experiences against a job description using an LLM (optional)
3. **Rephrase** bullet points to highlight JD-relevant skills (optional)
4. **Fit** content to page limits via a heuristic loop (spacing → font → pruning)
5. **Render** a Typst document via Jinja2 templating → compile to PDF

### Integrated Apply Workflow

The full apply-equivalent flow (ai-job-search integration) chains these stages:

```
evaluate  →  draft  →  reviewer  →  verify  →  outcome
```

1. **evaluate** — eligibility gate + fit score against your profile; blocks generation (exit 1) if eligibility fails (`--evaluate`)
2. **draft** — select/rank experiences, apply enhancements, fit layout, generate cover letter
3. **review** — reviewer critiques CV + cover letter; Part A edits applied deterministically, re-render + re-verify; Part B surfaced as suggestions (`--review`)
4. **verify** — ATS text-layer checks + style guardrails on the final PDF (`--verify-only`, `--style-check`)
5. **outcome** — archive submitted docs + record the result in the tracker (`outcome record`)

### Two Loop Modes

- **Deterministic** (default) — Fixed A→B→C→D order: spacing reduction, font binary search, section pruning, experience pruning
- **Agentic** (`--agentic`) — LLM advisor chooses the best adjustment per iteration (spacing, font, rephrase bullet, prune section, or prune experience)

## Project Structure

```
cv_typist/
├── src/
│   ├── domain/          # Pure Pydantic models, state, exceptions (no I/O)
│   │   ├── models.py, run.py, verification.py, review.py
│   │   ├── feedback.py, optimization.py, application.py, timeline.py
│   │   └── services/master_profile_service.py  # Confirmed master.yaml write-back
│   ├── application/     # Orchestration (imports domain/ only; no infra imports)
│   │   ├── loop.py, agentic_loop.py, pipeline.py
│   │   ├── candidate_facts.py
│   │   └── ports.py     # Protocols, incl. ApplicationOptimizerPort + ArtifactWriterPort
│   ├── infra/           # Concrete implementations (imports domain/ + application/ports)
│   │   ├── renderer.py, verifier.py, style_verifier.py, run_artifacts.py
│   │   ├── gap_analysis.py, grounding.py, selection.py, application_reviewer.py
│   │   ├── cover_letter.py, application_optimizer.py, job_evaluator.py
│   │   ├── application_tracker.py, template_registry.py, llm.py, cache.py, progress.py
│   │   └── loader.py, master_yaml.py, ...
│   ├── evals/           # Corpus/runner, live compare/judge, feedback, learning/promotion/versions
│   └── entrypoints/     # Thin wiring (Typer CLI, FastAPI + SSE, Telegram bot)
├── run.py               # Dev entrypoint: API + bot with auto-reload
├── templates/
│   ├── resume.typ.j2   # Self-contained Jinja2 + Typst CV template
│   ├── cover_letter/   # Typst cover-letter template
│   └── <name>/         # Registered templates (add-template)
├── skills/              # Externalized agent prompts + generated profile view
├── documents/           # Application archives + job_search_tracker.csv (outcome)
├── data/
│   ├── master_example.yaml  # Synthetic example master profile
│   ├── master.yaml          # Your private profile — gitignored, never committed
│   └── config_example.yaml  # Example tailoring config
├── tools/
│   ├── security_guards.py        # CI input/network/write guards
│   └── check_upstream_updates.py # Tag-only preview + protected apply workflow
├── tests/
│   ├── domain/, application/, infra/  # Unit + mocked-port tests
│   ├── evals/           # 29-scenario deterministic corpus + live/judge/feedback/learning contracts
│   ├── regression/      # Offline golden PDF/package suite + fixtures + retained golden output
│   ├── integration/, e2e/, unit/
├── docs/                # STATUS, usage, workflows, feature inventory, legacy archives
├── output/              # Generated PDFs, cache, run packages (gitignored)
├── .env.example         # Environment variable template
├── .memory/             # Agent knowledge bundle (start at index.md)
└── pyproject.toml
```

## Architecture

The codebase follows a **layered hexagonal architecture** with strict dependency rules:

```
domain/  ←  application/  ←  infra/  ←  entrypoints/
```

- **domain/** — Pure Python + Pydantic. No I/O, no external imports.
- **application/** — Orchestration logic. Imports `domain/` only. Depends on abstract `ports`, never concrete implementations.
- **infra/** — Implements the ports. Imports `domain/` + `application/ports` + external libraries.
- **entrypoints/** — Wires everything together. CLI and API live here.

The **ResolvedContent** boundary separates the AI layer from the layout layer. The HeuristicLoop/AgenticLoop consumes it, the SelectionAgent produces it.

## Data Files

### Master Experience (`data/master_example.yaml`)

`data/master_example.yaml` is populated with Mohammad Alam's profile from the
reference CV (personal details, three work experiences, eight skill categories,
six projects, education, and the 2-line reference `summary`). The sample
`data/job_description.txt` targets that reference profile; `--generate-summary`
replaces the default summary with a grounded 2-line version:

```yaml
personal:
  name: "Mohammad Alam"
  email: "dev.alameldeen@gmail.com"
  phone: "+(20)1092176625"
  linkedin: "linkedin.com/in/the-ALAM"
  github: "github.com/the-ALAM"
experiences:
  - id: "exp-001"
    role: "Data Engineer"
    company: "Mendel.AI (Acquired by Ensemble Health Partners)"
    date: "December 2024 - Present"
    bullets:
      - "Cut client data onboarding time by over 90% (from days to hours) ..."
    keywords: ["Data Engineering", "ETL", "Azure", "Python", "SQL"]
    priority: 1.0
skills:
  Languages: ["Python", "BASH", "SQL", "JavaScript", "Embedded C", "C#"]
projects:
  - name: "Zeustra Data Warehouse"
    bullets: ["Spearheaded design and implementation ..."]
education:
  - institution: "Alexandria Higher Institute of Engineering and Technology"
    degree: "Bachelor of Engineering (BEng) in Computer Engineering"
    date: "2016 - 2021"
```

The default template (`templates/resume.typ.j2`) matches the reference CV's
LaTeX-style layout: New Computer Modern 12pt, 30pt margins, blue contact icons,
small-caps section headings with rules, `–` experience bullets, inline skills
categories, and a 2-page target.

### Tailoring Config (`data/config_example.yaml`)

```yaml
max_pages: 2               # Hard page limit (reference CV is 2 pages)
min_font_size_pt: 8.5      # Floor for font reduction
allow_rephrasing: false     # Enable AI bullet rewriting
alpha: 0.5                  # Pruning weight: alpha*match_score + (1-alpha)*priority
agentic_loop: false         # Use AI-guided loop instead of fixed heuristic
section_order: [experience, skills, projects, education]
```

## CLI Usage

```bash
# Basic generation (no AI)
uv run python -m src.entrypoints.cli generate \
  --master data/master.yaml \
  --config data/config_example.yaml \
  --output output/resume.pdf

# With AI selection/tailoring from a JD
uv run python -m src.entrypoints.cli generate \
  --master data/master.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt \
  --output output/resume.pdf

# With AI + agentic loop, summary, cover letter, gap report, review, style gate
uv run python -m src.entrypoints.cli generate \
  --master data/master.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt \
  --agentic --generate-summary --cover-letter --gap-report --review --style-check \
  --output output/resume.pdf

# Quick-apply (defaults: --master data/master.yaml, --config data/config_example.yaml)
uv run python -m src.entrypoints.cli quick-apply \
  --jd-file data/job_description.txt --output-dir output

# Specify LLM model/provider
uv run python -m src.entrypoints.cli generate \
  --master data/master.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt \
  --model gpt-4o --provider openai \
  --output output/resume.pdf
```

### CLI Commands

| Command | Description |
|---------|-------------|
| `evaluate` | Evaluate a JD against your profile; eligibility gate + fit score |
| `quick-apply` | Generate a tailored CV from a JD without extra flags |
| `generate` | Full generation (see flags below) |
| `ingest` | Parse a PDF/text resume → master YAML |
| `edit-master` | Edit master profile interactively / single command |
| `profile-edit` | Edit `data/master.yaml` (single source of truth) |
| `add-template` | Register a Typst template manifest + mandatory test compile |
| `outcome record` | Record an application result + archive submitted documents |
| `outcome followup` | Draft follow-ups for stalled applications |
| `outcome thank-you` | Draft a thank-you note after interview/offer |
| `setup calibration` | Calibrate the fit framework from recorded outcomes |

### `generate` flags (ai-job-search integration)

| Flag | Description |
|------|-------------|
| `--evaluate` | Run the eligibility gate before generation; block (exit 1) if it fails |
| `--generate-summary` | Generate a tailored summary (max 2 rendered lines / 170 chars; whole-year ceil experience); master `summary` is the default |
| `--gap-report` | Generate a grounded requirement gap report |
| `--review` | Run the drafter→reviewer pass after drafting (requires `--jd`) |
| `--optimize` | Run the optional critic/defender/reviser optimization pass |
| `--cover-letter` | Also generate a cover letter |
| `--cover-letter-only` | Generate only the cover letter PDF (requires `--jd`) |
| `--style-check` | Run deterministic writing-style validation; hard-fail on bad output |
| `--verify-only` | Verify the existing PDF at `--output` without regenerating |
| `--salary-data` | BYO `salary_data.json` for salary benchmarking |
| `--citizenship` / `--visa` / `--clearance` | Eligibility facts (repeatable) for the gate |
| `--log-format text\|json` | Terminal log format; `json` keeps stderr as pure JSON Lines |
| `--log-level` | Log level (default `INFO`) |

### Structured terminal logging

All CLI commands emit structured events through `src/infra/telemetry.py`:

- Default `text` format on stderr: `timestamp LEVEL logger event=... msg="..." key=value`.
- `--log-format json` emits one JSON object per line on stderr for ingestion
  (human-facing output moves to stdout; progress bars are suppressed).
- Stable events include `env_loaded`, `file_loaded` (kind/path/size/sha256 for
  profile, config, JD, templates, skills), `request_received`,
  `llm_client_configured`, `llm_request`, `llm_response`, `llm_error`,
  `render_completed`, `generation_completed`, `run_package_saved`,
  `verification_degraded`, and `llm_test_passed`/`llm_test_failed`.
- Raw prompts, private profile contents, and API keys are never logged.

### Test your AI connection

```bash
# Validate key presence + live minimal request with JSONL telemetry
uv run python -m src.entrypoints.cli test-llm \
  --provider opencode_go --model deepseek-v4.1-flash --log-format json
```

## Telegram Bot

The Telegram bot provides a conversational interface for CV generation.

```bash
# Start the bot directly
BOT_TOKEN=your_token uv run python -m src.entrypoints.telegram_bot

# Or use the dev server (API + bot with auto-restart on file changes)
BOT_TOKEN=your_token uv run python run.py
```

### Bot Commands

| Command | Description |
|---------|-------------|
| `/start` | Welcome message and available commands |
| `/generate` | Upload master YAML, config YAML, and JD text to generate a CV |
| `/settings` | Interactive settings panel (model, provider, ports, paths) |
| `/stop` | Cancel an in-progress generation |
| `/models` | List available models from your configured providers |
| `/history` | Show recent generation history |
| `/cv <filename>` | Download a previously generated CV |
| `/set model <name>` | Override the LLM model for the next generation |
| `/set provider <name>` | Override the LLM provider for the next generation |
| `/help` | Help text and command reference |

## API Usage

```bash
# Start the API server
uvicorn src.entrypoints.api:app --reload

# Sync generation
curl -X POST http://localhost:8000/generate \
  -F "master=@data/master_example.yaml" \
  -F "config=@data/config_example.yaml" \
  -F "job_description=Senior Python engineer..."

# Async generation
curl -X POST http://localhost:8000/tailor \
  -F "master=@data/master_example.yaml" \
  -F "config=@data/config_example.yaml"

# Check job status
curl http://localhost:8000/status/{job_id}

# List generation history
curl http://localhost:8000/history
```

## Environment Variables

| Variable | Required | Default | Purpose |
|----------|----------|---------|---------|
| `OPENAI_API_KEY` | For AI features (OpenAI) | — | OpenAI / Azure API key |
| `ANTHROPIC_API_KEY` | For AI features (Anthropic) | — | Anthropic Claude API key |
| `GEMINI_API_KEY` | For AI features (Google) | — | Google Gemini API key |
| `OPENROUTER_API_KEY` | For AI features (OpenRouter) | — | OpenRouter API key |
| `GROQ_API_KEY` | For AI features (Groq) | — | Groq API key |
| `DEEPSEEK_API_KEY` | For AI features (DeepSeek) | — | DeepSeek API key |
| `OPENCODE_API_KEY` | For OpenCode Zen/Go | — | OpenCode API key |
| `OPENCODE_SESSION_ID` | No | random per run | Stable `x-opencode-session` header for OpenCode |
| `ACTE_CACHE_DIR` | No | `output/cache` | File-based content cache directory |
| `ACTE_HISTORY_DIR` | No | `output/history` | Generation history storage |
| `ACTE_TEMPLATES_DIR` | No | `templates` | Jinja2+Typst templates directory |
| `ACTE_TEMPLATE_NAME` | No | `resume.typ.j2` | Template filename |
| `BOT_TOKEN` | For Telegram bot | — | Telegram bot token |
| `API_PORT` | No | `8800` | FastAPI server port |

## Supported LLM Providers

LiteLLM supports 100+ LLM providers. To use a different provider:

1. Set the corresponding environment variable in `.env` (see table above)
2. Pass the model name via `--model`:
   - OpenAI: `--model gpt-4o-mini` (reads `OPENAI_API_KEY`)
   - Anthropic: `--model claude-sonnet-4-20250514` (reads `ANTHROPIC_API_KEY`)
   - Google: `--model gemini/gemini-1.5-flash` (reads `GEMINI_API_KEY`)
   - OpenRouter: `--model openrouter/anthropic/claude-3.5-sonnet` (reads `OPENROUTER_API_KEY`)
   - Groq: `--model groq/llama3-70b-8192` (reads `GROQ_API_KEY`)
   - DeepSeek: `--model deepseek/deepseek-chat` (reads `DEEPSEEK_API_KEY`)
   - OpenCode Go: `--provider opencode_go --model deepseek-v4.1-flash` (reads `OPENCODE_API_KEY`; base URL `https://opencode.ai/zen/go/v1`, sends `x-opencode-session` + client `User-Agent`)
   - OpenCode Zen: `--provider opencode_zen --model <model>` (reads `OPENCODE_API_KEY`; base URL `https://opencode.ai/zen/v1`)

You can also use `--provider` as a shorthand:
```
uv run python -m src.entrypoints.cli generate \
  --master data/master.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt \
  --provider anthropic
```

## Development

```bash
# Install dev dependencies
uv sync --group dev

# Required offline PDF/package quality gate (no live LLM/network/real profile)
uv run pytest tests/regression/test_golden_pdf_regression.py tests/regression/test_reference_cv_parity.py tests/evals -m evalgate -q
# Measured 2026-12-23: 25 passed, 1 skipped, 54 deselected

# CI-selected offline suite (no live LLM/network; uses Typst Python binding)
uv run pytest -m "not integration and not e2e" -q
# Measured 2026-12-23: 971 passed, 5 skipped, 57 deselected

# Full local suite (includes integration/e2e; optional tooling/live smoke paths may apply)
uv run pytest tests/ -q
# Measured 2026-12-23: 1028 passed, 2 skipped, 3 deselected

# Run by layer
uv run pytest tests/domain/ -v             # fast unit tests (zero I/O)
uv run pytest tests/application/ -v         # loop + pipeline (mocked ports)
uv run pytest tests/infra/ -v              # infra tests
uv run pytest tests/evals/ -v               # deterministic corpus + live/judge/feedback contracts
uv run pytest tests/regression/ -v          # golden PDF/package regression suite
uv run pytest tests/e2e/ -v               # phase gate tests

# Dev server (API + bot with auto-reload)
BOT_TOKEN=your_token uv run python run.py

# Static/security gates (offline)
uv run ruff check src/ tests/ tools/
python3 tools/security_guards.py
git diff --check
```

## Tech Stack

| Component | Library |
|-----------|---------|
| Models & validation | Pydantic v2 |
| Templating | Jinja2 |
| Typesetting | Typst (via `typst-py`) |
| PDF inspection | pypdf (+ poppler `pdftotext` for ATS text-layer checks) |
| CLI | Typer |
| Data files | PyYAML |
| API | FastAPI + Uvicorn |
| AI | LiteLLM |
| Progress | tqdm |
| Config | python-dotenv |
| Bot | python-telegram-bot v21 |

## Implementation Phases

### Core Phases

| Phase | Status | Description |
|-------|--------|-------------|
| **1 — CLI & Templating** | ✅ Done | Load YAML → Jinja2 → Typst → PDF |
| **2 — Constraint Engine** | ✅ Done | Heuristic loop: spacing → font → pruning |
| **3 — AI Integration** | ✅ Done | LLM scoring, rephrasing, grounding guard |
| **4 — API & Persistence** | ✅ Done | FastAPI endpoints, caching, history |
| **Agentic Loop** | ✅ Done | AI-guided layout adjustment strategy |
| **5 — Telegram Bot & Dev Tools** | ✅ Done | Bot UI, `/settings`, `/stop`, `/set`, progress tracker, `run.py` |

### Integrated Phases (from ai-job-search)

| Phase | Status | Description |
|-------|--------|-------------|
| **1 — PDF Verification + ATS** | ✅ Done | `pdftotext` text-layer checks; pypdf fallback |
| **2 — Drafter-Reviewer** | ✅ Done | Two-agent review pass with deterministic Part A edits |
| **3 — Job Evaluation + Eligibility Gate** | ✅ Done | Deterministic eligibility + LLM fit scoring |
| **4 — Profile Consolidation + Grounding** | ✅ Done | single SSOT `data/master.yaml` (gitignored, PII) |
| **5 — Writing Style Guardrails** | ✅ Done | Deterministic style checks in the verification loop |
| **6 — Template Registry (Typst)** | ✅ Done | Manifest + mandatory test compile |
| **7 — Application Lifecycle Tracker** | ✅ Done | Outcome records, follow-ups, archives |
| **8 — Security Model** | ✅ Done | Untrusted input, tool allowlist, CI guards |
| **9 — Behavioral Profile Skill** | ⬜ To Do | Interview prep integration |
| **10 — Cover Letter Generation (Typst)** | ✅ Done | Tailored cover letters via `templates/cover_letter/` |
| **11 — Salary Benchmarking** | ⬜ To Do | Optional BYO data |
| **12 — Upstream Update Preview** | ⬜ To Do | Safe merge workflow |
| **Reliability Baseline (CVT-40, 43–51)** | ✅ Done | Offline self-contained Typst template, verifier/run-writer contracts, grounded gap reports, golden PDF regression suite, required CI offline PDF gate |
| **Evaluation Flywheel + UX (CVT-22/25/3/37)** | ✅ Done | 29-scenario corpus, live compare/judge, immutable feedback, learning/promotion/rollback, optimizer, progress/SSE, upstream update safety |

See the Backlog-managed agent handoff document
`backlog/docs/plans/reliable-cv-generation/doc-10 - Verified-Reliability-Status-and-Agent-Handoff.md`
(`backlog doc view doc-10`) for exact verification commands, operational
quickstart, architecture contracts, and remaining optional tasks.

See [docs/usage.md](docs/usage.md) for detailed commands and [docs/phases.md](docs/phases.md) for the original design.
