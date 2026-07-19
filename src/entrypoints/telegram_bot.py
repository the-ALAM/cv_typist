"""Telegram bot gateway — accepts JD text/screenshots and returns tailored CVs.

This bot uses the existing API endpoints to generate CVs. It accepts:
- Text messages as job descriptions
- Photo messages with JD screenshots (extracted via vision LLM)
- /start and /help commands

Configuration via environment variables:
- BOT_TOKEN: Telegram bot token (required)
- API_URL: URL of the CV generation API (default: http://localhost:8000)

Usage:
    export BOT_TOKEN="your-telegram-bot-token"
    export API_URL="http://localhost:8000"
    python -m src.entrypoints.telegram_bot
"""

from __future__ import annotations

import io
import logging
import tempfile
from pathlib import Path

import httpx
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

logger = logging.getLogger(__name__)

# Default API URL
DEFAULT_API_URL = "http://localhost:8000"


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send welcome message when the command /start is issued."""
    welcome_text = (
        "👋 Welcome to CV Typist!\n\n"
        "I can generate a tailored CV for you based on a job description.\n\n"
        "**How to use:**\n"
        "1. Send me a job description as text\n"
        "2. Or send a screenshot of a job posting\n"
        "3. I'll generate a tailored CV PDF for you\n\n"
        "Type /help for more information."
    )
    await update.message.reply_text(welcome_text, parse_mode="Markdown")


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send help message when the command /help is issued."""
    help_text = (
        "📚 **CV Typist Help**\n\n"
        "**Commands:**\n"
        "/start - Welcome message\n"
        "/help - This help message\n\n"
        "**Usage:**\n"
        "- Send a job description as text\n"
        "- Send a screenshot of a job posting\n"
        "- I'll process it and return a tailored CV PDF\n\n"
        "**Tips:**\n"
        "- For best results, include the full job description\n"
        "- Screenshots should be clear and readable\n"
        "- Processing may take 10-30 seconds"
    )
    await update.message.reply_text(help_text, parse_mode="Markdown")


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle text messages as job descriptions."""
    job_description = update.message.text
    if not job_description or not job_description.strip():
        await update.message.reply_text("Please send a valid job description.")
        return

    await process_job_description(update, job_description.strip())


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle photo messages — extract JD text via vision LLM."""
    await update.message.reply_text("📸 Processing screenshot...")

    # Get the photo file
    photo = update.message.photo[-1]  # Get highest resolution
    file = await context.bot.get_file(photo.file_id)

    # Download to bytes
    photo_bytes = await file.download_as_bytearray()

    # Extract text using vision LLM
    jd_text = await extract_text_from_image(bytes(photo_bytes))

    if not jd_text:
        await update.message.reply_text(
            "❌ Could not extract text from the screenshot. "
            "Please try sending the job description as text instead."
        )
        return

    await update.message.reply_text(f"✅ Extracted text from screenshot:\n\n{jd_text[:500]}...")
    await process_job_description(update, jd_text)


async def extract_text_from_image(image_bytes: bytes) -> str | None:
    """Extract text from image using vision LLM via API."""
    api_url = get_api_url()

    async with httpx.AsyncClient(timeout=60.0) as client:
        try:
            # Upload image and extract text
            files = {"file": ("screenshot.jpg", image_bytes, "image/jpeg")}
            response = await client.post(
                f"{api_url}/extract-text-from-image",
                files=files,
            )
            response.raise_for_status()
            data = response.json()
            return data.get("text")
        except Exception as exc:
            logger.error("Failed to extract text from image: %s", exc)
            return None


async def process_job_description(update: Update, job_description: str) -> None:
    """Process a job description and return a tailored CV."""
    api_url = get_api_url()

    await update.message.reply_text("⏳ Generating your tailored CV...")

    async with httpx.AsyncClient(timeout=120.0) as client:
        try:
            # Call the generate API
            response = await client.post(
                f"{api_url}/generate",
                json={
                    "job_description": job_description,
                    "config": {},  # Use defaults
                },
            )
            response.raise_for_status()
            data = response.json()

            # Get PDF bytes from the response
            pdf_base64 = data.get("pdf_base64")
            if not pdf_base64:
                await update.message.reply_text("❌ Failed to generate CV PDF.")
                return

            import base64

            pdf_bytes = base64.b64decode(pdf_base64)

            # Send PDF as document
            pdf_file = io.BytesIO(pdf_bytes)
            pdf_file.name = "tailored_cv.pdf"

            await update.message.reply_document(
                document=pdf_file,
                caption="✅ Your tailored CV is ready!",
            )

        except httpx.HTTPStatusError as exc:
            error_msg = f"API error: {exc.response.status_code}"
            try:
                error_data = exc.response.json()
                error_msg = error_data.get("detail", error_msg)
            except Exception:
                pass
            await update.message.reply_text(f"❌ {error_msg}")

        except httpx.ConnectError:
            await update.message.reply_text(
                "❌ Could not connect to the CV generation API. "
                "Please make sure the API server is running."
            )

        except Exception as exc:
            logger.error("Failed to generate CV: %s", exc)
            await update.message.reply_text(f"❌ An error occurred while generating your CV: {exc}")


def get_api_url() -> str:
    """Get the API URL from environment or use default."""
    import os

    return os.environ.get("API_URL", DEFAULT_API_URL)


def main() -> None:
    """Start the Telegram bot."""
    import os

    bot_token = os.environ.get("BOT_TOKEN")
    if not bot_token:
        raise ValueError(
            "BOT_TOKEN environment variable is required. Get a token from @BotFather on Telegram."
        )

    # Create application
    application = Application.builder().token(bot_token).build()

    # Add handlers
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    application.add_handler(MessageHandler(filters.PHOTO, handle_photo))

    # Start the bot
    logger.info("Starting Telegram bot...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    logging.basicConfig(
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        level=logging.INFO,
    )
    main()
