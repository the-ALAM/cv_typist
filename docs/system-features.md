---
metadata:
  updated: 2026-12-23
  commit: fc58e1e
---

# System Features Inventory

Complete inventory of all features in CV Typist (ACTE), organized by category.

---

## Core Pipeline

| Feature | Component | Description |
|---------|-----------|-------------|
| **YAML Profile → PDF** | `infra/loader.py` → `infra/renderer.py` | Load master YAML, validate with Pydantic, render via Jinja2 + Typst |
| **Heuristic Loop** | `application/loop.py` | Deterministic A→B→C→D page fitting: spacing → font → prune sections → prune experiences |
| **Agentic Loop** | `application/agentic_loop.py` | LLM-guided layout: LoopAdvisor suggests adjustments per iteration (max 15) |
| **Reference CV Template** | `templates/resume.typ.j2`, `tests/regression/test_reference_cv_parity.py` | LaTeX-style 2-page layout matching reference: New Computer Modern 12pt, 30pt margins, blue contact icons, small-caps rule headings, `–` bullets, inline skill categories; tracked ground-truth parity scenario |
| **Structured Telemetry** | `src/infra/telemetry.py` | Text or pure JSONL stderr logging of file loads (with sha256), LLM request/response/errors, render/run persistence, and degraded verification; no secrets/prompts |
| **OpenCode Go/Zen** | `src/infra/llm.py` | `OPENCODE_API_KEY` routing via `opencode_go`/`opencode_zen`, automatic `x-opencode-session` + client `User-Agent`; `test-llm` connectivity check |
| **ResolvedContent Boundary** | `domain/models.py` | Hard AI↔Layout boundary — `ResolvedContent` contains all AI decisions |

---

## AI Agents (Skills as Markdown)

| Agent | File | Skill | Purpose |
|-------|------|-------|---------|
| **IngestionAgent** | `infra/ingestion.py` | `ingestion.md` | Parse PDF/text → MasterExperience YAML |
| **JDParserAgent** | `infra/jd_parser.py` | `jd_parser.md` | Parse raw JD → structured `ParsedJD` (skills, language, contact) |
| **SelectionAgent** | `infra/selection.py` | `selection.md` | Score experiences against JD (match_score + priority) |
| **GroundingGuard** | `infra/grounding.py` | `grounding.md` | Hallucination detection — verify LLM claims against profile |
| **SummaryWriter** | `infra/summary_writer.py` | `summary_writer.md` | Tailored summary capped at 2 rendered lines / 170 chars; master summary default; whole-year ceil experience |
| **KeywordOptimizer** | `infra/keyword_optimizer.py` | `keyword_optimizer.md` | ATS keyword audit + injection |
| **TemplateSelector** | `infra/template_selector.py` | `template_selector.md` | Auto-select template by JD signals (registry-driven) |
| **CoverLetterAgent** | `infra/cover_letter.py` | `cover_letter.md` | Generate structured cover letter (JSON → Typst) |
| **GapAnalysisAgent** | `infra/gap_analysis.py` | `gap_analysis.md` | Identify requirement gaps with bridge suggestions |
| **BulletEnhancer** | `infra/bullet_enhancer.py` | `bullet_enhancer.md` | Rewrite bullets for impact (STAR format) |
| **SectionOrderer** | `infra/section_orderer.py` | `section_orderer.md` | Optimize section order by role type |

---

## ai-job-search Integration

### Phase 1: PDF Verification + ATS (CVT-26)
| Feature | Component | Description |
|---------|-----------|-------------|
| **PDF Page Count Verification** | `infra/verifier.py` | Ensures PDF matches `TailoredConfig.max_pages` |
| **ATS Text-Layer Extraction** | `infra/verifier.py` | `pdftotext -layout` extraction (poppler), pypdf fallback |
| **Contact Details Check** | `infra/verifier.py` | Email/phone as literal text (not icons-only) |
| **Reading Order Validation** | `infra/verifier.py` | Section headings in visual order, no interleaving |
| **Glyph Integrity Check** | `infra/verifier.py` | No `(cid:NNN)` or replacement chars |
| **Keyword Coverage** | `infra/verifier.py` | JD keywords: covered / synonym-only / missing(have) / missing(gap) |
| **Degraded Mode** | `infra/verifier.py` | `pdftotext` missing → `degraded=True` warning, `text_layer` skipped, all other checks still run on pypdf-extracted text |
| **`--verify-only` CLI** | `entrypoints/cli.py` | Verify existing PDF without regeneration |

