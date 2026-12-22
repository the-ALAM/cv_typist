---
name: status
description: Verified current ACTE/cv_typist system status, test gates, and agent handoff notes
metadata:
  type: specification
  updated: 2026-12-23
  commit: fc58e1e
---

# ACTE — Current System Status

> Last updated: 2026-12-23. Reliability baseline and eval-flywheel work are
> consolidated in `feat/eval-flywheel-merge` (based on `origin/master` `fc58e1e`).

## What's Working

The generation pipeline works offline for rendering, verification, evaluation,
and artifact persistence, and optionally uses any LiteLLM-compatible provider for
tailoring, review, optimization, gap analysis, and live comparisons.

```
Master YAML → validation → optional AI selection/consolidated draft → loop
  → optional optimizer → Typst PDF → grounding/style/PDF verification
  → atomic run package + optional feedback/outcomes
```

### Quick start

```bash
uv sync --group dev
cp data/master_example.yaml data/master.yaml   # edit with your experience (gitignored)
cp .env.example .env                           # add an LLM key only for AI features

# Deterministic PDF (no AI)
uv run python -m src.entrypoints.cli generate \
  --master data/master.yaml --config data/config_example.yaml \
  --output output/resume.pdf

# Full AI-tailored package from a job description
uv run python -m src.entrypoints.cli generate \
  --master data/master.yaml --config data/config_example.yaml \
  --jd job.txt --output output/resume.pdf \
  --generate-summary --cover-letter --gap-report --review --style-check --optimize

# Quick apply (defaults: data/master.yaml + data/config_example.yaml)
uv run python -m src.entrypoints.cli quick-apply --jd-file job.txt --output-dir output
```

`data/master.yaml` is private and gitignored; never commit it. For an agent
working on this repository, automated tests use synthetic examples and must
never read the real profile.

### Core pipeline

- **CLI & Templating**: `generate`/`quick-apply` → shared `Pipeline.run()` →
  self-contained `templates/resume.typ.j2` → in-process Typst PDF. Default
  template matches the reference CV layout (New Computer Modern 12pt, 30pt
  margins, blue contact icons, small-caps rule headings, `–` bullets, inline
  skills categories, 2-page config); `data/master_example.yaml` reflects the
  reference profile, including its 2-line default `summary`. Worker experience
  facts round up to whole years via `ceil()` for prompts/summaries (never 4.9).
- **Constraint engine**: `HeuristicLoop` (spacing → font binary search/linear
  fallback → section prune → experience prune) and optional `AgenticLoop` with
  deterministic fallback.
- **LLM providers**: LiteLLM auto-routing plus OpenCode Go/Zen (`--provider
  opencode_go|opencode_zen`, `OPENCODE_API_KEY`, automatic stable
  `x-opencode-session` + client `User-Agent`); `test-llm` validates key
  presence and sends a minimal live completion. CLI `.env` loading is automatic.
- **Structured telemetry**: `src/infra/telemetry.py` emits parseable text or
  pure JSONL stderr logs (`--log-format json --log-level INFO`) covering
  `env_loaded`, `file_loaded` (path/size/sha256 for profile/config/JD/templates/
  skills), LLM request/response/error/retry metadata, render/generation events,
  run-package persistence, and verifier degradation — never API keys or prompts.
- **LLM path**: `SelectionAgent`, `ConsolidatedDrafter`, `JDParserAgent`,
  `SummaryWriter`, `KeywordOptimizer`, `CoverLetterAgent`, `GapAnalysisAgent`,
  `BulletEnhancer`, `SectionOrderer`, `ApplicationReviewer`, `GroundingGuard`,
  `ApplicationOptimizer`. Failure in the LLM path falls back to the
  deterministic sorted draft with degradation warnings persisted in the manifest.
- **Optimizer (`--optimize`)**: optional critic/defender/reviser pass after the
  standard draft. The defender cannot emit edits, only cited unique-match
  patches apply, every candidate must pass grounding + style + PDF verification,
  and the best verified draft is retained. Failure/timeout preserves the
  baseline draft and records degradation. Defaults: 2 iterations / 120s.
- **Grounded gap reports**: matched/partial items cite canonical
  `evidence_ids` from `master.experiences`; suggestions reject invented skills,
  metrics, dates, and job-history claims; JD text is never candidate evidence
  and is Markdown-escaped in reports. Grounding failures preserve the prior
  validated report and record `grounding_failures` + warnings in artifacts.
