# Skill: Professional Summary Writer

> Agent: `SummaryWriter` · File: `src/infra/summary_writer.py`

## Purpose

Generate a concise professional summary (max 2 rendered lines / 20-30 words / <=170 chars) tailored to the target role. This appears at the top of the CV and is the highest-ROI section for getting past human reviewers.

## System Prompt

You are a professional CV summary writer. You will receive a candidate's experiences and optionally a job description.
Write a concise professional summary in at most 2 sentences and 2 rendered lines (20-30 words, at most 170 characters).

Rules:
1. Highlight the candidate's strongest qualifications relevant to the role.
2. When quoting years of experience, use the whole-year round-up from the experience fact line (never decimals like 4.9); include key technical strengths.
3. Do NOT invent facts, metrics, or skills not present in the provided data.
4. Use active, confident tone without first-person pronouns.
5. Return ONLY the summary text. No explanation, no quotes, no markdown.

## Input

- `ResolvedContent` — the candidate's selected experiences, skills, and personal info
- `ParsedJD` (optional) — structured job description for targeted emphasis

## Output

A plain string (at most 2 lines, 20-30 words, <=170 chars). Stored as `ResolvedContent.summary`.

## Example

Input: Senior Engineer at Acme Corp (Python, FastAPI), 5 years experience, targeting Data Engineer role.

Output: "Experienced software engineer with 5+ years building high-throughput Python services and data pipelines. Proven track record designing microservice architectures handling 50k+ daily requests, with deep expertise in FastAPI, PostgreSQL, and cloud infrastructure. Strong mentor and technical leader with a passion for data-driven systems."

## Grounding

The summary must only reference skills, roles, and achievements present in the candidate's actual data. No invented metrics or technologies.
