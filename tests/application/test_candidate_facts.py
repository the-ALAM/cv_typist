"""Unit tests for CVT-19 candidate-facts derivation (interval union)."""

from datetime import date

from src.application.candidate_facts import (
    derive_experience_fact,
    relevant_months,
    union_months,
)
from src.domain.models import ExperienceItem, MasterExperience, ProjectItem
from src.domain.timeline import DatePrecision, MonthInterval

AS_OF = date(2026, 9, 1)


def _iv(start: int, end: int, exp_id: str) -> MonthInterval:
    return MonthInterval(
        start=start, end=end, precision=DatePrecision.MONTH, source_experience_id=exp_id
    )


def _master(
    dates: list[str],
    projects: list[str] | None = None,
) -> MasterExperience:
    return MasterExperience(
        experiences=[
            ExperienceItem(
                id=f"exp-{i}",
                role="Engineer",
                company="Acme",
                date=d,
                bullets=["b"],
                keywords=[],
                priority=0.5,
            )
            for i, d in enumerate(dates)
        ],
        projects=[
            ProjectItem(name=f"p{i}", date=d, bullets=["b"]) for i, d in enumerate(projects or [])
        ],
    )


class TestUnionMonths:
    def test_disjoint_intervals_sum(self) -> None:
        # 2020 (12mo) + 2022 (12mo)
        assert (
            union_months([_iv(2020 * 12, 2020 * 12 + 11, "a"), _iv(2022 * 12, 2022 * 12 + 11, "b")])
            == 24
        )

    def test_overlapping_roles_not_double_counted(self) -> None:
        # 2020 full year + 2020-06..2021-05 overlap -> union Jan2020..May2021 = 17
        a = _iv(2020 * 12, 2020 * 12 + 11, "a")
        b = _iv(2020 * 12 + 5, 2021 * 12 + 4, "b")
        assert union_months([a, b]) == 17

    def test_adjacent_intervals_merge(self) -> None:
        a = _iv(2020 * 12, 2020 * 12 + 5, "a")  # Jan-Jun 2020
        b = _iv(2020 * 12 + 6, 2020 * 12 + 11, "b")  # Jul-Dec 2020
        assert union_months([a, b]) == 12

    def test_identical_intervals_count_once(self) -> None:
        assert (
            union_months([_iv(2020 * 12, 2020 * 12 + 11, "a"), _iv(2020 * 12, 2020 * 12 + 11, "b")])
            == 12
        )

    def test_empty(self) -> None:
        assert union_months([]) == 0


class TestDeriveExperienceFact:
    def test_total_is_union_of_employment(self) -> None:
        # 2020-01..2020-12 + 2020-06..2021-05 -> union Jan2020..May2021 = 17
        fact = derive_experience_fact(_master(["2020-01 - 2020-12", "2020-06 - 2021-05"]), AS_OF)
        assert fact.total_months == 17
        assert fact.total_years_display == "2"  # ceil(17/12) = 2
        assert fact.total_years == 1.4
        assert fact.total_years_rounded == 2
        assert fact.as_of == "2026-09-01"

    def test_projects_do_not_add_to_total(self) -> None:
        fact = derive_experience_fact(
            _master(["2020-01 - 2020-12"], projects=["2015 - 2019"]),
            AS_OF,
        )
        assert fact.total_months == 12  # project interval excluded

    def test_present_resolves_with_injected_as_of(self) -> None:
        fact = derive_experience_fact(_master(["2024-01 - Present"]), AS_OF)
        # Jan 2024..Sep 2026 inclusive = 33 months
        assert fact.total_months == 33

    def test_bad_ranges_excluded_with_warnings(self) -> None:
        fact = derive_experience_fact(_master(["2022 - 2020", "2020-01 - 2020-12", "???"]), AS_OF)
        assert fact.total_months == 12
        assert len(fact.excluded_warnings) == 2
        assert {w.reason for w in fact.excluded_warnings} == {"reversed", "unparseable"}

    def test_fact_carries_source_ids_and_precision(self) -> None:
        fact = derive_experience_fact(_master(["2020 - 2021", "2020-01 - Present"]), AS_OF)
        assert [e.experience_id for e in fact.employment] == ["exp-0", "exp-1"]
        assert fact.employment[0].interval.precision is DatePrecision.YEAR
        assert fact.employment[1].interval.precision is DatePrecision.MONTH

    def test_summary_line_quotable(self) -> None:
        fact = derive_experience_fact(_master(["2020 - 2025"]), AS_OF)
        line = fact.summary_line()
        assert "6 years" in line
        assert "never decimals" in line
        assert "as of 2026-09-01" in line


class TestRelevantMonths:
    def test_only_evidence_intervals_counted(self) -> None:
        master = _master(["2020-01 - 2021-12", "2024-01 - 2024-12"])
        # Evidence points only at the second experience.
        assert relevant_months(master, AS_OF, ["exp-1"]) == 12

    def test_unknown_ids_contribute_nothing(self) -> None:
        master = _master(["2020-01 - 2021-12"])
        assert relevant_months(master, AS_OF, ["does-not-exist"]) == 0
