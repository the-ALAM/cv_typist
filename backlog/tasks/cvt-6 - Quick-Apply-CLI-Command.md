---
id: CVT-6
title: Quick-Apply CLI Command
status: Done
assignee: []
created_date: '2026-07-19 18:07'
updated_date: '2026-07-19 19:37'
labels: []
dependencies: []
references:
  - src/entrypoints/cli.py
  - src/application/pipeline.py
modified_files:
  - src/entrypoints/cli.py
ordinal: 6000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Add a one-shot `quick-apply` CLI command that accepts a job description file or stdin and generates a tailored CV PDF using the existing pipeline with sensible defaults.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Command accepts --jd-file path or reads JD from stdin
- [x] #2 Uses default config (data/config_example.yaml) and master profile (data/master_example.yaml)
- [x] #3 Generates PDF to output directory with auto-named file
- [x] #4 Supports --output-dir flag for custom output location
- [x] #5 Handles errors gracefully with user-friendly messages
- [x] #6 Includes --help text explaining usage
- [x] #7 Works without any LLM configured (non-AI path)
- [x] #8 Integration test verifies end-to-end flow
<!-- AC:END -->



## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Implemented quick-apply CLI command that accepts job description from file or stdin, uses default config/master profiles, and generates tailored CV PDF with auto-generated filename. Fixed existing CLI test to use subcommand syntax. Added 2 new tests for the command. All 222 tests pass.
<!-- SECTION:FINAL_SUMMARY:END -->
