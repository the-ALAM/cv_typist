# Skill: Writing Style Guardrails

> Verifier: `StyleVerifier` (deterministic, no LLM) · File: `src/infra/style_verifier.py`

## Purpose

Guard every user-facing document (CV bullets, professional summary, cover letter)
against writing patterns that read as cliché, exaggerate, or fall apart in an
interview. This is a **deterministic** guardrail: rules below are parsed at
runtime from this file and enforced with string/regex checks — no LLM.

Two skills from this family are referenced:
- `02-behavioral-profile.md` (Phase 9) — tone alignment is checked **only if** that
  file exists. When absent, tone checks degrade gracefully (SKIPPED).

## Rules

1. **No em-dashes.** Never use an em-dash (`—`) in prose. En-dashes (`–`) are
   allowed only in numeric/date ranges (`2022-01 – 2024-03`), never between words.
2. **No clichés.** Phrases in the deny-list below are banned verbatim.
3. **No unverified company claims.** Any sentence that asserts a claim about the
   employer must carry a source citation (`[source: ...]` or `(source: ...)`).
4. **Interview backtrack test.** Before shipping, read every claim aloud: if you
   could not back it with a concrete example in an interview, reword or drop it.
5. **Forward-looking framing.** Bullets state what you did and the outcome, not a
   static duty list; cover letters point at what you will do at this company.
6. **Cover letter structure.** Opening → body (task-solving focus) → motivation /
   why this company → company-specific detail → closing.
7. **Bullet style.** Every bullet leads with an action verb (or a bold label) and
   carries specifics: numbers, tools, or measurable outcomes.

## Cliche Deny-List

Phrases below are banned from all output. The style verifier flags any occurrence:

- passionate about
- leverage
- hit the ground running
- drive results
- synergies
- I believe I would be a great fit
- team player
- think outside the box
- go the extra mile

## Company Reference Markers

A sentence is treated as a company claim when it contains one of these references
**and** a superlative phrase from the section below:

- your company
- the company
- this company
- your team

## Superlative Claim Phrases

Assertions built from these phrases about the employer are unverifiable unless a
`[source: ...]` / `(source: ...)` citation is present on the same sentence:

- industry-leading
- market leader
- best-in-class
- world-class
- top-tier
- award-winning
- renowned
- fastest-growing
- leading provider

## Behavioral Profile Tone Alignment

Tone is checked against `02-behavioral-profile.md` when that file exists
(e.g. a Collaborator profile must not ship combative phrasing; a Persuader profile
must not ship over-hedged, hedgy phrasing). If the file is missing this check is
skipped — never invented.

## Usage

- Run standalone: `cv-typist generate --style-check --verify-only --output doc.txt`
- Runs automatically inside the verification loop: every `verify_pdf_output` call
  populates `VerificationResult.style_checks`.
