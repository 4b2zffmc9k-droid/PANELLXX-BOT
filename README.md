# PANELLXX Telegram Shop

## Setup
1. Install Python 3.11 or newer.
2. Extract the ZIP and open a terminal in this folder.
3. Run: `python -m venv .venv`
4. Activate the environment:
   - Windows: `.venv\\Scripts\\activate`
   - macOS/Linux: `source .venv/bin/activate`
5. Install dependencies: `pip install -r requirements.txt`
6. Copy `.env.example` to `.env`.
7. Put your **new** BotFather token in `BOT_TOKEN`.
8. Put your Telegram numeric user ID in `ADMIN_IDS`.
9. Put channel usernames in `REQUIRED_CHANNELS`, comma-separated. Add the bot as an administrator in each channel so membership checks work.
10. Run: `python main.py`

## Included
- Mandatory channel membership check
- Store products for 7, 10, 15 and 30 days
- Admin price editing
- Key inventory import (one key per line)
- Manual payment-proof review by admins
- Delivery of one available key after admin approval
- User order history and basic statistics

## Important
- This starter uses manual payment verification; it does not collect card/bank credentials.
- Keep `.env` and the database private. Never share your bot token.
- Back up `panellxx.db` regularly.
- Set a real support username/message before launch.
- Test with low-value test orders before accepting real payments.

## Deployment on Render (background worker)
1. Create a private Git repository and upload this project (do not upload `.env` or database files).
2. In Render, create a new **Background Worker** from that repository. The included `render.yaml` can be used as a Blueprint.
3. Add the environment variables `BOT_TOKEN`, `ADMIN_IDS`, and `REQUIRED_CHANNELS` in the service settings.
4. Add the bot as an administrator in each required Telegram channel.
5. For persistent SQLite data, keep the persistent disk mounted at `/var/data` and set `DATABASE_PATH=/var/data/panellxx.db`.
6. Deploy and inspect the worker logs for startup errors.

Do not publish the bot token in source code, screenshots, or public repositories. Rotate any token previously shared in a chat.
