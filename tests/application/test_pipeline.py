"""Tests for Pipeline — uses mocked ports throughout. No LLM or Typst required."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

from src.application.pipeline import Pipeline
from src.application.ports import ReviewerPort
from src.domain.models import (
    CoverLetterContent,
    ExperienceItem,
    GenerationArtifact,
    MasterExperience,
    ParsedJD,
    SkillRequirement,
    TailoredConfig,
)
from src.domain.review import (
    NarrativeSuggestions,
    ReviewEditReason,
    ReviewFeedback,
    StructuredEdit,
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
                    id="low",
                    role="Intern",
                    company="Co",
                    date="2021",
                    bullets=["x"],
                    priority=0.2,
                ),
                ExperienceItem(
                    id="high",
                    role="Senior",
                    company="Co",
                    date="2022",
                    bullets=["y"],
                    priority=0.9,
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
        artifact = pipeline.run(sample_master, "Python engineer role", default_config, tmp_work_dir)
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


class TestPipelineReviewPass:
    """Pipeline.run() with config.review + a ReviewerPort mock."""

    def _jd_parser(self) -> MagicMock:
        jd_parser = MagicMock()
        jd_parser.parse.return_value = ParsedJD(
            title="Python Engineer",
            company="Acme",
            required_skills=[SkillRequirement(name="Python")],
        )
        return jd_parser

    def _reviewer(self, feedback: ReviewFeedback) -> MagicMock:
        reviewer = MagicMock(spec=ReviewerPort)
        reviewer.review.return_value = feedback
        return reviewer

    def _cv_edit_feedback(self) -> ReviewFeedback:
        return ReviewFeedback(
            part_a=[
                StructuredEdit(
                    file="cv",
                    old_string="Built scalable APIs in Python",
                    new_string="Architected scalable APIs in Python",
                    reason=ReviewEditReason.REFRAMING,
                )
            ],
            part_b=NarrativeSuggestions(
                missed_keywords=["Kafka"], tone_style=["lead with action verbs"]
            ),
            research_notes="Checked official site.",
        )

    def test_review_applies_edit_and_rerenders(
        self, mock_renderer, sample_master, tmp_work_dir
    ) -> None:
        llm = MagicMock()
        llm.complete.return_value = json.dumps({"exp-001": 0.85})
        reviewer = self._reviewer(self._cv_edit_feedback())
        config = TailoredConfig(review=True)
        pipeline = Pipeline(
            llm=llm,
            renderer=mock_renderer,
            jd_parser=self._jd_parser(),
            reviewer=reviewer,
        )
        artifact = pipeline.run(
            sample_master,
            "Python engineer role",
            config,
            tmp_work_dir,
            profile_sources={"candidate_profile": "profile text"},
        )

        assert artifact.review_feedback is not None
        assert artifact.review_feedback.part_a
        assert artifact.review_feedback.research_notes == "Checked official site."
        reviewer.review.assert_called_once()
        # Initial render + re-render after the applied CV edit.
        assert mock_renderer.render.call_count >= 2
        last_content = mock_renderer.render.call_args_list[-1][0][0]
        bullets = [b for exp in last_content.experiences for b in exp.bullets]
        assert any("Architected scalable APIs in Python" in b for b in bullets)

    def test_review_rerender_keeps_cover_letter_edits(
        self, mock_renderer, sample_master, tmp_work_dir
    ) -> None:
        llm = MagicMock()
        llm.complete.return_value = json.dumps({"exp-001": 0.85})
        reviewer = self._reviewer(
            ReviewFeedback(
                part_a=[
                    StructuredEdit(
                        file="cover_letter",
                        old_string="I am excited",
                        new_string="I am genuinely excited",
                        reason=ReviewEditReason.STYLE,
                    )
                ]
            )
        )
        cover_letter_agent = MagicMock()
        cover_letter_agent.generate.return_value = CoverLetterContent(
            body="I am excited to apply for this role.",
            company="Acme",
            role="Python Engineer",
        )
        config = TailoredConfig(review=True, generate_cover_letter=True)
        pipeline = Pipeline(
            llm=llm,
            renderer=mock_renderer,
            jd_parser=self._jd_parser(),
            reviewer=reviewer,
            cover_letter=cover_letter_agent,
        )
        artifact = pipeline.run(
            sample_master,
            "Python engineer role",
            config,
            tmp_work_dir,
            profile_sources={"candidate_profile": "profile text"},
        )

        assert artifact.cover_letter is not None
        assert artifact.cover_letter.body == "I am genuinely excited to apply for this role."
        assert artifact.review_feedback is not None

    def test_review_skipped_without_profile_sources(
        self, mock_renderer, sample_master, tmp_work_dir
    ) -> None:
        llm = MagicMock()
        llm.complete.return_value = json.dumps({"exp-001": 0.85})
        reviewer = self._reviewer(self._cv_edit_feedback())
        config = TailoredConfig(review=True)
        pipeline = Pipeline(
            llm=llm,
            renderer=mock_renderer,
            jd_parser=self._jd_parser(),
            reviewer=reviewer,
        )
        artifact = pipeline.run(sample_master, "Python role", config, tmp_work_dir)

        assert artifact.review_feedback is None
        reviewer.review.assert_not_called()

    def test_review_degraded_feedback_preserves_drafter(
        self, mock_renderer, sample_master, tmp_work_dir
    ) -> None:
        llm = MagicMock()
        llm.complete.return_value = json.dumps({"exp-001": 0.85})
        reviewer = self._reviewer(
            ReviewFeedback(degraded=True, warnings=["Reviewer LLM call failed: down"])
        )
        config = TailoredConfig(review=True)
        pipeline = Pipeline(
            llm=llm,
            renderer=mock_renderer,
            jd_parser=self._jd_parser(),
            reviewer=reviewer,
        )
        artifact = pipeline.run(
            sample_master,
            "Python role",
            config,
            tmp_work_dir,
            profile_sources={"candidate_profile": "profile text"},
        )

        assert artifact.review_feedback is not None
        assert artifact.review_feedback.degraded is True
        assert any("Reviewer LLM call failed" in w for w in artifact.warnings)
        # Drafter output preserved: exactly one render, original bullets.
        assert mock_renderer.render.call_count == 1
        first_content = mock_renderer.render.call_args_list[0][0][0]
        bullets = [b for exp in first_content.experiences for b in exp.bullets]
        assert any("Built scalable APIs in Python" in b for b in bullets)

    def test_review_exception_does_not_crash_pipeline(
        self, mock_renderer, sample_master, tmp_work_dir
    ) -> None:
        llm = MagicMock()
        llm.complete.return_value = json.dumps({"exp-001": 0.85})
        reviewer = MagicMock(spec=ReviewerPort)
        reviewer.review.side_effect = RuntimeError("reviewer crashed")
        config = TailoredConfig(review=True)
        pipeline = Pipeline(
            llm=llm,
            renderer=mock_renderer,
            jd_parser=self._jd_parser(),
            reviewer=reviewer,
        )
        artifact = pipeline.run(
            sample_master,
            "Python role",
            config,
            tmp_work_dir,
            profile_sources={"candidate_profile": "profile text"},
        )

        assert isinstance(artifact, GenerationArtifact)
        assert artifact.review_feedback is None
        assert any("Application review failed" in w for w in artifact.warnings)
        assert mock_renderer.render.call_count == 1