### Phase 2: Drafter-Reviewer (CVT-27)
| Feature | Component | Description |
|---------|-----------|-------------|
| **ApplicationReviewer** | `infra/application_reviewer.py` | Fresh-context LLM review of CV + cover letter |
| **Part A: Structured Edits** | `domain/review.py` | JSON edits: `file`, `old_string`, `new_string`, `reason` |
| **Part B: Narrative Suggestions** | `domain/review.py` | Missed keywords, company angles, action reframing, tone/style |
| **Grounding Audit** | `infra/application_reviewer.py` | 2-source check: data/master.yaml + approved archives (never CLAUDE.md or generated markdown) |
| **Company Research Mandate** | `skills/application_reviewer.md` | Official site only, never posting URLs |
| **ReviewerPort Protocol** | `application/ports.py` | DI for testability |

### Phase 3: Job Evaluation + Eligibility (CVT-28)
| Feature | Component | Description |
|---------|-----------|-------------|
| **Eligibility Gate** | `infra/job_evaluator.py` | Citizenship/PR, security clearance, visa class, silent=unverified |
| **5-Dimension Scoring** | `infra/job_evaluator.py` | Tech 30%, Exp 25%, Behav 15%, Career 30%, Location pass/fail |
| **Behavioral Fit** | `infra/job_evaluator.py` | Scored against `02-behavioral-profile.md` |
| **Career Alignment** | `infra/job_evaluator.py` | Goals, energizing/draining tasks, life constraints |
| **Salary Benchmark** | `infra/salary_lookup.py` | Optional BYO JSON data (union stats, Glassdoor) |
| **Verdict Thresholds** | `domain/evaluation.py` | Strong≥75, Good≥60, Moderate≥45, Weak≥30, Poor<30 |
| **Pre-Apply Call Guidance** | `skills/job_evaluation.md` | When to call, good questions, rules |
| **`--evaluate` CLI** | `entrypoints/cli.py` | Exit 1 on eligibility FAIL |

### Phase 4: Profile Consolidation (CVT-29)
| Feature | Component | Description |
|---------|-----------|-------------|
| **Single SSOT** | `data/master.yaml` (gitignored, PII) | YAML envelope with metadata + provenance + MasterExperience |
| **Envelope Model** | `domain/models.py` | `MasterEnvelope` wraps MasterExperience with provenance map |
| **Envelope Load/Save** | `infra/master_yaml.py` | Atomic writes (tmp + rename), bare-YAML legacy compat |
| **Write-Back Rule** | `CLAUDE.md` | User confirms fact → update `data/master.yaml` only |
| **Provenance Tags** | `data/master.yaml` | `user_confirmed`, `document_ingest`, `imported` per fact path |
| **`profile-edit` CLI** | `entrypoints/cli.py` | Interactive, `--validate`, `--command`; YAML-envelope backed |
| **`profile-view` CLI** | `entrypoints/cli.py` | Generated read-only Markdown from YAML envelope |
| **Legacy Fallback** | `infra/loader.py` | `.md` files load with deprecation warning; bare YAML wraps with imported provenance |
| **Legacy YAML Support** | `infra/loader.py` | Accepts deprecated `.md` + legacy `.yaml`/`.json` |

### Phase 5: Writing Style Guardrails (CVT-30)
| Feature | Component | Description |
|---------|-----------|-------------|
| **No Em-Dashes** | `infra/style_verifier.py` | Forbids `—` (en-dash `–` allowed in date ranges) |
| **Cliché Deny-List** | `infra/style_verifier.py` | "passionate about", "leverage", "hit the ground running", "drive results", "synergies", "team player", "think outside the box", "go the extra mile" |
| **Unverified Company Claims** | `infra/style_verifier.py` | Superlatives require `[source: ...]`/`(source: ...)`/`[verified]`/URL citation |
| **Interview Backtrack Test** | `skills/03-writing-style.md` | Could candidate explain claim without backtracking? |
| **Forward-Looking Framing** | `skills/03-writing-style.md` | Cover letter = tasks you'll solve, not past duties |
| **Cover Letter Structure** | `infra/style_verifier.py` | Opening → body (task-solving) → motivation/why-company → company-specific → closing |
| **Bullet Style** | `infra/style_verifier.py` | Action verb or bold label, specifics (numbers/tools), varied first words |
| **Tone Alignment** | `infra/style_verifier.py` | Against `02-behavioral-profile.md` (Collaborator≠combative, Persuader≠over-hedged) |
| **`--style-check` CLI** | `entrypoints/cli.py` | Hard-fails on violations |

