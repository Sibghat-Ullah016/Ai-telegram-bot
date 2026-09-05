import os
import re
import logging
from typing import List
from dotenv import load_dotenv
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import (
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

if not raw_telegram_token or not raw_gemini_key:
    raise ValueError("Missing TELEGRAM_BOT_TOKEN or GEMINI_API_KEY in .env file.")

if not raw_gateway_url or not raw_file_gateway_url:
    raise ValueError("Missing GATEWAY_URL or FILE_GATEWAY_URL in .env file.")

TELEGRAM_TOKEN: str = raw_telegram_token
GEMINI_KEY: str = raw_gemini_key
GATEWAY_URL: str = raw_gateway_url
FILE_GATEWAY_URL: str = raw_file_gateway_url

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

ai_client = genai.Client(api_key=GEMINI_KEY)

MAX_HISTORY_MESSAGES = 10

SYSTEM_INSTRUCTION = (
    "You are a helpful, direct, and concise AI assistant inside Telegram. "
    "Format your responses using Telegram-compatible HTML tags only: "
    "use <b>text</b> for bold/headings, <i>text</i> for italics, <code>text</code> for inline code, "
    "and <pre><code>code block</code></pre> for blocks of code. "
    "Do NOT use markdown asterisks (like ** or *) or hashes (#) for headings. "
    "Keep answers practical and structured for mobile reading."
)

def format_to_telegram_html(text: str) -> str:
    """
    Normalizes markdown syntax to valid Telegram HTML tags if the model slips up.
    """
    # Convert code blocks ```code``` to <pre><code>code</code></pre>
    text = re.sub(r"```(?:[a-zA-Z0-9_-]+)?\n(.*?)```", r"<pre><code>\1</code></pre>", text, flags=re.DOTALL)
    # Convert inline `code` to <code>code</code>
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    # Convert **bold** to <b>bold</b>
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    # Convert markdown headers (# Header) to <b>Header</b>
    text = re.sub(r"^#{1,6}\s*(.+)$", r"<b>\1</b>", text, flags=re.MULTILINE)
    return text

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if context.user_data is not None:
        context.user_data["history"] = []
    if update.message:
        await update.message.reply_text(
            "<b>Hello!</b> I am your AI Assistant powered by Gemini.\n\n"
            "Ask me anything directly, or use /clear to reset context.",
            parse_mode=ParseMode.HTML
        )

async def clear_history(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if context.user_data is not None:
        context.user_data["history"] = []
    if update.message:
        await update.message.reply_text("Conversation history has been cleared!")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text or not update.effective_chat or context.user_data is None:
        return

    user_text = update.message.text
    chat_id = update.effective_chat.id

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

        # Format and deliver cleanly via HTML parse mode
        formatted_reply = format_to_telegram_html(reply)
        try:
            await update.message.reply_text(formatted_reply, parse_mode=ParseMode.HTML)
        except Exception:
            # Fallback to plain text only if HTML fails
            await update.message.reply_text(reply)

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
        .build()
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("clear", clear_history))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    print("Bot is successfully running via Cloudflare Worker bridge with Formatted Memory...")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()