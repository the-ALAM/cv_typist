"""CLI entrypoint — thin wrapper over Pipeline. No business logic here.

All orchestration lives in application/pipeline.py.
This file only: parses CLI args, constructs concrete infra objects, calls Pipeline.

Usage:
    uv run python -m src.entrypoints.cli --master data/master_example.yaml \
        --config data/config_example.yaml

    uv run python -m src.entrypoints.cli --master data/master_example.yaml \
        --config data/config_example.yaml --jd data/job_description.txt

    uv run python -m src.entrypoints.cli ingest --input resume.pdf \
        --output data/master.yaml
"""
# ruff: noqa: B008

from __future__ import annotations

import logging
import os
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Annotated

import typer

from ..domain.application import (
    ApplicationStatus,
    CalibrationResult,
    FollowUpDraft,
)
from ..domain.evaluation import EligibilityStatus, JobEvaluation
from ..domain.models import (
    GenerationArtifact,
    MasterExperience,
    ResolvedContent,
    TailoredConfig,
)
from ..domain.template import TemplateManifest
from ..domain.verification import (
    CheckStatus,
    KeywordStatus,
    VerificationCheck,
    VerificationResult,
)
from ..infra.application_tracker import (
    ApplicationTracker,
    load_evaluation_from_yaml,
)
from ..infra.loader import default_master_path, load_config, load_master, save_config
from ..infra.outcome import (
    calibrate,
    draft_follow_up,
    draft_thank_you,
    mark_follow_up_sent,
    record_outcome,
)
from ..infra.profile_editor import ProfileEditor
from ..infra.progress import PhaseTracker, llm_error_hint
from ..infra.renderer import Renderer
from ..infra.style_verifier import verify_style
from ..infra.telemetry import (
    configure_logging,
    fingerprint,
    log_event,
    log_file_loaded,
)
from ..infra.template_registry import (
    DEFAULT_COMPILE_CMDS,
    TemplateRegistry,
    dummy_placeholder_values,
    redact_personal_data,
    run_compile,
    substitute_placeholders,
)
from ..infra.verifier import PdfVerifier, verify_pdf_output

app = typer.Typer(name="cv-typist", help="Agentic CV tailoring engine (ACTE)")
_DEFAULT_MASTER_PATH = default_master_path()
logger = logging.getLogger(__name__)
_ENV_BOOTSTRAP_INFO: dict[str, object] | None = None
_TRACKED_ENV_KEYS = (
    "OPENCODE_API_KEY",
    "OPENCODE_ZEN_API_URL",
    "OPENCODE_GO_API_URL",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "OPENROUTER_API_KEY",
    "ACTE_DEFAULT_PROVIDER",
    "ACTE_DEFAULT_MODEL",
)


def _log_job_description_loaded(text: str, path: Path | None) -> None:
    """Emit a structured file-load event for a JD read from disk or stdin."""
    if path is not None:
        log_file_loaded(
            logger,
            "job_description",
            path,
            chars=len(text),
            sha256=fingerprint(text),
        )
    else:
        log_event(
            logger,
            logging.INFO,
            "file_loaded",
            "Loaded job_description from stdin",
            kind="job_description",
            path="stdin",
            chars=len(text),
            sha256=fingerprint(text),
        )


def _emit_human(message: str, log_format: str) -> None:
    """Keep stderr pure JSONL when --log-format json is used (human text → stdout)."""
    typer.echo(message, err=log_format != "json")


def _content_from_master(
    master: MasterExperience, section_order: list[str] | None = None
) -> ResolvedContent:
    """Build ResolvedContent from a master profile, sorted by priority (no AI)."""
    sorted_experiences = sorted(master.experiences, key=lambda e: e.priority, reverse=True)
    return ResolvedContent(
        summary=master.summary,
        experiences=sorted_experiences,
        personal=master.personal,
        skills=master.skills,
        projects=master.projects,
        education=master.education,
        section_order=section_order,
    )


def _print_style_checks(checks: list[VerificationCheck]) -> None:
    """Pretty-print writing-style checks and a pass/fail verdict."""
    typer.echo("\n✍  Style Check:")
    icons = {"passed": "✅", "failed": "❌", "skipped": "⏭"}
    for check in checks:
        typer.echo(f"  {icons.get(check.status.value, '❓')} {check.name}: {check.details}")
    passed = all(c.status != CheckStatus.FAILED for c in checks)
    typer.echo(f"  Style: {'✅ PASS' if passed else '❌ FAIL'}")


def _read_review_profile_sources(master: Path) -> dict[str, str]:
    """Read the canonical profile source for the application reviewer.

    Returns a mapping of label → source text: the master YAML (the canonical
    candidate-facts source).  CLAUDE.md is excluded — it is operational only
    and must not contain candidate facts.
    """
    sources: dict[str, str] = {}

    if master.exists():
        sources["master_profile"] = master.read_text(encoding="utf-8")
        log_file_loaded(
            logger,
            "review_profile_source",
            master,
            chars=len(sources["master_profile"]),
        )

    return sources


def _fallback_artifact_update(
    master_data,
    content: ResolvedContent,
    artifact: GenerationArtifact,
    warning: str = "",
    *,
    source: str = "priority-sort-fallback",
) -> dict:
    """Artifact fields to attach on deterministic non-AI paths."""
    from ..application.candidate_facts import derive_experience_fact

    fact = derive_experience_fact(master_data, date.today())
    plan = {
        "selected_experience_ids": [e.id for e in content.experiences],
        "selected_experience_count": len(content.experiences),
        "section_order": content.section_order,
        "has_summary": content.summary is not None,
        "experience_fact_line": fact.summary_line(),
        "source": source,
        "unknown_selected_ids": [],
        "requirement_evidence": {},
        "draft_warnings": [],
    }
    return {
        "warnings": artifact.warnings + ([warning] if warning else []),
        "resolved_content": content,
        "tailoring_plan": plan,
    }


def _persist_run_package(
    master_data: MasterExperience,
    config_data: TailoredConfig,
    job_description: str | None,
    artifact: GenerationArtifact,
    cover_letter_pdf_bytes: bytes | None = None,
    *,
    err_output: bool = True,
) -> Path | None:
    """Persist one generation as a timestamped run package (CVT-24).

    Uses the shared RunArtifactWriter (same path as API/Telegram). Failures
    are logged and never abort the user's generation — the explicit --output
    write above is the user-facing result.
    """
    import uuid

    from ..domain.run import RequestedOutputs, RunPackage
    from ..infra.run_artifacts import ArtifactWriteError, RunArtifactWriter

    package = RunPackage(
        run_id=uuid.uuid4().hex[:12],
        master=master_data,
        config=config_data,
        job_description=job_description,
        artifact=artifact,
        requested_outputs=RequestedOutputs(
            cover_letter=config_data.generate_cover_letter,
            gap_report=config_data.gap_report,
            review_report=config_data.review,
            summary=config_data.generate_summary,
        ),
        cover_letter_pdf_bytes=cover_letter_pdf_bytes,
        resolved_content=artifact.resolved_content,
        tailoring_plan=artifact.tailoring_plan,
    )
    if artifact.telemetry:
        from ..domain.run import Telemetry

        package = package.model_copy(
            update={"telemetry": Telemetry.model_validate(artifact.telemetry)}
        )
    runs_dir = Path(os.environ.get("ACTE_RUNS_DIR", "output/runs"))
    try:
        run = RunArtifactWriter(runs_dir).write(package)
    except ArtifactWriteError as exc:
        log_event(
            logger,
            logging.ERROR,
            "run_package_failed",
            "Run package persistence failed",
            run_id=package.run_id,
            runs_dir=str(runs_dir),
            error_type=type(exc).__name__,
            error=str(exc),
        )
        typer.echo(f"⚠ Run package persistence failed: {exc}", err=err_output)
        return None
    status = getattr(run, "status", None)
    status_value = getattr(status, "value", status)
    log_event(
        logger,
        logging.INFO,
        "run_package_saved",
        "Run package saved",
        run_id=package.run_id,
        path=str(run.run_dir),
        status=str(status_value) if status_value is not None else None,
        requested_outputs=package.requested_outputs.model_dump(),
        grounding_failures=len(package.artifact.grounding_failures),
        warnings=len(package.artifact.warnings),
    )
    typer.echo(f"📁 Run package saved to {run.run_dir}")
    return Path(run.run_dir)


def _build_optimizer(llm, renderer: Renderer, verifier: PdfVerifier):
    from ..infra.application_optimizer import ApplicationOptimizer
    from ..infra.grounding import GroundingGuard

    return ApplicationOptimizer(
        llm=llm,
        renderer=renderer,
        verifier=verifier,
        grounding_gate=GroundingGuard(llm=llm),
    )


def _print_review_summary(feedback, *, err_warnings: bool = True) -> None:
    """Pretty-print a ReviewFeedback to the terminal."""
    from ..domain.review import ReviewEditReason

    typer.echo("\n🔍 Application Review:")
    if feedback.degraded:
        typer.echo("  ⚠ Review degraded — see warnings below")

    if feedback.part_a:
        typer.echo("  Suggested Part A edits:")
        for edit in feedback.part_a:
            label = edit.reason.value if isinstance(edit.reason, ReviewEditReason) else edit.reason
            typer.echo(f"    • [{edit.file}] ({label}): {edit.old_string!r} → {edit.new_string!r}")

    part_b = feedback.part_b
    sections = (
        ("Missed keywords", part_b.missed_keywords),
        ("Company angles", part_b.company_angles),
        ("Action reframing", part_b.action_reframing),
        ("Tone / style", part_b.tone_style),
    )
    for title, items in sections:
        if items:
            typer.echo(f"  {title}:")
            for item in items:
                typer.echo(f"    • {item}")

    if feedback.research_notes:
        typer.echo(f"  Research notes: {feedback.research_notes}")

    for warning in feedback.warnings:
        typer.echo(f"  ⚠ {warning}", err=err_warnings)


def _print_verification(result: VerificationResult, *, err_warnings: bool = True) -> None:
    """Pretty-print a VerificationResult to the terminal."""
    typer.echo("\n🔍 PDF Verification:")
    icons = {"passed": "✅", "failed": "❌", "skipped": "⏭"}
    for check in result.checks:
        typer.echo(f"  {icons.get(check.status.value, '❓')} {check.name}: {check.details}")
    if result.keyword_matches:
        typer.echo("  Keyword coverage:")
        kw_icons = {
            KeywordStatus.COVERED: "✅",
            KeywordStatus.SYNONYM_ONLY: "🟡",
            KeywordStatus.MISSING_HAVE: "⚠",
            KeywordStatus.MISSING_GAP: "❌",
        }
        for match in result.keyword_matches:
            note = f" — {match.note}" if match.note else ""
            typer.echo(
                f"    {kw_icons.get(match.status, '❓')} {match.keyword}"
                f" ({match.status.value}){note}"
            )
    for warning in result.warnings:
        typer.echo(f"  ⚠ {warning}", err=err_warnings)
    if result.style_checks:
        _print_style_checks(result.style_checks)
    typer.echo(f"  Result: {'✅ PASS' if result.passed else '❌ FAIL'}")


