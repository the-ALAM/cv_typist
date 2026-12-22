"""CVT-45 — gap-analysis evidence and suggestion grounding tests (offline)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.application.pipeline import Pipeline
from src.domain.exceptions import GapGroundingError
from src.domain.models import (
    ExperienceItem,
    GapReport,
    GenerationArtifact,
    LayoutParams,
    MasterExperience,
    ParsedJD,
    SkillRequirement,
    TailoredConfig,
)
from src.infra.gap_analysis import GapAnalysisAgent
from src.infra.run_artifacts import render_gap_report_md


def _master() -> MasterExperience:
    return MasterExperience(
        experiences=[
            ExperienceItem(
                id="exp-001",
                role="Software Engineer",
                company="Acme Corp",
                date="2022-01 – 2024-01",
                bullets=["Built REST APIs in Python", "Reduced latency by 40%"],
                keywords=["Python", "FastAPI", "PostgreSQL"],
                priority=0.9,
            ),
            ExperienceItem(
                id="exp-002",
                role="Data Engineer",
                company="Beta Co",
                date="2020-01 – 2021-12",
                bullets=["Built ETL pipelines with Spark"],
                keywords=["Python", "Spark"],
                priority=0.6,
            ),
        ],
        skills={"Languages": ["Python", "SQL"]},
    )


def _parsed_jd() -> ParsedJD:
    return ParsedJD(
        required_skills=[
            SkillRequirement(name="Python"),
            SkillRequirement(name="Snowflake"),
            SkillRequirement(name="Rust"),
        ],
    )


def _agent_with_response(response: list[dict] | str) -> tuple[GapAnalysisAgent, MagicMock]:
    llm = MagicMock()
    llm.complete.return_value = (
        response if isinstance(response, str) else json.dumps(response)
    )
    return GapAnalysisAgent(llm=llm), llm


class TestEvidenceIds:
    def test_valid_matched_and_partial_cite_existing_ids(self) -> None:
        agent, _ = _agent_with_response(
            [
                {
                    "requirement": "Python",
                    "status": "matched",
                    "evidence": "Built REST APIs in Python",
                    "evidence_ids": ["exp-001"],
                    "suggestion": None,
                },
                {
                    "requirement": "Spark",
                    "status": "partial",
                    "evidence": "Built ETL pipelines with Spark",
                    "evidence_ids": ["exp-002"],
                    "suggestion": "Frame the ETL pipeline work around Spark jobs",
                },
            ]
        )
        report = agent.analyze(_master(), _parsed_jd())
        assert len(report.items) == 2
        assert report.items[0].evidence_ids == ["exp-001"]
        assert report.overall_match_pct == 50.0
        assert agent.grounding_failures == []

    def test_matched_without_evidence_ids_fails(self) -> None:
        agent, _ = _agent_with_response(
            [
                {
                    "requirement": "Python",
                    "status": "matched",
                    "evidence": "Built REST APIs in Python",
                    "suggestion": None,
                }
            ]
        )
        with pytest.raises(GapGroundingError) as excinfo:
            agent.analyze(_master(), _parsed_jd())
        kinds = {f.kind for f in excinfo.value.failures}
        assert "gap_missing_evidence_ids" in kinds
        assert agent.grounding_failures == excinfo.value.failures

    def test_unknown_evidence_id_fails(self) -> None:
        agent, _ = _agent_with_response(
            [
                {
                    "requirement": "Python",
                    "status": "matched",
                    "evidence": "Built REST APIs in Python",
                    "evidence_ids": ["exp-001", "exp-999"],
                    "suggestion": None,
                }
            ]
        )
        with pytest.raises(GapGroundingError) as excinfo:
            agent.analyze(_master(), _parsed_jd())
        assert any(f.kind == "gap_invalid_evidence_id" and f.text == "exp-999" for f in excinfo.value.failures)

    def test_unmatched_with_evidence_id_fails(self) -> None:
        agent, _ = _agent_with_response(
            [
                {
                    "requirement": "Rust",
                    "status": "unmatched",
                    "evidence": None,
                    "evidence_ids": ["exp-001"],
                    "suggestion": "Learn Rust with a small project",
                }
            ]
        )
        with pytest.raises(GapGroundingError) as excinfo:
            agent.analyze(_master(), _parsed_jd())
        assert any(f.kind == "gap_unexpected_evidence" for f in excinfo.value.failures)


class TestSuggestionGrounding:
    def test_honest_gap_closure_suggestion_passes(self) -> None:
        agent, _ = _agent_with_response(
            [
                {
                    "requirement": "Snowflake",
                    "status": "unmatched",
                    "evidence": None,
                    "evidence_ids": [],
                    "suggestion": "Consider earning a Snowflake certification to close this gap",
                }
            ]
        )
        report = agent.analyze(_master(), _parsed_jd())
        assert report.items[0].status == "unmatched"

    def test_positioning_existing_evidence_passes(self) -> None:
        agent, _ = _agent_with_response(
            [
                {
                    "requirement": "Snowflake",
                    "status": "unmatched",
                    "evidence": None,
                    "evidence_ids": [],
                    "suggestion": "Frame existing Python SQL experience toward Snowflake work",
                }
            ]
        )
        report = agent.analyze(_master(), _parsed_jd())
        assert len(report.items) == 1

    def test_invented_skill_in_suggestion_fails(self) -> None:
        agent, _ = _agent_with_response(
            [
                {
                    "requirement": "Python",
                    "status": "matched",
                    "evidence_ids": ["exp-001"],
                    "evidence": "Built REST APIs in Python",
                    "suggestion": None,
                },
                {
                    "requirement": "Snowflake",
                    "status": "partial",
                    "evidence": "Related SQL work",
                    "evidence_ids": ["exp-002"],
                    "suggestion": "Highlight your Kubernetes and Terraform experience",
                },
            ]
        )
        with pytest.raises(GapGroundingError) as excinfo:
            agent.analyze(_master(), _parsed_jd())
        texts = {f.text.lower() for f in excinfo.value.failures}
        assert "kubernetes" in texts
        assert "terraform" in texts

    def test_invented_metric_in_suggestion_fails(self) -> None:
        agent, _ = _agent_with_response(
            [
                {
                    "requirement": "Snowflake",
                    "status": "unmatched",
                    "evidence": None,
                    "evidence_ids": [],
                    "suggestion": "Emphasize 15 years of experience and 99.9% uptime",
                }
            ]
        )
        with pytest.raises(GapGroundingError) as excinfo:
            agent.analyze(_master(), _parsed_jd())
        metric_failures = [f for f in excinfo.value.failures if f.category == "METRIC"]
        assert metric_failures
        assert any("15 years" in f.text for f in metric_failures)

    def test_invented_job_history_in_suggestion_fails(self) -> None:
        agent, _ = _agent_with_response(
            [
                {
                    "requirement": "Snowflake",
                    "status": "unmatched",
                    "evidence": None,
                    "evidence_ids": [],
                    "suggestion": "Mention that you worked at Google for 8 years",
                }
            ]
        )
        with pytest.raises(GapGroundingError) as excinfo:
            agent.analyze(_master(), _parsed_jd())
        texts = {f.text.lower() for f in excinfo.value.failures}
        assert "google" in texts
        assert any("8 years" in t for t in texts)

    def test_unsafe_claim_of_jd_requirement_skill_fails(self) -> None:
        """JD text is never evidence the candidate has the required skill."""
        agent, _ = _agent_with_response(
            [
                {
                    "requirement": "Rust",
                    "status": "unmatched",
                    "evidence": None,
                    "evidence_ids": [],
                    "suggestion": "Highlight your Rust experience",
                }
            ]
        )
        with pytest.raises(GapGroundingError) as excinfo:
            agent.analyze(_master(), _parsed_jd())
        assert any(
            f.category == "TECHNOLOGY" and f.text.lower() == "rust"
            for f in excinfo.value.failures
        )

    def test_unpositioned_unmatched_suggestion_fails(self) -> None:
        agent, _ = _agent_with_response(
            [
                {
                    "requirement": "Snowflake",
                    "status": "unmatched",
                    "evidence": None,
                    "evidence_ids": [],
                    "suggestion": "This is a nice-to-have",
                }
            ]
        )
        with pytest.raises(GapGroundingError) as excinfo:
            agent.analyze(_master(), _parsed_jd())
        assert any(f.kind == "gap_unsafe_suggestion" for f in excinfo.value.failures)


class TestUntrustedJdEscaping:
    def test_untrusted_jd_text_is_escaped_in_markdown(self) -> None:
        from src.domain.models import GapItem

        report = GapReport(
            items=[
                GapItem(
                    requirement="<script>alert(1)</script> **Rust** #urgent",
                    status="unmatched",
                    evidence=None,
                    evidence_ids=[],
                    suggestion="Learn Rust with a personal project",
                )
            ]
        )
        md = render_gap_report_md(report)
        assert "<script>" not in md
        assert "alert\\(1\\)" in md
        assert "\\<script\\>" in md
        assert "\\*\\*Rust\\*\\*" in md


class TestPipelinePreservesPriorReport:
    def test_grounding_failure_preserves_prior_report_and_records_warnings(
        self, monkeypatch, mock_renderer, tmp_path: Path
    ) -> None:
        master = _master()
        prior = GapReport(
            items=[
                {
                    "requirement": "Python",
                    "status": "matched",
                    "evidence": "Built REST APIs in Python",
                    "evidence_ids": ["exp-001"],
                }
            ],
            overall_match_pct=100.0,
        )
        prior_report = GapReport.model_validate(prior.model_dump())

        class FailingGapAgent:
            def analyze(self, master, parsed_jd):
                from src.domain.models import GroundingFailure

                failure = GroundingFailure(
                    kind="gap_invalid_evidence_id",
                    category="EVIDENCE",
                    text="exp-999",
                    message="Requirement 'Rust' cites unknown evidence ID 'exp-999'",
                )
                raise GapGroundingError("Gap analysis failed grounding", [failure])

        llm = MagicMock()
        llm.complete.return_value = json.dumps({"exp-001": 0.9})
        jd_parser = MagicMock()
        jd_parser.parse.return_value = _parsed_jd()

        pipeline = Pipeline(
            llm=llm,
            renderer=mock_renderer,
            jd_parser=jd_parser,
            gap_analysis=FailingGapAgent(),
        )

        existing_artifact = GenerationArtifact(
            pdf_bytes=b"%PDF-1.4 mock",
            final_page_count=1,
            final_layout=LayoutParams(),
            gap_report=prior_report,
        )
        monkeypatch.setattr(
            pipeline, "_run_layout_loop", lambda *args, **kwargs: existing_artifact
        )

        config = TailoredConfig(gap_report=True)
        artifact = pipeline.run(master, "Python and Rust role", config, tmp_path)

        assert artifact.gap_report == prior_report
        assert any("Gap report grounding failure" in w for w in artifact.warnings)
        assert any(f.text == "exp-999" for f in artifact.grounding_failures)


class TestManifestIncludesGroundingFailures:
    def test_run_manifest_persists_structured_grounding_failures(
        self, tmp_path: Path
    ) -> None:
        from src.domain.models import GroundingFailure, TailoredConfig
        from src.domain.run import RunPackage
        from src.infra.run_artifacts import MANIFEST_NAME, RunArtifactWriter

        artifact = GenerationArtifact(
            pdf_bytes=b"%PDF-1.4 mock",
            final_page_count=1,
            final_layout=LayoutParams(),
            grounding_failures=[
                GroundingFailure(
                    kind="gap_invalid_evidence_id",
                    category="EVIDENCE",
                    text="exp-999",
                    message="Unknown evidence ID",
                )
            ],
        )
        package = RunPackage(
            run_id="gap-failure",
            master=_master(),
            config=TailoredConfig(),
            artifact=artifact,
        )
        run = RunArtifactWriter(tmp_path / "runs").write(package)
        manifest = json.loads(
            (Path(run.run_dir) / MANIFEST_NAME).read_text(encoding="utf-8")
        )
        assert manifest["grounding_failures"][0]["text"] == "exp-999"
