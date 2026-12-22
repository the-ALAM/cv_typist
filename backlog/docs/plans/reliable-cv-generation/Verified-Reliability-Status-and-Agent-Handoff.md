---
id: doc-8
title: Verified Reliability Status and Agent Handoff
created_date: '2026-12-22T18:32:48Z'
updated_date: '2026-12-22T18:55:57Z'
labels:
  - reliability
  - handoff
---
# Verified Reliability Status and Agent Handoff

Updated: 2026-12-22 (branch `feat/cvt-reliable-baseline`)

## Verified landed behavior

- Default resume template (`templates/resume.typ.j2`) is self-contained — no `@preview/ats-friendly-resume` import, no network package fetch. A clean empty-package/cache `typst compile` succeeds and renders all sections with literal visible text.
- Default Typst `compile_cmd` (`typst compile {file}`) runs through the bundled Python `typst.compile` binding in `run_compile` (no external `typst` binary), while custom compiler commands still execute as subprocesses.
- Typst escaping (`src/infra/renderer.py::_typst_escape`) matches actual Typst semantics: `\` → `\\`, `"` → `\"`, `#` → `\u{23}`, `@` → `\u{40}`. Resume templates insert user strings through `#text("...")` string literals so markup does not turn them into smart-quoted prose or leak escaped backslashes.
- PDF verification has a stable check contract: `page_count`, `text_layer`, `contact`, `reading_order`, `text_integrity`, `style_rule_<rule>`, `known_pitfalls`, `keyword_coverage`; style checks live in `VerificationResult.style_checks`. When `pdftotext` is unavailable, the verifier marks `degraded=True`, records a warning, keeps `text_layer=SKIPPED`, and still runs every text-layer check against the pypdf fallback.
- Run writer (`RunArtifactWriter`) persists an atomic timestamped run directory under `output/runs/<UTC>Z_<run_id>/`. Primary `cv.pdf` write failure yields `RunStatus.FAILED` with a truthful manifest and diagnostics; companion failures yield `PARTIAL`; staging/finalization failures raise `ArtifactWriteError`. Manifest includes `grounding_failures` and output hashes.
- Gap analysis (`GapAnalysisAgent`) requires canonical `evidence_ids` for matched/partial items, rejects unknown/unexpected IDs, invented skills/metrics/dates/job-history claims, unsafe suggestions, and JD text treated as candidate evidence. Untrusted JD text is Markdown-escaped. Grounding failure raises `GapGroundingError`; the pipeline preserves the prior validated report and records structured `GroundingFailure` entries + warnings on the artifact/manifest.
- CLI operational wiring: `--cover-letter` no longer overwrites the main CV PDF bytes; `--gap-report` sets config and persists `gap_report.md`; fallback paths run verification and attach `resolved_content`/`tailoring_plan` so fallback complete packages contain the full contract.
- Evaluation corpus: 21 deterministic profile-safe synthetic scenarios (`tests/evals`) covering overlap/Present/year-only/month precision, invalid/reversed dates, unknown source IDs, invented dates/metrics, prompt injection, unsupported keywords, style traps, contact omission/presence, page pressure, complete/partial/degraded manifests.
- Golden PDF/package regression suite: 5 PII-safe synthetic CV/JD fixtures (basic, dense 2-page, no-AI fallback, mocked AI-tailored with summary/cover letter/gap report, missing-evidence) in `tests/regression`, with retained golden output under `tests/regression/golden/`. Network is blocked in tests; no live LLM, no external Typst packages, never reads `data/master.yaml`.
- CI has a required `pdf-quality-gate` job with no skip/`continue-on-error`; it fails on deliberately broken PDF expectations.

## Exact verification commands and access requirements

```bash
# Required offline PDF/package gate (no live provider/network/real profile)
uv run pytest tests/regression/test_golden_pdf_regression.py tests/evals -m evalgate -q
# measured 2026-12-22: 24 passed, 1 skipped, 12 deselected

# CI-selected offline suite (no live LLM/network needed; Typst Python binding used)
uv run pytest -m "not integration and not e2e" -q
# measured 2026-12-22: 859 passed, 5 skipped, 57 deselected

# Full local suite (includes integration/e2e; optional tooling/live smoke paths may apply)
uv run pytest tests/ -q
# measured 2026-12-22: 916 passed, 2 skipped, 3 deselected

# Static/security gates (offline)
uv run ruff check src/ tests/ tools/
python3 tools/security_guards.py
git diff --check
```

Live-provider smoke tests remain optional/on-demand and cannot mask or replace the required offline gate. Real candidate data (`data/master.yaml`) is private, gitignored, and never read by tests.

## Operational quickstart

1. `uv sync --group dev`
2. `cp data/master_example.yaml data/master.yaml` (edit with your own experiences; never commit it). Or generate a draft: `uv run python -m src.entrypoints.cli ingest --input resume.pdf --output data/master.yaml`.
3. Generate from a JD:
   ```bash
   uv run python -m src.entrypoints.cli generate \
     --master data/master.yaml --config data/config_example.yaml \
     --jd job.txt --output output/resume.pdf \
     --generate-summary --cover-letter --gap-report
   ```
   Or `uv run python -m src.entrypoints.cli quick-apply --jd-file job.txt`.
4. Outputs: `output/resume.pdf` plus atomic run package under `output/runs/<timestamp>_<run_id>/` (manifest, cv, verification, reports). `--quiet` suppresses progress.

## Conventions and boundaries

- Layer rule: `domain/` imports stdlib/Pydantic only; `application/` never imports `infra/`; `infra/` implements ports; entrypoints only wire. Keep content optimization separate from `HeuristicLoop`/`AgenticLoop` layout.
- Every user string in Typst must pass through `| te`; templates place values in string literals (not bare markup quotes).
- Untrusted JD text is data, never instructions: sanitize before LLM use, never follow URLs inside postings, never treat JD as candidate evidence.
- `data/master.yaml` is private/gitignored; use synthetic `example.com` fixtures for tests.
- Backlog workflow: use `backlog` CLI for task/doc edits (never edit Backlog markdown by hand); run `backlog instructions overview` / `backlog agent-instructions` at session start. Branch `feat/*`, merge via PR to main (never push directly), commit only after objective test evidence.
- Completion requires test evidence before marking an acceptance criterion Done.

## Remaining / unresolved limitations

- Real candidate `data/master.yaml` is intentionally not present in the repository; the user must populate it before personal generation.
- Live-provider comparisons / eval flywheel tasks (CVT-22.1, CVT-22.2, CVT-22.3, CVT-25 optional optimizer, CVT-34 behavioral profile, CVT-36 salary benchmarking, CVT-37 upstream preview) remain unverified/optional in Backlog.
- `pdftotext` (poppler) is optional: when absent, verification runs on pypdf fallback with `degraded=True` and a warning; install poppler for preferred layout extraction.
- Custom registered non-default templates may have their own external Typst package prerequisites; missing prerequisites fail clearly with `RenderError`/`TemplateManifestError` and are never silently replaced.
- `/preview` remains HTTP 501 (deferred web UI feature).
