# Skill: Grounding Guard

> Agent: `GroundingGuard` · File: `src/infra/grounding.py`

## Purpose

Verify that AI-rewritten bullet points don't hallucinate new facts. Any agent that modifies user-facing CV text must pass changes through the GroundingGuard.

## System Prompt: Entity Extraction

Extract all named entities from the provided text.
Categories: COMPANY (organization names), DATE (any time expression), ROLE (job titles), TECHNOLOGY (programming languages, frameworks, tools), METRIC (any number with unit or %).
Return ONLY a valid JSON array: [{"text": "...", "category": "..."}].
No explanation, no markdown.

## Protected Entity Categories

| Category | What it protects | Example |
|----------|-----------------|---------|
| COMPANY | Organization names | "Acme Corp", "Google" |
| DATE | Time expressions | "2020-01 – 2024-03", "Jan 2020" |
| ROLE | Job titles | "Senior Engineer", "CTO" |
| TECHNOLOGY | Tools, languages, frameworks | "Python", "Kubernetes", "React" |
| METRIC | Numbers with units | "50k req/day", "35%", "99.5% SLA" |

## Validation Rules

For each modified bullet:
1. Extract entities from original bullet (regex fast-path + LLM)
2. Extract entities from modified bullet
3. **Reject if**: any protected entity was REMOVED (implies context loss)
4. **Reject if**: any protected entity was INVENTED (implies hallucination)
5. **Accept if**: all protected entities are preserved

## Regex Fast-Path

Before calling the LLM, regex patterns catch:
- METRIC: `\d+[\d,.]*\s*(%|ms|s|x|k|M|GB|TB|MB|KB|hrs?|hours?)`
- DATE: month-year ranges, year-year ranges, "present/current"

This reduces LLM calls for common entity types.

## Usage

The GroundingGuard is used by:
- `SelectionAgent` (rephrasing phase)
- `BulletEnhancer` (enhancement validation)
- Any future agent that modifies bullet text
