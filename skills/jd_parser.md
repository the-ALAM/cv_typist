# Skill: Job Description Parser

> Agent: `JDParserAgent` · File: `src/infra/jd_parser.py`

## Purpose

Parse a raw job description (posting text) into a structured `ParsedJD` model. This is the **keystone skill** — all downstream agents (SummaryWriter, KeywordOptimizer, TemplateSelector, CoverLetter, GapAnalysis, BulletEnhancer, SectionOrderer) consume `ParsedJD` for precise decisions.

## System Prompt

You are a job description parser. You will receive a raw job posting.
Parse it into a structured JSON object with this schema:
```json
{
  "title": "Job Title or null",
  "company": "Company Name or null",
  "required_skills": [
    {"name": "Python", "level": "senior", "required": true}
  ],
  "preferred_skills": [
    {"name": "Kubernetes", "level": null, "required": false}
  ],
  "years_experience": 5,
  "education_requirements": ["Bachelor's in CS or equivalent"],
  "industry_keywords": ["fintech", "healthcare", "e-commerce"],
  "soft_skills": ["leadership", "communication"]
}
```

Rules:
1. Separate required vs preferred/nice-to-have skills.
2. For years_experience, extract the minimum number. null if not stated.
3. level can be: 'senior', 'mid', 'junior', or null if unspecified.
4. industry_keywords: domain terms that describe the business context.
5. Return ONLY valid JSON. No explanation, no markdown.

## Output Schema

Returns a `ParsedJD` Pydantic model:
- `title: str | None`
- `company: str | None`
- `required_skills: list[SkillRequirement]` — each has `name`, `level`, `required`
- `preferred_skills: list[SkillRequirement]`
- `years_experience: int | None`
- `education_requirements: list[str]`
- `industry_keywords: list[str]`
- `soft_skills: list[str]`
- `raw_text: str` — the original JD text (preserved for downstream agents)

## Error Handling

- Retries once on LLM parse failure
- Raises `JDParseError` after second failure
- Strips markdown code fences from LLM response

## Design Note

Parsing the JD once and passing `ParsedJD` downstream is cheaper and more consistent than having each agent parse raw text independently. One LLM call here replaces N redundant parsing steps.
