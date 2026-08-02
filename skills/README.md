# Skills Directory

This directory contains **agent skill definitions** as markdown files. Each file serves two purposes:

1. **Human/AI-readable documentation** — drop these into Claude Code, Cursor, or any AI assistant as context for understanding what the agents do and how to extend them.

2. **Runtime prompt source** — Python modules in `src/infra/` load their system prompts from the `## System Prompt` section of these files at runtime via `src/infra/skill_loader.py`.

## Skill Inventory

| Skill File | Agent | LLM? | Layer |
|-----------|-------|------|-------|
| `ingestion.md` | IngestionAgent | Yes | Onboarding |
| `jd_parser.md` | JDParserAgent | Yes | Understanding |
| `selection.md` | SelectionAgent | Yes | Core AI |
| `grounding.md` | GroundingGuard | Yes | Validation |
| `loop_advisor.md` | LoopAdvisor | Yes | Layout |
| `summary_writer.md` | SummaryWriter | Yes | Enhancement |
| `keyword_optimizer.md` | KeywordOptimizer | Yes | Enhancement |
| `bullet_enhancer.md` | BulletEnhancer | Yes | Enhancement |
| `template_selector.md` | TemplateSelector | No | Layout |
| `section_orderer.md` | SectionOrderer | No | Layout |
| `cover_letter.md` | CoverLetterAgent | Yes | Companion |
| `gap_analysis.md` | GapAnalysisAgent | Yes | Advisory |
| `application_reviewer.md` | ApplicationReviewer | Yes | Review |

## Markdown Structure Convention

Each skill file follows a consistent structure:

```markdown
# Skill: <Name>

> Agent: `ClassName` · File: `src/infra/filename.py`

## Purpose
What the agent does and why.

## System Prompt
The exact text sent as the LLM system message.
(Everything between `## System Prompt` and the next `##` heading is extracted at runtime.)

## Output Schema
What the agent returns.

## Error Handling
How failures are handled.
```

## Usage in AI Assistants

To give an AI assistant full context about a skill:

```
@skills/ingestion.md   — when working on resume ingestion
@skills/grounding.md   — when working on any text mutation agent
@skills/selection.md   — when working on experience ranking
```

Or reference all skills at once for architecture questions:

```
@skills/               — for understanding the full agent ecosystem
```

## Editing Prompts

To change an agent's behavior:
1. Edit the `## System Prompt` section in the skill file
2. The Python module loads it at runtime — no code change needed
3. Run tests to verify: `uv run pytest tests/infra/ -v -m "not integration"`
