---
id: CVT-20
title: Unify standard LLM-assisted application package generation
status: In Progress
assignee: []
created_date: '2026-07-21 00:55'
updated_date: '2026-09-01 19:12'
labels:
  - core
  - pipeline
  - llm
  - performance
dependencies:
  - CVT-19
  - CVT-21
references:
  - src/application/pipeline.py
  - src/application/ports.py
  - src/infra/selection.py
  - src/infra/keyword_optimizer.py
  - src/entrypoints/cli.py
  - src/entrypoints/api.py
documentation:
  - >-
    backlog/docs/plans/reliable-cv-generation/doc-7 -
    Reliable-CV-Generation-and-Continuous-Quality-Plan.md
  - docs/ARCHITECTURE.md
  - docs/system-features.md
  - skills/selection.md
  - skills/summary_writer.md
  - skills/bullet_enhancer.md
  - skills/application_reviewer.md
modified_files:
  - src/domain/generation.py
  - src/domain/models.py
  - src/application/generate_application.py
  - src/application/ports.py
  - src/application/pipeline.py
  - src/infra/selection.py
  - src/entrypoints/cli.py
  - src/entrypoints/api.py
  - tests/application/test_generate_application.py
  - tests/application/test_pipeline.py
  - tests/integration/test_generation_parity.py
priority: high
ordinal: 3000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Replace the divergent CLI API and Telegram orchestration paths with one trustworthy default generation use case. Deterministic code supplies facts and validates source references; a bounded LLM-assisted plan and draft supplies relevance judgment ordering and copywriting. Preserve specialist enhancements as optional adapters while reducing redundant default calls.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A single application use case accepts a generation request and returns a run result for CLI API and Telegram adapters
- [x] #2 Standard mode combines deterministic candidate facts with LLM judgment for experience project skill and section ordering
- [ ] #3 The validated tailoring plan references only source experience project skill and bullet evidence present in the candidate profile
- [x] #4 Standard drafting provides JD-tailored CV copy and requested companion content without requiring users to select internal agents
- [ ] #5 Default generation no longer calls every specialist enhancement independently when one structured drafting call can provide equivalent behavior
- [x] #6 Existing HeuristicLoop and AgenticLoop remain separate downstream layout mechanisms
- [x] #7 LLM failure produces a usable deterministic fallback with an explicit degraded warning
- [x] #8 Generation records per-phase duration LLM call count model provider and prompt hashes
- [x] #9 For identical inputs and effective config all entrypoints produce equivalent selected source IDs and requested artifacts
- [ ] #10 Performance and quality are measured against the pre-change baseline using mocked contract tests and live LM Studio smoke scenarios
- [x] #11 Generation results carry final ResolvedContent TailoringPlan shared telemetry and optimizer iteration records required by artifact persistence
- [x] #12 A shared ArtifactWriterPort contract is defined with typed RunPackage input and GenerationRun output
- [ ] #13 The effective config exposes optimization_level standard or optimize plus bounded iteration and timeout fields
- [x] #14 Documentation explains the standard optimize and automatic fallback behavior
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Approved plan — Phase A only (2026-09-01)

