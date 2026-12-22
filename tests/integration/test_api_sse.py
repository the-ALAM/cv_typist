from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_events_replays_stages_and_closes_on_completion() -> None:
    from src.entrypoints import api as api_module

    job_id = "sse-run"
    api_module._new_job(job_id)
    api_module._publish_job_event(
        job_id, "stage_started", stage="Parsing job description", elapsed_s=0.0, success=None
    )
    api_module._publish_job_event(job_id, "complete", status="complete")

    async with AsyncClient(
        transport=ASGITransport(app=api_module.app), base_url="http://test"
    ) as client:
        response = await client.get(f"/events/{job_id}")

    assert response.headers["content-type"].startswith("text/event-stream")
    assert "event: job_created" in response.text
    assert "event: stage_started" in response.text
    assert "event: complete" in response.text
    assert "retry: 3000" in response.text
