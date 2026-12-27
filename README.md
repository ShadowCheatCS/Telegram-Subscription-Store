# Telegram Subscription Store

Telegram bot starter for a general-purpose store of permitted digital subscriptions and services.

## Included
- Start-command registration in SQLite
- Main menu with catalog, profile, reviews and support
- Profile card with Telegram ID, username, registration date, purchase count and balance
- Telegram avatar retrieval through the Bot API when a profile photo is available
- Admin-only overview with user, completed-order and review counts
- Review flow: users can review only their own completed order, select 1–5 stars and submit one text review; the database enforces one review per order
- Optional publication of submitted reviews to a configured Telegram group

## Configure
1. Create a bot with @BotFather.
2. Copy .env.example to .env.
3. Set BOT_TOKEN, OWNER_ID or ADMIN_IDS, SUPPORT_URL and optionally REVIEWS_CHAT_ID. Set DB_PATH to the persistent file path provided by your hosting provider (for example, `store.db` if the project directory is persistent).
4. Add the bot to the reviews group and grant permission to post, if using REVIEWS_CHAT_ID.
5. Install dependencies with pip install -r requirements.txt.
6. Run python main.py.

Never commit .env or share your bot token. The project currently has no payment processing, balance top-up, product delivery or automatic access granting. Those workflows require a legitimate product definition and a verified payment provider. The catalog is intentionally a placeholder. SQLite uses `DB_PATH` from the environment and defaults to `store.db`. The database file survives ordinary process restarts only when the configured directory is on persistent host storage; a temporary container filesystem may be cleared by the host.
