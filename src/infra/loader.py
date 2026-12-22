"""Loader — reads master experience and config from disk.

Primary path: ``data/master.yaml`` (the sole editable, canonical candidate-facts
source, wrapped in a ``MasterEnvelope`` carrying metadata + provenance).

Legacy paths still supported:
  - ``.yaml`` / ``.json`` bare ``MasterExperience`` files → loaded with
    ``imported`` provenance (backward-compatible).
  - ``.md`` profile files → parsed by ``profile_loader`` with a deprecation
    warning; callers should migrate to the YAML envelope.

Dependency rule: domain/ + profile_loader + master_yaml + pyyaml + stdlib.
"""

from __future__ import annotations

import json
import logging
import warnings
from pathlib import Path

import yaml

from ..domain.exceptions import ConfigError
from ..domain.models import MasterExperience, TailoredConfig
from . import master_yaml, profile_loader
from .telemetry import log_event, log_file_loaded

logger = logging.getLogger(__name__)

_DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"
_SKILLS_DIR = Path(__file__).resolve().parent.parent.parent / "skills"

_DEFAULT_MASTER_YAML = _DATA_DIR / "master.yaml"
_DEFAULT_PROFILE_MD = _SKILLS_DIR / "01-candidate-profile.md"


def default_master_path() -> Path:
    """Return the canonical ``data/master.yaml`` path."""
    return _DEFAULT_MASTER_YAML


def default_profile_path() -> Path:
    """Return the legacy ``skills/01-candidate-profile.md`` path.

    .. deprecated::
        Use :func:`default_master_path` instead.  The markdown profile is a
        generated read-only view, not the source of truth.
    """
    return _DEFAULT_PROFILE_MD


def load_master(path: Path) -> MasterExperience:
    """Load a MasterExperience from the canonical YAML envelope or legacy files.

    Resolution order:
      1. ``data/master.yaml`` (envelope or bare YAML) → ``MasterExperience``
      2. ``.md`` profile → parsed by ``profile_loader`` (deprecated, emits warning)
      3. Any other ``.yaml`` / ``.json`` → legacy bare ``MasterExperience``

    Raises:
        ConfigError: if the file cannot be parsed or fails schema validation.
    """
    suffix = path.suffix.lower()
    master: MasterExperience

    try:
        # Envelope YAML (primary path)
        if suffix in (".yaml", ".yml", ".json"):
            try:
                envelope = master_yaml.load_master_envelope(path)
                master = envelope.master_experience
            except ConfigError as envelope_exc:
                # If it's not an envelope, try bare MasterExperience (legacy fixtures)
                try:
                    data = _read_file(path)
                    master = MasterExperience.model_validate(data)
                except Exception:
                    # Re-raise the original envelope error (not the bare-YAML fallback error)
                    raise envelope_exc from envelope_exc

        # Deprecated markdown path
        elif suffix == ".md":
            warnings.warn(
                f"Loading candidate facts from {path} (Markdown) is deprecated. "
                "Migrate to data/master.yaml. The markdown profile is now a "
                "generated read-only view, not the source of truth.",
                DeprecationWarning,
                stacklevel=2,
            )
            logger.info("Deprecated: loading master from markdown %s", path)
            master = profile_loader.load_profile(path).master
        else:
            raise ConfigError(
                f"Unsupported file format: {suffix!r} (expected .yaml, .json, or .md)"
            )
    except Exception as exc:
        log_event(
            logger,
            logging.WARNING,
            "file_load_failed",
            "Failed to load master profile",
            kind="master_profile",
            path=str(path),
            error_type=type(exc).__name__,
            error=str(exc)[:500],
        )
        raise

    log_file_loaded(
        logger,
        "master_profile",
        path,
        format=suffix,
        experiences=len(master.experiences),
        skills_categories=len(master.skills or {}),
        projects=len(master.projects or []),
        education=len(master.education or []),
        personal_present=master.personal is not None,
    )
    return master


def load_config(path: Path) -> TailoredConfig:
    """Parse a YAML or JSON file into a validated TailoredConfig.

    Raises:
        ConfigError: if the file cannot be parsed or fails schema validation.
    """
    try:
        data = _read_file(path)
        config = TailoredConfig.model_validate(data)
    except Exception as exc:
        log_event(
            logger,
            logging.WARNING,
            "file_load_failed",
            "Failed to load config",
            kind="config",
            path=str(path),
            error_type=type(exc).__name__,
            error=str(exc)[:500],
        )
        raise ConfigError(f"Failed to load config from {path}: {exc}") from exc

    log_file_loaded(
        logger,
        "config",
        path,
        max_pages=config.max_pages,
        active_template=config.active_template,
        generate_summary=config.generate_summary,
        generate_cover_letter=config.generate_cover_letter,
        gap_report=config.gap_report,
        allow_rephrasing=config.allow_rephrasing,
        consolidated_drafting=config.consolidated_drafting,
    )
    return config


def save_master(master: MasterExperience, path: Path) -> None:
    """Save master experience to a YAML/JSON file.

    For the canonical ``data/master.yaml`` path, this wraps in a full envelope
    with metadata and ``imported`` provenance for any facts present.
    For legacy paths, writes bare YAML.

    Raises:
        ConfigError: if the file cannot be written, or if the target is a ``.md``
            profile (the write-back path for markdown is the profile editor).
    """
    if path.suffix.lower() == ".md":
        raise ConfigError(
            f"{path} is a candidate-profile markdown file (deprecated source of truth). "
            "Use `cv-typist profile-edit` or edit data/master.yaml instead."
        )
    suffix = path.suffix.lower()
    if suffix not in (".yaml", ".yml", ".json"):
        raise ConfigError(f"Unsupported file format: {suffix!r} (expected .yaml or .json)")

    try:
        if path.exists():
            envelope = master_yaml.load_master_envelope(path)
            envelope = envelope.model_copy(update={"master_experience": master})
        else:
            envelope = master_yaml._wrap_legacy(master.model_dump())
        master_yaml.save_master_envelope(envelope, path)
    except Exception as exc:
        raise ConfigError(f"Failed to save master experience to {path}: {exc}") from exc


def save_config(config: TailoredConfig, path: Path) -> None:
    """Save a TailoredConfig to a YAML/JSON file.

    Raises:
        ConfigError: if the file cannot be written, or the format is unsupported.
    """
    try:
        data = config.model_dump(exclude_none=True)
        suffix = path.suffix.lower()
        if suffix in (".yaml", ".yml"):
            with open(path, "w", encoding="utf-8") as f:
                yaml.dump(data, f, default_flow_style=False, allow_unicode=True)
        elif suffix == ".json":
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        else:
            raise ConfigError(f"Unsupported file format: {suffix!r} (expected .yaml or .json)")
    except ConfigError:
        raise
    except Exception as exc:
        raise ConfigError(f"Failed to save config to {path}: {exc}") from exc


def _read_file(path: Path) -> dict:
    """Read YAML or JSON file; return parsed dict."""
    suffix = path.suffix.lower()
    text = path.read_text(encoding="utf-8")
    if suffix in (".yaml", ".yml"):
        return yaml.safe_load(text)
    if suffix == ".json":
        return json.loads(text)
    raise ConfigError(f"Unsupported file format: {suffix!r} (expected .yaml or .json)")
