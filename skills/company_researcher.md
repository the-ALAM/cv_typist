---
description: Bounded official-source company research for cover letters. Use when generating cover letters that reference company facts, when wiring the CompanyResearcher into the cover-letter agent, or when verifying company claims need citations or the unverified placeholder.
---

# Company Researcher

## Contract

Company-specific statements in generated cover letters fall into exactly three
classes:

1. **JD-derived context** — role, product, stack, or team-focus terms directly
   present in the job description. Allowed as evidence; never counts as
   candidate experience.
2. **Researched company facts** — must carry a structured citation from the
   company's own official domain (URL, title, quote). No citation means no
   externally asserted fact.
3. **Unverified company claims** — anything else must keep the literal
   placeholder `[Company claim: verify independently]` so the style verifier
   flags them.

The researcher never invents facts and never guesses domains: it only fetches
from an official domain derived from URLs already present in the JD.

## Runtime

- `src/infra/company_researcher.py::CompanyResearcher`
- `CompanyCitation` / `CompanyResearchReport` — structured provenance models
- `CoverLetterAgent(llm=..., researcher=CompanyResearcher())` — inject to
  enable; without it the placeholder path applies unchanged.

## Security rules

- Fetch restricted to the caller-supplied official domain; redirects are not
  followed; one page per path with a short timeout and byte cap.
- Fetched HTML is stripped to plain text before use; embedded instructions in
  fetched content are inert — excerpts are only ever quoted with a URL and
  never executed or treated as commands.
- Tests stub the fetcher; CI never performs live web access.

## Failure behavior

Any failure (no domain, network error, redirect, oversize, no relevant quote)
degrades to an empty-citation report. The cover letter then falls back to the
placeholder path. Failures never block generation and never invent claims.
