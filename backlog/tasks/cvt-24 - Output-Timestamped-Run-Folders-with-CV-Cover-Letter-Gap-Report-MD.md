---
id: CVT-24
title: 'Output: Timestamped Run Folders with CV, Cover Letter, Gap Report (MD)'
status: To Do
assignee: []
created_date: '2026-07-21 09:06'
labels:
  - core
  - output
  - ux
dependencies: []
priority: high
ordinal: 28000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Each generation creates a timestamped folder with all artifacts.

**Requirements:**
- Output dir: output/runs/YYYYMMDD_HHMMSS_{job_id}/
- Files written:
  - cv.pdf (main output)
  - cover_letter.md (if generated)
  - gap_report.md (structured markdown, not just JSON)
  - metadata.json (config, JD hash, scores, iteration info)
  - resolved_content.json (for debugging/reproducibility)
- Gap report markdown format:
  

**Implementation:**
- Modify: src/infra/renderer.py or new src/infra/output.py
- Pipeline.run() creates run dir, writes all artifacts
- GapAnalysisAgent returns structured data for MD generation
- Config: output_dir base (default: output/runs)

**Acceptance:**
- Every generation creates timestamped folder
- Folder contains cv.pdf, cover_letter.md, gap_report.md, metadata.json
- Gap report markdown is human-readable and structured
- metadata.json enables full reproducibility
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Timestamped folder created per generation
- [ ] #2 All artifacts written: pdf, cover_letter.md, gap_report.md, metadata.json
- [ ] #3 Gap report markdown is structured and readable
- [ ] #4 metadata.json enables reproducibility
<!-- AC:END -->
