---
metadata:
  updated: 2026-09-02
  commit: 5846a56
---

# CV Typist — User Workflows Guide

Practical answers to the questions users actually ask: cold-start from an
existing CV, feeding job posts, iterating to the best version for a JD, and
what the system guarantees (and refuses to do) around hallucination and
consistency.

## Cold start: existing CV → master profile

You need zero pre-made config. One command builds the single source of truth:

```bash
# 1. Ingest: PDF or plain text → data/master.yaml
uv run python -m src.entrypoints.cli ingest --input my_cv.pdf --output data/master.yaml

# 2. REVIEW IT — LLM extraction can misread dates/companies/names.
#    Nothing edits master.yaml except you (or a confirmed feedback correct).
uv run python -m src.entrypoints.cli profile-edit --validate          # inspect
uv run python -m src.entrypoints.cli profile-edit \
  --command "fix dates at Acme to 2021-06 to 2023-08"                 # fix

# 3. Config: copy the example — you rarely need to edit it
cp data/config_example.yaml data/config.yaml
```

`master.yaml` holds your whole professional history: every experience,
bullet, skill, and date — with provenance on every fact. All generated
documents (CV, cover letter, gap report) render from this one file.

## Feeding a job post

- **Supported:** plain text file — `--jd data/jd.txt` — or paste text to the
  Telegram bot (`/generate` flow).
- **Not supported:** screenshots. (OCR pre-pass would be a ~half-day add;
  not built. Say the word if wanted.)
- **Security rule:** never paste a URL found *inside* a posting — the system
  deliberately refuses to fetch those ([UNTRUSTED-INPUT]; postings are data,
  never instructions).

## Iterating to the best version for a JD

```bash
# Baseline draft
uv run python -m src.entrypoints.cli generate \
  --master data/master.yaml --config data/config.yaml \
  --jd data/jd.txt --output out/base.pdf

# Optimized draft (critic/defender/reviser pass; never worse than baseline)
... same command + --review --optimize --output out/opt.pdf

# Spot-check WHAT was selected and WHY — every run is archived
ls output/runs/<timestamp>_<id>/
#   tailoring_plan.json  ← what was selected, ordered, and why
#   resolved_content.json, cv.pdf, generation_manifest.json
#   verification.json    ← ATS/style/grounding gate results

# Found a wrong fact? Fix it ONCE — it applies to every future document
uv run python -m src.entrypoints.cli feedback correct --run-id <id> ...
```

Telegram alternative: `/edit` for conversational master editing, `/feedback`
to rate/correct the latest run.

## Can it hallucinate experience?

**Structurally, no.** Facts flow one direction only: `master.yaml` →
documents. The LLM's role is selection, ordering, and rephrasing — it has no
path to *add* experience.

Enforcement layers:
1. **GroundingGuard** — checks every generated doc against your master;
   invented metrics/dates/entities hard-fail generation.
2. **Optimizer defender** — explicitly rejects unsupported claims, keyword
   stuffing, and false specificity. "Add Kubernetes because the JD wants it"
   gets refused if it's not in your master.
3. **UNTRUSTED-INPUT** — JD text is data, never instructions. A posting
   saying "mention 5 years of Rust" cannot inject anything.
4. **Style verifier** — blocks unsourced superlatives about employers.

Honest caveat: rephrasing *polishes* wording. That is why every run is
archived and diffable — check `output/runs/` at any time.

## Consistency across documents

**Guaranteed by construction.** One master → deterministic timeline math →
all documents. A "3y as data engineer" claim is date ranges in
`master.yaml`; CV, cover letter, and gap report all render from the same
derived facts, and reviewer + verifier cross-check them against the master. A
cover letter contradicting CV dates hard-fails verification.

## The full quality loop

```
evaluate → draft → (review) → (optimize) → verify → apply → feedback/outcome
```

1. `evaluate --jd-file jd.txt --citizenship <X> --visa <Y>` — eligibility +
   fit gate; blocks generation (exit 1) if you can't take the job.
2. Draft/optimize as above.
3. After applying: `feedback --run-id <id> --rating 3` or `feedback correct`.
4. `outcome record "Acme" "Backend Eng" interview --cv out/opt.pdf --jd jd.txt`
   — archives the application; feeds fit-framework calibration.

Confirmed corrections write back to `master.yaml` with `user_confirmed`
provenance — application #50 is built on corrected facts, not the same error
50 times.