def _run_verify_only(
    *,
    output: Path,
    master_data: MasterExperience,
    config_data,
    jd: Path | None,
    model: str,
    provider: str | None,
    api_key: str | None,
    env_var_name: str | None,
    api_base: str | None,
    timeout: float,
    require_style: bool = False,
    templates_dir: Path = Path("templates"),
) -> None:
    """Verify an existing PDF without regenerating. Exits non-zero on failure."""
    if not output.exists():
        typer.echo(f"❌ --output {output} not found", err=True)
        raise typer.Exit(1)

    from ..application.loop import derive_candidate_skills

    content = _content_from_master(master_data)

    manifest = _active_manifest(config_data, templates_dir, "resume.typ.j2")
    template_manifest = manifest.to_verifier_dict() if manifest is not None else None

    jd_keywords: list[str] | list[tuple[str, float]] | None = None
    if jd is not None:
        try:
            from ..infra.jd_parser import JDParserAgent
            from ..infra.llm import LiteLLMClient

            llm = LiteLLMClient(
                model=model,
                provider=provider,
                api_key=api_key,
                env_var_name=env_var_name,
                api_base=api_base,
                timeout=timeout,
            )
            jd_text = jd.read_text(encoding="utf-8").strip()
            _log_job_description_loaded(jd_text, jd)
            parsed = JDParserAgent(llm=llm).parse(jd_text)
            jd_keywords = [
                *((skill.name, 1.0) for skill in parsed.required_skills if skill.name),
                *((skill.name, 0.5) for skill in parsed.preferred_skills if skill.name),
            ]
        except Exception as exc:
            typer.echo(f"⚠ JD parsing failed for verification: {exc}", err=True)

    result = verify_pdf_output(
        output.read_bytes(),
        config_data.max_pages,
        jd_keywords,
        template_manifest=template_manifest,
        contact=content.personal,
        section_order=content.section_order,
        candidate_skills=derive_candidate_skills(content),
    )
    _print_verification(result)
    ok = result.passed and (not require_style or result.style_passed)
    raise typer.Exit(0 if ok else 1)


def _run_style_check_only(output: Path) -> None:
    """Run deterministic writing-style validation on an existing text document."""
    if not output.exists():
        typer.echo(f"❌ --output {output} not found", err=True)
        raise typer.Exit(1)
    text = output.read_text(encoding="utf-8")
    checks = verify_style(text)
    _print_style_checks(checks)
    failed = any(c.status == CheckStatus.FAILED for c in checks)
    raise typer.Exit(1 if failed else 0)


def _render_cover_letter_pdf(
    content,
    *,
    pdf_path: Path,
    txt_path: Path,
    templates_dir: Path,
) -> tuple[bytes, int]:
    """Render CoverLetterContent to a PDF + txt body via templates/cover_letter/.

    Returns (pdf_bytes, page_count). The cover letter template is independent
    of the CV template; no CV layout loop is involved.
    """
    from ..infra.cover_letter import CoverLetterRenderer

    renderer = CoverLetterRenderer(templates_dir=templates_dir)
    with tempfile.TemporaryDirectory() as tmp:
        pdf_bytes, page_count = renderer.render(content, Path(tmp))
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_path.write_bytes(pdf_bytes)
    txt_path.parent.mkdir(parents=True, exist_ok=True)
    txt_path.write_text(content.body, encoding="utf-8")
    return pdf_bytes, page_count


def _verify_cover_letter_pdf(
    pdf_bytes: bytes,
    *,
    templates_dir: Path,
    style_check: bool,
) -> None:
    """Verify a rendered cover letter PDF (page limit + template style rules).

    When *style_check* is set, a FAILED style result is a hard exit (1).
    """
    from ..infra.cover_letter import CoverLetterRenderer

    renderer = CoverLetterRenderer(templates_dir=templates_dir)
    result = renderer.verify(pdf_bytes)
    _print_verification(result)
    if style_check and not result.style_passed:
        typer.echo("❌ Cover letter style check FAILED — fix writing before submitting.", err=True)
        raise typer.Exit(1)


def _run_cover_letter_only(
    *,
    jd: Path | None,
    master: Path,
    output: Path,
    templates_dir: Path,
    model: str,
    provider: str | None,
    api_key: str | None,
    env_var_name: str | None,
    api_base: str | None,
    timeout: float,
    style_check: bool,
    quiet: bool,
) -> None:
    """Generate ONLY a cover letter PDF (no CV pipeline).

    Reads the job description from --jd or stdin, parses it, generates a
    tailored cover letter, renders it via templates/cover_letter/, and writes
    ``cover_letter.pdf`` (plus ``cover_letter.txt``) alongside --output.
    """
    if jd is not None:
        job_description = jd.read_text(encoding="utf-8").strip()
        jd_source = jd.name
        _log_job_description_loaded(job_description, jd)
    else:
        if sys.stdin.isatty():
            typer.echo("❌ No job description provided. Use --jd or pipe text to stdin.", err=True)
            raise typer.Exit(1)
        job_description = sys.stdin.read().strip()
        jd_source = "stdin"
        _log_job_description_loaded(job_description, None)

    if not job_description:
        typer.echo("❌ Empty job description", err=True)
        raise typer.Exit(1)

    typer.echo(f"📄 Job description loaded from {jd_source} ({len(job_description)} chars)")

    master_data = load_master(master)
    from ..infra.cover_letter import CoverLetterAgent
    from ..infra.jd_parser import JDParserAgent
    from ..infra.llm import LiteLLMClient

    llm = LiteLLMClient(
        model=model,
        provider=provider,
        api_key=api_key,
        env_var_name=env_var_name,
        api_base=api_base,
        timeout=timeout,
    )

    parsed_jd = JDParserAgent(llm=llm).parse(job_description)
    if parsed_jd is None:
        typer.echo("❌ JD parsing failed; cannot address cover letter", err=True)
        raise typer.Exit(1)

    resolved = ResolvedContent(
        experiences=master_data.experiences,
        personal=master_data.personal,
        skills=master_data.skills,
        projects=master_data.projects,
        education=master_data.education,
    )
    cover = CoverLetterAgent(llm=llm).generate(resolved, parsed_jd)

    pdf_bytes, page_count = _render_cover_letter_pdf(
        cover,
        pdf_path=output.parent / "cover_letter.pdf",
        txt_path=output.parent / "cover_letter.txt",
        templates_dir=templates_dir,
    )
    typer.echo(
        f"✉ Cover letter written to {output.parent / 'cover_letter.pdf'} ({page_count} page(s))"
    )
    if not quiet:
        _verify_cover_letter_pdf(pdf_bytes, templates_dir=templates_dir, style_check=style_check)
    raise typer.Exit(0)


def _active_manifest(
    config_data, templates_dir: Path, template_name: str
) -> TemplateManifest | None:
    """Load the config's active template manifest, if any.

    Returns None when no active_template is configured. Missing or unusable
    named templates raise through the registry instead of silently falling back.
    """
    active = getattr(config_data, "active_template", None)
    if not active:
        return None
    registry = TemplateRegistry(templates_dir)
    return registry.active(active)


def _build_renderer(templates_dir: Path, template_name: str, config_data) -> Renderer:
    """Build a Renderer honoring the config's active template (if configured)."""
    manifest = _active_manifest(config_data, templates_dir, template_name)
    if manifest is not None:
        typer.echo(f"📋 Active template: {manifest.name} ({manifest.compile_cmd})")
    return Renderer(templates_dir=templates_dir, template_name=template_name, manifest=manifest)


def _configure_logging(
    verbose: bool,
    log_format: str = "text",
    log_level: str | None = None,
    quiet: bool = False,
) -> None:
    """Configure structured logging once per CLI invocation.

    Emits stable ``event=... key=value`` lines (or JSON Lines with
    ``--log-format json``). Default level is INFO so file loads, LLM
    connectivity, requests, and lifecycle events are visible.
    """
    try:
        configure_logging(
            level=log_level,
            log_format=log_format,
            verbose=verbose,
            quiet=quiet,
        )
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
    if _ENV_BOOTSTRAP_INFO is not None:
        log_event(
            logger,
            logging.INFO,
            "env_loaded",
            "Environment configuration loaded",
            path=_ENV_BOOTSTRAP_INFO.get("path"),
            found=_ENV_BOOTSTRAP_INFO.get("found"),
            loaded=_ENV_BOOTSTRAP_INFO.get("loaded"),
            keys_present=_ENV_BOOTSTRAP_INFO.get("keys_present"),
        )


@contextmanager
def _noop_ctx() -> Iterator[None]:
    """No-op context manager for when progress is suppressed."""
    yield


def _run_evaluation(
    *,
    jd_text: str,
    profile: Path,
    master_path: Path | None,
    citizenship: list[str],
    visa: list[str],
    clearance: list[str],
    model: str,
    provider: str | None,
    api_key: str | None,
    env_var_name: str | None,
    api_base: str | None,
    timeout: float,
    salary_data: Path | None,
) -> JobEvaluation:
    """Run the full evaluation (eligibility gate + scoring + salary).

    Returns a JobEvaluation. The eligibility gate is deterministic; scoring is
    LLM-backed with graceful neutral-50 degradation. Salary lookup is optional.
    """
    from ..domain.evaluation import CandidateEligibility
    from ..infra.jd_parser import JDParserAgent
    from ..infra.job_evaluator import JobEvaluator
    from ..infra.llm import LiteLLMClient
    from ..infra.profile_loader import CandidateProfile, Credential, Fact, load_profile

    effective_path = master_path if master_path is not None else profile

    if effective_path.suffix.lower() == ".md":
        profile_data = load_profile(effective_path)
        master_data = profile_data.master
    elif effective_path.suffix.lower() in (".yaml", ".yml", ".json"):
        from ..infra.master_yaml import load_master_envelope

        envelope = load_master_envelope(effective_path)
        master_data = envelope.master_experience
        log_file_loaded(
            logger,
            "master_profile",
            effective_path,
            format=effective_path.suffix.lower(),
            experiences=len(master_data.experiences),
            skills_categories=len(master_data.skills or {}),
            projects=len(master_data.projects or []),
            education=len(master_data.education or []),
            provenance_entries=len(envelope.provenance),
        )
        # Build a CandidateProfile from envelope so evaluator has behavioral/career context
        profile_data = CandidateProfile(
            master=envelope.master_experience,
            certifications=[
                Credential(
                    title=c["title"], details=c["details"], source=c.get("source", "imported")
                )
                for c in envelope.certifications
            ],
            publications=[
                Credential(
                    title=c["title"], details=c["details"], source=c.get("source", "imported")
                )
                for c in envelope.publications
            ],
            awards=[
                Credential(
                    title=c["title"], details=c["details"], source=c.get("source", "imported")
                )
                for c in envelope.awards
            ],
            behavioral_profile_ref=envelope.behavioral_profile_ref,
            behavioral_notes=envelope.behavioral_notes,
            career_goals=envelope.career_goals,
            target_sectors=envelope.target_sectors,
            deal_breakers=envelope.deal_breakers,
            identity_extra=envelope.identity_extra,
            facts=[Fact(path=k, value=v, source=v) for k, v in envelope.provenance.items()],
        )
    else:
        profile_data = None
        master_data = load_master(effective_path)
    candidate = CandidateEligibility(
        citizenship=citizenship,
        visa_classes=visa,
        security_clearances=clearance,
    )

    llm = LiteLLMClient(
        model=model,
        provider=provider,
        api_key=api_key,
        env_var_name=env_var_name,
        api_base=api_base,
        timeout=timeout,
    )

    parsed_jd = None
    try:
        parsed_jd = JDParserAgent(llm=llm).parse(jd_text)
    except Exception as exc:
        typer.echo(f"⚠ JD parsing failed for evaluation: {exc}", err=True)

    evaluator = JobEvaluator(llm=llm)
    evaluation = evaluator.evaluate(
        jd_text,
        master_data,
        profile=profile_data,
        candidate_eligibility=candidate,
        parsed_jd=parsed_jd,
    )

    company = evaluation.company
    salary_path = salary_data if salary_data is not None else Path("salary_data.json")
    if salary_path.exists() and company:
        from ..infra.salary_lookup import SalaryLookup

        salary = SalaryLookup(salary_path).lookup(company)
        evaluation = evaluation.model_copy(update={"salary": salary})

    return evaluation


