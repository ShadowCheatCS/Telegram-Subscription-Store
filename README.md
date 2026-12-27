# Telegram Subscription Store

Starter project for a Telegram store for lawful digital subscriptions and services.

## Features in this first version
- `/start` registration in SQLite
- Inline main menu
- Catalog placeholder ready for configuring permitted products
- User profile with Telegram ID, username, registration date, purchase count and balance
- Reviews and support buttons configured by URL
- Orders and reviews database tables prepared for later workflows

## Setup
1. Create a bot with [@BotFather](https://t.me/BotFather).
2. Copy `.env.example` to `.env`.
3. Set `BOT_TOKEN`, `ADMIN_IDS`, `REVIEWS_URL`, and `SUPPORT_URL`.
4. Install dependencies: `pip install -r requirements.txt`.
5. Run: `python main.py`.

Never commit `.env` or share your bot token. This starter does not yet process payments or grant access automatically; those flows should be added only for permitted digital products and with a verified payment provider.
