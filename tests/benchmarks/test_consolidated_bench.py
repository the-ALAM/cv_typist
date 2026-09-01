"""CVT-20 Phase B — live LM Studio smoke: specialist vs consolidated (AC #10).

Benchmark-marked (deselected from normal CI); run with:
    uv run pytest -m benchmark --benchmark-results bench_consolidated.json

Requires LM Studio at http://127.0.0.1:1234/v1 (model: gpt-oss-20b); skips
with an explicit recorded reason when unavailable. Measures per path:
LLM call count, wall time, and gate outcomes (grounding failures count,
style failures, verification passed, pages).
"""

from __future__ import annotations

import time
from pathlib import Path

import httpx
import pytest

from src.application.pipeline import Pipeline
from src.infra.renderer import Renderer
from src.infra.verifier import PdfVerifier

pytestmark = pytest.mark.benchmark

# Shared results sink written by the root conftest sink (same pattern as
# the CVT-38 perf benchmarks).
_RESULTS: dict = {"consolidated_vs_specialist": {}}

_LOCAL_MODEL_URL = "http://127.0.0.1:1234/v1"
_LOCAL_MODEL_NAME = "gpt-oss-20b"

_JDS = [
    "Senior Python Engineer at ExampleCorp. Required skills: Python. "
    "Preferred: kubernetes. You will build backend services and own reliability.",
    "Staff Data Platform Engineer at DataCorp. Required skills: Spark. "
    "Preferred: airflow. You will own ingestion pipelines and data quality.",
    "DevOps Lead at InfraCorp. Required skills: Python. Preferred: terraform. "
    "You will lead platform automation and incident response.",
]


def _master():
    from src.domain.models import ExperienceItem, MasterExperience, PersonalInfo

    e1 = ExperienceItem(
        id="exp-1", role="Backend Engineer", company="Acme",
        date="2021-01 - 2023-06", bullets=["Built Python services"], priority=0.9,
    )
    e2 = ExperienceItem(
        id="exp-2", role="Data Engineer", company="Beta",
        date="2020-01 - 2021-01", bullets=["Built Spark pipelines"], priority=0.7,
    )
    return MasterExperience(
        experiences=[e1, e2],
        personal=PersonalInfo(name="Synthetic", email="s@example.com"),
    )


def _agents(pipeline, llm):
    from src.infra.consolidated_drafter import ConsolidatedDrafter
    from src.infra.jd_parser import JDParserAgent
    from src.infra.summary_writer import SummaryWriter

    pipeline.attach_agents(
        jd_parser=JDParserAgent(llm=llm),
        summary_writer=SummaryWriter(llm=llm),
        consolidated_drafter=ConsolidatedDrafter(llm=llm),
    )


def _try_llm() -> object | None:
    try:
        resp = httpx.get(f"{_LOCAL_MODEL_URL}/models", timeout=2.0)
        models = {m["id"] for m in resp.json().get("data", [])}
        if _LOCAL_MODEL_NAME in models:
            from src.infra.llm import LiteLLMClient

            return LiteLLMClient(
                model=f"openai/{_LOCAL_MODEL_NAME}", api_base=_LOCAL_MODEL_URL
            )
    except Exception:
        return None
    return None


def test_consolidated_vs_specialist_live():
    llm = _try_llm()
    if llm is None:
        _RESULTS["consolidated_vs_specialist"] = {
            "state": "environment-blocked",
            "reason": f"no local model at {_LOCAL_MODEL_URL}",
        }
        pytest.skip(f"no local model at {_LOCAL_MODEL_URL}")

    results: dict[str, object] = {}
    for jd_label, jd in zip(("jd1", "jd2", "jd3"), _JDS, strict=True):
        for path, flag in (("specialist", False), ("consolidated", True)):
            from src.domain.models import TailoredConfig

            fresh_llm = _try_llm()
            renderer = Renderer(
                templates_dir=Path("templates"), template_name="resume.typ.j2"
            )
            pipeline = Pipeline(llm=fresh_llm, renderer=renderer)
            _agents(pipeline, pipeline.instrumented_llm)
            config = TailoredConfig(
                consolidated_drafting=flag, max_pages=2, generate_summary=True
            )
            import tempfile

            with tempfile.TemporaryDirectory() as tmp:
                start = time.perf_counter()
                artifact = pipeline.run(_master(), jd, config, Path(tmp))
                elapsed = time.perf_counter() - start

                verifier = PdfVerifier()
                verification = verifier.verify_pdf_output(
                    artifact.pdf_bytes, expected_pages=2, contact=_master().personal
                )
                failed_checks = [
                    c.name for c in verification.checks if c.status.value == "failed"
                ]

            results[f"{jd_label}/{path}"] = {
                "llm_calls": artifact.telemetry["llm_call_count"],
                "wall_s": round(elapsed, 2),
                "grounding_failures": len(artifact.grounding_failures),
                "warnings": len(artifact.warnings),
                "verify_failed_checks": failed_checks,
                "pages": artifact.final_page_count,
                "source": artifact.tailoring_plan["source"],
                "selected": artifact.tailoring_plan["selected_experience_ids"],
                "summary": bool(artifact.tailoring_plan["has_summary"]),
            }

    # Decision-gate aggregates: schema-valid + usable draft rate per path.
    consolidated_runs = [k for k in results if k.endswith("/consolidated")]
    consolidated_ok = sum(
        1 for k in consolidated_runs if results[k]["source"] == "consolidated"
    )
    gate = {
        "consolidated_success_rate": consolidated_ok / max(len(consolidated_runs), 1),
        "threshold": 0.8,
    }
    results["decision_gate"] = gate
    _RESULTS["consolidated_vs_specialist"] = results