def _print_evaluation(result: JobEvaluation) -> None:
    """Pretty-print a JobEvaluation to the terminal."""
    heading = "🎯 Job Fit Evaluation"
    if result.role or result.company:
        heading += ": " + " — ".join(x for x in (result.role, result.company) if x)
    typer.echo(f"\n{heading}")

    typer.echo("\n🛂 Eligibility Gate:")
    icons = {
        EligibilityStatus.PASS: "✅",
        EligibilityStatus.FAIL: "❌",
        EligibilityStatus.UNVERIFIED: "⚠",
    }
    for check in result.eligibility.checks:
        icon = icons.get(check.status, "❓")
        detail = f" — {check.detail}" if check.detail else ""
        typer.echo(f"  {icon} {check.criterion.replace('_', ' ')}{detail}")

    if not result.eligibility.eligible:
        typer.echo(f"\n  Verdict: {result.verdict}")
        typer.echo(f"  {result.recommendation}")
        return

    typer.echo("\n📊 Scoring:")
    typer.echo(f"  {'Dimension':<18} {'Score':>6} {'Weight':>8}  Notes")
    typer.echo("  " + "-" * 66)
    for dim in result.dimensions:
        marker = " (neutral)" if dim.neutral else ""
        note = (dim.notes or "") + marker
        typer.echo(
            f"  {dim.name.replace('_', ' ').title():<18} {dim.score:>6.0f}"
            f" {dim.weight * 100:>7.0f}%  {note}"
        )
    loc = "PASS" if result.location.passed else "FAIL"
    loc_note = result.location.note or ""
    typer.echo(f"  {'Location':<18} {loc:>6} {'n/a':>8}  {loc_note}")

    typer.echo(f"\n  Overall score: {result.overall_score:.0f}/100")
    typer.echo(f"  Verdict: {result.verdict}")

    if result.salary is not None and result.salary.found:
        typer.echo(f"  💰 Salary benchmark: {result.salary.summary}")

    if result.strengths:
        typer.echo("\n✅ Key Strengths for This Role:")
        for s in result.strengths:
            typer.echo(f"  - {s}")
    if result.gaps:
        typer.echo("\n🔧 Gaps to Address:")
        for g in result.gaps:
            typer.echo(f"  - {g}")
    if result.recommendation:
        typer.echo(f"\n💡 Recommendation: {result.recommendation}")
    for warning in result.warnings:
        typer.echo(f"  ⚠ {warning}", err=True)


def _print_call_guidance() -> None:
    """Print the pre-application call guidance block."""
    typer.echo("\n📞 Pre-Application: Consider Calling the Employer")
    typer.echo("  Call only if you have substantive questions — never just to 'be remembered'.")
    typer.echo("  Good questions to ask:")
    typer.echo("    - What are the primary challenges in this role?")
    typer.echo("    - How is time typically divided across the listed responsibilities?")
    typer.echo("    - Which competencies are most critical for success in this position?")
    typer.echo("    - What does success look like in the first 6-12 months?")
    typer.echo("  Rules for the call:")
    typer.echo("    - Prepare a 30-second 'elevator pitch' in case they ask")
    typer.echo("    - Purpose is gathering information, not delivering a pitch")
    typer.echo("    - Take notes and use them to tailor your application")
    typer.echo("    - Reference the conversation naturally in the cover letter")


@app.command()
def evaluate(
    jd_file: Path | None = typer.Option(
        None, "--jd-file", exists=True, help="Job description text file"
    ),
    profile: Path = typer.Option(
        _DEFAULT_MASTER_PATH,
        "--profile",
        help="Candidate profile YAML/JSON (default: data/master.yaml)",
    ),
    master: Path | None = typer.Option(
        None,
        "--master",
        exists=True,
        help="Legacy master YAML/JSON (overrides --profile)",
    ),
    citizenship: list[str] = typer.Option(
        [], "--citizenship", help="Country of citizenship/permanent residency (repeatable)"
    ),
    visa: list[str] = typer.Option([], "--visa", help="Work visa/permit class held (repeatable)"),
    clearance: list[str] = typer.Option(
        [], "--clearance", help="Security clearance held (repeatable)"
    ),
    salary_data: Path | None = typer.Option(
        None, "--salary-data", exists=True, help="BYO salary_data.json for benchmarks"
    ),
    model: str = typer.Option("gpt-4o-mini", help="LLM model name for dimension scoring"),
    provider: str | None = typer.Option(
        None, help="LLM provider (e.g., openai, anthropic, openrouter)"
    ),
    api_key: str | None = typer.Option(
        None, "--api-key", help="LLM API key (overrides env var)", hidden=True
    ),
    env_var_name: str | None = typer.Option(
        None, "--env-var-name", help="Env var name for API key", hidden=True
    ),
    api_base: str | None = typer.Option(
        None,
        "--api-base",
        help="Custom API base URL (e.g., http://localhost:1234/v1 for LM Studio)",
    ),
    timeout: float = typer.Option(
        30.0, "--timeout", help="LLM call timeout in seconds (increase for slow local models)"
    ),
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Show detailed progress and LLM call logs"
    ),
    quiet: bool = typer.Option(
        False, "--quiet", "-q", help="Suppress call guidance and non-essential output"
    ),
    log_format: str = typer.Option(
        "text", "--log-format", help="Structured log format: text (key=value) or json (JSON Lines)"
    ),
    log_level: str | None = typer.Option(
        None,
        "--log-level",
        help="Log level: DEBUG, INFO, WARNING, ERROR (default INFO; WARNING with --quiet)",
    ),
) -> None:
    """Evaluate a job posting against the candidate profile before applying.

    Runs the deterministic eligibility gate first (hard filter). If the gate
    FAILs, prints the quoted reasons and exits 1 — the role is not scored and
    not drafted. Otherwise scores the four weighted dimensions via LLM and
    prints the evaluation table, verdict, and recommendation.

    Examples:
        cv-typist evaluate --jd-file job.txt --citizenship Germany
        cv-typist evaluate --jd-file job.txt --visa "EU Blue Card"
        echo "Senior Python..." | cv-typist evaluate
    """
    _configure_logging(verbose, log_format=log_format, log_level=log_level, quiet=quiet)
    log_event(
        logger,
        logging.INFO,
        "request_received",
        "Evaluation requested",
        command="evaluate",
        jd_path=str(jd_file) if jd_file is not None else "stdin",
        model=model,
        provider=provider or "auto",
        api_base=api_base,
        timeout_s=timeout,
        log_format=log_format,
        log_level=log_level
        or ("DEBUG" if verbose else "WARNING" if quiet else "INFO"),
    )

    if jd_file is not None:
        job_description = jd_file.read_text(encoding="utf-8").strip()
        jd_source = jd_file.name
        _log_job_description_loaded(job_description, jd_file)
    else:
        if sys.stdin.isatty():
            typer.echo(
                "❌ No job description provided. Use --jd-file or pipe text to stdin.", err=True
            )
            raise typer.Exit(1)
        job_description = sys.stdin.read().strip()
        jd_source = "stdin"
        _log_job_description_loaded(job_description, None)

    if not job_description:
        typer.echo("❌ Empty job description", err=True)
        raise typer.Exit(1)

    typer.echo(f"📄 Job description loaded from {jd_source} ({len(job_description)} chars)")

    evaluation = _run_evaluation(
        jd_text=job_description,
        profile=profile,
        master_path=master,
        citizenship=citizenship,
        visa=visa,
        clearance=clearance,
        model=model,
        provider=provider,
        api_key=api_key,
        env_var_name=env_var_name,
        api_base=api_base,
        timeout=timeout,
        salary_data=salary_data,
    )

    _print_evaluation(evaluation)

    if not evaluation.eligibility.eligible:
        typer.echo("\n❌ Eligibility gate FAILED — role is not scored and not drafted.", err=True)
        raise typer.Exit(1)

    if not quiet:
        _print_call_guidance()
    raise typer.Exit(0)


@app.command("test-llm")
def test_llm(
    model: str = typer.Option("gpt-4o-mini", help="LLM model name to test"),
    provider: str | None = typer.Option(
        None, help="LLM provider (e.g., opencode_go, opencode, openai, lmstudio)"
    ),
    api_key: str | None = typer.Option(
        None, "--api-key", help="LLM API key (overrides env var)", hidden=True
    ),
    env_var_name: str | None = typer.Option(
        None, "--env-var-name", help="Env var name for API key", hidden=True
    ),
    api_base: str | None = typer.Option(
        None, "--api-base", help="Custom API base URL (e.g., OpenCode Go/Zen gateway)"
    ),
    timeout: float = typer.Option(
        30.0, "--timeout", help="LLM call timeout in seconds (increase for slow models)"
    ),
    log_format: str = typer.Option(
        "text", "--log-format", help="Structured log format: text (key=value) or json (JSON Lines)"
    ),
    log_level: str | None = typer.Option(
        None, "--log-level", help="Log level: DEBUG, INFO, WARNING, ERROR (default INFO)"
    ),
) -> None:
    """Test AI API key validity and chat-completion connectivity.

    Sends one minimal prompt through the configured provider and logs
    structured connectivity diagnostics. Exits non-zero if no usable key or
    connection fails. For OpenCode Go use:
        cv-typist test-llm --provider opencode_go --model deepseek-v4.1-flash
    """
    _configure_logging(
        verbose=False,
        log_format=log_format,
        log_level=log_level,
        quiet=False,
    )
    from ..infra.llm import LiteLLMClient

    client = LiteLLMClient(
        model=model,
        provider=provider,
        api_key=api_key,
        env_var_name=env_var_name,
        api_base=api_base,
        timeout=timeout,
        max_retries=0,
    )
    info = client.connection_info
    diagnostics = dict(info)
    diagnostics["provider"] = provider or "auto"
    diagnostics["timeout_s"] = timeout
    log_event(
        logger,
        logging.INFO,
        "llm_api_key_check",
        "Testing LLM API key and connectivity",
        **diagnostics,
    )
    if client.needs_api_key:
        log_event(
            logger,
            logging.ERROR,
            "llm_test_failed",
            "OpenCode API key missing",
            provider=info.get("provider"),
            model=info.get("model"),
            api_key_present=False,
            hint="Add OPENCODE_API_KEY to .env (never commit .env)",
        )
        typer.echo(
            "❌ OPENCODE_API_KEY is not set. Add it to .env or pass --api-key / --env-var-name.",
            err=True,
        )
        raise typer.Exit(1)

    started = time.perf_counter()
    try:
        reply = client.complete(
            system="You are a connectivity probe. Reply with exactly: pong",
            user="ping",
        )
    except Exception as exc:
        elapsed = time.perf_counter() - started
        hint = llm_error_hint(exc, timeout)
        log_event(
            logger,
            logging.ERROR,
            "llm_test_failed",
            "LLM connectivity test failed",
            provider=info.get("provider"),
            model=info.get("model"),
            api_base=info.get("api_base"),
            latency_ms=round(elapsed * 1000.0, 2),
            error_type=type(exc).__name__,
            cause_type=type(exc.__cause__).__name__ if exc.__cause__ is not None else None,
            error=str(exc)[:500],
            hint=hint or None,
        )
        typer.echo(f"❌ LLM connectivity test failed: {exc}", err=True)
        if hint:
            typer.echo(f"   {hint}", err=True)
        raise typer.Exit(1) from None

    elapsed = time.perf_counter() - started
    log_event(
        logger,
        logging.INFO,
        "llm_test_passed",
        "LLM connectivity test passed",
        provider=info.get("provider"),
        model=info.get("model"),
        api_base=info.get("api_base"),
        latency_ms=round(elapsed * 1000.0, 2),
        reply_chars=len(reply),
        reply_preview=reply[:80],
    )
    typer.echo(
        f"✓ LLM connectivity OK — provider={info.get('provider')} "
        f"model={info.get('model')} base={info.get('api_base')} "
        f"latency={elapsed:.2f}s reply={reply[:40]!r}"
    )


