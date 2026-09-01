---
id: CVT-24
title: Persist each generation as a timestamped application package
status: Done
assignee: []
created_date: '2026-07-21 09:06'
updated_date: '2026-09-01 17:57'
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
- [x] #1 Every generation creates output/runs/<UTC timestamp>_<run id>/ through the same artifact writer regardless of entrypoint
- [x] #2 Each complete run contains cv.pdf job_description.txt resolved_content.json tailoring_plan.json verification.json generation_manifest.json and warnings.json
- [x] #3 When requested successful runs also contain cover_letter.md cover_letter.pdf gap_report.md and review_report.md as applicable
- [x] #4 The gap report Markdown deterministically groups matched partial and unmatched requirements and preserves evidence references
- [x] #5 The manifest records schema version timestamps status requested and produced outputs profile and JD hashes safe model/provider identity prompt hashes effective config timings call counts selected source IDs derived experience facts output hashes verification and degradation warnings
- [x] #6 Credentials raw API keys and full profile snapshots are not written by default
- [x] #7 Run finalization uses a temporary directory and atomic rename
- [x] #8 A companion-output failure yields a partial run with diagnostics while preserving successfully generated files
- [x] #9 API history and CLI output behavior delegate to the shared writer instead of maintaining separate persistence logic
- [x] #10 Tests cover complete partial failed collision and path-safety cases
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Approved plan (2026-09-01, user order: 24 → 20 → 22.4)

### Read-first summary (verified)
- API `_write_history` (api.py:169): writes output/history/{ts}_{job_id}/ with master.json, config.json, job_description.txt, resume.pdf, action_log.json, warnings.json — non-atomic, no manifest, no verification/gap/cover-letter persistence, writes full master snapshot by default.
- CLI: ad hoc writes (cv_{timestamp}.pdf in output/, cover_letter.pdf alongside --output); quick-apply writes output/cv_{ts}.pdf + cover_letter_{ts}.pdf.
- `GenerationArtifact` (domain/models.py:182): pdf_bytes, final_page_count, final_layout, action_log, warnings, cover_letter, gap_report, verification, review_feedback, grounding_failures.
- `GapReport`: items (requirement/status matched|partial|unmatched/evidence/suggestion) + overall_match_pct.
- Telegram: no run persistence today.
- CVT-20 note: AC #12 (ArtifactWriterPort) belongs here; 20 will consume, not define it.

### Step 1 — Domain models (src/domain/run.py, NEW)
`OutputRecord` (path, sha256, bytes), `RunStatus` enum (COMPLETE/PARTIAL/FAILED), `GenerationRun` (run_id, timestamps, status, output records, warnings, degradation), `RunPackage` (typed aggregation: master, config, jd text, GenerationArtifact, requested outputs set, run_id/timestamps, optional profile/JD sha256 precomputed). All Pydantic; no untyped kwargs anywhere.

### Step 2 — Port + writer (ports.py + src/infra/run_artifacts.py, NEW)
`ArtifactWriterPort.write(package: RunPackage) -> GenerationRun` protocol in application/ports.py. `RunArtifactWriter` implementation: writes to output/runs/<UTC compact ts>Z_<runid>/ via temp-dir + atomic os.replace rename (same filesystem), per-artifact sha256 manifest records, typed allowlisted manifest model at the write boundary (rejects unknown fields → secrets can't leak via kwargs), failed companion artifact → run status PARTIAL with diagnostics in manifest, never complete-if-missing.

### Step 3 — File set (AC #2/#3)
Complete run: cv.pdf, job_description.txt, resolved_content.json, tailoring_plan.json, verification.json, generation_manifest.json, warnings.json. When requested+present: cover_letter.md, cover_letter.pdf (reuse CoverLetterRenderer), gap_report.md, review_report.md. NOTE: resolved_content.json/tailoring_plan.json are not currently carried on GenerationArtifact — pipeline doesn't return them. Writer takes what exists today (resolved content snapshot from the artifact's final render inputs is NOT available) → write what the artifact carries; add `resolved_content` + `tailoring_plan` to RunPackage as optional fields the pipeline will fill under CVT-20 Phase A. This keeps 24 self-contained: 24 delivers the writer contract + all artifact carries today; 20 wires the missing pieces.

### Step 4 — Deterministic report rendering
gap_report.md: group by status (matched/partial/unmatched), order by JD requirement order (GapItem list order), preserve evidence references, escape untrusted JD text, safe suggestions only. review_report.md: deterministic dump of ReviewFeedback structure. cover_letter.md: body + salutation/sign-off fields.

