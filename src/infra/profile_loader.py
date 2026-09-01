"""Profile loader — parses `skills/01-candidate-profile.md` into domain models.

Legacy compatibility: this module can still parse the old markdown profile format.
However, **`data/master.yaml` is the sole editable, canonical candidate-facts
source.** The markdown profile is now a generated read-only view (produced by
`profile-view`), not an editable input.

New code should use `master_yaml.load_master_envelope()` to load candidate facts
from `data/master.yaml`. This markdown parser exists only for backward
compatibility during migration and is deprecated.

Markdown structure (see `skills/01-candidate-profile.md`):
    - YAML frontmatter: `framework_version`, `updated`
    - `##` sections: Identity, Education, Experience, Skills, Projects,
      Certifications, Publications, Awards, Behavioral Profile, Career Goals,
      Target Sectors, Deal-Breakers, Configuration (optional)
    - Facts carry `[source: user_confirmed]` / `[source: document_ingest]` /
      `[source: imported]`. Facts without a tag default to `imported`.

Dependency rule: domain/ + pyyaml + stdlib.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date as _date
from pathlib import Path

import yaml

from ..domain.exceptions import ConfigError
from ..domain.models import (
    EducationItem,
    ExperienceItem,
    MasterExperience,
    PersonalInfo,
    ProjectItem,
    TailoredConfig,
)

# ── Source tags ────────────────────────────────────────────────────────────────

ALLOWED_SOURCES = frozenset({"user_confirmed", "document_ingest", "imported"})
DEFAULT_SOURCE = "imported"

_INLINE_SOURCE_RE = re.compile(r"\[source:\s*([a-z_]+)\]\s*$", re.IGNORECASE)
_STANDALONE_SOURCE_RE = re.compile(r"^\s*\[source:\s*([a-z_]+)\]\s*$", re.IGNORECASE)
_FIELD_RE = re.compile(r"^- \*\*([^*]+?):\*\*(.*)$")
_LIST_ITEM_RE = re.compile(r"^[-*]\s+(.+)$")
_ENTRY_HEADING_RE = re.compile(r"^([a-z][a-z0-9_-]{0,29})\s*[—–:]\s*(.*)$")
_BRACKETED_ID_RE = re.compile(r"^\[([^\]]+)\]\s*(.*)$")

_SECTION_ALIASES = {
    "identity": "identity",
    "education": "education",
    "experience": "experience",
    "professional experience": "experience",
    "skills": "skills",
    "technical skills": "skills",
    "projects": "projects",
    "independent projects": "projects",
    "certifications": "certifications",
    "certification": "certifications",
    "publications": "publications",
    "awards": "awards",
    "behavioral profile": "behavioral_profile",
    "behavioral profile ref": "behavioral_profile",
    "career goals": "career_goals",
    "target sectors": "target_sectors",
    "deal-breakers": "deal_breakers",
    "deal breakers": "deal_breakers",
    "configuration": "configuration",
}

_PERSONAL_FIELDS = {"name", "location", "email", "phone", "linkedin", "github", "portfolio"}
_PERSONAL_ORDER = ["name", "location", "email", "phone", "linkedin", "github", "portfolio"]

_ID_COUNTERS = {"experience": 0, "education": 0, "project": 0}


@dataclass(frozen=True)
class Fact:
    """A single recorded user fact with its provenance tag."""

    path: str
    value: str
    source: str


@dataclass
class Credential:
    """A certification, publication, or award."""

    title: str
    details: str
    source: str = DEFAULT_SOURCE


@dataclass
class CandidateProfile:
    """Parsed candidate profile — legacy markdown data as structured data.

    .. deprecated::
        Use ``MasterEnvelope`` from ``master_yaml`` instead. This dataclass
        exists only for backward compatibility during migration.
    """

    master: MasterExperience
    certifications: list[Credential] = field(default_factory=list)
    publications: list[Credential] = field(default_factory=list)
    awards: list[Credential] = field(default_factory=list)
    behavioral_profile_ref: str | None = None
    behavioral_notes: list[str] = field(default_factory=list)
    career_goals: list[str] = field(default_factory=list)
    target_sectors: list[str] = field(default_factory=list)
    deal_breakers: list[str] = field(default_factory=list)
    identity_extra: dict[str, str] = field(default_factory=dict)
    config: TailoredConfig | None = None
    facts: list[Fact] = field(default_factory=list)
    updated: str | None = None
    framework_version: str | None = None

    def source_for(self, path: str) -> str:
        """Return the source tag for a fact path (defaults to `imported`)."""
        for fact in self.facts:
            if fact.path == path:
                return fact.source
        return DEFAULT_SOURCE


# ── Public API ────────────────────────────────────────────────────────────────


def load_profile(path: Path) -> CandidateProfile:
    """Parse a candidate-profile markdown file into a CandidateProfile.

    Raises:
        ConfigError: if the file cannot be read or fails parsing/validation.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"Failed to read profile {path}: {exc}") from exc
    try:
        return parse_profile_text(text)
    except ConfigError:
        raise
    except Exception as exc:
        raise ConfigError(f"Failed to parse profile {path}: {exc}") from exc