@app.command()
def quick_apply(
    jd_file: Path | None = typer.Option(
        None, "--jd-file", exists=True, help="Job description text file"
    ),
    output_dir: Path = typer.Option(
        Path("output"), "--output-dir", help="Output directory for generated PDF"
    ),
    master: Path = typer.Option(
        _DEFAULT_MASTER_PATH,
        "--master",
        help="Master experience YAML/JSON (default: data/master.yaml)",
    ),
    config: Path = typer.Option(
        Path("data/config_example.yaml"),
        "--config",
        exists=True,
        help="TailoredConfig YAML/JSON",
    ),
    model: str = typer.Option("gpt-4o-mini", help="LLM model name for AI selection"),
    provider: str | None = typer.Option(
        None, help="LLM provider (e.g., openai, anthropic, openrouter)"
    ),
    api_key: str | None = typer.Option(
        None, "--api-key", help="LLM API key (overrides env var)", hidden=True
    ),
    env_var_name: str | None = typer.Option(
        None, "--env-var-name", help="Env var name for API key", hidden=True
    ),
    api_base: str | None = typer.Option(
        None,
        "--api-base",
        help="Custom API base URL (e.g., http://localhost:1234/v1 for LM Studio)",
    ),
    timeout: float = typer.Option(
        30.0, "--timeout", help="LLM call timeout in seconds (increase for slow local models)"
    ),
    generate_summary: bool = typer.Option(False, help="Generate professional summary"),
    enhance_bullets: bool = typer.Option(False, help="Enhance bullet points for impact"),
    cover_letter: bool = typer.Option(False, help="Also generate a cover letter"),
    gap_report: bool = typer.Option(False, help="Generate gap analysis report"),
    optimize: bool = typer.Option(False, "--optimize", help="Run adversarial optimization"),
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Show detailed progress and LLM call logs"
    ),
    quiet: bool = typer.Option(
        False, "--quiet", "-q", help="Suppress all progress output except errors"
    ),
    log_format: str = typer.Option(
        "text", "--log-format", help="Structured log format: text (key=value) or json (JSON Lines)"
    ),
    log_level: str | None = typer.Option(
        None,
        "--log-level",
        help="Log level: DEBUG, INFO, WARNING, ERROR (default INFO; WARNING with --quiet)",
    ),
) -> None:
    """Quick-apply: generate a tailored CV from a job description.

    Reads JD from --jd-file or stdin. Uses default config and master profile.
    Output PDF is saved to --output-dir with an auto-generated filename.

    Examples:
        echo "Senior Python Developer..." | cv-typist quick-apply
        cv-typist quick-apply --jd-file job.txt
        cv-typist quick-apply --jd-file job.txt --output-dir ./my-cvs
    """
    _configure_logging(verbose, log_format=log_format, log_level=log_level, quiet=quiet)
    log_event(
        logger,
        logging.INFO,
        "request_received",
        "Quick-apply requested",
        command="quick_apply",
        master_path=str(master),
        config_path=str(config),
        jd_path=str(jd_file) if jd_file is not None else "stdin",
        output_dir=str(output_dir),
        model=model,
        provider=provider or "auto",
        api_base=api_base,
        timeout_s=timeout,
        generate_summary=generate_summary,
        enhance_bullets=enhance_bullets,
        cover_letter=cover_letter,
        gap_report=gap_report,
        optimize=optimize,
        log_format=log_format,
        log_level=log_level
        or ("DEBUG" if verbose else "WARNING" if quiet else "INFO"),
    )
    from datetime import datetime

    # Read JD from file or stdin
    if jd_file is not None:
        job_description = jd_file.read_text(encoding="utf-8").strip()
        jd_source = jd_file.name
        _log_job_description_loaded(job_description, jd_file)
    else:
        if sys.stdin.isatty():
            typer.echo(
                "❌ No job description provided. Use --jd-file or pipe text to stdin.", err=True
            )
            raise typer.Exit(1)
        job_description = sys.stdin.read().strip()
        jd_source = "stdin"
        _log_job_description_loaded(job_description, None)

    if not job_description:
        typer.echo("❌ Empty job description", err=True)
        raise typer.Exit(1)

    typer.echo(f"📄 Job description loaded from {jd_source} ({len(job_description)} chars)")

    # Load config and master
    master_data = load_master(master)
    config_data = load_config(config)

    # Apply CLI flags to config
    if generate_summary:
        config_data = config_data.model_copy(update={"generate_summary": True})
    if enhance_bullets:
        config_data = config_data.model_copy(update={"enhance_bullets": True})
    if cover_letter:
        config_data = config_data.model_copy(update={"generate_cover_letter": True})
    if gap_report:
        config_data = config_data.model_copy(update={"gap_report": True})
    if optimize:
        config_data = config_data.model_copy(update={"optimization_level": "optimize"})

    # Generate output filename from timestamp
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_file = output_dir / f"cv_{timestamp}.pdf"

    # Build renderer with default template
    templates_dir = Path("templates")
    template_name = "resume.typ.j2"
    renderer = _build_renderer(templates_dir, template_name, config_data)
    verifier = PdfVerifier()

    tracker = PhaseTracker(verbose=verbose, quiet=quiet or log_format == "json", model_name=model)

    cover_letter_pdf_bytes: bytes | None = None
    # Try AI path if possible, fall back to non-AI
    try:
        from ..application.pipeline import Pipeline
        from ..infra.llm import LiteLLMClient

        llm = LiteLLMClient(
            model=model,
            provider=provider,
            api_key=api_key,
            env_var_name=env_var_name,
            api_base=api_base,
            timeout=timeout,
            progress_tracker=tracker,
        )

        # Construct optional agents
        advisor = None
        jd_parser = None
        summary_writer = None
        keyword_optimizer = None
        cover_letter_agent = None
        gap_analysis_agent = None
        bullet_enhancer_agent = None
        section_orderer = None

        # Always parse JD when available
        from ..infra.jd_parser import JDParserAgent

        jd_parser = JDParserAgent(llm=llm)

        if generate_summary:
            from ..infra.summary_writer import SummaryWriter

            summary_writer = SummaryWriter(llm=llm)

        if enhance_bullets:
            from ..infra.bullet_enhancer import BulletEnhancer

            bullet_enhancer_agent = BulletEnhancer(llm=llm)

        from ..infra.keyword_optimizer import KeywordOptimizer

        keyword_optimizer = KeywordOptimizer(llm=llm)

        if cover_letter:
            from ..infra.cover_letter import CoverLetterAgent

            cover_letter_agent = CoverLetterAgent(llm=llm)

        if gap_report:
            from ..infra.gap_analysis import GapAnalysisAgent

            gap_analysis_agent = GapAnalysisAgent(llm=llm)

        from ..infra.section_orderer import SectionOrderer

        section_orderer = SectionOrderer()

        pipeline = Pipeline(
            llm=llm,
            renderer=renderer,
            advisor=advisor,
            jd_parser=jd_parser,
            summary_writer=summary_writer,
            keyword_optimizer=keyword_optimizer,
            template_selector=None,
            cover_letter=cover_letter_agent,
            gap_analysis=gap_analysis_agent,
            bullet_enhancer=bullet_enhancer_agent,
            section_orderer=section_orderer,
            progress_tracker=tracker,
            optimizer=None,
        )
        pipeline.attach_agents(
            optimizer=_build_optimizer(pipeline.instrumented_llm, renderer, PdfVerifier())
        )

        with tempfile.TemporaryDirectory() as tmp:
            artifact = pipeline.run(master_data, job_description, config_data, Path(tmp))

        pdf_bytes = artifact.pdf_bytes
        page_count = artifact.final_page_count
        if artifact.warnings:
            for w in artifact.warnings:
                _emit_human(f"⚠ {w}", log_format)

        # Render cover letter if requested (generated + reviewed inside the pipeline)
        if cover_letter and artifact.cover_letter is not None:
            with tracker.phase("Rendering cover letter") if not quiet else _noop_ctx():
                cl_pdf_path = output_dir / f"cover_letter_{timestamp}.pdf"
                cl_txt_path = output_dir / f"cover_letter_{timestamp}.txt"
                cover_letter_pdf_bytes, cl_page_count = _render_cover_letter_pdf(
                    artifact.cover_letter,
                    pdf_path=cl_pdf_path,
                    txt_path=cl_txt_path,
                    templates_dir=templates_dir,
                )
                typer.echo(f"✉ Cover letter written to {cl_pdf_path} ({cl_page_count} page(s))")

        # Print gap report if requested (already attached to artifact by pipeline)
        if gap_report and artifact.gap_report is not None:
            report = artifact.gap_report
            typer.echo(f"\n📊 Gap Analysis ({report.overall_match_pct:.0f}% match):")
            for item in report.items:
                icon = {"matched": "✅", "partial": "🟡", "unmatched": "❌"}.get(
                    item.status, "❓"
                )
                typer.echo(f"  {icon} {item.requirement}")
                if item.suggestion:
                    typer.echo(f"     💡 {item.suggestion}")

    except Exception as exc:
        # Fall back to non-AI path
        hint = llm_error_hint(exc, timeout)
        detail = f" {hint}" if hint else ""
        log_event(
            logger,
            logging.WARNING,
            "llm_path_failed",
            "LLM path unavailable; using non-AI fallback",
            command="quick_apply",
            error_type=type(exc).__name__,
            error=str(exc)[:500],
            hint=hint or None,
            fallback="non-ai",
        )
        _emit_human(
            f"⚠ LLM not available ({exc}).{detail} Using non-AI path",
            log_format,
        )
        from ..application.loop import HeuristicLoop

        sorted_experiences = sorted(master_data.experiences, key=lambda e: e.priority, reverse=True)
        content = ResolvedContent(
            experiences=sorted_experiences,
            personal=master_data.personal,
            skills=master_data.skills,
            projects=master_data.projects,
            education=master_data.education,
        )
        loop = HeuristicLoop(
            renderer=renderer, verifier=verifier, progress_tracker=tracker if not quiet else None
        )
        with (
            tracker.phase("Fitting layout (heuristic loop)") if not quiet else _noop_ctx(),
            tempfile.TemporaryDirectory() as tmp,
        ):
            artifact = loop.run(content, config_data, Path(tmp))
        # AC #7 (CVT-20): explicit degraded warning on the artifact so
        # the run manifest records the fallback.
        artifact = artifact.model_copy(
            update=_fallback_artifact_update(
                master_data,
                content,
                artifact,
                f"Degraded run: LLM not available ({exc}), non-AI path used",
            )
        )
        pdf_bytes = artifact.pdf_bytes
        page_count = artifact.final_page_count
        if artifact.warnings:
            for w in artifact.warnings:
                _emit_human(f"⚠ {w}", log_format)

    tracker.summary()
    output_dir.mkdir(parents=True, exist_ok=True)
    output_file.write_bytes(pdf_bytes)
    log_event(
        logger,
        logging.INFO,
        "generation_completed",
        "Quick-apply output written",
        command="quick_apply",
        output_path=str(output_file),
        pages=page_count,
        pdf_bytes=len(pdf_bytes),
        warnings=len(artifact.warnings),
        cover_letter=artifact.cover_letter is not None,
        gap_report=artifact.gap_report is not None,
        verification_passed=(
            artifact.verification.passed if artifact.verification is not None else None
        ),
    )
    typer.echo(f"✓ Written {page_count}-page PDF to {output_file}")

    # CVT-24: persist a timestamped run package through the shared writer.
    _persist_run_package(
        master_data=master_data,
        config_data=config_data,
        job_description=job_description,
        artifact=artifact,
        cover_letter_pdf_bytes=cover_letter_pdf_bytes,
        err_output=log_format != "json",
    )


