---
id: CVT-9
title: CVT-6 — Model Listing Endpoint & Telegram Command
status: Done
assignee:
  - agent
created_date: '2026-07-20 11:51'
updated_date: '2026-07-20 12:06'
labels: []
dependencies: []
priority: medium
ordinal: 13000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Users need to discover which model slugs/identifiers are available per provider. Add:
- GET /models API endpoint that queries each provider's models API (OpenAI, Anthropic, OpenRouter, Groq) using configured API keys
- /models Telegram command that displays available models grouped by provider
- The endpoint should return model IDs/slugs in a structured format
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 GET /models returns available models grouped by provider (OpenAI, Anthropic, OpenRouter, Groq)
- [x] #2 /models Telegram command shows model list grouped by provider
- [x] #3 Providers without configured API keys are listed as 'not configured'
- [x] #4 Model list is fetched live from each provider's API
- [x] #5 Existing tests pass
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
## Plan

### Overview
Add `GET /models` endpoint and `/models` Telegram command that query each configured provider's live models API, returning model IDs/slugs the user can pass as `--model`.

### Files to create/modify

1. **`src/infra/provider_models.py`** (new) — Helper that queries each provider's models API:
   - OpenAI: `GET https://api.openai.com/v1/models` (needs OPENAI_API_KEY)
   - OpenRouter: `GET https://openrouter.ai/api/v1/models` (free, no key needed for listing)
   - Groq: `GET https://api.groq.com/openai/v1/models` (needs GROQ_API_KEY)
   - Anthropic: `GET https://api.anthropic.com/v1/models` (needs ANTHROPIC_API_KEY)
   
   Returns `dict[str, ProviderModels]` where ProviderModels has `configured: bool`, `models: list[str]` (model IDs/slugs).

2. **`src/entrypoints/api.py`** — Add `GET /models` route that calls the helper and returns JSON.

3. **`src/entrypoints/telegram_bot.py`** — Add `/models` command handler that calls `GET {api_url}/models` and formats a readable response.

### Response format
```json
{
  "providers": {
    "openai": {"configured": true, "models": ["gpt-4o", "gpt-4o-mini", ...]},
    "openrouter": {"configured": true, "models": ["openai/gpt-4o", "anthropic/claude-3.5-sonnet", ...]},
    "groq": {"configured": true, "models": ["llama-3.1-8b-instant", ...]},
    "anthropic": {"configured": false, "models": []}
  }
}
```

### Edge cases
- Missing API key → configured: false
- Provider API error → configured: true, models empty, error message logged
- OpenRouter: no key needed, always queryable
<!-- SECTION:PLAN:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
## CVT-9 — Model Listing Endpoint & Telegram Command — Summary

All 5 acceptance criteria met.

### Files created/modified

1. **`src/infra/provider_models.py`** (new) — Queries each provider's models API with per-provider error isolation:
   - OpenAI (`OPENAI_API_KEY`), OpenRouter (no key needed), Groq (`GROQ_API_KEY`), Anthropic (`ANTHROPIC_API_KEY`)
   - Each query is independent — one provider failure doesn't affect others
   - Capped at 100 models per provider

2. **`src/entrypoints/api.py`** — Added `GET /models` endpoint that returns:
   ```json
   {
     "providers": {
       "openai": {"configured": true, "models": ["gpt-4o", "gpt-4o-mini", ...]},
       "openrouter": {"configured": true, "models": ["openai/gpt-4o", ...]},
       "groq": {"configured": false, "models": []},
       "anthropic": {"configured": false, "models": []}
     }
   }
   ```

3. **`src/entrypoints/telegram_bot.py`** — Added `/models` command that calls the API and formats a readable response with provider status icons (✅/❌/⚠️), model count, and first 10 models shown.

### Test results
- 289 passed, zero failures
- Lint clean
<!-- SECTION:FINAL_SUMMARY:END -->
