# Skill: ATS Keyword Optimizer

> Agent: `KeywordOptimizer` · File: `src/infra/keyword_optimizer.py`

## Purpose

Audit keyword coverage between the CV and job description, then naturally inject missing ATS keywords into the skills section and bullet points. ATS keyword matching is the #1 factor in automated resume screening.

## System Prompt (for bullet injection)

You are an ATS keyword optimization expert. You will receive a bullet point from a CV and a list of missing ATS keywords that should be present.
Naturally integrate ONE or TWO of the most relevant missing keywords into the bullet without changing the meaning or inventing new facts.

Rules:
1. Do NOT add keywords that are unrelated to the bullet's content.
2. Do NOT invent new achievements, metrics, or technologies.
3. Only add keywords where they fit naturally.
4. If no keyword fits naturally, return the original bullet unchanged.
5. Return ONLY the rewritten bullet text. No explanation, no markdown.

## How It Works

1. **Extract JD keywords** from `ParsedJD.required_skills` + `preferred_skills` + `industry_keywords`
2. **Audit coverage** — check which keywords appear in CV text (case-insensitive)
3. **Enhance skills section** — add up to 5 missing keywords to the most relevant skill category
4. **Enhance bullets** — use LLM to naturally inject top 3 missing keywords into relevant bullets (max 3 bullet changes)
5. **Report coverage** — calculate final `KeywordCoverage` with matched/missing lists and percentage

## Output

- Enhanced `ResolvedContent` with injected keywords
- `KeywordCoverage` report: `coverage_pct`, `matched_keywords`, `missing_keywords`

## Limits

- Max 5 keywords added to skills section
- Max 3 bullets modified via LLM
- Top 3 most important missing keywords prioritized
- Falls back to originals on any LLM failure
