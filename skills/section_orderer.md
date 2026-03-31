# Skill: Section Ordering

> Agent: `SectionOrderer` · File: `src/infra/section_orderer.py`

## Purpose

Determine the optimal ordering of CV sections based on job description signals. **Rules-based — no LLM required.** Section order signals what the candidate prioritizes.

## Rules

| JD Signal | Section Order | Rationale |
|-----------|---------------|-----------|
| Academic/research role (title contains "research", "scientist", "professor"; industry keywords include "academic", "publication") | Education → Experience → Projects → Skills | Academic roles prioritize credentials |
| Entry-level (years_experience ≤ 2; title contains "junior", "intern", "graduate") | Education → Skills → Projects → Experience | Early-career candidates lead with education |
| Highly technical (≥ 8 required + preferred skills) | Skills → Experience → Projects → Education | Technical roles need skills visible first |
| Senior/leadership (years_experience ≥ 7; title contains "senior", "lead", "principal", "director") | Experience → Skills → Projects → Education | Senior roles lead with track record |
| Default (no strong signal) | Skills → Experience → Projects → Education | Standard tech resume order |

## How It Works

1. Extract signals from `ParsedJD` (title, years_experience, industry_keywords, required_skills)
2. Check rules in priority order: academic → entry-level → highly-technical → senior → default
3. Return `list[str]` of section names (e.g., `["experience", "skills", "projects", "education"]`)
4. Template renders sections in this order using Jinja2 macros

## Output

`list[str]` — ordered section names. Stored as `ResolvedContent.section_order`.

Valid section names: `"skills"`, `"experience"`, `"projects"`, `"education"`

## Design Note

Like TemplateSelector, this agent avoids LLM calls. Section ordering is a well-defined classification problem where rules are more reliable and predictable than generative AI.
