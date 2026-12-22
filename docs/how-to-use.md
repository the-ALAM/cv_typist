---
metadata:
  updated: 2026-12-23
  commit: fc58e1e
---

# How to Use CV Typist — Quick Guide

Bulleted quick reference. Full details: [usage.md](usage.md) ·
[usage-workflows.md](usage-workflows.md) (cold start, iteration, guarantees) ·
[system-features.md](system-features.md) (inventory).

## One-time setup

- `uv sync --group dev`
- `cp .env.example .env` → add your LLM API key (only for AI features; OpenCode uses `OPENCODE_API_KEY`)
- Verify AI connectivity: `test-llm --provider opencode_go --model deepseek-v4.1-flash --log-format json`
- `cp data/config_example.yaml data/config.yaml` (rarely needs edits)

## First use — from your existing CV

- `uv run python -m src.entrypoints.cli ingest --input my_cv.pdf --output data/master.yaml`
- **Review the ingested master** (LLM extraction can misread dates/companies):
  `profile-edit --validate`, fix with `profile-edit --command "fix dates at Acme to 2021-06 to 2023-08"`
- `data/master.yaml` is now your single source of truth — every document renders from it

## Daily loop

- **Is this job worth applying to?**
  `evaluate --jd-file jd.txt --citizenship Germany --visa "EU Blue Card"`
  (exit 1 = eligibility fail, saves you the effort)
- **Generate the CV:**
  `generate --master data/master.yaml --config data/config.yaml --jd jd.txt --output out/cv.pdf`
- **Better draft:** add `--review --optimize` (critic/defender/reviser pass; never worse than baseline)
- **Also want a cover letter:** add `--cover-letter`
- **Check an existing PDF:** `--verify-only` (+ `--style-check` for style rules)
- **Job post input:** plain-text file (`--jd jd.txt`) or paste to the Telegram bot — screenshots not supported

## After applying (close the loop)

- Rate it: `feedback --run-id <id> --rating 3` (or acceptance/rejection/error)
- Fix a wrong fact once: `feedback correct` → preview → confirm → auto-writes `master.yaml` with provenance
- Record outcome: `outcome record "Acme" "Backend Eng" interview --cv out/cv.pdf --jd jd.txt`
- Follow-ups: `outcome followup --days 14` · `outcome thank-you "Acme" "Backend Eng"`

## Spot-checking & iteration

- Every run is archived: `output/runs/<timestamp>_<id>/` — check `tailoring_plan.json` (what was selected + why), `verification.json` (gate results), `generation_manifest.json` (telemetry + active skill versions)
- Structured logs: add `--log-format json --log-level INFO` to any command for pure JSON Lines on stderr (file loads with hashes, LLM request/response metadata, run events)
- Compare drafts: generate twice (with/without `--optimize`), diff the PDFs
- Wrong fact? Fix once via `feedback correct` — applies to all future documents

## What you get guaranteed

- **No hallucinated experience** — facts flow one way (master → documents); GroundingGuard hard-fails invented metrics/dates; optimizer defender rejects keyword stuffing and unsupported claims; JD text is data, never instructions
- **Cross-document consistency** — CV, cover letter, gap report all render from the same derived facts; contradictions hard-fail verification
- **Never worse on failure** — any LLM/optimizer failure preserves the standard draft + records degradation
- **Everything archived** — every run, edit, feedback event, and outcome is auditable

## Other interfaces

- **Telegram bot:** `/generate`, `/feedback`, `/edit`, `/settings`, `/set optimize on|off`
- **API:** `POST /tailor` → poll `GET /status/{id}` or stream `GET /events/{id}` (SSE) → `GET /download/{id}`
- **Upstream updates:** `python3 tools/check_upstream_updates.py --dry-run` (protects your personalized files)