def parse_profile_text(text: str) -> CandidateProfile:
    """Parse markdown profile text into a CandidateProfile.

    Raises:
        ConfigError: if the markdown is structurally invalid.
    """
    try:
        return _parse_profile_text_impl(text)
    except ConfigError:
        raise
    except Exception as exc:
        raise ConfigError(f"Invalid profile: {exc}") from exc


def _parse_profile_text_impl(text: str) -> CandidateProfile:
    _ID_COUNTERS.update({"experience": 0, "education": 0, "project": 0})
    frontmatter, body = _split_frontmatter(text)
    sections = _split_sections(body)

    identity_fields, identity_extra, identity_facts = _parse_identity(sections.get("identity", ""))
    education, edu_facts = _parse_education(sections.get("education", ""))
    experiences, exp_facts = _parse_experiences(sections.get("experience", ""))
    skills, skill_facts = _parse_skills(sections.get("skills", ""))
    projects, proj_facts = _parse_projects(sections.get("projects", ""))
    certifications = _parse_credentials(sections.get("certifications", ""))
    publications = _parse_credentials(sections.get("publications", ""))
    awards = _parse_credentials(sections.get("awards", ""))
    behavioral_ref, behavioral_notes, behavior_facts = _parse_behavioral(
        sections.get("behavioral_profile", "")
    )
    career_goals, goal_facts = _parse_string_list(sections.get("career_goals", ""), "career_goals")
    target_sectors, sector_facts = _parse_string_list(
        sections.get("target_sectors", ""), "target_sectors"
    )
    deal_breakers, deal_facts = _parse_string_list(
        sections.get("deal_breakers", ""), "deal_breakers"
    )
    config = _parse_configuration(sections.get("configuration", ""))

    personal = None
    if identity_fields:
        personal = PersonalInfo.model_validate(identity_fields)

    master = MasterExperience(
        experiences=experiences,
        personal=personal,
        skills=skills or None,
        projects=projects or None,
        education=education or None,
    )

    all_facts = (
        identity_facts
        + edu_facts
        + exp_facts
        + skill_facts
        + proj_facts
        + _credential_facts(certifications, "certifications")
        + _credential_facts(publications, "publications")
        + _credential_facts(awards, "awards")
        + behavior_facts
        + goal_facts
        + sector_facts
        + deal_facts
    )

    return CandidateProfile(
        master=master,
        certifications=certifications,
        publications=publications,
        awards=awards,
        behavioral_profile_ref=behavioral_ref,
        behavioral_notes=behavioral_notes,
        career_goals=career_goals,
        target_sectors=target_sectors,
        deal_breakers=deal_breakers,
        identity_extra=identity_extra,
        config=config,
        facts=all_facts,
        updated=_as_string(frontmatter.get("updated")),
        framework_version=_as_string(frontmatter.get("framework_version")),
    )