### Phase 6: Template Registry + `/add-template` (CVT-31)
| Feature | Component | Description |
|---------|-----------|-------------|
| **TemplateManifest** | `domain/template.py` | `source_ext`, `compile_cmd`, `fonts_dir`, `style_rules`, `page_limit`, `known_pitfalls`, `section_headings` |
| **TemplateRegistry** | `infra/template_registry.py` | Discovers `templates/*/manifest.toml`, test compile, placeholder redaction |
| **`add-template` CLI** | `entrypoints/cli.py` | Interactive interview → mandatory test compile → registers with `[PLACEHOLDER]` tokens |
| **Active Template** | `domain/template.py` | Overrides compile command in renderer, feeds verification |
| **Typst-Native** | `templates/*/manifest.toml` | `compile_cmd: "typst compile {file}"`, LaTeX compatible |
| **Template Selector** | `skills/template_selector.md` | Registry-driven selection by JD signals (industry, seniority) |

### Phase 7: Application Tracker + `/outcome` (CVT-32)
| Feature | Component | Description |
|---------|-----------|-------------|
| **Application Archives** | `documents/applications/{company}_{role}/` | Immutable: cv.pdf, cover_letter.pdf, job_posting.txt, evaluation.md, outcome.md |
| **CSV Tracker** | `job_search_tracker.csv` | company, role, status, date_applied, fit_score, evaluation_verdict, outcome, follow_up_date, notes |
| **`outcome record`** | `infra/outcome.py` | Archives docs, updates tracker, records status |
| **`outcome followup`** | `infra/outcome.py` | Surfaces apps >10 days quiet, drafts follow-up from archived claims only (max 2x) |
| **`outcome thank-you`** | `infra/outcome.py` | Drafts thank-you after interview/offer |
| **`setup calibration`** | `infra/outcome.py` | Correlates evaluation dimensions with interview rates, suggests rebalanced weights |
| **Security** | `.gitignore` | Archives + tracker gitignored; never synced externally |

### Phase 8: Security Model (CVT-33)
| Feature | Component | Description |
|---------|-----------|-------------|
| **Untrusted Input Rule** | `infra/jd_parser.py` | `sanitize_jd_text()` (strips NUL/control chars, caps 200k), `UNTRUSTED_INPUT_RULE` banner |
| **Tool Allowlist** | `.claude/settings.json` | Exact-bin: `typst`, `pdftotext`, `python salary_lookup.py` |
| **Audit Gate** | `CLAUDE.md` | `[AUDIT-GATE]` — user must read generated code before execution |
| **CI Security Guards** | `tools/security_guards.py` | Scans skills/templates for network calls, writes outside dir, eval/exec, package.json lifecycle scripts |
| **API Sanitization** | `entrypoints/api.py` | All JD endpoints sanitize via `_sanitize_jd` |
| **Telegram Guarded** | `entrypoints/telegram_bot.py` | Single choke point in `process_job_description` |

### Phase 10: Cover Letter Generation (CVT-35)
| Feature | Component | Description |
|---------|-----------|-------------|
| **CoverLetterAgent** | `infra/cover_letter.py` | Structured JSON output (opening, body_paragraphs, motivation, closing) |
| **Typst Template** | `templates/cover_letter/main.typ` | 1-page limit, bullet font = body font |
| **Language Detection** | `infra/jd_parser.py` | `ParsedJD.language` (script + word-corpus detection) |
| **Salutation Localization** | `infra/cover_letter.py` | Named addressee → "Dear [Name]", fallback → localized "Dear Hiring Team" |
| **Sign-Off Localization** | `infra/cover_letter.py` | Per-language (Sincerely / Mit freundlichen Grüßen / よろしくお願いいたします) |
| **Company Claim Placeholders** | `infra/cover_letter.py` | `[Company claim: verify independently]` for unverified facts |
| **`--cover-letter` / `--cover-letter-only`** | `entrypoints/cli.py` | Generates cover_letter.pdf alongside or instead of CV |

---

## Evaluation Flywheel (CVT-22 family)

