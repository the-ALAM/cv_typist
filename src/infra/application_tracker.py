"""ApplicationTracker — immutable per-application archives + CSV tracker.

File layout (default root ``documents/``)::

    documents/
        job_search_tracker.csv
        applications/{company}_{role}/
            cv.pdf
            cover_letter.pdf
            job_posting.txt
            evaluation.md      # structured YAML dump of JobEvaluation
            outcome.md         # YAML frontmatter + narrative

The tracker CSV is a plain table with one row per application. Both the
archives and the tracker are user-owned private data: they are gitignored and
never synced externally.

Dependency rule: domain/ + stdlib (csv, yaml, shutil) + pypdf only.
"""

from __future__ import annotations

import csv
import logging
import shutil
from datetime import date
from pathlib import Path

import yaml

from ..domain.application import (
    ApplicationRecord,
    ApplicationStatus,
    ArchiveLayout,
    OutcomeEvent,
    slugify,
)
from ..domain.evaluation import JobEvaluation
from ..infra.ingestion import extract_text_from_pdf

logger = logging.getLogger(__name__)

TRACKER_COLUMNS = [
    "company",
    "role",
    "status",
    "date_applied",
    "fit_score",
    "evaluation_verdict",
    "outcome",
    "follow_up_date",
    "notes",
]


def _to_iso(value: date | None) -> str:
    return value.isoformat() if value is not None else ""


def _parse_iso(value: str) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _parse_float(value: str) -> float | None:
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        return None


