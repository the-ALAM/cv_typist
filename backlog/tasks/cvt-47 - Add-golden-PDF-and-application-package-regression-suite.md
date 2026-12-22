---
id: CVT-47
title: Add golden PDF and application-package regression suite
status: Done
assignee: []
created_date: '2026-12-19T00:36:46Z'
updated_date: '2026-12-22T18:19:23Z'
field_updated_at:
  status: '2026-12-22T18:19:23.619Z'
  content: '2026-12-22T18:19:23.619Z'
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
modified_files:
  - src/entrypoints/cli.py
  - tests/regression/__init__.py
  - tests/regression/test_golden_pdf_regression.py
  - tests/regression/fixtures/basic_master.yaml
  - tests/regression/fixtures/basic_jd.txt
  - tests/regression/fixtures/dense_master.yaml
  - tests/regression/fixtures/dense_jd.txt
  - tests/regression/fixtures/no_ai_master.yaml
  - tests/regression/fixtures/no_ai_jd.txt
  - tests/regression/fixtures/ai_tailored_master.yaml
  - tests/regression/fixtures/ai_tailored_jd.txt
  - tests/regression/fixtures/missing_evidence_master.yaml
  - tests/regression/fixtures/missing_evidence_jd.txt
  - tests/regression/golden/README.md
  - tests/regression/golden/basic_resume.pdf
  - tests/regression/golden/basic_resume.txt
  - tests/regression/golden/basic_manifest.json
priority: high
type: enhancement
ordinal: 53000
workflow_history:
  - at: '2026-12-22T18:19:23Z'
    from: To Do
    status: Done
    checked: {ac: [1, 2, 3, 4, 5]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Unit tests and the small evaluation corpus do not yet establish that actual generated PDFs are readable, honor page limits, contain the requested outputs, and satisfy the manifest contract. Add synthetic golden cases that exercise the real renderer and artifact writer end to end.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 At least five PII-safe synthetic CV/JD fixtures cover basic, dense, no-AI fallback, mocked AI-tailored, and missing-evidence cases.
- [x] #2 Each case asserts PDF readability, configured page limit, required extracted text, contact behavior, style and grounding gates, and expected manifest outputs.
- [x] #3 Requested cover letters produce readable PDFs and unrequested cover letters are absent.
- [x] #4 Tests run offline with no live LLM, cached external assets, or user profile.
- [x] #5 At least one golden output is retained or reproducibly generated for manual visual review.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-12-22: Added tests/regression/test_golden_pdf_regression.py with five PII-safe synthetic CV/JD fixture pairs (basic, dense, no-AI fallback, mocked AI-tailored, missing-evidence) under tests/regression/fixtures/. Each case runs real default Typst renderer, verifier, grounding and atomic RunArtifactWriter offline (network blocked, fake LLM, synthetic example.com data only) and asserts PDF readability, page limit, extracted text, contact behavior (passed/skipped), empty style failures, grounding failures empty, manifest/package output consistency. Mocked AI-tailored case requests summary+cover letter+gap report; asserts readable 1-page cover_letter.pdf in run package/output dir and unrequested cases have no cover-letter files. Retained golden artifacts under tests/regression/golden/ (basic_resume.pdf, extracted text, manifest, README with UPDATE_GOLDEN regeneration). Also fixed CLI operational wiring discovered by suite: cover letter rendering no longer overwrites main CV PDF bytes; --gap-report sets config and persists gap_report.md; LLM fallback paths pass verifier and attach resolved_content/tailoring_plan so complete fallback packages contain full contract files. Evidence: 6 regression tests passed; Ruff, security guards, git diff --check pass.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Golden PDF/application-package regression suite added with five synthetic offline cases and retained golden artifacts for manual visual review. Cases validate real renderer/verifier/grounding/writer end to end including page constraints, contact behavior, style/grounding gates, manifest outputs, and requested vs unrequested cover letters. Fixed CLI cover-letter byte overwrite, gap-report persistence, and fallback verification/artifact attachment. Modified files: tests/regression/*, tests/regression/fixtures/*, tests/regression/golden/*, src/entrypoints/cli.py.
<!-- SECTION:FINAL_SUMMARY:END -->
