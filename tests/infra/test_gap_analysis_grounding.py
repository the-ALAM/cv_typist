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


class TestDateRegex:
    def test_date_regex_does_not_match_separately_or_other_words(self) -> None:
        from src.infra.grounding import _DATE_RE

        assert _DATE_RE.search("while positioning AWS experience separately") is None
        assert _DATE_RE.search("marketing and maybe September") is not None
        assert _DATE_RE.search("Sep 2020") is not None
        assert _DATE_RE.search("2020 – 2024") is not None

    def test_date_regex_flags_real_month_but_not_word_prefix(self) -> None:
        from src.infra.grounding import _DATE_RE

        text = "Worked as a marketing specialist separately in May 2021"
        matches = [match.group().strip() for match in _DATE_RE.finditer(text)]
        assert "May 2021" in matches
        assert not any("separately" in match.lower() for match in matches)


class TestRealGapReportPhrases:
    def test_previously_failing_grounded_phrases_pass(self) -> None:
        from src.domain.models import (
            EducationItem,
            ExperienceItem,
            GapItem,
            MasterExperience,
        )

        master = MasterExperience(
            experiences=[
                ExperienceItem(
                    id="exp-001",
                    role="Data Engineer",
                    company="Acme Corp",
                    date="2017-09 – 2024-03",
                    bullets=[
                        "Built ETL pipeline with Python/Spark/Airflow",
                        "Designed Grafana dashboard with custom queries",
                    ],
                    keywords=[
                        "ETL",
                        "Python",
                        "Spark",
                        "Airflow",
                        "Grafana",
                        "AWS",
                        "PyTorch",
                        "scikit-learn",
                        "BERT",
                    ],
                    priority=0.9,
                )
            ],
            skills={
                "Languages": ["Python", "SQL"],
                "Tools": ["Grafana", "Celery"],
            },
            education=[
                EducationItem(
                    institution="Technical University",
                    location="Berlin",
                    degree="M.Sc. Computer Science",
                    date="2017 – 2019",
                )
            ],
        )
        items = [
            GapItem(
                requirement="Azure",
                status="unmatched",
                evidence=None,
                evidence_ids=[],
                suggestion=(
                    "No Azure evidence; consider an Azure fundamentals "
                    "certification or small Azure project, while positioning "
                    "AWS experience separately."
                ),
            ),
            GapItem(
                requirement="dbt transformation",
                status="partial",
                evidence="Built ETL pipeline with Python/Spark/Airflow; no dbt-specific evidence.",
                evidence_ids=["exp-001"],
                suggestion=(
                    "Highlight ETL/transformation experience and complete a "
                    "small dbt project to close the tool gap."
                ),
            ),
            GapItem(
                requirement="Informatica IDMC data integration",
                status="unmatched",
                evidence=None,
                evidence_ids=[],
                suggestion=(
                    "No Informatica IDMC evidence; consider IDMC "
                    "training/certification or emphasize general ETL/data "
                    "integration experience."
                ),
            ),
            GapItem(
                requirement="Power BI",
                status="partial",
                evidence="Built Grafana dashboard with custom queries; no Power BI evidence.",
                evidence_ids=["exp-001"],
                suggestion=(
                    "No Excel evidence; consider a spreadsheet/Excel skills "
                    "refresher if needed."
                ),
            ),
            GapItem(
                requirement="Tableau",
                status="partial",
                evidence="Built Grafana dashboard with custom queries; no Tableau evidence.",
                evidence_ids=["exp-001"],
                suggestion=None,
            ),
            GapItem(
                requirement="Machine Learning",
                status="partial",
                evidence="Trained BERT model with scikit-learn and PyTorch",
                evidence_ids=["exp-001"],
                suggestion=(
                    "Position PyTorch/scikit-learn ML work and complete a small "
                    "TensorFlow project or certification if needed."
                ),
            ),
            GapItem(
                requirement="5 years of work experience",
                status="matched",
                evidence=(
                    "Professional roles from 2017-09 through 2024-03, including "
                    "overlapping roles, exceed 5 years."
                ),
                evidence_ids=["exp-001"],
                suggestion=None,
            ),
            GapItem(
                requirement="Education: Bachelor's degree or equivalent experience in a related field",
                status="matched",
                evidence="M.Sc. Computer Science",
                evidence_ids=[],
                suggestion=None,
            ),
        ]
        agent, _ = _agent_with_response([])
        failures = agent._validate_report(master, items)
        assert failures == []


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


