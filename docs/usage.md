# CV Typist — Usage Commands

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

### Specify LLM model

```bash
uv run python -m src.entrypoints.cli generate \
  --master data/master_example.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt \
  --model gpt-4o \
  --output output/resume.pdf
```

## Environment Variables

| Variable | Purpose |
|----------|---------|
| `OPENAI_API_KEY` | Required for `--jd` and `--agentic` paths (LiteLLM) |
| `ACTE_CACHE_DIR` | Override default cache directory for the API |

> **Note:** Without `--jd`, no LLM API calls are made — the system sorts experiences by priority and uses the deterministic heuristic loop.
