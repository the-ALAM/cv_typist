"""CVT-20 Phase B — ConsolidatedDrafter validation tests (mocked LLM)."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest

from src.domain.exceptions import SelectionError
from src.domain.models import (
    ExperienceItem,
    MasterExperience,
    PersonalInfo,
    TailoredConfig,
)
from src.infra.consolidated_drafter import ConsolidatedDrafter


def _master() -> MasterExperience:
    e1 = ExperienceItem(
        id="exp-1", role="Backend Engineer", company="Acme",
        date="2021-01 - 2023-06", bullets=["Built Python services"], priority=0.9,
    )
    e2 = ExperienceItem(
        id="exp-2", role="Data Engineer", company="Beta",
        date="2020-01 - 2021-01", bullets=["Built data pipelines in Spark"], priority=0.6,
    )
    return MasterExperience(
        experiences=[e1, e2],
        personal=PersonalInfo(name="Synthetic", email="s@example.com"),
    )


def _llm(payload: object) -> MagicMock:
    llm = MagicMock()
    llm.complete.return_value = json.dumps(payload)
    return llm


def _valid_payload() -> dict:
    return {
        "selected_experience_ids": ["exp-2", "exp-1"],
        "rephrased_bullets": {"exp-1": ["Built scalable Python services"]},
        "summary": "Backend engineer with 2.5 years building Python services.",
        "cover_letter": {
            "opening": "I am applying for the Senior Python Engineer role.",
            "body_paragraphs": [
                "At Acme I built Python services handling production traffic. "
                "I will bring the same reliability focus to your team.",
                "My data engineering background at Beta means I can own pipelines "
                "end to end and partner well with data teams.",
                "I am looking forward to solving scaling challenges with you.",
            ],
            "motivation": "The role's platform focus matches how I like to work.",
            "closing": "Thank you for considering my application.",
        },
    }


class TestConsolidatedDraft:
    def test_valid_draft_orders_and_rephrases(self) -> None:
        drafter = ConsolidatedDrafter(llm=_llm(_valid_payload()))
        draft = drafter.draft(
            _master(), None, "JD text", TailoredConfig(allow_rephrasing=True)
        )
        assert [e.id for e in draft.resolved.experiences] == ["exp-2", "exp-1"]
        assert draft.resolved.experiences[1].bullets == ["Built scalable Python services"]
        assert draft.resolved.experiences[0].bullets == ["Built data pipelines in Spark"]
        assert not draft.warnings

    def test_summary_attached_when_requested(self) -> None:
        drafter = ConsolidatedDrafter(llm=_llm(_valid_payload()))
        draft = drafter.draft(_master(), None, "JD", TailoredConfig(generate_summary=True))
        assert draft.resolved.summary is not None
        assert "Python services" in draft.resolved.summary

    def test_summary_missing_warns_not_fails(self) -> None:
        payload = _valid_payload()
        payload.pop("summary")
        drafter = ConsolidatedDrafter(llm=_llm(payload))
        draft = drafter.draft(_master(), None, "JD", TailoredConfig(generate_summary=True))
        assert draft.resolved.summary is None
        assert any("summary" in w.lower() for w in draft.warnings)

    def test_cover_letter_built_when_requested(self) -> None:
        drafter = ConsolidatedDrafter(llm=_llm(_valid_payload()))
        draft = drafter.draft(
            _master(), None, "JD", TailoredConfig(generate_cover_letter=True)
        )
        assert draft.cover_letter is not None
        assert draft.cover_letter.salutation
        assert draft.cover_letter.sign_off
        assert "Senior Python Engineer" in draft.cover_letter.body

    def test_cover_letter_too_short_dropped_with_warning(self) -> None:
        payload = _valid_payload()
        payload["cover_letter"] = {
            "opening": "Hi.",
            "body_paragraphs": ["Too short."],
            "motivation": "",
            "closing": "Bye.",
        }
        drafter = ConsolidatedDrafter(llm=_llm(payload))
        draft = drafter.draft(
            _master(), None, "JD", TailoredConfig(generate_cover_letter=True)
        )
        assert draft.cover_letter is None
        assert any("cover letter" in w.lower() for w in draft.warnings)

    def test_cover_letter_em_dash_dropped_with_warning(self) -> None:
        payload = _valid_payload()
        payload["cover_letter"]["body_paragraphs"][0] += " — with extra flair"
        drafter = ConsolidatedDrafter(llm=_llm(payload))
        draft = drafter.draft(
            _master(), None, "JD", TailoredConfig(generate_cover_letter=True)
        )
        assert draft.cover_letter is None
        assert any("cover letter" in w.lower() for w in draft.warnings)

    def test_unknown_ids_dropped_with_warning(self) -> None:
        payload = _valid_payload()
        payload["selected_experience_ids"] = ["exp-1", "bogus", "exp-9"]
        drafter = ConsolidatedDrafter(llm=_llm(payload))
        draft = drafter.draft(_master(), None, "JD", TailoredConfig())
        assert [e.id for e in draft.resolved.experiences] == ["exp-1"]
        assert len([w for w in draft.warnings if "unknown experience id" in w]) == 2

    def test_all_unknown_ids_raises(self) -> None:
        payload = _valid_payload()
        payload["selected_experience_ids"] = ["nope-1", "nope-2"]
        drafter = ConsolidatedDrafter(llm=_llm(payload))
        with pytest.raises(SelectionError, match="no known experiences"):
            drafter.draft(_master(), None, "JD", TailoredConfig())

    def test_missing_selection_raises(self) -> None:
        payload = {"summary": "irrelevant"}
        drafter = ConsolidatedDrafter(llm=_llm(payload))
        with pytest.raises(SelectionError, match="no selected_experience_ids"):
            drafter.draft(_master(), None, "JD", TailoredConfig())

    def test_unparseable_json_retries_once_then_raises(self) -> None:
        llm = MagicMock()
        llm.complete.side_effect = ["not json at all", "still not json"]
        drafter = ConsolidatedDrafter(llm=llm)
        with pytest.raises(SelectionError, match="after retry"):
            drafter.draft(_master(), None, "JD", TailoredConfig())
        assert llm.complete.call_count == 2

    def test_unparseable_then_parseable_succeeds_on_retry(self) -> None:
        llm = MagicMock()
        llm.complete.side_effect = ["garbage", json.dumps(_valid_payload())]
        drafter = ConsolidatedDrafter(llm=llm)
        draft = drafter.draft(_master(), None, "JD", TailoredConfig())
        assert [e.id for e in draft.resolved.experiences] == ["exp-2", "exp-1"]
        assert llm.complete.call_count == 2

    def test_non_dict_json_raises(self) -> None:
        drafter = ConsolidatedDrafter(llm=_llm(["a", "list"]))
        with pytest.raises(SelectionError):
            drafter.draft(_master(), None, "JD", TailoredConfig())

    def test_rephrase_count_mismatch_keeps_original(self) -> None:
        payload = _valid_payload()
        # exp-1 has 1 bullet; returning 2 is a count mismatch.
        payload["rephrased_bullets"] = {
            "exp-1": ["first bullet", "second bullet"]
        }
        drafter = ConsolidatedDrafter(llm=_llm(payload))
        draft = drafter.draft(
            _master(), None, "JD", TailoredConfig(allow_rephrasing=True)
        )
        # Original bullet kept (exp-1 is index 1: order is exp-2, exp-1)
        assert draft.resolved.experiences[1].bullets == ["Built Python services"]
        assert any("count mismatch" in w for w in draft.warnings)

    def test_rephrase_ungrounded_metric_keeps_original(self) -> None:
        payload = _valid_payload()
        # Invent a metric not present in the original bullet.
        payload["rephrased_bullets"] = {
            "exp-1": ["Built Python services achieving 99.99% uptime"]
        }
        drafter = ConsolidatedDrafter(llm=_llm(payload))
        draft = drafter.draft(
            _master(), None, "JD", TailoredConfig(allow_rephrasing=True)
        )
        assert draft.resolved.experiences[1].bullets == ["Built Python services"]
        assert any("grounding" in w.lower() for w in draft.warnings)

    def test_rephrase_ignored_when_not_allowed(self) -> None:
        # allow_rephrasing=False → rephrased_bullets ignored entirely
        drafter = ConsolidatedDrafter(llm=_llm(_valid_payload()))
        draft = drafter.draft(_master(), None, "JD", TailoredConfig(allow_rephrasing=False))
        assert draft.resolved.experiences[1].bullets == ["Built Python services"]

    def test_experience_fact_line_included_in_request(self) -> None:
        from datetime import date

        from src.application.candidate_facts import derive_experience_fact

        llm = _llm(_valid_payload())
        drafter = ConsolidatedDrafter(llm=llm)
        fact = derive_experience_fact(_master(), date(2025, 1, 1))
        drafter.draft(_master(), None, "JD", TailoredConfig(), experience_fact=fact)
        request = llm.complete.call_args.kwargs["user"]
        assert "Total professional experience" in request