@app.command()
def generate(
    master: Path = typer.Option(
        _DEFAULT_MASTER_PATH,
        "--master",
        help="Master experience YAML/JSON (default: data/master.yaml)",
    ),
    config: Path = typer.Option(
        Path("data/config_example.yaml"),
        "--config",
        exists=True,
        help="TailoredConfig YAML/JSON",
    ),
    output: Path = typer.Option(Path("output/resume.pdf"), help="Output PDF path"),
    templates_dir: Path = typer.Option(Path("templates"), help="Templates directory"),
    template_name: str = typer.Option(
        "resume.typ.j2", help="Jinja2 template filename inside templates directory"
    ),
    jd: Path | None = typer.Option(None, exists=True, help="Job description text file"),
    model: str = typer.Option("gpt-4o-mini", help="LLM model name for AI selection"),
    provider: str | None = typer.Option(
        None, help="LLM provider (e.g., openai, anthropic, openrouter)"
    ),
    api_key: str | None = typer.Option(
        None, "--api-key", help="LLM API key (overrides env var)", hidden=True
    ),
    env_var_name: str | None = typer.Option(
        None, "--env-var-name", help="Env var name for API key", hidden=True
    ),
    api_base: str | None = typer.Option(
        None,
        "--api-base",
        help="Custom API base URL (e.g., http://localhost:1234/v1 for LM Studio)",
    ),
    agentic: bool = typer.Option(False, help="Use AI-guided agentic loop"),
    optimize: bool = typer.Option(False, "--optimize", help="Run adversarial optimization"),
    auto_template: bool = typer.Option(False, help="Auto-select template based on JD"),
    generate_summary: bool = typer.Option(False, help="Generate professional summary"),
    enhance_bullets: bool = typer.Option(False, help="Enhance bullet points for impact"),
    cover_letter: bool = typer.Option(False, help="Also generate a cover letter"),
    cover_letter_only: bool = typer.Option(
        False,
        "--cover-letter-only",
        help="Generate ONLY the cover letter PDF (no CV); requires --jd or stdin",
    ),
    gap_report: bool = typer.Option(False, help="Generate gap analysis report"),
    review: bool = typer.Option(
        False,
        "--review",
        help="Run the application reviewer after drafting (requires --jd)",
    ),
    evaluate: bool = typer.Option(
        False,
        "--evaluate",
        help="Run job evaluation before generation; block (exit 1) if eligibility fails",
    ),
    citizenship: list[str] = typer.Option(
        [], "--citizenship", help="Country of citizenship/permanent residency (repeatable)"
    ),
    visa: list[str] = typer.Option([], "--visa", help="Work visa/permit class held (repeatable)"),
    clearance: list[str] = typer.Option(
        [], "--clearance", help="Security clearance held (repeatable)"
    ),
    salary_data: Path | None = typer.Option(
        None, "--salary-data", exists=True, help="BYO salary_data.json for benchmarks"
    ),
    verify_only: bool = typer.Option(
        False, "--verify-only", help="Verify the existing PDF at --output without regenerating"
    ),
    style_check: bool = typer.Option(
        False,
        "--style-check",
        help="Run deterministic writing-style validation (em-dashes, cliches, source citations)",
    ),
    timeout: float = typer.Option(
        30.0, "--timeout", help="LLM call timeout in seconds (increase for slow local models)"
    ),
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Show detailed progress and LLM call logs"
    ),
    quiet: bool = typer.Option(
        False, "--quiet", "-q", help="Suppress all progress output except errors"
    ),
    log_format: str = typer.Option(
        "text", "--log-format", help="Structured log format: text (key=value) or json (JSON Lines)"
    ),
    log_level: str | None = typer.Option(
        None,
        "--log-level",
        help="Log level: DEBUG, INFO, WARNING, ERROR (default INFO; WARNING with --quiet)",
    ),
) -> None:
    """Generate a PDF from a master experience list and config.

    Without --jd: renders all experiences sorted by priority (no AI).
    With --jd: uses AI SelectionAgent to rank/rephrase, then HeuristicLoop to fit.
    With --verify-only: runs verification on the existing --output PDF and exits.
    With --style-check: runs deterministic writing-style validation; combined with
    --verify-only against a text document it validates the file directly.
    """
    _configure_logging(verbose, log_format=log_format, log_level=log_level, quiet=quiet)
    log_event(
        logger,
        logging.INFO,
        "request_received",
        "Generation requested",
        command="generate",
        master_path=str(master),
        config_path=str(config),
        jd_path=str(jd) if jd is not None else None,
        output_path=str(output),
        templates_dir=str(templates_dir),
        template_name=template_name,
        model=model,
        provider=provider or "auto",
        api_base=api_base,
        timeout_s=timeout,
        agentic=agentic,
        optimize=optimize,
        auto_template=auto_template,
        generate_summary=generate_summary,
        enhance_bullets=enhance_bullets,
        cover_letter=cover_letter,
        cover_letter_only=cover_letter_only,
        gap_report=gap_report,
        review=review,
        evaluate=evaluate,
        verify_only=verify_only,
        style_check=style_check,
        log_format=log_format,
        log_level=log_level
        or ("DEBUG" if verbose else "WARNING" if quiet else "INFO"),
    )

    if (
        verify_only
        and style_check
        and output.suffix.lower()
        in (
            ".txt",
            ".md",
            ".text",
            ".markdown",
        )
    ):
        _run_style_check_only(output)
        return

    master_data = load_master(master)
    config_data = load_config(config)

    # Apply CLI flags to config
    if generate_summary:
        config_data = config_data.model_copy(update={"generate_summary": True})
    if enhance_bullets:
        config_data = config_data.model_copy(update={"enhance_bullets": True})
    if cover_letter:
        config_data = config_data.model_copy(update={"generate_cover_letter": True})
    if gap_report:
        config_data = config_data.model_copy(update={"gap_report": True})
    if optimize:
        config_data = config_data.model_copy(update={"optimization_level": "optimize"})

    if verify_only:
        _run_verify_only(
            output=output,
            master_data=master_data,
            config_data=config_data,
            jd=jd,
            model=model,
            provider=provider,
            api_key=api_key,
            env_var_name=env_var_name,
            api_base=api_base,
            timeout=timeout,
            require_style=style_check,
            templates_dir=templates_dir,
        )
        return

    if cover_letter_only:
        _run_cover_letter_only(
            jd=jd,
            master=master,
            output=output,
            templates_dir=templates_dir,
            model=model,
            provider=provider,
            api_key=api_key,
            env_var_name=env_var_name,
            api_base=api_base,
            timeout=timeout,
            style_check=style_check,
            quiet=quiet,
        )
        return

    if review and jd is None:
        _emit_human("⚠ --review requires --jd; review will be skipped", log_format)

    tracker = PhaseTracker(
        verbose=verbose or agentic,
        quiet=quiet or log_format == "json",
        model_name=model,
    )
    cover_letter_pdf_bytes: bytes | None = None
    renderer = _build_renderer(templates_dir, template_name, config_data)
    verifier = PdfVerifier()

    if jd is not None:
        # AI path: use full Pipeline
        job_description = jd.read_text(encoding="utf-8").strip()
        _log_job_description_loaded(job_description, jd)

        if evaluate:
            evaluation = _run_evaluation(
                jd_text=job_description,
                profile=master,
                master_path=master,
                citizenship=citizenship,
                visa=visa,
                clearance=clearance,
                model=model,
                provider=provider,
                api_key=api_key,
                env_var_name=env_var_name,
                api_base=api_base,
                timeout=timeout,
                salary_data=salary_data,
            )
            _print_evaluation(evaluation)
            if not evaluation.eligibility.eligible:
                _emit_human("\n❌ Eligibility gate FAILED — generation blocked.", log_format)
                raise typer.Exit(1)

        from ..application.pipeline import Pipeline
        from ..infra.llm import LiteLLMClient

        llm = LiteLLMClient(
            model=model,
            provider=provider,
            api_key=api_key,
            env_var_name=env_var_name,
            api_base=api_base,
            timeout=timeout,
            progress_tracker=tracker,
        )

        # Construct optional agents
        advisor = None
        jd_parser = None
        summary_writer = None
        keyword_optimizer = None
        template_selector = None
        cover_letter_agent = None
        gap_analysis_agent = None
        bullet_enhancer_agent = None
        section_orderer = None
        reviewer_agent = None
        review_sources: dict[str, str] = {}

        # CVT-20: construct the pipeline first, then build agents from
        # pipeline.instrumented_llm so all their calls land in telemetry.
        pipeline = Pipeline(
            llm=llm,
            renderer=renderer,
            verifier=verifier,
            progress_tracker=tracker,
        )
        illm = pipeline.instrumented_llm

        if agentic:
            from ..infra.loop_advisor import LoopAdvisor

            advisor = LoopAdvisor(llm=illm)
            config_data = config_data.model_copy(update={"agentic_loop": True})

        # CVT-20 Phase B: one-call consolidated drafter (specialist fallback).
        from ..infra.consolidated_drafter import ConsolidatedDrafter

        consolidated_drafter = ConsolidatedDrafter(llm=illm)

        # Always parse JD when available (cheap LLM call, huge downstream benefit)
        from ..infra.jd_parser import JDParserAgent

        jd_parser = JDParserAgent(llm=illm)

        if review:
            from ..infra.application_reviewer import ApplicationReviewer

            reviewer_agent = ApplicationReviewer(llm=illm)
            config_data = config_data.model_copy(update={"review": True})
            review_sources = _read_review_profile_sources(master)
            typer.echo(f"🔍 Application review enabled ({len(review_sources)} profile sources)")

        if generate_summary:
            from ..infra.summary_writer import SummaryWriter

            summary_writer = SummaryWriter(llm=illm)

        if enhance_bullets:
            from ..infra.bullet_enhancer import BulletEnhancer

            bullet_enhancer_agent = BulletEnhancer(llm=illm)

        from ..infra.keyword_optimizer import KeywordOptimizer

        keyword_optimizer = KeywordOptimizer(llm=illm)

        if auto_template:
            from ..infra.template_selector import TemplateSelector

            template_selector = TemplateSelector()

        if cover_letter:
            from ..infra.cover_letter import CoverLetterAgent

            cover_letter_agent = CoverLetterAgent(llm=illm)

        if gap_report:
            from ..infra.gap_analysis import GapAnalysisAgent

            gap_analysis_agent = GapAnalysisAgent(llm=illm)

        from ..infra.section_orderer import SectionOrderer

        section_orderer = SectionOrderer()

        pipeline.attach_agents(
            advisor=advisor,
            jd_parser=jd_parser,
            summary_writer=summary_writer,
            keyword_optimizer=keyword_optimizer,
            template_selector=template_selector,
            cover_letter=cover_letter_agent,
            gap_analysis=gap_analysis_agent,
            bullet_enhancer=bullet_enhancer_agent,
            section_orderer=section_orderer,
            reviewer=reviewer_agent,
            consolidated_drafter=consolidated_drafter,
            optimizer=_build_optimizer(illm, renderer, verifier),
        )

        # Auto-select template if requested
        if auto_template and template_selector is not None:
            parsed_jd = pipeline.parse_jd(job_description)
            if parsed_jd is not None:
                selected_template = template_selector.select(parsed_jd)
                typer.echo(f"📋 Auto-selected template: {selected_template}")
                renderer = Renderer(templates_dir=templates_dir, template_name=selected_template)
                pipeline._renderer = renderer
                pipeline._loop = __import__(
                    "src.application.loop", fromlist=["HeuristicLoop"]
                ).HeuristicLoop(renderer, verifier=verifier)

        try:
            with tempfile.TemporaryDirectory() as tmp:
                artifact = pipeline.run(
                    master_data,
                    job_description,
                    config_data,
                    Path(tmp),
                    profile_sources=review_sources or None,
                )
        except Exception as exc:
            # AC #7 (CVT-20): LLM failure → deterministic non-AI fallback with
            # an explicit degraded warning (recorded in the run manifest).
            hint = llm_error_hint(exc, timeout)
            detail = f" {hint}" if hint else ""
            log_event(
                logger,
                logging.WARNING,
                "llm_path_failed",
                "LLM generation path failed; using non-AI fallback",
                command="generate",
                error_type=type(exc).__name__,
                error=str(exc)[:500],
                hint=hint or None,
                fallback="non-ai",
            )
            _emit_human(
                f"⚠ LLM path failed ({exc}).{detail} Using non-AI fallback",
                log_format,
            )
            from ..application.loop import HeuristicLoop

            sorted_experiences = sorted(
                master_data.experiences, key=lambda e: e.priority, reverse=True
            )
            content = ResolvedContent(
                summary=master_data.summary,
                experiences=sorted_experiences,
                personal=master_data.personal,
                skills=master_data.skills,
                projects=master_data.projects,
                education=master_data.education,
                section_order=config_data.section_order,
            )
            loop = HeuristicLoop(
                renderer=renderer, verifier=verifier, progress_tracker=tracker if not quiet else None
            )
            with (
                tracker.phase("Fitting layout (heuristic loop)") if not quiet else _noop_ctx(),
                tempfile.TemporaryDirectory() as tmp,
            ):
                artifact = loop.run(content, config_data, Path(tmp))
            artifact = artifact.model_copy(
                update=_fallback_artifact_update(
                    master_data,
                    content,
                    artifact,
                    f"Degraded run: LLM path failed ({exc}), non-AI fallback used",
                )
            )

        pdf_bytes = artifact.pdf_bytes
        page_count = artifact.final_page_count
        if artifact.warnings:
            for w in artifact.warnings:
                _emit_human(f"⚠ {w}", log_format)

        # Render cover letter if requested (generated + reviewed inside the pipeline)
        if cover_letter and artifact.cover_letter is not None:
            with tracker.phase("Rendering cover letter") if not quiet else _noop_ctx():
                cl_pdf_path = output.parent / "cover_letter.pdf"
                cl_txt_path = output.parent / "cover_letter.txt"
                cover_letter_pdf_bytes, cl_page_count = _render_cover_letter_pdf(
                    artifact.cover_letter,
                    pdf_path=cl_pdf_path,
                    txt_path=cl_txt_path,
                    templates_dir=templates_dir,
                )
                typer.echo(f"✉ Cover letter written to {cl_pdf_path} ({cl_page_count} page(s))")
                if not quiet:
                    _verify_cover_letter_pdf(
                        cover_letter_pdf_bytes,
                        templates_dir=templates_dir,
                        style_check=style_check,
                    )

        # Print gap report if requested (already attached to artifact by pipeline)
        if gap_report and artifact.gap_report is not None:
            report = artifact.gap_report
            typer.echo(f"\n📊 Gap Analysis ({report.overall_match_pct:.0f}% match):")
            for item in report.items:
                icon = {"matched": "✅", "partial": "🟡", "unmatched": "❌"}.get(
                    item.status, "❓"
                )
                typer.echo(f"  {icon} {item.requirement}")
                if item.suggestion:
                    typer.echo(f"     💡 {item.suggestion}")
    else:
        # Non-AI path: sort by priority, render with heuristic loop
        from ..application.loop import HeuristicLoop

        content = _content_from_master(master_data, config_data.section_order)
        loop = HeuristicLoop(
            renderer=renderer,
            progress_tracker=tracker if not quiet else None,
            verifier=verifier,
        )
        with (
            tracker.phase("Fitting layout (heuristic loop)") if not quiet else _noop_ctx(),
            tempfile.TemporaryDirectory() as tmp,
        ):
            artifact = loop.run(content, config_data, Path(tmp))
        artifact = artifact.model_copy(
            update=_fallback_artifact_update(
                master_data, content, artifact, source="priority-sort"
            )
        )
        pdf_bytes = artifact.pdf_bytes
        page_count = artifact.final_page_count
        if artifact.warnings:
            for w in artifact.warnings:
                _emit_human(f"⚠ {w}", log_format)

    tracker.summary()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(pdf_bytes)
    log_event(
        logger,
        logging.INFO,
        "generation_completed",
        "Generation output written",
        command="generate",
        output_path=str(output),
        pages=page_count,
        pdf_bytes=len(pdf_bytes),
        warnings=len(artifact.warnings),
        cover_letter=artifact.cover_letter is not None,
        gap_report=artifact.gap_report is not None,
        verification_passed=(
            artifact.verification.passed if artifact.verification is not None else None
        ),
    )
    typer.echo(f"✓ Written {page_count}-page PDF to {output}")

    # CVT-24: every CLI generation also persists a timestamped run package
    # through the shared artifact writer (same as API/Telegram).
    _persist_run_package(
        master_data=master_data,
        config_data=config_data,
        job_description=job_description if jd is not None else None,
        artifact=artifact,
        cover_letter_pdf_bytes=cover_letter_pdf_bytes,
        err_output=log_format != "json",
    )

    if artifact.review_feedback is not None:
        _print_review_summary(artifact.review_feedback, err_warnings=log_format != "json")
    if artifact.verification is not None:
        _print_verification(artifact.verification, err_warnings=log_format != "json")
    if style_check and artifact.verification is not None and not artifact.verification.style_passed:
        _emit_human("❌ Style check FAILED — fix writing before submitting.", log_format)
        raise typer.Exit(1)


