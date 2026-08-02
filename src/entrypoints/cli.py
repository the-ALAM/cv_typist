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

from __future__ import annotations

import logging
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import typer

from ..domain.models import MasterExperience, ResolvedContent
from ..domain.verification import KeywordStatus, VerificationResult
from ..infra.loader import default_profile_path, load_config, load_master
from ..infra.profile_editor import ProfileEditor
from ..infra.progress import PhaseTracker
from ..infra.renderer import Renderer
from ..infra.verifier import PdfVerifier, verify_pdf_output

app = typer.Typer(name="cv-typist", help="Agentic CV tailoring engine (ACTE)")


def _content_from_master(master: MasterExperience) -> ResolvedContent:
    """Build ResolvedContent from a master profile, sorted by priority (no AI)."""
    sorted_experiences = sorted(master.experiences, key=lambda e: e.priority, reverse=True)
    return ResolvedContent(
        experiences=sorted_experiences,
        personal=master.personal,
        skills=master.skills,
        projects=master.projects,
        education=master.education,
    )


def _print_verification(result: VerificationResult) -> None:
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
        typer.echo(f"  ⚠ {warning}", err=True)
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
) -> None:
    """Verify an existing PDF without regenerating. Exits non-zero on failure."""
    if not output.exists():
        typer.echo(f"❌ --output {output} not found", err=True)
        raise typer.Exit(1)

    from ..application.loop import derive_candidate_skills

    content = _content_from_master(master_data)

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
            parsed = JDParserAgent(llm=llm).parse(jd.read_text(encoding="utf-8").strip())
            jd_keywords = [
                *( (skill.name, 1.0) for skill in parsed.required_skills if skill.name ),
                *( (skill.name, 0.5) for skill in parsed.preferred_skills if skill.name ),
            ]
        except Exception as exc:
            typer.echo(f"⚠ JD parsing failed for verification: {exc}", err=True)

    result = verify_pdf_output(
        output.read_bytes(),
        config_data.max_pages,
        jd_keywords,
        contact=content.personal,
        section_order=content.section_order,
        candidate_skills=derive_candidate_skills(content),
    )
    _print_verification(result)
    raise typer.Exit(0 if result.passed else 1)


def _configure_logging(verbose: bool) -> None:
    """Configure logging once per CLI invocation.

    Structured format with timestamps, level, and module.
    Warnings and errors always show; info-level only with --verbose.
    """
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.WARNING,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stderr,
    )


@contextmanager
def _noop_ctx() -> Iterator[None]:
    """No-op context manager for when progress is suppressed."""
    yield


