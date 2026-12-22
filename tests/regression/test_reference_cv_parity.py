"""Reference-CV ground-truth parity scenario (offline, deterministic).

The candidate's outdated CV PDF is the ground truth: generating directly from
the example master profile (no JD, no AI, no network) must reproduce its
content and two-page layout. The tracked baseline text is committed so CI can
run this scenario without the private source PDF.
"""

from __future__ import annotations

import difflib
import re
from pathlib import Path

import pytest
from pypdf import PdfReader
from typer.testing import CliRunner

from src.entrypoints.cli import app
from src.infra.verifier import extract_text

pytestmark = pytest.mark.evalgate

GOLDEN_TEXT = Path(__file__).parent / "golden" / "reference_cv_ground_truth.txt"
REFERENCE_SUMMARY = (
    "Experienced Software Engineer with diverse backgrounds, adept at leveraging expertise "
    "to reach high-impact solutions across a wide range of domains."
)
REQUIRED_FACTS = [
    "Mohammad Alam",
    "Summary",
    "Work Experience",
    "Data Engineer",
    "Mendel.AI",
    "nWeave",
    "Egyptian Space Agency",
    "Skills",
    "CS Fields",
    "Projects",
    "Zeustra Data Warehouse",
    "Mendel Data Platform (RESONATE)",
    "Automated Schema Mapping and Integration (MATRIX)",
    "Self-serve Transformation Engine (TRAX)",
    "Record Aggregation and Resolution Engine (RARE)",
    "Automated Image Enhancement Service (EYES)",
    "Education",
    "Alexandria Higher Institute of Engineering and Technology",
]


def _normalize(text: str) -> str:
    text = text.lower().replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    text = text.replace("\u2013", "-").replace("\u2014", "-")
    text = re.sub(r"-\s*\n\s*", "-", text)
    text = re.sub(r"[^a-z0-9@.+]+", " ", text)
    return " ".join(text.split())


def test_reference_cv_ground_truth_parity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ACTE_RUNS_DIR", str(tmp_path / "runs"))
    output = tmp_path / "reference_cv.pdf"
    result = CliRunner().invoke(
        app,
        [
            "generate",
            "--master",
            "data/master_example.yaml",
            "--config",
            "data/config_example.yaml",
            "--output",
            str(output),
            "--quiet",
        ],
    )
    assert result.exit_code == 0, result.output
    assert output.exists()

    pages = PdfReader(str(output)).pages
    assert len(pages) == 2

    generated, _ = extract_text(output.read_bytes())
    for fact in REQUIRED_FACTS:
        assert fact in generated, f"reference CV fact missing: {fact!r}"
    assert _normalize(REFERENCE_SUMMARY) in _normalize(generated), "default reference summary missing"

    reference = GOLDEN_TEXT.read_text(encoding="utf-8")
    ref_tokens = set(_normalize(reference).split())
    gen_tokens = set(_normalize(generated).split())
    recall = len(ref_tokens & gen_tokens) / len(ref_tokens)
    precision = len(ref_tokens & gen_tokens) / len(gen_tokens)
    # Reference extraction glues bold LaTeX runs together; 0.85 token recall
    # still proves every substantive section/project/skill is reproduced.
    assert recall >= 0.85, f"reference token recall too low: {recall:.3f}"
    assert precision >= 0.85, f"reference token precision too low: {precision:.3f}"
    assert difflib.SequenceMatcher(
        None, _normalize(reference), _normalize(generated)
    ).ratio() >= 0.50

    resolved = next((tmp_path / "runs").glob("*/resolved_content.json"))
    import json

    assert json.loads(resolved.read_text(encoding="utf-8"))["summary"] == REFERENCE_SUMMARY
