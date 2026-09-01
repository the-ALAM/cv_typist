"""Tests for /quick-generate and /download endpoints."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from src.application.pipeline import Pipeline

# Hermetic: point the API's default master path at the tracked safe example
# fixture instead of the gitignored per-developer data/master.yaml.
_MASTER_ENV = {"ACTE_MASTER_PATH": "data/master_example.yaml"}


def _mock_pipeline() -> Pipeline:
    llm = MagicMock()
    llm.complete.return_value = json.dumps({"exp-001": 0.9})
    renderer = MagicMock()
    renderer.render.return_value = (b"%PDF-1.4 mock", 1)
    return Pipeline(llm=llm, renderer=renderer)


@pytest.mark.e2e
class TestQuickGenerate:
    @pytest.mark.asyncio
    async def test_quick_generate_returns_pdf_with_headers(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from src.entrypoints import api as api_module
        from src.entrypoints.api import app, set_pipeline

        for key, value in _MASTER_ENV.items():
            monkeypatch.setenv(key, value)
        api_module._RUNS_DIR = tmp_path / "runs"
        api_module._HISTORY_DIR = tmp_path / "history"
        set_pipeline(_mock_pipeline())
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/quick-generate",
                json={"job_description": "Senior Python engineer at fintech"},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert data["job_id"]
        assert len(data["job_id"]) == 12
        assert data["page_count"] == 1
        assert data["pdf_base64"]
        assert data["cover_letter"] is None
        assert data["gap_report"] is None
        # Decode and verify PDF bytes
        import base64

        assert base64.b64decode(data["pdf_base64"]) == b"%PDF-1.4 mock"

    @pytest.mark.asyncio
    async def test_quick_generate_writes_history(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from src.entrypoints import api as api_module
        from src.entrypoints.api import app, set_pipeline

        for key, value in _MASTER_ENV.items():
            monkeypatch.setenv(key, value)
        api_module._RUNS_DIR = tmp_path / "runs"
        set_pipeline(_mock_pipeline())
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/quick-generate",
                json={"job_description": "Data scientist role"},
            )
        assert resp.status_code == 200
        data = resp.json()
        job_id = data["job_id"]
        runs_dir = tmp_path / "runs"
        assert runs_dir.exists()
        matching = list(runs_dir.glob(f"*_{job_id}"))
        assert len(matching) == 1
        assert (matching[0] / "cv.pdf").exists()
        assert (matching[0] / "generation_manifest.json").exists()

    @pytest.mark.asyncio
    async def test_quick_generate_invalid_request(self, tmp_path: Path) -> None:
        from src.entrypoints import api as api_module
        from src.entrypoints.api import app, set_pipeline

        api_module._HISTORY_DIR = tmp_path / "history"
        api_module._RUNS_DIR = tmp_path / "runs"
        set_pipeline(_mock_pipeline())
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/quick-generate",
                json={"outputs": ["cv"]},
            )
        assert resp.status_code == 422


@pytest.mark.e2e
class TestDownload:
    @pytest.mark.asyncio
    async def test_download_existing_job(self, tmp_path: Path) -> None:
        """Legacy compatibility: pre-CVT-24 history dirs stay downloadable."""
        from src.entrypoints import api as api_module
        from src.entrypoints.api import app

        history_dir = tmp_path / "history"
        history_dir.mkdir(parents=True, exist_ok=True)
        api_module._HISTORY_DIR = history_dir
        api_module._RUNS_DIR = tmp_path / "runs"

        job_id = "abc123def456"
        run_dir = history_dir / f"20250719_123456_{job_id}"
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "resume.pdf").write_bytes(b"%PDF-1.4 test data")

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get(f"/download/{job_id}")
        assert resp.status_code == 200
        assert resp.headers["content-type"] == "application/pdf"
        assert resp.content == b"%PDF-1.4 test data"

    @pytest.mark.asyncio
    async def test_download_new_style_run(self, tmp_path: Path) -> None:
        """CVT-24: new run packages (cv.pdf) are downloadable too."""
        from src.entrypoints import api as api_module
        from src.entrypoints.api import app

        runs_dir = tmp_path / "runs"
        job_id = "new123abc456"
        run_dir = runs_dir / f"20260901T120000Z_{job_id}"
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "cv.pdf").write_bytes(b"%PDF-1.4 new style")
        api_module._RUNS_DIR = runs_dir
        api_module._HISTORY_DIR = tmp_path / "history"

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get(f"/download/{job_id}")
        assert resp.status_code == 200
        assert resp.content == b"%PDF-1.4 new style"

    @pytest.mark.asyncio
    async def test_download_missing_job_returns_404(self, tmp_path: Path) -> None:
        from src.entrypoints import api as api_module
        from src.entrypoints.api import app

        api_module._HISTORY_DIR = tmp_path / "history"
        api_module._RUNS_DIR = tmp_path / "runs"
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/download/nonexistent")
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_download_routes_exist(self, tmp_path: Path) -> None:
        from src.entrypoints.api import app

        routes = {r.path for r in app.routes}
        assert "/quick-generate" in routes
        assert "/download/{job_id}" in routes
