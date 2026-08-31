"""Tests for ApplicationReviewer + the review draft helpers.

No LLM or Typst required — the LLMClientPort is a MagicMock and the
serialize/apply helpers are pure functions.
"""

from __future__ import annotations

import json
from unittest.mock import MagicMock

from src.application.pipeline import apply_structured_edits, serialize_review_draft
from src.domain.models import (
    EducationItem,
    ExperienceItem,
    ParsedJD,
    PersonalInfo,
    ProjectItem,
    ResolvedContent,
    SkillRequirement,
)
from src.domain.review import (
    ReviewEditReason,
    StructuredEdit,
)
from src.infra.application_reviewer import (
    APPLICATION_REVIEWER_SYSTEM_PROMPT,
    ApplicationReviewer,
    _extract_json_object,
)

FEEDBACK_JSON = """{
  "part_a": [
    {"file": "cv", "old_string": "Built scalable APIs", "new_string": "Architected scalable APIs", "reason": "reframing"},
    {"file": "cover_letter", "old_string": "I am excited", "new_string": "I am genuinely excited", "reason": "style"}
  ],
  "part_b": {
    "missed_keywords": ["Kafka", "Terraform"],
    "company_angles": ["emphasize fintech compliance work"],
    "action_reframing": ["mentored 3 juniors -> led a 3-person mentoring cohort"],
    "tone_style": ["drop cliches; lead bullets with action verbs"]
  },
  "research_notes": "Verified company products on official site; salary not verified.",
  "warnings": ["exp-001 date missing from profile union"]
}"""


def _parsed_jd() -> ParsedJD:
    return ParsedJD(
        title="Senior Data Engineer",
        company="Medica",
        required_skills=[SkillRequirement(name="Python")],
        preferred_skills=[SkillRequirement(name="Kafka", required=False)],
        industry_keywords=["healthcare"],
    )


def _sample_content() -> ResolvedContent:
    return ResolvedContent(
        experiences=[
            ExperienceItem(
                id="exp-001",
                role="Senior Engineer",
                company="Acme Corp",
                date="2020-01 - 2024-03",
                bullets=["Built scalable APIs in Python", "Led team of 5"],
                keywords=["Python", "FastAPI"],
                priority=0.9,
            ),
        ],
        personal=PersonalInfo(name="Jordan Lee", location="Berlin"),
        summary="Engineer with 5+ years building Python services.",
        skills={"Languages": ["Python", "Go"]},
        projects=[
            ProjectItem(name="Observability Platform", date="2023", bullets=["Shipped alerts"])
        ],
        education=[
            EducationItem(
                institution="TU Munich", location="Munich", degree="M.Sc.", date="2017-2019"
            )
        ],
    )


def _profile_sources() -> dict[str, str]:
    return {
        "candidate_profile": "# Candidate Profile\n- Jordan Lee\n",
        "master_profile": "experiences: []\n",
        "project_context": "# CLAUDE.md\nProject rules.\n",
    }


# ── JSON extraction ──────────────────────────────────────────────────────────


class TestExtractJsonObject:
    def test_plain_json(self) -> None:
        data = _extract_json_object('{"a": 1}')
        assert data == {"a": 1}

    def test_code_fence_json(self) -> None:
        text = '```json\n{"a": 1}\n```'
        data = _extract_json_object(text)
        assert data == {"a": 1}

    def test_fenced_with_prose(self) -> None:
        text = 'Here you go:\n```\n{"a": {"b": 2}}\n```\nDone.'
        data = _extract_json_object(text)
        assert data == {"a": {"b": 2}}

    def test_non_json_returns_none(self) -> None:
        assert _extract_json_object("sorry, no review available") is None


# ── Prompt building ──────────────────────────────────────────────────────────


