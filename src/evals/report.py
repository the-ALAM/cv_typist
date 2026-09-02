"""Deterministic JSON and Markdown reports for live comparisons."""

from __future__ import annotations

import json
import math
from pathlib import Path
from statistics import fmean
from typing import TypedDict

from .live_models import LiveRunRecord, PairwiseComparisonRecord


class LatencyStats(TypedDict):
    mean: float
    p95: float


class AggregateStats(TypedDict):
    wins: int
    losses: int
    ties: int
    invalid_verdicts: int
    call_count: int
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    cost_usd: float | None


class ComparisonReport(TypedDict):
    schema_version: str
    scenarios: list[dict[str, str | bool | None]]
    aggregate: AggregateStats
    regressions: list[str]
    latency_ms: dict[str, LatencyStats]


def build_comparison_report(
    runs: list[LiveRunRecord], comparisons: list[PairwiseComparisonRecord]
) -> ComparisonReport:
    ordered_runs = sorted(runs, key=lambda record: (record.scenario_id, record.variant.name))
    ordered_comparisons = sorted(comparisons, key=lambda record: record.scenario_id)
    valid = [record for record in ordered_comparisons if record.valid]
    primary = sorted({record.side_a for record in valid} | {record.side_b for record in valid})
    candidate = primary[-1] if primary else "candidate"
    wins = sum(
        1
        for record in valid
        if (record.overall_winner == "A" and record.side_a == candidate)
        or (record.overall_winner == "B" and record.side_b == candidate)
    )
    losses = sum(1 for record in valid if record.overall_winner != "tie") - wins
    ties = sum(1 for record in valid if record.overall_winner == "tie")
    telemetry = [call for record in ordered_runs for call in record.telemetry]
    latency_by_variant: dict[str, list[float]] = {}
    for record in ordered_runs:
        latency_by_variant.setdefault(record.variant.name, []).extend(
            call.latency_ms for call in record.telemetry
        )
    latency = {
        name: LatencyStats(mean=round(fmean(values), 3), p95=round(_percentile(values, 0.95), 3))
        for name, values in sorted(latency_by_variant.items())
    }
    costs = [call.cost_usd for call in telemetry if call.cost_usd is not None]
    regressions = sorted(
        f"{record.scenario_id}:{gate}"
        for record in ordered_runs
        for gate in record.hard_gates.regressions
    )
    return ComparisonReport(
        schema_version="1.0",
        scenarios=[
            {
                "scenario_id": record.scenario_id,
                "side_a": record.side_a,
                "side_b": record.side_b,
                "winner": record.overall_winner,
                "valid": record.valid,
                "rejection_reason": record.rejection_reason,
            }
            for record in ordered_comparisons
        ],
        aggregate=AggregateStats(
            wins=wins,
            losses=losses,
            ties=ties,
            invalid_verdicts=len(ordered_comparisons) - len(valid),
            call_count=len(telemetry),
            prompt_tokens=_sum_available([call.prompt_tokens for call in telemetry]),
            completion_tokens=_sum_available([call.completion_tokens for call in telemetry]),
            total_tokens=_sum_available([call.total_tokens for call in telemetry]),
            cost_usd=round(sum(costs), 6) if costs else None,
        ),
        regressions=regressions,
        latency_ms=latency,
    )


def write_comparison_reports(
    out_dir: Path, runs: list[LiveRunRecord], comparisons: list[PairwiseComparisonRecord]
) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    report = build_comparison_report(runs, comparisons)
    json_path = out_dir / "comparison.json"
    markdown_path = out_dir / "comparison.md"
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    aggregate = report["aggregate"]
    lines = [
        "# Live Model Comparison",
        "",
        f"- Wins: {aggregate['wins']}",
        f"- Losses: {aggregate['losses']}",
        f"- Ties: {aggregate['ties']}",
        f"- Invalid verdicts: {aggregate['invalid_verdicts']}",
        f"- Calls: {aggregate['call_count']}",
        f"- Regressions: {len(report['regressions'])}",
        "",
        "## Latency",
        "",
    ]
    lines.extend(
        f"- {name}: mean {stats['mean']:.1f} ms, p95 {stats['p95']:.1f} ms"
        for name, stats in report["latency_ms"].items()
    )
    lines.extend(["", "## Scenarios", ""])
    lines.extend(
        f"- {row['scenario_id']}: {row['winner'] if row['valid'] else 'invalid'}"
        for row in report["scenarios"]
    )
    markdown_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path, markdown_path


def _percentile(values: list[float], quantile: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered) * quantile) - 1)]


def _sum_available(values: list[int | None]) -> int | None:
    available = [value for value in values if value is not None]
    return sum(available) if available else None
