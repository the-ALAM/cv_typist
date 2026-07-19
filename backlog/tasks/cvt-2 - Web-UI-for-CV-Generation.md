---
id: CVT-2
title: Web UI for CV Generation
status: To Do
assignee: []
created_date: '2026-07-19 16:30'
updated_date: '2026-07-19 19:21'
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
