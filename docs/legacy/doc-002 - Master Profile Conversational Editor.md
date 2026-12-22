---
title: Master Profile Conversational Editor
---
---
id: CVT-8
title: "feat(master): Implement master profile conversational editor — interactive editing of personal experience data"
status: To Do
priority: high
effort: L
labels:
  - hrc
  - agent
  - cli
milestone: m-02
epic: CVT-MasterEditor
dependencies:
  - CVT-1  # provides: multi-provider LLM support
  - CVT-6  # provides: quick-apply CLI command
  - CVT-7  # provides: telegram bot gateway
related:
  - CVT-2  # reason: web UI for CV generation (future integration)
references:
  - src/domain/models.py
  - src/infra/loader.py
  - src/entrypoints/cli.py
  - src/entrypoints/telegram_bot.py
  - data/master_example.yaml

## § Why — Motivation
The master profile contains the core personal data (experience, education, skills) used by all CV outputs. Currently, users must manually edit YAML files, which is error-prone and requires technical knowledge. A conversational editor will allow non-technical users to update their profile through natural language, reducing friction and ensuring data accuracy.

## § Architecture Snapshot
```
Layer: agent (NLU) + infra (loader) + entrypoints (CLI/bot)
Entry points: CLI command `edit-master`, bot handler `/edit`
Data flow: User utterance → NLU parsing → validation → YAML persistence
Key files: 
  - src/domain/models.py (MasterExperience schema)
  - src/infra/loader.py (load/save YAML)
  - src/entrypoints/cli.py (CLI command)
  - src/entrypoints/telegram_bot.py (bot handler)
```

## § What to Build
New components:
- `src/domain/services/master_profile_service.py`: Service layer for parsing and validating profile updates
- `src/infra/loader.py`: Extended with `save_master(profile_path, data)` function
- `src/entrypoints/cli.py`: New `edit-master` command with interactive prompt
- `src/entrypoints/telegram_bot.py`: New `/edit` command handler

Key functions:
- `parse_user_update(text: str) -> dict`: Extract structured update from natural language
- `validate_update(update: dict, current_master: MasterExperience) -> list[str]`: Validate changes
- `save_master(profile_path: Path, data: MasterExperience) -> None`: Persist YAML
- `interactive_edit_session(profile_path: Path) -> None`: CLI interactive loop
- `bot_edit_handler(update, context) -> None`: Bot command handler

## § Out of Scope
- Do NOT implement complex NLU/LLM-based parsing in first version (use regex/keyword matching)
- Do NOT add web UI endpoints (future CVT-2 scope)
- Do NOT implement concurrent access handling (single-user assumption)
- Do NOT modify the MasterExperience schema (use existing fields only)
- Do NOT add authentication/authorization (single-user CLI/bot)

## § Known Risks / Gotchas
- YAML formatting: Must preserve comments and structure when saving
- Field validation: PersonalInfo requires name and email
- Experience IDs: Must be unique and immutable
- Bot rate limiting: Telegram has message rate limits
- File locking: Concurrent edits could corrupt YAML (out of scope)

## § Test Data
Sample user utterances:
- "Add a new position: Senior Python Developer at Acme Corp, 2023-present"
- "Remove my education entry for MIT"
- "Update my email to jordan.lee@example.com"
- "Add Python and FastAPI to my skills"
- "Remove the bullet about WordPress from my Small Agency experience"

Expected YAML snippets after each operation.

## Acceptance Criteria
- [ ] #1 Running `cv-typist edit-master` starts an interactive prompt
- [ ] #2 Bot command `/edit` initiates the same flow in Telegram
- [ ] #3 User can add new experience entries via natural language
- [ ] #4 User can remove experience entries by company name or ID
- [ ] #5 User can update personal info fields (email, phone, etc.)
- [ ] #6 User can add/remove skills by category
- [ ] #7 User can add/remove bullets from specific experiences
- [ ] #8 Validation prevents invalid data (missing required fields)
- [ ] #9 Changes are persisted to YAML and remain syntactically valid
- [ ] #10 Unit tests cover 90% of parsing logic
- [ ] #11 Integration test confirms end-to-end persistence

## § Verification Commands
```bash
# 1. smoke: module imports cleanly
uv run python -c "from src.domain.services.master_profile_service import parse_user_update; print('OK')"

# 2. feature: CLI command works
uv run python -m src.entrypoints.cli edit-master --master data/master_example.yaml

# 3. feature: bot handler works
uv run python -c "from src.entrypoints.telegram_bot import bot_edit_handler; print('Handler OK')"

# 4. regression: existing tests pass
uv run pytest tests/ -v
```

## § Handoff to Next Task
CVT-2 (Web UI) depends on:
- File: src/domain/services/master_profile_service.py
- Imports: parse_user_update, validate_update, save_master
- Signature: parse_user_update(text: str) -> dict
- Signature: save_master(profile_path: Path, data: MasterExperience) -> None

## § Implementation Plan
1. Create `src/domain/services/master_profile_service.py` with parsing and validation logic
2. Add `save_master()` to `src/infra/loader.py`
3. Add `edit-master` command to `src/entrypoints/cli.py`
4. Add `/edit` handler to `src/entrypoints/telegram_bot.py`
5. Write unit tests for parsing and validation
6. Write integration test for CLI and bot flows
7. Update README with usage instructions

## § Key Insights
- Simple regex/keyword parsing is sufficient for v1; LLM parsing can be added later
- YAML formatting requires careful handling to preserve comments
- Experience IDs should be generated from company+role hash for immutability
- Bot interactions should include confirmation steps to prevent accidental changes

## § Decision Log
Decision 1: Use regex-based parsing instead of LLM
  Considered: LLM-based NLU for complex natural language understanding
  Chose: Simple regex/keyword matching with validation
  Why: Lower latency, no external API costs, sufficient for v1 use cases

Decision 2: Preserve YAML comments and structure
  Considered: Convert to JSON and back (loses comments)
  Chose: Use ruamel.yaml for YAML-aware editing
  Why: Users may have comments in their YAML files that should be preserved

## § Relevant Commits
- CVT-1: feat(llm): multi-provider LLM support via litellm
- CVT-6: feat(cli): quick-apply CLI command
- CVT-7: feat(bot): telegram bot gateway
