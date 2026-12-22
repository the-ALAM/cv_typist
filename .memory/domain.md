---
name: domain
description: Domain-specific rules, failure patterns, and invariants for CV tailoring
metadata:
  type: project
  updated: 2026-12-23
  commit: fc58e1e
---

# Domain

## The Talos Config → `TailoredConfig`

The user's configuration file (`data/config_example.yaml`, copied/edited locally) maps to `TailoredConfig` (Pydantic model in `domain/models.py`). Key fields:

- `max_pages` — target page count (drives HeuristicLoop termination)
- `agentic_loop` — enables LLM-guided layout instead of deterministic
- `enhance_bullets`, `generate_summary`, etc. — Phase 5 agent feature flags
- `min_font_size_pt` — floor for font binary search in Step B

## The Master Experience → `MasterExperience`

The user's career data (`data/master.yaml`) maps to `MasterExperience` (Pydantic model). Contains:

- `experiences` — list of `ExperienceItem` with `id`, `company`, `role`, `bullets`, etc.
- `skills`, `projects`, `education` — optional sections
- Validation: all experience `id` fields must be unique (enforced by `@model_validator`)

## The Job Description → `ParsedJD`

Structured extraction from raw job description text. Fields:

- `title`, `company` — basic metadata
- `requirements` — list of `SkillRequirement` (name, level, is_required)
- `summary` — one-paragraph JD overview

## ResolvedContent Boundary Rules

`ResolvedContent` is the typed boundary between AI and layout:

| Goes IN | Stays OUT |
|---------|-----------|
| Selected experiences with match scores | Raw LLM output |
| Grounding-verified entities | Hallucinated entities |
| Rephrased bullets (optional) | Original unselected experiences |
| Section order decisions | Anything unreviewed by GroundingGuard |

**Never** bypass ResolvedContent to inject AI data directly into the renderer.

## Page Fitting Rules

The HeuristicLoop adjusts layout in a fixed order:

1. **Step A (Spacing)** — reduce margins + gutters; stall detection after 3 iterations with <0.5% improvement → fast-forward to B
2. **Step B (Font)** — binary search font from current size to `min_font_size_pt`; if monotonicity violated (page count goes up when font goes down), fall back to linear descent from original size
3. **Step C (Section Pruning)** — remove sections in order: skills → projects → education
4. **Step C-item (Experience Pruning)** — remove lowest-scored experiences; score formula: `alpha * llm_match_score + (1-alpha) * priority` (alpha configurable)
5. **Step D** — emit oversized warning, return artifact as-is

## Script Escaping in Typst Templates

Every user-supplied string in `templates/resume.typ.j2` must use the `| te` filter:

```typst
#text("{{ user.name | te }}")
```

Typst escaping must match **string-literal** semantics (not LaTeX/markup guesses):
- `\` → `\\`
- `"` → `\"`
- `#` → `\u{23}`
- `@` → `\u{40}`

Inside Typst string literals, `#` and `@` are already literal; `\#`/`\@` are
invalid escapes and render literal backslashes. Insert user strings via
`#text("...")` / function parameters rather than bare markup quotes (`"{{ x | te }}"`
in markup becomes smart-quoted prose). Skipping `te` risks compilation errors,
silent text corruption (curly quotes, backslashes), or markup injection.

## Reliability Contracts (CVT-43–51)

- **Default template**: `templates/resume.typ.j2` is self-contained (no `@preview`
  import/network fetch); compile succeeds with empty Typst package/cache dirs.
  It matches the reference CV layout (New Computer Modern 12pt, 30pt margins,
  blue contact icons, small-caps rule headings, `–` bullets, inline skills,
  summary-first order, 2-page config) and uses `**bold**` inline markup safely
  through the `rich()` helper. Default verifier headings are `Summary`, `Skills`,
  `Work Experience`, `Projects`, `Education`.
- **Verifier check contract**: stable names `page_count`, `text_layer`, `contact`,
  `reading_order`, `text_integrity`, `style_rule_<rule>`, `known_pitfalls`,
  `keyword_coverage`; style checks are in `VerificationResult.style_checks`.
  `extract_text` prefers `pdftotext` and falls back to pypdf. Without `pdftotext`,
  mark `degraded=True`, add warning, keep `text_layer=SKIPPED`, and still run all
  other checks against the pypdf text (never skip contact/reading-order/integrity).
- **Run packages**: `RunArtifactWriter` writes atomically under
  `output/runs/<UTC>_<run_id>/`. Primary `cv.pdf` failure → `RunStatus.FAILED`
  manifest with truthful outputs/errors + diagnostics; companion failure →
  `PARTIAL`; staging/finalization errors raise `ArtifactWriteError`. Manifest
  includes `grounding_failures` and output hashes; report `gap_report.md` shows
  `(evidence_ids: ...)`.
- **Grounded gap analysis**: matched/partial `GapItem`s require non-empty canonical
  `evidence_ids` from `master.experiences`; reject unknown/unexpected IDs on
  unmatched items, invented skills/metrics/dates/job-history claims, unsafe
  suggestions, and JD text treated as candidate evidence. Untrusted JD text is
  Markdown-escaped. `GapGroundingError` makes the pipeline preserve any prior
  validated report and record structured `GroundingFailure`s + warnings.
- **CLI wiring**: `--cover-letter` renders a separate `cover_letter_pdf_bytes` and
  never overwrites the main CV PDF; `--gap-report` sets config + persists
  `gap_report.md`; fallback paths run verification and attach
  `resolved_content`/`tailoring_plan` for full packages.
- **Offline gates**: 29 deterministic eval scenarios (`src/evals`), 5 golden
  PDF/package fixtures (`tests/regression`), and a required CI `pdf-quality-gate`
  job running `tests/regression/test_golden_pdf_regression.py tests/evals -m evalgate`.

