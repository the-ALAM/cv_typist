"""Tests for the deterministic writing-style verifier (no LLM).

Covers rule parsing from the skill file, each style check, graceful
degradation when the behavioral profile is absent, and integration with
:func:`verify_pdf_output` via ``VerificationResult.style_checks``.
"""

from __future__ import annotations

from pathlib import Path

from src.domain.verification import CheckStatus, VerificationCheck
from src.infra.style_verifier import (
    _check_em_dash,
    load_rule_lists,
    verify_style,
)

STYLE_SKILL = """\
# Skill: Writing Style Guardrails

## Cliche Deny-List

- passionate about
- leverage
- hit the ground running

## Company Reference Markers

- your company
- the company

## Superlative Claim Phrases

- industry-leading
- market leader
"""

PROFILE = """\
# Behavioral Profile

## Personality

- analytical, low-ego, impact-driven
"""


def _write(tmp_path: Path, name: str, content: str) -> Path:
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


def _verify(text: str, tmp_path: Path) -> list[VerificationCheck]:
    skill = _write(tmp_path, "03-writing-style.md", STYLE_SKILL)
    return verify_style(text, skill_path=skill, profile_path=tmp_path / "02-behavioral-profile.md")


# ── rule parsing ──────────────────────────────────────────────────────────────


class TestRuleParsing:
    def test_parses_deny_list_and_markers(self, tmp_path) -> None:
        skill = _write(tmp_path, "03-writing-style.md", STYLE_SKILL)
        deny, refs, claims = load_rule_lists(skill)
        assert deny == ["passionate about", "leverage", "hit the ground running"]
        assert refs == ["your company", "the company"]
        assert claims == ["industry-leading", "market leader"]

    def test_missing_skill_file_returns_empty(self, tmp_path) -> None:
        deny, refs, claims = load_rule_lists(tmp_path / "missing.md")
        assert (deny, refs, claims) == ([], [], [])


# ── em-dash check ─────────────────────────────────────────────────────────────


class TestEmDash:
    def test_em_dash_fails(self) -> None:
        check = _check_em_dash("Driven by outcomes — not hours.")
        assert check.status == CheckStatus.FAILED
        assert "em-dash" in check.details

    def test_en_dash_between_words_fails(self) -> None:
        check = _check_em_dash("Built an end–to–end pipeline.")
        assert check.status == CheckStatus.FAILED
        assert "en-dash in word range" in check.details

    def test_en_dash_in_date_range_passes(self) -> None:
        check = _check_em_dash("Senior Engineer, Acme (2022-01 – 2024-03).")
        assert check.status == CheckStatus.PASSED

    def test_clean_text_passes(self) -> None:
        check = _check_em_dash("Built scalable APIs in Python.")
        assert check.status == CheckStatus.PASSED


# ── cliche check ──────────────────────────────────────────────────────────────


class TestCliche:
    def test_deny_list_phrase_fails(self, tmp_path) -> None:
        checks = _verify("I am passionate about backend systems.", tmp_path)
        cliche = next(c for c in checks if c.name == "style_cliche")
        assert cliche.status == CheckStatus.FAILED
        assert "passionate about" in cliche.details

    def test_no_deny_list_phrase_passes(self, tmp_path) -> None:
        checks = _verify("I design event-driven systems with Kafka.", tmp_path)
        cliche = next(c for c in checks if c.name == "style_cliche")
        assert cliche.status == CheckStatus.PASSED

    def test_skipped_without_deny_list(self, tmp_path) -> None:
        skill = _write(
            tmp_path, "03-writing-style.md", "# Skill: Style\n\n## Purpose\nNo rules here.\n"
        )
        checks = verify_style(
            "Clean text.", skill_path=skill, profile_path=tmp_path / "02-behavioral-profile.md"
        )
        cliche = next(c for c in checks if c.name == "style_cliche")
        assert cliche.status == CheckStatus.SKIPPED


# ── company claims ────────────────────────────────────────────────────────────


