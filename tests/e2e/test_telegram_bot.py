"""Tests for the Telegram bot gateway."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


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