## Fact-Flow Invariant (anti-hallucination core)

All candidate facts flow ONE direction: `data/master.yaml` → generated documents. The LLM selects, orders, and rephrases — it has no path to ADD experience. Enforcement: GroundingGuard (generated docs vs master; invented metrics/dates/entities hard-fail), optimizer defender (rejects unsupported claims / keyword stuffing / false specificity), [UNTRUSTED-INPUT] (JD text is data, never instructions — postings cannot inject requirements), style verifier (unsourced employer superlatives blocked). Cross-document consistency is by construction: CV, cover letter, and gap report all render from the same derived timeline facts; reviewer + verifier cross-check against master, so a cover letter contradicting CV dates hard-fails. The only automated write path into master.yaml is a user-confirmed `feedback correct` (provenance: `user_confirmed` + audit linkage). LLM extraction during `ingest` CAN misread — always review master after ingest before first generate.

## Cold-Start Workflow (user-facing, documented in docs/usage-workflows.md)

1. `ingest --input cv.pdf --output data/master.yaml` (PDF or txt)
2. Review/fix: `profile-edit --validate` / `profile-edit --command "..."`
3. `cp data/config_example.yaml data/config.yaml` (config rarely needs edits)
4. Generate with `--jd data/jd.txt`; iterate via `--review --optimize` + run archives in `output/runs/` (`tailoring_plan.json` shows selection rationale)
5. JD input: plain text file or Telegram paste. Screenshots NOT supported (OCR pre-pass = known ~half-day add, not built). Never fetch URLs found inside postings.

## Evaluation Flywheel + Optimizer Contracts (CVT-22 family, CVT-25)

- 29 deterministic synthetic scenarios (`example.com` only) gate timeline, dates, grounding, style, PDF/ATS/contact/keywords, templates, and artifact manifests. The runner never opens the real `data/master.yaml` (path guard). Required CI gate runs `tests/regression` golden suite + `tests/evals -m evalgate`.
- Feedback is append-only JSONL (`output/feedback/`, gitignored). Candidate corrections require preview → explicit confirmation and write `data/master.yaml` only through `MasterProfileService` with `user_confirmed` provenance. System-quality events are a separate type that structurally cannot carry candidate corrections.
- Learning clusters ≥2 failures → immutable proposal → shadow eval (isolated output, never production files) → human-approved promotion token with hard gates + W/L/T gain + protected-scenario tolerance + distinct generator/judge. Promotion intents are durable; interrupted promotion detected; rollback is idempotent. Active skill versions are recorded in every run manifest (`skill_versions`).
- Optimizer (`--optimize`) runs only after standard draft+review and is optional. Critic/defender/reviser: defender model forbids edit fields; only unique-match cited patches apply; every candidate must pass grounding + style + PDF gates; best verified draft is kept (not last). Failure/timeout preserves baseline draft + degradation. Defaults 2 iterations/120s, bounded 1–5 / 10–600s.
- Live LM Studio comparison/judge is opt-in (`lmstudio_live` marker): blinded randomized sides, model identity hidden, every rubric verdict cites artifact evidence, `assert_distinct_judge` blocks same-model generator+judge for promotion. Live run deferred on host memory; contract/mocked tests pass.
- Default compile commands use bundled Python `typst` binding (no external binary); custom compile commands subprocess. CI's required offline gate installs only Python deps and must fail on broken PDF output (no `continue-on-error`, no secrets/private profile).

## Layer Import Rules

- `application/loop.py` MUST NOT import from `infra/` (enforced by `tests/application/` import tests)
- `domain/` MUST NOT import from `src.*` at all (pure layer)
- `application/ports.py` defines protocol abstractions — the only `application/` types that `infra/` may depend on
- `src/evals/` sits beside the four layers: it imports domain/application/infra like `entrypoints/` does. The one back-edge — `infra/run_artifacts.py` → `evals.promotion` (for `skill_versions` in manifests) — is a LAZY call-time import to avoid the module cycle (`evals.runner` → `infra.run_artifacts`). It degrades to `{}` on any failure; generation must never break on eval bookkeeping.

## Exception Hierarchy

All custom exceptions inherit from `ACTEError` (`domain/exceptions.py`):

```
ACTEError
├── ConfigError          — invalid YAML/config
├── RenderError          — Typst compilation failure
├── LoopError            — loop exceeded iterations
├── SelectionError       — AI selection failed
├── GroundingError       — hallucination detected
├── CacheError           — cache read/write failure
├── GapGroundingError    — gap-analysis grounding failure (carries `.failures`)
└── AgentError           — Phase 5 agent failure
     ├── IngestionError
     ├── JDParseError
     ├── SummaryError
     ├── GapAnalysisError
     └── CoverLetterError
```

## Failure Patterns

| Pattern | Symptom | Fix |
|---------|---------|-----|
| Missing `\| te` filter | Typst compilation error on `"` or `#` in user text | Add filter to template |
| Layer violation | ImportError in tests | Move import to `infra/` or use lazy import |
| State mutation | `GenerationState` modified in place | Use `apply_action()` to get new instance |
| Cache serving stale content | AI changes not reflected in PDF | Check `allow_rephrasing` in cache key |
| Loop never converges | Page count oscillates | Check monotonicity guard in Step B |
| Advisor failure loop | AgenticLoop burns LLM calls | Verify deterministic fallback kicks in |
| Ingested master has wrong dates | Generated docs contain misread facts | `profile-edit --command "fix dates at X"` — always review after ingest |
| Optimizer returns degraded | Standard draft preserved + degradation recorded | Intentional; check optimizer summary in run folder |

## See Also

- [architecture.md](architecture.md) — how domain rules map to layers
- [glossary.md](glossary.md) — terminology reference
