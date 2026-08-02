---
id: CVT-28
title: 'Phase 3: Job Evaluation Skill + Eligibility Gate'
status: Done
assignee:
  - opencode
created_date: '2026-08-02 09:21'
updated_date: '2026-08-02 22:24'
labels:
  - phase-3
  - evaluation
  - skill
  - job-fit
  - high-priority
dependencies: []
priority: high
ordinal: 32000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Add structured job evaluation framework as a skill: eligibility gate → 5-dimension weighted scoring → salary benchmark → verdict + recommendation. Based on ai-job-search 04-job-evaluation.md but adapted for cv_typist's profile structure (master YAML + skills/*.md).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Job evaluation skill file created at skills/job_evaluation.md with 5-dimension scoring + eligibility gate
- [x] #2 Eligibility gate: citizenship/permanent residency, security clearance, visa class, silence=unverified (hard filter before scoring)
- [x] #3 Technical Skills (30%), Experience Match (25%), Behavioral Fit (15%), Career Alignment (30%), Location (Pass/Fail)
- [x] #4 Behavioral fit scored against 02-behavioral-profile.md (PI/DISC/self-assessment)
- [x] #5 Career alignment scored against candidate goals, energizing/draining tasks, life constraints
- [x] #6 Salary benchmark optional: salary_lookup.py integration with BYO data (union stats, Glassdoor, personal research)
- [x] #7 Output: evaluation table + overall weighted score + verdict (Strong/Good/Moderate/Weak/Poor Fit) + recommendation
- [x] #8 CLI command --evaluate to run evaluation before generation
- [x] #9 Pre-application call guidance: when to suggest calling employer, good questions to ask, rules for the call
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Approved Implementation Plan (2026-08-03)

Key decisions confirmed by user:
- Eligibility gate is DETERMINISTIC (no LLM) — hard filter, must be reliable; fail-closed.
- 4 scored dimensions via LLM using the skill-file prompt (Technical 30%, Experience 25%, Behavioral 15%, Career 30%); Location is Pass/Fail (not weighted).
- Graceful degradation: missing behavioral profile → neutral 50; missing career goals → neutral 50.
- Eligibility FAIL → CLI exits 1 (blocks generation / evaluation proceeds no further).
- Salary lookup optional (BYO data), graceful skip when file missing / no match / invalid.

