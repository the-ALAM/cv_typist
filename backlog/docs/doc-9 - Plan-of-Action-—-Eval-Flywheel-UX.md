---
id: doc-9
title: Plan of Action — Eval Flywheel + UX
type: specification
created_date: '2026-09-01 23:25'
---
# Plan of Action — Eval Flywheel + UX

**Date:** 2026-09-02
**Branch:** `feat/eval-flywheel` from `master`
**Tests:** 880 passing (baseline)

---

## How to Start

```bash
git checkout -b feat/eval-flywheel master
```

---

## Step 1: CVT-22.1 — Live LM Studio Comparison

**Files to create/modify:**
- `src/evals/live_runner.py` — smoke runner (3-5 scenarios, configurable model)
- `src/evals/judge.py` — blinded pairwise comparison, randomized sides
- `src/evals/report.py` — Markdown + JSON reports
- `tests/evals/test_live_runner.py`
- `tests/evals/test_judge.py`

**ACs to hit (7):**
1. Smoke command runs scenarios, records model/provider/prompt hashes/latency/retries/call counts
2. Full command compares baseline vs candidate with randomized ordering + hidden model identity
3. Judge cites artifact evidence for every rubric decision; rejected if evidence missing
4. Promotion reports combine hard gates + requirement coverage + evidence specificity + ordering + narrative + seniority + breadth + clarity + redundancy + gap-report usefulness
5. Same model cannot be sole generator AND judge
6. Reports show wins/losses/ties/regressions/latency/call counts/cost
7. Live tests opt-in; mocked contract tests run in CI

**Validation:**
```bash
uv run pytest tests/evals/ -v  # new tests pass
uv run ruff check src/evals/ tests/evals/
```

---

## Step 2: CVT-25 — Adversarial Critic Skill

**Files to create/modify:**
- `skills/application_optimizer.md` — skill contract (prompt, schema, stopping rules)
- `src/domain/optimization.py` — domain models
- `src/infra/application_optimizer.py` — critic/defender/reviser implementation
- `src/application/ports.py` — add `ApplicationOptimizerPort`
- `tests/infra/test_application_optimizer.py`
- `tests/application/test_optimization_flow.py`

**ACs to hit (12):**
1. Optimize mode starts from completed standard draft, never replaces default
2. Each iteration: structured critique + defense + accepted/rejected findings + minimal revision patch with source evidence
3. Rubric: requirement coverage, evidence specificity, grounding, ordering, career narrative, breadth vs myopia, writing quality, ATS readability, layout
4. Defender rejects: unsupported claims, keyword stuffing, false specificity, chronology loss, harmful narrowing
5. Only validated accepted edits applied; changed drafts pass grounding + style + verification
6. Stop on: no high-impact accepted edits, regression, iteration limit, time budget
7. Best verified draft retained (not blindly last iteration)
8. Defaults: max 2 iterations, 120s total, configurable
9. Failure/timeout preserves standard draft + records degradation
10. Iteration artifacts + metrics persisted under timestamped run folder
11. CLI/API/Telegram expose `optimization_level=optimize`
12. Tests cover convergence, regression, oscillation, harmful critic, invalid patches, timeouts, fallback

**Validation:**
```bash
uv run pytest tests/infra/test_application_optimizer.py tests/application/test_optimization_flow.py -v
```

---

## Step 3: CVT-22.2 — Immutable Feedback + Memory

**Files to create/modify:**
- `src/domain/feedback.py` — feedback domain events
- `src/evals/feedback.py` — feedback service
- `src/evals/storage.py` — append-only local storage
- `src/domain/services/master_profile_service.py` — canonical master write with provenance
- `tests/evals/test_feedback.py`
- `tests/integration/test_candidate_feedback.py`

**ACs to hit (7):**
1. Feedback outcomes: accepted, rejected, edited, rated, reported-error — linked to run artifact + optional target path
2. Storage append-only or immutable; gitignored by default
3. CLI + Telegram adapters record feedback against run IDs
4. Candidate corrections: structured preview + explicit confirmation before write
5. Confirmed corrections update `data/master.yaml` via master service with provenance + audit metadata
6. System-quality feedback never directly modifies candidate facts, prompts, skills, or config
7. Tests: concurrent events, invalid run refs, confirmation/rejection, audit reconstruction

**Validation:**
```bash
uv run pytest tests/evals/test_feedback.py tests/integration/test_candidate_feedback.py -v
# Verify storage is gitignored
git check-ignore data/feedback.jsonl  # should return path
```

---

## Step 4: CVT-22.3 — Learning Proposals + Promotion + Rollback

**Files to create/modify:**
- `src/evals/learning.py` — failure classification + proposal generation
- `src/evals/promotion.py` — shadow mode + promotion gates
- `src/evals/versions.py` — version tracking + rollback
- `tests/evals/test_learning.py`
- `tests/evals/test_promotion.py`

**ACs to hit (8):**
1. Failures classified: date, fact, grounding, selection, order, copy, layout, interface, persistence, provider, timeout
2. Proposals cite run IDs, identify affected prompt/skill/code/config
3. Shadow mode: candidate versions run without replacing production output
4. Promotion blocked when: hard gate fails, no aggregate quality gain, protected scenario exceeds regression tolerance
5. Promotion requires explicit human approval; records old + new version hashes
6. Rollback restores prior active version; subsequent manifests record restored version
7. Tests: blocked/promoted/interrupted/rollback/repeated-rollback
8. Reports include evidence, regressions, clear recommended decision

**Validation:**
```bash
uv run pytest tests/evals/test_learning.py tests/evals/test_promotion.py -v
```

---

## Step 5: CVT-22 — Close Parent

**Checklist:**
- [ ] All 12 parent ACs verified
- [ ] Unified report wired from subtask outputs
- [ ] All evals tests pass: `uv run pytest tests/evals/ -v`
- [ ] Full suite passes: `uv run pytest tests/ -x -q`
- [ ] Ruff clean: `uv run ruff check src/evals/ tests/evals/`
- [ ] Close task via `backlog_task_complete`

---

## Parallel Tasks (can run anytime)

### CVT-3 — Progress Feedback
- CLI: Typer progress callbacks for pipeline steps
- API: SSE streaming on `/tailor` (extend existing async job model)
- Error: timeout/rate-limit hints

### CVT-37 — Upstream Update Preview
- `check_upstream_updates.py` script
- Personalized files list, hash comparison, interactive conflict resolution
- Document in SETUP.md

### CVT-5 — PDF Preview
- Check if CVT-24 run packages already deliver before/after comparison
- POST /preview endpoint (PNG), side-by-side, config visualizer

---

## Commit Strategy

```
feat(evals): CVT-22.1 live LM Studio comparison runner
feat(evals): CVT-25 adversarial critic defender reviser skill
feat(evals): CVT-22.2 immutable feedback and candidate memory
feat(evals): CVT-22.3 learning proposals promotion and rollback
chore(evals): close CVT-22 parent, wire reports
feat(ui): CVT-3 progress feedback for long-running operations
feat(tooling): CVT-37 upstream update preview script
feat(ui): CVT-5 real-time PDF preview
```

---

## Final Validation

```bash
uv run pytest tests/ -x -q  # all tests pass
uv run ruff check src/ tests/  # no lint errors
python3 tools/security_guards.py  # security gates pass
```
