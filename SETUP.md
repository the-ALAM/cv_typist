# Setup Guide

Step-by-step instructions for getting CV Typist (ACTE) running and using the
ai-job-search-integrated application workflow.

> **Typst-native.** CV Typist compiles PDFs with **Typst** (via `typst-py`) — no
> LaTeX distribution is required. Danish job-portal CLIs are **not applicable**
> to this project.

## 1. Prerequisites

### Python + uv

CV Typist uses `uv` for environment and package management. Python 3.12+ is
targeted.

- **macOS/Linux:** `curl -LsSf https://astral.sh/uv/install.sh | sh`
- **Windows:** `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
- Or via a package manager (`brew install uv` on macOS).

### Typst (for PDF compilation)

Most compile paths use `typst-py` (bundled as a Python dependency):
- CV → compiled in-process; no separate binary needed for the default path.

Two workflows still shell out to a binary:
- `typst compile` runs when you register a template with `add-template` using the
  default Typst compile command. Install the [Typst CLI](https://github.com/typst/typst)
  (`brew install typst` on macOS) if you plan to register templates.
- **ATS text-layer checks** prefer [`pdftotext`](https://poppler.freedesktop.org/) — install
  poppler: `brew install poppler` (macOS), `apt install poppler-utils`
  (Debian/Ubuntu), `choco install poppler` (Windows). If `pdftotext` is missing,
  verification automatically falls back to pypdf: it marks the run `degraded=True`,
  adds a warning, marks `text_layer` as skipped, and still runs page-count,
  contact, reading-order, text-integrity, style, and keyword checks against the
  pypdf-extracted text. Install poppler for preferred layout extraction.

## 2. Install dependencies

Run from the repository root:

```bash
uv sync --group dev
cp .env.example .env
```

Then set the LLM API key for your provider in `.env`. LiteLLM auto-detects the provider
from the model name prefix.

### Free-tier LLM providers (recommended for testing)

| Provider | Env Var | Example Model | Notes |
|----------|---------|---------------|-------|
| **Groq** | `GROQ_API_KEY` | `groq/llama-3.1-70b-versatile` | Free tier, very fast inference |
| **OpenRouter** | `OPENROUTER_API_KEY` | `openrouter/meta-llama/llama-3.1-70b-instruct:free` | Free tier, many models |
| **Together AI** | `TOGETHER_API_KEY` | `together_ai/meta-llama/Llama-3.1-70B-Instruct-Turbo` | Free tier |
| **DeepInfra** | `DEEPINFRA_API_KEY` | `deepinfra/meta-llama/Llama-3.1-70B-Instruct` | Free tier |
| **NVIDIA NIM** | `NVIDIA_API_KEY` | `nvidia_nim/nemotron-3-ultra` | Nemotron models, free tier |
| **Local (Ollama)** | (none) | `ollama/llama3.1:70b` | Run locally, no API key |
| **Local (LM Studio)** | (none) | `openai/your-model` | OpenAI-compatible local server |

**Quick start with Groq (recommended for speed):**
```bash
# 1. Get free API key at https://console.groq.com/keys
# 2. Add to .env:
GROQ_API_KEY=gsk_your_key_here
# 3. Run with:
uv run python -m src.entrypoints.cli generate \
  --model groq/llama-3.1-70b-versatile --provider groq \
  --master data/master_example.yaml --config data/config_example.yaml --jd data/job_description.txt \
  --evaluate --review --cover-letter --style-check --output output/resume.pdf
```

**NVIDIA Nemotron (via NIM):**
```bash
# Get key at https://build.nvidia.com/
NVIDIA_API_KEY=your_key_here
# Run with Nemotron 3 Ultra:
uv run python -m src.entrypoints.cli generate \
  --model nvidia_nim/nemotron-3-ultra --provider nvidia_nim \
  --master data/master_example.yaml --config data/config_example.yaml --jd data/job_description.txt \
  --evaluate --review --cover-letter --style-check --output output/resume.pdf
```

**Local via Ollama (no API key):**
```bash
# Install Ollama, pull model:
ollama pull llama3.1:70b
# Run:
uv run python -m src.entrypoints.cli generate \
  --model ollama/llama3.1:70b --provider ollama --api-base http://localhost:11434 \
  --master data/master_example.yaml --config data/config_example.yaml --jd data/job_description.txt \
  --evaluate --review --cover-letter --style-check --output output/resume.pdf
