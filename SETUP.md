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
- CV and cover-letter rendering compile in-process; no separate binary needed.
- Template registration/test compile also uses the bundled binding for the
  default `typst compile {file}` command (`run_compile` routes that exact default
  command through the Python binding). Custom `--compile-cmd` values still run
  as subprocesses and may need their own engine installed.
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
| **OpenCode Go** | `OPENCODE_API_KEY` | `deepseek-v4.1-flash` | Provider `opencode_go`; base URL `https://opencode.ai/zen/go/v1`; requires session header (auto-generated) |
| **OpenCode Zen** | `OPENCODE_API_KEY` | `deepseek-v4.1-flash` | Provider `opencode_zen`; base URL `https://opencode.ai/zen/v1` |
| **Local (Ollama)** | (none) | `ollama/llama3.1:70b` | Run locally, no API key |
| **Local (LM Studio)** | (none) | `openai/your-model` | OpenAI-compatible local server |

**OpenCode Go (verified):**
```bash
# .env: OPENCODE_API_KEY=...   (optional OPENCODE_SESSION_ID=stable-session-id)
uv run python -m src.entrypoints.cli test-llm \
  --provider opencode_go --model deepseek-v4.1-flash --log-format json
uv run python -m src.entrypoints.cli generate \
  --master data/master_example.yaml --config data/config_example.yaml \
  --jd data/job_description.txt --output output/resume.pdf \
  --provider opencode_go --model deepseek-v4.1-flash --timeout 120 \
  --generate-summary --cover-letter --gap-report
```

OpenCode requests automatically send `x-opencode-session` and a
`cv-typist/<version>` User-Agent; set `OPENCODE_SESSION_ID` to reuse a stable
session id across runs. `.env` is loaded automatically by the CLI.

**Structured terminal logs:** every CLI command supports `--log-format text|json`
and `--log-level`; JSON mode emits pure JSON Lines on stderr for ingestion
(including file-load hashes, LLM request/response metadata, and run-package
events) and moves human output to stdout. API keys and prompt/profile contents
are never logged. Use `test-llm` to validate key presence and connectivity.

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

The tracked example reflects Mohammad Alam's profile from the reference CV,
including the default 2-line summary; experience totals use rounded-up whole years
(three roles, eight skill categories, six projects, engineering education) and
the default template matches its 2-page LaTeX-style layout. Replace private
details in your own `data/master.yaml`; all automated tests use synthetic
`example.com` fixtures and never read the private file.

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

## 8. Upstream Updates

CV Typist can be maintained as a personal fork without mixing framework releases
with private customization. The intended workflow is:

1. Fork the framework repository and clone your fork.
2. Personalize your profile, writing rules, configuration, and templates.
3. Preview an upstream tagged release with `check_upstream_updates.py`.
4. Apply safe framework changes, review personalized conflicts, then commit the
   resulting working-tree changes yourself.

The script fetches tags from `origin` by default. If no tag is supplied, it lists
the available tags and asks you to choose one. It never accepts a branch name.

```bash
# Fetch and list tagged releases, then choose one for a preview
uv run python tools/check_upstream_updates.py --dry-run

# Preview a specific tagged release from another configured remote
uv run python tools/check_upstream_updates.py --upstream upstream --tag v2.0.0 --dry-run

# Apply framework files and review each personalized conflict interactively
uv run python tools/check_upstream_updates.py --upstream upstream --tag v2.0.0 --apply

# Non-interactive apply: update framework files and keep local conflict versions
uv run python tools/check_upstream_updates.py --upstream upstream --tag v2.0.0 --apply --yes
```

Personalized paths are `CLAUDE.md`, `skills/01-candidate-profile.md`,
`skills/02-behavioral-profile.md`, `skills/03-writing-style.md`,
`data/master.yaml`, `data/config.yaml` (a private copy of the tracked
`data/config_example.yaml`), `documents/`, `templates/`, `output/`, and `.env`.
All of `templates/` is protected for safety. Other paths, including `src/`,
`tests/`, `tools/`, core `skills/*.md`, `docs/`, `pyproject.toml`, and `run.py`,
are framework files and can be updated automatically.

Safety guarantees:

- Preview is the default and writes nothing.
- Apply requires a clean working tree.
- Only annotated or lightweight tags are accepted, never branches.
- Personalized files are never overwritten automatically. Taking the upstream
  version requires an explicit interactive choice; `--yes` keeps local versions.
- Manual merge writes a sibling `.rej` diff and leaves the local file unchanged.
- The script never commits, pushes, rebases, checks out a branch, or rewrites
  history. Inspect the result and create the commit yourself.

## Troubleshooting

### `pdftotext` not installed
Verification falls back to pypdf in degraded mode: page-count, contact,
reading-order, text-integrity, style, and keyword checks still run against the
extracted text, with a warning and `text_layer` marked skipped. Install poppler
to enable the preferred extractor and full `text_layer` pass.

### `typst` not found when running `add-template`
The default `typst compile {file}` command is handled by the bundled Python
`typst` binding, so no separate binary is required. If you pass a custom
`--compile-cmd` (for example LaTeX or a custom Typst CLI invocation), install
that engine or adjust the command. CV rendering itself needs no binary —
`typst-py` compiles in-process.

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
