---
id: CVT-STATUS
title: "docs(status): Project status summary — what landed and what remains"
status: Done
priority: medium
effort: S
labels:
  - cross
  - docs
milestone: m-01
epic: CVT-Status
dependencies: []
related:
  - CVT-1  # reason: multi-provider LLM support
  - CVT-6  # reason: quick-apply CLI command
  - CVT-7  # reason: telegram bot gateway
references:
  - README.md
  - AGENTS.md

## § What Has Landed (Recent)

### Master Profile Conversational Editor (CVT-8)
- **Domain service**: `src/domain/services/master_profile_service.py` with NLU parser
- **EditOperation models**: Added to `src/domain/models.py` for structured edit operations
- **Save functionality**: Added `save_master()` to `src/infra/loader.py`
- **CLI command**: `edit-master` command with interactive and single-command modes
- **Unit tests**: 17 tests for parsing and service operations
- **Integration tests**: 6 tests for service and CLI flows
- **All tests passing**: 250 tests total (23 new tests added)

## § What Has Landed (Previous)

### Core Pipeline (Phase 0)
- **5-phase pipeline**: JD parsing → AI selection → heuristic layout → Typst rendering → PDF output
- **219 tests passing**: Unit, integration, and E2E coverage
- **Multi-provider LLM support**: OpenRouter, Anthropic, OpenAI via litellm
- **Layer boundaries**: domain/ + application/ only; infra injected via constructor

### Entry Points
1. **CLI** (`src/entrypoints/cli.py`):
   - `generate`: Full pipeline with optional JD
   - `quick-apply`: One-command CV generation from JD
   - `ingest`: Parse existing resume into master YAML

2. **API** (`src/entrypoints/api.py`):
   - `POST /generate`: Synchronous PDF generation
   - `POST /tailor`: Long-running AI tailoring
   - `GET /status/{job_id}`: Poll job status
   - `GET /history`: List past runs
   - `POST /ingest`: Parse text into master YAML
   - `POST /parse-jd`: Parse job description
   - `POST /cover-letter`: Generate cover letter
   - `POST /gap-analysis`: Analyze gaps

3. **Telegram Bot** (`src/entrypoints/telegram_bot.py`):
   - `/start`, `/help` commands
   - Text message handling (job descriptions)
   - Photo handling (screenshot OCR via vision LLM)
   - PDF delivery via Telegram document API

### Infrastructure
- **LLM clients**: LiteLLMClient with multi-provider support
- **Agents**: Selection, JD parser, summary writer, keyword optimizer, bullet enhancer, cover letter, gap analysis
- **Renderer**: Typst-based PDF generation with Jinja2 templates
- **Cache**: Content-based caching for repeated generations

## § What Remains (Next Priorities)

### 1. Master Profile Conversational Editor (CVT-8) — HIGHEST ROI
**Why**: Users must manually edit YAML files. A conversational editor enables:
- Natural language updates via CLI or Telegram bot
- Non-technical users can maintain their profiles
- Reduces friction for regular profile updates

**Scope**:
- CLI command `edit-master` with interactive prompt
- Bot handler `/edit` for Telegram
- Regex/keyword-based NLU (v1)
- YAML-aware persistence preserving comments

**Dependencies**: CVT-1, CVT-6, CVT-7 (all completed)

**Task Breakdown**:
- **CVT-8.1**: Domain Service and NLU Parser (core logic) — ✅ COMPLETED
- **CVT-8.2**: CLI Master Profile Editor (terminal integration) — ✅ COMPLETED
- **CVT-8.3**: Telegram Bot Master Profile Editor (mobile integration) — NEXT
- **CVT-8.4**: Testing and Validation (comprehensive coverage) — PENDING

### 2. Application Tracker (Future)
**Why**: Track job applications and tailor CVs per application
**Scope**: Domain model, API endpoints, integration with master editor

### 3. Web UI (CVT-2)
**Why**: Browser-based interface for non-CLI users
**Scope**: React/Next.js frontend, API integration

## § Telegram Integration Details

