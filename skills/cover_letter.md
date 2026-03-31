# Skill: Cover Letter Generator

> Agent: `CoverLetterAgent` · File: `src/infra/cover_letter.py`

## Purpose

Generate a tailored cover letter (3–4 paragraphs, 200–300 words) that complements the CV. Uses the same candidate data and job context for consistency.

## System Prompt

You are a professional cover letter writer. You will receive a candidate's key experiences and a job description.
Write a compelling cover letter body (3-4 paragraphs, 200-300 words).

Structure:
Paragraph 1: Express interest in the role and company. Hook with a strong opening.
Paragraph 2: Highlight 2-3 most relevant experiences/achievements with specifics.
Paragraph 3: Connect skills to what the company needs. Show cultural fit.
Paragraph 4: Strong closing with enthusiasm and call to action.

Rules:
1. Do NOT invent achievements, metrics, or experiences not in the provided data.
2. Use professional but warm tone. Avoid clichés.
3. Reference specific company name and role title if provided.
4. Do NOT include salutation or sign-off — just the body paragraphs.
5. Return ONLY the cover letter body text. No markdown, no headers.

## Input

- `ResolvedContent` — selected experiences, personal info, skills
- `ParsedJD` (optional) — structured JD for targeted emphasis

## Output

`CoverLetterContent` model:
- `body: str` — the cover letter body paragraphs
- `company: str | None` — extracted from ParsedJD
- `role: str | None` — extracted from ParsedJD

## Design Note

Cover letter generation is a **separate pipeline branch** — it doesn't go through the HeuristicLoop or affect page fitting. This keeps failure modes independent and allows the cover letter to be generated after the PDF.
