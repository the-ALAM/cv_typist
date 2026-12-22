"""FastAPI entrypoint — thin wrapper over Pipeline. No business logic here.

All orchestration lives in application/pipeline.py.
This file only: defines route shapes, constructs concrete infra objects,
calls Pipeline, and returns HTTP responses.

Endpoints (Phase 4):
    POST /generate              Synchronous generation; returns PDF bytes
    POST /quick-generate        Quick generation with default master+config; returns PDF bytes
    POST /tailor                Long-running AI tailoring; returns {job_id}
    GET  /status/{job_id}       Poll status of a tailor job
    GET  /history               List past generation runs
    GET  /download/{job_id}     Download a previously generated PDF by job_id
    GET  /preview               Return 501 (deferred)
"""

from __future__ import annotations

import asyncio
import contextlib
import copy
import json
import logging
import os
import tempfile
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field, field_validator

from ..application.pipeline import Pipeline
from ..domain.models import (
    GenerationArtifact,
    MasterExperience,
    ResolvedContent,
    TailoredConfig,
)
from ..domain.run import GenerationRun
from ..infra.cache import ContentCache
from ..infra.jd_parser import sanitize_jd_text
from ..infra.llm import LiteLLMClient
from ..infra.loader import default_master_path, load_config, load_master
from ..infra.progress import PhaseTracker, ProgressEvent, llm_error_hint
from ..infra.provider_models import get_available_models
from ..infra.renderer import Renderer

logger = logging.getLogger(__name__)

app = FastAPI(title="ACTE API", version="0.2.0")

# ── Dependency wiring ─────────────────────────────────────────────────────────

_PIPELINE: Pipeline | None = None
_HISTORY_DIR = Path(os.environ.get("ACTE_HISTORY_DIR", "output/history"))
# Legacy dir kept readable for pre-CVT-24 runs; new runs go to _RUNS_DIR.
_RUNS_DIR = Path(os.environ.get("ACTE_RUNS_DIR", "output/runs"))
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def _get_pipeline() -> Pipeline:
    global _PIPELINE
    if _PIPELINE is None:
        templates_dir = Path(os.environ.get("ACTE_TEMPLATES_DIR", "templates"))
        template_name = os.environ.get("ACTE_TEMPLATE_NAME", "resume.typ.j2")
        llm = LiteLLMClient()
        renderer = Renderer(templates_dir=templates_dir, template_name=template_name)

        # Construct optional agents (from pipeline.instrumented_llm so their
        # calls are captured in run telemetry — CVT-20)
        from ..infra.application_optimizer import ApplicationOptimizer
        from ..infra.bullet_enhancer import BulletEnhancer
        from ..infra.consolidated_drafter import ConsolidatedDrafter
        from ..infra.cover_letter import CoverLetterAgent
        from ..infra.gap_analysis import GapAnalysisAgent
        from ..infra.grounding import GroundingGuard
        from ..infra.jd_parser import JDParserAgent
        from ..infra.keyword_optimizer import KeywordOptimizer
        from ..infra.section_orderer import SectionOrderer
        from ..infra.summary_writer import SummaryWriter
        from ..infra.template_selector import TemplateSelector
        from ..infra.verifier import PdfVerifier

        verifier = PdfVerifier()
        _PIPELINE = Pipeline(
            llm=llm,
            renderer=renderer,
            verifier=verifier,
            cache=ContentCache(cache_dir=Path(os.environ.get("ACTE_CACHE_DIR", "output/cache"))),
        )
        illm = _PIPELINE.instrumented_llm
        _PIPELINE.attach_agents(
            jd_parser=JDParserAgent(llm=illm),
            summary_writer=SummaryWriter(llm=illm),
            keyword_optimizer=KeywordOptimizer(llm=illm),
            template_selector=TemplateSelector(),
            cover_letter=CoverLetterAgent(llm=illm),
            gap_analysis=GapAnalysisAgent(llm=illm),
            bullet_enhancer=BulletEnhancer(llm=illm),
            section_orderer=SectionOrderer(),
            consolidated_drafter=ConsolidatedDrafter(llm=illm),
            optimizer=ApplicationOptimizer(
                llm=illm,
                renderer=renderer,
                verifier=verifier,
                grounding_gate=GroundingGuard(llm=illm),
            ),
        )
    return _PIPELINE


