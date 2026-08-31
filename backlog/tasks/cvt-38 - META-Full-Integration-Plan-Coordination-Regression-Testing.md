---
id: CVT-38
title: 'META: Full Integration Plan Coordination + Regression Testing'
status: In Progress
assignee:
  - '@opencode'
created_date: '2026-08-02 09:24'
updated_date: '2026-08-31 22:28'
labels:
  - meta
  - integration
  - coordination
  - high-priority
dependencies: []
priority: high
ordinal: 42000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Master integration task: coordinate all phases, ensure cv_typist strengths preserved (Typst, hexagonal arch, immutable state, API/Telegram, agent skills), ai-job-search features integrated without LaTeX/Danish coupling. End-to-end workflow tested.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 All Phase 1-12 tasks created and linked with dependencies
- [x] #2 Integration test: full workflow /apply-equivalent runs: evaluate → draft CV → draft cover letter → review → verify PDF → present
- [x] #3 Regression tests: existing CLI, API, Telegram bot, HeuristicLoop, AgenticLoop all pass
- [x] #4 Documentation updated: CLAUDE.md, README.md, SETUP.md reflect new features
- [ ] #5 Performance: verification loop adds <30s to generation (pdftotext optional), reviewer agent adds <60s
- [x] #6 Security: all new code passes security_guards.py CI checks
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Approved parallel execution plan — stabilize then fan out

### Operating model
One coordinator owns the current dirty tree, Backlog reconciliation, quality gates, selective staging, integration, and conflict resolution. Write-capable task agents operate only after stabilization, each in a dedicated branch/worktree with explicit file ownership. Read-only reviewers may run in parallel. No agent pushes or opens a PR unless separately requested.

### Wave 0 — stabilize the dirty tree
1. Reconcile task metadata and plans: keep CVT-26/CVT-29/CVT-21 In Progress; remove CVT-19 from CVT-21 only after code inspection confirms independence; archive CVT-39 as a duplicate after preserving any unique criteria; correct CVT-29 so real `data/master.yaml` remains gitignored; keep CVT-22.4 blocked on CVT-19/CVT-21/CVT-24.
2. Exclude `.codegraph/daemon.pid`, candidate PII, credentials, generated candidate facts, and the real master profile from commits.
3. Run parallel read-only audits for CVT-29 YAML SSOT, CVT-26 ATS contacts, CVT-21 cover-letter grounding, outcome date determinism, and security/privacy.
4. Fix CVT-21 at the production contract: distinguish candidate claims (candidate evidence required), JD-derived role/company terms (JD evidence allowed), external company facts (verified citation or placeholder required), and ordinary connective/motivational prose (must not be rejected as candidate facts). Fake-router support is test infrastructure only.
5. Make the outcome threshold test deterministic through an injected/fixed reference date where practical.
6. Run focused tests, full mocked workflow, full pytest, ruff, security guards, and PII/secrets inspection.
7. Separate approved work into atomic commits for CVT-26, CVT-29, profile docs, provider docs, CVT-21, and outcome test determinism. Backlog state is handled consistently as project-management history and never mixed accidentally.

### Wave 1 — isolated worktrees from one green baseline
- CVT-19: injected `as_of`, normalized intervals, overlap-safe employment union, provenance/precision/warnings, and derived-fact wiring. Own fact/date models and tests; avoid broad orchestration.
- CVT-35: official-source-only company research, bounded/sanitized fetching, citation provenance, JD-vs-research evidence separation, graceful offline fallback. Branch only after CVT-21 lands.
- CVT-38: reproducible pdftotext and local reviewer measurements with environment/model/warmth/sample/percentile metadata; no live-model CI requirement.

### Later dependency waves
1. CVT-20 unified `GenerateApplicationPackage` use case after CVT-19 and CVT-21.
2. CVT-24 atomic timestamped package writer after CVT-20, with compatibility path decision.
3. Parallel CVT-22.4 hard-gate corpus and CVT-23 Telegram parity after their dependencies.
4. CVT-34 only after YAML/grounding/research/unified generation contracts stabilize; CVT-25 only after package persistence and hard gates.

### Integration and completion policy
Merge in dependency order through the coordinator. If a task agent needs another lane's owned file it must stop and report. Every agent reads its task/spec, records its plan, runs focused tests and lint, requests specialist review, and reports files, criteria, commands/results, risks, and commit hash. No task is marked Done without required verification.

### Commit discipline confirmed
The coordinator must preserve all previously completed work by selectively staging it into the approved task-scoped commits. Each subsequent phase/unit of work must also end in its own reviewed, verified commit before integration. Never use broad staging; inspect status/diff/log before every commit and exclude runtime artifacts, secrets, real profile data, and generated candidate PII.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Integration coordination validation completed: full mocked CLI workflow test exercises evaluate → draft CV → cover letter → reviewer → PDF verification and passes; integration suite has 47 passing tests; full suite reached 640 passing tests; `security_guards.py` passes; documentation and .memory were updated. AC #5 remains open: current coverage bounds the mocked E2E flow (<120 seconds), but it does not yet separately benchmark real-provider reviewer time (<60s) and verification overhead (<30s).
<!-- SECTION:NOTES:END -->
