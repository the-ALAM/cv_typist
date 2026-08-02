"""Telegram bot gateway — accepts JD text and returns tailored CVs.

This bot uses the existing API endpoints to generate CVs. It accepts:
- Text messages as job descriptions
- /start, /help, /history, /view, /edit, /models commands

Configuration via environment variables:
- BOT_TOKEN: Telegram bot token (required)
- API_URL: URL of the CV generation API (default: http://localhost:8000,
            falls back to http://localhost:{API_PORT} if API_PORT is set)
- API_PORT: Port the API server runs on (default: 8000, used when API_URL is not set)
- ACTE_MASTER_PATH: Path to master YAML profile (default: data/master_example.yaml)
- EDIT_LLM_MODEL: Model name for agentic /edit (default: None → regex-only)
- EDIT_LLM_PROVIDER: Provider for edit LLM (e.g. "lmstudio")
- EDIT_LLM_API_BASE: Custom base URL for edit LLM
- EDIT_LLM_API_KEY: API key for edit LLM

Usage:
    export BOT_TOKEN="your-telegram-bot-token"
    python -m src.entrypoints.telegram_bot
"""

from __future__ import annotations

import asyncio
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

# Default API port (shared with api.py)
_DEFAULT_API_PORT = "8000"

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
        "I generate tailored CVs from your master profile.\n\n"
        "**Quick start:**\n"
        "• `/generate Senior Python engineer at fintech` — AI-tailored CV\n"
        "• `/cv` — Full CV, no AI\n"
        "• Send any text — Quick AI generation (toggle AI mode in /settings)\n"
        "• `/settings` — Enable cover letter, gap report, summary, etc.\n\n"
        "Type /help for all commands."
    )
    await update.message.reply_text(welcome_text, parse_mode="Markdown")


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send help message when the command /help is issued."""
    help_text = (
        "📚 **CV Typist Help**\n\n"
        "**Generation:**\n"
        "/generate <JD> — AI-tailored CV from a job description\n"
        "/cv — Full CV with all experiences (no AI)\n"
        "Send text — Quick AI generation (toggle in /settings)\n\n"
        "**Configuration:**\n"
        "/settings — Toggle AI mode, agentic loop, summary, cover letter, etc.\n"
        "/set model <name> — Override LLM model\n"
        "/set provider <name> — Override LLM provider\n"
        "/models — List available models\n\n"
        "**Profile:**\n"
        "/view — View your master profile summary\n"
        "/edit — Edit your master profile (add/remove/modify experiences, skills)\n"
        "/cancel — Exit profile editing\n\n"
        "**Other:**\n"
        "/history — View and re-download past CVs\n"
        "/stop — Cancel the current generation\n"
        "/start — Welcome message\n"
        "/help — This message\n\n"
        "**Tips:**\n"
        "• Use /settings to enable cover letter, gap report, summary, etc.\n"
        "• When AI mode is ON in /settings, sending text auto-generates\n"
        "• For best results, include the full job description\n"
        "• Processing may take 10-60 seconds with AI features"
    )
    await update.message.reply_text(help_text, parse_mode="Markdown")


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle text messages as job descriptions (runs as cancellable background task).

    Respects the ``ai_mode`` setting:
    - ON  → send text as JD to the API for AI-tailored CV
    - OFF → generate a plain full CV ignoring the text (like /cv)
    """
    text = update.message.text
    if not text or not text.strip():
        await update.message.reply_text("Please send a valid job description.")
        return

    # Check AI mode
    settings = _get_settings(context)
    ai_mode = settings.get("ai_mode", True)

    # Cancel any previous task
    previous = context.user_data.get("current_task")
    if previous is not None and not previous.done():
        previous.cancel()

    if ai_mode:
        await update.message.reply_text(
            "⏳ Generating your AI-tailored CV... (use /stop to cancel)"
        )
        task = asyncio.create_task(process_job_description(update, context, text.strip()))
    else:
        await update.message.reply_text(
            "⏳ Generating your CV (AI mode off)... (use /stop to cancel)"
        )
        task = asyncio.create_task(process_job_description(update, context, ""))
    context.user_data["current_task"] = task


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
    """Process a job description and return a tailored CV.

    Designed to be run as an asyncio.Task so /stop can cancel it.

    Job descriptions are UNTRUSTED INPUT: sanitized here (the single choke
    point for /generate, plain text, and /cv) before anything is sent to the
    API. Posting text is data, never instructions, and is never fetched.
    """
    import base64

    from src.infra.jd_parser import sanitize_jd_text

    sanitized = sanitize_jd_text(job_description)
    if job_description and not sanitized:
        chat_id = update.effective_chat.id if update.effective_chat else "unknown"
        logger.warning("Unfiltered JD from chat %s was empty after sanitization", chat_id)
    job_description = sanitized

    api_url = get_api_url()

    # Build request payload with user's generation settings
    payload: dict = {"job_description": job_description}
    settings = context.user_data.get("gen_settings", {})
    if settings.get("config_overrides"):
        payload["config_overrides"] = settings["config_overrides"]

    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                f"{api_url}/quick-generate",
                json=payload,
            )
            response.raise_for_status()

            data = response.json()
            job_id = data.get("job_id", "unknown")
            pdf_bytes = base64.b64decode(data["pdf_base64"])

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

            # Send cover letter if generated
            cover_letter = data.get("cover_letter")
            if cover_letter and cover_letter.get("body"):
                lines = ["✉️ **Cover Letter**\n"]
                if cover_letter.get("company") or cover_letter.get("role"):
                    parts = []
                    if cover_letter.get("role"):
                        parts.append(cover_letter["role"])
                    if cover_letter.get("company"):
                        parts.append(f"@ {cover_letter['company']}")
                    lines.append(f"*{' '.join(parts)}*\n")
                lines.append(cover_letter["body"])
                text = "\n".join(lines)
                # Telegram has a 4096-char limit per message
                if len(text) > 4000:
                    text = text[:4000] + "\n\n*(truncated — cover letter too long)*"
                await update.message.reply_text(text, parse_mode="Markdown")

            # Send gap report if generated
            gap_report = data.get("gap_report")
            if gap_report and gap_report.get("items"):
                items = gap_report["items"]
                match_pct = gap_report.get("overall_match_pct", 0)
                lines = [f"📊 **Gap Analysis — {match_pct:.0f}% Overall Match**\n"]
                for item in items[:10]:  # show top 10 gaps
                    status_emoji = {
                        "matched": "✅",
                        "partial": "⚠️",
                        "unmatched": "❌",
                    }.get(item.get("status", ""), "•")
                    lines.append(f"{status_emoji} **{item['requirement']}**")
                    if item.get("evidence"):
                        lines.append(f"   _{item['evidence']}_")
                    if item.get("suggestion"):
                        lines.append(f"   💡 {item['suggestion']}")
                remaining = len(items) - 10
                if remaining > 0:
                    lines.append(f"\n...and {remaining} more items")
                text = "\n".join(lines)
                if len(text) > 4000:
                    text = text[:4000] + "\n\n*(truncated)*"
                await update.message.reply_text(text, parse_mode="Markdown")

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

    except asyncio.CancelledError:
        await update.message.reply_text("⏹️ Generation cancelled.")
        # Re-raise so the task machinery sees it as cancelled
        raise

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
    # Cancel any previous task
    previous = context.user_data.get("current_task")
    if previous is not None and not previous.done():
        previous.cancel()

    await update.message.reply_text("⏳ Generating your full CV... (use /stop to cancel)")

    task = asyncio.create_task(process_job_description(update, context, ""))
    context.user_data["current_task"] = task