def set_pipeline(pipeline: Pipeline) -> None:
    """Override the global pipeline (used in tests)."""
    global _PIPELINE
    _PIPELINE = pipeline
    _JOBS.clear()
    _JOB_LISTENERS.clear()


# ── Job store (in-process memory) ────────────────────────────────────────────

_JOBS: dict[str, dict[str, Any]] = {}
_JOB_LISTENERS: dict[
    str, set[tuple[asyncio.Queue[dict[str, Any]], asyncio.AbstractEventLoop]]
] = {}


def _publish_job_event(job_id: str, event: str, **data: Any) -> None:
    job = _JOBS[job_id]
    events = job.setdefault("events", [])
    payload = {"id": len(events) + 1, "event": event, "job_id": job_id, **data}
    events.append(payload)
    for listener, loop in tuple(_JOB_LISTENERS.get(job_id, set())):
        loop.call_soon_threadsafe(listener.put_nowait, payload)


def _progress_callback(job_id: str) -> Callable[[ProgressEvent], None]:
    def publish(event: ProgressEvent) -> None:
        _publish_job_event(job_id, event["event"], **{k: v for k, v in event.items() if k != "event"})

    return publish


def _pipeline_for_job(job_id: str) -> Pipeline:
    pipeline = copy.copy(_get_pipeline())
    pipeline._loop = copy.copy(pipeline._loop)
    tracker = PhaseTracker(quiet=True, callback=_progress_callback(job_id))
    pipeline._progress = tracker
    pipeline._loop._progress = tracker
    return pipeline


def _new_job(job_id: str) -> None:
    _JOBS[job_id] = {
        "status": "queued",
        "artifact_path": None,
        "warnings": [],
        "error": None,
        "events": [],
    }
    _publish_job_event(job_id, "job_created", status="queued")


def _optimization_config(config: TailoredConfig, level: str) -> TailoredConfig:
    return config.model_copy(update={"optimization_level": level})


def _sanitize_jd(jd: str | None) -> str | None:
    """Sanitize untrusted job-description input before the pipeline touches it.

    Job postings are data, never instructions. This single choke point strips
    control characters / injection camouflage and caps length; URL inputs are
    treated as content, never fetched.
    """
    if not jd:
        return None
    cleaned = sanitize_jd_text(jd)
    return cleaned or None


# ── Request / response schemas ────────────────────────────────────────────────


class GenerateRequest(BaseModel):
    master: dict
    config: dict
    job_description: str | None = Field(
        default=None, max_length=200_000, description="Untrusted job posting (sanitized before use)"
    )
    optimization_level: str = Field(default="standard", pattern="^(standard|optimize)$")


class QuickGenerateRequest(BaseModel):
    job_description: str = Field(
        max_length=200_000, description="Untrusted job posting (sanitized before use)"
    )
    outputs: list[str] = ["cv"]
    config_overrides: dict = Field(
        default_factory=dict,
        description=(
            "Optional overrides for TailoredConfig fields. "
            "Supports: agentic, generate_summary, enhance_bullets, "
            "cover_letter, gap_report, auto_template."
        ),
    )
    optimization_level: str = Field(default="standard", pattern="^(standard|optimize)$")


class TailorRequest(GenerateRequest):
    pass


class JobStatusResponse(BaseModel):
    job_id: str
    status: str  # "queued" | "running" | "complete" | "failed" | "cancelled"
    artifact_path: str | None = None
    warnings: list[str] = Field(default_factory=list)
    error: str | None = None
    result: dict | None = Field(
        default=None,
        description="Complete-job result payload (quick-tailor): base64 PDF, "
        "cover letter, gap report, run directory.",
    )


class HistoryItem(BaseModel):
    job_id: str
    timestamp: str
    status: str
    artifact_path: str | None = None
    warnings: list[str] = Field(default_factory=list)


class HistoryResponse(BaseModel):
    items: list[HistoryItem]
    total: int


# ── History helpers ───────────────────────────────────────────────────────────


