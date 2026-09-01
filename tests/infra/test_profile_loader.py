"""Tests for the profile_loader's deprecated Markdown compatibility bridge."""

from __future__ import annotations

import pytest

from src.domain.exceptions import ConfigError
from src.domain.models import EducationItem
from src.infra import profile_loader as pl
from src.infra.loader import load_master, save_master
from src.infra.profile_editor import ProfileEditor

SAMPLE_PROFILE = """---
framework_version: 1.0.0
updated: 2026-08-02
---

# Test Profile

## Identity
- **Name:** Jane Doe [source: user_confirmed]
- **Email:** jane@example.com [source: user_confirmed]
- **Languages:** English (native) [source: user_confirmed]

## Education
### edu-001 — M.Sc. CS @ Test University
- **Institution:** Test University
- **Location:** Berlin
- **Degree:** M.Sc. CS
- **Date:** 2017 – 2019 [source: document_ingest]

## Experience
### exp-001 — Engineer @ Acme
- **Company:** Acme
- **Role:** Engineer
- **Date:** 2020-01 – 2022-01
- **Priority:** 0.9
- **Keywords:** Python, FastAPI
- **Bullets:**
  - Built APIs
  - Shipped services
  [source: document_ingest]

## Skills
### Languages
- Python [source: document_ingest]
- Go

## Projects
### proj-001 — Dashboard
- **Date:** 2023-01 – 2023-06
- **Tech:** React
- **URL:** https://example.com
- **Bullets:**
  - Built a dashboard
  [source: imported]

## Certifications
- **AWS Associate** — AWS, 2023 [source: user_confirmed]

## Publications
- **Paper A** — Lee, 2021 [source: document_ingest]

## Awards
- **Best Intern** — Acme, 2022 [source: imported]

## Behavioral Profile
Reference: @skills/10-behavioral-profile.md
- impact-driven [source: user_confirmed]

## Career Goals
- Lead a platform team [source: user_confirmed]

## Target Sectors
- Fintech

## Deal-Breakers
- No relocation [source: user_confirmed]

## Configuration
max_pages: 2
alpha: 0.6
"""


class TestParseProfile:
    def test_parses_master_sections(self) -> None:
        profile = pl.parse_profile_text(SAMPLE_PROFILE)
        master = profile.master
        assert master.personal.name == "Jane Doe"
        assert master.personal.email == "jane@example.com"
        assert master.personal.location is None
        assert len(master.experiences) == 1
        exp = master.experiences[0]
        assert exp.id == "exp-001"
        assert exp.role == "Engineer"
        assert exp.company == "Acme"
        assert exp.date == "2020-01 – 2022-01"
        assert exp.priority == 0.9
        assert exp.keywords == ["Python", "FastAPI"]
        assert exp.bullets == ["Built APIs", "Shipped services"]
        assert len(master.education) == 1
        assert master.education[0].institution == "Test University"
        assert len(master.projects) == 1
        assert master.projects[0].name == "Dashboard"
        assert master.projects[0].tech_used == "React"
        assert master.skills == {"Languages": ["Python", "Go"]}

    def test_parses_extended_sections(self) -> None:
        profile = pl.parse_profile_text(SAMPLE_PROFILE)
        assert len(profile.certifications) == 1
        assert profile.certifications[0].title == "AWS Associate"
        assert len(profile.publications) == 1
        assert len(profile.awards) == 1
        assert profile.behavioral_profile_ref == "@skills/10-behavioral-profile.md"
        assert profile.behavioral_notes == ["impact-driven"]
        assert profile.career_goals == ["Lead a platform team"]
        assert profile.target_sectors == ["Fintech"]
        assert profile.deal_breakers == ["No relocation"]
        assert profile.framework_version == "1.0.0"
        assert profile.updated == "2026-08-02"

    def test_parses_config_section(self) -> None:
        profile = pl.parse_profile_text(SAMPLE_PROFILE)
        assert profile.config is not None
        assert profile.config.max_pages == 2
        assert profile.config.alpha == 0.6

    def test_identity_extra_fields_kept(self) -> None:
        profile = pl.parse_profile_text(SAMPLE_PROFILE)
        assert profile.identity_extra["languages"] == "English (native)"

    def test_missing_optional_sections(self) -> None:
        text = "## Identity\n- **Name:** Solo\n"
        profile = pl.parse_profile_text(text)
        assert profile.master.personal.name == "Solo"
        assert profile.master.experiences == []
        assert profile.master.skills is None
        assert profile.config is None

    def test_invalid_source_tag_raises(self) -> None:
        text = SAMPLE_PROFILE.replace("[source: user_confirmed]", "[source: invalid_tag]")
        with pytest.raises(ConfigError, match="Invalid source tag"):
            pl.parse_profile_text(text)

    def test_invalid_priority_raises(self) -> None:
        text = SAMPLE_PROFILE.replace("- **Priority:** 0.9", "- **Priority:** 5")
        with pytest.raises(ConfigError, match="priority"):
            pl.parse_profile_text(text)

    def test_invalid_config_section_raises(self) -> None:
        text = SAMPLE_PROFILE.replace("max_pages: 2", "max_pages: 99")
        with pytest.raises(ConfigError):
            pl.parse_profile_text(text)