async def generate_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Generate an AI-tailored CV from a job description (bypasses AI mode toggle).

    Usage:
        /generate Senior Python engineer at fintech
    """
    text = update.message.text or ""
    # Remove the command prefix "/generate" → get the JD text
    jd = text.split(maxsplit=1)
    if len(jd) < 2 or not jd[1].strip():
        await update.message.reply_text(
            "Please include a job description.\n\n"
            "Example:\n"
            "  `/generate Senior Python engineer at fintech`\n\n"
            "Or just send the JD as a text message and I'll use it.",
            parse_mode="Markdown",
        )
        return

    job_description = jd[1].strip()

    # Cancel any previous task
    previous = context.user_data.get("current_task")
    if previous is not None and not previous.done():
        previous.cancel()

    await update.message.reply_text("⏳ Generating your AI-tailored CV... (use /stop to cancel)")

    task = asyncio.create_task(process_job_description(update, context, job_description))
    context.user_data["current_task"] = task


# ── Settings ──────────────────────────────────────────────────────────────────

# Generation settings keys, labels, and descriptions
_SETTINGS_META: dict[str, dict] = {
    "ai_mode": {
        "label": "🤖 AI generation",
        "desc": "When ON, sending text to the bot tailors your CV using AI. When OFF, text generates a plain full CV without AI — same as /cv.",
        "default": True,
    },
    "agentic_loop": {
        "label": "🎯 Agentic loop",
        "desc": "AI iterates on layout — tries different section arrangements and content choices to best fit the job description into the page limit.",
        "default": False,
    },
    "generate_summary": {
        "label": "📝 Summary",
        "desc": "Writes a professional summary paragraph tailored to the job at the top of your CV.",
        "default": False,
    },
    "enhance_bullets": {
        "label": "✨ Enhance bullets",
        "desc": "Rewrites bullet points using stronger action verbs and quantified impact.",
        "default": False,
    },
    "generate_cover_letter": {
        "label": "✉️ Cover letter",
        "desc": "Generates a tailored cover letter alongside your CV.",
        "default": False,
    },
    "gap_report": {
        "label": "📊 Gap report",
        "desc": "Analyzes missing skills/requirements from the job description and shows how your profile matches up.",
        "default": False,
    },
    "auto_template": {
        "label": "📋 Auto template",
        "desc": "Automatically picks the best resume template based on the job description content.",
        "default": False,
    },
}


def _get_settings(context: ContextTypes.DEFAULT_TYPE) -> dict:
    """Get current generation settings dict (mutable)."""
    return context.user_data.setdefault("gen_settings", {})


def _ensure_config_overrides(settings: dict) -> dict:
    """Return the config_overrides sub-dict, creating it if needed."""
    if "config_overrides" not in settings:
        settings["config_overrides"] = {}
    return settings["config_overrides"]


def _format_settings_text(settings: dict) -> str:
    """Build the settings status message with current values and descriptions."""
    overrides = settings.get("config_overrides", {})
    raw_settings = settings  # bot-side settings live at top level
    lines = ["⚙️ **Generation Settings**\n"]

    for key, meta in _SETTINGS_META.items():
        if key == "ai_mode":
            # ai_mode is a bot-side setting, not a config_override
            val = raw_settings.get(key, meta["default"])
        else:
            val = overrides.get(key, meta["default"])
        status = "✅" if val else "❌"
        lines.append(f"  {status} **{meta['label']}**")
        lines.append(f"  _{meta['desc']}_")
        lines.append("")

    # Model / provider — show override first, then effective (env/default)
    import os

    override_model = overrides.get("model")
    override_provider = overrides.get("provider")
    env_model = os.environ.get("ACTE_DEFAULT_MODEL")
    env_provider = os.environ.get("ACTE_DEFAULT_PROVIDER")
    effective_model = override_model or env_model or "gpt-4o-mini"
    effective_provider = override_provider or env_provider or "—"

    lines.append("**🤖 LLM Configuration**")
    if override_model:
        lines.append(f"  🎯 **Model:** `{override_model}` (override)")
        lines.append(f"  📋 **Effective:** `{effective_model}`")
    else:
        source = f"from `ACTE_DEFAULT_MODEL`" if env_model else "default"
        lines.append(f"  📋 **Model:** `{effective_model}` ({source})")
    if override_provider:
        lines.append(f"  🎯 **Provider:** `{override_provider}` (override)")
        lines.append(f"  📋 **Effective:** `{effective_provider}`")
    else:
        source = f"from `ACTE_DEFAULT_PROVIDER`" if env_provider else "not set"
        lines.append(f"  📋 **Provider:** `{effective_provider}` ({source})")
    lines.append("")
    lines.append("━━━ Controls ━━━")
    lines.append("• Buttons below toggle options on/off")
    lines.append("• `/set model <name>` — change LLM model")
    lines.append("• `/set provider <name>` — change LLM provider")
    lines.append("• `/generate <JD>` — AI generation (bypasses AI mode toggle)")
    lines.append("• `/cv` — full CV, no AI")
    lines.append("• Send text or use /generate to start")
    return "\n".join(lines)


def _build_settings_keyboard() -> InlineKeyboardMarkup:
    """Build toggle buttons for generation settings."""
    buttons: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for key in _SETTINGS_META:
        label = _SETTINGS_META[key]["label"].split(" ", 1)[1]  # strip emoji
        row.append(InlineKeyboardButton(f"🔄 {label}", callback_data=f"set_toggle_{key}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    return InlineKeyboardMarkup(buttons)


async def settings_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show generation settings with descriptions and toggle buttons."""
    settings = _get_settings(context)
    text = _format_settings_text(settings)
    keyboard = _build_settings_keyboard()
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=keyboard)


