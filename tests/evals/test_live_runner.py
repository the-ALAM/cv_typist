from __future__ import annotations

import json
from pathlib import Path

from src.domain.exceptions import SelectionError
from src.evals.corpus import corpus
from src.evals.live_runner import LiveEvalRunner, Variant, parse_variant
from src.evals.report import write_comparison_reports


class FakeLLM:
    def __init__(self, model: str) -> None:
        self.model = model
        self.calls = 0

    def complete(self, system: str, user: str) -> str:
        self.calls += 1
        return f"{self.model} output for {len(user)} chars"


class RetryOnceLLM(FakeLLM):
    def complete(self, system: str, user: str) -> str:
        self.calls += 1
        if self.calls == 1:
            raise SelectionError("transient failure")
        return f"{self.model} recovered"


def test_variant_config_parsing_is_stable() -> None:
    variant = parse_variant("candidate:model=glm,optimization_level=optimize,max_pages=2")
    assert variant.name == "candidate"
    assert variant.model == "glm"
    assert variant.optimization_level == "optimize"
    assert variant.config_overrides == {"max_pages": "2"}


def test_smoke_records_telemetry_and_persists_run(tmp_path: Path) -> None:
    runner = LiveEvalRunner(
        tmp_path,
        client_factory=lambda variant: FakeLLM(variant.model),
        gate_runner=lambda scenario: [],
    )
    variant = Variant(name="baseline", model="fake", optimization_level="standard")
    [record] = runner.run_smoke([corpus()[0]], variant)
    assert len(record.telemetry) == 1
    assert record.telemetry[0].prompt_hash
    assert record.telemetry[0].latency_ms >= 0
    assert Path(record.artifact_refs[0]).exists()
    persisted = json.loads((tmp_path / record.run_id / "run.json").read_text())
    assert persisted["variant"]["model"] == "fake"


def test_smoke_records_retry_count(tmp_path: Path) -> None:
    runner = LiveEvalRunner(
        tmp_path,
        client_factory=lambda variant: RetryOnceLLM(variant.model),
        gate_runner=lambda scenario: [],
    )
    [record] = runner.run_smoke(
        [corpus()[0]], Variant(name="baseline", model="fake", optimization_level="standard")
    )
    assert record.telemetry[0].retries == 1


def test_comparison_report_has_metrics_and_deterministic_files(tmp_path: Path) -> None:
    runner = LiveEvalRunner(
        tmp_path,
        client_factory=lambda variant: FakeLLM(variant.model),
        gate_runner=lambda scenario: [],
    )
    scenarios = corpus()[:2]
    baseline = Variant(name="baseline", model="a", optimization_level="standard")
    candidate = Variant(name="candidate", model="b", optimization_level="optimize")
    runs = runner.run_smoke(scenarios, baseline) + runner.run_smoke(scenarios, candidate)
    json_path, markdown_path = write_comparison_reports(tmp_path, runs, [])
    report = json.loads(json_path.read_text())
    assert report["aggregate"]["call_count"] == 4
    assert set(report["latency_ms"]) == {"baseline", "candidate"}
    assert "# Live Model Comparison" in markdown_path.read_text()