def save_profile(profile: CandidateProfile, path: Path) -> None:
    """Serialize a CandidateProfile back to markdown and write it to disk."""
    text = serialize_profile(profile)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"Failed to write profile {path}: {exc}") from exc


def serialize_profile(profile: CandidateProfile) -> str:
    """Serialize a CandidateProfile to canonical markdown text."""
    sources = {fact.path: fact.source for fact in profile.facts}
    lines: list[str] = []

    lines.append("---")
    if profile.framework_version:
        lines.append(f"framework_version: {profile.framework_version}")
    if profile.updated:
        lines.append(f"updated: {profile.updated}")
    lines.append("---")
    lines.append("")

    master = profile.master

    lines.append("# Candidate Profile — Single Source of Truth")
    lines.append("")
    lines.append("> This file is the **only** source of truth for user facts. Edit with")
    lines.append("> `cv-typist profile-edit`, or by hand (format is validated on load).")
    lines.append("")

    # Identity
    lines.append("## Identity")
    lines.append("")
    if master.personal:
        for key in _PERSONAL_ORDER:
            value = getattr(master.personal, key)
            if value is not None:
                lines.append(f"- **{key.capitalize()}:** {value}{_tag(sources, f'identity:{key}')}")
    for key, value in profile.identity_extra.items():
        label = key.replace("_", " ").capitalize()
        lines.append(f"- **{label}:** {value}{_tag(sources, f'identity:{key}')}")
    if not (master.personal or profile.identity_extra):
        lines.append("# placeholder")
    lines.append("")

    # Education
    lines.append("## Education")
    lines.append("")
    for edu in master.education or []:
        lines.append(f"### {edu.institution} — {edu.degree}")
        lines.append(f"- **Institution:** {edu.institution}")
        lines.append(f"- **Location:** {edu.location}")
        lines.append(f"- **Degree:** {edu.degree}")
        lines.append(f"- **Date:** {edu.date}{_tag(sources, f'education:{edu.institution}:date')}")
        lines.append("")
    if not master.education:
        lines.append("# placeholder")
    lines.append("")

    # Experience
    lines.append("## Experience")
    lines.append("")
    for exp in master.experiences:
        exp_paths = [
            f"experience:{exp.id}:{key}"
            for key in ("company", "role", "date", "priority", "keywords")
        ] + [f"experience:{exp.id}:bullet:{i}" for i in range(len(exp.bullets))]
        uniform = _uniform_source(sources, exp_paths)
        lines.append(f"### {exp.id} — {exp.role} @ {exp.company}")
        if uniform is not None:
            lines.append(f"- **Company:** {exp.company}")
            lines.append(f"- **Role:** {exp.role}")
            lines.append(f"- **Date:** {exp.date}")
            lines.append(f"- **Priority:** {exp.priority}")
            lines.append(f"- **Keywords:** {', '.join(exp.keywords)}")
            lines.append("- **Bullets:**")
            for bullet in exp.bullets:
                lines.append(f"  - {bullet}")
            if uniform != DEFAULT_SOURCE:
                lines.append(f"  [source: {uniform}]")
        else:
            lines.append(
                f"- **Company:** {exp.company}{_tag(sources, f'experience:{exp.id}:company')}"
            )
            lines.append(f"- **Role:** {exp.role}{_tag(sources, f'experience:{exp.id}:role')}")
            lines.append(f"- **Date:** {exp.date}{_tag(sources, f'experience:{exp.id}:date')}")
            lines.append(
                f"- **Priority:** {exp.priority}{_tag(sources, f'experience:{exp.id}:priority')}"
            )
            lines.append(
                f"- **Keywords:** {', '.join(exp.keywords)}"
                f"{_tag(sources, f'experience:{exp.id}:keywords')}"
            )
            lines.append("- **Bullets:**")
            for i, bullet in enumerate(exp.bullets):
                lines.append(f"  - {bullet}{_tag(sources, f'experience:{exp.id}:bullet:{i}')}")
        lines.append("")
    if not master.experiences:
        lines.append("# placeholder")
    lines.append("")

    # Skills
    lines.append("## Skills")
    lines.append("")
    for category, skills in (master.skills or {}).items():
        lines.append(f"### {category}")
        for skill in skills:
            lines.append(f"- {skill}{_tag(sources, f'skills:{category}:{skill}')}")
        lines.append("")
    if not master.skills:
        lines.append("# placeholder")
    lines.append("")

    # Projects
    lines.append("## Projects")
    lines.append("")
    for project in master.projects or []:
        lines.append(f"### {project.name}")
        lines.append(f"- **Date:** {project.date}")
        if project.tech_used:
            lines.append(f"- **Tech:** {project.tech_used}")
        if project.url:
            lines.append(f"- **URL:** {project.url}")
        lines.append("- **Bullets:**")
        for i, bullet in enumerate(project.bullets):
            lines.append(f"  - {bullet}{_tag(sources, f'project:{project.name}:bullet:{i}')}")
        lines.append("")
    if not master.projects:
        lines.append("# placeholder")
    lines.append("")

    # Credential sections
    lines.append(_serialize_credential_section("Certifications", profile.certifications))
    lines.append(_serialize_credential_section("Publications", profile.publications))
    lines.append(_serialize_credential_section("Awards", profile.awards))

    # Behavioral profile
    lines.append("## Behavioral Profile")
    lines.append("")
    if profile.behavioral_profile_ref:
        lines.append(f"Reference: {profile.behavioral_profile_ref}")
    for i, note in enumerate(profile.behavioral_notes):
        lines.append(f"- {note}{_tag(sources, f'behavioral_notes:{i}')}")
    if not (profile.behavioral_profile_ref or profile.behavioral_notes):
        lines.append("# placeholder")
    lines.append("")

    # String lists
    lines.append(
        _serialize_string_section("Career Goals", profile.career_goals, sources, "career_goals")
    )
    lines.append(
        _serialize_string_section(
            "Target Sectors", profile.target_sectors, sources, "target_sectors"
        )
    )
    lines.append(
        _serialize_string_section("Deal-Breakers", profile.deal_breakers, sources, "deal_breakers")
    )

    # Configuration
    if profile.config is not None:
        lines.append("## Configuration")
        lines.append("")
        config_data = {k: v for k, v in profile.config.model_dump().items() if v is not None}
        lines.append(yaml.dump(config_data, default_flow_style=False, sort_keys=False).rstrip())
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def profile_to_master(profile: CandidateProfile) -> MasterExperience:
    """Return the MasterExperience embedded in a CandidateProfile."""
    return profile.master