def _write_history(
    job_id: str,
    master: MasterExperience,
    config: TailoredConfig,
    job_description: str | None,
    artifact: GenerationArtifact,
) -> Path:
    """Persist a generation run through the shared RunArtifactWriter.

    Every API generation produces an atomic timestamped package under
    ``output/runs/`` with a typed manifest. Legacy ``output/history``
    directories written by older versions remain readable via /history
    and /download.
    """
    from ..domain.run import RequestedOutputs, RunPackage, Telemetry
    from ..infra.run_artifacts import RunArtifactWriter

    package = RunPackage(
        run_id=job_id,
        master=master,
        config=config,
        job_description=job_description,
        artifact=artifact,
        requested_outputs=RequestedOutputs(
            cover_letter=artifact.cover_letter is not None,
            gap_report=artifact.gap_report is not None,
            review_report=artifact.review_feedback is not None,
        ),
        resolved_content=artifact.resolved_content,
        tailoring_plan=artifact.tailoring_plan,
    )
    if artifact.telemetry:
        package = package.model_copy(
            update={"telemetry": Telemetry.model_validate(artifact.telemetry)}
        )
    writer = RunArtifactWriter(_RUNS_DIR)
    run = writer.write(package)
    return Path(run.run_dir)


def _scan_history(limit: int = 20, offset: int = 0) -> tuple[list[HistoryItem], int]:
    """Scan persisted runs (new output/runs + legacy output/history), newest first."""
    entries: list[tuple[str, str, Path, list[str]]] = []  # (timestamp, job_id, dir, warnings)

    # New-style run packages with manifests.
    if _RUNS_DIR.exists():
        for run_dir in _RUNS_DIR.iterdir():
            if not run_dir.is_dir():
                continue
            manifest = run_dir / "generation_manifest.json"
            if not manifest.is_file():
                continue
            try:
                run = GenerationRun.model_validate_json(manifest.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001 — skip unreadable manifests
                continue
            entries.append((run.created_at, run.run_id, run_dir, run.warnings))

    # Legacy history dirs (pre-CVT-24, no manifest).
    if _HISTORY_DIR.exists():
        for run_dir in sorted(_HISTORY_DIR.iterdir(), reverse=True):
            if not run_dir.is_dir():
                continue
            name = run_dir.name
            parts = name.split("_", maxsplit=2)
            ts = f"{parts[0]}_{parts[1]}" if len(parts) >= 2 else name
            jid = parts[2] if len(parts) >= 3 else name
            warnings: list[str] = []
            warnings_file = run_dir / "warnings.json"
            if warnings_file.exists():
                with contextlib.suppress(Exception):
                    warnings = json.loads(warnings_file.read_text(encoding="utf-8"))
            entries.append((ts, jid, run_dir, warnings))

    entries.sort(key=lambda e: e[0], reverse=True)
    total = len(entries)
    page = entries[offset : offset + limit]

    items: list[HistoryItem] = []
    for ts, jid, run_dir, warnings in page:
        artifact_path = None
        for pdf_name in ("cv.pdf", "resume.pdf"):
            candidate = run_dir / pdf_name
            if candidate.exists():
                artifact_path = str(candidate)
                break
        items.append(
            HistoryItem(
                job_id=jid,
                timestamp=ts,
                status="complete",
                artifact_path=artifact_path,
                warnings=warnings,
            )
        )
    return items, total


# ── Routes ────────────────────────────────────────────────────────────────────


@app.post(
    "/generate", response_class=Response, responses={200: {"content": {"application/pdf": {}}}}
)
async def generate(request: GenerateRequest) -> Response:
    """Synchronous CV generation. Returns PDF bytes."""
    pipeline = _get_pipeline()
    master = MasterExperience.model_validate(request.master)
    config = _optimization_config(
        TailoredConfig.model_validate(request.config), request.optimization_level
    )
    jd = _sanitize_jd(request.job_description)

    with tempfile.TemporaryDirectory() as tmp:
        artifact = pipeline.run(master, jd, config, Path(tmp))

    job_id = uuid.uuid4().hex[:12]
    _write_history(job_id, master, config, jd, artifact)

    return Response(
        content=artifact.pdf_bytes,
        media_type="application/pdf",
        headers={"X-Page-Count": str(artifact.final_page_count)},
    )


@app.post("/quick-generate")
async def quick_generate(request: QuickGenerateRequest) -> dict:
    """Quick CV generation using default master+config.

    Returns JSON with base64-encoded PDF, plus optional cover_letter and gap_report.
    """
    import base64

    pipeline = _get_pipeline()
    master = load_master(
        Path(os.environ.get("ACTE_MASTER_PATH", str(_PROJECT_ROOT / "data" / "master.yaml")))
    )
    config = load_config(
        Path(
            os.environ.get("ACTE_CONFIG_PATH", str(_PROJECT_ROOT / "data" / "config_example.yaml"))
        )
    )
    # Apply config_overrides from the request
    for key, value in request.config_overrides.items():
        if hasattr(config, key):
            setattr(config, key, value)
        else:
            logger.warning("Ignoring unknown config override: %s", key)
    config = _optimization_config(config, request.optimization_level)

    jd = _sanitize_jd(request.job_description)

    with tempfile.TemporaryDirectory() as tmp:
        try:
            artifact = pipeline.run(master, jd, config, Path(tmp))
        except Exception:
            logger.warning("AI path failed, falling back to non-AI rendering")
            from ..application.loop import HeuristicLoop
            from ..domain.models import ResolvedContent

            sorted_experiences = sorted(master.experiences, key=lambda e: e.priority, reverse=True)
            content = ResolvedContent(
                experiences=sorted_experiences,
                personal=master.personal,
                skills=master.skills,
                projects=master.projects,
                education=master.education,
            )
            renderer = Renderer(
                templates_dir=Path(os.environ.get("ACTE_TEMPLATES_DIR", "templates")),
                template_name=os.environ.get("ACTE_TEMPLATE_NAME", "resume.typ.j2"),
            )
            loop = HeuristicLoop(renderer=renderer)
            artifact = loop.run(content, config, Path(tmp))

    job_id = uuid.uuid4().hex[:12]
    _write_history(job_id, master, config, jd, artifact)

    result: dict = {
        "job_id": job_id,
        "page_count": artifact.final_page_count,
        "pdf_base64": base64.b64encode(artifact.pdf_bytes).decode("ascii"),
        "cover_letter": None,
        "gap_report": None,
    }

    if artifact.cover_letter is not None:
        result["cover_letter"] = artifact.cover_letter.model_dump(mode="json")

    if artifact.gap_report is not None:
        result["gap_report"] = artifact.gap_report.model_dump(mode="json")

    return result


@app.post("/quick-tailor", response_model=JobStatusResponse)
async def quick_tailor(
    request: QuickGenerateRequest, background_tasks: BackgroundTasks
) -> JobStatusResponse:
    """Async quick generation with structured job phases (CVT-23 AC #6).

    Same contract as /quick-generate (server-side default master + config
    + overrides) but runs as a background job the Telegram bot polls via
    /status, so progress reflects real API job phases (queued → running →
    complete) instead of client-side estimates.
    """
    job_id = uuid.uuid4().hex[:12]
    _new_job(job_id)

    def _run_quick_tailor(jid: str, req: QuickGenerateRequest) -> None:
        try:
            _JOBS[jid]["status"] = "running"
            _publish_job_event(jid, "job_started", status="running")
            import base64

            pipeline = _pipeline_for_job(jid)
            master = load_master(
                Path(
                    os.environ.get("ACTE_MASTER_PATH", str(_PROJECT_ROOT / "data" / "master.yaml"))
                )
            )
            config = load_config(
                Path(
                    os.environ.get(
                        "ACTE_CONFIG_PATH",
                        str(_PROJECT_ROOT / "data" / "config_example.yaml"),
                    )
                )
            )
            for key, value in req.config_overrides.items():
                if hasattr(config, key):
                    setattr(config, key, value)
                else:
                    logger.warning("Ignoring unknown config override: %s", key)
            config = _optimization_config(config, req.optimization_level)

            jd = _sanitize_jd(req.job_description)
            with tempfile.TemporaryDirectory() as tmp:
                try:
                    artifact = pipeline.run(master, jd, config, Path(tmp))
                except Exception:
                    logger.warning("AI path failed, falling back to non-AI rendering")
                    from ..application.loop import HeuristicLoop
                    from ..domain.models import ResolvedContent

                    sorted_experiences = sorted(
                        master.experiences, key=lambda e: e.priority, reverse=True
                    )
                    content = ResolvedContent(
                        experiences=sorted_experiences,
                        personal=master.personal,
                        skills=master.skills,
                        projects=master.projects,
                        education=master.education,
                    )
                    renderer = Renderer(
                        templates_dir=Path(os.environ.get("ACTE_TEMPLATES_DIR", "templates")),
                        template_name=os.environ.get("ACTE_TEMPLATE_NAME", "resume.typ.j2"),
                    )
                    artifact = HeuristicLoop(renderer=renderer).run(content, config, Path(tmp))

            if _JOBS[jid].get("status") == "cancelled":
                return  # user cancelled while running; run dir stays atomic

            run_dir = _write_history(jid, master, config, jd, artifact)
            _JOBS[jid]["status"] = "complete"
            _JOBS[jid]["artifact_path"] = str(run_dir / "cv.pdf")
            _JOBS[jid]["warnings"] = artifact.warnings
            _JOBS[jid]["result"] = {
                "job_id": jid,
                "page_count": artifact.final_page_count,
                "pdf_base64": base64.b64encode(artifact.pdf_bytes).decode("ascii"),
                "cover_letter": artifact.cover_letter.model_dump(mode="json")
                if artifact.cover_letter is not None
                else None,
                "gap_report": artifact.gap_report.model_dump(mode="json")
                if artifact.gap_report is not None
                else None,
                "run_dir": str(run_dir),
            }
            _publish_job_event(jid, "complete", status="complete")
        except Exception as exc:
            _JOBS[jid]["status"] = "failed"
            _JOBS[jid]["error"] = llm_error_hint(exc) or str(exc)
            _publish_job_event(jid, "error", status="failed", error=_JOBS[jid]["error"])

    background_tasks.add_task(_run_quick_tailor, job_id, request)
    return JobStatusResponse(job_id=job_id, status="queued")


@app.get("/download/{job_id}")
async def download(job_id: str) -> Response:
    """Download a previously generated PDF by job_id.

    Searches new-style run packages (output/runs, cv.pdf) first, then
    legacy history dirs (output/history, resume.pdf).
    """
    for root, pdf_name in ((_RUNS_DIR, "cv.pdf"), (_HISTORY_DIR, "resume.pdf")):
        if not root.exists():
            continue
        matching = list(root.glob(f"*_{job_id}"))
        if not matching:
            continue
        pdf_path = matching[0] / pdf_name
        if pdf_path.exists():
            return Response(content=pdf_path.read_bytes(), media_type="application/pdf")
    raise HTTPException(status_code=404, detail=f"Job {job_id} not found")


@app.post("/tailor", response_model=JobStatusResponse)
async def tailor(request: TailorRequest, background_tasks: BackgroundTasks) -> JobStatusResponse:
    """Long-running AI tailoring. Returns a job_id to poll with /status."""
    job_id = uuid.uuid4().hex[:12]
    _new_job(job_id)

    def _run_tailor(jid: str, req: TailorRequest) -> None:
        try:
            _JOBS[jid]["status"] = "running"
            _publish_job_event(jid, "job_started", status="running")
            pipeline = _pipeline_for_job(jid)
            master = MasterExperience.model_validate(req.master)
            config = _optimization_config(
                TailoredConfig.model_validate(req.config), req.optimization_level
            )
            jd = _sanitize_jd(req.job_description)

            with tempfile.TemporaryDirectory() as tmp:
                artifact = pipeline.run(master, jd, config, Path(tmp))

            run_dir = _write_history(jid, master, config, jd, artifact)
            _JOBS[jid]["status"] = "complete"
            _JOBS[jid]["artifact_path"] = str(run_dir / "cv.pdf")
            _JOBS[jid]["warnings"] = artifact.warnings
            _publish_job_event(jid, "complete", status="complete")
        except Exception as exc:
            _JOBS[jid]["status"] = "failed"
            _JOBS[jid]["error"] = llm_error_hint(exc) or str(exc)
            _publish_job_event(jid, "error", status="failed", error=_JOBS[jid]["error"])

    background_tasks.add_task(_run_tailor, job_id, request)
    return JobStatusResponse(job_id=job_id, status="queued")


@app.delete("/tailor/{job_id}", response_model=JobStatusResponse)
async def cancel_tailor(job_id: str) -> JobStatusResponse:
    """Mark a tailor job cancelled (CVT-23 AC #9).

    The in-process generation task itself cannot be interrupted mid-flight
    (its run directory is written atomically, so a late-completing run
    corrupts nothing — it simply finishes and is discarded by the client).
    Cancellation stops the client polling and marks the job so /status
    reports it as cancelled. No-op for already complete jobs.
    """
    job = _JOBS.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    if job.get("status") in {"complete", "failed", "cancelled"}:
        return JobStatusResponse(
            job_id=job_id,
            status=job["status"],
            artifact_path=job.get("artifact_path"),
            warnings=job.get("warnings", []),
            error=job.get("error"),
        )
    job["status"] = "cancelled"
    job["error"] = "Cancelled by user"
    _publish_job_event(job_id, "cancelled", status="cancelled")
    return JobStatusResponse(
        job_id=job_id,
        status="cancelled",
        artifact_path=None,
        warnings=[],
        error="Cancelled by user",
    )


@app.get("/status/{job_id}", response_model=JobStatusResponse)
async def status(job_id: str) -> JobStatusResponse:
    """Poll status of a long-running tailor job."""
    job = _JOBS.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    return JobStatusResponse(
        job_id=job_id,
        status=job["status"],
        artifact_path=job.get("artifact_path"),
        warnings=job.get("warnings", []),
        error=job.get("error"),
        result=job.get("result"),
    )


@app.get("/events/{job_id}")
async def events(job_id: str) -> StreamingResponse:
    """Replay and stream job progress as Server-Sent Events."""
    job = _JOBS.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    async def stream():
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        listener = (queue, asyncio.get_running_loop())
        _JOB_LISTENERS.setdefault(job_id, set()).add(listener)
        try:
            sent = 0
            while True:
                history = _JOBS[job_id].get("events", [])
                while sent < len(history):
                    event = history[sent]
                    sent += 1
                    yield _format_sse(event)
                    if event["event"] in {"complete", "error", "cancelled"}:
                        return
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=10.0)
                except TimeoutError:
                    yield ": heartbeat\n\n"
                    continue
                if event["id"] <= sent:
                    continue
        finally:
            _JOB_LISTENERS.get(job_id, set()).discard(listener)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _format_sse(event: dict[str, Any]) -> str:
    data = json.dumps({key: value for key, value in event.items() if key != "event"})
    return f"id: {event['id']}\nevent: {event['event']}\nretry: 3000\ndata: {data}\n\n"


