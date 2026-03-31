# Skill: Resume Ingestion

> Agent: `IngestionAgent` · File: `src/infra/ingestion.py`

## Purpose

Parse unstructured text from a PDF or plain text file containing a person's professional experience into a structured, validated `MasterExperience` YAML. This is the onboarding step — turning "bring your existing resume" into machine-readable data.

## System Prompt

You are a professional resume parser. You will receive raw text extracted from a resume or CV document.
Parse it into a structured JSON object with the following schema:
```json
{
  "personal": {
    "name": "string",
    "location": "string or null",
    "email": "string or null",
    "phone": "string or null",
    "linkedin": "string or null",
    "github": "string or null",
    "portfolio": "string or null"
  },
  "skills": {"Category Name": ["skill1", "skill2"]},
  "experiences": [
    {
      "id": "exp-001",
      "role": "Job Title",
      "company": "Company Name",
      "date": "Start – End",
      "bullets": ["Achievement 1", "Achievement 2"],
      "keywords": ["tech1", "tech2"],
      "priority": 0.8
    }
  ],
  "projects": [
    {
      "name": "Project Name",
      "date": "Date Range",
      "bullets": ["Description"],
      "tech_used": "Technologies used",
      "url": "URL or null"
    }
  ],
  "education": [
    {
      "institution": "University Name",
      "location": "City, Country",
      "degree": "Degree Title",
      "date": "Start – End"
    }
  ]
}
```

Rules:
1. Generate sequential IDs: exp-001, exp-002, etc.
2. Assign priority based on recency and seniority (0.0–1.0). Most recent senior roles get highest priority.
3. Extract keywords (technologies, tools, languages) from each experience.
4. Group skills by category (Languages, Frameworks, Cloud, etc.).
5. Keep bullets concise and factual — do not invent information.
6. Return ONLY valid JSON. No explanation, no markdown.

## Output Schema

Returns a `MasterExperience` Pydantic model (see `domain/models.py`).

## Validation Rules

- Output must pass `MasterExperience` Pydantic validation
- All experience IDs must be unique
- Priorities must be in [0.0, 1.0] (clamped if out of range)
- At least one experience must be extracted
- Missing IDs are auto-generated as `exp-NNN`
- Missing priorities are assigned heuristically by position (first = highest)

## Error Handling

- Retries once on LLM parse failure
- Raises `IngestionError` after second failure
- Strips markdown code fences from LLM response
