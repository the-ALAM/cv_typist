"""Integrity-checked version registry with append-only promotion audit records."""
# Registry persistence and transaction recovery remain together to preserve atomic semantics.

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


class VersionKind(StrEnum):
    SKILL = "skill"
    PROMPT = "prompt"
    CONFIG = "config"
    CODE = "code"


class InterruptedPromotionError(RuntimeError):
    """Registry integrity failed or an unfinished promotion was detected."""


class VersionRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    kind: VersionKind
    path: str
    version: int = Field(ge=1)
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    created_at: datetime
    active: bool


class PromotionIntent(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    old_version_id: str
    kind: VersionKind
    path: str
    new_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    approved_by: str
    evidence: tuple[str, ...]
    created_at: datetime


class AuditEntry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    action: Literal["promotion_intent", "promotion", "rollback"]
    created_at: datetime
    old_version_id: str | None = None
    new_version_id: str | None = None
    old_hash: str | None = None
    new_hash: str | None = None
    approved_by: str | None = None
    evidence: tuple[str, ...] = ()
    reason: str | None = None


class _RegistryDocument(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1.0"] = "1.0"
    versions: tuple[VersionRecord, ...] = ()
    pending: PromotionIntent | None = None
    integrity: str = Field(pattern=r"^[0-9a-f]{64}$")


class VersionRegistry:
    """File-backed active-version registry; mutation is its documented purpose."""

    def __init__(self, path: Path = Path("output/evals/versions.json")) -> None:
        self._path = path
        self._audit_path = path.with_suffix(".audit.jsonl")
        self._versions: list[VersionRecord] = []
        self._pending: PromotionIntent | None = None
        self._load()

    def register(self, kind: VersionKind, path: str, content_hash: str) -> VersionRecord:
        """Register a version and make it active when it is the first for its target."""
        existing = [item for item in self._versions if item.kind is kind and item.path == path]
        active = not existing
        record = VersionRecord(
            id=f"{kind.value}-{uuid4().hex}",
            kind=kind,
            path=path,
            version=max((item.version for item in existing), default=0) + 1,
            content_hash=content_hash,
            created_at=datetime.now(UTC),
            active=active,
        )
        self._versions.append(record)
        self._write()
        return record

    def active_version(self, kind: VersionKind, path: str) -> VersionRecord | None:
        return next(
            (
                item
                for item in self._versions
                if item.kind is kind and item.path == path and item.active
            ),
            None,
        )

    def list_versions(
        self, kind: VersionKind | None = None, path: str | None = None
    ) -> tuple[VersionRecord, ...]:
        return tuple(
            item
            for item in self._versions
            if (kind is None or item.kind is kind) and (path is None or item.path == path)
        )

    def begin_promotion(
        self, old_version: VersionRecord, new_hash: str, approved_by: str, evidence: tuple[str, ...]
    ) -> PromotionIntent:
        intent = PromotionIntent(
            id=f"intent-{uuid4().hex}",
            old_version_id=old_version.id,
            kind=old_version.kind,
            path=old_version.path,
            new_hash=new_hash,
            approved_by=approved_by,
            evidence=evidence,
            created_at=datetime.now(UTC),
        )
        self._pending = intent
        self._write()
        self._append_audit(
            AuditEntry(
                action="promotion_intent",
                created_at=intent.created_at,
                old_version_id=old_version.id,
                old_hash=old_version.content_hash,
                new_hash=new_hash,
                approved_by=approved_by,
                evidence=evidence,
            )
        )
        return intent

    def finalize_promotion(self, intent: PromotionIntent) -> VersionRecord:
        """Flip active metadata, append final audit, then clear the durable intent."""
        if self._pending != intent:
            raise InterruptedPromotionError("promotion intent is missing or differs")
        old = self._by_id(intent.old_version_id)
        new = self.register(intent.kind, intent.path, intent.new_hash)
        self._set_active(intent.kind, intent.path, new.id)
        self._append_audit(
            AuditEntry(
                action="promotion",
                created_at=datetime.now(UTC),
                old_version_id=old.id,
                new_version_id=new.id,
                old_hash=old.content_hash,
                new_hash=new.content_hash,
                approved_by=intent.approved_by,
                evidence=intent.evidence,
            )
        )
        self._pending = None
        self._write()
        return self._by_id(new.id)

    def record_promotion(
        self,
        old_version: VersionRecord,
        new_version: VersionRecord,
        approved_by: str,
        evidence: tuple[str, ...],
    ) -> None:
        self._append_audit(
            AuditEntry(
                action="promotion",
                created_at=datetime.now(UTC),
                old_version_id=old_version.id,
                new_version_id=new_version.id,
                old_hash=old_version.content_hash,
                new_hash=new_version.content_hash,
                approved_by=approved_by,
                evidence=evidence,
            )
        )

    def record_rollback(
        self, from_version: VersionRecord, to_version: VersionRecord, reason: str
    ) -> None:
        self._append_audit(
            AuditEntry(
                action="rollback",
                created_at=datetime.now(UTC),
                old_version_id=from_version.id,
                new_version_id=to_version.id,
                old_hash=from_version.content_hash,
                new_hash=to_version.content_hash,
                reason=reason,
            )
        )

    def rollback(self, version_id: str, reason: str) -> VersionRecord:
        source = self._by_id(version_id)
        active = self.active_version(source.kind, source.path)
        if active is not None and active.id != source.id:
            return active
        candidates = [
            item
            for item in self._versions
            if item.kind is source.kind
            and item.path == source.path
            and item.version < source.version
        ]
        if not candidates:
            return source
        restored = max(candidates, key=lambda item: item.version)
        self._set_active(source.kind, source.path, restored.id)
        result = self._by_id(restored.id)
        self.record_rollback(source, result, reason)
        return result

    def current_active_versions(self) -> dict[str, str]:
        return {
            f"{item.kind.value}:{item.path}": item.content_hash
            for item in self._versions
            if item.active
        }

    def assert_consistent(self) -> None:
        if self._pending is not None:
            raise InterruptedPromotionError(
                f"interrupted promotion {self._pending.id}; old version remains active"
            )

    def audit_entries(self) -> tuple[AuditEntry, ...]:
        if not self._audit_path.exists():
            return ()
        return tuple(
            AuditEntry.model_validate_json(line)
            for line in self._audit_path.read_text(encoding="utf-8").splitlines()
            if line
        )

    def _by_id(self, version_id: str) -> VersionRecord:
        record = next((item for item in self._versions if item.id == version_id), None)
        if record is None:
            raise InterruptedPromotionError(f"unknown version {version_id}")
        return record

    def _set_active(self, kind: VersionKind, path: str, version_id: str) -> None:
        self._versions = [
            item.model_copy(update={"active": item.id == version_id})
            if item.kind is kind and item.path == path
            else item
            for item in self._versions
        ]
        self._write()

    def _load(self) -> None:
        if not self._path.exists():
            return
        document = _RegistryDocument.model_validate_json(self._path.read_text(encoding="utf-8"))
        expected = self._integrity(document.versions, document.pending)
        if document.integrity != expected:
            raise InterruptedPromotionError("version registry integrity check failed")
        self._versions = list(document.versions)
        self._pending = document.pending
        if self._pending is not None:
            old = self._by_id(self._pending.old_version_id)
            self._versions = [
                item.model_copy(update={"active": item.id == old.id})
                if item.kind is old.kind and item.path == old.path
                else item
                for item in self._versions
            ]

    def _write(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        versions = tuple(self._versions)
        document = _RegistryDocument(
            versions=versions,
            pending=self._pending,
            integrity=self._integrity(versions, self._pending),
        )
        temporary = self._path.with_suffix(".tmp")
        temporary.write_text(document.model_dump_json(indent=2) + "\n", encoding="utf-8")
        temporary.replace(self._path)

    def _append_audit(self, entry: AuditEntry) -> None:
        self._audit_path.parent.mkdir(parents=True, exist_ok=True)
        with self._audit_path.open("a", encoding="utf-8") as stream:
            stream.write(entry.model_dump_json() + "\n")

    @staticmethod
    def _integrity(versions: tuple[VersionRecord, ...], pending: PromotionIntent | None) -> str:
        payload = json.dumps(
            {
                "versions": [item.model_dump(mode="json") for item in versions],
                "pending": pending.model_dump(mode="json") if pending else None,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode()).hexdigest()


__all__ = [
    "AuditEntry",
    "InterruptedPromotionError",
    "PromotionIntent",
    "VersionKind",
    "VersionRecord",
    "VersionRegistry",
]