@app.get("/history", response_model=HistoryResponse)
async def history(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> HistoryResponse:
    """List past generation runs, most recent first."""
    items, total = _scan_history(limit=limit, offset=offset)
    return HistoryResponse(items=items, total=total)


@app.get("/preview")
async def preview() -> Response:
    """PNG preview — deferred (not yet implemented)."""
    return Response(
        content="PNG preview not yet implemented",
        status_code=501,
    )


@app.get("/models")
async def list_models() -> dict:
    """List available models from all configured LLM providers."""
    return {"providers": get_available_models()}


# ── New agent endpoints ──────────────────────────────────────────────────────


class IngestRequest(BaseModel):
    text: str
    source_type: str = "text"  # "text" or "pdf"
    write_to_master: bool = Field(
        default=False,
        description="When true, atomically merge the ingested envelope into the "
        "canonical master YAML (data/master.yaml). Defaults to false so a "
        "parse-only call never overwrites the user's profile.",
    )
    master_path: Path | None = Field(
        default=None,
        description="Optional explicit master YAML path for write_to_master. "
        "Defaults to the canonical data/master.yaml.",
    )


class IngestResponse(BaseModel):
    master: dict
    experience_count: int
    provenance: dict[str, str] = Field(
        default_factory=dict,
        description="Provenance map of the ingested envelope (document_ingest).",
    )
    written_to: str | None = Field(
        default=None,
        description="Path the envelope was written to, when write_to_master was requested.",
    )


@app.post("/ingest", response_model=IngestResponse)
async def ingest(request: IngestRequest) -> IngestResponse:
    """Parse unstructured text into a validated MasterExperience envelope.

    Returns the envelope (payload + provenance). With ``write_to_master=true``
    the envelope is atomically written to the canonical master YAML.
    """
    from ..infra.ingestion import IngestionAgent
    from ..infra.master_yaml import (
        build_ingest_envelope,
        load_master_envelope,
        save_master_envelope,
    )

    pipeline = _get_pipeline()
    agent = IngestionAgent(llm=pipeline._llm)
    master = agent.ingest(request.text)
    envelope = build_ingest_envelope(master)

    written_to: str | None = None
    if request.write_to_master:
        target = request.master_path or default_master_path()
        if target.exists():
            existing = load_master_envelope(target)
            # Merge: ingested payload replaces the master_experience while
            # unrelated envelope metadata fields are preserved.
            envelope.metadata.created = existing.metadata.created
            save_master_envelope(envelope, target)
        else:
            save_master_envelope(envelope, target)
        written_to = str(target)

    return IngestResponse(
        master=master.model_dump(mode="json"),
        experience_count=len(master.experiences),
        provenance=envelope.provenance,
        written_to=written_to,
    )


class ParseJDRequest(BaseModel):
    job_description: str = Field(
        min_length=1,
        max_length=200_000,
        description="Untrusted job posting text. Never fetched or executed.",
    )
    source: str = Field(
        default="text",
        description="Where the posting came from: 'text' or 'url'. URL inputs are "
        "treated as content only and are never fetched.",
    )

    @field_validator("source")
    @classmethod
    def _validate_source(cls, value: str) -> str:
        if value not in {"text", "url"}:
            raise ValueError("source must be 'text' or 'url'")
        return value

    @field_validator("job_description")
    @classmethod
    def _sanitize_job_description(cls, value: str) -> str:
        # Job postings are untrusted input: strip control chars / injection
        # camouflage and cap length before anything downstream sees them.
        return sanitize_jd_text(value)


class ParseJDResponse(BaseModel):
    parsed_jd: dict


@app.post("/parse-jd", response_model=ParseJDResponse)
async def parse_jd(request: ParseJDRequest) -> ParseJDResponse:
    """Parse a raw job description into structured form."""
    pipeline = _get_pipeline()
    parsed = pipeline.parse_jd(request.job_description)
    if parsed is None:
        raise HTTPException(status_code=500, detail="JD parsing failed")
    return ParseJDResponse(parsed_jd=parsed.model_dump(mode="json"))


class CoverLetterRequest(BaseModel):
    master: dict
    job_description: str | None = Field(
        default=None, max_length=200_000, description="Untrusted job posting (sanitized before use)"
    )


class CoverLetterResponse(BaseModel):
    body: str
    company: str | None = None
    role: str | None = None


@app.post("/cover-letter", response_model=CoverLetterResponse)
async def generate_cover_letter(request: CoverLetterRequest) -> CoverLetterResponse:
    """Generate a tailored cover letter."""
    pipeline = _get_pipeline()
    master = MasterExperience.model_validate(request.master)

    parsed_jd = None
    jd = _sanitize_jd(request.job_description)
    if jd:
        parsed_jd = pipeline.parse_jd(jd)

    content = ResolvedContent(
        experiences=master.experiences,
        personal=master.personal,
        skills=master.skills,
        projects=master.projects,
        education=master.education,
        job_description=jd,
    )

    cover = pipeline.generate_cover_letter(content, parsed_jd)
    if cover is None:
        raise HTTPException(status_code=500, detail="Cover letter generation failed")
    return CoverLetterResponse(body=cover.body, company=cover.company, role=cover.role)


class GapAnalysisRequest(BaseModel):
    master: dict
    job_description: str = Field(
        min_length=1,
        max_length=200_000,
        description="Untrusted job posting (sanitized before use)",
    )


class GapAnalysisResponse(BaseModel):
    items: list[dict]
    overall_match_pct: float


@app.post("/gap-analysis", response_model=GapAnalysisResponse)
async def gap_analysis(request: GapAnalysisRequest) -> GapAnalysisResponse:
    """Analyze gaps between JD requirements and candidate experience."""
    pipeline = _get_pipeline()
    master = MasterExperience.model_validate(request.master)

    jd = _sanitize_jd(request.job_description)
    if jd is None:
        raise HTTPException(status_code=422, detail="job_description is empty after sanitization")

    parsed_jd = pipeline.parse_jd(jd)
    if parsed_jd is None:
        raise HTTPException(status_code=500, detail="JD parsing failed")

    report = pipeline.analyze_gaps(master, parsed_jd)
    if report is None:
        raise HTTPException(status_code=500, detail="Gap analysis failed")
    return GapAnalysisResponse(
        items=[item.model_dump() for item in report.items],
        overall_match_pct=report.overall_match_pct,
    )


def main() -> None:
    """Run the API server with port from env (API_PORT, default 8000)."""
    from dotenv import load_dotenv

    load_dotenv()

    import uvicorn

    port = int(os.environ.get("API_PORT", "8000"))
    uvicorn.run("src.entrypoints.api:app", host="0.0.0.0", port=port, reload=True)


if __name__ == "__main__":
    main()
