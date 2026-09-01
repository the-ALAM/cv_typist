---
id: CVT-25
title: Add optional adversarial critic defender reviser optimization skill
status: To Do
assignee: []
created_date: '2026-07-21 09:06'
updated_date: '2026-09-01 23:24'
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
  - src/application/ports.py
  - src/infra/application_optimizer.py
  - src/application/generate_application.py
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
- [ ] #1 Optimize mode starts from the completed standard draft and never replaces the default workflow
- [ ] #2 Each iteration produces a structured critique defense accepted and rejected findings and a minimal revision patch with source evidence
- [ ] #3 The rubric separately assesses requirement coverage evidence specificity grounding ordering career narrative breadth versus myopia writing quality ATS readability and layout
- [ ] #4 The defender rejects criticism that would cause unsupported claims keyword stuffing false specificity chronology loss or harmful narrowing
- [ ] #5 Only validated accepted edits are applied and every changed draft passes grounding style and PDF verification gates
- [ ] #6 The optimizer stops on no high-impact accepted edits regression iteration limit or time budget
- [ ] #7 The best verified draft is retained instead of blindly returning the final iteration
- [ ] #8 Default limits are at most two revision iterations and 120 seconds total and remain configurable
- [ ] #9 Failure timeout or invalid output preserves the standard draft and records degradation
- [ ] #10 Iteration artifacts and metrics are persisted under the timestamped run folder
- [ ] #11 CLI API and Telegram can request optimize mode through the shared optimization-level contract
- [ ] #12 Tests cover convergence regression oscillation harmful critic advice invalid patches timeouts and fallback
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
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Rationale review 2026-09-01: KEEP but PARK — optional enhancement, correctly gated last. Deps (CVT-20, CVT-21, CVT-24) exist precisely to prevent the optimizer from becoming a parallel generation path; the completed waves did not build this, so nothing changed. Reality check: the pipeline already HAS a reviewer loop (drafter → reviewer → apply Part A edits → re-render → verify, in Pipeline.run) — so a naive read of CVT-25 suggests a third optimization layer on top of draft → review. Is that worth it? Arguments for: the reviewer applies safe small fixes (Part A) but doesn't iterate on quality dimensions like coverage/breadth/myopia; a critic/defender/reviser loop is a different, bounded, optional mode. Arguments against: each optimizer iteration costs 1-3 LLM calls and the live benchmark shows ~13.6s/call — 2 iterations ≈ 30-60s+ on top of an already 60-90s specialist run; without the CVT-22.4 corpus there is no trustworthy "best draft" selection signal; and the same-model-judge problem (critic = generator model) is a real quality risk, explicitly flagged in the task's own risks. Verdict: park it until both CVT-22.4 (measuring stick) and CVT-20's consolidation exist. Do NOT let it jump the queue ahead of CVT-24 or CVT-22.4.
<!-- SECTION:NOTES:END -->
