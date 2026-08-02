"""Unit tests for the job evaluator: deterministic eligibility gate + scoring."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.application.ports import LLMClientPort
from src.domain.evaluation import (
    CandidateEligibility,
    DimensionScore,
    EligibilityStatus,
    JDRequirements,
    LocationCheck,
    classify_eligibility,
    evaluate_eligibility,
    verdict_for,
    weighted_score,
)
from src.domain.exceptions import SelectionError
from src.domain.models import MasterExperience
from src.infra.job_evaluator import JobEvaluator
from src.infra.profile_loader import CandidateProfile

SCORING_JSON = """{
  "technical_skills": {"score": 90, "notes": "core skills match"},
  "experience_match": {"score": 80, "notes": "related domain"},
  "behavioral_fit": {"score": 70, "notes": "culture aligned"},
  "career_alignment": {"score": 80, "notes": "builds toward goals"},
  "strengths": ["Python", "FastAPI"],
  "gaps": ["Kafka in production"],
  "recommendation": "Apply — address Kafka gap in cover letter"
}"""


def _jd_with(*phrases: str) -> str:
    return "Backend Engineer at Acme Corp. " + " ".join(phrases) + " Python required."


def _master() -> MasterExperience:
    return MasterExperience(experiences=[])


def _empty_profile() -> CandidateProfile:
    return CandidateProfile(master=_master())


def _full_profile() -> CandidateProfile:
    return CandidateProfile(
        master=_master(),
        behavioral_notes=["async-first, written decisions"],
        career_goals=["Lead backend platform teams"],
    )


# ── classify_eligibility ────────────────────────────────────────────────────────


class TestClassifyEligibility:
    def test_silent_posting_is_not_explicit(self) -> None:
        reqs = classify_eligibility(_jd_with("We are looking for a backend engineer."))
        assert reqs.explicit is False
        assert reqs.citizenship_required is False

    def test_must_be_citizen(self) -> None:
        reqs = classify_eligibility(_jd_with("Must be a US citizen."))
        assert reqs.citizenship_required is True
        assert "us" in reqs.citizenship_countries

    def test_permanent_resident_required(self) -> None:
        reqs = classify_eligibility(_jd_with("Permanent residents only."))
        assert reqs.citizenship_required is True

    def test_security_clearance(self) -> None:
        reqs = classify_eligibility(_jd_with("A security clearance is required."))
        assert reqs.clearance_required is True

    def test_security_clearance_with_level(self) -> None:
        reqs = classify_eligibility(_jd_with("Must hold SC cleared status."))
        assert reqs.clearance_required is True
        assert reqs.clearance_level is not None

    def test_work_rights_required(self) -> None:
        reqs = classify_eligibility(_jd_with("Candidates must have the right to work in Germany."))
        assert reqs.work_rights_required is True

    def test_valid_work_permit(self) -> None:
        reqs = classify_eligibility(_jd_with("Must already hold a valid work permit."))
        assert reqs.work_rights_required is True

    def test_named_visa_class(self) -> None:
        reqs = classify_eligibility(_jd_with("Must hold an EU Blue Card."))
        assert "eu blue card" in reqs.named_visa_class

    def test_welcomes_international(self) -> None:
        reqs = classify_eligibility(
            _jd_with("International applicants are welcome. We sponsor visas.")
        )
        assert reqs.welcomes_international is True
        assert reqs.explicit is True

    def test_company_location_not_counted_as_citizenship(self) -> None:
        reqs = classify_eligibility(
            _jd_with("US-based company with offices in Berlin. We welcome all applicants.")
        )
        assert reqs.citizenship_required is False


# ── evaluate_eligibility (deterministic gate) ───────────────────────────────────


class TestEligibilityGate:
    def test_silence_is_unverified_but_eligible(self) -> None:
        result = evaluate_eligibility(CandidateEligibility(), JDRequirements())
        assert result.eligible is True
        assert result.unverified == ["eligibility_silence"]
        assert result.checks[0].status is EligibilityStatus.UNVERIFIED

    def test_citizenship_fail_closed(self) -> None:
        reqs = JDRequirements(citizenship_required=True, citizenship_countries=["us"])
        result = evaluate_eligibility(CandidateEligibility(citizenship=["Germany"]), reqs)
        assert result.eligible is False
        assert any(c.criterion == "citizenship" for c in result.failed_checks)

    def test_citizenship_pass(self) -> None:
        reqs = JDRequirements(citizenship_required=True, citizenship_countries=["us"])
        result = evaluate_eligibility(CandidateEligibility(citizenship=["United States"]), reqs)
        assert result.eligible is True

    def test_citizenship_required_without_specific_country(self) -> None:
        reqs = JDRequirements(citizenship_required=True, citizenship_countries=[])
        assert evaluate_eligibility(CandidateEligibility(citizenship=["Germany"]), reqs).eligible
        assert not evaluate_eligibility(CandidateEligibility(), reqs).eligible

    def test_clearance_required(self) -> None:
        reqs = JDRequirements(clearance_required=True)
        assert evaluate_eligibility(
            CandidateEligibility(security_clearances=["UK SC"]), reqs
        ).eligible
        assert not evaluate_eligibility(CandidateEligibility(), reqs).eligible

    def test_work_rights_pass_with_visa(self) -> None:
        reqs = JDRequirements(work_rights_required=True)
        result = evaluate_eligibility(CandidateEligibility(visa_classes=["EU Blue Card"]), reqs)
        assert result.eligible is True

    def test_work_rights_fail_with_no_facts(self) -> None:
        reqs = JDRequirements(work_rights_required=True)
        assert not evaluate_eligibility(CandidateEligibility(), reqs).eligible

    def test_named_visa_pass(self) -> None:
        reqs = JDRequirements(named_visa_class=["eu blue card"])
        result = evaluate_eligibility(CandidateEligibility(visa_classes=["EU Blue Card"]), reqs)
        assert result.eligible is True

    def test_named_visa_fail(self) -> None:
        reqs = JDRequirements(named_visa_class=["h-1b"])
        result = evaluate_eligibility(CandidateEligibility(visa_classes=["EU Blue Card"]), reqs)
        assert not result.eligible
        assert any(c.criterion == "visa" for c in result.failed_checks)

    def test_citizen_does_not_need_named_visa(self) -> None:
        reqs = JDRequirements(named_visa_class=["h-1b"])
        result = evaluate_eligibility(CandidateEligibility(citizenship=["United States"]), reqs)
        assert result.eligible is True

    def test_welcome_overrides_work_rights(self) -> None:
        reqs = JDRequirements(work_rights_required=True, welcomes_international=True)
        assert evaluate_eligibility(CandidateEligibility(), reqs).eligible is True

    def test_welcome_does_not_override_citizenship_fail(self) -> None:
        reqs = JDRequirements(
            citizenship_required=True, citizenship_countries=["us"], welcomes_international=True
        )
        assert not evaluate_eligibility(CandidateEligibility(), reqs).eligible


# ── scoring helpers ─────────────────────────────────────────────────────────────


class TestScoring:
    def test_weighted_score(self) -> None:
        dims = [
            DimensionScore(name="technical_skills", score=90, weight=0.30),
            DimensionScore(name="experience_match", score=80, weight=0.25),
            DimensionScore(name="behavioral_fit", score=70, weight=0.15),
            DimensionScore(name="career_alignment", score=80, weight=0.30),
        ]
        assert weighted_score(dims) == pytest.approx(81.5)

    def test_weighted_score_empty(self) -> None:
        assert weighted_score([]) == 0.0

    @pytest.mark.parametrize(
        ("score", "expected"),
        [
            (85, "Strong Fit"),
            (75, "Strong Fit"),
            (70, "Good Fit"),
            (60, "Good Fit"),
            (50, "Moderate Fit"),
            (45, "Moderate Fit"),
            (35, "Weak Fit"),
            (30, "Weak Fit"),
            (20, "Poor Fit"),
            (None, "Ineligible"),
        ],
    )
    def test_verdict_thresholds(self, score: float | None, expected: str) -> None:
        assert verdict_for(score) == expected


# ── JobEvaluator ───────────────────────────────────────────────────────────────


def _mock_llm(response: str | Exception) -> MagicMock:
    llm = MagicMock(spec=LLMClientPort)
    if isinstance(response, Exception):
        llm.complete.side_effect = response
    else:
        llm.complete.return_value = response
    return llm


class TestJobEvaluator:
    def test_eligibility_fail_returns_ineligible_without_scoring(self) -> None:
        llm = _mock_llm(SCORING_JSON)
        evaluator = JobEvaluator(llm=llm)
        result = evaluator.evaluate(
            _jd_with("Must be a US citizen."),
            _master(),
            profile=_full_profile(),
            candidate_eligibility=CandidateEligibility(citizenship=["Germany"]),
        )
        assert result.eligibility.eligible is False
        assert result.dimensions == []
        assert result.verdict == "Ineligible"
        assert result.overall_score is None
        llm.complete.assert_not_called()

    def test_scores_dimensions_and_verdict(self) -> None:
        llm = _mock_llm(SCORING_JSON)
        evaluator = JobEvaluator(llm=llm)
        result = evaluator.evaluate(
            _jd_with("We welcome all applicants."),
            _master(),
            profile=_full_profile(),
        )
        assert result.eligibility.eligible is True
        assert len(result.dimensions) == 4
        assert result.overall_score == pytest.approx(81.5)
        assert result.verdict == "Strong Fit"
        assert result.strengths == ["Python", "FastAPI"]
        assert any("Kafka" in g for g in result.gaps)
        assert result.recommendation
        assert result.warnings == []

    def test_missing_behavioral_profile_is_neutral(self) -> None:
        llm = _mock_llm(SCORING_JSON)
        evaluator = JobEvaluator(llm=llm)
        result = evaluator.evaluate(
            _jd_with("We welcome all applicants."),
            _master(),
            profile=CandidateProfile(master=_master(), career_goals=["Lead teams"]),
        )
        behavioral = next(d for d in result.dimensions if d.name == "behavioral_fit")
        assert behavioral.score == 50
        assert behavioral.neutral is True

    def test_missing_career_goals_is_neutral(self) -> None:
        llm = _mock_llm(SCORING_JSON)
        evaluator = JobEvaluator(llm=llm)
        result = evaluator.evaluate(
            _jd_with("We welcome all applicants."),
            _master(),
            profile=CandidateProfile(master=_master(), behavioral_notes=["async-first"]),
        )
        career = next(d for d in result.dimensions if d.name == "career_alignment")
        assert career.score == 50
        assert career.neutral is True

    def test_missing_both_is_neutral(self) -> None:
        llm = _mock_llm(SCORING_JSON)
        evaluator = JobEvaluator(llm=llm)
        result = evaluator.evaluate(
            _jd_with("We welcome all applicants."),
            _master(),
            profile=_empty_profile(),
        )
        by_name = {d.name: d for d in result.dimensions}
        assert by_name["behavioral_fit"].score == 50
        assert by_name["career_alignment"].score == 50

    def test_llm_failure_degrades_all_to_neutral(self) -> None:
        llm = _mock_llm(SelectionError("boom"))
        evaluator = JobEvaluator(llm=llm)
        result = evaluator.evaluate(
            _jd_with("We welcome all applicants."),
            _master(),
            profile=_full_profile(),
        )
        assert len(result.dimensions) == 4
        assert all(d.score == 50 for d in result.dimensions)
        assert result.overall_score == pytest.approx(50.0)
        assert result.verdict == "Moderate Fit"
        assert result.warnings

    def test_llm_invalid_json_degrades(self) -> None:
        llm = _mock_llm("not json at all")
        evaluator = JobEvaluator(llm=llm)
        result = evaluator.evaluate(
            _jd_with("We welcome all applicants."),
            _master(),
            profile=_full_profile(),
        )
        assert all(d.score == 50 for d in result.dimensions)
        assert result.warnings

    def test_no_llm_degrades_to_neutral(self) -> None:
        evaluator = JobEvaluator(llm=None)
        result = evaluator.evaluate(
            _jd_with("We welcome all applicants."),
            _master(),
            profile=_full_profile(),
        )
        assert all(d.score == 50 for d in result.dimensions)
        assert result.recommendation

    def test_location_remote_pass(self) -> None:
        evaluator = JobEvaluator(llm=None)
        result = evaluator.evaluate(
            _jd_with("This is a fully remote position."),
            _master(),
            profile=_empty_profile(),
        )
        assert result.location.passed is True

    def test_location_relocation_dealbreaker_fail(self) -> None:
        evaluator = JobEvaluator(llm=None)
        profile = CandidateProfile(
            master=_master(), deal_breakers=["No relocation outside Berlin area"]
        )
        result = evaluator.evaluate(
            _jd_with("Relocation to London is required."),
            _master(),
            profile=profile,
        )
        assert result.location.passed is False
        assert isinstance(result.location, LocationCheck)
