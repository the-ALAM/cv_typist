---
framework_version: 1.0.0
updated: 2026-08-02
---

# Candidate Profile — Single Source of Truth

> This file is the **only** source of truth for user facts. It is parsed at load time by
> `src/infra/profile_loader.py` into a `MasterExperience` (+ `TailoredConfig`). There is no
> separate `data/master.yaml` to maintain.
>
> **Write-back rule:** when a fact is confirmed, corrected, or supplied in chat, update **this
> file only**. The YAML is regenerated from here on next load.
>
> **Source tags:** every fact carries one of
> `[source: user_confirmed]` / `[source: document_ingest]` / `[source: imported]`.
> Facts without an explicit tag default to `[source: imported]`.
>
> Edit with `cv-typist profile-edit`, or by hand (format is validated on load).

## Identity

- **Name:** Jordan Lee [source: user_confirmed]
- **Location:** Berlin, Germany [source: user_confirmed]
- **Email:** jordan.lee@example.com [source: user_confirmed]
- **Phone:** +49 30 1234 5678 [source: user_confirmed]
- **LinkedIn:** linkedin.com/in/jordanlee [source: user_confirmed]
- **GitHub:** github.com/jordanlee [source: user_confirmed]
- **Portfolio:** jordanlee.dev [source: user_confirmed]
- **Languages:** English (native), German (B2) [source: user_confirmed]
- **Status:** Open to work [source: user_confirmed]

## Education

### edu-001 — M.Sc. Computer Science @ Technical University of Munich
- **Institution:** Technical University of Munich
- **Location:** Munich, Germany
- **Degree:** M.Sc. Computer Science
- **Date:** 2017 – 2019 [source: document_ingest]

### edu-002 — B.Sc. Computer Science @ University of Warsaw
- **Institution:** University of Warsaw
- **Location:** Warsaw, Poland
- **Degree:** B.Sc. Computer Science
- **Date:** 2013 – 2017 [source: document_ingest]

## Experience

### exp-001 — Senior Software Engineer @ Acme Corp
- **Company:** Acme Corp
- **Role:** Senior Software Engineer
- **Date:** 2022-01 – 2024-03
- **Priority:** 0.95
- **Keywords:** Python, FastAPI, Kafka, PostgreSQL, Docker, AWS
- **Bullets:**
  - Designed and shipped a Python/FastAPI microservice handling 50k req/day
  - Led migration from monolith to event-driven architecture (Kafka)
  - Mentored 3 junior engineers; introduced team-wide ADR practice
  [source: document_ingest]

### exp-002 — Software Engineer @ Beta Startup
- **Company:** Beta Startup
- **Role:** Software Engineer
- **Date:** 2019-06 – 2021-12
- **Priority:** 0.75
- **Keywords:** Python, Django, REST, CI/CD, GitHub Actions
- **Bullets:**
  - Built REST APIs in Django serving 200+ enterprise clients
  - Reduced CI pipeline duration by 40% via parallel test sharding
  [source: document_ingest]

### exp-003 — Junior Developer @ Small Agency
- **Company:** Small Agency
- **Role:** Junior Developer
- **Date:** 2017-09 – 2019-05
- **Priority:** 0.3
- **Keywords:** PHP, WordPress, Git, MySQL
- **Bullets:**
  - Maintained PHP/WordPress sites for 15 client accounts
  - Introduced Git-flow branching to a team previously using FTP deploys
  [source: document_ingest]

### exp-004 — Data Engineer @ O'Brien & Partners
- **Company:** O'Brien & Partners
- **Role:** Data Engineer
- **Date:** 2021-01 – 2022-06
- **Priority:** 0.6
- **Keywords:** Python, Spark, Airflow, Grafana, PostgreSQL
- **Bullets:**
  - Built ETL pipeline processing 2M+ records/day with a 99.5% SLA
  - Reduced storage cost by 35% via partitioning strategy on "hot" tables
  [source: document_ingest]

### exp-005 — DevOps Engineer @ CloudScale Inc
- **Company:** CloudScale Inc
- **Role:** DevOps Engineer
- **Date:** 2020-03 – 2021-06
- **Priority:** 0.85
- **Keywords:** Terraform, Ansible, Kubernetes, AWS, Docker, CI/CD
- **Bullets:**
  - Automated infrastructure provisioning with Terraform / Ansible
  - Managed Kubernetes clusters serving production workloads at scale
  - Implemented zero-downtime deployment strategy across 12 microservices
  [source: document_ingest]

### exp-006 — Research Intern @ University Lab
- **Company:** University Lab
- **Role:** Research Intern
- **Date:** 2016-06 – 2017-08
- **Priority:** 0.2
- **Keywords:** Python, NLP, BERT, scikit-learn, PyTorch
- **Bullets:**
  - Published paper on NLP topic modelling with 23 citations
  - Trained BERT model achieving F1=0.92 on custom NER dataset
  [source: document_ingest]

## Skills

### Languages
- Python [source: document_ingest]
- TypeScript
- Go
- SQL
- Bash

### Frameworks
- FastAPI
- Django
- React
- Node.js
- gRPC

### Cloud
- AWS
- Kubernetes
- Terraform
- Docker
- GitHub Actions

### Data
- PostgreSQL
- Redis
- Kafka
- Spark
- Airflow

### Testing
- Pytest
- Playwright
- Jest
- Locust

## Projects

### proj-001 — Realtime Observability Platform
- **Date:** 2023-04 – 2024-02
- **Tech:** Go, Kafka, ClickHouse, Grafana
- **URL:** https://github.com/jordanlee/observability-platform
- **Bullets:**
  - Built a streaming ingestion service handling 1.2M events/min
  - Designed ClickHouse schemas that reduced query latency by 60%
  - Implemented alerting rules and SLO dashboards for 15 services
  [source: imported]

### proj-002 — CV Tailoring CLI
- **Date:** 2022-08 – 2023-01
- **Tech:** Python, Jinja2, Typst
- **URL:** https://jordanlee.dev/projects/cv-typist
- **Bullets:**
  - Created a resume generator with configurable templates and theming
  - Added YAML validation and safe template escaping for user inputs
  [source: imported]

## Certifications

- **AWS Certified Solutions Architect – Associate** — AWS, 2023 [source: user_confirmed]
- **Certified Kubernetes Administrator** — CNCF, 2022 [source: user_confirmed]

## Publications

- **Topic Modelling at Scale** — Lee, J., 2021. Journal of NLP Systems. [source: document_ingest]
- **Event-Driven Microservices** — Lee, J. & Novak, A., 2023. Engineering Blog. [source: document_ingest]

## Awards

- **Team Excellence Award** — Acme Corp, 2023 [source: imported]
- **Hackathon Winner — Fintech Track** — Berlin Hackathon, 2022 [source: imported]

## Behavioral Profile

Reference: @skills/10-behavioral-profile.md
- Personality snapshot: analytical, low-ego, impact-driven [source: user_confirmed]
- Preferred working style: async-first, written decisions, blameless reviews [source: user_confirmed]

## Career Goals

- Lead backend platform teams at a product-led startup [source: user_confirmed]
- Keep a hands-on engineering component in any leadership role [source: user_confirmed]

## Target Sectors

- Fintech
- SaaS / B2B platforms
- Developer tooling

## Deal-Breakers

- No relocation outside Berlin area [source: user_confirmed]
- No on-call rotations with weekly paging [source: user_confirmed]

## Configuration

# Optional — TailoredConfig overrides. Section may be removed entirely.
max_pages: 1
min_font_size_pt: 8.5
alpha: 0.5