User-approved order: 24 (done) → 20 Phase A → 22.4. Phase B (one-call consolidated drafting, AC #5) stays DEFERRED until CVT-22.4's corpus exists as the measuring stick.

### Scope for Phase A
1. **Telemetry (AC #8)**: add PhaseTelemetry/LLMCallRecord to src/domain/run.py Telemetry (already has slots: model, provider, prompt_hashes, llm_call_count, phase_timings_ms). Wire the Pipeline to count LLM calls and record per-phase durations via time.perf_counter, plus LLM client model identity. Fill RunPackage.telemetry in CLI/API persistence paths so manifests carry it (AC #11 partial).
2. **Fill RunPackage gaps from CVT-24**: pipeline.run must return/attach final ResolvedContent + a tailoring-plan dict (selected IDs + ordering evidence) so run packages include resolved_content.json + tailoring_plan.json. Extend GenerationArtifact with resolved_content: ResolvedContent | None and attach selection IDs; wire into API _write_history + CLI _persist_run_package.
3. **Entrypoint parity (AC #9)**: parity test — identical master/config/JD through CLI generate and API /generate (both via mocked pipeline) produce identical selected source IDs and equivalent artifact set. Assert manifest selected_source_ids equality.
4. **Fallback hardening (AC #7)**: verify LLM failure produces deterministic fallback + explicit degraded warning in each entrypoint path (CLI non-AI path exists; API quick-generate fallback exists; add/verify warning propagation into the run manifest degradation list).
5. **Docs (AC #14)**: document standard vs optimize mode + fallback in docs/system-features.md (brief section; optimization_level contract fields documented as config surface, actual optimize mode is CVT-25).
6. **Prompt hashes (AC #8)**: hash (sha256[:16]) of each system prompt used per run, recorded in telemetry.prompt_hashes — computed in Pipeline where agents are invoked, no raw prompt text persisted.

### Explicitly out of scope (Phase B, deferred)
- AC #5 one-call consolidated drafting; benchmark against corpus; GenerateApplicationPackage as a separate use-case class (Pipeline.run remains THE use case; AC #1/#2/#4/#6 verified as already satisfied by Pipeline.run).
- AC #12 → done in CVT-24 (ArtifactWriterPort).
- AC #13 optimization_level config fields → defer to CVT-25 wiring.

### Verification
Pipeline telemetry unit tests (call counting, phase timing keys); parity integration test; manifest assertions in existing artifact tests updated for resolved_content.json + tailoring_plan.json; full suite + touched-file ruff + security guards.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Rationale review 2026-09-01 (post CVT-19/21/26/29/35/38): KEEP but RESCOPE and REORDER — this task's premise is now half-stale. Verified reality: Pipeline.run already IS the unified use case — all entrypoints (CLI generate/quick-apply, API generate/quick-generate/tailor, Telegram) call it, with deterministic facts (CVT-19), selection, bounded enhancements, cover letter, reviewer pass, verification, and degraded-warning fallbacks for review/cover-letter failures. So AC #1/#2/#4/#6 are largely satisfied by what exists; building a separate GenerateApplicationPackage flow would duplicate Pipeline.run rather than unify anything. What genuinely remains: (a) AC #8 telemetry — per-phase durations/call counts/model/prompt hashes do not exist anywhere; (b) AC #9 entrypoint parity — never formalized in tests; (c) AC #5 call-count reduction — real but risky: the pipeline currently makes up to 7 separate LLM calls (jd_parser, selection, summary, bullet enhancement, keyword optimization, cover letter, reviewer) and the live gpt-oss-20b benchmark (5f3ee6f) measured ~13.6s mean per round, so a full specialist run can take 60-90s+ on a local model — consolidation is a genuine latency win, but it rewrites the core flow and cannot be judged without the CVT-22.4 corpus. RECOMMENDED: split this task. Phase A (cheap, do after CVT-24): telemetry, parity tests, fallback hardening, docs — no behavior change. Phase B (defer until CVT-22.4 exists): the one-call consolidated drafting, gated on measured quality parity from the corpus. Also move AC #12 (ArtifactWriterPort) into CVT-24 where it belongs; it is already that task's core deliverable.

Phase A commit 20f7d7d. Task intentionally kept In Progress: ACs #3, #5, #10, #13 are Phase B, deferred until CVT-22.4's evaluation corpus exists (rationale recorded earlier). Live-run note: telemetry measured 5 calls, total 16.2s on gpt-4o-mini — a useful pre-consolidation baseline for Phase B comparison.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Phase A completed in 20f7d7d (user-approved scope; Phase B deliberately deferred). Pipeline.run confirmed and retained as THE single generation use case — all entrypoints call it (AC #1/#2/#4/#6 verified as pre-existing). Phase A delivered: (AC #8) Pipeline wraps its LLM in a counting proxy at construction; run() records llm_call_count, per-phase timings (parse_jd/selection/enhancements/layout/cover_letter/review/gap_analysis/total), safe model+provider identity, and sha256[:16] prefixes of every system prompt — raw prompts never persisted; CLI/API build agents from pipeline.instrumented_llm + attach_agents so all agent calls are counted. (AC #11) GenerationArtifact now carries final resolved_content + tailoring_plan dict (selected IDs, section order, experience-fact line, source label); CLI/API persistence fills RunPackage so run packages now contain resolved_content.json + tailoring_plan.json — closing the gap noted in CVT-24. (AC #9) Parity integration test: identical master/config/JD through CLI generate and API /generate produce identical selected source IDs, manifest schema/status, requested outputs, and telemetry shape. (AC #7) generate CLI gained the same deterministic non-AI fallback as quick-apply (it had none — LLM failure used to abort generate); the fallback records an explicit 'Degraded run' warning persisted to manifest warnings + degradation lists; root-cause fix in SelectionAgent: total scoring failure now raises SelectionError instead of silently assigning 0.0 to all experiences (the old behavior bypassed the fallback and surfaced a valid-looking unranked CV); per-item rephrase failures still degrade gracefully. (AC #12) ArtifactWriterPort delivered by CVT-24. (AC #14) docs/system-features.md documents standard mode, the planned optimize-mode contract (CVT-25), fallback behavior, and run telemetry. Live verification: real run recorded 5 LLM calls, per-phase timings, model identity, and a complete run package with all files. REMAINING (deferred by design): AC #3 (validated TailoringPlan with requirement-evidence mapping), AC #5 (one-call consolidated drafting — Phase B, gated on CVT-22.4 corpus as measuring stick), AC #10 (live LM Studio quality comparison — same gate), AC #13 (optimization_level config surface — deferred to CVT-25 wiring). Suite 797 passing, security guards OK.
<!-- SECTION:FINAL_SUMMARY:END -->
