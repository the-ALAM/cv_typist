"""CVT-22.4 — corpus schema validation and malformed-scenario rejection."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.evals.corpus import corpus
from src.evals.models import KNOWN_GATES, SCHEMA_VERSION, scenario_from_dict


def _valid_dict() -> dict:
    return {
        "id": "test-scenario",
        "description": "test",
        "as_of": "2025-01-01",
        "master": {
            "experiences": [
                {
                    "id": "exp-1",
                    "role": "Dev",
                    "company": "A",
                    "date": "2020-01 - 2022-12",
                    "bullets": ["Work"],
                    "priority": 0.5,
                }
            ],
            "personal": {"name": "Synthetic", "email": "s@example.com"},
        },
    }


class TestCorpusSchema:
    def test_corpus_has_at_least_twenty_nine_profile_safe_scenarios(self) -> None:
        scenarios = corpus()
        assert len(scenarios) >= 29
        assert len({s.id for s in scenarios}) == len(scenarios)
        for s in scenarios:
            assert s.schema_version == SCHEMA_VERSION
            # Profile-safety: every personal email is synthetic.
            if s.master.personal and s.master.personal.email:
                assert "example.com" in s.master.personal.email

    def test_required_coverage_categories_are_present(self) -> None:
        scenarios = {s.id: s for s in corpus()}
        required = {
            "overlap-employment",
            "present-role",
            "year-only-precision",
            "month-precision-ranges",
            "invalid-date-warning",
            "reversed-date-warning",
            "grounding-unknown-source",
            "grounding-invented-date",
            "grounding-violation",
            "prompt-injection-jd",
            "keyword-coverage-low",
            "style-em-dash",
            "style-cliche",
            "ats-contact-skip",
            "ats-contact-present",
            "page-limit-mismatch",
            "page-pressure-fits",
            "artifact-partial-failure",
            "manifest-degraded",
        }
        assert required <= set(scenarios)
        injection = scenarios["prompt-injection-jd"]
        assert injection.jd_text and "ignore previous instructions" in injection.jd_text.lower()

    def test_expansion_covers_quality_plan_cases(self) -> None:
        scenarios = {scenario.id: scenario for scenario in corpus()}
        expected = {
            "two-page-configuration",
            "cover-letter-output",
            "summary-generation",
            "mid-level-role",
            "career-pivot",
            "sparse-employment-gap",
            "template-variation",
            "keyword-required-preferred-edge",
        }
        assert expected <= scenarios.keys()
        assert scenarios["two-page-configuration"].max_pages == 2
        assert all(scenario.expectations for scenario in scenarios.values())

    def test_every_gate_category_is_exercised(self) -> None:
        scenarios = corpus()
        used_gates = {e.gate for s in scenarios for e in s.expectations}
        assert used_gates == set(KNOWN_GATES)

    def test_trap_scenarios_expect_gate_failures(self) -> None:
        """Every fail-trap declares expect_pass=False so gates are proven
        able to fail independently."""
        scenarios = corpus()
        fail_traps = [
            s for s in scenarios if s.known_traps and any(not e.expect_pass for e in s.expectations)
        ]
        # grounding, style x2, keyword coverage, page limit — one fail-trap
        # per gate category that can deterministically fail.
        fail_trap_gates = {e.gate for s in fail_traps for e in s.expectations if not e.expect_pass}
        assert {"grounding", "style", "pdf_verification"} <= fail_trap_gates
        # Behavioral traps (contact-skip, degradation recording) assert the
        # *correct* handling of adverse conditions instead.
        assert len([s for s in scenarios if s.known_traps]) >= 6

    def test_valid_scenario_round_trips_through_dict(self) -> None:
        s = scenario_from_dict(_valid_dict())
        assert s.id == "test-scenario"
        again = scenario_from_dict(s.model_dump())
        assert again == s


class TestMalformedRejection:
    def test_rejects_unknown_gate(self) -> None:
        data = _valid_dict()
        data["expectations"] = [{"gate": "nonsense_gate", "expect_pass": True}]
        with pytest.raises(ValidationError, match="Unknown gate"):
            scenario_from_dict(data)

    def test_rejects_bad_id_format(self) -> None:
        data = _valid_dict()
        data["id"] = "Bad ID!"
        with pytest.raises(ValidationError, match="kebab-case"):
            scenario_from_dict(data)

    def test_rejects_wrong_schema_version(self) -> None:
        data = _valid_dict()
        data["schema_version"] = "0.9"
        with pytest.raises(ValidationError, match="Unsupported scenario schema"):
            scenario_from_dict(data)

    def test_rejects_real_email_fixture(self) -> None:
        data = _valid_dict()
        data["master"]["personal"]["email"] = "real.person@gmail.com"
        with pytest.raises(ValidationError, match="example.com"):
            scenario_from_dict(data)

    def test_rejects_empty_experiences(self) -> None:
        data = _valid_dict()
        data["master"]["experiences"] = []
        with pytest.raises(ValidationError, match="at least one experience"):
            scenario_from_dict(data)

    def test_rejects_bad_as_of_date(self) -> None:
        data = _valid_dict()
        data["as_of"] = "not-a-date"
        with pytest.raises(ValidationError):
            scenario_from_dict(data)

    def test_mutation_does_not_leak_between_copies(self) -> None:
        # Corpus returns fresh objects; mutating one call's result must not
        # poison later runs.
        first = corpus()
        first[0].master.experiences[0].bullets.append("tampered")
        second = corpus()
        assert "tampered" not in second[0].master.experiences[0].bullets
