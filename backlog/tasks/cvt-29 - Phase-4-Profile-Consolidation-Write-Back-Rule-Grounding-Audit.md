---
id: CVT-29
title: 'Phase 4: Profile Consolidation + Write-Back Rule + Grounding Audit'
status: In Progress
assignee:
  - alam
created_date: '2026-08-02 09:21'
updated_date: '2026-08-31 22:23'
labels:
  - phase-4
  - profile
  - consolidation
  - write-back
  - grounding
  - high-priority
dependencies: []
priority: high
ordinal: 33000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Correct Phase 4 to match the confirmed architecture: `data/master.yaml` is the sole source of truth for candidate facts. Human-readable profile Markdown is generated from YAML (or rendered as a read-only view), never independently edited or treated as a competing fact source. CLAUDE.md contains operational instructions only and must not contain candidate data. This task supersedes the earlier MD-SSOT wording, which conflicts with the confirmed requirement.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 data/master.yaml is the sole editable and canonical source of candidate facts
- [ ] #2 skills/01-candidate-profile.md is generated from data/master.yaml or replaced by a read-only rendered view and cannot diverge
- [ ] #3 CLAUDE.md contains operational guidance only and no candidate profile facts
- [ ] #4 Profile editing commands update data/master.yaml atomically and regenerate the Markdown view
- [ ] #5 Ingestion writes validated candidate facts to data/master.yaml
- [ ] #6 Grounding checks compare generated content only against data/master.yaml and approved submitted-application archives; they do not use CLAUDE.md
- [ ] #7 Source provenance is modeled in YAML for user-confirmed document-ingested and imported facts
- [ ] #8 Profile commands validate YAML schema before writing and have regression coverage
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Approved execution plan — master YAML as sole candidate-facts SSOT

### Target contract
- `data/master.yaml` is the only editable, canonical candidate-facts source and the real file remains gitignored because it contains candidate PII.
- A safe tracked example/schema may be committed, but never the real profile.
- `skills/01-candidate-profile.md` is an on-demand/generated read-only view, not grounding input and never an independently editable source.
- `CLAUDE.md` remains operational only.
- Grounding sources are canonical master YAML and approved submitted-application archives, never CLAUDE.md or candidate-profile Markdown.

### Data model
1. Keep `MasterExperience` compatible for existing consumers.
2. Add an envelope around master data: metadata + provenance map + `master_experience` payload.
3. Allowed provenance: `user_confirmed`, `document_ingest`, `imported`; legacy YAML without envelope loads with imported provenance.
4. Envelope edits preserve unrelated envelope fields.

### Implementation order
1. Add envelope/provenance models and validated YAML load/save helpers.
2. Rewrite `profile_loader.py` to load YAML envelopes and generate an on-demand Markdown projection.
3. Flip loader and CLI/API/Telegram defaults to `data/master.yaml`; retain deprecated Markdown input only during a compatibility window.
4. Rewrite `profile_editor.py` for same-filesystem atomic YAML edits (temporary file, validation, replace), provenance updates, and preservation of unrelated envelope fields.
5. Make ingestion write validated YAML envelopes with `document_ingest` provenance.
6. Change grounding to canonical YAML plus approved application archives only.
7. Add `profile-view`; make profile-edit YAML-backed; update operational instructions/documentation.
8. Keep the real `data/master.yaml` gitignored and verify no generated Markdown containing candidate PII is committed.

### Validation
Envelope/provenance/atomic-write tests; edit/ingest/grounding/profile-view integration tests; CLI/API/Telegram default-path tests; full suite; ruff; PII inspection.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Status correction: the implementation committed in 5d79204 made skills/01-candidate-profile.md the source and generated YAML at load time. That conflicts with the user-confirmed requirement that master YAML be the single source of truth and that CLAUDE.md contain no candidate facts. Keep this task In Progress until the direction is inverted and the old Markdown write-back path is removed or converted to a generated view.
<!-- SECTION:NOTES:END -->
