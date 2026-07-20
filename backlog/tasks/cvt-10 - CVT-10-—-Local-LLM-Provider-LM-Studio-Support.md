---
id: CVT-10
title: CVT-10 — Local LLM Provider (LM Studio) Support
status: Done
assignee:
  - agent
created_date: '2026-07-20 12:15'
updated_date: '2026-07-20 12:18'
labels: []
dependencies: []
priority: medium
ordinal: 14000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Add support for local LLM providers like LM Studio running at http://localhost:1234/v1.

Changes needed:
1. LiteLLMClient: add api_base param; auto-set for lmstudio provider
2. CLI: add --api-base option
3. provider_models.py: add LM Studio models endpoint query
4. .env.example: document LM_STUDIO_BASE_URL
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 --provider lmstudio works and auto-sets api_base to http://localhost:1234/v1
- [x] #2 --api-base option available on CLI to override default
- [x] #3 GET /models includes lmstudio provider with available local models
- [x] #4 Provider listed as not configured if LM Studio server unreachable
- [x] #5 Existing tests pass
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
## CVT-10 — Local LLM Provider (LM Studio) Support — Summary

All 5 acceptance criteria met.

### Changes

**`src/infra/llm.py`** — Added `api_base` parameter to `LiteLLMClient`. Auto-defaults to `http://localhost:1234/v1` when `provider="lmstudio"`. Passes through to `litellm.completion(api_base=...)`.

**`src/entrypoints/cli.py`** — Added `--api-base` option to `generate`, `ingest`, and `quick_apply` commands, threading to `LiteLLMClient`.

**`src/infra/provider_models.py`** — Added `_query_lmstudio()` function. Queries `LM_STUDIO_BASE_URL/models` (default: `http://localhost:1234/v1/models`). Returns `configured: false` if server is unreachable.

**`.env.example`** — Added `LM_STUDIO_BASE_URL` comment.

### How to use

```bash
# With provider flag (auto-sets api_base)
uv run python -m src.entrypoints.cli generate \
  --master data/master_example.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt \
  --provider lmstudio

# Or with explicit model + custom api_base
uv run python -m src.entrypoints.cli generate \
  --master data/master_example.yaml \
  --config data/config_example.yaml \
  --jd data/job_description.txt \
  --model qwen2.5-7b-instruct \
  --api-base http://localhost:1234/v1
```

The model names returned by `GET /models` (or `/models` in Telegram) are the ones LM Studio has loaded — use those as `--model`.
<!-- SECTION:FINAL_SUMMARY:END -->
