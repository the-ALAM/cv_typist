---
id: CVT-26
title: 'Phase 1: PDF Verification Loop + ATS Text-Layer Checks'
status: In Progress
assignee:
  - opencode
created_date: '2026-08-02 09:21'
updated_date: '2026-08-02 17:06'
labels:
  - phase-1
  - verification
  - ats
  - pdf
  - high-priority
dependencies: []
priority: high
ordinal: 30000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Add mandatory PDF verification after generation: compile Typst → count pages → extract text layer via pdftotext → verify contact details, reading order, keyword coverage → iterate layout params until clean. Integrate into HeuristicLoop/AgenticLoop as final step before returning GenerationArtifact.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Typst compiles successfully and PDF page count matches TailoredConfig.max_pages (default 2)
- [ ] #2 pdftotext extraction runs (optional dep, graceful skip if missing) and returns clean text layer
- [ ] #3 Contact details (email, phone) appear as literal text in extraction, not only as icons/hyperlinks
- [ ] #4 Reading order of extracted text matches visual section order (no interleaving)
- [ ] #5 No (cid:NNN) markers or replacement characters in extraction
- [ ] #6 Job posting keywords matched against extracted text with status: covered / synonym-only / missing(have) / missing(gap)
- [ ] #7 Layout iteration: if page count exceeds limit, HeuristicLoop continues with relevance-weighted cutting (already implemented) until fits
- [ ] #8 VerificationResult attached to GenerationArtifact with pass/fail per check
- [ ] #9 CLI flag --verify-only to run verification on existing PDF without regeneration
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Approved Implementation Plan (2026-08-02)

### Goal
Add mandatory PDF verification after generation: compile Typst → count pages → extract text layer via pdftotext → verify contact details, reading order, keyword coverage → iterate layout params until clean. Integrate into HeuristicLoop/AgenticLoop as final gate before returning GenerationArtifact.

### Key decisions (user-approved)
1. **max_pages**: use `config.max_pages` (currently defaults to 1 in `TailoredConfig`). Do NOT change the global default. Verification uses whatever the config specifies. Acceptance criteria #1 wording ("default 2") is superseded.
2. **Reading order**: use `content.section_order` with a section→heading map, overridable via template manifest.
3. **Loop iteration**: verification is the FINAL gate; non-page checks fail with warnings (not re-rendered). Only page-count overflow continues the HeuristicLoop cutting path.
4. **Degraded mode**: pdftotext missing → text-layer checks skipped, pypdf fallback for keyword checks, warning logged.

### Deliverables
1. `src/domain/verification.py` — domain types: `VerificationStatus`, `VerificationCheck`, `VerificationResult`, `ContactExtraction`, `KeywordCheck`, `ReadingOrderViolation`.
2. `src/infra/verifier.py` — `PdfVerifier`: typst compile → page count (pypdf) → pdftotext text layer → contact check → reading-order check → keyword check. Degraded-mode fallback.
3. Integrate into `src/application/loop.py` (HeuristicLoop) and `src/application/agentic_loop.py` (AgenticLoop) as final step; attach `VerificationResult` to `GenerationArtifact`.
4. CLI flag `--verify-only` in `src/entrypoints/cli.py` to run verification on an existing PDF without regeneration.
5. Tests: `tests/infra/test_verifier.py`, `tests/application/test_loop_verification.py`, plus ensure `tests/application/test_loop.py` still passes.

### Verification commands (user-specified)
- `uv run pytest tests/infra/test_verifier.py -v`
- `uv run pytest tests/application/test_loop_verification.py -v`
- `uv run pytest tests/application/test_loop.py -v`
- `uv run ruff check src/infra/verifier.py src/domain/verification.py src/application/loop.py`
<!-- SECTION:PLAN:END -->
