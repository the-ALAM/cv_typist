---
id: CVT-29
title: 'Phase 4: Profile Consolidation + Write-Back Rule + Grounding Audit'
status: In Progress
assignee:
  - alam
created_date: '2026-08-02 09:21'
updated_date: '2026-08-02 16:42'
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
Consolidate profile into single source of truth: skills/01-candidate-profile.md as human-readable reference, master YAML as generation SSOT, CLAUDE.md as pointer. Implement write-back rule so confirmed facts persist across sessions. Grounding audit verifies against all three sources.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Single source of truth for user facts: skills/01-candidate-profile.md (markdown, structured sections)
- [ ] #2 Master YAML (data/master.yaml) remains canonical for generation pipeline — loader reads YAML, skill file is human-readable reference
- [ ] #3 CLAUDE.md Candidate Profile section deprecated → points to skills/01-candidate-profile.md
- [ ] #4 Write-back rule: when user confirms/corrects/supplies a fact in chat, update skills/01-candidate-profile.md AND data/master.yaml in same turn
- [ ] #5 Grounding audit in verification loop checks all 3 sources: 01-candidate-profile.md + master YAML + CLAUDE.md
- [ ] #6 Profile consistency warning if sources diverge (e.g., date mismatch between YAML and skill file)
- [ ] #7 Facts recorded with source tag: [source: master_yaml] / [source: user_confirmed] / [source: document_ingest]
- [ ] #8 CLI command --profile-edit to interactively edit profile with validation
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Adapted Scope (user-specified, SINGLE SSOT)

The original ACs assumed master.yaml canonical. User adapted to a SINGLE SSOT: `skills/01-candidate-profile.md` is the ONLY source of user facts; `data/master.yaml` is eliminated (generated in-memory at load time). ACs #2, #4, #6 are reinterpreted accordingly; #7's `[source: master_yaml]` becomes `[source: imported]`.

## Plan
1. Branch `feat/phase4-profile-consolidation` (done).
2. `skills/01-candidate-profile.md` — populated SSOT template: frontmatter (framework_version, updated) + sections Identity / Education / Experience / Skills / Projects / Certifications / Publications / Awards / Behavioral Profile / Career Goals / Target Sectors / Deal-Breakers (+ optional Configuration). Facts carry `[source: user_confirmed|document_ingest|imported]`. Content seeded from `data/master_example.yaml`.
3. `src/infra/profile_loader.py` — parse markdown → `CandidateProfile` dataclass (wraps `MasterExperience` + extended sections + `Fact`s + `sources` map + optional `TailoredConfig`). Provides `load_profile`, `parse_profile_text`, `save_profile` (round-trip), `profile_to_master`, `validate_profile` (returns warnings). Enforces source-tag vocabulary; facts default to `imported`.
4. `src/infra/loader.py` — `load_master(path)`: `.md` → delegates to `profile_loader` (generates MasterExperience at load); `.yaml/.json` → legacy path preserved. `save_master` with `.md` raises ConfigError (guide to editor). Add `default_profile_path()`.
5. `src/infra/profile_editor.py` + `profile-edit` CLI command in `cli.py` — interactive editor (list/show/set/add-skill/remove-skill/add-experience/remove-experience/validate/quit) + `--validate` + `--command` single-shot. Edits tag facts `user_confirmed`.
6. `CLAUDE.md` — new Candidate Profile (SSOT) section: pointer, write-back rule, source tags, grounding audit; update commands example to `--master skills/01-candidate-profile.md`.
7. `.gitignore` — `data/master.yaml` (generated cache).
8. `tests/infra/test_profile_loader.py` — parse round-trip, per-section, source tags, invalid-tag error, loader delegation, editor ops, validate_profile.
9. `uv run ruff check src/ tests/` + `uv run pytest`.
<!-- SECTION:PLAN:END -->
