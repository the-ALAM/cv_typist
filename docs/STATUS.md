---
name: status
description: Verified current ACTE/cv_typist system status, test gates, and operational notes
metadata:
  type: specification
  updated: 2026-12-22
  commit: 6d425b0
---

# ACTE — Current System Status

> Last updated: 2026-12-22 (reliability baseline branch `feat/cvt-reliable-baseline`).

## What's Working

The full generation pipeline is operational offline for rendering/verification
and supports optional LLM tailoring, cover letters, gap reports, review, the API,
and the Telegram bot.

```
Master YAML → validation → optional AI selection/tailoring → HeuristicLoop
  → Typst render (self-contained default template) → PDF verification
  → atomic run package under output/runs/<UTC>_<run_id>/
```

### Quick start

```bash
uv sync --group dev
cp data/master_example.yaml data/master.yaml   # edit with your own experience (gitignored)
cp .env.example .env                           # add an LLM key only if using AI features

# Deterministic PDF (no AI)
uv run python -m src.entrypoints.cli generate \
  --master data/master.yaml --config data/config_example.yaml \
  --output output/resume.pdf

# AI-tailored PDF + package from a JD
uv run python -m src.entrypoints.cli generate \
  --master data/master.yaml --config data/config_example.yaml \
  --jd job.txt --output output/resume.pdf \
  --generate-summary --cover-letter --gap-report --review --style-check

# Quick apply (defaults to data/master.yaml + data/config_example.yaml)
uv run python -m src.entrypoints.cli quick-apply --jd-file job.txt --output-dir output
```

`data/master.yaml` is private and gitignored; never commit it. The synthetic
`data/master_example.yaml` is safe for examples/tests.

### Core pipeline

- **CLI & Templating**: YAML master/config → Jinja2 `templates/resume.typ.j2` → Typst PDF.
  Default template is self-contained (no `@preview` package imports/network).
- **Constraint Engine**: `HeuristicLoop` fits pages via spacing → font binary
  search/linear fallback → section pruning → experience pruning; `AgenticLoop`
  is optional with deterministic fallback.
- **AI Integration**: `SelectionAgent`, `JDParserAgent`, `SummaryWriter`,
  `KeywordOptimizer`, `CoverLetterAgent`, `GapAnalysisAgent`, `BulletEnhancer`,
  `SectionOrderer`, `ApplicationReviewer`, `LoopAdvisor`, `GroundingGuard`,
  `ConsolidatedDrafter`. Provider routing is via LiteLLM; LM Studio/OpenAI/local
  compatible endpoints are supported.
- **PDF Verification + ATS**: page count, contact (email/phone literal), reading
  order, text integrity, keyword coverage, style guardrails and template rules.
  Preferred extractor is `pdftotext`; when absent, the pypdf fallback still runs
  every text-layer check with `degraded=True` and a warning. Stable check names:
  `page_count`, `text_layer`, `contact`, `reading_order`, `text_integrity`,
  `style_rule_<rule>`, `known_pitfalls`, `keyword_coverage`.
- **Grounded Gap Reports**: matched/partial requirements cite canonical
  experience `evidence_ids`; suggestions reject invented skills, metrics, dates,
  and job-history claims; untrusted JD text is never candidate evidence and is
  Markdown-escaped in reports. Grounding failures preserve the prior validated
  report and record structured `grounding_failures` + warnings in the artifact
  and run manifest.
- **Application Packages**: every CLI/API/Telegram generation uses the shared
  `RunArtifactWriter` producing an atomic timestamped directory under
  `output/runs/`. Complete packages contain `cv.pdf`, `job_description.txt`,
  `resolved_content.json`, `tailoring_plan.json`, `verification.json`,
  `generation_manifest.json`, `warnings.json`; requested companions add
  `cover_letter.md`/`cover_letter.pdf`, `gap_report.md`, `review_report.md`.
  Companion failures produce `PARTIAL` manifests; primary CV write failures
  produce `FAILED` manifests with diagnostics.
- **Cover Letters**: `--cover-letter` renders a separate readable PDF (verified
  1-page limit + style checks) and never overwrites the main CV PDF.
- **Evaluation**: 21 synthetic deterministic scenarios (`tests/evals`) covering
  date precision/overlap/invalid ranges, grounding traps, prompt injection,
  unsupported keywords, style, contact, page pressure, and artifact
  partial/degraded manifests.
- **Golden PDF Regression**: 5 offline synthetic CV/JD cases in
  `tests/regression/` (basic, dense, no-AI fallback, mocked AI-tailored with
  summary/cover letter/gap report, missing-evidence) plus retained golden
  output at `tests/regression/golden/`.
- **API & Persistence**: FastAPI `/generate`, `/tailor`, `/status/{job_id}`,
  `/history`, `/download`, `/ingest`, `/parse-jd`, `/cover-letter`,
  `/gap-analysis`; `/preview` remains HTTP 501 (deferred).
- **Template Registry**: Typst manifests + mandatory test compile; unknown
  named templates raise clear errors instead of silently falling back.
- **Application Lifecycle**: outcome tracking, follow-ups, thank-you notes,
  archives, and fit calibration.