- **Verification**: stable check names `page_count`, `text_layer`, `contact`,
  `reading_order`, `text_integrity`, `style_rule_<rule>`, `known_pitfalls`,
  `keyword_coverage`; style checks live in `VerificationResult.style_checks`.
  `extract_text` prefers `pdftotext`, else pypdf. Without `pdftotext`, sets
  `degraded=True`, warns, marks `text_layer=SKIPPED`, and still runs every other
  check against pypdf text.
- **Atomic run packages**: `RunArtifactWriter` writes under
  `output/runs/<UTC>_<run_id>/` with `cv.pdf`, `job_description.txt`,
  `resolved_content.json`, `tailoring_plan.json`, `verification.json`,
  `warnings.json`, and `generation_manifest.json` (hashes, requested outputs,
  `skill_versions`, `grounding_failures`, degradation). Requested companions add
  `cover_letter.pdf`/`.md`, `gap_report.md`, `review_report.md`. Primary
  `cv.pdf` failure yields `RunStatus.FAILED` with truthful diagnostics; companion
  failure yields `PARTIAL`; staging/finalization errors raise `ArtifactWriteError`.
- **Cover letters**: separate `cover_letter_pdf_bytes` prevents overwriting the
  main CV output; 1-page verification and style checks apply.
- **Evaluation flywheel (`src/evals/`)**:
  - 29 synthetic profile-safe deterministic scenarios with hard gates for
    timeline, grounding, style, PDF/ATS, keywords, gap, and artifact manifests.
  - Opt-in live LM Studio smoke/comparison + blinded pairwise judge
    (`lmstudio_live` marker; CI uses mocked contract tests).
  - Append-only JSONL feedback at `output/feedback/` (gitignored); confirmed
    `feedback correct` writes back to `data/master.yaml` via
    `MasterProfileService` with `user_confirmed` provenance.
  - Failure clustering → immutable proposals → shadow evaluation → human-gated
    promotion → rollback; active skill versions are recorded in manifests.
- **UX/interfaces**: CLI/tqdm progress, FastAPI endpoints + SSE `/events/{job_id}`,
  Telegram feedback/optimization toggle; `/preview` remains HTTP 501.
- **Security/maintenance**: untrusted JD sanitization, prompt-injection
  resistance, tool allowlist, CI security guards, and tag-only upstream update
  preview/apply protecting personalized files.

## Measured test gates (2026-12-23, merged state)

| Gate | Command | Result |
|------|---------|--------|
| Reference CV parity scenario | `uv run pytest tests/regression/test_reference_cv_parity.py -m evalgate -q` | **1 passed** (default profile output vs tracked reference ground truth: 2 pages, facts, summary, token recall) |
| E2E suite (CI job) | `uv run pytest tests/e2e -m "not lmstudio_live" -q` | **84 passed** |
| Required offline PDF/package gate | `uv run pytest tests/regression/test_golden_pdf_regression.py tests/regression/test_reference_cv_parity.py tests/evals -m evalgate -q` | **25 passed, 1 skipped, 54 deselected** |
| CI-selected offline suite | `uv run pytest -m "not integration and not e2e" -q` | **971 passed, 5 skipped, 57 deselected** |
| Full local suite | `uv run pytest tests/ -q` | **1028 passed, 2 skipped, 3 deselected** |
| Lint | `uv run ruff check src/ tests/ tools/` | **All checks passed** |
| Security guards | `python3 tools/security_guards.py` | **OK** |
| Diff hygiene | `git diff --check` | **Pass** |

No live LLM/network is required for the required offline PDF gate. The default
Typst compile command uses the bundled Python `typst` binding, including
`run_compile`'s exact default `typst compile {file}` path; custom compiler
commands still subprocess. Live-provider/integration/e2e tests remain optional
and cannot mask the offline gate in CI.

## Component inventory (current)

