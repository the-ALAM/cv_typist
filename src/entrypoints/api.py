"""FastAPI entrypoint — thin wrapper over Pipeline. No business logic here.

All orchestration lives in application/pipeline.py.
This file only: defines route shapes, constructs concrete infra objects,
calls Pipeline, and returns HTTP responses.

Endpoints (Phase 4):
    POST /generate              Synchronous generation; returns PDF bytes
    POST /tailor                Long-running AI tailoring; returns {job_id}
    GET  /status/{job_id}       Poll status of a tailor job
    GET  /history               List past generation runs
    GET  /preview               Return 501 (deferred)
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from ..application.pipeline import Pipeline
from ..domain.models import GenerationArtifact, MasterExperience, TailoredConfig
from ..infra.cache import ContentCache
from ..infra.llm import LiteLLMClient
from ..infra.renderer import Renderer

logger = logging.getLogger(__name__)

app = FastAPI(title="ACTE API", version="0.1.0")

# ── Dependency wiring ─────────────────────────────────────────────────────────

_PIPELINE: Pipeline | None = None
_HISTORY_DIR = Path(os.environ.get("ACTE_HISTORY_DIR", "output/history"))


def _get_pipeline() -> Pipeline:
    global _PIPELINE
    if _PIPELINE is None:
        templates_dir = Path(os.environ.get("ACTE_TEMPLATES_DIR", "templates"))
        template_name = os.environ.get("ACTE_TEMPLATE_NAME", "resume.typ.j2")
        _PIPELINE = Pipeline(
            llm=LiteLLMClient(),
            renderer=Renderer(templates_dir=templates_dir, template_name=template_name),
            cache=ContentCache(
                cache_dir=Path(os.environ.get("ACTE_CACHE_DIR", "output/cache"))
            ),
        )
    return _PIPELINE


def set_pipeline(pipeline: Pipeline) -> None:
    """Override the global pipeline (used in tests)."""
    global _PIPELINE
    _PIPELINE = pipeline
    _JOBS.clear()


# ── Job store (in-process memory) ────────────────────────────────────────────

_JOBS: dict[str, dict[str, Any]] = {}


# ── Request / response schemas ────────────────────────────────────────────────

class GenerateRequest(BaseModel):
    master: dict
    config: dict
    job_description: str | None = None


class TailorRequest(GenerateRequest):
    pass


class JobStatusResponse(BaseModel):
    job_id: str
    status: str  # "queued" | "running" | "complete" | "failed"
    artifact_path: str | None = None
    warnings: list[str] = Field(default_factory=list)
    error: str | None = None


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
    """Write all run artifacts to output/history/{timestamp}_{job_id}/."""
    ts = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    run_dir = _HISTORY_DIR / f"{ts}_{job_id}"
    run_dir.mkdir(parents=True, exist_ok=True)

    (run_dir / "master.json").write_text(
        master.model_dump_json(indent=2), encoding="utf-8"
    )
    (run_dir / "config.json").write_text(
        config.model_dump_json(indent=2), encoding="utf-8"
    )
    (run_dir / "job_description.txt").write_text(
        job_description or "", encoding="utf-8"
    )
    (run_dir / "resume.pdf").write_bytes(artifact.pdf_bytes)
    (run_dir / "action_log.json").write_text(
        json.dumps(artifact.action_log, indent=2), encoding="utf-8"
    )
    (run_dir / "warnings.json").write_text(
        json.dumps(artifact.warnings, indent=2), encoding="utf-8"
    )
    return run_dir


def _scan_history(limit: int = 20, offset: int = 0) -> tuple[list[HistoryItem], int]:
    """Scan history directory for past runs, sorted by timestamp desc."""
    if not _HISTORY_DIR.exists():
        return [], 0
    run_dirs = sorted(_HISTORY_DIR.iterdir(), reverse=True)
    run_dirs = [d for d in run_dirs if d.is_dir()]
    total = len(run_dirs)
    page = run_dirs[offset : offset + limit]

    items: list[HistoryItem] = []
    for run_dir in page:
        name = run_dir.name
        parts = name.split("_", maxsplit=2)
        ts = f"{parts[0]}_{parts[1]}" if len(parts) >= 2 else name
        jid = parts[2] if len(parts) >= 3 else name

        warnings_file = run_dir / "warnings.json"
        warnings: list[str] = []
        if warnings_file.exists():
            import contextlib

            with contextlib.suppress(Exception):
                warnings = json.loads(warnings_file.read_text(encoding="utf-8"))

        artifact_path = str(run_dir / "resume.pdf") if (run_dir / "resume.pdf").exists() else None
        items.append(HistoryItem(
            job_id=jid,
            timestamp=ts,
            status="complete",
            artifact_path=artifact_path,
            warnings=warnings,
        ))
    return items, total


# ── Routes ────────────────────────────────────────────────────────────────────

@app.post("/generate", response_class=Response, responses={200: {"content": {"application/pdf": {}}}})
async def generate(request: GenerateRequest) -> Response:
    """Synchronous CV generation. Returns PDF bytes."""
    pipeline = _get_pipeline()
    master = MasterExperience.model_validate(request.master)
    config = TailoredConfig.model_validate(request.config)
    jd = request.job_description if request.job_description else None

    with tempfile.TemporaryDirectory() as tmp:
        artifact = pipeline.run(master, jd, config, Path(tmp))

    job_id = uuid.uuid4().hex[:12]
    _write_history(job_id, master, config, jd, artifact)

    return Response(
        content=artifact.pdf_bytes,
        media_type="application/pdf",
        headers={"X-Page-Count": str(artifact.final_page_count)},
    )


@app.post("/tailor", response_model=JobStatusResponse)
async def tailor(request: TailorRequest, background_tasks: BackgroundTasks) -> JobStatusResponse:
    """Long-running AI tailoring. Returns a job_id to poll with /status."""
    job_id = uuid.uuid4().hex[:12]
    _JOBS[job_id] = {"status": "queued", "artifact_path": None, "warnings": [], "error": None}

    def _run_tailor(jid: str, req: TailorRequest) -> None:
        try:
            _JOBS[jid]["status"] = "running"
            pipeline = _get_pipeline()
            master = MasterExperience.model_validate(req.master)
            config = TailoredConfig.model_validate(req.config)
            jd = req.job_description if req.job_description else None

            with tempfile.TemporaryDirectory() as tmp:
                artifact = pipeline.run(master, jd, config, Path(tmp))

            run_dir = _write_history(jid, master, config, jd, artifact)
            _JOBS[jid]["status"] = "complete"
            _JOBS[jid]["artifact_path"] = str(run_dir / "resume.pdf")
            _JOBS[jid]["warnings"] = artifact.warnings
        except Exception as exc:
            _JOBS[jid]["status"] = "failed"
            _JOBS[jid]["error"] = str(exc)

    background_tasks.add_task(_run_tailor, job_id, request)
    return JobStatusResponse(job_id=job_id, status="queued")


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
    )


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