class TestPromptBuilding:
    def test_system_prompt_loaded(self) -> None:
        assert "part_a" in APPLICATION_REVIEWER_SYSTEM_PROMPT
        assert "part_b" in APPLICATION_REVIEWER_SYSTEM_PROMPT

    def test_build_user_message_inlines_everything(self) -> None:
        llm = MagicMock()
        reviewer = ApplicationReviewer(llm=llm)
        user = reviewer._build_user_message(
            cv_draft="Senior Engineer | Acme Corp | 2020-01 - 2024-03",
            cover_letter_draft="I am excited to apply.",
            parsed_jd=_parsed_jd(),
            profile_sources=_profile_sources(),
        )
        assert "JOB DESCRIPTION:" in user
        assert "Senior Data Engineer" in user
        assert "CV DRAFT:" in user
        assert "COVER LETTER DRAFT:" in user
        assert "I am excited" in user
        assert "CANDIDATE_PROFILE:" in user
        assert "MASTER_PROFILE:" in user
        assert "PROJECT_CONTEXT:" in user

    def test_build_user_message_omits_missing_cover_letter(self) -> None:
        llm = MagicMock()
        reviewer = ApplicationReviewer(llm=llm)
        user = reviewer._build_user_message(
            cv_draft="draft", cover_letter_draft=None, parsed_jd=_parsed_jd(), profile_sources={}
        )
        assert "COVER LETTER DRAFT:" not in user


# ── review() ──────────────────────────────────────────────────────────────────


class TestReview:
    def test_returns_parsed_feedback(self) -> None:
        llm = MagicMock()
        llm.complete.return_value = FEEDBACK_JSON
        reviewer = ApplicationReviewer(llm=llm)
        feedback = reviewer.review("cv", "cl", _parsed_jd(), _profile_sources())

        assert feedback.degraded is False
        assert len(feedback.part_a) == 2
        assert feedback.part_a[0].file == "cv"
        assert feedback.part_a[0].reason == ReviewEditReason.REFRAMING
        assert feedback.part_a[1].file == "cover_letter"
        assert feedback.part_a[1].reason == ReviewEditReason.STYLE
        assert feedback.part_b.missed_keywords == ["Kafka", "Terraform"]
        assert feedback.part_b.company_angles == ["emphasize fintech compliance work"]
        assert feedback.part_b.action_reframing
        assert feedback.part_b.tone_style
        assert "official site" in feedback.research_notes
        assert feedback.warnings == ["exp-001 date missing from profile union"]

    def test_code_fence_response_parsed(self) -> None:
        llm = MagicMock()
        llm.complete.return_value = "```json\n" + FEEDBACK_JSON + "\n```"
        reviewer = ApplicationReviewer(llm=llm)
        feedback = reviewer.review("cv", "cl", _parsed_jd(), _profile_sources())
        assert len(feedback.part_a) == 2

    def test_invalid_edits_skipped_with_warning(self) -> None:
        raw = json.dumps(
            {
                "part_a": [
                    {"file": "cv", "old_string": "ok", "new_string": "ok2", "reason": "style"},
                    {"file": "bogus", "old_string": "x", "new_string": "y", "reason": "style"},
                    {"file": "cv", "old_string": "x", "new_string": "y", "reason": "not_a_reason"},
                    {"file": "cv", "old_string": "  ", "new_string": "y", "reason": "style"},
                ],
                "part_b": {},
            }
        )
        llm = MagicMock()
        llm.complete.return_value = raw
        reviewer = ApplicationReviewer(llm=llm)
        feedback = reviewer.review("cv", "cl", _parsed_jd(), _profile_sources())
        assert len(feedback.part_a) == 1
        assert any("Skipped invalid Part A edit" in w for w in feedback.warnings)
        assert len(feedback.warnings) == 3

    def test_degrades_on_llm_failure(self) -> None:
        llm = MagicMock()
        llm.complete.side_effect = RuntimeError("LLM down")
        reviewer = ApplicationReviewer(llm=llm)
        feedback = reviewer.review("cv", "cl", _parsed_jd(), _profile_sources())
        assert feedback.degraded is True
        assert feedback.part_a == []
        assert any("failed" in w for w in feedback.warnings)

    def test_degrades_on_unparseable_response(self) -> None:
        llm = MagicMock()
        llm.complete.return_value = "I reviewed it and it looks great!"
        reviewer = ApplicationReviewer(llm=llm)
        feedback = reviewer.review("cv", "cl", _parsed_jd(), _profile_sources())
        assert feedback.degraded is True
        assert any("no parseable JSON" in w for w in feedback.warnings)

    def test_passes_cover_letter_none_when_absent(self) -> None:
        llm = MagicMock()
        reviewer = ApplicationReviewer(llm=llm)
        reviewer.review("cv", None, _parsed_jd(), _profile_sources())
        user = llm.complete.call_args.kwargs["user"]
        assert "COVER LETTER DRAFT:" not in user