class TestPromptAndSecondRunPhrases:
    def test_gap_prompt_includes_experience_ids(self) -> None:
        agent, llm = _agent_with_response([])
        parsed = _parsed_jd()
        # _build_user_message is tested directly; the LLM was not called.
        built = agent._build_user_message(_master(), parsed)
        assert "[exp-001]" in built
        assert "[exp-002]" in built

    def test_second_real_gap_report_phrases_are_not_false_positives(self) -> None:
        from src.domain.models import EducationItem, ExperienceItem, GapItem, MasterExperience

        master = MasterExperience(
            experiences=[
                ExperienceItem(
                    id="exp-001",
                    role="Senior Software Engineer",
                    company="Acme Corp",
                    date="2017-09 – 2024-03",
                    bullets=[
                        "Built ETL data pipeline at O'Brien & Partners and led Kafka event-driven migration at Acme.",
                        "SQL listed in skills; PostgreSQL used at Acme and O'Brien & Partners; MySQL used at Small Agency.",
                        "AWS, Docker, and Kubernetes are used in cloud engineering roles.",
                        "Roles span 2017-09 to 2024-03, over 6 years, including overlapping software and data engineering roles.",
                    ],
                    keywords=[
                        "SQL", "PostgreSQL", "MySQL", "AWS", "Docker", "Kubernetes",
                        "Python", "ETL", "Kafka", "PyTorch", "scikit-learn", "Grafana",
                    ],
                    priority=1.0,
                ),
            ],
            skills={
                "Languages": ["Python", "SQL", "BASH"],
                "Tools": ["Grafana", "Docker", "AWS", "Kubernetes", "PyTorch", "scikit-learn"],
            },
            education=[
                EducationItem(
                    institution="Technical University of Munich",
                    location="Munich",
                    degree="M.Sc. Computer Science",
                    date="2019 – 2021",
                )
            ],
        )
        items = [
            GapItem(
                requirement="Security",
                status="partial",
                evidence="AWS, Docker, and Kubernetes are used in cloud engineering roles.",
                evidence_ids=["exp-001"],
                suggestion=(
                    "Document any existing access-control, encryption, or least-privilege "
                    "work if applicable, or complete a data-security/cloud-security "
                    "certification and add a safe project."
                ),
            ),
            GapItem(
                requirement="Exploratory data analysis",
                status="partial",
                evidence="Roles span 2017-09 to 2024-03, over 6 years, including overlapping software and data engineering roles.",
                evidence_ids=["exp-001"],
                suggestion=(
                    "Frame any exploratory analysis in the research or Grafana work if "
                    "truthful, or add an EDA notebook/project with clear questions and findings."
                ),
            ),
            GapItem(
                requirement="Snowflake",
                status="unmatched",
                evidence=None,
                evidence_ids=[],
                suggestion=(
                    "Complete a Snowflake certification or hands-on project; do not claim "
                    "Snowflake experience without actual use."
                ),
            ),
            GapItem(
                requirement="Azure",
                status="unmatched",
                evidence=None,
                evidence_ids=[],
                suggestion=(
                    "Add an Azure fundamentals certification or hands-on Azure project; "
                    "do not claim Azure experience without actual use."
                ),
            ),
            GapItem(
                requirement="dbt",
                status="unmatched",
                evidence=None,
                evidence_ids=[],
                suggestion=(
                    "Complete a dbt project or certification; do not claim dbt experience without actual use."
                ),
            ),
            GapItem(
                requirement="IDMC",
                status="unmatched",
                evidence=None,
                evidence_ids=[],
                suggestion=(
                    "Gain IDMC exposure through a certification or hands-on project; "
                    "do not claim IDMC experience without actual use."
                ),
            ),
            GapItem(
                requirement="Power BI",
                status="partial",
                evidence="Built Grafana dashboard with custom queries",
                evidence_ids=["exp-001"],
                suggestion=(
                    "Add a Power BI project if needed; Grafana dashboard experience is "
                    "not Power BI experience."
                ),
            ),
            GapItem(
                requirement="Tableau",
                status="unmatched",
                evidence=None,
                evidence_ids=[],
                suggestion=(
                    "Add a Tableau project or certification; do not claim Tableau experience without actual use."
                ),
            ),
            GapItem(
                requirement="Excel",
                status="unmatched",
                evidence=None,
                evidence_ids=[],
                suggestion=(
                    "Add Excel-based analysis examples only if actually used; otherwise "
                    "complete a short Excel analytics project."
                ),
            ),
            GapItem(
                requirement="R",
                status="unmatched",
                evidence=None,
                evidence_ids=[],
                suggestion=(
                    "Complete an R project or certification; do not claim R experience without actual use."
                ),
            ),
            GapItem(
                requirement="TensorFlow",
                status="partial",
                evidence="Trained PyTorch models",
                evidence_ids=["exp-001"],
                suggestion=(
                    "If TensorFlow is required, complete a TensorFlow project or "
                    "certification; PyTorch experience does not equal TensorFlow experience."
                ),
            ),
            GapItem(
                requirement="Azure Machine Learning",
                status="unmatched",
                evidence=None,
                evidence_ids=[],
                suggestion=(
                    "Add an Azure Machine Learning certification or hands-on project; "
                    "do not claim Azure ML experience without actual use."
                ),
            ),
            GapItem(
                requirement="Education: Master's degree in a related field",
                status="matched",
                evidence="M.Sc. Computer Science from Technical University of Munich",
                evidence_ids=["Education: M.Sc. Computer Science from Technical University of Munich"],
                suggestion=None,
            ),
        ]
        agent, _ = _agent_with_response([])
        failures = agent._validate_report(master, items)
        assert failures == []


