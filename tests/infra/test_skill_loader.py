"""Tests for the skill_loader module."""

from __future__ import annotations

from src.infra.skill_loader import (
    _extract_section,
    load_skill_prompt,
    load_skill_prompt_or_default,
)


class TestExtractSection:
    """Test the internal _extract_section helper."""

    def test_extracts_section_between_headings(self):
        md = "## Intro\nHello\n## Body\nWorld\n## End\nBye"
        assert _extract_section(md, "Body") == "World"

    def test_extracts_section_to_eof(self):
        md = "## Intro\nHello\n## Body\nWorld\nMore"
        assert _extract_section(md, "Body") == "World\nMore"

    def test_returns_empty_for_missing_section(self):
        md = "## Intro\nHello"
        assert _extract_section(md, "Missing") == ""

    def test_strips_whitespace(self):
        md = "## Title\n\n  Content here  \n\n## Next"
        assert _extract_section(md, "Title") == "Content here"

    def test_multiline_content(self):
        md = "## System Prompt\nLine 1\nLine 2\nLine 3\n## Next"
        result = _extract_section(md, "System Prompt")
        assert "Line 1" in result
        assert "Line 2" in result
        assert "Line 3" in result

    def test_section_with_special_chars(self):
        md = "## System Prompt (for bullet injection)\nContent\n## Next"
        assert _extract_section(md, "System Prompt (for bullet injection)") == "Content"

    def test_colon_in_heading(self):
        md = "## System Prompt: Scoring\nScore things\n## System Prompt: Rephrasing\nRephrase"
        assert _extract_section(md, "System Prompt: Scoring") == "Score things"
        assert _extract_section(md, "System Prompt: Rephrasing") == "Rephrase"


class TestLoadSkillPrompt:
    """Test loading prompts from skill files."""

    def test_loads_existing_skill(self):
        # The ingestion.md skill file should exist
        prompt = load_skill_prompt("ingestion")
        assert len(prompt) > 0
        assert "resume" in prompt.lower() or "parser" in prompt.lower()

    def test_returns_empty_for_missing_skill(self):
        prompt = load_skill_prompt("nonexistent_skill_xyz")
        assert prompt == ""

    def test_returns_empty_for_missing_section(self):
        prompt = load_skill_prompt("ingestion", "Nonexistent Section")
        assert prompt == ""

    def test_loads_selection_scoring(self):
        prompt = load_skill_prompt("selection", "System Prompt: Scoring")
        assert len(prompt) > 0
        assert "score" in prompt.lower() or "scorer" in prompt.lower()

    def test_loads_selection_rephrasing(self):
        prompt = load_skill_prompt("selection", "System Prompt: Rephrasing")
        assert len(prompt) > 0
        assert "rewrite" in prompt.lower() or "rephrase" in prompt.lower()

    def test_loads_grounding_entity_extraction(self):
        prompt = load_skill_prompt("grounding", "System Prompt: Entity Extraction")
        assert len(prompt) > 0
        assert "entity" in prompt.lower() or "extract" in prompt.lower()

    def test_loads_keyword_optimizer(self):
        prompt = load_skill_prompt(
            "keyword_optimizer", "System Prompt (for bullet injection)"
        )
        assert len(prompt) > 0
        assert "keyword" in prompt.lower()


class TestLoadSkillPromptOrDefault:
    """Test the fallback pattern."""

    def test_returns_loaded_when_available(self):
        result = load_skill_prompt_or_default("ingestion", "FALLBACK")
        assert result != "FALLBACK"
        assert len(result) > 0

    def test_returns_default_when_file_missing(self):
        result = load_skill_prompt_or_default("nonexistent_xyz", "FALLBACK")
        assert result == "FALLBACK"

    def test_returns_default_when_section_missing(self):
        result = load_skill_prompt_or_default(
            "ingestion", "FALLBACK", "No Such Section"
        )
        assert result == "FALLBACK"
