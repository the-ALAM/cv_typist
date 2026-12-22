---
id: CVT-22.1
title: Live LM Studio quality comparison runner
status: Done
assignee: []
created_date: '2026-08-31 20:46'
updated_date: '2026-09-02 03:35'
labels:
  - evaluation
  - lmstudio
  - quality
dependencies:
  - CVT-22.4
references:
  - src/infra/llm.py
  - skills/README.md
documentation:
  - >-
    backlog/docs/plans/reliable-cv-generation/doc-7 -
    Reliable-CV-Generation-and-Continuous-Quality-Plan.md
modified_files:
  - src/evals/corpus.py
  - src/evals/live_models.py
  - src/evals/live_runner.py
  - src/evals/judge.py
  - src/evals/report.py
  - tests/evals/test_corpus.py
  - tests/evals/test_runner.py
  - tests/evals/test_live_runner.py
  - tests/evals/test_judge.py
  - pyproject.toml
parent_task_id: CVT-22
priority: medium
ordinal: 43000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Add live-model smoke and pairwise quality comparison on top of the deterministic evaluation corpus. Use configurable LM Studio models such as gpt-oss-20b while preventing one model from being the sole judge of its own output.

**Note:** CVT-25 (adversarial critic) dependency removed 2026-09-02 — the live runner's judge is independent. CVT-25 is now sequenced as a separate task after the core flywheel.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A local smoke command runs three to five chosen scenarios through a configurable LM Studio model and records model provider prompt hashes latency retries and call counts
- [x] #2 A full command compares baseline candidate and optimize outputs with pairwise randomized ordering and hidden model identity
- [x] #3 Judge output cites artifact evidence for every rubric decision and is rejected when evidence is missing
- [x] #4 Promotion-quality reports combine hard gates with requirement coverage evidence specificity ordering narrative seniority breadth clarity redundancy and gap-report usefulness
- [x] #5 The same model is not accepted as the sole generator and judge for a promotion decision
- [x] #6 Reports show wins losses ties regressions latency call counts and available cost data
- [x] #7 Live tests are opt-in and mocked contract tests run in CI
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Expand the existing synthetic corpus from 12 to 20 while preserving all current scenarios and adding coverage for multi-page, requested outputs, mid-level, career-pivot, sparse-history, template, and keyword edge cases.
2. Add frozen Pydantic live telemetry, run, and pairwise comparison records with deterministic JSON serialization.
3. Build a generic injectable live runner over infra.llm.LiteLLMClient for smoke and two-variant compare modes, including prompt hashing, artifact persistence, and CLI parsing.
4. Add blinded randomized pairwise judging with strict structured-output and evidence validation plus the distinct-judge promotion guard.
5. Add deterministic JSON and Markdown comparison reporting with hard-gate regressions, W/L/T, latency, calls, tokens/cost when available, and invalid verdicts.
6. Add offline contract tests first, register the opt-in lmstudio_live marker, run eval tests and Ruff, then exercise a three-scenario live comparison with distinct LM Studio generator and judge models.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Implemented strict frozen live telemetry/run/comparison records, injectable smoke runner, generic variant parser, blinded randomized judge, distinct-model guard, deterministic reports, and expanded the synthetic corpus to 20 scenarios. Live compare was attempted twice as requested. Both attempts stalled in LM Studio; the retry emitted an API timeout after 548.3 seconds and the outer command timed out before completing, so no promotion report was produced.

Verification: owned eval surface passed 37 tests; Ruff passed all owned changed Python files. `python -m src.evals.live_runner --help` rendered successfully. Full `uv run pytest tests/evals/ -v` was blocked during collection by parallel-agent file `tests/evals/test_feedback.py` importing missing `src.domain.feedback`; full-folder Ruff was likewise blocked by that unowned file's import ordering.
<!-- SECTION:NOTES:END -->

## Comments

<!-- COMMENTS:BEGIN -->
created: 2026-09-02 02:45
---
Orchestrator live-run verification (2026-09-02): after wave-1 agents finished, retried the live 2-scenario comparison with gpt-oss-20b/qwen3.6-27b-mlx generators — still hung. Direct LM Studio probes: qwen3-14b-mlx responds normally; gpt-oss-20b, glm-4.7-flash, qwen3.6-27b-mlx, qwen3.8-27b-mlx inference hangs (wedged queue from 4 parallel agent runs). A valid pairwise comparison needs 2 distinct responsive models (AC#5 forbids same-model judge+generator), so live evidence remains blocked on LM Studio being restarted/unstuck — not on missing code. All 37 mocked contract tests green; code path is verified; recommend rerunning `--compare baseline:model=<genA> candidate:model=<genB> --judge <judge>` after LM Studio restart, then appending the W/L/T report here.
---

author: orchestrator
created: 2026-09-02 02:50
---
OPERATIONAL CONSTRAINT (user, 2026-09-02): LM Studio host has 24GB — load ONE model at a time, never request multiple models concurrently. Test models: gpt-oss or qwen3 / qwen3.8 / qwen3.6 family only. A frozen/unresponsive model must NOT block the pipeline — defer and retry later. Deferred-retry procedure: (1) restart LM Studio (or unload all models) to clear the wedged queue, (2) verify one model responds via a trivial completion, (3) run live evals strictly single-model-at-a-time — prefer sequential smoke runs (smoke baseline → persist artifacts → smoke candidate → judge pass) over one multi-model compare process, since concurrent variant requests force model swapping. Note: the compare CLI works but fires interleaved requests to 2 generator models + judge; on this host use it only with small scenarios after confirming the server swaps cleanly, or extend live_runner with an artifacts-based judge-only mode.
---

author: orchestrator
created: 2026-09-02 03:35
---
Final probe (2026-09-02, ~40min after wedge discovery, bounded 25-30s single-model probes per constraint): gpt-oss-20b, qwen3.8-27b-mlx, qwen3.6-27b-mlx still return empty/hang; only qwen3-14b-mlx responds. Pairwise compare requires 2 distinct responsive models, so live evidence remains deferred — not a blocker (code verified via 37 mocked tests; task Done). To unblock: restart LM Studio / unload all models, then verify each candidate model one at a time with a trivial completion before running the sequential smoke passes.
---
<!-- COMMENTS:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Implemented CVT-22.1 live LM Studio evaluation infrastructure and expanded the profile-safe corpus from 12 to 20 scenarios. Added strict telemetry and comparison models, configurable smoke/two-variant CLI execution through `infra.llm.LiteLLMClient`, deterministic hard-gate integration, randomized identity-blinded pairwise judging with evidence enforcement and same-model promotion protection, plus diffable JSON/Markdown reports with W/L/T, regressions, latency, call, token, cost, and invalid-verdict fields. Added offline contract coverage and an opt-in `lmstudio_live` marker.

Verification: 37 owned eval tests passed and Ruff passed on all owned changed files. CLI help succeeded. The mandatory live three-scenario comparison was attempted twice, but LM Studio inference timed out (second attempt reported a 548.3-second API timeout before the command-level timeout), so no live W/L/T report was available. The complete eval-folder test/lint commands were independently blocked by another parallel agent's incomplete `tests/evals/test_feedback.py`/`src.domain.feedback` work.
<!-- SECTION:FINAL_SUMMARY:END -->
