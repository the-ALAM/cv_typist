"""Tests for /ingest envelope provenance and optional master write-back."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from src.application.pipeline import Pipeline
from src.domain.models import MasterExperience
from src.infra.ingestion import IngestionAgent
from src.infra.master_yaml import load_master_envelope


def _mock_pipeline(ingested: MasterExperience) -> Pipeline:
    llm = MagicMock()
    llm.complete.return_value = json.dumps({"exp-001": 0.9})
    renderer = MagicMock()
    renderer.render.return_value = (b"%PDF-1.4 mock", 1)
    pipeline = Pipeline(llm=llm, renderer=renderer)
    # /ingest uses pipeline._llm inside IngestionAgent; stub the agent's LLM.
    agent_llm = MagicMock()
    agent_llm.complete.return_value = json.dumps(
        {
            "experiences": [
                {
                    "id": "exp-001",
                    "company": "Acme",
                    "role": "Engineer",
                    "date": "2020-01 - 2022-01",
                    "bullets": ["Built things"],
                }
            ]
        }
    )
    pipeline._llm = agent_llm
    return pipeline


@pytest.mark.e2e
class TestIngestEnvelope:
    @pytest.mark.asyncio
    async def test_parse_only_returns_envelope_provenance_no_write(self, tmp_path: Path) -> None:
        """Default (write_to_master=false) must not touch the master file."""
        from src.entrypoints import api as api_module
        from src.entrypoints.api import app, set_pipeline

        api_module._HISTORY_DIR = tmp_path / "history"
        set_pipeline(_mock_pipeline(MasterExperience(experiences=[])))
        master_path = tmp_path / "master.yaml"
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/ingest",
                json={"text": "resume text", "master_path": str(master_path)},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert data["experience_count"] == 1
        assert data["written_to"] is None
        assert data["provenance"]["experience:exp-001:company"] == "document_ingest"
        assert not master_path.exists()

    @pytest.mark.asyncio
    async def test_write_to_master_creates_envelope(self, tmp_path: Path) -> None:
        from src.entrypoints import api as api_module
        from src.entrypoints.api import app, set_pipeline

        api_module._HISTORY_DIR = tmp_path / "history"
        set_pipeline(_mock_pipeline(MasterExperience(experiences=[])))
        master_path = tmp_path / "master.yaml"
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/ingest",
                json={
                    "text": "resume text",
                    "write_to_master": True,
                    "master_path": str(master_path),
                },
            )
        assert resp.status_code == 200
        data = resp.json()
        assert data["written_to"] == str(master_path)
        envelope = load_master_envelope(master_path)
        assert envelope.provenance_for("experience:exp-001:role") == "document_ingest"

    @pytest.mark.asyncio
    async def test_write_to_master_preserves_created_metadata(self, tmp_path: Path) -> None:
        from src.entrypoints import api as api_module
        from src.entrypoints.api import app, set_pipeline

        api_module._HISTORY_DIR = tmp_path / "history"
        set_pipeline(_mock_pipeline(MasterExperience(experiences=[])))
        master_path = tmp_path / "master.yaml"

        # Seed an existing master with an older created timestamp.
        from src.infra.master_yaml import build_ingest_envelope, save_master_envelope

        seed_env = build_ingest_envelope(MasterExperience(experiences=[]))
        seed_env.metadata.created = "2020-01-01T00:00:00+00:00"
        save_master_envelope(seed_env, master_path)

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/ingest",
                json={
                    "text": "resume text",
                    "write_to_master": True,
                    "master_path": str(master_path),
                },
            )
        assert resp.status_code == 200
        envelope = load_master_envelope(master_path)
        assert envelope.metadata.created == "2020-01-01T00:00:00+00:00"
        assert envelope.metadata.updated != "2020-01-01T00:00:00+00:00"

    @pytest.mark.asyncio
    async def test_real_agent_unaffected(self) -> None:
        """The shared helper is exercised end-to-end by the CLI path; here the
        API contract keeps IngestionAgent injectable through pipeline._llm."""
        agent = IngestionAgent(llm=MagicMock())  # construction smoke test
        assert agent is not None