class TestThirdRunPhrases:
    def test_third_real_gap_report_phrases_are_not_false_positives(self) -> None:
        from src.domain.models import ExperienceItem, GapItem, MasterExperience

        master = MasterExperience(
            experiences=[
                ExperienceItem(
                    id="exp-001",
                    role="Software Engineer",
                    company="Acme Corp",
                    date="October 2020 - Present",
                    bullets=[
                        "Built data pipelines and ML models with Python and SQL",
                        "Applied governance and data quality practices",
                    ],
                    keywords=["Python", "SQL", "Azure", "AWS", "ML", "data governance"],
                    priority=1.0,
                )
            ],
            skills={
                "Data": ["Data Governance", "Data Quality", "ETL"],
                "Cloud": ["Azure", "AWS"],
                "ML": ["ML"],
            },
        )
        items = [
            GapItem(
                requirement="Data quality, integrity, and security practices",
                status="partial",
                evidence="Applied governance and data quality practices",
                evidence_ids=["exp-001"],
                suggestion=(
                    "Emphasize governance and data quality examples; add explicit "
                    "security practices such as access control or PII handling only if "
                    "genuinely performed."
                ),
            ),
            GapItem(
                requirement="Cloud data infrastructure deployment and maintenance",
                status="partial",
                evidence="Used Azure and AWS",
                evidence_ids=["exp-001"],
                suggestion=(
                    "Frame Azure/AWS work around deployed or maintained data "
                    "infrastructure; add specifics on monitoring, IaC, or operations if available."
                ),
            ),
            GapItem(
                requirement="Exploratory data analysis",
                status="partial",
                evidence="Built ML models",
                evidence_ids=["exp-001"],
                suggestion=(
                    "Highlight EDA performed in data science or ML work and document "
                    "notebooks or analyses where truthful."
                ),
            ),
            GapItem(
                requirement="Excel",
                status="unmatched",
                evidence=None,
                evidence_ids=[],
                suggestion=(
                    "Add Excel experience only if genuinely used; otherwise complete a "
                    "relevant spreadsheet/analytics project."
                ),
            ),
            GapItem(
                requirement="TensorFlow",
                status="unmatched",
                evidence=None,
                evidence_ids=[],
                suggestion=(
                    "Add TensorFlow experience only if genuinely used; otherwise complete "
                    "a TensorFlow project or certification."
                ),
            ),
            GapItem(
                requirement="Predictive analytics",
                status="partial",
                evidence="Built ML models",
                evidence_ids=["exp-001"],
                suggestion=(
                    "Frame ML models as predictive analytics where truthful and add "
                    "concrete predictive outcomes if available."
                ),
            ),
            GapItem(
                requirement="5+ years experience",
                status="partial",
                evidence=(
                    "Roles span Oct 2020 to Present with a gap, totaling about 4.2 years; "
                    "not 5+ years."
                ),
                evidence_ids=["exp-001"],
                suggestion=None,
            ),
            GapItem(
                requirement="5+ years experience",
                status="partial",
                evidence="Relevant roles from 2020 to present",
                evidence_ids=["exp-001"],
                suggestion=(
                    "Position the full relevant date range and target roles requiring "
                    "3-4 years; add additional documented experience only if genuinely available."
                ),
            ),
        ]
        agent, _ = _agent_with_response([])
        failures = agent._validate_report(master, items)
        assert failures == []


