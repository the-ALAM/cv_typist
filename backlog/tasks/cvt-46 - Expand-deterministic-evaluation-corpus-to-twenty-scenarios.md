---
id: CVT-46
title: Expand deterministic evaluation corpus to twenty scenarios
status: To Do
assignee: []
created_date: '2026-12-19T00:36:39Z'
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
priority: high
type: enhancement
ordinal: 52000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
CVT-22.4 provides a useful offline hard-gate runner, but its corpus was deliberately trimmed to twelve scenarios and still leaves key malformed-input, degradation, artifact-failure, and output-contract edges unmeasured. Expand its profile-safe fixtures before broad pipeline changes or claiming reliable generation.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The corpus contains at least twenty independent synthetic scenarios and never opens data/master.yaml.
- [ ] #2 Scenarios cover date overlap, Present, year-only and invalid dates, unknown source IDs, invented candidate facts, prompt injection, unsupported keywords, style traps, contact omissions, page pressure, and artifact failure.
- [ ] #3 Each expected pass or fail includes scenario ID, gate name, expected value, actual value, and evidence IDs.
- [ ] #4 Every hard gate can fail independently and the full corpus is deterministic without a live provider.
- [ ] #5 The corpus reports remain machine-readable JSON and concise Markdown.
<!-- AC:END -->
