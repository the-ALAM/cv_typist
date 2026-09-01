"""CVT-23 — JD ingestion service tests (pure, offline)."""

from __future__ import annotations

from src.application.jd_ingestion import (
    MAX_JD_CHARS,
    JDIngestionResult,
    classify_document,
    format_upload_feedback,
    sanitize_and_validate_jd,
    summarize_jd_progress,
)


class TestSanitizeAndValidate:
    def test_clean_text_passes(self) -> None:
        result = sanitize_and_validate_jd("Senior Python engineer role")
        assert result.ok
        assert "Python" in result.text
        assert result.chars > 0

    def test_control_characters_stripped(self) -> None:
        result = sanitize_and_validate_jd("Role\x00 with\x1b injection[chars]")
        assert result.ok
        assert "\x00" not in result.text

    def test_empty_after_sanitization_rejected(self) -> None:
        result = sanitize_and_validate_jd("   \x00\x01   ")
        assert not result.ok
        assert "empty" in result.error.lower()

    def test_over_limit_rejected_via_accumulation(self) -> None:
        # Direct pastes are truncated to the limit by sanitize_jd_text, but
        # the accumulated multi-message path enforces the hard limit.
        result = sanitize_and_validate_jd("a" * 1000, chars_used=MAX_JD_CHARS - 5)
        assert not result.ok
        assert "too long" in result.error.lower()

    def test_direct_paste_truncated_to_limit(self) -> None:
        # sanitize_jd_text caps at MAX_JD_CHARS; validation must accept that.
        result = sanitize_and_validate_jd("a" * (MAX_JD_CHARS * 2))
        assert result.ok
        assert result.chars == MAX_JD_CHARS

    def test_chars_used_precheck_for_multi_message(self) -> None:
        # Accumulated 199,995 chars; a new 10-char part overflows the limit.
        result = sanitize_and_validate_jd("0123456789", chars_used=MAX_JD_CHARS - 5)
        assert not result.ok
        assert "too long" in result.error.lower()

    def test_chars_used_under_limit_ok(self) -> None:
        result = sanitize_and_validate_jd("short", chars_used=10)
        assert result.ok


class TestClassifyDocument:
    def test_txt_accepted(self) -> None:
        assert classify_document("jd.txt", 100).ok

    def test_md_accepted(self) -> None:
        assert classify_document("posting.md", 100).ok

    def test_markdown_extension_accepted(self) -> None:
        assert classify_document("posting.markdown", 100).ok

    def test_pdf_rejected_with_supported_formats_message(self) -> None:
        result = classify_document("resume.pdf", 1000)
        assert not result.ok
        assert ".txt" in result.error and ".md" in result.error
        assert "PDF" in result.error or "pdf" in result.error

    def test_docx_rejected(self) -> None:
        assert not classify_document("jd.docx", 100).ok

    def test_oversized_text_file_rejected(self) -> None:
        result = classify_document("big.txt", 2_000_000)
        assert not result.ok
        assert "too large" in result.error.lower()

    def test_no_filename_rejected(self) -> None:
        assert not classify_document(None, 10).ok


class TestFeedbackFormatting:
    def test_upload_feedback_includes_filename_size_chars(self) -> None:
        result = JDIngestionResult(filename="jd.txt", bytes_size=1234, text="x")
        feedback = format_upload_feedback(result, "hello world")
        assert "jd.txt" in feedback
        assert "1,234" in feedback
        assert "11" in feedback  # character count

    def test_progress_summary_counts(self) -> None:
        s = summarize_jd_progress(accumulated_chars=500, messages=2)
        assert "2" in s and "500" in s
        assert "/jd_done" in s
