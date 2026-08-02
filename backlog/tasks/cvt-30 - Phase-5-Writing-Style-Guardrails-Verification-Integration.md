---
id: CVT-30
title: 'Phase 5: Writing Style Guardrails + Verification Integration'
status: Done
assignee:
  - '@alam'
created_date: '2026-08-02 09:22'
updated_date: '2026-08-02 22:39'
labels:
  - phase-5
  - style
  - guardrails
  - writing
  - verification
  - medium-priority
dependencies: []
priority: medium
ordinal: 34000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Add writing style guardrails as a skill file (skills/03-writing-style.md) and integrate into verification loop. Rules from ai-job-search 03-writing-style.md: no em-dashes, no cliches, no unverified company claims, interview backtrack test, forward-looking framing, behavioral profile alignment.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Writing style skill created at skills/03-writing-style.md with rules: no em-dashes, no cliches (deny-list), no unverified company claims, interview backtrack test, forward-looking framing
- [x] #2 Cliche deny-list maintained in skill file (passionate about, leverage, hit the ground running, drive results, synergies, I believe I would be a great fit)
- [x] #3 Verification loop checks: no em-dashes in output, no deny-list phrases, company claims have verification source cited
- [x] #4 Behavioral profile integration: tone checked against 02-behavioral-profile.md (e.g., Collaborator PI ≠ combative tone, Persuader ≠ over-hedged)
- [x] #5 Cover letter structure enforced: opening → body (task-solving focus) → motivation/why this company → company-specific → closing
- [x] #6 Bullet style: action verb or bold label, specific numbers/tools/outcomes, varied structure
- [x] #7 CLI flag --style-check to run style validation on existing documents
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Phase 5: Writing Style Guardrails + Verification Integration — Approved Plan

### Decisions (user-approved)
1. **Create `skills/03-writing-style.md` in full** (Phase 3 stub was minimal)
2. **`skills/02-behavioral-profile.md` NOT created** (Phase 9) — graceful degradation: skip tone checks when file absent
3. **Deterministic style verifier (no LLM)** — parses deny-list (cliches, em-dash) from the skill file
4. **Integrates into existing verification infrastructure** via `VerificationResult.style_checks`
5. **CLI `--style-check` flag** works standalone and with `--verify-only`

