---
id: CVT-44
title: Reconcile PDF verification and artifact failure tests with runtime contracts
status: Done
assignee: []
created_date: '2026-12-19T00:36:24Z'
updated_date: '2026-12-22T17:39:03Z'
field_updated_at:
  status: '2026-12-22T17:39:03.396Z'
  content: '2026-12-22T17:39:03.396Z'
labels:
  - reliability
  - verification
  - tests
dependencies:
  - CVT-43
references:
  - src/infra/verifier.py
  - src/infra/run_artifacts.py
  - tests/infra/test_verifier.py
  - tests/infra/test_run_artifacts.py
modified_files:
  - src/infra/verifier.py
  - src/infra/run_artifacts.py
  - src/infra/style_verifier.py
  - src/evals/runner.py
  - src/application/ports.py
  - tests/infra/test_verifier.py
  - tests/infra/test_run_artifacts.py
  - tests/infra/test_style_verifier.py
  - tests/e2e/test_phase4.py
priority: high
type: bug
ordinal: 50000
workflow_history:
  - at: '2026-12-22T17:39:03Z'
    from: To Do
    status: Done
    checked: {ac: [1, 2, 3, 4, 5]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
After rendering is deterministic, the verifier and run-artifact tests still need to establish one current contract. The observed suite includes missing legacy check names, manifest KeyError assertions, and a CV-write failure test that expects an exception despite the run writer’s complete/partial/failed result model. Determine whether production behavior or obsolete tests are wrong, then fix only the authoritative contract.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Every verification check emitted by the current verifier has a documented stable name and structured outcome.
- [x] #2 Verifier tests assert actual page, contact, reading-order, text-integrity, keyword, style, and template-rule outcomes without legacy-key assumptions.
- [x] #3 Run-writer write failures yield the documented failed or partial status and preserve truthful manifests.
- [x] #4 Focused verifier and artifact tests pass with a fresh temporary directory.
- [x] #5 The full selected offline test suite has no failures attributable to verifier or run-artifact contract drift.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-12-22: Reconciled contracts. src/infra/verifier.py documents stable check names (page_count, text_layer, contact, reading_order, text_integrity, style_rule_<rule>, known_pitfalls, keyword_coverage) and now emits every text-layer check against pypdf fallback when pdftotext is unavailable (degraded flag + warning, text_layer SKIPPED). src/evals/runner.py uses the shared extract_text helper; run_artifacts now records primary cv.pdf write failures as RunStatus.FAILED with truthful manifest/errors/outputs instead of raising (staging/finalize failures still raise ArtifactWriteError); style coverage handles single-newline PDF extraction. Test fixture for /quick-tailor now points at synthetic data/master_example.yaml. Evidence: test_verifier 52 passed/1 skipped, test_run_artifacts 17 passed, test_style_verifier 27 passed, evals 26 passed/1 skipped, full offline selected suite 830 passed 5 skipped 57 deselected; Ruff, security guards, git diff --check pass.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Verifier emits a documented stable check contract and runs text-layer checks on the pypdf fallback in degraded mode; tests assert actual outcomes without legacy assumptions. RunArtifactWriter yields FAILED manifests for primary CV write failures and PARTIAL manifests for companion failures while preserving truthful outputs/errors; staging failures raise ArtifactWriteError. Eval runner and cover-letter style checks use the shared extraction contract. Modified files: src/infra/verifier.py, src/infra/run_artifacts.py, src/infra/style_verifier.py, src/evals/runner.py, src/application/ports.py, tests/infra/test_verifier.py, tests/infra/test_run_artifacts.py, tests/infra/test_style_verifier.py, tests/e2e/test_phase4.py.
<!-- SECTION:FINAL_SUMMARY:END -->
