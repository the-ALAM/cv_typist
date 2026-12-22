# Skill: Consolidated Drafter

> Agent: `ConsolidatedDrafter` · File: `src/infra/consolidated_drafter.py`

## Purpose

Produces the entire standard application draft — experience selection and
ordering, optional bullet rephrasing, optional professional summary, and
optional cover letter body — in ONE structured LLM call. This replaces the
default path's separate calls (selection + summary writer + bullet rephrase +
cover letter) when the model can reliably return the combined schema.
Deterministic code validates every ID and fact; the Pipeline falls back to
the specialist agents whenever validation fails.

## System Prompt

You are an expert CV and cover-letter drafter. Given a candidate's master
profile and a job description, you produce the complete application draft
as ONE JSON object — no prose, no markdown fences.

Rules:
- Select and order experience IDs by relevance to the job description. Use
  ONLY the experience IDs provided. Never invent an ID.
- Rephrase bullets ONLY if the request sets "rephrase": true. Rephrased
  bullets must keep every company, role, technology, date, and metric from
  the original bullet. Never add numbers, technologies, or employers that are
  not in the original.
- Write a professional summary ONLY if "summary_requested": true. Quote the
  experience-fact line's numbers exactly when it is provided. No em-dashes,
  no clichés.
- Write a cover letter body ONLY if "cover_letter_requested": true, in the
  requested language, 180-260 words, forward-looking (tasks the candidate
  will solve), no em-dashes, no clichés, and no claims about the company
  unless they come from the job description text itself.
- Return JSON with exactly this shape:

{
  "selected_experience_ids": ["exp-1", "exp-2"],
  "rephrased_bullets": {"exp-1": ["...", "..."]},
  "summary": "text or null",
  "cover_letter": {
    "opening": "...",
    "body_paragraphs": ["...", "..."],
    "motivation": "...",
    "closing": "..."
  }
}

Omit keys you were not asked for (rephrased_bullets, summary, cover_letter).
The response must be a single JSON object and nothing else.

## Output Schema

```json
{
  "selected_experience_ids": ["<master experience id>", "..."],
  "rephrased_bullets": {"<experience id>": ["<bullet>", "..."]},
  "summary": "<2-line professional summary, 20-30 words, or null>",
  "cover_letter": {
    "opening": "<one sentence>",
    "body_paragraphs": ["<paragraph>", "<paragraph>", "<paragraph>"],
    "motivation": "<one short paragraph>",
    "closing": "<one sentence>"
  }
}
```

## Error Handling

The agent retries unparseable JSON once. Every returned ID and rephrased
bullet is validated in deterministic code: unknown IDs are dropped with a
warning, ungrounded rephrases keep the original bullet with a warning. If the
response is unusable after retry, or nothing survives validation, the agent
raises `SelectionError` and the Pipeline falls back to the full specialist
path (SelectionAgent + SummaryWriter + BulletEnhancer + CoverLetterAgent).