## Measured test gates (2026-12-22)

| Gate | Command | Result |
|------|---------|--------|
| Required offline PDF/package gate | `uv run pytest tests/regression/test_golden_pdf_regression.py tests/evals -m evalgate -q` | **24 passed, 1 skipped, 12 deselected** |
| CI-selected offline suite | `uv run pytest -m "not integration and not e2e" -q` | **859 passed, 5 skipped, 57 deselected** |
| Full local suite | `uv run pytest tests/ -q` | **916 passed, 2 skipped, 3 deselected** |
| Lint | `uv run ruff check src/ tests/ tools/` | **All checks passed** |
| Security guards | `python3 tools/security_guards.py` | **OK** |
| Diff hygiene | `git diff --check` | **Pass** |

No live LLM/network is required for the required offline PDF gate; Typst is
used in-process via the Python binding. Live-provider/integration/e2e smoke
tests remain optional and cannot mask the offline gate in CI.

## Component inventory (current)

| Component | File | Status |
|-----------|------|--------|
| Domain models | `src/domain/models.py` | ✅ Pydantic; includes `GapItem.evidence_ids`, verification, review, run models |
| Domain timeline | `src/domain/timeline.py` | ✅ Deterministic interval facts |
| Run package models | `src/domain/run.py` | ✅ Typed manifest + `RunStatus`; includes `grounding_failures` |
| Verification models | `src/domain/verification.py` | ✅ Checks, keyword matches, style checks |
| Ports | `src/application/ports.py` | ✅ Protocol boundaries incl. `ArtifactWriterPort` |
| Pipeline | `src/application/pipeline.py` | ✅ Orchestration, telemetry, grounded gap attachment, review/optimize |
| Candidate facts | `src/application/candidate_facts.py` | ✅ Union months, Present/as-of, relevant months |
| HeuristicLoop | `src/application/loop.py` | ✅ Deterministic page fitting |
| AgenticLoop | `src/application/agentic_loop.py` | ✅ AI-guided layout with fallback |
| Renderer | `src/infra/renderer.py` | ✅ Jinja2 + Typst + real string-literal escaping (`\u{23}`, `\u{40}`) |
| Verifier | `src/infra/verifier.py` | ✅ Stable checks; pypdf fallback keeps checks in degraded mode |
| Style verifier | `src/infra/style_verifier.py` | ✅ Em-dash/cliché/claims/bullets/cover-letter/tone checks |
| Run writer | `src/infra/run_artifacts.py` | ✅ Atomic packages; FAILED/PARTIAL truthful manifests; report rendering |
| Gap analysis | `src/infra/gap_analysis.py` | ✅ Evidence-ID + suggestion grounding |
| Grounding guard | `src/infra/grounding.py` | ✅ Entity comparison (regex + optional LLM) |
| Evals | `src/evals/{models,corpus,runner}.py` | ✅ 21 scenarios, JSON + Markdown reports |
| Template registry | `src/infra/template_registry.py` | ✅ Manifest validation, safe compile |
| CLI | `src/entrypoints/cli.py` | ✅ `generate`, `quick-apply`, `evaluate`, `ingest`, `profile-edit`, `add-template`, `outcome`, etc. |
| API | `src/entrypoints/api.py` | ✅ FastAPI endpoints + shared run writer |
| Telegram bot | `src/entrypoints/telegram_bot.py` | ✅ Async generation/editing/progress |

## Architecture Invariants

1. `domain/` imports stdlib/Pydantic only; `application/` never imports `infra/`;
   `infra/` implements ports; entrypoints only wire.
2. Every user-supplied string in a Typst template must pass through `| te`.
   The filter emits Typst-safe string-literal escapes (`\\`, `\"`, `\u{23}`,
   `\u{40}`); templates insert strings through `#text(...)`/parameters rather
   than bare markup quotes.
3. Untrusted job postings are data, never instructions: sanitize before LLM
   use, never follow URLs in posting bodies, never treat JD text as candidate
   evidence.
4. `data/master.yaml` is private/gitignored; synthetic `example.com` fixtures
   are used for every automated test.
5. Tests must provide objective evidence before a Backlog acceptance criterion
   is marked Done; use Backlog CLI for task/doc edits and `feat/*` → PR to main.

## Remaining / optional work

- Real `data/master.yaml` must be populated by the user before personal runs.
- Backlog tasks still open/optional: CVT-22.1, CVT-22.2, CVT-22.3, CVT-25,
  CVT-34, CVT-36, CVT-37, CVT-2..5, CVT-7, CVT-8.4, CVT-22.4 follow-ups (see
  `backlog task list`).
- `pdftotext` absent → degraded pypdf verification (all checks still run with
  warning); install poppler-utils for preferred extraction.
- Custom non-default templates with external Typst packages report missing
  prerequisites clearly rather than silently falling back.
- `/preview` is deferred HTTP 501.

## See Also

- Backlog handoff doc: `backlog/docs/plans/reliable-cv-generation/Verified-Reliability-Status-and-Agent-Handoff.md` (`doc-8`)
- `README.md`, `SETUP.md`, `.memory/` knowledge bundle
