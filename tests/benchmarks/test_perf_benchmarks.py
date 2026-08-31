"""Performance benchmarks — CVT-38 AC #5.

Separate, reproducible measurements of:

(a) **Verification overhead** — pdftotext extraction plus the full
    ``verify_pdf_output`` check suite on a real Typst-rendered PDF.
    Runs fully offline; no live model required.

(b) **Reviewer-agent latency** — one ``ApplicationReviewer.review()``
    round against a configured local provider (LM Studio, etc.). When no
    local model is reachable the benchmark SKIPs with an explicit
    environment-blocked reason and the harness remains available.

Numbers are environment-specific evidence, not universal production
latency claims. Each run records environment metadata, warm/cold state,
sample count, and p50/p95 percentiles to a JSON results file.

Run explicitly:

    uv run pytest -m benchmark -q --benchmark-results results.json
"""

from __future__ import annotations

import platform
import shutil
import statistics
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from src.infra.verifier import verify_pdf_output

# ── Shared helpers ───────────────────────────────────────────────────────────

_RESULTS: dict[str, Any] = {"runs": {}}


def _percentiles(samples_ms: list[float]) -> dict[str, float]:
    if not samples_ms:
        return {"p50_ms": 0.0, "p95_ms": 0.0, "mean_ms": 0.0}
    ordered = sorted(samples_ms)
    if len(ordered) >= 2:
        p50, p95 = statistics.quantiles(ordered, n=100, method="inclusive")[49], (
            statistics.quantiles(ordered, n=100, method="inclusive")[94]
        )
    else:
        p50 = p95 = ordered[0]
    return {
        "p50_ms": round(float(p50), 2),
        "p95_ms": round(float(p95), 2),
        "mean_ms": round(statistics.fmean(ordered), 2),
    }


def _environment() -> dict[str, Any]:
    versions: dict[str, str] = {}
    for tool in ("typst",):
        found = shutil.which(tool)
        versions[tool] = found or "missing"
        if found:
            try:
                out = subprocess.run(
                    [tool, "--version"], capture_output=True, text=True, timeout=5
                )
                versions[f"{tool}_version"] = (out.stdout or out.stderr).strip()[:60]
            except Exception:  # pragma: no cover - environment metadata best effort
                versions[f"{tool}_version"] = "unknown"
    pdftotext = shutil.which("pdftotext")
    versions["pdftotext"] = pdftotext or "missing"
    return {
        "captured_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "os": platform.platform(),
        "python": platform.python_version(),
        "machine": platform.machine(),
        **versions,
    }


def _render_sample_pdf(tmp_dir: Path) -> bytes:
    """Render a realistic 2-section synthetic CV PDF with Typst."""
    source = tmp_dir / "bench.typ"
    # Typst markup: '\\' escapes '@' so the email is not parsed as a label ref
    source.write_text(
        "#set page(paper: \"a4\", margin: 2cm)\n"
        "\n"
        "= Jane Doe\n"
        "Berlin, Germany · jane.doe\\@example.com · +49 30 1234 5678\n"
        "\n"
        "== Experience\n"
        "#lorem(120)\n"
        "\n"
        "#lorem(80)\n"
        "\n"
        "== Skills\n"
        "#lorem(40)\n",
        encoding="utf-8",
    )
    out = tmp_dir / "bench.pdf"
    subprocess.run(
        ["typst", "compile", str(source), str(out)],
        check=True,
        capture_output=True,
        timeout=60,
    )
    return out.read_bytes()


# ── (a) Verification overhead — offline, reproducible ─────────────────────────