| Feature | Component | Description |
|---------|-----------|-------------|
| **Scenario Corpus** | `evals/corpus.py`, `evals/models.py` | 29 synthetic profile-safe scenarios (example.com emails enforced at schema level); versioned schema |
| **Deterministic Hard-Gate Runner** | `evals/runner.py` | Offline: timeline, grounding, style, pdf_verification (real Typst render), artifact-manifest gates; never reads `data/master.yaml` (path guard); `evalgate` pytest marker in CI |
| **Live Smoke + Comparison** | `evals/live_runner.py`, `evals/live_models.py` | Opt-in LM Studio runs (`lmstudio_live` marker); telemetry per call (provider, model, prompt sha256, latency, retries); variant = model + optimization_level + config overrides |
| **Blinded Pairwise Judge** | `evals/judge.py` | Randomized sides, model identity hidden from judge prompt, 9 rubric dimensions, every verdict must cite artifact evidence; `assert_distinct_judge` forbids same-model generator+judge for promotion decisions |
| **Comparison Reports** | `evals/report.py` | JSON + Markdown: W/L/T, regressions, latency mean/p95, call counts, tokens/cost, invalid-verdict counts |
| **Feedback Events** | `domain/feedback.py`, `evals/feedback.py` | accepted/rejected/edited/rated/reported_error; linked to run artifact + target path; system-quality events structurally separate (cannot carry corrections) |
| **Append-Only Store** | `evals/storage.py` | JSONL at `output/feedback/` (gitignored), fcntl-locked concurrent appends, integrity-checked reads, no update/delete API |
| **Candidate Corrections** | `evals/feedback.py` + `MasterProfileService` | Preview → explicit confirm → `data/master.yaml` with `user_confirmed` provenance + audit linkage |
| **Failure Clustering** | `evals/learning.py` | 10 categories (date, fact, grounding, selection_order, copy, layout, interface, persistence, provider, timeout); clusters ≥2 occurrences with cited run IDs |
| **Improvement Proposals** | `evals/learning.py` | Immutable, versioned, cite run IDs + affected skill/prompt/config/code target; never auto-apply |
| **Shadow Evaluation** | `evals/promotion.py` | Candidate versions run in isolated output; never touches production prompts/skills/config |
| **Human-Gated Promotion** | `evals/promotion.py`, `evals/versions.py` | Requires hard gates + aggregate W/L/T gain + protected-scenario tolerance + explicit approval token; durable intents, interrupted-promotion detection, idempotent rollback; active versions recorded in every generation manifest (`skill_versions`) |
| **Optimizer Skill** | `skills/application_optimizer.md` | Critic/defender/reviser skill contract, runtime-loaded |

---

## UX / Progress Feedback (CVT-3)

| Feature | Component | Description |
|---------|-----------|-------------|
| **CLI Progress Bars** | `entrypoints/cli.py`, `infra/progress.py` | Phase progress for multi-step AI operations (generate, ingest); honors `--quiet` |
| **SSE Streaming** | `entrypoints/api.py` | `GET /events/{job_id}` — replayable event history + live queue, heartbeats, terminal closure |
| **Error Hints** | `entrypoints/*`, `infra/progress.py` | Timeout → "check API key, network, provider status"; rate-limit → "retry shortly with backoff"; one shared mapper across CLI/API/Telegram |

---

## Upstream Update Workflow (CVT-37)

| Feature | Component | Description |
|---------|-----------|-------------|
| **Tag-Only Update Preview** | `tools/check_upstream_updates.py` | Three-way compare (HEAD vs upstream tag vs merge-base); preview table with local/upstream hashes + status |
| **Personalized-File Protection** | `tools/check_upstream_updates.py` | CLAUDE.md, candidate skills, `data/master.yaml`, templates/, documents/, output/, .env never auto-overwritten |
| **Interactive Conflict Resolution** | `tools/check_upstream_updates.py` | Per-conflict: keep local / take upstream / merge manually (.rej file) / abort; non-personalized framework files auto-update from tag |
| **SETUP.md Workflow** | `SETUP.md` | fork → personalize → pull updates via script → merge |

---

## Entry Points

Every generation — CLI, API, or Telegram — persists an atomic timestamped run
package under `output/runs/<UTC timestamp>_<run id>/` with the CV, requested
companions, human-readable reports, and a reproducibility manifest
(`generation_manifest.json`).

