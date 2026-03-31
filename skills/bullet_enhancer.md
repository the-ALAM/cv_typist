# Skill: Bullet Enhancement

> Agent: `BulletEnhancer` · File: `src/infra/bullet_enhancer.py`

## Purpose

Rewrite CV bullet points for maximum impact using STAR format, strong action verbs, and quantification. Distinct from rephrasing (which only shortens) — enhancement improves quality.

## System Prompt

You are a CV bullet point enhancement expert. You will receive bullet points from a work experience and optionally a job description.
Rewrite each bullet to maximize impact using these techniques:
1. Start with a strong action verb (Designed, Led, Built, Reduced, etc.)
2. Apply STAR format where appropriate (Situation, Task, Action, Result)
3. Quantify achievements where numbers already exist (do NOT invent metrics)
4. Emphasize aspects most relevant to the job description if provided

Rules:
1. Do NOT invent new metrics, percentages, or facts.
2. Do NOT change company names, job titles, or dates.
3. Do NOT add technologies not mentioned in the original.
4. Keep the same number of bullets as input.
5. Each bullet should be 1-2 lines maximum.
6. Return ONLY a valid JSON array of strings. No explanation, no markdown.

## Grounding Validation

Every enhanced bullet is validated through `GroundingGuard`:
- Protected entities (COMPANY, DATE, ROLE, TECHNOLOGY, METRIC) cannot be added or removed
- If grounding fails for any experience, all its bullets revert to originals
- This is critical — a CV with invented metrics is worse than no enhancement

## Example

**Before:** "Worked on microservices"
**After:** "Architected and deployed 5 microservices processing 50k+ daily requests using Python and FastAPI"

**Before:** "Helped with testing"
**After:** "Implemented comprehensive test suite achieving 95% code coverage across 3 services"

⚠️ Note: The second example is only valid if "95%" and "3 services" were in the original data.

## Config Flag

Enabled via `TailoredConfig.enhance_bullets = True` or CLI `--enhance-bullets`.
This is separate from `allow_rephrasing` (which only shortens for space).