### Deliverables
1. **`skills/03-writing-style.md`** — full skill file with rules: no em-dashes, cliche deny-list, no unverified company claims, interview backtrack test, forward-looking framing, cover letter structure (opening → body → motivation/why company → company-specific → closing), bullet style (action verb/bold label, specifics, varied structure). Cliche deny-list: passionate about, leverage, hit the ground running, drive results, synergies, I believe I would be a great fit.
2. **`src/infra/style_verifier.py`** — deterministic verifier:
   - Parses deny-list + em-dash rule from skill file (regex-based parsing of the skill's deny-list section)
   - `verify_style(text, skill_path, profile_path)` → `StyleCheckReport` (list of issues + pass/fail)
   - Graceful degradation: if `02-behavioral-profile.md` absent → skip tone alignment checks (log/note)
   - Check em-dashes (—, –), deny-list cliches, company claims without verification source citation (citation markers like `[source:...]` or `(source:...)`), cover letter structure if it looks like a letter
3. **`src/domain/verification.py`** — extend `VerificationResult` with `style_checks` field (list of style check issues)
4. **`src/infra/verifier.py`** — call style verifier in the verification loop, populate `style_checks`
5. **`src/entrypoints/cli.py`** — add `--style-check` flag: standalone (runs style verification on documents) and combined with `--verify-only`
6. **`tests/infra/test_style_verifier.py`** — unit tests for the style verifier

### Validation
- `uv run pytest tests/infra/test_style_verifier.py -v`
- `uv run pytest -x`
- `uv run ruff check src/infra/style_verifier.py src/domain/verification.py src/infra/verifier.py src/entrypoints/cli.py`
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Implemented all 7 deliverables. Key design decisions:
- Style verifier (src/infra/style_verifier.py) is fully deterministic (regex/string only, no LLM); parses Cliche Deny-List, Company Reference Markers, and Superlative Claim Phrases from skills/03-writing-style.md via bullet extraction.
- Graceful degradation: tone check (style_tone) returns SKIPPED with 'Phase 9' note when skills/02-behavioral-profile.md is absent; company-claims check SKIPPED when markers missing; cliche SKIPPED when no deny-list.
- En-dash rule: U+2014 always flagged; U+2013 flagged only between letters (word–word), date/number ranges allowed (avoids false positives on '2022-01 – 2024-03').
- VerificationResult gained style_checks (advisory — does NOT affect .passed ATS gate) + style_passed property; verify_pdf_output populates it automatically.
- CLI: generate --style-check flag; --verify-only on a text file (.txt/.md/.text/.markdown) runs standalone style validation without touching master/config; with --verify-only on a PDF it gates the exit code on style too. Made generate --master/--config default to data/ files (like quick_apply) so the standalone text path needs no args.
- Pre-existing ruff debt in cli.py (30 B008/B904/SIM117, all present on HEAD) untouched; new/changed files pass ruff clean.

No em-dash / cliche / unverified-claim violations introduced in repo content used by tests (dates use digit-range en-dashes which pass).
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Phase 5: Writing Style Guardrails + Verification Integration

## What changed
- **`skills/03-writing-style.md`** (new, full): deterministic guardrail skill covering no em-dashes, cliche deny-list (passionate about, leverage, hit the ground running, drive results, synergies, I believe I would be a great fit, + 3 more), no unverified company claims (citation required), interview backtrack test, forward-looking framing, cover letter structure, bullet style, and behavioral-profile tone alignment. Machine-parseable sections: `## Cliche Deny-List`, `## Company Reference Markers`, `## Superlative Claim Phrases`.
- **`src/infra/style_verifier.py`** (new): no-LLM deterministic verifier. `verify_style(text, skill_path, profile_path)` returns `list[VerificationCheck]` for six rules: `style_em_dash`, `style_cliche`, `style_company_claims`, `style_bullets`, `style_cover_letter_structure`, `style_tone`. Rule lists are parsed from the skill file (content-keyed `lru_cache`). En-dash rule permits date/number ranges, flags only word–word dashes.
- **`src/domain/verification.py`**: `VerificationResult` gains `style_checks` (advisory — does not change the ATS `passed` gate) and a `style_passed` property.
- **`src/infra/verifier.py`**: `verify_pdf_output` now populates `style_checks` automatically on every verification.
- **`src/entrypoints/cli.py`**: `generate --style-check` flag. `--verify-only` against a `.txt/.md/.text/.markdown` runs standalone style validation (no master/config needed); against a PDF it verifies + gates exit on style. Normal generation with `--style-check` gates on `style_passed`. `generate --master/--config` now default to `data/` files (parity with `quick_apply`) so the standalone path needs no args.
- **`tests/infra/test_style_verifier.py`** (new): 26 tests — rule parsing, each check, graceful degradation (tone SKIPPED when `02-behavioral-profile.md` absent), empty text, and `verify_pdf_output` integration.

## Validation
- `uv run pytest tests/infra/test_style_verifier.py -v` → 26 passed
- `uv run pytest -x` → 464 passed
- `uv run ruff check src/infra/style_verifier.py src/domain/verification.py src/infra/verifier.py src/entrypoints/cli.py` → new/changed code clean; cli.py reports 30 pre-existing B008/B904/SIM117 findings identical on `HEAD` (untouched).

## Notes / follow-ups
- Behavioral profile (`02-behavioral-profile.md`) intentionally NOT created (Phase 9). Tone check degrades to SKIPPED.
- Style checks are advisory by design: they surface violations without failing the ATS gate unless the caller opts in via `--style-check`.
<!-- SECTION:FINAL_SUMMARY:END -->
