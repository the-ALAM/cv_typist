---
name: index
description: Canonical entry point — progressive disclosure to all project context
metadata:
  type: project
  updated: 2026-12-23
  commit: fc58e1e
---

# .memory — CV Typist / ACTE Knowledge Bundle

## Always load first

| File | When |
|------|------|
| [agent-playbook.md](agent-playbook.md) | Orientation, verified gates, invariants, edit/merge recipes (start here as an agent) |
| [project.md](project.md) | Current state, open issues, test counts |
| [philosophy.md](philosophy.md) | Before any architectural decision |
| [architecture.md](architecture.md) | Layer rules, data flow, loop strategies |

## On-demand (load when topic is relevant)

| Topic | File | One-liner |
|-------|------|-----------|
| Domain-specific rules | [domain.md](domain.md) | ResolvedContent boundary, page fitting, fact-flow invariant, layer import rules |
| Glossary | [glossary.md](glossary.md) | ACTE, Talos, ResolvedContent, HeuristicLoop, LiteLLM |
| Roadmap | [roadmap.md](roadmap.md) | Milestone status, future plans |
| **Eval flywheel** | [architecture.md](architecture.md#evaluation-flywheel-src-evals-cvt-22-family) | Corpus, hard gates, live compare, feedback, promotion/rollback (CVT-22) |
| **User workflows guide** | [../docs/usage-workflows.md](../docs/usage-workflows.md) | Cold start from existing CV, JD input, JD iteration, anti-hallucination + consistency guarantees |
| **Full feature inventory** | [../docs/system-features.md](../docs/system-features.md) | All 50+ features across core + ai-job-search integration |

## See Also

- [CLAUDE.md](../CLAUDE.md) — hard rules, session canary, commit discipline, commands
- [docs/](../docs/) — architecture guide, status, phase docs, system features
- [SETUP.md](../SETUP.md) — comprehensive setup guide (Typst-native, profile SSOT, apply workflow)
- [docs/STATUS.md](../docs/STATUS.md) — verified merged status + measured gates
- Backlog handoff: `backlog doc view doc-10` (reliability/agent handoff) and `doc-8` (eval flywheel action plan)
