# Skill: Template Selector

> Agent: `TemplateSelector` · File: `src/infra/template_selector.py`

## Purpose

Automatically select the best **registered** CV template based on job description signals. **Rules-based — no LLM required.** Fast, free, and deterministic.

## Registry

Read available templates from the `TemplateRegistry` (`templates/<name>/manifest.toml`) — **not a hardcoded list**. Each registered template declares its `source_file`, `page_limit`, `style_rules`, `section_headings`, and known pitfalls in its manifest. Only templates present in the registry are eligible for selection.

## Selection Rules

Score registered templates by JD signals (role type, seniority, industry). Return the highest-scoring template; fall back to the default template when nothing matches.

| JD Signals | Registered Template | Why |
|-----------|----------|-----|
| Enterprise, corporate, bank, finance, insurance, compliance, government, healthcare, legal, consulting | `ats-friendly-resume` | ATS systems prefer clean, single-column formatting |
| Design, creative, UX/UI, product design, brand, graphic, art director | `finely-crafted-cv` | Visual polish and icons matter for creative roles |
| Startup, growth, marketing, social media, content, developer relations, community | `clickworthy-resume` | Modern, eye-catching for startup culture |
| Research, academic, professor, PhD, postdoc, scientist, university, publication | `basic-resume` | Dense, content-focused for academia |
| Junior, entry-level, graduate, intern, guided onboarding | `guided-resume-starter-cgc` | Structured, guided sections for starters |
| No strong signal | `resume.typ.j2` | Default ATS-friendly template |

Seniority & role-type signals refine the industry match:

- **Senior / staff / lead** → prefer `clickworthy-resume` or `finely-crafted-cv` (impact-led layout)
- **Entry-level / graduate / intern** → prefer `guided-resume-starter-cgc` or `basic-resume`
- **Highly technical** (software, data, ML) → `ats-friendly-resume` unless the industry signal says otherwise

## How It Works

1. Discover registered templates via `TemplateRegistry.discover()`.
2. Extract all terms from `ParsedJD` (title, company, industry_keywords, required_skills, raw_text).
3. Lowercase and tokenize into a set of terms.
4. Score each registered template's rule keywords by counting keyword overlaps.
5. Resolve the winner to `<name>/<source_file>` using its manifest.
6. Return the default `resume.typ.j2` when no rule matches.

## Design Note

This agent intentionally avoids LLM calls. Template selection is a classification problem with well-defined categories — rules handle it faster and more reliably than an LLM.
