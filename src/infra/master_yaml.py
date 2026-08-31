"""Master YAML helpers — load, save, and migrate ``data/master.yaml``.

``data/master.yaml`` is the sole editable, canonical candidate-facts source.
It carries a ``MasterEnvelope`` (metadata + provenance + MasterExperience).

Legacy bare-YAML files (``experiences: [...]``) are transparently wrapped with
``imported`` provenance on load so existing fixtures and tests keep working.

Dependency rule: domain/ + pyyaml + stdlib only.
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import yaml

from ..domain.exceptions import ConfigError
from ..domain.models import (
    MasterEnvelope,
    MasterEnvelopeMeta,
    MasterExperience,
)

# ── Legacy detection ──────────────────────────────────────────────────────────


def _is_bare_master(data: dict) -> bool:
    """Return True if *data* looks like a bare ``MasterExperience`` dict (no envelope)."""
    return "master_experience" not in data and any(
        k in data for k in ("experiences", "personal", "skills", "projects", "education")
    )


def _wrap_legacy(data: dict) -> MasterEnvelope:
    """Wrap a bare ``MasterExperience`` dict into a ``MasterEnvelope``.

    All facts receive ``imported`` provenance (the legacy default).
    """
    try:
        master = MasterExperience.model_validate(data)
    except Exception as exc:
        raise ConfigError(f"Failed to validate legacy master experience: {exc}") from exc

    prov: dict[str, str] = {}
    for exp in master.experiences:
        for key in ("company", "role", "date", "priority", "keywords"):
            prov[f"experience:{exp.id}:{key}"] = "imported"
        for i in range(len(exp.bullets)):
            prov[f"experience:{exp.id}:bullet:{i}"] = "imported"
    if master.personal:
        for key in ("name", "location", "email", "phone", "linkedin", "github", "portfolio"):
            val = getattr(master.personal, key, None)
            if val is not None:
                prov[f"identity:{key}"] = "imported"
    if master.skills:
        for cat, skills in master.skills.items():
            for skill in skills:
                prov[f"skills:{cat}:{skill}"] = "imported"
    if master.projects:
        for proj in master.projects:
            for i in range(len(proj.bullets)):
                prov[f"project:{proj.name}:bullet:{i}"] = "imported"
    if master.education:
        for edu in master.education:
            prov[f"education:{edu.institution}:date"] = "imported"

    return MasterEnvelope(
        metadata=MasterEnvelopeMeta(version="1.0", created=_utc_now_iso()),
        provenance=prov,
        master_experience=master,
    )


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


# ── Public API ────────────────────────────────────────────────────────────────


def load_master_envelope(path: Path) -> MasterEnvelope:
    """Load a ``MasterEnvelope`` from *path*.

    Accepts both envelope format (``master_experience: ...``) and legacy
    bare-YAML (``experiences: [...]``).  Legacy files are wrapped with
    ``imported`` provenance.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"Failed to read master YAML {path}: {exc}") from exc

    suffix = path.suffix.lower()
    try:
        if suffix in (".yaml", ".yml"):
            data = yaml.safe_load(text)
        elif suffix == ".json":
            data = json.loads(text)
        else:
            raise ConfigError(f"Unsupported format: {suffix!r} (expected .yaml or .json)")
    except ConfigError:
        raise
    except Exception as exc:
        raise ConfigError(f"Failed to parse {path}: {exc}") from exc

    if not isinstance(data, dict) or not data:
        raise ConfigError(f"Empty or invalid master YAML: {path}")

    try:
        if _is_bare_master(data):
            return _wrap_legacy(data)
        return MasterEnvelope.model_validate(data)
    except Exception as exc:
        raise ConfigError(f"Failed to validate master YAML {path}: {exc}") from exc


def save_master_envelope(envelope: MasterEnvelope, path: Path) -> None:
    """Write *envelope* to *path* atomically (tmp + rename).

    Raises ``ConfigError`` on failure.
    """
    data = envelope.model_dump()
    suffix = path.suffix.lower()

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Atomic write: tmp file in same directory, then os.replace
        fd, tmp_path = tempfile.mkstemp(
            suffix=suffix or ".yaml",
            dir=str(path.parent),
            prefix=".master_yaml_tmp_",
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                if suffix in (".yaml", ".yml"):
                    yaml.dump(data, f, default_flow_style=False, allow_unicode=True)
                elif suffix == ".json":
                    json.dump(data, f, indent=2)
                else:
                    raise ConfigError(f"Unsupported format: {suffix!r}")
            os.replace(tmp_path, path)
        except BaseException:
            # Clean up on any failure
            with open(os.devnull, "w") as _:
                pass
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise
    except ConfigError:
        raise
    except Exception as exc:
        raise ConfigError(f"Failed to save master YAML {path}: {exc}") from exc


def migrate_legacy_markdown(md_path: Path, yaml_path: Path) -> MasterEnvelope:
    """Read a legacy ``skills/01-candidate-profile.md`` and write ``data/master.yaml``.

    Returns the created envelope.  The markdown file is left untouched.
    """
    from .profile_loader import load_profile

    profile = load_profile(md_path)
    envelope = MasterEnvelope(
        metadata=MasterEnvelopeMeta(
            version="1.0",
            created=_utc_now_iso(),
            updated=_utc_now_iso(),
            framework_version=profile.framework_version,
        ),
        provenance={fact.path: fact.source for fact in profile.facts},
        master_experience=profile.master,
        # CandidateProfile-level fields
        certifications=[{"title": c.title, "details": c.details, "source": c.source} for c in profile.certifications],
        publications=[{"title": c.title, "details": c.details, "source": c.source} for c in profile.publications],
        awards=[{"title": c.title, "details": c.details, "source": c.source} for c in profile.awards],
        behavioral_profile_ref=profile.behavioral_profile_ref,
        behavioral_notes=profile.behavioral_notes,
        career_goals=profile.career_goals,
        target_sectors=profile.target_sectors,
        deal_breakers=profile.deal_breakers,
        identity_extra=profile.identity_extra,
    )
    save_master_envelope(envelope, yaml_path)
    return envelope
