import os
import re
import html
import asyncio
import logging
from typing import List
from dotenv import load_dotenv
from telegram import Update, BotCommand
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)
from google import genai
from google.genai import types

load_dotenv()

raw_telegram_token = os.getenv("TELEGRAM_BOT_TOKEN")
raw_gemini_key = os.getenv("GEMINI_API_KEY")
raw_gateway_url = os.getenv("GATEWAY_URL")
raw_file_gateway_url = os.getenv("FILE_GATEWAY_URL")
raw_admin_id = os.getenv("ADMIN_USER_ID")

if not raw_telegram_token or not raw_gemini_key:
    raise ValueError("Missing TELEGRAM_BOT_TOKEN or GEMINI_API_KEY in .env file.")

if not raw_gateway_url or not raw_file_gateway_url:
    raise ValueError("Missing GATEWAY_URL or FILE_GATEWAY_URL in .env file.")

TELEGRAM_TOKEN: str = raw_telegram_token
GEMINI_KEY: str = raw_gemini_key
GATEWAY_URL: str = raw_gateway_url
FILE_GATEWAY_URL: str = raw_file_gateway_url
ADMIN_USER_ID: int = int(raw_admin_id) if raw_admin_id and raw_admin_id.isdigit() else 0

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

ai_client = genai.Client(api_key=GEMINI_KEY)

MAX_HISTORY_MESSAGES = 10
MAX_TRACKED_MESSAGES = 20

SYSTEM_INSTRUCTION = (
    "You are a helpful, direct, and concise AI assistant inside Telegram. "
    "Format your responses using Telegram-compatible HTML tags only: "
    "use <b>text</b> for bold/headings, <i>text</i> for italics, <code>text</code> for inline code, "
    "and <pre><code>code block</code></pre> for blocks of code. "
    "Do NOT use markdown asterisks (like ** or *) or hashes (#) for headings. "
    "Keep answers practical, structured, and easily readable on mobile devices."
)

def format_to_telegram_html(text: str) -> str:
    """
    Normalizes markdown syntax to valid Telegram HTML tags with safe handling
    of preformatted blocks.
    """
    code_blocks = []
    def save_code_block(match):
        code_blocks.append(match.group(1))
        return f"__CODE_BLOCK_{len(code_blocks)-1}__"

    text = re.sub(r"```(?:[a-zA-Z0-9_-]+)?\n(.*?)```", save_code_block, text, flags=re.DOTALL)

    inline_codes = []
    def save_inline_code(match):
        inline_codes.append(match.group(1))
        return f"__INLINE_CODE_{len(inline_codes)-1}__"

    text = re.sub(r"`([^`]+)`", save_inline_code, text)

    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"^#{1,6}\s*(.+)$", r"<b>\1</b>", text, flags=re.MULTILINE)

    for idx, code_content in enumerate(inline_codes):
        safe_code = html.escape(code_content, quote=False)
        text = text.replace(f"__INLINE_CODE_{idx}__", f"<code>{safe_code}</code>")

    for idx, block_content in enumerate(code_blocks):
        safe_block = html.escape(block_content, quote=False)
        text = text.replace(f"__CODE_BLOCK_{idx}__", f"<pre><code>{safe_block}</code></pre>")

    return text

def track_message(context: ContextTypes.DEFAULT_TYPE, message_id: int) -> None:
    if context.user_data is None:
        return
    tracked = context.user_data.setdefault("tracked_message_ids", [])
    tracked.append(message_id)
    if len(tracked) > MAX_TRACKED_MESSAGES:
        context.user_data["tracked_message_ids"] = tracked[-MAX_TRACKED_MESSAGES:]

async def setup_bot_commands(application: Application) -> None:
    """Registers commands in Telegram client menu bar."""
    commands = [
        BotCommand("start", "Initialize bot & show welcome menu"),
        BotCommand("help", "View commands & user manual"),
        BotCommand("status", "Check memory & server status"),
        BotCommand("clear", "Wipe chat & reset AI memory"),
        BotCommand("stop", "Shut down server (Admin only)"),
    ]
    await application.bot.set_my_commands(commands)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if context.user_data is not None:
        context.user_data["history"] = []
        context.user_data["tracked_message_ids"] = []
    if update.message:
        track_message(context, update.message.message_id)
        
        intro_text = (
            "🤖 <b>Welcome to Gemini AI Assistant!</b>\n\n"
            "I am ready to help you with code, reasoning, analysis, and problem-solving. "
            "Conversational context memory is enabled.\n\n"
            "📌 <b>Available Commands:</b>\n"
            "• <code>/start</code> - Restart session & reset history\n"
            "• <code>/help</code> - Detailed command reference & usage guide\n"
            "• <code>/status</code> - View current memory slots & connection health\n"
            "• <code>/clear</code> - Delete recent chat messages & wipe memory\n"
            "• <code>/stop</code> - Graceful server shutdown (Admin only)\n\n"
            "💬 <i>Just type any prompt or question below to get started!</i>"
        )
        
        sent_msg = await update.message.reply_text(
            intro_text,
            parse_mode=ParseMode.HTML
        )
        if sent_msg:
            track_message(context, sent_msg.message_id)

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    track_message(context, update.message.message_id)
    help_text = (
        "📖 <b>Bot Commands & Usage Guide</b>\n\n"
        "• <code>/start</code> - Initialize bot session and view welcome menu\n"
        "• <code>/help</code> - Show this reference manual\n"
        "• <code>/status</code> - View current sliding window token slots used\n"
        "• <code>/clear</code> - Clear AI context and remove recent messages\n"
        "• <code>/stop</code> - Safely shut down the bot server (Admin only)\n\n"
        "<b>Key Features:</b>\n"
        "• Multi-turn memory retains up to 10 context messages.\n"
        "• Native formatting support for bold, code blocks, and lists."
    )
    sent_msg = await update.message.reply_text(help_text, parse_mode=ParseMode.HTML)
    if sent_msg:
        track_message(context, sent_msg.message_id)

