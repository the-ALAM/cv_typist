---
name: domain
description: Domain-specific rules, failure patterns, and invariants for CV tailoring
metadata:
  type: project
  updated: 2026-09-02
  commit: 0584a21
---

# Domain

## The Talos Config → `TailoredConfig`

The user's configuration file (`data/config.yaml`) maps to `TailoredConfig` (Pydantic model in `domain/models.py`). Key fields:

- `max_pages` — target page count (drives HeuristicLoop termination)
- `agentic_loop` — enables LLM-guided layout instead of deterministic
- `enhance_bullets`, `generate_summary`, etc. — Phase 5 agent feature flags
- `min_font_size_pt` — floor for font binary search in Step B

## The Master Experience → `MasterExperience`

The user's career data (`data/master.yaml`) maps to `MasterExperience` (Pydantic model). Contains:

- `experiences` — list of `ExperienceItem` with `id`, `company`, `role`, `bullets`, etc.
- `skills`, `projects`, `education` — optional sections
- Validation: all experience `id` fields must be unique (enforced by `@model_validator`)

## The Job Description → `ParsedJD`

Structured extraction from raw job description text. Fields:

- `title`, `company` — basic metadata
- `requirements` — list of `SkillRequirement` (name, level, is_required)
- `summary` — one-paragraph JD overview

## ResolvedContent Boundary Rules

`ResolvedContent` is the typed boundary between AI and layout:

| Goes IN | Stays OUT |
|---------|-----------|
| Selected experiences with match scores | Raw LLM output |
| Grounding-verified entities | Hallucinated entities |
| Rephrased bullets (optional) | Original unselected experiences |
| Section order decisions | Anything unreviewed by GroundingGuard |

**Never** bypass ResolvedContent to inject AI data directly into the renderer.

## Page Fitting Rules

The HeuristicLoop adjusts layout in a fixed order:

1. **Step A (Spacing)** — reduce margins + gutters; stall detection after 3 iterations with <0.5% improvement → fast-forward to B
2. **Step B (Font)** — binary search font from current size to `min_font_size_pt`; if monotonicity violated (page count goes up when font goes down), fall back to linear descent from original size
3. **Step C (Section Pruning)** — remove sections in order: skills → projects → education
4. **Step C-item (Experience Pruning)** — remove lowest-scored experiences; score formula: `alpha * llm_match_score + (1-alpha) * priority` (alpha configurable)
5. **Step D** — emit oversized warning, return artifact as-is

## Script Escaping in Typst Templates

Every user-supplied string in `templates/resume.typ.j2` must use the `| te` filter:

```typst
#let name = "{{ user.name | te }}"
```

The `te` filter escapes `\`, `"`, `#` for Typst. Skipping it causes:
- Compilation errors
- Injection of unintended formatting
- Silent data corruption in generated PDF

## Layer Import Rules

- `application/loop.py` MUST NOT import from `infra/` (enforced by `tests/application/` import tests)
- `domain/` MUST NOT import from `src.*` at all (pure layer)
- `application/ports.py` defines protocol abstractions — the only `application/` types that `infra/` may depend on
- `src/evals/` sits beside the four layers: it imports domain/application/infra like `entrypoints/` does. The one back-edge — `infra/run_artifacts.py` → `evals.promotion` (for `skill_versions` in manifests) — is a LAZY call-time import to avoid the module cycle (`evals.runner` → `infra.run_artifacts`). It degrades to `{}` on any failure; generation must never break on eval bookkeeping.

## Exception Hierarchy

All custom exceptions inherit from `ACTEError` (`domain/exceptions.py`):

```
ACTEError
├── ConfigError          — invalid YAML/config
├── RenderError          — Typst compilation failure
├── LoopError            — loop exceeded iterations
├── SelectionError       — AI selection failed
├── GroundingError       — hallucination detected
├── CacheError           — cache read/write failure
└── AgentError           — Phase 5 agent failure
     ├── IngestionError
     ├── JDParseError
     ├── SummaryError
     ├── GapAnalysisError
     └── CoverLetterError
```

## Failure Patterns

| Pattern | Symptom | Fix |
|---------|---------|-----|
| Missing `\| te` filter | Typst compilation error on `"` or `#` in user text | Add filter to template |
| Layer violation | ImportError in tests | Move import to `infra/` or use lazy import |
| State mutation | `GenerationState` modified in place | Use `apply_action()` to get new instance |
| Cache serving stale content | AI changes not reflected in PDF | Check `allow_rephrasing` in cache key |
| Loop never converges | Page count oscillates | Check monotonicity guard in Step B |
| Advisor failure loop | AgenticLoop burns LLM calls | Verify deterministic fallback kicks in |

## See Also

- [architecture.md](architecture.md) — how domain rules map to layers
- [glossary.md](glossary.md) — terminology reference
