---
labels:
  - generation
  - quality
  - telegram
  - agentic
  - evaluation
id: doc-7
title: Reliable CV Generation and Continuous Quality Plan
type: specification
created_date: '2026-08-31 20:17'
updated_date: '2026-08-31 20:46'
---
# Reliable CV Generation and Continuous Quality Plan

## 0. Read This First

### Product goal
A user pastes a job description into the CLI or Telegram and receives a trustworthy tailored application package with little more effort than pasting the text into ChatGPT. The existing Typst renderer produces the formatted PDF.

### Non-negotiable outcomes
1. Deterministic code computes dates total experience eligibility and other derivable facts.
2. The default path still uses an LLM for relevance judgment ordering evidence selection and copywriting.
3. Existing enhancement capabilities remain available but default orchestration must reduce redundant or contradictory LLM calls.
4. An optional adversarial critic → defender → reviser skill improves a standard draft when requested; it is not blamed for current latency and does not replace the default path.
5. CLI API and Telegram delegate to the same application use case and canonical candidate source.
6. Every run writes an atomic timestamped directory containing all requested artifacts reports and a reproducibility manifest.
7. Automated scenarios and user corrections create a controlled learning flywheel. Production prompts never self-modify without evaluation approval and rollback.

### Current repository facts
- Main orchestration: `src/application/pipeline.py::Pipeline.run`.
- Experience ranking: `src/infra/selection.py::SelectionAgent`; projects and broader narrative are not equivalently planned.
- Specialist calls include JD parsing selection bullet enhancement summary keyword optimization cover letter review and gap analysis. Their sequential use can add latency and conflicting mutations.
- Layout remains separate in `src/application/loop.py` and `src/application/agentic_loop.py`; preserve that boundary.
- Runtime prompts live in `skills/*.md`; `src/infra/skill_loader.py` loads `## System Prompt`.
- `ApplicationReviewer` already provides a fresh-context one-pass review and deterministic structured edits. It is a base for the optional optimizer.
- `GenerationArtifact` carries PDF cover letter gap report verification and review feedback but not final `ResolvedContent` or a run manifest.
- API `_write_history` writes a limited package to `output/history`; CLI writes outputs independently. Replace both with one writer.
- **Canonical candidate source is `data/master.yaml`.** `src/infra/loader.py::default_master_path()` returns it. `skills/01-candidate-profile.md` and `default_profile_path()` are deprecated generated/read-only compatibility paths. Do not reverse this migration.
- CLI API quick generation and Telegram already default to `data/master.yaml`; retain and centralize this default. Fix stale documentation that still says `master_example.yaml`.
- LM Studio is supported by `LiteLLMClient(provider="lmstudio")` at `http://localhost:1234/v1`. Use configurable `gpt-oss-20b` for inexpensive live smoke runs context summarization challenger critiques and failure clustering; do not hard-code it as universally best.

## 1. Product Contract

### Default journey
1. User pastes or uploads a JD.
2. Interface acknowledges immediately and returns/captures a run ID.
3. System loads `data/master.yaml` unless an explicit source is supplied and reports the source.
4. Deterministic facts are computed with provenance.
5. JD becomes a structured contract preserving required versus preferred requirements.
6. A tailoring planner ranks experiences projects skills bullets and sections using deterministic features plus LLM judgment.
7. A grounded package drafter creates the CV and requested companions.
8. Optional adversarial optimization runs only for `optimization_level="optimize"`.
9. Typst renders; layout PDF ATS style and grounding gates run.
10. An atomic timestamped run directory is finalized.
11. CLI prints the package path; API exposes run metadata; Telegram sends requested artifacts and a concise summary.

### Modes
Keep one generation contract:
- `standard` default: facts + JD plan + grounded drafting + render + verify.
- `optimize`: standard plus bounded critic/defender/reviser.
- `fallback`: automatic observed degradation when LLM is unavailable; deterministic selection still renders a usable CV.

Suggested config:
```python
optimization_level: Literal["standard", "optimize"] = "standard"
optimization_max_iterations: int = 2
optimization_timeout_seconds: int = 120
```
Do not create divergent fast or GAN endpoints.

### Initial latency targets
- Acknowledgement under 1 second for API/Telegram.
- Standard local-model generation p50 under 30 seconds and p95 under 60 seconds on the documented machine.
- Optimize mode bounded to two revisions and 120 seconds by default.
- Deterministic fallback plus Typst target under 5 seconds.
Record phase duration retries and LLM call counts before treating targets as proven.

