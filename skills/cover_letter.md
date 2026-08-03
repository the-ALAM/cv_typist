# Skill: Cover Letter Generator

> Agent: `CoverLetterAgent` · Renderer: `CoverLetterRenderer` · File: `src/infra/cover_letter.py`

## Purpose

Generate a tailored cover letter as a first-class output alongside the CV: a 1-page PDF via a self-contained Typst template, written in the job posting's language, with forward-looking task-solving framing and company-specific motivation. Integrates with the application reviewer (Part A edits to the body flow into the final PDF).

## System Prompt

The agent returns structured JSON, not free prose. The schema is:

```json
{
  "opening": "1-2 sentences expressing interest in the role and company. Hook with the task you can solve or a concrete connection, never a cliché.",
  "body_paragraphs": [
    "3-5 short paragraphs, each task-solving: a specific problem this role faces plus the concrete evidence you bring, framed forward-looking (what you will do here, not a history of duties)."
  ],
  "motivation": "1-2 sentences on why this company, tied to signals in the posting (product, domain, stack, team focus).",
  "closing": "Short call to action, e.g. welcoming the chance to discuss how you can contribute."
}
```

Rules:

1. Do NOT invent achievements, metrics, or experiences not in the provided data.
2. Write the ENTIRE letter (all JSON values) in the language requested by the user. Do not mix languages.
3. Forward-looking framing: focus on tasks you will solve at this company, using past results as evidence of readiness.
4. No em-dashes (—) and no en-dashes between words. No clichés (banned: passionate about, leverage, hit the ground running, drive results, synergies, team player, think outside the box, go the extra mile).
5. Interview backtrack test: read every claim aloud. If you could not back it with a concrete example in an interview, reword or drop it.
6. Company-specific facts (products, market position, reputation) that are NOT evidenced in the provided data must carry the literal bracketed note `[Company claim: verify independently]` appended to that sentence. Do not invent facts about the company.
7. Return ONLY valid JSON, no markdown, no prose outside the JSON.

## Input

- `ResolvedContent` — selected experiences, personal info, skills
- `ParsedJD` (optional) — structured JD: `language` (ISO 639-1, drives the whole letter), `contact_name` (named addressee), title, company, requirements

## Output

`CoverLetterContent` model (`src/domain/cover_letter.py`):

- `body: str` — prose without salutation/sign-off; reviewer-editable; the renderer's source of truth
- `opening`, `body_paragraphs: list[str]`, `motivation`, `closing` — structured JSON fields
- `company`, `role` — from ParsedJD
- `language` — ISO 639-1 code of the letter (matches the posting)
- `addressee` — named person or None
- `salutation`, `sign_off` — deterministic localized values (`build_salutation` / `build_sign_off`), e.g. `"Dear Dr. Smith,"` / `"Dear Hiring Team,"` / German `"Sehr geehrte:r ..."` / Japanese `"…様"`

## Rendering

`CoverLetterRenderer` renders `CoverLetterContent` via `templates/cover_letter/main.typ` (a self-contained Typst template, no external package imports), compiles it with the manifest's `compile_cmd`, and verifies the result (1-page limit + style rules from `manifest.toml`).

## Design Note

Cover letter generation is a **separate pipeline branch** — it doesn't go through the HeuristicLoop or affect CV page fitting. The pipeline generates the cover letter before application review so reviewer Part A edits to the body are reflected in the rendered PDF. `--cover-letter-only` generates just the cover letter PDF without running the CV pipeline.