class TestSourceTags:
    def test_tags_recorded_per_fact(self) -> None:
        profile = pl.parse_profile_text(SAMPLE_PROFILE)
        assert profile.source_for("identity:name") == "user_confirmed"
        assert profile.source_for("experience:exp-001:role") == "document_ingest"
        assert profile.source_for("experience:exp-001:keywords") == "document_ingest"
        assert profile.source_for("experience:exp-001:bullet:0") == "document_ingest"
        assert profile.source_for("skills:Languages:Python") == "document_ingest"
        assert profile.source_for("skills:Languages:Go") == "imported"
        assert profile.source_for("career_goals:0") == "user_confirmed"
        assert profile.source_for("target_sectors:0") == "imported"

    def test_untagged_facts_default_to_imported(self) -> None:
        text = SAMPLE_PROFILE.replace(" [source: user_confirmed]", "")
        profile = pl.parse_profile_text(text)
        assert profile.source_for("identity:name") == "imported"


class TestRoundTrip:
    def test_serialize_reparse_equality(self) -> None:
        p1 = pl.parse_profile_text(SAMPLE_PROFILE)
        text = pl.serialize_profile(p1)
        p2 = pl.parse_profile_text(text)
        assert p1.master == p2.master
        assert p1.certifications == p2.certifications
        assert p1.publications == p2.publications
        assert p1.awards == p2.awards
        assert p1.career_goals == p2.career_goals
        assert p1.target_sectors == p2.target_sectors
        assert p1.deal_breakers == p2.deal_breakers
        assert p1.config == p2.config
        assert p1.identity_extra == p2.identity_extra
        assert {f.path: (f.value, f.source) for f in p1.facts} == {
            f.path: (f.value, f.source) for f in p2.facts
        }

    def test_save_and_load_file(self, tmp_path) -> None:
        p1 = pl.parse_profile_text(SAMPLE_PROFILE)
        path = tmp_path / "profile.md"
        pl.save_profile(p1, path)
        p2 = pl.load_profile(path)
        assert p2.master == p1.master


class TestValidateProfile:
    def test_clean_profile_has_no_warnings(self) -> None:
        assert pl.validate_profile(pl.parse_profile_text(SAMPLE_PROFILE)) == []

    def test_empty_bullets_warn(self) -> None:
        profile = pl.parse_profile_text(SAMPLE_PROFILE)
        profile.master.experiences[0].bullets = []
        warnings = pl.validate_profile(profile)
        assert any("no bullets" in w for w in warnings)

    def test_duplicate_education_key_warns(self) -> None:
        profile = pl.parse_profile_text(SAMPLE_PROFILE)
        profile.master.education = [
            EducationItem(institution="X", location="A", degree="D", date="2020"),
            EducationItem(institution="X", location="B", degree="D", date="2021"),
        ]
        warnings = pl.validate_profile(profile)
        assert any("Duplicate education" in w for w in warnings)


