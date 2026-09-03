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
# Run all tests (197 passing)
uv run pytest tests/ -v

# Run by layer
uv run pytest tests/domain/ -v             # fast unit tests (zero I/O)
uv run pytest tests/application/ -v         # loop + pipeline (mocked ports)
uv run pytest tests/infra/ -v              # infra tests (incl. agent skills)
uv run pytest tests/e2e/ -v               # phase gate tests
```

## Lint

```bash
uv run ruff check src/ tests/              # check
uv run ruff check src/ tests/ --fix        # auto-fix
```

## CLI — Ingesting an Existing Resume

Convert an existing PDF or text resume into a master experience YAML:

```bash
# From PDF
uv run python -m src.entrypoints.cli ingest \
  --input my_resume.pdf \
  --output data/master.yaml

# From plain text
uv run python -m src.entrypoints.cli ingest \
  --input resume.txt \
  --output data/master.yaml \
  --model gpt-4o
```

**Cold-start workflow (existing CV, no config yet):** ingest → review/fix via
`profile-edit` → `cp data/config_example.yaml data/config.yaml` → generate.
See [usage-workflows.md](usage-workflows.md) for the full guide — JD input
formats, iterating on a JD, anti-hallucination guarantees, and cross-document
consistency.

## CLI — PDF Generation

### No AI (sorts experiences by priority)

```bash
uv run python -m src.entrypoints.cli generate \
  --master data/master_example.yaml \
  --config data/config_example.yaml \
  --output output/resume.pdf
```

### With AI selection (requires LLM API key)

```bash
uv run python -m src.entrypoints.cli generate \
  --master data/master_example.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt \
  --output output/resume.pdf
```

### With AI + agentic loop

```bash
uv run python -m src.entrypoints.cli generate \
  --master data/master_example.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt \
  --agentic \
  --output output/resume.pdf
```

### With all agent skills enabled

```bash
uv run python -m src.entrypoints.cli generate \
  --master data/master_example.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt \
  --generate-summary \
  --enhance-bullets \
  --cover-letter \
  --gap-report \
  --auto-template \
  --output output/resume.pdf
```

### All CLI flags

#### `generate` command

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
| `--generate-summary / --no-generate-summary` | `--no-generate-summary` | Add professional summary |
| `--enhance-bullets / --no-enhance-bullets` | `--no-enhance-bullets` | Enhance bullet impact (STAR format) |
| `--cover-letter / --no-cover-letter` | `--no-cover-letter` | Generate cover letter alongside PDF |
| `--gap-report / --no-gap-report` | `--no-gap-report` | Print gap analysis report |
| `--auto-template / --no-auto-template` | `--no-auto-template` | Auto-select template based on JD |

#### `ingest` command

| Flag | Default | Description |
|------|---------|-------------|
| `--input` | (required) | PDF or text file to parse |
| `--output` | `data/master.yaml` | Output YAML path |
| `--model` | `gpt-4o-mini` | LLM model name |

## API — FastAPI Server

### Start the server

```bash
uvicorn src.entrypoints.api:app --reload
```

### Endpoints

#### Core Generation

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/generate` | Synchronous PDF generation |
| `POST` | `/tailor` | Async background generation |
| `GET` | `/status/{job_id}` | Check job status |
| `GET` | `/history` | Paginated generation history |
| `GET` | `/preview` | 501 (deferred) |

#### Agent Skills (Phase 5)

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/ingest` | Parse text → MasterExperience JSON |
| `POST` | `/parse-jd` | Parse raw JD → structured ParsedJD |
| `POST` | `/cover-letter` | Generate tailored cover letter |
| `POST` | `/gap-analysis` | Analyze JD vs experience gaps |

### Example API calls

```bash
# Ingest a resume
curl -X POST http://localhost:8000/ingest \
  -H "Content-Type: application/json" \
  -d '{"text": "Jane Doe\nSenior Engineer at Acme Corp...", "source_type": "text"}'

# Parse a job description
curl -X POST http://localhost:8000/parse-jd \
  -H "Content-Type: application/json" \
  -d '{"job_description": "We are looking for a Senior Data Engineer..."}'

# Generate a cover letter
curl -X POST http://localhost:8000/cover-letter \
  -H "Content-Type: application/json" \
  -d '{"master": {...}, "job_description": "..."}'

# Run gap analysis
curl -X POST http://localhost:8000/gap-analysis \
  -H "Content-Type: application/json" \
  -d '{"master": {...}, "job_description": "..."}'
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
