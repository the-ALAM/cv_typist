---
id: CVT-3
title: Progress Feedback for Long-Running Operations
status: To Do
assignee: []
created_date: '2026-07-19 16:30'
updated_date: '2026-07-19 19:21'
labels: []
dependencies: []
priority: low
ordinal: 3000
---
## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
AI-powered operations (ingestion, selection, enhancement) can take 10-60 seconds with no feedback. Add:\n- Progress bars or spinners for CLI operations\n- Streaming status updates for API /tailor endpoint\n- Better error messages with actionable suggestions
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 CLI shows progress bars for multi-step AI operations
- [ ] #2 API /tailor endpoint streams status updates via SSE
- [ ] #3 Timeout errors suggest checking API key or network
- [ ] #4 Rate-limit errors suggest retry with backoff
- [ ] #5 Tests verify progress callback/streaming behavior
<!-- AC:END -->
