---
id: CVT-35
title: 'Phase 10: Cover Letter Generation (Typst) + Integration'
status: Done
assignee:
  - opencode
created_date: '2026-08-02 09:23'
updated_date: '2026-09-01 00:01'
labels:
  - phase-10
  - cover-letter
  - typst
  - generation
  - medium-priority
dependencies: []
priority: medium
ordinal: 39000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Add cover letter generation as a first-class output alongside CV. Typst-based template (not LaTeX), 1-page hard limit, task-solving focus, company-specific motivation, behavioral voice alignment. Integrates with job evaluation and reviewer agent.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 #1 Cover letter agent in infra/cover_letter.py generates tailored cover letter from ParsedJD + profile + evaluation
- [x] #2 #2 Typst template in templates/cover_letter/ with 1-page limit, variable font sizes, proper typography
- [x] #3 #3 Structure: opening (role + connection) → body (task-solving focus, 3-5 bullets) → motivation/why this company → company-specific → closing
- [x] #4 #4 Language matches job posting language (detected from JD)
- [x] #5 #5 Bullet font matches body font (Typst: same font family, weight medium)
- [x] #6 #6 Forward-looking framing: focuses on tasks you'll solve, not past duties
- [x] #7 #7 DEFERRED to follow-up (CompanyResearcher): company claims carry placeholder note '[Company claim: verify independently]' (not a [source:...] citation) so the style verifier flags them as unverified
- [x] #8 #8 No em-dashes, no cliches, interview backtrack test on all claims
- [x] #9 #9 Addressed to named person if available, otherwise 'Dear Hiring Team' (localized)
- [x] #10 #10 CLI flag --cover-letter to generate cover letter alongside CV
- [x] #11 #11 CLI flag --cover-letter-only to generate only the cover letter PDF (no CV)
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Plan (approved 2026-08-03)

AC #7 (company-claim web research / CompanyResearcher) is DEFERRED to a follow-up task. In its place the agent emits the placeholder note `[Company claim: verify independently]` for company-specific statements that aren't evidenced in the provided data; the style verifier already flags unverified company claims (needs `[source: ...]`), so the placeholder stays flagged.

### 1. Domain
- NEW `src/domain/cover_letter.py`: `CoverLetterContent` with structured fields — `body` (prose without salutation/sign-off; reviewer-editable, rendering source), `company`, `role`, `language`, `addressee`, `salutation`, `sign_off`, `author_name`, `opening`, `body_paragraphs: list[str]`, `motivation`, `closing`. All optional except `body` (keeps existing pipeline/API/reviewer imports working).
- `src/domain/models.py`: re-export `CoverLetterContent` from `.cover_letter` (no import breakage); extend `ParsedJD` with `language: str = "en"` and `contact_name: str | None = None`.

### 2. JD parser (src/infra/jd_parser.py + skills/jd_parser.md)
- Prompt schema gains `language` (ISO 639-1) and `contact_name` (named addressee or null).
- Deterministic `detect_language(text)` fallback: CJK/Japanese scripts → zh/ja, Cyrillic → ru, Arabic → ar, Hebrew → he, umlaut corpus → de, latin word-corpus → de/fr/es/pt/it/nl/pl, default en.
- `_build_parsed_jd` populates `language` (LLM value or detector) and `contact_name`.

### 3. CoverLetterAgent rewrite (src/infra/cover_letter.py + skills/cover_letter.md)
- Structured JSON output schema: `opening` / `body_paragraphs` (3-5 task-solving) / `motivation` / `closing`.
- Language-matched: writes whole letter in `parsed_jd.language` (instruction injected into user message).
- Rules: forward-looking framing, no em-dashes, no clichés (inline deny-list), interview backtrack test, `[Company claim: verify independently]` placeholder for unverifiable company statements.
- Deterministic salutation/sign-off via localization map (`build_salutation(language, addressee)` → `"Dear {name},"` / `"Dear Hiring Team,"` / German `"Sehr geehrte:r {name},"` etc.; `build_sign_off(language)`).
- Post-pass normalizes em-dash `—` and word-range en-dash `–`.
- Retry once on JSON parse failure; plain-prose fallback; raise `SelectionError` otherwise.

