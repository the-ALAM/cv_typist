---
id: CVT-21
title: Enforce evidence-grounded LLM mutations and safe keyword handling
status: In Progress
assignee:
  - '@opencode'
created_date: '2026-07-21 00:55'
updated_date: '2026-08-31 22:28'
labels:
  - core
  - grounding
  - trust
  - keywords
dependencies:
  - CVT-19
references:
  - src/infra/grounding.py
  - src/infra/keyword_optimizer.py
  - src/infra/bullet_enhancer.py
  - src/infra/summary_writer.py
  - src/infra/cover_letter.py
  - src/infra/application_reviewer.py
documentation:
  - >-
    backlog/docs/plans/reliable-cv-generation/doc-7 -
    Reliable-CV-Generation-and-Continuous-Quality-Plan.md
  - skills/grounding.md
  - skills/keyword_optimizer.md
  - skills/application_reviewer.md
  - skills/03-writing-style.md
modified_files:
  - src/domain/grounding.py
  - src/infra/grounding.py
  - src/infra/keyword_optimizer.py
  - src/infra/bullet_enhancer.py
  - src/infra/summary_writer.py
  - src/infra/cover_letter.py
  - src/infra/application_reviewer.py
  - tests/infra/test_grounding.py
  - tests/infra/test_agent_skills.py
  - tests/infra/test_application_reviewer.py
priority: high
ordinal: 2000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Close trust gaps in every LLM-authored artifact. Candidate claims may only be selected rephrased or reordered from validated profile evidence. Missing JD terms without candidate evidence must remain gaps instead of being injected into skills or bullets.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 A missing JD keyword is added to candidate content only when an evidence map proves that the candidate has it
- [ ] #2 Unsupported skills technologies roles employers dates and metrics are rejected and retained as explicit gaps
- [ ] #3 Bullet rewrites preserve source facts and are traceable to an experience and source bullet
- [ ] #4 Summary and cover-letter claims reference validated candidate facts or evidence IDs
- [ ] #5 Grounding failure fails closed by preserving the prior validated content and recording a structured warning
- [ ] #6 Grounding outcomes are available to the run manifest and evaluation harness
- [ ] #7 Tests include adversarial unsupported-keyword metric date employer and role cases
- [ ] #8 Gap-report evidence and positioning suggestions pass the same grounding contract and never recommend implying absent experience
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Approved minimal execution plan — evidence-preserving LLM outputs

### Scope
Use the existing GroundingGuard rather than adding a new evidence-engine framework. The canonical factual source is `data/master.yaml`; approved submitted-application archives are secondary evidence. CLAUDE.md and generated/deprecated profile Markdown are never factual sources.

### Implementation
1. Add a small structured `GroundingFailure` domain model and `GenerationArtifact.grounding_failures` list.
2. Preserve the existing bullet enhancement grounding/fail-closed behavior and expose rejected rewrites as structured failures.
3. Validate generated summaries against selected/canonical evidence; ungrounded content falls back to an existing grounded summary or is omitted.
4. Validate candidate claims in structured cover-letter content; ungrounded paragraphs are omitted or replaced with a conservative grounded statement. Preserve separate company-claim verification behavior.
5. Validate reviewer Part A edits before applying them; reject ungrounded edits, preserve the original text, and record a warning/failure.
6. Require source experience IDs in mutable-agent prompt output where this is compatible with current response parsing, without changing public return types.
7. Add focused tests for invented metrics, technologies, employers, roles, and dates; prove fail-closed behavior and artifact failure recording.

### Constraints
- No new cross-cutting manager or framework.
- No new network behavior.
- Keep Hexagonal layer rule: application depends on ports/domain only.
- Use data/master.yaml plus approved archives only for factual grounding.

### Validation
Target grounding, bullet, summary, cover-letter, reviewer, and pipeline tests; full pytest; ruff for touched files.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Code inspection confirms the current grounding implementation and Wave 0 cover-letter context fix operate on the existing MasterExperience/ParsedJD contracts and do not require CVT-19's deterministic timeline implementation. CVT-19 remains a later enhancement to provenance-bearing derived facts, not an implementation blocker for CVT-21.
<!-- SECTION:NOTES:END -->
