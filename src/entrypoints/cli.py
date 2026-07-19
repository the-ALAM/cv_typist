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

import tempfile
from pathlib import Path

import typer

from ..domain.models import ResolvedContent
from ..infra.loader import load_config, load_master
from ..infra.renderer import Renderer

app = typer.Typer(name="cv-typist", help="Agentic CV tailoring engine (ACTE)")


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
    agentic: bool = typer.Option(False, help="Use AI-guided agentic loop"),
    auto_template: bool = typer.Option(False, help="Auto-select template based on JD"),
    generate_summary: bool = typer.Option(False, help="Generate professional summary"),
    enhance_bullets: bool = typer.Option(False, help="Enhance bullet points for impact"),
    cover_letter: bool = typer.Option(False, help="Also generate a cover letter"),
    gap_report: bool = typer.Option(False, help="Generate gap analysis report"),
) -> None:
    """Generate a PDF from a master experience list and config.

    Without --jd: renders all experiences sorted by priority (no AI).
    With --jd: uses AI SelectionAgent to rank/rephrase, then HeuristicLoop to fit.
    """
    master_data = load_master(master)
    config_data = load_config(config)

    # Apply CLI flags to config
    if generate_summary:
        config_data = config_data.model_copy(update={"generate_summary": True})
    if enhance_bullets:
        config_data = config_data.model_copy(update={"enhance_bullets": True})

    renderer = Renderer(templates_dir=templates_dir, template_name=template_name)

    if jd is not None:
        # AI path: use full Pipeline
        job_description = jd.read_text(encoding="utf-8").strip()
        from ..application.pipeline import Pipeline
        from ..infra.llm import LiteLLMClient

        llm = LiteLLMClient(
            model=model, provider=provider, api_key=api_key, env_var_name=env_var_name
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
                ).HeuristicLoop(renderer)

        with tempfile.TemporaryDirectory() as tmp:
            artifact = pipeline.run(master_data, job_description, config_data, Path(tmp))

        pdf_bytes = artifact.pdf_bytes
        page_count = artifact.final_page_count
        if artifact.warnings:
            for w in artifact.warnings:
                typer.echo(f"⚠ {w}", err=True)

        # Generate cover letter if requested
        if cover_letter and cover_letter_agent is not None:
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

        sorted_experiences = sorted(master_data.experiences, key=lambda e: e.priority, reverse=True)
        content = ResolvedContent(
            experiences=sorted_experiences,
            personal=master_data.personal,
            skills=master_data.skills,
            projects=master_data.projects,
            education=master_data.education,
        )
        loop = HeuristicLoop(renderer=renderer)
        with tempfile.TemporaryDirectory() as tmp:
            artifact = loop.run(content, config_data, Path(tmp))
        pdf_bytes = artifact.pdf_bytes
        page_count = artifact.final_page_count
        if artifact.warnings:
            for w in artifact.warnings:
                typer.echo(f"⚠ {w}", err=True)

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(pdf_bytes)
    typer.echo(f"✓ Written {page_count}-page PDF to {output}")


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
    llm = LiteLLMClient(model=model, provider=provider, api_key=api_key, env_var_name=env_var_name)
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


if __name__ == "__main__":
    app()
