# AI Telegram Bot with Google Gemini & Edge Proxy Bridge

An asynchronous Telegram AI bot powered by Google Gemini (`gemini-3.5-flash-lite`), featuring per-user sliding-window conversation memory, safe Telegram HTML rendering with plain-text fallback, auto-registered Telegram menu commands, and a Cloudflare Worker edge bridge designed to bypass regional ISP/DPI network restrictions.

---

## Key Features

- **ISP/DPI Edge Proxy Bridge:** Routes Telegram Bot API requests (`base_url` and `base_file_url`) through a Cloudflare Worker reverse proxy to resolve regional blocks and network timeouts.
- **Isolated Per-User Memory:** Maintains per-user multi-turn context in `context.user_data` using Google GenAI `types.Content` objects, bounded by `MAX_HISTORY_MESSAGES = 10` (with rollback on failed inference calls).
- **Auto-Registered Command Menu:** Registers all 5 slash commands automatically in the Telegram client menu via `post_init(setup_bot_commands)`.
- **Safe Telegram HTML Formatting:** Extracts fenced/inline code blocks first, escapes HTML entities (`html.escape`), converts Markdown bold/headings to `<b>` tags, restores `<code>`/`<pre><code>` blocks, and falls back to plain text if Telegram rejects markup.
- **Chat Cleanup & Admin Controls:** Tracks up to `20` recent message IDs per user for `/clear` cleanup and supports admin-gated graceful shutdown via `/stop` (`ADMIN_USER_ID`).
- **Zero Hardcoded Secrets:** All tokens, API keys, proxy URLs, and admin IDs are loaded from `.env`.

---

## Architecture Overview

```text
[ Telegram App ]
       |
       v (User Message)
[ Telegram Bot API (api.telegram.org) ]
       ^
       | (Long Polling via HTTPS)
[ Cloudflare Worker Bridge ]
       ^
       | (GATEWAY_URL / FILE_GATEWAY_URL)
[ bot.py (python-telegram-bot Async Client) ]
       |
       v (Per-User Sliding Window, max 10 messages)
[ Google Gemini API (gemini-3.5-flash-lite) ]
```

---

## Project Structure

```text
Ai-telegram-bot/
├── bot.py                # Main asynchronous Telegram + Gemini bot application
├── .env.example          # Template for required environment variables
├── .gitignore            # Git exclusion rules (prevents credential leaks)
├── requirements.txt      # Pinned Python package dependencies
├── LICENSE               # MIT License
└── README.md             # Project documentation
```

---

## Prerequisites

- Python 3.10+
- Telegram Bot Token from [@BotFather](https://t.me/BotFather)
- Google Gemini API Key from [Google AI Studio](https://aistudio.google.com/)
- Deployed Cloudflare Worker reverse proxy

---

## Installation & Setup

### 1. Clone the repository

```bash
git clone https://github.com/Sibghat-Ullah016/Ai-telegram-bot.git
cd Ai-telegram-bot
```

### 2. Create and activate a virtual environment

```powershell
# Windows (PowerShell)
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

```bash
# Linux / macOS
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Copy `.env.example` to `.env`:

```bash
cp .env.example .env
```

Populate `.env` with your actual values:

```env
TELEGRAM_BOT_TOKEN=your_telegram_bot_token_here
GEMINI_API_KEY=your_gemini_api_key_here
GATEWAY_URL=https://your-worker-subdomain.workers.dev/bot
FILE_GATEWAY_URL=https://your-worker-subdomain.workers.dev/file/bot
ADMIN_USER_ID=123456789
```

*(Recommended: Always set `ADMIN_USER_ID` to your numeric Telegram user ID so only you can invoke `/stop`.)*

---

## Cloudflare Worker Configuration

Deploy the following script as a Cloudflare Worker to proxy Telegram Bot API traffic:

```javascript
export default {
  async fetch(request) {
    const url = new URL(request.url);
    url.hostname = "api.telegram.org";

    const newRequest = new Request(url.toString(), {
      method: request.method,
      headers: request.headers,
      body: request.body,
      redirect: "follow"
    });

    return fetch(newRequest);
  }
};
```

---

## Running the Bot

```bash
python bot.py
```

---

## Available Commands

- `/start` — Initializes the bot session, clears user history and tracked messages, and displays the welcome menu.
- `/help` — Displays the built-in command reference and usage guide.
- `/status` — Shows current sliding-window memory slots used (`X/10`), active Cloudflare Worker bridge status, and AI model name.
- `/clear` — Deletes up to the last `20` tracked messages in the chat and resets the user's AI conversation memory.
- `/stop` — Gracefully shuts down the running bot process (restricted to `ADMIN_USER_ID` when configured).

---

## Operational Notes & Limitations

- **In-Memory Session State:** Per-user conversation history (`context.user_data`) is held in memory and resets when the bot process restarts.
- **Polling Mode:** Uses `app.run_polling(drop_pending_updates=True)` rather than inbound webhooks, making local and edge-proxied deployment simple without exposing a public server port.
- **Admin Guard Requirement:** If `ADMIN_USER_ID` is omitted or non-numeric (`0`), `/stop` authorization is disabled—always set `ADMIN_USER_ID` in production.
- **Test Coverage:** An automated `pytest` suite (e.g., for `format_to_telegram_html` edge cases and command guards) is not yet included.

---

## License

This project is licensed under the [MIT License](LICENSE).
