---
id: CVT-29
title: 'Phase 4: Profile Consolidation + Write-Back Rule + Grounding Audit'
status: Done
assignee:
  - alam
created_date: '2026-08-02 09:21'
updated_date: '2026-09-01 13:15'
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
- [x] #1 data/master.yaml is the sole editable and canonical source of candidate facts
- [x] #2 skills/01-candidate-profile.md is generated from data/master.yaml or replaced by a read-only rendered view and cannot diverge
- [x] #3 CLAUDE.md contains operational guidance only and no candidate profile facts
- [x] #4 Profile editing commands update data/master.yaml atomically and regenerate the Markdown view
- [x] #5 Ingestion writes validated candidate facts to data/master.yaml
- [x] #6 Grounding checks compare generated content only against data/master.yaml and approved submitted-application archives; they do not use CLAUDE.md
- [x] #7 Source provenance is modeled in YAML for user-confirmed document-ingested and imported facts
- [x] #8 Profile commands validate YAML schema before writing and have regression coverage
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

Wave 0 stabilization committed in 00841d9: MasterEnvelope + master_yaml.py atomic envelope persistence, loader defaulting to data/master.yaml, ProfileEditor envelope-preserving atomic edits, save_master rerouted through the envelope writer (no longer strips metadata/provenance), CLI/API/Telegram defaults flipped, ingest writing document_ingest provenance, tracked skills/01-candidate-profile.md replaced with a PII-free placeholder (generated views stay in ignored output paths), real data/master.yaml kept gitignored. Reviewer audit finding: edit-master/Telegram previously bypassed the envelope writer and could destroy envelope fields - fixed by the save_master rerouting. Remaining known gap tracked for follow-up: API /ingest returns bare MasterExperience without envelope/provenance (CVT-29 AC #5 partially covered by CLI ingest); API request-body explicit master overrides remain intentional.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
All 8 ACs complete. Wave 0 (00841d9) established data/master.yaml as the sole editable canonical source with MasterEnvelope persistence (metadata + provenance + payload), atomic envelope-preserving edits, envelope-aware profile-editor/save_master rerouting, CLI/API/Telegram default flips, and a PII-free tracked placeholder for skills/01-candidate-profile.md with the real master gitignored. Final AC #5 closed in adb3d47: build_ingest_envelope() extracted into master_yaml so CLI and API share one provenance-building path; API /ingest now returns the full envelope contract (payload, experience_count, document_ingest provenance, written_to) and gains opt-in write_to_master which atomically merges into the canonical master while preserving created metadata — default remains parse-only so an API call can never silently overwrite the profile. Also fixed a latent F821 (LiteLLMClient missing module-level import in _get_pipeline, would have crashed the first default-pipeline build). 4 new e2e tests; full suite 769 passing, security guards OK.
<!-- SECTION:FINAL_SUMMARY:END -->
