---
id: CVT-25
title: Add optional adversarial critic defender reviser optimization skill
status: In Progress
assignee:
  - Sisyphus-Junior
created_date: '2026-07-21 09:06'
updated_date: '2026-09-02 00:53'
labels:
  - agent
  - skill
  - optimization
  - quality
dependencies:
  - CVT-20
  - CVT-21
  - CVT-24
  - CVT-22.1
references:
  - src/infra/application_reviewer.py
  - src/domain/review.py
  - src/application/pipeline.py
  - src/application/agentic_loop.py
documentation:
  - >-
    backlog/docs/plans/reliable-cv-generation/doc-7 -
    Reliable-CV-Generation-and-Continuous-Quality-Plan.md
  - skills/application_reviewer.md
  - skills/grounding.md
  - skills/03-writing-style.md
modified_files:
  - skills/application_optimizer.md
  - src/domain/optimization.py
  - src/domain/application.py
  - src/application/ports.py
  - src/application/pipeline.py
  - src/infra/application_optimizer.py
  - tests/infra/test_application_optimizer.py
  - tests/application/test_optimization_flow.py
priority: medium
ordinal: 6000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Add a bounded optional application optimizer that critiques defends and revises a standard grounded draft for one JD without becoming myopic. It must keep the best verified draft and preserve standard output on failure or regression. This is an enhancement mode not a replacement for the default LLM-assisted workflow.

**Note:** Decoupled from CVT-22.1 on 2026-09-02. The live runner's judge doesn't need the adversarial critic. CVT-25 is now sequenced as step 2 in the eval flywheel plan — after CVT-22.1 (live comparison) and before CVT-22.3 (learning proposals). Rationale: the optimizer needs the measuring stick (CVT-22.4 corpus + CVT-22.1 live comparison) to validate its quality claims.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Optimize mode starts from the completed standard draft and never replaces the default workflow
- [x] #2 Each iteration produces a structured critique defense accepted and rejected findings and a minimal revision patch with source evidence
- [x] #3 The rubric separately assesses requirement coverage evidence specificity grounding ordering career narrative breadth versus myopia writing quality ATS readability and layout
- [x] #4 The defender rejects criticism that would cause unsupported claims keyword stuffing false specificity chronology loss or harmful narrowing
- [x] #5 Only validated accepted edits are applied and every changed draft passes grounding style and PDF verification gates
- [x] #6 The optimizer stops on no high-impact accepted edits regression iteration limit or time budget
- [x] #7 The best verified draft is retained instead of blindly returning the final iteration
- [x] #8 Default limits are at most two revision iterations and 120 seconds total and remain configurable
- [x] #9 Failure timeout or invalid output preserves the standard draft and records degradation
- [x] #10 Iteration artifacts and metrics are persisted under the timestamped run folder
- [ ] #11 CLI API and Telegram can request optimize mode through the shared optimization-level contract
- [x] #12 Tests cover convergence regression oscillation harmful critic advice invalid patches timeouts and fallback
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Read first
Read specification sections 2.4, 2.5, Phase E, and evaluation hard gates. Review `ApplicationReviewer` and its structured edit machinery; reuse concepts where they fit, but do not overload the layout `AgenticLoop`.

## Skill contract
Create `skills/application_optimizer.md` following `skills/README.md`: Purpose, security posture, `## System Prompt`, output schema, stopping rules, and error handling. The runtime loader must consume this skill prompt.

## Implementation approach
1. Define domain models for rubric dimensions, cited findings, defense decisions, accepted/rejected edits, iteration result, and best-draft selection.
2. Add `ApplicationOptimizerPort` and an implementation. A single completion may simulate critic/defender/reviser roles if schema reliability and evaluation support it; otherwise use separate calls with a hard budget. Keep this configurable.
3. Critic receives the standard draft, JD contract, tailoring plan, derived facts, and minimal source evidence. It cites exact targets and source IDs.
4. Defender challenges each finding for grounding, keyword stuffing, false precision, career breadth, chronology, and overfitting. It cannot introduce new edits.
5. Reviser emits only minimal structured patches for accepted findings. Apply patches deterministically and reject ambiguous/multi-match edits.
6. Run grounding and style checks before rendering; render and verify only changed candidates. Compare multidimensional metrics and retain the best verified candidate. Hard-gate failure always loses.
7. Persist each iteration through the artifact writer with content hashes and reasons for rejected edits.
8. Expose only `optimization_level=optimize` plus optional advanced budgets; do not add divergent generation endpoints.
9. Add mocked contract tests and live LM Studio smoke scenarios. Use an independent or human-calibrated judge signal when assessing quality.

## Verification
Run optimizer tests, grounding/style/verifier tests, standard-mode regression tests, and pairwise baseline-versus-optimize live evals. Report cases where optimize mode correctly declines to change the draft.

## Risks
A single scalar score is gameable; preserve dimensions and hard gates. The same model must not be the sole generator and judge. Avoid infinite oscillation by hashing drafts and stopping on repeats.

Decision gate: measure one-call multi-role contract parse success on the live evaluation corpus. Use one call only if it meets a predeclared reliability threshold recorded in task notes; otherwise use separate bounded role calls. Test both branches.

Core implementation session scope: domain optimization models, shared optimization_level contract, application optimizer port, post-review Pipeline hook, infra critic/defender/reviser adapter, runtime skill, and mocked tests. Entrypoint exposure remains deferred by assignment.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Core implementation completed. Added strict frozen optimizer domain contracts, shared OptimizationLevel enum, ApplicationOptimizerPort, skill-loaded critic/defender/reviser adapter, deterministic citation/unique-match patching, grounding/style/PDF gates, bounded stopping and best-draft retention, post-review Pipeline hook, tailoring-plan optimizer summary, and mocked scenario coverage. Entry-point wiring remains intentionally deferred. Verification: 106 application+optimizer tests passed; 589 domain/infra/phase tests passed with 9 integration tests deselected; owned-file Ruff clean; security_guards OK; manual driver confirmed skill prompt loading, 2/120 defaults, and forbidden defender edit payload rejection. Full `tests/ -x -q --ignore=tests/benchmarks` was attempted twice but stalled in existing `tests/e2e/test_phase1.py` beyond 10 minutes. basedpyright/LSP unavailable in environment.
<!-- SECTION:NOTES:END -->

## Comments

<!-- COMMENTS:BEGIN -->
author: Sisyphus-Junior
created: 2026-09-02 00:53
---
Core-only handoff: AC #11 is not checked because CLI/API/Telegram exposure belongs to the later entrypoint agent per assignment. The shared `optimization_level` config field already exists and the pipeline contract now consumes it.
---
<!-- COMMENTS:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Implemented the CVT-25 optimizer core as an optional post-standard-workflow pass. Added typed optimizer models, port, skill contract, bounded infra implementation, hard verification gates, deterministic patch application, best-draft retention, iteration persistence, pipeline integration, and mocked regression/scenario tests. Standard mode remains unchanged and degraded/failed optimization preserves the completed standard artifact. AC #11 remains deferred to the entrypoint agent. Verified with 106 focused tests, 589 broad non-integration tests, Ruff, security guards, and a manual contract driver; the monolithic full suite stalled in a pre-existing Phase 1 E2E test.
<!-- SECTION:FINAL_SUMMARY:END -->