### Current State
The Telegram bot is fully implemented and tested. It:
- Accepts job descriptions as text or screenshots
- Extracts text from images via vision LLM
- Calls the existing API to generate CVs
- Returns PDF documents via Telegram

### How to Run
```bash
# 1. Get bot token from @BotFather on Telegram
# 2. Set environment variables
export BOT_TOKEN="your-telegram-bot-token"
export API_URL="http://localhost:8000"

# 3. Start the API server (in separate terminal)
uv run uvicorn src.entrypoints.api:app --reload

# 4. Start the bot
uv run python -m src.entrypoints.telegram_bot
```

### Architecture
```
User → Telegram → Bot (telegram_bot.py) → API (api.py) → Pipeline → PDF → Bot → User
```

### Key Features
- **Text handling**: Direct JD text processing
- **Photo handling**: Screenshot → vision LLM → text extraction → CV generation
- **Error handling**: Graceful degradation with user-friendly messages
- **Async I/O**: Non-blocking HTTP calls to API

### Future Enhancements
1. **Master profile editing**: `/edit` command for profile updates
2. **Session management**: Track user state across messages
3. **Progress feedback**: Real-time updates during generation
4. **Multi-language support**: Internationalization

## § Next Steps for Telegram Integration

### Immediate (Already Done)
- [x] Bot token setup via @BotFather
- [x] Environment variable configuration
- [x] Text message handling
- [x] Photo/screenshot handling
- [x] PDF generation and delivery
- [x] Error handling and user feedback

### Next Priority: Master Profile Editing
1. **Design conversational flow**: Define commands and prompts
2. **Implement NLU layer**: Parse user utterances into structured updates
3. **Add validation**: Ensure data integrity before persistence
4. **Integrate with bot**: Add `/edit` command handler
5. **Test end-to-end**: CLI and bot flows

### Getting Started with CVT-8
**Phase 1: Foundation (CVT-8.1)**
```bash
# 1. Create service layer
mkdir -p src/domain/services
touch src/domain/services/__init__.py
touch src/domain/services/master_profile_service.py

# 2. Add EditOperation models to domain
# Edit src/domain/models.py

# 3. Add save_master to loader
# Edit src/infra/loader.py

# 4. Write unit tests
touch tests/unit/test_master_profile_service.py
touch tests/unit/test_nlu_parser.py
```

**Phase 2: CLI Integration (CVT-8.2)**
```bash
# 1. Add edit-master command
# Edit src/entrypoints/cli.py

# 2. Write integration tests
touch tests/integration/test_cli_master_editor.py
```

**Phase 3: Telegram Integration (CVT-8.3)**
```bash
# 1. Add /edit command
# Edit src/entrypoints/telegram_bot.py

# 2. Write integration tests
touch tests/integration/test_telegram_master_editor.py
```

**Phase 4: Testing (CVT-8.4)**
```bash
# 1. Write E2E tests
touch tests/e2e/test_master_editor_e2e.py

# 2. Run coverage reports
pytest --cov=src/domain/services tests/unit/test_master_profile_service.py tests/unit/test_nlu_parser.py
```

## § Success Metrics
- **Test coverage**: 90%+ for new parsing logic
- **User satisfaction**: Non-technical users can update profiles via Telegram
- **Data integrity**: Zero YAML corruption incidents
- **Performance**: <2s response time for parsing operations
- **Task completion**: All CVT-8 subtasks completed with acceptance criteria met
- **YAML preservation**: Comments and ordering preserved after edits

## § Decision Log
Decision 1: Build Telegram bot before master editor
  Considered: Build master editor first for immediate value
  Chose: Telegram bot first to enable mobile workflow
  Why: Bot provides immediate value for JD → CV flow; editor can leverage same infrastructure

Decision 2: Use existing API for bot integration
  Considered: Direct pipeline calls from bot
  Chose: Bot calls API endpoints
  Why: Maintains single source of truth, enables future web UI, simplifies bot code

## § Relevant Commits
- CVT-1: feat(llm): multi-provider LLM support via litellm
- CVT-6: feat(cli): quick-apply CLI command
- CVT-7: feat(bot): telegram bot gateway
