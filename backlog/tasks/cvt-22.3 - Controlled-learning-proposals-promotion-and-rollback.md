---
id: CVT-22.3
title: Controlled learning proposals promotion and rollback
status: Done
assignee:
  - Sisyphus-Junior
created_date: '2026-08-31 20:46'
updated_date: '2026-09-02 02:57'
labels:
  - learning
  - promotion
  - rollback
dependencies:
  - CVT-22.1
  - CVT-22.2
references:
  - skills/README.md
documentation:
  - >-
    backlog/docs/plans/reliable-cv-generation/doc-7 -
    Reliable-CV-Generation-and-Continuous-Quality-Plan.md
modified_files:
  - src/evals/learning.py
  - src/evals/promotion.py
  - src/evals/versions.py
  - src/evals/report.py
  - tests/evals/test_learning.py
  - tests/evals/test_promotion.py
parent_task_id: CVT-22
priority: medium
ordinal: 45000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Turn clusters of repeated evaluation failures into versioned improvement proposals and evaluate them in shadow mode. Promotion requires hard gates aggregate quality gain protected-scenario tolerance and explicit human approval; rollback must be operational and auditable.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Failures are classified into date fact grounding selection/order copy layout interface persistence provider and timeout categories
- [x] #2 Improvement proposals cite supporting run IDs and identify the affected code skill prompt rubric or config
- [x] #3 Candidate versions run in shadow mode without replacing user-visible production output
- [x] #4 Promotion is blocked when any hard gate fails aggregate quality does not improve or a protected scenario exceeds regression tolerance
- [x] #5 Promotion requires explicit human approval and records old and new version hashes
- [x] #6 Rollback restores the prior active version and subsequent generation manifests record that version
- [x] #7 Tests cover blocked promotion approved promotion interrupted promotion rollback and repeated rollback
- [x] #8 Proposal and promotion reports include evidence regressions and a clear recommended decision
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Read first
Read specification Failure Loop and consume reports/events from CVT-22.1 and CVT-22.2.

## Implementation
1. Classify and cluster repeated failures with supporting run IDs.
2. Produce immutable versioned improvement proposals naming affected prompt/skill/code/config.
3. Execute candidate versions in shadow mode through the established evaluation runner.
4. Gate promotion on hard gates aggregate gain protected-scenario tolerance and explicit approval.
5. Record active/previous version hashes and implement rollback.
6. Ensure manifests record promoted or rolled-back versions.

## Verification
Test blocked approved interrupted and repeated promotions plus operational rollback where the next generation uses the restored version.

## Executed details
Implemented typed deterministic failure records/categories and repeated clustering; immutable draft proposals; an integrity-protected file-backed version registry with append-only intent/promotion/rollback audit; isolated shadow-runner injection; promotion decisions over hard gates, W/L/T and protected scenario score deltas; explicit human approval; interruption recovery preserving the prior active version; idempotent rollback; manifest-ready active version hash query; and Markdown/JSON control-plane reports.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Execution resumed on feat/eval-flywheel. Existing approved plan and file ownership constraints from the task handoff are being followed.

Verification: `uv run pytest tests/evals/ -v` passed 69 tests; `uv run ruff check src/evals/ tests/evals/` passed; `python3 tools/security_guards.py` returned OK; manual library driver completed register -> decision -> human-approved promotion -> report -> rollback. LSP diagnostics could not run because basedpyright is not installed and prior installation was declined.

Manifest integration ownership note: `PromotionManager.current_active_versions()` returns manifest-ready restored/promoted hashes. `src/infra/run_artifacts.py` was intentionally not edited per file ownership; its writer must consume this query in the entrypoint/writer integration slice. `output/evals/` is already ignored by `.gitignore`, so no ignore update is needed.

No domain exception was added because this task prohibited editing `src/domain/exceptions.py`; local `ApprovalRequiredError` and `InterruptedPromotionError` provide typed control-plane failures consistent with wave-1 precedent.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Implemented the controlled-learning control plane for CVT-22.3. Failures are deterministically classified into all ten required categories, repeated observations become evidence-citing immutable proposals, and proposals remain draft-only until an isolated shadow evaluation passes hard gates, aggregate W/L/T improvement, protected-scenario tolerance, and explicit human approval.

Added an integrity-checked JSON version registry and append-only JSONL audit trail. Promotion writes durable intent first, records old/new hashes, flips only active metadata, and detects interrupted finalization while preserving the old active version on reload. Rollback restores the prior version and is idempotent. `current_active_versions()` exposes promoted/restored hashes for generation-manifest integration without violating this task's file ownership.

Extended live reporting without changing existing public functions. Proposal and promotion reports support Markdown and JSON and include run IDs, clusters, hard gates, regressions, W/L/T, protected outcomes, evidence, and a clear recommendation.

Verification: 69 eval tests passed, Ruff passed, security guards passed, and a manual end-to-end library flow passed. basedpyright LSP diagnostics were unavailable because the server is not installed.
<!-- SECTION:FINAL_SUMMARY:END -->