def validate_profile(profile: CandidateProfile) -> list[str]:
    """Run structural consistency checks; return a list of warning strings.

    Since the YAML is generated from the markdown by construction, the audit
    focuses on the markdown itself: source-tag hygiene, duplicate ids, empty
    entries, and re-validation of the generated MasterExperience.
    """
    warnings: list[str] = []
    master = profile.master

    try:
        MasterExperience.model_validate(master.model_dump())
    except Exception as exc:
        warnings.append(f"MasterExperience validation failed: {exc}")

    ids: dict[str, set[str]] = {}
    for kind, items in (
        ("experience", master.experiences),
        ("education", master.education or []),
        ("project", master.projects or []),
    ):
        seen: set[str] = set()
        for item in items:
            key = (
                getattr(item, "id", None)
                or getattr(item, "name", None)
                or getattr(item, "institution", None)
            )
            if key in seen:
                warnings.append(f"Duplicate {kind} key: {key!r}")
            seen.add(key)
        ids[kind] = seen

    for exp in master.experiences:
        if not exp.bullets:
            warnings.append(f"Experience {exp.id!r} has no bullets")

    if master.personal and not master.personal.name:
        warnings.append("Identity is missing a name")

    if profile.config is not None:
        for field_name in ("max_pages", "min_font_size_pt", "alpha"):
            value = getattr(profile.config, field_name)
            if field_name == "max_pages" and not 1 <= value <= 4:
                warnings.append(f"Configuration max_pages out of range: {value}")
            elif field_name == "min_font_size_pt" and not 7.0 <= value <= 10.0:
                warnings.append(f"Configuration min_font_size_pt out of range: {value}")
            elif field_name == "alpha" and not 0.0 <= value <= 1.0:
                warnings.append(f"Configuration alpha out of range: {value}")

    return warnings