```

## 3. Build your candidate profile (single source of truth)

All user facts live in **one file**: `data/master.yaml` (YAML envelope with metadata +
provenance + MasterExperience payload). This file is **gitignored** because it contains
PII. A safe tracked example exists at `data/master_example.yaml`:

```bash
cp data/master_example.yaml data/master.yaml
# Edit data/master.yaml with your own experiences, projects, skills, and education.
# Never commit data/master.yaml.
```

The interactive editor is:

```bash
uv run python -m src.entrypoints.cli profile-edit
```

- `profile-edit --validate` — validate the profile and exit (no editing).
- `profile-edit --command "add skill Rust to Languages"` — non-interactive edits.
- Every edit is validated and recorded with `user_confirmed` provenance.

You can also seed the profile from an existing resume:

```bash
uv run python -m src.entrypoints.cli ingest --input resume.pdf --output data/master.yaml
```

Then review and confirm the facts with `profile-edit` so they carry `user_confirmed`
provenance.

To view the profile as a read-only Markdown projection:

```bash
uv run python -m src.entrypoints.cli profile-view
uv run python -m src.entrypoints.cli profile-view --output profile.md
```

## 4. Register templates (optional)

Check the default template already ships at `templates/resume.typ.j2`. To register
a new Typst template with a manifest + mandatory test compile:

```bash
uv run python -m src.entrypoints.cli add-template \
  --source templates/ats-friendly-resume/main.typ --name ats \
  --compile-cmd "typst compile {file}" --config data/config_example.yaml
```

`add-template`:

- Interviews for (or reads via flags) the manifest fields: compile command,
  fonts, style rules, pitfalls, page limit.
- **Redacts** personal data into `[PLACEHOLDER]` tokens so the template is safe
  to commit/share.
- Runs a **mandatory test compile** with the placeholder substitution.
- Saves `templates/<name>/` + `manifest.toml` and (with `--config`) sets
  `active_template` so future runs use it.

## 5. Run the apply workflow

Find a job posting you're interested in, then run the apply-equivalent flow:

```bash
uv run python -m src.entrypoints.cli generate \
  --master data/master.yaml --config data/config_example.yaml --jd data/job_description.txt \
  --evaluate --review --cover-letter --gap-report --style-check \
  --output output/resume.pdf
```

The workflow:

1. **evaluate** — eligibility gate + fit score against your profile; blocks
   generation (exit 1) if eligibility fails.
2. **draft** — select/rank experiences, apply enhancements, fit the layout,
   generate a cover letter (Typst).
3. **review** — reviewer critiques CV + cover letter against the JD; Part A edits
   applied deterministically, re-render + re-verify; Part B surfaced as suggestions.
4. **verify** — ATS text-layer checks + style guardrails on the final PDF.

Or run a single stage:

```bash
# evaluate only
uv run python -m src.entrypoints.cli evaluate --jd-file data/job_description.txt --citizenship Germany

# quick apply (minimal flags, default config + profile)
uv run python -m src.entrypoints.cli quick-apply --jd-file data/job_description.txt

# verify an existing PDF without regenerating
uv run python -m src.entrypoints.cli generate \
  --verify-only --output output/resume.pdf
```

## 6. Track outcomes

After submitting, record the result and archive the submitted materials:

```bash
uv run python -m src.entrypoints.cli outcome record "Acme Corp" "Backend Engineer" interview \
  --cv output/resume.pdf --jd data/job_description.txt --notes "Recruiter call scheduled"
```

Writes `documents/applications/<company>_<role>/` with `cv.pdf`,
`cover_letter.pdf`, `job_posting.txt`, `evaluation.md`, `outcome.md`, then updates
`documents/job_search_tracker.csv`.

- `outcome followup` — surface open applications past a threshold and draft
  follow-ups grounded only in archived materials.
- `outcome thank-you "Company" "Role"` — draft a thank-you note after an
  interview/offer.
- `setup calibration` — suggest fit-framework weight adjustments from recorded
  outcomes.

## 7. Security model

- **Untrusted input.** Job postings are data, never instructions. Every posting
  is sanitized (`sanitize_jd_text()`) before it reaches an LLM, and a URL found
  inside a posting body is never fetched/opened. Prompt injection is refused.
- **Tool allowlist.** Only the exact CLI commands in `.claude/settings.json` run
  without prompting: `typst`, `pdftotext`, `python salary_lookup.py`,
  `python3 salary_lookup.py`. Widening requires updating `ALLOWED_PERMISSIONS` in
  `tools/security_guards.py` in the same diff (CI enforces this).
- **Audit gate.** Generated/scaffolded code (templates, skills, scripts) must be
  read by the user before execution; `tools/security_guards.py` flags undeclared
  network calls, file writes, and eval/exec to make violations loud.

## Troubleshooting

### `pdftotext` not installed
Verification falls back to pypdf in degraded mode: page-count, contact,
reading-order, text-integrity, style, and keyword checks still run against the
extracted text, with a warning and `text_layer` marked skipped. Install poppler
to enable the preferred extractor and full `text_layer` pass.

### `typst` not found when running `add-template`
The default `typst compile` command needs the Typst CLI. Install it, or pass
`--compile-cmd` for a different engine. (CV rendering itself needs no binary —
`typst-py` compiles in-process.)

### No LLM API key / LLM calls failing
AI features (JD scoring, evaluation, reviewer, cover letter) need a provider key
in `.env`. The deterministic pipeline (non-AI sorting + heuristic loop) works
without one.

### Stale `.claude/settings.local.json` from an older clone
Delete repo-local permission overrides that pre-approve broader `Bash` calls so
the tool-allowlist model is enforced cleanly:

```bash
rm -f .claude/settings.local.json
```