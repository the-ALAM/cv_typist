"""Transport-neutral feedback recording and confirmed candidate correction flow."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from ..domain.feedback import (
    AuditMetadata,
    CandidateCorrection,
    CorrectionPreview,
    FeedbackEvent,
    FeedbackOutcome,
    FeedbackSource,
    StoredFeedbackEvent,
    SystemQualityEvent,
)
from ..domain.services.master_profile_service import MasterProfileService
from ..infra.master_yaml import load_master_envelope, save_master_envelope
from .storage import JsonlFeedbackStore


class CorrectionDecision(StrEnum):
    """Explicit user decision for a previously rendered correction preview."""

    CONFIRM = "confirm"
    REJECT = "reject"


class FeedbackService:
    """Record immutable feedback and gate canonical fact corrections."""

    def __init__(
        self,
        store: JsonlFeedbackStore,
        master_path: Path,
        profile_service: MasterProfileService,
    ) -> None:
        self._store = store
        self._master_path = master_path
        self._profile_service = profile_service

    def record_event(self, event: StoredFeedbackEvent) -> StoredFeedbackEvent:
        """Validate the run reference and append a candidate or quality event."""
        return self._store.append(event)

    def record_system_quality(
        self,
        event: SystemQualityEvent,
    ) -> SystemQualityEvent:
        """Append an evaluation-only signal through the structurally separate type."""
        self._store.append(event)
        return event

    @staticmethod
    def preview_correction(correction: CandidateCorrection) -> CorrectionPreview:
        """Build the structured view that must be shown before a decision."""
        return CorrectionPreview(
            correction=correction,
            rendered_before=f"{correction.fact_path}: {correction.current_value}",
            rendered_after=f"{correction.fact_path}: {correction.proposed_value}",
        )

    def record_correction(
        self,
        *,
        run_id: str,
        preview: CorrectionPreview,
        decision: CorrectionDecision,
        source: FeedbackSource,
        actor: str,
        audit: AuditMetadata | None = None,
    ) -> FeedbackEvent:
        """Apply only an explicitly confirmed correction, then append its audit event."""
        outcome = (
            FeedbackOutcome.EDITED
            if decision is CorrectionDecision.CONFIRM
            else FeedbackOutcome.REJECTED
        )
        event = FeedbackEvent(
            run_id=run_id,
            outcome=outcome,
            target_path=preview.correction.fact_path,
            correction=preview.correction,
            confirmed=decision is CorrectionDecision.CONFIRM,
            source=source,
            actor=actor,
            audit=audit or {},
        )
        self._store.validate_reference(event)
        if decision is CorrectionDecision.CONFIRM:
            envelope = load_master_envelope(self._master_path)
            updated = self._profile_service.apply_candidate_correction(
                envelope,
                preview.correction,
                actor=actor,
                audit={**event.audit, "feedback_event_id": str(event.id), "run_id": run_id},
            )
            save_master_envelope(updated, self._master_path)
        return self._store.append(event)


__all__ = ["CorrectionDecision", "FeedbackService"]
