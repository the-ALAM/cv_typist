"""Tests for the Telegram bot gateway."""

from __future__ import annotations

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
        """Test that process_job_description saves entry to user_data history."""
        import base64

        from src.entrypoints.telegram_bot import process_job_description

        update = AsyncMock()
        context = AsyncMock()
        context.user_data = {}
        update.message.reply_text = AsyncMock()
        update.message.reply_document = AsyncMock()

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "job_id": "test_job_123",
            "page_count": 1,
            "pdf_base64": base64.b64encode(b"%PDF-1.4 mock").decode("ascii"),
            "cover_letter": None,
            "gap_report": None,
        }
        mock_response.raise_for_status = MagicMock()

        with patch("src.entrypoints.telegram_bot.httpx.AsyncClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client_cls.return_value.__aenter__.return_value = mock_client
            mock_client.post = AsyncMock(return_value=mock_response)

            await process_job_description(update, context, "Test job description for verification")

        assert "history" in context.user_data
        assert len(context.user_data["history"]) == 1
        entry = context.user_data["history"][0]
        assert entry["job_id"] == "test_job_123"
        assert "timestamp" in entry
        assert "jd_preview" in entry
        assert entry["jd_preview"] == "Test job description for verification"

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
