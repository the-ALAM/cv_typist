# Skill: Template Selector

> Agent: `TemplateSelector` · File: `src/infra/template_selector.py`

## Purpose

Automatically select the best resume template variant based on job description signals. **Rules-based — no LLM required.** Fast, free, and deterministic.

## Rules

| JD Signals | Template | Why |
|-----------|----------|-----|
| Enterprise, corporate, bank, finance, insurance, compliance, government, healthcare, legal, consulting | `ats-friendly-resume/main.typ` | ATS systems prefer clean formatting |
| Design, creative, UX/UI, product design, brand, graphic, art director | `finely-crafted-cv/main.typ` | Visual polish matters for creative roles |
| Startup, growth, marketing, social media, content, developer relations | `clickworthy-resume/resume.typ` | Modern, eye-catching for startup culture |
| Research, academic, professor, PhD, postdoc, scientist, university, publication | `basic-resume/main.typ` | Dense, content-focused for academia |
| No strong signal | `resume.typ.j2` | Default ATS-friendly template |

## How It Works

1. Extract all terms from `ParsedJD` (title, company, industry_keywords, required_skills, raw_text)
2. Lowercase and tokenize into a set of terms
3. Score each template rule by counting keyword overlaps
4. Return the template with the highest score (default if no matches)

## Design Note

This agent intentionally avoids LLM calls. Template selection is a classification problem with well-defined categories — rules handle it faster and more reliably than an LLM.
