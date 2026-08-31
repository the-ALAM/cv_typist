"""Unit tests for CVT-19 timeline date-range normalization."""

from datetime import date

import pytest

from src.domain.models import ExperienceItem, MasterExperience
from src.domain.timeline import DatePrecision
from src.infra.timeline_parser import normalize_employment, parse_date_range

AS_OF = date(2026, 9, 1)


class TestParseDateRange:
    @pytest.mark.parametrize(
        ("raw", "start", "end", "precision"),
        [
            ("2020-01 – 2022-06", 2020 * 12, 2022 * 12 + 5, "month"),
            ("2020-01 - 2022-06", 2020 * 12, 2022 * 12 + 5, "month"),
            ("2020-01—2022-06", 2020 * 12, 2022 * 12 + 5, "month"),
            ("2020/01 - 2022/06", 2020 * 12, 2022 * 12 + 5, "month"),
            ("March 2021 - March 2022", 2021 * 12 + 2, 2022 * 12 + 2, "month"),
            ("Mar 2021 to Mar 2022", 2021 * 12 + 2, 2022 * 12 + 2, "month"),
            ("2021-03 bis 2022-03", 2021 * 12 + 2, 2022 * 12 + 2, "month"),
            ("2020 - 2022", 2020 * 12, 2022 * 12 + 11, "year"),
            ("2020-2022", 2020 * 12, 2022 * 12 + 11, "year"),
            ("2021 to Present", 2021 * 12, 2026 * 12 + 8, "year"),
            ("2021 - Current", 2021 * 12, 2026 * 12 + 8, "year"),
            ("2021 - heute", 2021 * 12, 2026 * 12 + 8, "year"),
            ("2021-01 - Present", 2021 * 12, 2026 * 12 + 8, "month"),
        ],
    )
    def test_supported_formats(
        self, raw: str, start: int, end: int, precision: str
    ) -> None:
        interval, warnings = parse_date_range(raw, AS_OF)
        assert interval is not None, f"failed to parse {raw!r}: {warnings}"
        assert interval.start == start
        assert interval.end == end
        assert interval.precision.value == precision
        assert warnings == []

    def test_present_resolves_to_injected_as_of_not_wall_clock(self) -> None:
        interval, _ = parse_date_range("2020-01 - Present", date(2030, 1, 15))
        assert interval is not None
        assert interval.end == 2030 * 12  # January 2030

    def test_year_only_convention_is_jan_to_dec(self) -> None:
        interval, _ = parse_date_range("2019 - 2021", AS_OF)
        assert interval is not None
        assert interval.start == 2019 * 12  # January 2019
        assert interval.end == 2021 * 12 + 11  # December 2021

    def test_mixed_precision_promotes_to_year(self) -> None:
        interval, _ = parse_date_range("2019 - Mar 2021", AS_OF)
        assert interval is not None
        assert interval.precision is DatePrecision.YEAR

    def test_reversed_range_warns_and_excludes(self) -> None:
        interval, warnings = parse_date_range("2022-06 - 2020-01", AS_OF)
        assert interval is None
        assert any(w.reason == "reversed" for w in warnings)

    @pytest.mark.parametrize("raw", ["", "gibberish", "since forever", "13/2020 - 2021"])
    def test_unparseable_range_warns_and_excludes(self, raw: str) -> None:
        interval, warnings = parse_date_range(raw, AS_OF)
        assert interval is None
        assert any(w.reason in ("unparseable", "empty") for w in warnings)


class TestNormalizeEmployment:
    def _master(self, *dates: str) -> MasterExperience:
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
            ]
        )

    def test_all_experiences_normalized_with_ids(self) -> None:
        master = self._master("2020-01 - 2022-06", "2021 - Present")
        normalized, warnings = normalize_employment(master, AS_OF)
        assert len(normalized) == 2
        assert all(n.interval is not None for n in normalized)
        assert [n.experience_id for n in normalized] == ["exp-0", "exp-1"]
        assert normalized[0].interval.source_experience_id == "exp-0"
        assert warnings == []

    def test_bad_ranges_carry_warnings_and_no_interval(self) -> None:
        master = self._master("2022 - 2020", "nonsense")
        normalized, warnings = normalize_employment(master, AS_OF)
        assert len(normalized) == 2
        assert all(n.interval is None for n in normalized)
        assert {w.reason for w in warnings} == {"reversed", "unparseable"}
        assert {w.experience_id for w in warnings} == {"exp-0", "exp-1"}

    def test_raw_date_preserved_for_audit(self) -> None:
        master = self._master("2020-01 - 2022-06")
        normalized, _ = normalize_employment(master, AS_OF)
        assert normalized[0].raw_date == "2020-01 - 2022-06"