# ── serialize_review_draft ────────────────────────────────────────────────────


class TestSerializeReviewDraft:
    def test_includes_all_sections(self) -> None:
        text = serialize_review_draft(_sample_content())
        assert "Jordan Lee" in text
        assert "Senior Engineer" in text
        assert "Acme Corp" in text
        assert "2020-01 - 2024-03" in text
        assert "Built scalable APIs in Python" in text
        assert "Languages: Python, Go" in text
        assert "Observability Platform" in text
        assert "TU Munich" in text
        assert "Engineer with 5+ years" in text

    def test_empty_content_ok(self) -> None:
        text = serialize_review_draft(ResolvedContent(experiences=[]))
        assert text == ""


# ── apply_structured_edits ────────────────────────────────────────────────────


class TestApplyStructuredEdits:
    def test_applies_cv_bullet_edit(self) -> None:
        content = _sample_content()
        edit = StructuredEdit(
            file="cv",
            old_string="Built scalable APIs in Python",
            new_string="Architected scalable APIs in Python",
            reason=ReviewEditReason.REFRAMING,
        )
        new_content, cl_body, notes, failures = apply_structured_edits(content, None, [edit])
        assert new_content.experiences[0].bullets[0] == "Architected scalable APIs in Python"
        assert cl_body is None
        assert notes[0].startswith("Applied CV edit")
        assert failures == []

    def test_applies_cover_letter_edit(self) -> None:
        content = _sample_content()
        edit = StructuredEdit(
            file="cover_letter",
            old_string="I am excited",
            new_string="I am genuinely excited",
            reason=ReviewEditReason.STYLE,
        )
        new_content, cl_body, notes, failures = apply_structured_edits(
            content, "I am excited to apply.", [edit]
        )
        assert cl_body == "I am genuinely excited to apply."
        assert notes[0].startswith("Applied cover-letter edit")
        assert failures == []

    def test_skips_unmatched_edit(self) -> None:
        content = _sample_content()
        edit = StructuredEdit(
            file="cv",
            old_string="This text does not exist",
            new_string="replacement",
            reason=ReviewEditReason.STYLE,
        )
        new_content, _, notes, failures = apply_structured_edits(content, None, [edit])
        assert new_content == content
        assert any("unmatched" in note for note in notes)
        assert failures == []

    def test_skips_ambiguous_edit(self) -> None:
        content = ResolvedContent(
            experiences=[
                ExperienceItem(
                    id="a",
                    role="Engineer",
                    company="Acme",
                    date="2022",
                    bullets=["Built scalable APIs in Python"],
                    priority=0.9,
                ),
                ExperienceItem(
                    id="b",
                    role="Engineer",
                    company="Beta",
                    date="2021",
                    bullets=["Built scalable APIs in Python too"],
                    priority=0.8,
                ),
            ]
        )
        edit = StructuredEdit(
            file="cv",
            old_string="Built scalable APIs in Python",
            new_string="Shipped scalable APIs in Python",
            reason=ReviewEditReason.REFRAMING,
        )
        new_content, _, notes, failures = apply_structured_edits(content, None, [edit])
        assert new_content == content
        assert any("ambiguous" in note for note in notes)
        assert failures == []

    def test_skips_cover_letter_edit_when_no_draft(self) -> None:
        edit = StructuredEdit(
            file="cover_letter",
            old_string="I am excited",
            new_string="I am happy",
            reason=ReviewEditReason.STYLE,
        )
        _, cl_body, notes, failures = apply_structured_edits(_sample_content(), None, [edit])
        assert cl_body is None
        assert any("no cover letter draft" in note for note in notes)
        assert failures == []

    def test_skips_duplicate_occurrence_in_same_field(self) -> None:
        content = ResolvedContent(
            experiences=[
                ExperienceItem(
                    id="a",
                    role="Engineer",
                    company="Acme",
                    date="2022",
                    bullets=["Python", "Python again"],
                    priority=0.9,
                ),
            ]
        )
        edit = StructuredEdit(
            file="cv",
            old_string="Python",
            new_string="Python3",
            reason=ReviewEditReason.KEYWORD_MATCH,
        )
        new_content, _, notes, failures = apply_structured_edits(content, None, [edit])
        assert new_content == content
        assert any("ambiguous" in note for note in notes)
        assert failures == []