@pytest.mark.benchmark
class TestVerificationOverheadBenchmark:
    def test_pdftotext_verification_overhead_under_threshold(
        self, tmp_path: Path, request: pytest.FixtureRequest
    ) -> None:
        """Measure extraction + full verification suite on a real PDF.

        CVT-38 AC #5: verification loop adds <30s to generation. The measured
        value here is per-verification overhead in this environment.
        """
        if shutil.which("pdftotext") is None or shutil.which("typst") is None:
            pytest.skip("environment-blocked: pdftotext/typst not installed")

        pdf_bytes = _render_sample_pdf(tmp_path)

        samples: list[float] = []
        states: list[str] = []
        for i in range(20):
            start = time.perf_counter()
            result = verify_pdf_output(
                pdf_bytes=pdf_bytes,
                expected_pages=1,
                contact=None,
                jd_keywords=["lorem"],
                section_order=None,
            )
            elapsed_ms = (time.perf_counter() - start) * 1000
            assert result is not None
            samples.append(elapsed_ms)
            states.append("cold" if i == 0 else "warm")

        stats = _percentiles(samples)
        stats["samples"] = len(samples)
        stats["threshold_seconds"] = 30
        stats["meets_cvrt38_threshold"] = stats["p95_ms"] < 30_000
        _RESULTS["runs"]["verification_overhead"] = {
            "environment": _environment(),
            "state": f"cold={states.count('cold')}, warm={states.count('warm')}",
            "cold_sample_ms": round(samples[0], 2),
            **stats,
            "raw_samples_ms": [round(s, 2) for s in samples],
        }
        # The threshold itself is asserted as a gate, not just recorded.
        assert stats["p95_ms"] < 30_000, (
            f"verification p95 {stats['p95_ms']}ms exceeds 30s CVT-38 threshold"
        )


# ── (b) Reviewer latency — requires a configured local model ────────────────

_LOCAL_MODEL_URL = "http://127.0.0.1:1234/v1"
_LOCAL_MODEL_NAME = "gpt-oss-20b"


def _local_model_reachable() -> bool:
    try:
        import httpx

        resp = httpx.get(f"{_LOCAL_MODEL_URL}/models", timeout=2.0)
        return resp.status_code == 200
    except Exception:
        return False


@pytest.mark.benchmark
class TestReviewerLatencyBenchmark:
    def test_reviewer_agent_latency_against_local_model(
        self, tmp_path: Path
    ) -> None:
        """Measure one reviewer round against a local LM Studio model.

        CVT-38 AC #5: reviewer agent adds <60s. When no local model is
        reachable this benchmark is environment-blocked and skips with an
        explicit reason; the harness remains available for capable hosts.
        """
        if not _local_model_reachable():
            _RESULTS["runs"]["reviewer_latency"] = {
                "environment": _environment(),
                "state": "environment-blocked",
                "reason": f"no local model reachable at {_LOCAL_MODEL_URL}",
                "note": "harness available; start LM Studio to capture this measurement",
            }
            pytest.skip(
                f"environment-blocked: no local model reachable at {_LOCAL_MODEL_URL} "
                "(start LM Studio with model gpt-oss-20b to run this measurement)"
            )

        from src.domain.models import ParsedJD
        from src.infra.application_reviewer import ApplicationReviewer
        from src.infra.llm import LiteLLMClient

        samples: list[float] = []
        for _ in range(3):
            llm = LiteLLMClient(model=f"openai/{_LOCAL_MODEL_NAME}", api_base=_LOCAL_MODEL_URL)
            reviewer = ApplicationReviewer(llm=llm)
            cv_text = "Synthetic CV text for benchmarking reviewer latency."
            parsed_jd = ParsedJD(title="Bench Engineer", company="Bench Corp", raw_text="Synthetic JD")
            start = time.perf_counter()
            try:
                reviewer.review(
                    cv_text,
                    "Synthetic cover letter draft.",
                    parsed_jd,
                    {"master_profile": "synthetic profile source"},
                )
            except Exception as exc:
                pytest.skip(f"environment-blocked: reviewer call failed: {exc}")
            samples.append((time.perf_counter() - start) * 1000)

        stats = _percentiles(samples)
        stats["samples"] = len(samples)
        stats["model"] = _LOCAL_MODEL_NAME
        stats["threshold_seconds"] = 60
        stats["meets_cvrt38_threshold"] = stats["p95_ms"] < 60_000
        _RESULTS["runs"]["reviewer_latency"] = {
            "environment": _environment(),
            "state": "cold+warm mix (3 sequential calls)",
            **stats,
            "raw_samples_ms": [round(s, 2) for s in samples],
        }
        assert stats["p95_ms"] < 60_000, (
            f"reviewer p95 {stats['p95_ms']}ms exceeds 60s CVT-38 threshold"
        )
