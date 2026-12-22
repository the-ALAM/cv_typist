"""CVT-47 — golden PDF and application-package regression suite.

Five profile-safe synthetic CV/JD fixtures exercise the real default Typst
renderer, verifier, grounding checks, and atomic run writer completely
offline (no live LLM, no external Typst packages, no real candidate profile).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import socket
from pathlib import Path
from typing import Any

import pytest
from pypdf import PdfReader
from typer.testing import CliRunner

from src.domain.models import ResolvedContent
from src.entrypoints.cli import app
from src.infra.grounding import GroundingGuard
from src.infra.llm import LiteLLMClient
from src.infra.loader import load_master
from src.infra.verifier import extract_text

pytestmark = pytest.mark.evalgate

FIXTURES = Path(__file__).parent / "fixtures"
GOLDEN_DIR = Path(__file__).parent / "golden"

CORE_OUTPUTS = {
    "cv.pdf",
    "job_description.txt",
    "resolved_content.json",
    "tailoring_plan.json",
    "verification.json",
    "warnings.json",
}

SUMMARY_TEXT = (
    "Engineer with Python, FastAPI, and SQL experience delivering reliable data platforms."
)

COVER_LETTER_JSON = {
    "opening": (
        "I am excited to apply for the Data Engineer role and build reliable data pipelines."
    ),
    "body_paragraphs": [
        (
            "Your team needs robust ETL and cloud data processing. I built Python and "
            "FastAPI services and led migration to event-driven processing with Kafka."
        ),
        "I bring SQL and PostgreSQL experience supporting analytics and reporting workflows.",
    ],
    "motivation": (
        "Medica's focus on data-driven member care matches my interest in reliable "
        "data foundations."
    ),
    "closing": "I would welcome the chance to discuss how I can contribute to your data team.",
}

REVIEWER_JSON = {
    "part_a": [],
    "part_b": {
        "missed_keywords": [],
        "company_angles": [],
        "action_reframing": [],
        "tone_style": [],
    },
    "research_notes": "offline golden regression; no company facts invented",
    "warnings": [],
}

DEFAULT_GAP = [
    {
        "requirement": "SQL",
        "status": "matched",
        "evidence": "Built REST APIs in Django and PostgreSQL",
        "evidence_ids": ["exp-001", "exp-002"],
        "suggestion": None,
    },
    {
        "requirement": "Snowflake",
        "status": "unmatched",
        "evidence": None,
        "evidence_ids": [],
        "suggestion": "Consider earning a Snowflake certification to close this gap",
    },
]


class GoldenFakeLLM:
    """Deterministic offline LLM router for the golden fixtures."""

    def __init__(
        self,
        *,
        title: str,
        company: str,
        required: list[str],
        preferred: list[str] | None = None,
        gap_report: list[dict] | None = None,
    ) -> None:
        self._title = title
        self._company = company
        self._required = required
        self._preferred = preferred or []
        self._gap_report = gap_report or DEFAULT_GAP

    def _parsed_jd(self) -> str:
        return json.dumps(
            {
                "title": self._title,
                "company": self._company,
                "required_skills": [
                    {"name": name, "level": "senior", "required": True}
                    for name in self._required
                ],
                "preferred_skills": [
                    {"name": name, "level": None, "required": False}
                    for name in self._preferred
                ],
                "years_experience": 3,
                "education_requirements": ["Bachelor's degree or equivalent"],
                "industry_keywords": ["software", "data"],
                "soft_skills": ["collaboration"],
                "language": "en",
                "contact_name": None,
            }
        )

    def complete(self, system: str, user: str) -> str:
        s = system.lower()
        if "extract all named entities" in s:
            return "[]"
        if "job description parser" in s:
            return self._parsed_jd()
        if "cv relevance scorer" in s:
            ids = re.findall(r"ID:\s*([^\s|]+)", user)
            return json.dumps(
                {
                    exp_id: round(max(0.4, 0.95 - index * 0.05), 2)
                    for index, exp_id in enumerate(ids)
                }
            )
        if "cv editor" in s:
            return "[]"
        if "ats keyword optimization expert" in s:
            match = re.search(r"Bullet:\s*(.*)", user)
            return match.group(1).strip() if match else ""
        if "professional cv summary writer" in s:
            return SUMMARY_TEXT
        if "cv bullet point enhancement expert" in s:
            return "[]"
        if "structured json, not free prose" in s:
            return json.dumps(COVER_LETTER_JSON)
        if "expert hiring-manager proxy" in s:
            return json.dumps(REVIEWER_JSON)
        if "cv layout optimizer" in s:
            return json.dumps({"action": "done", "reason": "fits within page limit"})
        if "career gap analyst" in s:
            return json.dumps(self._gap_report)
        raise RuntimeError(f"Unexpected offline golden LLM prompt: {system[:80]!r}")


class OfflineEntityLLM:
    """No-network LLM stub for deterministic grounding verification."""

    def complete(self, system: str, user: str) -> str:
        raise RuntimeError("offline: regex-only grounding")


@pytest.fixture(autouse=True)
def _block_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def _blocked(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("offline golden regression attempted network access")

    monkeypatch.setattr(socket.socket, "connect", _blocked)
    monkeypatch.setattr(socket, "create_connection", _blocked)


def _write_config(tmp_path: Path, max_pages: int) -> Path:
    config = tmp_path / "config.yaml"
    config.write_text(
        f"max_pages: {max_pages}\n"
        "min_font_size_pt: 8.5\n"
        "allow_rephrasing: false\n"
        "consolidated_drafting: false\n",
        encoding="utf-8",
    )
    return config


def _run_generate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    case: str,
    max_pages: int = 1,
    fake_llm: GoldenFakeLLM | None = None,
    llm_failure: bool = False,
    extra_args: list[str] | None = None,
) -> dict[str, Any]:
    runs_dir = tmp_path / "runs"
    pkg_dir = tmp_path / "typst_packages"
    cache_dir = tmp_path / "typst_cache"
    pkg_dir.mkdir()
    cache_dir.mkdir()
    monkeypatch.setenv("ACTE_RUNS_DIR", str(runs_dir))
    monkeypatch.setenv("ACTE_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("TYPST_PACKAGE_PATH", str(pkg_dir))
    monkeypatch.setenv("TYPST_PACKAGE_CACHE_PATH", str(cache_dir))

    if llm_failure:
        def _boom(self, system: str, user: str) -> str:
            raise RuntimeError("offline: no live provider")

        monkeypatch.setattr(LiteLLMClient, "complete", _boom)
    else:
        assert fake_llm is not None
        monkeypatch.setattr(LiteLLMClient, "complete", fake_llm.complete)

    config = _write_config(tmp_path, max_pages)
    output = tmp_path / "resume.pdf"
    args = [
        "generate",
        "--master",
        str(FIXTURES / f"{case}_master.yaml"),
        "--config",
        str(config),
        "--jd",
        str(FIXTURES / f"{case}_jd.txt"),
        "--output",
        str(output),
        *(extra_args or []),
    ]
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, f"{case} generate failed:\n{result.output}"
    assert output.exists() and output.stat().st_size > 0

    run_dirs = [d for d in runs_dir.iterdir() if d.is_dir()]
    assert len(run_dirs) == 1, f"expected one atomic run dir, got {run_dirs}"
    run_dir = run_dirs[0]
    manifest = json.loads(
        (run_dir / "generation_manifest.json").read_text(encoding="utf-8")
    )
    verification = json.loads((run_dir / "verification.json").read_text(encoding="utf-8"))
    return {
        "output": output,
        "run_dir": run_dir,
        "manifest": manifest,
        "verification": verification,
        "files": {p.name for p in run_dir.iterdir()},
    }


def _assert_case_contract(
    result: dict[str, Any],
    *,
    case: str,
    max_pages: int,
    required_text: list[str],
    contact_status: str,
) -> None:
    output = result["output"]
    manifest = result["manifest"]
    verification = result["verification"]
    files = result["files"]

    # PDF readability + page limit + required extracted text.
    pdf_bytes = output.read_bytes()
    assert pdf_bytes.startswith(b"%PDF")
    reader = PdfReader(output)
    assert 1 <= len(reader.pages) <= max_pages
    checks_by_name = {c["name"]: c for c in verification["checks"]}
    assert checks_by_name["page_count"]["status"] == "passed"
    assert checks_by_name["contact"]["status"] == contact_status
    assert checks_by_name["text_integrity"]["status"] == "passed"
    text = extract_text(pdf_bytes)[0]
    assert text.strip()
    for expected in required_text:
        assert expected in text, f"{case}: missing {expected!r} in PDF text"

    # Style and grounding gates.
    assert all(c["status"] != "failed" for c in verification["style_checks"])
    assert not [
        c for c in verification["style_checks"] if c["status"] == "failed"
    ]
    assert manifest.get("grounding_failures", []) == []
    # GroundingGuard over persisted resolved content (regex-only offline).
    master = load_master(FIXTURES / f"{case}_master.yaml")
    resolved = ResolvedContent.model_validate_json(
        (result["run_dir"] / "resolved_content.json").read_text(encoding="utf-8")
    )
    assert GroundingGuard(llm=OfflineEntityLLM()).verify_collecting(resolved, master) == []

    # Manifest + package consistency.
    assert manifest["status"] == "complete"
    assert manifest["schema_version"] == "1.0"
    assert manifest["jd_sha256"]
    assert manifest["profile_sha256"]
    assert files >= CORE_OUTPUTS
    output_paths = {record["path"] for record in manifest["outputs"]}
    assert output_paths >= CORE_OUTPUTS
    for record in manifest["outputs"]:
        target = result["run_dir"] / record["path"]
        assert target.exists()
        assert target.stat().st_size == record["bytes"]
    # Never persist a profile snapshot, credentials, or external package cache.
    assert "master.json" not in files
    assert "generation_manifest.json" in files


class TestGoldenPdfRegression:
    def test_basic_case(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        result = _run_generate(
            tmp_path,
            monkeypatch,
            case="basic",
            max_pages=1,
            fake_llm=GoldenFakeLLM(
                title="Backend Engineer",
                company="ExampleCo",
                required=["Python", "FastAPI"],
                preferred=["PostgreSQL"],
            ),
            extra_args=["--quiet"],
        )
        _assert_case_contract(
            result,
            case="basic",
            max_pages=1,
            required_text=[
                "Alex Example",
                "Backend Engineer",
                "ExampleCo",
                "Built Python services for customer onboarding",
                "Python",
            ],
            contact_status="passed",
        )
        assert "cover_letter.pdf" not in result["files"]
        assert "cover_letter.md" not in result["files"]
        assert result["manifest"]["requested"]["cover_letter"] is False
        if os.environ.get("UPDATE_GOLDEN"):
            GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(result["output"], GOLDEN_DIR / "basic_resume.pdf")
            (GOLDEN_DIR / "basic_resume.txt").write_text(
                extract_text(result["output"].read_bytes())[0], encoding="utf-8"
            )
            (GOLDEN_DIR / "basic_manifest.json").write_text(
                json.dumps(result["manifest"], indent=2, sort_keys=True), encoding="utf-8"
            )

    def test_dense_case_honors_page_limit(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        result = _run_generate(
            tmp_path,
            monkeypatch,
            case="dense",
            max_pages=2,
            fake_llm=GoldenFakeLLM(
                title="Platform Engineer",
                company="ExampleCo",
                required=["Python", "Docker", "PostgreSQL"],
            ),
            extra_args=["--quiet"],
        )
        _assert_case_contract(
            result,
            case="dense",
            max_pages=2,
            required_text=["Dana Dense", "Platform Engineer", "Python", "Delivered platform milestone"],
            contact_status="passed",
        )
        assert PdfReader(result["output"]).pages[0] is not None
        assert "cover_letter.pdf" not in result["files"]

    def test_no_ai_fallback_case_records_degradation(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        result = _run_generate(
            tmp_path,
            monkeypatch,
            case="no_ai",
            max_pages=1,
            llm_failure=True,
            extra_args=["--quiet"],
        )
        _assert_case_contract(
            result,
            case="no_ai",
            max_pages=1,
            required_text=["Nora NoAI", "Data Analyst", "Built SQL reports"],
            contact_status="passed",
        )
        assert any("Degraded run" in w for w in result["manifest"]["warnings"])
        assert result["manifest"]["degradation"]
        assert "cover_letter.pdf" not in result["files"]

    def test_mocked_ai_tailored_case_with_cover_letter_and_gap_report(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        result = _run_generate(
            tmp_path,
            monkeypatch,
            case="ai_tailored",
            max_pages=2,
            fake_llm=GoldenFakeLLM(
                title="Data Engineer",
                company="Medica",
                required=["SQL", "Python", "ETL"],
                preferred=["Snowflake"],
                gap_report=DEFAULT_GAP,
            ),
            extra_args=["--generate-summary", "--cover-letter", "--gap-report", "--quiet"],
        )
        _assert_case_contract(
            result,
            case="ai_tailored",
            max_pages=2,
            required_text=[
                "Jordan Lee",
                "Skills",
                "Work Experience",
                "Acme Corp",
                "Python",
                "SQL",
            ],
            contact_status="passed",
        )
        assert "cover_letter.pdf" in result["files"]
        assert "cover_letter.md" in result["files"]
        assert (result["output"].parent / "cover_letter.pdf").exists()
        assert "gap_report.md" in result["files"]
        assert result["manifest"]["requested"]["cover_letter"] is True
        assert result["manifest"]["requested"]["gap_report"] is True
        cover_bytes = (result["run_dir"] / "cover_letter.pdf").read_bytes()
        assert cover_bytes.startswith(b"%PDF")
        cover_pages = PdfReader(result["run_dir"] / "cover_letter.pdf").pages
        assert len(cover_pages) == 1
        cover_text = extract_text(cover_bytes)[0]
        assert "Dear" in cover_text
        assert "Data Engineer" in cover_text
        gap_text = (result["run_dir"] / "gap_report.md").read_text(encoding="utf-8")
        assert "Gap Report" in gap_text
        assert "evidence_ids" in gap_text
        assert "Snowflake" in gap_text

    def test_missing_evidence_case_surfaces_honest_gaps(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        result = _run_generate(
            tmp_path,
            monkeypatch,
            case="missing_evidence",
            max_pages=1,
            fake_llm=GoldenFakeLLM(
                title="Platform Engineer",
                company="ExampleCo",
                required=["Rust", "Kubernetes", "Terraform"],
            ),
            extra_args=["--quiet"],
        )
        _assert_case_contract(
            result,
            case="missing_evidence",
            max_pages=1,
            required_text=["Morgan Missing", "Support Analyst", "HelpDesk Co"],
            contact_status="skipped",
        )
        # Unsupported keywords stay gaps, never invented into the CV.
        verification = result["verification"]
        checks = {c["name"]: c for c in verification["checks"]}
        assert checks["keyword_coverage"]["status"] == "failed"
        matches = verification["keyword_matches"]
        assert {m["keyword"] for m in matches} == {"Rust", "Kubernetes", "Terraform"}
        assert all(m["status"] == "missing(gap)" for m in matches)
        text = extract_text(result["output"].read_bytes())[0]
        assert "Rust" not in text
        assert "Kubernetes" not in text
        assert "Terraform" not in text
        assert "cover_letter.pdf" not in result["files"]

    def test_golden_output_retained_for_manual_review(self) -> None:
        golden = GOLDEN_DIR / "basic_resume.pdf"
        assert golden.exists(), "golden basic PDF must be retained for manual visual review"
        reader = PdfReader(golden)
        assert len(reader.pages) == 1
        text = extract_text(golden.read_bytes())[0]
        assert "Alex Example" in text
        assert "Backend Engineer" in text