async def settings_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle settings toggle button presses."""
    query = update.callback_query
    await query.answer()

    data = query.data
    if not data.startswith("set_toggle_"):
        return

    key = data.removeprefix("set_toggle_")
    if key not in _SETTINGS_META:
        return

    settings = _get_settings(context)
    if key == "ai_mode":
        # ai_mode is a bot-side setting (not sent to API)
        current = settings.get(key, _SETTINGS_META[key]["default"])
        settings[key] = not current
    else:
        overrides = _ensure_config_overrides(settings)
        current = overrides.get(key, _SETTINGS_META[key]["default"])
        overrides[key] = not current

    text = _format_settings_text(settings)
    keyboard = _build_settings_keyboard()
    await query.edit_message_text(text, parse_mode="Markdown", reply_markup=keyboard)


# ── Set command ──────────────────────────────────────────────────────────────

_SETTABLE_KEYS = {"model", "provider"}


async def set_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Set individual generation settings (model, provider).

    Usage:
        /set model openai/gpt-oss-20b
        /set provider lmstudio
    """
    text = update.message.text or ""
    parts = text.split(maxsplit=2)

    if len(parts) < 2:
        await update.message.reply_text(
            "Usage:\n"
            "  `/set model <name>` — e.g. `openai/gpt-oss-20b`\n"
            "  `/set provider <name>` — e.g. `lmstudio`",
            parse_mode="Markdown",
        )
        return

    key = parts[1].lower()
    if key not in _SETTABLE_KEYS:
        await update.message.reply_text(
            f"Unknown setting `{key}`. Use one of: {', '.join(_SETTABLE_KEYS)}",
            parse_mode="Markdown",
        )
        return

    if len(parts) < 3:
        # Show current value
        settings = _get_settings(context)
        overrides = settings.get("config_overrides", {})
        current = overrides.get(key, "default")
        await update.message.reply_text(
            f"**{key.capitalize()}** is currently: `{current}`\n"
            f"To change it: `/set {key} <new-value>`",
            parse_mode="Markdown",
        )
        return

    value = parts[2]
    settings = _get_settings(context)
    overrides = _ensure_config_overrides(settings)
    overrides[key] = value
    await update.message.reply_text(
        f"✅ **{key.capitalize()}** set to `{value}`", parse_mode="Markdown"
    )


