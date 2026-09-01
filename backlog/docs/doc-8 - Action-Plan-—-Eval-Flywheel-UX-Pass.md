---
id: doc-8
title: Action Plan — Eval Flywheel + UX Pass
type: specification
created_date: '2026-09-01 23:22'
updated_date: '2026-09-01 23:25'
---
# Action Plan — Eval Flywheel + UX Pass

**Created:** 2026-09-02
**Updated:** 2026-09-02 (added CVT-25, revised sequence)
**Status:** Ready to execute
**Branch:** `feat/eval-flywheel` (from master)

---

## Execution Sequence

| # | Task | Depends On | Est. Effort | Status |
|---|------|-----------|-------------|--------|
| 1 | CVT-22.1 — Live LM Studio Comparison | CVT-22.4 (done) | 2-3 days | Ready |
| 2 | CVT-25 — Adversarial Critic Skill | CVT-22.1, CVT-20/21/24 (done) | 2-3 days | Ready |
| 3 | CVT-22.2 — Immutable Feedback + Memory | CVT-24 (done) | 2 days | Ready |
| 4 | CVT-22.3 — Learning Proposals + Promotion | CVT-22.1, CVT-22.2 | 2-3 days | Blocked (needs #1, #3) |
| 5 | CVT-22 — Close Parent | All above | 0.5 day | Blocked (needs #4) |
| 6 | CVT-3 — Progress Feedback | None | 1-2 days | Ready (parallel) |
| 7 | CVT-37 — Upstream Update Preview | None | 1 day | Ready (parallel) |
| 8 | CVT-5 — Real-Time PDF Preview | None | 1-2 days | Ready (parallel) |

**Critical path:** CVT-22.1 → CVT-25 → CVT-22.3 → CVT-22 close
**Parallelizable:** CVT-3, CVT-37, CVT-5 (independent, can run alongside any phase)

---

## Phase 1: CVT-22.1 — Live LM Studio Quality Comparison Runner

**Goal:** Add live-model smoke tests and blinded pairwise quality comparison on top of the deterministic evaluation corpus.

**Depends on:** CVT-22.4 (done — evaluation corpus + hard gates)

**Deliverables:**
- `src/evals/live_runner.py` — opt-in smoke runner for 3-5 scenarios, configurable LM Studio model
- `src/evals/judge.py` — blinded pairwise comparison with randomized side ordering
- `src/evals/report.py` — Markdown + JSON comparison reports
- `tests/evals/test_live_runner.py`, `tests/evals/test_judge.py`

**Key decisions:**
- Model config: reuse `data/config.yaml` model/provider fields or add dedicated eval config?
- Judge model: must differ from generator model for promotion decisions (AC #5)
- Cost tracking: pull from LiteLLM response metadata or mock?

**Acceptance criteria (7):** Smoke command, pairwise comparison, evidence-citing judge, promotion reports, no same-model judge, win/loss/tie reports, CI-only mocked tests.

---

## Phase 2: CVT-25 — Adversarial Critic Defender Reviser Skill

**Goal:** Optional bounded optimizer that critiques/defends/revises a standard draft. Never replaces default workflow. Best verified draft retained.

**Depends on:** CVT-22.1 (needs the measuring stick to validate quality claims)

**Deliverables:**
- `skills/application_optimizer.md` — skill contract (prompt, schema, stopping rules)
- `src/domain/optimization.py` — domain models (rubric, findings, defense, patches)
- `src/infra/application_optimizer.py` — implementation (critic/defender/reviser)
- `src/application/ports.py` — `ApplicationOptimizerPort`
- `tests/infra/test_application_optimizer.py`, `tests/application/test_optimization_flow.py`

**Key decisions:**
- Single multi-role call vs separate bounded calls? (depends on schema reliability)
- How many iterations? (default: 2, configurable)
- Time budget? (default: 120s total)
- Integration point: extend `Pipeline.run()` with `optimization_level` param

**Acceptance criteria (12):** Optimize mode from standard draft, structured critique/defense/revision, rubric dimensions, defender blocks harmful edits, grounding+style+verification gates, stop conditions, best-draft retention, configurable limits, failure preservation, artifact persistence, CLI/API/Telegram exposure, full test coverage.

---

## Phase 3: CVT-22.2 — Immutable User Feedback + Candidate Memory

**Goal:** Capture user reactions as immutable local feedback events. Confirmed factual corrections update canonical `data/master.yaml` with provenance.

**Depends on:** CVT-24 (done — run packages)

**Deliverables:**
- `src/domain/feedback.py` — feedback domain events
- `src/evals/feedback.py` — feedback service
- `src/evals/storage.py` — append-only local storage (gitignored)
- `src/domain/services/master_profile_service.py` — canonical master write with provenance
- `tests/evals/test_feedback.py`, `tests/integration/test_candidate_feedback.py`

**Key decisions:**
- Storage format: JSONL append-only? SQLite?
- Feedback granularity: per-run, per-bullet, per-section?
- Confirmation flow: CLI interactive? Telegram inline?

**Acceptance criteria (7):** 5 feedback outcomes, append-only storage, CLI+Telegram adapters, preview+confirm for corrections, master.yaml write with provenance, system-quality feedback isolated, concurrency+audit tests.

---

## Phase 4: CVT-22.3 — Controlled Learning Proposals + Promotion + Rollback

**Goal:** Cluster repeated failures into improvement proposals, run in shadow mode, gate promotion on hard gates + human approval, operational rollback.

**Depends on:** CVT-22.1 (live comparison reports), CVT-22.2 (feedback events)

**Deliverables:**
- `src/evals/learning.py` — failure classification + proposal generation
- `src/evals/promotion.py` — shadow mode + promotion gates
- `src/evals/versions.py` — version tracking + rollback
- `src/evals/report.py` — proposal/promotion reports
- `tests/evals/test_learning.py`, `tests/evals/test_promotion.py`

**Key decisions:**
- Failure categories: fixed set (date, fact, grounding, selection, order, copy, layout, interface, persistence, provider, timeout) or dynamic?
- Shadow mode: run candidate alongside production, or separate eval pass?
- Version storage: file-based with hashes? DB?

**Acceptance criteria (8):** Failure classification, proposals with run IDs, shadow mode, promotion gates, human approval, rollback, test coverage, evidence reports.

---

## Phase 5: CVT-22 — Close Parent

Wire subtask outputs into unified report. Verify all 12 parent ACs. Close parent task.

---

## Phase 6: CVT-3 — Progress Feedback (Parallel)

**Goal:** CLI progress bars + API SSE streaming + error hints.

**Deliverables:**
- CLI: Typer progress callbacks for pipeline steps
- API: SSE streaming on `/tailor` (extends existing async job model)
- Error: timeout/rate-limit hints

**Note:** `/tailor` already has async job model + `/status/{job_id}` + `/download/{job_id}`. SSE is natural extension.

---

## Phase 7: CVT-37 — Upstream Update Preview (Parallel)

**Goal:** `check_upstream_updates.py` script for safe upstream merges.

**Deliverables:**
- Script comparing personalized files vs upstream tagged release
- Interactive conflict resolution
- Auto-update non-personalized files
- SETUP.md documentation

---

## Phase 8: CVT-5 — Real-Time PDF Preview (Parallel)

**Goal:** PNG preview + side-by-side comparison + config visualizer.

**Deliverables:**
- POST /preview endpoint (PNG)
- Side-by-side original vs tailored
- Config visualizer

**Note:** Check if CVT-24 run packages already deliver before/after comparison — may reduce scope.

---

## Parked Tasks

| Task | Why Parked |
|------|-----------|
| CVT-2 — Web UI | Low priority, big scope |
| CVT-4 — LLM Response Caching | Nice-to-have, not blocking |
| CVT-34 — Behavioral Profile | Phase 9, separate initiative |
| CVT-36 — Salary Benchmarking | Optional, BYO data |

---

## Risk Register

1. **Same-model judge problem** (CVT-22.1, CVT-25): Mitigated by enforcing different model for judging. Monitor in live tests.
2. **Optimizer cost** (CVT-25): 2 iterations = 30-60s+ on top of 60-90s baseline. Set hard time budget.
3. **Feedback storage bloat** (CVT-22.2): Append-only can grow. Add retention policy or rotation.
4. **Promotion gaming** (CVT-22.3): Protected scenarios + aggregate gain gate prevents regression.
5. **Scope creep on CVT-5** (PDF preview): Check CVT-24 packages first — may already deliver comparison.