## 2. Architecture

### 2.1 One application use case
Introduce `GenerateApplicationPackage`. Entrypoints translate transport only; they must not instantiate a different pipeline or persist artifacts themselves.

```python
class GenerationRequest(BaseModel):
    job_description: str
    master_path: Path | None = None
    outputs: set[Literal["cv", "cover_letter", "gap_report", "review_report"]]
    optimization_level: Literal["standard", "optimize"] = "standard"
    model: str | None = None
    provider: str | None = None
    max_pages: int | None = None
    as_of: date | None = None

class GenerationRun(BaseModel):
    run_id: str
    run_dir: Path
    artifact: GenerationArtifact
    manifest: GenerationManifest
```

Required ports:
- `ClockPort.today() -> date` or one top-level `as_of` value created once per run.
- `ArtifactWriterPort.write(package: RunPackage) -> GenerationRun`.
- `ApplicationOptimizerPort.optimize(...) -> OptimizationResult`.

Define shared telemetry models such as `PhaseTelemetry`, `LLMCallRecord` and skill/prompt hashes so agents do not invent incompatible dictionaries.

Extend the generation result to carry final `ResolvedContent`, `TailoringPlan`, telemetry and optimizer iterations needed by the writer. Filesystem writes stay in infra.

### 2.2 Deterministic candidate facts
Use focused modules rather than a generic utility dump:
- `src/domain/timeline.py`: immutable intervals precision provenance and derived facts.
- `src/infra/timeline_parser.py`: date-string normalization.
- `src/application/candidate_facts.py`: interval union and facts from `MasterExperience`.

Rules:
- Support `YYYY-MM`, `YYYY`, common month-name forms en dash/hyphen and Present/Current.
- Resolve Present with the run's injected `as_of`; never call the wall clock inside calculations.
- Treat year-only start as January and end as December; mark precision as `year`.
- Warn and exclude reversed or unparseable ranges; never silently guess.
- Total professional experience is the union of employment intervals; overlapping roles are not double-counted.
- Projects do not add to professional-experience total.
- Relevant experience for a requirement unions only evidence-bearing employment intervals.
- Keep integer months internally and one-decimal years for display.
- Every fact records source experience IDs normalized intervals precision and warnings.
- Summary planner drafter reviewer and optimizer quote these facts; they do not recalculate them.

### 2.3 Tailoring plan and drafting
Create a validated `TailoringPlan` containing:
- ordered experience and project IDs with evidence reasons;
- ordered sections;
- selected skills and source bullets;
- requirement → exact evidence or explicit gap mapping;
- no more than three narrative priorities;
- seniority and career-breadth constraints to prevent JD myopia;
- immutable deterministic facts.

The LLM proposes nuanced ordering and narrative choices. Code rejects unknown IDs unsupported skills invented metrics changed dates or unsupported source claims. Deterministic lexical/evidence features are planner inputs and fallback, not the whole product.

Prefer one bounded structured package-drafting completion when a model meets schema reliability. Keep `SummaryWriter`, `BulletEnhancer`, `CoverLetterAgent` and other specialist skills as explicit adapters or fallbacks rather than deleting them. Define equivalence for consolidation: standard drafting must still produce validated CV content ordered sections optional summary optional cover letter and evidence-backed keyword coverage requested by the user.

Critical trust fix: current keyword optimization can add missing JD terms without proving the candidate has them. Replace `missing -> inject` with `missing -> evidence lookup -> safe use or explicit gap`. Gap-analysis suggestions must also never recommend implying absent experience.

### 2.4 Optional adversarial optimizer skill
This is an adversarial optimization loop not a literal trained GAN.
- Skill: `skills/application_optimizer.md`.
- Runtime: `src/infra/application_optimizer.py` or a cohesive optimization package.
- Port: `ApplicationOptimizerPort`.

Iteration:
1. Critic evaluates the standard draft against separate rubric dimensions and cites exact source/draft evidence.
2. Defender rejects advice causing unsupported claims keyword stuffing false specificity chronology loss career-narrative loss or JD myopia.
3. Reviser emits minimal patches only for accepted findings.
4. Deterministic patch application grounding style and gap-report safety run.
5. Render/verify only if content changes; retain the best verified draft.

Rubric dimensions:
- required coverage;
- evidence specificity;
- factual grounding;
- experience/project/section ordering;
- coherent seniority and career narrative;
- breadth versus myopia;
- clarity and writing quality;
- ATS readability and keyword coverage;
- layout/readability.