@app.command()
def ingest(
    input_file: Path = typer.Option(..., "--input", exists=True, help="PDF or text file to parse"),
    output: Path = typer.Option(Path("data/master.yaml"), "--output", help="Output YAML path"),
    model: str = typer.Option("gpt-4o-mini", help="LLM model name"),
    provider: str | None = typer.Option(
        None, help="LLM provider (e.g., openai, anthropic, openrouter)"
    ),
    api_key: str | None = typer.Option(
        None, "--api-key", help="LLM API key (overrides env var)", hidden=True
    ),
    env_var_name: str | None = typer.Option(
        None, "--env-var-name", help="Env var name for API key", hidden=True
    ),
    api_base: str | None = typer.Option(
        None,
        "--api-base",
        help="Custom API base URL (e.g., http://localhost:1234/v1 for LM Studio)",
    ),
    timeout: float = typer.Option(
        30.0, "--timeout", help="LLM call timeout in seconds (increase for slow local models)"
    ),
    quiet: bool = typer.Option(False, "--quiet", "-q", help="Suppress progress output"),
) -> None:
    """Ingest a PDF or text file and generate a master experience YAML.

    Parses unstructured resume/CV text into a validated MasterExperience YAML file.
    """
    from ..infra.ingestion import IngestionAgent, extract_text_from_pdf
    from ..infra.llm import LiteLLMClient

    tracker = PhaseTracker(quiet=quiet, model_name=model)
    with tracker.phase("Extracting resume text"):
        suffix = input_file.suffix.lower()
        if suffix == ".pdf":
            text = extract_text_from_pdf(str(input_file))
        elif suffix in (".txt", ".md", ".text"):
            text = input_file.read_text(encoding="utf-8")
        else:
            typer.echo(f"⚠ Unknown format {suffix}, treating as plain text", err=True)
            text = input_file.read_text(encoding="utf-8")

    if not text.strip():
        typer.echo("❌ No text extracted from input file", err=True)
        raise typer.Exit(1)

    typer.echo(f"🔍 Parsing {len(text)} characters of text...")
    llm = LiteLLMClient(
        model=model,
        provider=provider,
        api_key=api_key,
        env_var_name=env_var_name,
        api_base=api_base,
        timeout=timeout,
        progress_tracker=tracker,
    )
    agent = IngestionAgent(llm=llm)
    try:
        with tracker.phase("Parsing candidate profile"):
            master = agent.ingest(text)
    except Exception as exc:
        hint = llm_error_hint(exc, timeout)
        typer.echo(f"❌ Ingestion failed: {hint or exc}", err=True)
        raise typer.Exit(1) from exc

    # Write YAML envelope with document_ingest provenance
    from ..infra.master_yaml import build_ingest_envelope, save_master_envelope

    with tracker.phase("Writing master profile"):
        envelope = build_ingest_envelope(master)
        save_master_envelope(envelope, output)
    tracker.summary()

    typer.echo(
        f"✓ Generated master experience YAML ({len(master.experiences)} experiences, "
        f"{len(envelope.provenance)} provenance entries) → {output}"
    )


@app.command()
def edit_master(
    master: Path = typer.Option(
        _DEFAULT_MASTER_PATH,
        "--master",
        help="Master experience YAML/JSON (default: data/master.yaml)",
    ),
    command: str | None = typer.Option(
        None, "--command", help="Single command to execute (non-interactive)"
    ),
) -> None:
    """Edit master profile interactively or via single command.

    Provides a conversational interface to update your master profile without
    manually editing YAML files.

    Examples:
        cv-typist edit-master
        cv-typist edit-master --command "Add experience at Google as Software Engineer"
        cv-typist edit-master --master data/my_profile.yaml
    """
    from ..domain.services.master_profile_service import MasterProfileService
    from ..infra.loader import load_master, save_master

    service = MasterProfileService()
    master_data = load_master(master)

    if command:
        # Single command mode
        try:
            ops = service.parse_update_command(command)
            updated = service.apply_operations(master_data, ops)
            save_master(updated, master)
            typer.echo(f"✓ Applied {len(ops)} operation(s) to {master}")
        except Exception as e:
            typer.echo(f"❌ Error: {e}", err=True)
            raise typer.Exit(1) from None
    else:
        # Interactive mode
        typer.echo("🔧 Master Profile Editor")
        typer.echo("Type 'help' for commands, 'quit' to exit")
        typer.echo()

        while True:
            try:
                user_input = typer.prompt("edit-master")
                if user_input.lower() in ("quit", "exit", "q"):
                    break
                if user_input.lower() == "help":
                    typer.echo("Commands:")
                    typer.echo("  Add experience at [Company] as [Role] from [Start] to [End]")
                    typer.echo("  Add skill [Skill] to [Category]")
                    typer.echo("  Remove experience at [Company]")
                    typer.echo("  Update [field] to [value]")
                    typer.echo("  quit - exit editor")
                    continue

                ops = service.parse_update_command(user_input)
                updated = service.apply_operations(master_data, ops)

                # Preview changes
                typer.echo("Preview of changes:")
                for op in ops:
                    typer.echo(f"  - {op.operation} {op.target}: {op.value or op.target_id}")

                # Confirm
                if typer.confirm("Apply changes?"):
                    master_data = updated
                    save_master(master_data, master)
                    typer.echo("✓ Changes saved")
                else:
                    typer.echo("✗ Changes discarded")

            except ValueError as e:
                typer.echo(f"❌ Error: {e}", err=True)
            except Exception as e:
                typer.echo(f"❌ Unexpected error: {e}", err=True)
                raise typer.Exit(1) from None


