"""Telegram bot gateway — accepts JD text and returns tailored CVs.

This bot uses the existing API endpoints to generate CVs. It accepts:
- Text messages as job descriptions
- /start, /help, and /history commands

Configuration via environment variables:
- BOT_TOKEN: Telegram bot token (required)
- API_URL: URL of the CV generation API (default: http://localhost:8000)
- ACTE_MASTER_PATH: Path to master YAML profile (default: data/master_example.yaml)

Usage:
    export BOT_TOKEN="your-telegram-bot-token"
    export API_URL="http://localhost:8000"
    python -m src.entrypoints.telegram_bot
"""

from __future__ import annotations

import io
import logging
from datetime import UTC, datetime
from pathlib import Path

import httpx
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

logger = logging.getLogger(__name__)

# Default API URL
DEFAULT_API_URL = "http://localhost:8000"

# Master profile path (from env or default)
DEFAULT_MASTER_PATH = Path("data/master_example.yaml")


def _get_master_path() -> Path:
    """Get master profile path from env ACTE_MASTER_PATH, or default."""
    import os

    raw = os.environ.get("ACTE_MASTER_PATH")
    if raw:
        return Path(raw)
    return DEFAULT_MASTER_PATH


# Conversation states for master profile editor
EDITING, CONFIRMING = range(2)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send welcome message when the command /start is issued."""
    welcome_text = (
        "👋 Welcome to CV Typist!\n\n"
        "I can generate a tailored CV for you based on a job description.\n\n"
        "**How to use:**\n"
        "Send me a job description as text and I'll generate a tailored CV PDF for you.\n"
        "Use /history to view and re-download your past CV generations.\n\n"
        "Type /help for more information."
    )
    await update.message.reply_text(welcome_text, parse_mode="Markdown")


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send help message when the command /help is issued."""
    help_text = (
        "📚 **CV Typist Help**\n\n"
        "**Commands:**\n"
        "/start - Welcome message\n"
        "/help - This help message\n"
        "/edit - Edit your master profile\n"
        "/view - View your master profile summary\n"
        "/history - View past CV generations\n"
        "/models - List available models per provider\n\n"
        "**Generation:**\n"
        "- Send a job description as **text** → AI-tailored CV\n"
        "- Use **/cv** → full CV with all experiences (no AI needed)\n\n"
        "**Tips:**\n"
        "- For best results, include the full job description\n"
        "- Processing may take 10-30 seconds"
    )
    await update.message.reply_text(help_text, parse_mode="Markdown")


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle text messages as job descriptions."""
    job_description = update.message.text
    if not job_description or not job_description.strip():
        await update.message.reply_text("Please send a valid job description.")
        return

    await process_job_description(update, context, job_description.strip())


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle photo messages — deferred (not yet implemented)."""
    await update.message.reply_text(
        "📸 Photo processing is not yet available. Please send the job description as text instead."
    )


async def extract_text_from_image(image_bytes: bytes) -> str | None:
    """Extract text from image — deferred (not yet implemented)."""
    return None


async def process_job_description(
    update: Update, context: ContextTypes.DEFAULT_TYPE, job_description: str
) -> None:
    """Process a job description and return a tailored CV."""
    api_url = get_api_url()

    await update.message.reply_text("⏳ Generating your tailored CV...")

    async with httpx.AsyncClient(timeout=120.0) as client:
        try:
            # Call the quick-generate API
            response = await client.post(
                f"{api_url}/quick-generate",
                json={"job_description": job_description},
            )
            response.raise_for_status()

            job_id = response.headers.get("X-Job-Id", "unknown")
            pdf_bytes = response.content

            # Store in user history
            ts = datetime.now(UTC).isoformat()
            entry = {"job_id": job_id, "timestamp": ts, "jd_preview": job_description[:80]}
            history = context.user_data.setdefault("history", [])
            history.append(entry)

            # Send PDF as document
            pdf_file = io.BytesIO(pdf_bytes)
            pdf_file.name = "tailored_cv.pdf"

            await update.message.reply_document(
                document=pdf_file,
                caption=f"✅ Your tailored CV is ready! (Job #{job_id[:8]})",
            )

        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status == 404:
                await update.message.reply_text(
                    "❌ API endpoint not found (404). Make sure the API server is running "
                    "the latest code. Try restarting it:\n"
                    "  `uv run uvicorn src.entrypoints.api:app --reload --port 8000`"
                )
            else:
                error_msg = f"API error: {status}"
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


