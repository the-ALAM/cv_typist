---
id: CVT-27
title: 'Phase 2: Drafter-Reviewer Two-Agent Pattern'
status: Done
assignee:
  - alam
created_date: '2026-08-02 09:21'
updated_date: '2026-08-02 22:56'
labels:
  - phase-2
  - agent
  - reviewer
  - drafter-reviewer
  - high-priority
dependencies: []
priority: high
ordinal: 31000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Implement two-agent drafter-reviewer pattern: Drafter generates CV + cover letter → Reviewer (fresh context) researches company, audits facts against 3 sources, returns structured Part A edits + Part B narrative suggestions → Drafter applies → Verification loop. Modeled on ai-job-search /apply Step 3-4.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 ApplicationReviewer agent implemented in infra/reviewer_agent.py with fresh context per review
- [x] #2 Reviewer receives CV draft, cover letter draft, ParsedJD, and three profile sources inline
- [x] #3 Part A: Structured JSON edits returned (file, old_string, new_string, reason: keyword_match|company_angle|reframing|style|grounding)
- [x] #4 Part B: Narrative suggestions returned for all 4 categories (missed_keywords, company_angles, action_reframing, tone_style)
- [x] #5 Factual grounding audit: every date, role, employer, metric checked against union of (01-candidate-profile.md, master YAML, CLAUDE.md)
- [x] #6 Company research: WebSearch/WebFetch from official company website only (never from posting URLs)
- [x] #7 Tone/style checked against 03-writing-style.md AND behavioral profile from 02-behavioral-profile.md
- [x] #8 CLI flag --review to enable reviewer after drafter pass
- [x] #9 Reviewer feedback applied automatically (Part A via Edit tool, Part B via judgment) before verification step
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Phase 2 — Drafter-Reviewer Two-Agent Pattern

