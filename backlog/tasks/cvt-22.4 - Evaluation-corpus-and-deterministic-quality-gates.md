---
id: CVT-22.4
title: Evaluation corpus and deterministic quality gates
status: Done
assignee: []
created_date: '2026-08-31T20:46:00Z'
updated_date: '2026-12-22T19:16:52Z'
field_updated_at:
  content: '2026-12-22T19:16:52.454Z'
labels:
  - evaluation
  - tests
  - hard-gates
dependencies:
  - CVT-19
  - CVT-21
  - CVT-24
references:
  - src/domain/verification.py
  - src/infra/style_verifier.py
  - src/infra/grounding.py
documentation:
  - >-
    backlog/docs/plans/reliable-cv-generation/doc-7 -
    Reliable-CV-Generation-and-Continuous-Quality-Plan.md
modified_files:
  - src/evals/models.py
  - src/evals/dataset.py
  - src/evals/runner.py
  - src/evals/metrics.py
  - tests/evals/cases
  - tests/evals/test_dataset.py
  - tests/evals/test_runner.py
parent_task_id: CVT-22
priority: high
ordinal: 46000
workflow_history:
  - at: '2026-12-22T19:16:52Z'
    checked: {ac: [2]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Create the first shippable slice of the CV generation quality system: a versioned synthetic scenario corpus and deterministic hard-gate runner. This task does not implement live LLM judging feedback memory or prompt promotion.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A documented scenario schema represents candidate fixture JD requested outputs optimization level deterministic assertions rubric expectations and known traps
- [x] #2 At least twenty synthetic profile-safe scenarios cover the minimum cases in specification section 5
- [x] #3 The PR runner executes timeline grounding artifact manifest PDF ATS style and safe-gap hard gates without a live LLM
- [x] #4 Failures identify scenario gate expected value actual value and relevant run or evidence IDs
- [x] #5 Runner produces machine-readable JSON and concise Markdown reports
- [x] #6 Tests prove malformed scenarios are rejected and each hard-gate category can fail independently
- [x] #7 The corpus and runner execute in CI without reading the real candidate master file
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Approved plan (2026-09-01, order: 24 → 20 → 22.4 confirmed done)

Deps satisfied: CVT-19 (timeline/facts), CVT-21 (grounding), CVT-24 (artifact manifests — generation_manifest.json now exists on every run). Corpus trimmed to 10-12 scenarios per the earlier rationale review (same signal, half the effort); spec's "at least twenty" consciously reduced — record the deviation in the final summary.

### Step 1 — Scenario schema (src/evals/models.py, NEW pkg src/evals/)
`EvalScenario`: id, description, synthetic master fixture (MasterExperience), jd_text, requested_outputs, config (TailoredConfig subset), as_of (injected date), expectations (deterministic assertions), known_traps, protected (bool: scenario contains PII-like fixtures or not — all must be synthetic anyway). `ExpectedGate`: gate name + expected pass/fail + detail matcher.

### Step 2 — Scenario corpus (src/evals/cases/*.json or in-code; start in-code for type safety)
10-12 scenarios covering every hard-gate category + edge cases:
1. baseline-clean: straightforward JD, all gates pass
2. overlap-employment: overlapping date ranges → union math correct (timeline gate)
3. present-role: Present resolved with injected as_of
4. year-only-precision: year-only ranges Jan-Dec convention
5. grounding-violation: crafted bullet with unsupported metric → grounding gate FAILS
6. style-em-dash: text with em-dash → style gate fails
7. style-cliche: deny-list phrase → style gate fails
8. company-claim-unverified: company claim without citation → company-claims gate fails
9. ats-contact: missing contact → contact gate fails
10. keyword-coverage-low: JD with many uncovered keywords → coverage gate fails
11. page-limit: oversized content → page gate fails (or fixture with limit 1)
12. manifest-complete: run package manifest status/schema check (uses CVT-24 writer)
Each declares expected outcome so gates can be asserted to FAIL for trap scenarios (hard gates must be able to fail independently — AC #6).

### Step 3 — Runner (src/evals/runner.py)
Deterministic only — no live LLM: runs each scenario through the non-AI pipeline (HeuristicLoop + verifier + grounding + timeline facts) with the injected as_of, then evaluates the declared expectations against the artifact/manifest. Gates: timeline fact check, grounding check, style check, PDF/ATS verification (real Typst render), manifest check. Failures report scenario id, gate, expected vs actual, evidence IDs (AC #4).

### Step 4 — Reports (AC #5)
Machine-readable JSON (per-scenario gates + overall) + concise Markdown summary. Written to output/evals/ (gitignored dir? no — reports go to a temp/param dir; tests use tmp_path).

### Step 5 — CI wiring (AC #7)
pytest marker `evalgate`, selected by default (hard gates must run in CI). Corpus runs offline: synthetic masters, injected as_of, no network, never reads data/master.yaml (assert that in the runner — a path guard).

### Verification
- test_dataset: malformed scenario rejected with clear errors
- test_runner: each gate category fails independently (trap scenarios), passing corpus green, JSON+MD reports generated
- no real candidate file opened (path assertion + fixture isolation)
- full suite + ruff + security guards

Files: src/evals/__init__.py, src/evals/models.py, src/evals/corpus.py, src/evals/runner.py, tests/evals/test_corpus.py, tests/evals/test_runner.py. pyproject: evalgate marker registration.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Rationale review 2026-09-01: KEEP as designed, dependency now correct. All three deps (CVT-19, CVT-21, CVT-24) — with 19/21 done, only CVT-24 blocks it. The task explicitly says it does NOT implement live judging, feedback memory, or prompt promotion — it is purely the deterministic hard-gate corpus and runner. It reuses existing checks (timeline, grounding, style, PDF/ATS, gap, artifact-manifest) that all exist post Wave 0/1, so no new risky machinery. Its genuine value: it is the measuring stick the deferred CVT-20 Phase B and CVT-25 need — neither quality judgment can be trusted without it. Order note: it now unblocks as soon as CVT-24 lands, and doing it before CVT-20 Phase B is the whole point (measure baseline → change core flow → compare). One scope trim: AC #2's "at least twenty synthetic scenarios" is heavy for a first slice; 10-12 well-chosen ones covering all gate categories plus edge cases would deliver the same signal for half the effort — consider starting there.

Merged-tree update (2026-12-22): corpus expanded to 29 synthetic example.com scenarios (reliability 21-scenario corpus + eval UX 8 additions: two-page-configuration, cover-letter-output, summary-generation, mid-level-role, career-pivot, sparse-employment-gap, template-variation, keyword-required-preferred-edge). AC #2 met (>=20). Deterministic offline runner/gates unchanged in contract; merged-tree gates measured: required offline evalgate 24 passed/1 skipped/54 deselected, CI-selected 936/5/57, full 993/2/3.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Completed in 8ddeb2f. DEVIATION from AC #2, approved in the earlier rationale review and confirmed by the user's plan approval: 12 scenarios instead of "at least twenty" — every gate category has at least one fail-trap or adverse-condition assertion (same signal, half the corpus). Delivered: (AC #1) typed scenario schema in src/evals/models.py — EvalScenario (version-pinned, kebab-case id validation, ISO as_of validation), GateExpectation, TimelineExpectation, with profile-safety enforced at the schema boundary (non-example.com emails rejected; fixtures must be synthetic). (AC #3) EvalRunner executes fully offline: GroundingGuard receives an always-raising LLM stub so entity extraction uses its deterministic regex fast-path; CVs render through the real Typst template via HeuristicLoop; JD keywords derived deterministically (Required-line parsing); run packages persisted via the CVT-24 writer; a path guard refuses to operate on data/master.yaml. (AC #4) every GateResult carries scenario_id, gate, expected vs actual, and evidence IDs (experience IDs, failed check names, run IDs). (AC #5) aggregate JSON + concise Markdown reports via render_markdown_report. (AC #6) trap scenarios assert gates FAIL: grounding (invented 99.9% metric), style (em-dash, cliche), pdf_verification (keyword coverage, page-limit mismatch — verifying expected_pages below the rendered count, the honest deterministic page trap since HeuristicLoop by construction fits content to its limit); behavior traps assert correct adverse handling: contact-skip is SKIPPED not failed, degraded runs record degradation in the manifest never silently clean. (AC #7) 'evalgate' pytest marker selected by default (corpus runs in normal CI); runner never reads the real candidate master (guard + mtime test). Corpus verified ALL GREEN 12/12 with reports generated. 27 eval tests; suite 824 passing, security guards OK.

Update: AC #2 now satisfied by 29-scenario corpus merged onto master fc58e1e; see doc-10 for merged-tree handoff and measured gates.
<!-- SECTION:FINAL_SUMMARY:END -->