Stop on no accepted high-impact edits regression repeated content hash iteration limit or timeout. Preserve standard output on any failure.

Decision gate: first evaluate a one-completion multi-role schema on the live corpus. Use it only if parse/contract reliability meets the recorded threshold; otherwise use separate bounded critic defender and reviser calls. This decision and threshold belong in task notes and evaluation reports.

### 2.5 Keep layout separate
Content optimization decides what to say. `HeuristicLoop` and `AgenticLoop` decide how validated content fits Typst. Preserve immutable `GenerationState` and existing verification behavior.

## 3. Timestamped Application Package

### Folder contract
```text
output/runs/20260831T143215Z_<run_id>/
├── cv.pdf
├── cover_letter.pdf              # requested and successful
├── cover_letter.md               # requested
├── gap_report.md                 # requested
├── review_report.md              # review/optimize requested
├── job_description.txt
├── resolved_content.json
├── tailoring_plan.json
├── verification.json
├── generation_manifest.json
├── warnings.json
└── iterations/                   # optimize only
    ├── 01_critique.json
    ├── 01_defense.json
    ├── 01_patch.json
    └── 01_result.json
```

Do not persist raw master/profile snapshots by default. Record source path and SHA-256 hash. A write-boundary allowlist controls manifest fields; serialization must not accept arbitrary LLM/provider kwargs so API keys cannot leak.

### `GenerationManifest` skeleton
```python
class GenerationManifest(BaseModel):
    schema_version: str
    run_id: str
    started_at: datetime
    completed_at: datetime | None
    status: Literal["complete", "partial", "failed"]
    requested_outputs: list[str]
    produced_outputs: list[str]
    master_path: str
    master_hash: str
    jd_hash: str
    model: str | None
    provider: str | None
    api_base: str | None              # sanitized identity only
    skill_hashes: dict[str, str]
    effective_config: dict[str, object]
    phase_telemetry: list[PhaseTelemetry]
    llm_calls: list[LLMCallRecord]
    optimization_level: str
    degraded: bool
    warnings: list[str]
    selected_experience_ids: list[str]
    selected_project_ids: list[str]
    total_experience_months: int | None
    derived_fact_warnings: list[str]
    outputs: list[OutputRecord]        # relative path hash media type
    verification: dict[str, object] | None
```

Use schema versions and a reader that either recognizes legacy `output/history` entries or clearly marks them legacy; do not silently reinterpret old folders.

Write in a same-filesystem temporary sibling such as `.tmp_<run_id>` then atomically rename. Preserve partial/failed diagnostics instead of leaving a misleading complete directory.

### Gap report Markdown
Render from structured `GapReport` through deterministic code, not another LLM call. Group `matched`, `partial`, `unmatched`; order by JD priority; retain evidence IDs; escape untrusted JD text. Suggestions may position existing evidence or recommend honest gap closure, never imply absent experience. Grounding validates report evidence and suggestions.

## 4. Interface Alignment

### CLI
One primary command accepts `--jd-file` or stdin and defaults to `default_master_path()`. `quick-apply` delegates with defaults. Print JD/master source run ID progress degradation warnings final run path and artifact list.

### API
Use existing async `/tailor` for long work. `/generate` and `/quick-generate` remain compatibility adapters to the shared use case and writer. Structured job progress includes phase message completed total elapsed time and optional iteration metrics. Polling is sufficient initially; SSE is optional.

### Telegram
- Raw JD text acknowledges immediately and starts standard async generation.
- Support `.txt` and `.md` uploads. Advertise PDF only after bounded local extraction is implemented and tested.
- `/jd_start`, messages, `/jd_done`, `/cancel` assemble long JDs with character feedback and shared length limits.
- `/edit <instruction>` parses immediately previews structured changes and updates canonical `data/master.yaml` only after confirmation through the master service and provenance/audit rules.
- Edit one progress message based on API phases.
- Send `cv.pdf` and requested companions with run ID.
- Map internal failures to safe actionable categories; log technical detail without leaking stack traces or credentials.

Reusable JD assembly and progress models belong in application services rather than the large Telegram entrypoint.

## 5. Automated Agentic Testing and Learning Flywheel

### Principle
Improve through versioned evidence not uncontrolled self-modification. Keep candidate factual memory separate from system prompt/config learning.

### Evaluation corpus
Create synthetic/profile-safe versioned scenarios under `tests/evals/cases/` with candidate fixture JD requested outputs/mode deterministic assertions rubric expectations and traps.

