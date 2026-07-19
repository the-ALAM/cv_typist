---
name: glossary
description: Terms, abbreviations, tool names used in cv_typist / ACTE
metadata:
  type: project
  updated: 2026-07-19
  commit: initial
---

# Glossary

| Term | Meaning |
|------|---------|
| ACTE | Agentic CV Tailoring Engine — the full system |
| MasterExperience | Pydantic model for the user's full career data (from YAML) |
| TailoredConfig | Pydantic model for generation parameters (page limit, flags) |
| ResolvedContent | Typed boundary between AI selection and layout |
| GenerationArtifact | Output container with PDF bytes, action log, warnings |
| GenerationState | Frozen dataclass tracking current page count, actions, warnings |
| HeuristicLoop | Deterministic page-fitting state machine (A→B→C→D) |
| AgenticLoop | AI-guided alternative using LLM advisor per iteration |
| GroundingGuard | Hallucination detector (regex fast-path + LLM fallback) |
| SelectionAgent | LLM-based experience scorer by JD relevance |
| LoopAdvisor | LLM that chooses the next adjustment strategy |
| LiteLLMClient | Wrapper around litellm with exponential backoff retries |
| Typst | Typed markup language for PDF compilation (typst-py) |
| Jinja2 | Python templating engine for rendering `.typ.j2` files |
| `\| te` | Jinja2 filter that escapes Typst special characters |
| Skill file | Externalized prompt in `skills/*.md`, loaded at runtime |
| ParsedJD | Structured job description extraction (Phase 5) |
| KeywordCoverage | ATS keyword audit result (Phase 5) |
| GapReport | Requirement gap analysis output (Phase 5) |
| Pydantic | Data validation library (models with validators + bounds) |
| litellm | Universal LLM client library (supports 100+ providers) |
| uv | Python package manager (replaces pip + venv) |
| ruff | Python linter + formatter (replaces flake8 + black + isort) |
| ContentCache | File-based JSON cache keyed by SHA256 of inputs |
| `pyproject.toml` | Single-source Python project config |

## See Also

- [domain.md](domain.md) — detailed rules for each term's behavior
- [architecture.md](architecture.md) — how these components connect
