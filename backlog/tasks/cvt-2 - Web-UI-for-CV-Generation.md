---
id: CVT-2
title: Web UI for CV Generation
status: To Do
assignee: []
created_date: '2026-07-19 16:30'
updated_date: '2026-09-01 12:46'
labels: []
dependencies: []
priority: low
ordinal: 2000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Currently CLI-only (Typer) and API-only (FastAPI). Build a simple web interface that:\n- Lets users upload YAML/PDF/JD files\n- Shows generation progress\n- Downloads results\n- Could be a simple Gradio app or FastAPI + HTML templates
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 User can upload master YAML, config, and job description via web form
- [ ] #2 Generation progress is shown in the browser
- [ ] #3 User can download generated PDF
- [ ] #4 Works without any terminal interaction
- [ ] #5 Can be started with a single command (e.g., uv run python -m src.entrypoints.web)
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Staleness review 2026-09-01: CLI (Typer), API (FastAPI), and Telegram bot are all now first-class generation surfaces. Telegram already covers upload-free, mobile, no-terminal interaction, so the original "CLI-only" premise is gone. If a Web UI is ever wanted, rescope it as a thin client over the existing /quick-generate, /tailor, /status, /download endpoints — do not build a parallel generation path. Keep at Low priority / candidate for archive unless the user explicitly wants a browser UI.
<!-- SECTION:NOTES:END -->
