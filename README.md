## Telegram Registration Bot

A simple Telegram bot that collects student registrations and posts them to a private channel or group.

### Features
- Conversation flow: class → full name → username → confirm
- Saves each submission to a private channel/group (acts as a log)
- Windows-friendly run script

### Prerequisites
- Python 3.10+
- A Telegram Bot Token (via BotFather)
- A private channel or group to store submissions

### Setup
1. Place this folder somewhere convenient.
2. Create a `.env` file in the root with these variables:
   - `TELEGRAM_TOKEN` — your bot token
   - `TELEGRAM_CHANNEL_ID` — target channel/group ID (e.g., `-1003058785289`)
3. Add the bot to your private channel/group:
   - Channel: add as admin (can post messages).
   - Group: add the bot; admin recommended.
   - Private channels usually have IDs like `-100xxxxxxxxxx`.

### Run on Windows (PowerShell)
Use the provided script:

```powershell
./run.ps1
```

What it does:
- Creates a venv `.venv`
- Installs dependencies
- Starts the bot

Manual alternative:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python bot.py
```

### Usage
- In Telegram: `/start`, then `/register`.
- Answer prompts; reply `yes` to confirm.
- The bot logs submissions to your private channel/group.

### Environment Variables
- `TELEGRAM_TOKEN`: Bot token from BotFather.
- `TELEGRAM_CHANNEL_ID`: Channel/group ID (string). Keep the minus sign for private channels.

### Notes
- Ensure the bot has permission to post to the target channel/group.
- This example uses polling. For continuous running, consider a service or task scheduler.
