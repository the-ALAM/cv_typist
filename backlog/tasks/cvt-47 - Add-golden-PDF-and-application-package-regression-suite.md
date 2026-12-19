---
id: CVT-47
title: Add golden PDF and application-package regression suite
status: To Do
assignee: []
created_date: '2026-12-19T00:36:46Z'
labels:
  - integration
  - pdf
  - reliability
dependencies:
  - CVT-46
references:
  - src/infra/renderer.py
  - src/infra/verifier.py
  - src/infra/run_artifacts.py
  - tests/integration
priority: high
type: enhancement
ordinal: 53000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Unit tests and the small evaluation corpus do not yet establish that actual generated PDFs are readable, honor page limits, contain the requested outputs, and satisfy the manifest contract. Add synthetic golden cases that exercise the real renderer and artifact writer end to end.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 At least five PII-safe synthetic CV/JD fixtures cover basic, dense, no-AI fallback, mocked AI-tailored, and missing-evidence cases.
- [ ] #2 Each case asserts PDF readability, configured page limit, required extracted text, contact behavior, style and grounding gates, and expected manifest outputs.
- [ ] #3 Requested cover letters produce readable PDFs and unrequested cover letters are absent.
- [ ] #4 Tests run offline with no live LLM, cached external assets, or user profile.
- [ ] #5 At least one golden output is retained or reproducibly generated for manual visual review.
<!-- AC:END -->
