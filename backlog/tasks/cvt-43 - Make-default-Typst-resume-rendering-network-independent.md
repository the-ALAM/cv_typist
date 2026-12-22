---
id: CVT-43
title: Make default Typst resume rendering network-independent
status: Done
assignee: []
created_date: '2026-12-19T00:36:14Z'
updated_date: '2026-12-22T17:39:03Z'
field_updated_at:
  status: '2026-12-22T17:39:03.396Z'
  content: '2026-12-22T17:39:03.396Z'
labels:
  - reliability
  - typst
  - offline
dependencies:
  - CVT-40
references:
  - templates/resume.typ.j2
  - src/infra/renderer.py
modified_files:
  - templates/resume.typ.j2
  - src/infra/renderer.py
  - tests/infra/test_renderer.py
  - tests/e2e/test_phase1.py
priority: high
type: enhancement
ordinal: 49000
workflow_history:
  - at: '2026-12-22T17:39:03Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3, 4, 5]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The default resume template imports the Typst preview package ats-friendly-resume. A clean render currently attempts to reach packages.typst.org, so PDF generation fails in offline or restricted environments and mandatory quality tests are not reproducible. Make the default template independently renderable without weakening the layout or verification contract.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The default resume template compiles in a clean Typst cache without network access.
- [x] #2 A generated synthetic resume includes all expected sections and escaped user-supplied strings.
- [x] #3 The resulting PDF can be read by the configured text extractor and counted by pypdf.
- [x] #4 Any non-default template with external package requirements reports its missing prerequisite clearly and is not silently replaced.
- [x] #5 No third-party template source is copied without license review.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Inspect local Typst package cache and the existing template/test contracts. 2. Replace the default template import with a self-contained implementation preserving summary, skills, experience, projects, education, section order, layout values, and Typst escaping. 3. Update source-only renderer tests for offline/template coverage. 4. Record the generated template for user review and do not compile or execute it until the review gate is satisfied. 5. After review, run clean-cache offline compilation and extracted-text/page-count verification.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Research pass: repository already uses a self-contained Typst cover-letter template, but the default resume template imports an external preview package. Renderer receives typed content and layout values and compiles locally through the Python typst binding. The package imports across other named templates are intentional custom-template dependencies; keep this task scoped to the default resume template. Existing renderer integration tests include a template-source assertion tied to #show: resume.with, so update expectations only after preserving the public rendered-output contract.

Research surfaced the repository AUDIT-GATE: newly generated Typst/template code must be read by the user before execution. No new template code has been written or compiled. Parked back in To Do until the template review gate is arranged; no package cache search outside the repository was performed because the environment denied access.

Started after CVT-40 baseline and CVT-48 lint gate landed. Respecting the project AUDIT-GATE: newly written template must be read by the user before execution; this task will pause before compile until that review occurs.

Paused before editing or executing templates/resume.typ.j2: the environment denied deletion of this tracked template because specific authorization was not provided. Per permission rules, no alternate rewrite/replacement attempt was made; the template and its tests remain unchanged. CVT-43 can resume only after the user explicitly authorizes the required template modification. CVT-48 is complete; Ruff, 104 focused tests, security guards, CLI help, and diff checks passed.

Resumed by explicit user instruction to continue the plan in auto mode. Authorized work includes inspecting the local Typst cache and modifying the tracked default template. Project AUDIT-GATE still requires the user to read the newly generated template before it is compiled or executed.

Implementation slice completed: removed the ats-friendly preview import, replaced the default resume template with a self-contained Typst implementation, and added source-only section/escaping coverage. Local Typst cache inspection found no cache entries. Source-only validation passed: 16 selected tests, exact Ruff gate, security guards, and diff whitespace. Compilation is paused for the AUDIT-GATE: the user must read the newly generated template before any Typst/PDF execution.

Offline compile and source/template behavior are verified, including 3 clean-cache PDF integration tests and 55 source/template tests. CVT-43 remains blocked from final closure because an added all-section integration assertion for escaped hash text requires explicit test-file authorization; autopilot denied the test assertion edit even after the user's requested adjustment. No acceptance criterion was falsely checked or marked Done.

2026-12-22: Fixed real Typst escaping semantics. _typst_escape now emits \\ and \" plus \u{23}/\u{40} (valid in both Typst string literals and markup), and templates/resume.typ.j2 inserts user text via #text(...) so markup no longer wraps summary/contact/skills/URL in smart quotes. Evidence: clean empty package/cache dir compile via typst 0.14.2 (exit 0, empty pkg dir remained empty), pypdf extracted all sections and literal Jane "Q" # Doe / Engineer #1 / C# with no backslash-hash or curly quotes, 1 page; tests/infra/test_renderer.py + test_template_registry.py + tests/e2e/test_phase1.py: 64 passed; added named-template missing-package test proving clear RenderError with no fallback. Full offline selected suite: 830 passed, 5 skipped, 57 deselected. Ruff, security guards, git diff --check pass.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Default resume template is self-contained (no @preview import) and verified offline in a clean Typst package/cache directory. Typst escaping now matches actual Typst semantics: backslash and quote escaped in string literals, # and @ encoded as \u{23}/\u{40} so both string and markup contexts render accurate visible text. Template routes user strings through #text(...) so no smart-quote wrapping or escaped-hash leakage. Named templates with missing prerequisites raise clear errors without silently falling back. Modified files: templates/resume.typ.j2, src/infra/renderer.py, tests/infra/test_renderer.py, tests/e2e/test_phase1.py.
<!-- SECTION:FINAL_SUMMARY:END -->