### Interpretation notes (flagged for approval)
1. **Filename**: AC #1 names `infra/reviewer_agent.py`; the user's deliverable list names `infra/application_reviewer.py`. Following the user's explicit path.
2. **Fresh context / web research**: `LLMClientPort` is a stateless chat completion (no tool loop). Fresh context = one completion with drafts + ParsedJD + 3 profile sources inline. Company research (#6) is enforced as a prompt mandate (use WebSearch/WebFetch from the official company website ONLY, never from posting URLs / URLs inside the posting; do NOT fabricate company facts when web tools are unavailable — record in `research_notes`). No new web infra is added.
3. **Part B "via judgment"**: Part A edits are applied deterministically before verification. Part B narrative is surfaced on the artifact + CLI for human/drafter judgment (an automated LLM revise pass is follow-up scope, not this task).

### Steps
1. `domain/review.py` — `ReviewEditReason` (StrEnum: keyword_match/company_angle/reframing/style/grounding), `StructuredEdit` (file: "cv"|"cover_letter", old_string, new_string, reason), `NarrativeSuggestions` (4 categories), `ReviewFeedback` (part_a, part_b, research_notes, warnings, degraded).
2. `application/ports.py` — `ReviewerPort` protocol: `review(cv_draft, cover_letter_draft, parsed_jd, profile_sources) -> ReviewFeedback`.
3. `skills/application_reviewer.md` — reviewer System Prompt adapted from ai-job-search apply.md Step 3 (hiring-manager proxy; trust boundary for untrusted JD; company research official-site-only; factual grounding audit vs union of inline 01-candidate-profile / master YAML / CLAUDE.md operational; Part A JSON array; Part B 4 categories; single JSON output). Follows skills/README convention; content-only (no code patterns to trip security_guards).
4. `infra/application_reviewer.py` — `ApplicationReviewer` (LLMClientPort): load skill prompt w/ fallback, build inline user message, call LLM, `parse_feedback()` JSON extraction (code-fence tolerant), per-edit validation (file/reason enums, non-empty strings, invalid edits skipped w/ warning), graceful degrade → `ReviewFeedback(degraded=True, warning)` on failure.
5. `domain/models.py` — add `TailoredConfig.review: bool = False`, `GenerationArtifact.review_feedback: ReviewFeedback | None`.
6. `application/pipeline.py` — `reviewer` ctor param; `run(..., profile_sources=None)`; after cover-letter generation (and before the final verification re-render): serialize CV draft (`serialize_review_draft`), run reviewer, `apply_structured_edits` (Part A → ResolvedContent string fields + cover letter body; ambiguous/unmatched edits skipped w/ warning), re-run loop only if CV edits applied (verification then reflects reviewed content), attach `review_feedback` to artifact. Degraded/failed reviewer → warning, drafter output preserved.
7. `entrypoints/cli.py` — `--review` flag on `generate` (JD path only): sets `config.review`, builds `ApplicationReviewer`, reads the 3 inline profile sources (01-candidate-profile.md / master YAML / CLAUDE.md), passes to `run()`, prints review summary (applied edits + Part B).
8. `skills/README.md` — inventory row for application_reviewer.
9. Tests: `tests/infra/test_application_reviewer.py` (parse/validate/degrade, agent prompt building, apply/serialize helpers) + extend `tests/application/test_pipeline.py` (review pass applied, degraded fallback).

### Verify
- `uv run pytest tests/infra/test_application_reviewer.py tests/application/test_pipeline.py -v`
- `uv run pytest -m "not integration and not e2e"` (full fast suite)
- `uv run ruff check src/ tests/`
- `python3 tools/security_guards.py`
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Implementation complete. All plan steps done: domain/review.py, ReviewerPort, application_reviewer skill, infra/application_reviewer.py, TailoredConfig.review + GenerationArtifact.review_feedback, pipeline review pass (serialize -> review -> apply Part A -> re-render when CV edited -> attach feedback, graceful degrade), CLI --review flag reading 3 inline profile sources (01-candidate-profile.md / master YAML / CLAUDE.md), skills/README inventory, tests for reviewer + pipeline review pass.

Verification: 36 targeted tests pass (reviewer + pipeline), full fast suite 440 passed/50 deselected, ruff clean on all new/changed files (0 new errors vs baseline), security_guards OK.

Fixed during implementation: (1) _extract_json_object now guards non-string LLM responses (degrades gracefully instead of TypeError), (2) pipeline test uses real CoverLetterContent so model_copy preserves the applied cover-letter edit.
<!-- SECTION:NOTES:END -->

## Comments

<!-- COMMENTS:BEGIN -->
author: opencode
created: 2026-08-02 22:47
---
Plan approved by user on 2026-08-03 with the noted interpretation decisions (infra/application_reviewer.py per deliverables; company research = prompt mandate only; Part B surfaced for judgment, auto-revise is follow-up). Implementation started.
---
<!-- COMMENTS:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
## Phase 2: Drafter-Reviewer Two-Agent Pattern (CVT-27)

Implemented the application-reviewer agent that audits a drafted CV + cover letter against the parsed JD and the candidate's three profile sources, returning Part A structured edits (applied deterministically) and Part B narrative suggestions (surfaced for judgment).

### What changed
- `src/domain/review.py` — new domain models: `ReviewEditReason` (keyword_match/company_angle/reframing/style/grounding), `StructuredEdit` (file, old_string, new_string, reason), `NarrativeSuggestions` (4 categories), `ReviewFeedback` (part_a, part_b, research_notes, warnings, degraded).
- `src/application/ports.py` — new `ReviewerPort` protocol.
- `src/infra/application_reviewer.py` — `ApplicationReviewer` (LLMClientPort): loads the skill prompt w/ fallback, builds one inline user message (JD + CV draft + cover letter + 3 profile sources), parses JSON (code-fence tolerant), validates each edit (invalid entries skipped w/ warning), degrades gracefully to `ReviewFeedback(degraded=True)` on LLM failure or non-string/unparseable responses.
- `skills/application_reviewer.md` — reviewer system prompt: hiring-manager proxy, untrusted-JD trust boundary, official-site-only company research mandate, factual grounding audit vs the inline profile union, Part A/B JSON schema, single JSON output.
- `src/domain/models.py` — `TailoredConfig.review`, `GenerationArtifact.review_feedback`.
- `src/application/pipeline.py` — `reviewer` ctor param; `run(..., profile_sources)`: after cover-letter generation, serializes the CV draft, runs the reviewer, applies Part A edits (`serialize_review_draft`/`apply_structured_edits` helpers; ambiguous/unmatched edits skipped w/ note), re-runs the layout loop only when CV edits applied (so verification reflects reviewed content), attaches `review_feedback`. Degraded/failed reviewer preserves drafter output + warning.
- `src/entrypoints/cli.py` — `--review` flag (JD only) reads 01-candidate-profile.md / master YAML / CLAUDE.md inline and prints a review summary.
- `skills/README.md` — inventory row.

### Tests
- `tests/infra/test_application_reviewer.py` — JSON extraction, prompt building, feedback parsing/validation/degrade, serialize/apply helpers (16 tests).
- `tests/application/test_pipeline.py` — review pass applies CV + cover-letter edits, skips without profile sources, preserves drafter on degraded feedback, never crashes (extended).

### Verification
- `uv run pytest tests/infra/test_application_reviewer.py tests/application/test_pipeline.py -v` → 36 passed
- `uv run pytest -m "not integration and not e2e"` → 440 passed, 50 deselected
- `uv run ruff check src/ tests/` → 0 new errors (fixed 2 unused imports in the new test)
- `python3 tools/security_guards.py` → OK

### Risks / follow-ups
- Company research is a prompt mandate (LLMClientPort is stateless); no live web tools. Auto-revise pass applying Part B is follow-up scope (surfaced on artifact + CLI for human/drafter judgment).
- `02-behavioral-profile.md` does not exist in the repo; the skill checks tone against the behavioral profile "when present".
<!-- SECTION:FINAL_SUMMARY:END -->
