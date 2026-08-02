"""Loader — reads master experience and config from disk.

Primary path: `skills/01-candidate-profile.md` (single source of truth).
`load_master` on a `.md` path delegates to `profile_loader`, which parses the
markdown and generates a validated `MasterExperience` at load time — no separate
`data/master.yaml` to maintain.

Legacy path: `.yaml` / `.json` files are still accepted so existing configs and
tests keep working.

Dependency rule: domain/ + profile_loader + pyyaml + stdlib.
"""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from ..domain.exceptions import ConfigError
from ..domain.models import MasterExperience, TailoredConfig
from . import profile_loader

_SKILLS_DIR = Path(__file__).resolve().parent.parent.parent / "skills"
_DEFAULT_PROFILE = _SKILLS_DIR / "01-candidate-profile.md"


def default_profile_path() -> Path:
    """Return the canonical candidate-profile path (single source of truth)."""
    return _DEFAULT_PROFILE


def load_master(path: Path) -> MasterExperience:
    """Load a MasterExperience from a markdown profile or YAML/JSON file.

    - `.md` profile → parsed by `profile_loader` (generates MasterExperience).
    - `.yaml` / `.json` → legacy YAML/JSON parsing.

    Raises:
        ConfigError: if the file cannot be parsed or fails schema validation.
    """
    if path.suffix.lower() == ".md":
        return profile_loader.load_profile(path).master
    try:
        data = _read_file(path)
        return MasterExperience.model_validate(data)
    except Exception as exc:
        raise ConfigError(f"Failed to load master experience from {path}: {exc}") from exc


def load_config(path: Path) -> TailoredConfig:
    """Parse a YAML or JSON file into a validated TailoredConfig.

    Raises:
        ConfigError: if the file cannot be parsed or fails schema validation.
    """
    try:
        data = _read_file(path)
        return TailoredConfig.model_validate(data)
    except Exception as exc:
        raise ConfigError(f"Failed to load config from {path}: {exc}") from exc


def save_master(master: MasterExperience, path: Path) -> None:
    """Save master experience to a YAML/JSON file.

    Markdown profiles are the single source of truth and must not be overwritten
    here — use `cv-typist profile-edit` or `profile_loader.save_profile` instead.

    Raises:
        ConfigError: if the file cannot be written, or if the target is a `.md`
            profile (the write-back path for markdown is the profile editor).
    """
    if path.suffix.lower() == ".md":
        raise ConfigError(
            f"{path} is a candidate-profile markdown file (the single source of truth). "
            "Edit it with `cv-typist profile-edit` instead of save_master."
        )
    try:
        data = master.model_dump()
        suffix = path.suffix.lower()
        if suffix in (".yaml", ".yml"):
            with open(path, "w", encoding="utf-8") as f:
                yaml.dump(data, f, default_flow_style=False, allow_unicode=True)
        elif suffix == ".json":
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        else:
            raise ConfigError(f"Unsupported file format: {suffix!r} (expected .yaml or .json)")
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
