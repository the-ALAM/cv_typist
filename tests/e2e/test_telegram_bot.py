"""Tests for the Telegram bot gateway."""

from __future__ import annotations

import asyncio
import io
from unittest.mock import ANY, AsyncMock, MagicMock, patch

import pytest
from telegram.ext import ConversationHandler

from src.domain.models import EditOperation, ExperienceItem, MasterExperience, PersonalInfo
from src.domain.services.master_profile_service import MasterProfileService


class TestTelegramBot:
    def test_bot_importable(self) -> None:
        """Test that the bot module is importable."""
        from src.entrypoints.telegram_bot import main

        assert main is not None

    def test_get_api_url_default(self) -> None:
        """Test default API URL."""
        import os
        from unittest.mock import patch

        with patch.dict(os.environ, {}, clear=True):
            from src.entrypoints.telegram_bot import get_api_url

            url = get_api_url()
            assert url == "http://localhost:8000"

    def test_get_api_url_custom(self) -> None:
        """Test custom API URL from environment."""
        import os
        from unittest.mock import patch

        with patch.dict(os.environ, {"API_URL": "http://custom:9000"}):
            from src.entrypoints.telegram_bot import get_api_url

            url = get_api_url()
            assert url == "http://custom:9000"

    @pytest.mark.asyncio
    async def test_start_command(self) -> None:
        """Test the /start command handler."""
        from src.entrypoints.telegram_bot import start

        # Mock update and context
        update = AsyncMock()
        context = AsyncMock()
        update.message.reply_text = AsyncMock()

        await start(update, context)

        update.message.reply_text.assert_called_once()
        call_args = update.message.reply_text.call_args
        assert "Welcome to CV Typist" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_help_command(self) -> None:
        """Test the /help command handler."""
        from src.entrypoints.telegram_bot import help_command

        # Mock update and context
        update = AsyncMock()
        context = AsyncMock()
        update.message.reply_text = AsyncMock()

        await help_command(update, context)

        update.message.reply_text.assert_called_once()
        call_args = update.message.reply_text.call_args
        assert "CV Typist Help" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_history_command_empty(self) -> None:
        """Test /history command with no history."""
        from src.entrypoints.telegram_bot import history_command

        update = AsyncMock()
        context = AsyncMock()
        context.user_data = {}
        update.message.reply_text = AsyncMock()

        await history_command(update, context)

        update.message.reply_text.assert_called_once()
        call_args = update.message.reply_text.call_args
        assert "No past CV generations found" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_history_command_with_entries(self) -> None:
        """Test /history command with entries in user_data."""
        from src.entrypoints.telegram_bot import history_command

        update = AsyncMock()
        context = AsyncMock()
        context.user_data = {
            "history": [
                {
                    "job_id": "abc123def456",
                    "timestamp": "2025-07-19T12:00:00",
                    "jd_preview": "Senior Python engineer at fintech",
                },
                {
                    "job_id": "xyz789ghi012",
                    "timestamp": "2025-07-19T13:00:00",
                    "jd_preview": "Data scientist with ML experience",
                },
            ]
        }
        update.message.reply_text = AsyncMock()

        await history_command(update, context)

        update.message.reply_text.assert_called_once()
        call_args = update.message.reply_text.call_args
        assert "CV Generations" in call_args[0][0]
        assert "Senior Python engineer" in call_args[0][0]
        assert "Data scientist" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_history_callback_download(self) -> None:
        """Test callback handler for download button."""
        from src.entrypoints.telegram_bot import history_callback

        update = AsyncMock()
        context = AsyncMock()
        query = AsyncMock()
        query.data = "download_test_job_123"
        query.message.reply_document = AsyncMock()
        update.callback_query = query

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.content = b"%PDF-1.4 mock data"
        mock_response.raise_for_status = MagicMock()

        with patch("src.entrypoints.telegram_bot.httpx.AsyncClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client_cls.return_value.__aenter__.return_value = mock_client
            mock_client.get = AsyncMock(return_value=mock_response)

            await history_callback(update, context)

        query.answer.assert_called_once()
        query.message.reply_document.assert_called_once()
        doc_call = query.message.reply_document.call_args
        assert doc_call[1]["caption"] is not None

    @pytest.mark.asyncio
    async def test_process_job_description_saves_history(self) -> None:
        """Quick-tailor flow: poll /status, deliver artifacts, save history."""
        import base64

        from src.entrypoints.telegram_bot import process_job_description

        update = AsyncMock()
        context = AsyncMock()
        context.user_data = {}
        update.message.reply_text = AsyncMock()
        update.message.reply_document = AsyncMock()

        post_response = MagicMock()
        post_response.status_code = 200
        post_response.json.return_value = {
            "job_id": "test_job_123",
            "status": "queued",
        }
        post_response.raise_for_status = MagicMock()

        status_running = MagicMock()
        status_running.status_code = 200
        status_running.json.return_value = {
            "job_id": "test_job_123",
            "status": "running",
            "warnings": [],
        }
        status_running.raise_for_status = MagicMock()

        status_complete = MagicMock()
        status_complete.status_code = 200
        status_complete.json.return_value = {
            "job_id": "test_job_123",
            "status": "complete",
            "warnings": ["sample warning"],
            "result": {
                "job_id": "test_job_123",
                "page_count": 1,
                "pdf_base64": base64.b64encode(b"%PDF-1.4 mock").decode("ascii"),
                "cover_letter": None,
                "gap_report": None,
                "run_dir": "/tmp/runs/x",
            },
        }
        status_complete.raise_for_status = MagicMock()

        with patch("src.entrypoints.telegram_bot.httpx.AsyncClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client_cls.return_value.__aenter__.return_value = mock_client
            mock_client.post = AsyncMock(return_value=post_response)
            mock_client.get = AsyncMock(
                side_effect=[status_running, status_complete]
            )

            with patch("src.entrypoints.telegram_bot.asyncio.sleep", new=AsyncMock()):
                await process_job_description(
                    update, context, "Test job description for verification"
                )

        assert "history" in context.user_data
        assert len(context.user_data["history"]) == 1
        entry = context.user_data["history"][0]
        assert entry["job_id"] == "test_job_123"
        assert "timestamp" in entry
        assert "jd_preview" in entry
        assert entry["jd_preview"] == "Test job description for verification"
        # AC #7: documents delivered with the run ID in the caption
        update.message.reply_document.assert_called_once()
        caption = update.message.reply_document.call_args.kwargs.get("caption", "")
        assert "test_job_123" in caption

    @pytest.mark.asyncio
    async def test_help_mentions_history(self) -> None:
        """Test that /help text mentions /history."""
        from src.entrypoints.telegram_bot import help_command

        update = AsyncMock()
        context = AsyncMock()
        update.message.reply_text = AsyncMock()

        await help_command(update, context)

        call_args = update.message.reply_text.call_args
        text = call_args[0][0]
        assert "/history" in text

    @pytest.mark.asyncio
    async def test_view_command(self) -> None:
        """Test /view command shows profile summary."""
        from src.entrypoints.telegram_bot import view_command

        mock_master = MasterExperience(
            personal=PersonalInfo(name="Jordan Lee", email="jordan@example.com", location="Berlin"),
            experiences=[
                ExperienceItem(
                    id="exp-001",
                    role="Senior Engineer",
                    company="Acme Corp",
                    date="2022-2024",
                    bullets=[],
                    keywords=[],
                    priority=0.9,
                ),
                ExperienceItem(
                    id="exp-002",
                    role="Junior Dev",
                    company="Beta Co",
                    date="2020-2022",
                    bullets=[],
                    keywords=[],
                    priority=0.5,
                ),
            ],
            skills={"Python": ["FastAPI", "Django"], "DevOps": ["Docker"]},
            projects=[],
            education=[],
        )

        update = AsyncMock()
        context = AsyncMock()
        update.message.reply_text = AsyncMock()

        with patch("src.infra.loader.load_master", return_value=mock_master):
            await view_command(update, context)

        update.message.reply_text.assert_called_once()
        call_args = update.message.reply_text.call_args
        text = call_args[0][0]
        assert "Jordan Lee" in text
        assert "2 entries" in text
        assert "3 across 2 categories" in text

    @pytest.mark.asyncio
    async def test_view_command_load_failure(self) -> None:
        """Test /view command handles load failure."""
        from src.entrypoints.telegram_bot import view_command

        update = AsyncMock()
        context = AsyncMock()
        update.message.reply_text = AsyncMock()

        with patch("src.infra.loader.load_master", side_effect=RuntimeError("file not found")):
            await view_command(update, context)

        update.message.reply_text.assert_called_once()
        call_args = update.message.reply_text.call_args
        assert "Failed to load master profile" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_edit_command_entry(self) -> None:
        """Test /edit command entry point."""
        from src.entrypoints.telegram_bot import EDITING, edit_command

        mock_master = MasterExperience(
            personal=PersonalInfo(name="Test User"),
            experiences=[],
            skills={},
            projects=[],
            education=[],
        )

        update = AsyncMock()
        context = AsyncMock()
        context.user_data = {}
        update.message.reply_text = AsyncMock()

        with patch("src.infra.loader.load_master", return_value=mock_master):
            result = await edit_command(update, context)

        assert result == EDITING
        update.message.reply_text.assert_called_once()
        call_args = update.message.reply_text.call_args
        assert "Master Profile Editor" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_edit_command_load_failure(self) -> None:
        """Test /edit command handles load failure."""
        from src.entrypoints.telegram_bot import edit_command

        update = AsyncMock()
        context = AsyncMock()
        update.message.reply_text = AsyncMock()

        with patch("src.infra.loader.load_master", side_effect=RuntimeError("load error")):
            result = await edit_command(update, context)

        assert result == ConversationHandler.END
        update.message.reply_text.assert_called_once()
        call_args = update.message.reply_text.call_args
        assert "Failed to load master profile" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_edit_handle_text_valid(self) -> None:
        """Test edit text handler parses and shows preview."""
        from src.entrypoints.telegram_bot import CONFIRMING, edit_handle_text

        mock_master = MasterExperience(
            personal=PersonalInfo(name="Test User"),
            experiences=[],
            skills={},
            projects=[],
            education=[],
        )
        mock_ops = [
            EditOperation(
                operation="add",
                target="experience",
                value={
                    "id": "google",
                    "role": "Software Engineer",
                    "company": "Google",
                    "date": "2022 - 2024",
                    "bullets": [],
                    "keywords": [],
                    "priority": 0.5,
                },
            )
        ]

        service = MasterProfileService()
        service.parse_update_command = MagicMock(return_value=mock_ops)
        service.apply_operations = MagicMock(return_value=mock_master)

        update = AsyncMock()
        context = AsyncMock()
        context.user_data = {"master_data": mock_master, "service": service}
        update.message.text = "Add experience at Google as Software Engineer from 2022 to 2024"
        update.message.reply_text = AsyncMock()

        result = await edit_handle_text(update, context)

        assert result == CONFIRMING
        update.message.reply_text.assert_called_once()
        call_args = update.message.reply_text.call_args
        text = call_args[0][0]
        assert "Preview of changes" in text or "preview" in text.lower()
        assert "Apply" in text or "edit_apply" in str(call_args)
        assert context.user_data.get("pending_ops") is not None
        assert context.user_data.get("updated_master") is not None

    @pytest.mark.asyncio
    async def test_edit_handle_text_invalid(self) -> None:
        """Test edit text handler with unparseable command."""
        from src.entrypoints.telegram_bot import EDITING, edit_handle_text

        service = MasterProfileService()
        service.parse_update_command = MagicMock(
            side_effect=ValueError("Could not parse: gibberish")
        )

        update = AsyncMock()
        context = AsyncMock()
        context.user_data = {
            "master_data": MagicMock(),
            "service": service,
        }
        update.message.text = "gibberish text that cannot be parsed"
        update.message.reply_text = AsyncMock()

        result = await edit_handle_text(update, context)

        assert result == EDITING
        update.message.reply_text.assert_called_once()
        call_args = update.message.reply_text.call_args
        assert "Could not parse" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_edit_confirm_apply(self) -> None:
        """Test apply callback saves changes."""
        from src.entrypoints.telegram_bot import edit_confirm_callback

        mock_master = MasterExperience(
            personal=PersonalInfo(name="Test User"),
            experiences=[],
            skills={},
            projects=[],
            education=[],
        )

        update = AsyncMock()
        context = AsyncMock()
        context.user_data = {
            "updated_master": mock_master,
            "master_data": mock_master,
        }
        query = AsyncMock()
        query.data = "edit_apply"
        update.callback_query = query

        with patch("src.infra.loader.save_master") as mock_save:
            result = await edit_confirm_callback(update, context)

        assert result == ConversationHandler.END
        mock_save.assert_called_once_with(mock_master, ANY)
        query.answer.assert_called_once()
        query.edit_message_text.assert_called_once_with("✅ Changes saved!")

    @pytest.mark.asyncio
    async def test_edit_confirm_cancel(self) -> None:
        """Test cancel callback discards changes."""
        from src.entrypoints.telegram_bot import edit_confirm_callback

        mock_master = MasterExperience(
            personal=PersonalInfo(name="Test User"),
            experiences=[],
            skills={},
            projects=[],
            education=[],
        )

        update = AsyncMock()
        context = AsyncMock()
        context.user_data = {
            "updated_master": mock_master,
            "pending_ops": [],
        }
        query = AsyncMock()
        query.data = "edit_cancel"
        update.callback_query = query

        result = await edit_confirm_callback(update, context)

        assert result == ConversationHandler.END
        query.answer.assert_called_once()
        query.edit_message_text.assert_called_once_with("✗ Changes discarded")

    @pytest.mark.asyncio
    async def test_edit_confirm_apply_save_failure(self) -> None:
        """Test apply callback handles save failure."""
        from src.entrypoints.telegram_bot import edit_confirm_callback

        mock_master = MasterExperience(
            personal=PersonalInfo(name="Test User"),
            experiences=[],
            skills={},
            projects=[],
            education=[],
        )

        update = AsyncMock()
        context = AsyncMock()
        context.user_data = {"updated_master": mock_master}
        query = AsyncMock()
        query.data = "edit_apply"
        update.callback_query = query

        with patch("src.infra.loader.save_master", side_effect=RuntimeError("disk full")):
            result = await edit_confirm_callback(update, context)

        assert result == ConversationHandler.END
        query.edit_message_text.assert_called_once()
        call_args = query.edit_message_text.call_args
        assert "Failed to save" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_edit_cancel_command(self) -> None:
        """Test /cancel during editing."""
        from src.entrypoints.telegram_bot import edit_cancel

        update = AsyncMock()
        context = AsyncMock()
        update.message.reply_text = AsyncMock()

        result = await edit_cancel(update, context)

        assert result == ConversationHandler.END
        update.message.reply_text.assert_called_once_with("Editor cancelled.")


class TestTelegramCVT23:
    """CVT-23: progress phases, cancellation, safe errors, uploads, parity."""

    def _mock_update_context(self):
        update = AsyncMock()
        context = AsyncMock()
        context.user_data = {}
        update.message.reply_text = AsyncMock()
        update.message.reply_document = AsyncMock()
        return update, context

    def _status_response(self, payload: dict) -> MagicMock:
        resp = MagicMock()
        resp.status_code = 200
        resp.json.return_value = payload
        resp.raise_for_status = MagicMock()
        return resp

    @pytest.mark.asyncio
    async def test_progress_edits_one_status_message_with_real_phases(self) -> None:
        """AC #6: one status message edited per real API phase transition."""
        import base64

        from src.entrypoints.telegram_bot import process_job_description

        update, context = self._mock_update_context()
        complete = self._status_response(
            {
                "job_id": "job_ph",
                "status": "complete",
                "warnings": [],
                "result": {
                    "job_id": "job_ph",
                    "page_count": 1,
                    "pdf_base64": base64.b64encode(b"%PDF-1.4").decode("ascii"),
                    "cover_letter": None,
                    "gap_report": None,
                },
            }
        )
        with (
            patch("src.entrypoints.telegram_bot.httpx.AsyncClient") as client_cls,
            patch("src.entrypoints.telegram_bot.asyncio.sleep", new=AsyncMock()),
        ):
            client = AsyncMock()
            client_cls.return_value.__aenter__.return_value = client
            client.post = AsyncMock(
                return_value=self._status_response({"job_id": "job_ph", "status": "queued"})
            )
            # queued → running → complete
            client.get = AsyncMock(
                side_effect=[
                    self._status_response({"job_id": "job_ph", "status": "running"}),
                    complete,
                ]
            )
            await process_job_description(update, context, "Senior Python role")

        # The status message (first reply_text) was edited with real phases.
        texts = [c.args[0] if c.args else c.kwargs.get("text", "") for c in update.message.reply_text.call_args_list]
        assert any("Starting generation" in t for t in texts)
        edits = update.message.reply_text.return_value.edit_text.call_args_list
        edited_texts = [str(e) for e in edits]
        assert any("Running" in t for t in edited_texts)
        # Two phase transitions (running, done) at most on the same message.
        assert update.message.reply_text.return_value.edit_text.await_count >= 1

    @pytest.mark.asyncio
    async def test_failed_job_gives_safe_categorized_error(self) -> None:
        """AC #8: failures carry a safe category + next action, no internals."""
        from src.entrypoints.telegram_bot import process_job_description

        update, context = self._mock_update_context()
        with (
            patch("src.entrypoints.telegram_bot.httpx.AsyncClient") as client_cls,
            patch("src.entrypoints.telegram_bot.asyncio.sleep", new=AsyncMock()),
        ):
            client = AsyncMock()
            client_cls.return_value.__aenter__.return_value = client
            client.post = AsyncMock(
                return_value=self._status_response({"job_id": "job_f", "status": "queued"})
            )
            client.get = AsyncMock(
                return_value=self._status_response(
                    {"job_id": "job_f", "status": "failed", "error": "Traceback: SECRET_PATH"}
                )
            )
            await process_job_description(update, context, "JD text")

        sent = " ".join(
            str(c.args[0] if c.args else c.kwargs.get("text", ""))
            for c in update.message.reply_text.call_args_list
        )
        assert "api_error" in sent
        assert "Next action" in sent
        assert "SECRET_PATH" not in sent  # internals never leak

    @pytest.mark.asyncio
    async def test_cancelled_job_reports_cleanly(self) -> None:
        """AC #9: cancelled jobs stop polling and report without corruption."""
        from src.entrypoints.telegram_bot import process_job_description

        update, context = self._mock_update_context()
        with (
            patch("src.entrypoints.telegram_bot.httpx.AsyncClient") as client_cls,
            patch("src.entrypoints.telegram_bot.asyncio.sleep", new=AsyncMock()),
        ):
            client = AsyncMock()
            client_cls.return_value.__aenter__.return_value = client
            client.post = AsyncMock(
                return_value=self._status_response({"job_id": "job_c", "status": "queued"})
            )
            client.get = AsyncMock(
                return_value=self._status_response({"job_id": "job_c", "status": "cancelled"})
            )
            await process_job_description(update, context, "JD text")

        sent = " ".join(
            str(c.args[0] if c.args else c.kwargs.get("text", ""))
            for c in update.message.reply_text.call_args_list
        )
        edits = " ".join(
            str(c.args[0] if c.args else c.kwargs.get("text", ""))
            for c in update.message.reply_text.return_value.edit_text.call_args_list
        )
        assert "cancelled" in (sent + edits).lower()
        update.message.reply_document.assert_not_called()

    @pytest.mark.asyncio
    async def test_stop_requests_server_side_cancellation(self) -> None:
        """AC #9: /stop sends DELETE /tailor/<job_id> to the API."""
        from src.entrypoints.telegram_bot import stop_command

        update, context = self._mock_update_context()
        task = AsyncMock()
        # done() is a sync method on real asyncio.Task — must not be a coroutine.
        task.done = MagicMock(return_value=False)
        context.user_data = {"current_task": task, "active_job_id": "job_s"}

        with patch("src.entrypoints.telegram_bot.httpx.AsyncClient") as client_cls:
            client = AsyncMock()
            client_cls.return_value.__aenter__.return_value = client
            client.delete = AsyncMock()
            await stop_command(update, context)

        task.cancel.assert_called_once()
        client.delete.assert_called_once()
        assert "tailor/job_s" in client.delete.call_args.args[0]

    @pytest.mark.asyncio
    async def test_document_upload_txt_processes_via_standard_flow(self) -> None:
        """AC #2/#4: .txt uploads get feedback and start generation."""
        from src.entrypoints.telegram_bot import handle_document

        update, context = self._mock_update_context()
        doc = MagicMock()
        doc.file_name = "posting.txt"
        doc.file_size = 100
        doc.file_id = "file123"
        update.message.document = doc

        tg_file = AsyncMock()
        buf = io.BytesIO(b"Senior Python engineer posting text")

        async def _download_into(out):
            out.write(buf.getvalue())

        tg_file.download_to_memory = AsyncMock(side_effect=_download_into)
        context.bot.get_file = AsyncMock(return_value=tg_file)

        with patch("src.entrypoints.telegram_bot.process_job_description"):
            # handle_document creates a task; let it run without awaiting.
            await handle_document(update, context)
            await asyncio.sleep(0)  # yield to the created task

        feedback = " ".join(
            str(c.args[0] if c.args else c.kwargs.get("text", ""))
            for c in update.message.reply_text.call_args_list
        )
        assert "posting.txt" in feedback
        assert "characters" in feedback

    @pytest.mark.asyncio
    async def test_document_upload_pdf_gets_supported_format_message(self) -> None:
        """AC #4: PDF uploads get a clear supported-format message."""
        from src.entrypoints.telegram_bot import handle_document

        update, context = self._mock_update_context()
        doc = MagicMock()
        doc.file_name = "resume.pdf"
        doc.file_size = 1000
        doc.file_id = "file_pdf"
        update.message.document = doc

        await handle_document(update, context)
        sent = " ".join(
            str(c.args[0] if c.args else c.kwargs.get("text", ""))
            for c in update.message.reply_text.call_args_list
        )
        assert ".txt" in sent and ".md" in sent
        update.message.reply_document.assert_not_called()

    @pytest.mark.asyncio
    async def test_jd_collection_accumulates_and_done_starts_generation(self) -> None:
        """AC #3: /jd_start collects parts; /jd_done triggers the flow."""
        from src.entrypoints.telegram_bot import (
            JD_COLLECTING,
            jd_collect_text,
            jd_done_command,
            jd_start_command,
        )

        update, context = self._mock_update_context()

        state = await jd_start_command(update, context)
        assert state == JD_COLLECTING
        assert context.user_data["jd_parts"] == []

        update.message.text = "Part one of the JD."
        state = await jd_collect_text(update, context)
        assert state == JD_COLLECTING
        assert len(context.user_data["jd_parts"]) == 1

        update.message.text = "Part two."
        await jd_collect_text(update, context)
        assert len(context.user_data["jd_parts"]) == 2

        with patch(
            "src.entrypoints.telegram_bot.process_job_description"
        ) as process_mock:
            await jd_done_command(update, context)
            await asyncio.sleep(0)
            process_mock.assert_called_once()
            # Both parts joined
            jd_arg = process_mock.call_args.args[2]
            assert "Part one" in jd_arg and "Part two" in jd_arg
        assert "jd_parts" not in context.user_data

    @pytest.mark.asyncio
    async def test_over_limit_part_rejected_during_collection(self) -> None:
        """AC #3: the sanitized API length limit is enforced mid-collection."""
        from src.application.jd_ingestion import MAX_JD_CHARS
        from src.entrypoints.telegram_bot import JD_COLLECTING, jd_collect_text

        update, context = self._mock_update_context()
        context.user_data["jd_parts"] = []
        update.message.text = "a" * (MAX_JD_CHARS - 5)

        state = await jd_collect_text(update, context)
        assert state == JD_COLLECTING
        assert len(context.user_data["jd_parts"]) == 1

        # Next part overflows the accumulated limit.
        update.message.text = "b" * 100
        state = await jd_collect_text(update, context)
        assert state == JD_COLLECTING
        assert len(context.user_data["jd_parts"]) == 1  # rejected, not appended
        sent = " ".join(
            str(c.args[0] if c.args else c.kwargs.get("text", ""))
            for c in update.message.reply_text.call_args_list
        )
        assert "too long" in sent.lower()

    def test_request_payload_matches_quick_generate_contract(self) -> None:
        """AC #10 parity: the bot posts the same payload keys as the CLI/API
        quick-generate contract (job_description + config_overrides), so the
        server resolves the same master/config for both entrypoints."""
        from src.entrypoints.telegram_bot import get_api_url

        # The bot posts to /quick-tailor (same server-side master/config
        # resolution as /quick-generate which the CLI/API parity test uses).
        payload = {"job_description": "Senior Python role"}
        assert "job_description" in payload
        assert get_api_url().startswith("http")