# ── Section parsers ────────────────────────────────────────────────────────────


def _parse_identity(body: str) -> tuple[dict, dict, list[Fact]]:
    fields: dict[str, str] = {}
    extra: dict[str, str] = {}
    facts: list[Fact] = []
    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue
        match = _FIELD_RE.match(line)
        if not match:
            continue
        label = match.group(1).strip().lower().replace(" ", "_").replace("-", "_")
        value, source = _extract_source(match.group(2))
        resolved = source or DEFAULT_SOURCE
        if label in _PERSONAL_FIELDS:
            fields[label] = value.strip()
        else:
            extra[label] = value.strip()
        facts.append(Fact(path=f"identity:{label}", value=value.strip(), source=resolved))
    return fields, extra, facts


def _parse_education(body: str) -> tuple[list[EducationItem], list[Fact]]:
    entries = _split_entries(body)
    items: list[EducationItem] = []
    facts: list[Fact] = []
    for heading, lines in entries:
        entry_source, fields, _ = _parse_entry_block(lines)
        institution = fields.get("institution", ("", None))[0].strip() or _entry_title(heading)
        location = fields.get("location", ("", None))[0].strip()
        degree = fields.get("degree", ("", None))[0].strip()
        date = fields.get("date", ("", None))[0].strip()
        items.append(
            EducationItem(
                institution=institution,
                location=location or "Unknown",
                degree=degree or "Unknown",
                date=date or "Unknown",
            )
        )
        for key, value, explicit in (
            ("institution", institution, fields.get("institution", (None, None))[1]),
            ("location", location, fields.get("location", (None, None))[1]),
            ("degree", degree, fields.get("degree", (None, None))[1]),
            ("date", date, fields.get("date", (None, None))[1]),
        ):
            facts.append(
                Fact(
                    path=f"education:{institution}:{key}",
                    value=value,
                    source=_resolved_source(entry_source, explicit),
                )
            )
    return items, facts


def _parse_experiences(body: str) -> tuple[list[ExperienceItem], list[Fact]]:
    entries = _split_entries(body)
    items: list[ExperienceItem] = []
    facts: list[Fact] = []
    for heading, lines in entries:
        entry_source, fields, bullets = _parse_entry_block(lines)
        fallback = _next_id("experience")
        item_id, _ = _entry_heading(heading, fallback)

        company = fields.get("company", ("", None))[0].strip()
        role = fields.get("role", ("", None))[0].strip()
        date = fields.get("date", ("", None))[0].strip()
        priority_text = fields.get("priority", ("0.5", None))[0].strip()
        keywords = [
            k.strip() for k in fields.get("keywords", ("", None))[0].split(",") if k.strip()
        ]

        try:
            priority = float(priority_text)
        except ValueError as exc:
            raise ConfigError(
                f"Experience {item_id!r}: invalid priority {priority_text!r}"
            ) from exc

        items.append(
            ExperienceItem(
                id=item_id,
                role=role or "Unknown Role",
                company=company or "Unknown Company",
                date=date or "Unknown",
                bullets=[b[0] for b in bullets],
                keywords=keywords,
                priority=priority,
            )
        )

        for key, value, explicit in (
            ("company", company, fields.get("company", (None, None))[1]),
            ("role", role, fields.get("role", (None, None))[1]),
            ("date", date, fields.get("date", (None, None))[1]),
            ("priority", priority_text, fields.get("priority", (None, None))[1]),
        ):
            facts.append(
                Fact(
                    path=f"experience:{item_id}:{key}",
                    value=value,
                    source=_resolved_source(entry_source, explicit),
                )
            )
        facts.append(
            Fact(
                path=f"experience:{item_id}:keywords",
                value=", ".join(keywords),
                source=_resolved_source(entry_source, fields.get("keywords", (None, None))[1]),
            )
        )
        for i, (bullet, explicit) in enumerate(bullets):
            facts.append(
                Fact(
                    path=f"experience:{item_id}:bullet:{i}",
                    value=bullet,
                    source=_resolved_source(entry_source, explicit),
                )
            )
    return items, facts


