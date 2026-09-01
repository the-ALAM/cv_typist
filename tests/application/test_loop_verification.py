"""Tests for HeuristicLoop/AgenticLoop integration with the VerifierPort.

Uses a mock verifier so no pdftotext/pypdf parsing of real PDF bytes is needed.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.application.agentic_loop import AgenticLoop
from src.application.loop import HeuristicLoop
from src.application.ports import VerifierPort
from src.domain.models import EducationItem, ExperienceItem, ProjectItem, ResolvedContent
from src.domain.verification import CheckStatus, VerificationCheck, VerificationResult

PASSING_RESULT = VerificationResult(
    checks=[VerificationCheck(name="page_count", status=CheckStatus.PASSED)],
    keyword_matches=[],
    extracted_text="",
    degraded=False,
)


@pytest.fixture
def mock_verifier() -> VerifierPort:
    verifier = MagicMock(spec=VerifierPort)
    verifier.verify_pdf_output.return_value = PASSING_RESULT
    return verifier


@pytest.fixture
def rich_content() -> ResolvedContent:
    exp = ExperienceItem(
        id="exp-1",
        role="Senior Engineer",
        company="Acme",
        date="2023-01 – 2024-01",
        bullets=["Built APIs in Python"],
        keywords=["Python", "FastAPI"],
        priority=0.9,
    )
    return ResolvedContent(
        experiences=[exp],
        skills={"Languages": ["Python", "Go"]},
        projects=[ProjectItem(name="P", date="2024", bullets=["x"], tech_used="PostgreSQL")],
        education=[EducationItem(institution="MIT", location="MA", degree="BS", date="2020")],
        section_order=["skills", "experience"],
    )


class TestHeuristicLoopVerification:
    def test_calls_verifier_with_pdf_and_expected_pages(
        self,
        mock_renderer,
        mock_verifier,
        rich_content,
        tmp_work_dir,
    ) -> None:
        loop = HeuristicLoop(renderer=mock_renderer, verifier=mock_verifier)
        artifact = loop.run(
            rich_content,
            __import__("src.domain.models", fromlist=["TailoredConfig"]).TailoredConfig(
                max_pages=1
            ),
            tmp_work_dir,
            jd_keywords=["Python"],
        )
        assert artifact.verification is not None
        args = mock_verifier.verify_pdf_output.call_args
        assert args.kwargs["expected_pages"] == 1
        assert args.kwargs["jd_keywords"] == ["Python"]

    def test_calls_verifier_with_content_context(
        self,
        mock_renderer,
        mock_verifier,
        rich_content,
        tmp_work_dir,
    ) -> None:
        from src.domain.models import TailoredConfig

        loop = HeuristicLoop(renderer=mock_renderer, verifier=mock_verifier)
        loop.run(rich_content, TailoredConfig(max_pages=1), tmp_work_dir)
        args = mock_verifier.verify_pdf_output.call_args
        assert args.kwargs["contact"] is rich_content.personal
        assert args.kwargs["section_order"] == ["skills", "experience"]
        # candidate skills flatten experience keywords + skills + project tech
        candidates = set(args.kwargs["candidate_skills"])
        assert {"Python", "FastAPI", "Go", "PostgreSQL"} <= candidates

    def test_fallback_keywords_derived_from_content(
        self,
        mock_renderer,
        mock_verifier,
        rich_content,
        tmp_work_dir,
    ) -> None:
        from src.domain.models import TailoredConfig

        loop = HeuristicLoop(renderer=mock_renderer, verifier=mock_verifier)
        loop.run(rich_content, TailoredConfig(max_pages=1), tmp_work_dir, jd_keywords=None)
        args = mock_verifier.verify_pdf_output.call_args
        assert args.kwargs["jd_keywords"] is not None
        names = [k[0] if isinstance(k, tuple) else k for k in args.kwargs["jd_keywords"]]
        assert "Python" in names and "Go" in names

    def test_attaches_verification_and_warnings(
        self,
        mock_renderer,
        mock_verifier,
        rich_content,
        tmp_work_dir,
    ) -> None:
        from src.domain.models import TailoredConfig

        result = PASSING_RESULT.model_copy(update={"warnings": ["pdftotext degraded"]})
        mock_verifier.verify_pdf_output.return_value = result
        loop = HeuristicLoop(renderer=mock_renderer, verifier=mock_verifier)
        artifact = loop.run(rich_content, TailoredConfig(max_pages=1), tmp_work_dir)
        assert artifact.verification is result
        assert "pdftotext degraded" in artifact.warnings

    def test_no_verifier_skips_verification(
        self,
        mock_renderer,
        rich_content,
        tmp_work_dir,
    ) -> None:
        from src.domain.models import TailoredConfig

        loop = HeuristicLoop(renderer=mock_renderer, verifier=None)
        artifact = loop.run(rich_content, TailoredConfig(max_pages=1), tmp_work_dir)
        assert artifact.verification is None

    def test_multiple_pages_still_verifies_final_pdf(
        self,
        mock_renderer,
        mock_verifier,
        rich_content,
        tmp_work_dir,
    ) -> None:
        from src.domain.models import TailoredConfig

        # always 2 pages → loop prunes down to 1 experience, still over → oversized
        mock_renderer.render.return_value = (b"%PDF", 2)
        loop = HeuristicLoop(renderer=mock_renderer, verifier=mock_verifier)
        artifact = loop.run(rich_content, TailoredConfig(max_pages=1), tmp_work_dir)
        assert artifact.verification is not None
        assert mock_verifier.verify_pdf_output.call_count >= 1


class TestAgenticLoopVerification:
    def test_calls_verifier_on_fit(
        self,
        mock_renderer,
        mock_verifier,
        mock_advisor,
        mock_llm,
        rich_content,
        tmp_work_dir,
    ) -> None:
        mock_renderer.render.return_value = (b"%PDF", 1)
        loop = AgenticLoop(
            renderer=mock_renderer,
            advisor=mock_advisor,
            llm=mock_llm,
            verifier=mock_verifier,
        )
        artifact = loop.run(
            rich_content,
            __import__("src.domain.models", fromlist=["TailoredConfig"]).TailoredConfig(
                max_pages=1, agentic_loop=True
            ),
            tmp_work_dir,
            jd_keywords=["Python"],
        )
        assert artifact.verification is not None
        mock_verifier.verify_pdf_output.assert_called_once()

    def test_verifier_none_no_verification(
        self,
        mock_renderer,
        mock_advisor,
        mock_llm,
        rich_content,
        tmp_work_dir,
    ) -> None:
        from src.domain.models import TailoredConfig

        mock_renderer.render.return_value = (b"%PDF", 1)
        loop = AgenticLoop(
            renderer=mock_renderer, advisor=mock_advisor, llm=mock_llm, verifier=None
        )
        artifact = loop.run(
            rich_content, TailoredConfig(max_pages=1, agentic_loop=True), tmp_work_dir
        )
        assert artifact.verification is None


class TestVerifierPortProtocol:
    def test_pdf_verifier_satisfies_port(self) -> None:
        from src.infra.verifier import PdfVerifier

        assert isinstance(PdfVerifier(), VerifierPort)
