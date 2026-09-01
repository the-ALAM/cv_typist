---
id: CVT-20
title: Unify standard LLM-assisted application package generation
status: To Do
assignee: []
created_date: '2026-07-21 00:55'
updated_date: '2026-09-01 13:47'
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
- [ ] #1 A single application use case accepts a generation request and returns a run result for CLI API and Telegram adapters
- [ ] #2 Standard mode combines deterministic candidate facts with LLM judgment for experience project skill and section ordering
- [ ] #3 The validated tailoring plan references only source experience project skill and bullet evidence present in the candidate profile
- [ ] #4 Standard drafting provides JD-tailored CV copy and requested companion content without requiring users to select internal agents
- [ ] #5 Default generation no longer calls every specialist enhancement independently when one structured drafting call can provide equivalent behavior
- [ ] #6 Existing HeuristicLoop and AgenticLoop remain separate downstream layout mechanisms
- [ ] #7 LLM failure produces a usable deterministic fallback with an explicit degraded warning
- [ ] #8 Generation records per-phase duration LLM call count model provider and prompt hashes
- [ ] #9 For identical inputs and effective config all entrypoints produce equivalent selected source IDs and requested artifacts
- [ ] #10 Performance and quality are measured against the pre-change baseline using mocked contract tests and live LM Studio smoke scenarios
- [ ] #11 Generation results carry final ResolvedContent TailoringPlan shared telemetry and optimizer iteration records required by artifact persistence
- [ ] #12 A shared ArtifactWriterPort contract is defined with typed RunPackage input and GenerationRun output
- [ ] #13 The effective config exposes optimization_level standard or optimize plus bounded iteration and timeout fields
- [ ] #14 Documentation explains the standard optimize and automatic fallback behavior
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Read first
Read specification sections 1 and 2. Inspect current `Pipeline.run` specialist agents and reviewer. Do not create separate fast or GAN endpoints. Canonical candidate data is `data/master.yaml`.

## Models and ports
Define transport-neutral `GenerationRequest`, `TailoringPlan`, `RunPackage`, `GenerationRun`, `PhaseTelemetry`, and `LLMCallRecord`. Add `ClockPort`, typed `ArtifactWriterPort.write(package: RunPackage) -> GenerationRun`, and optional optimizer port. Extend generation results with final ResolvedContent plan telemetry and iterations.

## Implementation approach
1. Introduce `GenerateApplicationPackage` as the single standard flow.
2. Build a validated TailoringPlan with ordered experience/project IDs section order selected skills/bullets requirement evidence mapping three narrative priorities breadth/seniority constraints and deterministic facts.
3. Supply deterministic relevance features but use LLM judgment for nuanced ordering and framing. Validate every ID and fact.
4. Consolidate default drafting when schema reliability permits. Equivalent behavior means validated CV content ordered sections optional summary optional cover letter and evidence-backed keyword coverage requested by the user. Keep specialist skills as explicit adapters/fallbacks.
5. Keep layout loops and immutable layout state downstream and separate.
6. Migrate CLI/API compatibility adapters to the use case.
7. Add structured progress telemetry prompt hashes calls retries and durations.
8. Benchmark current and new paths on 3–5 live LM Studio scenarios; mocked tests do not prove writing quality.
9. Update system documentation for standard optimize and automatic fallback.

## Verification
Run application pipeline CLI/API layout verifier and parity tests plus live LM Studio smoke comparisons. Report latency call count factual gates and quality deltas.

## Risks
Large structured completions may be unreliable on weaker models; retain repair and specialist fallback. Never accept unknown IDs or facts.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Rationale review 2026-09-01 (post CVT-19/21/26/29/35/38): KEEP but RESCOPE and REORDER — this task's premise is now half-stale. Verified reality: Pipeline.run already IS the unified use case — all entrypoints (CLI generate/quick-apply, API generate/quick-generate/tailor, Telegram) call it, with deterministic facts (CVT-19), selection, bounded enhancements, cover letter, reviewer pass, verification, and degraded-warning fallbacks for review/cover-letter failures. So AC #1/#2/#4/#6 are largely satisfied by what exists; building a separate GenerateApplicationPackage flow would duplicate Pipeline.run rather than unify anything. What genuinely remains: (a) AC #8 telemetry — per-phase durations/call counts/model/prompt hashes do not exist anywhere; (b) AC #9 entrypoint parity — never formalized in tests; (c) AC #5 call-count reduction — real but risky: the pipeline currently makes up to 7 separate LLM calls (jd_parser, selection, summary, bullet enhancement, keyword optimization, cover letter, reviewer) and the live gpt-oss-20b benchmark (5f3ee6f) measured ~13.6s mean per round, so a full specialist run can take 60-90s+ on a local model — consolidation is a genuine latency win, but it rewrites the core flow and cannot be judged without the CVT-22.4 corpus. RECOMMENDED: split this task. Phase A (cheap, do after CVT-24): telemetry, parity tests, fallback hardening, docs — no behavior change. Phase B (defer until CVT-22.4 exists): the one-call consolidated drafting, gated on measured quality parity from the corpus. Also move AC #12 (ArtifactWriterPort) into CVT-24 where it belongs; it is already that task's core deliverable.
<!-- SECTION:NOTES:END -->
