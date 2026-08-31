"""Unit tests for CVT-19 timeline domain models."""

from src.domain.timeline import (
    DatePrecision,
    DerivedExperienceFact,
    MonthInterval,
)


def _iv(start: int, end: int, exp_id: str = "e1") -> MonthInterval:
    return MonthInterval(
        start=start,
        end=end,
        precision=DatePrecision.MONTH,
        source_experience_id=exp_id,
    )


class TestMonthInterval:
    def test_months_inclusive(self) -> None:
        assert _iv(0, 11).months == 12

    def test_single_month(self) -> None:
        assert _iv(5, 5).months == 1

    def test_overlaps(self) -> None:
        assert _iv(0, 11).overlaps(_iv(6, 17))
        assert not _iv(0, 11).overlaps(_iv(12, 23))


class TestDerivedExperienceFact:
    def test_total_years_property(self) -> None:
        fact = DerivedExperienceFact(
            as_of="2026-09-01", total_months=78, total_years_display="6.5"
        )
        assert fact.total_years == 6.5

    def test_summary_line_mentions_as_of_and_months(self) -> None:
        fact = DerivedExperienceFact(
            as_of="2026-09-01", total_months=78, total_years_display="6.5"
        )
        line = fact.summary_line()
        assert "6.5 years" in line
        assert "78 months" in line
        assert "2026-09-01" in line

    def test_model_is_immutable_by_convention(self) -> None:
        fact = DerivedExperienceFact(
            as_of="2026-09-01", total_months=1, total_years_display="0.1"
        )
        copy = fact.model_copy(update={"total_months": 2})
        assert fact.total_months == 1
        assert copy.total_months == 2
