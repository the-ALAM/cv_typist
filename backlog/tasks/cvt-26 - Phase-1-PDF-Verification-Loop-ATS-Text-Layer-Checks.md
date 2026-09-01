---
id: CVT-26
title: 'Phase 1: PDF Verification Loop + ATS Text-Layer Checks'
status: Done
assignee:
  - opencode
created_date: '2026-08-02 09:21'
updated_date: '2026-08-31 22:46'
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
- [x] #1 Typst compiles successfully and PDF page count matches TailoredConfig.max_pages (default 2)
- [x] #2 pdftotext extraction runs (optional dep, graceful skip if missing) and returns clean text layer
- [x] #3 Contact details (email, phone) appear as literal text in extraction, not only as icons/hyperlinks
- [x] #4 Reading order of extracted text matches visual section order (no interleaving)
- [x] #5 No (cid:NNN) markers or replacement characters in extraction
- [x] #6 Job posting keywords matched against extracted text with status: covered / synonym-only / missing(have) / missing(gap)
- [x] #7 Layout iteration: if page count exceeds limit, HeuristicLoop continues with relevance-weighted cutting (already implemented) until fits
- [x] #8 VerificationResult attached to GenerationArtifact with pass/fail per check
- [x] #9 CLI flag --verify-only to run verification on existing PDF without regeneration
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Approved execution plan — ATS literal-contact regression

### Root cause
`src/infra/verifier.py::_check_contact()` delegates literal phone/email values to `_keyword_in_text()`, which wraps the value in `\b` word boundaries. A phone beginning with `+` cannot match at its leading edge because both `+` and string-start/preceding whitespace are non-word characters. The rendered Typst output and pdftotext extraction are already correct.

### Implementation
1. Preserve `_keyword_in_text()` for JD keyword matching.
2. Change literal contact matching to normalized substring matching: normalize both expected value and extracted text, then test membership.
3. Add contact-format regressions for international `+49 30 1234 5678` and parenthesized formats.
4. Update the real Typst + pdftotext integration case to use `+49 30 1234 5678` and assert both email and phone are extractable.
5. Keep contact failures as a non-blocking failed verification check. Consider template-level contact capability metadata only as a future extension.

### Validation
- `uv run pytest tests/infra/test_verifier.py -v`
- Real render + pdftotext assertions
- `uv run pytest -x`
- `uv run ruff check src/infra/verifier.py tests/infra/test_verifier.py`
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Status correction after real CLI validation: the verifier correctly detects missing literal contact details, but the default/example Typst output currently fails its phone extraction check (`+49 30 1234 5678` was absent from pdftotext output). CVT-26 remains incomplete until the default active template renders email and phone as ATS-extractable literal text and an end-to-end regression proves it.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
ATS literal-contact matching completed in commit 6977d6a (on top of the earlier verifier pipeline work). _check_contact() now normalizes expected values and extracted text and uses literal substring containment, so international (+49 30 1234 5678) and parenthesized phone formats match without word-boundary false negatives. JD keyword AND synonym matching retain word-boundary semantics; synonym containment was switched to _keyword_in_text to prevent substring false positives (e.g. JS matching inside JSON). Real Typst -> PDF -> pdftotext integration test asserts both email and phone extraction; graceful pypdf fallback retained when pdftotext is unavailable. AC #3 verified by test_verifier.py integration cases (37 focused + 2 integration passing).
<!-- SECTION:FINAL_SUMMARY:END -->
