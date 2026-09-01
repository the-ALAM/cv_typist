---
id: CVT-24
title: Persist each generation as a timestamped application package
status: To Do
assignee: []
created_date: '2026-07-21 09:06'
updated_date: '2026-09-01 13:47'
labels:
  - core
  - artifacts
  - output
  - reproducibility
dependencies:
  - CVT-19
  - CVT-20
references:
  - 'src/entrypoints/api.py::_write_history'
  - 'src/entrypoints/cli.py::_render_cover_letter_pdf'
  - 'src/domain/models.py::GenerationArtifact'
documentation:
  - >-
    backlog/docs/plans/reliable-cv-generation/doc-7 -
    Reliable-CV-Generation-and-Continuous-Quality-Plan.md
  - docs/system-features.md
modified_files:
  - src/domain/run.py
  - src/application/ports.py
  - src/infra/run_artifacts.py
  - src/entrypoints/api.py
  - src/entrypoints/cli.py
  - tests/infra/test_run_artifacts.py
  - tests/integration/test_generation_artifacts.py
priority: high
ordinal: 4000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Use one shared artifact writer so every CLI API or Telegram generation produces an atomic timestamped run directory with the CV requested companion documents human-readable reports and a reproducibility manifest. Partial failures must remain diagnosable rather than looking complete.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Every generation creates output/runs/<UTC timestamp>_<run id>/ through the same artifact writer regardless of entrypoint
- [ ] #2 Each complete run contains cv.pdf job_description.txt resolved_content.json tailoring_plan.json verification.json generation_manifest.json and warnings.json
- [ ] #3 When requested successful runs also contain cover_letter.md cover_letter.pdf gap_report.md and review_report.md as applicable
- [ ] #4 The gap report Markdown deterministically groups matched partial and unmatched requirements and preserves evidence references
- [ ] #5 The manifest records schema version timestamps status requested and produced outputs profile and JD hashes safe model/provider identity prompt hashes effective config timings call counts selected source IDs derived experience facts output hashes verification and degradation warnings
- [ ] #6 Credentials raw API keys and full profile snapshots are not written by default
- [ ] #7 Run finalization uses a temporary directory and atomic rename
- [ ] #8 A companion-output failure yields a partial run with diagnostics while preserving successfully generated files
- [ ] #9 API history and CLI output behavior delegate to the shared writer instead of maintaining separate persistence logic
- [ ] #10 Tests cover complete partial failed collision and path-safety cases
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Read first
Read specification section 3 and Phase C. Inspect API `_write_history`, CLI cover-letter rendering, `GenerationArtifact`, and existing history scanning before designing the migration.

## Implementation approach
1. Add run/manifest domain models with explicit schema version, status, artifact records, hashes, telemetry, derived facts, and safe provider metadata.
2. Add `ArtifactWriterPort`; implement it in `src/infra/run_artifacts.py`.
3. Use UTC compact timestamp `YYYYMMDDTHHMMSSZ` plus a collision-resistant run ID. Write under a same-filesystem temporary directory and atomically rename at finalization.
4. Extend the generation result so the writer receives final `ResolvedContent`, tailoring plan, verification, review feedback, optimizer iterations, warnings, and requested output set.
5. Render `gap_report.md` deterministically from structured `GapReport`. Group by status, order by JD priority, retain evidence IDs, escape untrusted content, and include safe positioning suggestions only.
6. Render `cover_letter.md` and `review_report.md` deterministically; reuse existing cover-letter PDF rendering.
7. Replace API `_write_history` and CLI ad hoc writes with the shared port. Adapt history/download scanning to the new manifest while preserving compatibility with old `output/history` entries if practical.
8. For partial/failed runs, preserve diagnostics and status in the manifest. Never label a directory complete when requested artifacts are missing.
9. Add file hash and path safety tests. Ensure profile snapshots are opt-in and no secrets are serialized.

## Verification
Run artifact unit tests, API history/download tests, CLI generation tests, and an end-to-end standard run requesting all artifacts. Inspect the resulting directory manually once and record its tree in task notes.

## Risks
The existing API expects `resume.pdf`; the new contract uses `cv.pdf`. Provide a compatibility mapping or coordinated endpoint update. Avoid cross-filesystem atomic moves. Do not persist sensitive raw profile content by default.

Define `GenerationManifest`, `OutputRecord`, and telemetry references in `src/domain/run.py` using the skeleton in the linked specification. Define `ArtifactWriterPort.write(package: RunPackage) -> GenerationRun`; do not use untyped arbitrary kwargs.

Enforce secret safety with an allowlisted typed manifest model at the write boundary. Add a migration/compatibility test for legacy `output/history` entries and a manifest schema-version test.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Rationale review 2026-09-01 (post CVT-19/21/26/29/35/38 completion): STILL NEEDED — promote to next unit of work. Verified reality: API still has private _write_history (output/history/<ts>_<job_id> with resume.pdf) while CLI writes ad hoc — per-entrypoint persistence duplication is real tech debt today. The typed manifest is also the foundation the two downstream tasks consume: CVT-22.4 hard gates need artifact manifests to check, and CVT-25 iteration persistence is specified "under the timestamped run folder". Nothing in the completed waves built a shared writer, so this is the only unmet dependency on the critical path. Value per risk is the highest of the four reviewed: concrete plumbing, no LLM behavior change, independently testable (its own AC #10 covers complete/partial/failed/collision/path-safety). Recommended order change: do CVT-24 BEFORE CVT-20, not after — see CVT-20 note for why.
<!-- SECTION:NOTES:END -->