| Interface | Command/Endpoint | Key Features |
|-----------|------------------|--------------|
| **CLI** | `cv-typist generate` | `--evaluate`, `--review`, `--optimize`, `--cover-letter`, `--style-check`, `--verify-only`, `--agentic` |
| **CLI** | `cv-typist feedback` | `record` (rating/rejection/acceptance/error), `correct` (preview + explicit confirm) |
| **CLI** | `cv-typist evaluate` | `--jd-file`, `--citizenship`, `--visa-class`, `--security-clearance`, `--salary-data` |
| **CLI** | `cv-typist quick-apply` | Minimal flags, default config + profile |
| **CLI** | `cv-typist outcome` | `record`, `followup`, `thank-you`, `calibrate` |
| **CLI** | `cv-typist template` | `list`, `use <name>`, `use default` |
| **CLI** | `cv-typist add-template` | Interactive + `--compile-cmd`, `--config` |
| **API** | `POST /generate` | Sync PDF generation with all flags + `optimization_level` |
| **API** | `POST /tailor` | Async background generation |
| **API** | `GET /status/{job_id}` | Check async job status |
| **API** | `GET /events/{job_id}` | SSE progress streaming (replayable) |
| **API** | `POST /evaluate` | Job evaluation endpoint |
| **API** | `POST /cover-letter` | Cover letter generation |
| **API** | `POST /parse-jd` | JD parsing |
| **API** | `POST /gap-analysis` | Gap analysis |
| **Telegram** | `/generate` | Text JD → AI-tailored CV via async job phases |
| **Telegram** | `/feedback` | Rate/correct latest run in chat; correction previews with confirm/reject |
| **Telegram** | `/set optimize on\|off` | Toggle optimize mode for next generation |
| **Telegram** | `/jd_start` … `/jd_done` | Multi-message long-JD collection with char-count feedback |
| **Telegram** | document upload | .txt / .md JD files (PDF gets a supported-format message) |
| **Telegram** | `/settings` | Interactive panel (model, provider, ports, paths) |
| **Telegram** | `/stop` | Cancel generation + server-side job cancellation |

---

## Quality Gates

| Gate | Trigger | Checks |
|------|---------|--------|
| **Verification Loop** | Every generation | Page count, ATS text layer, contact, reading order, glyphs, keywords |
| **Style Guardrails** | Every generation + `--style-check` | Em-dashes, clichés, company claims, bullets, cover letter structure, tone |
| **Grounding Guard** | AI generation | Hallucination detection against profile sources |
| **Security Guards** | CI | Tool allowlist, network calls, file writes, eval/exec, package.json lifecycle |
| **Drafter-Reviewer** | `--review` | Part A edits + Part B suggestions + grounding audit |

---

## Generation Modes and Automatic Fallback

**Standard mode (default).** All entrypoints call the same `Pipeline.run` use
case: deterministic candidate facts (CVT-19) plus LLM-assisted drafting.
Users request outputs (`--cover-letter`, `--gap-report`, `--review`); they
never pick internal agents.

**Consolidated drafting (default on).** In the JD path, the Pipeline first
tries one structured LLM call (`ConsolidatedDrafter`) that returns the whole
draft — ordered experience IDs, optional rephrased bullets, optional summary,
optional cover letter — in a single completion. Deterministic code validates
every ID and fact: unknown IDs are dropped, ungrounded rephrases keep the
original bullet, invalid companions fall back to their specialist agent.
Measured on live LM Studio (gpt-oss-20b, 3 JDs): 2 LLM calls and 13–25s per
run versus 5 calls and 51–94s for the specialist path, with zero grounding
failures and equal verification outcomes. Kill-switch: set
`consolidated_drafting: false` in the config to always use specialists; any
draft failure falls back to the specialist path automatically.

**Optimize mode (CVT-25, built).** An optional adversarial
critic/defender/reviser pass that starts from the completed standard draft.
The effective-config surface exposes `optimization_level: standard |
optimize` plus bounded `optimize_max_iterations` (1–5, default 2) and
`optimize_timeout_s` (10–600, default 120) fields. Optimize mode never
replaces the standard workflow and always preserves the standard draft on
failure. Exposed via CLI `--optimize`, API `optimization_level` field, and
Telegram `/set optimize on|off`. The defender structurally cannot emit edits
(`extra="forbid"` at model level); only unique-match cited patches are
applied; every candidate must pass grounding + style + PDF gates; the best
**verified** draft is retained (not the last iteration).