async def history_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show past CV generations with inline keyboard to re-download."""
    history = context.user_data.get("history", [])
    if not history:
        await update.message.reply_text(
            "📂 No past CV generations found. Send me a job description to get started!"
        )
        return

    lines: list[str] = []
    keyboard: list[list[InlineKeyboardButton]] = []
    for i, entry in enumerate(history, start=1):
        ts = entry.get("timestamp", "?")[:19].replace("T", " ")
        preview = entry.get("jd_preview", "?")
        lines.append(f"{i}. [{ts}] {preview}…")
        keyboard.append(
            [
                InlineKeyboardButton(
                    f"📄 Download #{i}",
                    callback_data=f"download_{entry['job_id']}",
                )
            ]
        )

    text = "📂 **Your CV Generations:**\n\n" + "\n".join(lines)
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=reply_markup)


async def history_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle download button press from history."""
    query = update.callback_query
    await query.answer()

    job_id = query.data.replace("download_", "", 1)
    api_url = get_api_url()

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            response = await client.get(f"{api_url}/download/{job_id}")
            response.raise_for_status()

            pdf_bytes = response.content
            pdf_file = io.BytesIO(pdf_bytes)
            pdf_file.name = f"cv_{job_id[:8]}.pdf"

            await query.edit_message_reply_markup(reply_markup=None)
            await query.message.reply_document(
                document=pdf_file,
                caption=f"✅ Re-downloaded CV (Job #{job_id[:8]})",
            )
        except httpx.HTTPStatusError:
            await query.edit_message_text(
                "❌ This CV is no longer available on the server. "
                "The file may have been deleted. Please generate a new one."
            )
        except Exception as exc:
            logger.error("Failed to download CV: %s", exc)
            await query.edit_message_text(
                "❌ An error occurred while downloading your CV. Please try again."
            )


async def models_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """List available models per provider."""
    api_url = get_api_url()
    await update.message.reply_chat_action("typing")

    async with httpx.AsyncClient(timeout=15.0) as client:
        try:
            response = await client.get(f"{api_url}/models")
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPStatusError as exc:
            await update.message.reply_text(f"❌ API error: {exc.response.status_code}")
            return
        except httpx.ConnectError:
            await update.message.reply_text(
                "❌ Could not connect to the API server. Please make sure it's running."
            )
            return
        except Exception as exc:
            logger.error("Failed to fetch models: %s", exc)
            await update.message.reply_text(f"❌ An error occurred: {exc}")
            return

    providers = data.get("providers", {})
    lines = ["🤖 **Available Models**\n"]
    provider_names = list(providers.keys())

    for name in provider_names:
        info = providers[name]
        display_name = name.capitalize()
        if info.get("configured"):
            models = info.get("models", [])
            total = len(models)
            shown = models[:10]
            model_lines = "\n".join(f"`{m}`" for m in shown)
            remainder = total - len(shown)
            if remainder > 0:
                model_lines += f"\n...and {remainder} more"
            lines.append(f"**{display_name}** ✅ ({total} models)\n{model_lines}\n")
        elif info.get("error"):
            lines.append(f"**{display_name}** ⚠️ Error: {info['error']}\n")
        else:
            lines.append(f"**{display_name}** ❌ Not configured\n")

    text = "\n".join(lines)

    if len(text) > 4096:
        text = text[:4080] + "\n\n*(truncated — too many models to show)*"

    await update.message.reply_text(text, parse_mode="Markdown")


async def cv_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Generate a full CV using all experiences (no AI tailoring)."""
    await process_job_description(update, context, "")


def get_api_url() -> str:
    """Get the API URL from environment or use default."""
    import os

    return os.environ.get("API_URL", DEFAULT_API_URL)


async def view_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show master profile summary."""
    from src.infra.loader import load_master

    try:
        master = load_master(_get_master_path())
    except Exception as exc:
        await update.message.reply_text(f"❌ Failed to load master profile: {exc}")
        return

    personal = master.personal
    lines = ["📋 **Master Profile**\n"]

    if personal:
        lines.append(f"**Name:** {personal.name or 'N/A'}")
        if personal.email:
            lines.append(f"**Email:** {personal.email}")
        if personal.location:
            lines.append(f"**Location:** {personal.location}")
        lines.append("")

    lines.append(f"**💼 Experience ({len(master.experiences)} entries)**")
    for exp in master.experiences[:3]:
        lines.append(f"  • {exp.role} @ {exp.company}")
    if len(master.experiences) > 3:
        lines.append(f"  ... and {len(master.experiences) - 3} more")
    lines.append("")

    if master.skills:
        skill_count = sum(len(v) for v in master.skills.values())
        cat_count = len(master.skills)
        lines.append(f"**🛠️ Skills ({skill_count} across {cat_count} categories)**")
        for category, skills in master.skills.items():
            preview = ", ".join(skills[:4])
            lines.append(f"  • **{category}:** {preview}")
            if len(skills) > 4:
                lines.append(f"    ... and {len(skills) - 4} more")
        lines.append("")

    if master.projects:
        lines.append(f"**📁 Projects ({len(master.projects)} entries)**")
        for proj in master.projects[:2]:
            lines.append(f"  • {proj.name}")
        if len(master.projects) > 2:
            lines.append(f"  ... and {len(master.projects) - 2} more")
        lines.append("")

    if master.education:
        lines.append(f"**🎓 Education ({len(master.education)} entries)**")
        for edu in master.education:
            lines.append(f"  • {edu.degree} at {edu.institution}")

    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


