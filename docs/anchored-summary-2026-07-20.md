# Anchored Summary — 2026-07-20

## What Was Done

### 1. Telegram bot gateway improvements (CVT‑7 / CVT‑8.3 / CVT‑8.4)
- **File:** `src/entrypoints/telegram_bot.py`
  - Added `/cv` command (line 227) — generates full CV without AI tailoring.
  - Added `get_api_url()` (line 236) — reads `API_URL` from env, falls back to `http://localhost:8000`.
  - Added `_get_master_path()` (line 46) — reads `ACTE_MASTER_PATH` from env, falls back to `data/master_example.yaml`.
  - Updated `/help` text (line 62) to document `/cv` and `/edit`/`/view`/`/history`.
  - Enhanced 404 error message (via `generate_cv` flow) to print status code and detail.
  - All 4 `DEFAULT_MASTER_PATH` usages replaced with `_get_master_path()` calls.

- **File:** `tests/e2e/test_telegram_bot.py`
  - Added tests: `test_cv_command`, `test_get_api_url_default`, `test_get_api_url_custom`, `test_history_command`, `test_view_command`.

- **File:** `tests/e2e/test_api_quick_generate.py` (new)
  - 6 tests for `/quick-generate` (with and without AI fallback) and `/download/{job_id}`.

### 2. API improvements
- **File:** `src/entrypoints/api.py`
  - Added `/quick-generate` endpoint (no-AI generation path).
  - Added `/download/{job_id}` endpoint with `BackgroundTasks` cleanup.
  - Added `main()` entry point (reads `API_PORT` from env, default 8000).

### 3. Configuration hygiene (this session)
- **File:** `.env.example`
  - Added `API_URL`, `API_PORT`, `ACTE_MASTER_PATH`, `ACTE_CONFIG_PATH` entries.

## Key Symbols
| Symbol | File | Purpose |
|--------|------|---------|
| `get_api_url()` | `telegram_bot.py:236` | Resolve API URL from env |
| `_get_master_path()` | `telegram_bot.py:46` | Resolve master YAML from env |
| `cv_command()` | `telegram_bot.py:227` | `/cv` handler — full CV without AI |
| `main()` | `api.py:480` | `uvicorn.run()` with `API_PORT` |
| `quick_generate()` | `api.py:107` | No-AI `/quick-generate` handler |
| `download_pdf()` | `api.py:164` | `/download/{job_id}` returns cached PDF |

## Test Results
- **289 passed**, 0 failed, 0 skipped.
