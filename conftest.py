"""Root conftest — benchmark CLI option and results sink (CVT-38 AC #5)."""

from __future__ import annotations

import json
from pathlib import Path


def pytest_addoption(parser) -> None:
    parser.addoption(
        "--benchmark-results",
        action="store",
        default=None,
        help="Write benchmark measurements to this JSON file",
    )


def pytest_sessionfinish(session, exitstatus) -> None:
    """Write captured benchmark results when --benchmark-results was given."""
    results_path = session.config.getoption("--benchmark-results", None)
    if not results_path:
        return
    try:
        from tests.benchmarks.test_consolidated_bench import (
            _RESULTS as _CONSOLIDATED_RESULTS,
        )
    except ImportError:
        _CONSOLIDATED_RESULTS = {}
    try:
        from tests.benchmarks.test_perf_benchmarks import _RESULTS
    except ImportError:
        return
    if _RESULTS.get("runs") or _CONSOLIDATED_RESULTS.get("consolidated_vs_specialist"):
        Path(results_path).write_text(
            json.dumps(
                {"runs": _RESULTS.get("runs", {}), **_CONSOLIDATED_RESULTS},
                indent=2,
            ),
            encoding="utf-8",
        )
