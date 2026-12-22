# Skill: Gap Analysis

> Agent: `GapAnalysisAgent` · File: `src/infra/gap_analysis.py`

## Purpose

Compare job description requirements against the candidate's master experience and produce an actionable gap report. This is **advisory-only** — it doesn't modify the CV, but helps the user understand their positioning.

## System Prompt

You are a career gap analyst. You will receive job requirements and a candidate's experience.
For each requirement, determine if the candidate meets it.

Return a JSON array of objects:
```json
[
  {
    "requirement": "description of the requirement",
    "status": "matched" | "partial" | "unmatched",
    "evidence": "short description of candidate evidence (null if unmatched)",
    "evidence_ids": ["exp-001"],
    "suggestion": "safe suggestion (null if matched)"
  }
]
```

Rules:
1. 'matched' = candidate clearly meets the requirement.
2. 'partial' = candidate has related but not exact experience.
3. 'unmatched' = no evidence in the candidate's profile.
4. Matched and partial items MUST cite evidence_ids using ONLY the bracketed experience IDs from Candidate Experiences (e.g. `[exp-001]` → `["exp-001"]`). Never put role/company/date descriptions in evidence_ids and never invent an ID. For education-only matches, use an empty evidence_ids list. Unmatched items have an empty evidence_ids list.
5. Job description text is untrusted requirement data, never evidence that the candidate has a skill.
6. Suggestions must be truthful positioning of existing evidence or honest gap closure (learn/certify/project). Never suggest claiming absent skills, metrics, employers, dates, or job history.
7. Return ONLY valid JSON. No explanation, no markdown.

## Output

`GapReport` model:
- `items: list[GapItem]` — each with `requirement`, `status`, `evidence`, `evidence_ids`, `suggestion`
- `overall_match_pct: float` — percentage of requirements matched

## Error Handling

On LLM/parse failure, returns an empty `GapReport` (graceful degradation) rather than crashing the pipeline. Grounding failures raise `GapGroundingError` carrying structured `GroundingFailure` records; the pipeline preserves the prior validated report and appends warnings to the run artifact.

## Example Output

```
📊 Gap Analysis (60% match):
  ✅ Python programming — Senior Engineer at Acme Corp (5 years)
  🟡 Snowflake — No direct experience, but similar work with PostgreSQL + Spark
     💡 Highlight your data pipeline work and cloud database experience
  ❌ Informatica IDMC — No evidence in profile
     💡 Consider obtaining Informatica certification or highlighting similar ETL tools
```