async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or context.user_data is None:
        return
    track_message(context, update.message.message_id)
    history: List[types.Content] = context.user_data.get("history", [])
    count = len(history)
    status_text = (
        "⚙️ <b>System Status:</b>\n"
        f"• Context Slots Used: <code>{count}/{MAX_HISTORY_MESSAGES}</code>\n"
        "• Bridge Gateway: <code>Active (Cloudflare Worker)</code>\n"
        "• AI Model: <code>gemini-3.5-flash-lite</code>"
    )
    sent_msg = await update.message.reply_text(status_text, parse_mode=ParseMode.HTML)
    if sent_msg:
        track_message(context, sent_msg.message_id)

async def clear_history(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_chat or context.user_data is None:
        return

    chat_id = update.effective_chat.id
    track_message(context, update.message.message_id)

    tracked_ids: List[int] = context.user_data.get("tracked_message_ids", [])
    for msg_id in tracked_ids:
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=msg_id)
        except Exception:
            pass

    context.user_data["history"] = []
    context.user_data["tracked_message_ids"] = []

    confirm_msg = await context.bot.send_message(
        chat_id=chat_id,
        text="🧹 <b>Conversation history and recent chat messages cleared.</b>",
        parse_mode=ParseMode.HTML
    )
    if confirm_msg:
        track_message(context, confirm_msg.message_id)

async def stop_bot(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return

    user_id = update.effective_user.id

    if ADMIN_USER_ID != 0 and user_id != ADMIN_USER_ID:
        await update.message.reply_text("⛔ <b>Unauthorized:</b> Only the bot admin can stop the server.", parse_mode=ParseMode.HTML)
        return

    await update.message.reply_text("🛑 <b>Stopping bot process safely... Goodbye!</b>", parse_mode=ParseMode.HTML)
    logger.info("Stop command received from user %s. Terminating application...", user_id)

    async def shutdown():
        await asyncio.sleep(1)
        context.application.stop_running()

    asyncio.create_task(shutdown())

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text or not update.effective_chat or context.user_data is None:
        return

    user_text = update.message.text
    chat_id = update.effective_chat.id

    track_message(context, update.message.message_id)

    history: List[types.Content] = context.user_data.get("history", [])

    user_content = types.Content(
        role="user",
        parts=[types.Part.from_text(text=user_text)]
    )
    history.append(user_content)

    await context.bot.send_chat_action(chat_id=chat_id, action="typing")

    try:
        response = await ai_client.aio.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=history,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
            ),
        )
        reply = response.text if response.text else "Could not generate text."

        model_content = types.Content(
            role="model",
            parts=[types.Part.from_text(text=reply)]
        )
        history.append(model_content)

        if len(history) > MAX_HISTORY_MESSAGES:
            history = history[-MAX_HISTORY_MESSAGES:]

        context.user_data["history"] = history

        formatted_reply = format_to_telegram_html(reply)
        try:
            sent_msg = await update.message.reply_text(formatted_reply, parse_mode=ParseMode.HTML)
        except Exception:
            sent_msg = await update.message.reply_text(reply)

        if sent_msg:
            track_message(context, sent_msg.message_id)

    except Exception as exc:
        if history and history[-1] == user_content:
            history.pop()
        context.user_data["history"] = history

        logger.error("Gemini Error: %s", exc)
        await update.message.reply_text("Sorry, an error occurred while processing your request.")

def main() -> None:
    app = (
        ApplicationBuilder()
        .token(TELEGRAM_TOKEN)
        .base_url(GATEWAY_URL)
        .base_file_url(FILE_GATEWAY_URL)
        .post_init(setup_bot_commands)
        .build()
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("status", status_command))
    app.add_handler(CommandHandler("clear", clear_history))
    app.add_handler(CommandHandler("stop", stop_bot))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    print("Bot is successfully running via Cloudflare Worker bridge with Formatted Memory...")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()