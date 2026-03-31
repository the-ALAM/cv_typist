"""CLI entrypoint — thin wrapper over Pipeline. No business logic here.

All orchestration lives in application/pipeline.py.
This file only: parses CLI args, constructs concrete infra objects, calls Pipeline.

Usage:
    uv run python -m src.entrypoints.cli generate --master data/master_example.yaml \
        --config data/config_example.yaml

    uv run python -m src.entrypoints.cli generate --master data/master_example.yaml \
        --config data/config_example.yaml --jd data/job_description.txt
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
    agentic: bool = typer.Option(False, help="Use AI-guided agentic loop instead of fixed heuristic"),
) -> None:
    """Generate a PDF from a master experience list and config.

    Without --jd: renders all experiences sorted by priority (no AI).
    With --jd: uses AI SelectionAgent to rank/rephrase, then HeuristicLoop to fit.
    """
    master_data = load_master(master)
    config_data = load_config(config)

    renderer = Renderer(templates_dir=templates_dir, template_name=template_name)

    if jd is not None:
        # AI path: use full Pipeline
        job_description = jd.read_text(encoding="utf-8").strip()
        from ..application.pipeline import Pipeline
        from ..infra.llm import LiteLLMClient

        llm = LiteLLMClient(model=model)

        advisor = None
        if agentic:
            from ..infra.loop_advisor import LoopAdvisor
            advisor = LoopAdvisor(llm=llm)
            config_data = config_data.model_copy(update={"agentic_loop": True})

        pipeline = Pipeline(llm=llm, renderer=renderer, advisor=advisor)
        with tempfile.TemporaryDirectory() as tmp:
            artifact = pipeline.run(master_data, job_description, config_data, Path(tmp))
        pdf_bytes = artifact.pdf_bytes
        page_count = artifact.final_page_count
        if artifact.warnings:
            for w in artifact.warnings:
                typer.echo(f"⚠ {w}", err=True)
    else:
        # Non-AI path: sort by priority, render with heuristic loop
        from ..application.loop import HeuristicLoop

        sorted_experiences = sorted(
            master_data.experiences, key=lambda e: e.priority, reverse=True
        )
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


if __name__ == "__main__":
    app()
