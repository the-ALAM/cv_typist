---
id: CVT-15
title: Automated Agentic Testing & Flywheel
status: To Do
assignee: []
created_date: '2026-07-20 23:41'
labels:
  - testing
  - flywheel
  - eval
  - regression
dependencies: []
priority: high
ordinal: 19000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Build an automated evaluation flywheel that tests GAN output quality, learns from failures, and continuously improves the system.

**Requirements:**

**1. Test Suite (Eval Harness)**
- Golden dataset: 20-50 (JD, MasterProfile, ExpectedCV) triples
- Metrics per generation:
  - JD match score (Critic overall_score)
  - Keyword coverage (KeywordOptimizer coverage_pct)
  - Grounding pass rate (% bullets passing guard)
  - Layout fit (pages <= max_pages)
  - Section completeness (all required sections present)
  - Quality scores: bullet specificity, quantification, action verbs
- Run modes: CI (fast, 5 cases), Nightly (full suite), On-demand

**2. Failure Capture & Analysis**
- On test failure: capture (JD, Master, GeneratedCV, CritiqueReport, IterationState, Metrics)
- Auto-classify failure type: HALLUCINATION, MISSING_KEYWORD, WEAK_BULLETS, LAYOUT_OVERFLOW, SECTION_GAP, LOW_JD_MATCH
- Store in local eval DB (SQLite/JSONL) with timestamp, config, model used

**3. Learning Flywheel (Continuous Improvement)**
- **Pattern Mining**: Periodically analyze failure DB for recurring patterns
  - "JD requires Kubernetes but never selected" -> add K8s to skill mapping
  - "Bullets lack metrics for sales roles" -> enhance bullet_enhancer prompt for sales
  - "Layout overflow on 2-page limit" -> adjust AgenticLoop prune order
- **Prompt Optimization**: Use failures as few-shot examples to improve Critic/Generator prompts
- **Config Tuning**: Bayesian optimization on GANConfig (target_score, max_iter, alpha) per role category
- **Model Selection**: A/B test LM Studio models (gpt-oss-20b vs others) on eval suite

**4. Feedback Loop Integration**
- Telegram: /eval command runs quick eval, reports health score
- CLI: cv-typist eval --suite quick|full --report html
- API: POST /eval/run returns eval_id, GET /eval/{id}/report
- Dashboard: HTML report with trends, failure patterns, suggested fixes

**Implementation:**
- New package: src/eval/
  - harness.py: Test runner, metric computation
  - dataset.py: Golden dataset loader/manager
  - flywheel.py: Pattern mining, prompt optimization, config tuning
  - storage.py: SQLite eval DB (run_id, timestamp, config, metrics, failures)
  - report.py: HTML/JSON report generator
- CLI command: eval
- API endpoints: /eval/run, /eval/{id}/report, /eval/dashboard
- Telegram: /eval command

**Acceptance:**
- Eval harness runs 5 golden cases in <60s (CI mode)
- Failure DB captures structured failure data
- Flywheel produces actionable insights (prompt diffs, config suggestions)
- HTML dashboard shows trends over time
- /eval command works in Telegram and CLI
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Eval harness runs golden dataset
- [ ] #2 Failure DB captures structured failures
- [ ] #3 Flywheel mines patterns from failures
- [ ] #4 HTML dashboard shows trends
- [ ] #5 Telegram /eval and CLI eval command work
<!-- AC:END -->