class TestCompanyClaims:
    def test_claim_without_citation_fails(self, tmp_path) -> None:
        checks = _verify("I admire that your company is the industry-leading platform.", tmp_path)
        claim = next(c for c in checks if c.name == "style_company_claims")
        assert claim.status == CheckStatus.FAILED
        assert "source" in claim.details

    def test_claim_with_citation_passes(self, tmp_path) -> None:
        checks = _verify(
            "Your company is a market leader [source: public earnings report].", tmp_path
        )
        claim = next(c for c in checks if c.name == "style_company_claims")
        assert claim.status == CheckStatus.PASSED

    def test_reference_without_superlative_passes(self, tmp_path) -> None:
        checks = _verify("I am excited to join the company because of its mission.", tmp_path)
        claim = next(c for c in checks if c.name == "style_company_claims")
        assert claim.status == CheckStatus.PASSED


# ── tone / behavioral profile ─────────────────────────────────────────────────


class TestTone:
    def test_skipped_when_profile_absent(self, tmp_path) -> None:
        skill = _write(tmp_path, "03-writing-style.md", STYLE_SKILL)
        checks = verify_style(
            "Clean text.",
            skill_path=skill,
            profile_path=tmp_path / "02-behavioral-profile.md",
        )
        tone = next(c for c in checks if c.name == "style_tone")
        assert tone.status == CheckStatus.SKIPPED
        assert "Phase 9" in tone.details

    def test_failed_when_combative_word_present(self, tmp_path) -> None:
        skill = _write(tmp_path, "03-writing-style.md", STYLE_SKILL)
        _write(tmp_path, "02-behavioral-profile.md", PROFILE)
        checks = verify_style(
            "I aggressively pushed back on the roadmap.",
            skill_path=skill,
            profile_path=tmp_path / "02-behavioral-profile.md",
        )
        tone = next(c for c in checks if c.name == "style_tone")
        assert tone.status == CheckStatus.FAILED

    def test_passes_when_profile_present_and_clean(self, tmp_path) -> None:
        skill = _write(tmp_path, "03-writing-style.md", STYLE_SKILL)
        _write(tmp_path, "02-behavioral-profile.md", PROFILE)
        checks = verify_style(
            "I drive measurable outcomes.",
            skill_path=skill,
            profile_path=tmp_path / "02-behavioral-profile.md",
        )
        tone = next(c for c in checks if c.name == "style_tone")
        assert tone.status == CheckStatus.PASSED


# ── cover letter structure ────────────────────────────────────────────────────


class TestCoverLetterStructure:
    GOOD_LETTER = (
        "I am excited to apply for the Senior Platform Engineer role at Acme.\n\n"
        "I built event-driven services in Python and Kafka at scale.\n\n"
        "I am drawn to Acme because its mission matches my values.\n\n"
        "I would welcome the opportunity to discuss how I can contribute."
    )

    def test_complete_structure_passes(self, tmp_path) -> None:
        checks = _verify(self.GOOD_LETTER, tmp_path)
        structure = next(c for c in checks if c.name == "style_cover_letter_structure")
        assert structure.status == CheckStatus.PASSED

    def test_missing_closing_fails(self, tmp_path) -> None:
        letter = self.GOOD_LETTER.rsplit("\n\n", 1)[0]
        checks = _verify(letter, tmp_path)
        structure = next(c for c in checks if c.name == "style_cover_letter_structure")
        assert structure.status == CheckStatus.FAILED
        assert "closing" in structure.details

    def test_skipped_for_non_letter(self, tmp_path) -> None:
        checks = _verify("Built APIs in Python. Led a team. Reduced latency.", tmp_path)
        structure = next(c for c in checks if c.name == "style_cover_letter_structure")
        assert structure.status == CheckStatus.SKIPPED

    def test_single_newline_pdf_extraction_with_salutation_passes(self, tmp_path) -> None:
        # pypdf fallback extraction collapses blank lines to single newlines.
        extracted = (
            "Dear Hiring Team,\n"
            "I am excited to apply for the Data Engineer role at Medica, where I can build\n"
            "scalable data pipelines.\n"
            "I bring production experience with SQL and cloud infrastructure.\n"
            "Medica's focus on data-driven decisions matches my interest in building\n"
            "reliable data foundations.\n"
            "I would welcome the chance to discuss how I can contribute to your data team.\n"
            "Best regards,\n"
            "Jordan Lee"
        )
        checks = _verify(extracted, tmp_path)
        structure = next(c for c in checks if c.name == "style_cover_letter_structure")
        assert structure.status == CheckStatus.PASSED, structure.details


# ── bullet style ──────────────────────────────────────────────────────────────


