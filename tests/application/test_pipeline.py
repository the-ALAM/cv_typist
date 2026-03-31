"""Tests for Pipeline — uses mocked ports throughout. No LLM or Typst required."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

from src.application.pipeline import Pipeline
from src.domain.models import (
    ExperienceItem,
    GenerationArtifact,
    MasterExperience,
    TailoredConfig,
)


class TestPipelineInterface:
    def test_instantiates_with_ports(self, mock_llm, mock_renderer, mock_cache) -> None:
        pipeline = Pipeline(llm=mock_llm, renderer=mock_renderer, cache=mock_cache)
        assert pipeline is not None

    def test_instantiates_without_cache(self, mock_llm, mock_renderer) -> None:
        pipeline = Pipeline(llm=mock_llm, renderer=mock_renderer)
        assert pipeline is not None

    def test_cache_key_is_deterministic(self, sample_master: MasterExperience) -> None:
        jd = "Python engineer at a startup"
        config = TailoredConfig()
        key1 = Pipeline._cache_key(sample_master, jd, config)
        key2 = Pipeline._cache_key(sample_master, jd, config)
        assert key1 == key2

    def test_cache_key_differs_on_different_jd(self, sample_master: MasterExperience) -> None:
        config = TailoredConfig()
        key1 = Pipeline._cache_key(sample_master, "Python role", config)
        key2 = Pipeline._cache_key(sample_master, "Go role", config)
        assert key1 != key2

    def test_cache_key_includes_allow_rephrasing(self, sample_master: MasterExperience) -> None:
        jd = "Python engineer"
        config_no = TailoredConfig(allow_rephrasing=False)
        config_yes = TailoredConfig(allow_rephrasing=True)
        key_no = Pipeline._cache_key(sample_master, jd, config_no)
        key_yes = Pipeline._cache_key(sample_master, jd, config_yes)
        assert key_no != key_yes


class TestPipelineRunNoAI:
    """Pipeline.run() without a JD — no LLM calls, just priority sort + loop."""

    def test_run_without_jd_returns_artifact(
        self, mock_llm, mock_renderer, sample_master, default_config, tmp_work_dir
    ) -> None:
        pipeline = Pipeline(llm=mock_llm, renderer=mock_renderer)
        artifact = pipeline.run(sample_master, None, default_config, tmp_work_dir)
        assert isinstance(artifact, GenerationArtifact)
        assert artifact.pdf_bytes == b"%PDF-1.4 mock"
        mock_llm.complete.assert_not_called()

    def test_run_without_jd_sorts_by_priority(
        self, mock_llm, mock_renderer, default_config, tmp_work_dir
    ) -> None:
        master = MasterExperience(
            experiences=[
                ExperienceItem(
                    id="low", role="Intern", company="Co", date="2021",
                    bullets=["x"], priority=0.2,
                ),
                ExperienceItem(
                    id="high", role="Senior", company="Co", date="2022",
                    bullets=["y"], priority=0.9,
                ),
            ]
        )
        pipeline = Pipeline(llm=mock_llm, renderer=mock_renderer)
        pipeline.run(master, None, default_config, tmp_work_dir)
        # Check the renderer was called with experiences sorted high→low
        call_args = mock_renderer.render.call_args
        content = call_args[0][0]  # first positional arg
        assert content.experiences[0].id == "high"
        assert content.experiences[1].id == "low"


class TestPipelineRunWithAI:
    """Pipeline.run() with a JD — uses SelectionAgent via LLM mock."""

    def test_run_with_jd_calls_llm(
        self, mock_renderer, sample_master, default_config, tmp_work_dir
    ) -> None:
        llm = MagicMock()
        # Scoring response
        llm.complete.return_value = json.dumps({"exp-001": 0.85})
        pipeline = Pipeline(llm=llm, renderer=mock_renderer)
        artifact = pipeline.run(
            sample_master, "Python engineer role", default_config, tmp_work_dir
        )
        assert isinstance(artifact, GenerationArtifact)
        assert llm.complete.called

    def test_cache_hit_skips_llm(
        self, mock_renderer, sample_master, default_config, tmp_work_dir, sample_resolved
    ) -> None:
        llm = MagicMock()
        cache = MagicMock()
        cache.get.return_value = sample_resolved
        pipeline = Pipeline(llm=llm, renderer=mock_renderer, cache=cache)
        pipeline.run(sample_master, "Python engineer", default_config, tmp_work_dir)
        llm.complete.assert_not_called()

    def test_cache_miss_stores_result(
        self, mock_renderer, sample_master, default_config, tmp_work_dir
    ) -> None:
        llm = MagicMock()
        llm.complete.return_value = json.dumps({"exp-001": 0.85})
        cache = MagicMock()
        cache.get.return_value = None
        pipeline = Pipeline(llm=llm, renderer=mock_renderer, cache=cache)
        pipeline.run(sample_master, "Python role", default_config, tmp_work_dir)
        cache.set.assert_called_once()
