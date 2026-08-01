---
id: CVT-19
title: 'Deterministic Fast Path: JD Parse, Scoring, Selection'
status: To Do
assignee: []
created_date: '2026-07-21 00:55'
labels:
  - core
  - deterministic
  - fast-path
dependencies: []
priority: high
ordinal: 23000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Build the deterministic fast path that generates a tailored CV in <3s without any LLM calls.

**Requirements:**
- Parse JD with regex/rules: extract years_required, required_skills, preferred_skills, role_level, industry
- Compute total years of experience from master profile (handle overlapping dates, 'Present', various formats)
- Score each experience: years_match(40%) + skill_overlap(40%) + seniority_match(20%)
- Select top-N experiences, projects, skills based on scores
- Order sections by JD type (startup/projects-first, enterprise/skills-first, academic/education-first)
- Render PDF via existing typst pipeline

**Implementation:**
- New file: src/infra/deterministic.py
- Functions: parse_jd_deterministic(), compute_years(), score_experience(), select_content(), order_sections()
- Pipeline.fast_path(master, jd_text, config) -> GenerationArtifact
- No LLM dependencies, pure Python

**Acceptance:**
- parse_jd_deterministic() extracts years, skills, role_level from 20 test JDs correctly
- compute_years() handles overlapping dates, Present, gaps correctly
- score_experience() produces deterministic scores for same inputs
- fast_path generates PDF in <3s end-to-end
- Output PDF has correct experiences selected and ordered
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 parse_jd_deterministic extracts requirements correctly
- [ ] #2 compute_years handles edge cases
- [ ] #3 score_experience is deterministic
- [ ] #4 fast_path <3s end-to-end
- [ ] #5 PDF has right experiences selected and ordered
<!-- AC:END -->