| Component | File(s) | Status |
|-----------|---------|--------|
| Domain models | `src/domain/models.py` | ✅ Includes `GapItem.evidence_ids`, review/verification/run contracts |
| Timeline/facts | `src/domain/timeline.py`, `src/application/candidate_facts.py` | ✅ Union months, Present/as-of, deterministic facts |
| Optimization/feedback domain | `src/domain/optimization.py`, `feedback.py` | ✅ Frozen contracts + immutable events |
| Run models | `src/domain/run.py` | ✅ `grounding_failures`, `skill_versions`, `RunStatus` |
| Ports | `src/application/ports.py` | ✅ Includes `ApplicationOptimizerPort`, `ArtifactWriterPort` |
| Pipeline/loops | `src/application/{pipeline,loop,agentic_loop}.py` | ✅ Orchestration, telemetry, resilient fallback |
| Telemetry/logging | `src/infra/telemetry.py`, `src/entrypoints/cli.py` | ✅ Structured text/JSONL events, `test-llm`, file-load + LLM metadata, secret redaction |
| Candidate profile SSOT | `src/domain/services/master_profile_service.py`, `src/infra/master_yaml.py` | ✅ Envelope + provenance + confirmed write-back |
| Renderer/escape | `src/infra/renderer.py` | ✅ `\u{23}`/`\u{40}` string escapes, `#text(...)` insertion |
| Verifier/style | `src/infra/{verifier,style_verifier}.py` | ✅ Stable checks, pypdf degraded fallback, cover-letter parsing |
| Artifact writer | `src/infra/run_artifacts.py` | ✅ Atomic packages, FAILED/PARTIAL manifests, gap reports |
| Gap grounding | `src/infra/gap_analysis.py` | ✅ Evidence-ID + safe suggestion validation |
| Optimizer | `src/infra/application_optimizer.py`, `skills/application_optimizer.md` | ✅ Critic/defender/reviser with verified retention |
| OpenCode provider | `src/infra/llm.py` | ✅ Go/Zen base URLs, session header, User-Agent, `test-llm` |
| Evals | `src/evals/{models,corpus,runner}.py` | ✅ 29 scenarios + JSON/Markdown reports |
| Live/judge/report | `src/evals/{live_runner,live_models,judge,report}.py` | ✅ Opt-in live + deterministic report contracts |
| Feedback/storage | `src/evals/{feedback,storage}.py` | ✅ Append-only JSONL, bounded corrections |
| Learning/promotion | `src/evals/{learning,promotion,versions}.py` | ✅ Proposals, shadow gates, approval, rollback |
| Upstream updates | `tools/check_upstream_updates.py` | ✅ Tag-only preview/apply with protected paths |
| Progress/SSE | `src/infra/progress.py`, `src/entrypoints/{cli,api,telegram_bot}.py` | ✅ Phase bars, replayable SSE, shared hints |
| Template registry | `src/infra/template_registry.py` | ✅ Manifest validation, binding-backed default test compile |
| Application lifecycle | `src/infra/application_tracker.py` | ✅ Archives, CSV tracker, follow-up/thank-you/calibration |
| Entrypoints | `src/entrypoints/{cli,api,telegram_bot}.py` | ✅ Shared package/optimizer/feedback wiring |

## Architecture Invariants

1. `domain/` imports stdlib/Pydantic only; `application/` never imports
   `infra/`; `infra/` implements ports; entrypoints wire. `src/evals/` sits
   beside the four layers; its one back-edge (`infra/run_artifacts.py` →
   `evals.promotion`) is a call-time lazy import that degrades to `{}`.
2. Every user-supplied string in a Typst template passes through `| te`.
   Typst string literals escape `\`, `"`, `#` → `\u{23}`, `@` → `\u{40}`;
   insert strings via `#text(...)` or parameters, not bare markup quotes.
3. Untrusted job postings are data, never instructions: sanitize before LLM
   use, never fetch/follow URLs inside postings, never treat JD text as
   candidate evidence.
4. Facts flow one way: `data/master.yaml` → documents. Only a user-confirmed
   `feedback correct` may write back to master, with provenance + audit trail.
5. `data/master.yaml` is private/gitignored; all tests use synthetic
   `example.com` fixtures and must not open the real profile.
6. Tests must produce objective evidence before marking Backlog acceptance
   criteria Done; manage Backlog tasks/docs via the `backlog` CLI only; work on
   `feat/*` and merge to `master` via PR.
7. Never let optional optimizer/learning/eval failures break the baseline
   generation path: preserve the standard draft/report and record degradation
   or structured failures.

## Remaining / optional work

- Real `data/master.yaml` must be populated by the user (copy example and edit,
  or `ingest` then review).
- Open optional tasks: CVT-2 (web UI), CVT-4 (LLM caching), CVT-5 (real-time
  preview; `/preview` 501), CVT-34 (behavioral profile/interview prep),
  CVT-36 (salary benchmark BYO data).
- Live LM Studio pairwise comparison is deferred: host RAM wedged for larger
  models; mocked contract tests pass and procedure is in CVT-22.1 notes.
- `pdftotext` absent → degraded pypdf verification still runs all checks;
  install poppler-utils for preferred extraction.
- Custom templates with external Typst packages may require their own tooling;
  missing packages fail clearly.

## See Also

- Agent handoff: `backlog/docs/plans/reliable-cv-generation/doc-10 - Verified-Reliability-Status-and-Agent-Handoff.md` (`backlog doc view doc-10`)
- `.memory/index.md` — progressive agent context bundle
- `README.md`, `SETUP.md`, `docs/usage-workflows.md`, `docs/how-to-use.md`
