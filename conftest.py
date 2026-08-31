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
        from tests.benchmarks.test_perf_benchmarks import _RESULTS
    except ImportError:
        return
    if _RESULTS.get("runs"):
        Path(results_path).write_text(
            json.dumps(_RESULTS, indent=2), encoding="utf-8"
        )
