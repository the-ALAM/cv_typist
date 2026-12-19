---
id: CVT-49
title: Make offline PDF quality gates required in CI
status: To Do
assignee: []
created_date: '2026-12-19T00:37:24Z'
labels:
  - ci
  - reliability
  - pdf
dependencies:
  - CVT-47
  - CVT-48
references:
  - .github/workflows/ci.yml
  - pyproject.toml
  - tests/evals
  - tests/integration
priority: high
type: enhancement
ordinal: 55000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
CI currently excludes integration and end-to-end tests, and its general pytest selection still includes a network-dependent eval renderer. Establish a required offline PDF smoke gate so future changes cannot silently break actual PDF output, constraints, or verification.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 CI runs one deterministic synthetic CV/JD generation through the real default renderer and verifier.
- [ ] #2 The mandatory PDF gate requires no live LLM, external Typst package server, or real candidate data.
- [ ] #3 The gate asserts PDF readability, configured page constraint, verification outcomes, and atomic run manifest.
- [ ] #4 Live-provider smoke tests remain optional and cannot mask an offline failure.
- [ ] #5 CI fails when the PDF smoke gate is deliberately broken.
<!-- AC:END -->