class TestLoaderDelegation:
    def test_load_master_from_markdown(self, tmp_path) -> None:
        path = tmp_path / "profile.md"
        pl.save_profile(pl.parse_profile_text(SAMPLE_PROFILE), path)
        with pytest.warns(DeprecationWarning, match="deprecated"):
            master = load_master(path)
        assert master.personal.name == "Jane Doe"
        assert len(master.experiences) == 1

    def test_load_master_from_yaml_legacy(self, tmp_path) -> None:
        path = tmp_path / "master.yaml"
        path.write_text("experiences: []\npersonal:\n  name: Legacy\n", encoding="utf-8")
        master = load_master(path)
        assert master.personal.name == "Legacy"
        assert master.experiences == []

    def test_save_master_refuses_markdown(self, tmp_path) -> None:
        path = tmp_path / "profile.md"
        pl.save_profile(pl.parse_profile_text(SAMPLE_PROFILE), path)
        with pytest.warns(DeprecationWarning, match="deprecated"):
            master = load_master(path)
        with pytest.raises(ConfigError, match="profile-edit"):
            save_master(master, path)

    def test_profile_to_master(self) -> None:
        profile = pl.parse_profile_text(SAMPLE_PROFILE)
        assert pl.profile_to_master(profile) is profile.master


class TestProfileEditor:
    def _editor(self, tmp_path) -> tuple[ProfileEditor, object]:
        path = tmp_path / "profile.md"
        pl.save_profile(pl.parse_profile_text(SAMPLE_PROFILE), path)
        with pytest.warns(DeprecationWarning, match="deprecated"):
            editor = ProfileEditor(path)
        return editor, path

    def test_set_identity_persists(self, tmp_path) -> None:
        editor, path = self._editor(tmp_path)
        editor.set("identity.email", "new@x.com")
        editor.save()
        reloaded = pl.load_profile(path)
        assert reloaded.master.personal.email == "new@x.com"
        assert reloaded.source_for("identity:email") == "user_confirmed"

    def test_set_experience_field(self, tmp_path) -> None:
        editor, _ = self._editor(tmp_path)
        editor.set("experience.exp-001.role", "Staff Engineer")
        assert editor.profile.master.experiences[0].role == "Staff Engineer"
        assert editor.profile.source_for("experience:exp-001:role") == "user_confirmed"

    def test_set_skills_replaces_list(self, tmp_path) -> None:
        editor, _ = self._editor(tmp_path)
        editor.set("skills.Languages", "Python, Rust, Go")
        assert editor.profile.master.skills["Languages"] == ["Python", "Rust", "Go"]

    def test_add_remove_skill(self, tmp_path) -> None:
        editor, path = self._editor(tmp_path)
        editor.add_skill("Rust", "Languages")
        editor.save()
        reloaded = pl.load_profile(path)
        assert "Rust" in reloaded.master.skills["Languages"]
        editor.remove_skill("Rust", "Languages")
        assert "Rust" not in editor.profile.master.skills["Languages"]

    def test_add_remove_experience(self, tmp_path) -> None:
        editor, _ = self._editor(tmp_path)
        editor.add_experience("FizzBuzz Co", "Lead Dev")
        ids = [e.id for e in editor.profile.master.experiences]
        assert "fizzbuzz_co" in ids
        editor.remove_experience("fizzbuzz_co")
        assert "fizzbuzz_co" not in [e.id for e in editor.profile.master.experiences]

    def test_editor_roundtrip_stays_valid(self, tmp_path) -> None:
        editor, path = self._editor(tmp_path)
        editor.set("identity.email", "new@x.com")
        editor.add_skill("Rust", "Languages")
        editor.set("career_goals", "Lead platform; Mentor juniors")
        editor.save()
        p2 = pl.load_profile(path)
        assert p2.master.personal.email == "new@x.com"
        assert "Rust" in p2.master.skills["Languages"]
        assert p2.career_goals == ["Lead platform", "Mentor juniors"]
        assert pl.validate_profile(p2) == []

    def test_unknown_path_raises(self, tmp_path) -> None:
        editor, _ = self._editor(tmp_path)
        with pytest.raises(ValueError, match="Unknown path"):
            editor.set("nonsense.field", "x")