def _run_profile_command(editor: ProfileEditor, raw: str) -> list[str]:
    """Execute a single profile-editor command; returns output lines."""
    raw = raw.strip()
    parts = raw.split(maxsplit=2)
    verb = parts[0].lower() if parts else ""

    if verb in ("quit", "exit", "q"):
        return ["quit"]
    if verb in ("help",):
        return [
            "Commands:",
            "  list                                     show profile summary",
            "  show <section>                           show a section (identity, experience, skills, ...)",
            "  validate                                 check profile consistency",
            "  set <path> <value>                       e.g. identity.email, experience.exp-001.role,",
            "                                           skills.Languages, career_goals, config.max_pages",
            "  add skill <skill> [to <category>]        add a skill",
            "  remove skill <skill> [from <category>]   remove a skill",
            "  add experience <company> [as <role>]     add an experience",
            "  remove experience <id-or-company>        remove an experience",
            "  quit                                     exit editor",
        ]
    if verb in ("list",):
        return editor.section_summary()
    if verb in ("show",):
        if len(parts) < 2:
            return ["Usage: show <section>"]
        return editor.show_section(parts[1])
    if verb in ("validate",):
        warnings = editor.validate()
        if warnings:
            return ["⚠ Profile warnings:"] + [f"  - {w}" for w in warnings]
        return ["✓ Profile is consistent"]

    if len(parts) < 2:
        raise ValueError(f"Could not parse command: {raw!r}")

    if verb == "set":
        if len(parts) < 3:
            raise ValueError("Usage: set <path> <value>")
        result = editor.set(parts[1], parts[2])
        warnings = editor.validate()
        output = [f"✓ {result}"]
        output += [f"  ⚠ {w}" for w in warnings]
        return output

    if verb in ("add", "remove"):
        if len(parts) < 2:
            raise ValueError(f"Usage: {verb} <target> ...")
        target = parts[1]
        rest = parts[2].strip() if len(parts) > 2 else ""
        if target == "skill":
            body = rest
            if " to " in body.lower():
                skill, category = body.rsplit(" to ", 1)
                skill, category = skill.strip(), category.strip()
            elif " from " in body.lower():
                skill, category = body.rsplit(" from ", 1)
                skill, category = skill.strip(), category.strip()
            else:
                skill, category = body, "General"
            result = (
                editor.add_skill(skill, category)
                if verb == "add"
                else editor.remove_skill(skill, category)
            )
        elif target == "experience":
            if verb == "add":
                if " as " in rest.lower():
                    company, role = rest.rsplit(" as ", 1)
                    result = editor.add_experience(company.strip(), role.strip())
                else:
                    result = editor.add_experience(rest)
            else:
                result = editor.remove_experience(rest)
        else:
            raise ValueError(f"Unknown {verb} target {target!r}; expected 'skill' or 'experience'")
        warnings = editor.validate()
        output = [f"✓ {result}"]
        output += [f"  ⚠ {w}" for w in warnings]
        return output

    raise ValueError(f"Could not parse command: {raw!r}")


@app.command()
def profile_edit(
    profile: Path = typer.Option(
        _DEFAULT_MASTER_PATH,
        "--profile",
        help="Candidate profile YAML/JSON (default: data/master.yaml)",
    ),
    validate: bool = typer.Option(
        False, "--validate", help="Validate the profile and exit (no editing)"
    ),
    command: str | None = typer.Option(
        None, "--command", help="Single command to execute (non-interactive)"
    ),
) -> None:
    """Edit the candidate profile (data/master.yaml is the source of truth).

    The profile lives at data/master.yaml and is the only place user facts are
    stored.  Every edit is validated and recorded as [source: user_confirmed].

    Examples:
        cv-typist profile-edit
        cv-typist profile-edit --validate
        cv-typist profile-edit --command "set identity.email jordan@example.com"
        cv-typist profile-edit --command "add skill Rust to Languages"
    """
    editor = ProfileEditor(profile)

    if validate:
        warnings = editor.validate()
        if warnings:
            for w in warnings:
                typer.echo(f"⚠ {w}", err=True)
            raise typer.Exit(1)
        typer.echo(f"✓ {profile} is consistent")
        return

    if command:
        try:
            output = _run_profile_command(editor, command)
            if output and output[0].lower() == "quit":
                return
            editor.save()
            for line in output:
                typer.echo(line)
            typer.echo(f"✓ Saved to {profile}")
        except Exception as e:
            typer.echo(f"❌ Error: {e}", err=True)
            raise typer.Exit(1) from e
        return

    typer.echo("🔧 Profile Editor (single source of truth)")
    typer.echo(f"Profile: {profile}")
    typer.echo("Type 'help' for commands, 'quit' to exit")
    typer.echo()

    while True:
        try:
            user_input = typer.prompt("profile-edit")
            if not user_input.strip():
                continue
            output = _run_profile_command(editor, user_input)
            if output and output[0].lower() == "quit":
                break
            editor.save()
            for line in output:
                typer.echo(line)
        except ValueError as e:
            typer.echo(f"❌ Error: {e}", err=True)
        except Exception as e:
            typer.echo(f"❌ Unexpected error: {e}", err=True)
            raise typer.Exit(1) from e

    typer.echo(f"✓ Profile saved to {profile}")


@app.command("profile-view")
def profile_view(
    profile: Path = typer.Option(
        _DEFAULT_MASTER_PATH,
        "--profile",
        help="Candidate profile YAML/JSON (default: data/master.yaml)",
    ),
    output: Path | None = typer.Option(
        None, "--output", help="Write rendered Markdown to file (default: stdout)"
    ),
) -> None:
    """Render a read-only Markdown view of the candidate profile.

    Reads data/master.yaml and generates a human-readable Markdown projection.
    The Markdown is a read-only view — it is not an editable input or
    synchronization partner.

    Examples:
        cv-typist profile-view
        cv-typist profile-view --output profile.md
    """
    from ..infra.loader import load_master
    from ..infra.profile_loader import CandidateProfile, Fact, serialize_profile

    master = load_master(profile)
    facts: list[Fact] = []
    # Rebuild facts from envelope provenance if available
    try:
        from ..infra.master_yaml import load_master_envelope

        envelope = load_master_envelope(profile)
        facts = [Fact(path=k, value=v, source=v) for k, v in envelope.provenance.items()]
    except Exception as exc:
        typer.echo(f"⚠ Could not load envelope provenance from {profile}: {exc}", err=True)

    candidate = CandidateProfile(master=master, facts=facts)
    md_text = serialize_profile(candidate)

    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(md_text, encoding="utf-8")
        typer.echo(f"✓ Profile view written to {output}")
    else:
        typer.echo(md_text)


@app.command()
def add_template(
    source: Path = typer.Option(
        ..., "--source", exists=True, help="Template source file (.typ or .tex) to register"
    ),
    name: str | None = typer.Option(
        None, "--name", help="Template name (default: source file stem)"
    ),
    source_ext: str | None = typer.Option(
        None, "--source-ext", help="Source extension (default: from --source suffix)"
    ),
    compile_cmd: str | None = typer.Option(
        None,
        "--compile-cmd",
        help="Compile command containing {file} (default by extension: typst/lualatex)",
    ),
    fonts_dir: str | None = typer.Option(
        None, "--fonts-dir", help="Fonts directory relative to the template dir"
    ),
    style_rule: list[str] = typer.Option(
        [],
        "--style-rule",
        help="Style rule KEY=VALUE (repeatable; required:/absent:/regex:/advisory)",
    ),
    pitfall: list[str] = typer.Option([], "--pitfall", help="Known pitfall phrase (repeatable)"),
    page_limit: int = typer.Option(1, "--page-limit", help="Recommended maximum page count"),
    redact: list[str] = typer.Option(
        [],
        "--redact",
        help="Redact personal data VALUE=PLACEHOLDER into [PLACEHOLDER] tokens (repeatable)",
    ),
    templates_dir: Path = typer.Option(
        Path("templates"), "--templates-dir", help="Templates directory"
    ),
    config: Path | None = typer.Option(
        None, "--config", exists=True, help="Config YAML/JSON to set active_template on save"
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Show detailed progress and logs"),
) -> None:
    """Register a template with a manifest and mandatory test compile.

    Interviews for the manifest fields (or reads them from flags), redacts any
    personal data into [PLACEHOLDER] tokens so the template is safe to
    commit/share, runs a mandatory test compile with placeholder substitution,
    then saves templates/<name>/ + manifest.toml. With --config, sets
    active_template in the config file.

    Examples:
        cv-typist add-template --source templates/ats-friendly-resume/main.typ \\
            --name ats --compile-cmd "typst compile {file}" --config data/config.yaml
    """
    _configure_logging(verbose)

    resolved_ext = source_ext or source.suffix or ".typ"
    if not resolved_ext.startswith("."):
        resolved_ext = "." + resolved_ext
    resolved_cmd = compile_cmd or DEFAULT_COMPILE_CMDS.get(resolved_ext)
    if resolved_cmd is None:
        typer.echo(
            f"❌ No default compile command for {resolved_ext!r}; pass --compile-cmd", err=True
        )
        raise typer.Exit(1)

    template_name = name or source.stem
    source_text = source.read_text(encoding="utf-8")

    # Parse redaction pairs VALUE=PLACEHOLDER → {value: placeholder}
    redactions: dict[str, str] = {}
    for item in redact:
        if "=" not in item:
            typer.echo(f"❌ --redact must be VALUE=PLACEHOLDER, got {item!r}", err=True)
            raise typer.Exit(1)
        value, placeholder = item.split("=", 1)
        redactions[value.strip()] = placeholder.strip().strip("[]")

    sanitized_source = redact_personal_data(source_text, redactions)

    style_rules: dict[str, str] = {}
    for item in style_rule:
        if "=" not in item:
            typer.echo(f"❌ --style-rule must be KEY=VALUE, got {item!r}", err=True)
            raise typer.Exit(1)
        key, value = item.split("=", 1)
        style_rules[key.strip()] = value.strip()

    manifest = TemplateManifest(
        name=template_name,
        source_ext=resolved_ext,
        compile_cmd=resolved_cmd,
        fonts_dir=fonts_dir,
        style_rules=style_rules,
        page_limit=page_limit,
        known_pitfalls=list(pitfall),
    )
    manifest.validate()

    # Mandatory test compile with placeholder substitution.
    typer.echo(f"🧪 Test-compiling {template_name!r} with {resolved_cmd!r} ...")
    test_source = substitute_placeholders(
        sanitized_source, dummy_placeholder_values(sanitized_source)
    )
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp)
        test_file = scratch / f"test{resolved_ext}"
        test_file.write_text(test_source, encoding="utf-8")
        try:
            pdf_path = run_compile(resolved_cmd, test_file, scratch)
        except Exception as exc:
            typer.echo(f"❌ Test compile FAILED: {exc}", err=True)
            raise typer.Exit(1) from None
        typer.echo(f"✅ Test compile OK → {pdf_path.name}")

    # Save template directory + manifest.
    template_dir = templates_dir / template_name
    template_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = template_dir / "manifest.toml"
    manifest_path.write_text(manifest.to_toml(), encoding="utf-8")
    source_name = f"main{resolved_ext}"
    (template_dir / source_name).write_text(sanitized_source, encoding="utf-8")
    typer.echo(f"✓ Registered template → {template_dir}")
    typer.echo(f"  manifest: {manifest_path}")
    typer.echo(f"  source:   {template_dir / source_name}")

    # Optionally set active_template in a config file.
    if config is not None:
        config_data = load_config(config)
        config_data = config_data.model_copy(update={"active_template": template_name})
        save_config(config_data, config)
        typer.echo(f"✓ active_template = {template_name!r} saved to {config}")