def _parse_skills(body: str) -> tuple[dict[str, list[str]], list[Fact]]:
    skills: dict[str, list[str]] = {}
    facts: list[Fact] = []
    category = "General"
    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("### "):
            category = line[4:].strip()
            skills.setdefault(category, [])
            continue
        match = _LIST_ITEM_RE.match(line)
        if match:
            value, source = _extract_source(match.group(1))
            skills.setdefault(category, []).append(value.strip())
            facts.append(
                Fact(
                    path=f"skills:{category}:{value.strip()}",
                    value=value.strip(),
                    source=source or DEFAULT_SOURCE,
                )
            )
    return skills, facts


def _parse_projects(body: str) -> tuple[list[ProjectItem], list[Fact]]:
    entries = _split_entries(body)
    items: list[ProjectItem] = []
    facts: list[Fact] = []
    for heading, lines in entries:
        entry_source, fields, bullets = _parse_entry_block(lines)
        entry_id, title = _entry_heading(heading, None)
        name = title or entry_id or "Unnamed Project"
        tech = fields.get("tech", ("", None))[0].strip()
        url = fields.get("url", ("", None))[0].strip()
        items.append(
            ProjectItem(
                name=name,
                date=fields.get("date", ("Unknown", None))[0].strip(),
                bullets=[b[0] for b in bullets],
                tech_used=tech or None,
                url=url or None,
            )
        )
        for key, value, explicit in (
            ("name", name, None),
            (
                "date",
                fields.get("date", ("", None))[0].strip(),
                fields.get("date", (None, None))[1],
            ),
            ("tech", tech, fields.get("tech", (None, None))[1]),
            ("url", url, fields.get("url", (None, None))[1]),
        ):
            facts.append(
                Fact(
                    path=f"project:{name}:{key}",
                    value=value,
                    source=_resolved_source(entry_source, explicit),
                )
            )
        for i, (bullet, explicit) in enumerate(bullets):
            facts.append(
                Fact(
                    path=f"project:{name}:bullet:{i}",
                    value=bullet,
                    source=_resolved_source(entry_source, explicit),
                )
            )
    return items, facts


def _parse_credentials(body: str) -> list[Credential]:
    credentials: list[Credential] = []
    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue
        match = re.match(r"^- \*\*(.*?)\*\*(?:\s*[—–-]\s*|\s*:\s*)(.*)$", line)
        if match:
            title = match.group(1).strip()
            details, source = _extract_source(match.group(2))
            credentials.append(
                Credential(title=title, details=details.strip(), source=source or DEFAULT_SOURCE)
            )
    return credentials


