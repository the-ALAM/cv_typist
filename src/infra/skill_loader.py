"""Skill loader — extracts system prompts from markdown skill files.

Loads the `## System Prompt` section from skill files in the `skills/` directory.
This allows prompts to live as human-readable markdown that doubles as
documentation for AI coding assistants (Claude Code, Cursor, etc.).

Dependency rule: stdlib only.
"""

from __future__ import annotations

import logging
import re
from functools import lru_cache
from pathlib import Path

from .telemetry import log_event, log_file_loaded

logger = logging.getLogger(__name__)

_SKILLS_DIR = Path(__file__).resolve().parent.parent.parent / "skills"


def _extract_section(markdown: str, heading: str) -> str:
    """Extract content between `## <heading>` and the next `##` heading.

    Returns the raw text between the heading and the next heading (or EOF).
    Leading/trailing whitespace and the heading line itself are stripped.
    """
    pattern = rf"^## {re.escape(heading)}\s*$"
    match = re.search(pattern, markdown, re.MULTILINE)
    if match is None:
        return ""

    start = match.end()
    # Find the next ## heading (or end of file)
    next_heading = re.search(r"^## ", markdown[start:], re.MULTILINE)
    end = start + next_heading.start() if next_heading else len(markdown)

    return markdown[start:end].strip()


@lru_cache(maxsize=32)
def load_skill_prompt(skill_name: str, section: str = "System Prompt") -> str:
    """Load a prompt section from a skill markdown file.

    Args:
        skill_name: Name of the skill file without extension (e.g., "ingestion").
        section: Heading to extract (default: "System Prompt").

    Returns:
        The extracted text. Falls back to empty string if file or section not found.

    Example::

        prompt = load_skill_prompt("ingestion")
        prompt = load_skill_prompt("selection", "System Prompt: Scoring")
    """
    skill_path = _SKILLS_DIR / f"{skill_name}.md"
    if not skill_path.exists():
        logger.debug("Skill file not found: %s", skill_path)
        return ""

    try:
        markdown = skill_path.read_text(encoding="utf-8")
        content = _extract_section(markdown, section)
        log_file_loaded(
            logger,
            "skill_prompt",
            skill_path,
            skill=skill_name,
            section=section,
            extracted_chars=len(content),
        )
        if not content:
            logger.debug("Section %r not found in %s", section, skill_path.name)
        return content
    except Exception as exc:
        log_event(
            logger,
            logging.WARNING,
            "file_load_failed",
            "Failed to load skill prompt",
            kind="skill_prompt",
            path=str(skill_path),
            skill=skill_name,
            section=section,
            error_type=type(exc).__name__,
            error=str(exc)[:500],
        )
        return ""


def load_skill_prompt_or_default(
    skill_name: str,
    default: str,
    section: str = "System Prompt",
) -> str:
    """Load a skill prompt, falling back to a hardcoded default.

    This is the recommended pattern for agents: try loading from markdown,
    but keep a working fallback so the system runs even without skill files.

    Example::

        SYSTEM_PROMPT = load_skill_prompt_or_default("ingestion", FALLBACK_PROMPT)
    """
    loaded = load_skill_prompt(skill_name, section)
    return loaded if loaded else default