### Deliverables
1. `skills/job_evaluation.md` — skill file: eligibility gate rules, 5-dimension scoring rubric, output format, verdict thresholds, salary benchmark, pre-application call guidance (AC #1-#5, #7, #9).
2. `src/domain/evaluation.py` — pure Pydantic models + deterministic eligibility logic (no infra imports): `EligibilityStatus`, `EligibilityCheck`, `EligibilityResult`, `CandidateEligibility`, `JDRequirements`, `classify_eligibility()`, `evaluate_eligibility()`, `DimensionScore`, `SalaryBenchmark`, `JobEvaluation`, `verdict_for()`, `weighted_score()`.
3. `src/infra/job_evaluator.py` — `JobEvaluator` agent: calls `evaluate_eligibility` (deterministic), then one LLM call (skill prompt + enforced untrusted-input rule) for the scored dimensions, fills neutral-50 for missing behavioral/career context, computes weighted overall + verdict; graceful degradation on LLM failure (all four neutral-50 + warnings).
4. `src/infra/salary_lookup.py` — `SalaryLookup` loading `salary_data.json` (metadata + companies/categories format from ai-job-search), fuzzy company match, returns `SalaryBenchmark(found=False)` gracefully when missing/no-match/invalid.
5. `src/entrypoints/cli.py` — `evaluate` command: `--jd-file` (or stdin), `--profile` (SSOT markdown) / `--master` (legacy YAML), repeatable `--citizenship`, `--visa`, `--clearance` facts, optional `--salary-data`, standard LLM options, `--quiet`. Prints eligibility table + dimension table + overall + verdict + recommendation + call guidance. Exit 1 on eligibility FAIL.
6. Tests:
   - `tests/infra/test_job_evaluator.py` — deterministic eligibility rules (citizenship/clearance/visa/silence), weighted scoring, verdict thresholds, neutral-50 degradation (missing behavioral/career), LLM failure fallback, JSON parsing.
   - `tests/integration/test_cli_evaluate.py` — CLI wiring via CliRunner: FAIL→exit 1 + no generation, PASS path prints evaluation, salary graceful skip.

### Wiring
- `evaluate` reads profile via `profile_loader.load_profile` (gets behavioral notes, career goals, deal-breakers) and `load_master` for MasterExperience; eligibility facts come from CLI flags (profile has no schema for them).
- Scoring prompt loaded via `load_skill_prompt_or_default("job_evaluation", fallback)`, untrusted-input rule appended in code (same pattern as jd_parser.py).

### Validation
- `uv run pytest tests/infra/test_job_evaluator.py tests/integration/test_cli_evaluate.py -v`
- `uv run pytest -x`
- `uv run ruff check src/infra/job_evaluator.py src/domain/evaluation.py src/infra/salary_lookup.py src/entrypoints/cli.py`
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Fixed `_extract_citizenship_countries` bug: `re.findall(r"[a-z][a-z ]*")` greedily collapsed whole sentences into one token, so "must be a US citizen" never matched country token "us". Replaced with word-boundary phrase matching (`_has_token`).

Fixed `_candidate_covers_countries` to resolve country synonyms via `_canonical_country` ("us" vs "United States" now match).

Fixed test assertion: `"Kafka" in result.gaps` was list-membership; mock returns "Kafka in production" so changed to substring check.

Full suite: 438 passed. Ruff clean on all new files (domain/evaluation.py, infra/job_evaluator.py, infra/salary_lookup.py, tests). cli.py B008 errors are the pre-existing Typer idiom (18 at HEAD, 30 now incl. evaluate command) — not gated as new debt.

AC #9 call guidance present in skills/job_evaluation.md; AC #4/#5 wired via CandidateProfile behavioral_notes/career_goals.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
## Job Evaluation Skill + Deterministic Eligibility Gate (CVT-28)

Shipped the structured job-evaluation pipeline from the ai-job-search reference, adapted to cv_typist's profile model (master YAML + skills/*.md).

### What changed
- **skills/job_evaluation.md** — skill file: deterministic eligibility gate rules, 4-dimension scoring rubric (Technical 30% / Experience 25% / Behavioral 15% / Career 30%), Location Pass/Fail, verdict thresholds, salary benchmark, pre-application call guidance, error-handling policy.
- **src/domain/evaluation.py** — pure stdlib+pydantic domain: `EligibilityStatus`/`EligibilityCheck`/`EligibilityResult`, `CandidateEligibility`/`JDRequirements`, deterministic `classify_eligibility()` + fail-closed `evaluate_eligibility()` (citizenship, clearance, work rights, named visa, silence→UNVERIFIED), plus `DimensionScore`/`LocationCheck`/`SalaryBenchmark`/`JobEvaluation`, `weighted_score()`, `verdict_for()`.
- **src/infra/job_evaluator.py** — `JobEvaluator`: deterministic gate first (no LLM), then a single LLM call for the 4 scored dimensions using the skill prompt + enforced untrusted-input rule; neutral-50 fallback for missing behavioral/career context; graceful degradation to all-neutral + warnings on LLM failure.
- **src/infra/salary_lookup.py** — `SalaryLookup` reading BYO `salary_data.json`; fuzzy company match; `found=False` graceful skip on missing file / no match / invalid data.
- **src/entrypoints/cli.py** — `evaluate` command (JD file or stdin, profile/master, repeatable eligibility facts, optional salary data, `--quiet`); prints eligibility + dimension tables, overall score, verdict, recommendation, call guidance; **exit 1 on eligibility FAIL** (blocks generation). `--evaluate` flag added to `generate`.

### Tests
- `tests/infra/test_job_evaluator.py` (44) — eligibility classification & gate rules, weighted scoring, verdict thresholds, neutral-50 degradation (missing behavioral/career, LLM failure, no LLM, invalid JSON), location checks, `JobEvaluator` integration with mocked LLM.
- `tests/integration/test_cli_evaluate.py` (8) — CliRunner wiring: FAIL→exit 1 + no generation, PASS path prints evaluation, salary graceful skip.
- Full suite: **438 passed**. Ruff clean on all new files.

### Bugs fixed during finalization
- `_extract_citizenship_countries` collapsed whole sentences into one token (greedy `[a-z][a-z ]*`); replaced with word-boundary phrase matching (`_has_token`) so "Must be a US citizen" now yields country `us`.
- `_candidate_covers_countries` now resolves synonyms via `_canonical_country` so required `"us"` matches declared `"United States"`.

### Known debt / follow-ups
- cli.py B008 (Typer `Option()`-in-defaults) is the file's pre-existing idiom (18 errors at HEAD before this task; now 30 including the `evaluate` command). Not introduced as new debt; consider `Annotated`-style Typer or per-file ignore in a future cleanup.
- Salary benchmarking is BYO-data optional (AC #6); no default dataset ships.

### Wiring notes
- `evaluate` loads profile via `profile_loader.load_profile` (behavioral_notes, career_goals, deal_breakers) and `load_master`; eligibility facts come from CLI flags (profile schema has none).
- Scoring prompt via `load_skill_prompt_or_default("job_evaluation", ...)`, same untrusted-input pattern as jd_parser.py.
<!-- SECTION:FINAL_SUMMARY:END -->
