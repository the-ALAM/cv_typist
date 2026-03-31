# CV Typist — Usage Commands

## Setup

```bash
# Install dependencies
uv sync --group dev

# Copy and configure environment (only needed for AI features)
cp .env.example .env
# Edit .env with your OPENAI_API_KEY
```

## Tests

```bash
# Run all tests (140 passing)
uv run pytest tests/ -v

# Run by layer
uv run pytest tests/domain/ -v             # fast unit tests (zero I/O)
uv run pytest tests/application/ -v         # loop + pipeline (mocked ports)
uv run pytest tests/infra/ -v              # infra tests
uv run pytest tests/e2e/ -v               # phase gate tests
```

## Lint

```bash
uv run ruff check src/ tests/              # check
uv run ruff check src/ tests/ --fix        # auto-fix
```

## CLI — PDF Generation

### No AI (sorts experiences by priority)

```bash
uv run python -m src.entrypoints.cli \
  --master data/master_example.yaml \
  --config data/config_example.yaml \
  --output output/resume.pdf
```

### With AI selection (requires LLM API key)

```bash
uv run python -m src.entrypoints.cli \
  --master data/master_example.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt \
  --output output/resume.pdf
```

### With AI + agentic loop

```bash
uv run python -m src.entrypoints.cli \
  --master data/master_example.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt \
  --agentic \
  --output output/resume.pdf
```

### Specify LLM model

```bash
uv run python -m src.entrypoints.cli \
  --master data/master_example.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt \
  --model gpt-4o \
  --output output/resume.pdf
```

### All CLI flags

| Flag | Default | Description |
|------|---------|-------------|
| `--master` | (required) | Master experience YAML/JSON file |
| `--config` | (required) | TailoredConfig YAML/JSON file |
| `--output` | `output/resume.pdf` | Output PDF path |
| `--templates-dir` | `templates` | Jinja2+Typst templates directory |
| `--template-name` | `resume.typ.j2` | Template filename |
| `--jd` | None | Job description text file (enables AI) |
| `--model` | `gpt-4o-mini` | LLM model name |
| `--agentic / --no-agentic` | `--no-agentic` | Use AI-guided loop |

## API — FastAPI Server

### Start the server

```bash
uvicorn src.entrypoints.api:app --reload
```

### Endpoints

#### `POST /generate` — Synchronous PDF generation

```bash
curl -X POST http://localhost:8000/generate \
  -F "master=@data/master_example.yaml" \
  -F "config=@data/config_example.yaml" \
  -F "job_description=Senior Python engineer at a fintech startup"
```

#### `POST /tailor` — Async background generation

```bash
curl -X POST http://localhost:8000/tailor \
  -F "master=@data/master_example.yaml" \
  -F "config=@data/config_example.yaml"
```

Returns `{"job_id": "...", "status": "pending"}`.

#### `GET /status/{job_id}` — Check job status

```bash
curl http://localhost:8000/status/{job_id}
```

Returns status (`pending`, `running`, `completed`, `failed`) and result on completion.

#### `GET /history` — List generation history

```bash
curl http://localhost:8000/history
curl http://localhost:8000/history?page=2&per_page=10
```

## Environment Variables

| Variable | Required | Default | Purpose |
|----------|----------|---------|---------|
| `OPENAI_API_KEY` | For AI features | — | LLM provider key (LiteLLM supports OpenAI, Anthropic, etc.) |
| `ACTE_CACHE_DIR` | No | `output/cache` | File-based content cache directory |
| `ACTE_HISTORY_DIR` | No | `output/history` | Generation history storage |
| `ACTE_TEMPLATES_DIR` | No | `templates` | Jinja2+Typst templates directory (API only) |
| `ACTE_TEMPLATE_NAME` | No | `resume.typ.j2` | Template filename (API only) |

> **Note:** Without `--jd`, no LLM API calls are made — the system sorts experiences by priority and uses the deterministic heuristic loop. No API key needed.