class TestFourthRunPhrases:
    def test_fourth_real_gap_report_phrases_are_not_false_positives(self) -> None:
        from src.domain.models import ExperienceItem, GapItem, MasterExperience

        master = MasterExperience(
            experiences=[
                ExperienceItem(
                    id="exp-001",
                    role="Data Engineer",
                    company="Mendel.AI",
                    date="December 2022 - Present",
                    bullets=[
                        "SQL is listed in the data engineering role and in the candidate skills.",
                        "SQL, data warehousing, and lakehouse experience are present, but Snowflake is not explicitly listed.",
                        "ETL, data governance, and data integration experience are present, but Informatica IDMC is not listed.",
                        "Power BI/Superset visualization is listed, but Tableau is not explicitly listed.",
                        "Machine learning and computer vision experience are present, but TensorFlow is not listed.",
                    ],
                    keywords=["SQL", "ETL", "Data Governance", "Power BI", "AWS", "Azure"],
                    priority=1.0,
                )
            ],
            skills={"Languages": ["SQL"], "Cloud": ["AWS", "Azure"]},
        )
        items = [
            GapItem(
                requirement="SQL",
                status="matched",
                evidence="SQL is listed in the data engineering role and in the candidate skills.",
                evidence_ids=["exp-001"],
                suggestion=None,
            ),
            GapItem(
                requirement="Snowflake",
                status="partial",
                evidence="SQL, data warehousing, and lakehouse experience are present, but Snowflake is not explicitly listed.",
                evidence_ids=["exp-001"],
                suggestion=None,
            ),
            GapItem(
                requirement="IDMC",
                status="partial",
                evidence="Informatica IDMC is not listed.",
                evidence_ids=["exp-001"],
                suggestion=None,
            ),
            GapItem(
                requirement="Tableau",
                status="partial",
                evidence="Power BI/Superset visualization is listed, but Tableau is not explicitly listed.",
                evidence_ids=["exp-001"],
                suggestion=None,
            ),
            GapItem(
                requirement="5+ years",
                status="partial",
                evidence="Relevant experience is under 5 years.",
                evidence_ids=["exp-001"],
                suggestion=(
                    "Clarify total relevant years and emphasize depth/impact; if under 5 "
                    "years, pursue additional data engineering experience/projects rather "
                    "than inflating dates."
                ),
            ),
        ]
        agent, _ = _agent_with_response([])
        failures = agent._validate_report(master, items)
        assert failures == []


class TestFifthRunPhrases:
    def test_month_name_ranges_and_under_years_phrase_grounded(self) -> None:
        from src.domain.models import ExperienceItem, GapItem, MasterExperience
        from src.infra.gap_analysis import _experience_span_years

        master = MasterExperience(
            experiences=[
                ExperienceItem(
                    id="exp-001",
                    role="Software Engineer",
                    company="Egyptian Space Agency",
                    date="October 2020 - July 2021",
                    bullets=["Designed CubeSats"],
                    keywords=["Embedded C"],
                    priority=0.4,
                ),
                ExperienceItem(
                    id="exp-002",
                    role="Data Engineer",
                    company="Mendel.AI",
                    date="December 2022 - Present",
                    bullets=["Built data pipelines"],
                    keywords=["SQL", "Python"],
                    priority=1.0,
                ),
            ],
            skills={"Languages": ["SQL", "Python"]},
        )
        assert _experience_span_years(master) > 4.0
        items = [
            GapItem(
                requirement="5+ years of experience",
                status="partial",
                evidence=(
                    "Experience history shows roles from Oct 2020–Jul 2021 and "
                    "Dec 2022–present, totaling under 5 years plus current tenure."
                ),
                evidence_ids=["exp-002"],
                suggestion=None,
            )
        ]
        agent, _ = _agent_with_response([])
        failures = agent._validate_report(master, items)
        assert failures == []