class TestBulletStyle:
    def test_action_verb_bullets_pass(self, tmp_path) -> None:
        text = "- Built a FastAPI service handling 50k req/day\n- Led migration to Kafka"
        checks = _verify(text, tmp_path)
        bullets = next(c for c in checks if c.name == "style_bullets")
        assert bullets.status == CheckStatus.PASSED

    def test_weak_bullet_fails(self, tmp_path) -> None:
        text = "- Responsible for some APIs\n- Built a FastAPI service"
        checks = _verify(text, tmp_path)
        bullets = next(c for c in checks if c.name == "style_bullets")
        assert bullets.status == CheckStatus.FAILED
        assert "Responsible" in bullets.details

    def test_specifics_alone_qualify(self, tmp_path) -> None:
        text = "- Cut p95 latency by 40%"
        checks = _verify(text, tmp_path)
        bullets = next(c for c in checks if c.name == "style_bullets")
        assert bullets.status == CheckStatus.PASSED

    def test_skipped_without_bullets(self, tmp_path) -> None:
        checks = _verify("Just a sentence without bullets.", tmp_path)
        bullets = next(c for c in checks if c.name == "style_bullets")
        assert bullets.status == CheckStatus.SKIPPED


# ── top-level behaviour ───────────────────────────────────────────────────────


class TestVerifyStyle:
    def test_empty_text_returns_single_skipped(self, tmp_path) -> None:
        checks = _verify("   ", tmp_path)
        assert len(checks) == 1
        assert checks[0].name == "style"
        assert checks[0].status == CheckStatus.SKIPPED

    def test_returns_all_rule_checks(self, tmp_path) -> None:
        checks = _verify("Built scalable APIs.", tmp_path)
        names = {c.name for c in checks}
        assert names == {
            "style_em_dash",
            "style_cliche",
            "style_company_claims",
            "style_bullets",
            "style_cover_letter_structure",
            "style_tone",
        }

    def test_default_paths_point_at_repo_skills(self, tmp_path) -> None:
        checks = verify_style("Built scalable APIs in Python.")
        assert any(c.name == "style_cliche" for c in checks)


# ── integration with the PDF verifier ─────────────────────────────────────────


class TestPdfVerifierIntegration:
    def test_verify_pdf_output_populates_style_checks(self) -> None:
        from src.infra.verifier import verify_pdf_output
        from tests.infra.test_verifier import build_pdf

        result = verify_pdf_output(build_pdf(["Built scalable APIs in Python"]), expected_pages=1)
        assert isinstance(result.style_checks, list)
        assert result.style_checks
        assert all(isinstance(c, VerificationCheck) for c in result.style_checks)
        assert result.style_passed is True
        # style checks are advisory: they do not fail the ATS gate
        assert result.passed is True


class TestReferenceCvStyleFalsePositives:
    def test_resume_with_first_person_summary_is_not_cover_letter(self, tmp_path) -> None:
        resume = (
            "Mohammad Alam\n"
            "Summary\n"
            "I build ETL/ELT pipelines and data platforms.\n"
            "Work Experience\n"
            "• Spearheaded the design of a data warehouse\n"
            "• Enabled data-driven decision making\n"
            "• Ensured data quality through contracts\n"
        )
        checks = _verify(resume, tmp_path)
        structure = next(c for c in checks if c.name == "style_cover_letter_structure")
        bullets = next(c for c in checks if c.name == "style_bullets")
        assert structure.status == CheckStatus.SKIPPED
        assert bullets.status == CheckStatus.PASSED

    def test_spearheaded_enabled_ensured_are_action_verbs(self, tmp_path) -> None:
        text = (
            "• Spearheaded the design of a data warehouse\n"
            "• Enabled data-driven decision making\n"
            "• Ensured data quality through contracts\n"
        )
        checks = _verify(text, tmp_path)
        bullets = next(c for c in checks if c.name == "style_bullets")
        assert bullets.status == CheckStatus.PASSED


class TestLeadingAdverbBullets:
    def test_leading_ly_adverb_before_action_verb_passes(self, tmp_path) -> None:
        text = (
            "• Significantly improved client onboarding\n"
            "• Seamlessly integrated probabilistic record linkage\n"
            "• Rapidly drove minimal viable solutions\n"
        )
        checks = _verify(text, tmp_path)
        bullets = next(c for c in checks if c.name == "style_bullets")
        assert bullets.status == CheckStatus.PASSED
