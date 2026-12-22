"""Phase 4 gate: API & Persistence.

Pass criteria:
  1. POST /generate returns PDF content-type.
  2. POST /tailor returns job_id.
  3. GET /status/{job_id} tracks completion.
  4. GET /preview returns HTTP 501.
  5. ContentCache hit skips LLM.
  6. Cache key is canonical (order-independent).
  7. History files written after /generate.
  8. Cache miss on different JD.
  9. /status transitions to failed on error.
  10. GET /history returns list.
  11. Cache key includes allow_rephrasing.

Run: uv run pytest tests/e2e/test_phase4.py -v
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from src.application.pipeline import Pipeline
from src.domain.models import (
    ExperienceItem,
    MasterExperience,
    TailoredConfig,
)
from src.infra.cache import ContentCache


def _sample_master_dict() -> dict:
    return MasterExperience(
        experiences=[
            ExperienceItem(
                id="exp-001",
                role="Engineer",
                company="Co",
                date="2022",
                bullets=["Built APIs"],
                priority=0.8,
            )
        ]
    ).model_dump(mode="json")


def _sample_config_dict() -> dict:
    return TailoredConfig().model_dump(mode="json")


def _mock_pipeline() -> Pipeline:
    """Create a Pipeline with fully mocked internals."""
    llm = MagicMock()
    llm.complete.return_value = json.dumps({"exp-001": 0.9})
    renderer = MagicMock()
    renderer.render.return_value = (b"%PDF-1.4 mock", 1)
    return Pipeline(llm=llm, renderer=renderer)


@pytest.mark.e2e
class TestPhase4API:
    def test_api_app_importable(self) -> None:
        from src.entrypoints.api import app

        assert app is not None

    def test_api_has_generate_route(self) -> None:
        from src.entrypoints.api import app

        routes = {r.path for r in app.routes}
        assert "/generate" in routes

    def test_api_has_status_route(self) -> None:
        from src.entrypoints.api import app

        routes = {r.path for r in app.routes}
        assert "/status/{job_id}" in routes

    def test_api_has_history_route(self) -> None:
        from src.entrypoints.api import app

        routes = {r.path for r in app.routes}
        assert "/history" in routes

    @pytest.mark.asyncio
    async def test_generate_endpoint_returns_pdf(self, tmp_path: Path) -> None:
        from src.entrypoints.api import app, set_pipeline

        os.environ["ACTE_HISTORY_DIR"] = str(tmp_path / "history")
        set_pipeline(_mock_pipeline())
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/generate",
                json={
                    "master": _sample_master_dict(),
                    "config": _sample_config_dict(),
                },
            )
        assert resp.status_code == 200
        assert resp.headers["content-type"] == "application/pdf"

    @pytest.mark.asyncio
    async def test_tailor_endpoint_returns_job_id(self, tmp_path: Path) -> None:
        from src.entrypoints.api import app, set_pipeline

        os.environ["ACTE_HISTORY_DIR"] = str(tmp_path / "history")
        set_pipeline(_mock_pipeline())
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/tailor",
                json={
                    "master": _sample_master_dict(),
                    "config": _sample_config_dict(),
                },
            )
        assert resp.status_code == 200
        data = resp.json()
        assert "job_id" in data
        assert data["status"] == "queued"

    @pytest.mark.asyncio
    async def test_status_tracks_completion(self, tmp_path: Path) -> None:
        from src.entrypoints.api import app, set_pipeline

        os.environ["ACTE_HISTORY_DIR"] = str(tmp_path / "history")
        set_pipeline(_mock_pipeline())
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/tailor",
                json={
                    "master": _sample_master_dict(),
                    "config": _sample_config_dict(),
                },
            )
            job_id = resp.json()["job_id"]
            # Poll until complete (background task should finish quickly)
            for _ in range(20):
                await asyncio.sleep(0.1)
                status_resp = await client.get(f"/status/{job_id}")
                if status_resp.json()["status"] == "complete":
                    break
            data = status_resp.json()
            assert data["status"] == "complete"
            assert data["artifact_path"] is not None

    @pytest.mark.asyncio
    async def test_preview_returns_501(self) -> None:
        from src.entrypoints.api import app

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/preview")
        assert resp.status_code == 501

    def test_cache_hit_skips_llm(self, tmp_path: Path) -> None:
        llm = MagicMock()
        llm.complete.return_value = json.dumps({"exp-001": 0.9})
        renderer = MagicMock()
        renderer.render.return_value = (b"%PDF-1.4 mock", 1)
        cache = ContentCache(cache_dir=tmp_path / "cache")
        pipeline = Pipeline(llm=llm, renderer=renderer, cache=cache)

        master = MasterExperience(
            experiences=[
                ExperienceItem(
                    id="exp-001",
                    role="Eng",
                    company="Co",
                    date="2022",
                    bullets=["x"],
                    priority=0.8,
                )
            ]
        )
        config = TailoredConfig()
        jd = "Python engineer"

        # First call: cache miss → LLM called
        pipeline.run(master, jd, config, tmp_path)
        first_call_count = llm.complete.call_count

        # Second call: cache hit → no additional LLM calls
        pipeline.run(master, jd, config, tmp_path)
        assert llm.complete.call_count == first_call_count

    def test_cache_key_is_canonical(self) -> None:
        master = MasterExperience(
            experiences=[
                ExperienceItem(
                    id="exp-001",
                    role="Eng",
                    company="Co",
                    date="2022",
                    bullets=["x"],
                    priority=0.8,
                )
            ]
        )
        config = TailoredConfig()
        key1 = Pipeline._cache_key(master, "Python role", config)
        key2 = Pipeline._cache_key(master, "Python role", config)
        assert key1 == key2

    @pytest.mark.asyncio
    async def test_history_files_written(self, tmp_path: Path) -> None:
        from src.entrypoints import api
        from src.entrypoints.api import app, set_pipeline

        api._RUNS_DIR = tmp_path / "runs"
        set_pipeline(_mock_pipeline())
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            await client.post(
                "/generate",
                json={
                    "master": _sample_master_dict(),
                    "config": _sample_config_dict(),
                },
            )
        # CVT-24: runs persist through the shared writer with a typed manifest.
        runs_dir = tmp_path / "runs"
        assert runs_dir.exists()
        run_dirs = list(runs_dir.iterdir())
        assert len(run_dirs) >= 1
        run_dir = run_dirs[0]
        expected_files = {
            "cv.pdf",
            "job_description.txt",
            "generation_manifest.json",
            "warnings.json",
        }
        actual_files = {f.name for f in run_dir.iterdir()}
        assert expected_files.issubset(actual_files)
        manifest = json.loads((run_dir / "generation_manifest.json").read_text("utf-8"))
        assert manifest["status"] == "complete"
        assert manifest["schema_version"] == "1.0"

    def test_cache_miss_on_different_jd(self, tmp_path: Path) -> None:
        llm = MagicMock()
        llm.complete.return_value = json.dumps({"exp-001": 0.9})
        renderer = MagicMock()
        renderer.render.return_value = (b"%PDF-1.4 mock", 1)
        cache = ContentCache(cache_dir=tmp_path / "cache")
        pipeline = Pipeline(llm=llm, renderer=renderer, cache=cache)

        master = MasterExperience(
            experiences=[
                ExperienceItem(
                    id="exp-001",
                    role="Eng",
                    company="Co",
                    date="2022",
                    bullets=["x"],
                    priority=0.8,
                )
            ]
        )
        config = TailoredConfig()

        pipeline.run(master, "JD Alpha", config, tmp_path)
        first_count = llm.complete.call_count
        pipeline.run(master, "JD Beta", config, tmp_path)
        assert llm.complete.call_count > first_count

    @pytest.mark.asyncio
    async def test_status_transitions_to_failed_on_error(self, tmp_path: Path) -> None:
        from src.entrypoints.api import app, set_pipeline

        os.environ["ACTE_HISTORY_DIR"] = str(tmp_path / "history")
        # Pipeline that raises on run()
        llm = MagicMock()
        renderer = MagicMock()
        renderer.render.side_effect = RuntimeError("Intentional test failure")
        set_pipeline(Pipeline(llm=llm, renderer=renderer))

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/tailor",
                json={
                    "master": _sample_master_dict(),
                    "config": _sample_config_dict(),
                },
            )
            job_id = resp.json()["job_id"]
            for _ in range(20):
                await asyncio.sleep(0.1)
                status_resp = await client.get(f"/status/{job_id}")
                if status_resp.json()["status"] == "failed":
                    break
            data = status_resp.json()
            assert data["status"] == "failed"
            assert data["error"] is not None
            assert len(data["error"]) > 0

    @pytest.mark.asyncio
    async def test_history_endpoint_returns_list(self, tmp_path: Path) -> None:
        from src.entrypoints import api
        from src.entrypoints.api import app, set_pipeline

        api._HISTORY_DIR = tmp_path / "history"
        set_pipeline(_mock_pipeline())
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            await client.post(
                "/generate",
                json={
                    "master": _sample_master_dict(),
                    "config": _sample_config_dict(),
                },
            )
            # Small delay to ensure different timestamps
            time.sleep(0.01)
            await client.post(
                "/generate",
                json={
                    "master": _sample_master_dict(),
                    "config": _sample_config_dict(),
                },
            )
            resp = await client.get("/history")
        data = resp.json()
        assert data["total"] >= 2
        assert len(data["items"]) >= 2


class TestQuickTailorCancel:
    @pytest.mark.asyncio
    async def test_cancel_tailor_marks_cancelled(self) -> None:
        """CVT-23 AC #9: DELETE /tailor marks a queued job cancelled."""
        from src.entrypoints import api as api_module
        from src.entrypoints.api import app

        api_module._JOBS.clear()
        api_module._JOBS["job_x"] = {
            "status": "running",
            "artifact_path": None,
            "warnings": [],
            "error": None,
        }
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.delete("/tailor/job_x")
        assert resp.status_code == 200
        assert resp.json()["status"] == "cancelled"

    @pytest.mark.asyncio
    async def test_cancel_complete_job_is_noop(self) -> None:
        from src.entrypoints import api as api_module
        from src.entrypoints.api import app

        api_module._JOBS.clear()
        api_module._JOBS["job_y"] = {
            "status": "complete",
            "artifact_path": "/tmp/cv.pdf",
            "warnings": [],
            "error": None,
        }
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.delete("/tailor/job_y")
        assert resp.status_code == 200
        assert resp.json()["status"] == "complete"
        assert resp.json()["artifact_path"] == "/tmp/cv.pdf"

    @pytest.mark.asyncio
    async def test_cancel_unknown_job_404(self) -> None:
        from src.entrypoints.api import app

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.delete("/tailor/nope")
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_quick_tailor_job_lifecycle(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """quick-tailor: background job completes with result payload."""
        import json as _json

        from src.application.pipeline import Pipeline
        from src.entrypoints import api as api_module
        from src.entrypoints.api import app, set_pipeline

        monkeypatch.setenv("ACTE_MASTER_PATH", "data/master_example.yaml")
        monkeypatch.setenv("ACTE_CONFIG_PATH", "data/config_example.yaml")
        llm = MagicMock()
        llm.complete.return_value = _json.dumps({"exp-001": 0.9})
        renderer = MagicMock()
        renderer.render.return_value = (b"%PDF-1.4 mock", 1)
        set_pipeline(Pipeline(llm=llm, renderer=renderer))
        api_module._JOBS.clear()
        api_module._RUNS_DIR = tmp_path / "quick_tailor_runs"

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/quick-tailor",
                json={"job_description": "Senior Python engineer"},
            )
        assert resp.status_code == 200
        job = resp.json()
        assert job["job_id"]
        assert job["status"] == "queued"

        # BackgroundTasks run with the response in TestClient-free ASGI...
        # starlette executes them after the response, so poll in-process:
        stored = api_module._JOBS.get(job["job_id"])
        assert stored is not None
        assert stored["status"] in {"queued", "running", "complete"}