class TestSixthRunPhrases:
    def test_sixth_real_gap_report_phrases_are_not_false_positives(self) -> None:
        from src.domain.models import ExperienceItem, GapItem, MasterExperience

        master = MasterExperience(
            experiences=[
                ExperienceItem(
                    id="exp-001",
                    role="Data Engineer",
                    company="Mendel.AI",
                    date="December 2022 - Present",
                    bullets=["Built data pipelines with SQL and Python"],
                    keywords=["SQL", "Python", "Azure"],
                    priority=1.0,
                )
            ],
            skills={"Languages": ["SQL", "Python"], "Cloud": ["Azure"]},
        )
        items = [
            GapItem(
                requirement="Excel",
                status="unmatched",
                evidence=None,
                evidence_ids=[],
                suggestion=(
                    "Add Excel-based analysis examples if used; otherwise complete a "
                    "short Excel analytics project."
                ),
            ),
            GapItem(
                requirement="5+ years experience",
                status="partial",
                evidence=(
                    "Cumulative listed experience is about 4+ years across three "
                    "roles with a gap."
                ),
                evidence_ids=["exp-001"],
                suggestion=(
                    "Present cumulative ~4+ years and target roles requiring 3-4 "
                    "years; if 5+ is firm, add qualifying experience or emphasize depth."
                ),
            ),
        ]
        agent, _ = _agent_with_response([])
        failures = agent._validate_report(master, items)
        assert failures == []


class TestSeventhRunPhrases:
    def test_gain_experience_span_date_and_sentence_start_words(self) -> None:
        from src.domain.models import ExperienceItem, GapItem, MasterExperience
        from src.infra.gap_analysis import (
            _experience_intervals,
            _interval_covered,
            _parse_date_range_interval,
        )

        master = MasterExperience(
            experiences=[
                ExperienceItem(
                    id="exp-001",
                    role="Software Engineer",
                    company="Egyptian Space Agency",
                    date="October 2020 - July 2021",
                    bullets=["Designed CubeSats"],
                    keywords=["Embedded C"],
                    priority=0.4,
                ),
                ExperienceItem(
                    id="exp-002",
                    role="Software Engineer",
                    company="nWeave",
                    date="December 2022 - December 2024",
                    bullets=["Built scalable systems"],
                    keywords=["Python"],
                    priority=0.8,
                ),
                ExperienceItem(
                    id="exp-003",
                    role="Data Engineer",
                    company="Mendel.AI",
                    date="December 2024 - Present",
                    bullets=["Built data pipelines"],
                    keywords=["SQL", "Python"],
                    priority=1.0,
                ),
            ],
            skills={"Languages": ["SQL", "Python"]},
        )
        interval = _parse_date_range_interval("Dec 2022-present")
        assert interval is not None
        assert _interval_covered(interval, _experience_intervals(master))
        items = [
            GapItem(
                requirement="Snowflake",
                status="unmatched",
                evidence=None,
                evidence_ids=[],
                suggestion=(
                    "Gain Snowflake experience through a certification or hands-on "
                    "cloud data warehouse project."
                ),
            ),
            GapItem(
                requirement="5+ years of experience",
                status="partial",
                evidence=(
                    "Approximately 3-4 years across roles (Oct 2020-Jul 2021, "
                    "Dec 2022-present), below 5+ years."
                ),
                evidence_ids=["exp-003"],
                suggestion=(
                    "Continue accumulating relevant experience; emphasize impact and "
                    "tenure in data engineering roles."
                ),
            ),
        ]
        agent, _ = _agent_with_response([])
        failures = agent._validate_report(master, items)
        assert failures == []


class TestEighthRunPhrases:
    def test_eda_case_study_and_negative_azure_cloud(self) -> None:
        from src.domain.models import ExperienceItem, GapItem, MasterExperience

        master = MasterExperience(
            experiences=[
                ExperienceItem(
                    id="exp-001",
                    role="Data Engineer",
                    company="Mendel.AI",
                    date="December 2022 - Present",
                    bullets=["Built data pipelines with SQL and Python"],
                    keywords=["SQL", "Python", "Azure"],
                    priority=1.0,
                )
            ],
            skills={
                "Languages": ["SQL", "Python"],
                "Cloud": ["Azure", "AWS"],
                "Machine Learning": ["Clustering", "Classification"],
            },
        )
        items = [
            GapItem(
                requirement="Exploratory data analysis",
                status="partial",
                evidence="Built data pipelines",
                evidence_ids=["exp-001"],
                suggestion=(
                    "Highlight any analysis or statistics work from existing "
                    "experience or add an EDA case study to demonstrate this skill."
                ),
            ),
            GapItem(
                requirement="Azure Machine Learning",
                status="partial",
                evidence=(
                    "Azure cloud experience and machine learning experience are "
                    "present separately, but Azure Machine Learning specifically is "
                    "not described."
                ),
                evidence_ids=["exp-001"],
                suggestion=None,
            ),
        ]
        agent, _ = _agent_with_response([])
        failures = agent._validate_report(master, items)
        assert failures == []