### 4. Template
- NEW `templates/cover_letter/main.typ` (Jinja2): self-contained Typst (a4, serif default, lang from content), salutation → body paragraphs → sign-off → author name. No external package imports (avoids font/network deps).
- NEW `templates/cover_letter/manifest.toml`: `name="cover_letter"`, `source_file="main.typ"`, `compile_cmd="typst compile {file}"`, `page_limit=1`, style rule `"no em-dashes" = "absent: —"`.

### 5. CoverLetterRenderer (src/infra/cover_letter.py)
- `CoverLetterRenderer(templates_dir)` — Jinja2 env (reuses `_typst_escape` from renderer.py), loads `cover_letter/manifest.toml` (fallback default page_limit=1).
- `render(content, tmp_dir) -> (pdf_bytes, page_count)` via manifest `compile_cmd`.
- `verify(pdf_bytes) -> VerificationResult` via `verify_pdf_output(expected_pages=page_limit, template_manifest=manifest.to_verifier_dict())` → 1-page + style checks.

### 6. Pipeline / CLI (src/entrypoints/cli.py)
- `generate`: replace the duplicate cover-letter generation (which re-called the LLM and used pre-review body) with rendering `artifact.cover_letter` through `CoverLetterRenderer`; write `cover_letter.pdf` (+ `.txt` body) alongside `--output` (`output.parent / "cover_letter.pdf"`); print verification (style-check gating when `--style-check`).
- NEW `--cover-letter-only` flag: dedicated branch (requires `--jd` or stdin) → parse JD → generate → render → verify → write `cover_letter.pdf` → exit. No CV pipeline.
- `quick-apply`: also render + write `cover_letter_{timestamp}.pdf`.

### 7. Tests
- NEW `tests/infra/test_cover_letter.py`: agent (structured JSON parse, salutation localization incl. named/team/German, language match, em-dash normalization, plain-prose fallback, SelectionError), `detect_language`, renderer (template render standalone, verify page_limit=1).
- NEW `tests/integration/test_cli_cover_letter.py`: `generate --cover-letter` writes `cover_letter.pdf` alongside output; `generate --cover-letter-only` writes `cover_letter.pdf`; mocked LLM dispatches on system prompt (jd parse vs cover letter vs selection).

### Verification commands
- `uv run pytest tests/infra/test_cover_letter.py tests/integration/test_cli_cover_letter.py -v`
- `uv run pytest -x`
- `uv run ruff check src/infra/cover_letter.py src/domain/cover_letter.py src/entrypoints/cli.py`
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Backlog hygiene update: completed core acceptance criteria in commit 0fe9647. Structured Typst cover-letter generation, 1-page manifest/template, language and contact detection/localization, forward-looking/style guardrails, and --cover-letter / --cover-letter-only CLI flows are covered. Criterion #7 remains deferred to a CompanyResearcher follow-up; task remains In Progress solely for that item.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
CompanyResearcher completed and merged (commits 73854f9, f20e934 on task/cvt-35-company-research). src/infra/company_researcher.py adds a bounded official-source researcher: fetching restricted to a caller-supplied official domain derived only from URLs already present in the JD whose labels match the company name (never guessed); no redirects followed; short timeout and byte cap; HTML stripped to sanitized plain text so embedded instructions in fetched content are inert. Structured citations (url, title, quote) carry provenance; failures degrade to an empty report so no citation means no externally asserted company fact, keeping the unverified-company placeholder path. CoverLetterAgent accepts an optional researcher; when injected and the JD names a company, researched evidence enters the prompt as quoted URL-attributed text the letter may cite; research_report exposes citations for manifests. Tests stub the fetcher entirely — no live web access in CI. Full suite 765 passing post-merge.
<!-- SECTION:FINAL_SUMMARY:END -->
