"""ProfileEditor — programmatic and interactive editing of the candidate profile.

Operates on ``data/master.yaml`` (the sole editable, canonical candidate-facts
source).  Every edit re-validates the envelope, applies changes atomically
(tmp + validation + rename), and records provenance as ``user_confirmed``.

Legacy markdown profile path is accepted for backward compatibility but emits a
deprecation warning; callers should migrate to the YAML envelope.

Dependency rule: domain/ + master_yaml + profile_loader + stdlib.
"""

from __future__ import annotations

import re
from pathlib import Path

from ..domain.models import ExperienceItem, MasterExperience, PersonalInfo, TailoredConfig
from . import master_yaml, profile_loader
from .master_yaml import load_master_envelope, save_master_envelope

_PERSONAL_FIELDS = {"name", "location", "email", "phone", "linkedin", "github", "portfolio"}
_EXPERIENCE_FIELDS = {"company", "role", "date", "priority", "keywords", "bullets"}
_LIST_SECTIONS = {"career_goals", "target_sectors", "deal_breakers"}


class ProfileEditor:
    """In-memory editor for the master YAML envelope.

    Works with either a ``data/master.yaml`` path (preferred) or a legacy
    markdown profile path.  All mutations update provenance and write atomically.
    """

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._is_markdown = self.path.suffix.lower() == ".md"

        if self._is_markdown:
            import warnings

            warnings.warn(
                f"Editing {self.path} (Markdown) is deprecated. Migrate to data/master.yaml.",
                DeprecationWarning,
                stacklevel=2,
            )
            self.profile = profile_loader.load_profile(self.path)
            self._envelope = None
        else:
            if self.path.exists():
                self._envelope = load_master_envelope(self.path)
            else:
                from ..domain.models import MasterEnvelope, MasterEnvelopeMeta

                self._envelope = MasterEnvelope(
                    metadata=MasterEnvelopeMeta(version="1.0"),
                    provenance={},
                    master_experience=MasterExperience(experiences=[]),
                )
            # Build a CandidateProfile-compatible view for the editor API
            self.profile = profile_loader.CandidateProfile(
                master=self._envelope.master_experience,
                certifications=[
                    profile_loader.Credential(
                        title=c["title"], details=c["details"], source=c.get("source", "imported")
                    )
                    for c in self._envelope.certifications
                ],
                publications=[
                    profile_loader.Credential(
                        title=c["title"], details=c["details"], source=c.get("source", "imported")
                    )
                    for c in self._envelope.publications
                ],
                awards=[
                    profile_loader.Credential(
                        title=c["title"], details=c["details"], source=c.get("source", "imported")
                    )
                    for c in self._envelope.awards
                ],
                behavioral_profile_ref=self._envelope.behavioral_profile_ref,
                behavioral_notes=self._envelope.behavioral_notes,
                career_goals=self._envelope.career_goals,
                target_sectors=self._envelope.target_sectors,
                deal_breakers=self._envelope.deal_breakers,
                identity_extra=self._envelope.identity_extra,
                facts=[
                    profile_loader.Fact(path=k, value=v, source=v)
                    for k, v in self._envelope.provenance.items()
                ],
            )

    # ── Introspection ──────────────────────────────────────────────────────────

    def validate(self) -> list[str]:
        """Return consistency warnings for the current profile."""
        return profile_loader.validate_profile(self.profile)

    def section_summary(self) -> list[str]:
        """Human-readable summary of the profile sections."""
        master = self.profile.master
        lines = [
            f"Identity: {master.personal.name if master.personal else '<empty>'}",
            f"Experiences: {len(master.experiences)}",
            f"Education: {len(master.education or [])}",
            f"Projects: {len(master.projects or [])}",
            f"Skills: {sum(len(v) for v in (master.skills or {}).values())}",
            f"Certifications: {len(self.profile.certifications)}",
            f"Publications: {len(self.profile.publications)}",
            f"Awards: {len(self.profile.awards)}",
            f"Career goals: {len(self.profile.career_goals)}",
            f"Target sectors: {len(self.profile.target_sectors)}",
            f"Deal-breakers: {len(self.profile.deal_breakers)}",
        ]
        return lines

    def show_section(self, section: str) -> list[str]:
        """Render one section for display."""
        master = self.profile.master
        section = section.strip().lower()
        if section in ("identity", "personal"):
            personal = master.personal
            lines = []
            if personal:
                for key in (
                    "name",
                    "location",
                    "email",
                    "phone",
                    "linkedin",
                    "github",
                    "portfolio",
                ):
                    value = getattr(personal, key)
                    if value is not None:
                        lines.append(f"{key}: {value}")
            for key, value in self.profile.identity_extra.items():
                lines.append(f"{key}: {value}")
            return lines or ["<empty>"]
        if section in ("experience", "experiences"):
            return [
                f"{exp.id}: {exp.role} @ {exp.company} ({exp.date})" for exp in master.experiences
            ]
        if section in ("education",):
            return [
                f"{edu.degree} @ {edu.institution} ({edu.date})" for edu in master.education or []
            ]
        if section in ("skills",):
            return [
                f"[{category}] {', '.join(skills)}"
                for category, skills in (master.skills or {}).items()
            ]
        if section in ("projects",):
            return [f"{proj.name} ({proj.date})" for proj in master.projects or []]
        if section in ("certifications", "publications", "awards"):
            credentials = getattr(self.profile, section)
            return [f"{cred.title} — {cred.details}" for cred in credentials]
        if section in _LIST_SECTIONS:
            return list(getattr(self.profile, section))
        if section in ("behavioral", "behavioral_profile"):
            lines = []
            if self.profile.behavioral_profile_ref:
                lines.append(f"Reference: {self.profile.behavioral_profile_ref}")
            lines.extend(self.profile.behavioral_notes)
            return lines or ["<empty>"]
        return [f"Unknown section: {section}"]

    # ── Mutations ──────────────────────────────────────────────────────────────

    def set(self, path: str, value: str) -> str:
        """Set a fact by dotted path (e.g. ``identity.email``, ``experience.exp-001.role``).

        Supported paths:
            identity.<field>          personal + extra identity fields
            experience.<id>.<field>   company, role, date, priority, keywords, bullets
            skills.<category>         replace the skill list (comma-separated)
            career_goals | target_sectors | deal_breakers   replace list (comma-separated)
            behavioral_profile_ref
            config.<field>            any TailoredConfig field

        Returns a human-readable confirmation message.
        """
        parts = path.strip().split(".")
        head = parts[0].strip().lower()
        value = value.strip()

        if head == "identity":
            if len(parts) < 2:
                raise ValueError("Expected identity.<field>")
            return self._set_identity(parts[1].strip(), value)
        if head == "experience":
            if len(parts) < 3:
                raise ValueError("Expected experience.<id>.<field>")
            return self._set_experience(parts[1].strip(), parts[2].strip().lower(), value)
        if head == "skills":
            if len(parts) < 2:
                raise ValueError("Expected skills.<category>")
            return self._set_skills(".".join(parts[1:]), value)
        if head in _LIST_SECTIONS:
            self._replace_list(head, value)
            return f"Updated {head} ({len(getattr(self.profile, head))} items)"
        if head == "behavioral_profile_ref":
            self.profile.behavioral_profile_ref = value or None
            self._mark_source("behavioral_profile_ref", value)
            return f"behavioral_profile_ref = {value}"
        if head == "config":
            if len(parts) < 2:
                raise ValueError("Expected config.<field>")
            return self._set_config(parts[1].strip(), value)
        raise ValueError(
            f"Unknown path {path!r}; expected identity.<field>, experience.<id>.<field>, "
            "skills.<category>, career_goals, target_sectors, deal_breakers, "
            "behavioral_profile_ref, or config.<field>"
        )

    def add_skill(self, skill: str, category: str = "General") -> str:
        """Add a skill to a category (defaults to General)."""
        skill = skill.strip()
        category = category.strip() or "General"
        if not self.profile.master.skills:
            self.profile.master.skills = {}
        if category not in self.profile.master.skills:
            self.profile.master.skills[category] = []
        if skill not in self.profile.master.skills[category]:
            self.profile.master.skills[category].append(skill)
            self._mark_source(f"skills:{category}:{skill}", skill)
        return f"Added skill {skill!r} to [{category}]"

    def remove_skill(self, skill: str, category: str | None = None) -> str:
        """Remove a skill. Without a category, searches all categories."""
        skill = skill.strip()
        master = self.profile.master
        for cat, skills in list((master.skills or {}).items()):
            if category is not None and cat.lower() != category.strip().lower():
                continue
            if skill in skills:
                skills.remove(skill)
                self._clear_source(f"skills:{cat}:{skill}")
                return f"Removed skill {skill!r} from [{cat}]"
            for existing in list(skills):
                if existing.lower() == skill.lower():
                    skills.remove(existing)
                    self._clear_source(f"skills:{cat}:{existing}")
                    return f"Removed skill {skill!r} from [{cat}]"
        raise ValueError(f"Skill {skill!r} not found")

    def add_experience(self, company: str, role: str = "Unknown Role") -> str:
        """Add a new experience entry."""
        company = company.strip()
        if not company:
            raise ValueError("Company is required")
        exp_id = self._unique_id(company)
        experience = ExperienceItem(
            id=exp_id,
            role=role.strip() or "Unknown Role",
            company=company,
            date="Unknown",
            bullets=[],
            keywords=[],
            priority=0.5,
        )
        self.profile.master.experiences.append(experience)
        self._mark_source(f"experience:{exp_id}:company", company)
        self._mark_source(f"experience:{exp_id}:role", experience.role)
        self._mark_source(f"experience:{exp_id}:date", experience.date)
        self._mark_source(f"experience:{exp_id}:priority", "0.5")
        self._mark_source(f"experience:{exp_id}:keywords", "")
        return f"Added experience {exp_id} ({experience.role} @ {company})"

    def remove_experience(self, target: str) -> str:
        """Remove an experience by id, or by company/role substring."""
        target = target.strip()
        experiences = self.profile.master.experiences
        for exp in experiences:
            if exp.id == target or target.lower() in exp.company.lower():
                experiences.remove(exp)
                self._clear_experience_facts(exp.id)
                return f"Removed experience {exp.id} ({exp.role} @ {exp.company})"
        raise ValueError(f"Experience {target!r} not found")

    # ── Persistence ────────────────────────────────────────────────────────────

    def save(self) -> None:
        """Write the profile back to disk atomically."""
        if self._is_markdown:
            # Legacy markdown path (deprecated)
            profile_loader.save_profile(self.profile, self.path)
        else:
            # Canonical YAML envelope path
            envelope = self._sync_envelope()
            save_master_envelope(envelope, self.path)

    def _sync_envelope(self) -> master_yaml.MasterEnvelope:
        """Build a ``MasterEnvelope`` from the current in-memory state.

        Every MasterEnvelope field is preserved — not just metadata, provenance,
        and master_experience.  CandidateProfile-level fields (certifications,
        publications, awards, behavioral, career, identity) are written back
        from the in-memory profile so that editing a single ordinary fact
        does not silently drop unrelated envelope data.
        """
        from ..domain.models import MasterEnvelope, MasterEnvelopeMeta

        prov: dict[str, str] = {}
        for fact in self.profile.facts:
            if fact.source:
                prov[fact.path] = fact.source

        meta = self._envelope.metadata if self._envelope else MasterEnvelopeMeta(version="1.0")

        return MasterEnvelope(
            metadata=meta,
            provenance=prov,
            master_experience=self.profile.master,
            # Preserve all CandidateProfile-level envelope fields
            certifications=[
                {"title": c.title, "details": c.details, "source": c.source}
                for c in self.profile.certifications
            ],
            publications=[
                {"title": c.title, "details": c.details, "source": c.source}
                for c in self.profile.publications
            ],
            awards=[
                {"title": c.title, "details": c.details, "source": c.source}
                for c in self.profile.awards
            ],
            behavioral_profile_ref=self.profile.behavioral_profile_ref,
            behavioral_notes=self.profile.behavioral_notes,
            career_goals=self.profile.career_goals,
            target_sectors=self.profile.target_sectors,
            deal_breakers=self.profile.deal_breakers,
            identity_extra=self.profile.identity_extra,
        )

    # ── Internals ──────────────────────────────────────────────────────────────

    def _set_identity(self, field: str, value: str) -> str:
        key = field.lower().replace(" ", "_")
        if key in _PERSONAL_FIELDS:
            if not self.profile.master.personal:
                self.profile.master.personal = PersonalInfo(name="")
            setattr(self.profile.master.personal, key, value or None)
            self._mark_source(f"identity:{key}", value)
            return f"identity.{key} = {value}"
        self.profile.identity_extra[key] = value
        self._mark_source(f"identity:{key}", value)
        return f"identity.{key} = {value}"

    def _set_experience(self, exp_id: str, field: str, value: str) -> str:
        experiences = self.profile.master.experiences
        exp = next((e for e in experiences if e.id == exp_id), None)
        if exp is None:
            raise ValueError(f"Experience {exp_id!r} not found")
        if field not in _EXPERIENCE_FIELDS:
            raise ValueError(f"Unknown experience field {field!r}")
        if field in ("keywords",):
            exp.keywords = [k.strip() for k in value.split(",") if k.strip()]
            self._mark_source(f"experience:{exp_id}:keywords", value)
        elif field == "bullets":
            exp.bullets = [b.strip() for b in value.split(";") if b.strip()]
            self._clear_source_prefix(f"experience:{exp_id}:bullet:")
            for i, bullet in enumerate(exp.bullets):
                self._mark_source(f"experience:{exp_id}:bullet:{i}", bullet)
        elif field == "priority":
            try:
                exp.priority = float(value)
            except ValueError as exc:
                raise ValueError(f"Invalid priority {value!r}") from exc
            self._mark_source(f"experience:{exp_id}:{field}", value)
        else:
            setattr(exp, field, value)
            self._mark_source(f"experience:{exp_id}:{field}", value)
        return f"experience.{exp_id}.{field} updated"

    def _set_skills(self, category: str, value: str) -> str:
        if not self.profile.master.skills:
            self.profile.master.skills = {}
        for old in self.profile.master.skills.get(category, []):
            self._clear_source(f"skills:{category}:{old}")
        skills = [s.strip() for s in value.split(",") if s.strip()]
        self.profile.master.skills[category] = skills
        for skill in skills:
            self._mark_source(f"skills:{category}:{skill}", skill)
        return f"skills.{category} = {skills}"

    def _replace_list(self, section: str, value: str) -> None:
        items = [item.strip() for item in re.split(r"[,;]", value) if item.strip()]
        setattr(self.profile, section, items)
        self._clear_source_prefix(f"{section}:")
        for i, item in enumerate(items):
            self._mark_source(f"{section}:{i}", item)

    def _set_config(self, field: str, value: str) -> str:
        if not self.profile.config:
            self.profile.config = TailoredConfig()
        if not hasattr(self.profile.config, field):
            raise ValueError(f"Unknown config field {field!r}")
        try:
            current = getattr(self.profile.config, field)
            if isinstance(current, bool):
                parsed: object = value.lower() in ("1", "true", "yes")
            elif isinstance(current, float):
                parsed = float(value)
            elif isinstance(current, int):
                parsed = int(value)
            else:
                parsed = value
        except ValueError as exc:
            raise ValueError(f"Invalid value for config.{field}: {value!r}") from exc
        setattr(self.profile.config, field, parsed)
        TailoredConfig.model_validate(self.profile.config.model_dump())
        return f"config.{field} = {parsed}"

    def _unique_id(self, company: str) -> str:
        base = re.sub(r"[^a-z0-9]", "_", company.lower()).strip("_") or "exp"
        exp_id = base
        existing = {exp.id for exp in self.profile.master.experiences}
        counter = 1
        while exp_id in existing:
            exp_id = f"{base}_{counter}"
            counter += 1
        return exp_id

    def _mark_source(self, path: str, value: str) -> None:
        self.profile.facts = [fact for fact in self.profile.facts if fact.path != path]
        self.profile.facts.append(
            profile_loader.Fact(path=path, value=value, source="user_confirmed")
        )

    def _clear_source(self, path: str) -> None:
        self.profile.facts = [fact for fact in self.profile.facts if fact.path != path]

    def _clear_source_prefix(self, prefix: str) -> None:
        self.profile.facts = [
            fact for fact in self.profile.facts if not fact.path.startswith(prefix)
        ]

    def _clear_experience_facts(self, exp_id: str) -> None:
        self.profile.facts = [
            fact for fact in self.profile.facts if not fact.path.startswith(f"experience:{exp_id}:")
        ]