async def edit_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Start the master profile editor."""
    from src.domain.services.master_profile_service import MasterProfileService
    from src.infra.loader import load_master

    try:
        master_data = load_master(_get_master_path())
    except Exception as exc:
        await update.message.reply_text(f"❌ Failed to load master profile: {exc}")
        return ConversationHandler.END

    context.user_data["master_data"] = master_data
    context.user_data["service"] = MasterProfileService()

    welcome_text = (
        "🔧 **Master Profile Editor**\n\n"
        "Tell me what you'd like to change. Examples:\n"
        "- `Add experience at Google as Software Engineer from 2022 to 2024`\n"
        "- `Add skill React to frontend`\n"
        "- `Remove experience at Acme Corp`\n"
        "- `Update email to new@email.com`\n\n"
        "Or send /cancel to exit."
    )
    await update.message.reply_text(welcome_text, parse_mode="Markdown")
    return EDITING


async def edit_handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle text input during master profile editing."""
    service = context.user_data["service"]
    master_data = context.user_data["master_data"]
    text = update.message.text

    try:
        ops = service.parse_update_command(text)
    except ValueError as exc:
        await update.message.reply_text(
            f"❌ {exc}\n\nTry a different command or send /cancel to exit."
        )
        return EDITING

    try:
        updated_master = service.apply_operations(master_data, ops)
    except ValueError as exc:
        await update.message.reply_text(
            f"❌ {exc}\n\nTry a different command or send /cancel to exit."
        )
        return EDITING

    context.user_data["pending_ops"] = ops
    context.user_data["updated_master"] = updated_master

    preview_lines = ["**Preview of changes:**\n"]
    for op in ops:
        emoji = {"add": "➕", "remove": "➖", "modify": "✏️"}.get(op.operation, "•")
        if op.operation == "add" and op.target == "experience":
            val = op.value
            preview_lines.append(
                f"{emoji} Add experience: {val.get('role', '?')} at {val.get('company', '?')} ({val.get('date', '?')})"
            )
        elif op.operation == "remove" and op.target == "experience":
            preview_lines.append(f"{emoji} Remove experience: {op.target_id}")
        elif op.operation == "add" and op.target == "skill":
            val = op.value
            skills = val.get("skills", ["?"])
            preview_lines.append(f"{emoji} Add skill: {skills[0]} to {val.get('category', '?')}")
        elif op.operation == "remove" and op.target == "skill":
            preview_lines.append(f"{emoji} Remove skill category: {op.target_id}")
        elif op.operation == "add" and op.target == "project":
            preview_lines.append(f"{emoji} Add project: {op.value.get('name', '?')}")
        elif op.operation == "remove" and op.target == "project":
            preview_lines.append(f"{emoji} Remove project: {op.target_id}")
        elif op.operation == "add" and op.target == "education":
            val = op.value
            preview_lines.append(
                f"{emoji} Add education: {val.get('degree', '?')} at {val.get('institution', '?')}"
            )
        elif op.operation == "remove" and op.target == "education":
            preview_lines.append(f"{emoji} Remove education: {op.target_id}")
        elif op.operation == "modify" and op.target == "personal":
            preview_lines.append(f"{emoji} Update {op.field} to {op.value}")
        else:
            preview_lines.append(f"{emoji} {op.operation} {op.target}: {op.value or op.target_id}")

    keyboard = [
        [
            InlineKeyboardButton("✅ Apply", callback_data="edit_apply"),
            InlineKeyboardButton("❌ Cancel", callback_data="edit_cancel"),
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        "\n".join(preview_lines), parse_mode="Markdown", reply_markup=reply_markup
    )
    return CONFIRMING


async def edit_confirm_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle confirmation callback for master profile edits."""
    from src.infra.loader import save_master

    query = update.callback_query
    await query.answer()

    if query.data == "edit_apply":
        updated_master = context.user_data["updated_master"]
        try:
            save_master(updated_master, _get_master_path())
        except Exception as exc:
            await query.edit_message_text(f"❌ Failed to save changes: {exc}")
            return ConversationHandler.END

        context.user_data["master_data"] = updated_master
        context.user_data.pop("pending_ops", None)
        context.user_data.pop("updated_master", None)

        await query.edit_message_text("✅ Changes saved!")
    elif query.data == "edit_cancel":
        context.user_data.pop("pending_ops", None)
        context.user_data.pop("updated_master", None)
        await query.edit_message_text("✗ Changes discarded")

    return ConversationHandler.END


async def edit_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Cancel the master profile editor."""
    await update.message.reply_text("Editor cancelled.")
    return ConversationHandler.END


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
    application.add_handler(CommandHandler("view", view_command))
    application.add_handler(CommandHandler("history", history_command))
    application.add_handler(CommandHandler("models", models_command))
    application.add_handler(CommandHandler("cv", cv_command))

    # ConversationHandler must be added before generic text handler
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("edit", edit_command)],
        states={
            EDITING: [MessageHandler(filters.TEXT & ~filters.COMMAND, edit_handle_text)],
            CONFIRMING: [CallbackQueryHandler(edit_confirm_callback)],
        },
        fallbacks=[CommandHandler("cancel", edit_cancel)],
    )
    application.add_handler(conv_handler)

    application.add_handler(CallbackQueryHandler(history_callback, pattern=r"^download_"))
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
