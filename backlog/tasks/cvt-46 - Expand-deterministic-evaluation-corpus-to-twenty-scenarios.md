---
id: CVT-46
title: Expand deterministic evaluation corpus to twenty scenarios
status: Done
assignee: []
created_date: '2026-12-19T00:36:39Z'
updated_date: '2026-12-22T17:52:51Z'
field_updated_at:
  status: '2026-12-22T17:52:51.766Z'
  content: '2026-12-22T17:52:51.766Z'
labels:
  - evaluation
  - quality-gates
dependencies:
  - CVT-44
  - CVT-45
references:
  - CVT-22.4
  - src/evals/corpus.py
  - src/evals/runner.py
modified_files:
  - src/evals/corpus.py
  - src/evals/models.py
  - src/evals/runner.py
  - tests/evals/test_corpus.py
  - tests/evals/test_runner.py
priority: high
type: enhancement
ordinal: 52000
workflow_history:
  - at: '2026-12-22T17:52:51Z'
    from: To Do
    status: Done
    checked: {ac: [1, 2, 3, 4, 5]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
CVT-22.4 provides a useful offline hard-gate runner, but its corpus was deliberately trimmed to twelve scenarios and still leaves key malformed-input, degradation, artifact-failure, and output-contract edges unmeasured. Expand its profile-safe fixtures before broad pipeline changes or claiming reliable generation.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The corpus contains at least twenty independent synthetic scenarios and never opens data/master.yaml.
- [x] #2 Scenarios cover date overlap, Present, year-only and invalid dates, unknown source IDs, invented candidate facts, prompt injection, unsupported keywords, style traps, contact omissions, page pressure, and artifact failure.
- [x] #3 Each expected pass or fail includes scenario ID, gate name, expected value, actual value, and evidence IDs.
- [x] #4 Every hard gate can fail independently and the full corpus is deterministic without a live provider.
- [x] #5 The corpus reports remain machine-readable JSON and concise Markdown.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-12-22: Expanded corpus from 12 to 21 independent synthetic scenarios (example.com fixtures only; no real master access). Added month-name/date precision, invalid unparseable date warning, reversed-date warning, unknown source ID grounding trap, invented date grounding trap, JD prompt-injection scenario, artifact partial-failure manifest gate, contact-present scenario, and dense 2-page page-pressure-fit scenario, alongside existing overlap/Present/year-only/grounding/style/keyword/page/contact/manifest coverage. Added artifact_manifest_partial_recorded gate and runtime trap hooks for unknown source IDs and invented dates. Added tests asserting coverage categories, gate record shape (scenario_id/gate/expected/actual/evidence_ids), guarded open blocking data/master.yaml, deterministic prompt-injection handling, and partial manifest truth. Evidence: tests/evals 30 passed 1 skipped; full offline selected suite verified separately; Ruff, security guards, git diff --check pass.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Evaluation corpus expanded to 21 deterministic profile-safe scenarios covering every required category: overlap, Present, year-only/month precision, invalid/reversed dates, unknown source IDs, invented metrics/dates, prompt injection, unsupported keywords, style traps, contact omissions/presence, page pressure, and artifact complete/partial/degraded handling. Runner has new partial-artifact gate and trap mutation hooks; reports remain JSON + concise Markdown. Modified files: src/evals/corpus.py, src/evals/models.py, src/evals/runner.py, tests/evals/test_corpus.py, tests/evals/test_runner.py.
<!-- SECTION:FINAL_SUMMARY:END -->