outcome_app = typer.Typer(
    name="outcome",
    help="Record application results, draft follow-ups and thank-you notes.",
    no_args_is_help=True,
)


@outcome_app.command("record")
def outcome_record(
    company: str = typer.Argument(..., help="Company name"),
    role: str = typer.Argument(..., help="Role / job title"),
    status: str = typer.Argument(..., help="interview | offer | rejection | silence"),
    date_applied: Annotated[
        str | None,
        typer.Option("--date-applied", help="Application date (YYYY-MM-DD, default: today)"),
    ] = None,
    notes: Annotated[str | None, typer.Option("--notes", help="Optional outcome note")] = None,
    cv: Annotated[Path | None, typer.Option("--cv", exists=True, help="Submitted CV PDF")] = None,
    cover_letter: Annotated[
        Path | None, typer.Option("--cover-letter", exists=True, help="Submitted cover letter PDF")
    ] = None,
    jd: Annotated[Path | None, typer.Option("--jd", exists=True, help="Job posting text")] = None,
    evaluation: Annotated[
        Path | None,
        typer.Option(
            "--evaluation", exists=True, help="Evaluation.md (YAML dump of JobEvaluation)"
        ),
    ] = None,
    root: Annotated[Path | None, typer.Option("--root", help="Tracker root directory")] = None,
) -> None:
    """Record an application result and archive the submitted documents.

    Writes documents/applications/{company}_{role}/ with cv.pdf, cover_letter.pdf,
    job_posting.txt, evaluation.md and outcome.md, then updates job_search_tracker.csv.

    Examples:
        cv-typist outcome record "Acme Corp" "Backend Engineer" interview \\
            --cv output/cv.pdf --jd job.txt --notes "Recruiter call scheduled"
    """
    if status not in ("interview", "offer", "rejection", "silence"):
        typer.echo("❌ status must be one of: interview, offer, rejection, silence", err=True)
        raise typer.Exit(1)

    applied_date = _parse_date_or_today(date_applied)

    tracker = ApplicationTracker(root or Path("documents"))
    evaluation_obj = load_evaluation_from_yaml(evaluation) if evaluation is not None else None

    record = record_outcome(
        tracker,
        company=company,
        role=role,
        status=ApplicationStatus(status),
        occurred_on=applied_date,
        notes=notes,
        cv_pdf=cv,
        cover_letter_pdf=cover_letter,
        job_posting=jd,
        evaluation=evaluation_obj,
        evaluation_md=evaluation,
    )

    layout = tracker.layout(company, role)
    typer.echo(f"✓ Recorded {status} for {role} at {company}")
    typer.echo(f"  Archive: {layout.dir}")
    typer.echo(f"  Tracker: {tracker.tracker_path}")
    typer.echo(f"  Status:  {record.status.value}")


@outcome_app.command("followup")
def outcome_followup(
    root: Annotated[Path | None, typer.Option("--root", help="Tracker root directory")] = None,
    days: Annotated[
        int,
        typer.Option(
            "--days", help="Only surface applications without update for at least this many days"
        ),
    ] = 10,
    send: Annotated[
        bool, typer.Option("--send", help="Record the follow-up as sent (marks the tracker note)")
    ] = False,
) -> None:
    """Surface open applications past the follow-up threshold and draft follow-ups.

    Drafts are deterministic and grounded ONLY in archived materials (CV text
    read back via pypdf + job posting keywords). Max 2 follow-ups per application.

    Examples:
        cv-typist outcome followup
        cv-typist outcome followup --days 14 --send
    """
    tracker = ApplicationTracker(root or Path("documents"))
    today = _today()
    due: list[FollowUpDraft] = []
    for record in tracker.read_records():
        draft = draft_follow_up(
            tracker,
            company=record.company,
            role=record.role,
            today=today,
            threshold_days=days,
        )
        if draft is not None:
            due.append(draft)

    if not due:
        typer.echo("✓ No applications are due for a follow-up right now.")
        return

    typer.echo(f"📬 {len(due)} application(s) due for follow-up:")
    for draft in due:
        typer.echo(f"\n  {draft.subject}")
        if draft.grounded_claims:
            typer.echo("  Grounded claims: " + "; ".join(draft.grounded_claims))
        typer.echo("  " + draft.body.replace("\n", "\n  "))
        if send:
            mark_follow_up_sent(
                tracker,
                company=draft.company,
                role=draft.role,
                sent_on=today,
            )
            typer.echo("  → marked as sent")

    if send:
        typer.echo("\n✓ Follow-ups recorded in tracker notes.")


@outcome_app.command("thank-you")
def outcome_thank_you(
    company: str = typer.Argument(..., help="Company name"),
    role: str = typer.Argument(..., help="Role / job title"),
    root: Annotated[Path | None, typer.Option("--root", help="Tracker root directory")] = None,
) -> None:
    """Draft a thank-you note after an interview or offer milestone."""
    tracker = ApplicationTracker(root or Path("documents"))
    draft = draft_thank_you(tracker, company=company, role=role)
    if draft is None:
        typer.echo(
            f"❌ No interview/offer recorded for {role} at {company}. "
            "Record it first with `cv-typist outcome record`.",
            err=True,
        )
        raise typer.Exit(1)
    typer.echo(f"✉ {draft.subject}")
    typer.echo(draft.body)


setup_app = typer.Typer(
    name="setup",
    help="Calibrate the fit framework from recorded outcomes.",
    no_args_is_help=True,
)

feedback_app = typer.Typer(
    name="feedback",
    help="Record candidate feedback against a generation run.",
    invoke_without_command=True,
)


def _feedback_service(feedback_dir: Path, runs_dir: Path, master: Path):
    from ..domain.services.master_profile_service import MasterProfileService
    from ..evals.feedback import FeedbackService
    from ..evals.storage import JsonlFeedbackStore

    return FeedbackService(
        store=JsonlFeedbackStore(feedback_dir=feedback_dir, runs_dir=runs_dir),
        master_path=master,
        profile_service=MasterProfileService(),
    )


@feedback_app.callback()
def feedback_record(
    ctx: typer.Context,
    run_id: Annotated[str | None, typer.Option("--run-id")] = None,
    outcome: Annotated[str | None, typer.Option("--outcome")] = None,
    rating: Annotated[int | None, typer.Option("--rating", min=1, max=5)] = None,
    note: Annotated[str, typer.Option("--note")] = "",
    feedback_dir: Annotated[Path, typer.Option("--feedback-dir")] = Path("output/feedback"),
    runs_dir: Annotated[Path, typer.Option("--runs-dir")] = Path("output/runs"),
    master: Annotated[Path, typer.Option("--master")] = Path("data/master.yaml"),
) -> None:
    if ctx.invoked_subcommand is not None:
        return
    if run_id is None or outcome is None:
        typer.echo("❌ --run-id and --outcome are required", err=True)
        raise typer.Exit(2)

    from ..domain.feedback import FeedbackEvent, FeedbackOutcome, FeedbackSource

    normalized = "reported_error" if outcome == "error" else outcome
    selected = FeedbackOutcome(normalized)
    event = FeedbackEvent(
        run_id=run_id,
        outcome=selected,
        rating=rating,
        note=note,
        source=FeedbackSource.CLI,
        actor="candidate",
    )
    _feedback_service(feedback_dir, runs_dir, master).record_event(event)
    typer.echo(f"✓ Recorded {selected.value} feedback for run {run_id}")


@feedback_app.command("correct")
def feedback_correct(
    run_id: Annotated[str, typer.Option("--run-id")],
    fact_path: Annotated[str, typer.Option("--fact-path")],
    current_value: Annotated[str, typer.Option("--current")],
    proposed_value: Annotated[str, typer.Option("--proposed")],
    evidence: Annotated[str, typer.Option("--evidence")],
    yes: Annotated[bool, typer.Option("--yes", help="Confirm the displayed correction")] = False,
    feedback_dir: Annotated[Path, typer.Option("--feedback-dir")] = Path("output/feedback"),
    runs_dir: Annotated[Path, typer.Option("--runs-dir")] = Path("output/runs"),
    master: Annotated[Path, typer.Option("--master")] = Path("data/master.yaml"),
) -> None:
    from ..domain.feedback import CandidateCorrection, FeedbackSource
    from ..evals.feedback import CorrectionDecision

    service = _feedback_service(feedback_dir, runs_dir, master)
    preview = service.preview_correction(
        CandidateCorrection(
            fact_path=fact_path,
            current_value=current_value,
            proposed_value=proposed_value,
            evidence=evidence,
        )
    )
    typer.echo("Correction preview:")
    typer.echo(f"  Before: {preview.rendered_before}")
    typer.echo(f"  After:  {preview.rendered_after}")
    confirmed = yes or typer.confirm("Apply this correction to the master profile?")
    decision = CorrectionDecision.CONFIRM if confirmed else CorrectionDecision.REJECT
    service.record_correction(
        run_id=run_id,
        preview=preview,
        decision=decision,
        source=FeedbackSource.CLI,
        actor="candidate",
    )
    typer.echo("✓ Correction applied" if confirmed else "✓ Correction rejected; master unchanged")


@setup_app.command("calibration")
def setup_calibration(
    root: Annotated[Path | None, typer.Option("--root", help="Tracker root directory")] = None,
    min_resolved: Annotated[
        int, typer.Option("--min-resolved", help="Minimum resolved applications")
    ] = 5,
) -> None:
    """Suggest fit-framework weight adjustments from real outcomes.

    Reads archived evaluation.md files + tracker statuses. Applications that
    reached interview/offer are positive; rejection/silence/withdrawn are not.
    Output is advisory only — this command never edits skills/job_evaluation.md.

    Examples:
        cv-typist setup calibration
        cv-typist setup calibration --min-resolved 3
    """
    tracker = ApplicationTracker(root or Path("documents"))
    result = calibrate(tracker, min_resolved=min_resolved)
    _print_calibration(result)


def _print_calibration(result: CalibrationResult) -> None:
    """Pretty-print a CalibrationResult."""
    typer.echo("\n📊 Fit Framework Calibration")
    typer.echo(
        f"  Resolved applications with evaluations: {result.n_resolved} "
        f"(positive: {result.n_positive})"
    )
    if not result.suggestions:
        typer.echo(f"  {result.message}")
        return
    typer.echo("\n  Suggested weight rebalance:")
    for suggestion in result.suggestions:
        typer.echo(
            f"    • {suggestion.dimension.replace('_', ' ')}: "
            f"{suggestion.current_weight * 100:.0f}% → "
            f"{suggestion.suggested_weight * 100:.0f}%"
        )
        typer.echo(f"      {suggestion.rationale}")
    typer.echo(f"\n  {result.message}")


def _parse_date_or_today(value: str | None) -> date:
    """Parse a YYYY-MM-DD date or return today."""
    if value:
        try:
            return date.fromisoformat(value)
        except ValueError:
            typer.echo(f"❌ Invalid date {value!r} (expected YYYY-MM-DD)", err=True)
            raise typer.Exit(1) from None
    return _today()


def _today() -> date:
    return date.today()


app.add_typer(outcome_app)
app.add_typer(setup_app)
app.add_typer(feedback_app)


def main() -> None:
    """CLI entry point: load ``.env`` once, record non-secret diagnostics, run Typer."""
    global _ENV_BOOTSTRAP_INFO
    from dotenv import find_dotenv, load_dotenv

    env_path = find_dotenv(usecwd=True)
    loaded = load_dotenv()
    _ENV_BOOTSTRAP_INFO = {
        "path": env_path or None,
        "found": bool(env_path),
        "loaded": bool(loaded),
        "keys_present": [key for key in _TRACKED_ENV_KEYS if os.environ.get(key)],
    }
    app()


if __name__ == "__main__":
    main()
