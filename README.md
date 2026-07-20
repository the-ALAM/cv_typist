# CV Typist — Agentic CV Tailoring Engine (ACTE)

A Python-based system that generates highly configurable CVs using **Typst** and **Jinja2**. It selects experiences from a master list, applies AI-driven tailoring based on a job description, and enforces strict physical constraints (page count) via a heuristic feedback loop.

## Quick Start

```bash
# Install dependencies
uv sync --group dev

# Copy and configure environment
cp .env.example .env
# Edit .env with your LLM API keys (only needed for AI features)
```

### CLI: Generate a CV

```bash
# Generate a PDF (no AI — sorts by priority)
uv run python -m src.entrypoints.cli \
  --master data/master_example.yaml \
  --config data/config_example.yaml \
  --output output/resume.pdf

# Generate with AI tailoring (requires LLM API key)
uv run python -m src.entrypoints.cli \
  --master data/master_example.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt \
  --output output/resume.pdf

# Generate with AI + agentic loop (LLM chooses adjustment strategy)
uv run python -m src.entrypoints.cli \
  --master data/master_example.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt \
  --agentic \
  --output output/resume.pdf
```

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

### Two Loop Modes

- **Deterministic** (default) — Fixed A→B→C→D order: spacing reduction, font binary search, section pruning, experience pruning
- **Agentic** (`--agentic`) — LLM advisor chooses the best adjustment per iteration (spacing, font, rephrase bullet, prune section, or prune experience)

## Project Structure

```
cv_typist/
├── src/
│   ├── domain/          # Pure models, state, exceptions (no I/O)
│   │   ├── models.py    # Pydantic schemas: ExperienceItem, LayoutParams, etc.
│   │   ├── actions.py   # Immutable action types for the heuristic loop
│   │   ├── state.py     # GenerationState (frozen dataclass)
│   │   ├── types.py     # Type aliases
│   │   └── exceptions.py
│   ├── application/     # Orchestration (imports domain/ only)
│   │   ├── loop.py      # HeuristicLoop controller (deterministic)
│   │   ├── agentic_loop.py  # AgenticLoop controller (AI-guided)
│   │   ├── pipeline.py  # Full pipeline coordinator
│   │   └── ports.py     # Abstract protocols (RendererPort, LLMClientPort, etc.)
│   ├── infra/           # Concrete implementations (imports domain/ + application/ports)
│   │   ├── renderer.py  # Jinja2 + Typst compilation
│   │   ├── loader.py    # YAML/JSON file loading
│   │   ├── llm.py       # LiteLLM wrapper
│   │   ├── selection.py # SelectionAgent (AI scoring/rephrasing)
│   │   ├── grounding.py # GroundingGuard (hallucination detection)
│   │   ├── loop_advisor.py  # LoopAdvisor (AI-guided loop decisions)
│   │   └── cache.py     # File-based content cache
│   ├── infra/progress.py# PhaseTracker (tqdm progress, LLM heartbeat timing)
│   └── entrypoints/     # Thin wrappers (CLI, API, Telegram bot)
│       ├── cli.py       # Typer CLI
│       ├── api.py       # FastAPI routes
│       └── telegram_bot.py  # Telegram bot (python-telegram-bot v21)
├── run.py               # Dev entrypoint: API + bot with auto-reload
├── templates/
│   └── resume.typ.j2   # Jinja2 + Typst template
├── data/
│   ├── master_example.yaml  # 6 example experiences
│   └── config_example.yaml  # Example tailoring config
├── tests/
│   ├── domain/          # Pure unit tests (zero I/O)
│   ├── application/     # Loop + pipeline tests (mocked ports)
│   ├── infra/           # Renderer, cache, selection, advisor tests
│   └── e2e/             # Phase gate tests
├── output/              # Generated PDFs
├── docs/                # Design documents
├── .env.example         # Environment variable template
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

```yaml
experiences:
  - id: "exp-001"
    role: "Senior Software Engineer"
    company: "Acme Corp"
    date: "2022-01 – 2024-03"
    bullets:
      - "Designed and shipped a Python/FastAPI microservice handling 50k req/day"
    keywords: ["Python", "FastAPI", "Kafka"]
    priority: 0.95    # 0.0–1.0; higher = keep under page pressure
```

### Tailoring Config (`data/config_example.yaml`)

```yaml
max_pages: 1               # Hard page limit
min_font_size_pt: 8.5      # Floor for font reduction
allow_rephrasing: false     # Enable AI bullet rewriting
alpha: 0.5                  # Pruning weight: alpha*match_score + (1-alpha)*priority
agentic_loop: false         # Use AI-guided loop instead of fixed heuristic
```

## CLI Usage

```bash
# Basic generation (no AI)
uv run python -m src.entrypoints.cli \
  --master data/master_example.yaml \
  --config data/config_example.yaml

# With AI selection + rephrasing
uv run python -m src.entrypoints.cli \
  --master data/master_example.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt

# With AI + agentic loop
uv run python -m src.entrypoints.cli \
  --master data/master_example.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt \
  --agentic

# Specify LLM model
uv run python -m src.entrypoints.cli \
  --master data/master_example.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt \
  --model gpt-4o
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

You can also use `--provider` as a shorthand:
```
uv run python -m src.entrypoints.cli \
  --master data/master_example.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt \
  --provider anthropic
```

## Development

```bash
# Install dev dependencies
uv sync --group dev

# Run all tests (289 passing)
uv run pytest tests/ -v

# Run by layer
uv run pytest tests/domain/ -v             # fast unit tests (zero I/O)
uv run pytest tests/application/ -v         # loop + pipeline (mocked ports)
uv run pytest tests/infra/ -v              # infra tests
uv run pytest tests/e2e/ -v               # phase gate tests

# Dev server (API + bot with auto-reload)
BOT_TOKEN=your_token uv run python run.py

# Lint
uv run ruff check src/ tests/
uv run ruff check src/ tests/ --fix       # auto-fix
```

## Tech Stack

| Component | Library |
|-----------|---------|
| Models & validation | Pydantic v2 |
| Templating | Jinja2 |
| Typesetting | Typst (via `typst-py`) |
| PDF inspection | pypdf |
| CLI | Typer |
| Data files | PyYAML |
| API | FastAPI + Uvicorn |
| AI | LiteLLM |
| Progress | tqdm |
| Config | python-dotenv |
| Bot | python-telegram-bot v21 |

## Implementation Phases

| Phase | Status | Description |
|-------|--------|-------------|
| **1 — CLI & Templating** | ✅ Done | Load YAML → Jinja2 → Typst → PDF |
| **2 — Constraint Engine** | ✅ Done | Heuristic loop: spacing → font → pruning |
| **3 — AI Integration** | ✅ Done | LLM scoring, rephrasing, grounding guard |
| **4 — API & Persistence** | ✅ Done | FastAPI endpoints, caching, history |
| **Agentic Loop** | ✅ Done | AI-guided layout adjustment strategy |
| **5 — Telegram Bot & Dev Tools** | ✅ Done | Bot UI, `/settings`, `/stop`, `/set`, progress tracker, `run.py` |

See [docs/usage.md](docs/usage.md) for detailed commands and [docs/phases.md](docs/phases.md) for the original design.