**Automatic fallback (degraded runs).** When the LLM path fails (scoring,
timeout, unparseable output), generation falls back to the deterministic
non-AI path: experiences sorted by priority, heuristic layout, no invented
content. The fallback ladder is: consolidated draft → specialist agents →
non-AI priority-sort render. Every fallback is explicitly marked:

- CLI prints `⚠ LLM path failed (...), using non-AI fallback`
- The fallback warning is recorded on the artifact and persisted in the run
  package manifest under `warnings` and `degradation`
- The manifest still reports `status: complete` because the fallback CV is a
  valid, verified artifact — the degradation list is the audit trail

**Run telemetry.** Every run records, in `generation_manifest.json`: LLM
call count, per-phase timings (parse/consolidated-draft/selection/
enhancements/layout/cover letter/review/gap analysis), safe model + provider
identity, and sha256 prefixes of each system prompt used. Raw prompts and
API keys are never persisted.

---

## Data Formats

| Format | Location | Purpose |
|--------|----------|---------|
| **Master Profile (SSOT)** | `data/master.yaml` (gitignored, PII) | YAML envelope with metadata + provenance + MasterExperience |
| **Generated Markdown View** | `skills/01-candidate-profile.md` | Read-only projection from `data/master.yaml` via `profile-view` |
| **Job Description** | `data/job_description.txt` / `--jd-file` | Reference-profile target sample (replaces legacy Medica sample) or user JD/URL |
| **Parsed JD** | `domain/models.ParsedJD` | Structured: skills, language, contact, requirements |
| **Evaluation** | `skills/job_evaluation.md` + `domain/evaluation.py` | EligibilityResult, EvaluationDimension, EvaluationResult |
| **Template Manifest** | `templates/*/manifest.toml` | Typst/LaTeX compile config, style rules, pitfalls |
| **Cover Letter** | `domain/cover_letter.CoverLetterContent` | Structured: salutation, opening, body_bullets, motivation, company_specific, closing, sign_off, language |
| **Application Archive** | `documents/applications/{company}_{role}/` | cv.pdf, cover_letter.pdf, job_posting.txt, evaluation.md, outcome.md |
| **Tracker** | `job_search_tracker.csv` | CSV ledger of all applications |
| **Outcome Record** | `documents/applications/.../outcome.md` | YAML frontmatter + narrative (parseable by `/setup`) |

---

## Security Model Summary

| Layer | Mechanism |
|-------|-----------|
| **Input** | Job postings sanitized (`sanitize_jd_text`), never fetched from body URLs, prompt injection refused |
| **Tools** | `.claude/settings.json` allowlist: exact binaries only (`typst`, `pdftotext`, `python salary_lookup.py`) |
| **Generated Code** | `[AUDIT-GATE]` — user must read before execution; manual copy step |
| **CI** | `tools/security_guards.py` — scans skills/templates for network calls, path traversal, eval/exec, lifecycle scripts |
| **Archives** | `documents/applications/` + `job_search_tracker.csv` gitignored; never synced externally |

---

## Technology Stack

| Category | Technology |
|----------|------------|
| **Language** | Python 3.12+ |
| **Package Manager** | `uv` |
| **PDF Engine** | **Typst** via bundled `typst-py` binding (in-process CV/cover-letter render; default `typst compile {file}` test compile routed through binding; custom compile commands subprocess) |
| **Templating** | Jinja2 with `| te` (Typst escape) filter |
| **LLM** | LiteLLM (OpenAI, Anthropic, OpenCode Go/Zen, OpenRouter, local/LM Studio) |
| **Validation** | Pydantic v2 |
| **Testing** | pytest; reference-CV parity scenario; e2e CI job; 1028 passed / 2 skipped (full), 971 passed / 5 skipped (CI-selected), 25 passed / 1 skipped (required offline PDF gate) |
| **Linting** | ruff |
| **Type Checking** | mypy (implicit via Pydantic) |
| **CI** | GitHub Actions (ruff, pytest, security_guards) |
| **CLI** | Typer |
| **API** | FastAPI |
| **Telegram** | python-telegram-bot v21 |
| **ATS Extraction** | `pdftotext` (poppler) preferred, pypdf fallback with degraded-mode warning |

---

*Last updated: 2026-12-23 (base commit fc58e1e)*