@app.command()
def quick_apply(
    jd_file: Path | None = typer.Option(
        None, "--jd-file", exists=True, help="Job description text file"
    ),
    output_dir: Path = typer.Option(
        Path("output"), "--output-dir", help="Output directory for generated PDF"
    ),
    master: Path = typer.Option(
        Path("data/master_example.yaml"),
        "--master",
        exists=True,
        help="Master experience YAML/JSON",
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
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Show detailed progress and LLM call logs"
    ),
    quiet: bool = typer.Option(
        False, "--quiet", "-q", help="Suppress all progress output except errors"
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
    _configure_logging(verbose)
    from datetime import datetime

    # Read JD from file or stdin
    if jd_file is not None:
        job_description = jd_file.read_text(encoding="utf-8").strip()
        jd_source = jd_file.name
    else:
        if sys.stdin.isatty():
            typer.echo(
                "❌ No job description provided. Use --jd-file or pipe text to stdin.", err=True
            )
            raise typer.Exit(1)
        job_description = sys.stdin.read().strip()
        jd_source = "stdin"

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

    # Generate output filename from timestamp
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_file = output_dir / f"cv_{timestamp}.pdf"

    # Build renderer with default template
    templates_dir = Path("templates")
    template_name = "resume.typ.j2"
    renderer = Renderer(templates_dir=templates_dir, template_name=template_name)

    tracker = PhaseTracker(verbose=verbose, quiet=quiet, model_name=model)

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
        )

        with tempfile.TemporaryDirectory() as tmp:
            artifact = pipeline.run(master_data, job_description, config_data, Path(tmp))

        pdf_bytes = artifact.pdf_bytes
        page_count = artifact.final_page_count
        if artifact.warnings:
            for w in artifact.warnings:
                typer.echo(f"⚠ {w}", err=True)

        # Generate cover letter if requested
        if cover_letter and cover_letter_agent is not None:
            with tracker.phase("Generating cover letter") if not quiet else _noop_ctx():
                parsed_jd = pipeline.parse_jd(job_description)
                resolved = ResolvedContent(
                    experiences=master_data.experiences,
                    personal=master_data.personal,
                    skills=master_data.skills,
                )
                cover = pipeline.generate_cover_letter(resolved, parsed_jd)
                if cover is not None:
                    cl_path = output_dir / f"cover_letter_{timestamp}.txt"
                    cl_path.write_text(cover.body, encoding="utf-8")
                    typer.echo(f"✉ Cover letter written to {cl_path}")

        # Generate gap report if requested
        if gap_report and gap_analysis_agent is not None:
            with tracker.phase("Analyzing skill gaps") if not quiet else _noop_ctx():
                parsed_jd = pipeline.parse_jd(job_description)
                if parsed_jd is not None:
                    report = pipeline.analyze_gaps(master_data, parsed_jd)
                    if report is not None:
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
        typer.echo(f"⚠ LLM not available ({exc}), using non-AI path", err=True)
        from ..application.loop import HeuristicLoop

        sorted_experiences = sorted(master_data.experiences, key=lambda e: e.priority, reverse=True)
        content = ResolvedContent(
            experiences=sorted_experiences,
            personal=master_data.personal,
            skills=master_data.skills,
            projects=master_data.projects,
            education=master_data.education,
        )
        loop = HeuristicLoop(renderer=renderer, progress_tracker=tracker if not quiet else None)
        with tracker.phase("Fitting layout (heuristic loop)") if not quiet else _noop_ctx():
            with tempfile.TemporaryDirectory() as tmp:
                artifact = loop.run(content, config_data, Path(tmp))
        pdf_bytes = artifact.pdf_bytes
        page_count = artifact.final_page_count
        if artifact.warnings:
            for w in artifact.warnings:
                typer.echo(f"⚠ {w}", err=True)

    tracker.summary()
    output_dir.mkdir(parents=True, exist_ok=True)
    output_file.write_bytes(pdf_bytes)
    typer.echo(f"✓ Written {page_count}-page PDF to {output_file}")


@app.command()
def generate(
    master: Path = typer.Option(..., exists=True, help="Master experience YAML/JSON"),
    config: Path = typer.Option(..., exists=True, help="TailoredConfig YAML/JSON"),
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
    auto_template: bool = typer.Option(False, help="Auto-select template based on JD"),
    generate_summary: bool = typer.Option(False, help="Generate professional summary"),
    enhance_bullets: bool = typer.Option(False, help="Enhance bullet points for impact"),
    cover_letter: bool = typer.Option(False, help="Also generate a cover letter"),
    gap_report: bool = typer.Option(False, help="Generate gap analysis report"),
    verify_only: bool = typer.Option(
        False, "--verify-only", help="Verify the existing PDF at --output without regenerating"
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
) -> None:
    """Generate a PDF from a master experience list and config.

    Without --jd: renders all experiences sorted by priority (no AI).
    With --jd: uses AI SelectionAgent to rank/rephrase, then HeuristicLoop to fit.
    With --verify-only: runs verification on the existing --output PDF and exits.
    """
    _configure_logging(verbose)

    master_data = load_master(master)
    config_data = load_config(config)

    # Apply CLI flags to config
    if generate_summary:
        config_data = config_data.model_copy(update={"generate_summary": True})
    if enhance_bullets:
        config_data = config_data.model_copy(update={"enhance_bullets": True})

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
        )
        return

    tracker = PhaseTracker(
        verbose=verbose or agentic,
        quiet=quiet,
        model_name=model,
    )
    renderer = Renderer(templates_dir=templates_dir, template_name=template_name)
    verifier = PdfVerifier()

    if jd is not None:
        # AI path: use full Pipeline
        job_description = jd.read_text(encoding="utf-8").strip()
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
        if agentic:
            from ..infra.loop_advisor import LoopAdvisor

            advisor = LoopAdvisor(llm=llm)
            config_data = config_data.model_copy(update={"agentic_loop": True})

        jd_parser = None
        summary_writer = None
        keyword_optimizer = None
        template_selector = None
        cover_letter_agent = None
        gap_analysis_agent = None
        bullet_enhancer_agent = None
        section_orderer = None

        # Always parse JD when available (cheap LLM call, huge downstream benefit)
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

        if auto_template:
            from ..infra.template_selector import TemplateSelector

            template_selector = TemplateSelector()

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
            template_selector=template_selector,
            cover_letter=cover_letter_agent,
            gap_analysis=gap_analysis_agent,
            bullet_enhancer=bullet_enhancer_agent,
            section_orderer=section_orderer,
            verifier=verifier,
            progress_tracker=tracker,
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

        with tempfile.TemporaryDirectory() as tmp:
            artifact = pipeline.run(master_data, job_description, config_data, Path(tmp))

        pdf_bytes = artifact.pdf_bytes
        page_count = artifact.final_page_count
        if artifact.warnings:
            for w in artifact.warnings:
                typer.echo(f"⚠ {w}", err=True)

        # Generate cover letter if requested
        if cover_letter and cover_letter_agent is not None:
            with tracker.phase("Generating cover letter") if not quiet else _noop_ctx():
                parsed_jd = pipeline.parse_jd(job_description)
                resolved = ResolvedContent(
                    experiences=master_data.experiences,
                    personal=master_data.personal,
                    skills=master_data.skills,
                )
                cover = pipeline.generate_cover_letter(resolved, parsed_jd)
                if cover is not None:
                    cl_path = output.parent / output.stem / "cover_letter.txt"
                    cl_path.parent.mkdir(parents=True, exist_ok=True)
                    cl_path.write_text(cover.body, encoding="utf-8")
                    typer.echo(f"✉ Cover letter written to {cl_path}")

        # Generate gap report if requested
        if gap_report and gap_analysis_agent is not None:
            with tracker.phase("Analyzing skill gaps") if not quiet else _noop_ctx():
                parsed_jd = pipeline.parse_jd(job_description)
                if parsed_jd is not None:
                    report = pipeline.analyze_gaps(master_data, parsed_jd)
                    if report is not None:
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

        content = _content_from_master(master_data)
        loop = HeuristicLoop(
            renderer=renderer,
            progress_tracker=tracker if not quiet else None,
            verifier=verifier,
        )
        with tracker.phase("Fitting layout (heuristic loop)") if not quiet else _noop_ctx():
            with tempfile.TemporaryDirectory() as tmp:
                artifact = loop.run(content, config_data, Path(tmp))
        pdf_bytes = artifact.pdf_bytes
        page_count = artifact.final_page_count
        if artifact.warnings:
            for w in artifact.warnings:
                typer.echo(f"⚠ {w}", err=True)

    tracker.summary()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(pdf_bytes)
    typer.echo(f"✓ Written {page_count}-page PDF to {output}")
    if artifact.verification is not None:
        _print_verification(artifact.verification)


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
) -> None:
    """Ingest a PDF or text file and generate a master experience YAML.

    Parses unstructured resume/CV text into a validated MasterExperience YAML file.
    """
    import yaml

    from ..infra.ingestion import IngestionAgent, extract_text_from_pdf
    from ..infra.llm import LiteLLMClient

    # Extract text
    suffix = input_file.suffix.lower()
    if suffix == ".pdf":
        typer.echo(f"📄 Extracting text from PDF: {input_file}")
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
    )
    agent = IngestionAgent(llm=llm)
    master = agent.ingest(text)

    # Write YAML
    output.parent.mkdir(parents=True, exist_ok=True)
    data = master.model_dump(mode="json")
    output.write_text(
        yaml.dump(data, default_flow_style=False, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )

    typer.echo(
        f"✓ Generated master experience YAML with {len(master.experiences)} experiences → {output}"
    )


@app.command()
def edit_master(
    master: Path = typer.Option(
        Path("data/master_example.yaml"),
        "--master",
        exists=True,
        help="Master experience YAML/JSON",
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
            raise typer.Exit(1)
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
                raise typer.Exit(1)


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
            raise ValueError(
                f"Unknown {verb} target {target!r}; expected 'skill' or 'experience'"
            )
        warnings = editor.validate()
        output = [f"✓ {result}"]
        output += [f"  ⚠ {w}" for w in warnings]
        return output

    raise ValueError(f"Could not parse command: {raw!r}")


@app.command()
def profile_edit(
    profile: Path = typer.Option(
        default_profile_path(),
        "--profile",
        exists=True,
        help="Candidate profile markdown (single source of truth)",
    ),
    validate: bool = typer.Option(
        False, "--validate", help="Validate the profile and exit (no editing)"
    ),
    command: str | None = typer.Option(
        None, "--command", help="Single command to execute (non-interactive)"
    ),
) -> None:
    """Edit the candidate-profile markdown (single source of truth).

    The profile lives at skills/01-candidate-profile.md and is the only place
    user facts are stored; downstream YAML is regenerated on next load. Every
    edit is validated and recorded as [source: user_confirmed].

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


if __name__ == "__main__":
    app()