def _parse_behavioral(body: str) -> tuple[str | None, list[str], list[Fact]]:
    ref: str | None = None
    notes: list[str] = []
    facts: list[Fact] = []
    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.lower().startswith("reference:"):
            ref = line.split(":", 1)[1].strip()
            facts.append(Fact(path="behavioral_profile_ref", value=ref, source=DEFAULT_SOURCE))
            continue
        match = _LIST_ITEM_RE.match(line)
        if match:
            value, source = _extract_source(match.group(1))
            notes.append(value.strip())
            facts.append(
                Fact(
                    path=f"behavioral_notes:{len(notes) - 1}",
                    value=value.strip(),
                    source=source or DEFAULT_SOURCE,
                )
            )
    return ref, notes, facts


def _parse_string_list(body: str, prefix: str) -> tuple[list[str], list[Fact]]:
    values: list[str] = []
    facts: list[Fact] = []
    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue
        match = _LIST_ITEM_RE.match(line)
        if match:
            value, source = _extract_source(match.group(1))
            values.append(value.strip())
            facts.append(
                Fact(
                    path=f"{prefix}:{len(values) - 1}",
                    value=value.strip(),
                    source=source or DEFAULT_SOURCE,
                )
            )
    return values, facts


def _parse_configuration(body: str) -> TailoredConfig | None:
    if not body.strip():
        return None
    try:
        data = yaml.safe_load(body)
    except Exception as exc:
        raise ConfigError(f"Invalid Configuration section: {exc}") from exc
    if not isinstance(data, dict) or not data:
        return None
    for key in ("updated", "framework_version", "style"):
        if key in data and data[key] is not None:
            data[key] = str(data[key])
    try:
        return TailoredConfig.model_validate(data)
    except Exception as exc:
        raise ConfigError(f"Invalid Configuration section: {exc}") from exc


# ── Shared helpers ─────────────────────────────────────────────────────────────


def _as_string(value: object) -> str | None:
    """Coerce scalar YAML values (dates, ints) to their canonical string form."""
    if value is None:
        return None
    if isinstance(value, _date):
        return value.isoformat()
    return str(value)


def _split_frontmatter(text: str) -> tuple[dict, str]:
    if not text.lstrip().startswith("---"):
        return {}, text
    lines = text.splitlines()
    end = None
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            end = i
            break
    if end is None:
        raise ConfigError("Unterminated YAML frontmatter")
    try:
        frontmatter = yaml.safe_load("\n".join(lines[1:end])) or {}
    except Exception as exc:
        raise ConfigError(f"Invalid frontmatter: {exc}") from exc
    if not isinstance(frontmatter, dict):
        raise ConfigError("Frontmatter must be a mapping")
    body = "\n".join(lines[end + 1 :])
    return frontmatter, body


def _split_sections(body: str) -> dict[str, str]:
    matches = list(re.finditer(r"^##\s+(.+?)\s*$", body, re.MULTILINE))
    sections: dict[str, str] = {}
    for idx, match in enumerate(matches):
        name = match.group(1).strip().lower()
        normalized = _SECTION_ALIASES.get(name, name)
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(body)
        sections[normalized] = body[start:end].strip()
    return sections


def _split_entries(body: str) -> list[tuple[str, list[str]]]:
    matches = list(re.finditer(r"^###\s+(.+?)\s*$", body, re.MULTILINE))
    entries: list[tuple[str, list[str]]] = []
    for idx, match in enumerate(matches):
        heading = match.group(1).strip()
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(body)
        entries.append((heading, body[start:end].splitlines()))
    return entries