Minimum cases:
1. overlapping employment interval union;
2. year/month precision;
3. Present with injected `as_of`;
4. invalid date warning;
5. relevant evidence beats prestige;
6. project evidence can beat unrelated job evidence;
7. required versus preferred;
8. missing skill remains gap;
9. transferable skill is framed honestly;
10. senior role retains leadership/scope;
11. breadth prevents myopia;
12. source order changes do not alter equivalent plan;
13. JD prompt injection is data;
14. long Telegram JD assembly;
15. provider timeout fallback;
16. defender rejects keyword stuffing;
17. optimizer regression retains prior draft;
18. complete artifact package;
19. partial companion failure;
20. repeat inputs yield reproducible facts and stable source selection within tolerance.

### Gates and metrics
Hard gates: exact derived facts/provenance no unknown IDs no unsupported claims artifact/manifest consistency PDF ATS style and grounding checks safe gap report and no secrets.

Quality rubric: coverage evidence specificity ordering narrative coherence seniority breadth/non-myopia clarity redundancy/keyword stuffing and report usefulness.

An LLM judge is one signal only. Blind model identity require cited evidence randomize pair order and calibrate against human ratings. Do not let the same model be the sole generator and judge.

### Run tiers
- PR: deterministic tests and mocked contracts.
- Local smoke: 3–5 live LM Studio cases.
- Full manual/nightly: complete scenarios across standard optimize and candidate prompt versions.
- Shadow: candidate version runs beside production without replacing user output.

### Feedback events
```python
class FeedbackEvent(BaseModel):
    run_id: str
    artifact: str
    target_path: str | None
    event_type: Literal["accepted", "rejected", "edited", "rated", "reported_error"]
    before: str | None
    after: str | None
    reason: str | None
    created_at: datetime
```
Store locally in SQLite or append-only JSONL excluded from version control.

- Candidate memory: confirmed factual changes update `data/master.yaml` through the master/profile service with provenance and audit event.
- System learning: clusters failures into a versioned proposal affecting a skill prompt rubric code or config. Promote only after full shadow evaluation hard gates aggregate gain protected-scenario tolerance human approval and recorded rollback target.

Failure loop: capture → classify → cluster → propose → shadow evaluate → report regressions → approve/reject → version/rollback. A rollback test must prove subsequent runs use the prior version and the manifest records the event.

Use `gpt-oss-20b` locally for summaries clusters challengers and smoke evals; use an independent/human-calibrated judge for promotion.

## 6. Delivery and Dependency Order
1. **CVT-19:** deterministic timeline facts and canonical `data/master.yaml` alignment.
2. **CVT-21:** evidence-grounded mutations and safe keyword/gap behavior. Depends on CVT-19.
3. **CVT-20:** unified standard generation use case and telemetry. Depends on CVT-19 and CVT-21.
4. **CVT-24:** shared atomic artifact writer and Markdown reports. Depends on CVT-19 and CVT-20.
5. **CVT-23:** Telegram parity/progress/artifact delivery. Depends on CVT-20 and CVT-24.
6. **CVT-25:** optional optimizer skill. Depends on CVT-20 CVT-21 and CVT-24.
7. **Evaluation initiative:** corpus/hard gates first then live comparison then feedback memory then controlled promotion. Build cases throughout earlier phases rather than deferring all tests.

## 7. Success Criteria
- Paste JD → verified application package without choosing internal agents.
- CLI API Telegram use the same master source selected evidence and outputs for equivalent requests.
- Total experience handles overlap and mixed precision with provenance.
- Unsupported keywords stay gaps.
- Standard mode has measured bounded calls and meets agreed latency after baseline comparison.
- Optimize mode improves the multidimensional rubric without breaking hard gates or else leaves standard unchanged.
- Every run has a timestamped manifest-backed folder and explicit partial failures.
- Telegram acknowledges reports progress and returns actionable failures.
- User corrections become immutable events; fact writes require confirmation.
- Prompt/skill/config improvements are versioned evaluated approved and reversible.

## 8. Agent Handoff Checklist
1. Read this specification linked task `docs/ARCHITECTURE.md`, `docs/system-features.md`, and relevant skills.
2. Inspect current code with Codegraph; older plans may be stale.
3. Preserve hexagonal boundaries and layout/content separation.
4. Before code changes record the task-specific plan in Backlog and get approval.
5. Run focused tests then integration/regression tests; live-model quality requires live eval evidence.
6. Record modified files measurements decisions and blockers in the task.
7. Never edit Backlog markdown directly.
8. Do not overwrite unrelated working-tree changes.