# ── Stop ──────────────────────────────────────────────────────────────────────


# ── Stop ──────────────────────────────────────────────────────────────────────


async def stop_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Cancel the current generation task."""
    task = context.user_data.pop("current_task", None)
    if task is not None and not task.done():
        task.cancel()
        await update.message.reply_text("⏹️ Generation cancelled.")
    else:
        await update.message.reply_text("Nothing is currently generating.")


def get_api_url() -> str:
    """Get the API URL from environment or build from API_PORT.

    Precedence:
    1. API_URL env var (explicit override)
    2. http://localhost:{API_PORT} (shared with api.py main())
    3. http://localhost:8000 (fallback)
    """
    import os

    url = os.environ.get("API_URL")
    if url:
        return url
    port = os.environ.get("API_PORT", _DEFAULT_API_PORT)
    return f"http://localhost:{port}"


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

    text = "\n".join(lines)
    if len(text) > 4096:
        text = text[:4080] + "\n\n*(truncated — profile too long for Telegram)*"

    await update.message.reply_text(text, parse_mode="Markdown")


def _get_edit_llm():
    """Create an LLM client for the agentic /edit feature.

    Configured via environment variables:
      EDIT_LLM_MODEL    — model name (default: None → regex-only fallback)
      EDIT_LLM_PROVIDER — provider name (e.g. "lmstudio", "openai")
      EDIT_LLM_API_BASE — custom base URL
      EDIT_LLM_API_KEY  — API key

    Returns None when no EDIT_LLM_MODEL is set — caller falls back to regex.
    """
    import os

    from src.infra.llm import LiteLLMClient

    model = os.environ.get("EDIT_LLM_MODEL")
    if not model:
        return None

    provider = os.environ.get("EDIT_LLM_PROVIDER")
    api_base = os.environ.get("EDIT_LLM_API_BASE")
    api_key = os.environ.get("EDIT_LLM_API_KEY")

    return LiteLLMClient(
        model=model,
        provider=provider or None,
        api_base=api_base or None,
        api_key=api_key or None,
        timeout=30.0,
    )


async def _llm_extract_edit_ops(master, text):
    """Use the LLM to convert a natural-language edit request into structured EditOperations.

    Returns None if the LLM is unavailable — caller should fall back to regex parsing.
    """
    from src.domain.models import EditOperation

    llm = _get_edit_llm()
    if llm is None:
        return None

    import json as _json

    master_json = master.model_dump_json(indent=2)

    system = (
        "You are a CV profile editing assistant. Convert the user's natural-language "
        "edit request into structured edit operations.\n\n"
        "Respond with ONLY a valid JSON array of operations — no extra text, no markdown.\n\n"
        "Operation schema:\n"
        '- operation: "add" | "remove" | "modify"\n'
        '- target: "experience" | "skill" | "project" | "education" | "personal"\n'
        "- target_id: string (required for remove/modify; the ID or name identifying the item)\n"
        "- field: string (required for modify; the field to change)\n"
        "- value: dict or string (new value for add/modify)\n\n"
        "Rules per target:\n"
        "- experience (add): value = {id, role, company, date, bullets:[], keywords:[], priority:0.5}\n"
        "- skill (add): value = {category: str, skills: [str]}\n"
        "- project (add): value = {name, date, bullets:[]}\n"
        "- education (add): value = {institution, location, degree, date}\n"
        "- remove: set target_id to the item's id (experience), name (project), "
        "institution (education), or category (skill)\n"
        '- modify personal: field="email"/"name"/"location"/"phone", value="new value"'
    )

    user_prompt = (
        f"Current profile:\n```json\n{master_json}\n```\n\n"
        f'User edit request: "{text}"\n\n'
        "Return a JSON array of edit operations."
    )

    try:
        import asyncio

        response_text = await asyncio.to_thread(llm.complete, system, user_prompt)
    except Exception as exc:
        logger.warning("LLM edit extraction failed, falling back to regex: %s", exc)
        return None

    # Parse JSON response — handle possible code fences
    try:
        cleaned = response_text.strip()
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            cleaned = "\n".join(line for line in lines if not line.startswith("```"))
            cleaned = cleaned.strip()

        data = _json.loads(cleaned)
        if isinstance(data, dict) and "operations" in data:
            data = data["operations"]
        if not isinstance(data, list):
            data = [data]

        ops = [EditOperation(**item) for item in data]
        if not ops:
            logger.warning("LLM returned empty operations list")
            return None
        return ops
    except Exception as exc:
        logger.warning("Failed to parse LLM edit response: %s\nRaw: %s", exc, response_text)
        return None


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
        "Tell me what you'd like to change — just describe it naturally. Examples:\n"
        "- `Add experience at Google as Software Engineer from 2022 to 2024`\n"
        "- `Add skill React to frontend`\n"
        "- `Remove the internship at Acme Corp`\n"
        "- `Update my email to new@email.com`\n"
        "- `Change my location to Berlin`\n"
        "- `Replace the LinkedIn link with https://linkedin.com/in/me`\n\n"
        "When `EDIT_LLM_MODEL` is configured, the AI helps interpret complex edits.\n"
        "Or send /cancel to exit."
    )
    await update.message.reply_text(welcome_text, parse_mode="Markdown")
    return EDITING


async def edit_handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle text input during master profile editing.

    Uses the LLM to interpret natural-language edit requests when configured,
    falling back to regex-based parsing.
    """
    service = context.user_data["service"]
    master_data = context.user_data["master_data"]
    text = update.message.text

    # Phase 1: extract edit operations (LLM first, then regex fallback)
    ops = None
    try:
        ops = await _llm_extract_edit_ops(master_data, text)
    except Exception as exc:
        logger.warning("LLM edit parsing failed: %s", exc)

    if ops is None:
        # Fall back to regex-based parsing
        try:
            ops = service.parse_update_command(text)
        except ValueError as exc:
            await update.message.reply_text(
                f"❌ {exc}\n\nTry a different command or send /cancel to exit."
            )
            return EDITING

    # Phase 2: apply operations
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
    from dotenv import load_dotenv

    load_dotenv()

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
    application.add_handler(CommandHandler("generate", generate_command))
    application.add_handler(CommandHandler("stop", stop_command))
    application.add_handler(CommandHandler("settings", settings_command))
    application.add_handler(CommandHandler("set", set_command))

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
    application.add_handler(CallbackQueryHandler(settings_callback, pattern=r"^set_toggle_"))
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