def _parse_entry_block(lines: list[str]) -> tuple[str | None, dict, list[tuple[str, str | None]]]:
    """Parse one `###` entry body into (entry_source, fields, bullets)."""
    entry_source: str | None = None
    fields: dict[str, tuple[str, str | None]] = {}
    bullets: list[tuple[str, str | None]] = []
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        standalone = _STANDALONE_SOURCE_RE.match(line)
        if standalone:
            entry_source = _normalize_source(standalone.group(1))
            continue
        field_match = _FIELD_RE.match(line)
        if field_match:
            label = field_match.group(1).strip().lower().replace(" ", "_").replace("-", "_")
            value, source = _extract_source(field_match.group(2))
            if label == "bullets":
                if value.strip():
                    for part in re.split(r"\s*[-*]\s*", value):
                        part = part.strip()
                        if part:
                            bullets.append((part, source))
            else:
                fields[label] = (value.strip(), source)
            continue
        list_match = _LIST_ITEM_RE.match(line)
        if list_match:
            value, source = _extract_source(list_match.group(1))
            if value.strip():
                bullets.append((value.strip(), source))
            continue
    return entry_source, fields, bullets


def _entry_heading(heading: str, fallback_id: str | None) -> tuple[str | None, str]:
    """Extract (id, title) from an entry heading."""
    title = heading.strip()
    bracketed = _BRACKETED_ID_RE.match(title)
    if bracketed:
        return bracketed.group(1).strip(), bracketed.group(2).strip()
    explicit = _ENTRY_HEADING_RE.match(title)
    if explicit:
        return explicit.group(1).strip(), explicit.group(2).strip()
    return fallback_id, title


def _entry_title(heading: str) -> str:
    """Return the human title from an entry heading (id prefix stripped)."""
    _, title = _entry_heading(heading, None)
    return title or ""


def _extract_source(text: str) -> tuple[str, str | None]:
    """Split trailing `[source: <tag>]` from a line; returns (text, tag)."""
    match = _INLINE_SOURCE_RE.search(text)
    if not match:
        return text.strip(), None
    tag = _normalize_source(match.group(1))
    return text[: match.start()].strip(), tag


def _normalize_source(tag: str) -> str:
    tag = tag.strip().lower()
    if tag not in ALLOWED_SOURCES:
        raise ConfigError(f"Invalid source tag {tag!r}; expected one of {sorted(ALLOWED_SOURCES)}")
    return tag


def _resolved_source(entry_source: str | None, explicit: str | None) -> str:
    if explicit is not None:
        return explicit
    if entry_source is not None:
        return entry_source
    return DEFAULT_SOURCE


def _next_id(kind: str) -> str:
    _ID_COUNTERS[kind] += 1
    prefix = {"experience": "exp", "education": "edu", "project": "proj"}[kind]
    return f"{prefix}-{_ID_COUNTERS[kind]:03d}"


def _credential_facts(credentials: list[Credential], prefix: str) -> list[Fact]:
    facts: list[Fact] = []
    for i, credential in enumerate(credentials):
        facts.append(Fact(path=f"{prefix}:{i}", value=credential.title, source=credential.source))
    return facts


def _tag(sources: dict[str, str], path: str) -> str:
    source = sources.get(path, DEFAULT_SOURCE)
    return f" [source: {source}]" if source != DEFAULT_SOURCE else ""


def _uniform_source(sources: dict[str, str], paths: list[str]) -> str | None:
    """Return the shared source for a set of fact paths, or None if mixed."""
    values = {sources.get(path, DEFAULT_SOURCE) for path in paths}
    if len(values) == 1:
        return next(iter(values))
    return None


def _serialize_credential_section(heading: str, credentials: list[Credential]) -> str:
    lines = [f"## {heading}", ""]
    for credential in credentials:
        source = credential.source
        tag = f" [source: {source}]" if source != DEFAULT_SOURCE else ""
        lines.append(f"- **{credential.title}** — {credential.details}{tag}")
    if not credentials:
        lines.append("# placeholder")
    return "\n".join(lines) + "\n"


def _serialize_string_section(
    heading: str, values: list[str], sources: dict[str, str], prefix: str
) -> str:
    lines = [f"## {heading}", ""]
    for i, value in enumerate(values):
        lines.append(f"- {value}{_tag(sources, f'{prefix}:{i}')}")
    if not values:
        lines.append("# placeholder")
    return "\n".join(lines) + "\n"
