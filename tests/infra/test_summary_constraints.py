"""Summary length/rounding constraints for reference-CV parity."""

from __future__ import annotations

from pathlib import Path

from src.application.candidate_facts import derive_experience_fact
from src.domain.models import ExperienceItem, MasterExperience, ResolvedContent
from src.infra.summary_writer import MAX_SUMMARY_CHARS, SummaryWriter, clamp_summary


class _LLM:
    def __init__(self, response: str) -> None:
        self.response = response

    def complete(self, system: str, user: str) -> str:
        return self.response


def _content() -> ResolvedContent:
    return ResolvedContent(
        experiences=[
            ExperienceItem(
                id="exp-1",
                role="Data Engineer",
                company="Mendel.AI",
                date="2024-12 - Present",
                bullets=["Built Python data pipelines with SQL and dbt"],
                priority=1.0,
            )
        ]
    )


def test_clamp_summary_caps_two_line_limit() -> None:
    long = "Built Python data pipelines with SQL dbt and Spark " * 12
    clamped = clamp_summary(long)
    assert len(clamped) <= MAX_SUMMARY_CHARS
    assert clamped.endswith(".")
    assert not clamped.endswith(" .")


def test_summary_writer_clamps_long_grounded_response() -> None:
    writer = SummaryWriter(llm=_LLM("Built Python data pipelines with SQL and dbt " * 10))
    summary = writer.write(_content())
    assert summary is not None
    assert len(summary) <= MAX_SUMMARY_CHARS
    assert summary.endswith(".")


def test_experience_years_round_up_to_whole_year() -> None:
    master = MasterExperience(
        experiences=[
            ExperienceItem(
                id="exp-1",
                role="Data Engineer",
                company="Mendel.AI",
                date="2022-01 - 2024-12",  # 36 months + 23 = 59 months -> ceil 5
                bullets=["Built pipelines"],
                priority=1.0,
            ),
            ExperienceItem(
                id="exp-2",
                role="Data Engineer",
                company="Mendel.AI",
                date="2020-01 - 2021-11",  # 23 months
                bullets=["Built pipelines"],
                priority=0.5,
            ),
        ],
        summary="Reference summary",
    )
    from datetime import date

    fact = derive_experience_fact(master, date(2025, 1, 1))
    assert fact.total_months == 59
    assert fact.total_years_display == "5"
    assert fact.total_years_rounded == 5
    assert "4.9" not in fact.summary_line()
    assert "5 years" in fact.summary_line()


def test_master_summary_round_trips() -> None:
    from src.infra.loader import load_master

    master = load_master(Path("data/master_example.yaml"))
    assert master.summary
    assert len(master.summary) <= MAX_SUMMARY_CHARS
