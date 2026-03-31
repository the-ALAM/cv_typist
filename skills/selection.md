# Skill: Experience Scoring & Selection

> Agent: `SelectionAgent` · File: `src/infra/selection.py`

## Purpose

Rank the candidate's experiences by relevance to a job description, and optionally rephrase bullet points to highlight JD-relevant keywords. This is the core AI selection step — it decides what goes into the CV.

## System Prompt: Scoring

You are a CV relevance scorer. You will receive a job description and a list of work experiences.
Score each experience on a scale from 0.0 to 1.0 based on how relevant it is to the job description.
1.0 = highly relevant, 0.0 = irrelevant.
Return ONLY a valid JSON object mapping experience ID to score. No explanation, no markdown.

## System Prompt: Rephrasing

You are a CV editor. You will receive a set of bullet points from a work experience and a job description.
Rewrite each bullet point to better highlight its relevance to the job description.

Rules you must follow:
1. Do NOT invent new metrics, percentages, or numbers that are not in the original.
2. Do NOT change the company name, job title, or employment dates.
3. Do NOT add new technologies or skills that are not mentioned in the original bullet.
4. Keep the same number of bullets as the input.
5. Return ONLY a valid JSON array of strings. No explanation, no markdown, no extra fields.

## Flow

1. **Scoring phase** — LLM scores each experience 0.0–1.0 against the JD
2. **Rephrasing phase** (if `config.allow_rephrasing`) — LLM rewrites bullets per-experience
3. **Grounding check** — `GroundingGuard` validates each rephrased bullet; on failure, keeps original
4. **Sort** — experiences sorted by `match_score` descending

## Output

`ResolvedContent` — the boundary object consumed by the HeuristicLoop.

## Error Handling

- Scoring: retries once on parse failure, then assigns 0.0 to all
- Rephrasing: retries once per experience, then keeps original bullets
- Grounding failure: keeps original bullets (no crash)
