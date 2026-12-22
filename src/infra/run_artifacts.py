"""RunArtifactWriter — atomic timestamped generation packages.

Every CLI/API/Telegram generation produces ``output/runs/<UTC ts>Z_<run id>/``
through this one writer: CV PDF, requested companions, human-readable
reports, and a reproducibility manifest. The run directory is built under a
same-filesystem temporary directory and atomically renamed at finalization,
so consumers never observe a half-written run.

Security posture:
- The manifest is a typed allowlisted model (``GenerationRun``): unknown
  fields cannot leak into it because nothing arbitrary is serialized.
- Credentials, raw prompts, and full profile snapshots are never written.
  The master profile is hashed, not copied (hashing the canonical YAML bytes
  the caller already loaded).
- JD text is persisted (it is the run's input, needed for reproducibility)
  but rendered into Markdown reports only after escaping.

Dependency rule: domain/ + stdlib only.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path

from ..domain.exceptions import ConfigError
from ..domain.models import GapReport, GenerationArtifact
from ..domain.run import (
    GenerationRun,
    OutputRecord,
    RunPackage,
    RunStatus,
    utc_now_compact,
    utc_now_iso,
)

MANIFEST_NAME = "generation_manifest.json"
_SCHEMA_VERSION = "1.0"


class ArtifactWriteError(ConfigError):
    """The primary CV artifact could not be written."""


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


_MD_ESCAPE_RE = re.compile(r"([\\`*_{}\[\]()#+!|<>])")


def _md_escape(text: str) -> str:
    """Escape untrusted text for safe inline use in Markdown reports."""
    return _MD_ESCAPE_RE.sub(r"\\\1", text)


def render_gap_report_md(report: GapReport) -> str:
    """Deterministically render a GapReport as Markdown.

    Groups by status (matched/partial/unmatched), preserves evidence
    references, escapes untrusted requirement text, and keeps only the
    structured suggestions already present on the report.
    """
    lines = ["# Gap Report", ""]
    lines.append(f"**Overall match: {report.overall_match_pct:.0f}%**")
    lines.append("")

    groups: dict[str, list] = {"matched": [], "partial": [], "unmatched": []}
    for item in report.items:
        groups.setdefault(item.status, []).append(item)

    titles = {
        "matched": "## Matched requirements",
        "partial": "## Partial matches",
        "unmatched": "## Unmatched requirements",
    }
    for status in ("matched", "partial", "unmatched"):
        items = groups.get(status, [])
        if not items:
            continue
        lines.append(titles[status])
        lines.append("")
        for item in items:
            req = _md_escape(item.requirement)
            evidence = f" — evidence: {_md_escape(item.evidence)}" if item.evidence else ""
            if item.evidence_ids:
                ids = ", ".join(_md_escape(eid) for eid in item.evidence_ids)
                evidence += f" (evidence_ids: {ids})"
            lines.append(f"- **[{status}]** {req}{evidence}")
            if item.suggestion:
                lines.append(f"  - Suggestion: {_md_escape(item.suggestion)}")
        lines.append("")

    if not any(groups.values()):
        lines.append("_No gap items recorded._")
        lines.append("")

    return "\n".join(lines)


def render_review_report_md(artifact: GenerationArtifact) -> str:
    """Deterministically render reviewer feedback as Markdown."""
    lines = ["# Review Report", ""]
    feedback = artifact.review_feedback
    if feedback is None:
        lines.append("_No review feedback recorded for this run._")
        return "\n".join(lines) + "\n"

    lines.append(f"**Degraded reviewer:** {'yes' if feedback.degraded else 'no'}")
    lines.append("")

    if getattr(feedback, "part_a", None):
        lines.append("## Part A edits (applied automatically)")
        lines.append("")
        for edit in feedback.part_a:
            lines.append(f"- {_md_escape(str(getattr(edit, 'summary', edit)))}")
        lines.append("")

    if getattr(feedback, "part_b", None):
        lines.append("## Part B suggestions (user decision required)")
        lines.append("")
        for suggestion in feedback.part_b:
            lines.append(f"- {_md_escape(str(suggestion))}")
        lines.append("")

    if feedback.warnings:
        lines.append("## Reviewer warnings")
        lines.append("")
        for warning in feedback.warnings:
            lines.append(f"- {_md_escape(str(warning))}")
        lines.append("")

    return "\n".join(lines)


def render_cover_letter_md(artifact: GenerationArtifact) -> str:
    """Deterministically render cover letter content as Markdown."""
    cl = artifact.cover_letter
    if cl is None:
        return "# Cover Letter\n\n_No cover letter recorded._\n"

    lines = ["# Cover Letter", ""]
    if getattr(cl, "salutation", None):
        lines.append(_md_escape(cl.salutation))
        lines.append("")
    if cl.body:
        lines.append(_md_escape(cl.body))
        lines.append("")
    if getattr(cl, "sign_off", None):
        lines.append(_md_escape(cl.sign_off))
        lines.append("")
    if getattr(cl, "author_name", None):
        lines.append(f"— {_md_escape(cl.author_name)}")
        lines.append("")
    return "\n".join(lines)


def render_summary_md(summary: str) -> str:
    """Deterministically render the generated professional summary as Markdown."""
    return f"# Summary\n\n{_md_escape(summary.strip())}\n"


def _active_skill_versions() -> dict[str, str]:
    """Active skill/prompt/config/code versions from the eval registry.

    Lazy import: ``src.evals`` modules import this module, so the dependency
    is resolved at call time. Failures (missing registry file, unreadable
    data) degrade to an empty map — generation must never break on eval
    bookkeeping.
    """
    try:
        from ..evals.promotion import PromotionManager
        from ..evals.versions import VersionRegistry

        registry = VersionRegistry()
        return PromotionManager(registry).current_active_versions()
    except Exception:  # noqa: BLE001 — bookkeeping only; never block generation
        return {}


class RunArtifactWriter:
    """Shared artifact writer used by every generation entrypoint.

    Args:
        runs_dir: root directory for run packages (default ``output/runs``).
    """

    def __init__(self, runs_dir: Path | str = Path("output/runs")) -> None:
        self._runs_dir = Path(runs_dir)

    @property
    def runs_dir(self) -> Path:
        return self._runs_dir

    def write(self, package: RunPackage) -> GenerationRun:
        """Persist one run; return its manifest result.

        A primary CV write failure is recorded as ``RunStatus.FAILED`` in a
        truthful manifest (successfully written diagnostics remain under the
        run directory). Companion failures downgrade status to ``PARTIAL``.

        Raises:
            ArtifactWriteError: the run directory could not be staged or
                finalized atomically (so no manifest could be preserved).
        """
        errors: list[str] = list(package.errors)
        outputs: list[OutputRecord] = []
        warnings = list(package.artifact.warnings)

        # ── Stage into a same-filesystem temp dir, finalize atomically ──
        try:
            self._runs_dir.mkdir(parents=True, exist_ok=True)
            stamp = utc_now_compact()
            final_dir = self._runs_dir / f"{stamp}_{package.run_id}"
            tmp_dir = Path(
                tempfile.mkdtemp(
                    prefix=f".run_tmp_{package.run_id}_",
                    dir=str(self._runs_dir),
                )
            )
        except OSError as exc:
            raise ArtifactWriteError(f"Failed to stage run {package.run_id}: {exc}") from exc

        primary_failed = False
        try:
            # 1. Primary CV — failure marks the whole run FAILED, but the
            # truthful manifest and successfully written diagnostics remain.
            try:
                outputs.append(self._write_file(tmp_dir, "cv.pdf", package.artifact.pdf_bytes))
            except OSError as exc:
                primary_failed = True
                errors.append(f"Failed to write cv.pdf for run {package.run_id}: {exc}")

            # 2. Inputs (always).
            jd_text = package.job_description or ""
            outputs.append(
                self._write_file(tmp_dir, "job_description.txt", jd_text.encode("utf-8"))
            )
            if package.resolved_content is not None:
                outputs.append(
                    self._write_file(
                        tmp_dir,
                        "resolved_content.json",
                        package.resolved_content.model_dump_json(indent=2).encode("utf-8"),
                    )
                )
            if package.tailoring_plan is not None:
                outputs.append(
                    self._write_file(
                        tmp_dir,
                        "tailoring_plan.json",
                        json.dumps(package.tailoring_plan, indent=2).encode("utf-8"),
                    )
                )
            if package.artifact.verification is not None:
                outputs.append(
                    self._write_file(
                        tmp_dir,
                        "verification.json",
                        package.artifact.verification.model_dump_json(indent=2).encode("utf-8"),
                    )
                )

            # 3. Warnings (always).
            outputs.append(
                self._write_file(
                    tmp_dir,
                    "warnings.json",
                    json.dumps(warnings, indent=2).encode("utf-8"),
                )
            )

            # 4. Requested companions — failure downgrades to PARTIAL.
            req = package.requested_outputs
            if req.cover_letter:
                try:
                    outputs.append(
                        self._write_file(
                            tmp_dir,
                            "cover_letter.md",
                            render_cover_letter_md(package.artifact).encode("utf-8"),
                        )
                    )
                    if package.cover_letter_pdf_bytes:
                        outputs.append(
                            self._write_file(
                                tmp_dir,
                                "cover_letter.pdf",
                                package.cover_letter_pdf_bytes,
                            )
                        )
                    elif package.artifact.cover_letter is not None:
                        errors.append("cover_letter.pdf missing: no rendered PDF bytes provided")
                except OSError as exc:
                    errors.append(f"cover_letter write failed: {exc}")

            if req.gap_report and package.artifact.gap_report is not None:
                try:
                    outputs.append(
                        self._write_file(
                            tmp_dir,
                            "gap_report.md",
                            render_gap_report_md(package.artifact.gap_report).encode("utf-8"),
                        )
                    )
                except OSError as exc:
                    errors.append(f"gap_report write failed: {exc}")
            elif req.gap_report:
                errors.append("gap_report requested but not present on artifact")

            if req.review_report:
                try:
                    outputs.append(
                        self._write_file(
                            tmp_dir,
                            "review_report.md",
                            render_review_report_md(package.artifact).encode("utf-8"),
                        )
                    )
                except OSError as exc:
                    errors.append(f"review_report write failed: {exc}")

            if req.summary:
                summary = (
                    package.resolved_content.summary
                    if package.resolved_content is not None
                    else None
                )
                if summary and summary.strip():
                    try:
                        outputs.append(
                            self._write_file(
                                tmp_dir,
                                "summary.md",
                                render_summary_md(summary).encode("utf-8"),
                            )
                        )
                    except OSError as exc:
                        errors.append(f"summary write failed: {exc}")
                else:
                    errors.append("summary requested but not present on artifact")

            # 5. Manifest (always, written last inside the temp dir).
            requested_missing = self._missing_requested(package, outputs, errors)
            if primary_failed:
                status = RunStatus.FAILED
            elif errors or requested_missing:
                status = RunStatus.PARTIAL
            else:
                status = RunStatus.COMPLETE

            run = GenerationRun(
                run_id=package.run_id,
                schema_version=_SCHEMA_VERSION,
                status=status,
                run_dir=str(final_dir),
                created_at=utc_now_iso(),
                updated_at=utc_now_iso(),
                requested=package.requested_outputs,
                outputs=outputs,
                profile_sha256=_sha256_text(package.master.model_dump_json()),
                jd_sha256=_sha256_text(jd_text) if jd_text else None,
                telemetry=package.telemetry,
                selected_source_ids=[e.id for e in package.resolved_content.experiences]
                if package.resolved_content is not None
                else [],
                experience_fact=package.experience_fact.model_dump(mode="json")
                if package.experience_fact is not None
                else None,
                verification_summary=package.artifact.verification.model_dump(mode="json")
                if package.artifact.verification is not None
                else None,
                grounding_failures=list(package.artifact.grounding_failures),
                skill_versions=_active_skill_versions(),
                warnings=warnings,
                errors=errors,
                degradation=[
                    w for w in warnings if "degraded" in w.lower() or "failed" in w.lower()
                ],
            )
            self._write_file(tmp_dir, MANIFEST_NAME, run.model_dump_json(indent=2).encode("utf-8"))

            # 6. Atomic finalize: rename temp → final. Same filesystem by
            # construction (both under runs_dir), so os.replace works.
            if final_dir.exists():
                # Collision (same second + same run id): suffix to stay unique.
                n = 1
                while final_dir.exists():
                    final_dir = self._runs_dir / f"{stamp}_{package.run_id}_{n}"
                    n += 1
            os.replace(tmp_dir, final_dir)

        except ArtifactWriteError:
            shutil.rmtree(tmp_dir, ignore_errors=True)
            raise
        except OSError as exc:
            shutil.rmtree(tmp_dir, ignore_errors=True)
            raise ArtifactWriteError(f"Failed to finalize run {package.run_id}: {exc}") from exc

        return run.model_copy(update={"run_dir": str(final_dir)})

    # ── helpers ──────────────────────────────────────────────────────────

    def _write_file(self, run_dir: Path, name: str, data: bytes) -> OutputRecord:
        target = run_dir / name
        target.write_bytes(data)
        return OutputRecord(path=name, sha256=_sha256_bytes(data), bytes=len(data))

    def _missing_requested(
        self, package: RunPackage, outputs: list[OutputRecord], errors: list[str]
    ) -> list[str]:
        written = {o.path for o in outputs}
        missing: list[str] = []
        req = package.requested_outputs
        if (
            req.cover_letter
            and "cover_letter.md" not in written
            and not any("cover_letter" in e for e in errors)
            and package.artifact.cover_letter is None
        ):
            missing.append("cover_letter.md")
        if (
            req.gap_report
            and "gap_report.md" not in written
            and not any("gap_report" in e for e in errors)
        ):
            missing.append("gap_report.md")
        if req.review_report and "review_report.md" not in written:
            missing.append("review_report.md")
        if (
            req.summary
            and "summary.md" not in written
            and not any("summary" in e for e in errors)
        ):
            missing.append("summary.md")
        return missing


def scan_runs(runs_dir: Path | str = Path("output/runs")) -> list[GenerationRun]:
    """List persisted runs (newest first) by reading their manifests.

    Legacy ``output/history`` directories without manifests are not
    returned here; history endpoints keep their own legacy scan.
    """
    root = Path(runs_dir)
    if not root.exists():
        return []
    runs: list[GenerationRun] = []
    for run_dir in root.iterdir():
        manifest = run_dir / MANIFEST_NAME
        if not manifest.is_file():
            continue
        try:
            runs.append(GenerationRun.model_validate_json(manifest.read_text("utf-8")))
        except Exception:  # noqa: BLE001 — unreadable manifests are skipped
            continue
    runs.sort(key=lambda r: r.created_at, reverse=True)
    return runs
