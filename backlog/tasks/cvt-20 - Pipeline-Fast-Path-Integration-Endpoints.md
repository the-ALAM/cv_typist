---
id: CVT-20
title: 'Pipeline: Fast Path Integration & Endpoints'
status: To Do
assignee: []
created_date: '2026-07-21 00:55'
labels:
  - core
  - pipeline
  - api
  - cli
  - telegram
dependencies: []
priority: high
ordinal: 24000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Wire fast path into pipeline and expose via API, CLI, Telegram.

**Requirements:**
- Add  and  to TailoredConfig
- Pipeline.run(): if fast_path -> deterministic.py -> render (skip all LLM agents)
- If polish -> run fast_path first, then async enhancements, re-render if accepted
- API: POST /fast-generate (returns PDF fast), POST /generate?polish=true
- CLI: cv-typist generate --fast "JD" | --polish "JD"
- Telegram: /fast command, auto-fast for short JDs, /polish to enhance

**Implementation:**
- Modify: src/application/pipeline.py, src/domain/models.py (TailoredConfig)
- Modify: src/entrypoints/api.py, src/entrypoints/cli.py, src/entrypoints/telegram_bot.py

**Acceptance:**
- /fast-generate returns PDF in <3s
- --fast flag works in CLI
- /fast command works in Telegram
- Polish layer runs async after fast path
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 /fast-generate endpoint returns PDF <3s
- [ ] #2 CLI --fast flag works
- [ ] #3 Telegram /fast command works
- [ ] #4 Polish layer runs async after fast path
<!-- AC:END -->
