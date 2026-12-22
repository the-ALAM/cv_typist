---
id: CVT-45
title: Ground gap-analysis evidence and positioning suggestions
status: Done
assignee: []
created_date: '2026-12-19T00:36:31Z'
updated_date: '2026-12-22T17:48:42Z'
field_updated_at:
  status: '2026-12-22T17:48:42.029Z'
  content: '2026-12-22T17:48:42.029Z'
labels:
  - grounding
  - trust
  - gap-analysis
dependencies:
  - CVT-44
references:
  - CVT-21
  - src/infra/gap_analysis.py
  - src/infra/run_artifacts.py
modified_files:
  - src/domain/models.py
  - src/domain/exceptions.py
  - src/domain/run.py
  - src/infra/gap_analysis.py
  - src/application/pipeline.py
  - src/infra/run_artifacts.py
  - skills/gap_analysis.md
  - tests/infra/test_gap_analysis_grounding.py
  - tests/infra/test_agent_skills.py
  - tests/integration/test_cli_full_workflow.py
priority: high
type: enhancement
ordinal: 51000
workflow_history:
  - at: '2026-12-22T17:48:42Z'
    from: To Do
    status: Done
    checked: {ac: [1, 2, 3, 4, 5]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
CVT-21’s final acceptance criterion remains unchecked: generated gap-report evidence and suggestions must not imply experience the candidate lacks. Close that trust boundary before treating the gap report as a safe companion artifact in a production application package.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Each matched or partial requirement cites candidate evidence IDs that exist in the canonical profile.
- [x] #2 Suggestions for unmatched requirements are framed as gaps or truthful positioning and never recommend implying absent experience.
- [x] #3 Untrusted JD text is escaped and is never treated as evidence about the candidate.
- [x] #4 Grounding failures preserve the prior validated report and surface structured warnings in the run artifact.
- [x] #5 Tests exercise invented skills, metrics, and job-history claims in gap suggestions.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-12-22: Implemented deterministic gap-report grounding. GapItem now carries evidence_ids; matched/partial require >=1 canonical experience ID and unknown IDs fail, unmatched with IDs fails. Suggestions/evidence are validated against canonical candidate text (never JD text) for invented metrics/dates/years, invented skills/entities, and job-history claims; unmatched suggestions must be honest gap closure or evidence positioning. JD requirement text is treated only as an untrusted requirement label and cannot justify claiming candidate experience. Grounding failures raise GapGroundingError with structured GroundingFailure list; Pipeline preserves prior artifact.gap_report, appends readable warnings and structured grounding failures (also persisted in generation_manifest.json). Updated gap_analysis skill prompt. Evidence: 14 new gap grounding tests covering invented skills/metrics/job-history, JD claim, escaping, prior-report preservation, manifest persistence; full offline selected suite 844 passed, 5 skipped, 57 deselected; Ruff, security guards, git diff --check pass.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Gap reports now require canonical evidence IDs for matched/partial items and reject invented skills, metrics, dates, job-history claims, and JD-text-as-evidence suggestions. Untrusted JD text is Markdown-escaped in reports. Grounding failures fail closed: prior validated gap report is preserved and structured failures plus warnings are recorded on the artifact and run manifest. Modified files: src/domain/models.py, src/domain/exceptions.py, src/domain/run.py, src/infra/gap_analysis.py, src/application/pipeline.py, src/infra/run_artifacts.py, skills/gap_analysis.md, tests/infra/test_gap_analysis_grounding.py, tests/infra/test_agent_skills.py, tests/integration/test_cli_full_workflow.py.
<!-- SECTION:FINAL_SUMMARY:END -->
