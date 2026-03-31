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
    "evidence": "which experience/skill covers it (null if unmatched)",
    "suggestion": "how to address the gap (null if matched)"
  }
]
```

Rules:
1. 'matched' = candidate clearly meets the requirement.
2. 'partial' = candidate has related but not exact experience.
3. 'unmatched' = no evidence in the candidate's profile.
4. For 'partial', suggest how to frame existing experience to address the gap.
5. Return ONLY valid JSON. No explanation, no markdown.

## Output

`GapReport` model:
- `items: list[GapItem]` — each with `requirement`, `status`, `evidence`, `suggestion`
- `overall_match_pct: float` — percentage of requirements matched

## Error Handling

On LLM failure, returns an empty `GapReport` (graceful degradation) rather than crashing the pipeline.

## Example Output

```
📊 Gap Analysis (60% match):
  ✅ Python programming — Senior Engineer at Acme Corp (5 years)
  🟡 Snowflake — No direct experience, but similar work with PostgreSQL + Spark
     💡 Highlight your data pipeline work and cloud database experience
  ❌ Informatica IDMC — No evidence in profile
     💡 Consider obtaining Informatica certification or highlighting similar ETL tools
```
