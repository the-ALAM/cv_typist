---
name: roadmap
description: Milestone status and future plans
metadata:
  type: project
  updated: 2026-12-22
  commit: 6d425b0
---

# Roadmap

## Current milestone: M0 — All Phases + ai-job-search Integration Complete

**Status:** ✅ Complete

**Exit gate:** Pipeline produces tailored PDFs from CLI and API with all 5 phases active + 9 ai-job-search integration phases. Reliability baseline complete: required offline gate 24 passed, CI-selected 858 passed, full local 915 passed.

### Completed (Core Phases 1-5)

- [x] Phase 1: CLI & Templating — YAML → Pydantic → Jinja2 → Typst → PDF
- [x] Phase 2: Constraint Engine — HeuristicLoop with A→B→C→D fitting
- [x] Phase 3: AI Integration — SelectionAgent + GroundingGuard + LiteLLM
- [x] Phase 4: API & Persistence — FastAPI with async generation, history, cache
- [x] Phase 5: Agent Skills — 9 agents (Ingestion, JD Parser, Summary, Keywords, Template, Cover Letter, Gap Analysis, Bullets, Section Order)
- [x] Agentic Loop — LLM-guided layout controller
- [x] .memory/ knowledge bundle — this directory

### Completed (ai-job-search Integration Phases 1-8, 10)

- [x] **Phase 1 (CVT-26):** PDF Verification Loop + ATS Text-Layer Checks — `infra/verifier.py`, `domain/verification.py`, `pdftotext` extraction, keyword coverage
- [x] **Phase 2 (CVT-27):** Drafter-Reviewer Two-Agent Pattern — `infra/application_reviewer.py`, Part A (structured edits) + Part B (narrative suggestions), grounding audit
- [x] **Phase 3 (CVT-28):** Job Evaluation Skill + Eligibility Gate — `skills/job_evaluation.md`, `infra/job_evaluator.py`, 5-dimension scoring, eligibility gate
- [x] **Phase 4 (CVT-29):** Profile Consolidation + Write-Back — `data/master.yaml` (SSOT), `infra/profile_loader.py`, `profile-edit` CLI
- [x] **Phase 5 (CVT-30):** Writing Style Guardrails — `skills/03-writing-style.md`, `infra/style_verifier.py`, `--style-check`
- [x] **Phase 6 (CVT-31):** Template Registry + `/add-template` — `infra/template_registry.py`, `domain/template.py`, 5 template manifests
- [x] **Phase 7 (CVT-32):** Application Lifecycle Tracker + `/outcome` — `documents/applications/`, `job_search_tracker.csv`, `outcome record/followup/thankyou/calibrate`
- [x] **Phase 8 (CVT-33):** Security Model — `.claude/settings.json` allowlist, `tools/security_guards.py`, CI workflow
- [x] **Phase 10 (CVT-35):** Cover Letter Generation (Typst) — `infra/cover_letter.py`, `templates/cover_letter/`, language detection
- [x] **Reliability baseline (CVT-40, 43–51):** offline self-contained Typst template + real escaping, stable verifier/run-writer contracts, grounded gap reports, 21-scenario eval corpus, golden PDF/package regression suite, required CI `pdf-quality-gate`, verified status/handoff docs (`doc-8`)

## Next milestone: M1 — Production Hardening

**Status:** Not started; reliability baseline now complete (CVT-40, 43–51)

**Goal:** Make ACTE reliable for regular use with multiple LLM providers and a basic web UI.

### Tasks

- [ ] Add `.claude/hooks/` (session-canary, memory-reminder)
- [ ] Multi-provider LLM support (OpenRouter, Anthropic via litellm)
- [ ] Web UI / real-time preview (GET /preview from 501 → functional)
- [ ] Enhanced error handling & user-facing progress feedback
- [ ] `backlog` MCP integration tracking
- [ ] **Phase 9 (CVT-34): Behavioral Profile Skill** — PI/DISC, strengths, ideal env, energizing/draining tasks
- [ ] **Phase 11 (CVT-36): Salary Benchmarking** — optional, BYO data
- [ ] **Phase 12 (CVT-37): Upstream Update Preview** — check_upstream_updates.py

## Future considerations (M2+)

- Template marketplace / plugin architecture for community templates
- Performance & caching improvements (Redis cache backend, render caching)
- CI/CD pipeline with GitHub Actions
- Docker containerization
- Multi-language CV support
- PDF generation queue / rate limiting

## Deferred

- Auto-update checking for skills/ prompts
- Analytics on selection effectiveness
- A/B testing for template variants

## See Also

- [project.md](project.md) — current state
- [docs/STATUS.md](../docs/STATUS.md) — detailed component inventory
