---
id: CVT-49
title: Make offline PDF quality gates required in CI
status: Done
assignee: []
created_date: '2026-12-19T00:37:24Z'
updated_date: '2026-12-22T18:20:58Z'
field_updated_at:
  status: '2026-12-22T18:20:58.686Z'
  content: '2026-12-22T18:20:58.686Z'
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
modified_files:
  - .github/workflows/ci.yml
  - tests/regression/test_ci_gate_contract.py
priority: high
type: enhancement
ordinal: 55000
workflow_history:
  - at: '2026-12-22T18:20:58Z'
    from: To Do
    status: Done
    checked: {ac: [1, 2, 3, 4, 5]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
CI currently excludes integration and end-to-end tests, and its general pytest selection still includes a network-dependent eval renderer. Establish a required offline PDF smoke gate so future changes cannot silently break actual PDF output, constraints, or verification.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 CI runs one deterministic synthetic CV/JD generation through the real default renderer and verifier.
- [x] #2 The mandatory PDF gate requires no live LLM, external Typst package server, or real candidate data.
- [x] #3 The gate asserts PDF readability, configured page constraint, verification outcomes, and atomic run manifest.
- [x] #4 Live-provider smoke tests remain optional and cannot mask an offline failure.
- [x] #5 CI fails when the PDF smoke gate is deliberately broken.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-12-22: Added required pdf-quality-gate job in .github/workflows/ci.yml running tests/regression/test_golden_pdf_regression.py + tests/evals with -m evalgate -q. It runs deterministic synthetic CV/JD generation through the real default Typst renderer, verifier, grounding, and atomic run manifest with no live LLM, no network, no external Typst packages, and no data/master.yaml (tests block sockets and set empty package paths). Job/step has no continue-on-error or skip condition; integration/e2e live tests remain optional/on-demand and separate. Added tests/regression/test_ci_gate_contract.py verifying workflow wiring, required/non-skippable gate, absence of provider keys/private profile references, and that a deliberately broken PDF expectation fails pytest non-zero. Evidence: 4 CI contract tests passed; Golden suite 6 passed; Ruff, security guards, git diff --check pass.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
CI now has a required offline PDF/package quality-gate job that executes the synthetic golden regression suite and deterministic evaluation corpus through the real renderer, verifier, grounding, and run writer. Gate is independent of optional live-provider smoke tests and fails CI on broken PDF output; contract tests verify workflow wiring and failure behavior. Modified files: .github/workflows/ci.yml, tests/regression/test_ci_gate_contract.py.
<!-- SECTION:FINAL_SUMMARY:END -->
