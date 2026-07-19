---
id: CVT-1
title: Multi-Provider LLM Support
status: Done
assignee:
  - agent
created_date: '2026-07-19 16:30'
updated_date: '2026-07-19 17:02'
labels: []
dependencies: []
priority: high
ordinal: 1000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Currently the system only supports OpenAI via OPENAI_API_KEY. We need to:\n- Update .env.example to show all supported providers (ANTHROPIC_API_KEY, OPENROUTER_API_KEY, etc.)\n- Update src/infra/llm.py LiteLLMClient to accept configurable provider/env var\n- Update src/entrypoints/cli.py to allow specifying provider\n- Update README.md docs with all supported providers\n\nLiteLLM already supports all these — this is just configuration wiring.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 CLI accepts --provider flag (e.g., openai, anthropic, openrouter)
- [x] #2 .env.example documents all supported provider env vars
- [x] #3 LiteLLMClient accepts configurable model, provider, api_key, and env_var_name
- [x] #4 README documents all supported providers
- [x] #5 Existing tests continue to pass with default OpenAI behavior
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Plan

### Overview
LiteLLM already supports dozens of providers — this is purely a configuration wiring task. The model name prefix (e.g., `gpt-`, `claude-`) tells LiteLLM which provider to use and which env var to read for the API key.

### Files to change

1. **`src/infra/llm.py` — `LiteLLMClient.__init__`** (AC #3)
   Add optional `provider`, `api_key`, `env_var_name` params.
   - `provider`: prepend as `"provider/model"` if model name has no `/`.
   - `api_key`: pass through to `litellm.completion(api_key=...)`.
   - `env_var_name`: read key from that env var as fallback.

2. **`src/entrypoints/cli.py`** (AC #1)
   Add `--provider` option to `generate` and `ingest` commands. Pass to `LiteLLMClient`.

3. **`.env.example`** (AC #2)
   Document `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `GROQ_API_KEY`, `DEEPSEEK_API_KEY`.

4. **`README.md`** (AC #4)
   Expand env vars table. Add "Supported LLM Providers" section with examples.

5. **Tests** (AC #5)
   No test changes needed — all existing tests mock `LLMClientPort`. Default behavior preserved.
<!-- SECTION:PLAN:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
## CVT-1 — Multi-Provider LLM Support — Summary

All 5 acceptance criteria met. The implementation adds multi-provider support to the cv_typist system:

### Changes made

1. **`src/infra/llm.py`** — `LiteLLMClient.__init__` extended with `provider`, `api_key`, `env_var_name` params. Prepend logic for provider prefix, env var fallback for API key, and passthrough to `litellm.completion()`.

2. **`.env.example`** — Documents 6 common provider env vars (OpenAI, Anthropic, Google, OpenRouter, Groq, DeepSeek) with link to full list.

3. **`src/entrypoints/cli.py`** — `--provider` flag added to `generate` and `ingest` commands; hidden `--api-key` and `--env-var-name` options also available.

4. **`README.md`** — Expanded env vars table; added "Supported LLM Providers" section with model name examples per provider.

### Test results
- 218 passed, 1 pre-existing failure (test_cli_writes_pdf — Typer subcommand issue, unrelated)
- No regressions from changes
<!-- SECTION:FINAL_SUMMARY:END -->
