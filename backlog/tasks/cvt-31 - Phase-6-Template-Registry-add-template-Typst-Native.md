---
id: CVT-31
title: 'Phase 6: Template Registry + /add-template (Typst-Native)'
status: To Do
assignee: []
created_date: '2026-08-02 09:22'
labels:
  - phase-6
  - template
  - registry
  - typst
  - add-template
  - medium-priority
dependencies: []
priority: medium
ordinal: 35000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Add swappable template registry for Typst (and LaTeX) templates. /add-template interviews for compile command, fonts, style rules, page limit, known pitfalls → runs mandatory test compile → registers. Active template overrides renderer compile command. Based on ai-job-search /add-template but Typst-native.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 TemplateManifest dataclass in domain/template.py: source_ext, compile_cmd, fonts_dir, style_rules, page_limit, known_pitfalls
- [ ] #2 Template registry in infra/template_registry.py: discover templates in templates/, load manifest.toml per template
- [ ] #3 /add-template CLI command: interviews for manifest fields, runs test compile, saves template with [PLACEHOLDER] tokens
- [ ] #4 Active template stored in TailoredConfig.active_template (name) — overrides default compile command in renderer
- [ ] #5 Typst templates supported natively (compile_cmd: 'typst compile {file}'), LaTeX templates supported (compile_cmd: 'lualatex {file}')
- [ ] #6 Manifest includes known_pitfalls (e.g., 'bullet font must match body font', 'orphaned entry titles need 
eedspace')
- [ ] #7 Verification loop reads active template's style_rules and known_pitfalls for targeted checks
- [ ] #8 Templates safe to commit/share: personal data replaced with [PLACEHOLDER] tokens
<!-- AC:END -->
