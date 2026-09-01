"""Tests for ContentCache — file I/O, no LLM or Typst required."""

from __future__ import annotations

import json

import pytest

from src.domain.exceptions import CacheError
from src.domain.models import ExperienceItem, ResolvedContent
from src.infra.cache import ContentCache


def _make_resolved() -> ResolvedContent:
    return ResolvedContent(
        experiences=[
            ExperienceItem(
                id="exp-001",
                role="Engineer",
                company="Co",
                date="2022",
                bullets=["Built APIs"],
                priority=0.8,
            )
        ],
        job_description="Python engineer",
    )


class TestContentCacheInterface:
    def test_instantiates_and_creates_dir(self, tmp_cache_dir) -> None:
        ContentCache(cache_dir=tmp_cache_dir)
        assert tmp_cache_dir.exists()

    def test_path_helper_is_deterministic(self, tmp_cache_dir) -> None:
        cache = ContentCache(cache_dir=tmp_cache_dir)
        assert cache._path("abc123").name == "abc123.json"


class TestContentCacheGetSet:
    def test_get_returns_none_on_miss(self, tmp_cache_dir) -> None:
        cache = ContentCache(cache_dir=tmp_cache_dir)
        assert cache.get("nonexistent") is None

    def test_set_then_get_roundtrips(self, tmp_cache_dir) -> None:
        cache = ContentCache(cache_dir=tmp_cache_dir)
        resolved = _make_resolved()
        cache.set("test-key", resolved)
        result = cache.get("test-key")
        assert result is not None
        assert result.experiences[0].id == "exp-001"
        assert result.job_description == "Python engineer"

    def test_set_creates_json_file(self, tmp_cache_dir) -> None:
        cache = ContentCache(cache_dir=tmp_cache_dir)
        cache.set("my-key", _make_resolved())
        path = tmp_cache_dir / "my-key.json"
        assert path.exists()
        data = json.loads(path.read_text())
        assert "experiences" in data

    def test_get_raises_on_corrupted_file(self, tmp_cache_dir) -> None:
        cache = ContentCache(cache_dir=tmp_cache_dir)
        (tmp_cache_dir / "bad.json").write_text("not json{{{")
        with pytest.raises(CacheError, match="Corrupted"):
            cache.get("bad")

    def test_overwrite_updates_entry(self, tmp_cache_dir) -> None:
        cache = ContentCache(cache_dir=tmp_cache_dir)
        r1 = _make_resolved()
        cache.set("key", r1)
        r2 = ResolvedContent(
            experiences=[
                ExperienceItem(
                    id="exp-002",
                    role="Senior",
                    company="Co2",
                    date="2023",
                    bullets=["Led team"],
                    priority=0.9,
                )
            ],
        )
        cache.set("key", r2)
        result = cache.get("key")
        assert result is not None
        assert result.experiences[0].id == "exp-002"
