# AI Telegram Bot with Google Gemini & Edge Proxy Bridge

An asynchronous Telegram AI bot powered by Google Gemini (`gemini-3.5-flash-lite`), featuring per-user sliding window conversation memory, Telegram HTML formatting, and a Cloudflare Worker edge bridge designed to bypass regional ISP/DPI network restrictions.

---

## Key Features

* **ISP/DPI Bypass:** Routes Telegram Bot API calls through an edge reverse proxy bridge (Cloudflare Worker) to resolve network timeouts and regional blocks.
* **Conversational Memory:** Maintains isolated, per-user multi-turn conversation history using `context.user_data` and Google GenAI `types.Content` schemas.
* **Sliding Window Optimization:** Enforces a maximum turn boundary (`MAX_HISTORY_MESSAGES = 10`) to control context length and prevent memory leaks.
* **Robust Text Formatting:** Implements Telegram-compatible HTML entity normalization with automated regex conversion for bold, code blocks, and headers, backed by a plain-text delivery fallback.
* **Zero Hardcoded Secrets:** All credentials, API keys, and proxy bridge endpoints are decoupled into environment variables.

---

## Architecture Overview

```text
[ Telegram App ]
       │
       ▼ (User Message)
[ Telegram Bot API (api.telegram.org) ]
       ▲
       │ (Polling via HTTPS)
[ Cloudflare Worker Bridge ]
       ▲
       │ (Clean External Gateway)
[ bot.py (python-telegram-bot + Async Client) ]
       │
       ▼ (Passes Sliding Context Window)
[ Google Gemini API (gemini-3.5-flash-lite) ]

```

---

## Project Structure

```text
.
├── bot.py                # Main asynchronous bot application
├── .env.example          # Template for required environment variables
├── .gitignore            # Git exclusion rules (prevents key leaks)
├── requirements.txt      # Pinned Python package dependencies
└── README.md             # Project documentation

```

---

## Prerequisites

* Python 3.10+
* Telegram Bot Token (obtained from [@BotFather](https://t.me/BotFather))
* Google Gemini API Key (obtained from [Google AI Studio](https://aistudio.google.com/))
* Deployed Cloudflare Worker reverse proxy

---

## Installation & Setup

1. **Clone the repository:**
```bash
git clone https://github.com/<your-username>/<your-repo-name>.git
cd <your-repo-name>

```


2. **Create and activate a virtual environment:**
* **Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1

```


* **Linux / macOS:**
```bash
python3 -m venv venv
source venv/bin/activate

```




3. **Install dependencies:**
```bash
pip install -r requirements.txt

```


4. **Configure environment variables:**
Create a `.env` file by copying `.env.example`:
```bash
cp .env.example .env

```


Populate `.env` with your actual credentials:
```env
TELEGRAM_BOT_TOKEN=your_actual_telegram_bot_token
GEMINI_API_KEY=your_actual_gemini_api_key
GATEWAY_URL=https://your-worker-subdomain.workers.dev/bot
FILE_GATEWAY_URL=https://your-worker-subdomain.workers.dev/file/bot

```



---

## Cloudflare Worker Configuration

If setting up your own reverse proxy bridge, deploy the following script to a Cloudflare Worker:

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

Execute the bot script:

```bash
python bot.py

```

---

## Available Commands

| Command | Action |
| --- | --- |
| `/start` | Initializes the bot session and clears existing user context. |
| `/clear` | Resets the conversation history for the current user. |