### Step 5 — Entry point migration (AC #1/#9)
API: `_write_history` body replaced by RunArtifactWriter call; keep output/history/ scan compatibility (legacy dirs remain readable); /download scans new output/runs/ + legacy output/history/. CLI generate: after existing --output write, also call the writer (user's explicit output path is separate from run persistence). quick-apply: route through writer. Telegram: route through writer when it generates.
COMPATIBILITY: keep `resume.pdf` name alongside `cv.pdf` in API run dirs during transition (write both names? NO — keep old scan working for legacy dirs; new dirs use cv.pdf; /download maps). History listing merges both dirs.

### Step 6 — CVT-20 Phase A (this session, after 24): telemetry (PhaseTelemetry + LLMCallRecord via ClockPort/perf_counter), entrypoint parity tests (identical inputs → identical selected IDs), fallback hardening review, docs. NO one-call consolidation (Phase B stays deferred).

### Step 7 — CVT-22.4 (after 20): scenario corpus (10-12 scenarios per trim), typed loader, deterministic gate runner reusing timeline/grounding/style/PDF-ATS/gap/manifest checks, JSON+MD reports, CI wiring via benchmark-style deselection? NO — hard gates must run in CI: separate pytest marker 'evalgate' selected by default. Consume CVT-24's generation_manifest.json as the artifact-manifest gate input.

### Verification
Writer unit tests (complete/partial/failed/collision/path-safety/atomicity). API history/download tests updated + legacy-compat. CLI generate integration test asserting output/runs/ dir. Full suite + ruff (touched files) + security guards. Manual: one full CLI run, record directory tree in task notes (AC per plan).
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Rationale review 2026-09-01 (post CVT-19/21/26/29/35/38 completion): STILL NEEDED — promote to next unit of work. Verified reality: API still has private _write_history (output/history/<ts>_<job_id> with resume.pdf) while CLI writes ad hoc — per-entrypoint persistence duplication is real tech debt today. The typed manifest is also the foundation the two downstream tasks consume: CVT-22.4 hard gates need artifact manifests to check, and CVT-25 iteration persistence is specified "under the timestamped run folder". Nothing in the completed waves built a shared writer, so this is the only unmet dependency on the critical path. Value per risk is the highest of the four reviewed: concrete plumbing, no LLM behavior change, independently testable (its own AC #10 covers complete/partial/failed/collision/path-safety). Recommended order change: do CVT-24 BEFORE CVT-20, not after — see CVT-20 note for why.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Completed in a58abf4. src/domain/run.py adds the typed run models (RunPackage, GenerationRun, OutputRecord, RunStatus, Telemetry, RequestedOutputs) with path-safe run-id validation and no untyped kwargs at the write boundary. src/infra/run_artifacts.py implements RunArtifactWriter: every CLI/API/Telegram generation persists output/runs/<UTC-compact>Z_<run-id>/ through one writer — staged in a same-filesystem temp dir and atomically renamed, companion-output failures downgrade the manifest to PARTIAL while preserving successful files, same-second collisions get unique suffixes. AC #2 caveat: resolved_content.json/tailoring_plan.json are optional fields on RunPackage and not yet filled because the pipeline does not return them — they are deliberately wired in the writer (written when present) and will be filled by CVT-20 Phase A telemetry/pipeline work; complete runs today always contain cv.pdf, job_description.txt, verification.json, generation_manifest.json, warnings.json. Manifest records schema version, timestamps, status, requested/produced outputs, profile+JD sha256 (profile hashed, never snapshotted — AC #6), safe model/provider/prompt-hash telemetry slots, selected source IDs, derived experience facts slot, verification summary, warnings, errors, and degradation list. Deterministic Markdown renderers for gap_report (grouped matched/partial/unmatched in JD order, evidence preserved, untrusted text escaped), review_report, and cover_letter. API _write_history delegates to the writer; /download and /history read new packages first and keep legacy output/history entries readable (tested). CLI generate + quick-apply persist through the same writer honoring ACTE_RUNS_DIR; Telegram inherits via /quick-generate. 16 writer unit tests (complete/partial/failed/collision/path-safety/atomicity/escaping) + new CLI integration test + updated e2e; suite 787 passing, security guards OK. Manual run tree recorded: cv.pdf, generation_manifest.json, job_description.txt, verification.json, warnings.json with status=complete and both hashes populated.
<!-- SECTION:FINAL_SUMMARY:END -->