class ApplicationTracker:
    """Owns the archive directory tree and the ``job_search_tracker.csv`` file."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.archives_dir = self.root / "applications"
        self.tracker_path = self.root / "job_search_tracker.csv"

    # ── archive layout ──────────────────────────────────────────────────────

    def layout(self, company: str, role: str) -> ArchiveLayout:
        """Return the archive directory paths for one application."""
        archive_dir = self.archives_dir / f"{slugify(company)}_{slugify(role)}"
        return ArchiveLayout(
            dir=archive_dir,
            cv_pdf=archive_dir / "cv.pdf",
            cover_letter_pdf=archive_dir / "cover_letter.pdf",
            job_posting=archive_dir / "job_posting.txt",
            evaluation_md=archive_dir / "evaluation.md",
            outcome_md=archive_dir / "outcome.md",
        )

    def archive_exists(self, company: str, role: str) -> bool:
        return self.layout(company, role).dir.is_dir()

    # ── CSV tracker ─────────────────────────────────────────────────────────

    def read_records(self) -> list[ApplicationRecord]:
        """Parse all rows from the tracker CSV (empty list if absent)."""
        if not self.tracker_path.exists():
            return []
        with self.tracker_path.open("r", newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            if reader.fieldnames is None:
                return []
            records: list[ApplicationRecord] = []
            for row in reader:
                record = self._row_to_record(row)
                if record is not None:
                    records.append(record)
            return records

    def find(self, company: str, role: str) -> ApplicationRecord | None:
        for record in self.read_records():
            if record.company == company and record.role == role:
                return record
        return None

    def upsert(self, record: ApplicationRecord) -> None:
        """Insert or replace the row for (company, role), preserving others."""
        records = self.read_records()
        index = self._index_of(records, record.company, record.role)
        if index is None:
            records.append(record)
        else:
            records[index] = record
        self._write_records(records)

    def apply_outcome(self, event: OutcomeEvent) -> ApplicationRecord:
        """Merge an OutcomeEvent into the tracker (upsert) and return the row."""
        record = self.find(event.company, event.role) or ApplicationRecord(
            company=event.company, role=event.role
        )
        record = record.model_copy(
            update={
                "status": event.status,
                "outcome": event.notes or record.outcome,
                "notes": record.notes + self._outcome_notes(event),
            }
        )
        if record.date_applied is None:
            record = record.model_copy(update={"date_applied": event.occurred_on})
        self.upsert(record)
        return record

    @staticmethod
    def _outcome_notes(event: OutcomeEvent) -> list[str]:
        stamp = event.occurred_on.isoformat()
        note = f"{stamp}: outcome={event.status.value}"
        if event.notes:
            note += f" — {event.notes}"
        return [note]

    # ── writing helpers ─────────────────────────────────────────────────────

    def _write_records(self, records: list[ApplicationRecord]) -> None:
        self.tracker_path.parent.mkdir(parents=True, exist_ok=True)
        with self.tracker_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=TRACKER_COLUMNS)
            writer.writeheader()
            for record in sorted(records, key=lambda r: (r.company, r.role)):
                writer.writerow(self._record_to_row(record))

    def _record_to_row(self, record: ApplicationRecord) -> dict[str, str]:
        return {
            "company": record.company,
            "role": record.role,
            "status": record.status.value,
            "date_applied": _to_iso(record.date_applied),
            "fit_score": _fmt_float(record.fit_score),
            "evaluation_verdict": record.evaluation_verdict or "",
            "outcome": record.outcome or "",
            "follow_up_date": _to_iso(record.follow_up_date),
            "notes": _join_notes(record.notes),
        }

    @staticmethod
    def _row_to_record(row: dict[str, str]) -> ApplicationRecord | None:
        company = (row.get("company") or "").strip()
        role = (row.get("role") or "").strip()
        if not company or not role:
            return None
        status = row.get("status") or ApplicationStatus.OPEN.value
        try:
            status_enum = ApplicationStatus(status)
        except ValueError:
            status_enum = ApplicationStatus.OPEN
        return ApplicationRecord(
            company=company,
            role=role,
            status=status_enum,
            date_applied=_parse_iso(row.get("date_applied") or ""),
            fit_score=_parse_float(row.get("fit_score") or ""),
            evaluation_verdict=row.get("evaluation_verdict") or None,
            outcome=row.get("outcome") or None,
            follow_up_date=_parse_iso(row.get("follow_up_date") or ""),
            notes=_split_notes(row.get("notes") or ""),
        )

    @staticmethod
    def _index_of(records: list[ApplicationRecord], company: str, role: str) -> int | None:
        for i, record in enumerate(records):
            if record.company == company and record.role == role:
                return i
        return None


def _fmt_float(value: float | None) -> str:
    if value is None:
        return ""
    return f"{value:.0f}" if float(value).is_integer() else f"{value:.1f}"


_NOTES_SEPARATOR = "\n"


def _join_notes(notes: list[str]) -> str:
    return _NOTES_SEPARATOR.join(notes)


def _split_notes(text: str) -> list[str]:
    return [line for line in text.split(_NOTES_SEPARATOR) if line]


# ── archive write helpers ──────────────────────────────────────────────────────


def archive_document(
    tracker: ApplicationTracker,
    *,
    company: str,
    role: str,
    cv_pdf: Path | None = None,
    cover_letter_pdf: Path | None = None,
    job_posting: Path | None = None,
    evaluation: JobEvaluation | None = None,
    evaluation_md: Path | None = None,
) -> ArchiveLayout:
    """Copy submitted documents into the immutable archive.

    Only the artifacts actually provided are written; the archive directory is
    created on demand. ``evaluation_md`` (a YAML dump) wins over ``evaluation``.
    """
    layout = tracker.layout(company, role)
    layout.dir.mkdir(parents=True, exist_ok=True)

    _copy_if_exists(cv_pdf, layout.cv_pdf)
    _copy_if_exists(cover_letter_pdf, layout.cover_letter_pdf)
    _copy_if_exists(job_posting, layout.job_posting)

    if evaluation_md is not None and evaluation_md.exists():
        shutil.copyfile(evaluation_md, layout.evaluation_md)
    elif evaluation is not None:
        layout.evaluation_md.write_text(evaluation_to_yaml(evaluation), encoding="utf-8")

    return layout


def _copy_if_exists(source: Path | None, dest: Path) -> None:
    if source is not None and source.exists():
        shutil.copyfile(source, dest)


def evaluation_to_yaml(evaluation: JobEvaluation) -> str:
    """Serialize a JobEvaluation to the structured YAML stored as evaluation.md."""
    data = evaluation.model_dump(mode="json")
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def load_evaluation_from_yaml(path: Path) -> JobEvaluation | None:
    """Parse evaluation.md back into a JobEvaluation (None on failure)."""
    if not path.exists():
        return None
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return JobEvaluation.model_validate(data) if isinstance(data, dict) else None
    except Exception as exc:
        logger.warning("Failed to parse evaluation.md %s: %s", path, exc)
        return None


def extract_archived_cv_text(layout: ArchiveLayout) -> str:
    """Extract the submitted CV's text layer from the archived cv.pdf.

    Used exclusively to ground deterministic follow-up claims in what was
    actually submitted — never to fabricate new facts.
    """
    if not layout.cv_pdf.exists():
        return ""
    try:
        return extract_text_from_pdf(str(layout.cv_pdf))
    except Exception as exc:
        logger.warning("Failed to extract archived CV text %s: %s", layout.cv_pdf, exc)
        return ""


def write_outcome_md(layout: ArchiveLayout, record: ApplicationRecord) -> Path:
    """Write outcome.md (YAML frontmatter + narrative) and return its path."""
    frontmatter = {
        "company": record.company,
        "role": record.role,
        "status": record.status.value,
        "date_applied": _to_iso(record.date_applied),
        "fit_score": record.fit_score,
        "evaluation_verdict": record.evaluation_verdict,
        "outcome": record.outcome,
        "follow_up_date": _to_iso(record.follow_up_date),
        "follow_up_count": record.follow_up_count(),
    }
    yaml_block = yaml.safe_dump(
        frontmatter, sort_keys=False, allow_unicode=True, default_flow_style=False
    ).strip()
    narrative = _build_narrative(record)
    content = f"---\n{yaml_block}\n---\n\n## Timeline\n{narrative}"
    layout.dir.mkdir(parents=True, exist_ok=True)
    layout.outcome_md.write_text(content, encoding="utf-8")
    return layout.outcome_md


def _build_narrative(record: ApplicationRecord) -> str:
    lines: list[str] = []
    for note in record.notes:
        lines.append(f"- {note}")
    return "\n".join(lines) if lines else "- (no recorded events)"
